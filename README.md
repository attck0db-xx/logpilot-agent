# LogPilot Agent

**[Pocket AI 1.1 · 可配置模型接口](pocket/AI.md)**　运行 `python3 pocket_server.py` 打开本机设置页。支持通义千问、GPT、Ollama 和兼容 Chat Completions 的网关。默认保留本地分析。接口启用后由用户确认发送所选键名和类型。用 `python3 scripts/build_pocket_ai.py` 生成单文件 Python 助手和附 Mac、Windows 启动脚本及 Chrome 扩展的 ZIP。详见 [验收报告](docs/reports/2026-12-24-pocket-ai.md)。

**[LogPilot Pocket · 单条 Syslog 字段助手](pocket/README.md)**　运行 `python3 scripts/build_pocket.py` 即可生成离线单文件和 Chrome 扩展包。支持本地脱敏、字段勾选、映射字典和正则、Splunk、Grok 提取语句。与下方 Studio 独立运行。

**V1.0 · LogPilot Studio 安全运营工作台**

厂商调整日志格式后，告警总数不变，规则就能上线吗？用 16 条合成日志演示一次回退。动作含义反转后仍有两个告警源，却漏报了 `192.0.2.31`，又误报了 `192.0.2.41`。从字段证据追到告警集合，才能解释为什么要退回候选。

## 启动工作台

在含 `studio.py` 的目录执行以下命令。Python 3.11+，只使用标准库，无需 GPU、模型密钥、前端构建或公网分享链接。启动后在本机打开 [LogPilot Studio](http://127.0.0.1:8765/)，按 Ctrl+C 停止。端口占用时可以指定 `--port 8766`。

```bash
python3 studio.py
```

也可以一次生成两份独立演示文件。输出在 `dist/`，重复构建会更新同名文件。

```bash
python3 scripts/build_studio.py
```

| 入口 | 用法 | 范围 |
| --- | --- | --- |
| LogPilot_Studio.html | 下载后用现代浏览器打开 | 只回放 Python 预先计算的样本、初稿和修订次数组合，可记录意见并导出 |
| LogPilot_Studio.ipynb | 上传至 [Colab](https://colab.research.google.com/)，选择全部运行 | 通过当前运行时的 Python 回调接收输入。无 Colab 回调时退回固定示例 |
| 本机服务 | 运行上方命令 | 只监听 127.0.0.1，支持粘贴或上传合成日志及录入候选 JSON |

### 三分钟演示路线

1. **运营总览 → 日志接入**。固定基线中，15/16 条完成结构解析，只有 10 条可进入告警回放。另有 4 条待复核、2 条异常。点第 12 行，查看 `dpt=80` 和 `dst_port=443` 的冲突。换一批日志时，单独计算处理结果，不把自带数据套入标注集。
2. **质量评估**。选择「放行与拒绝反转」查看误报、漏报。改选「遗漏端口冲突」，第 12 行从待复核变成可回放。10 条标注为可回放的记录仍然是 60/60 个字段正确，处置检查却失败。点「基线」和「候选」核对两套字段证据。
3. **AI 映射助手 → Agent 工作台**。换到 NetLab v1 紧凑格式任务。复核调换引用的初稿并交给 Agent。先把上限调到 1 轮，重新运行，看到字段从 18/36 升至 30/36，但多了一个误报，系统转人工。再设 2 轮，第二次纠正动作后达到 36/36，独立终验通过。开发集和终验集分别打分。
4. **审计中心**。查看候选，记录人工意见并导出 JSON。记录只在当前页面内存中保存，刷新即清空。任何操作都不会覆盖正式规则。

### 数据与自动化边界

- 默认使用合成样本和两类可解释的本地修订规则。要接入 Codex，可下载任务文本，手动将返回的声明式 JSON 粘回映射助手。程序不执行模型输出。固定手册仅覆盖 NetLab v1 的 N-01C 补充条款。
- 自带日志限 64 KiB、200 行、UTF-8。CSV 单独填写列名，不带标题行。只用合成数据，Colab 输入会发送到所选运行时。界面不会把上传日志拼入 Codex 任务或审计文件，人工说明请勿包含敏感信息。
- 终验在单次修订流程内有条件执行。启动时自动展示一轮完整的示例流程。离线包内含各预置场景的结果，不能用于保密盲测。当前没有生产发布、用户认证或防篡改审计服务。

### 验证与入口文件

```bash
python3 -m unittest discover -s tests -v
python3 -m logpilot demo
python3 -m logpilot check examples/candidate.json
```

[Python 接口](studio.py) 调用原有解析和评估器。[界面逻辑](studio_ui/studio.js) 负责展示与会话记录。[打包脚本](scripts/build_studio.py) 只嵌入指定文件。原有命令行和 Quickstart 笔记本保留 V0.6 引擎版本。见 [V1.0 验收报告](docs/reports/2026-12-24-v1.0-studio.md)。

浏览器回归为可选开发检查，需单独准备 Playwright 与 Chromium。执行 `python3 scripts/check_studio_ui.py`，可用 `--chromium` 指定浏览器路径。安装 IPython 后可加 `--colab` 检查模拟回调。Google 托管运行时需单独验证。

## V0.6 · 日志映射纠错、审计与独立终验

第一次修订把字段正确数从 18 项提高到 30 项，为什么反而多出一个误报？本版用一份[故意调换两组引用的初稿](examples/revision/seed.json)演示如何发现问题、限制每轮改动、停止重试，并把终验留到最后。

### 快速体验

在含 `logpilot.py` 的目录用 Python 3.11+ 运行。默认只依赖标准库和合成数据。也可以在 Colab 运行[自包含笔记本](notebooks/LogPilot_Quickstart.ipynb)，直接看第 9 节。

```bash
python3 -m logpilot repair-map
python3 -m logpilot repair-map --max-retries 1
python3 -m logpilot repair-map --audit logpilot-audit.jsonl
```

第一条默认用本地规则修订。第二条只给一次机会，预期退出码 1。第三条额外逐行写入 JSONL 审计，已有同名文件时拒绝覆盖。要试自己的初稿，把带条款引用的 JSON 文件作为位置参数，例如 `python3 -m logpilot repair-map examples/onboarding/codex_example.json`。初稿正确时直接进入终验。

| 紧凑格式开发集 | 字段正确 | 误报告警源 | 漏报告警源 | 处理 |
| --- | ---: | ---: | ---: | --- |
| 初稿 | 18/36 | 0 | 1 | 先核对地址方向 |
| 仅改源与目的 IP 引用 | 30/36 | 1 | 1 | 再核对动作含义 |
| 再改放行与拒绝引用 | 36/36 | 0 | 0 | 触发一次终验 |

初稿把三次放行当成拒绝，但也调反了地址方向，错误事件被分散到三个地址。修好地址后，这三条记录在同一源 IP 下达到告警阈值。第二轮纠正动作后，多报和漏报才同时消失。旧格式开发集在三轮中均为 60/60。

### 谁负责修订

- **本地规则**　默认模式只处理 NetLab v1 补充手册能明确证明的两类互换。依据不足则停下，不读取示例答案。它方便离线复现，未自动调用模型。
- **Codex 交互**　在支持交互进程的 Codex 环境中可使用 `$logpilot-map 请按反馈修订 V0.6 故障初稿并复核`。详见[修订流程](.agents/skills/logpilot-map/SKILL.md)。也可运行 `python3 -m logpilot repair-map --interactive`。每轮从标准错误读取 JSON 请求，在标准输入提交一行完整候选，空行转人工，最终报告写入标准输出。Colab 第 9.1 节的「手动回复」提供同样的候选交接。
- **程序复核**　[修订控制器](revision.py)仅把上一稿、手册条款、允许改动的目标和开发集汇总计数交给修订方。请求不含原始日志、告警源、逐行答案或终验数据。模型无权改变重试次数、评估集或正式配置。完整候选仍通过 V0.5 的范围、引用和回放校验。

### 何时必须停止

一次运行最多进行两次修订，初稿算第 0 轮。只有旧集和紧凑格式开发集同时通过后才加载[独立终验输入](examples/revision/final.txt)和[终验标注](examples/revision/final_gold.json)。这 9 条新样本包含乱序 IPv6 事件、时区转换、端口别名冲突、未决动作和非法端口。6 条可回放，2 条待核，1 条应报错。终验仅执行一次，不向修订方返回失败细节。

| 结果中的 reason | 含义 |
| --- | --- |
| `passed` | 全部检查通过，给出人工送审候选，`published` 仍为 false |
| `retry_limit`、`no_evidence` | 预算用尽或依据不足 |
| `duplicate`、`out_of_scope`、`invalid_draft` | 重复提交、越出本轮范围或候选无效 |
| `legacy_regression`、`evaluation_error`、`provider_error` | 原有行为回退、开发评估输入错误或修订接口异常 |
| `final_failed`、`final_unavailable` | 终验不通过或终验数据缺失、重叠、无效，停止且不再请求修订 |

退出码 0 表示可送审，1 表示本轮转人工，2 表示命令行参数、文件或初始化失败。标准输出保留各轮有效引用、变更路径、计数和结论，非法内容不回显。指定 `--audit` 后另存带 UTC 时间的 start、attempt、finish 事件。独占创建防止无意覆盖，不保证防篡改。不要将运行审计上传到仓库。

V0.6 共 109 项测试，其中[修订专项](tests/test_revision.py)新增 17 项。模型和评估器在相同仓库可见，隔离靠数据流和流程约定实现。仅限制单次运行，不能禁止另开进程或直接读取文件。正式环境还需不同身份、独立终验服务和受控存储。所有示例均未连接生产系统。

## V0.5 · 用 Codex 起草带手册引用的 ECS 字段映射

虚构的 NetLab v1 增加紧凑日志格式。旧映射能解析 8 行输入的结构，却无法把其中任何一行直接用于告警回放。给出[合成手册](examples/onboarding/manual.json)和[开发样本](examples/onboarding/dev.txt)的字段摘要后，Codex 起草一份引用清单，Python 负责把条款绑定到字段、验证并离线回放。6 条新格式事件可以回放，另 2 条保留人工复核。原映射未修改。

### 先跑一次

在仓库根目录用 Python 3.11+ 运行以下命令。只依赖标准库。

```bash
python3 -m logpilot map-brief
python3 -m logpilot review-map examples/onboarding/codex_example.json
python3 -m unittest discover -s tests -v
```

- **在 Colab 看演示**　打开[自包含笔记本](notebooks/LogPilot_Quickstart.ipynb)，运行全部单元格，直接看第 8 节。默认回放[本次 Codex 生成的示例](examples/onboarding/codex_example.json)。第 8.2 节可以切换错误配置，第 8.3 节验证测试集覆盖。默认运行不调用外部模型。
- **让 Codex 生成新候选**　在支持仓库技能的 Codex 会话中选择本分支，输入 `$logpilot-map 为 NetLab v1 紧凑导出起草候选并复核`。工作流见 [SKILL.md](.agents/skills/logpilot-map/SKILL.md) 和[官方说明](https://learn.chatgpt.com/docs/build-skills)。新生成依赖可用的 Codex 会话。
- **手动交接**　也可以只把第一条命令的输出发给新的 Codex 对话，保留首份单行 JSON。第 8.1 节设 `use_new_draft=True` 后粘贴，重跑第 8.2 节并选择「当前候选」。在命令行也能用 `python3 -m logpilot review-map draft.json` 处理该文件，或将文件名替换为 `-` 从标准输入读取。

### 模型的权限和验收边界

1. `map-brief` 仅需要本地合成手册和开发样本。发送条款正文、字段名、类型和出现次数。日志中的原始 IP、账号、自由文本、现有映射、测试输入和标注都不写入摘要。手册本身会展示，必须先审查内容。合成日志故意包含一段伪指令，测试确认摘要中没有它。
2. 首份回复限 8192 字节的单个 JSON 对象。模型为 5 个 ECS 目标和 2 个已知动作各选择一个条款编号，另将未决编号放入 `review`。例如 `source.ip` 引用 C15，由程序将 ep_a 加入旧别名集合。C23 描述的 H2 没有最终判断，不能映射为拒绝或放行。
3. [mapping_task.py](mapping_task.py) 拒绝无效范围、重复或虚构引用、类别错配、未知参数和覆盖旧动作。程序从手册取出原名，仅修改内存副本。语义错误可能仍然符合 JSON 和引用格式，必须继续回放。
4. 分别调用 V0.4 评估器核对[历史样本](examples/quality.txt)和[新格式留出样本](examples/onboarding/holdout.txt)。新样本第 7 行是未决动作，第 8 行的新旧源地址冲突。只有两组检查全部符合[历史标注](examples/quality_gold.json)与[新格式标注](examples/onboarding/holdout_gold.json)，才返回可送审配置。退出码 0 为可送审，1 为回放不符合预期，2 为输入、引用或任务范围无效。所有路径都不发布。

### 面试演示 · 引用有效，语义也一定正确吗？

| 候选 | 历史字段检查 | 新格式字段检查 | 新格式告警结果 | 处理 |
| --- | --- | --- | --- | --- |
| 本次示例 | 60/60 | 36/36 | 命中 192.0.2.71 | 可送审 |
| 动作反转 | 60/60 | 30/36 | 漏报 .71，误报 .81 | 退回 |
| 源目的互换 | 60/60 | 24/36 | 漏报 .71 | 退回 |
| 伪造条款 C99 | 未运行 | 未运行 | 引用无效 | 提前退回 |

固定 H2 待核，只在字段和已知动作各自类别中重排条款，共 5! × 2! = 240 种。旧集不涉及新别名，240 种全部通过。新旧集共同验收只通过 1 种。这是[回归检查](tests/test_mapping_task.py)的区分能力实验，没有调用模型 240 次，不能用来估算真实模型准确率。

本版范围限 NetLab v1 的 N-01C 补充手册。手册按条款人工整理，未实现任意 PDF 理解或生产日志自动接入。同一仓库里存放了候选示例和标注。生成摘要时不读取它们，但仓库访问者能阅读这些文件。严格盲测需另行隔离生成与评分环境。V0.5 共 92 项测试。

## V0.4 · 日志质量评估与告警回放

两套映射都报出 2 个源 IP，其中一套漏掉了一个该报的来源，又多报了另一个。这是一个可复现的离线实验。运行[自包含笔记本](notebooks/LogPilot_Quickstart.ipynb)后看第 7 节，或在仓库根目录使用 Python 3.11+ 标准库运行以下命令。无需密钥、模型或 GPU。

```bash
python3 -m logpilot evaluate
python3 -m logpilot evaluate --candidate examples/quality_inverted.json
```

第二条是故意对调 NetLab v1 的 DROP 与 PASS 的反例，**预期退出码 1**。第 3 行的拒绝被记作放行，导致漏报 `192.0.2.31`。第 6 行的放行被记作拒绝，导致误报 `192.0.2.41`。两次都正确命中 `192.0.2.51`。

| 第 7.2 节可选情形 | 正确字段 | 缺失字段 | 冲突正确送审 | 告警源误报 / 漏报 | 本组结论 |
| --- | ---: | ---: | ---: | ---: | --- |
| 当前手册 | 60/60 | 0 | 2/2 | 0 / 0 | 通过 |
| 动作反转 | 58/60 | 0 | 2/2 | 1 / 1 | 退回 |
| 遗漏源别名 | 59/60 | 1 | 2/2 | 0 / 1 | 退回 |
| 忽略冲突 | 60/60 | 0 | 1/2 | 0 / 0 | 退回 |

### 如何解读评估

- [独立样本](examples/quality.txt)包含 16 行新合成数据，与第 6 节的演示分开。[标注](examples/quality_gold.json)预期 10 条就绪、4 条待核、2 条出错。第 15 行端口越界，结构提取成功但校验失败。第 16 行 JSON 损坏。所以 `parsed` 为 15，`summary.ready` 为 10。符合预期的报错不算评估失败。
- `fields` 和 `by_field` 按标注为就绪的 10 行核对时间、源 IP、目的 IP、目的端口、原动作和动作分类。正确率和缺失率的分母都是应有字段数，即使某行被错误转入复核也不缩小分母。空分类和空值记缺失，错值单独统计。第 14 行原本就缺端口，按是否正确送审计分。
- `conflicts.review_rate` 衡量已标注冲突中有多少被正确送审。行号和冲突字段必须匹配，且冲突值不能写入 ECS。还会对全部行检查状态和问题代码，防止将所有记录都送审。第 13 行的未知动作应保留空分类。
- `alerts` 以去重后的源 IP 为单位。精确率为命中数除以实际告警源数，召回率为命中数除以预期告警源数。分母为零时返回 `null`。看 `tp`、`fp`、`fn` 可分别定位命中、误报、漏报。行级差异见 `differences`，可按行号对照输入。
- [评估模块](quality.py)在回放后读取标注，校验输入摘要、行号、顺序和字段结构。只有字段、处置和告警源全部符合这组预期，`passed` 才为真。输入摘要用于防止意外错配。不要根据预测结果改写标准答案。

### 候选配置如何评估

`--candidate` 接受与[当前映射表](examples/vendor_profiles.json)相同格式的 JSON 列表，只替换已收录、在有效样本中有覆盖的厂商版本，每个条目都要完整。替换只存在于内存中，不写入配置，不执行代码。若要试验某个变更，可参考[故意写错的候选](examples/quality_inverted.json)。退出码 0 表示这组检查通过，1 表示发现差异，2 表示配置、标注或输入无效。

仅通过 16 条样本不能证明所有动作、别名及手册引用正确。上线前仍需独立审核手册、扩大数据覆盖，并在真实环境检查采集去重、时间偏差和 NAT。这个版本没有自动发布功能。V0.4 共 78 项测试，其中[质量评估专项](tests/test_quality.py)新增 12 项。

## V0.3 · 多厂商安全日志归一化与告警回放

三家设备各记录了一次拒绝，为什么分开看都没有告警，合在一起却能发现可疑来源？当一条记录同时带有两个不同的源 IP，系统该用哪一个？

用 Python 3.11+ 标准库和合成数据验证整个过程。可在 CPU 上离线运行，无需密钥。第一次看项目可以直接打开[自包含 Colab 笔记本](notebooks/LogPilot_Quickstart.ipynb)，全部运行后看第 6 节。也可以在仓库根目录执行以下命令。

```bash
python3 -m logpilot normalize examples/vendors.txt --summary
python3 -m logpilot normalize examples/vendors.txt
python3 -m unittest discover -s tests -v
```

第一条显示汇总，第二条增加逐行证据。V0.3 时有 66 项测试。

## 三分钟演示

[8 条输入](examples/vendors.txt)代表同一环境中的独立网络事件。6 条可以回放，2 条待人工复核，0 条解析错误。使用原有规则，对同一源 IP 在 60 秒内的至少 3 次拒绝告警，包含第 60 秒。

| 原始行号 | 观察到的差异 | 程序如何处理 |
| --- | --- | --- |
| 1–3 | Syslog、JSON、KV 分别记录 block、DROP、reject | 统一时区和动作分类。源 `192.0.2.11` 在第 0、25、60 秒各有一次拒绝，成为唯一告警源 |
| 4 | `dst_port=443` 和 `dpt=00443` | 转为整数后相等，保留两个原值供追溯 |
| 5–6 | `192.0.2.21` 已有两次拒绝 | 还差一次才达到阈值 |
| 7 | `src=192.0.2.21`，`src_ip=192.0.2.99` | 不写入冲突的 `source.ip`，整条转人工。直接选 src 会额外触发一次无依据的告警 |
| 8 | `inspect` 在当前固件手册中没有分类 | 保留原动作，`event.type` 为空数组，转人工 |

笔记本第 6.1 节将第 3 条默认推迟一秒，观察告警消失。第 6.2 节在副本中模拟直接选用第 7 行的 src，观察新增的告警源。演示不更改原始数据和审核规则。

## 虚构设备手册与映射边界

[映射表](examples/vendor_profiles.json)按厂商和固件版本精确匹配，区分大小写。表中列举的规则只适用于本项目合成样本。F-01 至 F-04 沿用[旧版手册](examples/manual.json)。F-05、N-01 和 E-01 的定义见下表。

| 厂商与版本 | 依据 | 正文时间 | 源 IP / 目的 IP | 目的端口 | 原动作字段 | 拒绝 / 放行 |
| --- | --- | --- | --- | --- | --- | --- |
| FlowLab v1 | F-01、02、03 | ts | src / dst | dpt | action | deny / allow |
| FlowLab v2 | F-01、02、04 | ts | src / dst | dpt | action | block / allow |
| FlowLab v3 | F-05 | ts | src_ip 或 src / dst_ip 或 dst | dst_port 或 dpt | action | block / allow |
| NetLab v1 | N-01 | time | srcip 或 source_ip / dstip | dstport | decision | DROP / PASS |
| EdgeLab v1 | E-01 | timestamp | sip / dip | dport | result | reject / permit |

1. [解析器](log_formats.py)先保留行号、原文、头部与正文。输入正文提供 `vendor`、`ver`。单一来源可用 `--vendor FlowLab` 指定厂商，与正文不一致时转人工。不根据字段名推断设备。没有来源认证，真实接入应由可信采集端提供身份。
2. [归一化模块](ecs_mapping.py)只使用该版本声明的别名及对应的扁平 ECS 键。正文中已有的同名目标字段也参与比较。未声明的其他键只留在原文，不猜测含义。地址支持 IPv4、无作用域的 IPv6，目标端口为 0–65535 的整数。时间要求带时区并统一到 UTC。RFC 5424 头时间与正文时间同时存在时须一致。RFC 3164 的缺失年份和时区不补猜。
3. `ecs` 保存安全可取的字段，`event.action` 保留厂商原值，`event.type` 使用数组。按本表将拒绝与放行归为 `denied` 与 `allowed`。输入自带的分类不能覆盖手册。每条记录含行号、`raw`、手册编号 `ref`、候选值 `evidence` 和问题 `issues`。相同值合并，冲突字段不选边。
4. 只有 `ready` 参与回放。缺字段、未知厂商或版本、未知动作、有歧义或冲突进入 `review`。解析失败和无效值进入 `error`，批次中其余行继续处理。退出码 0 允许存在待复核行，1 表示有错误行，2 表示输入或配置错误。自动化程序需单独检查 `review_lines`。审计输出含原文，仅供脱敏或合成数据使用。

同一入口支持显式 CSV 模式。已知单一来源的旧样本可按下面的命令复用。CSV 命令从第一行开始读取数据。

```bash
python3 -m logpilot normalize examples/firewall.syslog --vendor FlowLab --summary
# 本例使用无表头的合成 CSV 文件
python3 -m logpilot normalize examples/flowlab.csv --format csv --vendor FlowLab --csv-header ver,ts,src_ip,dst_ip,dst_port,action
```

扩展时先根据手册添加独立厂商版本条目，填写别名、动作和引用，再加对照测试。加载器拒绝重复键、重复档案、别名复用和未定义的目标字段。配置需要人工审核，程序不校验引用文档的真实性。[固定预期](examples/vendor_expected.json)与规则和输入分离，仅供测试和演示断言。参考 Elastic 的[事件字段](https://www.elastic.co/docs/reference/ecs/ecs-event)、[源字段](https://www.elastic.co/docs/reference/ecs/ecs-source)、[目标字段](https://www.elastic.co/docs/reference/ecs/ecs-destination)和[事件分类](https://www.elastic.co/docs/reference/ecs/ecs-allowed-values-event-type)。

## 早期演示 · 固件升级与告警回归

如果设备升级后解析成功率仍然是 100%，如何证明「拒绝连接」没有被误判为「放行」？以下独立实验保留原版 10 条虚构防火墙日志、一个模拟手册与两个固件版本。

```bash
python3 -m logpilot demo
python3 -m logpilot check examples/candidate.json
```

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

<details>
<summary>初次搭建 GitHub 与 Codex Cloud 的步骤（已有仓库可跳过）</summary>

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

</details>

## 用 Codex 做一次真实的候选映射

先执行 `python3 -m logpilot brief`，复制输出到新的 Codex 对话，只提供这份任务。将结果按原样保存到临时的 `draft.json`，然后在项目根目录执行以下命令。也可直接使用笔记本第 4 节的输入框。

```bash
python3 -m logpilot check draft.json
```

`check` 检查 JSON、枚举、手册引用及回放结果。退出码 0 表示达到本组送审条件，1 表示回放不合格，2 表示输入或配置错误。它不会修改线上规则。预置示例可用 `python3 -m logpilot check examples/candidate.json` 验证。

## 阅读代码的顺序

| 文件或函数 | 要回答的问题 |
| --- | --- |
| [多厂商输入](examples/vendors.txt) 与 [映射表](examples/vendor_profiles.json) | 同一个源 IP 在不同产品里如何命名？ |
| [ecs_mapping.py](ecs_mapping.py) 的 map_network | 如何保存证据并隔离冲突？ |
| [原始样本](examples/firewall.syslog) 与 [手册](examples/manual.json) | 怎样区分上报设备和通信源 IP？ |
| [logpilot.py](logpilot.py) 的 parse_line、parse_batch | 如何拆分时间、头部、正文并隔离异常行？ |
| normalize、candidate | 如何保留厂商原值，拒绝缺少依据的映射？ |
| alert_sources、replay | 归一化差异如何影响告警？ |
| [固定预期](examples/expected.json) 与 [单元测试](tests/test_logpilot.py) | 遇到小版本更新时，如何避免旧行为回退？ |

单独运行 `python3 -m logpilot parse examples/firewall.syslog` 可查看每条基线解析结果。支持固定头部与键值正文的示例子集，忽略未用的附加字段。自备合成数据也可用 parse，check 和 demo 只对应固定标注集。实验用扁平字段路径展示部分 ECS 字段，不声称支持完整 RFC 或 ECS。

告警口径为按事件时间排序，连续 60 秒内同一源 IP 出现至少 3 条已拒绝事件，含 60 秒边界。按源去重。样本假设每行代表独立事件。尚未实现采集去重或生产级实时窗口。

## 下一步

下一步可用新的合成厂商版本做盲测，记录人工复核耗时与被退回的候选比例。本项目未连接生产 SIEM，不能据此估算生产准确率或节省工时。
