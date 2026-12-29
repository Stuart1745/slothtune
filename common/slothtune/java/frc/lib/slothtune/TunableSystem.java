package frc.lib.slothtune;

import com.revrobotics.PersistMode;
import com.revrobotics.ResetMode;
import com.revrobotics.spark.SparkBase;
import com.revrobotics.spark.SparkBase.ControlType;
import com.revrobotics.spark.SparkFlex;
import com.revrobotics.spark.SparkMax;
import com.revrobotics.spark.config.SparkBaseConfig;
import com.revrobotics.spark.config.SparkBaseConfigAccessor;
import com.revrobotics.spark.config.SparkFlexConfig;
import com.revrobotics.spark.config.SparkMaxConfig;
import edu.wpi.first.math.util.Units;
import edu.wpi.first.wpilibj2.command.Subsystem;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.function.Consumer;
import java.util.function.DoubleConsumer;
import java.util.function.DoubleSupplier;
import java.util.function.Function;

/**
 * A mechanism the Systems tab can tune: a shooter's flywheel, an intake's pivot, an elevator. The
 * team's subsystem keeps its own control loop; it only tells the tool how to read the mechanism and
 * how to set its goal, so what gets tuned is exactly what runs in a match. Register one in the
 * subsystem, after {@link SlothTune#install}:
 *
 * <pre>
 *   tune.system("Intake pivot", TunableSystem.Kind.PIVOT)
 *       .units("motor rotations")
 *       .position(encoder::getPosition)
 *       .velocity(() -&gt; encoder.getVelocity() / 60)
 *       .goal(p -&gt; target = p)
 *       .stop(() -&gt; target = encoder.getPosition())
 *       .subsystem(this)
 *       .motors("Intake pivot")
 *       .sparkGains(pivotMotor);
 * </pre>
 *
 * <p>While a test runs the tool holds {@link #subsystem} (its default command stops) but its
 * {@code periodic()} keeps running, so a loop computed there keeps working. A position mechanism
 * is never tested until its limits are known: a person moves it by hand to both ends first (the
 * {@code system_limits} test), or slothtune.json's {@code "systems"} gives them.
 */
public final class TunableSystem {
  /** What kind of motion: a position mechanism needs limits before anything moves it. */
  public enum Kind {
    FLYWHEEL(false), ROLLER(false), PIVOT(true), ELEVATOR(true);

    final boolean positional;

    Kind(boolean positional) {
      this.positional = positional;
    }
  }

  /** A gain the tool may change live, never persisted: what reads it, what sets it, its range. */
  record Gain(String name, DoubleSupplier get, DoubleConsumer set, double min, double max) {}

  final String name;
  final Kind kind;
  String units = "";
  DoubleSupplier position = () -> Double.NaN;
  DoubleSupplier velocity = () -> Double.NaN;
  DoubleConsumer goal;
  Runnable stop;
  Subsystem subsystem;
  final List<String> motors = new ArrayList<>();
  final Map<String, Gain> gains = new LinkedHashMap<>();
  /** Limits in the mechanism's own units; NaN until known. Velocity in units per second. */
  volatile double min = Double.NaN;
  volatile double max = Double.NaN;
  double maxVelocity = Double.NaN;
  double maxAccel = Double.NaN;
  /** Where the limits came from: "slothtune.json", or "moved by hand" this session. */
  String limitsFrom = "";
  /** Its position reading survives a power cycle (an absolute encoder), so it never needs homing. */
  boolean absolute;
  /**
   * Whether its position this boot is known to line up with its limits. A relative encoder starts
   * wherever the mechanism was at power-on: after a battery swap with it resting somewhere else, the
   * saved limits would sit in the wrong place, and so would the past-a-limit stop that uses them.
   * True for an absolute sensor, limits moved by hand this boot, or a person homing it
   * ({@code system_home}). {@link SlothTune#system} starts a real robot's mechanisms unhomed (not
   * the simulator's); one made directly, in the tests, starts homed.
   */
  volatile boolean homed = true;
  /** Its controller restarted since it was homed, and its encoder started again from zero (decision 616). */
  private volatile boolean restarted;
  /** When one of its controllers last restarted, and when its gains are to be sent again (NaN: not). */
  double restartSeenS = Double.NEGATIVE_INFINITY;
  double resendAtS = Double.NaN;
  /** The gains sent since the code started, none saved in its SPARK: a restart loses them (decision 617). */
  final Map<String, Double> live = new LinkedHashMap<>();
  /** How far homing shifted its saved limits this boot, in its units; 0 when it hasn't. */
  volatile double homeShift;
  /** The goal last set, for the laptop's live view; NaN until one is. */
  volatile double lastGoal = Double.NaN;
  /** Gains saved in slothtune.json (the Systems tab's Save), applied as each is declared. */
  Map<String, Double> saved = Map.of();
  /** Decision 296: its model saved in slothtune.json (Systems, Save the model); empty until saved. */
  Map<String, Double> model = Map.of();
  /** When that model was measured, as saved; "" when unknown. */
  String modelMeasured = "";
  /** Decision 409: the volts that hold it across its travel (Systems tab, Shape and limits); null until saved. */
  HoldTable gravity;
  /** Decision 410: how far it may go at each position of another mechanism; null until saved. */
  LimitTable keepout;
  /** The code's other mechanisms by name, for a table that goes by one's position; null for one it hasn't. */
  Function<String, TunableSystem> others = n -> null;
  /** Where a line about a saved gain goes: the robot's startup report. */
  Consumer<String> report = line -> {};
  /** The SPARK whose closed loop {@link #sparkGains} tunes; null when the code tunes its own loop. */
  SparkBase spark;
  /**
   * The closed-loop mode the code last ran that SPARK in ("Position", "MAXMotionPosition",
   * "Velocity", ...): REV applies kV and kA only in some, so the tuner computes for this one.
   * Empty until seen; a test that runs the motor itself doesn't change it.
   */
  volatile String control = "";
  /** The mode the code says it runs its SPARK in ({@link #control(ControlType)}); null when it doesn't say. */
  ControlType declared;

  TunableSystem(String name, Kind kind) {
    this.name = name;
    this.kind = kind;
  }

  /** The units the mechanism's position (or speed, for a flywheel) is read in: "RPM", "degrees". */
  public TunableSystem units(String units) {
    this.units = units;
    return this;
  }

  /** Where it is now, in its units. Needed for a pivot or elevator. */
  public TunableSystem position(DoubleSupplier position) {
    this.position = position;
    return this;
  }

  /** How fast it is moving: units per second, or for a flywheel its speed in its units. */
  public TunableSystem velocity(DoubleSupplier velocity) {
    this.velocity = velocity;
    return this;
  }

  /** Sets its goal through the subsystem's own loop: a position, or for a flywheel a speed. */
  public TunableSystem goal(DoubleConsumer goal) {
    this.goal = v -> {
      lastGoal = v;
      goal.accept(v);
    };
    return this;
  }

  /** What stopping means for it: a pivot holds where it is, a flywheel coasts down. */
  public TunableSystem stop(Runnable stop) {
    this.stop = stop;
    return this;
  }

  /**
   * Its position reading is absolute: it reads the same place after a power cycle (a through-bore
   * or other absolute encoder, a string potentiometer). It then never needs homing before a test.
   */
  public TunableSystem absolute() {
    absolute = true;
    homed = true;
    return this;
  }

  /** The subsystem that owns it, held while a test runs. */
  public TunableSystem subsystem(Subsystem subsystem) {
    this.subsystem = subsystem;
    return this;
  }

  /** Its motors, by the names the motor guard watches them under: their current is recorded. */
  public TunableSystem motors(String... names) {
    motors.addAll(List.of(names));
    return this;
  }

  /**
   * A gain the tool may change live (never saved to the controller): its value, setter and range.
   * A value for it in slothtune.json's {@code systems.<name>.gains} (the Systems tab's Save) is set
   * here, as the robot starts, and said in the startup report; one outside the range is skipped.
   */
  public TunableSystem gain(String name, DoubleSupplier get, DoubleConsumer set, double min, double max) {
    gains.put(name, new Gain(name, get, set, min, max));
    Double v = saved.get(name);
    if (v != null) {
      if ((Double.isNaN(min) || v >= min) && (Double.isNaN(max) || v <= max)) {
        set.accept(v);
        live.put(name, v);
        report.accept(String.format(Locale.ROOT, "%s: %s %s from slothtune.json", this.name, name, num(v)));
      } else {
        report.accept(String.format(Locale.ROOT, "%s: %s %s in slothtune.json is outside %s to %s, so not applied",
            this.name, name, num(v), num(min), num(max)));
      }
    }
    return this;
  }

  /**
   * Decision 296: one constant of its model, as the Systems tab measured it and saved it to
   * slothtune.json's {@code systems.<name>.model}, or {@code fallback} when none is saved. The keys:
   * {@code kS}, {@code kV}, {@code kA}, {@code kG} (volts, in the code's own units), {@code offsetRad}
   * (where an arm is level), {@code delayS} (its speed reading's lag), {@code r2} and {@code volts}.
   * For a feedforward built from it: {@code new ArmFeedforward(s.model("kS", 0), s.model("kG", 0),
   * s.model("kV", 0), s.model("kA", 0))}.
   */
  public double model(String key, double fallback) {
    Double v = model.get(key);
    return v == null ? fallback : v;
  }

  /** Whether slothtune.json holds a measured model for it. */
  public boolean hasModel() {
    return !model.isEmpty();
  }

  /** Whether slothtune.json holds a table of the volts that hold it (Systems tab, Shape and limits). */
  public boolean hasGravityTable() {
    return gravity != null;
  }

  /**
   * Decisions 409, 413: the volts that hold it still at {@code reading} (its own units), from the
   * table the Systems tab's Shape and limits saved to slothtune.json's {@code systems.<name>.gravity}:
   * worked out from its shape before the first run, or measured on the robot. Add it to the loop's
   * output as the gravity feedforward in place of one kG or kCos: it follows a four-bar's changing
   * leverage, a continuous lift's steps, and whatever rides on the mechanism. When another
   * mechanism's position changes it (the elbow on this shoulder, the arm on this lift), that one's
   * position now is read from its own registration.
   *
   * <p>0 until a table is saved, so keep the code's own gain as the fallback:
   * {@code s.hasGravityTable() ? s.gravityVolts(angle) : kG * Math.cos(angle)}.
   */
  public double gravityVolts(double reading) {
    return gravity == null ? 0.0 : gravityVolts(reading, positionOf(gravity.with));
  }

  /**
   * As {@link #gravityVolts(double)}, with the other mechanism's reading given: for a goal being
   * planned, not where things are now.
   */
  public double gravityVolts(double reading, double otherReading) {
    if (gravity == null) {
      return 0.0;
    }
    double v = gravity.volts(reading, otherReading);
    return Double.isFinite(v) ? v : 0.0;  // never a NaN into a motor
  }

  /** Whether slothtune.json holds its limits by another mechanism's position (Shape and limits). */
  public boolean hasKeepout() {
    return keepout != null;
  }

  /**
   * Decision 410: the lowest reading the robot's keep-out zones allow it with the mechanism it shares
   * space with (the one its saved table goes by) at {@code otherReading}, never below its own lower
   * limit. NaN where nothing is allowed with the other one there. Its own lower limit when no table
   * is saved or {@code otherReading} isn't a number.
   */
  public double allowedMin(double otherReading) {
    if (keepout == null || Double.isNaN(otherReading)) {
      return min;
    }
    double lo = keepout.low(otherReading);
    return Double.isNaN(lo) || !Double.isFinite(min) ? lo : Math.max(min, lo);
  }

  /** As {@link #allowedMin}: the highest reading allowed, never above its own upper limit. */
  public double allowedMax(double otherReading) {
    if (keepout == null || Double.isNaN(otherReading)) {
      return max;
    }
    double hi = keepout.high(otherReading);
    return Double.isNaN(hi) || !Double.isFinite(max) ? hi : Math.min(max, hi);
  }

  /**
   * Whether the keep-out zones allow it at {@code reading} with the other mechanism at
   * {@code otherReading}. True when no table is saved or {@code otherReading} isn't a number: with
   * nothing to go by there is no opinion.
   */
  public boolean allowed(double reading, double otherReading) {
    if (keepout == null || Double.isNaN(otherReading)) {
      return true;
    }
    return reading >= keepout.low(otherReading) && reading <= keepout.high(otherReading);
  }

  /** As {@link #allowed(double, double)}, with the other mechanism where it is now. */
  public boolean allowed(double reading) {
    return keepout == null || allowed(reading, positionOf(keepout.with));
  }

  /**
   * A goal held inside what the keep-out zones allow with the other mechanism at
   * {@code otherReading}: the goal itself when it is allowed (or there is no table to go by), else
   * the nearest reading that is. Where nothing is allowed with the other one there,
   * {@code fallback}: where the mechanism is now is the usual choice (stay put).
   *
   * <p>The library never does this by itself. It warns on the dashboard when the mechanism is
   * outside its table, and its own tests will not start there; what a goal does is the code's call:
   * {@code goal = s.clampAllowed(wanted, lift.getPosition(), encoder.getPosition())}.
   */
  public double clampAllowed(double goal, double otherReading, double fallback) {
    if (keepout == null || Double.isNaN(otherReading)) {
      return goal;
    }
    double lo = keepout.low(otherReading);
    double hi = keepout.high(otherReading);
    if (Double.isNaN(lo) || Double.isNaN(hi)) {
      return fallback;
    }
    return Math.max(lo, Math.min(hi, goal));
  }

  /** As {@link #clampAllowed(double, double, double)}, with both mechanisms where they are now. */
  public double clampAllowed(double goal) {
    return keepout == null ? goal : clampAllowed(goal, positionOf(keepout.with), read(position));
  }

  /**
   * Where the mechanism a table goes by is now, from its own registration: NaN when the table goes
   * by none, the code doesn't register it, or it won't say.
   */
  double positionOf(String other) {
    TunableSystem o = other == null || other.isEmpty() ? null : others.apply(other);
    return o == null || o == this ? Double.NaN : read(o.position);
  }

  private static double read(DoubleSupplier s) {
    try {
      return s.getAsDouble();
    } catch (RuntimeException e) {
      return Double.NaN;
    }
  }

  /**
   * How far outside what the keep-out zones allow it is now, in its own units: 0 inside (and with no
   * table, or when either position can't be read), below 0 under the low end, above 0 over the high
   * one, positive infinity where nothing is allowed with the other mechanism where it is.
   */
  double outsideAllowed() {
    if (keepout == null) {
      return 0;
    }
    double other = positionOf(keepout.with);
    double p = read(position);
    if (Double.isNaN(other) || !Double.isFinite(p)) {
      return 0;
    }
    double lo = keepout.low(other);
    double hi = keepout.high(other);
    if (Double.isNaN(lo) || Double.isNaN(hi)) {
      return Double.POSITIVE_INFINITY;
    }
    return p < lo ? p - lo : p > hi ? p - hi : 0;
  }

  /**
   * Its lower limit for a test starting now: the saved one, raised to what the keep-out zones allow
   * with the other mechanism where it is. A test moves one mechanism, so the other stays there.
   */
  double lowNow() {
    double lo = keepout == null ? Double.NaN : keepout.low(positionOf(keepout.with));
    return Double.isNaN(lo) ? min : Math.max(min, lo);
  }

  /** As {@link #lowNow}: its upper limit for a test starting now. */
  double highNow() {
    double hi = keepout == null ? Double.NaN : keepout.high(positionOf(keepout.with));
    return Double.isNaN(hi) ? max : Math.min(max, hi);
  }

  /** Decision 456: which saved tables this system loaded, as {@link SlothTuneTopics#SYSTEMS_TABLES} lists them. */
  String tablesLoaded() {
    return tablesLoaded(gravity, keepout);
  }

  static String tablesLoaded(HoldTable gravity, LimitTable keepout) {
    StringBuilder out = new StringBuilder();
    if (gravity != null) {
      out.append("hold|").append("measured".equals(gravity.source) ? "measured" : "shape").append('|')
          .append(gravity.points()).append('|').append(gravity.with).append('|')
          .append(String.format(Locale.ROOT, "%.2f", gravity.sum()));
    }
    if (keepout != null) {
      if (out.length() > 0) {
        out.append(';');
      }
      out.append("limits|").append(keepout.with).append('|')
          .append(String.format(Locale.ROOT, "%.2f", keepout.sum()));
    }
    return out.toString();
  }

  /** Says at startup which saved tables it loaded, so a table the code isn't using yet is no secret. */
  void sayTables() {
    if (gravity != null) {
      report.accept(String.format(Locale.ROOT, "%s: holding volts from slothtune.json (%s, %d points%s)", name,
          "measured".equals(gravity.source) ? "measured on the robot" : "worked out from its shape",
          gravity.points(), gravity.with.isEmpty() ? "" : ", by " + gravity.with + "'s position"));
    }
    if (keepout != null) {
      report.accept(name + ": limits by " + keepout.with + "'s position from slothtune.json (the keep-out zones)");
    }
  }

  /** Its model's constants and when they were measured, for the laptop: "kS=0.12;kV=1.9|2026-12-10". */
  String modelText() {
    if (model.isEmpty()) {
      return "";
    }
    StringBuilder b = new StringBuilder();
    model.forEach((k, v) -> b.append(b.length() == 0 ? "" : ";").append(k).append('=').append(num(v)));
    return b.append('|').append(modelMeasured).toString();
  }

  private static String num(double v) {
    return String.format(Locale.ROOT, "%.6g", v).replaceAll("(\\.\\d*?)0+(e|$)", "$1$2").replace(".e", "e")
        .replaceAll("\\.$", "");
  }

  /**
   * The gains of a SPARK's own closed loop (slot 0): kP, kI, kD and its feedforward kS, kV, kA,
   * kG. Read back from the controller, set live and never persisted to it: at the next restart the
   * code's own values come back, then any saved in slothtune.json (see {@link #gain}).
   */
  public TunableSystem sparkGains(SparkBase spark) {
    this.spark = spark;
    SparkBaseConfigAccessor all = spark instanceof SparkFlex flex ? flex.configAccessor
        : ((SparkMax) spark).configAccessor;
    var a = all.closedLoop;
    // Wide: their size depends on the code's units (an elevator in meters wants a kP far above one in
    // motor rotations) and REV's kD and kI are per millisecond; the tuner keeps every change sane.
    sparkGain(spark, "kP", a::getP, (c, v) -> c.closedLoop.p(v), 0, 1000);
    sparkGain(spark, "kI", a::getI, (c, v) -> c.closedLoop.i(v), 0, 100);
    sparkGain(spark, "kD", a::getD, (c, v) -> c.closedLoop.d(v), 0, 100000);
    // The integral only counts within this much error (the loop's units; 0 is always): a speed loop's
    // integral would otherwise wind up for the whole of a spin-up and overshoot far past the goal.
    sparkGain(spark, "iZone", a::getIZone, (c, v) -> c.closedLoop.iZone(v), 0, 1e6);
    sparkGain(spark, "kS", a.feedForward::getkS, (c, v) -> c.closedLoop.feedForward.kS(v), 0, 4);
    sparkGain(spark, "kV", a.feedForward::getkV, (c, v) -> c.closedLoop.feedForward.kV(v), 0, 20);
    sparkGain(spark, "kA", a.feedForward::getkA, (c, v) -> c.closedLoop.feedForward.kA(v), 0, 20);
    sparkGain(spark, "kG", a.feedForward::getkG, (c, v) -> c.closedLoop.feedForward.kG(v), -12, 12);
    // An arm's gravity: volts at horizontal, scaled by the cosine of its angle (kCosRatio sets the units).
    sparkGain(spark, "kCos", a.feedForward::getkCos, (c, v) -> c.closedLoop.feedForward.kCos(v), -12, 12);
    // MAXMotion's profile: cruise speed and acceleration, in the SPARK's speed units (and per second).
    sparkGain(spark, "mmCruise", a.maxMotion::getCruiseVelocity, (c, v) -> c.closedLoop.maxMotion.cruiseVelocity(v), 0, 1e6);
    sparkGain(spark, "mmAccel", a.maxMotion::getMaxAcceleration, (c, v) -> c.closedLoop.maxMotion.maxAcceleration(v), 0, 1e7);
    // Voltage compensation: its output scaled to this many volts whatever the battery holds; 0 is off.
    sparkGain(spark, "vComp", () -> all.getVoltageCompensationEnabled() ? all.getVoltageCompensation() : 0,
        (c, v) -> {
          if (v > 0) {
            c.voltageCompensation(v);
          } else {
            c.disableVoltageCompensation();
          }
        }, 0, 13);
    // Its speed filter: a window of positions (ms), then an average of that many windows. A Flex's
    // built-in encoder is quadrature (windows every ms, overlapping: about (ms + depth) / 2 ms late);
    // a SPARK MAX's NEO is read by its hall sensors (windows end to end: about ms x depth / 2 late).
    if (spark instanceof SparkFlex) {
      sparkGain(spark, "velMs", () -> all.encoder.getQuadratureMeasurementPeriod(),
          (c, v) -> c.encoder.quadratureMeasurementPeriod((int) Math.round(v)), 1, 100);
      sparkGain(spark, "velDepth", () -> all.encoder.getQuadratureAverageDepth(),
          (c, v) -> c.encoder.quadratureAverageDepth((int) Math.round(v)), 1, 64);
    } else {
      sparkGain(spark, "velMs", () -> all.encoder.getUvwMeasurementPeriod(),
          (c, v) -> c.encoder.uvwMeasurementPeriod((int) Math.round(v)), 8, 64);
      sparkGain(spark, "velDepth", () -> all.encoder.getUvwAverageDepth(),
          (c, v) -> c.encoder.uvwAverageDepth(powerOfTwo(v)), 1, 8);
    }
    return this;
  }

  /** A hall sensor's average depth must be 1, 2, 4 or 8: the nearest. */
  static int powerOfTwo(double v) {
    int best = 1;
    for (int d : new int[] {1, 2, 4, 8}) {
      if (Math.abs(d - v) < Math.abs(best - v)) {
        best = d;
      }
    }
    return best;
  }

  /**
   * The closed-loop mode the code runs its SPARK in. Needed when the code gives {@code setSetpoint} a slot
   * or a feedforward: REVLib 2026 then never says which mode it is in (decision 520). Sloth Tune works out
   * the gains that mode uses, and the live watch judges its loop.
   */
  public TunableSystem control(ControlType type) {
    declared = type;
    return this;
  }

  /** The mode its SPARK is in: what the code said, else what REVLib remembers. */
  ControlType controlType() {
    return declared != null ? declared : spark.getClosedLoopController().getControlType();
  }

  /**
   * Its SPARK's own speed reading, in the units its kV is volts for (RPM, unless the code set a conversion factor):
   * the laptop measures how they compare with the code's before it offers a kV. NaN when the guard watches no such SPARK.
   */
  double sparkSpeed() {
    SparkChannel ch = SparkChannel.of(spark);
    return ch == null ? Double.NaN : ch.feedbackVelocity();
  }

  /**
   * What its SPARK is following now, in the SPARK's own units: the setpoint the code last gave it, or the
   * moving one of MAXMotion's own profile. A mechanism whose code moves its goal along a profile of its own
   * is behind a test's goal however well it is tuned; this says what it was really asked (decision 527).
   * NaN when it can't say.
   */
  double told() {
    if (spark == null) {
      return Double.NaN;
    }
    try {
      var loop = spark.getClosedLoopController();
      var type = controlType();
      return type != null && type.name().startsWith("kMAXMotionPosition")
          ? loop.getMAXMotionSetpointPosition() : loop.getSetpoint();
    } catch (RuntimeException e) {
      return Double.NaN;
    }
  }

  /**
   * Notes the mode the code runs its SPARK in. A closed loop,
   * once seen, stays: a shooter idles at duty cycle 0 between shots and runs its velocity loop when
   * it shoots, and the velocity loop is the one to tune. Open loop only until a closed loop is seen.
   */
  void noteControl() {
    if (spark == null) {
      return;
    }
    try {
      var t = controlType();
      if (t != null) {
        String name = t.name().replaceFirst("^k", "");
        boolean open = name.equals("DutyCycle") || name.equals("Voltage");
        if (!open || control.isEmpty() || control.equals("DutyCycle") || control.equals("Voltage")) {
          control = name;
        }
      }
    } catch (RuntimeException e) {
      // It won't say: keep what was seen.
    }
  }

  private interface ConfigEdit {
    void edit(SparkBaseConfig c, double v);
  }

  private void sparkGain(SparkBase spark, String name, DoubleSupplier get, ConfigEdit edit, double min, double max) {
    gain(name, get, v -> {
      SparkBaseConfig c = spark instanceof SparkFlex ? new SparkFlexConfig() : new SparkMaxConfig();
      edit.edit(c, v);
      spark.configure(c, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters);
      SparkChannel.note(spark, name, v);
    }, min, max);
  }

  /**
   * Limits from a person moving it by hand, or from slothtune.json. Moved by hand, they are in this
   * boot's encoder readings, so it counts as homed.
   */
  void setLimits(double lo, double hi, String from) {
    min = Math.min(lo, hi);
    max = Math.max(lo, hi);
    limitsFrom = from;
    if ("moved by hand".equals(from)) {
      homed = true;
      restarted = false;
      homeShift = 0;
    }
  }

  boolean hasLimits() {
    return Double.isFinite(min) && Double.isFinite(max) && max > min;
  }

  /** Why a test may not move it yet, or null: a pivot or elevator needs its limits, then homing. */
  String notReady() {
    if (!kind.positional) {
      return null;
    }
    if (!hasLimits()) {
      return "Set the limits of " + name + " first: move it by hand to both ends (Systems tab, Limits).";
    }
    if (!homed) {
      if (restarted) {
        return "Home " + name + " first: its controller lost power and restarted, so its encoder started again from zero"
            + " and its limits may be in the wrong place. Check that controller's power leads and breaker. Then move it by"
            + " hand to one of its ends and press Home it (Systems tab, Limits).";
      }
      return "Home " + name + " first: its encoder starts wherever it was when the robot was turned on, so "
          + "its saved limits may be in the wrong place. Move it by hand to one of its ends and press Home it "
          + "(Systems tab, Limits), or set its limits again.";
    }
    // Decision 533: started from out here a test stopped at once and said it "went past its limits", and nothing had moved.
    double p = read(position);
    double slack = SystemStepProcedure.OVERRUN * (max - min);
    if (Double.isFinite(p) && (p < min - slack || p > max + slack)) {
      return String.format(Locale.ROOT, "%s reads %.3f %s, outside its limits (%.3f to %.3f). If it really is past its "
          + "end, move it back by hand. If it isn't, %s. If the reading is right and the limits are wrong, set them by "
          + "hand (Systems tab, Limits).", name, shown(p), shownUnits(), shown(min), shown(max),
          absolute ? "its encoder's zero is wrong or was lost (a factory reset clears it): set its zero offset again"
              : "it was homed at the wrong end or its encoder slipped: set its limits by hand again");
    }
    // Decision 410: a test never starts from inside a keep-out zone.
    double out = outsideAllowed();
    if (out == Double.POSITIVE_INFINITY) {
      return name + " has nowhere clear of the keep-out zones with " + keepout.with + " where it is: move "
          + keepout.with + " first (Systems tab, Shape and limits shows which positions go together).";
    }
    if (Math.abs(out) > ModuleWatch.PAST_FRACTION * (max - min)) {
      double other = positionOf(keepout.with);
      return String.format(Locale.ROOT, "%s is inside a keep-out zone: with %s where it is, it may be from %.3f to "
          + "%.3f %s (Systems tab, Shape and limits). Move it clear by hand first.", name, keepout.with,
          shown(keepout.low(other)), shown(keepout.high(other)), shownUnits());
    }
    return null;
  }

  /**
   * Homed: it sits at its lower ({@code atMax} false) or upper end now, reading {@code reading}. The
   * saved limits move by the difference, into this boot's encoder readings; the encoder itself, and
   * the team's own code, are left alone.
   */
  @SuppressWarnings("NonAtomicVolatileUpdate") // Single writer: only the robot loop writes this; the sampler and dashboards only read it, so the update can't be lost.
  void home(boolean atMax, double reading) {
    double shift = reading - (atMax ? max : min);
    min += shift;
    max += shift;
    homeShift += shift;
    homed = true;
    restarted = false;
  }

  /**
   * One of its controllers lost power and restarted: a relative encoder reads zero wherever it is now,
   * so its limits don't line up any more. (An encoder in the roboRIO kept its place, and homing again
   * then shifts nothing.)
   */
  void controllerRestarted() {
    if (kind.positional && !absolute) {
      homed = false;
      restarted = true;
    }
  }

  /** Whether its controller restarted and it hasn't been homed since. */
  boolean restarted() {
    return restarted;
  }

  /** Sends the gains tried since the code started again: "" when all were taken, else what wasn't. */
  String resendGains() {
    java.util.List<String> wrong = new ArrayList<>();
    for (Map.Entry<String, Double> e : live.entrySet()) {
      try {
        gains.get(e.getKey()).set().accept(e.getValue());
      } catch (RuntimeException ex) {
        wrong.add(e.getKey() + ": " + ex.getMessage());
      }
    }
    return String.join("; ", wrong);
  }

  /**
   * The unit a person reads this mechanism's numbers in: the team's (inches, ft/s, degrees,
   * pounds, foot-pounds) for one read in meters, radians, kilograms or newton-meters, its own
   * otherwise (RPM, motor rotations, degrees). Only the words convert: its goal, limits and every
   * recorded number stay in its own units. tools/slothtune/units.py's system_unit is the laptop's
   * twin of this.
   */
  String shownUnits() {
    return shownUnit().label();
  }

  /** A value in its own units (or its units per second), in {@link #shownUnits()}. */
  double shown(double v) {
    return v * shownUnit().factor();
  }

  private record Shown(String label, double factor) {}

  private Shown shownUnit() {
    String u = units == null ? "" : units.trim().toLowerCase(Locale.ROOT);
    return switch (u) {
      case "m", "meter", "meters", "metre", "metres" -> new Shown("in", Units.metersToInches(1));
      case "m/s", "mps", "meters per second" -> new Shown("ft/s", Units.metersToFeet(1));
      case "cm", "centimeters" -> new Shown("in", Units.metersToInches(0.01));
      case "mm", "millimeters" -> new Shown("in", Units.metersToInches(0.001));
      case "rad", "radian", "radians" -> new Shown("deg", Units.radiansToDegrees(1));
      case "rad/s", "radians per second" -> new Shown("deg/s", Units.radiansToDegrees(1));
      case "kg", "kilograms" -> new Shown("lb", Units.kilogramsToLbs(1));
      case "nm", "n*m", "n-m", "n\u00b7m", "newton meters" -> new Shown("ft-lb", 1 / 1.3558179483);
      default -> new Shown(units == null ? "" : units, 1);
    };
  }

  /** Applies {@code each} to every gain; for tests. */
  void forEachGain(Consumer<Gain> each) {
    gains.values().forEach(each);
  }
}
