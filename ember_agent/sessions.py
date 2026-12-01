"""Per-visitor sessions: one agent run, event log and approval prompt each."""

from __future__ import annotations

import secrets
import threading
import time
from typing import Callable


class Session:
    def __init__(self) -> None:
        self.events: list[dict] = []
        self.pending: dict | None = None
        self.started = False
        self.finished = False
        self._answer: bool | None = None
        self._offer_id = ""
        self._expired = False
        self._cond = threading.Condition()

    def push(self, event: str, data: dict) -> None:
        with self._cond:
            self.events.append({"event": event, **data})

    def approve(self, offer: str, recommendation: str) -> bool:
        """Block until the visitor answers; an expired session declines."""
        with self._cond:
            self._offer_id = secrets.token_hex(8)  # one id per offer, valid for one answer
            self.pending = {"id": self._offer_id, "offer": offer, "recommendation": recommendation}
            self._answer = None
            while self._answer is None and not self._expired:
                self._cond.wait()
            self.pending = None
            self._offer_id = ""
            return bool(self._answer) and not self._expired

    def answer(self, yes: bool, offer_id: str | None = None) -> bool:
        """Record the visitor's answer. A named offer id must match the open offer; it counts once."""
        with self._cond:
            if not self._offer_id or (offer_id is not None and offer_id != self._offer_id):
                return False
            self._offer_id = ""
            self._answer = bool(yes)
            self._cond.notify_all()
            return True

    def expire(self) -> None:
        with self._cond:
            self._expired = True
            self._cond.notify_all()

    def snapshot(self) -> dict:
        with self._cond:
            return {"events": list(self.events), "pending": self.pending,
                    "started": self.started, "finished": self.finished}


class SessionStore:
    def __init__(self, max_sessions: int = 200, ttl_seconds: int = 1800, min_idle_seconds: int = 60,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.max_sessions, self.ttl, self.clock = max_sessions, ttl_seconds, clock
        self.min_idle = min_idle_seconds
        self._items: dict[str, tuple[Session, float]] = {}
        self._lock = threading.Lock()

    def purge(self) -> int:
        now, dropped = self.clock(), []
        with self._lock:
            for sid, (s, seen) in list(self._items.items()):
                if now - seen >= self.ttl:
                    dropped.append(s)
                    del self._items[sid]
        for s in dropped:
            s.expire()
        return len(dropped)

    def get(self, sid: str | None) -> Session | None:
        """Look up a session and refresh it; never creates one."""
        self.purge()
        with self._lock:
            if sid in self._items:
                s = self._items[sid][0]
                self._items[sid] = (s, self.clock())
                return s
        return None

    def create(self) -> tuple[str, Session] | None:
        """New session; when full, evict the oldest session idle 60s or more. None if none qualifies."""
        self.purge()
        evicted = None
        with self._lock:
            if len(self._items) >= self.max_sessions:
                now = self.clock()
                idle = [(seen, sid) for sid, (s, seen) in self._items.items()
                        if now - seen >= self.min_idle and not (s.started and not s.finished)]
                if not idle:
                    return None
                _, old = min(idle)
                evicted = self._items.pop(old)[0]
            sid, s = secrets.token_urlsafe(16), Session()
            self._items[sid] = (s, self.clock())
        if evicted:
            evicted.expire()
        return sid, s
