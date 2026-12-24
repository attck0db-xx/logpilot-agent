"""Studio 的判定必须来自原有引擎，上传数据不得进入标注、提示文本或终验集。"""
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import studio
from scripts.build_studio import build


class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = studio.bootstrap(offline=True)

    def test_three_outcomes(self):
        b = self.data["batch"]
        self.assertEqual(b["summary"], self.data["baseline"]["summary"])
        self.assertEqual((b["parsed"], b["summary"]["ready"]), (15, 10))
        self.assertEqual(b["summary"]["review_lines"], [11, 12, 13, 14])
        self.assertEqual(b["summary"]["error_lines"], [15, 16])
        self.assertEqual(b["rows"][11]["evidence"]["destination.port"],
                         {"fields.dst_port": "443", "fields.dpt": "80"})
        self.assertNotIn("destination.port", b["rows"][11]["ecs"])

    def test_wrong_alert_sources_despite_same_count(self):
        trial = self.data["trials"]["inverted"]
        self.assertEqual(trial["fields"]["correct"], 58)
        self.assertEqual(trial["alerts"]["fn"], ["192.0.2.31"])
        self.assertEqual(trial["alerts"]["fp"], ["192.0.2.41"])
        self.assertEqual(len(trial["summary"]["alert_sources"]), 2)

    def test_silent_conflict_is_a_failure(self):
        t = self.data["trials"]["port"]
        self.assertEqual(t["fields"]["accuracy"], 1)
        self.assertFalse(t["passed"])
        self.assertEqual(t["differences"][0]["line"], 12)
        self.assertEqual(t["conflicts"]["reviewed_lines"], [11])
        self.assertEqual(t["evidence"]["12"]["ecs"]["destination.port"], 443)
        self.assertEqual(t["differences"][1]["actual"], 443)

    def test_dropped_alias_does_not_reduce_denominator(self):
        t = self.data["trials"]["alias"]
        self.assertEqual(t["fields"]["missing"], 1)
        self.assertEqual(t["fields"]["total"], 60)
        self.assertFalse(t["passed"])

    def test_csv_and_mixed_presets(self):
        csv = self.data["batches"]["flow"]
        self.assertEqual(csv["summary"]["ready"], 2)
        self.assertEqual(csv["rows"][1]["ecs"]["destination.port"], 443)
        self.assertEqual(self.data["batches"]["mixed"]["parsed"], 6)

    def test_custom_log_separate_from_gold_and_model(self):
        result = studio.analyze('\ufeff{"comment":"PRIVATE_TEXT"}\r\n\r\nx=1\r\n')
        self.assertEqual([r["line_no"] for r in result["rows"]], [1, 2, 3])
        self.assertFalse(result["rows"][1]["parsed"])
        self.assertNotIn("accuracy", result)
        self.assertNotIn("PRIVATE_TEXT", studio.bootstrap()["brief"])

    def test_input_boundaries(self):
        self.assertEqual(studio.analyze("a=1\n"*200)["parsed"], 200)
        for text in (None, [], "", "x=1\n"*201, "文"*22000, "\udc00"):
            with self.subTest(text_type=type(text)):
                self.assertFalse(studio.respond({"action": "analyze", "text": text})["ok"])
        self.assertFalse(studio.respond({"action": "publish"})["ok"])

    def test_invalid_drafts_not_executed(self):
        for text in ("bad JSON", "[]"*5000, '{"vendor":"NetLab","call":"publish"}'):
            self.assertFalse(studio.respond({"action": "review", "text": text})["ok"])
            result = studio.dispatch({"action": "repair", "text": text})
            self.assertEqual(result["reason"], "invalid_draft")
            self.assertIsNone(result["candidate"])

    def test_bounded_repair_and_final_isolation(self):
        request = dict(action="repair", text=self.data["drafts"]["seed"], limit=1)
        with patch.object(studio, "dataset", wraps=studio.dataset) as load:
            out = studio.dispatch(request)
            self.assertEqual(out["reason"], "retry_limit")
            self.assertIsNone(out["final"])
            self.assertNotIn(("revision/final",), [c.args for c in load.call_args_list])
            result = studio.dispatch({**request, "limit": 2})
            self.assertEqual([c.args for c in load.call_args_list].count(("revision/final",)), 1)
            self.assertTrue(result["final"]["passed"])
            self.assertFalse(result["published"])
            self.assertFalse(studio.respond({**request, "limit": 3})["ok"])

    def test_offline_replays_match_live(self):
        for key, draft in self.data["drafts"].items():
            self.assertEqual(studio.dispatch(dict(action="review", text=draft)), self.data["reviews"][key])
            for n in range(3):
                self.assertEqual(studio.dispatch(dict(action="repair", text=draft, limit=n)),
                                 self.data["runs"][key][n])

    def test_standalone_build(self):
        with TemporaryDirectory() as path:
            build(Path(path))
            html = Path(path, "LogPilot_Studio.html").read_text(encoding="utf-8")
            self.assertIn('"mode":"offline"', html)
            self.assertNotIn("<script src=", html)
            # 一个全新的 Python 进程，工作目录中没有仓库文件，外部包不可见。
            program = """
import json
with open("LogPilot_Studio.ipynb", encoding="utf-8") as file:
    nb = json.load(file)
exec("".join(nb["cells"][1]["source"]))
assert _lp.bootstrap()["initial"]["final"]["passed"]
assert "logpilot.studio" in _lp.page("colab")
"""
            subprocess.run([sys.executable, "-I", "-S", "-c", program], cwd=path, check=True,
                           capture_output=True, timeout=30)


class WebService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = studio.server(0)
        cls.thread = Thread(target=cls.app.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.app.shutdown()
        cls.app.server_close()
        cls.thread.join(timeout=5)

    def send(self, path="/api", body=b"{}", **headers):
        conn = HTTPConnection(*self.app.server_address, timeout=5)
        try:
            conn.request("GET" if body is None else "POST", path, body=body,
                         headers={"Content-Type": "application/json", **headers})
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_loopback_and_no_files(self):
        self.assertEqual(self.app.server_address[0], "127.0.0.1")
        self.assertEqual(self.send("/", None)[0], 200)
        self.assertEqual(self.send("/examples/quality_gold.json", None)[0], 404)

    def test_reject_cross_site_and_form_post(self):
        self.assertEqual(self.send(Origin="https://example.org")[0], 403)
        self.assertEqual(self.send(Host="example.org")[0], 403)
        self.assertEqual(self.send(**{"Content-Type": "text/plain"})[0], 415)

    def test_invalid_requests(self):
        self.assertEqual(self.send(body=b"{")[0], 400)
        self.assertEqual(self.send(body=b'{"action":0,"action":1}')[0], 400)
        self.assertEqual(self.send(**{"Content-Length": str(studio.MAX_BODY+1)})[0], 413)

    def test_parse_endpoint(self):
        code, body = self.send(body=b'{"action":"analyze","text":"a=1"}')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["data"]["rows"][0]["fields"], {"a":"1"})


if __name__ == "__main__":
    unittest.main()
