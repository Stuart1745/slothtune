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


class SavedSettings(unittest.TestCase):
    """Decision 557: a SPARK's settings are saved as the code starts, and not while it runs."""
    KEEP = "ResetMode.kResetSafeParameters, PersistMode.kPersistParameters"
    DROP = "ResetMode.kResetSafeParameters, SparkBase.PersistMode.kNoPersistParameters"

    def rows(self, setup, more=""):
        src = ("class Lift { private final SparkMax motor = new SparkMax(9, MotorType.kBrushless); private final SparkFlex roller = "
               "new SparkFlex(10, MotorType.kBrushless); Lift() { " + setup + " } " + more + " }")
        return loopcode.unsaved_sparks(types.SimpleNamespace(java={"Lift.java": src}))

    def test_one_set_up_without_saving_is_named(self):
        f = self.rows(f"motor.configure(config, {self.DROP}); roller.configure(config.inverted(true), {self.KEEP});")
        self.assertEqual([(x["id"], x["level"]) for x in f], [("spark_not_saved", "warn")])
        self.assertEqual(f[0]["title"], "Lift.java: motor loses its settings if the SPARK restarts")
        f = self.rows(f"motor.configure(config, {self.DROP}); roller.configureAsync(config, {self.DROP});")
        self.assertEqual(f[0]["title"], "Lift.java: motor, roller lose their settings if a SPARK restarts")

    def test_saved_at_the_start_and_changed_later_is_right(self):
        coast = f"void coast() {{ motor.configure(coast, {self.DROP}); }}"
        self.assertEqual(self.rows(f"motor.configure(config, {self.KEEP}); roller.configure(config, {self.KEEP});", coast), [])

    def test_what_it_cant_read_plainly_says_nothing(self):
        every = f"for (SparkBase s : all) {{ s.configure(config, {self.KEEP}); }}"
        self.assertEqual(self.rows(every, f"void coast() {{ motor.configure(coast, {self.DROP}); }}"), [])
        self.assertEqual(self.rows("motor.configure(config, reset, persist); // kNoPersistParameters"), [])
        self.assertEqual(self.rows(f"other.configure(config, {self.DROP});"), [], "a SPARK made in another file")

    def test_saving_every_loop_is_named(self):
        keep = f"motor.configure(config, {self.KEEP});"
        for method in ("periodic", "teleopPeriodic", "execute"):
            f = self.rows("", f"public void {method}() {{ if (a) {{ b(); }} {keep} }}")
            self.assertEqual([x["id"] for x in f], ["spark_saved_running"], method)
            self.assertIn(f"in {method}()", f[0]["title"])
        self.assertEqual(self.rows("", f"void periodic() {{ if (a) {{ b(); }} }} void setUp() {{ {keep} }}"), [])

    def test_the_robots_and_examples_save_theirs(self):
        for robot in ("Peashooter", "Black team", "Examples"):
            p = yagslcfg.Project(os.path.join(REPO, robot))
            self.assertTrue(any("kPersistParameters" in s for s in p.java.values()) or robot == "Peashooter", robot)
            self.assertEqual([f["title"] for f in loopcode.unsaved_sparks(p)], [], robot)


class NoLimit(unittest.TestCase):
    """Decision 558: a SPARK the code gives no current limit."""

    def rows(self, setup, more="", name="Wrist.java"):
        src = ("class Wrist { private final SparkMax wrist = new SparkMax(30, MotorType.kBrushless); Wrist() { "
               "SparkMaxConfig c = new SparkMaxConfig(); " + setup + " } " + more + " }")
        return [f["id"] for f in loopcode.findings(types.SimpleNamespace(java={name: src}))]

    def test_one_without_a_limit_is_named(self):
        self.assertEqual(self.rows("c.idleMode(IdleMode.kBrake).inverted(true); wrist.configure(c, reset, persist);"), ["spark_no_limit"])
        self.assertEqual(self.rows("wrist.configure(new SparkMaxConfig().inverted(true), reset, persist);"), ["spark_no_limit"])
        self.assertEqual(self.rows("// c.smartCurrentLimit(20);\n wrist.configure(c, reset, persist);"), ["spark_no_limit"])

    def test_one_with_a_limit_is_not(self):
        for setup in ("c.smartCurrentLimit(20); wrist.configure(c, r, p);", "c.idleMode(IdleMode.kBrake)\n.smartCurrentLimit(40, 20); wrist.configure(c, r, p);",
                      "wrist.configure(new SparkMaxConfig().smartCurrentLimit(AMPS), r, p);"):
            self.assertEqual(self.rows(setup), [], setup)
        # Set up once with its limit, then changed without one: the limit stays.
        self.assertEqual(self.rows("c.smartCurrentLimit(20); wrist.configure(c, r, p);",
                                   "void coast() { SparkMaxConfig d = new SparkMaxConfig(); wrist.configure(d, r, p); }"), [])

    def test_what_the_file_alone_cant_say_gets_no_row(self):
        for setup in ("wrist.configure(Configs.WRIST, r, p);", "wrist.configure(wheel(true), r, p);", "c.apply(base); wrist.configure(c, r, p);",
                      "limits(c); wrist.configure(c, r, p);", "", "wrist.configure(new SparkMaxConfig().apply(base), r, p);"):
            self.assertEqual(self.rows(setup), [], setup)

    def test_the_motor_guard_holds_one_it_watches(self):
        self.assertEqual(self.rows("wrist.configure(c, r, p);", 'void w(Watcher w) { w.watch("Wrist", wrist, MotorKind.NEO_550); }'), [])


class PortsTwice(unittest.TestCase):
    """Decision 560: a port the code opens twice stops the robot code as it starts."""

    def rows(self, year=2026, **files):
        java = {f"{n}.java": f"class {n} {{ {body} }}" for n, body in files.items()}
        return [(f["id"], f["title"]) for f in loopcode.ports_twice(types.SimpleNamespace(java=java, yagsl_year=year))]

    def test_two_sensors_on_one_port(self):
        self.assertEqual(self.rows(Arm="DutyCycleEncoder e = new DutyCycleEncoder(3);", Feeder="DigitalInput b = new DigitalInput(BEAM); int BEAM = 3;"),
                         [("port_twice", "DIO port 3 is opened twice: DutyCycleEncoder in Arm.java, DigitalInput in Feeder.java")])
        self.assertEqual(len(self.rows(Lift="Encoder e = new Encoder(4, 5); DigitalInput b = new DigitalInput(5);")), 1)

    def test_a_constant_from_another_file(self):
        both = {"Constants": "static final int BEAM = 2; static final int DOOR = 2;", "Feeder": "x = new DigitalInput(Constants.BEAM);"}
        self.assertEqual(self.rows(**both), [])
        self.assertEqual(len(self.rows(Door="y = new DigitalInput(Constants.DOOR);", **both)), 1)

    def test_other_kinds_of_port_and_comments_are_apart(self):
        self.assertEqual(self.rows(A="a = new DigitalInput(0); b = new AnalogInput(0); c = new PWMSparkMax(0); // d = new DigitalInput(0);"), [])

    def test_on_systemcore_every_kind_shares_six_ports(self):
        got = self.rows(2027, A="a = new DigitalInput(0); b = new AnalogInput(0);", B="c = new DigitalInput(7);")
        self.assertEqual([i for i, _ in got], ["port_twice", "port_missing"])
        self.assertEqual(got[0][1], "Smart I/O port 0 is opened twice: DigitalInput in A.java, AnalogInput in A.java")

    def test_the_robots_and_examples_have_none(self):
        for robot in ("Peashooter", "Black team", "Examples"):
            self.assertEqual(loopcode.ports_twice(yagslcfg.Project(os.path.join(REPO, robot))), [], robot)


class Waits(unittest.TestCase):
    """Decision 559: code that stops the loop."""

    def rows(self, src, name="Shoot.java"):
        return loopcode.findings(types.SimpleNamespace(java={name: src}))

    def test_a_wait_is_named(self):
        for call in ("Thread.sleep(500)", "Timer.delay(0.5)"):
            f = self.rows("class Shoot { void initialize() { spin(); " + call + "; feed(); } }")
            self.assertEqual([x["id"] for x in f], ["code_waits"], call)
            self.assertEqual(f[0]["title"], f"Shoot.java stops the whole robot with {call.split('(')[0]}")

    def test_one_on_a_thread_of_its_own_is_not(self):
        self.assertEqual(self.rows("class Gyro { Gyro() { new Thread(() -> { Thread.sleep(1000); zero(); }).start(); } }"), [])
        self.assertEqual(self.rows("class A { /* Thread.sleep(5) */ void a() { say(\"Timer.delay(2)\".length()); } }".replace('"Timer.delay(2)"', "text")), [])

    def test_the_robots_and_examples_have_none_of_these(self):
        for robot in ("Peashooter", "Black team", "Examples"):
            p = yagslcfg.Project(os.path.join(REPO, robot))
            self.assertEqual([f["title"] for f in loopcode.unlimited_sparks(p) + loopcode.waits(p)], [], robot)


class Sensors(unittest.TestCase):
    def rows(self, body, name="Feeder.java"):
        src = "class Feeder { private final DigitalInput beam = new DigitalInput(0); " + body + " }"
        return loopcode.findings(types.SimpleNamespace(java={name: src}))

    def test_a_sensor_nobody_registers_is_said_with_its_line(self):
        f = self.rows("boolean has() { return !beam.get(); }")
        self.assertEqual([x["id"] for x in f], ["sensor_unseen"])
        self.assertIn('tune.watchSensor("beam", beam::get);', f[0]["fix"]["instruction"])
        self.assertEqual(f[0]["level"], "info")

    def test_a_registered_one_is_not(self):
        self.assertEqual(self.rows('void t() { tune.watchSensor("Feeder beam", beam::get); }'), [])
        self.assertEqual(self.rows('void t() { tune.watchSensor("Feeder beam", () -> !beam.get()); }'), [])
        self.assertEqual([x["id"] for x in self.rows('void t() { // tune.watchSensor("x", beam::get);\n }')], ["sensor_unseen"])

    def test_one_a_mechanism_reads_by_shows_on_the_systems_tab(self):
        src = 'class Arm { Arm() { enc = new DutyCycleEncoder(3); tune.system("Arm", K).position(enc::get).goal(d -> at = d); } }'
        self.assertEqual(loopcode.findings(types.SimpleNamespace(java={"Arm.java": src})), [])

    def test_the_robots_and_examples_have_none(self):
        for robot in ("Peashooter", "Black team", "Examples"):
            p = yagslcfg.Project(os.path.join(REPO, robot))
            self.assertEqual([f["title"] for f in loopcode.unseen_sensors(p)], [], robot)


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
