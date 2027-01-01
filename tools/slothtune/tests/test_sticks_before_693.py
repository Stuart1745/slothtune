"""Decision 693: a joystick check saved before the fix does not answer for it.

The stick questions take a suggestion from the last saved joystick checks (decision 512). After the
controller was swapped and "I did the fix" pressed, the Test again step still said "The last joystick
checks: ... rested up to 0.14 from center ... Press No if you agree", from the check saved before the
swap. Checks saved before the fix now suggest nothing, and the page says to run the check again."""

import time
import types
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog, controllers as C
from slothtune import diagnose as G
from slothtune import server
from slothtune.tests.test_stick_questions_512 import NOW, check, own

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
PY = (Path(__file__).resolve().parent.parent / "server.py").read_text(encoding="utf-8").replace("\r\n", "\n")
P = own("LeftY", "LeftX", "RightX")
SAVED = time.mktime(time.strptime("20261226-120000", "%Y%m%d-%H%M%S"))     # when check() says it was saved
PAST = "Driver (Dec 26) rested up to 0.14 from center, past the code's 0.1 deadband"


class TheAnswer(unittest.TestCase):
    def test_no_fix_reads_as_before(self):
        self.assertEqual(C.rest_answer([check("Driver", 0.14)], P, NOW), {"level": "warn", "said": PAST})
        self.assertEqual(C.rest_answer([check("Driver", 0.14)], P, NOW, since=None), {"level": "warn", "said": PAST})

    def test_saved_before_the_fix_it_is_from_before(self):
        got = C.rest_answer([check("Driver", 0.14)], P, NOW, since=SAVED + 60)
        self.assertEqual(got, {"level": "before", "said": PAST})

    def test_a_fine_one_from_before_the_fix_is_no_yes_either(self):
        got = C.rest_answer([check("Driver", 0.03)], P, NOW, since=SAVED + 60)
        self.assertEqual(got["level"], "before")
        self.assertIn("Driver (Dec 26) rested within 0.03 of center", got["said"])

    def test_saved_since_the_fix_it_answers(self):
        self.assertEqual(C.rest_answer([check("Driver", 0.14)], P, NOW, since=SAVED - 60), {"level": "warn", "said": PAST})

    def test_the_ones_saved_since_answer_alone(self):
        """The driver's controller was swapped and checked again: the old reading of it is gone, and the
        operator's from before the fix says nothing either way."""
        log = [check("Driver", 0.14, "20261226-110000"), check("Operator", 0.2, "20261226-110000"), check("Driver", 0.02)]
        got = C.rest_answer(log, P, NOW, since=SAVED - 60)
        self.assertEqual(got["level"], "ok")
        self.assertIn("Driver (Dec 26) rested within 0.02 of center", got["said"])
        self.assertNotIn("Operator", got["said"])

    def test_saved_in_the_same_second_as_the_fix_counts_as_before(self):
        self.assertEqual(C.rest_answer([check("Driver", 0.14)], P, NOW, since=SAVED)["level"], "before")

    def test_nothing_saved_is_still_nothing(self):
        self.assertIsNone(C.rest_answer([], P, NOW, since=SAVED))


class TheQuestions(unittest.TestCase):
    BEFORE = {"level": "before", "said": PAST}

    def test_from_before_the_fix_it_suggests_nothing_and_carries_the_words(self):
        for (sid, short), by in G.STICK_CHECKS.items():
            if by != "rest":
                continue
            ev = G.add_sticks(G.evaluate(sid), rest=self.BEFORE)
            c = next(c for c in ev["checks"] if c["short"] == short)
            self.assertEqual(c["sticks_before"], PAST, short)
            self.assertIsNone(c.get("suggest"), short)
            self.assertNotIn("evidence", c, short)
            self.assertIsNone(c.get("auto_answer"))

    def test_the_code_question_is_not_touched(self):
        ok = {"level": "ok", "said": "fine"}
        ev = G.add_sticks(G.evaluate("creeps_when_idle"), code=ok, rest=self.BEFORE)
        c = next(c for c in ev["checks"] if c["short"] == "Every stick has a deadband")
        self.assertEqual((c["suggest"], c["suggest_by"]), ("yes", "code"))
        self.assertNotIn("sticks_before", c)


class Server(unittest.TestCase):
    def setUp(self):
        self.entries = []
        for target, name, value in ((server.S, "project", types.SimpleNamespace(name="R")), (server, "_keeps_cases", lambda: True),
                                    (caselog, "open_case", lambda robot, sid, title, create=True: ({"entries": self.entries}, True))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_the_open_case_gives_when_each_fix_was_marked(self):
        self.entries[:] = [{"t": 5.0, "kind": "open"}, {"t": 9.0, "kind": "answer", "check": 0, "after": True, "why": "fixed"}]
        self.assertEqual(server._open_fixes("creeps_when_idle"), {0: 9.0})

    def test_no_case_kept_or_none_open(self):
        self.entries[:] = [{"t": 9.0, "kind": "answer", "check": 0, "after": True, "why": "fixed"}]
        with mock.patch.object(server, "_keeps_cases", lambda: False):
            self.assertEqual(server._open_fixes("creeps_when_idle"), {})
        with mock.patch.object(caselog, "open_case", lambda robot, sid, title, create=True: (None, False)):
            self.assertEqual(server._open_fixes("creeps_when_idle"), {})
        with mock.patch.object(server.S, "project", None):
            self.assertEqual(server._open_fixes("creeps_when_idle"), {})

    def test_a_record_that_can_not_be_read_changes_nothing(self):
        def broken(*a, **k):
            raise OSError("no")
        with mock.patch.object(caselog, "open_case", broken), mock.patch.object(server, "_trace", lambda: None):
            self.assertEqual(server._open_fixes("creeps_when_idle"), {})

    def test_the_fix_of_the_stick_question_is_the_one_asked_about(self):
        self.assertIn('if i in fixed and diagnose.STICK_CHECKS.get((ev.get("id"), c.get("short"))) == "rest"), None)', PY)
        self.assertIn("controllers.rest_answer(runs.controller_log(), S.project, since=since)", PY)


class Page(unittest.TestCase):
    def test_it_says_so_and_to_run_it_again(self):
        at = JS.index("if (k.sticks_before) return ")
        line = JS[at:JS.index("\n", at)]
        for part in ('data-tip="trouble.sticks-before"', "<b>The last joystick check was made before ${theFix}.</b>",
                     "<span>Before the fix: ${esc(k.sticks_before)}.</span>", "<span>Run it again: press Open the Joysticks tab.</span>"):
            self.assertIn(part, line)
        self.assertNotIn("Press No if you agree", line)
        self.assertNotIn(" warn", line, "plain: it is not a finding")

    def test_the_fix_step_does_not_show_it(self):
        self.assertLess(JS.index('    if (fixing) return "";\n'), JS.index("if (k.sticks_before) return "))

    def test_the_button_it_names_is_the_check_s_own(self):
        self.assertIn('controllers: "Joysticks"', JS)
        self.assertIn("`Open the ${TAB_NAME[a.tab] || a.tab} tab`", JS)

    def test_its_tip(self):
        self.assertIn('"trouble.sticks-before": [', (WEB / "tips.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
