"""Decision 518: the auto-tuners in the simulator: the heading tune starts, Tune everything gets past the
move to the floor, a search starts from the simulator's own runs, and nothing of it is carried to the robot."""
import unittest
from unittest import mock

from slothtune import autotune, server, tuneleft


class Link:
    def __init__(self, env):
        self.env = env

    def environment(self):
        return {"active": self.env}

    def is_connected(self):
        return True

    def robot_info(self):
        return {"modules": ["frontleft"]}

    def gains(self):
        return {}


class Session:
    def __init__(self, env):
        self.link, self.project = Link(env), mock.Mock()
        self.project.name = "Examples"


class SimTunesTest(unittest.TestCase):
    def test_which_place(self):
        for env, want in (("SIM", "SIM"), ("FIELD", "FIELD"), ("BLOCKS", "BLOCKS")):
            self.assertEqual(server._place(autotune.RobotRunner(Session(env))), want)

    def test_only_the_simulator_may_stand_in_for_the_floor(self):
        for env, want in (("SIM", True), ("BLOCKS", False), ("NONE", False)):
            r = autotune.RobotRunner(Session(env))
            self.assertFalse(r.on_floor())
            r.sim_floor = True
            self.assertEqual(r.on_floor(), want, env)

    def test_tune_everything_passes_the_move_to_the_floor(self):
        r = autotune.RobotRunner(Session("SIM"))
        t = autotune.FullTune(r)
        t.stage = next(i for i, s in enumerate(t.STAGES) if s.get("move"))
        self.assertTrue(t._move_to_floor())
        self.assertEqual(t.done[t.stage]["state"], "done")
        self.assertTrue(r.on_floor())

    def test_the_search_starts_from_the_simulators_own_runs(self):
        for env in ("SIM", "BLOCKS"):
            with mock.patch("slothtune.runs.list_runs", return_value=[]) as listed:
                autotune.RobotRunner(Session(env)).prior_runs("steer_step")
            self.assertEqual(listed.call_args.kwargs["env"], env)

    def start(self, env, body):
        with mock.patch.object(server.S, "link", Link(env)), mock.patch.object(server.S, "project", Session(env).project), \
                mock.patch.object(server.S, "autotune", None), mock.patch.object(server.S, "sys_autotune", None), \
                mock.patch.object(autotune._Loop, "start", lambda s: None):
            r = server.api_autotune_start(dict(body, target="robot"))
            return r, server.S.autotune

    def test_the_heading_tune(self):
        self.assertTrue(self.start("SIM", {"loop": "heading"})[0]["ok"])
        self.assertTrue(self.start("FIELD", {"loop": "heading"})[0]["ok"])
        self.assertIn("on the floor", self.start("BLOCKS", {"loop": "heading"})[0]["error"])

    def test_a_simulated_tune_is_never_kept_to_carry_on_from(self):
        for env, kept in (("SIM", False), ("BLOCKS", True)):
            _, t = self.start(env, {"loop": "steer"})
            t.state, t.runner.held = "stopped", {"Steer/kP": 1.0}
            with mock.patch.object(tuneleft, "save") as save, mock.patch.object(tuneleft, "record", return_value={}), \
                    mock.patch.object(tuneleft, "clear") as clear, mock.patch.object(server.S, "project", Session(env).project), \
                    mock.patch.object(server.S, "link", Link(env)):
                if getattr(t, "on_end", None):
                    t.on_end(t)
            self.assertEqual(save.called, kept, env)
            self.assertFalse(clear.called)

    def test_shared_gains_are_not_called_one_pod(self):
        for kind, said in ((autotune.SharedTune, "the gains every pod shares"), (autotune.AutoTune, "pods meet every goal")):
            t = kind(autotune.PracticeRunner({}), "steer", max_rounds=1)
            t.run()
            self.assertEqual(t.state, "finished", t.message)
            self.assertIn(said, t.message)


class SharedGainsSayWhatTheyMissed(unittest.TestCase):
    def test_one_set_for_every_pod_is_never_counted_as_one_pod(self):
        # Decision 535: "0 of 1 pods met every goal", on a robot with four.
        t = autotune.SharedTune.__new__(autotune.SharedTune)
        t.pods = [autotune.Pod(t.ALL)]
        t.pods[0].best = {"goals": [["Overshoot", 12.0, 5.0, False], ["Delay", 0.02, 0.03, True]]}
        said = t._finished(0, 0)
        self.assertNotIn("of 1", said)
        self.assertIn("Overshoot 12 (goal 5)", said)
        self.assertNotIn("Delay", said)
        self.assertNotIn("missed", t._finished(1, 0))


if __name__ == "__main__":
    unittest.main()
