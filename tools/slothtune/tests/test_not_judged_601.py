"""Decision 601: a config check with nothing to read never has Troubleshoot suggest that all is well."""
import os
import types
import unittest
from unittest import mock

from slothtune import diagnose as D, yagslcfg as Y

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
STARTUP = "Does the robot code build the auto at startup"


def said(sid, prefix, p, lint=()):
    ev = D.evaluate(sid, list(lint), unread=Y.not_judged(p))
    return next(c for c in ev["checks"] if c["q"].startswith(prefix))


def code(**files):
    """Only what the auto and speed checks read of a project."""
    return types.SimpleNamespace(java={k + ".java": v for k, v in files.items()}, path=os.path.join(REPO, "nowhere"))


class Files(unittest.TestCase):
    def test_no_robot_code_open_suggests_nothing(self):
        for sid, prefix in D.SETTLED_BY_CONFIG:
            c = said(sid, prefix, None)
            self.assertNotIn("suggest", c, prefix)
            self.assertIn("no robot code is open", c["not_judged"])

    def test_a_robot_with_no_pathplanner_autos_is_not_fine_at_them(self):
        p = Y.Project(os.path.join(REPO, "Black team"))
        for prefix in (STARTUP, "Does the robot code run PathPlanner's warmup"):
            c = said("auto_first_run", prefix, p, Y.lint(p))
            self.assertNotIn("suggest", c)
            self.assertIn("doesn't build a PathPlanner auto", c["not_judged"])

    def test_a_robot_with_them_still_gets_its_yes(self):
        p = Y.Project(os.path.join(REPO, "Peashooter"))
        self.assertEqual(Y.not_judged(p), {})
        self.assertEqual(said("auto_first_run", STARTUP, p, Y.lint(p))["suggest"], "yes")

    def test_a_finding_still_answers(self):
        c = said("auto_first_run", STARTUP, None, [{"id": "auto_built_late", "title": "Late"}])
        self.assertEqual((c["auto_answer"], c.get("not_judged")), ("no", None))


class BuiltLate(unittest.TestCase):
    ROBOT = "class Robot { public void autonomousInit() { auto = container.getAutonomousCommand(); auto.schedule(); } }"

    def late(self, body):
        p = code(Robot=self.ROBOT, RobotContainer="class RobotContainer { public Command getAutonomousCommand() { " + body + " } }",
                 Uses="class U { void f() { FollowPathCommand.warmupCommand(); AutoBuilder.configure(); } }")
        return [f["id"] for f in Y.first_auto_findings(p)]

    def test_the_templates_getter_that_builds_it_is_late(self):
        self.assertEqual(self.late('return new PathPlannerAuto("Two");'), ["auto_built_late"])

    def test_a_getter_that_hands_over_one_already_built_is_not(self):
        self.assertEqual(self.late("return chooser.getSelected();"), [])

    def test_a_method_that_calls_itself_ends(self):
        self.assertEqual(self.late("return getAutonomousCommand();"), [])


class TopSpeed(unittest.TestCase):
    def speed(self, arg, constants):
        p = code(Drive=f"x = parser.createSwerveDrive({arg}, pose);", Constants=constants)
        return Y.Project.create_swerve_max_speed(p)[0]

    def test_from_a_constants_file(self):
        self.assertEqual(self.speed("Constants.MAX_SPEED", "public static final double MAX_SPEED = 4.5;"), 4.5)
        self.assertAlmostEqual(self.speed("Constants.MAX_SPEED", "double MAX_SPEED = Units.feetToMeters(14.5);"), 4.4196)

    def test_two_values_or_a_sum_is_not_guessed(self):
        self.assertIsNone(self.speed("Constants.MAX_SPEED", "double MAX_SPEED = 4.5; double MAX_SPEED = 5;"))
        self.assertIsNone(self.speed("Constants.MAX_SPEED", "double MAX_SPEED = 4.5 * SCALE;"))


class Page(unittest.TestCase):
    def test_flags_from_before_it_disconnected_do_not_answer(self):
        from slothtune import server
        with mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "project", None), \
                mock.patch.object(server.S, "flags", [{"rule": "dropout", "module": "FL", "text": "dropped"}]), \
                mock.patch.object(server.diagnose, "evaluate", side_effect=D.evaluate) as ev:
            server.api_diagnose("pod_not_moving")
        self.assertEqual(ev.call_args.args[2], [])

    def test_the_page_shows_why(self):
        with open(os.path.join(REPO, "tools", "slothtune", "web", "trouble.js"), encoding="utf-8") as fh:
            self.assertIn("k.not_judged", fh.read())


if __name__ == "__main__":
    unittest.main()
