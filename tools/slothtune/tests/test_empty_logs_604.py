"""Decision 604: After the match's pages say when the logs could not show a thing, and when a robot had no alerts."""
import os
import tempfile
import time
import unittest
from unittest import mock

from slothtune import logsummary as L, postmatch as PM
from slothtune.tests.test_looked_391 import full

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")


def report(*logs):
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for i, _ in enumerate(logs):
            p = os.path.join(d, f"m{i}.wpilog")
            open(p, "wb").close()
            os.utime(p, (time.time() - 1000 + i, time.time() - 1000 + i))
            paths.append(p)
        by = dict(zip(paths, logs))
        with mock.patch.object(PM.L, "read", side_effect=lambda p: by[p]):
            return PM.report(paths, ds_sessions=[], cache=os.path.join(d, "reads"))


class Pages(unittest.TestCase):
    def test_a_robot_with_no_alerts_has_a_new_enough_library(self):
        s = full()
        self.assertFalse(report(s)["faults_logged"], "nothing in it says the library counts alerts")
        s[L.RADIO] = [(0, True)]
        got = report(s)
        self.assertEqual((got["faults_logged"], got["faults"]), (True, []))

    def test_hits_and_jams_need_the_speeds(self):
        self.assertEqual(report(full())["acute_blind"], {})
        bare = L.Series({"/DriverStation/Enabled": [(0, True), (30, False)]})
        self.assertEqual(sorted(report(bare)["acute_blind"]), ["damage", "jam"])
        self.assertEqual(report(bare, full())["acute_blind"], {}, "one log that could is enough")
        self.assertIn("never enabled", report(full(0))["acute_blind"]["jam"])

    def test_the_page_uses_them(self):
        with open(os.path.join(WEB, "logcheck.js"), encoding="utf-8") as fh:
            page = fh.read()
        for part in ("rep.enabled_s === 0", "rep.acute_blind"):
            self.assertIn(part, page)


if __name__ == "__main__":
    unittest.main()
