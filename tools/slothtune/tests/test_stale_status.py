"""Decision 153: a test stopped before it ever ran must end at once, and the test bar must show the
test it belongs to. Seen on the simulator: after ABORT (or "gave up") while WAITING, the laptop kept
the test "running" for 5 s waiting for data that never comes, refused the next test ("A test is
already running.") and the bar showed the robot's previous status words."""

import os
import time
import unittest

from slothtune import contract as C
from slothtune import link

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class ScriptedLink(link.RobotLink):
    """A RobotLink with no NetworkTables: the robot's status follows a script, and its result
    sequence number lands only when ``result_lands`` says so."""

    def __init__(self, states, result_lands=False):  # noqa: D107 - no NetworkTables here
        self.states = list(states)
        self.result_lands = result_lands
        self.seq = None
        self.aborted = False

    def start_heartbeat(self, gate=None):
        pass

    def wait_heartbeat_established(self, seconds=0.3):
        return True

    def environment(self):
        return {"active": "BLOCKS"}

    def robot_info(self):
        return {}

    def _send(self, test, module="ALL", args=None):
        self.seq = 42
        return self.seq

    def _wait_ack(self, seq, timeout=3.0):
        return True, "Accepted."

    def status(self):
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return {"seq": self.seq, "test": "steer_step", "state": state, "message": state.title(), "progress": 0.0}

    def abort(self):
        self.aborted = True

    def get(self, kind, name, default=None):
        if name == C.RESULT_SEQ:
            return self.seq if self.result_lands else 0
        if name == C.RESULT_OUTCOME:
            return ""
        return [] if kind.endswith("[]") else default

    def flush(self):
        pass


class AStopBeforeItRanEndsAtOnce(unittest.TestCase):
    def run_scripted(self, states, result_lands=False):
        lk = ScriptedLink(states, result_lands)
        seen = []
        t0 = time.monotonic()
        res = lk.run_test("steer_step", "frontleft", on_status=seen.append)
        return res, time.monotonic() - t0, seen

    def test_abort_while_waiting_does_not_wait_five_seconds_for_data(self):
        res, took, _ = self.run_scripted(["WAITING", "WAITING", "ABORTED"])
        self.assertEqual(res.outcome, "ABORTED")
        self.assertLess(took, 2.0, "nothing was recorded, so nothing is waited for")
        self.assertIn("The robot ended before any data was recorded.", res.notes)

    def test_an_abort_after_it_ran_still_waits_for_its_data(self):
        lk = ScriptedLink(["WAITING", "RUNNING", "RUNNING", "ABORTED"], result_lands=False)
        t0 = time.monotonic()
        res = lk.run_test("steer_step", "frontleft")
        self.assertGreaterEqual(time.monotonic() - t0, 4.5, "a run that ran may still send what it measured")
        self.assertEqual(res.outcome, "ABORTED")

    def test_a_finished_run_reads_its_data(self):
        res, took, seen = self.run_scripted(["RUNNING", "DONE"], result_lands=True)
        self.assertEqual(res.outcome, "DONE")
        self.assertLess(took, 2.0)
        self.assertNotIn("The robot ended before any data was recorded.", res.notes)
        self.assertEqual(seen[-1]["seq"], 42, "the status handed on carries its test's sequence number")


class TheBarShowsItsOwnTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(WEB, "app.js"), encoding="utf-8") as f:
            self.app = f.read()
        with open(os.path.join(os.path.dirname(WEB), "server.py"), encoding="utf-8") as f:
            self.server = f.read()

    def test_the_bar_reads_the_status_matched_to_its_test(self):
        self.assertIn("const status = t.running ? { test: t.test, state: t.state, message: t.message, "
                      "progress: t.progress, seq: t.seq } : robot;", self.app)
        self.assertNotIn("const status = (App.live && App.live.status) || st.status || {};", self.app)
        self.assertIn("progress=st[\"progress\"], seq=st[\"seq\"])", self.server, "the server keeps the seq")

    def test_an_ended_test_drops_the_bar_at_once(self):
        self.assertIn('const ended = status.state === "DONE" || status.state === "ABORTED";', self.app)
        self.assertIn("const running = !ended && (t.running || robot.state === \"RUNNING\" || "
                      "robot.state === \"WAITING\");", self.app)


if __name__ == "__main__":
    unittest.main()
