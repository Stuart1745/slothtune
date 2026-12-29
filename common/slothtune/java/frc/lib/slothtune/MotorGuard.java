package frc.lib.slothtune;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/**
 * Watches every registered motor for heat, stalls and failure, and steps in before one burns out.
 *
 * <p>Three independent judges, and the worst one wins:
 *
 * <ul>
 *   <li><b>Heat model</b> - winding heat estimated from current ({@link MotorKind}). The only judge
 *       fast enough for a NEO 550, whose sensor lags its windings by tens of seconds.
 *   <li><b>Sensor temperature</b> - the SPARK's reading, a slow second opinion.
 *   <li><b>Stall timer</b> - at the current limit with the shaft barely turning: what a jam or a
 *       wedged mechanism produces. Not applied to drive motors, which stall in every pushing
 *       match; the heat model judges those.
 * </ul>
 *
 * <p>Stages, applied only when the stage changes and never saved to flash: <b>WARN</b> reports it;
 * <b>DERATE</b> halves the current limit; <b>SHUTOFF</b> drops it to 2 A, which leaves the motor
 * effectively off. Stepping back down needs the temperature 10 &deg;C and the heat estimate 10
 * points below the threshold, and a stall timer that has run all the way back to zero, so a motor
 * does not flicker between stages. While derated, the lower limit is re-sent every two seconds:
 * YAGSL re-sends its own whole configuration at times (brake mode, flash saves), which would
 * silently put the full limit back.
 *
 * <p><b>Overrides</b> are for a match where losing the motor costs more than the motor: they hold a
 * motor at DERATE instead of SHUTOFF for at most {@value #MAX_OVERRIDE_S} seconds. They never lift
 * the stall timer, and never hold off a sensor 10 &deg;C past shutoff or a heat estimate past 95% -
 * beyond those the motor is being destroyed anyway.
 *
 * <p>It also reports failures it cannot fix: output with no current (unplugged power, an open
 * phase, a burnt winding), a temperature sensor reading nonsense, and controller faults.
 *
 * <p>Free of WPILib and REVLib, so it is tested on a laptop with fake motors.
 */
public final class MotorGuard {
  /** How worried to be. Order matters: later is worse, and {@code compareTo} ranks them. */
  public enum Stage {
    OK,
    WARN,
    DERATE,
    SHUTOFF
  }

  /** Everything the guard needs from one motor controller. NaN means "not known". */
  public interface MotorChannel {
    double amps();

    double tempC();

    /** Applied output, -1 to 1. */
    double appliedDuty();

    /** Motor shaft rotations, before any gearing or conversion factor. */
    double motorRotations();

    /** Active faults, comma separated; empty when healthy. */
    String activeFaults();

    /** Faults since the last clear, comma separated. */
    String stickyFaults();

    /**
     * Decision 431: its faults and warnings as the words it sends, in one number
     * ({@link StickyLog#pack}: faults, sticky faults, warnings, sticky warnings, 16 bits each);
     * {@link StickyLog#UNKNOWN} when it can't say. Must not ask the controller anything: the newest
     * status frame received is the answer.
     */
    default long faultBits() {
      return StickyLog.UNKNOWN;
    }

    /**
     * Decision 437: the sticky faults and warnings it still remembered when the robot code started,
     * packed as {@link #faultBits} (the two words for now left zero); {@link StickyLog#UNKNOWN}
     * when it wasn't heard, or can't say.
     */
    default long bootBits() {
      return StickyLog.UNKNOWN;
    }

    /**
     * Decision 433: how often it sends each of its ten periodic status frames, as
     * {@link CanFrames#periods} writes them; empty for a controller that can't say. Read at startup
     * and kept: this must never ask the controller anything.
     */
    default String framePeriods() {
      return "";
    }

    /** Its status 0 period, seconds (the frame the CAN listener hears); NaN when unknown. */
    default double statusPeriodS() {
      return Double.NaN;
    }

    /** The smart current limit configured when the guard starts, amps; 0 if unknown. */
    int configuredLimitA();

    /** Changes the smart current limit, never saved to flash. False if the controller refused. */
    boolean setCurrentLimit(int amps);

    /** Its idle mode now: true coast, false brake, null when it can't say. */
    default Boolean coast() {
      return null;
    }

    /** Coast (true) or brake, never persisted; false if it can't. For moving a mechanism by hand. */
    default boolean setCoast(boolean coast) {
      return false;
    }

    /**
     * Bring-up only ({@link MotorTestProcedure}, with the robot's code paused): runs this motor at a
     * duty cycle, -1 to 1, outside its subsystem. Returns false if this controller can't be run so.
     */
    default boolean testDuty(double duty) {
      return false;
    }

    /**
     * Identification only ({@link SystemIdProcedure}, with the robot's code paused): runs this motor
     * at {@code volts}, the controller itself holding them as its supply sags. False if it can't.
     */
    default boolean testVolts(double volts) {
      return false;
    }

    /**
     * Volts it is applying to the motor now (its output times its supply), for identification: unlike
     * {@link #appliedDuty} this reads the simulator's too, whose SPARK models its own output.
     */
    default double appliedVolts() {
      return appliedDuty() * busVolts();
    }

    /** Whether it follows another controller: a test drives the leader, never a follower. */
    default boolean follower() {
      return false;
    }

    /** Position as its own closed loop reads it (the units its gains use); NaN if unknown. */
    default double feedbackPosition() {
      return Double.NaN;
    }

    /** Velocity as its own closed loop reads it, filter and all; NaN if unknown. */
    default double feedbackVelocity() {
      return Double.NaN;
    }

    /**
     * Sends its position, speed, output, supply and current every {@code ms} while a test records
     * them, never persisted; {@code ms <= 0} puts back what it sent before. False if it can't.
     */
    default boolean fastSignals(int ms) {
      return false;
    }

    /**
     * The supply voltage at the controller's own terminals. Compared with the PDH's voltage under
     * load, it shows the resistance of that controller's power wiring: a loose connection shows up
     * as a sag only that controller sees.
     */
    default double busVolts() {
      return Double.NaN;
    }

    /** Whether the controller is being heard on the CAN bus right now. */
    default boolean canPresent() {
      return true;
    }

    /** Whether the controller has rebooted - lost power, however briefly - since the flag was cleared. */
    default boolean resetSeen() {
      return false;
    }

    default void clearResetFlag() {}

    /** Clears the faults the controller remembers (its sticky faults); false if it can't. */
    default boolean clearStickyFaults() {
      return false;
    }

    /**
     * Its settings as it reported them at startup, "name=value;..." (see
     * SlothTuneTopics.MOTORS_SETTINGS); empty when it can't say.
     */
    default String settings() {
      return "";
    }

    /** Whether the controller is warning of a low supply voltage right now. */
    default boolean brownoutWarning() {
      return false;
    }

    /** CAN ID, or -1 if unknown. */
    default int canId() {
      return -1;
    }

    /** What the controller itself says it is ("SPARK MAX", "SPARK Flex"); empty if it can't say. */
    default String controllerModel() {
      return "";
    }

    /** What the code created it as ("SPARK MAX", "SPARK Flex"); empty if unknown. */
    default String controllerClass() {
      return "";
    }

    /** The controller's firmware version; empty if unknown. */
    default String firmware() {
      return "";
    }

    /** True in simulation, where a controller has no real current or temperature to report. */
    default boolean simulated() {
      return false;
    }
  }

  /** One registered motor and what the guard knows about it. */
  public static final class Motor {
    public final String name;
    public final MotorKind kind;
    final MotorChannel channel;
    final boolean stallTimer;
    int baseLimitA;
    int activeLimitA;
    double riseC;
    double stallS;
    Stage stallLatch = Stage.OK;
    double noCurrentS;
    double lastRotations = Double.NaN;
    double rpm;
    double duty = Double.NaN;
    Stage stage = Stage.OK;
    String cause = "";
    String flags = "";
    String history = "";
    String codeIssue = "";
    boolean resendLimit;
    int derates;
    int shutoffs;
    double overrideUntilS = Double.NEGATIVE_INFINITY;
    double lastLimitSendS = Double.NEGATIVE_INFINITY;
    /** Holding a game piece at this many amps (HoldCurrent); 0 when not. */
    volatile int holdA;
    /** Decision 341: the brownout guard's cap, amps; 0 when it isn't trimming this motor. */
    int brownoutCapA;
    double tempC = Double.NaN;
    double amps = Double.NaN;
    double busVolts = Double.NaN;
    boolean present = true;
    int dropouts;
    double lastDropS = Double.NEGATIVE_INFINITY;
    int resets;
    double lastResetS = Double.NEGATIVE_INFINITY;
    int brownouts;
    boolean brownout;
    /** Decision 318: when its slow readings are next due (NaN: at the next update), and its offset. */
    double nextSlowS = Double.NaN;
    double slowPhaseS;
    /** Decision 431: its fault and warning words as last read ({@link MotorChannel#faultBits}). */
    long faultBits = StickyLog.UNKNOWN;

    Motor(String name, MotorKind kind, MotorChannel channel, boolean stallTimer) {
      this.name = name;
      this.kind = kind;
      this.channel = channel;
      this.stallTimer = stallTimer;
    }

    /**
     * Holds a game piece: its limit drops to {@code amps} and the stall timer rests (a hold is a
     * stall on purpose), while the heat rules still apply and halve it when hot. 0 ends it.
     */
    public void hold(int amps) {
      holdA = Math.max(0, amps);
    }

    /** Ends a hold: the normal limit comes back. */
    public void release() {
      holdA = 0;
    }

    /** The hold's amps, 0 when it isn't holding. */
    public int holdAmps() {
      return holdA;
    }

    /** Estimated winding heat as a fraction of what burns it out: 0 cold, 1 failing. */
    public double heatFraction() {
      return riseC / MotorKind.FAILURE_RISE_C;
    }

    public Stage stage() {
      return stage;
    }

    /** Why it is at its stage, e.g. {@code "heat estimate 74%"}; empty when OK. */
    public String cause() {
      return cause;
    }

    /**
     * Failures happening now that the guard cannot fix, e.g. an unplugged motor; empty when none.
     * These are red on every screen: red means broken now.
     */
    public String flags() {
      return flags;
    }

    /**
     * Faults the controller latched earlier that are no longer active, e.g. {@code "faults since
     * last cleared: sensor"}; empty when none. Amber: worth a look after the match, not a failure.
     */
    public String history() {
      return history;
    }

    /**
     * A mismatch only a programmer can fix, e.g. the code created the wrong controller class; empty
     * when none. Info on the dashboard: nothing the drive team can do at the cart.
     */
    public String codeIssue() {
      return codeIssue;
    }

    /** Cut off for a stall: it comes back once nothing is pushing it into the jam. */
    public boolean stalledOff() {
      return stage == Stage.SHUTOFF && stallLatch == Stage.SHUTOFF;
    }

    /** Times it was halved for heat since the robot code started. */
    public int derates() {
      return derates;
    }

    /** Times it was cut off for heat (or a stall) since the robot code started. */
    public int shutoffs() {
      return shutoffs;
    }

    public double tempC() {
      return tempC;
    }

    public double amps() {
      return amps;
    }

    /** Motor speed, rpm, from its encoder (NaN until two readings). */
    public double rpm() {
      return rpm;
    }

    /** Volts the controller is applying to the motor now: its output times its supply. */
    public double appliedVolts() {
      return duty * busVolts;
    }

    /** Whether it is heard on the CAN bus now. */
    public boolean present() {
      return present;
    }

    /** Times it has dropped off the CAN bus since the robot code started. */
    public int dropouts() {
      return dropouts;
    }

    public double lastDropS() {
      return lastDropS;
    }

    /** Times it has rebooted - lost power - since the robot code started. */
    public int resets() {
      return resets;
    }

    public double lastResetS() {
      return lastResetS;
    }

    /** Times it has warned of a low supply voltage. */
    public int brownouts() {
      return brownouts;
    }

    /**
     * Its faults and warnings, the words as the controller sends them ({@link StickyLog#pack}), read
     * ten times a second; {@link StickyLog#UNKNOWN} until read, or when the controller can't say.
     */
    public long faultBits() {
      return faultBits;
    }

    /** What it still remembered when the robot code started ({@link MotorChannel#bootBits}). */
    public long bootBits() {
      return channel.bootBits();
    }

    /** How often it sends each status frame ({@link MotorChannel#framePeriods}); empty if it can't say. */
    public String framePeriods() {
      return channel.framePeriods();
    }

    public int canId() {
      return channel.canId();
    }

    /** What the controller says it is; empty if it can't say. */
    public String controllerModel() {
      return channel.controllerModel();
    }

    /** What the code created it as. */
    public String controllerClass() {
      return channel.controllerClass();
    }

    public String firmware() {
      return channel.firmware();
    }

    /** Its settings as it reported them at startup ("name=value;..."); empty when unknown. */
    public String settings() {
      return channel.settings();
    }

    /** Its output now, -1 to 1; NaN when unknown. */
    public double duty() {
      return duty;
    }

    /** Supply voltage at the controller, volts; NaN if unknown. */
    public double busVolts() {
      return busVolts;
    }

    public double stallSeconds() {
      return stallS;
    }

    public int baseLimitA() {
      return baseLimitA;
    }

    public int activeLimitA() {
      return activeLimitA;
    }

    /** The brownout guard's cap on this motor now, amps; 0 when it isn't trimming it (decision 341). */
    public int brownoutCapA() {
      return brownoutCapA;
    }

    public double overrideRemainingS(double nowS) {
      return Math.max(0, overrideUntilS - nowS);
    }
  }

  public static final double HYSTERESIS_C = 10;
  public static final double HYSTERESIS_HEAT = 0.10;
  public static final double MAX_OVERRIDE_S = 20;

  /**
   * Clears every sticky fault: each controller's own (the ones that can), and what the guard has
   * counted since the code started (dropped off, rebooted, low supply). Returns how many
   * controllers cleared theirs.
   */
  public int clearSticky() {
    int n = 0;
    for (Motor m : motors.values()) {
      if (m.channel.clearStickyFaults()) {
        n++;
      }
      m.history = "";
      m.dropouts = 0;
      m.resets = 0;
      m.brownouts = 0;
    }
    return n;
  }
  public static final int SHUTOFF_LIMIT_A = 2;
  static final double WARN_HEAT = 0.50;
  static final double DERATE_HEAT = 0.70;
  static final double SHUTOFF_HEAT = 0.85;
  static final double NO_OVERRIDE_HEAT = 0.95;
  static final double RESEND_S = 2.0;
  /**
   * Decision 341: a brownout trim that lowers a limit is sent this soon after the last send (a sag
   * lasts tenths of a second); one that lets it go back up waits the usual half second.
   */
  static final double TRIM_SEND_S = 0.1;
  /**
   * Decision 318 (Stuart 12-14; Sloth Tune's own loop took 10-12 ms of every 20 on 12-05, and 22-31 in
   * the first seconds after the code started):
   * what changes slowly (temperature, supply volts, warnings, faults) is read ten times a second, each
   * motor on its own beat so they don't all land in one loop. Current, output and position, which the
   * heat model and the stall timer integrate, are still read every loop.
   */
  static final double SLOW_S = 0.1;
  /**
   * Decision 491: after a controller reboots, no setting is sent to it until it has stayed on the bus
   * this long. A loose power lead restarts a controller over and over, and a send to one that has
   * stopped answering waits out REVLib's timeout, and its five retries, for every setting: all of it
   * inside the robot's own loop. REVLib goes on handing out a controller's last status frame for
   * 500 ms after it stops, so the wait is twice that: by then one that dropped again is known to be
   * gone, and a controller that is gone is not sent to at all.
   */
  static final double RESET_SETTLE_S = 1.0;
  private static final int MAX_EVENTS = 20;

  private final Map<String, Motor> motors = new LinkedHashMap<>();
  private final List<String> report = new ArrayList<>();
  private final Deque<String> events = new ArrayDeque<>();
  private Consumer<String> alerts = s -> {};
  private double lastNowS = Double.NaN;
  private long eventCount;

  /** Where stage changes are announced as they happen, e.g. the Driver Station. */
  public void setAlertSink(Consumer<String> sink) {
    this.alerts = sink == null ? s -> {} : sink;
  }

  /**
   * Starts watching a motor.
   *
   * @param name unique, shown to students, e.g. {@code "Shooter left"}
   * @param enforcePolicy if the controller's current limit is above the team's policy for this kind
   *     of motor, lower it to the policy (not saved to flash) and say so
   */
  public Motor register(String name, MotorChannel channel, MotorKind kind, boolean enforcePolicy) {
    return register(name, channel, kind, enforcePolicy, true);
  }

  /**
   * Starts watching a motor, choosing whether the stall timer applies.
   *
   * @param stallTimer false for a drive motor: a robot stalls its drive motors in every pushing
   *     match, and cutting them for that would lose the match. The heat model and the sensor still
   *     protect it.
   */
  public Motor register(String name, MotorChannel channel, MotorKind kind, boolean enforcePolicy,
      boolean stallTimer) {
    if (motors.containsKey(name)) {
      throw new IllegalArgumentException("A motor called " + name + " is already registered");
    }
    Motor m = new Motor(name, kind, channel, stallTimer);
    int configured = channel.configuredLimitA();
    m.baseLimitA = configured > 0 ? configured : kind.policyAmps;
    if (channel.simulated()) {
      m.baseLimitA = kind.policyAmps;
    } else if (configured <= 0) {
      report.add(String.format("%s (%s): could not read its current limit; assuming the %d A policy.",
          name, kind.label, kind.policyAmps));
    } else if (configured > kind.policyAmps) {
      if (enforcePolicy && channel.setCurrentLimit(kind.policyAmps)) {
        report.add(String.format("%s (%s): current limit %d A is over the %d A policy; lowered to %d A"
            + " until reboot. Set it in the code to make this permanent.", name, kind.label,
            configured, kind.policyAmps, kind.policyAmps));
        m.baseLimitA = kind.policyAmps;
      } else {
        report.add(String.format("%s (%s): current limit %d A is over the %d A policy.", name,
            kind.label, configured, kind.policyAmps));
      }
    }
    m.activeLimitA = m.baseLimitA;
    m.slowPhaseS = (motors.size() % 5) * 0.02;
    motors.put(name, m);
    return m;
  }

  /** What registration found and changed, for the startup report. */
  public List<String> report() {
    return List.copyOf(report);
  }

  /** Adds a line to the startup report. */
  public void note(String line) {
    report.add(line);
  }

  /** How many events there have ever been, so a publisher can tell when to re-send them. */
  public long eventCount() {
    return eventCount;
  }

  /** Stage changes, newest last, at most twenty. */
  public List<String> events() {
    return List.copyOf(events);
  }

  public List<Motor> motors() {
    return List.copyOf(motors.values());
  }

  /** How many motors it watches, without copying the list (ModuleWatch checks it every loop). */
  int motorCount() {
    return motors.size();
  }

  public Motor motor(String name) {
    return motors.get(name);
  }

  /**
   * Holds one motor, or every motor with {@code "ALL"}, at DERATE instead of SHUTOFF for a while.
   * Zero seconds cancels.
   *
   * @return what happened, for the person who asked
   */
  public String override(String name, double seconds, double nowS) {
    double s = Math.max(0, Math.min(MAX_OVERRIDE_S, seconds));
    List<Motor> targets = "ALL".equalsIgnoreCase(name)
        ? List.copyOf(motors.values())
        : motors.containsKey(name) ? List.of(motors.get(name)) : List.of();
    if (targets.isEmpty()) {
      return "No motor called " + name + ".";
    }
    List<String> cannot = new ArrayList<>();
    for (Motor m : targets) {
      m.overrideUntilS = nowS + s;
      String why = s > 0 ? whyNoOverride(m) : "";
      if (!why.isEmpty()) {
        cannot.add(m.name + " (" + why + ")");
      }
    }
    String who = targets.size() == 1 ? targets.get(0).name : "every motor";
    String text = s == 0
        ? "Thermal override canceled for " + who + "."
        : String.format("Thermal override for %s: %.0f s. Heat shutoffs run at half current;"
            + " stalls still cut out.", who, s)
            + (cannot.isEmpty() ? "" : " Still off: " + String.join(", ", cannot) + ".");
    event(nowS, text);
    return text;
  }

  /**
   * Motors cut off that a heat override can't bring back, e.g. {@code "Intake pivot (stalled: clear
   * the jam)"}; empty when none.
   */
  public List<String> beyondOverride() {
    List<String> out = new ArrayList<>();
    for (Motor m : motors.values()) {
      String why = whyNoOverride(m);
      if (!why.isEmpty()) {
        out.add(m.name + " (" + why + ")");
      }
    }
    return out;
  }

  private static String whyNoOverride(Motor m) {
    if (m.stage != Stage.SHUTOFF) {
      return "";
    }
    if (m.stallLatch == Stage.SHUTOFF) {
      return "stalled: clear the jam";
    }
    boolean tooHot = (plausibleTemp(m.tempC) && m.tempC >= m.kind.shutoffC + HYSTERESIS_C)
        || m.heatFraction() >= NO_OVERRIDE_HEAT;
    return tooHot ? "too hot to save" : "";
  }

  /** Seconds left on the longest running thermal override, 0 when none is on. */
  public double overrideRemainingS(double nowS) {
    double s = 0;
    for (Motor m : motors.values()) {
      s = Math.max(s, m.overrideRemainingS(nowS));
    }
    return s;
  }

  /** Call every robot loop. */
  public void update(double nowS) {
    double dt = Double.isNaN(lastNowS) ? 0.02 : Math.max(0, Math.min(0.2, nowS - lastNowS));
    lastNowS = nowS;
    for (Motor m : motors.values()) {
      step(m, nowS, dt);
    }
  }

  /** Those of the motors named whose controllers aren't heard on the CAN bus now (decision 611). */
  public List<String> silent(List<String> names) {
    List<String> out = List.of();
    for (String n : names) {
      Motor m = motors.get(n);
      if (m != null && !m.present) {
        if (out.isEmpty()) {
          out = new ArrayList<>();   // nothing is made in the loop while every motor answers
        }
        out.add(n);
      }
    }
    return out;
  }

  /** The motor at the worst stage among those named, or null if none of them are registered. */
  public Motor worst(List<String> names) {
    Motor worst = null;
    for (String n : names) {
      Motor m = motors.get(n);
      if (m != null && (worst == null || m.stage.compareTo(worst.stage) > 0)) {
        worst = m;
      }
    }
    return worst;
  }

  private void step(Motor m, double nowS, double dt) {
    MotorKind k = m.kind;
    // Wiring: is it still on the bus, has it rebooted, is its supply sagging?
    boolean present = m.channel.canPresent();
    if (m.present && !present) {
      m.dropouts++;
      m.lastDropS = nowS;
      event(nowS, m.name + " dropped off the CAN bus. Check its CAN plugs and the cable before it.");
    } else if (!m.present && present) {
      event(nowS, m.name + " is back on the CAN bus.");
    }
    m.present = present;
    if (!present) {
      // Its readings are frozen at the last frame heard: judge nothing from them.
      m.amps = Double.NaN;
      m.lastRotations = Double.NaN;
      m.flags = "not heard on the CAN bus";
      return;
    }
    // Decision 318: the slow readings at 10 Hz (the first update reads them all at once).
    // The first update reads them all; the next comes after its offset, then every 0.1 s, so no motor
    // waits longer than 0.1 s and they don't all land in one loop. (1e-9: loop times add up in floats.)
    boolean slow = !(nowS < m.nextSlowS - 1e-9);
    if (slow) {
      m.nextSlowS = nowS + (Double.isNaN(m.nextSlowS) ? m.slowPhaseS : SLOW_S);
      // Decision 431: before a reboot is handled below, which clears what the controller remembers.
      // Decision 492: unknown (its fault frame has timed out) keeps what was last read.
      long bits = m.channel.faultBits();
      if (bits != StickyLog.UNKNOWN) {
        m.faultBits = bits;
      }
      if (m.channel.resetSeen()) {
        m.resets++;
        m.lastResetS = nowS;
        m.channel.clearResetFlag();
        // It came back with the limit in its flash; ours (a policy cap or a derate) was never saved.
        m.resendLimit = true;
        event(nowS, m.name + " rebooted: it lost power for a moment. Check its power leads, the PDH"
            + " port and its breaker.");
      }
      boolean bo = m.channel.brownoutWarning();
      if (bo && !m.brownout) {
        m.brownouts++;
      }
      m.brownout = bo;
      m.tempC = m.channel.tempC();
      m.busVolts = m.channel.busVolts();
    }
    double amps = m.channel.amps();
    double temp = m.tempC;
    double duty = m.channel.appliedDuty();
    double rot = m.channel.motorRotations();
    m.amps = amps;
    m.duty = duty;
    if (Double.isFinite(rot) && Double.isFinite(m.lastRotations) && dt > 0) {
      m.rpm = (rot - m.lastRotations) / dt * 60.0;
    }
    m.lastRotations = rot;
    boolean turning = Math.abs(m.rpm) > 0.05 * k.freeRpm;

    // Heat model: rise' = (k I^2 - rise) / tau.
    if (Double.isFinite(amps)) {
      m.riseC += (k.kRisePerAmp2 * amps * amps - m.riseC) * dt / k.tauS;
      m.riseC = Math.max(0, m.riseC);
    }
    double heat = m.heatFraction();

    // Stall timer: pushing at whatever limit is in force with the shaft barely turning. Runs at
    // full rate at the full limit, half rate when derated (a quarter of the heat), and holds while
    // shut off and still being driven into the jam; it only runs down once the push stops.
    boolean pushing = Double.isFinite(amps) && amps >= 0.8 * m.activeLimitA && !turning;
    if (!m.stallTimer || m.holdA > 0) {
      m.stallS = 0;   // a drive motor pushing, or a hold: both stall on purpose
    } else if (pushing) {
      m.stallS += m.activeLimitA >= m.baseLimitA ? dt : m.activeLimitA > SHUTOFF_LIMIT_A ? dt / 2 : 0;
    } else {
      m.stallS = Math.max(0, m.stallS - dt);
    }
    Stage stallNow = m.stallS >= k.stallCutS ? Stage.SHUTOFF
        : m.stallS >= k.stallCutS / 3 ? Stage.DERATE
        : m.stallS >= 3 ? Stage.WARN : Stage.OK;
    m.stallLatch = m.stallS == 0 ? Stage.OK : max(m.stallLatch, stallNow);

    // A reading at or below 0 C or at 150 C and above is a faulty sensor or cable (flagged below),
    // not a hot motor: it must not cut a motor mid-match on its own.
    double trusted = plausibleTemp(temp) ? temp : Double.NaN;
    Stage sensor = sensorStage(k, trusted, 0);
    Stage model = heatStage(heat, 0);
    Stage target = max(sensor, max(model, m.stallLatch));

    // Step down only once comfortably clear of the stage being left.
    if (target.compareTo(m.stage) < 0) {
      Stage cool = max(max(sensorStage(k, trusted, HYSTERESIS_C), heatStage(heat, HYSTERESIS_HEAT)),
          m.stallLatch);
      target = cool.compareTo(m.stage) < 0 ? cool : m.stage;
    }

    // An override holds a heat SHUTOFF at DERATE, within absolute limits; never a stall.
    boolean overriding = nowS < m.overrideUntilS;
    boolean beyondSaving = (Double.isFinite(trusted) && trusted >= k.shutoffC + HYSTERESIS_C)
        || heat >= NO_OVERRIDE_HEAT;
    boolean held = false;
    if (overriding && target == Stage.SHUTOFF && m.stallLatch != Stage.SHUTOFF && !beyondSaving) {
      target = Stage.DERATE;
      held = true;
    }

    // A module whose steering motor is cut off can't aim: its wheel would push wherever it last
    // pointed. Its drive motor goes to half power until the steering motor is back.
    Motor steer = m.name.endsWith(" drive") ? motors.get(m.name.substring(0, m.name.length() - 6) + " steer") : null;
    // Cut off for heat, gone from the CAN bus, or turning nothing with current flowing (a burnt
    // winding, an open phase): in every case the module can't aim.
    boolean steerCut = steer != null && (steer.stage == Stage.SHUTOFF || !steer.present
        || steer.flags.contains("output but no current"));
    if (steerCut && target.compareTo(Stage.DERATE) < 0) {
      target = Stage.DERATE;
    }

    String cause = describe(m, target, sensor, model, temp, heat);
    if (steerCut) {
      cause = (cause.isEmpty() ? "" : cause + "; ") + "its steering motor is "
          + (steer.stage == Stage.SHUTOFF ? "cut off" : !steer.present ? "off the CAN bus" : "failing")
          + ", so the module can't aim";
    }
    if (held) {
      cause += String.format(" - override holding it on for %.0f s more", m.overrideUntilS - nowS);
    }

    // A hold lowers the limit it starts from; the stages lower it further.
    int base = m.holdA > 0 ? Math.min(m.holdA, m.baseLimitA) : m.baseLimitA;
    int limit = switch (target) {
      case OK, WARN -> base;
      case DERATE -> Math.max(SHUTOFF_LIMIT_A, base / 2);
      case SHUTOFF -> SHUTOFF_LIMIT_A;
    };
    // Decision 341: the brownout guard's cap only ever lowers the limit: the lower of the two wins,
    // so the two never fight, and the cap can never raise a limit above what the code set.
    boolean trimmed = m.brownoutCapA > 0 && m.brownoutCapA < limit;
    if (trimmed) {
      limit = m.brownoutCapA;
    }
    // Send at once on a stage change; retry a refused send twice a second, not every loop
    // (each send is a blocking CAN transaction); and re-send a lowered limit every two seconds.
    double sinceSend = nowS - m.lastLimitSendS;
    boolean send = (limit != m.activeLimitA && (target != m.stage || sinceSend >= 0.5 || base != m.baseLimitA))
        || (trimmed && limit < m.activeLimitA && sinceSend >= TRIM_SEND_S)
        || (limit != base && sinceSend >= RESEND_S)
        || (m.resendLimit && sinceSend >= 0.5);
    // Decision 491: not to a controller that rebooted a moment ago. It may be dropping again.
    if (send && nowS - m.lastResetS >= RESET_SETTLE_S) {
      if (m.channel.setCurrentLimit(limit)) {
        m.activeLimitA = limit;
        m.resendLimit = false;
      }
      m.lastLimitSendS = nowS;
    }
    if (target != m.stage) {
      String verb = target.compareTo(m.stage) > 0 ? "up" : "down";
      // Counted on the way up, so the drive team still sees it after the motor has cooled.
      if (target.compareTo(m.stage) > 0 && target == Stage.SHUTOFF) {
        m.shutoffs++;
      } else if (target.compareTo(m.stage) > 0 && target == Stage.DERATE) {
        m.derates++;
      }
      event(nowS, String.format("%s %s %s -> %s: %s; limit %d A", m.name, verb, m.stage, target,
          cause.isEmpty() ? "cooled" : cause, m.activeLimitA));
      m.stage = target;
    }
    m.cause = cause;

    // Failures the guard can only report: timed every loop, read and worded at 10 Hz (decision 318).
    boolean noCurrent = Math.abs(duty) > 0.25 && Double.isFinite(amps) && amps < 0.5 && !turning;
    m.noCurrentS = noCurrent ? m.noCurrentS + dt : 0;
    if (slow) {
      List<String> flags = new ArrayList<>();
      if (m.noCurrentS > 0.5) {
        flags.add("output but no current: unplugged power, an open phase or a burnt winding");
      }
      if (Double.isFinite(temp) && !plausibleTemp(temp)) {
        flags.add(String.format("temperature sensor reads %.0f C: unplugged or faulty", temp));
      }
      String active = m.channel.activeFaults();
      if (active != null && !active.isEmpty()) {
        flags.add("faults: " + active);
      }
      // A fault latched earlier and no longer active is history, not a failure: kept apart so a
      // healthy motor never shows red for something that cleared long ago.
      String sticky = m.channel.stickyFaults();
      m.history = sticky != null && !sticky.isEmpty() ? "faults since last cleared: " + sticky : "";
      m.flags = String.join("; ", flags);
    }
    String isA = m.channel.controllerModel();
    String cls = m.channel.controllerClass();
    m.codeIssue = isA != null && cls != null && !isA.isEmpty() && !cls.isEmpty() && !isA.equals(cls)
        ? "is a " + isA + " but the code created a " + cls
            + ": create it as new " + javaClass(isA) + "(...), or for a swerve motor fix the YAGSL type"
        : "";
  }

  private static String describe(Motor m, Stage target, Stage sensor, Stage model, double temp,
      double heat) {
    if (target == Stage.OK) {
      return "";
    }
    List<String> why = new ArrayList<>();
    if (m.stallLatch.compareTo(Stage.WARN) >= 0) {
      why.add(String.format("stalled %.0f s", m.stallS));
    }
    if (model.compareTo(Stage.WARN) >= 0 || heat >= WARN_HEAT - HYSTERESIS_HEAT) {
      why.add(String.format("heat estimate %.0f%%", 100 * heat));
    }
    if (sensor.compareTo(Stage.WARN) >= 0
        || (Double.isFinite(temp) && temp >= m.kind.warnC - HYSTERESIS_C)) {
      why.add(String.format("sensor %.0f C", temp));
    }
    String text = String.join(", ", why);
    boolean cooling = target.compareTo(max(sensor, max(model, m.stallLatch))) > 0;
    return cooling ? "cooling: " + text : text;
  }

  static boolean plausibleTemp(double c) {
    return Double.isFinite(c) && c > 0 && c < 150;
  }

  private static Stage sensorStage(MotorKind k, double temp, double margin) {
    if (!Double.isFinite(temp)) {
      return Stage.OK;
    }
    double t = temp + margin;
    return t >= k.shutoffC ? Stage.SHUTOFF : t >= k.derateC ? Stage.DERATE
        : t >= k.warnC ? Stage.WARN : Stage.OK;
  }

  private static Stage heatStage(double heat, double margin) {
    double h = heat + margin;
    return h >= SHUTOFF_HEAT ? Stage.SHUTOFF : h >= DERATE_HEAT ? Stage.DERATE
        : h >= WARN_HEAT ? Stage.WARN : Stage.OK;
  }

  private void event(double nowS, String text) {
    log(nowS, text);
    alerts.accept(text);
  }

  /** A line in Recent changes that is announced on the Driver Station too. */
  void alert(double nowS, String text) {
    event(nowS, text);
  }

  /** Those of the motors named whose controllers restarted after {@code sinceS} (decision 616). */
  List<String> restarted(List<String> names, double sinceS) {
    List<String> out = List.of();
    for (String n : names) {
      Motor m = motors.get(n);
      if (m != null && m.lastResetS > sinceS) {
        if (out.isEmpty()) {
          out = new ArrayList<>();
        }
        out.add(n);
      }
    }
    return out;
  }

  /**
   * Adds a line to Recent changes without announcing it on the Driver Station: the brownout guard's
   * episodes (decision 341), which the drive team reads after the match, not during it.
   */
  void log(double nowS, String text) {
    String line = String.format("%.1f s  %s", nowS, text);
    events.addLast(line);
    eventCount++;
    while (events.size() > MAX_EVENTS) {
      events.removeFirst();
    }
  }

  /**
   * The robot's supply current estimated from its motors, amps: each one's current times its output
   * (a controller draws from the battery about its motor's current times its duty). For a robot
   * whose PDH current can't be read. Never copies the list: it runs every loop.
   */
  double supplyAmps() {
    double sum = 0;
    for (Motor m : motors.values()) {
      if (Double.isFinite(m.amps) && Double.isFinite(m.duty)) {
        sum += Math.abs(m.amps * m.duty);
      }
    }
    return sum;
  }

  private static Stage max(Stage a, Stage b) {
    return a.compareTo(b) >= 0 ? a : b;
  }

  /** The REVLib class for a controller model: "SPARK Flex" is {@code SparkFlex}, else {@code SparkMax}. */
  static String javaClass(String model) {
    return "SPARK Flex".equals(model) ? "SparkFlex" : "SparkMax";
  }
}
