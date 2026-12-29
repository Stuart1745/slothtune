"""Decision 635: a dropped link is red when the driving felt it, and orange when nothing did."""
import unittest

from slothtune import dslog as D
from slothtune.tests.test_dslog import dslog_bytes, record
from slothtune.tests.test_trend_could_599 import match, only

CUT = "Info Communications Timeout: {} Input Voltage Brownouts: 0."


def session(gap, mode="teleop", said=()):
    """A minute in ``mode`` with one gap of ``gap`` records at 30 s and a lost packet just before it."""
    recs = [record(mode, volts=12.5)] * 1499 + [record(mode, loss=0.2)] + [record(None)] * gap + [record(mode)] * 1500
    s = D.summary(D.read_dslog(dslog_bytes(recs)), list(said), tests=[])
    return s, next(c for c in D.checks(s) if c["id"] == "dslog-drops")


class Felt(unittest.TestCase):
    def test_a_short_one_while_driving_is_orange(self):
        s, c = session(3)
        self.assertEqual((len(s["drops"]), c["level"]), (1, "warn"))
        self.assertIn("1 while enabled", c["title"])
        self.assertIn("The one while enabled was too short to feel", c["why"])

    def test_a_long_one_while_driving_is_red(self):
        _, c = session(6)
        self.assertEqual(c["level"], "fail")
        self.assertNotIn("too short to feel", c["why"])

    def test_a_short_one_the_motors_stopped_with_is_red(self):
        s, c = session(3, said=[(1.0, CUT.format(0)), (31.0, CUT.format(1))])
        self.assertTrue(s["drops"][0]["cut"])
        self.assertEqual(c["level"], "fail")

    def test_the_motors_stopping_at_another_time_is_not_this_drop(self):
        s, c = session(3, said=[(1.0, CUT.format(0)), (50.0, CUT.format(1))])
        self.assertNotIn("cut", s["drops"][0])
        self.assertEqual(c["level"], "warn")

    def test_a_long_one_while_disabled_is_orange(self):
        _, c = session(50, mode="disabled")
        self.assertEqual(c["level"], "warn")
        self.assertNotIn("too short to feel", c["why"])


class AfterTheMatch(unittest.TestCase):
    def row(self, *drops):
        return only([match(i) for i in range(len(drops))], "ds_drop", [{"name": "s", "drops": [d]} for d in drops])

    def test_red_when_one_of_them_was_felt(self):
        short = {"at_s": 5, "length_s": 0.06, "while_enabled": True}
        still = {"at_s": 5, "length_s": 3.0, "while_enabled": False}
        self.assertEqual(self.row(short, still)["level"], "warn")
        self.assertIn("a loose connection often begins like this", self.row(short, still)["what"])
        self.assertEqual(self.row(short, dict(still, while_enabled=True))["level"], "bad")
        self.assertEqual(self.row(short, dict(short, cut=True))["level"], "bad")


if __name__ == "__main__":
    unittest.main()
