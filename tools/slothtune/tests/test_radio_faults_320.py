"""Decisions 320 and 321 (from DogLog): the robot logs its radio's answers and counts its own alerts;
After the match reads them. Logs written as the robot library writes them (RadioStatus, FaultLog):
Radio/Connected only when it changes, each fault's count when it goes up, Seen and Active as lists."""

import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import diagnose, logsummary as L, postmatch as PM, station, watch

END = 100.0
DT = 0.25
POLL = 5.81
F = "/RealOutputs/SlothTune/Faults/"


def write_match(path, i, radio=True, faults=True, end_enabled=False, simulated=False):
    """Match i (0 to 2), 100 s. The radio: answers all through match 0; silent 20-80 s in match 1 (a
    reboot) with the robot code running on; in match 2, one missed answer at 30 s, silent 50-64 s, and
    the log stops while enabled. Faults: frontleft drive drops once, twice, three times; the CAN bus
    shuts down in match 2 only, still up at the end."""
    from slothtune.tests.aklogs import AkLog

    log = AkLog(path, simulated=simulated)
    drops = [[5.0], [5.0, 30.0], [5.0, 30.0, 60.0]][i]
    busoff = [70.0] if i == 2 else []
    t, poll = 0.0, 3.0
    while t <= END + 1e-9:
        on = (0.5 <= t <= END - 0.5) or (end_enabled and t >= 0.5)
        log.put("/DriverStation/Enabled", "boolean", on, t)
        log.put("/DriverStation/Autonomous", "boolean", 0.5 <= t < 15.0, t)
        log.put("/SystemStats/BatteryVoltage", "double", 12.3, t)
        if radio and t >= poll:
            poll += POLL
            silent = (i == 1 and 20.0 <= t < 80.0) or (i == 2 and (30.0 <= t < 30.0 + POLL - 0.1 or 50.0 <= t < 64.0))
            log.put("/RealOutputs/Radio/Connected", "boolean", not silent, t)
            log.put("/RealOutputs/Radio/Status", "string", "" if silent else '{"status": "ok"}', t)
        if faults:
            n = sum(1 for x in drops if x <= t)
            if n:
                log.put(F + "Counts/frontleft drive/drops", "int64", n, t)
            if any(x <= t for x in busoff):
                log.put(F + "Counts/can/busoff", "int64", 1, t)
            seen = (["frontleft drive/drops"] if n else []) + (["can/busoff"] if any(x <= t for x in busoff) else [])
            log.put(F + "Seen", "string[]", seen, t)
            log.put(F + "Active", "string[]", seen, t)
        t += DT
    log.put("/DriverStation/MatchType", "int64", 2, END)
    log.put("/DriverStation/MatchNumber", "int64", 20 + i, END)
    log.put("/DriverStation/FMSAttached", "boolean", True, END)
    log.close()


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class RadioAndFaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.paths = []
        for i in range(3):
            p = os.path.join(cls.tmp.name, f"akit_r{i}.wpilog")
            write_match(p, i, end_enabled=i == 2)
            os.utime(p, (1_700_000_000 + 600 * i,) * 2)
            cls.paths.append(p)
        cls.cache = os.path.join(cls.tmp.name, "reads")
        cls.rep = PM.report(cls.paths, None, ds_sessions=[], cache=cls.cache)
        cls.by = {x["key"]: x for x in cls.rep["issues"]}
        cls.faults = {x["key"]: x for x in cls.rep["faults"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def events(self, i, kind):
        s = L.summarize(L.read(self.paths[i]))
        return [e for e in s["events"] if e["kind"] == kind]

    # ------------------------------------------------------------------ decision 320: the radio
    def test_a_minute_silent_while_the_log_runs_is_the_radio_rebooting(self):
        ev = self.events(1, "radio_lost")
        self.assertEqual(len(ev), 1, ev)
        self.assertEqual(ev[0]["level"], "error")
        self.assertGreater(ev[0]["value"], 55)
        self.assertIn("the radio lost power or rebooted, not the roboRIO", ev[0]["text"])

    def test_a_short_silence_is_the_cable_and_one_missed_answer_is_nothing(self):
        ev = self.events(2, "radio_lost")
        self.assertEqual(len(ev), 1, "the single missed answer at 30 s is not evidence")
        self.assertEqual(ev[0]["level"], "warn")
        self.assertIn("too short for a radio restart", ev[0]["text"])
        gaps = L.radio_gaps(L.read(self.paths[2]))
        self.assertEqual(len(gaps), 2, gaps)

    def test_a_radio_answering_all_match_is_clean(self):
        self.assertEqual(self.events(0, "radio_lost"), [])
        self.assertEqual(self.events(0, "log_cut"), [])

    def test_a_log_that_stops_while_enabled_is_the_roborio(self):
        ev = self.events(2, "log_cut")
        self.assertEqual(len(ev), 1)
        self.assertIn("the roboRIO lost power or rebooted", ev[0]["text"])
        self.assertIn("the radio didn't go first", ev[0]["text"])

    def test_after_the_match_follows_them_and_links_troubleshoot(self):
        r = self.by["radio_lost:"]
        self.assertEqual(r["counts"], [0, 1, 1])
        self.assertEqual(r["symptom"], "comms_drops")
        self.assertEqual(r["level"], "bad")
        self.assertIn("longest", r["worst"])
        c = self.by["log_cut:"]
        self.assertEqual((c["counts"], c["trend"], c["symptom"]), ([0, 0, 1], "new", "cuts_out"))

    def test_troubleshoot_reads_the_newest_log_as_evidence(self):
        last = PM.read_match(self.paths[2], None, self.cache)
        checks = {c["id"]: c for c in PM.log_checks(last)}
        self.assertEqual(checks["robotlog-radio"]["level"], "fail")
        self.assertEqual(checks["robotlog-restart"]["level"], "fail")
        self.assertTrue(all(c["group"] == station.ROBOTLOG for c in checks.values()))
        self.assertIn(station.ROBOTLOG, station.ORDER)
        r = diagnose.evaluate("hit_wall", [], [], {"checks": list(checks.values())})
        first = r["checks"][r["first_failing"]]
        self.assertTrue(first["q"].startswith("Robot off, are the roboRIO's and the radio's"), first["q"])
        self.assertIn(checks["robotlog-restart"]["title"], first["evidence"])
        r = diagnose.evaluate("comms_drops", [], [], {"checks": list(checks.values())})
        self.assertIn(checks["robotlog-radio"]["title"], r["checks"][r["first_failing"]]["evidence"])
        good = {c["id"]: c["level"] for c in PM.log_checks(PM.read_match(self.paths[0], None, self.cache))}
        self.assertEqual(good, {"robotlog-radio": "ok", "robotlog-restart": "ok"})

    def test_the_live_watch_says_when_the_roborio_cant_reach_its_radio(self):
        r = watch.suggestions([], [], [], radio={"connected": False, "status": ""})
        self.assertEqual(r["items"][0]["title"], "The roboRIO can't reach its radio")
        self.assertIn("comms_drops", [p["id"] for p in r["items"][0]["problems"]])
        self.assertEqual(watch.suggestions([], [], [], radio={"connected": True, "status": "{}"})["items"], [])
        self.assertEqual(watch.suggestions([], [], [], radio=None)["items"], [])

    # ------------------------------------------------------------------ decision 321: the alerts, counted
    def test_each_fault_when_it_began_how_often_and_its_trend(self):
        d = self.faults["frontleft drive/drops"]
        self.assertEqual(d["counts"], [1, 2, 3])
        self.assertEqual(d["trend"], "worse")
        self.assertEqual(d["title"], "frontleft drive dropped off the CAN bus")
        self.assertEqual(len(d["when"][1]), 2)
        self.assertTrue(d["when"][1][1].startswith("teleop +15"), d["when"][1])
        b = self.faults["can/busoff"]
        self.assertEqual((b["counts"], b["trend"], b["level"]), ([0, 0, 1], "new", "bad"))
        self.assertEqual(b["on_at_end"], [False, False, True])
        self.assertLess(list(self.faults).index("can/busoff"), list(self.faults).index("frontleft drive/drops"),
                        "red lines first")
        self.assertTrue(self.rep["faults_logged"])

    def test_alert_keys_in_words(self):
        self.assertEqual(PM.fault_title("module/frontright/gone")[1], "bad")
        self.assertIn("frontright module", PM.fault_title("module/frontright/gone")[0])
        self.assertEqual(PM.fault_title("cut//now")[1], "bad")
        self.assertIn("comes and goes", PM.fault_title("cut/Drive/drops/frontleft drive")[0])
        self.assertIn("swerve", PM.fault_title("watch/frontleft/SteerOff")[0] + " swerve")
        self.assertTrue(PM.fault_title("watch/modules/SteerOff")[0].startswith("Several modules at once"))
        self.assertEqual(PM.fault_title("protection")[1], "bad")


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class OlderAndSimulatedLogs(unittest.TestCase):
    def test_a_log_without_them_says_so_and_finds_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "old.wpilog")
            write_match(p, 1, radio=False, faults=False)
            rep = PM.report([p], None, ds_sessions=[], cache=os.path.join(tmp, "reads"))
            self.assertFalse(rep["faults_logged"])
            self.assertEqual(rep["faults"], [])
            self.assertTrue(any("own radio checks (its Sloth Tune library is too old)" in c for c in rep["cant_see"]), rep["cant_see"])
            self.assertEqual(PM.log_checks(PM.read_match(p, None, os.path.join(tmp, "reads")))[0]["id"], "robotlog-restart")

    def test_the_simulator_never_reads_as_a_roborio_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "sim.wpilog")
            write_match(p, 2, end_enabled=True, simulated=True)
            s = L.summarize(L.read(p))
            self.assertEqual([e for e in s["events"] if e["kind"] == "log_cut"], [])
            self.assertEqual(PM.log_checks(PM.read_match(p, None, os.path.join(tmp, "reads"))), [])


if __name__ == "__main__":
    unittest.main()
