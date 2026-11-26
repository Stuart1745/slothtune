"""Tuning from logged driving (decision 127): a synthetic AdvantageKit log made by a known drive plant
(kS, kV, kA per module) gives those numbers back; volts logged a loop late still do; a simulator's
log, a log with no volts and a short log say why they can't and point at the drive_ff test; and
nothing is written without the save preview."""

import contextlib
import io
import json
import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import logsummary as L, passivetune as P, server

if HAVE:
    from slothtune.tests import aklogs

PLANTS = {"frontleft": (0.15, 2.8, 0.33), "frontright": (0.20, 2.7, 0.30),
          "backleft": (0.12, 2.9, 0.36), "backright": (0.15, 2.8, 0.33)}


class Robot:
    """The parts of a robot project passive tuning reads: module order, top speed, gains now."""

    def __init__(self, top=4.6, ff=None):
        self.top, self.tune = top, {"driveFeedforward": ff or {}}

    def module_names(self):
        return list(PLANTS)

    def max_module_speed(self):
        return self.top


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class Recovers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.reps = {}
        for late in (False, True):
            path = os.path.join(cls.tmp.name, f"drive{int(late)}.wpilog")
            aklogs.drive_log(path, PLANTS, volts_late=late)
            cls.reps[late] = P.analyze(L.read(path), Robot(ff={"backleft": {"kS": 0.1, "kV": 2.5, "kA": 0.2}}))
        cls.path = os.path.join(cls.tmp.name, "drive0.wpilog")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, rep):
        for n, (kS, kV, kA) in PLANTS.items():
            d = rep["modules"][n]["drive"]
            with self.subTest(module=n):
                self.assertTrue(d["ok"], d)
                self.assertAlmostEqual(d["kV"], kV, delta=0.02 * kV)
                self.assertAlmostEqual(d["kA"], kA, delta=0.05 * kA)
                self.assertAlmostEqual(d["kS"], kS, delta=0.04)
                self.assertEqual(d["confidence"], "high")
                self.assertTrue(d["both_ways"])

    def test_on_time_volts(self):
        self.check(self.reps[False])
        self.assertFalse(any(m["drive"]["volts_late"] for m in self.reps[False]["modules"].values()))

    def test_volts_a_loop_late(self):
        self.check(self.reps[True])
        self.assertTrue(all(m["drive"]["volts_late"] for m in self.reps[True]["modules"].values()))

    def test_edits_are_for_the_save_preview(self):
        rep = self.reps[False]
        self.assertEqual(len(rep["edits"]), 12)
        e = next(x for x in rep["edits"] if x["path"] == ["driveFeedforward", "backleft", "kV"])
        self.assertEqual(e["file"], "slothtune.json")
        self.assertAlmostEqual(e["value"], 2.9, delta=0.06)
        self.assertIn("4 of 4 modules", rep["summary"])

    def test_without_the_robots_top_speed_at_most_medium(self):
        rep = P.analyze(L.read(self.path))
        self.assertEqual({m["drive"]["confidence"] for m in rep["modules"].values()}, {"medium"})
        self.assertIsNone(rep["modules"]["frontleft"]["drive"]["cover"])
        self.assertEqual(len(rep["edits"]), 12)

    def test_the_gains_now_beside_the_fit(self):
        self.assertEqual(self.reps[False]["modules"]["backleft"]["current"], {"kS": 0.1, "kV": 2.5, "kA": 0.2})
        self.assertIsNone(self.reps[False]["modules"]["frontleft"]["current"])

    def test_steering_follows(self):
        s = self.reps[False]["modules"]["frontleft"]["steer"]
        self.assertLess(s["p95_deg"], 3)
        # A 50 ms first-order lag on the angle reads as being a few loops late.
        self.assertTrue(20 <= s["lag_ms"] <= 100, s)
        self.assertEqual(self.reps[False]["steer_notes"], [])

    def test_the_api_and_the_page(self):
        r = server.api_logtune({"file": self.path})
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["edits"]), 12)
        self.assertIn("/api/logtune", server.GET)
        with open(os.path.join(os.path.dirname(L.__file__), "web", "runs.js"), encoding="utf-8") as fh:
            js = fh.read()
        # The gains go through the save preview: shown first, written only on Write.
        self.assertIn('App.previewAndSave({ kind: "edits", edits: r.edits }', js)

    def test_cli_prints_and_never_writes(self):
        from slothtune import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["--json", "logtune", self.path])
        self.assertEqual(code, 0)
        d = json.loads(out.getvalue())
        self.assertEqual(len(d["logtune"]["edits"]), 12)


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class SaysWhyNot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def analyze(self, name, **kw):
        path = os.path.join(self.tmp.name, name)
        aklogs.drive_log(path, PLANTS, **kw)
        return P.analyze(L.read(path), Robot())

    def test_a_simulators_log_has_no_volts(self):
        rep = self.analyze("sim.wpilog", seconds=10.0, volts=False, simulated=True)
        self.assertEqual(rep["edits"], [])
        self.assertTrue(rep["simulated"])
        self.assertIn("no drive motor voltages", rep["summary"])
        self.assertIn("drive_ff", rep["summary"])
        self.assertIn("simulator", rep["summary"])

    def test_a_short_log_is_low_confidence_and_offers_nothing(self):
        rep = self.analyze("short.wpilog", seconds=5.0)
        confs = {m["drive"]["confidence"] for m in rep["modules"].values()}
        self.assertTrue(confs <= {"low", "none"}, confs)
        self.assertEqual(rep["edits"], [])
        self.assertTrue(any("drive_ff" in (m["drive"].get("reason") or "") for m in rep["modules"].values()))

    def test_backwards_wiring_is_named(self):
        path = os.path.join(self.tmp.name, "flipped.wpilog")
        aklogs.drive_log(path, PLANTS, seconds=20.0, inverted=("frontright",))
        d = P.analyze(L.read(path))["modules"]["frontright"]["drive"]
        self.assertFalse(d["ok"])
        self.assertIn("drive_ff", d["reason"])


class Pooled(unittest.TestCase):
    def test_too_few_pairs(self):
        f = P.fit_pooled([(1.0, 3.0, 1.0)] * 10, 0.02)
        self.assertFalse(f["ok"])
        self.assertIn("10 loops", f["reason"])

    def test_exact_model(self):
        import math
        kS, kV, kA, dt = 0.2, 2.5, 0.4, 0.02
        a = math.exp(-kV / kA * dt)
        b = (1 - a) / kV
        pairs, v = [], 0.5
        for k in range(600):
            V = 6.0 if (k // 40) % 2 == 0 else 2.0
            v1 = a * v + b * (V - kS)
            pairs.append((v, V, v1))
            v = v1
        f = P.fit_pooled(pairs, dt)
        self.assertTrue(f["ok"], f)
        self.assertAlmostEqual(f["kS"], kS, places=6)
        self.assertAlmostEqual(f["kV"], kV, places=6)
        self.assertAlmostEqual(f["kA"], kA, places=6)


    def pairs(self, kS, kV=2.5, kA=0.4, dt=0.02):
        import math
        a = math.exp(-kV / kA * dt)
        b = (1 - a) / kV
        out, v = [], 0.5
        for k in range(600):
            V = 6.0 if (k // 40) % 2 == 0 else 2.0
            v1 = a * v + b * (V - kS)
            out.append((v, V, v1))
            v = v1
        return out

    def test_a_negative_ks_is_refused(self):
        # A real REVLib 2026 .revlog (11-26): the SPARK that hit OVERCURRENT fitted kS -0.31 V and was offered.
        f = P.fit_pooled(self.pairs(-0.31), 0.02)
        self.assertFalse(f["ok"])
        self.assertIn("kS came out negative (-0.31 V)", f["reason"])
        self.assertIn("current limit", f["reason"])

    def test_a_hair_under_zero_is_noise_and_kept(self):
        self.assertTrue(P.fit_pooled(self.pairs(-0.02), 0.02)["ok"])

    def test_the_active_fits_refuse_it_too(self):
        from slothtune import analysis as A
        v = [0.1 * k for k in range(1, 60)]
        f = A.fit_static([-0.3 + 2.5 * s for s in v], v)
        self.assertFalse(f["ok"])
        self.assertIn("kS came out negative", f["reason"])
        self.assertTrue(A.fit_static([0.2 + 2.5 * s for s in v], v)["ok"])


if __name__ == "__main__":
    unittest.main()
