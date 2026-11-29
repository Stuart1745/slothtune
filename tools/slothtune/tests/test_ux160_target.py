"""Decision 160, the TARGET slice of the 11-27 re-score: what runs where, starting a test safely, and
keyboard focus.

1. [P1] Tune's "Run on" choice names the live target: "Simulator", "Robot 1745" (the project's team),
   "Robot (not connected)"; the gains line says "running on the simulator", not "on the robot".
2. The test bar says what is driven and where ("Steering · front left", "Running on the simulator"),
   shows the robot's Enabled/Disabled as a chip, and no longer says "RUNNING  Running.".
3. [P2 audit] Starting a test keeps keyboard focus on its button: one helper (App.whileRunning) locks
   it the app's way instead of ``disabled``, in Tune, Systems, Calibrate, Wiring and Bring-up.
4. A motor never starts on one click: the bar says what is about to move for 1 s, and Esc or ABORT
   cancels before anything is sent. Practice-pod runs start at once.
5. One Run after a run: Tune's result card lost its own "Run again"; Run itself reads "Run again".
6. The motion mark is a play triangle with motion lines, not a turning (refresh) arrow.
7. Ctrl+Enter presses the screen's Run, Ctrl+Shift+Enter its Apply live; never one key, never Space.
8. [P2] A refusal of what a person just tried is said beside that control until the next action.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from slothtune import server

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    a, b = lum(a), lum(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def themes(css):
    dark_at = css.index("@media (prefers-color-scheme: dark)")
    light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[:dark_at]))
    dark = dict(light)
    dark.update(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", css[dark_at:css.index("color-scheme: dark", dark_at)]))
    return light, dark


def body(src, start, end):
    i = src.index(start)
    return src[i:src.index(end, i + len(start))]


class RunOnNamesTheLiveTarget(unittest.TestCase):
    def setUp(self):
        self.app, self.tune = read("app.js"), read("tune.js")

    def test_the_words(self):
        tw = body(self.app, "  targetWord() {", "  },")
        self.assertIn('if (!this.connected()) return "Robot (not connected)";', tw)
        self.assertIn('return this.simTarget() ? "Simulator" : robotName() || "Robot";', tw)
        ow = body(self.app, "  onWhat() {", "  },")
        self.assertIn('return this.simTarget() ? "the simulator" : robotName() || "the robot";', ow)
        self.assertIn('return st.team ? `Robot ${st.team}` : (st.robot && st.robot.name) || "";', self.app)

    def test_tune_says_it(self):
        self.assertIn('if (b.dataset.t === "robot" && b.textContent !== App.targetWord()) b.textContent = App.targetWord();', self.tune)
        self.assertIn("`running on ${App.onWhat()}`", self.tune)
        self.assertNotIn('"running on the robot"', self.tune)

    def test_the_server_gives_the_team(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".wpilib"))
            with open(os.path.join(d, ".wpilib", "wpilib_preferences.json"), "w", encoding="utf-8") as fh:
                json.dump({"teamNumber": 9990}, fh)
            proj = mock.Mock(path=d)
            proj.name = "Test"
            with mock.patch.object(server.S, "project", proj), mock.patch.object(server.S, "link", None):
                self.assertEqual(server.api_state(None)["team"], 9990)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class TheBarSaysWhatAndWhere(unittest.TestCase):
    def setUp(self):
        self.app = read("app.js")

    def run_js(self, expr):
        src = self.app
        parts = [src[src.index("const ABBR = "):src.index("const abbr = ")], "const abbr = n => ABBR[n] || n;",
                 body(src, "const POD_WORD = ", "/** What a test"), body(src, "const STATE_ON = ", "/** The test row is up"),
                 "const App = {};"]
        js = "\n".join(parts) + f"\nconsole.log(JSON.stringify({expr}));"
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout)

    def test_no_running_twice(self):
        out = self.run_js('[sayNew("Running.", "RUNNING"), sayNew("Sending to the robot...", "SENDING"), sayNew("", "RUNNING"),'
                          ' sayNew("Enable the robot (Teleop or Test) to start.", "WAITING"), STATE_ON.RUNNING]')
        self.assertEqual(out, [False, False, False, True, "Running on"])

    def test_what_it_drives(self):
        out = self.run_js('[runWho("steer_step", "FL"), runWho("steer_step", "frontright"), runWho("drive_step", "ALL"), runWho("capture", "ALL")]')
        self.assertEqual(out, ["front left", "front right", "every wheel", ""])

    def test_the_bar_lines_and_mode_chip(self):
        paint = body(self.app, "function paintHeader(", "const LAPTOP = ")
        self.assertIn('say($("#banner-state"), [testName(test), runWho(test, t.module, t.args)].filter(Boolean).join(" · "));', paint)
        self.assertIn('${STATE_ON[state] || cap(state.toLowerCase()) + " on"} ${App.onWhat()}${news ? ": " + news : "."}', paint)
        self.assertNotIn('" · " + (status.state || t.state || "")', paint, "the old 'Steering · RUNNING'")
        self.assertIn('setChip($("#banner-mode"), MODE_WORD[live.mode] || live.mode', paint)
        self.assertIn('<span id="banner-mode" class="chip" data-tip="header.mode" hidden></span>', read("index.html"))


class FocusStaysOnRun(unittest.TestCase):
    FILES = {"tune.js": '$("#run", root).disabled = true', "systems.js": '$("#sys-run", root).disabled = true',
             "calibrate.js": '$("#ac-run", root).disabled = true', "wiring.js": "b.disabled = true;",
             "bringup.js": "b.disabled = true;"}

    def test_no_run_button_is_disabled_to_lock_it(self):
        for name, old in self.FILES.items():
            src = read(name)
            self.assertNotIn(old, src, name)
            self.assertIn("App.whileRunning(", src, name)

    def test_one_helper_locks_the_apps_way(self):
        app = read("app.js")
        helper = body(app, "App.whileRunning = async (btn, work, result) => {", "\n};")
        self.assertNotIn(".disabled", helper, "disabled drops focus to the page")
        self.assertIn('btn.setAttribute("data-run-held", ""); paintTestLock();', helper)
        self.assertIn("if (had && lost && !btn.isConnected) {", helper, "focus moves only when the button vanished")
        lock = body(app, "function paintTestLock() {", "\n}")
        self.assertIn('b.hasAttribute("data-run-held") || (busy', lock)


class AMotorWaitsASecond(unittest.TestCase):
    def setUp(self):
        self.app = read("app.js")

    def test_run_test_counts_down_before_it_sends(self):
        rt = body(self.app, "  async runTest(test, module = \"ALL\", args = {}, opts = {}) {", "\n  },")
        self.assertLess(rt.index("this.startSoon("), rt.index('this.api("/api/test"'), "the countdown comes before the test is sent")
        self.assertIn("if (MOVES.includes(test) && !opts.counted", rt)
        self.assertIn("throw this.cancelled();", rt)
        self.assertEqual(int(re.search(r"const START_MS = (\d+);", self.app).group(1)), 1000)

    def test_esc_and_abort_cancel_it(self):
        self.assertIn("return !!starting || !!(", self.app, "Esc sees the countdown as a running test")
        ab = body(self.app, "async function abortNow(quiet) {", "\n}")
        self.assertLess(ab.index("if (starting) {"), ab.index("holdStop()"))
        self.assertIn("endStart(false);", ab)
        self.assertIn("if (starting) return true;", body(self.app, "function barRunning() {", "\n}"))
        # Touchscreen support (11-28): by touch there is no Esc, so the line says ABORT alone (test_ux_touch).
        self.assertIn('say($("#banner-msg"), `${cap(starting.what)} on ${App.onWhat()}. ${typeof Touch !== "undefined" && Touch.on() ? "Tap ABORT, or the button again, to cancel." : "Esc or ABORT cancels."}`);', self.app)

    def test_every_motor_start_waits_and_practice_does_not(self):
        tune = read("tune.js")
        run = body(tune, "  async function run() {", "\n  }\n")
        self.assertLess(run.index("App.startSoon("), run.index("applyEdits()"), "typed gains are not sent before the second")
        practice = run[run.index('if (target === "practice") {'):run.index("} else {")]
        self.assertNotIn("startSoon", practice)
        self.assertIn("App.startSoon(", read("autotune.js"))
        self.assertEqual(read("systems.js").count("App.startSoon("), 2, "auto-tune start and continue")
        self.assertIn('App.startSoon("spins the robot in place"', read("calibrate.js"))


class OneRunButton(unittest.TestCase):
    def test_tune_run_reads_run_again(self):
        t = read("tune.js")
        self.assertIn("const again = !!current && current.test === LOOPS[loop].test && !!current.practice === (target === \"practice\");", t)
        self.assertNotIn('id="run-again"', t)


class TheMarkReadsAsStart(unittest.TestCase):
    def test_play_triangle_not_a_turning_arrow(self):
        css = read("style.css")
        mark = re.search(r"--move-mark: url\(\"([^\"]*)\"\)", css).group(1)
        self.assertNotIn("A5.6", mark, "the arc of the turning arrow read as Refresh")
        self.assertIn("fill='black'", mark, "a filled play triangle")
        self.assertEqual(len(re.findall(r"M[\d.]+ [\d.]+h", mark)), 3, "three motion lines")


class Shortcuts(unittest.TestCase):
    def setUp(self):
        self.app = read("app.js")

    def test_ctrl_enter_presses_the_screens_run(self):
        h = body(self.app, 'document.addEventListener("keydown", e => {\n  if (e.key !== "Enter"', "\n});")
        self.assertIn('if (e.key !== "Enter" || !(e.ctrlKey || e.metaKey) || e.altKey || e.repeat) return;', h)
        self.assertIn('keyTarget(e.shiftKey ? "[data-key-apply]" : "[data-key-run]")', h)
        self.assertIn("b.click();", h, "a press of the button: the countdown, locks and refusals all apply")
        self.assertNotIn('e.key === " "', h)
        self.assertNotIn("Space", h)

    def test_announced(self):
        for name, bid, keys in (("tune.js", "run", "Control+Enter"), ("tune.js", "apply", "Control+Shift+Enter"),
                                ("systems.js", "sys-run", "Control+Enter"), ("systems.js", "sys-apply", "Control+Shift+Enter")):
            tag = re.search(r'<button[^>]*id="%s"[^>]*>' % bid, read(name)).group(0)
            self.assertIn(f'aria-keyshortcuts="{keys}"', tag, bid)
            self.assertIn("data-key-" + ("apply" if "Shift" in keys else "run"), tag, bid)
        tips = read("tips.js")
        self.assertIn("Ctrl+Enter presses it from anywhere on this screen", tips)
        self.assertIn("Ctrl+Shift+Enter presses it", tips)


class RefusalsStayBesideTheControl(unittest.TestCase):
    def setUp(self):
        self.app = read("app.js")

    def test_the_helper_and_its_place(self):
        self.assertIn('<div id="refusal" class="refusal" role="alert" hidden>', read("index.html"))
        self.assertIn("App.refuse = (el, msg) => {", self.app)
        # Put away by the next action, before that action is itself refused.
        self.assertIn('window.addEventListener("click", e => {', self.app)
        self.assertIn("App.refuse(b, BUSY_WHY);", self.app)
        self.assertIn("App.refuse(b, App.state.readonly_why || RO_SHORT);", self.app)
        self.assertNotIn("App.toast(BUSY_WHY", self.app)

    def test_tools_refuse_beside_their_button(self):
        self.assertIn("App.refuse(runB, e.message);", read("tune.js"))
        self.assertNotIn("The test did not run", read("tune.js"), "not a dialog")
        self.assertIn('App.refuse($("#sys-run", root) || b, e.message);', read("systems.js"))
        # Merged with decision 160's TOKENS slice: one name for the Where chip ("Say where the robot is first").
        self.assertIn("App.refuse(b, 'Say where the robot is first: On blocks", read("wiring.js"))
        self.assertIn("App.refuse(b, 'Say where the robot is first: On the floor", read("calibrate.js"))

    def test_it_reads_in_both_themes(self):
        for th in themes(read("style.css")):
            self.assertGreaterEqual(ratio(th["--ink"], th["--warn-bg"]), 4.5)
            self.assertGreaterEqual(ratio(th["--warn"], th["--warn-bg"]), 4.5, "the bold word")
            self.assertGreaterEqual(ratio(th["--warn"], th["--panel"]), 3.0, "its edge")
        rule = re.search(r"(?m)^\.refusal \{([^}]*)\}", read("style.css")).group(1)
        self.assertIn("border: 1px solid var(--warn)", rule, "a full edge, never a bar down one side")
        self.assertIn("position: fixed", rule, "pinned: it moves nothing on the page")


if __name__ == "__main__":
    unittest.main()
