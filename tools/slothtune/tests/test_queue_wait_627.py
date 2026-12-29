"""Decision 627: a long wait before a match changes neither its battery's resistance nor its CAN errors a minute."""
import random
import unittest

from slothtune import battery as B
from slothtune import buildquality as BQ
from slothtune import postmatch as PM

DRIVE_S = 150


def log(wait_s, r_ohm=0.018, seed=1, said=True, idle_errors=0, errors=30):
    """A match after ``wait_s`` at 3 A: the battery gives at once by ``r_ohm`` and more slowly by a third of that."""
    rnd, slow, volts, amps, n = random.Random(seed), 0.0, [], [], int((wait_s + DRIVE_S + 5) * 50)
    ask, bus, count = 3.0, [], 0
    for k in range(n):
        t = k * 0.02
        driving = wait_s <= t < wait_s + DRIVE_S
        if not driving:
            ask = 3.0
        elif k % 40 == 0:
            ask = rnd.choice((15, 40, 70, 110, 160, 220))
        slow += (ask * r_ohm / 3 - slow) * 0.02 / 8
        a = ask + rnd.gauss(0, 0.4)
        amps.append((t, a))
        volts.append((t, 12.7 - slow - r_ohm * a + rnd.gauss(0, 0.03)))
        if driving and errors and (k - int(wait_s * 50)) % (DRIVE_S * 50 // errors) == 0:
            count += 1
        if not driving and idle_errors and k % 500 == 0:
            count += idle_errors
        bus.append((t, count))
    out = {"/PowerDistribution/TotalCurrent": amps, "/PowerDistribution/Voltage": volts,
           "/SystemStats/CANBus/ReceiveErrorCount": bus}
    if said:
        out["/DriverStation/Enabled"] = [(0.0, False), (float(wait_s), True), (float(wait_s + DRIVE_S), False)]
    return out


def rate(series):
    return PM.measures({"bq": {"can": BQ.can_by_motion(series)}})["can_per_min"]


class Battery(unittest.TestCase):
    def test_the_same_battery_reads_the_same_after_a_long_wait(self):
        short, long = (B.fit(B.pairs_from_log(log(w)))["r_ohm"] for w in (5, 1200))
        self.assertAlmostEqual(short, long, delta=0.001)
        self.assertEqual((B.grade(short)[0], B.grade(long)[0]), ("good", "good"))

    def test_the_wait_is_what_it_was(self):
        """Without the enabled time to go by, the wait still wins: the fault this decision mends."""
        self.assertEqual(B.grade(B.fit(B.pairs_from_log(log(1200, said=False)))["r_ohm"])[0], "practice")

    def test_a_tired_battery_is_still_tired(self):
        self.assertEqual(B.grade(B.fit(B.pairs_from_log(log(1200, r_ohm=0.032)))["r_ohm"])[0], "retire")

    def test_what_counts_as_around_the_driving(self):
        near = B.around_driving({"/DriverStation/Enabled": [(0, False), (100, True), (115, False), (118, True), (250, False)]})
        self.assertEqual([near(t) for t in (94, 96, 110, 117, 254, 256)], [False, True, True, True, True, False])
        still_on = B.around_driving({"/DriverStation/Enabled": [(0, False), (100, True)]})
        self.assertTrue(still_on(5000), "a log that ends enabled")
        for never in ({}, {"/DriverStation/Enabled": [(0, False)]}):
            self.assertTrue(B.around_driving(never)(3), "nothing to go by: all of it")


class CanErrors(unittest.TestCase):
    def test_a_long_wait_does_not_thin_them_out(self):
        short, long = rate(log(5)), rate(log(1200))
        self.assertGreater(short, 10)
        self.assertAlmostEqual(short, long, delta=0.5)

    def test_errors_of_the_wait_are_not_the_matchs(self):
        self.assertAlmostEqual(rate(log(1200, idle_errors=20, errors=0)), 0, delta=8)
        still = BQ.can_by_motion(log(1200, idle_errors=20, errors=0))
        self.assertGreater(still["still_errors"], 2000, "build quality's own comparison keeps them")

    def test_a_log_with_no_can_numbers_has_no_rate(self):
        self.assertIsNone(rate({}))


if __name__ == "__main__":
    unittest.main()
