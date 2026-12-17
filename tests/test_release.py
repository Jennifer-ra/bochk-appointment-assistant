"""Regression cases for local state, receipts and the public distribution."""

import json
from unittest.mock import Mock

import pytest

from src import config
from src.assistant_service import Assistant
from src.instance import instance_lock
from src.ledger import Conflict, Ledger
from src.receipt import receipt_number
from src.send_email import smtp_settings
from tests.test_assistant import auto, data, results, run, source


def test_instance_guard_releases_on_exception(tmp_path):
    with pytest.raises(ZeroDivisionError), instance_lock(tmp_path):
        with pytest.raises(RuntimeError), instance_lock(tmp_path):
            pytest.fail("A second instance entered the same data directory")
        raise ZeroDivisionError
    with instance_lock(tmp_path):
        assert (tmp_path / "assistant.lock").exists()


def test_late_receipt_cannot_confirm_new_attempt(tmp_path):
    ledger = Ledger(tmp_path / "book.sqlite3")
    first, second = results(data())
    stamp = ledger.reserve(first)
    ledger.clear(stamp)
    current = ledger.reserve(second)
    with pytest.raises(Conflict):
        ledger.confirm("DEMO123456", stamp)
    assert ledger.current()["status"] == "unknown"
    assert ledger.current()["stamp"] == current
    assert ledger.current()["reference"] is None


def test_unknown_after_window_closes_requires_manual_review(tmp_path):
    service = Assistant(Ledger(tmp_path / "book.db"), Mock(), source())
    service.browser.receipt.return_value = None
    auto(service)
    service.browser.alive.return_value = False
    service._watch_window()
    assert not service.connected
    with pytest.raises(Conflict):
        service.command("receipt", {"ticket": service.ticket})
    assert service.ledger.current()["status"] == "unknown"
    assert service.browser.receipt.call_count == 1


def test_expired_receipt_request_does_not_lock_manual_booking(tmp_path):
    service = Assistant(Ledger(tmp_path / "book.db"), Mock(), source())
    run(service, "connect")
    run(service, "check", rule=data())
    old = service.ticket
    run(service, "prepare", ticket=old, index=0)
    for ticket in (old, False, True, None):
        with pytest.raises(Conflict):
            service.command("receipt", {"ticket": ticket})
    assert not service.ledger.current()
    service.browser.receipt.return_value = "DEMO654321"
    run(service, "receipt", ticket=service.ticket)
    assert service.ledger.current()["reference"] == "DEMO654321"
    service.browser.verify.assert_not_called()


@pytest.mark.parametrize(
    "legacy",
    [{"email": {"mail_host": "old.example.invalid"}}, {"email": 42}, [], "invalid"],
)
def test_never_mix_mail_sources(monkeypatch, tmp_path, legacy):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    for key in ("MAIL_PASS", "MAIL_USER", "MAIL_HOST", "SENDER", "RECEIVERS"):
        monkeypatch.setenv(key, "demo@example.invalid")
    monkeypatch.setenv("MAIL_PORT", "587")
    assert smtp_settings()["mail_port"] == 587
    (tmp_path / "config.json").write_text(
        legacy if isinstance(legacy, str) else json.dumps(legacy), encoding="utf-8"
    )
    assert smtp_settings() is None
    assert "mail_pass" not in config.load_config()["email"]


@pytest.mark.parametrize(
    "message",
    [
        "未能確認。預約成功 預約編號：DEMO12345",
        "如果预约成功，预约编号：DEMO12345",
        "如预约成功，预约编号：DEMO12345",
        "预约成功 预约编号：DEMO1234 ****",
        "Appointment confirmed. Reference No. DEMO12345. Appointment not yet confirmed.",
        "预约已取消。原预约编号：DEMO1234",
        "若預約成功，預約編號：DEMO1234",
    ],
)
def test_conditional_or_redacted_reference_is_not_final(message):
    assert receipt_number(message) is None
