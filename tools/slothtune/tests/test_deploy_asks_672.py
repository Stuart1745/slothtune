"""Decision 672: the walk of "The code won't build or deploy" follows the deploy.

A check a person had answered fine stayed answered when a later deploy stopped at exactly that step, so "Walk
through it" could land three checks further on, or on "Every usual cause checked out". And a deploy started
from one of the checks ended behind its box without the page hearing of it. The case knows when each answer was
given and the deploy says when it ended (decision 671): an answer older than the deploy that contradicts it is
asked again."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog as CL, diagnose, server, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

WEB = Path(__file__).resolve().parent.parent / "web"
SID = "wont_deploy"


class Job:
    """A deploy as the page's one job tells it."""

    def __init__(self, **view):
        self.said = dict({"state": "error", "why": "compile", "text": "The code doesn't compile: 1 error.",
                          "lines_out": ["Robot.java line 5: cannot find symbol"], "robot": "Robo", "running": False}, **view)

    def view(self):
        return dict(self.said)


def with_deploy(sid):
    """What api_diagnose does for this problem, without a robot project to read."""
    ev = diagnose.evaluate(sid)
    job = server._DEPLOY["job"]
    if job is not None and not job.view()["running"] and job.view().get("robot") == "Robo":
        diagnose.add_deploy(ev, job.view())
    return ev


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="st-672-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        proj = mock.Mock()
        proj.name = "Robo"
        for p in (mock.patch.object(CL, "CASES", os.path.join(self.dir, "data", "trouble_cases.jsonl")),
                  mock.patch.object(server, "_keeps_cases", lambda: True), mock.patch.object(server.S, "project", proj),
                  mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "case", None),
                  mock.patch.object(server.S, "case_left", None), mock.patch.object(server.S, "case_since", None),
                  mock.patch.object(server.S, "flags", []), mock.patch.object(server, "api_diagnose", with_deploy),
                  mock.patch.dict(server._DEPLOY, {"job": None})):
            p.start()
            self.addCleanup(p.stop)

    def call(self, **body):
        return server.api_trouble_case(body)

    def answered(self, *yes, sid=SID):
        self.call(action="open", symptom=sid)
        for i in yes:
            self.assertTrue(self.call(action="answer", check=i, a="yes")["ok"])

    def deploy(self, **view):
        server._DEPLOY["job"] = Job(**view)

    def test_a_deploy_that_stops_at_a_step_called_fine_asks_it_again(self):
        self.answered(0, 1, 2)
        self.deploy(ended=time.time() + 60)
        r = self.call(action="recheck", symptom=SID)
        self.assertEqual(r["asked_again"], [0])
        self.assertEqual([x and x["a"] for x in r["restored"][:3]], [None, "yes", "yes"], "only the step it stopped at")
        last = r["case"]["entries"][-1]
        self.assertEqual((last["kind"], last["check"], last.get("a"), last["why"], last["short"]),
                         ("answer", 0, None, "deploy", "Code compiles"))
        self.assertEqual((r["ev"]["checks"][0]["suggest"], r["ev"]["checks"][0]["suggest_by"]), ("no", "deploy"))
        self.assertIn("doesn't compile", r["ev"]["checks"][0]["evidence"][0], "the check carries the deploy's own words")
        self.assertNotIn("asked_again", self.call(action="recheck", symptom=SID), "once")

    def test_opening_the_problem_again_does_the_same(self):
        self.answered(0)
        self.call(action="leave")
        self.deploy(ended=time.time() + 60)
        r = self.call(action="open", symptom=SID)
        self.assertTrue(r["resumed"])
        self.assertEqual(r["asked_again"], [0])
        self.assertIsNone(r["restored"][0])

    def test_an_answer_given_after_the_deploy_stays(self):
        """The code may have been fixed since: the deploy's words are a suggestion, and the person has answered them."""
        self.deploy(ended=time.time() - 60)
        self.answered(0)
        r = self.call(action="recheck", symptom=SID)
        self.assertNotIn("asked_again", r)
        self.assertEqual(r["restored"][0]["a"], "yes")

    def test_it_is_the_step_the_deploy_stopped_at(self):
        at = [k["short"] for k in diagnose.BY_ID[SID]["checks"]].index("Laptop reaches the robot")
        self.answered(*range(at + 2))
        self.deploy(why="no_robot", text="The robot wasn't found.", lines_out=[], ended=time.time() + 60)
        r = self.call(action="recheck", symptom=SID)
        self.assertEqual(r["asked_again"], [at])
        self.assertEqual([x and x["a"] for x in r["restored"][:at + 2]], ["yes"] * at + [None, "yes"])

    def test_what_it_does_not_contradict_is_left(self):
        late = time.time() + 60
        for view in ({"state": "done", "why": None, "text": "Deployed.", "ended": late}, {"ended": late, "running": True},
                     {}, {"ended": late, "robot": "another robot"}, {"ended": late, "back": "20261229-1700"},
                     {"ended": late, "why": "other", "text": "The deploy failed. What Gradle said:"}):
            with self.subTest(view=view):
                server.S.case = None
                self.answered(0, 1)
                self.deploy(**view)
                r = self.call(action="recheck", symptom=SID)
                self.assertNotIn("asked_again", r)
                self.assertEqual([x["a"] for x in r["restored"][:2]], ["yes", "yes"])

    def test_a_no_is_not_asked_again(self):
        self.call(action="open", symptom=SID)
        self.call(action="answer", check=0, a="no")
        self.deploy(ended=time.time() + 60)
        r = self.call(action="recheck", symptom=SID)
        self.assertNotIn("asked_again", r)
        self.assertEqual(r["restored"][0]["a"], "no")

    def test_another_problem_is_never_touched(self):
        self.answered(0, sid="nothing_moves")
        self.deploy(ended=time.time() + 60)
        r = self.call(action="recheck", symptom="nothing_moves")
        self.assertNotIn("asked_again", r)
        self.assertEqual(r["restored"][0]["a"], "yes")


class WiredTest(unittest.TestCase):
    @needs_robots
    def test_through_the_real_problem_page(self):
        tmp = tempfile.mkdtemp(prefix="st-672-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        dst = os.path.join(tmp, "Robo")
        shutil.copytree(os.path.join(ROBOTS, "Peashooter", "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
        for p in (mock.patch.object(CL, "CASES", os.path.join(tmp, "data", "trouble_cases.jsonl")),
                  mock.patch.object(server, "_keeps_cases", lambda: True), mock.patch.object(server.S, "project", yagslcfg.Project(dst)),
                  mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "case", None),
                  mock.patch.object(server.S, "case_left", None), mock.patch.object(server.S, "case_since", None),
                  mock.patch.object(server.S, "flags", []), mock.patch.object(server.S, "netcheck_last", None),
                  mock.patch.object(server.runs, "list_runs", lambda *a, **k: []), mock.patch.dict(server._DEPLOY, {"job": None})):
            p.start()
            self.addCleanup(p.stop)
        server.api_trouble_case({"action": "open", "symptom": SID})
        server.api_trouble_case({"action": "answer", "check": 0, "a": "yes"})
        server._DEPLOY["job"] = Job(robot=server.S.project.name, ended=time.time() + 60)
        r = server.api_trouble_case({"action": "recheck", "symptom": SID})
        self.assertEqual(r["asked_again"], [0])


def page(body):
    """The two functions of the walk that this touches, run in Node on a page's state."""
    js = (WEB / "trouble.js").read_text(encoding="utf-8")
    walk = js[js.index("  function walkFromCase(c) {"):js.index("  // Decision 465: what the robot is doing")]
    asks = js[js.index("  function saysAgain(k) {"):js.index("  // Decision 468: back on this tab")]
    head = ("const toasts = []; const App = { toast: t => toasts.push(t) };\n"
            "let again = -1, goneAsk = -1, fixedSet = new Set(), tries = {}, skips = {}, answers = [], overs = new Set();\n")
    out = subprocess.run(["node", "-e", head + walk + asks + body], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


FIXED_THEN = [{"kind": "answer", "check": 0, "a": "no"}, {"kind": "answer", "check": 0, "why": "fixed", "after": True},
              {"kind": "answer", "check": 0, "a": "yes"}, {"kind": "note", "text": "the fix held, the problem didn't go"}]
CHECKS = [{"short": "Code compiles", "suggest": "no", "suggest_by": "deploy"}, {"short": "Libraries on this laptop"},
          {"short": "Laptop reaches the robot", "suggest": "no", "suggest_by": "live"}]
ASKS = ("answers = %s; fixedSet = new Set([0]); skips = { 0: 1 }; again = 0; goneAsk = 0;\n"
        "deployAsks(%s, { checks: %s });\n"
        "console.log(JSON.stringify({ answers, fixed: [...fixedSet], skips, again, goneAsk, toasts }));")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PageTest(unittest.TestCase):
    def walked(self, entries):
        return page(f"walkFromCase({json.dumps({'status': 'open', 'entries': entries})});\n"
                    "console.log(JSON.stringify({ fixed: [...fixedSet], again, goneAsk }));")

    def test_a_check_asked_again_by_a_deploy_is_no_longer_marked_fixed(self):
        self.assertEqual(self.walked(FIXED_THEN), {"fixed": [0], "again": -1, "goneAsk": -1})
        self.assertEqual(self.walked(FIXED_THEN + [{"kind": "answer", "check": 0, "why": "deploy"}]), {"fixed": [], "again": -1, "goneAsk": -1})

    def asks(self, answers, reply, checks=CHECKS):
        return page(ASKS % (json.dumps(answers), json.dumps(reply), json.dumps(checks)))

    def test_the_page_follows_the_case(self):
        got = self.asks(["yes", "yes", None], {"case": {"id": "c"}, "restored": [None, {"a": "yes", "by": "you"}, None]})
        self.assertEqual(got["answers"], [None, "yes", None])
        self.assertEqual((got["fixed"], got["skips"], got["again"], got["goneAsk"]), ([], {}, -1, -1))
        self.assertEqual(got["toasts"], ['The last deploy stopped at "Code compiles", which was answered fine before: it is asked again.'])

    def test_an_answer_the_case_still_holds_stays(self):
        got = self.asks(["yes", "yes", None], {"case": {"id": "c"}, "restored": [{"a": "yes", "by": "you"}, {"a": "yes", "by": "you"}, None]})
        self.assertEqual((got["answers"], got["toasts"], got["again"]), (["yes", "yes", None], [], 0))

    def test_with_no_case_kept_nothing_says_when_so_nothing_is_asked_again(self):
        got = self.asks(["yes", "yes", None], {"case": None, "restored": []})
        self.assertEqual((got["answers"], got["toasts"]), (["yes", "yes", None], []))

    def test_only_what_a_deploy_said(self):
        got = self.asks(["yes", "yes", "yes"], {"case": {"id": "c"}, "restored": [{"a": "yes", "by": "you"}, None, None]})
        self.assertEqual((got["answers"], got["toasts"]), (["yes", "yes", "yes"], []), "the robot's own word on a check is another rule's")


BOX = r"""
const esc = s => String(s);
const els = {}, went = [];
const $ = sel => {
  if (sel === "#dp-body" || sel === "#dp-said") return els[sel] = els[sel] || { innerHTML: "", textContent: "" };
  return (els["#dp-body"] || { innerHTML: "" }).innerHTML.includes(`id="${sel.slice(1)}"`) ? (els[sel] = els[sel] || {}) : null;
};
const $$ = () => [];
const document = { addEventListener() {} };
const REPLIES = JSON.parse(process.argv[1]);
let n = 0;
const App = { api: async () => REPLIES[Math.min(n++, REPLIES.length - 1)], modal: (html, made) => made({ isConnected: true }), closeModal() {},
  toast() {}, connected: () => false, emit: (what, job) => went.push(what + " " + job.state) };
"""
BOX_AFTER = r"""
(async () => {
  await App.deploy();
  await new Promise(done => setTimeout(done, 60));
  console.log(JSON.stringify(went));
  process.exit(0);
})();
"""


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class BoxTest(unittest.TestCase):
    def ends(self, **job):
        reply = lambda j: {"ok": True, "robot": "Robo", "team": 1745, "job": j, "kept": [], "unsaved": None, "changes": [],   # noqa: E731
                           "blocked": None, "wrong": [], "bad": False, "reconnects": False}
        going = {"state": "building", "running": True, "robot": "Robo", "stage": "Building the code", "log": []}
        js = (WEB / "deploy.js").read_text(encoding="utf-8")
        out = subprocess.run(["node", "-e", BOX + js + BOX_AFTER, json.dumps([reply(going), reply(dict({"running": False, "robot": "Robo", "log": []}, **job))])],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        if out.returncode:
            raise AssertionError(out.stderr)
        return json.loads(out.stdout)

    def test_a_deploy_that_ends_is_told_to_the_page(self):
        self.assertEqual(self.ends(state="error", why="compile", text="The code doesn't compile.", lines_out=[]), ["deployed error"])
        self.assertEqual(self.ends(state="done", text="Deployed."), ["deployed done"])

    def test_one_that_stops_to_ask_has_not_ended(self):
        self.assertEqual(self.ends(state="asks", why="differs", text="The robot has 2 settings.", rows=[], token="t"), [])


class WiringTest(unittest.TestCase):
    def setUp(self):
        self.js = (WEB / "trouble.js").read_text(encoding="utf-8")

    def test_the_walk_of_a_deploy_asks_for_the_evidence_again_when_one_ends(self):
        self.assertIn('App.on("deployed", () => { if (trShown && current && current.id === "wont_deploy" && !opening) refreshEvidence(); });', self.js)

    def test_both_ways_the_evidence_is_asked_again_follow_the_case(self):
        for name, until in (("recheck", "refreshEvidence"), ("refreshEvidence", "openRun")):
            body = self.js[self.js.index(f"async function {name}("):self.js.index(f"async function {until}(")]
            self.assertIn("deployAsks(r, fresh);", body, name)

    def test_opening_it_says_why_the_walk_went_back(self):
        body = self.js[self.js.index("async function openNow("):self.js.index("// ---------------------------------------------------------------- the case file")]
        self.assertIn("const asked = r.asked_again || [];", body)
        self.assertIn("seen = !pickup && (same || back || !!log || worked || asked.length > 0);", body, "a case whose only answer was asked again still opens on its check")
        self.assertIn("pickup = !same && !back && !log && !asked.length && worked && r.picked_up", body, "and is not asked whether to carry on (decision 676)")
        self.assertIn("if (asked.length) saysAgain(current.checks[asked[0]]);", body)

    def test_what_we_tried_says_it(self):
        self.assertIn('e.why === "deploy" ? ": a deploy since then stopped at this step"', self.js)


if __name__ == "__main__":
    unittest.main()
