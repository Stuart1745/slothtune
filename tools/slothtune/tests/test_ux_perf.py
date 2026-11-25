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
        self.assertIn('<image href="${SRC}" x="0" y="0" width="2592" height="1728"', self.JS)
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


if __name__ == "__main__":
    unittest.main()
