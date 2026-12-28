package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import frc.lib.slothtune.BrownoutGuard.Role;
import frc.lib.slothtune.MotorGuard.Motor;
import java.util.List;
import java.util.Random;
import org.junit.jupiter.api.Test;

/** Decision 341: the brownout guard's battery fit, its trims, and how it sits with the motor guard. */
class BrownoutGuardTest {
  private final MotorGuard guard = new MotorGuard();
  private final FakeMotorChannel driveC = new FakeMotorChannel(80);
  private final FakeMotorChannel steerC = new FakeMotorChannel(20);
  private final FakeMotorChannel shooterC = new FakeMotorChannel(60);
  private final FakeMotorChannel climbC = new FakeMotorChannel(60);
  private final Motor drive = guard.register("FL drive", driveC, MotorKind.NEO_2_0, false, false);
  private final Motor steer = guard.register("FL steer", steerC, MotorKind.NEO_550, false, true);
  private final Motor shooter = guard.register("Shooter", shooterC, MotorKind.NEO_2_0, false, true);
  private final Motor climber = guard.register("Climber", climbC, MotorKind.NEO_V1_1, false, true);
  private double t;

  private BrownoutGuard make(boolean enabled) {
    BrownoutGuard.Settings s = new BrownoutGuard.Settings();
    s.enabled = enabled;
    s.never.add("Climber");
    BrownoutGuard g = new BrownoutGuard(s, true);
    g.bind(guard, guard.motors(), m -> m.name.endsWith(" drive") ? Role.DRIVE
        : m.name.endsWith(" steer") ? Role.STEER : Role.MECHANISM);
    return g;
  }

  /** Steady volts and amps for a while, through both guards, as the robot loop runs them. */
  private void run(BrownoutGuard g, double seconds, double volts, double amps) {
    long n = Math.round(seconds / 0.02);
    for (long i = 0; i < n; i++) {
      t += 0.02;
      g.update(t, volts, amps);
      guard.update(t);
    }
  }

  // ------------------------------------------------------------------ the battery fit

  @Test
  void itFitsTheBatteryFromVaryingCurrent() {
    BrownoutGuard.Battery b = new BrownoutGuard.Battery();
    Random r = new Random(1);
    for (int k = 0; k < 250; k++) {
      double i = 100 + 90 * Math.sin(k * 0.21) + 10 * r.nextGaussian();
      double v = 12.6 - 0.018 * i + 0.03 * r.nextGaussian();
      b.update(v, i, 0.02);
    }
    assertTrue(b.fitted);
    assertEquals(0.018, b.ohms, 0.002, "ohms " + b.ohms);
    assertEquals(12.6, b.restV, 0.1, "rest " + b.restV);
    assertEquals(12.6 - 0.018 * 150, b.voltsAt(150), 0.15);
  }

  @Test
  void steadyCurrentKeepsTheDefaultResistance() {
    BrownoutGuard.Battery b = new BrownoutGuard.Battery();
    for (int k = 0; k < 250; k++) {
      b.update(11.0, 60, 0.02);
    }
    assertFalse(b.fitted, "a slope needs the current to vary");
    assertEquals(BrownoutGuard.Battery.DEFAULT_OHMS, b.ohms, 1e-12);
    assertEquals(11.0 + 60 * BrownoutGuard.Battery.DEFAULT_OHMS, b.restV, 1e-6);
  }

  @Test
  void anImpossibleSlopeAndBadReadingsAreIgnored() {
    BrownoutGuard.Battery b = new BrownoutGuard.Battery();
    for (int k = 0; k < 250; k++) {
      double i = 100 + 90 * Math.sin(k * 0.21);
      b.update(12.6 - 0.3 * i, i, 0.02);   // 0.3 ohm: no battery and wiring is that bad
      b.update(Double.NaN, i, 0.02);
      b.update(0, i, 0.02);
    }
    assertFalse(b.fitted);
    assertEquals(BrownoutGuard.Battery.DEFAULT_OHMS, b.ohms, 1e-12);
  }

  @Test
  void aRisingCurrentPredictsTheSagBeforeItComes() {
    BrownoutGuard g = make(false);
    run(g, 1, 12.0, 20);
    double v = 12.0;
    for (int k = 0; k < 5; k++) {   // 40 A more every loop
      t += 0.02;
      double i = 20 + 40 * (k + 1);
      v = 12.5 - BrownoutGuard.Battery.DEFAULT_OHMS * i;
      g.update(t, v, i);
    }
    double predicted = g.state()[1];
    assertTrue(predicted < v - 0.3, "predicted " + predicted + " measured " + v);
  }

  // ------------------------------------------------------------------ trims

  @Test
  void aGuardThatFailedLeavesNoCapOn() {
    // Decision 591: it can't take a cap off again on its own, and the cap would hold for the whole match.
    BrownoutGuard g = make(true);
    run(g, 0.2, 6.9, 0);
    assertEquals(30, shooter.brownoutCapA() + drive.brownoutCapA());
    g.letGo();
    assertEquals(0, shooter.brownoutCapA() + drive.brownoutCapA());
  }

  @Test
  void mechanismsGoFirstThenTheDriveAndSteeringNever() {
    BrownoutGuard g = make(true);
    run(g, 0.2, 7.9, 0);     // 20% into the band: the first half is the mechanisms'
    assertTrue(shooter.brownoutCapA() > 0 && shooter.brownoutCapA() < 60, "shooter " + shooter.brownoutCapA());
    assertEquals(0, drive.brownoutCapA());
    run(g, 0.2, 7.6, 0);     // 80%: mechanisms at their floor, the drive on its way down
    assertEquals(10, shooter.brownoutCapA());
    assertTrue(drive.brownoutCapA() > 20 && drive.brownoutCapA() < 80, "drive " + drive.brownoutCapA());
    run(g, 0.2, 6.9, 0);     // past the floor: both at their least, never below
    assertEquals(10, shooter.brownoutCapA());
    assertEquals(20, drive.brownoutCapA());
    assertEquals(0, steer.brownoutCapA(), "a module that can't aim is worse");
    assertEquals(0, climber.brownoutCapA(), "listed under never");
    // And the controllers got them through the motor guard.
    assertEquals(20, driveC.limit);
    assertEquals(10, shooterC.limit);
    assertEquals(20, steerC.limit);
    assertEquals(60, climbC.limit);
    assertEquals(20, g.driveCapA());
    assertTrue(g.now().startsWith("trimming the mechanisms to 10 A and the drive to 20 A"), g.now());
  }

  @Test
  void trimsComeInStepsAndNeverRaiseALimit() {
    BrownoutGuard g = make(true);
    for (double v = 8.0; v >= 7.0; v -= 0.01) {
      run(g, 0.02, v, 0);
      for (Motor m : List.of(drive, shooter)) {
        int cap = m.brownoutCapA();
        assertTrue(cap == 0 || (cap <= m.baseLimitA() && cap % 5 == 0), m.name + " " + cap);
      }
    }
    // A cap above the motor's own limit does nothing.
    shooter.brownoutCapA = 70;
    t += 0.02;
    guard.update(t);
    assertTrue(shooterC.limit <= 60);
  }

  @Test
  void aTrimIsHeldInsideTheHysteresisAndLetGoGradually() {
    BrownoutGuard g = make(true);
    run(g, 0.2, 7.4, 0);
    assertEquals(20, drive.brownoutCapA());
    run(g, 1.0, 8.1, 0);     // above the band, but not by 0.3 V: held
    assertEquals(20, drive.brownoutCapA());
    run(g, 0.4, 8.5, 0);     // recovered: let go a little at a time
    int part = drive.brownoutCapA();
    assertTrue(part > 20, "lets go " + part);
    assertTrue(g.driveCapA() == 0 || part < 80, "not at once");
    run(g, 2.0, 8.5, 0);
    assertEquals(0, drive.brownoutCapA());
    assertEquals(0, shooter.brownoutCapA());
    run(g, 1.0, 12.0, 0);    // the motor guard sends the full limit back
    assertEquals(80, driveC.limit);
    assertEquals(60, shooterC.limit);
  }

  @Test
  void offItOnlySaysWhatItWouldHaveDone() {
    BrownoutGuard g = make(false);
    assertFalse(g.acting());
    assertEquals("shadow", g.mode());
    run(g, 0.3, 7.0, 0);
    assertEquals(20, g.driveCapA(), "it works it out");
    assertEquals(0, drive.brownoutCapA(), "but changes nothing");
    assertEquals(0, driveC.sends + shooterC.sends);
    assertTrue(g.now().startsWith("would trim"), g.now());
    run(g, 3.0, 12.0, 0);
    assertEquals(1, g.episodes());
    assertTrue(g.last().contains("would have trimmed the mechanisms to 10 A and the drive to 20 A"), g.last());
    assertTrue(guard.events().get(guard.events().size() - 1).contains("would have trimmed"), "on Recent changes");
  }

  @Test
  void enabledButNotAllowedStaysInShadow() {
    BrownoutGuard.Settings s = new BrownoutGuard.Settings();
    s.enabled = true;
    BrownoutGuard g = new BrownoutGuard(s, false);   // simulation
    g.bind(guard, guard.motors(), m -> Role.DRIVE);
    run(g, 0.3, 7.0, 0);
    assertFalse(g.acting());
    assertEquals(0, drive.brownoutCapA());
  }

  @Test
  void anEpisodeIsSaidOnceWhenItEnds() {
    BrownoutGuard g = make(true);
    run(g, 2, 12.0, 10);
    run(g, 0.3, 7.6, 10);
    long before = guard.eventCount();
    run(g, 0.2, 12.0, 10);   // recovering, not yet quiet for long enough
    assertEquals(before, guard.eventCount());
    run(g, 3, 12.0, 10);
    assertEquals(before + 1, guard.eventCount());
    assertTrue(g.last().startsWith("Brownout guard trimmed the mechanisms to 10 A and the drive to"), g.last());
    assertTrue(g.last().contains("battery down to 7.6 V"), g.last());
  }

  @Test
  void noReadingLetsTrimsGo() {
    BrownoutGuard g = make(true);
    run(g, 0.2, 7.0, 0);
    assertEquals(20, drive.brownoutCapA());
    run(g, 3, Double.NaN, Double.NaN);
    assertEquals(0, drive.brownoutCapA());
  }

  // ------------------------------------------------------------------ with the motor guard

  @Test
  void theLowerOfTheTwoLimitsWins() {
    BrownoutGuard g = make(true);
    driveC.tempC = 85;       // past the NEO 2.0's derate line: the guard halves it to 40 A
    run(g, 0.2, 12.0, 0);
    assertEquals(MotorGuard.Stage.DERATE, drive.stage());
    assertEquals(40, driveC.limit);
    run(g, 0.2, 7.7, 0);     // a shallow drive trim, above 40 A: the derate stands
    assertTrue(drive.brownoutCapA() > 40, "cap " + drive.brownoutCapA());
    assertEquals(40, driveC.limit);
    run(g, 0.2, 7.0, 0);     // a deep trim, under 40 A: the trim wins
    assertEquals(20, driveC.limit);
    assertEquals(20, drive.activeLimitA());
    run(g, 4, 12.0, 0);      // trim gone: back to the derate, never past it
    assertEquals(40, driveC.limit);
    assertEquals(MotorGuard.Stage.DERATE, drive.stage(), "the trim never moves a stage");
  }

  @Test
  void aTrimSendsAFewLimitsNotOneALoop() {
    BrownoutGuard g = make(true);
    for (double v = 8.0; v >= 7.0; v -= 0.005) {
      run(g, 0.02, v, 0);
    }
    assertTrue(driveC.sends <= 14, "drive sends " + driveC.sends);
    assertTrue(shooterC.sends <= 14, "shooter sends " + shooterC.sends);
  }

  // ------------------------------------------------------------------ slothtune.json

  @Test
  void slothtuneJsonSetsItAndWarnsOfBadValues() {
    SlothTuneConfig c = SlothTuneConfig.parse("{}");
    assertFalse(c.brownout.enabled, "off by default");
    assertEquals(7.5, c.brownout.floorV);
    assertEquals(List.of(Role.MECHANISM, Role.DRIVE), c.brownout.order);
    assertTrue(c.warnings.isEmpty(), c.warnings.toString());

    c = SlothTuneConfig.parse("{\"brownoutGuard\": {\"enabled\": true, \"floorV\": 7.8, \"startV\": 8.4,"
        + " \"driveMinA\": 30, \"order\": [\"drive\", \"steer\"], \"never\": [\"Climber\"]}}");
    assertTrue(c.brownout.enabled);
    assertEquals(7.8, c.brownout.floorV);
    assertEquals(8.4, c.brownout.startV);
    assertEquals(30, c.brownout.driveMinA);
    assertEquals(List.of(Role.DRIVE), c.brownout.order);
    assertEquals(List.of("Climber"), c.brownout.never);
    assertEquals(1, c.warnings.size(), c.warnings.toString());
    assertTrue(c.warnings.get(0).contains("steering is never trimmed"));

    c = SlothTuneConfig.parse("{\"brownoutGuard\": {\"floorV\": 5, \"startV\": 7.6, \"driveMinA\": 2}}");
    assertEquals(7.5, c.brownout.floorV);
    assertEquals(8.0, c.brownout.startV, "too close to the floor: floor + 0.5");
    assertEquals(20, c.brownout.driveMinA);
    assertEquals(3, c.warnings.size(), c.warnings.toString());
  }
}
