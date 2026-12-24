# logpilot-agent
Syslog parsing, ECS normalization and alert regression testing for security operations.

**0.2.1 · 安全日志接入与告警回归实验**

如果设备升级后解析成功率仍然是 100%，如何证明「拒绝连接」没有被误判为「放行」？这个项目把日志解析、字段归一化和告警回放分开验证。使用 10 条虚构防火墙日志、一个模拟手册与两个固件版本。

## 第一次运行

在仓库根目录使用 Python 3.11 或更新版本，推荐 3.12。使用标准库和 CPU，无需下载模型或提供密钥。

```bash
python3 --version
python3 -m unittest discover -s tests -v
python3 -m logpilot demo
```

0.2.1 共 46 项测试，其中 4 项覆盖数字开头的 RFC 3164 程序名。也可以把 [演示笔记本](notebooks/LogPilot_Quickstart.ipynb) 上传到 [Google Colab](https://colab.research.google.com/)，在 CPU 环境全部运行。笔记本包含完整样本和核心逻辑，无需访问私有仓库。

| 方案 | 结构解析 | 动作已赋值 | 标注动作正确 | 预期告警源命中 | 待核行号 |
| --- | --- | --- | --- | --- | --- |
| 旧配置 | 10/10 | 6 | 6/9 | 1/2 | 6、7、9、10 |
| 误映射反例 | 10/10 | 9 | 6/9 | 1/2 | 10 |
| 候选配置 | 10/10 | 9 | 9/9 | 2/2 | 10 |

两个版本的拒绝动作分别是 deny 和 block。旧配置没有覆盖 block，反例将其误填为放行，修正后才找回第二个告警源。第 10 行 inspect 尚无含义依据。误映射反例故意绕过手册校验，用来展示错误配置的影响。

## V0.2.1 多格式解析

在仓库根目录运行。第一条命令的完整输出见 [逐行输入与解析结果](examples/mixed.output.json)，第二条会输出五条错误记录并以状态码 1 结束。

```bash
python3 -m logpilot parse-auto examples/mixed.txt --csv-header device,user,group
python3 -m logpilot parse-auto examples/invalid.txt --csv-header device,user,group
```

也可直接使用 [log_formats.py](log_formats.py)。以下代码可在 Colab 演示第 5 节运行后使用（省略 import）。

```python
from log_formats import parse_record, parse_records

row = parse_record('action=deny note="规则 A"')
rows = parse_records(['VPN,alice', '未知', '{"risk":3}'], csv_header=["device", "user"])
assert rows[1]["line_no"] == 2 and rows[1]["status"] == "error"
assert rows[2]["fields"]["risk"] == 3
```

### CSV 和 KV 怎么选

混合文件使用默认的 `--format auto`。已知整份文件是 CSV 时使用 `--format csv`，每行都交给 CSV 解析器，包括以 `键名=` 开头的行。表头参数 `--csv-header` 只提供列名并校验列数，不切换模式。空行、列数不符和非法引号仍按行报错，不会切换到 KV 重试。

使用 [两条合成 VPN 记录](examples/ambiguous.csv) 对照运行。

```bash
python3 -m logpilot parse-auto examples/ambiguous.csv --csv-header device,user,group
python3 -m logpilot parse-auto examples/ambiguous.csv --format csv --csv-header device,user,group
```

| 输入 | 自动模式 | 显式 CSV 模式 |
| --- | --- | --- |
| `device=VPN,alice,ops` | 按 KV 保留整个值 `VPN,alice,ops`，提示也可能是 CSV | 三列，首列为 `device=VPN` |
| `"device=VPN",alice,ops` | 三列，首列为 `device=VPN` | 三列，首列为 `device=VPN` |

Python 单行和批量接口均接受 `mode="auto"` 或 `mode="csv"`。两条记录的 `raw` 和行号各自保留。

```python
from log_formats import parse_record, parse_records

lines = ['device=VPN,alice,ops', '"device=VPN",alice,ops']
rows = parse_records(lines, csv_header=["device", "user", "group"], mode="csv")
assert rows[0]["fields"] == rows[1]["fields"] == {
    "device": "device=VPN", "user": "alice", "group": "ops"
}
assert parse_record("service started, waiting")["warning"]
assert parse_record("group=dev,ops action=allow")["fields"]["group"] == "dev,ops"
```

检查 JSON 中的 `warning` 可找出需要人工复核的行。没有提示时该字段为 `null`，提示本身不改变 `status`、`error` 或退出码。

- 自动模式下，单个未加引号的 KV 值含逗号时，保留 KV 并提示可能是 CSV。多个键值对、带引号的 KV 值和 Syslog 正文仍按原规则提取。
- 没有提供表头且没有双引号包围的列时，自动模式仅凭逗号推断 CSV。例如 `service started, waiting` 会保留两列并提示可能是普通文本。确认来源后再使用这些列。

### 自动识别与输出

每个物理行对应数组中的一条记录。raw 保存去掉行尾换行符的原文。format 按行首的 JSON 标记、键名加等号、Syslog 优先级或月份依次判断，最后用逗号识别 CSV。已识别的格式解析失败时直接报错，避免把损坏的 JSON 当作 CSV。

Syslog 将时间、主机等写入 header，保留正文 body，按 body_format 提取 JSON 对象或 KV。普通正文以 message 保存。fields 保留原始键名，JSON 保留类型，KV 和 CSV 保留字符串。结构成功只表示可提取，缺少业务字段不会自动补齐。原有 parse 命令仍单独执行 FLOW 校验与 ECS 映射。

以下摘自 [合成输入](examples/mixed.txt)，仅列出部分输出字段。

| 来源 | 输入 | 格式 | 输出摘录 |
| --- | --- | --- | --- |
| EDR | `{"device":"EDR","Process.Name":"示例.exe","risk":3,"tags":["演示"]}` | json | `{"Process.Name":"示例.exe","risk":3}` |
| 防火墙 | `device=firewall src=192.0.2.9 action=deny note="规则 A=1"` | kv | `{"action":"deny","note":"规则 A=1"}` |
| VPN | `VPN,alice,"杭州,研发"` | csv | `{"device":"VPN","user":"alice","group":"杭州,研发"}` |
| Linux | `<34>Oct  7 09:12:00 lab-linux sshd[42]: session opened` | rfc3164 | `{"message":"session opened"}` |
| WAF | `<134>1 2026-05-01T12:30:00Z lab-waf waf - HTTP [lab@123 id="A B"] {"path":"/示例","status":403}` | rfc5424 | `{"path":"/示例","status":403}` |

status 为 ok 或 error。失败时 error 给出原因，line_no 从 1 开始，空行也计数。例中 [异常样本](examples/invalid.txt) 第 1 行缺少一列，第 2 行缺值，第 3 行 JSON 损坏，第 4 行缺时区，第 5 行格式未知。命令全部成功返回 0，有行失败返回 1，文件读取失败返回 2。

### 边界

- 输入为 UTF-8 单行记录，批量结果驻留内存。JSON 顶层仅支持对象。KV 使用空白分隔，带空格的值需加引号，重复键报错。
- CSV 使用逗号、双引号和外部列名，未指定时生成 column_1 等。文件首行也作为数据。无法仅靠标点或匹配的列数确定文本来源。
- RFC 3164 不推断年份或时区。支持 `sshd[42]:`、`3proxy[42]:` 等带 PID 的标签。程序名可有前导数字，随后须有英文字母或下划线。无 PID 时，程序名后需要冒号、空格或制表符及非空正文，例如 `3proxy: user=alice`。纯数字前缀 `123: value`、`user:alice`、IPv6 地址和 URL 会完整留在正文中。
- RFC 5424 支持版本 1，结构化数据保留为原文。仅做基础格式检查，未覆盖完整 RFC。未知动作仍按原流程人工复核。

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
