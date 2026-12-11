package frc.lib.slothtune;

/**
 * Decision 305: the heading test. YAGSL's heading correction holds the robot's heading while it
 * drives with no turn asked for, using the heading PID in controllerproperties.json. This test tunes
 * that PID where it works: driving.
 *
 * <p>The robot drives out along a line and back to its start, each leg a gentle trapezoid. A moment
 * into each leg the heading it is told to hold jumps by {@code step_deg} (10 by default; back again on
 * the return leg), and the turn rate each loop is exactly what heading correction would command:
 * {@link DrivetrainIO#headingHoldRadPerS}, YAGSL's own {@code headingCalculate} from the heading
 * odometry holds. The drive is field-relative to the start, so the robot keeps to its line while it
 * turns. How fast and how cleanly the heading follows the jump is the PID's step response, the same
 * picture as steering's, and the advisor reads it: rise, overshoot, settling, and the error left.
 *
 * <p>YAGSL's own heading correction is switched off for the run (and put back after): the test does
 * the same sum itself, so it can choose the heading to hold.
 */
final class HeadingHoldProcedure implements Procedure {
  /** The turn rate the test ever asks for, rad/s: 180 deg/s, far above what a 10 deg step needs. */
  static final double MAX_OMEGA = Math.PI;

  /** Seconds into each leg before the heading jumps: the robot is up to speed by then. */
  static final double STEP_AT_S = 1.0;

  private Timeline timeline;
  private double distanceM;
  private double speedMps;
  private double accel;
  private double stepDeg;
  private double startDeg;
  private boolean wasOn;
  private double wasDeadband;
  private boolean noPid;
  private final SharedDoubles live = new SharedDoubles(3); // target deg, commanded omega rad/s, vx m/s

  @Override
  public String name() {
    return "heading";
  }

  @Override
  public boolean spinsWheels() {
    return true;
  }

  @Override
  public boolean movesChassis(TestContext ctx) {
    return true;
  }

  @Override
  public boolean allowedIn(TestEnvironment env) {
    return env.chassisCanMove;
  }

  private void pick(TestContext ctx) {
    double room = 0.75 * ctx.spaceForwardM;
    speedMps = Math.min(ctx.args.get("speed", 1.0, 0.3, 2.5), ctx.speedCapMps);
    accel = ctx.args.get("accel", 1.5, 0.5, 3.0);
    distanceM = Math.min(ctx.args.get("distance_m", Math.min(3.0, room), 1.0, 6.0), room);
    stepDeg = ctx.args.get("step_deg", 10.0, 2.0, 20.0);
  }

  @Override
  public String validate(TestContext ctx) {
    pick(ctx);
    if (ctx.spaceForwardM < 2.0) {
      return "The heading test drives out and back along a line: it needs at least 80 in of clear floor ahead.";
    }
    if (ctx.io.headingPid() == null) {
      return "This drivetrain has no heading PID to test.";
    }
    double leg = StraightLineProcedure.profileSeconds(distanceM, speedMps, accel);
    if (leg < STEP_AT_S + 1.5) {
      return "Too little room for the heading to jump and settle: give it more clear floor.";
    }
    return null;
  }

  @Override
  public double spaceBudgetM(TestContext ctx) {
    pick(ctx);
    return Math.min(ctx.spaceForwardM, distanceM + 0.4);
  }

  @Override
  public double timeoutS(TestContext ctx) {
    pick(ctx);
    return 0.6 + 2 * StraightLineProcedure.profileSeconds(distanceM, speedMps, accel) + 2 + 4;
  }

  @Override
  public void start(TestContext ctx) {
    pick(ctx);
    DrivetrainIO io = ctx.io;
    double go = StraightLineProcedure.profileSeconds(distanceM, speedMps, accel);
    timeline = new Timeline().add("align", 0.6, 0).add("out", go, 1).add("hold", 1.0, 0).add("back", go, -1)
        .add("hold", 1.0, 0);
    wasOn = io.headingCorrection();
    wasDeadband = io.headingCorrectionDeadband();
    if (wasOn) {
      io.applyHeadingCorrection(false, wasDeadband);
    }
    startDeg = io.odometryHeadingDeg();
    live.set(0, startDeg);
    double[] pid = io.headingPid();
    noPid = pid == null;
    ctx.sampler
        .channel("target", () -> live.get(0))
        .channel("cmd_omega", () -> live.get(1))
        .channel("cmd_vx", () -> live.get(2))
        .angle("heading", io::odometryHeadingDeg)
        .channel("x", () -> io.pose()[0])
        .channel("y", () -> io.pose()[1])
        .channel("vbus", io::busVolts);
    for (int i = 0; i < io.moduleCount(); i++) {
      final int m = i;
      String p = "m" + m + ".";
      ctx.sampler.channel(p + "v", () -> io.driveMps(m)).angle(p + "steer", () -> io.steerDeg(m));
    }
    ctx.meta("distance_m", distanceM);
    ctx.meta("speed", speedMps);
    ctx.meta("accel", accel);
    ctx.meta("step_deg", stepDeg);
    ctx.meta("step_at_s", STEP_AT_S);
    ctx.meta("leg_s", go);
    ctx.meta("max_omega", MAX_OMEGA);
    ctx.meta("heading_correction_was_on", wasOn ? 1 : 0);
    ctx.meta("heading_correction_deadband", wasDeadband);
    if (!noPid) {
      ctx.meta("heading_kP", pid[0]);
      ctx.meta("heading_kI", pid[1]);
      ctx.meta("heading_kD", pid[2]);
    }
  }

  @Override
  public boolean execute(TestContext ctx, double t) {
    int seg = timeline.indexAt(t);
    if (seg >= timeline.size()) {
      return true;
    }
    DrivetrainIO io = ctx.io;
    double dir = timeline.get(seg).value();
    if (seg == 0) {
      for (int m = 0; m < io.moduleCount(); m++) {
        io.setModuleState(m, 0, 0);
      }
      live.set(1, 0);
      live.set(2, 0);
      return false;
    }
    double into = timeline.timeInto(seg, t);
    // Out: the jump to start + step; back: the jump home. A hold keeps whatever it last held.
    double target = live.get(0);
    if (dir > 0 && into >= STEP_AT_S) {
      target = startDeg + stepDeg;
    } else if (dir < 0 && into >= STEP_AT_S) {
      target = startDeg;
    }
    live.set(0, target);
    double v = dir == 0 ? 0 : dir * StraightLineProcedure.profileSpeed(into, distanceM, speedMps, accel);
    double omega = io.headingHoldRadPerS(target);
    omega = Double.isFinite(omega) ? Math.max(-MAX_OMEGA, Math.min(MAX_OMEGA, omega)) : 0;
    // Field-relative to the start line: as the robot turns, the wheels still carry it along the line.
    double off = Math.toRadians(io.odometryHeadingDeg() - startDeg);
    live.set(1, omega);
    live.set(2, v);
    io.driveRobotRelative(v * Math.cos(off), -v * Math.sin(off), omega);
    return false;
  }

  @Override
  public void end(TestContext ctx, boolean aborted) {
    live.set(1, 0);
    live.set(2, 0);
    ctx.io.stop();
    if (wasOn) {
      ctx.io.applyHeadingCorrection(true, wasDeadband);
    }
  }

  @Override
  public double progress(TestContext ctx, double t) {
    return timeline == null ? 0 : Math.min(1, t / timeline.totalS());
  }
}
