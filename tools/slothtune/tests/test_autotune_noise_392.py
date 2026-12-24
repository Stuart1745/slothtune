"""Decision 392: auto-tune measures how much rounds differ, and checks its winner against the start."""
import math
import random
import unittest
from unittest import mock

from slothtune import autotune as A
from slothtune import optimize as O

START = {"Steer/kP": 0.01, "Steer/kD": 0.005, "Steer/kI": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25}


class Runner:
    """Every pod's cost is what ``cost`` says plus noise; no physics."""

    def __init__(self, stop_after=None):
        self.g, self.applied, self.n = dict(START), [], 0

    def modules(self):
        return ["frontleft"]

    def gains(self):
        return dict(self.g)

    def on_floor(self):
        return False

    def context(self, loop):
        return {}

    def apply(self, values, why):
        self.applied.append((dict(values), why))
        self.g.update(values)

    def run(self, test, args=None):
        self.n += 1
        return {"channels": {}, "gains": dict(self.g)}, "DONE", ""


def tune(cost, noise, seed, rounds=12, score=50, **kw):
    rng = random.Random(seed)

    def analyze(doc, g, **_):
        c = cost(g) + rng.gauss(0, noise)
        return {"cost": c, "score": score(g) if callable(score) else score, "next": None}

    r = Runner()
    with mock.patch.object(A.advisor, "analyze", analyze):
        t = A.SharedTune(r, "steer", check_every=0, max_rounds=rounds, method="smart", **kw)
        t.start()
        return r, A.wait(t, 120)


def slope(g):
    """Best at four times the starting kP."""
    return 10 + 6 * abs(math.log(g["Steer/kP"] / 0.04))


class NoiseTest(unittest.TestCase):
    def test_noise_needs_two_degrees_of_freedom(self):
        a, b = {"k": 1.0}, {"k": 2.0}
        self.assertIsNone(O.noise_of([(a, 5.0), (b, 9.0)]))
        self.assertIsNone(O.noise_of([(a, 5.0), (a, 6.0), (b, 9.0)]))
        sd, dof = O.noise_of([(a, 4.0), (a, 5.0), (a, 6.0), (b, 9.0), (a, None)])
        self.assertAlmostEqual(sd, 1.0)
        self.assertEqual(dof, 2)

    def test_runs_inside_a_round_count_and_the_larger_wins(self):
        a = {"k": 1.0}
        self.assertAlmostEqual(O.noise_of([(a, 5.0)], [(4.0, 2)])[0], 2.0)
        self.assertAlmostEqual(O.noise_of([(a, 4.0), (a, 5.0), (a, 6.0)], [(0.01, 2)])[0], 1.0)

    def test_with_all_noise_the_process_sees_no_shape(self):
        rng = random.Random(1)
        xs = [[i * 0.3] for i in range(10)]
        ys = [10 + rng.gauss(0, 2) for _ in xs]
        spread = lambda gp: max(gp.predict(x)[0] for x in xs) - min(gp.predict(x)[0] for x in xs)  # noqa: E731
        self.assertLess(spread(O.GP(xs, ys, noise_sd=2.0)), 0.35 * spread(O.GP(xs, ys)))


class SmartTest(unittest.TestCase):
    def test_the_starting_gains_run_three_times_first(self):
        _, res = tune(slope, 1.0, 3)
        rounds = res["pods"][0]["rounds"]
        self.assertEqual({x["gains"]["Steer/kP"] for x in rounds[:3]}, {0.01})
        self.assertNotEqual(rounds[3]["gains"]["Steer/kP"], 0.01)
        self.assertIn("measure how much rounds differ", rounds[0]["advice"])
        self.assertGreater(res["pods"][0]["noise"], 0)

    def test_an_average_of_three_measures_it_in_one_round(self):
        _, res = tune(slope, 1.0, 3, repeats=3)
        rounds = res["pods"][0]["rounds"]
        self.assertNotEqual(rounds[1]["gains"]["Steer/kP"], 0.01)

    def test_a_real_gain_is_found_checked_and_kept(self):
        kept = 0
        for seed in range(12):
            r, res = tune(slope, 0.8, seed)
            v = res["pods"][0]["verdict"]
            checks = [x["check"] for x in res["pods"][0]["rounds"] if x.get("check")]
            self.assertEqual(checks, ["winner", "start", "start", "winner"])
            if v["result"] == "better":
                kept += 1
                self.assertGreater(r.g["Steer/kP"], 0.01)
                self.assertEqual(res["best_gains"]["Steer/kP"], r.g["Steer/kP"], "Save writes what the robot runs")
        self.assertGreaterEqual(kept, 11)

    def test_noise_alone_is_rarely_called_better(self):
        called = 0
        for seed in range(40):
            r, res = tune(lambda g: 20.0, 3.0, seed, rounds=10)
            v = res["pods"][0]["verdict"]
            if v["result"] == "better":
                called += 1
            else:
                self.assertEqual(v["kept"], "start")
                self.assertEqual(r.g["Steer/kP"], 0.01, "the starting gains are back on the robot")
        self.assertLessEqual(called, 5, "about 1 in 20 by design; it picked the luckiest over half the time before")

    def test_a_pod_that_met_every_goal_ends_on_those_gains(self):
        # Before 392 the rounds that met every goal were left out of the search's history, so the pod
        # was put back on the best of the others.
        r, res = tune(slope, 0.5, 5, rounds=30, score=lambda g: 100 if g["Steer/kP"] > 0.017 else 50)
        p = res["pods"][0]
        self.assertEqual(p["status"], "done")
        self.assertGreater(r.g["Steer/kP"], 0.017)
        self.assertEqual(p["best"]["score"], 100)
        self.assertFalse([x for x in p["rounds"] if x.get("check")], "its confirming rounds were its reruns")

    def test_a_model_that_repeats_exactly_is_not_run_a_third_time(self):
        _, res = tune(slope, 0.0, 1)
        p = res["pods"][0]
        self.assertEqual([x["gains"]["Steer/kP"] == 0.01 for x in p["rounds"][:3]], [True, True, False])
        self.assertFalse([x for x in p["rounds"] if x.get("check")])
        self.assertEqual(p["verdict"]["result"], "better")

    def test_stopping_early_says_it_was_not_checked(self):
        rng = random.Random(2)
        r = Runner()
        with mock.patch.object(A.advisor, "analyze", lambda d, g, **_: {"cost": slope(g) + rng.gauss(0, 1), "score": 50, "next": None}):
            t = A.SharedTune(r, "steer", check_every=5, max_rounds=20, method="smart")
            t.start()
            self.wait_paused(t)
            self.assertTrue(t.to_json()["can_check"])
            t.stop("Stopped.")
            res = A.wait(t, 60)
        self.assertEqual(res["pods"][0]["verdict"]["result"], "unchecked")

    def test_check_and_finish_answers_the_question(self):
        rng = random.Random(2)
        r = Runner()
        with mock.patch.object(A.advisor, "analyze", lambda d, g, **_: {"cost": slope(g) + rng.gauss(0, 1), "score": 50, "next": None}):
            t = A.SharedTune(r, "steer", check_every=5, max_rounds=20, method="smart")
            t.start()
            self.wait_paused(t)
            t.resume(finish=True)
            res = A.wait(t, 60)
        self.assertEqual((res["state"], r.n), ("finished", 9), "five rounds and four checks")
        self.assertIn(res["pods"][0]["verdict"]["result"], ("better", "same"))
        self.assertEqual(res["problems"], [], "ending it is not a fault")

    def wait_paused(self, t):
        import time
        for _ in range(500):
            if t.state == "paused":
                return
            time.sleep(0.01)
        self.fail(t.state)


if __name__ == "__main__":
    unittest.main()
