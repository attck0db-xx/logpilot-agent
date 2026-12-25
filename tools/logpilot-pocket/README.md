# LogPilot Pocket · Chrome 工具包

在浏览器里贴入一条 Syslog，检查脱敏预览、核对字段含义，复制选定字段的映射表和提取语句。适合新设备接入前的样本分析。无需先启动 Studio。

[三分钟演示与 AI 测试表](demo.md) · [返回 LogPilot Agent](../../README.md) · [1.3 验收记录](../../docs/reports/2026-12-25-pocket-v1.3.md) · [1.3.1 限流回归](../../docs/reports/2026-12-25-v1.3.1-pocket-429.md)

## 先体验字段建议

在 AI 版选「防火墙 · NAT 溯源」，点「查看本地建议」，无需 API。启用对话模型后可另点「AI 建议」。选择「字段映射」对比本地目标与模型建议，选择「告警思路」获得一条只读检测草案。两种用途分别确认和调用。具体操作见[安装与排查](../../pocket/AI.md)和[本次验收](../../docs/reports/2026-12-25-v1.4-pocket-advice.md)。

## 选一个版本

| 使用场景 | 安装包 | 启动条件 |
| --- | --- | --- |
| 日常排查、离线面试演示 | [LogPilot_Pocket_Chrome.zip](LogPilot_Pocket_Chrome.zip) | v1.4.0，解压后直接加载，无需 Python 或密钥 |
| 想让七牛云、百炼北京、OpenAI、Ollama 或企业网关提供建议 | [LogPilot_Pocket_AI.zip](LogPilot_Pocket_AI.zip) | v1.4.0，解压后加载其中的 `Chrome/`。前三种支持浏览器直连，另两种需同版本的 Python 助手 |

1. 在 GitHub 打开相应 ZIP 文件页，点击下载原始文件。解压后打开 `chrome://extensions/`。
2. 在允许使用开发者模式的设备上开启该模式，点击「加载已解压的扩展程序」。选中含 `manifest.json` 的文件夹。保留这个解压目录，点击扩展图标打开工具。
3. AI 版默认仅在本机分析。使用七牛云时打开「模型设置」，保留浏览器直连，填入完整密钥，点「获取模型」并授权相应域名。选择文本模型，核对费用后直接点「本次启用」。在「AI 建议」可点「仅选待确认」，检查键名再发送。「测试连接」会额外调用一次模型。如果遇到 429，请查看[限流指引](../../pocket/AI.md)，无需反复测试。
4. 自定义网关、Ollama 或手动选择本机助手时，在 AI 包解压根目录运行 `python3 LogPilot_Pocket_AI.py --no-browser`，需要 Python 3.11+。保持终端运行。不安装扩展也可去掉 `--no-browser` 打开本机网页版。详见[设置说明](../../pocket/AI.md)。

## 先看一条 VPN 日志

选择「VPN · 隧道状态」。内置样本包含 `subtype=vpn` 和 `action=tunnel-up`，本地规则显示隧道已建立，并列出设备时间和两端 IP。黄色提示指出 `timestamp`、`eventtime` 都建议映射到 `@timestamp`。点「定位字段」只看这两行，确认时间含义和单位后再选。

| 操作 | 当前页面 | 复制与下载 |
| --- | --- | --- |
| 直接分析 | 保留完整输入，显示事件重点和字段原值。识别出的凭据不在字段表和重点中重复展示 | JSON 和「复制脱敏文本」使用占位符 |
| 脱敏并分析 | 清除输入原文与重点。若从直接分析切换，保留已调整的映射 | 继续使用占位符，已清除的原值不能恢复 |

两种模式都无需配置模型。仅当另外启用 API 并确认发送时才会请求模型提供建议。分享屏幕前先脱敏并检查键名。

## 再看一次冲突

选「设备 · 字段冲突」，再点「映射表」。`srcip` 和 `source_ip` 都指向 `source.ip`，但样例中的两个 IP 不同。程序取消了这两行的预选，保留时间、目的 IP 和目的端口。运营人员可以先复制确定的映射，再查厂商说明核对地址角色。

![离线版实际界面。两个源地址都留待确认，右侧只导出三项映射](preview.png)

- **输入**　单行 Syslog、键值对、扁平 JSON 或部分 SSH 登录消息。上图保留了 1.0 离线版的合成样例，1.2 新增了「直接分析」和「定位字段」。
- **输出**　脱敏 JSON、映射字典、正则、Splunk SPL1 和 Grok。正则只在当前样本上使用浏览器引擎核对。部署前须在目标系统另行验证。
- **数据范围**　默认在本机分析。请求 API 建议前可逐项检查原始键名与类型。模型还会收到字段编号、固定任务及可选目标，由人决定是否采用建议。样本值不进入模型请求。键名本身也可能敏感，请遵守所在单位规定。

## 核对成品

两个安装包从同一份[源码](../../pocket/)构建。维护时在仓库根目录执行以下命令，比较解压后的文件。生成目录 `dist/` 无需提交。

```bash
python3 scripts/build_pocket.py
python3 scripts/build_pocket_ai.py
python3 -m zipfile -t tools/logpilot-pocket/LogPilot_Pocket_Chrome.zip
python3 -m zipfile -t tools/logpilot-pocket/LogPilot_Pocket_AI.zip
```

| 文件 | 本次归档的 SHA-256 |
| --- | --- |
| LogPilot_Pocket_Chrome.zip | `c581435ba5cada07029a2e68b171e0fedeaad84170b9a51623c0946d37a27435` |
| LogPilot_Pocket_AI.zip | `00fb3050f2c505da4faca78177984e593f9ab9da75820b26d66257abee7d9c21` |

[离线版详细用法与限制](../../pocket/README.md) · [接口和令牌管理](../../pocket/AI.md)
