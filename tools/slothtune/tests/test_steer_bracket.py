"""Decision 96: steering advice keeps kP inside the bracket earlier runs made (one too soft below, one
that went past above) instead of jumping back over it, and stops raising kP when big moves stay as
slow whatever kP does (our 0.25 s ramp)."""

import unittest

from slothtune import advisor, rehearse, revspecs, server

BLACK = {"Steer/kP": 0.01, "Steer/kI": 0, "Steer/kD": 0.001, "Steer/IZone": 0, "Steer/RampS": revspecs.STEER_RAMP_S}


def probe(kP, soft=None, over=False, kD=0.064, kI=0.0, ramp=0.25, env="floor", rise=None):
    return {"kP": kP, "kD": kD, "kI": kI, "ramp": ramp, "env": env, "soft": soft, "over": over, "rise": rise}


class BracketTest(unittest.TestCase):
    def test_the_bracket_is_the_nearest_soft_below_and_past_above(self):
        tried = [probe(0.008, "short"), probe(0.0105, "short"), probe(0.02, over=True), probe(0.015, over=True)]
        self.assertEqual(advisor.steer_bracket(tried, probe(0.012)), (0.0105, "short", 0.015))

    def test_only_runs_at_the_same_damping_ramp_and_surface_count(self):
        tried = [probe(0.0105, "short", kD=0.001), probe(0.015, over=True, ramp=0.0), probe(0.016, over=True, env="blocks")]
        self.assertEqual(advisor.steer_bracket(tried, probe(0.012)), (None, None, None))

    def test_a_run_that_went_past_never_counts_as_too_soft(self):
        tried = [probe(0.0105, "short", over=True)]
        self.assertEqual(advisor.steer_bracket(tried, probe(0.012))[0], None)

    def test_rise_bound_needs_a_much_lower_kp_just_as_slow(self):
        now = probe(0.014, "slow", rise=0.144)
        self.assertTrue(advisor.steer_rise_bound([probe(0.01, "slow", kD=0.001, rise=0.150)], now))
        self.assertFalse(advisor.steer_rise_bound([probe(0.012, "slow", rise=0.150)], now), "not 30% lower")
        self.assertFalse(advisor.steer_rise_bound([probe(0.01, "slow", rise=0.200)], now), "it got faster")
        self.assertFalse(advisor.steer_rise_bound([probe(0.01, "slow", rise=0.150, ramp=0.0)], now), "another ramp")


class RehearseTest(unittest.TestCase):
    def test_on_blocks_it_settles_at_our_ramp_without_flipping(self):
        h = rehearse.rehearse("steer", BLACK, surface="blocks", rounds=24)
        self.assertLessEqual(len(h), 12, [e["advice"] for e in h])
        # Decision 187: the goals allow for the ramp, so at our ramp on blocks it meets them (it used to
        # stop "as good as its limits allow" against a rise no 0.25 s ramp reaches).
        self.assertIn("meets every goal", h[-1]["advice"])
        self.assertTrue(all(e["gains"]["Steer/RampS"] == revspecs.STEER_RAMP_S for e in h))

    def test_on_carpet_it_brackets_then_finishes_small_moves_with_integral(self):
        h = rehearse.rehearse("steer", BLACK, surface="floor", rounds=30)
        advice = [e["advice"] or "" for e in h]
        self.assertIn("as good as its limits allow", advice[-1], advice)
        self.assertLess(len(h), 30, "ran to the round cap")
        # The old loop: lower kP 30% straight back to a kP that stopped short. Now it goes halfway.
        first_low = next(i for i, a in enumerate(advice) if a.startswith("Still ringing with damping"))
        self.assertTrue(any("halfway" in a or "cannot go higher" in a for a in advice[first_low + 1:]), advice)
        end = h[-1]["worst"]
        self.assertLessEqual(end["sse"], advisor.STEER_TARGETS["small_sse_deg"])
        self.assertLessEqual(end["os"], advisor.STEER_TARGETS["overshoot_pct"])
        self.assertGreater(h[-1]["gains"]["Steer/kI"], 0, "friction's last degrees are the integral's")
        kps = [e["gains"]["Steer/kP"] for e in h]
        # Never the old flip: 0.0105 -> 0.0158 -> 0.011 -> 0.0165 ...
        self.assertFalse(any(abs(kps[i] - kps[i - 2]) < 1e-6 and abs(kps[i] - kps[i - 1]) > 0.3 * kps[i]
                             for i in range(2, len(kps))), kps)


class ServerTriedTest(unittest.TestCase):
    def test_a_robots_earlier_runs_and_only_before_the_one_reopened(self):
        s = server.Session()
        s.steer_probes = [{"run": "r1", "robot": "Black team", "probe": probe(0.01, "short")},
                          {"run": "r2", "robot": "Peashooter", "probe": probe(0.02, over=True)},
                          {"run": "r3", "robot": "Black team", "probe": probe(0.015, over=True)}]
        self.assertEqual([p["kP"] for p in s.steer_tried("Black team")], [0.01, 0.015])
        self.assertEqual([p["kP"] for p in s.steer_tried("Black team", before="r3")], [0.01])
        self.assertEqual(s.steer_tried("Black team", before="r1"), [])
        self.assertIsNone(s.steer_tried("Black team", before="from-last-week"), "an older run is judged alone")


if __name__ == "__main__":
    unittest.main()
