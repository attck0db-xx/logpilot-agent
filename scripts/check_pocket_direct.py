"""Browser checks for the packaged extension. Chrome permissions and all model providers are simulated."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.build_pocket_ai import build

MOCK = """
window.chrome=window.chrome||{};
Object.defineProperty(window.chrome,"runtime",{value:{id:"demo-extension"}, configurable:true});
window.accept=true;
window.origins=[];
window.chrome.permissions={request:async ({origins})=>{window.origins.push(origins);return window.accept;}};
window.calls=[];
window.code=200;
window.rows=[{"id":"qiniu/conatus-free"},{"id":"chat-fast"},{"id":"chat-fast"},{"id":"<img>"},{"id":"sk-bad"}];
window.answer="OK";
window.fetch=async (url,init)=>{
  window.calls.push({url,method:init.method,auth:init.headers.Authorization,body:init.body||"",redirect:init.redirect,
                     credentials:init.credentials,cache:init.cache});
  if(window.hang)return new Promise((_,reject)=>init.signal.addEventListener("abort",()=>reject(new Error("closed"))));
  if(window.code===0)throw Error("DEMO-KEY-ONLY");
  const data=window.code!==200?{error:"DEMO-KEY-ONLY"}:init.method==="GET"?{data:window.rows}:
    {choices:[{message:{content:window.answer}}]};
  return new Response(JSON.stringify(data),{status:window.code});
};
const now=Date.parse("2026-12-25T09:00:00+08:00");
window.offset=0;
Date.now=()=>now+offset;
"""

def check(page,entry):
    page.add_init_script(MOCK)
    page.set_default_timeout(4500)
    errors,requests=[],[]
    page.on("request",lambda req:requests.append(req.url))
    page.on("pageerror",lambda err:errors.append(str(err)))
    see=page.locator
    click=page.click
    ev=page.evaluate
    val=page.input_value
    page.goto(entry.resolve().as_uri())
    page.fill("#input","srcip=192.0.2.35 newfield=DEMO_PRIVATE token=DEMO_SECRET")
    click("#direct")
    click("#settings")
    assert val("#provider")=="qiniu" and val("#route")=="direct"
    assert val("#base")=="https://api.qnaigc.com/v1"
    assert not ev("origins.length+calls.length")
    click("#getModels")
    expect(see("#apiMessage")).to_contain_text("API Key")
    assert not ev("origins.length+calls.length")
    key="DEMO-KEY-ONLY"
    page.fill("#secret",key)
    ev("accept=false")
    click("#getModels")
    expect(see("#apiMessage")).to_contain_text("访问权限")
    assert ev("calls.length")==0
    ev("accept=true")
    click("#getModels")
    expect(see("#catalog")).to_be_visible()
    assert see("#modelOptions button").count()==2
    assert val("#modelId")=="qiniu/conatus-free"
    assert ev("origins.every(x=>x.length===1 && x[0]==='https://api.qnaigc.com/*')")
    assert ev("calls[0].method==='GET' && !calls[0].body && calls[0].url==='https://api.qnaigc.com/v1/models'")
    page.fill("#searchModels","chat-f")
    assert see("#modelOptions button").count()==1
    click('[data-model="chat-fast"]')
    assert val("#modelId")=="chat-fast"
    click("#testConnection")
    expect(see("#apiMessage")).to_contain_text("连接成功")
    msg=json.loads(ev("calls[1].body"))
    assert msg=={"model":"chat-fast","messages":[{"role":"user","content":"Reply with OK only."}],"stream":False}
    assert ev("calls[1].url")==val("#base")+"/chat/completions"
    click("#enable")
    expect(see("#connection")).to_contain_text("已连通")
    assert ev("calls.length")==2
    click("#settings")
    assert not val("#secret")
    for width in (330,390,760,1100,1440):
        page.set_viewport_size({"width":width,"height":840})
        assert ev("document.documentElement.scrollWidth")<=width
        assert ev("document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth")
    click("#close")
    click("#ai")
    assert see("[data-send]").count()==2
    assert "DEMO_PRIVATE" not in see("#modal").inner_text()
    click("#unmapped")
    assert not page.is_checked('[data-send="0"]') and page.is_checked('[data-send="1"]')
    click("#restore")
    assert page.is_checked('[data-send="0"]') and not page.is_checked('[data-send="1"]')
    click("#selectNone")
    page.check('[data-send="1"]')
    assert ev("calls.length")==2
    ev("""answer='[{"id":1,"target":"rule.id"}]'""")
    click("#submitFields")
    expect(see("#apply")).to_be_visible()
    assert val('[data-name="1"]')==""
    sent=ev("calls[2].body")
    assert json.loads(json.loads(sent)["messages"][1]["content"])==[{"id":1,"key":"newfield","kind":"TEXT"}]
    assert all(marker not in sent for marker in ("DEMO_PRIVATE","DEMO_SECRET","192.0.2.35",key))
    assert ev("calls.every(x=>x.auth==='Bearer DEMO-KEY-ONLY'&&x.credentials==='omit'&&x.redirect==='error'&&x.cache==='no-store')")
    page.check('[data-proposal="1"]')
    click("#apply")
    assert val('[data-name="1"]')=="rule.id"
    click("#ai")
    ev("""answer='[{"id":0,"target":"bad.new"}]'""")
    click("#submitFields")
    expect(see("#apiMessage")).to_contain_text("不合规")
    click("#close")
    assert val('[data-name="1"]')=="rule.id"
    click("#settings")
    click("#forget")
    expect(see("#connection")).to_have_text("仅本地")
    click("#settings")
    assert not val("#secret")
    page.fill("#secret",key)
    for code in (401,403,404,429,500,0):
        before=ev("calls.length")
        ev("code="+str(code))
        click("#getModels")
        expect(see("#apiMessage")).to_contain_text(str(code) if code else "直连失败")
        assert key not in see("#modal").inner_text()
        assert ev("calls.length")==before+1
    ev("code=200;offset=14*86400000")
    click("#getModels")
    expect(see("#catalog")).to_be_visible()
    assert val("#modelId")==""
    click('[data-model="qiniu/conatus-free"]')
    count=ev("calls.length")
    click("#testConnection")
    assert "活动期" in see("#apiMessage").inner_text() and ev("calls.length")==count
    page.select_option("#provider","openai")
    assert not val("#secret") and val("#route")=="direct" and not see("#catalog").is_visible()
    page.fill("#secret",key)
    page.select_option("#route","relay")
    assert not val("#secret")
    page.select_option("#provider","custom")
    assert val("#route")=="relay" and see("#route").is_disabled()
    page.select_option("#provider","qwen")
    assert val("#route")=="direct"
    page.fill("#secret",key)
    click("#enable")
    expect(see("#connection")).to_contain_text("待验证")
    assert ev("calls.length")==count
    ev("offset+=31*60000;document.dispatchEvent(new Event('visibilitychange'))")
    expect(see("#connection")).to_have_text("仅本地")
    click("#settings")
    page.fill("#secret",key)
    ev("hang=true")
    click("#getModels")
    click("#close")
    click("#settings")
    assert not val("#secret")
    click("#close")
    click("#wipe")
    assert ev("localStorage.length+sessionStorage.length")==0
    assert not errors,errors
    assert all(r.startswith("file:///") for r in requests),requests
    print("PASS: packaged direct UI, simulated permissions and provider, no external requests.")

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument("--chromium")
    args=arg.parse_args()
    with TemporaryDirectory() as d,sync_playwright() as pw:
        folder=Path(d)
        build(folder)
        with ZipFile(folder/"LogPilot_Pocket_AI.zip") as z:
            z.extractall(folder)
        b=pw.chromium.launch(executable_path=args.chromium,headless=True)
        try:
            check(b.new_page(viewport={"width":1240,"height":850}),folder/"Chrome/index.html")
        finally:
            b.close()

if __name__=="__main__":
    main()
