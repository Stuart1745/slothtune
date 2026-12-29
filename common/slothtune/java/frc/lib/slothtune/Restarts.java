package frc.lib.slothtune;

import java.util.List;

/**
 * Decisions 616 to 618: what a motor controller loses when its power blinks (a loose lead, a breaker)
 * while the robot code keeps running, put back or said. It starts again with what is saved in it:
 *
 * <ul>
 *   <li>its own encoder reads 0 wherever the mechanism is, so a pivot or elevator on a relative
 *       encoder isn't homed any more;
 *   <li>a pod steering on its motor's encoder would point off by as much for the rest of the match: it
 *       is set from the pod's absolute encoder again, as at startup;
 *   <li>the gains sent to it since the code started were never saved in it: they are sent again,
 *       never on a match field or during a test.
 * </ul>
 *
 * <p>The motor guard sees the restart (the controller's own reset flag) and counts it.
 */
final class Restarts {
  /** The controller is left this long before anything is sent: it may be dropping again. */
  static final double SETTLE_S = MotorGuard.RESET_SETTLE_S;
  /** A pod's two readings this close, degrees, agree. */
  static final double AGREE_DEG = 3.0;
  /** The pod is set once it turns slower than this, degrees a loop, or after {@link #STILL_WAIT_S}. */
  static final double STILL_DEG = 0.5;
  static final double STILL_WAIT_S = 1.0;
  private static final double SEED_WAIT_S = 0.15;
  private static final int TRIES = 4;

  private final DrivetrainIO io;
  private final MotorGuard guard;
  private final LiveGains gains;
  private final List<TunableSystem> systems;
  private final String[] steerName;
  private final String[] driveName;
  private final double[] steerSeenS;
  private final double[] driveSeenS;
  /** When to look at the pod next, NaN when there is nothing to put back; how many times it was set. */
  private final double[] seedAtS;
  private final int[] seedTries;
  private final double[] lastDeg;
  private double gainsAtS = Double.NaN;
  private int gainTries;

  Restarts(DrivetrainIO io, MotorGuard guard, LiveGains gains, List<TunableSystem> systems) {
    this.io = io;
    this.guard = guard;
    this.gains = gains;
    this.systems = systems;
    int n = io.moduleCount();
    steerName = new String[n];
    driveName = new String[n];
    for (int m = 0; m < n; m++) {
      steerName[m] = io.moduleName(m) + " steer";
      driveName[m] = io.moduleName(m) + " drive";
    }
    steerSeenS = filled(n, Double.NEGATIVE_INFINITY);
    driveSeenS = filled(n, Double.NEGATIVE_INFINITY);
    seedAtS = filled(n, Double.NaN);
    lastDeg = filled(n, Double.NaN);
    seedTries = new int[n];
  }

  private static double[] filled(int n, double v) {
    double[] out = new double[n];
    java.util.Arrays.fill(out, v);
    return out;
  }

  /** Whether gains are waiting to be sent again: a test started now would run on the old ones. */
  boolean sending() {
    if (!Double.isNaN(gainsAtS)) {
      return true;
    }
    for (int i = 0; i < systems.size(); i++) {
      if (!Double.isNaN(systems.get(i).resendAtS)) {
        return true;
      }
    }
    return false;
  }

  /** Every loop, after the motor guard. {@code blocked}: why no gain may change now, or null. */
  void update(double now, String blocked) {
    for (int m = 0; m < steerName.length; m++) {
      double steer = lastReset(steerName[m]);
      double drive = lastReset(driveName[m]);
      if (steer > steerSeenS[m]) {
        steerSeenS[m] = steer;
        seedAtS[m] = now + SEED_WAIT_S;
        seedTries[m] = 0;
        lastDeg[m] = Double.NaN;
        gainsLost(now);
      }
      if (drive > driveSeenS[m]) {
        driveSeenS[m] = drive;
        gainsLost(now);
      }
      if (now >= seedAtS[m]) {
        seed(m, now);
      }
    }
    if (now >= gainsAtS && blocked == null) {
      sendGains(now);
    }
    for (int i = 0; i < systems.size(); i++) {
      mechanism(systems.get(i), now, blocked);
    }
  }

  private double lastReset(String motor) {
    MotorGuard.Motor m = guard.motor(motor);
    return m == null ? Double.NEGATIVE_INFINITY : m.lastResetS();
  }

  private void gainsLost(double now) {
    if (gains.onSparks()) {
      gainsAtS = now + SETTLE_S;
      gainTries = 0;
    }
  }

  private void sendGains(double now) {
    String wrong = gains.resend();
    if (wrong.isEmpty()) {
      gainsAtS = Double.NaN;
      guard.log(now, "A drivetrain controller restarted, so the gains being tried were sent to it again.");
    } else if (++gainTries >= TRIES) {
      gainsAtS = Double.NaN;
      guard.alert(now, "A drivetrain controller restarted and didn't take the gains being tried (" + wrong
          + "): it runs the ones saved in it. Restart the robot code.");
    } else {
      gainsAtS = now + SETTLE_S;
    }
  }

  /** One pod whose steering controller restarted: its motor's encoder set from its absolute one. */
  private void seed(int m, double now) {
    double deg = io.steerDeg(m);
    double off = Math.abs(Math.IEEEremainder(io.steerMotorDeg(m) - deg, 360));
    if (seedTries[m] > 0 && off <= AGREE_DEG && !io.absoluteReadIssue(m)) {
      guard.log(now, steerName[m] + " restarted: its position was set from the pod's absolute encoder again.");
      seedAtS[m] = Double.NaN;
      return;
    }
    if (seedTries[m] >= TRIES) {
      seedAtS[m] = Double.NaN;
      guard.alert(now, steerName[m] + " restarted and its position doesn't match the pod's absolute encoder: the pod"
          + " may point the wrong way. Restart the robot code.");
      return;
    }
    boolean still = Math.abs(Math.IEEEremainder(deg - lastDeg[m], 360)) < STILL_DEG;  // false for its first look
    lastDeg[m] = deg;
    if (io.absoluteReadIssue(m)) {
      seedTries[m]++;
      seedAtS[m] = now + SETTLE_S;  // no absolute reading to set it from: YAGSL is giving the motor's own
    } else if (still || now - steerSeenS[m] > STILL_WAIT_S) {
      seedTries[m]++;
      // Nothing to set on a pod that steers on its absolute encoder: that one lost nothing.
      seedAtS[m] = io.seedSteer(m) ? now + SEED_WAIT_S : Double.NaN;
    }
  }

  private void mechanism(TunableSystem s, double now, String blocked) {
    for (int k = 0; k < s.motors.size(); k++) {
      double at = lastReset(s.motors.get(k));
      if (at > s.restartSeenS && !guard.motor(s.motors.get(k)).channel.follower()) {
        s.restartSeenS = at;
        s.controllerRestarted();
        if (!s.live.isEmpty()) {
          s.resendAtS = now + SETTLE_S;
        }
      }
    }
    if (now >= s.resendAtS && blocked == null) {
      s.resendAtS = Double.NaN;
      String wrong = s.resendGains();
      if (wrong.isEmpty()) {
        guard.log(now, s.name + "'s controller restarted, so its gains were sent to it again.");
      } else {
        guard.alert(now, s.name + "'s controller restarted and didn't take its gains again (" + wrong
            + "): it runs the ones saved in it. Restart the robot code.");
      }
    }
  }
}
