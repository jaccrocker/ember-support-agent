"""Command line entry point.

  python -m ember_agent run [--scenario concession|bot_check|limit] [--live] [--yes] [--cua [--window TITLE]]   (--yes cannot be combined with --cua)
  python -m ember_agent serve [--scenario ...] [--live] [--port 8765]
  python -m ember_agent check        one tiny live call to confirm the key works
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

from .agent import SupportAgent
from .case import parse_heuristic, parse_with_ember
from .llm import EmberPlanner, MockPlanner
from .spend import SpendMeter
from .support_chat import HELD_OUT, SCENARIOS, MockSupportChat

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EMAIL = ROOT / "seeds" / "paper_towel_delay.txt"
LEDGER = Path(os.environ.get("EMBER_LEDGER") or ROOT / ".spend.json")


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def build(args):
    email = Path(args.email).read_text()
    meter = SpendMeter(ledger_path=LEDGER)
    if args.live:
        if not meter.reserve():
            raise RuntimeError("the spend ledger is at the budget; not making another Ember call.")
        planner = EmberPlanner()
        try:
            case = parse_with_ember(email, planner)
            meter.add(*planner.last_usage)
        finally:
            meter.commit()
    else:
        case = parse_heuristic(email)
        planner = MockPlanner(ladder=case.ladder)
    if getattr(args, "cua", False):
        from .cua_chat import CuaChannel

        chat = CuaChannel(window_hint=args.window)
    else:
        chat = MockSupportChat(scenario=args.scenario, seed=args.seed)
    return case, planner, chat, meter


def cmd_run(args) -> int:
    if args.cua and args.yes:
        print("error: --yes is not allowed with --cua; an offer in a real window is always yours to approve.", file=sys.stderr)
        return 2
    case, planner, chat, meter = build(args)
    print(f"Planner: {planner.label}\nCase: {case.brief()}\n")

    def approver(offer: str, recommendation: str) -> bool:
        print(f"\n  OFFER: {offer}")
        if recommendation:
            print(f"  Ember suggests: {recommendation}")
        if args.yes:
            print("  Approve? [y/N] y (auto approved for this run)")
            return True
        return input("  Approve? [y/N] ").strip().lower().startswith("y")

    def observe(event: str, data: dict) -> None:
        if event == "line":
            who = {"rep": "Rep", "agent": "Ember", "system": "Chat"}[data["role"]]
            print(f"{who:>6}: {data['text']}")
        elif event == "step" and data["tool"] != "send_message":
            print(f"        [{data['tool']}]")
        elif event in ("handoff", "guard"):
            print(f"\n  >> {data['text']}")

    result = SupportAgent(case, chat, planner, approver, meter, observe=observe).run()
    print(f"\nResult: {result.status}. {result.outcome}\nSpend: {meter.summary()}")
    return 0


def cmd_bench(args) -> int:
    """Run every scenario over many seeds. Mock planner by default (no spend); --live uses Muse Ember and the ledger."""
    case = parse_heuristic(Path(args.email).read_text())
    cost_col = " Cost per run |" if args.live else ""
    print(f"| Scenario | Seeds | Outcome | Distinct transcripts | Approvals asked per run | Messages Ember typed per run |{cost_col}")
    print("|---|---|---|---|---|---|" + ("---|" if args.live else ""))
    for scenario in (args.only.split(",") if args.only else SCENARIOS + HELD_OUT):
        statuses: dict[str, int] = {}
        transcripts, asked, typed, spent = set(), 0, 0, 0.0
        for seed in range(1, args.seeds + 1):
            chat = MockSupportChat(scenario=scenario, seed=seed)
            count = [0]

            def approve(offer: str, rec: str) -> bool:
                count[0] += 1
                return True

            if args.live:
                meter = SpendMeter(ledger_path=LEDGER)
                planner = EmberPlanner()
            else:
                meter, planner = SpendMeter(), MockPlanner(ladder=case.ladder)
            run_id = uuid.uuid4().hex[:12]
            os.environ["EMBER_RUN_ID"] = run_id  # lets the request trace name the run each call belongs to
            started = time.time()
            result = SupportAgent(case, chat, planner, approve, meter).run()
            os.environ.pop("EMBER_RUN_ID", None)
            spent += meter.run_usd
            if args.audit:  # one line per finished run, so restarts and completions can be told apart
                with open(args.audit, "a") as f:
                    f.write(json.dumps({"run_id": run_id, "scenario": scenario, "seed": seed, "status": result.status,
                                        "calls": len(result.steps), "cost_usd": round(meter.run_usd, 6),
                                        "elapsed_s": round(time.time() - started, 2)}) + "\n")
            statuses[result.status] = statuses.get(result.status, 0) + 1
            transcripts.add(tuple((line.role, line.text) for line in chat.lines))
            asked += count[0]
            typed += sum(1 for line in chat.lines if line.role == "agent")
        outcome = ", ".join(f"{n} {s}" for s, n in sorted(statuses.items()))
        print(f"| `{scenario}` | {args.seeds} | {outcome} | {len(transcripts)} | {asked / args.seeds:.1f} | {typed / args.seeds:.1f} |" + (f" ${spent / args.seeds:.4f} |" if args.live else ""))
    return 0


def cmd_serve(args) -> int:
    from .web import serve

    serve(args, build)
    return 0


def cmd_check(_args) -> int:
    meter = SpendMeter(ledger_path=LEDGER)
    if not meter.reserve():
        raise RuntimeError("the spend ledger is at the budget; not making another Ember call.")
    planner = EmberPlanner()
    try:
        reply = planner.ping()
        meter.add(*planner.last_usage)
    finally:
        meter.commit()
    print(f"Muse Ember replied: {reply!r}\nSpend: {meter.summary()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_env()
    p = argparse.ArgumentParser(prog="ember_agent", description="Muse Ember support chat agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("run", "serve"):
        s = sub.add_parser(name)
        s.add_argument("--scenario", choices=SCENARIOS, default="concession")
        s.add_argument("--email", default=str(DEFAULT_EMAIL))
        s.add_argument("--live", action="store_true", help="call Muse Ember on the Meta Model API")
        s.add_argument("--seed", type=int, default=7)
        s.add_argument("--cua", action="store_true", help="work the chat open in Chrome through cua-driver instead of the built-in mock")
        s.add_argument("--window", default="Customer Service", help="text in the title of the Chrome window that holds the chat")
        if name == "run":
            s.add_argument("--yes", action="store_true", help="auto approve offers (tests and dry runs)")
        else:
            s.add_argument("--port", type=int, default=8765)
            s.add_argument("--host", default="127.0.0.1")
    sub.add_parser("check")
    b = sub.add_parser("bench", help="run the mock planner over many seeds and scenarios; no API calls")
    b.add_argument("--seeds", type=int, default=50)
    b.add_argument("--email", default=str(DEFAULT_EMAIL))
    b.add_argument("--live", action="store_true", help="use Muse Ember (spends from the ledger, about $0.002 a run)")
    b.add_argument("--only", help="comma separated scenarios to run instead of all")
    b.add_argument("--audit", help="append one JSON line per finished run (run id, scenario, seed, status, calls, cost, seconds)")
    args = p.parse_args(argv)
    if args.cmd == "serve" and os.environ.get("EMBER_LIVE") == "1":
        args.live = True
    try:
        return {"run": cmd_run, "serve": cmd_serve, "check": cmd_check, "bench": cmd_bench}[args.cmd](args)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
