"""Decisions 661 and 662: the problem "A button or stick does nothing, or does the wrong thing", and its lesson.

Every other problem starts at the robot. A student at the driver station who presses a button and sees
nothing happen had only "A motor does nothing" to open, which starts at the motor's CAN plug. This one
follows the press along its path: the controller, the laptop, the port the code reads, the mode, the
button, the binding, the command, and only then the mechanism."""

import json
import unittest
from pathlib import Path

from slothtune import codelines, diagnose

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "button_wrong"
PORT, BOUND = "Controller on the code's port", "Button bound as you expect"

JAVA = '''package frc.robot;

import edu.wpi.first.wpilibj2.command.button.CommandXboxController;

public class Robot extends TimedRobot {
  CommandXboxController driver = new CommandXboxController(0);
  // CommandXboxController old = new CommandXboxController(3);
  private final Joystick tester = new Joystick(1);

  public Robot() {
    driver.a().onTrue(shooter.shoot());
    driver.rightTrigger().whileTrue(intake.run());
    driver.back().onTrue(Commands.runOnce(() -> tune.go())
        .andThen(Commands.none()));
    // driver.b().onTrue(climber.up());
    SmartDashboard.putBoolean("A", driver.getHID().getAButton());
  }

  public void teleopPeriodic() {
    if (tester.getRawButton(2)) {
      arm.stow();
    }
  }
}
'''


class Project:
    java = {"src/main/java/frc/robot/Robot.java": JAVA}


def named(ev, short):
    return next(c for c in ev["checks"] if c["short"] == short)


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]

    def test_it_sits_with_the_parts_that_do_nothing(self):
        one = next(e for e in diagnose.ENTRY if e[0] == "one")
        self.assertIn(SID, one[3])
        self.assertLess(one[3].index("motor_dead"), one[3].index(SID))
        self.assertIn("a button or stick does nothing", one[2])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["weak"], ["joysticks", "mechanisms", "settings"]))

    def test_the_checks_follow_the_press(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         ["Laptop sees the controller", PORT, "Controller in X mode", "The button itself works", BOUND,
                          "Its command runs when pressed", "Mechanism works another way"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 1, 2, 2, 3, 3])
        # Nothing moves until the last two: the laptop and the code answer the first five.
        self.assertEqual([c["where"] for c in self.s["checks"]], [diagnose.LAPTOP] * 5 + [diagnose.BLOCKS] * 2)
        self.assertIn("path", self.s["note"])

    def test_it_ends_at_the_mechanism_and_says_where_to_go_on(self):
        last = self.s["checks"][-1]
        self.assertEqual(last["action"], {"type": "troubleshoot", "symptom": "motor_dead"})
        self.assertIn("The controls are fine", last["if_no"])
        self.assertEqual(named(self.s, "The button itself works")["action"]["tab"], "controllers")

    def test_what_wpilib_said_in_the_logs_answers_the_port(self):
        self.assertEqual(named(self.s, PORT)["auto"]["net"], ["dslog-joystick", "robotlog-joystick"])
        net = {"checks": [{"id": "dslog-joystick", "level": "warn",
                           "title": "The code read Button 1 on port 0, which no controller had, for about 8 s"}]}
        c = named(diagnose.evaluate(SID, net=net), PORT)
        self.assertEqual((c.get("suggest"), c.get("auto_answer")), ("no", None))
        self.assertIn("which no controller had", " ".join(c["evidence"]))
        quiet = named(diagnose.evaluate(SID, net={"checks": []}), PORT)
        self.assertIsNone(quiet.get("suggest"))

    def test_it_is_rev_only_and_says_both_driver_stations(self):
        text = json.dumps(self.s).lower()
        for word in ("ctre", "talon", "falcon", "kraken", "pigeon", "cancoder", "phoenix"):
            self.assertNotIn(word, text)
        first = self.s["checks"][0]
        self.assertIn("the Gamepad tab in 2027", first["how"])
        # Read from the WPILib documents: 2026 has a Rescan button and F1, 2027 the left Ctrl key; a drag locks.
        self.assertIn("F1 in 2026, the left Ctrl key in 2027", first["fix"])
        self.assertIn("Dragging also locks it there", named(self.s, PORT)["fix"])
        self.assertIn("2027: check its Locked box", named(self.s, PORT)["fix"])


class CodeTest(unittest.TestCase):
    def test_where_the_code_makes_each_controller(self):
        got = codelines.answer(Project, SID, PORT)
        self.assertEqual([(r["line"], r["code"]) for r in got["rows"]],
                         [(6, "CommandXboxController driver = new CommandXboxController(0);"),
                          (8, "private final Joystick tester = new Joystick(1);")])
        self.assertIsNone(got["said"])

    def test_where_it_binds_and_reads_buttons(self):
        got = codelines.answer(Project, SID, BOUND)
        self.assertEqual([(r["line"], r["inside"]) for r in got["rows"]],
                         [(11, "Robot"), (12, "Robot"), (13, "Robot"), (20, "teleopPeriodic")])
        code = " ".join(r["code"] for r in got["rows"])
        self.assertIn("driver.a().onTrue(shooter.shoot());", code)
        self.assertIn("tester.getRawButton(2)", code)
        self.assertNotIn("climber", code, "a binding somebody turned off isn't one that runs")
        self.assertNotIn("SmartDashboard", code, "shown on a dashboard, not driven")

    def test_the_bindings_are_a_list_to_scan(self):
        """Eight bindings as whole statements pushed all but the first out of view on a laptop."""
        got = codelines.answer(Project, SID, BOUND)
        self.assertIs(got["brief"], True)
        self.assertEqual(got["rows"][2]["code"], "driver.back().onTrue(Commands.runOnce(() -> tune.go()) \u2026")
        self.assertTrue(all("\n" not in r["code"] for r in got["rows"]))
        self.assertNotIn("brief", codelines.answer(Project, SID, PORT), "a statement to read whole")
        many = "public class Robot { public Robot() {\n" + "".join(f"  c.pov({n}).onTrue(x.go{n}());\n" for n in range(20)) + "} }"

        class Lots:
            java = {"Robot.java": many}
        got = codelines.answer(Lots, SID, BOUND)
        self.assertEqual((len(got["rows"]), got["more"]), (16, 4))
        page = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.assertIn("c.brief", page)
        self.assertIn("ts-code-1", page)
        self.assertIn(".ts-code > div.ts-code-1 {", (WEB / "style.css").read_text(encoding="utf-8"))

    def test_code_with_neither_says_so(self):
        class Bare:
            java = {"Robot.java": "public class Robot { void x() { drive.stop(); } }"}
        self.assertEqual(codelines.answer(Bare, SID, PORT)["said"], "Sloth Tune found no line in this robot's code that makes a controller.")
        self.assertEqual(codelines.answer(Bare, SID, BOUND)["said"],
                         "Sloth Tune found no line in this robot's code that binds a button to a command or reads one.")

    def test_the_page_gets_the_lines_on_those_two_checks_only(self):
        ev = codelines.add(diagnose.evaluate(SID), Project)
        self.assertEqual([c["short"] for c in ev["checks"] if c.get("code")], [PORT, BOUND])


class LessonTest(unittest.TestCase):
    def setUp(self):
        self.tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.learn = (WEB / "learn.js").read_text(encoding="utf-8")
        self.teks = (WEB / "teks.js").read_text(encoding="utf-8")

    def test_the_problems_hover_text_links_the_lesson(self):
        line = next(x for x in self.tips.split("\n") if x.strip().startswith('"trouble.sym.button_wrong"'))
        self.assertTrue(line.rstrip().rstrip(",").endswith('"button_path"]'), line[-60:])

    def test_the_lesson_is_in_the_joysticks_chapter_and_walks_the_same_path(self):
        self.assertIn('lessons: ["deadband", "stick_drift", "button_bounce", "button_path"] }', self.learn)
        at = self.learn.index('    button_path: { title: "From a button to a command"')
        body = self.learn[at:self.learn.index("    battery: { title:", at)]
        steps = ["<b>The controller.</b>", "<b>The laptop.</b>", "<b>The mode.</b>", "<b>The code reads a port.</b>",
                 "<b>The binding.</b>", "<b>The command.</b>", "<b>Then the mechanism.</b>"]
        where = [body.index(s) for s in steps]
        self.assertEqual(where, sorted(where))
        self.assertIn("A button or stick does nothing, or does the wrong thing", body)
        self.assertIn(diagnose.BY_ID[SID]["title"], body)

    def test_it_counts_toward_using_a_computer_to_run_a_robot(self):
        self.assertIn('    button_path: ["", "R1-5A R2-5A"],', self.teks)
        lessons = json.loads((HERE.parent / "lessons.json").read_text(encoding="utf-8"))
        self.assertIn("button_path", json.dumps(lessons))


if __name__ == "__main__":
    unittest.main()
