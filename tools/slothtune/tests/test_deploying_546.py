"""Decision 546: Deploy from the page (deploying.py), with a stand-in for Gradle."""
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from slothtune import deploying as D, deploylook, server
from slothtune.tests.test_teamcode_542 import PIDF, write

FILE = "swerve/modules/pidfproperties.json"
OK = {"go": True, "why": "same", "rows": [], "kept": "k", "runs": "Two words"}
ROW = {"what": "Steering kP", "mine": 0.005, "theirs": 0.02, "mine_set": True, "theirs_set": True}
GOOD = ["> Task :compileJava", "> Task :jar", "> Task :discoverroborio", "> Task :deployroborio", "BUILD SUCCESSFUL in 9s"]
NOBODY = ["> Task :discoverroborio FAILED", "admin @ 10.17.45.2: Resolved but not connected.", "Missing Target!",
          "Are you connected to the robot, and is it on?", "* What went wrong:", "Execution failed for task ':discoverroborio'."]
BROKEN = ["> Task :compileJava FAILED", r"C:\robots\Two words\src\main\java\frc\robot\Robot.java:12: error: ';' expected", "1 error"]
NO_NET = ["* What went wrong:", "Execution failed for task ':compileJava'.", "> Could not resolve com.example:lib:1.2.3."]


class Deploying(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="slothtune-546-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch("slothtune.paths.DATA", os.path.join(self.dir, "data"))
        p.start()
        self.addCleanup(p.stop)
        self.project = mock.Mock(path=os.path.join(self.dir, "Two words"))
        self.project.name = "Two words"
        write(self.project.path, {FILE: PIDF})
        self.job, self.runs, self.ended = D.Job(), [], []

    def gradle(self, *plans):
        """Each run's plan: (lines, exit code, seconds to hang after them)."""
        def how(offline):
            lines, code, hang = plans[len(self.runs)]
            self.runs.append(offline)
            py = f"import sys,time\nfor s in {lines!r}: print(s, flush=True)\ntime.sleep({hang})\nsys.exit({code})"
            return [sys.executable, "-c", py], self.dir, dict(os.environ)
        return how

    def go(self, *plans, seen=OK, wait=True, **kw):
        self.assertTrue(self.job.start(self.project, 1745, self.gradle(*plans), look=lambda *a: seen,
                                       done=lambda ok, v: self.ended.append(ok), **kw))
        if wait:
            self.job.thread.join(45)
            self.assertFalse(self.job.running())
        return self.job.view()

    def until(self, what):
        end = time.time() + 45
        while time.time() < end:
            if what(self.job.view()):
                return
            time.sleep(0.05)
        self.fail(f"never: {self.job.view()}")

    def test_a_deploy_that_works_is_remembered(self):
        self.assertIsNone(D.pending(self.project))
        v = self.go((GOOD, 0, 0))
        self.assertEqual((v["state"], self.ended, self.runs), ("done", [True], [False]))
        self.assertIn("BUILD SUCCESSFUL in 9s", v["log"])
        self.assertEqual(D.pending(self.project), [])
        write(self.project.path, {FILE: PIDF.replace("0.005,", "0.01,")})
        self.assertEqual([(r["what"], r["was"], r["now"]) for r in D.pending(self.project)], [("Steering kP", 0.005, 0.01)])

    def test_it_asks_and_a_yes_covers_only_what_was_shown(self):
        seen = {"go": False, "why": "differs", "rows": [ROW], "kept": "k", "runs": "Two words"}
        v = self.go(seen=seen)
        self.assertEqual((v["state"], self.runs), ("asks", []))
        self.assertIn("1 setting this Sloth Tune didn't put there", v["text"])
        other = dict(seen, rows=[dict(ROW, theirs=0.03)])      # tuned again meanwhile: the same count, another value
        self.assertEqual(self.go(seen=other, yes=v["token"])["state"], "asks")
        self.assertEqual(self.go((GOOD, 0, 0), seen=seen, yes=v["token"])["state"], "done")

    def test_no_robot_is_asked_about_before_a_minute_of_building(self):
        v = self.go(seen={"go": True, "why": "no_robot", "rows": []})
        self.assertEqual((v["state"], v["why"], self.runs), ("asks", "no_robot", []))
        v = self.go((NOBODY, 1, 0), seen={"go": True, "why": "no_robot", "rows": []}, yes=v["token"])
        self.assertEqual((v["state"], v["why"], self.ended[-1]), ("error", "no_robot", False))

    def test_failures_are_said_in_words(self):
        v = self.go((BROKEN, 1, 0))
        self.assertEqual((v["why"], v["lines_out"]), ("compile", ["Robot.java line 12: ';' expected"]))
        self.assertIsNone(D.pending(self.project), "a deploy that failed is not remembered")
        self.assertEqual(D.explain(["* What went wrong:", "Something new.", "* Try:"])["lines"], ["Something new."])

    def test_no_internet_tries_what_the_laptop_has(self):
        v = self.go((NO_NET, 1, 0), (GOOD, 0, 0))
        self.assertEqual((v["state"], v["offline"], self.runs), ("done", True, [False, True]))
        self.runs.clear()
        v = self.go((NO_NET, 1, 0), (["> No cached version of com.example:lib:1.2.3 available for offline mode."], 1, 0))
        self.assertEqual((v["why"], self.runs), ("library", [False, True]))
        self.runs.clear()
        self.assertEqual(self.go((NO_NET, 1, 0), (NOBODY, 1, 0))["why"], "no_robot", "the second try's reason, not the first's")

    def test_a_deploy_cut_off_while_writing_says_so(self):
        v = self.go((GOOD[:4] + ["* What went wrong:", "Session is being closed"], 1, 0))
        self.assertEqual((v["state"], v["why"]), ("error", "half"))
        self.assertIn("only part of the new code", v["text"])
        self.assertNotIn("Nothing on the robot changed", v["text"])

    def test_stop_ends_a_build_but_never_a_write(self):
        self.go((GOOD[:1], 0, 60), wait=False)
        self.until(lambda v: v["log"])
        self.assertFalse(self.job.start(self.project, 1745, None), "one at a time")
        self.assertIsNone(self.job.stop())
        self.job.thread.join(30)
        self.assertEqual(self.job.view()["state"], "stopped")
        self.runs.clear()
        self.go((GOOD[:4], 0, 3), wait=False)
        self.until(lambda v: v.get("writing"))
        self.assertIn("let it finish", self.job.stop())
        self.job.thread.join(45)
        self.assertEqual(self.job.view()["state"], "done")

    def test_a_robot_enabled_during_the_build_is_not_written_to(self):
        why = []
        self.go((["> Task :compileJava"], 0, 0), blocked=lambda: "The robot is teleop: disable it first.")
        self.assertEqual((self.job.view()["text"], self.runs), ("The robot is teleop: disable it first.", []))
        self.job.start(self.project, 1745, self.gradle((GOOD[:1], 0, 2), ), look=lambda *a: OK,
                       blocked=lambda: why.append(1) or ("The robot is teleop: disable it first." if len(why) > 1 else None))
        self.job.thread.join(45)
        v = self.job.view()
        self.assertEqual((v["state"], v["why"]), ("error", "held"))
        self.assertFalse(v.get("writing"))
        self.assertIn("Nothing on the robot changed", v["text"])


class Server(unittest.TestCase):
    def setUp(self):
        for name, v in (("_DEPLOY", {"job": None}), ("_CODE", {"state": "idle"})):
            p = mock.patch.object(server, name, v)
            p.start()
            self.addCleanup(p.stop)
        project = mock.Mock(path="nowhere")
        project.name = "Two words"
        p = mock.patch.object(server.S, "project", project)
        p.start()
        self.addCleanup(p.stop)

    def test_it_refuses_with_a_reason(self):
        self.assertEqual(server.api_deploy({})["code"], "NO_LIBRARY")
        with mock.patch("slothtune.cli.builds_the_library", return_value=True):
            with mock.patch.object(server, "_robot_enabled", return_value="The robot is teleop: disable it first."):
                self.assertIn("disable it first", server.api_deploy({})["error"])
                with mock.patch.object(server, "_in_sim", return_value=True), mock.patch.object(D.Job, "start", return_value=True):
                    self.assertTrue(server.api_deploy({})["ok"], "a simulator that is enabled is no reason")
            with mock.patch.object(server, "_test_under_way", return_value=True):
                self.assertIn("A test is running", server.api_deploy({})["error"])
            server._CODE["state"] = "pulling"
            self.assertIn("being copied", server.api_deploy({})["error"])
        server._CODE["state"] = "idle"
        with mock.patch.object(D.Job, "running", return_value=True):
            self.assertIn("A deploy is running", server.api_code_pull({})["error"])

    def test_errors_in_this_copy_are_said_before_it_goes_on_the_robot(self):
        """Decision 561: read from the files as they are now, and never a reason to refuse."""
        found = [{"level": "error", "title": "DIO port 3 is opened twice", "why": "It stops."}, {"level": "warn", "title": "Soft"}]
        with mock.patch("slothtune.yagslcfg.Project") as fresh, mock.patch("slothtune.yagslcfg.lint", return_value=found):
            self.assertEqual(server.api_deploy_state()["wrong"], [{"title": "DIO port 3 is opened twice", "why": "It stops."}])
            fresh.assert_called_once_with("nowhere")
            with mock.patch.object(D.Job, "running", return_value=True):
                self.assertEqual(server.api_deploy_state()["wrong"], [], "not while one is running: it is asked twice a second")
        self.assertEqual(D.wrong(server.S.project), [], "files it can't read say nothing")

    def test_the_yes_and_the_command_are_passed_on(self):
        with mock.patch("slothtune.cli.builds_the_library", return_value=True), mock.patch("slothtune.cli.clean_stale_classes"), \
                mock.patch("slothtune.cli.robot_gradle", side_effect=lambda p, task, offline: (task, offline)), \
                mock.patch.object(D.Job, "start", return_value=True) as start, mock.patch.object(server, "_case_add") as case:
            server.api_deploy({"yes": "abc"})
            _project, _team, gradle, blocked, yes, done = start.call_args[0]
            self.assertEqual((gradle(True), yes, blocked), (("deploy", True), "abc", server._deploy_blocked))
            done(True, {"state": "done", "text": "Deployed.", "changed": [{"what": "Steering kP"}]})
            case.assert_called_once_with("deploy", ok=True, said="Deployed.", changed=["Steering kP"])
            done(False, {"state": "asks"})
            self.assertEqual(case.call_count, 1, "a question is no deploy")


if __name__ == "__main__":
    unittest.main()
