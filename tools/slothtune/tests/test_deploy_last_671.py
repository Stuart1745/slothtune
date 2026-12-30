"""Decision 671: the Deploy box, opened again after a deploy that failed, says how the last one ended.

A deploy that failed showed what stopped it, and the button to the walk for it (decision 666), only while the
box stayed open. Closed and opened again, the box showed its first page as if nothing had happened: a student
who closed it to go and look at the code came back to no error and no walk. The server kept both all along."""

import json
import shutil
import subprocess
import threading
import time
import unittest
from pathlib import Path

from slothtune import deploying

WEB = Path(__file__).resolve().parent.parent / "web"
ROBOT = "Two words"


class Project:
    name, path = ROBOT, "nowhere"


def run(look, **kw):
    job, heard = deploying.Job(), []
    assert job.start(Project(), 1745, lambda offline: None, look=look, done=lambda ok, v: heard.append(v), **kw)
    job.thread.join(30)
    return job, heard


def fails(project, team, say):
    raise OSError("no such folder")


class JobTest(unittest.TestCase):
    def test_one_that_fails_says_when(self):
        before = time.time()
        job, heard = run(fails)
        v = job.view()
        self.assertEqual((v["state"], v["why"], v["robot"]), ("error", "other", ROBOT))
        self.assertTrue(before <= v["ended"] <= time.time(), v["ended"])
        self.assertEqual(heard[0]["ended"], v["ended"], "whoever hears it end is told the same")

    def test_one_held_back_says_when_too(self):
        job, _ = run(lambda project, team, say: {"go": True, "why": "same", "rows": [], "kept": None},
                     blocked=lambda: "The robot is enabled.")
        v = job.view()
        self.assertEqual((v["state"], v["text"]), ("error", "The robot is enabled."))
        self.assertIn("ended", v)

    def test_a_question_is_not_an_ending(self):
        job, _ = run(lambda project, team, say: {"go": False, "why": "differs", "rows": [], "kept": None})
        v = job.view()
        self.assertEqual(v["state"], "asks")
        self.assertNotIn("ended", v)

    def test_the_next_one_forgets_the_last(self):
        job, _ = run(fails)
        self.assertIn("ended", job.view())
        hold = threading.Event()

        def look(project, team, say):
            hold.wait(20)
            return {"go": False, "why": "differs", "rows": [], "kept": None}
        self.assertTrue(job.start(Project(), 1745, lambda offline: None, look=look))
        try:
            v = job.view()
            self.assertTrue(v["running"])
            self.assertNotIn("ended", v)
        finally:
            hold.set()
            job.thread.join(30)


FAKES = r"""
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const els = {}, went = [];
const $ = sel => {
  if (sel === "#dp-body" || sel === "#dp-said") return els[sel] = els[sel] || { innerHTML: "", textContent: "" };
  return (els["#dp-body"] || { innerHTML: "" }).innerHTML.includes(`id="${sel.slice(1)}"`) ? (els[sel] = els[sel] || {}) : null;
};
const $$ = () => [];
const document = { addEventListener() {} };
const Trouble = { open: id => went.push("problem " + id) };
const REPLY = JSON.parse(process.argv[1]);
const App = { api: async () => REPLY, modal: (html, made) => made({ isConnected: true }), closeModal: () => went.push("closed"),
  show: tab => went.push("tab " + tab), toast() {}, connected: () => false };
"""
AFTER = r"""
(async () => {
  await App.deploy();
  const html = els["#dp-body"].innerHTML;
  if (els["#dp-walk"]) els["#dp-walk"].onclick();
  console.log(JSON.stringify({ html, went }));
  process.exit(0);      // one still running keeps asking the server how it goes
})();
"""


def opened(job, robot=ROBOT):
    """The Deploy box as it opens when the server says ``job`` is the last deploy: its HTML, and where Walk went."""
    reply = {"ok": True, "robot": robot, "team": 1745, "job": dict({"running": False, "log": []}, **job), "kept": [], "unsaved": None,
             "changes": [], "blocked": None, "wrong": [], "bad": False, "reconnects": False}
    js = (WEB / "deploy.js").read_text(encoding="utf-8")
    out = subprocess.run(["node", "-e", FAKES + js + AFTER, json.dumps(reply)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


COMPILE = {"state": "error", "why": "compile", "robot": ROBOT, "text": "The code doesn't compile: 1 error. Nothing on the robot changed.",
           "lines_out": ["Robot.java line 12: ';' expected"], "log": ["> Task :compileJava FAILED"], "ended": 1798581120.0}


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class BoxTest(unittest.TestCase):
    def test_it_opens_on_how_the_last_one_ended(self):
        got = opened(COMPILE)
        html = got["html"]
        self.assertIn('id="dp-last"', html)
        self.assertRegex(html, r"<b>The last deploy from this page stopped at \d{1,2}[:.]\d\d[^<]*\.</b>")
        self.assertIn("The code doesn't compile: 1 error.", html)
        self.assertIn("Robot.java line 12: ';' expected", html)
        self.assertIn("What the build says", html)
        self.assertIn("&gt; Task :compileJava FAILED", html)
        self.assertLess(html.index('id="dp-last"'), html.index('id="dp-go"'), "and Deploy is still there, under it")

    def test_its_walk_button_opens_the_problem(self):
        got = opened(COMPILE)
        self.assertIn('id="dp-walk" data-tip="deploy.walk"', got["html"])
        self.assertEqual(got["went"], ["closed", "tab trouble", "problem wont_deploy"])

    def test_an_ending_with_no_walk_has_no_button(self):
        got = opened({"state": "error", "robot": ROBOT, "text": "The robot is enabled.", "lines_out": [], "ended": 1798581120.0})
        self.assertIn('id="dp-last"', got["html"])
        self.assertIn("The robot is enabled.", got["html"])
        self.assertNotIn('id="dp-walk"', got["html"])
        self.assertNotIn("What the build says", got["html"], "nothing was built")

    def test_a_copy_put_back_that_failed_is_named_as_that(self):
        got = opened(dict(COMPILE, back="20261229-1700", why="no_robot", text="The robot couldn't be read.", lines_out=[]))
        self.assertIn("<b>Putting an earlier one back stopped at ", got["html"])
        self.assertNotIn('id="dp-walk"', got["html"], "putting a copy back builds nothing")

    def test_one_with_no_time_still_reads_as_a_sentence(self):
        html = opened({k: v for k, v in COMPILE.items() if k != "ended"})["html"]
        self.assertIn("<b>The last deploy from this page stopped.</b>", html)

    def test_only_a_failure_of_this_robot_that_is_over(self):
        for job in ({"state": "idle"}, dict(COMPILE, state="done", text="Deployed."), dict(COMPILE, state="stopped", text="Stopped."),
                    dict(COMPILE, robot="another robot")):
            with self.subTest(job=job.get("state"), robot=job.get("robot")):
                html = opened(job)["html"]
                self.assertNotIn('id="dp-last"', html)
                self.assertIn('id="dp-go"', html)

    def test_one_still_running_shows_itself(self):
        html = opened(dict(COMPILE, state="building", running=True, stage="Building the code"))["html"]
        self.assertNotIn('id="dp-last"', html)
        self.assertIn("Building the code", html)

    def test_what_the_build_said_is_text_not_markup(self):
        html = opened(dict(COMPILE, text="<img src=x onerror=1>", lines_out=["<b>bold</b>"]))["html"]
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img src=x onerror=1&gt;", html)
        self.assertIn("&lt;b&gt;bold&lt;/b&gt;", html)


if __name__ == "__main__":
    unittest.main()
