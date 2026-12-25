"use strict";
// Display model text as text only. Only validated standard targets can change a row.
function PocketCoach({$,esc,dialog,notify,all,aiInputs,copy,showAll,settings,localModel}){
  const A=PocketAdvisor;
  let last=new WeakMap();
  const bar=document.createElement("div");
  bar.id="coachBar";bar.hidden=true;
  $("work").before(bar);
  function render(){
    const rows=all(),[label,tip]=A.context(rows);
    bar.hidden=!rows.length;
    if(bar.hidden){bar.replaceChildren();return;}
    bar.innerHTML=`<div><b>本地初筛 · ${esc(label)}</b><span>${esc(tip)}</span></div>
      <div class="coachTools"><button class="text" id="localGuide">查看本地建议</button>
      ${last.has(rows)?'<button class="accent" id="showLast">上次 AI 建议</button>':""}</div>`;
    $("localGuide").onclick=local;
    if($("showLast"))$("showLast").onclick=()=>display(last.get(rows).current);
  }
  function local(){
    const items=aiInputs(),focus= A.priority(items);
    const ranked=[...new Set([...focus,...items.filter(i=>all()[i.id].tag==="待确认"),...items])].slice(0,8);
    display({suggestions:A.local(all(),ranked),items:ranked,source:"本地规则",local:true});
  }
  function result(items,reply,source,mode){
    const item={...reply,items,source,mode};
    const cache=last.get(all())||{};
    cache[mode]=item;cache.current=item;
    last.set(all(),cache);render();display(item);
  }
  function display({items,suggestions,note,mode,source,local:isLocal}){
    const rows=all(),[label,tip]=A.context(rows);
    const title=isLocal?"本地建议":mode==="detect"?"AI 建议 · 告警思路":"AI 建议 · 字段映射";
    const list=suggestions.map(s=>({s,r:rows[s.id],...A.assess(rows,s)}));
    const impact=x=>x.apply?0:x.label==="已拦截"?1:x.label==="待核对"?2:3;
    list.sort((a,b)=>impact(a)-impact(b));
    const {n,text}=A.summary(list);
    const intro=note?"只读建议 · 不写入映射":text;
    const check=note?A.noteCheck(mode,items):"";
    const lines=[title+" | "+source,intro];
    if(isLocal)lines.push(label+" · "+tip);
    if(note)lines.push("参考字段　"+items.map(i=>i.key).join("、"),note);
    if(check)lines.push("本地核查　"+check);
    const cards=list.map(({s,r,apply,label,note:warning})=>{
      const def=Pocket.definitions.get(s.target);
      const meaning=s.meaning||def?.[1]||r.why;
      const target=s.target||(r.target?"保留当前目标":"暂不映射"),current=r.target||"未指定";
      const reminder=isLocal?"":A.caution(r.key);
      lines.push("",r.key+" → "+target+"（"+label+"，当前 "+current+"）",meaning);
      if(s.reason)lines.push("用途　"+s.reason);
      if(s.check)lines.push("核查　"+s.check);
      if(reminder)lines.push("本地核查　"+reminder);
      if(warning)lines.push(warning);
      return `<article class="suggestion ${apply?"candidate":label==="已拦截"?"blocked":""}">
        <div class="suggestHeading">${apply?`<input type="checkbox" data-proposal="${s.id}" aria-label="采用 ${esc(r.key)} 的建议">`:""}
          <code>${esc(r.key)}</code><span>→</span><code>${esc(target)}</code><b>${label}</b></div>
        <p>${esc(meaning)}</p>${s.reason?`<p><strong>运营用途</strong>${esc(s.reason)}</p>`:""}
        ${s.check?`<p><strong>需要核查</strong>${esc(s.check)}</p>`:""}
        ${reminder?`<p class="localCaution"><strong>本地核查</strong>${esc(reminder)}</p>`:""}
        <small>当前目标　${esc(current)}${warning?"　"+esc(warning):""}</small></article>`;
    }).join("");
    dialog(title,`<div class="guideResult"><div class="guideHead">
       <div><b>${intro}</b><small>${esc(source)} · ${isLocal?"未调用模型":"基于所选键名和类型，请核实厂商定义"}</small></div>
       <button id="copyAdvice" class="text">复制建议</button></div>
       ${isLocal?`<div class="guideIntro"><strong>${esc(label)}</strong>　${esc(tip)}<p>以下为本机词表与类型检查结果。启用模型后可请求字段解释和告警思路。</p></div>`:""}
       ${note?`<section class="noteText"><b>${mode==="detect"?"检测设计草案":"模型返回了文字，未提取可应用的映射"}</b>
       ${check?`<p class="localCaution"><strong>本地核查</strong>${esc(check)}</p>`:""}
       <p>${esc(note)}</p><small>本次所选　${esc(items.map(i=>i.key).join("、"))}</small></section>`:""}
       ${!note&&!list.length?'<p>没有可采用的字段建议。保留当前映射，先核对设备日志范本。</p>':""}
       ${cards}</div>
       <div class="guideBottom"><div id="applyError" role="status"></div>
       <div class="configActions">${isLocal?'<button id="onDevice" class="text">浏览器端侧模型</button><button id="startAdvice">模型设置</button>':'<button id="returnAdvice">重新选择</button>'}
       ${n?'<button id="apply" disabled class="primary">勾选后采用</button>':'<button id="doneAdvice" class="primary">知道了</button>'}</div></div>`);
    const other=!isLocal&&last.get(rows)?.[mode==="map"?"detect":"map"];
    if(other){
      const switchView=document.createElement("button");
      switchView.className="text";switchView.id="otherResult";
      switchView.textContent=other.mode==="map"?"查看上次字段建议":"查看上次告警思路";
      switchView.onclick=()=>display(other);
      $("copyAdvice").before(switchView);
    }
    $("modal").scrollTop=0;
    $("copyAdvice").onclick=()=>copy(lines.join("\n"));
    if($("startAdvice"))$("startAdvice").onclick=settings;
    if($("onDevice"))$("onDevice").onclick=localModel;
    if($("returnAdvice"))$("returnAdvice").onclick=()=>$("ai").click();
    if($("doneAdvice"))$("doneAdvice").onclick=()=>$("modal").close();
    const apply=$("apply");if(!apply)return;
    const checked=()=>list.filter(x=>x.apply&&document.querySelector('[data-proposal="'+x.s.id+'"]')?.checked);
    const validate=()=>{
      const changes=checked();
      const projection=rows.map(r=>{
        const hit=changes.find(x=>x.r===r);
        return hit?{...r,target:hit.s.target,selected:true}:r;
      });
      const problem=changes.length?Pocket.error(projection.filter(r=>r.selected)):"";
      $("applyError").textContent=problem;
      apply.disabled=!!problem||!changes.length;
      apply.textContent=changes.length?"采用 "+changes.length+" 项建议":"勾选后采用";
      return problem?[]:changes;
    };
    document.querySelectorAll("[data-proposal]").forEach(box=>box.onchange=validate);
    apply.onclick=()=>{
      if(all()!==rows)return;
      const changes=validate();
      if(!changes.length||changes.some(x=>!A.assess(rows,x.s).apply))return;
      changes.forEach(({s,r})=>{
        r.target=s.target;r.selected=true;r.tag=isLocal?"本地建议":"AI 建议";
        r.why=[s.meaning||Pocket.definitions.get(s.target)[1],s.reason,s.check].filter(Boolean).join(" ");
      });
      $("modal").close();showAll();$("work").scrollIntoView({block:"start"});
      notify("已采用 "+changes.length+" 项。可查看映射表或提取式。");
    };
  }
  return {local,render,result,forget(){last=new WeakMap();render();}};
}
