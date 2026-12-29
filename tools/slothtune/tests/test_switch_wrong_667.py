"""Decision 667: the problem "A limit switch or beam break reads wrong".

"A sensor reads wrong" had the drive encoders, the gyro and the camera, and nothing for the switches and beams on
a mechanism. The problem follows a switch's signal: the sensor, its cable, its port, the way the code reads it,
then what the code does with it."""

import json
import unittest
from pathlib import Path

from slothtune import codelines, diagnose

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "switch_wrong"
PORT = "Cable in the code's port"

JAVA = '''package frc.robot;

public class Intake extends SubsystemBase {
  private final DigitalInput beam = new DigitalInput(3);
  // private final DigitalInput old = new DigitalInput(7);
  private final SparkMax lift = new SparkMax(21, MotorType.kBrushless);

  public boolean hasPiece() {
    return !beam.get();
  }

  public boolean atTop() {
    return lift.getForwardLimitSwitch().isPressed();
  }
}
'''


class Project:
    java = {"src/main/java/frc/robot/Intake.java": JAVA}


def named(ev, short):
    return next(c for c in ev["checks"] if c["short"] == short)


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]

    def test_it_sits_with_the_sensors_that_read_wrong(self):
        sensors = next(e for e in diagnose.ENTRY if e[0] == "sensors")
        self.assertEqual(sensors[3], ["drive_encoder", "gyro", "camera", SID])
        self.assertIn("a limit switch or a beam break", sensors[2])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["accuracy"], ["mechanisms", "settings"]))

    def test_the_checks_follow_the_signal(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         ["Sensor lined up, powered", PORT, "Reading changes by hand", "Reads the right way round",
                          "Reading holds steady", "Code acts on the sensor"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 1, 2, 2, 3])
        # Nothing has to move until the reading is watched with the mechanism going.
        self.assertEqual([c["where"] for c in self.s["checks"]], [diagnose.DISABLED] * 4 + [diagnose.BLOCKS] * 2)
        self.assertIn("signal", self.s["note"])

    def test_the_readout_it_opens_is_on_the_page(self):
        act = named(self.s, "Reading changes by hand")["action"]
        self.assertEqual((act["type"], act["tab"], act["panel"], act["name"]), ("tab", "bringup", "br-sensors", "Every sensor reads"))
        self.assertEqual(named(self.s, "Reading holds steady")["action"], act)
        bringup = (WEB / "bringup.js").read_text(encoding="utf-8")
        self.assertIn('<div class="panel" id="br-sensors">', bringup)
        self.assertIn(">Every sensor reads</h2>", bringup)
        self.assertIn('bringup: "Design check"', (WEB / "trouble.js").read_text(encoding="utf-8"), "the button names the tab")

    def test_it_says_both_controllers_and_is_rev_only(self):
        how = named(self.s, "Reads the right way round")["how"]
        self.assertIn("a SystemCore both pull an input up", how)
        text = json.dumps(self.s).lower()
        for word in ("ctre", "talon", "falcon", "kraken", "pigeon", "cancoder", "phoenix"):
            self.assertNotIn(word, text)

    def test_evaluate_answers_nothing_by_itself(self):
        ev = diagnose.evaluate(SID)
        self.assertIsNone(ev["first_failing"])
        self.assertFalse([c for c in ev["checks"] if c.get("auto_answer") or c.get("suggest")])


class CodeTest(unittest.TestCase):
    def test_where_the_code_makes_each_input(self):
        got = codelines.answer(Project, SID, PORT)
        self.assertEqual([(r["line"], r["inside"]) for r in got["rows"]], [(4, None), (13, "atTop")])
        self.assertEqual(got["rows"][0]["code"], "private final DigitalInput beam = new DigitalInput(3);")
        self.assertIn("getForwardLimitSwitch()", got["rows"][1]["code"])
        self.assertIsNone(got["said"])
        self.assertNotIn("brief", got)

    def test_code_with_neither_says_so(self):
        class Bare:
            java = {"Robot.java": "public class Robot { void x() { drive.stop(); } }"}
        self.assertEqual(codelines.answer(Bare, SID, PORT)["said"],
                         "Sloth Tune found no line in this robot's code that makes a digital input or reads a SPARK's limit switch.")

    def test_the_page_gets_the_lines_on_that_check_only(self):
        ev = codelines.add(diagnose.evaluate(SID), Project)
        self.assertEqual([c["short"] for c in ev["checks"] if c.get("code")], [PORT])


class LessonTest(unittest.TestCase):
    def test_the_problems_hover_text_links_the_limit_switch_lesson(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        line = next(x for x in tips.split("\n") if x.strip().startswith('"trouble.sym.switch_wrong"'))
        self.assertTrue(line.rstrip().rstrip(",").endswith('"limit_switch"]'), line[-60:])
        self.assertIn('    limit_switch: { title: "Touch and magnetic limit switches"', (WEB / "learn.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
