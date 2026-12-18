package frc.lib.slothtune;

import edu.wpi.first.math.util.Units;

/**
 * Step response of the drive velocity loop, all four modules together.
 *
 * <p>Modules are pointed one way and held there, then commanded through a list of speeds
 * through the same path teleop uses — YAGSL's optimization, cosine compensation and the module
 * drive feedforward — so what is measured is what the driver gets.
 *
 * <p><b>Where you run it changes what it means.</b> On {@link TestEnvironment#BLOCKS} a wheel spins
 * against nothing but its own inertia, roughly a fiftieth of what it sees carrying the robot.
 * The same gains are therefore far more aggressive in the air than on carpet. Blocks runs are
 * good for direction, friction (kS), and the delay of the velocity measurement; the gains you
 * keep must come from a {@link TestEnvironment#FIELD} run.
 *
 * <p>On the field the default profile goes out and comes back — forward steps, stop, the same
 * steps reversed — so the robot ends near where it began and the run fits in less floor. The
 * geofence is the furthest the commanded profile reaches plus a stopping margin, and the run is
 * refused if that does not fit inside the clear floor you declared.
 *
 * <p><b>The sag test</b> (decision 342: {@code sag=1} with flat out, on the floor only): four full-stick
 * starts from a stop, two each way, and with {@code reverse=1} a full-speed direction reversal after
 * them. The robot records the PDH's voltage and total current through it, so the laptop sees how low
 * this battery and power path sag under the hardest start the drive can make. It reaches no further
 * from the start than flat out does, so it needs the same floor.
 */
final class DriveStepProcedure implements Procedure {
  /** Deceleration used to size the stopping margin, m/s^2. Deliberately pessimistic. */
  private static final double STOPPING_DECEL = 2.0;

  private double[] speeds;
  private double holdS;
  private double alignS;
  private double angleDeg;
  private final SharedDoubles commanded = new SharedDoubles(1);
  private Timeline timeline;

  @Override
  public String name() {
    return "drive_step";
  }

  @Override
  public boolean drivesWheels() {
    return true;
  }

  @Override
  public boolean spinsWheels() {
    return true;
  }

  @Override
  public boolean movesChassis(TestContext ctx) {
    return ctx.env.chassisCanMove;
  }

  @Override
  public boolean allowedIn(TestEnvironment env) {
    return env.allowsActuation;
  }

  /** Gentle (level 0) speeds, m/s, where the chassis moves: small steps out and back. */
  static final double[] GENTLE_MOVES = {0.25, 0.5, 0, -0.25, -0.5, 0};
  /** Gentle (level 0) speeds, m/s, on blocks. */
  static final double[] GENTLE_BLOCKS = {0.1, 0.25, 0.5, 0.25, 0, -0.25, 0};
  /** Flat out stays this far inside the declared floor: its excursion is at most 95% of it. */
  static final double FLAT_OUT_SPACE_FRACTION = 0.95;
  /** Below this, flat out is not worth a run: it refuses and says how much floor it needs. */
  static final double FLAT_OUT_MIN_MPS = 1.0;

  /** Whether the sag test was asked for ({@code sag=1}). */
  static boolean sag(TestContext ctx) {
    return ctx.args.get("sag", 0, 0, 1) >= 0.5;
  }

  static boolean reverse(TestContext ctx) {
    return ctx.args.get("reverse", 0, 0, 1) >= 0.5;
  }

  /**
   * The sag test's speeds: four starts from a stop, two each way, then with {@code reverse} a
   * full-speed reversal. Its furthest point is one leg from the start, as flat out's.
   */
  static double[] sagProfile(double v, boolean reverse) {
    double[] starts = {v, 0, -v, 0, v, 0, -v, 0};
    if (!reverse) {
      return starts;
    }
    double[] out = java.util.Arrays.copyOf(starts, starts.length + 3);
    out[starts.length] = v;
    out[starts.length + 1] = -v;
    out[starts.length + 2] = 0;
    return out;
  }

  private double[] pickSpeeds(TestContext ctx) {
    double[] custom = ctx.args.list("s");
    if (custom != null) {
      return custom;
    }
    double cap = ctx.speedCapMps;
    int level = DriveLevel.of(ctx.args);
    if (level == DriveLevel.GENTLE) {
      double[] gentle = (ctx.env.chassisCanMove ? GENTLE_MOVES : GENTLE_BLOCKS).clone();
      if (cap < 0.5) {
        for (int i = 0; i < gentle.length; i++) {
          gentle[i] *= cap / 0.5;
        }
      }
      return gentle;
    }
    if (level == DriveLevel.FLAT_OUT) {
      // A full-stick start from rest and a full stop, both ways.
      double v = flatOutMps(ctx);
      if (sag(ctx)) {
        return sagProfile(v, reverse(ctx));
      }
      return new double[] {v, 0, -v, 0};
    }
    if (ctx.env.chassisCanMove) {
      return new double[] {0.5 * cap, cap, 0, -0.5 * cap, -cap, 0};
    }
    return new double[] {0.25 * cap, 0.5 * cap, cap, 0.5 * cap, 0, -0.5 * cap, 0};
  }

  private static double holdFor(TestContext ctx) {
    return ctx.args.get("hold_s", 0.8, 0.3, 3);
  }

  /** Flat out's speed: the cap on blocks; where the chassis moves, the fastest that fits the floor. */
  double flatOutMps(TestContext ctx) {
    double cap = ctx.speedCapMps;
    if (!ctx.env.chassisCanMove) {
      return cap;
    }
    return Math.min(cap, fittingMps(spaceFor(ctx), holdFor(ctx)));
  }

  /**
   * The fastest v whose {v, 0, -v, 0} profile fits {@code spaceM} with the 5% margin, from
   * {@link #excursionM}: v*hold + v^2/(2*STOPPING_DECEL) + 0.15 = FLAT_OUT_SPACE_FRACTION * spaceM.
   */
  /** Whether this run is flat out on its own speeds and the floor, not the cap, holds it back. */
  boolean flatOutLimited(TestContext ctx) {
    return usesFlatOut(ctx) && ctx.env.chassisCanMove
        && fittingMps(spaceFor(ctx), holdFor(ctx)) < ctx.speedCapMps;
  }

  private static boolean usesFlatOut(TestContext ctx) {
    return ctx.args.list("s") == null && DriveLevel.of(ctx.args) == DriveLevel.FLAT_OUT;
  }

  static double fittingMps(double spaceM, double hold) {
    double room = FLAT_OUT_SPACE_FRACTION * spaceM - 0.15;
    if (!(room > 0)) {
      return 0;
    }
    return STOPPING_DECEL * (-hold + Math.sqrt(hold * hold + 2 * room / STOPPING_DECEL));
  }

  /** Furthest the commanded profile gets from the start, plus room to stop. */
  double excursionM(double[] profile, double hold) {
    double x = 0;
    double furthest = 0;
    double fastest = 0;
    for (double v : profile) {
      x += v * hold;
      furthest = Math.max(furthest, Math.abs(x));
      fastest = Math.max(fastest, Math.abs(v));
    }
    return furthest + fastest * fastest / (2 * STOPPING_DECEL) + 0.15;
  }

  @Override
  public String validate(TestContext ctx) {
    if (sag(ctx)) {
      if (ctx.env == TestEnvironment.BLOCKS) {
        return "The sag test measures the battery under a real start: run it on the floor (FIELD), not on"
            + " blocks, where free wheels draw almost nothing.";
      }
      if (ctx.args.list("s") != null || DriveLevel.of(ctx.args) != DriveLevel.FLAT_OUT) {
        return "The sag test runs flat out (level 2) on its own speeds.";
      }
    }
    double[] profile = pickSpeeds(ctx);
    double hold = ctx.args.get("hold_s", 0.8, 0.3, 3);
    if (flatOutLimited(ctx) && flatOutMps(ctx) < FLAT_OUT_MIN_MPS) {
      double cap = ctx.speedCapMps;
      double needed = excursionM(new double[] {cap, 0, -cap, 0}, hold) / FLAT_OUT_SPACE_FRACTION;
      return String.format(
          "Flat out needs %.0f in of clear floor to reach the %.1f ft/s cap and you declared %.0f in."
              + " Find more room, shorten hold_s, or run it at normal.",
          Units.metersToInches(needed), Units.metersToFeet(cap), Units.metersToInches(spaceFor(ctx)));
    }
    for (double v : profile) {
      if (Math.abs(v) > ctx.speedCapMps + 1e-6) {
        return String.format("Speed %.2f ft/s is over the %.2f ft/s cap.", Units.metersToFeet(v),
            Units.metersToFeet(ctx.speedCapMps));
      }
    }
    if (ctx.env == TestEnvironment.FIELD) {
      double needed = excursionM(profile, hold);
      double have = spaceFor(ctx);
      if (needed > have) {
        return String.format(
            "This run needs %.0f in of clear floor and you declared %.0f in. Lower the speed cap,"
                + " shorten hold_s, or find more room.",
            Units.metersToInches(needed), Units.metersToInches(have));
      }
    }
    return null;
  }

  private double spaceFor(TestContext ctx) {
    double a = Math.abs(ctx.args.get("angle_deg", 0) % 180);
    return a < 1 || a > 179 ? ctx.spaceForwardM : ctx.tightestSpaceM();
  }

  @Override
  public double spaceBudgetM(TestContext ctx) {
    return Math.min(spaceFor(ctx), excursionM(pickSpeeds(ctx), ctx.args.get("hold_s", 0.8, 0.3, 3)) + 0.3);
  }

  @Override
  public double timeoutS(TestContext ctx) {
    return 1 + pickSpeeds(ctx).length * ctx.args.get("hold_s", 0.8, 0.3, 3) + 3;
  }

  @Override
  public void start(TestContext ctx) {
    speeds = pickSpeeds(ctx);
    holdS = ctx.args.get("hold_s", 0.8, 0.3, 3);
    alignS = ctx.args.get("align_s", 0.6, 0.3, 2);
    angleDeg = ctx.args.get("angle_deg", 0, -360, 360);
    timeline = new Timeline().add("align", alignS, 0);
    for (double v : speeds) {
      timeline.add("speed", holdS, v);
    }

    DrivetrainIO io = ctx.io;
    ctx.sampler.channel("sp", () -> commanded.get(0));
    for (int i = 0; i < io.moduleCount(); i++) {
      final int m = i;
      String p = "m" + m + ".";
      ctx.sampler
          .channel(p + "v", () -> io.driveMps(m))
          .channel(p + "spm", () -> io.driveSetpointMps(m))
          .channel(p + "volts", () -> io.driveVolts(m))
          .channel(p + "amps", () -> io.driveAmps(m))
          .angle(p + "steer", () -> io.steerDeg(m));
    }
    ctx.sampler
        .angle("heading", io::headingDeg)
        .channel("x", () -> io.pose()[0])
        .channel("y", () -> io.pose()[1])
        .channel("ax", () -> io.accelMps2().map(a -> a[0]).orElse(Double.NaN))
        .channel("ay", () -> io.accelMps2().map(a -> a[1]).orElse(Double.NaN))
        .channel("vbus", io::busVolts);
    ctx.meta("hold_s", holdS);
    ctx.meta("align_s", alignS);
    ctx.meta("angle_deg", angleDeg);
    ctx.meta("max_module_speed", io.maxModuleSpeedMps());
    ctx.meta("current_limit_a", io.driveCurrentLimitA());
    for (int i = 0; i < speeds.length; i++) {
      ctx.meta("speed" + i, speeds[i]);
    }
    ctx.meta("level", DriveLevel.of(ctx.args));
    if (usesFlatOut(ctx) && sag(ctx)) {
      ctx.meta("sag", 1);
      ctx.meta("reverse", reverse(ctx) ? 1 : 0);
    }
    if (usesFlatOut(ctx)) {
      ctx.meta("flat_out_mps", flatOutMps(ctx));
      ctx.meta("flat_out_space_limited", flatOutLimited(ctx) ? 1 : 0);
    }
    if (ctx.env == TestEnvironment.BLOCKS) {
      ctx.note("On blocks: use this run for direction, friction and measurement delay. Keep gains"
          + " from a FIELD run; free wheels make every gain look stronger than it is.");
    }
    io.applyFastTelemetry(true);
  }

  @Override
  public boolean execute(TestContext ctx, double t) {
    int seg = timeline.indexAt(t);
    if (seg >= timeline.size()) {
      return true;
    }
    double v = timeline.get(seg).value();
    commanded.set(0, v);
    for (int m = 0; m < ctx.io.moduleCount(); m++) {
      ctx.io.setModuleState(m, v, angleDeg);
    }
    return false;
  }

  @Override
  public void end(TestContext ctx, boolean aborted) {
    commanded.set(0, 0);
    ctx.io.stop();
    // SlothTune.finish puts the status frames back, and says if it couldn't.
  }

  @Override
  public double progress(TestContext ctx, double t) {
    return timeline == null ? 0 : Math.min(1, t / timeline.totalS());
  }
}
