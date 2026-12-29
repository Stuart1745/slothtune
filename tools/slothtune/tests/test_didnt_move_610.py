"""Decision 610: a robot that didn't move doesn't pass the straight line or the spin on blocks."""
import random
import unittest

from slothtune import advisor
from slothtune.tests.test_pod_frozen_607 import doc


def straight(far, dist=3.0):
    r, n = random.Random(1), 800
    t = [k / 200 for k in range(n)]
    cmd = [1.0 if 0.5 < x < 3.5 else 0.0 for x in t]
    ch = {"t": t, "cmd_vx": cmd, "heading": [r.gauss(0, 0.03) for _ in t], "y": [0.0] * n,
          "x": [far * min(1, max(0, (x - 0.5) / 3)) for x in t]}
    for i in range(4):
        ch[f"m{i}.v"] = [far / 3 * (c > 0) + r.gauss(0, 0.003) for c in cmd]
    return doc("straight", ch, meta={"distance_m": dist})


def spin(share):
    r, n = random.Random(2), 1000
    t = [k / 200 for k in range(n)]
    cmd = [0.0 if x < 0.5 else 2.0 for x in t]
    ch = {"t": t, "cmd_omega": cmd, "heading": [r.gauss(0, 0.03) for _ in t]}
    for i in range(4):
        ch[f"m{i}.v"] = [share * c * 0.4243 + r.gauss(0, 0.003) for c in cmd]
    return doc("spin", ch, env="BLOCKS")


class DidntMove(unittest.TestCase):
    def test_the_straight_line_needs_the_distance(self):
        for far, words in ((0.0, "didn't move"), (0.5, "went"), (-3.0, "went backward"), (float("nan"), "has no position")):
            rep = advisor.analyze(straight(far))
            first = rep["findings"][0]
            self.assertEqual((rep["score"], first["code"]), (None, "straight.short"), far)
            self.assertIn(words, first["title"])
            self.assertNotIn("Straight and true", [f["title"] for f in rep["findings"]])

    def test_a_run_that_went_is_judged_as_before(self):
        for far in (2.4, 3.0):
            self.assertEqual(advisor.analyze(straight(far))["score"], 100, far)

    def test_a_spin_on_blocks_needs_the_wheels(self):
        self.assertEqual(advisor.analyze(spin(1.0))["score"], 100)
        still = advisor.analyze(spin(0.0))
        self.assertLessEqual(still["score"], 50)
        self.assertIn("spin.wheels_short_of_command", [f["code"] for f in still["findings"]])


if __name__ == "__main__":
    unittest.main()
