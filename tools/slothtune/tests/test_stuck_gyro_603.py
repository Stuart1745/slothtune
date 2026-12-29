"""Decision 603: a gyro that never changes is said to be stuck, never "straight and true" or "healthy"."""
import math
import unittest

from slothtune import advisor as AD, geometry as G


def codes(rep):
    return [f.get("code") for f in rep["findings"]]


def straight(jitter=0.0, env="FIELD", **more):
    n = 400
    t = [k * 0.01 for k in range(n)]
    cmd = [0.0 if k < 20 or k > 350 else 1.0 for k in range(n)]
    x, at = [], 0.0
    for c in cmd:
        at += c * 0.01
        x.append(at)
    ch = {"t": t, "cmd_vx": cmd, "x": x, "y": [0.0] * n, "heading": [jitter * math.sin(k) for k in range(n)]}
    return AD.analyze(dict({"test": "straight", "env": env, "outcome": "DONE", "channels": ch, "meta": {}}, **more))


def still(secs=3.0, heading=0.0, steer=0.01, motor=True, turn=0.0, env="FIELD"):
    n = int(secs * 50)
    ch = {"t": [k * 0.02 for k in range(n)], "heading": [heading * math.sin(k) for k in range(n)], "vbus": [12.6] * n}
    for i in range(4):
        ch[f"m{i}.steer"] = [10 + steer * math.sin(k + i) + turn * k / n for k in range(n)]
        if motor:
            ch[f"m{i}.motor"] = [10.0] * n
    return AD.analyze({"test": "capture", "env": env, "outcome": "DONE", "channels": ch, "meta": {}})


class Moving(unittest.TestCase):
    def test_a_stuck_gyro_is_the_only_finding(self):
        rep = straight()
        self.assertIn("gyro.stuck", codes(rep))
        self.assertNotIn("straight.ok", codes(rep))
        self.assertEqual((rep["score"], rep["targets"]), (None, []))

    def test_a_live_one_is_judged_as_before(self):
        self.assertIn("straight.ok", codes(straight(0.01)))

    def test_the_simulator_and_the_practice_pod_may_be_perfect(self):
        self.assertNotIn("gyro.stuck", codes(straight(env="SIM")))
        self.assertNotIn("gyro.stuck", codes(straight(practice=True)))

    def test_a_reading_too_short_to_tell(self):
        self.assertFalse(AD._stuck([0.01 * k for k in range(50)], [0.0] * 50))
        self.assertTrue(AD._stuck([0.02 * k for k in range(100)], [None] * 100), "no reading at all")


class Still(unittest.TestCase):
    def test_healthy(self):
        rep = still(31, heading=0.01)
        self.assertEqual(codes(rep), ["health.ok"])
        self.assertEqual(rep["findings"][0]["why"], "Quiet encoders, encoders agree, gyro steady.")

    def test_without_motor_angles_nothing_agrees(self):
        rep = still(31, heading=0.01, motor=False)
        self.assertEqual(rep["findings"][0]["why"], "Quiet encoders, gyro steady.")
        self.assertEqual([t["name"] for t in rep["targets"]], ["encoder noise at rest (deg)", "gyro drift (deg/min)"])

    def test_turning_wheels_are_not_judged_quiet(self):
        rep = still(31, heading=0.01, turn=90)
        self.assertEqual(codes(rep), ["health.not_still"])
        self.assertIn("encoder noise not judged", rep["summary"])

    def test_one_exact_number_asks_for_a_hand_check(self):
        rep = still(31, steer=0.0)
        self.assertEqual({f["code"]: f["level"] for f in rep["findings"]}, {"health.gyro_same": "info", "health.encoder_same": "info"})
        self.assertEqual(rep["targets"], [])

    def test_calibrates_gyro_minute_too(self):
        t = [0.02 * k for k in range(3000)]
        flat = G.gyro_still({"env": "FIELD", "channels": {"t": t, "heading": [5.0] * 3000}})
        self.assertEqual([f["level"] for f in flat["findings"]], ["info"])
        live = G.gyro_still({"env": "FIELD", "channels": {"t": t, "heading": [5 + 0.01 * math.sin(k) for k in range(3000)]}})
        self.assertEqual([f["level"] for f in live["findings"]], ["ok"])


if __name__ == "__main__":
    unittest.main()
