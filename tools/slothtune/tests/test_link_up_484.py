"""Decision 484: a short gap as the link comes up is not a dropped link.

In the first seconds after the Driver Station first hears a robot it misses it for a moment, now and then.
In the real sessions on this laptop such gaps came 6.5 times a minute in the first 5 s (13 in 24 sessions)
and 0.34 times a minute in the rest of the time: 19 times as often. Each was counted as a dropped link,
so the newest session read "The link to the robot dropped 5 times" with every one of them in its first
3.4 s, the robot disabled, and none longer than 0.1 s.

A gap with the robot enabled, a long one, or one after those first seconds is a dropped link as before.
"""

import unittest

from slothtune import activity as A, dslog as D, postmatch as PM
from slothtune.tests.test_power_off_483 import log_of

GAP = (0.2, None, {})           # nothing from the robot for 0.2 s


def drops(log):
    return [(x["t"], x["s"], bool(x.get("up"))) for x in D.link(log, tests=[])["drops"]]


class WhichIsWhich(unittest.TestCase):
    def test_a_short_gap_in_the_first_seconds_is_the_link_coming_up(self):
        log = log_of((1, "disabled", {}), GAP, (2, "disabled", {}), GAP, (30, "disabled", {}))
        self.assertEqual(drops(log), [(1.0, 0.2, True), (3.2, 0.2, True)])

    def test_after_those_seconds_it_is_a_dropped_link(self):
        log = log_of((6, "disabled", {}), GAP, (30, "disabled", {}))
        self.assertEqual(drops(log), [(6.0, 0.2, False)])
        self.assertEqual(D.LINK_UP_S, 5.0)

    def test_the_seconds_count_from_when_the_robot_was_first_heard(self):
        """A log often starts some seconds before the robot answers."""
        log = log_of((15, None, {}), (1, "disabled", {}), GAP, (30, "disabled", {}))
        self.assertEqual(drops(log), [(16.0, 0.2, True)])

    def test_with_the_robot_enabled_it_is_a_dropped_link(self):
        log = log_of((1, "teleop", {}), GAP, (30, "teleop", {}))
        self.assertEqual(drops(log), [(1.0, 0.2, False)])

    def test_one_record_that_reads_not_enabled_does_not_make_it_so(self):
        """The enabled flag reads false for a record now and then on its own."""
        log = log_of((1, "teleop", {}), (0.02, "disabled", {}), GAP, (30, "teleop", {}))
        self.assertEqual(drops(log), [(1.02, 0.2, False)])

    def test_a_long_one_is_a_dropped_link(self):
        log = log_of((1, "disabled", {}), (0.6, None, {}), (30, "disabled", {}))
        self.assertEqual(drops(log), [(1.0, 0.6, False)])
        self.assertEqual(D.LINK_UP_MAX_S, 0.5)

    def test_the_link_comes_up_again_after_the_robot_was_away(self):
        """Away for 10 s is a dropped link. The short gap just after it came back is the link coming up."""
        log = log_of((20, "disabled", {}), (10, None, {}), (1, "disabled", {}), GAP, (30, "disabled", {}))
        self.assertEqual(drops(log), [(20.0, 10.0, False), (31.0, 0.2, True)])

    def test_a_short_gap_does_not_start_the_seconds_again(self):
        log = log_of((4.5, "disabled", {}), GAP, (1, "disabled", {}), GAP, (30, "disabled", {}))
        self.assertEqual(drops(log), [(4.5, 0.2, True), (5.7, 0.2, False)],
                         "the second is 5.7 s after the robot was first heard")


def a_session(*parts):
    return D.summary(log_of(*parts), (), "s", tests=[])


def link_check(s):
    return next(c for c in D.checks(s) if c["id"] == "dslog-drops")


class TheSession(unittest.TestCase):
    UP = ((1, "disabled", {}), GAP, (2, "disabled", {}), GAP, (30, "disabled", {}))

    def test_only_coming_up_is_no_dropped_link(self):
        s = a_session(*self.UP, (60, "disabled", {}))      # a minute or more with the robot clears the link (685)
        self.assertEqual((s["drops"], s["coming_up"]), ([], 2))
        c = link_check(s)
        self.assertEqual((c["level"], c["title"]), ("ok", "No dropped link in the Driver Station's log"))
        self.assertIn("Not counted: 2 short gaps in the first 5 s after the robot was first heard", c["why"])
        self.assertIn("That is the link coming up.", c["why"])
        short = link_check(a_session(*self.UP))
        self.assertEqual((short["level"], short["title"]), ("info", "No dropped link in 33 s with the robot: too short to say it holds"))
        self.assertIn("Not counted: 2 short gaps", short["why"])

    def test_a_real_one_is_counted_and_the_others_are_said_to_be_left_out(self):
        s = a_session(*self.UP, (5, "teleop", {}), GAP, (5, "teleop", {}))
        self.assertEqual(([d["at_s"] for d in s["drops"]], s["coming_up"]), ([38.4], 2))
        c = link_check(s)
        self.assertEqual((c["level"], c["title"]), ("fail", "The link to the robot dropped 1 time (longest 0.2 s), 1 while enabled"))
        self.assertIn("Not counted: 2 short gaps", c["why"])

    def test_with_none_left_out_nothing_is_said_of_it(self):
        s = a_session((30, "disabled", {}))
        self.assertEqual(s["coming_up"], 0)
        self.assertNotIn("Not counted", link_check(s)["why"])
        self.assertNotIn("Not counted", link_check(a_session((6, "disabled", {}), GAP, (30, "disabled", {})))["why"])

    def test_one_gap_says_one_gap(self):
        self.assertIn("Not counted: 1 short gap in", link_check(a_session((1, "disabled", {}), GAP, (30, "disabled", {})))["why"])


class Elsewhere(unittest.TestCase):
    def test_the_timeline_shows_it_as_a_note(self):
        log = log_of((1, "disabled", {}), GAP, (10, "disabled", {}), (5, "teleop", {}), GAP, (5, "teleop", {}))
        marks = [m for m in A.read_ds(log, (), "a session")["marks"] if m["kind"] in ("drop", "link_up")]
        self.assertEqual([(m["kind"], m["level"], m["t"]) for m in marks], [("link_up", "info", 1.0), ("drop", "error", 16.2)])
        self.assertIn("it was still coming up. Not a dropped link.", marks[0]["text"])
        self.assertIn("for 0.20 s", marks[0]["text"])

    def test_after_the_match_does_not_list_it(self):
        up = dict(a_session(*TheSession.UP, (20, "teleop", {})), team=9990)
        real = dict(a_session((5, "teleop", {}), GAP, (20, "teleop", {})), team=9990)
        got = PM.ds_only(9990, 5, [(2000.0, up), (1000.0, real)])
        row, = [x for x in got["issues"] if x["kind"] == "ds_drop"]
        self.assertEqual(row["counts"], [1, 0], "the newer session only had the link coming up")

    def test_a_timeout_the_roborio_counted_still_sees_it_beside_it(self):
        """What came with a communication timeout (decision 478) looks at every gap, counted or not."""
        self.assertEqual(len(D.link(log_of(*TheSession.UP), tests=[])["drops"]), 2)


if __name__ == "__main__":
    unittest.main()
