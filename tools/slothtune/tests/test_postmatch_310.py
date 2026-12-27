"""Decision 310: After the match - the robot's last matches, read for what needs fixing, on logs with
known trouble planted in them; and the pull from the robot, against a stand-in for its SFTP."""

import os
import tempfile
import types
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import logsummary as L, postmatch as PM

DRIVES = ["frontleft drive", "frontright drive", "backleft drive", "backright drive"]
MAP = {"buses": [{"name": "roboRIO CAN", "chain": ["roboRIO"] + DRIVES + ["PDH"]}],
       "pdhPorts": {"frontleft drive": 0, "frontright drive": 1, "backleft drive": 2, "backright drive": 3,
                    "intake": 5}}
BROWNOUTS = [0, 0, 1, 2, 3]       # getting worse
END = 20.0
HIT_T = 11.75


def write_match(path, i):
    """Match i (0 to 4), 20 s: backright drive reboots in every one; frontleft drive drops off CAN in
    the last one only, 0.25 s after a hard hit; PDH port 5's breaker trips in the first one only;
    brownouts as BROWNOUTS; the intake jams in the last two."""
    from slothtune.tests.aklogs import AkLog

    log = AkLog(path)
    browns = [4.0 + 3.0 * k for k in range(BROWNOUTS[i])]
    t = 0.0
    while t < END:
        log.put("/DriverStation/Enabled", "boolean", 0.5 <= t <= END - 0.5, t)
        log.put("/DriverStation/Autonomous", "boolean", 0.5 <= t < 5.0, t)
        b = any(x <= t <= x + 0.2 for x in browns)
        log.put("/SystemStats/BrownedOut", "boolean", b, t)
        log.put("/SystemStats/BatteryVoltage", "double", (6.6 - 0.1 * i) if b else 12.3, t)
        log.put("/PowerDistribution/Faults", "int64", (1 << 5) if i == 0 and 8.0 <= t <= 8.5 else 0, t)
        on = 0.5 <= t <= END - 0.5
        speed = 3.0 if on else 0.0
        if i == 4 and HIT_T <= t < HIT_T + 0.4:
            speed = 0.3          # stopped by a wall; the driver still asks
        log.states(L.SETPOINTS, [(3.0 if on else 0.0, 0.0)] * 4, t)
        log.states(L.MEASURED, [(speed + 0.001 * (round(t / 0.05) % 3), 0.0)] * 4, t)
        jam = i >= 3 and 15.0 <= t <= 15.6
        p = "/RealOutputs/Motors/intake/"
        log.put(p + "Rpm", "double", 0.0 if jam else 3000.0, t)
        log.put(p + "AppliedVolts", "double", 8.0 if jam else 6.0, t)
        log.put(p + "Amps", "double", 35.0 if jam else 5.0, t)
        for m in DRIVES:
            p = f"/RealOutputs/Motors/{m}/"
            gone = m == "frontleft drive" and i == 4 and 12.0 <= t <= 12.4
            log.put(p + "Present", "boolean", not gone, t)
            log.put(p + "Resets", "int64", 1 if m == "backright drive" and t >= 10.0 else 0, t)
        t += 0.05
    log.put("/DriverStation/MatchType", "int64", 2, END)
    log.put("/DriverStation/MatchNumber", "int64", 10 + i, END)
    log.put("/DriverStation/FMSAttached", "boolean", True, END)
    log.close()


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class AcrossMatches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.paths = []
        for i in range(5):
            p = os.path.join(cls.tmp.name, f"akit_match{i}.wpilog")
            write_match(p, i)
            os.utime(p, (1_700_000_000 + 600 * i,) * 2)
            cls.paths.append(p)
        cls.cache = os.path.join(cls.tmp.name, "reads")
        cls.rep = PM.report(list(reversed(cls.paths)), MAP, ds_sessions=[], cache=cls.cache)
        cls.by = {x["key"]: x for x in cls.rep["issues"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_matches_in_the_order_they_ran_with_their_names(self):
        self.assertEqual([m["label"] for m in self.rep["matches"]], [f"Qual {10 + i}" for i in range(5)])

    def test_brownouts_are_getting_worse(self):
        b = self.by["brownout:"]
        self.assertEqual(b["counts"], BROWNOUTS)
        self.assertEqual(b["trend"], "worse")
        self.assertEqual(b["level"], "bad")
        self.assertIn("lowest 6.2 V", b["worst"])

    def test_a_reboot_in_every_match_says_where_to_look(self):
        r = self.by["reboot:backright drive"]
        self.assertEqual(r["trend"], "every")
        self.assertEqual(r["counts"], [1, 1, 1, 1, 1])
        self.assertTrue(any("PDH port 3" in w for w in r["where"]), r["where"])

    def test_a_dropout_only_in_the_last_match_is_new_with_its_plug(self):
        d = self.by["dropout:frontleft drive"]
        self.assertEqual(d["trend"], "new")
        # Decision 494: alone, with the three the map puts past it still heard, it is not the cable before it.
        self.assertTrue(d["where"][0].startswith("frontleft drive's own CAN plugs, or its power."), d["where"])

    def test_a_breaker_only_in_the_first_match_is_gone(self):
        k = self.by["breaker:port 5"]
        self.assertEqual(k["trend"], "gone")
        self.assertIn("intake", k["title"])

    def test_each_issue_has_evidence_from_a_named_file_and_causes_common_first(self):
        order = {"common": 0, "less common": 1, "rare": 2}
        for x in self.rep["issues"]:
            self.assertTrue(x["evidence"], x["key"])
            for ev in x["evidence"]:
                for it in ev["items"]:
                    self.assertTrue(it["source"], x["key"])
            ranks = [order[c["likely"]] for c in x["causes"]]
            self.assertEqual(ranks, sorted(ranks), x["key"])
            self.assertTrue(x["causes"], x["key"])

    def test_newest_evidence_first(self):
        b = self.by["brownout:"]
        self.assertEqual([e["match"] for e in b["evidence"]], ["Qual 14", "Qual 13", "Qual 12"])
        self.assertTrue(all(it["source"].startswith("match log akit_match") for e in b["evidence"] for it in e["items"]))

    def test_worse_and_new_come_before_gone(self):
        keys = [x["key"] for x in self.rep["issues"]]
        self.assertLess(keys.index("brownout:"), keys.index("breaker:port 5"))
        self.assertLess(keys.index("dropout:frontleft drive"), keys.index("breaker:port 5"))

    def test_what_was_clean_and_what_it_cant_see(self):
        # Decision 391: these logs have no CAN counters, so the bus isn't called clean.
        self.assertFalse(any(c.startswith("The CAN bus shutting down") for c in self.rep["clean"]))
        self.assertTrue(any(c.startswith("The CAN bus shutting down: these") for c in self.rep["cant_see"]))
        self.assertTrue(any("Driver Station log" in c for c in self.rep["cant_see"]))
        self.assertTrue(any("eyes and hands" in c for c in self.rep["cant_see"]))

    def test_in_the_shop_the_same_issues_say_log(self):
        shop = PM.report(self.paths, MAP, ds_sessions=[], cache=self.cache, noun="log")
        self.assertEqual([x["key"] for x in shop["issues"]], [x["key"] for x in self.rep["issues"]])
        self.assertTrue(all("match" not in x["trend_text"] for x in shop["issues"]))
        self.assertTrue(any(c.endswith("none in 5 logs") for c in shop["clean"]))
        self.assertTrue(any("Look and touch" in c for c in shop["cant_see"]))

    def test_a_match_is_read_once(self):
        kept = len(os.listdir(self.cache))
        self.assertEqual(kept, 5)
        again = PM.report(self.paths, MAP, ds_sessions=[], cache=self.cache)
        self.assertEqual([x["key"] for x in again["issues"]], [x["key"] for x in self.rep["issues"]])


    def test_a_hard_hit_then_a_dropout_is_possible_damage_at_that_part(self):
        hits = [a for a in self.rep["acute"] if a["kind"] == "hit"]
        self.assertEqual([a["match"] for a in hits], ["Qual 14"])
        self.assertTrue(hits[0]["suspect"])
        self.assertIn("frontleft drive", hits[0]["parts"])
        self.assertGreater(hits[0]["drop_fts"], 7)
        d = self.by["damage:frontleft drive"]
        self.assertEqual(d["level"], "bad")
        self.assertEqual(d["trend"], "new")
        self.assertIn("Off the CAN bus", d["evidence"][0]["items"][0]["text"])

    def test_the_intake_jams_in_the_last_two_matches(self):
        jams = [a for a in self.rep["acute"] if a["kind"] == "jam"]
        self.assertEqual([a["match"] for a in jams], ["Qual 14", "Qual 13"])
        self.assertIn("35 A", jams[0]["text"])
        self.assertEqual(self.by["jam:intake"]["counts"], [0, 0, 0, 1, 1])

    def test_numbers_followed_match_by_match(self):
        rows = {r["key"]: r for r in self.rep["trends"]}
        self.assertEqual(rows["battery_min"]["dir"], "worse")
        self.assertAlmostEqual(rows["battery_min"]["values"][-1], 6.2, places=1)
        self.assertEqual(rows["hits"]["values"], [0, 0, 0, 0, 1])
        self.assertIsNone(rows["hits"]["dir"])
        self.assertEqual(rows["jams"]["dir"], "worse")


class Trend(unittest.TestCase):
    def test_words(self):
        self.assertEqual(PM.trend([0, 0, 0, 0, 2])[0], "new")
        self.assertEqual(PM.trend([1, 1, 1, 1, 1])[0], "every")
        self.assertEqual(PM.trend([1, 0, 1, 3, 4])[0], "worse")
        self.assertEqual(PM.trend([2, 1, 0, 0, 0])[0], "gone")
        self.assertEqual(PM.trend([0, 1, 0, 0, 0])[0], "gone")
        self.assertEqual(PM.trend([0, 1, 0])[0], "once")
        self.assertEqual(PM.trend([1, 0, 1])[0], "again")
        self.assertEqual(PM.trend([0, 0, 0])[0], None)
        self.assertEqual(PM.trend([4, 3, 1, 1, 1])[0], "better")

    def test_a_number_against_the_matches_before_it(self):
        self.assertEqual(PM.direction([20, 21, 19, 30], "higher", 5, 0.25), "worse")
        self.assertEqual(PM.direction([30, 29, 31, 20], "higher", 5, 0.25), "better")
        self.assertEqual(PM.direction([20, 21, 19, 22], "higher", 5, 0.25), "steady")
        self.assertEqual(PM.direction([12.1, 12.0, 11.2], "lower", 0.3, 0), "worse")
        self.assertIsNone(PM.direction([1, 2], "higher", 0, 0))

    def test_one_match_alone(self):
        self.assertEqual(PM.trend([3])[0], "once")

    def test_in_the_shop_it_says_log(self):
        # Troubleshoot's From the logs (decision 310b) reads the same logs, worded for the shop.
        self.assertEqual(PM.trend([1, 1, 1])[1], "Every match: 1, 1, 1 (oldest first).")
        self.assertEqual(PM.trend([1, 1, 1], "log")[1], "Every log: 1, 1, 1 (oldest first).")
        self.assertEqual(PM.trend([0, 0, 2], "log")[1], "New: only in the last log, not in the 2 before it.")
        self.assertEqual(PM.trend([0, 1, 0], "log")[1], "Once, in 1 of 3 logs.")
        self.assertIn("In 2 of 3 logs", PM.trend([1, 0, 1], "log")[1])


class Pull(unittest.TestCase):
    def fake(self, files):
        got = []

        class Sftp:
            def listdir_attr(self, d):
                if d not in files:
                    raise IOError(2, "no such folder")
                return [types.SimpleNamespace(filename=n, st_size=len(b), st_mtime=mt) for n, (b, mt) in files[d].items()]

            def get(self, remote, local, callback=None):
                d, _, n = remote.rpartition("/")
                data = files[d][n][0]
                with open(local, "wb") as fh:
                    fh.write(data)
                got.append(n)
                if callback:
                    callback(len(data), len(data))

            def close(self):
                pass

        ssh = types.SimpleNamespace(close=lambda: None)
        return (lambda host: (ssh, Sftp())), got

    def test_copies_the_newest_it_lacks_with_the_robots_times(self):
        files = {"/U/logs": {"akit_a.wpilog": (b"a" * 10, 1000), "akit_b.wpilog": (b"b" * 20, 3000),
                             "notes.txt": (b"x", 4000)},
                 "/home/lvuser/logs": {"akit_c.wpilog": (b"c" * 5, 2000)}}
        opener, got = self.fake(files)
        seen = []
        with tempfile.TemporaryDirectory() as dest:
            r = PM.pull("172.22.11.2", dest, newest=2, opener=opener, progress=lambda n, d, t: seen.append(n))
            self.assertEqual([p["name"] for p in r["pulled"]], ["akit_b.wpilog", "akit_c.wpilog"])
            self.assertTrue(r["pulled"][0]["growing"])
            self.assertEqual(int(os.path.getmtime(os.path.join(dest, "akit_b.wpilog"))), 3000)
            self.assertFalse([f for f in os.listdir(dest) if f.endswith(".part")])
            self.assertEqual(seen, ["akit_b.wpilog", "akit_c.wpilog"])
            again = PM.pull("172.22.11.2", dest, newest=2, opener=opener)
            self.assertEqual(again["pulled"], [])
            self.assertEqual(sorted(again["kept"]), ["akit_b.wpilog", "akit_c.wpilog"])
            self.assertEqual(got, ["akit_b.wpilog", "akit_c.wpilog"])

    def test_a_robot_with_no_logs_says_where_it_looked(self):
        opener, _ = self.fake({})
        with tempfile.TemporaryDirectory() as dest:
            r = PM.pull("10.17.45.2", dest, opener=opener)
        self.assertTrue(r["ok"])
        self.assertIn("/U/logs", r["message"])


if __name__ == "__main__":
    unittest.main()
