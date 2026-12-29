"""Decision 619: what a controller that rebooted leaves wrong once it is back.

The logs named the controller, and only "Stutters, browns out or reboots" read them. The motor starts
again in a moment; its encoder starts again from zero, so what a student sees is a wheel that points the
wrong way, an auto that ends in the wrong place, or an arm that misses its targets. Each of those
problems now asks, answered from the last log, and only by a controller of the right kind.
"""

import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_rebooted_490 import reboot
from slothtune.tests.test_ds_told_476 import found

SHORT = "Controller kept its power"
ASKS = {"pod_wrong_direction": "steer", "pod_drifts": "steer", "auto_inaccurate": "drive", "mechanism_off": "mechanism"}
NAMES = {"steer": "frontleft steer", "drive": "backright drive", "mechanism": "Intake"}


def answer(sid, *checks):
    return next(c for c in diagnose.evaluate(sid, net={"checks": list(checks)})["checks"] if c["short"] == SHORT)


def line(*names, cid="dslog-rebooted"):
    return {"id": cid, "level": "warn", "title": " and ".join(names) + " rebooted", "devices": list(names)}


class Asks(unittest.TestCase):
    def test_only_the_right_kind_of_controller_answers(self):
        for sid, who in ASKS.items():
            for kind, name in NAMES.items():
                for cid in ("dslog-rebooted", "robotlog-rebooted"):
                    got = answer(sid, line(name, cid=cid))
                    self.assertEqual(got.get("suggest"), "no" if kind == who else None, (sid, name, cid))

    def test_one_of_several_is_enough(self):
        self.assertEqual(answer("pod_drifts", line("Intake", "frontleft steer"))["evidence"], ["Intake and frontleft steer rebooted"])

    def test_power_checks_take_any_controller(self):
        got = diagnose.evaluate("cuts_out", net={"checks": [line("Intake")]})["checks"]
        self.assertEqual(sum(c.get("suggest") == "no" for c in got), 2)

    def test_no_restart_answers_nothing(self):
        for sid in ASKS:
            self.assertIsNone(answer(sid).get("suggest"), sid)


class Says(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(D.reboot_kinds(["frontleft steer", "backright drive", "Intake pivot"]), {"steer", "drive", "mechanism"})
        self.assertEqual(D.reboot_kinds(["Driver camera arm"]), {"mechanism"}, "the word alone, not a word that starts with it")

    def test_the_finding_says_what_stays_wrong(self):
        steer = found([reboot(20.0, "frontleft steer")])["dslog-rebooted"]
        self.assertEqual(steer["devices"], ["frontleft steer"])
        self.assertIn("leaves its pod pointing the wrong way until the robot code restarts", steer["why"])
        self.assertNotIn("place on the field", steer["why"])
        both = found([reboot(20.0, "frontleft drive"), reboot(30.0)])["dslog-rebooted"]
        self.assertIn("place on the field jump", both["why"])
        self.assertIn("homed again", both["why"])
        self.assertNotIn("pod", both["why"])

    def test_after_the_match_says_it_too(self):
        self.assertIn("started again from zero", PM.CATALOG["reboot"]["what"])


if __name__ == "__main__":
    unittest.main()
