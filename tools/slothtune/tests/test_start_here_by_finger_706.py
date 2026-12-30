"""Decision 706: by finger on a short window, Start here's first question fits its panel.

By finger every row above the nine choices is taller. On a 1536x740 window the third row of choices ran
30 px out of the panel, so the first page a student sees by touch scrolled inside. The five steps over the
question keep their names and drop the line under each: their words are one press away under "How to
think it through, step by step"."""

import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
SHORT = CSS[CSS.index("@media (max-height: 820px) {"):]
SHORT = SHORT[:SHORT.index("\n}\n")]


class StartHereByFinger(unittest.TestCase):
    def test_a_short_touch_window_drops_the_line_under_each_step(self):
        self.assertIn('  :root[data-input="touch"] .ts-flow-d { display: none; }\n', SHORT)

    def test_only_a_short_window_and_only_by_finger(self):
        self.assertEqual(CSS.count('.ts-flow-d { display: none; }'), 1)
        self.assertNotIn("\n  .ts-flow-d { display: none; }", SHORT)

    def test_the_steps_keep_their_names_and_the_way_to_their_words(self):
        self.assertNotIn(".ts-flow-t { display: none", CSS)
        self.assertIn("How to think it through, step by step", JS)

    def test_the_second_question_still_drops_the_whole_strip_by_finger(self):
        self.assertIn('  :root[data-input="touch"] .ts-entry.q2 .ts-flow-steps { display: none; }\n', SHORT)


if __name__ == "__main__":
    unittest.main()
