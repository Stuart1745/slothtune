"""The run score (advisor.score, decision 180): each goal's share earned by how close it came, so a
run that improves without meeting a new goal still scores higher (Black team 12-03: "0, 20, 40 isn't
useful"), and 100 only when every goal is met."""

import unittest

from slothtune import advisor


def goal(value, target, lower=True):
    met = value is not None and value == value and (value <= target if lower else value >= target)
    return {"name": "g", "value": value, "target": target, "met": met, "lower_is_better": lower}


class ScoreTest(unittest.TestCase):
    def test_partial_credit_by_how_close(self):
        # Black team's run at 17:58:41: rise 0.154 s (0.12), overshoot met, settle 0.525 s (0.3),
        # small-step error 1.75 deg (0.75), jitter met. Two of five met used to be 40.
        gs = [goal(0.154, 0.12), goal(3.8, 5), goal(0.525, 0.3), goal(1.75, 0.75), goal(0.035, 0.25)]
        s = advisor.score(gs)
        self.assertEqual(s, round(100 * (0.12 / 0.154 + 1 + 0.3 / 0.525 + 0.75 / 1.75 + 1) / 5))
        self.assertGreater(s, 40)
        # Closer on one goal, still not met: a higher score, which the old count never showed.
        better = list(gs)
        better[3] = goal(1.0, 0.75)
        self.assertGreater(advisor.score(better), s)

    def test_a_higher_is_better_goal(self):
        self.assertEqual(advisor.score([goal(30, 60, lower=False)]), 50)

    def test_100_only_when_every_goal_is_met(self):
        self.assertEqual(advisor.score([goal(1, 2), goal(3, 4)]), 100)
        # Missed by a hair: rounds to 100, shown as 99, so "meets every goal" stays exact.
        self.assertEqual(advisor.score([goal(1, 2)] * 9 + [goal(0.2501, 0.25)]), 99)

    def test_never_reached_earns_nothing(self):
        self.assertEqual(advisor.score([goal(float("nan"), 0.12), goal(float("inf"), 0.3)]), 0)
        self.assertEqual(advisor.score([goal(None, 0.12)]), 0)

    def test_no_goals_no_score(self):
        self.assertIsNone(advisor.score([]))


if __name__ == "__main__":
    unittest.main()
