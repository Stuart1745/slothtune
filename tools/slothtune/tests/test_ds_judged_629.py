"""Decision 629: the link, the roboRIO's CPU and the CAN bus are judged on the time the robot was enabled."""
import random
import unittest
from unittest import mock

from slothtune import dslog as D
from slothtune.tests import test_first_ds_500 as FIRST
from slothtune.tests.test_dslog import dslog_bytes, record

_NO_TESTS = mock.patch.object(D, "test_windows", return_value=[])
JUDGED = ("dslog-trip", "dslog-loss", "dslog-cpu", "dslog-can")


def setUpModule():
    _NO_TESTS.start()


def tearDownModule():
    _NO_TESTS.stop()


def session(wait_s, drive_s=60, bad_driving=True, bad_waiting=False):
    """A quiet or a bad wait, a bad or a quiet drive, and 5 s more of the wait."""
    r = random.Random(4)

    def one(mode, bad):
        if not bad:
            return record(mode, volts=12.0, cpu=0.45, can=0.3)
        return record(mode, volts=12.0, cpu=0.98, can=0.93, trip=60.0 if r.random() < 0.3 else 25.0, loss=0.32 if r.random() < 0.35 else 0.0)

    recs = [one("disabled", bad_waiting) for _ in range(wait_s * 50)] + [one("teleop", bad_driving) for _ in range(drive_s * 50)]
    s = D.summary(D.read_dslog(dslog_bytes(recs + [one("disabled", bad_waiting) for _ in range(250)])), ())
    return s, {c["id"]: c for c in D.checks(s)}


def warned(checks):
    return [i for i in JUDGED if i in checks and checks[i]["level"] == "warn"]


class Ni(unittest.TestCase):
    def test_a_long_wait_hides_nothing(self):
        (a, short), (b, long) = session(5), session(1200)
        for k in ("trip_ms", "loss_pct", "cpu_p95_pct", "can_p95_pct"):
            self.assertEqual(a[k], b[k], k)
        self.assertEqual(warned(short), list(JUDGED))
        self.assertEqual(warned(long), list(JUDGED))
        self.assertTrue(all(long[i]["title"].endswith("while enabled") for i in JUDGED), long)

    def test_trouble_while_it_waited_is_not_the_drives(self):
        self.assertEqual(warned(session(300, bad_driving=False, bad_waiting=True)[1]), [])

    def test_a_session_that_hardly_drove_is_judged_whole(self):
        for drive in (0, 5):
            s, c = session(60, drive_s=drive, bad_driving=False, bad_waiting=True)
            self.assertEqual(s["judged"], "all")
            self.assertEqual(warned(c), list(JUDGED))
            self.assertFalse(any("while enabled" in c[i]["title"] for i in JUDGED))


class First(unittest.TestCase):
    def series(self, enabled_from):
        quiet_then_busy = lambda lo, hi: [(t, hi if t >= 80 else lo) for t in range(2, 99)]  # noqa: E731
        return FIRST.session(**{"Status/Robot/StatusWord": [(0, 0), (enabled_from, 6)],
                                "Status/Resources/CanBusUtilizations": quiet_then_busy([20.0], [90.0]),
                                "Status/Resources/CPU": quiet_then_busy(30.0, 98.0)})

    def test_the_same_for_the_first_driver_station(self):
        s, c = FIRST.by(self.series(80))
        self.assertEqual((s["judged"], s["can_p95_pct"], s["cpu_p95_pct"]), ("enabled", 90.0, 98.0))
        self.assertEqual(c["dslog-cpu"]["title"], "The robot controller's CPU ran at 98% while enabled")

    def test_enabled_too_short_there_too(self):
        self.assertEqual(FIRST.summary(self.series(95))["judged"], "all")


if __name__ == "__main__":
    unittest.main()
