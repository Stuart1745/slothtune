"""Decision 284: build quality from the robot's own records, on logs with known faults planted in
them, and backlash that grows across saved runs."""

import math
import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import buildquality as BQ, logsummary as L

MODS = ("frontleft", "frontright", "backleft", "backright")
DRIVES = [m + " drive" for m in MODS]
MAP = {"buses": [{"name": "roboRIO CAN", "chain": ["roboRIO"] + DRIVES + ["PDH"]}],
       "pdhPorts": {"frontleft drive": 0, "frontright drive": 1, "backleft drive": 2, "backright drive": 3}}
HIT_T = 34.0


def write_match(path, bad_feed=True, drag=True, hit=True, flicker=True, can_motion=True, hot=True, seconds=60.0):
    """A 60 s match: the robot cruises back and forth at 2 to 3 m/s. Planted: frontright drive's feed
    loses 80 mOhm (the others 20); backleft drive draws 1.8x at the same speed and runs hot; a hit at
    34 s, with backright drive dropping out 0.4 s later and rebooting 0.5 s later; frontleft drive's
    supply flickering three times; CAN errors only while moving."""
    from slothtune.tests.aklogs import AkLog   # the shared test log builder

    log = AkLog(path)
    R = {m: 0.020 for m in DRIVES}
    if bad_feed:
        R["frontright drive"] = 0.080
    t, k = 0.0, 0
    errs = 0
    drops = resets = 0
    while t < seconds:
        on = 0.5 <= t <= seconds - 0.5
        log.put("/DriverStation/Enabled", "boolean", on, t)
        phase = (t % 10.0)
        moving = on and 1.0 <= phase <= 8.0
        ask = (2.5 + 0.5 * math.sin(t / 3.0)) if moving else 0.0
        speed = ask
        if hit and HIT_T <= t < HIT_T + 0.3:
            speed = 0.3          # stopped by a wall; the driver still asks
        log.states(L.SETPOINTS, [(ask, 0.0)] * 4, t)
        log.states(L.MEASURED, [(speed + 0.001 * (k % 3), 0.0)] * 4, t)
        rpm = speed / (math.pi * 0.1016) * 6.75 * 60
        total, pdh = 0.0, 12.6 - 0.001 * (k % 7)
        amps = {}
        for m in DRIVES:
            a = (8.0 + 2.0 * math.sin(t)) if moving else 0.5
            if drag and m == "backleft drive" and moving:
                a *= 1.8
            amps[m] = a
            total += a
        pdh -= 0.015 * total
        log.put("/PowerDistribution/Voltage", "double", pdh, t)
        log.put("/PowerDistribution/TotalCurrent", "double", total, t)
        log.put("/PowerDistribution/ChannelCurrent", "double[]", [amps[m] for m in DRIVES] + [0.0] * 20, t)
        for m in DRIVES:
            b = f"/RealOutputs/Motors/{m}/"
            vb = pdh - R[m] * amps[m] - 0.002 * (k % 5)
            if flicker and m == "frontleft drive" and any(abs(t - x) < 0.011 for x in (12.0, 25.0, 44.0)):
                vb -= 3.0
            log.put(b + "BusVolts", "double", vb, t)
            log.put(b + "Amps", "double", amps[m], t)
            log.put(b + "AppliedVolts", "double", 9.0 if moving else 0.0, t)
            log.put(b + "Rpm", "double", rpm + 0.5 * (k % 4), t)
            hot_c = 38.0 + (25.0 if hot and m == "backleft drive" else 0.0) * min(1.0, t / 40)
            log.put(b + "TempC", "double", hot_c, t)
            if m == "backright drive" and hit:
                drops = 1 if t >= HIT_T + 0.4 else 0
                resets = 1 if t >= HIT_T + 0.5 else 0
            log.put(b + "Dropouts", "int64", drops if m == "backright drive" else 0, t)
            log.put(b + "Resets", "int64", resets if m == "backright drive" else 0, t)
        if can_motion and moving and k % 25 == 0:
            errs += 1
        log.put("/SystemStats/CANBus/ReceiveErrorCount", "int64", errs, t)
        log.put("/SystemStats/CANBus/Utilization", "double", 0.4 + 0.001 * (k % 3), t)
        t += 0.02
        k += 1
    log.close()


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class FromLogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.path = os.path.join(cls.tmp, "match.wpilog")
        write_match(cls.path)
        cls.read = BQ.read_log(L.read(cls.path), "match.wpilog", MAP["pdhPorts"])
        cls.clean_path = os.path.join(cls.tmp, "clean.wpilog")
        write_match(cls.clean_path, bad_feed=False, drag=False, hit=False, flicker=False, can_motion=False, hot=False)
        cls.clean = BQ.read_log(L.read(cls.clean_path), "clean.wpilog", MAP["pdhPorts"])

    def ids(self, F, motor=None):
        return {f["id"] for f in F if motor is None or f["title"].startswith(motor)}

    def test_each_feed_is_measured(self):
        r = {m: self.read["feeds"][m]["feed_r"] for m in DRIVES}
        self.assertAlmostEqual(r["frontright drive"], 0.080, delta=0.006)
        self.assertAlmostEqual(r["frontleft drive"], 0.020, delta=0.006)

    def test_the_bad_feed_is_found_with_its_port(self):
        F = BQ.judge_logs([self.read], MAP)
        bad = [f for f in F if f["id"] == "feed"]
        self.assertEqual([f["title"].split(":")[0] for f in bad], ["frontright drive"])
        self.assertEqual(bad[0]["where"], "PDH port 1")
        self.assertEqual(bad[0]["level"], "bad")

    def test_the_hit_and_what_followed(self):
        self.assertEqual(len(self.read["hits"]), 1)
        self.assertAlmostEqual(self.read["hits"][0], HIT_T, delta=0.1)
        F = BQ.judge_logs([self.read], MAP)
        drop = next(f for f in F if f["id"] == "drops")
        self.assertIn("within a second of a hit", drop["seen"])
        self.assertEqual(drop["where"], "CAN: between backleft drive and backright drive")
        self.assertIn("resets", self.ids(F, "backright drive"))

    def test_flicker_drag_heat_and_can_motion(self):
        F = BQ.judge_logs([self.read], MAP)
        self.assertIn("flicker", self.ids(F, "frontleft drive"))
        self.assertIn("drag", self.ids(F, "backleft drive"))
        self.assertIn("hot", self.ids(F, "backleft drive"))
        self.assertIn("can_motion", self.ids(F))
        # Each finding names a fix a student can do and only lessons and problems that exist.
        for f in F:
            self.assertTrue(f["check"] and f["cause"] and f["seen"], f)

    def test_a_clean_robot_has_no_findings(self):
        self.assertEqual(BQ.judge_logs([self.clean], MAP), [])

    def test_a_simulated_log_is_skipped(self):
        self.assertEqual(BQ.judge_logs([dict(self.read, simulated=True)], MAP), [])

    def test_the_report_says_what_it_cannot_see(self):
        rep = BQ.report([self.read], [], ([], {"steer": {}, "drive": {}, "mech": {}, "units": {}}), MAP)
        self.assertEqual(rep["read"]["logs"], 1)
        self.assertTrue(any("thread-locker" in s for s in rep["cant_see"]))
        self.assertEqual(rep["findings"][0]["level"], "bad")


class FromRuns(unittest.TestCase):
    def runs(self, rows):
        docs = {}
        out = []
        for i, (test, day, val) in enumerate(rows):
            f = f"r{i}.json"
            docs[f] = val
            out.append({"file": f, "test": test, "saved": day + "-120000", "outcome": "DONE", "env": "BLOCKS"})
        return out, docs

    def test_steering_slack_that_grows_is_found(self):
        rows, docs = self.runs([("steer_step", "20261001", {"frontleft": 0.40, "backright": 0.45}),
                                ("steer_step", "20261001", {"frontleft": 0.42, "backright": 0.47}),
                                ("steer_step", "20261120", {"frontleft": 1.10, "backright": 0.46})])
        F, seen = BQ.judge_backlash(rows, docs.__getitem__, lambda d: d, lambda d: {}, lambda d: None)
        self.assertEqual([f["title"] for f in F], ["frontleft: its steering slack is growing"])
        self.assertEqual(F[0]["level"], "bad")
        self.assertIn("2026-10-01", F[0]["seen"])
        self.assertIn("Loctite", F[0]["check"])

    def test_a_mechanism_with_its_own_sensor(self):
        # An arm read by a through-bore after its gears, with 0.6 deg of slack, then 1.5 deg.
        def arm(slack):
            t = [i * 0.02 for i in range(400)]
            spos = [10 * math.sin(x) for x in t]
            svel = [10 * math.cos(x) for x in t]
            pos = [s * 3.0 + (slack / 2 if v > 0 else -slack / 2) for s, v in zip(spos, svel)]
            return {"channels": {"pos": pos, "spos": spos, "svel": svel}, "notes": ["system: Arm (PIVOT, deg)"]}
        self.assertAlmostEqual(BQ.system_backlash(arm(0.6))[1], 0.6, delta=0.05)
        rows, docs = self.runs([("system_id", "20261001", arm(0.6)), ("system_id", "20261115", arm(1.5))])
        F, seen = BQ.judge_backlash(rows, docs.__getitem__, lambda d: {}, lambda d: {}, BQ.system_backlash)
        self.assertEqual([f["id"] for f in F], ["backlash_mech"])
        self.assertIn("Arm", F[0]["title"])
        self.assertIn("deg", F[0]["seen"])

    def test_a_mechanism_read_only_through_its_motor_shows_no_slack(self):
        t = [i * 0.02 for i in range(400)]
        spos = [10 * math.sin(x) for x in t]
        doc = {"channels": {"pos": [3 * s for s in spos], "spos": spos, "svel": [10 * math.cos(x) for x in t]},
               "notes": ["system: Elevator (ELEVATOR, m)"]}
        self.assertIsNone(BQ.system_backlash(doc))

    def test_every_battery_high_is_the_robots_path(self):
        fit = lambda r: {"r_ohm": r}  # noqa: E731
        F = BQ.judge_batteries([("20261101", "1", fit(0.031), "run"), ("20261102", "2", fit(0.034), "run")])
        self.assertEqual([f["id"] for f in F], ["main_path"])
        self.assertEqual(BQ.judge_batteries([("20261101", "1", fit(0.031), "run"), ("20261102", "2", fit(0.016), "run")]), [])


class Page(unittest.TestCase):
    def test_troubleshoot_has_the_view_its_route_and_tips(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "web", "trouble.js"), encoding="utf-8") as fh:
            js = fh.read()
        with open(os.path.join(here, "web", "tips.js"), encoding="utf-8") as fh:
            tips = fh.read()
        with open(os.path.join(here, "server.py"), encoding="utf-8") as fh:
            srv = fh.read()
        self.assertIn('<button ${on("quality")} data-tip="trouble.quality">Build quality</button>', js)
        self.assertIn('App.api("/api/buildquality"', js)
        self.assertIn('"/api/buildquality": api_buildquality', srv)
        # Each finding shows where it came from: a match log or the saved runs.
        self.assertIn("srcChip(BQ_FROM[f.id]", js)
        for k in ("trouble.quality", "trouble.bq-run", "trouble.bq-folder", "trouble.bq-read", "trouble.bq-backlash", "trouble.bq-cant"):
            self.assertIn(f'"{k}": [', tips)


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class Links(unittest.TestCase):
    def test_every_lesson_and_problem_a_finding_names_exists(self):
        """Every kind of finding, made for real, links only to lessons and problems that exist."""
        from slothtune import diagnose
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "web", "learn.js"), encoding="utf-8") as fh:
            learn = fh.read()
        ids = {s["id"] for s in diagnose.SYMPTOMS}
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "m.wpilog")
        write_match(path)
        F = BQ.judge_logs([BQ.read_log(L.read(path), "m", MAP["pdhPorts"])] * 2, MAP)
        F += BQ.judge_batteries([("1", "1", {"r_ohm": 0.04}, ""), ("2", "2", {"r_ohm": 0.04}, "")])
        grow = lambda a, b: [{"file": "a", "test": "", "saved": "20261001-1", "outcome": "DONE"},  # noqa: E731
                             {"file": "b", "test": "", "saved": "20261101-1", "outcome": "DONE"}]
        docs = {"a": 0.4, "b": 1.5}
        for test in ("steer_step", "drive_backlash", "system_id"):
            rows = [dict(r, test=test) for r in grow(0, 0)]
            F += BQ.judge_backlash(rows, docs.__getitem__, lambda v: {"frontleft": v}, lambda v: {"frontleft": v},
                                   lambda v: ("Arm", v, "deg"))[0]
        kinds = {f["id"] for f in F}
        self.assertEqual(kinds, {"feed", "flicker", "drops", "resets", "can_motion", "drag", "hot", "main_path",
                                 "backlash_steer", "backlash_drive", "backlash_mech"})
        for f in F:
            for p in f["problems"]:
                self.assertIn(p, ids, f["id"])
            for k in f["learn"]:
                self.assertIn(f"\n    {k}: {{", learn, f"{f['id']}: lesson {k} is missing")


if __name__ == "__main__":
    unittest.main()
