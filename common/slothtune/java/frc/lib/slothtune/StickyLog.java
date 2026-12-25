package frc.lib.slothtune;

import java.util.ArrayList;
import java.util.List;
import java.util.function.LongSupplier;

/**
 * Decisions 431 and 437: every watched SPARK's faults and warnings, the ones happening now and the
 * ones it remembers (sticky), as the raw words it sends and as names, for the match log and the
 * laptop; and what each SPARK still remembered when the robot code started.
 *
 * <ul>
 *   <li>{@code Motors/<name>/Faults}, {@code StickyFaults}, {@code Warnings} and
 *       {@code StickyWarnings}: each word as REVLib gives it ({@code rawBits}); and
 *       {@code FaultNames}, {@code StickyFaultNames}, {@code WarningNames} and
 *       {@code StickyWarningNames}: the names of the bits that are set. Written when a word changes
 *       and once a second.
 *   <li>{@code /SlothTune/Motors/Sticky} (NetworkTables): one entry per motor,
 *       {@code name|faults|stickyFaults|warnings|stickyWarnings}, the names in each field joined by
 *       commas, for a laptop plugged in after a match. Published when any of it changes.
 *   <li>{@code SlothTune/Boot/Report}: once, about two seconds after the code starts, one entry per
 *       motor, {@code name|present|firmware|stickyFaults|stickyWarnings}: what the SPARK remembered
 *       from before this run ({@code present} is 1 or 0: whether it was heard on the CAN bus).
 * </ul>
 *
 * <p>The names are REVLib's own. Faults: {@code other}, {@code motorType}, {@code sensor},
 * {@code can}, {@code temperature}, {@code gateDriver}, {@code escEeprom}, {@code firmware}.
 * Warnings: {@code brownout}, {@code overcurrent}, {@code escEeprom}, {@code extEeprom},
 * {@code sensor}, {@code stall}, {@code hasReset}, {@code other}. A bit REVLib has no name for is
 * {@code bit8} and so on.
 *
 * <p>Nothing here asks the SPARK anything: the four words ride in its periodic status 1 frame
 * (faults and warnings; every 250 ms unless the code set another period), which the motor guard
 * already uses, and REVLib hands back the newest one it received. So a word can be a status 1
 * period old, plus the tenth of a second between the guard's reads.
 *
 * <p>Limits, stated plainly. A sticky bit says the fault happened at some time since the bits were
 * last cleared, not when. The library itself clears them at three moments, none of them new: once
 * at startup after reading them (that reading is the boot report), each time it sees a SPARK has
 * rebooted (so the next reboot can be seen; the words are read just before, so the log has them),
 * and when the laptop's Clear sticky faults is pressed. While a SPARK is off the bus its words stay
 * as last heard. None of this has run on a real robot; a simulated SPARK reports no words, and its
 * fields are empty.
 */
final class StickyLog {
  /** Takes what changed. */
  interface Sink {
    /** One motor's four words (faults, sticky faults, warnings, sticky warnings) and their set bits' names. */
    void motor(String name, int[] words, String[][] names);

    /** Every motor's line, {@code name|faults|stickyFaults|warnings|stickyWarnings}. */
    void lines(String[] lines);
  }

  /** The words of a controller that can't say: every bit set, which no SPARK sends. */
  static final long UNKNOWN = -1L;
  /** REVLib's {@code SparkBase.Faults}, bit 0 first (checked against REVLib 2026.0.5 by a unit test). */
  static final String[] FAULT_NAMES = {"other", "motorType", "sensor", "can", "temperature", "gateDriver",
      "escEeprom", "firmware"};
  /** REVLib's {@code SparkBase.Warnings}, bit 0 first. */
  static final String[] WARNING_NAMES = {"brownout", "overcurrent", "escEeprom", "extEeprom", "sensor", "stall",
      "hasReset", "other"};
  /** How often every motor's words are written again whether or not they changed, seconds. */
  static final double REFRESH_S = 1.0;
  private static final String[] NONE = new String[0];

  private static final class Entry {
    final MotorGuard.Motor motor;
    /** Never a value a motor gives, so the first look always counts as a change. */
    long bits = Long.MIN_VALUE;
    boolean changed;
    final int[] words = new int[4];
    final String[][] names = {NONE, NONE, NONE, NONE};
    String line = "";

    Entry(MotorGuard.Motor motor) {
      this.motor = motor;
    }
  }

  private final List<Entry> entries = new ArrayList<>();
  private double lastRefreshS = Double.NEGATIVE_INFINITY;
  private boolean refresh;
  private boolean linesChanged;

  /**
   * The four words in one number, 16 bits each from the bottom: faults, sticky faults, warnings,
   * sticky warnings. {@link MotorGuard.MotorChannel#faultBits} hands them over this way.
   */
  static long pack(int faults, int sticky, int warnings, int stickyWarnings) {
    return (faults & 0xFFFFL) | ((sticky & 0xFFFFL) << 16) | ((warnings & 0xFFFFL) << 32)
        | ((stickyWarnings & 0xFFFFL) << 48);
  }

  /** One of the four words: 0 faults, 1 sticky faults, 2 warnings, 3 sticky warnings. */
  static int word(long bits, int which) {
    return (int) (bits >>> (16 * which)) & 0xFFFF;
  }

  /** The names of the bits set in a word; a bit past the last name is {@code bit8} and so on. */
  static String[] names(int word, String[] table) {
    int w = word & 0xFFFF;
    if (w == 0) {
      return NONE;
    }
    String[] out = new String[Integer.bitCount(w)];
    int k = 0;
    for (int bit = 0; bit < 16; bit++) {
      if ((w & (1 << bit)) != 0) {
        out[k++] = bit < table.length ? table[bit] : "bit" + bit;
      }
    }
    return out;
  }

  /**
   * Call every loop: notes whose words changed since last loop (the guard reads them ten times a
   * second), and once a second marks them all to be written again. A quiet loop compares one number
   * a motor and builds nothing.
   */
  void update(double nowS, MotorGuard guard) {
    if (guard.motorCount() != entries.size()) {
      entries.clear();
      for (MotorGuard.Motor m : guard.motors()) {
        entries.add(new Entry(m));
      }
      linesChanged = true;
    }
    for (int i = 0; i < entries.size(); i++) {
      Entry e = entries.get(i);
      long bits = e.motor.faultBits();
      if (bits != e.bits) {
        e.bits = bits;
        e.changed = true;
        linesChanged = true;
        for (int w = 0; w < 4; w++) {
          e.words[w] = bits == UNKNOWN ? 0 : word(bits, w);
          e.names[w] = names(e.words[w], w < 2 ? FAULT_NAMES : WARNING_NAMES);
        }
        e.line = line(e.motor.name, e.names);
      }
    }
    if (nowS - lastRefreshS >= REFRESH_S) {
      lastRefreshS = nowS;
      refresh = true;
    }
  }

  /** Whether {@link #drain} has anything to hand over. */
  boolean dirty() {
    return refresh || linesChanged;
  }

  /** Hands over each motor whose words changed (every motor once a second), then the lines if any did. */
  void drain(Sink sink) {
    for (int i = 0; i < entries.size(); i++) {
      Entry e = entries.get(i);
      if ((e.changed || refresh) && e.bits != UNKNOWN) {
        sink.motor(e.motor.name, e.words, e.names);
      }
      e.changed = false;
    }
    refresh = false;
    if (linesChanged) {
      linesChanged = false;
      String[] lines = new String[entries.size()];
      for (int i = 0; i < lines.length; i++) {
        lines[i] = entries.get(i).line;
      }
      sink.lines(lines);
    }
  }

  private static String line(String name, String[][] names) {
    return safe(name) + "|" + String.join(",", names[0]) + "|" + String.join(",", names[1]) + "|"
        + String.join(",", names[2]) + "|" + String.join(",", names[3]);
  }

  /** Text with any {@code |} taken out, so an entry's fields still split. */
  static String safe(String text) {
    return text == null ? "" : text.replace('|', '-');
  }

  /**
   * The boot report: for each motor, {@code name|present|firmware|stickyFaults|stickyWarnings} as
   * its SPARK was found when the code started, before the library cleared anything. A motor that
   * can't say (a simulated one, or one never heard) has both fields empty; {@code present} tells
   * one never heard apart from a clean SPARK.
   */
  static String[] bootReport(List<MotorGuard.Motor> motors) {
    String[] out = new String[motors.size()];
    for (int i = 0; i < out.length; i++) {
      MotorGuard.Motor m = motors.get(i);
      long boot = m.bootBits();
      boolean known = boot != UNKNOWN;
      out[i] = safe(m.name) + "|" + (m.present() ? "1" : "0") + "|" + safe(m.firmware())
          + "|" + (known ? String.join(",", names(word(boot, 1), FAULT_NAMES)) : "")
          + "|" + (known ? String.join(",", names(word(boot, 3), WARNING_NAMES)) : "");
    }
    return out;
  }

  /**
   * Decision 437: one SPARK's sticky words from before the robot code started, read once and then
   * cleared, as the library always has, but only once the words can be trusted.
   *
   * <p>The words ride in the SPARK's status 1 frame, every 250 ms. A SPARK made a moment ago may not
   * have sent one yet: its words then read zero, and clearing at that moment (as the library did
   * until 12-25) wipes what it remembered before anything saw it. So {@link #settle} reads and
   * clears only when the frame has been heard, and until then says it is still pending; the motor
   * guard asks again ten times a second. After {@value #GIVE_UP_ASKS} asks with no frame it reads
   * and clears anyway, as the library used to, so a SPARK whose frame can't be seen is never left
   * with its reboot flag set for good; with no frame and nothing read it stays unknown, not clean.
   *
   * <p>Not verified on a robot: "heard" is REVLib handing back a status 1 frame at all (it hands
   * back none when none has come in for a while, which is how the library already tells a SPARK is
   * off the bus from status 0). If REVLib handed one back before any arrived, this would read and
   * clear at once, exactly as the library did before.
   *
   * <p>A clear takes a frame to show: for {@value #STALE_MS} ms after one (two frames and a margin)
   * the frame in hand may still be from before it, with the reboot flag set. {@link #quiet} says
   * so, and the SPARK's reboot check waits it out, so one power-on is never counted twice.
   */
  static final class Boot {
    /** The SPARK, as much of it as this needs. */
    interface Device {
      /** Whether a fault frame (status 1) has been received. */
      boolean frameHeard();

      int stickyFaults();

      int stickyWarnings();

      /** Clears what it remembers. */
      void clear();
    }

    static final int GIVE_UP_ASKS = 30;
    /** How long after a clear the frame in hand may still be an old one, milliseconds. */
    static final long STALE_MS = 600;
    private final Device device;
    private final LongSupplier nanos;
    private boolean pending = true;
    private long bits = UNKNOWN;
    private int asks;
    private boolean everCleared;
    private long clearedNs;

    Boot(Device device) {
      this(device, System::nanoTime);
    }

    /** For tests: with a clock of their own, nanoseconds. */
    Boot(Device device, LongSupplier nanos) {
      this.device = device;
      this.nanos = nanos;
    }

    /**
     * Reads what it remembered and clears it, if its frame is in (or the wait has run out).
     *
     * @return true on the one call that read it
     */
    synchronized boolean settle() {
      if (!pending) {
        return false;
      }
      // Heard before the words are read: a frame that lands between the two is caught next time.
      boolean heard = device.frameHeard();
      // Asking for the words is also what makes REVLib turn the frame on, if nothing has yet.
      int faults = device.stickyFaults();
      int warnings = device.stickyWarnings();
      if (!heard && ++asks < GIVE_UP_ASKS) {
        return false;
      }
      pending = false;
      // Never heard and nothing read is not "clean": the words of a SPARK that isn't there read zero.
      bits = heard || faults != 0 || warnings != 0 ? pack(0, faults, 0, warnings) : UNKNOWN;
      device.clear();
      cleared();
      return true;
    }

    /** Notes that its faults were just cleared, by this or by anything else. */
    synchronized void cleared() {
      everCleared = true;
      clearedNs = nanos.getAsLong();
    }

    /** Whether a clear is too fresh to trust the frame in hand: it may be from before the clear. */
    synchronized boolean quiet() {
      return everCleared && nanos.getAsLong() - clearedNs < STALE_MS * 1_000_000L;
    }

    /** Stops waiting, when its faults were cleared by hand first: there is nothing left to read. */
    synchronized void giveUp() {
      pending = false;
    }

    synchronized boolean pending() {
      return pending;
    }

    /** What it remembered, as {@link StickyLog#pack} (sticky words only); {@link #UNKNOWN} until read. */
    synchronized long bits() {
      return bits;
    }
  }
}
