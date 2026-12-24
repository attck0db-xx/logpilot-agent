"""可选浏览器回归。需要 Playwright 和 Chromium，使用 --colab 时还需 IPython。"""
import argparse
from pathlib import Path
import json
import sys
import tempfile
from threading import Thread
from types import ModuleType
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio
from scripts.build_studio import build


def mock_colab(page, folder):
    """运行完整笔记本，以本地回调替代托管服务，仅用于接口测试。"""
    import IPython.display

    callbacks, namespace = {}, {}
    google, colab, output = [ModuleType(x) for x in ("google", "google.colab", "google.colab.output")]
    google.colab, colab.output = colab, output
    output.register_callback = lambda name, fn: callbacks.update({name: fn})
    notebook = json.loads((folder / "LogPilot_Studio.ipynb").read_text(encoding="utf-8"))
    with patch.dict(sys.modules, {"google": google, "google.colab": colab}), patch.object(IPython.display, "display") as show:
        for cell in notebook["cells"]:
            if cell["cell_type"] == "code":
                exec(compile("".join(cell["source"]), cell["id"], "exec"), namespace)

    def bridge(name, args, kwargs):
        # 与真实内核一样，在页面回调有效期间保留笔记本的工作目录。
        assert Path(namespace['_lp_temp'].name).exists()
        return {"data": {"application/json": callbacks[name](*args, **kwargs).data}}

    page.expose_function("bridge", bridge)
    page.set_content("<script>window.google={colab:{kernel:{invokeFunction:window.bridge}}}</script>"
                     + show.call_args.args[0].data)


def exercise(page, mode):
    def click(action):
        page.locator(f'button[data-act="{action}"]').first.click()
        page.wait_for_selector("#lp-studio:not([aria-busy])")

    def check(text):
        expect(page.locator("#lp-studio")).to_contain_text(text)

    def download(action):
        with page.expect_download() as dl:
            click(action)
        return dl.value.path().read_text(encoding="utf-8")

    check("93.75%")
    click("base-11")
    check("192.0.2.62")
    click("close")
    click("page-3")
    check("192.0.2.41")
    click("trial-alias")
    check("59 / 60")
    click("trial-port")
    check("仍不合格")
    click("trialrow-12")
    check("候选 · 第 12 行")
    check("443")
    click("close")
    click("base-12")
    check("dst_port=443")
    click("close")
    click("page-1")
    page.select_option("#sample", "flow")
    click("parse")
    check("可回放 2 条")
    click("line-2")
    check("2001:db8::1")
    click("close")
    if mode != "offline":
        page.select_option("#sample", "quality")
        with page.expect_file_chooser() as chooser:
            click("upload")
        text = '{"vendor":"<img src=x>","ver":"v1","note":"PRIVATELOG"}'
        chooser.value.set_files({"name": "data.jsonl", "mimeType": "text/plain", "buffer": text.encode()})
        expect(page.locator("#text")).to_have_value(text)
        click("parse")
        check("待复核 1 条")
        click("line-1")
        check("PRIVATELOG")
        assert page.locator("img").count() == 0
        click("close")
        page.fill("#text", "x=1\n\ny=2")
        click("parse")
        page.select_option("#filter", "error")
        check("#02")
        assert page.locator("tbody tr").count() == 1

    click("page-2")
    click("manual")
    check("C23")
    click("close")
    assert "PRIVATELOG" not in download("brief")
    if mode != "offline":
        page.fill("#draft", '{"command":"invalid"}')
        click("review")
        assert not page.locator('[data-act="transfer"]').count()
    click("good")
    click("review")
    check("36/36")
    click("bad")
    click("review")
    check("18/36")
    click("transfer")
    check("36/36")
    click("round-1")
    check("fields.destination.ip")
    click("close")
    page.select_option("#limit", "1")
    click("run")
    check("转人工")
    assert not page.locator('[data-act="download"]').count()
    click("page-5")
    assert not page.locator('[data-act="agree"]').count()
    page.fill("#opinion", "需要纠正动作含义")
    click("reject")
    check("退回修改 · 未发布")
    click("page-4")
    page.select_option("#limit", "2")
    click("run")
    check("终验通过")
    assert json.loads(download("download"))[0]["actions"]["K4"] == "denied"
    click("page-5")
    page.fill("#opinion", "两次回放已确认")
    click("agree")
    check("同意送审 · 未发布")
    audit = download("export")
    assert "PRIVATELOG" not in audit
    last = json.loads(audit)["events"][-1]
    assert not last["published"] and last["comment"] == "两次回放已确认"
    for width in (390, 790, 1070, 1440):
        page.set_viewport_size({"width": width, "height": 900})
        for index in range(6):
            click("page-" + str(index))
            assert page.evaluate("document.documentElement.scrollWidth") <= width, (index, width)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium", help="可选的 Chromium 可执行文件路径")
    parser.add_argument("--colab", action="store_true", help="增加本地模拟回调测试")
    args = parser.parse_args()
    with studio.server(0) as app, tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        folder = Path(tmp).resolve()
        build(folder)
        Thread(target=app.serve_forever, daemon=True).start()
        targets = {"local": f"http://127.0.0.1:{app.server_port}/",
                   "offline": (folder / "LogPilot_Studio.html").as_uri()}
        if args.colab:
            targets["mock-colab"] = None
        for mode, url in targets.items():
            browser = pw.chromium.launch(executable_path=args.chromium, headless=True)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            if url:
                page.goto(url)
            else:
                mock_colab(page, folder)
            exercise(page, mode)
            assert not errors, errors
            print(mode, "通过，6 个页面 × 4 个视口宽度")
            browser.close()
        app.shutdown()


if __name__ == "__main__":
    main()
