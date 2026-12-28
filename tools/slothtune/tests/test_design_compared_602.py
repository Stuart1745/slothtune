"""Decision 602: Design check says the design matches only in what it could compare."""
import types
import unittest
from unittest import mock

from slothtune import designcheck as K

ROW = {"name": "Lift", "motor": "NEO Vortex"}
VORTEX = {"key": "vortex", "label": "NEO Vortex", "count": 1}
CODE = """guard.watch("Lift", motor);
config.smartCurrentLimit(40);
controller.setSetpoint(3000, ControlType.kVelocity);
"""


def check(d, src=CODE, rows=(ROW,)):
    p = types.SimpleNamespace(java={"Lift.java": src} if src else {})
    with mock.patch.object(K.D, "predicts", return_value={}):
        return K.check_mechanism(d, p, list(rows))


class Mechanism(unittest.TestCase):
    FULL = {"motor": VORTEX, "current_limit_a": 40, "target_rpm": 3000, "ratio": 1.0, "kind": "flywheel"}

    def test_all_four_compared(self):
        self.assertEqual([(f["level"], f["title"], f["why"]) for f in check(self.FULL)],
                         [("ok", "The design matches the robot", "The motor, the motor count, the current limit and the targets agree.")])

    def test_without_its_code_it_says_so(self):
        f = check(self.FULL, src=None)[-1]
        self.assertEqual((f["level"], f["title"]), ("ok", "The design matches the robot in what could be compared"))
        self.assertIn("The motor and the motor count agree. Not compared: the current limit (no code found", f["why"])

    def test_a_design_with_only_a_motor(self):
        f = check({"motor": {"key": "vortex", "label": "NEO Vortex"}})[-1]
        self.assertIn("The motor agrees. Not compared: the motor count (the design doesn't say)", f["why"])

    def test_nothing_to_compare_is_not_a_match(self):
        f = check({}, src=None, rows=[{"name": "Lift", "motor": None}])[-1]
        self.assertEqual((f["level"], f["title"]), ("info", "Nothing in this design could be compared with the robot"))


class Drivetrain(unittest.TestCase):
    def test_a_bare_design_does_not_match_the_files(self):
        p = types.SimpleNamespace(drive_kind=lambda: "vortex", drive_gear=lambda: 5.08, wheel_d_in=lambda: 3.0, phys={},
                                  mass=lambda: (50.0, "weighed"), pathplanner=None)
        self.assertEqual(K.check_drivetrain({}, p)[0][0]["level"], "info")
        F, _ = K.check_drivetrain({"motor": dict(VORTEX, count=4), "wheel_diameter_m": 0.0762}, p)
        self.assertIn("The motor and the wheel agree. Not compared: the gearing (the design doesn't say); the mass", F[0]["why"])


if __name__ == "__main__":
    unittest.main()
