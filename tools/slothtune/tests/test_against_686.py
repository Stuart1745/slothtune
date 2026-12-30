"""Decision 686: the end of the walk names the checks answered "fine" against what the tool had.

A Yes pressed on a check where the network check had a warning, or "Not the cause here" on one the tool
found, and with every check answered the page said "Every usual cause checked out" and sent the student to
Chief Delphi. Those checks are the first to look at again, and the page now says so."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")

DONE = ("const esc = s => String(s), nearHtml = () => '';\nlet skips = {}, answers = [], fixedSet = new Set();\n"
        + JS[JS.index("  function doneHtml(c) {"):JS.index("  function paint() {")]
        + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([checks, given, put_off]) => { answers = given; skips = put_off || {}; return doneHtml({ checks }); })));")
PLAIN, FINE = {"short": "Radio lights"}, {"short": "Firewall", "suggest": "yes", "suggest_by": "net"}
WARNED = {"short": "Laptop on the robot network", "suggest": "no", "suggest_by": "net", "evidence": ["No adapter on the robot's network yet"]}
FOUND = {"short": "Robot answers", "auto_answer": "no", "evidence": ["No answer from the robot"]}
OLD = {"q": "Is the robot code deployed and running?", "suggest": "no", "suggest_by": "net", "suggest_old": "22 days ago"}
HEAD = '<h2 class="ts-q" id="ts-q" tabindex="-1">'


def done(*cases):
    out = subprocess.run(["node", "-e", DONE, json.dumps(list(cases))], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PageTest(unittest.TestCase):
    def test_with_nothing_against_the_tool_it_reads_as_before(self):
        for html in done([[PLAIN, FINE], ["yes", "yes"]], [[PLAIN], ["yes"]]):
            self.assertIn(HEAD + "Every usual cause checked out.</h2>", html)
            self.assertNotIn("trouble.against", html)
            self.assertNotIn("data-reopen", html)

    def test_a_yes_against_a_warning_is_named_first(self):
        html, = done([[PLAIN, WARNED, FINE], ["yes", "yes", "yes"]])
        self.assertIn(HEAD + "Not found yet: look again at what the tool had.</h2>", html)
        self.assertNotIn("Every usual cause checked out", html)
        self.assertIn('<b>The tool had something on this check, and the answer was "fine". Look again first:</b>', html)
        self.assertIn('<li><button class="linkbtn" data-reopen="1" data-tip="trouble.reopen" data-quiet>Laptop on the robot network</button></li>', html)
        self.assertEqual(html.count("data-reopen="), 1)
        self.assertLess(html.index("trouble.against"), html.index("What to do next, in order:"), "before Chief Delphi")

    def test_a_cause_the_tool_found_and_a_person_passed_over_is_named_too(self):
        html, = done([[FOUND, PLAIN, WARNED, OLD], ["yes", "yes", "yes", "yes"]])
        self.assertIn("The tool had something on these checks", html)
        self.assertEqual([html.index(f'data-reopen="{i}"') > 0 for i in (0, 2, 3)], [True] * 3)
        self.assertLess(html.index('data-reopen="0"'), html.index('data-reopen="2"'), "in the order they were asked")
        self.assertIn(">Is the robot code deployed and running?</button>", html, "a check with no short name is named by its question")
        self.assertNotIn('data-reopen="1"', html)

    def test_checks_a_person_could_not_tell_keep_the_heading_and_both_are_listed(self):
        html, = done([[PLAIN, WARNED], [None, "yes"], {"0": 2}])
        self.assertIn(HEAD + "Not found yet: some checks are still open.</h2>", html)
        self.assertIn("You couldn't tell on this check.", html)
        self.assertIn("trouble.against", html)
        self.assertLess(html.index("trouble.against"), html.index("You couldn't tell"), "what the tool had comes first")

    def test_one_still_answered_not_fine_is_not_listed(self):
        """It is the page's own fix step then, not the end."""
        html, = done([[WARNED, PLAIN], ["no", "yes"]])
        self.assertNotIn("trouble.against", html)


class WiringTest(unittest.TestCase):
    def test_the_links_open_the_check_again(self):
        self.assertIn('$$("[data-reopen]", root).forEach(b => b.onclick = () => reopen(+b.dataset.reopen));', JS)

    def test_the_note_has_its_tip(self):
        self.assertIn('"trouble.against": [', (WEB / "tips.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
