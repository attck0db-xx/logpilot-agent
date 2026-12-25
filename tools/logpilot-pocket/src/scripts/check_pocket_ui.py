"""可选的端到端检查。使用临时生成文件，浏览器模型和剪贴板使用模拟接口。"""
import argparse
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright
from build_pocket import build


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium", help="指定本机 Chromium 路径")
    args = parser.parse_args()
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        root = Path(folder).resolve()
        build(root)
        with ZipFile(root / "LogPilot_Pocket_Chrome.zip") as z:
            assert z.testzip() is None
            z.extractall(root / "extension")
        check(pw, args.chromium, root)


def check(pw, chrome, root):
    b=pw.chromium.launch(executable_path=chrome,headless=True,args=['--disable-gpu'])
    page=b.new_page()
    page.set_default_timeout(7000)
    errors=[]; requests=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    page.on('request',lambda r:requests.append(r.url))
    page.on('console',lambda msg:print('browser',msg.text[:180]) if msg.type=='error' else None)
    page.add_init_script("""Object.defineProperty(navigator,'clipboard',{value:{writeText:async x=>window.copied=x}})""")
    def tap(x):page.locator(x).first.click()
    def txt(x):return page.locator(x).inner_text()
    def check(s):assert s in txt("body"),(s,txt('body')[-420:])
    for url in ((root/"LogPilot_Pocket.html").as_uri(),(root/"extension"/"index.html").as_uri()):
        page.goto(url)
        print('testing',url)
        for n in (0,1,2,3,5,4):
            page.select_option('#example',str(n))
            assert page.locator('#rows tr').count()>=6
            if n==3:check('同一目标')
            if n==5:
                check('transip')
                assert page.input_value('[data-name="7"]')=='network.iana_number'
                assert not page.input_value('[data-name="15"]')
        check("IPsec VPN 隧道已建立")
        assert "timestamp、eventtime" in txt("#attention")
        assert "logver" not in txt("#attention") and "devid" not in txt("#attention")
        tap("#locate")
        assert page.locator("#rows tr").count()==2
        tap('[data-filter="all"]')
        for width in (1440,1100,970,760,390,330):
            page.set_viewport_size({"width":width,"height":915})
            assert page.evaluate("document.documentElement.scrollWidth")<=width,width
        page.select_option('#example','0')
        for width in (1440,1100,970,760,390,330):
            page.set_viewport_size({"width":width,"height":915})
            assert page.evaluate("document.documentElement.scrollWidth")<=width,width
        page.set_viewport_size({"width":1290,"height":930})
        raw='<189>logver=4321 subtype=vpn action=tunnel-up remip=192.0.2.85 user=local-user token=secret-marker msg="<img src=x>"'
        page.fill("#input",raw)
        tap("#direct")
        assert page.input_value("#input")==raw
        assert "192.0.2.85" in txt("#highlights") and "local-user" in txt("#rows")
        assert "secret-marker" not in txt("#rows")+txt("#highlights")
        assert page.locator("img").count()==0
        page.fill('[aria-label="logver 的目标键名"]','custom.format_version')
        tap("#copySafe")
        cp=page.evaluate("window.copied")
        assert "local-user" not in cp and "192.0.2.85" not in cp and "secret-marker" not in cp
        for tab in ["json","dict","regex","splunk","grok"]:
            tap(f'[data-tab="{tab}"]')
            tap("#copy")
            value=page.evaluate("window.copied")
            assert all(x not in value for x in ["4321","local-user","tunnel-up","secret-marker","192.0.2.85"])
        tap("#analyze")
        assert page.input_value("#input")=="" and page.locator("#highlights").is_hidden()
        assert "local-user" not in page.content() and "192.0.2.85" not in page.content()
        assert page.input_value('[aria-label="logver 的目标键名"]')=="custom.format_version"
        tap("#direct")
        assert "重新粘贴" in txt("#toast")
        page.fill("#input",raw)
        tap("#direct")
        page.fill("#input","user=other")
        assert "local-user" not in page.content() and page.locator("#work").is_hidden()
        page.locator("#input").press("Control+Enter")
        assert page.input_value("#input")=="" and "other" not in txt("#rows")
        page.fill("#input","src=10.0.0.1 src=192.0.2.2 dstport=99999")
        tap("#direct")
        assert "src" in txt("#attention") and "dstport" in txt("#attention")
        tap('#wipe')
        assert not page.input_value("#input") and '99999' not in page.content()
        page.fill('#input','<134>1 2026-12-24T10:00:00Z fw-one filter 345 FLOW - src=192.0.2.41 dst=192.0.2.41 dstport=443 user="user-sentinel" token=credential-sentinel privateKey=hiddenTest newfield=custom-sentinel comment="<img src=x onerror=alert(1)>"')
        tap('#analyze')
        assert page.input_value('#input')==''
        check('脱敏预览')
        assert page.locator('img').count()==0
        def protect(s):
            for x in ('credential-sentinel','user-sentinel','custom-sentinel','192.0.2.41','fw-one','hiddenTest','onerror=alert(1)'):assert x not in s,x
        protect(txt('body'))
        tap('#copySafe')
        cp=page.evaluate('window.copied')
        protect(cp)
        assert cp.count('<IP_01>')==2,cp
        page.fill('[aria-label="newfield 的目标键名"]','custom.ticket')
        for tab in ['json','dict','regex','splunk','grok']:
            tap(f'[data-tab="{tab}"]')
            tap('#copy')
            value=page.evaluate('window.copied')
            protect(value)
            if tab=='json':assert json.loads(value)['custom.ticket'].startswith('<')
            if tab=='dict':assert json.loads(value)['newfield']=='custom.ticket'
            if tab=='splunk':assert '| rex field=_raw' in value
            if tab=='grok':assert '(?<custom_ticket>' in value
            with page.expect_download() as dl:tap('#save')
            out=dl.value.path().read_text()
            assert out.strip()==value.strip()
            protect(out)
        tap('[data-tab="regex"]')
        assert page.locator('[aria-label="选择 src"]').is_disabled()
        tap('[aria-label="复制 dst 的语句"]')
        expr=page.evaluate('window.copied')
        assert re.search(expr,"dst=192.0.2.199 src=1.1.1.1")[1]=="192.0.2.199"
        page.fill('[aria-label="newfield 的目标键名"]','source.ip')
        assert page.locator('#copy').is_disabled()
        page.fill('[aria-label="newfield 的目标键名"]','custom.ticket')
        tap('#none')
        assert page.locator('#copy').is_disabled()
        tap('#pick')
        tap('#ai')
        page.wait_for_selector('#runai')
        assert page.locator('#runai').is_disabled()
        tap('#close')
        page.evaluate("""window.LanguageModel={availability:async()=>'available',create:async()=>({prompt:async s=>{window.sent=s;return JSON.stringify([{id:13,target:"rule.id"},{id:11,target:"source.ip"},{id:88,target:"custom.exploit"}])},destroy(){}})}""")
        tap('#ai')
        tap('#runai')
        page.wait_for_selector('#apply')
        protect(page.evaluate('window.sent'))
        assert 'privateKey' not in page.evaluate('window.sent')
        assert page.locator('[data-proposal]').count()==1
        tap('[data-proposal]');tap('#apply')
        assert page.input_value('[aria-label="newfield 的目标键名"]')=='rule.id'
        page.evaluate("""window.LanguageModel.create=async()=>({prompt:async x=>'<script>bad()</script>',destroy(){}})""")
        tap('#ai');tap('#runai')
        check('已有映射未修改')
        tap('#close')
        page.set_input_files('#file',{'name':'fixture.log','mimeType':'text/plain','buffer':b'user=test account=other'})
        expect(page.locator("#input")).to_have_value("user=test account=other")
        tap('#analyze');check('多个字段')
        tap('#wipe')
        assert 'newfield' not in txt('body')
        assert page.evaluate('localStorage.length + sessionStorage.length')==0
        assert not errors,errors
        assert all(r.startswith("file:///") for r in requests),requests
        print('PASS: 6 samples, 6 widths, both modes, warnings, 5 downloads, clipboard, model stub, no network.')
    b.close()

if __name__ == "__main__":
    main()
