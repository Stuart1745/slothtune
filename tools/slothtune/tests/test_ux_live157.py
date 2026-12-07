"""Decision 157, the live slice of the 11-26 re-score.

1. A running test showed nothing in the work area: Tune kept "No run yet / Start here" and a disabled
   "Try the practice pod", the bar said only "Running.", and Systems showed an empty graph. Now the
   work area draws the run live (setpoint against each tested pod, from the robot's live numbers ten
   times a second, app.js RunLive), the bar and the work area say "step 4 of 12" when the test's plan
   makes that true (testplan.py, mirroring the robot's own timelines), and the bar also carries the
   voltage and deadman chips it covers.
2. ABORT left only a 3.2 s toast. Now the row stays where the test's row was: "Stopped by ABORT at
   10:43 AM · motors idle" once the robot says so (anything else said instead), announced once,
   focus untouched, until Dismiss, Esc a second time or the next test.
"""

import os
import re
import unittest
from unittest import mock

from slothtune import server, testplan
from slothtune.link import TestResult

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(HERE, "web")
JAVA = os.path.join(os.path.dirname(os.path.dirname(HERE)), "common", "slothtune", "java", "frc", "lib", "slothtune")


def read(name, base=WEB):
    with open(os.path.join(base, name), encoding="utf-8") as fh:
        return fh.read()


def body(src, start, end="\n}\n"):
    i = src.index(start)
    return src[i:src.index(end, i)]


class TheStepsAreTheRobots(unittest.TestCase):
    """testplan mirrors the procedures: the step the bar says is the step the robot is on."""

    def test_the_steer_patterns_are_the_robots(self):
        java = read("SteerStepProcedure.java", JAVA)
        for name, key in (("STANDARD", 0), ("SMALL", 1), ("LARGE", 2)):
            arr = re.search(r"static final double\[\] %s = \{([^}]*)\}" % name, java).group(1)
            self.assertEqual([float(x) for x in arr.split(",")], [float(x) for x in testplan.STEER_PATTERNS[key]], name)
        self.assertIn('ctx.args.get("hold_s", 0.6, 0.2, 3)', java)
        self.assertIn('ctx.args.get("settle_s", 0.5, 0.2, 2)', java)
        self.assertIn('timeline.totalS()', java, "progress is time over the timeline's total")

    def test_the_drive_speeds_are_the_robots(self):
        java = read("DriveStepProcedure.java", JAVA)
        self.assertIn("return new double[] {0.5 * cap, cap, 0, -0.5 * cap, -cap, 0};", java)
        self.assertIn("return new double[] {0.25 * cap, 0.5 * cap, cap, 0.5 * cap, 0, -0.5 * cap, 0};", java)
        self.assertIn('ctx.args.get("align_s", 0.6, 0.3, 2)', java)
        self.assertEqual(testplan.DRIVE_MOVES, [0.5, 1.0, 0, -0.5, -1.0, 0])
        self.assertEqual(testplan.DRIVE_BLOCKS, [0.25, 0.5, 1.0, 0.5, 0, -0.5, 0])
        env = read("TestEnvironment.java", JAVA)
        moves = [m for m, can in re.findall(r"\n  (\w+)\((?:true|false), (true|false)\)[,;]", env) if can == "true"]
        self.assertEqual(sorted(moves), sorted(testplan.CHASSIS_MOVES))

    def test_the_levels_are_the_robots(self):
        # Decisions 266-267: "level" 0 gentle, 1 normal (the default), 2 flat out.
        lvl = read("DriveLevel.java", JAVA)
        self.assertIn('return (int) Math.round(args.get("level", NORMAL, GENTLE, FLAT_OUT));', lvl)
        for name, n in (("GENTLE", testplan.LEVEL_GENTLE), ("NORMAL", testplan.LEVEL_NORMAL), ("FLAT_OUT", testplan.LEVEL_FLAT_OUT)):
            self.assertIn("static final int %s = %d;" % (name, n), lvl)
        steer = read("SteerStepProcedure.java", JAVA)
        self.assertIn("return level == DriveLevel.GENTLE ? 1 : level == DriveLevel.FLAT_OUT ? 2 : 0;", steer)
        self.assertEqual(testplan.STEER_LEVEL_PATTERN, {0: 1, 1: None, 2: 2})
        self.assertIn('args.has("pattern") ? (int) args.get("pattern", 0) : levelPattern(DriveLevel.of(args))', steer)
        drive = read("DriveStepProcedure.java", JAVA)
        for name, values in (("GENTLE_MOVES", testplan.DRIVE_GENTLE_MOVES), ("GENTLE_BLOCKS", testplan.DRIVE_GENTLE_BLOCKS)):
            arr = re.search(r"static final double\[\] %s = \{([^}]*)\}" % name, drive).group(1)
            self.assertEqual([float(x) for x in arr.split(",")], [float(x) for x in values], name)
        self.assertIn("private static final double STOPPING_DECEL = %s;" % testplan.DRIVE_STOPPING_DECEL, drive)
        self.assertIn("static final double FLAT_OUT_SPACE_FRACTION = %s;" % testplan.DRIVE_FLAT_OUT_SPACE_FRACTION, drive)
        self.assertIn("return new double[] {v, 0, -v, 0};", drive)
        self.assertIn("return STOPPING_DECEL * (-hold + Math.sqrt(hold * hold + 2 * room / STOPPING_DECEL));", drive)

    def test_level_plans(self):
        self.assertEqual(testplan.plan("steer_step", {"level": 0})["steps"], 8, "gentle: the small steps")
        self.assertEqual(testplan.plan("steer_step", {"level": 2})["targets"], testplan.STEER_PATTERNS[2])
        self.assertEqual(testplan.plan("steer_step", {"level": 2, "pattern": 0})["steps"], 12, "a pattern sent wins")
        self.assertEqual(testplan.plan("steer_step", {"level": 9})["targets"], testplan.STEER_PATTERNS[2], "clamped")
        self.assertEqual(testplan.plan("drive_step", {"level": 0}, "FIELD", 2.0)["targets"], testplan.DRIVE_GENTLE_MOVES)
        self.assertEqual(testplan.plan("drive_step", {"level": 0}, "BLOCKS", 0.25)["targets"],
                         [v / 2 for v in testplan.DRIVE_GENTLE_BLOCKS], "under a 0.5 m/s cap, scaled by cap / 0.5")
        self.assertEqual(testplan.plan("drive_step", {"level": 2}, "BLOCKS", 4.1, space_m=1.0)["targets"], [4.1, 0, -4.1, 0])
        p = testplan.plan("drive_step", {"level": 2}, "FIELD", 4.1, space_m=6.0)
        v = p["targets"][0]
        self.assertEqual((p["steps"], p["targets"][1:]), (4, [0, -v, 0]))
        # The robot's excursion model: furthest + v^2/(2 x 2.0) + 0.15, 5% inside the floor.
        self.assertAlmostEqual(v * 0.8 + v * v / 4 + 0.15, 0.95 * 6.0, places=9)
        self.assertEqual(testplan.drive_flat_out_mps(4.1, 30.0), 4.1, "room enough: the cap")
        self.assertEqual(testplan.drive_flat_out_mps(4.1), 4.1, "no floor known: the cap")
        for env, cap in (("SIM", 2.0), ("BLOCKS", 1.0), ("FIELD", 3.0)):
            self.assertEqual(testplan.plan("drive_step", {"level": 1}, env, cap), testplan.plan("drive_step", {}, env, cap),
                             "normal is today's plan")

    def test_a_mechanisms_moves_are_its_legs(self):
        java = read("SystemStepProcedure.java", JAVA)
        self.assertIn("return legs.isEmpty() ? 0 : Math.min(1.0, (double) leg / legs.size());", java)
        self.assertEqual(testplan.plan("system_step", {"moves": 2})["steps"], 3)
        self.assertEqual(testplan.plan("system_step", {"moves": 4})["steps"], 5)
        self.assertEqual(testplan.plan("system_step", {"moves": 9})["steps"], 7, "clamped to 6 moves")
        self.assertEqual(testplan.plan("system_step", {"moves": 4}, positional=False)["steps"], 3, "up, up, down")

    def test_plans(self):
        p = testplan.plan("steer_step", {"pattern": 1})
        self.assertEqual((p["steps"], p["lead_s"], p["hold_s"]), (8, 0.5, 0.6))
        self.assertEqual(testplan.plan("steer_step", {"hold_s": 9})["hold_s"], 3, "clamped like TestArgs.get")
        self.assertEqual(testplan.plan("steer_step", {"s0": 5, "s1": 0, "s3": 9})["targets"], [5, 0], "up to the first gap")
        self.assertEqual(testplan.plan("drive_step", {}, "SIM", 2.0)["targets"], [1.0, 2.0, 0, -1.0, -2.0, 0])
        self.assertEqual(testplan.plan("drive_step", {}, "BLOCKS", 1.0)["steps"], 7)
        for test in ("drive_ff", "slip", "spin", "capture", "system_id"):
            self.assertIsNone(testplan.plan(test, {}), "no fixed plan: the bar says percent")

    def test_step_from_progress(self):
        p = testplan.plan("steer_step", {})          # 0.5 s settle, then 12 steps of 0.6 s: 7.7 s
        total = 0.5 + 12 * 0.6
        self.assertEqual(testplan.step(p, 0), (0, 12), "settling first")
        self.assertEqual(testplan.step(p, 0.4 / total), (0, 12))
        self.assertEqual(testplan.step(p, 0.6 / total), (1, 12))
        self.assertEqual(testplan.step(p, (0.5 + 3.5 * 0.6) / total), (4, 12))
        self.assertEqual(testplan.step(p, (0.5 + 3 * 0.6) / total), (4, 12), "a boundary is the next step (Timeline.indexAt)")
        self.assertEqual(testplan.step(p, 1), (12, 12))
        legs = testplan.plan("system_step", {"moves": 2})
        self.assertEqual([testplan.step(legs, x) for x in (0, 1 / 3, 2 / 3, 1)], [(1, 3), (2, 3), (3, 3), (3, 3)])
        self.assertIsNone(testplan.step(None, 0.5))

    def test_the_server_keeps_the_step_while_it_runs(self):
        seen = []

        class Link:
            def environment(self):
                return {"active": "SIM", "speed_cap": 1.0}

            def gains(self):
                return {}

            def run_test(self, test, module, args, on_status=None):
                total = 0.5 + 12 * 0.6
                on_status({"state": "RUNNING", "message": "Running.", "progress": (0.5 + 3.5 * 0.6) / total, "seq": 7})
                seen.append(dict(server.S.test_state))
                on_status({"state": "WAITING", "message": "Hold the deadman.", "progress": 0.5, "seq": 7})
                seen.append(dict(server.S.test_state))
                return TestResult(test=test, module=module, args=args, accepted=False, message="Refused.")

        with mock.patch.object(server.S, "link", Link()), mock.patch.object(server.S, "test_state", {}):
            server.S.run_test_sync("steer_step", "FL", {"pattern": 0})
        self.assertEqual(seen[0]["plan"]["steps"], 12)
        self.assertEqual(seen[0]["step"], (4, 12))
        self.assertIsNone(seen[1]["step"], "no step while it waits for the deadman")


class TheWorkAreaShowsTheRun(unittest.TestCase):
    def setUp(self):
        self.app, self.tune, self.sys, self.html = read("app.js"), read("tune.js"), read("systems.js"), read("index.html")

    def test_each_live_poll_adds_a_row_before_the_screens_hear_it(self):
        poll = body(self.app, "async function pollLive() {")
        self.assertLess(poll.index("RunLive.take(App.live);"), poll.index('App.emit("live", App.live);'))
        take = body(self.app, "  function take(L) {", "\n  }\n")
        self.assertIn('st.state !== "RUNNING" || st.seq !== t.seq', take, "never the numbers from before it")
        self.assertIn("wrap180(sp[m] - s0)", take, "a step never jumps a turn")
        self.assertIn("U.fps(", take, "drive in ft/s")

    def test_tune_puts_the_run_where_the_result_goes(self):
        self.assertRegex(self.tune, r'<div id="live-run" class="stack" hidden>\s*<p class="small" id="live-head">')
        self.assertIn('<canvas class="plot" id="live-plot"', self.tune, "the same plot as the result")
        live = body(self.tune, "  function paintLive(L) {", "\n  }\n")
        self.assertIn("liveViews(on);", live)
        self.assertIn("App.stepWords(t)", live)
        self.assertIn("if (key === liveDrawn) return;", live, "redrawn only when a row comes in")
        views = body(self.tune, "  function liveViews(on) {", "\n  }\n")
        for el in ("#empty-run", "#run-view", "#practice-flag"):
            self.assertIn(f'$("{el}", root).hidden = on', views, el + " gives way to the live run")
        self.assertIn("if (liveOn) { liveOn = false; liveViews(false); }", self.tune, "the result replaces it")
        self.assertIn('App.on("live", L => { if (root.classList.contains("on")) { paintLive(L); paintEncWarn(); paintSync(); } });', self.tune)

    def test_systems_never_shows_an_empty_graph_mid_run(self):
        on = body(self.sys, '  App.on("live", L => {', "\n  });\n")
        self.assertIn("if (!mine || !drawLive()) drawOther(L);", on)
        other = body(self.sys, "  function drawOther(L) {", "\n  }\n")
        self.assertIn("App.RunLive.series()", other)
        self.assertIn("if (note._html !== head)", other, "the note is written only when it changes")
        self.assertIn("if (key === otherKey) return;", other)
        take = body(self.sys, "  function takeLive(L) {", "\n  }\n")
        self.assertNotIn("return !!liveRun;", take, "the last run's rows are not shown as this one's")

    def test_the_bar_says_the_step_only_when_it_is_true(self):
        paint = body(self.app, "function paintHeader() {")
        self.assertIn("Array.isArray(t.step) ? t.step : null", paint)
        self.assertIn("`step ${step[0]} of ${step[1]}`", paint)
        self.assertIn('p > 0 && p < 1 ? barW + " done"', paint, "else how much is done, as before")

    def test_the_bar_carries_the_chips_it_covers(self):
        banner = self.html[self.html.index('<div id="banner"'):self.html.index('<nav class="tabs"')]
        status = re.search(r'<div class="banner-text" role="status"[^>]*>(.*?)</div>', banner).group(1)
        for chip in ("banner-bus", "banner-dead"):
            self.assertIn(f'id="{chip}"', banner)
            self.assertNotIn(chip, status, "outside the live region")
        self.assertIn('setChip($("#bus-chip"), ...busChip(live));', self.app)
        self.assertIn('setChip($("#banner-bus"), ...busChip(live));', self.app, "the header's thresholds and colors")
        self.assertIn('setChip($("#banner-dead"), ...deadman);', self.app)
        self.assertIn('setChip($("#deadman-chip"), ...deadman);', self.app)
        css = read("style.css")
        self.assertIn(".banner > .chip { flex: none; font-size: 14px;", css)


class AbortLeavesAMark(unittest.TestCase):
    def setUp(self):
        self.app, self.html, self.css = read("app.js"), read("index.html"), read("style.css")

    def test_no_toast_for_a_stopped_test(self):
        fn = body(self.app, "async function abortNow(quiet) {")
        self.assertIn("if (running) holdStop();", fn)
        self.assertNotIn("Stopped. ABORT sent to the robot.", self.app, "the row holds it, not a 3.2 s toast")
        self.assertIn('else if (!quiet) App.toast("Esc always sends ABORT. Nothing was running.");', fn)

    def test_the_row_holds_it_in_its_own_box(self):
        banner = self.html[self.html.index('<div id="banner"'):self.html.index('<nav class="tabs"')]
        self.assertIn('<div id="banner-stop" class="banner-stop" hidden>', banner)
        self.assertRegex(banner, r'<button id="stop-dismiss" class="btn"[^>]*>Dismiss</button>')
        self.assertLess(banner.index('id="banner-stop"'), banner.index('id="banner-abort"'), "ABORT keeps its corner")
        self.assertIn(".banner.stop > :not(#banner-stop, #banner-abort) { display: none; }", self.css)
        paint = body(self.app, "function paintHeader() {")
        self.assertIn("setHidden(banner, !(running || stopped));", paint)
        self.assertIn("over = (running || stopped) && LAPTOP.matches", paint, "it lies over the header like the test's row")

    def test_said_once_and_focus_left_alone(self):
        self.assertIn('<div id="stop-say" class="sr" role="status"></div>', self.html)
        self.assertNotIn("stop-say", self.html[self.html.index('<div id="banner"'):self.html.index('<nav class="tabs"')],
                         "outside the row that appears and disappears")
        paint = body(self.app, "function paintStop() {")
        self.assertIn('if (v.kind !== "unsure" && stopHeld.said !== v.kind)', paint)
        hold = body(self.app, "function holdStop() {")
        self.assertNotIn(".focus()", hold, "focus is not stolen")
        dismiss = body(self.app, "function dismissStop() {")
        self.assertIn('if (had !== $("#stop-dismiss") && had !== document.body) return;', dismiss)

    def test_idle_only_when_the_robot_says_so(self):
        v = body(self.app, "function stopVerdict() {")
        self.assertIn('st.state === "RUNNING" || st.state === "WAITING"', v)
        self.assertIn("volts > 1", v)
        self.assertIn("duty > 0.08", v)
        self.assertIn("the robot is not connected", v)
        self.assertIn("`at ${at} · motors idle`", v)

    def test_esc_again_puts_it_away_and_still_sends_abort(self):
        esc = body(self.app, 'document.addEventListener("keydown", e => {', "\n});\n")
        i = esc.index("if (stopHeld && !testRunning() && !barRunning()")
        self.assertLess(i, esc.index("if (testRunning() || (!open && !card && !e.defaultPrevented)) abortNow();"))
        self.assertIn('abortNow(true);\n      if (stopHeld.verdict === "idle") dismissStop();', esc)

    def test_the_next_test_puts_it_away(self):
        run = body(self.app, "  async _runTest(", "\n  },\n")   # decision 177: runTest guards, _runTest runs
        self.assertLess(run.index("clearStop();"), run.index('this.api("/api/test"'))
        paint = body(self.app, "function paintHeader() {")
        self.assertIn("if (stopHeld && running && status.seq != null && status.seq !== stopHeld.seq) clearStop();", paint)

    def test_twelve_hour_local_time(self):
        clock = re.search(r"const clock12 = (d => `.*`);", self.app).group(1)
        self.assertIn("d.getHours() % 12 || 12", clock)
        self.assertIn('d.getHours() < 12 ? "AM" : "PM"', clock)
        self.assertIn('String(d.getMinutes()).padStart(2, "0")', clock)

    def test_ink_reads_in_both_themes(self):
        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

        def ratio(a, b):
            a, b = lum(a), lum(b)
            return (max(a, b) + 0.05) / (min(a, b) + 0.05)

        dark_at = self.css.index("@media (prefers-color-scheme: dark)")
        light = dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", self.css[:dark_at]))
        dark = dict(light)
        dark.update(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\b", self.css[dark_at:self.css.index("color-scheme: dark", dark_at)]))
        for theme in (light, dark):
            self.assertGreaterEqual(ratio(theme["--ink"], theme["--bg"]), 4.5, "idle: ink on gray")
            self.assertGreaterEqual(ratio(theme["--ink"], theme["--bad-bg"]), 4.5, "not idle: ink on the red tint")
            self.assertGreaterEqual(ratio(theme["--bad"], theme["--bad-bg"]), 4.5, "the 20 px word")
            self.assertGreaterEqual(ratio(theme["--bad"], theme["--bg"]), 3, "the mark and the edge")
        self.assertIn('"banner.dismiss": [', read("tips.js"))


if __name__ == "__main__":
    unittest.main()
