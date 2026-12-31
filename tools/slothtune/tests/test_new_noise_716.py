"""Decision 716: the problem "A new noise: grinding, clicking, squealing or rattling".

A noise is often the first thing a student notices, and no problem asked about one. Typed into Start here,
"chain skipping" found the auto that skips a step, "gearbox grinding" found the gear ratio, and "squeaking"
found nothing. This one looks and feels first, robot off: what is loose, a turn by hand, the gears, chains
and belts, what slips on its shaft, what rubs. Then it listens on blocks, and last under load on the floor."""

import re
import unittest
from pathlib import Path

from slothtune import diagnose, findproblem

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "new_noise"
OTHER_MAKES = re.compile(r"(?i)talon|falcon|kraken|cancoder|pigeon|phoenix|ctre")
HELD = "Quiet while it holds still"


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]
        self.by = {c["short"]: c for c in self.s["checks"]}

    def test_it_sits_under_one_part(self):
        key, label, looks, ids = next(e for e in diagnose.ENTRY if e[0] == "one")
        self.assertEqual(label, "One part doesn't work, is weak, or is noisy")
        self.assertIn("or makes a new noise", looks)
        # A fourth line on one card made the first question scroll inside by finger on the small screen.
        for other, _label, text, _ids in diagnose.ENTRY:
            self.assertLessEqual(len(text), 136, f"{other}: three lines on its card of the first question")
        self.assertEqual(ids, ["motor_dead", "pod_not_moving", "button_wrong", "motor_hot", SID, "leds_dark"])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID], (["shaky", "weak"], ["drive", "steer", "mechanisms"]))

    def test_no_first_choice_holds_more_than_eight_problems(self):
        for key, _label, _looks, ids in diagnose.ENTRY:
            self.assertLessEqual(len(ids), 8, key)

    def test_the_checks_in_order(self):
        self.assertEqual([c["short"] for c in self.s["checks"]],
                         ["Nothing loose near it", "Turns smoothly by hand", "Gears greased, teeth whole",
                          "Chains and belts tight, in line", "Nothing slips on its shaft", "Nothing rubs as it turns",
                          "Sounds like its twins", HELD, "Quiet when it pushes hard"])
        self.assertEqual([c["tier"] for c in self.s["checks"]], [2, 2, 2, 2, 2, 2, 2, 3, 3])

    def test_it_looks_and_feels_before_anything_runs(self):
        where = [c["where"] for c in self.s["checks"]]
        self.assertEqual(where[:6], [diagnose.DISABLED] * 6)
        self.assertEqual(where[6:], [diagnose.BLOCKS, diagnose.BLOCKS, diagnose.FIELD])
        for c in self.s["checks"][:2]:
            self.assertTrue(c["q"].startswith("Robot off: "), c["short"])

    def test_the_first_page_says_eyes_and_ears_not_fingers(self):
        self.assertIn("Find a noise with your eyes and ears, not your fingers.", self.s["note"])
        self.assertIn("Nobody touches a gear, chain, belt or wheel while the robot is enabled.", self.s["note"])
        self.assertEqual(diagnose.evaluate(SID)["note"], self.s["note"])

    def test_a_buzz_while_it_holds_still_is_the_shaking_problem(self):
        self.assertIn("A buzz while it holds still is the shaking problem, not this one.", self.s["looks_like"])
        self.assertEqual(self.s["near"][:2], ["pod_oscillates", "mechanism_shaky"])
        held = self.by[HELD]
        self.assertEqual(held["action"], {"type": "troubleshoot", "symptom": "pod_oscillates"})
        self.assertIn("its gains, not a broken part", held["if_no"])
        self.assertIn('"' + diagnose.BY_ID["mechanism_shaky"]["title"] + '"', held["fix"], "the other problem by its own title")

    def test_a_click_only_under_load_is_teeth_skipping(self):
        self.assertTrue(self.by["Quiet when it pushes hard"]["if_no"].startswith("Teeth skip under load"))
        self.assertTrue(self.by["Quiet when it pushes hard"]["fix"].startswith("Robot off: tension the chain or belt again."))
        self.assertIn("jumps teeth when the motor pushes hard", self.by["Chains and belts tight, in line"]["if_no"])

    def test_the_grease_is_the_makers_not_a_guess(self):
        self.assertIn("the grease the gearbox's maker names", self.by["Gears greased, teeth whole"]["fix"])

    def test_the_odd_one_out_is_found_by_swapping(self):
        self.assertIn("the noise follows the bad part", self.by["Sounds like its twins"]["fix"])

    def test_a_fix_is_steps_to_do_not_questions(self):
        for c in self.s["checks"]:
            self.assertNotIn("?", c["fix"], c["short"])
            self.assertLessEqual(len(re.findall(r"[.!](?:\s|$)", c["fix"])), 3, c["short"])
            self.assertEqual(c["q"].count("?"), 1, c["short"])
            self.assertNotIn("?", c["how"], c["short"])

    def test_the_slipping_hub_has_its_drawing(self):
        fig = self.by["Nothing slips on its shaft"]["figure"]
        self.assertEqual(fig["src"], "img/ts/paint-pen.svg")
        self.assertTrue((WEB / fig["src"]).is_file())

    def test_rev_only(self):
        self.assertIsNone(OTHER_MAKES.search(repr(self.s)))

    def test_the_problems_close_to_it(self):
        self.assertEqual(self.s["near"], ["pod_oscillates", "mechanism_shaky", "motor_dead", "motor_hot", "wheel_slip"])
        for sid in self.s["near"]:
            self.assertIn(sid, diagnose.BY_ID)

    def test_its_tip_opens_the_lesson_on_slack_in_the_gears(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('  "trouble.sym.new_noise": ["Checks for loose parts, a turn by hand, the gears, chains and belts, ', tips)
        self.assertIn('Eyes and ears, never fingers, while it is enabled.", "backlash"],', tips)
        self.assertIn('    backlash: { title: "Backlash: the slack in the gears"', (WEB / "learn.js").read_text(encoding="utf-8"))


class Found(unittest.TestCase):
    def first(self, words):
        return (findproblem.find(words) or [None])[0]

    def test_the_words_for_a_noise_find_it_first(self):
        for words in ("chain skipping", "gearbox grinding", "clicking noise", "squeaking", "it rattles", "loud noise from the wheel",
                      "popping sound when it drives", "the elevator makes a grinding noise", "squealing", "knocking"):
            self.assertEqual(self.first(words), SID, words)

    def test_the_problems_it_took_words_from_are_still_found_by_their_own(self):
        for words, sid in (("the auto skips a step", "auto_skips_step"), ("a module seems geared differently", "gear_ratio"),
                           ("module shakes", "pod_oscillates"), ("arm shakes", "mechanism_shaky"), ("motor is hot", "motor_hot"),
                           ("motor does nothing", "motor_dead"), ("wheels spin when accelerating", "wheel_slip")):
            self.assertEqual(self.first(words), sid, words)

    def test_it_is_found_by_its_own_title(self):
        self.assertEqual(self.first(diagnose.BY_ID[SID]["title"]), SID)


if __name__ == "__main__":
    unittest.main()
