"""Build a self-contained notebook from the CLI core, parsers and fixtures."""
from pathlib import Path
import json

root = Path(__file__).resolve().parents[1]
out = root/"notebooks"/"LogPilot_Quickstart.ipynb"
cells=[]
def put(kind, content):
    cell={"cell_type":kind, "id":f"step-{len(cells)+1:02}", "metadata":{},
          "source":content.strip().splitlines(keepends=True)}
    if kind=="code":
        cell.update(execution_count=None, outputs=[])
    cells.append(cell)
def md(s): put("markdown",s)
def code(s): put("code",s)

md("""
# LogPilot Agent  /  多厂商归一化与告警回放
**0.3.0 · 个人项目 · CPU · 无 API · 防火墙回放与多格式合成日志**

为什么每条日志都能正常解析，告警却少了一半？在 Colab 中运行全部单元格，先读第 2 节的结果，再检查第 6 条记录。核心代码和样本已随笔记本打包，不需要访问 GitHub 或安装依赖。

**V0.3 快速演示**　运行全部单元格，直接看第 6 节。为什么三家设备分别没有告警，合在一起却能识别同一个来源？如果两个源 IP 不一致，直接选一个又会怎样？

前四节演示固定 Syslog 子集，第 5 节演示多格式提取。当前使用预置候选映射。第 4 节可用 Codex 生成新配置，程序不会自动调用外部模型。
""")
md("## 1　载入核心函数与演示数据\n\n以下代码与仓库中的解析及验收逻辑同步。两版固件的拒绝动作分别写作 deny、block，inspect 缺少手册依据。")
source=(root/"logpilot.py").read_text(encoding="utf-8")
assert "# 命令行入口" in source
code(source.split("# 命令行入口")[0])
read=lambda name:(root/"examples"/name).read_text(encoding="utf-8").strip()
code("lines = "+repr(read("firewall.syslog"))+".splitlines()\n"
     +"manual = json.loads("+repr(read("manual.json"))+")\n"
     +"gold = json.loads("+repr(read("expected.json"))+")\n"
     +"proposal = "+repr(read("candidate.json"))+"\n"
     +"""events, errors = parse_batch(lines)
print('第 1 条', lines[0])
print('第 6 条', lines[5])
print('第 10 条', lines[9])
print('基线字典尚未解释的动作', sorted({key(r) for r in events.values()} - set(BASE)))""")
md("""
## 2　同一批样本回放三次

**下游规则**　按事件时间排序，连续 60 秒内同一个源 IP 出现至少 3 次策略拒绝时计入告警源，按源去重。样本中有 2 个预期告警源，9 个已知动作和 1 个待核动作。

**读表方法**　看第二行与第三行。它们填了同样多的字段，但只有一行保留了全部预期告警。误映射反例直接用于离线回放，正常的候选校验会拒绝此映射。
""")
code("""
reports = compare(lines, gold, manual, proposal)
show_report(reports)
assert [r['source_hits'] for r in reports.values()] == [1, 1, 2]
assert reports['候选配置']['review'] == [10]
assert reports['候选配置']['decision'] == '可送审'
print('结果符合本组预期。漏掉的源 IP',reports['误映射反例']['missing_sources'])
""")
md("## 3　现场改一条记录\n\n把 line_no 改成 10，看看为什么有些字段需要保留原值并转人工。")
code("""
line_no = 6 #@param {type:"integer"}
assert 1 <= line_no <= len(lines), '请输入 1 至 10 的行号'
config = candidate(proposal,events,manual)
print('原始日志',lines[line_no-1])
for label,m in [('旧配置',BASE),('候选配置',config)]:
    print(label,json.dumps(normalize(events[line_no],m),ensure_ascii=False,indent=2))
""")
md("""
## 4　可选步骤 · 让 Codex 提交自己的映射建议

将下一格输出复制到新对话，保留第一次回答。只传虚构手册和未知枚举，无需完整日志。将下一单元格的开关设为 True 再运行，在输入框粘贴单行 JSON。程序对照手册核验后才回放。即便通过，也只给出人工送审建议。
""")
code("print(make_brief(events, manual))")
code("""
enter_json = False #@param {type:"boolean"}
if enter_json:
    try:
        mapping = candidate(input('粘贴单行 JSON 数组：'),events,manual)
        show_report({'Codex 候选':replay(events, errors, mapping, gold)})
    except ValueError as err:
        print('退回人工核查',str(err))
else:
    print('未输入模型结果，前面的对照使用预置样本。')
""")
md("""
## 5　识别多格式日志

先看 raw 和 format，再比较 header、body 与 fields。CSV 的列名由调用方提供。最后一组在异常样本后追加一条正常记录，检查错误是否影响后续行。这里仅提取字段，不参与上面的告警判断。
""")
code((root/"log_formats.py").read_text(encoding="utf-8"))
code("mixed = "+repr(read("mixed.txt"))+".splitlines()\n"
     +"invalid = "+repr(read("invalid.txt"))+".splitlines()\n"
     +"""
columns = ["device", "user", "group"]
records = parse_records(mixed, columns)
assert all(row["status"] == "ok" for row in records)
assert records[2]["fields"]["group"] == "杭州,研发"
print(json.dumps(records, ensure_ascii=False, indent=2))
recovery = parse_records(invalid + mixed[:1], columns)
assert [r["line_no"] for r in recovery if r["error"]] == [1, 2, 3, 4, 5]
assert recovery[-1]["status"] == "ok"
for row in recovery:
    print(row["line_no"], row["raw"], row["error"] or row["status"])
""")
md("""
### 5.1　同一列加上引号，判断会改变吗？

先看自动模式。第一行以键名和等号开头，程序按 KV 保留全部值，并在 `warning` 中提示歧义。第二行以引号开头，程序读出三列。确认整批来源为 CSV 后，设置 `mode="csv"`，比较两行的 `fields`。表头仅提供列名和列数。
""")
code("vpn = "+repr(read("ambiguous.csv"))+".splitlines()\n"+"""
automatic = parse_records(vpn, csv_header=columns)
explicit = parse_records(vpn, csv_header=columns, mode="csv")
for label, batch in [("自动", automatic), ("指定 CSV", explicit)]:
    for row in batch:
        print(label, row["raw"], "→", row["format"], row["fields"], row["warning"] or "")
assert automatic[0]["format"] == "kv" and automatic[0]["warning"]
assert explicit[0]["fields"] == explicit[1]["fields"] == {
    "device": "device=VPN", "user": "alice", "group": "ops"
}
""")
md("""
### 5.2　哪些记录需要复核？

逗号可以出现在普通文本和 KV 值里。观察 `warning`，检查解析成功时仍需复核的行。再对照 RFC 3164 的三条正文，只有带明确程序标签的那条应拆出进程名。
""")
code("""
plain = parse_record("service started, waiting")
kv = parse_record("group=dev,ops action=allow")
print(plain["raw"], plain["status"], plain["warning"])
print(kv["raw"], kv["fields"])
assert plain["status"] == "ok" and plain["warning"]
assert kv["fields"]["group"] == "dev,ops" and not kv["warning"]

prefix = "<34>Oct  7 09:12:00 lab-linux "
bodies = ["2001:db8::1 connected", "https://lab.example/a", "sshd[42]: session opened"]
syslog_rows = parse_records([prefix + body for body in bodies])
for row in syslog_rows:
    print(row["header"].get("app_name", "无程序标签"), row["body"])
assert [r["body"] for r in syslog_rows] == bodies[:2] + ["session opened"]
assert syslog_rows[2]["header"]["procid"] == "42"
""")
md("""
### 5.3　程序名可以用数字开头吗？

`3proxy` 和 `7agent` 的数字后有字母，可以识别为程序名。对照前两行检查有无 PID 时的字段。第 4 行的 `user` 重复，程序会报告错误并保留行号。第 5 行只有数字前缀，整段保留为正文。
""")
code("""
tag_samples = [
    "3proxy[42]: user=alice action=deny",
    "3proxy: user=alice action=deny",
    '7agent[8]: {"user":"bob","action":"allow"}',
    "3proxy[42]: user=alice user=bob",
    "123: value",
]
tag_rows = parse_records([prefix + sample for sample in tag_samples])
for row in tag_rows:
    print(row["line_no"], row["header"].get("app_name"), row["header"].get("procid"),
          row["body_format"], row["error"] or row["fields"])
assert tag_rows[0]["fields"] == tag_rows[1]["fields"] == {"user": "alice", "action": "deny"}
assert tag_rows[2]["fields"] == {"user": "bob", "action": "allow"}
assert tag_rows[3]["error"] == "重复字段 user" and tag_rows[3]["line_no"] == 4
assert tag_rows[4]["body"] == "123: value"
""")
md("""
## 6　跨厂商归一化与告警验证

同一租户的三台虚构设备记录了不同的连接。FlowLab 用 src_ip 和 block，NetLab 用 srcip 和 DROP，EdgeLab 用 sip 和 reject。我们先查各自版本的合成手册，再沿用第 2 节的 60 秒告警规则。只让 ready 记录参与回放。

第一格载入标准库代码。运行后看下一格中的 8 条结果。设备动作保留在 event.action，规则使用 event.type 判断是否拒绝。
""")
code((root/"ecs_mapping.py").read_text(encoding="utf-8"))
code("vendor_lines = "+repr(read("vendors.txt"))+".splitlines()\n"
     +"profiles = load_profiles("+repr(read("vendor_profiles.json"))+")\n"
     +"vendor_gold = json.loads("+repr(read("vendor_expected.json"))+")\n"+"""
mapped = normalize_records(parse_records(vendor_lines), profiles)
summary = network_summary(mapped)
for row in mapped:
    e = row["ecs"]
    reason = "、".join(i["detail"] for i in row["issues"])
    print(row["line_no"], e["observer.vendor"], e["observer.version"],
          e.get("source.ip", "未选定"), e["event.action"], "→",
          e["event.type"] or "未分类", row["status"], reason)
print("可回放", summary["ready"], "条，待复核行", summary["review_lines"])
assert [r["line_no"] for r in mapped if r["status"] == "ready"] == vendor_gold["ready"]
assert summary["review_lines"] == vendor_gold["review"]
assert summary["error_lines"] == vendor_gold["error"]
assert [r["ecs"].get("source.ip") for r in mapped] == vendor_gold["sources"]
assert [r["ecs"]["event.type"] for r in mapped] == [[t] if t else [] for t in vendor_gold["types"]]
""")
md("""
### 6.1　哪三条事件触发了告警？

源 192.0.2.11 在 0、25、60 秒各有一条独立拒绝事件。先逐厂商回放，再把时区和动作统一后合并回放。最后把第 3 条推迟 1 秒，确认时间边界。在 Colab 把 delay_seconds 改为 0 并重跑这格，可以观察告警重新出现。
""")
code("""
for name in sorted({r["ecs"]["observer.vendor"] for r in mapped}):
    part = [r for r in mapped if r["ecs"]["observer.vendor"] == name]
    print(name, "单独回放", network_summary(part)["alert_sources"])
    assert not network_summary(part)["alert_sources"]
print("跨厂商回放", summary["alert_sources"])
for row in mapped[:3]:
    print(row["line_no"], row["ecs"]["@timestamp"], row["ecs"]["event.action"], row["ref"])
assert summary["alert_sources"] == vendor_gold["alerts"]
delay_seconds = 1 #@param {type:"slider", min:0, max:10, step:1}
assert 0 <= delay_seconds <= 10
later = vendor_lines.copy()
later[2] = later[2].replace("01:01:00", f"01:01:{delay_seconds:02d}")
delayed = network_summary(normalize_records(parse_records(later), profiles))
print("第 3 行推迟", delay_seconds, "秒后的告警源", delayed["alert_sources"])
assert delayed["alert_sources"] == (vendor_gold["alerts"] if delay_seconds == 0 else [])
""")
md("""
### 6.2　一个冲突字段能多报一个告警吗？

第 4 行的 00443 和 443 是同一端口。第 7 行两个源 IP 不同，无法确认第 3 次拒绝属于谁。第 8 行 inspect 没有手册依据，继续待核。

下方反例仅对内存中的副本强行采用 src，原记录和映射配置保持不变。观察多出来的告警源。真实部署还需要核实是否有多台设备重复上报同一次连接。
""")
code("""
print("第 4 行", mapped[3]["evidence"]["destination.port"], "→", mapped[3]["ecs"]["destination.port"])
conflict = mapped[6]
print("第 7 行", conflict["evidence"]["source.ip"], conflict["issues"][0]["detail"])
print("第 8 行", mapped[7]["ecs"]["event.action"], mapped[7]["issues"][0]["detail"])
assert "source.ip" not in conflict["ecs"]
ready = [r["ecs"] for r in mapped if r["status"] == "ready"]
assumed = dict(conflict["ecs"])
assumed["source.ip"] = conflict["evidence"]["source.ip"]["fields.src"]
extra = sorted(set(alert_sources(ready + [assumed])) - set(summary["alert_sources"]))
print("若直接选择 src，会多报", extra)
assert extra == ["192.0.2.21"]
""")
md("""
## 7　讲给面试官听

在这 8 条合成日志里，三家设备分别回放都没达到阈值。按各自版本映射后，跨设备识别出一个预期告警源。把冲突送审还避免了一次无依据的告警。复核者能沿行号、手册编号和字段证据找到原因。

结构解析检查值能否提取，语义校验检查字段代表的业务动作，告警回放检查下游规则是否仍然能找到指定事件。手册没有定义的 inspect 不能靠猜测补全。

这组样本只验证代码行为。没有接入生产 SIEM、调用付费 API、验证真实厂商日志或测量工时。仓库改动后可在项目根目录运行 `python3 scripts/build_notebook.py` 重新生成此笔记本。
""")
book={"cells":cells,"nbformat":4,"nbformat_minor":5,
      "metadata":{"colab":{"name":out.name,"provenance":[]},
                  "kernelspec":{"name":"python3","display_name":"Python 3","language":"python"}}}
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(book,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
