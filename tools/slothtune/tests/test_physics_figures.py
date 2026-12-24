"""Stuart 12-24: "add physics lessons for force work and power, what moment of inertia is, what center of
mass is and other items like that". The drawings' numbers are worked out in tools/dev/lessonfigs_physics.py;
the lessons' words must say the same ones."""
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
import lessonfigs_physics as F  # noqa: E402

with open(os.path.join(WEB, "learn.js"), encoding="utf-8") as fh:
    LEARN = fh.read()


def lesson(key):
    i = LEARN.index(f"\n    {key}: {{")
    return LEARN[i:LEARN.index("] },", LEARN.index("links: [", i))]


class PhysicsFigures(unittest.TestCase):
    def test_the_lessons_say_the_worked_out_numbers(self):
        n, c = F.N, F.c
        want = {
            "phys_circular": [c(n["curve_n"]) + " N", c(n["curve_lb"]) + " lb", c(n["grip_a"], 1), c(n["curve_vmax"], 1), c(n["curve_left"], 1), c(n["lap_s"], 1) + " seconds"],
            "phys_work": [c(n["climb_j"]) + " J", c(n["climb_w5"]) + " W", c(n["climb_elec"]) + " W", c(n["climb_amps"]) + " A", c(n["spool_nm"], 2), c(n["spool_rads"]) + " rad/s", c(n["cart_ftlb"]) + " ft&middot;lb"],
            "phys_momentum": [c(n["p"]) + " kg", c(n["bumper_n"]) + " N", c(n["bumper_lb"]) + " lb", c(n["bare_lb"]) + " lb", c(n["bare_s"] * 1000, 1) + " ms", c(n["brake_lb"]) + " lb",
                              c(n["ke"]) + " J", c(n["ke_after"]) + " J", c(n["ball_p"], 2), c(n["recoil_ft"], 2) + " ft/s"],
            "phys_springs": [c(n["spring_inlb"]) + " in&middot;lb", c(n["spring_j"], 1) + " J", c(n["bounce_hz"], 1) + " times"],
            "phys_com": [c(n["com_low"], 2), c(n["com_high"], 2), c(n["arm_com"], 1) + " in", c(n["arm_inlb"]) + " in&middot;lb", c(n["scale_in"], 1) + " in"],
            "phys_inertia": [c(n["i3"]) + " lb", c(n["i6"]), c(n["i12"]), c(n["i3_si"], 4), c(n["i6_si"], 3), c(n["alpha3"]) + " rad/s", c(n["alpha6"], 1), c(n["turn_s"], 2) + " s",
                             c(n["block"]) + " lb", c(n["block_si"], 2) + " kg", c(n["battery"])],
            "phys_tipping": [c(n["tip_low"], 1), c(n["tip_high"], 1), c(n["tip_g_low"], 2) + " g", c(n["tip_g_high"], 2) + " g", c(n["ramp_low"]) + "&deg;", c(n["ramp_high"]) + "&deg;", c(n["shift_lb"]) + " lb", c(n["arm_shift"], 1) + " in", c(12 - n["arm_shift"], 1)],
        }
        for key, parts in want.items():
            for part in parts:
                self.assertIn(part, lesson(key), key)

    def test_the_physics_holds_together(self):
        n = F.N
        self.assertAlmostEqual(n["spool_nm"] * n["spool_rads"], n["climb_w1"], places=6)        # torque x spin = force x speed
        self.assertAlmostEqual(n["bare_n"] * n["bare_s"], n["bumper_n"] * n["bumper_s"], places=6)  # the same impulse
        self.assertAlmostEqual(n["ke_after"], n["ke"] / 2, places=6)
        self.assertAlmostEqual(n["near_turns"], 4, places=6)
        self.assertGreater(n["tip_g_low"], 1.1)     # slides first
        self.assertLess(n["tip_g_high"], 1.1)       # tips first
        self.assertAlmostEqual(6 * (n["arm_com"] - 12), 4 * (26 - n["arm_com"]), places=9)      # it balances there

    def test_the_drawings_in_the_repo_are_the_scripts(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "physics"))
            for fig in F.figures():
                fig.write(d)
                with open(os.path.join(d, fig.path), encoding="utf-8") as new, open(os.path.join(WEB, "img", fig.path), encoding="utf-8") as old:
                    self.assertEqual(new.read(), old.read(), f"{fig.path}: run tools/dev/lessonfigs_physics.py")
                self.assertTrue(re.search(re.escape(fig.path), LEARN), fig.path)


if __name__ == "__main__":
    unittest.main()
