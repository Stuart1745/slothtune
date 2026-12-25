"""Decision 433: the bus-load budget. Frames a second times bits a frame is the share of the bus the
SPARKs' status frames take; a low figure counts only the frames certainly sent, a high one every frame.
It is compared with what the roboRIO measured, and says so only when one of them is a problem."""

import os
import unittest

from slothtune import buildquality as BQ, canbudget as CB, logsummary as L
from slothtune.tests.test_framegaps_427 import links_exist

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
# REVLib 2026's defaults: status 0 every 10 ms, status 1 every 250, status 9 every 100, the rest every 20.
DEFAULT = "10,250,20,20?,20?,20?,20?,20?,20?,100?"


def frames(n=8, periods=DEFAULT):
    return [f"motor {i}|{i}|{periods}" for i in range(1, n + 1)]


def series(lines=None, util=None, enabled=(10.0, 150.0)):
    s = L.Series()
    if lines is not None:
        s[CB.KEY] = [(2.0, lines)]
    if util is not None:
        s[CB.UTIL] = [(float(t), util(float(t))) for t in range(0, 160)]
    s["/DriverStation/Enabled"] = [(0.0, False), (enabled[0], True), (enabled[1], False)]
    return s


def log(lines=None, util=None, name="m.wpilog"):
    return {"name": name, "budget": CB.read(series(lines, util))}


class TheFramesAreRead(unittest.TestCase):
    def test_the_key_is_one_the_summary_reads(self):
        self.assertTrue(any(CB.KEY.startswith(p) for p in L.PREFIXES))
        self.assertTrue(any(CB.UTIL.startswith(p) for p in L.PREFIXES))

    def test_a_line_becomes_ten_frames_with_their_marks(self):
        got = CB.parse(["Shooter|9|10,250d,20,20?,20d?,500,20?,20?,20?,100?", "bad line", "|3|10"])
        self.assertEqual(len(got), 1)
        r = got[0]
        self.assertEqual((r["name"], r["can_id"], len(r["frames"])), ("Shooter", 9, 10))
        self.assertEqual(r["frames"][1], {"ms": 250, "read": False, "sure": True})
        self.assertEqual(r["frames"][3], {"ms": 20, "read": True, "sure": False})
        self.assertEqual(r["frames"][4], {"ms": 20, "read": False, "sure": False})

    def test_the_budget_is_frames_a_second_times_bits(self):
        b = CB.read(series(frames(8)))
        # Certainly sent, a SPARK: 100 + 4 + 50 = 154 frames a second; every frame: 154 + 6 * 50 + 10 = 464.
        self.assertEqual(b["sparks"], 8)
        self.assertAlmostEqual(b["low_pct"], 8 * 154 * 131 / 1e6 * 100, delta=0.06)
        self.assertAlmostEqual(b["high_pct"], 8 * 464 * 160 / 1e6 * 100, delta=0.06)
        self.assertAlmostEqual(b["rio_pct"], 9 * 50 * 160 / 1e6 * 100, delta=0.06)
        self.assertEqual(b["busiest"][0], ["motor 1", 464])
        self.assertIsNone(b["measured"])

    def test_what_was_measured_is_while_enabled(self):
        b = CB.read(series(frames(8), lambda t: 0.9 if t < 10 else 0.4))
        self.assertEqual((b["measured"]["median"], b["measured"]["max"], b["measured"]["enabled"]), (40.0, 40.0, True))

    def test_a_log_with_neither_has_none(self):
        self.assertIsNone(CB.read(L.Series()))
        self.assertEqual(CB.judge([{"name": "old.wpilog", "budget": None}, {"name": "older.wpilog"}]), [])

    def test_an_older_log_still_has_what_was_measured(self):
        b = CB.read(series(None, lambda t: 0.35))
        self.assertEqual((b["sparks"], b["measured"]["median"]), (0, 35.0))
        self.assertIn("doesn't log its SPARKs' frame rates", CB.words(b))


class WhatItSays(unittest.TestCase):
    def test_a_bus_with_room_finds_nothing_and_says_the_numbers(self):
        g = log(frames(8), lambda t: 0.4)
        self.assertEqual(CB.judge([g]), [])
        self.assertEqual(CB.words(g["budget"]),
                         "CAN bus load: 8 SPARKs' status frames should fill 16 to 59% of the bus, and the roboRIO's own "
                         "commands up to 7% more; the roboRIO measured 40% typically and 40% at its busiest while enabled.")
        self.assertEqual(CB.words(None), "")

    def test_frames_that_fill_the_bus_by_themselves_are_named_with_the_busiest(self):
        fast = "5,20,5,20?,20?,20?,20?,20?,20?,100?"            # status 0 and 2 every 5 ms: 450 frames a second certain
        F = CB.judge([log(frames(14, fast))])
        self.assertEqual([f["fid"] for f in F], ["can_budget"])
        self.assertEqual(F[0]["level"], "warn")
        self.assertIn("should fill 82% of the CAN bus", F[0]["title"])
        self.assertIn("motor 1 (760 frames a second)", F[0]["seen"])
        self.assertEqual(CB.judge([log(frames(16, fast))])[0]["level"], "bad")

    def test_more_measured_than_explained_is_something_else_talking(self):
        slow = "20,250,50,500?,500?,500?,500?,500?,500?,500?"
        g = log(frames(6, slow), lambda t: 0.55)
        b = g["budget"]
        self.assertLess(b["high_pct"] + b["rio_pct"], 40)
        F = CB.judge([g])
        self.assertEqual([f["fid"] for f in F], ["can_budget_over"])
        self.assertIn("55% measured", F[0]["title"])
        self.assertIn("Something else is talking", F[0]["cause"])
        self.assertEqual(CB.judge([log(frames(6, slow), lambda t: 0.2)]), [])

    def test_a_nearly_full_bus_is_said_even_without_a_budget(self):
        F = CB.judge([log(None, lambda t: 0.95 if 60 <= t < 80 else 0.5)])
        self.assertEqual([(f["fid"], f["level"]) for f in F], [("can_load", "bad")])
        self.assertIn("95% at its busiest", F[0]["title"])
        steady = CB.judge([log(None, lambda t: 0.75)])
        self.assertEqual([(f["fid"], f["level"]) for f in steady], [("can_load", "warn")])

    def test_the_newest_log_with_frames_is_the_budget(self):
        old = log(frames(14, "5,20,5,20?,20?,20?,20?,20?,20?,100?"), name="old.wpilog")
        new = log(frames(8), name="new.wpilog")
        self.assertEqual(CB.judge([old, new]), [], "the frames were slowed since: the old budget is history")

    def test_build_quality_keeps_it_judges_it_and_says_it(self):
        g = BQ.read_log(series(frames(14, "5,20,5,20?,20?,20?,20?,20?,20?,100?"), lambda t: 0.8), "m.wpilog")
        self.assertEqual(g["budget"]["sparks"], 14)
        F = [f for f in BQ.judge_logs([g], None) if f["id"].startswith("can_")]
        self.assertEqual(sorted(f["id"] for f in F), ["can_budget", "can_load"])
        links_exist(self, F)
        rep = BQ.report([g], [], ([], {"steer": {}, "drive": {}, "mech": {}, "units": {}}))
        self.assertTrue(rep["read"]["can_budget"].startswith("CAN bus load: 14 SPARKs"))

    def test_the_page_shows_the_sentence(self):
        with open(os.path.join(WEB, "trouble.js"), encoding="utf-8") as fh:
            self.assertIn("rd.can_budget", fh.read())


if __name__ == "__main__":
    unittest.main()
