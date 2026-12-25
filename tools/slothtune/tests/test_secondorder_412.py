"""Decision 412: the second-order response tool. A recorded step is read back as a natural frequency,
a damping ratio and a dead time; a wanted answer becomes gains; dead time sets how fast a loop may be."""

import math
import random
import unittest

from slothtune import secondorder as so


def recorded(zeta, wn, delay=0.0, gain=1.0, start=10.0, target=55.0, seconds=None, hz=200.0, noise=0.0, seed=3):
    """A step as a run would record it: samples of where the mechanism was."""
    rng = random.Random(seed)
    seconds = seconds or delay + 1.2 * so._horizon(zeta, wn)
    n = int(seconds * hz)
    t = [i / hz for i in range(n)]
    y = [start + (target - start) * gain * so.step(zeta, wn, x, delay) + rng.gauss(0.0, noise) for x in t]
    return t, y


def simulated(kV, kA, kP, kD, seconds=2.0, dt=1e-4, delay=0.0):
    """The loop itself, stepped in time: volts = kP * error - kD * speed on kV * v + kA * a."""
    held = [0.0] * (int(round(delay / dt)) + 1)   # what the controller sees, ``delay`` late
    y = v = 0.0
    ts, ys = [], []
    for i in range(int(seconds / dt)):
        held.append(y)
        seen = held.pop(0)
        volts = kP * (1.0 - seen) - kD * v
        v += dt * (volts - kV * v) / kA
        y += dt * v
        if i % 50 == 0:
            ts.append(i * dt)
            ys.append(y)
    return ts, ys


class ShapeTest(unittest.TestCase):
    def test_overshoot_and_damping_are_each_others_inverse(self):
        for zeta in (0.1, 0.3, 0.5, 0.7, 0.9):
            self.assertAlmostEqual(so.zeta_for_overshoot(so.overshoot_of(zeta)), zeta, places=9)
        self.assertEqual(so.overshoot_of(1.0), 0.0)
        self.assertEqual(so.overshoot_of(2.5), 0.0)
        self.assertEqual(so.zeta_for_overshoot(0.0), 1.0)
        self.assertEqual(so.zeta_for_overshoot(None), 1.0)
        self.assertAlmostEqual(so.overshoot_of(0.7), 4.6, places=1)   # the number worth remembering

    def test_a_step_starts_at_rest_and_ends_on_the_target(self):
        for zeta in (0.2, 0.7, 1.0, 1.8, 4.0):
            self.assertEqual(so.step(zeta, 10.0, 0.0), 0.0)
            self.assertEqual(so.step(zeta, 10.0, 0.04, delay=0.05), 0.0)   # still inside the dead time
            self.assertAlmostEqual(so.step(zeta, 10.0, 1e-5) / 1e-5, 0.0, places=2)   # no jump in speed
            self.assertAlmostEqual(so.step(zeta, 10.0, so._horizon(zeta, 10.0) * 3), 1.0, places=6)

    def test_the_three_formulas_meet_at_critical_damping(self):
        for t in (0.02, 0.1, 0.4):
            self.assertAlmostEqual(so.step(0.999, 12.0, t), so.step(1.0, 12.0, t), places=3)
            self.assertAlmostEqual(so.step(1.001, 12.0, t), so.step(1.0, 12.0, t), places=3)

    def test_the_peak_is_where_and_as_high_as_the_textbook_says(self):
        zeta, wn = 0.4, 15.0
        shape = so.times(zeta, wn)
        self.assertAlmostEqual(shape["peak_s"], math.pi / (wn * math.sqrt(1 - zeta ** 2)), delta=2e-3)
        self.assertAlmostEqual(so.step(zeta, wn, shape["peak_s"]), 1 + so.overshoot_of(zeta) / 100, places=4)
        self.assertIsNone(so.times(1.5, wn)["peak_s"])   # it never goes past

    def test_everything_scales_with_the_natural_frequency(self):
        slow, fast = so.times(0.7, 5.0), so.times(0.7, 20.0)
        self.assertAlmostEqual(slow["settle_s"] / fast["settle_s"], 4.0, delta=0.02)
        self.assertAlmostEqual(slow["rise_s"] / fast["rise_s"], 4.0, delta=0.02)
        self.assertAlmostEqual(so.times(0.7, 20.0, delay=0.05)["settle_s"], fast["settle_s"] + 0.05, places=9)

    def test_words(self):
        self.assertEqual(so.kind_of(0.5), "underdamped")
        self.assertEqual(so.kind_of(1.0), "critically damped")
        self.assertEqual(so.kind_of(2.0), "overdamped")
        pts = so.curve(0.7, 10.0, delay=0.02, n=50)
        self.assertEqual(len(pts), 50)
        self.assertEqual(pts[0], (0.0, 0.0))


class FitTest(unittest.TestCase):
    def check(self, zeta, wn, delay=0.0, gain=1.0, noise=0.0, tol=0.06):
        t, y = recorded(zeta, wn, delay, gain, noise=noise)
        got = so.fit(t, y, target=55.0, start=10.0)
        self.assertIsNotNone(got)
        self.assertGreater(got["r2"], 0.995 if not noise else 0.98)
        self.assertAlmostEqual(got["gain"], gain, delta=0.02)
        # What a person would see is what must match: the same curve, not the same three numbers
        # (far past critical damping, zeta and wn trade against each other).
        mine, true = so.times(got["zeta"], got["wn"], delay=got["delay_s"]), so.times(zeta, wn, delay=delay)
        self.assertAlmostEqual(mine["settle_s"], true["settle_s"], delta=max(0.02, tol * true["settle_s"] * 2))
        self.assertAlmostEqual(mine["overshoot_pct"], true["overshoot_pct"], delta=2.0)
        if zeta < 1.2:
            self.assertAlmostEqual(got["zeta"], zeta, delta=tol + 0.04)
            self.assertAlmostEqual(got["wn"] / wn, 1.0, delta=tol + 0.04)
            self.assertAlmostEqual(got["delay_s"], delay, delta=0.012)
        return got

    def test_a_swinging_step(self):
        self.assertEqual(self.check(0.35, 18.0)["kind"], "underdamped")

    def test_a_step_with_dead_time(self):
        self.check(0.7, 22.0, delay=0.045)

    def test_a_critically_damped_step(self):
        self.check(1.0, 16.0, delay=0.02)

    def test_a_creeping_step(self):
        self.assertEqual(self.check(2.2, 30.0)["kind"], "overdamped")

    def test_a_step_that_stops_short(self):
        self.check(0.8, 20.0, gain=0.93)

    def test_a_noisy_step(self):
        self.check(0.5, 14.0, delay=0.03, noise=0.35, tol=0.1)

    def test_a_step_downward(self):
        t, y = recorded(0.6, 20.0, start=80.0, target=-10.0)
        got = so.fit(t, y, target=-10.0)
        self.assertAlmostEqual(got["zeta"], 0.6, delta=0.05)

    def test_too_little_to_read(self):
        self.assertIsNone(so.fit([0.0, 0.01, 0.02], [0.0, 0.1, 0.3], 1.0))
        t = [i / 100 for i in range(50)]
        self.assertIsNone(so.fit(t, [5.0] * 50, 5.0))                  # it was not asked to move
        self.assertIsNone(so.fit(t, [0.01 * math.sin(x) for x in t], 30.0))   # asked, and it never went
        self.assertIsNone(so.fit(t, [float("nan")] * 50, 1.0))

    def test_many_samples_are_thinned_not_refused(self):
        t, y = recorded(0.7, 20.0, hz=2000.0)
        self.assertGreater(len(t), 1000)
        self.assertAlmostEqual(so.fit(t, y, 55.0, start=10.0)["zeta"], 0.7, delta=0.05)

    def test_several_steps_as_one(self):
        fits = [so.fit(*recorded(z, 20.0, seed=i), 55.0, start=10.0) for i, z in enumerate((0.6, 0.7, 0.8))]
        got = so.typical(fits + [None])
        self.assertEqual(got["steps"], 3)
        self.assertAlmostEqual(got["zeta"], 0.7, delta=0.05)
        self.assertAlmostEqual(got["zeta_spread"], 0.2, delta=0.08)
        self.assertIsNone(so.typical([None, None]))


class GainsTest(unittest.TestCase):
    KV, KA = 0.8, 0.03   # volts per unit a second, and per unit a second squared

    def test_gains_and_answer_are_each_others_inverse(self):
        for wn, zeta in ((8.0, 0.7), (20.0, 1.0), (30.0, 1.4)):
            g = so.pd_for(self.KV, self.KA, wn, zeta)
            if g["note"] is None:
                got = so.response_of(self.KV, self.KA, g["kP"], g["kD"])
                self.assertAlmostEqual(got[0], wn, places=9)
                self.assertAlmostEqual(got[1], zeta, places=9)
                kV, kA = so.plant_from(g["kP"], g["kD"], wn, zeta)
                self.assertAlmostEqual(kV, self.KV, places=9)
                self.assertAlmostEqual(kA, self.KA, places=9)

    def test_the_motor_damps_a_slow_loop_by_itself(self):
        g = so.pd_for(self.KV, self.KA, 3.0, 0.7)    # so slow that back-EMF alone is over 0.7
        self.assertEqual(g["kD"], 0.0)
        self.assertGreater(g["zeta"], 0.7)
        self.assertIn("kD stays 0", g["note"])
        self.assertAlmostEqual(so.response_of(self.KV, self.KA, g["kP"], 0.0)[1], g["zeta"], places=9)

    def test_the_real_loop_answers_as_predicted(self):
        g = so.pd_for(self.KV, self.KA, 25.0, 0.6)
        t, y = simulated(self.KV, self.KA, g["kP"], g["kD"], seconds=1.0)
        got = so.fit(t, y, 1.0, start=0.0)
        self.assertAlmostEqual(got["zeta"], 0.6, delta=0.03)
        self.assertAlmostEqual(got["wn"], 25.0, delta=0.8)
        self.assertEqual(so.compare({"wn": 25.0, "zeta": 0.6}, got), [])

    def test_a_speed_loop(self):
        g = so.pi_for(self.KV, self.KA, 30.0, 1.0)
        self.assertAlmostEqual(g["kI"], self.KA * 900.0)
        self.assertAlmostEqual(g["kP"], 2 * 30.0 * self.KA - self.KV)
        self.assertIsNone(g["note"])
        slow = so.pi_for(self.KV, self.KA, 2.0, 0.7)
        self.assertEqual(slow["kP"], 0.0)
        self.assertIsNotNone(slow["note"])

    def test_asking_by_settling_time_and_overshoot(self):
        w = so.wants(0.5, overshoot_pct=5.0)
        shape = so.times(w["zeta"], w["wn"])
        self.assertAlmostEqual(shape["settle_s"], 0.5, delta=0.005)
        self.assertAlmostEqual(shape["overshoot_pct"], 5.0, places=6)
        self.assertEqual(so.wants(0.5, overshoot_pct=0.0)["zeta"], 1.0)
        self.assertEqual(so.wants(0.5)["zeta"], so.ZETA_DEFAULT)
        late = so.wants(0.5, overshoot_pct=5.0, delay=0.1)   # the dead time comes out of the budget
        self.assertAlmostEqual(late["wn"] / w["wn"], 0.5 / 0.4, delta=0.01)
        self.assertIsNone(so.wants(0.05, delay=0.06))

    def test_bad_numbers(self):
        self.assertIsNone(so.response_of(0.8, 0.0, 1.0))
        self.assertIsNone(so.response_of(0.8, 0.03, 0.0))
        self.assertIsNone(so.margins(0.8, 0.03, 0.0))


class DeadTimeTest(unittest.TestCase):
    KV, KA = 0.8, 0.03

    def test_phase_margin_against_the_closed_form(self):
        kP = 12.0
        m = so.margins(self.KV, self.KA, kP)
        wc = 2 * math.pi * m["crossover_hz"]
        self.assertAlmostEqual(kP / (wc * math.hypot(self.KV, self.KA * wc)), 1.0, places=6)
        self.assertAlmostEqual(m["phase_margin_deg"], 90.0 - math.degrees(math.atan(self.KA * wc / self.KV)), places=6)

    def test_dead_time_eats_phase_margin(self):
        g = so.pd_for(self.KV, self.KA, 25.0, 0.7)
        clean = so.margins(self.KV, self.KA, g["kP"], g["kD"])
        late = so.margins(self.KV, self.KA, g["kP"], g["kD"], delay_s=0.02)
        wc = 2 * math.pi * clean["crossover_hz"]
        self.assertAlmostEqual(clean["phase_margin_deg"] - late["phase_margin_deg"], math.degrees(wc * 0.02), places=6)
        self.assertAlmostEqual(late["delay_margin_s"], clean["delay_margin_s"] - 0.02, places=9)

    def test_the_delay_margin_is_where_the_real_loop_goes_unstable(self):
        g = so.pd_for(self.KV, self.KA, 25.0, 0.7)
        edge = so.margins(self.KV, self.KA, g["kP"], g["kD"])["delay_margin_s"]

        def swing(delay):   # how big the swinging is late in the run compared with early
            _, y = simulated(self.KV, self.KA, g["kP"], g["kD"], seconds=3.0, delay=delay)
            third = len(y) // 3
            return max(abs(v - 1) for v in y[2 * third:]) / max(abs(v - 1) for v in y[third // 2:third])

        self.assertLess(swing(0.7 * edge), 0.5)     # dies away
        self.assertGreater(swing(1.3 * edge), 2.0)  # grows

    def test_the_fastest_answer_a_dead_time_allows(self):
        slow = so.fastest(self.KV, self.KA, 0.06)
        fast = so.fastest(self.KV, self.KA, 0.02)
        self.assertEqual(slow["limited_by"], "dead time")
        self.assertGreater(fast["wn"], 1.5 * slow["wn"])   # a third of the dead time: much quicker
        for f in (slow, fast):
            self.assertAlmostEqual(f["phase_margin_deg"], so.PHASE_MARGIN_DEG, delta=0.5)
            self.assertLess(f["settle_s"], 1.0)

    def test_with_no_dead_time_nothing_limits_it(self):
        f = so.fastest(self.KV, self.KA, 0.0, zeta=1.0)
        self.assertEqual(f["limited_by"], "nothing")
        self.assertAlmostEqual(f["wn"], so.WN_RANGE[1])

    def test_a_kd_ceiling_limits_it_first(self):
        free = so.fastest(self.KV, self.KA, 0.005, zeta=1.0)
        held = so.fastest(self.KV, self.KA, 0.005, zeta=1.0, kd_max=0.5 * free["kD"])
        self.assertEqual(held["limited_by"], "kD")
        self.assertLess(held["wn"], free["wn"])
        self.assertLessEqual(held["kD"], 0.5 * free["kD"] + 1e-9)


class CompareTest(unittest.TestCase):
    def test_what_a_measured_answer_says_about_the_model(self):
        model = {"wn": 20.0, "zeta": 0.8}
        self.assertEqual(so.compare(model, {"wn": 21.0, "zeta": 0.75, "r2": 0.99}), [])
        self.assertIn("swings more", so.compare(model, {"wn": 20.0, "zeta": 0.45, "r2": 0.99})[0])
        self.assertIn("more damped", so.compare(model, {"wn": 20.0, "zeta": 1.3, "r2": 0.99})[0])
        self.assertIn("slower", so.compare(model, {"wn": 12.0, "zeta": 0.8, "r2": 0.99})[0])
        self.assertIn("faster", so.compare(model, {"wn": 30.0, "zeta": 0.8, "r2": 0.99})[0])
        poor = so.compare(model, {"wn": 20.0, "zeta": 0.8, "r2": 0.6})
        self.assertEqual(len(poor), 1)
        self.assertIn("doesn't look like", poor[0])
        self.assertEqual(so.compare(None, {"wn": 1.0, "zeta": 1.0}), [])


def profile(a, b, vmax, amax, hz=200.0, hold=0.6):
    """A trapezoid move from ``a`` to ``b`` and a hold: the times and the target."""
    dt, x, v, sp = 1.0 / hz, a, 0.0, []
    way = 1.0 if b > a else -1.0
    while abs(b - x) > 1e-9:
        v = v - amax * dt if abs(b - x) <= v * v / (2.0 * amax) else min(vmax, v + amax * dt)
        v = max(v, amax * dt)
        x = b if abs(b - x) <= v * dt else x + way * v * dt
        sp.append(x)
    sp += [b] * int(hold * hz)
    return [i * dt for i in range(len(sp))], sp


class TrackingTest(unittest.TestCase):
    """A move that follows a motion profile (a mechanism's step test), read against its moving target."""

    def test_following_a_jump_is_the_step_itself(self):
        t = [i / 500.0 for i in range(600)]
        for zeta in (0.4, 1.0, 1.8):
            y = so.follow(zeta, 25.0, t, [0.0] + [1.0] * 599)
            for k in range(50, 600, 61):
                self.assertAlmostEqual(y[k], so.step(zeta, 25.0, t[k] - 0.001), delta=0.004)

    def test_it_runs_its_lag_behind_a_steady_ramp(self):
        t = [i / 200.0 for i in range(400)]
        sp = [10.0 * x for x in t]                       # 10 units a second
        y = so.follow(0.8, 20.0, t, sp, delay=0.03)
        self.assertAlmostEqual(sp[-1] - y[-1], 10.0 * (2 * 0.8 / 20.0 + 0.03), delta=0.02)

    def test_kd_on_the_errors_rate_leads_the_plain_answer(self):
        """A SPARK's D term works on the error's rate. The loop itself run the long way, in small
        steps, is the plain second-order answer plus kD / kP of its own rate."""
        kV, kA, kP, kD = 0.05, 0.004, 2.0, 0.08
        wn, zeta = so.response_of(kV, kA, kP, kD)
        t, sp = profile(10.0, 70.0, 120.0, 600.0)
        dt, parts = t[1] - t[0], 50
        x, v, long_way = sp[0], 0.0, [sp[0]]
        for k in range(1, len(t)):
            rate = (sp[k] - sp[k - 1]) / dt
            for j in range(parts):
                r = sp[k - 1] + rate * dt * j / parts
                volts = kP * (r - x) + kD * (rate - v)
                v += (volts - kV * v) / kA * dt / parts
                x += v * dt / parts
            long_way.append(x)
        led = so.follow(zeta, wn, t, sp, lead=kD / kP)
        plain = so.follow(zeta, wn, t, sp)
        self.assertLess(max(abs(a - b) for a, b in zip(led, long_way)), 0.25)       # of a 60 unit move
        self.assertGreater(max(abs(a - b) for a, b in zip(plain, long_way)), 3.0)
        # Behind a steady ramp only drag and back-EMF against kP hold it back: kV / kP.
        ramp_t = [i / 200.0 for i in range(400)]
        ramp = [10.0 * a for a in ramp_t]
        y = so.follow(zeta, wn, ramp_t, ramp, lead=kD / kP)
        self.assertAlmostEqual(ramp[-1] - y[-1], 10.0 * kV / kP, delta=0.01)

    def test_with_the_lead_given_the_fit_gives_back_the_loop(self):
        t, sp = profile(10.0, 70.0, 300.0, 3000.0)
        y = so.follow(0.6, 30.0, t, sp, delay=0.02, lead=0.015)
        f = so.fit_tracking(t, y, sp, lead=0.015)
        self.assertAlmostEqual(f["zeta"], 0.6, delta=0.03)
        self.assertAlmostEqual(f["wn"], 30.0, delta=1.5)
        self.assertAlmostEqual(f["lag_s"], 2 * 0.6 / 30.0 - 0.015 + 0.02, delta=0.004)
        self.assertEqual(f["lead_s"], 0.015)
        self.assertGreater(f["r2"], 0.999)

    def test_a_brisk_move_gives_back_the_loop(self):
        t, sp = profile(10.0, 70.0, 300.0, 3000.0)
        y = so.follow(0.45, 30.0, t, sp, delay=0.02)
        f = so.fit_tracking(t, y, sp)
        self.assertAlmostEqual(f["zeta"], 0.45, delta=0.03)
        self.assertAlmostEqual(f["wn"], 30.0, delta=1.5)
        self.assertAlmostEqual(f["delay_s"], 0.02, delta=0.005)
        self.assertAlmostEqual(f["lag_s"], 2 * 0.45 / 30.0 + 0.02, delta=0.004)
        self.assertTrue(f["zeta_known"])
        self.assertGreater(f["r2"], 0.999)

    def test_a_gentle_move_gives_only_its_lag(self):
        rng = random.Random(4)
        t, sp = profile(10.0, 20.0, 6.0, 6.0)
        y = [v + rng.gauss(0.0, 0.03) for v in so.follow(0.9, 30.0, t, sp, delay=0.01)]
        f = so.fit_tracking(t, y, sp)
        self.assertFalse(f["zeta_known"])
        self.assertAlmostEqual(f["lag_s"], 2 * 0.9 / 30.0 + 0.01, delta=0.015)

    def test_too_little_to_read(self):
        t, sp = profile(10.0, 70.0, 300.0, 3000.0)
        self.assertIsNone(so.fit_tracking(t[:5], sp[:5], sp[:5]))
        self.assertIsNone(so.fit_tracking(t, [10.0] * len(t), [10.0] * len(t)))     # it never moved

    def test_several_moves_as_one_carry_the_lag(self):
        t, sp = profile(10.0, 70.0, 300.0, 3000.0)
        fits = [so.fit_tracking(t, so.follow(z, 30.0, t, sp), sp) for z in (0.4, 0.5, 0.6)]
        typ = so.typical(fits)
        self.assertAlmostEqual(typ["lag_s"], 2 * 0.5 / 30.0, delta=0.004)
        self.assertTrue(typ["zeta_known"])
        self.assertNotIn("lag_s", so.typical([so.fit(*recorded(0.5, 20.0), 55.0, 10.0)]))


if __name__ == "__main__":
    unittest.main()
