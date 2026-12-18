"""Decisions 338 and 342: the current budget (the lowest voltage the robot's own current limits allow,
with no robot connected) and the full-acceleration sag test (drive_step flat out, sag=1)."""

import math
import os
import shutil
import tempfile
import unittest

from slothtune import brownout as BO
from slothtune import testplan, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

BLACK = os.path.join(ROBOTS, "Black team")
PEA = os.path.join(ROBOTS, "Peashooter")


class ModelTest(unittest.TestCase):
    def test_an_accelerating_motor_draws_its_limit_at_full_output(self):
        ohms = BO.motor_ohms("neo2")                   # 12 V / 150 A
        self.assertAlmostEqual(ohms, 0.08)
        self.assertEqual(BO.accel_amps(60, ohms, 12.0), 60)
        # Sagged to 6 V, full output pushes only 75 A through the windings: under an 80 A limit.
        self.assertAlmostEqual(BO.accel_amps(80, ohms, 6.0), 75)

    def test_a_stalled_motor_draws_its_limit_times_the_duty_that_holds_it(self):
        ohms = BO.motor_ohms("neo2")
        # 40 A through 0.08 ohm needs 3.2 V: a quarter of 12.8 V, so a quarter of 40 A from the battery.
        self.assertAlmostEqual(BO.stall_amps(40, ohms, 12.8), 10.0)
        self.assertEqual(BO.stall_amps(40, ohms, 0), 0)

    def test_the_voltage_is_solved_with_its_own_sag(self):
        items = [{"limit_a": 60, "ohms": 0.08, "share": 1.0, "mode": "accel"}] * 4
        v, amps = BO.solve(items, 0.018, 12.5)
        self.assertAlmostEqual(v, 12.5 - 0.018 * amps, places=3)
        self.assertAlmostEqual(amps, 4 * 60 + BO.BASE_A, places=3)
        # More resistance, more sag, and never above the resting voltage.
        v2, _ = BO.solve(items, 0.030, 12.5)
        self.assertLess(v2, v)
        self.assertLess(v, 12.5)

    def test_motor_names(self):
        self.assertEqual(BO.motor_key("NEO 2.0"), "neo2")
        self.assertEqual(BO.motor_key("NEO V1.1"), "neo")
        self.assertEqual(BO.motor_key("NEO 550"), "neo550")
        self.assertEqual(BO.motor_key("NEO Vortex"), "vortex")
        self.assertEqual(BO.motor_key("NEO"), "neo?")
        self.assertEqual(BO.POLICY_A["neo?"], 60)       # the stricter policy for a NEO of unknown version

    def test_the_battery_to_plan_with(self):
        rows = [{"id": "2025-1", "listed": True, "mohm": 16.0, "status": "good"},
                {"id": "2025-2", "listed": True, "mohm": 24.0, "status": "practice"},
                {"id": "2025-3", "listed": True, "mohm": 40.0, "status": "retire"},
                {"id": "Borrowed", "listed": True, "mohm": 50.0, "status": None}]
        r, words = BO.battery_for_budget(rows, "2025-2")
        self.assertAlmostEqual(r, 0.024)
        self.assertIn("2025-2", words)
        r, words = BO.battery_for_budget(rows)          # nobody picked: the middle of the good ones
        self.assertAlmostEqual(r, 0.020)
        self.assertEqual(BO.battery_for_budget([]), (None, None))


@needs_robots
class BudgetTest(unittest.TestCase):
    def test_black_team_at_80_a_browns_out_and_is_told_a_lower_limit(self):
        p = yagslcfg.Project(BLACK)
        b = BO.budget(p)
        ids = [s["id"] for s in b["scenarios"]]
        self.assertEqual(ids[0], "drive")
        self.assertIn("push", ids)
        drive = b["scenarios"][0]
        self.assertEqual(b["r_ohm"], BO.DEFAULT_R_OHM)
        self.assertEqual(drive["status"], "brownout")
        self.assertGreater(drive["amps"], 300)
        sug = next(s for s in b["suggestions"] if s["kind"] == "drive_limit")
        self.assertLess(sug["value"], 80)
        self.assertEqual(sug["fix"]["path"], ["currentLimit", "drive"])
        # The suggestion really keeps the drive-only start above the floor.
        b2 = BO.budget(p, drive_limit=sug["value"])
        self.assertGreaterEqual(b2["scenarios"][0]["min_v"], b2["floor_v"])
        self.assertTrue(math.isfinite(sug["accel_ftps2"] or 0))

    def test_it_counts_every_motor_with_its_real_limit(self):
        p = yagslcfg.Project(BLACK)
        ms = {m["name"]: m for m in BO.motors(p)}
        self.assertEqual(ms["frontleft drive"]["limit_a"], 80)
        self.assertEqual(ms["frontleft steer"]["role"], "steer")
        # No smartCurrentLimit in the code: the SPARK's own 80 A, under the NEO 2.0's 80 A policy.
        self.assertEqual(ms["Shooter"]["role"], "flywheel")
        self.assertEqual(ms["Intake"]["role"], "mech")
        self.assertEqual(ms["Intake"]["limit_a"], 80)

    def test_peashooter_and_the_lint(self):
        p = yagslcfg.Project(PEA)
        b = BO.budget(p)
        self.assertEqual([s["id"] for s in b["scenarios"]], ["drive", "push"])   # no mechanisms
        F = [f for f in yagslcfg.lint(p) if f["id"].startswith("brownout")]
        for f in F:
            self.assertIn(f["level"], ("warn", "info"))      # a prediction never blocks a test
        # A measured, healthier battery path moves the prediction up.
        good = BO.budget(p, 0.012, "a fresh battery")
        self.assertGreater(good["scenarios"][0]["min_v"], b["scenarios"][0]["min_v"])
        self.assertEqual(good["r_source"], "a fresh battery")

    def test_the_floor_and_the_controller_come_from_slothtune_json(self):
        tmp = tempfile.mkdtemp()
        try:
            dst = os.path.join(tmp, "Peashooter")
            shutil.copytree(os.path.join(PEA, "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
            p = yagslcfg.Project(dst)
            self.assertEqual(BO.floor_v(p), 7.5)
            p.apply([("slothtune.json", ["currentBudget"], {"controller": "roboRIO 1"}),
                     ("slothtune.json", ["brownoutGuard"], {"floorV": 8.0})])
            p = yagslcfg.Project(dst)
            self.assertEqual(BO.floor_v(p), 8.0)
            self.assertEqual(BO.controller(p)["cut_v"], 6.3)
            self.assertEqual(BO.budget(p)["floor_v"], 8.0)
        finally:
            shutil.rmtree(tmp)


class SagTestTest(unittest.TestCase):
    def doc(self, r=0.020, v0=12.6, sim=False):
        t, iv, vv = [], [], []
        for k in range(300):
            tt = k * 0.01
            amps = 20 + 220 * max(0.0, math.sin(tt * 3.0)) ** 2
            t.append(tt)
            iv.append(amps)
            vv.append(v0 - r * amps)
        return {"test": "drive_step", "env": "SIM" if sim else "FIELD", "battery": "2025-1",
                "args": {"level": 2, "sag": 1, "reverse": 1},
                "meta": {"sag": 1, "reverse": 1, "current_limit_a": 60, **{f"speed{i}": v for i, v in
                                                                         enumerate(BO.sag_profile(3.0, True))}},
                "channels": {"t": t, "pdh_v": vv, "ibatt": iv}}

    def test_it_measures_the_lowest_volts_peak_amps_and_the_battery(self):
        rep = BO.sag_report(self.doc())
        self.assertTrue(BO.is_sag_run(self.doc()))
        self.assertAlmostEqual(rep["peak_a"], 240, delta=1)
        self.assertAlmostEqual(rep["min_v"], 12.6 - 0.020 * 240, delta=0.05)
        self.assertAlmostEqual(rep["fit"]["r_ohm"], 0.020, places=4)
        self.assertEqual(rep["starts"], 4 + 1)    # four from a stop, and the first leg of the reversal
        self.assertTrue(rep["reversal"])
        self.assertTrue(any("floor" in f["title"] for f in rep["findings"]))

    @needs_robots
    def test_it_compares_with_the_budget_for_the_same_start(self):
        rep = BO.sag_report(self.doc(), yagslcfg.Project(PEA))
        self.assertIn("predicted", rep)
        self.assertAlmostEqual(rep["predicted"]["r_ohm"], 0.020, places=3)   # this run's own battery
        self.assertIn("model_ratio", rep)
        self.assertTrue(any("budget" in f["title"] for f in rep["findings"]))

    def test_a_deep_sag_is_a_brownout_and_the_simulator_is_practice(self):
        rep = BO.sag_report(self.doc(r=0.026))
        self.assertTrue(any(f["level"] == "error" for f in rep["findings"]))
        rep = BO.sag_report(self.doc(sim=True))
        self.assertTrue(any("simulator" in f["title"] for f in rep["findings"]))

    def test_the_test_bar_counts_the_sag_profile(self):
        p = testplan.plan("drive_step", BO.SAG_ARGS, "FIELD", 3.0, space_m=30)
        self.assertEqual(p["targets"], BO.sag_profile(3.0))
        p = testplan.plan("drive_step", BO.SAG_REVERSE_ARGS, "FIELD", 3.0, space_m=30)
        self.assertEqual(len(p["targets"]), 11)


if __name__ == "__main__":
    unittest.main()
