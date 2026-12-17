"""Single browser owner, single active rule, one-shot auto submit."""

import threading
from dataclasses import asdict
from datetime import date
from queue import Empty, Queue
from time import monotonic

from playwright.sync_api import Error

from .ledger import Conflict
from .official import ActionNeeded, OfficialBrowser
from .preferences import LANDING, Rule, now
from .send_email import send_email, smtp_settings
from .slots import CheckStopped, PublicSession, Unavailable, queries

UNKNOWN = "结果待核对，请查看官网页面或确认邮件。不会再次递交。"
SUCCESS = "已从银行成功页读取预约编号。请另存官方回执，并核对分行和时间。"


def mail_ready():
    return smtp_settings() is not None


class Assistant:
    def __init__(self, ledger, browser=None, source=None):
        self.ledger = ledger
        self.browser = browser or OfficialBrowser()
        self.source = source or PublicSession(self.browser)
        self.lock = threading.RLock()
        self.commands = Queue(maxsize=1)
        self.scanned = 0
        self.stop_event = threading.Event()
        self.shutdown = threading.Event()
        self.busy = self.running = self.auto = False
        self.rule = self.pending = self.last = self.due = None
        self.slots, self.calendar, self.known = [], {}, set()
        self.failures = 0
        self.ticket = self.signal = 0
        self.notification = None
        self.attempt = None
        current = ledger.current()
        self.phase = current["status"] if current else "idle"
        self.message = {"confirmed": SUCCESS, "unknown": UNKNOWN}.get(
            self.phase, "先选日期或行政区，设置可接受的到店时间。"
        )
        self.connected = False

    def state(self):
        with self.lock:
            return dict(
                phase=self.phase,
                message=self.message,
                busy=self.busy,
                running=self.running,
                auto=self.auto,
                connected=self.connected,
                signal=self.signal,
                notification=self.notification,
                rule=asdict(self.rule) if self.rule else None,
                ticket=self.ticket,
                last=self.last,
                next_in=max(0, int(self.due - monotonic())) if self.due else None,
                slots=[s.public() for s in self.slots],
                calendar=self.calendar,
                pending=self.pending.public() if self.pending else None,
                history=self.ledger.history(),
                booking=self.ledger.current(),
            )

    def _say(self, phase, message, record=True):
        with self.lock:
            self.phase, self.message = phase, message
            if record:
                self.ledger.event(message)

    def _halt(self):
        self.running = self.auto = False
        self.due = None

    def command(self, action, data):
        """Only the worker drives the browser. Stop is immediate until dispatch."""
        with self.lock:
            if action == "stop":
                if self.phase == "sending":
                    raise Conflict("已经进入递交阶段，无法撤回。请核对结果。")
                self.stop_event.set()
                self._halt()
                if not self.ledger.current():
                    self._say("idle", "监控已暂停，自动提交已关闭。")
                return
            if self.busy or self.running:
                raise Conflict("当前任务尚未停止，请先暂停。")
            current = self.ledger.current()
            if action == "clear":
                if (
                    not current
                    or data.get("checked") is not True
                    or data.get("stamp") != current["stamp"]
                ):
                    raise Conflict("请先核对官网预约状态，确认后再解除锁定。")
                self.ledger.clear(current["stamp"])
                self.attempt = None
                self.ticket += 1
                self.pending = None
                self.slots = []
                self._say("idle", "本机锁定已解除。此操作不会取消银行预约。")
                return
            if current and (action != "receipt" or current["status"] != "unknown"):
                raise Conflict("已有预约记录，禁止重复提交。")
            payload = None
            if action in ("start", "check"):
                rule = Rule.parse(data.get("rule"))
                if rule.email and not mail_ready():
                    raise ValueError("请先在本机配置通知邮箱，或取消邮件提醒。")
                auto = data.get("auto", False)
                if type(auto) is not bool or (
                    auto and (action != "start" or data.get("consent") is not True)
                ):
                    raise ValueError("自动提交需要单次明确授权。")
                if auto and not self.connected:
                    raise Conflict("请先连接银行官网，完成首屏和本人资料。")
                self.ledger.save(rule)
                self.rule, self.auto = rule, auto
                self.pending, self.slots, self.calendar = None, [], {}
                self.last = None
                self.known.clear()
                self.failures = 0
                self.running = action == "start"
                payload = rule
            elif action == "continue":
                if (
                    not self.pending
                    or not self.connected
                    or data.get("consent") is not True
                    or type(data.get("ticket")) is not int
                    or data.get("ticket") != self.ticket
                ):
                    raise Conflict("本次预约已变化，请重新核对。")
                payload = self.pending
            elif action == "receipt":
                if (
                    not self.connected
                    or not self.pending
                    or type(data.get("ticket")) is not int
                    or data.get("ticket") != self.ticket
                    or (current and self.attempt != current["stamp"])
                ):
                    raise Conflict("原预约窗口或任务已变化，请人工核对银行回执。")
            elif action == "prepare":
                if not self.connected:
                    raise Conflict("请先打开官网窗口。")
                i = data.get("index")
                if (
                    type(data.get("ticket")) is not int
                    or data.get("ticket") != self.ticket
                    or type(i) is not int
                    or not 0 <= i < len(self.slots)
                    or monotonic() - self.scanned > 180
                ):
                    raise Conflict("名额已过期或更新，请重新查询。")
                payload = self.slots[i]
                self.ticket += 1
            elif action not in ("connect", "disconnect"):
                raise ValueError("不支持的操作。")
            self.stop_event.clear()
            self.busy = True
            self.due = None
            self.commands.put_nowait((action, payload))

    def _capture(self, seconds):
        if self.attempt is None:
            self.attempt = self.ledger.reserve(self.pending)
        number = self.browser.receipt(seconds)
        if number:
            self.ledger.confirm(number, self.attempt)
            self._say("confirmed", SUCCESS)
        else:
            self._say("unknown", UNKNOWN)

    def _dispatch(self, slot):
        self.browser.verify(slot, False)
        with self.lock:
            if self.stop_event.is_set():
                return
            if not self.rule.matches(slot, now()) or monotonic() - self.scanned > 180:
                self.pending = None
                raise ActionNeeded("时段过期，请重新检查余号。")
            self._halt()
            self.attempt = self.ledger.reserve(slot)
            self._say("sending", "正在递交一次并等待官方预约编号，请勿再次点击。")
        self.browser.verify(slot, True)
        self._capture(20)

    def _prepare(self, slot, auto):
        with self.lock:
            if self.stop_event.is_set():
                return
            if not self.rule.matches(slot, now()):
                raise ActionNeeded("当前名额已过期。")
            self._halt()
            self.pending = slot
            self._say("preparing", "正在官网核对并选择日期、时段及分行。")
        self.browser.select(slot)
        if auto:
            self._dispatch(slot)
        else:
            self._say("manual", "已选好名额。请在官网核对并亲自递交，再点击读取回执。")

    def _notify(self, new):
        if not new or not self.rule.email or self.stop_event.is_set():
            return
        lines = [s.label() for s in new[:8]]
        try:
            ok = send_email(
                "中银香港 · 发现匹配时段",
                "\n".join(
                    ["以下为发现时的余号，实际结果请核对官网。", *lines, LANDING]
                ),
            )
        except Exception:
            ok = False
        if not ok:
            self.ledger.event("邮件发送失败，仍可在本机查看结果。")

    def _cycle(self):
        with self.lock:
            self.calendar, self.slots = {}, []
            self.notification = None
            self.ticket += 1
        if self.auto:
            self.browser.require_ready()
        self._say("checking", "正在核对官网日历与具体分行…", False)
        self.source.begin()
        stream = queries(self.source, self.rule, now(), self.stop_event.is_set)
        calendar = next(stream)
        with self.lock:
            self.calendar = calendar
        found = {}
        partial = None
        try:
            for slot in stream:
                if self.stop_event.is_set():
                    return
                found[slot.key()] = slot
                if self.auto:
                    break  # Already in date/time order. Recheck on the real form.
        except Unavailable as exc:
            if not found:
                raise
            partial = exc
        with self.lock:
            if self.stop_event.is_set():
                return
            self.scanned = monotonic()
            self.last = now().strftime("%m-%d %H:%M:%S")
            self.slots = sorted(found.values())
            new = [s for s in self.slots if s.key() not in self.known]
            if isinstance(partial, CheckStopped):
                self._halt()
            if partial:
                self.known.update(found)
                self.failures += 1
            else:
                self.known, self.failures = set(found), 0
            if new:
                self.signal += 1
                self.notification = new[0].public()
                for item in new[:8]:
                    self.ledger.event("新名额 · " + item.label())
            auto = self.auto
            if partial:
                self._say(
                    "partial", f"已核实 {len(found)} 个时段，本轮查询不完整。{partial}"
                )
            elif found:
                self._say(
                    "matched",
                    f"已匹配 {len(found)} 个分行时段，名额以官网为准。",
                    False,
                )
            else:
                covered = [
                    ok
                    for day, ok in calendar.items()
                    if self.rule.accepts_day(date.fromisoformat(day))
                ]
                if not covered:
                    message = "官网日历未覆盖所选日期和星期，请等待更新或调整范围。"
                elif not any(covered):
                    message = "官网已列出的目标日期均已满。"
                else:
                    message = "当前官网日历内没有符合全部条件的分行时段。"
                self._say("empty", message)
        try:
            if auto and found:
                self._prepare(self.slots[0], True)
        finally:
            self._notify(new)

    def _perform(self, action, payload):
        if action == "connect":
            if self.connected and not self.browser.alive():
                self.pending = None
                self.ticket += 1
                self.connected = False
            self.browser.open()
            self.connected = True
            self._say(
                "manual",
                "已打开独立官网窗口。请选择中国居民身份证、一般账户并亲自完成资料。",
            )
        elif action == "disconnect":
            self.browser.close()
            self.connected = False
            self.pending = None
            self._say("idle", "独立官网窗口已关闭。")
        elif action == "prepare":
            self._prepare(payload, False)
        elif action == "continue":
            self._dispatch(payload)
        elif action == "receipt":
            self._capture(2)
        elif action in ("start", "check", "poll"):
            if self.rule.end < now().date().isoformat():
                self._halt()
                self._say("idle", "已超出所选日期范围。")
                return
            self._cycle()

    def run_one(self, action, payload):
        try:
            if not self.stop_event.is_set():
                self._perform(action, payload)
        except CheckStopped as exc:
            with self.lock:
                self._halt()
                self._say("error", str(exc))
        except Unavailable as exc:
            self.failures += 1
            self._say("error", str(exc))
        except Exception as exc:
            with self.lock:
                self._halt()
                if self.ledger.current():
                    self._say("unknown", UNKNOWN)
                elif isinstance(exc, (ActionNeeded, Conflict)):
                    self._say("manual", str(exc))
                elif isinstance(exc, Error):
                    self._say(
                        "manual", "官网窗口关闭、超时或控件变化，请在官网人工核对。"
                    )
                else:
                    self._say(
                        "error", "任务异常，已关闭自动递交。请检查本机配置及官网页面。"
                    )
        finally:
            with self.lock:
                self.busy = False
                if self.running:
                    self.due = monotonic() + min(
                        1800, self.rule.interval * 2 ** min(5, self.failures)
                    )
                if self.stop_event.is_set() and not self.ledger.current():
                    self._say("idle", "监控已暂停，自动提交已关闭。", False)

    def _watch_window(self):
        if not self.connected:
            return
        try:
            alive = self.browser.alive()
        except Error:
            alive = False
        if alive:
            return
        with self.lock:
            self.connected = False
            if self.auto:
                self._halt()
                self._say("manual", "官网窗口已关闭，已撤销自动提交，请重新连接。")
            self.pending = None
            self.ticket += 1

    def worker(self):
        try:
            while not self.shutdown.is_set():
                try:
                    task = self.commands.get(timeout=0.5)
                except Empty:
                    self._watch_window()
                    with self.lock:
                        if (
                            not self.running
                            or self.busy
                            or not self.due
                            or monotonic() < self.due
                        ):
                            continue
                        self.busy, self.due = True, None
                        task = ("poll", None)
                self.run_one(*task)
        finally:
            self.source.close()
            self.browser.close()
