"""Decision 707: the problem "An intake or roller won't pick up, or jams".

The mechanism problems were an arm, elevator or shooter that stops short, shakes or sags. The part that
takes the game piece in had no walk: typed into Start here, "intake won't pick up" led to an autonomous
problem. This one reads the code first (the current limit, what ends the intake command), then the rollers
with the robot disabled (nothing wound on them, they turn, the belts, the squeeze on a piece), then runs it."""

import re
import unittest
from pathlib import Path

from slothtune import codelines, diagnose, findproblem

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "intake_jams"
LIMIT, ENDS = "Current limit fits its motor", "Runs until the piece is in"
OTHER_MAKES = re.compile(r"(?i)talon|falcon|kraken|cancoder|pigeon|phoenix|ctre")

JAVA = '''package frc.robot;

public class Intake extends SubsystemBase {
  private final SparkMax roller = new SparkMax(41, MotorType.kBrushless);
  private final DigitalInput beam = new DigitalInput(3);

  public Intake() {
    SparkMaxConfig cfg = new SparkMaxConfig();
    cfg.smartCurrentLimit(20);
    // cfg.smartCurrentLimit(40);
  }

  public Command take() {
    return run(() -> roller.set(0.8)).until(() -> !beam.get());
  }

  public Command spit() {
    return run(() -> roller.set(-0.8)).withTimeout(1.0);
  }
}
'''


class Project:
    java = {"src/main/java/frc/robot/Intake.java": JAVA}


class Bare:
    java = {"Robot.java": "public class Robot { void x() { drive.go(); } }"}


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]
        self.by = {c["short"]: c for c in self.s["checks"]}

    def test_it_sits_with_the_other_mechanism_problems(self):
        mech = next(e for e in diagnose.ENTRY if e[0] == "mech")      # decision 710 gathered them
        self.assertEqual(mech[3][:4], ["mechanism_off", "mechanism_sags", "mechanism_shaky", SID])
        self.assertIn("an intake jams", mech[2])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["weak"], ["mechanisms"]))

    def test_the_checks_in_order(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         [LIMIT, ENDS, "Nothing wound on the rollers", "Rollers turn freely by hand",
                          "Belts and bands whole", "Grips a piece pushed in by hand", "Every roller pulls inward",
                          "Keeps turning with a piece in", "Sensor sees the piece"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 1, 2, 2, 2, 3, 3, 3])
        for c in self.s["checks"]:
            self.assertLessEqual(len(c["short"]), 32, c["short"])

    def test_nothing_is_enabled_until_the_code_and_the_rollers_are_looked_at(self):
        where = [c["where"] for c in self.s["checks"]]
        self.assertEqual(where[:2], [diagnose.LAPTOP, diagnose.LAPTOP])
        self.assertEqual(set(where[2:6]), {diagnose.DISABLED})
        self.assertEqual(set(where[6:]), {diagnose.BLOCKS})

    def test_the_first_page_says_to_keep_clear_of_the_rollers(self):
        self.assertIn("sleeves, hair, lanyards and fingers", self.s["note"])
        self.assertIn("feed a piece in from arm's length", self.s["note"])
        self.assertEqual(diagnose.evaluate(SID)["note"], self.s["note"])
        # The test that feeds a piece into running rollers says it again, where it is done.
        self.assertIn("never follow it with a hand", self.by["Keeps turning with a piece in"]["how"])
        self.assertIn("stand clear", self.by["Every roller pulls inward"]["how"])

    def test_the_current_limit_is_the_team_policy(self):
        q = self.by[LIMIT]["q"]
        for part in ("NEO 550 20 A", "NEO V1.1 60 A", "NEO 2.0 80 A", "NEO Vortex 80 A"):
            self.assertIn(part, q)
        self.assertIn("In REV's tests a NEO 550 at 40 A burnt out in about 27 s.", self.by[LIMIT]["if_no"])
        # A stalled roller is fixed at the squeeze or the gearing first: the limit stays inside the policy.
        fix = self.by["Keeps turning with a piece in"]["fix"]
        self.assertIn("Ease the squeeze first", fix)
        self.assertIn("only within the team policy", fix)

    def test_the_gap_from_cad_is_a_starting_point(self):
        fix = self.by["Grips a piece pushed in by hand"]["fix"]
        self.assertIn("Set the gap on the robot: the CAD gap is a starting point.", fix)
        self.assertIn("a small step at a time", fix)

    def test_a_fix_is_steps_to_do_not_questions(self):
        # The Fix page shows each sentence of a fix as one numbered step.
        for c in self.s["checks"]:
            self.assertNotIn("?", c["fix"], c["short"])
            self.assertLessEqual(len(re.findall(r"[.!](?:\s|$)", c["fix"])), 3, c["short"])

    def test_a_robot_with_no_sensor_still_has_an_answer(self):
        self.assertIn("(No sensor: yes.)", self.by["Sensor sees the piece"]["q"])

    def test_the_running_tests_open_what_they_read(self):
        self.assertEqual(self.by["Keeps turning with a piece in"]["action"]["tab"], "motors")
        self.assertEqual(self.by["Sensor sees the piece"]["action"], {"type": "troubleshoot", "symptom": "switch_wrong"})
        self.assertIn("switch_wrong", diagnose.BY_ID)
        self.assertIsNone(self.by["Every roller pulls inward"].get("action"))

    def test_rev_only(self):
        self.assertIsNone(OTHER_MAKES.search(repr(self.s)))

    def test_its_tip(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('  "trouble.sym.intake_jams": ["Checks the current limit and what ends the intake command, ', tips)
        self.assertIn("Rollers pull in sleeves and fingers too: stand clear.\", \"mech_roller\"],", tips)
        self.assertIn('    mech_roller: { title: "Rollers and intakes"', (WEB / "learn.js").read_text(encoding="utf-8"))

    def test_the_problems_close_to_it(self):
        self.assertEqual(self.s["near"], ["motor_dead", "motor_hot", "switch_wrong", "mechanism_off"])
        for sid in self.s["near"]:
            self.assertIn(sid, diagnose.BY_ID)
        # No other problem's list grew: by finger each close-by link is a 44 px row.
        self.assertEqual(len(diagnose.BY_ID["mechanism_off"]["near"]), 5)


class ItsBranchStillFits(unittest.TestCase):
    """Branches now hold up to eight problems. Eight in three columns is three rows of long titles on narrow
    cards; in two columns it is four rows of wide ones, the same height as the seven were."""

    def setUp(self):
        self.js = (WEB / "trouble.js").read_text(encoding="utf-8")

    def test_no_branch_has_more_than_eight_problems(self):
        sizes = {e[0]: len(e[3]) for e in diagnose.ENTRY}
        self.assertEqual(max(sizes.values()), 8)
        self.assertEqual(sum(sizes.values()), len(diagnose.SYMPTOMS))

    def test_up_to_eight_problems_sit_in_two_columns(self):
        self.assertIn('<div class="ts-pick-grid${g.symptoms.length > 8 ? "" : " two"}">', self.js)


class CodeLines(unittest.TestCase):
    def lines(self, short, project=Project):
        got = codelines.answer(project, SID, short)
        return got, [r["line"] for r in got["rows"]]

    def test_the_limit_shows_where_it_is_set(self):
        got, at = self.lines(LIMIT)
        self.assertEqual(at, [9])                 # line 10 was turned off: never shown as one that runs
        self.assertIsNone(got["said"])
        self.assertEqual(got["rows"][0]["inside"], "Intake")

    def test_the_end_shows_the_sensor_and_the_timer(self):
        got, at = self.lines(ENDS)
        self.assertEqual(at, [14, 18])
        self.assertIsNone(got["said"])

    def test_no_line_is_said_plainly(self):
        got, at = self.lines(LIMIT, Bare)
        self.assertEqual(at, [])
        self.assertEqual(got["said"], "Sloth Tune found no line in this robot's code that sets a motor's current limit.")
        got, at = self.lines(ENDS, Bare)
        self.assertEqual(got["said"], "Sloth Tune found no line in this robot's code that ends a command on a sensor or a timer.")

    def test_only_the_two_code_checks_ask_the_code(self):
        asked = [c["short"] for c in diagnose.BY_ID[SID]["checks"] if codelines.answer(Project, SID, c["short"])]
        self.assertEqual(asked, [LIMIT, ENDS])

    def test_the_opened_problem_carries_the_lines(self):
        ev = codelines.add(diagnose.evaluate(SID), Project)
        self.assertEqual([bool(c.get("code")) for c in ev["checks"]], [True, True] + [False] * 7)
        self.assertTrue(ev["checks"][0]["code"]["brief"])


class TypedWords(unittest.TestCase):
    """Typed into Start here, the words a student uses for it had led to an autonomous problem or to nothing."""

    FIRST = ["intake won't pick up", "intake jams", "conveyor jammed", "game piece stuck in the intake",
             "rollers spin but nothing comes in", "indexer won't feed", "ball stuck", "intake stalls"]

    def test_the_words_put_it_first(self):
        wrong = [(q, findproblem.find(q)[:3]) for q in self.FIRST if findproblem.find(q)[:1] != [SID]]
        self.assertEqual(wrong, [])

    def test_a_robot_that_tips_is_not_called_wheel_slip(self):
        # "tip" was listed as another word for wheel slip. A robot that tips over is not one that slips.
        self.assertNotIn("tip", findproblem.ALSO)
        self.assertNotIn("wheel_slip", findproblem.find("robot tips over")[:1])

    def test_the_other_mechanism_words_still_lead_where_they_did(self):
        for q, want in (("arm falls", "mechanism_sags"), ("arm shakes", "mechanism_shaky"),
                        ("elevator stops short", "mechanism_off"), ("motor is hot", "motor_hot"),
                        ("motor not spinning", "motor_dead"), ("beam break stuck", "switch_wrong")):
            self.assertEqual(findproblem.find(q)[:1], [want], q)


if __name__ == "__main__":
    unittest.main()
