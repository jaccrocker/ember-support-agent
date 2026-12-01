import json
import tempfile
import threading
import unittest
from pathlib import Path

from ember_agent.agent import SupportAgent
from ember_agent.case import parse_heuristic
from ember_agent.llm import Step
from ember_agent.spend import SpendMeter
from ember_agent.support_chat import MockSupportChat

SEED = (Path(__file__).resolve().parent.parent / "seeds" / "paper_towel_delay.txt").read_text()


def total(path: Path) -> float:
    return json.loads(path.read_text())["total_usd"]


class Ledger(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / ".spend.json"

    def tearDown(self):
        self.dir.cleanup()

    def test_commit_twice_counts_once(self):
        m = SpendMeter(ledger_path=self.path)
        m.add(1_000_000, 0)
        m.commit()
        m.commit()
        self.assertAlmostEqual(total(self.path), 0.10, places=6)
        m.add(1_000_000, 0)
        m.commit()
        self.assertAlmostEqual(total(self.path), 0.20, places=6)

    def test_concurrent_meters_do_not_lose_spend(self):
        def work():
            m = SpendMeter(ledger_path=self.path)
            for _ in range(20):
                m.add(100_000, 0)
                m.commit()

        threads = [threading.Thread(target=work) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertAlmostEqual(total(self.path), 6 * 20 * 0.01, places=5)

    def test_next_call_is_reserved_before_it_is_made(self):
        self.path.write_text(json.dumps({"total_usd": 9.9999}))
        m = SpendMeter(ledger_path=self.path, budget_usd=10.0)
        self.assertTrue(m.over_budget)  # headroom is below one worst-case call

    def test_run_commits_even_when_the_planner_raises(self):
        class Boom:
            label = "boom"
            calls = 0

            def next_step(self, ctx):
                Boom.calls += 1
                if Boom.calls == 1:
                    return Step("wait", {}, 1_000_000, 0)
                raise RuntimeError("API down")

        meter = SpendMeter(ledger_path=self.path)
        agent = SupportAgent(parse_heuristic(SEED), MockSupportChat(), Boom(), lambda o, r: True, meter)
        with self.assertRaises(RuntimeError):
            agent.run()
        self.assertAlmostEqual(total(self.path), 0.10, places=6)

    def test_reserve_holds_funds_so_concurrent_runs_cannot_overshoot(self):
        self.path.write_text(json.dumps({"total_usd": 9.99}))
        ceiling = SpendMeter(ledger_path=self.path).next_call_ceiling_usd
        self.assertLess(ceiling, 0.01)
        granted = []

        def work():
            m = SpendMeter(ledger_path=self.path, budget_usd=10.0)
            granted.append(m.reserve())

        threads = [threading.Thread(target=work) for _ in range(40)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertLess(granted.count(True), 40)
        self.assertLess(total(self.path), 10.0)

    def test_commit_releases_the_hold_and_books_the_real_cost(self):
        m = SpendMeter(ledger_path=self.path)
        self.assertTrue(m.reserve())
        self.assertGreater(total(self.path), 0)
        m.add(1_000_000, 0)
        m.commit()
        self.assertAlmostEqual(total(self.path), 0.10, places=6)

    def test_hold_is_released_when_the_call_fails(self):
        m = SpendMeter(ledger_path=self.path)
        self.assertTrue(m.reserve())
        m.commit()  # the call raised before any usage was added
        self.assertAlmostEqual(total(self.path), 0.0, places=6)


if __name__ == "__main__":
    unittest.main()
