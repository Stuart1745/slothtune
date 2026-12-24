"""Decision 395: the camera's position from the spin, repeated wheel pushes and carpet drives, whose
numbers belong to one carpet, and one limit for a feed's resistance."""
import math
import random
import time
import unittest
from unittest import mock

from slothtune import buildquality, fieldfloor as FF, geometry as G, newfield, plant, server as SV, wiring
from slothtune.tests.test_field_zone_311 import drive

IN = 0.0254
FILE = {"x": 0.25, "y": 0.0, "z": 0.5, "roll": 0.0, "pitch": -15.0, "yaw": 0.0}


def spin(true_xy, spot=(4.0, 3.0), yaw_err=0.0, gyro_off=0.0, noise=0.0, wander=0.0, n=120, seed=1, span=720.0, says=FILE):
    """What the robot would log: the camera really at ``true_xy``, the files saying ``says``."""
    rng, out = random.Random(seed), []
    for i in range(n):
        h = math.radians(span * i / n)
        # The camera in the field, then the robot worked back out through the mount in the files.
        px, py = spot[0] + wander * i / n, spot[1]
        cx = px + math.cos(h) * true_xy[0] - math.sin(h) * true_xy[1]
        cy = py + math.sin(h) * true_xy[0] + math.cos(h) * true_xy[1]
        th = h + math.radians(yaw_err)
        vx = cx - (math.cos(th) * says["x"] - math.sin(th) * says["y"])
        vy = cy - (math.sin(th) * says["x"] + math.cos(th) * says["y"])
        out.append(([0.0, 0.0, math.degrees(h) + gyro_off],
                    [vx + rng.gauss(0, noise), vy + rng.gauss(0, noise), math.degrees(th) + rng.gauss(0, 20 * noise)]))
    return out


class PlaceTest(unittest.TestCase):
    def solve(self, s, spots=None, cams=None, used=None):
        return newfield.mount_solve(s, spots, cams if cams is not None else {"front": dict(FILE)}, used)

    def test_it_finds_where_the_camera_really_is(self):
        s = spin((0.30, 0.04), noise=0.01) + spin((0.30, 0.04), spot=(9.0, 5.0), noise=0.01, seed=2)
        r = self.solve(s, [120, 120])
        self.assertAlmostEqual(r["x_m"], 0.30, delta=0.005)
        self.assertAlmostEqual(r["y_m"], 0.04, delta=0.005)
        self.assertEqual(r["edit"][1], ["cameras", "front"])
        self.assertEqual({k: r["edit"][2][k] for k in ("z", "roll", "pitch", "yaw")}, {k: FILE[k] for k in ("z", "roll", "pitch", "yaw")})
        self.assertIn("2.0 in forward and 1.6 in left", r["why"])

    def test_a_gyro_not_zeroed_square_does_not_matter(self):
        r = self.solve(spin((0.30, 0.04), gyro_off=37.0))
        self.assertAlmostEqual(r["x_m"], 0.30, places=3)
        self.assertAlmostEqual(r["y_m"], 0.04, places=3)

    def test_a_camera_turned_two_degrees_moves_it_by_three_percent(self):
        r = self.solve(spin((0.30, 0.0), yaw_err=2.0))
        self.assertLess(math.dist((r["x_m"], r["y_m"]), (0.30, 0.0)), 0.036 * 0.30)

    def test_a_right_mount_changes_nothing(self):
        r = self.solve(spin((0.25, 0.0), noise=0.01))
        self.assertTrue(r["ok"])
        self.assertNotIn("edit", r)

    def test_less_than_the_spin_can_be_off_by_changes_nothing(self):
        # The robot crept 16 in as it "spun in place": the halves disagree with the whole.
        r = self.solve(spin((0.27, 0.0), wander=0.4))
        self.assertGreater(r["pm_m"], 0.02)
        self.assertNotIn("edit", r)

    def test_one_bad_tag_reading_is_left_out(self):
        s = spin((0.30, 0.0), noise=0.005)
        for i in (10, 50, 90):
            s[i][1][0] += 1.5
        self.assertAlmostEqual(self.solve(s)["x_m"], 0.30, delta=0.006)

    def test_tags_on_one_side_only_is_too_little(self):
        r = self.solve(spin((0.30, 0.0), span=70.0))
        self.assertIsNone(r["ok"])
        self.assertIn("too little of the turn", r["why"])

    def test_a_foot_and_more_is_a_mistake_not_a_number(self):
        r = self.solve(spin((0.75, 0.0)))
        self.assertFalse(r["ok"])
        self.assertNotIn("edit", r)

    def test_two_cameras_or_a_changed_mount_are_not_solved(self):
        s = spin((0.30, 0.0))
        self.assertIn("2 cameras", self.solve(s, cams={"a": FILE, "b": FILE})["why"])
        self.assertIn("Redeploy", self.solve(s, used=[{"front": dict(FILE, x=0.2)}])["why"])
        self.assertEqual(self.solve(s, cams={})["why"], "")


def pushes(*real_in, tape=3.0):
    return [G.wheel_sizes({"channels": plant.coast_push(tape_m=3.0, real_in=(r,) * 4, configured_in=4.0, seed=i)}, tape, 4.0)
            for i, r in enumerate(real_in)]


class PushTest(unittest.TestCase):
    def test_one_push_is_shown_not_saved(self):
        r = G.wheel_passes(pushes(3.90))
        self.assertAlmostEqual(r["average_in"], 3.90, delta=0.01)
        self.assertEqual(r["edits"], [])
        self.assertIn("One more push", r["findings"][-1]["title"])

    def test_two_that_agree_are_saved_as_their_average(self):
        r = G.wheel_passes(pushes(3.90, 3.92))
        self.assertAlmostEqual(r["average_in"], 3.91, delta=0.01)
        self.assertAlmostEqual(r["edits"][0][2], 3.91, delta=0.01)
        self.assertEqual(r["passes"], 2)
        self.assertAlmostEqual(r["rows"][0]["range_in"], 0.02, delta=0.01)

    def test_a_change_smaller_than_the_pushes_differ_is_not_made(self):
        r = G.wheel_passes(pushes(3.90, 4.02))
        self.assertEqual(r["edits"], [])
        self.assertTrue(any("The pushes differ" in f["title"] for f in r["findings"]), r["findings"])

    def test_the_right_size_says_so(self):
        r = G.wheel_passes(pushes(4.0, 4.0))
        self.assertEqual([f["level"] for f in r["findings"]], ["ok"])


class CarpetTest(unittest.TestCase):
    def along(self, out, back=0.0, side=0.0):
        return FF.analyze(drive(pct_out=out, pct_back=back, side_m=side, bump_at_m=99.0, slope_deg=0.0), "along")

    def test_one_pass_asks_for_another(self):
        c = FF.combine([self.along(2.0)])
        self.assertTrue(any("drive it once more" in f["text"] for f in c["findings"]))
        fix = FF.correction([c])
        self.assertEqual(fix["dirs"], {})
        self.assertIn("once more", fix["refused"][0])

    def test_two_that_agree_are_averaged_and_corrected(self):
        c = FF.combine([self.along(2.0), self.along(2.4)])
        self.assertEqual(c["passes"], 2)
        self.assertAlmostEqual(c["legs"][0]["pct"], 2.2, delta=0.15)
        self.assertAlmostEqual(c["spread"]["gap"], 0.4, delta=0.15)
        self.assertEqual(sorted(FF.correction([c])["dirs"]), ["xMinus", "xPlus"])

    def test_passes_that_differ_by_more_than_the_nap_correct_nothing(self):
        c = FF.combine([self.along(3.0), self.along(-0.6)])
        self.assertIsNone(FF.correction([c]))
        self.assertTrue(any("no nap shown" in f["text"] for f in c["findings"]), c["findings"])

    def test_a_pass_with_no_tags_adds_only_its_words(self):
        blind = FF.analyze(drive(vision=False), "along")
        c = FF.combine([self.along(2.0), self.along(2.1), blind])
        self.assertEqual(c["passes"], 2)
        self.assertTrue(any("No vision pose" in f["text"] for f in c["findings"]))
        self.assertEqual(FF.combine([blind])["passes"], 0)

    def test_the_numbers_belong_to_the_carpet_they_were_measured_on(self):
        def state(days):
            at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days * 86400))
            P = mock.Mock(data={"slothtune.json": {"carpetCorrection": {"on": True, "dirs": {}, "at": at, "frame": "corner"}}})
            with mock.patch.object(SV.S, "project", P), mock.patch.object(SV, "_robot_frame", lambda: "corner"):
                return SV._carpet_state()
        self.assertNotIn("old", state(1))
        self.assertIn("belong to that carpet", state(20)["old"])


class FeedTest(unittest.TestCase):
    def test_one_limit(self):
        self.assertEqual(buildquality.FEED_WARN_OHM, wiring.FEED_R_WARN)
        self.assertEqual(buildquality.FEED_BAD_OHM, wiring.FEED_R_BAD)


if __name__ == "__main__":
    unittest.main()
