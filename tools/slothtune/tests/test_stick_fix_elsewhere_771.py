"""Decision 771: a fix of the sticks made in another problem makes a saved joystick check one from before the fix.

Two problems take "do the sticks rest at 0?" from the last saved joystick checks (decision 512), and only that
check's own fix made them old (693). A controller swapped in one problem left the other reading the old one. Only
fixes that change the sticks, their deadband or the controller count: a joystick check is good for days."""

import os
import tempfile
import time
import unittest
from unittest import mock

from slothtune import caselog, controllers, runs, server
from slothtune import diagnose as D
from slothtune.tests.test_stick_questions_512 import check, own

REST = {"creeps_when_idle": "Sticks read 0 let go", "wont_drive_straight": "Turning stick reads 0"}


class TheFixes(unittest.TestCase):
    def test_each_is_a_check_there_is_and_its_fix_changes_the_sticks(self):
        self.assertEqual(len(D.STICK_FIXES), 8)
        for sid, short in D.STICK_FIXES:
            fix = D._named(sid, short)["fix"]
            self.assertRegex(fix, r"deadband|controller", (sid, short))

    def test_no_other_fix_sets_a_deadband_or_swaps_a_controller(self):
        import re
        found = {(s["id"], c["short"]) for s in D.SYMPTOMS for c in s["checks"]
                 if re.search(r"deadband|(?:new|another) controller|replace the joystick", c.get("fix") or "")}
        self.assertEqual(found, set(D.STICK_FIXES))


class TheServer(unittest.TestCase):
    """The whole of api_diagnose, with a case log and joystick checks of its own."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.now = time.time()
        self.log = []
        p = own("LeftY", "LeftX", "RightX")
        p.name = "Robot"
        for target, name, value in ((caselog, "CASES", os.path.join(d.name, "cases.jsonl")), (server, "_keeps_cases", lambda: True),
                                    (server.S, "project", p), (server.S, "link", None), (server.S, "netcheck_last", None),
                                    (server.yagslcfg, "lint", lambda p: []), (server.yagslcfg, "not_judged", lambda p: {}),
                                    (server, "_robot_team", lambda: None), (server, "_trace", lambda: None), (runs, "controller_log", lambda *a, **k: self.log)):
            m = mock.patch.object(target, name, value)
            m.start()
            self.addCleanup(m.stop)
        self.robot = p.name

    def saved(self, ago, off=0.14):
        self.log.append(check("Driver", off, time.strftime("%Y%m%d-%H%M%S", time.localtime(self.now - ago))))

    def fix(self, sid, short, ago, robot=None):
        c, _ = caselog.open_case(robot or self.robot, sid, sid, now=self.now - ago - 1)
        i = next(i for i, x in enumerate(D.BY_ID[sid]["checks"]) if x["short"] == short)
        caselog.add(c["id"], "answer", now=self.now - ago, check=i, short=short, why="fixed")

    def ask(self, sid):
        return next(c for c in server.api_diagnose(sid)["checks"] if c["short"] == REST[sid])

    def test_a_controller_swapped_in_another_problem(self):
        self.saved(7200)
        self.assertEqual(self.ask("creeps_when_idle")["suggest"], "no")
        self.fix("button_wrong", "The button itself works", 3600)
        for sid in REST:
            c = self.ask(sid)
            self.assertEqual((c.get("suggest"), c["before_for"]), (None, "The button itself works"), sid)
            self.assertIn("rested up to 0.14", c["sticks_before"])
        self.saved(60, 0.02)
        self.assertEqual(self.ask("creeps_when_idle")["suggest"], "yes", "checked again since")

    def test_a_fix_of_something_else_or_of_another_robot_leaves_it(self):
        self.saved(7200)
        self.fix("cuts_out", "CAN plugs latched", 3600)
        self.fix("button_wrong", "The button itself works", 3600, robot="Another robot")
        c = self.ask("creeps_when_idle")
        self.assertEqual((c["suggest"], "sticks_before" in c), ("no", False))

    def test_its_own_fix_is_just_the_fix_until_a_newer_one(self):
        self.saved(7200)
        self.fix("creeps_when_idle", REST["creeps_when_idle"], 3600)
        c = self.ask("creeps_when_idle")
        self.assertEqual((bool(c["sticks_before"]), "before_for" in c), (True, False))
        self.fix("twitchy", "Stick inputs shaped", 1800)
        self.assertEqual(self.ask("creeps_when_idle")["before_for"], "Stick inputs shaped")

    def test_it_looks_back_as_far_as_a_joystick_check_counts(self):
        self.saved(3 * 86400)
        self.fix("twitchy", "Stick inputs shaped", 2 * 86400)
        self.assertGreater(controllers.REST_DAYS, 3)
        self.assertEqual(self.ask("creeps_when_idle")["before_for"], "Stick inputs shaped")


if __name__ == "__main__":
    unittest.main()
