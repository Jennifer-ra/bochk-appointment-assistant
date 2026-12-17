"""A single visible browser owned exclusively by the assistant's worker thread."""

import time
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from .preferences import DISTRICTS, LANDING
from .receipt import receipt_number
from .slots import Unavailable

ROOT = "/whk/form/openAccount/"
FORM = "form#eAAOForm"
SUBMIT = FORM + " button#eAAOForm_submit_button"
SESSION = "请在独立官网窗口完成首屏并填写本人资料，保持在新预约表单。"


class ActionNeeded(Exception):
    """The customer must take over. Do not retry a submission."""


def official(url):
    parts = urlsplit(url)
    return (
        parts.scheme == "https"
        and parts.netloc == "transaction.bochk.com"
        and parts.path.startswith(ROOT)
        and parts.path.endswith(".action")
        and all(t not in parts.path.lower() for t in ("cancel", "modify", "reset"))
    )


@dataclass
class Reply:
    status_code: int
    body: dict

    def json(self):
        return self.body


# Return only control readiness, never read personal fields into Python.
READY = r"""form => {
    const field = key => form.elements.namedItem('bean.' + key);
    if (!field('title')?.value || ['surname','firstName','telNo','email'].some(
        key => !field(key)?.value.trim() || !field(key).validity.valid)) return false;
    // Some versions render read-only text in a table instead of form fields.
    for (const [key, expected, labels] of [
        ['serviceAccountType','G',['一般账户','一般賬戶','一般帳戶']],
        ['idType','CNID',['中国居民身份证','中國居民身份證']]
    ]) {
        const control = field(key);
        const cell = form.querySelector('#eAAOForm_' + key + '_label')
            ?.closest('td')?.nextElementSibling;
        if (!control && !cell) return false;
        if (control && control.value !== expected) return false;
        if (cell && !cell.contains(control instanceof Element ? control : null)
            && !labels.includes(cell.innerText.trim())) return false;
    }
    // Slot selectors are still empty before select(). Full validity, including
    // the challenge and required slot fields, is checked in VERIFY before click.
    return true;
}"""

# Re-check the complete tuple and current page inside the click event loop.
# No element of the bank's validation, consent or challenge flow is replaced.
VERIFY = r"""(button, args) => {
    const form = button.form;
    if (location.origin !== 'https://transaction.bochk.com' ||
        !location.pathname.startsWith('/whk/form/openAccount/') ||
        /cancel|modify|reset/i.test(location.pathname) ||
        !form || form.id !== 'eAAOForm' ||
        form.action !== 'https://transaction.bochk.com/whk/form/openAccount/submit.action' ||
        form.method !== 'post' || button.hasAttribute('formaction') ||
        button.disabled || !button.getClientRects().length ||
        !['递交','遞交','提交'].includes(button.innerText.trim())) return 'page';
    const field = key => form.elements.namedItem('bean.' + key);
    if (field('precondition')?.value !== 'D' || field('appDate')?.value !== args.day)
        return 'changed';
    for (const [key,value,text] of [['appTime',args.period,args.time],
        ['district',args.area,args.areaName],['branchCode',args.code,args.branch]]) {
        const select = field(key), opt = select?.selectedOptions?.[0];
        if (!opt || select.disabled || opt.disabled || opt.value !== value ||
            !select.getClientRects().length || opt.text.trim() !== text) return 'changed';
    }
    if (!(READY_FN)(form)) return 'details';
    const challenge = form.querySelector('input[name="captcha"]');
    if (!challenge || !challenge.getClientRects().length || challenge.disabled ||
        !challenge.value.trim() || (challenge.maxLength > 0 &&
        challenge.value.length !== challenge.maxLength)) return 'captcha';
    if (!form.checkValidity()) return 'details';
    if (args.click) button.click();
    return 'ok';
}""".replace("READY_FN", READY)


class OfficialBrowser:
    def __init__(self):
        self.runtime = self.browser = self.page = None

    def close(self):
        try:
            if self.browser:
                self.browser.close()
        finally:
            if self.runtime:
                self.runtime.stop()
            self.runtime = self.page = self.browser = None

    def open(self):
        if self.page and not self.page.is_closed():
            self.page.bring_to_front()
            return
        self.close()
        self.runtime = sync_playwright().start()
        for channel in ("msedge", "chrome", None):
            try:
                self.browser = self.runtime.chromium.launch(
                    channel=channel, headless=False
                )
                break
            except Error:
                continue
        if not self.browser:
            self.close()
            raise ActionNeeded(
                "未找到可用浏览器，请安装 Edge、Chrome 或 Playwright Chromium。"
            )
        self.page = self.browser.new_page(locale="zh-CN", timezone_id="Asia/Hong_Kong")
        self.page.set_default_timeout(6500)
        try:
            self.page.goto(LANDING, wait_until="domcontentloaded", timeout=30000)
            if not official(self.page.url):
                raise ActionNeeded("银行入口发生跳转，请核对官网地址。")
        except Exception:
            self.close()
            raise

    def alive(self):
        if not self.page or self.page.is_closed():
            return False
        # Pump browser events on the Playwright owner thread while idle.
        self.page.wait_for_timeout(5)
        return not self.page.is_closed()

    def on_form(self):
        return bool(
            self.page
            and not self.page.is_closed()
            and official(self.page.url)
            and self.page.locator(FORM + ' [name="bean.appDate"]').count() == 1
        )

    def require_ready(self):
        if not self.on_form() or not self.page.locator(FORM).evaluate(READY):
            raise ActionNeeded(SESSION)

    def read(self, url, fields):
        try:
            response = self.page.context.request.post(
                url,
                form=fields,
                timeout=12000,
                max_redirects=0,
                headers={
                    "Referer": self.page.url,
                    "X-Requested-With": "XMLHttpRequest",
                },
            )
        except PlaywrightTimeout:
            raise Unavailable("查询超时，请检查网络与官网会话。") from None
        try:
            return Reply(
                response.status, response.json() if response.status == 200 else {}
            )
        except (ValueError, Error):
            raise Unavailable("官网会话可能已过期，请重新连接。") from None
        finally:
            response.dispose()

    def _pick_day(self, day):
        p = self.page
        by_date = p.locator(FORM + ' input[name="bean.precondition"][value="D"]')
        if by_date.is_checked():
            p.locator(FORM + ' input[name="bean.precondition"][value="B"]').check()
            self._settle()
        by_date.check()
        self._settle()
        picker = p.locator(FORM + ' input[name="bean.appDate"]')
        picker.click()
        calendar = p.locator("#ui-datepicker-div")
        if not calendar.is_visible():
            p.locator(FORM + " .ui-datepicker-trigger").first.click()
        calendar.wait_for(state="visible")
        for _ in range(4):
            month = calendar.locator(
                f'td[data-year="{day.year}"][data-month="{day.month - 1}"]'
            )
            if month.count():
                cell = month.get_by_text(str(day.day), exact=True)
                if cell.count() == 1:
                    cell.click()
                    self._settle()
                    return
                # First few days of next month can appear on the previous page.
            next_month = calendar.locator(
                "a.ui-datepicker-next:not(.ui-state-disabled)"
            )
            if not next_month.is_visible():
                break
            next_month.click()
            self._settle()
        raise ActionNeeded("官网日历没有该可选日期，已暂停，请人工核对。")

    def _settle(self):
        self.page.wait_for_function(
            "() => !window.jQuery || window.jQuery.active === 0", timeout=10000
        )

    def select(self, slot):
        """Use visible, enabled options only. A later verification checks the resulting values."""
        self.require_ready()
        self._pick_day(date.fromisoformat(slot.day))
        for key, value in (
            ("appTime", slot.period),
            ("district", slot.district),
            ("branchCode", slot.code),
        ):
            field = self.page.locator(FORM + f' select[name="bean.{key}"]')
            self.page.wait_for_function(
                """({key,value}) => {
                const select = document.querySelector('form#eAAOForm select[name="bean.'+key+'"]');
                return select && !select.disabled && Array.from(select.options).some(
                    o => o.value === value && !o.disabled);
            }""",
                arg={"key": key, "value": value},
                timeout=6500,
            )
            field.select_option(value=value)
            self._settle()
        self.page.bring_to_front()
        self.verify(slot, False)

    def verify(self, slot, click):
        if not self.on_form():
            raise ActionNeeded(SESSION)
        args = dict(
            day=date.fromisoformat(slot.day).strftime("%d/%m/%Y"),
            period=slot.period,
            time=slot.time,
            area=slot.district,
            areaName=DISTRICTS[slot.district],
            code=slot.code,
            branch=slot.name,
            click=click,
        )
        status = self.page.locator(SUBMIT).evaluate(VERIFY, args)
        if status != "ok":
            raise ActionNeeded(
                {
                    "page": "未识别到官方新预约递交按钮，请在官网核对。",
                    "details": SESSION,
                    "captcha": "请在官网手动填写验证码，再继续本次预约。",
                    "changed": "官网选中项与命中名额不一致，未自动递交。请核对。",
                }.get(status, "官网表单未就绪，请核对。")
            )

    def receipt(self, seconds=1):
        deadline = time.monotonic() + seconds
        while self.page and not self.page.is_closed():
            try:
                if official(self.page.url) and not self.on_form():
                    text = self.page.locator("body").inner_text(timeout=1000)
                    if official(self.page.url) and (number := receipt_number(text)):
                        return number
            except Error:
                pass  # Navigation can detach the previous document. Read-only wait only.
            if time.monotonic() >= deadline:
                break
            self.page.wait_for_timeout(350)
        return None
