"""Tuning from REVLib's own .revlog: four drive SPARKs answering a known plant, logged the way a
SPARK sends its status frames (STATUS_0 every 10 ms, STATUS_2 every 20 ms, each SPARK on its own
phase, millisecond times), and the fit gets the plant back. Also: which SPARK is which wheel, rpm
instead of m/s, a missing drive motor, and the server and CLI reading a .revlog."""

import io
import json
import math
import os
import random
import tempfile
import unittest

from slothtune import passivetune as P
from slothtune import revlog

PLANTS = {"frontleft": (0.15, 2.8, 0.33), "frontright": (0.20, 2.7, 0.30),
          "backleft": (0.12, 2.9, 0.36), "backright": (0.15, 2.8, 0.33)}
IDS = {1: "frontleft", 3: "frontright", 5: "backleft", 7: "backright"}


class Robot:
    def __init__(self, top=4.6, gear=None, wheel_in=3.0):
        self.top, self.gear, self.wheel_in, self.tune = top, gear, wheel_in, {"driveFeedforward": {}}

    def module_names(self):
        return list(PLANTS)

    def max_module_speed(self):
        return self.top

    def wheel_d_in(self):
        return self.wheel_in

    def drive_gear(self):
        if self.gear is None:
            raise KeyError("gearRatio")
        return self.gear

    def can_ids(self):
        out = {}
        for cid, n in IDS.items():
            out.setdefault(cid, []).append(f"{n} drive")
            out.setdefault(cid + 1, []).append(f"{n} angle")
        return out


def drive(seconds=60.0, seed=3, rpm_per_mps=None, skip=(), version=1):
    """The bytes of a .revlog: a driver's pushes (changed each 20 ms loop) through each module's
    plant at 1 ms, the SPARK reporting what it applied and how fast it turned."""
    rnd = random.Random(seed)
    plan, t = [], 1.0
    while t < seconds:
        hold = rnd.uniform(0.4, 1.6)
        plan.append((t, t + hold, rnd.choice((-1, 1)) * rnd.uniform(1.5, 11.0)))
        t += hold + rnd.uniform(0.0, 0.6)
    v = {n: 0.0 for n in PLANTS}
    cmd = 0.0
    frames = []
    phase = {cid: (1 + 2 * k, 5 + 3 * k) for k, cid in enumerate(IDS)}
    for ms in range(int((seconds + 1) * 1000)):
        t = ms / 1000.0
        if ms % 20 == 0:
            cmd = next((V for a, b, V in plan if a <= t < b), 0.0)
        bus = 12.3 - 0.06 * abs(cmd)
        for cid, n in IDS.items():
            kS, kV, kA = PLANTS[n]
            s = math.copysign(1.0, v[n]) if abs(v[n]) >= 1e-3 else math.copysign(1.0, cmd)
            if abs(v[n]) < 1e-3 and abs(cmd) <= kS:
                v[n] = 0.0
            else:
                v[n] += 0.001 * (cmd - kS * s - kV * v[n]) / kA
            if n in skip:
                continue
            p0, p2 = phase[cid]
            if ms % 10 == p0 % 10:
                frames.append((t, cid, 0, revlog.status0(cmd / bus, bus, 3 * abs(cmd), 30)))
            if ms % 20 == p2:
                speed = v[n] + rnd.gauss(0, 0.01)
                frames.append((t, cid, 2, revlog.status2(speed * (rpm_per_mps or 1.0), 0.0)))
    return revlog.write_v1(frames) if version == 1 else revlog.write_v2(frames, enabled_at=0.5)


class Recovers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blob = drive()
        cls.rep = P.analyze(revlog.to_series(revlog.read(cls.blob), Robot()), Robot())

    def test_gains_come_back(self):
        for n, (kS, kV, kA) in PLANTS.items():
            d = self.rep["modules"][n]["drive"]
            with self.subTest(module=n):
                self.assertTrue(d["ok"], d)
                self.assertAlmostEqual(d["kV"], kV, delta=0.03 * kV)
                self.assertAlmostEqual(d["kA"], kA, delta=0.08 * kA)
                self.assertAlmostEqual(d["kS"], kS, delta=0.05)
                self.assertIn(d["confidence"], ("high", "medium"))
        self.assertEqual(len(self.rep["edits"]), 12)

    def test_version_2(self):
        rep = P.analyze(revlog.to_series(revlog.read(drive(version=2)), Robot()), Robot())
        d = rep["modules"]["backleft"]["drive"]
        self.assertTrue(d["ok"], d)
        self.assertAlmostEqual(d["kV"], 2.9, delta=0.03 * 2.9)

    def test_spark_reporting_rpm(self):
        # No velocity conversion factor: the SPARK says motor rpm. 4.71:1 and a 3 in wheel.
        per = 60.0 * 4.71 / (math.pi * 3.0 * 0.0254)
        robot = Robot(gear=4.71)
        series = revlog.to_series(revlog.read(drive(seconds=40, rpm_per_mps=per)), robot)
        self.assertEqual(series.velocity_units, "rpm")
        d = P.analyze(series, robot)["modules"]["frontleft"]["drive"]
        self.assertAlmostEqual(d["kV"], 2.8, delta=0.03 * 2.8)


class WhichWheel(unittest.TestCase):
    def test_needs_the_robot(self):
        log = revlog.read(revlog.write_v1([(0.0, 1, 2, revlog.status2(0, 0))]))
        with self.assertRaises(revlog.RevlogError):
            revlog.to_series(log)

    def test_drive_ids_from_the_module_files(self):
        self.assertEqual(revlog.drive_ids(Robot()), IDS)

    def test_missing_drive_motor_named(self):
        series = revlog.to_series(revlog.read(drive(seconds=5, skip=("backright",))), Robot())
        self.assertEqual(series.missing, ["backright"])
        self.assertNotIn("/RealOutputs/Motors/backright drive/AppliedVolts", series)


class RealLogsSaid(unittest.TestCase):
    """What two real robot logs found (11-26): a Systemcore log from REVLib 2027's preview, whose times
    were about a million times too large and wrapped (wpilibsuite/SystemcoreTesting #398), and a
    roboRIO log in which nobody drove."""

    def frames(self, stretch=1.0, cmd=0.0):
        out = []
        for k in range(600):
            ms = round(k * 20 * stretch) % 2 ** 32   # the 2027 preview: 20 ms became 20,000 s, then wrapped
            for cid in IDS:
                out.append((ms / 1000.0, cid, 0, revlog.status0(cmd, 12.3)))
                out.append((ms / 1000.0, cid, 2, revlog.status2(0.0, 0.0)))
        return out

    def test_a_broken_clock_is_named_and_nothing_fitted(self):
        log = revlog.read(revlog.write_v1(self.frames(stretch=1e6)))
        self.assertIn("clock is broken", log.clock_problem())
        rep = P.analyze(revlog.to_series(log, Robot()), Robot())
        for n, m in rep["modules"].items():
            self.assertFalse(m["drive"]["ok"])
            self.assertIn("clock is broken", m["drive"]["reason"], n)
        self.assertIn("clock is broken", rep["summary"])
        self.assertEqual(rep["edits"], [])

    def test_a_good_clock_says_nothing(self):
        self.assertIsNone(revlog.read(revlog.write_v1(self.frames())).clock_problem())
        self.assertIsNone(revlog.read(Recovers.blob if hasattr(Recovers, "blob") else drive(seconds=5)).clock_problem())

    def test_nobody_drove_is_not_blamed_on_a_simulator(self):
        rep = P.analyze(revlog.to_series(revlog.read(revlog.write_v1(self.frames())), Robot()), Robot())
        why = rep["modules"]["frontleft"]["drive"]["reason"]
        self.assertIn("nobody drove the robot", why)
        self.assertNotIn("simulat", why)


class RealLogsNameTheSpark(unittest.TestCase):
    def test_a_drive_spark_not_in_the_log_is_named_by_can_id(self):
        # A real log from another robot (11-26) was told it 'doesn't record the drive motors' volts'.
        series = revlog.to_series(revlog.read(drive(seconds=5, skip=("backright",))), Robot())
        why = P.analyze(series, Robot())["modules"]["backright"]["drive"]["reason"]
        cid = {n: c for c, n in IDS.items()}["backright"]
        self.assertIn(f"no SPARK with CAN ID {cid}", why)
        self.assertNotIn("Sloth Tune's library", why)

    def test_a_drive_spark_with_no_speed_frames_says_so(self):
        cid = {n: c for c, n in IDS.items()}["frontleft"]
        frames = [(k * 0.01, c, f, revlog.status0(0.2, 12.3) if f == 0 else revlog.status2(1.0, 0.0))
                  for k in range(400) for c in IDS for f in (0, 2) if not (c == cid and f == 2)]
        series = revlog.to_series(revlog.read(revlog.write_v1(frames)), Robot())
        why = P.analyze(series, Robot())["modules"]["frontleft"]["drive"]["reason"]
        self.assertIn(f"SPARK {cid} (frontleft's drive) is in this log but sent no speed frames", why)


class ServerAndCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = os.path.join(cls.tmp.name, "REV_20261123_101500.revlog")
        with open(cls.path, "wb") as fh:
            fh.write(drive(seconds=30, skip=("backright",)))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_listed_beside_wpilogs(self):
        from slothtune import server
        files = server.api_logs({"folder": self.tmp.name})["files"]
        self.assertEqual([(f["name"], f["kind"]) for f in files], [("REV_20261123_101500.revlog", "revlog")])

    def test_api_tunes_with_the_project(self):
        from slothtune import server
        real_project, real_reload = server.S.project, server.S.reload_project
        server.S.project, server.S.reload_project = Robot(), lambda: None
        try:
            rep = server.api_logtune({"file": self.path})
        finally:
            server.S.project, server.S.reload_project = real_project, real_reload
        self.assertEqual(rep["source"], "revlog")
        self.assertTrue(rep["modules"]["frontleft"]["drive"]["ok"])
        self.assertIn("backright", rep["revlog_notes"][0])

    def test_api_without_a_project_says_pick_the_robot(self):
        from slothtune import server
        real_project, real_reload = server.S.project, server.S.reload_project
        server.S.project, server.S.reload_project = None, lambda: None
        try:
            rep = server.api_logtune({"file": self.path})
        finally:
            server.S.project, server.S.reload_project = real_project, real_reload
        self.assertFalse(rep["ok"])
        self.assertIn("pick the robot", rep["error"])

    def test_cli_without_project_refuses(self):
        from slothtune import cli
        buf = io.StringIO()
        import contextlib
        with contextlib.redirect_stdout(buf):
            code = cli.main(["logtune", self.path, "--json"])
        self.assertNotEqual(code, 0)
        self.assertIn("pick the robot", json.loads(buf.getvalue())["error"])


if __name__ == "__main__":
    unittest.main()
