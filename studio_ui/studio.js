const root = document.getElementById("lp-studio");
const offline = BOOT.mode === "offline";
const pages = [
  ["运营总览", "grid", "总览使用固定合成样本。自定义批次的结果请在「日志接入」查看。"],
  ["日志接入", "layers", "先识别格式，再按厂商与版本归一化。选择一行查看原始证据。"],
  ["AI 映射助手", "stars", "用合成手册生成 Codex 任务，在本地复核返回的条款引用。"],
  ["质量评估", "chart", "用同一批 16 条标注日志对照基线与候选，逐条解释差异。"],
  ["Agent 工作台", "branch", "按手册证据限制每轮改动。开发集通过后，再执行独立终验。"],
  ["审计中心", "audit", "保留本次会话的修订与人工意见。刷新会清空记录，请先导出。"]
];
const paths = {
  grid:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  layers:"M12 3 2 8l10 5 10-5z M2 12l10 5 10-5 M2 16l10 5 10-5",
  stars:"m10 4 2.3 6.5L19 13l-6.7 2.3L10 22l-2.4-6.7L1 13l6.6-2.5z M19 2v6m-3-3h6",
  chart:"M3 3v18h18 M8 16v-5m5 5V5m5 11V8",
  branch:"M6 8v8m3 3h3a6 6 0 0 0 6-6V8 M3 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0 M15 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0 M3 19a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
  audit:"M9 4H5v17h14V4h-4 M9 2h6v4H9z M8 13l3 3 5-6",
  logs:"M4 3h12l4 4v14H4z M15 3v5h5 M8 12h8m-8 4h6",
  check:"M22 12a10 10 0 1 1-10-10 10 10 0 0 1 10 10 M7.5 12l3 3 6-6",
  focus:"M3 9V4h5m8 0h5v5m0 6v5h-5m-8 0H3v-5 M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  bell:"M18 9a6 6 0 0 0-12 0C6 15 3 16 3 17h18c0-1-3-2-3-8 M10 20q2 3 4 0",
  down:"M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5",
  right:"M4 12h16m-6-6 6 6-6 6", next:"m9 6 6 6-6 6", close:"m6 6 12 12M6 18 18 6",
  play:"M6 4v16l14-8z", upload:"M12 15V3m-5 5 5-5 5 5 M4 15v5h16v-5",
  shield:"M12 2 3 6v5q0 7 9 11 9-4 9-11V6z M8 12l3 3 5-6",
  info:"M22 12a10 10 0 1 1-10-10 10 10 0 0 1 10 10 M12 11v5m0-9v.5",
  book:"M12 6Q8 3 2 4v15q6-1 10 2 4-3 10-2V4q-6-1-10 2v15"
};
const icon = key => `<svg class="ic" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`;
const esc = x => String(x ?? "—").replace(/[&<>"']/g, v => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[v]));
const pretty = v => JSON.stringify(v, null, 2);
const pct = n => n == null ? "—" : Number((100*n).toFixed(2)) + "%";
const pre = x => `<pre>${esc(typeof x === "string" ? x : pretty(x))}</pre>`;
const button = (action, text, style="", glyph="") =>
  `<button class="${style}" data-act="${action}">${glyph ? icon(glyph) : ""}${text}</button>`;
const link = (action, text) => button(action, text+icon("right"), "link");
const tag = (text, tone="teal") => `<span class="tag ${tone}">${esc(text)}</span>`;
const badge = value => ({ready:tag("可回放"), review:tag("待复核","amber"), error:tag("异常","red")})[value];
const options = (pairs, value) => Object.entries(pairs).map(([k,v]) =>
  `<option value="${esc(k)}" ${value===k?"selected":""}>${esc(v)}</option>`).join("");
const note = text => `<div class="note">${icon("info")}<div>${text}</div></div>`;
const panel = (title, inside, side="") =>
  `<section class="panel"><div class="panelhead"><h2>${title}</h2>${side}</div>${inside}</section>`;
const table = (head, rows) =>
  `<div class="scroll"><table><thead><tr>${head.map(x=>`<th>${x}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
const cell = items => `<tr>${items.map(v=>`<td>${v}</td>`).join("")}</tr>`;
const $ = id => root.querySelector("#"+id);
const envLabel = {local:"本机运行",colab:"Colab 运行",offline:"离线回放"}[BOOT.mode];
const input = { ...BOOT.samples.quality };
const labels = {conflict:"字段冲突", missing:"字段缺失", unknown_action:"未知动作", invalid:"取值无效",
  parse_error:"解析失败", unknown_profile:"未知版本", ambiguous_format:"格式歧义"};
let view=0, batch=BOOT.batch, sample="quality", trial="inverted", filter="all", draft=BOOT.drafts.seed;
let review=null, limit=2, current=BOOT.initial, currentText=draft, lastLimit=2, run=1, marked=false;
let audit=[], busy=false, toastTimer;
function record(event, summary, details={}) {
  audit.push({id:audit.length+1, time:new Date().toISOString(), event, summary, ...details});
}
function logRun() {
  record("修订回放", `第 ${run} 次 · 上限 ${lastLimit} 轮 · ${current.decision}`, {run, limit:lastLimit, result:current});
}
logRun();

async function call(request) {
  if(offline) {
    if(request.action==="analyze") return BOOT.batches[sample];
    const k=Object.keys(BOOT.drafts).find(x=>BOOT.drafts[x]===request.text);
    if(!k) throw Error("离线回放仅支持内置初稿");
    return request.action==="repair" ? BOOT.runs[k][request.limit] : BOOT.reviews[k];
  }
  let result;
  if(BOOT.mode==="colab") {
    const value=await google.colab.kernel.invokeFunction("logpilot.studio",[request],{});
    result=value.data["application/json"];
  } else {
    const response=await fetch("/api",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(request)});
    if(!response.ok) throw Error("请求失败，请检查文件大小和本机服务");
    result=await response.json();
  }
  if(!result.ok) throw Error(result.error);
  return result.data;
}
function saveFile(name, value, type="application/json") {
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([value],{type}));
  a.download=name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),1500);
}
function toast(message) {
  clearTimeout(toastTimer);
  $("toast").textContent=message;
  $("toast").hidden=false;
  toastTimer=setTimeout(()=>{$("toast").hidden=true;},4000);
}
function modal(title, body) {
  const dlg=$("dialog");
  dlg.innerHTML=`<div class="panelhead"><h2>${esc(title)}</h2><button class="bare" aria-label="关闭" data-act="close">${icon("close")}</button></div><div class="modalbody">${body}</div>`;
  dlg.showModal();
}
function details(row, group='') {
  const issues=row.issues.map(i=>`<p>${tag(labels[i.code]||i.code,"amber")} <code>${esc(i.field)}</code>　${esc(i.detail)}</p>`).join("");
  modal(`${group}第 ${row.line_no} 行 · ${row.format.toUpperCase()}`, `${badge(row.status)}　手册引用　${esc(row.ref)}
    ${issues}<h3>原始日志</h3>${pre(row.raw)}
    <h3>字段证据与归一化结果</h3>${table(["ECS 字段","证据","输出"],Object.entries(row.evidence).map(([key,src])=>
      cell([esc(key),Object.entries(src).map(([k,v])=>esc(k+" = "+JSON.stringify(v))).join("<br>")||"—",esc(JSON.stringify(row.ecs[key]))])).join(""))}
    <details open><summary>全部 ECS 字段</summary>${pre(row.ecs)}</details>
    <details><summary>解析器提取的头部和字段</summary>${pre({header:row.header,fields:row.fields})}</details>`);
}
function logTable(rows, source) {
  if(!rows.length) return `<p class="pad muted">当前筛选条件下没有记录。</p>`;
  return table(["行号","厂商 / 版本","格式","关键字段","处理原因","状态",""],rows.map(r=>{
    const e=r.ecs, issue=r.issues[0], act=source+"-"+r.line_no;
    return `<tr data-act="${act}"><td class="num">#${String(r.line_no).padStart(2,"0")}</td>
      <td>${esc(e["observer.vendor"])} <span class="muted">${esc(e["observer.version"]||"")}</span></td>
      <td><code>${esc(r.format.toUpperCase())}</code></td><td><code>${esc(issue?.field || e["source.ip"])}</code></td>
      <td>${issue?esc(labels[issue.code]||issue.code):esc(e["event.action"])}</td><td>${badge(r.status)}</td>
      <td><button class="bare" data-act="${act}" aria-label="查看第 ${r.line_no} 行">${icon("next")}</button></td></tr>`;
  }).join(""));
}

function stats(cards) {
  return `<div class="metrics">${cards.map(([label,num,hint,glyph,tone])=>`<section>
    <div class="row"><span>${label}</span><span class="tile ${tone}">${icon(glyph)}</span></div>
    <strong>${num}</strong><small>${hint}</small></section>`).join("")}</div>`;
}
function trend() {
  const series=BOOT.initial.attempts.map(a=>a.checks.compact);
  const x=i=>68+i*201, y=n=>153-117*n;
  const line=series.map((s,i)=>`${x(i)},${y(s.correct/s.total)}`).join(" ");
  return `<div class="trend"><svg viewBox="0 0 532 202" role="img" aria-label="开发集字段正确率与误报漏报告警源数">
    <defs><linearGradient id="lp-fill" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#15b79e" stop-opacity=".24"/><stop offset="1" stop-color="#15b79e" stop-opacity=".015"/></linearGradient></defs>
    ${[0,.25,.5,.75,1].map(n=>`<path d="M44 ${y(n)}H507" stroke="#dfe8ec" stroke-dasharray="3 4"/><text x="34" y="${y(n)+4}" text-anchor="end">${pct(n)}</text>`).join("")}
    <polygon points="68,153 ${line} 470,153" fill="url(#lp-fill)"/>
    <polyline points="${line}" fill="none" stroke="#079983" stroke-width="3" stroke-linejoin="round"/>
    ${series.map((s,i)=>`<g text-anchor="middle" transform="translate(${x(i)},0)">
      <circle cy="${y(s.correct/s.total)}" r="5" stroke="#079983" stroke-width="3" fill="white"/>
      <text y="${y(s.correct/s.total)-13}" class="val">${s.correct}/${s.total}</text>
      <text y="173" class="axis">${i?"第 "+i+" 次修订":"初稿"}</text>
      <text y="194" class="${s.fp?"warn":""}">${s.fp} 误报 · ${s.fn} 漏报</text></g>`).join("")}
    </svg></div>`;
}
function donut(s) {
  const parts=[["可回放",s.ready,"#0ba58f"],["待复核",s.review_lines.length,"#f3b047"],["异常",s.error_lines.length,"#ed716c"]];
  let offset=0;
  return `<div class="donut"><svg viewBox="0 0 160 160" role="img" aria-label="日志处理状态占比">
    ${parts.map(([,count,color])=>{
      const len=count/s.total*100, start=offset;
      offset+=len;
      return `<circle cx="80" cy="80" r="65" pathLength="100" stroke-dasharray="${len-.7} ${100-len+.7}" stroke-dashoffset="${-start}" transform="rotate(-90 80 80)" fill="none" stroke="${color}" stroke-width="16"/>`;
    }).join("")}<text x="80" y="81" class="total">${s.total}</text><text x="80" y="102">日志总数</text></svg>
    <div>${parts.map(([label,n,color])=>`<div class="legend"><i style="background:${color}"></i>${label}<b>${n}</b><span>${pct(n/s.total)}</span></div>`).join("")}</div></div>`;
}
function overview() {
  const b=BOOT.baseline, s=b.summary;
  return stats([
    ["接入日志",s.total,"3 家厂商 · 5 组版本配置","logs","blue"],
    ["格式解析率",pct(b.parsed/s.total),`${b.parsed} 条解析成功 · ${s.total-b.parsed} 条失败`,"check","teal"],
    ["字段正确率",pct(b.fields.accuracy),`${b.fields.correct} / ${b.fields.total} 个标注字段`,"focus","violet"],
    ["告警源",s.alert_sources.length,`${b.alerts.fp.length} 个误报 · ${b.alerts.fn.length} 个漏报`,"bell","amber"]
  ]) + `<div class="charts">${panel("映射修订效果",trend()+`<div class="foot">紧凑格式开发集 · 两轮修订示例</div>`,link("example","查看过程"))}
    ${panel("日志处理分布",donut(s)+`<div class="foot">仅「可回放」记录参与告警计算</div>`,tag("基线","gray"))}</div>`+
    panel(`需关注的日志 <span class="count">${s.total-s.ready}</span>`,
      logTable(BOOT.batch.rows.filter(r=>r.status!=="ready"),"base"),link("all","查看全部日志"));
}

function ingest() {
  const s=batch?.summary;
  const pick=Object.fromEntries(Object.entries(BOOT.samples).map(([k,v])=>[k,v.label]));
  const lock=offline?"disabled":"";
  const controls=`<div class="pad flow">
    <div class="buttons"><label>示例批次<select id="sample">${options({...pick,...(sample===""?{"":"自定义"}:{})},sample)}</select></label>
      <label>输入格式<select id="mode" ${lock}>${options({auto:"自动识别",csv:"强制 CSV"},input.mode)}</select></label>
      <label class="grow">CSV 列名<input id="header" ${lock} value="${esc(input.header)}" placeholder="可选，逗号分隔"></label>
      <label>补充厂商<input id="vendor" ${lock} value="${esc(input.vendor)}" placeholder="可选"></label>
    </div>
    <textarea id="text" aria-label="合成日志" spellcheck="false" rows="7" ${offline?"readonly":""}>${esc(input.text)}</textarea>
    <div class="row wrap"><small>${offline?"离线文件只回放预置样本。自定义输入请运行笔记本或本机版。":"仅用合成数据 · UTF-8 · 上限 64 KiB / 200 行 · CSV 表头请单独填写"}</small>
      <div class="buttons">${offline?"":button("upload","选择文件","","upload")}<input type="file" id="file" hidden accept=".txt,.log,.json,.jsonl,.csv,.syslog">
      ${button("parse",offline?"回放样本":"解析并归一化","primary","play")}</div></div></div>`;
  return panel("输入日志",controls) + `<div id="output">${s?panel(
    `处理结果 <span class="count">${s.total}</span>`,`<div class="subline">解析成功 ${batch.parsed} 条　·　可回放 ${s.ready} 条　·　待复核 ${s.review_lines.length} 条　·　异常 ${s.error_lines.length} 条　·　告警源 ${esc(s.alert_sources.join("、")||"无")}</div>`+
      logTable(batch.rows.filter(r=>filter==="all"||r.status===filter),"line"),
    `<select id="filter" aria-label="筛选状态">${options({all:"全部状态",ready:"可回放",review:"待复核",error:"异常"},filter)}</select>`):
    note("输入已变更，请重新解析。无标注的批次只展示处理结果，不计算准确率。")}</div>`;
}
function mappingResult() {
  if(!review) return note("点击「复核初稿」查看厂商字段与 ECS 的对应关系。输入只接受条款编号，不执行代码。");
  const refs=review.references, c=review.checks;
  const fields=Object.entries({...refs.fields,...refs.actions}).map(([k,v])=>[v,k]);
  const rows=[...fields,...refs.review.map(v=>[v,"待人工复核"])].map(([ref,key])=>{
    const clause=BOOT.clauses.find(x=>x.id===ref);
    return cell([`<code>${esc(clause.token)}</code>`,esc(key),esc(ref),esc(clause.text)]);
  }).join("");
  return panel("初稿引用与手册证据",`<div class="subline">旧格式 ${c.legacy.fields.correct}/${c.legacy.fields.total}　·　紧凑格式 ${c.compact.fields.correct}/${c.compact.fields.total}　·　误报 ${c.compact.alerts.fp.length}　·　漏报 ${c.compact.alerts.fn.length}</div>`+
    table(["厂商字段 / 码","初稿目标","条款","手册原文"],rows)+
    `<div class="pad row wrap"><small>此处仅为开发集复核，仍需独立终验。</small>${button("transfer","交给 Agent 终验与修订","primary","branch")}</div>`,
    tag(review.decision,review.candidate?"teal":"red"));
}
function mapping() {
  return panel("NetLab v1 · 紧凑格式补充手册",
    `<div class="pad flow">${note("可将任务文本交给 Codex，再粘贴返回的 JSON。任务只含合成手册、字段类型与计数，不含上传内容、标注或终验样本。本页不自动调用模型。")}
    <div class="buttons">${button("bad","调换引用的初稿") + button("good","正确示例")}<small>${offline?"离线回放仅可切换两份示例":"或粘贴你自己的初稿，最多 8 KiB"}</small></div>
    <textarea id="draft" aria-label="映射初稿" spellcheck="false" rows="12" ${offline?"readonly":""}>${esc(draft)}</textarea>
    <div class="buttons end">${button("manual","查看手册","","book") + button("review","复核初稿","primary","check")}</div>
    </div>`,button("brief","下载 Codex 任务","","down"))+`<div id="result">${mappingResult()}</div>`;
}
const insights={
  inverted:"基线与候选都产生 2 个告警源。动作含义反转后，.31 漏报，.41 误报。只核对总数会错过这次回退。",
  alias:"候选漏掉 srcip 别名，第 3 行失去源地址。原本达到阈值的 .31 少了一条拒绝记录。",
  port:"第 12 行同时给出 80 和 443。候选只读取 dst_port，冲突被掩盖。60 个标注字段都正确，处置结果仍不合格。"
};
function quality() {
  const b=BOOT.baseline, t=BOOT.trials[trial];
  const measures=[["成功解析",v=>v.parsed+" / "+v.summary.total],["字段正确",v=>v.fields.correct+" / "+v.fields.total],
    ["冲突送核",v=>v.conflicts.reviewed_lines.length+" / "+v.conflicts.expected_lines.length],
    ["命中告警源",v=>v.alerts.tp.join("、")||"无"],["误报 FP",v=>v.alerts.fp.join("、")||"无"],
    ["漏报 FN",v=>v.alerts.fn.join("、")||"无"],["精确率 / 召回率",v=>pct(v.alerts.precision)+" / "+pct(v.alerts.recall)]];
  function value(x) {
    if(x===undefined) return "不应输出该字段";
    if(x===null) return "缺失";
    if(Array.isArray(x) && x.length===2 && Array.isArray(x[1])) {
      const why=x[1].map(([code,key])=>esc((labels[code]||code)+" · "+key));
      return badge(x[0])+" "+why.join("、");
    }
    return esc(typeof x==="string"?x:JSON.stringify(x));
  }
  return `<div class="buttons">${Object.entries(BOOT.scenarios).map(([k,v])=>button("trial-"+k,v,k===trial?"primary":"")).join("")}</div>`+
    note(insights[trial])+panel("质量指标对照",table(["指标","固定基线","候选 · "+BOOT.scenarios[trial]],
      measures.map(([name,fn])=>cell([name,esc(fn(b)),fn(b)===fn(t)?esc(fn(t)):`<b class="bad">${esc(fn(t))}</b>`])).join("")),
      tag(t.passed?"通过":"未通过",t.passed?"teal":"red"))+
    panel("差异定位",table(["行号","目标","标注预期","候选结果","字段证据"],t.differences.map(d=>
      cell(["#"+d.line,esc(d.field),value(d.expected),value(d.actual),button("base-"+d.line,"基线","link")+"　"+button("trialrow-"+d.line,"候选","link")])).join("")))+
    `<small>每个标注为可回放的事件核对 6 个字段，另行检查所有行的处置。告警按同源 60 秒内至少 3 次拒绝统计，按源去重。</small>`;
}
const reasons={passed:"终验通过",retry_limit:"已达修订上限",no_evidence:"证据不足",invalid_draft:"初稿格式无效",
  legacy_regression:"旧格式回退",final_unavailable:"终验不可用",final_failed:"终验未通过",evaluation_error:"回放失败",
  duplicate:"初稿重复",out_of_scope:"改动超出范围",provider_error:"修订失败"};
function agent() {
  const last=current.attempts.at(-1), final=current.final;
  const name=currentText===BOOT.drafts.seed?"调换引用的初稿":currentText===BOOT.drafts.good?"正确示例":"自定义初稿";
  const rows=current.attempts.map((a,i)=>{
    const v=a.checks?.compact, o=a.checks?.legacy, prev=current.attempts[i-1]?.draft;
    const changes=a.changed.map(key=>{
      const [section,...parts]=key.split("."), k=parts.join(".");
      return `${esc(k)}　${esc(prev[section][k])} → ${esc(a.draft[section][k])}`;
    });
    return cell([i?"第 "+i+" 次修订":"初稿",changes.join("<br>")||"—",o?o.correct+"/"+o.total:"—",
      v?`<b>${v.correct}/${v.total}</b>`:"—",v?tag(v.fp+" 误报",v.fp?"red":"teal")+" "+tag(v.fn+" 漏报",v.fn?"amber":"teal"):"—",
      button("round-"+i,"查看","link")]);
  }).join("");
  const explanation=currentText===BOOT.drafts.seed&&current.attempts.length>1 ?
    note("第 1 轮只修正了源和目的地址。三条被错误判成拒绝的放行事件现在聚到同一源，触发误报。纠正动作引用才能同时消除误报和漏报。"):"";
  return panel("运行设置",`<div class="pad flow"><div class="buttons"><label>初稿来源<input readonly value="${name}"></label>
      <label>修订上限<select id="limit">${options({"0":"不修订","1":"最多 1 轮","2":"最多 2 轮"},String(limit))}</select></label>
      ${button("seed","恢复故障示例")+button("page-2","更换初稿")+button("run","运行修订","primary","play")}</div>
      <small>本地规则仅修复手册能证明的地址或动作互换。更改上限后请重新运行。</small></div>`,tag("离线规则","gray"))+
    panel(`第 ${run} 次运行 · 上限 ${lastLimit} 轮`,table(["阶段","本轮修改","旧格式","紧凑格式","告警源偏差","详情"],rows),
      tag(current.decision,current.candidate?"teal":"amber"))+explanation+
    panel("独立终验",`<div class="pad flow"><div class="row wrap"><strong>${esc(reasons[current.reason]||current.reason)}</strong>
      <span>${final?`字段正确 ${final.correct}/${final.total}　·　${final.fp} 误报　·　${final.fn} 漏报`:"未获得终验结果"}</span></div>
      ${last.editable?.length?`<small>反馈允许调整的引用　${esc(last.editable.join("、"))}</small>`:""}
      <div class="buttons">${current.candidate?button("candidate","查看候选")+button("download","导出候选","","down"):""}
      ${button("page-5","前往审计中心","primary","audit")}</div></div>`,tag("未发布","gray"));
}
function auditView() {
  const status=marked?"本次意见已记录":current.candidate?"终验通过，等待人工意见":"未通过终验，只能退回";
  return panel(`人工复核 · 第 ${run} 次运行`,`<div class="pad flow">
    <p>${status}。意见只保存在本页，不改变正式映射。</p>
    ${marked?"":`<label>复核说明<input id="opinion" maxlength="160" placeholder="填写依据，请勿输入敏感信息"></label>
    <div class="buttons">${current.candidate?button("candidate","查看候选")+button("agree","记录同意","primary","check"):""}
    ${button("reject","退回修改")}</div>`}</div>`,tag("未发布","gray"))+
    panel(`会话记录 <span class="count">${audit.length}</span>`,table(["序号","本地时间","操作","摘要","详情"],
      [...audit].reverse().map(a=>cell(["#"+a.id,esc(new Date(a.time).toLocaleTimeString("zh-CN")),esc(a.event),
      esc(a.summary),button("event-"+a.id,"查看","link")])).join("")),button("export","导出 JSON","","down"))+
    note("审计文件包含修订轨迹、条款引用、告警计数和人工说明。解析操作只记录统计，不写入上传日志原文。此处不提供防篡改或身份认证。");
}

function render() {
  const [title,,description]=pages[view];
  root.innerHTML=`<div class="shell"><aside>
    <div class="brand"><svg viewBox="0 0 40 40" width="36" height="36" aria-hidden="true">
      <path fill="#50e4c4" d="M2 16 37 3 14 23Z"/><path fill="#139a99" d="M14 23 37 3 18 35Z"/><path fill="#75f4d5" d="M18 27 37 3 31 34Z"/>
    </svg>LogPilot<span>V1.0</span></div>
    <div class="navlabel">工作空间</div>
    <nav>${pages.map(([name,glyph],i)=>`<button data-act="page-${i}" ${view===i?'aria-current="page"':""}>${icon(glyph)}${name}</button>`).join("")}</nav>
    <div class="sidefoot">${icon("shield")}<div>合成数据演示<small>规则隔离 · 不自动发布</small></div></div></aside>
    <main><header><span class="crumb">安全运营 ${icon("next")} <b>${title}</b></span><div class="buttons">
    <span class="env"><i></i>${envLabel}</span>${button("export","导出审计","","down")}</div></header>
    <article><div class="title"><div><h1>${title}</h1><p>${description}</p></div>
    ${view===0?button("page-3","对比候选规则","primary","chart"):""}</div>
    ${[overview,ingest,mapping,quality,agent,auditView][view]()}</article></main></div>
    <dialog id="dialog"></dialog><div role="status" hidden id="toast"></div>`;
}
function go(n) {
  view=n;
  render();
  if(BOOT.mode!=="colab") window.scrollTo(0,0);
}
function loadSample(key) {
  sample=key;
  Object.assign(input,BOOT.samples[key]);
  batch=key==="quality"?BOOT.batch:null;
  filter="all";
}
async function execute(text) {
  const result=await call({action:"repair",text,limit});
  current=result;
  currentText=text;
  lastLimit=limit;
  run++;
  marked=false;
  logRun();
  go(4);
}
async function handle(act) {
  const [op,arg]=act.split("-");
  const n=Number(arg);
  switch(op) {
    case "page": return go(n);
    case "example":
      if(currentText===BOOT.drafts.seed && lastLimit===2) return go(4);
      return modal("两轮修订示例 · 初始运行",table(["阶段","紧凑格式","误报","漏报"],
        BOOT.initial.attempts.map(a=>{
          const c=a.checks.compact;
          return cell([a.round?"修订 "+a.round:"初稿",c.correct+"/"+c.total,c.fp,c.fn]);
        }).join(""))+note("当前工作台已有另一份结果。点击「恢复故障示例」可重新运行两轮修订。"));
    case "all": loadSample("quality"); return go(1);
    case "base": return details(BOOT.batch.rows[n-1],"基线 · ");
    case "trialrow": return details(BOOT.trials[trial].evidence[arg],"候选 · ");
    case "line": return details(batch.rows[n-1]);
    case "close": return $("dialog").close();
    case "upload": return $("file").click();
    case "parse": {
      batch=await call({action:"analyze",text:input.text,header:input.header,mode:input.mode,vendor:input.vendor});
      filter="all";
      record("日志接入",`共 ${batch.summary.total} 行 · 解析成功 ${batch.parsed} 行 · 可回放 ${batch.summary.ready} 行`,
        {review:batch.summary.review_lines.length,errors:batch.summary.error_lines.length});
      render();
      return $("output").scrollIntoView({block:"nearest"});
    }
    case "bad": case "good":
      draft=BOOT.drafts[op==="bad"?"seed":"good"]; review=null; return render();
    case "manual": return modal("手册 · N-01C",table(["编号","原始字段 / 码","说明"],
      BOOT.clauses.map(c=>cell([esc(c.id),esc(c.token),esc(c.text)])).join("")));
    case "brief":
      saveFile("LogPilot_Codex.txt",BOOT.brief,"text/plain");
      record("映射助手","导出合成手册任务");
      return;
    case "review":
      review=await call({action:"review",text:draft});
      record("初稿复核",review.decision,{refs:review.references,fields:review.checks.compact.fields});
      render();
      return $("result").scrollIntoView({block:"nearest"});
    case "transfer": if(review) return execute(draft); return;
    case "trial":
      trial=arg;
      record("质量评估",BOOT.scenarios[trial],{passed:BOOT.trials[trial].passed,differences:BOOT.trials[trial].differences.length});
      return render();
    case "run": return execute(currentText);
    case "seed": limit=2; return execute(BOOT.drafts.seed);
    case "round": return modal(n?"第 "+n+" 次修订":"初稿",pre(current.attempts[n]));
    case "candidate": return modal("送审候选 · 未发布",pre(current.candidate));
    case "download":
      if(!current.candidate) return;
      record("导出候选",`第 ${run} 次 · 未发布`,{run});
      return saveFile("NetLab_candidate.json",pretty(current.candidate));
    case "agree": case "reject": {
      if(marked || (!current.candidate && op==="agree")) return;
      const comment=$("opinion").value.trim();
      if(!comment) return toast("请填写复核依据");
      record("人工复核",`第 ${run} 次 · ${op==="agree"?"同意送审":"退回修改"} · 未发布`,{run,comment,published:false});
      marked=true;
      return render();
    }
    case "event": return modal("会话记录 #"+n,pre(audit[n-1]));
    case "export": return saveFile("LogPilot_audit.json",pretty({version:"1.0",mode:BOOT.mode,published:false,events:audit}));
  }
}
async function runTask(task) {
  if(busy) return;
  busy=true;
  root.setAttribute("aria-busy","true");
  root.inert=true;
  try { await task(); }
  catch(e) {
    record("操作失败","输入或请求未通过，未保存原文");
    toast(e.message || "操作失败，请检查输入和运行环境");
  }
  finally { root.inert=false; root.removeAttribute("aria-busy"); busy=false; }
}
root.addEventListener("click",e=>{
  const target=e.target.closest("[data-act]");
  if(target) runTask(()=>handle(target.dataset.act));
});
root.addEventListener("input",e=>{
  const {id,value}=e.target;
  if(id==="draft") {
    draft=value;
    review=null;
    $("result").innerHTML=mappingResult();
  } else if(["mode","text","vendor","header"].includes(id)) {
    input[id]=value;
    sample="";
    batch=null;
    if(!$("sample").querySelector('option[value=""]')) $("sample").add(new Option("自定义",""));
    $("sample").value="";
    $("output").innerHTML=note("输入已变更，请重新解析。");
  }
});
root.addEventListener("change",e=>{
  const {id,value,files}=e.target;
  if(id==="sample"&&value){loadSample(value);render();}
  if(id==="filter"){filter=value;render();}
  if(id==="limit") limit=Number(value);
  if(id==="file"&&files.length) runTask(async()=>{
    const file=files[0];
    e.target.value="";
    if(file.size>65536) throw Error("文件超过 64 KiB");
    const content=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    input.text=content;
    sample="";
    batch=null;
    render();
    toast("已载入，请确认格式、列名与厂商后解析");
  });
});
render();
