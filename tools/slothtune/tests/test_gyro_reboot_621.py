"""Decision 621: a gyro that lost power for a moment, as the robot library says it, read from the logs."""

import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_ds_told_476 import found

SAID = ("Warning at frc.lib.slothtune.SlothTune: [motors] The gyro lost power for a moment and restarted: the robot's heading "
        "may be wrong. Face the robot straight away from your driver station and zero the gyro. After the match, check its power "
        "and CAN wires.")
READY = "[motors] The gyro is ready again after its restart: its heading read 143 degrees just before and 2 now."


class Reads(unittest.TestCase):
    def test_said_twice_in_the_log_is_once(self):
        told = D._told([(20.0, SAID), (20.1, SAID), (27.0, READY), (60.0, SAID)])
        self.assertEqual(told["gyro_reboot"], {"times": 2, "at_s": 20.0})
        self.assertNotIn("rebooted", told, "it is no motor controller")

    def test_the_finding(self):
        f = found([(20.0, SAID)])["dslog-gyro-reboot"]
        self.assertEqual(f["level"], "warn")
        self.assertIn("until the gyro is zeroed", f["why"])

    def test_nothing_said_is_no_finding(self):
        self.assertNotIn("gyro_reboot", D._told([(5.0, READY)]) or {})


class Asks(unittest.TestCase):
    def test_the_problems_it_causes_ask_and_the_logs_answer(self):
        for sid in ("field_relative_wrong", "auto_inaccurate", "gyro"):
            for cid in ("dslog-gyro-reboot", "robotlog-gyro-reboot"):
                net = {"checks": [{"id": cid, "level": "warn", "title": "The gyro restarted"}]}
                c = next(c for c in diagnose.evaluate(sid, net=net)["checks"] if c["short"] == "Gyro kept its power")
                self.assertEqual(c.get("suggest"), "no", (sid, cid))

    def test_after_the_match_links_to_that_check(self):
        self.assertEqual(PM.TOLD_KINDS["gyro_reboot"], "gyro_reboot")
        self.assertEqual(PM.LINKS["gyro_reboot"], ("gyro", "Gyro kept its power"))
        self.assertIn("gyro_reboot", PM.CATALOG)


if __name__ == "__main__":
    unittest.main()
