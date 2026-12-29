"""Decision 637: the simulator's wheels ignore their gains, so a run there gives no advice about them and a tune is one round."""
import unittest

from slothtune import advisor, autotune


class SimRunner(autotune.PracticeRunner):
    """The practice pods, answering as a robot program in the simulator does: its motor encoders never turn."""

    def __init__(self, env="SIM", **kw):
        super().__init__({"Steer/kP": 0.004, "Steer/kI": 0.0, "Steer/kD": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25,
                          "Drive/kP": 0.05, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": 0.25}, **kw)
        self.env, self.applied = env, []

    def in_sim(self):
        return self.env == "SIM"

    def run(self, test, args=None):
        doc, outcome, why = super().run(test, args)
        ch = dict(doc["channels"])
        for i in range(len(self.mods)):
            if f"m{i}.steer" in ch and test == "steer_step":
                ch[f"m{i}.motor"] = [0.0] * len(ch["t"])
        return (dict(doc, practice=False, env=self.env, channels=ch, robot={"modules": self.mods, "steer_feedback": "motor"}),
                outcome, why)

    def apply(self, values, reason):
        self.applied.append(dict(values))
        return super().apply(values, reason)


def report(test, env):
    r = SimRunner(env)
    return advisor.analyze(dict(r.run(test)[0], gains=r.gains()), r.gains())


def codes(rep):
    return [f.get("code") for f in rep["findings"]]


def goal(rep, name):
    return next(g for g in rep["targets"] if name in g["name"])


class Runs(unittest.TestCase):
    def test_the_rise_is_timed_on_the_encoder_that_turns(self):
        rep = report("steer_step", "SIM")
        self.assertEqual(rep["timed_on"], "absolute encoder")
        self.assertLess(goal(rep, "rise")["value"], 1.0)
        self.assertNotIn("never finished", rep["summary"])

    def test_a_robot_is_still_timed_on_its_motor_encoder(self):
        self.assertEqual(report("steer_step", "FIELD")["timed_on"], "motor encoder")

    def test_no_advice_about_gains_the_simulator_ignores(self):
        for test, code in (("steer_step", "steer.sim_no_effect"), ("drive_step", "drive.sim_no_effect")):
            rep = report(test, "SIM")
            self.assertEqual([c for c in codes(rep) if c.startswith(("steer.", "drive."))], [code])
            self.assertIsNone(rep["next"])
            self.assertIn("practice pod", rep["findings"][0]["why"])
            self.assertTrue([f for f in report(test, "FIELD")["findings"] if f.get("action")], "a robot's run still advises")

    def test_a_wheel_that_does_not_turn_is_still_told(self):
        r = SimRunner()
        doc = r.run("steer_step")[0]
        doc["channels"]["m2.steer"] = [0.0] * len(doc["channels"]["t"])
        self.assertIn("steer.barely_moved", codes(advisor.analyze(dict(doc, gains=r.gains()), r.gains())))


class Tunes(unittest.TestCase):
    def tune(self, env, loop="steer", kind=autotune.SharedTune, **kw):
        r = SimRunner(env)
        t = kind(r, loop, check_every=0, max_rounds=4, **kw)
        t.state = "running"
        t._safe_run()
        return r, t

    def test_one_round_and_nothing_changed(self):
        for kind in (autotune.SharedTune, autotune.AutoTune):
            for loop in ("steer", "drive"):
                r, t = self.tune("SIM", loop, kind, method="smart", ff_first=True, levels=[0, 1, 2])
                self.assertEqual((t.state, t.round, r.runs, r.applied), ("finished", 1, 3, []), (kind, loop))
                self.assertTrue(t.message.startswith("Finished after one round"))
                self.assertEqual(t.changes(), [])
                self.assertTrue(all(p.status == "stopped" and p.best for p in t.pods))

    def test_a_robot_still_searches(self):
        r, t = self.tune("BLOCKS")
        self.assertGreater(t.round, 1)
        self.assertTrue(r.applied)

    def test_stopping_the_one_round_is_a_stop(self):
        r = SimRunner()
        t = autotune.SharedTune(r, "steer")
        t.state = "running"
        t.runner.run = lambda *a: (t.stop("Stopped."), (None, "ABORTED", "stopped"))[1]
        t._safe_run()
        self.assertEqual((t.state, t.round), ("stopped", 0))


if __name__ == "__main__":
    unittest.main()
