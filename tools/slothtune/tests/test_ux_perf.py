"""Decision 145, the audit's rendering findings: a screen at rest writes nothing to the page.

* Joysticks drew its sticks 60 times a second whether or not one moved (360 page changes a second
  with no joystick plugged in), and kept drawing on every other tab.
* Motors rebuilt its whole table from the live data 10 times a second.
* Wiring inlined the 2 MB control-system drawing once per view (about 6,500 elements each).

Measured in Chromium against the simulator: 360 -> 0 and 48 -> 2 page changes a second, and Wiring
13,748 -> 760 elements, the drawings matching the inlined ones to the pixel.
"""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class JoysticksDrawOnlyChanges(unittest.TestCase):
    JS = read("controllers.js")

    def test_the_sticks_are_redrawn_only_when_the_drawing_differs(self):
        self.assertNotRegex(self.JS, r'\$\("#ct-svg", root\)\.innerHTML\s*=')
        self.assertIn("if (svg._drawn !== html)", self.JS)
        self.assertNotRegex(self.JS, r'\$\("#ct-axes", root\)\.textContent\s*=', "the numbers line too")

    def test_the_loop_stops_off_its_tab_and_starts_when_shown(self):
        frame = self.JS.split("function frame()")[1].split("\n  }\n")[0]
        self.assertIn('if (!root.classList.contains("on")) { looping = false; return; }', frame)
        self.assertNotIn("requestAnimationFrame(frame);\n})();", self.JS, "no loop started unconditionally")
        tab = self.JS.split('App.on("tab", t => {')[1].split("});")[0]
        self.assertIn("loop();", tab)
        self.assertIn("clearInterval(poller)", tab, "the 4 ms poll stops away from the tab")
        self.assertIn("!recording", tab, "but not while a check is recording")


class MotorsPatchCells(unittest.TestCase):
    JS = read("motors.js")

    def test_the_table_is_never_rebuilt_whole(self):
        self.assertNotRegex(self.JS, r'\$\("#motor-rows", root\)\.innerHTML\s*=')
        self.assertIn("tr.dataset.motor = key", self.JS, "rows keyed by motor")
        self.assertIn("cells.forEach((h, i) => setHTML(tr.children[i], h))", self.JS, "cell by cell")

    def test_every_live_part_writes_only_on_change(self):
        paint = self.JS.split("function paint(L) {")[1].split("\n  }\n")[0]
        # The override's motor list is the one exception: rebuilt only when the motors' names change.
        self.assertIn('if (sel.dataset.names !== names.join("|"))', paint)
        self.assertNotRegex(paint, r"(?<!sel)\.innerHTML\s*=|\.textContent\s*=|\.hidden\s*=")


class WiringDrawsTheArtOnce(unittest.TestCase):
    JS = read("frcmap.js")

    def test_the_drawing_is_an_image_not_an_inlined_copy(self):
        # Decision 156: the picture takes the one fetched copy (artUrl), never the file itself.
        self.assertIn('<image ${artUrl ? `href="${artUrl}" ` : ""}x="0" y="0" width="2592" height="1728"', self.JS)
        self.assertNotIn("src.replace(", self.JS, "no per-view copy with renamed ids")

    def test_only_the_can_wires_are_copied_out(self):
        self.assertIn("new DOMParser().parseFromString(t, \"image/svg+xml\")", self.JS)
        self.assertRegex(self.JS, re.escape("stroke: #d6dc27") + ".*" + re.escape("stroke: #37b04a"))
        self.assertIn("document.importNode(w, true)", self.JS, "kept in this page; the parsed drawing let go")

    def test_the_wires_the_drawing_has(self):
        with open(os.path.join(WEB, "img", "frc-control-system-layout-rev.svg"), encoding="utf-8") as fh:
            svg = fh.read()
        wires = re.findall(r"<[^>]*stroke: #(?:d6dc27|37b04a)[^>]*>", svg)
        self.assertEqual(len(wires), 14, "the CAN pair as the drawing has it")
        for w in wires:
            self.assertNotRegex(w, r"url\(|transform|clip", "a wire copied alone draws the same")

class TheDrawingIsFetchedOnce(unittest.TestCase):
    """Decision 152: the 2 MB drawing came down twice per view (the wires' fetch and the picture),
    every time, because every answer was no-store."""

    JS = read("frcmap.js")

    def test_the_wires_fetch_keeps_the_file_for_the_picture(self):
        art = self.JS.split("function loadArt() {")[1].split("\n  }\n")[0]
        self.assertIn("r.blob()", art)
        self.assertIn("artUrl = URL.createObjectURL(b)", art)
        self.assertIn("wires = loadArt().then(", self.JS, "the wires read the same copy")
        self.assertIn("img.src = artUrl || SRC;", self.JS, "the PDH thumbnail reuses it too")

    def test_pictures_may_be_cached_and_nothing_else(self):
        with open(os.path.join(os.path.dirname(WEB), "server.py"), encoding="utf-8") as fh:
            py = fh.read()
        self.assertIn('IMG_CACHE = "private, max-age=3600"', py)
        # Decision 208: scripts and styles kept but checked each load (no-cache + ETag); the page never kept.
        self.assertIn('IMG_CACHE if rel.startswith("img/") else "no-store" if rel == "index.html" else "no-cache"', py)
        self.assertIn('def _send(self, code, body, ctype="application/json", cache="no-store", headers=()):', py)


def body(js, start, end="\n  }\n"):
    return js.split(start)[1].split(end)[0]


class HeaderAndLiveWriteOnlyOnChange(unittest.TestCase):
    """Decision 152: at rest the header wrote about 30 unchanged values a second on every screen,
    and Live 576 (wheel turns, arrows, rows shown or hidden), all the same as before."""

    APP, BAT, RV, LIVE = read("app.js"), read("battery.js"), read("robotview.js"), read("live.js")

    def test_the_helpers(self):
        self.assertIn("const setHidden = (el, h) => { if (el && el.hidden !== h) el.hidden = h; };", self.APP)
        self.assertIn("const setAttr = (el, k, v) => { v = String(v); if (el.getAttribute(k) !== v) el.setAttribute(k, v); };", self.APP)

    def test_the_header_chips_and_banner(self):
        head = body(self.APP, "function paintHeader() {", "\n}\n")
        self.assertNotRegex(head, r'\$\("#(?:env|battery|tags|bus|deadman)-chip"\)\.hidden\s*=')
        self.assertNotRegex(head, r'[ (]\$\("#" \+ id\)\.hidden\s*=')
        self.assertNotRegex(head, r"banner\.hidden\s*=")
        chip = body(self.BAT, "function paintChip(live, robot) {")
        self.assertNotRegex(chip, r"chip\.dataset\.tipNow\s*=", "the battery's line, through setTipNow")

    def test_the_robot_drawing(self):
        paint = body(self.RV, "v.paint = (L, rulesOf) => {", "\n    };\n")
        self.assertNotRegex(paint, r"\.setAttribute\(")
        # A write only behind its own "if (... !== ...)" on the same line.
        self.assertNotRegex(paint, r"(?m)^(?!.*!==).*\.(?:textContent|style\.display)\s*=(?!=)")

    def test_live(self):
        for start in ("function paint(L) {", "function paintField(L) {", "function paintGyro(live, L) {", "function offline(on) {"):
            part = body(self.LIVE, start)
            self.assertNotRegex(part, r"(?<!el)\.hidden\s*=(?!=)", start)
            self.assertNotRegex(part, r"\.setAttribute\(", start)
        field = body(self.LIVE, "function paintField(L) {")
        self.assertIn('if (redraw) { fb.rays._key = rayKey; fb.rays.innerHTML = ""; }', field, "rays only when they move")
        self.assertIn("last[0] = now;", field, "a robot at rest does not pile up trail points")
        gyro = body(self.LIVE, "function paintGyro(live, L) {")
        self.assertIn("if (st._h !== stHtml)", gyro)
        self.assertIn("if (poseEl.textContent !== poseLine)", self.LIVE)

    def test_the_once_a_second_state_too(self):
        """With no robot, Day and Wiring still changed the page about 15 times a second: the motors
        chip hidden again ten times a second, and Wiring, Motors and Live repainting the same state."""
        wiring, motors, leds = read("wiring.js"), read("motors.js"), read("leds.js")
        self.assertIn("timer = setInterval(() => refresh(false), 1000);", wiring)
        self.assertIn("if (!asked && sig === lastSig && data) return;", wiring)
        self.assertIn("setHidden(chip, !rows.length);", motors)
        self.assertIn('setAttr($("#ovr-secs", root), "max", most);', motors)
        self.assertIn("setHidden(panel, !list.length);", leds)
        self.assertIn("if (startup._h !== sHtml)", self.LIVE)
        self.assertIn('if (fl._key !== "none")', self.LIVE)


    def test_live_led_rows_write_only_on_change(self):
        """Connected, Live still rewrote each LED row's hidden flags and words at the poll rate
        (about 100 same-value writes a second): every write in the row loop is guarded."""
        leds = read("leds.js")
        loop = leds[leds.index("list.forEach((d, i) => {"):leds.index("async function handBack")]
        self.assertNotRegex(loop, r"\.hidden\s*=\s*!", "use setHidden")
        bare = loop.replace("if (el.textContent !== t) el.textContent = t;", "")
        self.assertNotRegex(bare, r"\.textContent\s*=[^=]", "use put()")
        self.assertIn("if (el.textContent !== t) el.textContent = t;", loop)
        self.assertIn("if (fieldEmpty._h === html) return;", read("live.js"), "the no-field note is built once")

if __name__ == "__main__":
    unittest.main()
