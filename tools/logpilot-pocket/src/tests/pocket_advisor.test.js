"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const P=require("../pocket/engine.js"),A=require("../pocket/advisor.js");
const items=[{id:3,key:"transip",kind:"IP"},{id:6,key:"policyid",kind:"INT"}];
const read=(reply,mode="map",secret)=>A.parse(reply,items,P.names,mode,secret);
const analyze=s=>P.analyze(s).rows;
const judge=(rows,id,target)=>A.assess(rows,{id,target});

test("single JSON block in prose, closed reasoning and string IDs",()=>{
  const body={suggestions:[{id:"3",target:"source.nat.ip",meaning:"转换后的源地址",reason:"关联外部告警",check:"核对方向"},
    {key:"policyid",target:null,meaning:"策略号",check:null}]};
  const result=read("<think>hidden</think>\n说明如下\n\x60\x60\x60json\n"+JSON.stringify(body)+"\n\x60\x60\x60");
  assert.deepEqual(result.suggestions,[{...body.suggestions[0],id:3},{id:6,target:"",meaning:"策略号"}]);
  assert.deepEqual(read('建议 {"id":6,"target":"rule.id"} 请核对').suggestions,[{id:6,target:"rule.id"}]);
});

test("readable advice is always non-actionable, including detection designs",()=>{
  for(const mode of ["map","detect"]){
    const result=read("检测目标　检查 \x60policyid\x60 的命中变化\n关联条件　计数 > 5 时调查\n误报排查　先核实策略版本",mode);
    assert.match(result.note,/policyid/);
    assert.deepEqual(result.suggestions,[]);
    assert.ok(!result.note.includes("\x60"));
  }
  assert.throws(()=>read('[{"id":6,"target":"rule.id"}]',"detect"));
});

test("ambiguous, hidden, oversized and untrusted outputs are not shown or applied",()=>{
  for(const text of ["<think>missing end","<think>no final</think>","<script>demo</script>","https://example.org/test",
    "建议把 DEMO_PRIVATE 写到配置里","Bearer DEMO","建议\u202E隐藏字段名","建议内容".repeat(700),
    '[{"id":6,"target":"rule.id"}','[{"id":3,"id":6,"target":"rule.id"}]',
    '{"id":6,"target":"rule.id","reason":"<img>"}','{"id":6,"target":"custom.unsafe"}',
    '[{"id":3,"key":"policyid","target":"rule.id"}]','{"id":0,"target":"source.ip"}',
    '{"id":6,"target":"rule.id"} {"id":3,"target":"source.ip"}','[{"id":3,"target":null}]'])
    assert.throws(()=>read(text,"map","DEMO_PRIVATE"));
  assert.throws(()=>A.parse('{"key":"transip","target":"source.nat.ip"}',[items[0],{...items[0],id:5}],P.names));
});

test("NAT candidates are optional, a translated field cannot replace an original address",()=>{
  const rows=analyze("srcip=192.0.2.10 transip=198.51.100.5 transport=41002 trandisp=snat policyid=37");
  const before=JSON.stringify(rows);
  assert.equal(A.context(rows)[0],"NAT 溯源");
  const local=A.local(rows,A.priority(rows));
  assert.deepEqual(local.slice(0,2).map(s=>s.target),["source.nat.ip","source.nat.port"]);
  assert.equal(judge(rows,1,"source.ip").label,"已拦截");
  assert.equal(judge(rows,2,"network.transport").apply,false);
  assert.equal(judge(rows,3,"event.action").apply,false);
  assert.equal(judge(rows,4,"rule.id").label,"与当前一致");
  assert.equal(A.assess(rows,local[0]).apply,true);
  assert.equal(A.assess(rows,local[1]).apply,true);
  assert.equal(JSON.stringify(rows),before);
  assert.ok(!JSON.stringify(local).includes("198.51.100.5"));
});

test("protocol number and translated port are range checked separately",()=>{
  assert.equal(analyze("proto=tcp")[0].target,"network.transport");
  assert.equal(analyze("transport=tcp")[0].target,"network.transport");
  for(const value of [0,6,255]){
    const r=analyze("proto="+value);
    assert.equal(r[0].target,"network.iana_number");
    assert.equal(r[0].selected,false);
    assert.equal(judge(r,0,"network.transport").apply,false);
    assert.equal(judge(r,0,"network.iana_number").apply,true);
  }
  assert.equal(judge(analyze("proto=256"),0,"network.iana_number").apply,false);
  assert.equal(judge(analyze("transport=70000"),0,"source.nat.port").apply,false);
});

test("manual targets, types, collisions, device roles and ambiguous fields stay protected",()=>{
  const rows=analyze("srcip=192.0.2.5 locip=203.0.113.17 newfield=test another=192.0.2.33");
  assert.equal(judge(rows,1,"destination.ip").apply,false);
  assert.equal(judge(rows,2,"source.port").apply,false);
  assert.equal(judge(rows,3,"source.ip").apply,false);
  rows[2].target="custom.manual";
  assert.equal(judge(rows,2,"rule.id").apply,false);
  for(const sample of ["srcip=192.0.2.1 source_ip=192.0.2.2","srcip=192.0.2.1 srcip=192.0.2.2",
                       "xff=192.0.2.2","remip=192.0.2.1","deviceip=192.0.2.1"])
    assert.equal(judge(analyze(sample),0,"source.ip").apply,false);
});

test("field ranking is bounded without mutating input, and unknown rules need evidence",()=>{
  const rows=analyze("rule_rc=K4 policyid=2 dstip=203.0.113.1 srcip=192.0.2.3 action=pass proto=6 service=HTTPS trandisp=snat transport=80 transip=198.51.100.7");
  assert.equal(A.priority(rows).length,8);
  assert.equal(rows[0].key,"rule_rc");
  assert.equal(A.priority(rows.slice(0,1))[0].id,0);
  assert.equal(judge(rows,0,"event.action").label,"已拦截");
});

test("source NAT comparison stays local and requires a source NAT marker",()=>{
  const raw="srcip=192.0.2.25 srcport=45112 proto=6 trandisp=snat transip=198.51.100.7 transport=52991";
  const summary=P.highlights(P.analyze(raw,{direct:true}));
  assert.match(summary.title,/源 NAT/);
  assert.deepEqual(summary.facts.slice(0,4).map(f=>f.value),["192.0.2.25","198.51.100.7","45112","52991"]);
  assert.equal(P.highlights(P.analyze(raw)),null);
  assert.doesNotMatch(P.highlights(P.analyze(raw.replace("snat","dnat"),{direct:true})).title,/源 NAT/);
});

test("a review with seven matching targets and one unset target requires no edits",()=>{
  const rows=analyze("logid=0000000013 eventtime=1798099200123456789 srcip=192.0.2.5 srcport=53001 dstip=203.0.113.8 dstport=443 action=accept policyid=7");
  const summary=A.summary(rows.map(r=>judge(rows,r.id,r.id?r.target:"")));
  assert.deepEqual(summary,{n:0,text:"7 项一致 · 1 项待核对 · 0 项可选用 · 0 项已拦截 · 共 8 项"});
  assert.equal(rows[0].target,"event.code");
  assert.equal(rows.filter(r=>r.selected).length,8);
});

test("copyable caveats are local and task-specific",()=>{
  assert.match(A.caution("log_id"),/去重/);
  assert.match(A.caution("eventtime"),/纳秒/);
  assert.match(A.caution("srcport"),/进程/);
  assert.match(A.noteCheck("detect",[]),/多条记录/);
  assert.equal(A.noteCheck("map",[{key:"demo"}]),"");
  assert.doesNotMatch(A.prompt("map",P.names),/仅凭源端口无法定位进程/);
});

test("matching target names alone do not establish correctness or selection",()=>{
  const rows=analyze("srcip=192.0.2.5 transip=203.0.113.3 proto=6 policyid=7");
  const summary=A.summary(["source.ip","source.ip","network.iana_number",""].map((s,i)=>judge(rows,i,s)));
  assert.equal(summary.text,"1 项一致 · 1 项待核对 · 1 项可选用 · 1 项已拦截 · 共 4 项");
});
