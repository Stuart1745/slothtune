"""Decision 731: by finger no button loses its words, and the first page's pop-up never scrolls the page.

Every tab was swept at 1920 by 940 and 1536 by 740, by finger and by mouse. Two things turned up, both at the
small size. Troubleshoot's first page: "How to think it through, step by step" opens a pop-up that was taller
than the room under its link, and scrolled the whole page. Part of that came from decision 727, whose
numbered list had taken the pop-up's class name, so the list's rules restyled the pop-up. Match checks,
Post-flight: by finger the longest view button lost its last letter, because buttons that share a row
equally shrink below their words once a finger's 44 px floor replaces the words' own."""

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


def rules(css, cls):
    """Every one-line rule whose selector names the class ``cls`` itself, not a longer name starting with it."""
    return [m.group(0) for m in re.finditer(r"(?m)^(?![/@ ])[^{}\n]*\." + re.escape(cls) + r"(?![\w-])[^{}\n]*\{[^}\n]*\}", css)]


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")

    def test_the_numbered_list_has_a_name_of_its_own(self):
        self.assertIn('<ol class="ts-do ts-look-do">', self.js)
        self.assertEqual(self.js.count('class="ts-how"'), 1)
        self.assertIn('<details class="ts-how"><summary data-tip="trouble.how">', self.js)
        self.assertEqual(rules(self.css, "ts-look-do"),
                         [".ts-look-do { font-size: 15px; }", ".ts-look-do li > span { display: block; }"])
        # What is left under the pop-up's name is the pop-up's: where it hangs, and its link.
        self.assertEqual([r.split(" {")[0] for r in rules(self.css, "ts-how")], [".ts-how", ".ts-how summary"])
        self.assertIn(".ts-how { position: relative; }", self.css)

    def test_a_pop_up_and_a_list_never_share_a_name(self):
        folds, lists = set(), set()
        for m in re.finditer(r'<(details|ol|ul)\b[^>]*?class="([^"$]*)"', self.js):
            (folds if m.group(1) == "details" else lists).update(m.group(2).split())
        self.assertIn("ts-how", folds)
        self.assertIn("ts-look-do", lists)
        self.assertEqual(folds & lists, set())

    def test_the_pop_up_is_only_as_tall_as_the_room_under_its_link(self):
        body = self.css[self.css.index(".ts-how-body { position: absolute;"):]
        body = body[:body.index("}")]
        self.assertIn("max-height: min(560px, 70vh, var(--how-room, 70vh));", body)
        self.assertIn("overflow-y: auto;", body)
        room = self.js[self.js.index("  function howRoom(d) {"):]
        room = room[:room.index("\n  }\n")]
        self.assertIn('d.style.setProperty("--how-room", Math.max(120, innerHeight - $("summary", d).getBoundingClientRect().bottom - 18) + "px");', room)
        # Measured as the link is pressed, so the pop-up is never drawn too tall first; again when the window changes.
        self.assertIn('$("summary", d).onclick = () => howRoom(d);', self.js)
        self.assertIn('d.ontoggle = () => howRoom(d);', self.js)
        self.assertIn('$$(".ts-how[open]", root).forEach(howRoom);', self.js)

    def test_the_pop_up_says_when_more_is_below(self):
        # The three lists of regions that scroll inside (decision 160): the thin scrollbar, its hover, the fade.
        self.assertEqual(self.css.count(".learn-drawer, .ts-how-body)"), 3)
        self.assertNotIn(".learn-drawer)", self.css)

    def test_view_buttons_start_from_their_words(self):
        rule = ".pm-views button, .mc .pm-views button { flex: 1 0 auto; white-space: nowrap; }"
        self.assertIn(rule, self.css)
        # Match checks sets its segments' flex itself; the view buttons' rule is as strong and comes later.
        self.assertLess(self.css.index(".mc .seg button { flex: 1; }"), self.css.index(rule))
        self.assertIn(".pm-views { flex-wrap: wrap; }", self.css)     # a row that cannot fit wraps: it never cuts

    def test_no_button_that_keeps_one_line_shares_a_row_from_nothing(self):
        # By finger every control has min-width 44 px, which replaces the floor its own words give it: a button
        # that starts from 0 (flex: 1) and cannot wrap is then cut wherever its row is short.
        self.assertIn("min-height: 44px; min-width: 44px; }", self.css)
        bad = [m.group(1).strip() for m in re.finditer(r"(?m)^([^{}\n/@][^{}\n]*)\{([^}]*)\}", self.css)
               if re.search(r"button|\.btn", m.group(1)) and "nowrap" in m.group(2) and re.search(r"flex: 1(;| 1 0)", m.group(2))]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
