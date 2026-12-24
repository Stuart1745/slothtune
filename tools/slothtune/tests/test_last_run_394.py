"""Troubleshoot shows what a test already said (decision 394), and why it may no longer hold."""
import datetime
import unittest
from pathlib import Path

from slothtune import diagnose as D

WEB = Path(__file__).resolve().parents[1] / "web"
NOW = datetime.datetime(2026, 12, 24, 12, 0, 0)


def run(**kw):
    return dict({"file": "a.json", "test": "steer_step", "env": "BLOCKS", "outcome": "DONE", "saved": "20261224-100000",
                 "practice": False, "robot": "R", "summary": "5 of 5 goals met.", "gains": {"Steer/kP": 0.01, "Drive/kP": 0.1}}, **kw)


def last(runs, **kw):
    ev = {"checks": [{"action": {"type": "run", "test": "steer_step", "env": "BLOCKS"}}, {"action": None},
                     {"action": {"type": "run", "test": "capture", "env": "ANY"}}]}
    D.add_runs(ev, runs, "R", now=NOW, **kw)
    assert "last_run" not in ev["checks"][1] and "last_run" not in ev["checks"][2]
    return ev["checks"][0]["last_run"]


class LastRun(unittest.TestCase):
    def test_the_newest_finished_one_in_the_same_place(self):
        skip = [run(file=f"{i}.json", **k) for i, k in enumerate((
            {"env": "FIELD"}, {"env": "SIM"}, {"outcome": "ABORTED"}, {"practice": True}, {"robot": "Other"}, {"test": "spin"}))]
        got = last(skip + [run(), run(file="older.json")])
        self.assertEqual((got["file"], got["ago"], got["doubts"]), ("a.json", "2 hours ago", []))
        self.assertIsNone(last(skip))

    def test_an_old_one_says_so(self):
        got = last([run(saved="20261201-100000")])
        self.assertEqual(got["ago"], "23 days ago")
        self.assertIn("old", got["doubts"][0])

    def test_changed_gains_say_so_and_only_the_ones_that_matter(self):
        self.assertIn("Steer/kP", last([run()], live={"Steer/kP": 0.02, "Drive/kP": 0.1})["doubts"][0])
        self.assertEqual(last([run()], live={"Steer/kP": 0.01, "Drive/kP": 0.5})["doubts"], [])

    def test_what_it_found_wrong(self):
        doc = {"report": {"findings": [{"level": "warn", "title": "FL rings"}, {"level": "ok", "title": "Fine"}]}}
        self.assertEqual(last([run()], load=lambda f: doc)["missed"], ["FL rings"])

    def test_every_test_asked_for_is_known(self):
        asked = {c["action"]["test"] for s in D.SYMPTOMS for c in s["checks"] if (c.get("action") or {}).get("type") == "run"}
        self.assertEqual(asked - {"capture"} - set(D.TEST_GAINS), set())

    def test_it_never_answers(self):
        ev = D.add_runs(D.evaluate("pod_slow"), [run(robot="R")], "R", now=NOW)
        self.assertTrue(all(c.get("auto_answer") != "yes" for c in ev["checks"]))
        self.assertIn("lastRunHtml(k)", (WEB / "trouble.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
