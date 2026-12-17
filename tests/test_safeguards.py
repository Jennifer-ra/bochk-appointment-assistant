"""Tests for review findings. All bank responses and identifiers are synthetic."""

from unittest.mock import Mock

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from assistant import create_app
from src import config
from src.assistant_service import Assistant
from src.ledger import Ledger
from src.official import OfficialBrowser
from src.receipt import receipt_number
from src.send_email import smtp_settings
from src.slots import PublicSession, Unavailable
from tests.test_assistant import SHA, auto, data, read, run, source


@pytest.fixture
def service(tmp_path):
    return Assistant(Ledger(tmp_path / "test.sqlite3"), Mock(), source())


@pytest.mark.parametrize("status", [403, 429])
@pytest.mark.parametrize("phase", ["landing", "calendar", "second_slot"])
def test_bank_restrictions_halt_even_on_partial_results(service, status, phase):
    query = PublicSession()
    query.client = Mock()
    query.client.get.return_value.status_code = status if phase == "landing" else 200

    def post(url, data, **kwargs):
        if phase == "calendar" or data.get("bean.appTime") == "P04":
            return Mock(status_code=status)
        result = Mock(status_code=200)
        result.json.return_value = read(url.rsplit("/", 1)[1].split(".")[0], data)
        return result

    query.client.post.side_effect = post
    service.source = query
    if phase == "second_slot":
        run(service, "start", rule=data())
        assert [slot.time for slot in service.slots] == ["09:30"]
        assert service.phase == "partial"
    else:
        auto(service)
    assert not service.auto and not service.running and service.due is None
    assert str(status) in service.message
    assert not service.ledger.current()
    service.browser.verify.assert_not_called()


def test_notification_reports_new_slot_not_first_slot(service):
    def morning_only(action, fields):
        reply = read(action, fields)
        if "dateTimeQuota" in reply:
            del reply["dateTimeQuota"]["P04_A"]
        return reply

    service.source.read.side_effect = morning_only
    run(service, "start", rule=data())
    assert service.state()["notification"]["time"] == "09:30"
    service.source.read.side_effect = read
    service.run_one("poll", None)
    assert service.slots[0].time == "09:30"
    assert service.state()["notification"]["time"] == "10:30"


def test_explicit_branch_change_requires_review(service):
    def renamed(action, fields):
        reply = read(action, fields)
        if "availableBranchList" in reply:
            reply["availableBranchList"][1]["message"] = "其他分行"
        return reply

    service.source.read.side_effect = renamed
    run(service, "connect")
    rule = data(mode="district", districts=[SHA], branches=["565"])
    run(service, "start", rule=rule, auto=True, consent=True)
    service.browser.select.assert_not_called()
    assert not service.running and not service.auto
    assert "分行" in service.message
    assert not service.ledger.current()


@pytest.mark.parametrize(
    "text",
    [
        "如果您的预约成功，预约编号 ABCD12345",
        "预约成功 预约编号 123456 789",
        "Appointment confirmed. Reference No. ABC123456. Canceled",
        "预约成功？ 预约编号:123456",
        "预约成功，预约编号: ABC12345 XXXX",
        "If your appointment is confirmed, Reference No. ABC1234",
        "预约成功 预约编号 ABC12345 预约编号 XXX12345",
        "预約成功 預約編號 123456…",
        "预约成功 预约编号 ABC123456.789",
        "预约成功 预约编号 ABC123456 / 789",
    ],
)
def test_no_false_confirmations(text):
    assert receipt_number(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "预约成功！预约编号 ABC123456。请于 10:30 到达。",
        "Appointment confirmed. Reference No. ABC123456. Please save it.",
        "預約成功\n預約編號：ABC123456\n預約日期 17/12/2026",
        "预约成功，预约编号 ABC123456\n预约编号 ABC123456",
    ],
)
def test_complete_numbers_remain_readable(text):
    assert receipt_number(text) == "ABC123456"


def test_mail_config_never_inherits_partial_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    local = {
        "ASSISTANT_PORT": "5678",
        "MAIL_HOST": "smtp.example.invalid",
        "MAIL_USER": "demo",
        "MAIL_PASS": "local-demo",
        "SENDER": "demo@example.invalid",
        "RECEIVERS": "test@example.invalid",
    }
    monkeypatch.setattr(config, "LOCAL", local)
    for key in (*config.MAIL_KEYS, "ASSISTANT_PORT"):
        monkeypatch.delenv(key, raising=False)
    assert config.setting("ASSISTANT_PORT") == "5678"
    assert smtp_settings()["mail_host"] == local["MAIL_HOST"]
    monkeypatch.setenv("ASSISTANT_PORT", "5679")
    assert config.setting("ASSISTANT_PORT") == "5679"
    monkeypatch.setenv("MAIL_HOST", "different.example.invalid")
    assert not config.load_config()["email"]["mail_pass"]
    assert smtp_settings() is None
    monkeypatch.delenv("MAIL_HOST")
    (tmp_path / "config.json").write_text('{"email": null}', encoding="utf-8")
    assert smtp_settings() is None


def test_browser_timeout_is_an_unavailable_query():
    browser = OfficialBrowser()
    browser.page = Mock()
    browser.page.context.request.post.side_effect = PlaywrightTimeout("demo")
    with pytest.raises(Unavailable, match="超时"):
        browser.read("https://example.invalid", {})


def test_deep_json_is_a_client_error(service):
    client = create_app(service, 5178, "test").test_client()
    origin = "http://127.0.0.1:5178"
    result = client.post(
        "/api/v1/check",
        base_url=origin,
        headers={"Origin": origin, "X-Assistant-Key": "test"},
        content_type="application/json",
        data="[" * 4000 + "]" * 4000,
    )
    assert result.status_code == 400 and result.json["error"]
    assert service.commands.empty()
