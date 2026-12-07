"""Decision 154, the run-safety slice of the 11-26 critique.

1. Starting or ending a test moves nothing: the test bar lies over the header row instead of adding a
   row above the tabs (the pointer that pressed Run landed on Apply live).
2. While a test runs, what starts a test or changes gains is off, with the reason in its tip, and the
   server refuses gains too; ABORT, Esc and Hold to run stay live.
3. A button that moves a motor has its own style (a hazard-yellow token used for nothing else, a
   turning-arrow mark) and words that say what moves.
4. A hover card waits for the pointer to rest; none opens while a test runs.
5. Explain says what a control does on one fixed line, instead of a line under every control that
   pushed Tune's Run off the screen.
"""

import glob
import os
import re
import unittest
from unittest import mock

from slothtune import server

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def rule(css, selector):
    m = re.search(r"(?:^|\n)\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return m.group(1) if m else ""


def lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    a, b = lum(a), lum(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def themes(css):
    dark_at = css.index("@media (prefers-color-scheme: dark)")
    light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[:dark_at]))
    dark = dict(light)
    dark.update(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[dark_at:css.index("color-scheme: dark", dark_at)]))
    return light, dark


def moves_list(app):
    body = re.search(r"const MOVES = \[([^\]]*)\]", app).group(1)
    return re.findall(r'"(\w+)"', body)


class NothingMovesWhenATestStarts(unittest.TestCase):
    def setUp(self):
        self.css, self.app = read("style.css"), read("app.js")

    def test_the_bar_lies_over_the_header_row(self):
        r = rule(self.css, ".bar2 > .banner")
        for want in ("position: absolute", "bottom: 100%", "height: var(--top-h)", "flex-wrap: nowrap"):
            self.assertIn(want, r)
        self.assertNotIn("flex: 1 1 100%", r, "a row added above the tabs pushes the page down 60 px")
        self.assertIn(".bar2:has(> .banner:not([hidden])) { z-index: 11; }", self.css)
        self.assertRegex(rule(self.css, ".top"), r"z-index: 10;")

    def test_its_two_lines_fit_the_48px_header(self):
        word = int(re.search(r"line-height: (\d+)px", rule(self.css, ".banner-text b")).group(1))
        line = int(re.search(r"line-height: (\d+)px", rule(self.css, ".banner-text")).group(1))
        self.assertLessEqual(word + line, 44, "48 px header less the 4 px progress edge")
        self.assertIn("min-height: 44px", rule(self.css, ".banner > .abort"))

    def test_what_it_covers_is_out_of_reach(self):
        # Decision 157: and while ABORT's stop is held in the row's place.
        self.assertIn('const top = $(".top"), over = (running || stopped) && LAPTOP.matches, inert = over || !!top.dataset.modalInert || !!top.dataset.drawerInert;',
                      self.app)
        self.assertIn('const LAPTOP = window.matchMedia ? matchMedia("(min-width: 601px)")', self.app)


class OffWhileATestRuns(unittest.TestCase):
    def setUp(self):
        self.app, self.tune, self.sys = read("app.js"), read("tune.js"), read("systems.js")

    def test_tunes_run_and_gain_controls_lock(self):
        for bid in ("run", "apply", "revert", "auto", "try-practice"):
            tag = re.search(r'<button[^>]*id="%s"[^>]*>' % bid, self.tune).group(0)
            self.assertIn("data-test-lock", tag, bid)
        self.assertRegex(self.sys, r'<button[^>]*id="sys-autotune"[^>]*data-test-lock')
        self.assertRegex(self.sys, r'<button[^>]*id="sys-run"[^>]*data-needs-library')

    def test_every_robot_write_locks_but_the_deadman(self):
        # Decision 160: and a button whose own test is under way (App.whileRunning, data-run-held).
        self.assertIn('$$("[data-needs-library], [data-test-lock], [data-test-locked], [data-run-held]")', self.app)
        free = re.search(r'const TEST_FREE = "([^"]*)"', self.app).group(1)
        self.assertIn("#hold", free)
        for never in ("#abort", "#banner-abort", "#run", "#apply", "#sys-run"):
            self.assertNotIn(never + ",", free + ",")
        self.assertIn('b.dataset.tipNow = BUSY_WHY;', self.app, "the reason is in its tip")
        # Decision 160: refused beside the control (App.refuse), whether the bar or the button's own run locked it.
        self.assertIn('const b = e.target.closest && e.target.closest("[data-test-locked]");', self.app)
        self.assertIn("App.refuse(b, BUSY_WHY);", self.app)
        paint = self.app[self.app.index("function paintHeader("):self.app.index("async function pollLive(")]
        self.assertIn("App.busy = running;", paint)
        self.assertIn("paintTestLock();", paint)
        self.assertIn("[data-test-locked] { opacity: .45; cursor: not-allowed; }", read("style.css"))

    def test_abort_and_esc_stay_live(self):
        self.assertIn("if (testRunning() || (!open && !card && !e.defaultPrevented)) abortNow();", self.app)
        self.assertNotIn("data-test-lock", read("index.html"))

    def test_the_server_refuses_gains_mid_test(self):
        class Link:
            def __init__(self):
                self.calls = []

            def is_connected(self):
                return True

            def set_gains(self, values, reason=""):
                self.calls.append(values)
                return "Applied.", values

            def set_system_gains(self, values):
                self.calls.append(values)
                return "Applied."

        lk = Link()
        with mock.patch.object(server.S, "link", lk), mock.patch.object(server.S, "test_state", {"running": True}):
            r = server.api_gains({"values": {"Steer/kP": 0.02}})
            s = server.api_systems_gains({"values": {"Arm/kP": 1.0}})
        self.assertFalse(r["ok"])
        self.assertFalse(s["ok"])
        self.assertIn("A test is running", r["error"])
        self.assertEqual(lk.calls, [], "nothing reached the robot")
        with mock.patch.object(server.S, "link", lk), mock.patch.object(server.S, "test_state", {"running": False}):
            self.assertTrue(server.api_gains({"values": {"Steer/kP": 0.02}})["ok"])


class MotionHasItsOwnLook(unittest.TestCase):
    def setUp(self):
        self.css, self.app = read("style.css"), read("app.js")

    def test_the_token_reads_in_both_themes_and_is_its_own(self):
        for theme in themes(self.css):
            self.assertGreaterEqual(ratio(theme["--on-move"], theme["--move"]), 4.5)
            self.assertGreaterEqual(ratio(theme["--move-edge"], theme["--panel"]), 3.0, "the button's edge")
            self.assertGreaterEqual(ratio(theme["--move-edge"], theme["--bg"]), 3.0)
            for other in ("--accent", "--abort", "--bad", "--ok"):
                self.assertNotEqual(theme["--move"].lower(), theme[other].lower(), other)

    def test_only_motion_buttons_wear_it(self):
        flat = re.sub(r"/\*.*?\*/", "", self.css, flags=re.S)
        for m in re.finditer(r"([^{}]+)\{([^{}]*var\(--(?:move|on-move|move-edge|move-mark)\)[^{}]*)\}", flat):
            sel = m.group(1).strip()
            self.assertTrue(sel.startswith(".btn.moves"), sel)
        self.assertIn('.btn:not(.primary):not(.danger):not(.moves):not([aria-pressed="true"]):hover:not(:disabled)', self.css, "hover keeps the fill")
        self.assertIn("mask: var(--move-mark)", self.css, "a drawn mark, not a text glyph")

    def test_every_button_that_starts_a_motor_wears_it(self):
        moves = moves_list(self.app)
        for t in ("steer_step", "drive_step", "drive_ff", "slip", "spin", "straight", "maneuver", "system_step", "motor_test"):
            self.assertIn(t, moves)
        for t in ("capture", "sensors", "can_load", "controller", "system_limits", "system_home"):
            self.assertNotIn(t, moves, "moves no motor")
        checked = 0
        for path in glob.glob(os.path.join(WEB, "*.js")):
            src = read(os.path.basename(path))
            for m in re.finditer(r'runTest\("(\w+)"[^\n]*// needs-library: ([^\n]*)', src):
                if m.group(1) not in moves:
                    continue
                for ref in re.findall(r'#([\w-]+)|\[(data-[\w-]+)(?:="([^"]*)")?\]', m.group(2)):
                    bid, attr, val = ref
                    pat = r'<button class="btn[^"]*\bmoves\b[^"]*"[^>]*' + (
                        r'id="%s"' % re.escape(bid) if bid else re.escape(attr) + (r'="%s"' % re.escape(val) if val else ""))
                    self.assertRegex(src, pat, f"{os.path.basename(path)}: {m.group(0)[:60]}")
                    checked += 1
        self.assertGreaterEqual(checked, 5)
        # The ones a helper or a variable starts: Bring-up's motor runs, the auto-tuners, pieces.
        br = read("bringup.js")
        for attr in ("data-run", "data-one", "data-all"):
            self.assertRegex(br, r'<button class="btn[^"]*\bmoves\b[^"]*" %s=' % attr, attr)
        self.assertIn('class="btn ${o.target !== "practice" ? "moves" : "primary"}" id="at-start"', read("autotune.js"))
        for bid in ("sat-start", "pc-go"):
            self.assertRegex(read("systems.js"), r'class="btn moves" id="%s"' % bid)
        # Decision 160: "Run again: moves Arm" once a run of it shows, as Tune's Run.
        self.assertRegex(read("systems.js"), r'class="btn moves" id="sys-run"[^>]*>\$\{runLabel\(s\)\}')
        self.assertIn('function runLabel(s) { return `${last ? "Run again" : "Run"}: moves ${esc(s.name)}`; }', read("systems.js"))
        self.assertIn('id="g-run"', read("guide.js"))
        self.assertIn('${runCls(step.run.test)}" id="g-run"', read("guide.js"))
        self.assertIn('class="btn moves" id="nf-sweep"', read("calibrate.js"))

    def test_tunes_run_says_what_moves(self):
        tune = read("tune.js")
        words = re.search(r"function runWords\(\) \{(.*?)\n  \}", tune, re.S).group(1)
        for s in re.findall(r'"(Run[^"]*)"|`(Run[^`]*)`', words):
            s = s[0] or s[1]
            if s != "Run on the robot":
                self.assertRegex(s, r"^Run: (steers|spins|pushes|drives) ")
        self.assertIn('const runClass = "btn " + (target === "practice" ? "primary" : "moves");', tune)


class CardsWaitAndStayAwayDuringATest(unittest.TestCase):
    def setUp(self):
        self.src = read("learn.js")

    def test_hover_waits_and_leaving_cancels(self):
        ms = int(re.search(r"const HOVER_MS = (\d+), FOCUS_MS = (\d+);", self.src).group(1))
        focus = int(re.search(r"const HOVER_MS = (\d+), FOCUS_MS = (\d+);", self.src).group(2))
        self.assertTrue(400 <= ms <= 600, ms)
        self.assertLessEqual(focus, 200, "keyboard focus waits only briefly")
        over = self.src[self.src.index('document.addEventListener("mouseover", e => {\n    if (!touch()'):]
        over = over[:over.index("});")]
        self.assertIn("else showSoon(el, HOVER_MS);", over)
        self.assertIn("cancelShow();", over)
        self.assertNotRegex(over, r"if \(el !== anchor\) showFor\(el\)", "no card the instant the pointer crosses")
        self.assertIn("showSoon(el, FOCUS_MS)", self.src)

    def test_no_card_while_a_test_runs(self):
        # Decision 261: the one exception is the auto-tune panel's own cards (data-tip-live).
        self.assertIn('if (busy() && !live && !el.hasAttribute("data-test-locked")) return;', self.src)
        self.assertIn('if (busy()) { if (shown && shown !== "busy") hide(); return; }', self.src)
        self.assertIn("if (running && !App.busy && typeof Learn !== \"undefined\") Learn.hide();", read("app.js"))


class ExplainMovesNothing(unittest.TestCase):
    def test_one_fixed_line_not_a_line_under_every_control(self):
        src, css = read("learn.js"), read("style.css")
        self.assertNotIn("tipline", src)
        self.assertNotIn(".tipline", css)
        self.assertIn('xline.className = "explain-line";', src)
        # Decision 160: one label beside the control, fixed and out of the flow: still nothing moves.
        line = rule(css, ".explain-line")
        self.assertIn("position: fixed", line)
        self.assertIn("pointer-events: none", line)
        self.assertNotIn(":root:has(body.explain) { --explain-h:", css, "no strip at the foot any more")


if __name__ == "__main__":
    unittest.main()
