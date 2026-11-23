"""Full log reading and Run diagnostics on a match log (decision 126): structs out of an
AdvantageKit log, and a log replayed through the live checks finds the faults planted in it, at the
time they began, beside the robot's own logged checks."""

import contextlib
import io
import json
import os
import struct
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import logreplay as R, logsummary as L, server
from slothtune.robotrepo import needs_robots

if HAVE:
    from slothtune.tests import aklogs

PLANTS = {n: (0.15, 2.8, 0.33) for n in ("frontleft", "frontright", "backleft", "backright")}


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class StructsInTheLog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = os.path.join(cls.tmp.name, "drive.wpilog")
        aklogs.drive_log(cls.path, PLANTS, seconds=8.0)
        cls.s = L.read(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_swerve_states_come_out_as_dicts(self):
        t, states = self.s[L.MEASURED][5]
        self.assertEqual(len(states), 4)
        self.assertEqual(set(states[0]), {"speed", "angle"})
        self.assertIn("value", states[0]["angle"])
        rows = L.wheel_states(self.s)
        self.assertEqual(len(rows[0][1]), 4)
        self.assertIsInstance(rows[-1][1][0][0], float)

    def test_pose_and_driving(self):
        p = self.s[L.POSE][-1][1]
        self.assertGreater(abs(p["translation"]["x"]), 0.1)
        d = L.driving(self.s)
        self.assertGreater(d["top_speed_mps"], 1.0)
        self.assertGreater(d["distance_m"], 0.1)
        rep = L.summarize(self.s)
        self.assertEqual(rep["driving"], d)
        self.assertFalse(rep["simulated"])
        self.assertFalse(rep["replayed"])

    def test_a_struct_with_no_schema_is_counted_not_fatal(self):
        path = os.path.join(self.tmp.name, "odd.wpilog")
        log = aklogs.AkLog(path)
        log.put("/RealOutputs/Mine/Thing", "struct:Mystery", b"\0" * 8, 1.0)
        log.put("/RealOutputs/Mine/Pose", "struct:Pose2d", struct.pack("<ddd", 1, 2, 0), 1.0)
        log.put("/DriverStation/Enabled", "boolean", True, 1.0)
        log.close()
        s = L.read(path)
        self.assertEqual(s.undecoded, {"struct:Mystery": 1})
        self.assertEqual(s["/RealOutputs/Mine/Pose"][0][1]["translation"], {"x": 1.0, "y": 2.0})
        titles = [f["title"] for f in L.summarize(s)["findings"]]
        self.assertTrue(any("no description" in t for t in titles), titles)

    def test_replay_outputs_are_left_out_and_said(self):
        path = os.path.join(self.tmp.name, "replayed.wpilog")
        log = aklogs.AkLog(path)
        log.put("/RealOutputs/Odometry/Robot", "struct:Pose2d", struct.pack("<ddd", 1, 1, 0), 1.0)
        log.put("/ReplayOutputs/Odometry/Robot", "struct:Pose2d", struct.pack("<ddd", 9, 9, 0), 1.0)
        log.close()
        s = L.read(path)
        self.assertTrue(s.replayed)
        self.assertNotIn("/ReplayOutputs/Odometry/Robot", s)
        self.assertEqual(s[L.POSE][0][1]["translation"]["x"], 1.0)
        self.assertIn("A replayed log: read for what the robot did", [f["title"] for f in L.summarize(s)["findings"]])

    def test_a_simulators_log_says_so(self):
        path = os.path.join(self.tmp.name, "sim.wpilog")
        aklogs.drive_log(path, PLANTS, seconds=3.0, simulated=True)
        s = L.read(path)
        self.assertTrue(s.simulated)
        rep = L.summarize(s)
        self.assertTrue(rep["simulated"])
        self.assertIn("A simulator wrote this log", [f["title"] for f in rep["findings"]])
        self.assertIn("simulator's log", R.describe(R.replay(s)))


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = os.path.join(cls.tmp.name, "faults.wpilog")
        aklogs.faults_log(cls.path)
        cls.s = L.read(cls.path)
        cls.rep = R.diagnostics(cls.s, names=aklogs.NAMES)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def flag(self, rule, module):
        return next((f for f in self.rep["flags"] if f["rule"] == rule and f["module"] == module), None)

    def test_frames_are_live_snapshots(self):
        t, live = next(x for x in R.frames(self.s, aklogs.NAMES) if x[1]["mode"] != "DISABLED")
        for k in ("steer", "steer_sp", "v", "v_sp", "drive_amps", "faults", "motors", "bus", "mode", "watch"):
            self.assertIn(k, live)
        self.assertEqual(len(live["steer"]), 4)
        self.assertEqual(live["mode"], "TELEOP")
        self.assertAlmostEqual(live["bus"], 12.2)

    def test_the_planted_faults_at_their_times(self):
        back = self.flag("drive_backwards", "frontright")
        self.assertIsNotNone(back, self.rep["flags"])
        self.assertAlmostEqual(back["since"], 3.0, delta=0.05)
        steer = self.flag("steer_not_reaching", "backleft")
        self.assertIsNotNone(steer)
        self.assertAlmostEqual(steer["since"], 6.0, delta=0.05)
        self.assertIn("30", steer["detail"])

    def test_nothing_else_is_flagged(self):
        self.assertEqual({(f["rule"], f["module"]) for f in self.rep["flags"]},
                         {("drive_backwards", "frontright"), ("steer_not_reaching", "backleft"),
                          ("system_off_target", "Shooter")})

    def test_the_robots_own_check_from_the_log(self):
        own = self.flag("system_off_target", "Shooter")
        self.assertEqual(own["source"], "robot")
        self.assertAlmostEqual(own["since"], 7.0, delta=0.05)

    def test_findings_name_the_log_and_when(self):
        f = next(f for f in self.rep["findings"] if any("frontright" in e for e in f["evidence"]))
        self.assertEqual(f["source"], "log")
        self.assertAlmostEqual(f["at_s"], 3.0, delta=0.05)
        self.assertIn("wheel_backwards", [p["id"] for p in f["problems"]])

    def test_module_names_from_the_motors(self):
        self.assertEqual(R.module_names(L.read(_drive(self.tmp.name))), list(aklogs.NAMES))

    def test_counted_once_per_episode(self):
        self.assertEqual(self.flag("drive_backwards", "frontright")["count"], 1)
        self.assertGreater(self.rep["enabled_s"], 9.0)
        self.assertLess(self.rep["duration_s"], 12.0)


def _drive(folder):
    path = os.path.join(folder, "names.wpilog")
    if not os.path.exists(path):
        aklogs.drive_log(path, PLANTS, seconds=2.0)
    return path


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class PageAndCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = os.path.join(cls.tmp.name, "faults.wpilog")
        aklogs.faults_log(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_api(self):
        self.assertIn("/api/diagnostics/log", server.POST)
        r = server.api_diagnostics_log({"file": self.path})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["log"]["name"], "faults.wpilog")
        self.assertGreaterEqual(r["log"]["flags"], 3)
        self.assertTrue(any(f["source"] == "log" for f in r["findings"]))
        self.assertFalse(server.api_diagnostics_log({"file": self.path + ".nope"})["ok"])

    def test_the_page_has_the_button(self):
        with open(os.path.join(os.path.dirname(L.__file__), "web", "trouble.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('id="ts-diag-log"', js)
        self.assertIn('App.api("/api/diagnostics/log", { file })', js)

    def run_cli(self, *argv):
        from slothtune import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["--json", "diagnose", *argv])
        return code, json.loads(out.getvalue())

    def test_log_needs_all(self):
        code, d = self.run_cli("--log", self.path)
        self.assertNotEqual(code, 0)
        self.assertIn("--log goes with --all", d["error"])

    @needs_robots
    def test_cli_all_with_a_log(self):
        code, d = self.run_cli("--all", "--project", "Peashooter", "--log", self.path)
        self.assertEqual(code, 1)
        said = [e for f in d["findings"] for e in f["evidence"]]
        self.assertTrue(any("frontright" in e and "opposite" in e for e in said), said)
        self.assertIn("Replayed the log", d["log"]["about"])


if __name__ == "__main__":
    unittest.main()
