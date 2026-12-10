"""Decision 156, the 11-26 re-score's PHONE slice: focus never hides under the Lessons drawer (WCAG
2.4.11), the phone header shows Where and the voltage, a skip link and radio-group pickers shorten the
keyboard path, Hold to run says it is never a key, a card never opens for a control that moved under a
resting pointer, and with Explain on a control's words show once."""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def block(src, start, end="\n}\n"):
    """The text from ``start`` to the first ``end`` after it."""
    i = src.index(start)
    return src[i:src.index(end, i)]


class TheDrawerHidesNoFocus(unittest.TestCase):
    def setUp(self):
        self.learn, self.css, self.app = read("learn.js"), read("style.css"), read("app.js")

    def test_at_the_side_the_screen_gives_up_the_drawers_width(self):
        width = re.search(r"\.learn-drawer \{[^}]*width: (min\(480px, 100vw\))", self.css).group(1)
        pad = re.search(r"body\.learn-side main \{ padding-right: ([^;]+); \}", self.css).group(1)
        self.assertIn(width, pad, "main reserves exactly the drawer's width")
        mode = block(self.learn, "function drawerMode() {", "\n  }\n")
        self.assertIn('document.body.classList.toggle("learn-side", shown && !phone && !wide);', mode)

    def test_every_open_and_close_sets_the_mode(self):
        self.assertRegex(self.learn, r"drawer\.hidden = false;\n\s+drawerMode\(\);")
        self.assertRegex(self.learn, r"drawer\.hidden = true;\n\s+drawerMode\(\);")
        self.assertRegex(self.learn, r'drawer\.classList\.toggle\("wide", on\);\n\s+drawerMode\(\);')
        self.assertIn('PHONE.addEventListener("change", drawerMode)', self.learn)

    def test_on_a_phone_it_is_a_dialog_and_abort_stays_live(self):
        mode = block(self.learn, "function drawerMode() {", "\n  }\n")
        self.assertIn('drawer.setAttribute("aria-modal", "true")', mode)
        self.assertIn('wide ? [document.querySelector("main")]', mode, "expanded: the screen under it is inert")
        live = re.search(r"const STAYS_LIVE = \[(.*?)\];", self.learn).group(1)
        for keep in ("abort-pin", "modal", "toast"):
            self.assertIn(f'"{keep}"', live)
        self.assertIn('if (e.key !== "Tab" || drawer.getAttribute("aria-modal") !== "true" || drawer.hidden) return;', self.learn)
        # paintHeader must not undo the drawer's inert header ten times a second.
        self.assertIn("!!top.dataset.drawerInert", self.app)


class ThePhoneHeaderShowsTheSafetyChips(unittest.TestCase):
    def setUp(self):
        self.app, self.css = read("app.js"), read("style.css")
        i = self.css.index(".chips { min-width: 0; flex-wrap: nowrap; overflow-x: auto;")
        self.phone = self.css[i:i + 2400]

    def test_fit_chips_runs_on_a_phone(self):
        fit = block(self.app, "function fitChips(force) {")
        self.assertNotIn("innerWidth <= 600", fit, "a phone tucks calm chips too")
        self.assertIn("chipFade();", fit)
        wraps = block(self.app, "function headerWraps() {")
        self.assertIn('if (!LAPTOP.matches) { const row = $(".chips"); return row.scrollWidth > row.clientWidth + 1; }', wraps)

    def test_where_and_voltage_lead_then_news_and_more_is_last(self):
        order = {k: int(v) for k, v in re.findall(r"\.chips > ([#.][\w.-]+)(?:, [^{]+)? \{ order: (-?\d+); \}", self.phone)}
        self.assertLess(order["#env-chip"], order["#bus-chip"])
        self.assertLess(order["#bus-chip"], order[".chip.bad"])
        self.assertLess(order[".chip.bad"], 0)
        self.assertEqual(order["#more-chip"], 1)

    def test_connected_the_chips_get_the_whole_second_row(self):
        self.assertIn(".top:has(#target[hidden]) > .chips { grid-area: 2 / 1 / 3 / 5; }", self.phone)
        self.assertIn(".top:has(#target[hidden]) > #explain { grid-area: 1 / 3; }", self.phone)

    def test_an_overflowing_row_fades_at_the_edge_with_more(self):
        self.assertIn(".chips.fade-r { mask-image:", self.phone)
        self.assertIn(".chips.fade-l { mask-image:", self.phone)
        self.assertIn('$(".chips").addEventListener("scroll", chipFade', self.app)

    def test_the_phone_mode_chip_leaves_the_name_to_the_picker(self):
        self.assertIn("const named = LAPTOP.matches && st.robot && st.robot.name;", self.app)


class TheKeyboardPathIsShort(unittest.TestCase):
    def setUp(self):
        self.html, self.app, self.css, self.tune = read("index.html"), read("app.js"), read("style.css"), read("tune.js")

    def test_skip_link_is_the_first_stop_and_lands_on_the_screen(self):
        body = self.html[self.html.index("<body>") + 6:]
        first = re.search(r"<(a|button|select|input)\b[^>]*>", body).group(0)
        self.assertIn('id="skip"', first)
        self.assertEqual(len(re.findall(r'<section id="tab-\w+" class="tab(?: on)?" tabindex="-1">', self.html)), 14)   # 14 with Match checks (decision 298)
        skip = block(self.app, '$("#skip").addEventListener("click", e => {', "\n});")
        self.assertIn("e.preventDefault();", skip, "no hash: the page reads its hash as a tab")
        self.assertIn('const tab = $(".tab.on");', skip)
        self.assertIn("tab.focus()", skip)
        self.assertIn(".skip-link:not(:focus) {", self.css)

    def test_tunes_pickers_are_radio_groups(self):
        for seg in ("stageseg", "podseg", "loopseg", "targetseg", "surfseg", "paneseg"):
            self.assertIn(f'id="{seg}" role="radiogroup"', self.tune)
        self.assertNotIn("aria-pressed", self.tune, "a radio says aria-checked")
        self.assertIn('App.paintRadios($(".tune-picks", root));', self.tune)
        paint = block(self.app, "App.paintRadios = root => {", "\n};")
        for want in ('setAttr(b, "role", "radio");', 'setAttr(b, "aria-checked", String(b === on));',
                     'setAttr(b, "tabindex", b === stop ? "0" : "-1");'):
            self.assertIn(want, paint)
        self.assertIn('''const g = e.target.closest && e.target.closest('.seg[role="radiogroup"]');''', self.app)

    def test_the_stage_bar_is_one_tab_stop(self):
        self.assertRegex(block(self.app, "function markBar(tab, picked) {"), r"\n  roveBar\(\);$")
        rove = block(self.app, "function roveBar() {")
        self.assertIn('setAttr(b, "tabindex", b === cur ? "0" : "-1")', rove)
        self.assertIn('b.getAttribute("aria-current") === "page"', rove)

    def test_arrow_steps_skip_what_is_off_or_hidden(self):
        step = block(self.app, "function arrowStep(e, buttons) {")
        self.assertIn("buttons.filter(b => !b.disabled && b.getClientRects().length)", step)
        self.assertNotIn('" "', step, "never Space: the Driver Station's E-STOP")


class HoldToRunSaysItIsNeverAKey(unittest.TestCase):
    def test_its_description_and_tip_say_so(self):
        html = read("index.html")
        hold = re.search(r'<button id="hold"[^>]*>', html).group(0)
        self.assertRegex(hold, r'aria-description="[^"]*No key holds it[^"]*SPACE is the E-STOP')
        self.assertIn("No key holds it: on the Driver Station laptop, SPACE is the E-STOP.", read("tips.js"))
        self.assertIn("if (e.detail === 0) App.toast(", read("app.js"), "Enter on it explains instead of doing nothing")


class CardsFollowThePointerNotTheLayout(unittest.TestCase):
    def setUp(self):
        self.learn = read("learn.js")

    def test_a_still_pointer_opens_no_card(self):
        self.assertIn('document.addEventListener("mousemove", e => { lastX = e.clientX; lastY = e.clientY; }, true);', self.learn)
        over = self.learn[self.learn.index('document.addEventListener("mouseover", e => {\n    if (!touch()'):]
        over = over[:over.index("});")]
        still = over.index("e.clientX === lastX && e.clientY === lastY")
        self.assertLess(still, over.index("showSoon(el, HOVER_MS)"), "checked before any card is scheduled")

    def test_explain_on_says_a_controls_words_once(self):
        show = block(self.learn, "function showFor(el) {", "\n  }\n")
        self.assertIn("if (explainOn && tipOf(el)) return;", show)
        line = block(self.learn, "function explainFor(el) {", "\n  }\n")
        self.assertIn('if (!t && !el.hasAttribute("data-test-locked"))', line, "a lesson term keeps its card, not the line")


if __name__ == "__main__":
    unittest.main()
