# Pocket 1.0 / 1.1 · Chrome 工具包归档与面试演示

**结论**　已整理离线版、可选 AI 版和一份三分钟演示稿。两个包均可从现有源码复现。全仓库单元测试 156 项通过，0 失败，0 跳过。接口联调使用本机模拟服务，未调用真实模型。

**复核范围**　2026-12-24，在 `feature/pocket-toolkit` 上基于 [#8](https://github.com/attck0db-xx/logpilot-agent/pull/8) 的 `feature/pocket-model-api` 提交 `a7062f9d83e915bf5b40fc9e410cedafef066a19`。构建前逐一核对了 79 个 Git 文件对象。环境为 Linux、Python 3.12.16、Node.js 24.24.0、无头 Chromium 143。沿用现有插件实现、标注及工作台，没有更改业务逻辑。

## 本次改动

- [项目首页](../../README.md) 增加工具包、讲稿和源码入口。
- [工具包说明](../../tools/logpilot-pocket/README.md) 记录安装路径、数据范围、构建方法和 SHA-256。目录内的 `LogPilot_Pocket_Chrome.zip` 和 `LogPilot_Pocket_AI.zip` 是可还原的安装包，`preview.png` 是离线扩展解压页的实测截图。
- [演示稿](../../tools/logpilot-pocket/demo.md) 包含两组独立演示和一张真实模型待测表。本报告记录归档范围。

内置样本中 `srcip=192.0.2.10` 与 `source_ip=192.0.2.99` 竞争同一目标，均取消预选。初始字典只有时间、目的地址和目的端口。手动填入 `custom.rule_rc` 后增加一项映射，未解释 K4 的动作含义。

## 验收证据

以下均为本次运行结果。浏览器脚本依赖 Playwright，模拟 Colab 回调另需 IPython。浏览器路径按本机情况替换。

| 命令或检查项 | 结果 |
| --- | --- |
| `python3 -m unittest discover -s tests -v` · `node --test tests/pocket.test.js` | Python 139 项、Node.js 17 项通过 |
| `python3 -m logpilot demo` · `python3 -m logpilot check examples/candidate.json` | 均退出 0，候选可送审 |
| `python3 -m logpilot repair-map` | 紧凑格式开发集 18/36 → 30/36 → 36/36，独立终验 36/36，未发布 |
| `python3 scripts/build_pocket.py` · `python3 scripts/build_pocket_ai.py` | 两次构建的两个 ZIP 分别逐字节相同，解压完整性通过。AI 包与此前交付的 ZIP 相同 |
| 解压归档的两个 ZIP，在无头浏览器中打开各自的扩展页面，按讲稿检查映射表与新样本 | 两版均与讲稿内的 JSON 一致。新样本前三个字段待确认，token 锁定。未产生外部请求 |
| `python3 scripts/check_pocket_ui.py --chromium /tmp/chromium` | 离线 HTML 和扩展页面通过，覆盖 4 个样本、6 个视口宽度及 5 种下载 |
| `python3 scripts/check_pocket_ai.py --chromium /tmp/chromium` | 模拟服务核对发送字段、人工采用、认证失败及断开会话，通过 |
| `python3 scripts/check_studio_ui.py --chromium /tmp/chromium --colab` | 本地、离线和模拟 Colab 三种模式均通过，覆盖 6 页、4 个视口宽度 |
| `studio.quality_scenario(None)` 和 `studio.quality_scenario("inverted")` | 两组均为 2 个告警源，候选漏报 .31、误报 .41，精确率和召回率各 50% |

## 限制与下一步

- 本次自动化检查打开了解压后的页面，未在完整 Chrome 上执行安装或实测扩展跨源权限，未连接生产 SIEM 或托管 Colab。截图和指标均来自合成案例。
- 下一步按演示稿记录真实模型的增量建议与人工采纳理由。先核对可发送的键名，记录中不放凭据和真实业务日志。
