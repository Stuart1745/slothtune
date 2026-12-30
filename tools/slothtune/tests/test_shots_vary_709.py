"""Decision 709: the problem "Shots land in a different place each time".

The shooter checks were one that never reaches its speed and one whose speed surges. A shooter that reaches
its speed and still puts each shot somewhere else had no walk: typed into Start here, "shots are inconsistent"
found nothing. This one reads the code first (feed only at speed; a loop holds the speed), then the wheels,
the squeeze and the pieces with the robot disabled, then shoots: where a piece waits, the speed between shots,
a used battery, and last where the robot shoots from."""

import re
import unittest
from pathlib import Path

from slothtune import codelines, diagnose, findproblem

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "shots_vary"
FEEDS, LOOP = "Feeds only at speed", "Speed held by a loop"
OTHER_MAKES = re.compile(r"(?i)talon|falcon|kraken|cancoder|pigeon|phoenix|ctre")

JAVA = '''package frc.robot;

public class Shooter extends SubsystemBase {
  private final SparkFlex wheel = new SparkFlex(51, MotorType.kBrushless);

  public void spinUp(double rpm) {
    wheel.getClosedLoopController().setReference(rpm, ControlType.kVelocity);
    // wheel.set(0.7);
  }

  public boolean atSpeed() {
    return Math.abs(wheel.getEncoder().getVelocity() - goal) < 50;
  }

  public Command shoot() {
    return Commands.waitUntil(this::atSpeed).andThen(feed());
  }
}
'''


class Project:
    java = {"src/main/java/frc/robot/Shooter.java": JAVA}


class Bare:
    java = {"Robot.java": "public class Robot { void x() { drive.go(); } }"}


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]
        self.by = {c["short"]: c for c in self.s["checks"]}

    def test_it_sits_with_the_other_mechanism_problems(self):
        mech = next(e for e in diagnose.ENTRY if e[0] == "mech")
        self.assertEqual(mech[3][-1], SID)
        self.assertIn("shots land in a different place each time", mech[2])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["accuracy"], ["mechanisms", "settings"]))

    def test_the_checks_in_order(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         [FEEDS, LOOP, "Wheels grip and run true", "Same squeeze every shot", "Test pieces are alike",
                          "Pieces wait at one spot", "Speed back before each shot", "Holds speed on a used battery",
                          "Shoots from where it was tuned"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 2, 2, 2, 3, 3, 3, 3])
        for c in self.s["checks"]:
            self.assertLessEqual(len(c["short"]), 32, c["short"])

    def test_nothing_is_shot_until_the_code_and_the_shooter_are_looked_at(self):
        where = [c["where"] for c in self.s["checks"]]
        self.assertEqual(where[:2], [diagnose.LAPTOP, diagnose.LAPTOP])
        self.assertEqual(set(where[2:5]), {diagnose.DISABLED})
        self.assertEqual(where[5:], [diagnose.BLOCKS, diagnose.BLOCKS, diagnose.BLOCKS, diagnose.FIELD])

    def test_it_is_not_the_shooter_that_never_gets_up_to_speed(self):
        # That one is "doesn't get where it's told", and a speed that surges is "shakes or overshoots".
        self.assertIn("The shooter does get up to speed.", self.s["looks_like"])
        self.assertEqual(self.s["near"][:2], ["mechanism_off", "mechanism_shaky"])
        shorts = {c["short"] for c in self.s["checks"]}
        for other in ("mechanism_off", "mechanism_shaky"):
            self.assertEqual(shorts & {c["short"] for c in diagnose.BY_ID[other]["checks"]}, set(), other)

    def test_the_first_page_says_where_to_stand(self):
        self.assertIn("Everyone stands behind it or well to the side", self.s["note"])
        self.assertIn("safety glasses on", self.s["note"])
        self.assertIn("nobody reaches in while its wheels turn", self.s["note"])
        self.assertEqual(diagnose.evaluate(SID)["note"], self.s["note"])

    def test_a_fixed_wait_is_not_a_test_of_the_speed(self):
        self.assertIn("A fixed wait is not that test.", self.by[FEEDS]["how"])
        self.assertIn("before every shot of a burst", self.by[FEEDS]["fix"])
        self.assertIn("Hold each feed until the at-speed test passes again.", self.by["Speed back before each shot"]["fix"])

    def test_the_speed_loop_is_kv_and_a_small_kp(self):
        # As the flywheel lesson has it: kV carries the speed, kP brings it back, and kD is left out.
        fix = self.by[LOOP]["fix"]
        self.assertIn("kV carries the speed and a small kP holds it", fix)
        self.assertNotIn("kD", repr(self.s))
        self.assertIn("ControlType.kVelocity", self.by[LOOP]["how"])

    def test_a_match_starts_on_a_fresh_battery(self):
        fix = self.by["Holds speed on a used battery"]["fix"]
        self.assertTrue(fix.startswith("Start every match on a fresh battery."))
        self.assertIn("make up the distance with the angle", fix)

    def test_the_gap_from_cad_is_a_starting_point(self):
        self.assertIn("The CAD gap is a starting point: set it by shooting.", self.by["Same squeeze every shot"]["fix"])

    def test_a_fix_is_steps_to_do_not_questions(self):
        # The Fix page shows each sentence of a fix as one numbered step.
        for c in self.s["checks"]:
            self.assertNotIn("?", c["fix"], c["short"])
            self.assertLessEqual(len(re.findall(r"[.!](?:\s|$)", c["fix"])), 3, c["short"])

    def test_the_shooting_tests_open_what_they_read(self):
        self.assertEqual(self.by["Speed back before each shot"]["action"]["tab"], "systems")
        self.assertEqual(self.by["Holds speed on a used battery"]["action"]["tab"], "systems")
        self.assertEqual(self.by["Pieces wait at one spot"]["action"], {"type": "troubleshoot", "symptom": "switch_wrong"})
        self.assertEqual(self.by["Shoots from where it was tuned"]["action"], {"type": "troubleshoot", "symptom": "camera"})
        for sid in ("switch_wrong", "camera"):
            self.assertIn(sid, diagnose.BY_ID)

    def test_rev_only(self):
        self.assertIsNone(OTHER_MAKES.search(repr(self.s)))

    def test_its_tip_opens_the_flywheel_lesson(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('  "trouble.sym.shots_vary": ["Checks that the code feeds only at speed and holds the speed with a loop, ', tips)
        self.assertIn('Stand behind the shooter, safety glasses on.", "mech_flywheel"],', tips)
        self.assertIn('    mech_flywheel: { title: "Flywheel shooters"', (WEB / "learn.js").read_text(encoding="utf-8"))

    def test_the_problems_close_to_it(self):
        self.assertEqual(self.s["near"], ["mechanism_off", "mechanism_shaky", "intake_jams", "camera"])
        for sid in self.s["near"]:
            self.assertIn(sid, diagnose.BY_ID)


class CodeLines(unittest.TestCase):
    def lines(self, short, project=Project):
        got = codelines.answer(project, SID, short)
        return got, [r["line"] for r in got["rows"]]

    def test_feeding_shows_the_test_of_the_speed_and_who_asks_it(self):
        got, at = self.lines(FEEDS)
        self.assertEqual(at, [11, 16])            # where atSpeed is written, and the feed that waits for it
        self.assertIsNone(got["said"])

    def test_the_loop_shows_where_the_speed_is_set(self):
        got, at = self.lines(LOOP)
        self.assertEqual(at, [7])                 # set(0.7) on line 8 was turned off, and is no speed loop
        self.assertIsNone(got["said"])
        self.assertEqual(got["rows"][0]["inside"], "spinUp")

    def test_no_line_is_said_plainly(self):
        got, at = self.lines(FEEDS, Bare)
        self.assertEqual(at, [])
        self.assertEqual(got["said"], "Sloth Tune found no line in this robot's code that asks whether something is at its speed or its goal.")
        got, at = self.lines(LOOP, Bare)
        self.assertEqual(got["said"], "Sloth Tune found no line in this robot's code that runs a motor on a velocity loop.")

    def test_only_the_two_code_checks_ask_the_code(self):
        asked = [c["short"] for c in diagnose.BY_ID[SID]["checks"] if codelines.answer(Project, SID, c["short"])]
        self.assertEqual(asked, [FEEDS, LOOP])


class TypedWords(unittest.TestCase):
    FIRST = ["shots are inconsistent", "shooter misses", "shots land short", "shots scatter",
             "shooter slows down between shots", "second shot is short"]

    def test_the_words_put_it_first(self):
        wrong = [(q, findproblem.find(q)[:3]) for q in self.FIRST if findproblem.find(q)[:1] != [SID]]
        self.assertEqual(wrong, [])

    def test_the_other_shooter_words_still_lead_where_they_did(self):
        for q, want in (("shooter overshoots", "mechanism_shaky"), ("shooter wheel vibrates", "mechanism_shaky"),
                        ("intake jams", "intake_jams"), ("arm falls", "mechanism_sags")):
            self.assertEqual(findproblem.find(q)[:1], [want], q)


if __name__ == "__main__":
    unittest.main()
