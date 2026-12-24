"""合成网络事件，验证映射、证据和告警之间的关系。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ecs_mapping import load_profiles, map_network, normalize_records
from log_formats import parse_record, parse_records
from logpilot import alert_sources, network_summary

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples"
CONFIG = (DATA / "vendor_profiles.json").read_text(encoding="utf-8")
PROFILES = load_profiles(CONFIG)
LINES = (DATA / "vendors.txt").read_text(encoding="utf-8").splitlines()
EXPECTED = json.loads((DATA / "vendor_expected.json").read_text(encoding="utf-8"))
FLOW = {"vendor": "FlowLab", "ver": "v3", "ts": "2026-12-24T09:00:00+08:00",
        "src": "192.0.2.11", "dst": "198.51.100.8", "dpt": "443", "action": "block"}


def flow(**overrides):
    return map_network(parse_record(json.dumps({**FLOW, **overrides})), PROFILES)


class Mapping(unittest.TestCase):
    def test_gold_and_raw(self):
        rows = normalize_records(parse_records(LINES), PROFILES)
        self.assertEqual([r["raw"] for r in rows], LINES)
        for status in ("ready", "review", "error"):
            self.assertEqual([r["line_no"] for r in rows if r["status"] == status], EXPECTED[status])
        self.assertEqual([r["ecs"].get("source.ip") for r in rows], EXPECTED["sources"])
        self.assertEqual([r["ecs"]["event.type"] for r in rows],
                         [[t] if t else [] for t in EXPECTED["types"]])
        self.assertEqual([r["ecs"]["event.action"] for r in rows[:3]], ["block", "DROP", "reject"])
        self.assertEqual([r["ref"] for r in rows[:3]], ["F-05", "N-01", "E-01"])
        self.assertEqual(rows[0]["evidence"]["@timestamp"],
                         {"header.timestamp": "2026-12-24T09:00:00+08:00"})

    def test_normalized_event_round_trip(self):
        for row in normalize_records(parse_records(LINES[:6]), PROFILES):
            result = map_network(parse_record(json.dumps(row["ecs"])), PROFILES)
            self.assertEqual(result["status"], "ready")
            self.assertEqual(result["ecs"], row["ecs"])

    def test_equal_after_conversion(self):
        row = flow(src="2001:db8::1", src_ip="2001:0db8:0:0:0:0:0:1",
                   dst_ip=FLOW["dst"], dpt="00443", dst_port=443)
        self.assertEqual(row["status"], "ready")
        self.assertEqual(row["ecs"]["source.ip"], "2001:db8::1")
        self.assertEqual(row["ecs"]["destination.port"], 443)
        self.assertEqual(len(row["evidence"]["destination.port"]), 2)
        self.assertEqual(row["ecs"]["@timestamp"], "2026-12-24T01:00:00+00:00")

    def test_conflicting_aliases_never_overwrite(self):
        for new, target in [({"src_ip": "192.0.2.99"}, "source.ip"),
                            ({"destination.ip": "198.51.100.9"}, "destination.ip"),
                            ({"dst_port": 80}, "destination.port"),
                            ({"event.action": "allow"}, "event.action")]:
            with self.subTest(target=target):
                row = flow(**new)
                self.assertEqual(row["status"], "review")
                self.assertEqual(row["issues"][0]["code"], "conflict")
                self.assertNotIn(target, row["ecs"])
                self.assertEqual(len(row["evidence"][target]), 2)

    def test_conflicting_source_order(self):
        for line in (LINES[6], LINES[6].replace("src=192.0.2.21 src_ip=192.0.2.99",
                                                "src_ip=192.0.2.99 src=192.0.2.21")):
            row = map_network(parse_record(line), PROFILES)
            self.assertEqual(row["evidence"]["source.ip"],
                             {"fields.src": "192.0.2.21", "fields.src_ip": "192.0.2.99"})
            self.assertNotIn("source.ip", row["ecs"])

    def test_wrong_firmware_or_action_is_not_guessed(self):
        for version, action in [("v1", "block"), ("v2", "deny"), ("v3", "inspect"), ("v3", "BLOCK")]:
            row = flow(ver=version, action=action)
            self.assertEqual(row["status"], "review")
            self.assertEqual(row["issues"][0]["code"], "unknown_action")
            self.assertEqual(row["ecs"]["event.action"], action)
            self.assertEqual(row["ecs"]["event.type"], [])

    def test_untrusted_classifications_cannot_override(self):
        row = flow(**{"event.type": ["allowed"], "event.category": ["process"]})
        self.assertEqual(row["status"], "review")
        self.assertEqual([i["field"] for i in row["issues"]], ["event.type", "event.category"])
        self.assertNotIn("event.type", row["ecs"])

    def test_profile_scope(self):
        for row in (flow(vendor="Other"), flow(ver="V3"), flow(ver="v9")):
            self.assertEqual(row["issues"][0]["code"], "unknown_profile")
            self.assertNotIn("source.ip", row["ecs"])
        wrong = flow(vendor="NetLab", ver="v1")
        self.assertEqual(wrong["status"], "review")
        self.assertNotIn("source.ip", wrong["ecs"])

    def test_explicit_vendor_matches_or_reviews(self):
        record = parse_record(LINES[0])
        self.assertEqual(map_network(record, PROFILES, vendor="FlowLab")["status"], "ready")
        row = map_network(record, PROFILES, vendor="EdgeLab")
        self.assertEqual(row["issues"][0]["field"], "observer.vendor")
        self.assertIsNone(row["ref"])

    def test_missing_fields(self):
        for k in FLOW:
            data = FLOW.copy()
            del data[k]
            row = map_network(parse_record(json.dumps(data)), PROFILES)
            self.assertEqual(row["status"], "review", k)
            self.assertEqual(row["issues"][0]["code"], "missing")

    def test_types_and_port_limits(self):
        for key, values in {
            "dpt": [-1, 65536, True, 443.0, "+80", "８０", "1e3", None],
            "src": [1, "300.0.0.1", "fe80::a%eth0", []],
            "ts": ["2026-01-01T00:00:00", "2026-01-32T00:00:00Z", "2026-01-01T00:00:00+01:60",
                   "0001-01-01T00:00:00+12:00"],
            "action": [False, {}, " "], "vendor": [[]], "ver": [3],
        }.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    self.assertEqual(flow(**{key: value})["status"], "error")
        for port in [0, "65535"]:
            self.assertEqual(flow(dpt=port)["ecs"]["destination.port"], int(port))
        self.assertNotIn("destination.port", flow(dst_port=False)["ecs"])

    def test_timestamp_sources(self):
        for stamp, status in [("2026-12-24T01:00:00Z", "ready"), ("2026-12-24T01:00:01Z", "review")]:
            row = map_network(parse_record(LINES[0] + " ts=" + stamp), PROFILES)
            self.assertEqual(row["status"], status)
            self.assertEqual("@timestamp" in row["ecs"], status == "ready")
        prefix = "<34>Oct  7 09:12:00 lab-linux 3proxy[42]: "
        body = LINES[0].split("FLOW - ")[1]
        row = map_network(parse_record(prefix + body), PROFILES)
        self.assertNotIn("@timestamp", row["ecs"])
        self.assertEqual(row["status"], "review")
        self.assertEqual(map_network(parse_record(prefix + body + " ts=" + FLOW["ts"]), PROFILES)
                         ["status"], "ready")

    def test_bad_line_then_recovery(self):
        rows = normalize_records(parse_records([LINES[1], LINES[0] + " action=allow", LINES[2]]), PROFILES)
        self.assertEqual([r["status"] for r in rows], ["ready", "error", "ready"])
        self.assertEqual(rows[1]["issues"][0]["code"], "parse_error")
        self.assertEqual(network_summary(rows)["error_lines"], [2])

    def test_csv_and_ambiguity(self):
        values = ",".join(FLOW.values())
        record = parse_record(values, csv_header=list(FLOW), mode="csv")
        self.assertEqual(map_network(record, PROFILES)["status"], "ready")
        row = map_network(parse_record("service started, waiting"), PROFILES)
        self.assertEqual(row["status"], "review")
        self.assertEqual(row["issues"][0]["code"], "ambiguous_format")


class NetworkReplay(unittest.TestCase):
    def test_cross_vendor_alert_at_60_seconds(self):
        rows = normalize_records(parse_records(LINES), PROFILES)
        self.assertEqual(network_summary(rows)["alert_sources"], EXPECTED["alerts"])
        for vendor in ("FlowLab", "NetLab", "EdgeLab"):
            single = [r for r in rows if r["ecs"]["observer.vendor"] == vendor]
            self.assertEqual(network_summary(single)["alert_sources"], [])
        later = LINES.copy()
        later[2] = later[2].replace("01:01:00", "01:01:01")
        self.assertEqual(network_summary(normalize_records(parse_records(later), PROFILES))["alert_sources"], [])

    def test_review_cannot_create_extra_alert(self):
        rows = normalize_records(parse_records(LINES), PROFILES)
        trusted = [r["ecs"] for r in rows if r["status"] == "ready"]
        naive = {**rows[6]["ecs"], "source.ip": rows[6]["evidence"]["source.ip"]["fields.src"]}
        self.assertEqual(alert_sources(trusted + [naive]), ["192.0.2.11", "192.0.2.21"])
        self.assertEqual(network_summary(rows)["alert_sources"], ["192.0.2.11"])
        # 即使冲突发生在告警规则未直接使用的端口上，整条记录也须隔离。
        altered = LINES.copy()
        altered[6] = altered[6].replace("src_ip=192.0.2.99", "dst_port=80")
        self.assertEqual(network_summary(normalize_records(parse_records(altered), PROFILES))
                         ["alert_sources"], ["192.0.2.11"])

    def test_original_firewall_with_explicit_vendor(self):
        src = (DATA / "firewall.syslog").read_text(encoding="utf-8").splitlines()
        summary = network_summary(normalize_records(parse_records(src), PROFILES, vendor="FlowLab"))
        self.assertEqual(summary, {"total": 10, "ready": 9, "error_lines": [],
                                   "review_lines": [10], "alert_sources": ["192.0.2.11", "192.0.2.21"]})

    def test_cli(self):
        def run(path, *args):
            return subprocess.run([sys.executable, "-m", "logpilot", "normalize", str(path), *args],
                                  cwd=ROOT, capture_output=True, text=True)
        full = run(DATA / "vendors.txt")
        self.assertEqual(full.returncode, 0, full.stderr)
        result = json.loads(full.stdout)
        self.assertEqual(result["summary"]["review_lines"], [7, 8])
        self.assertEqual(json.loads(run(DATA / "vendors.txt", "--summary").stdout), result["summary"])
        self.assertEqual(result["records"][6]["issues"][0]["code"], "conflict")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.txt"
            self.assertEqual(run(path).returncode, 2)
            path.write_text('bad line\n' + LINES[0], encoding="utf-8-sig")
            bad = run(path, "--summary")
            self.assertEqual(bad.returncode, 1)
            self.assertEqual(json.loads(bad.stdout)["error_lines"], [1])


class ProfileValidation(unittest.TestCase):
    def test_manual_and_action_tables(self):
        manual = json.loads((DATA / "manual.json").read_text(encoding="utf-8"))
        for version in ("v1", "v2"):
            profile = PROFILES["FlowLab", version]
            refs = profile["ref"].split("/")
            expected = {doc["action"]: doc["type"] for key, doc in manual.items()
                        if key in refs and version in doc.get("versions", [])}
            self.assertEqual(profile["actions"], expected)
        for key, deny, allow in [(("FlowLab", "v3"), "block", "allow"),
                                 (("NetLab", "v1"), "DROP", "PASS"),
                                 (("EdgeLab", "v1"), "reject", "permit")]:
            self.assertEqual(PROFILES[key]["actions"], {deny: "denied", allow: "allowed"})

    def test_invalid_profiles_rejected(self):
        row = json.loads(CONFIG)[0]
        fields = row["fields"]
        for config in [[], [row, row], [{**row, "ref": ""}], [{**row, "actions": {"deny": "allowed!"}}],
                       [{**row, "fields": {**fields, "source.ip": ["dst"]}}],
                       [{**row, "fields": {**fields, "event.action": ["event.type"]}}],
                       [{**row, "fields": {**fields, "unsupported": ["x"]}}]]:
            with self.assertRaises(ValueError):
                load_profiles(json.dumps(config))
        with self.assertRaisesRegex(ValueError, "重复键"):
            load_profiles(CONFIG.replace('"deny":', '"deny":"allowed","deny":'))
