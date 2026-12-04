"""Decision 211: the session watch - what changed since the last look, during a robot session."""
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from slothtune import runs, server, sessionwatch, uxreport


class TheWatch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="watch-")
        self.runs = os.path.join(self.dir, "runs")
        os.makedirs(self.runs)
        self.p = [mock.patch.object(uxreport, "DIR", self.dir), mock.patch.object(sessionwatch, "STATE", os.path.join(self.dir, "s.json")),
                  mock.patch.object(runs, "RUNS", self.runs), mock.patch.object(sessionwatch, "_get", return_value={"_error": "refused"})]
        for p in self.p:
            p.start()
        self.day = time.strftime("%Y-%m-%d")

    def tearDown(self):
        for p in self.p:
            p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def ux(self, *events):
        with open(os.path.join(self.dir, self.day + ".jsonl"), "a", encoding="utf-8") as fh:
            for e in events:
                fh.write(json.dumps(e) + "\n")

    def run_file(self, name, outcome="DONE", message=""):
        with open(os.path.join(self.runs, name), "w", encoding="utf-8") as fh:
            json.dump({"test": "steer_step", "module": "ALL", "env": "BLOCKS", "outcome": outcome, "message": message,
                       "saved": time.time(), "channels": {"t": [0]}, "report": {"score": 40, "summary": "ok"}}, fh)

    def test_only_what_is_new_each_look(self):
        self.run_file("20261205-100000_a.json")
        first = sessionwatch.gather()
        self.assertTrue(first["runs_first_look"], "the first look marks what was there")
        self.ux({"sid": "s", "n": 0, "ms": 0, "e": "refused", "msg": "Not on blocks", "tab": "tune"})
        self.run_file("20261205-100500_b.json", outcome="ABORTED", message="Stopped: NOT on blocks")
        with open(os.path.join(self.dir, f"server-{self.day}.log"), "a", encoding="utf-8") as fh:
            fh.write("10:05:00 Traceback (most recent call last):\nValueError: boom\n")
        d = sessionwatch.gather()
        self.assertEqual([r["file"] for r in d["runs"]], ["20261205-100500_b.json"])
        self.assertEqual(d["runs"][0]["stopped"], "Stopped: NOT on blocks")
        self.assertEqual(d["ux"]["refused"][0]["what"], "tune: Not on blocks")
        self.assertIn("ValueError: boom", d["server_errors"])
        t = sessionwatch.text(d)
        self.assertIn("GUI: not answering", t)
        self.assertIn("ABORTED", t)
        again = sessionwatch.gather()
        self.assertEqual((again["runs"], again["ux"]["events"], again["server_errors"]), ([], 0, []), "read once")

    def test_peek_marks_nothing(self):
        sessionwatch.gather()
        self.ux({"sid": "s", "n": 0, "ms": 0, "e": "toast", "msg": "Saved."})
        self.assertEqual(sessionwatch.gather(mark=False)["ux"]["events"], 1)
        self.assertEqual(sessionwatch.gather()["ux"]["events"], 1)


class TheToolKeepsItsExceptions(unittest.TestCase):
    def test_a_caught_exception_lands_in_the_days_file(self):
        d = tempfile.mkdtemp(prefix="trace-")
        try:
            with mock.patch.object(server, "UXLOG", d), mock.patch("traceback.print_exc"), \
                    mock.patch.dict(os.environ, {"SLOTHTUNE_UXLOG": "1"}):
                try:
                    raise ValueError("kept")
                except ValueError:
                    server._trace()
            (f,) = os.listdir(d)
            self.assertTrue(f.startswith("server-"))
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                self.assertIn("ValueError: kept", fh.read())
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_the_suite_keeps_no_ux_log(self):
        with mock.patch.dict(os.environ, {"SLOTHTUNE_UXLOG": "0"}):
            self.assertEqual(server.api_uxlog({"events": [{"e": "click"}]}), {"ok": True, "kept": 0, "off": True})


if __name__ == "__main__":
    unittest.main()
