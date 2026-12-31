"""Decision 761: a fix that ends in a deploy, tested again on code that never restarted, says so.

Most fixes that change the code end in "Deploy the code.", and the walk takes "I did the fix" at its word.
A fix done without the deploy was then tested on the robot as it was: the check failed again, or the tool
read the corrected file, called it fine, and the robot was tried and the problem was still there, so the
walk went on to the next check with the real cause marked as fixed.

The robot code picks a new number every time it starts, and a deploy restarts it. A No written in a case
(a person's or the tool's) now carries that number. On the Test again page, and on the page that says to
try the robot, a fix with a deploy step of its own gets a note while the number is still the same: no
deploy has reached the robot, with the button that deploys. The note comes and goes with the robot's state
without the page being redrawn. With no robot connected at either moment, or a robot without the library,
nothing is known and nothing is said."""

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog as CL, contract as C, diagnose as D, server

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")

# The page's rules, as the page writes them.
MUST = re.compile(r"^(?:then )?(?:re)?deploy\b(?!.*\bif\b)", re.I)
STEP = re.compile(r"^(?:then )?(?:re)?deploy\b|^if [^,]*, (?:.*\band )?(?:re)?deploy\b", re.I)


def must(sid, c):
    return sid != "wont_deploy" and any(MUST.search(x) for x in D.sentences(c["fix"]))


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


class WhichFixes(unittest.TestCase):
    def test_the_page_and_this_test_read_a_step_the_same_way(self):
        self.assertIn("const MUST_DEPLOY = /^(?:then )?(?:re)?deploy\\b(?!.*\\bif\\b)/i;", JS)
        self.assertIn('const mustDeploy = (c, k) => c.id !== "wont_deploy" && sentences(k.fix).some(x => MUST_DEPLOY.test(x));', JS)

    def test_how_many_can_get_the_note(self):
        got = [(s["id"], c["short"]) for s in D.SYMPTOMS for c in s["checks"] if must(s["id"], c)]
        self.assertEqual(len(got), 82)
        self.assertEqual(len({sid for sid, _ in got}), 37)

    def test_a_deploy_that_depends_on_something_is_not_one(self):
        for step in ("Deploy the code if you changed it.", "If files changed since the last deploy, deploy them.",
                     "If it counts down, flip inverted.drive in that file and deploy.", "Tighten the set screw."):
            self.assertIsNone(MUST.search(step), step)
        for step in ("Deploy the code.", "Deploy the code after each step.", "Redeploy.", "Then deploy the code."):
            self.assertIsNotNone(MUST.search(step), step)

    def test_each_of_them_has_the_fix_steps_deploy_button_too(self):
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                if must(s["id"], c):
                    self.assertTrue(any(STEP.search(x) for x in D.sentences(c["fix"])), (s["id"], c["short"]))


class Link:
    """A robot link as far as the number goes."""

    def __init__(self, boot, on=True):
        self.boot, self.on = boot, on

    def is_connected(self):
        return self.on

    def get(self, _kind, topic):
        return self.boot if topic == C.BOOT_ID else 0


class TheNumber(unittest.TestCase):
    def at(self, link):
        with mock.patch.object(server.S, "link", link):
            return server._boot_now()

    def test_it_is_the_robot_codes_while_connected(self):
        self.assertEqual(self.at(Link(77)), 77)

    def test_nothing_without_a_robot_or_without_the_library(self):
        self.assertIsNone(self.at(None))
        self.assertIsNone(self.at(Link(77, on=False)), "the number of a robot that went is not today's")
        self.assertIsNone(self.at(Link(0)), "a robot without the library publishes none")

    def test_a_link_that_fails_costs_nothing(self):
        bad = mock.Mock()
        bad.is_connected.side_effect = OSError("gone")
        self.assertIsNone(self.at(bad))


class Record(unittest.TestCase):
    """The case endpoint against a made-up robot and a case file in a temp folder."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="samecode-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        proj = mock.Mock()
        proj.name = "Robo"
        self.ev = D.evaluate("wheel_backwards")
        self.boot = 77
        for p in (mock.patch.object(CL, "CASES", os.path.join(self.dir, "data", "cases.jsonl")),
                  mock.patch.object(server, "_keeps_cases", lambda: True), mock.patch.object(server.S, "project", proj),
                  mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "case", None),
                  mock.patch.object(server.S, "case_left", None), mock.patch.object(server.S, "flags", []),
                  mock.patch.object(server, "_boot_now", lambda: self.boot),
                  mock.patch.object(server, "api_diagnose", lambda sid: dict(copy.deepcopy(self.ev), id=sid))):
            p.start()
            self.addCleanup(p.stop)
        self.cid = self.do("open", symptom="wheel_backwards")["case"]["id"]

    def do(self, action, **body):
        return server.api_trouble_case(dict(body, action=action))

    def answers(self):
        return [e for e in CL.case(self.cid)["entries"] if e["kind"] == "answer"]

    def test_a_persons_no_carries_it(self):
        r = self.do("answer", check=1, a="no")
        self.assertTrue(r["ok"])
        self.assertEqual(self.answers()[-1].get("boot"), 77)
        self.assertEqual(r["case"]["entries"][-1].get("boot"), 77, "and the page is sent it")

    def test_a_yes_and_i_did_the_fix_do_not(self):
        self.do("answer", check=0, a="yes")
        self.do("answer", check=1, a="no")
        self.do("answer", check=1, after=True, why="fixed")
        yes, no, fixed = self.answers()[-3:]
        self.assertNotIn("boot", yes)
        self.assertIn("boot", no)
        self.assertEqual((fixed.get("why"), "boot" in fixed), ("fixed", False))

    def test_with_no_number_the_entry_has_none(self):
        self.boot = None
        self.do("answer", check=1, a="no")
        self.assertNotIn("boot", self.answers()[-1])

    def test_the_tools_own_no_carries_it(self):
        ev = copy.deepcopy(self.ev)
        ev["checks"][2]["auto_answer"] = "no"
        self.assertEqual(server._case_tool_answers(CL.case(self.cid), ev), 1)
        e = self.answers()[-1]
        self.assertEqual((e["check"], e["a"], e["by"], e.get("boot")), (2, "no", "tool", 77))

    def test_a_new_no_after_a_restart_carries_the_new_one(self):
        self.do("answer", check=1, a="no")
        self.do("answer", check=1, after=True, why="fixed")
        self.boot = 78
        self.do("answer", check=1, a="no")
        self.assertEqual([e.get("boot") for e in self.answers() if e.get("a") == "no"], [77, 78])


PAGE = ("const esc = s => String(s);\nlet caseNow = null;\nconst App = { state: {} };\n"
        + cut("  function sentences(text) {", "  // How to check: what to do first")
        + cut("  const MUST_DEPLOY = ", "  // A check whose drawing shows a status light")
        + """console.log(JSON.stringify(JSON.parse(process.argv[1]).map(x => {
  caseNow = { entries: x.entries };
  App.state = x.state;
  return { same: sameCode(x.i), html: sameHtml({ id: x.id || "wheel_backwards" }, { fix: x.fix }, x.i, x.then || "then test again.") };
})));""")

ON5 = {"connected": True, "robot": {"boot_id": 5}}
ON6 = {"connected": True, "robot": {"boot_id": 6}}
NO5 = {"kind": "answer", "check": 1, "a": "no", "by": "you", "boot": 5}
FIXED = {"kind": "answer", "check": 1, "after": True, "why": "fixed"}
FIX = "Set inverted.drive in that module's file to match the rest. Deploy the code."


def page(cases):
    out = subprocess.run(["node", "-e", PAGE, json.dumps([dict({"i": 1, "fix": FIX}, **x) for x in cases])],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-600:]
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ThePage(unittest.TestCase):
    def test_the_same_number_shows_the_note_with_the_deploy_button(self):
        got, = page([{"state": ON5, "entries": [NO5, FIXED]}])
        self.assertTrue(got["same"])
        self.assertIn('<div class="ts-note warn" id="ts-same" data-same="1" data-tip="trouble.same-code" data-quiet>', got["html"])
        self.assertIn('<span><b>No deploy has reached the robot since you answered No here.</b> Deploy, then test again.</span>'
                      '<button class="btn small" data-deploy data-tip="util.code-deploy" data-quiet>Deploy\u2026</button></div>', got["html"])

    def test_a_new_number_keeps_it_on_the_page_hidden(self):
        got, = page([{"state": ON6, "entries": [NO5, FIXED]}])
        self.assertFalse(got["same"])
        self.assertIn('data-quiet hidden>', got["html"], "there for the state to turn on, and not shown")

    def test_a_robot_that_went_is_not_the_same_code(self):
        got, = page([{"state": {"connected": False, "robot": {"boot_id": 5}}, "entries": [NO5, FIXED]}])
        self.assertFalse(got["same"])
        self.assertIn(" hidden>", got["html"])

    def test_the_tools_no_is_named_as_the_tools(self):
        got, = page([{"state": ON5, "entries": [dict(NO5, by="tool"), FIXED], "then": "then try the robot."}])
        self.assertIn("<b>No deploy has reached the robot since the tool found this.</b> Deploy, then try the robot.</span>", got["html"])

    def test_nothing_where_nothing_is_known_or_the_fix_does_not_deploy(self):
        no_number = {k: v for k, v in NO5.items() if k != "boot"}
        got = page([{"state": ON5, "entries": [no_number, FIXED]},                       # no robot when the No was given
                    {"state": ON5, "entries": []},                                       # no case kept
                    {"state": ON5, "entries": [dict(NO5, check=2)]},                     # another check's No
                    {"state": ON5, "entries": [NO5], "fix": "Tighten the set screw."},
                    {"state": ON5, "entries": [NO5], "fix": "Add a deadband in the code. Deploy the code if you changed it."},
                    {"state": ON5, "entries": [NO5], "id": "wont_deploy", "fix": "Deploy again."}])
        self.assertEqual([x["html"] for x in got], [""] * 6)
        self.assertEqual([x["same"] for x in got], [False, False, False, True, True, True], "the number alone is not the rule")

    def test_the_newest_no_is_the_one_that_counts(self):
        entries = [NO5, FIXED, dict(NO5, boot=6), FIXED]
        got = page([{"state": ON6, "entries": entries}, {"state": ON5, "entries": entries}])
        self.assertEqual([x["same"] for x in got], [True, False])


class Wiring(unittest.TestCase):
    def test_test_again_and_try_the_robot_hold_it_and_the_fix_step_does_not(self):
        node = cut("  function nodeHtml(c, i) {", '<div class="ts-node-foot">')
        gone = cut("  function goneHtml(c, i) {", "  function solvedHtml(c, i) {")
        self.assertIn('${\n        sameHtml(c, k, i, "then test again.")}` : ""}', node)
        self.assertIn('data-quiet data-same-not${mustDeploy(c, k) && sameCode(i) ? " hidden" : ""}><span><b>Something changed, so test it again.</b>', node)
        self.assertIn('${sameHtml(c, k, i, "then try the robot.")}', gone)
        self.assertEqual(JS.count('sameHtml(c, k, i, "'), 2, "those two pages only")

    def test_the_robots_state_turns_it_on_and_off_without_redrawing_the_page(self):
        hook = cut('  App.on("state", () => {', '  // Decision 672: a deploy from the page ended')
        self.assertIn('const el = trShown && current && $("#ts-same", root);', hook)
        self.assertIn("el.hidden = !same;", hook)
        self.assertIn("if (usual) usual.hidden = same;", hook)
        self.assertIn("fold();", hook)
        self.assertNotIn("paint(", hook, "a redraw would wipe a note being typed beside the question")

    def test_it_has_its_tip_and_its_place_for_the_button(self):
        self.assertIn('"trouble.same-code": [', TIPS)
        css = (WEB / "style.css").read_text(encoding="utf-8")
        self.assertIn("#ts-same { grid-template-columns: 1fr auto; align-items: center; column-gap: 10px; }", css)


if __name__ == "__main__":
    unittest.main()
