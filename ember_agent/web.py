"""Web app: landing page at /, demo at /demo, one agent run per visitor under /api.

/shop is the mock merchant's customer service page, the chat the agent can drive in Chrome with cua-driver.

Public servers run the mock planner only. Live Muse Ember needs a localhost bind,
so strangers can never spend the API budget.
"""

from __future__ import annotations

import copy
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .agent import SupportAgent
from .sessions import Session, SessionStore
from .support_chat import SCENARIOS, MockSupportChat

STATIC = Path(__file__).resolve().parent / "static"
MAX_BODY = 4096
LOCAL_HOSTS = ("127.0.0.1", "localhost")
COOKIE = "ember_sid"
TOKEN = re.compile(r"^[A-Za-z0-9]{8,40}$")
MAX_SHOP_CHATS = 100


def _page(name: str) -> bytes:
    return (STATIC / name).read_bytes()


def _run(session: Session, build, base_args, scenario: str) -> None:
    try:
        args = copy.copy(base_args)
        args.scenario = scenario
        case, planner, chat, meter = build(args)
        session.label = planner.label
        agent = SupportAgent(case, chat, planner, session.approve, meter, observe=session.push)
        session.push("line", {"role": "system", "text": f"Case: {case.brief()}", "kind": "message"})
        agent.run()
    except Exception as e:  # keep the visitor's page honest instead of hanging
        session.push("end", {"status": "error", "outcome": f"The run stopped: {e}", "spend": ""})
    finally:
        session.finished = True


def make_server(host: str, port: int, build, live: bool, base_args, store: SessionStore | None = None):
    if live and host not in LOCAL_HOSTS and os.environ.get("EMBER_LIVE_BEHIND_ACCESS") != "1":
        raise RuntimeError("live mode is localhost only unless EMBER_LIVE_BEHIND_ACCESS=1 (site is owner-only behind Cloudflare Access)")
    if getattr(base_args, "cua", False) and host not in LOCAL_HOSTS:
        raise RuntimeError("--cua drives Chrome on this Mac, so it needs a localhost bind")
    store = store or SessionStore()
    shop_chats: dict[str, MockSupportChat] = {}  # the merchant chat page; oldest dropped past the cap
    shop_lock = threading.Lock()
    host_is_local = host in LOCAL_HOSTS

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body: bytes = b"", ctype: str = "text/plain; charset=utf-8", cookie: str = ""):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("X-Content-Type-Options", "nosniff")
            if self.path.startswith("/api/"):
                self.send_header("Cache-Control", "no-store")
            if cookie:
                self.send_header("Set-Cookie", f"{COOKIE}={cookie}; HttpOnly; SameSite=Lax; Path=/")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _sid(self) -> str | None:
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    return v
            return None

        def _guard(self, post: bool) -> bool:
            """Reject DNS rebinding (foreign Host on a local bind) and cross-site POSTs."""
            host = self.headers.get("Host") or ""
            if host_is_local and host.rsplit(":", 1)[0].strip("[]") not in LOCAL_HOSTS:
                self._send(403, b"forbidden host")
                return False
            if post:
                origin = self.headers.get("Origin")
                if origin and urlsplit(origin).netloc != host:
                    self._send(403, b"forbidden origin")
                    return False
                if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                    self._send(415, b"json only")
                    return False
            return True

        def do_GET(self):
            if not self._guard(False):
                return
            path = self.path.split("?")[0]
            if path == "/":
                self._send(200, _page("landing.html"), "text/html; charset=utf-8")
            elif path == "/demo":
                self._send(200, _page("demo.html"), "text/html; charset=utf-8")
            elif path == "/shop":
                self._send(200, _page("shop.html"), "text/html; charset=utf-8")
            elif path == "/healthz":
                self._send(200, b"ok")
            elif path == "/api/state":
                s = store.get(self._sid())
                body = s.snapshot() if s else {"events": [], "pending": None, "started": False, "finished": False}
                body["planner"] = getattr(s, "label", "Mock planner (no API key)")
                body["scenario"] = getattr(s, "scenario", "")
                body["cua"] = bool(getattr(base_args, "cua", False))
                self._send(200, json.dumps(body).encode(), "application/json")
            else:
                self._send(404, b"not found")

        def _shop(self, payload: dict) -> None:
            token = str(payload.get("t", ""))
            if not TOKEN.match(token):
                return self._send(400, b"bad token")
            with shop_lock:
                if self.path.endswith("/open"):
                    scenario, seed = payload.get("scenario", "concession"), payload.get("seed", 7)
                    if scenario not in SCENARIOS or not isinstance(seed, int) or isinstance(seed, bool):
                        return self._send(400, b"bad scenario")
                    shop_chats.pop(token, None)
                    while len(shop_chats) >= MAX_SHOP_CHATS:
                        shop_chats.pop(next(iter(shop_chats)))
                    shop_chats[token] = MockSupportChat(scenario=scenario, seed=seed)
                chat = shop_chats.get(token)
                if chat is None:
                    return self._send(404, b"no chat open")
                if self.path.endswith("/send"):
                    text = str(payload.get("text", "")).strip()[:500]
                    if not text or chat.closed:
                        return self._send(409, b"chat is closed or message empty")
                    chat.send(text)
                body = {"lines": [{"role": l.role, "text": l.text, "kind": l.kind} for l in chat.lines], "closed": chat.closed}
            self._send(200, json.dumps(body).encode(), "application/json")

        def do_POST(self):
            if not self._guard(True):
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._send(400, b"bad length")
            if length < 0:
                return self._send(400, b"bad length")
            if length > MAX_BODY:
                return self._send(413, b"too large")
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError
            except ValueError:
                return self._send(400, b"bad json")
            if self.path == "/api/start":
                scenario = payload.get("scenario", "concession")
                if scenario not in SCENARIOS:
                    return self._send(400, b"unknown scenario")
                s = store.get(self._sid())
                new = ""
                if s is None:
                    made = store.create()
                    if made is None:
                        return self._send(429, b"busy, try again later")
                    new, s = made
                with s._cond:
                    if s.started and not s.finished:
                        return self._send(409, b"a run is in progress")
                    s.events.clear()
                    s.pending, s.started, s.finished, s.scenario = None, True, False, scenario
                threading.Thread(target=_run, args=(s, build, base_args, scenario), daemon=True).start()
                self._send(204, cookie=new)
            elif self.path in ("/shop/api/open", "/shop/api/send"):
                self._shop(payload)
            elif self.path == "/api/approve":
                s = store.get(self._sid())
                oid = payload.get("offer_id")
                if not s or not isinstance(oid, str) or not s.answer(bool(payload.get("yes")), oid):
                    return self._send(409, b"no matching open offer")
                self._send(204)
            else:
                self._send(404, b"not found")

    return ThreadingHTTPServer((host, port), Handler)


def serve(args, build) -> None:
    server = make_server(args.host, args.port, build, args.live, args)
    print(f"Open http://{args.host}:{args.port} ({'live' if args.live else 'mock'}). Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
