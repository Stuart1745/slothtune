"""Decision 492: a reboot said as the controller itself drops off the CAN bus is not a reboot.

Decision 490 read the motor check's "rebooted: it lost power" line and, in the one saved session that
has it, told the reader that power was part of five controllers dropping off the bus. That was wrong.
In that session:

- the Driver Station's own records, every 20 ms, show the CAN bus load fall by half and the power
  distribution hub's readings stop changing 0.4 s BEFORE the line: the six devices had already gone;
- REVLib said that controller's fault report (status 1) had timed out in the same instant the motor
  check said it had rebooted. A controller that had just restarted would have just sent one.

So the reset flag was read from a report that was no longer there. REVLib hands out status 0 (every
10 ms or so) for 500 ms after a controller stops, and status 1 (every 250 ms) times out up to a
quarter second sooner: in between, the controller still counts as there and its flags are not its own.

The library no longer reads a flag without that report in hand. The readers do not count a reboot said
within two seconds before the same controller drops: every robot still carrying the older library
says it that way, and so does a match log written by one.

The lines are in the motor check's own wording, with made-up mechanism names.
"""

import os
import unittest

from slothtune import diagnose, dslog as D, logsummary as L, postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import GONE, REBOOTED, found

HERE = os.path.join(os.path.dirname(D.__file__), "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune")
NOT_COUNTED = ("That is not counted as a reboot: a Sloth Tune library from before 2026-12-27 could read that flag from "
               "a report that had already timed out as the controller dropped. If the library on the robot is newer, it "
               "did lose power: check its power leads too.")
# The saved session, with other names: the line twice (the Driver Station keeps a warning twice), then the drops.
AS_SAVED = ([(23.3, REBOOTED.format(n="Intake"))] * 2
            + [(23.8, GONE.format(n=n)) for n in ("backright drive", "frontright steer", "frontright drive")]
            + [(23.8, GONE.format(n="Intake")), (23.9, GONE.format(n="backright steer"))])


def reboot(t, n="Intake"):
    return (t, REBOOTED.format(n=n))


def drop(t, n="Intake"):
    return (t, GONE.format(n=n))


def told(events):
    return D._told(events) or {}


def java(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


class TheLibrary(unittest.TestCase):
    def test_no_flag_is_read_without_the_fault_report_in_hand(self):
        src = java("SparkChannel.java")
        self.assertIn("private boolean faultFrameHeard() {\n    return spark.getPeriodicStatus1() != null;\n  }", src)
        for guarded in ("return faultFrameHeard() && spark.hasStickyWarning() && spark.getStickyWarnings().hasReset;",
                        "return !simulation && faultFrameHeard() && spark.hasActiveWarning() && spark.getWarnings().brownout;",
                        "if (simulation || !faultFrameHeard()) {\n      return StickyLog.UNKNOWN;\n    }",
                        "public String activeFaults() {\n    if (simulation || !faultFrameHeard()) {\n      return \"\";\n    }",
                        "if (simulation || !faultFrameHeard() || !spark.hasStickyFault()) {\n      return \"\";\n    }"):
            self.assertIn(guarded, src)

    def test_every_read_of_a_flag_outside_startup_is_behind_it(self):
        """Startup's reads sit behind the same question already (StickyLog.Boot's frameHeard, decision 437)."""
        src = java("SparkChannel.java")
        start, seen = src.index("public long faultBits() {"), 0
        for call in ("spark.getFaults()", "spark.getStickyFaults()", "spark.getWarnings()", "spark.getStickyWarnings()",
                     "spark.hasStickyWarning()", "spark.hasActiveWarning()", "spark.hasActiveFault()", "spark.hasStickyFault()"):
            at = src.find(call, start)
            while at >= 0:
                method = src[src.rfind("\n  public ", 0, at):at]
                self.assertIn("faultFrameHeard()", method, call)
                seen += 1
                at = src.find(call, at + 1)
        self.assertGreaterEqual(seen, 10)

    def test_an_unknown_reading_keeps_the_last_known_one(self):
        self.assertIn("long bits = m.channel.faultBits();\n      if (bits != StickyLog.UNKNOWN) {\n        m.faultBits = bits;\n      }",
                      java("MotorGuard.java"))

    def test_the_drive_motors_words_too(self):
        src = java("YagslDrivetrainIO.java")
        self.assertIn("boolean heard = SwerveDriveTelemetry.isSimulation || s.getPeriodicStatus1() != null;", src)
        self.assertIn("if (heard && s.hasActiveFault()) {", src)
        self.assertIn("if (heard && s.hasActiveWarning()) {", src)


class Reads(unittest.TestCase):
    def test_the_saved_session(self):
        got = told(AS_SAVED)
        self.assertNotIn("rebooted", got)
        self.assertEqual([g for g in got["can_gone"] if "said_reboot_s" in g],
                         [{"name": "Intake", "times": 1, "at_s": 23, "said_reboot_s": 0.5}])

    def test_how_soon_is_too_soon(self):
        self.assertEqual(D.REBOOT_DOUBT_S, 2.0)
        self.assertNotIn("rebooted", told([reboot(20.0), drop(22.0)]))
        late = told([reboot(20.0), drop(22.5)])
        self.assertEqual(late["rebooted"], [{"name": "Intake", "times": 1, "at_s": 20.0}])
        self.assertNotIn("said_reboot_s", late["can_gone"][0])

    def test_only_its_own_drop_puts_it_in_doubt(self):
        got = told([reboot(23.3), drop(23.8, "Shooter")])
        self.assertEqual(got["rebooted"], [{"name": "Intake", "times": 1, "at_s": 23.3, "then_gone_s": 0.5}])
        self.assertNotIn("said_reboot_s", got["can_gone"][0])

    def test_a_reboot_it_did_have_earlier_still_counts(self):
        got = told([reboot(5.0), reboot(23.3), drop(23.8)])
        self.assertEqual(got["rebooted"], [{"name": "Intake", "times": 1, "at_s": 5.0}])
        self.assertEqual(got["can_gone"][0]["said_reboot_s"], 0.5)

    def test_its_own_drop_is_not_what_a_real_reboot_is_tied_to(self):
        """A reboot is tied to other controllers dropping: its own, later, is its own story."""
        self.assertNotIn("then_gone_s", told([reboot(20.0), drop(23.0)])["rebooted"][0])

    def test_a_match_logs_console_reads_the_same(self):
        got = D.told_from_console(AS_SAVED)
        self.assertNotIn("rebooted", got)
        self.assertEqual(got["can_gone"][3]["said_reboot_s"], 0.5)


class Finding(unittest.TestCase):
    def test_the_saved_session_says_a_drop_and_no_reboot(self):
        got = found(AS_SAVED)
        self.assertNotIn("dslog-rebooted", got)
        why = got["dslog-can-gone"]["why"]
        self.assertIn(" The motor check also said Intake had rebooted, 0.5 s before dropping. " + NOT_COUNTED, why)
        for words in ("power was part of it", "stayed on the bus", "check the power to Intake first"):
            self.assertNotIn(words, why)
        self.assertIn("All 5 dropped in the same moment", why)

    def test_several(self):
        why = found([reboot(23.3), reboot(23.4, "Shooter"), drop(23.8), drop(23.8, "Shooter")])["dslog-can-gone"]["why"]
        self.assertIn("The motor check also said Intake and Shooter had rebooted, 0.4 s before dropping. " + NOT_COUNTED, why)

    def test_one_in_doubt_beside_one_that_is_real(self):
        got = found([reboot(23.3), reboot(23.3, "Shooter"), drop(23.8), drop(23.8, "Feeder")])
        self.assertEqual(got["dslog-rebooted"]["title"], "Shooter rebooted: it lost power for a moment")
        why = got["dslog-can-gone"]["why"]
        self.assertIn("Shooter had rebooted 0.5 s before (it lost power for a moment) and stayed on the bus.", why)
        self.assertIn("The motor check also said Intake had rebooted, 0.5 s before dropping.", why)
        self.assertIn("Intake and Feeder dropped off the CAN bus 0.5 s later (that line)", got["dslog-rebooted"]["why"])

    def test_no_such_line_adds_nothing(self):
        self.assertNotIn("not counted", found([drop(23.8)])["dslog-can-gone"]["why"])


class AfterTheMatch(unittest.TestCase):
    def test_it_is_a_dropout_and_not_a_reboot(self):
        got = PM.ds_only(9990, 5, [(1000.0, session("a", told=told(AS_SAVED)))])
        kinds = [x["kind"] for x in got["issues"]]
        self.assertIn("dropout", kinds)
        self.assertNotIn("reboot", kinds)

    def test_old_reads_are_read_again(self):
        self.assertGreaterEqual(PM.READ_VERSION, 15)


class Troubleshoot(unittest.TestCase):
    def test_it_is_no_evidence_about_the_power_connections(self):
        net = {"checks": [{"id": f["id"], "level": f["level"], "title": f["title"]} for f in found(AS_SAVED).values()]}
        got = {c["short"]: c for c in diagnose.evaluate("cuts_out", net=net)["checks"]}
        for short in ("Powerpoles clicked and flush", "PDH terminals clamped"):
            self.assertIsNone(got[short].get("suggest"), short)


class TheMatchLog(unittest.TestCase):
    """A match log's own motor rows count resets (the library's counter): an older library counted this one too."""

    def series(self, reset_at, gone_from, gone_to=None):
        b = "/RealOutputs/Motors/Intake/"
        ts = [round(0.5 + 0.02 * i, 2) for i in range(int(60 / 0.02))]
        return {"/DriverStation/Enabled": [(0.5, False), (1.0, True), (59.0, False)],
                "/DriverStation/Autonomous": [(0.5, False)],
                b + "Present": [(t, not (gone_from <= t < (gone_to or 1e9))) for t in ts],
                b + "Resets": [(t, 1 if t >= reset_at else 0) for t in ts]}

    def kinds(self, *args):
        return [e["kind"] for e in L.summarize(self.series(*args))["events"] if e.get("kind") in ("reboot", "dropout")]

    def test_the_two_readers_use_the_same_limit(self):
        self.assertEqual(L.REBOOT_DOUBT_S, D.REBOOT_DOUBT_S)

    def test_counted_as_it_dropped_it_is_not_a_reboot(self):
        self.assertEqual(self.kinds(23.3, 23.8), ["dropout"])

    def test_a_reboot_on_its_own_is_one(self):
        self.assertEqual(self.kinds(23.3, 1e9), ["reboot"])

    def test_back_from_a_drop_with_a_reboot_is_one(self):
        """Power went and came back: off the bus first, then its reset flag."""
        self.assertEqual(sorted(self.kinds(25.0, 23.8, 24.9)), ["dropout", "reboot"])

    def test_a_drop_well_after_a_reboot_leaves_it(self):
        self.assertEqual(sorted(self.kinds(23.3, 30.0)), ["dropout", "reboot"])


if __name__ == "__main__":
    unittest.main()
