"""离线评估合成网络日志。标注只参与评分，候选只影响当次回放。"""
from ecs_mapping import load_profiles, normalize_records
from log_formats import parse_records
from logpilot import network_summary, unique_keys

# 以下代码也用于自包含笔记本
import hashlib
import json
from datetime import datetime
from ipaddress import ip_address


_COLUMNS = ["@timestamp", "source.ip", "destination.ip", "destination.port", "event.action", "event.type"]
_REASONS = {"review": ("conflict", "missing", "unknown_action"), "error": ("invalid", "parse_error")}


def _validate_ready(values):
    if not isinstance(values, list) or len(values) != len(_COLUMNS):
        raise ValueError("标注字段数不符")
    stamp, src, dst, port, action, kinds = values
    if (not all(isinstance(s, str) and s.strip() for s in (stamp, src, dst, action))
            or datetime.fromisoformat(stamp).tzinfo is None
            or any(str(ip_address(ip)) != ip for ip in (src, dst))
            or type(port) is not int or not 0 <= port <= 65535
            or kinds not in (["denied"], ["allowed"])):
        raise ValueError("标注字段类型或值无效")


def _load_gold(lines, text):
    gold = json.loads(text, object_pairs_hook=unique_keys)
    if (not isinstance(gold, dict) or set(gold) != {"input_sha256", "alerts", "columns", "rows"}
            or gold["columns"] != _COLUMNS):
        raise ValueError("标注结构不符")
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    if gold["input_sha256"] != digest:
        raise ValueError("评估集与标注不匹配，请检查样本内容和顺序")
    labels, alerts = gold["rows"], gold["alerts"]
    if not isinstance(labels, list) or not labels or len(labels) != len(lines):
        raise ValueError("评估集行数不符")
    if (not isinstance(alerts, list)
            or any(not isinstance(a, str) or str(ip_address(a)) != a for a in alerts)
            or len(alerts) != len(set(alerts))):
        raise ValueError("预期告警源标注无效")
    for n, label in enumerate(labels, 1):
        if (not isinstance(label, dict) or len(label) != 2
                or type(label.get("line")) is not int or label["line"] != n):
            raise ValueError(f"第 {n} 行标注缺失、重复或乱序")
        if "ready" in label:
            _validate_ready(label["ready"])
            continue
        status = "review" if "review" in label else "error"
        pair = label.get(status)
        if (not isinstance(pair, list) or len(pair) != 2 or pair[0] not in _REASONS[status]
                or pair[1] not in [*_COLUMNS, "raw"]):
            raise ValueError(f"第 {n} 行标注原因无效")
    if not any("ready" in label for label in labels):
        raise ValueError("至少需要一条可回放标注")
    return gold


def _rate(count, total):
    return round(count / total, 6) if total else None


def _field_counts(results):
    total = len(results)
    correct, missing = results.count("correct"), results.count("missing")
    return {"total": total, "correct": correct, "wrong": results.count("wrong"),
            "missing": missing, "accuracy": _rate(correct, total), "missing_rate": _rate(missing, total)}


def _compare_sources(expected, actual):
    truth, predicted = set(expected), set(actual)
    hits = truth & predicted
    return {"tp": sorted(hits), "fp": sorted(predicted - truth), "fn": sorted(truth - predicted),
            "precision": _rate(len(hits), len(predicted)), "recall": _rate(len(hits), len(truth))}


def evaluate_quality(lines, profiles, gold_text, candidate_text=None):
    """输入为不带换行符的字符串列表。候选按已知厂商版本整项替换，仅在内存有效。"""
    active = profiles.copy()
    if candidate_text is not None:
        try:
            overrides = load_profiles(candidate_text)
        except RecursionError:
            raise ValueError("候选 JSON 嵌套过深") from None
        if overrides.keys() - active.keys():
            raise ValueError("候选包含未收录的厂商版本")
        active.update(overrides)
    parsed = parse_records(lines)
    rows = normalize_records(parsed, active)
    summary = network_summary(rows)
    gold = _load_gold(lines, gold_text)
    if candidate_text is not None:
        covered = {(r["ecs"]["observer.vendor"], r["ecs"]["observer.version"])
                   for r, label in zip(rows, gold["rows"], strict=True)
                   if "ready" in label and "observer.vendor" in r["ecs"] and "observer.version" in r["ecs"]}
        if overrides.keys() - covered:
            raise ValueError("评估集未覆盖候选厂商版本")
    scores = {key: [] for key in _COLUMNS}
    differences = []
    conflicts, caught = [], []
    for row, label in zip(rows, gold["rows"], strict=True):
        n = label["line"]
        if row["line_no"] != n or row["raw"] != lines[n-1]:
            raise ValueError(f"第 {n} 行输出和原始记录不对应")
        status = next(k for k in label if k != "line")
        expected_issues = [] if status == "ready" else [label[status]]
        issues = [[i["code"], i["field"]] for i in row["issues"]]
        if row["status"] != status or issues != expected_issues:
            differences.append({"line": n, "field": "disposition",
                                "expected": [status, expected_issues], "actual": [row["status"], issues]})
        if status != "ready":
            code, field = label[status]
            if code == "conflict":
                conflicts.append(n)
                if row["status"] == "review" and [code, field] in issues and field not in row["ecs"]:
                    caught.append(n)
            if code in ("conflict", "missing", "invalid") and field in row["ecs"]:
                differences.append({"line": n, "field": field, "reason": "unexpected_value"})
            if code == "unknown_action" and row["ecs"].get("event.type") != []:
                differences.append({"line": n, "field": "event.type", "reason": "unverified_type"})
            continue
        # 由标注确定分母。预测为待核或解析失败也不能逃过字段检查。
        for key, expected in zip(_COLUMNS, label["ready"], strict=True):
            value = row["ecs"].get(key)
            if value is None or value == "" or value == []:
                outcome = "missing"
            elif type(value) is type(expected) and value == expected:
                outcome = "correct"
            else:
                outcome = "wrong"
            scores[key].append(outcome)
            if outcome != "correct":
                differences.append({"line": n, "field": key, "reason": outcome,
                                    "expected": expected, "actual": value})

    alerts = _compare_sources(gold["alerts"], summary["alert_sources"])
    ok = not differences and not alerts["fp"] and not alerts["fn"]
    return {"passed": ok, "parsed": sum(r["status"] == "ok" for r in parsed),
            "summary": summary, "fields": _field_counts([s for col in scores.values() for s in col]),
            "by_field": {k: _field_counts(v) for k, v in scores.items()},
            "conflicts": {"expected_lines": conflicts, "reviewed_lines": caught,
                          "review_rate": _rate(len(caught), len(conflicts))},
            "alerts": alerts, "differences": differences}
