"""Decision 708: the problem "The robot rocks, lifts its wheels or tips over".

The driving problems were shaking, lurching, slipping and going slow. A robot that rocks on a hard stop, lifts
its wheels or falls over had no walk: typed into Start here, "robot tips over" led to a motor that gets hot.
This one reads the code first (slower with a mechanism up, a limit on how fast the sticks change), then the
battery's place and the wheels on the floor, then stops on clear floor: stowed, changing direction, raised."""

import re
import unittest
from pathlib import Path

from slothtune import codelines, diagnose, findproblem

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "robot_tips"
LIMITED = "Speed changes are limited"
OTHER_MAKES = re.compile(r"(?i)talon|falcon|kraken|cancoder|pigeon|phoenix|ctre")

JAVA = '''package frc.robot;

public class RobotContainer {
  private final SlewRateLimiter forwardLimit = new SlewRateLimiter(3);
  // private final SlewRateLimiter old = new SlewRateLimiter(9);

  double forward() {
    return forwardLimit.calculate(-driver.getLeftY());
  }
}
'''


class Project:
    java = {"src/main/java/frc/robot/RobotContainer.java": JAVA}


class Bare:
    java = {"Robot.java": "public class Robot { void x() { drive.go(); } }"}


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]
        self.by = {c["short"]: c for c in self.s["checks"]}

    def test_it_sits_with_how_driving_feels(self):
        feel = next(e for e in diagnose.ENTRY if e[0] == "feel")
        self.assertEqual(feel[3][-2:], ["wheel_slip", SID])
        self.assertIn("the robot rocks or tips", feel[2])
        self.assertEqual(len(feel[3]), 7)          # decision 710 moved the mechanism that shakes out
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["shaky"], ["joysticks", "settings", "mechanisms"]))

    def test_the_checks_in_order(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         ["Slows down when raised", LIMITED, "Battery low and strapped", "All four wheels touch",
                          "Stops flat when stowed", "Stays flat changing direction", "Stops flat when raised"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 2, 2, 3, 3, 3])
        for c in self.s["checks"]:
            self.assertLessEqual(len(c["short"]), 32, c["short"])

    def test_nothing_is_driven_until_the_code_and_the_robot_are_looked_at(self):
        where = [c["where"] for c in self.s["checks"]]
        self.assertEqual(where, [diagnose.LAPTOP, diagnose.LAPTOP, diagnose.DISABLED, diagnose.DISABLED,
                                 diagnose.FIELD, diagnose.FIELD, diagnose.FIELD])

    def test_it_is_tried_stowed_before_it_is_tried_raised(self):
        shorts = [c["short"] for c in self.s["checks"]]
        self.assertLess(shorts.index("Stops flat when stowed"), shorts.index("Stops flat when raised"))
        self.assertIn("Start at a crawl", self.by["Stops flat when raised"]["how"])
        self.assertIn("from half speed, then from full speed", self.by["Stops flat when stowed"]["q"])

    def test_the_first_page_says_a_robot_that_tips_can_land_on_a_person(self):
        self.assertIn("can land on a person", self.s["note"])
        self.assertIn("never try to catch it", self.s["note"])
        self.assertEqual(diagnose.evaluate(SID)["note"], self.s["note"])
        self.assertTrue(self.by["Stops flat when stowed"]["how"].startswith("Clear the floor: nobody stands beside the robot. "))
        self.assertIn("clear floor", self.by["Stays flat changing direction"]["how"].lower())
        self.assertIn("Keep everyone clear of the side it would fall toward", self.by["Stops flat when raised"]["how"])

    def test_it_never_asks_for_a_longer_ramp(self):
        # A drive ramp softens a stop, but in YAGSL it also slows every correction the drive makes: the config
        # check asks for a short one. The stop is softened at the sticks, and in autos by the path.
        fix = self.by["Stops flat when stowed"]["fix"]
        self.assertIn("Lower the SlewRateLimiter's rate a step at a time", fix)
        self.assertIn("Leave the drive ramp short", fix)
        self.assertIn("(in autos, lower the path's max acceleration instead)", fix)
        self.assertIn("Deploy the code after each step.", fix)      # decision 757: the rate lives in the code
        self.assertIn("The drive ramp in physicalproperties.json is not this, and stays short.", self.by[LIMITED]["how"])
        for c in self.s["checks"]:
            self.assertIsNone(re.search(r"(?i)(longer|lengthen|raise)[^.]*ramp", c["fix"]), c["short"])
        self.assertNotIn("steering", repr(self.s).lower())     # the steering ramp is not this problem's to change

    def test_one_rate_for_both_sticks(self):
        # Driving field-relative, the sticks are the field's axes, not the robot's: either can push it the narrow way.
        fix = self.by["Stays flat changing direction"]["fix"]
        self.assertIn("on both sticks", fix)
        self.assertIn("driving field-relative, either stick can push it that way", fix)

    def test_the_numbers_it_gives_are_starting_points(self):
        self.assertIn("half speed at full height is a starting point", self.by["Slows down when raised"]["fix"])
        self.assertIn("Start at a rate of 2: stopped to full speed in half a second.", self.by[LIMITED]["fix"])

    def test_it_says_why_in_the_lesson_s_words(self):
        self.assertIn("g times half the wheelbase over the height of its center of mass",
                      self.by["Stops flat when stowed"]["if_no"])
        self.assertIn("narrower one way than the other", self.by["Stays flat changing direction"]["if_no"])

    def test_a_fix_is_steps_to_do_not_questions(self):
        # The Fix page shows each sentence of a fix as one numbered step.
        for c in self.s["checks"]:
            self.assertNotIn("?", c["fix"], c["short"])
            self.assertLessEqual(len(re.findall(r"[.!](?:\s|$)", c["fix"])), 3, c["short"])

    def test_a_robot_with_nothing_that_raises_still_has_an_answer(self):
        self.assertIn("(Nothing that raises or reaches: yes.)", self.by["Slows down when raised"]["q"])
        self.assertIn("(Nothing that raises: yes.)", self.by["Stops flat when raised"]["q"])

    def test_the_driving_tests_open_the_live_view(self):
        self.assertEqual(self.by["Stops flat when stowed"]["action"]["tab"], "live")
        self.assertEqual(self.by["Stays flat changing direction"]["action"]["tab"], "live")
        js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.assertIn('live: "Live"', js)
        live = (WEB / "live.js").read_text(encoding="utf-8")
        self.assertIn('["pitch", "Pitch", "tilt"], ["roll", "Roll", "tilt"]', live)

    def test_rev_only(self):
        self.assertIsNone(OTHER_MAKES.search(repr(self.s)))

    def test_its_tip_opens_the_lesson_on_why_robots_tip(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('  "trouble.sym.robot_tips": ["Checks that the code slows the drive with a mechanism up ', tips)
        self.assertIn('Test slowly, with nobody beside it.", "phys_tipping"],', tips)
        self.assertIn('    phys_tipping: { title: "Stability: why robots tip over"', (WEB / "learn.js").read_text(encoding="utf-8"))

    def test_the_problems_close_to_it(self):
        self.assertEqual(self.s["near"], ["jerky", "wheel_slip", "twitchy", "mechanism_sags"])
        for sid in self.s["near"]:
            self.assertIn(sid, diagnose.BY_ID)


class CodeLines(unittest.TestCase):
    def lines(self, short, project=Project):
        got = codelines.answer(project, SID, short)
        return got, [r["line"] for r in got["rows"]]

    def test_the_limit_shows_where_the_sticks_are_limited(self):
        got, at = self.lines(LIMITED)
        self.assertEqual(at, [4])                 # line 5 was turned off: never shown as one that runs
        self.assertIsNone(got["said"])

    def test_no_line_is_said_plainly(self):
        got, at = self.lines(LIMITED, Bare)
        self.assertEqual(at, [])
        self.assertEqual(got["said"], "Sloth Tune found no line in this robot's code that limits how fast a stick's value can change.")

    def test_only_that_check_asks_the_code(self):
        asked = [c["short"] for c in diagnose.BY_ID[SID]["checks"] if codelines.answer(Project, SID, c["short"])]
        self.assertEqual(asked, [LIMITED])


class TypedWords(unittest.TestCase):
    FIRST = ["robot tips over", "robot fell over", "robot rocks when it stops", "robot wheelies", "tippy",
             "top heavy", "falls over", "leans in turns"]

    def test_the_words_put_it_first(self):
        wrong = [(q, findproblem.find(q)[:3]) for q in self.FIRST if findproblem.find(q)[:1] != [SID]]
        self.assertEqual(wrong, [])

    def test_a_mechanism_that_falls_is_still_the_one_that_sags(self):
        for q in ("arm falls", "elevator falls down", "climber slips down", "arm won't stay up"):
            self.assertEqual(findproblem.find(q)[:1], ["mechanism_sags"], q)
        self.assertEqual(findproblem.find("wheels slipping")[:1], ["wheel_slip"])


if __name__ == "__main__":
    unittest.main()
