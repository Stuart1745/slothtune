"""Decision 424: what the live watch flagged and what Troubleshoot found are kept, so a flag reads new or
every day, and a walk-through says the same check failed before."""
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from slothtune import flaglog as FL

WEB = Path(__file__).resolve().parents[1] / "web"
DAY = 86400.0
T0 = time.mktime(time.strptime("20261201-120000", "%Y%m%d-%H%M%S"))


def flag(rule="dropout", module="FL"):
    return {"rule": rule, "module": module, "symptom": "pod_not_moving", "text": f"Module {module}: dropped."}


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


class Kept(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="flaglog-")
        self.path = os.path.join(self.dir, "data", "live_flags.jsonl")
        self.out = os.path.join(self.dir, "data", "troubleshoot.jsonl")
        self.clock = Clock()
        self.rec = FL.Recorder(self.path, self.clock)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def rows(self):
        return FL.read(self.path, now=self.clock.t)

    def test_an_episode_is_one_line_once_it_has_stayed_clear(self):
        self.rec.update([flag()], "Robo", boot=7, env="FIELD")
        self.clock.t += 4
        self.rec.update([flag()], "Robo")
        self.clock.t += 2
        self.rec.update([], "Robo")              # clears
        self.clock.t += 5
        self.rec.update([flag()], "Robo")        # back within the quiet time: the same episode, raised twice
        self.clock.t += 3
        self.rec.update([flag()], "Robo")
        self.clock.t += 1
        self.rec.update([], "Robo")
        self.assertEqual([r for r in self.rows() if r.get("rule")], [], "nothing written while it may come back")
        self.clock.t += FL.QUIET_S + 1
        self.rec.update([], "Robo")
        eps = [r for r in self.rows() if r.get("rule")]
        self.assertEqual(len(eps), 1)
        self.assertEqual((eps[0]["n"], eps[0]["active_s"], eps[0]["boot"], eps[0]["env"], eps[0]["module"]), (2, 7.0, 7, "FIELD", "FL"))
        self.assertNotIn("_on", eps[0])

    def test_a_watched_day_is_written_once_and_the_simulator_never_reaches_here(self):
        for _ in range(5):
            self.rec.update([], "Robo")
        self.rec.update([], None)
        self.assertEqual([r.get("kind") for r in self.rows()], ["day"])

    def test_closing_writes_what_is_still_open(self):
        self.rec.update([flag()], "Robo")
        self.clock.t += 9
        self.rec.update([flag()], "Robo")
        self.rec.flush()
        self.assertEqual([r["active_s"] for r in self.rows() if r.get("rule")], [9.0])
        self.assertEqual(self.rec.open, {})

    def day(self, i, flags, n=1, ran=FL.ENABLED_S + 1):
        """A watched day ``i`` days after the first, with these flags raised ``n`` times, enabled for ``ran`` s."""
        self.clock.t = T0 + i * DAY
        rec = FL.Recorder(self.path, self.clock)
        for _ in range(int(ran) + 1):
            rec.update([], "Robo", enabled=True)
            self.clock.t += 1
        for _ in range(n):
            rec.update(flags, "Robo")
            self.clock.t += 5
            rec.update([], "Robo")
            self.clock.t += FL.QUIET_S + 1
            rec.update([], "Robo")

    def history(self):
        return FL.flag_history(self.rows(), "Robo", today=time.strftime("%Y%m%d", time.localtime(self.clock.t)))

    def test_new_today(self):
        self.day(0, [])
        self.day(1, [])
        self.day(2, [flag()])
        h = self.history()["dropout|FL"]
        self.assertEqual((h["word"], h["label"], h["counts"]), ("new", "New", [0, 0, 1]))
        self.assertIn("not in the 2 before it", h["text"])

    def test_every_day_it_was_watched(self):
        for i in range(4):
            self.day(i, [flag()], n=2)
        h = self.history()["dropout|FL"]
        self.assertEqual((h["word"], h["label"], h["counts"]), ("every", "Every day", [2, 2, 2, 2]))
        self.assertIn("First on 12-01", h["text"])

    def test_a_quiet_day_counts_and_each_module_is_its_own(self):
        self.day(0, [flag()])
        self.day(1, [])
        self.day(2, [flag(), flag(module="BR")])
        h = self.history()
        self.assertEqual((h["dropout|FL"]["word"], h["dropout|BR"]["word"]), ("again", "new"))
        self.assertEqual(FL.flag_history(self.rows(), "Other"), {})

    def test_a_day_it_only_sat_there_does_not_count(self):
        """Decision 600: two days on the bench, connected and disabled, don't make a flag gone."""
        self.day(0, [])
        self.day(1, [flag()])
        self.day(2, [], ran=0)
        self.day(3, [], ran=5)
        h = self.history()["dropout|FL"]
        self.assertEqual((h["word"], h["counts"]), ("new", [0, 1]))
        self.day(4, [])
        self.day(5, [])
        self.assertEqual(self.history()["dropout|FL"]["word"], "gone")

    def test_a_flag_on_a_disabled_robot_still_counts(self):
        self.day(0, [])
        self.day(1, [flag()], ran=0)
        self.assertEqual(self.history()["dropout|FL"]["counts"], [0, 1])

    def test_a_day_from_before_running_was_kept_counts_as_it_did(self):
        FL._append(self.path, {"t": T0, "robot": "Robo", "kind": "day"})
        self.day(1, [flag()])
        self.assertEqual(self.history()["dropout|FL"]["counts"], [0, 1])

    def test_far_apart_looks_are_not_enabled_time(self):
        for _ in range(5):
            self.rec.update([], "Robo", enabled=True)
            self.clock.t += 60
        self.assertEqual([r["kind"] for r in self.rows()], ["day"])

    def test_old_lines_are_dropped(self):
        self.day(0, [flag()])
        self.clock.t = T0 + (FL.KEEP_DAYS + 5) * DAY
        self.rec = FL.Recorder(self.path, self.clock)
        self.rec.update([], "Robo")
        self.assertTrue(FL.prune(self.path, now=self.clock.t))
        with open(self.path, encoding="utf-8") as fh:
            self.assertEqual(len(fh.readlines()), 1)
        self.assertFalse(FL.prune(self.path, now=self.clock.t))

    # ---- Troubleshoot's outcomes
    def test_the_same_check_failing_again_says_so(self):
        for i in (0, 3, 9):
            self.assertTrue(FL.add_outcome("Robo", "pod_not_moving", "cause", check=2, title="Is its CAN plug seated?",
                                           path=self.out, now=T0 + i * DAY))
        self.assertFalse(FL.add_outcome("Robo", "pod_not_moving", "cause", check=2, title="Is its CAN plug seated?",
                                        path=self.out, now=T0 + 9 * DAY + 60), "the same walk-through, not a second one")
        b = FL.outcomes_for("Robo", "pod_not_moving", path=self.out, now=T0 + 10 * DAY, today="20261211")
        self.assertEqual((b["times"], b["days"]), (3, 3))
        self.assertIn("The same check failed on 3 of those days", b["text"])
        self.assertIn("Is its CAN plug seated?", b["text"])
        self.assertIn("the last on 12-10", b["text"])
        self.assertIsNone(FL.outcomes_for("Other", "pod_not_moving", path=self.out, now=T0 + 10 * DAY))
        self.assertIsNone(FL.outcomes_for("Robo", "wont_drive_straight", path=self.out, now=T0 + 10 * DAY))

    def test_all_clear_each_time_says_the_cause_is_elsewhere(self):
        FL.add_outcome("Robo", "pod_not_moving", "clear", path=self.out, now=T0)
        b = FL.outcomes_for("Robo", "pod_not_moving", path=self.out, now=T0 + DAY)
        self.assertIn("Every check passed each time", b["text"])
        self.assertFalse(FL.add_outcome("Robo", "pod_not_moving", "maybe", path=self.out, now=T0))

    def test_the_server_keeps_an_outcome_by_the_checks_question(self):
        from unittest import mock
        from slothtune import diagnose, server
        sid = next(iter(diagnose.BY_ID))
        real = FL.add_outcome
        here = lambda *a, **k: real(*a, **dict(k, path=self.out))  # noqa: E731
        with mock.patch.object(FL, "add_outcome", side_effect=here):
            with mock.patch.dict(os.environ, {"SLOTHTUNE_UXLOG": "0"}):
                self.assertEqual(server.api_trouble_outcome({"symptom": sid, "outcome": "cause", "check": 0}),
                                 {"ok": True, "kept": False}, "the test suite and scratch copies keep nothing")
            with mock.patch.dict(os.environ, {"SLOTHTUNE_UXLOG": "1"}):
                self.assertEqual(server.api_trouble_outcome({"symptom": sid, "outcome": "cause", "check": 0}), {"ok": True, "kept": True})
                self.assertFalse(server.api_trouble_outcome({"symptom": "no-such", "outcome": "cause"})["ok"])
        row = FL.read(self.out)[-1]
        self.assertEqual((row["symptom"], row["check"], row["title"]), (sid, 0, diagnose.BY_ID[sid]["checks"][0]["q"][:160]))

    def test_the_screens_show_it(self):
        live, trouble = (WEB / "live.js").read_text(encoding="utf-8"), (WEB / "trouble.js").read_text(encoding="utf-8")
        self.assertIn("L.flag_history", live)
        self.assertIn('data-tip="live.flag-kept"', live)
        self.assertIn("/api/trouble/outcome", trouble)
        self.assertIn('data-tip="trouble.before"', trouble)


if __name__ == "__main__":
    unittest.main()
