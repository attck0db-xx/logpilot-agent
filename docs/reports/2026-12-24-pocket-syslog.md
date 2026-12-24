# LogPilot Pocket 1.0 · 单条 Syslog 字段助手

**结论**　已生成浏览器单文件和 Chrome MV3 扩展包。124 项原有 Python 测试和 17 项新增 Node 测试通过，0 失败，0 跳过。单文件与扩展解压页均完成浏览器交互回归。扩展在完整 Chrome 中的安装、真实端侧模型和目标 SIEM 语法仍待实测。

**复核范围**　2026-12-24，`feature/pocket-syslog`，基于 #6 的 `feature/v1.0-studio` 提交 `548304067f5895f03dcd13265a5f1e095568d6ca`。本次使用 Python 3.12.16、Node.js 24.24.0 和无头 Chromium 143.0.7499.0。独立工具未改动主程序、旧样本、标注或笔记本。

## 改动与样例

- `pocket/engine.js` 识别常见 Syslog 报头、KV、扁平 JSON 和部分 SSH 消息，重建脱敏摘要并校验提取位置。显式别名和类型检查提供重点建议，字符近邻推断保留为待核建议。
- `pocket/index.html`、`pocket/pocket.css`、`pocket/ui.js` 负责交互、键名编辑、脱敏 JSON、映射字典及三种候选提取式。端侧模型为选用功能，需已就绪且由用户主动确认。只传字段名、类型和编号，不传原始值。
- `pocket/manifest.json`、`pocket/launch.js` 定义 MV3 扩展，从工具栏打开独立页，无内容脚本、主机权限或页面读取权限。
- `scripts/build_pocket.py` 生成带内联脚本哈希策略的 HTML 和带图标的 ZIP。`tests/pocket.test.js` 与 `scripts/check_pocket_ui.py` 提供回归测试。更新 `README.md` 与 `pocket/README.md` 并新增本报告。

输入合成日志 `srcip=192.0.2.15 dstport=443 rule_rc=K4`，源地址替换为 `<IP_01>`，建议对应 `source.ip`。端口需为 0 至 65535 的整数。动作码缺少语义依据，保持待核，用户可手动指定 `custom.rule_rc`。如正文和备注中同时出现可匹配的同名字段，只禁用不确定的提取项。

## 本次验收

| 命令或检查项 | 实测结果 |
| --- | --- |
| `python3 -m unittest discover -s tests` | 改动前后均为 124 项通过 |
| `python3 -m logpilot demo` 及 `python3 -m logpilot check examples/candidate.json` | 原有 CLI 通过，候选可送审 |
| `node --test tests/pocket.test.js` | 17 项通过，包括重复键、嵌套伪匹配、凭据、空值、IPv6、SSH、模型之外的本地推断、插件点击模拟 |
| `python3 scripts/build_pocket.py` | 两次构建逐字节一致。ZIP 完整，图标尺寸、源码和资源路径核验通过 |
| `python3 scripts/check_pocket_ui.py --chromium /tmp/chromium` | 另需 Playwright，可改成本机浏览器路径。两份页面各验证 4 个示例、6 种宽度、5 种下载、单字段复制、文件导入、自定义字段、异常返回和清空。请求记录中无网络访问 |
| 隐私检查 | 浏览器脚本用模拟剪贴板复核复制内容，确认合成日志中的敏感标记未进入模型请求、五种导出和脱敏文本。多余的自由文本不回显，原始键名在规则与字典中保留，仍需人工复核 |

## 边界与后续

- 首轮浏览器检查中，测试备注含另一处 src，触发预期的歧义保护。已改用无冲突字段测试复制，并验证 src 被禁用。文件加载检查改用界面状态断言，避免放宽 CSP。
- 测试机仅有无头浏览器，扩展服务工作线程未加载，完整 Chrome 下载受限。因此分别验证扩展解压后的页面、清单和模拟工具栏事件。模型接口为模拟成功、失败与不可用场景，未验证真实 Gemini Nano 输出。
- 浏览器以 JavaScript 验证当前样本的正则捕获位置。Splunk SPL1、Grok 尚未在目标产品内运行，不能据此直接上线。下一步优先对允许安装扩展的桌面 Chrome 做真实安装与模型可用性验证。
