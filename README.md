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
  简体中文 · <a href="README.en.md">English</a> · <a href="docs/GUIDE.md">使用指南</a> · <a href="CONTRIBUTING.md">参与开发</a> · <a href="https://github.com/Jennifer-ra/bochk-appointment-assistant/issues/new/choose">反馈问题</a>
</p>

这是一款在 Windows 本机运行的中银香港开户预约助手。按日期查全港，或圈定行政区和分行，再按星期和到店时间筛选。**默认只提醒**，启动时不会查询或递交。

![到港预约的本地面板，左侧选择日期和时间，右侧显示分行余号和查询记录](docs/images/desktop.png)

*上图来自离线测试，日期、分行余号均为演示数据。另见[按行政区筛选的窄屏界面](docs/images/districts.png)。*

> [!IMPORTANT]
> 个人维护的非官方项目，与中银香港无隶属关系。自动递交和回执识别处于实验阶段，只在模拟表单上完成过端到端验证。请以[银行官网](https://transaction.bochk.com/whk/form/openAccount/input.action?lang=zh_CN)的确认页和预约编号为准，预约成功后开户仍需审核。

## 为什么做这个项目

有一次我一早从深圳赶到香港西九龙，排在第十位，最后还是没拿到号。对需要坐高铁、订酒店的人来说，“某天有号”这个信息还差一步。我想出发前就能知道，**自己能到的分行，在自己能到的时间，还有没有号**。

因此，助手会分别显示全港日历、符合条件的分行时段，以及递交后的回执状态。你可以从下面三种用法开始。

| 你的计划 | 怎么设置 |
| --- | --- |
| 只有周六有空，地点灵活 | 选择「按日期」，只保留周六，设定可以到店的时段。全港范围含离岛区。 |
| 想在沙田或九龙城办理 | 选择「按行政区」，勾选两个区。留空分行可查两区全部分行。 |
| 只接受某一天的 10:30 | 起止日期选同一天，起止时间都填 10:30，确保勾选对应星期。 |

## 快速开始

准备 Windows、[Python 3.11 或更高版本](https://www.python.org/downloads/windows/) 和 Edge 或 Chrome。无需服务器、Docker 或银行登录凭据。

1. [下载源码 ZIP](https://github.com/Jennifer-ra/bochk-appointment-assistant/archive/refs/heads/main.zip) 并完整解压。
2. 首次使用时双击 **`setup.cmd`**，等待出现 `Setup complete`。脚本会创建独立 Python 环境并安装依赖。
3. 双击 **`start.cmd`**，浏览器会打开本机面板。选好日期后点 **检查一次**，确认结果再决定是否开始监控。

<details>
<summary>使用 Git 和 PowerShell 安装</summary>

```powershell
git clone https://github.com/Jennifer-ra/bochk-appointment-assistant.git
cd bochk-appointment-assistant
.\setup.cmd
.\start.cmd
```

更新前请退出助手，在没有本地修改的情况下执行 `git pull --ff-only`，再运行 `.\setup.cmd`。

</details>

运行期间请保持电脑唤醒。**关掉浏览器标签页后监控仍会继续**。在面板点击「停止监控」，或在命令窗口按 `Ctrl+C` 退出程序。

## 如何判断结果

| 面板提示 | 你可以做什么 |
| --- | --- |
| 全港有号 | 查看是否匹配你的时间、行政区和分行。 |
| 有匹配 | 核对交通时间，暂停监控，连接官网并选择「带入官网」。余号会变化。 |
| 部分结果 / 查询异常 | 尚未查完或无法确认。缩小范围或检查官网会话。 |
| 待核对 | 暂停重复操作。核对银行页面或通知，保留原窗口读取回执。 |
| 预约成功 | 另存银行确认页，核对编号、姓名、日期、时间与分行，再安排出行。 |

「检查一次」只读。连续监控默认每两分钟检查一次，可开启浏览器或 SMTP 提醒。需要递交时，个人资料、条款和验证码在独立的银行窗口内由本人处理。可选的「自动提交一次」需要当次授权，命中后**可能产生真实预约**。

- [查询、手动选位、授权与异常恢复](docs/GUIDE.md)
- [隐私、安全与问题报告](SECURITY.md)
- [技术设计和验证范围](docs/ASSISTANT-REVIEW.md)

## 一起维护

银行的页面和分行信息会变化。最有帮助的反馈包括**面板提示、操作顺序和脱敏后的复现条件**。请勿发布证件、验证码、回执或银行页面截图。

- 如果遇到问题，欢迎[提交 Issue](https://github.com/Jennifer-ra/bochk-appointment-assistant/issues/new/choose)。
- 想改进项目，可以从[贡献指南](CONTRIBUTING.md)开始。当前优先关注官网格式变化、分行目录更新和通知可用性。
- 如果它帮你少跑了一趟，欢迎点一个 Star，或关注维护者 [@Jennifer-ra](https://github.com/Jennifer-ra)。

## 来源与许可

本项目基于 [wsbjj/bochk_monitor_web](https://github.com/wsbjj/bochk_monitor_web/tree/17898bafb72715fd692fb281d02bb324f2fed77b) 二次开发，沿用分行和行政区目录，改写了查询、配置与通知逻辑。感谢原作者及贡献者。

本地版增加了时段筛选、独立浏览器、单次授权、回执核对和防重复提交。遵循 [MIT 许可](LICENSE)。使用时请遵守银行网站规则，遇到限流或额外验证请暂停并转到官网处理。
