"""11-28: Black team's package folder went from subsystems to Subsystems. On Windows the old build folder
kept its spelling, the jar stored frc/robot/subsystems/Vision.class, and the robot died at boot with
ClassNotFoundException: frc.robot.Subsystems.Vision (seen in the simulator from this laptop's checkout;
a deploy would have shipped the same jar). `slothtune robot` now clears such compiled folders first."""

import os
import tempfile
import unittest
from unittest import mock

from slothtune import cli


def touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").close()


class StaleClassCase(unittest.TestCase):
    def project(self, src_pkg, built_pkg):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = os.path.join(tmp.name, "Black team")
        touch(os.path.join(p, "src", "main", "java", "frc", "robot", src_pkg, "Vision.java"))
        touch(os.path.join(p, "build", "classes", "java", "main", "frc", "robot", built_pkg, "Vision.class"))
        touch(os.path.join(p, "build", "tmp", "compileJava", "previous-compilation-data.bin"))
        touch(os.path.join(p, "build", "libs", "Black team.jar"))
        return mock.Mock(path=p)

    def test_a_folder_spelled_differently_is_found_and_cleared(self):
        p = self.project("Subsystems", "subsystems")
        self.assertEqual(cli.stale_class_dirs(p), [os.path.join("frc", "robot", "subsystems")])
        self.assertEqual(cli.clean_stale_classes(p), [os.path.join("frc", "robot", "subsystems")])
        for part in (("classes",), ("tmp", "compileJava"), ("libs",)):
            self.assertFalse(os.path.exists(os.path.join(p.path, "build", *part)), part)

    def test_matching_folders_are_left_alone(self):
        p = self.project("Subsystems", "Subsystems")
        self.assertEqual(cli.clean_stale_classes(p), [])
        self.assertTrue(os.path.exists(os.path.join(p.path, "build", "classes", "java", "main", "frc", "robot",
                                                    "Subsystems", "Vision.class")))

    def test_a_robot_never_built_has_nothing_stale(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.assertEqual(cli.stale_class_dirs(mock.Mock(path=tmp.name)), [])


if __name__ == "__main__":
    unittest.main()
