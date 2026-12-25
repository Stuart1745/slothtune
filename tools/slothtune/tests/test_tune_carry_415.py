"""Decision 415 (Stuart 12-24: "have it do the changes to the sessions easier and faster").

Black team's 12-05 session: 222 minutes, 20 of them in runs, 1.7 s between back-to-back rounds. The
rest went to stops, and after each one the tune began again at its first round. So:

* on a real robot a run the robot stops or refuses pauses the tune; Continue runs the same round again,
  the tune's gains put back if the robot restarted;
* a tune that did end short is kept, and Carry on starts from its stage and its gains."""

import os
import tempfile
import time
import types
import unittest
from unittest import mock

from slothtune import autotune as A
from slothtune import server, tuneleft

STEER = {"Steer/kP": 0.01, "Steer/kD": 0.005, "Steer/kI": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25}
SHOOK = "NOT on blocks: the chassis is moving (it shook at 8.4 ft/s^2)."


class Robot:
    """A robot with no physics. ``plan``: what each run does in turn, then DONE for ever: an outcome and
    its reason, or an exception to raise."""

    waits = True

    def __init__(self, gains=STEER, plan=(), pods=("frontleft",), floor=False):
        self.g, self.applied, self.n, self.plan = dict(gains), [], 0, list(plan)
        self.pods, self.floor, self.up, self.boots = list(pods), floor, True, 1

    def modules(self):
        return list(self.pods)

    def gains(self):
        return dict(self.g)

    def connected(self):
        return self.up

    def boot(self):
        return self.boots

    def on_floor(self):
        return self.floor

    def context(self, loop):
        return {}

    def apply(self, values, why):
        self.applied.append((dict(values), why))
        self.g.update(values)

    def invert_fix(self, module, what):
        return None

    def config_problems(self):
        return []

    def run(self, test, args=None):
        self.n += 1
        step = self.plan.pop(0) if self.plan else ("DONE", "")
        if isinstance(step, Exception):
            raise step
        return {"test": test, "channels": {}, "gains": dict(self.g)}, step[0], step[1]


def flat(doc, g, **_):
    return {"cost": 10.0, "score": 50, "next": None, "targets": []}


def until(t, state, timeout=10.0):
    end = time.time() + timeout
    while t.state != state and time.time() < end:
        time.sleep(0.01)
    return t.state == state


class Waits(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(A.advisor, "analyze", flat)
        patch.start()
        self.addCleanup(patch.stop)

    def tune(self, plan, rounds=4, runner=None):
        r = runner or Robot(plan=plan)
        t = A.SharedTune(r, "steer", check_every=0, max_rounds=rounds, method="advice")
        self.addCleanup(lambda: (t.stop(), A.wait(t, 30)))
        t.start()
        return r, t

    def test_a_run_the_robot_stops_pauses_the_tune_and_continue_runs_the_round_again(self):
        r, t = self.tune([("DONE", ""), ("ABORTED", SHOOK)])
        self.assertTrue(until(t, "paused"))
        self.assertIn("the robot stopped round 2: NOT on blocks", t.message)
        self.assertIn("press Continue to run the round again", t.message)
        self.assertEqual((t.round, r.n), (1, 2))
        t.resume()
        A.wait(t, 30)
        self.assertEqual((t.state, t.round, r.n), ("finished", 4, 5), "four rounds: the stopped one ran twice")
        self.assertTrue(any("Round 2 was stopped" in n and "ran the round again" in n for n in t.notes), t.notes)

    def test_a_refusal_waits_however_often_and_never_counts(self):
        no = ("REFUSED", "Say where the robot is first")
        r, t = self.tune([no, no, no, no])
        for _ in range(4):
            self.assertTrue(until(t, "paused"))
            self.assertIn("the robot refused round 1: Say where the robot is first. Fix that", t.message)
            t.resume()
            time.sleep(0.05)
        A.wait(t, 30)
        self.assertEqual((t.state, t.round), ("finished", 4))

    def test_three_stopped_runs_in_a_row_end_it(self):
        r, t = self.tune([("ABORTED", SHOOK)] * 3)
        self.assertTrue(until(t, "paused"))
        t.resume()
        time.sleep(0.05)
        self.assertTrue(until(t, "paused"))
        self.assertIn("That is 2 in a row: one more ends the tune.", t.message)
        t.resume()
        A.wait(t, 30)
        self.assertEqual(t.state, "stopped")
        self.assertIn("Stopped: the run ended aborted (3 in a row): NOT on blocks", t.message)

    def test_a_good_run_between_them_starts_the_count_again(self):
        r, t = self.tune([("ABORTED", SHOOK), ("ABORTED", SHOOK), ("DONE", ""), ("ABORTED", SHOOK), ("ABORTED", SHOOK)])
        for _ in range(4):
            self.assertTrue(until(t, "paused"))
            t.resume()
            time.sleep(0.05)
        A.wait(t, 30)
        self.assertEqual(t.state, "finished")

    def test_a_persons_abort_still_ends_it_at_once(self):
        r, t = self.tune([("DONE", ""), ("ABORTED", "Aborted from the laptop.")])
        A.wait(t, 30)
        self.assertEqual(t.state, "stopped")
        self.assertIn("Stopped: the run ended aborted: Aborted from the laptop.", t.message)
        self.assertEqual(r.n, 2)

    def test_the_practice_model_and_the_tests_end_as_before(self):
        r = Robot(plan=[("ABORTED", SHOOK)])
        r.waits = False
        r, t = self.tune(None, runner=r)
        A.wait(t, 30)
        self.assertEqual(t.state, "stopped")
        self.assertIn("Stopped: the run ended aborted: NOT on blocks", t.message)
        self.assertFalse(A.PracticeRunner.__dict__.get("waits", False))
        self.assertTrue(A.RobotRunner.waits)

    def test_a_robot_that_restarted_while_it_waited_gets_the_tunes_gains_back(self):
        r, t = self.tune([("DONE", ""), ("ABORTED", "Brownout: the robot restarted.")])
        self.assertTrue(until(t, "paused"))
        mine = r.gains()
        r.up, r.g = False, {}
        t.resume()
        end = time.time() + 10
        while "isn't connected" not in t.message and time.time() < end:
            time.sleep(0.01)
        self.assertEqual(t.state, "paused")
        self.assertIn("isn't connected. Connect, set where the robot is, then press Continue", t.message)
        r.up, r.g, r.boots = True, dict(STEER, **{"Steer/kP": 0.5}), 2    # back, on its saved gains
        r.applied.clear()
        t.resume()
        A.wait(t, 30)
        self.assertEqual(r.applied[0], ({"Steer/kP": mine["Steer/kP"]}, "Auto-tune: back on its own gains after the robot restarted"))
        self.assertEqual(t.state, "finished")

    def test_a_run_that_falls_over_is_a_stop_to_wait_out(self):
        r, t = self.tune([OSError("the link dropped")])
        self.assertTrue(until(t, "paused"))
        self.assertIn("the laptop lost the run (the link dropped)", t.message)
        t.resume()
        A.wait(t, 30)
        self.assertEqual(t.state, "finished")

    def test_off_a_real_robot_it_is_still_an_error(self):
        r = Robot(plan=[OSError("the link dropped")])
        r.waits = False
        r, t = self.tune(None, runner=r)
        A.wait(t, 30)
        self.assertIn("The tuner stopped on an error: the link dropped", t.message)

    def test_stop_while_it_waits_ends_it(self):
        r, t = self.tune([("ABORTED", SHOOK)])
        self.assertTrue(until(t, "paused"))
        t.stop()
        A.wait(t, 30)
        self.assertEqual((t.state, r.n), ("stopped", 1))

    def test_a_drive_tune_stopped_in_its_feedforward_stage_says_stopped(self):
        r = Robot({"Drive/kP": 0.1, "Drive/kI": 0.0, "Drive/kD": 0.0}, plan=[("ABORTED", SHOOK)])
        t = A.SharedTune(r, "drive", check_every=0, max_rounds=2, method="advice", ff_first=True)
        t.start()
        self.assertTrue(until(t, "paused"))
        t.stop()
        A.wait(t, 30)
        self.assertEqual(t.state, "stopped")


class Kept(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(tuneleft, "PATH", os.path.join(tmp.name, "data", "tune_left.json"))
        patch.start()
        self.addCleanup(patch.stop)

    def stopped(self, **kw):
        r = Robot(**kw)
        t = A.SharedTune(r, "steer", check_every=0, max_rounds=4, method="advice")
        t.state, t.message, t.round = "stopped", "Stopped: the run ended aborted: " + SHOOK, 7
        t._held()
        return r, t

    def test_the_record_and_its_words(self):
        r, t = self.stopped()
        rec = tuneleft.record(t, {"loop": "steer", "shared": True, "method": "smart", "gains": {"x": 1}, "target": "robot"},
                              "BLOCKS", clock=lambda: 1000.0)
        self.assertEqual(rec["body"], {"loop": "steer", "shared": True, "method": "smart"})
        self.assertEqual(rec["gains"], STEER)
        self.assertEqual((rec["round"], rec["env"]), (7, "BLOCKS"))
        tuneleft.save("Robot A", rec)
        got = tuneleft.load("Robot A", clock=lambda: 1000.0 + 25 * 60)
        s = tuneleft.summary(got, clock=lambda: 1000.0 + 25 * 60)
        self.assertEqual(s["title"], "Steering auto-tune, from the gains it had reached by round 7")
        self.assertEqual((s["short"], s["ago"], s["full"], s["loop"], s["shared"]),
                         ("Carry on from its gains", "25 min ago", False, "steer", True))
        self.assertIn("NOT on blocks", s["why"])
        self.assertIsNone(tuneleft.load("Robot B"))
        self.assertIsNone(tuneleft.load("Robot A", clock=lambda: 1000.0 + 13 * 3600), "past 12 hours it isn't offered")

    def test_a_robot_that_restarted_is_recorded_on_what_the_last_round_ran(self):
        r, t = self.stopped()
        t.pods[0].best = {"round": 3, "gains": {"Steer/kP": 0.02}, "score": 80, "cost": 1.0}
        r.boots, r.g = 2, dict(STEER, **{"Steer/kP": 0.5, "Steer/kD": 0.9})     # restarted: its saved gains
        rec = tuneleft.record(t, {"loop": "steer"}, "BLOCKS")
        self.assertEqual(rec["gains"]["Steer/kD"], 0.005, "what the last round ran on, not the saved gains")
        self.assertEqual(rec["gains"]["Steer/kP"], 0.02, "with the pod's best over it")
        r.up = False
        self.assertEqual(tuneleft.record(t, {"loop": "steer"}, None)["gains"]["Steer/kP"], 0.02)

    def test_clear_only_forgets_its_own_kind(self):
        tuneleft.save("Robot A", {"when": time.time(), "body": {"full": True}, "gains": {}})
        tuneleft.clear("Robot A", full=False, loop="steer")
        self.assertIsNotNone(tuneleft.load("Robot A"), "a steering tune that finished")
        tuneleft.clear("Robot A", full=True)
        self.assertIsNone(tuneleft.load("Robot A"))
        tuneleft.save("Robot A", {"when": time.time(), "body": {"loop": "drive"}, "gains": {}})
        tuneleft.clear("Robot A", full=False, loop="steer")
        self.assertIsNotNone(tuneleft.load("Robot A"))
        tuneleft.clear("Robot A", full=False, loop="drive")
        self.assertIsNone(tuneleft.load("Robot A"))

    def test_tune_everything_keeps_its_stage_and_carries_on_from_it(self):
        r = Robot(pods=["frontleft"])
        first = A.FullTune(r, shared=True, method="advice")
        first.stage, first.state, first.message = 3, "stopped", "Stage 4 stopped: " + SHOOK
        first.done[0].update(state="done", summary="nothing found")
        first.done[1].update(state="done", summary="kV 2.12-2.14, each wheel's median of 12 run(s)")
        first.done[2].update(state="done", summary="best 91-91, 1 of 1 pods met every goal")
        first.done[3].update(state="stopped", summary="best 60-60")
        first.ff_none["blocks"] = False
        first._held()
        rec = tuneleft.record(first, {"full": True, "shared": True, "loop": "drive"}, "BLOCKS")
        self.assertEqual((rec["stage"], rec["stage_count"], rec["stage_title"]), (3, len(A.FullTune.STAGES), "Steering on blocks"))
        self.assertEqual(tuneleft.summary(rec)["short"], "Carry on from stage 4")
        self.assertIn("Tune everything, from stage 4 of 14 (Steering on blocks)", tuneleft.summary(rec)["title"])

        made = []
        real = A.SharedTune

        def spy(*a, **kw):
            made.append((a[1], kw.get("explore")))
            return real(*a, **kw)
        with mock.patch.object(A.advisor, "analyze", flat), mock.patch.object(A, "SharedTune", spy):
            t = A.FullTune(r, shared=True, method="advice", stage_rounds=1, first_stage=rec["stage"],
                           earlier=rec["stages"], flags=rec["flags"])
            t.start()
            self.assertTrue(until(t, "paused"), "the blocks stages done, it waits for the robot to go to the floor")
            self.assertEqual(made, [("steer", False)], "only the stage it stopped in ran, and without the spread again")
            self.assertEqual([d["state"] for d in t.done[:5]], ["done", "done", "done", "done", "running"])
            self.assertEqual(t.done[1]["summary"], "kV 2.12-2.14, each wheel's median of 12 run(s)")
            self.assertEqual(t.ff_none, {"blocks": False})
            t.stop()
            A.wait(t, 30)

    def test_the_server_keeps_a_stopped_robot_tune_and_forgets_a_finished_one(self):
        r, t = self.stopped()
        project = types.SimpleNamespace(name="Robot A")
        with mock.patch.object(server.S, "project", project), mock.patch.object(server.S, "autotune", None):
            server._tune_ended(t, {"loop": "steer", "shared": True})
            offer = server._carry_offer()
            self.assertEqual(offer["short"], "Carry on from its gains")
            self.assertEqual(server.api_autotune(None)["carry"]["loop"], "steer")
            t.state = "finished"
            server._tune_ended(t, {"loop": "drive"})
            self.assertIsNotNone(server._carry_offer(), "a drive tune that finished doesn't forget the steering one")
            server._tune_ended(t, {"loop": "steer"})
            self.assertIsNone(server._carry_offer())
            self.assertFalse(server.api_autotune_start({"carry": True})["ok"])
            self.assertIn("no stopped tune to carry on from", server.api_autotune_start({"carry": True})["error"])

    def test_a_tune_that_never_ran_anything_isnt_kept(self):
        t = A.SharedTune(Robot(), "steer", method="advice")
        t.state = "stopped"
        with mock.patch.object(server.S, "project", types.SimpleNamespace(name="Robot A")):
            server._tune_ended(t, {"loop": "steer"})
        self.assertIsNone(tuneleft.load("Robot A"))

    def test_carrying_on_puts_the_gains_back_but_not_another_places_feedforward(self):
        r = Robot(dict(STEER, **{"FF/frontleft/kV": 0.0, "Steer/kP": 0.5}))
        rec = {"when": time.time(), "env": "BLOCKS",
               "gains": dict(STEER, **{"FF/frontleft/kV": 2.13, "Steer/kP": 0.02, "Pod/gone/Steer/kP": 1.0})}
        note = server._carry_gains(r, rec)
        self.assertEqual(r.applied, [({"Steer/kP": 0.02, "FF/frontleft/kV": 2.13}, "Auto-tune: carrying on, back on the gains it had reached")])
        self.assertIn("2 gain(s) put back on the robot.", note)
        floor = Robot(dict(STEER, **{"FF/frontleft/kV": 0.0, "Steer/kP": 0.5}), floor=True)
        note = server._carry_gains(floor, rec)
        self.assertEqual(floor.applied[0][0], {"Steer/kP": 0.02})
        self.assertIn("its feedforward was left off (the robot is in a different place now)", note)
        same = Robot(rec["gains"])
        self.assertIn("the robot already ran its gains", server._carry_gains(same, dict(rec, gains=dict(same.g))))
        self.assertEqual(same.applied, [])

    def test_a_tuner_tells_the_server_when_it_ends(self):
        r = Robot()
        seen = []
        with mock.patch.object(A.advisor, "analyze", flat):
            t = A.SharedTune(r, "steer", check_every=0, max_rounds=1, method="advice")
            t.on_end = lambda x: seen.append(x.state)
            t.start()
            A.wait(t, 30)
        self.assertEqual(seen, ["finished"])

    def test_the_page_offers_it(self):
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
        with open(os.path.join(web, "autotune.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('id="at-carry"', js)
        self.assertIn('id="at-again"', js)
        self.assertIn('{ carry: true, target: "robot" });  // needs-library: #at-carry', js)
        with open(os.path.join(web, "tips.js"), encoding="utf-8") as fh:
            self.assertIn('"autotune.carry"', fh.read())


if __name__ == "__main__":
    unittest.main()
