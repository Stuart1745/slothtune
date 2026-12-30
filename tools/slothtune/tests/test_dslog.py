"""The Driver Station's logs (dslog.py): files built byte by byte in the documented layout, read back."""

import os
import re
import struct
import tempfile
import unittest

from slothtune import diagnose, dslog as D

MODES = {"teleop": 2, "auto": 1, "disabled": 0}


def record(mode=None, trip=4.0, loss=0.0, volts=12.5, cpu=0.3, brownout=False, pd=33, can=0.1):
    mask = 0xFF                      # a set bit means "off"
    if brownout:
        mask &= ~(1 << 7)
    if mode:
        mask &= ~(1 << MODES[mode])
    data = struct.pack(">BbHBBBBH", int(trip / 0.5), int(round(loss / 0.04)), int(volts * 256), int(round(cpu / 0.005)),
                       mask, int(round(can / 0.005)), 80, 256)
    return data + bytes([0, 0, 0, pd]) + bytes(pd if pd in (25, 33) else 0)


def dslog_bytes(records):
    return struct.pack(">iqQ", 4, 3_870_000_000, 0) + b"".join(records)


def dsevents_bytes(entries):
    out = struct.pack(">iqQ", 4, 3_870_000_000, 0)
    for t, text in entries:
        raw = text.encode("utf-8")
        out += struct.pack(">qQi", 3_870_000_000 + int(t), 0, len(raw)) + raw
    return out


def session():
    """Off, then 100 records driving, a 10-record gap, driving with a 5-record brownout, then off."""
    recs = [record() for _ in range(20)]
    recs += [record("teleop", trip=3.0) for _ in range(100)]
    recs += [record() for _ in range(10)]
    recs += [record("teleop", trip=3.0, brownout=20 <= i < 25, volts=6.5 if 20 <= i < 25 else 12.4) for i in range(50)]
    recs += [record() for _ in range(20)]
    return recs


class ReadTest(unittest.TestCase):
    def test_records_and_their_flags(self):
        log = D.read_dslog(dslog_bytes(session()))
        self.assertEqual(len(log["trip_ms"]), 200)
        self.assertEqual(log["trip_ms"][25], 3.0)
        self.assertAlmostEqual(log["volts"][25], 12.5, places=2)
        self.assertTrue(log["enabled"][25])
        self.assertFalse(log["connected"][5])
        self.assertEqual(sum(log["brownout"]), 5)

    def test_every_power_distribution_size(self):
        for pd in (33, 25, 0):
            log = D.read_dslog(dslog_bytes([record("disabled", pd=pd), record("teleop", pd=pd)]))
            self.assertEqual(log["enabled"], [False, True], pd)

    def test_events_lose_their_tags(self):
        ev = D.read_dsevents(dsevents_bytes([(3, "<TagVersion>1 <time> 00:03 <message> Ping Results: link-GOOD, "
                                                  "DS radio(.4)-GOOD, robot radio(.1)-bad, cRIO(.2)-bad, FMS-bad")]))
        self.assertEqual(ev[0][0], 3)
        self.assertTrue(ev[0][1].startswith("Ping Results"))

    def test_another_version_is_refused(self):
        with self.assertRaises(ValueError):
            D.read_dslog(struct.pack(">iqQ", 3, 0, 0))


class SummaryTest(unittest.TestCase):
    def summary(self):
        events = [(2, "<message> Ping Results: link-GOOD, DS radio(.4)-GOOD, robot radio(.1)-bad, cRIO(.2)-bad, FMS-bad"),
                  (2, "<message> Warning: loop overrun 0.021 s"), (3, "<message> Warning: loop overrun 0.034 s")]
        return D.summary(D.read_dslog(dslog_bytes(session())), D.read_dsevents(dsevents_bytes(events)), "2026_10_17 10_05_33 Sat")

    def test_a_drop_while_driving_and_a_brownout(self):
        s = self.summary()
        self.assertEqual([{k: d[k] for k in ("at_s", "length_s", "while_enabled")} for d in s["drops"]],
                         [{"at_s": 2.4, "length_s": 0.2, "while_enabled": True}], "not the off time at either end")
        self.assertEqual(s["brownouts"], 1)
        self.assertEqual(s["min_volts"], 6.5)
        self.assertEqual(s["ping_bad"], {"robot radio (.1)": 1, "cRIO (.2)": 1, "FMS": 1})
        self.assertEqual(s["messages"][0], ("Warning: loop overrun # s", 2), "numbers folded, so repeats count")

    def test_its_checks(self):
        c = {x["id"]: x for x in D.checks(self.summary())}
        self.assertEqual(c["dslog-drops"]["level"], "fail")
        self.assertIn("while enabled", c["dslog-drops"]["title"])
        self.assertEqual(c["dslog-brownout"]["level"], "fail")
        self.assertEqual(c["dslog-trip"]["level"], "ok")
        self.assertIn("robot radio (.1)", c["dslog-ping"]["title"])

    def gaps(self, gap, after=100):
        """2 s of driving, the gap's records, 2 s more (or ``after`` records): what link() and summary() make of it."""
        recs = [record("teleop", volts=12.4 + 0.01 * (i % 3)) for i in range(100)] + list(gap)
        recs += [record("teleop", volts=12.4 + 0.01 * (i % 3)) for i in range(after)]
        log = D.read_dslog(dslog_bytes(recs))
        return D.link(log), D.summary(log)

    def test_a_gap_where_the_numbers_kept_arriving_is_the_code_not_the_link(self):
        # Seen in 850 of 988 gaps in real sessions: no mode reported, the battery and CPU still changing.
        # A minute of driving after it: a session long enough to say the link held (decision 685).
        lk, s = self.gaps((record(None, volts=12.3 + 0.02 * i, cpu=0.6 + 0.01 * i) for i in range(4)), after=3000)
        self.assertEqual(lk["drops"], [])
        self.assertEqual(lk["stalls"], [{"t": 2.0, "s": 0.08, "enabled": True}])
        self.assertEqual(s["stalls"], [{"at_s": 2.0, "length_s": 0.08, "while_enabled": True}])
        self.assertEqual({x["id"]: x["level"] for x in D.checks(s)}["dslog-drops"], "ok", "the link held")
        # A second long: still the code, however long, while new numbers arrive.
        lk, _ = self.gaps(record(None, volts=12.3 + 0.01 * (i % 5)) for i in range(50))
        self.assertEqual((len(lk["drops"]), [x["s"] for x in lk["stalls"]]), (0, [1.0]))

    def test_a_gap_with_nothing_new_is_the_link(self):
        lk, _ = self.gaps(record(None) for _ in range(6))                  # 120 ms of nothing new
        self.assertEqual(([d["s"] for d in lk["drops"]], lk["stalls"]), ([0.12], []))
        lk, _ = self.gaps(record(None, loss=0.4) for _ in range(3))         # short, and packets were lost
        self.assertEqual(([d["s"] for d in lk["drops"]], lk["stalls"]), ([0.06], []))

    def test_a_short_gap_with_nothing_new_and_nothing_lost_is_left_alone(self):
        # Three identical records in a row happen 7% of the time with the robot answering: too short to tell.
        lk, s = self.gaps(record(None) for _ in range(4))
        self.assertEqual((lk["drops"], lk["stalls"]), ([], []))
        self.assertEqual((s["drops"], s["stalls"]), ([], []))

    def test_a_clean_session(self):
        recs = [record("teleop", trip=3.0) for _ in range(3100)]          # 62 s of driving
        c = {x["id"]: x["level"] for x in D.checks(D.summary(D.read_dslog(dslog_bytes(recs))))}
        self.assertEqual((c["dslog-drops"], c["dslog-brownout"], c["dslog-loss"]), ("ok", "ok", "ok"))

    def test_two_clean_seconds_clear_nothing(self):
        # Decision 685: too short to show a loose connection or a sagging battery, so neither is passed.
        recs = [record("teleop", trip=3.0) for _ in range(100)]
        c = {x["id"]: x for x in D.checks(D.summary(D.read_dslog(dslog_bytes(recs))))}
        self.assertEqual((c["dslog-drops"]["level"], c["dslog-brownout"]["level"]), ("info", "info"))
        self.assertTrue(c["dslog-drops"].get("thin") and c["dslog-brownout"].get("thin"))

    def test_a_busy_link(self):
        recs = [record("teleop", trip=30.0, loss=0.12) for _ in range(100)]
        c = {x["id"]: x["level"] for x in D.checks(D.summary(D.read_dslog(dslog_bytes(recs))))}
        self.assertEqual((c["dslog-trip"], c["dslog-loss"]), ("warn", "warn"))


class StallCluesTest(unittest.TestCase):
    """What a session says about its stalls besides when: seen on a real robot's December sessions, 55 stalls
    7.70 s apart, the robot's own timing blaming robotPeriodic() and never the command scheduler."""

    def timed(self, stalls, every=385, events=()):
        """2 s of driving, then ``stalls`` four-record stalls ``every`` records apart."""
        drive = [record("teleop", volts=12.4 + 0.01 * (i % 3)) for i in range(every - 4)]
        stall = [record(None, volts=12.3 + 0.02 * i, cpu=0.6 + 0.01 * i) for i in range(4)]
        recs = drive[:100] + (stall + drive) * stalls
        return D.summary(D.read_dslog(dslog_bytes(recs)), D.read_dsevents(dsevents_bytes(events)), "s1")

    def test_stalls_the_same_time_apart_are_on_a_timer(self):
        s = self.timed(6)
        self.assertEqual([x["at_s"] for x in s["stalls"]][:3], [2.0, 9.7, 17.4])
        self.assertEqual(s["stall_clues"]["rhythm"], {"period_s": 7.7, "count": 5})
        why = {x["id"]: x for x in D.checks(s)}["dslog-stall"]
        self.assertEqual((why["level"], why["title"]), ("warn", "The robot program froze 6 times while enabled (longest 0.08 s)"))
        self.assertIn("5 of them came 7.7 s apart", why["why"])
        self.assertIsNone(self.timed(4)["stall_clues"]["rhythm"], "three the same time apart can be chance")

    def test_the_robots_own_timing_names_the_slow_step(self):
        at = [2 + 7.7 * k for k in range(6)]
        trace = "\tSmartDashboard.updateValues(): 0.001s\trobotPeriodic(): 0.07s Loop time of 0.02s overrun"
        s = self.timed(6, events=[(t, trace) for t in at])
        c = s["stall_clues"]
        self.assertEqual((c["traced"], c["step"], c["scheduler"]), (6, {"name": "robotPeriodic()", "ms": 70}, None))
        self.assertIsNone(c["library"])
        self.assertIn("look at what robotPeriodic() runs besides it", D.stall_words(c))
        # The command scheduler's own report came with them: its slowest step is the one to look at.
        named = "CommandScheduler loop overrun \tVision.periodic(): 0.116s\tbuttons.run(): 0.002s"
        c = self.timed(6, events=[(t, x) for t in at for x in (trace, named)])["stall_clues"]
        self.assertEqual(c["scheduler"], {"name": "Vision.periodic()", "ms": 116, "count": 6})
        self.assertIn("the command scheduler named Vision.periodic() (116 ms)", D.stall_words(c))

    def test_the_robot_library_names_whose_time_it_was(self):
        path = os.path.join(os.path.dirname(D.__file__), "..", "..", "common", "slothtune", "java", "frc", "lib",
                            "slothtune", "LoopFreeze.java")
        with open(path, encoding="utf-8") as fh:
            java = fh.read()
        fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', java[java.index("String FORMAT ="):java.index("private int count")]))

        def line(*args):
            return fmt % args       # the robot's own format: the reader must read what it writes

        ours = line(81, 1, "", 66, "motor data", 61, 0)
        self.assertEqual(ours, "[slothtune] The robot loop froze for 81 ms (1 time since the last report). Sloth Tune's "
                               "part: 66 ms, most in motor data (61 ms). Garbage collection: 0 ms.")
        twice = [(2, "Warning at frc.lib.slothtune.SlothTune.noteLoop(SlothTune.java:1570): " + ours), (2, ours)]
        lib = self.timed(6, events=twice)["stall_clues"]["library"]
        self.assertEqual(lib, {"reports": 1, "loop_ms": 81, "own_ms": 66, "part": "motor data", "part_ms": 61,
                               "gc_ms": 0, "blame": "Sloth Tune's motor data"})
        blame = lambda *rows: self.timed(6, events=[(2 + 31 * i, line(*r)) for i, r in enumerate(rows)])["stall_clues"]["library"]["blame"]  # noqa: E731
        self.assertEqual(blame((90, 3, "s", 70, "live data", 2, 72), (88, 2, "s", 66, "live data", 2, 64)), "garbage collection")
        self.assertEqual(blame((75, 2, "s", 4, "live data", 2, 0)), "the robot's other code")
        self.assertIn("So the time goes in the robot's other code.",
                      D.stall_words(self.timed(6, events=[(2, line(75, 2, "s", 4, "live data", 2, 0))])["stall_clues"]))
        self.assertIsNone(self.timed(6)["stall_clues"]["library"], "robot code without it says nothing")

    def test_no_stall_no_clues(self):
        s = D.summary(D.read_dslog(dslog_bytes([record("teleop") for _ in range(100)])))
        self.assertEqual((s["stall_clues"], D.stall_words(s["stall_clues"])), (None, ""))
        self.assertNotIn("dslog-stall", {x["id"] for x in D.checks(s)})


class StorageTest(unittest.TestCase):
    """The roboRIO's storage, from the messages the Driver Station keeps: on a real roboRIO 1 without a USB
    stick, REVLib's status logger filled it to 7 MB free, and 1,227 of its 1,249 logs were empty."""

    SAID = [(1, "Info roboRIO: Disk Free 60 MB, Memory Free 30 MB. DS Laptop: CPU 20%"),
            (2, "[AdvantageKit] No USB stick in the roboRIO 1 (it has no SD card to log to): streaming live to"
                " AdvantageScope, but no match log is kept. Insert a FAT32 USB stick to keep logs."),
            (3, "StatusLogger: It is not recommended to log to RoboRIO internal storage. Plug in a flash drive."),
            (40, "Info roboRIO: Disk Free 8 MB, Memory Free 3 MB. DS Laptop: CPU 20%")]

    def summary(self, events):
        return D.summary(D.read_dslog(dslog_bytes([record("teleop") for _ in range(100)])),
                         D.read_dsevents(dsevents_bytes(events)), "s1")

    def test_what_the_messages_say(self):
        s = self.summary(self.SAID)
        self.assertEqual(s["rio"], {"disk_mb": 8.0, "no_log_kept": True, "rev_internal": True, "rev_stopped": False})
        c = {x["id"]: x for x in D.checks(s)}
        self.assertEqual((c["dslog-nolog"]["level"], c["dslog-storage"]["level"]), ("warn", "warn"))
        self.assertEqual(c["dslog-storage"]["title"], "The roboRIO's storage is nearly full (8 MB free)")
        self.assertIn("USB stick", c["dslog-nolog"]["why"])

    def test_room_to_spare_or_nothing_said(self):
        roomy = self.summary([(1, "Info roboRIO: Disk Free 300 MB, Memory Free 30 MB.")])
        self.assertEqual(roomy["rio"]["disk_mb"], 300.0)
        self.assertFalse({"dslog-nolog", "dslog-storage"} & {x["id"] for x in D.checks(roomy)})
        self.assertIsNone(self.summary([])["rio"])
        stopped = self.summary([(1, "StatusLogger: Log storage device has less than 5 MB of free space remaining."
                                    " Logging has been stopped automatically due to low disk space.")])
        self.assertTrue(D.storage_low(stopped["rio"]), "REV's logger stopping is enough, without the disk's number")

    def test_the_words_are_the_robot_librarys_own(self):
        path = os.path.join(os.path.dirname(D.__file__), "..", "..", "common", "slothtune", "java", "frc", "lib",
                            "slothtune", "AkLogging.java")
        with open(path, encoding="utf-8") as fh:
            self.assertIn("no match log is kept", fh.read())


class JerkyTest(unittest.TestCase):
    """The two findings 'Jerky: lurches, hesitates, or stops and goes' reads (Stuart 12-14)."""

    def test_a_busy_can_bus(self):
        busy = {x["id"]: x["level"] for x in D.checks(D.summary(D.read_dslog(dslog_bytes([record("teleop", can=0.85) for _ in range(100)]))))}
        calm = {x["id"]: x["level"] for x in D.checks(D.summary(D.read_dslog(dslog_bytes([record("teleop", can=0.4) for _ in range(100)]))))}
        self.assertEqual((busy["dslog-can"], calm["dslog-can"]), ("warn", "ok"))

    def test_loop_overruns_count_the_message_not_its_trace(self):
        events = [(1, "Loop time of 0.02s overrun"), (1, "Loop time of 0.02s overrun"),
                  (1, "Warning at edu.wpi.first.wpilibj.IterativeRobotBase.printLoopOverrunMessage(IterativeRobotBase.java:436): Loop time of 0.02s overrun"),
                  (1, "\tdisabledPeriodic(): 0.0001s\trobotPeriodic(): 0.03s Loop time of 0.02s overrun"),
                  (2, "CommandScheduler loop overrun")]
        s = D.summary(D.read_dslog(dslog_bytes([record("teleop") for _ in range(50)])), D.read_dsevents(dsevents_bytes(events)))
        self.assertEqual(s["overruns"], 3)
        c = {x["id"]: x for x in D.checks(s)}
        self.assertEqual(c["dslog-overrun"]["level"], "warn")
        self.assertIn("3 times", c["dslog-overrun"]["title"])
        clean = {x["id"]: x["level"] for x in D.checks(D.summary(D.read_dslog(dslog_bytes([record("teleop") for _ in range(50)])), []))}
        self.assertEqual(clean["dslog-overrun"], "ok")

    def test_the_log_answers_jerky(self):
        from slothtune import station
        recs = [record("teleop", can=0.9) for _ in range(100)]
        s = D.summary(D.read_dslog(dslog_bytes(recs)), D.read_dsevents(dsevents_bytes([(1, "Loop time of 0.02s overrun")])))
        net = {"checks": station.checks({"checks": []}, 1745, ds_log=s)}
        r = diagnose.evaluate("jerky", [], [], net)
        said = {c["short"]: (c.get("suggest"), c.get("suggest_by"), c.get("auto_answer")) for c in r["checks"]}
        # A warning leaves the answer to the student (as packet loss does). Decision 466: it suggests
        # No and shows the warning; a clean log suggests yes.
        self.assertEqual((said["No loop overruns"], said["CAN bus under 70%"]), (("no", "net", None), ("no", "net", None)))
        shown = {c["short"]: c.get("evidence") for c in r["checks"]}
        self.assertTrue(shown["No loop overruns"] and shown["CAN bus under 70%"])
        s = D.summary(D.read_dslog(dslog_bytes([record("teleop") for _ in range(100)])), [])
        r = diagnose.evaluate("jerky", [], [], {"checks": station.checks({"checks": []}, 1745, ds_log=s)})
        said = {c["short"]: c.get("suggest_by") for c in r["checks"]}
        self.assertEqual((said["No loop overruns"], said["CAN bus under 70%"]), ("net", "net"))


class FilesTest(unittest.TestCase):
    def test_the_newest_session_that_reached_a_robot(self):
        with tempfile.TemporaryDirectory() as d:
            for name, recs in (("2026_10_16 09_00_00 Fri", session()), ("2026_10_17 10_05_33 Sat", [record() for _ in range(50)])):
                with open(os.path.join(d, name + ".dslog"), "wb") as fh:
                    fh.write(dslog_bytes(recs))
            s = D.latest_summary([d])
        self.assertEqual(s["name"], "2026_10_16 09_00_00 Fri", "Saturday's never heard the robot")

    def test_no_logs(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(D.latest_summary([d]))


class TroubleshootTest(unittest.TestCase):
    def test_the_log_answers_losing_communication(self):
        from slothtune import station
        net = {"checks": station.checks({"checks": []}, 1745, ds_log=SummaryTest().summary())}
        r = diagnose.evaluate("comms_drops", [], [], net)
        first = r["checks"][r["first_failing"]]
        self.assertTrue(first["q"].startswith("Are the radio's power"), first["q"])
        battery = [c for c in r["checks"] if c["q"].startswith("Does the battery")][0]
        self.assertEqual(battery.get("auto_answer"), "no")


class WhileEnabledTest(unittest.TestCase):
    """Decision 446: the battery, the CPU and the CAN bus over the enabled time, as histograms."""

    def summary(self, records):
        return D.summary(D.read_dslog(dslog_bytes(records)), [], "s1")

    def test_where_the_time_went(self):
        recs = ([record("disabled", volts=12.8, cpu=0.99, can=0.9) for _ in range(50)]
                + [record("teleop", volts=12.2, cpu=0.60, can=0.30) for _ in range(60)]
                + [record("teleop", volts=10.5, cpu=0.90, can=0.65) for _ in range(30)]
                + [record("auto", volts=7.5, cpu=0.96, can=0.85) for _ in range(10)])
        w = self.summary(recs)["while_enabled"]
        self.assertEqual(w["seconds"], 2.0, "100 records of 20 ms: disabled time is left out")
        self.assertEqual(dict(map(tuple, w["volts"]["bands"])),
                         {"12 V or more": 60.0, "11 to 12 V": 0.0, "10 to 11 V": 30.0, "9 to 10 V": 0.0, "8 to 9 V": 0.0,
                          "under 8 V": 10.0})
        self.assertEqual([p for _, p in w["cpu"]["bands"]], [10.0, 30.0, 0.0, 60.0, 0.0])
        self.assertEqual([p for _, p in w["can"]["bands"]], [10.0, 30.0, 0.0, 60.0])
        self.assertAlmostEqual(w["volts"]["typical"], 12.2, places=1)
        words = D.enabled_words(w)
        self.assertIn("The battery: 12 V or more for 60%, 10 to 11 V for 30%, under 8 V for 10% of the time (typically 12.2 V).", words)
        self.assertNotIn("11 to 12 V", words, "an empty band is not said")
        self.assertIn("CAN use:", words)

    def test_never_enabled_has_none_and_no_check(self):
        s = self.summary([record("disabled") for _ in range(50)])
        self.assertIsNone(s["while_enabled"])
        self.assertEqual(D.enabled_words(None), "")
        self.assertNotIn("dslog-enabled", [c["id"] for c in D.checks(s)])

    def test_it_is_one_more_line_of_the_link_check(self):
        s = self.summary([record("teleop") for _ in range(6000)])
        row = next(c for c in D.checks(s) if c["id"] == "dslog-enabled")
        self.assertEqual((row["level"], row["title"]), ("info", "While enabled (120 s, 2.0 min): where the time went"))
        self.assertIn("The roboRIO's CPU:", row["why"])


if __name__ == "__main__":
    unittest.main()
