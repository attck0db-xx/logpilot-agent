/* No I/O. Only an explicit direct view gets local values, separate from export rows. */
"use strict";
const Pocket = (() => {
  // Target, explanation, preferred shape, recommended by default, labelled examples.
  const catalog = [
    ["source.ip","源 IP · 当前通信的发起方地址，不等同于日志上报设备。","IP",1,"src srcip sourceip sourceaddress srcaddr srcaddress sip sourceaddr sourceipv4 sourceipv6 源地址 源IP"],
    ["destination.ip","目的 IP · 当前通信的接收方地址。","IP",1,"dst dstip destinationip destinationaddress dstaddr dstaddress dip destip destaddr destinationaddr dstipv4 dstipv6 目的地址 目的IP"],
    ["source.port","源端口 · 连接发起端使用的端口。","PORT",1,"srcport sourceport sport spt srcpt 源端口"],
    ["destination.port","目的端口 · 服务接收连接的端口。","PORT",1,"dstport destport destinationport dport dpt dstpt 目的端口"],
    ["source.nat.ip","源地址转换后的 IP，需确认 NAT 方向。","IP",0,"srcnatip translatedsrcip sourceiptranslated natsrcip"],
    ["source.nat.port","源端口转换后的端口，需核对 NAT 方向。","PORT",0,"srcnatport translatedsrcport"],
    ["destination.nat.ip","目的地址转换后的 IP，需确认 NAT 方向。","IP",0,"dstnatip translateddstip destinationiptranslated natdstip"],
    ["client.ip","客户端 IP · 需核对代理或地址转换的影响。","IP",1,"clientip clientaddr clientaddress cip"],
    ["server.ip","接收请求的服务端地址。","IP",0,"serverip serveraddress serveraddr"],
    ["observer.ip","观察或上报事件的设备地址，不用作通信源。","IP",0,"deviceip devip observerip firewallip sensorip"],
    ["observer.name","记录事件的设备名。","",0,"devname devicename sensorname observername"],
    ["observer.vendor","生成日志的设备厂商。","",0,"vendor manufacturer devicevendor"],
    ["observer.product","生成日志的产品名称。","",0,"product productname deviceproduct"],
    ["observer.version","设备或产品版本，需核对厂商定义。","",0,"deviceversion firmwareversion productversion"],
    ["network.transport","传输层协议名称。协议号应单独保留。","",1,"proto protocol transport netproto ipproto l4proto 协议"],
    ["network.iana_number","IP 协议编号。按编号记录，入库时按目标要求转换为关键字。","INT",0,"ipprotocolnumber"],
    ["network.application","网络应用或应用标识。","",0,"app application appname appid"],
    ["network.bytes","网络字节总数，需确认统计方向。","INT",0,"bytes totalbytes bytecount"],
    ["network.direction","流量相对于观察点的方向。","",0,"direction dir flowdirection"],
    ["custom.ssh_method","SSH 日志中记录的认证方法。此键是演示扩展字段。","",0,"sshmethod"],
    ["event.action","设备记录的原始动作。仅保留原值，不推断放行或拒绝。","",1,"action act eventaction fwact decision verdict disposition 动作"],
    ["event.code","厂商事件编号或代码。","",1,"eventcode eventid logid eventno"],
    ["event.reason","记录该动作或状态的原因。","",0,"reason reasoncode failurereason"],
    ["event.severity","厂商定义的事件严重程度，需核对取值范围。","",0,"severity eventseverity threatlevel"],
    ["event.duration","持续时长。转入 ECS 前需确认并换算为纳秒。","INT",0,"duration durationns"],
    ["log.level","原始日志级别。","",0,"level loglevel lvl"],
    ["user.name","事件关联的账户名称。","",1,"user username useraccount account loginname uname usr 用户名"],
    ["user.id","用户标识，未必等于登录账号。","",0,"userid uid accountid"],
    ["user.domain","用户所属域。","",0,"userdomain accountdomain"],
    ["user.email","用户邮箱地址。","",0,"email usermail useremail emailaddress"],
    ["user_agent.original","请求方声明的 User-Agent 原文。","",0,"useragent ua httpuseragent"],
    ["host.name","事件涉及的主机名，需区分日志上报节点。","",0,"host hostname computername"],
    ["host.ip","事件涉及的主机地址。","IP",0,"hostip hostaddress"],
    ["rule.id","命中的规则或策略编号。","",1,"ruleid policyid signatureid sigid aclid 策略ID"],
    ["rule.name","命中的规则或策略名称。","",0,"rulename policyname signaturename"],
    ["http.request.method","HTTP 请求方法。","",1,"method httpmethod requestmethod reqmethod"],
    ["http.response.status_code","HTTP 响应状态码。","INT",1,"httpstatus statuscode httpcode httpstatuscode responsecode"],
    ["url.original","请求地址原文，可能含查询参数。","",0,"url uri requesturi requesturl"],
    ["url.path","请求路径，不包含主机名。","",0,"urlpath uripath"],
    ["dns.question.name","DNS 查询的域名。","",1,"qname queryname dnsquery"],
    ["process.name","关联进程名称。","",0,"process processname procname"],
    ["process.pid","关联进程的数字标识。","INT",0,"pid processid"],
    ["file.name","文件名。","",0,"filename fname"],
    ["file.path","文件完整路径。","",0,"filepath fullpath"],
    ["@timestamp","事件时间。检查格式、年份与时区后再统一换算。","",1,"timestamp eventtime datetime eventtimestamp 日志时间"],
    ["message","日志正文或描述，可能包含未结构化的个人信息。","",0,"msg message description detail logmessage"],
    ["log.syslog.priority","Syslog 优先级 PRI，包含设施编号和严重程度。","INT",0,""],
    ["log.syslog.version","Syslog 报文协议版本。","INT",0,""],
    ["log.syslog.hostname","Syslog 报头主机名或地址，可能是中继节点。","",0,""],
    ["log.syslog.appname","发送该事件的应用名。","",0,""],
    ["log.syslog.procid","发送进程标识，可能不是数字。","",0,""],
    ["log.syslog.msgid","Syslog 的消息类型标识。","",0,""]
  ];
  const norm = s => s.normalize("NFKC").toLowerCase().replace(/[_.@-]/g,"");
  const reserved = new Set(["prototype","constructor","__proto__"]);
  const nameOK = s => /^@?[A-Za-z_][A-Za-z0-9_]*(?:[.][A-Za-z0-9_]+)*$/.test(s)
    && s.length<=80 && !s.split(".").some(x=>reserved.has(x));
  const definitions = new Map(catalog.map(c=>[c[0],c]));
  // Uncertain names carry an explanation but never receive an automatic verdict.
  const uncertain = new Map(Object.entries({
    logver:"日志格式版本，核对字段定义时请一并查看。",
    devid:"设备标识。请核实标识类型，不自动映射成设备 IP。",
    vd:"虚拟域或设备上下文，需核对厂商定义。",
    subtype:"事件子类型，结合 type 和动作判断。",
    logdesc:"事件描述，结合原始动作和状态查看。",
    tz:"设备的时区或偏移量，结合日期和时间核对。",
    remip:"远端 IP。隧道远端不一定是业务流量的源地址。",
    locip:"本端 IP。需结合隧道方向判断业务地址。",
    remport:"远端端口，不自动判定为源端口。",
    locport:"本端端口，不自动判定为目的端口。",
    vpntunnel:"VPN 隧道名称，可用于关联同一隧道的状态变化。",
    transip:"可能是转换后的源 IP。请查明厂商、日志类型和 NAT 方向，避免覆盖原始源地址。",
    trandisp:"可能是 NAT 转换类型。请与转换前后的地址、端口一起核对。",
    service:"可能是服务对象名。需结合目的端口和协议核对，不能直接当作应用。",
    policytype:"策略类别，用于区分同编号的不同策略集。",
    poluuid:"策略的唯一标识候选，需与数字策略编号分开保留。",
    xff:"代理转发的地址链，先核对可信代理。不能直接认定为真实源 IP。",
    xforwardedfor:"代理转发的地址链，不能直接把首个 IP 当作真实客户端。",
    remoteaddr:"当前对端地址，可能是代理或网关。请核对采集位置。",
    realip:"设备认定的真实地址，需核对来源及可信代理。",
    ip:"IP 地址，缺少源、目的或设备角色。",
    port:"端口字段，缺少源或目的方向。",
    status:"状态值。需区分 HTTP 状态、设备状态和业务结果。",
    rc:"结果码，缺少厂商枚举表，无法判断业务含义。",
    rulerc:"策略动作码，缺少手册时保留原值，不猜测动作。",
    result:"处理结果，需核对枚举表后再定义含义。",
    id:"编号，需确认标识的业务对象。",
    type:"分类字段，具体分类需查厂商手册。",
    ver:"版本标识，可能是产品、协议或日志格式版本。",
    time:"时间或时刻，请核实是否需与日期、时区拼接。",
    date:"日期，可能需与其他时间字段合并。",
    ts:"可能是时间戳，请核对单位、日期和时区。",
    mac:"硬件地址，需明确所属设备和方向。"
  }));
  const secret = /password|passwd|passphrase|^pass$|pwd|token|secret|cookie|authorization|credential|apikey|accesskey|privatekey|session|bearer|signaturevalue|^auth$|^sid$|密码|密钥|令牌/;
  function shape(v) {
    if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(v) && v.split(".").every(x=>+x<=255)) return "IP";
    if(v.includes(":") && /^[0-9a-fA-F:.]{2,45}$/.test(v)) {
      try { new URL("http://["+v+"]/"); return "IP"; } catch {}
    }
    if (/^\d+$/.test(v)) return "INT";
    if (/^\d{4}-\d{2}-\d{2}[T ][0-9:.\-+Z]+$/.test(v)) return "TIME";
    if (/^https?:\/\//i.test(v)) return "URL";
    if (/^[^\s@]+@[^\s@]+$/.test(v)) return "EMAIL";
    return "TEXT";
  }
  const fits = (need,kind,v) => !need || need===kind ||
    (need==="PORT" && kind==="INT" && v.length<=5 && +v<=65535);
  // Local character n-gram nearest neighbour. Labelled examples never contain event values.
  const grams = x => {
    const p="^"+x+"$", g=new Set();
    for(let n=2;n<=3;n++) for(let i=0;i<=p.length-n;i++)g.add(p.slice(i,i+n));
    return g;
  };
  const training = [], exact = new Map();
  for(const c of catalog) {
    for(const key of [c[0],...c[4].split(" ").filter(Boolean)]) {
      const k=norm(key);
      exact.set(k,c);
      if(k.length>=5 && c[4])training.push([k,grams(k),c]);
    }
  }
  function classify(key,kind,value) {
    const k=norm(key);
    if(secret.test(k)) return {why:"疑似凭据或会话标识，已遮盖，默认不提取。",tag:"敏感",lock:true};
    if(kind==="INT"&&k==="transport")return {why:"数字型 transport 可能是转换后的源端口，先核对设备字段定义。",tag:"待确认"};
    if(kind==="INT"&&["proto","protocol","ipproto","l4proto","netproto","协议"].includes(k)){
      if(+value>255)return {why:"数字不在 IP 协议号范围内，请核实厂商编码。",tag:"类型异常",bad:true};
      return {target:"network.iana_number",why:"可能是 IP 协议号。确认编码后按编号保留，不当作协议名。",tag:"待确认"};
    }
    if(uncertain.has(k))return {why:uncertain.get(k),tag:"待确认"};
    let c=exact.get(k),near=false;
    if(!c && k.length>=5) {
      const x=grams(k), scores=new Map();
      for(const [,g,candidate] of training) {
        let n=0;
        for(const y of g) if(x.has(y)) n++;
        const score=2*n/(x.size+g.size);
        scores.set(candidate,Math.max(scores.get(candidate)||0,score));
      }
      const [[best,score],[,next]]=Array.from(scores).sort((a,b)=>b[1]-a[1]);
      if(score>=.62 && score-next>=.09) { c=best; near=true; }
    }
    if(!c)return {why:"厂商自定义字段，含义待核实。可手动选择或填写目标名。",tag:"待确认"};
    if(!fits(c[2],kind,value))return {why:"值的类型或范围与 "+c[0]+" 不符，请核实原文。",tag:"类型异常",bad:true};
    return {target:c[0],why:(near?"按名称相似度推测，需核实。":"")+c[1],tag:near?"近邻建议":c[3]?"重点":"可选",
      pick:!near&&!!c[3],known:!near,need:c[2]};
  }
  const quoteKey = s=>s.replace(/[.*+?^$()|[\]\\]/g,"\\$&");
  const types = {IP:"IP",INT:"数字",TIME:"时间",URL:"网址",EMAIL:"邮箱",TEXT:"文本"};
  const T5424=String.raw`(?:-|[0-9]{4}-[0-9]{2}-[0-9]{2}T\S+)`;
  const T3164=String.raw`[A-Z][a-z]{2}\s+[0-9]{1,2}\s+[0-9]{2}:[0-9]{2}:[0-9]{2}`;
  const PRI=String.raw`[0-9]{1,3}`, word=String.raw`\S+`;
  const H={"pri":"log.syslog.priority","version":"log.syslog.version","timestamp":"@timestamp","hostname":"log.syslog.hostname","app":"log.syslog.appname","procid":"log.syslog.procid","msgid":"log.syslog.msgid"};
  const keyShape=String.raw`[@A-Za-z_\u3400-\u9fff][@A-Za-z_0-9.\u3400-\u9fff-]{0,63}`;
  const DQ=String.raw`(?:[^"\\]|\\.)*`,SQ=String.raw`(?:[^'\\]|\\.)*`;
  const bare=String.raw`[^\s,;"'\]]+`;
  const kv=new RegExp(`(${keyShape})\\s*=\\s*(?:"(${DQ})"|'(${SQ})'|(${bare}))`,"y");
  const jbare=String.raw`(?:-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null)`;
  const jsPair=new RegExp(`"(${keyShape})"\\s*:\\s*(?:"(${DQ})"|(${jbare}))`,"y");
  const names=Array.from(definitions.keys());
  // The first KV may follow the Syslog priority without whitespace, e.g. <189>logver=...
  // Only a real priority at the beginning is a boundary. Keep subsequent matches
  // so duplicate / embedded keys still fail the single-capture check.
  const kvBoundary=String.raw`(?:^\s*<\d{1,3}>|^|[\s,;])`;
  function analyze(raw,{direct=false}={}) {
    raw=raw.trim();
    if(!raw || raw.length>16384 || /[\n\r\u2028\u2029\x00]/.test(raw))throw Error("请粘贴单条 Syslog，每次一行，最多 16,384 个字符。");
    let pos=0,format="",rows=[],masked=[],seq=new Map(),extras=0,skipped=false;
    const local=direct?[]:null;
    function token(k,v) {
      if(!seq.has(k))seq.set(k,new Map());
      const ids=seq.get(k);
      if(!ids.has(v))ids.set(v,ids.size+1);
      return "<"+k+"_"+String(ids.get(v)).padStart(2,"0")+">";
    }
    function add(key,v,prefix,body,suffix,offset,section) {
      if(rows.length>=96) throw Error("单行字段超过 96 项，请缩小样本。");
      const head=section==="header",kind=shape(v),label=H[key];
      const info=head?{target:label,why:definitions.get(label)[1],tag:key==="timestamp"?"重点":"报头",
        pick:key==="timestamp",known:true}:classify(key,kind,v);
      if(head&&key==="timestamp"&&format==="RFC 3164"){
        info.why="设备本地时间，缺年份和时区。保留原值，需补充时间依据。";
        info.pick=false;info.tag="待确认";
      }
      const placeholder=token(info.lock?"凭据":(head&&key==="timestamp"?"时间":types[kind]),v);
      if(local){
        // Never duplicate recognized credentials or embedded credentials into the view.
        const hidden=info.lock || /(?:password|passwd|pwd|token|cookie|secret|api[-_]?key|authorization|密码|令牌)\s*["']?\s*[:=]|\bbearer\s+|:\/\/[^/\s]+:[^/\s]+@/i.test(v);
        local.push(hidden ? null : v);
      }
      const shown=head?"syslog."+key:key;
      // Only a single, correctly located capture is eligible for export.
      const pattern=prefix+"("+body+")"+suffix;
      const reg=new RegExp(pattern,"gd"), hit=reg.exec(raw);
      const ok=!!hit&&hit[1]===v&&hit.indices[1][0]===offset&&!reg.exec(raw);
      if(!ok){info.tag="匹配歧义";info.why="原文中存在重复、嵌套或边界不明的匹配，需要单独复核。";info.lock=true;}
      if(!v||v==="-"||(section==="json"&&body===jbare&&v==="null")){
        info.pick=false;info.lock=true;info.tag="缺值";info.why="当前值为空或缺省，不参与推荐。";
      }
      const id=rows.length;
      const alias=head||info.known||(!info.lock && uncertain.has(norm(key)))?shown:"FIELD_"+(++extras);
      rows.push({id,key:shown,alias,kind,shape:types[kind],sample:placeholder,
        target:info.target||"",before:prefix,body,after:suffix,ok,section,
        why:info.why,tag:info.tag,locked:!!info.lock,selected:!!info.pick&&!info.lock,
        portOK:fits("PORT",kind,v),protocolOK:kind==="INT"&&+v<=255,required:info.need||""});
      masked.push(alias+"="+placeholder);
    }
    // Assemble report-only patterns from fixed header token shapes, never from values.
    let anchor="^\\s*";
    function part(name,rx,sep="") {
      const m=new RegExp("^"+sep+"("+rx+")").exec(raw.slice(pos));
      if(!m)throw Error("报头缺少必需字段。请检查日志格式。");
      add(name,m[1],anchor+sep,rx,"",pos+m[0].length-m[1].length,"header");
      pos+=m[0].length;
      anchor+=sep+rx;
    }
    if(/^<\d{1,3}>/.test(raw)){
      part("pri",PRI,"<");anchor+=">";pos++;
    }
    if(/^\d{1,3}\s+(?:\d{4}-\d\d-\d\dT|-\s)/.test(raw.slice(pos))){
      format="RFC 5424";part("version",PRI);
      part("timestamp",T5424,"\\s+");
      for(const field of ["hostname","app","procid","msgid"])part(field,word,"\\s+");
      while(raw[pos]===" ")pos++;
      if(raw[pos]==="-"&&(!raw[pos+1]||raw[pos+1]===" "))pos++;
    }else if(new RegExp("^"+T3164+"\\s").test(raw.slice(pos))){
      format="RFC 3164";part("timestamp",T3164);part("hostname",word,"\\s+");
      if(/^\s+[\w.-]+(?:\[\d+\])?:/.test(raw.slice(pos))){
        part("app","[A-Za-z0-9_.-]+","\\s+");
        if(raw[pos]==="["){part("procid","[0-9]+","\\[");pos++;}
        pos++;
      }
    }
    const headerCount=rows.length;
    while(/\s/.test(raw[pos]||""))pos++;
    // SSH authentication messages have stable positional tokens, not a KV body.
    const auth=/^(Accepted|Failed) (password|publickey|keyboard-interactive(?:\/pam)?) for (?:invalid user )?(\S+) from (\S+) port (\d+)(?: ssh2)?(?:[: ].*)?$/d.exec(raw.slice(pos));
    if(auth){
      const prefix=String.raw`(?:^|[\s:])`;
      const method=String.raw`(?:password|publickey|keyboard-interactive(?:/pam)?)`;
      const user=String.raw` for (?:invalid user )?`;
      const source=String.raw` from `;
      const base=prefix+"(?:Accepted|Failed) ";
      const patterns=[
        ["action",prefix,"Accepted|Failed"," "],
        ["sshmethod",base,method,user],
        ["user",base+method+user,word,source],
        ["srcip",base+method+user+word+source,word," port "],
        ["srcport",base+method+user+word+source+word+" port ","[0-9]+",""]
      ];
      patterns.forEach(([key,start,body,end],i)=>add(key,auth[i+1],start,body,end,pos+auth.indices[i+1][0],"ssh"));
      skipped=auth[0].slice(auth.indices[5][1]).trim()!=="ssh2";
      pos=raw.length;
    }
    const json=raw[pos]==="{";
    if(json){
      let object;
      try{object=JSON.parse(raw.slice(pos));}catch{throw Error("JSON 正文无效。没有输出未解析内容。");}
      if(Object.values(object).some(v=>v!==null&&typeof v==="object"))throw Error("仅支持扁平 JSON 对象，请先拆分嵌套对象或数组。");
      pos++;
    }
    while(pos<raw.length) {
      const ch=raw[pos];
      if(/[\s,;]/.test(ch) || (!json && ch==="]") || (json&&ch==="}")){pos++;continue;}
      if(!json&&ch==="["&&format==="RFC 5424"){
        const sd=/^\[[^\s\]=]+/.exec(raw.slice(pos));
        if(sd){pos+=sd[0].length;skipped=true;continue;}
      }
      if(!json){
        const empty=new RegExp(`^(${keyShape})\\s*=(?=\\s+${keyShape}\\s*=|\\s*$|[,;])`).exec(raw.slice(pos));
        if(empty){
          const k=empty[1];pos+=empty[0].length;
          add(k,"",kvBoundary+quoteKey(k)+"\\s*=","","",pos,"kv");
          const f=rows.at(-1);
          f.locked=true;f.ok=false;f.tag="缺值";f.why="原字段为空，不生成提取式。";
          continue;
        }
      }
      const parser=json?jsPair:kv;
      parser.lastIndex=pos;
      const m=parser.exec(raw);
      if(!m){
        if(json)throw Error("JSON 字段名含不支持的符号。仅支持常见字母、数字、中文、点、横线、下划线。");
        skipped=true;
        if(/['"]/.test(ch)||/^[^,;\s=]+\s*=\s*["']/.test(raw.slice(pos)))break;
        while(pos<raw.length&&!/[\s,;]/.test(raw[pos]))pos++;
        continue;
      }
      const key=m[1],dq=m[2]!==undefined,sq=!json&&m[3]!==undefined;
      const val=m[2]??m[3]??m[4];
      const quote=dq?'"':sq?"'":"";
      const before=json?`"${quoteKey(key)}"\\s*:\\s*`:kvBoundary+quoteKey(key)+"\\s*=\\s*";
      pos=parser.lastIndex;
      add(key,val,before+quote,dq?DQ:sq?SQ:json?jbare:bare,quote,pos-val.length-quote.length,json?"json":"kv");
    }
    if(rows.length===headerCount) {
      if(!headerCount)throw Error("未找到可提取字段。请使用 key=value、扁平 JSON 或常见的 Syslog 报头。");
      skipped=true;
    }
    const bodyKind=auth?"SSH":rows.length===headerCount?"仅报头":json?"JSON":"KV";
    const counts=new Map();
    for(const r of rows)counts.set(r.key,(counts.get(r.key)||0)+1);
    for(const r of rows){
      if(counts.get(r.key)>1){r.selected=false;r.locked=true;r.tag="重复";r.why="同一个键多次出现。未自动选择其中任何一个值。";}
    }
    const conflicts=new Set(rows.filter(r=>r.selected&&rows.some(o=>
      o.id!==r.id&&o.target===r.target&&!o.locked)).map(r=>r.target));
    for(const r of rows){
      if(!r.locked&&conflicts.has(r.target)){
        r.conflict=r.target;r.selected=false;r.tag="待确认";r.why+=" 多个字段指向同一目标，请确认来源。";
      }
      r.defaultTarget=r.target;r.defaultPick=r.selected;
    }
    const result={rows,format:[format,bodyKind].filter(Boolean).join(" · "),masked:masked.join(" "),skipped};
    if(local)result.local=local;
    return result;
  }
  // A short evidence view, independent of the user's proposed mapping and AI.
  function highlights({rows,local,format}){
    if(!local)return null;
    const usable=rows.filter(r=>!r.locked&&r.ok&&local[r.id]!=null&&r.tag!=="类型异常");
    const key=k=>usable.find(r=>norm(r.key)===k);
    const value=r=>r?local[r.id]:"";
    const target=name=>usable.find(r=>r.defaultTarget===name&&!r.conflict&&r.tag!=="近邻建议");
    const action=target("event.action"), subtype=key("subtype"), description=key("logdesc")||key("msg");
    const vpn=/^vpn$/i.test(value(subtype))||/\b(?:IPsec|VPN)\b/i.test(value(description));
    const verb=value(action).toLowerCase();
    let title="事件字段";
    if(vpn){
      const label=/\bIPsec\b/i.test(value(description))?"IPsec VPN":"VPN";
      title=label+(verb==="tunnel-up"?" 隧道已建立":verb==="tunnel-down"?" 隧道已断开":" 事件");
    }else if(format.includes("SSH"))title=verb==="failed"?"SSH 登录失败":verb==="accepted"?"SSH 登录成功":"SSH 登录";
    else if(verb)title="设备动作 · "+value(action);
    else if(target("http.response.status_code"))title="HTTP 响应 · "+value(target("http.response.status_code"));
    const facts=[],seen=new Set();
    function show(label,r){
      if(!r||seen.has(r.id)||facts.length>=8)return;
      seen.add(r.id);facts.push({label,key:r.key,value:value(r)});
    }
    const translated=key("transip"),port=key("transport");
    if(!vpn&&/^snat$/i.test(value(key("trandisp")))&&translated?.kind==="IP"&&target("source.ip")){
      title="源 NAT · 对照转换前后地址";
      show("转换前源 IP",target("source.ip"));show("转换地址候选",translated);
      show("转换前源端口",target("source.port"));show("转换端口候选",port?.portOK?port:null);
      show("目的 IP",target("destination.ip"));show("目的端口",target("destination.port"));
      show("动作",action);show("策略编号",target("rule.id"));
    }
    show("动作",action);
    show("级别",target("log.level")||target("event.severity"));
    show("远端 IP",key("remip"));show("本端 IP",key("locip"));
    show("源 IP",target("source.ip"));show("目的 IP",target("destination.ip"));
    show("客户端",target("client.ip"));show("目的端口",target("destination.port"));
    show("设备",target("observer.name")||key("sysloghostname"));
    show("隧道",key("vpntunnel"));show("用户",target("user.name"));
    const date=key("date"),time=key("time"),zone=key("tz");
    if(date&&time&&facts.length<8){
      const parts=[date,time,zone].filter(Boolean);
      parts.forEach(r=>seen.add(r.id));
      facts.push({label:"设备时间",key:parts.map(r=>r.key).join(" + "),value:parts.map(value).join(" ")});
    }else show("时间",target("@timestamp")||date||time);
    show("事件描述",description);
    show("状态码",target("http.response.status_code"));show("方法",target("http.request.method"));
    show("协议",target("network.transport"));show("规则",target("rule.id"));show("事件编号",target("event.code"));
    if(!facts.length)for(const r of usable.filter(r=>r.section!=="header"&&!r.conflict))show(r.key,r);
    return {title,facts};
  }
  function error(rows) {
    const used=new Set();
    for(const r of rows){
      if(r.locked||!r.ok) return "请去除重复或未验证的字段。";
      if(!nameOK(r.target)||!flatName(r.target))return "请填写合法目标字段，例如 source.ip 或 custom.policy_id。";
      const flat=flatName(r.target);
      if(used.has(flat))return "多个来源映射到同名字段，请取消一项或更改目标名。";
      used.add(flat);
      const need=definitions.get(r.target)?.[2];
      if(r.target==="network.iana_number"&&!r.protocolOK)return "IP 协议号应是 0 至 255 之间的整数。";
      if(need==="PORT"?!r.portOK:need&&need!==r.kind)return "目标类型不匹配，请检查 IP、数字或端口范围。";
    }
    return "";
  }
  function flatName(s){return s.replace(/^@/,"").replaceAll(".","_");}
  function pattern(r,style="regex"){
    const name=flatName(r.target),cap=style==="regex"?"(":"(?<"+name+">";
    const expr=r.before+cap+r.body+")"+r.after;
    if(style==="splunk")return '| rex field=_raw "'+expr.replaceAll("\\","\\\\").replaceAll('"','\\"')+'"';
    return expr;
  }
  function outputs(rows,style) {
    if(error(rows)) throw Error(error(rows));
    if(["json","dict"].includes(style)){
      return JSON.stringify(Object.fromEntries(rows.map(r=>style==="dict"?[r.key,r.target]:[r.target,r.sample])),null,2);
    }
    return rows.map(r=>style==="splunk"?pattern(r,style):"# "+r.key+" → "+r.target+"\n"+pattern(r,style)).join("\n");
  }
  return {analyze,highlights,pattern,outputs,error,names,flatName,definitions};
})();
if(typeof module!=="undefined")module.exports=Pocket;
