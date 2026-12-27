"""Decision 485: REVLib's "timed out while waiting for Period Status" is a controller off the bus.

REVLib prints "timed out while waiting for ..." for two different things. As the code sets a controller up
("Set parameter ID", "Persist Parameters", "Unable to retrieve SPARK firmware version") it is a setting
that wasn't taken. "Period Status" (also "Frame Mgr: Period Status") is a report the controller sends by
itself: the code read a value, and the report that carries it had not come.

Decision 476 read both as "didn't answer when sent its settings". In the real session where five
controllers dropped off the CAN bus mid-drive, Sloth Tune's motor check said so at 23 s and REVLib printed
the second kind for five CAN IDs from 23 s to the end of the session, 60 s later. After the match showed
that as a second trouble, 61 times, with the causes of a setting that wasn't taken.
"""

import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import GONE, NOT_MAX, NOT_REPORTING, TIMED_OUT, found

FRAME_MGR = "[Spark Flex] IDs: 1, [Spark Max] IDs: 2, timed out while waiting for Frame Mgr: Period Status 0: HAL: CAN Receive has Timed Out"
PERSIST = "[Spark Max] IDs: 2, timed out while waiting for Persist Parameters: HAL: CAN Receive has Timed Out"
FIVE = ("backright drive", "frontright steer", "frontright drive", "Intake", "backright steer")


def quiet(first, last, line=NOT_REPORTING, step=2):
    """REVLib's line every ``step`` seconds from ``first`` to ``last``."""
    return [(t, line) for t in range(first, last + 1, step)]


def the_real_session():
    """Five controllers gone at 23 s; REVLib says so of CAN ID 9 from 23 s and of 1 and 2 from 27 s, to 83 s."""
    return [(23.8, GONE.format(n=n)) for n in FIVE] + quiet(23, 79) + quiet(27, 83, FRAME_MGR)


class Reads(unittest.TestCase):
    def test_a_report_that_did_not_come_is_not_a_setting_that_was_not_taken(self):
        got = D._told(quiet(30, 34) + [(40, TIMED_OUT), (41, PERSIST)])
        self.assertEqual(got["spark_quiet"], [{"id": 9, "kind": "SPARK MAX", "said": "timed out while waiting for Period Status 2",
                                              "times": 3, "from_s": 30, "to_s": 34}])
        self.assertEqual([(d["id"], d["said"]) for d in got["spark_config"]],
                         [(1, "timed out while waiting for Set parameter ID 21"), (2, "timed out while waiting for Set parameter ID 21"),
                          (4, "timed out while waiting for Set parameter ID 21")])

    def test_the_frame_managers_wording_is_the_same_thing(self):
        got = D._told([(5, FRAME_MGR), (9, FRAME_MGR)])
        self.assertNotIn("spark_config", got)
        self.assertEqual([(d["id"], d["kind"], d["said"], d["from_s"], d["to_s"]) for d in got["spark_quiet"]],
                         [(1, "SPARK Flex", "timed out while waiting for Frame Mgr: Period Status 0", 5, 9),
                          (2, "SPARK MAX", "timed out while waiting for Frame Mgr: Period Status 0", 5, 9)])

    def test_the_motor_check_says_when_it_first_dropped(self):
        got = D._told([(50, GONE.format(n="Intake")), (12.6, GONE.format(n="Intake")), (70, GONE.format(n="arm"))])
        self.assertEqual(got["can_gone"], [{"name": "Intake", "times": 2, "at_s": 12}, {"name": "arm", "times": 1, "at_s": 70}])

    def test_a_match_logs_console_keeps_it_too(self):
        self.assertIn("spark_quiet", D.CONSOLE_TOLD)
        self.assertEqual(D.told_from_console(quiet(30, 34))["spark_quiet"][0]["times"], 3)


class Findings(unittest.TestCase):
    def test_a_controller_that_stopped_reporting_is_a_warning_of_its_own(self):
        got = found(quiet(30, 40))
        self.assertEqual(set(got), {"dslog-spark-quiet"})
        f = got["dslog-spark-quiet"]
        self.assertEqual((f["level"], f["title"]), ("warn", "SPARK MAX 9 stopped reporting on the CAN bus"))
        self.assertIn("'[Spark Max] IDs: 9, timed out while waiting for Period Status 2', 6 times from 30 s to 40 s", f["why"])
        self.assertIn("'has reset' sticky fault", f["why"])
        self.assertNotIn("setting", f["why"], "nothing about settings: none was sent")
        self.assertEqual(f["parts"], [{"sub": "SPARK MAX 9", "count": 6,
                                       "text": "SPARK MAX 9 stopped reporting on the CAN bus, 6 times (30 to 40 s): "
                                               "timed out while waiting for Period Status 2."}])

    def test_several_that_stopped_are_one_trouble_with_a_line_each(self):
        f = found(quiet(30, 40, FRAME_MGR))["dslog-spark-quiet"]
        self.assertEqual(f["title"], "SPARK Flex 1 and SPARK MAX 2 stopped reporting on the CAN bus")
        self.assertEqual([p["sub"] for p in f["parts"]], ["SPARK Flex 1 and SPARK MAX 2"] * 2)

    def test_one_late_report_as_the_code_starts_is_a_line_to_read(self):
        """Seven of the real sessions have exactly this: one line for one controller in the first second."""
        f = found([(0.4, NOT_REPORTING)])["dslog-spark-quiet"]
        self.assertEqual((f["level"], f["parts"]), ("info", []))
        self.assertEqual(f["title"], "SPARK MAX 9 was late with a report, 1 time")
        self.assertIn("nothing to fix", f["why"])
        two = found([(0.4, NOT_REPORTING), (1.2, NOT_REPORTING)])["dslog-spark-quiet"]
        self.assertEqual((two["level"], two["title"]), ("info", "SPARK MAX 9 was late with a report, 2 times"))

    def test_only_the_ones_said_often_are_named_in_the_warning(self):
        f = found(quiet(30, 40) + [(31, FRAME_MGR)])["dslog-spark-quiet"]
        self.assertEqual(f["title"], "SPARK MAX 9 stopped reporting on the CAN bus")


class TheSameDrop(unittest.TestCase):
    def test_the_real_session_is_one_trouble(self):
        got = found(the_real_session())
        self.assertEqual(set(got), {"dslog-can-gone"}, "not a second trouble, and no setting that wasn't taken")
        f = got["dslog-can-gone"]
        self.assertEqual(f["title"], "backright drive, frontright steer, frontright drive, Intake and 1 more dropped off the CAN bus")
        self.assertIn("All 5 dropped in the same moment (at 23 s): one cause, not 5.", f["why"])
        self.assertIn("the CAN plug and cable before the first of them in the chain", f["why"])
        self.assertIn("REVLib said so too, of SPARK Flex 1, SPARK MAX 2 and SPARK MAX 9: ", f["why"])
        self.assertIn("until 83 s: still gone 60 s after dropping, so this was not a blink.", f["why"])
        self.assertEqual(len(f["parts"]), 5, "its lines are the motor check's, as before")

    def test_revlibs_line_comes_first_or_after_and_is_still_that_drop(self):
        """In the real session REVLib's first line came half a second before the motor check's."""
        for first in (15, 20, 30):
            self.assertEqual(set(found([(20, GONE.format(n="Intake"))] + quiet(first, first + 2))), {"dslog-can-gone"}, first)

    def test_a_short_one_is_not_called_long(self):
        f = found([(20, GONE.format(n="Intake"))] + quiet(21, 25))["dslog-can-gone"]
        self.assertTrue(f["why"].endswith("(a report the controller sends by itself didn't come)."))
        self.assertNotIn("blink", f["why"])

    def test_one_that_stopped_at_another_time_is_another_trouble(self):
        got = found([(20, GONE.format(n="Intake"))] + quiet(100, 110))
        self.assertEqual(set(got), {"dslog-can-gone", "dslog-spark-quiet"})
        self.assertNotIn("REVLib said so too", got["dslog-can-gone"]["why"])

    def test_one_controller_or_ones_far_apart_are_not_called_one_cause(self):
        self.assertNotIn("one cause", found([(20, GONE.format(n="Intake"))])["dslog-can-gone"]["why"])
        apart = found([(20, GONE.format(n="Intake")), (90, GONE.format(n="arm"))])["dslog-can-gone"]
        self.assertNotIn("one cause", apart["why"])
        near = found([(20, GONE.format(n="Intake")), (22, GONE.format(n="arm"))])["dslog-can-gone"]
        self.assertIn("All 2 dropped in the same moment (at 20 s): one cause, not 2.", near["why"])


class NeverThere(unittest.TestCase):
    def test_a_controller_that_never_answered_its_settings_is_that_controller(self):
        """The real session where the code never started: the same CAN IDs in both kinds of line."""
        events = [(14 + i, TIMED_OUT) for i in range(3)] + quiet(97, 257, FRAME_MGR, step=10)
        got = found(events)
        self.assertEqual(set(got), {"dslog-spark-config"})
        self.assertIn("REVLib also said SPARK Flex 1 and SPARK MAX 2 sent none of their own reports after that, until 257 s: "
                      "not on the CAN bus all that time.", got["dslog-spark-config"]["why"])

    def test_one_of_them_is_its(self):
        got = found([(14 + i, TIMED_OUT.replace("[Spark Flex] IDs: 1, ", "").replace("2, 4", "9")) for i in range(3)] + quiet(97, 107))
        self.assertIn("REVLib also said SPARK MAX 9 sent none of its own reports after that, until 107 s", got["dslog-spark-config"]["why"])

    def test_it_is_still_not_a_wrong_kind(self):
        got = found([(1, NOT_MAX.format(i=2))] + [(14 + i, TIMED_OUT) for i in range(3)] + quiet(97, 107, FRAME_MGR))
        self.assertNotIn("dslog-spark-kind", got)


class AfterTheMatch(unittest.TestCase):
    def rows(self, *events):
        ds = [(1000.0 * (i + 1), session("abcdef"[i], told=D._told(e))) for i, e in enumerate(events)]
        return {x["key"]: x for x in PM.ds_only(9990, 5, list(reversed(ds)))["issues"]}

    def test_the_real_session_is_one_row(self):
        by = self.rows(the_real_session())
        self.assertEqual([k for k in by if k.startswith(("dropout", "spark"))],
                         ["dropout:backright drive, frontright steer, frontright drive, Intake, backright steer"])

    def test_a_controller_that_stopped_reporting_has_its_own_words(self):
        by = self.rows(quiet(30, 34), quiet(30, 40))
        row = by["spark_quiet:SPARK MAX 9"]
        self.assertEqual((row["title"], row["level"], row["counts"]), ("Stopped reporting on the CAN bus: SPARK MAX 9", "warn", [3, 6]))
        self.assertEqual(row["symptom"], "motor_dead")
        self.assertIn("SPARK MAX 9 stopped reporting on the CAN bus, 6 times (30 to 40 s)", row["evidence"][0]["items"][0]["text"])
        self.assertNotIn("spark_config:SPARK MAX 9", by)

    def test_its_words_and_causes(self):
        cat = PM.CATALOG["spark_quiet"]
        self.assertNotIn("settings", cat["what"])
        self.assertEqual([c["likely"] for c in cat["causes"]], ["common", "common", "less common", "rare"])
        self.assertIn("has reset", cat["causes"][1]["check"])
        self.assertIn(cat["symptom"], diagnose.BY_ID)

    def test_a_drop_the_match_log_already_has_is_not_counted_again(self):
        ds = [session("a", told=D._told(quiet(30, 40)))]
        drop = {"kind": "dropout", "where": {"devices": ["Intake"]}, "when": "30 s", "text": "Intake stopped answering.",
                "level": "error"}
        match = {"name": "m1", "label": "Match 1", "events": [drop]}
        self.assertEqual({x["kind"] for x in PM.issues([match], ds)} & {"dropout", "spark_quiet"}, {"dropout"})
        self.assertEqual({x["kind"] for x in PM.issues([dict(match, events=[])], ds)} & {"dropout", "spark_quiet"}, {"spark_quiet"})

    def test_the_robots_last_log_does_not_say_it_twice_either(self):
        read = {"name": "m1.wpilog", "label": "Match 1", "duration_s": 150.0, "told": D.told_from_console(quiet(30, 40)),
                "events": [{"kind": "dropout", "where": {"devices": ["Intake"]}, "when": "30 s", "text": "Intake stopped answering.",
                            "level": "error", "value": 0.4}]}
        self.assertNotIn("robotlog-spark-quiet", {c["id"] for c in PM.log_checks(read)})
        self.assertIn("robotlog-spark-quiet", {c["id"] for c in PM.log_checks(dict(read, events=[]))})


class Troubleshoot(unittest.TestCase):
    def test_it_answers_the_checks_a_dropped_controller_answers(self):
        asked = {k for k, v in diagnose.MORE_EVIDENCE.items() if "dslog-spark-quiet" in v.get("net", [])}
        self.assertEqual(asked, {k for k, v in diagnose.MORE_EVIDENCE.items() if "dslog-can-gone" in v.get("net", [])})
        f = found(quiet(30, 40))["dslog-spark-quiet"]
        net = {"checks": [{"id": f["id"], "level": f["level"], "title": f["title"]}]}
        c = next(x for x in diagnose.evaluate("cuts_out", net=net)["checks"] if x["short"] == "CAN plugs latched")
        self.assertEqual((c.get("suggest"), c.get("suggest_by"), c["evidence"]),
                         ("no", "net", ["SPARK MAX 9 stopped reporting on the CAN bus"]))

    def test_the_robots_last_log_answers_them_too(self):
        c = diagnose._named("cuts_out", "CAN plugs latched")
        self.assertIn("robotlog-spark-quiet", c["auto"]["net"])

    def test_one_late_report_changes_no_check(self):
        f = found([(0.4, NOT_REPORTING)])["dslog-spark-quiet"]
        net = {"checks": [{"id": f["id"], "level": f["level"], "title": f["title"]}]}
        c = next(x for x in diagnose.evaluate("cuts_out", net=net)["checks"] if x["short"] == "CAN plugs latched")
        self.assertNotEqual(c.get("suggest_by"), "net")


if __name__ == "__main__":
    unittest.main()
