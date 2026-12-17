# 参与开发

欢迎改进筛选体验、分行目录和官网格式兼容性。变更较大时，建议先在 [Issues](https://github.com/Jennifer-ra/bochk-appointment-assistant/issues) 说明使用场景和预期行为。

## 本地验证

使用 Windows、Python 3.11+、Edge 和 Node.js。Fork 后克隆自己的仓库，在 PowerShell 运行以下命令。

```powershell
.\setup.cmd
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
node --check static/assistant.js
$env:ASSISTANT_BROWSER_TEST = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

不设置 `ASSISTANT_BROWSER_TEST` 时跳过浏览器测试。使用 Chrome 时将 `TEST_CHANNEL` 设为 `chrome`。银行表单通过断网浏览器上下文拦截请求返回合成页面。本地面板测试只连接回环地址，SMTP 使用模拟对象。禁止用真实客户信息或占用真实名额做测试。

如需更新演示图，在浏览器测试前额外设置 `$env:ASSISTANT_SCREENSHOT = "1"`。测试会写入 `data/desktop.png` 和 `data/mobile.png`。人工检查后按需替换 `docs/images/` 中的图片。不要提交整个 `data/` 目录。

## 从哪里改

| 目标 | 入口 |
| --- | --- |
| 时间、星期、行政区、分行 | `src/preferences.py`、`src/districts.py`、`src/branches.py` |
| 官网日历与余号 | `src/slots.py`、`src/monitor.py` |
| 浏览器控件与成功页 | `src/official.py`、`src/receipt.py` |
| 调度、暂停、恢复 | `src/assistant_service.py` |
| 单实例、防重、存储 | `src/instance.py`、`src/ledger.py` |
| SMTP | `src/config.py`、`src/send_email.py` |
| 本机面板 | `assistant.py`、`static/`、`templates/` |

## 维护文档

- 中英文首页共用安装命令、配置含义和实验性功能边界。用户可见的变化同时记录在 [CHANGELOG](CHANGELOG.md)。
- `tests/test_documentation.py` 检查本地文档链接、示例配置和分行目录的完整性。新增环境变量时请同步模板和 README。
- 用户反馈真实页面差异时，只提取必要的字段名和状态，手写合成数据。通过失败用例重现，再提交修复及正常路径测试。

## 提交前

- 一次 PR 解决一个问题。说明复现步骤、测试命令和用户可见变化。
- 页面适配请提供最小的虚构 HTML 或 JSON，同时覆盖正常和失败流程。不要上传真实表单、HAR、账号、回执或密钥。
- 只读路径不得递交。自动递交必须保留本次授权、提交前核对和持久化防重。结果不明时先暂停核对。
- 不合并绕过银行验证、规避限流、批量占位或代填他人身份资料的功能。
- 相关行为变化时同步更新 [README](README.md)、[使用指南](docs/GUIDE.md) 和测试。

贡献受本项目 [MIT 许可](LICENSE) 约束。安全问题请查看[安全说明](SECURITY.md)。
