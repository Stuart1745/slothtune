"""Decisions 302 and 303: a speed loop's model-based tune checks kP alone before the PI gains (the
book's advice: with good feedforward a flywheel or roller rarely needs kI), and every prediction
honors the SPARK's current limit, which caps the volts on top of the motor's back-EMF."""

import unittest

from slothtune import modeltune as M, systems
from slothtune.tests.test_model_tune import practice, report, tune
from slothtune.tests.test_modeltune import ELEVATOR, FLYWHEEL


class PFirstComputeTest(unittest.TestCase):
    def test_integral_off_gives_kp_alone(self):
        c = M.compute(FLYWHEEL, "FLYWHEEL", 11.0, 0.02, 3000.0, integral=False)
        self.assertEqual((c["gains"]["kI"], c["gains"]["iZone"]), (0.0, 0.0))
        self.assertGreater(c["gains"]["kP"], 0)
        self.assertIs(c["integral"], False)
        pi = M.compute(FLYWHEEL, "FLYWHEEL", 11.0, 0.02, 3000.0)
        self.assertGreater(pi["gains"]["kI"], 0)
        self.assertIs(pi["integral"], True)

    def test_a_position_loop_has_no_variant(self):
        c = M.compute(ELEVATOR, "ELEVATOR", 11.0, 0.002, 0.5, integral=False)
        self.assertIsNone(c["integral"])
        self.assertEqual(c["gains"]["kI"], 0.0)

    def test_model_gains_applies_ki_zero(self):
        rep = report(practice("FLYWHEEL"), "Velocity")
        g = systems.model_gains(rep["basis"], 1.0, integral=False)
        apply = {k.split("/")[1]: v for k, v in g["apply"].items()}
        self.assertEqual((apply["kI"], apply["iZone"]), (0.0, 0.0), "kI written as 0 so the SPARK drops it")
        self.assertIs(g["integral"], False)


class CurrentLimitTest(unittest.TestCase):
    def test_a_limit_slows_a_spin_up(self):
        gains = dict(FLYWHEEL, kP=0.01, kI=0.0, iZone=0.0)
        free = M.predict(FLYWHEEL, gains, "FLYWHEEL", 400.0, 400.0, 1e9, volts=12.0, step=True)
        held = M.predict(FLYWHEEL, gains, "FLYWHEEL", 400.0, 400.0, 1e9, volts=12.0, step=True,
                         current_limit_a=20, ohms=M.STALL_OHMS["NEO"])
        self.assertLess(held["peak_volts"], free["peak_volts"], "20 A on a NEO allows about 2.3 V from rest")
        self.assertGreater(held["settle_s"], free["settle_s"])

    def test_no_limit_is_unchanged(self):
        gains = dict(FLYWHEEL, kP=0.01, kI=0.0, iZone=0.0)
        a = M.predict(FLYWHEEL, gains, "FLYWHEEL", 400.0, 400.0, 1e9, step=True)
        b = M.predict(FLYWHEEL, gains, "FLYWHEEL", 400.0, 400.0, 1e9, step=True, current_limit_a=None, ohms=0.1)
        self.assertEqual(a, b)


class PFirstTuneTest(unittest.TestCase):
    def test_a_speed_loop_checks_kp_alone_first(self):
        r = practice("FLYWHEEL", "Velocity", {"kP": 0.0001})
        t, j = tune(r)
        self.assertEqual((j["state"], j["status"]), ("finished", "done"), j["reason"])
        first = j["checks"][0]
        self.assertIs(first["integral"], False)
        self.assertEqual(first["gains"]["Shooter/kI"], 0.0)
        if len(j["checks"]) == 1:
            self.assertIn("kP alone", j["reason"])
        else:
            self.assertIs(j["checks"][1]["integral"], True, "then the PI gains at the same push")
            self.assertEqual(j["checks"][1]["aggressiveness"], 1.0)
            trims = j["checks"][2:]
            self.assertLessEqual(len({c["integral"] for c in trims}), 1, "only the better variant is trimmed")

    def test_a_position_loop_is_unchanged(self):
        t, j = tune(practice())
        self.assertTrue(all(c["integral"] is None for c in j["checks"]))
        self.assertNotIn("P only", j["reason"])


if __name__ == "__main__":
    unittest.main()
