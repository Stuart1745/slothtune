"""Decision 305: YAGSL's heading correction in the swerve tuning and the auto-tuning - the heading
test's report, the auto-tuner on the practice model, where the gains are saved, and its place in the
Guide and in Tune everything."""

import os
import re
import unittest

from slothtune import advisor, autotune, contract as C, plant, session, stages, yagslcfg as Y

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
WEB = os.path.join(ROOT, "tools", "slothtune", "web")
JAVA = os.path.join(ROOT, "common", "slothtune", "java", "frc", "lib", "slothtune")


def practice(kP, kI=0.0, kD=0.0):
    ch, meta = plant.heading_hold(kP=kP, kI=kI, kD=kD, surface="floor")
    return {"test": "heading", "env": "FIELD", "channels": ch, "meta": meta, "practice": True}


class Project:
    yagsl_year = 2026

    def __init__(self):
        self.data = {"modules/pidfproperties.json": {"angle": {"p": 0.01, "i": 0, "d": 0, "iz": 0},
                                                     "drive": {"p": 1, "i": 0, "d": 0.4, "iz": 0}},
                     "slothtune.json": {}}


class ReportTest(unittest.TestCase):
    def test_both_jumps_are_read(self):
        jumps = advisor.heading_jumps(practice(0.4, kD=0.01))
        self.assertEqual(len(jumps), 2, "one jump on the way out, one on the way back")
        self.assertAlmostEqual(abs(jumps[0]["size_deg"]), 10, delta=1.5)

    def test_good_gains_say_save(self):
        rep = advisor.analyze(practice(0.4, kD=0.01))
        first = next(f for f in rep["findings"] if f.get("action"))
        self.assertEqual(first["action"]["type"], "save", rep["summary"])
        self.assertTrue(all(t["met"] for t in rep["targets"]))

    def test_a_weak_kp_is_told_to_raise_kp(self):
        rep = advisor.analyze(practice(0.08))
        first = next(f for f in rep["findings"] if f.get("action"))
        self.assertGreater(first["action"]["values"]["Heading/kP"], 0.08, first["title"])

    def test_a_strong_kp_is_told_to_add_kd_first(self):
        rep = advisor.analyze(practice(1.6))
        first = next(f for f in rep["findings"] if f.get("action"))
        self.assertIn("Heading/kD", first["action"]["values"], first["title"])

    def test_the_cost_gets_lower_as_the_gains_get_better(self):
        bad = advisor.analyze(practice(0.08))["cost"]
        good = advisor.analyze(practice(0.4, kD=0.01))["cost"]
        self.assertLess(good, bad)

    def test_a_real_run_with_correction_off_says_so(self):
        r = practice(0.4, kD=0.01)
        r["practice"] = False
        r["meta"]["heading_correction_was_on"] = False
        titles = [f["title"] for f in advisor.analyze(r)["findings"]]
        self.assertIn("Heading correction is off on this robot", titles)

    def test_no_jump_is_no_cost(self):
        r = practice(0.4)
        r["channels"] = dict(r["channels"], target=[0.0] * len(r["channels"]["t"]))
        self.assertIsNone(advisor.analyze(r)["cost"])


class AutoTuneTest(unittest.TestCase):
    def tune(self, **gains):
        runner = autotune.PracticeRunner({"Heading/" + k: v for k, v in gains.items()}, surface="floor")
        t = autotune.HeadingTune(runner)
        t.run()
        return t, runner

    def test_from_too_weak_it_finds_gains_that_meet_every_goal(self):
        t, runner = self.tune(kP=0.15)
        self.assertEqual(t.pods[0].status, "done", t.message)
        self.assertGreater(runner.gains()["Heading/kP"], 0.15)

    def test_from_too_strong_it_adds_kd(self):
        t, runner = self.tune(kP=1.6)
        self.assertEqual(t.pods[0].status, "done", t.message)
        self.assertGreater(runner.gains()["Heading/kD"], 0.0)

    def test_good_gains_finish_in_one_round(self):
        t, _ = self.tune(kP=0.4, kD=0.01)
        self.assertEqual(t.round, 1)
        self.assertEqual(t.state, "finished")

    def test_it_never_touches_the_on_switch(self):
        t, runner = self.tune(kP=0.15)
        self.assertNotIn("Heading/Enabled", t.best_gains())
        self.assertEqual(runner.gains()["Heading/Enabled"], 0.0)

    def test_tune_everything_has_a_heading_stage_after_the_straight_line(self):
        keys = [s["key"] for s in autotune.FullTune.STAGES]
        self.assertIn("heading", keys)
        self.assertEqual(keys.index("heading"), keys.index("straight") + 1)


class Robot:
    """A connected robot for the decision 306 switch: only gains and apply."""

    def __init__(self, enabled=0.0):
        self.g = {"Heading/kP": 0.4, "Heading/Enabled": enabled}
        self.applied = []

    def gains(self):
        return dict(self.g)

    def apply(self, values, reason):
        self.g.update(values)
        self.applied.append((dict(values), reason))


class TuneEverythingSwitch306(unittest.TestCase):
    """306 (Stuart 12-10: "yes and include those in the tune all for the drive train")."""

    def decide(self, straight, heading, runner=None):
        t = autotune.FullTune(runner or Robot())
        t.straight_ok, t.heading_ok = straight, heading
        t._decide_heading_correction()
        return t

    def test_both_passed_turns_it_on(self):
        t = self.decide(True, True)
        self.assertTrue(t.heading_on)
        self.assertEqual(t.runner.g["Heading/Enabled"], 1.0)
        self.assertTrue(t.to_json()["heading_on"])
        self.assertTrue(any("Heading correction is on" in n for n in t.notes))

    def test_a_missed_straight_line_leaves_it_alone(self):
        t = self.decide(False, True)
        self.assertFalse(t.heading_on)
        self.assertEqual(t.runner.applied, [])
        self.assertTrue(any("straight line missed a goal" in n for n in t.notes))

    def test_a_missed_heading_pid_leaves_it_alone(self):
        t = self.decide(True, False)
        self.assertFalse(t.heading_on)
        self.assertTrue(any("heading PID missed a goal" in n for n in t.notes))

    def test_already_on_is_not_applied_again(self):
        t = self.decide(True, True, Robot(enabled=1.0))
        self.assertTrue(t.heading_on)
        self.assertEqual(t.runner.applied, [])

    def test_the_practice_pods_never_turn_it_on(self):
        t = self.decide(True, True, autotune.PracticeRunner({}, surface="floor"))
        self.assertFalse(t.heading_on)
        self.assertEqual(t.runner.gains()["Heading/Enabled"], 0.0)

    def test_an_older_library_without_the_switch_is_left_alone(self):
        r = Robot()
        del r.g["Heading/Enabled"]
        t = self.decide(True, True, r)
        self.assertFalse(t.heading_on)
        self.assertEqual(r.applied, [])

    def test_the_straight_stage_is_judged_on_every_run(self):
        m = autotune.MeasureStage(autotune.PracticeRunner({}, surface="floor"), "straight", runs=3)
        m.round, m.met = 3, [True, True, True]
        self.assertTrue(m.all_met())
        m.met = [True, False, True]
        self.assertFalse(m.all_met())
        m.round, m.met = 3, [True, True]
        self.assertFalse(m.all_met(), "a run that wasn't read isn't a pass")

    def test_the_save_writes_the_switch_only_when_it_turned_it_on(self):
        with open(os.path.join(WEB, "autotune.js"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('...(last.heading_on ? ["Heading/Enabled"] : [])', src)

    def test_a_practice_tune_everything_finishes_with_it_off(self):
        r = autotune.PracticeRunner({}, surface="floor")
        t = autotune.FullTune(r, stage_rounds=2, explore=False, ff_runs=2)
        t.start()
        res = autotune.wait(t, 600)
        self.assertEqual(res["state"], "finished", res["message"])
        self.assertFalse(res["heading_on"])
        self.assertEqual(r.gains()["Heading/Enabled"], 0.0)


class SaveTest(unittest.TestCase):
    def test_the_pid_goes_to_controllerproperties_and_the_switch_to_slothtune_json(self):
        e = {(f, p): v for f, p, v in Y.edits_for_gains(Project(), {
            "Heading/kP": 0.5, "Heading/kI": 0.0, "Heading/kD": 0.02, "Heading/Enabled": 1.0})}
        self.assertEqual(e[("controllerproperties.json", ("heading", "p"))], 0.5)
        self.assertEqual(e[("controllerproperties.json", ("heading", "d"))], 0.02)
        self.assertIs(e[("slothtune.json", ("headingCorrection", "enabled"))], True)

    def test_yagsl_2027_has_no_file_for_the_pid(self):
        p = Project()
        p.yagsl_year = 2027
        p.pidf = p.data["modules/pidfproperties.json"]
        e = Y.edits_for_gains(p, {"Heading/kP": 0.5})
        self.assertEqual(e, [])


class PlacesTest(unittest.TestCase):
    def test_the_test_is_known_on_both_sides(self):
        self.assertIn("heading", C.TESTS)
        with open(os.path.join(JAVA, "SlothTune.java"), encoding="utf-8") as fh:
            self.assertIn('procedures.put("heading", HeadingHoldProcedure::new)', fh.read())

    def test_a_guide_step_after_the_sticks(self):
        ids = [s.id for s in session.STEPS] if hasattr(session, "STEPS") else None
        if ids is not None:
            self.assertEqual(ids[ids.index("sticks") + 1], "heading")
        self.assertEqual(stages.GUIDE["heading"], "testing")
        with open(os.path.join(WEB, "guide.js"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertLess(src.index('id: "sticks"'), src.index('id: "heading"'))

    def test_the_lesson_exists_and_is_in_the_swerve_unit(self):
        with open(os.path.join(WEB, "learn.js"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("heading_correction: {", src)
        self.assertRegex(src, r'"yagsl_compensation", "heading_correction"')
        for key in ("tune.loop.heading", "guide.step.heading"):
            with open(os.path.join(WEB, "tips.js"), encoding="utf-8") as fh:
                self.assertIn(f'"{key}"', fh.read())

    def test_the_straight_line_turns_correction_off_and_puts_it_back(self):
        with open(os.path.join(JAVA, "StraightLineProcedure.java"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertGreaterEqual(len(re.findall(r"applyHeadingCorrection\(", src)), 2)


if __name__ == "__main__":
    unittest.main()
