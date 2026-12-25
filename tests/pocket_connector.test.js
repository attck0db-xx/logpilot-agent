"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const C=require("../pocket/connector.js");
const profile={provider:"qiniu",url:"https://api.qnaigc.com/v1",model:"sample/chat:1",token:"DEMO-ONLY"};
const items=[{id:7,key:"client_addr",kind:"IP"}],targets=["source.ip","destination.ip"];
const ask=(action,p=profile)=>C.direct(p,action,items,targets,new AbortController().signal);
function fake(t,handler,granted=true){
  const saved=Object.getOwnPropertyDescriptor(globalThis,"chrome");
  Object.defineProperty(globalThis,"chrome",{configurable:true,value:{permissions:{request:async({origins})=>{
    assert.deepEqual(origins,["https://api.qnaigc.com/*"]);return granted;
  }}}});
  t.after(()=>{if(saved)Object.defineProperty(globalThis,"chrome",saved);else delete globalThis.chrome;});
  return t.mock.method(globalThis,"fetch",handler);
}

test("exact provider address and transport are mandatory",()=>{
  assert.equal(C.validate(profile,true,true).models,profile.url+"/models");
  for(const diff of [{url:profile.url+"/other"},{provider:"custom"},{provider:"local",url:C.providers.local.url},
      {provider:"unknown"},{provider:"toString"},{token:""},{token:"invalid key"},{model:""},{model:profile.token}])
    assert.throws(()=>C.validate({...profile,...diff},true,true));
  assert.doesNotThrow(()=>C.validate({...profile,model:""},false,true));
});

test("custom addresses normalize once and reject unsupported or unsafe syntax",()=>{
  const base="https://gateway.example/v1";
  for(const url of ["https://gateway.example",base,base+"/",base+"/chat/completions"]){
    assert.deepEqual(C.urls(url),{chat:base+"/chat/completions",models:base+"/models",origin:"https://gateway.example"});
  }
  for(const url of ["http://gateway.example","https://user@foo.test","https://foo.test/v1?secret=abc",
       base+"#key",base+"/../x",base+"//chat",base+"/models",base+"/responses",base+"/messages",
       "http://127.0.0.1:18765/api","javascript:void(0)"])
    assert.throws(()=>C.urls(url));
  assert.equal(C.urls(C.providers.local.url).models,"http://127.0.0.1:11434/v1/models");
});

test("catalog is bounded, removes duplicate, invalid and credential-like values",()=>{
  const rows=["abc","abc","sk-example","abcDEMO-ONLY","<button>","bad id","Qw/4:1","x".repeat(161)];
  assert.deepEqual(C.models({data:rows.map(id=>({id}))},profile.token),["Qw/4:1","abc"]);
  assert.equal(C.models({data:Array.from({length:2200},(_,i)=>({id:"A"+i}))}).length,2000);
  assert.throws(()=>C.models({data:[]}));
});

test("Qiniu offer is time limited, does not fall back to a paid ID",t=>{
  const clock=t.mock.method(Date,"now",()=>Date.parse("2026-12-31T23:59:59+08:00"));
  const conf={...profile,model:C.freeId};
  assert.doesNotThrow(()=>C.validate(conf,true,true));
  clock.mock.mockImplementation(()=>Date.parse("2027-01-01T00:00:00+08:00"));
  assert.throws(()=>C.validate(conf,true,true),/活动期/);
  assert.equal(conf.model,C.freeId);
});

test("review constructs a fresh payload and rejects unsafe field names or types",()=>{
  const raw={...items[0],value:"192.0.2.55",description:"demo"};
  assert.deepEqual(JSON.parse(C.input([raw],targets)[1].content),items);
  for(const key of ["api_key","AUTH","session.id","x-token","client secret","密码","cookie","private_key","<img>"]){
    assert.throws(()=>C.input([{...raw,key}],targets));
  }
  for(const rows of [[],[raw,raw],[{...raw,id:96}],[{...raw,kind:"SCRIPT"}]])assert.throws(()=>C.input(rows,targets));
});

test("suggestions must use unique IDs, unique properties and known targets",()=>{
  const valid={id:7,target:"source.ip"};
  assert.deepEqual(C.suggestions(JSON.stringify([valid]),items,targets),[valid]);
  for(const value of [[{...valid,id:8}],[{...valid,target:"x"}],[{...valid,extra:0}],[valid,valid],{},[null]]){
    assert.throws(()=>C.suggestions(JSON.stringify(value),items,targets));
  }
  assert.throws(()=>C.suggestions('[{"id":9,"id":7,"target":"source.ip"}]',items,targets));
  assert.throws(()=>C.suggestions('[{"id":7,"target":"x","targe\u0074":"source.ip"}]',items,targets));
});

test("no network request after denial or unsupported operation",async t=>{
  const fn=fake(t,()=>{},false);
  await assert.rejects(ask("models"),/权限/);
  await assert.rejects(ask("unknown"),/操作/);
  assert.equal(fn.mock.callCount(),0);
});

test("catalog lookup is GET only, omits body, cookies, redirects and caching",async t=>{
  const fn=fake(t,()=>Response.json({data:[{id:"chat"}]}));
  assert.deepEqual(await ask("models"),{models:["chat"]});
  const [url,init]=fn.mock.calls[0].arguments;
  assert.equal(url,profile.url+"/models");
  assert.equal(init.method,"GET");assert.equal(init.body,undefined);
  assert.equal(init.headers.Authorization,"Bearer "+profile.token);
  assert.equal(init.credentials,"omit");assert.equal(init.redirect,"error");
  assert.equal(init.cache,"no-store");assert.equal(init.referrerPolicy,"no-referrer");
});

test("HTTP failure is not retried, server body is not echoed",async t=>{
  const fn=fake(t,()=>new Response(profile.token,{status:429}));
  await assert.rejects(ask("test"),e=>e.message.includes("429")&&!e.message.includes(profile.token));
  assert.equal(fn.mock.callCount(),1);
});

test("rejects oversized and non-JSON replies, including streamed bytes without a length",async t=>{
  const fn=fake(t,()=>new Response("x".repeat(524289)));
  await assert.rejects(ask("review"),/响应过大/);
  fn.mock.mockImplementation(()=>new Response("{}",{headers:{"content-length":"9999999"}}));
  await assert.rejects(ask("models"),/响应过大/);
  fn.mock.mockImplementation(()=>new Response("<html>"));
  await assert.rejects(ask("test"),/JSON/);
});

test("429 classifies the provider's hints without reflecting arbitrary strings",async t=>{
  const fn=fake(t,()=>{});
  for(const [error,kind] of [
    [{message:"UID rate limit reached for TPD (oversea) for UID"},"TPD"],
    [{code:"rate_limit_rpm"},"RPM"],
    [{type:"tokens_per_minute"},"TPM"],
    [{code:"insufficient_quota"},"QUOTA"],
    ["每日 Token 限制","TPD"],
    ["TPM or RPM","UNKNOWN"],
    ["Too many requests","UNKNOWN"]
  ]){
    fn.mock.mockImplementation(()=>Response.json({error,token:profile.token},{status:429}));
    await assert.rejects(ask("review"),e=>e instanceof C.RateLimit&&e.kind===kind&&
      e.remaining()=== (["TPD","QUOTA"].includes(kind)?0:60)&&!e.server&&!JSON.stringify(e).includes(profile.token));
  }
  assert.equal(fn.mock.callCount(),7);
});

test("429 honors a numeric Retry-After, including zero, and an HTTP date",async t=>{
  const start=Date.parse("2026-12-25T00:00:00Z");
  const clock=t.mock.method(Date,"now",()=>start);
  const fn=fake(t,()=>{});
  for(const [header,delay,server] of [["12",12,true],["0",0,true],[new Date(start+23000).toUTCString(),23,true],
        ["-5",60,false],["?DEMO-ONLY",60,false]]){
    fn.mock.mockImplementation(()=>new Response("<html>DEMO-ONLY</html>",{status:429,headers:{"Retry-After":header}}));
    await assert.rejects(ask("test"),e=>{
      assert.equal(e.server,server);
      assert.equal(e.kind,"UNKNOWN");
      assert.equal(e.remaining(),delay);
      clock.mock.mockImplementation(()=>start+61000);
      assert.equal(e.remaining(),0);
      clock.mock.mockImplementation(()=>start);
      return !e.message.includes(profile.token);
    });
  }
});

test("429 still produces a safe hint with an oversized error response",async t=>{
  fake(t,()=>new Response("x".repeat(16385),{status:429,headers:{"Retry-After":"8"}}));
  await assert.rejects(ask("models"),e=>e instanceof C.RateLimit&&e.kind==="UNKNOWN"&&e.remaining()===8);
});

test("text blocks accepted, hidden reasoning ignored, no truncation or API token echo",async t=>{
  const reply=(content,finish_reason="stop")=>Response.json({choices:[{message:{content},finish_reason}]});
  const fn=fake(t,()=>reply([{type:"reasoning",text:"skip"},{type:"text",text:"<think>ignored</think>"},
    {type:"text",text:'{"id":7,"target":"source.ip","reason":"对照来源"}'}]));
  assert.deepEqual(await ask("review"),{suggestions:[{id:7,target:"source.ip",reason:"对照来源"}]});
  fn.mock.mockImplementation(()=>reply("建议保留地址字段","length"));
  await assert.rejects(ask("review"),/截断/);
  fn.mock.mockImplementation(()=>reply(profile.token));
  await assert.rejects(ask("review"),/敏感/);
  assert.equal(fn.mock.callCount(),3);
});

test("502 is a gateway error, no automatic second call or raw message",async t=>{
  const fn=fake(t,()=>new Response("upstream-error DEMO-ONLY",{status:502}));
  await assert.rejects(ask("review"),e=>/502.*网关/.test(e.message)&&!e.message.includes("DEMO-ONLY"));
  assert.equal(fn.mock.callCount(),1);
});
