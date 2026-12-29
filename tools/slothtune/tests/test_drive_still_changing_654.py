"""Decision 654: drive jitter is the scatter around a held speed, not a wheel still getting to its speed.

Found by tuning the practice pods on the floor from 20 starts: flat out, with the true feedforward, every
tune ended "doesn't meet every goal" on speed jitter 1.1 ft/s (goal 0.13) and top speed reached 0.875
(goal 0.9). Carrying the robot, the wheel was still gaining speed when its 0.8 s step ended, and the
graded tail's spread was that climb. No gain changes it, so every round went on a goal out of reach."""
import math
import random
import unittest

from slothtune import advisor, analysis, autotune, plant, rehearse
from slothtune import levels as LV

GOAL = advisor.DRIVE_TARGETS["jitter_mps"]


def tail_of(shape, n=32, noise=0.0, seed=3):
    rng = random.Random(seed)
    t = [0.48 + 0.01 * i for i in range(n)]
    return t, [shape(i / (n - 1)) + rng.gauss(0, noise) for i in range(n)]


def practice(surface, level, kP=0.05, ramp=0.0):
    ff = plant.true_drive_feedforward(surface, motor="vortex")
    g = {"Steer/kP": 0.01, "Steer/kI": 0.0, "Steer/kD": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25,
         "Drive/kP": kP, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": ramp}
    for m in rehearse.MODULES:
        g.update({f"FF/{m}/kS": ff["kS"], f"FF/{m}/kV": ff["kV"], f"FF/{m}/kA": ff["kA"]})
    doc, _, _ = autotune.PracticeRunner(g, surface=surface).run("drive_step", {"level": level})
    return advisor.drive_report(doc, gains=g)


def goal(rep, start):
    return next((t for t in rep["targets"] if t["name"].startswith(start)), None)


class HeldScatterTest(unittest.TestCase):
    def test_a_held_speed_is_graded_whole(self):
        t, v = tail_of(lambda x: 1.0, noise=0.02)
        scatter, moving = advisor.held_scatter(t, v)
        self.assertFalse(moving)
        self.assertAlmostEqual(scatter, 0.02, delta=0.008)

    def test_a_small_drift_is_graded_as_it_always_was(self):
        t, v = tail_of(lambda x: 1.0 + 0.06 * x, noise=0.005)
        scatter, moving = advisor.held_scatter(t, v)
        self.assertFalse(moving)
        self.assertEqual(scatter, analysis.stdev(v))

    def test_a_wheel_still_climbing_is_not_graded(self):
        t, v = tail_of(lambda x: 4.1 - 1.05 * math.exp(-2.6 * x), noise=0.005)
        self.assertEqual(advisor.held_scatter(t, v), (None, True))

    def test_one_that_got_there_partway_is_graded_where_it_holds(self):
        t, v = tail_of(lambda x: min(4.1, 3.5 + 2.4 * x), noise=0.005)
        scatter, moving = advisor.held_scatter(t, v)
        self.assertTrue(moving)
        self.assertLess(scatter, GOAL / 2)

    def test_a_buzz_is_still_jitter_even_when_its_quarters_differ(self):
        for seed in range(40):
            t, v = tail_of(lambda x: 1.0, noise=0.3, seed=seed)
            scatter, moving = advisor.held_scatter(t, v)
            self.assertFalse(moving, seed)
            self.assertGreater(scatter, 4 * GOAL, seed)

    def test_a_buzz_on_a_climb_is_still_jitter(self):
        t, v = tail_of(lambda x: 3.2 + 0.8 * x, noise=0.3)
        scatter, moving = advisor.held_scatter(t, v)
        self.assertIsNotNone(scatter)
        self.assertGreater(scatter, 4 * GOAL)

    def test_too_few_samples_are_graded_as_they_are(self):
        self.assertEqual(advisor.held_scatter([0.0, 0.1, 0.2], [1.0, 2.0, 3.0])[1], False)


class ReportTest(unittest.TestCase):
    def test_flat_out_on_the_floor_meets_its_goals_with_the_true_feedforward(self):
        rep = practice("floor", LV.FLAT_OUT)
        self.assertEqual([t["name"] for t in rep["targets"] if not t["met"]], [])
        self.assertIsNone(goal(rep, "speed jitter"))   # no step held a speed: nothing to grade
        self.assertGreaterEqual(goal(rep, "top speed reached")["value"], 0.95)
        self.assertLess(rep["cost"], 2.0)   # it was 9.2, 8 of it the climb read as jitter
        self.assertTrue(math.isnan(rep["worst"]["jitter"]))

    def test_it_says_why(self):
        f = next(x for x in practice("floor", LV.FLAT_OUT)["findings"] if x.get("code") == "drive.still_changing")
        self.assertEqual(f["level"], "info")
        self.assertIn("13.5 ft/s", f["title"])
        self.assertIn("isn't graded on this run", f["why"])
        self.assertIn("read at the step's end", f["why"])
        self.assertEqual(len(f["part"]), 4)
        self.assertNotIn("action", f)

    def test_the_other_levels_and_blocks_read_as_before(self):
        for surface, level in (("floor", LV.GENTLE), ("floor", LV.NORMAL), ("blocks", LV.NORMAL), ("blocks", LV.FLAT_OUT)):
            rep = practice(surface, level)
            self.assertTrue(goal(rep, "speed jitter")["met"], (surface, level))
            self.assertNotIn("drive.still_changing", [f.get("code") for f in rep["findings"]], (surface, level))

    def test_a_real_buzz_is_still_missed(self):
        rep = practice("blocks", LV.NORMAL, kP=2.0)
        self.assertFalse(goal(rep, "speed jitter")["met"])
        self.assertIn("drive.buzz", [f.get("code") for f in rep["findings"]])

    def test_the_ramps_delay_is_still_the_ramps(self):
        # What is left flat out on the floor with a 0.25 s ramp is real, and has its own advice.
        rep = practice("floor", LV.FLAT_OUT, ramp=0.25)
        self.assertEqual([t["name"] for t in rep["targets"] if not t["met"]], ["response delay"])
        self.assertIn("drive.dead_ramp", [f.get("code") for f in rep["findings"]])


class TuneTest(unittest.TestCase):
    def test_a_floor_tune_at_every_level_can_finish(self):
        ff = plant.true_drive_feedforward("floor", motor="vortex")
        g = {"Steer/kP": 0.01, "Steer/kI": 0.0, "Steer/kD": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25,
             "Drive/kP": 0.05, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": 0.0}
        for m in rehearse.MODULES:
            g.update({f"FF/{m}/kS": ff["kS"], f"FF/{m}/kV": ff["kV"], f"FF/{m}/kA": ff["kA"]})
        t = autotune.SharedTune(autotune.PracticeRunner(g, surface="floor"), "drive", check_every=0,
                                max_rounds=12, method="smart", levels=[0, 1, 2])
        t.state = "running"
        t._safe_run()
        self.assertIn("meet every goal", t.message)
        self.assertNotIn("don't meet", t.message)
        self.assertLessEqual(t.round, 4)   # it used all 12 before, on a goal out of reach


if __name__ == "__main__":
    unittest.main()
