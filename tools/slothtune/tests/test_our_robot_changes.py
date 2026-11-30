"""Our copies of the team's robots carry changes the team repo doesn't have (Stuart: "only fix it on our
branch"). A sync from the team's code (tools/dev/sync_team.py) must keep every one: each is pinned here
by the code that does it, so a sync that drops one fails the tests instead of failing on the field."""
import os
import re
import unittest

from slothtune.robotrepo import ROBOTS, needs_robots


def java(robot, name):
    with open(os.path.join(ROBOTS, robot, "src", "main", "java", "frc", "robot", name), encoding="utf-8") as fh:
        return re.sub(r"\s+", " ", fh.read())


@needs_robots
class PeashooterTest(unittest.TestCase):
    def test_both_robots_log_with_advantagekit_and_load_sloth_tune(self):
        for robot in ("Peashooter", "Black team"):
            src = java(robot, "Robot.java")
            self.assertIn("extends LoggedRobot", src, robot)
            self.assertIn(f'AkLogging.start("{robot}")', src, robot)
            self.assertIn("public SwerveDrive getSwerveDrive()", java(robot, "Drive.java"), robot)

    def test_128_verbosity_before_the_drive_is_built(self):
        src = java("Peashooter", "Drive.java")
        self.assertLess(src.index("SwerveDriveTelemetry.verbosity"), src.index("createSwerveDrive("))

    def test_129_red_flips_field_relative(self):
        self.assertIn("double flip = fieldR && isRed() ? -1 : 1;", java("Peashooter", "Drive.java"))

    def test_130_y_and_boot_face_away_on_red(self):
        src = java("Peashooter", "Drive.java")
        self.assertIn("Rotation2d.k180deg", src)
        self.assertIn("public void faceAwayOnRedOnce()", src)
        self.assertIn("drive.faceAwayOnRedOnce();", java("Peashooter", "Robot.java"))

    def test_131_132_every_stick_axis_negated(self):
        src = java("Peashooter", "Robot.java")
        for axis in ("getLeftY", "getLeftX", "getRightX"):
            self.assertIn(f"-controller.{axis}()", src, axis)


@needs_robots
class BlackTeamTest(unittest.TestCase):
    def test_165_right_stick_not_negated_twice(self):
        src = java("Black team", "Robot.java")
        self.assertIn("() -> controller.getRightX()", src)
        self.assertNotIn("-controller.getRightX()", src)

    def test_vision_is_off_and_never_fuses_during_a_test(self):
        self.assertIn("public static final boolean VISION_ENABLED = false;", java("Black team", "Constants.java"))
        self.assertIn("Constants.Vision.VISION_ENABLED && !tune.isTestActive()", java("Black team", "Robot.java"))

    def test_174_the_red_flip_comes_on_with_vision(self):
        src = java("Black team", "Drive.java")
        self.assertIn("private static final boolean FIELD_IS_ABSOLUTE = Constants.Vision.VISION_ENABLED;", src)
        self.assertIn("double flip = fieldR && FIELD_IS_ABSOLUTE && isRed() ? -1 : 1;", src)
        self.assertIn("-flip * MathUtil.applyDeadband(translationY.getAsDouble()", src)
        self.assertIn("-flip * MathUtil.applyDeadband(translationX.getAsDouble()", src)
        self.assertIn("if (FIELD_IS_ABSOLUTE && isRed())", src, "Y faces 180 on red")
        self.assertIn("if (FIELD_IS_ABSOLUTE && !headingSet && isRed())", src, "boot heading on red")
        self.assertIn("drive.faceAwayOnRedOnce();", java("Black team", "Robot.java"))


if __name__ == "__main__":
    unittest.main()
