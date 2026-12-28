"""Every check says what it looked at (decision 391): a log that can't show a trouble never reads as clean."""
import os
import tempfile
import time
import unittest
from unittest import mock

from slothtune import dslog, logreplay as R, logsummary as L, postmatch as PM

ROW = "/RealOutputs/Motors/frontleft drive/"


def full(enabled=60.0):
    s = L.Series({"/DriverStation/Enabled": [(0, False), (1, True), (1 + enabled, False)] if enabled else [(0, False), (5, False)],
                  "/SystemStats/BrownedOut": [(0, False)], "/SystemStats/BatteryVoltage": [(0, 12.5)], L.ESTOP: [(0, False)],
                  "/SystemStats/CANBus/OffCount": [(0, 0)], "/SystemStats/CANBus/ReceiveErrorCount": [(0, 0)],
                  "/PowerDistribution/Faults": [(0, 0)], "/RealOutputs/LoggedRobot/FullCycleMS": [(0, 5.0)],
                  L.MEASURED: [(0, [])], ROW + "Present": [(0, True)], ROW + "Resets": [(0, 0)], ROW + "Stage": [(0, "OK")],
                  ROW + "Rpm": [(0, 0.0)], ROW + "AppliedVolts": [(0, 0.0)], ROW + "Amps": [(0, 0.0)]})
    return s


class OneLog(unittest.TestCase):
    def test_a_full_log_is_clean_and_says_for_how_long(self):
        s = L.summarize(full())
        self.assertEqual([k for k, v in s["looked"].items() if v], [])
        self.assertEqual(s["summary"], "Nothing wrong found in 60 s enabled.")

    def test_a_bare_log_says_what_it_cannot_show(self):
        s = L.summarize(L.Series({"/DriverStation/Enabled": [(0, True), (30, False)]}))
        self.assertIn("can't show", s["summary"])
        self.assertEqual(len(s["cant_see"]), len(L.NEEDS))
        self.assertTrue(any(x.startswith("Breakers tripping: this log doesn't have the PDH's faults") for x in s["cant_see"]))

    def test_never_enabled(self):
        self.assertIn("never enabled", L.summarize(full(0))["summary"])

    def test_every_checked_kind_has_its_needs(self):
        self.assertEqual({k for k, _ in PM.CHECKED} - {k for k, *_ in L.NEEDS}, {"tag", "path_end", "set_down"},
                         "postmatch looks for these itself: a tag takes several matches to judge (decision 396), and a "
                         "path's end and an auto's start are in the project's files (decisions 568 and 569)")


class Matches(unittest.TestCase):
    def report(self, logs):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i, s in enumerate(logs):
                p = os.path.join(d, f"m{i}.wpilog")
                open(p, "wb").close()
                os.utime(p, (time.time() - 1000 + i, time.time() - 1000 + i))
                paths.append(p)
            by = dict(zip(paths, logs))
            with mock.patch.object(PM.L, "read", side_effect=lambda p: by[p]):
                return PM.report(paths, ds_sessions=[], cache=os.path.join(d, "reads"))

    def test_only_logs_that_could_show_it_count(self):
        no_pdh = full()
        del no_pdh["/PowerDistribution/Faults"]
        r = self.report([full(), no_pdh])
        self.assertIn("Breakers tripping: none in 1 match (1 more couldn't show it)", r["clean"])
        self.assertAlmostEqual(r["enabled_s"], 120)

    def test_no_data_is_not_clean(self):
        no_pdh = full()
        del no_pdh["/PowerDistribution/Faults"]
        r = self.report([no_pdh])
        self.assertFalse(any(c.startswith("Breakers") for c in r["clean"]))
        self.assertIn("Breakers tripping: these matches don't have the PDH's faults.", r["cant_see"])

    def test_a_log_never_enabled_proves_nothing(self):
        r = self.report([full(0)])
        self.assertFalse(any("none in" in c for c in r["clean"]), r["clean"])
        self.assertTrue(any("under 10 s" in c for c in self.report([full(), full(3)])["cant_see"]))


class Others(unittest.TestCase):
    def test_a_replay_with_nothing_to_read(self):
        self.assertIn("nothing to read", R.describe(R.replay(L.Series({"/DriverStation/Enabled": [(0, True), (9, True)]}))))

    def test_a_driver_station_log_without_the_robot(self):
        c = dslog.checks({"name": "x", "heard_s": 0, "drops": []})[0]
        self.assertEqual((c["id"], c["level"]), ("dslog-drops", "info"))


if __name__ == "__main__":
    unittest.main()
