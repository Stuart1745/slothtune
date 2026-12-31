"""Decision 733: Run diagnostics' findings read as a list again, and two things never share a class name.

Decision 705's box for typed words ("Or type what you see") had been given the class of a finding in Run
diagnostics' list. From then on each finding was drawn by the box's rules: one muted row, its cause and its
fix in columns a word wide. Decision 731 found the same mistake between a pop-up and a numbered list. The box
has its own name, and two checks stand guard over the whole page: no class is laid out two ways in the style
sheet, and a class used on two kinds of element is on a list of ones that were looked at.

Under it was a second fault: a finding's headline did not wrap, and held the list wider than the lane it sits
in, so every line was cut at the right edge."""

import collections
import re
import unittest
from pathlib import Path

from test_cut_731 import rules

WEB = Path(__file__).resolve().parents[1] / "web"

# One thing on two kinds of tag (a word's color on a span and on a line, a shape drawn as a path and as a
# circle, a row that is a div here and a paragraph there). A new name here: is it one thing? Then add it.
# If it is two things, give the new one a name of its own.
LOOKED_AT = {
    "bad-ink", "bad-t", "good-ink", "ok-t", "warn-ink", "warn-t", "if-touch",
    "bus-band", "ct-btn", "pf-tb", "pf-tel", "sys-starter", "tr-f-", "tr-line", "tr-s-",
    "ts-fix", "ts-kicker", "ts-look",
}


def tags_by_class():
    """Every class with a dash in it that the pages write, and the kinds of tag it is written on."""
    use = collections.defaultdict(set)
    for path in sorted(WEB.glob("*.js")) + [WEB / "index.html"]:
        for m in re.finditer(r'<([a-z][a-z0-9]*)\b[^<>]*?\bclass="([^"]*)"', path.read_text(encoding="utf-8")):
            for name in re.sub(r"\$\{[^}]*\}", " ", m.group(2)).split():
                if re.fullmatch(r"[a-z]+-[\w-]+", name):
                    use[name].add(m.group(1))
    return use


class Names(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")

    def test_the_box_for_typed_words_has_its_own_name(self):
        self.assertIn('<label class="ts-find-box"><span>Or type what you see</span>', self.js)
        self.assertIn('<li class="ts-find">', self.js)
        self.assertEqual(self.js.count('class="ts-find"'), 1)
        self.assertIn(".ts-find-box { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--muted); }", self.css)
        self.assertIn(".ts-find-box input { width: 280px; max-width: 100%; }", self.css)
        # What is left under the finding's name is the finding's.
        self.assertEqual(rules(self.css, "ts-find"), [
            ".ts-find { display: grid; gap: 2px; }",
            ".ts-finds, .ts-find { grid-template-columns: minmax(0, 1fr); }",
            ".ts-find .verdict { white-space: normal; }"])

    def test_a_finding_is_no_wider_than_its_place(self):
        # A verdict is one line everywhere else; in a finding its headline wraps, and the list's one column
        # may be narrower than its longest line.
        self.assertIn(".verdict { font-variant-numeric: tabular-nums; white-space: nowrap; }", self.css)
        self.assertLess(self.css.index(".verdict { font-variant-numeric: tabular-nums; white-space: nowrap; }"),
                        self.css.index(".ts-find .verdict { white-space: normal; }"))
        self.assertIn(".ts-finds, .ts-find { grid-template-columns: minmax(0, 1fr); }", self.css)

    def test_no_class_is_laid_out_two_ways(self):
        shown = collections.defaultdict(set)
        for line in self.css.split("\n"):
            m = re.match(r"^(\.[a-z][\w-]*) \{([^}]*)", line)       # a rule on one class alone, not inside @media
            v = m and re.search(r"(?:^|[ ;])display: ([a-z-]+)", m.group(2))
            if v:
                shown[m.group(1)].add(v.group(1))
        self.assertGreater(len(shown), 150)
        self.assertEqual({k: sorted(v) for k, v in shown.items() if len(v) > 1}, {})

    def test_a_name_on_two_kinds_of_element_has_been_looked_at(self):
        use = tags_by_class()
        self.assertGreater(len(use), 600)
        shared = {name for name, tags in use.items() if len(tags) > 1}
        self.assertEqual(sorted(shared - LOOKED_AT), [])
        # The two that were two things.
        self.assertEqual(use["ts-find"], {"li"})
        self.assertEqual(use["ts-how"], {"details"})


if __name__ == "__main__":
    unittest.main()
