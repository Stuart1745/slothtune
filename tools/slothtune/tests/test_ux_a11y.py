"""Decision 145, the review's accessibility findings: the dialog is named, takes and returns the focus
and keeps Tab inside; Esc closes a dialog without an ABORT when nothing is running; glyphs and text on
state colors and chips pass 4.5:1 in both themes; the page has one h1; plots redraw on a theme switch;
the LED drawings move with transform; Tune's pods step with [ and ]."""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    a, b = lum(a), lum(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def tokens():
    """The light and the dark token values, from style.css."""
    css = read("style.css")
    dark_at = css.index("@media (prefers-color-scheme: dark)")
    light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[:dark_at]))
    dark = dict(light)
    dark_block = css[dark_at:css.index("color-scheme: dark;", dark_at)]
    dark.update(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", dark_block))
    return light, dark


class StateColorsPass(unittest.TestCase):
    def test_glyphs_on_state_fills_pass_in_both_themes(self):
        for name, t in zip(("light", "dark"), tokens()):
            for fill in ("--bad", "--warn"):
                r = ratio(t["--on-state"], t[fill])
                self.assertGreaterEqual(r, 4.5, f"{name}: --on-state on {fill} is {r:.2f}:1")

    def test_the_fault_keys_use_the_token(self):
        css = read("style.css")
        for rule in re.findall(r"^\.(?:schematic \.fault-badge|fault-key)[^{]*\{[^}]*\}", css, re.M):
            self.assertNotRegex(rule, r"#fff\b|#1a1a1a", rule)
        self.assertIn(".fault-key.warn { background: var(--warn); color: var(--on-state); }", css)

    def test_dark_muted_text_passes_on_chips(self):
        _, dark = tokens()
        for bg in ("--seg", "--panel", "--bg"):
            self.assertGreaterEqual(ratio(dark["--muted"], dark[bg]), 4.5, bg)

    def test_the_pdh_plot_lines_read_on_the_panel(self):
        src = read("wiring.js")
        self.assertNotIn("#e48b32", src)
        for name, t in zip(("light", "dark"), tokens()):
            self.assertGreaterEqual(ratio(t["--operator"], t["--panel"]), 3, name)
        self.assertRegex(src, r'<canvas id="wf-plot" role="img"[^>]*aria-label="[^"]+"')


class DialogFocus(unittest.TestCase):
    def test_the_dialog_box_can_take_focus_and_has_a_name(self):
        html = read("index.html")
        self.assertIn('<div class="modal-box" role="dialog" aria-modal="true" aria-label="Sloth Tune" tabindex="-1">', html)
        src = read("app.js")
        body = src[src.index("  modal(html, mount) {"):src.index("  /** Shows a tab.")]
        self.assertIn('box.setAttribute("aria-labelledby", head.id)', body)
        self.assertIn("modalOpener = document.activeElement", body)
        self.assertIn("setBehindModal(true)", body)
        self.assertIn("setBehindModal(false)", body)
        # Closing puts focus back on the opener first (decision 154: then a fallback when it is hidden).
        self.assertIn("const to = [back, again, home].find(can);", body, "closing puts focus back on the opener")

    def test_the_page_behind_is_inert_but_abort_and_the_toast_are_not(self):
        src = read("app.js")
        fn = src[src.index("function setBehindModal(on)"):]
        fn = fn[:fn.index("\n}\n")]
        for keep in ('"modal"', '"toast"', '"abort-pin"'):
            self.assertIn(f"el.id === {keep}", fn)
        self.assertIn("el.inert = true", fn)

    def test_tab_stays_inside_the_dialog(self):
        src = read("app.js")
        self.assertIn('if (e.key === "Tab" && !$("#modal").hidden) {', src)

    def test_esc_aborts_a_running_test_but_only_closes_a_dialog_otherwise(self):
        src = read("app.js")
        self.assertIn("if (testRunning() || (!open && !card && !e.defaultPrevented)) abortNow();", src)
        self.assertIn('.learn-drawer:not([hidden])', src)

    def test_esc_on_a_card_closes_it_without_abort(self):
        # A hover card that closes on Esc takes the key, in whichever order the listeners run.
        self.assertIn('if (e.key === "Escape") { e.preventDefault(); hideCard(); }', read("wiring.js"))
        self.assertIn("if (!tip.hidden) e.preventDefault();", read("learn.js"))
        self.assertIn("if (pop && !pop.hidden) e.preventDefault();", read("blinks.js"))
        self.assertIn("#learn-tip, [role=\"tooltip\"]", read("app.js"))


class Structure(unittest.TestCase):
    def test_the_page_has_one_h1(self):
        html = read("index.html")
        self.assertEqual(len(re.findall(r"<h1\b", html)), 1)
        # Decision 160: the app's mark beside the name; the name is the heading's text.
        self.assertRegex(html, r'<h1 class="brand"><picture class="brand-mark">.*?<img [^>]*alt=""[^>]*></picture><span class="brand-t">Sloth Tune</span></h1>')
        # Narrow windows hide the name visually only.
        self.assertNotIn(".brand { display: none; }", read("style.css"))
        self.assertNotIn(".brand, #abort { display: none; }", read("style.css"))

    def test_tune_headings_go_down_in_order(self):
        src = read("tune.js")
        layout = src[src.index('<div class="tune">'):src.index("// ---------------------------------------------------------------- the pane on the right")]
        levels = [int(n) for n in re.findall(r"<h([1-6])\b", layout)]
        self.assertEqual(levels[0], 2)
        for a, b in zip(levels, levels[1:]):
            self.assertLessEqual(b - a, 1, levels)


class Motion(unittest.TestCase):
    def test_led_drawings_move_with_transform(self):
        css = read("style.css")
        for name in ("led-scan", "led-shot"):
            rule = re.search(r"@keyframes " + name + r" \{(.*)\}", css).group(1)
            self.assertNotRegex(rule, r"\bleft:", name)
            self.assertIn("translateX", rule)

    def test_plots_redraw_when_the_theme_changes(self):
        src = read("plot.js")
        self.assertIn('matchMedia("(prefers-color-scheme: dark)")', src)
        self.assertIn("canvas._plotOpts = opts", src)


class TuneKeys(unittest.TestCase):
    def test_brackets_step_the_pods_and_the_screen_says_so(self):
        src = read("tune.js")
        self.assertIn('if (e.key !== "[" && e.key !== "]") return;', src)
        self.assertIn("<kbd>[</kbd> and <kbd>]</kbd> step through the pods", src)
        self.assertIn('aria-keyshortcuts="[ ]"', src)
        # Never in a text field: typing a bracket there types it.
        self.assertIn('closest("input, select, textarea, [contenteditable]")', src)

    def test_explain_cards_open_below_the_picker_row(self):
        self.assertIn('<div class="row tune-picks" data-tip-clear>', read("tune.js"))
        self.assertIn('el.closest("[data-tip-clear]")', read("learn.js"))


if __name__ == "__main__":
    unittest.main()
