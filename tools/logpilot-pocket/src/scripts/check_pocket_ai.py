"""Check the portable build in Chromium against a synthetic loopback model."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.build_pocket_ai import build
from tests.test_pocket_api import provider, serving


def check(pw, executable, url, upstream):
    browser = pw.chromium.launch(executable_path=executable, headless=True)
    page = browser.new_page(viewport={"width": 1240, "height": 890})
    page.set_default_timeout(6000)
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.goto(url)
    see = page.locator
    click = page.click
    key = "TEMPORARY_DEMO_ONLY"
    click("#settings")
    assert page.input_value("#provider") == "qiniu"
    assert page.input_value("#route") == "relay"
    page.select_option("#provider", "qwen")
    assert page.input_value("#modelId") == "qwen-plus"
    page.fill("#secret", key)
    page.select_option("#provider", "openai")
    assert page.input_value("#secret") == ""
    assert page.input_value("#base") == "https://api.openai.com/v1"
    page.select_option("#provider", "custom")
    page.fill("#base", f"http://127.0.0.1:{upstream.server_port}/v1")
    page.fill("#secret", key)
    assert upstream.calls == []
    click("#getModels")
    click('[data-model="synthetic-mini"]')
    assert page.input_value("#modelId")=="synthetic-mini"
    assert upstream.calls==[("/v1/models","Bearer "+key,None)]
    upstream.calls.clear()
    click("#testConnection")
    expect(see("#apiMessage")).to_contain_text("连接成功")
    assert len(upstream.calls) == 1
    assert upstream.calls[0][1] == "Bearer "+key
    assert upstream.calls[0][2]["messages"][0]["content"] == "Reply with OK only."
    click("#enable")
    expect(see("#modal")).not_to_be_visible()
    assert len(upstream.calls) == 1
    click("#settings")
    assert not page.input_value("#secret")
    assert key not in page.content()
    click("#close")
    page.fill("#input", "srcip=192.0.2.23 newfield=LOCAL_MARKER token=HIDDEN_MARKER user=demo")
    click("#direct")
    assert "LOCAL_MARKER" in see("#rows").inner_text()
    assert "HIDDEN_MARKER" not in see("#rows").inner_text()
    assert len(upstream.calls) == 1
    click("#ai")
    assert "LOCAL_MARKER" not in see("#modal").inner_text()
    assert see("[data-send]").count() == 3
    click("#selectNone")
    page.check('[data-send="1"]')
    upstream.answer = '<think>INTERNAL_ONLY</think>{"suggestions":[{"id":"1","target":"rule.id","reason":"辅助查找策略"}]}'
    click("#submitFields")
    expect(see("#apply")).to_be_visible()
    expect(see("#modal")).to_contain_text("辅助查找策略")
    assert "INTERNAL_ONLY" not in see("#modal").inner_text()
    assert len(upstream.calls)==2
    payload=upstream.calls[-1][2]
    assert json.loads(payload["messages"][1]["content"])==[{"id":1,"key":"newfield","kind":"TEXT"}]
    assert all(x not in str(payload) for x in ["192.0.2.23","LOCAL_MARKER","HIDDEN_MARKER",key])
    page.check('[data-proposal="1"]')
    click("#apply")
    click("#analyze")
    assert page.input_value('[data-name="1"]')=="rule.id" and "LOCAL_MARKER" not in page.content()
    page.fill("#input", "srcip=192.0.2.33 newfield=PRIVATE_EXAMPLE token=PRIVATE_TOKEN user=example-only")
    click("#analyze")
    click("#ai")
    assert page.locator("[data-send]").count() == 3
    assert not page.is_checked('[data-send="1"]')
    click("#selectNone")
    assert page.is_disabled("#submitFields")
    page.check('[data-send="1"]')
    assert len(upstream.calls) == 2
    upstream.answer = '[{"id":1,"target":"rule.id"}]'
    click("#submitFields")
    expect(see("#apply")).to_be_visible()
    assert page.input_value('[data-name="1"]') == ""
    assert json.loads(upstream.calls[-1][2]["messages"][1]["content"]) == [
        {"id": 1, "key": "newfield", "kind": "TEXT"}]
    assert not any(v in str(upstream.calls[-1][2]) for v in
                   ("PRIVATE_EXAMPLE", "192.0.2.33", "PRIVATE_TOKEN", "example-only", key))
    page.check('[data-proposal="1"]')
    click("#apply")
    expect(see('[data-name="1"]')).to_have_value("rule.id")
    for tab in ("json", "dict", "splunk", "regex", "grok"):
        click(f'[data-tab="{tab}"]')
        with page.expect_download() as file:
            click("#save")
        content = file.value.path().read_text(encoding="utf-8")
        assert key not in content and "PRIVATE_EXAMPLE" not in content
    assert page.evaluate("localStorage.length+sessionStorage.length") == 0
    assert len(upstream.calls) == 3
    for width in (375, 760, 1360):
        page.set_viewport_size({"width": width, "height": 890})
        click("#settings")
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        click("#close")
    click("#ai")
    upstream.status = 401
    upstream.answer = key
    click("#submitFields")
    expect(see("#apiMessage")).to_contain_text("认证失败")
    assert key not in page.content()
    upstream.status = 429
    upstream.retry = "33"
    upstream.answer = {"message": "UID rate limit reached for TPM " + key}
    click("#submitFields")
    expect(see("#apiMessage")).to_contain_text("TPM")
    expect(see("#apiMessage")).to_contain_text("服务端建议等待")
    expect(see("#submitFields")).to_be_disabled()
    assert see("#apiMessage a").count() == 0 and key not in page.content()
    assert "已连通" not in see("#modal").inner_text()
    click("#close")
    click("#settings")
    click("#forget")
    expect(see("#connection")).to_have_text("仅本地")
    click("#settings")
    assert page.input_value("#secret") == ""
    assert all(s.startswith(url) for s in requests)
    assert not errors, errors
    browser.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder, serving(provider()) as upstream, sync_playwright() as pw:
        build(Path(folder))
        with subprocess.Popen([sys.executable, "-I", "-S", "-u", "LogPilot_Pocket_AI.py",
                               "--no-browser", "--port", "0"], cwd=folder,
                              stdout=subprocess.PIPE, encoding="utf-8") as child:
            try:
                url = child.stdout.readline().split()[4]
                assert url.startswith("http://127.0.0.1:")
                check(pw, args.chromium, url, upstream)
            finally:
                child.terminate()
    print("Portable Pocket AI UI passed against loopback mock, no real provider requests.")


if __name__ == "__main__":
    main()
