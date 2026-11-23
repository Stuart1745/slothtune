package frc.lib.slothtune;

import edu.wpi.first.wpilibj.AddressableLED;
import edu.wpi.first.wpilibj.AddressableLEDBuffer;
import edu.wpi.first.wpilibj.motorcontrol.PWMMotorController;
import java.util.Locale;
import java.util.function.Consumer;
import java.util.function.DoubleConsumer;
import java.util.function.DoubleSupplier;

/**
 * An LED controller the dashboard shows and can try a pattern on: register one with
 * {@code SlothTune.led(...)}. Each kind says what the team's code asks it to show, in its own words,
 * and can show a try from the dashboard for a few seconds and then hand back.
 *
 * <p>Two kinds come with the library: a REV Blinkin LED Driver (REV-11-1105) on a PWM port, and an
 * addressable strip driven by WPILib's {@link AddressableLED}. Another kind implements this
 * interface, names its own {@link #kind}, and the laptop learns to draw it.
 *
 * <p>The dashboard shows what the code asked for. A Blinkin can't say what it shows: it has no way
 * back to the robot. A strip shows the colors its buffer holds once the code calls setData.
 */
public interface LedDevice {
  /** What it is, for the laptop to draw: {@code BLINKIN} or {@code STRIP}, or a new kind's own word. */
  String kind();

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
}
