"""Decision 154, the technical audit: the Installers dialog keeps the keyboard's place while it works and
asks nothing of the internet until asked, and says a network failure in plain words; placeholders pass
4.5:1; summaries and terms are big enough to hit; Tune's plot scrubs under a finger; the inline widths
became classes; the row edge means only "this row"."""

import os
import re
import socket
import ssl
import threading
import unittest
import urllib.error

from slothtune import installers as I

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
    css = read("style.css")
    dark_at = css.index("@media (prefers-color-scheme: dark)")
    light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[:dark_at]))
    dark = dict(light)
    dark.update(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[dark_at:css.index("color-scheme: dark;", dark_at)]))
    return light, dark


def rules(css, selector_start):
    """Every top-level rule body whose selector starts with ``selector_start``."""
    return [m.group(2) for m in re.finditer(r"(?m)^([^{}\n]*)\{([^}]*)\}", css) if m.group(1).strip().startswith(selector_start)]


# ------------------------------------------------------------------------------------- installers


class PlainNetworkErrors(unittest.TestCase):
    """Fake exceptions only: nothing here reaches the internet."""

    def plain(self, e):
        msg, raw = I.plain_error(e)
        self.assertNotIn("urlopen", msg)
        self.assertNotIn("CERTIFICATE_VERIFY_FAILED", msg)
        return msg, raw

    def test_a_certificate_failure(self):
        e = urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"))
        msg, raw = self.plain(e)
        self.assertIn("certificate", msg)
        self.assertIn("another network", msg)
        self.assertIn("CERTIFICATE_VERIFY_FAILED", raw)
        # The text alone (a proxy's wrapped error) says the same.
        self.assertEqual(self.plain(OSError("<urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] x>"))[0], msg)

    def test_no_name_lookup_is_no_internet(self):
        msg, raw = self.plain(urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")))
        self.assertIn("not seem to be on the internet", msg)
        self.assertIn("getaddrinfo failed", raw)

    def test_a_timeout(self):
        self.assertIn("too long", self.plain(urllib.error.URLError(TimeoutError("timed out")))[0])
        self.assertIn("too long", self.plain(socket.timeout("timed out"))[0])

    def test_refused_and_unreachable(self):
        self.assertIn("refused the connection", self.plain(urllib.error.URLError(ConnectionRefusedError(10061, "refused")))[0])
        self.assertIn("no internet connection", self.plain(urllib.error.URLError(OSError(10051, "A socket operation was attempted to an unreachable network")))[0])
        self.assertIn("no internet connection", self.plain(urllib.error.URLError(OSError(101, "Network is unreachable")))[0])

    def test_a_publisher_saying_no(self):
        import email.message

        busy = urllib.error.HTTPError("https://api.github.com/x", 403, "rate limit exceeded", email.message.Message(), None)
        self.assertIn("Wait an hour", self.plain(busy)[0])
        down = urllib.error.HTTPError("https://x", 503, "Service Unavailable", email.message.Message(), None)
        self.assertIn("having trouble", self.plain(down)[0])

    def test_its_own_messages_stay_as_they_are(self):
        msg, raw = I.plain_error(IOError("f.zip: 10 of 20 bytes arrived. Make the zip again to finish it."))
        self.assertEqual(msg, "f.zip: 10 of 20 bytes arrived. Make the zip again to finish it.")
        self.assertEqual(raw, "")

    def test_the_job_says_it_plainly_with_the_raw_text_as_details(self):
        class NoCert:
            def json(self, url):
                raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"))

        job = I.Job(web=NoCert())
        self.assertTrue(job.start(2026, [], make=False))
        job.thread.join(10)
        v = job.view()
        self.assertEqual(v["stage"], "error")
        self.assertIn("certificate check failed", v["message"])
        self.assertNotIn("urlopen", v["message"])
        self.assertIn("CERTIFICATE_VERIFY_FAILED", v["detail"])


class InstallersDialog(unittest.TestCase):
    def setUp(self):
        self.src = read("installers.js")

    def test_opening_it_checks_nothing_until_asked(self):
        body = self.src[self.src.index("async function open()"):self.src.index("return { open };")]
        self.assertNotIn("/api/installers/check", body)
        self.assertIn('on("#in-check", () => start("/api/installers/check"));', self.src)
        self.assertIn("Not checked yet.", self.src)

    def test_while_it_works_only_the_text_and_bar_change(self):
        self.assertIn('if (busy && now === shape && $("#in-now", box)) {', self.src)
        self.assertIn('$("#in-now", box).innerHTML = nowLine(v);', self.src)
        self.assertIn('$("#in-bar", box).style.width = pct.toFixed(1) + "%";', self.src)
        busy = self.src[self.src.index('if (busy && now === shape'):]
        self.assertLess(busy.index("return;"), busy.index("box.innerHTML ="), "the partial update returns before a redraw")

    def test_a_redraw_keeps_focus_in_the_box_and_shows_details(self):
        self.assertIn("if (had !== null && !box.contains(document.activeElement)) {", self.src)
        self.assertIn('class="small muted inst-detail">Details:', self.src)

    def test_closing_a_dialog_falls_back_when_its_opener_is_hidden_or_gone(self):
        src = read("app.js")
        body = src[src.index("  closeModal() {"):src.index("  /** Shows a tab.")]
        self.assertIn("el.getClientRects().length > 0", body)
        self.assertIn("const to = [back, again, home].find(can);", body)
        self.assertIn("modalHome = disclosureOf(modalOpener);", src)
        fn = src[src.index("function disclosureOf(el)"):]
        self.assertIn('document.querySelector(`[aria-controls="${CSS.escape(p.id)}"]`)', fn[:fn.index("\n}\n")])
        # Installers sits in the Help menu, which Help controls: the fallback finds Help.
        html = read("index.html")
        self.assertRegex(html, r'aria-controls="help-list"[\s\S]*<div id="help-list"[^>]*>\s*<button id="lessons"[^>]*>[^<]*</button>\s*<button id="installers"')


# ------------------------------------------------------------------------------------- the sheet


class Placeholders(unittest.TestCase):
    def test_a_placeholder_passes_4_5_in_both_themes(self):
        css = read("style.css")
        self.assertIn("::placeholder { color: var(--muted); opacity: 1; }", css)
        for name, t in zip(("light", "dark"), tokens()):
            self.assertGreaterEqual(ratio(t["--muted"], t["--panel"]), 4.5, name)


class TargetSizes(unittest.TestCase):
    def setUp(self):
        self.css = read("style.css")

    def test_a_summary_is_24_px_and_44_for_a_finger(self):
        self.assertIn("details > summary { cursor: pointer; font-weight: 600; min-height: 24px; }", self.css)
        coarse = self.css[self.css.index("@media (pointer: coarse) {"):]
        coarse = coarse[:coarse.index("\n}\n")]
        self.assertIn("details > summary, details.howto > summary { min-height: 44px; padding-block: 10px; }", coarse)
        self.assertIn(".term[tabindex] { display: inline-block; min-height: 24px; min-width: 24px;", coarse)


class PlotUnderAFinger(unittest.TestCase):
    def test_sideways_scrubs_and_up_or_down_scrolls(self):
        self.assertRegex(read("style.css"), r"canvas\.plot \{[^}]*touch-action: pan-y;")
        src = read("plot.js")
        self.assertIn("canvas.setPointerCapture(e.pointerId)", src)
        # Decision 323: lifting the finger still lets go first; a sideways drag now measures a span
        # (test_plot_measure_323), and a tap pins the cursor.
        self.assertIn('canvas.addEventListener("pointerup", e => {\n      release(e);', src.replace("\r\n", "\n"))
        self.assertIn('canvas.addEventListener("pointercancel", e => {', src)


class InlineStyles(unittest.TestCase):
    # The files this pass cleaned (motors.js, trouble.js and app.js are other branches' this round).
    CLEANED = ("calibrate.js", "wiring.js", "systems.js", "battery.js", "bringup.js", "camera.js",
               "controllers.js", "howto.js", "leds.js", "parts.js", "runs.js")

    def test_a_row_does_not_say_it_wraps_again(self):
        for name in self.CLEANED:
            src = read(name)
            bad = re.findall(r'<div class="row[^"]*"[^<>]*style="[^"]*flex-wrap:wrap', src)
            self.assertEqual(bad, [], name)

    def test_field_widths_are_classes_defined_once(self):
        css = read("style.css")
        used = set()
        for name in self.CLEANED:
            src = read(name)
            self.assertIsNone(re.search(r'<input[^<>]*style="width:[\d.]+em"', src), name)
            used.update(re.findall(r'class="(?:[^"]*\s)?(in-\d(?:-5)?)\b', src))
        self.assertGreaterEqual(len(used), 6)
        for c in used:
            self.assertEqual(len(re.findall(r"input\." + re.escape(c) + r" \{", css)), 1, c)
        # Last in the sheet, so a container's own width (.gain input: 100%) does not win over it.
        self.assertGreater(css.index("input.in-6 {"), css.index(".sys-gains input {"))
        self.assertGreater(css.index("input.in-6 {"), css.index(".gain input {"))


class OneMeaningForTheEdge(unittest.TestCase):
    def test_notes_and_cards_have_no_row_edge(self):
        css = read("style.css")
        for sel in (".callout", ".learn-tip {", ".ts-note", ".need-where", ".next-step"):
            for body in rules(css, sel):
                self.assertNotIn("--mark-w", body, sel)
        # Decision 160: the open job is "you are here", one style with the stage bar's: a tint and a full ring.
        self.assertIn(".rail-item.on { background: var(--here-bg); border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }", css)

    def test_the_tinted_notes_keep_their_text_readable(self):
        for name, t in zip(("light", "dark"), tokens()):
            for bg in ("--bg", "--bad-bg", "--ok-bg", "--warn-bg", "--info-bg"):
                self.assertGreaterEqual(ratio(t["--ink"], t[bg]), 4.5, f"{name} ink on {bg}")
            self.assertGreaterEqual(ratio(t["--muted"], t["--warn-bg"]), 4.5, f"{name} details line")


if __name__ == "__main__":
    unittest.main()
