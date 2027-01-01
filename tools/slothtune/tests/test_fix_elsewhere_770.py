"""Decision 770: a fix marked done in any problem makes an earlier tool result one from before the fix.

What the Wiggle test, the Termination check and the hand test found speaks to their checks for fifteen minutes
(decisions 766 to 768). Only the fix of the check it spoke to made it old, so another problem went on saying
what had just been put right. The page names the fix, and says to run the tool again."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog, server
from slothtune import diagnose as D

JS = (Path(__file__).resolve().parent.parent / "web" / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
NOW = 1_800_000_000.0
BAD = {"ok": False, "said": "CAN link 3 dropped", "t": NOW - 60}
HAND = {"kinds": ["wheel"], "done": True, "t": NOW - 60, "results": [{"kind": "wheel", "what": "back", "text": "FL counts backwards."}]}


def ev(sid):
    return {"id": sid, "checks": [{"short": c["short"]} for c in D.BY_ID[sid]["checks"]]}


def told(out):
    return [c for c in out["checks"] if len(c) > 1]


class TheAnswer(unittest.TestCase):
    def test_a_fix_elsewhere_after_the_tool_ran(self):
        last = {"t": NOW - 30, "for": "CAN plugs latched"}
        for add, sid, found, key in ((D.add_wiggle, "jerky", BAD, "wiggle_before"), (D.add_ohms, "can_errors", BAD, "ohms_before"),
                                     (D.add_hand, "drive_encoder", HAND, "hand_before")):
            c, = told(add(ev(sid), found, {}, NOW, last))
            self.assertEqual((c.get("suggest"), bool(c[key]), c["before_for"]), (None, True, "CAN plugs latched"), sid)
            c, = told(add(ev(sid), found, {}, NOW, dict(last, t=NOW - 90)))
            self.assertEqual((c["suggest"], "before_for" in c), ("no", False), "the tool ran after that fix")
            self.assertEqual(told(add(ev(sid), found, {}, NOW, None))[0]["suggest"], "no")

    def test_the_checks_own_fix_is_just_the_fix(self):
        i = next(i for i, c in enumerate(ev("jerky")["checks"]) if c["short"] == "Wiggle test clean")
        c, = told(D.add_wiggle(ev("jerky"), BAD, {i: NOW - 30}, NOW, {"t": NOW - 30, "for": "Wiggle test clean"}))
        self.assertEqual((c["wiggle_before"], "before_for" in c), (BAD["said"], False))


class TheCaseLog(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "cases.jsonl")

    def case(self, robot, symptom, t, short=None, why="fixed", close=False):
        c, _ = caselog.open_case(robot, symptom, symptom, path=self.path, now=t)
        if short:
            caselog.add(c["id"], "answer", self.path, t + 1, check=0, short=short, why=why)
        if close:
            caselog.add(c["id"], "close", self.path, t + 2, result="fixed")

    def last(self, robot="Robot", ago=900.0):
        return caselog.last_fix(robot, NOW - ago, self.path, NOW)

    def test_the_newest_fix_on_this_robot_in_any_problem_open_or_closed(self):
        self.assertIsNone(self.last())
        self.case("Robot", "jerky", NOW - 400, "Older")
        self.case("Robot", "drives_sideways", NOW - 300, "One wheel rolled, one moves", close=True)
        self.case("Robot", "gyro", NOW - 200, "Asked again by a deploy", why="deploy")
        self.case("Other", "jerky", NOW - 100, "Another robot's")
        self.assertEqual(self.last(), {"t": NOW - 299, "for": "One wheel rolled, one moves"})
        self.assertIsNone(self.last(ago=250.0), "nothing that old is asked about")

    def test_the_server_asks_for_as_long_as_a_result_speaks(self):
        class P:
            name = "Robot"
        now = time.time()
        with mock.patch.object(caselog, "CASES", self.path), mock.patch.object(server.S, "project", P()), \
                mock.patch.object(server, "_keeps_cases", lambda: True):
            self.case("Robot", "jerky", now - 1000, "Too old")
            self.assertIsNone(server._last_fix())
            self.case("Robot", "gyro", now - 100, "New")
            self.assertEqual(server._last_fix()["for"], "New")
            with mock.patch.object(server, "_keeps_cases", lambda: False):
                self.assertIsNone(server._last_fix())


class ThePage(unittest.TestCase):
    def test_the_fix_is_named_when_it_was_another_checks(self):
        self.assertIn('const theFix = k.before_for ? `the fix for \\u201c${esc(k.before_for)}\\u201d` : "the fix";', JS)
        self.assertEqual(JS.count("was made before ${theFix}.</b>"), 4, "the three, and the joystick check (771)")


if __name__ == "__main__":
    unittest.main()
