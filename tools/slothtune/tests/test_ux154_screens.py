"""UX 154, the per-screen findings of the 11-26 critique: Motors folds its expert panels and no longer
lists itself; one picked rail item; Troubleshoot's file chips say their result in words; every gain
says what it does, and YAGSL, PDH and CAN FD explain themselves; Systems has one picker and speaks in
inches; Tune's Earlier runs get room; the plot's x unit stays on the axis line; no card inside a card;
no skipped heading level on Live."""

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


def node(js):
    return subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout.strip()


class MotorsFoldsItsExpertPanels(unittest.TestCase):
    def setUp(self):
        self.src = read("motors.js")

    def test_override_and_policy_start_folded_with_a_summary(self):
        for pid in ("ovr-panel", "rules-panel"):
            tag = re.search(rf'<details class="panel motors-fold" id="{pid}"[^>]*>', self.src)
            self.assertIsNotNone(tag, pid)
            self.assertNotIn(" open", tag.group(0), f"{pid} starts folded")
        self.assertIn('<span class="small muted" id="ovr-sum">Connect to a robot to use it.</span></summary>', self.src)
        self.assertIn("Its three judges and each motor type's limits.", self.src)
        # The override's table of limits sits inside the fold, and an override that is on opens it.
        fold = self.src.split('id="rules-panel"')[1].split("</details>")[0]
        self.assertIn('<tbody id="motor-kinds"></tbody>', fold)
        self.assertIn('if (left > 0 && !$("#ovr-panel", root).open) $("#ovr-panel", root).open = true;', self.src)

    def test_decision_144_safety_design_is_unchanged(self):
        fold = self.src.split('id="ovr-panel"')[1].split("</details>")[0]
        self.assertRegex(fold, r'<button id="ovr-go" class="btn danger"[^>]*\bdisabled>Keep running past shutoff</button>')
        self.assertIn('<option value="" selected disabled>Pick a motor</option>', self.src)
        self.assertIn("if (await confirmOverride(name, secs)) override(secs);", self.src)

    def test_the_live_section_is_not_named_for_the_tool(self):
        # Its first heading is the rail's "Also here" label: "Motors" listed Motors inside Motors.
        live = self.src.split('id="motors-live"')[1]
        first = re.search(r"<h2[^>]*>([^<]+)</h2>", live).group(1)
        self.assertNotEqual(first.strip(), "Motors")
        self.assertEqual(first, "Motor guard: heat and current")


class OnePickedRailItem(unittest.TestCase):
    def test_select_marks_one_item_for_a_shared_section(self):
        src = read("howto.js")
        # Wiring's cable order and its save share the map: both used to take the picked edge.
        self.assertNotIn("const on = b._sec === sec;", src)
        self.assertIn("const one = mine.find(b => key(b) === picked[tab]) || mine.find(b => $(\".next-chip\", b)) || mine[0];", src)
        self.assertIn("const on = b === one;", src)
        self.assertIn("select(tab, b._sec, true, b)", src)


class TroubleChipsSayTheResult(unittest.TestCase):
    def test_each_chip_leads_with_its_result_in_words(self):
        src = read("trouble.js")
        strip = src.split("function lintStrip()")[1].split("\n  }\n")[0]
        self.assertIn('const LEAD = { ok: "None found", warn: "Maybe", bad: "Found", idle: "Not checked" };', strip)
        self.assertIn("${LEAD[c.state] || LEAD.idle}: ${lower(c.name)}", strip)
        self.assertIn('ok: "Checked: the robot runs these files"', strip)
        # The words are visible, so the hidden one is gone and the symbol is for the eye only.
        self.assertNotIn('class="vw"', strip)
        self.assertIn('<span aria-hidden="true">${Verdict.GLYPH[st]}</span>', strip)


class EveryGainSaysWhatItDoes(unittest.TestCase):
    def test_tune_pid_lines_lead_with_plain_words(self):
        src = read("tune.js")
        for loop in ("Steer", "Drive"):
            for gain, words in (("kP", "pulls to the target: "), ("kI", "fixes a miss that stays: "), ("kD", "brakes the swing: ")):
                self.assertRegex(src, rf'\["{loop}/{gain}", "{gain}", "{re.escape(words)}', f"{loop} {gain}")
        self.assertIn('["Steer/IZone", "IZone", "degrees: kI only works this close"]', src)

    def test_systems_gains_carry_a_hint(self):
        src = read("systems.js")
        for k in ("kP", "kI", "kD", "iZone", "kS", "kV", "kA", "kG", "kCos"):
            self.assertRegex(src, rf"\b{k}: \"[a-z][^\"]+\"", k)
        self.assertIn('value="${n4(g.value)}">${gainHint(k)}</label>', src)

    def test_yagsl_pdh_and_can_fd_explain_themselves(self):
        learn = read("learn.js")
        self.assertRegex(learn, r"(?m)^    pdh: \{ title: ")
        terms = learn.split("const TERMS")[1].split("];")[0]
        for phrase, key in (("YAGSL", "yagsl"), ("PDH", "pdh"), ("CAN FD", "can_fd")):
            self.assertIn(f'["{phrase}", "{key}"]', terms)
        self.assertIn('Learn.term("yagsl", "YAGSL")', read("motors.js"))
        bring = read("bringup.js")
        self.assertIn('Learn.term("pdh", "PDH")', bring)
        self.assertIn('Learn.term("yagsl", "YAGSL")', bring)
        self.assertIn('data-learn="pdh">PDH ports</span>', read("wiring.js"))
        self.assertIn("lines.map(l => `<li>${Learn.link(l, 2)}</li>`)", read("live.js"))


class SystemsHasOnePicker(unittest.TestCase):
    def setUp(self):
        self.src = read("systems.js")

    def test_one_picker_in_the_left_column(self):
        self.assertNotIn('class="seg" id="sys-pick"', self.src)
        self.assertIn('<nav class="panel sys-groups" aria-labelledby="sys-groups-h">', self.src)
        self.assertIn('<div id="sys-pick" class="small"></div></nav>', self.src)
        self.assertNotIn("function paintGroups", self.src)
        # Motors are a plain line, not a second row of pills; only a mechanism is a button.
        self.assertNotIn('g.motors.map(m => `<span class="chip">', self.src)
        self.assertIn('<button class="sys-mech', self.src)

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_the_scale_reads_in_team_units(self):
        lines = self.src.splitlines()
        start = next(i for i, x in enumerate(lines) if "const teamUnit = s =>" in x)
        js = ("const positional = s => s && (s.kind === 'PIVOT' || s.kind === 'ELEVATOR');\n"
              + "\n".join(lines[start:start + 2])
              + "\nconsole.log(JSON.stringify(['ELEVATOR', 'PIVOT', 'FLYWHEEL'].map(k => teamUnit({ kind: k }))));")
        el, piv, fly = json.loads(node(js))
        self.assertEqual((el["word"], el["many"]), ("inch", "inches"))
        self.assertAlmostEqual(el["per"], 0.0254)
        self.assertAlmostEqual(piv["per"], 3.141592653589793 / 180)
        self.assertEqual(fly["word"], "RPM")
        self.assertAlmostEqual(9.549296585513721 * fly["per"], 1.0)   # 1 wheel RPM per RPM
        self.assertIn("one ${tu.word} of it is", self.src)
        self.assertIn("edits.unitsPerRadian = +e.target.value / tu.per", self.src)
        self.assertIn("(the robot code counts ${esc(s.units)}; this page shows ${tu.many})", self.src)
        self.assertNotIn("one meter of it", self.src)


class TuneEarlierRunsGetRoom(unittest.TestCase):
    def test_the_left_column_is_rebalanced(self):
        css, src = read("style.css"), read("tune.js")
        self.assertIn(".tune-left .gain { grid-template-columns: minmax(0, max-content) minmax(56px, 1fr);", css)
        self.assertIn("#history table.t th, #history table.t td { padding: 3px 6px; }", css)
        self.assertIn('<div id="podcmp" class="small" hidden></div>', src)
        self.assertIn("box.hidden = !html;", src)
        self.assertNotIn("Every pod already has these gains.", src)
        # "(every pod)" moved to the unit line, so a short name sits beside its box.
        self.assertNotIn('" (every pod)"', src)
        self.assertIn("${unit}, every pod", src)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PlotUnitOnTheAxisLine(unittest.TestCase):
    PROBE = r"""
const fs = require("fs"); const calls = [];
global.window = {};
global.document = { documentElement: {}, createElement: () => ({ style: {}, classList: { add() {}, toggle() {} }, appendChild() {}, after() {} }) };
global.getComputedStyle = () => ({ getPropertyValue: () => "#123456" });
const g = new Proxy({}, { get: (t, k) => k === "measureText" ? (s => ({ width: String(s).length * 7 }))
  : k === "fillText" ? ((s, x, y) => calls.push([String(s), x, y])) : (k in t ? t[k] : () => {}), set: (t, k, v) => { t[k] = v; return true; } });
const canvas = { clientWidth: 600, clientHeight: 300, getContext: () => g, after() {}, addEventListener() {},
  parentElement: { appendChild() {}, querySelector: () => null }, closest: () => null };
eval(fs.readFileSync(PATH, "utf8") + "\nglobalThis.Plot = Plot;");
try { Plot.draw(canvas, { series: [{ x: [0, 1, 2, 3, 4, 5], y: [0, 1, 2, 3, 4, 5] }], xlabel: "s" }); } catch (e) { /* past the axes */ }
console.log(JSON.stringify(calls));
"""

    def test_the_unit_shares_the_tick_labels_line(self):
        calls = json.loads(node(self.PROBE.replace("PATH", json.dumps(os.path.join(WEB, "plot.js")))))
        # Decision 204: a short unit rides on the last tick ("5 s"): alone at the axis's end it took the
        # last tick's place and read as a tick ("4, s").
        unit = [c for c in calls if re.fullmatch(r"-?\d+(\.\d+)? s", c[0])]
        self.assertEqual(len(unit), 1)
        self.assertNotIn("s", [c[0] for c in calls], "never a bare unit where a tick would be")
        ticks = [c for c in calls if re.fullmatch(r"-?\d+(\.\d+)?", c[0]) and c[1] != 4]   # x ticks (y ticks sit at x=4)
        self.assertTrue(ticks)
        self.assertEqual({c[2] for c in ticks}, {unit[0][2]}, "the unit sits on the tick labels' line, not under it")
        # It is the last tick, and no tick label runs into it.
        self.assertTrue(all(c[1] + 7 * len(c[0]) < unit[0][1] for c in ticks))


class NoCardInsideACard(unittest.TestCase):
    def test_empty_states_are_plain(self):
        self.assertIn('<div id="empty-run" class="empty-state">', read("tune.js"))
        self.assertIn('<div id="field-empty" class="empty-state" hidden></div>', read("live.js"))
        rule = re.search(r"(?m)^\.empty-state \{([^}]*)\}", read("style.css")).group(1)
        for prop in ("border", "background", "box-shadow"):
            self.assertNotIn(prop, rule)


class NoSkippedHeadingLevel(unittest.TestCase):
    def test_live_side_panels_are_h2(self):
        src = read("live.js")
        markup = src.split("root.innerHTML = `")[1].split("`;")[0]
        self.assertNotIn("<h3", markup, "disconnected, Live went h1 to h3 'What looks wrong'")
        self.assertIn('<h2 class="h-sub" data-tip="live.flags">What looks wrong</h2>', markup)


if __name__ == "__main__":
    unittest.main()
