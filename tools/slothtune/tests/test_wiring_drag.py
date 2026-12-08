"""Dragging devices in the Wiring map editor (Stuart 12-08: "drag and drop the motor controllers into
different places on the CAN bus and between CAN buses"), every bus shown at once in its cable color
(decision 278), and Save asking whether each changed bus's order was checked on the robot (277).

A drag, the arrows and the bus list all go through one moveDevice() in wiring.js, so each leaves the
same map; each marks the buses it changed, and Save asks about those (and any bus never checked).
moveDevice runs here in Node; the rest are source asserts, as the other editor tests are.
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


W = read("wiring.js")
CSS = read("style.css")


def block(src, start, end="\n  }\n"):
    i = src.index(start)
    return src[i:src.index(end, i) + len(end)]


# FIXED and moveDevice, as wiring.js has them.
MOVE = W[W.index("  const FIXED = "):W.index("\n  }\n", W.index("  function moveDevice(")) + 4]


def run_moves(buses, moves):
    """Each move is [from, i, to, at]; returns the buses after them and each move's answer."""
    js = MOVE + f"""
const buses = {json.dumps(buses)}, out = [];
for (const [f, i, t, at] of {json.dumps(moves)}) out.push(moveDevice(buses, f, i, t, at));
console.log(JSON.stringify({{ buses, out }}));
"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def two_buses(confirmed=True):
    return [{"name": "rio", "chain": ["roboRIO", "A", "B", "C", "D", "PDH"], "orderConfirmed": confirmed},
            {"name": "can_s1", "chain": ["roboRIO"], "orderConfirmed": confirmed}]


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class MoveDeviceTest(unittest.TestCase):
    def test_the_arrows_still_swap_neighbors(self):
        # Up on C (place 3) is at 2; down on B (place 2) is at 4: the editor's own calls.
        r = run_moves(two_buses(), [[0, 3, 0, 2]])
        self.assertEqual(r["buses"][0]["chain"], ["roboRIO", "A", "C", "B", "D", "PDH"])
        r = run_moves(two_buses(), [[0, 2, 0, 4]])
        self.assertEqual(r["buses"][0]["chain"], ["roboRIO", "A", "C", "B", "D", "PDH"])
        self.assertTrue(r["buses"][0]["orderConfirmed"], "moveDevice leaves the check to the question Save asks (decision 277)")

    def test_a_drop_lands_where_the_line_was_drawn(self):
        # The line before place 1 (right after the roboRIO): D goes first.
        r = run_moves(two_buses(), [[0, 4, 0, 1]])
        self.assertEqual(r["buses"][0]["chain"], ["roboRIO", "D", "A", "B", "C", "PDH"])
        self.assertEqual(r["out"], [1])
        # The line before place 4 (above D): A goes after C, counted as the chain read before the drag.
        r = run_moves(two_buses(), [[0, 1, 0, 4]])
        self.assertEqual(r["buses"][0]["chain"], ["roboRIO", "B", "C", "A", "D", "PDH"])
        self.assertEqual(r["out"], [3])

    def test_nothing_goes_before_the_roborio_or_after_the_pdh(self):
        r = run_moves(two_buses(), [[0, 2, 0, 0], [0, 1, 0, 99]])
        self.assertEqual(r["buses"][0]["chain"], ["roboRIO", "A", "C", "D", "B", "PDH"])
        self.assertEqual(r["out"], [1, 4])

    def test_the_roborio_and_the_pdh_stay_put(self):
        r = run_moves(two_buses(), [[0, 0, 0, 3], [0, 5, 0, 1], [0, 5, 1, None]])
        self.assertEqual(r["out"], [-1, -1, -1])
        self.assertEqual(r["buses"], two_buses())

    def test_to_another_bus_in_place_and_both_unchecked(self):
        r = run_moves(two_buses(), [[0, 2, 1, 1], [0, 1, 1, 1]])
        self.assertEqual(r["buses"][1]["chain"], ["roboRIO", "A", "B"])
        self.assertEqual(r["buses"][0]["chain"], ["roboRIO", "C", "D", "PDH"])
        self.assertFalse(r["buses"][0]["orderConfirmed"])
        self.assertFalse(r["buses"][1]["orderConfirmed"])

    def test_the_bus_list_still_puts_it_at_the_far_end_before_the_pdh(self):
        b = two_buses()
        b[1]["chain"] = ["roboRIO", "X", "PDH"]
        r = run_moves(b, [[0, 1, 1, None]])
        self.assertEqual(r["buses"][1]["chain"], ["roboRIO", "X", "A", "PDH"])
        self.assertEqual(r["out"], [2])


class EditorUsesOneMoveTest(unittest.TestCase):
    def test_arrows_list_and_drop_all_call_move(self):
        paint = block(W, "  function paintEditor() {")
        self.assertIn('const place = move(bi, i, bi, to < 0 ? i - 1 : i + 2);', paint)
        self.assertIn("const place = move(bi, editing.buses[bi].chain.indexOf(name), to, null);", paint)
        self.assertNotIn("[chain[i - 1], chain[i]] = ", paint, "no second way to reorder")
        self.assertIn("const place = move(d.from, ", block(W, "  function dragUp(e) {"))

    def test_every_move_marks_the_buses_it_changed(self):
        mv = block(W, "  function move(from, i, to, at) {")
        self.assertIn("moveDevice(editing.buses, from, i, to, at)", mv)
        self.assertIn("if (place >= 0) { changed.add(editing.buses[from]); changed.add(editing.buses[to]); }", mv)
        opened = block(W, "  function openEditor(reorder) {")
        self.assertIn("changed = new Set();", opened)
        self.assertIn("changed.add(editing.buses[i]);", opened, "the order a cut suggests is a change too")

    def test_keyboard_controls_stay(self):
        sec = block(W, "  function busSection(bus, bi) {")
        for s in ('data-up="${i}"', 'data-down="${i}"', 'data-move="${esc(n)}"', 'aria-label="Move ${esc(n)} up"',
                  'aria-label="Move ${esc(n)} down"'):
            self.assertIn(s, sec)

    def test_each_device_row_is_a_handle_with_a_grip(self):
        sec = block(W, "  function busSection(bus, bi) {")
        self.assertIn('data-dev="${esc(n)}"', sec)
        self.assertIn('<span class="grip" aria-hidden="true" data-tip="wiring.drag">⠿</span>', sec)
        self.assertIn('const FIXED = ["roboRIO", "PDH"];', W)


class EveryBusAtOnceTest(unittest.TestCase):
    """Decision 278: stacked, each in its cable color, scrolling inside the editor."""

    def test_one_section_per_bus_in_its_color(self):
        paint = block(W, "  function paintEditor() {")
        self.assertIn('<div class="bus-list">${editing.buses.map(busSection).join("")}</div>', paint)
        sec = block(W, "  function busSection(bus, bi) {")
        self.assertIn('<section class="bus-edit bus-band" data-busi="${bi}" style="--c:${esc(hexOf(bus, bi))}"', sec)
        self.assertIn('<h4 id="we-bus-${bi}">${swatchFor(bus, bi)}${esc(labelOf(bus))}', sec)
        self.assertIn('${esc(portOf(bus) || "S?")}', sec, "a SystemCore bus shows its port")
        self.assertIn("(data.palette || {})[colorNow(b, i)]", W, "the colors come from /api/wiring")

    def test_no_bus_picker_and_no_hold_to_switch(self):
        for gone in ("data-bus=", "SPRING_MS", "editBus", "wiring.bus-pick"):
            self.assertNotIn(gone, W)
        self.assertNotIn('"wiring.bus-pick"', read("tips.js"))

    def test_a_drop_goes_into_the_section_under_it(self):
        aim = block(W, "  function aim(box, x, y) {")
        self.assertIn('const sec = nearest($$(".bus-edit", list));', aim)
        self.assertIn("if (i >= 0 && (at === i || at === i + 1)) return;", aim, "no line where it already is")
        self.assertIn('if (bi !== drag.from) sec.classList.add("drop-in");', aim)

    def test_the_buses_scroll_inside_the_editor(self):
        self.assertIn("#w-editor > .bus-list { flex: 1 1 auto; min-height: 150px; overflow-y: auto;", CSS)
        self.assertIn('const list = $(".bus-list", box), r = list.getBoundingClientRect()', block(W, "  function edgeScroll(box) {"))
        self.assertIn("list.scrollTop = keep;", block(W, "  function paintEditor() {"), "a repaint keeps the scroll")

    def test_a_yellow_or_white_band_still_shows(self):
        self.assertIn("background: var(--c); box-shadow: inset 0 0 0 1px var(--edge); }", CSS)


class AskOnSaveTest(unittest.TestCase):
    """Decision 277: the checkbox is gone; Save asks, one dialog, a row per bus in its color."""

    def test_no_checkbox(self):
        self.assertNotIn("I checked this order on the robot", W)
        self.assertNotIn('id="we-ok"', W)

    def test_save_asks_about_changed_and_never_checked_buses(self):
        self.assertIn('$("#we-save", box).onclick = askThenSave;', block(W, "  function paintEditor() {"))
        ask = block(W, "  function askThenSave() {")
        self.assertIn(".filter(({ b }) => changed.has(b) || !b.orderConfirmed);", ask)
        self.assertIn("if (!ask.length) { save(); return; }", ask, "nothing to ask: straight to the preview")
        self.assertIn("<h2>Did you check this CAN cable order on the robot?</h2>", ask)
        self.assertIn('value="yes" data-tip="wiring.order-yes"> Yes, I followed the cable</label>', ask)
        self.assertIn('value="no" data-tip="wiring.order-no"> Not yet</label>', ask)
        self.assertIn('<fieldset class="order-q bus-band" style="--c:${esc(hexOf(b, i))}">', ask)
        self.assertIn('ask.forEach(({ b }, k) => { b.orderConfirmed = answers[k] === "yes"; });', ask)
        self.assertIn("Answer for ${labelOf(ask[first].b)} first: Yes or Not yet.", ask)


class PointerDragTest(unittest.TestCase):
    def test_pointer_events_not_html_drag(self):
        # HTML drag events never fire for a finger: one pointer path for mouse, pen and touch.
        for s in ("draggable", "dragstart", "ondrop", ".setData("):
            self.assertNotIn(s, W)
        paint = block(W, "  function paintEditor() {")
        for s in ("box.onpointerdown = dragDown;", "box.onpointermove = dragMove;", "box.onpointerup = dragUp;",
                  "box.onpointercancel = box.onlostpointercapture = () => dragCancel();"):
            self.assertIn(s, paint)
        down = block(W, "  function dragDown(e) {")
        self.assertIn("e.currentTarget.setPointerCapture(e.pointerId)", down)
        self.assertIn('e.target.closest("input, select, button, label")', down, "its fields and buttons keep their press")
        self.assertIn('e.pointerType === "mouse" && e.button !== 0', down)

    def test_a_tap_is_not_a_drag(self):
        self.assertIn("const DRAG_PX = 6", W)
        move = block(W, "  function dragMove(e) {")
        self.assertIn("if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < DRAG_PX) return;", move)
        self.assertIn("if (!d.on) return;   // a tap or a click, not a drag", block(W, "  function dragUp(e) {"))

    def test_escape_puts_it_back_and_still_reaches_abort(self):
        key = block(W, "  function dragKey(e) {")
        self.assertIn("e.preventDefault();", key)
        self.assertNotIn("stopPropagation", key, "Esc must still reach app.js, which stops a running test")
        self.assertIn('document.addEventListener("keydown", dragKey, true);', W)
        self.assertIn('document.removeEventListener("keydown", dragKey, true);', W)
        self.assertIn("Move canceled.", W)

    def test_every_move_is_said_aloud(self):
        self.assertIn('sr.setAttribute("aria-live", "polite");', W)
        self.assertIn("sayDrag(`${d.name} moved to place ${place} on ${labelOf(to)}.`", W)
        self.assertEqual(W.count("sayDrag(`${name} moved to place ${place} on "), 2, "the arrows and the bus list too")

    def test_the_look(self):
        self.assertIn("ol.chain-edit li[data-dev] { cursor: grab; touch-action: none;", CSS)
        self.assertIn("ol.chain-edit li.drop-before::before, ol.chain-edit li.drop-after::after", CSS)
        self.assertIn("ol.chain-ghost { position: fixed;", CSS)
        self.assertRegex(CSS, r"grid-template-columns: 1em 2em 1fr 5em auto")
        self.assertIn("prefers-reduced-motion: no-preference", CSS)

    def test_a_long_editor_scrolls_under_a_held_drag(self):
        self.assertIn("edgeScroll(box);", block(W, "  function lift(box) {"))
        self.assertIn("cancelAnimationFrame(d.raf);", block(W, "  function endDrag() {"))

    def test_the_tips_say_how(self):
        tips = read("tips.js")
        self.assertTrue(re.search(r'"wiring\.drag": \["Drag the row', tips))
        self.assertIn('"wiring.order-yes"', tips)
        self.assertIn('"wiring.order-no"', tips)


if __name__ == "__main__":
    unittest.main()
