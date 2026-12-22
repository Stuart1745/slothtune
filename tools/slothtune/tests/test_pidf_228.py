"""Decision 228: feedforward first, then PID, in one auto-tune.

Its own file so it runs beside test_ux_219_220 (tools/run_tests.py runs one process per file): these drive whole
practice auto-tunes and take about 100 s."""
import os
import unittest

from slothtune import autotune as A

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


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


if __name__ == "__main__":
    unittest.main()
