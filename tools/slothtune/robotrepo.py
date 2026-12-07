"""Where the robot projects are.

The robots (Peashooter, Black team, Examples) sit beside tools/ and common/, in Sloth Tune's own repo
(copies from the team repo, NTX2027Offseason, its StuartTesting branch) as in the team repo, so nothing
needs setting. SLOTHTUNE_ROBOT_REPO points the tool, and its tests of the real robots, at another
checkout's robots instead.
"""
import os
import unittest

from . import paths

HERE = os.path.dirname(os.path.abspath(__file__))
# The repo Sloth Tune itself is in: its docs and its Java library are here (installed: inside the app).
TOOL_REPO = paths.TOOL_REPO
# The repo the robots are in: the same one, unless SLOTHTUNE_ROBOT_REPO says otherwise. Installed
# (decision 263): Documents/Sloth Tune, where the first run copies them.
ROBOTS = os.path.abspath(os.environ.get("SLOTHTUNE_ROBOT_REPO") or paths.user_robots())
# 12-05: the team cut Peashooter down to drive only (c103462). Its code from before - shooter, intake,
# feeder - is kept as a fixture: the mechanism tests' real-robot example. Never synced, never deployed.
PEASHOOTER_WITH_MECHANISMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests", "fixtures", "robots", "Peashooter")

HAVE_ROBOTS = all(os.path.isdir(os.path.join(ROBOTS, d)) for d in ("Peashooter", "Black team", "Examples"))
WHY = ("reads the real robots: Sloth Tune's repo has them beside tools/, or SLOTHTUNE_ROBOT_REPO names a "
       "checkout that has them")

# For tests that read the real robots' files: skipped, saying why, where there are no robots.
needs_robots = unittest.skipUnless(HAVE_ROBOTS, WHY)


def skip_module_without_robots():
    """For a test module that loads a robot as it is imported."""
    if not HAVE_ROBOTS:
        raise unittest.SkipTest(WHY)


def none_found(robots=None):
    """What the GUI and the command line say when there are no robot projects where they look
    (robots, else ROBOTS), and how to fix it: clear SLOTHTUNE_ROBOT_REPO, pull Sloth Tune's repo
    again, or point the setting at a checkout of the team repo."""
    robots = robots or ROBOTS
    if os.environ.get("SLOTHTUNE_ROBOT_REPO"):
        where = (f"SLOTHTUNE_ROBOT_REPO is {robots}, and there are no robot projects there (a robot project is a "
                 "folder with src/main/deploy/swerve). Sloth Tune's repo has the robots beside tools/: clear the "
                 "setting to use them ([Environment]::SetEnvironmentVariable(\"SLOTHTUNE_ROBOT_REPO\", $null, "
                 "\"User\") in PowerShell)")
    else:
        where = (f"No robot projects found in {robots} (a robot project is a folder with src/main/deploy/swerve). "
                 "Sloth Tune's repo has them beside tools/ (Peashooter, Black team, Examples): pull it again")
    return (f"{where}, or point the tool at a checkout of the team repo, NTX2027Offseason, on its StuartTesting "
            'branch: setx SLOTHTUNE_ROBOT_REPO "C:\\path\\to\\NTX2027Offseason". Then open a new terminal '
            "and start it again.")
