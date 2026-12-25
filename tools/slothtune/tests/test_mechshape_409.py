"""A mechanism's shape: its drawing, holding volts and keep-out limits (decisions 409, 410, 413)."""

import copy
import json
import math
import os
import types
import unittest
from unittest import mock

from slothtune import mechanics, mechshape as ms, server, systems, yagslcfg

G = mechanics.G_ACCEL
RAD = {"kind": "PIVOT", "units": "rad"}
METERS = {"kind": "ELEVATOR", "units": "m"}
FRAME = {"front_m": 0.4, "back_m": 0.4, "top_m": 0.2, "reach_m": 0.5, "height_m": 1.5}


def arm(shape=None, **entry):
    out = {"physics": {"kind": "pivot", "motor": "NEO", "count": 1, "ratio": 100, "arm_length_m": 0.6, "load_kg": 3.0},
           "shape": dict({"type": "arm", "pivot_m": [0.1, 0.5], "length_m": 0.7, "level_at": 0.0, "sign": 1}, **(shape or {}))}
    out.update(entry)
    return out


def lift(shape=None, **entry):
    out = {"physics": {"kind": "elevator", "motor": "NEO", "count": 2, "ratio": 10, "load_kg": 5.0,
                       "spool_diameter_m": 0.04, "cascade": True},
           "shape": dict({"type": "lift", "base_m": [0.0, 0.2], "rigging": "cascade", "bottom_at": 0.0, "load_kg": 1.0,
                          "stages": [{"name": "inner", "travel_m": 0.5, "mass_kg": 2.0},
                                     {"name": "carriage", "travel_m": 0.5, "mass_kg": 3.0}]}, **(shape or {}))}
    out.update(entry)
    return out


def fourbar(shape=None):
    return {"physics": {"kind": "pivot", "motor": "NEO", "count": 1, "ratio": 100, "arm_length_m": 0.3, "load_kg": 2.0},
            "shape": dict({"type": "fourbar", "pivot_m": [0.0, 0.4], "crank_m": 0.3, "coupler_m": 0.2, "rocker_m": 0.3,
                           "ground_m": [0.0, 0.2], "branch": -1, "level_at": 0.0, "sign": 1,
                           "masses": [{"link": "coupler", "kg": 2.0, "along_m": 0.1}]}, **(shape or {}))}


def applied(saved, edits):
    """The file after a save wrote these edits."""
    after = copy.deepcopy(saved)
    for e in edits:
        at = after
        for k in e["path"][:-1]:
            at = at.setdefault(k, {})
        at[e["path"][-1]] = e["value"]
    return after


class SimpleArm(unittest.TestCase):
    def test_the_curve_is_a_cosine_and_its_level_volts_are_the_feedforwards(self):
        entry, reg = arm(), {"Arm": RAD}
        curve = ms.hold_curve(ms.Shape("Arm", {"Arm": entry}, reg), reg)
        want = mechanics.feedforward(systems.physics(entry, "PIVOT"))["kG"]
        self.assertEqual((curve["unit"], curve["plain"]["gain"], curve["joint"]), ("V", "kCos", "Arm"))
        self.assertAlmostEqual(curve["plain"]["value"], want, places=9)
        self.assertLess(curve["plain"]["miss"], 1e-9)
        self.assertTrue(curve["plain"]["ok"])
        self.assertEqual(len(curve["points"]), ms.SWEEP)
        for reading, volts in curve["points"]:
            self.assertAlmostEqual(volts, want * math.cos(reading), places=9)

    def test_its_limits_set_the_sweep(self):
        reg = {"Arm": dict(RAD, min=-0.5, max=1.2)}
        curve = ms.hold_curve(ms.Shape("Arm", {"Arm": arm()}, reg), reg)
        self.assertEqual((curve["from"], curve["to"], curve["limited"]), (-0.5, 1.2, True))
        saved = ms.hold_curve(ms.Shape("Arm", {"Arm": arm(min=0.0, max=1.0)}, reg), reg)
        self.assertEqual((saved["from"], saved["to"]), (0.0, 1.0))        # slothtune.json's own over the code's

    def test_a_larger_reading_that_lowers_it(self):
        reg = {"Arm": RAD}
        shape = ms.Shape("Arm", {"Arm": arm({"sign": -1})}, reg)
        tip = shape.body(shape.to_q([0.5]))[0]["b"]
        self.assertLess(tip[1], 0.5)
        plain = ms.hold_curve(shape, reg)["plain"]
        self.assertLess(plain["value"], 0)              # volts toward a larger reading: here that is down
        self.assertLess(plain["miss"], 1e-9)

    def test_degrees_and_a_reading_that_is_not_zero_when_level(self):
        shape = ms.Shape("Arm", {"Arm": arm({"level_at": 30.0})}, {"Arm": {"kind": "PIVOT", "units": "deg"}})
        level = shape.body(shape.to_q([30.0]))[0]
        self.assertAlmostEqual(level["b"][0], 0.8)
        self.assertAlmostEqual(level["b"][1], 0.5)
        up = shape.body(shape.to_q([120.0]))[0]
        self.assertAlmostEqual(up["b"][0], 0.1)
        self.assertAlmostEqual(up["b"][1], 1.2)

    def test_its_own_masses_replace_the_physics_load(self):
        shape = ms.Shape("Arm", {"Arm": arm({"masses": [{"kg": 2.0, "along_m": 0.35},
                                                        {"kg": 1.0, "along_m": 0.7, "off_m": 0.05}]})}, {"Arm": RAD})
        self.assertAlmostEqual(shape.hold([0.0])[0], G * (2.0 * 0.35 + 1.0 * 0.7))
        self.assertEqual(len(shape.masses_at([0.0])), 2)

    def test_without_a_motor_it_speaks_in_newton_meters(self):
        entry = {"shape": {"type": "arm", "pivot_m": [0, 0.5], "length_m": 0.7, "masses": [{"kg": 2.0, "along_m": 0.5}]}}
        reg = {"Arm": RAD}
        curve = ms.hold_curve(ms.Shape("Arm", {"Arm": entry}, reg), reg)
        self.assertEqual(curve["unit"], "N m")
        self.assertIsNone(curve["plain"]["ok"])
        self.assertAlmostEqual(curve["plain"]["value"], G * 2.0 * 0.5)
        self.assertIsNone(ms.hold_table(ms.Shape("Arm", {"Arm": entry}, reg), reg))

    def test_before_its_code_exists_it_reads_in_degrees_and_says_so(self):
        shape = ms.Shape("Arm", {"Arm": arm()})
        self.assertEqual(shape.units, ["deg"])
        self.assertIn("isn't in the robot's code yet", shape.notes[0])
        self.assertAlmostEqual(shape.to_q([90.0])[0], math.pi / 2)

    def test_a_shape_typed_in_degrees_follows_the_code_into_radians(self):
        planned = arm({"level_at": 30.0, "units": "deg"})
        before = ms.Shape("Arm", {"Arm": planned})
        after = ms.Shape("Arm", {"Arm": planned}, {"Arm": RAD})
        self.assertEqual((before.units, after.units), (["deg"], ["rad"]))
        self.assertAlmostEqual(after._zero(0), math.radians(30.0))
        self.assertIn("typed in deg and its code reads rad", after.notes[0])
        self.assertAlmostEqual(before.body(before.to_q([75.0]))[0]["b"][1], after.body(after.to_q([math.radians(75.0)]))[0]["b"][1])
        same = ms.Shape("Arm", {"Arm": arm({"units": "rad"})}, {"Arm": RAD})
        self.assertEqual(same.notes, [])

    def test_the_plain_law_has_its_own_line_to_draw(self):
        reg = {"Arm": RAD}
        curve = ms.hold_curve(ms.Shape("Arm", {"Arm": arm()}, reg), reg)
        self.assertEqual(len(curve["plain"]["points"]), len(curve["points"]))
        for (r, v), (r2, v2) in zip(curve["points"], curve["plain"]["points"]):
            self.assertEqual(r, r2)
            self.assertAlmostEqual(v, v2)

    def test_what_does_not_read_says_what_to_fix(self):
        for bad, word in (({"length_m": 0}, "length_m"), ({"pivot_m": [1]}, "pivot_m"), ({"sign": 2}, "sign"),
                          ({"masses": [3]}, "mass")):
            with self.assertRaises(ms.ShapeError) as e:
                ms.Shape("Arm", {"Arm": arm(bad)}, {"Arm": RAD})
            self.assertIn(word, str(e.exception))
        with self.assertRaises(ms.ShapeError) as e:
            ms.Shape("Arm", {"Arm": {}}, {"Arm": RAD})
        self.assertIn("no shape yet", str(e.exception))


class Lifts(unittest.TestCase):
    def test_a_cascade_holds_with_one_number_the_existing_feedforward_agrees_with(self):
        entry, reg = lift(), {"Lift": METERS}
        shape = ms.Shape("Lift", {"Lift": entry}, reg)
        curve = ms.hold_curve(shape, reg)
        # Both sections rise together: the inner one half as fast, so it counts half.
        want = mechanics.feedforward(dict(systems.physics(entry, "ELEVATOR"), gravity_kg=2.0 * 0.5 + 3.0 + 1.0))["kG"]
        self.assertEqual((curve["unit"], curve["plain"]["gain"]), ("V", "kG"))
        self.assertAlmostEqual(curve["plain"]["value"], want, places=9)
        self.assertLess(curve["plain"]["miss"], 1e-9)
        self.assertEqual(len(curve["steps"]), 1)
        self.assertEqual((curve["from"], curve["to"]), (0.0, 1.0))

    def test_a_continuous_one_holds_with_a_step_at_the_handoff(self):
        reg = {"Lift": METERS}
        heavy = {"rigging": "continuous", "stages": [{"name": "inner", "travel_m": 0.5, "mass_kg": 6.0},
                                                    {"name": "carriage", "travel_m": 0.5, "mass_kg": 3.0}]}
        fast = {"kind": "elevator", "motor": "NEO", "count": 2, "ratio": 5, "load_kg": 5.0, "spool_diameter_m": 0.05}
        shape = ms.Shape("Lift", {"Lift": lift(heavy, physics=fast)}, reg)
        curve = ms.hold_curve(shape, reg)
        per = shape._volts_per(0)
        first, second = curve["steps"]
        self.assertEqual((first["moving"], second["moving"]), (["carriage"], ["inner", "carriage"]))
        self.assertAlmostEqual(first["value"], G * (3.0 + 1.0) * per)
        self.assertAlmostEqual(second["value"], G * (6.0 + 3.0 + 1.0) * per)
        self.assertAlmostEqual(first["to"], 0.5)
        self.assertFalse(curve["plain"]["ok"])          # one kG can't be right on both treads
        self.assertAlmostEqual(curve["plain"]["miss"], G * 6.0 * per / 2, delta=0.05 * G * 6.0 * per)
        # A light section on a slow gearbox steps too little to matter, and the page says a plain kG will do.
        self.assertTrue(ms.hold_curve(ms.Shape("Lift", {"Lift": lift({"rigging": "continuous"})}, reg), reg)["plain"]["ok"])
        rep = ms.lift_report(shape)
        self.assertEqual((rep["rigging"], rep["rope_per_height"], len(rep["phases"])), ("continuous", 1.0, 2))
        self.assertEqual([round(h, 6) for h in rep["handoffs"]], [0.5])

    def test_its_table_follows_the_step(self):
        reg = {"Lift": METERS}
        shape = ms.Shape("Lift", {"Lift": lift({"rigging": "continuous"})}, reg)
        table = ms.hold_table(shape, reg)
        self.assertNotIn("with", table)
        self.assertEqual(len(table["volts"]), ms.TABLE_N)
        self.assertLess(ms.table_volts(table, 0.2), ms.table_volts(table, 0.8))
        self.assertAlmostEqual(ms.table_volts(table, 0.2), shape.hold_volts([0.2])[0], places=3)
        self.assertAlmostEqual(ms.table_volts(table, -5.0), table["volts"][0])        # held at the ends
        self.assertAlmostEqual(ms.table_volts(table, 5.0), table["volts"][-1])

    def test_readings_in_inches(self):
        shape = ms.Shape("Lift", {"Lift": lift({"bottom_at": 2.0})}, {"Lift": {"kind": "ELEVATOR", "units": "in"}})
        self.assertAlmostEqual(shape.to_q([2.0 + 10.0])[0], 0.254)
        self.assertAlmostEqual(shape.body(shape.to_q([12.0]))[0]["b"][1], 0.2 + 0.254)

    def test_an_arm_on_it_reads_from_level_and_weighs_on_the_lift(self):
        both = {"Lift": lift(), "Wrist": arm({"on": "Lift"})}
        reg = {"Lift": METERS, "Wrist": RAD}
        wrist = ms.Shape("Wrist", both, reg)
        self.assertEqual((wrist.names, wrist.at), (["Lift", "Wrist"], 1))
        parts = wrist.body(wrist.to_q([0.3, 0.0]))
        self.assertEqual([p["name"] for p in parts], ["Lift", "Wrist"])
        self.assertAlmostEqual(parts[1]["a"][1], 0.5)                 # the carriage: the base's 0.2 plus 0.3 up
        self.assertAlmostEqual(parts[1]["b"][0], 0.7)                 # straight forward at a reading of 0
        self.assertAlmostEqual(parts[1]["b"][1], 0.5)
        up = ms.Shape("Lift", both, reg)
        self.assertEqual((up.names, up.at), (["Lift", "Wrist"], 0))    # asked for the lift: what it carries comes too
        alone = ms.Shape("Lift", {"Lift": lift()}, {"Lift": METERS})
        self.assertAlmostEqual(up.hold([0.3, 0.7])[0] - alone.hold([0.3])[0], G * 3.0)
        self.assertEqual(up.notes, [])
        # The wrist's own curve is still the arm's cosine: the lift's height doesn't change it.
        curve = ms.hold_curve(wrist, reg)
        self.assertLess(curve["plain"]["miss"], 1e-9)
        self.assertNotIn("with", ms.hold_table(wrist, reg))

    def test_a_load_from_the_physics_entry_that_probably_counts_the_rider_is_noted(self):
        bare = lift({"load_kg": 0, "stages": [{"name": "inner", "travel_m": 0.5}, {"name": "carriage", "travel_m": 0.5}]})
        shape = ms.Shape("Lift", {"Lift": bare, "Wrist": arm({"on": "Lift"})}, {"Lift": METERS, "Wrist": RAD})
        self.assertEqual(shape.lifts[0].load_kg, 5.0)
        self.assertIn("probably already counts Wrist", shape.notes[0])

    def test_a_telescoping_arm(self):
        both = {"Arm": arm(), "Reach": lift({"on": "Arm"})}
        reg = {"Arm": RAD, "Reach": METERS}
        shape = ms.Shape("Reach", both, reg)
        self.assertEqual(shape.names, ["Arm", "Reach"])
        # Level: gravity doesn't pull along the slide. Straight up: all of what slides hangs on it.
        self.assertAlmostEqual(shape.hold([0.0, 0.2])[1], 0.0)
        self.assertAlmostEqual(shape.hold([math.pi / 2, 0.2])[1], G * (2.0 * 0.5 + 3.0 + 1.0))
        table = ms.hold_table(shape, reg)
        self.assertEqual(table["with"], "Arm")


class TwoJoints(unittest.TestCase):
    def setUp(self):
        elbow = {"physics": {"kind": "pivot", "motor": "NEO", "count": 1, "ratio": 60, "arm_length_m": 0.4, "load_kg": 2.0},
                 "shape": {"type": "arm", "on": "Shoulder", "length_m": 0.5}}
        self.both = {"Shoulder": arm(), "Elbow": elbow}
        self.reg = {"Shoulder": RAD, "Elbow": RAD}

    def test_the_shoulder_holds_up_the_elbow_too(self):
        shape = ms.Shape("Shoulder", self.both, self.reg)
        self.assertEqual((shape.names, shape.at), (["Shoulder", "Elbow"], 0))
        self.assertAlmostEqual(shape.hold([0.0, 0.0])[0], G * (3.0 * 0.6 + 2.0 * (0.7 + 0.4)))
        self.assertAlmostEqual(shape.hold([0.0, math.pi])[0], G * (3.0 * 0.6 + 2.0 * (0.7 - 0.4)))
        self.assertAlmostEqual(shape.hold([0.0, 0.0])[1], G * 2.0 * 0.4)

    def test_the_plain_law_misses_when_the_elbow_is_bent(self):
        shape = ms.Shape("Shoulder", self.both, self.reg)
        straight = ms.hold_curve(shape, self.reg, {"Elbow": 0.0})["plain"]
        bent = ms.hold_curve(shape, self.reg, {"Elbow": 1.5})["plain"]
        self.assertLess(straight["miss"], 1e-9)
        self.assertGreater(bent["miss"], ms.COS_OK_V)
        self.assertFalse(bent["ok"])

    def test_an_elbow_that_reads_its_angle_to_the_floor(self):
        absolute = dict(self.both, Elbow=dict(self.both["Elbow"], shape=dict(self.both["Elbow"]["shape"], absolute=True)))
        a = ms.Shape("Elbow", absolute, self.reg)
        r = ms.Shape("Elbow", self.both, self.reg)
        self.assertEqual(a.to_q([0.4, 0.1]), r.to_q([0.4, 0.1 - 0.4]))
        tip_a, tip_r = a.body(a.to_q([0.4, 0.1]))[1]["b"], r.body(r.to_q([0.4, -0.3]))[1]["b"]
        self.assertAlmostEqual(tip_a[0], tip_r[0])
        self.assertAlmostEqual(tip_a[1], tip_r[1])
        with self.assertRaises(ms.ShapeError):
            ms.Shape("Wrist", {"Lift": lift(), "Wrist": arm({"on": "Lift", "absolute": True})},
                     {"Lift": METERS, "Wrist": RAD})

    def test_each_ones_table_is_by_the_other(self):
        reg = {"Shoulder": dict(RAD, min=-0.5, max=1.6), "Elbow": dict(RAD, min=-2.0, max=2.0)}
        for name, other in (("Shoulder", "Elbow"), ("Elbow", "Shoulder")):
            shape = ms.Shape(name, self.both, reg)
            table = ms.hold_table(shape, reg)
            self.assertEqual(table["with"], other)
            self.assertEqual((len(table["volts"]), len(table["volts"][0])), (ms.TABLE_M, ms.TABLE_N))
            worst = 0.0
            for s in (-0.4, 0.3, 1.1, 1.55):
                for e in (-1.9, -0.6, 0.45, 1.7):
                    own, with_ = (s, e) if name == "Shoulder" else (e, s)
                    real = shape.hold_volts([s, e])[shape.at]
                    worst = max(worst, abs(ms.table_volts(table, own, with_) - real))
            self.assertLess(worst, 0.02, name)           # the robot's straight-line lookup is within 20 mV

    def test_who_rides_on_whom(self):
        with self.assertRaises(ms.ShapeError) as e:
            ms.Shape("A", {"A": arm({"on": "B"}), "B": arm({"on": "A"})})
        self.assertIn("rides on itself", str(e.exception))
        with self.assertRaises(ms.ShapeError) as e:
            ms.Shape("Elbow", {"Elbow": self.both["Elbow"]})
        self.assertIn("rides on Shoulder, which has no shape yet", str(e.exception))
        two = dict(self.both, Claw=arm({"on": "Shoulder"}))
        shape = ms.Shape("Shoulder", two, dict(self.reg, Claw=RAD))
        self.assertEqual(shape.names, ["Shoulder", "Elbow"])
        self.assertIn("only Elbow is drawn", shape.notes[0])
        four = {"A": arm(), "B": arm({"on": "A"}), "C": arm({"on": "B"}), "D": arm({"on": "C"})}
        with self.assertRaises(ms.ShapeError) as e:
            ms.Shape("D", four)
        self.assertIn("at most 3", str(e.exception))
        self.assertEqual(ms.Shape("A", four).names, ["A", "B", "C"])


class FourBars(unittest.TestCase):
    def test_a_parallelogram_carries_its_load_on_a_circle(self):
        reg = {"Bar": dict(RAD, min=-1.0, max=1.0)}
        shape = ms.Shape("Bar", {"Bar": fourbar()}, reg)
        self.assertTrue(shape.fourbar.is_parallelogram())
        curve = ms.hold_curve(shape, reg)
        per = shape._volts_per(0)
        # The coupler never tilts, so the load swings on the crank's radius whatever the coupler's length.
        self.assertAlmostEqual(curve["plain"]["value"], G * 2.0 * 0.3 * per, places=6)
        self.assertLess(curve["plain"]["miss"], 1e-6)
        self.assertEqual([p["name"] for p in shape.body([0.2])], ["crank", "coupler", "rocker"])

    def test_poses_it_cannot_take_are_left_out(self):
        reg = {"Bar": RAD}
        shape = ms.Shape("Bar", {"Bar": fourbar({"rocker_m": 0.2, "ground_m": [0.4, 0.0]})}, reg)
        self.assertIsNone(shape.body([math.pi]))
        self.assertIsNone(shape.hold([math.pi]))
        curve = ms.hold_curve(shape, reg)
        self.assertLess(len(curve["points"]), ms.SWEEP)
        self.assertGreater(len(curve["points"]), 5)
        table = ms.hold_table(shape, reg)
        self.assertTrue(all(isinstance(v, float) and math.isfinite(v) for v in table["volts"]))
        got = ms.limits(shape, ms.zones({"frame": FRAME})[0], reg, {"Bar": 0.0})
        self.assertIn("unreachable", [iv["low_block"] for iv in got["clear"]] + [iv["high_block"] for iv in got["clear"]])

    def test_the_physics_load_sits_mid_coupler_when_no_masses_are_typed(self):
        shape = ms.Shape("Bar", {"Bar": fourbar({"masses": []})}, {"Bar": RAD})
        self.assertEqual(shape.fourbar.masses[0]["link"], "coupler")
        self.assertAlmostEqual(shape.fourbar.masses[0]["along"], 0.1)

    def test_it_stands_alone(self):
        with self.assertRaises(ms.ShapeError) as e:
            ms.Shape("Bar", {"Bar": fourbar(), "Claw": arm({"on": "Bar"})}, {"Bar": RAD, "Claw": RAD})
        self.assertIn("stands alone", str(e.exception))


class Zones(unittest.TestCase):
    def test_the_frame_makes_the_usual_ones_and_a_bad_one_is_named(self):
        zs, problems = ms.zones({"frame": FRAME, "keepouts": [{"name": "bar", "kind": "box", "x": [0.2, 0.4], "z": [0.9, 1.0]},
                                                             {"name": "bad", "kind": "circle"}]})
        self.assertEqual([z["name"] for z in zs], ["floor", "frame", "reach front", "reach back", "height", "bar"])
        self.assertEqual(len(problems), 1)
        self.assertIn("bad", problems[0])
        self.assertEqual(ms.zones({}), ([], []))
        self.assertEqual(ms.zones({"frame": {"front_m": 0.4}}), ([], []))     # not enough of a frame to make one

    def test_a_link_bolted_on_inside_a_zone_is_let_through_it(self):
        zs = ms.zones({"frame": FRAME})[0]
        low = ms.Shape("Arm", {"Arm": arm({"pivot_m": [0.1, 0.1]})}, {"Arm": RAD})
        high = ms.Shape("Arm", {"Arm": arm()}, {"Arm": RAD})
        frame = lambda shape: next(z for z in ms._zones_for(shape, zs) if z["name"] == "frame")    # noqa: E731
        self.assertEqual(frame(low)["except"], ["Arm"])
        self.assertEqual(frame(high)["except"], [])
        # A lift's base is in the frame; the arm it carries still may not swing into it.
        both = ms.Shape("Wrist", {"Lift": lift({"base_m": [0.0, 0.1]}), "Wrist": arm({"on": "Lift"})},
                        {"Lift": METERS, "Wrist": RAD})
        self.assertEqual(frame(both)["except"], ["Lift"])
        # One standing right on top of the frame is bolted to it too: its own thickness reaches in.
        on_top = ms.Shape("Lift", {"Lift": lift({"base_m": [0.0, 0.2001]})}, {"Lift": METERS})
        self.assertEqual(frame(on_top)["except"], ["Lift"])
        self.assertEqual(ms.view(on_top, {"Lift": METERS}, {"Lift": 0.5}, zs)["hits"], [])
        well_above = ms.Shape("Lift", {"Lift": lift({"base_m": [0.0, 0.3]})}, {"Lift": METERS})
        self.assertEqual(frame(well_above)["except"], [])

    def test_one_arm_gets_limits_that_hold_where_it_is(self):
        reg = {"Arm": RAD}
        shape = ms.Shape("Arm", {"Arm": arm()}, reg)
        zs = ms.zones({"frame": FRAME})[0]
        got = ms.limits(shape, zs, reg, {"Arm": 0.3})
        self.assertEqual(got["joints"], ["Arm"])
        mine = next(iv for iv in got["clear"] if iv["from"] <= 0.3 <= iv["to"])
        self.assertEqual(mine["low_block"], "frame")
        offer = got["offer"]
        self.assertGreater(offer["min"], mine["from"])                 # pulled in from the end a zone blocks
        self.assertLess(offer["min"], 0.3)
        self.assertGreater(offer["max"], 0.3)
        # Every reading inside the offer is clear.
        for k in range(21):
            r = offer["min"] + (offer["max"] - offer["min"]) * k / 20
            self.assertEqual(ms.view(shape, reg, {"Arm": r}, zs)["hits"], [], r)

    def test_where_it_is_now_can_be_the_problem(self):
        reg = {"Arm": RAD}
        got = ms.limits(ms.Shape("Arm", {"Arm": arm()}, reg), ms.zones({"frame": FRAME})[0], reg, {"Arm": -1.5})
        self.assertNotIn("offer", got)
        self.assertEqual(got["home_blocked"][0]["zone"], "floor")          # the one it is deepest in

    def test_no_zones_no_limits(self):
        got = ms.limits(ms.Shape("Arm", {"Arm": arm()}, {"Arm": RAD}), [], {"Arm": RAD})
        self.assertTrue(got["none"])

    def test_two_mechanisms_get_a_map_a_box_and_limits_that_move(self):
        both = {"Lift": lift(), "Wrist": arm({"on": "Lift"})}
        reg = {"Lift": METERS, "Wrist": dict(RAD, min=-1.5, max=1.5)}
        zs = ms.zones({"frame": FRAME})[0]
        for name in ("Wrist", "Lift"):
            got = ms.limits(ms.Shape(name, both, reg), zs, reg, {"Lift": 0.6, "Wrist": 0.5}, m=31)
            amap = got["map"]
            self.assertEqual((amap["a"], amap["b"], len(amap["r1"]), len(amap["r2"])), ("Lift", "Wrist", 31, 31))
            self.assertNotIn("held", got)
            box = got["box"]
            self.assertLessEqual(box["Lift"]["min"], 0.6)
            self.assertGreaterEqual(box["Lift"]["max"], 0.6)
            self.assertLessEqual(box["Wrist"]["min"], 0.5)
            self.assertGreaterEqual(box["Wrist"]["max"], 0.5)
            rows = got["by_other"]["rows"]
            self.assertEqual((got["by_other"]["of"], got["by_other"]["with"]), ("Wrist", "Lift"))
            # Higher up, the wrist may swing further down before it meets the frame.
            low = next(r for r in rows if r["at"] >= 0.2)
            high = rows[-1]
            self.assertLess(high["min"], low["min"])
            self.assertTrue(0 < got["shares"]["clear_share"] < 1)

    def test_the_limits_that_move_become_a_table_that_never_says_yes_where_the_map_said_no(self):
        both = {"Lift": lift(), "Wrist": arm({"on": "Lift"})}
        reg = {"Lift": METERS, "Wrist": dict(RAD, min=-1.5, max=1.5)}
        zs = ms.zones({"frame": FRAME})[0]
        shape = ms.Shape("Wrist", both, reg)
        lim = ms.limits(shape, zs, reg, {"Lift": 0.6, "Wrist": 0.5}, m=41)
        got = ms.limit_table(lim)
        self.assertEqual((got["of"], got["table"]["with"]), ("Wrist", "Lift"))
        self.assertEqual((len(got["table"]["min"]), len(got["table"]["max"])), (41, 41))
        self.assertEqual((got["table"]["from"], got["table"]["to"]), (0.0, 1.0))
        said_yes = 0
        for k in range(200):
            height = k / 199.0
            span = ms.table_limits(got["table"], height)
            if span is None:
                continue
            for wrist in (span[0], 0.5 * (span[0] + span[1]), span[1]):
                said_yes += 1
                self.assertEqual(ms.view(shape, reg, {"Lift": height, "Wrist": wrist}, zs)["hits"], [], (height, wrist))
        self.assertGreater(said_yes, 300)
        self.assertEqual(ms.table_limits(got["table"], -3.0), ms.table_limits(got["table"], 0.0))     # past an end: the end's
        self.assertIsNone(ms.limit_table({"joints": ["Arm"]}))
        gap = {"with": "Lift", "from": 0.0, "to": 1.0, "min": [0.0, None, 0.0], "max": [1.0, None, 1.0]}
        self.assertIsNone(ms.table_limits(gap, 0.4))
        self.assertEqual(ms.table_limits(gap, 0.0), (0.0, 1.0))
        apart = {"with": "Lift", "from": 0.0, "to": 1.0, "min": [0.0, 2.0], "max": [1.0, 3.0]}
        self.assertIsNone(ms.table_limits(apart, 0.5))              # two stretches that don't meet: neither between them

    def test_a_third_one_is_held_where_it_is(self):
        three = {"Lift": lift(), "Shoulder": arm({"on": "Lift"}), "Elbow": arm({"on": "Shoulder", "length_m": 0.3})}
        reg = {"Lift": METERS, "Shoulder": RAD, "Elbow": RAD}
        zs = ms.zones({"frame": FRAME})[0]
        got = ms.limits(ms.Shape("Elbow", three, reg), zs, reg, {"Lift": 0.7, "Shoulder": 0.8, "Elbow": 0.0}, m=15)
        self.assertEqual((got["map"]["a"], got["map"]["b"]), ("Shoulder", "Elbow"))
        self.assertEqual(got["held"], {"Lift": 0.7})
        base = ms.limits(ms.Shape("Lift", three, reg), zs, reg, {"Lift": 0.7, "Shoulder": 0.8, "Elbow": 0.0}, m=15)
        self.assertEqual((base["map"]["a"], base["map"]["b"]), ("Lift", "Shoulder"))
        self.assertEqual(base["held"], {"Elbow": 0.0})


class Page(unittest.TestCase):
    def test_the_view_has_the_drawing_and_what_it_touches(self):
        reg = {"Arm": RAD}
        shape = ms.Shape("Arm", {"Arm": arm()}, reg)
        zs = ms.zones({"frame": FRAME})[0]
        clear = ms.view(shape, reg, {"Arm": 0.3}, zs)
        self.assertEqual(clear["hits"], [])
        self.assertEqual(clear["clearance"]["zone"], "reach front")
        self.assertAlmostEqual(clear["clearance"]["m"], 0.9 - (0.1 + 0.7 * math.cos(0.3)) - ms.DEFAULT_THICK_M / 2)
        self.assertEqual(clear["units"], {"Arm": "rad"})
        self.assertLessEqual(clear["bounds"]["x"][0], -0.6)             # its own reach behind the pivot
        self.assertAlmostEqual(clear["bounds"]["z"][1], 1.2)            # as high as it can point, not the height limit
        self.assertAlmostEqual(clear["bounds"]["z"][0], -ms.UNDER_FLOOR_M)  # and only a little under the floor
        out = ms.view(shape, reg, {"Arm": 0.0}, zs)                    # straight forward: 0.8 m, past the reach
        self.assertEqual(out["hits"], [])
        self.assertEqual({h["zone"] for h in ms.view(shape, reg, {"Arm": -1.5}, zs)["hits"]}, {"floor", "frame"})
        long = ms.Shape("Arm", {"Arm": arm({"length_m": 0.9})}, reg)
        self.assertEqual(ms.view(long, reg, {"Arm": 0.0}, zs)["hits"][0]["zone"], "reach front")
        # The same bounds wherever it points, so the drawing doesn't jump as a slider moves.
        self.assertEqual(clear["bounds"], out["bounds"])

    def test_the_report_has_everything_or_what_to_fix(self):
        data = {"systems": {"Arm": arm(), "Bare": {}}, "frame": FRAME, "keepouts": [{"name": "bad"}]}
        rep = ms.report("Arm", data, {"Arm": RAD}, {"Arm": 0.3})
        self.assertTrue(rep["ok"])
        self.assertEqual(sorted(rep), ["curve", "keepout", "lift", "limits", "name", "names", "notes", "ok", "table", "view"])
        self.assertIsNone(rep["lift"])
        self.assertEqual(len(rep["notes"]), 1)                          # the zone that doesn't read
        self.assertEqual(rep["view"]["readings"], {"Arm": 0.3})
        self.assertEqual(ms.report("Bare", data), {"ok": False, "error": "Bare has no shape yet"})
        self.assertFalse(ms.report("Nope", data)["ok"])
        odd = ms.report("Arm", {"systems": {"Arm": arm()}}, {"Arm": {"kind": "PIVOT", "units": "furlongs"}})
        self.assertEqual(odd["ok"], False)
        self.assertIn("isn't known yet", odd["error"])

    def test_a_save_writes_each_changed_shape_and_every_table_that_follows(self):
        saved = {"systems": {"Lift": lift(), "Wrist": arm({"on": "Lift"})}}
        reg = {"Lift": METERS, "Wrist": RAD}
        # Nothing typed: only the tables (and the units each shape's readings are in) are new.
        first = ms.save_edits(saved, saved, reg)
        paths = [tuple(e["path"]) for e in first]
        self.assertIn(("systems", "Lift", "gravity"), paths)
        self.assertIn(("systems", "Wrist", "gravity"), paths)
        self.assertEqual({e["file"] for e in first}, {"slothtune.json"})
        self.assertNotIn(("frame",), paths)
        shape = next(e["value"] for e in first if tuple(e["path"]) == ("systems", "Wrist", "shape"))
        self.assertEqual(shape["units"], "rad")
        # Applied, a second save has nothing to write.
        after = applied(saved, first)
        self.assertEqual(ms.save_edits(after, after, reg), [])
        # A heavier wrist changes what the lift holds up: the lift's table is written too, with the frame.
        typed = copy.deepcopy(after)
        typed["systems"]["Wrist"]["shape"]["masses"] = [{"kg": 6.0, "along_m": 0.4}]
        typed["frame"] = FRAME
        again = {tuple(e["path"]): e["value"] for e in ms.save_edits(typed, after, reg)}
        self.assertEqual(set(again), {("frame",), ("systems", "Wrist", "shape"), ("systems", "Wrist", "gravity"),
                                      ("systems", "Lift", "gravity"), ("systems", "Wrist", "keepout")})
        self.assertGreater(again[("systems", "Lift", "gravity")]["volts"][0], after["systems"]["Lift"]["gravity"]["volts"][0])
        self.assertEqual(again[("systems", "Wrist", "gravity")]["source"], "shape")
        self.assertEqual(again[("systems", "Wrist", "keepout")]["with"], "Lift")
        # One measured on the robot stays.
        typed["systems"]["Lift"]["gravity"] = dict(after["systems"]["Lift"]["gravity"], source="measured")
        kept = [tuple(e["path"]) for e in ms.save_edits(typed, typed, reg)]
        self.assertNotIn(("systems", "Lift", "gravity"), kept)
        # Every number saved is short.
        for v in again[("systems", "Wrist", "gravity")]["volts"]:
            self.assertEqual(v, round(v, 4))

    def test_a_table_made_from_numbers_that_changed_since_is_found(self):
        saved = {"systems": {"Lift": lift(), "Wrist": arm({"on": "Lift"}), "Claw": {"physics": arm()["physics"]}},
                 "frame": FRAME}
        reg = {"Lift": METERS, "Wrist": RAD}
        # A shape and its motor, and no table yet: it has never been saved from the page.
        self.assertEqual(ms.stale(saved), {"Lift": "missing", "Wrist": "missing"})
        after = applied(saved, ms.save_edits(saved, saved, reg))
        self.assertEqual(ms.stale(after), {})
        self.assertEqual(len(after["systems"]["Wrist"]["gravity"]["inputs"]), 12)
        # Settings that the tables don't come from leave them alone.
        quiet = copy.deepcopy(after)
        quiet["systems"]["Wrist"].update(maxVelocity=3.0, model={"kV": 1.0})
        self.assertEqual(ms.stale(quiet), {})
        # A heavier load on the wrist: its table and the lift's were made from the old one.
        heavier = copy.deepcopy(after)
        heavier["systems"]["Wrist"]["physics"]["load_kg"] = 5.0
        self.assertEqual(ms.stale(heavier), {"Lift": "changed", "Wrist": "changed"})
        self.assertEqual(ms.stale(applied(heavier, ms.save_edits(heavier, heavier, reg))), {})
        # New limits change the travel a table covers.
        shorter = copy.deepcopy(after)
        shorter["systems"]["Lift"].update(min=0.1, max=0.8)
        self.assertEqual(sorted(ms.stale(shorter)), ["Lift", "Wrist"])
        # The frame only moves the limits table, which is the wrist's.
        wider = dict(copy.deepcopy(after), frame=dict(FRAME, reach_m=0.3))
        self.assertEqual(ms.stale(wider), {"Wrist": "changed"})
        # One measured on the robot is its own evidence.
        measured = copy.deepcopy(heavier)
        measured["systems"]["Lift"]["gravity"]["source"] = "measured"
        self.assertEqual(ms.stale(measured), {"Wrist": "changed"})
        # No motor and gearing: there is no table to miss.
        self.assertEqual(ms.stale({"systems": {"Arm": {"shape": arm()["shape"]}}}), {})

    def test_a_shape_typed_in_other_units_is_saved_in_the_codes(self):
        typed = {"systems": {"Arm": arm({"level_at": 90.0, "units": "deg"})}}
        reg = {"Arm": RAD}
        before = ms.report("Arm", typed, reg)
        edits = {tuple(e["path"]): e["value"] for e in ms.save_edits(typed, {}, reg)}
        shape = edits[("systems", "Arm", "shape")]
        self.assertEqual(shape["units"], "rad")
        self.assertAlmostEqual(shape["level_at"], math.pi / 2, places=5)
        after = ms.report("Arm", {"systems": {"Arm": dict(typed["systems"]["Arm"], shape=shape)}}, reg)
        self.assertEqual(after["notes"], [])
        for (r0, v0), (r1, v1) in zip(before["curve"]["points"], after["curve"]["points"]):
            self.assertAlmostEqual(r0, r1, places=4)
            self.assertAlmostEqual(v0, v1, places=3)
        # A lift planned in inches whose code reads meters: its bottom reading moves over too.
        up = {"systems": {"Lift": lift({"bottom_at": 10.0, "units": "in"})}}
        saved = {tuple(e["path"]): e["value"] for e in ms.save_edits(up, {}, {"Lift": METERS})}
        self.assertAlmostEqual(saved[("systems", "Lift", "shape")]["bottom_at"], 0.254, places=6)
        self.assertEqual(saved[("systems", "Lift", "shape")]["units"], "m")

    def test_a_third_ones_place_is_kept_with_the_limits_table(self):
        data = {"systems": {"Lift": lift(), "Shoulder": arm({"on": "Lift", "length_m": 0.4}),
                            "Elbow": arm({"on": "Shoulder", "length_m": 0.3})}, "frame": FRAME}
        reg = {"Lift": METERS, "Shoulder": RAD, "Elbow": RAD}
        rep = ms.report("Elbow", data, reg, {"Lift": 0.3})
        self.assertTrue(rep["ok"], rep.get("error"))
        held = rep["limits"].get("held") or {}
        self.assertEqual(len(held), 1)
        if rep["keepout"]:
            self.assertEqual(sorted(rep["keepout"]["table"]["also"]), sorted(held))
        # Saved, then worked out again without the page's sliders: the third is held where it was.
        after = applied(data, ms.save_edits(data, data, reg, {"Lift": 0.3}))
        self.assertEqual(ms.save_edits(after, after, reg), [])

    def test_one_planned_before_its_code_exists_is_saved_with_its_units(self):
        typed = {"systems": {"Arm": arm({"units": "deg"})}}
        edits = {tuple(e["path"]): e["value"] for e in ms.save_edits(typed, {})}
        self.assertEqual(edits[("systems", "Arm", "units")], "deg")
        self.assertEqual(edits[("systems", "Arm", "shape")]["units"], "deg")
        self.assertIn(("systems", "Arm", "gravity"), edits)
        # One that doesn't read is still saved as typed, without tables.
        broken = {"systems": {"Arm": arm({"length_m": 0})}}
        self.assertEqual([tuple(e["path"]) for e in ms.save_edits(broken, {})], [("systems", "Arm", "shape")])

    def test_the_report_is_plain_data(self):
        data = {"systems": {"Lift": lift({"rigging": "continuous"}), "Wrist": arm({"on": "Lift"})}, "frame": FRAME}
        rep = ms.report("Wrist", data, {"Lift": METERS, "Wrist": RAD})
        self.assertTrue(rep["ok"], rep.get("error"))
        json.dumps(rep, allow_nan=False)


JAVA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
                    "common", "slothtune")


def java(*parts):
    with open(os.path.join(JAVA, *parts), encoding="utf-8") as fh:
        return fh.read()


class TheRobotsSums(unittest.TestCase):
    """The robot library looks the saved tables up with the same sums as the laptop. These numbers are
    the ones common/slothtune/test/.../SystemTablesTest.java checks: change one side and the other
    must follow."""

    HOLD = {"unit": "V", "from": 0, "to": 4, "volts": [0, 1, 4, 9, 16], "source": "shape"}
    HOLD2 = {"unit": "V", "from": 0, "to": 2, "with": "Lift", "with_from": 0, "with_to": 1,
             "volts": [[0, 2, 4], [10, 12, 14]], "source": "measured"}
    KEEP = {"with": "Lift", "from": 0, "to": 2, "min": [0, 10, None], "max": [50, 40, None]}
    KEEP2 = {"with": "Arm", "from": 0, "to": 1, "min": [0, 30], "max": [20, 50]}

    def test_holding_volts(self):
        for reading, volts in ((-1, 0), (0, 0), (0.5, 0.5), (2.5, 6.5), (4, 16), (9, 16)):
            self.assertAlmostEqual(ms.table_volts(self.HOLD, reading), volts, places=9, msg=reading)
        for reading, other, volts in ((1, 0, 2), (1, 1, 12), (0.5, 0.25, 3.5), (3, 2, 14), (1, -4, 2)):
            self.assertAlmostEqual(ms.table_volts(self.HOLD2, reading, other), volts, places=9, msg=(reading, other))
        self.assertAlmostEqual(ms.table_volts(self.HOLD2, 1), 2, places=9)

    def test_limits(self):
        for other, low, high in ((0, 0, 50), (0.5, 10, 40), (1, 10, 40), (-5, 0, 50)):
            self.assertEqual(ms.table_limits(self.KEEP, other), (low, high), other)
        for other in (1.5, 2, 9):
            self.assertIsNone(ms.table_limits(self.KEEP, other), other)
        self.assertEqual(ms.table_limits(self.KEEP2, 0), (0, 20))
        self.assertEqual(ms.table_limits(self.KEEP2, 1), (30, 50))
        self.assertIsNone(ms.table_limits(self.KEEP2, 0.5))

    def test_the_java_side_holds_the_same_numbers_and_the_same_keys(self):
        test = java("test", "frc", "lib", "slothtune", "SystemTablesTest.java")
        for text in ('"volts": [0, 1, 4, 9, 16]', '"volts": [[0, 2, 4], [10, 12, 14]]', '"min": [0, 10, null], "max": [50, 40, null]',
                     '"min": [0, 30], "max": [20, 50]', "{0.5, 0.25, 3.5}", "{2.5, 6.5}", "{0.5, 10, 40}"):
            self.assertIn(text, test)
        hold, keep = java("java", "frc", "lib", "slothtune", "HoldTable.java"), java("java", "frc", "lib", "slothtune", "LimitTable.java")
        # Every key a saved table has is one the robot reads or can ignore: these it reads.
        for key in ("volts", "from", "to", "with", "with_from", "with_to", "source"):
            self.assertIn(f'm.get("{key}")', hold, key)
        for key in ("with", "from", "to", "min", "max"):
            self.assertIn(f'm.get("{key}")', keep, key)
        data = {"systems": {"Lift": lift(), "Wrist": arm({"on": "Lift"})}, "frame": FRAME}
        edits = {tuple(e["path"]): e["value"] for e in ms.save_edits(data, data, {"Lift": METERS, "Wrist": RAD})}
        self.assertLessEqual(set(edits[("systems", "Wrist", "gravity")]), {"unit", "from", "to", "volts", "with", "with_from",
                                                                           "with_to", "also", "source", "inputs"})
        self.assertLessEqual(set(edits[("systems", "Wrist", "keepout")]), {"with", "from", "to", "min", "max", "also", "inputs"})

    def test_the_code_can_ask_and_the_library_only_warns(self):
        ts = java("java", "frc", "lib", "slothtune", "TunableSystem.java")
        for sig in ("public double gravityVolts(double reading)", "public double gravityVolts(double reading, double otherReading)",
                    "public boolean hasGravityTable()", "public boolean allowed(double reading, double otherReading)",
                    "public double clampAllowed(double goal, double otherReading, double fallback)",
                    "public double allowedMin(double otherReading)", "public double allowedMax(double otherReading)"):
            self.assertIn(sig, ts)
        st = java("java", "frc", "lib", "slothtune", "SlothTune.java")
        self.assertIn("s.gravity = config.systemGravity.get(name);", st)
        self.assertIn("s.keepout = config.systemKeepouts.get(name);", st)
        # Stuart, 12-23 ("2. thats ok"): the library warns and gives the code a helper; it never moves a goal.
        goal_lines = [ln for ln in ts.splitlines() if "goal.accept(" in ln]
        self.assertFalse([ln for ln in goal_lines if "clampAllowed" in ln or "keepout" in ln])
        watch = java("java", "frc", "lib", "slothtune", "ModuleWatch.java")
        self.assertIn('KEEP_OUT("KeepOut", "system_keep_out", Scope.SYSTEM, 0.3,', watch)
        for name in ("SystemStepProcedure.java", "SystemIdProcedure.java", "PieceSenseProcedure.java"):
            src = java("java", "frc", "lib", "slothtune", name)
            self.assertIn("sys.lowNow()", src, name)
            self.assertIn("sys.highNow()", src, name)
            self.assertIn("notReady()", src, name)


class Robot:
    """A connected robot that registers what it is given."""

    def __init__(self, registered):
        self.registered = registered

    def is_connected(self):
        return True

    def systems(self):
        return self.registered


class Server(unittest.TestCase):
    """The page's route: slothtune.json with the page's unsaved numbers over it, and nothing written."""

    def project(self, data, link=None):
        for name, value in (("project", types.SimpleNamespace(data={"slothtune.json": data})), ("link", link)):
            p = mock.patch.object(server.S, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_it_needs_a_project_and_a_name(self):
        self.project({})
        self.assertIn("Which mechanism", server.api_systems_shape({})["error"])
        with mock.patch.object(server.S, "project", None):
            self.assertIn("project", server.api_systems_shape({"name": "Arm"})["error"])

    def test_unsaved_shapes_are_drawn_together_and_the_file_is_left_alone(self):
        saved = {"systems": {"Lift": lift()}}
        before = copy.deepcopy(saved)
        self.project(saved)
        out = server.api_systems_shape({"name": "Wrist", "kind": "PIVOT", "units": "deg", "frame": FRAME,
                                        "shapes": {"Wrist": dict(arm()["shape"], on="Lift")}})
        self.assertTrue(out["ok"], out.get("error"))
        self.assertEqual(out["names"], ["Lift", "Wrist"])
        self.assertEqual(out["live"], {})
        self.assertNotIn("edits", out)
        self.assertEqual(saved, before)
        # The frame typed on the page made the zones the drawing shows.
        self.assertIn("frame", [z["name"] for z in out["view"]["zones"]])

    def test_a_save_lists_every_edit_and_leaves_the_physics_to_its_own_save(self):
        saved = {"systems": {"Lift": lift()}}
        self.project(saved)
        body = {"name": "Wrist", "kind": "PIVOT", "units": "deg", "frame": FRAME, "save": True,
                "settings": {"physics": arm()["physics"]}, "shapes": {"Wrist": dict(arm()["shape"], on="Lift")}}
        out = server.api_systems_shape(body)
        self.assertTrue(out["ok"], out.get("error"))
        paths = [tuple(e["path"]) for e in out["edits"]]
        self.assertTrue(all(e["file"] == "slothtune.json" for e in out["edits"]))
        for want in (("frame",), ("systems", "Wrist", "shape"), ("systems", "Wrist", "units"),
                     ("systems", "Wrist", "keepout"), ("systems", "Lift", "gravity")):
            self.assertIn(want, paths)
        # Its physics is typed and not saved: no volts in the file yet, so no holding table for it yet.
        self.assertNotIn(("systems", "Wrist", "physics"), paths)
        self.assertNotIn(("systems", "Wrist", "gravity"), paths)
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(saved, {"systems": {"Lift": lift()}})

    def test_a_settings_save_is_told_the_tables_that_follow_it(self):
        saved = {"systems": {"Lift": lift()}}
        self.project(saved)
        first = server.api_systems_shape({"name": "Wrist", "kind": "PIVOT", "units": "deg", "save": True,
                                          "shapes": {"Wrist": dict(arm()["shape"], on="Lift")}})
        after = applied(saved, first["edits"])
        self.assertEqual(ms.stale(after), {})
        self.project(after)
        # Now its physics is saved from the left column: its own table, and the lift's, go with it.
        out = server.api_systems_tables({"writing": {"Wrist": {"physics": arm()["physics"], "maxVelocity": 2.0}}})
        self.assertTrue(out["ok"])
        paths = [tuple(e["path"]) for e in out["edits"]]
        self.assertEqual(sorted(paths), [("systems", "Lift", "gravity"), ("systems", "Wrist", "gravity")])
        done = applied(after, out["edits"] + [{"path": ["systems", "Wrist", "physics"], "value": arm()["physics"]},
                                             {"path": ["systems", "Wrist", "maxVelocity"], "value": 2.0}])
        self.assertEqual(ms.stale(done), {})
        self.project(done)
        self.assertEqual(server.api_systems_tables({"writing": {"Wrist": {"maxVelocity": 3.0}}})["edits"], [])
        self.assertEqual(server.api_systems_tables({})["edits"], [])
        self.assertEqual(server.api_systems_tables({"writing": {"Claw": {"physics": arm()["physics"]}}})["edits"], [])
        with mock.patch.object(server.S, "project", None):
            self.assertFalse(server.api_systems_tables({})["ok"])

    def test_the_first_mechanism_in_a_file_is_written_a_member_a_line(self):
        text = '{\n  "note": 1,\n  "frame": {}\n}\n'
        data = {"systems": {"Lift": lift(), "Wrist": arm({"on": "Lift"})}, "frame": FRAME}
        # Each one's physics from the left column, then its shape and the tables.
        edits = [{"path": ["systems", n, "physics"], "value": e["physics"]} for n, e in data["systems"].items()]
        for e in edits + ms.save_edits(data, {}, {"Lift": METERS, "Wrist": RAD}):
            text = yagslcfg.json_set(text, e["path"], e["value"])
        self.assertEqual(ms.stale(json.loads(text)), {})
        lines = text.split("\n")
        # Each mechanism and each thing saved for it starts its own line, so the next save changes one line.
        for want in ('  "systems": {', '    "Lift": {', '    "Wrist": {', '    },', '  }'):
            self.assertIn(want, lines)
        for key in ("physics", "shape", "gravity", "keepout"):
            self.assertEqual(sum(1 for x in lines if x.startswith(f'      "{key}": ')), 1 if key == "keepout" else 2)
        again = yagslcfg.json_set(text, ["systems", "Wrist", "maxVelocity"], 2.0)
        self.assertEqual(len(again.split("\n")), len(lines) + 1)
        # An empty object in a file laid out over lines opens up the same way; one on a single line stays on it.
        opened = yagslcfg.json_set('{\n  "systems": {}\n}\n', ["systems", "Arm", "units"], "deg")
        self.assertEqual(opened, '{\n  "systems": {\n    "Arm": {\n      "units": "deg"\n    }\n  }\n}\n')
        self.assertEqual(yagslcfg.json_set('{"systems": {}}', ["systems", "Arm", "units"], "deg"),
                         '{"systems": { "Arm": {"units": "deg"} }}')
        self.assertEqual(yagslcfg.json_set('{\n  "a": {}\n}\n', ["a", "kS"], 0.25), '{\n  "a": { "kS": 0.25 }\n}\n')

    def test_a_number_written_short_still_matches_its_table(self):
        saved = {"systems": {"Arm": arm()}}
        self.project(saved)
        writing = {"Arm": {"min": -0.123456789, "max": 1.0000004}}
        out = server.api_systems_tables({"writing": writing})
        text = json.dumps(saved, indent=2)
        for e in out["edits"] + [{"path": ["systems", "Arm", k], "value": v} for k, v in writing["Arm"].items()]:
            text = yagslcfg.json_set(text, e["path"], e["value"])
        done = json.loads(text)
        self.assertEqual(done["systems"]["Arm"]["min"], -0.123457)
        self.assertEqual(done["systems"]["Arm"]["gravity"]["from"], -0.123457)
        self.assertEqual(ms.stale(done), {})

    def test_a_table_measured_on_the_robot_is_named(self):
        entry = lift()
        entry["gravity"] = {"unit": "V", "from": 0.0, "to": 1.0, "volts": [0.5, 0.5], "source": "measured"}
        self.project({"systems": {"Lift": entry}})
        out = server.api_systems_shape({"name": "Lift", "save": True})
        self.assertEqual(out["saved_table"], "measured")
        self.assertNotIn(("systems", "Lift", "gravity"), [tuple(e["path"]) for e in out["edits"]])

    def test_where_the_robot_is_now_comes_back_when_it_says(self):
        robot = Robot([dict(METERS, name="Lift", position=0.25), dict(RAD, name="Wrist", position=float("nan"))])
        self.project({"systems": {"Lift": lift(), "Wrist": arm({"on": "Lift"})}}, robot)
        out = server.api_systems_shape({"name": "Wrist"})
        self.assertTrue(out["ok"], out.get("error"))
        self.assertEqual(out["live"], {"Lift": 0.25})

    def test_one_with_a_shape_and_no_code_is_listed_as_planned(self):
        cfg = {"Lift": lift(), "Wrist": arm({"on": "Lift"}, units="rad"), "Claw": {"physics": {}}, "Arm": arm()}
        got = {r["name"]: r for r in server._planned_systems(cfg, [dict(RAD, name="Arm")])}
        self.assertEqual(sorted(got), ["Lift", "Wrist"])
        self.assertEqual((got["Lift"]["kind"], got["Lift"]["units"]), ("ELEVATOR", "m"))
        self.assertEqual((got["Wrist"]["kind"], got["Wrist"]["units"]), ("PIVOT", "rad"))
        for r in got.values():
            self.assertTrue(r["planned"])
            self.assertEqual((r["motors"], r["position"], r["index"]), ([], None, None))


if __name__ == "__main__":
    unittest.main()
