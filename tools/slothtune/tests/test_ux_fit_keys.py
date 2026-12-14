"""Decisions 150 and 152, the re-score's fit and keyboard findings: Tune's earlier-runs panel holds its
screen-reader caption so the page never scrolls; "Where is the robot?" is a real radio group; a dialog
focuses the first control a person can see; closing Lessons gives focus back to Help; the Systems link
field has a name; Help is a disclosure, not a menu; Explain cards opened by focus stay off touch screens
and open beside a dialog, not over it."""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class TuneFits(unittest.TestCase):
    def test_the_history_panel_holds_its_screen_reader_caption(self):
        css = read("style.css")
        # .sr is absolutely placed; without a positioned panel it escaped and stretched the page.
        self.assertRegex(css, r"\.sr \{ position: absolute;")
        rule = re.search(r"(?m)^#history-panel \{([^}]*)\}", css)
        self.assertIsNotNone(rule, "a top-level #history-panel rule (not only inside a media query)")
        self.assertIn("position: relative", rule.group(1))
        self.assertIn('<caption class="sr">', read("tune.js"))


class WhereIsTheRobot(unittest.TestCase):
    def setUp(self):
        self.src = read("app.js")

    def test_the_mode_cards_are_a_radio_group(self):
        self.assertIn('role="radiogroup" aria-label="Where is the robot?"', self.src)
        for mode in ("BLOCKS", "FIELD"):
            self.assertIn(f'<input type="radio" name="env-mode" value="{mode}" class="envradio"', self.src)
        self.assertNotIn('<div class="envopt"', self.src)
        # The radio chooses (keyboard and click alike); no click-only div handler is left.
        self.assertIn('$$(".envradio", root).forEach(r => r.onchange', self.src)
        self.assertNotIn('$$(".envopt", root).forEach(o => o.onclick', self.src)

    def test_the_chosen_card_shows_focus(self):
        css = read("style.css")
        self.assertIn(".envopt:has(.envradio:focus-visible) { outline: 2px solid var(--accent);", css)
        self.assertRegex(css, r"\.envopt \{ position: relative;")

    def test_each_check_still_gates_set(self):
        self.assertIn('$("#env-save", root).disabled = !$$(".env-check", root).every(x => x.checked);', self.src)


class DialogFirstFocus(unittest.TestCase):
    def test_the_first_visible_control_takes_focus(self):
        src = read("app.js")
        self.assertIn("const visible = el => el.getClientRects().length > 0 && !el.disabled;", src)
        self.assertIn('.find(visible);', src)
        self.assertNotIn('$("#modal-body [autofocus]") || $("#modal-body button, #modal-body input")', src)


class LessonsGiveFocusBack(unittest.TestCase):
    def test_closing_lessons_falls_back_to_help(self):
        src = read("learn.js")
        self.assertIn("if (opener && document.activeElement !== opener) {", src)
        self.assertIn('opener.closest(".help-menu")) help.focus();', src)


class Names(unittest.TestCase):
    def test_the_systems_link_field_has_a_name(self):
        # Decision 156: a visible label says what it is (was an aria-label over a bare URL box).
        self.assertIn('<label class="small sys-link-l" for="sys-link"><b>ReCalc or AMBcalc link</b> (best)</label><input id="sys-link"', read("systems.js"))

    def test_help_is_a_disclosure_not_a_menu(self):
        html = read("index.html")
        help_btn = re.search(r'<button id="help"[^>]*>', html).group(0)
        self.assertNotIn("aria-haspopup", help_btn)
        self.assertIn('aria-expanded="false"', help_btn)
        self.assertIn('aria-controls="help-list"', help_btn)


class ExplainCardsOnFocus(unittest.TestCase):
    def setUp(self):
        self.src = read("learn.js")

    def test_focus_opens_no_card_on_a_touch_screen(self):
        at = self.src.index('document.addEventListener("focusin"')
        self.assertIn("if (touch()) return;", self.src[at:at + 200])

    def test_a_card_in_a_dialog_opens_beside_the_dialog(self):
        self.assertIn('const side = el.closest("[data-tip-side]") || el.closest(".modal-box");', self.src)


if __name__ == "__main__":
    unittest.main()
