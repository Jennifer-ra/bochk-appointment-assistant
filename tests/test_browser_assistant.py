"""Browser integration. Bank forms below are synthetic and run entirely offline."""

import os
import threading
from pathlib import Path
from unittest.mock import Mock

import pytest
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from assistant import create_app
from src.assistant_service import Assistant
from src.ledger import Ledger
from src.official import ActionNeeded, OfficialBrowser
from src.preferences import Slot
from tests.test_assistant import DAY, SHA, source

BASE = "https://transaction.bochk.com/whk/form/openAccount/"
PAGE = BASE + "continueInput.action"
HTML = """
<!doctype html><meta charset="utf-8">
<form id="eAAOForm" action="/whk/form/openAccount/submit.action" method="post">
<table>
<tr><td><label id="eAAOForm_serviceAccountType_label">账户</label></td><td>一般账户</td></tr>
<tr><td><label id="eAAOForm_idType_label">证件</label></td><td>中国居民身份证</td></tr>
</table>
<input type="radio" name="bean.title" value="2" checked>
<input name="bean.firstName" value="A"><input name="bean.surname" value="B">
<input name="bean.telNo" value="000"><input name="bean.email" value="a@example.invalid">
<input type="radio" name="bean.precondition" value="B" checked>
<input type="radio" name="bean.precondition" value="D">
<input name="bean.appDate" readonly onclick="document.getElementById('ui-datepicker-div').hidden=false">
<div id="ui-datepicker-div" hidden>
<table><tr><td data-year="YEAR" data-month="MONTH">
<a href="#" onclick="document.querySelector('[name=\\'bean.appDate\\']').value='DMY';return false;">DAY</a>
</td></tr></table></div>
<select required name="bean.appTime"><option value="">请选择</option><option value="P02">09:30</option></select>
<select required name="bean.district"><option value="">请选择</option><option value="_sha_tin_district">沙田区</option></select>
<select required name="bean.branchCode"><option value="">请选择</option><option value="565">沙田第一城分行</option></select>
<input name="captcha" maxlength="4" value="DEMO">
<button id="eAAOForm_submit_button" type="submit">递交</button></form>"""
HTML = (
    HTML.replace("YEAR", str(DAY.year))
    .replace("MONTH", str(DAY.month - 1))
    .replace("DAY", str(DAY.day))
    .replace("DMY", DAY.strftime("%d/%m/%Y"))
)


@pytest.fixture(scope="module")
def edge():
    if not os.getenv("ASSISTANT_BROWSER_TEST"):
        pytest.skip("Set ASSISTANT_BROWSER_TEST=1 to run local browser fixtures")
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(channel=os.getenv("TEST_CHANNEL", "msedge"))
        yield browser
        browser.close()


@pytest.mark.parametrize(
    "case",
    [
        "success",
        "changed",
        "captcha",
        "unknown",
        "account",
        "id",
        "missing",
        "validation",
    ],
)
def test_official_controls_offline(edge, case):
    ctx = edge.new_context(offline=True, service_workers="block")
    clicked = []

    def fixture(route):
        if route.request.url == PAGE:
            route.fulfill(content_type="text/html; charset=utf-8", body=HTML)
        elif route.request.url == BASE + "submit.action":
            clicked.append(route.request.method)
            route.fulfill(
                content_type="text/html; charset=utf-8",
                body=(
                    "已递交"
                    if case == "unknown"
                    else "预约成功<br>预约编号：DEMO123456"
                ),
            )
        else:
            route.abort()

    ctx.route("**/*", fixture)
    bank = OfficialBrowser()
    bank.page = ctx.new_page()
    bank.page.goto(PAGE)
    slot = Slot(DAY.isoformat(), "09:30", SHA, "565", "沙田第一城分行", "P02")
    bank.select(slot)
    assert clicked == []
    if case in ("changed", "captcha", "account", "id", "missing", "validation"):
        if case == "changed":
            bank.page.locator("select").last.select_option(value="")
        elif case == "validation":
            bank.page.locator("form").evaluate(
                """form => { const field = document.createElement("input");
                field.required = true; form.append(field); }"""
            )
        elif case == "missing":
            bank.page.locator('input[name="captcha"]').evaluate("e => e.remove()")
        elif case in ("account", "id"):
            bank.page.get_by_text(
                "一般账户" if case == "account" else "中国居民身份证"
            ).evaluate("el => el.textContent='其他'")
        else:
            bank.page.locator('input[name="captcha"]').fill("")
        with pytest.raises(ActionNeeded):
            bank.verify(slot, True)
        assert clicked == []
    else:
        bank.verify(slot, True)
        bank.page.wait_for_url("**/submit.action")
        result = bank.receipt(0.5)
        assert result == ("DEMO123456" if case == "success" else None)
        assert clicked == ["POST"]
    ctx.close()


def test_local_web(edge, tmp_path):
    service = Assistant(Ledger(tmp_path / "web.db"), Mock(), source())
    service.browser.receipt.return_value = "TEST123456"
    app = create_app(service, 0, "demo")
    server = make_server("127.0.0.1", 0, app)
    server.app = create_app(service, server.server_port, "demo")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    work = threading.Thread(target=service.worker, daemon=True)
    thread.start()
    work.start()
    page = edge.new_page(viewport={"width": 1380, "height": 1050})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    try:
        page.goto(f"http://127.0.0.1:{server.server_port}/#demo")
        expect(page.locator("#controls")).to_be_enabled()
        page.locator("#start").fill(DAY.isoformat())
        page.locator("#end").fill(DAY.isoformat())
        page.locator("#after").fill("10:30")
        page.locator("#before").fill("10:30")
        for b in page.locator("#days button").all():
            if b.get_attribute("aria-pressed") == "false":
                b.click()
        page.locator("#check").click()
        expect(page.locator("#matches")).to_contain_text("10:30", timeout=7000)
        expect(page.locator("#count")).to_have_text("1")
        assert not service.browser.verify.called
        if os.getenv("ASSISTANT_SCREENSHOT"):
            Path("data").mkdir(exist_ok=True)
            page.screenshot(path="data/desktop.png", full_page=True)
        page.locator("[data-mode=district]").click()
        page.get_by_role("button", name="沙田区", exact=True).click()
        page.get_by_role("button", name="沙田第一城分行", exact=True).click()
        page.set_viewport_size({"width": 390, "height": 820})
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if os.getenv("ASSISTANT_SCREENSHOT"):
            page.screenshot(path="data/mobile.png", full_page=True)
        page.locator("#connect").click()
        expect(page.locator("#connection")).to_have_text("独立窗口已打开")
        expect(page.locator("#controls")).to_be_enabled()
        expect(page.locator("#stale")).to_be_visible()
        expect(page.locator("#matches button")).to_be_disabled()
        page.locator("#check").click()
        expect(page.locator("#stale")).to_be_hidden()
        expect(page.locator("#matches button")).to_be_enabled()
        page.locator("#after").fill("09:30")
        expect(page.locator("#matches button")).to_be_disabled()
        page.locator("#after").fill("10:30")
        expect(page.locator("#matches button")).to_be_enabled()
        page.locator("#auto").check()
        page.locator("#startWatch").click()
        expect(page.locator("dialog")).to_be_visible()
        assert not service.browser.verify.called
        page.locator("#cancel").click()
        assert not service.browser.verify.called
        page.locator("#startWatch").click()
        page.locator("#yes").click()
        expect(page.locator("#reference")).to_contain_text("TEST123456", timeout=7000)
        assert service.browser.verify.call_count == 2
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()
        service.shutdown.set()
        work.join(2)
