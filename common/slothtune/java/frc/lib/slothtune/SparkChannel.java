package frc.lib.slothtune;

import com.revrobotics.PersistMode;
import com.revrobotics.REVLibError;
import com.revrobotics.ResetMode;
import com.revrobotics.spark.SparkBase;
import com.revrobotics.spark.SparkFlex;
import com.revrobotics.spark.SparkMax;
import com.revrobotics.spark.config.SparkBaseConfig;
import com.revrobotics.spark.config.SparkBaseConfigAccessor;
import com.revrobotics.spark.config.SparkFlexConfig;
import com.revrobotics.spark.config.SparkMaxConfig;
import java.util.ArrayList;
import java.util.List;

/**
 * A REV SPARK MAX or SPARK Flex, as the {@link MotorGuard} sees it.
 *
 * <p>Reads the controller's current limits once, at construction, and puts exactly those back when
 * a motor cools down - including a separate free-speed limit, if the robot code set one. Lowered
 * limits are sent with {@link PersistMode#kNoPersistParameters}, so a reboot always restores what
 * the code asked for.
 *
 * <p>In simulation the SPARK reads zero current and no temperature, so every reading is reported
 * as unknown rather than as a healthy zero.
 */
public final class SparkChannel implements MotorGuard.MotorChannel {
  private final SparkBase spark;
  private final boolean simulation;
  private final int stallLimitA;
  private final int freeLimitA;
  private final int limitRpm;
  private final double positionFactor;
  /**
   * Decision 433: its ten status frames' periods, ms, status 0 first; which of them are known (read
   * at startup, or set by this library since: the rest are REVLib's documented defaults); and which
   * are switched always on. Changed only under this object's lock.
   */
  private final int[] frameMs = CanFrames.defaults();
  private final boolean[] frameKnown = new boolean[CanFrames.FRAMES];
  private final boolean[] frameAlwaysOn = new boolean[CanFrames.FRAMES];
  private volatile String framePeriods = "";
  /** Decision 437: what it remembered from before the code started; null in simulation. */
  private final StickyLog.Boot boot;
  private volatile String bootReport = "";
  /** Its settings ("name=value;..."): read at startup, then each live change, listed under "live". */
  private volatile String settings;
  private final java.util.Map<String, String> settingsMap;
  private final java.util.Set<String> live = new java.util.LinkedHashSet<>();
  /** Every SPARK the guard watches, to record a live change on the right one. */
  private static final java.util.Map<SparkBase, SparkChannel> BY_SPARK =
      java.util.Collections.synchronizedMap(new java.util.WeakHashMap<>());
  private final String model;
  private final String firmware;
  /** Whether it follows another SPARK: tests drive the leader only. */
  private final boolean follower;
  /** Its closed loop's sensor: position and velocity, in the units its gains use. */
  private final java.util.function.DoubleSupplier feedbackPos;
  private final java.util.function.DoubleSupplier feedbackVel;
  /** The largest allowed closed-loop error its slots were given at startup, its units; 0 for none. */
  private final double allowedError;

  public SparkChannel(SparkBase spark, boolean simulation) {
    this.spark = spark;
    this.simulation = simulation;
    SparkBaseConfigAccessor a = accessor(spark);
    int stall = 0;
    int free = 0;
    int rpm = 20000;
    double factor = 1;
    if (a != null && !simulation) {
      stall = a.getSmartCurrentLimit();
      free = a.getSmartCurrentFreeLimit();
      rpm = a.getSmartCurrentRPMLimit();
      factor = a.encoder.getPositionConversionFactor();
    }
    this.stallLimitA = stall;
    this.freeLimitA = free;
    this.limitRpm = rpm;
    this.positionFactor = factor;
    // What it remembers from before the robot code started - a brownout in the last match, a CAN
    // fault - is evidence worth keeping. Record it, then clear, so anything new means "since now".
    // Decision 437: only once its fault frame (status 1, every 250 ms) is in. Read before that, the
    // words are still zero, and the clear would wipe what it remembered before anything saw it: such
    // a SPARK is read and cleared the first time the motor guard finds the frame in (resetSeen).
    this.boot = simulation ? null : new StickyLog.Boot(new StickyLog.Boot.Device() {
      @Override
      public boolean frameHeard() {
        return spark.getPeriodicStatus1() != null;
      }

      @Override
      public int stickyFaults() {
        return spark.getStickyFaults().rawBits;
      }

      @Override
      public int stickyWarnings() {
        return spark.getStickyWarnings().rawBits;
      }

      @Override
      public void clear() {
        spark.clearFaults();
      }
    });
    settleBoot();
    this.settingsMap = readSettings(a, () -> spark.getLastError() != com.revrobotics.REVLibError.kOk);
    this.settings = join(settingsMap, live);
    String err = settingsMap.get("allowedErr");
    this.allowedError = err == null ? 0 : Double.parseDouble(err);
    BY_SPARK.put(spark, this);
    boolean follows = settingsMap.containsKey("follows");
    try {
      follows = spark.isFollower();
    } catch (RuntimeException e) {
      // It won't say: the configured leader stands.
    }
    this.follower = follows;
    java.util.function.DoubleSupplier[] fb = feedback(spark, settingsMap.get("sensor"));
    this.feedbackPos = fb[0];
    this.feedbackVel = fb[1];
    this.model = simulation ? "" : detectModel(spark);
    String fw = "";
    if (!simulation) {
      try {
        fw = spark.getFirmwareString();
      } catch (RuntimeException e) {
        fw = "";
      }
    }
    this.firmware = fw == null ? "" : fw;
    readFrames(a);
    // Decision 437: a second look, now that the settings above have been read (tens of milliseconds
    // in which its fault frame may have come in).
    settleBoot();
  }

  /**
   * Decision 433: reads how often it sends each status frame, once, here at startup: one parameter
   * for each frame's period and one for the always-on switch of frames 3 to 9 (the motor guard reads
   * the signals of 0 to 2 itself, so those are sent anyway). A SPARK that doesn't answer the first
   * read is asked nothing more, and gets REVLib's documented defaults, marked as such.
   */
  private synchronized void readFrames(SparkBaseConfigAccessor a) {
    if (a != null) {
      try {
        var s = a.signals;
        int[] ms = new int[CanFrames.FRAMES];
        ms[0] = s.getAppliedOutputPeriodMs();
        if (ms[0] > 0) {
          ms[1] = s.getFaultsPeriodMs();
          ms[2] = s.getPrimaryEncoderPositionPeriodMs();
          ms[3] = s.getAnalogVoltagePeriodMs();
          ms[4] = s.getExternalOrAltEncoderPositionPeriodMs();
          ms[5] = s.getAbsoluteEncoderPositionPeriodMs();
          ms[6] = s.getDutyCyclePeriodMs();
          ms[7] = s.getIAccumulationPeriodMs();
          ms[8] = s.getSetpointPeriodMs();
          ms[9] = s.getMAXMotionSetpointPositionPeriodMs();
          boolean[] on = new boolean[CanFrames.FRAMES];
          on[3] = s.getAnalogVoltageAlwaysOn();
          on[4] = s.getExternalOrAltEncoderPositionAlwaysOn();
          on[5] = s.getAbsoluteEncoderPositionAlwaysOn();
          on[6] = s.getDutyCyclePeriodAlwaysOn();
          on[7] = s.getIAccumulationAlwaysOn();
          on[8] = s.getSetpointAlwaysOn();
          on[9] = s.getMAXMotionSetpointPositionAlwaysOn();
          for (int f = 0; f < CanFrames.FRAMES; f++) {
            frameMs[f] = ms[f];
            frameKnown[f] = true;
            frameAlwaysOn[f] = on[f];
          }
        }
      } catch (RuntimeException e) {
        // It won't say: REVLib's documented defaults stand, marked as defaults.
      }
    }
    framePeriods = CanFrames.periods(frameMs, frameKnown, frameAlwaysOn);
  }

  @Override
  public String framePeriods() {
    return framePeriods;
  }

  @Override
  public synchronized double statusPeriodS() {
    return frameKnown[0] ? frameMs[0] / 1000.0 : Double.NaN;
  }

  /**
   * Decision 433: this library just set some of this SPARK's status frame periods: pairs of frame
   * number (0-9) and milliseconds. A SPARK the guard doesn't watch is ignored.
   */
  static void noteFrames(SparkBase spark, int... frameThenMs) {
    SparkChannel ch = of(spark);
    if (ch != null) {
      ch.setFrames(frameThenMs);
    }
  }

  private synchronized void setFrames(int... frameThenMs) {
    for (int i = 0; i + 1 < frameThenMs.length; i += 2) {
      int f = frameThenMs[i];
      if (f >= 0 && f < CanFrames.FRAMES) {
        frameMs[f] = frameThenMs[i + 1];
        frameKnown[f] = true;
      }
    }
    framePeriods = CanFrames.periods(frameMs, frameKnown, frameAlwaysOn);
  }

  /** Decision 433: this library just switched one of this SPARK's status frames always on, or back. */
  static void noteFrameAlwaysOn(SparkBase spark, int frame, boolean on) {
    SparkChannel ch = of(spark);
    if (ch != null && frame >= 0 && frame < CanFrames.FRAMES) {
      synchronized (ch) {
        ch.frameAlwaysOn[frame] = on;
        ch.framePeriods = CanFrames.periods(ch.frameMs, ch.frameKnown, ch.frameAlwaysOn);
      }
    }
  }

  /**
   * What the controller says it is, asked over CAN. REVLib knows (it queries the device) but keeps
   * the method package-private, so it is reached by reflection; if that ever fails, the answer is
   * just "unknown".
   */
  static String detectModel(SparkBase spark) {
    try {
      java.lang.reflect.Method m = SparkBase.class.getDeclaredMethod("getSparkModel");
      m.setAccessible(true);
      Object v = m.invoke(spark);
      String s = String.valueOf(v);
      return s.equals("SparkMax") ? "SPARK MAX" : s.equals("SparkFlex") ? "SPARK Flex" : "";
    } catch (ReflectiveOperationException | RuntimeException e) {
      return "";
    }
  }

  @Override
  public String controllerModel() {
    return model;
  }

  @Override
  public String controllerClass() {
    return spark instanceof com.revrobotics.spark.SparkFlex ? "SPARK Flex" : "SPARK MAX";
  }

  @Override
  public String firmware() {
    return firmware;
  }

  /**
   * Sticky faults it carried when the robot code started, before they were cleared; empty when it
   * had none, or while its fault frame hasn't arrived yet ({@link #bootPending}).
   */
  public String bootReport() {
    return bootReport;
  }

  /** Whether what it remembered from before the code started is still to be read (decision 437). */
  public boolean bootPending() {
    return boot != null && boot.pending();
  }

  @Override
  public long bootBits() {
    return boot == null ? StickyLog.UNKNOWN : boot.bits();
  }

  /** Reads and clears what it remembered, once its fault frame is in; the words, for the startup report. */
  private void settleBoot() {
    if (boot == null || !boot.settle() || boot.bits() == StickyLog.UNKNOWN) {
      return;
    }
    java.util.List<String> seen = new ArrayList<>();
    faults(new SparkBase.Faults(StickyLog.word(boot.bits(), 1)), seen);
    SparkBase.Warnings w = new SparkBase.Warnings(StickyLog.word(boot.bits(), 3));
    if (w.brownout) seen.add("low supply voltage");
    if (w.overcurrent) seen.add("overcurrent");
    if (w.sensor) seen.add("sensor warning");
    bootReport = String.join(", ", seen);
  }

  /**
   * Decision 431: the four words from its newest status 1 frame (faults and warnings, every 250 ms
   * unless the code set another period): REVLib hands back what it last received, so this asks the
   * SPARK nothing and can be up to that period old. Unknown once that frame has timed out
   * (decision 492).
   */
  @Override
  public long faultBits() {
    if (simulation || !faultFrameHeard()) {
      return StickyLog.UNKNOWN;
    }
    return StickyLog.pack(spark.getFaults().rawBits, spark.getStickyFaults().rawBits,
        spark.getWarnings().rawBits, spark.getStickyWarnings().rawBits);
  }

  @Override
  public String settings() {
    return settings;
  }

  @Override
  public boolean clearStickyFaults() {
    if (!simulation) {
      settleBoot();
      boot.giveUp();  // cleared by hand before its frame came: nothing is left to read
      spark.clearFaults();
      boot.cleared();
    }
    return true;
  }

  /**
   * Its settings, asked once at startup (each is a parameter read over CAN): idle mode, inversion,
   * current limits, ramp rate, slot 0's PID and feedforward, MAXMotion's cruise speed, acceleration
   * and allowed error. A value it won't give, or a zero for an optional one, is left out.
   *
   * <p>Decision 556: REVLib hands back a number whether or not the SPARK answered, and says which only
   * through its last error. The settings read with an error are listed under {@code unsure}, so a zero
   * that is an answer that never came isn't taken for the SPARK's setting.
   *
   * @param failed whether the last read ended in an error
   */
  static java.util.Map<String, String> readSettings(SparkBaseConfigAccessor a,
      java.util.function.BooleanSupplier failed) {
    Asked out = new Asked(failed);
    if (a == null) {
      return out;
    }
    out.failed();  // an error from before these reads is not theirs
    // REV's names start with a k (kBrake): "brake", "coast".
    put(out, "idle", () -> a.getIdleMode().name().replaceFirst("^k", "").toLowerCase(java.util.Locale.ROOT));
    put(out, "inverted", () -> a.getInverted() ? "yes" : "no");
    putNum(out, "stallA", () -> (double) a.getSmartCurrentLimit(), false);
    putNum(out, "freeA", () -> (double) a.getSmartCurrentFreeLimit(), true);
    putNum(out, "secondaryA", a::getSecondaryCurrentLimit, true);
    putNum(out, "rampS", a::getClosedLoopRampRate, true);
    putNum(out, "openRampS", a::getOpenLoopRampRate, true);
    putNum(out, "kP", a.closedLoop::getP, false);
    putNum(out, "kI", a.closedLoop::getI, false);
    putNum(out, "kD", a.closedLoop::getD, false);
    putNum(out, "iZone", a.closedLoop::getIZone, true);
    // How far from its setpoint the code calls it there (REV: "how much deviation from the setpoint
    // is tolerated"), the largest of its four slots: the robot's watch never flags inside it.
    putNum(out, "allowedErr", () -> {
      double most = 0;
      for (com.revrobotics.spark.ClosedLoopSlot slot : com.revrobotics.spark.ClosedLoopSlot.values()) {
        most = Math.max(most, a.closedLoop.getAllowedClosedLoopError(slot));
      }
      return most;
    }, true);
    putNum(out, "kS", a.closedLoop.feedForward::getkS, true);
    putNum(out, "kV", a.closedLoop.feedForward::getkV, true);
    putNum(out, "kA", a.closedLoop.feedForward::getkA, true);
    putNum(out, "kG", a.closedLoop.feedForward::getkG, true);
    putNum(out, "kCos", a.closedLoop.feedForward::getkCos, true);
    // kCos's angle: the sensor's position times this is the arm's rotations from level (REV).
    putNum(out, "kCosRatio", a.closedLoop.feedForward::getkCosRatio, true);
    putNum(out, "mmCruise", a.closedLoop.maxMotion::getCruiseVelocity, true);
    putNum(out, "mmAccel", a.closedLoop.maxMotion::getMaxAcceleration, true);
    putNum(out, "mmError", a.closedLoop.maxMotion::getAllowedProfileError, true);
    put(out, "sensor", () -> a.closedLoop.getFeedbackSensor().name().replaceFirst("^k", ""));
    // Decision 223: the attached absolute encoder's zero offset and scale, kept in the SPARK's flash.
    // An offset YAGSL pushed for absolute feedback stays there after a return to the motor encoder.
    putNum(out, "absZero", a.absoluteEncoder::getZeroOffset, true);
    putNum(out, "absFactor", a.absoluteEncoder::getPositionConversionFactor, true);
    // How its speed reading is filtered (each a window of positions, then an average of windows):
    // the hall sensor of a NEO on a SPARK MAX, and the quadrature encoders (a Vortex's own on a Flex).
    putNum(out, "uvwMs", () -> (double) a.encoder.getUvwMeasurementPeriod(), true);
    putNum(out, "uvwDepth", () -> (double) a.encoder.getUvwAverageDepth(), true);
    putNum(out, "quadMs", () -> (double) a.encoder.getQuadratureMeasurementPeriod(), true);
    putNum(out, "quadDepth", () -> (double) a.encoder.getQuadratureAverageDepth(), true);
    putNum(out, "follows", () -> (double) a.getFollowerModeLeaderId(), true);
    if (!out.unsure.isEmpty()) {
      out.put("unsure", String.join(",", out.unsure));
    }
    return out;
  }

  /** The settings read so far, and which of those reads ended in an error. */
  static final class Asked extends java.util.LinkedHashMap<String, String> {
    private static final long serialVersionUID = 1;
    private final transient java.util.function.BooleanSupplier failed;
    final java.util.List<String> unsure = new java.util.ArrayList<>();

    Asked(java.util.function.BooleanSupplier failed) {
      this.failed = failed;
    }

    boolean failed() {
      try {
        return failed.getAsBoolean();
      } catch (RuntimeException e) {
        return false;  // it won't say
      }
    }

    void read(String key) {
      if (failed()) {
        unsure.add(key);
      }
    }
  }

  /** The settings as published: each "name=value", then "live=" the names changed live. */
  static String join(java.util.Map<String, String> map, java.util.Set<String> live) {
    StringBuilder b = new StringBuilder();
    map.forEach((k, v) -> b.append(b.length() == 0 ? "" : ";").append(k).append('=').append(v));
    if (!live.isEmpty()) {
      b.append(b.length() == 0 ? "" : ";").append("live=").append(String.join(",", live));
    }
    return b.toString();
  }

  /** The largest allowed closed-loop error its slots were given at startup, its units; 0 for none. */
  double allowedError() {
    return allowedError;
  }

  /** The channel the motor guard reads this SPARK through; null when it watches no such SPARK. */
  static SparkChannel of(SparkBase spark) {
    return spark == null ? null : BY_SPARK.get(spark);
  }

  /**
   * A setting changed live on this SPARK (the Tune or Systems tab): recorded on its settings and
   * listed as live, so the laptop shows what it runs now, not only what it started with. Pairs of
   * name and value; a SPARK the guard doesn't watch is ignored.
   */
  public static void note(SparkBase spark, Object... nameValue) {
    SparkChannel ch = spark == null ? null : BY_SPARK.get(spark);
    if (ch == null) {
      return;
    }
    synchronized (ch) {
      for (int i = 0; i + 1 < nameValue.length; i += 2) {
        String k = String.valueOf(nameValue[i]);
        Object v = nameValue[i + 1];
        ch.settingsMap.put(k, v instanceof Number n ? num(n.doubleValue()) : String.valueOf(v));
        ch.live.add(k);
      }
      ch.settings = join(ch.settingsMap, ch.live);
    }
  }

  private static String num(double v) {
    return String.format(java.util.Locale.ROOT, "%.6g", v).replaceAll("(\\.\\d*?)0+(e|$)", "$1$2")
        .replace(".e", "e").replaceAll("\\.$", "");
  }

  static void put(Asked out, String key, java.util.function.Supplier<String> get) {
    try {
      String v = get.get();
      out.read(key);
      if (v != null && !v.isEmpty()) {
        out.put(key, v.replace(";", ",").replace("=", ":"));
      }
    } catch (RuntimeException e) {
      // This controller won't say: leave it out.
    }
  }

  static void putNum(Asked out, String key, java.util.function.DoubleSupplier get, boolean skipZero) {
    try {
      double v = get.getAsDouble();
      out.read(key);
      if (Double.isFinite(v) && !(skipZero && v == 0)) {
        out.put(key, num(v));
      }
    } catch (RuntimeException e) {
      // This controller won't say: leave it out.
    }
  }

  @Override
  public boolean canPresent() {
    // REVLib returns no status frame once none has arrived for 500 ms.
    return simulation || spark.getPeriodicStatus0() != null;
  }

  /**
   * Decision 492: whether its fault frame (status 1: faults and warnings) is in hand. REVLib stops
   * handing out a frame once none has arrived for 500 ms. That frame comes every 250 ms and status 0
   * far more often, so for a moment after a controller drops off the bus it still counts as there
   * while its fault frame has already timed out. What REVLib returns for a flag then is not the
   * controller's word: on 12-07 it read as the reset flag, and the motor check said a controller
   * had rebooted in the same instant REVLib said that frame had timed out. No flag is read without it.
   */
  private boolean faultFrameHeard() {
    return spark.getPeriodicStatus1() != null;
  }

  @Override
  public boolean resetSeen() {
    if (simulation) {
      return false;
    }
    if (boot.pending()) {
      // What it remembered from before the code started is read here, as soon as its frame is in.
      // Its own power-on is in there too: not a reboot to count.
      settleBoot();
      return false;
    }
    if (boot.quiet()) {
      // Just cleared: the fault frame in hand (every 250 ms) may still be the one from before, with
      // the flag set. A real reboot keeps its flag until it is cleared, so it is seen right after.
      return false;
    }
    return faultFrameHeard() && spark.hasStickyWarning() && spark.getStickyWarnings().hasReset;
  }

  @Override
  public void clearResetFlag() {
    if (!simulation) {
      spark.clearFaults();
      boot.cleared();
    }
  }

  @Override
  public boolean brownoutWarning() {
    return !simulation && faultFrameHeard() && spark.hasActiveWarning() && spark.getWarnings().brownout;
  }

  @Override
  public int canId() {
    return spark.getDeviceId();
  }

  private static SparkBaseConfigAccessor accessor(SparkBase s) {
    if (s instanceof SparkMax max) {
      return max.configAccessor;
    }
    if (s instanceof SparkFlex flex) {
      return flex.configAccessor;
    }
    return null;
  }

  @Override
  public boolean simulated() {
    return simulation;
  }

  @Override
  public double amps() {
    return simulation ? Double.NaN : spark.getOutputCurrent();
  }

  @Override
  public double tempC() {
    return simulation ? Double.NaN : spark.getMotorTemperature();
  }

  @Override
  public double busVolts() {
    return simulation ? Double.NaN : spark.getBusVoltage();
  }

  @Override
  public double appliedDuty() {
    return simulation ? Double.NaN : spark.getAppliedOutput();
  }

  @Override
  public double motorRotations() {
    if (simulation || positionFactor == 0) {
      return Double.NaN;
    }
    return spark.getEncoder().getPosition() / positionFactor;
  }

  @Override
  public String activeFaults() {
    if (simulation || !faultFrameHeard()) {
      return "";
    }
    List<String> out = new ArrayList<>();
    if (spark.hasActiveFault()) {
      faults(spark.getFaults(), out);
    }
    if (spark.hasActiveWarning()) {
      // Overcurrent and stall warnings are what a current limit doing its job looks like.
      SparkBase.Warnings w = spark.getWarnings();
      if (w.brownout) out.add("brownout");
      if (w.sensor) out.add("sensor warning");
      if (w.hasReset) out.add("controller reset");
      if (w.escEeprom || w.extEeprom) out.add("EEPROM warning");
    }
    return String.join(", ", out);
  }

  @Override
  public String stickyFaults() {
    if (simulation || !faultFrameHeard() || !spark.hasStickyFault()) {
      return "";
    }
    List<String> out = new ArrayList<>();
    faults(spark.getStickyFaults(), out);
    return String.join(", ", out);
  }

  private static void faults(SparkBase.Faults f, List<String> out) {
    if (f.sensor) out.add("sensor (encoder or hall cable)");
    if (f.motorType) out.add("motor type");
    if (f.temperature) out.add("over temperature");
    if (f.gateDriver) out.add("gate driver (a burnt phase or shorted motor lead)");
    if (f.can) out.add("CAN");
    if (f.escEeprom) out.add("EEPROM");
    if (f.firmware) out.add("firmware");
    if (f.other) out.add("other");
  }

  @Override
  public int configuredLimitA() {
    return stallLimitA;
  }

  @Override
  public Boolean coast() {
    SparkBaseConfigAccessor a = accessor(spark);
    if (simulation || a == null) {
      return null;
    }
    return a.getIdleMode() == SparkBaseConfig.IdleMode.kCoast;
  }

  @Override
  public boolean setCoast(boolean coast) {
    if (simulation) {
      return true;
    }
    SparkBaseConfig c = spark instanceof SparkFlex ? new SparkFlexConfig() : new SparkMaxConfig();
    c.idleMode(coast ? SparkBaseConfig.IdleMode.kCoast : SparkBaseConfig.IdleMode.kBrake);
    return spark.configure(c, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters) == REVLibError.kOk;
  }

  @Override
  public boolean testDuty(double duty) {
    spark.set(Math.max(-1, Math.min(1, duty)));
    return true;
  }

  @Override
  public boolean testVolts(double volts) {
    // Voltage control: the SPARK scales its output by its own supply, so the motor gets these volts
    // however the battery sags (until the battery is below them).
    spark.setVoltage(Math.max(-12, Math.min(12, volts)));
    return true;
  }

  @Override
  public boolean follower() {
    return follower;
  }

  @Override
  public double appliedVolts() {
    // REVLib's simulated SPARK keeps its output and supply up to date, so these read in simulation too.
    return spark.getAppliedOutput() * spark.getBusVoltage();
  }

  @Override
  public double feedbackPosition() {
    try {
      return feedbackPos.getAsDouble();
    } catch (RuntimeException e) {
      return Double.NaN;
    }
  }

  @Override
  public double feedbackVelocity() {
    try {
      return feedbackVel.getAsDouble();
    } catch (RuntimeException e) {
      return Double.NaN;
    }
  }

  /**
   * Its closed loop's sensor, as configured: the built-in encoder, an absolute encoder, or an
   * alternate (MAX) or external (Flex) encoder. Read through REVLib's own objects, so the
   * conversion factors and the velocity filter are the ones its gains see.
   */
  private static java.util.function.DoubleSupplier[] feedback(SparkBase spark, String sensor) {
    try {
      if ("AbsoluteEncoder".equals(sensor)) {
        var e = spark.getAbsoluteEncoder();
        return new java.util.function.DoubleSupplier[] {e::getPosition, e::getVelocity};
      }
      if ("AlternateOrExternalEncoder".equals(sensor)) {
        var e = spark instanceof SparkFlex flex ? flex.getExternalEncoder() : ((SparkMax) spark).getAlternateEncoder();
        return new java.util.function.DoubleSupplier[] {e::getPosition, e::getVelocity};
      }
      if (sensor == null || sensor.isEmpty() || "PrimaryEncoder".equals(sensor)) {
        var e = spark.getEncoder();
        return new java.util.function.DoubleSupplier[] {e::getPosition, e::getVelocity};
      }
      // An analog or detached sensor: not read here. The built-in encoder would be the wrong one, in the
      // wrong units, and gains worked out from it would be applied to the sensor the loop really reads.
      return new java.util.function.DoubleSupplier[] {() -> Double.NaN, () -> Double.NaN};
    } catch (RuntimeException e) {
      return new java.util.function.DoubleSupplier[] {() -> Double.NaN, () -> Double.NaN};
    }
  }

  /** What it sent before a test sped its signals up, to put back; null when not sped up. */
  private int[] savedSignals;

  @Override
  public synchronized boolean fastSignals(int ms) {
    if (simulation) {
      return true;
    }
    SparkBaseConfigAccessor a = accessor(spark);
    if (a == null) {
      return false;
    }
    int[] p;
    if (ms > 0) {
      if (savedSignals == null) {
        var s = a.signals;
        savedSignals = new int[] {s.getPrimaryEncoderPositionPeriodMs(), s.getPrimaryEncoderVelocityPeriodMs(),
            s.getAbsoluteEncoderPositionPeriodMs(), s.getAbsoluteEncoderVelocityPeriodMs(),
            s.getAppliedOutputPeriodMs(), s.getBusVoltagePeriodMs(), s.getOutputCurrentPeriodMs()};
      }
      boolean abs = "AbsoluteEncoder".equals(settingsMap.get("sensor"));
      p = new int[] {ms, ms, abs ? ms : savedSignals[2], abs ? ms : savedSignals[3], ms, ms, ms};
    } else if (savedSignals != null) {
      p = savedSignals;
      savedSignals = null;
    } else {
      return true;
    }
    SparkBaseConfig c = spark instanceof SparkFlex ? new SparkFlexConfig() : new SparkMaxConfig();
    c.signals.primaryEncoderPositionPeriodMs(p[0]).primaryEncoderVelocityPeriodMs(p[1])
        .absoluteEncoderPositionPeriodMs(p[2]).absoluteEncoderVelocityPeriodMs(p[3])
        .appliedOutputPeriodMs(p[4]).busVoltagePeriodMs(p[5]).outputCurrentPeriodMs(p[6]);
    boolean ok = spark.configure(c, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters)
        == REVLibError.kOk;
    if (ok) {
      // Decision 433: signals that share a frame take the shortest period given (REVLib).
      setFrames(2, Math.min(p[0], p[1]), 5, Math.min(p[2], p[3]), 0, Math.min(p[4], Math.min(p[5], p[6])));
    }
    return ok;
  }

  @Override
  public boolean setCurrentLimit(int amps) {
    if (simulation) {
      return true;
    }
    SparkBaseConfig cfg = spark instanceof SparkFlex ? new SparkFlexConfig() : new SparkMaxConfig();
    if (amps == stallLimitA) {
      cfg.smartCurrentLimit(stallLimitA, freeLimitA, limitRpm);
    } else {
      cfg.smartCurrentLimit(amps, freeLimitA == 0 ? 0 : Math.min(freeLimitA, amps), limitRpm);
    }
    return spark.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters)
        == REVLibError.kOk;
  }
}
