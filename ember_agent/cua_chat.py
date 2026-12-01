"""Work a support chat that is open in Chrome, through cua-driver.

cua-driver (https://github.com/trycua/cua) reads and drives a macOS window by
accessibility, in the background, so the window never has to come to the front.
This channel finds the Chrome window that holds the chat, reads the conversation
from the page's accessibility tree, and types and presses Send by element name.
It is the same Channel the mock chat implements, so the agent, its guards and
the spend cap are unchanged. It reads text and presses two buttons; it never
solves a check, since the guards end the run before any check is attempted.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from collections import Counter
from typing import Callable

from .support_chat import ChatLine

ENDED = re.compile(r"chat (has )?ended|chat is closed|conversation (has )?ended", re.I)
TYPING = re.compile(r"is typing", re.I)
STATIC = re.compile(r'AXStaticText = "(.*)"\s*$')


class CuaError(RuntimeError):
    pass


def _driver(tool: str, args: dict) -> dict:
    try:
        done = subprocess.run(["cua-driver", "call", tool, json.dumps(args)], capture_output=True, text=True, timeout=45)
    except FileNotFoundError:
        raise CuaError("cua-driver is not installed. See Prerequisites in the README.") from None
    except subprocess.TimeoutExpired:
        raise CuaError(f"cua-driver {tool} timed out") from None
    if done.returncode != 0:
        raise CuaError(f"cua-driver {tool} failed: {(done.stderr or done.stdout).strip()[:300]}")
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise CuaError(f"cua-driver {tool} returned no JSON") from None


def parse_conversation(tree: str, log_name: str) -> list[str]:
    """Text of every message under the accessibility group named log_name, in order."""
    rows = tree.splitlines()
    for i, row in enumerate(rows):
        if f'AXGroup "{log_name}"' in row:
            base = len(row) - len(row.lstrip())
            out = []
            for child in rows[i + 1 :]:
                if len(child) - len(child.lstrip()) <= base:
                    break
                m = STATIC.search(child)
                if m:
                    out.append(m.group(1).replace('\\"', '"'))
            return out
    raise CuaError(f'no conversation named "{log_name}" in the window')


class CuaChannel:
    log_name = "Conversation"
    input_name = "Type your message"
    send_name = "Send"

    def __init__(self, window_hint: str = "Customer Service", app: str = "Google Chrome",
                 call: Callable[[str, dict], dict] = _driver, reply_timeout: float = 20.0, poll: float = 0.5,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> None:
        self.window_hint, self.app, self._call = window_hint, app, call
        self.reply_timeout, self.poll, self._sleep, self._clock = reply_timeout, poll, sleep, clock
        self.closed = False
        self._target: dict | None = None
        self._consumed = 0
        self._own: Counter[str] = Counter()
        self._awaiting = True  # the first read waits for the greeting

    def _window(self) -> dict:
        if self._target is None:
            found = self._call("list_windows", {"app": self.app}).get("windows", [])
            hits = [w for w in found if self.window_hint.lower() in (w.get("title") or "").lower()]
            if not hits:
                raise CuaError(f'no {self.app} window with "{self.window_hint}" in its title. Open the support chat in Chrome first.')
            if len(hits) > 1:
                raise CuaError(f'{len(hits)} {self.app} windows match "{self.window_hint}"; close the extras or pass --window with a more specific title.')
            self._target = {"pid": hits[0]["pid"], "window_id": hits[0]["window_id"]}
        return self._target

    def _tree(self) -> str:
        state = self._call("get_window_state", {**self._window(), "include_screenshot": False, "max_elements": 1500})
        return state.get("tree_markdown", "")

    def _snapshot(self) -> tuple[list[str], bool]:
        """(message texts, the message box is enabled)"""
        tree = self._tree()
        texts = parse_conversation(tree, self.log_name)
        field = next((r for r in tree.splitlines() if f'"{self.input_name}"' in r and "AXTextField" in r), "")
        return texts, bool(field) and "enabled=false" not in field

    def read(self) -> list[ChatLine]:
        deadline = self._clock() + self.reply_timeout
        while True:
            texts, _ = self._snapshot()
            texts = [t for t in texts if not TYPING.search(t)]
            fresh, self._consumed = texts[self._consumed :], len(texts)
            lines = []
            for t in fresh:
                if self._own[t] > 0:
                    self._own[t] -= 1
                elif ENDED.search(t):
                    self.closed = True
                else:
                    lines.append(ChatLine("rep", t))
            if lines or self.closed or not self._awaiting:
                self._awaiting = any(self._own.values())
                return lines
            if self._clock() >= deadline:
                if any(self._own.values()):
                    raise CuaError("our last message disappeared from the chat window; is the window still open?")
                self._awaiting = False
                return []
            self._sleep(self.poll)

    def _appeared(self, text: str, before: int, tries: int = 6) -> bool:
        for _ in range(tries):
            self._sleep(self.poll)
            if self._snapshot()[0].count(text) > before:
                return True
        return False

    def send(self, text: str) -> None:
        if self.closed:
            raise CuaError("chat is closed")
        deadline = self._clock() + self.reply_timeout
        while not self._snapshot()[1]:  # the page disables the box while the rep is typing
            if self._clock() >= deadline:
                raise CuaError("the message box stayed disabled")
            self._sleep(self.poll)
        before = self._snapshot()[0].count(text)
        for _attempt in range(3):
            # The pause lets the page register the typed value before Send is pressed.
            done = self._call("run_steps", {**self._window(), "delay_ms": 800, "steps": [
                {"set_value": {"role": "textfield", "name": self.input_name, "value": text}},
                {"click": {"role": "button", "name": self.send_name}},
            ]})
            if not done.get("ok"):
                raise CuaError(f"could not type into the chat: {str(done.get('failed_step') or done)[:200]}")
            if self._appeared(text, before):
                break
        else:
            raise CuaError(f"the message never appeared in the chat window ({text[:60]!r}); is the window still open?")
        self._own[text] += 1
        self._awaiting = True
