"""Decision 530: what a mechanism's own code gets wrong about its SPARK's closed loop, found by reading it."""

import os
import types
import unittest

from slothtune import loopcode, systems, yagslcfg

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

CODE = '''
class Lift {
  private final TrapezoidProfile profile = new TrapezoidProfile(new TrapezoidProfile.Constraints(1, 2));
  private final SparkClosedLoopController loop = motor.getClosedLoopController();
  Lift() { %(config)s }
  void periodic() {
    next = profile.calculate(0.02, next, goal);
    %(before)s
    loop.setSetpoint(%(call)s);
  }
  double hold(double at) { return kG * Math.cos(at); }
  double both(double at) { return kG + kV * next.velocity; }
  %(more)s
}
'''


def ids(call="next.position, ControlType.kPosition", config="", before="", more="", name="Lift.java"):
    src = CODE % {"call": call, "config": config, "before": before, "more": more}
    return [f["id"] for f in loopcode.findings(types.SimpleNamespace(java={name: src}))]


def sends(volts, mode="kPosition"):
    return f"next.position, ControlType.{mode}, ClosedLoopSlot.kSlot0, {volts}, ArbFFUnits.kVoltage"


class Speed(unittest.TestCase):
    def test_a_profile_with_no_speed_volts(self):
        self.assertEqual(ids(), ["loop_no_speed_volts"])
        self.assertEqual(ids(sends("hold(angle)")), ["loop_no_speed_volts"], "holding volts only: its body says so")
        self.assertEqual(ids(sends("kG")), ["loop_no_speed_volts"])

    def test_speed_sent_in_any_of_the_usual_ways(self):
        for volts, before in (("kV * next.velocity", ""), ("hold(a) + kV * next.velocity", ""), ("both(a)", ""),
                              ("ff.calculate(next.velocity)", ""), ("ff", "double ff = feed.calculate(next.position, next.velocity);")):
            self.assertEqual(ids(sends(volts), before=before), [], volts)

    def test_what_it_cannot_follow_it_does_not_judge(self):
        self.assertEqual(ids(sends("volts")), [], "a name set somewhere else")
        self.assertEqual(ids(sends("model.holding(a)")), [])
        self.assertEqual(ids("goal, ControlType.kPosition"), [], "no profile's state in the call")
        self.assertEqual(ids("next.position, ControlType.kMAXMotionPositionControl"), [])

    def test_the_line_keeps_the_codes_names(self):
        f = loopcode.findings(types.SimpleNamespace(java={"Lift.java": CODE % {
            "call": sends("hold(a)"), "config": "", "before": "", "more": ""}}))[0]
        self.assertIn("loop.setSetpoint(next.position, ControlType.kPosition, ClosedLoopSlot.kSlot0, "
                      "hold(a) + kV * next.velocity, ArbFFUnits.kVoltage);", f["fix"]["instruction"])


class TheSparksOwn(unittest.TestCase):
    OK = sends("kV * next.velocity")

    def test_a_kv_that_does_nothing(self):
        self.assertEqual(ids(self.OK, "c.closedLoop.feedForward.kS(0.1).kV(2.0);"), ["loop_kv_ignored"])
        self.assertEqual(ids(self.OK, "c.closedLoop.feedForward.kV(0.0);"), [])
        self.assertEqual(ids("next.position, ControlType.kMAXMotionPositionControl", "c.closedLoop.feedForward.kV(2.0);"), [])

    def test_gravity_twice(self):
        wpi = "ArmFeedforward ff = new ArmFeedforward(0, 0.4, 2);"
        call = sends("ff.calculate(next.position, next.velocity)")
        self.assertEqual(ids(call, "c.closedLoop.feedForward.kCos(0.4);", more=wpi), ["loop_gravity_twice"])
        self.assertEqual(ids(call, more=wpi), [])
        self.assertEqual(ids(self.OK, "c.closedLoop.feedForward.kCos(0.4);"), [], "speed only: gravity is the SPARK's")

    def test_a_mode_revlib_cannot_say(self):
        reg = 'void t(SlothTune tune) { tune.system("Lift", K).sparkGains(motor)%s; }'
        self.assertEqual(ids(self.OK, more=reg % ""), ["loop_mode_unsaid"])
        self.assertEqual(ids(self.OK, more=reg % ".control(ControlType.kPosition)"), [])


class OnRealCode(unittest.TestCase):
    def test_our_robots_have_none(self):
        for robot in ("Peashooter", "Black team", "Examples"):
            self.assertEqual(loopcode.findings(yagslcfg.Project(os.path.join(REPO, robot))), [], robot)

    def test_the_mechanisms_reader_follows_a_name_too(self):
        src = (CODE % {"call": sends("ff"), "config": "", "before": "double ff = feed.calculate(next.position, next.velocity);",
                       "more": 'void t(SlothTune tune) { tune.system("Lift", K).sparkGains(motor); }'})
        got = systems.code_use(types.SimpleNamespace(java={"Lift.java": src}), "Lift")
        self.assertEqual((got["own_ff"], got["speed"]), (True, True))


if __name__ == "__main__":
    unittest.main()
