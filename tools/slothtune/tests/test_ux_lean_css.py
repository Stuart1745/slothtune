"""Decision 152, the audit's polish findings in the stylesheet.

* One state edge (a row picked, a callout's kind, a battery's state) was drawn four ways: a 3 px
  border, an 8 px border, and 3 px and 4 px inset shadows. Now one inset shadow, --mark-w wide.
  (--rail-w is the job rail's 380 px width: an edge drawn with it filled the whole row.)
* The white behind the drawings was a literal #fff in eight places: it is --paper's.
* Page text went down to 9-11 px; nothing on the page is under 12 px now. The SVG drawings scale
  with their box and keep their own sizes.
"""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
with open(os.path.join(WEB, "style.css"), encoding="utf-8") as fh:
    CSS = fh.read()

# Rules for text inside an SVG drawing: their px are the drawing's units, not the screen's.
SVG_TEXT = (".robot-svg", ".schematic", ".fs-map", ".board-dim")


def rules():
    flat = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", flat):
        yield m.group(1).strip(), m.group(2)


class OneStateEdge(unittest.TestCase):
    def test_the_width_is_one_token(self):
        self.assertIn("--mark-w: 4px;", CSS)
        self.assertNotRegex(CSS, r"inset [0-9]+px 0 0 ", "every state edge uses --mark-w")
        self.assertNotRegex(CSS, r"border-left:\s*[0-9]+px solid var(--(?:accent|ok|warn|bad|info))")
        self.assertNotIn("border-left-width", CSS)

    def test_the_rail_width_never_draws_an_edge(self):
        for sel, decl in rules():
            for shadow in re.findall(r"box-shadow:([^;]*)", decl):
                self.assertNotIn("--rail-w", shadow, sel)

    def test_kinds_set_the_edge_color_not_a_border(self):
        for kind in ("safety", "bad", "warn", "info"):
            rule = re.search(r"\.callout(?:\.%s) \{([^}]*)\}" % kind, CSS)
            self.assertIsNotNone(rule, kind)
            self.assertIn("--rail: var(--", rule.group(1), kind)
        for state in ("good", "practice", "retire"):
            self.assertRegex(CSS, r"\.batt\.%s \{ --rail: var" % state)
        self.assertIn("inset calc(2 * var(--mark-w) - 2px) 0 0 var(--rail), inset 0 0 0 3px var(--accent)", CSS,
                      "the battery picked keeps its state edge under the ring")


class PaperIsAToken(unittest.TestCase):
    def test_no_literal_white_behind_a_drawing(self):
        self.assertNotRegex(CSS, r"(?:background|fill):\s*#fff(?:fff)?\b")


class NoTinyPageText(unittest.TestCase):
    def test_page_text_is_at_least_12px(self):
        small = []
        for sel, decl in rules():
            if any(s in sel for s in SVG_TEXT):
                continue
            for size in re.findall(r"font(?:-size)?:[^;]*?\b([0-9.]+)px", decl):
                if float(size) < 12:
                    small.append((sel, size))
        self.assertEqual(small, [])


if __name__ == "__main__":
    unittest.main()
