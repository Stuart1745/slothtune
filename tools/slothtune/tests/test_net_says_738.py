"""Decision 738: a long line of the network report leads with what was found; the rest is a fold.

A line read from the Driver Station's log explains itself in up to eleven sentences, and the report printed
them as one paragraph: with five such lines the window ran to more than two screens before the last link into
a walk. A line of more than three sentences now shows its first two (what was found, and where to look), then
the way into the walk, then a fold with each of the others on a line of its own. The words are the line's own,
split where a check's words are split. A line of three sentences or fewer is the paragraph it was. The page's
own function is run here in node on made-up lines."""

import re
import unittest
from pathlib import Path

from test_net_report_734 import window

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "app.js").read_text(encoding="utf-8")
CSS = (WEB / "style.css").read_text(encoding="utf-8")
TROUBLE = (WEB / "trouble.js").read_text(encoding="utf-8")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")

SAID = ["The robot's libraries said so 14 times.",
        "The controller didn't answer in time: it has no power, or a plug is loose.",
        "A setting that wasn't taken keeps its old value.",
        "Check its status light.",
        "The first was at 12.5 s, before the robot answered at 10.TE.AM.2.",
        "It came back after 3 s."]
LONG = " ".join(SAID)
SHORT = "Each drop was short. Look for a loose plug. Those while enabled were too short to feel."


def line(why, level="warn", cid="made-up-line"):
    return {"id": cid, "group": "Driver Station log", "level": level, "title": "A made-up line", "why": why}


def top(html):
    return html[:html.index('<details class="nc-all"')]


class LongLine(unittest.TestCase):
    def test_two_sentences_lead_and_the_rest_fold(self):
        html = top(window({"ok": False, "checks": [line(LONG)]}))
        self.assertIn(f'<div class="why">{SAID[0]} {SAID[1]}</div>', html)
        self.assertIn('<details class="nc-says"><summary data-tip="net.more">More about this line: 4 more sentences</summary>', html)
        self.assertNotIn('<details class="nc-says" open', html)
        fold = html[html.index('<details class="nc-says">'):]
        self.assertEqual(re.findall(r"<li>(.*?)</li>", fold), SAID[2:])

    def test_nothing_it_said_is_left_out(self):
        html = top(window({"ok": False, "checks": [line(LONG)]}))
        lead = re.search(r'<div class="why">(.*?)</div>', html).group(1)
        self.assertEqual(" ".join([lead] + re.findall(r"<li>(.*?)</li>", html)), LONG)

    def test_a_decimal_and_the_robot_address_do_not_end_a_sentence(self):
        html = top(window({"ok": False, "checks": [line(LONG)]}))
        self.assertIn("<li>The first was at 12.5 s, before the robot answered at 10.TE.AM.2.</li>", html)

    def test_the_way_into_the_walk_comes_before_the_fold(self):
        walks = {"made-up-line": [{"id": "no_comms", "title": "A problem"}]}
        html = top(window({"ok": False, "checks": [line(LONG)], "walks": walks}))
        self.assertLess(html.index('<div class="why">'), html.index('class="small nc-walk"'))
        self.assertLess(html.index('class="small nc-walk"'), html.index('<details class="nc-says">'))

    def test_what_a_line_says_is_text_not_markup(self):
        html = top(window({"ok": False, "checks": [line(LONG + " A <b>bold</b> one.")]}))
        self.assertIn("<li>A &lt;b>bold&lt;/b> one.</li>", html)

    def test_the_list_of_every_line_folds_it_the_same_way(self):
        html = window({"ok": False, "checks": [line(LONG), line(LONG, "ok", "a-fine-line")]})
        self.assertEqual(top(html).count('<details class="nc-says">'), 1)
        self.assertEqual(html.count('<details class="nc-says">'), 3)


class ShortLine(unittest.TestCase):
    def test_three_sentences_stay_the_paragraph_they_were(self):
        html = window({"ok": False, "checks": [line(SHORT)]})
        self.assertEqual(html.count(f'<div class="why">{SHORT}</div>'), 2)
        self.assertNotIn("nc-says", html)

    def test_four_is_where_it_folds(self):
        html = top(window({"ok": False, "checks": [line(SHORT + " One more.")]}))
        self.assertIn("More about this line: 2 more sentences</summary>", html)


class Page(unittest.TestCase):
    def test_the_report_splits_with_the_walk_s_own_splitter(self):
        self.assertIn("  return { open, showLights, sentences };\n", TROUBLE)
        self.assertIn("  const NET_SAYS_WHOLE = 3, NET_SAYS_FIRST = 2;\n", APP)
        self.assertIn("const p = Trouble.sentences(c.why);", APP)

    def test_the_fold_reads_as_the_explanation_does(self):
        self.assertIn("\n.nc-says > summary { font-weight: 400; color: var(--muted); width: fit-content; }", CSS)
        self.assertIn("\n.nc-says > ul { margin: 0 0 4px; padding-left: 20px; display: grid; gap: 3px; color: var(--muted); }\n", CSS)

    def test_the_fold_has_a_tip(self):
        self.assertIn('\n  "net.more": ["The rest of what this line says, a sentence a line', TIPS)


if __name__ == "__main__":
    unittest.main()
