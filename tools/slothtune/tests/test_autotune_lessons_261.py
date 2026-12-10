"""Decision 261 (Stuart 12-07): "when you hover over the auto tune buttons or when you are running an
auto tune I would like to add tool tips and lessons for the algorithms being used with diagrams of how
it works for the students. I would also like tool tips and explanations for the scores when tuning."

Pinned here: the course unit and its drawings, each auto-tune control's tip linking its lesson, the
panel's cards staying readable mid-test, and every round carrying the goals its score was earned on."""

import os
import re
import unittest

from slothtune import advisor
from slothtune import autotune as A

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
# Decision 266 added drive_levels (the three driving levels) after auto_tune.
NEW = ["tune_order", "auto_tune", "drive_levels", "tune_score", "score_noise", "explore_grid", "advice_rules", "model_seed",
       "nelder_mead", "bayes_search"]


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class LessonsTest(unittest.TestCase):
    def test_the_unit_teaches_every_method_with_a_drawing(self):
        learn = read("learn.js")
        unit = re.search(r'id: "autotune", title: "\d+\. [^"]+", lessons: \[([^\]]*)\]', learn)
        self.assertIsNotNone(unit)
        self.assertEqual(re.findall(r'"(\w+)"', unit.group(1)), NEW)
        for k in NEW:
            self.assertIn(f'src: "img/lesson/{k}.svg"', learn, k)
            svg = read(os.path.join("img", "lesson", f"{k}.svg"))
            # The house rules for a drawing: loops (Pause shows its still frame), holds still for reduced
            # motion, says what it shows.
            self.assertIn("prefers-reduced-motion: reduce", svg, k)
            self.assertIn("infinite", svg, k)
            self.assertIn(f'<desc id="{k}-desc">', svg, k)

    def test_every_auto_tune_control_links_its_lesson(self):
        tips = read("tips.js")
        want = {"tune.all": "tune_order", "autotune.smart": "model_seed", "autotune.advice": "advice_rules",
                "autotune.explore": "explore_grid", "autotune.method.avg": "score_noise", "autotune.panel": "auto_tune",
                "autotune.scores": "tune_score", "autotune.round": "tune_score", "tune.score": "tune_score",
                "autotune.progress.smart": "bayes_search", "autotune.progress.explore": "explore_grid",
                "autotune.progress.advice": "advice_rules", "tune.hist-score": "tune_score"}
        for key, lesson in want.items():
            m = re.search(r'^\s+"' + re.escape(key) + r'": \[.*?, "(\w+)"\],?$', tips, re.M | re.S)
            self.assertIsNotNone(m, key)
            self.assertEqual(m.group(1), lesson, key)


class WhileItRunsTest(unittest.TestCase):
    def test_the_panels_cards_open_during_a_round(self):
        learn, at = read("learn.js"), read("autotune.js")
        self.assertIn('busy() && !live && !el.hasAttribute("data-test-locked")', learn)
        for key in ("autotune.progress.${ph}", "autotune.round", "autotune.scores", "autotune.panel"):
            self.assertRegex(at, r'data-tip="' + re.escape(key) + r'"[^>]*data-tip-live', key)

    def test_a_round_says_how_its_score_was_earned(self):
        learn, at, tune = read("learn.js"), read("autotune.js"), read("tune.js")
        self.assertIn("function scoreWhy(T, score)", learn)
        self.assertIn("Learn.scoreWhy(T, x.score)", at)
        self.assertIn("Learn.scoreWhy(T, rep.score)", tune)

    def test_goals_of_matches_the_score(self):
        rep = {"targets": [advisor._grade("settling time", 0.45, 0.30, unit="s"), advisor._grade("overshoot (%)", 3.0, 5.0),
                           advisor._grade("jitter when settled (deg)", float("nan"), 0.15)]}
        got = A.goals_of(rep)
        self.assertEqual(got[0], ["settling time", 0.45, 0.30, False, True, "s"])
        self.assertEqual(got[1][3], True)
        self.assertIsNone(got[2][1], "a value never measured travels as null, not NaN")
        # The page's arithmetic is advisor.score's: 0.30 / 0.45 of a third, a third, none -> 56.
        self.assertEqual(advisor.score(rep["targets"]), 56)

    def test_every_scored_round_carries_its_goals(self):
        r = A.PracticeRunner({"Steer/kP": 0.01, "Steer/kI": 0, "Steer/kD": 0.0, "Steer/IZone": 0, "Steer/RampS": 0},
                             surface="blocks")
        t = A.AutoTune(r, "steer", check_every=0, max_rounds=2, method="smart")
        self.assertEqual(t.progress()["phase"], "smart")
        t.start()
        res = A.wait(t, 120)
        rounds = [x for p in res["pods"] for x in p["rounds"] if x.get("score") is not None]
        self.assertTrue(rounds)
        for x in rounds:
            self.assertEqual(len(x["goals"]), 5, "steering's five goals")


if __name__ == "__main__":
    unittest.main()
