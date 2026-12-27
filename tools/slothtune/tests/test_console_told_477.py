"""Decision 477: what the robot code printed, read from the robot's own match log.

The laptop in the pit pulls the robot's logs after a match and never ran its Driver Station, so what
decision 476 reads (a controller off the CAN bus, a SPARK that didn't answer, a camera that never came
up) was not there for it. The same reader now reads AdvantageKit's Console output in the match log, for
After the match and for Troubleshoot's checks from the robot's last log.

The lines are made up in the libraries' own wording (test_ds_told_476), as a robot prints them: one
record of the console can hold several lines. No real match log with console lines was at hand to check
this against: the first one off a robot is the real test.
"""

import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import (BUTTON, EVERYTHING, GONE, IDS, NO_CAMERA, RAILS, RUNNING, SLOW,
                                              TIMED_OUT)

# What only the Driver Station's log can hold.
DS_ONLY = {"dslog-crash", "dslog-rails", "dslog-ds-slow", "dslog-comms-timeout", "dslog-estop"}


def match(name, told=None, **more):
    return dict({"name": name + ".wpilog", "label": name, "events": [], "told": told}, **more)


def no_answer(times):
    return D.told_from_console([(30 + i, TIMED_OUT) for i in range(times)])


class Reads(unittest.TestCase):
    def test_one_record_of_the_console_can_hold_several_lines(self):
        told = D.told_from_console([(40.0 + i, GONE.format(n="Intake") + "\n" + BUTTON) for i in range(6)])
        self.assertEqual(sorted(told), ["can_gone", "joystick"])
        self.assertEqual(told["can_gone"], [{"name": "Intake", "times": 6, "at_s": 40}])
        self.assertEqual(told["joystick"], [{"what": "Button 7", "port": 0, "times": 6}])

    def test_what_only_the_driver_station_hears_is_left_out(self):
        self.assertIsNone(D.told_from_console([(10, RUNNING), (20, SLOW), (30, RAILS)]),
                          "the log stops before a crash's words; the other two are the Driver Station's own lines")
        told = D.told_from_console([(10, RUNNING), (100, NO_CAMERA), (200, NO_CAMERA)])
        self.assertEqual(list(told), ["camera"])

    def test_nothing_printed_is_nothing_said(self):
        for lines in (None, [], [(1.0, None)], [(1.0, "Robot code started.")]):
            self.assertIsNone(D.told_from_console(lines))

    def test_the_two_lists_of_what_a_match_log_can_say_agree(self):
        ids = {f["id"] for f in D.told_findings(D.told_from_console(EVERYTHING))}
        self.assertEqual(ids, IDS - DS_ONLY)
        self.assertEqual(ids, {"dslog-" + x for x in diagnose.ROBOTLOG_TOLD})


class AfterTheMatch(unittest.TestCase):
    def test_a_match_with_no_driver_station_log_takes_what_its_own_log_kept(self):
        got = {x["kind"]: x for x in PM.issues([match("Qual 11", no_answer(3)), match("Qual 12", no_answer(4))])}
        three = got["spark_config"]
        self.assertEqual(three["title"], "Didn't answer when sent its settings: SPARK Flex 1, SPARK MAX 2 and SPARK MAX 4")
        self.assertEqual(three["counts"], [9, 12])
        newest = three["evidence"][0]
        self.assertEqual((newest["match"], newest["items"][0]["source"]),
                         ("Qual 12", "match log Qual 12.wpilog: what the robot code printed (a line it repeats is kept once)"))

    def test_the_driver_stations_log_is_the_one_read_when_this_laptop_has_it(self):
        ds = [session("a", told=D._told([(30 + i, TIMED_OUT) for i in range(5)]))]
        got = {x["kind"]: x for x in PM.issues([match("Qual 12", no_answer(3))], ds)}
        self.assertEqual(got["spark_config"]["counts"], [15], "its five times, not the match log's three on top")
        self.assertEqual(got["spark_config"]["evidence"][0]["items"][0]["source"], "Driver Station log a")

    def test_a_driver_station_log_that_heard_none_of_it_leaves_the_match_logs(self):
        got = {x["kind"]: x for x in PM.issues([match("Qual 12", no_answer(3))], [session("a")])}
        self.assertEqual(got["spark_config"]["counts"], [9])

    def test_a_drop_the_match_log_shows_itself_is_not_counted_twice(self):
        told = D.told_from_console([(50, GONE.format(n="Intake"))])
        event = {"kind": "dropout", "where": {"devices": ["Intake"]}, "when": "50 s", "text": "Intake stopped answering.",
                 "level": "error"}
        self.assertEqual([x["counts"] for x in PM.issues([match("m1", told, events=[event])]) if x["kind"] == "dropout"], [[1]])
        self.assertEqual([x["counts"] for x in PM.issues([match("m1", told)]) if x["kind"] == "dropout"], [[1]])

    def test_a_missing_button_is_not_a_repair(self):
        told = D.told_from_console([(50 + i, BUTTON) for i in range(30)])
        self.assertEqual(PM.issues([match("m1", told)]), [])


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class ReadMatch(unittest.TestCase):
    def write(self, name, simulated=False, other_lines=True):
        from slothtune.tests.aklogs import AkLog

        path = os.path.join(self.tmp.name, name)
        log = AkLog(path, simulated)
        t = 0.0
        while t < 12.0:
            log.put("/DriverStation/Enabled", "boolean", 0.5 <= t <= 11.5, t)
            log.put("/SystemStats/BatteryVoltage", "double", 12.3, t)
            t += 0.05
        for i in range(3):
            log.put(PM.CONSOLE, "string", (f"Shot {i} away.\n" if other_lines else "") + GONE.format(n="Intake"), 3.0 + i)
        log.close()
        return path

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = os.path.join(self.tmp.name, "reads")

    def test_a_match_logs_console_is_read_and_kept_with_the_match(self):
        read = PM.read_match(self.write("akit_q12.wpilog"), None, self.cache, [])
        self.assertEqual(read["told"], {"can_gone": [{"name": "Intake", "times": 3, "at_s": 3}]})
        again = PM.read_match(os.path.join(self.tmp.name, "akit_q12.wpilog"), None, self.cache, [])
        self.assertEqual(again["told"], read["told"], "the kept read has it too")
        got = [x for x in PM.issues([read]) if x["kind"] == "dropout"]
        self.assertEqual([(x["title"], x["counts"]) for x in got], [("Off the CAN bus: Intake", [3])])
        self.assertIn("robotlog-can-gone", {c["id"] for c in PM.log_checks(read)})

    def test_a_line_repeated_word_for_word_is_kept_once(self):
        """A match log keeps a value only when it changes (AdvantageKit; the test logs are written the same
        way), so the count from a match log is the least it was said."""
        read = PM.read_match(self.write("akit_q13.wpilog", other_lines=False), None, self.cache, [])
        self.assertEqual(read["told"], {"can_gone": [{"name": "Intake", "times": 1, "at_s": 3}]})
        item = PM.issues([read])[0]["evidence"][0]["items"][0]
        self.assertIn("a line it repeats is kept once", item["source"])

    def test_the_simulators_console_is_not_read(self):
        read = PM.read_match(self.write("sim.wpilog", simulated=True), None, self.cache, [])
        self.assertIsNone(read["told"], "no controller or camera in a simulator is real")


class Troubleshoot(unittest.TestCase):
    READ = {"label": "Qual 12", "duration_s": 150.0,
            "told": D.told_from_console([(30 + i, TIMED_OUT) for i in range(3)] + [(50, GONE.format(n="Intake"))])}

    def test_the_robots_last_log_says_them_as_checks(self):
        got = {c["id"]: c for c in PM.log_checks(self.READ)}
        self.assertEqual(sorted(got), ["robotlog-can-gone", "robotlog-restart", "robotlog-spark-config"])
        gone = got["robotlog-can-gone"]
        self.assertEqual((gone["group"], gone["level"], gone["title"]),
                         ("The robot's match log", "warn", "Intake dropped off the CAN bus 1 time"))
        self.assertTrue(gone["why"].startswith("In the robot's last log, Qual 12, Sloth Tune's motor check"))
        self.assertTrue(gone["why"].endswith("so it may have been said more often."))
        self.assertEqual(PM.log_checks(dict(self.READ, simulated=True)), [])

    def test_the_logs_own_motor_rows_say_a_drop_before_the_console_does(self):
        drop = {"kind": "dropout", "where": {"devices": ["Intake", "backright drive"]}, "when": "50 s into teleop",
                "text": "Off the CAN bus for up to 0.42 s: Intake, backright drive.", "level": "error", "value": 0.42}
        got = [c for c in PM.log_checks(dict(self.READ, events=[drop, dict(drop, value=1.5)])) if c["id"] == "robotlog-can-gone"]
        self.assertEqual(len(got), 1, "the console's line about the same drop is not a second check")
        self.assertEqual(got[0]["title"], "Intake, backright drive dropped off the CAN bus in the robot's last log, Qual 12 "
                                          "(2 times, longest 1.50 s)")
        self.assertEqual(got[0]["level"], "warn")
        self.assertIn("50 s into teleop: Off the CAN bus for up to 0.42 s", got[0]["why"])
        quiet = PM.log_checks(dict(self.READ, events=[drop]), {"dslog-can-gone": "warn"})
        self.assertNotIn("robotlog-can-gone", {c["id"] for c in quiet})

    def test_what_the_driver_stations_log_already_said_is_not_said_again(self):
        ids = lambda have: {c["id"] for c in PM.log_checks(self.READ, have)}  # noqa: E731
        self.assertNotIn("robotlog-can-gone", ids({"dslog-can-gone": "warn"}))
        self.assertIn("robotlog-spark-config", ids({"dslog-can-gone": "warn"}))
        self.assertIn("robotlog-spark-config", ids({"dslog-spark-config": "info"}),
                      "the Driver Station heard it once; the match log three times is the worse news")
        self.assertIn("robotlog-can-gone", ids({"dslog-can-gone": "skipped"}), "a level this doesn't know hides nothing")

    def test_each_answers_the_check_its_driver_station_twin_does(self):
        twins = 0
        for (sid, short), more in diagnose.MORE_EVIDENCE.items():
            net = diagnose._named(sid, short)["auto"].get("net") or []
            for cid in more.get("net") or []:
                twin = "robotlog-" + cid[6:]
                if cid[6:] in diagnose.ROBOTLOG_OWN:        # the match log's own count (decision 478)
                    self.assertIn(twin, net, (sid, short))
                    continue
                if cid in DS_ONLY or not cid.startswith("dslog-") or cid[6:] not in diagnose.ROBOTLOG_TOLD:
                    self.assertNotIn(twin, net, (sid, short))
                    continue
                twins += 1
                self.assertIn(twin, net, (sid, short))
                said = {"checks": [{"id": twin, "level": "warn", "title": "What the robot printed"}]}
                c = next(x for x in diagnose.evaluate(sid, net=said)["checks"] if x["short"] == short)
                self.assertEqual((c.get("suggest"), c.get("suggest_by"), c["evidence"]),
                                 ("no", "net", ["What the robot printed"]), (sid, short, twin))
        self.assertGreaterEqual(twins, 15)


if __name__ == "__main__":
    unittest.main()
