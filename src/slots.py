"""Read-only, bounded date-first queries for the local assistant."""

import re
from datetime import date
from time import monotonic

import requests

from .monitor import BOCHK_BASE, normalize_date, parse_branch_list
from .preferences import BRANCHES, DISTRICTS, LANDING, Slot, valid_time


class Unavailable(Exception):
    """No dependable result. Never use this to represent a full calendar."""


class CheckStopped(Unavailable):
    """Human review is required before another check."""


def check_status(status):
    if status in (403, 429):
        raise CheckStopped(f"官网限制访问（HTTP {status}），已停止。请稍后在官网核对。")
    if status != 200:
        raise Unavailable(f"官方查询暂不可用（HTTP {status}）。")


def calendar(data):
    rows = data.get("dateQuota")
    if not isinstance(rows, dict) or not rows or len(rows) > 100:
        raise Unavailable("官网未返回有效日历，请检查服务时间或刷新官网会话。")
    days = {}
    for raw, status in rows.items():
        try:
            day = date.fromisoformat(normalize_date(raw))
        except ValueError:
            raise Unavailable("日历格式变化，已停止本轮检查。") from None
        if status not in ("A", "F") or day in days:
            raise Unavailable("官网日历状态无法确认。")
        days[day] = status == "A"
    return days


def periods(data):
    rows = data.get("dateTimeQuota")
    if not isinstance(rows, dict) or not rows or len(rows) > 64:
        raise Unavailable("未能取得日期对应的具体时间。")
    result = []
    for key, label in rows.items():
        match = re.fullmatch(r"(P[0-9]{1,3})_([AF])", key)
        if not match or not valid_time(label):
            raise Unavailable("预约时段格式变化，请在官网核对。")
        if match[2] == "A":
            result.append((label, match[1]))
    return sorted(result)


def available_options(data, key):
    rows = data.get(key)
    if not isinstance(rows, list) or not rows or len(rows) > 512:
        raise Unavailable("未能取得分区或分行明细，请连接官网并完成资料页。")
    seen = False
    for item in rows:
        if not isinstance(item, dict):
            raise Unavailable("官网选项异常。")
        raw = str(item.get("value") or "")
        if not raw or raw in ("-1", "请选择", "請選擇"):
            continue
        value, _, status = raw.rpartition("_")
        if status not in ("A", "F") or not value:
            raise Unavailable("官网选项状态变化。")
        seen = True
        if status == "A":
            yield dict(item, value=value)
    if not seen:
        raise Unavailable("官网只返回占位项，请核对官网会话。")


def queries(session, rule, current, cancelled):
    """Yield exact branch slots in chronological order, not date-only hits."""
    days = calendar(session.read("jsonAvailableDateAndTime", {"bean.appDate": ""}))
    yield {d.isoformat(): ok for d, ok in sorted(days.items())}
    for day, ok in sorted(days.items()):
        if not ok or day < current.date() or not rule.accepts_day(day):
            continue
        if cancelled():
            return
        dmy = day.strftime("%d/%m/%Y")
        payload = {"bean.appDate": dmy}
        for label, period in periods(session.read("jsonAvailableDateAndTime", payload)):
            if cancelled():
                return
            if not rule.after <= label <= rule.before:
                continue
            if day == current.date() and label <= current.strftime("%H:%M"):
                continue
            args = {
                **payload,
                "bean.appTime": period,
                "bean.precondition": "D",
                "bean.district": "",
            }
            reply = session.read("jsonAvailableBrsByDT", args)
            areas = {r["value"] for r in available_options(reply, "branchDistrictList")}
            if areas.difference(DISTRICTS):
                raise Unavailable("发现未识别的行政区，请核对官网。")
            for area in sorted(areas.intersection(rule.districts or DISTRICTS)):
                if cancelled():
                    return
                if rule.branches and not any(
                    BRANCHES[c]["district"] == area for c in rule.branches
                ):
                    continue
                detail = session.read(
                    "jsonAvailableBrsByDT", {**args, "bean.district": area}
                )
                rows = list(available_options(detail, "availableBranchList"))
                for branch in sorted(
                    parse_branch_list(rows),
                    key=lambda b: b["code"],
                ):
                    code, name = branch["code"], branch["name"].strip()
                    if (
                        not re.fullmatch(r"[0-9]{3,6}", code)
                        or not name
                        or name == code
                        or len(name) > 90
                    ):
                        raise Unavailable("无法确认分行名称及代码。")
                    # The user authorised the named branch, not an arbitrary
                    # future branch that reuses the same code.
                    if code in rule.branches and (
                        area != BRANCHES[code]["district"]
                        or name != BRANCHES[code]["name"]
                    ):
                        raise CheckStopped(
                            "所选分行的名称或行政区已变更，已停止。请在官网核对。"
                        )
                    slot = Slot(day.isoformat(), label, area, code, name, period)
                    if rule.matches(slot, current):
                        yield slot


class PublicSession:
    """Use the official form's read-only selectors. No redirects or write endpoints."""

    def __init__(self, browser=None):
        self.browser = browser
        self.client = requests.Session()
        self.ready = False

    def close(self):
        self.client.close()

    def begin(self):
        self.started = monotonic()
        self.count = 0

    def read(self, action, fields):
        if action not in ("jsonAvailableDateAndTime", "jsonAvailableBrsByDT"):
            raise ValueError("只允许日历查询。")
        self.count += 1
        if self.count > 40 or monotonic() - self.started > 75:
            raise Unavailable("已达到单轮查询上限。请缩小日期、时段或行政区范围。")
        url = BOCHK_BASE + action + ".action"
        try:
            if self.browser and self.browser.on_form():
                response = self.browser.read(url, fields)
            else:
                if not self.ready:
                    landing = self.client.get(
                        LANDING, timeout=(5, 10), allow_redirects=False
                    )
                    check_status(landing.status_code)
                    self.ready = True
                response = self.client.post(
                    url,
                    data=fields,
                    timeout=(5, 12),
                    allow_redirects=False,
                    headers={"Referer": LANDING, "X-Requested-With": "XMLHttpRequest"},
                )
            if response.status_code != 200:
                self.ready = False
                check_status(response.status_code)
            data = response.json()
            if not isinstance(data, dict):
                raise Unavailable("官网响应异常，已暂停本次查询。")
            return data
        except (ValueError, requests.RequestException):
            self.ready = False
            raise Unavailable("查询超时或响应异常，请检查网络与官网会话。") from None
