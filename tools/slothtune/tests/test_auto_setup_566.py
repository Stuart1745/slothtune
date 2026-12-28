"""Decision 566: what AutoBuilder.configure is handed: the robot's own speeds, and paths mirrored for red only."""

import os
import types
import unittest

from slothtune import diagnose, loopcode, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

CODE = """
class Drive {
  void setupPathPlanner() {
    AutoBuilder.configure(swerve::getPose, swerve::resetOdometry, %(speeds)s, %(out)s,
        new PPHolonomicDriveController(new PIDConstants(5.0, 0.0, 0.1), new PIDConstants(5.0, 0.0, 0.0)), config,
        %(flip)s, this);
  }
}
"""
RED = "() -> DriverStation.getAlliance().map(a -> a == DriverStation.Alliance.Red).orElse(false)"
GOOD = {"speeds": "swerve::getRobotVelocity", "out": "(speeds, feed) -> { swerve.setChassisSpeeds(speeds); }", "flip": RED}


def ids(**change):
    p = types.SimpleNamespace(java={"src/Drive.java": CODE % dict(GOOD, **change)})
    return [(f["level"], f["id"]) for f in loopcode.auto_setup(p)]


class AutoSetup(unittest.TestCase):
    def test_the_robots_own_speeds_mirrored_for_red_is_fine(self):
        self.assertEqual(ids(), [])
        self.assertEqual(ids(speeds="this::getSpeeds", out="this::driveRobotRelative", flip="this::isRed"), [])

    def test_speeds_in_the_fields_directions(self):
        self.assertEqual(ids(speeds="swerve::getFieldVelocity"), [("error", "auto_field_speeds")])
        self.assertEqual(ids(speeds="() -> swerve.getFieldVelocity()"), [("error", "auto_field_speeds")])
        self.assertEqual(ids(speeds="() -> ChassisSpeeds.fromFieldRelativeSpeeds(swerve.getFieldVelocity(), heading())"), [],
                         "turned into the robot's own")
        self.assertEqual(ids(out="speeds -> swerve.driveFieldOriented(speeds)"), [("error", "auto_field_output")])

    def test_paths_never_or_always_mirrored(self):
        self.assertEqual(ids(flip="() -> false"), [("warn", "auto_never_mirrored")])
        self.assertEqual(ids(flip="() -> { return false; }"), [("warn", "auto_never_mirrored")])
        self.assertEqual(ids(flip="() -> true"), [("error", "auto_always_mirrored")])

    def test_troubleshoot_asks_about_each(self):
        sym = diagnose.BY_ID["auto_inaccurate"]
        asked = [x for c in sym["checks"] for x in (c.get("auto") or {}).get("lint", [])]
        for x in ("auto_never_mirrored", "auto_always_mirrored", "auto_field_speeds", "auto_field_output"):
            self.assertIn(x, asked)

    @needs_robots
    def test_the_real_robots_are_set_up_right(self):
        for robot in ("Peashooter", "Black team"):
            self.assertEqual(loopcode.auto_setup(yagslcfg.Project(os.path.join(ROBOTS, robot))), [], robot)


if __name__ == "__main__":
    unittest.main()
