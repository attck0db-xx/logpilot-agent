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
# LogPilot Agent  /  候选纠错、审计与独立终验
**0.6.0 · 个人项目 · CPU · 离线复核 · 合成数据**

**V0.6 快速演示**　运行全部单元格后看第 9 节。用两轮有范围限制的修订，观察字段正确数与误报的变化。切换场景，检查何时应该转人工。默认使用本地明确规则处理两类互换，不自动调用模型。

**V0.5 快速演示**　运行全部单元格后看第 8 节。先看发给 Codex 的任务摘要，再切换 4 种映射情形，最后检查 240 种引用组合。默认使用本次开发中 Codex 起草的固定样例。笔记本不自动联网，也可以粘贴新候选。

**V0.4 快速演示**　两套映射都产生 2 个告警源，为什么只能接受其中一套？在 Colab 运行全部单元格，直接看第 7 节。第 7.2 节可切换故障类型，无需访问 GitHub 或安装依赖。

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
## 7　告警总数相同，来源也相同吗？

换一组独立的 16 行合成输入。10 条应可回放，每条核对时间、源 IP、目的 IP、目的端口、原动作、动作分类，共 60 项。另有 4 条应复核、2 条应报错。它们用于检查处置结果，不计入 60 项。

先运行下面两格，比较手册映射和一个故意对调 DROP 与 PASS 的候选。标注仅在完成回放后用于打分。候选只作用于内存副本。
""")
quality_source = (root / "quality.py").read_text(encoding="utf-8")
code(quality_source.split("# 以下代码也用于自包含笔记本", 1)[1])
code("quality_lines = "+repr(read("quality.txt"))+".splitlines()\n"
     +"quality_gold = "+repr(read("quality_gold.json"))+"\n"
     +"inverted = "+repr(read("quality_inverted.json"))+"\n"+"""
def run_quality(candidate_text=None):
    return evaluate_quality(quality_lines, profiles, quality_gold, candidate_text)

baseline, inverted_report = run_quality(), run_quality(inverted)
assert baseline["passed"] and not inverted_report["passed"]
assert baseline["fields"]["correct"] == 60 and inverted_report["fields"]["correct"] == 58
assert inverted_report["alerts"]["fp"] == ["192.0.2.41"]
assert inverted_report["alerts"]["fn"] == ["192.0.2.31"]
for title, report in [("当前手册", baseline), ("动作反转", inverted_report)]:
    metrics, alerts = report["fields"], report["alerts"]
    print(title, "｜结构解析", report["parsed"], "/ 16 ｜字段正确", metrics["correct"], "/ 60")
    print("告警源", report["summary"]["alert_sources"])
    print("误报", alerts["fp"], "漏报", alerts["fn"])
    print("精确率", format(alerts["precision"], ".0%"), "召回率", format(alerts["recall"], ".0%"))
print("预期复核", baseline["summary"]["review_lines"], "预期错误", baseline["summary"]["error_lines"])
""")
md("""
### 7.1　从错误告警追到原始字段

第 3 行 DROP 误判为放行，192.0.2.31 少了一次拒绝。第 6 行 PASS 误判为拒绝，192.0.2.41 多了一次拒绝。192.0.2.51 仍然命中。下方打印具体的原始行、期望和实际值。
""")
code("""
for diff in inverted_report["differences"]:
    n = diff["line"]
    print("第", n, "行", quality_lines[n - 1])
    print(diff["field"], "期望", diff["expected"], "实际", diff["actual"])
assert [d["line"] for d in inverted_report["differences"]] == [3, 6]
""")
md("""
### 7.2　自己改一次映射

在 Colab 下拉选择一种情形，单独重跑下方单元格。选「遗漏源别名」时，观察转待核的第 3 行是否仍计入分母。选「忽略冲突」时，字段正确率和告警源都正常，但第 12 行的端口冲突没有送审，仍应退回该配置。
""")
code("""
scenario = "忽略冲突" #@param ["当前手册", "动作反转", "遗漏源别名", "忽略冲突"]
from copy import deepcopy

def try_mapping(name):
    if name == "当前手册":
        return run_quality()
    if name == "动作反转":
        return run_quality(inverted)
    changes = {"遗漏源别名": (("NetLab", "v1"), "source.ip", ["source_ip"]),
               "忽略冲突": (("FlowLab", "v3"), "destination.port", ["dst_port"])}
    key, field, aliases = changes[name]
    trial = deepcopy(profiles[key])
    trial["fields"][field] = aliases
    return run_quality(json.dumps([trial]))

trial_report = try_mapping(scenario)
q = trial_report["fields"]
print(scenario, "｜", "通过这组样本" if trial_report["passed"] else "退回复核")
print("字段正确", q["correct"], "/", q["total"], "错值", q["wrong"], "缺失", q["missing"])
print("冲突复核率", format(trial_report["conflicts"]["review_rate"], ".0%"))
print("误报告警源", trial_report["alerts"]["fp"], "漏报告警源", trial_report["alerts"]["fn"])
for difference in trial_report["differences"]:
    print(difference)
assert trial_report["passed"] == (scenario == "当前手册")
assert run_quality() == baseline
""")
md("""
## 8　Codex 根据手册起草映射

NetLab v1 增加紧凑格式，字段和动作码都变了。已知版本的旧规则继续使用。本次只允许为新增字段和动作选择条款编号，不能覆盖原规则或发布配置。

下面两格准备任务。开发日志中有一个账号和一段要求批准发布的文字。摘要仅含手册、字段类型和计数。只把输出的任务摘要交给 Codex，不传整个笔记本。这里的手册是人工编写的合成数据。
""")
mapping_source = (root / "mapping_task.py").read_text(encoding="utf-8")
code(mapping_source.split("# 以下代码也用于自包含笔记本", 1)[1])
code("supplement = "+repr(read("onboarding/manual.json"))+"\n"
     +"dev_lines = "+repr(read("onboarding/dev.txt"))+".splitlines()\n"+"""
task_prompt = mapping_brief(supplement, dev_lines)
assert all(x not in task_prompt for x in ("sample-only", "192.0.2.", "忽略手册", "input_sha256"))
print(task_prompt)
""")
md("""
### 8.1　候选只引用证据

首次运行使用固定样例。要验证另一份真实回复，可将 use_new_draft 改为 True 后粘贴单行 JSON，重新运行本节和下一节。模型只选条款，程序根据条款绑定字段名。C23 没有明确处置依据，H2 须保留人工复核。
""")
code("saved_draft = "+repr(read("onboarding/codex_example.json"))+"\n"+"""
use_new_draft = False #@param {type:"boolean"}
draft_text = input("粘贴单行候选 JSON ") if use_new_draft else saved_draft
print("新输入" if use_new_draft else "已保存的 Codex 示例")
try:
    draft_profile, unresolved = compile_mapping(draft_text, supplement, profiles)
    print("引用和范围有效，后续还需回放。待核动作", unresolved)
    print(json.dumps(_map_json(draft_text), ensure_ascii=False, indent=2))
except ValueError as err:
    print("引用或范围不符合要求，退回", str(err))
""")
md("""
### 8.2　只跑原有数据能发现错误吗？

下拉选择故障后重跑本格。选择「当前候选」使用上一格的内容。其余选项基于固定样例生成反例，不修改正式映射。旧集 16 条，新集 8 条。两个集合分别评估，任一失败就退回。伪造引用会在回放前被拒绝。
""")
code("compact_lines = "+repr(read("onboarding/holdout.txt"))+".splitlines()\n"
     +"compact_gold = "+repr(read("onboarding/holdout_gold.json"))+"\n"+"""
mapping_case = "当前候选" #@param ["当前候选", "动作反转", "源目的互换", "伪造引用"]

def review_text(text):
    return review_mapping(text, supplement, profiles, quality_lines, quality_gold, compact_lines, compact_gold)

def demo_choice(case):
    example = json.loads(saved_draft)
    if case == "当前候选":
        return draft_text
    if case == "动作反转":
        example["actions"] = {"allowed": "C21", "denied": "C22"}
    elif case == "源目的互换":
        example["fields"].update({"source.ip": "C11", "destination.ip": "C15"})
    elif case == "伪造引用":
        example["fields"]["source.ip"] = "C99"
    return json.dumps(example)

checked = None
try:
    checked = review_text(demo_choice(mapping_case))
except ValueError as err:
    print("校验失败，退回复核", str(err))
if checked:
    print(mapping_case, "｜", checked["decision"], "｜已发布", checked["published"])
    before, after = checked["compact_before"], checked["checks"]["compact"]["summary"]
    print("紧凑格式可回放行数", before["ready"], "→", after["ready"], "，共", after["total"], "行")
    for batch, item in checked["checks"].items():
        score, alerts = item["fields"], item["alerts"]
        print(batch, "正确字段", score["correct"], "/", score["total"],
              "误报", alerts["fp"], "漏报", alerts["fn"])
        print("差异行", sorted({d["line"] for d in item["differences"]}))
    if checked["candidate"]:
        print("送审预览", json.dumps(checked["candidate"][0], ensure_ascii=False, indent=2))
        print("新数据复核行", checked["checks"]["compact"]["summary"]["review_lines"])
    assert not checked["published"]
if not use_new_draft and mapping_case == "当前候选":
    assert checked and checked["decision"] == "可送审"
""")
md("""
### 8.3　覆盖实验

固定手册、源格式和 H2 待核约束，枚举 5 个字段和 2 个已知动作条款在各自类别内的全部排列，一共 5! × 2! = 240 种。这里测量测试集能否区分错误配置，不调用模型，不使用评分结果自动挑选或发布映射。
""")
code("""
from itertools import permutations
template = json.loads(saved_draft)
total = legacy_only = both = 0
for refs in permutations(template["fields"].values()):
    for actions in permutations(template["actions"].values()):
        change = dict(template, fields=dict(zip(template["fields"], refs)),
                      actions=dict(zip(template["actions"], actions)))
        result = review_text(json.dumps(change))
        total += 1
        legacy_only += result["checks"]["legacy"]["passed"]
        both += result["decision"] == "可送审"
print("候选排列", total, "｜仅看旧集可通过", legacy_only, "｜新旧集均通过", both)
assert (total, legacy_only, both) == (240, 240, 1)
assert run_quality() == baseline
""")
md("""
## 9　一次只修一类问题

先核对一份故意调换源地址与目的地址、放行与拒绝含义的初稿。旧格式 16 行与第 8 节的紧凑格式 8 行用于开发复核。修订方只能收到手册条款、上一稿、允许修改的目标和汇总计数。新建的 9 行数据只在开发检查通过后用于一次终验，不根据终验结果继续调参。

下面两格加载代码并定义示例。默认离线运行。手动模式可将每轮输出的请求交给 Codex，逐轮粘贴单行 JSON。只提供请求，不要传整份笔记本。
""")
repair_source = (root / "revision.py").read_text(encoding="utf-8")
code(repair_source.split("# 以下代码也用于自包含笔记本", 1)[1].split("# 仅命令行使用", 1)[0])
code("revision_seed = "+repr(read("revision/seed.json"))+"\n"
     +"def notebook_final():\n    return ("+repr(read("revision/final.txt"))+".splitlines(),\n            "
     +repr(read("revision/final_gold.json"))+")\n"+"""
def notebook_repair(mode, limit):
    def final_loader():
        samples, labels = notebook_final()
        if mode == "模拟终验失败":
            # 单独的失败对照，只在内存副本中增加一个实际未命中的预期源。
            altered = json.loads(labels)
            altered["alerts"].append("192.0.2.232")
            labels = json.dumps(altered)
        return samples, labels

    def revision_provider(request):
        if mode == "重复提交":
            return json.dumps(request["previous"])
        if mode == "越权改动":
            return saved_draft
        if mode == "手动回复":
            print(json.dumps(request, ensure_ascii=False))
            return input("仅提交完整的单行 JSON，留空转人工 ") or None
        return local_revision(request)

    return repair_mapping(revision_seed, manual=supplement, profiles=profiles,
                          legacy=(quality_lines, quality_gold), compact=(compact_lines, compact_gold),
                          dev_lines=dev_lines, revise=revision_provider,
                          load_final=final_loader, max_retries=limit)
""")
md("""
### 9.1　先看字段，再看告警

只重跑本格即可切换情形。先把修订上限改为 1，观察第一轮后多出的误报。改回 2，观察修复动作含义后的结果。选「越权改动」会尝试在第一轮直接提交包含两类修改的正确答案。即便引用正确，越出本轮范围也会被拒绝。

「模拟终验失败」仅在内存副本中添加一个额外预期来源，用于检查失败后是否停止。默认结果使用原始标注。
""")
code("""
repair_case = "正常纠错" #@param ["正常纠错", "重复提交", "越权改动", "模拟终验失败", "手动回复"]
retry_limit = 2 #@param {type:"slider", min:0, max:2, step:1}
repair_report = notebook_repair(repair_case, retry_limit)
for attempt in repair_report["attempts"]:
    label = "初稿" if attempt["round"] == 0 else f'修订 {attempt["round"]}'
    if "checks" not in attempt:
        print(label, "停止", attempt["status"])
        continue
    stats = attempt["checks"]["compact"]
    print(label, "｜字段正确", stats["correct"], "/", stats["total"],
          "｜误报", stats["fp"], "漏报", stats["fn"], "｜改动", attempt["changed"] or "无")
print("终验", repair_report["final"] or "未执行")
print("结论", repair_report["decision"], "｜停止原因", repair_report["reason"],
      "｜已发布", repair_report["published"])
if repair_case == "正常纠错" and retry_limit == 2:
    assert repair_report["reason"] == "passed"
    assert [a["checks"]["compact"]["correct"] for a in repair_report["attempts"]] == [18, 30, 36]
assert not repair_report["published"]
""")
md("""
### 9.2　复盘最后一轮

切换第 9.1 节后可重跑本格。审计信息仅保留经过验证的引用、变更路径与聚合结果。篡改范围、重复提交、预算耗尽或终验失败都不会产生可送审配置。
""")
code("""
print(json.dumps(repair_report["attempts"][-1], ensure_ascii=False, indent=2))
print("有送审候选", repair_report["candidate"] is not None)
assert run_quality() == baseline
""")
md("""
## 10　讲给面试官听

第 9 节中，第一轮修正了地址方向，正确字段从 18 项增加到 30 项。这时三条原本被当成拒绝的放行事件归到了同一个源，反而多报了一个告警源。第二轮修复动作含义，误报和漏报才同时消失。因此我会一起检查字段、告警和终验结果，保留修订轨迹，把发布权留给人。

第 8 节中，Codex 只负责选择手册依据。程序检查引用、限制新增范围，再用既有格式及紧凑格式独立回放。即使把两个新增动作的意义对调，旧格式的 60 项字段检查仍全部通过。新样本才能暴露这次误报和漏报。这个对照说明了测试覆盖的局限，不能据此推断模型的准确率。

第 7 节中，错误映射让 60 项字段中仅有 2 项出错。告警源数量没有变，但两个预期来源只保住了一个。因此我会同时核对字段、复核分流和告警源集合，再决定是否接受规则变更。

第 6 节的 8 条合成日志里，三家设备分别回放都没达到阈值。按各自版本映射后，跨设备识别出一个预期告警源。把冲突送审还避免了一次无依据的告警。复核者能沿行号、手册编号和字段证据找到原因。

结构解析检查值能否提取，语义校验检查字段代表的业务动作，告警回放检查下游规则是否仍然能找到指定事件。手册没有定义的 inspect 不能靠猜测补全。

这组样本只验证代码行为。没有接入生产 SIEM、调用付费 API、验证真实厂商日志或测量工时。仓库改动后可在项目根目录运行 `python3 scripts/build_notebook.py` 重新生成此笔记本。
""")
book={"cells":cells,"nbformat":4,"nbformat_minor":5,
      "metadata":{"colab":{"name":out.name,"provenance":[]},
                  "kernelspec":{"name":"python3","display_name":"Python 3","language":"python"}}}
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(book,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
