"""Decision 151: a running test owns a full-width row directly under the header, not the 12 px
two-line strip beside the tabs. The state word is 20 px, Hold to run and the row's ABORT are 44 px,
how far the test has got (and roughly how long is left) shows beside them, and the deadman keeps
every rule it had: it lets go on blur, a hidden page or a lost pointer, and no key can hold it."""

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


def rule(css, selector):
    """The declarations of the first rule whose selector is exactly this one."""
    m = re.search(r"(?:^|\n)\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return m.group(1) if m else ""


class TestBarTest(unittest.TestCase):
    def setUp(self):
        self.html, self.css, self.app = read("index.html"), read("style.css"), read("app.js")

    def test_the_row_comes_first_in_the_bar_and_spans_it(self):
        bar = self.html[self.html.index('<div class="bar2">'):self.html.index("<main>")]
        self.assertLess(bar.index('id="banner"'), bar.index('<nav class="tabs"'),
                        "the test's row sits directly under the header, above the tabs")
        # Decision 154: on a laptop it spans the full width over the header row, not a row of its own.
        self.assertIn("left: 0; right: 0; bottom: 100%; height: var(--top-h);", rule(self.css, ".bar2 > .banner"))

    def test_the_old_strip_beside_the_tabs_is_gone(self):
        self.assertNotIn(".bar2 > .banner .banner-text", self.css)
        self.assertNotIn(".bar2:has(> #banner", self.css, "the tabs no longer give up their tools to the strip")
        self.assertNotRegex(self.css, r"\.hold\s*\{[^}]*height:\s*30px")

    def test_sizes_read_from_arms_length(self):
        self.assertIn("font-size: 20px", rule(self.css, ".banner-text b"))
        self.assertIn("min-height: 44px", rule(self.css, ".banner .hold"))
        self.assertIn("min-height: 44px", rule(self.css, ".banner > .abort"))
        for sel in (".banner-text", ".banner-hint", ".banner-left"):
            self.assertIn("font-size: 14px", rule(self.css, sel), sel)

    def test_the_rows_abort_is_the_same_abort(self):
        self.assertRegex(self.html, r'<button id="banner-abort" class="abort"[^>]*aria-keyshortcuts="Escape"')
        self.assertIn('for (const b of ["#abort", "#abort-pin", "#banner-abort"]) $(b).onclick = () => abortNow();',
                      self.app)

    def test_time_left_is_outside_the_live_region(self):
        status = re.search(r'<div class="banner-text" role="status"[^>]*>(.*?)</div>', self.html).group(1)
        self.assertNotIn("banner-left", status, "a line that changes every second must not be announced")
        self.assertIn('<span id="banner-left"', self.html)

    def test_time_left_counts_only_running_time(self):
        fn = self.app[self.app.index("function timeLeft("):]
        fn = fn[:fn.index("\n}\n")]
        self.assertIn('if (state === "RUNNING") runClock.ms += now - runClock.at;', fn)
        self.assertIn("p >= 0.05", fn, "no guess before 5%")
        self.assertIn("if (!running) runClock = null;", self.app)

    def test_the_deadman_keeps_every_way_to_let_go(self):
        self.assertIn('["pointerup", "pointercancel", "lostpointercapture"].forEach(ev => $("#hold").addEventListener(ev, releaseDeadman));',
                      self.app)
        self.assertIn('window.addEventListener("blur", releaseDeadman);', self.app)
        self.assertIn('document.addEventListener("visibilitychange", () => { if (document.hidden) releaseDeadman(); });',
                      self.app)
        self.assertNotRegex(self.app, r'\$\("#hold"\)\.addEventListener\("key', "never held by a key (SPACE is the DS E-STOP)")

    def test_on_a_phone_the_row_sticks_on_top_and_abort_stays_pinned(self):
        phone = self.css[self.css.index("@media (max-width: 600px) {\n  :root { --abort-h"):]
        phone = phone[:phone.index("\n}\n")]
        self.assertIn(".banner { position: sticky; top: 0;", phone)
        self.assertIn(".banner > .abort { display: none; }", phone, "the pinned bar is the phone's ABORT")
        self.assertIn(".banner-hold { flex: 1 1 100%; min-width: 0;", phone, "the hold group wraps inside 390 px")

    def test_ink_reads_on_both_tints_in_both_themes(self):
        dark_at = self.css.index("@media (prefers-color-scheme: dark)")
        light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", self.css[:dark_at]))
        dark = dict(light)
        dark.update(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b",
                               self.css[dark_at:self.css.index("color-scheme: dark", dark_at)]))
        for theme in (light, dark):
            for bg in ("--info-bg", "--warn-bg"):
                self.assertGreaterEqual(ratio(theme["--ink"], theme[bg]), 4.5, bg)
            self.assertGreaterEqual(ratio(theme["--on-abort"], theme["--abort"]), 4.5)

    def test_the_time_left_has_a_tip(self):
        self.assertIn('"banner.left": [', read("tips.js"))


if __name__ == "__main__":
    unittest.main()
