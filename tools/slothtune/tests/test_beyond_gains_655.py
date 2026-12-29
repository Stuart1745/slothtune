"""Decision 655: a smart tune ends once all it still misses is something its gains don't change.

Found on the practice floor: with the robots' 0.25 s drive ramp, a drive tune met every goal but flat out's
response delay (70 ms, goal 50 ms). The ramp sets that: every step asks for more volts than the ramp lets
through that soon, so the output climbs at the ramp's rate whatever the PID adds. The tune spent all 12
rounds on it, each a set of runs down the floor with a person holding the deadman."""
import unittest

from slothtune import advisor, autotune, plant, rehearse
from slothtune import levels as LV

T = [0.01 * i for i in range(240)]
SP = [0.0] * 60 + [1.0] * 60 + [0.0] * 60 + [-1.0] * 60


def volts(top):
    return [0.0] * 60 + [top] * 60 + [0.0] * 60 + [-top] * 60


def gains(surface, ramp=0.25):
    ff = plant.true_drive_feedforward(surface, motor="vortex")
    g = {"Steer/kP": 0.01, "Steer/kI": 0.0, "Steer/kD": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25,
         "Drive/kP": 0.05, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": ramp}
    for m in rehearse.MODULES:
        g.update({f"FF/{m}/kS": ff["kS"], f"FF/{m}/kV": ff["kV"], f"FF/{m}/kA": ff["kA"]})
    return g


def delay(surface, level, ramp):
    g = gains(surface, ramp)
    doc, _, _ = autotune.PracticeRunner(g, surface=surface).run("drive_step", {"level": level})
    rep = advisor.drive_report(doc, gains=g)
    return next(t for t in rep["targets"] if t["name"] == "response delay"), rep


def tune(cls, ramp=0.25, method="smart"):
    t = cls(autotune.PracticeRunner(gains("floor", ramp), surface="floor"), "drive", check_every=0, max_rounds=12,
            method=method, levels=[0, 1, 2])
    t.state = "running"
    t._safe_run()
    return t


class RampBoundTest(unittest.TestCase):
    def test_a_step_that_asks_for_more_than_the_ramp_gives_is_bound(self):
        # A 0.25 s ramp lets 48 V a second through: 3.4 V in 70 ms. These steps end 10 V apart.
        self.assertTrue(advisor.ramp_bound(T, SP, volts(10.0), 0.25, 0.07))

    def test_a_gentle_step_is_not(self):
        self.assertFalse(advisor.ramp_bound(T, SP, volts(0.75), 0.25, 0.07))

    def test_one_small_step_among_big_ones_is_not(self):
        v = volts(10.0)
        v[180:] = [-1.0] * 60
        self.assertFalse(advisor.ramp_bound(T, SP, v, 0.25, 0.07))

    def test_nothing_to_go_on_says_no(self):
        self.assertFalse(advisor.ramp_bound(T, SP, None, 0.25, 0.07))
        self.assertFalse(advisor.ramp_bound(T, SP, volts(10.0)[:-1], 0.25, 0.07))
        self.assertFalse(advisor.ramp_bound(T, SP, volts(10.0), 0.0, 0.07))
        self.assertFalse(advisor.ramp_bound(T, SP, volts(10.0), 0.25, float("nan")))


class ReportTest(unittest.TestCase):
    def test_flat_out_on_the_floor_the_ramp_sets_the_delay(self):
        d, rep = delay("floor", LV.FLAT_OUT, 0.25)
        self.assertFalse(d["met"])
        self.assertIn("the 0.25 s ramp sets it", d["beyond"])
        self.assertIn("drive.dead_ramp", [f.get("code") for f in rep["findings"]])   # where the advice is

    def test_a_goal_that_is_met_carries_nothing(self):
        for surface, level, ramp in (("floor", LV.NORMAL, 0.25), ("floor", LV.FLAT_OUT, 0.0), ("blocks", LV.FLAT_OUT, 0.25)):
            d, _ = delay(surface, level, ramp)
            self.assertTrue(d["met"], (surface, level, ramp))
            self.assertNotIn("beyond", d)


class BeyondTest(unittest.TestCase):
    MISS = {"name": "response delay", "met": False, "beyond": "the 0.25 s ramp sets it"}
    OWN = {"name": "overshoot (%)", "met": False}
    MET = {"name": "overshoot (%)", "met": True}

    def test_only_when_every_miss_is_beyond_the_gains(self):
        b = autotune.AutoTune._beyond
        self.assertEqual(b([{"score": 98, "targets": [self.MISS, self.MET]}]), [("response delay", "the 0.25 s ramp sets it")])
        self.assertEqual(b([{"score": 100, "targets": [self.MET]}, {"score": 98, "targets": [self.MISS]}]),
                         [("response delay", "the 0.25 s ramp sets it")])
        self.assertIsNone(b([{"score": 90, "targets": [self.MISS, self.OWN]}]))
        self.assertIsNone(b([{"score": 98, "targets": [self.MISS]}, {"score": 90, "targets": [self.OWN]}]))
        self.assertIsNone(b([{"score": 100, "targets": [self.MET]}]))   # nothing missed: the met rule's, not this one
        self.assertIsNone(b([{"score": None, "targets": []}]))          # a run with nothing to grade


class TuneTest(unittest.TestCase):
    def test_the_whole_drive_train_ends_after_its_confirming_rounds(self):
        t = tune(autotune.SharedTune)
        self.assertEqual((t.state, t.round), ("finished", autotune.CONFIRM_ROUNDS))   # 12 before
        p = t.pods[0]
        self.assertEqual(p.status, "stopped")
        self.assertEqual([r["advice"] for r in p.rounds[:2]],
                         [f"All it still misses is beyond these gains: the same gains again to confirm ({k} of 3)" for k in (1, 2)])
        self.assertEqual(len({tuple(sorted(r["gains"].items())) for r in p.rounds}), 1)   # the same gains each round
        for words in ("don't meet every goal", "Still missed at its best: response delay 70 ms (goal 50 ms).",
                      "All it still misses is something drive gains don't change: response delay (the 0.25 s ramp sets it",
                      "The run's report has the advice."):
            self.assertIn(words, t.message)

    def test_each_pod_of_its_own_says_so_too(self):
        t = tune(autotune.AutoTune)
        self.assertEqual(t.round, autotune.CONFIRM_ROUNDS)
        for p in t.pods:
            self.assertEqual(p.status, "stopped")
            self.assertIn("something drive gains don't change", p.reason)
            self.assertEqual(p.verdict["kept"], "start")

    def test_with_no_ramp_in_the_way_it_meets_every_goal(self):
        t = tune(autotune.SharedTune, ramp=0.0)
        self.assertEqual(t.pods[0].status, "done")
        self.assertNotIn("don't change", t.message)

    def test_the_step_by_step_tune_still_makes_the_shared_change_itself(self):
        # Its rule since decision 180: a setting every pod shares is changed when every pod asks, at most
        # halved a step.
        t = tune(autotune.SharedTune, method="advice")
        self.assertLess(t.runner.gains()["Drive/RampS"], 0.25)
        self.assertEqual(t.pods[0].beyond, 0)


if __name__ == "__main__":
    unittest.main()
