"""Decisions 577 and 578: a saved run opened from Runs stays on screen, beside its own test's controls, and every
kind of run is drawn from what it recorded. The pure parts run under Node; the wiring is pinned in the source."""

import json
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(HERE, "web", name), encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


TUNE = read("tune.js")


def cut(start, end):
    a = TUNE.index(start)
    return TUNE[a:TUNE.index(end, a)]


def node(src):
    out = subprocess.run(["node", "-"], input=src, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout.strip().splitlines()[-1])


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class TheRunAskedForStays(unittest.TestCase):
    """The page's own functions, with a slow list of runs: the order things came in is what went wrong."""

    STUBS = r"""
const LOOPS = { steer: { test: "steer_step" }, drive: { test: "drive_step" }, slip: { test: "slip" } };
const STAGE_LOOPS = { pod: ["steer", "drive"], whole: ["steer", "drive", "slip"] };
let loop = "steer", stage = "pod", current = null, latestSeq = 0, opened = [];
const list = [{ file: "s", test: "steer_step" }, { file: "d", test: "drive_step" }];
function openLatest(l, test) { opened.push(test); current = { test, _file: "newest" }; }
function show(doc) { current = doc; }
function setStage(s) { stage = s; setLoop(loop); }
"""

    def after(self, doc, then=""):
        saved = cut("  let asked = null;", "  async function loadHistory() {")
        when = re.search(r"    if \((\(!current \|\| .*?\) && list\.length)\) openLatest\(list, test\);", TUNE).group(1)
        setloop = "function setLoop(l) { loop = l; asked = null; }"
        self.assertIn("    loop = l;\n    asked = null;\n", TUNE)
        return node(self.STUBS + saved + setloop + f"""
const history = () => {{ const test = LOOPS[loop].test; if ({when}) openLatest(list, test); }};
showSaved({json.dumps(doc)});
history();
{then}
console.log(JSON.stringify({{ loop, stage, shown: current && current._file, opened }}));""")

    def test_its_own_test_is_picked_and_it_stays(self):
        self.assertEqual(self.after({"test": "drive_step", "_file": "mine"}), {"loop": "drive", "stage": "pod", "shown": "mine", "opened": []})
        self.assertEqual(self.after({"test": "slip", "_file": "mine"}), {"loop": "slip", "stage": "whole", "shown": "mine", "opened": []})

    def test_a_run_no_test_here_makes_stays_until_a_test_is_picked(self):
        self.assertEqual(self.after({"test": "can_load", "_file": "mine"})["shown"], "mine")
        got = self.after({"test": "can_load", "_file": "mine"}, 'setLoop("drive"); history();')
        self.assertEqual((got["shown"], got["opened"]), ("newest", ["drive_step"]))

    def test_everyone_who_opens_a_run_goes_this_way(self):
        self.assertIn("    show: showSaved,\n", TUNE)
        self.assertIn("(current && (current.test === test || current === asked))", TUNE, "a lookup already on its way")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class EveryKindIsDrawn(unittest.TestCase):
    def lines(self, doc):
        doc = dict({"channels": {}, "report": {}}, **doc)
        got = node('const COLORS = ["--s0", "--s1", "--s2", "--s3"], U = { sys: u => u === "radians" ? { label: "degrees", k: 57.3 } : { label: u || "", k: 1 } };\n'
                   + "const modIdx = (ch, k) => Object.keys(ch).filter(c => c.endsWith('.' + k)).map(c => +c.slice(1).split('.')[0]);\n"
                   + "const times = (a, k) => (a || []).map(v => v == null ? v : v * k);\n"
                   + cut("  const mechOf = ", "\n  }\n\n") + "\n  }\n"
                   + f"const d = {json.dumps(doc)}; console.log(JSON.stringify(otherSeries(d, d.channels, d.channels.t || [])));")
        return {s["label"]: s for s in got}

    def test_an_arm_is_its_angle_in_degrees_beside_what_it_was_told(self):
        ch = {"t": [0, 1], "pos": [0, 1], "vel": [5, 5], "sp": [0, 2], "goal": [2, 2]}
        got = self.lines({"test": "system_step", "channels": ch, "report": {"system": {"name": "Arm", "kind": "PIVOT", "units": "radians"}}})
        self.assertEqual({k: v["y"] for k, v in got.items()}, {"goal": [114.6, 114.6], "told": [0, 114.6], "Arm": [0, 57.3]})

    def test_a_flywheel_is_its_speed(self):
        got = self.lines({"test": "system_step", "channels": {"t": [0], "pos": [9], "vel": [2000]}, "report": {"system": {"name": "Shooter", "kind": "FLYWHEEL"}}})
        self.assertEqual({k: v["y"] for k, v in got.items()}, {"Shooter": [2000]})

    def test_a_line_with_no_reading_is_left_out(self):
        self.assertEqual(list(self.lines({"test": "system_hold", "channels": {"t": [0], "amps": [None], "limit": [30]}})), ["current limit"])
        self.assertEqual(self.lines({"test": "motor_test", "channels": {"t": [0], "m0.amps": [None]}}), {})

    def test_the_port_finder_draws_only_the_ports_that_drew(self):
        got = self.lines({"test": "pdh_map", "channels": {"t": [0, 1], "pdh0": [0, 0], "pdh12": [0, 9]}})
        self.assertEqual(list(got), ["port 12"])

    def test_the_bus_is_a_percent(self):
        self.assertEqual(self.lines({"test": "can_load", "channels": {"t": [0], "util": [0.5]}})["CAN bus in use"]["y"], [50])


class Said(unittest.TestCase):
    def test_every_test_that_moves_a_motor_has_a_name(self):
        app = read("app.js")
        names = app[app.index("TEST_NAME = {"):app.index("const testName")]
        moves = re.search(r"const MOVES = \[(.*?)\]", app, re.S).group(1)
        self.assertEqual([m for m in re.findall(r'"(\w+)"', moves) if not re.search(rf"\b{m}: \"", names)], [])

    def test_the_page_and_the_robot_agree_on_what_moves_a_motor(self):
        """Decision 579: a test the robot waits for a hold on is one the page shows Hold to run for."""
        java = os.path.join(os.path.dirname(os.path.dirname(HERE)), "common", "slothtune", "java", "frc", "lib", "slothtune")
        robot = {}
        for f in os.listdir(java):
            if f.endswith("Procedure.java") and f != "Procedure.java":
                with open(os.path.join(java, f), encoding="utf-8") as fh:
                    text = fh.read()
                name = re.search(r'String name\(\)\s*\{\s*return "(\w+)"', text).group(1)
                robot[name] = re.search(r"boolean spinsWheels\(\)\s*\{\s*(?://[^\n]*\s*)*return (\w+);", text).group(1) == "true"
        self.assertGreater(len(robot), 20)
        moves = re.findall(r'"(\w+)"', re.search(r"const MOVES = \[(.*?)\]", read("app.js"), re.S).group(1))
        self.assertEqual(sorted(moves), sorted(k for k, v in robot.items() if v))

    def test_an_empty_graph_drops_the_last_ones_legend(self):
        plot = read("plot.js")
        self.assertIn("legend(canvas, [], []);", plot[:plot.index("const left = series.filter")])


if __name__ == "__main__":
    unittest.main()
