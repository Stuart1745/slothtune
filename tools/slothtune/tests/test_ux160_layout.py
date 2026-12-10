"""Decision 160, the layout slice of the 11-27 re-score.

* Every region that scrolls inside the screen says so: its foot fades while there is more below
  (scroll-driven, gone at the end, none when it fits) and its scrollbar is thin, themed and plain on
  hover or focus. The Wiring map lays its boxes out for the height it has, so its fifth row shows.
* The empty half of a 1920 px screen: Tune before its first run shows what a run's graph shows (the
  step response drawing); Calibrate and Design check show their next job beside the open one.
* "You are here" is one style (the accent tint and a 2 px accent ring) on the stage bar, a rail's
  open job, the Guide's step, Day's stage and Systems' mechanism; a chosen option (a segment, a
  pressed toggle) is the solid accent. The Guide no longer marks a stage as well as itself.
* 320 px reflow: a wide select, a label around one and a verdict chip wrap instead of widening the page.
* Phones: the test picker is one switch, Where / voltage / mode lead the chips, 44 px for every
  control a finger presses. 200% zoom: the header is two rows with ABORT on the first, and the stage
  bar wraps. The app's mark stays when its name gives way. Explain's line is a label next to the
  control, never over ABORT or a graph, and gone while a test runs.
"""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def rule(css, selector):
    m = re.search(r"(?:^|\n)\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return m.group(1) if m else ""


def block(src, start, end="\n  }\n"):
    i = src.index(start)
    return src[i:src.index(end, i)]


def lum(h):
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    a, b = lum(a), lum(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def mix(a, b, t):
    """color-mix(in srgb, a t, b)."""
    pa = [int(a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    pb = [int(b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x * t + y * (1 - t)):02x}" for x, y in zip(pa, pb))


def themes(css):
    dark_at = css.index("@media (prefers-color-scheme: dark)")
    light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[:dark_at]))
    dark = dict(light)
    dark.update(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[dark_at:css.index("\n}\n", dark_at)]))
    return light, dark


CSS = read("style.css")
_AT = CSS.find("@supports (animation-timeline: scroll()) {\n  :where(")
CUE = CSS[_AT:CSS.index("\n}\n", _AT)] if _AT >= 0 else ""


class EveryScrollRegionSaysSo(unittest.TestCase):
    def test_the_clipped_regions_of_the_rescore_have_the_cue(self):
        # Guide rail 871/630, Bring-up rail 657/630, Systems 805/550, Live 1143/632, Wiring map 564/401.
        for sel in (".rail-panel", ".job-area > *", "#gbody", ".sys-cols > .panel", "#tab-live > .grid2 > .stack",
                    ".schematic-wrap", ".tune-col", ".day-stages", ".runs2 > .runs-saved > .tblwrap", ".ts-run > *"):
            self.assertIn(sel, CUE, sel)

    def test_the_fade_is_tied_to_the_regions_own_scroll(self):
        self.assertIn("animation: more-below linear both; animation-timeline: scroll(self);", CUE)
        frames = CSS[CSS.index("@keyframes more-below {"):]
        frames = frames[:frames.index("\n}\n")]
        self.assertIn("from, 97% { mask-image: linear-gradient(#000 calc(100% - 32px), transparent), linear-gradient(#000, #000); }", frames)
        self.assertIn("to { mask-image: none; }", frames, "scrolled to the end, no fade")
        # The scrollbar's strip never fades; :where() keeps a section's own .flash animation winning.
        self.assertIn("mask-size: 100% 100%, 14px 100%; mask-position: 0 0, 100% 0;", CSS)
        self.assertIn("@supports (animation-timeline: scroll()) {\n  :where(", CSS)

    def test_the_scrollbar_is_themed_and_plain_on_hover_and_focus(self):
        self.assertIn("scrollbar-width: thin; scrollbar-color: var(--rule) transparent;", CSS)
        self.assertRegex(CSS, r":is\(:hover, :focus-within\) \{\n  scrollbar-color: var\(--edge\) transparent;")

    def test_one_cue_not_a_systems_only_one(self):
        self.assertNotIn("sys-more", CSS)
        self.assertNotIn(".sys-cols > .panel::after", CSS)

    def test_the_wiring_map_lays_out_for_the_height_it_has(self):
        w = read("wiring.js")
        fit = block(w, "  function fitDrawing(svg, H, W) {")
        self.assertIn("const room = Math.floor(svg.getBoundingClientRect().height + max - used);", fit)
        self.assertIn("Math.max(0.7, room0 / H)", fit, "never under 70%")
        self.assertIn("svg._fitting", fit, "a new room repaints once, never in a loop")
        paint = block(w, "  function paint() {")
        self.assertIn("for (let per = fits + 1; room > 0 && scaleOf(best) < 1 && per <= longest; per++)", paint)
        self.assertIn("JSON.stringify([W, best.perRow,", paint, "a new layout redraws")

    def test_the_device_card_is_not_inside_a_masked_section(self):
        w = read("wiring.js")
        self.assertNotIn('<div id="w-card"', w)
        self.assertIn("document.body.appendChild(card);", w)
        self.assertNotIn('$("#w-card", root)', w)


class NoEmptyHalfAt1920(unittest.TestCase):
    def test_tune_shows_what_a_run_shows_before_the_first_run(self):
        t = read("tune.js")
        self.assertIn("const STEP = Learn.L.step_response;", t)
        empty = t[t.index('<div id="empty-run" class="empty-state">'):]
        self.assertIn("${stepFig}</div>", empty[:empty.index("<!-- Decision 157")])
        self.assertIn("height: max(160px, calc(var(--work-h) - 330px));", rule(CSS, ".tune-empty-fig img"))

    def test_calibrate_and_design_check_pair_their_next_job(self):
        self.assertIn('data-jobs="calibrate" data-pair>', read("calibrate.js"))
        self.assertIn('data-jobs="bringup" data-pair>', read("bringup.js"))
        h = read("howto.js")
        # Decision 204: and only a section of the same stage's work (Mass and inertia never pairs with Camera lens).
        # Stuart 12-09: a section that needs the whole width (the Field map) says data-solo and never pairs.
        self.assertIn('const pair = wrap.hasAttribute("data-pair") && !sec.hasAttribute("data-solo") ? secs.slice(secs.indexOf(sec) + 1).find(s => !s.hidden && !s.hasAttribute("data-solo") && part(s) === part(sec)) : null;', h)
        wide = CSS[CSS.index("@media (min-width: 1600px) {\n  .jobs[data-pair]"):]
        wide = wide[:wide.index("\n}\n")]
        self.assertIn(":not(:has(> .job-side:not([hidden])))", wide, "only with the how-to off")
        self.assertIn("> .job-area > .job-off.job-pair { display: grid; }", wide)


class OneYouAreHere(unittest.TestCase):
    def test_the_stage_bar_has_one_location_signal(self):
        on = rule(CSS, ".tabs button.on")
        self.assertIn("background: var(--here-bg); border-color: var(--accent); color: var(--ink);", on)
        self.assertNotIn("--seg-on", on)
        self.assertNotIn(".stage.open::after", CSS, "no blue rail under the stage")
        # The open stage's number disc is blue again (Stuart 12-09: a different color, so a stage's tools
        # read as its parts): it is the tie to the tray, which wears the same disc, not a third "here".
        # The one location signal stays the tool showing (.on).
        self.assertIn(".tabs .stage-tools .tray-h .sn, .tabs .stage.open .stage-b .sn { background: var(--accent)", CSS)
        # The stage is tinted only while one of its tools shows: never on Day, the Guide, Live or Runs.
        self.assertIn(".tabs:has(.stage-tools.open button.on) .stage.open .stage-b { background: var(--here-bg); }", CSS)

    def test_rail_guide_day_and_systems_share_it(self):
        here = "background: var(--here-bg); border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent);"
        for sel in (".rail-item.on", ".sys-mech.on", ".day-stage-b.on"):
            self.assertIn(here, rule(CSS, sel), sel)

    def test_a_chosen_option_is_the_solid_accent(self):
        for sel in (".seg button.on", ".steps button.on", '.btn[aria-pressed="true"]', ".sym-cats li button.on", ".lights-dev.on"):
            r = rule(CSS, sel)
            self.assertIn("background: var(--accent)", r, sel)
            self.assertIn("color: var(--accent-ink)", r, sel)

    def test_contrast_in_both_themes(self):
        for name, t in zip(("light", "dark"), themes(CSS)):
            here = mix(t["--accent"], t["--panel"], 0.16)
            self.assertGreaterEqual(ratio(t["--ink"], here), 4.5, name)
            self.assertGreaterEqual(ratio(t["--muted"], here), 4.5, name + " a rail's muted line")
            self.assertGreaterEqual(ratio(t["--accent"], here), 3, name + " the ring on the tint")
            for bg in ("--seg", "--bg", "--panel"):
                self.assertGreaterEqual(ratio(t["--accent"], t[bg]), 3, f"{name} ring on {bg}")
            self.assertGreaterEqual(ratio(t["--accent-ink"], t["--accent"]), 4.5, name + " chosen text")
            self.assertGreaterEqual(ratio(t["--accent"], t["--seg"]), 3, name + " chosen fill beside --seg")


class ReflowsAt320(unittest.TestCase):
    def test_wide_controls_shrink_and_wrap(self):
        self.assertIn("select { max-width: 100%; }", CSS)
        self.assertIn(".row > label, .row > .row { max-width: 100%; min-width: 0; }", CSS)
        self.assertIn(".gain { grid-template-columns: minmax(0, 1fr); }", CSS)
        self.assertIn(".chip.verdict { white-space: normal; max-width: 100%; }", CSS)


class Phones(unittest.TestCase):
    def test_the_test_picker_is_one_switch(self):
        narrow = CSS[CSS.index("@media (max-width: 900px) {\n  .tune-picks #loopseg"):]
        narrow = narrow[:narrow.index("\n}\n")]
        # Decision 207: one joined switch at every width (the base rule); a phone stretches it full width.
        self.assertIn(".tune-picks #loopseg { grid-auto-flow: column;", CSS)
        self.assertIn("gap: 0; border: 1px solid var(--edge); border-radius: 10px; overflow: hidden; }", CSS)
        self.assertIn("grid-auto-columns: minmax(0, 1fr);", narrow)
        self.assertIn("flex: 1 1 100%;", narrow)

    def test_the_mode_chip_follows_where_and_the_voltage(self):
        order = dict(re.findall(r"\.chips > (#[\w-]+) \{ order: (-?\d+); \}", CSS))
        self.assertLess(int(order["#env-chip"]), int(order["#bus-chip"]))
        self.assertLess(int(order["#bus-chip"]), int(order["#mode-chip"]))
        self.assertLess(int(order["#mode-chip"]), -1, "before any chip with news")

    def test_44_px_for_a_finger(self):
        coarse = CSS[CSS.index("@media (pointer: coarse) {"):]
        coarse = coarse[:coarse.index("\n}\n")]
        for sel in (".btn.small", "button.chip", ".chips > .chip", ".rail-item", ".sys-mech", ".day-stage-b", ".ts-step > button"):
            self.assertIn(sel, coarse[coarse.index("/* Decision 160"):], sel)
        self.assertIn("{ min-height: 44px; }", coarse[coarse.index("/* Decision 160"):])
        self.assertNotIn("min-height: 36px", coarse)
        self.assertNotIn("min-height: 32px", coarse)


class ZoomAndIdentity(unittest.TestCase):
    def test_abort_keeps_the_first_row(self):
        mid = CSS[CSS.index("@media (min-width: 601px) and (max-width: 1100px) {\n  .top {"):]
        mid = mid[:mid.index("\n}\n")]
        self.assertIn(".top > #abort { grid-area: 1 / 6; }", mid)
        self.assertIn(".top > .chips { grid-area: 2 / 1 / 3 / -1; }", mid)
        app = read("app.js")
        self.assertIn('matchMedia("(min-width: 601px) and (max-width: 1100px)")', app)
        self.assertIn('...(TWO_ROW.matches ? [] : [$("#explain"), $("#abort")])', block(app, "function headerWraps() {", "\n}\n"))

    def test_the_stage_bar_wraps_when_zoomed(self):
        z = CSS[CSS.index("@media (min-width: 601px) and (max-width: 800px) {\n  .tabs"):]
        self.assertIn(".tabs { flex-wrap: wrap; row-gap: 4px; overflow-x: visible; }", z[:z.index("\n}\n")])

    def test_the_mark_stays_when_the_name_gives_way(self):
        laptop = CSS[CSS.index("@media (max-width: 1700px) {\n  /* Kept for screen readers"):]
        laptop = laptop[:laptop.index("\n}\n")]
        self.assertIn(".brand-t {", laptop)
        self.assertNotIn(".brand {", laptop)
        self.assertIn('<picture class="brand-mark">', read("index.html"))


class ExplainBesideTheControl(unittest.TestCase):
    def setUp(self):
        self.learn = read("learn.js")

    def test_the_label_sits_by_the_control(self):
        place = block(self.learn, "  function placeLine(el) {")
        self.assertIn("[r.bottom + 6, r.top - h - 6].find(clear)", place, "under it, else over it")
        self.assertIn("if (top == null) { hideLine(); return; }", place, "no clear place: no label")
        self.assertIn('const AVOID = "#abort, #abort-pin, #banner-abort, canvas.plot";', self.learn)
        self.assertIn("placeLine(el);", block(self.learn, "  function explainFor(el) {"))

    def test_gone_while_a_test_runs(self):
        place = block(self.learn, "  function placeLine(el) {")
        # Decision 261: except the auto-tune panel's own lines (data-tip-live), read while its rounds run.
        self.assertIn('if (busy() && !el.hasAttribute("data-tip-live") && !el.hasAttribute("data-test-locked")) { hideLine(); return; }', place)
        self.assertIn("return { L, UNITS, open, showAt, hide: hideAll,", self.learn, "a test starting hides it (app.js Learn.hide)")

    def test_no_layout_change(self):
        self.assertNotIn("--explain-h: 34px", CSS)
        self.assertNotIn("--explain-h: 52px", CSS)
        self.assertNotIn("body.explain .learn-drawer", CSS)
        self.assertIn("position: fixed; left: 0; top: 0;", rule(CSS, ".explain-line"))


if __name__ == "__main__":
    unittest.main()
