"""验证修订范围、停止条件、审计和终验隔离。"""
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

from ecs_mapping import load_profiles
from revision import local_revision, repair_mapping

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
ON = EX / "onboarding"
REV = EX / "revision"


def read(path):
    return path.read_text(encoding="utf-8")


def dataset(directory, name):
    return read(directory / (name + ".txt")).splitlines(), read(directory / (name + "_gold.json"))


SEED = read(REV / "seed.json")
GOOD = read(ON / "codex_example.json")
FIXED_IP = json.loads(SEED)
FIXED_IP["fields"] = json.loads(GOOD)["fields"]
SECOND = json.dumps(FIXED_IP)
FINAL = dataset(REV, "final")
OPTIONS = dict(manual=read(ON / "manual.json"),
               profiles=load_profiles(read(EX / "vendor_profiles.json")),
               legacy=dataset(EX, "quality"), compact=dataset(ON, "holdout"),
               dev_lines=read(ON / "dev.txt").splitlines(), load_final=lambda: FINAL)


def run(initial=SEED, **options):
    return repair_mapping(initial, **{**OPTIONS, **options})


class Revision(unittest.TestCase):
    def test_two_targeted_changes(self):
        original = deepcopy(OPTIONS["profiles"])
        events = []
        result = run(audit=events.append)
        self.assertEqual(result["reason"], "passed")
        self.assertEqual(result["decision"], "可送审")
        self.assertFalse(result["published"])
        self.assertEqual(OPTIONS["profiles"], original)
        self.assertEqual([a["event"] for a in events], ["start", "attempt", "attempt", "attempt", "finish"])
        rounds = result["attempts"]
        self.assertEqual([a["draft"] for a in rounds], [json.loads(SEED), FIXED_IP, json.loads(GOOD)])
        self.assertEqual([a["changed"] for a in rounds], [
            [], ["fields.destination.ip", "fields.source.ip"], ["actions.allowed", "actions.denied"]])
        self.assertEqual([a["checks"]["legacy"]["correct"] for a in rounds], [60, 60, 60])
        self.assertEqual([(a["checks"]["compact"]["correct"], a["checks"]["compact"]["fp"],
                           a["checks"]["compact"]["fn"]) for a in rounds],
                         [(18, 0, 1), (30, 1, 1), (36, 0, 0)])
        self.assertEqual(result["final"], {"passed": True, "correct": 36, "total": 36, "fp": 0, "fn": 0})
        self.assertNotIn("H2", result["candidate"][0]["actions"])

    def test_clean_initial_skips_revision(self):
        provider, final = Mock(), Mock(return_value=FINAL)
        result = run(GOOD, revise=provider, load_final=final, max_retries=0)
        provider.assert_not_called()
        final.assert_called_once_with()
        self.assertEqual(result["reason"], "passed")
        self.assertEqual(len(result["attempts"]), 1)

    def test_retry_budget(self):
        for limit in (0, 1):
            final, provider = Mock(), Mock(side_effect=local_revision)
            result = run(max_retries=limit, revise=provider, load_final=final)
            self.assertEqual(result["reason"], "retry_limit")
            self.assertEqual(provider.call_count, limit)
            self.assertEqual(len(result["attempts"]), limit + 1)
            self.assertIsNone(result["candidate"])
            final.assert_not_called()
        for bad in (True, -1, 3, "2"):
            with self.assertRaises(ValueError):
                run(max_retries=bad)

    def test_reformatted_duplicate_stops(self):
        result = run(revise=lambda _: json.dumps(json.loads(SEED), sort_keys=True))
        self.assertEqual(result["reason"], "duplicate")
        self.assertIsNone(result["candidate"])
        self.assertIsNone(result["final"])

    def test_no_reverting_a_previous_round(self):
        result = run(revise=Mock(side_effect=[SECOND, SEED]))
        self.assertEqual(result["reason"], "duplicate")

    def test_cannot_skip_scope_even_with_correct_answer(self):
        result = run(revise=lambda _: GOOD)
        self.assertEqual(result["reason"], "out_of_scope")
        self.assertIsNone(result["final"])
        self.assertIsNone(result["candidate"])

    def test_invalid_draft_is_not_echoed(self):
        malicious = SEED.replace("C11", "DO_NOT_ECHO")
        for result in (run(malicious), run(revise=lambda _: malicious), run("not-json"),
                       run(revise=lambda _: SEED.replace("C23", "C21"))):
            self.assertEqual(result["reason"], "invalid_draft")
            self.assertIsNone(result["attempts"][-1]["draft"])
            self.assertNotIn("DO_NOT_ECHO", json.dumps(result))
            self.assertIsNone(result["candidate"])

    def test_provider_abstain_or_error(self):
        self.assertEqual(run(revise=lambda _: None)["reason"], "no_evidence")
        for exc in (EOFError(), TimeoutError(), ValueError()):
            self.assertEqual(run(revise=Mock(side_effect=exc))["reason"], "provider_error")

    def test_does_not_guess_without_manual_evidence(self):
        result = run(manual=OPTIONS["manual"].replace("发起连接一方", "未标注方向"))
        self.assertEqual(result["reason"], "no_evidence")

    def test_provider_sees_only_safe_context_and_cannot_mutate_audit(self):
        received = []

        def provider(request):
            received.append(deepcopy(request))
            output = local_revision(request)
            request["previous"]["vendor"] = "tampered"
            request["editable"].clear()
            return output

        result = run(revise=provider)
        self.assertEqual(result["reason"], "passed")
        self.assertEqual(len(received), 2)
        for req in received:
            self.assertEqual(set(req), {"round", "previous", "feedback", "editable", "clauses"})
            self.assertEqual(set(req["feedback"]), {"passed", "correct", "total", "fp", "fn"})
            text = json.dumps(req)
            for forbidden in ["192.0.2.", "198.51.100.", "2001:db8", "expected", "input_sha256",
                              "differences", "final", "holdout", "sample-only"]:
                self.assertNotIn(forbidden, text)
        self.assertNotIn("tampered", json.dumps(result))

    def test_bad_dev_data_cannot_reach_final(self):
        final = Mock()
        result = run(compact=(OPTIONS["compact"][0], "{}"), load_final=final)
        self.assertEqual(result["reason"], "evaluation_error")
        final.assert_not_called()

    def test_regression_stops_immediately(self):
        samples, gold = OPTIONS["legacy"]
        changed = json.loads(gold)
        changed["alerts"] = []
        revise, final = Mock(), Mock()
        result = run(legacy=(samples, json.dumps(changed)), revise=revise, load_final=final)
        self.assertEqual(result["reason"], "legacy_regression")
        revise.assert_not_called()
        final.assert_not_called()

    def test_final_failure_never_requests_more_revisions(self):
        # 仅在内存中构造一个失败对照，不修改正式标注。
        gold = json.loads(FINAL[1])
        gold["alerts"] = ["192.0.2.222"]
        final = Mock(return_value=(FINAL[0], json.dumps(gold)))
        revise = Mock(side_effect=local_revision)
        result = run(SECOND, revise=revise, load_final=final)
        final.assert_called_once_with()
        revise.assert_called_once()
        self.assertEqual(result["reason"], "final_failed")
        self.assertIsNone(result["candidate"])
        self.assertNotIn("192.0.2.222", json.dumps(result))
        self.assertFalse(result["published"])

    def test_final_overlap_or_invalid_labels(self):
        for invalid in (OPTIONS["compact"], OPTIONS["legacy"], (OPTIONS["dev_lines"], FINAL[1]),
                        (FINAL[0][::-1], FINAL[1]), (FINAL[0] + FINAL[0], FINAL[1]), ([], "{}")):
            result = run(GOOD, load_final=lambda: invalid)
            self.assertEqual(result["reason"], "final_unavailable")
            self.assertIsNone(result["candidate"])
        self.assertEqual(run(GOOD, load_final=Mock(side_effect=FileNotFoundError()))["reason"],
                         "final_unavailable")


class RevisionCLI(unittest.TestCase):
    @staticmethod
    def cli(*args, answers=""):
        return subprocess.run([sys.executable, "-m", "logpilot", "repair-map", *args],
                              input=answers, text=True, capture_output=True, cwd=ROOT)

    def test_local_and_limits(self):
        default = self.cli()
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertEqual(json.loads(default.stdout), run())
        self.assertEqual(self.cli("--max-retries", "1").returncode, 1)
        self.assertEqual(self.cli("--max-retries", "3").returncode, 2)
        self.assertEqual(self.cli(str(ON / "codex_example.json"), "--max-retries", "0").returncode, 0)

    def test_interactive_mode_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.jsonl"
            completed = self.cli("--interactive", "--audit", str(path), answers=SECOND + "\n" + GOOD)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(json.loads(completed.stdout), run())
            requests = [json.loads(r) for r in completed.stderr.splitlines()]
            self.assertEqual([r["round"] for r in requests], [1, 2])
            old = path.read_bytes()
            audit = [json.loads(row) for row in old.splitlines()]
            self.assertEqual(len(audit), 5)
            self.assertEqual(audit[0]["mode"], "interactive")
            self.assertEqual(audit[-1]["reason"], "passed")
            self.assertTrue(all(e["time"].endswith("+00:00") for e in audit))
            self.assertEqual(self.cli("--audit", str(path)).returncode, 2)
            self.assertEqual(path.read_bytes(), old)

    def test_interactive_empty_or_invalid_answer(self):
        for answer in ("", "\n", "x" * 9000, "not-json\n"):
            response = self.cli("--interactive", answers=answer)
            self.assertEqual(response.returncode, 1)
            self.assertIsNone(json.loads(response.stdout)["candidate"])
            self.assertNotIn("Traceback", response.stderr)
