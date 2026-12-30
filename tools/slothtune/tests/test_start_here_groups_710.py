"""Decision 710: Start here's nine choices, regrouped.

A mechanism's problems were split by kind of trouble: three under "One part doesn't work, or is weak" and one
under "Shaky, sluggish or slipping", and a fifth (shots that vary) had no choice with room for it. They are one
choice now, named for the part. To stay at nine, "Won't connect" and "Connects, but won't run" are one choice,
its six problems in the order a robot comes up."""

import unittest
from pathlib import Path

from slothtune import diagnose

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
DOCS = HERE.parents[2] / "docs"
ENTRY = {key: (label, looks, ids) for key, label, looks, ids in diagnose.ENTRY}


class TheNineChoices(unittest.TestCase):
    def test_there_are_still_nine_in_this_order(self):
        self.assertEqual([e[0] for e in diagnose.ENTRY],
                         ["connect", "one", "mech", "wrong", "drift", "feel", "autos", "sensors", "cuts"])

    def test_the_second_row_is_the_driving(self):
        # Three to a row on the page: the middle row is the three choices about how it drives.
        self.assertEqual([e[0] for e in diagnose.ENTRY][3:6], ["wrong", "drift", "feel"])

    def test_no_choice_holds_more_than_eight_problems(self):
        # Eight is what fits a 1536x740 window in two columns.
        self.assertLessEqual(max(len(ids) for _l, _d, ids in ENTRY.values()), 8)

    def test_every_problem_is_under_exactly_one_choice(self):
        seen = [sid for _l, _d, ids in ENTRY.values() for sid in ids]
        self.assertEqual(sorted(seen), sorted(diagnose.BY_ID))


class TheMechanismChoice(unittest.TestCase):
    def test_it_holds_every_mechanism_problem(self):
        label, looks, ids = ENTRY["mech"]
        self.assertEqual(label, "An arm, elevator, shooter or intake acts up")
        self.assertEqual(ids, ["mechanism_off", "mechanism_sags", "mechanism_shaky", "intake_jams", "shots_vary"])
        for word in ("stops short", "sags or drops", "shakes or overshoots", "an intake jams", "shots land"):
            self.assertIn(word, looks)

    def test_no_mechanism_problem_is_left_anywhere_else(self):
        for key, (_label, _looks, ids) in ENTRY.items():
            if key != "mech":
                self.assertEqual([i for i in ids if i.startswith("mechanism_") or i in ("intake_jams", "shots_vary")], [], key)

    def test_the_choices_it_came_out_of_no_longer_speak_of_it(self):
        self.assertNotIn("mechanism", ENTRY["one"][1])
        self.assertNotIn("mechanism", ENTRY["feel"][1])
        # Decision 716 added the problem for a new noise to this choice.
        self.assertEqual(ENTRY["one"][2], ["motor_dead", "pod_not_moving", "button_wrong", "motor_hot", "new_noise", "leds_dark"])
        self.assertEqual(ENTRY["feel"][2][0], "pod_oscillates")

    def test_it_has_an_icon_and_the_old_choice_has_none(self):
        js = (WEB / "trouble.js").read_text(encoding="utf-8")
        icons = js[js.index("const BRANCH_ICON"):js.index("const iconOf")]
        self.assertIn('mech: "mechanisms"', icons)
        self.assertIn('one: "drive"', icons)
        self.assertNotIn("start:", icons)


class TheBringUpChoice(unittest.TestCase):
    IDS = ["no_comms", "after_event", "wont_deploy", "no_robot_code", "wont_enable", "nothing_moves"]

    def test_it_is_one_choice_in_the_order_a_robot_comes_up(self):
        label, looks, ids = ENTRY["connect"]
        self.assertEqual(label, "Won't connect, or won't start")
        self.assertEqual(ids, self.IDS)
        self.assertNotIn("start", ENTRY)
        for word in ("Communications light (2027: Robot Ping) is red", "the code won't deploy", "Robot Code stays red",
                     "Enable does nothing", "nothing moves"):
            self.assertIn(word, looks)

    def test_each_names_the_steps_beside_it_not_all_five(self):
        # Without a list of its own a problem shows the rest of its choice: five links on a first page.
        near = {sid: diagnose.BY_ID[sid]["near"] for sid in self.IDS}
        self.assertEqual(near, {
            "no_comms": ["after_event", "no_robot_code", "comms_drops"],
            "after_event": ["no_comms", "comms_drops"],
            "wont_deploy": ["no_robot_code", "wont_enable", "no_comms"],
            "no_robot_code": ["wont_deploy", "wont_enable", "no_comms"],
            "wont_enable": ["no_robot_code", "nothing_moves", "wont_deploy"],
            "nothing_moves": ["wont_enable", "no_robot_code", "motor_dead"]})
        for sid, ids in near.items():
            self.assertNotIn(sid, ids)
            self.assertLessEqual(len(ids), 3)
            for other in ids:
                self.assertIn(other, diagnose.BY_ID)
            self.assertEqual(diagnose.evaluate(sid)["near"], ids)

    def test_the_docs_name_the_choice_as_the_page_does(self):
        for name in ("SWERVE_TUNING_GUIDE.md", "NETWORK_CHECK.md"):
            text = " ".join((DOCS / name).read_text(encoding="utf-8").split())
            self.assertIn("**Won't connect, or won't start** choice", text, name)
            self.assertNotIn("Connects, but won't run", text, name)


class ThePage(unittest.TestCase):
    def test_the_first_question_still_calls_them_nine(self):
        js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.assertIn("clear the box for the nine choices", js)
        self.assertEqual(len(diagnose.ENTRY), 9)

    def test_a_problem_with_no_list_shows_the_rest_of_its_choice(self):
        js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.assertIn("Array.isArray(c.near) ? c.near : (entry.find(b => b.symptoms.includes(c.id))", js)


if __name__ == "__main__":
    unittest.main()
