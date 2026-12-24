"""AdvantageKit 2027's logs (decision 389): a compressed file, new names and new meanings, read into the
2026 names every check here uses."""
import lzma
import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import akit, buildquality as BQ, dslog, logbrowse, logsummary as L, postmatch as PM, wpilog as W


def us(t):
    return int(t * 1e6)


CAN = "/SystemStats/Network/CAN"


def write_2027(path, extra=200):
    log = akit.LogWriter(path)
    rows = {"/RealMetadata/RuntimeType": ("string", [(0, "Systemcore")]),
            "/DriverStation/Enabled": ("boolean", [(0.5, False), (1, True), (21, False), (22, True), (150, False)]),
            "/DriverStation/RobotMode": ("string", [(0.5, "UNKNOWN"), (1, "AUTONOMOUS"), (22, "TELEOPERATED")]),
            "/SystemStats/BatteryVoltage": ("double", [(0.5, 12.6), (40, 6.4), (41, 12.0)]),
            "/SystemStats/Faults/Brownout": ("boolean", [(0.5, False), (40, True), (40.4, False)]),
            "/SystemStats/FaultCounts/CANBusDown": ("int64", [(0.5, 3), (60, 4)]),
            CAN + "0/Utilization": ("double", [(0.5, 40.0), (50, 45.0)]),
            CAN + "1/Utilization": ("double", [(0.5, 88.0)]),
            CAN + "0/RX/Errors": ("int64", [(0.5, 500), (70, 502), (70.5, 505), (90, 506)]),
            CAN + "1/TX/Errors": ("int64", [(0.5, 7)])}
    names = {k: log.entry(k, kind) for k, (kind, _) in rows.items()}
    pad = log.entry("/RealOutputs/Drive/GyroYawDeg", "double")
    for t, k, v in sorted((t, k, v) for k, (_, seq) in rows.items() for t, v in seq):
        names[k].append(v, us(t))
    for i in range(extra):
        pad.append(i * 0.731 % 360, us(150 + i * 0.02))
    log.close()


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil")
class Read(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.plain = os.path.join(self.dir.name, "akit_27-02-01.wpilog")
        write_2027(self.plain, 20000)
        with open(self.plain, "rb") as fh:
            self.raw = fh.read()
        self.xz = self.plain + "xz"
        with open(self.xz, "wb") as fh:
            fh.write(lzma.compress(self.raw))

    def test_both_files_read_the_same(self):
        a, b = L.read(self.plain), L.read(self.xz)
        self.assertEqual(dict(a), dict(b))
        self.assertEqual((a.year, b.year, b.cut_short), (2027, 2027, False))

    def test_its_faults_are_found_by_the_same_checks(self):
        s = L.summarize_file(self.xz)
        kinds = {e["kind"]: e for e in s["events"]}
        self.assertIn("brownout", kinds)
        self.assertIn("busoff", kinds)
        self.assertEqual([p[2] for p in s["phases"]], ["disabled", "auto", "disabled", "teleop", "disabled"])

    def test_the_busiest_bus_as_a_fraction(self):
        u = L.read(self.xz)["/SystemStats/CANBus/Utilization"]
        self.assertAlmostEqual(max(v for _, v in u), 0.88)

    def test_errors_from_before_the_log_are_not_this_logs(self):
        s = L.read(self.xz)
        rx = s["/SystemStats/CANBus/ReceiveErrorCount"]
        self.assertEqual(rx[0][1], 0, "500 since the robot started")
        self.assertEqual(sum(n for _, n in L._increments(rx)), 6)
        self.assertEqual([round(t) for t, _ in L._rising(rx, lambda v: v > 0)], [70, 90], "two spells, not one to the end")
        self.assertEqual(sum(v for _, v in s["/SystemStats/CANBus/TransmitErrorCount"]), 0)
        self.assertEqual(sum(n for _, n in L._increments(s["/SystemStats/CANBus/OffCount"])), 1)

    def test_a_file_cut_short_is_read_up_to_there(self):
        cut = os.path.join(self.dir.name, "cut.wpilogxz")
        whole = lzma.compress(self.raw)
        with open(cut, "wb") as fh:
            fh.write(whole[:len(whole) * 3 // 4])
        s = L.read(cut)
        self.assertTrue(s.cut_short)
        self.assertTrue(s.get("/DriverStation/Enabled"))
        self.assertIn("The log's last moments are missing", [f["title"] for f in L.log_notes(s)])

    def test_not_a_log(self):
        for name, data in (("a.wpilogxz", b"hello, not xz at all"), ("b.wpilogxz", lzma.compress(b"not a wpilog")), ("c.wpilogxz", b"")):
            p = os.path.join(self.dir.name, name)
            with open(p, "wb") as fh:
                fh.write(data)
            with self.assertRaises(ValueError):
                L.read(p)

    def test_every_list_shows_them(self):
        self.assertEqual({os.path.basename(p) for p in PM.local_logs(self.dir.name)},
                         {"akit_27-02-01.wpilog", "akit_27-02-01.wpilogxz"})
        self.assertEqual(len(logbrowse.listing(self.dir.name)["logs"]), 2)
        self.assertEqual(len(BQ.read_folder(self.dir.name)[0]), 2)


class Names(unittest.TestCase):
    def test_a_2026_log_is_left_alone(self):
        s = {"/DriverStation/Autonomous": [(0, True)], "/SystemStats/CANBus/Utilization": [(0, 0.4)]}
        before = dict(s)
        self.assertFalse(W.old_names(s))
        self.assertEqual(s, before)

    def test_a_velocity_is_a_speed(self):
        got = L.wheel_states({L.MEASURED: [(0, [{"velocity": 2.0, "angle": {"value": 0.0}}])]})
        self.assertEqual(got, [(0, [(2.0, 0.0)])])

    def test_names(self):
        self.assertTrue(W.is_log("A.WPILOGXZ"))
        self.assertFalse(W.is_log("a.revlog"))
        self.assertEqual((W.stem("x/a.b.wpilogxz"), W.stem("a.wpilog"), W.stem("a.txt")), ("a.b", "a", "a.txt"))
        self.assertTrue(dslog.FIRST_DS_GLOB.endswith("wpilog*"))


if __name__ == "__main__":
    unittest.main()
