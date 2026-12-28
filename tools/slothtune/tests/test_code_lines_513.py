"""Decision 513: a Troubleshoot question about the robot's code shows the lines it asks about, with no verdict."""
import types
import unittest

from slothtune import codelines as K
from slothtune import controllers as C
from slothtune import diagnose as G
from slothtune.robotrepo import needs_robots

ROBOT = """public class Robot {
  // () -> -controller.getLeftY(), the old way
  public Robot() {
    drive.setDefaultCommand(drive.drive(
        () -> controller.getLeftX(),
        () -> controller.getLeftY()));
  }
}
"""
DRIVE = """import swervelib.SwerveDrive;
public class Drive {
  private SwerveDrive swerve; /* a
  zeroGyro( block */
  private boolean fieldR = true;
  public Command drive(DoubleSupplier x, DoubleSupplier y) {
    return run(() -> {
      if (on) {
        SmartDashboard.putNumber("y", y.getAsDouble());
        swerve.drive(new Translation2d(
            -y.getAsDouble(),
            -x.getAsDouble()),
          0, fieldR, false);
      }
    });
  }
}
"""
ARM = 'public class Arm {\n  Arm() { config.idleMode(IdleMode.kCoast); }\n  String s = "http://zeroGyro";\n}\n'


def project(**java):
    return types.SimpleNamespace(java={f"src\\{k}.java": v for k, v in java.items()})


P = project(Drive=DRIVE, Robot=ROBOT, Arm=ARM)


class Lines(unittest.TestCase):
    def rows(self, *key, p=P):
        return [(r["file"], r["line"], r["inside"], r["code"]) for r in K.answer(p, *key)["rows"]]

    def test_the_stick_first_then_where_the_drive_uses_it(self):
        self.assertEqual(self.rows("robot_wrong_direction", "Forward stick negated"), [
            ("Robot.java", 6, "Robot", "() -> controller.getLeftY()));"),
            ("Drive.java", 11, "drive", "-y.getAsDouble(),"), ("Drive.java", 12, "drive", "-x.getAsDouble()),")])

    def test_a_call_over_several_lines_is_whole(self):
        got = self.rows("always_robot_centric", "Drive command is field-relative")
        self.assertIn(("Drive.java", 5, None, "private boolean fieldR = true;"), got)
        self.assertIn(("Drive.java", 10, "drive", "swerve.drive(new Translation2d(\n    -y.getAsDouble(),\n    -x.getAsDouble()),\n  0, fieldR, false);"), got)

    def test_comments_are_no_code_and_keep_the_line_numbers(self):
        self.assertEqual(K.answer(P, "always_robot_centric", "Heading zeroed only on request"),
                         {"rows": [], "more": 0, "said": "Sloth Tune found no line in this robot's code that zeroes the heading."})
        self.assertEqual(K.no_comments(DRIVE).count("\n"), DRIVE.count("\n"))
        self.assertIn('"http://zeroGyro"', K.no_comments(ARM), "a // in a string is no comment")

    def test_brake_is_asked_of_the_drive_only(self):
        a = K.answer(P, "creeps_when_idle", "Brake mode when enabled")
        self.assertEqual(a["rows"], [])
        self.assertTrue(a["said"].endswith("YAGSL itself puts them in brake mode when the code starts."))
        self.assertNotIn("YAGSL", K.answer(project(Robot=ROBOT), "creeps_when_idle", "Brake mode when enabled")["said"])

    def test_nothing_squares_a_stick(self):
        plain = project(Robot="double a = MathUtil.applyDeadband(x, 0.1);")
        self.assertEqual(K.answer(plain, "twitchy", "Stick inputs shaped")["said"], "No line was found that squares or cubes a stick.")
        cubed = project(Robot="double a = Math.pow(MathUtil.applyDeadband(x, 0.1), 3);")
        self.assertIsNone(K.answer(cubed, "twitchy", "Stick inputs shaped")["said"])

    def test_many_are_counted(self):
        a = K.answer(project(R="drive.zeroGyro();\n" * 11), "always_robot_centric", "Heading zeroed only on request")
        self.assertEqual((len(a["rows"]), a["more"]), (K.MOST, 3))

    def test_no_code_or_another_question_says_nothing(self):
        for p, key in ((None, next(iter(K.ASKS))), (project(), next(iter(K.ASKS))), (P, ("gyro", "Spin test agrees"))):
            self.assertIsNone(K.answer(p, *key))


class TheQuestions(unittest.TestCase):
    def test_each_is_a_question_the_page_asks(self):
        for sid, short in K.ASKS:
            self.assertIn(short, [c["short"] for c in G.BY_ID[sid]["checks"]])

    def test_it_answers_nothing(self):
        before = G.evaluate("robot_wrong_direction")
        after = K.add(G.evaluate("robot_wrong_direction"), P)
        self.assertEqual([c["short"] for c in after["checks"] if c.pop("code", None)], ["Forward stick negated", "Side and turn sticks negated"])
        self.assertEqual(after, before)

    def test_a_commented_out_deadband_is_no_deadband(self):
        p = project(Robot="double y = driver.getLeftY(); // MathUtil.applyDeadband(driver.getLeftY(), 0.1)")
        self.assertEqual(C.code_deadbands(p), [])
        self.assertEqual(C.deadband_answer(p)["level"], "warn")

    @needs_robots
    def test_both_robots_show_every_sign_on_the_way(self):
        import os
        from slothtune import yagslcfg
        from slothtune.robotrepo import ROBOTS
        for robot in ("Peashooter", "Black team"):
            a = K.answer(yagslcfg.Project(os.path.join(ROBOTS, robot)), "robot_wrong_direction", "Forward stick negated")
            self.assertEqual({r["file"] for r in a["rows"]}, {"Robot.java", "Drive.java"}, robot)
            self.assertIn("getLeftY", a["rows"][0]["code"], robot)


if __name__ == "__main__":
    unittest.main()
