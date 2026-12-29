"""Decision 626: a match log's long loops are counted while the robot was enabled, not while it waited."""
import os
import tempfile
import unittest

from slothtune import logsummary as L
from slothtune import postmatch as PM

try:
    from slothtune.tests.aklogs import AkLog
    from slothtune import akit
    HAVE = akit.LogWriter is not None
except (ImportError, AttributeError):
    HAVE = False

LOOP = "/RealOutputs/LoggedRobot/FullCycleMS"


def series(wait, drive, slow_waiting=0, slow_driving=0, after=5):
    """``wait`` s disabled, ``drive`` s of teleop, ``after`` s disabled; so many loops of 40 ms in the wait and in the drive."""
    end = wait + drive + after
    n = lambda t: int(round(t * 50))  # noqa: E731
    ms = [20.0 + 0.01 * (k % 3) for k in range(n(end))]
    for k in range(slow_waiting):
        ms[k * 2] = 40.0
    for k in range(slow_driving):
        ms[n(wait) + 10 + k * 5] = 40.0
    return {"/DriverStation/Enabled": [(0.0, False), (wait, True), (wait + drive, False)],
            "/DriverStation/Autonomous": [(0.0, False)], LOOP: [(k * 0.02, v) for k, v in enumerate(ms)]}


def read(s):
    return L.summarize(L.Series(s))


def said(rep):
    return [f["title"] for f in rep["findings"] if "ran long" in f["title"]]


class Counted(unittest.TestCase):
    def test_a_long_wait_does_not_hide_a_matchs_long_loops(self):
        short, long = read(series(5, 150, slow_driving=300)), read(series(1200, 150, slow_driving=300))
        self.assertEqual(short["loop_overruns"], 300)
        self.assertEqual(long["loop_overruns"], 300)
        self.assertEqual(said(long), ["300 robot loops ran long while enabled (worst 40 ms)"])
        self.assertEqual(said(short), said(long))

    def test_the_codes_slow_first_loops_are_not_the_matchs(self):
        rep = read(series(20, 150, slow_waiting=200))
        self.assertEqual(rep["loop_overruns"], 0)
        self.assertEqual(said(rep), [])

    def test_a_robot_never_enabled_has_none(self):
        s = series(20, 0, slow_waiting=200)
        s["/DriverStation/Enabled"] = [(0.0, False)]
        self.assertEqual(read(s)["loop_overruns"], 0)

    def test_a_log_that_does_not_say_when_it_was_enabled_counts_them_all(self):
        s = {LOOP: series(20, 10, slow_waiting=7)[LOOP]}
        self.assertEqual(sum(v > L.OVERRUN_MS for v in L.driven_loops(s, L.phases(s))), 7)


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil")
class AfterTheMatch(unittest.TestCase):
    def test_the_same_trouble_after_a_longer_wait_is_not_worse(self):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i, wait in enumerate((5, 5, 5, 60)):
                p = os.path.join(d, f"akit_{i}.wpilog")
                log = AkLog(p)
                for k, (t, v) in enumerate(series(wait, 40, slow_waiting=wait * 10, slow_driving=12)[LOOP]):
                    log.put("/DriverStation/Enabled", "boolean", wait <= t < wait + 40, t)
                    log.put("/SystemStats/BatteryVoltage", "double", 12.3 + 0.01 * (k % 5), t)
                    log.put(LOOP, "double", v, t)
                log.close()
                os.utime(p, (1.8e9 + 600 * i, 1.8e9 + 600 * i))
                paths.append(p)
            rep = PM.report(paths, {"buses": [], "pdhPorts": {}, "canIds": {}}, cache=os.path.join(d, "reads"))
            row = next(r for r in rep["trends"] if r["key"] == "overruns")
            self.assertEqual((row["values"], row["dir"]), ([12, 12, 12, 12], "steady"))
            text = next(x for x in rep["issues"] if x["kind"] == "overrun")["evidence"][0]["items"][0]["text"]
            self.assertEqual(text, "12 loops ran longer than 25 ms while enabled.")


if __name__ == "__main__":
    unittest.main()
