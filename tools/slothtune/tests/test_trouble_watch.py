"""Troubleshoot's live watch (watch.py, server.api_watch, trouble.js) and the group icons on the
problem cards (trouble.js CAT_ICON)."""
import os
import re
import unittest

from slothtune import diagnose, server, watch

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


def msg(text, level="error", count=5, ongoing=True, last=1.0):
    return {"level": level, "text": text, "where": "", "source": "console", "count": count, "recent": count,
            "first_ago_s": 30.0, "last_ago_s": last, "ongoing": ongoing, "repeating": count >= 3}


class PatternTest(unittest.TestCase):
    def test_common_robot_messages_get_a_cause_and_a_fix(self):
        cases = {
            "CAN: Frame not received within timeout (SPARK MAX 12)": "A CAN device stopped answering",
            "[REV] getPosition timed out": "A CAN device stopped answering",
            "Voltage brownout detected": "The battery voltage sagged (a brownout)",
            "Loop time of 0.02s overrun": "The robot code's loop runs late",
            "Joystick Button 1 on port 0 not available, check if controller is plugged in": "A joystick isn't where the code expects it",
            "drive: Output not updated often enough": "A motor's output wasn't updated in time",
            "Unhandled exception: java.lang.NullPointerException": "The robot code crashed and restarted",
            "navX disconnected": "The gyro isn't answering",
            "PhotonVision camera front not connected": "A camera isn't answering",
            "Motor 14 overcurrent fault": "A motor is overloaded or too hot",
        }
        for text, title in cases.items():
            with self.subTest(text=text):
                hit = watch.match(text)
                self.assertIsNotNone(hit)
                self.assertEqual(hit["title"], title)
                self.assertTrue(hit["cause"] and hit["fix"])

    def test_every_problem_it_points_to_exists(self):
        for _p, _t, _c, _f, syms in watch.MESSAGES:
            for s in syms:
                self.assertIn(s, diagnose.BY_ID)

    def test_install_is_not_a_stall(self):
        self.assertIsNone(watch.match("Deploy: install finished"))


class SuggestionsTest(unittest.TestCase):
    def test_ongoing_errors_lead_and_stopped_ones_follow(self):
        r = watch.suggestions([msg("Voltage brownout detected", ongoing=False, last=300),
                               msg("CAN: Frame not received within timeout")], [], [])
        self.assertEqual([i["title"] for i in r["items"]],
                         ["A CAN device stopped answering", "The battery voltage sagged (a brownout)"])
        self.assertEqual(r["items"][0]["state"], "bad")
        self.assertEqual(r["items"][1]["state"], "warn")
        self.assertIn("still happening", r["items"][0]["seen"])
        self.assertEqual(r["items"][0]["problems"][0]["id"], "motor_dead")

    def test_messages_of_one_kind_are_one_line(self):
        r = watch.suggestions([msg("CAN: Frame not received within timeout (SPARK MAX 12)"),
                               msg("CAN: Frame not received within timeout (SPARK MAX 14)")], [], [])
        self.assertEqual(len(r["items"]), 1)
        self.assertEqual(r["items"][0]["more"], 1)

    def test_an_unknown_message_shows_only_when_it_matters(self):
        quiet = watch.suggestions([msg("hello from the robot", level="warn", count=1, ongoing=False)], [], [])
        self.assertEqual(quiet["items"], [])
        loud = watch.suggestions([msg("Something odd", level="warn", count=7)], [], [])
        self.assertEqual(loud["items"][0]["title"], "Something odd")
        self.assertEqual(loud["items"][0]["cause"], "")

    def test_the_wiring_diagnosis_opens_the_wiring_tab(self):
        r = watch.suggestions([], [], [{"level": "error", "title": "CAN cut between FL drive and FL steer", "why": "Past it, silent.",
                                        "fix": "Follow the cable."}, {"level": "info", "title": "fine"}])
        self.assertEqual(len(r["items"]), 1)
        self.assertEqual(r["items"][0]["tab"], "wiring")
        self.assertEqual(r["items"][0]["state"], "bad")

    def test_the_list_is_short(self):
        r = watch.suggestions([msg(f"odd thing {i}", count=9) for i in range(10)], [], [])
        self.assertEqual(len(r["items"]), watch.MAX)
        self.assertEqual(r["hidden"], 10 - watch.MAX)


class EndpointTest(unittest.TestCase):
    def test_without_a_robot_it_says_so_and_lists_nothing(self):
        saved = server.S.link
        server.S.link = None
        try:
            r = server.api_watch()
        finally:
            server.S.link = saved
        self.assertEqual(r, {"ok": True, "connected": False, "items": [], "hidden": 0})
        self.assertIs(server.GET["/api/watch"], server.api_watch)


class PageTest(unittest.TestCase):
    def test_the_watch_sits_at_the_top_and_repaints_alone(self):
        js = read("trouble.js")
        self.assertIn('<div class="panel ts-watch" id="ts-watch">', js)
        self.assertLess(js.index('id="ts-watch"'), js.index('data-tip="trouble.list"'))
        self.assertIn('App.api("/api/watch")', js)
        self.assertIn("if (box._k === key)", js)
        tips = read("tips.js")
        for k in ("trouble.watch", "trouble.watch-wiring"):
            self.assertIn(f'"{k}":', tips)
        css = read("style.css")
        self.assertIn(".ts-home { height: var(--work-h); grid-template-rows: auto auto minmax(0, 1fr); }", css)

    def test_every_group_has_an_icon(self):
        js = read("trouble.js")
        icons = set(re.findall(r"^    (\w+): \"M", js, re.M))
        keys = {k for k, *_ in diagnose.ISSUES} | {k for k, *_ in diagnose.DEVICES} | {k for k, *_ in diagnose.CAUSES}
        self.assertEqual(keys - icons, set())
        self.assertIn('<span class="g">${cardCats(s)}</span>', js)
        self.assertIn('aria-hidden="true"><path d="${CAT_ICON[k]}"/></svg>', js)


if __name__ == "__main__":
    unittest.main()
