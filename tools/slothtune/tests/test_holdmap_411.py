"""Decision 411 (optional deep tuning): the volts that hold a mechanism still, read out of a measuring
run's sweeps, compared with its shape's prediction, and saved as the table the robot looks up.

Every run here is made up from a known answer (a hold that follows a cosine, a lift that steps, a
place that rubs), so each reading can be checked against what went in."""

import math
import os
import random
import tempfile
import types
import unittest
from unittest import mock

from slothtune import autotune, holdmap, liftrig, mechshape, runs, server, systems
from slothtune.tests.test_mechshape_409 import METERS, RAD, arm, lift


def run(hold, lo=0.1, hi=1.9, speed=0.25, ks=0.3, kv=1.2, noise=0.0, rub=None, legs=4, dt=0.02, applied=True,
        seed=7, others=None):
    """A measuring run's document: slow sweeps each way across ``lo..hi`` at ``speed``, then at twice
    that, with a seesaw before and a hold between. ``hold(reading)`` is the volts that hold it;
    ``rub(reading)`` extra friction at a place."""
    rnd = random.Random(seed)
    ch = {k: [] for k in ("t", "pos", "vel", "cmd", "stage")}
    t = [0.0]

    def row(p, v, u, stage):
        ch["t"].append(t[0])
        ch["pos"].append(p)
        ch["vel"].append(v)
        ch["cmd"].append(u)
        ch["stage"].append(float(stage))
        t[0] += dt
    for _ in range(25):
        row(lo, 0.0, hold(lo), 0)
    at = lo
    for k in range(legs):
        d = 1.0 if k % 2 == 0 else -1.0
        v = speed * (1 if k < 2 else 2)
        end = hi if d > 0 else lo
        age = 0.0
        while (end - at) * d > 0:
            now = v * min(1.0, age / 0.5)                     # the governor reaches its speed in half a second
            cost = ks + kv * now + (rub(at) if rub else 0.0)
            row(at, d * now + rnd.gauss(0, 0.02 * v), hold(at) + d * cost + rnd.gauss(0, noise), 2)
            at += d * max(now, 0.02 * v) * dt
            age += dt
        at = end
        for _ in range(15):
            row(at, 0.0, hold(at), 1)
    doc = {"test": "system_id", "channels": ch, "meta": {"lo": lo, "hi": hi}, "saved": "20261224-193000"}
    if applied:
        ch["volts0"] = list(ch["cmd"])
    if others is not None:
        doc["others"] = others
    return doc


COS = lambda r: 1.8 * math.cos(r - 1.0)     # noqa: E731  an arm level at a reading of 1.0, 1.8 V to hold it there


class Reading(unittest.TestCase):
    def test_the_average_of_up_and_down_is_the_hold(self):
        m = holdmap.measure(run(COS, noise=0.03))
        self.assertTrue(m["ok"], m)
        self.assertEqual(m["pairs"], 2)
        self.assertEqual(m["volts"], "applied")
        self.assertGreater(m["cover"], 0.8)     # all but each sweep's first half second, while it speeds up
        worst = max(abs(v - COS(r)) for r, v in m["points"])
        self.assertLess(worst, 0.05)
        # What moving cost at the slow sweeps' speed: friction and back-EMF's share.
        self.assertAlmostEqual(m["moving_v"], 0.3 + 1.2 * 0.25, delta=0.03)
        self.assertLess(m["noise_v"], 0.05)

    def test_the_volts_asked_stand_in_when_the_spark_s_were_not_read(self):
        m = holdmap.measure(run(COS, applied=False))
        self.assertTrue(m["ok"])
        self.assertEqual(m["volts"], "asked")

    def test_a_short_run_makes_a_coarser_map_not_a_noisy_one(self):
        fine, coarse = holdmap.measure(run(COS, speed=0.1)), holdmap.measure(run(COS, speed=0.6))
        self.assertGreater(len(fine["points"]), len(coarse["points"]))
        self.assertGreaterEqual(len(coarse["points"]), holdmap.MIN_POINTS)
        self.assertLess(max(abs(v - COS(r)) for r, v in coarse["points"]), 0.04)

    def test_a_run_that_stopped_early_says_why(self):
        self.assertIn("too short", holdmap.measure({"channels": {}})["why"])
        one_way = holdmap.measure(run(COS, legs=1))
        self.assertFalse(one_way["ok"])
        self.assertIn("one each way", one_way["why"])

    def test_where_the_others_stood_is_kept(self):
        m = holdmap.measure(run(COS, others={"Elbow": [0.50, 0.54], "Wrist": [None, 1.0]}))
        self.assertAlmostEqual(m["others"]["Elbow"], 0.52)
        self.assertEqual(m["others"]["Wrist"], 1.0)


class Comparing(unittest.TestCase):
    def test_a_shape_that_is_right_matches(self):
        f = holdmap.against(holdmap.measure(run(COS, noise=0.03)), COS)
        self.assertEqual(f["verdict"], "match")
        self.assertAlmostEqual(f["scale"], 1.0, delta=0.03)

    def test_a_weight_typed_light_is_one_factor(self):
        f = holdmap.against(holdmap.measure(run(COS)), lambda r: COS(r) / 1.25)
        self.assertEqual(f["verdict"], "scale")
        self.assertAlmostEqual(f["scale"], 1.25, delta=0.03)
        self.assertLess(f["scaled_miss"], 0.05)
        self.assertGreater(f["miss"], 0.3)

    def test_a_spring_the_shape_does_not_have_is_a_different_form(self):
        spring = lambda r: COS(r) - 0.5 * (r - 0.1)      # noqa: E731  pulls harder the further it goes
        f = holdmap.against(holdmap.measure(run(spring)), COS)
        self.assertEqual(f["verdict"], "form")

    def test_the_same_volts_more_everywhere_is_an_offset(self):
        # A lift that steps, with more on its carriage than typed: every stretch is up by the same volts.
        step = lambda r: 0.4 if r < 1.0 else 1.0           # noqa: E731
        f = holdmap.against(holdmap.measure(run(lambda r: step(r) + 0.3, noise=0.01)), step)
        self.assertEqual(f["verdict"], "offset")
        self.assertAlmostEqual(f["offset"], 0.3, delta=0.03)
        self.assertLess(f["offset_miss"], 0.05)
        # And a factor is still a factor, when that is what fits.
        g = holdmap.against(holdmap.measure(run(lambda r: 1.5 * step(r), noise=0.01)), step)
        self.assertEqual(g["verdict"], "scale")

    def test_three_times_the_volts_is_not_a_factor(self):
        f = holdmap.against(holdmap.measure(run(COS)), lambda r: COS(r) / 3.0)
        self.assertEqual(f["verdict"], "far")

    def test_nothing_to_compare_with_is_none(self):
        self.assertIsNone(holdmap.against(holdmap.measure(run(COS)), lambda r: None))


class Dragging(unittest.TestCase):
    def test_a_place_that_rubs_is_named(self):
        rub = lambda r: 0.5 if 1.2 <= r <= 1.4 else 0.0      # noqa: E731
        m = holdmap.measure(run(COS, rub=rub, noise=0.02))
        spots = holdmap.drag_spots(m)
        self.assertEqual(len(spots), 1, spots)
        self.assertAlmostEqual(spots[0]["from"], 1.2, delta=0.06)
        self.assertAlmostEqual(spots[0]["to"], 1.4, delta=0.06)
        self.assertAlmostEqual(spots[0]["extra"], 0.5, delta=0.08)
        # Friction is the same both ways, so the hold is still read right through it.
        self.assertLess(max(abs(v - COS(r)) for r, v in m["points"]), 0.08)

    def test_even_friction_is_no_spot(self):
        self.assertEqual(holdmap.drag_spots(holdmap.measure(run(COS, noise=0.03))), [])


class Lifts(unittest.TestCase):
    def lift(self):
        # Continuous: the carriage moves first, then the middle section lifts with it.
        return liftrig.Lift([{"name": "middle", "travel_m": 0.6, "mass_kg": 3.0},
                             {"name": "carriage", "travel_m": 0.6, "mass_kg": 4.0}], "continuous")

    def hold(self, lift, per_n=0.02):
        return lambda r: per_n * lift.hold_force(max(0.0, min(lift.total(), r)))

    def test_the_handoff_is_found_where_the_rigging_says(self):
        lift = self.lift()
        m = holdmap.measure(run(self.hold(lift), lo=0.06, hi=1.14, noise=0.01))
        got = holdmap.lift_steps(m, lift, 1.0, 0.0)
        self.assertTrue(got["ok"], got)
        self.assertEqual(len(got["pairs"]), 1)
        self.assertAlmostEqual(got["pairs"][0]["found"], lift.handoffs()[0], delta=0.03)

    def test_a_travel_typed_wrong_shows_as_a_step_nothing_explains(self):
        lift = self.lift()
        typed = liftrig.Lift([{"name": "middle", "travel_m": 0.9, "mass_kg": 3.0},
                              {"name": "carriage", "travel_m": 0.3, "mass_kg": 4.0}], "continuous")
        m = holdmap.measure(run(self.hold(lift), lo=0.06, hi=1.14, noise=0.01))
        got = holdmap.lift_steps(m, typed, 1.0, 0.0)
        self.assertFalse(got["ok"])
        self.assertIsNone(got["pairs"][0]["found"])
        self.assertEqual(len(got["extra"]), 1)

    def test_readings_in_inches_come_back_in_inches(self):
        lift, k = self.lift(), 39.3701
        hold = self.hold(lift)
        m = holdmap.measure(run(lambda r: hold((r - 2.0) / k), lo=2.0 + 0.06 * k, hi=2.0 + 1.14 * k, speed=0.25 * k, kv=1.2 / k, noise=0.01))
        got = holdmap.lift_steps(m, lift, k, 2.0)
        self.assertTrue(got["ok"], got)
        self.assertAlmostEqual(got["pairs"][0]["found"], 2.0 + 0.6 * k, delta=1.5)

    def test_a_handoff_the_run_never_reached_is_not_missing(self):
        lift = self.lift()
        m = holdmap.measure(run(self.hold(lift), lo=0.05, hi=0.5, speed=0.08, noise=0.01))
        self.assertTrue(m["ok"], m)
        got = holdmap.lift_steps(m, lift, 1.0, 0.0)
        self.assertEqual(got["pairs"], [])
        self.assertTrue(got["ok"])


class Tables(unittest.TestCase):
    def test_alone_it_is_the_map_over_the_window(self):
        m = holdmap.measure(run(COS))
        t = holdmap.table(m)
        self.assertEqual((t["unit"], t["source"], len(t["volts"])), ("V", "measured", 33))
        self.assertNotIn("with", t)
        for r in (0.3, 1.0, 1.7):
            self.assertAlmostEqual(mechshape.table_volts(t, r), COS(r), delta=0.04)
        # Beyond the window it holds the last place it measured.
        self.assertAlmostEqual(mechshape.table_volts(t, 5.0), t["volts"][-1])

    def test_with_a_shape_the_measurement_wins_where_it_reached(self):
        # The shape: the right form, typed 20% light, over a travel wider than the run's window.
        pred = {"unit": "V", "from": 0.0, "to": 2.0, "volts": [COS(2.0 * k / 32) / 1.2 for k in range(33)], "inputs": "abc"}
        t = holdmap.table(holdmap.measure(run(COS)), pred)
        self.assertEqual((t["from"], t["to"], t["source"], t["inputs"]), (0.0, 2.0, "measured", "abc"))
        self.assertAlmostEqual(t["scale"], 1.2, delta=0.03)
        for r in (0.0, 0.4, 1.0, 1.6, 2.0):      # the ends are outside the window: the scaled shape carries on
            self.assertAlmostEqual(mechshape.table_volts(t, r), COS(r), delta=0.05, msg=r)

    def test_a_spring_is_kept_and_carried_past_the_window(self):
        spring = lambda r: COS(r) + 0.6                  # noqa: E731  a constant-force spring the shape lacks
        pred = {"unit": "V", "from": 0.0, "to": 2.0, "volts": [COS(2.0 * k / 32) for k in range(33)]}
        t = holdmap.table(holdmap.measure(run(spring)), pred)
        for r in (0.4, 1.0, 1.6):
            self.assertAlmostEqual(mechshape.table_volts(t, r), spring(r), delta=0.05, msg=r)

    def test_the_other_mechanism_s_rows_are_corrected_the_same(self):
        # Rows for another mechanism at 0, 1 and 2: each row the cosine times a different weight.
        rows = [[w * COS(2.0 * k / 32) for k in range(33)] for w in (0.5, 1.0, 1.5)]
        pred = {"unit": "V", "from": 0.0, "to": 2.0, "with": "Elbow", "with_from": 0.0, "with_to": 2.0, "volts": rows}
        # Measured with the other at 1.0 (the middle row), and everything 10% heavier than typed.
        t = holdmap.table(holdmap.measure(run(lambda r: 1.1 * COS(r))), pred, other=1.0)
        self.assertEqual(len(t["volts"]), 3)
        self.assertAlmostEqual(mechshape.table_volts(t, 0.8, 1.0), 1.1 * COS(0.8), delta=0.04)
        self.assertAlmostEqual(mechshape.table_volts(t, 0.8, 2.0), 1.1 * 1.5 * COS(0.8), delta=0.06)
        self.assertAlmostEqual(mechshape.table_volts(t, 0.8, 0.0), 1.1 * 0.5 * COS(0.8), delta=0.06)

    def test_an_offset_is_carried_past_the_window_as_it_is(self):
        step = lambda r: 0.4 if r < 1.0 else 1.0           # noqa: E731
        pred = {"unit": "V", "from": 0.0, "to": 2.0, "volts": [step(2.0 * k / 32) for k in range(33)]}
        t = holdmap.table(holdmap.measure(run(lambda r: step(r) + 0.3, noise=0.01)), pred)
        self.assertEqual(t["scale"], 1.0)
        for r in (0.0, 0.5, 1.5, 2.0):
            self.assertAlmostEqual(mechshape.table_volts(t, r), step(r) + 0.3, delta=0.05, msg=r)

    def test_a_factor_that_is_no_factor_is_not_spread_to_the_other_rows(self):
        pred = {"unit": "V", "from": 0.0, "to": 2.0, "volts": [COS(2.0 * k / 32) / 3.0 for k in range(33)]}
        t = holdmap.table(holdmap.measure(run(COS)), pred)
        self.assertEqual(t["scale"], 1.0)
        self.assertAlmostEqual(mechshape.table_volts(t, 1.0), COS(1.0), delta=0.04)


def lift_run(hold, rub=None, lo=0.05, hi=0.95, vmax=1.0, frac=0.15, ks=0.15, kv=9.0, ka=0.35, loop=0.02):
    """A lift with inertia, measured as the robot measures it: the speed governed through four sweeps
    (an integral takes up whatever holds it), a hold after each, then quick steps each way."""
    h = 0.001
    rows = {k: [] for k in ("t", "pos", "vel", "cmd", "volts0", "stage", "loop", "batt", "spos", "svel")}
    s = {"x": lo, "v": 0.0, "n": 0}

    def row(u, stage):
        for _ in range(int(round(loop / h))):
            x, v = s["x"], s["v"]
            net = u - hold(x) - kv * v
            drag = ks + (rub(x) if rub else 0.0)
            if v == 0 and abs(net) <= drag:
                continue
            nv = v + (net - drag * math.copysign(1, v if v else net)) / ka * h
            s["v"] = 0.0 if v and nv * v < 0 else nv
            s["x"] = x + s["v"] * h
        for key, val in (("t", s["n"] * loop), ("pos", s["x"]), ("vel", s["v"]), ("cmd", u), ("volts0", u), ("stage", stage),
                         ("loop", s["n"]), ("batt", 12.3), ("spos", s["x"]), ("svel", s["v"])):
            rows[key].append(val)
        s["n"] += 1

    def rest():
        for _ in range(30):
            row(hold(s["x"]), 1)
    rest()
    for k, f in enumerate((frac, frac, 2 * frac, 2 * frac)):
        d = 1.0 if k % 2 == 0 else -1.0
        took = hold(s["x"])
        while (hi - s["x"] if d > 0 else s["x"] - lo) > 0:
            err = d * f * vmax - s["v"]
            took += 60.0 * err * loop
            row(took + 5.0 * err, 2)
        rest()
    for d in (1.0, -1.0):
        base = hold(s["x"])
        for _ in range(10):
            row(base + d * 3.0, 3)
        rest()
    return {"test": "system_id", "outcome": "DONE", "env": "BLOCKS", "channels": rows,
            "notes": ["system: Lift (ELEVATOR, meters)", "motor 0: practice (driven)"],
            "meta": {"min": 0.0, "max": 1.0, "lo": lo, "hi": hi, "vmax": vmax}}


class TheMeasuringRunsOwnReport(unittest.TestCase):
    """The run's report says so itself when one gain can't follow the hold, or it drags somewhere."""

    def report(self, doc):
        reg = autotune.PracticeSystemRunner("Lift", "ELEVATOR", gains={"kP": 2.0}, spark=True).registered()
        return systems.id_report(doc, None, reg, {"motor": "NEO V1.1", "limit_a": 40, "count": 1, "controller": "SPARK MAX"})

    def titles(self, rep):
        return [f["title"] for f in rep["findings"]]

    def test_an_even_lift_gets_no_word_about_it(self):
        rep = self.report(lift_run(lambda x: 0.45))
        self.assertLess(rep["hold_map"]["miss"], 0.08, rep["summary"])
        self.assertEqual(rep["hold_map"]["spots"], [])
        self.assertFalse([t for t in self.titles(rep) if "misses what holds" in t or "drags" in t], self.titles(rep))

    def test_a_lift_whose_load_is_handed_over_is_told_one_kg_misses(self):
        rep = self.report(lift_run(lambda x: 0.4 if x < 0.5 else 1.0))
        self.assertGreater(rep["hold_map"]["miss"], 0.2)
        said = [f for f in rep["findings"] if f["title"].startswith("One kG misses what holds Lift by up to")]
        self.assertEqual(len(said), 1, self.titles(rep))
        self.assertIn("Shape and limits", said[0]["why"])

    def test_a_place_that_rubs_is_named_in_its_units(self):
        rep = self.report(lift_run(lambda x: 0.45, rub=lambda x: 0.5 if 0.6 <= x <= 0.75 else 0.0))
        said = [t for t in self.titles(rep) if t.startswith("Lift drags between")]
        self.assertEqual(len(said), 1, self.titles(rep))
        self.assertIn("meters", said[0])
        spot = rep["hold_map"]["spots"][0]
        self.assertAlmostEqual(spot["from"], 0.6, delta=0.05)
        self.assertAlmostEqual(spot["to"], 0.75, delta=0.05)


HEAVY = {"kind": "pivot", "motor": "NEO", "count": 1, "ratio": 100, "arm_length_m": 0.6, "load_kg": 12.0}


def says(settings, reg, name, others=None):
    """What the shape predicts ``name`` takes to hold at a reading, the others where ``others`` has them."""
    t = mechshape.hold_table(mechshape.Shape(name, settings, reg), reg, others)
    return lambda r: mechshape.table_volts(t, r, (others or {}).get(t.get("with")))


class WithAShape(unittest.TestCase):
    def test_an_arm_that_weighs_what_was_typed_matches_its_shape(self):
        settings, reg = {"Arm": arm(physics=HEAVY, min=-1.0, max=1.4)}, {"Arm": RAD}
        m = holdmap.measure(run(says(settings, reg, "Arm"), lo=-0.88, hi=1.28, noise=0.02))
        got = mechshape.measured("Arm", {"systems": settings}, reg, m, "2026-12-24")
        self.assertTrue(got["ok"])
        self.assertEqual((got["fit"]["verdict"], got["unplaced"], got["steps"], got["when"]), ("match", [], None, "2026-12-24"))
        t = got["table"]
        self.assertEqual((t["source"], t["measured"], t["from"], t["to"]), ("measured", "2026-12-24", -1.0, 1.4))
        self.assertEqual(len(got["predicted"]), len(got["points"]))

    def test_a_weight_typed_light_is_a_factor_and_the_table_is_the_truth(self):
        settings, reg = {"Arm": arm(physics=HEAVY, min=-1.0, max=1.4)}, {"Arm": RAD}
        typed = says(settings, reg, "Arm")
        got = mechshape.measured("Arm", {"systems": settings}, reg, holdmap.measure(run(lambda r: 1.3 * typed(r), lo=-0.88, hi=1.28)))
        self.assertEqual(got["fit"]["verdict"], "scale")
        self.assertAlmostEqual(got["fit"]["scale"], 1.3, delta=0.03)
        self.assertNotIn("measured", got["table"])           # no date known, none written
        for r in (-1.0, 0.0, 1.4):
            self.assertAlmostEqual(mechshape.table_volts(got["table"], r), 1.3 * typed(r), delta=0.06, msg=r)

    def test_a_run_that_did_not_say_where_the_elbow_stood_is_not_compared(self):
        elbow = {"physics": {"kind": "pivot", "motor": "NEO", "count": 1, "ratio": 60, "arm_length_m": 0.4, "load_kg": 6.0},
                 "shape": {"type": "arm", "on": "Shoulder", "length_m": 0.5}}
        settings = {"Shoulder": arm(physics=HEAVY), "Elbow": elbow}
        reg = {"Shoulder": dict(RAD, min=-0.5, max=1.6), "Elbow": dict(RAD, min=-2.0, max=2.0)}
        at = {"Elbow": 1.2}
        doc = run(says(settings, reg, "Shoulder", at), lo=-0.4, hi=1.5)
        blind = mechshape.measured("Shoulder", {"systems": settings}, reg, holdmap.measure(doc))
        self.assertEqual((blind["unplaced"], blind["fit"], blind["table"]), (["Elbow"], None, None))
        # With the elbow's place recorded, the same run matches, and every row of the table is corrected.
        doc["others"] = {"Elbow": [1.2, 1.2]}
        seen = mechshape.measured("Shoulder", {"systems": settings}, reg, holdmap.measure(doc))
        self.assertEqual((seen["unplaced"], seen["fit"]["verdict"]), ([], "match"))
        self.assertEqual((seen["table"]["with"], len(seen["table"]["volts"])), ("Elbow", mechshape.TABLE_M))

    def test_a_rider_too_light_to_matter_does_not_stand_in_the_way(self):
        feather = {"physics": {"kind": "pivot", "motor": "NEO", "count": 1, "ratio": 60, "arm_length_m": 0.1, "load_kg": 0.05},
                   "shape": {"type": "arm", "on": "Shoulder", "length_m": 0.1}}
        settings = {"Shoulder": arm(physics=HEAVY), "Elbow": feather}
        reg = {"Shoulder": dict(RAD, min=-0.5, max=1.6), "Elbow": dict(RAD, min=-2.0, max=2.0)}
        got = mechshape.measured("Shoulder", {"systems": settings}, reg,
                                 holdmap.measure(run(says(settings, reg, "Shoulder"), lo=-0.4, hi=1.5)))
        self.assertEqual(got["unplaced"], [])
        self.assertEqual(got["fit"]["verdict"], "match")

    def test_a_continuous_lift_s_handoff_is_looked_for(self):
        heavy = {"rigging": "continuous", "stages": [{"name": "inner", "travel_m": 0.5, "mass_kg": 6.0},
                                                    {"name": "carriage", "travel_m": 0.5, "mass_kg": 3.0}]}
        fast = {"kind": "elevator", "motor": "NEO", "count": 2, "ratio": 5, "load_kg": 5.0, "spool_diameter_m": 0.05}
        settings, reg = {"Lift": lift(heavy, physics=fast)}, {"Lift": METERS}
        shape = mechshape.Shape("Lift", settings, reg)
        hold = lambda r: shape.hold_volts([max(0.0, min(1.0, r))])[0]     # noqa: E731
        got = mechshape.measured("Lift", {"systems": settings}, reg, holdmap.measure(run(hold, lo=0.05, hi=0.95, speed=0.15, noise=0.01)))
        self.assertTrue(got["steps"]["ok"], got["steps"])
        self.assertAlmostEqual(got["steps"]["pairs"][0]["found"], 0.5, delta=0.03)
        self.assertEqual(got["fit"]["verdict"], "match")

    def test_without_a_motor_typed_the_measurement_stands_alone(self):
        bare = arm()
        bare["physics"] = {"kind": "pivot", "arm_length_m": 0.6, "load_kg": 3.0}
        got = mechshape.measured("Arm", {"systems": {"Arm": bare}}, {"Arm": RAD}, holdmap.measure(run(COS)), "2026-12-24")
        self.assertIsNone(got["fit"])
        self.assertEqual((got["table"]["source"], got["table"]["measured"]), ("measured", "2026-12-24"))
        self.assertAlmostEqual(got["table"]["from"], 0.1, delta=0.1)

    def test_a_run_with_no_map_says_why(self):
        got = mechshape.measured("Arm", {"systems": {"Arm": arm()}}, {"Arm": RAD}, holdmap.measure(run(COS, legs=1)))
        self.assertFalse(got["ok"])
        self.assertIn("one each way", got["why"])

    def test_the_way_back_to_the_shape_s_table(self):
        entry = arm(physics=HEAVY, min=-1.0, max=1.4)
        entry["gravity"] = {"unit": "V", "from": -1.0, "to": 1.4, "volts": [0.5, 0.5], "source": "measured"}
        saved = {"systems": {"Arm": entry}}
        paths = lambda edits: [tuple(e["path"]) for e in edits]      # noqa: E731
        self.assertNotIn(("systems", "Arm", "gravity"), paths(mechshape.save_edits(saved, saved, {"Arm": RAD})))
        back = mechshape.save_edits(saved, saved, {"Arm": RAD}, replace=("Arm",))
        self.assertIn(("systems", "Arm", "gravity"), paths(back))
        self.assertEqual(next(e for e in back if e["path"][-1] == "gravity")["value"]["source"], "shape")


class TheRunsOnTheLaptop(unittest.TestCase):
    """Which saved run the page reads, and what a run keeps for it."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for p in (mock.patch.object(runs, "RUNS", d.name), mock.patch.dict(runs._SUMMARIES, clear=True),
                  mock.patch.dict(runs._INDEX, {"loaded_for": None, "dirty": False}),
                  mock.patch.dict(server._HOLD_MAPS, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.stamp = 0

    def keep(self, doc, robot="Peashooter", system="Arm", env="BLOCKS", practice=False, test="system_id"):
        self.stamp += 1
        doc = dict(doc, test=test, env=env, robot={"name": robot}, notes=[f"system: {system} (PIVOT, rad)"], outcome="DONE")
        with mock.patch.object(runs.time, "strftime", lambda *_: f"20261224-1930{self.stamp:02d}"):
            return os.path.basename(runs.save(doc, {"summary": ""}, {}, practice=practice))

    def test_the_newest_real_run_of_that_mechanism_on_that_robot(self):
        first = self.keep(run(COS))
        mine = self.keep(run(COS))
        self.keep(run(COS), robot="Black team")
        self.keep(run(COS), system="Lift")
        self.keep(run(COS), env="SIM")
        self.keep(run(COS), practice=True)
        self.keep(run(COS), test="system_step")
        got = runs.newest("system_id", robot="Peashooter", system="Arm", limit=4)
        self.assertEqual([s["file"] for s in got], [mine, first])
        self.assertEqual(len(runs.newest("system_id", robot="Peashooter", system="Arm")), 1)
        self.assertEqual(len(runs.newest("system_id", real=False, limit=20)), 6)

    def project(self, data, name="Peashooter"):
        for key, value in (("project", types.SimpleNamespace(name=name, data={"slothtune.json": data})), ("link", None)):
            p = mock.patch.object(server.S, key, value)
            p.start()
            self.addCleanup(p.stop)

    def test_the_page_gets_the_newest_run_that_has_a_map(self):
        settings = {"Arm": arm(physics=HEAVY, units="rad", min=-1.0, max=1.4)}
        typed = says(settings, {"Arm": RAD}, "Arm")
        good = self.keep(run(lambda r: 1.3 * typed(r), lo=-0.88, hi=1.28))
        self.keep(run(typed, lo=-0.88, hi=1.28, legs=1))          # a later one that stopped before its sweeps
        self.keep(run(typed, lo=-0.88, hi=1.28), env="SIM")       # and the simulator's, which is never the robot's
        self.project({"systems": settings})
        out = server.api_systems_shape({"name": "Arm", "kind": "PIVOT", "units": "rad"})
        m = out["measured"]
        self.assertTrue(m["ok"], m)
        self.assertEqual((m["file"], m["when"], m["fit"]["verdict"]), (good, "2026-12-24", "scale"))
        self.assertEqual((m["table"]["source"], m["table"]["measured"]), ("measured", "2026-12-24"))
        self.assertIsNone(out["saved_measured"])
        # Another robot's project never sees it.
        self.project({"systems": settings}, name="Black team")
        self.assertIsNone(server.api_systems_shape({"name": "Arm", "kind": "PIVOT", "units": "rad"})["measured"])

    def test_the_way_back_is_asked_with_the_save(self):
        entry = arm(physics=HEAVY, units="rad", min=-1.0, max=1.4)
        entry["gravity"] = {"unit": "V", "from": -1.0, "to": 1.4, "volts": [0.5, 0.5], "source": "measured", "measured": "2026-12-20"}
        self.project({"systems": {"Arm": entry}})
        paths = lambda out: [tuple(e["path"]) for e in out["edits"]]     # noqa: E731
        kept = server.api_systems_shape({"name": "Arm", "kind": "PIVOT", "units": "rad", "save": True})
        self.assertEqual((kept["saved_table"], kept["saved_measured"]), ("measured", "2026-12-20"))
        self.assertNotIn(("systems", "Arm", "gravity"), paths(kept))
        back = server.api_systems_shape({"name": "Arm", "kind": "PIVOT", "units": "rad", "save": True, "table": "shape"})
        self.assertIn(("systems", "Arm", "gravity"), paths(back))

    def test_a_run_keeps_where_the_others_stood(self):
        before = [{"index": 0, "name": "Shoulder", "position": 0.2}, {"index": 1, "name": "Elbow", "position": 1.20},
                  {"index": 2, "name": "Wrist", "position": float("nan")}]
        after = [{"index": 0, "name": "Shoulder", "position": 1.4}, {"index": 1, "name": "Elbow", "position": 1.26},
                 {"index": 2, "name": "Wrist", "position": 0.5}]
        self.assertEqual(server.others_stood(before, after, 0), {"Elbow": [1.20, 1.26], "Wrist": [None, 0.5]})
        self.assertEqual(server.others_stood(before, after, "1.0"), {"Shoulder": [0.2, 1.4], "Wrist": [None, 0.5]})
        with open(server.__file__, encoding="utf-8") as fh:
            src = fh.read()
        body = src[src.index("    def run_test_sync("):src.index("S = Session()")]
        self.assertIn('doc["others"] = others_stood(before, self.link.systems(), (args or {}).get("system"))', body)
        self.assertLess(body.index('doc["others"] = others_stood('), body.index("runs.save(doc, rep, gains)"))


if __name__ == "__main__":
    unittest.main()
