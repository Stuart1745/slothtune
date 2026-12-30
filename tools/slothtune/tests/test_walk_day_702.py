"""Decision 702: the first day back has the Troubleshoot walk on it.

Everything in the walk since 647 was tried in a browser and with the simulator, never by a student at a robot.
docs/ROBOT_DAY.md's part F is where that gets tried. Its lines name problems and buttons by the words on the
page, so a title or a button that is renamed must be renamed here too, or the list sends a student looking
for words that are no longer there."""

import os
import re
import unittest

from slothtune import diagnose, firstday

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def web(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


class WalkDay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        groups = firstday.plan()["groups"]
        cls.part = next((g for g in groups if "Troubleshoot" in g["title"]), None)
        cls.words = " ".join(r["do"] + " " + r["expect"] for r in cls.part["rows"]) if cls.part else ""

    def test_the_walk_has_its_own_part(self):
        self.assertIsNotNone(self.part, "no part of the first day back is about the Troubleshoot walk")
        self.assertIn("student", self.part["title"])
        self.assertGreaterEqual(len(self.part["rows"]), 8)
        self.assertTrue(self.part["intro"], "the part says why it is there")

    def test_it_starts_with_a_student_who_has_not_seen_it(self):
        first = self.part["rows"][0]
        self.assertIn("has not used Troubleshoot", first["do"])
        self.assertIn("Start here", first["do"])
        self.assertIn("Write down", first["expect"], "what the student asks is the thing to bring back")

    def test_every_problem_it_names_is_a_problem(self):
        titles = {s["title"] for s in diagnose.SYMPTOMS}
        named = re.findall(r'"([^"]+)"', self.words)
        self.assertGreaterEqual(len(named), 4)
        for n in named:
            self.assertIn(n, titles, f'the first day back names "{n}", which is not a problem\'s title')

    def test_the_buttons_it_names_are_on_the_page(self):
        trouble, systems = web("trouble.js"), web("systems.js")
        for words, page in (("I did the fix", trouble), ("Check the networks first", trouble),
                            ("Carry on where this was left?", trouble), ("Walk through it in Troubleshoot", systems)):
            self.assertIn(words, self.words, f'part F no longer says "{words}"')
            self.assertIn(words, page, f'the page no longer says "{words}"')

    def test_the_hand_over_it_tries_is_still_there(self):
        # "Code runs, but it won't enable", second check: its button opens another problem.
        s = next(x for x in diagnose.SYMPTOMS if x["title"] == "Code runs, but it won't enable")
        second = s["checks"][1]
        self.assertEqual((second.get("action") or {}).get("type"), "troubleshoot")
        self.assertIn("second check", self.words)

    def test_no_decision_number_reaches_the_page(self):
        for r in self.part["rows"]:
            self.assertIsNone(re.search(r"\(\d{3}", r["do"] + r["expect"]), r["do"][:40])


if __name__ == "__main__":
    unittest.main()
