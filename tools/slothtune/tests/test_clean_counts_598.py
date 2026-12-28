"""Decision 598: a "checked and clean" line says how many logs it is true of, and is never said of a log
that could not have shown the trouble."""
import os
import tempfile
import time
import unittest
from unittest import mock

from slothtune import postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_looked_391 import full

CUT = "The roboRIO restarting mid-run: none"
LINK = "The Driver Station's link: no drops"


class MatchLogs(unittest.TestCase):
    def report(self, logs, ds=None):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i, _ in enumerate(logs):
                p = os.path.join(d, f"m{i}.wpilog")
                open(p, "wb").close()
                os.utime(p, (time.time() - 1000 + i, time.time() - 1000 + i))
                paths.append(p)
            by = dict(zip(paths, logs))
            of = {os.path.basename(p): x for p, x in zip(paths, ds or [None] * len(logs))}
            with mock.patch.object(PM.L, "read", side_effect=lambda p: by[p]), \
                    mock.patch.object(PM, "ds_session_for", side_effect=lambda m, _: of[m["name"]]):
                return PM.report(paths, ds_sessions=[], cache=os.path.join(d, "reads"))["clean"]

    def test_a_robot_never_enabled_says_nothing_of_restarts(self):
        self.assertFalse([c for c in self.report([full(0)]) if c.startswith(CUT)])

    def test_restarts_count_the_logs_that_were_enabled(self):
        self.assertIn(CUT + " in 2 matches", self.report([full(), full()]))
        self.assertIn(CUT + " in 1 match (1 more couldn't show it)", self.report([full(), full(0)]))

    def test_the_link_counts_the_matches_with_a_driver_station_log(self):
        self.assertIn(LINK + " in 1 match (2 more without a Driver Station log on this laptop)",
                      self.report([full(), full(), full()], [None, None, session("c")]))
        self.assertIn(LINK + " in 2 matches", self.report([full(), full()], [session("a"), session("b")]))
        self.assertFalse([c for c in self.report([full()]) if c.startswith(LINK)])


class Sessions(unittest.TestCase):
    def clean(self, *rows):
        return PM.ds_only(None, 5, [(3000.0 - i, d) for i, d in enumerate(rows)])["clean"]

    def test_never_enabled_says_nothing_of_what_happens_while_enabled(self):
        got = self.clean(session("a", enabled_s=0.0))
        self.assertFalse([c for c in got if "while enabled" in c])
        self.assertIn("Brownouts: none in 1 session", got)

    def test_without_its_messages_a_session_says_nothing_of_crashes(self):
        got = self.clean(session("a", said=False))
        self.assertFalse([c for c in got if "crashing" in c or "storage" in c or "library" in c])
        self.assertIn(LINK + " in 1 session", got)

    def test_some_with_and_some_without(self):
        got = self.clean(session("a", said=False), session("b", said=True))
        self.assertIn("The robot code crashing: no sign of it in 1 session (1 more couldn't show it)", got)


if __name__ == "__main__":
    unittest.main()
