"""Decision 632: loops that ran late during a Sloth Tune test are not put on the robot code."""
import unittest

from slothtune import dslog as D
from slothtune.tests.test_dslog import dslog_bytes, record

LATE = "Loop time of 0.02s overrun"


def check(times, tests=((100, 110),), seconds=200):
    log = D.read_dslog(dslog_bytes([record("teleop")] * (seconds * 50)))
    began = float(log.get("start") or 0.0)
    s = D.summary(log, [(t, LATE) for t in times], tests=[(began + a, began + b, "drive_step") for a, b in tests])
    return s, next(c for c in D.checks(s) if c["id"] == "dslog-overrun")


class Overruns(unittest.TestCase):
    def test_a_tests_own_are_set_apart(self):
        s, c = check([20, 50, 101, 105, 109])
        self.assertEqual((s["overruns"], s["overruns_in_tests"]), (2, 3))
        self.assertTrue(c["title"].startswith("The robot code overran its 20 ms loop 2 times"))
        self.assertIn("3 more came during Sloth Tune's own tests and are not counted", c["why"])

    def test_only_a_tests_own_is_a_loop_that_kept_its_time(self):
        s, c = check([103])
        self.assertEqual((c["level"], c["title"]), ("ok", "The robot code kept its 20 ms loop while enabled"))
        self.assertIn("1 more came during Sloth Tune's own tests and is not counted", c["why"])

    def test_the_rate_is_over_the_time_outside_the_tests(self):
        s, c = check([5, 10, 15, 20], tests=((60, 190),), seconds=200)
        self.assertEqual(s["alone_s"], 64.0)
        self.assertIn("(3.8 a minute)", c["title"])

    def test_with_no_test_nothing_is_said_of_them(self):
        s, c = check([20, 105], tests=())
        self.assertEqual((s["overruns"], s["overruns_in_tests"]), (2, 0))
        self.assertNotIn("Sloth Tune's own tests", c["why"])


if __name__ == "__main__":
    unittest.main()
