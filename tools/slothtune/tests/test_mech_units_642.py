"""Decisions 642 to 646: the mechanism auto-tuner on a SPARK's own loop. A kV is in the SPARK's speed units
(642), settled means it stayed settled (643), a run that measures kV or kG better corrects them (644), and a
wheel that hunts gets much less kP before anything else (645). A wheel coasting to a stop isn't a move (646)."""

import math
import unittest

from slothtune import autotune as A, systems

ALL = {"kP": 0.0, "kD": 0.0, "kS": 0.0, "kV": 0.0, "kG": 0.0}


def tune(kind, kp, spark):
    r = A.PracticeSystemRunner("Mech", kind, dict({} if spark else ALL, kP=kp), spark=spark)
    t = A.SystemTune(r, "Mech")
    t.start()
    return r, A.wait(t, 120)


def one(kind, kp, **kw):
    r = A.PracticeSystemRunner("Mech", kind, {"kP": kp}, spark=True, **kw)
    doc, _, _ = r.run("system_step")
    return r, doc


class UnitsTest(unittest.TestCase):
    def test_a_sparks_kv_is_in_its_own_speed_units(self):
        r, doc = one("FLYWHEEL", 5e-5)
        self.assertAlmostEqual(systems.spark_speed(doc["channels"]), 60.0, delta=1.0)
        first = systems.step_report(doc, None, r.gains())["options"][0]
        # The wheel needs 0.021 V for each rad/s; its SPARK counts 60 for each, so 0.00035.
        self.assertAlmostEqual(first["action"]["values"]["Mech/kV"], 0.021 / 60, delta=1e-5)
        self.assertIn("Add kV 0.0003", first["title"])

    def test_the_same_units_change_nothing(self):
        v = [float(i) for i in range(100)]
        self.assertEqual(systems.spark_speed({"vel": v, "svel": [x * 1.001 for x in v]}), 1.0)
        self.assertEqual(systems.spark_speed({"vel": v}), 1.0, "its gains aren't a SPARK's")

    def test_units_the_run_doesnt_give_are_never_guessed(self):
        r, doc = one("FLYWHEEL", 5e-5)
        nan = [math.nan] * len(doc["channels"]["t"])
        old = dict(doc["channels"])
        del old["svel"]
        for ch in (old, dict(doc["channels"], svel=nan)):
            opts = systems.step_report(dict(doc, channels=ch), None, r.gains())["options"]
            self.assertFalse([o for o in opts if "Mech/kV" in (o["action"].get("values") or {})], opts)
            self.assertIn("speed unit isn't known", opts[0]["title"])
            self.assertTrue(opts[0]["in_code"], "the tuner goes past it to kP")
            self.assertIn("Mech/kP", opts[1]["action"]["values"])

    def test_turned_the_other_way_round_is_not_a_unit(self):
        v = [float(i) for i in range(100)]
        self.assertIsNone(systems.spark_speed({"vel": v, "svel": [-x for x in v]}))


class SettledTest(unittest.TestCase):
    TS = [i * 0.01 for i in range(150)]

    def test_the_last_reading_alone_isnt_settled(self):
        swinging = [100 + 10 * (-1) ** (i // 5) for i in range(149)] + [100.0]
        self.assertIsNone(systems.settle_time(self.TS, swinging, 100.0, 3.0))

    def test_it_settles_where_it_last_came_inside(self):
        hold = [80.0] * 50 + [100.0] * 100
        self.assertAlmostEqual(systems.settle_time(self.TS, hold, 100.0, 3.0), 0.5)
        self.assertEqual(systems.settle_time(self.TS, [100.0] * 150, 100.0, 3.0), 0.0)
        self.assertIsNone(systems.settle_time(self.TS, [80.0] * 150, 100.0, 3.0))

    def test_a_short_hold_asks_for_less(self):
        self.assertAlmostEqual(systems.settle_time(self.TS[:41], [80.0] * 30 + [100.0] * 11, 100.0, 3.0), 0.3)

    def test_a_wheel_swinging_end_to_end_never_meets_every_goal(self):
        r, doc = one("FLYWHEEL", 0.005)
        rep = systems.step_report(doc, None, r.gains())
        self.assertIn("hunts", rep["options"][0]["title"])
        self.assertEqual(list(rep["options"][0]["action"]["values"].values()), [0.0025])
        self.assertEqual(len(rep["options"]), 1, "nothing else is read off a hunting wheel")


class CoastTest(unittest.TestCase):
    def test_a_wheel_coasting_to_a_stop_is_not_a_move_that_never_settled(self):
        t, vel, sp, goal = [], [], [], []
        for n, g in enumerate((4000.0, 8000.0, 0.0)):
            for i in range(150):
                t.append((n * 150 + i) * 0.01)
                goal.append(g)
                sp.append(g)
                # Up from rest in half a second; still turning at 2000 when the test ends.
                vel.append(min(g, 80.0 * (n * 150 + i)) if g else 8000.0 - 40.0 * i)
        doc = {"test": "system_step", "env": "ROBOT", "notes": ["system: W (FLYWHEEL, RPM)"],
               "channels": {"t": t, "vel": vel, "pos": vel, "sp": sp, "goal": goal}}
        rep = systems.step_report(doc, None, {"W/kP": 0.001, "W/kV": 0.002})
        self.assertEqual([m["goal"] for m in rep["moves"]], [4000.0, 8000.0])
        self.assertEqual(rep["options"][0]["title"], "Meets every goal")


class MeasuredAgainTest(unittest.TestCase):
    SHORT = [{"goal": 1.0, "step": 0.5, "track_pct": 22.0, "overshoot_pct": 0.0, "error_pct": -4.6, "final": 1.0, "settle_s": None}]
    FIT = {"kS": 0.1, "kV": 9.0, "kA": 0.3, "kG": 0.45, "r2": 0.999}
    GAINS = {"E/kP": 1.0, "E/kV": 11.4, "E/kG": 0.41}

    def titles(self, gains=None, fit=None, **kw):
        return [o["title"] for o in systems.tune_options("E", True, self.SHORT, gains or self.GAINS, kind="ELEVATOR",
                                                         fit=fit or self.FIT, **kw)]

    def test_a_better_run_corrects_kv_then_kg_before_kp(self):
        t = self.titles()
        self.assertIn("kV better: 11.4 to 9", t[0])
        self.assertIn("kG better: 0.41 to 0.45", t[1])
        self.assertIn("kP", t[2])

    def test_not_from_a_poor_fit_nor_for_a_small_difference_nor_for_code_that_sends_its_own(self):
        better = lambda ts: [x for x in ts if "better" in x]   # noqa: E731
        self.assertFalse(better(self.titles(fit=dict(self.FIT, r2=0.95))))
        self.assertFalse(better(self.titles(gains={"E/kP": 1.0, "E/kV": 9.5, "E/kG": 0.44})))
        self.assertFalse(better(self.titles(own_ff=True)))
        self.assertFalse(better(self.titles(per_v=None)), "units it doesn't know")

    def test_never_more_than_halved_or_doubled(self):
        o = systems.tune_options("E", True, self.SHORT, dict(self.GAINS, **{"E/kV": 90.0}), kind="ELEVATOR", fit=self.FIT)
        self.assertEqual(o[0]["action"]["values"]["E/kV"], 45.0)


class EveryStartTest(unittest.TestCase):
    """From far too weak to far too strong, each way a practice mechanism is run."""

    def test_every_start_meets_every_goal(self):
        for kind, spark, starts in (("ELEVATOR", False, (0.5, 40.0)), ("ELEVATOR", True, (0.5, 8.0)),
                                    ("FLYWHEEL", False, (0.0005, 1.0)), ("FLYWHEEL", True, (5e-5, 0.005, 0.05))):
            for kp in starts:
                with self.subTest(kind=kind, spark=spark, kP=kp):
                    r, j = tune(kind, kp, spark)
                    self.assertEqual(j["status"], "done", j["reason"])
                    self.assertGreaterEqual(j["best"]["score"], 85, [x["score"] for x in j["rounds"]])


if __name__ == "__main__":
    unittest.main()
