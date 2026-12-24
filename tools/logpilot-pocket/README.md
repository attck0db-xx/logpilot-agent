# LogPilot Pocket · Chrome 工具包

在浏览器里贴入一条 Syslog，检查脱敏预览、核对字段含义，复制选定字段的映射表和提取语句。适合新设备接入前的样本分析。无需先启动 Studio。

[三分钟演示与 AI 测试表](demo.md) · [返回 LogPilot Agent](../../README.md) · [验收记录](../../docs/reports/2026-12-24-pocket-toolkit.md)

## 选一个版本

| 使用场景 | 安装包 | 启动条件 |
| --- | --- | --- |
| 日常排查、离线面试演示 | [LogPilot_Pocket_Chrome.zip](LogPilot_Pocket_Chrome.zip) | v1.0.0，解压后直接加载，无需 Python 或密钥 |
| 想让千问、GPT、Ollama 或企业网关复核字段 | [LogPilot_Pocket_AI.zip](LogPilot_Pocket_AI.zip) | v1.1.0，解压后加载其中的 `Chrome/`。调用接口还需启动包内的 Python 助手 |

1. 在 GitHub 打开相应 ZIP 文件页，点击下载原始文件。解压后打开 `chrome://extensions/`。
2. 在允许使用开发者模式的设备上开启该模式，点击「加载已解压的扩展程序」。选中含 `manifest.json` 的文件夹。保留这个解压目录，点击扩展图标打开工具。
3. **仅使用可配置的模型接口时**，在 AI 包解压根目录运行 `python3 LogPilot_Pocket_AI.py --no-browser`，需要 Python 3.11+。保持终端运行，进入扩展的「模型设置」。不安装扩展也可去掉 `--no-browser` 直接打开本机网页版。详见[设置说明](../../pocket/AI.md)。

## 先看一次冲突

选「设备 · 字段冲突」，再点「映射表」。`srcip` 和 `source_ip` 都指向 `source.ip`，但样例中的两个 IP 不同。程序取消了这两行的预选，保留时间、目的 IP 和目的端口。运营人员可以先复制确定的映射，再查厂商说明核对地址角色。

![离线版实际界面。两个源地址都留待确认，右侧只导出三项映射](preview.png)

- **输入**　单行 Syslog、键值对、扁平 JSON 或部分 SSH 登录消息。截图来自扩展解压页的内置合成样例。粘贴自己的样本后执行分析，输入框会清空。
- **输出**　脱敏 JSON、映射字典、正则、Splunk SPL1 和 Grok。正则只在当前样本上使用浏览器引擎核对。部署前须在目标系统另行验证。
- **数据范围**　默认在本机分析。API 复核前可逐项检查原始键名与类型。模型还会收到字段编号、固定任务及可选目标，由人决定是否采用建议。样本值不进入模型请求。键名本身也可能敏感，请遵守所在单位规定。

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
| LogPilot_Pocket_Chrome.zip | `c3f6c9039e4489d9a0093c14c0ee2862c43954b91952c05f9ec91704bb7634e4` |
| LogPilot_Pocket_AI.zip | `89492b0f6e10fffc87ab0f2aec4d5e6d802e1d41e02343f9164c2f958957b9c4` |

[离线版详细用法与限制](../../pocket/README.md) · [接口和令牌管理](../../pocket/AI.md)
