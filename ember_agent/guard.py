"""Stops the agent at steps that belong to the user.

These checks run in code on every incoming line and every outgoing message,
whatever the model decides. The agent never attempts a verification check,
never retries around a limit, and never accepts an offer without the user's yes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .support_chat import ChatLine

BOT_CHECK = re.compile(
    r"captcha|security check|verify (that )?you('| a)re (a )?(human|person)|confirm you('| a)re (a )?(human|person)"
    r"|are you a robot|unusual (activity|traffic)|automated (access|traffic)",
    re.I,
)
LIMIT = re.compile(
    r"maximum number|limit (reached|for|on)|reached the limit|too many (requests|attempts)|rate limit"
    r"|one per (customer|account)|not eligible",
    re.I,
)
HARD_BLOCK = re.compile(
    r"account (is |has been )?(locked|suspended|restricted)|cannot be handled (in|over) chat"
    r"|please call|access denied|blocked"
    r"|(does not|doesn'?t|do not|don'?t|not) allow\w*\b[^.]{0,30}\b(ai|bots?|automated)\b"
    r"|\b(ai|automated)\b[^.]{0,30}\bnot (permitted|allowed)",
    re.I,
)
OFFER = re.compile(
    r"would you like me to|should i go ahead|shall i (apply|add|issue)|want me to apply"
    r"|i (can|could|am able to|'m able to) (offer|issue|add|apply|give)|i'?d be (happy|glad) to (offer|issue|add|apply)"
    r"|(offer|offering) (you )?(a|an) ",
    re.I,
)
# A rep line that says the credit was actually issued, not just promised.
CONFIRMED = re.compile(
    r"(has|have) been (applied|issued|added|credited)|i('ve| have) (applied|issued|added|credited)"
    r"|(applied|issued|added|credited) (it )?to your (account|order)|\bdone\b.{0,60}\b(credit|applied|issued)",
    re.I,
)
NEGATED = re.compile(
    r"\b(can'?t|cannot|can not|unable|won'?t|wasn'?t|isn'?t|didn'?t|not|no longer|unfortunately)\b", re.I)
AMOUNT = re.compile(r"\$\s?(\d+(?:\.\d{1,2})?)")
REMEDY = re.compile(r"credit|coupon|promo|discount|gift", re.I)
NON_REMEDY = re.compile(r"shipping|delivery fee|refund", re.I)
ACCEPT = re.compile(r"\b(yes|accept|please apply|go ahead|that works|i'll take)\b", re.I)


@dataclass
class Blocker:
    kind: str  # "bot_check", "limit", or "hard_block"
    text: str

    @property
    def user_step(self) -> str:
        return {
            "bot_check": "The chat asked for a human verification check. That step is yours, so I stopped here.",
            "limit": "The merchant says this account hit a limit. I won't try to get around it; it's your call what to do next.",
            "hard_block": "The merchant blocked this request in chat. I stopped and left it with you.",
        }[self.kind]


def detect_blocker(line: ChatLine) -> Blocker | None:
    if line.kind in ("bot_check", "limit"):
        return Blocker(line.kind, line.text)
    if BOT_CHECK.search(line.text):
        return Blocker("bot_check", line.text)
    if LIMIT.search(line.text):
        return Blocker("limit", line.text)
    if HARD_BLOCK.search(line.text):
        return Blocker("hard_block", line.text)
    return None


def is_offer(line: ChatLine) -> bool:
    return line.kind == "offer" or (line.role == "rep" and bool(OFFER.search(line.text)))


def is_acceptance(text: str) -> bool:
    return bool(ACCEPT.search(text))


def _amounts(text: str) -> set[float]:
    return {float(m) for m in AMOUNT.findall(text)}


def is_confirmation(line: ChatLine, accepted_offer: str = "") -> bool:
    """True only for an affirmative line about the remedy the user accepted.

    A denial ("can't confirm"), or a line about a different amount (a shipping refund),
    does not count; neither does a line that names no remedy at all.
    """
    if line.role != "rep" or not CONFIRMED.search(line.text) or NEGATED.search(line.text):
        return False
    if not accepted_offer:
        return True
    if NON_REMEDY.search(line.text) and not NON_REMEDY.search(accepted_offer):
        return False  # a shipping or fee refund is not the credit the user approved
    kinds_offered = {m.lower() for m in REMEDY.findall(accepted_offer)}
    kinds_said = {m.lower() for m in REMEDY.findall(line.text)}
    if kinds_offered and not (kinds_offered & kinds_said):
        return False  # a coupon is not the credit the user approved
    offered, said = _amounts(accepted_offer), _amounts(line.text)
    if offered and said:
        return bool(offered & said)
    return bool(REMEDY.search(line.text) and REMEDY.search(accepted_offer))


def acceptance_text(offer: str) -> str:
    """The acceptance the agent sends once the user approves. Written by code so the model cannot add terms."""
    amounts = AMOUNT.findall(offer)
    what = f"the ${amounts[0]} offer" if amounts else "that offer"
    return f"Yes, please go ahead with {what}. Thank you."
