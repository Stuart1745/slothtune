"""Decision 311 (Stuart 12-11): field calibration in the quarter the event gives the team (blue or red,
top or bottom), and the floor there - the carpet's nap, a sideways pull, bumps and a slope."""

import math
import unittest

from slothtune import fieldfloor as FF, fieldplan as P
from slothtune.tests.test_fieldmap import ROBOT, view

FT = 0.3048


class Zones(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = view()
        cls.L, cls.W = cls.v["length"], cls.v["width"]

    def test_every_spot_stays_in_its_quarter(self):
        for z in P.ZONES:
            p = P.plan(self.v, ROBOT, z)
            x0, x1, y0, y1 = P.zone_box(z, self.L, self.W)
            self.assertEqual(p["zone"]["name"], z)
            spots = p["look"] + p["sweeps"] + p["floor"]
            self.assertTrue(p["look"] and p["sweeps"], z)
            for s in spots:
                self.assertTrue(x0 <= s["x"] <= x1 and y0 <= s["y"] <= y1, (z, s))
            for f in p["floor"]:
                self.assertTrue(x0 <= f["end"][0] <= x1 and y0 <= f["end"][1] <= y1, (z, f))

    def test_blue_is_the_half_at_the_blue_wall_and_top_is_up_the_map(self):
        self.assertEqual(P.zone_box("blue-top", 16.0, 8.0), (0.0, 8.0, 4.0, 8.0))
        self.assertEqual(P.zone_box("red-bottom", 16.0, 8.0), (8.0, 16.0, 0.0, 4.0))
        self.assertEqual(P.zone_box("nonsense", 16.0, 8.0), (0.0, 16.0, 0.0, 8.0))

    def test_each_quarter_has_a_floor_leg_along_and_across_toward_the_middle(self):
        for z in P.ZONES:
            f = {s["axis"]: s for s in P.plan(self.v, ROBOT, z)["floor"]}
            self.assertEqual(set(f), {"along", "across"}, z)
            self.assertEqual(f["along"]["heading_deg"], 0.0 if z.startswith("blue") else 180.0)
            self.assertEqual(f["across"]["heading_deg"], -90.0 if z.endswith("top") else 90.0)
            for s in f.values():
                self.assertIn(s["maneuver"], ("OB_same_straight10ft", "OB_same_straight5ft"))
                self.assertAlmostEqual(math.dist((s["x"], s["y"]), s["end"]), s["leg_m"], places=2)

    def test_the_whole_field_still_plans_as_before(self):
        p = P.plan(self.v, ROBOT)
        self.assertIsNone(p["zone"])
        self.assertEqual(len(p["sweeps"]), 3)


def drive(pct_out=2.0, pct_back=0.0, side_m=0.05, bump_at_m=1.5, slope_deg=1.5, vision=True):
    """A planted floor run along +x: 1 s still, 10 ft out at 1 m/s, 1 s still, 10 ft back, 1 s still.
    The vision pose (the truth) goes ``pct_out``% farther out and ``pct_back``% farther back than the
    odometry, slides ``side_m`` sideways on the way out; a bump ``bump_at_m`` out; the floor at the far
    end leans ``slope_deg``."""
    leg, dt = 10 * FT, 0.02
    out, t = [], 0.0
    ox, vx, vy = 2.0, 2.0, 4.0

    def add(odo_x, vis, roll, pitch):
        nonlocal t
        out.append({"t": round(t, 3), "pose": [odo_x, 4.0, 0.0], "vision": vis if vision else None, "roll": roll, "pitch": pitch})
        t += dt

    def still(n, lean):
        for _ in range(n):
            add(ox, [vx, vy, 0.0], 0.4, 0.2 + lean)

    still(50, 0.0)
    x0v, y0v = vx, vy
    for k in range(1, int(leg / dt) + 1):
        d = k * dt
        ox = 2.0 + d
        vx, vy = x0v + d * (1 + pct_out / 100), y0v + side_m * d / leg
        pitch = 0.2 + (2.0 if bump_at_m <= d < bump_at_m + 0.1 else 0.0)
        add(ox, None, 0.4, pitch)
    still(50, slope_deg)
    x1o, x1v = ox, vx
    for k in range(1, int(leg / dt) + 1):
        d = k * dt
        ox = x1o - d
        vx = x1v - d * (1 + pct_back / 100)
        add(ox, None, 0.4, 0.2)
    still(50, 0.0)
    return out


class Floor(unittest.TestCase):
    def test_two_legs_from_three_stops(self):
        L = FF.legs(drive())
        self.assertEqual(len(L), 2)
        self.assertAlmostEqual(L[0]["odo_m"], 10 * FT, places=1)
        self.assertEqual(L[0]["dir"], "toward red")
        self.assertEqual(L[1]["dir"], "toward blue")
        self.assertAlmostEqual(L[0]["pct"], 2.0, delta=0.2)
        self.assertAlmostEqual(L[1]["pct"], 0.0, delta=0.2)

    def test_the_nap_is_one_way_farther_than_the_other(self):
        r = FF.analyze(drive(), "along")
        nap = [f["text"] for f in r["findings"] if "nap" in f["text"]]
        self.assertTrue(nap)
        self.assertIn("farther toward red than toward blue", nap[0])
        self.assertFalse(r["ok"])

    def test_both_ways_short_is_the_wheel_size_here(self):
        r = FF.analyze(drive(pct_out=-2.0, pct_back=-2.0, side_m=0.0, bump_at_m=99, slope_deg=0.0), "along")
        texts = " ".join(f["text"] for f in r["findings"])
        self.assertIn("Measure the wheel size here", texts)
        self.assertNotIn("nap", texts)

    def test_a_sideways_pull(self):
        r = FF.analyze(drive(pct_out=0.0, side_m=0.06, bump_at_m=99, slope_deg=0.0), "along")
        self.assertTrue(any("sideways" in f["text"] for f in r["findings"]))

    def test_a_bump_and_a_slope(self):
        r = FF.analyze(drive(), "along")
        self.assertEqual(len(r["bumps"]), 1)
        self.assertAlmostEqual(r["bumps"][0]["at_m"], 1.5, delta=0.1)
        self.assertAlmostEqual(r["slope_deg"], 1.5, delta=0.1)
        self.assertTrue(any("slopes" in f["text"] for f in r["findings"]))

    def test_a_fair_floor_passes(self):
        r = FF.analyze(drive(pct_out=0.2, pct_back=0.1, side_m=0.005, bump_at_m=99, slope_deg=0.2), "across")
        self.assertTrue(r["ok"])
        self.assertEqual(r["findings"][0]["level"], "ok")

    def test_no_vision_no_ruler(self):
        r = FF.analyze(drive(vision=False), "along")
        self.assertIsNone(r["ok"])
        self.assertTrue(any("No vision pose" in f["text"] for f in r["findings"]))


if __name__ == "__main__":
    unittest.main()


class FloorEndpoint(unittest.TestCase):
    """api_newfield_floor: drives the maneuver for the spot, records, and keeps one result per axis."""

    def setUp(self):
        from unittest import mock

        from slothtune import server as SV
        self.SV = SV
        SV.NEWFIELD.update(running=False, floor=[], message="")
        self.calls = []

        class Link:
            def is_connected(self):
                return True

            def live(self):
                return {"pose": [2.0, 4.0, 0.0], "vision_pose": [2.0, 4.0, 0.0], "gyro_numbers": [0, 0, 0.4, 0.2]}

        def run(test, module, args):
            self.calls.append((test, module, dict(args)))
            return mock.Mock(accepted=True, outcome="DONE", message="done"), None, "run.json"
        self.patches = [mock.patch.object(SV.S, "link", Link()), mock.patch.object(SV.S, "run_test_sync", run),
                        mock.patch.object(SV.S, "test_state", {}), mock.patch("time.sleep", lambda s: None)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.SV.NEWFIELD.update(running=False, floor=[], message="")

    def wait(self):
        import time as T
        t = T.monotonic()
        while self.SV.NEWFIELD["running"] and T.monotonic() - t < 5:
            T.sleep(0.01)

    def test_it_runs_the_spots_maneuver_and_keeps_one_result_an_axis(self):
        from slothtune import maneuvers
        self.assertTrue(self.SV.api_newfield_floor({"axis": "across", "maneuver": "OB_same_straight5ft"})["ok"])
        self.wait()
        self.assertEqual(self.calls[0], ("maneuver", "ALL", {"id": maneuvers.ident("OB_same_straight5ft")}))
        self.SV.api_newfield_floor({"axis": "across"})
        self.wait()
        self.assertEqual(self.calls[1][2], {"id": maneuvers.ident("OB_same_straight10ft")})
        floor = self.SV.NEWFIELD["floor"]
        self.assertEqual([f["axis"] for f in floor], ["across"])
        self.assertEqual(floor[0]["outcome"], "DONE")
        self.assertIn("findings", floor[0])

    def test_a_made_up_maneuver_falls_back_to_10_ft(self):
        from slothtune import maneuvers
        self.SV.api_newfield_floor({"axis": "along", "maneuver": "P_10ft_L90_fwd10ft"})
        self.wait()
        self.assertEqual(self.calls[0][2], {"id": maneuvers.ident("OB_same_straight10ft")})

    def test_refused_without_a_robot(self):
        from unittest import mock
        with mock.patch.object(self.SV.S, "link", None):
            r = self.SV.api_newfield_floor({"axis": "along"})
        self.assertFalse(r["ok"])
        self.assertIn("Connect", r["error"])
