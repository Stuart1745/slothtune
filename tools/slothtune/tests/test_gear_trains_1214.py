"""Stuart 12-14: every MAXSwerve ratio (base kit and Gear Ratio Upgrade Kit) and MAXPlanetary stages
(3:1, 4:1, 5:1, 9:1, stackable), with gears, belts and chains after them, in Learn and Systems."""
import os
import re
import unittest

from slothtune import revspecs, ratios

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class GearTrainsTest(unittest.TestCase):
    def test_every_maxswerve_ratio_is_three_times_spur_over_pinion(self):
        for name, ratio, pinion, spur in revspecs.MAXSWERVE["drive_ratios"]:
            self.assertAlmostEqual(3 * int(spur[:-1]) / int(pinion[:-1]), ratio, delta=0.006, msg=name)
        self.assertEqual(len(ratios.MAXSWERVE_DRIVE), 8, "both kits")

    def test_the_lesson_lists_both_kits_with_reves_free_speeds(self):
        learn = read("learn.js")
        lesson = learn[learn.index("    gear_ratio: {"):learn.index("    backlash: {")]
        for name, ratio, _p, _s in revspecs.MAXSWERVE["drive_ratios"]:
            row = re.search(re.escape(name) + r'</b>", "' + re.escape(f"{ratio:.2f}:1") + r'", "([\d.]+) m/s[^"]*", "([\d.]+) m/s', lesson)
            self.assertIsNotNone(row, name)
            speeds = revspecs.MAXSWERVE["free_speed_mps"][ratio]
            self.assertEqual((float(row.group(1)), float(row.group(2))), (speeds["neo"], speeds["vortex"]), name)
        self.assertIn("MAXPlanetary", lesson)

    def test_planetary_stacks_are_exact_and_each_ratio_once(self):
        stacks = dict(revspecs.planetary_stacks())
        self.assertEqual(revspecs.MAXPLANETARY["stages"], (3, 4, 5, 9))
        self.assertEqual(sorted(stacks[60]), [3, 4, 5])
        self.assertEqual(stacks[9], (9,), "the 9:1 is one stage, not 3 x 3")
        self.assertEqual(len(stacks), 29)

    def test_the_page_builds_the_same_stacks_and_multiplies_every_stage(self):
        js = read("systems.js")
        self.assertIn("const best = new Map(), S = [9, 5, 4, 3];", js)
        self.assertIn("for (let n = 1; n <= 3; n++)", js)
        for t in ('["gear", "Spur gears"]', '["belt", "Belt and pulleys"]', '["chain", "Chain and sprockets"]'):
            self.assertIn(t, js)
        self.assertIn("t.driven / t.driver", js)
        self.assertIn('if (i.dataset.ph === "ratio") delete p.train;', js, "typing a ratio clears the train")


if __name__ == "__main__":
    unittest.main()
