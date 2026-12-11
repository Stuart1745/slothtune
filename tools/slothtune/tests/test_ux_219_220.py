"""Stuart 12-05, at the robot: decisions 215 (a run from another day says its day; Tune opens the newest
finished run), 216 (auto-tune says where it is and how long is left), 219 (the header's chips are icons
with their words in the tip, and no "2 more") and 220 (the version on screen, and whether it is the
newest)."""
import os
import re
import unittest
from unittest import mock

from slothtune import autotune as A, buildinfo, server

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class TheVersion(unittest.TestCase):
    """220: the commit this runs, from git, and whether it is the newest."""

    def setUp(self):
        buildinfo._cache.update(at=-1e9, info=None)

    def tearDown(self):
        buildinfo._cache.update(at=-1e9, info=None)

    def test_it_names_the_commit_it_runs(self):
        b = buildinfo.info()
        self.assertRegex(b["sha"] or "", r"^[0-9a-f]{40}$")
        self.assertEqual(b["disk"], b["sha"], "nothing moved since this test started")
        self.assertFalse(b["stale"])

    def test_newer_files_on_disk_say_restart(self):
        with mock.patch.object(buildinfo, "RUNNING", dict(buildinfo.RUNNING, sha="0" * 40)):
            self.assertTrue(buildinfo.info()["stale"])

    def test_it_is_cached_not_asked_of_git_every_poll(self):
        buildinfo.info(now=100.0)
        with mock.patch.object(buildinfo, "_git", side_effect=AssertionError("git again")):
            buildinfo.info(now=110.0)

    def test_247_a_stale_answer_comes_back_at_once_and_git_runs_in_the_background(self):
        buildinfo.info(now=100.0)
        import threading
        caller = threading.current_thread()
        seen = []
        real = buildinfo._git
        def spy(*a, **k):
            seen.append(threading.current_thread() is caller)
            return real(*a, **k)
        with mock.patch.object(buildinfo, "_git", side_effect=spy):
            got = buildinfo.info(now=100.0 + buildinfo.TTL_S + 1)
            self.assertIsNotNone(got)
            for th in threading.enumerate():
                if th.name == "buildinfo-refresh":
                    th.join(10)
        self.assertNotIn(True, seen, "no git in the request's own thread")

    def test_the_state_carries_it(self):
        self.assertIn("build", server.api_state(None))

    def test_the_page_shows_it_beside_the_mark(self):
        html = read("index.html")
        self.assertLess(html.index('class="brand"'), html.index('id="build"'))
        self.assertIn('"header.build"', read("tips.js"))
        self.assertIn("Restart to update", read("app.js"))

    def test_only_the_server_fetches_never_an_import(self):
        with open(buildinfo.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotRegex(src.split("def fetch_later")[0], r"_git\(\"fetch\"")
        with open(server.__file__, encoding="utf-8") as fh:
            self.assertIn("buildinfo.fetch_later()", fh.read())


class TheHeaderIcons(unittest.TestCase):
    """219: each status chip is an icon and a short value; the words are its name and lead its tip."""

    def test_every_status_chip_has_an_icon(self):
        html = read("index.html")
        for chip, icon in (("bus-chip", "bolt"), ("battery-chip", "battery"), ("tags-chip", "tag"),
                           ("deadman-chip", "pad"), ("motors-chip", "motor")):
            self.assertRegex(html, rf'id="{chip}"[^>]*data-icon="{icon}"')
            self.assertIn(f'[data-icon="{icon}"]', read("style.css"))

    def test_the_words_stay_for_a_screen_reader_and_the_tip(self):
        js = read("app.js")
        self.assertIn('el.setAttribute("aria-label", text)', js)
        self.assertIn("el.dataset.say = text", js)
        self.assertIn("[el.dataset.say, el.dataset.tipNow]", read("learn.js"))

    def test_explain_and_help_are_icon_buttons_with_names(self):
        html = read("index.html")
        self.assertRegex(html, r'id="explain"[^>]*aria-label="Explain: off"')
        self.assertRegex(html, r'id="help"[^>]*aria-label="Help"')
        self.assertNotIn('b.textContent = on ? "Explain: on"', read("learn.js"), "it would wipe the icon")

    def test_the_banner_keeps_its_words(self):
        # The running-test row has the room, and a person reads it from arm's length.
        self.assertNotRegex(read("index.html"), r'id="banner-(bus|dead)"[^>]*data-icon')


class OldRunsAndTheNewest(unittest.TestCase):
    """215: a 12-03 run's stop read as today's."""

    def test_another_days_run_says_its_day(self):
        js = read("tune.js")
        self.assertIn('`${+m[2]}-${m[3]} `', js)

    def test_tune_opens_the_newest_finished_run(self):
        self.assertIn('here.find(x => !x.outcome || x.outcome === "DONE")', read("tune.js"))


class AutoTuneProgress(unittest.TestCase):
    """216: "I'm not sure what cycle I'm on and how long it needs"."""

    def tuner(self, **kw):
        r = A.PracticeRunner({"Steer/kP": 0.01, "Steer/kD": 0.01, "Steer/kI": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25},
                             surface="blocks")
        return A.AutoTune(r, "steer", **kw), r

    def test_exploring_counts_its_rounds(self):
        t, r = self.tuner(explore=True, check_every=5)
        t._plan_explore(r.gains())
        p = t.progress()
        self.assertEqual((p["phase"], p["explore_total"], p["explore_left"]), ("explore", 9, 8))
        self.assertIsNone(p["round_s"], "no time is guessed before a round has finished")

    def test_the_advice_says_when_it_asks_next_and_how_long_a_round_takes(self):
        t, _ = self.tuner(check_every=5)
        t.round, t.round_s = 7, [30.0, 31.0, 29.0, 90.0, 30.0]
        p = t.progress()
        self.assertEqual((p["phase"], p["next_check"], p["round_s"]), ("advice", 10, 30.0))

    def test_the_panel_says_it(self):
        js = read("autotune.js")
        self.assertIn("Exploring: round ${at} of ${r.explore_total}", js)
        self.assertIn("it stops and asks at round ${r.next_check}", js)
        # Decision 261: one tip per phase, each linking the lesson on that phase's method.
        self.assertTrue(re.search(r'"autotune\.progress\.explore"', read("tips.js")))

    def test_229_exploring_runs_through_and_the_question_counts_from_its_end(self):
        import math
        import time

        best = {"Steer/kP": 0.02, "Steer/kD": 0.005}

        def analyze(doc, g, **_):
            cost = sum(math.log(g[k] / v) ** 2 for k, v in best.items()) * 10
            return {"cost": cost, "score": max(0, min(99, round(99 - cost))),
                    "next": {"title": "lower kP", "action": {"type": "gains", "values": {"Steer/kP": g["Steer/kP"] * 0.9}}}}
        t, _ = self.tuner(explore=True, check_every=5, max_rounds=40)
        with mock.patch.object(A.advisor, "analyze", analyze):
            t.start()
            end = time.time() + 120
            while t.state not in ("paused", "finished", "stopped") and time.time() < end:
                time.sleep(0.02)
            self.assertEqual(t.state, "paused")
            self.assertEqual(t.round, 9 + 5, "the 9-round spread, then 5 rounds of advice, then the question")
            t.stop()
            A.wait(t, 30)

    def test_a_finished_tune_reports_it_too(self):
        t, _ = self.tuner(check_every=5)
        self.assertIn("phase", t.to_json())


class LoopTimer221(unittest.TestCase):
    """221 (Stuart 12-05): the robot says what Sloth Tune's own loop costs, part by part, when it is high."""

    def src(self):
        p = os.path.join(os.path.dirname(WEB), "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune", "SlothTune.java")
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    def test_every_lap_has_a_name_and_every_name_a_lap(self):
        s = self.src()
        names = re.search(r"LOOP_PARTS = \{(.*?)\};", s, re.S).group(1)
        n = len(re.findall(r'"[^"]+"', names))
        laps = sorted({int(x) for x in re.findall(r"\blap\((\d+)\);", s)})
        self.assertEqual(laps, list(range(n)))

    def test_it_reports_at_the_end_of_every_loop_and_only_when_high(self):
        s = self.src()
        body = s[s.index("public void periodic() {"):]
        self.assertIn("loopMark = System.nanoTime();", body[:200])
        self.assertIn("lap(14);\n    loopReport(now);", body.replace("\r\n", "\n"))
        self.assertIn("avgMs > LOOP_WARN_MS && now - loopSaidS >= LOOP_SAY_EVERY_S", s)


class PidfInOneTune228(unittest.TestCase):
    """228 (Stuart 12-05: "do both PID and feed forward in 1 test? PIDF"): feedforward first, then PID."""

    def drive(self, surface):
        from slothtune import plant
        g = {"Drive/kP": 0.1, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": 0.0,
             "Drive/VelPeriodMs": 32.0, "Drive/VelDepth": 8.0}
        return A.PracticeRunner(g, surface=surface)

    def test_on_the_floor_round_1_measures_the_feedforward_and_save_carries_it(self):
        r = self.drive("floor")
        t = A.AutoTune(r, "drive", ff_first=True, check_every=0, max_rounds=3)
        t.start()
        res = A.wait(t, 300)
        self.assertTrue(res["ff_first"])
        first = [p["rounds"][0]["advice"] for p in res["pods"] if p["rounds"]]
        self.assertTrue(first and all(a.startswith("Feedforward measured") for a in first), first)
        self.assertTrue(any(k.startswith("FF/") and k.endswith("/kV") for k in r.gains()), "applied to the robot")
        self.assertTrue(any("the median of" in n for n in res["notes"]), res["notes"])
        # Decision 248: the 12-run stage, not one run.
        self.assertTrue(all("(median of 12 runs)" in p["rounds"][0]["advice"] for p in res["pods"]), [p["rounds"][0]["advice"] for p in res["pods"]])

    def test_236_on_blocks_it_measures_free_wheels_live_and_save_keeps_the_pid(self):
        r = self.drive("blocks")
        t = A.AutoTune(r, "drive", ff_first=True, check_every=0, max_rounds=3)
        t.start()
        res = A.wait(t, 300)
        self.assertTrue(res["ff_on_blocks"])
        self.assertTrue(any("live only" in n for n in res["notes"]))
        first = [p["rounds"][0]["advice"] for p in res["pods"] if p["rounds"]]
        self.assertTrue(first and all(a.startswith("Feedforward on blocks, live only") for a in first), first)
        self.assertTrue(any(k.startswith("FF/") and k.endswith("/kV") for k in r.gains()), "applied live")
        self.assertGreaterEqual(max(len(p["rounds"]) for p in res["pods"]), 2, "the PID tuned on top")
        self.assertIn("const ff = last.loop === \"drive\" && !last.ff_on_blocks;", read("autotune.js"))

    def test_235_feedforward_has_its_auto_tune_and_run_stays_in_view(self):
        js = read("tune.js")
        self.assertIn('loop === "ff" ? "Auto-tune PIDF\\u2026"', js)
        self.assertIn('loop: loop === "ff" ? "drive" : loop, ffFirst: loop === "ff" ? true : undefined', js)
        self.assertIn('class="row run-row"', js)
        self.assertIn(".tune-left .run-row { position: sticky; bottom: 0;", read("style.css"))
        self.assertIn("if (o.ffFirst === true) ffFirst = true;", read("autotune.js"))

    def test_the_dialog_offers_it_for_drive(self):
        js = read("autotune.js")
        self.assertIn('id="at-fffirst"', js)
        self.assertIn("ff_first: ffPick", js)
        self.assertIn('"autotune.fffirst"', read("tips.js"))


class TuneEverything238(unittest.TestCase):
    """238 (Stuart 12-05): every drive-train auto-tune, in order, each from the best of the one before."""

    GAINS = {"Steer/kP": 0.01, "Steer/kD": 0.01, "Steer/kI": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25,
             "Drive/kP": 0.1, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": 0.0,
             "Drive/VelPeriodMs": 32.0, "Drive/VelDepth": 8.0}

    def test_from_blocks_it_runs_every_stage_in_order_and_ends_on_the_floor(self):
        r = A.PracticeRunner(dict(self.GAINS), surface="blocks")
        t = A.FullTune(r, stage_rounds=2, explore=False, ff_runs=2)
        t.start()
        res = A.wait(t, 600)
        self.assertEqual(res["state"], "finished", res["message"])
        # Decision 253: drive backlash first on the floor (skipped on the practice pods: no gear slack).
        self.assertEqual([s["state"] for s in res["stages"]], ["done"] * 5 + ["skipped"] + ["done"] * 3 + ["skipped"] * 2 + ["done"] + ["skipped"] * 2)
        self.assertTrue(res["ff_floor"], "the floor stage measured the feedforward to keep")
        self.assertIn("7 stage(s) tuned", res["message"], "the check and the move aren't tuned stages (305: heading is one)")
        # Decision 243: the feedforward first in each place, each wheel's median of its runs.
        titles = [s["title"] for s in res["stages"]]
        self.assertLess(titles.index("Feedforward on blocks (12 runs, live only)"), titles.index("Drive PID on blocks"))
        self.assertIn("median of 2 run(s)", res["stages"][1]["summary"])
        # Decision 244: what it changed, before and best.
        self.assertTrue(any(c["key"].startswith("FF/") for c in res["changes"]))

    def test_started_on_the_floor_the_blocks_stages_are_skipped(self):
        r = A.PracticeRunner(dict(self.GAINS), surface="floor")
        t = A.FullTune(r, stage_rounds=2, explore=False, ff_runs=2)
        t.start()
        res = A.wait(t, 600)
        self.assertEqual([s["state"] for s in res["stages"]], ["done"] + ["skipped"] * 5 + ["done"] * 3 + ["skipped"] * 2 + ["done"] + ["skipped"] * 2)
        titles = [s["title"] for s in res["stages"]]
        self.assertLess(titles.index("Drive backlash on the floor (3 runs)"), titles.index("Feedforward on the floor (12 runs)"))

    def test_the_page_offers_it_and_saves_every_stage(self):
        js = read("autotune.js")
        self.assertIn('o.full ? "Tune everything"', js)
        self.assertIn("full: !!o.full", js)
        self.assertIn("if (last.full) {", js)
        self.assertIn('id="tuneall"', read("tune.js"))
        self.assertIn('"tune.all"', read("tips.js"))


class TapToHold239(unittest.TestCase):
    """239 (Stuart 12-05): a deadman toggle that any click, tap or key anywhere lets go."""

    def test_any_click_or_key_lets_go_and_abort_is_never_swallowed(self):
        js = read("app.js")
        self.assertIn('document.addEventListener("pointerdown", unlatch, true);', js)
        self.assertIn('document.addEventListener("keydown", unlatch, true);', js)
        self.assertNotIn("e.stopPropagation(); }\n}", js.split("function unlatch")[1][:900])
        self.assertIn("if (App.unlatchDeadman) App.unlatchDeadman();", js.split("async function abortNow")[1][:200])
        self.assertIn('window.addEventListener("blur", () => unlatch());', js)

    def test_it_works_while_a_test_runs_and_never_by_a_key(self):
        js = read("app.js")
        self.assertIn('const TEST_FREE = "#hold, #hold-latch,', js)
        self.assertIn('$("#hold-latch").addEventListener("pointerup", latchDeadman);', js)
        self.assertIn('id="hold-latch"', read("index.html"))
        self.assertIn('"banner.latch"', read("tips.js"))


class ConfirmedGoals249(unittest.TestCase):
    """249 (Stuart 12-05: "it only ran ... the drive train speed once"): every goal met on 3 rounds in a row."""

    def test_a_pod_is_done_only_after_three_met_rounds_in_a_row(self):
        self.assertEqual(A.CONFIRM_ROUNDS, 3)
        from unittest import mock as M
        def analyze(doc, g, **_):
            return {"cost": 0.0, "score": 100, "next": None}
        r = A.PracticeRunner(dict(TuneEverything238.GAINS), surface="blocks")
        with M.patch.object(A.advisor, "analyze", analyze):
            t = A.AutoTune(r, "steer", check_every=0, max_rounds=10)
            t.start()
            res = A.wait(t, 120)
        p = res["pods"][0]
        self.assertEqual(len(p["rounds"]), 3, [x["advice"] for x in p["rounds"]])
        self.assertIn("3 rounds in a row", p["reason"])


class SetpointATurnAway233(unittest.TestCase):
    """233 (Black team 12-05): a setpoint counted near 360 for a wheel reading near 0 is the same angle."""

    def test_a_pod_whose_setpoint_is_a_turn_away_still_moved(self):
        from slothtune import advisor, plant, rehearse
        ch = plant.steer_step(rehearse.STEER_PATTERN, kP=0.01)
        ch["m0.sp"] = [s + 360.0 for s in ch["m0.sp"]]
        rep = advisor.analyze({"test": "steer_step", "channels": ch, "env": "BLOCKS", "outcome": "DONE",
                               "robot": {"modules": ["frontleft"]}}, {"Steer/kP": 0.01})
        self.assertNotIn("frontleft: steering barely moved", [f["title"] for f in rep["findings"]])
        self.assertGreater(rep["modules"]["frontleft"]["moved"], 0.8)


class AbsoluteSteeringGuard223(unittest.TestCase):
    """223 (Stuart 12-05): absolute steering only when every SPARK says so; never an offset taken twice."""

    def src(self, name):
        p = os.path.join(os.path.dirname(WEB), "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune", name)
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    def test_every_spark_is_checked_before_any_offset_is_pushed(self):
        s = self.src("YagslDrivetrainIO.java")
        body = s[s.index("public ApplyResult useAbsoluteSteerFeedback()"):s.index("private String backToMotor()")]
        self.assertLess(body.index("steerSpark(module)"), body.index("drive.useExternalFeedbackSensor();"))
        self.assertLess(body.index("return ApplyResult.failed(String.join(\"; \", why)"), body.index("drive.useExternalFeedbackSensor();"))
        self.assertIn("FeedbackSensor.kAbsoluteEncoder", s)
        self.assertIn("apart(s[1], want) > 0.5", body, "each saved offset read back")

    def test_going_back_puts_every_pod_on_its_motor_encoder_at_the_right_scale(self):
        s = self.src("YagslDrivetrainIO.java")
        back = s[s.index("private String backToMotor()"):]
        for step in ("setAngleMotorConversionFactor(360.0 / module.configuration.conversionFactors.angle.gearRatio)",
                     "module.useInternalFeedbackSensor();", "module.getAngleMotor().setPosition(module.getAbsolutePosition());"):
            self.assertIn(step, back)

    def test_a_leftover_offset_is_cleared_only_when_it_is_the_files_own(self):
        s = self.src("YagslDrivetrainIO.java")
        clear = s[s.index("public ApplyResult clearLeftoverSteerOffsets()"):]
        self.assertIn("apart(s[1], want) <= 0.5", clear)
        self.assertIn("cfg.absoluteEncoder.zeroOffset(0);", clear)
        self.assertIn("PersistMode.kPersistParameters", clear)
        boot = self.src("SlothTune.java")
        self.assertIn("io.clearLeftoverSteerOffsets().message()", boot)

    def test_the_motors_tab_shows_what_is_saved(self):
        self.assertIn('putNum(out, "absZero", a.absoluteEncoder::getZeroOffset, true);', self.src("SparkChannel.java"))




class StallsTold241(unittest.TestCase):
    """241 (12-05 13:12): a deadman stall is the server's or the page's: both say so now."""

    def test_the_server_notes_a_slow_answer(self):
        with open(server.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('_note(f"{self.command} {urlparse(self.path).path} took {took:.2f} s in the server")', src)

    def test_the_page_notes_a_freeze(self):
        self.assertIn('log("page-frozen", { ms: Math.round(en.duration) });', read("uxlog.js"))
        from slothtune import uxreport
        r = uxreport.report([{"e": "page-frozen", "ms": 2300, "t": 1}])
        self.assertEqual(r["page_frozen"][0]["what"], "2+ s")

class TuneEverythingV2_243_246(unittest.TestCase):
    """243-246 (Stuart 12-05): feedforward first (12 runs), the configuration checked and its problems
    fixed in the files, a popup at the end, Tune everything on its own button."""

    def test_the_feedforward_stage_takes_each_wheels_median(self):
        r = A.PracticeRunner(dict(TuneEverything238.GAINS), surface="floor")
        t = A.FeedforwardTune(r, runs=3)
        t.start()
        res = A.wait(t, 300)
        self.assertEqual(res["state"], "finished", res["message"])
        self.assertEqual(res["round"], 3)
        self.assertTrue(all(p["status"] == "done" for p in res["pods"]))
        self.assertTrue(any(c["key"].endswith("/kA") for c in res["changes"]), "on the floor kA is kept too")

    def test_a_backwards_wheel_and_wrong_gearing_are_problems_with_their_fix(self):
        with open(A.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('"fix": self.runner.invert_fix(p.name, "drive")', src)
        self.assertIn("abs(med[\"kV\"] / kv0 - 1) > GEARING_OFF", src)
        self.assertIn('return {"kind": "edit", "file": f"modules/{module}.json", "path": ["inverted", what], "value": not now}', src)
        self.assertIn('if f.get("level") in ("error", "warn") and not f.get("known")]', src)

    def test_the_popup_offers_save_live_and_put_back_and_each_fix(self):
        js = read("autotune.js")
        for s in ('id="at-undo"', 'id="at-live"', 'id="at-keep"', 'data-fix="${i}"', "App.previewAndSave(p.fix",
                  'else if (r && ["finished", "stopped"].includes(r.state) && wasActive) finished(r);'):
            self.assertIn(s, js)

    def test_tune_everything_is_its_own_button_in_the_bar(self):
        js = read("tune.js")
        bar = js[js.index('<div class="row tune-picks"'):js.index('<p class="hint" id="blurb">')]
        self.assertIn('id="tuneall"', bar)
        self.assertNotIn('id="tuneall"', js[js.index('class="row run-row"'):js.index('class="row run-row"') + 400])

class AllFourChecked252(unittest.TestCase):
    """252 (12-05 UX log: ~100 clicks on the four start checks): one box, remembered 30 min in place."""

    def test_one_box_ticks_all_and_a_recent_check_is_remembered(self):
        js = read("autotune.js")
        self.assertIn('id="at-all"', js)
        self.assertIn("all.onchange = () => { boxes.forEach(b => { b.checked = all.checked; }); ready(); };", js)
        self.assertIn("if (c && mins < 30 && c.env === env && c.battery === batteryNow())", js)
        self.assertIn('"autotune.all"', read("tips.js"))

    def test_251_the_chat_apps_are_guarded_and_chrome_is_not(self):
        p = os.path.join(os.path.dirname(WEB), "..", "space_guard.ps1")
        with open(p, encoding="utf-8") as fh:
            src = fh.read()
        line = next(ln for ln in src.splitlines() if ln.startswith("param("))
        for app in ("slack", "Teams", "Discord", "Antigravity IDE"):
            self.assertIn(f'"{app}"', line)
        self.assertNotIn("chrome", line.lower())

class BacklashFirst253(unittest.TestCase):
    def test_the_backlash_stage_takes_each_gearboxs_median_and_names_problems(self):
        with open(A.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('self.slack[p.name] = _median(per[p.name])', src)
        self.assertIn('doc = self._test("drive_backlash", f"drive backlash run {i + 1} of {self.runs}")', src)
        self.assertEqual(A.BACKLASH_RUNS, 3)

class SmartTuning255(unittest.TestCase):
    """255 (Stuart 12-05: "is there a better algorithm"): a model's suggestion, then a Bayesian search."""

    G = {"Steer/kP": 0.004, "Steer/kD": 0.01, "Steer/kI": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25}

    def test_smart_gets_further_than_the_advice_from_a_poor_start(self):
        best = {}
        for method in ("advice", "smart"):
            r = A.PracticeRunner(dict(self.G), surface="blocks")
            t = A.SharedTune(r, "steer", check_every=0, max_rounds=12, method=method)
            t.start()
            res = A.wait(t, 900)
            best[method] = max(x["score"] or 0 for x in res["pods"][0]["rounds"])
        self.assertGreaterEqual(best["smart"], best["advice"], best)
        self.assertGreaterEqual(best["smart"], 95, best)

    def test_round_two_is_the_models_suggestion_within_x2(self):
        r = A.PracticeRunner(dict(self.G), surface="blocks")
        t = A.SharedTune(r, "steer", check_every=0, max_rounds=3, method="smart")
        t.start()
        res = A.wait(t, 600)
        first = res["pods"][0]["rounds"][0]
        self.assertTrue(first["advice"].startswith("Model:"), first["advice"])
        kp2 = res["pods"][0]["rounds"][1]["gains"]["Steer/kP"]
        self.assertLessEqual(kp2, 2 * self.G["Steer/kP"] + 1e-12)

    def test_the_gp_prefers_the_noise_averaged_best(self):
        from slothtune import optimize
        hist = [({"k": 1.0}, 5.0), ({"k": 1.0}, 3.0), ({"k": 1.0}, 4.0), ({"k": 2.0}, 2.9), ({"k": 4.0}, 6.0)]
        self.assertIn(optimize.best_by_mean(hist, ["k"])["k"], (1.0, 2.0))
        nxt = optimize.next_gains(hist, ["k"])
        self.assertTrue(0.5 <= nxt["k"] / optimize.best_by_mean(hist, ["k"])["k"] <= 2.0)

    def test_254_a_clipped_round_does_not_count(self):
        doc = {"channels": {"vbus": [11.0] * 10, "m0.volts": [10.8] * 5 + [2.0] * 5}}
        self.assertTrue(A._clipped(doc))
        doc["channels"]["m0.volts"] = [5.0] * 10
        self.assertFalse(A._clipped(doc))
        # Full output on a battery above the 12 V compensation: the loop's own limit, the same on any battery.
        self.assertFalse(A._clipped({"meta": {"comp_volts": 12.0}, "channels": {"vbus": [12.5] * 10, "m0.volts": [12.0] * 10}}))

    def test_the_page_offers_it_and_averages_three_by_default(self):
        js = read("autotune.js")
        self.assertIn('name="at-search" value="smart"', js)
        self.assertIn('localStorage.getItem("slothtune.autotune.repeats") || AVG_RUNS', js)
        self.assertIn("method: searchPick", js)

class MeasureStages257(unittest.TestCase):
    """257 (Stuart 12-05): slip current, spin and straight line as stages that run several times."""

    def test_tune_everything_ends_on_the_floor_with_spin_straight_and_slip(self):
        titles = [s["title"] for s in A.FullTune.STAGES]
        # Decision 266: spin and straight run at each driving level; slip measures a limit, one size.
        # Decision 305: the heading PID after the straight line, before the wall.
        self.assertEqual(titles[-5:], ["Spin in place (2 runs at each level)", "Straight line (3 runs at each level)",
                                       "Heading hold on the floor (YAGSL's heading PID)",
                                       "Front bumper flat against a wall",
                                       "Slip current against the wall (3 runs)"])

    def test_slip_offers_the_median_limit_as_a_file_change(self):
        class R:
            def modules(self): return ["frontleft"]
            def gains(self): return {}
            def context(self, loop): return {}
            def current_limit_fix(self, a): return {"kind": "edit", "file": "modules/physicalproperties.json", "path": ["currentLimit", "drive"], "value": a}
            n = 0
            def run(self, test):
                R.n += 1
                return {"test": "slip", "_run": None}, "DONE", ""
        vals = iter([48, 52, 50])
        from unittest import mock as M
        with M.patch.object(A.advisor, "analyze", lambda doc, g, **k: {"recommended_a": next(vals), "findings": [], "summary": "ok"}):
            s = A.MeasureStage(R(), "slip", runs=3)
            s.run()
        self.assertEqual(s.found[0]["fix"]["value"], 50)
        self.assertIn("50 A", s.found[0]["title"])


if __name__ == "__main__":
    unittest.main()
