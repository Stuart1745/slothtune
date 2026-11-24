package frc.lib.slothtune;

import edu.wpi.first.networktables.NetworkTable;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.wpilibj.AddressableLED;
import edu.wpi.first.wpilibj.AddressableLEDBuffer;
import edu.wpi.first.wpilibj.PowerDistribution;
import edu.wpi.first.wpilibj.RobotBase;
import edu.wpi.first.wpilibj.Timer;
import edu.wpi.first.wpilibj.motorcontrol.PWMMotorController;
import java.util.Locale;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.DoubleConsumer;
import java.util.function.DoubleSupplier;
import java.util.function.Supplier;

/**
 * An LED controller the dashboard shows and can try a pattern on: register one with
 * {@code SlothTune.led(...)}. Each kind says what the team's code asks it to show, in its own words,
 * and can show a try from the dashboard for a few seconds and then hand back.
 *
 * <p>The kinds that come with the library: a REV Blinkin LED Driver (REV-11-1105) on a PWM port; an
 * addressable strip driven by WPILib's {@link AddressableLED}; a REV PDH's switchable channel
 * powering a 12 V strip ({@link Switch}); and a Limelight camera's LEDs ({@link Limelight}). Another
 * kind implements this interface, names its own {@link #kind}, and the laptop learns to draw it;
 * {@link #reporting} adds what a controller says back about itself (the Lumyn ConnectorX adapter in
 * docs/LEDS.md uses it) without the library needing that controller's vendor library.
 *
 * <p>The dashboard shows what the code asked for. A Blinkin can't say what it shows: it has no way
 * back to the robot. A strip shows the colors its buffer holds once the code calls setData. A kind
 * that can say something back (a PDH's switch, a camera answering, a controller connected) says it
 * in {@link #reported}, which the dashboard shows apart from what the code asks for.
 */
public interface LedDevice {
  /**
   * What it is, for the laptop to draw: {@code BLINKIN}, {@code STRIP}, {@code PDH},
   * {@code LIMELIGHT}, {@code CONNECTORX}, or a new kind's own word.
   */
  String kind();

  /**
   * What the device itself says back, as {@code ok|words} or {@code bad|words} ({@code ok|on},
   * {@code bad|not connected}), or empty for a kind that can't say anything back (a Blinkin, a
   * strip): SlothTuneTopics.LEDS_REPORTED.
   */
  default String reported() {
    return "";
  }

  /** One line about it, e.g. {@code PWM 9} or {@code 60 LEDs}. */
  String info();

  /** What the team's code asks it to show now, in its kind's words (SlothTuneTopics.LEDS_CODE). */
  String code();

  /** What it is sent now, in the same words: the try's while one runs, else {@link #code}. */
  String shown();

  /** Why it can't show {@code pattern}, or null when it can. */
  String refuse(String pattern);

  /** Shows the dashboard's try, {@code t} seconds after it started; called every robot loop. */
  void showTry(String pattern, double t);

  /** Puts back what the team's code asked for, when a try ends. */
  void handBack();

  /** A REV Blinkin LED Driver on a PWM port, driven as a SPARK as REV says to (see {@link Blinkin}). */
  static LedDevice blinkin(PWMMotorController spark) {
    return new Blinkin(spark::get, spark::set, "PWM " + spark.getChannel());
  }

  /** An addressable strip: the AddressableLED and the buffer the team's code fills and sends. */
  static LedDevice strip(AddressableLED led, AddressableLEDBuffer buffer) {
    return new Strip(buffer, led::setData);
  }

  /**
   * A REV PDH's switchable channel, powering a 12 V strip: on or off, and the PDH says which it is.
   * Only a REV PDH has one: anything else is refused (SlothTune.led says why and shows nothing). The
   * simulator reports every power distribution module as the other type, so there it is taken as asked;
   * it doesn't model the switch either, so there the switch says it isn't read.
   */
  static LedDevice pdhSwitch(PowerDistribution pdh) {
    if (RobotBase.isReal() && pdh.getType() != PowerDistribution.ModuleType.kRev) {
      throw new IllegalArgumentException("it is not a REV PDH: only a REV PDH has a switchable channel");
    }
    return new Switch(pdh::getSwitchableChannel, pdh::setSwitchableChannel, "CAN " + pdh.getModule(),
        RobotBase.isReal());
  }

  /**
   * A Limelight camera's LEDs, by its NetworkTables name ({@code "limelight"} unless it was renamed):
   * the team's code sets its {@code ledMode}, and the camera's heartbeat says whether it is answering.
   */
  static LedDevice limelight(String table) {
    NetworkTable t = NetworkTableInstance.getDefault().getTable(table);
    var mode = t.getEntry("ledMode");
    var hb = t.getEntry("hb");
    return new Limelight(() -> mode.getDouble(Double.NaN), mode::setDouble,
        () -> hb.getDouble(Double.NaN), Timer::getFPGATimestamp, table);
  }

  /**
   * Another kind that says something back about itself: {@code inner} does the showing and trying
   * (a {@link Strip} on the controller's own buffer, say), {@code report} says {@code ok|words} or
   * {@code bad|words} each time the dashboard is sent its state (ten times a second).
   */
  static LedDevice reporting(LedDevice inner, String kind, String info, Supplier<String> report) {
    return new Reporting(inner, kind, info, report);
  }

  /**
   * A REV Blinkin LED Driver: a SPARK value from -0.99 to 0.99, in steps of 0.02, picks one of its
   * 100 patterns. The pattern table is REV's: docs.revrobotics.com/rev-crossover-products/blinkin/gs/patterns
   * (REV-11-1105-LED-Patterns.pdf); the laptop names each value from it. A try is one of those
   * values, as text ({@code "0.57"}). The roboRIO keeps PWM outputs off while the robot is disabled,
   * so a real Blinkin shows its own no-signal pattern until the robot is enabled.
   */
  final class Blinkin implements LedDevice {
    private final DoubleSupplier get;
    private final DoubleConsumer set;
    private final String where;
    private double team = Double.NaN;
    private double ours = Double.NaN;
    private boolean trying;

    public Blinkin(DoubleSupplier get, DoubleConsumer set, String where) {
      this.get = get;
      this.set = set;
      this.where = where;
    }

    @Override
    public String kind() {
      return "BLINKIN";
    }

    @Override
    public String info() {
      return where;
    }

    @Override
    public String code() {
      if (!trying) {
        team = get.getAsDouble();
      }
      return value(team);
    }

    @Override
    public String shown() {
      return trying ? value(ours) : code();
    }

    /** A SPARK value as the pattern table prints it, {@code 0.57}; empty before the code sets one. */
    static String value(double v) {
      return Double.isFinite(v) ? String.format(Locale.ROOT, "%.2f", v) : "";
    }

    /** The pattern value a try names, or NaN when it isn't one of the 100. */
    static double parse(String pattern) {
      try {
        double v = Double.parseDouble(pattern.trim());
        long hundredths = Math.round(v * 100);
        return Math.abs(v * 100 - hundredths) < 1e-6 && Math.abs(hundredths) <= 99 && hundredths % 2 != 0
            ? hundredths / 100.0 : Double.NaN;
      } catch (NumberFormatException | NullPointerException e) {
        return Double.NaN;
      }
    }

    @Override
    public String refuse(String pattern) {
      return Double.isNaN(parse(pattern))
          ? "A Blinkin pattern is one of REV's 100 values: -0.99 to 0.99 in steps of 0.02." : null;
    }

    @Override
    public void showTry(String pattern, double t) {
      double v = get.getAsDouble();
      if (!trying) {
        team = v;
      } else if (Double.compare(v, ours) != 0) {
        team = v;   // the team's code set a new value this loop: hand back to that one
      }
      trying = true;
      ours = parse(pattern);
      set.accept(ours);
    }

    @Override
    public void handBack() {
      if (trying && Double.isFinite(team)) {
        set.accept(team);
      }
      trying = false;
      ours = Double.NaN;
    }
  }

  /**
   * An addressable strip (WS2812 and the like) driven by WPILib's AddressableLED: its colors are
   * the team's buffer. A try is a color ({@code #rrggbb}), {@code rainbow}, {@code walk} (the first
   * LED red and one white LED walking the strip, to check its length and direction) or {@code off};
   * it is drawn in a buffer of its own and sent instead of the team's until it ends.
   */
  final class Strip implements LedDevice {
    /** The most LEDs the laptop is sent: a longer strip is sampled evenly. */
    public static final int MAX_SHOWN = 120;
    /** How fast {@code walk} moves, LEDs a second. */
    static final double WALK_PER_S = 10;
    private final AddressableLEDBuffer team;
    private final Consumer<AddressableLEDBuffer> send;
    private final AddressableLEDBuffer ours;
    private boolean trying;

    public Strip(AddressableLEDBuffer team, Consumer<AddressableLEDBuffer> send) {
      this.team = team;
      this.send = send;
      this.ours = new AddressableLEDBuffer(team.getLength());
    }

    @Override
    public String kind() {
      return "STRIP";
    }

    @Override
    public String info() {
      return team.getLength() + " LED" + (team.getLength() == 1 ? "" : "s");
    }

    @Override
    public String code() {
      return hex(team);
    }

    /** A buffer's colors as {@code rrggbb} an LED, at most {@link #MAX_SHOWN} of them, sampled evenly. */
    static String hex(AddressableLEDBuffer b) {
      int n = b.getLength();
      int k = Math.min(n, MAX_SHOWN);
      StringBuilder s = new StringBuilder(6 * k);
      for (int j = 0; j < k; j++) {
        int i = k == n ? j : (int) ((long) j * n / k);
        s.append(String.format(Locale.ROOT, "%02x%02x%02x", b.getRed(i), b.getGreen(i), b.getBlue(i)));
      }
      return s.toString();
    }

    @Override
    public String refuse(String pattern) {
      String p = pattern == null ? "" : pattern.trim().toLowerCase(Locale.ROOT);
      if (p.equals("rainbow") || p.equals("walk") || p.equals("off") || rgb(p) >= 0) {
        return null;
      }
      return "A strip's try is a color (#rrggbb), rainbow, walk or off.";
    }

    /** {@code #rrggbb} as a number, or -1. */
    static int rgb(String p) {
      if (p.length() != 7 || p.charAt(0) != '#') {
        return -1;
      }
      try {
        return Integer.parseInt(p.substring(1), 16);
      } catch (NumberFormatException e) {
        return -1;
      }
    }

    @Override
    public void showTry(String pattern, double t) {
      String p = pattern.trim().toLowerCase(Locale.ROOT);
      int n = ours.getLength();
      if (p.equals("rainbow")) {
        int shift = (int) (t * 90);
        for (int i = 0; i < n; i++) {
          ours.setHSV(i, ((i * 180 / Math.max(n, 1)) + shift) % 180, 255, 128);
        }
      } else if (p.equals("walk")) {
        int at = n == 0 ? 0 : (int) (t * WALK_PER_S) % n;
        for (int i = 0; i < n; i++) {
          ours.setRGB(i, 0, 0, 0);
        }
        if (n > 0) {
          ours.setRGB(0, 128, 0, 0);
          ours.setRGB(at, 128, 128, 128);
        }
      } else {
        int c = p.equals("off") ? 0 : rgb(p);
        for (int i = 0; i < n; i++) {
          ours.setRGB(i, (c >> 16) & 255, (c >> 8) & 255, c & 255);
        }
      }
      trying = true;
      send.accept(ours);
    }

    @Override
    public String shown() {
      return hex(trying ? ours : team);
    }

    @Override
    public void handBack() {
      if (trying) {
        send.accept(team);
      }
      trying = false;
    }
  }

  /**
   * A REV PDH's switchable channel (12 V, up to 15 A; REV's PDH specs, docs.revrobotics.com/ion-control/pdh/specs),
   * powering a 12 V strip: {@code on} or {@code off}. The PDH says which it is, so that is both what
   * the code last asked for and what it reports back. The switch takes at most about ten changes a
   * second, so a try sets it once when it starts and once when it hands back; the team's code that
   * sets it every loop wins over a try (the dashboard then shows it reporting the team's state).
   * WPILib's simulator ignores the switch and always reads it off (its HAL's sim
   * PowerDistribution.cpp), so there a switch is built unreadable and says {@link #NOT_READ}.
   */
  final class Switch implements LedDevice {
    /** The code and the state of a switch that can't be read: in the simulator. */
    public static final String NOT_READ = "unread";
    private final BooleanSupplier get;
    private final Consumer<Boolean> set;
    private final String where;
    private final boolean readable;
    private boolean team;
    private Boolean ours;

    public Switch(BooleanSupplier get, Consumer<Boolean> set, String where) {
      this(get, set, where, true);
    }

    /** {@code readable} false: the switch can't be read back (the simulator), so it never claims on or off. */
    public Switch(BooleanSupplier get, Consumer<Boolean> set, String where, boolean readable) {
      this.get = get;
      this.set = set;
      this.where = where;
      this.readable = readable;
    }

    @Override
    public String kind() {
      return "PDH";
    }

    @Override
    public String info() {
      return where;
    }

    static String word(boolean on) {
      return on ? "on" : "off";
    }

    @Override
    public String code() {
      if (!readable) {
        return NOT_READ;
      }
      if (ours == null) {
        team = get.getAsBoolean();
      }
      return word(team);
    }

    @Override
    public String shown() {
      return ours != null ? word(ours) : code();
    }

    @Override
    public String reported() {
      return readable ? "ok|" + word(get.getAsBoolean()) : "ok|not read: the simulator doesn't model the switch";
    }

    @Override
    public String refuse(String pattern) {
      String p = pattern == null ? "" : pattern.trim().toLowerCase(Locale.ROOT);
      return p.equals("on") || p.equals("off") ? null : "A switchable channel's try is on or off.";
    }

    @Override
    public void showTry(String pattern, double t) {
      boolean want = pattern.trim().equalsIgnoreCase("on");
      if (ours == null && readable) {
        team = get.getAsBoolean();
      }
      if (ours == null || ours != want) {
        ours = want;
        set.accept(want);
      }
    }

    @Override
    public void handBack() {
      // An unreadable switch's own state isn't known, so there is nothing to put back.
      if (readable && ours != null && ours != team) {
        set.accept(team);
      }
      ours = null;
    }
  }

  /**
   * A Limelight camera's LEDs: its {@code ledMode} on NetworkTables, 0 the pipeline's own setting, 1
   * off, 2 blinking, 3 on (Limelight's NetworkTables API, docs.limelightvision.io, Complete
   * NetworkTables API). The camera can't say what its LEDs show; its heartbeat ({@code hb}, one more
   * every frame) says whether it is answering at all. The LL3G, LL3A and LL4 have no illumination LEDs.
   */
  final class Limelight implements LedDevice {
    /** ledMode's values, in order. */
    static final String[] WORDS = {"pipeline", "off", "blink", "on"};
    /** The heartbeat must change within this long, seconds, for the camera to count as answering. */
    static final double ANSWER_S = 1.0;
    private final DoubleSupplier get;
    private final DoubleConsumer set;
    private final DoubleSupplier heartbeat;
    private final DoubleSupplier clock;
    private final String table;
    private double team = Double.NaN;
    private double ours = Double.NaN;
    private boolean trying;
    private double lastBeat = Double.NaN;
    private double lastBeatAt = Double.NEGATIVE_INFINITY;

    public Limelight(DoubleSupplier get, DoubleConsumer set, DoubleSupplier heartbeat, DoubleSupplier clock, String table) {
      this.get = get;
      this.set = set;
      this.heartbeat = heartbeat;
      this.clock = clock;
      this.table = table;
    }

    @Override
    public String kind() {
      return "LIMELIGHT";
    }

    @Override
    public String info() {
      return "NetworkTables " + table;
    }

    static String word(double v) {
      long i = Double.isFinite(v) ? Math.round(v) : -1;
      return i >= 0 && i < WORDS.length ? WORDS[(int) i] : "";
    }

    static double mode(String pattern) {
      String p = pattern == null ? "" : pattern.trim().toLowerCase(Locale.ROOT);
      for (int i = 0; i < WORDS.length; i++) {
        if (WORDS[i].equals(p)) {
          return i;
        }
      }
      return Double.NaN;
    }

    @Override
    public String code() {
      if (!trying) {
        team = get.getAsDouble();
      }
      return word(team);
    }

    @Override
    public String shown() {
      return trying ? word(ours) : code();
    }

    @Override
    public String reported() {
      double beat = heartbeat.getAsDouble();
      double now = clock.getAsDouble();
      if (Double.isNaN(beat)) {
        return "bad|no answer: nothing on " + table + "/hb";
      }
      if (Double.compare(beat, lastBeat) != 0) {
        lastBeat = beat;
        lastBeatAt = now;
      }
      return now - lastBeatAt <= ANSWER_S ? "ok|camera answering" : "bad|no answer: its heartbeat stopped";
    }

    @Override
    public String refuse(String pattern) {
      return Double.isNaN(mode(pattern)) ? "A Limelight's try is pipeline, off, blink or on." : null;
    }

    @Override
    public void showTry(String pattern, double t) {
      double v = get.getAsDouble();
      if (!trying) {
        team = v;
      } else if (Double.compare(v, ours) != 0) {
        team = v;   // the team's code set a new mode this loop: hand back to that one
      }
      trying = true;
      ours = mode(pattern);
      set.accept(ours);
    }

    @Override
    public void handBack() {
      if (trying) {
        // A team that never set one leaves the camera on its pipeline's own setting (0).
        set.accept(Double.isFinite(team) ? team : 0);
      }
      trying = false;
      ours = Double.NaN;
    }
  }

  /** Another kind with a report of its own: {@link #reporting}. */
  final class Reporting implements LedDevice {
    private final LedDevice inner;
    private final String kind;
    private final String info;
    private final Supplier<String> report;

    public Reporting(LedDevice inner, String kind, String info, Supplier<String> report) {
      this.inner = inner;
      this.kind = kind;
      this.info = info;
      this.report = report;
    }

    @Override
    public String kind() {
      return kind;
    }

    @Override
    public String info() {
      return info;
    }

    @Override
    public String code() {
      return inner.code();
    }

    @Override
    public String shown() {
      return inner.shown();
    }

    @Override
    public String reported() {
      try {
        String r = report.get();
        return r == null ? "" : r;
      } catch (RuntimeException e) {
        return "bad|its report raised " + e.getClass().getSimpleName();
      }
    }

    @Override
    public String refuse(String pattern) {
      return inner.refuse(pattern);
    }

    @Override
    public void showTry(String pattern, double t) {
      inner.showTry(pattern, t);
    }

    @Override
    public void handBack() {
      inner.handBack();
    }
  }
}
