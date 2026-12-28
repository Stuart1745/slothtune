"""Decision 511: the radio's firmware from the Driver Station's own messages, and whether its request to
update it is a false alarm."""
import unittest

from slothtune import diagnose as G
from slothtune import dslog as D
from slothtune.tests.test_ds_only_459 import session

ASK = "FRC: Please update Radio firmware."


def said(v, ask=True):
    return [(0.4, "Ping Results: link-bad"), (1.6, f"Radio Version:  VH-109_{v}-02062026" + (ASK if ask else "")), (2.0, None)]


def finding(v, ask=True):
    got = [c for c in D.checks(session("a", radio_fw=D._radio_fw(said(v, ask)))) if c["id"] == "dslog-radio-firmware"]
    return got[0]


class Read(unittest.TestCase):
    def test_the_version_and_whether_it_asked(self):
        self.assertEqual(D._radio_fw(said("2.0.1")), {"version": [2, 0, 1], "asked": True})
        self.assertEqual(D._radio_fw(said("1.3.0", ask=False)), {"version": [1, 3, 0], "asked": False})

    def test_nothing_said(self):
        for events in ([], [(1.0, None)], [(1.0, ASK)], [(1.0, "Radio Version: ")]):
            self.assertIsNone(D._radio_fw(events))
        self.assertFalse([c for c in D.checks(session("a")) if c["id"] == "dslog-radio-firmware"])


class Said(unittest.TestCase):
    def test_the_newest_asked_to_update_is_a_false_alarm(self):
        c = finding("2.0.1")
        self.assertEqual((c["level"], c["title"]), ("ok", "The robot radio's firmware was current: 2.0.1"))
        self.assertIn("\"Please update Radio firmware\" is a false alarm", c["why"])
        self.assertNotIn("false alarm", finding("2.0.1", ask=False)["why"])
        self.assertEqual(finding("2.1.0")["level"], "ok")

    def test_an_old_one_is_not(self):
        c = finding("1.3.0")
        self.assertEqual(c["level"], "warn")
        self.assertIn("Update it from Vivid-Hosting's releases", c["why"])
        self.assertNotIn("false alarm", c["why"])
        self.assertEqual(finding("2.0.0")["level"], "info")

    def test_troubleshoot_reads_it(self):
        for sid in ("comms_drops", "after_event"):
            for v, want in (("2.0.1", "yes"), ("1.3.0", "no")):
                ev = G.evaluate(sid, net={"checks": [finding(v)]})
                k = next(c for c in ev["checks"] if c["short"] == "Radio firmware current")
                self.assertEqual((k.get("suggest"), k.get("auto_answer")), (want, None), (sid, v))


if __name__ == "__main__":
    unittest.main()
