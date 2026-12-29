package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.math.util.Units;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Supplier;
import org.junit.jupiter.api.Test;

/** Decisions 266-267: every tuning test at three levels, gentle, normal (today's) and flat out. */
class DriveLevelTest {
  private static final double EPS = 1e-9;

  private static TestContext ctx(TestEnvironment env, double cap, double space, TestArgs args) {
    return new TestContext(new FakeDrivetrain(), args, env, new int[] {0, 1, 2, 3}, cap, space, space,
        false, Sampler.create(64), true, () -> true, () -> null);
  }

  private static TestArgs level(int l) {
    return TestArgs.empty().with("level", l);
  }

  /** Validates and starts it, and returns what it recorded for the laptop. */
  private static Map<String, Double> started(Procedure p, TestContext c) {
    assertNull(p.validate(c));
    p.start(c);
    return c.meta();
  }

  private static double[] series(Map<String, Double> meta, String prefix) {
    List<Double> out = new ArrayList<>();
    for (int i = 0; meta.containsKey(prefix + i); i++) {
      out.add(meta.get(prefix + i));
    }
    return out.stream().mapToDouble(Double::doubleValue).toArray();
  }

  private static double radius() {
    return SpinProcedure.maxRadius(new FakeDrivetrain());
  }

  // ---- No level, or level 1: exactly today's run. ----

  private record Case(Supplier<Procedure> make, TestEnvironment env, double cap, double space, TestArgs extra) {}

  @Test
  void noLevelIsTodaysRunExactly() {
    List<Case> cases = List.of(
        new Case(SteerStepProcedure::new, TestEnvironment.FIELD, 1.5, 6, TestArgs.empty()),
        new Case(DriveStepProcedure::new, TestEnvironment.FIELD, 1.5, 6, TestArgs.empty()),
        new Case(DriveStepProcedure::new, TestEnvironment.BLOCKS, 1.0, 6, TestArgs.empty()),
        new Case(SpinProcedure::new, TestEnvironment.FIELD, 1.5, 6, TestArgs.empty()),
        new Case(StraightLineProcedure::new, TestEnvironment.FIELD, 1.5, 6, TestArgs.empty()),
        new Case(ManeuverProcedure::new, TestEnvironment.FIELD, 1.5, 6, TestArgs.empty().with("index", 20)),
        new Case(DriveFeedforwardProcedure::new, TestEnvironment.FIELD, 3.0, 9, TestArgs.empty()),
        new Case(DriveFeedforwardProcedure::new, TestEnvironment.BLOCKS, 1.0, 6, TestArgs.empty()),
        new Case(SpinFeedforwardProcedure::new, TestEnvironment.FIELD, 3.0, 6, TestArgs.empty()));
    for (Case k : cases) {
      TestArgs none = TestArgs.empty();
      TestArgs one = level(DriveLevel.NORMAL);
      k.extra().asMap().forEach((key, v) -> {
        none.with(key, v);
        one.with(key, v);
      });
      Map<String, Double> a = started(k.make().get(), ctx(k.env(), k.cap(), k.space(), none));
      Map<String, Double> b = started(k.make().get(), ctx(k.env(), k.cap(), k.space(), one));
      String name = k.make().get().name() + " " + k.env();
      assertEquals(a, b, name + ": no level is normal");
      assertEquals(1, a.get("level"), EPS, name);
      assertFalse(a.containsKey("flat_out_mps"), name);
    }
    // And normal is what each test did before levels.
    Map<String, Double> m = started(new DriveStepProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, TestArgs.empty()));
    assertArrayEquals(new double[] {0.75, 1.5, 0, -0.75, -1.5, 0}, series(m, "speed"), EPS);
    m = started(new DriveStepProcedure(), ctx(TestEnvironment.BLOCKS, 1.0, 6, TestArgs.empty()));
    assertArrayEquals(new double[] {0.25, 0.5, 1.0, 0.5, 0, -0.5, 0}, series(m, "speed"), EPS);
    m = started(new SteerStepProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, TestArgs.empty()));
    assertArrayEquals(SteerStepProcedure.STANDARD, series(m, "target"), EPS);
    m = started(new SpinProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, TestArgs.empty()));
    assertEquals(1.5, m.get("omega"), EPS);
    m = started(new StraightLineProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, TestArgs.empty()));
    assertEquals(1.0, m.get("speed"), EPS);
    assertEquals(1.0, m.get("accel"), EPS);
    assertEquals(3.0, m.get("distance_m"), EPS);
    m = started(new ManeuverProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, TestArgs.empty().with("index", 20)));
    assertEquals(1.0, m.get("speed"), EPS);
    assertEquals(1.0, m.get("accel"), EPS);
    assertEquals(90, m.get("turn_dps"), EPS);
    m = started(new DriveFeedforwardProcedure(), ctx(TestEnvironment.FIELD, 3.0, 9, TestArgs.empty()));
    assertEquals(7.0, m.get("max_v"), EPS);
    assertEquals(4.0, m.get("step_v"), EPS);
    m = started(new SpinFeedforwardProcedure(), ctx(TestEnvironment.FIELD, 3.0, 6, TestArgs.empty()));
    assertEquals(4.0, m.get("max_v"), EPS);
    assertEquals(3.0, m.get("step_v"), EPS);
  }

  @Test
  void theLevelIsReadClamped() {
    assertEquals(1, DriveLevel.of(TestArgs.empty()));
    assertEquals(0, DriveLevel.of(level(-3)));
    assertEquals(2, DriveLevel.of(level(7)));
    assertEquals(2, DriveLevel.of(TestArgs.empty().with("level", 1.6)));
  }

  // ---- The run's cap. ----

  @Test
  void flatOutOnTheFloorRunsToTheTopSpeedUnderTheCeiling() {
    TestArgs flat = level(DriveLevel.FLAT_OUT);
    assertEquals(4.1, DriveLevel.cap("drive_step", flat, TestEnvironment.FIELD, 1.0, 4.1, 4.12), EPS);
    assertEquals(4.1, DriveLevel.cap("spin", flat, TestEnvironment.SIM, 1.0, 4.1, 4.12), EPS);
    assertEquals(3.5, DriveLevel.cap("straight", flat, TestEnvironment.FIELD, 1.0, 4.1, 3.5), EPS, "a slower robot");
    assertEquals(4.1, DriveLevel.cap("maneuver", flat, TestEnvironment.FIELD, 1.0, 4.1, Double.NaN), EPS,
        "no top speed known: the ceiling");
    assertEquals(1.0, DriveLevel.cap("drive_step", flat, TestEnvironment.BLOCKS, 1.0, 4.1, 4.12), EPS,
        "blocks keeps its own cap (decision 237)");
    assertEquals(1.0, DriveLevel.cap("drive_step", level(1), TestEnvironment.FIELD, 1.0, 4.1, 4.12), EPS);
    assertEquals(1.0, DriveLevel.cap("drive_step", TestArgs.empty(), TestEnvironment.FIELD, 1.0, 4.1, 4.12), EPS);
    assertEquals(1.0, DriveLevel.cap("slip", flat, TestEnvironment.FIELD, 1.0, 4.1, 4.12), EPS, "slip ignores it");
    assertEquals(1.0, DriveLevel.cap("drive_backlash", flat, TestEnvironment.FIELD, 1.0, 4.1, 4.12), EPS);
  }

  // ---- steer_step ----

  @Test
  void steerLevelsPickThePattern() {
    Map<String, Double> m = started(new SteerStepProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, level(0)));
    assertArrayEquals(SteerStepProcedure.SMALL, series(m, "target"), EPS);
    assertEquals(0, m.get("level"), EPS);
    m = started(new SteerStepProcedure(), ctx(TestEnvironment.BLOCKS, 1.5, 6, level(2)));
    assertArrayEquals(SteerStepProcedure.LARGE, series(m, "target"), EPS);
    m = started(new SteerStepProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, level(2).with("pattern", 0)));
    assertArrayEquals(SteerStepProcedure.STANDARD, series(m, "target"), EPS, "a pattern sent wins");
    m = started(new SteerStepProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, level(0).with("s0", 7)));
    assertArrayEquals(new double[] {7}, series(m, "target"), EPS, "custom steps win");
  }

  // ---- drive_step ----

  @Test
  void driveGentleIsSmallAndScalesUnderAHalfMeterCap() {
    Map<String, Double> m = started(new DriveStepProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, level(0)));
    assertArrayEquals(DriveStepProcedure.GENTLE_MOVES, series(m, "speed"), EPS);
    assertArrayEquals(new double[] {0.25, 0.5, 0, -0.25, -0.5, 0}, DriveStepProcedure.GENTLE_MOVES, EPS);
    m = started(new DriveStepProcedure(), ctx(TestEnvironment.BLOCKS, 1.0, 6, level(0)));
    assertArrayEquals(new double[] {0.1, 0.25, 0.5, 0.25, 0, -0.25, 0}, series(m, "speed"), EPS);
    m = started(new DriveStepProcedure(), ctx(TestEnvironment.SIM, 0.4, 8, level(0)));
    assertArrayEquals(new double[] {0.2, 0.4, 0, -0.2, -0.4, 0}, series(m, "speed"), EPS);
    assertFalse(m.containsKey("flat_out_mps"));
  }

  @Test
  void driveFlatOutOnBlocksRunsAtTheCap() {
    Map<String, Double> m = started(new DriveStepProcedure(), ctx(TestEnvironment.BLOCKS, 4.1, 1.0, level(2)));
    assertArrayEquals(new double[] {4.1, 0, -4.1, 0}, series(m, "speed"), EPS);
    assertEquals(4.1, m.get("flat_out_mps"), EPS);
    assertEquals(0, m.get("flat_out_space_limited"), EPS);
    assertEquals(2, m.get("level"), EPS);
  }

  @Test
  void driveFlatOutOnTheFloorIsTheFastestThatFits() {
    DriveStepProcedure p = new DriveStepProcedure();
    TestContext c = ctx(TestEnvironment.FIELD, 4.1, 6.0, level(2));
    Map<String, Double> m = started(p, c);
    double[] s = series(m, "speed");
    double v = s[0];
    assertArrayEquals(new double[] {v, 0, -v, 0}, s, EPS);
    assertTrue(v > 3.0 && v < 4.1, "space-limited below the cap: " + v);
    // The same excursion model as the geofence, 5% inside the declared floor.
    assertEquals(0.95 * 6.0, p.excursionM(s, 0.8), 1e-6);
    assertEquals(v, m.get("flat_out_mps"), EPS);
    assertEquals(1, m.get("flat_out_space_limited"), EPS);
    assertTrue(p.spaceBudgetM(c) <= 6.0);
    // A shorter hold leaves room for more speed.
    assertTrue(DriveStepProcedure.fittingMps(6.0, 0.3) > v);
    // Room enough: the cap.
    m = started(new DriveStepProcedure(), ctx(TestEnvironment.FIELD, 4.1, 30, level(2)));
    assertArrayEquals(new double[] {4.1, 0, -4.1, 0}, series(m, "speed"), EPS);
    assertEquals(0, m.get("flat_out_space_limited"), EPS);
    m = started(new DriveStepProcedure(), ctx(TestEnvironment.SIM, 4.1, 30, level(2)));
    assertEquals(4.1, m.get("flat_out_mps"), EPS);
    // Custom speeds still win.
    m = started(new DriveStepProcedure(), ctx(TestEnvironment.FIELD, 4.1, 6, level(2).with("s0", 0.5)));
    assertArrayEquals(new double[] {0.5}, series(m, "speed"), EPS);
    assertFalse(m.containsKey("flat_out_mps"));
  }

  @Test
  void driveFlatOutRefusesWhenTheFloorHoldsItUnderOneMeterPerSecond() {
    DriveStepProcedure p = new DriveStepProcedure();
    String why = p.validate(ctx(TestEnvironment.FIELD, 4.1, 1.25, level(2)));
    assertNotNull(why);
    double needed = p.excursionM(new double[] {4.1, 0, -4.1, 0}, 0.8) / 0.95;
    assertTrue(why.startsWith(String.format("Flat out needs %.0f in of clear floor to reach the 13.5 ft/s cap"
        + " and you declared 49 in.", Units.metersToInches(needed))), why);
    assertNull(p.validate(ctx(TestEnvironment.FIELD, 4.1, 1.3, level(2))), "1.0 m/s fits in 1.3 m");
    assertNull(p.validate(ctx(TestEnvironment.BLOCKS, 4.1, 0, level(2))), "blocks needs no floor");
  }

  // ---- spin ----

  @Test
  void spinLevels() {
    Map<String, Double> m = started(new SpinProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, level(0)));
    assertEquals(0.5, m.get("omega"), EPS);
    m = started(new SpinProcedure(), ctx(TestEnvironment.FIELD, 4.1, 6, level(2)));
    assertEquals(4.1 / radius(), m.get("omega"), EPS, "the cap's rate, past the 6 rad/s argument clamp");
    assertTrue(m.get("omega") > 6.0);
    m = started(new SpinProcedure(), ctx(TestEnvironment.FIELD, 8.0, 6, level(2)));
    assertEquals(12.0, m.get("omega"), EPS, "never above 12 rad/s");
    m = started(new SpinProcedure(), ctx(TestEnvironment.FIELD, 4.1, 6, level(2).with("omega", 2.0)));
    assertEquals(2.0, m.get("omega"), EPS, "an omega sent wins");
  }

  // ---- straight ----

  @Test
  void straightLevels() {
    Map<String, Double> m = started(new StraightLineProcedure(), ctx(TestEnvironment.FIELD, 1.5, 6, level(0)));
    assertEquals(0.5, m.get("speed"), EPS);
    assertEquals(1.0, m.get("accel"), EPS);
    assertFalse(m.containsKey("flat_out_mps"));

    m = started(new StraightLineProcedure(), ctx(TestEnvironment.FIELD, 4.1, 6, level(2)));
    double d = m.get("distance_m");
    double v = m.get("speed");
    double a = m.get("accel");
    assertEquals(3.0, a, EPS);
    assertEquals(0.75 * 6, d, EPS, "flat out uses the whole room");
    assertTrue(v < 4.1, "the room holds it under the cap: " + v);
    // Speeds up, cruises briefly, and stops inside the room.
    assertEquals(d, v * v / a + StraightLineProcedure.FLAT_OUT_CRUISE_S * v, 1e-9);
    double total = StraightLineProcedure.profileSeconds(d, v, a);
    assertEquals(v, StraightLineProcedure.profileSpeed(total / 2, d, v, a), 1e-9, "it reaches its peak");
    assertEquals(v, m.get("flat_out_mps"), EPS);
    assertEquals(1, m.get("flat_out_space_limited"), EPS);

    m = started(new StraightLineProcedure(), ctx(TestEnvironment.FIELD, 4.1, 20, level(2)));
    assertEquals(4.1, m.get("speed"), EPS);
    assertEquals(0, m.get("flat_out_space_limited"), EPS);

    m = started(new StraightLineProcedure(), ctx(TestEnvironment.FIELD, 4.1, 6, level(2).with("speed", 1.2)));
    assertEquals(1.2, m.get("speed"), EPS, "a speed sent wins");
    assertFalse(m.containsKey("flat_out_mps"));
  }

  // ---- maneuver ----

  @Test
  void maneuverLevels() {
    Map<String, Double> m = started(new ManeuverProcedure(),
        ctx(TestEnvironment.FIELD, 1.5, 6, level(0).with("index", 20)));
    assertEquals(0.5, m.get("speed"), EPS);
    assertEquals(0.5, m.get("accel"), EPS);
    assertEquals(Math.toDegrees(0.5 / radius()), m.get("turn_dps"), EPS);
    m = started(new ManeuverProcedure(), ctx(TestEnvironment.FIELD, 4.1, 6, level(2).with("index", 20)));
    assertEquals(4.1, m.get("speed"), EPS);
    assertEquals(3.0, m.get("accel"), EPS);
    assertEquals(Math.min(360, Math.toDegrees(4.1 / radius())), m.get("turn_dps"), EPS);
    m = started(new ManeuverProcedure(), ctx(TestEnvironment.FIELD, 2.0, 6, level(2).with("index", 20)));
    assertEquals(Math.toDegrees(2.0 / radius()), m.get("turn_dps"), EPS, "the wheels' limit");
    assertEquals(2, m.get("level"), EPS);
  }

  // ---- feedforward ----

  @Test
  void feedforwardLevels() {
    Map<String, Double> m = started(new DriveFeedforwardProcedure(), ctx(TestEnvironment.BLOCKS, 1.0, 6, level(2)));
    assertEquals(10.0, m.get("max_v"), EPS);
    assertEquals(8.0, m.get("step_v"), EPS);
    m = started(new DriveFeedforwardProcedure(), ctx(TestEnvironment.FIELD, 3.0, 9, level(2)));
    double capVolts = 3.0 * m.get("kv_nominal");
    assertEquals(capVolts, m.get("max_v"), EPS, "still held to the cap on the floor");
    assertEquals(Math.min(8.0, 0.9 * capVolts), m.get("step_v"), EPS);
    m = started(new DriveFeedforwardProcedure(), ctx(TestEnvironment.BLOCKS, 1.0, 6, level(2).with("max_v", 5)));
    assertEquals(5.0, m.get("max_v"), EPS, "a max_v sent wins");
    assertEquals(5.0, m.get("step_v"), EPS, "and the step stays at or under it");

    // Decision 636: the simulated field has walls, so its ramp gets to the same volts in less floor.
    m = started(new DriveFeedforwardProcedure(), ctx(TestEnvironment.SIM, 4.1, 6, level(2)));
    double volts = m.get("max_v");
    double kv = m.get("kv_nominal");
    assertEquals(Math.min(10.0, 4.1 * kv), volts, EPS);
    assertTrue(volts * volts / (2 * kv * m.get("ramp_vps")) <= 12.0 + EPS, "it fits the field");
    assertEquals(1.0, DriveFeedforwardProcedure.simRampVps(1.0, 6.0, 2.1), EPS, "a short one is left alone");
    assertEquals(100.0 / (2 * 2.1 * 12.0), DriveFeedforwardProcedure.simRampVps(1.0, 10.0, 2.1), EPS);

    m = started(new SpinFeedforwardProcedure(), ctx(TestEnvironment.FIELD, 4.1, 6, level(2)));
    assertEquals(6.0, m.get("max_v"), EPS);
    assertEquals(5.0, m.get("step_v"), EPS);
    m = started(new SpinFeedforwardProcedure(), ctx(TestEnvironment.FIELD, 1.0, 6, level(2)));
    double spinCap = 1.0 * m.get("kv_nominal");
    assertEquals(spinCap, m.get("max_v"), EPS, "still held to the cap");
    assertEquals(0.9 * spinCap, m.get("step_v"), EPS);
  }
}
