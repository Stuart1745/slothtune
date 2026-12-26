"""Decisions 401 to 406 and 414: what Black team's two days of runs on blocks (12-03 and 12-05) showed
the auto-tune should do differently, and Stuart's 12-24 option to keep tuning until every goal is met.

401 a tired battery scores the same gains unevenly: the tune asks for a charged one, once a battery.
402 a drive PID is never tuned on a feedforward nobody measured.
403 a feedforward run the robot stopped part-way keeps what it had measured.
404 the motor is read from kV on blocks too; the gear ratio and wheel size cancel in that check.
405 a smart tune starts from this robot's earlier runs.
406 a step with a hole in its samples isn't judged.
414 keep going until every goal is met: no question every few rounds."""

import math
import os
import time
import unittest
from unittest import mock

from slothtune import advisor, analysis
from slothtune import autotune as A

HERE = os.path.dirname(os.path.abspath(__file__))
STEER = {"Steer/kP": 0.01, "Steer/kD": 0.005, "Steer/kI": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25}
DRIVE = {"Drive/kP": 0.1, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": 0.0}
PODS = ["frontleft", "frontright", "backleft", "backright"]


class Runner:
    """A robot with no physics: every run is DONE, with the bus voltage it is told to show."""

    def __init__(self, gains, volts=(), pods=("frontleft",), floor=False):
        self.g, self.applied, self.n, self.volts = dict(gains), [], 0, list(volts)
        self.pods, self.floor, self.tests = list(pods), floor, []

    def modules(self):
        return list(self.pods)

    def gains(self):
        return dict(self.g)

    def on_floor(self):
        return self.floor

    def context(self, loop):
        return {}

    def apply(self, values, why):
        self.applied.append((dict(values), why))
        self.g.update(values)

    def invert_fix(self, module, what):
        return None

    def doc(self, test):
        v = self.volts[min(self.n - 1, len(self.volts) - 1)] if self.volts else None
        ch = {} if v is None else {"t": [i * 0.02 for i in range(30)], "vbus": [v] * 30}
        return {"test": test, "channels": ch, "gains": dict(self.g), "env": "FIELD" if self.floor else "BLOCKS"}

    def run(self, test, args=None):
        self.n += 1
        self.tests.append(test)
        return self.doc(test), "DONE", ""


def flat(cost=10.0, score=50, goals=None):
    """An advisor that says the same of every run."""
    def analyze(doc, g, **_):
        return {"cost": cost(g) if callable(cost) else cost, "score": score, "next": None, "targets": goals or []}
    return analyze


def until(t, state, timeout=20.0):
    end = time.time() + timeout
    while t.state != state and time.time() < end:
        time.sleep(0.01)
    return t.state == state


# ------------------------------------------------------------------------------------------ 401
class Battery401(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(A.advisor, "analyze", flat())
        patch.start()
        self.addCleanup(patch.stop)

    def tune(self, volts, rounds=6):
        r = Runner(STEER, volts)
        t = A.SharedTune(r, "steer", check_every=0, max_rounds=rounds, method="advice")
        self.addCleanup(lambda: (t.stop(), A.wait(t, 30)))
        t.start()
        return r, t

    def test_a_run_that_starts_under_12_volts_asks_for_a_charged_battery_once(self):
        r, t = self.tune([12.4, 11.7, 11.6, 11.6, 11.5, 11.5])
        self.assertTrue(until(t, "paused", 10.0))
        self.assertIn("the battery reads 11.7 V", t.message)
        self.assertIn("Continue also carries on with this battery", t.message)
        self.assertEqual(r.n, 2, "after the run that showed it, before the next")
        t.resume()
        A.wait(t, 30)
        self.assertEqual(t.state, "finished")
        self.assertEqual(r.n, 6, "asked once: the other low runs went straight through")
        self.assertTrue(any("the battery read 11.7 V" in n for n in t.notes), t.notes)

    def test_a_battery_that_has_fallen_far_from_where_it_began_asks_too(self):
        r, t = self.tune([13.0, 12.9, 12.3, 12.3])
        self.assertTrue(until(t, "paused", 10.0))
        self.assertIn("reads 12.3 V before a run, down from 13.0 V", t.message)
        self.assertEqual(r.n, 3)

    def test_a_charged_battery_never_asks(self):
        r, t = self.tune([12.6, 12.5, 12.5, 12.4], rounds=4)
        A.wait(t, 30)
        self.assertEqual((t.state, r.n), ("finished", 4))
        self.assertFalse(any("battery" in n for n in t.notes), t.notes)

    def test_a_swapped_battery_restarts_the_robot_and_the_tunes_gains_go_back(self):
        r, t = self.tune([11.8, 12.7, 12.7, 12.7], rounds=4)
        self.assertTrue(until(t, "paused", 10.0))
        mine = r.gains()
        r.g = {}                         # the robot is off while the battery is out
        t.resume()
        end = time.time() + 10
        while "isn't connected" not in t.message and time.time() < end:
            time.sleep(0.01)
        self.assertIn("isn't connected", t.message)
        self.assertEqual(t.state, "paused")
        r.g = dict(mine, **{"Steer/kP": 0.02})   # it came back on its saved gains
        r.applied.clear()
        t.resume()
        A.wait(t, 30)
        self.assertEqual(r.applied[0], ({"Steer/kP": 0.01}, "Auto-tune: back on its own gains after the robot restarted"))
        self.assertEqual(r.n, 4, "the new battery, at 12.7 V, is never asked about")

    def test_practice_runs_are_never_judged_on_their_battery(self):
        r = Runner(STEER, [11.0, 11.0])
        t = A.AutoTune(r, "steer", check_every=0, max_rounds=2, method="advice")
        t._battery(dict(r.doc("steer_step"), practice=True))
        self.assertIsNone(getattr(r, "batt", None))

    def test_each_run_keeps_how_warm_its_motors_were(self):
        with open(os.path.join(os.path.dirname(HERE), "server.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('doc["temps_c"] = temps', src)
        self.assertIn('for k in ("drive", "steer")}', src)


# ------------------------------------------------------------------------------------------ 402
def drive_doc(over=1.15, bump=0.25):
    """A drive_step run on the floor whose wheels settle at ``over`` times the speed asked (a kV that is
    wrong by that much), after going ``bump`` of the step past it."""
    t = [i / 100.0 for i in range(500)]
    sp = [0.0 if x < 0.5 else 0.5 if x < 1.5 else 1.0 if x < 2.5 else 0.5 if x < 3.5 else 0.0 for x in t]
    ch = {"t": t, "sp": sp}
    for i in range(4):
        v, y, r0, start, prev = [], 0.0, 0.0, 0, sp[0]
        for k, s in enumerate(sp):
            if s != prev:
                start, r0, prev = k, y, s
            dt, d = (k - start) / 100.0, s * over - r0
            y = r0 + d * (1 - math.exp(-dt / 0.05)) + d * bump * (dt / 0.1) * math.exp(1 - dt / 0.1)
            v.append(y)
        ch[f"m{i}.v"] = v
    return {"test": "drive_step", "env": "FIELD", "channels": ch, "robot": {"modules": PODS}, "meta": {}}


class FeedforwardFirst402(unittest.TestCase):
    def test_with_no_feedforward_measured_it_comes_before_any_advice_on_overshoot(self):
        rep = advisor.drive_report(drive_doc(), dict(DRIVE))
        self.assertGreater(next(x["value"] for x in rep["targets"] if x["name"].startswith("overshoot")), 20)
        self.assertIn("measure the feedforward first", rep["next"]["title"])
        self.assertEqual(rep["next"]["action"]["test"], "drive_ff")
        self.assertIn("judge it once the feedforward is measured", rep["next"]["why"])

    def test_with_one_measured_overshoot_is_the_loops(self):
        g = dict(DRIVE, **{f"FF/{p}/{k}": v for p in PODS for k, v in (("kS", 0.15), ("kV", 2.5))})
        rep = advisor.drive_report(drive_doc(), g)
        self.assertNotIn("measure the feedforward first", rep["next"]["title"])

    def tune(self, gains, ff_gives=True, **kw):
        r = Runner(gains, pods=PODS)

        def analyze(doc, g, **_):
            if doc.get("test") == "drive_ff":
                return {"modules": {p: {"ok": True, "kS": 0.15, "kV": 2.13, "r2": 0.999} if ff_gives else {"ok": False, "reason": "nothing"}
                                    for p in PODS}, "next": None}
            return {"cost": 5.0, "score": 60, "next": None, "targets": []}
        with mock.patch.object(A.advisor, "analyze", analyze):
            t = A.SharedTune(r, "drive", check_every=0, max_rounds=2, method="advice", **kw)
            t.start()
            A.wait(t, 60)
        return r, t

    def test_a_real_robots_drive_tune_measures_it_first_when_nobody_has(self):
        r, t = self.tune(DRIVE, ff_needed=True)
        self.assertTrue(t.ff_first)
        self.assertEqual(r.tests[:A.FF_RUNS], ["drive_ff"] * A.FF_RUNS)
        self.assertIn("drive_step", r.tests[A.FF_RUNS:])
        self.assertTrue(any("No feedforward had been measured" in n for n in t.notes), t.notes)

    def test_with_one_on_the_robot_it_goes_straight_to_the_pid(self):
        r, t = self.tune(dict(DRIVE, **{"FF/frontleft/kS": 0.12}), ff_needed=True)
        self.assertFalse(t.ff_first)
        self.assertNotIn("drive_ff", r.tests)

    def test_practice_and_the_tests_are_left_as_they_were(self):
        r, t = self.tune(DRIVE)
        self.assertFalse(t.ff_first)

    def test_a_feedforward_stage_that_measures_nothing_stops_it_before_the_pid(self):
        r, t = self.tune(DRIVE, ff_gives=False, ff_needed=True)
        self.assertEqual(t.state, "stopped")
        self.assertIn("Stopped before the PID: the feedforward wasn't measured", t.message)
        self.assertNotIn("drive_step", r.tests)
        self.assertTrue(all(p.status == "stopped" for p in t.pods))

    def test_tune_everything_skips_a_drive_stage_with_no_feedforward(self):
        with open(A.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('self.ff_none[st["where"]] = not kvs', src)
        self.assertIn('if st.get("loop") == "drive" and self.ff_none.get(st["where"]) and not ff_measured(self.runner.gains()):', src)
        self.assertTrue(A.ff_measured({"FF/frontleft/kS": 0.1}))
        self.assertFalse(A.ff_measured({"FF/frontleft/kS": 0.0, "FF/frontleft/kV": 2.5}))


# ------------------------------------------------------------------------------------------ 403, 404
def ff_doc(kv=2.13, seconds=3.0, noise=0.0, env="BLOCKS"):
    """A drive_ff run on blocks: each free wheel's volts against its speed, a slow ramp."""
    n = int(seconds * 100)
    t = [i / 100.0 for i in range(n)]
    ch = {"t": t}
    for i in range(4):
        v = [0.06 + 1.5 * k / n for k in range(n)]
        ch[f"m{i}.v"] = v
        ch[f"m{i}.volts"] = [0.15 + kv * (1 + 0.004 * i) * x + noise * math.sin(7.0 * k) for k, x in enumerate(v)]
    return {"test": "drive_ff", "env": env, "channels": ch, "robot": {"modules": PODS}, "meta": {}}


BLACK = {"drive_gear": 4.71, "wheel_d_in": 3.0, "drive_kind": "neo"}
SHOOK = "NOT on blocks: the chassis is moving (it shook at 8.4 ft/s^2)."


class StoppedRun403(unittest.TestCase):
    def test_the_bar_a_part_run_has_to_pass(self):
        good = {p: {"ok": True, "kS": 0.15, "kV": 2.13, "r2": 0.995, "samples": 300} for p in PODS}
        rep = {"test": "drive_ff", "env": "BLOCKS", "modules": good}
        self.assertEqual(advisor.partial_ff(rep)["FF/frontleft/kV"], 2.13)
        self.assertNotIn("FF/frontleft/kA", advisor.partial_ff(rep))
        for spoil in ({"r2": 0.97}, {"samples": 120}, {"ok": False}, {"kV": -2.0}):
            bad = dict(good, backleft=dict(good["backleft"], **spoil))
            self.assertIsNone(advisor.partial_ff(dict(rep, modules=bad)), spoil)
        self.assertIsNone(advisor.partial_ff(dict(rep, test="drive_step")))

    def test_a_run_the_robot_stopped_offers_what_it_had_measured(self):
        doc = dict(ff_doc(), outcome="ABORTED", message=SHOOK)
        rep = advisor.analyze(doc, {}, history=[])
        self.assertTrue(rep["next"]["title"].startswith("Stopped before it finished"))
        kept = next(f for f in rep["findings"] if f["title"].startswith("It had already measured the feedforward"))
        self.assertEqual(kept["action"]["type"], "gains")
        self.assertAlmostEqual(kept["action"]["values"]["FF/frontleft/kV"], 2.13, places=2)
        self.assertIn("live only", kept["why"])

    def test_too_short_a_run_offers_nothing(self):
        rep = advisor.analyze(dict(ff_doc(seconds=1.2), outcome="ABORTED", message=SHOOK), {}, history=[])
        self.assertFalse(any(f["title"].startswith("It had already measured") for f in rep["findings"]))

    def test_a_run_a_person_stopped_is_left_alone(self):
        rep = advisor.analyze(dict(ff_doc(), outcome="ABORTED", message="Aborted from the laptop."), {}, history=[])
        self.assertFalse(any(f["title"].startswith("It had already measured") for f in rep["findings"]))

    def test_the_feedforward_stage_uses_it_and_still_stops(self):
        r = Runner(DRIVE, pods=PODS)
        r.run = lambda test, args=None: (ff_doc(), "ABORTED", SHOOK)
        t = A.FeedforwardTune(r, runs=12)
        t.start()
        res = A.wait(t, 60)
        self.assertEqual(res["state"], "stopped")
        self.assertIn("It had already measured the feedforward, which is on the robot now", res["message"])
        self.assertAlmostEqual(r.g["FF/backright/kV"], 2.13 * 1.012, places=2)
        self.assertTrue(any("was stopped" in n and "its fit is kept" in n for n in res["notes"]), res["notes"])


class Motor404(unittest.TestCase):
    def test_on_blocks_the_free_wheel_names_the_motor(self):
        F, ident = advisor.motor_identity_findings([2.13] * 4, BLACK, blocks=True)
        self.assertEqual(ident["kind"], "vortex")
        self.assertAlmostEqual(ident["rpm_per_volt"], 554, delta=3)
        self.assertEqual(F[0]["level"], "error")
        self.assertIn("The config says NEO, but the drive motors spin like a NEO Vortex", F[0]["title"])
        self.assertIn("gear ratio and the wheel size cancel", F[0]["why"])
        F, _ = advisor.motor_identity_findings([2.13] * 4, dict(BLACK, drive_kind="vortex"), blocks=True)
        self.assertEqual(F[0]["level"], "info")

    def test_a_feedforward_run_on_blocks_says_it(self):
        rep = advisor.analyze(ff_doc(), {}, history=[], **BLACK)
        self.assertEqual(rep["motor"]["kind"], "vortex")
        self.assertTrue(any(f["title"].startswith("The config says NEO") for f in rep["findings"]))

    def test_the_stage_blames_the_motor_not_the_gearing(self):
        r = Runner(dict(DRIVE, **{f"FF/{p}/kV": 2.42 for p in PODS}), pods=PODS)
        r.run = lambda test, args=None: (ff_doc(), "DONE", "")
        t = A.FeedforwardTune(r, runs=2)
        t.start()
        res = A.wait(t, 60)
        titles = [f["title"] for f in res["problems"]]
        self.assertEqual(len(titles), 4, titles)
        self.assertIn("is -12% from the 2.42 it started on", titles[0])
        self.assertIn("gear ratio and wheel size cancel", res["problems"][0]["why"])
        self.assertEqual(A.KV_OFF, 0.10, "2.13 against a default 2.50 passed the old 15%")

    def test_black_teams_drive_motors_are_vortexes_in_our_copy(self):
        from slothtune import cli
        try:
            p = cli.resolve_project("Black team")
        except Exception as e:  # noqa: BLE001 - the copy without the robots has none to check
            self.skipTest(str(e))
        self.assertEqual(p.drive_kind(), "vortex")
        self.assertEqual(advisor.motor_identity_findings([2.13] * 4, advisor.robot_context(p), blocks=True)[0][0]["level"], "info")


# ------------------------------------------------------------------------------------------ 405
class Earlier405(unittest.TestCase):
    def tune(self, docs, method="smart", rounds=5, **kw):
        r = Runner(STEER)
        r.prior_runs = lambda test: docs
        seen = []
        real = A.optimize.next_gains

        def spy(history, keys, **k):
            seen.append(len(history))
            return real(history, keys, **k)
        cost = lambda g: 5 + abs(math.log(g["Steer/kP"] / 0.02))   # noqa: E731
        with mock.patch.object(A.advisor, "analyze", flat(cost)), mock.patch.object(A.optimize, "next_gains", spy):
            t = A.SharedTune(r, "steer", check_every=0, max_rounds=rounds, method=method, use_prior=True, **kw)
            t.start()
            A.wait(t, 60)
        return r, t, seen

    def earlier(self, kp, **other):
        return {"test": "steer_step", "channels": {}, "gains": dict(STEER, **{"Steer/kP": kp}, **other), "outcome": "DONE"}

    def test_the_search_counts_earlier_runs_as_tried(self):
        docs = [self.earlier(k) for k in (0.005, 0.01, 0.02, 0.04)]
        r, t, seen = self.tune(docs)
        self.assertEqual(t.prior_runs, 4)
        self.assertEqual(len(t.pods[0].prior), 4)
        self.assertTrue(any("Starts from 4 earlier runs on this robot" in n for n in t.notes), t.notes)
        self.assertTrue(seen and min(seen) >= 5, "every search step saw this tune's rounds and the four before")
        self.assertEqual(len(t.pods[0].history), t.round, "its own history is only what it ran")

    def noisy_tune(self, docs, rounds=6):
        """As :meth:`tune`, on a robot whose rounds differ: no two runs of the same gains cost the same."""
        r = Runner(STEER)
        r.prior_runs = lambda test: docs
        n = [0]

        def analyze(doc, g, **_):
            n[0] += 1
            return {"cost": 5 + abs(math.log(g["Steer/kP"] / 0.02)) + 0.3 * math.sin(n[0] * 1.7), "score": 50,
                    "next": None, "targets": []}
        with mock.patch.object(A.advisor, "analyze", analyze):
            t = A.SharedTune(r, "steer", check_every=0, max_rounds=rounds, method="smart", use_prior=True)
            t.start()
            A.wait(t, 60)
        return t

    def test_earlier_runs_of_the_same_gains_say_how_much_rounds_differ(self):
        # Decision 454: the noise rounds are not run again when earlier runs already measured it.
        t = self.noisy_tune([self.earlier(0.02) for _ in range(4)] + [self.earlier(0.01)])
        p = t.pods[0]
        self.assertIsNotNone(p.prior_noise())
        self.assertGreater(p.prior_noise()[0], 0)
        self.assertEqual(p.starts, 1, "the starting gains ran once, not three times")
        self.assertTrue(any("comes from this robot's earlier runs" in x and "1 time instead of 3" in x for x in t.notes), t.notes)

    def test_without_them_the_noise_is_measured_here_as_before(self):
        t = self.noisy_tune([])
        p = t.pods[0]
        self.assertIsNone(p.prior_noise())
        self.assertEqual(p.starts, A.NOISE_ROUNDS)
        self.assertFalse(any("comes from this robot's earlier runs" in x for x in t.notes))
        # Earlier runs that never repeat a gain say nothing about noise either.
        t = self.noisy_tune([self.earlier(k) for k in (0.005, 0.01, 0.04)])
        self.assertIsNone(t.pods[0].prior_noise())
        self.assertEqual(t.pods[0].starts, A.NOISE_ROUNDS)

    def test_this_tunes_own_rounds_win_once_they_have_measured_it(self):
        p = A.Pod("frontleft") if hasattr(A, "Pod") else None
        if p is None:
            self.skipTest("no Pod class")
        g = {"Steer/kP": 0.02}
        p.prior = [(g, 5.0), (g, 9.0), (g, 1.0)]
        self.assertAlmostEqual(p.noise()[0], 4.0, places=6)
        p.history = [(g, 5.0, 1), (g, 5.2, 2), (g, 4.8, 3)]
        self.assertAlmostEqual(p.noise()[0], 0.2, places=6)

    def test_runs_with_another_setting_changed_are_left_out(self):
        docs = [self.earlier(0.02, **{"Steer/RampS": 0.0}), self.earlier(0.02, **{"Steer/IZone": 3.0}), self.earlier(0.03)]
        r, t, _ = self.tune(docs)
        self.assertEqual(t.prior_runs, 1)

    def test_only_a_smart_tune_reads_them_and_a_reader_that_fails_costs_nothing(self):
        r, t, _ = self.tune([self.earlier(0.02)], method="advice", rounds=2)
        self.assertEqual(t.prior_runs, 0)
        bad = Runner(STEER)
        bad.prior_runs = lambda test: 1 / 0
        with mock.patch.object(A.advisor, "analyze", flat()):
            t = A.SharedTune(bad, "steer", check_every=0, max_rounds=2, method="smart", use_prior=True)
            t.start()
            A.wait(t, 60)
        self.assertEqual(t.round, 2)
        self.assertTrue(any("Earlier runs weren't read" in n for n in t.notes))


# ------------------------------------------------------------------------------------------ 406
class Holes406(unittest.TestCase):
    def run_with(self, hole_at=None, hole=0.15):
        """Twelve 0.6 s steps at 200 Hz; the samples between ``hole_at`` and ``hole`` s later are missing."""
        t, sp, y = [], [], []
        for k, target in enumerate([0, 10, 0, -10, 0, 45, 0, -45, 0, 90, 0, -90, 0]):
            for i in range(120):
                now = k * 0.6 + i / 200.0
                if hole_at is not None and hole_at <= now < hole_at + hole:
                    continue
                t.append(now)
                sp.append(270.0 + target)
                prev = 270.0 + ([0, 10, 0, -10, 0, 45, 0, -45, 0, 90, 0, -90, 0][k - 1] if k else 0)
                y.append(sp[-1] + (prev - sp[-1]) * math.exp(-(i / 200.0) / 0.03))
        return t, sp, y

    def test_a_step_with_a_hole_is_marked_and_left_out(self):
        t, sp, y = self.run_with(hole_at=3.02)
        steps = analysis.analyze_steps(t, sp, y, tol_abs=1.0)
        holed = [s for s in steps if s.get("hole_s")]
        self.assertEqual(len(holed), 1)
        self.assertAlmostEqual(holed[0]["hole_s"], 0.15, delta=0.02)
        summ = analysis.summarize_steps(steps)
        self.assertEqual(summ["all"]["holes"], 1)
        self.assertEqual(summ["all"]["count"], 11)

    def test_whole_runs_have_none(self):
        steps = analysis.analyze_steps(*self.run_with(), tol_abs=1.0)
        self.assertFalse(any(s.get("hole_s") for s in steps))
        self.assertNotIn("holes", analysis.summarize_steps(steps)["all"])

    def test_with_too_few_whole_steps_left_they_are_all_judged(self):
        steps = analysis.analyze_steps(*self.run_with(hole_at=3.02), tol_abs=1.0)[4:7]
        self.assertTrue(any(s.get("hole_s") for s in steps))
        self.assertEqual(analysis.summarize_steps(steps)["all"]["count"], 3)

    def test_the_steering_report_says_so(self):
        t, sp, y = self.run_with(hole_at=3.02)
        doc = {"test": "steer_step", "env": "BLOCKS", "robot": {"modules": ["frontleft"]}, "meta": {},
               "channels": {"t": t, "m0.sp": sp, "m0.steer": y, "m0.motor": y}}
        rep = advisor.steer_report(doc, STEER)
        f = next(x for x in rep["findings"] if "a hole in the samples" in x["title"])
        self.assertTrue(f["title"].startswith("1 step not judged"), f["title"])
        self.assertEqual(f["level"], "info")


# ------------------------------------------------------------------------------------------ 414
class UntilMet414(unittest.TestCase):
    MISSED = [advisor._grade("overshoot (%)", 7.2, 5.0), advisor._grade("settling time", 0.2, 0.3, unit="s")]

    def test_it_never_stops_to_ask_and_has_a_far_ceiling(self):
        t = A.AutoTune(Runner(STEER), "steer", until_met=True)
        self.assertEqual(t.check_every, 0)
        self.assertEqual(t.max_rounds, A.UNTIL_MAX_ROUNDS)
        self.assertTrue(t.to_json()["until_met"])
        self.assertEqual(A.AutoTune(Runner(STEER), "steer").check_every, A.CHECK_EVERY)

    def test_a_pod_that_stops_getting_closer_ends_and_says_what_it_misses(self):
        r = Runner(STEER)
        with mock.patch.object(A.advisor, "analyze", flat(goals=self.MISSED)):
            t = A.SharedTune(r, "steer", method="smart", until_met=True)
            t.start()
            res = A.wait(t, 120)
        self.assertEqual(res["state"], "finished")
        self.assertEqual(t.round, A.UNTIL_STALL, "round 1 set the mark; none of the next fifteen got closer")
        reason = res["pods"][0]["reason"]
        self.assertIn(f"{A.UNTIL_STALL} rounds without getting closer", reason)
        self.assertIn("Still missed at its best: overshoot (%) 7.2 (goal 5)", reason)
        self.assertNotIn("settling", reason, "a goal it met isn't listed")

    def test_while_it_keeps_getting_closer_it_keeps_going(self):
        r = Runner(STEER)
        n = [0]

        def analyze(doc, g, **_):
            n[0] += 1
            return {"cost": 50.0 * 0.9 ** n[0], "score": 50, "next": None, "targets": []}
        with mock.patch.object(A.advisor, "analyze", analyze):
            t = A.SharedTune(r, "steer", method="smart", until_met=True)
            t.max_rounds = 22
            t.start()
            A.wait(t, 120)
        self.assertGreaterEqual(t.round, 22, "no stall: it ran to the ceiling given (and then checked its best)")
        self.assertFalse(any("without getting closer" in (p.reason or "") for p in t.pods))

    def test_a_search_that_ends_on_its_own_says_what_is_missed_too(self):
        r = Runner(STEER)
        with mock.patch.object(A.advisor, "analyze", flat(goals=self.MISSED)):
            t = A.SharedTune(r, "steer", method="advice", until_met=True)
            t.start()
            A.wait(t, 120)
        self.assertIn("nothing beats round 1", t.pods[0].reason)
        self.assertIn("Still missed at its best: overshoot (%) 7.2 (goal 5)", t.pods[0].reason)

    def test_the_page_offers_it(self):
        web = os.path.join(os.path.dirname(HERE), "web")
        with open(os.path.join(web, "autotune.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('id="at-until"', js)
        self.assertIn("until_met: untilPick", js)
        with open(os.path.join(web, "tips.js"), encoding="utf-8") as fh:
            self.assertIn('"autotune.until"', fh.read())


if __name__ == "__main__":
    unittest.main()
