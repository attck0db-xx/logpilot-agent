"""以已标注的网络事件验证字段计分、复核和告警源集合。"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ecs_mapping import load_profiles
from quality import _compare_sources, evaluate_quality

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples"
LINES = (DATA / "quality.txt").read_text(encoding="utf-8").splitlines()
GOLD = (DATA / "quality_gold.json").read_text(encoding="utf-8")
INVERTED = (DATA / "quality_inverted.json").read_text(encoding="utf-8")
PROFILES = load_profiles((DATA / "vendor_profiles.json").read_text(encoding="utf-8"))


def score(candidate=None):
    return evaluate_quality(LINES, PROFILES, GOLD, candidate)


def change_fields(vendor, version, field, names):
    rule = copy.deepcopy(PROFILES[vendor, version])
    rule["fields"][field] = names
    return json.dumps([rule])


class Quality(unittest.TestCase):
    def test_baseline(self):
        result = score()
        self.assertTrue(result["passed"])
        self.assertEqual(result["parsed"], 15)
        self.assertEqual(result["summary"]["total"], 16)
        self.assertEqual(result["summary"]["ready"], 10)
        self.assertEqual(result["summary"]["review_lines"], [11, 12, 13, 14])
        self.assertEqual(result["summary"]["error_lines"], [15, 16])
        self.assertEqual(result["fields"], {"total": 60, "correct": 60, "missing": 0,
                                           "wrong": 0, "accuracy": 1.0, "missing_rate": 0.0})
        self.assertEqual(result["conflicts"]["reviewed_lines"], [11, 12])
        self.assertEqual(result["alerts"]["tp"], ["192.0.2.31", "192.0.2.51"])
        self.assertEqual(result["differences"], [])

    def test_same_count_hides_swapped_sources(self):
        result = score(INVERTED)
        self.assertFalse(result["passed"])
        self.assertEqual(result["summary"]["ready"], 10)
        self.assertEqual(len(result["summary"]["alert_sources"]), 2)
        self.assertEqual(result["alerts"], {"tp": ["192.0.2.51"], "fp": ["192.0.2.41"],
                                           "fn": ["192.0.2.31"], "precision": 0.5, "recall": 0.5})
        self.assertEqual(result["fields"]["correct"], 58)
        self.assertEqual(result["by_field"]["event.type"]["wrong"], 2)
        self.assertEqual(result["by_field"]["event.action"]["accuracy"], 1.0)
        self.assertEqual([(d["line"], d["field"]) for d in result["differences"]],
                         [(3, "event.type"), (6, "event.type")])

    def test_missing_alias_keeps_denominator(self):
        result = score(change_fields("NetLab", "v1", "source.ip", ["source_ip"]))
        self.assertEqual(result["summary"]["ready"], 9)
        self.assertEqual(result["fields"]["total"], 60)
        self.assertEqual(result["fields"]["missing"], 1)
        self.assertEqual(result["by_field"]["source.ip"]["missing_rate"], 0.1)
        self.assertEqual(result["fields"]["wrong"], 0)
        self.assertFalse(result["passed"])

    def test_unknown_action_is_missing_even_when_type_is_empty_array(self):
        rule = copy.deepcopy(PROFILES["NetLab", "v1"])
        del rule["actions"]["DROP"]
        result = score(json.dumps([rule]))
        self.assertEqual(result["by_field"]["event.type"]["missing"], 1)
        self.assertIn(3, result["summary"]["review_lines"])

    def test_lost_conflict_alone_blocks_pass(self):
        result = score(change_fields("FlowLab", "v3", "destination.port", ["dst_port"]))
        self.assertEqual(result["fields"]["accuracy"], 1.0)
        self.assertEqual(result["conflicts"]["review_rate"], 0.5)
        self.assertEqual(result["conflicts"]["reviewed_lines"], [11])
        self.assertEqual(result["alerts"]["precision"], 1.0)
        self.assertEqual({d["line"] for d in result["differences"]}, {12})
        self.assertFalse(result["passed"])

    def test_no_prediction_and_no_reference(self):
        self.assertIsNone(_compare_sources(["192.0.2.1"], [])["precision"])
        self.assertIsNone(_compare_sources([], ["192.0.2.1"])["recall"])
        self.assertEqual(_compare_sources(["192.0.2.1"], [])["recall"], 0.0)
        self.assertEqual(_compare_sources([], ["192.0.2.1"])["precision"], 0.0)

    def test_candidate_does_not_change_baseline(self):
        before = copy.deepcopy(PROFILES)
        original = score()
        score(INVERTED)
        self.assertEqual(PROFILES, before)
        self.assertEqual(score(), original)

    def test_candidate_cannot_add_unseen_profile(self):
        with self.assertRaises(ValueError):
            score(INVERTED.replace("NetLab", "NoLab"))
        with self.assertRaises(ValueError):
            score(INVERTED.replace('"srcip"', '"dstip"'))

    def test_wrong_expected_sources_are_not_ignored(self):
        labels = json.loads(GOLD)
        labels["alerts"] = ["192.0.2.51"]
        report = evaluate_quality(LINES, PROFILES, json.dumps(labels))
        self.assertEqual(report["differences"], [])
        self.assertEqual(report["alerts"]["fp"], ["192.0.2.31"])
        self.assertFalse(report["passed"])

    def test_wrong_input_order_or_length_is_rejected(self):
        for sample in [LINES[::-1], LINES[1:], LINES + [LINES[0]]]:
            with self.assertRaises(ValueError):
                evaluate_quality(sample, PROFILES, GOLD)

    def test_malformed_labels_are_rejected(self):
        for bad in [GOLD.replace('"line": 1,', '"line": 2,'),
                    GOLD.replace('"line": 1,', '"line": 1, "line": 1,'),
                    GOLD.replace('"line": 1,', '"line": true,'),
                    GOLD.replace('443, "block"', 'true, "block"'),
                    GOLD.replace('"conflict"', '"extra"'),
                    GOLD.replace('"destination.port"', '"extra"'),
                    GOLD.replace('["192.0.2.31", "192.0.2.51"]', '["192.0.2.31", "192.0.2.31"]')]:
            with self.assertRaises(ValueError):
                evaluate_quality(LINES, PROFILES, bad)

    def test_cli_codes(self):
        def run(*args):
            return subprocess.run([sys.executable, "-m", "logpilot", "evaluate", *args],
                                  cwd=ROOT, capture_output=True, text=True)
        good = run()
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertEqual(json.loads(good.stdout), score())
        bad = run("--candidate", str(DATA / "quality_inverted.json"))
        self.assertEqual(bad.returncode, 1, bad.stderr)
        self.assertEqual(json.loads(bad.stdout), score(INVERTED))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "invalid.json"
            path.write_text("[]", encoding="utf-8")
            self.assertEqual(run("--candidate", str(path)).returncode, 2)
            path.write_text("[" * 3000 + "]" * 3000, encoding="utf-8")
            self.assertEqual(run("--candidate", str(path)).returncode, 2)
