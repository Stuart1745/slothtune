"""Decision 212: run summaries kept in one small file, so a fresh start never reads every run in full."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from slothtune import runs, server


class TheIndex(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="runidx-")
        self.p = mock.patch.object(runs, "RUNS", self.dir)
        self.p.start()
        self.fresh()
        for i, (bat, fit) in enumerate((("3", 0.021), ("7", 0.019))):
            with open(os.path.join(self.dir, f"2026120{i}-100000_black-team_steer_step_all.json"), "w", encoding="utf-8") as fh:
                json.dump({"test": "steer_step", "saved": f"2026120{i}-100000", "battery": bat, "outcome": "ABORTED",
                           "message": "Stopped: NOT on blocks", "channels": {"t": list(range(500))},
                           "report": {"score": 40, "battery": {"id": bat, "fit": fit}}}, fh)

    def tearDown(self):
        self.p.stop()
        self.fresh()
        shutil.rmtree(self.dir, ignore_errors=True)

    def fresh(self):
        """As a new start of the tool: nothing in memory."""
        runs._SUMMARIES.clear()
        runs._INDEX.update(loaded_for=None, dirty=False)

    def test_a_restart_reads_the_index_not_the_runs(self):
        first = runs.list_runs()
        self.assertTrue(os.path.exists(os.path.join(self.dir, ".summaries.json")))
        self.assertEqual({r["battery"] for r in first}, {"3", "7"})
        self.assertEqual(first[0]["message"], "Stopped: NOT on blocks")
        self.fresh()
        real = json.load
        opened = []
        with mock.patch.object(runs.json, "load", side_effect=lambda fh, *a, **k: (opened.append(fh.name), real(fh, *a, **k))[1]):
            again = runs.list_runs()
        self.assertEqual(again, first)
        self.assertEqual([os.path.basename(n) for n in opened], [".summaries.json"], "no run file opened")

    def test_a_changed_run_is_read_again(self):
        runs.list_runs()
        name = sorted(os.listdir(self.dir))[0] if not sorted(os.listdir(self.dir))[0].startswith(".") else sorted(os.listdir(self.dir))[1]
        path = os.path.join(self.dir, name)
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        d["report"]["score"] = 77
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1)
        self.fresh()
        self.assertIn(77, [r["score"] for r in runs.list_runs()])

    def test_the_battery_history_needs_no_second_read(self):
        with mock.patch.object(runs, "load", side_effect=AssertionError("read in full")):
            got = server._battery_entries()
        self.assertIn(("20261200-100000", "3", 0.021, "steer_step run"), got)

    def test_230_a_saved_run_is_summarized_without_reading_it_back(self):
        runs.list_runs()
        path = runs.save({"test": "drive_step", "robot": {"name": "Black team"}, "outcome": "DONE",
                          "message": "Finished.", "channels": {"t": list(range(500))}}, report={"score": 72})
        with mock.patch.object(runs.json, "load", side_effect=AssertionError("read in full")):
            got = runs.list_runs()
        mine = next(r for r in got if r["file"] == os.path.basename(path))
        self.assertEqual((mine["test"], mine["score"]), ("drive_step", 72))

    def test_the_index_is_never_a_run(self):
        runs.list_runs()
        self.fresh()
        self.assertEqual(len(runs.list_runs()), 2)


if __name__ == "__main__":
    unittest.main()
