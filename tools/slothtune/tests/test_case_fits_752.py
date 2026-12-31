"""Decision 752: an answer is written in the case it was checked against, and a problem opens whatever its
saved case holds.

Two page walks run at once against one copy of the tool showed both halves. The server checked an answer
against the open case (the right problem, a check number that problem has) and then wrote it in "the open
case", which another request had changed in between: the answer landed in another problem's record, under a
check number that problem may not have. The page then took the walk's place from the record's check numbers
as they stood, read a check that isn't there, and the problem would not open at all. A record kept by an
older version of the tool, from before a check was moved or taken out, would do the same.

Now the server writes in the case it checked, or refuses the way decision 715 does; and the page walks only
the answers that fit the checks the problem has today (the same rule the saved answers already followed)."""

import json
import subprocess
import unittest
from unittest import mock

from slothtune import caselog as CL, diagnose, server
from slothtune.tests.test_right_record_715 import JS, Case


class WrittenWhereItWasChecked(Case):
    """A problem opened while an answer is being filed: what `_case_gains` stands in for here."""

    def setUp(self):
        super().setUp()
        self.shakes = self.do("open", symptom="pod_oscillates")["case"]["id"]
        self.slow = None
        gains = server._case_gains

        def between():
            if self.slow is None:      # once: the other problem's own opening reads the gains too
                self.slow = "opening"
                self.slow = self.do("open", symptom="pod_slow")["case"]["id"]
            return gains()
        p = mock.patch.object(server, "_case_gains", between)
        p.start()
        self.addCleanup(p.stop)

    def answers(self, cid):
        return [e for e in CL.case(cid)["entries"] if e["kind"] == "answer" and e.get("by") == "you"]

    def test_the_two_problems_differ_in_how_many_checks_they_have(self):
        many, few = (len(diagnose.BY_ID[s]["checks"]) for s in ("pod_oscillates", "pod_slow"))
        self.assertGreater(many, few, "the answer below is for a check the second problem doesn't have")

    def test_an_answer_never_lands_in_the_problem_opened_meanwhile(self):
        last = len(diagnose.BY_ID["pod_oscillates"]["checks"]) - 1
        r = self.do("answer", check=last, a="no", symptom="pod_oscillates")
        self.assertEqual((r["ok"], r["code"]), (False, "NO_CASE"))
        self.assertEqual(server.S.case["id"], self.slow, "the problem opened meanwhile is the open one")
        self.assertEqual(self.answers(self.slow), [], "and nothing was written in its record")
        self.assertEqual(self.answers(self.shakes), [], "nor half-written in the first")

    def test_the_page_opens_its_own_again_and_the_answer_lands_there(self):
        last = len(diagnose.BY_ID["pod_oscillates"]["checks"]) - 1
        self.assertEqual(self.do("answer", check=last, a="no", symptom="pod_oscillates")["code"], "NO_CASE")
        self.assertEqual(self.do("open", symptom="pod_oscillates")["case"]["id"], self.shakes)
        self.assertTrue(self.do("answer", check=last, a="no", symptom="pod_oscillates")["ok"])
        self.assertEqual([(e["check"], e["a"]) for e in self.answers(self.shakes)], [(last, "no")])
        self.assertEqual(self.answers(self.slow), [])

    def test_a_note_and_its_fixed_are_refused_the_same_way(self):
        for action, more in (("note", {"text": "Swapped the cable."}), ("close", {"result": "fixed"})):
            self.slow = "not yet"                      # this opening is not the one in between
            self.do("open", symptom="pod_oscillates")
            self.slow = None
            r = self.do(action, symptom="pod_oscillates", **more)
            self.assertEqual((r["ok"], r["code"]), (False, "NO_CASE"), action)
            kinds = self.kinds(self.slow)
            self.assertNotIn("note", kinds, action)
            self.assertNotIn("close", kinds, action)
            self.assertEqual(CL.case(self.slow)["status"], "open", "the other problem's case was not closed")
            self.assertEqual(server.S.case["id"], self.slow, "and it is still the open one")


class StillCostsNothing(Case):
    def test_a_record_that_cannot_be_written_does_not_refuse_the_answer(self):
        cid = self.do("open", symptom="pod_slow")["case"]["id"]
        with mock.patch.object(CL, "add", side_effect=OSError("disk full")), mock.patch.object(server, "_trace", lambda: None), \
                mock.patch.object(server, "_case_gains", lambda: None):
            r = self.do("answer", check=1, a="no", symptom="pod_slow")
        self.assertTrue(r["ok"], "the record never costs the work")
        self.assertEqual(server.S.case["id"], cid)

    def test_an_answer_with_nothing_in_between_is_written_as_before(self):
        cid = self.do("open", symptom="pod_slow")["case"]["id"]
        self.assertTrue(self.do("answer", check=1, a="no", symptom="pod_slow")["ok"])
        self.assertTrue(self.do("note", text="Swapped the cable.", symptom="pod_slow")["ok"])
        self.assertTrue(self.do("close", result="fixed", symptom="pod_slow")["ok"])
        self.assertEqual(self.kinds(cid)[-3:], ["answer", "note", "close"])
        self.assertIsNone(server.S.case, "its fixed closes the case")


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


WALK = ("let again = -1, goneAsk = -1, fixedSet = new Set(), tries = {};\n"
        + cut("  const caseFits = ", "  // Decision 465: what the robot is doing")
        + "const [entries, checks] = JSON.parse(process.argv[1]);\n"
          "walkFromCase(caseFits({ status: 'open', entries }, checks));\n"
          "console.log(JSON.stringify({ fixed: [...fixedSet], again, goneAsk, tries }));")
CHECKS = [{"short": "Cable seated"}, {"short": "Fuse good"}, {"q": "Is the breaker pressed in?"}]


def ans(check, a=None, why=None, short=..., by="you"):
    e = {"kind": "answer", "check": check, "a": a, "by": by, "why": why}
    if short is not ...:
        e["short"] = short
    elif 0 <= check < len(CHECKS):
        e["short"] = CL.short_of(CHECKS[check])
    else:
        e["short"] = "Another problem's check"
    return e


def walk(entries, checks=None):
    out = subprocess.run(["node", "-e", WALK, json.dumps([entries, CHECKS if checks is None else checks])],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-600:]
    return json.loads(out.stdout)


class ThePageWalksTodaysChecks(unittest.TestCase):
    def test_a_fix_being_tested_carries_on_as_before(self):
        self.assertEqual(walk([ans(1, "no"), ans(1, None, "fixed")])["again"], 1)

    def test_a_check_number_the_problem_does_not_have_is_left_out(self):
        # What stopped the page: "the fix is in, test it again" for check 8 of a problem with three checks.
        w = walk([ans(8, "no"), ans(8, None, "fixed")])
        self.assertEqual((w["again"], w["goneAsk"], w["fixed"]), (-1, -1, []))

    def test_so_the_step_before_it_is_still_where_the_walk_stands(self):
        w = walk([ans(1, "no"), ans(1, None, "fixed"), ans(8, "no"), ans(8, None, "fixed")])
        self.assertEqual(w["again"], 1)

    def test_an_answer_for_a_check_that_has_since_changed_places_is_left_out(self):
        w = walk([ans(1, "no", short="Cable seated"), ans(1, None, "fixed", short="Cable seated")])
        self.assertEqual(w["again"], -1, "check 2 is another check now")

    def test_a_check_with_no_short_name_is_known_by_its_question(self):
        self.assertEqual(walk([ans(2, "no"), ans(2, None, "fixed")])["again"], 2)

    def test_an_old_record_with_no_name_on_the_answer_counts_by_its_place(self):
        w = walk([{"kind": "answer", "check": 0, "a": None, "by": "you", "why": "fixed"}])
        self.assertEqual(w["again"], 0)
        w = walk([{"kind": "answer", "check": 5, "a": None, "by": "you", "why": "fixed"}])
        self.assertEqual(w["again"], -1)

    def test_notes_and_the_rest_of_the_record_are_kept(self):
        # A note between the retest's yes and the next answer is what marks the check fixed on the way.
        w = walk([ans(0, "no"), ans(0, None, "fixed"), ans(0, "yes"), {"kind": "note", "text": "Still there."}])
        self.assertEqual((w["fixed"], w["again"], w["goneAsk"]), ([0], -1, -1))

    def test_the_page_lays_the_record_over_the_checks_it_shows(self):
        self.assertIn("walkFromCase(caseFits(caseNow, current.checks));", JS)


if __name__ == "__main__":
    unittest.main()
