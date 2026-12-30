"""Decision 692: after a fix, the match logs that pointed at a check are said to be from before it.

A problem opened from the After the match list asks first the check its evidence points at, under an
orange "The logs point here" (decision 505). After "I did the fix" the Test again step still showed that
note, as if the logs had looked again: no match has been played since. On a check whose fix was marked
after the logs pointed at it, the note is plain and says the logs are from before the fix."""

import unittest
from pathlib import Path

from slothtune import diagnose as D
from slothtune import server

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
PY = (Path(__file__).resolve().parent.parent / "server.py").read_text(encoding="utf-8").replace("\r\n", "\n")
LOG = {"check": "CAN plugs latched", "said": "Off the CAN bus: one controller (longest 1.20 s)"}
T = 1_800_000_000.0


def fixed(check, t):
    return {"t": t, "kind": "answer", "check": check, "after": True, "why": "fixed"}


class Evaluate(unittest.TestCase):
    def at(self, before=()):
        ev = D.from_log(D.evaluate("cuts_out"), LOG, before)
        i = next(i for i, c in enumerate(ev["checks"]) if c["short"] == LOG["check"])
        return ev, i

    def test_without_a_fix_it_reads_as_before(self):
        ev, i = self.at()
        self.assertEqual(ev["checks"][i]["from_log"], LOG["said"])
        self.assertNotIn("from_log_before", ev["checks"][i])
        self.assertEqual(D.from_log(D.evaluate("cuts_out"), LOG), ev, "the third argument can be left out")

    def test_the_check_the_logs_point_at_is_marked_when_its_fix_came_after(self):
        _, i = self.at()
        ev, _ = self.at({i})
        self.assertIs(ev["checks"][i]["from_log_before"], True)
        self.assertEqual(ev["checks"][i]["from_log"], LOG["said"], "what the logs saw is still shown")

    def test_a_fix_on_another_check_marks_nothing(self):
        _, i = self.at()
        ev, _ = self.at({i + 1, 0} - {i})
        self.assertFalse(any(c.get("from_log_before") for c in ev["checks"]))

    def test_it_still_answers_nothing(self):
        _, i = self.at()
        ev, _ = self.at({i})
        self.assertIsNone(ev["checks"][i].get("auto_answer"))
        self.assertIsNone(ev["checks"][i].get("suggest"))


class Server(unittest.TestCase):
    def test_a_fix_marked_after_the_logs_pointed_here(self):
        case = {"entries": [{"t": T, "kind": "open"}, fixed(2, T + 60), fixed(5, T + 90)]}
        self.assertEqual(server._log_before(case, T), {2, 5})

    def test_a_problem_opened_from_the_logs_again_after_the_fix_is_left_alone(self):
        """That log may be a newer match: the tool can't tell, so it says what it said."""
        case = {"entries": [fixed(2, T + 60), fixed(5, T + 600)]}
        self.assertEqual(server._log_before(case, T + 300), {5})

    def test_not_known_when_or_no_case(self):
        self.assertEqual(server._log_before({"entries": [fixed(2, T)]}, None), set())
        self.assertEqual(server._log_before(None, T), set())
        self.assertEqual(server._log_before({"entries": []}, T), set())

    def test_a_case_started_over_forgets_its_fixes(self):
        case = {"entries": [fixed(2, T + 60), {"t": T + 90, "kind": "pickup", "how": "start"}]}
        self.assertEqual(server._log_before(case, T), set())

    def test_the_case_remembers_when_the_logs_pointed_here(self):
        self.assertIn('"log": log or mine.get("log"), "log_at": time.time() if log else mine.get("log_at"),', PY)
        self.assertIn('diagnose.from_log(ev, S.case["log"], _log_before(c, S.case["log_at"]))', PY)


class Page(unittest.TestCase):
    def test_the_note_is_plain_and_says_before_the_fix(self):
        at = JS.index("const evidenceHtml = ")
        line = JS[at:JS.index("knownHtml(k, i);", at)]
        self.assertIn('k.from_log_before\n    ? `<div class="ts-note" data-tip="trouble.from-log-before" data-quiet><b>Before the fix, the logs pointed here:</b>', line)
        self.assertIn('`<div class="ts-note warn" data-tip="trouble.from-log" data-quiet><b>The logs point here:</b>', line)
        self.assertEqual(line.count("${esc(k.from_log)}"), 2, "what the logs saw, either way")

    def test_its_tip(self):
        self.assertIn('"trouble.from-log-before": [', (WEB / "tips.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
