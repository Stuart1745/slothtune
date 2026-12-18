package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Decision 342: the full-acceleration sag test, drive_step flat out with sag=1 (and reverse=1). */
class SagTestTest {
  private static final double EPS = 1e-9;

  private static TestContext ctx(TestEnvironment env, double cap, double space, TestArgs args) {
    return new TestContext(new FakeDrivetrain(), args, env, new int[] {0, 1, 2, 3}, cap, space, space,
        false, Sampler.create(64), true, () -> true, () -> null);
  }

  private static TestArgs sag(boolean reverse) {
    TestArgs a = TestArgs.empty().with("level", DriveLevel.FLAT_OUT).with("sag", 1);
    return reverse ? a.with("reverse", 1) : a;
  }

  private static double[] speeds(Map<String, Double> meta) {
    List<Double> out = new ArrayList<>();
    for (int i = 0; meta.containsKey("speed" + i); i++) {
      out.add(meta.get("speed" + i));
    }
    return out.stream().mapToDouble(Double::doubleValue).toArray();
  }

  @Test
  void fourStartsFromAStopTwoEachWay() {
    DriveStepProcedure p = new DriveStepProcedure();
    TestContext c = ctx(TestEnvironment.FIELD, 3.0, 30, sag(false));
    assertNull(p.validate(c));
    p.start(c);
    Map<String, Double> m = c.meta();
    assertArrayEquals(new double[] {3, 0, -3, 0, 3, 0, -3, 0}, speeds(m), EPS);
    assertEquals(1, m.get("sag"), EPS);
    assertEquals(0, m.get("reverse"), EPS);
    assertEquals(3.0, m.get("flat_out_mps"), EPS);
  }

  @Test
  void theReversalComesAfterTheStartsAndGoesNoFurther() {
    double[] s = DriveStepProcedure.sagProfile(2.0, true);
    assertArrayEquals(new double[] {2, 0, -2, 0, 2, 0, -2, 0, 2, -2, 0}, s, EPS);
    DriveStepProcedure p = new DriveStepProcedure();
    // The furthest point is one leg out, as flat out's {v, 0, -v, 0}: the same floor.
    assertEquals(p.excursionM(new double[] {2, 0, -2, 0}, 0.8), p.excursionM(s, 0.8), EPS);
    TestContext c = ctx(TestEnvironment.FIELD, 3.0, 30, sag(true));
    assertNull(p.validate(c));
    p.start(c);
    assertEquals(1, c.meta().get("reverse"), EPS);
    assertEquals(11, speeds(c.meta()).length);
  }

  @Test
  void itIsSizedToTheFloorLikeFlatOut() {
    DriveStepProcedure p = new DriveStepProcedure();
    TestContext c = ctx(TestEnvironment.FIELD, 4.1, 6.0, sag(true));
    assertNull(p.validate(c));
    p.start(c);
    double v = c.meta().get("flat_out_mps");
    assertTrue(v > 3.0 && v < 4.1, "space-limited: " + v);
    assertEquals(0.95 * 6.0, p.excursionM(speeds(c.meta()), 0.8), 1e-6);
    // Too little floor: refused, as flat out is.
    assertNotNull(new DriveStepProcedure().validate(ctx(TestEnvironment.FIELD, 4.1, 1.25, sag(false))));
  }

  @Test
  void itRefusesBlocksAndAnythingButFlatOut() {
    DriveStepProcedure p = new DriveStepProcedure();
    String why = p.validate(ctx(TestEnvironment.BLOCKS, 3.0, 0, sag(false)));
    assertNotNull(why);
    assertTrue(why.contains("on the floor"), why);
    assertNotNull(p.validate(ctx(TestEnvironment.FIELD, 3.0, 30, TestArgs.empty().with("sag", 1))));
    assertNotNull(p.validate(ctx(TestEnvironment.FIELD, 3.0, 30, sag(false).with("s0", 0.5))));
  }

  @Test
  void withoutSagFlatOutIsUnchanged() {
    DriveStepProcedure p = new DriveStepProcedure();
    TestContext c = ctx(TestEnvironment.FIELD, 3.0, 30, TestArgs.empty().with("level", DriveLevel.FLAT_OUT));
    assertNull(p.validate(c));
    p.start(c);
    assertArrayEquals(new double[] {3, 0, -3, 0}, speeds(c.meta()), EPS);
    assertFalse(c.meta().containsKey("sag"));
  }
}
