"""Decision 527: a mechanism is judged against what its SPARK was told, not only the test's moving goal.

The step test moves the goal along a profile; code with a profile of its own chases it with a second one, and
its lateness was read as lag, so every tune asked for more kP. ``told`` is the SPARK's own setpoint, in its units.
"""

import unittest

from slothtune import response, systems

DT = 0.02


def ramp(t0, start, end, speed):
    return lambda t: start if t < t0 else (min(end, start + speed * (t - t0)) if end > start else max(end, start - speed * (t - t0)))


def run(told=True, scale=1.0, offset=0.0, slack=0.0, slow=45.0, hold=2.5):
    """An arm at 0, sent to 90 and back to 0 and up again. The test moves the goal at 90 deg/s; the code at ``slow``,
    and the arm sits ``slack`` behind what the code asks."""
    legs = [90.0, 0.0, 90.0]
    t, pos, sp, goal, tl = [], [], [], [], []
    at, here = 0.0, 0.0
    for g in legs:
        dur = 90.0 / slow + hold
        a, b = ramp(0, here, g, 90.0), ramp(0, here, g, slow)
        for i in range(int(dur / DT)):
            s = i * DT
            t.append(at + s)
            goal.append(g)
            sp.append(a(s))
            tl.append((b(s) - offset) / scale)
            pos.append(b(max(0.0, s - slack / slow)))
        at, here = at + int(dur / DT) * DT, g
    ch = {"t": t, "pos": pos, "vel": [0.0] * len(t), "sp": sp, "goal": goal, "volts0": [1.0] * len(t)}
    if told:
        ch["told"] = tl
    return {"test": "system_step", "env": "FIELD", "channels": ch, "gains": {"Arm/kP": 0.02, "Arm/kV": 0.0},
            "notes": ["system: Arm (PIVOT, degrees)"]}


class Told(unittest.TestCase):
    def test_the_codes_own_profile_is_not_lag(self):
        before, now = systems.step_report(run(told=False)), systems.step_report(run())
        self.assertGreater(max(m["track_pct"] for m in before["moves"]), 40)
        self.assertLess(max(m["track_pct"] for m in now["moves"]), 1)
        self.assertEqual(before["next"]["action"]["type"], "gains")
        self.assertEqual(now["next"]["action"]["type"], "save", now["next"])
        f = [x for x in now["findings"] if x.get("code") == "sys.own_profile"]
        self.assertEqual(len(f), 1)
        self.assertIn("1.0 s after", f[0]["title"])

    def test_real_lag_is_still_lag(self):
        r = systems.step_report(run(slack=20.0))
        self.assertAlmostEqual(max(m["track_pct"] for m in r["moves"]), 100 * 20 / 90, delta=2)
        self.assertIn("kP", str(r["next"]["action"]))

    def test_the_sparks_units_and_its_direction_dont_matter(self):
        for scale, offset in ((360.0, 0.0), (-6.2, 12.0)):
            r = systems.step_report(run(scale=scale, offset=offset))
            self.assertLess(max(m["track_pct"] for m in r["moves"]), 1)
            self.assertAlmostEqual(r["told"][0], scale, places=3)

    def test_what_cannot_be_matched_is_left_out(self):
        for bad in ([0.0], [float("nan")], [None], [7.0]):
            d = run()
            d["channels"]["told"] = bad * len(d["channels"]["t"])
            r = systems.step_report(d)
            self.assertIsNone(r["told"])
            self.assertGreater(max(m["track_pct"] for m in r["moves"]), 40)

    def test_the_response_reading_uses_it_too(self):
        slow, right = (response.mechanism(run(told=x, slack=4.5)) for x in (False, True))
        self.assertTrue(right["ok"])
        self.assertAlmostEqual(right["typical"]["lag_s"], 0.1, delta=0.03)   # 4.5 degrees behind at 45 a second
        self.assertGreater(slow["typical"]["lag_s"], 0.3)

    def test_a_profile_no_slower_than_the_tests_says_nothing(self):
        r = systems.step_report(run(slow=90.0))
        self.assertFalse([x for x in r["findings"] if x.get("code") == "sys.own_profile"])


def follow(cap=None, kP=0.03, kv=0.0336, ff=0.0, speed=90.0):
    """The same arm answering through kP (duty for each degree) and a speed feedforward, its speed at most ``cap``."""
    d = run(slow=speed)
    ch = d["channels"]
    pos, vel, sent, x = [], [], [], 0.0
    was = ch["told"][0]
    for told in ch["told"]:
        volts = max(-12.0, min(12.0, 12 * kP * (told - x) + ff * (told - was) / DT))
        was = told
        v = volts / kv
        v = max(-cap, min(cap, v)) if cap else v
        x += v * DT
        pos.append(x)
        vel.append(v)
        sent.append(volts)
    ch.update(pos=pos, vel=vel, volts0=sent)
    d["gains"] = {"Arm/kP": kP, "Arm/kV": 0.0}
    return d


class AtItsLimit(unittest.TestCase):
    """Decision 528: speed flat and the error still growing is a limit, and no reason for more kP."""

    def test_a_capped_arm_is_told_apart_from_a_soft_one(self):
        for kP in (0.02, 0.05, 0.09):
            r = systems.step_report(follow(cap=60, kP=kP))
            self.assertIn("stops at 60", r["limit"] or "", kP)
            self.assertIn("goal moves at 90", r["limit"])
            self.assertEqual(r["next"]["action"]["type"], "person")
            self.assertFalse([o for o in r["options"] if o["action"]["type"] == "gains"])
            self.assertIn("sys.topped_out", [f.get("code") for f in r["findings"]])

    def test_soft_gains_are_not_a_limit(self):
        for kP in (0.003, 0.006, 0.01, 0.02):
            for ff in (0.0, 0.025):
                r = systems.step_report(follow(kP=kP, ff=ff))
                self.assertIsNone(r["limit"], (kP, ff))

    def test_a_limit_that_costs_little_says_nothing(self):
        self.assertIsNone(systems.step_report(follow(cap=88, kP=0.05, ff=0.0336))["limit"])


if __name__ == "__main__":
    unittest.main()
