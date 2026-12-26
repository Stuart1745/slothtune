"""Decision 453 (Stuart 12-26, "yes to all the recommendations"): a feedforward run count that adapts, as
an option that stays OFF unless it is turned on. On 12-05 he asked for 12 runs, so 12 is what a tune runs
until the box is ticked. Ticked, the stage stops before its 12th run once every wheel's numbers have
settled: never before 4 runs, and a wheel whose runs disagree still gets all 12."""

import os
import unittest
from unittest import mock

from slothtune import autotune as A

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "..", "web")
PODS = ["frontleft", "frontright", "backleft", "backright"]
DRIVE = {"Drive/kP": 0.1, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": 0.0}


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


class Runner:
    """A robot with no physics: every run is DONE."""

    def __init__(self, gains, floor=False):
        self.g, self.floor, self.tests, self.applied = dict(gains), floor, [], []

    def modules(self):
        return list(PODS)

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

    def run(self, test, args=None):
        self.tests.append(test)
        return {"test": test, "channels": {}, "gains": dict(self.g), "n": len(self.tests)}, "DONE", ""


def fits(wobble, ka=None):
    """An advisor whose drive_ff fit moves by ``wobble`` (a share of kV) from run to run: run 1 high, run 2
    low, and so on. Any other test gets a plain score."""
    def analyze(doc, g, **_):
        if doc.get("test") != "drive_ff":
            return {"cost": 5.0, "score": 60, "next": None, "targets": []}
        n = doc.get("n", 1)
        sign = 1 if n % 2 else -1
        f = {"ok": True, "kS": 0.15 + 0.001 * sign, "kV": 2.13 * (1 + wobble * sign * (1 + 0.1 * (n % 3))), "r2": 0.999}
        if ka is not None:
            f["kA"] = ka * (1 + 0.02 * sign)
        return {"modules": {p: dict(f) for p in PODS}, "next": None}
    return analyze


def stage(wobble, floor=False, ka=None, **kw):
    r = Runner(DRIVE, floor=floor)
    with mock.patch.object(A.advisor, "analyze", fits(wobble, ka)):
        t = A.FeedforwardTune(r, **kw)
        t.start()
        res = A.wait(t, 60)
    return r, t, res


class TheRule(unittest.TestCase):
    def one(self, kvs, ks=0.15, ka=None):
        return [dict({"kS": ks, "kV": v}, **({"kA": ka[i]} if ka else {})) for i, v in enumerate(kvs)]

    def test_never_before_four_runs(self):
        self.assertEqual(A.FF_MIN_RUNS, 4)
        self.assertFalse(A.ff_settled(self.one([2.13, 2.13, 2.13]), on_blocks=True))
        self.assertTrue(A.ff_settled(self.one([2.13, 2.131, 2.129, 2.13]), on_blocks=True))

    def test_runs_that_disagree_havent_settled(self):
        self.assertFalse(A.ff_settled(self.one([2.13, 2.20, 2.05, 2.16]), on_blocks=True))

    def test_one_wild_run_means_more_runs_not_fewer(self):
        # The median barely moves, but a run that far out is a reason to look again, not to stop.
        self.assertFalse(A.ff_settled(self.one([2.13, 2.131, 2.129, 2.60]), on_blocks=True))

    def test_ks_has_its_own_tolerance_in_volts(self):
        steady = [{"kS": s, "kV": 2.13} for s in (0.15, 0.151, 0.149, 0.15)]
        loose = [{"kS": s, "kV": 2.13} for s in (0.05, 0.30, 0.10, 0.25)]
        self.assertTrue(A.ff_settled(steady, on_blocks=True))
        self.assertFalse(A.ff_settled(loose, on_blocks=True))
        self.assertEqual(A.FF_SETTLED["kS"], (0.0, 0.02))
        self.assertEqual(A.FF_SETTLED["kV"], (0.005, 0.0))

    def test_on_the_floor_ka_has_to_settle_too(self):
        kvs = [2.13, 2.131, 2.129, 2.13]
        wild_ka = [0.30, 0.10, 0.45, 0.20]
        self.assertFalse(A.ff_settled(self.one(kvs, ka=wild_ka), on_blocks=False))
        self.assertTrue(A.ff_settled(self.one(kvs, ka=wild_ka), on_blocks=True), "on blocks kA isn't kept")
        self.assertTrue(A.ff_settled(self.one(kvs, ka=[0.30, 0.301, 0.299, 0.30]), on_blocks=False))
        self.assertTrue(A.ff_settled(self.one(kvs), on_blocks=False), "no run fitted a kA: nothing to wait for")


class TheStage(unittest.TestCase):
    def test_off_it_runs_all_twelve_however_steady(self):
        r, t, res = stage(0.0005)
        self.assertEqual(A.FF_RUNS, 12)
        self.assertEqual(r.tests, ["drive_ff"] * 12)
        self.assertFalse(res["ff_adapt"])
        self.assertIsNone(res["settled_at"])
        self.assertFalse(any("settle" in n for n in res["notes"]), res["notes"])

    def test_on_and_steady_it_stops_at_four(self):
        r, t, res = stage(0.0005, adapt=True)
        self.assertEqual(r.tests, ["drive_ff"] * 4)
        self.assertEqual(res["state"], "finished", res["message"])
        self.assertEqual(res["settled_at"], 4)
        self.assertTrue(res["ff_adapt"])
        self.assertIn("The feedforward settled after 4 of 12 runs", " ".join(res["notes"]))
        self.assertIn("each wheel's median of 4 run(s)", " ".join(res["notes"]))
        self.assertAlmostEqual(r.g["FF/backright/kV"], 2.13, delta=0.01)

    def test_on_and_noisy_it_runs_all_twelve_and_says_so(self):
        r, t, res = stage(0.03, adapt=True)
        self.assertEqual(r.tests, ["drive_ff"] * 12)
        self.assertIsNone(res["settled_at"])
        self.assertIn("didn't settle early", " ".join(res["notes"]))
        self.assertIn("all 12 runs were used", " ".join(res["notes"]))

    def test_on_the_floor_a_loose_ka_keeps_it_measuring(self):
        r, t, res = stage(0.0005, floor=True, ka=0.3, adapt=True)
        self.assertEqual(len(r.tests), 4, "kA within 2% run to run settles with the rest")
        with mock.patch.dict(A.FF_SETTLED, {"kA": (0.001, 0.0)}):
            r, t, res = stage(0.0005, floor=True, ka=0.3, adapt=True)
        self.assertEqual(len(r.tests), 12)

    def test_a_short_stage_is_never_cut(self):
        r, t, res = stage(0.0005, adapt=True, runs=3)
        self.assertEqual(len(r.tests), 3)
        self.assertIsNone(res["settled_at"])
        self.assertFalse(any("settle" in n for n in res["notes"]), res["notes"])

    def test_the_run_says_up_to(self):
        src = read(A.__file__)
        self.assertIn("of {'up to ' if self.adapt else ''}{self.runs}", src)


class TheTunes(unittest.TestCase):
    def drive_tune(self, **kw):
        r = Runner(DRIVE)
        with mock.patch.object(A.advisor, "analyze", fits(0.0005)):
            t = A.SharedTune(r, "drive", check_every=0, max_rounds=2, method="advice", ff_first=True, **kw)
            t.start()
            A.wait(t, 60)
        return r, t

    def test_a_drive_tune_is_twelve_until_asked(self):
        r, t = self.drive_tune()
        self.assertEqual(r.tests[:12], ["drive_ff"] * 12)
        self.assertFalse(t.to_json()["ff_adapt"])

    def test_a_drive_tune_asked_stops_its_feedforward_early_and_says_so(self):
        r, t = self.drive_tune(ff_adapt=True)
        self.assertEqual(r.tests.count("drive_ff"), 4)
        self.assertIn("drive_step", r.tests[4:])
        self.assertTrue(t.to_json()["ff_adapt"])
        self.assertTrue(any("The feedforward settled after 4 of 12 runs" in n for n in t.notes), t.notes)

    def test_tune_everything_passes_it_to_its_feedforward_stages(self):
        self.assertFalse(A.FullTune(Runner(DRIVE)).ff_adapt)
        self.assertTrue(A.FullTune(Runner(DRIVE), ff_adapt=True).ff_adapt)
        src = read(A.__file__)
        self.assertIn("sub = FeedforwardTune(self.runner, runs=self.ff_runs, adapt=self.ff_adapt,", src)
        self.assertIn('+ (" (settled early)" if sub.settled_at else "")', src)

    def test_the_server_passes_it_and_off_is_the_default(self):
        src = read(HERE, "..", "server.py")
        self.assertEqual(src.count('ff_adapt=bool(body.get("ff_adapt"))'), 2, "Tune everything and one loop")


class ThePage(unittest.TestCase):
    def test_the_box_is_there_unticked_and_sent(self):
        js = read(WEB, "autotune.js")
        self.assertIn('id="at-ffadapt"', js)
        self.assertIn('data-tip="autotune.ffadapt"', js)
        self.assertIn('ffAdapt = localStorage.getItem("slothtune.autotune.ffadapt") === "1"', js,
                      "off unless it was ticked: 12 runs is what Stuart asked for on 12-05")
        self.assertIn("let ffAdapt = false;", js)
        self.assertIn("ff_adapt: adaptPick", js)
        self.assertIn('o.loop === "drive" || o.full ?', js, "steering has no feedforward: no box there")
        self.assertIn('${r.ff_adapt ? "up to " : ""}${r.max_rounds}', js)

    def test_it_has_its_tip(self):
        tips = read(WEB, "tips.js")
        self.assertIn('"autotune.ffadapt"', tips)
        self.assertIn("It never stops before 4 runs.", tips)


if __name__ == "__main__":
    unittest.main()
