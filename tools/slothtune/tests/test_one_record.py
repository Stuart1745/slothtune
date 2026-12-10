"""Decision 146: ONE record of what is done for each robot (progress.py ``steps``). A step checked or
marked on the command line, marked on Day, ticked in the Guide, passed by a real run or found by a
tool's own evidence is done in all of them, with one name and one count; files from before it still
read, no recorded pass is lost, and the simulator never ticks a step for the robot."""

import os
import re
import tempfile
import unittest
from unittest import mock

from slothtune import progress, session, setup as SP, stages

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def verdicts(robot):
    return {k: e["verdict"] for k, e in progress.step_states(progress.load(robot)).items()}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(progress, "PATH", os.path.join(self.dir.name, "data", "guide_progress.json"))
        p.start()
        self.addCleanup(p.stop)
        self.sessions = os.path.join(self.dir.name, "sessions")

    def session(self, sim=False, project="Black team", t=1000.0):
        return session.Record.new(project, {"sim": sim}, "pw", folder=self.sessions, clock=lambda: t)


class EveryPlaceWritesTheOneRecord(Base):
    def test_a_session_mark_shows_on_day_in_the_guide_and_on_the_command_line(self):
        rec = self.session()
        rec.verdict("mark", "directions", "pass", clock=lambda: 2000.0, note="all four forward")
        self.assertEqual(verdicts("Black team")["directions"], "pass")
        # The Guide reads its own mark, kept in step.
        self.assertEqual(progress.load("Black team")["directions"], "pass")
        # Day (stages.day over session.states) and the command line (next_step) agree.
        d = stages.day(rec, session.states(rec, detail=True))
        step = next(s for st in d["stages"] for s in st["steps"] if s["id"] == "directions")
        self.assertEqual((step["state"], step["by"]), ("pass", "mark"))
        self.assertNotEqual(session.next_step(rec).id, "directions")

    def test_a_guide_mark_ticks_every_session_step_it_covers(self):
        progress.update("Black team", {"hand": "pass"}, clock=lambda: 50.0)
        self.assertEqual({k: v for k, v in verdicts("Black team").items() if k.startswith("hand")},
                         {"hand-wheels": "pass", "hand-steer": "pass", "hand-gyro": "pass"})
        rec = self.session()
        self.assertEqual(session.states(rec)["hand-gyro"], "pass", "the command line sees the Guide's mark")

    def test_a_day_mark_and_its_undo(self):
        progress.set_step("Black team", "sticks", "pass", "day", clock=lambda: 10.0)
        self.assertEqual(progress.load("Black team")["sticks"], "pass")
        progress.set_step("Black team", "sticks", None, "day", clock=lambda: 20.0)
        self.assertNotIn("sticks", verdicts("Black team"))
        self.assertEqual(progress.load("Black team")["sticks"], "", "the Guide's mark clears with it")

    def test_hand_check_needs_all_three_and_one_failure_fails_it(self):
        for sid in progress.HAND[:2]:
            progress.set_step("Black team", sid, "pass", "check")
        self.assertEqual(progress.load("Black team").get("hand"), "", "two of three is not done")
        progress.set_step("Black team", "hand-gyro", "fail", "check")
        self.assertEqual(progress.load("Black team")["hand"], "fail")
        progress.set_step("Black team", "hand-gyro", "pass", "check")
        self.assertEqual(progress.load("Black team")["hand"], "pass")

    def test_a_real_run_ticks_its_step_by_the_guides_own_rule(self):
        doc = {"test": "steer_step", "env": "BLOCKS", "outcome": "DONE", "practice": False, "saved": "20261125-100000"}
        progress.record_run("Black team", doc, {"score": 80}, "a.json")
        self.assertEqual(verdicts("Black team")["steer-blocks"], "pass", "80 is the Guide's bar on blocks")
        progress.record_run("Black team", dict(doc, env="FIELD"), {"score": 90}, "b.json")
        self.assertEqual(verdicts("Black team")["steer-floor"], "fail")
        straight = dict(doc, test="straight", env="FIELD")
        progress.record_run("Black team", straight, {"score": 100, "measured": {}}, "c.json")
        self.assertEqual(verdicts("Black team")["straight"], "person", "no tape: a person still has to measure")

    def test_the_newest_wins_whoever_set_it(self):
        progress.update("Black team", {"health": "pass"}, clock=lambda: 100.0)
        progress.set_step("Black team", "health", "fail", "check", clock=lambda: 200.0)
        self.assertEqual(verdicts("Black team")["health"], "fail")
        self.assertEqual(progress.load("Black team")["health"], "fail")
        progress.update("Black team", {"health": "pass"}, clock=lambda: 300.0)
        self.assertEqual(verdicts("Black team")["health"], "pass")


class TheSimulatorNeverTicks(Base):
    def test_a_simulator_session_keeps_its_results_to_itself(self):
        rec = self.session(sim=True)
        rec.verdict("mark", "directions", "pass")
        self.assertEqual(verdicts("Black team"), {}, "nothing for the robot")
        self.assertEqual(session.states(rec), {"directions": "pass"}, "the session shows its own practice")
        real = self.session(t=5000.0)
        self.assertNotIn("directions", session.states(real))

    def test_simulator_and_practice_runs_never_tick_a_step(self):
        doc = {"test": "spin", "env": "SIM", "outcome": "DONE", "practice": False, "saved": "20261125-100000"}
        progress.record_run("Black team", doc, {"score": 100}, "a.json")
        progress.record_run("Black team", dict(doc, env="FIELD", practice=True), {"score": 100}, "b.json")
        self.assertNotIn("spin", verdicts("Black team"))


class OldFilesStillRead(Base):
    def test_a_file_from_before_steps_reads_from_the_guides_marks_and_runs(self):
        progress._write({"Black team": {"health": "pass", "hand": "fail", "offsets": "written", "sticks": "pass",
                                        "runs": {"drive_step/FIELD": {"score": 100, "saved": "20261101-120000"}}}})
        v = verdicts("Black team")
        self.assertEqual(v["health"], "pass")
        self.assertEqual([v[s] for s in progress.HAND], ["fail"] * 3)
        self.assertEqual(v["offsets"], "person", "written, not yet checked straight")
        self.assertEqual((v["sticks"], v["drive"]), ("pass", "pass"))
        self.assertEqual(progress.load("Black team")["offsets"], "written", "the Guide's own mark is untouched")

    def test_an_old_session_record_is_copied_in_once_and_never_over_a_newer_mark(self):
        rec = self.session()
        rec.add("check", "battery", clock=lambda: 3000.0, verdict="pass", summary="12.8 V")
        rec.add("mark", "deadman", clock=lambda: 3000.0, verdict="pass", note="held, let go")
        progress.set_step("Black team", "deadman", "fail", "day", clock=lambda: 4000.0)
        self.assertTrue(progress.absorb("Black team", rec.data["events"], "s.json"))
        self.assertFalse(progress.absorb("Black team", rec.data["events"], "s.json"), "only when something is new")
        v = verdicts("Black team")
        self.assertEqual(v["battery"], "pass", "a pass kept only in the session is not lost")
        self.assertEqual(v["deadman"], "fail", "a newer mark on Day stays")
        self.assertEqual(session.states(rec)["battery"], "pass")


class TheRailsAgree(Base):
    def plan(self, status):
        return {"jobs": [SP._job("errors", "Fix", "done"), SP._job("pathplanner", "PP", status)],
                "next": None, "done": 1, "of": 2, "after": None}

    def test_a_tool_job_that_is_a_session_step_reads_its_state(self):
        progress.set_step("Black team", "pathplanner", "pass", "check")
        p = SP.with_steps("config", self.plan("todo"), progress.load("Black team"))
        self.assertEqual(p["jobs"][1]["status"], "done")
        self.assertEqual((p["done"], p["of"]), (2, 2))
        self.assertEqual(SP.steps_found("config", p), [], "a job ticked from the record is not new evidence")

    def test_a_job_its_own_evidence_says_needs_a_fix_stays(self):
        progress.set_step("Black team", "pathplanner", "pass", "check")
        p = SP.with_steps("config", self.plan("attention"), progress.load("Black team"))
        self.assertEqual(p["jobs"][1]["status"], "attention")

    def test_a_tools_own_finding_is_recorded_for_day(self):
        self.assertEqual(SP.steps_found("config", self.plan("done")), ["pathplanner"])


class ThePagesReadTheOneRecord(unittest.TestCase):
    def test_guide_day_and_howto(self):
        guide, howto = read("guide.js"), read("howto.js")
        # A page that is several steps is done when they are, from the record's states.
        self.assertIn("(progress.states || {})[c.id]", guide)
        self.assertIn("setInterval(follow, 5000)", guide)
        # Decision 293: the Checklist (Day and the Guide, one page) starts the session from a button,
        # marks into the record, and folds the terminal away.
        self.assertIn('id="cl-start"', guide)
        self.assertIn('App.api("/api/step"', guide)
        self.assertIn("From a terminal", guide)
        self.assertNotRegex(guide, r'<div class="row small"><code class="day-cmd">')
        self.assertFalse(os.path.exists(os.path.join(WEB, "day.js")), "Day is the Checklist now")
        # How-to: each tool its own switch, off until turned on.
        self.assertIn('localStorage.getItem(KEY + tab) === "on"', howto)
        self.assertIn('prefers-reduced-motion: reduce', howto)

    def test_connect_opens_a_screen_called_connect(self):
        # Decision 154: the stage (and its screen) is "Get connected"; the header's button is Connect.
        self.assertEqual(stages.TOOLS["connect"][0][0], stages.SHORT["connect"])
        self.assertRegex(read("howto.js"), re.escape('config: "Get connected"'))


if __name__ == "__main__":
    unittest.main()
