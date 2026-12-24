import json
import subprocess
import sys
import unittest
from pathlib import Path

from log_formats import parse_record, parse_records

ROOT = Path(__file__).resolve().parents[1]
HEADER = ["device", "user", "group"]
PREFIX = "<134>1 2026-05-01T12:30:00+08:00 fw filter - FLOW "


class Formats(unittest.TestCase):
    def test_mixed(self):
        lines = (ROOT / "examples/mixed.txt").read_text().splitlines()
        rows = parse_records(lines, HEADER)
        self.assertEqual([r["format"] for r in rows],
                         ["json", "kv", "csv", "rfc3164", "rfc5424", "rfc3164"])
        self.assertTrue(all(r["status"] == "ok" for r in rows))
        self.assertEqual([r["raw"] for r in rows], lines)
        self.assertEqual(rows[0]["fields"]["Process.Name"], "示例.exe")
        self.assertEqual(rows[0]["fields"]["risk"], 3)
        self.assertEqual(rows[1]["fields"]["note"], "规则 A=1")
        self.assertEqual(rows[2]["fields"]["group"], "杭州,研发")
        self.assertEqual(rows[3]["header"]["procid"], "42")
        self.assertEqual(rows[3]["fields"], {"message": "session opened"})
        self.assertEqual(rows[4]["fields"]["status"], 403)
        self.assertEqual(rows[5]["fields"]["user"], "bob")

    def test_json_invalid(self):
        for value in ['{"a":1,"a":2}', '{"a":NaN}', '{"a":1e999}', '[1]', '{"a":1,}']:
            with self.subTest(value=value):
                self.assertEqual(parse_record(value)["status"], "error")

    def test_json_nested(self):
        data = {"a": {"b": [True, None]}, "c": ""}
        self.assertEqual(parse_record(json.dumps(data))["fields"], data)

    def test_kv_quotes(self):
        row = parse_record(r'  src.ip=::1 note="a \"b\", c" path=C:\temp  ')
        self.assertEqual(row["fields"], {"src.ip": "::1", "note": 'a "b", c', "path": r"C:\temp"})
        self.assertTrue(row["raw"].endswith("  "))

    def test_kv_errors(self):
        for value in ["a=x a=y", "a=x broken", 'a="unterminated', "a="]:
            self.assertTrue(parse_record(value)["error"])

    def test_csv(self):
        self.assertEqual(parse_record('a,,"b""c"')["fields"],
                         {"column_1": "a", "column_2": "", "column_3": 'b"c'})
        for names in [["a"], ["a", ""], ["a", "a"]]:
            self.assertTrue(parse_record("1,2", csv_header=names)["error"])
        self.assertTrue(parse_record('a,"b')['error'])

    def test_legacy_no_priority(self):
        row = parse_record('Feb 29 12:00:00 host app: {"x":1}')
        self.assertEqual(row["header"]["timestamp"], "Feb 29 12:00:00")
        self.assertEqual(row["body_format"], "json")
        self.assertEqual(row["fields"], {"x": 1})

    def test_structured_data(self):
        sd = r'[a name="x\] y"][b id="42"]'
        row = parse_record(PREFIX + sd + " action=block")
        self.assertEqual(row["header"]["structured_data"], sd)
        self.assertEqual(row["body"], "action=block")
        self.assertEqual(row["fields"], {"action": "block"})

    def test_syslog_invalid(self):
        for line in [PREFIX + '[bad', '<192>Oct  1 01:00:00 host test',
                     'Apr 31 10:00:00 host test', '<13>1 - host app - -']:
            self.assertTrue(parse_record(line)["error"])

    def test_plain_message(self):
        row = parse_record(PREFIX + "- [INFO] session started")
        self.assertEqual(row["fields"], {"message": "[INFO] session started"})

    def test_bad_body_keeps_header(self):
        row = parse_record(PREFIX + '- {"x":}')
        self.assertEqual(row["header"]["hostname"], "fw")
        self.assertEqual(row["body_format"], "json")
        self.assertTrue(row["error"])

    def test_batch_recovery(self):
        rows = parse_records(["", "unknown", "a=1\n"])
        self.assertEqual([r["line_no"] for r in rows], [1, 2, 3])
        self.assertEqual([r["status"] for r in rows], ["error", "error", "ok"])
        self.assertEqual(rows[2]["raw"], "a=1")

    def test_old_samples(self):
        rows = parse_records((ROOT / "examples/firewall.syslog").read_text().splitlines())
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(r["body_format"] == "kv" and not r["error"] for r in rows))
        self.assertEqual(rows[-1]["fields"]["action"], "inspect")

    def test_cli(self):
        for file, code in [("mixed", 0), ("invalid", 1)]:
            run = subprocess.run([sys.executable, "-m", "logpilot", "parse-auto",
                                  f"examples/{file}.txt", "--csv-header", ",".join(HEADER)],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, code, run.stderr)
            rows = json.loads(run.stdout)
            if code:
                self.assertEqual([r["line_no"] for r in rows if r["error"]], [1, 2, 3, 4, 5])
            else:
                self.assertEqual(rows[2]["fields"]["user"], "alice")
