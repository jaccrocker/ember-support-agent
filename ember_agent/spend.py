"""Spend meter: cost of each run against the $10 hackathon budget."""

from __future__ import annotations

import fcntl
import json
import os
from dataclasses import dataclass, field
from pathlib import Path


def _rate(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass
class SpendMeter:
    # Meta published rates (dev.meta.ai/products/meta-model-api, under 200k context, USD per million tokens). Override with EMBER_INPUT_USD_PER_M and
    # EMBER_OUTPUT_USD_PER_M if they change; cached input is not discounted here.
    input_per_m: float = field(default_factory=lambda: _rate("EMBER_INPUT_USD_PER_M", 0.10))
    output_per_m: float = field(default_factory=lambda: _rate("EMBER_OUTPUT_USD_PER_M", 0.50))
    run_cap_usd: float = field(default_factory=lambda: _rate("EMBER_RUN_CAP_USD", 0.25))
    budget_usd: float = field(default_factory=lambda: _rate("EMBER_BUDGET_USD", 10.0))
    ledger_path: Path | None = None
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated: bool = False
    reserve_input_tokens: int = 6000  # worst-case size of the next call, held back before it is made
    reserve_output_tokens: int = 1500  # matches max_tokens on every request
    _settled_usd: float = 0.0
    _held_usd: float = 0.0  # worst-case hold written to the ledger before a call, released on commit

    def add(self, input_tokens: int, output_tokens: int, estimated: bool = False) -> None:
        self.calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.estimated = self.estimated or estimated

    @property
    def run_usd(self) -> float:
        return self.input_tokens / 1e6 * self.input_per_m + self.output_tokens / 1e6 * self.output_per_m

    def prior_usd(self) -> float:
        if not self.ledger_path or not self.ledger_path.exists():
            return 0.0
        try:
            return float(json.loads(self.ledger_path.read_text()).get("total_usd", 0.0))
        except (ValueError, OSError):
            return 0.0

    @property
    def over_run_cap(self) -> bool:
        return self.run_usd >= self.run_cap_usd

    @property
    def next_call_ceiling_usd(self) -> float:
        return self.reserve_input_tokens / 1e6 * self.input_per_m + self.reserve_output_tokens / 1e6 * self.output_per_m

    @property
    def over_budget(self) -> bool:
        """True when the ledger, plus this run, plus one worst-case call would reach the budget."""
        unsettled = self.run_usd - self._settled_usd
        return self.prior_usd() - self._held_usd + unsettled + self.next_call_ceiling_usd >= self.budget_usd

    def reserve(self) -> bool:
        """Hold one worst-case call in the ledger under the lock. False means no room: do not call.

        Concurrent runs see each other's holds, so together they cannot overshoot the budget.
        commit() releases the hold and books the real cost.
        """
        if not self.ledger_path:
            return not self.over_budget
        with open(str(self.ledger_path) + ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            hold = self.next_call_ceiling_usd
            total = self.prior_usd()
            if total + hold >= self.budget_usd:
                return False
            self._write(total + hold)
            self._held_usd += hold
        return True

    def _write(self, total: float) -> None:
        tmp = self.ledger_path.with_name(self.ledger_path.name + ".tmp")
        tmp.write_text(json.dumps({"total_usd": round(max(total, 0.0), 6)}))
        os.replace(tmp, self.ledger_path)

    def commit(self) -> None:
        """Settle what this run spent since the last commit into the ledger, under a file lock.

        Safe to call repeatedly and from concurrent runs. Mock runs are never counted.
        """
        if not self.ledger_path:
            return
        delta = 0.0 if self.estimated else self.run_usd - self._settled_usd
        if delta <= 0 and self._held_usd <= 0:
            return
        with open(str(self.ledger_path) + ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self._write(self.prior_usd() - self._held_usd + max(delta, 0.0))
        self._held_usd = 0.0
        self._settled_usd += max(delta, 0.0)

    def summary(self) -> str:
        tag = " (estimated, mock mode)" if self.estimated else ""
        return (
            f"{self.calls} Ember calls, {self.input_tokens} in and {self.output_tokens} out tokens, "
            f"${self.run_usd:.4f} this run{tag}; ${self.prior_usd() + self.run_usd - self._settled_usd:.4f} of ${self.budget_usd:.2f} used"
        )
