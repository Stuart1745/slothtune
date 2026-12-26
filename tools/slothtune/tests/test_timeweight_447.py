"""Decision 447: statistics weighted by time, not by sample count (timeweight.py), and the frame budget's
CAN use read that way. AdvantageKit logs a value only when it changes, so a busy second has many samples
and a steady ten seconds has one."""

import unittest

from slothtune import canbudget, timeweight as TW


class HeldTest(unittest.TestCase):
    def test_each_sample_counts_for_as_long_as_it_was_held(self):
        self.assertEqual(TW.held([(0.0, 1.0), (10.0, 5.0), (11.0, 2.0)], end=12.0), [(1.0, 10.0), (5.0, 1.0), (2.0, 1.0)])

    def test_the_last_sample_has_no_length_without_an_end(self):
        self.assertEqual(TW.held([(0.0, 1.0), (10.0, 5.0)]), [(1.0, 10.0)])
        self.assertEqual(TW.held([(3.0, 1.0)]), [])
        self.assertEqual(TW.held([]), [])

    def test_only_the_time_inside_the_spans_counts(self):
        got = TW.held([(0.0, 1.0), (10.0, 5.0)], spans=[(4.0, 6.0), (8.0, 15.0)])
        self.assertEqual(got, [(1.0, 4.0), (5.0, 5.0)], "the value going into a span is the one before it")

    def test_what_is_not_a_number_is_skipped_and_order_does_not_matter(self):
        got = TW.held([(10.0, 5.0), (0.0, 1.0), (4.0, None), (5.0, float("nan")), (6.0, True)], end=11.0)
        self.assertEqual(got, [(1.0, 10.0), (5.0, 1.0)])

    def test_the_typical_value_is_where_the_time_went(self):
        pairs = TW.held([(0.0, 30.0)] + [(10.0 + i / 50.0, 80.0) for i in range(50)], end=11.0)
        self.assertEqual(TW.percentile(pairs, 0.5), 30.0, "ten seconds at 30 outweigh fifty samples at 80")
        self.assertEqual(TW.percentile(pairs, 0.95), 80.0)
        self.assertAlmostEqual(TW.mean(pairs), (30.0 * 10 + 80.0 * 1) / 11, places=6)
        self.assertIsNone(TW.percentile([], 0.5))
        self.assertIsNone(TW.mean([]))

    def test_a_signal_logged_every_loop_reads_as_before(self):
        vals = [float(v) for v in (3, 1, 4, 1, 5, 9, 2, 6, 5, 3)]
        pairs = TW.held([(i * 0.02, v) for i, v in enumerate(vals)], end=len(vals) * 0.02)
        self.assertEqual(TW.percentile(pairs, 0.5), sorted(vals)[4])


class FrameBudgetTest(unittest.TestCase):
    def test_can_use_is_typical_by_time(self):
        util = [(0.0, 0.30)] + [(10.0 + i / 50.0, 0.80) for i in range(50)]
        got = canbudget.read({canbudget.UTIL: util}, ph=[(0.0, 11.0, "teleop")])["measured"]
        self.assertEqual((got["median"], got["p95"], got["max"], got["enabled"]), (30.0, 80.0, 80.0, True))

    def test_only_the_enabled_time_counts(self):
        util = [(0.0, 0.90), (20.0, 0.30), (30.0, 0.50)]
        got = canbudget.read({canbudget.UTIL: util}, ph=[(0.0, 20.0, "disabled"), (20.0, 40.0, "auto")])["measured"]
        self.assertEqual((got["median"], got["max"]), (30.0, 50.0), "ten seconds at 30, ten at 50, none at 90")

    def test_a_log_never_enabled_still_has_numbers(self):
        got = canbudget.read({canbudget.UTIL: [(0.0, 0.20), (5.0, 0.40), (6.0, 0.40)]}, ph=[(0.0, 6.0, "disabled")])["measured"]
        self.assertEqual((got["median"], got["enabled"]), (20.0, False))


if __name__ == "__main__":
    unittest.main()
