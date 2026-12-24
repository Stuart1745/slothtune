"""Decision 311a (Stuart 12-11: "311a yes that would be nice. also id like it to be able to measure
friction on it, and when doing field calibration also redo the traction limiting test for the drive
motors"): the carpet correction the robot applies, the carpet's grip from the slip test, and the
slip test as part 5 of New field."""

import os
import unittest

from slothtune import advisor, fieldfloor as FF, plant, robotnumbers as RN
from slothtune.tests.test_field_zone_311 import drive

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "..", "web")
LIB = os.path.join(HERE, "..", "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune")
CTX = {"drive_gear": 5.5, "wheel_d_in": 3.0, "drive_kind": "vortex", "mass_kg": 55.0, "wheelbase_m": plant.WHEELBASE_M}


def _read(*p):
    with open(os.path.join(*p), encoding="utf-8") as fh:
        return fh.read()


class Correction(unittest.TestCase):
    def run_along(self, **kw):
        return FF.analyze(drive(**kw), "along")

    def test_the_nap_is_corrected_about_the_mean_each_way(self):
        c = FF.correction([self.run_along(pct_out=2.0, pct_back=0.0, side_m=0.0)])
        self.assertIsNotNone(c)
        ways = sorted(c["dirs"])
        self.assertEqual(len(ways), 2)
        scales = sorted(d["scale"] for d in c["dirs"].values())
        # 2% between the ways, set about their mean: one 1% up, the other 1% down. The 1% both ways
        # share is the wheel size's, left to the Wheel size calibration.
        self.assertAlmostEqual(scales[0], 0.99, places=3)
        self.assertAlmostEqual(scales[1], 1.01, places=3)
        self.assertTrue(all(w.startswith("Driving toward") for w in c["words"]))

    def test_a_fair_floor_needs_none(self):
        self.assertIsNone(FF.correction([self.run_along(pct_out=0.3, pct_back=0.0, side_m=0.0, bump_at_m=99.0,
                                                         slope_deg=0.0)]))
        self.assertIsNone(FF.correction([]))

    def test_far_too_big_is_refused_not_applied(self):
        c = FF.correction([self.run_along(pct_out=14.0, pct_back=0.0, side_m=0.0)])
        self.assertEqual(c["dirs"], {})
        self.assertTrue(c["refused"])

    def test_a_sideways_pull_is_kept_as_drift_to_the_left(self):
        c = FF.correction([self.run_along(pct_out=0.0, pct_back=0.0, side_m=0.08)])
        drifts = [d["drift"] for d in c["dirs"].values()]
        self.assertTrue(drifts and all(abs(x) > 0 for x in drifts))

    def test_the_robot_keeps_it_with_its_numbers(self):
        self.assertIn("carpetCorrection", RN.TOP)
        self.assertEqual(RN.label("carpetCorrection"), "the carpet correction")
        self.assertEqual(RN.source_of("carpetCorrection", {}), "measured")


class Grip(unittest.TestCase):
    def push(self, mu, **kw):
        ch, meta = plant.wall_push(mu_static=mu, motor="vortex", **kw)
        return advisor.analyze({"test": "slip", "channels": ch, "meta": meta, "env": "FIELD", "practice": True},
                               {}, **dict(CTX, **kw.pop("ctx", {})))

    def test_the_grip_comes_out_near_the_carpets(self):
        for mu in (0.9, 1.1, 1.3):
            g = self.push(mu)["grip"]
            self.assertEqual(g["how"], "even")
            self.assertAlmostEqual(g["mu"], mu, delta=0.06)

    def test_with_the_rears_slipping_too_the_weights_balance_drops_out(self):
        for share in (0.45, 0.5, 0.55):
            g = self.push(1.1, front_share=share, ceiling_a=120)["grip"]
            self.assertEqual(g["how"], "measured")
            self.assertAlmostEqual(g["mu"], 1.1, delta=0.08)

    def test_nothing_slipped_is_a_floor_only(self):
        r = self.push(1.3, ceiling_a=30)
        self.assertEqual(r["grip"]["how"], "at_least")
        f = next(f for f in r["findings"] if "grip" in f["title"])
        self.assertIn("at least", f["title"])

    def test_off_from_the_settings_offers_the_measured_number(self):
        ch, meta = plant.wall_push(mu_static=0.9, motor="vortex")
        r = advisor.analyze({"test": "slip", "channels": ch, "meta": meta, "env": "FIELD"}, {},
                            **dict(CTX, grip_cof=1.19, yagsl_year=2026))
        f = next(f for f in r["findings"] if "grip" in f["title"])
        self.assertEqual(f["level"], "warn")
        self.assertEqual(f["action"]["path"], ["wheelGripCoefficientOfFriction"])
        self.assertAlmostEqual(f["action"]["value"], r["grip"]["mu"])
        # YAGSL 2027 keeps no grip: PathPlanner's, said in words.
        r27 = advisor.analyze({"test": "slip", "channels": ch, "meta": meta, "env": "FIELD"}, {},
                              **dict(CTX, grip_cof=1.19, yagsl_year=2027))
        f27 = next(f for f in r27["findings"] if "grip" in f["title"])
        self.assertNotIn("action", f27)
        self.assertIn("Wheel COF", f27["why"])

    def test_without_the_robots_numbers_no_grip(self):
        ch, meta = plant.wall_push(motor="vortex")
        r = advisor.analyze({"test": "slip", "channels": ch, "meta": meta, "env": "FIELD"}, {})
        self.assertNotIn("grip", r)


class Endpoints(unittest.TestCase):
    def setUp(self):
        from unittest import mock

        from slothtune import server as SV
        self.SV = SV
        SV.NEWFIELD.update(running=False, floor=[], message="", grip=None)
        self.calls, self.applied = [], []

        class Link:
            def is_connected(self):
                return True

        class Project:
            data = {"slothtune.json": {}}

            def apply(p, edits):
                self.applied.extend(edits)
                for f, path, v in edits:
                    p.data[f][path[0]] = v

        ch, meta = plant.wall_push(mu_static=1.1, motor="vortex")
        doc = {"test": "slip", "channels": ch, "meta": meta, "env": "FIELD"}
        rep = advisor.analyze(doc, {}, **CTX)

        def run(test, module, args):
            self.calls.append((test, module, dict(args)))
            SV.S.last_report = rep
            return mock.Mock(accepted=True, outcome="DONE", message="done"), doc, "run.json"
        self.patches = [mock.patch.object(SV.S, "link", Link()), mock.patch.object(SV.S, "run_test_sync", run),
                        mock.patch.object(SV.S, "project", Project()), mock.patch.object(SV.S, "test_state", {}),
                        mock.patch.object(SV, "_robot_frame", lambda: "corner"),
                        mock.patch("slothtune.robotnumbers.sync", lambda p, l: {"ok": True, "keeps": True})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.SV.NEWFIELD.update(running=False, floor=[], message="", grip=None)

    def wait(self):
        import time as T
        t = T.monotonic()
        while self.SV.NEWFIELD["running"] and T.monotonic() - t < 5:
            T.sleep(0.01)

    def test_grip_runs_the_slip_test_and_keeps_its_answer(self):
        self.assertTrue(self.SV.api_newfield_grip({})["ok"])
        self.wait()
        self.assertEqual(self.calls, [("slip", "ALL", {})])
        g = self.SV.NEWFIELD["grip"]
        self.assertEqual(g["outcome"], "DONE")
        self.assertTrue(g["recommended_a"])
        self.assertAlmostEqual(g["grip"]["mu"], 1.1, delta=0.06)

    def test_carpet_on_saves_what_the_floor_called_for_and_off_keeps_it_switched_off(self):
        self.SV.NEWFIELD["floor"] = [FF.analyze(drive(pct_out=2.0, pct_back=0.0, side_m=0.0), "along")]
        r = self.SV.api_newfield_carpet({"on": True})
        self.assertTrue(r["ok"], r)
        f, path, v = self.applied[-1]
        self.assertEqual((f, path), ("slothtune.json", ("carpetCorrection",)))
        self.assertTrue(v["on"])
        self.assertEqual(len(v["dirs"]), 2)
        self.assertTrue(self.SV.api_newfield_carpet({"on": False})["ok"])
        self.assertFalse(self.applied[-1][2]["on"])
        self.assertEqual(self.applied[-1][2]["dirs"], v["dirs"])

    def test_carpet_on_with_nothing_measured_is_refused(self):
        r = self.SV.api_newfield_carpet({"on": True})
        self.assertFalse(r["ok"])

    def test_routes(self):
        src = _read(HERE, "..", "server.py")
        self.assertIn('"/api/newfield/carpet": api_newfield_carpet', src)
        self.assertIn('"/api/newfield/grip": api_newfield_grip', src)


class Page(unittest.TestCase):
    def test_new_field_has_the_grip_part_and_the_carpet_buttons(self):
        js = _read(WEB, "calibrate.js")
        for s in ('id="nf-grip"', '"/api/newfield/grip"', '"/api/newfield/carpet"', "5. Grip", 'id="nf-carpet"',
                  "// needs-library: #nf-grip", "// needs-library: #nf-carpet-on, #nf-carpet-off"):
            self.assertIn(s, js)

    def test_the_library_reads_the_correction_from_the_robot_numbers(self):
        java = _read(LIB, "SlothTune.java")
        self.assertIn("CarpetCorrection.fromNumbers(text)", java)
        self.assertIn("io.shiftPose(shift[0], shift[1])", java)
        cc = _read(LIB, "CarpetCorrection.java")
        self.assertIn('KEY = "carpetCorrection"', cc)


if __name__ == "__main__":
    unittest.main()
