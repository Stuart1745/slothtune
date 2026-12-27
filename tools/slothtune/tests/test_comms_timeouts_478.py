"""Decision 478: the roboRIO's own count of communication timeouts, from the Driver Station's log.

Each time a roboRIO stops hearing the Driver Station while enabled it switches every motor off until it
hears it again, and counts it. The Driver Station shows the count on its CAN/Power tab (Comms Faults)
and writes a line in its log when it changes: "Communications Timeout: 2 Input Voltage Brownouts: 0."
Nothing read that line. In the real sessions on this laptop the count went up 28 times, every time with
the robot enabled, and the log's own drop finder saw 5 of those 24 moments: most are a burst of lost
packets too short to be a drop. The robot still stopped.

The match log has the same count (decision 434, logsummary.comms_disables). It is now the same trouble
in After the match and the same evidence in Troubleshoot, whichever log has it.
"""

import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_dslog import dsevents_bytes, dslog_bytes, record
from slothtune.tests.test_ds_only_459 import session

LINE = "Info Communications Timeout: {n} Input Voltage Brownouts: 0."
LINKS = (("jerky", "Link steady in the log"), ("cuts_out", "Link steady in the log"),
         ("comms_drops", "Laptop on a cable at home"))


def said(*counts):
    return D._told([(t, LINE.format(n=n)) for t, n in counts])


def a_session():
    """Disabled for a second, enabled until 31 s, then disabled. A burst of lost packets at 9 s, a drop at
    19.5 s. The count goes up at 10 s (the burst), 20 s (the drop), 25 s (nothing beside it) and 40 s
    (disabled by then)."""
    recs = []
    for i in range(2250):
        t = i * D.PERIOD
        if 19.5 <= t < 19.8:
            recs.append(record(loss=0.2))                   # nothing from the robot, and packets lost: a drop
        elif 1.0 <= t < 31.0:
            recs.append(record("teleop", loss=0.2 if 9.0 <= t < 9.5 else 0.0, volts=12.4 + 0.01 * (i % 3)))
        else:
            recs.append(record("disabled", volts=12.6 + 0.01 * (i % 3)))
    events = [(1, LINE.format(n=0)), (10, LINE.format(n=1)), (20, LINE.format(n=2)), (25, LINE.format(n=3)),
              (40, LINE.format(n=4))]
    return D.read_dslog(dslog_bytes(recs)), D.read_dsevents(dsevents_bytes(events))


class Reads(unittest.TestCase):
    def test_each_time_the_count_goes_up_and_by_how_many(self):
        self.assertEqual(said((113.2, 1), (435.0, 4))["timeouts"], [{"at_s": 113.2, "n": 1}, {"at_s": 435.0, "n": 3}])

    def test_the_count_as_a_session_starts_is_where_it_started(self):
        self.assertIsNone(said((1.0, 0)), "nothing went up")
        self.assertEqual(said((0.5, 2), (60.0, 3))["timeouts"], [{"at_s": 60.0, "n": 1}])

    def test_a_count_first_seen_later_went_up_in_this_session(self):
        """The Driver Station writes the line when the count changes, and a session's count starts at zero."""
        self.assertEqual(said((197.0, 3))["timeouts"], [{"at_s": 197.0, "n": 3}])

    def test_a_count_that_starts_over_is_counted_from_there(self):
        self.assertEqual(said((50.0, 2), (300.0, 0), (400.0, 1))["timeouts"],
                         [{"at_s": 50.0, "n": 2}, {"at_s": 400.0, "n": 1}])

    def test_a_match_logs_console_never_has_the_line(self):
        self.assertIsNone(D.told_from_console([(113.2, LINE.format(n=1))]), "it is the Driver Station's own line")


class WhatElseTheLogShows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        log, events = a_session()
        cls.s = D.summary(log, events, "s", tests=[])

    def test_each_has_whether_it_stopped_a_robot_being_driven_and_what_was_beside_it(self):
        got = [(x["at_s"], x["n"], x["enabled"], x["with"]) for x in self.s["told"]["timeouts"]]
        self.assertEqual(got, [(10.0, 1, True, "loss"), (20.0, 1, True, "drop"), (25.0, 1, True, None),
                               (40.0, 1, False, None)])

    def test_the_link_check_says_it_with_what_was_beside_each(self):
        c = next(x for x in D.checks(self.s) if x["id"] == "dslog-comms-timeout")
        self.assertEqual((c["level"], c["title"]),
                         ("warn", "The roboRIO switched the motors off 3 times: it had stopped hearing the Driver Station"))
        self.assertIn("counted 3 communication timeouts (at 10 s, at 20 s, at 25 s)", c["why"])
        self.assertIn("Comms Faults", c["why"])
        self.assertIn("1 came with a drop this log shows, 1 with a burst of lost packets too short to be a drop (16% or "
                      "more in the 2 s before) and 1 with nothing else in the log", c["why"])
        self.assertIn("point at the link", c["why"])


class Findings(unittest.TestCase):
    def find(self, told):
        return next((f for f in D.told_findings(told) if f["kind"] == "comms_timeout"), None)

    def test_without_the_log_beside_the_messages_each_counts(self):
        f = self.find(said((113.2, 1), (435.0, 4)))
        self.assertEqual((f["id"], f["level"]), ("dslog-comms-timeout", "warn"))
        self.assertEqual(f["parts"], [{"sub": None, "count": 4, "text": "The roboRIO stopped hearing the Driver Station and "
                                       "switched the motors off 4 times (at 113.2 s, at 435 s)."}])
        self.assertNotIn("Of those moments", f["why"])

    def test_a_timeout_while_disabled_stopped_nothing(self):
        f = self.find({"timeouts": [{"at_s": 40.0, "n": 1, "enabled": False, "with": None}]})
        self.assertEqual((f["level"], f["parts"]), ("info", []))
        self.assertEqual(f["title"], "The roboRIO stopped hearing the Driver Station 1 time while disabled")

    def test_with_no_packets_lost_the_laptop_comes_first(self):
        f = self.find({"timeouts": [{"at_s": 25.0, "n": 2, "enabled": True, "with": None}]})
        self.assertIn("look at the laptop first", f["why"])
        self.assertNotIn("point at the link", f["why"])

    def test_it_comes_right_after_a_crash_and_is_never_ok(self):
        from slothtune.tests.test_ds_told_476 import EVERYTHING

        got = D.told_findings(D._told(EVERYTHING))
        self.assertEqual([f["kind"] for f in got][:2], ["crash", "comms_timeout"])
        self.assertEqual(self.find(None), None)
        self.assertFalse(any(f["level"] == "ok" for f in got))


class Troubleshoot(unittest.TestCase):
    def test_it_answers_the_checks_that_ask_about_the_link(self):
        for sid, short in LINKS:
            net = diagnose._named(sid, short)["auto"]["net"]
            self.assertIn("dslog-comms-timeout", net, (sid, short))
            self.assertIn("robotlog-comms-timeout", net, (sid, short))

    def test_it_outranks_a_log_that_shows_no_loss(self):
        """A session with a steady link by its numbers, and the roboRIO still stopped the robot."""
        for cid in ("dslog-comms-timeout", "robotlog-comms-timeout"):
            net = {"checks": [{"id": "dslog-loss", "level": "ok", "title": "Few packets lost"},
                              {"id": "dslog-trip", "level": "ok", "title": "Trip time short"},
                              {"id": cid, "level": "warn", "title": "The roboRIO switched the motors off 2 times"}]}
            for sid, short in LINKS:
                c = next(x for x in diagnose.evaluate(sid, net=net)["checks"] if x["short"] == short)
                self.assertEqual((c.get("suggest"), c.get("suggest_by"), c["evidence"]),
                                 ("no", "net", ["The roboRIO switched the motors off 2 times"]), (sid, short, cid))

    def test_the_robots_last_log_says_its_own_count(self):
        stop = {"kind": "comms_disable", "level": "error", "when": "42 s into teleop", "value": 2,
                "text": "The roboRIO turned its outputs off 2 times because it stopped hearing the Driver Station while enabled."}
        read = {"label": "Qual 12", "duration_s": 150.0, "events": [stop, dict(stop, level="info", value=1)]}
        got = {c["id"]: c for c in PM.log_checks(read)}
        mine = got["robotlog-comms-timeout"]
        self.assertEqual((mine["level"], mine["title"]),
                         ("warn", "The roboRIO switched the motors off 2 times in the robot's last log, Qual 12: it had stopped "
                                  "hearing the Driver Station"))
        self.assertIn("42 s into teleop", mine["why"])
        self.assertNotIn("robotlog-comms-timeout", {c["id"] for c in PM.log_checks(read, {"dslog-comms-timeout": "warn"})})
        self.assertNotIn("robotlog-comms-timeout", {c["id"] for c in PM.log_checks(dict(read, events=[dict(stop, level="info")]))},
                         "while disabled, nothing stopped")


class AfterTheMatch(unittest.TestCase):
    def test_it_is_followed_from_session_to_session(self):
        old = {"timeouts": [{"at_s": 10.0, "n": 1, "enabled": True, "with": "loss"}]}
        new = {"timeouts": [{"at_s": 10.0, "n": 3, "enabled": True, "with": "loss"},
                            {"at_s": 90.0, "n": 1, "enabled": True, "with": None},
                            {"at_s": 200.0, "n": 1, "enabled": False, "with": None}]}
        got = PM.ds_only(9990, 5, [(2000.0, session("b", told=new)), (1000.0, session("a", told=old))])
        stop = next(x for x in got["issues"] if x["kind"] == "comms_stop")
        self.assertEqual((stop["level"], stop["counts"], stop["symptom"]), ("bad", [1, 4], "comms_drops"))
        self.assertEqual(stop["title"], "The roboRIO switched the motors off: it had stopped hearing the Driver Station")
        self.assertGreaterEqual(len(stop["causes"]), 3)
        self.assertFalse(any("losing the Driver Station" in c for c in got["clean"]))

    def test_none_is_said_to_be_clean(self):
        got = PM.ds_only(9990, 5, [(1000.0, session("a"))])
        self.assertIn("The roboRIO losing the Driver Station while enabled: never in 1 session", got["clean"])

    def test_the_match_logs_own_count_is_the_same_trouble_and_is_not_counted_twice(self):
        stop = {"kind": "comms_disable", "level": "error", "when": "42 s into teleop", "value": 2,
                "text": "The roboRIO turned its outputs off 2 times because it stopped hearing the Driver Station while enabled."}
        match = {"name": "m1.wpilog", "label": "Qual 12", "events": [stop, dict(stop, level="info", value=1)]}
        ds = [session("a", told={"timeouts": [{"at_s": 10.0, "n": 5, "enabled": True, "with": "drop"}]})]
        self.assertEqual([x["counts"] for x in PM.issues([match]) if x["kind"] == "comms_stop"], [[2]])
        self.assertEqual([x["counts"] for x in PM.issues([match], ds) if x["kind"] == "comms_stop"], [[2]],
                         "the match log's own count, not the Driver Station's five on top")
        self.assertEqual([x["counts"] for x in PM.issues([dict(match, events=[])], ds) if x["kind"] == "comms_stop"], [[5]])


if __name__ == "__main__":
    unittest.main()
