"""V0.2.1 回归用例。仅使用合成日志。"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from log_formats import parse_record, parse_records

ROOT = Path(__file__).resolve().parents[1]
HEADER = ["device", "user", "group"]
VPN = ["device=VPN,alice,ops", '"device=VPN",alice,ops']
EXPECTED = {"device": "device=VPN", "user": "alice", "group": "ops"}
PREFIX = "<34>Oct  7 09:12:00 lab-linux "


class FormatAmbiguity(unittest.TestCase):
    def test_explicit_csv_preserves_raw_and_ignores_kv_prefix(self):
        rows = parse_records(VPN, HEADER, mode="csv")
        self.assertEqual([r["raw"] for r in rows], VPN)
        self.assertEqual([r["line_no"] for r in rows], [1, 2])
        for row in rows:
            self.assertEqual(row["format"], "csv")
            self.assertEqual(row["body_format"], "csv")
            self.assertEqual(row["fields"], EXPECTED)
            self.assertEqual(row["status"], "ok")
            self.assertIsNone(row["warning"])

    def test_explicit_csv_without_header(self):
        for line in VPN:
            row = parse_record(line, mode="csv")
            self.assertEqual(row["fields"], {"column_1": "device=VPN",
                                             "column_2": "alice", "column_3": "ops"})
        self.assertEqual(parse_record("a=1", mode="csv")["fields"], {"column_1": "a=1"})

    def test_csv_errors_do_not_fall_back_or_stop_batch(self):
        rows = parse_records(["device=VPN,alice", "", 'VPN,"alice,ops', VPN[0]],
                             HEADER, mode="csv")
        self.assertEqual([r["status"] for r in rows], ["error", "error", "error", "ok"])
        self.assertTrue(all(r["format"] == "csv" for r in rows))
        self.assertEqual([r["line_no"] for r in rows if r["error"]], [1, 2, 3])
        self.assertEqual(rows[-1]["fields"], EXPECTED)

    def test_auto_keeps_kv_and_warns_even_with_csv_header(self):
        for header in (None, HEADER):
            row = parse_record(VPN[0], csv_header=header)
            self.assertEqual(row["format"], "kv")
            self.assertEqual(row["fields"], {"device": "VPN,alice,ops"})
            self.assertIn("CSV", row["warning"])
            self.assertIsNone(row["error"])
        self.assertEqual(parse_record(VPN[1], csv_header=HEADER)["fields"], EXPECTED)

    def test_commas_inside_kv_values(self):
        for line, fields in [
            ("group=dev,ops action=allow", {"group": "dev,ops", "action": "allow"}),
            ('note="hello, world"', {"note": "hello, world"}),
            ("msg='a,b' tags=x,y", {"msg": "a,b", "tags": "x,y"}),
        ]:
            with self.subTest(line=line):
                row = parse_record(line, csv_header=HEADER)
                self.assertEqual(row["format"], "kv")
                self.assertEqual(row["fields"], fields)
                self.assertIsNone(row["warning"])

    def test_plain_text_with_comma_is_flagged_for_review(self):
        text = "service started, waiting"
        row = parse_record(text, mode="auto")
        self.assertEqual(row["format"], "csv")
        self.assertEqual(row["raw"], text)
        self.assertEqual(row["status"], "ok")
        self.assertIsNone(row["error"])
        self.assertIn("CSV", row["warning"])
        self.assertIsNone(parse_record(text, mode="csv")["warning"])

    def test_warning_is_per_record_and_not_for_syslog_body(self):
        rows = parse_records(["a,b", '{"x":"a,b"}', PREFIX + "audit: group=dev,ops",
                              PREFIX + "service started, waiting", 'VPN,"a,b"', "unknown"])
        self.assertEqual([bool(row["warning"]) for row in rows],
                         [True, False, False, False, False, False])
        self.assertEqual(rows[2]["fields"], {"group": "dev,ops"})
        self.assertEqual(rows[3]["fields"], {"message": "service started, waiting"})
        self.assertEqual(rows[-1]["status"], "error")

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_record(VPN[0], mode="cvs")

    def test_cli_auto_and_explicit_csv(self):
        for args in [[], ["--format", "auto"], ["--format", "csv"]]:
            with self.subTest(args=args):
                run = subprocess.run(
                    [sys.executable, "-m", "logpilot", "parse-auto", "examples/ambiguous.csv",
                     "--csv-header", ",".join(HEADER), *args],
                    cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                first, second = json.loads(run.stdout)
                self.assertEqual(second["fields"], EXPECTED)
                if args == ["--format", "csv"]:
                    self.assertEqual(first["fields"], EXPECTED)
                    self.assertIsNone(first["warning"])
                else:
                    self.assertEqual(first["format"], "kv")
                    self.assertTrue(first["warning"])


class LegacyTag(unittest.TestCase):
    def check_untagged(self, body):
        row = parse_record(PREFIX + body)
        self.assertEqual(row["status"], "ok")
        self.assertNotIn("app_name", row["header"])
        self.assertEqual(row["body"], body)
        self.assertEqual(row["fields"], {"message": body})

    def test_ipv6_is_not_a_tag(self):
        for body in ("2001:db8::1 connected", "fe80::abcd%eth0", "::1", "[2001:db8::1]:443"):
            with self.subTest(body=body):
                self.check_untagged(body)

    def test_url_is_not_a_tag(self):
        for body in ("https://lab.example/a?x=1", "http://[2001:db8::1]:80/", "file:///tmp/demo"):
            with self.subTest(body=body):
                self.check_untagged(body)

    def test_uncertain_prefix_is_preserved(self):
        for body in ("user:alice", "12:34:56 event", "label:", "app[bad]: text", "123: value"):
            with self.subTest(body=body):
                self.check_untagged(body)

    def test_normal_tags_and_nested_formats(self):
        for tag, app, pid, body, fields in [
            ("sshd[42]: ", "sshd", "42", "session opened", {"message": "session opened"}),
            ("sshd[42]:", "sshd", "42", "user=alice", {"user": "alice"}),
            ("audit: ", "audit", None, "user=bob", {"user": "bob"}),
            ("app: ", "app", None, '{"x":1}', {"x": 1}),
            ("kernel: ", "kernel", None, "link up", {"message": "link up"}),
        ]:
            with self.subTest(tag=tag, body=body):
                row = parse_record(PREFIX + tag + body)
                self.assertEqual(row["header"]["app_name"], app)
                self.assertEqual(row["header"]["procid"], pid)
                self.assertEqual(row["body"], body)
                self.assertEqual(row["fields"], fields)


class DigitPrefixedTag(unittest.TestCase):
    def check_record(self, tag, body, app, pid, kind, fields):
        row = parse_record(PREFIX + tag + body)
        self.assertEqual(row["format"], "rfc3164")
        self.assertEqual(row["status"], "ok")
        self.assertEqual(row["header"].get("app_name"), app)
        self.assertEqual(row["header"]["procid"], pid)
        self.assertEqual(row["body"], body)
        self.assertEqual(row["body_format"], kind)
        self.assertEqual(row["fields"], fields)

    def test_kv_with_pid(self):
        self.check_record("3proxy[42]: ", "user=alice action=deny", "3proxy", "42",
                          "kv", {"user": "alice", "action": "deny"})

    def test_kv_without_pid(self):
        self.check_record("3proxy: ", "user=alice action=deny", "3proxy", None,
                          "kv", {"user": "alice", "action": "deny"})

    def test_json_with_pid(self):
        self.check_record("7agent[8]: ", '{"user":"bob","action":"allow"}', "7agent", "8",
                          "json", {"user": "bob", "action": "allow"})

    def test_duplicate_key_keeps_header_and_line_number(self):
        row = parse_record(PREFIX + "3proxy[42]: user=alice user=bob", line_no=4)
        self.assertEqual(row["status"], "error")
        self.assertEqual(row["error"], "重复字段 user")
        self.assertEqual(row["line_no"], 4)
        self.assertEqual(row["header"]["app_name"], "3proxy")
        self.assertEqual(row["header"]["procid"], "42")
        self.assertEqual(row["body_format"], "kv")
        self.assertEqual(row["body"], "user=alice user=bob")
        self.assertEqual(row["fields"], {})
