"""The agent loop: read the chat, let the planner pick one step, enforce the guards."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Protocol

from . import guard
from .case import Case
from .llm import Context, Step
from .spend import SpendMeter
from .support_chat import ChatLine

Approver = Callable[[str, str], bool]  # (offer, recommendation) -> yes or no
Observer = Callable[[str, dict], None]  # (event, data)


class Channel(Protocol):
    closed: bool

    def read(self) -> list[ChatLine]: ...
    def send(self, text: str) -> None: ...


class Planner(Protocol):
    label: str

    def next_step(self, ctx: Context) -> Step: ...


@dataclass
class Result:
    # "resolved" needs the merchant's confirmation; "accepted_unconfirmed" means you said yes but the merchant never confirmed.
    status: str  # "resolved", "accepted_unconfirmed", "handed_to_user", "declined", "step_cap", "budget_cap", "closed"
    outcome: str
    steps: list[Step] = field(default_factory=list)
    blocker: guard.Blocker | None = None
    approval: str = "none"


@dataclass
class SupportAgent:
    case: Case
    channel: Channel
    planner: Planner
    approver: Approver
    meter: SpendMeter = field(default_factory=SpendMeter)
    step_cap: int = 12
    window: int = 6  # newest chat lines sent to the model
    observe: Observer = lambda event, data: None

    def run(self) -> Result:
        try:
            return self._run()
        finally:
            self.meter.commit()  # an API error mid-run must not lose what was already spent

    def _run(self) -> Result:
        history: list[str] = []
        steps: list[Step] = []
        pending_offer = ""
        accepted = ""
        confirmed = False
        approved_offer = ""
        approval = "none"
        sent = 0
        last_action = ""

        def finish_status() -> tuple[str, str]:
            if accepted and confirmed:
                return "resolved", self._outcome(approval, accepted)
            if accepted:
                return "accepted_unconfirmed", (
                    f"{self._outcome(approval, accepted)} The merchant has not confirmed it was applied, "
                    "so check your account or order before counting it."
                )
            return "closed", self._outcome(approval, accepted)

        def end(status: str, outcome: str, blocker: guard.Blocker | None = None) -> Result:
            self.meter.commit()
            self.observe("end", {"status": status, "outcome": outcome, "spend": self.meter.summary()})
            return Result(status, outcome, steps, blocker, approval)

        for _ in range(self.step_cap):
            for line in self.channel.read():
                history.append(f"{line.role}: {line.text}")
                self.observe("line", {"role": line.role, "text": line.text, "kind": line.kind})
                blocker = guard.detect_blocker(line)
                if blocker:
                    self.observe("handoff", {"kind": blocker.kind, "text": blocker.user_step})
                    return end("handed_to_user", blocker.user_step, blocker)
                if accepted and guard.is_confirmation(line, accepted):
                    confirmed = True
                if guard.is_offer(line):  # checked separately: one line can confirm and offer again
                    pending_offer, approval, approved_offer = line.text, "none", ""

            if self.channel.closed:
                return end(*finish_status())

            if self.meter.over_run_cap or not self.meter.reserve():
                return end("budget_cap", "Stopped at the spend cap before the case finished.")

            ctx = Context(self.case.brief(), history[-self.window :], approval, pending_offer, sent, last_action)
            step = self.planner.next_step(ctx)
            steps.append(step)
            self.meter.add(step.input_tokens, step.output_tokens, step.estimated)
            self.meter.commit()  # settle right after the call so concurrent runs see this spend
            self.observe("step", {"tool": step.tool, "args": step.args, "spend": self.meter.summary()})
            last_action = step.tool

            if step.tool == "send_message":
                text = str(step.args.get("text", "")).strip()
                if not text:
                    continue
                if pending_offer and guard.is_acceptance(text) and not (approval == "granted" and approved_offer == pending_offer):
                    # Code, not the model, holds the line: no acceptance without the user's yes.
                    step = Step("ask_user", {"offer": pending_offer})
                    self.observe("guard", {"text": "Blocked an acceptance that the user had not approved."})
                else:
                    if pending_offer and approval == "granted" and approved_offer == pending_offer and guard.is_acceptance(text):
                        text = guard.acceptance_text(pending_offer)  # code writes the acceptance, not the model
                    self.channel.send(text)
                    history.append(f"agent: {text}")
                    self.observe("line", {"role": "agent", "text": text, "kind": "message"})
                    sent += 1
                    if pending_offer and approval == "granted" and approved_offer == pending_offer and guard.is_acceptance(text):
                        accepted, pending_offer, confirmed = pending_offer, "", False
                    elif pending_offer and approval == "declined":
                        pending_offer = ""
                    continue

            if step.tool == "ask_user":
                # Approval is bound to the offer the merchant actually made, not the model's paraphrase of it.
                offer = pending_offer or str(step.args.get("offer", ""))
                if not offer:
                    continue
                self.observe("approval_request", {"offer": offer})
                yes = self.approver(offer, str(step.args.get("recommendation", "")))
                approval = "granted" if yes else "declined"
                approved_offer = pending_offer if yes else ""
                self.observe("approval", {"granted": yes})
                continue

            if step.tool == "hand_to_user":
                reason = str(step.args.get("reason", "Ember handed this step to you."))
                self.observe("handoff", {"kind": "model", "text": reason})
                return end("handed_to_user", reason)

            if step.tool == "finish":
                return end(*finish_status())

            # "wait" or an unknown tool: loop and read again.

        return end("step_cap", f"Stopped after {self.step_cap} steps without a result.")

    @staticmethod
    def _outcome(approval: str, offer: str) -> str:
        if approval == "granted" and offer:
            m = re.search(r"\$\d+(?:\.\d{2})?[^.?]*", offer)
            return f"Won with your approval: {m.group(0).strip() if m else offer}."
        if approval == "declined":
            return "You declined the offer, so nothing was accepted."
        return "The chat closed without an offer."
