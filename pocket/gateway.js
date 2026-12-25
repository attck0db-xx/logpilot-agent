"use strict";
function PocketGateway({$,esc,dialog,notify,aiInputs,all,copy,showAll}){
  const C=PocketConnector, providers=C.providers;
  const extension=Boolean(globalThis.chrome?.runtime?.id);
  const api=extension?"http://127.0.0.1:18765/api":"/api";
  const targets=Pocket.names.filter(n=>!n.startsWith("log.syslog."));
  const localReview=$("ai").onclick, label=$("connection");
  const coach=PocketCoach({$,esc,dialog,notify,aiInputs,all,copy,showAll,settings,localModel:localReview});
  const TTL=30*60*1000;
  let live=null,pending=null,gen=0,expiry,countdown;
  const limits=new Map();
  // A connection test and a review share a chat endpoint. Model discovery is independent.
  const limitKey=(conf,action)=>JSON.stringify([conf.endpoint,action==="models"?null:conf.model]);
  const limited=conf=>limits.get(limitKey(conf,"review"));
  function status(text,bad=false){
    clearInterval(countdown);
    const box=$("apiMessage");
    if(!box)return;
    box.textContent=text;
    box.classList.remove("limitNotice");
    box.classList.toggle("problem",bad);
    if(text&&box.closest("#settingsPanel"))box.scrollIntoView({block:"nearest"});
  }
  function showLimit(error,provider,model,action,update=()=>{}){
    const qiniu=provider==="qiniu",free=qiniu&&model===C.freeId&&action!=="models";
    const [title,help]={
      RPM:["每分钟请求数受限（RPM）","请降低调用频率。连接测试也会发送一次对话请求。"],
      TPM:["每分钟 Token 用量受限（TPM）","稍后再试，可精简勾选范围。请求还会附上固定任务说明。"],
      TPD:["每日 Token 用量受限（TPD）","请核对每日用量，等额度重置后再试。"],
      QUOTA:["可用额度不足","请核对账号和模型额度，连续重试无法补充额度。"],
      UNKNOWN:["调用受限","未识别到具体限制。请按时间、模型和 429 查询服务商请求日志。"]
    }[error.kind];
    status("",true);
    const box=$("apiMessage"),heading=document.createElement("strong");
    box.classList.add("limitNotice");
    heading.textContent="HTTP 429 · "+title;
    box.append(heading,document.createTextNode(help));
    if(free&&["TPD","QUOTA"].includes(error.kind)){
      box.append(" 七牛云活动额度由同一账号共享，每日北京时间 00:00 重置。");
    }
    const wait=document.createElement("div");
    wait.className="limitWait";box.append(wait);
    if(qiniu){
      const link=document.createElement("a");
      link.href="https://portal.qiniu.com/ai-inference/request-log";
      link.target="_blank";link.rel="noopener noreferrer";link.textContent="查看七牛云请求日志 ↗";
      box.append(link);
    }
    const refresh=()=>{
      const left=error.remaining();
      update();
      if(!left){
        clearInterval(countdown);
        wait.textContent=action==="review"?"已保留勾选项，不会自动重发。":"不会自动重试。";
      }else{
        wait.textContent=(error.server?"服务端建议等待 ":"插件建议等待 ")+left+" 秒。不会自动重试。";
      }
    };
    refresh();
    if(error.remaining())countdown=setInterval(refresh,1000);
    (action==="review"?$("submitFields"):box).scrollIntoView({block:"nearest"});
  }
  function stop(){
    clearInterval(countdown);
    gen++;
    pending?.abort();pending=null;
    if($("secret"))$("secret").value="";
  }
  $("modal").addEventListener("close",stop);
  const opts=data=>({method:"POST",headers:{"Content-Type":"application/json","X-Pocket":"1"},
    body:JSON.stringify(data),credentials:"omit",redirect:"error",referrerPolicy:"no-referrer",cache:"no-store"});
  function discard(session){
    if(!session)return;
    if(session.direct)session.profile.token="";
    if(session.sid)fetch(api,{...opts({action:"forget",sid:session.sid}),keepalive:true}).catch(()=>{});
  }
  function updateLabel(){
    label.textContent=live?(limited(live)?"上次受限":live.verified?"已连通":"待验证")+" · "+live.model:"仅本地";
    label.title=live?(live.direct?"浏览器直连":"本机助手")+" · "+live.model:"仅在本地分析";
    $("settings").classList.toggle("configured",!!live);
    label.classList.toggle("untested",!!live&&(!live.verified||!!limited(live)));
  }
  function clear(){
    clearTimeout(expiry);stop();discard(live);live=null;limits.clear();coach.forget();updateLabel();
  }
  function expire(){
    if(!live)return;
    if(live.until>Date.now()){arm(live.until-Date.now());return;}
    clear();
    if($("modal").open)$("modal").close();
    notify("模型会话已过期，已切回本地分析。");
  }
  function arm(delay){clearTimeout(expiry);expiry=setTimeout(expire,delay);}
  function touch(){
    if(live){live.until=Date.now()+TTL;arm(TTL);}
  }
  window.addEventListener("pagehide",clear);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)expire();});
  $("wipe").addEventListener("click",clear);

  async function relay(data,signal){
    let reply;
    try{
      const response=await fetch(api,{...opts(data),signal});
      if(!response.ok)throw Error();
      reply=await response.json();
    }catch{
      throw Error(signal.aborted?"请求超时或已取消。":
        "本机助手未响应。请启动 1.4.1 版 LogPilot_Pocket_AI.py 并保持运行。"+(extension?"七牛云、百炼和 OpenAI 也可改用浏览器直连。":""));
    }
    if(reply?.status===429)throw new C.RateLimit(reply.kind,reply.seconds);
    if(!reply?.ok)throw Error(reply?.error||"本机接口返回异常。");
    return reply;
  }
  async function request(action,conf,items,mode="map"){
    if(action!=="models"&&conf.provider==="qiniu"&&conf.model===C.freeId&&!C.activeFree()){
      throw Error("当前不在七牛云该模型的活动期内，请重新获取模型并核对费用。");
    }
    const key=limitKey(conf,action);
    if(action!=="enable"&&limits.get(key)?.remaining())throw limits.get(key);
    const control=new AbortController();
    pending=control;
    const timer=setTimeout(()=>control.abort(),42000);
    try{
      if(conf.direct)return await C.direct(conf.profile,action,items,targets,control.signal,mode);
      const auth=conf.sid?{sid:conf.sid}:{profile:conf.profile};
      if(action==="review"){
        const reply=await relay({action:"guide",...auth,items,mode},control.signal);
        return PocketAdvisor.parse(reply.answer,items,targets,mode);
      }
      return await relay({action,...auth},control.signal);
    }catch(error){
      if(!control.signal.aborted&&error instanceof C.RateLimit)limits.set(key,error);
      throw error;
    }finally{
      if(pending===control)pending=null;
      clearTimeout(timer);
    }
  }
  function settings(){
    stop();
    const start=live?.provider||"qiniu";
    const options=Object.entries(providers).map(([k,p])=>`<option value="${k}" ${k===start?"selected":""}>${p.name}</option>`).join("");
    dialog("模型设置",`<div id="settingsPanel">
      <div class="connectionBar"><strong id="state" role="status"></strong>
        ${live?'<button class="text" id="forget">断开并清除令牌</button>':'<span>Chat Completions</span>'}</div>
      <div class="configGrid"><label>服务商<select id="provider">${options}</select></label>
      <label>连接方式<select id="route"><option value="direct">浏览器直连 · 无需 Python</option><option value="relay">本机助手 · Python</option></select></label></div>
      <label>接口地址 · Base URL<input id="base" type="url" autocapitalize="off" autocomplete="off" spellcheck="false" maxlength="512" placeholder="https://gateway.example.com/v1"></label>
      <small id="endpoint"></small>
      <div class="keyRow"><label>API Key / 令牌<input id="secret" type="password" autocomplete="off" spellcheck="false" maxlength="4096" placeholder="只填完整令牌，不含 Bearer"></label>
      <button id="getModels" class="accent">获取模型</button></div>
      <small id="keyHint"></small>
      <div class="keyRow" id="modelRow"><label>模型 ID<input id="modelId" autocomplete="off" spellcheck="false" placeholder="获取后选择，或手动填入模型 ID" maxlength="160"></label>
      <button id="chooseModel" aria-expanded="false" aria-controls="catalog" hidden>选择模型 ▾</button></div>
      <div id="catalog" hidden><input id="searchModels" type="search" autocomplete="off" placeholder="搜索模型 ID" aria-label="搜索模型 ID"><div id="modelOptions" role="group" aria-label="模型列表"></div></div>
      <small id="idHint"></small>
      <div class="modelNote" id="dataNote"></div>
      <div id="apiMessage" role="status"></div>
      <div class="configActions"><button id="testConnection">测试连接</button><button id="enable" class="primary">本次启用</button></div>
    </div>`);
    const provider=$("provider"),route=$("route"),base=$("base"),model=$("modelId"),secret=$("secret");
    const test=$("testConnection"),enable=$("enable"),get=$("getModels"),pick=$("chooseModel"),search=$("searchModels");
    const state=(text,kind="")=>{$("state").textContent=text;$("state").className=kind;};
    const current=()=>providers[provider.value];
    const isDirect=()=>extension&&route.value==="direct";
    let verified=!!live?.verified,editing=!live,reuse=!!live,ids=[];
    const active=()=>live&&!editing;
    function resetState(){
      verified=false;state("待测试");status("");
    }
    function listOpen(open){
      $("catalog").hidden=!open;pick.setAttribute("aria-expanded",String(open));
      if(open){search.value="";filterModels();search.focus();}
    }
    function clearList(){
      ids=[];pick.hidden=true;listOpen(false);
      $("modelOptions").replaceChildren();search.value="";
    }
    function filterModels(){
      const q=search.value.trim().toLowerCase(),box=$("modelOptions");
      const hits=ids.filter(id=>id.toLowerCase().includes(q));
      const nodes=hits.map(id=>{
        const b=document.createElement("button");
        b.type="button";b.textContent=id;b.dataset.model=id;
        b.setAttribute("aria-pressed",String(model.value===id));
        b.onclick=()=>{model.value=id;model.oninput();listOpen(false);model.focus();};
        return b;
      });
      box.replaceChildren(...nodes);
      if(!hits.length)box.textContent="未找到匹配项。可换个关键词或手动输入 ID。";
    }
    function modelHint(){
      const free=provider.value==="qiniu"&&model.value.trim()===C.freeId;
      $("idHint").textContent=free?(C.activeFree()?"七牛云限时模型 · 至 2026-12-31（北京时间），需实名及可用活动额度。":"该活动已结束，请重新获取模型。"):
        ids.length?"已读取 "+ids.length+" 个 ID。请选择支持文本对话的模型，具体权限和费用以服务商为准。":
        "填写模型的 API 名称，不能填密钥备注。未提供列表的网关可手动输入。";
    }
    function describe(){
      const d=isDirect();
      try{$("endpoint").textContent="对话请求　"+C.urls(base.value.trim()).chat;}
      catch{$("endpoint").textContent="请核对接口地址，不要在地址中填写密钥。";}
      $("keyHint").textContent=reuse?"此会话已有令牌，输入新令牌可替换。":
        provider.value==="qiniu"?"填入七牛云完整密钥，再点「获取模型」。列表查询不发送日志。":
        provider.value==="qwen"?"请使用百炼北京地域密钥，其他地域可用自定义地址。":
        provider.value==="openai"?"使用 OpenAI API Key，API 独立计费。":
        "仅无鉴权的受信网关可留空。请先启动本机助手。";
      $("dataNote").textContent=(d?"直连仅向所选站点申请权限，令牌仅在当前页面暂存。":
        "请先运行 Python 助手，令牌由本机进程暂存。")+
        "可直接点「本次启用」，不会自动发送日志。测试连接会额外调用一次模型，可能计费。";
      secret.placeholder=reuse?"本次已配置 · 不回显":"只填令牌，不带 Bearer";
      pick.hidden=!ids.length;
      enable.textContent=active()?"完成":"本次启用";
      modelHint();
    }
    function fill(){
      const p=current();
      base.value=active()?live.base:p.url;
      base.readOnly=provider.value!=="custom";
      model.value=active()?live.model:p.model;
      secret.value="";clearList();
      route.options[0].disabled=!extension||!p.direct;
      route.disabled=!extension||!p.direct;
      route.value=(active()?live.direct:extension&&p.direct)?"direct":"relay";
      if(active()&&limited(live)){
        state("上次调用受限 · 429","failed");
        showLimit(limited(live),live.provider,live.model,"test");
      }else if(live&&!editing)state(verified?"已连通 · 本次会话":"已启用 · 未验证",verified?"success":"");
      else resetState();
      describe();
    }
    function invalidate(){
      editing=true;reuse=false;secret.value="";clearList();resetState();
    }
    provider.onchange=()=>{invalidate();fill();};
    route.onchange=base.oninput=()=>{invalidate();describe();};
    secret.oninput=()=>{editing=true;reuse=false;clearList();resetState();describe();};
    model.oninput=()=>{
      editing=true;
      if(!isDirect()&&reuse){
        reuse=false;secret.value="";
      }
      resetState();describe();
    };
    search.oninput=filterModels;
    pick.onclick=()=>listOpen($("catalog").hidden);
    fill();
    if($("forget"))$("forget").onclick=()=>{clear();$("modal").close();notify("令牌已清除，已切回本地分析");};
    function config(action){
      if(active())return live;
      const direct=isDirect();
      const profile={provider:provider.value,url:base.value.trim(),model:model.value.trim(),
        token:reuse&&direct&&live?.direct?live.profile.token:secret.value.trim()};
      const endpoints=C.validate(profile,action!=="models",direct);
      return {direct,profile,provider:profile.provider,model:profile.model,base:profile.url,endpoint:endpoints.chat};
    }
    async function perform(action){
      if(action==="enable"&&active()){$("modal").close();return;}
      if(live&&live.until<=Date.now()){expire();return;}
      const me=gen;
      const fields=[test,enable,get,pick,provider,base,model,secret,route].filter(x=>!x.disabled);
      const startTime=performance.now();
      listOpen(false);
      try{
        const conf=config(action);
        fields.forEach(x=>x.disabled=true);
        status(action==="test"?"正在测试对话接口…":action==="models"?"正在读取模型 ID…":"正在建立会话…");
        const reply=action==="enable"&&conf.direct?{}:await request(action,conf);
        if(me!==gen){if(reply.sid)discard(reply);return;}
        if(action!=="enable")limits.delete(limitKey(conf,action));
        if(conf===live)touch();
        if(action==="models"){
          ids=C.models({data:reply.models.map(id=>({id}))},conf.profile?.token||"");
          const offer=provider.value==="qiniu"&&C.activeFree()&&ids.includes(C.freeId);
          if(offer){
            ids=[C.freeId,...ids.filter(id=>id!==C.freeId)];
            if(!model.value.trim()){model.value=C.freeId;model.oninput();}
          }
          describe();listOpen(true);
          status("已读取 "+ids.length+" 个模型。选好后可直接点「本次启用」。");
        }else if(action==="test"){
          verified=true;
          if(conf===live){live.verified=true;updateLabel();}
          state("已连通 · "+Math.round(performance.now()-startTime)+" ms","success");
          status("连接成功，仅验证了短句应答。"+(active()?"可请求 AI 建议。":"点击「本次启用」后可请求 AI 建议。"));
        }else{
          const next={provider:conf.provider,base:conf.base,model:conf.model,endpoint:conf.endpoint,direct:conf.direct,verified};
          if(conf.direct)next.profile=conf.profile;
          else{if(!reply.sid)throw Error("本机会话创建失败。");next.sid=reply.sid;}
          discard(live);live=next;coach.forget();touch();updateLabel();secret.value="";
          $("modal").close();notify("模型已启用。点击「AI 建议」选择用途和字段。");
        }
      }catch(e){
        if(me===gen){
          if(action==="test"){
            verified=false;
            if(active()){live.verified=false;updateLabel();}
          }
          if(e instanceof C.RateLimit){
            state(action==="models"?"列表查询受限":"对话调用受限","failed");
            showLimit(e,provider.value,model.value.trim(),action);
          }else{
            state(action==="models"?"列表获取失败":/^HTTP 50[234]/.test(e.message)?"模型网关异常":"请检查配置","failed");
            status(e.message+(action==="models"?" 也可以手动输入模型 ID。":""),true);
          }
        }
      }finally{fields.forEach(x=>x.disabled=false);}
    }
    get.onclick=()=>perform("models");
    test.onclick=()=>perform("test");
    enable.onclick=()=>perform("enable");
  }
  $("settings").onclick=settings;
  $("ai").onclick=()=>{
    if(live&&live.until<=Date.now()){expire();return;}
    stop();
    if(!live){
      dialog("AI 建议",`<section class="startGuide">
        <h3>这条日志可以怎么用？</h3>
        <p><b>字段映射</b>　解释字段含义与运营用途，找出未映射项和可能影响溯源的错误。</p>
        <p><b>告警思路</b>　结合已有字段，说明检测条件、缺少的证据和误报排查方法。</p>
        <div class="modelNote">当前仅在本地分析。启用接口后，发送前会再次核对键名和类型，不发送日志值。</div>
        <div class="configActions"><button class="text" id="onDevice">浏览器端侧模型</button><button id="localHelp">先看本地建议</button><button id="startAdvice" class="primary">模型设置</button></div></section>`);
      $("onDevice").onclick=localReview;$("localHelp").onclick=coach.local;$("startAdvice").onclick=settings;
      $("modal").scrollTop=0;
      return;
    }
    const items=aiInputs(),conf=live,me=gen;
    const prior=conf.selection?.get(all());
    let mode=prior?.mode||"map";
    const focus=PocketAdvisor.priority(items);
    dialog("AI 建议 · 选择用途",`<section class="requestGuide">
      <div class="goalSwitch">
      <button data-goal="map"><b>字段映射</b><small>哪些值得提取，为什么？</small></button>
      <button data-goal="detect"><b>告警思路</b><small>能检测什么，如何排除误报？</small></button></div>
      <div class="modelNote"><b>${esc(conf.model)}</b> · ${conf.direct?"浏览器直连":"本机助手"} · <span id="reviewState">${conf.verified?"已连通":"未验证"}</span><br>${esc(conf.endpoint)}</div>
      <p id="purpose"></p>
      <div class="row reviewTools"><button class="text" id="focusFields">易错字段</button><button class="text" id="unmapped">仅选待确认</button><button class="text" id="restore">恢复推荐</button><button class="text" id="selectNone">取消全选</button></div>
      <div class="toSend">${items.map(i=>`<label><input type="checkbox" data-send="${i.id}" ${(prior?prior.ids.has(i.id):all()[i.id].defaultPick&&all()[i.id].selected)?"checked":""}>
      <b>${esc(i.key)}</b><span class="localTarget">${esc(all()[i.id].target||"待确认")}</span><code>${i.kind}</code></label>`).join("")||"没有可以发送的字段。"}</div>
      <small>仅发送勾选的编号、键名与类型，附固定任务说明，映射时附允许的目标列表。当前映射和日志值留在本机。请先检查键名，调用可能计费。</small>
      <div id="apiMessage" role="status"></div>
      <div class="configActions"><button id="localHelp" class="text">看本地建议</button><button id="back">模型设置</button><button id="submitFields" class="primary">确认发送</button></div>
      </section>`);
    $("modal").scrollTop=0;
    const submit=$("submitFields"),checks=Array.from(document.querySelectorAll("[data-send]"));
    const goals=Array.from(document.querySelectorAll("[data-goal]"));
    const chosen=()=>items.filter((i,n)=>checks[n].checked);
    function update(){
      const selected=chosen(),n=selected.length,left=limited(conf)?.remaining()||0;
      if(!conf.selection)conf.selection=new WeakMap();
      conf.selection.set(all(),{mode,ids:new Set(selected.map(i=>i.id))});
      submit.textContent=left?`已选 ${n} 项 · 等待 ${left} 秒`:`确认发送 ${n} 个字段`;
      submit.disabled=n===0||left>0;
    }
    function chooseMode(next){
      mode=next;
      goals.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.goal===mode)));
      const hint=focus.some(i=>i.key.toLowerCase()==="transip")?"点「易错字段」对照 NAT 前后地址。":"模型最多建议 8 项。";
      $("purpose").textContent=mode==="map"?hint+"对照当前目标，勾选并采用才会写入映射。":
        "生成一条只读检测草案。建议同时选上时间、来源、动作与策略字段。";
      update();
    }
    goals.forEach(b=>b.onclick=()=>chooseMode(b.dataset.goal));
    function reviewLimit(error){
      $("reviewState").textContent="上次受限 · 429";
      showLimit(error,conf.provider,conf.model,"review",update);
    }
    function pick(test){checks.forEach((box,i)=>box.checked=test(items[i]));update();}
    const uncertain=i=>["待确认","近邻建议"].includes(all()[i.id].tag);
    $("unmapped").disabled=!items.some(uncertain);
    $("unmapped").onclick=()=>pick(uncertain);
    $("focusFields").disabled=!focus.length;
    $("focusFields").onclick=()=>pick(i=>focus.includes(i));
    $("selectNone").onclick=()=>pick(()=>false);
    $("restore").onclick=()=>pick(i=>all()[i.id].defaultPick&&all()[i.id].selected);
    $("back").onclick=settings;
    $("localHelp").onclick=()=>{stop();coach.local();};
    checks.forEach(c=>c.onchange=update);chooseMode(mode);
    if(limited(conf))reviewLimit(limited(conf));
    submit.onclick=async()=>{
      if(!live||live!==conf||live.until<=Date.now()){expire();return;}
      const fields=chosen();
      if(!fields.length||me!==gen||pending||limited(conf)?.remaining())return;
      limits.delete(limitKey(conf,"review"));
      $("reviewState").textContent="正在生成建议";
      const controls=Array.from(document.querySelectorAll(".requestGuide button,.requestGuide input")).filter(x=>!x.disabled);
      controls.forEach(x=>x.disabled=true);
      status("已提交一次请求。关闭窗口不能撤回已发送的内容。");
      try{
        const response=await request("review",conf,fields,mode);
        if(me!==gen)return;
        live.verified=true;touch();updateLabel();
        coach.result(fields,response,conf.model,mode);
      }catch(e){
        if(me===gen){
          live.verified=false;updateLabel();
          if(e instanceof C.RateLimit)reviewLimit(e);
          else{
            $("reviewState").textContent=/建议格式|答复|未获得/.test(e.message)?"答复未采用":"未取得建议";
            status(e.message,true);
            $("apiMessage").scrollIntoView({block:"nearest"});
          }
        }
      }finally{
        controls.forEach(x=>x.disabled=false);
        if(me===gen&&submit.isConnected)update();
      }
    };
  };
  return coach;
}
