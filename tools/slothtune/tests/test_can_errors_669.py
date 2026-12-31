"""Decision 669: the problem "Controllers drop off the CAN bus, or it shows CAN errors".

The CAN checks sat inside other problems (a dead motor, nothing moves, cuts out), so a student who sees CAN
errors had no problem named for what they see. This one follows the chain from the roboRIO to its far end,
one step to a check, and its buttons open the tools the Wiring tab already has."""

import json
import unittest
from pathlib import Path

from slothtune import codelines, diagnose

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "can_errors"
IDS = "Each device its own ID"
HEARD = "Every controller heard"
LOG = "No drops in the match log"

JAVA = '''package frc.robot;

public class Lift extends SubsystemBase {
  private final SparkMax left = new SparkMax(21, MotorType.kBrushless);
  private final SparkFlex right =
      new SparkFlex(22, MotorType.kBrushless);
  // private final SparkMax spare = new SparkMax(30, MotorType.kBrushless);

  public void up() {
    left.set(0.3);
  }
}
'''


class Project:
    java = {"src/main/java/frc/robot/Lift.java": JAVA}


def named(ev, short):
    return next(c for c in ev["checks"] if c["short"] == short)


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]

    def test_it_sits_with_what_works_then_cuts_out(self):
        cuts = next(e for e in diagnose.ENTRY if e[0] == "cuts")
        self.assertEqual(cuts[3], ["cuts_out", "hit_wall", "comms_drops", SID])
        self.assertIn("drops controllers off the CAN bus", cuts[2])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["connect", "power"], ["can", "power"]))

    def test_the_checks_follow_the_chain(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         ["Every controller has power", HEARD, IDS, "CAN reads 60 ohms, robot off", "CAN plugs latched",
                          "Wiggle test finds no blink", "Bus error counts at zero", LOG, "CAN bus under 70%"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 1, 2, 2, 2, 3, 3, 3])
        # Nothing has to move: seven checks with the robot disabled or off, two read from a log at the laptop.
        self.assertEqual([c["where"] for c in self.s["checks"]], [diagnose.DISABLED] * 7 + [diagnose.LAPTOP] * 2)
        self.assertIn("first silent controller", self.s["note"])

    def test_its_buttons_open_tools_the_wiring_tab_has(self):
        wiring = (WEB / "wiring.js").read_text(encoding="utf-8")
        for short, panel, name in (("CAN reads 60 ohms, robot off", "w-ohms-panel", "Termination check"),
                                   ("Wiggle test finds no blink", "w-wiggle", "Wiggle test")):
            act = named(self.s, short)["action"]
            self.assertEqual((act["type"], act["tab"], act["panel"], act["name"]), ("tab", "wiring", panel, name))
            self.assertIn(f'<div class="panel" id="{panel}">', wiring)
            self.assertIn(f">{name}</span></h3>", wiring)
        for short in (HEARD, "Bus error counts at zero"):
            act = named(self.s, short)["action"]
            self.assertEqual((act["type"], act["tab"], act.get("panel")), ("tab", "wiring", None))
        self.assertIn(">Where to look</h3>", wiring)
        for short in (LOG, "CAN bus under 70%"):
            self.assertEqual(named(self.s, short)["action"], diagnose.NETCHECK)

    def test_it_is_rev_only_and_names_the_light_as_rev_does(self):
        text = json.dumps(self.s).lower()
        for word in ("ctre", "talon", "falcon", "kraken", "pigeon", "cancoder", "phoenix"):
            self.assertNotIn(word, text)
        self.assertIn("blinks orange and yellow", self.s["looks_like"])
        heard = named(diagnose.BY_ID["nothing_moves"], "Every SPARK on CAN")["how"]
        self.assertIn("blinking orange and yellow, slowly, is a CAN fault", heard)
        self.assertIn('row(L("orange/yellow", "slow"), "CAN fault', (WEB / "blinks.js").read_text(encoding="utf-8"))


class EvidenceTest(unittest.TestCase):
    def test_nothing_known_answers_nothing(self):
        ev = diagnose.evaluate(SID)
        self.assertIsNone(ev["first_failing"])
        self.assertFalse([c for c in ev["checks"] if c.get("auto_answer") or c.get("suggest")])

    def test_a_module_off_the_bus_answers_the_chain_check(self):
        ev = diagnose.evaluate(SID, monitor_flags=[{"rule": "module_off_can", "module": "frontleft"}])
        self.assertEqual(ev["checks"][ev["first_failing"]]["short"], HEARD)
        self.assertEqual(named(ev, HEARD)["auto_answer"], "no")

    def test_a_drop_in_the_log_speaks_to_the_log_check_only(self):
        net = {"checks": [{"id": "dslog-can-gone", "level": "warn", "title": "The lift's SPARK dropped off the CAN bus 3 times"}]}
        ev = diagnose.evaluate(SID, net=net)
        said = [c["short"] for c in ev["checks"] if c.get("auto_answer") or c.get("suggest")]
        self.assertEqual(said, [LOG])
        self.assertEqual(named(ev, LOG)["suggest"], "no")
        self.assertIn("dropped off the CAN bus 3 times", " ".join(named(ev, LOG)["evidence"]))

    def test_an_id_named_twice_in_the_code_answers_the_id_check(self):
        ev = diagnose.evaluate(SID, lint_findings=[{"id": "can_duplicate", "title": "CAN ID 5 is used twice"}])
        self.assertEqual(named(ev, IDS)["auto_answer"], "no")


class CodeTest(unittest.TestCase):
    def test_where_the_code_makes_each_spark_one_line_each(self):
        got = codelines.answer(Project, SID, IDS)
        self.assertTrue(got["brief"])
        # A statement split over two lines is listed at the line that names the ID.
        self.assertEqual([r["line"] for r in got["rows"]], [4, 6])
        self.assertEqual(got["rows"][1]["code"], "new SparkFlex(22, MotorType.kBrushless);")
        self.assertEqual(got["rows"][0]["code"], "private final SparkMax left = new SparkMax(21, MotorType.kBrushless);")
        self.assertIsNone(got["said"])

    def test_code_with_none_says_so(self):
        class Bare:
            java = {"Robot.java": "public class Robot { void x() { drive.stop(); } }"}
        self.assertEqual(codelines.answer(Bare, SID, IDS)["said"],
                         "Sloth Tune found no line in this robot's code that makes a SPARK MAX or a SPARK Flex.")

    def test_the_page_gets_the_lines_on_that_check_only(self):
        ev = codelines.add(diagnose.evaluate(SID), Project)
        self.assertEqual([c["short"] for c in ev["checks"] if c.get("code")], [IDS])


class LessonTest(unittest.TestCase):
    def test_the_problems_hover_text_links_the_can_bus_lesson(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        line = next(x for x in tips.split("\n") if x.strip().startswith('"trouble.sym.can_errors"'))
        self.assertTrue(line.rstrip().rstrip(",").endswith('"can_bus"]'), line[-60:])
        self.assertIn('    can_bus: { title: "The CAN bus"', (WEB / "learn.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
