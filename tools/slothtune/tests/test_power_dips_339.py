"""Decision 339: brownouts and near misses in After the match, each with its cause, per match and per
battery; on match logs with the trouble planted in them."""

import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import battery as B, postmatch as PM

DRIVES = ["frontleft drive", "frontright drive", "backleft drive", "backright drive"]
MOTORS = DRIVES + ["intake"]
END = 22.0


def write_match(path, i):
    """Battery 7 in matches 0 and 2, battery 3 in 1 and 3 (clean). In battery 7's matches: a near miss
    at 6 s with the drive accelerating (7.5 V), a near miss at 12 s with the intake stalled (7.8 V), a
    brownout at 15 s with the drive stalled pushing (3 drive SPARKs warning in it), the intake's SPARK
    warning by itself at 18 s; in match 2 also every SPARK warning at once at 19.5 s with no dip logged."""
    from slothtune.tests.aklogs import AkLog

    log = AkLog(path)
    tired = i in (0, 2)
    t = 0.0
    warned = {m: 0 for m in MOTORS}
    log.put("/RealOutputs/SlothTune/Battery", "string", "7" if tired else "3", 0.2)
    while t < END:
        on = 0.5 <= t <= END - 0.5
        log.put("/DriverStation/Enabled", "boolean", on, t)
        log.put("/DriverStation/Autonomous", "boolean", 0.5 <= t < 3.0, t)
        rpm, amps = (3000.0, 10.0) if on else (0.0, 0.0)
        irpm, iamps = (2000.0, 5.0) if on else (0.0, 0.0)
        volts, brown = 12.3, False
        if tired:
            if 4.0 <= t < 5.9:
                rpm, amps = 0.0, 0.0
            elif 5.9 <= t < 6.4:
                rpm, amps = 8000.0 * (t - 5.9), 60.0
            if 6.0 <= t < 6.1:
                volts = 7.5
            if 12.0 <= t < 12.3:
                irpm, iamps = 0.0, 60.0
            if 12.05 <= t < 12.15:
                volts = 7.8
            if 14.6 <= t < 15.4:
                rpm, amps = 100.0, 70.0
            if 15.0 <= t < 15.2:
                volts, brown = 6.5, True
            if 15.04 <= t and t - 0.02 < 15.06:
                for m in DRIVES[:3]:
                    warned[m] = 1
            if t >= 18.0:
                warned["intake"] = 1
            if i == 2 and t >= 19.5:
                warned = {m: 2 if m != "intake" else 3 for m in MOTORS}
        log.put("/SystemStats/BrownedOut", "boolean", brown, t)
        log.put("/SystemStats/BatteryVoltage", "double", volts, t)
        log.put("/PowerDistribution/Voltage", "double", volts, t)
        log.put("/PowerDistribution/TotalCurrent", "double", 4 * amps + iamps + 3.0, t)
        for m in DRIVES:
            p = f"/RealOutputs/Motors/{m}/"
            log.put(p + "Rpm", "double", rpm, t)
            log.put(p + "Amps", "double", amps, t)
            log.put(p + "AppliedVolts", "double", 10.0 if on else 0.0, t)
            log.put(p + "Present", "boolean", True, t)
            log.put(p + "Brownouts", "int64", warned[m], t)
        p = "/RealOutputs/Motors/intake/"
        log.put(p + "Rpm", "double", irpm, t)
        log.put(p + "Amps", "double", iamps, t)
        log.put(p + "AppliedVolts", "double", 8.0 if on else 0.0, t)
        log.put(p + "Present", "boolean", True, t)
        log.put(p + "Brownouts", "int64", warned["intake"], t)
        t += 0.02
    log.put("/DriverStation/MatchType", "int64", 2, END)
    log.put("/DriverStation/MatchNumber", "int64", 20 + i, END)
    log.put("/DriverStation/FMSAttached", "boolean", True, END)
    log.close()


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class NearMisses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.paths = []
        for i in range(4):
            p = os.path.join(cls.tmp.name, f"akit_power{i}.wpilog")
            write_match(p, i)
            os.utime(p, (1_700_000_000 + 600 * i,) * 2)
            cls.paths.append(p)
        cls.rep = PM.report(cls.paths, None, ds_sessions=[], cache=os.path.join(cls.tmp.name, "reads"))
        cls.by = {x["key"]: x for x in cls.rep["issues"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def items(self, key, match):
        ev = next(e for e in self.by[key]["evidence"] if e["match"] == match)
        return [it["text"] for it in ev["items"]]

    def test_the_threshold_is_one_constant_and_is_shown(self):
        self.assertEqual(B.NEAR_MISS_V, 8.0)
        x = self.by["near_miss:"]
        self.assertIn("under 8.0 V", x["title"])
        self.assertIn("8.0 V", x["what"])

    def test_near_misses_per_match_with_their_trend(self):
        x = self.by["near_miss:"]
        self.assertEqual(x["counts"], [2, 0, 3, 0], "the drive and the intake in both; every SPARK at once in Qual 22")
        self.assertEqual(x["trend"], "again")
        self.assertEqual(x["worst"], "lowest 7.5 V")
        rows = {r["key"]: r for r in self.rep["trends"]}
        self.assertEqual(rows["near_misses"]["values"], [2, 0, 3, 0])

    def test_each_near_miss_says_when_how_low_how_long_and_why(self):
        texts = self.items("near_miss:", "Qual 20")
        accel = next(s for s in texts if "7.5 V" in s)
        self.assertIn("teleop +", accel)
        self.assertIn("for 0.10 s", accel)
        self.assertIn("the drive accelerating hard: 4 drive motors pulling 240 A", accel)
        self.assertIn("Battery 7", accel)
        self.assertIn("A in all", accel)
        stall = next(s for s in texts if "7.8 V" in s)
        self.assertIn("intake stalled: 60 A but not turning", stall)

    def test_most_sparks_warning_at_once_is_a_near_miss_without_a_logged_dip(self):
        texts = self.items("near_miss:", "Qual 22")
        self.assertTrue(any("SPARKs warned of low voltage at once" in s for s in texts), texts)

    def test_a_brownout_carries_its_cause_and_the_sparks_that_warned(self):
        x = self.by["brownout:"]
        self.assertEqual(x["counts"], [1, 0, 1, 0])
        text = self.items("brownout:", "Qual 20")[0]
        self.assertIn("the drive stalled, pushing", text)
        self.assertIn("SPARKs that warned of low voltage: backleft drive, frontleft drive, frontright drive", text)
        self.assertNotIn("low_supply:frontleft drive", self.by, "a warning inside a dip is the dip's evidence")

    def test_a_spark_warning_by_itself_is_its_own_wiring(self):
        x = self.by["low_supply:intake"]
        self.assertIn("intake", x["title"])
        self.assertEqual(x["counts"], [1, 0, 1, 0])
        self.assertIn("Powerpole", x["causes"][0]["cause"])

    def test_per_battery_tally_and_the_tired_one(self):
        tally = next(e for e in self.by["near_miss:"]["evidence"] if e["match"] == "By battery")
        lines = [it["text"] for it in tally["items"]]
        self.assertTrue(any(s.startswith("Battery 3: 0 brownouts and 0 near misses in 2 matches") for s in lines), lines)
        self.assertTrue(any(s.startswith("Battery 7: 2 brownouts and 5 near misses in 2 matches (3.5 a match)") for s in lines), lines)
        t = self.by["tired_battery:7"]
        self.assertIn("Battery 7 sags more than the others", t["title"])
        self.assertEqual(t["counts"], [3, 0, 4, 0])
        self.assertNotIn("tired_battery:3", self.by)

    def test_fixes_common_first_battery_then_the_power_path_then_the_drive(self):
        causes = self.by["near_miss:"]["causes"]
        order = {"common": 0, "less common": 1, "rare": 2}
        self.assertEqual([order[c["likely"]] for c in causes], sorted(order[c["likely"]] for c in causes))
        self.assertIn("battery", causes[0]["cause"])
        self.assertIn("SB50", causes[1]["cause"])
        self.assertIn("drive", causes[2]["cause"])
        mech = next(c for c in causes if "mechanism" in c["cause"])
        self.assertEqual(mech["likely"], "common", "the intake stalled in these logs")
        self.assertTrue(mech["check"].startswith("Seen in these logs."))

    def test_a_clean_set_says_near_brownouts_were_checked(self):
        clean = PM.report([self.paths[1], self.paths[3]], None, ds_sessions=[],
                          cache=os.path.join(self.tmp.name, "reads"))
        self.assertTrue(any(c.startswith("Near brownouts (dips under 8.0 V): none in 2 matches") for c in clean["clean"]),
                        clean["clean"])
        self.assertFalse([x for x in clean["issues"] if x["kind"] in ("near_miss", "brownout", "tired_battery")])


class Fresh(unittest.TestCase):
    """Decision 340: the laptop's words for the robot's fresh-battery verdict."""

    def test_full_charge_line(self):
        self.assertEqual(B.REST_FULL_V, 12.8)
        self.assertEqual(B.FRESH_USE_S, 60.0)

    def test_the_robots_verdict(self):
        self.assertTrue(B.fresh_verdict("7", 12.86, "fresh")["ok"])
        bad = B.fresh_verdict("7", 12.62, "in a match since charged")
        self.assertFalse(bad["ok"])
        self.assertIn("NOT FRESH: in a match since charged", bad["text"])
        self.assertIsNone(B.fresh_verdict("7", float("nan"), "")["ok"], "not read yet")
        self.assertIsNone(B.fresh_verdict("", 12.9, "fresh")["ok"], "no battery picked")

    def test_older_robot_code_judges_the_voltage_only(self):
        self.assertFalse(B.fresh_verdict("7", 12.7, None)["ok"])
        old = B.fresh_verdict("7", 12.9, None)
        self.assertIsNone(old["ok"], "charged, but whether it was used since is unknown")
        self.assertIn("deploy the current robot library", old["text"])

    def test_the_robots_lines_match_the_laptops(self):
        here = os.path.dirname(os.path.abspath(__file__))
        java = os.path.join(here, "..", "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune", "BatteryPicker.java")
        with open(java, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn(f"CHARGED_V = {B.REST_FULL_V};", src)
        self.assertIn(f"CHARGE_IT_V = {B.REST_LOW_V};", src)
        self.assertIn(f"USED_S = {B.FRESH_USE_S};", src)


if __name__ == "__main__":
    unittest.main()
