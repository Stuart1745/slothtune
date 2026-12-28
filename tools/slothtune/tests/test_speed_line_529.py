"""Decision 529: in plain Position mode REV applies no kV, so a mechanism on its own profile runs behind unless its
code sends the volts for its speed. The reports write that line, with the measured numbers and the code's names."""

import types
import unittest

from slothtune import systems
from slothtune.tests.test_model_tune import practice, report
from slothtune.tests.test_told_setpoint_527 import follow

CODE = '''
class Lift {
  private final SparkClosedLoopController loop = motor.getClosedLoopController();
  void periodic() {
    next = profile.calculate(0.02, next, goal);
    %s
  }
  void tuneWith(SlothTune tune) { tune.system("Lift", TunableSystem.Kind.ELEVATOR).sparkGains(motor); }
}
'''
PLAIN = "loop.setSetpoint(next.position, ControlType.kPosition);"


def use(call):
    return systems.code_use(types.SimpleNamespace(java={"Lift.java": CODE % call}), "Lift")


def sent(volts, mode="kPosition"):
    return use(f"loop.setSetpoint(next.position, ControlType.{mode}, ClosedLoopSlot.kSlot1, {volts}, ArbFFUnits.kVoltage);")


class WhatTheCodeSends(unittest.TestCase):
    def test_speed_and_gravity_are_told_apart(self):
        for volts, own, speed in (
                ("kV * next.velocity", False, True),
                ("kV * next.velocity + kS * Math.signum(next.velocity)", False, True),
                ("hold() + kV * next.velocity", True, True),
                ("hold(-1)", True, False),
                ("ff.calculate(next.position, next.velocity)", True, True),   # WPILib's: gravity is in it
                ("0.0", False, False)):
            got = sent(volts)
            self.assertEqual((got["own_ff"], got["speed"]), (own, speed), volts)
        # MAXMotion applies the SPARK's own kV: speed volts from the code as well would act twice.
        self.assertTrue(sent("kV * next.velocity", "kMAXMotionPositionControl")["own_ff"])

    def test_the_line_uses_the_codes_own_names(self):
        line = systems.speed_line(use(PLAIN)["call"], 3.7049, 0.12)
        self.assertEqual("".join(line.split()), "loop.setSetpoint(next.position,ControlType.kPosition,ClosedLoopSlot.kSlot0,"
                         "3.705*next.velocity+0.12*Math.signum(next.velocity),ArbFFUnits.kVoltage);")
        kept = systems.speed_line(sent("hold(-1)")["call"], 2.0)
        self.assertIn("ClosedLoopSlot.kSlot1, hold(-1) + 2 * next.velocity,", kept)
        # What it writes, read back, is code that sends its speed.
        self.assertTrue(use(line)["speed"])
        self.assertFalse(use(line)["own_ff"])

    def test_no_line_where_it_cant_know(self):
        self.assertIsNone(use("loop.setSetpoint(target, ControlType.kPosition);")["call"], "no profile to take a speed from")
        self.assertIsNone(use("loop.setSetpoint(next.position, ControlType.kMAXMotionPositionControl);")["call"])
        for call, kv in ((None, 3.0), (use(PLAIN)["call"], None), (use(PLAIN)["call"], float("nan"))):
            self.assertEqual(systems.speed_line(call, kv), "")


class InTheReports(unittest.TestCase):
    def basis(self, **kw):
        return dict(report(practice(), "Position")["basis"], call=use(PLAIN)["call"], **kw)

    def test_the_measuring_run(self):
        got = systems.model_gains(self.basis())
        self.assertIn("next.velocity", got["line"])
        self.assertIn("carries no speed", got["note_title"])
        self.assertIn("Lift/kG", got["apply"], "gravity stays the SPARK's")
        done = systems.model_gains(self.basis(speed=True))
        self.assertEqual(done["line"], "")
        self.assertIn("sends the volts for its speed itself", done["note_title"])

    def test_the_step_test(self):
        d = follow(kP=0.01)
        reg = {"name": "Arm", "control": "Position", "call": use(PLAIN)["call"]}
        lines = lambda r: [f["line"] for f in r["findings"] if f.get("line")]   # noqa: E731
        r = systems.step_report(dict(d, mechanism={"registered": reg}))
        self.assertEqual(len(lines(r)), 1, r["findings"])
        self.assertIn("setpoint", r["options"][0]["title"])
        self.assertTrue(r["options"][0]["in_code"], "the tuner goes past it to kP")
        self.assertFalse([o for o in r["options"] if "Arm/kV" in (o["action"].get("values") or {})], "a kV that does nothing")
        self.assertFalse(lines(systems.step_report(dict(d, mechanism={"registered": dict(reg, speed=True)}))))
        self.assertFalse(lines(systems.step_report(dict(follow(kP=0.02, cap=60), mechanism={"registered": reg}))), "a limit first")


if __name__ == "__main__":
    unittest.main()
