"use strict";
// The offline edition does not load this module. The only browser destination is loopback.
function PocketGateway({$,esc,dialog,notify,aiInputs,showSuggestions,all}){
  const extension=location.protocol==="chrome-extension:";
  const api=extension?"http://127.0.0.1:18765/api":"/api";
  const presets={
    qwen:["通义千问 · 百炼（北京）","https://dashscope.aliyuncs.com/compatible-mode/v1","qwen-plus"],
    openai:["OpenAI · GPT","https://api.openai.com/v1","gpt-5-mini"],
    local:["本机 · Ollama","http://127.0.0.1:11434/v1","qwen3:4b"],
    custom:["自定义 · OpenAI 兼容","",""]
  };
  let live=null, pending=null, gen=0;
  const localReview=$("ai").onclick;
  const label=$("connection");
  const status=(text,bad=false)=>{
    if(!$("apiMessage"))return;
    $("apiMessage").textContent=text;
    $("apiMessage").classList.toggle("problem",bad);
  };
  function stop(){
    gen++;
    pending?.abort();pending=null;
    if($("secret"))$("secret").value="";
  }
  $("modal").addEventListener("close", stop);
  const opts=(data)=>({method:"POST",headers:{"Content-Type":"application/json","X-Pocket":"1"},
    body:JSON.stringify(data),credentials:"omit",redirect:"error",referrerPolicy:"no-referrer",cache:"no-store"});
  function discard(sid){
    if(sid)fetch(api,{...opts({action:"forget",sid}),keepalive:true}).catch(()=>{});
  }
  function clear(){
    stop();discard(live?.sid);live=null;
    label.textContent="仅本地";$("settings").classList.remove("configured");
  }
  window.addEventListener("pagehide",clear);
  $("wipe").addEventListener("click",clear);

  async function request(data){
    const controller=new AbortController();
    pending=controller;
    const timer=setTimeout(()=>controller.abort(),42000);
    let reply;
    try{
      const response=await fetch(api,{...opts(data),signal:controller.signal});
      if(!response.ok)throw Error();
      reply=await response.json();
    }catch{
      throw Error(controller.signal.aborted?"请求超时或已取消。":"本机助手不可用。请先运行 LogPilot_Pocket_AI.py，再重新配置。");
    }finally{
      if(pending===controller)pending=null;
      clearTimeout(timer);
    }
    if(!reply?.ok)throw Error(reply?.error||"本机接口返回异常。");
    return reply;
  }

  function settings(){
    stop();
    const start=live?.provider||"qwen";
    const option=Object.entries(presets).map(([k,p])=>`<option value="${k}" ${k===start?"selected":""}>${p[0]}</option>`).join("");
    dialog("模型接口设置",`<div id="settingsPanel">
      <div class="connectionBar"><strong>${live?"会话已启用":"默认仅在本机处理"}</strong>
        ${live?'<button class="text" id="forget">断开并清除令牌</button>':'<span>Chat Completions</span>'}</div>
      <div class="configGrid"><label>服务商<select id="provider">${option}</select></label>
      <label>模型 ID<input id="modelId" autocomplete="off" spellcheck="false" placeholder="填写网关提供的模型名" maxlength="160"></label></div>
      <label>接口地址 · Base URL<input id="base" type="url" autocapitalize="off" autocomplete="off" spellcheck="false" maxlength="512" placeholder="https://gateway.example.com/v1"></label>
      <small id="endpoint"></small>
      <label>API Key / 令牌<input id="secret" type="password" autocomplete="off" spellcheck="false" maxlength="4096" placeholder="只填令牌，不含 Bearer"></label>
      <small id="keyHint"></small>
      <div class="modelNote">启用仅在本机暂存配置。测试会向所选地址发送一条固定请求，不带日志，可能产生 API 费用。请只连接你信任且获准使用的服务。</div>
      <div id="apiMessage" role="status"></div>
      <div class="configActions"><button id="testConnection">测试连接</button><button id="enable" class="primary">本次启用</button></div>
    </div>`);
    const provider=$("provider"),base=$("base"),model=$("modelId"),secret=$("secret");
    const test=$("testConnection"),enable=$("enable");
    let editing=!live;
    function showDestination(){
      const u=base.value.trim().replace(/\/+$/,"");
      let full="";
      try{
        const url=new URL(u);
        if(url.username||url.password||url.hash||url.search||!["http:","https:"].includes(url.protocol))throw Error();
        full=url.origin+(url.pathname==="/" ? "/v1" : url.pathname);
        if(!full.endsWith("/chat/completions"))full+="/chat/completions";
      }catch{}
      $("endpoint").textContent=full?"请求地址　"+full:"填写 Base URL 或完整 /chat/completions 地址。禁止 URL 内携带密钥。";
      $("keyHint").textContent=!editing?"本次会话已配置。任何修改都需重新确认令牌。":
        provider.value==="qwen"?"使用北京地域 API Key。其他地域请选择自定义并填写控制台提供的地址。":
        provider.value==="local"?"本机服务未启用鉴权时留空。模型 ID 请按实际已安装名称填写。":
        provider.value==="openai"?"使用 OpenAI API Key。ChatGPT 订阅与 API 分开计费。":"无鉴权网关可留空。远程地址仅支持 HTTPS。";
      secret.placeholder=editing?"只填令牌，不含 Bearer":"已保存在本机进程内存中，令牌不回显";
      enable.textContent=editing?"本次启用":"完成";
    }
    function fill(){
      const [,url,id]=presets[provider.value];
      base.value=editing?url:live.endpoint;
      model.value=editing?id:live.model;
      base.readOnly=provider.value!=="custom";
      secret.value="";status("");showDestination();
    }
    provider.onchange=()=>{editing=true;fill();};
    base.oninput=()=>{editing=true;secret.value="";status("");showDestination();};
    model.oninput=secret.oninput=()=>{editing=true;status("");showDestination();};
    fill();
    if($("forget"))$("forget").onclick=()=>{clear();$("modal").close();notify("已切回本地处理");};
    async function perform(action){
      if(action==="enable"&&!editing){$("modal").close();return;}
      const me=gen, switching=editing;
      const args=editing?{profile:{provider:provider.value,url:base.value.trim(),model:model.value.trim(),token:secret.value.trim()}}:{sid:live.sid};
      for(const x of [test,enable,provider,base,model,secret])x.disabled=true;
      status(action==="test"?"正在发送固定测试请求…":"正在建立本机会话…");
      try{
        const reply=await request({action,...args});
        if(me!==gen){if(reply.sid)discard(reply.sid);return;}
        if(action==="test"){
          status(switching?"连接成功。点击「本次启用」后即可复核字段。":"连接成功。当前接口可用。");
        }else{
          discard(live?.sid);
          live={provider:provider.value,sid:reply.sid,endpoint:reply.endpoint,model:reply.model};
          secret.value="";label.textContent="API · "+live.model;
          $("settings").classList.add("configured");$("modal").close();
          notify("已启用。点击 AI 复核，再确认发送的字段。");
        }
      }catch(e){if(me===gen)status(e.message,true);}
      finally{for(const x of [test,enable,provider,base,model,secret])x.disabled=false;}
    }
    test.onclick=()=>perform("test");
    enable.onclick=()=>perform("enable");
  }
  $("settings").onclick=settings;

  $("ai").onclick=async()=>{
    if(!live){
      await localReview();
      if($("modal").open&&$("runai")){
        const go=document.createElement("button");
        go.textContent="配置 Qwen、GPT 或企业接口";go.onclick=settings;$("modalbody").append(go);
      }
      return;
    }
    const items=aiInputs(),conf=live,me=++gen;
    dialog("AI 复核 · 确认发送范围",`<div class="modelNote"><b>${esc(conf.model)}</b><br>${esc(conf.endpoint)}</div>
      <p>只发送勾选项的编号、原始键名和类型，以及固定的映射要求与允许目标。日志值、正文和自定义映射不会发送。请排除内部敏感键名。</p>
      <div class="row"><button class="text" id="selectNone">取消全选</button><button class="text" id="restore">恢复推荐</button></div>
      <div class="toSend">${items.map(i=>`<label><input type="checkbox" data-send="${i.id}" ${(all()[i.id].defaultPick && all()[i.id].selected)?"checked":""}>
      <b>${esc(i.key)}</b><code>${i.kind}</code></label>`).join("")||"没有适合复核的字段。"}</div>
      <div id="apiMessage" role="status"></div>
      <div class="configActions"><button id="back">模型设置</button><button id="submitFields" class="primary">确认发送</button></div>`);
    const submit=$("submitFields"),checks=Array.from(document.querySelectorAll("[data-send]"));
    const chosen=()=>items.filter((i,n)=>checks[n].checked);
    function update(){
      const n=chosen().length;submit.textContent=`确认发送 ${n} 个字段`;
      submit.disabled=n===0;
    }
    function reset(keep){checks.forEach(c=>c.checked=keep&&all()[Number(c.dataset.send)].defaultPick&&all()[Number(c.dataset.send)].selected);update();}
    $("selectNone").onclick=()=>reset(false);$("restore").onclick=()=>reset(true);
    $("back").onclick=settings;
    checks.forEach(c=>c.onchange=update);update();
    submit.onclick=async()=>{
      const fields=chosen();
      if(!fields.length||me!==gen)return;
      const controls=[submit,$("selectNone"),$("restore"),$("back"),...checks];
      controls.forEach(x=>x.disabled=true);
      status("请求已提交。返回后仍需逐项确认，关闭窗口不撤回已发请求。");
      try{
        const response=await request({action:"review",sid:conf.sid,items:fields});
        if(me!==gen)return;
        showSuggestions(fields,response.suggestions);
      }catch(e){
        if(me===gen)status(e.message,true);
      }finally{controls.forEach(x=>x.disabled=false);}
    };
  };
}
