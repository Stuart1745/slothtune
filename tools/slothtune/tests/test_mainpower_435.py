"""Decision 435: the main power path flickering. A made-up minute of driving on a battery with a known
resistance: the PDH's voltage and current, the roboRIO's voltage and four controllers' voltages every
20 ms. Dips are then planted: ones nothing explains that every meter sees, a heavy load the battery
explains, one a controller doesn't see, a slow sag."""

import math
import unittest

from slothtune import buildquality as BQ, logsummary as L

R_OHM = 0.018
REST_V = 12.6
MOTORS = ("frontleft drive", "frontright drive", "backleft drive", "backright drive")
END = 60.0


def amps_at(t, loads=()):
    """A driver's pushes, 5 to 115 A, and any extra ``loads``: [(start, end, amps)]."""
    return 60 + 55 * math.sin(2 * math.pi * t / 12.0) + sum(a for s, e, a in loads if s <= t < e)


def series(flickers=(), loads=(), blind=None, sag=None, tired=1.0, motors=MOTORS, rio=True):
    """``flickers``: [(start, seconds, volts lost)] seen by every meter but ``blind`` (a motor's name, "rio"
    or "pdh"); ``loads``: extra current the battery answers with ``tired`` times its usual resistance;
    ``sag``: (start, seconds, volts) a slow fall and rise nothing explains."""
    s = L.Series()
    s["/DriverStation/Enabled"] = [(0.0, False), (1.0, True), (END, False)]
    keys = {"pdh": "/PowerDistribution/Voltage", "rio": "/SystemStats/BatteryVoltage"}
    keys.update({m: f"/RealOutputs/Motors/{m}/BusVolts" for m in motors})
    off = {"pdh": 0.0, "rio": 0.05}
    for k in keys:
        s[keys[k]] = []
    s["/PowerDistribution/TotalCurrent"] = []
    for n in range(int(END / 0.02)):
        t = round(n * 0.02, 6)
        i = amps_at(t, loads)
        extra = sum(a for a0, a1, a in loads if a0 <= t < a1)
        v = REST_V - R_OHM * (i - extra) - R_OHM * tired * extra + 0.01 * ((n * 37) % 7 - 3) / 3
        if sag and sag[0] <= t < sag[0] + sag[1]:
            v -= sag[2] * math.sin(math.pi * (t - sag[0]) / sag[1])
        lost = sum(d for a, dur, d in flickers if a <= t < a + dur)
        s["/PowerDistribution/TotalCurrent"].append((t, i))
        for k, key in keys.items():
            s[key].append((t, v - off.get(k, 0.1) - (0.0 if k == blind else lost)))
    if not rio:
        del s[keys["rio"]]
    return s


FOUR = [(10.0, 0.06, 3.0), (20.0, 0.06, 2.5), (33.0, 0.08, 4.0), (47.0, 0.06, 3.0)]


class Flickers(unittest.TestCase):
    def test_the_battery_is_measured_from_the_same_log(self):
        m = BQ.main_flickers(series())
        self.assertAlmostEqual(m["r_ohm"], R_OHM, delta=0.001)
        self.assertEqual((m["steps"], m["not_all"], m["controllers"]), ([], 0, 4))

    def test_dips_every_meter_sees_that_the_current_does_not_explain(self):
        m = BQ.main_flickers(series(FOUR), jolts=[9.5, 46.2, 55.0])
        self.assertEqual([round(x["t"], 2) for x in m["steps"]], [10.0, 20.0, 33.0, 47.0])
        for x, (_, _, lost) in zip(m["steps"], FOUR):
            self.assertAlmostEqual(x["dip_v"], lost, delta=0.5)
            self.assertLessEqual(x["dip_v"], lost + 0.05, "never more than was lost")
        self.assertEqual([x["hit"] for x in m["steps"]], [True, False, False, True])
        self.assertEqual(m["steps"][0]["when"], "teleop +9.0 s")
        self.assertEqual(m["not_all"], 0)

    def test_a_heavy_load_the_battery_explains_is_not_one(self):
        # 150 A more for half a second: 2.7 V down, all of it the battery's own resistance.
        m = BQ.main_flickers(series(loads=[(15.0, 15.5, 150.0), (40.0, 40.3, 150.0)]))
        self.assertEqual(m["steps"], [])

    def test_a_tired_battery_sagging_further_is_not_one(self):
        # The same load on a battery reading 1.8 times its whole-log resistance: inside the margin.
        m = BQ.main_flickers(series(loads=[(15.0, 15.5, 150.0)], tired=1.8))
        self.assertEqual(m["steps"], [])

    def test_a_dip_one_controller_did_not_see_is_not_counted(self):
        m = BQ.main_flickers(series(FOUR[:1], blind="backleft drive"))
        self.assertEqual((m["steps"], m["not_all"]), ([], 1))

    def test_a_dip_the_roborio_did_not_see_is_not_counted(self):
        m = BQ.main_flickers(series(FOUR[:1], blind="rio"))
        self.assertEqual((m["steps"], m["not_all"]), ([], 1))

    def test_a_controller_off_the_bus_does_not_veto(self):
        s = series(FOUR[:1], blind="backleft drive")
        s["/RealOutputs/Motors/backleft drive/Present"] = [(0.0, True), (5.0, False)]
        m = BQ.main_flickers(s)
        self.assertEqual(len(m["steps"]), 1)

    def test_a_slow_sag_is_not_sudden(self):
        m = BQ.main_flickers(series(sag=(25.0, 2.0, 4.0)))
        self.assertEqual(m["steps"], [])

    def test_what_the_log_must_have(self):
        self.assertIsNone(BQ.main_flickers(series(FOUR, motors=MOTORS[:1])), "one controller can't say 'all'")
        self.assertIsNone(BQ.main_flickers(series(FOUR, rio=False)))
        s = series(FOUR)
        del s["/PowerDistribution/TotalCurrent"]
        self.assertIsNone(BQ.main_flickers(s), "no current: the battery can't be measured")


class Finding(unittest.TestCase):
    def logs(self, *plans):
        return [BQ.read_log(series(p), f"m{k + 1}.wpilog") for k, p in enumerate(plans)]

    def test_repeated_dips_point_at_the_shared_path_without_naming_a_part(self):
        f = next(f for f in BQ.judge_logs(self.logs(FOUR)) if f["id"] == "main_flicker")
        self.assertEqual(f["title"], "The whole robot's voltage dips for an instant, 4 times: the main power path")
        self.assertIn("fell suddenly 4 times in 1 log", f["seen"])
        self.assertRegex(f["seen"], r"2\.\d to [34]\.\d V further than the battery explains")
        self.assertIn("18 m\u03a9", f["seen"])
        self.assertIn("all 4 motor controllers", f["seen"])
        self.assertIn("teleop +9.0 s, teleop +19.0 s", f["seen"])
        for part in ("battery's lugs", "battery connector", "main breaker", "PDH's input"):
            self.assertIn(part, f["cause"])
        self.assertIn("can't say which", f["cause"])
        self.assertEqual(f["level"], "warn")

    def test_every_lesson_and_problem_it_names_exists(self):
        from slothtune.tests.test_framegaps_427 import links_exist

        links_exist(self, BQ.judge_main(self.logs(FOUR)))

    def test_how_many_followed_a_hit(self):
        g = BQ.read_log(series(FOUR), "m1.wpilog")
        g["main"] = BQ.main_flickers(series(FOUR), jolts=[9.5, 19.9, 46.2])
        f = BQ.judge_main([g])[0]
        self.assertIn("3 of them within a second after a hit", f["seen"])
        self.assertEqual(f["level"], "bad")

    def test_twice_in_one_log_is_not_yet_a_pattern(self):
        self.assertEqual(BQ.judge_main(self.logs(FOUR[:2])), [])

    def test_once_in_each_of_two_logs_is(self):
        f = BQ.judge_main(self.logs(FOUR[:1], FOUR[1:2]))[0]
        self.assertEqual(f["logs"], 2)
        self.assertIn("teleop +9.0 s in m1.wpilog, teleop +19.0 s in m2.wpilog", f["seen"])

    def test_a_read_kept_from_before_has_no_measurement(self):
        g = BQ.read_log(series(FOUR), "old.wpilog")
        del g["main"], g["electrical"]
        self.assertFalse([f for f in BQ.judge_logs([g]) if f["id"] == "main_flicker"])

    def test_what_it_could_not_see_is_said(self):
        g = BQ.read_log(series(FOUR, motors=MOTORS[:1]), "a.wpilog")
        words = " ".join(BQ.can_not_see([g], {}))
        self.assertIn("The main power path flickering", words)
        self.assertNotIn("The main power path flickering", " ".join(BQ.can_not_see(self.logs(FOUR), {})))


if __name__ == "__main__":
    unittest.main()
