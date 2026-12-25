"""Decision 419: the season view of After the match - every match kept for this robot, by day, from
its kept reads: a fault that comes back every sixth match reads as coming back, a number that slides a
little each match is said, and a log that already has a read is never read again."""

import os
import tempfile
import time
import unittest
from unittest import mock

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import logsummary as L, postmatch as PM, season as SE, server

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
T0 = time.mktime((2026, 12, 3, 9, 0, 0, 0, 0, -1))      # the season's first morning, local time
DAY = 86400
BROWN = {"t": 30.0, "when": "teleop, 15 s in", "level": "error", "text": "Brownout for 0.20 s (battery down to 6.5 V).",
         "kind": "brownout", "value": 6.5, "where": {}}
REBOOT = {"t": 40.0, "when": "teleop, 25 s in", "level": "error", "text": "backright drive lost power and rebooted.",
          "kind": "reboot", "value": None, "where": {"devices": ["backright drive"]}}


def match(i, day=0, events=(), measures=None, event=None, enabled=130.0, sim=False, looked=None):
    """A match's kept read, as much of it as the season uses: match i of the season, on its day."""
    return {"name": f"akit_{i:02d}.wpilog", "label": f"Qual {i + 1}", "mtime": T0 + day * DAY + i * 600,
            "info": {"EventName": event} if event else {}, "fms": True, "duration_s": 150.0, "simulated": sim,
            "battery": None, "battery_fit": None, "battery_min": (measures or {}).get("battery_min"), "loop_overruns": 0,
            "enabled_s": enabled, "looked": looked or {}, "events": [dict(e) for e in events], "acute": [], "power": [],
            "measures": measures or {}}


def season(marks, days=None, **kw):
    """Matches with a brownout wherever ``marks`` is true, all on one day unless ``days`` says each one's."""
    return [match(i, (days or [0] * len(marks))[i], [BROWN] * int(m), **kw) for i, m in enumerate(marks)]


def row(rep, key):
    return next(x for x in rep["issues"] if x["key"] == key)


class ChronicOrNew(unittest.TestCase):
    def test_a_fault_every_sixth_match_reads_as_coming_back_not_gone(self):
        marks = [i % 6 == 0 for i in range(18)]           # matches 1, 7 and 13 of 18
        self.assertEqual(PM.trend([int(m) for m in marks])[0], "gone", "what the rule for a few matches says")
        x = row(SE.build(season(marks)), "brownout:")
        self.assertEqual((x["trend"], x["class"]), ("again", "chronic"))
        self.assertEqual((x["seen"], x["of"]), (3, 18))
        self.assertIn("In 3 of 18 matches", x["trend_text"])
        self.assertIn("stayed away for 5 matches before and come back", x["trend_text"])
        self.assertEqual((x["first"]["label"], x["last"]["label"]), ("Qual 1", "Qual 13"))

    def test_one_that_stayed_away_longer_than_ever_before_is_gone(self):
        x = row(SE.build(season([True, True] + [False] * 16)), "brownout:")
        self.assertEqual((x["trend"], x["class"]), ("gone", "past"))
        self.assertIn("none in the last 16, since Qual 2 (Dec 3)", x["trend_text"])

    def test_only_in_the_last_match_is_new(self):
        x = row(SE.build(season([False] * 9 + [True])), "brownout:")
        self.assertEqual((x["trend"], x["class"]), ("new", "new"))
        self.assertIn("only in the last match, Qual 10", x["trend_text"])

    def test_first_seen_on_the_newest_day_is_new_even_when_not_in_the_last_match(self):
        days = [0] * 6 + [9] * 4
        x = row(SE.build(season([False] * 6 + [True, True, False, False], days)), "brownout:")
        self.assertEqual(x["class"], "new")
        self.assertEqual(x["days"], [[0, 6], [2, 4]])
        self.assertEqual((x["first"]["day"], x["first"]["label"]), ("Dec 12", "Qual 7"))

    def test_every_match_is_chronic_and_says_all_of_them(self):
        x = row(SE.build(season([True] * 20)), "brownout:")
        self.assertEqual((x["trend"], x["class"], x["trend_text"]), ("every", "chronic", "Every match: all 20."))

    def test_more_often_lately_is_getting_worse_with_both_halves_rates(self):
        ms = [match(i, 0, [BROWN] * k) for i, k in enumerate([0, 1, 0, 0, 1, 0, 2, 1, 3, 2, 3, 4])]
        x = row(SE.build(ms), "brownout:")
        self.assertEqual((x["trend"], x["class"]), ("worse", "chronic"))
        self.assertIn("0.3 a match over the first 6, 2.5 a match over the last 6", x["trend_text"])
        self.assertEqual(x["times"], 17)

    def test_chronic_first_then_new_then_past(self):
        ms = season([True] * 12)
        ms[-1]["events"].append(dict(REBOOT))                                    # new
        ms[0]["events"].append(dict(REBOOT, where={"devices": ["frontleft drive"]}))   # once, long ago
        self.assertEqual([x["class"] for x in SE.build(ms)["issues"]], ["chronic", "new", "past"])

    def test_a_match_that_could_not_show_it_is_not_counted_against_it(self):
        ms = season([True, False, True, False, True, True], looked={})
        ms[1]["looked"] = {"brownout": "the roboRIO's brownout flag"}
        x = row(SE.build(ms), "brownout:")
        self.assertEqual((x["seen"], x["of"]), (4, 5))
        self.assertIn("In 4 of 5 matches that could show it", x["trend_text"])

    def test_the_keys_are_after_the_matchs_own(self):
        ms = season([True, False, True])
        ms[2]["events"].append(dict(REBOOT))
        self.assertEqual({x["key"] for x in SE.build(ms)["issues"]}, {x["key"] for x in PM.issues(ms)})

    def test_evidence_is_the_newest_few_matches_and_says_how_many_more(self):
        x = row(SE.build(season([True] * 9)), "brownout:")
        self.assertEqual([e["match"] for e in x["evidence"]], ["Qual 9", "Qual 8", "Qual 7", "Qual 6"])
        self.assertEqual(x["evidence_more"], 5)


class Days(unittest.TestCase):
    def test_by_day_and_by_event_oldest_first(self):
        ms = [match(0, 0), match(1, 0, event="TXDAL"), match(2, 0, event="TXDAL"), match(3, 0), match(4, 2, event="TXDAL")]
        rep = SE.build(ms)
        self.assertEqual([(d["label"], d["event"], d["n"]) for d in rep["days"]],
                         [("Dec 3", None, 2), ("Dec 3", "TXDAL", 2), ("Dec 5", "TXDAL", 1)])
        self.assertEqual([m["day"] for m in rep["matches"]], [0, 1, 1, 0, 2])
        self.assertEqual((rep["days"][1]["from"], rep["days"][1]["to"]), ("Qual 2", "Qual 3"))

    def test_simulator_logs_and_logs_never_driven_are_left_out_and_said(self):
        ms = season([True] * 4) + [match(4, 0, [BROWN], sim=True), match(5, 0, [BROWN], enabled=3.0), match(6, 0, enabled=0)]
        rep = SE.build(ms)
        self.assertEqual(len(rep["matches"]), 4)
        self.assertEqual(row(rep, "brownout:")["seen"], 4)
        self.assertIn("2 logs with the robot enabled for under 10 s", rep["left_out"][0])
        self.assertIn("1 log from the simulator", rep["left_out"][1])

    def test_it_says_what_it_does_not_follow(self):
        self.assertIn("Driver Station", SE.build(season([True] * 3))["not_followed"])


VOLTS = [11.5, 11.4, 11.4, 11.3, 11.2, 11.2, 11.1, 11.0, 10.9, 10.8, 10.7, 10.7, 10.6, 10.6]


class SlowDrift(unittest.TestCase):
    def volts(self, vals):
        return [match(i, i // 5, measures={"battery_min": v}) for i, v in enumerate(vals)]

    def test_a_slide_the_newest_five_call_steady_is_said_with_both_ends(self):
        lab, unit, worse, step, rel, _ = PM.MEASURES["battery_min"]
        self.assertEqual(PM.direction(VOLTS[-5:], worse, step, rel), "steady", "the recent view sees nothing")
        d = SE.drift(self.volts(VOLTS))
        self.assertEqual([r["text"] for r in d], ["Lowest battery voltage: 11.4 V early in the season, 10.6 V lately (14 matches)"])
        self.assertEqual((d[0]["early"], d[0]["late"], d[0]["n"], d[0]["from"], d[0]["to"]), (11.4, 10.6, 14, "Qual 1", "Qual 14"))
        self.assertEqual(SE.build(self.volts(VOLTS))["drift"], d)

    def test_it_needs_six_matches_with_the_number(self):
        self.assertEqual(SE.drift(self.volts([12.0, 11.5, 11.0, 10.5, 10.0])), [])
        gaps = [12.0, None, 11.5, None, 11.0, 10.5, None, 10.0]          # 5 with a value among 8
        self.assertEqual(SE.drift(self.volts(gaps)), [])
        self.assertEqual(len(SE.drift(self.volts(gaps + [9.9]))), 1)

    def test_inside_the_numbers_own_step_is_not_a_slide(self):
        self.assertEqual(SE.drift(self.volts([11.4, 11.4, 11.4, 11.3, 11.2, 11.2, 11.1])), [])     # 0.2 V: its step is 0.3

    def test_the_better_way_is_not_reported(self):
        self.assertEqual(SE.drift(self.volts(list(reversed(VOLTS)))), [])

    def test_one_bad_match_at_either_end_does_not_make_a_slide(self):
        self.assertEqual(SE.drift(self.volts([11.4, 11.4, 11.4, 11.4, 11.4, 11.4, 11.4, 9.0])), [])
        self.assertEqual(SE.drift(self.volts([9.0, 11.4, 11.4, 11.4, 11.4, 11.4, 11.4, 11.4])), [])

    def test_a_motors_number_uses_its_relative_step_and_is_named(self):
        feed = lambda vals: [match(i, 0, measures={"feed|frontleft drive": v, "hits": i}) for i, v in enumerate(vals)]  # noqa: E731
        self.assertEqual(SE.drift(feed([20, 20, 20, 21, 22, 23, 24, 24])), [], "4 mΩ on 20: inside 25% and 5 mΩ")
        d = SE.drift(feed([20, 20, 20, 22, 24, 26, 27, 27.5]))
        self.assertEqual([r["text"] for r in d],
                         ["frontleft drive: wiring resistance: 20 mΩ early in the season, 27 mΩ lately (8 matches)"])
        self.assertEqual(d[0]["motor"], "frontleft drive")

    def test_a_number_with_no_worse_direction_never_drifts(self):
        self.assertIsNone(PM.MEASURES["hits"][2])
        self.assertEqual(SE.drift([match(i, 0, measures={"hits": 10 * i}) for i in range(10)]), [])

    def test_a_voltage_of_nothing_is_not_a_battery(self):
        self.assertEqual(SE.drift(self.volts([12.0, 12.0, 12.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])), [])

    def test_every_measure_with_a_worse_direction_has_a_step(self):
        for k, (_, _, worse, step, rel, _) in PM.MEASURES.items():
            if worse:
                self.assertGreater(max(step, rel), 0, k)


def write_log(path, n, brown=False, reboot=False, enabled_s=14.0, simulated=False, event="TXDAL"):
    """A short match log: enabled for ``enabled_s``, with a brownout or a controller's reboot planted."""
    from slothtune.tests.aklogs import AkLog

    log = AkLog(path, simulated)
    end = enabled_s + 1.0
    t = 0.0
    while t < end:
        on = 0.5 <= t <= end - 0.5
        log.put("/DriverStation/Enabled", "boolean", on, t)
        b = brown and 4.0 <= t <= 4.2
        log.put("/SystemStats/BrownedOut", "boolean", b, t)
        log.put("/SystemStats/BatteryVoltage", "double", 6.5 if b else 12.3, t)
        log.states(L.SETPOINTS, [(2.0 if on else 0.0, 0.0)] * 4, t)
        log.states(L.MEASURED, [((2.0 if on else 0.0) + 0.001 * (round(t / 0.05) % 3), 0.0)] * 4, t)
        p = "/RealOutputs/Motors/backright drive/"
        log.put(p + "Present", "boolean", True, t)
        log.put(p + "Resets", "int64", 1 if reboot and t >= 6.0 else 0, t)
        t += 0.05
    log.put("/DriverStation/MatchType", "int64", 2, end)
    log.put("/DriverStation/MatchNumber", "int64", n, end)
    log.put("/DriverStation/EventName", "string", event, end)
    log.put("/DriverStation/FMSAttached", "boolean", True, end)
    log.close()


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class KeptReads(unittest.TestCase):
    """Seven matches over two events (a reboot in the first and the last, a brownout in every match of
    the second event), a simulator log and a log never driven."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.logs = os.path.join(cls.tmp.name, "logs")
        os.makedirs(cls.logs)
        cls.paths = []
        for i in range(7):
            p = os.path.join(cls.logs, f"akit_{i}.wpilog")
            write_log(p, i + 1, brown=i >= 3, reboot=i in (0, 6), event="TXDAL" if i < 3 else "TXHOU")
            os.utime(p, (T0 + (0 if i < 3 else 9) * DAY + 600 * i,) * 2)
            cls.paths.append(p)
        for name, kw, at in (("akit_sim.wpilog", {"simulated": True}, 5000), ("akit_pit.wpilog", {"enabled_s": 3.0}, 5200)):
            p = os.path.join(cls.logs, name)
            write_log(p, 9, **kw)
            os.utime(p, (T0 + 9 * DAY + at,) * 2)
            cls.paths.append(p)
        cls.cache = os.path.join(cls.tmp.name, "reads")
        SE._SLIM.clear()
        # The recent view reads the newest two first, as it does after a match: the season reuses those reads.
        PM.report(cls.paths[5:7], None, ds_sessions=[], cache=cls.cache)
        cls.read_before = len(os.listdir(cls.cache))
        real = L.read
        cls.opened = []
        with mock.patch.object(L, "read", lambda p: (cls.opened.append(os.path.basename(p)), real(p))[1]):
            cls.rep = SE.report(cls.paths, None, cache=cls.cache, ds_files=[], budget_s=600)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_a_log_the_recent_view_already_read_is_not_read_again(self):
        self.assertEqual(self.read_before, 2)
        self.assertEqual(sorted(self.opened), sorted(os.path.basename(p) for p in self.paths[:5] + self.paths[7:]))
        self.assertEqual(self.rep["pending"], 0)

    def test_the_second_time_no_log_is_opened_at_all(self):
        SE._SLIM.clear()        # as after a restart: only the reads on disk
        with mock.patch.object(L, "read", side_effect=AssertionError("a kept read was read again")):
            again = SE.report(list(reversed(self.paths)), None, cache=self.cache, ds_files=[])
        self.assertEqual(again, self.rep)

    def test_every_match_oldest_first_by_day_and_event(self):
        self.assertEqual([m["label"] for m in self.rep["matches"]], [f"Qual {i}" for i in range(1, 8)])
        self.assertEqual([(d["label"], d["event"], d["n"]) for d in self.rep["days"]],
                         [("Dec 3", "TXDAL", 3), ("Dec 12", "TXHOU", 4)])
        self.assertEqual(len(self.rep["left_out"]), 2, self.rep["left_out"])

    def test_a_reboot_in_the_first_and_last_match_is_chronic(self):
        x = row(self.rep, "reboot:backright drive")
        self.assertEqual((x["class"], x["seen"], x["of"], x["days"]), ("chronic", 2, 7, [[1, 3], [1, 4]]))
        self.assertEqual((x["first"], x["last"]), ({"label": "Qual 1", "day": "Dec 3"}, {"label": "Qual 7", "day": "Dec 12"}))
        self.assertTrue(x["causes"] and x["evidence"])

    def test_brownouts_that_began_at_the_second_event_are_new(self):
        x = row(self.rep, "brownout:")
        self.assertEqual((x["class"], x["seen"], x["days"]), ("new", 4, [[0, 3], [4, 4]]))

    def test_one_answer_reads_for_only_so_long_and_asking_again_gets_further(self):
        cache = os.path.join(self.tmp.name, "reads2")
        ticks = iter(range(0, 10_000, 100))            # each look at the clock is 100 s on: the time is always up
        left = []
        for _ in range(4):
            SE._SLIM.clear()
            rep = SE.report(self.paths[:3], None, cache=cache, ds_files=[], budget_s=8, clock=lambda: next(ticks))
            left.append(rep["pending"])
        self.assertEqual(left, [2, 1, 0, 0], "one log a time when the time is up, the newest first")
        self.assertEqual([m["label"] for m in rep["matches"]], ["Qual 1", "Qual 2", "Qual 3"])

    def test_a_log_that_cannot_be_read_is_named_once_and_not_tried_again(self):
        bad = os.path.join(self.logs, "akit_broken.wpilog")
        with open(bad, "wb") as fh:
            fh.write(b"not a log")
        self.addCleanup(os.remove, bad)
        rep = SE.report(self.paths + [bad], None, cache=self.cache, ds_files=[])
        self.assertEqual(len(rep["unreadable"]), 1)
        self.assertIn("akit_broken.wpilog", rep["unreadable"][0])
        with mock.patch.object(PM, "read_match", side_effect=AssertionError("tried again")):
            self.assertEqual(SE.report(self.paths + [bad], None, cache=self.cache, ds_files=[])["unreadable"], rep["unreadable"])
        self.assertEqual(len(rep["matches"]), 7)

    def test_all_logs_lists_a_folder_oldest_first_and_caps_it(self):
        paths, found = SE.all_logs(self.logs)
        self.assertEqual(found, 9)
        self.assertEqual([os.path.basename(p) for p in paths[:3]], ["akit_0.wpilog", "akit_1.wpilog", "akit_2.wpilog"])
        self.assertEqual(SE.all_logs(self.logs, 2), (paths[-2:], 9), "the newest two, and how many there are")
        self.assertEqual(SE.all_logs(os.path.join(self.logs, "nowhere")), ([], 0))


class ThePage(unittest.TestCase):
    def test_the_server_answers_the_season(self):
        self.assertIs(server.GET["/api/postmatch/season"], server.api_postmatch_season)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(server.S, "project", None):
            r = server.api_postmatch_season({"source": "folder", "folder": d})
            self.assertEqual((r["ok"], r["matches"], r["pending"]), (True, [], 0))
            self.assertFalse(server.api_postmatch_season({"source": "folder", "folder": os.path.join(d, "x")})["ok"])

    def test_after_the_match_switches_between_recent_and_season(self):
        with open(os.path.join(WEB, "logcheck.js"), encoding="utf-8") as fh:
            js = fh.read()
        for need in ('data-scope="recent"', 'data-scope="season"', "/api/postmatch/season", "sea.pending > 0",
                     "Chronic: keeps coming back", "Sliding over the season"):
            self.assertIn(need, js)
        self.assertIn('let scope = o.shop ? "recent"', js, "Troubleshoot's From the logs keeps the recent view only")


if __name__ == "__main__":
    unittest.main()
