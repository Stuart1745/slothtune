"""Decision 434: the roboRIO's own rails, its comms-disable count and its input against the PDH's, read
from what AdvantageKit logs under /SystemStats/ (LoggedSystemStats). Small made-up logs: each value is
written only when it changes, as the robot writes it."""

import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import buildquality as BQ, logsummary as L

S = "/SystemStats/"
ON = "/DriverStation/Enabled"


def base(end=100.0):
    """Enabled from 1 s to the end, the battery steady."""
    s = L.Series()
    s[ON] = [(0.0, False), (1.0, True), (end, False)]
    s[S + "BatteryVoltage"] = [(0.0, 12.4), (end, 12.4)]
    return s


def meters(rio_under=0.05, end=20.0):
    """The roboRIO's and the PDH's voltage every 20 ms: the PDH at 12 V, the roboRIO ``rio_under`` below."""
    n = int(end / 0.02)
    jitter = lambda k: 0.01 * ((k * 37) % 7 - 3) / 3  # noqa: E731
    pdh = [(k * 0.02, 12.0 + jitter(k)) for k in range(n)]
    rio = [(k * 0.02, 12.0 - rio_under + jitter(k + 3)) for k in range(n)]
    return rio, pdh


class Rails(unittest.TestCase):
    def series(self):
        s = base()
        s[S + "5vRail/CurrentFaults"] = [(0.0, 0), (30.0, 1), (30.3, 2), (60.0, 3)]
        s[S + "5vRail/Voltage"] = [(0.0, 5.0), (30.0, 3.1), (30.6, 5.0)]
        s[S + "5vRail/Current"] = [(0.0, 0.2), (30.0, 1.9), (30.6, 0.2)]
        s[S + "5vRail/Active"] = [(0.0, True), (30.02, False), (31.0, True)]
        s[S + "6vRail/CurrentFaults"] = [(0.0, 4)]              # from before this log: not counted
        s[S + "3v3Rail/CurrentFaults"] = [(0.0, 0), (80.0, 1)]
        return s

    def test_each_rise_is_one_fault_with_when_and_how_many(self):
        got = L.rail_faults(self.series())
        self.assertEqual([(g["rail"], g["t"], g["n"]) for g in got], [("5 V", 30.0, 2), ("5 V", 60.0, 1), ("3.3 V", 80.0, 1)])
        first = got[0]
        self.assertEqual((first["volts"], first["amps"], first["off"]), (3.1, 1.9, True))
        self.assertEqual((got[1]["volts"], got[1]["off"]), (None, False), "nothing logged around the second")

    def test_a_count_from_before_the_log_is_not_a_fault(self):
        self.assertFalse([g for g in L.rail_faults(self.series()) if g["rail"] == "6 V"])

    def test_the_summary_says_when_and_what_to_look_at(self):
        s = L.summarize(self.series())
        evs = [e for e in s["events"] if e.get("kind") == "rail_fault"]
        self.assertEqual(len(evs), 3)
        self.assertIn("5 V rail counted 2 faults", evs[0]["text"])
        self.assertIn("3.1 V at its lowest", evs[0]["text"])
        self.assertIn("switched the rail off", evs[0]["text"])
        self.assertIn("sensor wire on a 5 V pin", evs[0]["text"])
        self.assertIn("teleop +29.0 s", evs[0]["when"])
        titles = [f["title"] for f in s["findings"]]
        self.assertIn("The roboRIO's 5 V rail faulted 3 times", titles)
        self.assertIn("The roboRIO's 3.3 V rail faulted once", titles)

    def test_the_servo_rail_is_named_as_the_servo_rail(self):
        s = base()
        s[S + "6vRail/CurrentFaults"] = [(0.0, 0), (10.0, 1)]
        ev = next(e for e in L.summarize(s)["events"] if e.get("kind") == "rail_fault")
        self.assertIn("6 V rail", ev["text"])
        self.assertIn("servo", ev["text"])
        f = next(f for f in BQ.judge_logs([BQ.read_log(s, "a.wpilog")]) if f["id"] == "rail")
        self.assertIn("servo", f["check"])
        self.assertEqual(f["where"], "roboRIO: 6 V rail")

    def test_build_quality_reports_each_rail_across_logs(self):
        logs = [BQ.read_log(self.series(), "m1.wpilog"), BQ.read_log(self.series(), "m2.wpilog"), BQ.read_log(base(), "m3.wpilog")]
        found = {f["title"]: f for f in BQ.judge_logs(logs) if f["id"] == "rail"}
        five = found["The roboRIO's 5 V rail faulted 6 times"]
        self.assertEqual((five["level"], five["logs"]), ("bad", 2))
        self.assertIn("teleop +29.0 s in m1.wpilog", five["seen"])
        self.assertIn("not which pin or wire", five["cause"])
        self.assertIn("The roboRIO's 3.3 V rail faulted 2 times", found)

    def test_a_fault_just_after_a_hit_is_counted(self):
        e = BQ.electrical(self.series(), jolts=[29.6, 70.0])
        self.assertEqual([x["hit"] for x in e["rails"]], [True, False, False])
        f = next(f for f in BQ.judge_electrical([{"name": "m", "electrical": e}]) if "5 V" in f["title"])
        self.assertIn("1 of them within a second after a hit", f["seen"])

    def test_a_fault_during_a_brownout_is_said_with_it(self):
        s = self.series()
        s[S + "BrownedOut"] = [(0.0, False), (59.7, True), (60.2, False)]
        self.assertEqual([g["brownout"] for g in L.rail_faults(s)], [False, True, False])
        evs = [e for e in L.summarize(s)["events"] if e.get("kind") == "rail_fault"]
        self.assertIn("fix the brownout first", evs[1]["text"])
        self.assertNotIn("brown", evs[0]["text"])
        f = next(f for f in BQ.judge_logs([BQ.read_log(s, "a.wpilog")]) if "5 V" in f["title"])
        self.assertIn("1 of them came while the roboRIO was browned out.", f["seen"])
        self.assertIn("fix the brownout first", f["cause"])

    def test_a_clean_log_says_nothing(self):
        s = L.summarize(base())
        self.assertFalse([e for e in s["events"] if e.get("kind") in ("rail_fault", "comms_disable", "rio_feed")])
        self.assertFalse([f for f in BQ.judge_logs([BQ.read_log(base(), "a.wpilog")])
                          if f["id"] in ("rail", "comms_disable", "rio_feed", "rio_dip")])


class CommsDisables(unittest.TestCase):
    def series(self, radio=True):
        s = base()
        s[ON] = [(0.0, False), (1.0, True), (40.0, False), (42.0, True), (70.0, False), (72.0, True), (90.0, False)]
        s[S + "CommsDisableCount"] = [(0.0, 0), (40.0, 1), (70.0, 2), (95.0, 3)]
        if radio:
            # The radio answered from 3 s, was found silent at 44 s (asked every 5.81 s), back at 50 s.
            s[L.RADIO] = [(3.0, True), (44.0, False), (50.0, True)]
        return s

    def test_each_rise_with_whether_enabled_and_whether_the_radio_answered(self):
        got = L.comms_disables(self.series())
        self.assertEqual([(c["t"], c["n"], c["enabled"], c["radio"]) for c in got],
                         [(40.0, 1, True, True), (70.0, 1, True, False), (95.0, 1, False, False)])

    def test_the_summary_tells_them_apart(self):
        s = L.summarize(self.series())
        evs = [e for e in s["events"] if e.get("kind") == "comms_disable"]
        self.assertEqual([e["level"] for e in evs], ["error", "error", "info"])
        self.assertIn("stopped hearing the Driver Station while enabled", evs[0]["text"])
        self.assertIn("radio was not answering the roboRIO", evs[0]["text"])
        self.assertIn("kept answering", evs[1]["text"])
        self.assertIn("the robot was disabled", evs[2]["text"])
        self.assertEqual([e["when"] for e in evs], ["teleop +38.7 s", "teleop +27.7 s", "disabled, 95.0 s"],
                         "placed as it began: by the time it is counted the robot is disabled")
        f = next(f for f in s["findings"] if "stopped hearing the Driver Station" in f["title"])
        self.assertIn("2 times while enabled", f["title"])
        self.assertIn("1 came with the radio not answering", f["why"])

    def test_without_a_logged_radio_it_points_at_the_driver_stations_log(self):
        ev = next(e for e in L.summarize(self.series(radio=False))["events"] if e.get("kind") == "comms_disable")
        self.assertIn("Driver Station's log", ev["text"])
        self.assertNotIn("kept answering", ev["text"])

    def test_build_quality_counts_only_the_ones_while_enabled(self):
        f = next(f for f in BQ.judge_logs([BQ.read_log(self.series(), "m1.wpilog")]) if f["id"] == "comms_disable")
        self.assertEqual(f["title"], "The roboRIO stopped hearing the Driver Station 2 times while enabled")
        self.assertEqual(f["level"], "bad")
        self.assertIn("1 came while the radio was not answering the roboRIO.", f["seen"])
        self.assertIn("When: teleop +38.7 s, teleop +27.7 s.", f["seen"])
        self.assertIn("Around the other 1, the radio kept answering", f["seen"])
        self.assertIn("only the robot's end", f["cause"])

    def test_disabled_ones_alone_are_no_finding(self):
        s = base()
        s[ON] = [(0.0, False)]
        s[S + "CommsDisableCount"] = [(0.0, 0), (50.0, 1)]
        self.assertFalse([f for f in BQ.judge_logs([BQ.read_log(s, "a.wpilog")]) if f["id"] == "comms_disable"])


class RoboRioFeed(unittest.TestCase):
    def series(self, under=0.05, dips=(), pdh_dips=()):
        s = base(20.0)
        rio, pdh = meters(under)
        for a, b, v in dips:
            rio = [(t, v if a <= t < b else x) for t, x in rio]
        for a, b, v in pdh_dips:
            pdh = [(t, v if a <= t < b else x) for t, x in pdh]
        s[S + "BatteryVoltage"], s["/PowerDistribution/Voltage"] = rio, pdh
        return s

    def test_a_healthy_feed_is_no_finding(self):
        feed = L.rio_feed(self.series())
        self.assertAlmostEqual(feed["under_v"], 0.05, delta=0.02)
        self.assertEqual(feed["dips"], [])
        self.assertFalse([f for f in L.summarize(self.series())["findings"] if "roboRIO" in f["title"]])

    def test_sitting_well_under_the_pdh_all_through(self):
        s = self.series(under=0.7)
        self.assertAlmostEqual(L.rio_feed(s)["under_v"], 0.7, delta=0.02)
        f = next(f for f in L.summarize(s)["findings"] if "under the PDH" in f["title"])
        self.assertIn("about 0.7 V", f["title"])
        self.assertIn("multimeter", f["why"])
        bq = next(f for f in BQ.judge_logs([BQ.read_log(s, "a.wpilog")]) if f["id"] == "rio_feed")
        self.assertIn("the two meters disagree", bq["cause"])
        self.assertEqual(bq["where"], "roboRIO power feed")

    def test_dips_the_pdh_did_not_see(self):
        s = self.series(dips=[(5.0, 5.1, 9.0), (12.0, 12.06, 8.5)])
        dips = L.rio_feed(s)["dips"]
        self.assertEqual([round(d["t"], 2) for d in dips], [5.0, 12.0])
        self.assertEqual([d["rio_v"] for d in dips], [9.0, 8.5])
        evs = [e for e in L.summarize(s)["events"] if e.get("kind") == "rio_feed"]
        self.assertEqual(len(evs), 2)
        self.assertIn("fell to 9.0 V", evs[0]["text"])
        self.assertIn("while the PDH read 12.0 V", evs[0]["text"])
        bq = next(f for f in BQ.judge_logs([BQ.read_log(s, "a.wpilog")]) if f["id"] == "rio_dip")
        self.assertIn("dipped 2 times while the PDH held", bq["title"])
        self.assertIn("down to 8.5 V", bq["seen"])
        self.assertIn("can't say which", bq["cause"])

    def test_one_dip_alone_is_an_event_but_no_build_finding(self):
        s = self.series(dips=[(5.0, 5.1, 9.0)])
        self.assertEqual(len(L.rio_feed(s)["dips"]), 1)
        self.assertFalse([f for f in BQ.judge_logs([BQ.read_log(s, "a.wpilog")]) if f["id"] == "rio_dip"])

    def test_a_real_battery_dip_the_pdh_reports_a_loop_late_is_not_the_feed(self):
        s = self.series(dips=[(7.0, 7.1, 9.0)], pdh_dips=[(7.02, 7.12, 9.0)])
        self.assertEqual(L.rio_feed(s)["dips"], [])

    def test_one_low_reading_is_not_a_dip(self):
        s = self.series(dips=[(7.0, 7.02, 9.0)])
        self.assertEqual(L.rio_feed(s)["dips"], [])

    def test_without_a_pdh_voltage_nothing_is_said(self):
        s = self.series(under=0.7)
        del s["/PowerDistribution/Voltage"]
        self.assertIsNone(L.rio_feed(s))


class Links(unittest.TestCase):
    def test_every_lesson_and_problem_a_finding_names_exists(self):
        from slothtune.tests.test_framegaps_427 import links_exist

        feed = RoboRioFeed().series(under=0.7, dips=[(5.0, 5.1, 9.0), (12.0, 12.06, 8.5)])
        logs = [BQ.read_log(s, "m.wpilog") for s in (Rails().series(), CommsDisables().series(), feed)]
        F = [f for f in BQ.judge_logs(logs) if f["id"] in ("rail", "comms_disable", "rio_feed", "rio_dip")]
        self.assertEqual({f["id"] for f in F}, {"rail", "comms_disable", "rio_feed", "rio_dip"})
        links_exist(self, F)


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class ThroughAfterTheMatch(unittest.TestCase):
    """A log written as the robot writes it, read by After the match: the rail fault is one of its issues."""

    def test_the_rail_fault_and_the_lost_link_are_issues(self):
        from slothtune import postmatch as PM
        from slothtune.tests.aklogs import AkLog

        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "akit_rail.wpilog")
            log = AkLog(p)
            t = 0.0
            while t <= 60.0:
                log.put(ON, "boolean", 0.5 <= t <= 59.5, t)
                log.put(S + "BatteryVoltage", "double", 12.3, t)
                log.put(S + "5vRail/CurrentFaults", "int64", 1 if t >= 20.0 else 0, t)
                log.put(S + "5vRail/Voltage", "double", 2.9 if 20.0 <= t < 20.5 else 5.0, t)
                log.put(S + "CommsDisableCount", "int64", 1 if t >= 40.0 else 0, t)
                t = round(t + 0.02, 6)
            log.close()
            rep = PM.report([p], None, ds_sessions=[], cache=os.path.join(d, "reads"))
            by = {x["kind"]: x for x in rep["issues"]}
            self.assertIn("bq:rail", by)
            self.assertEqual(by["bq:rail"]["title"], "The roboRIO's 5 V rail faulted once")
            self.assertIn("2.9 V at its lowest", by["bq:rail"]["what"])
            self.assertEqual(by["bq:rail"]["where"], ["roboRIO: 5 V rail"])
            self.assertIn("bq:comms_disable", by)
            self.assertIn("while enabled", by["bq:comms_disable"]["title"])


if __name__ == "__main__":
    unittest.main()
