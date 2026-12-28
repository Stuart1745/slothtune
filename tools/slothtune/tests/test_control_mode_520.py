"""Decisions 520 and 521: how a mechanism's code runs its SPARK: REV's MAXMotion names, a mode REVLib can't tell,
and what the robot said of the mechanism kept with its measuring run."""
import json
import math
import types
import unittest

from slothtune import advisor, contract as C, systems
from slothtune.link import RobotLink
from slothtune.tests.test_model_tune import practice, report

ARM = '''
public class Arm {
  // was: elbow.getClosedLoopController().setSetpoint(x, ControlType.kVelocity);
  void periodic() {
    elbow.getClosedLoopController().setSetpoint(x, ControlType.kPosition, ClosedLoopSlot.kSlot0, volts, ArbFFUnits.kVoltage);
  }
  void tuneWith(SlothTune tune) { tune.system("Elbow", TunableSystem.Kind.PIVOT).sparkGains(elbow); }
}
'''


def code(**files):
    return types.SimpleNamespace(java={k + ".java": v for k, v in files.items()})


class Names(unittest.TestCase):
    def test_every_closed_loop_rev_has_is_one_the_tuner_knows(self):
        rev = ("kPosition", "kVelocity", "kMAXMotionPositionControl", "kMAXMotionVelocityControl")   # REVLib 2026.0.5
        self.assertEqual({systems.control_name(n[1:]) for n in rev}, set(systems.MODE_GAINS))
        self.assertEqual(systems.control_name("DutyCycle"), "DutyCycle")
        self.assertEqual(systems.control_name(None), "")

    def test_the_link_gives_the_tuners_names(self):
        told = {C.SYSTEMS_NAMES: ["Lift"], C.SYSTEMS_KINDS: ["ELEVATOR"], C.SYSTEMS_CONTROL: ["MAXMotionPositionControl"]}
        lk = types.SimpleNamespace(get=lambda kind, topic, default=None: told.get(topic, []))
        self.assertEqual(RobotLink.systems(lk)[0]["control"], "MAXMotionPosition")

    def test_maxmotion_gets_its_feedforward_and_its_profile(self):
        got = report(practice(), systems.control_name("MAXMotionPositionControl"))["computed"]["apply"]
        for k in ("kV", "mmCruise", "mmAccel"):
            self.assertGreater(got[f"Lift/{k}"], 0, k)


class FromTheCode(unittest.TestCase):
    def test_the_only_mode_in_its_file(self):
        self.assertEqual(systems.mode_in_code(code(Arm=ARM), "Elbow"), "Position", "a commented-out line doesn't count")
        self.assertIsNone(systems.mode_in_code(code(Arm=ARM), "Wrist"), "not registered there")
        both = ARM.replace("void periodic() {", "void periodic() { wheel.setSetpoint(1, ControlType.kVelocity);")
        self.assertIsNone(systems.mode_in_code(code(Arm=both), "Elbow"), "two modes: it doesn't guess")
        open_loop = ARM.replace("ControlType.kPosition", "ControlType.kDutyCycle")
        self.assertIsNone(systems.mode_in_code(code(Arm=open_loop), "Elbow"))
        self.assertIsNone(systems.mode_in_code(None, "Elbow"))

    def test_the_robots_word_comes_first(self):
        p = code(Arm=ARM)
        for told, want in (("DutyCycle", "Position"), ("Voltage", "Position"), ("MAXMotionPosition", "MAXMotionPosition"), ("", "")):
            self.assertEqual(systems.with_mode(p, {"name": "Elbow", "control": told})["control"], want, told)
        self.assertEqual(systems.with_mode(p, None), {})


class KeptWithTheRun(unittest.TestCase):
    def test_a_saved_measuring_run_reads_as_it_did_on_the_robot(self):
        r = practice()
        r.control = "MAXMotionPosition"
        doc = r.run("system_id")[0]
        reg = dict(r.registered(), index=0, position=float("nan"))
        doc["mechanism"] = systems.run_facts(None, reg, [{"name": "x", "kind": "NEO V1.1", "limit": 40}])
        self.assertEqual(doc["mechanism"]["registered"]["control"], "MAXMotionPosition")
        json.dumps(doc["mechanism"], allow_nan=False)
        apply = advisor.analyze(doc, {})["computed"]["apply"]
        self.assertTrue(any(k.endswith("/kV") for k in apply), apply)
        doc.pop("mechanism")
        self.assertEqual(advisor.analyze(doc, {})["computed"]["apply"], {}, "an older run: as before")

    def test_a_number_the_robot_left_out_is_none(self):
        got = systems.run_facts(None, {"name": "A", "gains": {"kP": {"value": 1.0, "min": math.nan, "max": math.inf}}}, [])
        self.assertEqual(got["registered"]["gains"]["kP"], {"value": 1.0, "min": None, "max": None})


if __name__ == "__main__":
    unittest.main()
