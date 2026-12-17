"""One single-user rule. All calendar comparisons use Hong Kong civil time."""

import re
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone

from .branches import FALLBACK_BRANCHES
from .districts import FALLBACK_DISTRICTS
from .monitor import BOCHK_BASE

HK = timezone(timedelta(hours=8))
DISTRICTS = {r["value"].removesuffix("_F"): r["name"] for r in FALLBACK_DISTRICTS}
BRANCHES = {r["code"]: r for r in FALLBACK_BRANCHES}
LANDING = BOCHK_BASE + "input.action?lang=zh_CN"


def now():
    return datetime.now(HK)


def _selection(data, key, choices):
    values = data.get(key)
    if (
        not isinstance(values, list)
        or len(values) > len(choices)
        or any(type(v) is not str or v not in choices for v in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("选择项无效或重复，请重新选择星期、行政区及分行。")
    return tuple(values)


def valid_time(value):
    return isinstance(value, str) and re.fullmatch(
        r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value
    )


@dataclass(frozen=True, order=True)
class Slot:
    day: str
    time: str
    district: str
    code: str
    name: str
    period: str

    def public(self):
        return dict(asdict(self), area=DISTRICTS[self.district])

    def key(self):
        return self.day, self.time, self.district, self.code

    def label(self):
        return f"{self.day} {self.time} · {DISTRICTS[self.district]} · {self.name}"


@dataclass(frozen=True)
class Rule:
    mode: str
    start: str
    end: str
    days: tuple
    after: str
    before: str
    districts: tuple
    branches: tuple
    interval: int
    email: bool

    @classmethod
    def parse(cls, data, today=None):
        today = today or now().date()
        if not isinstance(data, dict) or data.get("mode") not in ("date", "district"):
            raise ValueError("请选择监控方式。")
        try:
            first, last = (date.fromisoformat(data[k]) for k in ("start", "end"))
        except (KeyError, ValueError, TypeError):
            raise ValueError("请选择起止日期。") from None
        if first < today or not 0 <= (last - first).days < 90:
            raise ValueError("日期需从今天或以后开始，连续范围为 1 至 90 天。")
        days = _selection(data, "days", tuple("0123456"))
        if not any(
            str((first + timedelta(days=i)).weekday()) in days
            for i in range((last - first).days + 1)
        ):
            raise ValueError("日期范围内没有选中的星期。")
        after, before = data.get("after"), data.get("before")
        if not valid_time(after) or not valid_time(before) or before < after:
            raise ValueError("请填写有效时段，结束不能早于开始。")
        districts = _selection(data, "districts", DISTRICTS)
        branches = _selection(data, "branches", BRANCHES)
        if data["mode"] == "district" and not districts:
            raise ValueError("按行政区监控时，至少选择一个区。")
        if data["mode"] == "date" and (districts or branches):
            raise ValueError("按日期模式查全港，请清空行政区和分行限制。")
        if any(BRANCHES[b]["district"] not in districts for b in branches):
            raise ValueError("分行必须属于选定区域。")
        interval = data.get("interval")
        if type(interval) is not int or interval not in (60, 120, 300, 600):
            raise ValueError("请选择支持的检查间隔。")
        if type(data.get("email")) is not bool:
            raise ValueError("请确认邮件提醒设置。")
        return cls(
            data["mode"],
            first.isoformat(),
            last.isoformat(),
            days,
            after,
            before,
            districts,
            branches,
            interval,
            data["email"],
        )

    def accepts_day(self, day):
        return (
            self.start <= day.isoformat() <= self.end
            and str(day.weekday()) in self.days
        )

    def matches(self, slot, current):
        day = date.fromisoformat(slot.day)
        return (
            self.accepts_day(day)
            and self.after <= slot.time <= self.before
            and (slot.day, slot.time)
            > (current.date().isoformat(), current.strftime("%H:%M"))
            and slot.district in DISTRICTS
            and (not self.districts or slot.district in self.districts)
            and (not self.branches or slot.code in self.branches)
        )
