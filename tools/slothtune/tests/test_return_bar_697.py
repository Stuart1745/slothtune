"""Decision 697: the way back to the step, on every other tab while a problem is being walked through.

A check's button opens another tab: a tuner, a Guide step, the Joysticks tab. Nothing there said which check
had sent the person, or how to get back to it. A row under the tabs keeps the thread: the problem, the step
and what it asks, and one press back to that step. It is a row of the bar, as a settings file that can't be
read is, so the page under it keeps its height right."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
HTML = (WEB / "index.html").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8").replace("\r\n", "\n")
BAR = JS[JS.index("  const STEP_WORD = {"):JS.index('  $("#tr-return-b").onclick')]
PAINT = JS[JS.index("  function paint() {"):JS.index("    // Its picture: the robot itself for a hand test")]

RUN = ("""const els = { "#tr-return": { hidden: true }, "#tr-return-t": { innerHTML: "", dataset: {} }, "#tr-return-b": { textContent: "" } };
const $ = s => els[s];
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
let current = null, stepNow = null, trShown = false;
""" + BAR + """
const out = [];
for (const [cur, step, shown] of JSON.parse(process.argv[1])) {
  current = cur; stepNow = step; trShown = shown; returnBar();
  out.push({ hidden: els["#tr-return"].hidden, html: els["#tr-return-t"].innerHTML, tip: els["#tr-return-t"].dataset.tipText, button: els["#tr-return-b"].textContent });
}
console.log(JSON.stringify(out));""")

PROBLEM = {"title": "A wheel <points> the wrong way", "checks": [
    {"q": "Is it plugged in?", "fix": "Push the plug in until it clicks."},
    {"q": "Does it turn by hand?", "fix": "Free the wheel. Then turn it again."},
    {"q": "Is the offset saved?", "fix": "Save the offset."}]}


def bar(cases):
    out = subprocess.run(["node", "-e", RUN, json.dumps(cases)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class WhatTheRowSays(unittest.TestCase):
    def test_no_problem_or_the_first_page_or_troubleshoot_itself_shows_no_row(self):
        none, first, here = bar([[None, ["test", 0], False], [PROBLEM, None, False], [PROBLEM, ["test", 0], True]])
        self.assertTrue(none["hidden"])
        self.assertTrue(first["hidden"])
        self.assertTrue(here["hidden"])

    def test_a_test_step_names_the_problem_the_check_and_its_question(self):
        (r,) = bar([[PROBLEM, ["test", 1], False]])
        self.assertFalse(r["hidden"])
        self.assertEqual(r["html"], "<b>Troubleshooting:</b> A wheel &lt;points> the wrong way \u00b7 Check 2 of 3 \u00b7 Test: Does it turn by hand?")
        self.assertEqual(r["tip"], "A wheel <points> the wrong way. Check 2 of 3 \u00b7 Test: Does it turn by hand?")
        self.assertEqual(r["button"], "Back to the check")

    def test_a_test_again_says_so(self):
        (r,) = bar([[PROBLEM, ["again", 0], False]])
        self.assertIn("Check 1 of 3 \u00b7 Test again: Is it plugged in?", r["html"])
        self.assertEqual(r["button"], "Back to the check")

    def test_a_fix_step_says_the_fix_and_leads_back_to_it(self):
        (r,) = bar([[PROBLEM, ["fix", 1], False]])
        self.assertIn("Check 2 of 3 \u00b7 Fix: Free the wheel. Then turn it again.", r["html"])
        self.assertEqual(r["button"], "Back to the fix")

    def test_trying_the_robot_and_the_last_page(self):
        gone, end = bar([[PROBLEM, ["gone", 2], False], [PROBLEM, ["end", -1], False]])
        self.assertIn("Now try the robot: is the problem gone?", gone["html"])
        self.assertEqual(gone["button"], "Back to answer")
        self.assertIn("Not found yet: what to do next is on its last page.", end["html"])
        self.assertEqual(end["button"], "Back to the problem")

    def test_a_row_shown_is_hidden_again_back_on_troubleshoot(self):
        shown, back = bar([[PROBLEM, ["test", 0], False], [PROBLEM, ["test", 0], True]])
        self.assertFalse(shown["hidden"])
        self.assertTrue(back["hidden"])


class ThePageKeepsItUpToDate(unittest.TestCase):
    def test_every_repaint_of_the_walk_says_what_step_it_is(self):
        self.assertIn('    stepNow = !seen || solved >= 0 ? null : goneAsk >= 0 ? ["gone", goneAsk]\n'
                      '      : at >= 0 ? [answers[at] === "no" ? "fix" : again === at ? "again" : "test", at] : ["end", -1];\n'
                      "    returnBar();\n", PAINT)

    def test_every_change_of_tab_shows_or_hides_it(self):
        self.assertIn('  App.on("tab", t => {\n    trShown = t === "trouble";\n    returnBar();\n', JS)

    def test_the_button_goes_back_and_puts_the_question_in_focus(self):
        self.assertIn('  $("#tr-return-b").onclick = () => { refocus = true; App.show("trouble"); focusNow(); };', JS)

    def test_the_question_keeps_the_focus_through_the_redraw_that_coming_back_starts(self):
        end = JS[JS.index("    mountRobot(robotAt >= 0 ? c.checks[robotAt].handtest : null);"):JS.index("  // A check's own drawing (decision 120).")]
        self.assertIn("    if (refocus) { refocus = false; focusNow(); }\n  }\n", end)


class TheRow(unittest.TestCase):
    def test_it_is_a_row_of_the_bar_under_the_tabs(self):
        bar2 = HTML[HTML.index('<nav class="tabs"'):HTML.index("<!-- Decision 202:")]
        self.assertIn('<div id="tr-return" class="tr-return" hidden><span id="tr-return-t" data-tip-text=""></span>\n'
                      '  <button id="tr-return-b" class="btn small primary" data-tip="trouble.return">Back to the check</button></div>\n</div>\n', bar2)
        self.assertLess(bar2.index('id="bad-file"'), bar2.index('id="tr-return"'))
        self.assertEqual(HTML.count('id="tr-return"'), 1)

    def test_its_styles(self):
        rule = CSS[CSS.index("\n.tr-return {"):CSS.index("\n.tr-return > .btn")]
        for part in ("flex: 1 1 100%;", "border-left: var(--mark-w) solid var(--accent);", "font-size: 14px;",
                     ".tr-return[hidden] { display: none; }", "text-overflow: ellipsis; white-space: nowrap;"):
            self.assertIn(part, rule)

    def test_its_tip(self):
        self.assertIn('  "trouble.return": ["Goes back to Troubleshoot, on the step you left.", ', TIPS)
        line = next(x for x in TIPS.split("\n") if x.startswith('  "trouble.return": ['))
        self.assertTrue(line.endswith('"troubleshoot_steps"],'), line)


if __name__ == "__main__":
    unittest.main()
