"""单行结构提取。保留厂商原值，不推断 ECS 动作。"""
import csv
import json
import math
import re
from datetime import datetime


_KEY = re.compile(r'[\w.-]+=')
_PAIR = re.compile(r"""([\w.-]+)=(?:"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)'|([^\s"']+))(?=\s|$)""")
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_LEGACY = re.compile(
    r"(?:<(?P<pri>[0-9]{1,3})>)?(?P<timestamp>[A-Z][a-z]{2} +[0-9]{1,2} "
    r"[0-9]{2}:[0-9]{2}:[0-9]{2}) (?P<hostname>\S+) (?P<body>.+)"
)
# 允许前导数字，但排除纯数字。裸程序名后须有冒号和空白，避免截断地址与 URL。
_TAG = re.compile(
    r"(?P<app_name>[0-9]*[A-Za-z_][\w./-]*)(?:\[(?P<procid>[0-9]+)\]:[ \t]?|:[ \t](?=\s*\S))",
    re.ASCII,
)
_MODERN = re.compile(
    r"<(?P<pri>[0-9]{1,3})>(?P<version>1) (?P<timestamp>\S+) "
    r"(?P<hostname>\S+) (?P<app_name>\S+) (?P<procid>\S+) (?P<msgid>\S+) "
    r"(?P<tail>.+)"
)
# 结构化数据可包含空格、转义右括号以及相邻的多个元素。
_SD = re.compile(r'\[[^ ="\]\s]+(?: [^ ="\]\s]+="(?:\\.|[^"\\\]])*")*\]')


def _syslog(text, kind):
    modern = kind == "rfc5424"
    match = (_MODERN if modern else _LEGACY).fullmatch(text)
    if not match:
        raise ValueError("Syslog 头部不完整或版本不支持")
    header = match.groupdict()
    if header["pri"] is not None and int(header["pri"]) > 191:
        raise ValueError("PRI 超出 0–191")
    stamp = header["timestamp"]
    if not modern:
        month, day, clock = stamp.split()
        # 仅借闰年校验月日，不向记录补入年份或时区。
        datetime.fromisoformat(f"2000-{_MONTHS.index(month)+1:02}-{int(day):02}T{clock}")
        body = header.pop("body")
        tag = _TAG.match(body)
        if tag:
            header.update(tag.groupdict())
            body = body[tag.end():]
        return header, body

    if stamp != "-":
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:[0-5]\d)", stamp):
            raise ValueError("RFC 5424 时间格式无效或缺时区")
        datetime.fromisoformat(stamp)
    tail = header.pop("tail")
    end = 1 if tail.startswith("-") else 0
    if not end:
        while element := _SD.match(tail, end):
            end = element.end()
    if not end or tail[end:end+1] not in ("", " "):
        raise ValueError("结构化数据无效")
    header["structured_data"] = tail[:end]
    return header, tail[end+1:]


def _kv(text):
    fields = {}
    pos = 0
    while pos < len(text):
        pair = _PAIR.match(text, pos)
        if not pair:
            raise ValueError(f"第 {pos+1} 列键值对不完整或引号异常")
        key, double, single, plain = pair.groups()
        if key in fields:
            raise ValueError(f"重复字段 {key}")
        if plain is not None:
            fields[key] = plain
        else:
            quoted = double if double is not None else single
            fields[key] = re.sub(r"""\\(["'\\])""", r"\1", quoted)
        pos = pair.end()
        while pos < len(text) and text[pos].isspace():
            pos += 1
    return fields


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("JSON 中有重复键")
    return obj


def _finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("JSON 数值非有限")
    return number


def _csv(text, header):
    values = next(csv.reader([text], strict=True))
    names = list(header) if header is not None else [
        f"column_{i}" for i in range(1, len(values)+1)]
    if len(names) != len(values):
        raise ValueError(f"表头有 {len(names)} 列，数据有 {len(values)} 列")
    if any(not name.strip() for name in names) or len(set(names)) != len(names):
        raise ValueError("CSV 表头为空或重复")
    return dict(zip(names, values))


def _detect(text, nested=False):
    if text.startswith("{") or (not nested and text.startswith("[")):
        return "json"
    if _KEY.match(text):
        return "kv"
    if nested:
        return "text"
    if re.match(r"<[0-9]+>[0-9]", text):
        return "rfc5424"
    if text.startswith("<") or text.split(" ", 1)[0] in _MONTHS:
        return "rfc3164"
    return "csv" if "," in text else "unknown"


def parse_record(line, line_no=1, csv_header=None, *, mode="auto"):
    """按行自动识别或强制解析 CSV。csv_header 只指定列名，不切换模式。"""
    if mode not in ("auto", "csv"):
        raise ValueError("mode 只支持 auto 或 csv")
    raw = line.rstrip("\r\n")
    text = raw.strip()
    kind = _detect(text) if mode == "auto" else "csv"
    result = dict(line_no=line_no, raw=raw, format=kind, status="error",
                  header={}, body=raw, body_format=None, fields={}, error=None, warning=None)
    try:
        if not text:
            raise ValueError("空行")
        if kind == "unknown":
            raise ValueError("未知格式")
        if kind in ("rfc3164", "rfc5424"):
            header, body = _syslog(raw.lstrip(), kind)
            result.update(header=header, body=body)
            text = body.lstrip("\ufeff").strip()
            kind = _detect(text, nested=True)
        result["body_format"] = kind
        if kind == "json":
            fields = json.loads(text, object_pairs_hook=_unique,
                                parse_constant=_finite, parse_float=_finite)
            if not isinstance(fields, dict):
                raise ValueError("需要 JSON 对象")
            json.dumps(fields, ensure_ascii=False).encode("utf-8")
        elif kind == "kv":
            fields = _kv(text)
            # 仅顶层单个未加引号的键值对可能同时是 CSV，保留原有 KV 优先级。
            if (result["format"] == "kv" and len(fields) == 1 and "," in text
                    and '"' not in text and "'" not in text):
                result["warning"] = "单个 KV 值含逗号，可能是 CSV。请核对来源，必要时指定 --format csv"
        elif kind == "csv":
            fields = _csv(raw, csv_header)
            if mode == "auto" and csv_header is None and not re.search(r'(?:^|,)"', raw):
                result["warning"] = "仅凭逗号识别为 CSV，也可能是普通文本，请人工复核"
        else:
            fields = {"message": result["body"]}
        result.update(status="ok", fields=fields)
    except (ValueError, csv.Error, RecursionError) as exc:
        result["error"] = str(exc)
    return result


def parse_records(lines, csv_header=None, *, mode="auto"):
    """按同一模式处理整批输入，空行也占一个行号。"""
    return [parse_record(line, i, csv_header, mode=mode) for i, line in enumerate(lines, 1)]
