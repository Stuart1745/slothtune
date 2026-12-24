"""Stuart 12-24, decision 385 "A & B": a programming chapter, and short lessons on open and closed loops, servo
motors, degrees of freedom, and linkages and grippers.

The numbers are worked out in tools/dev/lessonfigs_code.py and lessonfigs_controls.py, which draw the figures;
the words must agree. What the lessons say of our robots' code is checked against that code."""
import os
import re
import sys
import tempfile
import unittest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(PKG))
DEV = os.path.join(REPO, "tools", "dev")
WEB = os.path.join(PKG, "web")
if DEV not in sys.path:
    sys.path.insert(0, DEV)
import lessonfigs_code as C  # noqa: E402
import lessonfigs_controls as K  # noqa: E402

from slothtune import lessons_export  # noqa: E402

CODE = ["code_variables", "code_flowchart", "code_decisions", "code_loops", "code_methods", "code_comments", "code_sensor"]


def java(*path):
    with open(os.path.join(REPO, *path), encoding="utf-8") as fh:
        return fh.read()


class CodeAndControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        book = lessons_export.build()
        cls.chapters, cls.lessons = {c["id"]: c["lessons"] for c in book["chapters"]}, book["lessons"]

    def words(self, key):
        les = self.lessons[key]
        return re.sub(r"<[^>]+>", "", " ".join([les["short"], *les["body"]])).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")

    def test_the_chapter_and_the_four_controls_lessons_are_there(self):
        self.assertEqual(self.chapters["code"], CODE)
        for ch, key in (("basics", "loop_open_closed"), ("basics", "servo_motor"), ("mechs", "mech_dof"), ("mechs", "mech_linkage")):
            self.assertIn(key, self.chapters[ch])

    def test_the_words_say_the_worked_out_numbers(self):
        n, k, c = C.N, K.N, C.c
        want = {
            "code_variables": [c(n["volts"], 1) + " V"],
            "code_loops": [c(n["avg_ft"]) + " ft", c(n["missed"]) + " missed loops"],
            "code_sensor": ["= " + c(n["threshold"]) + " A", c(n["margin"]) + " A to spare", c(n["hold_loops"]) + " loops", c(n["seen_s"], 2) + " s", c(n["bump_ms"] / 1000, 2) + " second bump"],
            "loop_open_closed": [c(k["lost_ft"], 1) + " ft", c(k["open_ft"], 1) + " ft", c(k["weak_ft"]) + " ft", c(k["closed_s"], 1) + " seconds"],
            "servo_motor": [c(k["srs_inlb"], 1) + " in·lb", c(k["srs_lb3"], 1) + " lb", c(k["us_deg"], 1) + " µs for each degree", c(k["us90"]) + " µs", c(k["wpi_per_deg"], 2) + "°"],
            "mech_linkage": [c(k["bar_up"], 1) + " in", c(k["jaw_lb"]) + " lb on each jaw", c(k["hold_lb"], 1) + " lb", c(k["jaw_in"], 2) + " in", c(k["jaw3_lb"]) + " lb instead of"],
        }
        for key, parts in want.items():
            for part in parts:
                self.assertIn(part, self.words(key), key)

    def test_what_they_say_of_our_robots_code_is_so(self):
        robot, intake, shooter, picker, sensor = (java(*p) for p in (
            ("Black team", "src", "main", "java", "frc", "robot", "Robot.java"), ("Black team", "src", "main", "java", "frc", "robot", "Subsystems", "Intake.java"),
            ("Black team", "src", "main", "java", "frc", "robot", "Subsystems", "Shooter.java"),
            ("common", "slothtune", "java", "frc", "lib", "slothtune", "BatteryPicker.java"), ("common", "slothtune", "java", "frc", "lib", "slothtune", "CurrentSensor.java")))
        for text, parts in ((robot, ("controller.leftTrigger().whileTrue(intake.intakeIn())", "controller.povLeft().whileTrue(intake.intakeIn())",
                                     "controller.povDown().whileTrue(intake.intakeOut())", "Drive.drive negates the turn itself")),
                            (intake, ("IN_SPEED = 0.8", "OUT_SPEED = -0.6", "CAN_ID = 9", "/** Intake in while held. */", "startEnd(() -> motor.set(IN_SPEED), motor::stopMotor)")),
                            (shooter, ("setSetpoint(3500, SparkMax.ControlType.kVelocity)",)), (picker, ("CHARGED_V = 12.8", "CHARGE_IT_V = 12.5", 'case "retire"')),
                            (sensor, ("holdS = 0.06", "ignoreS = 0.25"))):
            for part in parts:
                self.assertIn(part, text, "a lesson quotes this: change the lesson too")
        self.assertEqual((C.IGNORE_S, C.HOLD_S), (0.25, 0.06))

    def test_the_drawings_in_the_repo_are_the_scripts(self):
        used = {f["src"] for les in self.lessons.values() for f in les.get("figures", [])}
        with tempfile.TemporaryDirectory() as d:
            for x in ("code", "control", "mech", "motor"):
                os.makedirs(os.path.join(d, x))
            for fig in C.figures() + K.figures():
                fig.write(d)
                with open(os.path.join(d, fig.path), encoding="utf-8") as new, open(os.path.join(WEB, "img", fig.path), encoding="utf-8") as old:
                    svg = new.read()
                    self.assertEqual(svg, old.read(), f"{fig.path}: run its script in tools/dev")
                self.assertIn("img/" + fig.path, used)
                self.assertNotIn("infinite", svg, "plays once and holds")
                self.assertGreaterEqual(min(float(x) for x in re.findall(r'font-size="([\d.]+)"', svg)), 12)


if __name__ == "__main__":
    unittest.main()
