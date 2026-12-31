"""Decision 696: pages of the walk that still lost something at the card's edge on a laptop.

Found by walking every step by taps, and again with every problem already walked once or twice (so its
header says what it found then):

- By finger, a button is 44 px tall and so are the bars over the page, which leaves the question card about
  52 px less room than a mouse has. Four checks had the button that runs their test cut off. The label over
  the answer buttons gives way there: the question is the card's heading, and each answer says what it does.
- On a problem walked before, the problems close to it pushed the last step out of the last page's card and
  the end of "What comes next" out of three first pages. Their lead is now the first thing in their row,
  not a line over it, as with the checks to look at again (decision 691): a labelled group of links, so
  the last page's numbered steps are not renumbered by a list inside them."""

import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
NODE = JS[JS.index("  function nodeHtml(c, i) {"):JS.index("  // The problems in the same group as this one")]
NEAR = JS[JS.index("  function nearHtml(c, lead) {"):JS.index("  // Decision 647: a problem opens on what it looks like")]
INTRO = JS[JS.index("  function introHtml(c) {"):JS.index("  // Decision 676: a case left open on an earlier day")]
DONE = JS[JS.index("  function doneHtml(c) {"):JS.index("  function paint() {")]
SHORT = CSS[CSS.index("@media (max-height: 820px) {\n  .ts-board.ts-pick"):]
SHORT = SHORT[:SHORT.index("\n}\n")]


class TheLabelGivesWay(unittest.TestCase):
    def test_only_by_finger_and_only_on_a_short_window(self):
        self.assertIn('  :root[data-input="touch"] .ts-ask { display: none; }', SHORT)
        self.assertEqual(CSS.count(".ts-ask { display: none; }"), 1)

    def test_a_mouse_and_a_tall_window_keep_it(self):
        self.assertIn("\n.ts-ask { margin: 0; font-size: 14px; font-weight: 700; }", CSS)
        self.assertIn('<p class="ts-ask" id="ts-ask">What did you find?</p>', NODE)

    def test_the_question_is_the_heading_the_answers_point_at(self):
        # Decision 737: the heading is what is asked; what counts as yes is under it, and the answers point at both.
        self.assertIn('<h2 class="ts-q" id="ts-q" tabindex="-1">${esc(k.ask ? k.ask.q : k.q)}</h2>${askHtml(k)}', NODE)
        self.assertEqual(NODE.count('aria-describedby="ts-q${k.ask ? " ts-means" : ""}"'), 2)

    def test_each_answer_says_what_it_does(self):
        for words in ("That part is fine. Next check.", "Not fine. Show me the fix.", "It is fine now. Try the robot.", "Still not fine. Back to the fix."):
            self.assertIn(words, NODE)


class TheCloseProblemsRunOn(unittest.TestCase):
    def test_the_lead_is_the_first_thing_in_a_row_that_wraps(self):
        self.assertIn("\n.ts-near { display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px 18px; }", CSS)
        self.assertIn("  .ts-near { gap: 4px 18px; }", SHORT)
        self.assertIn('`<div class="ts-near" role="group" aria-labelledby="ts-near-h"><b id="ts-near-h">${lead}</b>${near.map(s => `<button class="linkbtn" data-open="${esc(s.id)}"', NEAR)

    def test_no_list_inside_the_last_page_s_numbered_steps(self):
        self.assertNotIn("<ul", NEAR)
        self.assertNotIn("<li", NEAR)
        for line in CSS.split("\n"):
            if ".ts-near" in line:
                self.assertNotIn("contents", line)

    def test_by_finger_each_link_keeps_a_row_s_height(self):
        self.assertIn('\n:root[data-input="touch"] .ts-near .linkbtn { min-height: 44px; }', CSS)

    def test_the_first_page_and_the_last_both_have_them(self):
        self.assertIn('${nearHtml(c, "Not quite it? Close to it:")}', INTRO)
        self.assertIn('const near = nearHtml(c, "Close to this one:");', DONE)
        self.assertIn('<li>Look again at what the robot does. It may be a different problem${near ? `.${near}` : ": Back to the list has them all."}</li>', DONE)
        self.assertIn('<ol class="ts-do">', DONE)
        self.assertEqual(JS.count('id="ts-near-h"'), 1)

if __name__ == "__main__":
    unittest.main()
