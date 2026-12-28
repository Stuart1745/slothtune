package frc.lib.slothtune;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.Function;

/**
 * Decision 341 (Stuart 12-18): keeps the battery off the roboRIO's brownout line by lowering current
 * limits for a moment, before the roboRIO cuts every motor itself.
 *
 * <p>A battery under load reads {@code V = V_rest - I * R}: its resting voltage less its current
 * times the resistance of the battery and its wiring. A roboRIO 2 browns out near 6.75 V and only
 * gives the motors back above 7.5 V, so a robot that sags there loses its drive for a moment in
 * the middle of a push. FRC 1736's paper "Current-Limiting Motor Control" fits V_rest
 * and R live from the PDH's voltage and current and keeps the voltage above a floor; this is its
 * simple version.
 *
 * <p>Every loop it fits V_rest and R from the last two seconds of (voltage, total current) pairs:
 * least squares on exponentially weighted sums, trusted only while the current has varied enough to
 * measure a slope, bounded to what a battery and its wiring can be, and filtered; until then R
 * stays at {@value Battery#DEFAULT_OHMS} ohm. With them it predicts the next loop's voltage from the
 * current's trend, so a surge is met as it starts.
 *
 * <p>When the voltage, or the voltage predicted, is inside the band between {@link Settings#startV}
 * and {@link Settings#floorV}, it lowers current limits in proportion to how deep it is: the first
 * group in {@link Settings#order} (mechanisms, by default) over the top part of the band, then the
 * next (the drive motors), never below each group's minimum and never the steering motors - a module
 * that can't aim is worse than a slow one. A trim takes hold at once; it is let go only once the
 * voltage is {@link Settings#hysteresisV} above the band, and then gradually ({@link
 * Settings#restoreS} for a full trim), so a robot does not flicker in and out of it.
 *
 * <p>It never sends a limit itself: it sets each motor's brownout cap and {@link MotorGuard} applies
 * the lower of that and its own limit, with its own rules for when to send one over CAN. It never
 * raises a limit above what the code or slothtune.json set.
 *
 * <p><b>Off by default.</b> Off, it works out what it would have done and says so (shadow), so a
 * practice field can show its effect before anyone turns it on. Free of WPILib and REVLib.
 */
public final class BrownoutGuard {
  /** Which motors a trim reaches, and in which order. Steering motors are never trimmed. */
  public enum Role {
    MECHANISM("mechanisms"),
    DRIVE("drive"),
    STEER("steering");

    public final String word;

    Role(String word) {
      this.word = word;
    }
  }

  /** slothtune.json's {@code "brownoutGuard"}. */
  public static final class Settings {
    /** Off (the default): it only says what it would have done. */
    public boolean enabled = false;
    /** The voltage to stay above, volts: a roboRIO 2 browns out near 6.75 V. */
    public double floorV = 7.5;
    /** Trimming starts below this, volts; at the floor every trim is at its deepest. */
    public double startV = 8.0;
    /** A trim is let go only this far above {@link #startV}, volts. */
    public double hysteresisV = 0.3;
    /** Seconds to let a full trim go once recovered. */
    public double restoreS = 1.5;
    /** Lowest drive-motor limit it may set, amps. */
    public int driveMinA = 20;
    /** Lowest mechanism limit it may set, amps. */
    public int mechanismMinA = 10;
    /** Which groups it trims, first to last. A group not listed is never trimmed. */
    public List<Role> order = List.of(Role.MECHANISM, Role.DRIVE);
    /** Motors it never trims, by name: a climber holding the robot up, say. */
    public final List<String> never = new ArrayList<>();

    /** One line for the startup report and the laptop, e.g. "floor 7.5 V, starts at 8.0 V, ...". */
    public String describe() {
      List<String> words = new ArrayList<>();
      for (Role r : order) {
        words.add(r.word);
      }
      return String.format(Locale.ROOT, "floor %.2f V, starts at %.2f V, trims %s (drive to %d A at least,"
          + " mechanisms to %d A), lets go above %.2f V over %.1f s%s", floorV, startV,
          words.isEmpty() ? "nothing" : String.join(" then ", words), driveMinA, mechanismMinA,
          startV + hysteresisV, restoreS, never.isEmpty() ? "" : "; never " + String.join(", ", never));
    }
  }

  /**
   * The battery's resting voltage and resistance, fitted from (voltage, current) pairs: least
   * squares on exponentially weighted sums, bounded and filtered.
   */
  static final class Battery {
    static final double DEFAULT_OHMS = 0.025;
    static final double MIN_OHMS = 0.008;
    static final double MAX_OHMS = 0.08;
    /** The sums forget with this time constant, seconds. */
    static final double WINDOW_S = 2.0;
    /** The current must vary at least this much (its spread, amps) for a slope to mean anything. */
    static final double MIN_SPREAD_A = 8.0;
    static final double OHMS_TAU_S = 1.0;
    static final double REST_TAU_S = 0.5;
    static final double SLOPE_TAU_S = 0.04;

    private double mI;
    private double mV;
    private double mII;
    private double mIV;
    private double filled;
    double ohms = DEFAULT_OHMS;
    /** Whether a fit has ever been trusted since startup. */
    boolean fitted;
    double restV = Double.NaN;
    private double lastI = Double.NaN;
    private double ampsPerS;

    /** Adds one pair; a missing or impossible reading is skipped. */
    void update(double volts, double amps, double dt) {
      if (!Double.isFinite(volts) || volts <= 1 || !Double.isFinite(amps) || !(dt > 0)) {
        return;
      }
      double i = Math.max(0, amps);
      double a = Math.min(1, dt / WINDOW_S);
      if (filled == 0) {
        mI = i;
        mV = volts;
        mII = i * i;
        mIV = i * volts;
      } else {
        mI += (i - mI) * a;
        mV += (volts - mV) * a;
        mII += (i * i - mII) * a;
        mIV += (i * volts - mIV) * a;
      }
      filled = Math.min(1, filled + a);
      double varI = mII - mI * mI;
      if (filled >= 0.5 && varI >= MIN_SPREAD_A * MIN_SPREAD_A) {
        double r = -(mIV - mI * mV) / varI;
        if (r >= MIN_OHMS && r <= MAX_OHMS) {
          ohms += (r - ohms) * Math.min(1, dt / OHMS_TAU_S);
          fitted = true;
        }
      }
      double rest = volts + ohms * i;
      restV = Double.isFinite(restV) ? restV + (rest - restV) * Math.min(1, dt / REST_TAU_S) : rest;
      if (Double.isFinite(lastI)) {
        ampsPerS += ((i - lastI) / dt - ampsPerS) * Math.min(1, dt / SLOPE_TAU_S);
      }
      lastI = i;
    }

    /**
     * The voltage expected after {@code aheadS} from {@code volts} now: the current's rise over that
     * time, times the resistance. Only a rise counts: a falling current never hides a sag.
     */
    double voltsAhead(double volts, double aheadS) {
      return volts - ohms * Math.max(0, ampsPerS) * aheadS;
    }

    /** The voltage at a total current, from the fit; NaN before the first reading. */
    double voltsAt(double amps) {
      return restV - ohms * amps;
    }
  }

  /** Where the trims and the estimate are logged (AkLogging), only what changed. */
  interface Sink {
    void mode(String mode);

    void trims(double driveCapA, double mechanismCapA, String reason);

    void estimate(double restV, double ohms, double predictedV);
  }

  /** Trims change in steps of this many amps, so a slow sag sends a few limits, not one a loop. */
  static final int STEP_A = 5;
  /** Seconds a trim must be gone before its episode is over and said. */
  static final double QUIET_S = 0.5;
  /** The estimate is logged every this many updates (5 Hz). */
  private static final int ESTIMATE_EVERY = 10;
  private static final double LOOP_S = 0.02;

  private final Settings settings;
  private final boolean apply;
  final Battery battery = new Battery();
  private MotorGuard guard;
  private MotorGuard.Motor[] motors = new MotorGuard.Motor[0];
  private int[] group = new int[0];
  private int[] caps = new int[0];
  private final double[] depthNow;
  private double lastNowS = Double.NaN;
  private double volts = Double.NaN;
  private double predictedV = Double.NaN;
  private double depth;
  private int driveCapA;
  private int mechanismCapA;
  private String now = "";
  // The episode being trimmed, and the last one said.
  private double episodeStartS = Double.NaN;
  private double episodeLastS = Double.NaN;
  private double episodeMinV = Double.NaN;
  private int episodeDriveA;
  private int episodeMechanismA;
  private String last = "";
  private int episodes;
  // What the sink was last given.
  private boolean modeLogged;
  private double loggedDrive = -1;
  private double loggedMechanism = -1;
  private long updates;

  /**
   * @param apply whether trims reach the motors: false keeps it in shadow whatever the settings say
   *     (simulation, where the SPARKs draw no real current)
   */
  public BrownoutGuard(Settings settings, boolean apply) {
    this.settings = settings == null ? new Settings() : settings;
    this.apply = apply && this.settings.enabled;
    this.depthNow = new double[this.settings.order.size()];
  }

  /** True when its trims reach the motors; false in shadow. */
  public boolean acting() {
    return apply;
  }

  public Settings settings() {
    return settings;
  }

  /**
   * The motors it may trim, and what each is. Call again whenever the guard registers more; a trim
   * in force on a motor no longer listed is lifted.
   */
  public void bind(MotorGuard guard, List<MotorGuard.Motor> list, Function<MotorGuard.Motor, Role> roleOf) {
    for (MotorGuard.Motor m : motors) {
      m.brownoutCapA = 0;
    }
    this.guard = guard;
    int n = list.size();
    motors = list.toArray(new MotorGuard.Motor[0]);
    group = new int[n];
    caps = new int[n];
    for (int k = 0; k < n; k++) {
      MotorGuard.Motor m = motors[k];
      Role r = roleOf.apply(m);
      group[k] = r == Role.STEER || settings.never.contains(m.name) ? -1 : settings.order.indexOf(r);
    }
  }

  /** How many motors it was given, to tell when to bind again. */
  int boundCount() {
    return motors.length;
  }

  /**
   * Call every robot loop, before {@link MotorGuard#update}, with the battery's voltage and the
   * robot's total current (the PDH's, or an estimate).
   */
  public void update(double nowS, double busVolts, double totalAmps) {
    double dt = Double.isNaN(lastNowS) ? LOOP_S : Math.max(0, Math.min(0.2, nowS - lastNowS));
    lastNowS = nowS;
    updates++;
    battery.update(busVolts, totalAmps, dt);
    boolean known = Double.isFinite(busVolts) && busVolts > 1;
    volts = known ? busVolts : Double.NaN;
    predictedV = known ? battery.voltsAhead(busVolts, LOOP_S) : Double.NaN;
    double v = known ? (Double.isFinite(predictedV) ? Math.min(busVolts, predictedV) : busVolts) : Double.NaN;
    double span = Math.max(0.05, settings.startV - settings.floorV);
    depth = known ? clamp((settings.startV - v) / span, 0, 1) : 0;
    // A reading gone (no PDH, or not yet) says nothing is wrong: what is trimmed is let go.
    boolean recovered = !known || v >= settings.startV + settings.hysteresisV;
    int groups = depthNow.length;
    boolean any = false;
    for (int g = 0; g < groups; g++) {
      double want = clamp(depth * groups - g, 0, 1);
      if (want > depthNow[g]) {
        depthNow[g] = want;
      } else if (recovered) {
        depthNow[g] = Math.max(want, depthNow[g] - dt / Math.max(0.05, settings.restoreS));
      }
      any |= depthNow[g] > 0;
    }
    if (any || driveCapA > 0 || mechanismCapA > 0) {
      setCaps();
    }
    track(nowS);
  }

  /** Takes every cap off: the guard itself failed, and a cap left on would hold for the whole match (591). */
  void letGo() {
    for (MotorGuard.Motor m : motors) {
      m.brownoutCapA = 0;
    }
  }

  private void setCaps() {
    int drive = 0;
    int mech = 0;
    for (int k = 0; k < motors.length; k++) {
      MotorGuard.Motor m = motors[k];
      int g = group[k];
      int cap = 0;
      if (g >= 0 && depthNow[g] > 0) {
        Role r = settings.order.get(g);
        int min = r == Role.DRIVE ? settings.driveMinA : settings.mechanismMinA;
        int base = m.baseLimitA();
        if (base > min) {
          int trim = (int) (Math.floor((base - min) * depthNow[g] / STEP_A) * STEP_A);
          cap = trim > 0 ? Math.max(min, base - trim) : 0;
        }
        if (cap > 0 && r == Role.DRIVE) {
          drive = drive == 0 ? cap : Math.min(drive, cap);
        } else if (cap > 0) {
          mech = mech == 0 ? cap : Math.min(mech, cap);
        }
      }
      caps[k] = cap;
      m.brownoutCapA = apply ? cap : 0;
    }
    driveCapA = drive;
    mechanismCapA = mech;
  }

  /** Follows one episode of trimming, and says it once it is over. */
  private void track(double nowS) {
    boolean trimming = driveCapA > 0 || mechanismCapA > 0;
    if (trimming) {
      if (Double.isNaN(episodeStartS)) {
        episodeStartS = nowS;
        episodeMinV = volts;
        episodeDriveA = 0;
        episodeMechanismA = 0;
      }
      episodeLastS = nowS;
      episodeMinV = (Double.isFinite(volts) && !(volts >= episodeMinV)) ? volts : episodeMinV;
      episodeDriveA = minCap(episodeDriveA, driveCapA);
      episodeMechanismA = minCap(episodeMechanismA, mechanismCapA);
      now = String.format(Locale.ROOT, "%s %s: %s%s", apply ? "trimming" : "would trim",
          what(driveCapA, mechanismCapA), Double.isFinite(volts)
              ? String.format(Locale.ROOT, "battery %.1f V", volts) : "no battery reading, letting go",
          Double.isFinite(predictedV) && predictedV < volts - 0.05
              ? String.format(Locale.ROOT, ", heading for %.1f V", predictedV) : "");
    } else {
      now = "";
      if (!Double.isNaN(episodeStartS) && nowS - episodeLastS >= QUIET_S) {
        episodes++;
        double lasted = Math.max(LOOP_S, episodeLastS - episodeStartS + LOOP_S);
        last = String.format(Locale.ROOT, "Brownout guard %s %s for %.1f s: battery down to %.1f V.%s",
            apply ? "trimmed" : "(off, shadow) would have trimmed", what(episodeDriveA, episodeMechanismA),
            lasted, episodeMinV, apply ? "" : " Nothing was changed.");
        episodeStartS = Double.NaN;
        if (guard != null) {
          guard.log(episodeLastS, last);
        }
      }
    }
  }

  private static int minCap(int was, int cap) {
    return cap <= 0 ? was : was <= 0 ? cap : Math.min(was, cap);
  }

  /** "the drive to 45 A and the mechanisms to 10 A". */
  private static String what(int drive, int mech) {
    List<String> parts = new ArrayList<>(2);
    if (mech > 0) {
      parts.add("the mechanisms to " + mech + " A");
    }
    if (drive > 0) {
      parts.add("the drive to " + drive + " A");
    }
    return String.join(" and ", parts);
  }

  /** Logs the mode once, the trims when they change, and the estimate at 5 Hz. */
  void drain(Sink sink) {
    if (!modeLogged) {
      modeLogged = true;
      sink.mode(mode());
    }
    if (driveCapA != loggedDrive || mechanismCapA != loggedMechanism) {
      loggedDrive = driveCapA;
      loggedMechanism = mechanismCapA;
      sink.trims(driveCapA, mechanismCapA, now);
    }
    if (updates % ESTIMATE_EVERY == 0) {
      sink.estimate(battery.restV, battery.ohms, predictedV);
    }
  }

  /** "on" or "shadow". */
  public String mode() {
    return apply ? "on" : "shadow";
  }

  /** For the laptop: volts, predicted volts, resting volts, ohms, fitted, drive cap, mechanism cap, depth, episodes. */
  public double[] state() {
    return new double[] {volts, predictedV, battery.restV, battery.ohms, battery.fitted ? 1 : 0, driveCapA,
        mechanismCapA, depth, episodes};
  }

  /** What it is doing now, e.g. "trimming the drive to 45 A: battery 7.8 V"; empty when nothing. */
  public String now() {
    return now;
  }

  /** The last episode, said once it was over; empty before the first. */
  public String last() {
    return last;
  }

  public int episodes() {
    return episodes;
  }

  /** The lowest drive cap now (0 when not trimming), whether or not it reaches the motors. */
  public int driveCapA() {
    return driveCapA;
  }

  public int mechanismCapA() {
    return mechanismCapA;
  }

  /** The cap it wants for a motor now, 0 for none, even in shadow. */
  int capFor(MotorGuard.Motor m) {
    for (int k = 0; k < motors.length; k++) {
      if (motors[k] == m) {
        return caps[k];
      }
    }
    return 0;
  }

  private static double clamp(double x, double lo, double hi) {
    return Math.max(lo, Math.min(hi, x));
  }
}
