"""Decision 474: a freeze that came as one of Sloth Tune's own tests started or ended is the test's, not
the robot's. A wheel test changes how fast the motor controllers report as it starts and puts that back
as it ends, and the robot loop waits for each controller. In the real December 2026 sessions that was
361 of 520 freezes while enabled, and their spacing (7.7 s, how long the steering test records) had been
read as something on a timer."""
import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import activity as A
from slothtune import dslog as D
from slothtune import postmatch as PM
from slothtune import runs
from slothtune.tests.test_dslog import dslog_bytes, record

WEB = Path(__file__).resolve().parents[1] / "web"


def freeze():
    """Four records with nothing from the robot code while the roboRIO's own numbers go on: 80 ms."""
    return [record(volts=11.9 - 0.1 * i, cpu=0.5) for i in range(4)]


def session():
    """1 s disabled, then teleop with a freeze 3.0 s in and another 7.08 s in, then 1 s disabled."""
    recs = [record("disabled") for _ in range(50)]
    recs += [record("teleop") for _ in range(100)] + freeze()
    recs += [record("teleop") for _ in range(200)] + freeze()
    recs += [record("teleop") for _ in range(100)] + [record("disabled") for _ in range(50)]
    return recs


LOG = D.read_dslog(dslog_bytes(session()))
T0 = LOG["start"]


def window(a, b, test="steer_step"):
    """A saved test that ran from ``a`` to ``b`` seconds into the session."""
    return (T0 + a, T0 + b, test)


BOTH = [window(2.5, 6.9)]               # the first freeze 0.5 s after it starts, the second 0.18 s after it ends


class Runs(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="runs474-")
        self.p = mock.patch.object(runs, "RUNS", self.dir)
        self.p.start()
        self.fresh()

    def tearDown(self):
        self.p.stop()
        self.fresh()
        shutil.rmtree(self.dir, ignore_errors=True)

    def fresh(self):
        runs._SUMMARIES.clear()
        runs._INDEX.update(loaded_for=None, dirty=False)

    def save(self, name, **doc):
        with open(os.path.join(self.dir, name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(doc, fh)

    def test_a_run_says_when_it_started_and_how_long_it_recorded(self):
        self.assertEqual(runs._when({"started": 1000.0, "channels": {"t": [0.0, 0.02, 7.7]}}), (1000.0, 7.7))
        self.assertEqual(runs._when({"channels": {"t": [0.0, 6.2]}}), (None, 6.2))
        self.assertEqual(runs._when({"started": 1000, "channels": {}}), (1000.0, None))
        self.assertEqual(runs._when({"started": "then", "channels": {"t": [0.0, "x"]}}), (None, None))
        self.assertEqual(runs._when({"started": 0, "channels": None}), (None, None))

    def test_the_summary_keeps_both_and_the_index_knows_it_changed(self):
        self.assertGreaterEqual(runs.SUMMARY_V, 3, "a summary with new fields is a new version, or old ones stay")
        self.save("20261205-100000_a-robot_steer_step_all", test="steer_step", env="BLOCKS", started=5000.0,
                  channels={"t": [0.0, 7.7]})
        (s,) = runs.list_runs(None)
        self.assertEqual((s["started"], s["length_s"]), (5000.0, 7.7))

    def test_the_windows_are_every_real_robot_test_oldest_first(self):
        self.save("20261205-100300_a-robot_drive_step_all", test="drive_step", env="FIELD", started=9000.0,
                  channels={"t": [0.0, 6.2]})
        self.save("20261205-100000_a-robot_steer_step_all", test="steer_step", env="BLOCKS", started=5000.0,
                  channels={"t": [0.0, 7.7]})
        self.save("20261205-100100_sim_steer_step_all", test="steer_step", env="SIM", started=6000.0,
                  channels={"t": [0.0, 7.7]})
        self.save("20261205-100200_a-robot_capture", test="capture", env="BLOCKS", channels={"t": [0.0, 3.0]})
        self.save("20261205-100400_a-robot_spin", test="spin", env="FIELD", started=9500.0, channels={})
        self.assertEqual(runs.test_windows(), [(5000.0, 5007.7, "steer_step"), (9000.0, 9006.2, "drive_step")],
                         "not the simulator's, and not a run that doesn't say when or how long")

    def test_no_runs_to_read_is_no_tests_known(self):
        self.assertEqual(D.test_windows(), [])
        with mock.patch.object(runs, "test_windows", side_effect=OSError("gone")):
            self.assertEqual(D.test_windows(), [], "never an error: the session is read without them")


class Link(unittest.TestCase):
    def edges(self, tests):
        return [x.get("test") for x in D.link(LOG, tests=tests)["stalls"]]

    def test_the_made_up_session_has_two_freezes_while_enabled(self):
        got = D.link(LOG)["stalls"]
        self.assertEqual([(x["t"], x["s"], x["enabled"]) for x in got], [(3.0, 0.08, True), (7.08, 0.08, True)])
        self.assertTrue(all("test" not in x for x in got), "no tests known: nothing is said about one")

    def test_a_freeze_as_a_test_starts_or_ends_is_marked(self):
        self.assertEqual(self.edges(BOTH), ["start", "end"])
        self.assertEqual(self.edges([window(2.5, 20.0)]), ["start", None], "the middle of a test is not its edge")
        self.assertEqual(self.edges([window(-3.0, 2.9), window(7.5, 30.0)]), ["end", "start"],
                         "just after one ends, and just before the next one's clock starts")

    def test_a_freeze_away_from_every_test_is_not(self):
        self.assertEqual(self.edges([window(-500.0, -400.0), window(400.0, 500.0)]), [None, None])
        self.assertEqual(self.edges([window(0.4, 20.0)]), [None, None], "2.6 s after the start is too late")
        self.assertEqual(self.edges([window(4.3, 30.0)]), [None, None], "1.3 s before the start is too early")
        self.assertEqual(self.edges([window(-3.0, -0.2)]), [None, None], "3.2 s after the end is too late")

    def test_the_limits_are_the_ones_the_real_sessions_gave(self):
        self.assertEqual((D.TEST_START_S, D.TEST_END_S), ((-1.0, 2.0), (-0.5, 3.0)))


class Summary(unittest.TestCase):
    def test_a_tests_own_freezes_are_kept_and_named_and_not_counted(self):
        s = D.summary(LOG, (), "x", BOTH)
        self.assertEqual([x.get("test") for x in s["stalls"]], ["start", "end"])
        self.assertIsNone(s["stall_clues"], "no freeze is left to look for a cause of")
        ids = {c["id"]: c for c in D.checks(s)}
        self.assertNotIn("dslog-stall", ids)
        self.assertEqual(ids["dslog-stall-tests"]["level"], "info")
        self.assertIn("2 came as a Sloth Tune test started or ended", ids["dslog-stall-tests"]["why"])
        self.assertIn("does not happen in a match", ids["dslog-stall-tests"]["why"])

    def test_the_rest_are_still_a_warning_and_the_tests_own_are_said(self):
        s = D.summary(LOG, (), "x", [window(2.5, 20.0)])
        c = {c["id"]: c for c in D.checks(s)}["dslog-stall"]
        self.assertEqual(c["level"], "warn")
        self.assertIn("froze 1 time while enabled", c["title"])
        self.assertIn("1 more came as a Sloth Tune test started or ended, and are not counted", c["why"])
        self.assertNotIn("dslog-stall-tests", {c["id"] for c in D.checks(s)})

    def test_without_tests_nothing_changes(self):
        s = D.summary(LOG, (), "x", [])
        self.assertTrue(all("test" not in x for x in s["stalls"]))
        c = {c["id"]: c for c in D.checks(s)}["dslog-stall"]
        self.assertIn("froze 2 times while enabled", c["title"])
        self.assertNotIn("Sloth Tune test", c["why"])
        self.assertEqual(D.test_stall_words(s["stalls"]), "")

    def test_the_saved_runs_are_looked_up_when_none_are_given(self):
        with mock.patch.object(D, "test_windows", return_value=BOTH) as looked:
            s = D.summary(LOG, (), "x")
        looked.assert_called_once()
        self.assertEqual([x.get("test") for x in s["stalls"]], ["start", "end"])

    def test_a_freeze_while_disabled_is_not_one_of_the_tests_words(self):
        self.assertEqual(D.test_stall_words([{"test": "start", "while_enabled": False}]), "")
        self.assertIn("1 more came", D.test_stall_words([{"test": "end", "enabled": True}]))


class Rhythm(unittest.TestCase):
    TESTS = [(0.0, 7.7, "steer_step")] * 3 + [(0.0, 6.2, "drive_step")] * 3 + [(0.0, 9.1, "spin")] * 2

    def clues(self, period=7.7):
        return {"rhythm": {"period_s": period, "count": 9}, "traced": 0, "step": None, "scheduler": None, "library": None}

    def test_a_rhythm_as_long_as_a_test_records_is_that_tests(self):
        got = D._name_rhythm(self.clues(), self.TESTS)
        self.assertEqual(got["rhythm"]["test"], "steer_step")
        words = D.stall_words(got)
        self.assertIn("9 of them came 7.7 s apart, which is how long the Steering test records", words)
        self.assertIn("no saved run for", words)
        self.assertNotIn("timer", words)
        self.assertEqual(D._name_rhythm(self.clues(6.3), self.TESTS)["rhythm"]["test"], "drive_step")

    def test_any_other_rhythm_is_still_something_on_a_timer(self):
        for period, why in ((8.2, "half a second off"), (9.1, "two runs of a test are too few to know its length")):
            got = D._name_rhythm(self.clues(period), self.TESTS)
            self.assertNotIn("test", got["rhythm"], why)
            self.assertIn("something that runs on a timer", D.stall_words(got))
        self.assertNotIn("test", D._name_rhythm(self.clues(), [])["rhythm"])
        self.assertIsNone(D._name_rhythm(None, self.TESTS))

    def test_the_names_are_the_pages(self):
        src = (WEB / "app.js").read_text(encoding="utf-8")
        block = src[src.index("const TEST_NAME = {"):src.index("const testName")]
        page = dict(re.findall(r'(\w+): "([^"]+)"', block))
        for key, name in D.TEST_NAMES.items():
            self.assertEqual(page.get(key), name, key)
        self.assertEqual(D.test_name("steer_step"), "Steering")
        self.assertEqual(D.test_name("a_new_test"), "a new test")
        self.assertEqual(D.test_name(None), "test")


class AfterTheMatch(unittest.TestCase):
    def session(self, stalls):
        return {"name": "a", "team": 9990, "heard_s": 300.0, "duration_s": 320.0, "enabled_s": 150.0, "min_volts": 11.4,
                "brownouts": 0, "drops": [], "stalls": stalls, "stall_clues": None, "rio": None, "trip_ms": {},
                "loss_pct": {}}

    OWN = {"at_s": 31.0, "length_s": 0.08, "while_enabled": True, "test": "start"}
    REAL = {"at_s": 90.0, "length_s": 0.1, "while_enabled": True}

    def test_only_the_tests_own_freezes_is_nothing_to_fix(self):
        got = PM.ds_only(9990, 5, [(1000.0, self.session([self.OWN, dict(self.OWN, at_s=38.7, test="end")]))])
        self.assertNotIn("ds_stall", {x["kind"] for x in got["issues"]})
        self.assertIn("The robot program freezing while enabled: only as Sloth Tune's own tests started and ended, "
                      "which is expected in 1 session", got["clean"])

    def test_a_freeze_of_the_robots_own_is_still_found_and_counted_alone(self):
        got = PM.ds_only(9990, 5, [(1000.0, self.session([self.OWN, self.REAL]))])
        (found,) = [x for x in got["issues"] if x["kind"] == "ds_stall"]
        self.assertEqual(found["counts"], [1])
        said = json.dumps(found)
        self.assertIn("90 s into the session", said)
        self.assertNotIn("31 s into the session", said)
        self.assertIn("1 more came as a Sloth Tune test started or ended", said)
        self.assertNotIn("only as Sloth Tune's own tests", " ".join(got["clean"]))


class Timeline(unittest.TestCase):
    def test_the_tests_are_a_row_and_their_freezes_are_notes(self):
        d = A.read_ds(LOG, (), "a session", BOTH)
        (lane,) = d["lanes"]
        self.assertEqual((lane["kind"], lane["label"], lane["rows"]), ("test", "Sloth Tune test", 1))
        self.assertEqual([(b["name"], b["t0"], b["t1"]) for b in lane["blocks"]], [("Steering", 2.5, 6.9)])
        marks = [m for m in d["marks"] if m["kind"] in ("test", "stall")]
        self.assertEqual([(m["kind"], m["level"], m["t"]) for m in marks], [("test", "info", 3.0), ("test", "info", 7.08)])
        self.assertIn("paused for 80 ms as a Sloth Tune test started: expected", marks[0]["text"])
        self.assertIn("as a Sloth Tune test ended: expected", marks[1]["text"])
        self.assertEqual(d["moments"], 0, "a note is not a problem moment")

    def test_a_test_that_ran_past_the_session_is_cut_to_it(self):
        d = A.read_ds(LOG, (), "a session", [window(-4.0, 2.0, "drive_step"), window(8.0, 40.0, "spin"), window(60.0, 70.0)])
        self.assertEqual([(b["name"], b["t0"], b["t1"]) for b in d["lanes"][0]["blocks"]],
                         [("Drive speed", 0.0, 2.0), ("Spin", 8.0, d["end"])])

    def test_without_tests_there_is_no_row_and_a_freeze_is_a_warning(self):
        d = A.read_ds(LOG, (), "a session", [])
        self.assertEqual(d["lanes"], [])
        self.assertEqual([(m["kind"], m["level"]) for m in d["marks"]], [("stall", "warn"), ("stall", "warn")])
        self.assertEqual(d["moments"], 2)

    def test_a_run_saved_since_is_a_new_read_and_one_from_another_day_is_not(self):
        tmp = tempfile.mkdtemp(prefix="ds474-")
        self.addCleanup(shutil.rmtree, tmp, True)
        dsl, cache = os.path.join(tmp, "a.dslog"), os.path.join(tmp, "kept")
        os.mkdir(cache)
        with open(dsl, "wb") as fh:
            fh.write(dslog_bytes(session()))
        os.utime(dsl, (T0 + 11.0, T0 + 11.0))                 # written as the session ended

        def read(tests):
            with mock.patch.object(D, "test_windows", return_value=tests):
                return A.read_ds_file(dsl, None, cache)

        self.assertEqual([m["level"] for m in read([])["marks"]], ["warn", "warn"])
        self.assertEqual(len(os.listdir(cache)), 1)
        self.assertEqual([m["level"] for m in read([window(86400.0, 86407.7)])["marks"]], ["warn", "warn"])
        self.assertEqual(len(os.listdir(cache)), 1, "a test on another day is the same read")
        self.assertEqual([m["level"] for m in read(BOTH)["marks"]], ["info", "info"], "not the kept read")
        self.assertEqual(len(os.listdir(cache)), 2)


class Page(unittest.TestCase):
    def test_the_timeline_draws_a_note_and_never_counts_it_as_a_problem(self):
        js = (WEB / "timeline.js").read_text(encoding="utf-8")
        self.assertIn('info: "Note"', js)
        self.assertIn('marks.filter(m => m.level !== "info")', js)
        self.assertIn('lanes.filter(l => l.kind === "test")', js)

    def test_the_finding_says_what_is_expected(self):
        text = PM.TROUBLES["ds_stall"]["what"] if hasattr(PM, "TROUBLES") else ""
        src = (Path(PM.__file__)).read_text(encoding="utf-8")
        self.assertIn("a freeze beside a saved test is left out", text or src)


if __name__ == "__main__":
    unittest.main()
