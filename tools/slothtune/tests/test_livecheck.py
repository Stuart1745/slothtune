"""Live's Steering sensors ratio and Gyro check (web/livecheck.js), run in Node on recorded frames:
the review's cases (a hidden tab, a clockwise turn, a turn in two pushes) and the thresholds."""

import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def run_js(body):
    app = read("app.js").splitlines()
    helpers = "\n".join(l for l in app if l.startswith(("const fmt", "const wrap180", "const signed")))
    out = subprocess.run(["node", "-e", helpers + "\n" + read("livecheck.js") + "\n" + body],
                         capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


def gyro(frames):
    """frames: [(heading, t, wheelsRate or None)] -> every verdict."""
    js = ("const g = LiveCheck.gyro(); const out = [];\n"
          f"for (const [h, t, w] of {json.dumps(frames)}) out.push(g.update(h, t, w == null ? NaN : w));\n"
          "console.log(JSON.stringify(out));")
    return run_js(js)


def ramp(h0, h1, t0, secs, step=0.1):
    n = int(round(secs / step))
    return [(h0 + (h1 - h0) * k / n, t0 + k * step, None) for k in range(n + 1)]


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class GyroCheckTest(unittest.TestCase):
    def test_counter_clockwise_by_hand_is_up(self):
        v = gyro(ramp(0, 30, 0, 1.5))[-1]
        self.assertEqual((v["state"], v["text"]), ("ok", "UP 30°"))

    def test_down_is_check_it_not_wrong(self):
        # The tool can't know which way the person turned it: DOWN asks, it doesn't accuse.
        v = gyro(ramp(0, -30, 0, 1.5))[-1]
        self.assertEqual((v["state"], v["text"]), ("warn", "DOWN 30°"))

    def test_a_turn_in_two_pushes_counts(self):
        frames = ramp(0, 12, 0, 1.0) + [(12, 1.1 + 0.1 * k, None) for k in range(10)] + ramp(12, 24, 2.1, 1.0)
        v = gyro(frames)[-1]
        self.assertEqual((v["state"], v["text"]), ("ok", "UP 24°"))

    def test_a_hidden_tab_starts_over(self):
        # Live open, then a 90° clockwise spin seen from nowhere (60 s gap): not "DOWN 90°".
        frames = [(0, 0, None), (0, 0.1, None), (-90, 60.1, None), (-90, 60.2, None)]
        v = gyro(frames)[-1]
        self.assertNotIn("DOWN", v["text"])

    def test_drift_over_a_minute(self):
        frames = [(0.0003 * k, 0.1 * k, None) for k in range(0, 640)]   # 0.18°/min: steady
        v = gyro(frames)[-1]
        self.assertEqual(v["state"], "ok")
        self.assertIn("drift", v["text"])
        frames = [(0.003 * k, 0.1 * k, None) for k in range(0, 640)]    # 1.8°/min: drifting
        self.assertEqual(gyro(frames)[-1]["state"], "bad")

    def test_spin_against_the_wheels(self):
        frames = [(10 * k * 0.1, k * 0.1, 10.0) for k in range(40)]   # gyro and wheels agree, 10°/s
        v = gyro(frames)[-1]
        self.assertEqual(v["state"], "ok")
        self.assertIn("% of wheels", v["text"])
        frames = [(-10 * k * 0.1, k * 0.1, 10.0) for k in range(40)]  # the gyro turns the other way
        self.assertEqual(gyro(frames)[-1]["state"], "bad")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class SensorsTest(unittest.TestCase):
    def ratio(self, frames):
        js = ("const s = LiveCheck.sensors(); let r = null;\n"
              f"for (const [a, m, t] of {json.dumps(frames)}) r = s.update(a, m, t);\n"
              "console.log(JSON.stringify([r, LiveCheck.ratioState(r)]));")
        return run_js(js)

    def test_agreeing_sensors_read_one(self):
        self.assertEqual(self.ratio([(k * 2, k * 2, k * 0.1) for k in range(12)]), [1, "ok"])

    def test_an_inverted_motor_reads_minus_one(self):
        r, st = self.ratio([(k * 2, -k * 2, k * 0.1) for k in range(12)])
        self.assertEqual((r, st), (-1, "bad"))

    def test_a_gap_starts_over(self):
        # 270° of motor seen across a hidden tab must not become a ratio.
        r, st = self.ratio([(0, 0, 0), (0, 0, 0.1), (-90, 270, 30.0), (-89, 271, 30.1)])
        self.assertIsNone(r)

    def test_the_wheels_turn_rate(self):
        js = ("const locs = [[0.3, 0.3], [0.3, -0.3], [-0.3, 0.3], [-0.3, -0.3]];\n"
              # spinning counter-clockwise at 1 m/s per wheel: each wheel at 45° off the radius
              "const steer = [135, 45, -135, -45];\n"
              "console.log(JSON.stringify(LiveCheck.wheelsTurnRate([1, 1, 1, 1], steer, locs)));")
        w = run_js(js)
        self.assertAlmostEqual(w, 1 / (0.3 * 2 ** 0.5) * 180 / 3.141592653589793, places=3)


if __name__ == "__main__":
    unittest.main()
