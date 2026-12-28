"""Decision 505: a problem the match logs show opens the Troubleshoot check its evidence points at.
Decision 506: "A motor does nothing" asks first whether its controller is on the CAN bus."""
import unittest
from unittest import mock

from slothtune import diagnose as D
from slothtune import postmatch as PM
from slothtune import server


def shorts(sid):
    return [c["short"] for c in D.BY_ID[sid]["checks"]]


class Links(unittest.TestCase):
    def test_every_problem_is_linked_or_named_as_having_none(self):
        self.assertEqual(set(PM.CATALOG), set(PM.LINKS) | set(PM.NO_LINK))
        self.assertFalse(set(PM.LINKS) & set(PM.NO_LINK))

    def test_every_link_goes_to_a_check_that_is_there(self):
        for kind, (sid, short) in PM.LINKS.items():
            with self.subTest(kind):
                self.assertIn(sid, D.BY_ID)
                if short:
                    self.assertIn(short, shorts(sid))
                self.assertEqual((PM.CATALOG[kind]["symptom"], PM.CATALOG[kind]["check"]), (sid, short))

    def test_the_check_reads_the_same_words_from_the_last_log(self):
        """The Driver Station log's finding for the same trouble answers the check the link goes to."""
        for kind, ids in {"spark_config": "dslog-spark-config", "spark_quiet": "dslog-spark-quiet", "spark_kind": "dslog-spark-kind",
                          "dropout": "dslog-can-gone", "pdh_gone": "dslog-pdh-gone", "reboot": "dslog-rebooted",
                          "brownout": "dslog-brownout", "late_loops": "dslog-late-loops", "library_loop": "dslog-library-loop",
                          "ds_stall": "dslog-stall", "overrun": "dslog-overrun", "ds_drop": "dslog-drops", "comms_stop": "dslog-comms-timeout",
                          "ds_battery": "dslog-laptop-battery", "ds_laptop": "dslog-laptop-cpu", "ds_link": "dslog-loss",
                          "code_crash": "dslog-crash", "no_code": "dslog-no-code", "gyro_config": "dslog-gyro-config",
                          "camera_gone": "dslog-camera-gone", "camera_name": "dslog-camera-name", "camera_version": "dslog-camera-version"}.items():
            with self.subTest(kind):
                sid, short = PM.LINKS[kind]
                c = next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)
                self.assertIn(ids, c["auto"]["net"])


class FromTheLog(unittest.TestCase):
    LOG = {"check": "CAN plugs latched", "said": "Off the CAN bus: Intake (longest 1.20 s)"}

    def at(self, ev):
        return {c["short"]: c["from_log"] for c in ev["checks"] if c.get("from_log")}

    def test_the_check_carries_what_the_logs_saw_and_no_answer(self):
        ev = D.from_log(D.evaluate("cuts_out"), self.LOG)
        self.assertEqual(self.at(ev), {"CAN plugs latched": self.LOG["said"]})
        c = next(c for c in ev["checks"] if c["short"] == "CAN plugs latched")
        self.assertIsNone(c.get("auto_answer"))
        self.assertNotEqual(c.get("suggest"), "no")

    def test_a_check_the_evidence_answered_keeps_its_answer_and_still_comes_first(self):
        net = {"checks": [{"id": "dslog-can-gone", "level": "fail", "title": "Intake went off the CAN bus"}]}
        ev = D.from_log(D.evaluate("cuts_out", net=net), self.LOG)
        self.assertEqual(self.at(ev), {"CAN plugs latched": self.LOG["said"]})
        c = next(c for c in ev["checks"] if c.get("from_log"))
        self.assertEqual((c["auto_answer"], c["evidence"]), ("no", ["Intake went off the CAN bus"]))

    def test_nothing_said_or_no_such_check_changes_nothing(self):
        for log in (None, {}, {"check": "CAN plugs latched", "said": " "}, {"check": "No such", "said": "x"}, {"check": 3, "said": None}):
            self.assertEqual(self.at(D.from_log(D.evaluate("cuts_out"), log)), {})

    def test_the_page_is_given_it_when_it_opens_the_problem(self):
        with mock.patch.object(server, "_keeps_cases", lambda: False), mock.patch.object(server.S, "case", None), \
                mock.patch.object(server, "api_diagnose", lambda sid: D.evaluate(sid)):
            r = server.api_trouble_case({"action": "open", "symptom": "cuts_out", "log": self.LOG})
            self.assertEqual(self.at(r["ev"]), {"CAN plugs latched": self.LOG["said"]})
            for bad in ("words", ["a"], None):
                r = server.api_trouble_case({"action": "open", "symptom": "cuts_out", "log": bad})
                self.assertEqual(self.at(r["ev"]), {})


class DeadMotor(unittest.TestCase):
    def test_its_first_question_is_the_can_bus(self):
        self.assertEqual(shorts("motor_dead")[:2], ["Controller on the CAN bus", "Controller free of faults"])

    def test_a_controller_off_the_bus_answers_it(self):
        for fid in ("dslog-can-gone", "dslog-spark-quiet", "dslog-spark-config", "robotlog-can-gone"):
            ev = D.evaluate("motor_dead", net={"checks": [{"id": fid, "level": "fail", "title": "SPARK 9 went quiet"}]})
            self.assertEqual((ev["first_failing"], ev["checks"][0]["evidence"]), (0, ["SPARK 9 went quiet"]), fid)

    def test_a_wrong_kind_of_controller_is_not_a_cable(self):
        ev = D.evaluate("motor_dead", net={"checks": [{"id": "dslog-spark-kind", "level": "fail", "title": "A Flex set up as a MAX"}]})
        self.assertEqual(ev["first_failing"], 1)


if __name__ == "__main__":
    unittest.main()
