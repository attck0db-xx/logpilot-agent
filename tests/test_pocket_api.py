"""No live providers. All network calls use synthetic inputs on loopback."""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import pocket_server as api
from scripts.build_pocket_ai import build


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get("Authorization"), None))
        self.send_response(self.server.status)
        if self.server.status == 302:
            self.send_header("Location", "/unexpected")
        self.end_headers()
        self.wfile.write(api.encode(self.server.catalog))

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.path, self.headers.get("Authorization"), body))
        status = self.server.status
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/unexpected")
        if status == 429 and self.server.retry is not None:
            self.send_header("Retry-After", self.server.retry)
        self.end_headers()
        if status == 429:
            self.wfile.write(api.encode({"error": self.server.answer}))
            return
        self.wfile.write(api.encode({"choices": [{"message": {"content": self.server.answer}}]}))


@contextmanager
def serving(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(3)


def provider():
    mock = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    mock.calls, mock.status, mock.answer = [], 200, "OK"
    mock.retry = None
    mock.catalog = {"data": [{"id": "synthetic-mini"}, {"id": "demo-1"}]}
    return mock


def config(url, **kwargs):
    return dict({"provider": "custom", "url": url, "token": "SYNTHETIC_TOKEN_ONLY", "model": "demo-1"}, **kwargs)


class Settings(unittest.TestCase):
    def test_presets(self):
        for name in ("qiniu", "qwen", "openai", "local"):
            base = api.PRESETS[name]
            self.assertEqual(api.profile(config(base, provider=name)).url, base+"/chat/completions")
        with self.assertRaises(api.Notice):
            api.profile(config("https://example.org/v1", provider="openai"))

    def test_url_normalization(self):
        for url in ("https://gateway.example.com", "https://gateway.example.com/v1/",
                    "https://gateway.example.com/v1/chat/completions/"):
            self.assertEqual(api.endpoint(url), "https://gateway.example.com/v1/chat/completions")
        self.assertEqual(api.endpoint("https://gateway.example.net/a/b"), "https://gateway.example.net/a/b/chat/completions")

    def test_reject_dangerous_urls(self):
        for url in ("http://example.org", "http://127.0.0.1.example.org", "https://a:b@example.org",
                    "https://example.org/?token=abc", "file:///a", "https://a/../b", "http://127.0.0.1:18765",
                    "https://x/a\\b", "https://x:99999", "https://x/v1/responses", "https://x/a#b"):
            with self.subTest(url=url), self.assertRaises(api.Notice):
                api.endpoint(url)

    def test_token_and_model(self):
        for args in ({"model": ""}, {"token": "Bearer example"}, {"token": "test\ninto"},
                     {"token": "", "provider": "qwen"}, {"other": "raw"}):
            with self.assertRaises(api.Notice):
                api.profile(config(api.PRESETS["qwen"], **args))
        self.assertNotIn("SYNTHETIC_TOKEN_ONLY", repr(api.profile(config(api.PRESETS["openai"]))))

    def test_bad_items_rejected_before_transport(self):
        valid = {"id": 11, "key": "src_ip", "kind": "IP"}
        bad = [[], [valid, valid], [{**valid, "key": "access_token"}], [{**valid, "key": "sessionID"}],
               [{**valid, "kind": "192.0.2.23"}], [{**valid, "value": "secret"}],
               [{**valid, "id": True}], [{**valid, "key": "addr=1.2.3.4"}]]
        with patch.object(api, "ask") as ask:
            for items in bad:
                with self.assertRaises(api.Notice):
                    api.review(None, items, ["source.ip"])
            ask.assert_not_called()

    def test_scope_and_expiration(self):
        pool = api.Sessions()
        key = pool.store("app", "demo")
        with self.assertRaises(api.Notice):
            pool.use("different", key)
        with patch("pocket_server.time.monotonic", return_value=10**15):
            pool.clean()
        self.assertFalse(pool.entries)
        with self.assertRaises(api.Notice):
            pool.use("app", key)

    def test_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp))
            with ZipFile(Path(tmp, "LogPilot_Pocket_AI.zip")) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(z.read("LogPilot_Pocket_AI.py"), Path(tmp,"LogPilot_Pocket_AI.py").read_bytes())
                self.assertIn("Chrome/gateway.js", z.namelist())
                manifest = json.loads(z.read("Chrome/manifest.json"))
                self.assertEqual(manifest["host_permissions"], ["http://127.0.0.1/*"])
                self.assertEqual(set(manifest["optional_host_permissions"]), {
                    "https://api.qnaigc.com/*","https://api.openai.com/*","https://dashscope.aliyuncs.com/*"})
                self.assertNotIn("content_scripts",manifest)
                self.assertIn("Chrome/connector.js",z.namelist())
                self.assertNotIn("SYNTHETIC_TOKEN_ONLY", z.read("LogPilot_Pocket_AI.py").decode())


class Relay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.provider = cls.enterClassContext(serving(provider()))
        cls.server = cls.enterClassContext(serving(api.server(0)))
        cls.url = "http://127.0.0.1:"+str(cls.provider.server_port)+"/v1"
        cls.origin = "http://"+cls.server.host

    def setUp(self):
        self.provider.calls.clear()
        self.provider.catalog = {"data": [{"id": "synthetic-mini"}, {"id": "demo-1"}]}
        self.provider.status = 200
        self.provider.answer = "OK"
        self.provider.retry = None
        self.items = [{"id": 3, "key": "srcip", "kind": "IP"}]

    def request(self, data, code=200, **headers):
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            conn.request("POST", "/api", api.encode(data), {"Origin": self.origin,
                         "Content-Type": "application/json", "X-Pocket": "1", **headers})
            response = conn.getresponse()
            self.assertEqual(response.status, code)
            raw = response.read()
            self.assertNotIn(b"SYNTHETIC_TOKEN_ONLY", raw)
            return json.loads(raw)
        finally:
            conn.close()

    def enable(self, **opts):
        r = self.request(dict(action="enable", profile=config(self.url, **opts)))
        self.assertTrue(r["ok"])
        self.assertFalse(self.provider.calls)
        return r["sid"]

    def test_host_origin_and_headers(self):
        self.request({}, 403, Origin="https://example.org")
        self.request({}, 403, Host="example.org")
        self.request({}, 415, **{"X-Pocket": "0"})
        self.request({}, 415, **{"Content-Type": "text/plain"})
        self.assertFalse(self.provider.calls)

    def test_credential_scoped_and_test_has_no_fields(self):
        sid = self.enable()
        self.assertTrue(self.request(dict(action="test", sid=sid))["ok"])
        path, auth, body = self.provider.calls[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(auth, "Bearer SYNTHETIC_TOKEN_ONLY")
        self.assertEqual(body["messages"], [{"role": "user", "content": "Reply with OK only."}])
        self.assertNotIn("TOKEN", str(body))
        self.assertFalse(self.request(dict(action="test", sid=sid, items=self.items))["ok"])
        self.assertEqual(len(self.provider.calls), 1)

    def test_unauthenticated_local(self):
        r = self.request(dict(action="test", profile=config(self.url, token="")))
        self.assertTrue(r["verified"])
        self.assertIsNone(self.provider.calls[0][1])

    def test_review_fields_only(self):
        sid = self.enable()
        self.provider.answer = '[{"id":3,"target":"source.ip"}]'
        answer = self.request(dict(action="review", sid=sid, items=self.items))
        self.assertEqual(answer["suggestions"], json.loads(self.provider.answer))
        self.assertEqual(json.loads(self.provider.calls[0][2]["messages"][1]["content"]), self.items)

    def test_guide_uses_only_explicitly_selected_metadata(self):
        sid = self.enable()
        for mode, word in (("map", "JSON"), ("detect", "误报排查")):
            self.provider.answer = [{"type": "reasoning", "text": "ignored"},
                                    {"type": "text", "text": "<think>hidden</think>核实源地址的采集位置"}]
            r = self.request(dict(action="guide", sid=sid, mode=mode, items=self.items))
            self.assertEqual(r["answer"], "核实源地址的采集位置")
            body = self.provider.calls[-1][2]
            self.assertIn(word, body["messages"][0]["content"])
            self.assertEqual(json.loads(body["messages"][1]["content"]), self.items)
            self.assertNotIn("SYNTHETIC_TOKEN_ONLY", str(body))

    def test_guide_rejects_freeform_prompts_and_field_values(self):
        base = dict(action="guide", sid=self.enable(), mode="map", items=self.items)
        for patch in ({"mode": "other"}, {"prompt": "user text"},
                      {"items": [dict(self.items[0], value="192.0.2.1")]}, {"items": []}):
            self.assertFalse(self.request({**base, **patch})["ok"])
        self.assertEqual(self.provider.calls, [])

    def test_guide_hides_unfinished_replies_and_differentiates_502(self):
        body = dict(action="guide", sid=self.enable(), mode="detect", items=self.items)
        for text in ("<think>unclosed", "SYNTHETIC_TOKEN_ONLY"):
            self.provider.answer = text
            self.assertFalse(self.request(body)["ok"])
        self.provider.status = 502
        self.assertIn("502", self.request(body)["error"])
        self.assertEqual(len(self.provider.calls), 3)

    def test_reject_invalid_model_data(self):
        sid = self.enable()
        for answer in ("oops", '[{"id":3,"target":"event.type"}]', '[{"id":0,"target":"source.ip"}]',
                       '[{"id":3,"target":"source.ip","cmd":"demo"}]', '[{"id":3,"id":4,"target":"source.ip"}]'):
            self.provider.answer = answer
            self.assertFalse(self.request(dict(action="review", sid=sid, items=self.items))["ok"])

    def test_no_redirect_or_error_body_leak(self):
        sid = self.enable()
        self.provider.answer = "SYNTHETIC_TOKEN_ONLY"
        for code in (302, 401, 403, 404, 429, 500):
            self.provider.status = code
            self.assertFalse(self.request(dict(action="test", sid=sid))["ok"])
        self.assertEqual(len(self.provider.calls), 6)

    def test_extension_session_isolated(self):
        ext = "chrome-extension://"+"e"*32
        result = self.request(dict(action="enable", profile=config(self.url)), Origin=ext)
        sid = result["sid"]
        self.assertFalse(self.request(dict(action="test", sid=sid))["ok"])
        self.assertTrue(self.request(dict(action="test", sid=sid), Origin=ext)["ok"])

    def test_429_categories_are_reduced_and_the_session_survives(self):
        sid = self.enable()
        self.provider.status = 429
        self.provider.retry = "13"
        for error, kind in [({"message": "UID rate limit reached for TPD (oversea) for UID"}, "TPD"),
                            ({"type": "RPM"}, "RPM"), ({"message": "tokens per minute"}, "TPM"),
                            ({"code": "insufficient_quota"}, "QUOTA"), ("TPM or RPM", "UNKNOWN"),
                            ("untrusted"*4000, "UNKNOWN")]:
            self.provider.answer = error
            r = self.request(dict(action="review", sid=sid, items=self.items))
            self.assertEqual((r["ok"], r["status"], r["kind"], r["seconds"]), (False, 429, kind, 13))
            self.assertNotIn("UID", str(r))
            self.assertNotIn("untrusted", str(r))
        self.assertEqual(len(self.provider.calls), 6)
        self.provider.status = 200
        self.provider.answer = "[]"
        self.assertTrue(self.request(dict(action="review", sid=sid, items=self.items))["ok"])

    def test_retry_after_seconds_and_dates(self):
        self.assertEqual(api.retry_seconds("0"), 0)
        self.assertEqual(api.retry_seconds("42"), 42)
        with patch("pocket_server.time.time", return_value=0):
            self.assertEqual(api.retry_seconds("Thu, 01 Jan 1970 00:02:00 GMT"), 120)
        for bad in (None, "private", "-1", "0.3", "Fri, 99 Dec 2026 11:11:00 GMT"):
            self.assertIsNone(api.retry_seconds(bad))

    def test_429_catalog_does_not_leak_message(self):
        self.provider.status = 429
        self.provider.catalog = {"error": {"message": "SYNTHETIC_TOKEN_ONLY RPM"}}
        r = self.request(dict(action="models", profile=config(self.url)))
        self.assertEqual((r["status"], r["kind"], r["seconds"]), (429, "RPM", None))
        self.assertEqual(len(self.provider.calls), 1)

    def test_forget_invalidates_session(self):
        sid = self.enable()
        self.assertTrue(self.request(dict(action="forget", sid=sid))["ok"])
        self.assertFalse(self.request(dict(action="test", sid=sid))["ok"])
        self.assertFalse(self.provider.calls)

    def test_list_without_model_no_chat(self):
        result = self.request(dict(action="models", profile=config(self.url+"/chat/completions",model="")))
        self.assertEqual(result["models"], ["demo-1","synthetic-mini"])
        self.assertEqual(self.provider.calls,[("/v1/models","Bearer SYNTHETIC_TOKEN_ONLY",None)])

    def test_list_by_session_excludes_untrusted_data(self):
        sid=self.enable()
        self.provider.catalog={"data":[{"id": x} for x in
            ("demo-2","demo-2","invalid name","sk-synthetic","<img>","SYNTHETIC_TOKEN_ONLY",True)]}
        self.assertEqual(self.request(dict(action="models",sid=sid))["models"],["demo-2"])
        self.assertFalse(self.request(dict(action="models",sid=sid,items=self.items))["ok"])
        self.assertEqual(len(self.provider.calls),1)

    def test_list_no_fallback_or_redirect(self):
        for status in (302,401,403,404,429,500):
            self.provider.status=status
            result=self.request(dict(action="models",profile=config(self.url)))
            self.assertFalse(result["ok"])
        self.assertEqual(len(self.provider.calls),6)
        self.assertTrue(all(path=="/v1/models" for path, _, _ in self.provider.calls))

    def test_list_missing_data(self):
        for body in ([],{},{"data":[]},{"data":[None,{}]}):
            self.provider.catalog=body
            self.assertFalse(self.request(dict(action="models",profile=config(self.url)))["ok"])


if __name__ == "__main__":
    unittest.main()
