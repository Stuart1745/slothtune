"""A feedforward fit's score can fail (decision 390): the model run on its own from the volts, and how
well it explains each change in speed, as SysId scores it."""
import math
import random
import unittest
from pathlib import Path

from slothtune import advisor, analysis as A

WEB = Path(__file__).resolve().parents[1] / "web"


def run(kS=0.2, kV=2.6, kA=0.4, noise=0.005, push=0.0, n=1200, dt=0.01, seed=1):
    """A ramp, then a step each way; ``push`` volts of something the model doesn't know about."""
    r, v, t, volts, speed = random.Random(seed), 0.0, [], [], []
    for k in range(n):
        T = k * dt
        u = T if T < 5 else 0 if T < 6 else 6 if T < 8 else 0 if T < 9 else -6 if T < 11 else 0
        turning = abs(u) > kS or abs(v) > 0.05
        a = (u + push * math.sin(3 * T) - math.copysign(kS, v if abs(v) > 1e-3 else u) - kV * v) / kA if turning else 0.0
        t.append(T)
        volts.append(u)
        speed.append(v + r.gauss(0, noise))
        v += a * dt
    return t, volts, speed


class Scores(unittest.TestCase):
    def test_a_good_run_passes(self):
        f = A.fit_feedforward(*run())
        self.assertGreater(f["speed_r2"], 0.99)
        self.assertGreater(f["accel_r2"], 0.8)
        self.assertIsNone(A.doubtful(f))

    def test_a_pushed_run_fails_where_the_old_score_said_perfect(self):
        f = A.fit_feedforward(*run(push=3.0, noise=0.01))
        self.assertGreater(f["r2"], 0.99, "the next loop's speed is always close to this one")
        self.assertGreater(abs(f["kV"] / 2.6 - 1), 0.2, "and kV is badly wrong")
        self.assertIsNotNone(A.doubtful(f))

    def test_plus_or_minus_grows_with_the_noise_and_covers_the_truth(self):
        quiet, loud = A.fit_feedforward(*run(noise=0.002)), A.fit_feedforward(*run(noise=0.03, seed=3))
        for k in ("kS", "kV", "kA"):
            self.assertGreater(loud["pm"][k], quiet["pm"][k], k)
        self.assertLess(abs(quiet["kV"] - 2.6), 0.03)

    def test_a_break_in_the_run_starts_the_model_again(self):
        # Two stretches at different speeds: carried across the gap, the model would be judged on the jump.
        beta = [0.9, 0.1, 0.0]
        rows, ys = [], []
        for v0 in (1.0, 5.0):
            v = v0
            for _ in range(60):
                rows.append([v, v0, 1.0])
                v = 0.9 * v + 0.1 * v0 + 0.001
                ys.append(v)
        self.assertGreater(A.fit_quality(rows, ys, 0.02, beta)["speed_r2"], 0.99)

    def test_an_old_result_has_no_scores_and_is_not_called_doubtful(self):
        self.assertIsNone(A.doubtful({"ok": True, "r2": 0.99}))


class Report(unittest.TestCase):
    def report(self, push):
        ch = {}
        for i in range(4):
            t, V, v = run(push=push, seed=i + 1, noise=0.01)
            ch.update({"t": t, f"m{i}.volts": V, f"m{i}.v": v})
        return advisor.feedforward_report({"channels": ch, "env": "FIELD", "test": "drive_ff", "meta": {}})

    def test_gains_only_from_a_fit_that_holds(self):
        good, bad = self.report(0.0), self.report(3.0)
        applies = lambda r: any((f.get("action") or {}).get("type") == "gains" for f in r["findings"])  # noqa: E731
        self.assertTrue(applies(good), [f["title"] for f in good["findings"]])
        self.assertFalse(applies(bad))
        self.assertTrue(any("doubtful" in f["title"] for f in bad["findings"]))
        self.assertEqual(sum("R²" in x["name"] for x in good["targets"]), 2)

    def test_the_pages_show_it(self):
        self.assertIn("±", (WEB / "tune.js").read_text(encoding="utf-8"))
        self.assertIn("speed_r2", (WEB / "systems.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
