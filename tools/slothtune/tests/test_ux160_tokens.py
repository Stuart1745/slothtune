"""Decision 160 (the 11-27 re-score), the tokens slice, and decision 162.

* A warning is orange, never the hazard yellow that means "this moves a motor": in dark mode the two
  were 6 degrees of hue apart. Every warn pair keeps 4.5:1, and the operator's joystick color, once
  orange too, is pink.
* Shadows and the dialog's scrim are tokens with dark values; FIRST's drawing marks and the PDH
  plot's fifth line read tokens, not copies.
* A plot keeps its canvas bitmap when its size has not changed; a read already on its way is shared;
  the robot log is asked once when the Troubleshoot list opens.
* Jargon says what it means where a student meets it; "Where" is the one name for where the robot is.
* The simulator says it has no heat or current data instead of drawing empty bars.
* No card inside a card; running text stops at 65ch; each heading level has its own size.
"""

import json
import math
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")
TOOL = os.path.dirname(HERE)


def read(name, base=WEB):
    with open(os.path.join(base, name), encoding="utf-8") as fh:
        return fh.read()


def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgb(h):
    h = h.lstrip("#")
    return [lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)]


def ratio(a, b):
    la, lb = [0.2126 * r + 0.7152 * g + 0.0722 * bl for r, g, bl in (rgb(a), rgb(b))]
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def hue(h):
    """OKLCH hue in degrees."""
    r, g, b = rgb(h)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return math.degrees(math.atan2(bb, a)) % 360


def hue_gap(a, b):
    d = abs(hue(a) - hue(b)) % 360
    return min(d, 360 - d)


def tokens():
    # "color-scheme: dark;" with its semicolon: the media query's own "(prefers-color-scheme: dark)" would end
    # the dark block before it starts.
    css = read("style.css")
    dark_at = css.index("@media (prefers-color-scheme: dark)")
    light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[:dark_at]))
    dark = dict(light)
    dark.update(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[dark_at:css.index("color-scheme: dark;", dark_at)]))
    return light, dark


class WarningIsOrange(unittest.TestCase):
    def test_warn_is_far_from_the_motion_yellow_in_both_themes(self):
        for name, t in zip(("light", "dark"), tokens()):
            gap = hue_gap(t["--warn"], t["--move"])
            self.assertGreaterEqual(gap, 30, f"{name}: --warn is {gap:.0f} degrees of hue from --move")
            # Orange: between red (about 30 degrees OKLCH) and the yellow (about 90).
            self.assertTrue(40 <= hue(t["--warn"]) <= 60, f"{name}: --warn hue {hue(t['--warn']):.0f}")

    def test_every_warn_pair_reads(self):
        for name, t in zip(("light", "dark"), tokens()):
            for fg, bg in (("--warn", "--warn-bg"), ("--warn", "--panel"), ("--warn", "--bg"), ("--ink", "--warn-bg"),
                           ("--muted", "--warn-bg"), ("--on-state", "--warn")):
                r = ratio(t[fg], t[bg])
                self.assertGreaterEqual(r, 4.5, f"{name}: {fg} on {bg} is {r:.2f}:1")

    def test_the_operators_color_is_no_longer_a_warning(self):
        for name, t in zip(("light", "dark"), tokens()):
            self.assertGreaterEqual(hue_gap(t["--operator"], t["--warn"]), 50, name)
            self.assertGreaterEqual(ratio(t["--operator"], t["--panel"]), 4.5, name)
            self.assertGreaterEqual(ratio(t["--on-state"], t["--operator"]), 4.5, f"{name}: a pressed button's label")
        self.assertIn("presses light pink.", read("controllers.js"))
        self.assertNotIn("presses light orange", read("controllers.js"))

    def test_no_words_call_the_warning_amber_or_yellow(self):
        for f in ("tips.js", "guide.js", "motors.js"):
            self.assertNotRegex(read(f), r"\b[Aa]mber\b", f)
        self.assertNotIn("red and yellow item", read("guide.js"))
        self.assertNotIn("yellow ones are worth a look", read("tips.js"))


class ColorsAreTokens(unittest.TestCase):
    def test_shadows_and_the_scrim(self):
        css = read("style.css")
        dark_at = css.index("@media (prefers-color-scheme: dark)")
        dark = css[dark_at:css.index("color-scheme: dark;", dark_at)]
        for tok in ("--shadow-tone", "--shadow-1", "--shadow-2", "--scrim"):
            self.assertIn(tok + ":", css[:dark_at], tok)
        for tok in ("--shadow-tone", "--scrim"):
            self.assertIn(tok + ":", dark, f"{tok} has a dark value")
        # A literal black is left only in the token definitions and on the LEDs (physical objects).
        for m in re.finditer(r"rgba\(0,\s*0,\s*0", css):
            nl = chr(10)
            line = css[css.rindex(nl, 0, m.start()) + 1:css.index(nl, m.start())]
            rule = css[css.rfind("}", 0, css.rfind("{", 0, m.start())) + 1:m.start()]
            self.assertTrue(re.search(r"--(shadow-tone|scrim):", line) or "led" in rule, line)
        self.assertIn(".modal { position: fixed; inset: 0; background: var(--scrim);", css)

    def test_drawing_marks_and_plot_lines_read_tokens(self):
        src = read("frcmap.js")
        color = re.search(r"const COLOR = \{([^}]*)\}", src).group(1)
        self.assertNotRegex(color, r"#[0-9a-fA-F]{3,6}")
        for tok in ("--paper-bad", "--paper-warn", "--paper-ok", "--paper-here"):
            self.assertIn(f"var({tok})", color)
        self.assertIn("--paper-warn: #", read("style.css"))
        self.assertNotIn("#d660a8", read("wiring.js"))
        self.assertIn('"--s4"', read("wiring.js"))


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PlotKeepsItsBitmap(unittest.TestCase):
    PROBE = r"""
const fs = require("fs");
global.window = { devicePixelRatio: 1.5 };
global.document = { documentElement: {}, createElement: () => ({ style: {}, classList: { add() {}, toggle() {} }, appendChild() {}, after() {} }) };
global.getComputedStyle = () => ({ getPropertyValue: () => "#123456" });
global.matchMedia = () => ({ matches: false, addEventListener() {} });
let sets = 0, w = 0, h = 0, transforms = [];
const g = new Proxy({}, { get: (t, k) => k === "measureText" ? (s => ({ width: String(s).length * 7 }))
  : k === "setTransform" ? ((...a) => transforms.push(a.join(","))) : (k in t ? t[k] : () => {}), set: (t, k, v) => { t[k] = v; return true; } });
const canvas = { clientWidth: 600, clientHeight: 300, getContext: () => g, after() {}, addEventListener() {},
  parentElement: { appendChild() {}, querySelector: () => null }, closest: () => null,
  get width() { return w; }, set width(v) { sets++; w = v; }, get height() { return h; }, set height(v) { sets++; h = v; } };
eval(fs.readFileSync(PATH, "utf8") + "\nglobalThis.Plot = Plot;");
const opts = { series: [{ x: [0, 1, 2, 3], y: [0, 1, 0, 1] }], xlabel: "s" };
for (let i = 0; i < 5; i++) { try { Plot.draw(canvas, opts); } catch (e) { /* past the bitmap */ } }
const first = sets;
canvas.clientWidth = 700;
try { Plot.draw(canvas, opts); } catch (e) { /* past the bitmap */ }
console.log(JSON.stringify({ first, after: sets, w, transforms: [...new Set(transforms)] }));
"""

    def test_five_draws_size_the_bitmap_once(self):
        out = subprocess.run(["node", "-e", self.PROBE.replace("PATH", json.dumps(os.path.join(WEB, "plot.js")))],
                             capture_output=True, text=True, timeout=30, check=True).stdout.strip()
        r = json.loads(out.splitlines()[-1])
        self.assertEqual(r["first"], 2, "width and height once, for five draws at one size")
        self.assertEqual(r["after"], 3, "a wider box resizes the width only")
        self.assertEqual(r["w"], 1050)
        self.assertEqual(r["transforms"], ["1.5,0,0,1.5,0,0"], "the scale is set, never compounded")


class ReadsAreShared(unittest.TestCase):
    def test_a_read_on_its_way_is_shared(self):
        src = read("app.js")
        self.assertIn("const pendingGets = new Map();", src)
        body = src[src.index("  async api(path, body) {"):src.index("  async fetchJson(path, opt) {")]
        self.assertIn("pendingGets.set(path, this.fetchJson(path, {}).finally(() => pendingGets.delete(path)))", body)
        self.assertIn("structuredClone(j)", body, "a caller's changes never reach another's copy")
        self.assertNotIn("await fetch(", body)

    def test_the_robot_log_is_asked_once_when_the_list_opens(self):
        src = read("trouble.js")
        self.assertIn("const recent = !fresh && lastLog && Date.now() - lastLogAt < 1500;", src)
        self.assertIn('loadMessages(true); }, 2000);', src, "the 2 s refresh asks fresh")
        self.assertIn('await App.api("/api/robotlog/clear", {}); loadMessages(true);', src)


class JargonSaysWhatItMeans(unittest.TestCase):
    def test_feedforward_gains_lead_with_what_they_do(self):
        src = read("tune.js")
        for words in ('"gets it moving: volts"', '"holds a speed: V per m/s"', '"speeds it up: V per m/s²"'):
            self.assertIn(words, src)
        runs = read("runs.js")
        for k in ("kS", "kV", "kA"):
            self.assertIn(f'<th class="num">${{Learn.term("{k}", "{k}")}}</th>', runs)
            self.assertIn(f'${{Learn.term("{k}", "{k}")}} ${{fmt(a.{k}, 3)}}', read("calibrate.js"))
        self.assertIn("kS: volts to start moving.", runs)

    def test_spark_units_link_their_lesson(self):
        src = read("systems.js")
        self.assertNotIn("(in its SPARK's units)</h3>", src)
        self.assertIn('In the ${Learn.term("rev_units", "SPARK\'s units")}.', src)
        self.assertRegex(read("tips.js"), r'"sys\.gains": \[[^\]]*"rev_units"\]')

    def test_arbitration_and_yagsl_are_explained_where_met(self):
        learn = read("learn.js")
        self.assertIn("arbitration (who talks first: the lower ID)", learn)
        self.assertIn('["YAGSL", "yagsl"]', learn, "Learn.link underlines YAGSL wherever text is linked")


class OneNameForWhere(unittest.TestCase):
    def test_toasts_say_where_the_robot_is(self):
        for f in ("calibrate.js", "wiring.js"):
            src = read(f)
            self.assertNotIn("Set the environment", src, f)
            self.assertIn('Say where the robot is first:', src, f)
            self.assertIn('(the "Where" chip at the top)', src, f)

    def test_the_cli_says_where(self):
        cli = read("cli.py", TOOL)
        self.assertIn('help="robot, where it is, live modules, problems"', cli)
        self.assertNotIn('out.say(f"environment ', cli)
        session = read("session.py", TOOL)
        self.assertNotIn("set the environment", session)
        self.assertNotIn("forgets its environment", session)


class SimulatorSaysItHasNoData(unittest.TestCase):
    def test_motors_say_no_heat_data(self):
        src = read("motors.js")
        self.assertIn('const SIM_KEY = "No heat data in the simulator:', src)
        self.assertIn("noHeatData = App.practice() && rows.length > 0 && !rows.some(m => Number.isFinite(m.amps));", src)
        self.assertIn("if (noHeatData && !Number.isFinite(pct)) return `<span class=\"muted\">–</span>`;", src)

    def test_pdh_ports_say_no_current_data(self):
        src = read("wiring.js")
        self.assertIn("const noAmps = App.practice() && !cur.some(a => Number.isFinite(a) && a !== 0);", src)
        self.assertIn('${noAmps ? "" : `<div class="pdh-bar">', src)
        self.assertIn("No current data in the simulator", src)


class PlainInsideAPanel(unittest.TestCase):
    def test_no_card_in_a_card(self):
        self.assertNotIn('<div class="callout"><b>Why this step:', read("guide.js"))
        self.assertIn('<p class="g-why"><b>Why this step:', read("guide.js"))
        self.assertIn(".panel details.howto { border: 0; border-radius: 0; padding: 0; }", read("style.css"))

    def test_running_text_stops_at_65ch(self):
        # Decision 208: 65ch of Segoe UI is about 78 letters; 75ch measured 90-106.
        self.assertIn(".tab p, .tab li, .tab .callout { max-width: 65ch; }", read("style.css"))


class HeadingsHaveTheirOwnSizes(unittest.TestCase):
    def test_each_level_is_its_own_size(self):
        css = read("style.css")
        size = lambda sel: float(re.search(r"(?m)^%s \{ font-size: ([0-9.]+)px;" % re.escape(sel), css).group(1))
        h2, sub, h3, body = size("h2"), size("h2.h-sub"), size("h3"), 14
        self.assertEqual(sorted({h2, sub, h3, body}, reverse=True), [h2, sub, h3, body], "four sizes, in order")
        for big, small in ((h2, sub), (sub, h3), (h3, body)):
            self.assertGreaterEqual(big / small, 1.1, f"{big} over {small}")


if __name__ == "__main__":
    unittest.main()
