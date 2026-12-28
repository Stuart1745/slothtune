"""Decision 516: a mechanism whose code hasn't closed its loop yet runs its step test before it is measured, so
the measuring run knows which gains its code uses."""
import types
import unittest

from slothtune import autotune as A


class AtRest(A.PracticeSystemRunner):
    """A shooter that has only sat still since the robot code started: open loop until its code runs it."""

    def __init__(self, opens="Velocity", start="DutyCycle", fails=False):
        super().__init__("Shooter", "FLYWHEEL", gains={"kP": 1e-5}, spark=True, control="Velocity")
        self.mode, self.opens, self.fails, self.ran = start, opens, fails, []

    def control_now(self):
        return self.mode

    def registered(self):
        return dict(super().registered(), control=self.mode)

    def run(self, test, *a):
        self.ran.append(test)
        if test == "system_step":
            if self.fails:
                return None, "ABORTED", "Shooter moved faster than the test allows: stopped."
            self.mode = self.opens
        return super().run(test, *a)


def tune(runner):
    t = A.ModelTune(runner, runner.name)
    t.start()
    A.wait(t, 120)
    return t


class ModeFirst(unittest.TestCase):
    def test_it_runs_first_and_its_gains_are_worked_out(self):
        r = AtRest()
        t = tune(r)
        self.assertEqual(r.ran[:3], ["system_step", "system_id", "system_step"], "the baseline once, before")
        self.assertNotIn("nothing to apply", t.reason)
        self.assertTrue(t.baseline and t.checks)
        self.assertEqual(t.report["basis"]["control"], "Velocity")

    def test_a_loop_already_seen_is_measured_first_as_before(self):
        r = AtRest(start="Velocity")
        tune(r)
        self.assertEqual(r.ran[:2], ["system_id", "system_step"])

    def test_code_that_stays_open_loop_is_told_so_after_one_run_of_each(self):
        r = AtRest(opens="DutyCycle")
        t = tune(r)
        self.assertEqual(r.ran, ["system_step", "system_id"])
        self.assertIn("nothing to apply", t.reason)

    def test_a_first_run_that_stops_for_safety_measures_nothing(self):
        r = AtRest(fails=True)
        t = tune(r)
        self.assertEqual(r.ran, ["system_step"])
        self.assertEqual((t.state, t.status), ("stopped", "stopped"))
        self.assertIn("faster than the test allows", t.message)

    def test_the_robot_is_asked_through_its_link(self):
        link = types.SimpleNamespace(systems=lambda: [{"name": "Shooter", "control": "DutyCycle"}, {"name": "Lift"}])
        ask = lambda n: A.RobotSystemRunner(types.SimpleNamespace(link=link, project=None), n, {}).control_now()
        self.assertEqual((ask("Shooter"), ask("Lift"), ask("Gone")), ("DutyCycle", "", ""))


if __name__ == "__main__":
    unittest.main()
