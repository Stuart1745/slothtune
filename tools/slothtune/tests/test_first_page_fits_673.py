"""Decision 673: every problem's first page fits a laptop window without scrolling inside its card.

Walked in a browser at 1536x740, six of the 42 first pages ("Is this what you see?") still scrolled inside
their card, by 14 to 79 px, with the end of "What comes next" under the fold. On a short window the sentence
that sums up the checks gives way: the rail beside the card names every check. Two problems' long texts lost a
line each, and no fact."""

import unittest
from pathlib import Path

from slothtune import diagnose

WEB = Path(__file__).resolve().parent.parent / "web"


class PageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")

    def test_the_sentence_that_sums_up_the_checks_is_marked(self):
        intro = self.js[self.js.index("function introHtml"):self.js.index("function goneHtml")]
        self.assertIn('${tip[0] ? `<span class="ts-approach">${esc(tip[0])}</span>` : ""}', intro)
        # What a student needs before starting stays at every size.
        for words in ("What comes next:", "the quickest and most likely first", "The tool has already answered",
                      "For each: test it. If it is not fine, fix it, test it again, then try the robot."):
            self.assertIn(words, intro)

    def test_it_gives_way_only_on_a_short_window(self):
        rule = ".ts-intro .ts-approach { display: none; }"
        self.assertEqual(self.css.count(rule), 1)
        small = self.css[self.css.index("@media (max-height: 820px)"):]
        small = small[:small.index("@media (max-width: 1100px)")]
        self.assertIn(rule, small)

    def test_the_rail_beside_it_names_every_check(self):
        """Why the sentence can go: each check's short name is in the rail, whatever the window's height."""
        for s in diagnose.SYMPTOMS:
            for k in s["checks"]:
                self.assertTrue(k.get("short"), (s["id"], k["q"]))


class WordsTest(unittest.TestCase):
    def test_the_two_trimmed_problems_keep_their_facts(self):
        restart = diagnose.BY_ID["wrong_after_restart"]["note"]
        for fact in ("absolute encoder keeps its position with the power off", "a restart never needs it zeroed again",
                     "steering motor's encoder", "gyro's zero"):
            self.assertIn(fact, restart)
        leds = diagnose.BY_ID["leds_dark"]
        for part in ("A Blinkin", "an LED strip", "the PDH's switchable channel", "a Limelight's LEDs", "a ConnectorX",
                     "stays dark", "its own pattern", "only partly", "wrong colors"):
            self.assertIn(part, leds["looks_like"])
        for fact in ("tune.led", "Live tab", "Examples has a Blinkin"):
            self.assertIn(fact, leds["note"])

    def test_no_first_page_text_is_longer_than_what_was_measured_to_fit(self):
        """A tripwire, not a layout rule: the longest texts that fit a 1536x740 window when this was measured.
        Measure a longer one in a browser (every first page, both window sizes) before raising these."""
        for s in diagnose.SYMPTOMS:
            self.assertLessEqual(len(s["looks_like"]), 225, s["id"])
            self.assertLessEqual(len(s.get("note") or ""), 245, s["id"])


if __name__ == "__main__":
    unittest.main()
