"""Decisions 266-269 (Stuart 12-07): "for testing and auto tuning for all tuning checks I want to make sure
that we check for both small light changes normal driving and flat out driving".

266 the three levels (gentle, normal, flat out); 267 flat out on the floor up to 4.1 m/s, as far as the
clear floor allows (the robot side: DriveStepProcedure, SlothTune; pinned in test_ux_live157 and
test_our_robot_changes); 268 an auto-tune round = 3 runs at each level; 269 each level judges its own
goals, no goal passes unmeasured, steering, drive, spin, straight and the path get levels, the
feedforward ramp reaches flat out, slip and backlash stay one size, and the Tuning tab picks the level."""

import math
import os
import re
import unittest

from slothtune import advisor, autotune as A, levels as LV, rehearse, testplan

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAINS = {"Steer/kP": 0.01, "Steer/kI": 0.0, "Steer/kD": 0.0, "Drive/kP": 0.002, "Drive/kI": 0.0, "Drive/kD": 0.0}


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def practice(test, level, surface="floor"):
    doc, _, _ = A.PracticeRunner(GAINS, surface=surface).run(test, {"level": level})
    return doc


class LevelsTest(unittest.TestCase):
    def test_words_and_parsing(self):
        self.assertEqual(LV.parse(None), LV.ALL)
        self.assertEqual(LV.parse("all"), (0, 1, 2))
        self.assertEqual(LV.parse([2, "gentle", 2]), (0, 2))
        self.assertEqual(LV.parse("flat out"), (2,))
        self.assertEqual(LV.as_level("Flat_out"), 2)
        self.assertEqual(LV.as_level(True), LV.NORMAL)   # a stray boolean is no level
        self.assertEqual(LV.word(0), "Gentle")

    def test_a_runs_level_is_the_robots_record_then_what_was_asked(self):
        self.assertEqual(LV.of({"meta": {"level": 2.0}, "args": {"level": 0}}), 2)
        self.assertEqual(LV.of({"args": {"level": 0}}), 0)
        self.assertEqual(LV.of({}), LV.NORMAL)
        # Before the levels, steering's Steps picked the same sizes.
        self.assertEqual(LV.of({"test": "steer_step", "args": {"pattern": 1}}), LV.GENTLE)
        self.assertEqual(LV.of({"test": "steer_step", "args": {"pattern": 2}}), LV.FLAT_OUT)

    def test_which_tests_take_a_level(self):
        for t in ("steer_step", "drive_step", "spin", "straight", "maneuver"):
            self.assertEqual(LV.args_for(t, 0), {"level": 0})
        for t in ("slip", "drive_backlash"):
            self.assertEqual(LV.args_for(t, 2), {})            # a limit and a gap: one size
        self.assertEqual(LV.args_for("drive_ff", 2), {"level": 2})   # the ramp up to flat out
        self.assertEqual(LV.args_for("drive_ff", 0), {})

    def test_combined_score_is_99_until_every_level_meets_every_goal(self):
        self.assertEqual(LV.combine([100, 100, 100]), 100)
        self.assertEqual(LV.combine([100, 100, 97]), 99)
        self.assertEqual(LV.combine([100, 90, 80]), 90)
        self.assertEqual(LV.combine([100, None, 100]), 99)
        self.assertIsNone(LV.combine([None]))

    def test_the_practice_pods_run_the_robots_sizes(self):
        self.assertEqual(rehearse.STEER_LEVELS[0], testplan.STEER_PATTERNS[1])
        self.assertEqual(rehearse.STEER_LEVELS[1], testplan.STEER_PATTERNS[0])
        self.assertEqual(rehearse.STEER_LEVELS[2], testplan.STEER_PATTERNS[2])
        self.assertEqual(max(abs(v) for v in rehearse.DRIVE_LEVELS[2]), 4.1)


class GradingTest(unittest.TestCase):
    @staticmethod
    def names(rep):
        return [t["name"] for t in rep["targets"]]

    def test_steering_gentle_judges_the_small_corrections_only(self):
        rep = advisor.analyze(practice("steer_step", 0), GAINS)
        self.assertEqual(rep["level"], 0)
        names = self.names(rep)
        self.assertIn("small-step error (deg)", names)
        self.assertFalse(any("rise" in n or "settling" in n for n in names))

    def test_steering_flat_out_judges_the_big_swing_with_longer_goals(self):
        rep = advisor.analyze(practice("steer_step", 2), GAINS)
        by = {t["name"]: t for t in rep["targets"]}
        self.assertNotIn("small-step error (deg)", by)
        self.assertIn("big-swing rise time", by)
        normal = advisor.STEER_TARGETS
        # About 170/90 of the normal goal (the measured swing starts where the wheel sits, a little off 0).
        stretch = by["big-swing rise time"]["target"] / normal["large_rise_s"]
        self.assertTrue(1.8 <= stretch <= 2.0, stretch)
        self.assertGreater(by["settling time"]["target"], normal["settle_s"])

    def test_normal_steering_judges_every_goal(self):
        rep = advisor.analyze(practice("steer_step", 1), GAINS)
        self.assertEqual(len(rep["targets"]), 5)

    def test_no_goal_passes_without_being_measured(self):
        # Small steps only, but run as normal (no level): rise and settle are "never", not "0 ms, met".
        doc = practice("steer_step", 0)
        doc["meta"].pop("level")
        doc.pop("args", None)
        rep = advisor.analyze(doc, GAINS)
        rise = next(t for t in rep["targets"] if "rise" in t["name"])
        self.assertFalse(rise["met"])
        self.assertTrue(math.isinf(rise["value"]))

    def test_drive_flat_out_is_judged_on_the_top_speed_reached(self):
        rep = advisor.analyze(practice("drive_step", 2), GAINS, drive_kind="vortex")
        names = self.names(rep)
        self.assertIn("top speed reached (fraction)", names)
        self.assertNotIn("steady speed error (fraction)", names)
        reached = next(t for t in rep["targets"] if t["name"] == "top speed reached (fraction)")
        self.assertFalse(reached["lower_is_better"])
        self.assertTrue(0 < reached["value"] <= 1.05)
        # The speed advice (measure the feedforward, the kV misfit) is about holding a speed, not about
        # a wheel at the end of its battery.
        self.assertFalse(any("Holds speed" in f["title"] for f in rep["findings"]))

    def test_drive_gentle_keeps_every_goal_with_a_floor_under_the_error(self):
        rep = advisor.analyze(practice("drive_step", 0), GAINS, drive_kind="vortex")
        self.assertIn("steady speed error (fraction)", self.names(rep))
        self.assertEqual(advisor.GENTLE_SSE_MPS, 0.02)


class AutoTuneTest(unittest.TestCase):
    def test_a_round_runs_each_level_and_scores_their_average(self):
        runner = A.PracticeRunner(GAINS, surface="floor")
        t = A.AutoTune(runner, "steer", max_rounds=1, check_every=0, repeats=1, method="advice", levels="all")
        t.run()
        self.assertEqual(runner.runs, 3)
        p = t.pods[0]
        entry = p.rounds[0]
        self.assertEqual([q["level"] for q in entry["levels"]], [0, 1, 2])
        self.assertEqual(entry["score"], LV.combine([q["score"] for q in entry["levels"]]))
        self.assertIn(entry["advice_level"], (0, 1, 2))
        self.assertEqual(t.to_json()["levels"], [0, 1, 2])

    def test_three_runs_at_each_level_is_nine_a_round(self):
        runner = A.PracticeRunner(GAINS, surface="floor")
        t = A.AutoTune(runner, "drive", max_rounds=1, check_every=0, repeats=3, method="advice", levels="all")
        t.run()
        self.assertEqual(runner.runs, 9)
        self.assertEqual([len(q["scores"]) for q in t.pods[0].rounds[0]["levels"]], [3, 3, 3])

    def test_without_levels_a_round_is_as_before(self):
        runner = A.PracticeRunner(GAINS, surface="floor")
        t = A.AutoTune(runner, "steer", max_rounds=1, check_every=0, repeats=1, method="advice")
        t.run()
        self.assertEqual(runner.runs, 1)
        self.assertNotIn("levels", t.pods[0].rounds[0])

    def test_tune_everything_passes_the_levels_down(self):
        self.assertEqual([s["title"] for s in A.FullTune.STAGES if s.get("measure") in ("spin", "straight")],
                         ["Spin in place (2 runs at each level)", "Straight line (3 runs at each level)"])
        m = A.MeasureStage(A.PracticeRunner(GAINS), "spin", runs=2, levels="all")
        self.assertEqual(m.max_rounds, 6)
        self.assertEqual(A.MeasureStage(A.PracticeRunner(GAINS), "slip", runs=3, levels="all").max_rounds, 3)
        self.assertTrue(A.FeedforwardTune(A.PracticeRunner(GAINS), runs=1, flat_out=True).flat_out)

    def test_the_test_bar_knows_flat_outs_speed(self):
        from slothtune import robotrepo, server, yagslcfg
        robot = os.path.join(robotrepo.ROBOTS, "Black team")
        if not os.path.isdir(robot):
            self.skipTest("no robots here")
        s = server.Session()
        s.project = yagslcfg.Project(robot)
        self.assertEqual(s.flat_out_cap(), 4.1)   # decision 267: maxSpeedCapMps 4.1, the robot's MAX_SPEED 4.1
        targets = testplan.plan("drive_step", {"level": 2}, "FIELD", 4.1, True, space_m=6.0)["targets"]
        self.assertTrue(3.0 < targets[0] < 4.1, targets)   # sized to 6 m of clear floor

    def test_the_server_runs_all_three_unless_asked(self):
        src = read(PKG, "server.py")
        self.assertEqual(src.count('levels=body.get("levels", "all")'), 2)


class PageTest(unittest.TestCase):
    def test_the_tuning_tab_picks_the_level_and_shows_each(self):
        js = read(WEB, "tune.js")
        self.assertIn('<select id="level"><option value="all">All three levels</option>', js)
        self.assertIn('const LEVELED_LOOPS = ["steer", "drive", "spin", "straight"]', js)
        self.assertIn("showLevels(docs)", js)
        self.assertNotIn("{ pattern }", js)   # the level picks steering's steps now

    def test_the_auto_tune_dialog_sends_the_levels(self):
        js = read(WEB, "autotune.js")
        self.assertIn("levels: lvPick", js)
        self.assertIn('data-tip="autotune.levels"', js)
        self.assertIn("Tick at least one driving level.", js)

    def test_every_level_tip_links_its_lesson(self):
        tips = read(WEB, "tips.js")
        for key in ("tune.level", "autotune.levels") + tuple(f"{a}.level.{k}" for a in ("tune", "autotune")
                                                              for k in ("gentle", "normal", "flat_out")):
            m = re.search(r'"%s": \[(.*)\],\n' % re.escape(key), tips)
            self.assertTrue(m, key)
            self.assertIn('"drive_levels"', m.group(1), key)

    def test_the_lesson_and_its_drawing(self):
        learn = read(WEB, "learn.js")
        self.assertIn('"auto_tune", "drive_levels", "tune_score"', learn)
        self.assertIn('src: "img/lesson/drive_levels.svg"', learn)
        svg = read(WEB, "img", "lesson", "drive_levels.svg")
        self.assertIn("prefers-reduced-motion", svg)
        self.assertIn('viewBox="0 0 520 444"', svg)


if __name__ == "__main__":
    unittest.main()
