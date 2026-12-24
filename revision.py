"""限制候选修订次数，将开发反馈、终验和发布权限分开。"""
from mapping_task import (_clauses, _map_json, _require_compact_samples,
                          compile_mapping, review_mapping)
from quality import evaluate_quality
from log_formats import parse_records

# 以下代码也用于自包含笔记本
import json
from copy import deepcopy

MAX_RETRIES = 2


def _stats(check):
    """反馈只用计数，不带告警源、标注、差异值或行号。"""
    return {"passed": check["passed"], "correct": check["fields"]["correct"],
            "total": check["fields"]["total"], "fp": len(check["alerts"]["fp"]),
            "fn": len(check["alerts"]["fn"])}


def _targets(check):
    wrong = {diff["field"] for diff in check["differences"]}
    fields = sorted(wrong & {"@timestamp", "source.ip", "destination.ip",
                             "destination.port", "event.action"})
    if fields:
        return ["fields." + field for field in fields]
    if "event.type" in wrong:
        return ["actions.allowed", "actions.denied"]
    return []


def _changed(previous, current):
    if previous is None:
        return []
    return sorted(f"{section}.{key}" for section in ("fields", "actions")
                  for key, value in current[section].items() if previous[section][key] != value)


def local_revision(request):
    """离线演示只处理两种有明确手册依据的互换。其他情况停止。"""
    draft = deepcopy(request["previous"])
    descriptions = {item["id"]: item["text"] for item in request["clauses"]}
    pairs = [
        ("fields", "source.ip", "destination.ip", "发起连接", "接收方的 IP"),
        ("actions", "allowed", "denied", "准许", "阻止"),
    ]
    for section, a, b, clue_a, clue_b in pairs:
        if set(request["editable"]) != {f"{section}.{a}", f"{section}.{b}"}:
            continue
        ref_a, ref_b = draft[section][a], draft[section][b]
        text_a, text_b = descriptions[ref_a], descriptions[ref_b]
        if (clue_b in text_a and clue_a not in text_a
                and clue_a in text_b and clue_b not in text_b):
            draft[section][a], draft[section][b] = ref_b, ref_a
            return json.dumps(draft)
    return None


def _final_check(load_final, seen_lines, manual, profiles, candidate):
    """只在修订结束后调用。任何终验错误都不得回流给修订方。"""
    lines, gold = load_final()
    if not lines or set(lines).intersection(seen_lines) or len(set(lines)) != len(lines):
        raise ValueError("终验输入为空、重复或与其他数据重叠")
    _require_compact_samples(parse_records(lines), manual)
    report = evaluate_quality(lines, profiles, gold, json.dumps(candidate))
    return _stats(report)


def repair_mapping(initial, *, manual, profiles, legacy, compact, dev_lines, load_final,
                   revise=local_revision, max_retries=MAX_RETRIES, audit=None):
    """每轮重验完整候选。revise 只接收允许公开的请求副本，返回 JSON 字符串或 None。"""
    if type(max_retries) is not int or not 0 <= max_retries <= MAX_RETRIES:
        raise ValueError("修订次数只允许 0 至 2")
    attempts, seen = [], set()
    previous, editable, final = None, [], None

    def emit(event):
        if audit is not None:
            audit(deepcopy(event))

    def finish(reason, candidate=None):
        decision = "可送审" if reason == "passed" else "转人工"
        outcome = {"decision": decision, "reason": reason, "published": False, "final": final}
        emit({"event": "finish", **outcome})
        return {**outcome, "attempts": attempts, "candidate": candidate}

    def record(step):
        attempts.append(step)
        emit({"event": "attempt", **step})

    emit({"event": "start", "max_retries": max_retries})
    text = initial
    for number in range(max_retries + 1):
        step = {"round": number, "draft": None, "changed": []}
        try:
            if not isinstance(text, str):
                raise ValueError("需要 JSON 文本")
            compile_mapping(text, manual, profiles)
            current = _map_json(text)
        except ValueError:
            # 不回显模型可能注入的任意文本。
            record({**step, "status": "invalid_draft"})
            return finish("invalid_draft")

        fingerprint = json.dumps(current, sort_keys=True)
        step.update(draft=current, changed=_changed(previous, current))
        if fingerprint in seen:
            record({**step, "status": "duplicate"})
            return finish("duplicate")
        seen.add(fingerprint)
        if set(step["changed"]) - set(editable):
            record({**step, "status": "out_of_scope"})
            return finish("out_of_scope")
        try:
            report = review_mapping(text, manual, profiles, *legacy, *compact)
        except ValueError:
            record({**step, "status": "evaluation_error"})
            return finish("evaluation_error")
        checks = report["checks"]
        stats = {name: _stats(check) for name, check in checks.items()}
        editable = _targets(checks["compact"])
        step.update(checks=stats, editable=editable,
                    status="validated" if report["candidate"] else "rejected")
        record(step)
        if not checks["legacy"]["passed"]:
            return finish("legacy_regression")
        if report["candidate"]:
            try:
                final = _final_check(load_final, set(dev_lines) | set(legacy[0]) | set(compact[0]),
                                     manual, profiles, report["candidate"])
            except (OSError, ValueError, RecursionError):
                return finish("final_unavailable")
            if not final["passed"]:
                return finish("final_failed")
            return finish("passed", report["candidate"])
        if number == max_retries:
            return finish("retry_limit")
        if not editable:
            return finish("no_evidence")
        previous = current
        request = {"round": number + 1, "previous": previous, "editable": editable,
                   "feedback": stats["compact"], "clauses": list(_clauses(manual).values())}
        try:
            text = revise(deepcopy(request))
        except (OSError, ValueError, EOFError, TimeoutError):
            return finish("provider_error")
        if text is None:
            return finish("no_evidence")


# 仅命令行使用
def run_repair_cli(root, args):
    import os
    import sys
    from contextlib import nullcontext
    from datetime import datetime, timezone
    from ecs_mapping import load_profiles
    from mapping_task import MAP_LIMIT

    source = root / "onboarding"
    validation = root / "revision"

    def read(path):
        return path.read_text(encoding="utf-8")

    def lines(path):
        return read(path).splitlines()

    def final_data():
        return lines(validation / "final.txt"), read(validation / "final_gold.json")

    def interactive(request):
        print(json.dumps(request, ensure_ascii=False), file=sys.stderr, flush=True)
        answer = sys.stdin.buffer.readline(MAP_LIMIT + 2)
        if not answer.strip():
            return None
        if len(answer.rstrip(b"\r\n")) > MAP_LIMIT:
            raise ValueError("修订内容太大")
        return answer.decode("utf-8").strip()

    with (args.file or (validation / "seed.json")).open("rb") as stream:
        raw = stream.read(MAP_LIMIT + 1)
    if len(raw) > MAP_LIMIT:
        raise ValueError("初稿超过 8192 字节")
    initial = raw.decode("utf-8")
    data = dict(manual=read(source / "manual.json"),
                profiles=load_profiles(read(root / "vendor_profiles.json")),
                dev_lines=lines(source / "dev.txt"),
                legacy=(lines(root / "quality.txt"), read(root / "quality_gold.json")),
                compact=(lines(source / "holdout.txt"), read(source / "holdout_gold.json")),
                load_final=final_data)
    # 审计文件逐行落盘，独占创建。未指定路径时，审计轨迹随结果返回。
    sink = nullcontext(None)
    if args.audit:
        fd = os.open(args.audit, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        sink = os.fdopen(fd, "w", encoding="utf-8")
    with sink as output:
        def write_event(event):
            entry = {"time": datetime.now(timezone.utc).isoformat(),
                     "mode": "interactive" if args.interactive else "local", **event}
            output.write(json.dumps(entry, ensure_ascii=False) + "\n")
            output.flush()

        report = repair_mapping(initial, **data, max_retries=args.max_retries,
                                revise=interactive if args.interactive else local_revision,
                                audit=write_event if output is not None else None)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report["reason"] != "passed")
