"""Decision 486: a session where the robot code never finished starting is the one to read.

The roboRIO answers the Driver Station before the robot code does, and sends its battery reading with or
without robot code. From there to the code's first report took 10 to 17 s in the 30 real starts on this
laptop. In the newest real session it never came: for 260 s the code was setting up controllers that
didn't answer, the Driver Station showed No Robot Code, and the robot was switched off.

The link check, Troubleshoot and After the match all skipped that session, because it "never heard the
robot" (no robot mode in any record), and showed the session before it instead. The same rule hid a crash
loop: fourteen real sessions of about 15 s, each a start that crashed.

A simulator is not that: its battery reads one number all session.
"""

import os
import tempfile
import unittest

from slothtune import activity as A, diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import CRASH, NO_ROBOT, TIMED_OUT
from slothtune.tests.test_dslog import dsevents_bytes, dslog_bytes, record

STARTING = "********** Robot program starting **********"
NEVER = {"s": 260.1, "never": True, "starts": 1}


def recs(*parts):
    """``(seconds, mode, {record's own})`` after each other. ``mode`` None: no robot code reporting."""
    out = []
    for secs, mode, more in parts:
        out += [record(mode, **more) for _ in range(int(round(secs / D.PERIOD)))]
    return out


def rio(seconds, mode=None):
    """A real roboRIO answering for ``seconds``: its battery reading moves a little, as a real one does."""
    return [(0.5, mode, dict(volts=(12.30, 12.34)[i % 2])) for i in range(int(seconds * 2))]


def log_of(*parts):
    return D.read_dslog(dslog_bytes(recs(*parts)))


def never(seconds=60):
    return log_of(*rio(seconds))


def summary(log, events=()):
    return D.summary(log, list(events), "2026_12_07 17_30_56 Mon", tests=[])


class Starting(unittest.TestCase):
    def test_a_start_as_long_as_the_real_ones_is_just_a_start(self):
        self.assertEqual(D.starting(log_of(*rio(15), (20, "disabled", {}))), (15.0, None))
        self.assertEqual(D.starting(log_of(*rio(29.5), (20, "disabled", {}))), (29.5, None))

    def test_code_that_never_reported(self):
        self.assertEqual(D.starting(never(), [(0.3, STARTING)]), (60.0, {"s": 60.0, "never": True, "starts": 1}))

    def test_code_that_took_far_too_long(self):
        self.assertEqual(D.starting(log_of(*rio(45), (20, "disabled", {}))), (45.0, {"s": 45.0, "never": False, "starts": 0}))

    def test_a_simulator_is_not_a_roborio_without_code(self):
        """Five real sessions: 12.0 V in every record for up to 13 minutes, and never a mode."""
        self.assertEqual(D.starting(log_of((60, None, dict(volts=12.0)))), (None, None))

    def test_nothing_at_the_other_end(self):
        self.assertEqual(D.starting(log_of((60, None, dict(volts=0.0)))), (None, None))

    def test_code_already_running_when_the_driver_station_connected(self):
        self.assertEqual(D.starting(log_of((20, "disabled", {}))), (None, None))

    def test_only_the_time_the_roborio_answered_counts(self):
        self.assertEqual(D.starting(log_of((10, None, dict(volts=0.0)), *rio(40)))[0], 40.0)

    def test_no_code_later_in_a_session_is_not_a_start(self):
        """A deploy stops the code for about 13 s at the end of many real sessions."""
        self.assertEqual(D.starting(log_of((20, "disabled", {}), *rio(40))), (None, None))


class Summary(unittest.TestCase):
    def test_the_summary_has_both(self):
        s = summary(never(), [(0.3, STARTING)])
        self.assertEqual((s["heard_s"], s["starting_s"], s["no_code"]), (0.0, 60.0, {"s": 60.0, "never": True, "starts": 1}))
        ok = summary(log_of(*rio(15), (20, "disabled", {})))
        self.assertEqual((ok["heard_s"], ok["starting_s"], ok["no_code"]), (20.0, 15.0, None))

    def test_which_sessions_without_code_say_something(self):
        self.assertTrue(D.says_without_code(summary(never())))
        self.assertTrue(D.says_without_code(summary(never(15), [(12, CRASH), (13, NO_ROBOT)])), "a start that crashed")
        self.assertFalse(D.says_without_code(summary(never(15))), "the Driver Station closed before the code was up")
        self.assertFalse(D.says_without_code(summary(log_of((60, None, dict(volts=12.0))), [(12, CRASH), (13, NO_ROBOT)])),
                         "a simulator")
        self.assertFalse(D.says_without_code(summary(log_of(*rio(45), (20, "disabled", {})))), "it heard the robot: read as ever")
        self.assertFalse(D.says_without_code(None))


class Checks(unittest.TestCase):
    def by(self, log, events=()):
        return {c["id"]: c for c in D.checks(summary(log, events))}

    def test_the_real_session(self):
        by = self.by(never(260), [(0.1, STARTING)] + [(14 + i, TIMED_OUT) for i in range(3)])
        c = by["dslog-no-code"]
        self.assertEqual((c["level"], c["group"]), ("fail", D.GROUP))
        self.assertEqual(c["title"], "The robot code never finished starting: 260 s of No Robot Code in the Driver Station's log")
        self.assertTrue(c["why"].startswith("In the session 2026_12_07 17_30_56 Mon, the roboRIO answered the Driver Station "
                                            "for 260 s and the robot code never reported"))
        self.assertIn("SPARK Flex 1, SPARK MAX 2 and SPARK MAX 4 didn't answer as the code set them up", c["why"])
        self.assertIn("can hold the start for minutes", c["why"])
        self.assertNotIn("don't say why", c["why"])
        self.assertEqual(by["dslog-spark-config"]["level"], "fail", "and the controllers have their own line (499)")

    def test_nothing_is_said_of_a_link_or_a_loop_that_never_ran(self):
        by = self.by(never())
        self.assertEqual((by["dslog-drops"]["level"], by["dslog-drops"]["title"]),
                         ("info", "The Driver Station's log heard the roboRIO, never the robot code"))
        self.assertNotIn("dslog-overrun", by, "no code ran: it kept no loop")
        self.assertIn("dslog-overrun", self.by(log_of(*rio(15), (20, "disabled", {}))))

    def test_with_nothing_said_it_says_where_to_look(self):
        why = self.by(never())["dslog-no-code"]["why"]
        self.assertIn("The Driver Station's messages don't say why.", why)
        self.assertIn("deploy again", why)

    def test_a_start_that_crashed_again_and_again(self):
        why = self.by(never(), [(1, STARTING), (12, CRASH), (13, NO_ROBOT), (20, STARTING), (40, STARTING)])["dslog-no-code"]["why"]
        self.assertIn("The robot program started 3 times in that time", why)
        self.assertIn("It crashed as it started", why)
        self.assertNotIn("don't say why", why)

    def test_a_slow_start_is_a_warning(self):
        c = self.by(log_of(*rio(45), (20, "disabled", {})))["dslog-no-code"]
        self.assertEqual((c["level"], c["title"]), ("warn", "The robot code took 45 s to start in the Driver Station's log"))

    def test_a_start_like_any_other_says_nothing(self):
        self.assertNotIn("dslog-no-code", self.by(log_of(*rio(15), (20, "disabled", {}))))
        self.assertNotIn("dslog-no-code", self.by(log_of((60, None, dict(volts=12.0)))))


class TheNewestSession(unittest.TestCase):
    OLDER = "2026_10_16 09_00_00 Fri"
    NEWER = "2026_10_17 10_05_33 Sat"

    def latest(self, newer, events=()):
        with tempfile.TemporaryDirectory() as d:
            for name, r in ((self.OLDER, recs((20, "disabled", {}))), (self.NEWER, newer)):
                with open(os.path.join(d, name + ".dslog"), "wb") as fh:
                    fh.write(dslog_bytes(r))
            if events:
                with open(os.path.join(d, self.NEWER + ".dsevents"), "wb") as fh:
                    fh.write(dsevents_bytes(list(events)))
            s = D.latest_summary([d])
            rows = [got["name"] for _, got in PM._ds_summaries(D.find_logs([d]))]
        return s["name"], rows

    def test_the_one_where_the_code_never_started_is_read(self):
        self.assertEqual(self.latest(recs(*rio(60))), (self.NEWER, [self.NEWER, self.OLDER]))

    def test_a_start_that_crashed_is_read_by_the_link_check_and_is_no_row(self):
        """The Driver Station began a new 15 s log for each start of a real crash loop: fourteen rows would bury the rest."""
        self.assertEqual(self.latest(recs(*rio(15)), [(12, CRASH), (13, NO_ROBOT)]), (self.NEWER, [self.OLDER]))

    def test_the_rest_are_passed_over_as_before(self):
        for newer in (recs(*rio(15)), recs((60, None, dict(volts=12.0))), recs((60, None, dict(volts=0.0)))):
            self.assertEqual(self.latest(newer), (self.OLDER, [self.OLDER]))


class AfterTheMatch(unittest.TestCase):
    def gone(self, name, **more):
        return session(name, heard_s=0.0, enabled_s=0.0, **more)

    def test_which_sessions_stand_for_a_match(self):
        self.assertTrue(PM._ds_counts(session("a")))
        self.assertTrue(PM._ds_counts(self.gone("b", starting_s=260.1, no_code=NEVER)))
        self.assertFalse(PM._ds_counts(self.gone("c", starting_s=15.0, no_code=None)))
        self.assertFalse(PM._ds_counts(None))

    def test_the_session_is_a_row_and_the_trouble_is_first(self):
        got = PM.ds_only(9990, 5, [(3000.0, self.gone("c", starting_s=260.1, no_code=NEVER)),
                                   (2000.0, self.gone("b", starting_s=15.0, no_code=None)), (1000.0, session("a"))])
        self.assertEqual([m["name"] for m in got["matches"]], ["a", "c"])
        row = got["issues"][0]
        self.assertEqual((row["kind"], row["level"], row["counts"], row["title"]),
                         ("no_code", "bad", [0, 1], "The robot code never finished starting"))
        self.assertEqual(row["symptom"], "no_robot_code")
        self.assertEqual(row["evidence"][0]["items"][0]["text"],
                         "The roboRIO answered for 260 s and the robot code never reported: the Driver Station showed No Robot Code.")
        self.assertFalse(any("failing to start" in c for c in got["clean"]))

    def test_none_of_it_is_said_to_be_clean(self):
        got = PM.ds_only(9990, 5, [(1000.0, session("a"))])
        self.assertIn("The robot code failing to start: no sign of it in 1 session", got["clean"])

    def test_a_slow_start_is_not_a_row(self):
        got = PM.ds_only(9990, 5, [(1000.0, session("a", starting_s=45.0, no_code={"s": 45.0, "never": False, "starts": 1}))])
        self.assertNotIn("no_code", {x["kind"] for x in got["issues"]})

    def test_its_words_and_causes(self):
        cat = PM.CATALOG["no_code"]
        self.assertEqual((cat["level"], cat["symptom"]), ("bad", "no_robot_code"))
        self.assertIn(cat["symptom"], diagnose.BY_ID)
        self.assertEqual([c["likely"] for c in cat["causes"]], ["common", "common", "less common", "rare"])
        for c in cat["causes"]:
            self.assertTrue(c["cause"] and c["check"] and c["fix"])


class Troubleshoot(unittest.TestCase):
    def check(self, log, events=()):
        net = {"checks": D.checks(summary(log, events))}
        return next(x for x in diagnose.evaluate("no_robot_code", net=net)["checks"] if x["short"] == "Robot code running")

    def test_the_first_check_of_no_robot_code_is_answered(self):
        self.assertIn("dslog-no-code", diagnose._named("no_robot_code", "Robot code running")["auto"]["net"])
        c = self.check(never(260))
        self.assertEqual(c.get("auto_answer"), "no")
        self.assertEqual(c["evidence"], ["The robot code never finished starting: 260 s of No Robot Code in the Driver Station's log"])

    def test_a_slow_start_only_suggests_it(self):
        c = self.check(log_of(*rio(45), (20, "disabled", {})))
        self.assertNotIn("auto_answer", c)
        self.assertEqual((c.get("suggest"), c.get("suggest_by")), ("no", "net"))

    def test_a_start_like_any_other_changes_nothing(self):
        c = self.check(log_of(*rio(15), (20, "disabled", {})))
        self.assertNotIn("auto_answer", c)
        self.assertNotEqual(c.get("suggest_by"), "net")


class Timeline(unittest.TestCase):
    def marks(self, log, events=()):
        return [m for m in A.read_ds(log, list(events), "a session")["marks"] if m["kind"] == "no_code"]

    def test_the_time_without_code_is_marked(self):
        (m,) = self.marks(never())
        self.assertEqual((m["t"], m["t1"], m["level"]), (0.0, 60.0, "error"))
        self.assertEqual(m["text"], "No robot code for 60 s: the roboRIO answered and the robot code never reported. "
                                    "A start takes about 15 s.")

    def test_from_when_the_roborio_first_answered(self):
        (m,) = self.marks(log_of((10, None, dict(volts=0.0)), *rio(40)))
        self.assertEqual((m["t"], m["t1"]), (10.0, 50.0))

    def test_a_slow_start_is_a_warning(self):
        (m,) = self.marks(log_of(*rio(45), (20, "disabled", {})))
        self.assertEqual(m["level"], "warn")
        self.assertTrue(m["text"].startswith("The robot code took 45 s to start"))

    def test_a_start_like_any_other_has_no_mark(self):
        self.assertEqual(self.marks(log_of(*rio(15), (20, "disabled", {}))), [])


if __name__ == "__main__":
    unittest.main()
