"""LogPilot Studio 1.0. 复用命令行引擎，提供本机、Colab 和固定样本回放三个入口。"""
import argparse
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

from ecs_mapping import load_profiles, normalize_records
from log_formats import parse_records
from logpilot import network_summary, unique_keys
from mapping_task import mapping_brief, review_mapping
from quality import evaluate_quality
from revision import repair_mapping

ROOT = Path(__file__).resolve().parent
MAX_BODY = 512 * 1024
MAX_LOG = 64 * 1024
SCENARIOS = {"inverted": "放行与拒绝反转", "alias": "遗漏源地址别名", "port": "遗漏端口冲突"}
SAMPLES = {
    "quality": ("多厂商回放", "quality.txt", "auto", "", ""),
    "mixed": ("混合格式", "mixed.txt", "auto", "device,user,group", ""),
    "flow": ("FlowLab CSV", "flowlab.csv", "csv", "ver,ts,src_ip,dst_ip,dst_port,action", "FlowLab"),
    "vendors": ("版本差异", "vendors.txt", "auto", "", ""),
}


def read(name):
    return (ROOT / "examples" / name).read_text(encoding="utf-8")


def dataset(name):
    return read(name + ".txt").splitlines(), read(name + "_gold.json")


def analyze(text, mode="auto", header="", vendor=""):
    """输入限于短文本。绝不按用户输入的路径打开文件。"""
    if not all(isinstance(item, str) for item in (text, mode, header, vendor)):
        raise ValueError("日志及选项必须是文本")
    if len(text.encode()) > MAX_LOG or len(header) > 512 or len(vendor) > 64:
        raise ValueError("日志限 64 KiB，列名限 512 字符，厂商限 64 字符")
    lines = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").removesuffix("\n").split("\n")
    if not text.strip() or len(lines) > 200:
        raise ValueError("请输入 1 至 200 行合成日志")
    columns = [key.strip() for key in header.split(",")] if header.strip() else None
    records = parse_records(lines, csv_header=columns, mode=mode)
    rows = normalize_records(records, load_profiles(read("vendor_profiles.json")), vendor=vendor.strip() or None)
    for row, record in zip(rows, records, strict=True):
        row["parsed"] = record["status"] == "ok"
        row["fields"] = record["fields"]
        row["header"] = record["header"]
    return {"rows": rows, "parsed": sum(row["parsed"] for row in rows), "summary": network_summary(rows)}


def quality_scenario(name):
    """所有对照使用同一组固定标注，无标注的自带日志只计算可观测指标。"""
    profiles = load_profiles(read("vendor_profiles.json"))
    if name is None:
        candidate = None
    elif name == "inverted":
        candidate = read("quality_inverted.json")
    elif name in ("alias", "port"):
        key, target, keep = {
            "alias": (("NetLab", "v1"), "source.ip", "source_ip"),
            "port": (("FlowLab", "v3"), "destination.port", "dst_port"),
        }[name]
        trial = deepcopy(profiles[key])
        trial["fields"][target] = [keep]
        candidate = json.dumps([trial])
    else:
        raise ValueError("未知评估场景")
    lines, gold = dataset("quality")
    result = evaluate_quality(lines, profiles, gold, candidate)
    if candidate:
        # 评估器只输出异常字段名。为界面补充实际证据，不改动计分或标注。
        overrides = {**profiles, **load_profiles(candidate)}
        rows = normalize_records(parse_records(lines), overrides)
        flagged = {d["line"] for d in result["differences"]}
        result["evidence"] = {str(r["line_no"]): r for r in rows if r["line_no"] in flagged}
        for diff in result["differences"]:
            if diff.get("reason") == "unexpected_value":
                diff["actual"] = result["evidence"][str(diff["line"])]["ecs"][diff["field"]]
    return result


def dispatch(request):
    if not isinstance(request, dict):
        raise ValueError("需要 JSON 对象")
    action = request.get("action")
    if action == "analyze":
        return analyze(*(request.get(k, default) for k, default in
                         (("text", ""), ("mode", "auto"), ("header", ""), ("vendor", ""))))
    if action not in ("review", "repair") or not isinstance(request.get("text"), str):
        raise ValueError("需要有效操作和文本初稿")
    manual = read("onboarding/manual.json")
    profiles = load_profiles(read("vendor_profiles.json"))
    legacy, compact = dataset("quality"), dataset("onboarding/holdout")
    if action == "review":
        return review_mapping(request["text"], manual, profiles, *legacy, *compact)
    return repair_mapping(
        request["text"], manual=manual, profiles=profiles, legacy=legacy, compact=compact,
        dev_lines=read("onboarding/dev.txt").splitlines(), load_final=lambda: dataset("revision/final"),
        max_retries=request.get("limit", 2),
    )


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def respond(request):
    try:
        result = dispatch(request)
        payload = {"ok": True, "data": result}
        encode(payload).encode()
        return payload
    except (RecursionError, UnicodeError):
        return {"ok": False, "error": "输入嵌套过深或编码无效"}
    except (ValueError, TypeError, OverflowError) as exc:
        return {"ok": False, "error": str(exc)[:180] or "输入格式无效"}


def bootstrap(offline=False):
    manual = read("onboarding/manual.json")
    drafts = {key: json.dumps(json.loads(read(name)), ensure_ascii=False, indent=2)
              for key, name in (("seed", "revision/seed.json"), ("good", "onboarding/codex_example.json"))}
    samples = {key: dict(label=label, text=read(name), mode=mode, header=header, vendor=vendor)
               for key, (label, name, mode, header, vendor) in SAMPLES.items()}
    initial = dispatch({"action": "repair", "text": drafts["seed"], "limit": 2})
    data = {
        "samples": samples, "drafts": drafts, "clauses": json.loads(manual)["clauses"],
        "brief": mapping_brief(manual, read("onboarding/dev.txt").splitlines()),
        "baseline": quality_scenario(None), "scenarios": SCENARIOS,
        "trials": {name: quality_scenario(name) for name in SCENARIOS},
        "initial": initial, "batch": analyze(samples["quality"]["text"]),
    }
    if offline:
        # HTML 只回放 Python 预先计算的固定输入。不得将自定义文本冒充为样本结果。
        data["batches"] = {key: dispatch({"action": "analyze", **sample}) for key, sample in samples.items()}
        data["reviews"] = {key: dispatch({"action": "review", "text": draft}) for key, draft in drafts.items()}
        data["runs"] = {key: [dispatch({"action": "repair", "text": draft, "limit": n}) for n in range(3)]
                        for key, draft in drafts.items()}
    return data


def page(mode="local"):
    assets = ROOT / "studio_ui"
    css = (assets / "studio.css").read_text(encoding="utf-8")
    js = (assets / "studio.js").read_text(encoding="utf-8")
    data = encode({"mode": mode, **bootstrap(mode == "offline")}).replace("<", "\\u003c")
    fragment = (f'<style>{css}</style><div id="lp-studio" lang="zh-CN">正在准备合成样本…</div>'
                f'<script>(()=>{{"use strict";const BOOT={data};\n{js}\n}})()</script>')
    if mode == "colab":
        return fragment
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>LogPilot Studio · 安全运营工作台</title><body style="margin:0">' + fragment + '</body></html>')


def show_colab():
    from google.colab import output
    from IPython.display import HTML, JSON, display
    output.register_callback("logpilot.studio", lambda request: JSON(respond(request)))
    display(HTML(page("colab")))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # 不记录访问路径或输入

    def reply(self, status, content, mime="application/json"):
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        host = self.headers.get("Host", "")
        return (host in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")
                and self.headers.get("Origin", "http://" + host) == "http://" + host)

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, "{}")
        if self.path != "/":
            return self.reply(404, "{}")
        self.reply(200, self.server.home, "text/html")

    def do_POST(self):
        if not self.allowed():
            return self.reply(403, "{}")
        if self.path != "/api":
            return self.reply(404, "{}")
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, "{}")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                return self.reply(413, "{}")
            payload = json.loads(self.rfile.read(size).decode(), object_pairs_hook=unique_keys)
            result = respond(payload)
        except (ValueError, RecursionError):
            return self.reply(400, encode({"ok": False, "error": "无效的 JSON 请求"}))
        self.reply(200, encode(result))


def server(port=8765):
    home = page()
    app = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    app.home = home
    return app


if __name__ == "__main__":
    args = argparse.ArgumentParser(description="LogPilot Studio · 仅监听本机")
    args.add_argument("--port", type=int, default=8765)
    with server(args.parse_args().port) as app:
        print(f"打开 http://127.0.0.1:{app.server_port}/ ，按 Ctrl+C 停止。", flush=True)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
