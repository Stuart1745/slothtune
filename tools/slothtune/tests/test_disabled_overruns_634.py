"""Decision 634: loops that ran late while the robot was disabled are not put on its driving."""
import unittest

from slothtune import dslog as D
from slothtune.tests.test_dslog import dslog_bytes, record

LATE = "Loop time of 0.02s overrun"
PARTS = "\trobotPeriodic(): {:.6f}s\n\tteleopPeriodic(): {:.6f}s\n"


def check(times, on=120, off=80, said=()):
    """``off`` seconds disabled, then ``on`` seconds of teleop."""
    log = D.read_dslog(dslog_bytes([record("disabled")] * (off * 50) + [record("teleop")] * (on * 50)))
    s = D.summary(log, sorted([(t, LATE) for t in times] + list(said)), tests=[])
    return s, next(c for c in D.checks(s) if c["id"] == "dslog-overrun")


class Overruns(unittest.TestCase):
    def test_only_the_ones_while_enabled_are_its_drivings(self):
        s, c = check([1, 2, 3, 100, 150])
        self.assertEqual((s["overruns"], s["overruns_enabled"]), (5, 2))
        self.assertEqual((c["level"], c["title"]),
                         ("warn", "The robot code overran its 20 ms loop 2 times while enabled (1.0 a minute)"))
        self.assertIn("3 more came while disabled, when nothing moves", c["why"])

    def test_all_while_disabled_is_a_loop_that_kept_its_time(self):
        _, c = check([1, 2, 3])
        self.assertEqual((c["level"], c["title"]), ("ok", "The robot code kept its 20 ms loop while enabled"))
        self.assertIn(" 3 came while disabled", c["why"])
        self.assertNotIn("hesitates", c["why"])

    def test_one_told_just_after_the_robot_stopped_was_driving(self):
        log = D.read_dslog(dslog_bytes([record("teleop")] * 1000 + [record("disabled")] * 1000))
        s = D.summary(log, [(20.3, LATE), (21.0, LATE)], tests=[])
        self.assertEqual(s["overruns_enabled"], 1)

    def test_too_little_driving_to_judge_counts_them_all(self):
        s, c = check([1, 2, 83], on=5)
        self.assertIsNone(s["overruns_enabled"])
        self.assertTrue(c["title"].startswith("The robot code overran its 20 ms loop 3 times"))
        self.assertNotIn("while enabled", c["title"])

    def test_the_slow_part_is_the_one_from_the_driving(self):
        said = [(i + 0.1, PARTS.format(0.09, 0.001)) for i in range(1, 9)] + [(100.1 + i, PARTS.format(0.001, 0.03)) for i in range(6)]
        s, c = check(list(range(1, 9)) + [100 + i for i in range(6)], said=said)
        self.assertEqual((s["overrun_steps"]["step"], s["overrun_steps"]["lists"]), ("teleopPeriodic()", 6))
        self.assertIn("teleopPeriodic() was the slowest in 6", c["why"])

    def test_none_at_all_says_nothing_of_disabled(self):
        _, c = check([])
        self.assertEqual(c["level"], "ok")
        self.assertNotIn("disabled", c["why"])


if __name__ == "__main__":
    unittest.main()
