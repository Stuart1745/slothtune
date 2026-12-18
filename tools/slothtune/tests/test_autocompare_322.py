"""Decision 322: Compare autos - the same auto, match after match, on one field. Synthetic match logs
run one known auto path; one run drifts from a known moment, one starts off its spot, one runs
another auto, and the comparison must find each where it was planted."""

import math
import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import autocompare as AC, postmatch as PM

AUTO_S = 15.0          # auto from 1 s to 16 s; teleop to 20 s
START = 1.0
DRIFT_AT, DRIFT_RATE = 6.0, 0.1    # a drifting run slides sideways 0.1 m/s from 6 s into auto


def path(t, x0=3.6, y0=5.5):
    """The auto's path t seconds in: out toward the middle of the field and back, curving."""
    w = 2 * math.pi * t / AUTO_S
    return x0 + 2.0 * (1 - math.cos(w)), y0 - 1.5 * math.sin(w), 30.0 * math.sin(w)


def write_auto_match(path_, number, name="W auto", station=5, drift=None, start_off=0.0, x0=3.6, dash=False,
                     heading_off=0.0, auto=True, pose=True):
    """One 20 s match: disabled to 1 s, then ``AUTO_S`` of auto running :func:`path`, then teleop.
    ``drift``: "late" slides sideways from DRIFT_AT; ``start_off`` (m) sets the robot down that far
    off its spot; ``heading_off`` turns the heading from 3 s; ``dash`` names the auto on an AdvantageKit
    dashboard chooser instead of Sloth Tune's own key; ``name`` None names none."""
    from slothtune.tests.aklogs import AkLog

    log = AkLog(path_)
    t = 0.0
    while t < 20.0:
        log.put("/DriverStation/Enabled", "boolean", t >= START, t)
        log.put("/DriverStation/Autonomous", "boolean", auto and START <= t < START + AUTO_S, t)
        log.put("/DriverStation/AllianceStation", "int64", station, t)
        if name and t >= START:
            log.put("/DashboardInputs/Auto Choices" if dash else "/RealOutputs/SlothTune/Auto", "string", name, t)
        a = min(max(t - START, 0.0), AUTO_S)
        x, y, h = path(a, x0)
        y += start_off
        if drift == "late" and a > DRIFT_AT:
            y += DRIFT_RATE * (a - DRIFT_AT)
        if heading_off and a > 3.0:
            h += heading_off
        x += 0.004 * math.sin(37 * t)          # 0.4 cm of odometry noise
        if pose:
            log.pose(x, y, h, t)
        log.put("/SystemStats/BatteryVoltage", "double", 12.3, t)
        t = round(t + 0.02, 6)
    log.put("/DriverStation/MatchType", "int64", 2, 20.0)
    log.put("/DriverStation/MatchNumber", "int64", number, 20.0)
    log.put("/DriverStation/FMSAttached", "boolean", True, 20.0)
    log.close()


def fixture_folder(folder):
    """The matches the tests and the screenshots read, oldest first: Qual 20 to 24. 21 drifts late,
    23 ran another auto from another spot; all blue."""
    plans = [(20, {}), (21, {"drift": "late"}), (22, {}), (23, {"name": "Center 2", "x0": 3.6, "start_off": -3.0}),
             (24, {})]
    paths = []
    for i, (num, kw) in enumerate(plans):
        p = os.path.join(folder, f"akit_q{num}.wpilog")
        write_auto_match(p, num, **kw)
        os.utime(p, (1_700_000_000 + 600 * i,) * 2)
        paths.append(p)
    return paths


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class CompareAutos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.paths = fixture_folder(cls.tmp.name)
        cls.cache = os.path.join(cls.tmp.name, "reads")
        cls.rep = PM.compare_autos(list(reversed(cls.paths)), cache=cls.cache)
        cls.m = {m["label"]: m for m in cls.rep["matches"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def p(self, file, **kw):
        path_ = os.path.join(self.tmp.name, file)
        write_auto_match(path_, 1, **kw)
        return path_

    def test_each_match_has_its_auto_path_from_the_moment_auto_started(self):
        self.assertEqual(list(self.m), [f"Qual {n}" for n in range(20, 25)])
        q = self.m["Qual 20"]
        self.assertTrue(q["ran"])
        self.assertEqual(q["auto"], "W auto")
        self.assertEqual(q["alliance"], "blue")
        self.assertAlmostEqual(q["length_s"], AUTO_S, places=1)
        self.assertEqual(len(q["points"]), int(AUTO_S / AC.DT) + 1)
        x, y, h = path(0.0)
        self.assertAlmostEqual(q["points"][0][0], x, delta=0.01)
        self.assertAlmostEqual(q["points"][0][1], y, delta=0.01)
        x, y, h = path(5.0)
        self.assertAlmostEqual(q["points"][50][0], x, delta=0.02)
        self.assertAlmostEqual(q["points"][50][2], h, delta=1.0)

    def test_the_newest_matchs_auto_is_picked_with_every_run_of_it(self):
        self.assertEqual(self.rep["picked"], ["akit_q20.wpilog", "akit_q21.wpilog", "akit_q22.wpilog", "akit_q24.wpilog"])
        self.assertIn('"W auto"', self.rep["picked_why"])
        self.assertEqual(self.rep["warn"], [])

    def test_the_late_drift_is_found_where_it_was_planted_and_who_left(self):
        s = self.rep["split"]
        # 0.1 m/s sideways from 6 s passes 0.15 m at 7.5 s; the 0.4 cm noise moves it a loop or two.
        self.assertAlmostEqual(s["t"], DRIFT_AT + AC.SPLIT_M / DRIFT_RATE, delta=0.25)
        self.assertEqual(s["left"], "Qual 21")
        self.assertGreaterEqual(s["gap_in"], 5.9)
        v = self.rep["verdict"]
        self.assertEqual(v["kind"], "late")
        self.assertIn("Qual 21 left the others", v["headline"])
        self.assertIn("slip", v["means"])
        self.assertIn("odometry", v["learn"])
        self.assertIsNone(self.rep["heading_split"])
        self.assertAlmostEqual(self.rep["end_gap_in"], DRIFT_RATE * (AUTO_S - DRIFT_AT) * AC.IN, delta=1.0)
        self.assertEqual(len(self.rep["gaps_in"]), int(AUTO_S / AC.DT) + 1)

    def test_runs_that_stay_together_say_so(self):
        r = PM.compare_autos(self.paths, ["akit_q20.wpilog", "akit_q22.wpilog", "akit_q24.wpilog"], cache=self.cache)
        self.assertIsNone(r["split"])
        self.assertEqual(r["verdict"]["kind"], "together")
        self.assertIn("within 6 in", r["verdict"]["headline"])

    def test_another_auto_picked_by_hand_is_flagged(self):
        r = PM.compare_autos(self.paths, ["akit_q22.wpilog", "akit_q23.wpilog"], cache=self.cache)
        self.assertTrue(any("different autos" in w for w in r["warn"]), r["warn"])
        self.assertEqual(r["verdict"]["kind"], "start")

    def test_one_match_alone_asks_for_another(self):
        r = PM.compare_autos(self.paths, ["akit_q24.wpilog"], cache=self.cache)
        self.assertEqual(r["verdict"]["kind"], "pick")
        r = PM.compare_autos(self.paths, ["not-there.wpilog"], cache=self.cache)
        self.assertEqual(r["picked"], [])

    def test_set_down_off_its_spot_splits_from_the_start(self):
        a, b = self.p("s1.wpilog"), self.p("s2.wpilog", start_off=0.3)
        r = PM.compare_autos([a, b], cache=self.cache)
        self.assertEqual(r["split"]["t"], 0.0)
        self.assertEqual(r["verdict"]["kind"], "start")
        self.assertIn("start", r["verdict"]["means"])
        self.assertIn("gyro", r["verdict"]["learn"])

    def test_a_heading_that_turns_first_points_at_the_gyro(self):
        a, b = self.p("h1.wpilog"), self.p("h2.wpilog", heading_off=12.0)
        r = PM.compare_autos([a, b], cache=self.cache)
        self.assertIsNone(r["split"])
        self.assertAlmostEqual(r["heading_split"]["t"], 3.0, delta=0.15)   # turned from 3 s into auto
        self.assertEqual(r["verdict"]["kind"], "heading")
        self.assertIn("gyro", r["verdict"]["means"])

    def test_an_auto_named_on_a_dashboard_chooser(self):
        r = PM.compare_autos([self.p("d1.wpilog", dash=True, name="Left 3 piece")], cache=self.cache)
        self.assertEqual(r["matches"][0]["auto"], "Left 3 piece")

    def test_unnamed_autos_are_picked_by_where_they_started(self):
        ps = [self.p("u1.wpilog", name=None), self.p("u2.wpilog", name=None, start_off=0.2),
              self.p("u3.wpilog", name=None, start_off=-3.0), self.p("u4.wpilog", name=None)]
        for i, p in enumerate(ps):
            os.utime(p, (1_700_100_000 + 60 * i,) * 2)
        r = PM.compare_autos(ps, cache=self.cache)
        self.assertEqual(r["picked"], ["u1.wpilog", "u2.wpilog", "u4.wpilog"])
        self.assertIn("don't say which auto", r["picked_why"])
        self.assertFalse(r["named"])

    def test_red_and_blue_runs_are_not_compared_together(self):
        a, b = self.p("r1.wpilog", station=2), self.p("b1.wpilog", station=5)
        os.utime(a, (1_700_200_000,) * 2)
        os.utime(b, (1_700_200_060,) * 2)
        r = PM.compare_autos([a, b], cache=self.cache)
        self.assertEqual(r["picked"], ["b1.wpilog"])
        self.assertEqual(r["matches"][0]["alliance"], "red")
        r = PM.compare_autos([a, b], ["r1.wpilog", "b1.wpilog"], cache=self.cache)
        self.assertTrue(any("both alliances" in w for w in r["warn"]), r["warn"])

    def test_a_log_with_no_auto_or_no_pose_says_why(self):
        r = PM.compare_autos([self.p("n1.wpilog", auto=False), self.p("n2.wpilog", pose=False)], cache=self.cache)
        why = {m["name"]: m for m in r["matches"]}
        self.assertFalse(why["n1.wpilog"]["ran"])
        self.assertIn("never enabled in autonomous", why["n1.wpilog"]["why"])
        self.assertIn("no robot pose", why["n2.wpilog"]["why"])
        self.assertEqual(r["picked"], [])


class Split(unittest.TestCase):
    def line(self, k, off=lambda i: 0.0):
        return [[0.1 * i, off(i), 0.0] for i in range(k)]

    def test_a_single_jump_is_not_a_split(self):
        a = self.line(50)
        b = self.line(50, lambda i: 0.4 if i == 20 else 0.0)      # one camera fix jumps, then back
        self.assertIsNone(AC.compare([("A", a), ("B", b)])["split"])

    def test_a_gap_that_lasts_is(self):
        a = self.line(50)
        b = self.line(50, lambda i: 0.2 if i >= 30 else 0.0)
        s = AC.compare([("A", a), ("B", b)])["split"]
        self.assertEqual(s["t"], 3.0)
        self.assertIsNone(s["left"])     # with two runs, neither can be said to be the odd one
        self.assertEqual(sorted(s["pair"]), ["A", "B"])

    def test_a_shorter_run_ends_the_comparison_where_it_ends(self):
        r = AC.compare([("A", self.line(50)), ("B", self.line(30)), ("C", self.line(30))])
        self.assertIsNone(r["gaps_in"][40])
        self.assertEqual(r["end_gap_in"], 0.0)

    def test_heading_wraps_round(self):
        a = [[0, 0, 179.0]] * 10
        b = [[0, 0, -179.0]] * 10
        self.assertIsNone(AC.compare([("A", a), ("B", b)])["heading_split"])


if __name__ == "__main__":
    unittest.main()
