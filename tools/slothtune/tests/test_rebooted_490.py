"""Decision 490: the motor check's word that a controller rebooted, read from a session.

Sloth Tune's motor check on the robot says three things about a controller's wiring: it dropped off the
CAN bus, it is back, and it rebooted (REVLib's own flag for a controller that restarted, which it does
when its power drops out). A session's log was read for the first only. In one real session the
mechanism's controller rebooted half a second before five controllers dropped off the bus, and the
finding about the five said to look at the CAN plug and cable: nothing said power was in it.

A CAN cable that comes loose does not restart a controller, so a controller that rebooted and stayed on
the bus while others dropped says to check the power first. The reboot flag is read ten times a second and
a drop is said once its reads time out, so the order of the two lines is not proof of which came first:
the words say power was part of it, no more.

That real session turned out to be the other case (decision 492, test_reboot_doubt_492): the reboot was
said as the controller itself dropped, read from a report that had timed out. It is not counted.

The lines are in the motor check's own wording (MotorGuard.java), with made-up mechanism names.
"""

import os
import re
import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_console_told_477 import match
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import GONE, REBOOTED, found

HERE = os.path.join(os.path.dirname(D.__file__), "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune")
ONCE = {"name": "Intake", "times": 1, "at_s": 23.3}
POWER_FIRST = ("A CAN cable that comes loose doesn't restart a controller, so power was part of it: check the power to "
               "Intake first (its PDH port, breaker, power leads and connectors), ")


def reboot(t, n="Intake"):
    return (t, REBOOTED.format(n=n))


def drop(t, n="Intake"):
    return (t, GONE.format(n=n))


def said(events):
    return (D._told(events) or {}).get("rebooted")


class TheLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, "MotorGuard.java"), encoding="utf-8") as fh:
            cls.guard = fh.read().replace("\r\n", "\n")
        with open(os.path.join(HERE, "SlothTune.java"), encoding="utf-8") as fh:
            cls.main = fh.read().replace("\r\n", "\n")

    def test_the_reader_reads_what_the_motor_check_writes(self):
        at = self.guard.index('event(nowS, m.name + " rebooted:')
        words = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', self.guard[at:self.guard.index(";", at)]))
        self.assertEqual(words, " rebooted: it lost power for a moment. Check its power leads, the PDH port and its breaker.")
        self.assertIn('DriverStation.reportWarning("[motors] " + text, false);', self.main)
        line = "Warning at frc.lib.slothtune.SlothTune.lambda$install$0(SlothTune.java:312): [motors] Intake" + words
        self.assertEqual(said([(23.3, line)]), [ONCE])
        self.assertIn(words.strip(), REBOOTED.format(n="Intake"), "the made-up line of the other tests is this one")

    def test_it_is_the_controllers_own_flag(self):
        """REVLib's hasReset, which a controller sets when it starts, and only from a fault report that is in
        hand (decision 492: read from one that had timed out, it said a reboot that never was)."""
        with open(os.path.join(HERE, "SparkChannel.java"), encoding="utf-8") as fh:
            self.assertIn("return faultFrameHeard() && spark.hasStickyWarning() && spark.getStickyWarnings().hasReset;",
                          fh.read())
        self.assertIn("if (m.channel.resetSeen()) {", self.guard)


class Reads(unittest.TestCase):
    def test_one_line(self):
        self.assertEqual(said([reboot(23.28)]), [ONCE])

    def test_the_driver_station_keeps_a_warning_twice(self):
        self.assertEqual(said([reboot(23.28), reboot(23.31)]), [ONCE], "the two copies in one second are one reboot")

    def test_another_second_is_another_reboot(self):
        self.assertEqual(said([reboot(23.28), reboot(61.0)]), [dict(ONCE, times=2)])

    def test_each_controller_in_the_order_they_rebooted(self):
        got = said([reboot(40.0, "Shooter"), reboot(23.28), reboot(90.0, "Shooter")])
        self.assertEqual(got, [ONCE, {"name": "Shooter", "times": 2, "at_s": 40.0}])

    def test_a_drop_soon_after_is_tied_to_it(self):
        self.assertEqual(said([reboot(23.28), drop(23.81, "backright drive"), drop(23.86, "backright steer")]),
                         [dict(ONCE, then_gone_s=0.5)])
        self.assertEqual(said([reboot(23.28), drop(23.28 + D.REBOOT_NEAR_S, "Shooter")])[0]["then_gone_s"], D.REBOOT_NEAR_S)

    def test_a_drop_before_it_or_long_after_is_not(self):
        self.assertEqual(said([drop(20.0), reboot(23.28)]), [ONCE], "back from a drop: that is its own story")
        self.assertEqual(said([reboot(23.28), drop(23.28 + D.REBOOT_NEAR_S + 0.5, "Shooter")]), [ONCE])
        self.assertEqual(said([reboot(23.28), drop(23.28 + D.REBOOT_DOUBT_S + 0.5)]), [ONCE],
                         "its own drop, later than a timed-out report explains, is not tied to it either")

    def test_a_match_logs_console_keeps_it_too(self):
        self.assertIn("rebooted", D.CONSOLE_TOLD)
        self.assertEqual(D.told_from_console([reboot(23.28)]), {"rebooted": [ONCE]})

    def test_nothing_said_is_nothing(self):
        self.assertIsNone(said([drop(20.0)]))
        self.assertIsNone(said([(5.0, "[motors] Intake is back on the CAN bus.")]))


class Finding(unittest.TestCase):
    def test_one_controller_once(self):
        f = found([reboot(23.28)])["dslog-rebooted"]
        self.assertEqual((f["kind"], f["level"], f["title"]), ("rebooted", "warn", "Intake rebooted: it lost power for a moment"))
        for words in ("In the last session, Sloth Tune's motor check on the robot said so: '[motors] Intake rebooted: it "
                      "lost power for a moment. Check its power leads, the PDH port and its breaker.'",
                      "a loose power lead or connector, a PDH terminal that isn't clamped, or the battery sagging under "
                      "a heavy load", "it comes back with only the settings saved in it"):
            self.assertIn(words, f["why"])
        self.assertNotIn("dropped off", f["why"])
        self.assertEqual(f["parts"], [{"sub": "Intake", "count": 1, "text": "Sloth Tune's motor check on the robot: Intake "
                                       "rebooted (it lost power for a moment), 1 time, first at 23.3 s."}])

    def test_how_often_is_in_the_title(self):
        self.assertEqual(found([reboot(23.28), reboot(61.0)])["dslog-rebooted"]["title"],
                         "Intake rebooted: it lost power for a moment, 2 times")

    def test_several_controllers(self):
        f = found([reboot(23.28), reboot(40.0, "Shooter"), reboot(41.0, "Shooter")])["dslog-rebooted"]
        self.assertEqual(f["title"], "Intake and Shooter rebooted: they lost power for a moment")
        self.assertEqual([(p["sub"], p["count"]) for p in f["parts"]], [("Intake", 1), ("Shooter", 2)])

    def test_a_drop_right_after_says_power_was_part_of_it(self):
        got = found([reboot(23.28), drop(23.81, "backright drive"), drop(23.86, "backright steer")])
        why = got["dslog-rebooted"]["why"]
        self.assertTrue(why.endswith("backright drive and backright steer dropped off the CAN bus 0.5 s later (that line): "
                                     "the same trouble, and power was part of it (a CAN cable that comes loose doesn't "
                                     "restart a controller)."), why)
        self.assertEqual(got["dslog-rebooted"]["parts"][0]["text"],
                         "Sloth Tune's motor check on the robot: Intake rebooted (it lost power for a moment), 1 time, "
                         "first at 23.3 s. A controller dropped off the CAN bus 0.5 s later.")
        gone = got["dslog-can-gone"]["why"]
        self.assertIn(" Intake had rebooted 0.5 s before (it lost power for a moment) and stayed on the bus. " + POWER_FIRST
                      + "then to the ones that dropped, then the CAN cable.", gone)

    def test_it_does_not_say_which_came_first(self):
        """The flag is read ten times a second and a drop is said when its reads time out: the order isn't proof."""
        got = found([reboot(23.28), drop(23.81, "Shooter")])
        for f in (got["dslog-rebooted"], got["dslog-can-gone"]):
            for words in ("began with power", "power went first", "power failed first"):
                self.assertNotIn(words, f["why"])

    def test_the_one_that_dropped_is_the_one_that_rebooted(self):
        """Decision 492: said as the controller itself dropped, it is not a reboot."""
        got = found([reboot(23.28), drop(23.81)])
        self.assertNotIn("dslog-rebooted", got)
        self.assertNotIn(POWER_FIRST, got["dslog-can-gone"]["why"])

    def test_in_the_same_moment(self):
        got = found([reboot(23.28), drop(23.3, "Shooter")])
        self.assertIn("Intake had rebooted in the same moment (it lost power for a moment) and stayed on the bus.",
                      got["dslog-can-gone"]["why"])
        self.assertIn("Shooter dropped off the CAN bus in the same moment (that line)", got["dslog-rebooted"]["why"])

    def test_a_drop_with_no_reboot_still_starts_at_the_can_cable(self):
        gone = found([drop(23.81)])["dslog-can-gone"]["why"]
        self.assertNotIn("restart a controller", gone)
        self.assertNotIn("rebooted", gone)

    def test_a_reboot_long_before_a_drop_is_not_tied_to_it(self):
        got = found([reboot(23.28), drop(90.0)])
        self.assertNotIn("rebooted", got["dslog-can-gone"]["why"])
        self.assertNotIn("dropped off", got["dslog-rebooted"]["why"])


class AfterTheMatch(unittest.TestCase):
    def rows(self, *events):
        ds = [(1000.0 * (i + 1), session("abcdef"[i], told=D._told(e) if e else None)) for i, e in enumerate(events)]
        return PM.ds_only(9990, 5, list(reversed(ds)))

    def test_it_is_the_row_a_match_log_makes_for_a_reboot(self):
        self.assertEqual(PM.TOLD_KINDS["rebooted"], "reboot")
        row = {x["key"]: x for x in self.rows([reboot(23.28), reboot(61.0)], None, [reboot(40.0)])["issues"]}["reboot:Intake"]
        self.assertEqual((row["kind"], row["level"], row["counts"]), ("reboot", "bad", [2, 0, 1]))
        self.assertIn("Intake", row["title"])
        self.assertIn("first at 40 s.", row["evidence"][0]["items"][0]["text"])

    def test_a_reboot_the_match_log_shows_itself_is_not_counted_twice(self):
        told = D.told_from_console([reboot(50.0)])
        own = {"kind": "reboot", "where": {"devices": ["Intake"]}, "when": "50 s into teleop", "t": 50.0,
               "text": "Intake lost power and rebooted.", "level": "warn"}
        self.assertIn("reboot", PM.TOLD_OWN)
        self.assertEqual([x["counts"] for x in PM.issues([match("m1", told, events=[own])]) if x["kind"] == "reboot"], [[1]])
        self.assertEqual([x["counts"] for x in PM.issues([match("m1", told)]) if x["kind"] == "reboot"], [[1]])

    def test_old_reads_are_read_again(self):
        self.assertGreaterEqual(PM.READ_VERSION, 15)


class TheRobotsLastLog(unittest.TestCase):
    OWN = {"kind": "reboot", "where": {"devices": ["Intake"]}, "when": "50 s into teleop", "t": 50.0,
           "text": "Intake lost power and rebooted.", "level": "warn"}
    DROP = {"kind": "dropout", "where": {"devices": ["backright drive"]}, "when": "51 s into teleop", "t": 50.5,
            "text": "Off the CAN bus for up to 0.42 s: backright drive.", "level": "error", "value": 0.42}

    def read(self, **more):
        return dict({"label": "Qual 12", "duration_s": 150.0, "events": []}, **more)

    def one(self, **more):
        return {c["id"]: c for c in PM.log_checks(self.read(**more))}

    def test_what_its_console_kept(self):
        c = self.one(told=D.told_from_console([reboot(50.0)]))["robotlog-rebooted"]
        self.assertEqual((c["level"], c["title"]), ("warn", "Intake rebooted: it lost power for a moment"))
        self.assertTrue(c["why"].startswith("In the robot's last log, Qual 12, Sloth Tune's motor check"))

    def test_its_own_motor_rows_say_it_first(self):
        got = [c for c in PM.log_checks(self.read(told=D.told_from_console([reboot(50.0)]),
                                                  events=[self.OWN, dict(self.OWN, t=90.0, when="90 s into teleop")]))
               if c["id"] == "robotlog-rebooted"]
        self.assertEqual(len(got), 1, "the console's line about the same reboot is not a second check")
        self.assertEqual((got[0]["level"], got[0]["title"]),
                         ("warn", "Intake rebooted in the robot's last log, Qual 12 (2 times): lost power for a moment"))
        self.assertIn("50 s into teleop: Intake lost power and rebooted.", got[0]["why"])
        self.assertIn("tug each power wire to it, at both ends", got[0]["why"])
        self.assertNotIn("dropped off the CAN bus", got[0]["why"])

    def test_a_drop_within_seconds_says_power_first(self):
        why = self.one(events=[self.OWN, self.DROP])["robotlog-rebooted"]["why"]
        self.assertTrue(why.endswith("A controller dropped off the CAN bus within seconds of it: a CAN cable that comes "
                                     "loose doesn't restart a controller, so check the power first."), why)
        late = self.one(events=[self.OWN, dict(self.DROP, t=120.0)])["robotlog-rebooted"]["why"]
        self.assertNotIn("check the power first", late)
        before = self.one(events=[self.OWN, dict(self.DROP, t=49.0)])["robotlog-rebooted"]["why"]
        self.assertNotIn("check the power first", before)

    def test_what_the_driver_stations_log_already_said_is_not_said_again(self):
        ids = {c["id"] for c in PM.log_checks(self.read(events=[self.OWN]), {"dslog-rebooted": "warn"})}
        self.assertNotIn("robotlog-rebooted", ids)

    def test_the_simulator_says_nothing(self):
        self.assertEqual(PM.log_checks(self.read(events=[self.OWN], simulated=True)), [])


class Troubleshoot(unittest.TestCase):
    CHECKS = ("Powerpoles clicked and flush", "PDH terminals clamped")

    def test_it_answers_the_two_power_connection_checks(self):
        f = found([reboot(23.28)])["dslog-rebooted"]
        net = {"checks": [{"id": f["id"], "level": f["level"], "title": f["title"]}]}
        got = {c["short"]: c for c in diagnose.evaluate("cuts_out", net=net)["checks"]}
        for short in self.CHECKS:
            c = got[short]
            self.assertEqual((c.get("suggest"), c.get("suggest_by"), c["evidence"]),
                             ("no", "net", ["Intake rebooted: it lost power for a moment"]), short)

    def test_no_reboot_answers_neither(self):
        got = {c["short"]: c for c in diagnose.evaluate("cuts_out", net={"checks": []})["checks"]}
        for short in self.CHECKS:
            self.assertIsNone(got[short].get("suggest"), short)

    def test_the_robots_last_log_answers_them_too(self):
        self.assertIn("rebooted", diagnose.ROBOTLOG_TOLD)
        for short in self.CHECKS:
            auto = diagnose._named("cuts_out", short)["auto"]["net"]
            self.assertIn("dslog-rebooted", auto)
            self.assertIn("robotlog-rebooted", auto)


if __name__ == "__main__":
    unittest.main()
