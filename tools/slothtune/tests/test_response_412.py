"""Decision 412: a saved run read as a second-order answer, and gains from the answer wanted.

The runs here are made up: a loop of known gains on a mechanism of known kV and kA, recorded the way
a step test records it. What is read back must be that loop."""

import math
import os
import random
import tempfile
import types
import unittest
from unittest import mock

from slothtune import modeltune as M
from slothtune import response as R
from slothtune import runs, server
from slothtune import secondorder as so

PODS = ["frontleft", "frontright", "backleft", "backright"]
KV, KA = 8.0e-4, 3.5e-5    # a steering pod: output per degree a second, and per degree a second squared


def steer_doc(kP=0.01, kD=0.06, delay=0.05, ramp=0.25, hz=100.0, noise=0.02, size=90.0, own=None, drag=None,
              gains=True, seed=5):
    """A steering step test as it is saved: every pod sent 0 -> ``size`` -> 0 degrees."""
    rng = random.Random(seed)
    n = int(1.2 * hz)
    t = [i / hz for i in range(3 * n)]
    g = {"Steer/kP": kP, "Steer/kD": kD, "Steer/RampS": ramp}
    g.update(own or {})
    ch = {"t": t}
    for i, name in enumerate(PODS):
        wn, zeta = so.response_of(KV * (drag or {}).get(name, 1.0), KA, g.get(f"Pod/{name}/Steer/kP", kP),
                                  g.get(f"Pod/{name}/Steer/kD", kD) * 0.001)
        y = []
        for k, x in enumerate(t):
            v = 0.0 if k < n else size * so.step(zeta, wn, x - t[n], delay) if k < 2 * n \
                else size * (1.0 - so.step(zeta, wn, x - t[2 * n], delay))
            y.append(v + rng.gauss(0.0, noise))
        ch[f"m{i}.sp"], ch[f"m{i}.steer"] = [0.0] * n + [size] * n + [0.0] * n, y
    return {"test": "steer_step", "channels": ch, "meta": {}, "robot": {"name": "Peashooter", "modules": list(PODS)},
            "gains": g if gains else {}}


def said(out, word, level=None):
    return [x for x in out["lines"] if word in x["text"] and (level is None or x["level"] == level)]


class Steering(unittest.TestCase):
    def test_a_run_is_read_back_as_the_loop_that_made_it(self):
        wn, zeta = so.response_of(KV, KA, 0.01, 0.06e-3)
        r = R.steer(steer_doc())
        self.assertTrue(r["ok"], r)
        t = r["typical"]
        self.assertAlmostEqual(t["zeta"], zeta, delta=0.05)
        self.assertAlmostEqual(t["wn"], wn, delta=0.05 * wn)
        self.assertAlmostEqual(t["delay_s"], 0.055, delta=0.01)   # the jump fell between two samples
        self.assertGreater(t["r2"], 0.99)
        self.assertEqual((t["steps"], sorted(r["pods"]), r["timed_on"]), (8, sorted(PODS), "absolute encoder"))
        # And the mechanism those gains must have been driving.
        self.assertAlmostEqual(r["plant"]["kV"], KV, delta=0.1 * KV)
        self.assertAlmostEqual(r["plant"]["kA"], KA, delta=0.1 * KA)
        self.assertEqual(r["gains"], {"kP": 0.01, "kD": 0.06})

    def test_the_margin_is_the_one_the_answer_itself_shows(self):
        r = R.steer(steer_doc())
        want = so.margins(KV, KA, 0.01, 0.06e-3, 0.0)
        self.assertAlmostEqual(r["margins"]["phase_margin_deg"], want["phase_margin_deg"], delta=4.0)
        self.assertGreater(r["margins"]["ring_margin_s"], 0.0)
        self.assertLess(r["margins"]["ring_margin_s"], r["margins"]["delay_margin_s"])
        self.assertTrue(said(r, "phase margin", "info"))
        self.assertFalse([x for x in r["lines"] if x["level"] == "warn"], r["lines"])

    def test_the_dead_time_is_never_charged_to_the_loop_twice(self):
        # A long wait before it moves (the ramp, the log's timing) on a well damped loop: steady, not ringing.
        r = R.steer(steer_doc(delay=0.07))
        self.assertGreater(r["margins"]["phase_margin_deg"], 60.0)
        self.assertFalse(said(r, "rings", "warn"))

    def test_a_loop_that_swings_is_said_to_ring(self):
        r = R.steer(steer_doc(kP=0.05, kD=0.0))     # damping ratio about 0.3
        self.assertLess(r["typical"]["zeta"], 0.4)
        self.assertLess(r["margins"]["phase_margin_deg"], 45.0)
        self.assertTrue(said(r, "rings", "warn"), r["lines"])

    def test_the_ramp_is_named_in_the_dead_time_and_not_called_a_fault(self):
        r = R.steer(steer_doc(ramp=0.25))
        line = said(r, "ramp rate")
        self.assertTrue(line and "on purpose" in line[0]["text"] and line[0]["level"] == "info", r["lines"])
        self.assertFalse(said(R.steer(steer_doc(ramp=0.0)), "ramp rate"))

    def test_small_steps_are_not_read(self):
        r = R.steer(steer_doc(size=5.0))
        self.assertFalse(r["ok"])
        self.assertIn("20 degrees", r["why"])

    def test_a_run_without_its_gains_gives_the_answer_and_no_more(self):
        r = R.steer(steer_doc(gains=False))
        self.assertTrue(r["ok"])
        self.assertEqual((r["plant"], r["margins"], r["gains"]), (None, None, None))
        self.assertTrue(said(r, "weren't recorded"))
        self.assertFalse(R.design_steer(r, 0.4, 5)["ok"])

    def test_a_pod_on_its_own_gains_is_read_with_them(self):
        r = R.steer(steer_doc(own={"Pod/frontleft/Steer/kP": 0.02}))
        self.assertAlmostEqual(r["plant"]["kV"], KV, delta=0.12 * KV)
        self.assertAlmostEqual(r["plant"]["kA"], KA, delta=0.12 * KA)

    def test_pods_that_differ_on_the_same_gains_are_called_mechanical(self):
        r = R.steer(steer_doc(drag={"backright": 2.5}))
        self.assertTrue(said(r, "mechanical", "warn"), r["lines"])
        self.assertFalse(said(R.steer(steer_doc()), "mechanical"))

    def test_the_curve_is_one_step_and_its_description(self):
        c = R.steer(steer_doc())["curve"]
        self.assertEqual(len(c["t"]), len(c["y"]))
        self.assertEqual(len(c["t"]), len(c["fit"]))
        self.assertIn(c["pod"], PODS)
        self.assertLess(max(abs(a - b) for a, b in zip(c["y"], c["fit"])), 0.05)
        self.assertAlmostEqual(c["y"][-1], 1.0, delta=0.02)


class SteeringGains(unittest.TestCase):
    def setUp(self):
        self.r = R.steer(steer_doc())

    def test_asking_for_what_it_does_gives_about_the_gains_it_had(self):
        t = self.r["typical"]
        d = R.design_steer(self.r, t["settle_s"], t["overshoot_pct"])
        self.assertTrue(d["ok"], d)
        self.assertAlmostEqual(d["kP"], 0.01, delta=0.0015)
        self.assertAlmostEqual(d["zeta"], t["zeta"], delta=0.05)
        self.assertFalse(d.get("held"))
        self.assertEqual(d["had"], {"kP": 0.01, "kD": 0.06})

    def test_the_values_are_in_the_codes_own_units(self):
        d = R.design_steer(self.r, 0.36, 5)
        self.assertEqual(sorted(d["values"]), ["Steer/kD", "Steer/kP"])
        self.assertEqual((d["values"]["Steer/kP"], d["values"]["Steer/kD"]), (d["kP"], d["kD"]))
        p = self.r["plant"]
        wn, zeta = so.response_of(p["kV"], p["kA"], d["kP"], d["kD"] * 0.001)   # REV's kD: per millisecond
        self.assertAlmostEqual(zeta, d["zeta"], delta=0.01)
        self.assertAlmostEqual(d["settle_s"], 0.36, delta=0.02)
        self.assertAlmostEqual(d["overshoot_pct"], 5.0, delta=0.5)

    def test_more_than_one_run_can_vouch_for_is_held_to_twice_kp(self):
        d = R.design_steer(self.r, 0.12, 5)
        self.assertTrue(d["ok"] and d["held"], d)
        self.assertAlmostEqual(d["kP"], 0.02, delta=1e-4)
        self.assertTrue(said(d, "twice", "warn"))
        self.assertGreater(d["settle_s"], 0.12)

    def test_a_much_slower_answer_is_held_to_half(self):
        d = R.design_steer(self.r, 3.0, 0)
        self.assertTrue(d["ok"] and d["held"], d)
        self.assertAlmostEqual(d["kP"], 0.005, delta=1e-4)
        self.assertTrue(said(d, "half", "warn"))

    def test_it_is_always_called_a_starting_point(self):
        self.assertTrue(said(R.design_steer(self.r, 0.36, 5), "starting point"))


class WantedAnswer(unittest.TestCase):
    def test_gains_for_a_time_and_an_overshoot(self):
        d = R.design(1.0, 0.05, 0.0, 0.3, 10)
        self.assertTrue(d["ok"], d)
        self.assertAlmostEqual(d["settle_s"], 0.3, delta=0.01)
        self.assertAlmostEqual(d["overshoot_pct"], 10.0, delta=0.2)
        self.assertEqual(so.response_of(1.0, 0.05, d["kP"], d["kD"]), (d["wn"], d["zeta"]))

    def test_dead_time_counts_against_the_time_asked(self):
        quick, late = R.design(1.0, 0.05, 0.0, 0.3, 10), R.design(1.0, 0.05, 0.1, 0.3, 10, inside_s=0.0)
        self.assertGreater(late["kP"], quick["kP"])
        self.assertAlmostEqual(late["settle_s"], 0.3, delta=0.01)

    def test_when_the_motor_damps_it_more_than_asked_kp_alone_meets_the_time(self):
        d = R.design(1.0, 0.02, 0.0, 1.0, 10)
        self.assertTrue(d["ok"], d)
        self.assertEqual(d["kD"], 0.0)
        self.assertGreater(d["zeta"], so.zeta_for_overshoot(10))
        self.assertAlmostEqual(d["settle_s"], 1.0, delta=0.03)
        self.assertTrue(said(d, "back-EMF", "info"))

    def test_a_time_inside_the_dead_time_is_refused(self):
        d = R.design(1.0, 0.05, 0.2, 0.1)
        self.assertFalse(d["ok"])
        self.assertIn("dead time", d["why"])

    def test_what_cant_be_worked_out_is_said(self):
        for args in ((1.0, 0.05, 0.0, 0.0), (1.0, 0.05, 0.0, 0.3, 150), (1.0, None, 0.0, 0.3), (1.0, 0.05, 0.0, float("nan"))):
            d = R.design(*args)
            self.assertFalse(d["ok"], args)
            self.assertTrue(d["why"].endswith("."), d)

    def test_kd_past_what_the_encoder_allows_is_held_there(self):
        free = R.design(0.1, 0.05, 0.002, 0.2, 5)
        d = R.design(0.1, 0.05, 0.002, 0.2, 5, kd_max=free["kD"] / 4)
        self.assertEqual(d["kD"], free["kD"] / 4)
        self.assertGreater(d["overshoot_pct"], free["overshoot_pct"])
        self.assertTrue(said(d, "buzz", "warn"))

    def test_an_answer_too_quick_for_the_delay_inside_the_loop_is_said_to_ring(self):
        d = R.design(1.0, 0.05, 0.05, 0.16, 5)
        self.assertTrue(d["ok"], d)
        self.assertLess(d["phase_margin_deg"], 45.0)
        line = said(d, "ring", "warn")
        self.assertTrue(line and "quickest steady answer" in line[0]["text"], d["lines"])
        self.assertFalse(said(R.design(1.0, 0.05, 0.002, 0.5, 5), "ring"))


# ---------------------------------------------------------------------------- a mechanism

VOLTS = 12.0
ARM = {"kS": 0.1, "kV": 0.02, "kA": 0.002, "kG": 0.3, "offset_rad": 0.0}   # volts per degree a second, and squared
RANGES = {k: (0.0, 1000.0) for k in ("kP", "kI", "kD", "kS", "kV", "kA", "kG", "kCos")}


def basis(control="Position", period=M.SPARK_DT, use_kd=True, ranges=RANGES, refuse="", model=ARM, kind="PIVOT"):
    return {"name": "Arm", "kind": kind, "model": dict(model), "volts": VOLTS, "delay_s": 0.0, "move": 60.0,
            "current_limit_a": 40, "motor": "NEO", "motors": 1, "ratio_v": 1.0, "angle_rad_per_unit": math.pi / 180,
            "control": control, "spark_units": True, "per": 1.0, "refuse": refuse, "refuse_title": "its units",
            "kcos": {"ok": True}, "count": None, "period": period, "use_kd": use_kd, "ranges": dict(ranges)}


def spark(kP, kD, period=M.SPARK_DT):
    """Model gains (volts per degree, volts per degree a second) as the SPARK takes them."""
    return {"Arm/kP": kP / VOLTS, "Arm/kD": kD / (VOLTS * period)}


def step_doc(kP=2.0, kD=0.08, model=ARM, vmax=120.0, amax=600.0, a=10.0, b=70.0, late=0.032, hz=100.0, zeta=None,
             kind="PIVOT", noise=0.01, seed=2, leg_s=1.6):
    """A mechanism's step test: its goal jumps between ``a`` and ``b``, its setpoint follows a
    trapezoid, and the mechanism follows the setpoint as that loop on that mechanism would."""
    rng = random.Random(seed)
    wn, z = so.response_of(model["kV"], model["kA"], kP, kD)
    z = z if zeta is None else zeta
    dt = 1.0 / hz
    goal, sp = [], []
    x, v = a, 0.0
    for g in (a, b, a, b):
        for _ in range(int(leg_s * hz)):
            left = g - x
            brake = v * v / (2.0 * amax)
            way = 1.0 if left > 0 else -1.0
            if abs(left) <= brake + 1e-9:
                v -= way * amax * dt if abs(v) > amax * dt else v
            else:
                v = max(-vmax, min(vmax, v + way * amax * dt))
            if abs(left) < abs(v) * dt:
                x, v = g, 0.0
            else:
                x += v * dt
            goal.append(g)
            sp.append(x)
    t = [i * dt for i in range(len(sp))]
    # A SPARK's D term works on the error's rate, so the moving setpoint leads through it by kD / kP.
    pos = [p + rng.gauss(0.0, noise) for p in so.follow(z, wn, t, sp, late, a, lead=kD / kP)]
    return {"test": "system_step", "env": "BLOCKS", "outcome": "DONE", "notes": [f"system: Arm ({kind}, degrees)"],
            "robot": {"name": "Peashooter"}, "channels": {"t": t, "pos": pos, "sp": sp, "goal": goal},
            "gains": spark(kP, kD)}


class Mechanism(unittest.TestCase):
    def test_a_profiled_move_is_read_against_its_moving_goal(self):
        wn, zeta = so.response_of(ARM["kV"], ARM["kA"], 2.0, 0.08)
        r = R.mechanism(step_doc())
        self.assertTrue(r["ok"], r)
        t = r["typical"]
        self.assertAlmostEqual(2 * zeta / wn - 0.08 / 2.0, ARM["kV"] / 2.0, places=9)
        self.assertAlmostEqual(t["lag_s"], ARM["kV"] / 2.0 + 0.032, delta=0.006)     # drag against kP, and the timing
        self.assertGreater(t["r2"], 0.99)
        self.assertEqual(r["system"], {"name": "Arm", "kind": "PIVOT", "units": "degrees"})
        c = r["curve"]
        self.assertEqual((len(c["t"]), len(c["sp"])), (len(c["y"]), len(c["y"])))
        self.assertEqual(len(c["fit_t"]), len(c["fit"]))
        self.assertTrue(said(r, "Measure Arm once"))      # no model given: it says how to get one

    def test_gains_that_do_what_the_model_says_earn_its_trust(self):
        r = R.mechanism(step_doc(), basis())
        self.assertTrue(said(r, "can be trusted", "ok"), r["lines"])
        self.assertFalse([x for x in r["lines"] if x["level"] == "warn"], r["lines"])
        self.assertAlmostEqual(r["predicted"]["lag_s"], r["typical"]["lag_s"], delta=0.01)
        self.assertAlmostEqual(r["gains"]["kP"], 2.0, places=9)
        self.assertAlmostEqual(r["gains"]["kD"], 0.08, places=9)

    def test_kd_adds_no_lag_behind_a_moving_goal(self):
        """The error holds still behind a goal moving steadily, so the D term does nothing there:
        four times the kD, the same lag, and the model still agrees."""
        little, lots = R.mechanism(step_doc(kD=0.05), basis()), R.mechanism(step_doc(kD=0.2), basis())
        for r in (little, lots):
            self.assertAlmostEqual(r["predicted"]["lag_s"], ARM["kV"] / 2.0 + 0.002 + R.TIMING_S, places=9)
            self.assertAlmostEqual(r["typical"]["lag_s"], r["predicted"]["lag_s"], delta=0.008)
            self.assertTrue(said(r, "can be trusted", "ok"), r["lines"])
        self.assertGreater(lots["predicted"]["zeta"], 2 * little["predicted"]["zeta"])      # but far more damping

    def test_more_drag_than_the_model_has_is_flagged(self):
        r = R.mechanism(step_doc(model=dict(ARM, kV=0.12)), basis())
        line = said(r, "should run about", "warn")
        self.assertTrue(line and "More drag" in line[0]["text"], r["lines"])
        self.assertFalse(said(r, "can be trusted"))

    def test_a_loop_that_swings_more_than_its_model_is_flagged(self):
        r = R.mechanism(step_doc(kP=6.0, kD=0.1, zeta=0.3, amax=4000.0, vmax=300.0), basis())
        self.assertTrue(r["typical"]["zeta_known"])
        self.assertTrue(said(r, "swings more", "warn"), r["lines"])
        self.assertFalse(said(r, "can be trusted"))

    def test_a_gentle_move_only_vouches_for_the_lag(self):
        r = R.mechanism(step_doc(vmax=8.0, amax=8.0, a=10.0, b=20.0, leg_s=3.0, noise=0.05), basis())
        self.assertFalse(r["typical"]["zeta_known"])
        self.assertTrue(said(r, "too gentle"))

    def test_maxmotion_is_not_held_to_the_models_lag(self):
        r = R.mechanism(step_doc(model=dict(ARM, kV=0.12)), basis(control="MAXMotionPosition"))
        self.assertTrue(said(r, "MAXMotion"))
        self.assertFalse(said(r, "should run about") or said(r, "can be trusted"))

    def test_a_flywheel_is_left_to_its_own_report(self):
        r = R.mechanism(step_doc(kind="FLYWHEEL"))
        self.assertFalse(r["ok"])
        self.assertIn("speed loop", r["why"])

    def test_a_measuring_runs_gains_are_said_as_an_answer(self):
        wn, zeta = so.response_of(ARM["kV"], ARM["kA"], 2.0, 0.08)
        r = R.model({"basis": basis(), "computed": {"model_gains": {"kP": 2.0, "kD": 0.08}}})
        self.assertAlmostEqual(r["worked_out"]["lag_s"], ARM["kV"] / 2.0, places=9)
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["worked_out"]["wn"], r["worked_out"]["zeta"]), (wn, zeta))
        self.assertTrue(said(r, "damping ratio") and said(r, "phase margin"))
        self.assertFalse(R.model({"basis": basis(kind="FLYWHEEL")})["ok"])
        self.assertFalse(R.model({"basis": basis(model=dict(ARM, kA=0.0))})["ok"])
        self.assertTrue(said(R.model({"basis": basis()}), "No gains"))


class MechanismGains(unittest.TestCase):
    def test_they_come_back_in_the_sparks_units_inside_its_ranges(self):
        d = R.design_mechanism(basis(), 0.4, 5)
        self.assertTrue(d["ok"], d)
        self.assertIn("Arm/kP", d["values"])
        self.assertEqual((d["kP"], d["kD"]), (d["values"]["Arm/kP"], d["values"]["Arm/kD"]))
        wn, zeta = so.response_of(ARM["kV"], ARM["kA"], d["kP"] * VOLTS, d["kD"] * VOLTS * M.SPARK_DT)
        self.assertAlmostEqual(zeta, d["zeta"], delta=1e-6)
        self.assertAlmostEqual(d["settle_s"], 0.4, delta=0.02)
        self.assertIn("overshoot_pct", d["predicted"])
        self.assertTrue(said(d, "starting point"))
        self.assertFalse(any(k.endswith(("/kV", "/kS", "/kG", "/kCos", "/vComp")) for k in d["values"]), d["values"])

    def test_a_range_narrower_than_the_answer_is_said(self):
        d = R.design_mechanism(basis(ranges=dict(RANGES, kP=(0.0, 0.01))), 0.4, 5)
        self.assertEqual(d["values"]["Arm/kP"], 0.01)
        self.assertTrue(said(d, "range", "warn"))

    def test_the_simulator_gets_kp_alone(self):
        d = R.design_mechanism(basis(period=0.02, use_kd=False), 0.6, 5)
        self.assertTrue(d["ok"], d)
        self.assertEqual(d["values"].get("Arm/kD", 0.0), 0.0)
        self.assertTrue(said(d, "simulator", "warn"))

    def test_units_it_cant_vouch_for_send_nothing(self):
        d = R.design_mechanism(basis(refuse="Its units can't be told from the run."), 0.4, 5)
        self.assertEqual((d["ok"], d["why"]), (False, "Its units can't be told from the run."))

    def test_without_the_robots_ranges_nothing_is_offered(self):
        d = R.design_mechanism(basis(ranges={}), 0.4, 5)
        self.assertFalse(d["ok"])
        self.assertIn("range", d["why"])

    def test_a_flywheel_is_refused(self):
        self.assertFalse(R.design_mechanism(basis(kind="FLYWHEEL"), 0.4, 5)["ok"])


class ChosenGainsInTheModel(unittest.TestCase):
    """modeltune.compute with ``pd``: the gains asked for, held the way the LQR's are."""

    def compute(self, **kw):
        return M.compute(dict(ARM), "PIVOT", VOLTS, 0.0, 60.0, 40, "NEO", 1, angle_rad_per_unit=math.pi / 180,
                         control="Position", **kw)

    def test_they_replace_the_lqrs(self):
        g = self.compute(pd={"kP": 3.0, "kD": 0.05})["gains"]
        self.assertEqual((g["kP"], g["kD"], g["kI"], g["kd_capped"]), (3.0, 0.05, 0.0, False))
        self.assertNotEqual(self.compute()["gains"]["kP"], 3.0)

    def test_kd_is_still_held_and_still_left_out(self):
        g = self.compute(pd={"kP": 3.0, "kD": 0.05}, kd_max=0.01)["gains"]
        self.assertEqual((g["kD"], g["kd_capped"]), (0.01, True))
        self.assertEqual(self.compute(pd={"kP": 3.0, "kD": 0.05}, use_kd=False)["gains"]["kD"], 0.0)

    def test_the_prediction_is_of_those_gains(self):
        soft, hard = self.compute(pd={"kP": 0.4, "kD": 0.0})["predicted"], self.compute(pd={"kP": 6.0, "kD": 0.0})["predicted"]
        self.assertNotEqual(soft, hard)

    def test_a_speed_loop_ignores_them(self):
        a = M.compute({"kS": 0.1, "kV": 0.002, "kA": 0.0004}, "FLYWHEEL", VOLTS, 0.02, 3000.0)
        b = M.compute({"kS": 0.1, "kV": 0.002, "kA": 0.0004}, "FLYWHEEL", VOLTS, 0.02, 3000.0, pd={"kP": 9.0, "kD": 1.0})
        self.assertEqual(a["gains"], b["gains"])


# ---------------------------------------------------------------------------- the page's routes

class TheRoutes(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for p in (mock.patch.object(runs, "RUNS", d.name), mock.patch.dict(runs._SUMMARIES, clear=True),
                  mock.patch.dict(runs._INDEX, {"loaded_for": None, "dirty": False}),
                  mock.patch.dict(server._RESPONSES, clear=True),
                  mock.patch.object(server.S, "project", types.SimpleNamespace(name="Peashooter", data={})),
                  mock.patch.object(server.S, "link", None)):
            p.start()
            self.addCleanup(p.stop)
        self.stamp = 0

    def keep(self, doc, report=None, practice=False, **over):
        self.stamp += 1
        doc = dict(doc, outcome="DONE", **over)
        doc.setdefault("env", "BLOCKS")
        with mock.patch.object(runs.time, "strftime", lambda *_: f"20261225-0930{self.stamp:02d}"):
            return os.path.basename(runs.save(doc, report or {"summary": ""}, doc.get("gains") or {}, practice=practice))

    def measuring(self, **over):
        doc = {"test": "system_id", "notes": ["system: Arm (PIVOT, degrees)"], "robot": {"name": "Peashooter"}, "channels": {"t": [0.0]}}
        return self.keep(dict(doc, **over), {"summary": "", "basis": basis(), "computed": {"model_gains": {"kP": 2.0, "kD": 0.08}}})

    def test_a_steering_run_is_read_once_and_kept(self):
        f = self.keep(steer_doc())
        with mock.patch.object(R, "steer", wraps=R.steer) as read:
            a = server.api_response({"file": f})
            b = server.api_response({"file": f})
        self.assertTrue(a["ok"], a)
        self.assertEqual((a["test"], a["file"], a, read.call_count), ("steer_step", f, b, 1))

    def test_one_pod_is_read_on_its_own_gains(self):
        f = self.keep(steer_doc(own={"Pod/frontleft/Steer/kP": 0.02}))
        r = server.api_response({"file": f, "pod": "frontleft"})
        self.assertEqual((sorted(r["pods"]), r["gains"]["kP"]), (["frontleft"], 0.02))

    def test_a_mechanisms_step_test_is_compared_with_its_newest_model(self):
        step = self.keep(step_doc())
        self.assertIsNone(server.api_response({"file": step})["predicted"])
        self.measuring(env="SIM")                      # the simulator's model is never a robot's
        self.measuring(robot={"name": "Black team"})   # nor another robot's
        self.assertIsNone(server.api_response({"file": step})["model_file"])
        m = self.measuring()
        r = server.api_response({"file": step})        # a new model: read again, not served from before
        self.assertEqual(r["model_file"], m)
        self.assertTrue(said(r, "can be trusted", "ok"), r["lines"])

    def test_the_newest_step_test_of_a_mechanism_is_found_by_its_name(self):
        self.assertFalse(server.api_response({"system": "Arm"})["ok"])
        self.keep(step_doc(), practice=True)
        first = self.keep(step_doc())
        self.assertEqual(server.api_response({"system": "Arm"})["file"], first)
        self.assertFalse(server.api_response({"system": "Lift"})["ok"])
        m = self.measuring()
        self.assertEqual(server.api_response({"system": "Arm", "kind": "model"})["file"], m)

    def test_other_runs_are_not_read_this_way(self):
        f = self.keep({"test": "drive_step", "channels": {"t": [0.0]}, "robot": {"name": "Peashooter"}})
        r = server.api_response({"file": f})
        self.assertEqual((r["ok"], r["why"]), (False, server.NOT_READ))
        self.assertFalse(server.api_response({"file": "nothing_steer_step_x.json"})["ok"])

    def test_gains_for_a_wanted_answer_from_a_steering_run(self):
        f = self.keep(steer_doc())
        d = server.api_response_design({"file": f, "settle_s": "0.36", "overshoot_pct": 5})
        self.assertTrue(d["ok"], d)
        self.assertEqual(sorted(d["values"]), ["Steer/kD", "Steer/kP"])
        self.assertFalse(server.api_response_design({"file": f})["ok"])
        self.assertFalse(server.api_response_design({"file": f, "settle_s": "soon"})["ok"])

    def test_gains_for_a_wanted_answer_from_a_mechanisms_model(self):
        step = self.keep(step_doc())
        none = server.api_response_design({"file": step, "settle_s": 0.4, "overshoot_pct": 5})
        self.assertEqual(none["ok"], False)
        self.assertIn("measure it once", none["why"])
        m = self.measuring()
        for q in ({"file": step}, {"file": m}, {"system": "Arm"}, {"system": "Arm", "kind": "model"}):
            d = server.api_response_design(dict(q, settle_s=0.4, overshoot_pct=5))
            self.assertTrue(d["ok"], (q, d))
            self.assertIn("Arm/kP", d["values"])

    def test_working_out_gains_sends_nothing(self):
        from slothtune import standardnt
        self.assertNotIn("/api/response/design", standardnt.ROBOT_WRITES)
        self.assertIs(server.POST["/api/response/design"], server.api_response_design)
        self.assertIs(server.GET["/api/response"], server.api_response)


if __name__ == "__main__":
    unittest.main()
