"""Decision 607: a pod whose readings freeze during a test is named and the run isn't scored."""
import math
import random
import unittest

from slothtune import advisor, autotune
from slothtune.tests.test_autotune import STEER, spread, tune

NAMES = ["frontleft", "frontright", "backleft", "backright"]


def doc(test, ch, **kw):
    return {"test": test, "channels": ch, "meta": {}, "env": "FIELD", "outcome": "DONE", "robot": {"modules": NAMES}, **kw}


def steer(dead=None, at=2.0, stuck=False, pods=range(4)):
    """Steps of 45 degrees every 0.6 s for 6 s at 200 Hz. ``stuck``: a jammed pod, whose last digits still move."""
    r, n = random.Random(1), 1200
    t = [k / 200 for k in range(n)]
    ch = {"t": t}
    for i in range(4):
        sp = [45.0 * (int(x / 0.6) % 2) if i in pods else 0.0 for x in t]
        x, out = 0.0, []
        for k in range(n):
            if not (i == dead and stuck and t[k] >= at):
                x += (sp[k] - x) * 0.1
            out.append(x + r.gauss(0, 0.02) if i in pods else 0.0)
        if i == dead and not stuck:
            out = [v if tt < at else out[int(at * 200)] for v, tt in zip(out, t)]
        ch[f"m{i}.sp"], ch[f"m{i}.steer"] = sp, out
    return ch


def roll(dead=None, at=1.0, value=None, pods=range(4), sp=False):
    r, n = random.Random(2), 800
    t = [k / 200 for k in range(n)]
    ch = {"t": t, "heading": [r.gauss(0, 0.05) for _ in t]}
    for i in range(4):
        v = [min(1.5, x) + r.gauss(0, 0.01) if i in pods else 0.0 for x in t]
        if i == dead:
            v = [a if tt < at else (v[int(at * 200)] if value is None else value) for a, tt in zip(v, t)]
        ch[f"m{i}.v"] = v
        if sp:
            ch[f"m{i}.sp"] = [1.5 if i in pods else 0.0] * n
    return ch


class Frozen(unittest.TestCase):
    def found(self, d):
        return advisor.pods_frozen(d)

    def test_steering_frozen_partway(self):
        d = doc("steer_step", steer(dead=1, at=3.1))
        f = self.found(d)
        self.assertEqual((f["part"], f["code"]), ("frontright", "pod.frozen"))
        self.assertIn("from 3.6 s", f["why"])
        rep = advisor.analyze(d)
        self.assertEqual((rep["score"], rep["cost"], rep["targets"]), (None, None, []))

    def test_a_jammed_pod_is_not_a_quiet_one(self):
        self.assertIsNone(self.found(doc("steer_step", steer(dead=1, stuck=True))))

    def test_good_pods_and_pods_left_out(self):
        self.assertIsNone(self.found(doc("steer_step", steer())))
        self.assertIsNone(self.found(doc("steer_step", steer(pods=[2]))), "the others weren't asked to turn")
        self.assertIsNone(self.found(doc("straight", roll())))
        self.assertIsNone(self.found(doc("drive_step", roll(pods=[2], sp=True))))

    def test_a_wheel_that_reads_zero_its_last_speed_or_nothing(self):
        for value in (0.0, None, float("nan")):
            for test in ("straight", "spin", "drive_ff"):
                self.assertEqual(self.found(doc(test, roll(dead=2, value=value)))["part"], "backleft", (test, value))

    def test_one_pod_on_its_own_is_judged_by_what_it_was_told(self):
        ch = {k: v for k, v in roll(dead=2, value=0.0, sp=True).items() if k in ("t", "heading") or k.startswith("m2.")}
        self.assertEqual(self.found(doc("drive_step", ch))["part"], "backleft")

    def test_two_pods(self):
        ch = steer(dead=1)
        ch["m3.steer"] = steer(dead=3)["m3.steer"]
        self.assertEqual(self.found(doc("steer_step", ch))["part"], ["frontright", "backright"])

    def test_not_in_the_simulator_or_practice(self):
        self.assertIsNone(self.found(doc("steer_step", steer(dead=1), env="SIM")))
        self.assertIsNone(self.found(doc("steer_step", steer(dead=1), practice=True)))

    def test_a_steering_motor_that_reads_nothing_does_not_crash_the_report(self):
        ch = steer()
        for i in range(4):
            ch[f"m{i}.motor"] = [0.0] * 1200 if i == 1 else list(ch[f"m{i}.steer"])
        self.assertTrue(math.isfinite(len(advisor.analyze(doc("steer_step", ch, meta={"steer_gear_ratio": 46.0}))["findings"])))


class GoesQuiet:
    """The practice pods passed off as a real robot, whose frontright freezes in the second run."""

    def __init__(self):
        self.inner, self.runs = autotune.PracticeRunner(spread(STEER, "Steer", [0.004] * 4), surface="floor"), 0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def run(self, test):
        self.runs += 1
        d, outcome, message = self.inner.run(test)
        d = dict(d, practice=False, env="BLOCKS", channels=dict(d["channels"]))
        for i in range(4):   # practice pods have no sensor noise; a real encoder's last digits move
            d["channels"][f"m{i}.steer"] = [x + 0.01 * (k % 3) for k, x in enumerate(d["channels"][f"m{i}.steer"])]
        if self.runs == 2:
            v = d["channels"]["m1.steer"]
            d["channels"]["m1.steer"] = v[: len(v) // 2] + [v[len(v) // 2]] * (len(v) - len(v) // 2)
        return d, outcome, message


class AutoTune(unittest.TestCase):
    def test_it_stops_and_names_the_pod(self):
        for method in ("smart", "advice"):
            r = GoesQuiet()
            _, res = tune(r, "steer", method=method)
            self.assertEqual((r.runs, res["state"]), (2, "stopped"), method)
            self.assertIn("frontright stopped sending steering angles", res["message"])
            why = {p["pod"]: p["reason"] for p in res["pods"]}
            self.assertIn("Needs a person", why["frontright"])
            self.assertIn("because frontright", why["backleft"])


if __name__ == "__main__":
    unittest.main()
