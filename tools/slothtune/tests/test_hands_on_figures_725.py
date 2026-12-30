"""Decision 725: the hands-on mechanical checks have a drawing.

The electrical checks each had a picture: a connector seated, a light's pattern, a chain of controllers. The checks
done with the hands on a chain, a gear, a roller or an arm had words only ("it gives a little and does not hang
slack"). Six of them now show what right and wrong look like, in the same place and the same style as the others:
drawn in once, then held to study."""

import os
import re
import unittest

from slothtune import diagnose as D

TS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "img", "ts")
WANT = {
    ("new_noise", "Turns smoothly by hand"): "wheel-bind",
    ("new_noise", "Gears greased, teeth whole"): "gear-teeth",
    ("new_noise", "Chains and belts tight, in line"): "chain-line",
    ("mechanism_shaky", "No slack in its drive"): "drive-slack",
    ("intake_jams", "Grips a piece pushed in by hand"): "roller-squeeze",
    ("robot_tips", "All four wheels touch"): "wheels-touch",
}
NEW = ("gear-teeth", "chain-line", "drive-slack", "roller-squeeze", "wheels-touch")


def check(sid, short):
    return next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)


class Wired(unittest.TestCase):
    def test_each_of_the_six_checks_shows_its_drawing(self):
        for (sid, short), name in WANT.items():
            f = check(sid, short).get("figure")
            self.assertTrue(f, (sid, short))
            self.assertEqual(f["src"], f"img/ts/{name}.svg")
            self.assertGreater(len(f["alt"]), 60, (sid, short))

    def test_a_drawing_takes_the_place_of_nothing_else(self):
        # One picture a check: none of the six had a wiring diagram or a hand test to lose.
        for sid, short in WANT:
            c = check(sid, short)
            self.assertFalse(c.get("diagram") or c.get("handtest"), (sid, short))

    def test_the_robot_is_still_for_every_one(self):
        for sid, short in WANT:
            self.assertEqual(check(sid, short)["where"], D.DISABLED, (sid, short))


class Drawn(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(TS, name + ".svg"), encoding="utf-8") as fh:
            return fh.read()

    def test_each_new_drawing_has_the_page_s_size_and_says_what_it_shows(self):
        for name in NEW:
            src = self.read(name)
            self.assertIn('viewBox="0 0 640 400"', src, name)
            self.assertRegex(src, r"<desc>Animated, plays once\. .{200,}</desc>", name)
            self.assertIn('<rect class="paper" width="640" height="400"', src, name)

    def test_right_and_wrong_are_marked_by_shape_and_word_not_by_color_alone(self):
        for name in NEW:
            src = self.read(name)
            self.assertIn('class="x-bad"', src, name)     # the X
            self.assertIn('class="ok"', src, name)        # the check mark
            self.assertRegex(src, r'class="bad-t[^"]*"[^>]*>[a-z]', name)
            self.assertRegex(src, r'class="ok-t[^"]*"[^>]*>[a-z]', name)

    def test_each_one_draws_in_once_and_has_a_still_frame(self):
        for name in NEW:
            src = self.read(name)
            self.assertIn("@keyframes", src, name)
            self.assertNotIn("infinite", src, name)
            self.assertIn(f"@media (prefers-reduced-motion: reduce) {{ .ts-{name} * {{ animation: none !important; }} }}", src, name)

    def test_no_drawing_gives_a_number_the_tool_has_no_source_for(self):
        # How tight is tight, and how big a gap, differ by mechanism: the drawings show the look, not a figure.
        for name in NEW:
            words = " ".join(re.findall(r"<text[^>]*>([^<]*)</text>", self.read(name)))
            self.assertIsNone(re.search(r"\d", words), (name, words))


if __name__ == "__main__":
    unittest.main()
