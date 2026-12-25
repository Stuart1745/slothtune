"""Decision 423: a checklist step keeps its last 10 verdicts (verdict, when, by, note), so a step that
passed and now fails says so where its state is shown: "Passed 12-03, failing since 12-05". Progress
files from before this still load, and their one verdict is the start of the step's history."""

import json
import os
import tempfile
import time
import unittest
from unittest import mock

from slothtune import progress, session, stages

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def at(month, day, hour=10, minute=0):
    return time.mktime((2026, month, day, hour, minute, 0, 0, 0, -1))


class StepHistory(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(progress, "PATH", os.path.join(self.dir.name, "data", "guide_progress.json"))
        p.start()
        self.addCleanup(p.stop)

    def put(self, verdict, t, sid="sticks", by="day", note=""):
        progress.set_step("Peashooter", sid, verdict, by, note, clock=lambda: t)

    def step(self, sid="sticks", robot="Peashooter"):
        return progress.load(robot)["steps"][sid]

    def write(self, data):
        os.makedirs(os.path.dirname(progress.PATH), exist_ok=True)
        with open(progress.PATH, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    # ---- what is kept
    def test_each_verdict_is_kept_with_when_by_and_note(self):
        self.put("pass", at(12, 3), by="check", note="Every stick moved its axis.")
        self.put("fail", at(12, 5), by="day")
        e = self.step()
        self.assertEqual((e["verdict"], e["by"]), ("fail", "day"), "the newest is still the step's state")
        self.assertEqual(e["history"], [{"verdict": "pass", "t": at(12, 3), "by": "check", "note": "Every stick moved its axis."},
                                        {"verdict": "fail", "t": at(12, 5), "by": "day"}])

    def test_only_the_last_ten_are_kept(self):
        for k in range(14):
            self.put("fail" if k % 2 else "skip", at(12, 1, 8, k), note=f"try {k}")
        h = self.step()["history"]
        self.assertEqual(len(h), progress.HISTORY)
        self.assertEqual([x["note"] for x in h], [f"try {k}" for k in range(4, 14)])

    def test_an_undo_is_kept_as_a_line(self):
        self.put("pass", at(12, 3))
        self.put(None, at(12, 4))
        self.assertEqual([x["verdict"] for x in self.step()["history"]], ["pass", None])
        self.assertNotIn("sticks", progress.step_states(progress.load("Peashooter")))

    def test_each_robot_and_each_step_has_its_own(self):
        self.put("pass", at(12, 3))
        self.put("fail", at(12, 3), sid="health")
        progress.set_step("Black team", "sticks", "fail", "day", clock=lambda: at(12, 4))
        self.assertEqual([x["verdict"] for x in self.step()["history"]], ["pass"])
        self.assertEqual([x["verdict"] for x in self.step("health")["history"]], ["fail"])
        self.assertEqual([x["verdict"] for x in self.step(robot="Black team")["history"]], ["fail"])

    # ---- the regression
    def test_passed_then_failing_says_both_days(self):
        self.put("pass", at(12, 3))
        self.put("fail", at(12, 5))
        self.assertEqual(progress.regression(self.step()), "Passed 12-03, failing since 12-05")

    def test_failing_since_is_the_first_of_the_failures_not_the_newest(self):
        self.put("pass", at(12, 3))
        for day in (5, 6, 8):
            self.put("fail", at(12, day))
        self.assertEqual(progress.regression(self.step()), "Passed 12-03, failing since 12-05")

    def test_it_outlasts_more_failed_runs_than_the_history_holds(self):
        self.put("warn", at(12, 3), note="passed, a little slow")
        for k in range(25):
            self.put("fail", at(12, 5 + k // 6, 9, k), note=f"run {k}")
        e = self.step()
        self.assertEqual(len(e["history"]), progress.HISTORY)
        self.assertEqual(progress.regression(e), "Passed 12-03, failing since 12-05")
        self.assertEqual([x["note"] for x in e["history"]][:3], ["passed, a little slow", "run 0", "run 17"])
        self.assertEqual(e["history"][-1]["note"], "run 24")

    def test_the_newest_pass_is_the_one_named(self):
        for verdict, day in (("pass", 1), ("fail", 2), ("pass", 3), ("fail", 5)):
            self.put(verdict, at(12, day))
        self.assertEqual(progress.regression(self.step()), "Passed 12-03, failing since 12-05")

    def test_two_moments_on_one_day_carry_the_clock(self):
        self.put("pass", at(12, 5, 14, 10))
        self.put("fail", at(12, 5, 15, 40))
        self.assertEqual(progress.regression(self.step()), "Passed 12-05 2:10 PM, failing since 12-05 3:40 PM")

    def test_no_regression_without_a_pass_before_or_when_it_passes_now(self):
        self.put("fail", at(12, 5))
        self.assertIsNone(progress.regression(self.step()), "it never passed")
        self.put("pass", at(12, 6))
        self.assertIsNone(progress.regression(self.step()), "it passes now")
        self.put("skip", at(12, 7))
        self.put("fail", at(12, 8))
        self.assertEqual(progress.regression(self.step()), "Passed 12-06, failing since 12-08", "a skip is not a pass")
        self.put("person", at(12, 9))
        self.assertIsNone(progress.regression(self.step()), "waiting for a person is not failing")
        self.assertIsNone(progress.regression(None))
        self.assertIsNone(progress.regression("fail"))

    # ---- what set the verdict
    def test_a_real_run_adds_to_its_steps_history_with_its_summary(self):
        doc = {"test": "steer_step", "env": "FIELD", "outcome": "DONE", "practice": False}
        with mock.patch.object(progress.time, "time", lambda: at(12, 3)):
            progress.record_run("Peashooter", dict(doc, saved="20261203-100000"), {"score": 100, "summary": "All four settle."}, "a.json")
        with mock.patch.object(progress.time, "time", lambda: at(12, 5)):
            progress.record_run("Peashooter", dict(doc, saved="20261205-100000"), {"score": 60, "summary": "backleft overshoots."}, "b.json")
        e = self.step("steer-floor")
        self.assertEqual([(x["verdict"], x["by"], x["note"]) for x in e["history"]],
                         [("pass", "run", "All four settle."), ("fail", "run", "backleft overshoots.")])
        self.assertEqual(progress.regression(e), "Passed 12-03, failing since 12-05")
        self.assertEqual(progress.load("Peashooter")["runs"]["steer_step/FIELD"]["file"], "b.json", "the newest run, as before")

    def test_a_guide_mark_adds_to_each_of_its_steps(self):
        progress.update("Peashooter", {"hand": "pass"}, clock=lambda: at(12, 3))
        progress.update("Peashooter", {"hand": "fail"}, clock=lambda: at(12, 5))
        for sid in progress.HAND:
            self.assertEqual(progress.regression(self.step(sid)), "Passed 12-03, failing since 12-05", sid)

    def test_a_session_records_checks_are_added_in_order(self):
        evs = [{"kind": "check", "step": "health", "verdict": "pass", "t": at(12, 3), "summary": "No faults."},
               {"kind": "check", "step": "health", "verdict": "fail", "t": at(12, 5), "summary": "A sticky fault."}]
        self.assertTrue(progress.absorb("Peashooter", evs, "s.json"))
        self.assertFalse(progress.absorb("Peashooter", evs, "s.json"), "nothing newer: nothing added twice")
        e = self.step("health")
        self.assertEqual([x["verdict"] for x in e["history"]], ["pass", "fail"])
        self.assertEqual(progress.regression(e), "Passed 12-03, failing since 12-05")

    # ---- files from before
    def test_an_old_entry_with_no_history_still_loads_and_starts_one(self):
        self.write({"Peashooter": {"steps": {"sticks": {"verdict": "pass", "t": at(12, 3), "by": "mark", "note": "ok"}}}})
        self.assertEqual(progress.step_states(progress.load("Peashooter"))["sticks"]["verdict"], "pass")
        self.assertEqual(progress.history(self.step()), [{"verdict": "pass", "t": at(12, 3), "by": "mark", "note": "ok"}])
        self.assertIsNone(progress.regression(self.step()))
        self.put("fail", at(12, 5))
        self.assertEqual(progress.regression(self.step()), "Passed 12-03, failing since 12-05")

    def test_a_run_from_before_steps_were_kept_is_the_start_of_the_history(self):
        self.write({"Peashooter": {"runs": {"steer_step/FIELD": {"score": 100, "file": "old.json", "saved": "20261203-101500"}}}})
        self.assertEqual(progress.step_states(progress.load("Peashooter"))["steer-floor"]["verdict"], "pass")
        doc = {"test": "steer_step", "env": "FIELD", "outcome": "DONE", "practice": False, "saved": "20261205-090000"}
        with mock.patch.object(progress.time, "time", lambda: at(12, 5, 9)):
            progress.record_run("Peashooter", doc, {"score": 40}, "new.json")
        self.assertEqual(progress.regression(self.step("steer-floor")), "Passed 12-03, failing since 12-05")

    def test_a_guide_mark_from_before_times_were_kept_reads_passed_earlier(self):
        self.write({"Peashooter": {"hand": "pass"}})
        progress.update("Peashooter", {"hand": "fail"}, clock=lambda: at(12, 5))
        self.assertEqual(progress.regression(self.step("hand-wheels")), "Passed earlier, failing since 12-05")

    def test_a_damaged_history_does_not_stop_the_file_loading(self):
        self.write({"Peashooter": {"steps": {"sticks": {"verdict": "fail", "t": at(12, 5), "by": "day", "history": "junk"},
                                             "health": {"verdict": "fail", "t": at(12, 5), "by": "day", "history": [3, None]}}}})
        for sid in ("sticks", "health"):
            self.assertEqual(progress.history(self.step(sid)), [{"verdict": "fail", "t": at(12, 5), "by": "day"}], sid)
        self.put("pass", at(12, 6))
        self.assertEqual([x["verdict"] for x in self.step()["history"]], ["fail", "pass"])

    # ---- where the step's state is shown
    def test_the_checklist_gets_the_regression_and_the_last_results_newest_first(self):
        self.put("pass", at(12, 3), by="check", note="Every stick moved its axis.")
        self.put("fail", at(12, 5))
        day = stages.day(None, session.states(None, detail=True, robot="Peashooter"))
        steps = {s["id"]: s for st in day["stages"] for s in st["steps"]}
        self.assertEqual(steps["sticks"]["state"], "fail")
        self.assertEqual(steps["sticks"]["regress"], "Passed 12-03, failing since 12-05")
        self.assertEqual(steps["sticks"]["history"],
                         [{"verdict": "fail", "when": "12-05 10:00 AM", "by": "day", "note": ""},
                          {"verdict": "pass", "when": "12-03 10:00 AM", "by": "check", "note": "Every stick moved its axis."}])
        self.assertIsNone(steps["health"]["regress"])
        self.assertEqual(steps["health"]["history"], [], "one result alone is the state already shown")

    def test_a_step_with_one_result_shows_no_history(self):
        self.put("pass", at(12, 3))
        day = stages.day(None, session.states(None, detail=True, robot="Peashooter"))
        s = next(s for st in day["stages"] for s in st["steps"] if s["id"] == "sticks")
        self.assertEqual((s["regress"], s["history"]), (None, []))

    def test_the_page_shows_it_on_the_step_and_on_a_page_that_covers_it(self):
        with open(os.path.join(WEB, "guide.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("d.regress ?", js, "a tool's step, under On the record")
        self.assertIn("regressed(step)", js, "a page of the Checklist's own, for the steps it covers")
        self.assertIn('data-tip="day.regress"', js)
        self.assertIn("d.history", js)


if __name__ == "__main__":
    unittest.main()
