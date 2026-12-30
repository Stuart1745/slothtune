"""Decision 499: "Communications, but no robot code" asks about the motor controllers first.

In the one real session where the robot code never finished starting, it was setting up controllers
that didn't answer. After the match said so. The Troubleshoot problem it opens did not ask: its first
check, "Is the robot code deployed and running?", was answered No from the log, and its fix was to
deploy again. The code was there, waiting.

The problem now opens with a check for exactly that. In a session where the code never finished
starting and did not crash as it started, the line for controllers that didn't answer is a failure,
which answers that check; in any other session it stays the warning it was, which only suggests.
"""

import unittest

from slothtune import diagnose, dslog as D
from slothtune.tests.test_ds_told_476 import CRASH, NO_ROBOT, TIMED_OUT
from slothtune.tests.test_no_code_486 import STARTING, log_of, never, rio, summary

SHORT = "Controllers answer at startup"
HELD = (" The robot code never finished starting in this session (its own line here), and a start waits for a "
        "controller that doesn't answer: get {} back on the bus before anything else.")
OFTEN = [(0.1, STARTING)] + [(14 + i, TIMED_OUT) for i in range(3)]
ONCE = [(0.1, STARTING), (14, TIMED_OUT)]
ONE = "[Spark Max] IDs: 6, timed out while waiting for Set parameter ID 21: HAL: CAN Receive has Timed Out"
CRASHED = [(1, STARTING), (5, TIMED_OUT), (6, TIMED_OUT), (7, TIMED_OUT), (12, CRASH), (13, NO_ROBOT), (20, STARTING)]
STARTED = log_of(*rio(15), (20, "disabled", {}))
SLOW = log_of(*rio(45), (20, "disabled", {}))


def checks(log, events=()):
    return D.checks(summary(log, events))


def by(log, events=()):
    return {c["id"]: c for c in checks(log, events)}


def problem(log, events=(), sid="no_robot_code"):
    return diagnose.evaluate(sid, net={"checks": checks(log, events)})


class TheLine(unittest.TestCase):
    def test_held_all_session_is_a_failure(self):
        c = by(never(260), OFTEN)["dslog-spark-config"]
        self.assertEqual(c["level"], "fail")
        self.assertTrue(c["why"].endswith(HELD.format("them")), c["why"])
        self.assertEqual(c["why"].count("never finished starting"), 1)

    def test_one_controller_is_it(self):
        c = by(never(260), [(0.1, STARTING)] + [(14 + i, ONE) for i in range(3)])["dslog-spark-config"]
        self.assertEqual(c["level"], "fail")
        self.assertTrue(c["why"].endswith(HELD.format("it")), c["why"])

    def test_code_that_started_keeps_the_warning(self):
        for log in (STARTED, SLOW):
            c = by(log, OFTEN)["dslog-spark-config"]
            self.assertEqual(c["level"], "warn")
            self.assertNotIn("never finished starting", c["why"])

    def test_a_crash_as_it_started_is_the_reason_then(self):
        c = by(never(60), CRASHED)
        self.assertEqual(c["dslog-no-code"]["level"], "fail")
        self.assertIn("It crashed as it started", c["dslog-no-code"]["why"])
        self.assertEqual(c["dslog-spark-config"]["level"], "warn")
        self.assertNotIn("never finished starting", c["dslog-spark-config"]["why"])

    def test_late_once_stays_a_note(self):
        c = by(never(260), ONCE)["dslog-spark-config"]
        self.assertEqual(c["level"], "info")
        self.assertNotIn("never finished starting", c["why"])

    def test_nothing_said_adds_nothing(self):
        self.assertNotIn("dslog-spark-config", by(never(260)))
        D._held_start({}, [])
        D._held_start({"no_code": None, "told": None}, [])


class TheProblem(unittest.TestCase):
    def test_the_check_is_first_and_reads_the_log(self):
        sym = diagnose.BY_ID["no_robot_code"]
        first = sym["checks"][0]
        self.assertEqual((first["short"], first["tier"]), (SHORT, 1))
        self.assertEqual(sym["checks"][1]["short"], "Robot code running")
        self.assertEqual(first["auto"]["net"], ["dslog-spark-config", "robotlog-spark-config"])
        self.assertEqual(first["action"], diagnose.NETCHECK)
        self.assertIn("not by deploying again: the code is already there", first["fix"])
        self.assertIn("can", diagnose.groups("no_robot_code")["devices"])

    def test_the_real_session_opens_on_the_controllers(self):
        r = problem(never(260), OFTEN)
        self.assertEqual(r["first_failing"], 0)
        first, second = r["checks"][0], r["checks"][1]
        self.assertEqual((first["short"], first["auto_answer"]), (SHORT, "no"))
        self.assertEqual(len(first["evidence"]), 1)
        self.assertIn("didn't answer as the code set them up", first["evidence"][0])
        self.assertEqual(second["auto_answer"], "no", "and the code never reporting is still said")

    def test_no_controller_named_opens_on_the_code(self):
        r = problem(never(260))
        self.assertEqual(r["first_failing"], 1)
        self.assertNotIn("auto_answer", r["checks"][0])
        self.assertNotIn("suggest", r["checks"][0])

    def test_a_crash_opens_on_the_code_and_only_suggests_the_controllers(self):
        r = problem(never(60), CRASHED)
        self.assertEqual(r["first_failing"], 1)
        self.assertEqual((r["checks"][0].get("suggest"), r["checks"][0].get("suggest_by")), ("no", "net"))

    def test_a_slow_start_suggests_both(self):
        r = problem(SLOW, OFTEN)
        self.assertIsNone(r["first_failing"])
        for c in r["checks"][:2]:
            self.assertEqual((c.get("suggest"), c.get("suggest_by")), ("no", "net"), c["short"])

    def test_the_other_problems_that_read_the_line_are_answered_too(self):
        for sid, short in (("nothing_moves", "Every SPARK on CAN"), ("pod_not_moving", "Module's controllers on the bus")):
            c = next(x for x in problem(never(260), OFTEN, sid)["checks"] if x["short"] == short)
            self.assertEqual(c.get("auto_answer"), "no", sid)
            c = next(x for x in problem(STARTED, OFTEN, sid)["checks"] if x["short"] == short)
            self.assertEqual((c.get("auto_answer"), c.get("suggest")), (None, "no"), sid)


if __name__ == "__main__":
    unittest.main()
