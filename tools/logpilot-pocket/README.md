# LogPilot Pocket 1.4.1

**[完整工具包下载（ZIP）](https://raw.githubusercontent.com/attck0db-xx/logpilot-agent/main/tools/logpilot-pocket/downloads/LogPilot_Pocket_1.4.1.zip)**　·　[十页中文手册（PDF）](docs/LogPilot_Pocket_Manual_1.4.1.pdf)　·　[在线文字版](docs/MANUAL.md)　·　[源代码与测试](src/)　·　[MIT 许可](LICENSE)

一行 Syslog 里同时有 `srcip` 和 `transip`，排查时该看哪个？用内置样例对照原始地址和 NAT 转换地址，核对建议映射，再决定提取哪些字段。支持直接分析和脱敏分析，能复制脱敏 JSON、映射字典、正则、Splunk 与 Grok 提取式。

![防火墙 NAT 溯源，内置合成数据](preview.png)

## 一分钟上手

先下载上方的 **完整工具包** 并解压。以下路径都从解压后的 `LogPilot_Pocket_1.4.1` 文件夹开始。若下载受限，可以打开 [ZIP 文件页](downloads/LogPilot_Pocket_1.4.1.zip)，点击下载原始文件。

| 想做什么 | 打开位置 | 第一步 |
| --- | --- | --- |
| 立即体验 | `offline/LogPilot_Pocket.html` | 双击打开，选择「防火墙 · NAT 溯源」。不需要账号、密钥或 Python |
| 安装 Chrome 插件 | `Chrome/` | 在 `chrome://extensions/` 开启开发者模式，点「加载已解压的扩展程序」，选择含 `manifest.json` 的整个文件夹 |
| 试用 AI 建议 | 插件内「模型设置」 | 可选七牛云、百炼北京或 OpenAI。启用后，分析样例，点「AI 建议」，逐项确认需要发送的字段 |
| 使用本机助手 | `helper/LogPilot_Pocket_AI.py` | 使用 Python 3.11 或更高版本，按[接入说明](src/pocket/AI.md)配置本机模型或企业网关 |

**核对第一条日志**　示例中的 `srcip=192.0.2.25` 是转换前源地址，`transip=198.51.100.7` 是转换地址候选。打开「映射表」，核对 `srcip` 指向 `source.ip`。再点「脱敏并分析」检查占位符。生产使用前，请核实设备版本、采集点和 NAT 方向。

## 发送范围和使用边界

- 模型功能默认关闭。直接分析会在屏幕上显示原文，分享前请先脱敏。复制映射和提取式时也要核对字段名。
- 请求 AI 字段建议或告警思路时，仅发送所选字段的编号、键名、类型和固定任务说明等必要信息。日志值不随建议请求发送。键名也可能敏感，启用前请确认服务权限和费用。
- 单条样本可帮助验证提取位置。上线前仍需在目标平台回放多条日志。告警建议仅用于设计验证。

## 从源码验证

从本目录进入 [src](src/) 后运行以下命令。构建使用 Python 标准库，脚本输出到 `src/dist/`。JavaScript 测试另需 Node.js。

```bash
cd src
python3 -m unittest discover -s tests -p 'test_pocket*.py'
node --test tests/pocket*.test.js
python3 scripts/build_pocket.py
python3 scripts/build_pocket_ai.py
```

保留完整包中的 `SHA256SUMS.txt`。在解压后的根目录执行 `shasum -a 256 -c SHA256SUMS.txt` 核对包内文件。要核对单独下载的 ZIP 和 PDF，参见[文件校验值](downloads/SHA256SUMS.txt)。

Pocket 独立工具包采用 [MIT 许可证](LICENSE)，署名 LogPilot Pocket contributors。该许可不延伸至仓库内的其他项目。反馈时请使用合成样本，避免附上原始业务日志、密钥或账号信息。
