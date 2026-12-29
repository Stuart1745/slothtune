"""Decision 670: the SystemCore lesson's other facts, read against WPILib's 2027 pages.

Its last paragraph still told the team to rewire every limit switch (the alpha units' pull-downs, decision 668).
And WPILib 2027 has no Servo class, because SystemCore's ports can't give a servo the power it draws."""

import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"


class LessonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.learn = (WEB / "learn.js").read_text(encoding="utf-8")
        cls.built = (HERE.parent / "lessons.json").read_text(encoding="utf-8")

    def test_nothing_tells_the_team_to_rewire_its_switches(self):
        for text in (self.learn, self.built):
            self.assertNotIn("is rewired and checked again", text)
            self.assertIn("every sensor on an input is checked to run from 3.3 V", text)

    def test_the_systemcore_lesson_says_servos_need_a_hub(self):
        for text in (self.learn, self.built):
            self.assertIn("Its Servo class is gone too", text)
            self.assertIn("REV's Servo Hub on the CAN bus: up to six servos, 15 A between them.", text)

    def test_the_servo_lesson_says_its_code_is_2026(self):
        line = next(x for x in self.learn.split("\n") if "<b>In WPILib:</b> <code>new Servo(1)</code>" in x)
        self.assertIn("That is 2026. WPILib 2027 has no Servo class", line)
        self.assertIn("see Moving to SystemCore in 2027", line)
        self.assertIn('systemcore_2027: { title: "Moving to SystemCore in 2027"', self.learn)

    def test_what_is_gone_still_matches_the_removed_features_page(self):
        self.assertIn("has no relays, analog outputs, counters, interrupts or analog gyros.", self.learn)
        self.assertIn("removed-features.html", self.learn)


if __name__ == "__main__":
    unittest.main()
