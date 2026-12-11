package frc.lib.slothtune;

import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Decision 311a: corrects the odometry for the carpet the team last calibrated on.
 *
 * <p>Carpet has a nap: its fibers lean one way, so for the same wheel turns a robot goes a little
 * farther one way than the other, and can slide sideways. Sloth Tune measures it at the venue (New
 * field, Floor), with the vision pose as the ruler, and saves it in the robot numbers file; this
 * reads it from there. For each way the robot can drive on the field (+x toward red, -x toward blue,
 * +y toward the top, -y toward the bottom), {@code scale} is how far it really goes for each meter
 * the wheels say, and {@code drift} how far it really slides to its left per meter.
 *
 * <p>Each loop the wheels' own move is worked out from the drive encoders and steering angles,
 * turned to the field, and its correction added up. The sum is applied by moving the pose estimate
 * only while the robot is slow ({@link #APPLY_BELOW_MPS}), or once it is big ({@link #APPLY_AT_M}):
 * moving the pose clears the estimator's history, and a camera frame taken just before then is
 * matched to where the robot is after it, off by however far it drove in the camera's delay. Slow,
 * that is under an inch. Never while a Sloth Tune test runs (they measure the odometry itself), in
 * simulation (no carpet), or while disabled.
 */
final class CarpetCorrection {
  /** The key in the robot numbers file. */
  static final String KEY = "carpetCorrection";

  static final String[] DIRS = {"xPlus", "xMinus", "yPlus", "yMinus"};
  /** A carpet does less than this; anything more in the file is a mistake, and is clamped. */
  static final double MAX_SCALE = 0.05;

  static final double MAX_DRIFT = 0.03;
  /** Slower than this, moving the pose costs a camera frame less than an inch. */
  static final double APPLY_BELOW_MPS = 0.5;
  /** Applied anyway once the correction has grown this big, meters. */
  static final double APPLY_AT_M = 0.10;
  /** Smaller than this isn't worth moving the pose for, meters. */
  static final double MIN_APPLY_M = 0.005;
  /** One loop's move bigger than this is an encoder reset, not driving, meters. */
  static final double MAX_STEP_M = 0.5;

  private final boolean on;
  private final double[] scale = {1, 1, 1, 1};
  private final double[] drift = {0, 0, 0, 0};
  private double[] lastPos;
  private double pendingX;
  private double pendingY;
  private double appliedM;

  private CarpetCorrection(boolean on) {
    this.on = on;
  }

  /** None: nothing to correct. */
  static CarpetCorrection none() {
    return new CarpetCorrection(false);
  }

  /** For tests and robot code: {@code {scale, drift}} for xPlus, xMinus, yPlus, yMinus. */
  static CarpetCorrection of(double[][] dirs) {
    CarpetCorrection c = new CarpetCorrection(true);
    for (int i = 0; i < 4 && i < dirs.length; i++) {
      c.set(i, dirs[i][0], dirs[i][1]);
    }
    return c;
  }

  /**
   * From the robot numbers file's text: its {@code numbers.carpetCorrection.value}, used only when
   * that says {@code "on": true}. Anything missing or unreadable is no correction.
   */
  static CarpetCorrection fromNumbers(String text) {
    if (text == null || text.isBlank()) {
      return none();
    }
    try {
      Object root = MiniJson.parse(text);
      Object v = path(root, "numbers", KEY, "value");
      if (!(v instanceof Map<?, ?> m) || !Boolean.TRUE.equals(m.get("on"))) {
        return none();
      }
      CarpetCorrection c = new CarpetCorrection(true);
      Object dirs = m.get("dirs");
      for (int i = 0; i < 4; i++) {
        Object d = dirs instanceof Map<?, ?> dm ? dm.get(DIRS[i]) : null;
        if (d instanceof Map<?, ?> one) {
          c.set(i, num(one.get("scale"), 1.0), num(one.get("drift"), 0.0));
        }
      }
      return c;
    } catch (IllegalArgumentException e) {
      return none();
    }
  }

  private static Object path(Object o, String... keys) {
    for (String k : keys) {
      if (!(o instanceof Map<?, ?> m)) {
        return null;
      }
      o = m.get(k);
    }
    return o;
  }

  private static double num(Object o, double fallback) {
    return o instanceof Double d && Double.isFinite(d) ? d : fallback;
  }

  private void set(int i, double s, double d) {
    scale[i] = 1 + clamp(s - 1, MAX_SCALE);
    drift[i] = clamp(d, MAX_DRIFT);
  }

  private static double clamp(double v, double lim) {
    return Double.isFinite(v) ? Math.max(-lim, Math.min(lim, v)) : 0.0;
  }

  boolean on() {
    return on;
  }

  /** Meters of correction applied since the program started (for the log). */
  double appliedM() {
    return appliedM;
  }

  /**
   * The correction for one field-relative move the wheels measured, {@code {dx, dy}} meters. A
   * diagonal move is taken as its two parts, each corrected for its own way.
   */
  double[] correct(double dx, double dy) {
    double cx = 0;
    double cy = 0;
    if (dx > 0) {
      cx += dx * (scale[0] - 1);
      cy += dx * drift[0];        // left of +x is +y
    } else if (dx < 0) {
      cx += dx * (scale[1] - 1);
      cy += dx * drift[1];        // left of -x is -y
    }
    if (dy > 0) {
      cy += dy * (scale[2] - 1);
      cx -= dy * drift[2];        // left of +y is -x
    } else if (dy < 0) {
      cy += dy * (scale[3] - 1);
      cx -= dy * drift[3];        // left of -y is +x
    }
    return new double[] {cx, cy};
  }

  /**
   * Call every loop. Returns the shift to apply to the pose now, {@code {dx, dy}} meters, or null.
   *
   * @param drivePosM each module's drive distance, meters
   * @param steerDeg each module's steering angle, degrees, robot-relative
   * @param headingDeg the robot's heading on the field, degrees
   * @param speedMps how fast the robot is going
   * @param allowed false while disabled, in simulation or while a test runs: the wheels are still
   *     followed, nothing is added up
   */
  double[] update(double[] drivePosM, double[] steerDeg, double headingDeg, double speedMps, boolean allowed) {
    double[] prev = lastPos;
    lastPos = drivePosM.clone();
    if (!on || prev == null || prev.length != drivePosM.length || drivePosM.length == 0) {
      return null;
    }
    if (!allowed) {
      pendingX = 0;
      pendingY = 0;
      return null;
    }
    double rx = 0;
    double ry = 0;
    for (int i = 0; i < drivePosM.length; i++) {
      double d = drivePosM[i] - prev[i];
      double a = Math.toRadians(steerDeg[i]);
      rx += d * Math.cos(a);
      ry += d * Math.sin(a);
    }
    rx /= drivePosM.length;
    ry /= drivePosM.length;
    if (!Double.isFinite(rx) || !Double.isFinite(ry) || Math.hypot(rx, ry) > MAX_STEP_M) {
      return null;
    }
    double h = Math.toRadians(headingDeg);
    double fx = rx * Math.cos(h) - ry * Math.sin(h);
    double fy = rx * Math.sin(h) + ry * Math.cos(h);
    double[] c = correct(fx, fy);
    pendingX += c[0];
    pendingY += c[1];
    double size = Math.hypot(pendingX, pendingY);
    if (size >= APPLY_AT_M || (size >= MIN_APPLY_M && speedMps < APPLY_BELOW_MPS)) {
      double[] out = {pendingX, pendingY};
      appliedM += size;
      pendingX = 0;
      pendingY = 0;
      return out;
    }
    return null;
  }

  /** In words, for the log. */
  String describe() {
    if (!on) {
      return "off";
    }
    StringBuilder b = new StringBuilder("on:");
    for (int i = 0; i < 4; i++) {
      if (scale[i] != 1 || drift[i] != 0) {
        b.append(' ').append(DIRS[i]).append(String.format(Locale.ROOT, " x%.4f %+.4f", scale[i], drift[i]));
      }
    }
    return b.toString();
  }

  /** The directions this holds, for tests. */
  List<Double> scales() {
    return List.of(scale[0], scale[1], scale[2], scale[3]);
  }
}
