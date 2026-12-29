"""Decision 606: no slip limit from a run that left a wheel untested."""
import unittest

from slothtune import advisor, modeltune
from slothtune.tests.test_slip import NAMES, run

NAN = float("nan")


def grippy():
    return run(mu_static=2.0, ceiling_a=60.0, limit_before_a=40.0, bumper_h=0.0)


def codes(rep):
    return [f.get("code") for f in rep["findings"]]


class Pushed(unittest.TestCase):
    def not_tested(self, doc, wheels):
        rep = advisor.analyze(doc)
        bad = [f for f in rep["findings"] if f.get("code") == "slip.not_pushed"]
        self.assertEqual(len(bad), 1, codes(rep))
        self.assertEqual(bad[0]["part"], wheels)
        self.assertIsNone(rep.get("recommended_a"))
        self.assertIsNone(rep["score"])
        self.assertNotIn("grip", rep)
        self.assertFalse(any((f.get("action") or {}).get("type") == "config" for f in rep["findings"]))
        return bad[0]

    def test_a_wheel_with_no_power(self):
        doc = grippy()
        doc["channels"]["m2.amps"] = [0.0] * len(doc["channels"]["t"])
        self.assertIn("only reached 0 A of the 60 A ceiling", self.not_tested(doc, ["backleft"])["why"])

    def test_one_dead_wheel_among_slipping_ones(self):
        doc = run()
        doc["channels"]["m2.amps"] = [0.1] * len(doc["channels"]["t"])
        doc["channels"]["m2.v"] = [0.0] * len(doc["channels"]["t"])
        self.assertIn("slipped at", self.not_tested(doc, ["backleft"])["why"])

    def test_an_unreadable_current(self):
        for doc in (run(), grippy()):
            doc["channels"]["m0.amps"] = [NAN] * len(doc["channels"]["t"])
            self.assertIn("sent no current reading", self.not_tested(doc, ["frontleft"])["why"])

    def test_nothing_recorded(self):
        doc = grippy()
        doc["channels"] = {"t": doc["channels"]["t"]}
        rep = advisor.analyze(doc)
        self.assertEqual((rep["score"], codes(rep)), (None, ["slip.not_pushed"]))

    def test_good_runs_are_judged_as_before(self):
        self.assertEqual(advisor.analyze(grippy())["recommended_a"], 60)
        self.assertEqual(advisor.analyze(run())["score"], 100)

    def test_a_stopped_run_says_only_that(self):
        doc = dict(grippy(), outcome="ABORTED", message="the battery sagged")
        doc["channels"] = {k: v[: len(v) // 8] for k, v in doc["channels"].items()}
        self.assertEqual([c for c in codes(advisor.analyze(doc)) if not c.startswith("battery.")], ["run.stopped"])


class Delay(unittest.TestCase):
    def test_times_that_cannot_be_read(self):
        n = 60
        self.assertIsNone(modeltune.delay([NAN] * n, [0.1 * k for k in range(n)], [1.0] * n))


if __name__ == "__main__":
    unittest.main()
