"""将 parse_records 的输出按虚构设备手册归一化。无网络、无代码求值。"""
import json
import re
from datetime import datetime, timezone
from ipaddress import ip_address


_REQUIRED = ("@timestamp", "source.ip", "destination.ip", "destination.port", "event.action")
_CONTEXT = {"vendor": "observer.vendor", "ver": "observer.version"}
_RESERVED = {*_CONTEXT, *_CONTEXT.values(), "event.type", "event.category", *_REQUIRED}


def _unique_profile_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("映射表含重复键")
    return obj


def _label(value):
    return isinstance(value, str) and bool(value) and value == value.strip()


def load_profiles(text):
    """加载本地审核过的声明式映射。禁止重复版本、跨字段重用别名和未知目标。"""
    rows = json.loads(text, object_pairs_hook=_unique_profile_keys)
    if not isinstance(rows, list) or not rows:
        raise ValueError("需要非空映射列表")
    profiles = {}
    for n, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or set(row) != {"vendor", "version", "ref", "fields", "actions"}
                or not all(_label(row[k]) for k in ("vendor", "version", "ref"))):
            raise ValueError(f"第 {n} 项缺少厂商、版本或手册引用，或含未知配置")
        key = row["vendor"], row["version"]
        fields, actions = row["fields"], row["actions"]
        if key in profiles or not isinstance(fields, dict) or set(fields) != set(_REQUIRED):
            raise ValueError(f"第 {n} 项厂商版本重复或目标字段不符")
        used = _RESERVED.copy()
        for names in fields.values():
            if not isinstance(names, list) or not names:
                raise ValueError(f"第 {n} 项需要非空别名列表")
            for name in names:
                if not _label(name) or name in used:
                    raise ValueError(f"第 {n} 项别名无效、重复或占用保留字段")
                used.add(name)
        if (not isinstance(actions, dict) or not actions
                or any(not _label(k) or v not in ("allowed", "denied") for k, v in actions.items())):
            raise ValueError(f"第 {n} 项动作表无效")
        profiles[key] = row
    return profiles


def _network_value(target, value):
    """先类型转换，再比较同一目标的多个候选值。"""
    if target == "destination.port":
        if type(value) is int and 0 <= value <= 65535:
            return value
        if isinstance(value, str) and re.fullmatch(r"[0-9]{1,5}", value) and int(value) <= 65535:
            return int(value)
        raise ValueError("端口无效")
    if not _label(value):
        raise ValueError("需要非空字符串")
    if target in ("source.ip", "destination.ip"):
        if "%" in value:
            raise ValueError("不支持带作用域的 IP")
        return str(ip_address(value))
    if target == "@timestamp":
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                            r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])", value):
            raise ValueError("需要带时区的完整时间")
        return datetime.fromisoformat(value).astimezone(timezone.utc).isoformat()
    return value


def map_network(record, profiles, *, vendor=None):
    """逐条保留原文和字段证据。仅 ready 记录可用于回放。"""
    fields = record["fields"]
    evidence, issues, ecs = {}, [], {}
    result = {"line_no": record["line_no"], "raw": record["raw"], "format": record["format"],
              "status": "ready", "ref": None, "ecs": ecs, "evidence": evidence, "issues": issues}

    def flag(code, field, detail, *, error=False):
        issues.append({"code": code, "field": field, "detail": detail})
        if error or result["status"] == "ready":
            result["status"] = "error" if error else "review"

    if record["status"] != "ok":
        flag("parse_error", "raw", record["error"], error=True)
        return result
    if record.get("warning"):
        flag("ambiguous_format", "raw", record["warning"])

    def resolve(target, aliases, extra=None):
        # 正文中已有的扁平 ECS 同名字段也要参与冲突检查。
        inputs = {f"fields.{k}": fields[k] for k in (*aliases, target) if k in fields}
        if extra:
            inputs.update(extra)
        evidence[target] = inputs
        if not inputs:
            flag("missing", target, "缺少必需字段")
            return
        values = set()
        for name, value in inputs.items():
            try:
                values.add(_network_value(target, value))
            except (ValueError, OverflowError):
                flag("invalid", target, f"{name} 的类型或取值无效", error=True)
                return
        if len(values) != 1:
            flag("conflict", target, "候选值不一致，保留证据，不选取任一值")
            return
        ecs[target] = values.pop()

    resolve("observer.vendor", ["vendor"], {"input.vendor": vendor} if vendor is not None else None)
    resolve("observer.version", ["ver"])
    if not all(k in ecs for k in _CONTEXT.values()):
        return result
    profile = profiles.get((ecs["observer.vendor"], ecs["observer.version"]))
    if profile is None:
        flag("unknown_profile", "observer.version", "未收录该厂商和版本组合")
        return result
    result["ref"] = profile["ref"]
    stamp = record["header"].get("timestamp")
    # 传统 Syslog 头缺年份与时区，只能用手册指定的完整正文时间。
    header_time = ({"header.timestamp": stamp}
                   if record["format"] == "rfc5424" and stamp != "-" else None)
    for target in _REQUIRED:
        resolve(target, profile["fields"][target], header_time if target == "@timestamp" else None)

    ecs["event.category"] = ["network"]
    action = ecs.get("event.action")
    meaning = profile["actions"].get(action)
    ecs["event.type"] = [meaning] if meaning else []
    if action is not None and meaning is None:
        flag("unknown_action", "event.action", "手册没有该动作，保留原值待核")
    for target in ("event.type", "event.category"):
        if target in fields and fields[target] != ecs[target]:
            evidence[target] = {"fields." + target: fields[target], "profile": ecs[target]}
            flag("conflict", target, "输入分类与手册不一致")
            ecs.pop(target)
    return result


def normalize_records(records, profiles, *, vendor=None):
    return [map_network(record, profiles, vendor=vendor) for record in records]
