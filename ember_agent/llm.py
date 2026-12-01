"""Planners that choose the agent's next step.

EmberPlanner calls Muse Ember on the Meta Model API (chat
completions with tool calling). MockPlanner is a scripted stand in so the app
runs with no key; it is labeled as mock everywhere it shows up.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

DEFAULT_BASE_URL = "https://api.meta.ai/v1"
DEFAULT_MODEL = "muse-ember-1.0"

SYSTEM_PROMPT = """You are a customer's support assistant. You work a retailer's own support chat, through the
normal channel, to get a fair remedy for a problem with an order. Each turn you pick exactly one tool.

Rules:
- Be brief, polite and specific. One or two sentences per message. Never threaten or exaggerate.
- Ask for the remedies on the ask ladder in order. Move to the next rung only after the rep says no or offers less.
- Before you accept any offer, call ask_user with the offer. Accept only after the user said yes.
- If the chat asks for a human verification check, a CAPTCHA, a sign in, or says a limit or block applies,
  call hand_to_user. Never try to get around a check, a limit or a block, and never pretend to be the user.
- When the case is resolved or nothing more can be won, call finish with a one paragraph outcome.
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "send_message",
            "description": "Send one message to the support rep.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wait",
            "description": "Wait for the rep to reply.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ask_user",
            "description": "Ask the user to approve or decline an offer before accepting it.",
            "parameters": {
                "type": "object",
                "properties": {"offer": {"type": "string"}, "recommendation": {"type": "string"}},
                "required": ["offer"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "hand_to_user",
            "description": "Stop and hand the next step to the user: a verification check, a limit, or a block.",
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string"}},
                "required": ["reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "End the case with a short outcome for the user.",
            "parameters": {
                "type": "object",
                "properties": {"outcome": {"type": "string"}},
                "required": ["outcome"],
            },
        },
    },
]


@dataclass
class Step:
    tool: str
    args: dict
    input_tokens: int = 0
    output_tokens: int = 0
    estimated: bool = False


@dataclass
class Context:
    case_brief: str
    recent_lines: list[str]
    approval: str  # "none", "pending", "granted", "declined"
    pending_offer: str
    sent: int
    last_action: str

    def render(self) -> str:
        chat = "\n".join(self.recent_lines) or "(no messages yet)"
        return (
            f"Case: {self.case_brief}\n"
            f"Messages you have sent: {self.sent}. Your last action: {self.last_action or 'none'}.\n"
            f"Open offer: {self.pending_offer or 'none'}. User approval: {self.approval}.\n"
            f"Newest chat lines:\n{chat}\n"
            "Pick your next tool."
        )


class EmberPlanner:
    """Muse Ember through the Meta Model API."""

    label = "Muse Ember (live)"

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None,
                 timeout: float = 30.0):
        self.api_key = api_key or os.environ.get("MODEL_API_KEY", "")
        self.base_url = (base_url or os.environ.get("MODEL_API_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or os.environ.get("MODEL_NAME") or DEFAULT_MODEL
        self.timeout = timeout
        self.retry_wait = 5.0
        if not self.api_key:
            raise RuntimeError("MODEL_API_KEY is not set. Use mock mode, or add the key to .env.")

    def _post(self, body: dict) -> dict:
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as res:
                    data = json.loads(res.read())
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 2:  # rate limited: wait briefly and retry, at most twice
                    time.sleep(self.retry_wait * (attempt + 1))
                    continue
                raise RuntimeError(f"Meta Model API returned {e.code}: {e.read()[:300]!r}") from e
        self._trace(body, data)
        return data

    @staticmethod
    def _trace(body: dict, data: dict) -> None:
        """Append one request and response to the file named by EMBER_TRACE. Never records the API key."""
        path = os.environ.get("EMBER_TRACE")
        if not path:
            return
        msg = (data.get("choices") or [{}])[0].get("message", {})
        record = {
            "run_id": os.environ.get("EMBER_RUN_ID"),
            "model": body.get("model"),
            "reasoning_effort": body.get("reasoning_effort"),
            "max_tokens": body.get("max_tokens"),
            "tools": [t["function"]["name"] for t in body.get("tools", [])],
            "messages": body.get("messages"),
            "response": {"content": msg.get("content"), "tool_calls": msg.get("tool_calls")},
            "usage": data.get("usage"),
        }
        with open(path, "a") as f:
            f.write(json.dumps(record) + "\n")

    @staticmethod
    def _usage(data: dict) -> tuple[int, int]:
        u = data.get("usage") or {}
        return int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))

    def next_step(self, ctx: Context) -> Step:
        body = {
            "model": self.model,
            "reasoning_effort": "low",
            "temperature": 0.2,
            "max_tokens": 1500,
            "tools": TOOLS,
            "tool_choice": "auto",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": ctx.render()},
            ],
        }
        data = self._post(body)
        tin, tout = self._usage(data)
        msg = (data.get("choices") or [{}])[0].get("message", {})
        calls = msg.get("tool_calls") or []
        if not calls:
            return Step("hand_to_user", {"reason": "Ember gave no action, so I stopped."}, tin, tout)
        fn = calls[0].get("function", {})
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        return Step(fn.get("name", "hand_to_user"), args, tin, tout)

    def json_call(self, system: str, user: str) -> dict:
        data = self._post({
            "model": self.model,
            "reasoning_effort": "low",
            "temperature": 0,
            "max_tokens": 1500,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        })
        self.last_usage = self._usage(data)
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "{}")
        return json.loads(content)

    def ping(self) -> str:
        data = self._post({
            "model": self.model,
            "reasoning_effort": "low",
            "max_tokens": 300,
            "messages": [{"role": "user", "content": "Reply with the word ready."}],
        })
        self.last_usage = self._usage(data)
        return (data.get("choices") or [{}])[0].get("message", {}).get("content", "")


@dataclass
class MockPlanner:
    """Scripted stand in for Ember. Follows the same rules, with no network calls."""

    ladder: list[str] = field(default_factory=list)
    label: str = "Mock planner (no API key)"
    _rung: int = 0

    def next_step(self, ctx: Context) -> Step:
        prompt_tokens = (len(SYSTEM_PROMPT) + len(ctx.render())) // 4
        last_rep = next((line for line in reversed(ctx.recent_lines) if line.startswith("rep:")), "").lower()

        def step(tool: str, **args) -> Step:
            return Step(tool, args, prompt_tokens, 30, estimated=True)

        if ctx.approval == "granted" and ctx.pending_offer:
            return step("send_message", text="Yes, please apply it. Thank you.")
        if ctx.approval == "declined" and ctx.pending_offer:
            return step("send_message", text="No thank you. I'll leave it there.")
        if ctx.pending_offer and ctx.approval == "none":
            return step("ask_user", offer=ctx.pending_offer, recommendation="Accept; it beats the next rung in chat.")
        if "has been applied" in last_rep:
            return step("send_message", text="That's all, thank you for your help.")
        if "have a good" in last_rep or "take care" in last_rep or "best i'm able" in last_rep:
            return step("finish", outcome="The case is closed in chat.")
        if ctx.last_action == "send_message" and not last_rep:
            return step("wait")
        if ctx.sent == 0:
            first = self.ladder[0] if self.ladder else "a fair remedy"
            return step(
                "send_message",
                text=("Hi, my order with paid fast delivery arrived a day late. I see the shipping fee was refunded; "
                      f"since the delay still cost me, could you offer {first}?"),
            )
        self._rung = min(self._rung + 1, max(len(self.ladder) - 1, 0))
        ask = self.ladder[self._rung] if self.ladder else "anything else"
        return step("send_message", text=f"I understand. Is {ask} possible for the missed delivery window?")
