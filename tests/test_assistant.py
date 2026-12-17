import threading
from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from assistant import create_app
from src.assistant_service import Assistant
from src.ledger import Conflict, Ledger
from src.official import ActionNeeded, official
from src.preferences import Rule, now
from src.receipt import receipt_number
from src.slots import PublicSession, Unavailable, calendar, periods, queries

SHA = "_sha_tin_district"
NORTH = "_north_district"
DAY = now().date() + timedelta(days=3)


def data(**kw):
    return dict(
        dict(
            mode="date",
            start=DAY.isoformat(),
            end=DAY.isoformat(),
            after="09:30",
            before="10:30",
            interval=120,
            days=list("0123456"),
            email=False,
            districts=[],
            branches=[],
        ),
        **kw,
    )


def read(action, fields):
    if action == "jsonAvailableDateAndTime":
        if fields["bean.appDate"]:
            assert fields["bean.appDate"] == DAY.strftime("%d/%m/%Y")
            return {
                "dateTimeQuota": {
                    "P01_A": "09:00",
                    "P02_A": "09:30",
                    "P03_F": "10:00",
                    "P04_A": "10:30",
                    "P05_A": "11:00",
                }
            }
        return {"dateQuota": {DAY.strftime("%Y%m%d"): "A"}}
    assert action == "jsonAvailableBrsByDT"
    if not fields["bean.district"]:
        return {
            "branchDistrictList": [
                {"value": ""},
                {"value": SHA + "_A"},
                {"value": NORTH + "_F"},
            ]
        }
    assert fields["bean.district"] == SHA
    return {
        "availableBranchList": [
            {"value": ""},
            {"value": "565_A", "message": "沙田第一城分行"},
            {"value": "590_F", "message": "上水分行"},
        ]
    }


def source():
    result = Mock()
    result.read.side_effect = read
    return result


def results(rule):
    items = queries(source(), Rule.parse(rule), now(), lambda: False)
    assert next(items) == {DAY.isoformat(): True}
    return list(items)


def test_exact_start_end_and_official_flags():
    assert [(s.time, s.code) for s in results(data())] == [
        ("09:30", "565"),
        ("10:30", "565"),
    ]
    assert [s.period for s in results(data(after="10:30"))] == ["P04"]
    assert not results(data(after="10:00", before="10:00"))
    assert not results(data(mode="district", districts=[NORTH]))
    assert len(results(data(mode="district", districts=[SHA], branches=["565"]))) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"mode": "district"},
        {"mode": "district", "districts": [NORTH], "branches": ["565"]},
        {"districts": [SHA]},
        {"start": "2026-02-29"},
        {"end": None},
        {"days": []},
        {"days": [1]},
        {"days": ["1", "1"]},
        {"after": "9:30"},
        {"before": "24:00"},
        {"before": "09:29"},
        {"interval": 0},
        {"interval": True},
        {"email": "yes"},
        {"mode": None},
        {"end": (DAY + timedelta(days=90)).isoformat()},
    ],
)
def test_reject_bad_rules(changes):
    with pytest.raises(ValueError):
        Rule.parse(data(**changes))


def test_leap_year_boundaries():
    Rule.parse(data(start="2028-02-29", end="2028-03-01"), today=date(2028, 2, 28))
    with pytest.raises(ValueError):
        Rule.parse(data(start="2028-02-29", end="2028-03-01"), today=date(2028, 3, 1))


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"dateQuota": {}},
        {"dateQuota": {"20261220": "?"}},
        {"dateQuota": {"20260230": "A"}},
    ],
)
def test_unknown_is_not_empty(bad):
    with pytest.raises(Unavailable):
        calendar(bad)


def test_time_must_be_verifiable():
    with pytest.raises(Unavailable):
        periods({"dateTimeQuota": {"P03_A": "unknown"}})
    s = PublicSession()
    s.begin()
    with pytest.raises(ValueError):
        s.read("submit", {})
    s.close()


@pytest.mark.parametrize(
    "message,number",
    [
        ("預約成功\n預約編號：ABC-12345", "ABC-12345"),
        ("预约已获确认 预约参考编号：20261231AB", "20261231AB"),
        ("Appointment confirmed\nReference No. AB987654", "AB987654"),
        ("您的预约成功，预约码 987654", None),
        ("预约成功 预约编号 123456 预约编号 654321", None),
        ("预约不成功 预约编号 1234567", None),
        ("预约失败！预约成功 预约编号 1234567", None),
        ("已递交 预约编号：A123456", None),
        ("预约成功", None),
        ("预约成功 联系电话 12345678", None),
        ("预约成功后请带预约编号，例如 123456", None),
    ],
)
def test_receipt(message, number):
    assert receipt_number(message) == number


@pytest.mark.parametrize(
    "url",
    [
        "https://transaction.bochk.com.evil.org/whk/form/openAccount/submit.action",
        "https://transaction.bochk.com/whk/form/openAccount/cancelOrModifyInput.action",
        "http://transaction.bochk.com/whk/form/openAccount/submit.action",
        "about:blank",
    ],
)
def test_disallow_wrong_page(url):
    assert not official(url)


@pytest.fixture
def svc(tmp_path):
    browser = Mock()
    browser.receipt.return_value = "TEST123456"
    return Assistant(Ledger(tmp_path / "private.db"), browser, source())


def run(s, action, **kw):
    s.command(action, kw)
    s.run_one(*s.commands.get_nowait())


def auto(s):
    run(s, "connect")
    run(s, "start", rule=data(), auto=True, consent=True)


def test_notify_only_and_dedup(svc):
    run(svc, "start", rule=data())
    assert svc.running and svc.signal == 1 and len(svc.slots) == 2
    svc.run_one("poll", None)
    assert svc.signal == 1
    svc.browser.select.assert_not_called()
    svc.browser.verify.assert_not_called()
    assert not svc.ledger.current()


def test_authorisation_and_refresh(svc):
    with pytest.raises(ValueError):
        svc.command("start", dict(rule=data(), auto=True))
    with pytest.raises(Conflict):
        svc.command("start", dict(rule=data(), auto=True, consent=True))
    run(svc, "check", rule=data())
    with pytest.raises(Conflict):
        svc.command("prepare", dict(ticket=0, index=0))
    assert not svc.running


def test_confirmed_no_plaintext_or_restart_retry(svc):
    auto(svc)
    assert svc.state()["booking"]["reference"] == "TEST123456"
    assert svc.phase == "confirmed" and not svc.running and not svc.auto
    assert [c.args[1] for c in svc.browser.verify.call_args_list] == [False, True]
    assert "TEST123456" not in str(svc.ledger.history())
    assert b"TEST123456" not in svc.ledger.path.read_bytes()
    assert "auto" not in svc.ledger.load()
    restarted = Assistant(Ledger(svc.ledger.path), Mock(), source())
    with pytest.raises(Conflict):
        restarted.command("start", dict(rule=data()))
    with pytest.raises(Conflict):
        restarted.command("clear", dict(checked=True, stamp="old"))
    restarted.command("clear", dict(checked=True, stamp=svc.ledger.current()["stamp"]))
    assert not restarted.ledger.current()


def test_unknown_no_resubmit_and_late_receipt(svc):
    svc.browser.receipt.return_value = None
    auto(svc)
    assert svc.ledger.current()["status"] == "unknown"
    with pytest.raises(Conflict):
        svc.command("continue", dict(ticket=svc.ticket, consent=True))
    svc.browser.receipt.return_value = "LATE123456"
    run(svc, "receipt", ticket=svc.ticket)
    assert (
        svc.phase == "confirmed" and svc.ledger.current()["reference"] == "LATE123456"
    )
    assert svc.browser.verify.call_count == 2


def test_crash_during_click(svc):
    svc.browser.verify.side_effect = [None, TimeoutError("sensitive_value")]
    auto(svc)
    assert svc.phase == "unknown" and "sensitive_value" not in str(svc.state())
    assert Ledger(svc.ledger.path).current()["status"] == "unknown"


def test_no_auto_on_missing_challenge(svc):
    svc.browser.select.side_effect = ActionNeeded("需本人完成验证")
    auto(svc)
    assert not svc.running and not svc.auto and svc.pending
    assert not svc.ledger.current()
    svc.browser.verify.assert_not_called()
    with pytest.raises(Conflict):
        svc.command("continue", dict(ticket=svc.ticket))
    run(svc, "continue", ticket=svc.ticket, consent=True)
    assert svc.phase == "confirmed"


def test_pause_before_dispatch(svc):
    svc.browser.select.side_effect = lambda _: svc.command("stop", {})
    auto(svc)
    assert not svc.ledger.current()
    assert not any(c.args[1] for c in svc.browser.verify.call_args_list)


def test_transient_error_backoff(svc):
    svc.source.read.side_effect = Unavailable("请求暂不可用")
    run(svc, "start", rule=data())
    assert svc.phase == "error" and svc.state()["next_in"] > 120
    assert not svc.slots


def test_double_reservation_race(svc):
    slot = results(data())[0]
    ledger2 = Ledger(svc.ledger.path)
    outcomes = []

    def reserve(ledger):
        try:
            ledger.reserve(slot)
            outcomes.append("ok")
        except Conflict:
            outcomes.append("blocked")

    threads = [
        threading.Thread(target=reserve, args=(ledger,))
        for ledger in [svc.ledger, ledger2]
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["blocked", "ok"]


def test_loopback_and_api_guards(svc):
    c = create_app(svc, 5178, "key").test_client()
    opts = {"base_url": "http://127.0.0.1:5178"}
    headers = {"X-Assistant-Key": "key", "Origin": opts["base_url"]}
    assert c.get("/api/v1/setup", **opts).status_code == 403
    assert c.get("/api/v1/setup", headers=headers, **opts).status_code == 200
    assert c.post("/api/v1/check", json={}, headers=headers, **opts).status_code == 400
    assert (
        c.post(
            "/api/v1/check",
            json={"rule": data()},
            headers={**headers, "Origin": "https://other.site"},
            **opts,
        ).status_code
        == 403
    )
    assert (
        c.post(
            "/api/v1/check", json={"rule": data()}, headers=headers, **opts
        ).status_code
        == 202
    )
    assert (
        c.post(
            "/api/v1/check", json={"rule": data()}, headers=headers, **opts
        ).status_code
        == 409
    )
    assert c.post(
        "/api/v1/check",
        json={"rule": data()},
        headers=headers,
        base_url="http://example.net",
    ).status_code in (400, 403)


def test_earlier_match_not_reused_after_error(svc):
    run(svc, "start", rule=data())
    assert svc.slots
    ticket = svc.ticket
    svc.source.read.side_effect = Unavailable("查询失败")
    svc.run_one("poll", None)
    assert svc.phase == "error"
    assert not svc.slots and not svc.calendar and ticket != svc.ticket


def test_browser_closed_cancels_automatic_watch(svc):
    svc.source.read.side_effect = lambda *_: {
        "dateQuota": {DAY.strftime("%Y%m%d"): "F"}
    }
    auto(svc)
    assert svc.running and svc.auto
    svc.browser.alive.return_value = False
    svc._watch_window()
    assert not svc.connected and not svc.running and not svc.auto
    assert not svc.ledger.current()


def test_email_never_resends_after_close_failure(monkeypatch):
    import importlib

    module = importlib.import_module("src.send_email")
    monkeypatch.setattr(
        module,
        "load_config",
        lambda: {
            "email": {
                "mail_host": "smtp.example.invalid",
                "mail_user": "test",
                "mail_pass": "demo",
                "sender": "a@example.invalid",
                "receivers": ["b@example.invalid"],
            }
        },
    )
    smtp = Mock()
    smtp.return_value.quit.side_effect = OSError("disconnected")
    monkeypatch.setattr(module.smtplib, "SMTP_SSL", smtp)
    smtp.return_value.send_message.return_value = {}
    assert module.send_email("test", "content")
    smtp.return_value.send_message.assert_called_once()
    smtp.return_value.login.side_effect = OSError("offline")
    assert not module.send_email("test", "content")
    smtp.return_value.send_message.assert_called_once()
    assert smtp.call_args.kwargs["context"].check_hostname


def test_full_calendar_never_submits(svc):
    svc.source.read.side_effect = lambda *_: {
        "dateQuota": {DAY.strftime("%Y%m%d"): "F"}
    }
    auto(svc)
    assert svc.phase == "empty" and not svc.slots
    svc.browser.select.assert_not_called()
    svc.browser.verify.assert_not_called()


def test_reappearing_slot_notified_again(svc):
    run(svc, "start", rule=data())
    svc.source.read.side_effect = lambda *_: {
        "dateQuota": {DAY.strftime("%Y%m%d"): "F"}
    }
    svc.run_one("poll", None)
    svc.source.read.side_effect = read
    svc.run_one("poll", None)
    assert svc.signal == 2


def test_missing_branch_details_is_not_a_positive(svc):
    def incomplete(action, fields):
        if action == "jsonAvailableBrsByDT" and fields["bean.district"]:
            return {"availableBranchList": []}
        return read(action, fields)

    svc.source.read.side_effect = incomplete
    auto(svc)
    assert svc.phase == "error" and not svc.slots and not svc.ledger.current()
    svc.browser.select.assert_not_called()


def test_partial_results_survive_later_failure(svc):
    def limited(action, fields):
        if fields.get("bean.appTime") == "P04":
            raise Unavailable("模拟请求超时")
        return read(action, fields)

    svc.source.read.side_effect = limited
    run(svc, "start", rule=data())
    assert svc.phase == "partial" and [s.time for s in svc.slots] == ["09:30"]
    assert svc.failures == 1 and svc.signal == 1
    svc.run_one("poll", None)
    assert svc.signal == 1
    svc.source.read.side_effect = read
    svc.run_one("poll", None)
    assert svc.signal == 2 and len(svc.slots) == 2 and not svc.failures


def test_future_dates_distinct_from_full_calendar(svc):
    future = (DAY + timedelta(days=40)).isoformat()
    run(svc, "check", rule=data(start=future, end=future))
    assert svc.phase == "empty" and "未覆盖" in svc.message


@pytest.mark.parametrize(
    "message",
    [
        "未预约成功，原预约编号：AB987654",
        "未成功預約，預約編號：AB987654",
        "预约成功后请查阅预约编号：123456",
        "预约成功 预约编号 123456***",
        "预约成功 预约编号 XXX45678",
        "预约已取消 原预约成功 预约编号：123456",
        "Appointment not successful. Reference No. AB987654",
    ],
)
def test_do_not_accept_negative_or_redacted_receipts(message):
    assert receipt_number(message) is None


def test_explicit_reference_sentence():
    assert receipt_number("您的預約申請已獲接納，預約編號為：ABC12345。") == "ABC12345"


def test_real_waitress_app_runs(svc):
    import requests
    from waitress import create_server

    def handler(environ, respond):
        return app(environ, respond)

    server = create_server(handler, host="127.0.0.1", port=0, threads=2)
    app = create_app(svc, server.effective_port, "demo")
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        client = requests.Session()
        client.trust_env = False
        url = "http://127.0.0.1:" + str(server.effective_port)
        headers = {"X-Assistant-Key": "demo", "Origin": url}
        assert client.get(url, timeout=3).status_code == 200
        assert (
            client.get(url + "/api/v1/state", headers=headers, timeout=3).json()[
                "phase"
            ]
            == "idle"
        )
        assert (
            client.post(
                url + "/api/v1/check", headers=headers, json={"rule": data()}, timeout=3
            ).status_code
            == 202
        )
    finally:
        client.close()
        server.close()
        server.task_dispatcher.shutdown()
        thread.join(2)
