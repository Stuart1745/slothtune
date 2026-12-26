"""Decision 421: After the match feeds the battery history. Each match's read keeps its battery's fit,
and the post-match path adds it to the ledger under the key Runs > Summarize uses, so a log read in
both places is one measurement; a log with no battery picked, no fit, or from the simulator adds none."""

import inspect
import json
import math
import os
import tempfile
import time
import unittest
from unittest import mock

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import logsummary as L, postmatch as PM, runs, season as SE, server

FIT = {"r_ohm": 0.025, "v_rest": 12.7, "spread_a": 90.0}


def read(name, mtime, battery="3", fit=FIT, sim=False):
    return {"name": name, "mtime": mtime, "battery": battery, "battery_fit": fit, "simulated": sim}


class TheKey(unittest.TestCase):
    def test_it_is_the_file_name_and_its_time_as_runs_summarize_writes_it(self):
        self.assertEqual(PM.battery_key("akit_26-12-05_14-02-11_q12.wpilog", 1796500931.75),
                         "akit_26-12-05_14-02-11_q12.wpilog:1796500931")
        self.assertEqual(PM.battery_key(os.path.join("some", "folder", "m.wpilog"), 12.9), "m.wpilog:12")
        # The one other writer of the ledger: if its key changes, this one has to change with it.
        self.assertIn('f"{os.path.basename(path)}:{int(mtime)}"', inspect.getsource(server.api_logsummary))


class Feeding(unittest.TestCase):
    def feed(self, reads, have=None):
        added = []
        n = PM.feed_battery_history(reads, {} if have is None else have, lambda *a: added.append(a) or True)
        self.assertEqual(n, len(added))
        return added

    def test_each_match_is_added_with_its_battery_its_fit_and_when_it_ran(self):
        t = time.mktime((2026, 12, 5, 14, 2, 11, 0, 0, -1))
        added = self.feed([read("q12.wpilog", t), read("q13.wpilog", t + 600, battery="7")])
        self.assertEqual(added, [("q12.wpilog:%d" % t, "20261205-140211", "3", FIT, "match log q12.wpilog"),
                                 ("q13.wpilog:%d" % (t + 600), "20261205-141211", "7", FIT, "match log q13.wpilog")])

    def test_a_log_already_in_the_ledger_is_left_alone(self):
        have = {PM.battery_key("q12.wpilog", 1000): {"id": "3"}}
        self.assertEqual([a[0] for a in self.feed([read("q12.wpilog", 1000.4), read("q13.wpilog", 2000)], have)], ["q13.wpilog:2000"])
        self.assertEqual(len(have), 1, "the caller's ledger is not changed")

    def test_the_same_log_twice_in_one_report_is_added_once(self):
        self.assertEqual(len(self.feed([read("q12.wpilog", 1000), read("q12.wpilog", 1000)])), 1)

    def test_no_battery_picked_no_fit_or_the_simulator_adds_nothing(self):
        self.assertEqual(self.feed([read("a.wpilog", 1, battery=None), read("b.wpilog", 2, battery=""), read("c.wpilog", 3, fit=None),
                                    read("d.wpilog", 4, sim=True)]), [])

    def test_a_ledger_that_cannot_be_written_does_not_break_the_report(self):
        def full(*_):
            raise OSError("disk full")
        self.assertEqual(PM.feed_battery_history([read("q12.wpilog", 1000)], {}, full), 0)


def write_log(path, battery="3", r=0.025, simulated=False):
    """20 s of driving: the PDH's current swings 10 to 110 A and its voltage sags ``r`` ohms' worth."""
    from slothtune.tests.aklogs import AkLog

    log = AkLog(path, simulated)
    log.put("/RealOutputs/SlothTune/Battery", "string", "", 0.0)
    t = 0.0
    while t < 20.0:
        on = 0.5 <= t <= 19.5
        log.put("/DriverStation/Enabled", "boolean", on, t)
        amps = 60 + 50 * math.sin(t / 1.5) + 0.001 * (round(t / 0.02) % 7)
        log.put("/PowerDistribution/TotalCurrent", "double", amps, t)
        log.put("/PowerDistribution/Voltage", "double", 12.7 - r * amps, t)
        log.put("/SystemStats/BatteryVoltage", "double", 12.65 - r * amps, t)
        log.states(L.SETPOINTS, [(2.0 if on else 0.0, 0.0)] * 4, t)
        log.states(L.MEASURED, [((2.0 if on else 0.0) + 0.001 * (round(t / 0.02) % 3), 0.0)] * 4, t)
        if battery and t >= 1.0:
            log.put("/RealOutputs/SlothTune/Battery", "string", battery, t)
        t += 0.02
    log.close()


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class FromRealLogs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = os.path.join(self.tmp.name, "reads")
        self.ledger = os.path.join(self.tmp.name, "data", "batteries.json")
        for target, name, value in ((runs, "LEDGER", self.ledger), (server.S, "project", None)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.path = os.path.join(self.tmp.name, "akit_q12.wpilog")
        write_log(self.path)
        self.when = 1_796_500_000
        os.utime(self.path, (self.when,) * 2)

    def entries(self):
        return runs.battery_ledger()

    def test_a_match_read_keeps_the_batterys_fit(self):
        self.assertGreaterEqual(PM.READ_VERSION, 7, "reads from before the fit was kept are read again")
        m = PM.read_match(self.path, None, self.cache, [])
        self.assertEqual(m["battery"], "3")
        self.assertAlmostEqual(m["battery_fit"]["r_ohm"], 0.025, delta=0.001)
        with open(os.path.join(self.cache, os.listdir(self.cache)[0]), encoding="utf-8") as fh:
            self.assertAlmostEqual(json.load(fh)["battery_fit"]["r_ohm"], 0.025, delta=0.001)

    def test_after_the_match_adds_it_to_the_battery_history(self):
        PM.report([self.path], None, ds_sessions=[], cache=self.cache, ledger=True)
        led = self.entries()
        self.assertEqual(list(led), [f"akit_q12.wpilog:{self.when}"])
        e = led[f"akit_q12.wpilog:{self.when}"]
        self.assertEqual((e["id"], e["source"]), ("3", "match log akit_q12.wpilog"))
        self.assertEqual(e["when"], time.strftime("%Y%m%d-%H%M%S", time.localtime(self.when)))
        self.assertAlmostEqual(e["fit"]["r_ohm"], 0.025, delta=0.001)

    def test_a_report_that_was_not_asked_to_does_not_touch_the_ledger(self):
        PM.report([self.path], None, ds_sessions=[], cache=self.cache)
        self.assertEqual(self.entries(), {})
        self.assertFalse(os.path.exists(self.ledger))

    def test_a_kept_read_feeds_it_too_without_reading_the_log_again(self):
        PM.report([self.path], None, ds_sessions=[], cache=self.cache)          # read and kept; the ledger untouched
        with mock.patch.object(L, "read", side_effect=AssertionError("read again")):
            PM.report([self.path], None, ds_sessions=[], cache=self.cache, ledger=True)
        self.assertEqual(list(self.entries()), [f"akit_q12.wpilog:{self.when}"])

    def test_runs_summarize_keeps_a_simulators_log_out_of_the_history(self):
        # Decision 441: the same summary, said to be a simulator's, adds nothing.
        real = server.logsummary.summarize

        def simulated(series, wiring_map=None):
            return dict(real(series, wiring_map), simulated=True)

        with mock.patch.object(server.logsummary, "summarize", simulated):
            rep = server.api_logsummary({"file": self.path})
        self.assertEqual(rep["battery"]["id"], "3", "the battery is still read and shown")
        self.assertEqual(self.entries(), {})
        server.api_logsummary({"file": self.path})
        self.assertEqual(len(self.entries()), 1, "a real robot's log still counts")

    def test_the_same_log_in_runs_summarize_and_after_the_match_counts_once(self):
        PM.report([self.path], None, ds_sessions=[], cache=self.cache, ledger=True)
        first = dict(self.entries())
        rep = server.api_logsummary({"file": self.path})
        self.assertEqual(rep["battery"]["id"], "3")
        self.assertEqual(list(self.entries()), list(first), "one log, one measurement")
        # ...and the other way round: Summarize first, then After the match adds nothing.
        os.remove(self.ledger)
        server.api_logsummary({"file": self.path})
        with mock.patch.object(runs, "battery_ledger_add", side_effect=AssertionError("added twice")):
            PM.report([self.path], None, ds_sessions=[], cache=self.cache, ledger=True)
        self.assertEqual(list(self.entries()), list(first))

    def test_the_season_feeds_every_kept_read(self):
        other = os.path.join(self.tmp.name, "akit_q13.wpilog")
        write_log(other, battery="7", r=0.04)
        os.utime(other, (self.when + 600,) * 2)
        SE._SLIM.clear()
        SE.report([self.path, other], None, cache=self.cache, ds_files=[], ledger=True)
        led = self.entries()
        self.assertEqual({e["id"] for e in led.values()}, {"3", "7"})
        self.assertAlmostEqual(led[f"akit_q13.wpilog:{self.when + 600}"]["fit"]["r_ohm"], 0.04, delta=0.002)

    def test_a_simulator_log_is_not_a_battery(self):
        sim = os.path.join(self.tmp.name, "akit_sim.wpilog")
        write_log(sim, simulated=True)
        PM.report([sim], None, ds_sessions=[], cache=self.cache, ledger=True)
        self.assertEqual(self.entries(), {})

    def test_the_app_asks_for_it(self):
        self.assertIn("ledger=True", inspect.getsource(server.api_postmatch))
        self.assertIn("ledger=True", inspect.getsource(server.api_postmatch_season))


if __name__ == "__main__":
    unittest.main()
