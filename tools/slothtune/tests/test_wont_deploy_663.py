"""Decisions 663 to 665: the problem "The code won't build or deploy", what the last deploy from the page says
to its checks, and the lesson on what a deploy does.

"Deploy again and read the console for the error" was all Troubleshoot said about a deploy that fails, which is
where a student is left alone with red text. The problem follows a deploy through its steps in the order it does
them, and a deploy from the page already knows which step it stopped at."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import deploying, diagnose, server, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
SID = "wont_deploy"
SHORTS = ["Code compiles", "Libraries on this laptop", "Laptop reaches the robot", "Team number is this robot's",
          "roboRIO image this season's", "Deploy runs to the end", "New code is what runs"]


def named(ev, short):
    return next(c for c in ev["checks"] if c["short"] == short)


def said(ev):
    """What each check was told: {short: (suggest, by)} for the ones told anything."""
    return {c["short"]: (c.get("suggest"), c.get("suggest_by")) for c in ev["checks"] if c.get("suggest")}


class ProblemTest(unittest.TestCase):
    def setUp(self):
        self.s = diagnose.BY_ID[SID]

    def test_it_comes_before_the_code_it_puts_there(self):
        start = next(e for e in diagnose.ENTRY if e[0] == "connect")     # decision 710 merged the two choices
        self.assertEqual(start[3][2:4], [SID, "no_robot_code"], "a deploy comes before the code it puts there")
        self.assertIn("the code won't deploy", start[2])
        self.assertEqual(sum(SID in e[3] for e in diagnose.ENTRY), 1)
        self.assertEqual(diagnose.GROUPS[SID][0], ["connect"])

    def test_the_checks_are_a_deploys_steps_in_order(self):
        self.assertEqual([c["short"] for c in self.s["checks"]], SHORTS)
        self.assertEqual([c["tier"] for c in self.s["checks"]], [1, 1, 1, 1, 1, 2, 3])
        # The build and the libraries need no robot at all.
        self.assertEqual([c["where"] for c in self.s["checks"]], [diagnose.LAPTOP] * 4 + [diagnose.DISABLED] * 3)
        self.assertIn("chain", self.s["note"])

    def test_each_check_opens_the_place_that_answers_it(self):
        act = {c["short"]: c["action"] for c in self.s["checks"]}
        for short in ("Code compiles", "Libraries on this laptop", "Team number is this robot's"):
            self.assertEqual(act[short], {"type": "deploy"}, short)
        self.assertEqual(act["Laptop reaches the robot"], {"type": "troubleshoot", "symptom": "no_comms"})
        self.assertEqual(act["roboRIO image this season's"], diagnose.NETCHECK)
        self.assertEqual(act["Deploy runs to the end"], {"type": "troubleshoot", "symptom": "comms_drops"})
        self.assertEqual(act["New code is what runs"], {"type": "troubleshoot", "symptom": "no_robot_code"})
        for a in act.values():
            if a["type"] == "troubleshoot":
                self.assertIn(a["symptom"], diagnose.BY_ID)

    def test_the_network_check_still_answers_what_it_can(self):
        net = {"checks": [{"id": "robot-ping", "level": "fail", "title": "The robot (10.99.90.2) doesn't answer"}]}
        c = named(diagnose.evaluate(SID, net=net), "Laptop reaches the robot")
        self.assertEqual((c.get("auto_answer"), c["evidence"]), ("no", ["The robot (10.99.90.2) doesn't answer"]))

    def test_no_robot_code_sends_a_failed_deploy_here(self):
        fix = named(diagnose.BY_ID["no_robot_code"], "Robot code running")["fix"]
        self.assertIn(self.s["title"], fix)
        self.assertNotIn("read the console", fix)

    def test_it_is_rev_only(self):
        text = json.dumps(self.s).lower()
        for word in ("ctre", "talon", "falcon", "kraken", "pigeon", "cancoder", "phoenix"):
            self.assertNotIn(word, text)


class LastDeployTest(unittest.TestCase):
    """How far each way a deploy can end got: only what is certain."""

    def told(self, job):
        return said(diagnose.add_deploy(diagnose.evaluate(SID), job))

    def test_a_compile_error_says_so_in_the_deploys_own_words(self):
        lines = ["> Task :compileJava", "C:\\code\\src\\main\\java\\frc\\robot\\Robot.java:53: error: ';' expected", "BUILD FAILED"]
        e = deploying.explain(lines)
        ev = diagnose.add_deploy(diagnose.evaluate(SID), {"state": "error", "why": e["why"], "text": e["text"], "lines_out": e["lines"]})
        self.assertEqual(said(ev), {"Code compiles": ("no", "deploy")})
        got = named(ev, "Code compiles")["evidence"][0]
        self.assertIn("The code doesn't compile: 1 error.", got)
        self.assertIn("Robot.java line 53: ';' expected", got)
        self.assertIsNone(named(ev, "Code compiles").get("auto_answer"), "the code may have changed since: a person answers")

    def test_a_missing_library_and_a_robot_not_found_each_name_one_step(self):
        self.assertEqual(self.told({"state": "error", "why": "library", "text": "A library isn't here.", "lines_out": []}),
                         {"Libraries on this laptop": ("no", "deploy")})
        self.assertEqual(self.told({"state": "error", "why": "no_robot", "text": "The robot wasn't found.", "lines_out": []}),
                         {"Laptop reaches the robot": ("no", "deploy")})

    def test_one_that_stopped_while_writing_got_past_every_step_before(self):
        told = self.told({"state": "error", "why": "half", "text": "It stopped while writing to the robot.", "lines_out": []})
        self.assertEqual(told, {"Code compiles": ("yes", "deploy"), "Libraries on this laptop": ("yes", "deploy"),
                                "Laptop reaches the robot": ("yes", "deploy"), "roboRIO image this season's": ("yes", "deploy"),
                                "Deploy runs to the end": ("no", "deploy")})

    def test_one_that_ended_well_leaves_the_team_number_and_the_new_code_to_the_person(self):
        ev = diagnose.add_deploy(diagnose.evaluate(SID), {"state": "done", "text": "Deployed."})
        self.assertEqual(set(SHORTS) - set(said(ev)), {"Team number is this robot's", "New code is what runs"})
        self.assertTrue(all(v == ("yes", "deploy") for v in said(ev).values()))
        self.assertEqual(named(ev, "Deploy runs to the end")["evidence"], ["It ran to its end."])
        self.assertEqual(named(ev, "Code compiles")["evidence"], ["It got past this step."])

    def test_what_says_nothing_about_a_build_says_nothing(self):
        for job in (None, {}, {"state": "idle"}, {"state": "stopped", "text": "Stopped."},
                    {"state": "asks", "why": "other"}, {"state": "error", "why": "held", "text": "Enabled."},
                    {"state": "error", "why": "other", "text": "The deploy failed. What Gradle said:"},
                    {"state": "done", "back": "20261229", "text": "Put back."}):
            self.assertEqual(self.told(job), {}, job)

    def test_stronger_evidence_keeps_its_answer(self):
        net = {"checks": [{"id": "robot-ping", "level": "fail", "title": "The robot doesn't answer"}]}
        ev = diagnose.add_deploy(diagnose.evaluate(SID, net=net), {"state": "done", "text": "Deployed."})
        c = named(ev, "Laptop reaches the robot")
        self.assertEqual((c.get("auto_answer"), c.get("suggest")), ("no", None), "what the network check found now outranks an older deploy")

    def test_it_speaks_to_this_problem_only(self):
        ev = diagnose.add_deploy(diagnose.evaluate("no_robot_code"), {"state": "done", "text": "Deployed."})
        self.assertFalse([c for c in ev["checks"] if c.get("suggest_by") == "deploy"])

    def test_every_ending_the_deploy_can_explain_is_one_this_knows(self):
        whys = {deploying.explain([line])["why"] for line in (
            "Robot.java:1: error: x", "Are you connected to the robot, and is it on?", "No cached version available", "boom")}
        self.assertEqual(whys, {"compile", "no_robot", "library", "other"})
        self.assertEqual(set(diagnose._DEPLOY_GOT), (whys - {"other"}) | {"half", "done"})
        self.assertLessEqual(set(diagnose.DEPLOY_CHECKS), set(SHORTS))


class Job:
    """A deploy as the page's one job tells it."""

    def __init__(self, **view):
        self.said = dict({"state": "error", "why": "compile", "text": "The code doesn't compile: 1 error.",
                          "lines_out": ["Robot.java line 5: cannot find symbol"], "robot": "robot", "running": False}, **view)

    def view(self):
        return dict(self.said)


class ServerTest(unittest.TestCase):
    def ask(self, job):
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "robot")
            shutil.copytree(os.path.join(ROBOTS, "Peashooter", "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
            with mock.patch.object(server.S, "project", yagslcfg.Project(dst)), mock.patch.object(server.S, "link", None), \
                    mock.patch.object(server.S, "flags", []), mock.patch.object(server.S, "netcheck_last", None), \
                    mock.patch.object(server.runs, "list_runs", lambda *a, **k: []), mock.patch.dict(server._DEPLOY, {"job": job}):
                return said(server.api_diagnose(SID))

    @needs_robots
    def test_the_problem_page_carries_what_the_last_deploy_said(self):
        self.assertEqual(self.ask(Job()), {"Code compiles": ("no", "deploy")})

    @needs_robots
    def test_not_one_still_running_nor_another_robots_nor_none(self):
        self.assertEqual(self.ask(Job(running=True)), {})
        self.assertEqual(self.ask(Job(robot="another robot")), {})
        self.assertEqual(self.ask(None), {})


class PageTest(unittest.TestCase):
    def setUp(self):
        self.page = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.server = (HERE.parent / "server.py").read_text(encoding="utf-8")

    def test_the_page_opens_deploy_and_says_who_spoke(self):
        self.assertIn('deploy: "Open Deploy"', self.page)
        self.assertIn('a.type === "deploy"', self.page)
        self.assertIn('deploy: "The last deploy from this page:"', self.page)

    def test_a_deploy_that_fails_offers_the_walk(self):
        """Decision 666: for exactly the endings the problem has a check for."""
        box = (WEB / "deploy.js").read_text(encoding="utf-8")
        whys = sorted(set(diagnose._DEPLOY_GOT) - {"done"})
        self.assertIn("const WALKS = " + json.dumps(["compile", "library", "no_robot", "half"]) + ";", box)
        self.assertEqual(whys, sorted(["compile", "library", "no_robot", "half"]))
        self.assertIn('id="dp-walk" data-tip="deploy.walk"', box)
        self.assertIn('on("#dp-walk", () => { App.closeModal(); App.show("trouble"); Trouble.open("wont_deploy"); });', box)
        self.assertIn("!v.back", box[box.index("const walkBtn"):box.index("const walkBtn") + 200], "putting a copy back builds nothing")

    def test_the_server_asks_only_a_finished_deploy_of_this_robot(self):
        at = self.server.index("diagnose.add_deploy(ev, job)")
        before = self.server[at - 400:at]
        self.assertIn('not job["running"]', before)
        self.assertIn('job.get("robot") == S.project.name', before)


class LessonTest(unittest.TestCase):
    def setUp(self):
        self.tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.learn = (WEB / "learn.js").read_text(encoding="utf-8")

    def test_the_problems_hover_text_links_the_lesson(self):
        line = next(x for x in self.tips.split("\n") if x.strip().startswith('"trouble.sym.wont_deploy"'))
        self.assertTrue(line.rstrip().rstrip(",").endswith('"deploy_steps"]'), line[-60:])

    def test_the_lesson_walks_the_same_steps_in_the_same_order(self):
        self.assertIn('"redeploy", "deploy_steps", "robot_code_pull"', self.learn)
        at = self.learn.index('    deploy_steps: { title: "What a deploy does, step by step"')
        body = self.learn[at:self.learn.index("    robot_code_pull: { title:", at)]
        steps = ["<b>Build.</b>", "<b>Libraries.</b>", "<b>Find the robot.</b>", "<b>Check the image.</b>", "<b>Write.</b>", "<b>Start.</b>"]
        where = [body.index(s) for s in steps]
        self.assertEqual(where, sorted(where))
        self.assertIn(diagnose.BY_ID[SID]["title"], body)
        self.assertIn(diagnose.BY_ID["no_robot_code"]["title"], body)

    def test_it_is_in_the_lessons_file_and_the_standards_map(self):
        self.assertIn('    deploy_steps: ["", "R1-5A R2-5A"],', (WEB / "teks.js").read_text(encoding="utf-8"))
        self.assertIn("deploy_steps", (HERE.parent / "lessons.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
