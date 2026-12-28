"""Decision 600: a run that was stopped can't say a problem has gone."""
import unittest

from slothtune import runtrend as RT

BAD = ["steer.osc", "FL", "warn", "Oscillates"]


def run(day, *codes, outcome="DONE", n=0):
    return {"file": f"{day}-{n}", "saved": f"{day}-0900{n:02d}", "outcome": outcome, "codes": list(codes), "module": "ALL",
            "pods": ["FL", "FR", "BL", "BR"], "tested": ["FL", "FR", "BL", "BR"]}


def history(*rows):
    return RT.history(list(rows), today="20261220")


class Stopped(unittest.TestCase):
    def test_two_sessions_of_stopped_runs_do_not_make_it_gone(self):
        h = history(run("20261201", BAD), run("20261202", outcome="ABORTED"), run("20261203", outcome="ABORTED"))
        self.assertEqual((h["items"], h["gone"]), ({}, []))

    def test_two_that_finished_do(self):
        h = history(run("20261201", BAD), run("20261202"), run("20261203"))
        self.assertEqual([g["code"] for g in h["gone"]], ["steer.osc"])

    def test_a_run_that_recorded_nothing_is_not_a_clean_one(self):
        empty = ["run.no_data", None, "error", "No data"]
        self.assertEqual(history(run("20261201", BAD), run("20261202", empty), run("20261203", empty))["gone"], [])

    def test_what_a_stopped_run_found_counts(self):
        stop = ["run.stopped", None, "error", "Stopped"]
        h = history(run("20261201", BAD), run("20261202", stop, BAD, outcome="ABORTED"))
        self.assertEqual(h["items"]["steer.osc|FL"]["word"], "every")

    def test_what_changed_compares_with_a_run_that_finished(self):
        rows = [run("20261201"), run("20261202", outcome="ABORTED"), run("20261203", BAD)]
        good, bad = RT.clean_then_bad(rows, "steer.osc", "FL")
        self.assertEqual((good["file"], bad["file"]), ("20261201-0", "20261203-0"))

    def test_a_run_from_before_outcomes_were_kept_counts(self):
        self.assertTrue(RT.finished(run("20261201", outcome=None)))


if __name__ == "__main__":
    unittest.main()
