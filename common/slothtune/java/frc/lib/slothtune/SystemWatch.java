package frc.lib.slothtune;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * The stops of a test that moves a mechanism by its own code's goal: the closed-loop test ({@link
 * SystemStepProcedure}) and the piece test ({@link PieceSenseProcedure}). A pivot or elevator is
 * stopped past its limits, faster than the test allows, when its position can't be read (lost, or
 * frozen while its motor turns), and when it is jammed; a flywheel when its speed can't be read, reads
 * near zero while its motor turns, or it is jammed.
 */
final class SystemWatch {
  /** Pushing hard: a motor over {@code stop_amps}, or over this fraction of its own current limit if less. */
  static final double JAM_LIMIT_FRACTION = 0.85;
  /** A pivot or elevator pushing hard that moves less than this of its range, its goal farther: jammed. */
  static final double JAM_TRAVEL = 0.01;

  private final TunableSystem sys;
  /** Its limits for this run: the saved ones, narrowed to what the keep-out zones allow now. */
  private final double min;
  private final double max;
  private final double vmax;
  private final double stopAmps;
  /** Its motors the motor guard watches; the first that leads is the SPARK the frozen check reads. */
  final List<MotorGuard.Motor> motors = new ArrayList<>();
  private MotorGuard.MotorChannel spark;
  private final SystemIdProcedure.FrozenReading frozen = new SystemIdProcedure.FrozenReading();
  /** When it began pushing hard without moving, and where it was then (a flywheel: its speed). */
  private double jamSince = Double.NaN;
  private double jamFrom = Double.NaN;
  /** When a flywheel's speed last read more than near zero, and its motor's rotations then. */
  private double slowSince = Double.NaN;
  private double slowTurns = Double.NaN;
  private String cut;

  SystemWatch(TestContext ctx, TunableSystem sys, double min, double max, double vmax) {
    this.sys = sys;
    this.min = min;
    this.max = max;
    this.vmax = vmax;
    stopAmps = ctx.args.get("stop_amps", 40, 10, 80);
    for (MotorGuard.Motor m : ctx.motors) {
      if (sys.motors.contains(m.name)) {
        motors.add(m);
        if (spark == null && !m.channel.follower()) {
          spark = m.channel;
        }
      }
    }
  }

  /** Whether a check that needs the time has stopped it: its goal stays where it was until the test ends. */
  boolean stopping() {
    return cut != null;
  }

  /**
   * The checks that need the time, each loop: a position reading frozen while its SPARK's own encoder
   * moves (identification's {@link SystemIdProcedure.FrozenReading}), and a jam: a motor pushing hard
   * for {@link SystemIdProcedure#STALL_S} while a pivot or elevator moves under {@link #JAM_TRAVEL} of
   * its range with its goal {@code sp} farther than that, or a flywheel stays under 2% of the allowed
   * speed.
   */
  void watch(double t, double sp) {
    if (cut != null) {
      return;
    }
    double x;
    boolean still;
    boolean away;
    if (sys.kind.positional) {
      x = sys.position.getAsDouble();
      if (!Double.isFinite(x)) {
        return;  // reason() stops it
      }
      double range = max - min;
      cut = frozen.check(sys, range, t, x, spark == null ? Double.NaN : spark.feedbackPosition(),
          turns());
      still = Double.isNaN(jamSince) || Math.abs(x - jamFrom) <= JAM_TRAVEL * range;
      away = Math.abs(sp - x) > JAM_TRAVEL * range;
    } else {
      x = sys.velocity.getAsDouble();
      still = Math.abs(x) < 0.02 * vmax;
      away = true;
      if (!still || Double.isNaN(slowSince)) {
        slowSince = t;
        slowTurns = turns();
      } else if (t - slowSince >= SystemIdProcedure.STALL_S) {
        // The last half second at most: a wheel at rest with its motor creeping never adds up to it.
        double turned = Math.abs(turns() - slowTurns);
        if (turned > SystemIdProcedure.NO_SPEED_TURNS) {
          cut = SystemIdProcedure.noSpeed(sys, turned);
        }
        slowSince = t;
        slowTurns = turns();
      }
    }
    double amps = 0;
    boolean hard = false;
    for (MotorGuard.Motor m : motors) {
      double a = m.channel.amps();
      if (Double.isFinite(a)) {
        int limit = m.baseLimitA();
        amps = Math.max(amps, a);
        hard |= a > (limit > 0 ? Math.min(stopAmps, JAM_LIMIT_FRACTION * limit) : stopAmps);
      }
    }
    if (!(hard && still && away)) {
      jamSince = Double.NaN;
    } else if (Double.isNaN(jamSince)) {
      jamSince = t;
      jamFrom = x;
    } else if (cut == null && t - jamSince >= SystemIdProcedure.STALL_S) {
      cut = String.format(Locale.ROOT, "%s didn't move with its motors at %.0f A: jammed, or something holds it. "
          + "Stopped.", sys.name, amps);
    }
  }

  private double turns() {
    return spark == null ? Double.NaN : spark.motorRotations();
  }

  static String noReading(TunableSystem sys, String what) {
    return "It can't read " + sys.name + "'s " + what + " (its sensor, or that sensor's CAN messages, dropped out), "
        + (what.equals("speed") ? "so it can't tell what it does: stopped." : "so it can't keep it inside its limits: stopped.");
  }

  /** The reason to stop now, or null. A flywheel's top speed is its test's own to judge. */
  String reason() {
    if (cut != null) {
      return cut;
    }
    double v = sys.velocity.getAsDouble();
    if (!sys.kind.positional) {
      return Double.isFinite(v) ? null : noReading(sys, "speed");
    }
    double p = sys.position.getAsDouble();
    double range = max - min;
    if (!Double.isFinite(p)) {
      return noReading(sys, "position");
    }
    if (p < min - SystemStepProcedure.OVERRUN * range || p > max + SystemStepProcedure.OVERRUN * range) {
      return String.format(Locale.ROOT, "%s went past its limits (%.3f, limits %.3f to %.3f %s): stopped.",
          sys.name, sys.shown(p), sys.shown(min), sys.shown(max), sys.shownUnits());
    }
    if (Double.isFinite(v) && Math.abs(v) > SystemStepProcedure.SPEED_STOP * vmax) {
      return String.format(Locale.ROOT, "%s moved at %.3f %s/s, faster than the test allows (%.3f): stopped.",
          sys.name, sys.shown(Math.abs(v)), sys.shownUnits(), sys.shown(vmax));
    }
    return null;
  }
}
