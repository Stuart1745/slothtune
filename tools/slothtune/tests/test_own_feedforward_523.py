"""Decision 523: a mechanism whose code gives the SPARK its own feedforward is tuned on its feedback gains only:
the same volts from the SPARK's kV, kG or kCos would act twice (an arm held up twice)."""
import os
import types
import unittest

from slothtune import autotune as A, systems, yagslcfg
from slothtune.tests.test_model_tune import practice, report

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FF = {"kS", "kV", "kA", "kG", "kCos"}

TWO = '''
class Both {
  private final SparkClosedLoopController lift = liftMotor.getClosedLoopController();
  void periodic() {
    lift.setSetpoint(state.position, ControlType.kPosition, ClosedLoopSlot.kSlot0, ff.calculate(a, b));
    wheel.getClosedLoopController().setSetpoint(rpm, ControlType.kVelocity);
    idle.getClosedLoopController().setReference(x, ControlType.kMAXMotionPositionControl, ClosedLoopSlot.kSlot0, 0.0);
  }
  void tuneWith(SlothTune tune) {
    tune.system("Lift", TunableSystem.Kind.ELEVATOR).units("meters").sparkGains(liftMotor);
    tune.system("Wheel", TunableSystem.Kind.FLYWHEEL).sparkGains(wheel);
    tune.system("Idle", TunableSystem.Kind.PIVOT).sparkGains(idle);
    tune.system("Lost", TunableSystem.Kind.PIVOT).sparkGains(somewhereElse);
  }
}
'''


class ReadFromTheCode(unittest.TestCase):
    def use(self, name, src=TWO):
        got = systems.code_use(types.SimpleNamespace(java={"Both.java": src}), name)
        return got["mode"], got["own_ff"]

    def test_each_mechanism_by_its_own_spark(self):
        self.assertEqual(self.use("Lift"), ("Position", True), "through the controller it keeps")
        self.assertEqual(self.use("Wheel"), ("Velocity", False))
        self.assertEqual(self.use("Idle"), ("MAXMotionPosition", False), "a feedforward of 0 is none")
        self.assertEqual(self.use("Lost"), (None, True), "its SPARK is not found: every call counts, and it doesn't guess a mode")
        self.assertEqual(self.use("Gone"), (None, False))

    def test_the_example_robots_mechanisms(self):
        p = yagslcfg.Project(os.path.join(REPO, "Examples"))
        want = {"Elevator": ("Position", False), "Shooter pivot": ("Position", False), "Arm shoulder": ("Position", True),
                "Arm elbow": ("Position", True), "Feeder": ("Velocity", False)}
        for name, w in want.items():
            got = systems.code_use(p, name)
            self.assertEqual((got["mode"], got["own_ff"]), w, name)

    def test_it_is_kept_with_the_run(self):
        p = types.SimpleNamespace(java={"Both.java": TWO})
        reg = systems.run_facts(p, {"name": "Lift", "control": "DutyCycle", "gains": {}}, [])["registered"]
        self.assertEqual((reg["control"], reg["own_ff"]), ("Position", True))


class OnlyTheFeedback(unittest.TestCase):
    def test_the_models_gains(self):
        for control in ("Position", "MAXMotionPosition"):
            b = dict(report(practice(), control)["basis"], own_ff=True)
            got = systems.model_gains(b)
            self.assertIn("Lift/kP", got["apply"], control)
            self.assertFalse({k.split("/")[1] for k in got["apply"]} & FF, got["apply"])
            self.assertIn("would act twice", got["note"])
            self.assertIn("kG", got["note"])
            self.assertTrue({k.split("/")[1] for k in systems.model_gains(dict(b, own_ff=False))["apply"]} & FF)

    def test_an_arm(self):
        b = dict(report(practice(), "Position")["basis"], kind="PIVOT", angle_rad_per_unit=1.0, own_ff=True, kcos={"ok": True})
        got = systems.model_gains(b)
        self.assertFalse({k.split("/")[1] for k in got["apply"]} & FF, got["apply"])
        self.assertIn("at level", got["note"])

    def test_open_loop_code_still_gets_nothing(self):
        b = dict(report(practice(), "Position")["basis"], control="DutyCycle", own_ff=True)
        self.assertEqual(systems.model_gains(b)["apply"], {})

    def test_the_round_by_round_advice(self):
        short = [{"overshoot_pct": 0.0, "error_pct": -8.0, "track_pct": 40.0, "settle_s": None, "goal": 1.0, "final": 0.9}]
        gains = {"Lift/kP": 1.0, "Lift/kG": 0.0, "Lift/kV": 0.0}
        fit = {"kV": 2.0, "kG": 0.5}
        for own in (False, True):
            opts = systems.tune_options("Lift", True, short, gains, kind="ELEVATOR", fit=fit, own_ff=own)
            touched = {k.split("/")[1] for o in opts for k in (o["action"].get("values") or {})}
            self.assertEqual(bool(touched & FF), not own, touched)
            self.assertIn("kP", touched)
            if own:
                self.assertIn("in its code", opts[0]["title"])

    def test_a_flywheel_on_its_speed_is_done_whatever_its_sparks_kv(self):
        good = [{"overshoot_pct": 0.0, "error_pct": 0.1, "track_pct": None, "settle_s": 0.3, "goal": 50.0, "final": 50.0}]
        gains = {"Wheel/kP": 0.01, "Wheel/kV": 0.0}
        for own, want in ((True, "save"), (False, "gains")):
            opts = systems.tune_options("Wheel", False, good, gains, kind="FLYWHEEL", fit={"kV": 0.02}, own_ff=own)
            self.assertEqual(opts[0]["action"]["type"], want)


class RoundByRound(unittest.TestCase):
    """Decision 525: the code's own feedforward is for a person to check, and no reason to stop before kP."""

    def tune(self, **gains):
        r = A.PracticeSystemRunner("Lift", "ELEVATOR", dict({"kP": 4.0, "kD": 0.0, "kS": 0.0, "kV": 0.0, "kG": 0.0}, **gains))
        real = r.report
        r.report = lambda doc: real(dict(doc, mechanism={"registered": {"name": "Lift", "own_ff": True}}))
        t = A.SystemTune(r, "Lift")
        t.start()
        return A.wait(t, 120)

    def test_kp_is_tuned_and_the_check_is_said_at_the_end(self):
        j = self.tune()
        self.assertGreater(len(j["rounds"]), 1, j["reason"])
        self.assertGreater(len({x["gains"]["Lift/kP"] for x in j["rounds"]}), 1)
        for x in j["rounds"]:
            self.assertEqual((x["gains"]["Lift/kV"], x["gains"]["Lift/kG"]), (0.0, 0.0))
        if j["status"] != "done":
            self.assertRegex(j["reason"], r"Check k[GV] in its code: about .+\.$")

    def test_the_sentence_ends_before_the_next(self):
        self.assertNotRegex(self.tune()["message"], r"[a-z] It is on round")


if __name__ == "__main__":
    unittest.main()
