"""Decision 473: a robot with no match log on this laptop still has a timeline, from the Driver
Station's own session: the mode, the battery, the roboRIO and the link, with every drop, freeze,
brownout, error and warning on the same clock."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import activity as A
from slothtune import dslog as D
from slothtune import postmatch as PM
from slothtune import server
from slothtune.tests.test_dslog import dsevents_bytes, dslog_bytes, record

WEB = Path(__file__).resolve().parents[1] / "web"
_NO_TESTS = mock.patch.object(D, "test_windows", return_value=[])


def setUpModule():
    """No saved runs are looked up here: what a test's own freezes do is test_test_stalls_474's."""
    _NO_TESTS.start()


def tearDownModule():
    _NO_TESTS.stop()


def session():
    """1 s disabled, 3 s of auto, 4 s of teleop with a freeze, a drop and a brownout in it, 1 s disabled."""
    recs = [record("disabled") for _ in range(50)]
    recs += [record("auto", volts=12.2) for _ in range(150)]
    recs += [record("teleop", volts=12.0) for _ in range(50)]
    recs += [record(volts=11.9 - 0.1 * i, cpu=0.5) for i in range(4)]           # the numbers go on: a freeze
    recs += [record("teleop", volts=11.8) for _ in range(50)]
    recs += [record(volts=11.8) for _ in range(20)]                             # nothing new: the link
    recs += [record("teleop", volts=6.4 if i < 5 else 11.5, brownout=i < 5, loss=0.2 if i == 30 else 0.0, trip=40.0 if i == 30 else 3.0)
             for i in range(76)]
    recs += [record("disabled") for _ in range(50)]
    return recs


EVENTS = [(1, "<TagVersion>1 <time> 00:01 <message> Info roboRIO: Disk Free 7 MB"),
          (5, "<TagVersion>1 <time> 00:05 <message> Warning at edu.wpi.first.wpilibj.IterativeRobotBase: Loop time of 0.02s overrun"),
          (6, "<TagVersion>1 <time> 00:06 <message> Warning at edu.wpi.first.wpilibj.IterativeRobotBase: Loop time of 0.07s overrun"),
          (7, "<TagVersion>1 <time> 00:07 <message> ERROR 1 a motor controller did not answer")]


def doc(events=EVENTS, recs=None):
    log = D.read_dslog(dslog_bytes(recs or session()))
    return A.read_ds(log, D.read_dsevents(dsevents_bytes(events)) if events else (), "a session")


class Read(unittest.TestCase):
    def test_a_record_says_whether_it_was_auto(self):
        log = D.read_dslog(dslog_bytes([record("disabled"), record("auto"), record("teleop"), record()]))
        self.assertEqual(log["auto"], [False, True, False, False])
        self.assertEqual(log["enabled"], [False, True, True, False])

    def test_the_modes_run_through_the_session(self):
        d = doc()
        self.assertEqual([p[2] for p in d["phases"]], ["disabled", "auto", "teleop", "disabled"])
        self.assertEqual(d["phases"][1][:2], [1.0, 4.0])
        self.assertEqual(d["phases"][0][0], 0.0)
        self.assertEqual(d["phases"][-1][1], d["end"], "the phases cover the whole session")
        self.assertEqual(d["end"], 9.0)

    def test_a_short_gap_does_not_end_teleop_and_a_long_one_does(self):
        self.assertEqual([p[2] for p in doc()["phases"]].count("teleop"), 1,
                         "a freeze of four records and a drop of twenty are both inside one teleop")
        recs = [record("teleop") for _ in range(50)] + [record() for _ in range(60)] + [record("teleop") for _ in range(50)]
        self.assertEqual([p[2] for p in doc(recs=recs)["phases"]], ["teleop", "disabled", "teleop"],
                         "a robot not heard for over a second is not driving")

    def test_a_freeze_a_drop_and_a_brownout_are_each_a_mark_on_the_clock(self):
        d = doc(events=None)
        by = {m["kind"]: m for m in d["marks"]}
        self.assertEqual(sorted(by), ["brownout", "drop", "stall"])
        self.assertEqual((by["stall"]["t"], by["stall"]["level"]), (5.0, "warn"))
        self.assertIn("froze for 80 ms", by["stall"]["text"])
        self.assertEqual((by["drop"]["t"], by["drop"]["t1"], by["drop"]["level"]), (6.08, 6.48, "error"))
        self.assertIn("Nothing from the robot for 0.4 s", by["drop"]["text"])
        self.assertIn("11.8 V just before", by["drop"]["text"])
        self.assertEqual((by["brownout"]["t"], by["brownout"]["level"]), (6.48, "error"))
        self.assertEqual(by["stall"]["when"], "teleop +1.0 s")
        for m in d["marks"]:
            self.assertEqual(m["src"], "the Driver Station's log")
            self.assertEqual(m["near"]["commands"], [], "nothing is said to be running: this log can't know")

    def test_the_messages_are_marks_and_a_repeat_is_counted_once(self):
        d = doc()
        told = [m for m in d["marks"] if m["kind"] == "console"]
        self.assertEqual([(m["t"], m["level"], m["n"]) for m in told], [(5.0, "warn", 2), (7.0, "error", 1)],
                         "an Info line is not a problem; the same warning a second later is the same mark")
        self.assertEqual(told[0]["src"], "what the Driver Station was told")
        self.assertEqual(d["moments"], 4, "while enabled: the freeze with its warning, the drop with the brownout, "
                                         "the second warning, the error")

    def test_the_numbers_are_drawn_only_where_the_robot_was_heard(self):
        d = doc()
        strips = {s["key"]: s for s in d["strips"]}
        self.assertEqual(list(strips), ["battery", "cpu", "can", "loss", "trip"])
        self.assertEqual(len(strips["battery"]["values"]), d["buckets"])
        at = lambda t: int(t / d["end"] * d["buckets"])   # noqa: E731
        self.assertEqual(strips["battery"]["values"][at(2.0)], 12.2)
        self.assertIsNone(strips["battery"]["values"][at(6.2)], "in the drop the log repeats its last number: not drawn")
        self.assertEqual(min(v for v in strips["battery"]["values"] if v is not None), 6.4, "the dip of five records shows")
        self.assertEqual(max(v for v in strips["loss"]["values"] if v is not None), 20.0)
        self.assertEqual(max(v for v in strips["trip"]["values"] if v is not None), 40.0)
        self.assertEqual((strips["battery"]["how"], strips["cpu"]["how"]), ("min", "max"))

    def test_it_says_what_a_driver_station_log_cannot_show(self):
        d = doc()
        self.assertEqual(d["source"], "ds")
        self.assertFalse(d["commands"]["logged"])
        self.assertIn("Not in a Driver Station log", d["commands"]["none"])
        self.assertEqual((d["lanes"], d["suspects"]), ([], []))
        self.assertIn("commands were running", d["cant_see"][0])
        self.assertIn("USB stick", d["cant_see"][0])
        never = doc(events=None, recs=[record("disabled") for _ in range(100)])
        self.assertIn("The robot was never enabled in this session.", never["cant_see"])
        self.assertTrue(any("no messages file" in c for c in never["cant_see"]))

    def test_too_many_marks_keep_the_errors(self):
        events = [(i * 3 % 9, f"<message> Warning: thing {chr(97 + i % 26)}{chr(97 + i // 26 % 26)}{chr(97 + i // 676)} is late")
                  for i in range(A.MARKS_MAX + 40)]
        d = doc(events=events + [(8, "<message> ERROR the one that matters")])
        self.assertEqual(len(d["marks"]), A.MARKS_MAX)
        self.assertGreater(d["marks_left_out"], 0)
        self.assertTrue(any(m["text"].startswith("ERROR the one that matters") for m in d["marks"]))
        self.assertEqual([m["t"] for m in d["marks"]], sorted(m["t"] for m in d["marks"]))


class Files(unittest.TestCase):
    def test_a_session_is_read_from_its_two_files_and_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            dsl = os.path.join(tmp, "2026_12_01 10_00_00 Tue.dslog")
            dse = dsl[:-6] + ".dsevents"
            Path(dsl).write_bytes(dslog_bytes(session()))
            Path(dse).write_bytes(dsevents_bytes(EVENTS))
            cache = os.path.join(tmp, "reads")
            d = A.read_ds_file(dsl, dse, cache)
            self.assertEqual((d["name"], d["source"], d["end"]), ("2026_12_01 10_00_00 Tue", "ds", 9.0))
            self.assertEqual(len(os.listdir(cache)), 1)
            with mock.patch.object(D, "read_dslog", side_effect=AssertionError("read again")):
                self.assertEqual(A.read_ds_file(dsl, dse, cache), d, "a second look comes from the kept read")
            Path(dse).write_bytes(b"not a messages file")
            self.assertEqual(A.read_ds_file(dsl, dse, cache)["marks"], [m for m in d["marks"] if m["kind"] != "console"],
                             "a damaged messages file is a session with no messages, not an error")

    def test_the_sessions_are_the_ones_after_the_match_lists(self):
        def summaries(sessions, team=None):
            for dsl, _dse in sessions:
                n = int(os.path.basename(dsl)[1])
                yield 1000.0 * n, {"name": f"s{n}", "heard_s": 0 if n == 2 else 60, "duration_s": 100.0,
                                   "team": None if n == 4 else 1745 if n == 5 else 9990}

        found = [(f"s{n}.dslog", f"s{n}.dsevents") for n in (7, 6, 5, 4, 3, 2, 1)]
        with mock.patch.object(PM.dslog, "find_logs", return_value=found), mock.patch.object(PM, "_ds_summaries", summaries):
            got = PM.ds_paths(9990, 3)
        self.assertEqual([x[0] for x in got], ["s3", "s6", "s7"],
                         "oldest first; not another robot's, not one that names no robot, not one that heard nothing")
        self.assertEqual(got[-1][2:], ("s7.dslog", "s7.dsevents"))
        self.assertEqual(got[-1][1], PM.label({}, 7100.0), "labelled by when it ended, as After the match labels it")


class Server(unittest.TestCase):
    def call(self, sessions, query, read=None):
        read = read or mock.Mock(return_value={"ok": True, "source": "ds", "name": "from the file"})
        with mock.patch.object(server, "_postmatch_paths", return_value=[]), \
                mock.patch.object(PM, "ds_paths", return_value=sessions), \
                mock.patch.object(A, "read_ds_file", read), mock.patch.object(server.S, "project", None), \
                mock.patch.object(server, "_trace"):
            return server.api_postmatch_activity(query), read

    def test_with_no_match_log_the_timeline_is_the_newest_session(self):
        sessions = [("old", "the earlier one", "old.dslog", None), ("new", "the later one", "new.dslog", "new.dsevents")]
        got, read = self.call(sessions, {"source": "robot"})
        self.assertEqual((got["ok"], got["source"], got["name"], got["label"]), (True, "ds", "new", "the later one"))
        read.assert_called_once_with("new.dslog", "new.dsevents", PM.READS)
        got, read = self.call(sessions, {"source": "robot", "file": "old"})
        self.assertEqual((got["name"], got["label"]), ("old", "the earlier one"))
        got, _ = self.call(sessions, {"source": "robot", "file": "gone"})
        self.assertEqual(got, {"ok": False, "error": "That session is not one of the last 5."})

    def test_with_no_session_either_it_still_says_there_is_nothing_to_read(self):
        self.assertEqual(self.call([], {"source": "robot"})[0], {"ok": False, "error": "No logs to read yet."})

    def test_a_folder_of_logs_never_falls_back_to_the_driver_station(self):
        with tempfile.TemporaryDirectory() as tmp:
            got, read = self.call([("new", "a label", "new.dslog", None)], {"source": "folder", "folder": tmp})
        self.assertEqual(got, {"ok": False, "error": "No logs to read yet."})
        read.assert_not_called()

    def test_a_session_that_cannot_be_read_is_said_not_raised(self):
        got, _ = self.call([("new", "a label", "new.dslog", None)], {"source": "robot"},
                           mock.Mock(side_effect=ValueError("Driver Station log version 3; this reads version 4")))
        self.assertEqual(got, {"ok": False, "error": "new: Driver Station log version 3; this reads version 4"})


class Page(unittest.TestCase):
    def read(self, name):
        return (WEB / name).read_text(encoding="utf-8")

    def test_the_timeline_draws_a_session_with_its_own_words(self):
        js = self.read("timeline.js")
        self.assertIn('${esc(C.none || "Not in this log: the robot code needs Sloth Tune\'s newest library to list its commands.")}', js)
        self.assertIn("cpu: [0, 100]", js, "the processor's line is drawn against 0 to 100, like the bus")
        self.assertIn('const susHtml = d.source === "ds" ? "" : `<h3 data-tip="time.suspects">', js,
                      "with no commands, motors or buttons there is nothing for the problems to bunch up under")

    def test_after_the_match_shows_the_timeline_for_driver_station_sessions(self):
        js = self.read("logcheck.js")
        self.assertIn('if (rep.ds_only && view !== "fix" && view !== "time") {', js)
        self.assertIn("One Driver Station session at a time", js)
        self.assertIn("${mins(m.duration_s)} connected, ${mins(m.enabled_s)} enabled", js,
                      "a session has no count of events: it says how long it was")

    def test_troubleshoot_says_which_kind_of_log_it_is_showing(self):
        js = self.read("trouble.js")
        self.assertIn('act.source === "ds"', js)
        self.assertIn("No match log from this robot is on this laptop, so this is the Driver Station's newest session with it.", js)

    def test_each_new_number_has_its_tip(self):
        tips = self.read("tips.js")
        for key in ("cpu", "loss", "trip"):
            self.assertIn(f'"time.strip-{key}": [', tips)
            self.assertIn(key, [s[0] for s in A.DS_STRIPS])


if __name__ == "__main__":
    unittest.main()
