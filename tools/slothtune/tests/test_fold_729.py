"""Decision 729: a card that would scroll inside folds what matters least first.

By finger on a short window (1536 by 740), eleven Fix pages were taller than their card: the ones with a table
of settings to flip, and the ones the tool found. The card scrolled inside, and "More below" covered the last
row of the table. The page now measures the card after it draws it and, only while it is too tall, folds a
level at a time: its rows sit closer; then the line that repeats the check's question goes; then, on a Fix
page only, the line that counts the checks. A Test page never loses the line that says where the robot must
be. A card that fits is left as it was."""

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


class Fold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")
        cls.fn = cls.js[cls.js.index("  function fold() {"):cls.js.index("  // A check's own drawing (decision 120).")]

    def test_it_folds_a_level_at_a_time_and_only_while_the_card_is_too_tall(self):
        self.assertIn('const FOLDS = ["ts-fold-1", "ts-fold-2", "ts-fold-3", "ts-fold-4"];', self.fn)
        self.assertIn("node.classList.remove(...FOLDS);", self.fn)
        loop = self.fn[self.fn.index("for (const f of levels) {"):]
        self.assertLess(loop.index("if (body.scrollHeight <= body.clientHeight) break;"), loop.index("node.classList.add(f);"))

    def test_a_test_page_keeps_the_line_that_says_where_the_robot_must_be(self):
        # The third level hides the line with "Check 4 of 9" and "Robot off" on it: only a Fix page may lose it.
        self.assertIn('const levels = $(".ts-fixit", body) ? FOLDS : FOLDS.slice(0, 2);', self.fn)

    def test_every_draw_is_measured(self):
        paint = self.js[self.js.index("  function paint() {"):self.js.index("  // Decision 729: a card taller than its place")]
        self.assertIn("    fold();\n", paint)
        self.assertLess(paint.index("mountRobot("), paint.index("    fold();\n"))
        self.assertIn("box.innerHTML = LOG_HTML[box.dataset.log](autoSteps); fold();", self.js)
        self.assertIn('  window.addEventListener("resize", () => {\n    cancelAnimationFrame(fold.at);\n'
                      '    fold.at = requestAnimationFrame(() => { fold();', self.js)
        # Older tests run the script from doneHtml to paint in node, where there is no window: the pass sits below paint.
        self.assertLess(self.js.index("  function paint() {"), self.js.index("  function fold() {"))

    def test_what_each_level_folds(self):
        rules = re.findall(r"^\.ts-node\.ts-fold-(\d) ([^{]+) \{ ([^}]+) \}$", self.css, re.M)
        self.assertEqual(rules, [("1", ".ts-node-body", "gap: 3px;"), ("2", ".ts-asked", "display: none;"),
                                 ("3", ".ts-kicker", "display: none;"),
                                 # Decision 757: the line over the steps, on the one page that is still too tall.
                                 ("4", ".ts-fixhead", "display: none;"), ("4", ".ts-node-body", "gap: 1px;")])

    def test_no_level_hides_the_cause_the_fix_or_the_answers(self):
        folds = [line for line in self.css.splitlines() if "ts-fold-" in line and "{" in line]
        self.assertEqual(len(folds), 5)
        for line in folds:
            for kept in (".ts-note", ".ts-fixit", ".ts-fixes", ".ts-answer", ".ts-q", ".ts-walk", ".row"):
                self.assertNotIn(kept + " ", line.split("{")[0] + " ", line)

    def test_a_card_that_still_does_not_fit_says_more_below(self):
        self.assertIn('<div class="ts-more" aria-hidden="true">More below</div>', self.js)
        self.assertIn(".ts-more { display: none; }", self.css)


if __name__ == "__main__":
    unittest.main()
