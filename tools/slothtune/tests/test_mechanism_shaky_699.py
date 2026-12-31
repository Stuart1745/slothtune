"""Decision 699: the problem "An arm, elevator or shooter shakes or overshoots".

The one mechanism problem was the one that stops short ("doesn't get where it's told"). A mechanism that gets
there and buzzes, swings, bounces or slams past had no walk. This one reads the code first (two motors that
don't follow, gains from other units, kI), then slack and a loose encoder, which no gain fixes, then the tests
that move it: buzz, overshoot, gravity and a shooter's speed, each with the Systems tab's own test."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
SID = "mechanism_shaky"
OTHER_MAKES = re.compile(r"(?i)talon|falcon|kraken|cancoder|pigeon|phoenix|ctre")
NEAR_JS = JS[JS.index("  function nearHtml(c, lead) {"):JS.index("  // Decision 647: a problem opens on what it looks like")]


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]

    def test_it_sits_with_the_other_mechanism_problems(self):
        mech = next(e for e in diagnose.ENTRY if e[0] == "mech")      # decision 710 gathered them
        self.assertEqual(mech[3][:3], ["mechanism_off", "mechanism_sags", SID])
        self.assertIn("shakes or overshoots", mech[2])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["shaky"], ["mechanisms", "settings"]))

    def test_the_checks_in_order(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         ["Second motor follows the first", "Gains tuned in today's units", "kI zero, or in an I-zone",
                          "No slack in its drive", "Encoder tight on its shaft", "Goal moves on a profile",
                          "Holds without buzzing", "Stops without swinging past", "Same going down as up",
                          "Shooter speed holds steady"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 1, 2, 2, 3, 3, 3, 3, 3])
        for c in self.s["checks"]:
            self.assertLessEqual(len(c["short"]), 32, c["short"])

    def test_nothing_moves_until_the_code_and_the_hardware_are_looked_at(self):
        where = [c["where"] for c in self.s["checks"]]
        self.assertEqual(where[:6], [diagnose.LAPTOP, diagnose.LAPTOP, diagnose.DISABLED, diagnose.DISABLED,
                                     diagnose.DISABLED, diagnose.LAPTOP])
        self.assertEqual(set(where[6:]), {diagnose.BLOCKS})

    def test_a_fix_is_steps_to_do_not_questions(self):
        # The Fix page shows each sentence of a fix as one numbered step.
        for c in self.s["checks"]:
            self.assertNotIn("?", c["fix"], c["short"])
            self.assertLessEqual(len(re.findall(r"[.!](?:\s|$)", c["fix"])), 3, c["short"])

    def test_a_question_that_fits_one_kind_says_what_the_others_answer(self):
        by = {c["short"]: c["q"] for c in self.s["checks"]}
        self.assertIn("(One motor: yes.)", by["Second motor follows the first"])
        self.assertIn("(The motor's own encoder: yes.)", by["Encoder tight on its shaft"])
        self.assertIn("(A shooter or roller: yes.)", by["Same going down as up"])
        self.assertIn("(An arm or elevator: yes.)", by["Shooter speed holds steady"])

    def test_the_tests_that_move_it_open_the_systems_tab(self):
        for c in self.s["checks"]:
            if c["where"] == diagnose.BLOCKS:
                self.assertEqual(c["action"], diagnose.SYSTEMS_TAB, c["short"])
        self.assertEqual(diagnose.SYSTEMS_TAB["tab"], "systems")
        self.assertIn('bringup: "Design check", systems: "Systems", match: "Checklist" };', JS)

    def test_rev_only(self):
        self.assertIsNone(OTHER_MAKES.search(repr(self.s)))

    def test_its_tip_and_its_lesson(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('  "trouble.sym.mechanism_shaky": ["Checks two motors fighting, changed units, kI, slack, a loose encoder, '
                      'then the gains and the gravity term.", ', tips)
        self.assertIn('No gain fixes slack.", "oscillation"],', tips)

    def test_growing_slack_in_a_mechanism_points_here_first(self):
        src = (HERE.parent / "buildquality.py").read_text(encoding="utf-8")
        self.assertIn('"backlash_mech", "mechanism", ["mechanism_shaky", "mechanism_off"], ["backlash"])', src)


class CloseToIt(unittest.TestCase):
    def test_the_two_mechanism_problems_name_each_other(self):
        self.assertEqual(diagnose.BY_ID[SID]["near"], ["mechanism_off", "mechanism_sags", "motor_hot", "pod_oscillates"])
        self.assertEqual(diagnose.BY_ID["mechanism_off"]["near"][0], SID)

    def test_every_named_problem_exists(self):
        for s in diagnose.SYMPTOMS:
            for sid in s.get("near", []):
                self.assertIn(sid, diagnose.BY_ID, s["id"])
                self.assertNotEqual(sid, s["id"])
            self.assertEqual(len(s.get("near", [])), len(set(s.get("near", []))), s["id"])

    def test_an_opened_problem_carries_them(self):
        self.assertEqual(diagnose.evaluate(SID)["near"], diagnose.BY_ID[SID]["near"])
        self.assertNotIn("near", diagnose.evaluate("pod_slow"))

    def test_a_mechanism_in_the_shaky_branch_is_no_swerve_problem(self):
        self.assertIn('    (!/^mechanism_/.test(id) && entry.some(b => SWERVE_BRANCHES.has(b.key) && b.symptoms.includes(id)));\n', JS)

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_the_page_lists_the_named_ones_or_else_its_branch(self):
        run = ("const esc = s => String(s);\n"
               "const symptoms = [{ id: 'a', title: 'A' }, { id: 'b', title: 'B' }, { id: 'c', title: 'C' }];\n"
               "const entry = [{ key: 'x', symptoms: ['a', 'b', 'c'] }];\n" + NEAR_JS
               + "const ids = h => (h.match(/data-open=\"[^\"]+\"/g) || []).map(x => x.slice(11, -1));\n"
                 "console.log(JSON.stringify([nearHtml({ id: 'a' }, 'L'), nearHtml({ id: 'a', near: ['c'] }, 'L'),\n"
                 "  nearHtml({ id: 'a', near: ['gone'] }, 'L'), nearHtml({ id: 'elsewhere' }, 'L')].map(ids)));")
        out = subprocess.run(["node", "-e", run], capture_output=True, text=True, encoding="utf-8", timeout=30)
        if out.returncode:
            raise AssertionError(out.stderr)
        self.assertEqual(json.loads(out.stdout), [["b", "c"], ["c"], [], []])


if __name__ == "__main__":
    unittest.main()
