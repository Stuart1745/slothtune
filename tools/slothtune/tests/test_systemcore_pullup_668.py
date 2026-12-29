"""Decision 668: SystemCore's inputs pull up, as the roboRIO's do.

The lessons first taught the alpha units' pull-downs. WPILib's pages now say every Smart I/O port has a pull-up,
a switch goes between signal and ground, and an open input reads high.
"""
import json
import unittest
from pathlib import Path

from slothtune import diagnose

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
OLD = ("SystemCore pulls down", "pull-down ports", "inputs with pull-downs", "have pull-downs instead",
       "an open input reads low", "So an open input now reads low", "On SystemCore a switch goes between the signal and the power pin")


class LessonsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.learn = (WEB / "learn.js").read_text(encoding="utf-8")
        cls.built = (HERE.parent / "lessons.json").read_text(encoding="utf-8")

    def test_no_lesson_teaches_the_alpha_units_pull_downs_as_todays(self):
        for words in OLD:
            self.assertNotIn(words, self.learn, words)
            self.assertNotIn(words, self.built, f"lessons.json is stale: {words}")

    def test_the_lessons_say_both_controllers_pull_up(self):
        self.assertIn("Both robot controllers pull up.", self.learn)
        self.assertIn("A roboRIO and SystemCore both have pull-ups", self.learn)
        self.assertIn("on a roboRIO and on SystemCore alike", self.learn)
        self.assertIn("<b>Switches wire the same way.</b>", self.learn)

    def test_they_say_what_did_change_and_where_the_old_story_came_from(self):
        self.assertIn("<b>A 3.3 V power pin.</b>", self.learn)
        self.assertIn("5 V on a roboRIO, 3.3 V on SystemCore", self.learn)
        self.assertEqual(self.learn.count("alpha SystemCore units that teams tested in 2025 had pull-downs")
                         + self.learn.count("alpha units that teams tested in 2025 had pull-downs"), 2)

    def test_the_built_lessons_carry_the_same_words(self):
        for words in ("Both robot controllers pull up.", "Switches wire the same way."):
            self.assertIn(words, self.built)


class FiguresTest(unittest.TestCase):
    def read(self, name):
        return (WEB / "img" / name).read_text(encoding="utf-8")

    def test_the_pull_resistor_figure_puts_systemcore_with_the_pull_up(self):
        svg = self.read("sensor/pull-resistor.svg")
        self.assertIn(">roboRIO and SystemCore:</text>", svg)
        self.assertIn(">Some other boards:</text>", svg)
        self.assertNotIn(">inside SystemCore</text>", svg)
        self.assertNotIn("SystemCore Smart I/O:", svg)

    def test_the_systemcore_figure_draws_one_circuit_twice(self):
        svg = self.read("lesson/systemcore_2027.svg")
        self.assertEqual(svg.count(">switch to ground</text>"), 2)
        self.assertNotIn("switch to 3.3 V", svg)
        self.assertNotIn("pull-down", svg)
        self.assertEqual(svg.count('open: <tspan font-weight="700">high</tspan>'), 2)
        self.assertEqual(svg.count('closed: <tspan font-weight="700">low</tspan>'), 2)
        self.assertIn("The power pin gives 3.3 V, not 5 V", svg)

    def test_the_break_beam_figure_needs_no_added_resistor(self):
        svg = self.read("sensor/break-beam.svg")
        self.assertNotIn("add one", svg)
        self.assertIn(">both have one inside.</text>", svg)


class TroubleshootTest(unittest.TestCase):
    def test_the_switch_problem_reads_the_same_on_both(self):
        s = next(x for x in diagnose.SYMPTOMS if x["id"] == "switch_wrong")
        text = json.dumps(s)
        self.assertIn("A roboRIO and a SystemCore both pull an input up inside", text)
        self.assertNotIn("reads false)", text)
        self.assertIn("3.3 V where a roboRIO's gives 5 V", text)


if __name__ == "__main__":
    unittest.main()
