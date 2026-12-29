"""Decision 476: what the robot code and its libraries told the Driver Station in words becomes findings.

With the standard Driver Station's logs, a robot code crash was never a finding (only the 2027 Driver
Station's log format was read for one), and the libraries' plainest lines were ignored: a controller
that didn't answer as the code set it up, a SPARK MAX in code that is really a SPARK Flex, a button no
controller had, the camera computer not there. Every line here is made up, in the library's wording."""

import os
import re
import unittest
from pathlib import Path

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_dslog import dsevents_bytes, dslog_bytes, record
from slothtune.tests.test_ds_only_459 import session

REPO = Path(__file__).resolve().parents[3]
JAVA = REPO / "common" / "slothtune" / "java" / "frc" / "lib" / "slothtune"

CRASH = ("Error at com.revrobotics.spark.SparkBase.configure(SparkBase.java:352): Unhandled exception instantiating robot "
         "com.revrobotics.spark.SparkBase java.lang.IllegalStateException: Invalid parameter value, parameter id "
         "Unhandled exception instantiating robot com.revrobotics.spark.SparkBase java.lang.IllegalStateException: "
         "Invalid parameter value, parameter id <init>(Shooter.java:41)\n\tat frc.robot.subsystems.Shooter.create"
         "(Shooter.java:20)\n\tat frc.robot.Robot.<init>(Robot.java:22)\n\tat frc.robot.Main.main(Main.java:23)")
QUIT = ("The robot program quit unexpectedly. This is usually due to a code error.\n The above stacktrace can help "
        "determine where the error occurred.\n See https://wpilib.org/stacktrace for more information.")
NO_ROBOT = ("Error at edu.wpi.first.wpilibj.RobotBase.runRobot(RobotBase.java:406): Could not instantiate robot "
            "com.revrobotics.spark.SparkBase!")
RUNNING = ("Unhandled exception: java.lang.NullPointerException: Cannot invoke \"frc.robot.Arm.go()\" because \"this.arm\" "
           "is null\n\tat frc.robot.RobotContainer.lambda$new$0(RobotContainer.java:55)\n\tat frc.robot.Main.main(Main.java:23)")
BUTTON = ("Warning at edu.wpi.first.wpilibj.DriverStation.reportJoystickUnpluggedWarning(DriverStation.java:1345): Joystick "
          "Button 7 on port 0 not available, check if controller is plugged in Joystick Button 7 on port 0 not available, "
          "check if controller is plugged in")
SLOW = "Driver Station not keeping up with protocol rates"
NOT_MAX = ("Warning at com.revrobotics.spark.SparkMax.<init>(SparkMax.java:80): CANSparkMax object created for CAN ID {i}, "
           "which is not a SPARK MAX. Some functionalities may not work.")
TIMED_OUT = "[Spark Flex] IDs: 1, [Spark Max] IDs: 2, 4, timed out while waiting for Set parameter ID 21: HAL: CAN Receive has Timed Out"
# Decision 485: a report the controller sends by itself that didn't come. Not a setting that wasn't taken.
NOT_REPORTING = "[Spark Max] IDs: 9, timed out while waiting for Period Status 2: HAL: CAN Receive has Timed Out"
NO_FIRMWARE = ("[Spark Max] IDs: 6, Unable to retrieve SPARK firmware version. Please verify the deviceID field matches the "
               "configured CAN ID of the controller, and that the controller is connected to the CAN Bus.")
YAGSL = "Warning at swervelib.motors.SparkMaxSwerve.configureSparkMax(SparkMaxSwerve.java:147): Failure configuring motor 8"
GONE = ("[motors] {n} dropped off the CAN bus. Check its CAN plugs and the cable before it. [slothtune] motors: {n} dropped "
        "off the CAN bus. Check its CAN plugs and the cable before it.")
GYRO = ("Warning at com.reduxrobotics.canand.CanandSettingsManager.setSettings(CanandSettingsManager.java:313): 2 settings "
        "could not be applied to Canandgyro[device_id=12]")
NO_CAMERA = ("Could not find **any** PhotonVision coprocessors on NetworkTables. Double check that PhotonVision is running, "
             "and that your camera is connected!")
NOT_STARTED = ("PhotonVision coprocessor at path /photonvision/front has not reported a message interface UUID - is your "
               "coprocessor's camera started?")
NO_CLOCK = ("PhotonVision coprocessor at path /photonvision/front is not connected to the TimeSyncServer? It's been 12.5s "
            "since the coprocessor last heard a pong.")
NO_NAME = "PhotonVision coprocessor at path /photonvision/Front not found on NetworkTables. Double check that your camera names match!"
VERSIONS = ("Photon version v2026.3.4 (message definition version abc) does not match coprocessor version v2026.2.1 "
            "(message definition version def)!")
RAILS = "Info Rail Faults: 6V - 0, 5V - 2, 3.3V - 0."
TIMEOUT = "Info Communications Timeout: {n} Input Voltage Brownouts: 0."        # decision 478
ESTOP = "DS Spacebar EStop"                                                     # decision 479

# Everything at once, each often enough and for long enough to be a finding.
# Decision 488: Sloth Tune's robot library saying what its own call costs each loop, while the robot runs.
LIBRARY_LOOP = ("[slothtune] Sloth Tune's loop: 10.6 ms a loop on average (warns over 10): motor data 2.8; motor guard 2.1; "
                "AdvantageKit 1.6; live data 1.5; tests 1.0;")
# Decision 489: and its count of the loops that ran late, under whose time they were.
LATE_LOOPS = ("[slothtune] 14 robot loops ran late in 60 s enabled (over 30 ms, the longest 41 ms): 9 with garbage "
              "collection, 1 in Sloth Tune's own call, 4 in the robot's other code.")
# Decision 490: Sloth Tune's motor check saying a controller restarted because it lost power.
REBOOTED = ("[motors] {n} rebooted: it lost power for a moment. Check its power leads, the PDH port and its breaker. "
            "[slothtune] motors: {n} rebooted: it lost power for a moment. Check its power leads, the PDH port and its breaker.")
GYRO_REBOOT = "[motors] The gyro lost power for a moment and restarted: the robot's heading may be wrong."
EVERYTHING = ([(10, CRASH), (10, QUIT), (11, NO_ROBOT), (20, NOT_MAX.format(i=5)), (21, GYRO), (22, RAILS), (23, VERSIONS)]
              + [(30 + i, TIMED_OUT) for i in range(3)] + [(40 + i, GONE.format(n="backright drive")) for i in range(2)]
              + [(50 + i, BUTTON) for i in range(6)] + [(60 + i, SLOW) for i in range(5)]
              + [(100, NO_CAMERA), (200, NO_CAMERA), (100, NO_NAME), (200, NO_NAME)]
              + [(70, TIMEOUT.format(n=1)), (80, TIMEOUT.format(n=2)), (90, ESTOP)]
              + [(110 + i, NOT_REPORTING) for i in range(3)] + [(150, LIBRARY_LOOP), (151, LATE_LOOPS)]
              + [(160, REBOOTED.format(n="Intake")), (170, GYRO_REBOOT)])
IDS = {"dslog-crash", "dslog-can-gone", "dslog-spark-config", "dslog-spark-quiet", "dslog-spark-kind", "dslog-gyro-config", "dslog-camera-gone",
       "dslog-camera-name", "dslog-camera-version", "dslog-rails", "dslog-ds-slow", "dslog-joystick",
       "dslog-comms-timeout", "dslog-estop", "dslog-library-loop", "dslog-late-loops", "dslog-rebooted", "dslog-gyro-reboot"}


def found(events, where="In the last session"):
    return {f["id"]: f for f in D.told_findings(D._told(events), where)}


class Reads(unittest.TestCase):
    def test_a_crash_as_the_code_starts_is_one_crash_with_its_error_and_its_line(self):
        got = D._told([(12, CRASH), (12, QUIT), (13, NO_ROBOT)])
        self.assertEqual(got, {"crashes": [{"at_s": 12, "text": "java.lang.IllegalStateException: Invalid parameter value, "
                                            "parameter id", "where": "Shooter.java:41", "starting": True}]})

    def test_a_crash_while_running_has_the_line_of_the_robots_own_code(self):
        c = D._told([(40, RUNNING), (40, QUIT)])["crashes"]
        self.assertEqual(len(c), 1)
        self.assertEqual((c[0]["where"], c[0]["starting"]), ("RobotContainer.java:55", False))
        self.assertTrue(c[0]["text"].startswith("java.lang.NullPointerException: Cannot invoke"))
        self.assertNotIn("RobotContainer.java", c[0]["text"], "the stack is not the error")

    def test_crashes_far_apart_are_counted_each(self):
        self.assertEqual([c["at_s"] for c in D._told([(12, CRASH), (13, NO_ROBOT), (40, CRASH), (300, QUIT)])["crashes"]], [12, 40, 300])

    def test_the_line_every_robot_starts_from_is_not_where_it_crashed(self):
        c = D._told([(5, "Unhandled exception: java.lang.RuntimeException: no\n\tat frc.robot.Main.main(Main.java:23)")])["crashes"][0]
        self.assertIsNone(c["where"])
        self.assertEqual(c["text"], "java.lang.RuntimeException: no")
        self.assertEqual(D._told([(5, QUIT)])["crashes"][0]["text"], "", "a crash line with no error named is still a crash")

    def test_a_warning_the_driver_station_keeps_twice_counts_once_a_second(self):
        got = D._told([(5 + i, BUTTON) for i in range(8)] + [(9, BUTTON.replace("Button 7 on port 0", "Axis 4 on port 1"))])
        self.assertEqual(got["joystick"], [{"what": "Button 7", "port": 0, "times": 8}, {"what": "Axis 4", "port": 1, "times": 1}])
        self.assertEqual(D._told([(1, SLOW), (1, SLOW + " " + SLOW), (7, SLOW)])["ds_slow"], 2)

    def test_revlib_names_each_controller_that_did_not_answer(self):
        got = D._told([(3, TIMED_OUT), (3, TIMED_OUT), (4, TIMED_OUT), (5, NO_FIRMWARE), (6, YAGSL), (7, YAGSL.replace("8", "2"))])
        self.assertEqual(got["spark_config"], [
            {"id": 1, "kind": "SPARK Flex", "said": "timed out while waiting for Set parameter ID 21", "times": 2},
            {"id": 2, "kind": "SPARK MAX", "said": "timed out while waiting for Set parameter ID 21", "times": 3},
            {"id": 4, "kind": "SPARK MAX", "said": "timed out while waiting for Set parameter ID 21", "times": 2},
            {"id": 6, "kind": "SPARK MAX", "said": "Unable to retrieve SPARK firmware version", "times": 1},
            {"id": 8, "kind": None, "said": "Failure configuring motor 8", "times": 1}])
        self.assertEqual([D.spark_name(d) for d in got["spark_config"]][-2:], ["SPARK MAX 6", "motor 8"])
        long = "[Spark Max] IDs: 2, timed out while waiting for Persist Parameters: HAL: CAN Receive has Timed Out"
        self.assertEqual(D._told([(1, long)])["spark_config"][0]["said"], "timed out while waiting for Persist Parameters")

    def test_the_rest_of_what_the_libraries_say(self):
        got = D._told([(1, NOT_MAX.format(i=3)), (1, NOT_MAX.format(i=1)), (2, NOT_MAX.format(i=7).replace("Max", "Flex").replace("MAX", "Flex")),
                       (3, GONE.format(n="backright drive")), (9, GONE.format(n="backright drive")), (4, GONE.format(n="Intake")),
                       (5, GYRO), (6, RAILS), (7, "Info Rail Faults: 6V - 0, 5V - 1, 3.3V - 0.")])
        self.assertEqual(got["spark_kind"], [{"id": 1, "made_as": "SPARK MAX"}, {"id": 3, "made_as": "SPARK MAX"},
                                             {"id": 7, "made_as": "SPARK Flex"}])
        self.assertEqual(got["can_gone"], [{"name": "backright drive", "times": 2, "at_s": 3}, {"name": "Intake", "times": 1, "at_s": 4}])
        self.assertEqual(got["gyro_config"], [{"id": 12, "settings": 2}])
        self.assertEqual(got["rails"], {"5V": 2}, "the roboRIO's count since it started: the highest, and only a rail that faulted")

    def test_photonlibs_lines_by_kind_with_how_long_each_was_said(self):
        cams = D._told([(10, NO_CAMERA), (130, NO_CAMERA), (10, NOT_STARTED), (20, NO_CLOCK), (30, NO_NAME), (40, VERSIONS)])["camera"]
        by = {(c["kind"], c["name"]): c for c in cams}
        self.assertEqual(set(by), {("none", None), ("started", "front"), ("clock", "front"), ("name", "Front"), ("version", None)})
        self.assertEqual((by[("none", None)]["times"], by[("none", None)]["span_s"]), (2, 120))
        self.assertEqual((by[("version", None)]["lib"], by[("version", None)]["coprocessor"]), ("v2026.3.4", "v2026.2.1"))

    def test_a_session_that_says_none_of_it(self):
        quiet = [(1, "NT: Got a NT4 connection from 10.99.90.5 port 5810"), (2, ""), (3, "Info Rail Faults: 6V - 0, 5V - 0, 3.3V - 0.")]
        self.assertIsNone(D._told(quiet))
        self.assertEqual(D.told_findings(None), [])
        log = D.read_dslog(dslog_bytes([record("teleop") for _ in range(50)]))
        self.assertIsNone(D.summary(log, D.read_dsevents(dsevents_bytes(quiet)), "s", tests=[])["told"])
        self.assertEqual({c["id"] for c in D.checks(D.summary(log, D.read_dsevents(dsevents_bytes(quiet)), "s", tests=[]))} & IDS, set())

    def test_the_robot_librarys_own_line_is_the_one_read(self):
        java = (JAVA / "MotorGuard.java").read_text(encoding="utf-8")
        m = re.search(r'm\.name \+ "( dropped off the CAN bus\.[^"]*)"', java)
        self.assertTrue(m, "MotorGuard.java's line for a motor off the CAN bus")
        self.assertIn('reportWarning("[motors] " + text', (JAVA / "SlothTune.java").read_text(encoding="utf-8"))
        self.assertEqual(D._told([(1, "[motors] elevator left" + m.group(1))])["can_gone"], [{"name": "elevator left", "times": 1, "at_s": 1}])


class Findings(unittest.TestCase):
    def test_everything_a_session_can_say_is_a_finding_and_none_is_ever_ok(self):
        got = found(EVERYTHING)
        self.assertEqual(set(got), IDS)
        self.assertEqual({f["level"] for f in got.values()}, {"fail", "warn"}, "saying nothing proves nothing: no ok")
        self.assertEqual([f["id"] for f in D.told_findings(D._told(EVERYTHING))][0], "dslog-crash", "the worst first")
        for f in got.values():
            self.assertTrue(f["title"] and f["why"].startswith("In the last session, ") and f["parts"], f["id"])
            for p in f["parts"]:
                self.assertTrue(p["text"].endswith(".") and p["count"] >= 1, f["id"])

    def test_the_crash_says_the_error_the_line_and_what_to_do(self):
        f = found([(12, CRASH), (13, NO_ROBOT), (60, CRASH)], "In the session s1")["dslog-crash"]
        self.assertEqual((f["level"], f["title"]), ("fail", "The robot code crashed 2 times as it started"))
        self.assertIn("In the session s1, the robot code stopped with this error: java.lang.IllegalStateException", f["why"])
        self.assertIn("The first line of this robot's code in it is Shooter.java:41.", f["why"])
        self.assertIn("it never ran", f["why"])
        self.assertEqual(len(f["parts"]), 2)
        run = found([(40, RUNNING)])["dslog-crash"]
        self.assertEqual(run["title"], "The robot code crashed 1 time")
        self.assertIn("While the code restarts", run["why"])

    def test_a_thing_said_once_in_passing_is_not_a_finding(self):
        self.assertNotIn("dslog-joystick", found([(5 + i, BUTTON) for i in range(D.JOYSTICK_MIN_S - 1)]))
        self.assertIn("for about 5 s", found([(5 + i, BUTTON) for i in range(D.JOYSTICK_MIN_S)])["dslog-joystick"]["title"])
        self.assertNotIn("dslog-ds-slow", found([(i, SLOW) for i in range(D.DS_SLOW_MIN - 1)]))
        self.assertEqual(found([(i, SLOW) for i in range(D.DS_SLOW_MIN)])["dslog-ds-slow"]["title"], "The Driver Station fell behind 5 times")
        self.assertEqual(found([(10, NO_CAMERA), (60, NO_CAMERA), (10, NO_NAME), (60, NO_NAME)]), {}, "a camera computer still booting")
        self.assertIn("dslog-camera-version", found([(10, VERSIONS)]), "a version that doesn't match is never just booting")

    def test_one_late_answer_is_a_line_to_read_and_three_are_a_warning(self):
        once = found([(3, NO_FIRMWARE)])["dslog-spark-config"]
        self.assertEqual((once["level"], once["parts"]), ("info", []))
        self.assertEqual(once["title"], "SPARK MAX 6 didn't answer as the code set it up, 1 time")
        often = found([(3 + i, TIMED_OUT) for i in range(3)])["dslog-spark-config"]
        self.assertEqual(often["level"], "warn")
        self.assertEqual(often["title"], "SPARK Flex 1, SPARK MAX 2 and SPARK MAX 4 didn't answer as the code set them up")
        self.assertEqual({p["sub"] for p in often["parts"]}, {"SPARK Flex 1, SPARK MAX 2 and SPARK MAX 4"}, "one trouble")
        self.assertEqual(len(often["parts"]), 3, "with a line for each controller")
        self.assertIn("'[Spark Flex] IDs: 1, timed out while waiting for Set parameter ID 21'", often["why"])

    def test_a_spark_that_did_not_answer_is_not_a_wrong_kind(self):
        """REVLib says "not a SPARK MAX" of a controller it can't hear at all: the real sessions had both."""
        quiet = found([(1, NOT_MAX.format(i=2)), (1, NOT_MAX.format(i=4))] + [(3 + i, TIMED_OUT) for i in range(3)])
        self.assertNotIn("dslog-spark-kind", quiet)
        self.assertIn("REVLib also couldn't tell what kind of controller is at CAN ID 2 and 4", quiet["dslog-spark-config"]["why"])
        wrong = found([(1, NOT_MAX.format(i=i)) for i in (1, 3, 5, 7)])
        self.assertEqual(wrong["dslog-spark-kind"]["title"], "CAN ID 1, 3, 5 and 7: the code says SPARK MAX, the controller is another kind")
        self.assertIn("'CANSparkMax object created for CAN ID 1, which is not a SPARK MAX.", wrong["dslog-spark-kind"]["why"])
        self.assertEqual([p["sub"] for p in wrong["dslog-spark-kind"]["parts"]], ["CAN ID 1, 3, 5 and 7"] * 4)

    def test_the_camera_by_what_photonlib_said(self):
        gone = found([(10, NO_CAMERA), (130, NO_CAMERA), (10, NOT_STARTED), (130, NOT_STARTED)])["dslog-camera-gone"]
        self.assertEqual(gone["title"], "The robot code found no PhotonVision camera computer, for 120 s")
        only = found([(10, NOT_STARTED), (130, NOT_STARTED)])["dslog-camera-gone"]
        self.assertEqual(only["title"], "PhotonVision's camera front didn't start, for 120 s")
        self.assertEqual(found([(10, NO_CLOCK), (130, NO_CLOCK)])["dslog-camera-gone"]["title"],
                         "The camera computer for front wasn't answering the robot, for 120 s")
        self.assertEqual(found([(10, NO_NAME), (130, NO_NAME)])["dslog-camera-name"]["title"], "PhotonVision has no camera named Front")
        self.assertEqual(found([(10, VERSIONS)])["dslog-camera-version"]["title"],
                         "PhotonLib v2026.3.4 in the robot code doesn't match PhotonVision v2026.2.1 on the camera computer")

    def test_the_small_ones(self):
        got = found([(1, GONE.format(n="Intake")), (2, GYRO), (3, RAILS)])
        self.assertEqual(got["dslog-can-gone"]["title"], "Intake dropped off the CAN bus 1 time")
        self.assertEqual(got["dslog-gyro-config"]["title"], "The Canandgyro (CAN ID 12) didn't take 2 of its settings")
        self.assertEqual(got["dslog-rails"]["title"], "The roboRIO's 5V rail faulted 2 times")
        many = found([(1, GONE.format(n=n)) for n in ("b", "a", "c", "d", "e", "f")])["dslog-can-gone"]
        self.assertEqual(many["title"], "b, a, c, d and 2 more dropped off the CAN bus", "in the order they dropped")
        self.assertEqual({p["sub"] for p in many["parts"]}, {"b, a, c, d, e, f"}, "together, they are one trouble")

    def test_a_session_becomes_checks_with_its_name(self):
        log = D.read_dslog(dslog_bytes([record("teleop") for _ in range(50)]))
        s = D.summary(log, D.read_dsevents(dsevents_bytes([(12, CRASH), (13, NO_ROBOT)] + [(30 + i, TIMED_OUT) for i in range(3)])),
                      "2026_12_07 17_30_00 Mon", tests=[])
        by = {c["id"]: c for c in D.checks(s)}
        self.assertEqual((by["dslog-crash"]["level"], by["dslog-crash"]["group"]), ("fail", D.GROUP))
        self.assertTrue(by["dslog-crash"]["why"].startswith("In the session 2026_12_07 17_30_00 Mon, the robot code stopped"))
        self.assertEqual(by["dslog-spark-config"]["level"], "warn")


class Troubleshoot(unittest.TestCase):
    WIRED = {k: v["net"] for k, v in diagnose.MORE_EVIDENCE.items() if any(x in IDS for x in v.get("net", []))}

    def test_every_finding_but_the_rails_answers_a_check(self):
        # dslog-laptop-cpu (decision 482) shares a check with them: the laptop's own reading, not said in words.
        # dslog-no-code (decision 486) shares the crash's check: the log's records, not said in words.
        # dslog-stall shares the loop check with the library's own word (decision 488): the log's records again.
        # dslog-pdh-gone shares the CAN plug check with the drops (decision 493): the log's records once more.
        # dslog-code-restart and dslog-rio-restart share the crash's (decision 623): what lies between two logs.
        wired = ({x for ids in self.WIRED.values() for x in ids}
                 - {"dslog-laptop-cpu", "dslog-no-code", "dslog-stall", "dslog-pdh-gone", "dslog-code-restart", "dslog-rio-restart"})
        self.assertEqual(wired, IDS - {"dslog-rails", "dslog-estop"},
                         "the rails have no check that asks about them; an E-stop in an older session is not the "
                         "robot E-stopped now, which the robot itself says (decision 479)")
        self.assertGreaterEqual(len(self.WIRED), 15)

    def test_a_crash_answers_no_and_a_warning_suggests_it(self):
        for (sid, short), ids in self.WIRED.items():
            for cid in ids:
                level = "fail" if cid == "dslog-crash" else "warn"
                net = {"checks": [{"id": cid, "level": level, "title": "What the robot said"}]}
                c = next(x for x in diagnose.evaluate(sid, net=net)["checks"] if x["short"] == short)
                self.assertEqual(c["evidence"], ["What the robot said"], (sid, short, cid))
                if level == "fail":
                    self.assertEqual(c.get("auto_answer"), "no", (sid, short))
                else:
                    self.assertEqual((c.get("suggest"), c.get("suggest_by")), ("no", "net"), (sid, short, cid))

    def test_nothing_said_and_a_line_to_read_change_no_check(self):
        for (sid, short), ids in self.WIRED.items():
            for net in ({"checks": []}, {"checks": [{"id": x, "level": "info", "title": "t"} for x in ids]}):
                c = next(x for x in diagnose.evaluate(sid, net=net)["checks"] if x["short"] == short)
                self.assertNotIn("auto_answer", c, (sid, short))
                self.assertNotEqual(c.get("suggest_by"), "net", (sid, short))


class AfterTheMatch(unittest.TestCase):
    def told(self, events):
        return D._told(events)

    def test_what_the_robot_said_is_followed_from_session_to_session(self):
        newest = self.told([(12, CRASH), (13, NO_ROBOT)] + [(30 + i, TIMED_OUT) for i in range(4)] + [(50, GONE.format(n="Intake"))])
        older = self.told([(30 + i, TIMED_OUT) for i in range(3)] + [(50 + i, BUTTON) for i in range(30)])
        got = PM.ds_only(9990, 5, [(2000.0, session("b", told=newest)), (1000.0, session("a", told=older))])
        by = {x["key"]: x for x in got["issues"]}
        self.assertEqual((by["code_crash:"]["level"], by["code_crash:"]["counts"], by["code_crash:"]["title"]),
                         ("bad", [0, 1], "The robot code crashed"))
        self.assertEqual(by["code_crash:"]["symptom"], "no_robot_code")
        self.assertIn("java.lang.IllegalStateException", by["code_crash:"]["evidence"][0]["items"][0]["text"])
        three = by["spark_config:SPARK Flex 1, SPARK MAX 2 and SPARK MAX 4"]
        self.assertEqual(three["title"], "Didn't answer when sent its settings: SPARK Flex 1, SPARK MAX 2 and SPARK MAX 4")
        self.assertEqual(three["counts"], [9, 12], "three controllers, 3 and then 4 times each: one trouble, getting worse")
        self.assertEqual(by["dropout:Intake"]["title"], "Off the CAN bus: Intake")
        self.assertFalse(any("joystick" in k or "Button" in k for k in by), "a missing button is the Driver Station's setup")
        self.assertFalse(any("crashing" in c for c in got["clean"]))

    def test_no_crash_is_said_to_be_clean(self):
        got = PM.ds_only(9990, 5, [(1000.0, session("a"))])
        self.assertIn("The robot code crashing: no sign of it in 1 session", got["clean"])
        self.assertIn("only what the robot code said in words", got["cant_see"][0])

    def test_a_drop_the_match_log_already_has_is_not_counted_twice(self):
        ds = [session("a", told=self.told([(50, GONE.format(n="Intake"))]))]
        match = {"name": "m1", "label": "Match 1", "events": [{"kind": "dropout", "where": {"devices": ["Intake"]}, "when": "50 s",
                                                               "text": "Intake stopped answering.", "level": "error"}]}
        self.assertEqual([x["counts"] for x in PM.issues([match], ds) if x["kind"] == "dropout"], [[1]])
        self.assertEqual([x["counts"] for x in PM.issues([dict(match, events=[])], ds) if x["kind"] == "dropout"], [[1]])

    def test_every_kind_has_its_words_causes_and_a_real_problem_to_open(self):
        told = dict(D._told(EVERYTHING), restarts=[{"at_s": 400.0, "length_s": 28.0, "kind": k} for k in ("code", "rio")])
        self.assertEqual(set(PM.TOLD_KINDS), {f["kind"] for f in D.told_findings(told)} - {"joystick"})
        for kind in set(PM.TOLD_KINDS.values()):
            cat = PM.CATALOG[kind]
            self.assertTrue(cat["title"] and cat["what"] and cat["level"] in ("bad", "warn"), kind)
            self.assertGreaterEqual(len(cat["causes"]), 1, kind)
            for c in cat["causes"]:
                self.assertTrue(c["cause"] and c["check"] and c["fix"], kind)
            if cat.get("symptom"):
                self.assertIn(cat["symptom"], diagnose.BY_ID, kind)
            if cat.get("title_sub"):
                self.assertIn("thing", cat["title_sub"].format(sub="thing"), kind)

    def test_each_device_gets_its_own_title(self):
        told = self.told([(20, NOT_MAX.format(i=5)), (21, GYRO), (22, RAILS), (100, NO_NAME), (200, NO_NAME)]
                         + [(60 + i, SLOW) for i in range(5)])
        got = PM.ds_only(9990, 5, [(1000.0, session("a", told=told))])
        titles = {x["title"] for x in got["issues"]}
        self.assertLessEqual({"CAN ID 5: the code names another kind of motor controller than the one there",
                              "The Canandgyro (CAN ID 12) didn't take its settings", "The roboRIO's 5V rail faulted",
                              "PhotonVision has no camera named Front", "The Driver Station laptop fell behind"}, titles)


if __name__ == "__main__":
    unittest.main()
