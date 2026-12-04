package frc.lib.slothtune;

import edu.wpi.first.math.util.Units;

/**
 * Decision 198 (Stuart 12-04): each drive gearbox's backlash, on the floor.
 *
 * <p>The drive has only the motor's encoder, nothing at the wheel, so its slack can't be read the way
 * the steering's is (decision 197). On the floor the wheel carries the robot and its tread holds it:
 * a push too small to move the robot turns the motor only through the slack, until the gear teeth
 * meet and it stops against the loaded wheel. Pushing one way, then the other, the motor's two
 * stopping points are the slack apart. The laptop turns that into degrees at the wheel and at the
 * motor (advisor.drive_backlash_report).
 *
 * <p>Every module points straight ahead first. The diagonals push against each other, front left and
 * back right one way and front right and back left the other, so the pushes cancel along the robot
 * and across it and in turning: nothing should move. If the heading changes or the robot travels, the
 * push was more than the carpet holds and the test stops. Floor only: on blocks a free wheel just
 * turns, and there is no slack to find.
 */
final class DriveBacklashProcedure implements Procedure {
  static final double ALIGN_S = 0.6;
  static final double PUSH_S = 0.5;
  static final int PUSHES = 6;
  /** The robot moving this much means the push was too strong: degrees, and meters of travel. */
  static final double MOVED_DEG = 2.0;
  static final double MOVED_M = 0.03;

  private double volts;
  private double phase;
  private double heading0 = Double.NaN;
  private double[] pose0 = null;

  @Override
  public String name() {
    return "drive_backlash";
  }

  @Override
  public boolean spinsWheels() {
    return true;
  }

  @Override
  public boolean drivesWheels() {
    return true;
  }

  @Override
  public boolean movesChassis(TestContext ctx) {
    return false;
  }

  @Override
  public boolean allowedIn(TestEnvironment env) {
    return env == TestEnvironment.FIELD || env == TestEnvironment.SIM;
  }

  @Override
  public String validate(TestContext ctx) {
    if (ctx.io.moduleCount() != 4) {
      return "The drive backlash test pushes the diagonals against each other, so it needs four modules.";
    }
    return null;
  }

  /** Which way a module pushes: front left and back right one way, the other diagonal the other. */
  static double sign(int module) {
    return module == 0 || module == 3 ? 1.0 : -1.0;
  }

  @Override
  public double expectedTopSpeedMps(TestContext ctx) {
    return 0.3;   // nothing should roll: well under any real move
  }

  @Override
  public double timeoutS(TestContext ctx) {
    return ALIGN_S + PUSHES * PUSH_S + 3;
  }

  @Override
  public void start(TestContext ctx) {
    // Small: under what moves the robot on carpet, enough to turn a motor through its slack.
    volts = ctx.args.get("volts", 0.5, 0.1, 1.5);
    DrivetrainIO io = ctx.io;
    ctx.sampler.channel("phase", () -> phase);
    for (int i = 0; i < io.moduleCount(); i++) {
      final int m = i;
      String p = "m" + m + ".";
      ctx.sampler
          .channel(p + "pos", () -> io.drivePositionM(m))
          .channel(p + "volts", () -> io.driveVolts(m))
          .channel(p + "amps", () -> io.driveAmps(m))
          .angle(p + "steer", () -> io.steerDeg(m));
    }
    ctx.sampler
        .angle("heading", io::headingDeg)
        .channel("x", () -> io.pose()[0])
        .channel("y", () -> io.pose()[1])
        .channel("vbus", io::busVolts);
    ctx.meta("push_volts", volts);
    ctx.meta("push_s", PUSH_S);
    ctx.meta("align_s", ALIGN_S);
    ctx.meta("pushes", PUSHES);
    ctx.meta("drive_gear_ratio", io.driveGearRatio());
    for (int m = 0; m < io.moduleCount(); m++) {
      ctx.meta("m" + m + ".sign", sign(m));
    }
    if (ctx.env == TestEnvironment.SIM) {
      ctx.note("The simulator has no gear slack: this run only checks the sequence.");
    }
  }

  @Override
  public String abortReason(TestContext ctx) {
    double h = ctx.io.headingDeg();
    double[] p = ctx.io.pose();
    if (Double.isNaN(heading0) || pose0 == null) {
      return null;
    }
    double turned = Math.abs(((h - heading0) % 360 + 540) % 360 - 180);
    double moved = Math.hypot(p[0] - pose0[0], p[1] - pose0[1]);
    if (turned > MOVED_DEG || moved > MOVED_M) {
      return String.format("The robot moved (%.1f deg, %.1f in): %.2f V pushes harder than the carpet holds."
          + " Run it again with less.", turned, Units.metersToInches(moved), volts);
    }
    return null;
  }

  @Override
  public boolean execute(TestContext ctx, double t) {
    DrivetrainIO io = ctx.io;
    if (t < ALIGN_S) {
      phase = 0;
      for (int m = 0; m < io.moduleCount(); m++) {
        io.setSteerDeg(m, 0);
        io.setDriveVolts(m, 0);
      }
      return false;
    }
    if (Double.isNaN(heading0)) {
      heading0 = io.headingDeg();
      pose0 = io.pose().clone();
    }
    int k = (int) ((t - ALIGN_S) / PUSH_S);
    if (k >= PUSHES) {
      phase = 0;
      io.stop();
      return true;
    }
    double way = k % 2 == 0 ? 1.0 : -1.0;
    phase = (k + 1) * way;
    for (int m = 0; m < io.moduleCount(); m++) {
      io.setSteerDeg(m, 0);
      io.setDriveVolts(m, way * sign(m) * volts);
    }
    return false;
  }

  @Override
  public void end(TestContext ctx, boolean aborted) {
    phase = 0;
    ctx.io.stop();
  }

  @Override
  public double progress(TestContext ctx, double t) {
    return Math.min(1, t / (ALIGN_S + PUSHES * PUSH_S));
  }

}
