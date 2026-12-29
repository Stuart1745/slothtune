"""Decision 636: wheels that stop in the middle of the feedforward ramp give no gains, and the finding says why."""
import copy
import unittest

from slothtune import advisor, analysis as A, plant


def run(env="FIELD", stop=None, wheels=(0, 1, 2, 3)):
    """A feedforward run off the model plant; from ``stop`` seconds into it, these wheels stand still."""
    ch = copy.deepcopy(plant.drive_ff(quasi_s=6, max_v=6))
    if stop is not None:
        for i in wheels:
            ch[f"m{i}.v"] = [0.0 if t >= stop and p == 1 else v for t, p, v in zip(ch["t"], ch["phase"], ch[f"m{i}.v"])]
    return {"test": "drive_ff", "env": env, "channels": ch, "meta": {"kv_nominal": 2.1}, "args": {}}


def told(rep):
    return [f for f in rep["findings"] if f.get("code") in ("ff.stopped", "ff.no_fit")]


class Stopped(unittest.TestCase):
    def test_a_ramp_nobody_stopped_is_left_alone(self):
        rep = advisor.feedforward_report(run())
        self.assertEqual(told(rep), [])
        self.assertTrue(all(m["ok"] for m in rep["modules"].values()))

    def test_one_finding_for_the_robot_and_no_gains(self):
        rep = advisor.feedforward_report(run(stop=4.5))
        self.assertEqual([f["code"] for f in told(rep)], ["ff.stopped"])
        self.assertTrue(told(rep)[0]["title"].startswith("The wheels stopped at 4.5 s"))
        self.assertIn("Measure the clear floor again", told(rep)[0]["why"])
        self.assertFalse(any(m["ok"] for m in rep["modules"].values()))

    def test_the_simulator_and_the_blocks_have_their_own_words(self):
        self.assertIn("Restart the simulator", told(advisor.feedforward_report(run("SIM", 4.5)))[0]["why"])
        self.assertIn("On blocks nothing should stop a wheel", told(advisor.feedforward_report(run("BLOCKS", 4.5)))[0]["why"])

    def test_one_wheel_is_named_and_the_others_are_still_read(self):
        rep = advisor.feedforward_report(run(stop=4.5, wheels=(2,)))
        self.assertEqual(sum(1 for m in rep["modules"].values() if m["ok"]), 3)
        self.assertNotIn("The wheels", told(rep)[0]["title"])

    def test_a_simulator_without_friction_is_no_fault(self):
        first = lambda rep: next(iter(rep["modules"].values()))  # noqa: E731
        r = run()
        ch = r["channels"]
        took = first(advisor.feedforward_report(r))["kS"] + 0.1         # the model's friction and 0.1 V more
        ch["m0.volts"] = [x - took if v > 0.05 else x + took if v < -0.05 else x for x, v in zip(ch["m0.volts"], ch["m0.v"])]
        self.assertFalse(first(advisor.feedforward_report(r))["ok"])
        self.assertTrue(first(advisor.feedforward_report(dict(r, env="SIM")))["ok"])

    def test_the_simulators_motor_model_is_not_the_robots(self):
        ctx = {"drive_kind": "vortex", "wheel_d_in": 4.0, "drive_gear": 6.75}
        self.assertIn("motor", advisor.feedforward_report(run("FIELD"), ctx=ctx))
        self.assertNotIn("motor", advisor.feedforward_report(run("SIM"), ctx=ctx))

    def test_a_blink_or_a_slow_wheel_is_not_stopped(self):
        ch = run()["channels"]
        v = [0.0 if 4.5 <= t < 4.6 else x for t, x in zip(ch["t"], ch["m0.v"])]
        self.assertIsNone(A.ramp_stopped(ch["t"], ch["phase"], ch["m0.volts"], v))
        self.assertIsNone(A.ramp_stopped(ch["t"], ch["phase"], ch["m0.volts"], [0.05] * len(v)))


if __name__ == "__main__":
    unittest.main()
