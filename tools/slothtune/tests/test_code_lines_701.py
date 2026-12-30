"""Decision 701: the mechanism walk's "read the code" checks show the code's own lines.

Four checks of "An arm, elevator or shooter shakes or overshoots" say "Its code: ...". Finding the line is the
slow part, so the page shows it: where one SPARK follows another, where an encoder's conversion factor is set,
where a loop's gains are set, and where a move gets a motion profile. It gives no verdict, and says so when no
line does the thing, which for a follower or a profile is the answer."""

import unittest

from slothtune import codelines, diagnose

SID = "mechanism_shaky"
FOLLOW, UNITS, KI, PROFILE = ("Second motor follows the first", "Gains tuned in today's units",
                              "kI zero, or in an I-zone", "Goal moves on a profile")

JAVA = '''package frc.robot;

public class Lift extends SubsystemBase {
  private final SparkMax left = new SparkMax(31, MotorType.kBrushless);
  private final SparkMax right = new SparkMax(32, MotorType.kBrushless);

  public Lift() {
    SparkMaxConfig cfg = new SparkMaxConfig();
    cfg.encoder.positionConversionFactor(360.0 / 45.0);
    cfg.closedLoop.pid(0.02, 0.001, 0.0).iZone(3.0);
    cfg.closedLoop.maxMotion.cruiseVelocity(90).maxAcceleration(180);
    // old.follow(left);
    SparkMaxConfig other = new SparkMaxConfig();
    other.follow(left, true);
  }
}
'''


class Project:
    java = {"src/main/java/frc/robot/Lift.java": JAVA}


class Bare:
    java = {"Robot.java": "public class Robot { void x() { drive.stop(); } }"}


class CodeTest(unittest.TestCase):
    def rows(self, short):
        got = codelines.answer(Project, SID, short)
        self.assertIsNone(got["said"], short)
        return [(r["line"], r["inside"], r["code"]) for r in got["rows"]]

    def test_where_one_spark_follows_another(self):
        # The line somebody turned off is not shown as one that runs.
        self.assertEqual(self.rows(FOLLOW), [(14, "Lift", "other.follow(left, true);")])

    def test_where_the_units_are_set(self):
        self.assertEqual(self.rows(UNITS), [(9, "Lift", "cfg.encoder.positionConversionFactor(360.0 / 45.0);")])

    def test_where_the_gains_are_set(self):
        self.assertEqual(self.rows(KI), [(10, "Lift", "cfg.closedLoop.pid(0.02, 0.001, 0.0).iZone(3.0);")])

    def test_where_a_move_gets_its_profile(self):
        self.assertEqual(self.rows(PROFILE), [(11, "Lift", "cfg.closedLoop.maxMotion.cruiseVelocity(90).maxAcceleration(180);")])

    def test_code_with_none_of_them_says_so(self):
        said = {short: codelines.answer(Bare, SID, short)["said"] for short in (FOLLOW, UNITS, KI, PROFILE)}
        self.assertEqual(said[FOLLOW], "Sloth Tune found no line in this robot's code that makes one SPARK follow another.")
        self.assertEqual(said[UNITS], "Sloth Tune found no line in this robot's code that sets an encoder's conversion factor: "
                                      "its loops work in the SPARK's own turns and RPM.")
        self.assertEqual(said[KI], "Sloth Tune found no line in this robot's code that sets a loop's gains.")
        self.assertEqual(said[PROFILE], "Sloth Tune found no line in this robot's code that plans a move with a motion profile.")

    def test_only_the_checks_that_read_the_code_get_lines(self):
        ev = codelines.add(diagnose.evaluate(SID), Project)
        self.assertEqual([c["short"] for c in ev["checks"] if c.get("code")], [FOLLOW, UNITS, KI, PROFILE])
        # Each of those says "its code" in how to check it. Where it says so moved when every
        # how-to line began with something to do (decision 723).
        by = {c["short"]: c for c in ev["checks"]}
        for short in (FOLLOW, UNITS, PROFILE):
            self.assertIn("its code", by[short]["how"], short)
            self.assertEqual(by[short]["where"], diagnose.LAPTOP)

    def test_it_never_answers(self):
        ev = codelines.add(diagnose.evaluate(SID), Bare)
        self.assertFalse([c for c in ev["checks"] if c.get("auto_answer") or c.get("suggest")])


if __name__ == "__main__":
    unittest.main()
