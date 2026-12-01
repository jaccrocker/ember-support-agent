import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from argparse import Namespace

from ember_agent.__main__ import DEFAULT_EMAIL, build
from ember_agent.sessions import SessionStore
from ember_agent.web import make_server


def base_args():
    return Namespace(email=str(DEFAULT_EMAIL), live=False, seed=7, scenario="concession")


class Client:
    def __init__(self, port):
        self.base, self.cookie = f"http://127.0.0.1:{port}", None

    def call(self, method, path, body=None, raw=None, headers=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if method == "POST":
            req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        try:
            r = urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:
            r = e
        sc = r.headers.get("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0]
        text = r.read().decode()
        return r.status, text

    def state(self):
        return json.loads(self.call("GET", "/api/state")[1])

    def wait(self, pred, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            s = self.state()
            if pred(s):
                return s
            time.sleep(0.02)
        raise AssertionError("timeout")


class WebTests(unittest.TestCase):
    def setUp(self):
        self.srv = make_server("127.0.0.1", 0, build, False, base_args(), SessionStore())
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_landing_and_demo_served(self):
        c = Client(self.port)
        for path in ("/", "/demo"):
            status, body = c.call("GET", path)
            self.assertEqual(status, 200)
            self.assertIn("Ember", body)

    def test_shop_page_and_chat_api(self):
        c = Client(self.port)
        status, body = c.call("GET", "/shop")
        self.assertEqual((status, "Type your message" in body, "amazon" in body.lower()), (200, True, False))
        status, body = c.call("POST", "/shop/api/open", {"t": "abcdef1234", "scenario": "concession"})
        data = json.loads(body)
        self.assertEqual((status, data["lines"][0]["role"], data["closed"]), (200, "rep", False))
        status, body = c.call("POST", "/shop/api/send", {"t": "abcdef1234", "text": "Hello, my order is late."})
        roles = [l["role"] for l in json.loads(body)["lines"]]
        self.assertEqual((status, roles), (200, ["rep", "agent", "rep"]))

    def test_shop_api_rejects_bad_input(self):
        c = Client(self.port)
        self.assertEqual(c.call("POST", "/shop/api/open", {"t": "x", "scenario": "concession"})[0], 400)
        self.assertEqual(c.call("POST", "/shop/api/open", {"t": "abcdef1234", "scenario": "nope"})[0], 400)
        self.assertEqual(c.call("POST", "/shop/api/send", {"t": "zzzzzzzz99", "text": "hi"})[0], 404)
        c.call("POST", "/shop/api/open", {"t": "abcdef1234", "scenario": "bot_check"})
        self.assertEqual(c.call("POST", "/shop/api/send", {"t": "abcdef1234", "text": "  "})[0], 409)

    def test_healthz(self):
        self.assertEqual(Client(self.port).call("GET", "/healthz"), (200, "ok"))

    def test_full_concession_run_with_approval(self):
        c = Client(self.port)
        self.assertEqual(c.call("POST", "/api/start", {"scenario": "concession"})[0], 204)
        s = c.wait(lambda s: s["pending"])
        self.assertIn("$", s["pending"]["offer"])
        self.assertEqual(c.call("POST", "/api/approve", {"yes": True})[0], 409)  # no offer id, not counted
        self.assertEqual(c.call("POST", "/api/approve", {"yes": True, "offer_id": "stale"})[0], 409)
        self.assertTrue(c.state()["pending"])
        c.call("POST", "/api/approve", {"yes": True, "offer_id": s["pending"]["id"]})
        s = c.wait(lambda s: s["finished"])
        self.assertEqual(s["events"][-1]["event"], "end")
        self.assertEqual(s["events"][-1]["status"], "resolved")

    def test_bot_check_hands_off_without_prompt(self):
        c = Client(self.port)
        c.call("POST", "/api/start", {"scenario": "bot_check"})
        s = c.wait(lambda s: s["finished"])
        self.assertEqual(s["events"][-1]["status"], "handed_to_user")
        self.assertFalse(any(e["event"] == "approval_request" for e in s["events"]))

    def test_two_cookies_two_runs(self):
        a, b = Client(self.port), Client(self.port)
        a.call("POST", "/api/start", {"scenario": "concession"})
        p = a.wait(lambda s: s["pending"])["pending"]
        self.assertFalse(b.state()["started"])
        self.assertIsNone(b.state()["pending"])
        a.call("POST", "/api/approve", {"yes": False, "offer_id": p["id"]})
        a.wait(lambda s: s["finished"])

    def test_double_start_is_409_then_restart_allowed(self):
        c = Client(self.port)
        c.call("POST", "/api/start", {"scenario": "concession"})
        p = c.wait(lambda s: s["pending"])["pending"]
        self.assertEqual(c.call("POST", "/api/start", {"scenario": "concession"})[0], 409)
        c.call("POST", "/api/approve", {"yes": False, "offer_id": p["id"]})
        c.wait(lambda s: s["finished"])
        self.assertEqual(c.call("POST", "/api/start", {"scenario": "limit"})[0], 204)
        s = c.wait(lambda s: s["finished"] and s["events"] and s["events"][-1]["event"] == "end")
        self.assertEqual(s["scenario"], "limit")

    def test_bad_scenario_400(self):
        self.assertEqual(Client(self.port).call("POST", "/api/start", {"scenario": "nope"})[0], 400)

    def test_malformed_and_oversized_body(self):
        c = Client(self.port)
        self.assertEqual(c.call("POST", "/api/start", raw=b"{not json")[0], 400)
        self.assertEqual(c.call("POST", "/api/start", raw=b"x" * 5000)[0], 413)

    def test_unknown_path_404(self):
        self.assertEqual(Client(self.port).call("GET", "/nope")[0], 404)

    def test_store_full_429(self):
        srv = make_server("127.0.0.1", 0, build, False, base_args(), SessionStore(max_sessions=1))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            a = Client(srv.server_address[1])
            a.call("POST", "/api/start", {"scenario": "concession"})
            p = a.wait(lambda s: s["pending"])["pending"]
            self.assertEqual(Client(srv.server_address[1]).call("POST", "/api/start", {"scenario": "limit"})[0], 429)
            a.call("POST", "/api/approve", {"yes": False, "offer_id": p["id"]})
        finally:
            srv.shutdown()
            srv.server_close()

    def test_anonymous_get_creates_no_session(self):
        store = SessionStore(max_sessions=1)
        srv = make_server("127.0.0.1", 0, build, False, base_args(), store)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            for _ in range(3):
                c = Client(srv.server_address[1])
                self.assertEqual(c.call("GET", "/api/state")[0], 200)
                self.assertIsNone(c.cookie)
            self.assertEqual(Client(srv.server_address[1]).call("POST", "/api/start", {"scenario": "limit"})[0], 204)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_negative_content_length_rejected(self):
        import socket
        s = socket.create_connection(("127.0.0.1", self.port))
        s.sendall(b"POST /api/start HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: -1\r\n\r\n")
        self.assertIn(b" 400 ", s.recv(200).split(b"\r\n")[0] + b" ")
        s.close()

    def test_post_requires_json_content_type(self):
        c = Client(self.port)
        req = urllib.request.Request(c.base + "/api/start", data=b'{"scenario":"limit"}', method="POST")
        req.add_header("Content-Type", "text/plain")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 415)

    def test_foreign_host_and_origin_rejected_on_localhost(self):
        c = Client(self.port)
        self.assertEqual(c.call("GET", "/api/state", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(c.call("POST", "/api/start", {"scenario": "limit"}, headers={"Origin": "http://evil.example"})[0], 403)

    def test_live_allowed_on_public_host_only_behind_access_flag(self):
        import os
        os.environ["EMBER_LIVE_BEHIND_ACCESS"] = "1"
        try:
            srv = make_server("0.0.0.0", 0, build, True, base_args())
            srv.server_close()
        finally:
            del os.environ["EMBER_LIVE_BEHIND_ACCESS"]

    def test_live_refused_on_public_host(self):
        with self.assertRaises(RuntimeError):
            make_server("0.0.0.0", 0, build, True, base_args())


if __name__ == "__main__":
    unittest.main()


class CopyRules(unittest.TestCase):
    def test_pages_have_no_long_dashes_or_external_scripts(self):
        from pathlib import Path
        for name in ("landing.html", "demo.html", "shop.html"):
            text = (Path(__file__).resolve().parent.parent / "ember_agent" / "static" / name).read_text()
            self.assertNotIn("–", text)
            self.assertNotIn("—", text)
            self.assertNotIn("<script src=", text)
        landing = (Path(__file__).resolve().parent.parent / "ember_agent" / "static" / "landing.html").read_text()
        self.assertIn('href="/demo"', landing)


class DemoPageContract(unittest.TestCase):
    def test_demo_posts_send_json_content_type(self):
        from pathlib import Path
        text = (Path(__file__).resolve().parent.parent / "ember_agent" / "static" / "demo.html").read_text()
        posts = text.count("method:'POST'")
        self.assertGreaterEqual(posts, 2)
        self.assertEqual(text.count("'Content-Type':'application/json'"), posts)
