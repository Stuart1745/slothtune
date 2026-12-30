"""Decision 703: the problem "An arm or elevator sags or drops when it should hold".

The two mechanism problems were the one that stops short and the one that shakes. A mechanism that gets there
and then sinks, hangs low, creeps lower through a match or falls at disable had no walk. This one reads the
code first (brake mode, what the end of a move does), then what slips or broke with the robot disabled, then
the tests that hold it up: the gravity term, an arm's angle, the hold current, and a place that was lost."""

import re
import unittest
from pathlib import Path

from slothtune import codelines, diagnose

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "mechanism_sags"
BRAKE, HOLDS = "Motors set to brake", "Holds after a move ends"
OTHER_MAKES = re.compile(r"(?i)talon|falcon|kraken|cancoder|pigeon|phoenix|ctre")

JAVA = '''package frc.robot;

public class Lift extends SubsystemBase {
  private final SparkMax left = new SparkMax(31, MotorType.kBrushless);

  public Lift() {
    SparkMaxConfig cfg = new SparkMaxConfig();
    cfg.idleMode(IdleMode.kBrake);
    // cfg.idleMode(IdleMode.kCoast);
    setDefaultCommand(hold());
  }

  public Command up() {
    return run(() -> left.set(0.5)).finallyDo(() -> left.stopMotor());
  }

  public void off() {
    left.set(0);
    left.setVoltage(0.0);
    left.set(0.5);
  }
}
'''


class Project:
    java = {"src/main/java/frc/robot/Lift.java": JAVA}


class Bare:
    java = {"Robot.java": "public class Robot { void x() { drive.go(); } }"}


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]

    def test_it_sits_with_the_other_mechanism_problems(self):
        mech = next(e for e in diagnose.ENTRY if e[0] == "mech")      # decision 710 gathered them
        self.assertEqual(mech[3][:2], ["mechanism_off", SID])
        self.assertIn("sags", mech[2])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["weak", "accuracy"], ["mechanisms", "settings"]))

    def test_the_checks_in_order(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         [BRAKE, HOLDS, "Nothing slips under its weight", "Counterbalance springs whole",
                          "Holds mid travel for 10 s", "Arm holds level and upright", "Hold current under its limit",
                          "Reads its stop after ten moves"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 2, 2, 3, 3, 3, 3])
        for c in self.s["checks"]:
            self.assertLessEqual(len(c["short"]), 32, c["short"])

    def test_nothing_is_enabled_until_the_code_and_the_hardware_are_looked_at(self):
        where = [c["where"] for c in self.s["checks"]]
        self.assertEqual(where[:4], [diagnose.LAPTOP, diagnose.LAPTOP, diagnose.DISABLED, diagnose.DISABLED])
        self.assertEqual(set(where[4:]), {diagnose.BLOCKS})

    def test_the_first_page_says_a_disabled_robot_holds_nothing(self):
        self.assertIn("A disabled robot holds nothing up", self.s["note"])
        self.assertIn("keep hands out from under it", self.s["note"])
        self.assertIn("falls when the robot is disabled", self.s["looks_like"])
        self.assertEqual(diagnose.evaluate(SID)["note"], self.s["note"])

    def test_brake_is_not_called_a_hold(self):
        brake = self.s["checks"][0]
        self.assertIn("it does not hold the weight", brake["if_no"])
        self.assertIn("idleMode(IdleMode.kBrake)", brake["how"])

    def test_a_fix_is_steps_to_do_not_questions(self):
        # The Fix page shows each sentence of a fix as one numbered step.
        for c in self.s["checks"]:
            self.assertNotIn("?", c["fix"], c["short"])
            self.assertLessEqual(len(re.findall(r"[.!](?:\s|$)", c["fix"])), 3, c["short"])

    def test_a_question_that_fits_one_kind_says_what_the_others_answer(self):
        by = {c["short"]: c["q"] for c in self.s["checks"]}
        self.assertIn("(None fitted: yes.)", by["Counterbalance springs whole"])
        self.assertIn("(An elevator: yes.)", by["Arm holds level and upright"])

    def test_the_tests_that_hold_it_up_open_a_tab(self):
        tabs = {c["short"]: (c["action"] or {}).get("tab") for c in self.s["checks"] if c["where"] == diagnose.BLOCKS}
        self.assertEqual(tabs, {"Holds mid travel for 10 s": "systems", "Arm holds level and upright": "systems",
                                "Hold current under its limit": "motors", "Reads its stop after ten moves": "systems"})
        js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.assertIn('motors: "Motors"', js)
        self.assertIn('systems: "Systems"', js)

    def test_gravity_gets_its_own_term_and_kp_is_left_alone(self):
        hold = next(c for c in self.s["checks"] if c["short"] == "Holds mid travel for 10 s")
        self.assertIn("kG for an elevator, kCos for an arm", hold["fix"])
        self.assertIn("Leave kP alone", hold["fix"])
        arm = next(c for c in self.s["checks"] if c["short"] == "Arm holds level and upright")
        self.assertIn("kCosRatio", arm["fix"])

    def test_rev_only(self):
        self.assertIsNone(OTHER_MAKES.search(repr(self.s)))

    def test_its_tip_and_its_lesson(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('  "trouble.sym.mechanism_sags": ["Checks brake mode, what the code does when a move ends, ', tips)
        self.assertIn('or a move that ends by stopping the motor.", "kG"],', tips)

    def test_the_three_mechanism_problems_name_each_other(self):
        self.assertEqual(self.s["near"], ["mechanism_off", "mechanism_shaky"])
        self.assertEqual(diagnose.BY_ID["mechanism_off"]["near"][:2], ["mechanism_shaky", SID])
        self.assertIn(SID, diagnose.BY_ID["mechanism_shaky"]["near"])

    def test_the_new_problem_makes_no_close_by_list_longer(self):
        # By finger each close-by link is a 44 px row: a sixth one pushed two first pages out of the card.
        self.assertEqual(len(diagnose.BY_ID["mechanism_off"]["near"]), 5)
        self.assertEqual(diagnose.BY_ID["button_wrong"]["near"],
                         ["motor_dead", "mechanism_off", "nothing_moves", "robot_wrong_direction"])


class ItsBranchStillFits(unittest.TestCase):
    """Seven problems in three columns left the branch's last row out of a 1536x740 window: long titles on
    narrow cards. They go in two columns (up to eight do, since decision 707 added an eighth), and by finger
    question 2 drops the five steps question 1 showed."""

    def setUp(self):
        self.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.css = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")

    def test_no_branch_has_more_than_eight_problems(self):
        self.assertLessEqual(max(len(e[3]) for e in diagnose.ENTRY), 8)

    def test_up_to_eight_problems_sit_in_two_columns(self):
        self.assertIn('<div class="ts-pick-grid${g.symptoms.length > 8 ? "" : " two"}">', self.js)
        self.assertLessEqual(max(len(e[3]) for e in diagnose.ENTRY), 9)

    def test_by_finger_on_a_short_window_question_2_drops_the_five_steps(self):
        self.assertIn('<div class="panel ts-entry${!boardFirst && pickGroup ? " q2" : ""}">${flowHtml()}', self.js)
        short = self.css[self.css.index("@media (max-height: 820px) {\n  .ts-board.ts-pick { gap: 6px; }"):]
        short = short[:short.index("\n}\n")]
        self.assertIn('\n  :root[data-input="touch"] .ts-entry.q2 .ts-flow-steps { display: none; }\n', short)


class CodeLines(unittest.TestCase):
    def lines(self, short, project=Project):
        got = codelines.answer(project, SID, short)
        return got, [r["line"] for r in got["rows"]]

    def test_brake_shows_where_the_idle_mode_is_set(self):
        got, at = self.lines(BRAKE)
        self.assertEqual(at, [8])                 # line 9 was turned off: never shown as one that runs
        self.assertIsNone(got["said"])
        self.assertEqual(got["rows"][0]["inside"], "Lift")

    def test_holding_shows_the_default_command_and_every_stop(self):
        got, at = self.lines(HOLDS)
        self.assertEqual(at, [10, 14, 18, 19])    # set(0.5) on line 20 is no stop
        self.assertIsNone(got["said"])

    def test_no_line_is_said_plainly(self):
        got, at = self.lines(BRAKE, Bare)
        self.assertEqual(at, [])
        self.assertEqual(got["said"], "Sloth Tune found no line in this robot's code that sets a motor to brake or coast.")
        got, at = self.lines(HOLDS, Bare)
        self.assertEqual(got["said"], "Sloth Tune found no line in this robot's code that sets a default command or stops a motor.")

    def test_only_the_two_code_checks_ask_the_code(self):
        asked = [c["short"] for c in self.s_checks() if codelines.answer(Project, SID, c["short"])]
        self.assertEqual(asked, [BRAKE, HOLDS])

    def s_checks(self):
        return diagnose.BY_ID[SID]["checks"]

    def test_the_opened_problem_carries_the_lines(self):
        ev = codelines.add(diagnose.evaluate(SID), Project)
        self.assertEqual([bool(c.get("code")) for c in ev["checks"]], [True, True] + [False] * 6)
        self.assertTrue(ev["checks"][0]["code"]["brief"])


if __name__ == "__main__":
    unittest.main()
