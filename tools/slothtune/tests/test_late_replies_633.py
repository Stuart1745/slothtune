"""Decision 633: an answer from the robot that comes a moment late does not read as the robot disabled."""
import unittest

from slothtune import dslog as D
from slothtune.tests.test_dslog import dslog_bytes, record


def read(modes):
    return D.read_dslog(dslog_bytes([record(m) for m in modes]))


class LateReplies(unittest.TestCase):
    def test_one_or_two_records_without_an_answer_keep_the_mode(self):
        log = read((["teleop"] * 5 + [None]) * 100 + ["teleop"] * 5 + [None] * 2 + ["teleop"])
        self.assertTrue(all(log["enabled"]) and all(log["connected"]))
        self.assertFalse(any(log["auto"]))

    def test_an_auto_stays_an_auto(self):
        log = read(["auto"] * 5 + [None] + ["auto"] * 5)
        self.assertTrue(all(log["auto"]) and all(log["enabled"]))

    def test_disabled_stays_disabled(self):
        log = read(["disabled"] * 5 + [None] + ["disabled"] * 5)
        self.assertTrue(all(log["connected"]))
        self.assertFalse(any(log["enabled"]))

    def test_a_gap_as_long_as_a_drop_is_left_alone(self):
        log = read(["teleop"] * 5 + [None] * D.MIN_DROP + ["teleop"] * 5)
        self.assertEqual([log["connected"].count(False), log["enabled"].count(False)], [D.MIN_DROP] * 2)

    def test_nothing_is_guessed_across_a_change_or_at_an_end(self):
        for modes in (["teleop", None, "disabled"], ["auto", None, "teleop"], [None, "teleop"], ["teleop", None]):
            self.assertEqual(read(modes)["enabled"][modes.index(None)], False, modes)

    def test_the_enabled_time_is_the_whole_of_it(self):
        s = D.summary(read((["teleop"] * 5 + [None]) * 500 + ["teleop"]), [], tests=[])
        self.assertEqual((s["enabled_s"], s["heard_s"]), (60.0, 60.0))
        self.assertEqual((s["drops"], s["stalls"]), ([], []))


if __name__ == "__main__":
    unittest.main()
