<h1 align="center">到港预约 · BOCHK Appointment Assistant</h1>

<p align="center">
  在订车票、酒店之前，先看看哪家中银香港分行在你能到店的时间有余号。
</p>

<p align="center">
  <a href="https://github.com/Jennifer-ra/bochk-appointment-assistant/actions/workflows/ci.yml"><img alt="Windows CI" src="https://github.com/Jennifer-ra/bochk-appointment-assistant/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-28638a">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-local-116b68">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-334155"></a>
</p>

<p align="center">
  简体中文 · <a href="README.en.md">English</a> · <a href="docs/GUIDE.md">使用指南</a> · <a href="CONTRIBUTING.md">参与开发</a> · <a href="CHANGELOG.md">更新记录</a> · <a href="https://github.com/Jennifer-ra/bochk-appointment-assistant/issues/new/choose">反馈问题</a>
</p>

**到港预约** 是一款在 Windows 本机运行的中银香港（BOCHK）开户预约助手。选好能到店的日期、时间和地点，助手会检查具体分行有没有余号。默认只提醒，启动时不会查询或递交。

[下载 Windows 源码 ZIP](https://github.com/Jennifer-ra/bochk-appointment-assistant/archive/refs/heads/main.zip) · [首次安装](#首次安装) · [本地开发](#快速开始本地开发) · [配置说明](#配置说明) · [项目结构](#项目结构)

![到港预约的本地面板，左侧选择日期和时间，右侧显示分行余号和查询记录](docs/images/desktop.png)

*上图来自离线测试，日期、分行余号均为演示数据。另见[按行政区筛选的窄屏界面](docs/images/districts.png)。*

> [!IMPORTANT]
> 个人维护的非官方项目，与中银香港无隶属关系。自动递交和回执识别处于实验阶段，只在模拟表单上完成过端到端验证。请以[银行官网](https://transaction.bochk.com/whk/form/openAccount/input.action?lang=zh_CN)的确认页和预约编号为准，预约成功后开户仍需审核。

## 为什么做这个项目

有一次我一早从深圳赶到香港西九龙，排在第十位，最后还是没拿到号。对需要坐高铁、订酒店的人来说，“某天有号”这个信息还差一步。我想出发前就能知道，**自己能到的分行，在自己能到的时间，还有没有号**。

## 功能特性

| 功能 | 怎么用 |
| --- | --- |
| 按日期查全港 | 地点灵活时只选日期和星期，例如接下来两个周六。全港范围包含离岛区。 |
| 按行政区查分行 | 可多选行政区，例如沙田区和九龙城区。留空分行时查所选区的全部分行，指定分行后只查勾选的分行。 |
| 精确到店时间 | 支持 1 至 90 天的日期范围，按香港时间（UTC+8）筛选，包含起止时刻。只想查 10:30 就把起止时间都设为 10:30。 |
| 余号提醒 | 单次检查或每轮结束后等 1、2、5、10 分钟再查。新名额可触发浏览器通知或 SMTP 邮件，同一名额持续可见时去重。 |
| 官网选位 | 在独立银行窗口亲自填写资料、处理条款和验证码，再从面板带入选定的分行时段。 |
| 单次递交与回执（实验性） | 每次自动递交都需明确授权。点击前写入本机锁定记录，仅在同页识别到成功提示与唯一预约编号时显示成功。 |
| 本机存储 | 保存筛选偏好和最近 300 条事件，面板展示最近 24 条。重启后不会自行监控或恢复授权。 |

## 首次安装

准备 Windows、[Python 3.11 或更高版本](https://www.python.org/downloads/windows/) 和 Edge 或 Chrome。使用面板无需配置邮箱或搭建服务器。

1. [下载源码 ZIP](https://github.com/Jennifer-ra/bochk-appointment-assistant/archive/refs/heads/main.zip) 并完整解压到有写入权限的目录。
2. 双击 **`setup.cmd`**，等待出现 `Setup complete`。脚本会创建独立的 Python 环境并安装运行依赖。
3. 双击 **`start.cmd`**，使用自动打开的本机面板。选好日期和时段，先点 **检查一次**，再决定是否 **开始监控**。

运行时请保持电脑唤醒。关闭面板标签页后监控仍会继续。点击「停止监控」可暂停，在命令窗口按 `Ctrl+C` 可退出。遇到启动问题请看[故障排查](docs/GUIDE.md#4-排查启动和连接问题)。

### 从余号到确认

例如你只接受周六 10:30 到 12:00 在沙田办理。选择「按行政区 → 沙田区」，保留周六，设置能出行的日期和时段，再点「检查一次」。

| 面板提示 | 下一步 |
| --- | --- |
| 全港有号 | 当天其他区或时段也可能有号。继续看匹配列表中是否有沙田的分行。 |
| 有匹配 | 名额仍可能变化。先暂停监控，连接官网，填写本人资料后点击「带入官网」，核对再递交。 |
| 部分结果 / 查询异常 | 已查到的部分可以核对，其余情况未知。按面板提示缩小范围或检查官网会话。 |
| 待核对 | 保留原窗口，查看银行页面或通知。请勿重复递交。 |
| 预约成功 | 另存银行确认页，核对编号、姓名、日期、时间与分行，再安排出行。 |

> [!WARNING]
> **检查一次** 只查询余号，不会递交预约。**自动提交一次** 默认关闭，授权后可能产生真实预约。当前仅适配本人使用中国居民身份证开立一般账户的流程。请保持在场，遇到额外验证时由本人处理。详情见[选位、授权和回执恢复](docs/GUIDE.md#2-选择名额和递交)。

## 快速开始（本地开发）

在 Windows PowerShell 中使用 Git 和 Python 3.11+。下列命令直接使用虚拟环境里的解释器。开发依赖已包含运行依赖、pytest 和 Ruff。

```powershell
git clone https://github.com/Jennifer-ra/bochk-appointment-assistant.git
Set-Location bochk-appointment-assistant
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe assistant.py
```

正常启动后会自动打开面板，默认监听 `127.0.0.1:5178`。启动链接含本次会话的密钥，请勿分享。初次运行会自动创建数据目录。修改 Python 后请重启服务。

按 `Ctrl+C` 退出后，可运行以下检查。浏览器测试默认使用 Edge，表单及回执使用离线模拟数据。

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
$env:ASSISTANT_BROWSER_TEST = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

只运行 Python 单元和本机服务测试时可省略设置 `ASSISTANT_BROWSER_TEST`。使用 Chrome、检查前端语法和更新截图的方法见[贡献指南](CONTRIBUTING.md)。更新前先退出助手，在工作区干净时运行 `git pull --ff-only`，再重新安装依赖。

## 配置说明

**默认配置即可查号。** 日期、星期、时段、行政区、检查间隔和通知开关都在面板设置。默认查今天起 14 天内的工作日 09:00 至 12:00，每轮间隔 2 分钟。范围只用于筛选银行已开放的日历。

需要自定义端口、存储位置或邮件提醒时，在项目根目录创建本机配置并重启助手。

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
notepad .env
```

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `ASSISTANT_PORT` | `5178` | 本机端口，范围 1024 至 65535。仅监听回环地址。 |
| `DATA_DIR` | 项目下的 `data/` | SQLite、实例锁和旧版配置所在目录。自定义时建议使用绝对路径。 |
| `MAIL_HOST` | 空 | SMTP 主机名，例如 `smtp.example.com`。 |
| `MAIL_PORT` | `465` | 465 使用 TLS，587 使用 STARTTLS。 |
| `MAIL_USER` | 空 | 邮件服务商提供的 SMTP 用户名。 |
| `MAIL_PASS` | 空 | SMTP 授权码或应用密码。请勿填写银行凭据。 |
| `SENDER` | 空 | 服务商允许的发件邮箱。 |
| `RECEIVERS` | 空 | 收件邮箱，多个地址用英文逗号隔开，收件人彼此可见。 |

- 端口和目录优先读取系统环境变量，其次读取项目 `.env`。可参考[配置模板](.env.example)。
- 邮件配置**整组读取**。先看 `DATA_DIR/config.json` 中的旧版 `email` 对象，其次是系统环境变量，最后是项目 `.env`。任一邮件环境变量存在时，剩余字段也要在系统环境中配置。来源不完整或旧配置损坏时，邮件可能不可用。
- 配好邮件后重启，在面板勾选「同时发送邮件提醒」。配置检查不会发送测试邮件。仅使用浏览器通知时，保持面板打开并允许通知。
- `.env` 和旧版配置含明文信息，请勿提交。存在待核对预约时不要切换数据目录。详见[安全与隐私](SECURITY.md)。

## 项目结构

```text
bochk-appointment-assistant/
├── assistant.py                     # Flask 本机 API、Waitress 服务和启动入口
├── setup.cmd / start.cmd            # Windows 安装与启动
├── requirements*.txt                # 运行依赖、开发工具和旧版兼容入口
├── .env.example                     # 可选配置模板
├── src/
│   ├── assistant_service.py         # 监控任务、暂停、通知和单次授权
│   ├── preferences.py               # 日期、时段和地点规则
│   ├── districts.py / branches.py   # 行政区与分行目录
│   ├── slots.py / monitor.py        # 只读余号查询与官网字段解析
│   ├── official.py / receipt.py     # 独立浏览器与预约编号识别
│   ├── ledger.py / instance.py      # SQLite 记录、防重与单实例锁
│   └── config.py / send_email.py    # 本机配置与 SMTP
├── templates/                       # 面板 HTML
├── static/                          # 原生 JavaScript 与 CSS
├── tests/                           # 规则、服务、离线浏览器和回归测试
├── docs/                            # 指南、技术审查与演示图
├── .github/                         # CI、依赖更新与 Issue / PR 模板
└── data/                            # 首次启动生成，默认由 Git 忽略
```

[技术设计与验证范围](docs/ASSISTANT-REVIEW.md) · [更新记录](CHANGELOG.md) · [Windows CI](https://github.com/Jennifer-ra/bochk-appointment-assistant/actions/workflows/ci.yml)

## 一起维护

银行页面和分行信息会变化。发现问题时，最有帮助的是**面板提示、操作顺序和脱敏后的复现条件**。请勿发布证件、验证码、回执或银行页面截图。

- [反馈问题或建议](https://github.com/Jennifer-ra/bochk-appointment-assistant/issues/new/choose) · 例如某种日期范围下没有显示预期结果。
- [Fork 项目](https://github.com/Jennifer-ra/bochk-appointment-assistant/fork) · 首次贡献可以从补一个筛选边界测试、校对分行目录或改进故障排查开始。参考[贡献指南](CONTRIBUTING.md)。
- 如果它帮你少跑了一趟，欢迎点一个 Star，或关注维护者 [@Jennifer-ra](https://github.com/Jennifer-ra)。

## 来源与许可

本项目基于 [wsbjj/bochk_monitor_web](https://github.com/wsbjj/bochk_monitor_web/tree/17898bafb72715fd692fb281d02bb324f2fed77b) 二次开发，沿用分行和行政区目录，改写了查询、配置与通知逻辑。感谢原作者及贡献者。

本地版增加了时段筛选、独立浏览器、单次授权、回执核对和防重复提交。遵循 [MIT 许可](LICENSE)。使用时请遵守银行网站规则，遇到限流或额外验证请暂停并转到官网处理。
