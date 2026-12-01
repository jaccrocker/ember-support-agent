import threading
import time
import unittest

from ember_agent.sessions import SessionStore


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class SessionTests(unittest.TestCase):
    def test_sessions_are_isolated(self):
        store = SessionStore()
        a_id, a = store.create()
        b_id, b = store.create()
        a.push("line", {"text": "hi"})
        self.assertNotEqual(a_id, b_id)
        self.assertEqual(b.snapshot()["events"], [])
        self.assertEqual(store.get(a_id), a)

    def test_approve_blocks_until_answer(self):
        _, s = SessionStore().create()
        out = []
        t = threading.Thread(target=lambda: out.append(s.approve("$5 credit", "take it")))
        t.start()
        time.sleep(0.05)
        self.assertEqual(s.snapshot()["pending"]["offer"], "$5 credit")
        s.answer(True)
        t.join(2)
        self.assertEqual(out, [True])
        self.assertIsNone(s.snapshot()["pending"])

    def test_answer_must_name_the_open_offer_once(self):
        _, s = SessionStore().create()
        out = []
        t = threading.Thread(target=lambda: out.append(s.approve("$7 credit", "take it")))
        t.start()
        time.sleep(0.05)
        offer_id = s.snapshot()["pending"]["id"]
        self.assertFalse(s.answer(True, "not-the-id"))
        self.assertTrue(s.snapshot()["pending"])  # still waiting
        self.assertTrue(s.answer(True, offer_id))
        t.join(2)
        self.assertEqual(out, [True])
        self.assertFalse(s.answer(True, offer_id))  # one use

    def test_expire_declines_pending_approval(self):
        _, s = SessionStore().create()
        out = []
        t = threading.Thread(target=lambda: out.append(s.approve("x", "")))
        t.start()
        time.sleep(0.05)
        s.expire()
        t.join(2)
        self.assertEqual(out, [False])

    def test_store_cap_returns_none(self):
        store = SessionStore(max_sessions=2)
        for _ in range(2):
            store.create()[1].started = True
        self.assertIsNone(store.create())

    def test_full_store_evicts_oldest_idle_session(self):
        clock = Clock()
        store = SessionStore(max_sessions=2, min_idle_seconds=60, clock=clock)
        first_id, _ = store.create()
        clock.t = 1
        store.create()[1].started = True
        clock.t = 2
        self.assertIsNone(store.create())  # nothing idle for 60s yet: a flood cannot evict visitors
        clock.t = 70
        self.assertIsNotNone(store.create())
        self.assertIsNone(store.get(first_id))

    def test_purge_drops_old_sessions_and_expires_them(self):
        clock = Clock()
        store = SessionStore(max_sessions=1, ttl_seconds=10, clock=clock)
        _, s = store.create()
        out = []
        t = threading.Thread(target=lambda: out.append(s.approve("x", "")))
        t.start()
        time.sleep(0.05)
        clock.t = 11
        self.assertEqual(store.purge(), 1)
        t.join(2)
        self.assertEqual(out, [False])
        self.assertIsNotNone(store.create())


if __name__ == "__main__":
    unittest.main()
