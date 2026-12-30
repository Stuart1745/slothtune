"""Decision 691: the last page of the walk fits a laptop's window with the look-again block on it.

Decision 686 put the checks answered "fine" against the tool at the top of the last page: two lines of
lead, then a list. Walked at 1536x740 with every check fixed on the way, the steps below it left the
card on seven problems (by up to 73 px). The checks now sit in one row beside a short lead, and more
than three fixes on the way are one line."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")
CSS = (WEB / "style.css").read_text(encoding="utf-8")
DONE_JS = JS[JS.index("  function doneHtml(c) {"):JS.index("  function paint() {")]

DONE = ("const esc = s => String(s), nearHtml = () => '';\nlet skips = {}, answers = [], fixedSet = new Set(), cameFrom = null;\n" + DONE_JS
        + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([checks, given, fixed]) => { answers = given; fixedSet = new Set(fixed || []); return doneHtml({ checks }); })));")
WARNED = {"short": "Laptop on the robot network", "suggest": "no", "suggest_by": "net"}
FOUND = {"short": "Robot answers", "auto_answer": "no"}


def plain(n):
    return [{"short": f"Check {i + 1}"} for i in range(n)]


def done(*cases):
    out = subprocess.run(["node", "-e", DONE, json.dumps(list(cases))], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class StyleTest(unittest.TestCase):
    def test_the_checks_to_look_at_again_sit_in_a_row_that_wraps(self):
        self.assertIn(".ts-relook { display: flex; flex-wrap: wrap;", CSS)
        self.assertIn(".ts-relook .ts-lost { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap;", CSS)
        # After the note's own rule: the same weight, so the later one decides how the block is laid out.
        self.assertLess(CSS.index("\n.ts-note { display: grid;"), CSS.index("\n.ts-relook { display: flex;"))

    def test_the_block_is_the_only_one_laid_out_that_way(self):
        self.assertEqual(DONE_JS.count("ts-relook"), 1)
        self.assertEqual(JS.count("ts-relook"), 1)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PageTest(unittest.TestCase):
    def test_the_lead_is_short_and_the_checks_follow_it_in_one_list(self):
        html, = done([[FOUND, WARNED], ["yes", "yes"]])
        block = html[html.index('<div class="ts-note warn ts-relook"'):html.index("What to do next, in order:")]
        self.assertIn('<b>Flagged by the tool, answered "fine":</b>', block)
        self.assertEqual(block.count("<ul"), 1)
        self.assertEqual(block.count("data-reopen="), 2)
        self.assertNotIn("Look again first", html, "the heading says it")
        self.assertIn("Not found yet: look again at what the tool had.</h2>", html)

    def test_many_fixes_are_one_line(self):
        html, = done([plain(6), ["yes"] * 6, [0, 1, 2, 3, 4, 5]])
        self.assertIn('<div class="ts-note"><b>6 fixes on the way, and the problem still happens.</b></div>', html)
        self.assertNotIn("in the steps on the left", html)

    def test_a_few_fixes_are_still_named(self):
        html, = done([plain(4), ["yes"] * 4, [1, 3]])
        # The names run on from the lead: on a line of their own, three of them made the page a line too long.
        self.assertIn('<div class="ts-note"><span><b>Fixed on the way, and the problem still happens:</b> Check 2; Check 4</span></div>', html)

    def test_no_fix_no_line(self):
        html, = done([plain(2), ["yes"] * 2])
        self.assertNotIn("on the way", html)


if __name__ == "__main__":
    unittest.main()
