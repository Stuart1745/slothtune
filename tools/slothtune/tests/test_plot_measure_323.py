"""Decision 323 (from DogLog Studio): graph tools for students reading a response.

Every graph (web/plot.js) measures a span by dragging (how long, and how far each line moved),
pins a cursor on a click or tap, moves both from the keyboard, draws true/false strips under it,
and offers computed signals (error, power, speed) that a page passes in. The pure parts run under
Node here; the wiring is pinned in the source.
"""

import json
import os
import re
import shutil
import subprocess
import unittest

from slothtune import explain, plant

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


STUBS = r"""
global.window = { devicePixelRatio: 1 };
const listeners = {};
global.document = { documentElement: {}, addEventListener: (k, f) => { listeners[k] = f; },
  createElement: () => ({ style: {}, classList: { add() {}, toggle() {} }, appendChild() {}, after() {} }) };
global.getComputedStyle = () => ({ getPropertyValue: () => "#123456" });
"""


def run_plot(body):
    # On stdin: plot.js and the probe together are longer than a Windows command line may be.
    src = STUBS + read("plot.js") + "\nglobalThis.Plot = Plot;\n" + body
    out = subprocess.run(["node", "-"], input=src, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout.strip().splitlines()[-1])


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PlotMath(unittest.TestCase):
    def test_values_are_the_nearest_recorded_sample(self):
        r = run_plot("""
const M = Plot.math, s = { x: [0, 0.1, 0.2, 0.3], y: [179, -179, -177, null] };
console.log(JSON.stringify({ a: M.valueAt(s, 0.04), b: M.valueAt(s, 0.06), off: M.valueAt(s, 0.5), gap: M.valueAt(s, 0.3),
  sorted: M.sorted([0, 1, 1, 2]), path: M.sorted([0, 2, 1]) }));""")
        self.assertEqual(r["a"], 179)
        self.assertEqual(r["b"], -179, "never a blend: 179 and -179 would average to 0")
        self.assertIsNone(r["off"], "outside the samples there is no value (NaN)")
        self.assertIsNone(r["gap"])
        self.assertTrue(r["sorted"])
        self.assertFalse(r["path"], "a path (x and y both positions) has no value at one x")

    def test_speed_by_differencing_reads_an_angle_the_short_way(self):
        r = run_plot("""
const t = [], y = [];
for (let i = 0; i < 50; i++) { t.push(i * 0.01); y.push(((170 + 100 * i * 0.01 + 180) % 360) - 180); }
const v = Plot.math.rate(t, y, 0.04, 360);
const flat = Plot.math.rate([0, 0.02, 0.04, 0.06], [1, 1, null, 1], 0.04);
console.log(JSON.stringify({ v, flat }));""")
        for k, v in enumerate(r["v"]):
            self.assertAlmostEqual(v, 100.0, places=6, msg=f"sample {k}: 100°/s across the wrap at 180°")
        self.assertIsNone(r["flat"][1], "a missing sample in the window gives no speed, not a made-up one")

    def test_strips_runs_and_time_true(self):
        r = run_plot("""
const M = Plot.math, st = { x: [0, 1, 2, 3, 4, 5], on: [false, true, true, false, true, true], label: "on target" };
console.log(JSON.stringify({ runs: M.runs(st.x, st.on), all: M.trueFor(st, 0, 5), part: M.trueFor(st, 2.5, 1.5) }));""")
        self.assertEqual(r["runs"], [[1, 3], [4, 5]])
        self.assertEqual(r["all"], 3)
        self.assertEqual(r["part"], 1, "a span dragged right to left measures the same")

    def test_units_come_from_the_axis_label_in_the_teams_units(self):
        r = run_plot("""
const u = Plot.math.unitOf;
console.log(JSON.stringify(["ft/s", "degrees", "error, ft/s", "x (in)", "volts", "wheel turned (°)", "degrees turned", "", "rpm"].map(u)));""")
        self.assertEqual(r, ["ft/s", "°", "ft/s", "in", "V", "°", "°", "", "rpm"])

    def test_a_span_reads_its_time_and_each_lines_change(self):
        r = run_plot("""
const t = [0, 0.25, 0.5, 0.75, 1.0];
const view = { opts: { xlabel: "s", ylabel: "ft/s" }, series: [
  { x: t, y: [0, 0, 5, 9, 10], label: "told" },
  { x: t, y: [0, 1, 3, 6, 8.5], label: "FL" },
  { x: t, y: [0, 1, 2, 2, 2], name: "FL error" },
  { x: t, y: [0, 50, 90, 80, 40], label: "FL power", computed: true, axis: 2, unit: "W" },
  { x: [0, 1], y: [0, 1], label: "scatter", points: true }],
  strips: [{ x: t, on: [false, false, true, true, true], label: "FL on target" }] };
const M = Plot.math;
console.log(JSON.stringify({ span: M.spanHtml(view, 1.0, 0.25), cur: M.cursorHtml(view, 0.5) }));""")
        span, cur = r["span"], r["cur"]
        self.assertIn("<b>Δt 0.750 s</b>", span)
        self.assertIn("0.250 s to 1.000 s", span)
        self.assertIn("<b>+7.50 ft/s</b>", span, "FL from 1 to 8.5 ft/s")
        self.assertIn("<b>+1.00 ft/s</b>", span, "a named line without a legend entry reads too")
        self.assertIn("<b>-10.0 W</b>", span, "a right-axis line reads in its own unit")
        self.assertIn("(computed)", span)
        self.assertNotIn("scatter", span, "points have no value at one time")
        self.assertIn("FL on target</td><td colspan=\"3\" class=\"num\">0.500 s of it", span)
        self.assertIn("<b>0.500 s</b>", cur)
        self.assertIn("3.00 ft/s", cur)
        self.assertIn("FL on target</td><td class=\"num\"><b>yes</b>", cur)

    def test_a_pages_own_readout_keeps_its_words_and_adds_only_the_new_rows(self):
        r = run_plot("""
const t = [0, 1, 2];
const view = { opts: { xlabel: "s", ylabel: "degrees", readout: x => "<b>MINE " + x + "</b>" }, series: [
  { x: t, y: [0, 1, 2], label: "FL" }, { x: t, y: [5, 5, 5], label: "FL error", computed: true, unit: "°" }],
  strips: [{ x: t, on: [true, false, false], label: "FL at amp limit" }] };
console.log(JSON.stringify(Plot.math.cursorHtml(view, 0)));""")
        self.assertTrue(r.startswith("<b>MINE 0</b>"), r)
        self.assertIn("FL error", r)
        self.assertIn("5.00°", r, "a degree sign sits on the number")
        self.assertNotIn(">FL</td>", r, "the page's readout already says the recorded lines")
        self.assertIn("FL at amp limit</td><td class=\"num\"><b>yes</b>", r)

    def test_escape_clears_a_pin_and_takes_the_key_only_then(self):
        r = run_plot("""
let prevented = 0;
const key = listeners.keydown;
key({ key: "Escape", preventDefault() { prevented++; } });
console.log(JSON.stringify({ prevented, has: typeof key }));""")
        self.assertEqual(r["has"], "function")
        self.assertEqual(r["prevented"], 0, "nothing pinned: Escape is left alone (app.js's ABORT)")

    def test_fmtv_decimals_follow_the_size(self):
        r = run_plot("""
const f = Plot.math.fmtv;
console.log(JSON.stringify([f(1234.4), f(12.34), f(1.234), f(0.1234), f(-0.0001), f(2, true), f(0, true), f(NaN)]));""")
        self.assertEqual(r, ["1234", "12.3", "1.23", "0.123", "0.000", "+2.00", "0", "–"])


class PlotWiring(unittest.TestCase):
    def setUp(self):
        self.src = read("plot.js")

    def test_drag_measures_and_a_click_pins(self):
        s = self.src
        self.assertIn("if (!drag.moved && Math.abs(mx - drag.mx) < 4) { point(e); return; }", s)
        self.assertIn("setSel(canvas, { a: drag.v, b: xAt(mx) });", s)
        self.assertIn("setSel(canvas, { a: d.v });", s)
        # A finger that turns into a page scroll takes the span it started with it.
        self.assertIn("if (drag && drag.moved) setSel(canvas, drag.was || null);", s)
        # A tap or click outside the graph clears it; so does Escape.
        self.assertIn('document.addEventListener("pointerdown", e => {', s)
        self.assertIn('if (e.key !== "Escape" || !selected.size) return;', s)

    def test_the_hover_readout_is_one_box_with_the_pins(self):
        s = self.src
        self.assertEqual(s.count('box.className = "plot-readout"'), 1, "one readout box per graph, shared")
        self.assertIn('showBox(canvas, hit ? "" : cursorHtml(canvas._view, xv), mx);', s)
        self.assertIn("const head = opts.readout ? opts.readout(x)", s)

    def test_the_keyboard_moves_and_stretches(self):
        s = self.src
        self.assertIn('canvas.setAttribute("tabindex", "0");', s)
        self.assertIn('["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)', s)
        self.assertIn("setSel(canvas, e.shiftKey && s ? { a: s.a, b: to } : { a: to });", s)
        self.assertIn('say.setAttribute("aria-live", "polite")', s)
        self.assertIn("canvas.plot:focus-visible", read("style.css"))

    def test_strips_and_computed_lines_are_drawn_and_named(self):
        s = self.src
        self.assertIn('g.fillStyle = css(s.color || "--ok") || ok;', s)
        self.assertIn('(computed${s.axis === 2 ? ", right axis" : ""})', s)
        self.assertIn('data-tip="plot.c-${html(d.id)}"', s)
        self.assertIn("if (on && me && me.group)", s, "two right-axis lines in different units never share it")

    def test_no_text_under_12px_is_added(self):
        for m in re.finditer(r'g\.font = "(\d+)px', self.src):
            self.assertIn(m.group(1), ("11", "12", "13"), "11 px is the tick labels' old size; new text is 12 or more")
        self.assertEqual(self.src.count('g.font = "12px " + sans'), 2, "strip names are 12 px")

    def test_tune_passes_strips_computed_and_lines_up_its_lower_graph(self):
        t = read("tune.js")
        self.assertIn("strips: stripsFor(current, ex), computed: computedFor(current),", t)
        self.assertIn("left: (main._plot || {}).L,", t)
        # Only what the run recorded: explain.py's band and amp-limit rules, and the tests' own phases.
        self.assertIn('label: tag("on target"), learn: "settling_time"', t)
        self.assertIn("Math.abs(v) >= 0.9 * lim", t)
        self.assertIn('on: ph.map(v => v === 1), label: "ramping"', t)
        self.assertIn('if (both.length) right("power", "power (W)"', t)
        self.assertIn("if (t.length < 3 || axes(doc)[0] !== \"s\") return [];", t, "no computed lines on a path or a scatter")

    def test_every_computed_toggle_has_a_tip_and_the_lesson_is_in_the_course(self):
        tips, learn = read("tips.js"), read("learn.js")
        for k in ("error", "speed", "power"):
            self.assertIn(f'"plot.c-{k}": [', tips)
            self.assertRegex(read("tune.js"), rf'(error|right)\("{k}"' if k != "error" else r'error\("error \(told')
        self.assertIn('lessons: ["step_response", "measure_graph",', learn)
        self.assertIn("measure_graph: { title: \"Measuring on a graph\"", learn)
        self.assertIn('data-learn="measure_graph"', read("tune.js"))


class ExplainCarriesTheAmps(unittest.TestCase):
    def test_the_amp_limit_strip_has_its_inputs(self):
        ch = plant.steer_step([90, -45], surface="floor", kP=0.01)
        run = {"test": "steer_step", "channels": ch, "meta": {}, "robot": {"modules": ["frontleft"]}}
        m = explain.explain(run, {"Steer/kP": 0.01}, {"steer": 20})["modules"][0]
        self.assertEqual(m["amp_limit"], 20)
        self.assertEqual(len(m["amps"]), len(m["t"]))
        self.assertTrue(any(a["type"] == "band" for a in m["response"]), "the on-target strip reads the settling bands")


if __name__ == "__main__":
    unittest.main()
