"""Decision 721: typed words about a status light, or about parts coming loose, offer the lookup.

Start here's box found problems only. "Spark blinking red" listed the CAN problem and the LED strips, and
"wheel fell off" listed the robot that tips over. Both have a better answer that is not a problem's walk:
the Status lights view says what each color and blink means, and Build quality reads the runs and logs for
what is coming loose. The search now names the lookups its words fit, and the page offers them first."""

import re
import unittest
from pathlib import Path

from slothtune import findproblem as F
from slothtune import server

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")
BLINKS = (WEB / "blinks.js").read_text(encoding="utf-8")


def views(q):
    return [v["view"] + (":" + v["device"] if v.get("device") else "") for v in F.lookups(q)]


class Lights(unittest.TestCase):
    def test_a_light_with_a_color_or_a_blink(self):
        for q in ("red light blinking", "status light blinking", "orange light", "status blinking", "the light is flashing green"):
            self.assertEqual(views(q), ["lights"], q)

    def test_a_named_device_opens_on_that_device(self):
        for q, device in (("spark blinking red", "SPARK MAX"), ("spark max light magenta", "SPARK MAX"), ("spark flex solid magenta", "SPARK Flex"),
                          ("rio light red", "roboRIO"), ("roboRIO status light", "roboRIO"), ("radio light off", "VH-109 radio"), ("rsl", "RSL"),
                          ("robot signal light not on", "RSL"), ("navx red", "navX"), ("PDH blinking", "REV PDH"), ("blinkin light red", "Blinkin"),
                          ("canandgyro flashing", "Canandgyro"), ("systemcore led yellow", "SystemCore")):
            self.assertEqual(views(q), ["lights:" + device], q)

    def test_the_devices_are_the_status_lights_views_own(self):
        own = set(re.findall(r'^    "([^"]+)": \{ pic: ', BLINKS, re.M))
        self.assertGreaterEqual(len(own), 10)
        for _word, name in F.LIGHT_DEVICES:
            self.assertIn(name, own)

    def test_the_robots_own_leds_are_the_led_problem(self):
        for q in ("leds dark", "led strip stuck on red", "lights dont work", "led pattern wrong"):
            self.assertEqual(views(q), [], q)
            self.assertEqual(F.find(q)[0], "leds_dark", q)
        self.assertEqual(views("underglow blinking red"), [])

    def test_a_color_or_a_device_alone_is_not_a_light(self):
        for q in ("radio off", "max speed", "robot code red", "communications red", "spark not on the can bus", "arm falls", "wheel backwards",
                  "the auto won't start on red", "gyro drifts", ""):
            self.assertEqual(views(q), [], q)


class Loose(unittest.TestCase):
    def test_what_fell_off_or_keeps_coming_loose(self):
        for q in ("wheel fell off", "chain came off", "wire came loose", "loose wire", "bolts keep coming loose", "connector popped off",
                  "it rattles loose", "screws loosen", "the plug came unplugged"):
            self.assertEqual(views(q), ["quality"], q)

    def test_what_falls_is_not_what_fell_off(self):
        for q in ("arm falls", "arm fell", "robot fell over", "ball pops out of the intake", "not working out", "battery unplugged", "elevator drops"):
            self.assertEqual(views(q), [], q)

    def test_both_at_once(self):
        self.assertEqual(views("spark light blinking after its wire came loose"), ["lights:SPARK MAX", "quality"])


class Api(unittest.TestCase):
    def test_the_search_names_the_lookups(self):
        r = server.api_symptoms_find({"q": "spark blinking red"})
        self.assertEqual(r["views"], [{"view": "lights", "device": "SPARK MAX"}])
        self.assertTrue(r["ids"])
        self.assertEqual(server.api_symptoms_find({"q": "rsl"}), {"ok": True, "q": "rsl", "ids": [], "views": [{"view": "lights", "device": "RSL"}]})

    def test_only_the_words_that_are_read(self):
        self.assertEqual(server.api_symptoms_find({"q": "x" * F.LONGEST + " red light blinking"})["views"], [])


class Page(unittest.TestCase):
    def test_a_lookup_is_a_card_before_the_problems(self):
        out = JS[JS.index("  function pickOutHtml() {"):JS.index("  function wireFind() {")]
        self.assertIn('<button class="ts-pick-card" data-view="lights" data-device="${esc(v.device || "")}" data-tip="trouble.lights" data-quiet>', out)
        self.assertIn('<button class="ts-pick-card" data-view="quality" data-tip="trouble.quality" data-quiet>', out)
        self.assertIn('${looks.map(look).join("")}${found.map(s =>', out)

    def test_six_cards_in_all(self):
        # Six cards fit a laptop's window under the question; a lookup takes one of the six.
        self.assertIn('.slice(0, 6 - findLooks().length);', JS)
        self.assertIn('.filter(v => v && (v.view === "lights" || v.view === "quality")).slice(0, 2);', JS)
        self.assertEqual(F.LIMIT, 6)

    def test_a_lookup_alone_is_not_a_miss(self):
        self.assertIn('const findMiss = () => !!findQ.trim() && !!findIds && !findFound().length && !findLooks().length;', JS)

    def test_the_card_opens_the_view(self):
        wire = JS[JS.index("  function wireFind() {"):JS.index("  function paintFind() {")]
        self.assertIn('if (b.dataset.view === "lights") { showLights(Blinks.DEVICES[b.dataset.device] ? b.dataset.device : lightsDevice, null); return; }', wire)
        self.assertIn('homeView = "quality"; lightsFrom = null; lightsReturn = null;', wire)
        self.assertIn('if (!bq && !bqBusy) loadBq();', wire)

    def test_old_lookups_do_not_outlive_their_words(self):
        find = JS[JS.index("  function findNow() {"):JS.index("  function pickHtml() {")]
        self.assertIn('if (!q) { findIds = null; findViews = []; findRead = []; paintFind(); return; }', find)   # findRead: decision 740
        self.assertIn('findViews = (r && r.views) || [];', find)
        self.assertIn('.catch(() => { if (seq === findSeq) { findIds = null; findViews = []; findRead = []; paintFind(); } });', find)

    def test_the_line_over_the_question_counts_both(self):
        self.assertIn('`${looks === 1 ? "A lookup" : "Two lookups"}${n ? ` and ${n === 1 ? "1 problem" : n + " problems"}` : ""} ${', JS)
        self.assertIn('looks + n === 1 ? "fits" : "fit"} those words. Pick one, or clear the box for the nine choices.`;', JS)


if __name__ == "__main__":
    unittest.main()
