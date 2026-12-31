"""Decision 726: the first line under "How to check" is never only where the robot is.

The page prints a how-to's first sentence on a line of its own, larger than the rest: the thing to do
first. Six how-tos began with a sentence that only set the scene ("Robot off.", "On the floor, slowly.",
"Clear floor, nobody beside the robot."), so that line gave the student nothing to do. Where the robot must
be now rides on the step it belongs to ("Robot off: look at every CAN joint along the chain."). One fix
began the same way, as a numbered step of its own: it now says "Turn the robot off."."""

import re
import unittest

from slothtune import diagnose as D
from slothtune.tests.test_fix_steps_724 import steps
from slothtune.tests.test_how_first_723 import DO, WHERE, first

# Words that are something to do, as they are written inside a sentence.
ACT = {w.lower() for w in DO} | {"put", "draw", "speed"}


def checks():
    return [(s["id"], c) for s in D.SYMPTOMS for c in s["checks"]]


class FirstLine(unittest.TestCase):
    def test_a_first_line_that_begins_with_where_also_says_what_to_do(self):
        bad = []
        for sid, c in checks():
            line = steps(c["how"])[0]
            if first(c["how"]) in WHERE and not set(re.findall(r"[a-z]+", line.lower())) & ACT:
                bad.append((sid, c["short"], line))
        self.assertEqual(bad, [])

    def test_where_the_robot_must_be_is_followed_by_a_colon_and_the_step(self):
        # "Robot off: look at ...", never "Robot off. Look at ..." and never a run of commas.
        for sid, c in checks():
            line = steps(c["how"])[0]
            if first(c["how"]) == "Robot":
                self.assertRegex(line, r"^Robot (off|disabled|on blocks)[^:.]*: [a-z]", (sid, c["short"]))
            self.assertNotIn(line, ("Robot off.", "Robot disabled.", "On blocks.", "On the floor, slowly."), (sid, c["short"]))

    def test_some_still_begin_with_where_the_robot_must_be(self):
        # The rule is not "never say where": a check done with the robot off says so before anything else.
        led = [first(c["how"]) for _sid, c in checks() if first(c["how"]) in WHERE]
        self.assertGreaterEqual(len(led), 20)
        self.assertGreaterEqual(led.count("Robot"), 12)

    def test_no_fix_step_is_only_a_state(self):
        for sid, c in checks():
            for step in steps(c["fix"]):
                self.assertNotRegex(step, r"^Robot (off|disabled|on blocks)\.$", (sid, c["short"]))


class Samples(unittest.TestCase):
    def how(self, sid, short):
        return next(c["how"] for c in D.BY_ID[sid]["checks"] if c["short"] == short)

    def line(self, sid, short):
        return steps(self.how(sid, short))[0]

    def test_robot_off_rides_on_its_step(self):
        self.assertEqual(self.line("new_noise", "Gears greased, teeth whole"),
                         "Robot off: look at the open gears, and at a swerve module's bevel gears.")
        self.assertEqual(self.line("new_noise", "Chains and belts tight, in line"),
                         "Robot off: press the middle of each run with a finger.")
        self.assertEqual(self.how("hit_wall", "CAN plugs latched"),
                         "Robot off: look at every CAN joint along the chain. A gentle tug mustn't move one.")

    def test_what_right_looks_like_follows_as_its_own_line(self):
        self.assertEqual(steps(self.how("new_noise", "Chains and belts tight, in line"))[1],
                         "It gives a little and does not hang slack.")
        self.assertEqual(steps(self.how("new_noise", "Gears greased, teeth whole"))[1],
                         "They should show a film of grease, no metal dust, and no chipped or pointed teeth.")

    def test_on_the_floor_became_a_step(self):
        # Decision 745 put a step before it: away from the driver is x going up on Blue only.
        self.assertEqual(self.line("robot_wrong_direction", "Stick forward drives away"),
                         "Set the Driver Station to a Blue station (Team Station): on Red, away from you is x going down.")
        self.assertIn(" Drive slowly on the floor, field-relative, with the robot facing away from the driver station. ",
                      self.how("robot_wrong_direction", "Stick forward drives away"))
        self.assertEqual(self.how("robot_wrong_direction", "Stick left turns CCW"),
                         "Push the stick slowly, with the robot on the floor. Watch the heading in the Live view.")
        self.assertEqual(self.line("robot_tips", "Stops flat when stowed"), "Clear the floor: nobody stands beside the robot.")

    def test_the_fix_says_turn_it_off(self):
        fix = next(c["fix"] for c in D.BY_ID["can_errors"]["checks"] if c["fix"].startswith("Turn the robot off. "))
        self.assertEqual(steps(fix)[0], "Turn the robot off.")
        self.assertLessEqual(len(steps(fix)), 4)

    def test_the_robot_off_marks_are_where_they_were(self):
        # Decision 719 marks a check by the words "robot off": "Robot off:" still carries them.
        self.assertEqual(sum(1 for _sid, c in checks() if c.get("off")), 23)     # decision 742: a motor's leads unplugged
        for short in ("Gears greased, teeth whole", "Chains and belts tight, in line"):
            self.assertTrue(next(c for c in D.BY_ID["new_noise"]["checks"] if c["short"] == short).get("off"))
        self.assertTrue(next(c for c in D.BY_ID["hit_wall"]["checks"] if c["short"] == "CAN plugs latched").get("off"))


if __name__ == "__main__":
    unittest.main()
