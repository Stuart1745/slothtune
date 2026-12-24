"""Stuart 12-24: "can we get a section on units, unit conversions, unit systems, also that degrees and radians
are just different units for measuring the same thing. compare to miles and km".

The numbers are worked out in tools/dev/lessonfigs_units.py, which draws the figures; the words must agree."""
import math
import os
import re
import sys
import tempfile
import unittest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV = os.path.join(os.path.dirname(PKG), "dev")
WEB = os.path.join(PKG, "web")
if DEV not in sys.path:
    sys.path.insert(0, DEV)
import lessonfigs_units as F  # noqa: E402

from slothtune import lessons_export  # noqa: E402


class Units(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        book = lessons_export.build()
        cls.chapters, cls.lessons = book["chapters"], book["lessons"]

    def words(self, key):
        les = self.lessons[key]
        return re.sub(r"<[^>]+>", "", " ".join([les["short"], *les["body"]]))

    def test_the_section_is_there_and_ends_with_the_robot(self):
        ch = next(c for c in self.chapters if c["id"] == "units")
        self.assertEqual(ch["lessons"], ["units_what", "units_systems", "units_convert", "units_angles", "math_unit_chain"])

    def test_degrees_and_radians_are_compared_to_miles_and_kilometers(self):
        w = self.words("units_angles")
        self.assertIn("miles and kilometers", w)
        self.assertIn("measure the same thing", w)

    def test_the_words_say_the_worked_out_numbers(self):
        n, c = F.N, F.c
        want = {
            "units_what": [c(n["road_km"], 2) + " kilometers", c(n["robot_mm"]) + " mm", c(n["robot_ft"], 2) + " ft", c(n["robot_m"], 3) + " m"],
            "units_systems": [c(n["si_n"]) + " N", c(n["us_wrong"]), c(n["us_lb"], 1) + " lb"],
            "units_convert": [c(n["mph"], 1) + " mph", c(n["ms"], 2) + " m/s", c(n["in2_cm2"], 2) + " cm²", "0.000293", c(n["c150"], 1) + " °C", c(n["kp_rad"], 3) + " per radian"],
            "units_angles": [c(n["right_rad"], 3) + " radians", c(n["deg_per_rad"], 1) + "°", c(n["roll_turn"], 2) + " in", c(n["sin90rad"], 3), c(n["rads_60rpm"], 2) + " rad/s"],
        }
        for key, parts in want.items():
            for part in parts:
                self.assertIn(part, self.words(key), key)
        self.assertEqual(round(n["lbin2"], 6), 0.000293)
        self.assertAlmostEqual(math.radians(45), 0.785, places=3)

    def test_the_conversion_table_is_right(self):
        rows = {r[1].split(" (")[0]: float(r[3].replace("×", "").replace(",", "")) for r in self.lessons["units_systems"]["tables"][0]["rows"][:4]}
        self.assertEqual(rows, {"1 in": 25.4, "1 ft": 0.3048, "1 mile": 1.609, "1 ft/s": 0.3048})
        got = [float(r[3].replace("×", "")) for r in self.lessons["units_systems"]["tables"][0]["rows"][4:]]
        for a, b in zip(got, (F.LB, F.N["lbf"], F.N["inlb"], F.N["ftlb"], F.N["hp"])):
            self.assertLess(abs(a / b - 1), 0.0005)

    def test_the_drawings_in_the_repo_are_the_scripts(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "math"))
            for fig in F.figures():
                fig.write(d)
                with open(os.path.join(d, fig.path), encoding="utf-8") as new, open(os.path.join(WEB, "img", fig.path), encoding="utf-8") as old:
                    svg = new.read()
                    self.assertEqual(svg, old.read(), f"{fig.path}: run tools/dev/lessonfigs_units.py")
                self.assertNotIn("infinite", svg, "plays once and holds")
                self.assertGreaterEqual(min(float(x) for x in re.findall(r'font-size="([\d.]+)"', svg)), 12)


if __name__ == "__main__":
    unittest.main()
