"""Decision 756: a fix that says to deploy has the button that opens Deploy.

Of the fixes, 84 say to deploy, and three checks had a button for it. The Guide's steps and the note after
a file is written carry "Deploy..."; the Fix step of a walk did not, so a student left the page to find it.
The Fix step's row of buttons holds it now, wherever a step of the fix is the deploy or a branch ends in it.
It opens the window every other Deploy button opens (deploy.js listens for any [data-deploy])."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose as D

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
DEPLOY_JS = (WEB / "deploy.js").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")

# The page's rule, as the page writes it.
STEP = re.compile(r"^(?:then )?(?:re)?deploy\b|^if [^,]*, (?:.*\band )?(?:re)?deploy\b", re.I)
BUTTON = '<button class="btn small" data-deploy data-tip="util.code-deploy" data-quiet>Deploy\u2026</button>'


def has_button(c):
    return (c.get("action") or {}).get("type") != "deploy" and any(STEP.search(x) for x in D.sentences(c["fix"]))


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


PAGE = ("const esc = s => String(s);\n"
        + cut("  function sentences(text) {", "  // How to check: what to do first")
        + cut("  const DEPLOY_STEP = ", "  // A check whose drawing shows a status light")
        + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(k => deployButton(k))));")


def page(checks):
    out = subprocess.run(["node", "-e", PAGE, json.dumps(checks)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-600:]
    return json.loads(out.stdout)


class WhichFixes(unittest.TestCase):
    def test_the_page_and_this_test_read_a_step_the_same_way(self):
        self.assertIn("const DEPLOY_STEP = /^(?:then )?(?:re)?deploy\\b|^if [^,]*, (?:.*\\band )?(?:re)?deploy\\b/i;", JS)

    def test_how_many_get_it(self):
        got = [(s["id"], c["short"]) for s in D.SYMPTOMS for c in s["checks"] if has_button(c)]
        self.assertEqual(len(got), 96)                          # 81 in 38 problems, until decision 757 added fifteen
        self.assertEqual(len({sid for sid, _ in got}), 39)

    def test_every_fix_that_says_to_deploy_has_a_way_to_from_the_page(self):
        left = [(s["id"], c["short"]) for s in D.SYMPTOMS for c in s["checks"]
                if re.search(r"\b(?:re)?deploy\b", c["fix"], re.I) and not has_button(c)
                and (c.get("action") or {}).get("type") != "deploy"]
        # The folder VS Code has open is the one to deploy from there: the tool's copy may be another.
        self.assertEqual(left, [("wont_deploy", "New code is what runs")])

    def test_a_fix_that_only_names_a_deploy_gets_none(self):
        c = D._named("no_robot_code", "Controllers answer at startup")
        self.assertIn("not by deploying again", c["fix"])      # the fix there is a restart: a deploy is the wrong move
        self.assertFalse(has_button(c))


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ThePage(unittest.TestCase):
    def test_the_button_is_the_one_every_other_deploy_step_has(self):
        got = page([{"fix": "Fix that. Deploy the code."}, {"fix": "Redeploy. Then repeat the hand check."},
                    {"fix": "If files changed since the last deploy, deploy them. If none did, restart the robot code."},
                    {"fix": "If it counts down, flip inverted.drive in that file and deploy."},
                    {"fix": "Add a deadband in the code, or swap in a new controller. Deploy the code if you changed it."}])
        self.assertEqual(got, [BUTTON] * 5)

    def test_no_button_where_the_fix_does_not_deploy_or_the_check_has_open_deploy(self):
        got = page([{"fix": "Tighten the set screw."}, {"fix": "Then restart the robot code from the Driver Station, not by deploying again."},
                    {"fix": "If the deploy fails, that is its own problem: open The code won't build or deploy."},
                    {"fix": "Robot Code green and the change isn't there: save every file, and deploy from that one."},
                    {"fix": "Deploy again.", "action": {"type": "deploy"}}])
        self.assertEqual(got, [""] * 5)

    def test_the_page_agrees_with_this_test_on_every_check(self):
        checks = [c for s in D.SYMPTOMS for c in s["checks"]]
        for at in range(0, len(checks), 60):      # a command line holds only so much
            some = checks[at:at + 60]
            got = page([{"fix": c["fix"], "action": c.get("action")} for c in some])
            self.assertEqual([bool(x) for x in got], [has_button(c) for c in some])


class Wiring(unittest.TestCase):
    def test_it_sits_in_the_fix_steps_row_and_nowhere_else(self):
        node = cut("  function nodeHtml(c, i) {", '<div class="ts-node-foot">')
        self.assertIn("const dep = deployButton(k);", node)
        self.assertEqual(JS.count("deployButton(k)"), 1, "the Fix step only: not the question, not the end page")
        self.assertIn("${flipsHtml(k, i)}${goFix}`", node)

    def test_any_deploy_button_opens_the_same_window(self):
        self.assertIn('document.addEventListener("click", e => { if (e.target.closest("[data-deploy]")) App.deploy(); });', DEPLOY_JS)
        self.assertIn('"util.code-deploy": [', TIPS)


if __name__ == "__main__":
    unittest.main()
