"""Touchscreen laptop support (11-28): the team laptop has a touch screen and a trackpad, so its primary
pointer is fine and (pointer: coarse) never matched it. The page goes by the last input instead
(web/touch.js): a finger puts it in touch mode (data-input="touch": 44 px targets, press and hold for a
control's card), a mouse or trackpad that moves puts the dense layout back.

The mode logic runs in Node against a small fake page (pointer events, a clock); the rest are source
asserts on what the CSS and the hover code do for a finger.
"""

import json
import os
import re
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


# A fake page just big enough for touch.js: elements that answer closest() from the selectors they are
# marked with, capture and bubble listeners on window and document, and a clock the test moves.
FAKE = r"""
let clock = 1000, timers = [];
globalThis.performance = { now: () => clock };
globalThis.setTimeout = (fn, ms) => { const t = { at: clock + (ms || 0), fn }; timers.push(t); return t; };
globalThis.clearTimeout = t => { timers = timers.filter(x => x !== t); };
globalThis.requestAnimationFrame = fn => setTimeout(fn, 16);
function advance(ms) {
  const end = clock + ms;
  for (;;) {
    timers.sort((a, b) => a.at - b.at);
    const t = timers[0];
    if (!t || t.at > end) break;
    timers.shift(); clock = t.at; t.fn();
  }
  clock = end;
}
const store = {};
globalThis.localStorage = { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } };
const MEDIA = {};
globalThis.window = globalThis;
window.matchMedia = q => ({ matches: !!MEDIA[q] });
class Ev { constructor(type, o = {}) { Object.assign(this, { type, bubbles: false, cancelable: false, detail: undefined }, o); } preventDefault() { this.defaultPrevented = true; } }
globalThis.Event = Ev;
globalThis.CustomEvent = Ev;
globalThis.MutationObserver = class { observe() {} };
const L = { window: [], document: [] };
const on = who => (type, fn, opt) => L[who].push({ type, fn, capture: opt === true || !!(opt && opt.capture) });
window.addEventListener = on("window");
window.dispatchEvent = e => { (window.sent = window.sent || []).push(e.type); return true; };
globalThis.document = { addEventListener: on("document"), documentElement: { dataset: {} }, body: {}, querySelectorAll: () => [] };
function el(name, sels = [], parent = null, extra = {}) {
  const e = Object.assign({ name, sels: new Set(sels), parent, isConnected: true, got: [], attrs: {} }, extra);
  e.closest = sel => { const parts = sel.split(",").map(s => s.trim()); for (let n = e; n; n = n.parent) if (parts.some(p => n.sels.has(p))) return n; return null; };
  e.matches = sel => sel.split(",").map(s => s.trim()).some(p => e.sels.has(p));
  e.contains = o => { for (let n = o; n; n = n.parent) if (n === e) return true; return false; };
  // extra.answers: the element shows a card for a press and hold (learn.js does preventDefault).
  e.dispatchEvent = ev => { e.got.push(ev.type); if (e.answers && ev.type === "slothtune:press") ev.preventDefault(); return !ev.defaultPrevented; };
  e.hasAttribute = k => k in e.attrs; e.getAttribute = k => (k in e.attrs ? e.attrs[k] : null); e.setAttribute = (k, v) => { e.attrs[k] = String(v); };
  return e;
}
function fire(type, o) {
  const ev = Object.assign({ type, pointerId: 1, isPrimary: true, buttons: 0, detail: 1, clientX: 0, clientY: 0,
    defaultPrevented: false, stopped: false, preventDefault() { this.defaultPrevented = true; }, stopImmediatePropagation() { this.stopped = true; } }, o);
  const run = (who, capture) => { for (const l of L[who]) if (l.type === type && l.capture === capture && !ev.stopped) l.fn(ev); };
  run("window", true); run("document", true); run("document", false); run("window", false);
  return ev;
}
const mode = () => document.documentElement.dataset.input;
function tap(target, o = {}) {
  const x = o.x || 100, y = o.y || 100;
  fire("pointerdown", { pointerType: "touch", target, clientX: x, clientY: y });
  for (const [dx, dy] of (o.moves || [])) { advance(16); fire("pointermove", { pointerType: "touch", target, clientX: x + dx, clientY: y + dy }); }
  advance(o.hold || 80);
  fire("pointerup", { pointerType: "touch", target, clientX: x, clientY: y });
  const click = o.noClick ? null : fire("click", { pointerType: "touch", target: o.clickTarget || target });
  return click;
}
"""


def run_touch(setup, body):
    """touch.js on the fake page; ``setup`` runs first (media, storage), ``body`` prints JSON."""
    js = FAKE + "\n" + setup + "\n" + read("touch.js") + "\n" + body
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class TouchMode(unittest.TestCase):
    def test_a_finger_switches_after_its_tap_and_a_moving_mouse_switches_back(self):
        r = run_touch("", r"""
          const small = el("explain", ["button"]);
          const out = { start: mode() };
          const c = tap(small);
          out.atClick = mode();                 // the tap pressed what it landed on, in the old layout
          out.clickKept = !c.defaultPrevented;
          advance(10);
          out.afterTap = mode();
          out.saved = localStorage.getItem("slothtune.input");
          out.resized = (window.sent || []).includes("resize") || false;
          advance(700);                         // past the "just touched" window
          fire("pointermove", { pointerType: "mouse", clientX: 10, clientY: 10 });
          for (let i = 1; i <= 6; i++) { advance(400); fire("pointermove", { pointerType: "mouse", clientX: 10 + 4 * i, clientY: 10 + 3 * i }); }
          out.jiggle = mode();                  // a palm on the trackpad: a few px now and then
          fire("pointermove", { pointerType: "mouse", clientX: 60, clientY: 40 });
          advance(16);
          fire("pointermove", { pointerType: "mouse", clientX: 75, clientY: 48 });
          out.moved = mode();
          console.log(JSON.stringify(out));
        """)
        self.assertEqual(r["start"], "mouse")
        self.assertEqual(r["atClick"], "mouse", "the layout must not grow under the finger before its click")
        self.assertTrue(r["clickKept"])
        self.assertEqual(r["afterTap"], "touch")
        self.assertEqual(r["saved"], "touch")
        self.assertEqual(r["jiggle"], "touch")
        self.assertEqual(r["moved"], "mouse")

    def test_where_it_starts(self):
        def start(setup):
            return run_touch(setup, "console.log(JSON.stringify(mode()));")
        self.assertEqual(start(""), "mouse")
        self.assertEqual(start('MEDIA["(any-pointer: coarse)"] = true;'), "touch", "a laptop with a touch screen")
        self.assertEqual(start('MEDIA["(any-pointer: coarse)"] = true; store["slothtune.input"] = "mouse";'), "mouse", "remembered")
        self.assertEqual(start('MEDIA["(pointer: coarse)"] = true; store["slothtune.input"] = "mouse";'), "touch", "a phone")

    def test_a_hold_asks_and_never_presses(self):
        r = run_touch('MEDIA["(any-pointer: coarse)"] = true;', r"""
          const b = el("explain", ["button"], null, { answers: true });
          const c = tap(b, { hold: 700 });
          const bare = el("bare", ["button"]);   // nothing to show for it: a slow press is a press
          const cBare = tap(bare, { hold: 700 });
          const abort = el("abort", [".abort", "button"], null, { answers: true });
          const cAbort = tap(abort, { hold: 1500, moves: [[20, 30]] });
          const held = el("hold", ["#hold"]);
          const c2 = tap(held, { hold: 3000 });
          const run = el("run", [".btn.moves", "button"], null, { answers: true });
          const c3 = tap(run, { hold: 700 });
          const key = fire("click", { pointerType: "", detail: 0, target: b });   // Enter, after a hold
          console.log(JSON.stringify({ got: b.got, dropped: c.defaultPrevented && c.stopped, why: document.documentElement.dataset.touchDropped,
            holdGot: held.got, holdClick: c2.defaultPrevented, runDropped: c3.defaultPrevented, key: key.defaultPrevented,
            bare: cBare.defaultPrevented, abortGot: abort.got, abortClick: cAbort.defaultPrevented }));
        """)
        self.assertEqual(r["got"], ["slothtune:press"], "a hold asks the control for its card")
        self.assertTrue(r["dropped"], "the click after a hold is dropped before any page handler")
        self.assertEqual(r["holdGot"], [], "Hold to run keeps its own press")
        self.assertFalse(r["holdClick"])
        self.assertTrue(r["runDropped"], "holding Run shows its card; it never starts a test")
        self.assertFalse(r["key"], "a keyboard click is never dropped")
        self.assertFalse(r["bare"], "a hold that showed nothing is an ordinary press")
        self.assertEqual(r["abortGot"], [], "a held ABORT asks nothing")
        self.assertFalse(r["abortClick"], "a held, sliding ABORT is still an ABORT")

    def test_a_flick_or_a_stray_finger_never_presses_a_motor_button(self):
        r = run_touch('MEDIA["(any-pointer: coarse)"] = true;', r"""
          const run = el("run", [".btn.moves", "button"]), plain = el("tab", ["button"]), lib = el("apply", ["[data-needs-library]", "button"]);
          const out = {};
          out.flickRun = tap(run, { moves: [[0, 8], [0, 16]] }).defaultPrevented;
          out.why = document.documentElement.dataset.touchDropped;
          out.flickPlain = tap(plain, { moves: [[0, 8], [0, 16]] }).defaultPrevented;
          out.flickLib = tap(lib, { moves: [[10, 0], [20, 0]] }).defaultPrevented;
          out.steadyRun = tap(run, { moves: [[2, 3], [4, 5]] }).defaultPrevented;   // a shaky tap still presses
          out.slid = tap(plain, { clickTarget: run }).defaultPrevented;          // Run arrived under the finger
          console.log(JSON.stringify(out));
        """)
        self.assertTrue(r["flickRun"])
        self.assertEqual(r["why"], "drifted")
        self.assertFalse(r["flickPlain"], "other controls keep the browser's own tap rule")
        self.assertTrue(r["flickLib"])
        self.assertFalse(r["steadyRun"])
        self.assertTrue(r["slid"])

    def test_number_fields_bring_up_the_number_pad(self):
        r = run_touch("", r"""
          const mk = attrs => { const e = el("in", ["input[type=number]"]); e.attrs = attrs; return e; };
          const fields = [mk({ type: "number", step: "1", min: "0" }), mk({ type: "number", step: "any", "data-key": "kP" }),
            mk({ type: "number", step: "0.125", min: "6" }), mk({ type: "number", step: "0.1" })];
          fields[1].sels.add("[data-key]");
          document.querySelectorAll = () => fields;   // drawn after load: the page's observer marks them
          Touch.markFields(document);
          console.log(JSON.stringify(fields.map(f => f.attrs.inputmode || null)));
        """)
        self.assertEqual(r, ["numeric", "decimal", "decimal", None], "a field that may be negative keeps the minus key")


class TouchSource(unittest.TestCase):
    CSS = read("style.css")
    T = read("touch.js")
    LEARN = read("learn.js")

    def block(self):
        start = self.CSS.index('/* Touch mode (touch.js, 11-28)')
        return self.CSS[start:self.CSS.index("/* Calibrate, 6.", start)]

    def test_touch_js_loads_after_app_and_before_the_hover_code(self):
        names = re.findall(r'<script src="([^"]+)" defer></script>', read("index.html"))
        self.assertIn("touch.js", names)
        self.assertLess(names.index("app.js"), names.index("touch.js"))
        self.assertLess(names.index("touch.js"), names.index("learn.js"))

    def test_it_goes_by_the_last_input_not_the_primary_pointer(self):
        self.assertIn('root.dataset.input = mode;', self.T)
        self.assertIn('mq("(any-pointer: coarse)")', self.T)
        for ev in ('"pointerdown"', '"pointermove"', '"pointerup"', '"pointercancel"'):
            self.assertIn(f"document.addEventListener({ev}", self.T)
        self.assertIn('window.addEventListener("click", e => {', self.T, "the drop guard runs before every page handler")

    def test_44_px_for_every_target_in_touch_mode(self):
        b = self.block()
        first = b[b.index(':root[data-input="touch"] :where(button'):]
        first = first[:first.index("}")]
        for sel in ("button", ".btn", "select", "summary", ".rail-item", ".chips > .chip", "input:not([type=checkbox]"):
            self.assertIn(sel, first, sel)
        self.assertIn("min-height: 44px; min-width: 44px;", first)
        self.assertIn(':root[data-input="touch"] :is(li, td) > :is(.linkbtn, .linkish):only-child { min-height: 44px;', b)
        term = b[b.index(":is(.term[tabindex], .lit[tabindex]) {"):]
        term = term[:term.index("}")]
        self.assertIn("min-width: 24px; padding-block: 3px; margin-block: -3px;", term, "24 px, and the line keeps its height")
        self.assertIn("line-height: 18px;", term)
        self.assertIn(':root[data-input="touch"] :is(#abort, #banner-abort, #abort-pin) { min-width: 112px; padding-inline: 22px; font-size: 16px; touch-action: none; }', b)
        self.assertIn(':root[data-input="touch"] #hold { min-height: 48px; min-width: 264px; padding-inline: 24px; font-size: 16px; touch-action: none; }', b)

    def test_the_deadman_and_abort_keep_what_they_own(self):
        b = self.block()
        # The 44 px rule is :where(): it never outranks .banner .hold's width (216 px, (0,2,0)).
        self.assertIn(':root[data-input="touch"] :where(button', b)
        manip = b[b.index("[data-tip]:not(:has(input, textarea))):not(.hold, .abort) {"):]
        self.assertIn("touch-action: manipulation;", manip[:manip.index("}")])
        own = self.T[self.T.index("const OWN_PRESS"):]
        self.assertIn(".abort", own[:own.index(";")])
        app = read("app.js")
        self.assertIn('$(b).addEventListener("pointerdown", e => { if (e.pointerType === "touch") { touchedAt = performance.now(); abortNow(); } });', app)
        self.assertIn('if (!starting || e.pointerType !== "touch" || !(e.target.closest && e.target.closest(".btn.moves"))) return;', app)

    def test_a_card_is_solid_under_a_finger_and_hover_paints_nothing(self):
        b = self.block()
        self.assertIn(':root[data-input="touch"] .learn-tip, :root[data-input="touch"] .dcard { pointer-events: auto; }', b)
        self.assertIn(':not(.on, [aria-pressed="true"], :disabled):hover { background: var(--seg); }', b, "a chosen toggle keeps its fill")
        self.assertIn(':not(.on, [aria-pressed="true"], :disabled):active { background: var(--seg-on); color: var(--seg-on-ink); }', b)
        self.assertIn(':root[data-input="touch"] .btn[aria-pressed="true"]:hover:not(:disabled) { background: var(--accent); }', b)
        self.assertIn(':root[data-input="touch"] .if-mouse, :root:not([data-input="touch"]) .if-touch { display: none; }', self.CSS)

    def test_a_tap_never_opens_a_card_over_the_control_it_pressed(self):
        mo = self.LEARN[self.LEARN.index('  document.addEventListener("mouseover", e => {\n'):].split("\n")
        self.assertTrue(mo[2].strip().startswith("if (finger(e)) return;"), mo[2])
        self.assertLess(self.LEARN.index("if (finger(e)) return;   // a tap"), self.LEARN.index("showSoon(el, HOVER_MS)"))
        line = self.LEARN[self.LEARN.index("  const pointAt = e => {"):].split("\n")
        self.assertIn("finger(e)", line[4], "Explain's label waits for a hold, not a tap")
        self.assertIn("const touch = () => (typeof Touch !== \"undefined\" && Touch.on())", self.LEARN)
        press = self.LEARN[self.LEARN.index('document.addEventListener("slothtune:press", e => {'):]
        press = press[:press.index("  });")]
        self.assertIn("showFor(el)", press)
        self.assertIn("explainFor(el)", press)
        self.assertIn('<div class="learn-foot if-touch"><button class="btn small" data-learn-close>Close</button></div>', self.LEARN)
        self.assertIn('const ctl = e.target.closest("input, select, button, textarea, a[href], label, summary");', self.LEARN, "a radio in a fieldset with a tip opens no card")
        self.assertIn("Press and hold any control", self.LEARN)
        for name in ("wiring.js", "blinks.js"):
            src = read(name)
            self.assertIn('"slothtune:press"', src, name)
            self.assertIn("Touch.fromTouch(e)", src, name)

    def test_by_touch_abort_is_the_way_to_cancel(self):
        self.assertIn('Touch.on() ? "Tap ABORT, or the button again, to cancel." : "Esc or ABORT cancels."', read("app.js"))

    def test_the_field_survey_tags_card_by_touch_too(self):
        cal = read("calibrate.js")
        self.assertNotIn("<title>${esc(tip)}</title>", cal, "an SVG title shows only to a resting mouse")
        self.assertIn('data-tip-text="${esc(tip)}"', cal)
        self.assertIn('"[data-learn], [data-tip], [data-tip-text]"', self.LEARN)


if __name__ == "__main__":
    unittest.main()
