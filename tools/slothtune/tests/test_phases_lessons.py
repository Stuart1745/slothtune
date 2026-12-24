"""Stuart 12-24: "for learning can we add in DC vs AC power, Phased Power. in a brushless motor how the
controller phases and commutes the power around the stator, showing the voltage/current of the windings in
a graph ... in FRC robotics we give the diameter of the wheels not the radius".

The drawings are worked out by tools/dev/lessonfigs_phases.py, so the physics is checked there; and the
lessons give wheel, drum and pulley sizes as diameters."""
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
import lessonfigs_phases as F  # noqa: E402

with open(os.path.join(WEB, "learn.js"), encoding="utf-8") as fh:
    LEARN = fh.read()


class Waves(unittest.TestCase):
    def test_the_three_currents_always_add_to_zero(self):
        for wave in (F.six, F.smooth):
            for x in range(0, 360, 3):
                self.assertAlmostEqual(sum(wave(p, x)[1] for p in "ABC"), 0, places=9)

    def test_each_winding_follows_the_last_by_a_third_of_a_cycle(self):
        for wave in (F.six, F.smooth):
            for x in range(1, 360, 7):
                for i in (0, 1):
                    self.assertAlmostEqual(wave("A", x)[i], wave("B", (x + 120) % 360)[i], places=9)
                    self.assertAlmostEqual(wave("A", x)[i], wave("C", (x + 240) % 360)[i], places=9)

    def test_the_two_windings_that_are_on_share_the_battery(self):
        for k, (p, q) in enumerate(F.STEPS):
            self.assertEqual(F.six(p, 60 * k + 30)[0] - F.six(q, 60 * k + 30)[0], 12)

    def test_the_field_stays_ahead_of_the_magnet(self):
        def angle(wave, x):
            return math.degrees(math.atan2(sum(wave(p, x)[1] * F.sin(a) for p, a in F.AXIS.items()),
                                           sum(wave(p, x)[1] * F.cos(a) for p, a in F.AXIS.items())))
        for x in range(1, 360, 5):
            magnet = angle(F.smooth, 0) + x - 90
            self.assertAlmostEqual((angle(F.smooth, x) - magnet) % 360, 90, places=6)
            self.assertTrue(59.9 <= (angle(F.six, x) - magnet) % 360 <= 120.1, x)


    def test_from_the_magnet_foc_is_steady_and_six_step_ripples(self):
        for x in range(0, 360, 5):
            d, q = F.dq(F.smooth, x)
            self.assertAlmostEqual(d, 0, places=9)
            self.assertAlmostEqual(q, F.AMPS, places=9)
        six = [F.dq(F.six, x + 0.001) for x in range(360)]
        self.assertAlmostEqual(max(abs(d) for d, _ in six), 23.1, places=1)
        self.assertAlmostEqual(min(q for _, q in six), 40.0, places=1)
        self.assertAlmostEqual(max(q for _, q in six), 46.2, places=1)

    def test_six_step_makes_about_a_tenth_more_heat_for_the_same_torque(self):
        def heat_per_torque(wave):
            xs = [k + 0.5 for k in range(360)]
            return sum(wave("A", x)[1] ** 2 for x in xs) / 360 / (sum(F.dq(wave, x)[1] for x in xs) / 360) ** 2
        self.assertAlmostEqual(heat_per_torque(F.six) / heat_per_torque(F.smooth), 1.10, delta=0.01)

    def test_the_duty_cycles_stay_within_what_a_switch_can_do(self):
        duties = [F.duty(p, x) for p in "ABC" for x in range(360)]
        self.assertAlmostEqual(min(duties), 10, places=6)
        self.assertAlmostEqual(max(duties), 90, places=6)


class Figures(unittest.TestCase):
    def test_the_committed_drawings_are_what_the_script_draws(self):
        with tempfile.TemporaryDirectory() as tmp:
            for fig in F.figures():
                os.makedirs(os.path.join(tmp, os.path.dirname(fig.path)), exist_ok=True)
                fig.write(tmp)
                new, old = (open(os.path.join(root, fig.path), encoding="utf-8") for root in (tmp, os.path.join(WEB, "img")))
                with new, old:
                    self.assertEqual(new.read(), old.read(), f"{fig.path}: run tools/dev/lessonfigs_phases.py")


class Lessons(unittest.TestCase):
    def test_they_come_in_an_order_that_builds(self):
        power = re.search(r'id: "power",.*?lessons: \[([^\]]*)\]', LEARN, re.S).group(1)
        self.assertIn('"ohms_law", "dc_ac", "three_phase"', power)
        motors = re.search(r'id: "motors",.*?lessons: \[([^\]]*)\]', LEARN, re.S).group(1)
        self.assertIn('"pole_pairs", "motor_inverter", "commutation", "motor_foc"', motors)

    def test_wheels_are_sized_by_diameter(self):
        """PathPlanner's own setting is a radius: the one place a lesson may name a wheel's radius."""
        for line in LEARN.splitlines():
            if "PathPlanner" not in line:
                self.assertNotRegex(line, r"(?i)\b(wheel|drum|spool|pulley|roller)('s)? radius")


if __name__ == "__main__":
    unittest.main()
