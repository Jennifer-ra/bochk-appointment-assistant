# BOCHK Appointment Assistant · 到港预约

[简体中文](README.md) · [User guide (Chinese)](docs/GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changes (Chinese)](CHANGELOG.md)

A local Windows dashboard for checking Bank of China (Hong Kong) branch appointments before travelling. Filter by date, weekday, time window, district and branch. The interface is in Simplified Chinese. Times are in Hong Kong time (UTC+8).

![Local dashboard displaying a simulated appointment match](docs/images/desktop.png)

*The screenshot uses offline test data.*

> [!IMPORTANT]
> This independent project is not affiliated with BOCHK. Availability can change. The optional submission and receipt flow has only been tested end to end with synthetic forms. Confirm your details and reference number on the [official website](https://transaction.bochk.com/whk/form/openAccount/input.action?lang=zh_CN) before making travel arrangements.

## Start on Windows

1. Install [Python 3.11+](https://www.python.org/downloads/windows/) and use Edge or Chrome.
2. [Download and extract the source](https://github.com/Jennifer-ra/bochk-appointment-assistant/archive/refs/heads/main.zip). Run `setup.cmd` once to install dependencies in a local virtual environment.
3. Run `start.cmd`. Select your dates and choose **检查一次** for a read-only check. **开始监控** starts monitoring. The default interval is two minutes.
4. **停止监控** pauses the watch. Closing the dashboard tab leaves the background process running. Press `Ctrl+C` in its console to quit.

## From a match to an appointment

- **按日期** searches all districts including Islands. **按行政区** narrows the search to selected districts and optionally specific branches.
- **有匹配** means that the requested branch and time were available when checked. No appointment has been held.
- **连接官网** opens the bank in a separate window. Complete your personal details, terms and verification there. Use **带入官网** to select a slot, check the details and submit yourself.
- **自动提交一次** is experimental and off by default. It requires explicit consent for one real submission, a mainland Chinese resident identity card, a general account and an active session. Complete any additional checks yourself.
- **待核对** means the outcome is uncertain. Check the bank's page and messages before taking any further action. The assistant will not retry the submission automatically.

Keep the dashboard on loopback. Never share the local launch URL, configuration, database, bank documents or personal details. Please respect the bank's service rules and stop when rate limited.

## Local development

Run these commands in Windows PowerShell with Git, Python 3.11+ and Edge. The development requirements include the runtime packages. The tests use simulated responses and local browser fixtures.

```powershell
git clone https://github.com/Jennifer-ra/bochk-appointment-assistant.git
Set-Location bochk-appointment-assistant
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
$env:ASSISTANT_BROWSER_TEST = "1"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe assistant.py
```

The dashboard runs on Flask and Waitress. [Screening rules](src/preferences.py) and [read-only availability checks](src/slots.py) feed a [single worker](src/assistant_service.py). The worker owns the [browser](src/official.py) and records attempts in [SQLite](src/ledger.py). See the [project layout](README.md#项目结构) and [contribution guide](CONTRIBUTING.md).

## Configuration

All settings are optional. Copy [.env.example](.env.example) to `.env` and restart after editing. System variables take precedence for `ASSISTANT_PORT` (default 5178) and `DATA_DIR` (default `data/`). Keep the same data directory while an appointment is unresolved.

For email alerts, configure `MAIL_HOST`, `MAIL_PORT` (465 for TLS or 587 for STARTTLS), `MAIL_USER`, `MAIL_PASS`, `SENDER` and comma-separated `RECEIVERS` together. A legacy `email` section in the data directory's `config.json` takes precedence. Otherwise, setting any mail variable in the process environment selects that source for the entire group. The project uses `.env` for mail only when neither source is present. Enable email in the dashboard after checking your recipients.

The assistant stops monitoring on HTTP 403 or 429. Verify the situation with the bank before restarting. Changing filters disables selection of previous results until the displayed filters match the search again.

## Credits

Maintained by [@Jennifer-ra](https://github.com/Jennifer-ra). Adapted from [wsbjj/bochk_monitor_web](https://github.com/wsbjj/bochk_monitor_web/tree/17898bafb72715fd692fb281d02bb324f2fed77b), including its branch and district directories. Released under the [MIT License](LICENSE).
