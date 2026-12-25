"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const p=require("../pocket/engine.js");
const sample="<134>1 2026-12-24T02:00:00Z priv-host filter 734 FLOW - srcip=192.0.2.32 dstip=198.51.100.44 dstport=443 user=demo-person password=example-pass";
const picks=a=>a.rows.filter(r=>r.selected);
test("RFC 5424 报头、业务字段与凭据分开",()=>{
  const a=p.analyze(sample);
  assert.equal(a.format,"RFC 5424 · KV");
  assert.equal(a.rows.at(-1).locked,true);
  assert.equal(a.rows.find(r=>r.key==="syslog.hostname").target,"log.syslog.hostname");
  assert.equal(a.rows.find(r=>r.key==="srcip").target,"source.ip");
});
test("脱敏后的中间结果和五种输出均不保留样本值",()=>{
  const a=p.analyze(sample),r=picks(a);
  const text=JSON.stringify(a)+["json","dict","regex","splunk","grok"].map(t=>p.outputs(r,t)).join("");
  for(const s of ["priv-host","192.0.2.32","demo-person","example-pass","198.51.100.44","2026-12-24"])assert.ok(!text.includes(s));
});
test("同值复用占位符，编号只在本条内有效",()=>{
  const a=p.analyze("src=192.0.2.1 dst=192.0.2.1 observer_ip=198.51.100.10");
  assert.equal(a.rows[0].sample,a.rows[1].sample);
  assert.notEqual(a.rows[1].sample,a.rows[2].sample);
  assert.equal(a.rows[0].sample,p.analyze("src=203.0.113.12").rows[0].sample);
});
test("报头及 KV 表达式可提取第二组值",()=>{
  const a=p.analyze(sample);
  const updated=sample.replace("192.0.2.32","192.0.2.38").replace("priv-host","test-fw");
  const extract=k=>new RegExp(p.pattern(a.rows.find(r=>r.key===k))).exec(updated)[1];
  assert.equal(extract("srcip"),"192.0.2.38");
  assert.equal(extract("syslog.hostname"),"test-fw");
});
test("近邻推断不会自动勾选",()=>{
  const r=p.analyze("sourceaddress2=192.0.2.20").rows[0];
  assert.equal(r.target,"source.ip");assert.equal(r.tag,"近邻建议");assert.equal(r.selected,false);
});
test("字段别名冲突须人工选择",()=>{
  const a=p.analyze("src=192.0.2.1 srcip=192.0.2.2");
  assert.equal(picks(a).length,0);assert.throws(()=>p.outputs(a.rows,"dict"));
});
test("重复键不导出",()=>{
  for(const s of ["src=192.0.2.1 src=192.0.2.2",'{"user":"a","user":"b"}']){
    const a=p.analyze(s);assert.ok(a.rows.every(r=>r.locked));
  }
});
test("引号内的同名字段不能被错误匹配",()=>{
  const a=p.analyze('msg="test src=192.0.2.99 extra" src=192.0.2.2');
  assert.equal(a.rows[1].ok,false);
});
test("空值不吞掉下一个字段",()=>{
  const a=p.analyze("srcip= dstip=198.51.100.2");
  assert.equal(a.rows[0].locked,true);assert.equal(a.rows[1].target,"destination.ip");
});
test("包含空格和转义的带引号 KV",()=>{
  const raw=String.raw`user="example \"user\" name" action='audit log'`;
  const a=p.analyze(raw);
  assert.ok(a.rows.every(r=>r.ok));
  assert.equal(new RegExp(p.pattern(a.rows[1])).exec(raw)[1],"audit log");
});
test("SSH 自由正文按位置提取，保持时区未知",()=>{
  const raw="<34>Oct  4 03:12:20 host sshd[18]: Failed password for invalid user demo from 192.0.2.1 port 62123 ssh2";
  const a=p.analyze(raw);
  assert.equal(a.format,"RFC 3164 · SSH");
  assert.equal(a.rows.find(r=>r.target==="@timestamp").selected,false);
  assert.equal(new RegExp(p.pattern(a.rows.find(r=>r.key==="user"))).exec(raw)[1],"demo");
  assert.ok(!a.masked.includes("demo"));
});
test("结构化片段的标识和未支持文本不回显",()=>{
  const a=p.analyze('<10>1 2026-12-24T10:00:00Z srv app - ID [priv@123 user="demo"] private-example');
  assert.equal(a.skipped,true);
  assert.ok(!a.masked.includes("priv"));
});
test("扁平 JSON、IPv6 和键名中的点",()=>{
  const a=p.analyze('{"source.ip":"2001:db8::1","dpt":443,"x":"secret","note":null}');
  assert.equal(a.format,"JSON");
  assert.equal(picks(a).length,2);
  assert.equal(a.rows[0].kind,"IP");
  assert.equal(a.rows[3].locked,true);
  assert.ok(!a.masked.includes("secret"));
});
test("不推断私有动作、XFF 或管理 IP 的通信方向",()=>{
  const a=p.analyze('rule_rc=K4 xff=192.0.2.1 devip=192.0.2.10');
  assert.equal(picks(a).length,0);
  assert.equal(a.rows[2].target,"observer.ip");
});
test("目标类型、命名以及扁平化后的冲突检查",()=>{
  const a=p.analyze("dstport=70000 srcport=443");
  assert.equal(a.rows[0].selected,false);
  for(const target of ["source.ip","destination.port","custom.abc\\n","constructor","x;test"]){
    assert.ok(p.error([{...a.rows[0],target}]));
  }
  assert.ok(p.error(a.rows.map((r,i)=>({...r,target:i?"custom.name":"custom_name"}))));
});
test("拒绝多行、嵌套、超长和无法识别的输入",()=>{
  for(const raw of ["","a=1\nb=2","unstructured text",'{"a":{"b":1}}',"x="+"a".repeat(16384),"a=1 ".repeat(97)])assert.throws(()=>p.analyze(raw));
});
test("MV3 点击仅打开自身页面，无主机和网页权限",()=>{
  const base=path.resolve(__dirname,"../pocket");
  const config=JSON.parse(fs.readFileSync(path.join(base,"manifest.json"),"utf8"));
  assert.equal(config.manifest_version,3);
  assert.ok(!config.permissions&&!config.host_permissions&&!config.content_scripts);
  let click,url;
  const chrome={action:{onClicked:{addListener:fn=>click=fn}},runtime:{getURL:x=>"extension/"+x},tabs:{create:q=>url=q.url}};
  vm.runInNewContext(fs.readFileSync(path.join(base,config.background.service_worker),"utf8"),{chrome});
  click();assert.equal(url,"extension/index.html");
});

const vpn='<189>logver=1001 timestamp=1798099200 devid="LAB-006" eventtime=1798099200123456789 subtype=vpn level=notice logdesc="IPsec connection status changed" action=tunnel-up remip=192.0.2.40 locip=198.51.100.8 token="test-credential"';
test("优先级直接衔接首键，提取式可复用且仍排除歧义",()=>{
  const r=p.analyze(vpn).rows[1];
  assert.equal(r.key,"logver");
  assert.ok(r.ok&&!r.locked);
  const re=new RegExp(p.pattern(r));
  assert.equal(re.exec("<34>logver=19")[1],"19");
  assert.equal(re.exec(" <134> logver=21")[1],"21");
  assert.equal(re.exec("msg=abc>logver=21"),null);
  assert.equal(p.analyze(vpn+' msg="text logver=19"').rows[1].locked,true);
  assert.equal(p.analyze('<189>logver= logid=5').rows[1].tag,'缺值');
});
test("设备标识和设备 IP 分开，两个时间字段均不自动选取",()=>{
  const rows=p.analyze(vpn+' devip=192.0.2.60').rows;
  const get=k=>rows.find(r=>r.key===k);
  assert.equal(get("devid").tag,"待确认");
  assert.equal(get("devid").target,"");
  assert.equal(get("devip").target,"observer.ip");
  for(const k of ["timestamp","eventtime"]){
    assert.equal(get(k).conflict,"@timestamp");assert.equal(get(k).selected,false);
  }
});
test("只在直接分析中显示本机值，两种方式的导出完全一致",()=>{
  const d=p.analyze(vpn,{direct:true}),s=p.analyze(vpn);
  assert.equal(d.local[1],"1001");assert.equal(d.local.at(-1),null);
  assert.equal(s.local,undefined);assert.equal(p.highlights(s),null);
  assert.deepEqual(d.rows,s.rows);assert.equal(d.masked,s.masked);
  assert.ok(!JSON.stringify(d).includes("test-credential"));
  for(const mode of ["json","dict","regex","grok","splunk"]){
    const output=p.outputs(picks(d),mode);
    assert.equal(output,p.outputs(picks(s),mode));
    assert.ok(!output.includes("tunnel-up"));
  }
});
test("仅在 VPN 语境和明确动作下解读隧道，保留地址角色",()=>{
  const view=raw=>p.highlights(p.analyze(raw,{direct:true}));
  const a=view(vpn);
  assert.equal(a.title,"IPsec VPN 隧道已建立");
  assert.ok(a.facts.some(f=>f.label==="远端 IP"&&f.value==="192.0.2.40"));
  assert.ok(!a.facts.some(f=>f.label==="源 IP"));
  assert.equal(view(vpn.replace("tunnel-up","tunnel-down")).title,"IPsec VPN 隧道已断开");
  for(const raw of ['action=tunnel-up','subtype=vpn action=K4','subtype=vpn action=tunnel-up action=tunnel-down']){
    assert.doesNotMatch(view(raw).title,/已建立|已断开/);
  }
});
test("字段冲突不指定任一源 IP，凭据及嵌入凭据不出现在事件重点",()=>{
  const a=p.analyze('src=192.0.2.4 srcip=192.0.2.5 user=test msg="cookie=private-marker" password=raw-marker',{direct:true});
  assert.doesNotMatch(JSON.stringify(p.highlights(a)),/192\.0\.2|marker/);
  assert.deepEqual(a.local.slice(-2),[null,null]);
});
test("SSH 和扁平 JSON 提取事件要点，保留原始动作",()=>{
  const ssh=p.analyze('Failed password for demo from 192.0.2.88 port 45000 ssh2',{direct:true});
  assert.equal(p.highlights(ssh).title,"SSH 登录失败");
  assert.equal(ssh.local[0],"Failed");
  const web=p.analyze('{"client_ip":"192.0.2.1","status_code":403,"cookie":"test-marker"}',{direct:true});
  assert.equal(p.highlights(web).title,"HTTP 响应 · 403");
  assert.ok(!JSON.stringify(web).includes("test-marker"));
});
