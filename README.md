# LogPilot Agent

## LogPilot Studio 1.0 · 安全日志映射与告警回归验证

设备升级后，新旧规则都报出两个源地址，就能批准变更吗？用 16 条合成日志回放一次动作映射反转，找出漏报和误报的地址，再追溯到原始字段。

**[项目交付报告（PDF，18 页）](LogPilot_Studio_V1.0_项目交付报告.pdf)**　·　[三分钟演示](https://github.com/attck0db-xx/logpilot-agent/blob/9b2e59266e978380c48c9f2b9b9c25b94f551238/docs/studio/DEMO.md)　·　[开发与使用手册](https://github.com/attck0db-xx/logpilot-agent/blob/9b2e59266e978380c48c9f2b9b9c25b94f551238/docs/studio/MANUAL.md)　·　[源码快照](https://github.com/attck0db-xx/logpilot-agent/tree/548304067f5895f03dcd13265a5f1e095568d6ca)　·　[结项复验](docs/reports/2026-12-26-v1.0-studio-handoff.md)

**运行 Studio**　从上面的源码快照选择 **Code → Download ZIP**。解压后在含 `studio.py` 的目录运行 `python3 studio.py`，打开 [本机工作台](http://127.0.0.1:8765/)。也可运行 `python3 scripts/build_studio.py`，在 `dist/` 得到离线 HTML 和 Colab 笔记本。需要 Python 3.11+，内置演示无需模型密钥。

`main` 保留早期命令行实验和 Pocket 工具包。Studio 的运行源码与手册链接指向验收时的固定提交，报告中提到的独立演示包单独留存。Pocket 的 MIT 许可仅覆盖其独立工具包。

## LogPilot Pocket 1.4.1 · Syslog 字段助手

贴一条防火墙日志，在本机区分源地址和 NAT 转换地址，核对字段映射，再复制脱敏 JSON、正则、Splunk 或 Grok 提取式。可选的 AI 建议能解释字段、提供告警设计思路，映射变更由你确认。

**[下载完整工具包（ZIP）](https://raw.githubusercontent.com/attck0db-xx/logpilot-agent/main/tools/logpilot-pocket/downloads/LogPilot_Pocket_1.4.1.zip)**　·　[安装与源码](tools/logpilot-pocket/)　·　[在线阅读 PDF](tools/logpilot-pocket/docs/LogPilot_Pocket_Manual_1.4.1.pdf)　·　[文字版手册](tools/logpilot-pocket/docs/MANUAL.md)

**第一次用**　解压完整包，双击 `offline/LogPilot_Pocket.html`，选择「防火墙 · NAT 溯源」。本地体验无需账号、密钥或 Python。要用 AI 建议，请按[安装说明](tools/logpilot-pocket/README.md)加载解压后的 `Chrome/` 文件夹。

[![合成日志示例，左右对照源地址与 NAT 转换地址](tools/logpilot-pocket/preview.png)](tools/logpilot-pocket/)

[Pocket 独立工具包的 MIT 许可](tools/logpilot-pocket/LICENSE) 仅适用于该工具包。仓库内的主项目保留原有授权状态。

---

## LogPilot Agent · 日志回归实验

Syslog parsing, ECS normalization and alert regression testing for security operations.

**0.1.0 · 安全日志接入与告警回归实验**

如果设备升级后解析成功率仍然是 100%，如何证明「拒绝连接」没有被误判为「放行」？这个项目把日志解析、字段归一化和告警回放分开验证。使用 10 条虚构防火墙日志、一个模拟手册与两个固件版本。

## 第一次运行

在仓库根目录使用 Python 3.11 或更新版本，推荐 3.12。使用标准库和 CPU，无需下载模型或提供密钥。

```bash
python3 --version
python3 -m unittest discover -s tests -v
python3 -m logpilot demo
```

0.1.0 包含 15 项测试。在现有环境中，直接运行上面三条命令即可。也可以把 [演示笔记本](notebooks/LogPilot_Quickstart.ipynb) 上传到 [Google Colab](https://colab.research.google.com/)，在 CPU 环境全部运行。笔记本包含完整样本和核心逻辑，无需访问私有仓库。

| 方案 | 结构解析 | 动作已赋值 | 标注动作正确 | 预期告警源命中 | 待核行号 |
| --- | --- | --- | --- | --- | --- |
| 旧配置 | 10/10 | 6 | 6/9 | 1/2 | 6、7、9、10 |
| 误映射反例 | 10/10 | 9 | 6/9 | 1/2 | 10 |
| 候选配置 | 10/10 | 9 | 9/9 | 2/2 | 10 |

两个版本的拒绝动作分别是 deny 和 block。旧配置没有覆盖 block，反例将其误填为放行，修正后才找回第二个告警源。第 10 行 inspect 尚无含义依据。误映射反例故意绕过手册校验，用来展示错误配置的影响。

## GitHub 与 Codex Cloud

1. 在 GitHub 创建个人私有仓库 `logpilot-agent`，勾选 README，选择 Python 的忽略模板，许可证可留空。
2. 解压项目，打开最内层包含 `logpilot.py` 的目录。在 GitHub 使用 Add file → Upload files 上传目录内的文件和子目录。已有 Python 忽略模板时跳过 .gitignore。需保留原有 README 时也跳过同名文件。合并到默认分支后确认根目录能直接看到 `AGENTS.md`、`logpilot.py` 和 `tests`。
3. 在 Codex 选择 Work in → Cloud → Create environment，连接 GitHub 并选中该仓库，点击 Get started。环境命名为 `logpilot-agent`，个人使用选 Only me。保留默认运行镜像，确认 Python 3.11+，不填密钥或环境变量，不需要开放公共互联网。安装脚本可留空。
4. 在环境配置对话中运行上面的三条命令。检查设置报告，保存并 Publish。此处发布的是可复用环境。新任务选这个环境，再执行下方任务。

### 第一个 Codex 任务

```text
先阅读 AGENTS.md 和 README.md。核对项目工作目录，执行 python3 --version、
python3 -m unittest discover -s tests -v 和 python3 -m logpilot demo。
如果仓库只有初始化文件，请报告缺少的文件，别生成虚假测试结果。
跑通后请解释第 6 行日志的解析、归一化和告警过程，以及为什么第 10 行必须人工复核。
先不要改代码。给我一条现场演示可以验证的结论。
```

## 用 Codex 做一次真实的候选映射

先执行 `python3 -m logpilot brief`，复制输出到新的 Codex 对话，只提供这份任务。将结果按原样保存到临时的 `draft.json`，然后在项目根目录执行以下命令。也可直接使用笔记本第 4 节的输入框。

```bash
python3 -m logpilot check draft.json
```

`check` 检查 JSON、枚举、手册引用及回放结果。退出码 0 表示达到本组送审条件，1 表示回放不合格，2 表示输入或配置错误。它不会修改线上规则。预置示例可用 `python3 -m logpilot check examples/candidate.json` 验证。

## 阅读代码的顺序

| 文件或函数 | 要回答的问题 |
| --- | --- |
| [原始样本](examples/firewall.syslog) 与 [手册](examples/manual.json) | 怎样区分上报设备和通信源 IP？ |
| [logpilot.py](logpilot.py) 的 parse_line、parse_batch | 如何拆分时间、头部、正文并隔离异常行？ |
| normalize、candidate | 如何保留厂商原值，拒绝缺少依据的映射？ |
| alert_sources、replay | 归一化差异如何影响告警？ |
| [固定预期](examples/expected.json) 与 [单元测试](tests/test_logpilot.py) | 遇到小版本更新时，如何避免旧行为回退？ |

单独运行 `python3 -m logpilot parse examples/firewall.syslog` 可查看每条基线解析结果。支持固定头部与键值正文的示例子集，忽略未用的附加字段。自备合成数据也可用 parse，check 和 demo 只对应固定标注集。实验用扁平字段路径展示部分 ECS 字段，不声称支持完整 RFC 或 ECS。

告警口径为按事件时间排序，连续 60 秒内同一源 IP 出现至少 3 条已拒绝事件，含 60 秒边界。按源去重。样本假设每行代表独立事件。尚未实现采集去重或生产级实时窗口。

## 下一步

第一项建议变更是支持同一虚构厂商的 v3 字段别名。为 src_ip、dst_ip 添加明确的版本映射。字段冲突应转人工。旧版测试与既有标注不变。之后再扩展手册检索、Agent 自动调用本地工具和失败复测。当前为离线工具与人工转交 Codex 的工作流，尚未接入运行时模型、付费 API 或真实 SIEM。演示数据不能证明生产准确率或工时节省。

- [Codex Cloud 环境配置](https://learn.chatgpt.com/docs/environments/cloud-environments)
- [ECS 日志字段](https://www.elastic.co/docs/reference/ecs/ecs-log)
- [ECS 事件类型](https://www.elastic.co/docs/reference/ecs/ecs-allowed-values-event-type)
