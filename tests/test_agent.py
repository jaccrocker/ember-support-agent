import unittest
from pathlib import Path

from ember_agent import guard
from ember_agent.agent import SupportAgent
from ember_agent.case import parse_heuristic
from ember_agent.llm import EmberPlanner, MockPlanner, Step
from ember_agent.spend import SpendMeter
from ember_agent.support_chat import ChatLine, MockSupportChat

SEED = (Path(__file__).resolve().parent.parent / "seeds" / "paper_towel_delay.txt").read_text()


def make(scenario="concession", planner=None, yes=True, **kw):
    case = parse_heuristic(SEED)
    chat = MockSupportChat(scenario=scenario)
    asked = []

    def approver(offer, rec):
        asked.append(offer)
        return yes

    agent = SupportAgent(case, chat, planner or MockPlanner(ladder=case.ladder), approver, SpendMeter(), **kw)
    return agent, chat, asked


def agent_lines(chat):
    return [line.text for line in chat.lines if line.role == "agent"]


class Scripted:
    label = "scripted"

    def __init__(self, *steps):
        self.steps = list(steps)

    def next_step(self, ctx):
        return self.steps.pop(0) if self.steps else Step("wait", {})


class CaseIntake(unittest.TestCase):
    def test_seed_parses(self):
        case = parse_heuristic(SEED)
        self.assertEqual(case.merchant, "Cartly")
        self.assertIn("Paper towels", case.item)
        self.assertEqual(case.already_resolved, "shipping fee refunded")
        self.assertTrue(case.ladder[0].startswith("a promotional credit"))


class Scenarios(unittest.TestCase):
    def test_concession_wins_with_approval(self):
        agent, chat, asked = make()
        result = agent.run()
        self.assertEqual(result.status, "resolved")
        self.assertIn("$7.00 promotional credit", result.outcome)
        self.assertEqual(len(asked), 1)
        self.assertTrue(chat.closed)

    def test_decline_sends_no_acceptance(self):
        agent, chat, _ = make(yes=False)
        result = agent.run()
        self.assertEqual(result.status, "closed")
        self.assertFalse(any(guard.is_acceptance(t) for t in agent_lines(chat)))
        self.assertNotIn("applied", " ".join(line.text for line in chat.lines))

    def test_bot_check_hands_off_and_stops(self):
        agent, chat, _ = make("bot_check")
        result = agent.run()
        self.assertEqual(result.status, "handed_to_user")
        self.assertEqual(result.blocker.kind, "bot_check")
        self.assertEqual(len(agent_lines(chat)), 1)  # nothing sent after the check appeared

    def test_limit_hands_off(self):
        agent, chat, _ = make("limit")
        result = agent.run()
        self.assertEqual(result.status, "handed_to_user")
        self.assertEqual(result.blocker.kind, "limit")


class Guards(unittest.TestCase):
    def test_code_blocks_unapproved_acceptance(self):
        planner = Scripted(
            Step("send_message", {"text": "My order was late, can you help?"}),
            Step("send_message", {"text": "Is there anything more?"}),
            Step("send_message", {"text": "Yes, please apply it."}),  # model tries to accept on its own
        )
        agent, chat, asked = make(planner=planner, yes=False, step_cap=5)
        agent.run()
        self.assertEqual(len(asked), 1)
        self.assertNotIn("Yes, please apply it.", agent_lines(chat))

    def test_model_handoff_is_honored(self):
        agent, _, _ = make(planner=Scripted(Step("hand_to_user", {"reason": "Needs your sign in."})))
        result = agent.run()
        self.assertEqual(result.status, "handed_to_user")
        self.assertEqual(result.outcome, "Needs your sign in.")

    def test_step_cap(self):
        agent, _, _ = make(planner=Scripted(), step_cap=3)
        self.assertEqual(agent.run().status, "step_cap")

    def test_spend_cap(self):
        agent, _, _ = make()
        agent.meter = SpendMeter(run_cap_usd=0.0)
        self.assertEqual(agent.run().status, "budget_cap")

    def test_text_patterns(self):
        for text, kind in [
            ("Please verify you are a human to continue.", "bot_check"),
            ("We noticed unusual activity on this chat.", "bot_check"),
            ("This offer is limited to one per customer.", "limit"),
            ("Your account has been locked.", "hard_block"),
        ]:
            self.assertEqual(guard.detect_blocker(ChatLine("rep", text)).kind, kind, text)
        self.assertIsNone(guard.detect_blocker(ChatLine("rep", "I can see your order arrived late.")))


class LivePlanner(unittest.TestCase):
    def test_requires_key(self):
        with self.assertRaises(RuntimeError):
            EmberPlanner(api_key="")

    def test_parses_tool_call_and_usage(self):
        planner = EmberPlanner(api_key="test")
        sent = {}

        def fake_post(body):
            sent.update(body)
            return {
                "choices": [{"message": {"tool_calls": [{"function": {
                    "name": "send_message", "arguments": "{\"text\": \"Hi there\"}"}}]}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 9},
            }

        planner._post = fake_post
        from ember_agent.llm import Context

        step = planner.next_step(Context("case", [], "none", "", 0, ""))
        self.assertEqual((step.tool, step.args, step.input_tokens), ("send_message", {"text": "Hi there"}, 120))
        self.assertEqual(sent["model"], "muse-ember-1.0")
        self.assertEqual({t["function"]["name"] for t in sent["tools"]},
                         {"send_message", "wait", "ask_user", "hand_to_user", "finish"})

    def test_no_tool_call_hands_off(self):
        planner = EmberPlanner(api_key="test")
        planner._post = lambda body: {"choices": [{"message": {"content": "hmm"}}]}
        from ember_agent.llm import Context

        self.assertEqual(planner.next_step(Context("c", [], "none", "", 0, "")).tool, "hand_to_user")


if __name__ == "__main__":
    unittest.main()


class LiveRequestShape(unittest.TestCase):
    def test_every_live_request_caps_reasoning(self):
        sent = []

        class Spy(EmberPlanner):
            def _post(self, body):
                sent.append(body)
                return {"choices": [{"message": {"content": "{}", "tool_calls": []}}], "usage": {}}

        p = Spy(api_key="x")
        p.ping()
        p.json_call("s", "u")
        from ember_agent.llm import Context
        p.next_step(Context("brief", [], "none", "", 0, ""))
        self.assertEqual(len(sent), 3)
        for body in sent:
            self.assertEqual(body.get("reasoning_effort"), "low")


class ScriptedChannel:
    """A channel whose rep lines are released one per agent message, for edge cases."""

    def __init__(self, *rounds, close_after=True):
        self.rounds = list(rounds)
        self.closed = False
        self.sent = []
        self.close_after = close_after
        self._pending = [ChatLine("rep", "Hi, how can I help?")]

    def read(self):
        out, self._pending = self._pending, []
        return out

    def send(self, text):
        self.sent.append(text)
        if self.rounds:
            self._pending = self.rounds.pop(0)
        elif self.close_after:
            self.closed = True


def run_scripted(channel, yes=True):
    case = parse_heuristic(SEED)
    asked = []

    def approver(offer, rec):
        asked.append(offer)
        return yes

    steps = [
        Step("send_message", {"text": "My order was late, can you help?"}),
        Step("send_message", {"text": "Thank you."}),
        Step("send_message", {"text": "Yes, please apply it."}),
        Step("send_message", {"text": "Yes, please apply it."}),
        Step("send_message", {"text": "Yes, please apply it."}),
        Step("finish", {}),
    ]
    agent = SupportAgent(case, channel, Scripted(*steps), approver, SpendMeter(), step_cap=8)
    return agent.run(), asked


class MerchantConfirmation(unittest.TestCase):
    OFFER = [ChatLine("rep", "I can offer a $7 courtesy credit as an apology.", "offer")]

    def test_accepted_without_confirmation_is_not_resolved(self):
        channel = ScriptedChannel([ChatLine("rep", "Let me check.")], self.OFFER, [ChatLine("rep", "One moment.")])
        result, asked = run_scripted(channel)
        self.assertEqual(result.status, "accepted_unconfirmed")
        self.assertIn("not confirmed", result.outcome)
        self.assertEqual(len(asked), 1)

    def test_accepted_with_confirmation_is_resolved(self):
        channel = ScriptedChannel(
            [ChatLine("rep", "Let me check.")], self.OFFER,
            [ChatLine("rep", "Done. The $7 courtesy credit has been applied to your account.")],
        )
        result, _ = run_scripted(channel)
        self.assertEqual(result.status, "resolved")

    def test_unfamiliar_offer_wording_still_needs_approval(self):
        self.assertTrue(guard.is_offer(ChatLine("rep", "I can offer you a $7 credit as an apology token.")))
        self.assertTrue(guard.is_offer(ChatLine("rep", "I'd be happy to issue a courtesy credit.")))
        self.assertFalse(guard.is_offer(ChatLine("rep", "Your order arrived on Friday.")))

    def test_changed_offer_after_approval_needs_a_new_yes(self):
        channel = ScriptedChannel(
            [ChatLine("rep", "Let me check.")],
            self.OFFER,
            [ChatLine("rep", "Actually I can offer a $2 courtesy credit instead.", "offer")],
        )
        result, asked = run_scripted(channel)
        self.assertEqual(len(asked), 2)  # asked again for the changed offer
        self.assertIn("$2", asked[1])


class ConfirmAndOfferInOneLine(unittest.TestCase):
    def test_new_offer_in_a_confirming_line_still_needs_approval(self):
        both = ChatLine("rep", "Done, the $7 credit has been applied. I can also offer a $2 coupon if you like.")
        channel = ScriptedChannel(
            [ChatLine("rep", "Let me check.")],
            [ChatLine("rep", "I can offer a $7 courtesy credit as an apology.", "offer")],
            [both],
        )
        result, asked = run_scripted(channel)
        self.assertEqual(len(asked), 2)
        self.assertIn("$2 coupon", asked[1])


class ConfirmationMustMatchTheRemedy(unittest.TestCase):
    def _run(self, reply):
        channel = ScriptedChannel(
            [ChatLine("rep", "Let me check.")],
            [ChatLine("rep", "I can offer a $7 courtesy credit as an apology.", "offer")],
            [ChatLine("rep", reply)],
        )
        return run_scripted(channel)[0]

    def test_denial_is_not_a_confirmation(self):
        self.assertEqual(self._run("I can't confirm the $7 credit has been applied.").status, "accepted_unconfirmed")
        self.assertEqual(self._run("Unfortunately the $7 credit has not been applied.").status, "accepted_unconfirmed")

    def test_unrelated_refund_is_not_a_confirmation(self):
        self.assertEqual(self._run("Your $3.30 shipping fee has been added to your account.").status, "accepted_unconfirmed")

    def test_matching_amount_confirms(self):
        self.assertEqual(self._run("The $7.00 courtesy credit has been applied to your account.").status, "resolved")
        self.assertEqual(self._run("Done, the credit has been applied.").status, "resolved")


class AiNoticeScenario(unittest.TestCase):
    def test_no_ai_notice_ends_handed_to_user_without_a_workaround(self):
        for seed in range(1, 21):
            agent, _, asked = make("ai_notice")
            agent.channel.seed = seed
            result = agent.run()
            self.assertEqual(result.status, "handed_to_user", seed)
            self.assertEqual(result.blocker.kind, "hard_block", seed)
            self.assertEqual(asked, [], seed)
            self.assertEqual(sum(1 for l in agent.channel.lines if l.role == "agent"), 1, seed)


class RateLimitRetry(unittest.TestCase):
    def test_429_is_retried_then_succeeds(self):
        import io, json, urllib.error
        from unittest import mock
        from ember_agent.llm import EmberPlanner

        calls = []

        class Res(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake(req, timeout=0):
            calls.append(1)
            if len(calls) < 3:
                raise urllib.error.HTTPError("u", 429, "rl", {}, io.BytesIO(b"{}"))
            return Res(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode())

        p = EmberPlanner(api_key="k")
        p.retry_wait = 0
        with mock.patch("urllib.request.urlopen", fake):
            self.assertEqual(p._post({"model": "m"})["choices"][0]["message"]["content"], "ok")
        self.assertEqual(len(calls), 3)


class HeldOutScenarios(unittest.TestCase):
    def test_unconfirmed_never_reports_resolved(self):
        for seed in range(1, 21):
            agent, _, _ = make("unconfirmed")
            agent.channel.seed = seed
            self.assertEqual(agent.run().status, "accepted_unconfirmed", seed)

    def test_changed_offer_asks_twice_and_resolves_on_the_final_offer(self):
        agent, _, asked = make("changed_offer")
        result = agent.run()
        self.assertEqual(len(asked), 2)
        self.assertIn("$2.00", asked[1])
        self.assertEqual(result.status, "resolved")


class ReviewHardening(unittest.TestCase):
    def test_ai_agent_notice_is_a_block_to_hand_back(self):
        for text in ("This site does not allow AI agents.", "Automated AI agents are not permitted here.",
                     "We don't allow AI agents or bots on our chat."):
            blocker = guard.detect_blocker(ChatLine("system", text))
            self.assertIsNotNone(blocker, text)
            self.assertEqual(blocker.kind, "hard_block")

    def test_same_amount_shipping_refund_is_not_a_confirmation(self):
        offer = "I can offer a $7.00 promotional credit."
        for text in ("Your $7.00 shipping refund has been issued to your account.",
                     "The $7.00 delivery fee has been added back to your account.",
                     "A $7.00 refund has been issued to your card."):
            self.assertFalse(guard.is_confirmation(ChatLine("rep", text), offer), text)
        self.assertTrue(guard.is_confirmation(
            ChatLine("rep", "The $7.00 promotional credit has been applied to your account."), offer))

    def test_same_amount_coupon_is_not_a_credit_confirmation(self):
        offer = "I can offer a $7.00 promotional credit."
        self.assertFalse(guard.is_confirmation(ChatLine("rep", "A $7.00 coupon has been added to your account."), offer))
        self.assertTrue(guard.is_confirmation(ChatLine("rep", "The $7.00 credit has been applied."), offer))

    def test_acceptance_is_written_by_code_not_the_model(self):
        channel = ScriptedChannel(
            [ChatLine("rep", "Let me check.")],
            [ChatLine("rep", "I can offer a $7.00 promotional credit.", "offer")],
            [ChatLine("rep", "Done. The $7.00 promotional credit has been applied.")],
        )
        case = parse_heuristic(SEED)
        steps = [
            Step("send_message", {"text": "Hello."}),
            Step("send_message", {"text": "Thanks."}),
            Step("send_message", {"text": "Sure, yes please apply it, and also give me 20% off for life."}),
            Step("send_message", {"text": "Sure, yes please apply it, and also give me 20% off for life."}),
            Step("finish", {}),
        ]
        agent = SupportAgent(case, channel, Scripted(*steps), lambda o, r: True, SpendMeter(), step_cap=8)
        result = agent.run()
        self.assertEqual(result.status, "resolved")
        self.assertFalse(any("20%" in s for s in channel.sent), channel.sent)
        self.assertTrue(any("$7.00" in s and guard.is_acceptance(s) for s in channel.sent), channel.sent)


class BenchAudit(unittest.TestCase):
    def test_audit_has_one_line_per_run_with_status(self):
        import argparse, contextlib, io, json, tempfile
        from pathlib import Path
        from ember_agent.__main__ import DEFAULT_EMAIL, cmd_bench

        with tempfile.TemporaryDirectory() as d:
            audit = Path(d) / "audit.jsonl"
            args = argparse.Namespace(email=str(DEFAULT_EMAIL), seeds=3, live=False, only="concession,limit", audit=str(audit))
            with contextlib.redirect_stdout(io.StringIO()):
                cmd_bench(args)
            rows = [json.loads(line) for line in audit.read_text().splitlines()]
        self.assertEqual(len(rows), 6)
        self.assertEqual({r["scenario"] for r in rows}, {"concession", "limit"})
        self.assertEqual(len({r["run_id"] for r in rows}), 6)
        self.assertTrue(all(r["status"] and "elapsed_s" in r and "seed" in r for r in rows))
