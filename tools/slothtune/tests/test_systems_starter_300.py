"""Decision 300: a mechanism's first physics from what the code and design file already say
(systems.starter), so a new robot's mechanisms get a safe test - the pit test's too - before
anyone links a calculator."""

import json
import os
import unittest

from slothtune import mechanics, systems as SY, wiring, yagslcfg
from slothtune.robotrepo import ROBOTS, skip_module_without_robots
skip_module_without_robots()


class Project:
    def __init__(self, java=None):
        self.java = java or {}


def watched(name, kind):
    return {f"src/main/java/frc/robot/{name}.java": f'w.watch("{name}", motor, MotorKind.{kind});'}


class Starter(unittest.TestCase):
    def test_a_flywheel_counted_in_motor_rpm_needs_no_ratio(self):
        reg = {"name": "Shooter", "kind": "FLYWHEEL", "units": "RPM", "motors": ["Shooter"]}
        st = SY.starter(Project(watched("Shooter", "NEO_2_0")), reg)
        self.assertTrue(st["ok"], st)
        ph = st["physics"]
        self.assertEqual((ph["kind"], ph["motor"], ph["count"], ph["ratio"]), ("flywheel", "NEO 2.0", 1, 1.0))
        self.assertIn("the code's motor guard", st["from"][0])
        p = SY.plan({"physics": ph}, reg)
        self.assertTrue(p["ok"], p)
        free_rpm = mechanics.MOTORS["NEO 2.0"][3]
        self.assertAlmostEqual(p["b"], mechanics.FLYWHEEL_FRACTION * free_rpm, places=3)
        self.assertAlmostEqual(p["a"], p["b"] / 2, places=6)

    def test_the_ratio_would_change_a_wheel_counted_at_the_wheel(self):
        reg = {"name": "Shooter", "kind": "FLYWHEEL", "units": "wheel RPM", "motors": ["Shooter"]}
        st = SY.starter(Project(watched("Shooter", "VORTEX")), reg)
        self.assertFalse(st["ok"])
        self.assertTrue(any("gear ratio" in m for m in st["missing"]), st)

    def test_an_arm_takes_the_design_files_ratio_and_still_needs_its_limits(self):
        design = {"motors": [{"name": "Arm", "motor": {"type": "sparkmax_neo2"}, "gearRatio": 100}]}
        reg = {"name": "Arm", "kind": "PIVOT", "units": "deg", "motors": ["Arm"]}
        st = SY.starter(Project(), reg, design)
        self.assertTrue(st["ok"], st)
        self.assertEqual((st["physics"]["motor"], st["physics"]["ratio"]), ("NEO 2.0", 100.0))
        self.assertIn("the design file", " ".join(st["from"]))
        self.assertFalse(SY.plan({"physics": st["physics"]}, reg)["ok"], "no limits: nothing moves it")
        p = SY.plan({"physics": st["physics"]}, dict(reg, min=10.0, max=90.0))
        self.assertTrue(p["ok"], p)
        free_deg = mechanics.MOTORS["NEO 2.0"][3] * 6 / 100
        self.assertAlmostEqual(p["vmax"], mechanics.SPEED_FRACTION * free_deg, places=3)
        self.assertTrue(10 < p["a"] < p["b"] < 90)

    def test_an_arm_without_its_ratio_is_refused(self):
        st = SY.starter(Project(watched("Arm", "NEO_V1_1")), {"name": "Arm", "kind": "PIVOT", "units": "deg", "motors": ["Arm"]})
        self.assertFalse(st["ok"])
        self.assertEqual(st["from"], ["1 × NEO (the code's motor guard)"])

    def test_an_elevator_needs_its_spool(self):
        design = {"motors": [{"name": "Lift", "motor": {"type": "sparkflex_vortex"}, "gearRatio": 5}]}
        st = SY.starter(Project(), {"name": "Lift", "kind": "ELEVATOR", "units": "m", "motors": ["Lift"]}, design)
        self.assertFalse(st["ok"])
        self.assertTrue(any("spool" in m for m in st["missing"]), st)

    def test_no_motor_named_anywhere(self):
        st = SY.starter(Project(), {"name": "Feeder", "kind": "ROLLER", "units": "RPM", "motors": ["Feeder"]})
        self.assertFalse(st["ok"])
        self.assertTrue(any("its motor" in m for m in st["missing"]), st)

    def test_an_unknown_neo_is_not_guessed(self):
        st = SY.starter(Project(watched("Feeder", "NEO_UNKNOWN")), {"name": "Feeder", "kind": "ROLLER", "units": "RPM", "motors": ["Feeder"]})
        self.assertFalse(st["ok"])

    def test_two_motors_both_drive(self):
        java = {"S.java": 'w.watch("L", a, MotorKind.VORTEX); w.watch("R", b, MotorKind.VORTEX);'}
        st = SY.starter(Project(java), {"name": "Shooter", "kind": "FLYWHEEL", "units": "RPM", "motors": ["L", "R"]})
        self.assertEqual(st["physics"]["count"], 2)

    def test_its_physics_read_back_as_typed_physics(self):
        st = SY.starter(Project(watched("Shooter", "NEO_2_0")), {"name": "Shooter", "kind": "FLYWHEEL", "units": "RPM", "motors": ["Shooter"]})
        self.assertEqual(SY.physics({"physics": st["physics"]}, "FLYWHEEL")["calculator"], "the robot code")


class BlackTeamShooter(unittest.TestCase):
    """Decision 300 (Stuart 12-10): Black team's Shooter has a test plan, so the pit test spins it."""

    def setUp(self):
        self.p = yagslcfg.Project(os.path.join(ROBOTS, "Black team"))
        self.reg = {"name": "Shooter", "kind": SY.in_code(self.p)["Shooter"], "units": "RPM", "motors": ["Shooter"]}

    def test_its_saved_physics_give_a_plan(self):
        entry = SY.settings(self.p)["Shooter"]
        p = SY.plan(entry, self.reg)
        self.assertTrue(p["ok"], p)
        self.assertLess(p["b"], 5000, "below its corner shot, 5000 RPM")

    def test_the_saved_physics_are_what_the_starter_gives(self):
        st = SY.starter(self.p, self.reg, wiring._design(self.p))
        self.assertTrue(st["ok"], st)
        self.assertEqual(json.loads(json.dumps(st["physics"])), SY.settings(self.p)["Shooter"]["physics"])


if __name__ == "__main__":
    unittest.main()
