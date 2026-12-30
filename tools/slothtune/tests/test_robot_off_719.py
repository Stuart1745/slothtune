"""Decision 719: a check that asks for the robot off says "Robot off" where the page names its place.

Over each check the page names where the robot must be: at the laptop, disabled, on blocks, on the floor.
Twenty-two checks ask for more than disabled ("Robot off, is every Powerpole pair slid together flush"),
and the page said "Robot disabled" over them. Disabled, the robot still has power: hands go into wiring and
gears on those checks. Three of them sat between two robot-off checks and did not say it: with the chip they
would have read off, disabled, off."""

import re
import unittest
from pathlib import Path

from slothtune import diagnose as D

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")
SAYS = re.compile(r"\b[Rr]obot off\b")


def checks():
    return [(s["id"], c) for s in D.SYMPTOMS for c in s["checks"]]


class Marked(unittest.TestCase):
    def test_every_check_that_asks_for_the_robot_off_is_marked(self):
        asked = [(sid, c["short"]) for sid, c in checks() if SAYS.search(c["q"] + " " + c["how"])]
        marked = [(sid, c["short"]) for sid, c in checks() if c.get("off")]
        self.assertEqual(marked, asked)
        self.assertGreaterEqual(len(marked), 22)

    def test_no_still_check_between_two_robot_off_checks_reads_disabled(self):
        # Off, disabled, off: a student would switch the robot on for the middle one, and off again.
        for s in D.SYMPTOMS:
            offs = [i for i, c in enumerate(s["checks"]) if c.get("off")]
            for i in range(offs[0], offs[-1]) if offs else ():
                c = s["checks"][i]
                if c["where"] == D.DISABLED:
                    self.assertIs(c.get("off"), True, (s["id"], c["short"]))

    def test_only_a_check_done_at_the_robot_with_nothing_moving(self):
        for sid, c in checks():
            if c.get("off"):
                self.assertEqual(c["where"], D.DISABLED, (sid, c["short"]))
                self.assertIs(c["off"], True)

    def test_a_fix_that_says_robot_off_does_not_mark_the_check(self):
        # A fix has steps with the robot on and steps with it off: each step says which.
        only_fix = [c for _sid, c in checks() if SAYS.search(c["fix"]) and not SAYS.search(c["q"] + " " + c["how"])]
        self.assertTrue(only_fix)
        for c in only_fix:
            self.assertNotIn("off", c, c["short"])

    def test_the_page_gets_it(self):
        ev = D.evaluate("cuts_out")
        got = {c["short"]: c.get("off") for c in ev["checks"]}
        self.assertIs(got["Powerpoles clicked and flush"], True)
        self.assertIsNone(got["Battery 12.5 V at rest"])

    def test_the_noise_problem_asks_for_it_where_hands_go_in(self):
        got = [c["short"] for c in D.BY_ID["new_noise"]["checks"] if c.get("off")]
        self.assertEqual(got, ["Nothing loose near it", "Turns smoothly by hand", "Gears greased, teeth whole", "Chains and belts tight, in line",
                               "Nothing slips on its shaft", "Nothing rubs as it turns"])


class Page(unittest.TestCase):
    def test_the_chip_says_robot_off(self):
        self.assertIn('<span class="chip" data-tip="trouble.where" data-quiet>${esc(k.off ? "Robot off" : whereWord(k.where))}</span>', JS)

    def test_the_tip_says_what_off_means(self):
        self.assertIn('"Checks with the robot off or disabled come first, because nothing can move. Off means its main breaker is off: '
                      'disabled, it still has power.", "environment"],', TIPS)


if __name__ == "__main__":
    unittest.main()
