"""Decision 592: robot code that throws the first time it runs, found before it is deployed."""
import os
import types
import unittest

from slothtune import loopcode, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots


def ids(src, name="Arm.java"):
    p = types.SimpleNamespace(java={"src/main/java/frc/robot/" + name: "class A { void f() {\n" + src + "\n} }"})
    return [f["id"] for f in loopcode.stops(p)]


class Stops(unittest.TestCase):
    def test_the_alliance(self):
        self.assertEqual(ids("boolean red = DriverStation.getAlliance().get() == Alliance.Red;"), ["code_alliance"])
        self.assertEqual(ids("if (DriverStation.getAlliance().isPresent() && DriverStation.getAlliance().get() == Alliance.Red) x();"), [])
        self.assertEqual(ids("// DriverStation.getAlliance().get()"), [], "a comment")
        self.assertEqual(ids("boolean red = DriverStation.getAlliance().orElse(Alliance.Blue) == Alliance.Red;"), [])

    def test_the_alliance_is_known_while_enabled(self):
        # The team's 2026 code: enabled, so the Driver Station is connected and has said it.
        self.assertEqual(ids("} public void teleopPeriodic() { if (team == null) { team = DriverStation.getAlliance().get(); }"), [])
        self.assertEqual(ids("} public void teleopPeriodic() { go(); } public Arm() { red = DriverStation.getAlliance().get() == Alliance.Red;"), ["code_alliance"])

    def test_something_that_may_be_empty(self):
        self.assertEqual(ids("Optional<EstimatedRobotPose> pose = estimator.update(r); add(pose.get().timestampSeconds);"), ["code_maybe_empty"])
        self.assertEqual(ids("var a = DriverStation.getAlliance(); red = a.get() == Alliance.Red;"), ["code_maybe_empty"])
        for ok in ("if (pose.isEmpty()) return;", "if (!pose.isPresent()) return;"):
            self.assertEqual(ids("Optional<EstimatedRobotPose> pose = estimator.update(r); " + ok + " add(pose.get());"), [])
        self.assertEqual(ids("Optional<Pose2d> pose = f(); pose.ifPresent(this::add);"), [])

    def test_a_default_command_that_names_no_subsystem(self):
        for bad in ("Commands.run(() -> stop())", "new RunCommand(() -> move(a, b))", "Commands.runEnd(() -> go(), () -> stop())",
                    "Commands.run(() -> stop()).withName(\"idle\")"):
            self.assertEqual(ids(f"arm.setDefaultCommand({bad});"), ["code_default_command"], bad)
        for ok in ("Commands.run(() -> stop(), arm)", "new RunCommand(() -> move(a, b), arm)", "arm.run(() -> stop())", "arm.hold()",
                   "Commands.runEnd(() -> go(), () -> stop(), arm)", "drive.drive(() -> x(), () -> y())"):
            self.assertEqual(ids(f"arm.setDefaultCommand({ok});"), [], ok)

    def test_one_command_in_two_groups(self):
        self.assertEqual(ids("Command shoot = shooter.shoot(); a = Commands.sequence(aim(), shoot); b = drive.go().andThen(shoot);"), ["code_command_twice"])
        self.assertEqual(ids("Command shoot = shooter.shoot(); a = shoot.withTimeout(2); b = aim().alongWith(shoot);"), ["code_command_twice"])
        self.assertEqual(ids("Command shoot = shooter.shoot(); a = Commands.sequence(aim(), shoot); button.onTrue(aim());"), [])
        self.assertEqual(ids("a = Commands.sequence(aim(), shoot()); b = drive.go().andThen(shoot());"), [], "a method makes a new one each time")

    def test_text_compared_with_equals_signs(self):
        for bad in ('won = DriverStation.getGameSpecificMessage() == "r";', 'if (mode != "auto") x();', 'if ("auto" == mode) x();'):
            self.assertEqual(ids(bad), ["code_text_compared"], bad)
        for ok in ('if (mode.equals("a == b")) x();', 'if (mode == null) put("mode");', 'log("speed == " + v);', "if (c == 'r') x();",
                   'x = a == b ? "one" : "two";'):
            self.assertEqual(ids(ok), [], ok)

    def test_a_loop_that_waits(self):
        self.assertEqual(ids("while (!beam.get()) { motor.set(0.2); }"), ["code_waits_loop"])
        self.assertEqual(ids("while (encoder.getPosition() < 10) { motor.set(0.2); }"), ["code_waits_loop"])
        self.assertEqual(ids("while (i < 10) { i++; }  while (it.hasNext()) { use(it.next()); }"), [])
        self.assertEqual(ids("new Thread(() -> { while (!beam.get()) { } }).start();"), [], "on a thread of its own")

    @needs_robots
    def test_no_false_alarm_on_the_real_robots(self):
        for path in (os.path.join(ROBOTS, "Peashooter"), os.path.join(ROBOTS, "Black team"), os.path.join(ROBOTS, "Examples")):
            self.assertEqual(loopcode.stops(yagslcfg.Project(path)), [], path)


if __name__ == "__main__":
    unittest.main()
