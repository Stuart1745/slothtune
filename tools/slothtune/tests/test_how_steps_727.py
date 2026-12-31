"""Decision 727: a check that takes several actions numbers them, like a fix.

The Fix page prints a fix of more than one sentence as numbered steps. The Test page printed "How to check" as
lines, the first larger and the rest smaller, whether a line was the next thing to do or what the last thing
shows. In 48 checks a second or third thing to do read like a note under the first. Those checks now print
"How to check, one step at a time", each thing to do numbered and what a step shows on the smaller line under
it. A check with one thing to do prints as before."""

import unittest
from pathlib import Path

from slothtune import diagnose as D
from slothtune.tests.test_trouble_walk_647 import split_all

WEB = Path(__file__).resolve().parents[1] / "web"

# Every check the page numbers, and which of its lines are steps (S) and which say what a step shows (n).
# A reworded how-to that changes this list is read again before the list is changed.
NUMBERED = {
    "pod_wrong_direction": {"Steering test moves that module": "SS"},
    "robot_wrong_direction": {"Wheels count up rolled forward": "SS", "Wheels straight read 0\u00b0": "SS",
                              "Stick forward drives away": "SSS", "Stick left turns CCW": "SS", "Spin test agrees": "SS"},
    "drives_sideways": {"Spins in place on the floor": "SS"},
    "field_relative_wrong": {"Spin test agrees": "SS"},
    "wont_drive_straight": {"Wheels straight read 0\u00b0": "SS"},
    "skew_when_rotating": {"Angular velocity compensation": "SSn"},
    "robot_slow": {"Wheels reach the speed told": "SSn"},
    "auto_inaccurate": {"Set down where the auto starts": "SS", "Odometry runs the right way": "SSn"},      # decision 745: on Blue
    "robot_tips": {"All four wheels touch": "SS", "Stops flat when stowed": "SSSn", "Stops flat when raised": "SSS"},
    "jerky": {"Wheels turn freely by hand": "SS"},
    "new_noise": {"Turns smoothly by hand": "SS", "Chains and belts tight, in line": "SnS", "Nothing slips on its shaft": "SSn",
                  "Nothing rubs as it turns": "SS", "Sounds like its twins": "SS", "Quiet while it holds still": "SSS",
                  "Quiet when it pushes hard": "SSS"},
    "mechanism_shaky": {"Gains tuned in today's units": "SS", "Encoder tight on its shaft": "SS"},
    "mechanism_sags": {"Nothing slips under its weight": "SSn", "Counterbalance springs whole": "SS",
                       "Reads its stop after ten moves": "SS"},
    "intake_jams": {"Current limit fits its motor": "SS", "Rollers turn freely by hand": "SSn", "Belts and bands whole": "SSn",
                    "Grips a piece pushed in by hand": "SnS", "Every roller pulls inward": "SS",
                    "Keeps turning with a piece in": "SS", "Sensor sees the piece": "SS"},
    "shots_vary": {"Wheels grip and run true": "SS", "Same squeeze every shot": "SS", "Test pieces are alike": "SS",
                   "Pieces wait at one spot": "SS", "Shoots from where it was tuned": "SSS"},
    "nothing_moves": {"CAN reads 60 ohms, robot off": "SS"},
    "button_wrong": {"Controller on the code's port": "SS"},
    "cuts_out": {"SB50 latched, lugs tight": "SS", "Push-button terminals held": "SS"},      # decision 742: the lugs
    "hit_wall": {"SB50 latched, lugs tight": "SS"},
    "can_errors": {"Every controller heard": "SSn", "CAN reads 60 ohms, robot off": "SSn"},
    "gyro": {"Spin test agrees": "SS"},
    "switch_wrong": {"Reading changes by hand": "SSn"},
    "camera": {"Mounted solid, place measured": "SS"},
}


def checks():
    return [(s["id"], c) for s in D.SYMPTOMS for c in s["checks"]]


def pattern(flags):
    return "".join("S" if x else "n" for x in flags)


class Data(unittest.TestCase):
    def test_the_checks_that_are_numbered_are_the_ones_read_and_listed(self):
        got = {}
        for sid, c in checks():
            if c.get("how_do"):
                got.setdefault(sid, {})[c["short"]] = pattern(c["how_do"])
        self.assertEqual(got, NUMBERED)
        self.assertEqual(sum(len(v) for v in NUMBERED.values()), 51)

    def test_a_check_is_numbered_only_when_it_has_more_than_one_thing_to_do(self):
        for sid, c in checks():
            flags = D.how_do(c["how"])
            self.assertTrue(flags[0], (sid, c["short"]))
            self.assertEqual(len(flags), len(D.sentences(c["how"])), (sid, c["short"]))
            self.assertEqual(c.get("how_do"), flags if sum(flags) > 1 else None, (sid, c["short"]))

    def test_the_split_is_the_pages_own(self):
        # The page pairs these flags with its own split of the same words: one sentence apart and a fact
        # would carry a number. (The page prints the plain form when the two differ in length.)
        texts = [c["how"] for _sid, c in checks()] + [c["fix"] for _sid, c in checks()]
        for text, parts in zip(texts, split_all(texts)):
            self.assertEqual(D.sentences(text), parts, text)

    def test_a_step_begins_with_something_to_do(self):
        for sid, c in checks():
            for n, (line, step) in enumerate(zip(D.sentences(c["how"]), D.how_do(c["how"]))):
                w = [x.strip(":,.;").lower() for x in line.split()[:2]]
                if n and step:
                    self.assertIn(w[1] if w[0] == "then" else w[0], D.HOW_VERBS, (sid, c["short"], line))
                self.assertNotRegex(line, r"^(Drive|Check|Work|Load|Set|Start|Stop|Turn|Show|Mark|Hold|Lift|Run) "
                                          r"(buzz|is|are|was|were|has|have|the networks reads)\b", (sid, c["short"]))

    def test_the_flags_reach_the_page(self):
        by = {c["short"]: c for c in D.evaluate("new_noise")["checks"]}
        self.assertEqual(by["Quiet while it holds still"]["how_do"], [True, True, True])
        self.assertNotIn("how_do", by["Gears greased, teeth whole"])


class Samples(unittest.TestCase):
    def check(self, sid, short):
        return next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)

    def lines(self, sid, short):
        c = self.check(sid, short)
        return list(zip(D.sentences(c["how"]), D.how_do(c["how"])))

    def test_what_a_step_shows_stays_under_it(self):
        self.assertEqual(self.lines("new_noise", "Chains and belts tight, in line"),
                         [("Robot off: press the middle of each run with a finger.", True),
                          ("It gives a little and does not hang slack.", False),
                          ("Sight along it: its sprockets or pulleys sit in one line.", True)])

    def test_then_begins_a_step(self):
        self.assertEqual(self.lines("camera", "Mounted solid, place measured")[1],
                         ("Then open Calibrate: Camera positions and read where it says the camera is.", True))

    def test_a_fact_that_began_with_a_doing_word_was_reworded(self):
        self.assertEqual(self.lines("pod_oscillates", "Drive kP gentle, kD 0")[1],
                         ("Too much drive kP, or any drive kD, is almost always what makes a drive buzz.", False))
        how = self.check("hit_wall", "roboRIO, radio power held")["how"]
        self.assertIn(" The network check reads the robot's last match log. ", how)
        self.assertNotIn("how_do", self.check("hit_wall", "roboRIO, radio power held"))

    def test_a_step_that_began_with_a_place_now_begins_with_what_to_do(self):
        self.assertEqual(self.lines("mechanism_sags", "Counterbalance springs whole")[1][0],
                         "Lift it slowly by hand, robot disabled: it feels as light as it used to, and the same on both sides.")
        self.assertEqual(self.lines("shots_vary", "Shoots from where it was tuned")[1],
                         ("Shoot five good pieces from there, square and still: they land together.", True))
        self.assertEqual(self.lines("cuts_out", "Push-button terminals held")[1],
                         ("Look at each: stripped about 5/16 in, no whiskers outside the hole.", True))

    def test_keeping_people_clear_is_the_first_step(self):
        self.assertEqual(self.lines("robot_tips", "Stops flat when raised")[0],
                         ("Keep everyone clear of the side it would fall toward.", True))
        self.assertEqual(self.lines("robot_tips", "Stops flat when stowed")[0],
                         ("Clear the floor: nobody stands beside the robot.", True))

    def test_another_way_to_check_is_not_a_step(self):
        self.assertEqual(self.lines("pod_wrong_direction", "Encoders agree after driving")[1],
                         ("Or run the Guide's Sensor health step after driving.", False))


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")

    def test_the_page_numbers_the_steps_and_keeps_what_they_show_under_them(self):
        fn = self.js[self.js.index("  const howHtmlOf = k => {"):self.js.index("  // The fix, a step a line")]
        self.assertIn("<b>How to check, one step at a time:</b><ol class=\"ts-do ts-look-do\">", fn)
        self.assertIn("if (d[n] || !steps.length) steps.push([x]); else steps[steps.length - 1].push(x);", fn)
        self.assertIn(".ts-look-do li > span { display: block; }", self.css)

    def test_a_check_with_one_thing_to_do_prints_as_before(self):
        fn = self.js[self.js.index("  const howHtmlOf = k => {"):self.js.index("  // The fix, a step a line")]
        self.assertIn("if (!d || d.length !== p.length) return `<div class=\"ts-look\"><b>How to check:</b>", fn)


if __name__ == "__main__":
    unittest.main()
