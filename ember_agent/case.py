"""Case intake: turn a pasted delay email into a case summary and an ask ladder."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field


@dataclass
class Case:
    merchant: str
    item: str
    promise: str
    what_went_wrong: str
    already_resolved: str
    ladder: list[str] = field(default_factory=list)

    def brief(self) -> str:
        steps = "; ".join(f"{i + 1}. {s}" for i, s in enumerate(self.ladder))
        return (
            f"Merchant: {self.merchant}. Item: {self.item}. Promise: {self.promise}. "
            f"What went wrong: {self.what_went_wrong}. Already resolved: {self.already_resolved or 'nothing'}. "
            f"Ask ladder: {steps}."
        )

    def to_json(self) -> str:
        return json.dumps(asdict(self))


INTAKE_PROMPT = """You read a customer's email about an order problem and return JSON only, with keys:
merchant, item, promise, what_went_wrong, already_resolved, ladder.
ladder is two or three fair, specific remedies to ask for in order, smallest first, that a support rep
can grant in chat (for example a refund of a paid fee, then a promotional credit). Never ask for more
than the loss is worth. Use plain words. Do not include order numbers, names or addresses."""


def parse_heuristic(email: str) -> Case:
    """Keyless intake used in mock mode. Good enough for the seeded case."""
    text = " ".join(email.split())
    merchant = _first(r"(?:from|at|with)\s+([A-Z][A-Za-z]+)\b", text) or "the retailer"
    item = _first(r"(?:your order of|order for|item:)\s+([^.,;]+)", text, re.I) or "the order"
    promise = _first(r"((?:arriv|deliver)\w* (?:today|tomorrow|by [^.,;]+))", text, re.I) or "on the promised date"
    late = _first(r"\b((?:it )?(?:is|was) (?:delayed|late)[^.;]*)", text, re.I) or "it arrived late"
    refunded = "shipping fee refunded" if re.search(r"refund\w*.{0,40}(shipping|delivery)", text, re.I) else ""
    ladder = ["acknowledge the delay and confirm the paid fast delivery fee is refunded",
              "a promotional credit for the inconvenience",
              "a partial refund of the item"]
    if refunded:
        ladder = ladder[1:]
    return Case(merchant, item.strip(), promise.strip(), late.strip(), refunded, ladder)


def parse_with_ember(email: str, planner) -> Case:
    data = planner.json_call(INTAKE_PROMPT, email)
    ladder = [str(s) for s in data.get("ladder", [])][:3] or parse_heuristic(email).ladder
    return Case(
        merchant=str(data.get("merchant", "the retailer")),
        item=str(data.get("item", "the order")),
        promise=str(data.get("promise", "")),
        what_went_wrong=str(data.get("what_went_wrong", "")),
        already_resolved=str(data.get("already_resolved", "")),
        ladder=ladder,
    )


def _first(pattern: str, text: str, flags: int = 0) -> str | None:
    m = re.search(pattern, text, flags)
    return m.group(1) if m else None
