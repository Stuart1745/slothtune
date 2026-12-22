"""Decisions 238, 243, 246 and 249: every drive-train auto-tune, in order, each goal confirmed.

Its own file so it runs beside test_ux_219_220 (tools/run_tests.py runs one process per file): these drive whole
practice auto-tunes and take about 75 s."""
import os
import unittest

from slothtune import autotune as A

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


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


if __name__ == "__main__":
    unittest.main()
