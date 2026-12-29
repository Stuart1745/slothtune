"""Decision 608: a gyro that works and then freezes during a test."""
import random
import unittest

from slothtune import advisor
from slothtune.tests.test_pod_frozen_607 import doc, roll


def run(test="straight", at=1.5, hold=9.0, **kw):
    ch = roll(**kw)
    r = random.Random(3)
    h = [r.gauss(0, 0.05) for _ in ch["t"]]
    k = int(at * 200)
    ch["heading"] = [h[k] if at <= tt < at + hold else x for x, tt in zip(h, ch["t"])]
    return doc(test, ch)


class Froze(unittest.TestCase):
    def test_a_straight_line_is_not_scored_on_it(self):
        rep = advisor.analyze(run())
        self.assertEqual((rep["score"], rep["findings"][0]["code"]), (None, "gyro.froze"))
        self.assertIn("1.5 s into the test", rep["findings"][0]["title"])

    def test_a_test_that_does_not_use_it_only_warns(self):
        d = run("drive_step", sp=True)
        found = [f for f in advisor.analyze(d)["findings"] if f.get("code") == "gyro.froze"]
        self.assertEqual([f["level"] for f in found], ["warn"])

    def test_one_that_comes_back_is_still_named(self):
        self.assertEqual(advisor.gyro_stuck(run(hold=1.2))["code"], "gyro.froze")

    def test_a_short_hold_or_wheels_that_stand_still_say_nothing(self):
        self.assertIsNone(advisor.gyro_stuck(run(hold=0.5)))
        self.assertIsNone(advisor.gyro_stuck(run(pods=[])))
        self.assertIsNone(advisor.gyro_stuck(run(at=99)))

    def test_not_in_the_simulator(self):
        self.assertIsNone(advisor.gyro_stuck(dict(run(), env="SIM")))


if __name__ == "__main__":
    unittest.main()
