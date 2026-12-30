"""Decision 694: a check's own button and its robot-moves warning stay in view on a laptop.

A check the robot can answer, with a test to run and the robot on the floor, had two gray boxes over "How
to check": "Connect to the robot to check this automatically" and "No saved run of this test yet: run it".
At 1536x740 they pushed the test's button and "The robot moves here" out of the card (16 pages of the walk
scrolled inside). The first is said in the "Answer from" row, the second beside the button; the Test again
note is one line; "This problem before" leaves the check steps; and the warning sits with the answer
buttons, which never scroll."""

import json
import shutil
import unittest
from pathlib import Path

from slothtune.tests.test_net_first_677 import KNOWN, node

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8")
NODE = JS[JS.index("  function nodeHtml(c, i) {"):JS.index("  // The problems in the same group as this one")]
PAINT = JS[JS.index("  function paint() {"):]

CHIP = ("const esc = s => String(s), iconOf = d => `<i>${d}</i>`;\n"
        "const SRC = { robot: ['The robot, live', 'R'], you: ['You, looking', 'Y'] };\n"
        + JS[JS.index("  const srcChip = (k, off) =>"):JS.index("\n", JS.index("  const srcChip = (k, off) =>")) + 1]
        + "console.log(JSON.stringify([srcChip('robot'), srcChip('robot', 'The robot, once connected'), srcChip('you', false)]));")
RUNS = ("const esc = s => String(s), whereWord = s => String(s);\n"
        + JS[JS.index("  function lastRunHtml(k) {"):JS.index("  // Decision 467: what the tool can change for this cause")]
        + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(k => [lastRunHtml(k), noRunHtml(k)])));")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class TheRobotNotConnected(unittest.TestCase):
    def test_the_answer_from_row_says_it(self):
        on, off, you = node(CHIP)
        self.assertEqual(on, '<span class="ts-src"><i>R</i>The robot, live</span>')
        self.assertEqual(off, '<span class="ts-src off"><i>R</i>The robot, once connected</span>')
        self.assertEqual(you, '<span class="ts-src"><i>Y</i>You, looking</span>')

    def test_only_the_robot_s_chip_and_only_while_not_connected(self):
        self.assertIn('[...from, "you"].map(x => srcChip(x, x === "robot" && !App.connected() && "The robot, once connected"))', NODE)
        self.assertIn(".ts-src.off { font-weight: 400; color: var(--muted); }", CSS)

    def test_the_box_that_said_to_connect_is_gone(self):
        self.assertNotIn("Connect to the robot to check this automatically", JS)
        robot, live = node(KNOWN, json.dumps([[{"auto": {"monitor": ["can"]}}, False], [{"auto": {"live": ["estop"]}}, False]]))
        self.assertEqual((robot, live), ("", ""))


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class NoSavedRun(unittest.TestCase):
    def test_it_is_said_beside_the_button_not_in_a_box(self):
        floor, blocks, plain, unasked, ran = node(RUNS, json.dumps([
            {"last_run": None, "action": {"type": "run", "env": "FIELD"}}, {"last_run": None, "action": {"type": "run", "env": "BLOCKS"}},
            {"last_run": None, "action": {"type": "run"}}, {"action": {"type": "tab"}},
            {"last_run": {"ago": "1 h ago", "env": "FIELD", "summary": "Fine.", "missed": [], "doubts": [], "file": "x"}}]))
        self.assertEqual(floor, ["", '<span class="small muted" data-tip="trouble.last-run" data-quiet>No saved run on the floor yet.</span>'])
        self.assertIn("No saved run on blocks yet.</span>", blocks[1])
        self.assertIn("No saved run yet.</span>", plain[1])
        self.assertEqual(unasked, ["", ""], "a check that asks for no test says nothing")
        self.assertIn("Last run, 1 h ago", ran[0])
        self.assertEqual(ran[1], "", "a run that was made has its own box")

    def test_the_test_step_has_it_and_the_fix_step_does_not(self):
        self.assertIn("${fixing ? \"\" : `${look}${row(noRunHtml(k))}`}", NODE)
        self.assertIn('const go = row("");', NODE)


class TheStep(unittest.TestCase):
    def test_the_robot_moves_warning_is_with_the_answer_buttons(self):
        self.assertEqual(NODE.count('<div class="callout safety">'), 1)
        self.assertIn("const safety = moves && !fixing ? `<div class=\"callout safety\"><b>The robot moves here.</b>", NODE)
        foot = NODE[NODE.index('<div class="ts-node-foot">'):]
        self.assertIn('More below</div>${safety}${fixing ?', foot, "the foot never scrolls")
        self.assertNotIn("${safety}", NODE[:NODE.index('<div class="ts-node-foot">')], "not in the text that does")

    def test_the_test_again_note_is_one_line(self):
        self.assertIn("<b>Something changed, so test it again.</b> Only what you find now counts.</span>", NODE)

    def test_this_problem_before_is_on_the_first_and_last_page_only(self):
        self.assertIn("(c.unasked || []).length || (c.before && !k) ?", PAINT)
        self.assertIn('${c.before && !k ? `<p class="small ts-before"', PAINT)
        self.assertIn("const k = at >= 0 && seen ? c.checks[at] : null;", PAINT, "k: the check on the page, none on the first and last")


if __name__ == "__main__":
    unittest.main()
