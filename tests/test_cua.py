import unittest

from ember_agent.cua_chat import CuaChannel, CuaError, parse_conversation


def tree(messages, enabled=True):
    rows = ['- [0] AXWindow "Customer Service Chat - Google Chrome"', '  - [9] AXWebArea "Customer Service Chat"',
            '    - [10] AXStaticText = "cartly"', '    - AXGroup "Conversation"']
    rows += [f'      - [{20 + i}] AXStaticText = "{m}"' for i, m in enumerate(messages)]
    flag = "" if enabled else " [enabled=false]"
    rows += [f'    - [40] AXTextField "Type your message"{flag}', '    - [41] AXButton "Send"',
             '    - [42] AXStaticText = "Chats may be reviewed to improve our service."']
    return "\n".join(rows)


class FakeDriver:
    """Plays the merchant page: shows lines after a number of reads, echoes what is typed."""

    def __init__(self, greeting="Hello, this is Dana.", windows=None):
        self.log, self.script, self.reads, self.typed = [greeting], [], 0, []
        self.windows = windows if windows is not None else [{"pid": 7, "window_id": 9, "title": "Customer Service Chat"}]
        self.enabled, self.drop_echo, self.fail_steps, self.lose = True, False, False, 0

    def __call__(self, tool, args):
        if tool == "list_windows":
            return {"windows": self.windows}
        if tool == "get_window_state":
            self.reads += 1
            for due, line in list(self.script):
                if self.reads >= due:
                    self.log.append(line)
                    self.script.remove((due, line))
            return {"tree_markdown": tree(self.log, self.enabled)}
        if tool == "run_steps":
            if self.fail_steps:
                return {"ok": False, "failed_step": 0}
            text = args["steps"][0]["set_value"]["value"]
            self.typed.append(text)
            if self.lose:
                self.lose -= 1
            elif not self.drop_echo:
                self.log.append(text)
            return {"ok": True}
        raise AssertionError(tool)


def channel(drv, **kw):
    clock = {"t": 0.0}
    def sleep(s):
        clock["t"] += s
    return CuaChannel(call=drv, sleep=sleep, clock=lambda: clock["t"], reply_timeout=5, poll=0.5, **kw)


class ParseTests(unittest.TestCase):
    def test_reads_only_the_conversation_group(self):
        self.assertEqual(parse_conversation(tree(["a", 'say "hi"']), "Conversation"), ["a", 'say "hi"'])

    def test_missing_group_is_an_error(self):
        with self.assertRaises(CuaError):
            parse_conversation('- [1] AXStaticText = "x"', "Conversation")


class ChannelTests(unittest.TestCase):
    def test_greeting_then_reply_without_echoing_our_message(self):
        d = FakeDriver()
        ch = channel(d)
        self.assertEqual([l.text for l in ch.read()], ["Hello, this is Dana."])
        d.script = [(d.reads + 4, "Sorry about the delay.")]
        ch.send("My order is late.")
        got = ch.read()
        self.assertEqual([(l.role, l.text) for l in got], [("rep", "Sorry about the delay.")])
        self.assertEqual(d.typed, ["My order is late."])

    def test_typing_indicator_is_not_a_message(self):
        d = FakeDriver()
        ch = channel(d)
        ch.read()
        d.script = [(d.reads + 1, "Dana is typing"), (d.reads + 3, "Done.")]
        ch.send("hi")
        self.assertEqual([l.text for l in ch.read()], ["Done."])

    def test_ended_chat_sets_closed(self):
        d = FakeDriver()
        ch = channel(d)
        ch.read()
        d.script = [(d.reads + 2, "Thanks, take care."), (d.reads + 2, "This chat has ended.")]
        ch.send("thanks")
        lines = ch.read()
        self.assertEqual([l.text for l in lines], ["Thanks, take care."])
        self.assertTrue(ch.closed)
        with self.assertRaises(CuaError):
            ch.send("more")

    def test_waits_for_a_disabled_box_then_gives_up(self):
        d = FakeDriver()
        ch = channel(d)
        ch.read()
        d.enabled = False
        with self.assertRaises(CuaError):
            ch.send("hi")
        self.assertEqual(d.typed, [])

    def test_missing_echo_raises(self):
        d = FakeDriver()
        ch = channel(d)
        ch.read()
        d.drop_echo = True
        with self.assertRaises(CuaError):
            ch.send("hi")
        self.assertEqual(d.typed, ["hi", "hi", "hi"])

    def test_two_exchanges_then_a_quiet_read_returns_empty(self):
        d = FakeDriver()
        ch = channel(d)
        ch.read()
        for n, reply in enumerate(("one", "two")):
            d.script = [(d.reads + 2, reply)]
            ch.send(f"m{n}")
            self.assertEqual([l.text for l in ch.read()], [reply])
        self.assertEqual(ch.read(), [])

    def test_retries_when_the_first_press_is_lost(self):
        d = FakeDriver()
        ch = channel(d)
        ch.read()
        d.lose = 1
        ch.send("hi")
        self.assertEqual(d.typed, ["hi", "hi"])
        self.assertEqual(d.log.count("hi"), 1)

    def test_failed_type_step_raises_and_no_window_message(self):
        d = FakeDriver()
        ch = channel(d)
        ch.read()
        d.fail_steps = True
        with self.assertRaises(CuaError):
            ch.send("hi")
        with self.assertRaises(CuaError) as cm:
            channel(FakeDriver(windows=[{"pid": 1, "window_id": 2, "title": "Inbox"}])).read()
        self.assertIn("Open the support chat in Chrome", str(cm.exception))

    def test_two_matching_windows_are_refused(self):
        wins = [{"pid": 1, "window_id": 2, "title": "Customer Service Chat"}, {"pid": 1, "window_id": 3, "title": "Customer Service Help"}]
        with self.assertRaises(CuaError) as cm:
            channel(FakeDriver(windows=wins)).read()
        self.assertIn("2", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
