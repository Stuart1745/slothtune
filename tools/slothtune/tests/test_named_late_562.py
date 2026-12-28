"""Decision 562: a named command registered after the auto that uses it is built does nothing."""

import json
import os
import shutil
import tempfile
import types
import unittest

from slothtune import ppcheck as P

AUTOS = {"A": {"Shoot"}, "B": {"Intake"}}
PATHS = {"p": {"Intake"}}
REG = 'NamedCommands.registerCommand("Shoot", shooter.shoot());'


def late(body, name="RobotContainer"):
    src = "public class %s {\n%s\n}" % (name, body)
    return [(r["name"], r["built"]) for r in P.late_names({name + ".java": src}, AUTOS, PATHS)]


class Order(unittest.TestCase):
    def test_registered_after_the_chooser(self):
        want = [("Shoot", "buildAutoChooser")]
        self.assertEqual(late("public RobotContainer() { c = AutoBuilder.buildAutoChooser(); %s }" % REG), want)
        self.assertEqual(late("Chooser c = AutoBuilder.buildAutoChooser();\npublic RobotContainer() { %s }" % REG), want,
                         "a field is made before the constructor runs")
        self.assertEqual(late("public RobotContainer() { c = AutoBuilder.buildAutoChooser(); names(); }\n"
                              "private void names() { %s }" % REG), want)

    def test_registered_first_is_fine(self):
        self.assertEqual(late("public RobotContainer() { %s c = AutoBuilder.buildAutoChooser(); }" % REG), [])
        self.assertEqual(late("public RobotContainer() { names(); c = AutoBuilder.buildAutoChooser(); }\n"
                              "private void names() { %s }" % REG), [])

    def test_what_cant_be_followed_says_nothing(self):
        self.assertEqual(late("public Command getAutonomousCommand() { return new PathPlannerAuto(\"A\"); }\n"
                              "public RobotContainer() { %s }" % REG), [], "built when auto starts")
        self.assertEqual(late("public RobotContainer() { d = Commands.defer(() -> AutoBuilder.buildAuto(\"A\"), s); %s }" % REG), [])
        self.assertEqual(late("public RobotContainer() {\n // c = AutoBuilder.buildAutoChooser();\n %s }" % REG), [])

    def test_only_the_autos_that_use_it(self):
        self.assertEqual(late('public RobotContainer() { c = AutoBuilder.buildAuto("B"); %s }' % REG), [])
        self.assertEqual(late('public RobotContainer() { c = AutoBuilder.buildAuto("A"); %s }' % REG), [("Shoot", "buildAuto")])
        both = REG.replace("Shoot", "Intake")
        self.assertEqual(late('public RobotContainer() { q = PathPlannerPath.fromPathFile("p"); %s }' % both),
                         [("Intake", "fromPathFile")])


class Small(unittest.TestCase):
    """The whole PathPlanner check on a small project: one auto that shoots."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        autos = os.path.join(self.dir, "src", "main", "deploy", "pathplanner", "autos")
        os.makedirs(autos)
        with open(os.path.join(autos, "A.auto"), "w", encoding="utf-8") as fh:
            json.dump({"command": {"type": "sequential", "data": {"commands": [
                {"type": "named", "data": {"name": "Shoot"}}, *self.more]}}}, fh)

    more = ()

    def names(self, code, data=None):
        whole = P.robot_model, P.capabilities
        P.robot_model, P.capabilities = (lambda *_: []), (lambda *_: dict.fromkeys(
            ("max_speed", "max_accel", "max_ang_vel_deg", "max_ang_accel_deg"), 1e9))
        try:
            r = P.check(types.SimpleNamespace(path=self.dir, pathplanner={}, data=data or {}, java={"RobotContainer.java":
                        "public class RobotContainer { public RobotContainer() { %s } }" % code}))
        finally:
            P.robot_model, P.capabilities = whole
        return [(f["level"], f["title"]) for f in r["findings"] if f["kind"] == "names"]


class Check(Small):
    def test_too_late_is_an_error_that_names_the_file(self):
        got = self.names("c = AutoBuilder.buildAutoChooser(); " + REG)
        self.assertEqual(got, [("error", "RobotContainer.java registers 'Shoot' after buildAutoChooser has already "
                                         "built the auto that uses it")])
        self.assertEqual(self.names(REG + " c = AutoBuilder.buildAutoChooser();"), [])

    def test_one_that_is_commented_out_isnt_registered(self):
        (level, title), = self.names("\n// " + REG + "\n")
        self.assertEqual(level, "error")
        self.assertIn("the code never registers it", title)

    def test_names_given_by_a_constant_or_a_map(self):
        self.assertEqual(self.names('String S = "Shoot"; NamedCommands.registerCommand(S, shooter.shoot());'), [])
        self.assertEqual(self.names('NamedCommands.registerCommands(Map.of("Shoot", shooter.shoot()));'), [])
        (level, title), = self.names('String S = "Shoot Hub"; NamedCommands.registerCommand(S, shooter.shoot());')
        self.assertEqual(level, "warn")
        self.assertIn("isn't in the code by that name", title)


class KeptOnPurpose(Small):
    """Decision 563: names the team keeps unregistered are one row between them, not a row each."""
    more = ({"type": "named", "data": {"name": "Intake"}},)

    def test_two_are_one_row(self):
        (level, title), = self.names("", {"slothtune.json": {"pathplanner": {"knownUnregistered": ["Shoot", "Intake"]}}})
        self.assertEqual((level, title), ("warn", "2 named commands the autos use aren't registered, kept on purpose: "
                                                  "'Intake' (auto 'A'); 'Shoot' (auto 'A')"))

    def test_a_name_off_the_list_keeps_its_own_row(self):
        got = self.names("", {"slothtune.json": {"pathplanner": {"knownUnregistered": ["Shoot"]}}})
        self.assertEqual([lv for lv, _ in got], ["error", "warn"], "one off the list is still an error of its own")


if __name__ == "__main__":
    unittest.main()
