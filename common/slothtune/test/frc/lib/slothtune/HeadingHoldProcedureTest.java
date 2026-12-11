package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import org.junit.jupiter.api.Test;

/** Decision 305: the heading test on the fake drivetrain, and heading correction kept out of the straight line. */
class HeadingHoldProcedureTest {
  private static final double DT = 0.02;

  private static TestContext context(FakeDrivetrain io, double forward) {
    return new TestContext(io, TestArgs.empty(), TestEnvironment.FIELD, new int[] {0, 1, 2, 3}, 1.5, forward, 3,
        false, Sampler.create(64), true, () -> true, () -> null);
  }

  /** Runs a procedure to its end; returns the largest heading seen, degrees. */
  private static double run(Procedure p, FakeDrivetrain io, TestContext c) {
    assertNull(p.validate(c));
    double limit = p.timeoutS(c);
    p.start(c);
    double most = io.heading;
    boolean done = false;
    for (double t = 0; t < limit; t += DT) {
      if (p.execute(c, t)) {
        done = true;
        break;
      }
      io.step(DT);
      most = Math.max(most, io.heading);
    }
    p.end(c, !done);
    assertTrue(done, "the run never finished");
    return most;
  }

  @Test
  void theHeadingJumpsOutAndComesBackHome() {
    FakeDrivetrain io = new FakeDrivetrain();
    io.heading = 30;
    TestContext c = context(io, 6);
    double most = run(new HeadingHoldProcedure(), io, c);
    assertTrue(most > 30 + 9 && most < 30 + 13, "out: it should turn to the 10 deg jump, saw " + (most - 30));
    assertEquals(30, io.heading, 1.0, "back: it holds the start heading again");
    assertTrue(Math.hypot(io.x, io.y) < 0.4, "out and back ends near the start: " + io.x + ", " + io.y);
    assertEquals(10, c.meta().get("step_deg"), 1e-9);
    assertEquals(0.4, c.meta().get("heading_kP"), 1e-9);
  }

  @Test
  void headingCorrectionIsOffForTheRunAndBackAfter() {
    FakeDrivetrain io = new FakeDrivetrain();
    io.headingOn = true;
    run(new HeadingHoldProcedure(), io, context(io, 6));
    assertEquals(List.of(false, true), io.headingSwitches);
    assertTrue(io.headingOn);
  }

  @Test
  void theStraightLineRunsWithoutHeadingCorrection() {
    FakeDrivetrain io = new FakeDrivetrain();
    io.headingOn = true;
    io.headingDeadbandSet = 0.05;
    run(new StraightLineProcedure(), io, context(io, 6));
    assertEquals(List.of(false, true), io.headingSwitches);
    assertEquals(0.05, io.headingDeadbandSet, 1e-12, "its own deadband comes back with it");
  }

  @Test
  void aStraightLineWithHeadingCorrectionOffLeavesItAlone() {
    FakeDrivetrain io = new FakeDrivetrain();
    run(new StraightLineProcedure(), io, context(io, 6));
    assertTrue(io.headingSwitches.isEmpty());
  }

  @Test
  void noHeadingPidOrNoRoomIsRefused() {
    FakeDrivetrain io = new FakeDrivetrain();
    io.headingPidGains = null;
    assertNotNull(new HeadingHoldProcedure().validate(context(io, 6)));
    assertNotNull(new HeadingHoldProcedure().validate(context(new FakeDrivetrain(), 1.5)));
  }
}
