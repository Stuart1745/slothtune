"""Decisions 479 to 481: emergency stops are read, and what the robot says right now is evidence.

479. The Driver Station writes "DS Spacebar EStop" in its log each time its space bar E-stops the robot,
and AdvantageKit logs the Driver Station's own E-stop signal in a match log. Nothing read either: in the
real sessions on this laptop the space bar E-stopped the robot 15 times in 10 of 48 sessions, every time
with the robot enabled, and After the match never said so. Connected, the robot also says whether it is
E-stopped right now, which answers the first check of "Code runs, but it won't enable".

480. Every check that asks "Is the battery at 12.5 V or more at rest?" reads the battery's voltage from
the robot while it is disabled.

481. What clears an E-stop: restart the robot code; if it stays, reboot the roboRIO. WPILib's page says
reboot. In the real sessions the robot was enabled again 18 to 55 s after five of them, and the roboRIO
never went quiet in between.
"""

import unittest

from slothtune import diagnose, dslog as D, logsummary as L, postmatch as PM
from slothtune.tests.test_dslog import dsevents_bytes, dslog_bytes, record
from slothtune.tests.test_ds_only_459 import session

LINE = "DS Spacebar EStop"


def a_session():
    """Enabled from 1 s. The space bar at 20 s (logged twice) stops it; enabled again from 50 s; the space
    bar again at 70 s, and never enabled after that."""
    recs = []
    for i in range(int(100 / D.PERIOD)):
        t = i * D.PERIOD
        recs.append(record("teleop" if 1.0 <= t < 20.2 or 50.0 <= t < 70.2 else "disabled"))
    events = [(20.0, LINE), (20.3, LINE), (70.0, LINE)]
    return D.read_dslog(dslog_bytes(recs)), D.read_dsevents(dsevents_bytes(events))


class Reads(unittest.TestCase):
    def test_each_press_once(self):
        got = D._told([(20.0, LINE), (20.3, LINE), (70.0, LINE)])
        self.assertEqual(got, {"estops": [{"at_s": 20.0, "by": "space"}, {"at_s": 70.0, "by": "space"}]})

    def test_another_way_keeps_the_driver_stations_word(self):
        self.assertEqual(D._told([(5.0, "DS Console EStop")])["estops"], [{"at_s": 5.0, "by": "Console"}])

    def test_a_line_that_only_mentions_one_is_not_one(self):
        self.assertIsNone(D._told([(5.0, "Warning: EStop button not mapped"), (6.0, "the DS was estopped earlier")]))

    def test_a_match_logs_console_never_has_the_line(self):
        self.assertIsNone(D.told_from_console([(5.0, LINE)]), "it is the Driver Station's own line")

    def test_the_session_says_whether_it_stopped_a_driven_robot_and_when_it_came_back(self):
        log, events = a_session()
        got = D.summary(log, events, "s", tests=[])["told"]["estops"]
        self.assertEqual([(x["at_s"], x["enabled"], x["stopped"], x["again_s"]) for x in got],
                         [(20.0, True, True, 30), (70.0, True, True, None)])

    def one(self, mode_at, line_at=10.0, length=80.0):
        recs = [record(mode_at(i * D.PERIOD)) for i in range(int(length / D.PERIOD))]
        log = D.read_dslog(dslog_bytes(recs))
        return D.summary(log, D.read_dsevents(dsevents_bytes([(line_at, LINE)])), "s", tests=[])["told"]["estops"][0]

    def test_a_poor_link_shows_the_stop_seconds_late(self):
        """In two real sessions the records went on repeating "enabled" for 3.8 and 7.0 s after the line:
        the link was poor. (In the other 13 the stop is 0.0 to 0.4 s after it: the messages and the records
        are on one clock.) The stop is where the robot goes disabled and stays so, and "enabled again" is
        measured from there."""
        late = self.one(lambda t: "teleop" if t < 18.0 or t >= 48.0 else "disabled")
        self.assertEqual((late["enabled"], late["stopped"], late["again_s"]), (True, True, 30))
        early = self.one(lambda t: "teleop" if t < 8.0 or t >= 28.0 else "disabled")
        self.assertEqual((early["enabled"], early["stopped"], early["again_s"]), (True, True, 20))

    def test_a_packet_missed_is_not_the_stop(self):
        """One record with nothing from the robot reads as not enabled: the robot kept driving."""
        x = self.one(lambda t: "disabled" if abs(t - 10.0) < 0.05 else "teleop")
        self.assertEqual((x["enabled"], x["stopped"], x["again_s"]), (True, False, None))


class Findings(unittest.TestCase):
    def find(self, told):
        return next((f for f in D.told_findings(told) if f["kind"] == "estop"), None)

    def test_the_link_check_says_who_and_how_it_came_back(self):
        log, events = a_session()
        c = next(x for x in D.checks(D.summary(log, events, "s", tests=[])) if x["id"] == "dslog-estop")
        self.assertEqual((c["level"], c["title"]), ("warn", "The Driver Station's space bar E-stopped the robot 2 times"))
        self.assertIn("(at 20 s, at 70 s), each time with the robot enabled", c["why"])
        self.assertIn("The robot was enabled again 30 s later after 1 of them; after the other it was not enabled again "
                      "in that session.", c["why"])
        self.assertIn("type on another device", c["why"])

    def test_it_is_one_trouble_with_its_count(self):
        f = self.find({"estops": [{"at_s": 20.0, "by": "space"}, {"at_s": 70.0, "by": "space"}]})
        self.assertEqual(f["parts"], [{"sub": None, "count": 2, "text": "The Driver Station laptop's space bar E-stopped the "
                                       "robot 2 times (at 20 s, at 70 s)."}])
        self.assertNotIn("enabled again", f["why"], "without the log beside the messages, nothing says")

    def test_another_way_is_not_blamed_on_the_space_bar(self):
        f = self.find({"estops": [{"at_s": 5.0, "by": "Console", "enabled": True, "stopped": True, "again_s": 25}]})
        self.assertEqual(f["title"], "The robot was E-stopped 1 time")
        self.assertNotIn("space", f["why"])
        self.assertIn("enabled again 25 s later", f["why"])

    def test_a_line_the_log_shows_no_stop_for_is_counted_and_nothing_more_is_said_of_it(self):
        f = self.find({"estops": [{"at_s": 5.0, "by": "space", "enabled": True, "stopped": False, "again_s": None},
                                  {"at_s": 50.0, "by": "space", "enabled": True, "stopped": True, "again_s": None},
                                  {"at_s": 90.0, "by": "space", "enabled": True, "stopped": True, "again_s": 20}]})
        self.assertEqual(f["title"], "The Driver Station's space bar E-stopped the robot 3 times")
        self.assertIn("enabled again 20 s later after 1 of them; after 1 of them it was not enabled again in that session.",
                      f["why"])
        never = self.find({"estops": [{"at_s": 50.0, "by": "space", "enabled": True, "stopped": True, "again_s": None}]})
        self.assertIn("It was not enabled again in that session.", never["why"])

    def test_how_to_clear_one_is_said_one_way(self):
        """Decision 481: restart the robot code; if it stays, reboot the roboRIO."""
        f = self.find({"estops": [{"at_s": 20.0, "by": "space"}]})
        for text in (f["why"], PM.CATALOG["estop"]["what"], diagnose._named("wont_enable", "Not E-stopped")["fix"]):
            self.assertIn("Restart Robot Code", text)
            self.assertIn("Reboot roboRIO", text)
        self.assertLess(diagnose._named("wont_enable", "Not E-stopped")["fix"].index("Restart Robot Code"),
                        diagnose._named("wont_enable", "Not E-stopped")["fix"].index("Reboot roboRIO"))

    def test_none_is_no_finding(self):
        self.assertIsNone(self.find(None))
        self.assertIsNone(self.find({"timeouts": [{"at_s": 1.0, "n": 1}]}))


def match(estop=(), enabled=((0, False), (5, True), (95, False))):
    return L.Series({"/DriverStation/Enabled": list(enabled), L.ESTOP: [(0, False)] + list(estop)})


class TheMatchLog(unittest.TestCase):
    def test_an_emergency_stop_is_an_event(self):
        evs = [e for e in L.summarize(match([(60.0, True)], ((0, False), (5, True), (60.02, False))))["events"]
               if e["kind"] == "estop"]
        self.assertEqual(len(evs), 1)
        self.assertEqual((evs[0]["level"], evs[0]["learn"]), ("warn", "robot_mode"))
        self.assertTrue(evs[0]["text"].startswith("E-stopped while enabled: every motor switched off"))
        self.assertTrue(evs[0]["when"].startswith("teleop +"), evs[0]["when"])

    def test_none_is_none(self):
        s = L.summarize(match())
        self.assertFalse([e for e in s["events"] if e["kind"] == "estop"])
        self.assertIsNone(s["looked"]["estop"], "the log has the signal, so it could have shown one")

    def test_a_log_without_the_signal_cannot_show_one(self):
        s = L.summarize(L.Series({"/DriverStation/Enabled": [(0, True), (30, False)]}))
        self.assertEqual(s["looked"]["estop"], "the Driver Station's E-stop signal")


class AfterTheMatch(unittest.TestCase):
    def test_it_is_followed_from_session_to_session(self):
        old = {"estops": [{"at_s": 20.0, "by": "space", "enabled": True, "again_s": 30}]}
        new = {"estops": [{"at_s": 20.0, "by": "space", "enabled": True, "again_s": 30},
                          {"at_s": 70.0, "by": "space", "enabled": True, "again_s": None}]}
        got = PM.ds_only(9990, 5, [(2000.0, session("b", told=new)), (1000.0, session("a", told=old))])
        stop = next(x for x in got["issues"] if x["kind"] == "estop")
        self.assertEqual((stop["level"], stop["counts"], stop["symptom"]), ("warn", [1, 2], "wont_enable"))
        self.assertEqual(stop["title"], "The robot was E-stopped")
        self.assertEqual(len(stop["causes"]), 3)
        self.assertFalse(any("Emergency stops" in c for c in got["clean"]))

    def test_none_is_said_to_be_clean(self):
        got = PM.ds_only(9990, 5, [(1000.0, session("a"))])
        self.assertIn("Emergency stops: none in 1 session", got["clean"])

    def test_the_match_logs_own_is_the_same_trouble_and_is_not_counted_twice(self):
        stop = {"kind": "estop", "level": "warn", "when": "teleop +55.0 s", "text": "E-stopped while enabled."}
        m = {"name": "m1.wpilog", "label": "Qual 12", "events": [stop]}
        ds = [session("a", told={"estops": [{"at_s": 60.0, "by": "space"}, {"at_s": 90.0, "by": "space"}]})]
        self.assertEqual([x["counts"] for x in PM.issues([m]) if x["kind"] == "estop"], [[1]])
        self.assertEqual([x["counts"] for x in PM.issues([m], ds) if x["kind"] == "estop"], [[1]],
                         "the match log's own, not the Driver Station's two on top")
        self.assertEqual([x["counts"] for x in PM.issues([dict(m, events=[])], ds) if x["kind"] == "estop"], [[2]])

    def test_the_catalog_sends_it_to_a_real_problem_and_lesson(self):
        self.assertIn(PM.CATALOG["estop"]["symptom"], diagnose.BY_ID)
        self.assertIn(("estop", "Emergency stops"), PM.CHECKED)


def first_check(live, sid="wont_enable", short="Not E-stopped", **more):
    ev = diagnose.evaluate(sid, live=diagnose.live_checks(live), **more)
    return next(c for c in ev["checks"] if c["short"] == short), ev


class WhatTheRobotSaysNow(unittest.TestCase):
    """Decision 479: connected, the robot says whether it is E-stopped."""

    def test_e_stopped_answers_the_check(self):
        c, ev = first_check({"mode": "ESTOP"})
        self.assertEqual((c["auto_answer"], c["evidence"]), ("no", ["The robot says it is E-stopped right now"]))
        self.assertEqual(ev["first_failing"], 0)

    def test_not_e_stopped_is_a_suggestion_with_the_reading(self):
        for mode in ("DISABLED", "TELEOP", "AUTO", "TEST", "UTILITY"):
            c, ev = first_check({"mode": mode})
            self.assertEqual((c.get("auto_answer"), c["suggest"], c["suggest_by"], c["evidence"]),
                             (None, "yes", "live", ["The robot says it is not E-stopped"]), mode)
            self.assertIsNone(ev["first_failing"])

    def test_a_robot_that_does_not_say_is_no_evidence(self):
        for live in (None, {}, {"mode": "UNKNOWN"}, {"mode": None}):
            c, _ = first_check(live)
            self.assertFalse(c.get("auto_answer") or c.get("suggest"), live)

    def test_run_diagnostics_finds_it_and_names_the_robot_as_its_source(self):
        got = diagnose.sweep(live=diagnose.live_checks({"mode": "ESTOP"}))
        mine = [g for g in got if g["evidence"] == ["The robot says it is E-stopped right now"]]
        self.assertEqual(len(mine), 1)
        self.assertEqual((mine[0]["source"], mine[0]["state"], [p["id"] for p in mine[0]["problems"]]),
                         ("robot", "bad", ["wont_enable"]))
        self.assertFalse(diagnose.sweep(live=diagnose.live_checks({"mode": "DISABLED", "battery": 11.0})),
                         "a suggestion is never a finding")


class TheBatteryAtRest(unittest.TestCase):
    """Decision 480."""
    SHORT = "Battery 12.5 V at rest"

    def asked_in(self):
        return [s["id"] for s in diagnose.SYMPTOMS for c in s["checks"] if c.get("short") == self.SHORT]

    def test_every_check_that_asks_reads_it(self):
        ids = self.asked_in()
        self.assertGreaterEqual(len(ids), 4)
        for sid in ids:
            for c in diagnose.BY_ID[sid]["checks"]:
                if c.get("short") == self.SHORT:
                    self.assertEqual(c["auto"]["live"], ["live-battery-rest"], sid)

    def test_a_charged_battery_suggests_yes_and_a_low_one_no(self):
        sid = self.asked_in()[0]
        c, _ = first_check({"mode": "DISABLED", "battery": 12.71}, sid, self.SHORT)
        self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]),
                         ("yes", "live", ["The battery reads 12.71 V with the robot disabled"]))
        c, ev = first_check({"mode": "DISABLED", "battery": 12.46}, sid, self.SHORT)
        self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]),
                         ("no", "live", ["The battery reads 12.46 V with the robot disabled: under 12.5 V"]))
        self.assertNotIn("auto_answer", c, "a battery just worked reads low for a while: it suggests, never answers")

    def test_enabled_is_not_at_rest(self):
        ids = {x["id"] for x in diagnose.live_checks({"mode": "TELEOP", "battery": 11.2})}
        self.assertNotIn("live-battery-rest", ids)

    def test_e_stopped_is_at_rest_too(self):
        got = {x["id"]: x["level"] for x in diagnose.live_checks({"mode": "ESTOP", "battery": 12.9})}
        self.assertEqual(got, {"live-estop": "fail", "live-battery-rest": "ok"})

    def test_a_robot_without_the_library_gives_its_bus_voltage(self):
        got = {x["id"]: x["title"] for x in diagnose.live_checks({"mode": "DISABLED", "battery": None, "bus": 12.6})}
        self.assertEqual(got["live-battery-rest"], "The battery reads 12.60 V with the robot disabled")

    def test_no_reading_or_a_simulated_battery_is_no_evidence(self):
        for live in ({"mode": "DISABLED"}, {"mode": "DISABLED", "battery": float("nan")}, {"mode": "DISABLED", "battery": 0.0}):
            self.assertNotIn("live-battery-rest", {x["id"] for x in diagnose.live_checks(live)}, live)
        self.assertNotIn("live-battery-rest",
                         {x["id"] for x in diagnose.live_checks({"mode": "DISABLED", "battery": 12.0}, battery=False)})


class LiveOutranksAnOlderLog(unittest.TestCase):
    def test_what_the_robot_says_now_comes_before_a_warning_in_a_log(self):
        c = dict(diagnose._named("wont_enable", "Not E-stopped"))
        saved = c["auto"]
        try:
            diagnose._named("wont_enable", "Not E-stopped")["auto"] = {"live": ["live-estop"], "net": ["dslog-x"]}
            net = {"checks": [{"id": "dslog-x", "level": "warn", "title": "An older log's warning"}]}
            got, _ = first_check({"mode": "DISABLED"}, net=net)
            self.assertEqual((got["suggest"], got["suggest_by"]), ("yes", "live"))
            got, _ = first_check(None, net=net)
            self.assertEqual((got["suggest"], got["suggest_by"]), ("no", "net"), "not connected, the log is what there is")
        finally:
            diagnose._named("wont_enable", "Not E-stopped")["auto"] = saved


class _Link:
    def __init__(self, live, connected=True):
        self._live, self._connected = live, connected

    def is_connected(self):
        return self._connected

    def live(self):
        if isinstance(self._live, Exception):
            raise self._live
        return self._live


class TheServerHandsItOver(unittest.TestCase):
    def evidence(self, link, target="robot"):
        from unittest import mock

        from slothtune import server

        with mock.patch.object(server.S, "link", link), mock.patch.object(server.S, "target", target), \
                mock.patch.object(server, "_trace", lambda *a, **k: None):
            return {x["id"]: x["level"] for x in server._live_evidence()}

    def test_connected_it_is_what_the_robot_says(self):
        self.assertEqual(self.evidence(_Link({"mode": "ESTOP", "battery": 12.2})),
                         {"live-estop": "fail", "live-battery-rest": "warn"})

    def test_not_connected_there_is_none(self):
        self.assertEqual(self.evidence(None), {})
        self.assertEqual(self.evidence(_Link({"mode": "ESTOP"}, connected=False)), {})

    def test_a_simulated_battery_is_not_read(self):
        self.assertEqual(self.evidence(_Link({"mode": "DISABLED", "battery": 12.0}), target="sim"), {"live-estop": "ok"})

    def test_a_link_that_fails_is_no_evidence_and_no_error(self):
        self.assertEqual(self.evidence(_Link(RuntimeError("gone"))), {})


if __name__ == "__main__":
    unittest.main()
