"""Decision 100: Error Prone runs in CI over Sloth Tune's own Java only. Its path filter must keep the
robots' code out (a team's build never changes) and let every library file in, on either slash."""

import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SCRIPT = os.path.join(REPO, "tools", "errorprone.gradle")
CI = os.path.join(REPO, ".github", "workflows", "ci.yml")


def excluded_paths():
    with open(SCRIPT, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"excludedPaths = '([^']+)'", text)
    # Groovy's single-quoted string: \\ is one backslash.
    return m.group(1).replace("\\\\", "\\")


class ErrorProneTest(unittest.TestCase):
    def test_only_the_library_is_checked(self):
        skip = re.compile(excluded_paths())
        for robot in (r"C:\robots\Black team\src\main\java\frc\robot\subsystems\Intake.java",
                      "/home/runner/work/robots/Peashooter/src/main/java/frc/robot/Robot.java"):
            self.assertTrue(skip.fullmatch(robot), robot)
        for lib in (r"C:\robots\common\slothtune\java\frc\lib\slothtune\SlothTune.java",
                    "/home/runner/work/slothtune/common/slothtune-photonvision/java/frc/lib/x/Y.java",
                    "/w/robots/common/slothtune/test/frc/lib/slothtune/MotorGuardTest.java"):
            self.assertFalse(skip.fullmatch(lib), lib)

    def test_ci_runs_it_once(self):
        with open(CI, encoding="utf-8") as fh:
            ci = fh.read()
        self.assertEqual(ci.count("--init-script \"$GITHUB_WORKSPACE/slothtune/tools/errorprone.gradle\""), 1)
        self.assertIn("if: matrix.project == 'Black team'", ci)


if __name__ == "__main__":
    unittest.main()
