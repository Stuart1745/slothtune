"""The drive gear ratio from the robot's own data: a ground truth (the gyro in a spin, the tape in a push)
against the drive encoders, named when the step is one of REV's MAXSwerve ratios."""

import math
import unittest

from slothtune import advisor, geometry as G, plant, ratios as R

MAXSWERVE_STEER = 9424 / 203


def spin_run(gyro_over_wheels, cfg=5.5, w=2.0, r=0.43, env="FIELD"):
    """Still, then spinning at w rad/s: wheels held at the command (the velocity loop), the gyro turning
    gyro_over_wheels times as fast."""
    t = [k * 0.02 for k in range(200)]
    cmd = [0.0 if k < 50 else w for k in range(200)]
    heading, h = [], 0.0
    for k in range(200):
        heading.append(math.degrees(h))
        h += cmd[k] * gyro_over_wheels * 0.02
    ch = {"t": t, "cmd_omega": cmd, "heading": heading}
    meta = {"drive_gear_ratio": cfg, "steer_gear_ratio": MAXSWERVE_STEER}
    for i, (x, y) in enumerate(((0.3, 0.3), (0.3, -0.3), (-0.3, 0.3), (-0.3, -0.3))):
        ch[f"m{i}.v"] = [c * math.hypot(x, y) for c in cmd]
        meta[f"m{i}.x"], meta[f"m{i}.y"] = x, y
    return {"test": "spin", "env": env, "channels": ch, "meta": meta}


class HintTest(unittest.TestCase):
    def test_5_50_configured_on_a_high_pinion(self):
        h = R.drive_scale_hint(5.5 / (3 * 22 / 14), 5.5, MAXSWERVE_STEER)
        self.assertIn("High: 14T pinion", h["name"])
        self.assertAlmostEqual(h["ratio"], 4.7143, places=3)

    def test_tread_and_the_right_ratio_name_nothing(self):
        self.assertIsNone(R.drive_scale_hint(1.02, 5.5, MAXSWERVE_STEER), "tread")
        self.assertIsNone(R.drive_scale_hint(1.0, 5.5, MAXSWERVE_STEER))
        self.assertIsNone(R.drive_scale_hint(1.12, 5.5, MAXSWERVE_STEER), "between REV's ratios")


class SpinTest(unittest.TestCase):
    def test_the_spin_names_the_pinion(self):
        rep = advisor.spin_report(spin_run(5.5 / 4.7143))
        f = next(f for f in rep["findings"] if "points to" in f["title"])
        self.assertIn("MAXSwerve High: 14T pinion", f["title"])
        self.assertEqual(f["action"]["path"], ["conversionFactors", "drive", "gearRatio"])
        self.assertAlmostEqual(f["action"]["value"], 4.7143, places=3)
        self.assertFalse(any("larger than the real ones" in x["why"] for x in rep["findings"]), "not blamed on positions")

    def test_turning_less_than_the_wheels_is_never_called_gearing(self):
        # Slip makes the robot turn less: that must not read as a higher ratio.
        rep = advisor.spin_report(spin_run(4.7143 / 5.08, cfg=4.7143))
        self.assertFalse(any("points to" in f["title"] for f in rep["findings"]))

    def test_a_right_ratio_says_nothing_about_gearing(self):
        rep = advisor.spin_report(spin_run(1.0))
        self.assertFalse(any("points to" in f["title"] for f in rep["findings"]))


class PushTest(unittest.TestCase):
    def test_a_push_on_the_wrong_ratio_names_it_and_saves_nothing(self):
        cap = {"channels": plant.coast_push(real_in=(4.0 * 5.5 / 4.7143,) * 4), "meta":
               {"drive_gear_ratio": 5.5, "steer_gear_ratio": MAXSWERVE_STEER}}
        r = G.wheel_sizes(cap, 3.0, 4.0)
        self.assertEqual(r["edits"], [])
        self.assertIn("matches MAXSwerve High", r["findings"][-1]["title"])
        self.assertNotIn("measuring mistake", r["findings"][-1]["title"])


if __name__ == "__main__":
    unittest.main()
