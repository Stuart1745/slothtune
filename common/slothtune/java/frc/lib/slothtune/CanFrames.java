package frc.lib.slothtune;

import java.util.ArrayList;
import java.util.List;

/**
 * Decision 433: what a CAN bus-load budget is worked out from: how often each SPARK sends each of
 * its ten periodic status frames. Logged as {@code SlothTune/Can/Frames} once at startup, and again
 * when the library itself changes a period (a test speeding the signals up, and putting them back).
 *
 * <p>One entry per SPARK the motor guard watches: {@code name|canId|periods}. {@code periods} is
 * ten numbers joined by commas, the period in milliseconds of status 0 to status 9 in order, each
 * with up to two marks after it:
 *
 * <ul>
 *   <li>no mark: read from the SPARK at startup (or set by this library since), and the frame is
 *       sent: it is one of status 0, 1 and 2, whose signals the motor guard reads all the time, or
 *       its always-on switch is set;
 *   <li>{@code d}: not read (the SPARK didn't answer): REVLib 2026's documented default for that
 *       frame, which is 10 ms for status 0, 250 for status 1, 100 for status 9 and 20 for the rest;
 *   <li>{@code ?}: REVLib sends this frame only if the robot code reads one of its signals, and
 *       whether it does can't be told from here. A budget that counts it is the cautious one.
 * </ul>
 *
 * <p>What rides in each frame (REVLib 2026): 0 applied output, bus voltage, current, temperature,
 * limit switches; 1 faults and warnings; 2 the motor's own encoder; 3 the analog sensor; 4 the
 * external or alternate encoder; 5 the absolute encoder; 6 its duty cycle input; 7 the I
 * accumulator; 8 the setpoint; 9 the MAXMotion setpoint.
 *
 * <p>Limits, stated plainly. The periods are read from each SPARK once, when the robot code starts
 * (parameter reads over CAN, about seventeen a SPARK, before the robot loop runs), never in the
 * loop. So a period the team's own code changes later is not seen; only this library's own changes
 * are followed. Not run on a real robot: how long those reads take at startup is unmeasured.
 */
final class CanFrames {
  /** Takes the entries when they change. */
  interface Sink {
    void frames(String[] lines);
  }

  static final int FRAMES = 10;
  /** REVLib 2026's documented default period of each status frame, ms. */
  private static final int[] DEFAULT_MS = {10, 250, 20, 20, 20, 20, 20, 20, 20, 100};
  /** Status 0, 1 and 2: the motor guard reads their signals all the time, so they are sent. */
  static final int GUARD_READS = 3;

  /** REVLib 2026's documented default periods, a new array. */
  static int[] defaults() {
    return DEFAULT_MS.clone();
  }

  /**
   * The {@code periods} field: each frame's period, {@code d} after one that wasn't read or set,
   * {@code ?} after one sent only if the code reads its signals.
   */
  static String periods(int[] ms, boolean[] known, boolean[] alwaysOn) {
    StringBuilder out = new StringBuilder(48);
    for (int f = 0; f < FRAMES; f++) {
      if (f > 0) {
        out.append(',');
      }
      out.append(ms[f]);
      if (!known[f]) {
        out.append('d');
      }
      if (f >= GUARD_READS && !alwaysOn[f]) {
        out.append('?');
      }
    }
    return out.toString();
  }

  private static final class Entry {
    final MotorGuard.Motor motor;
    String periods = "";

    Entry(MotorGuard.Motor motor) {
      this.motor = motor;
    }
  }

  private final List<Entry> entries = new ArrayList<>();
  private boolean changed;
  private boolean first = true;

  /** Call every loop: notes whether any SPARK's periods changed. It reads nothing from the bus. */
  void update(MotorGuard guard) {
    if (first || guard.motorCount() != entries.size()) {
      first = false;
      entries.clear();
      for (MotorGuard.Motor m : guard.motors()) {
        entries.add(new Entry(m));
      }
      changed = true;
    }
    for (int i = 0; i < entries.size(); i++) {
      Entry e = entries.get(i);
      String now = e.motor.framePeriods();
      if (!now.equals(e.periods)) {
        e.periods = now;
        changed = true;
      }
    }
  }

  /** Whether {@link #drain} has anything to hand over. */
  boolean dirty() {
    return changed;
  }

  /** Hands over every SPARK's entry; a motor whose controller can't say has none. */
  void drain(Sink sink) {
    if (!changed) {
      return;
    }
    changed = false;
    List<String> lines = new ArrayList<>();
    for (Entry e : entries) {
      if (!e.periods.isEmpty()) {
        lines.add(StickyLog.safe(e.motor.name) + "|" + e.motor.canId() + "|" + e.periods);
      }
    }
    sink.frames(lines.toArray(new String[0]));
  }
}
