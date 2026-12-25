"""Build a portable local relay plus the optional Chrome companion, without dependencies."""
import argparse
from pathlib import Path
import json
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from .build_pocket import ROOT, UI, icon
else:
    from build_pocket import ROOT, UI, icon


DIRECT_HOSTS = ("https://api.qnaigc.com", "https://dashscope.aliyuncs.com", "https://api.openai.com")
AI_VERSION = "1.4.1"
CONNECT = "http://127.0.0.1:18765 " + " ".join(DIRECT_HOSTS)


def assets_for(extension):
    files = {name: (UI / name).read_text(encoding="utf-8") for name in
             ("index.html", "engine.js", "ui.js", "advisor.js", "coach.js", "connector.js", "gateway.js", "pocket.css", "gateway.css")}
    dest = CONNECT if extension else "'self'"
    files["index.html"] = (files["index.html"]
        .replace("connect-src 'none'", "connect-src " + dest)
        .replace("<title>LogPilot Pocket", "<title>LogPilot Pocket AI")
        .replace("</head>", '<link rel="stylesheet" href="gateway.css">\n</head>')
        .replace(" 本地处理</span>", ' <span id="connection">仅本地</span></span>'
                 '<button id="settings"><i data-icon="stars"></i>模型设置</button>')
        .replace('<script src="ui.js">', '<script src="advisor.js"></script>\n<script src="coach.js"></script>\n<script src="connector.js"></script>\n<script src="gateway.js"></script>\n<script src="ui.js">')
        .replace("Pocket　/　1.4.1", "Pocket AI　/　"+AI_VERSION)
        .replace("无服务端 · 不保存历史 · 分享前请检查自定义键名", "日志在本地解析 · 模型调用单独确认 · 清空会断开模型"))
    files["ui.js"] = (files["ui.js"]
        .replace("不会自动下载模型、上传日志或调用云端服务。",
                 "点「模型设置」选择服务商，填入 Key 后获取或手填模型 ID，直接点「本次启用」。扩展可直连七牛云、百炼北京和 OpenAI。点「AI 建议」可选择字段映射或告警思路。先核对发送范围，也可只看本地建议。日志原文和字段值不进入请求。"
                 "接口测试会发出固定请求，可能计费。键名可能敏感，发送前请先检查。"
                 "清空会同时断开模型。刷新后需重新配置，会话闲置 30 分钟过期。")
        .replace("仅限本机", "本机模式")
        .replace("不会联网或自动下载模型。", "也可另行配置模型接口。")
        .replace("已清空本页数据", "已清空本页并断开模型"))
    return files


def portable():
    source = (ROOT / "pocket_server.py").read_text(encoding="utf-8")
    assert source.count("\nBUNDLE = None\n") == 1
    return source.replace("\nBUNDLE = None\n", "\nBUNDLE = " + repr(assets_for(False)) + "\n").encode()


def build(out):
    out.mkdir(exist_ok=True, parents=True)
    code = portable()
    (out / "LogPilot_Pocket_AI.py").write_bytes(code)
    manifest = json.loads((UI/"manifest.json").read_text(encoding="utf-8"))
    manifest.update(name="LogPilot Pocket AI · Syslog 字段助手", version=AI_VERSION,
                    description="直接查看事件重点或先脱敏再分析。可直连七牛云、百炼北京及 OpenAI，支持本机助手。",
                    host_permissions=["http://127.0.0.1/*"],
                    optional_host_permissions=[origin+"/*" for origin in DIRECT_HOSTS])
    csp = manifest["content_security_policy"]
    csp["extension_pages"] = csp["extension_pages"].replace("connect-src 'none'", "connect-src "+CONNECT)
    files = {"LogPilot_Pocket_AI.py": code,
             "Start_Mac.command": b'#!/bin/sh\ncd "$(dirname "$0")" || exit 1\npython3 LogPilot_Pocket_AI.py\n',
             "Start_Windows.cmd": b'@echo off\r\ncd /d "%~dp0"\r\nwhere py >nul 2>&1\r\nif errorlevel 1 (python LogPilot_Pocket_AI.py) else (py -3 LogPilot_Pocket_AI.py)\r\npause\r\n',
             "Chrome/manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2).encode(),
             "Chrome/launch.js": (UI/"launch.js").read_bytes(),
             "README.txt": (UI / "AI.md").read_bytes()}
    for name, source in assets_for(True).items():
        files["Chrome/"+name] = source.encode()
    for n in (16, 48, 128):
        files[f"Chrome/icon{n}.png"] = icon(n)
    with ZipFile(out / "LogPilot_Pocket_AI.zip", "w") as archive:
        for name, data in files.items():
            meta = ZipInfo(name, (2026, 12, 25, 0, 0, 0))
            meta.create_system = 3
            meta.external_attr = (0o100755 if name.endswith(".command") else 0o100644) << 16
            archive.writestr(meta, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    build(parser.parse_args().out)
