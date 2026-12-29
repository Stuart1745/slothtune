"""Decision 631: what the bus did in Sloth Tune's own tests is not what it does driving."""
import unittest

from slothtune import dslog as D
from slothtune.tests.test_dslog import dslog_bytes, record


def summary(parts, tests=()):
    """``parts``: [(seconds, mode, CAN use)]; ``tests``: [(start, end)] in seconds of the session."""
    recs = [record(mode, can=can, cpu=0.99 if can > 0.9 else 0.5) for s, mode, can in parts for _ in range(int(s * 50))]
    log = D.read_dslog(dslog_bytes(recs))
    began = float(log.get("start") or 0.0)
    s = D.summary(log, (), tests=[(began + a, began + b, "steer_step") for a, b in tests])
    return s, {c["id"]: c for c in D.checks(s)}


# 60 s waiting, 60 s of driving, a 20 s test, 5 s more.
TESTED = [(60, "disabled", 0.42), (60, "teleop", 0.45), (20, "teleop", 0.95), (5, "disabled", 0.42)]


class OwnTests(unittest.TestCase):
    def test_a_saved_test_is_left_out(self):
        s, c = summary(TESTED, [(122, 136)])
        self.assertEqual((s["can_typical_pct"], s["can_p95_pct"], s["cpu_p95_pct"], s["tests_out"]), (45.0, 45.0, 50.0, 1))
        self.assertEqual((c["dslog-can"]["level"], s["judged"]), ("ok", "enabled"))

    def test_one_that_was_not_saved_is_a_note_that_says_so(self):
        s, c = summary(TESTED)
        self.assertEqual((s["can_typical_pct"], s["can_p95_pct"]), (45.0, 95.0))
        self.assertEqual(c["dslog-can"]["level"], "info")
        self.assertIn("Sloth Tune's own tests do that", c["dslog-can"]["why"])

    def test_a_bus_that_is_full_anyway_is_still_said(self):
        s, c = summary([(60, "disabled", 0.42), (60, "teleop", 0.8), (20, "teleop", 0.95)], [(122, 136)])
        self.assertEqual((c["dslog-can"]["level"], c["dslog-can"]["title"]),
                         ("warn", "The CAN bus was 80% busy typically, 80% at worst (95%) while enabled"))

    def test_a_session_of_nothing_but_tests_is_judged_on_the_rest(self):
        s, c = summary([(60, "disabled", 0.42), (30, "teleop", 0.95), (5, "disabled", 0.42)], [(62, 86)])
        self.assertEqual((s["judged"], s["can_typical_pct"], c["dslog-can"]["level"]), ("all", 42.0, "ok"))

    def test_another_sessions_test_changes_nothing(self):
        self.assertEqual(summary(TESTED, [(9000, 9020)])[0], summary(TESTED)[0])


if __name__ == "__main__":
    unittest.main()
