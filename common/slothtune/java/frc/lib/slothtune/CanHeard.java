package frc.lib.slothtune;

import edu.wpi.first.hal.CANStreamMessage;
import edu.wpi.first.hal.can.CANJNI;
import edu.wpi.first.hal.can.CANStreamOverflowException;
import java.util.Locale;
import java.util.function.Consumer;

/**
 * Decisions 428 and 429: when each REV device on the CAN bus was last heard, found by listening
 * only. Nothing is sent, and no device is asked anything.
 *
 * <p><b>Off unless {@code "canHeard": true} is in slothtune.json.</b> Switched on, it opens two of
 * the roboRIO's CAN stream sessions (WPILib's {@code CANJNI.openCANStreamSession}), which queue
 * every frame that matches a filter, and each loop notes the time of the newest frame from each
 * device:
 *
 * <ul>
 *   <li>{@code /SlothTune/Can/Heard} (NetworkTables, ten times a second, when it changed): a
 *       double[] of pairs, a device then the seconds since its newest frame. A SPARK is its CAN id;
 *       the PDH is 800 plus its CAN id (a PDH and a SPARK may share a number). -1 seconds: expected
 *       but never heard. No entries at all: the listener is off (or switched itself off). It is not
 *       published at all while there is no device to list, as in the simulator.
 *   <li>{@code SlothTune/Can/Silent} (match log, when it changes): the devices not heard for more
 *       than {@value #SILENT_S} s, each as {@code device|name}, the device numbered as above and the
 *       name the motor's ("PDH" for the PDH, empty for a SPARK nobody registered).
 *   <li>{@code /SlothTune/Can/Quiet} (NetworkTables, with Heard: ten times a second, when it
 *       changed) and {@code SlothTune/Can/Quiet} (match log, when it changes): a double[] of
 *       triples, a device (numbered as above), how many quiet spells it has had since the listener
 *       started, and the longest of them that has ended, seconds, to a millisecond. No entries: the
 *       listener is off.
 * </ul>
 *
 * <p>Quiet spells are counted because "seconds since" is only a sample: an interruption of 40 to
 * 90 ms can begin and end between two of them and never show. A count only goes up, so it can't be
 * missed. A spell is counted in loops, not in clock time: it begins when a device that has been
 * heard before has had no frame in {@value #QUIET_LOOPS} reads running (or in as many reads as two
 * and a half of its status 0 periods take at {@value #LOOP_S} s a loop, where {@link #expect} gave a
 * longer period), and it is counted once, then. When the device is heard again the spell's length,
 * from the loop of its last frame to the loop that heard it again, is kept if it is the longest. A
 * late robot loop (a garbage collection, an overrun) is therefore not a spell: the sessions queue
 * the frames that arrived meanwhile, and the late read finds them. A read that failed counts for
 * nothing. A spell still going is in the count but not yet in the longest; a device expected and
 * never heard is not counted (its -1 in Heard says so).
 *
 * <p>Which frames count, and how it is known they are the device's own. A FRC CAN id is device type
 * (bits 24-28), manufacturer (16-23), API class (10-15), API index (6-9) and device number (0-5).
 * Only two kinds are let in: a SPARK's periodic status frames (type 2, REV's manufacturer 5, API
 * class 46: status 0 to 9 are its indexes, as in the URCL logger's source, which filters on the
 * same class) and the PDH's (type 8, manufacturer 5, API class 6, index 0-4: WPILib's
 * {@code PDHFrames.h}). Those are frames only the device sends: what the roboRIO sends to a SPARK
 * (setpoints, parameters, its heartbeat) and to a PDH (clear faults is class 6 index 14, the
 * switched channel class 2, a version request class 9) are other classes or indexes, and a remote
 * request, which carries a flag, is dropped. On the robot the SPARK filter is narrowed to status 0
 * alone (applied output, every 10 ms unless the code changed it), which is one frame in every few
 * the SPARKs send, to keep the cost down.
 *
 * <p>A device is silent when it has not been heard for longer than its limit: {@value #SILENT_S} s,
 * or two and a half of its status 0 periods where the code set a longer one ({@link #expect}). A
 * device that was expected and has never been heard is silent once the listener has run that long.
 * The time of a frame is the time of the loop that read it, so "seconds since" steps in loops.
 *
 * <p>It measures its own cost with the loop's lap timer ({@link #cost}) and, if that averages over
 * {@value #COST_LIMIT_MS} ms a loop across a {@value #COST_WINDOW_S} s window, switches itself off
 * for the rest of the run with one warning. The first window after starting is not judged (the JVM
 * is still compiling it).
 *
 * <p>Limits, stated plainly. None of this has run on a real robot: not the filter numbers on a
 * real bus, not what it costs, and not what the sessions do when the bus is down. In the simulator
 * no frames arrive at all. Only REV SPARKs and the REV PDH are listened for.
 */
final class CanHeard {
  /** Where frames come from: the roboRIO's CAN stream on a robot, a list in the tests. */
  interface Source {
    /** Starts listening; false if it can't. */
    boolean open();

    /**
     * Copies the ids of the frames that arrived since the last call into {@code ids}.
     *
     * @return how many (at most {@code ids.length}; the rest wait for the next call); below zero
     *     when reading failed
     */
    int read(int[] ids);

    void close();
  }

  /** Takes what changed. */
  interface Sink {
    /** Device then seconds since its newest frame, a pair each; empty when the listener is off. */
    void heard(double[] pairs);

    /** The devices silent now, {@code device|name}. */
    void silent(String[] devices);

    /**
     * Device, quiet spells so far, the longest one that has ended in seconds: a triple each; empty
     * when the listener is off. The array is the sink's to keep.
     */
    void quiet(double[] triples);
  }

  static final double SILENT_S = 0.1;
  static final double PUBLISH_S = 0.1;
  static final double COST_LIMIT_MS = 0.5;
  static final double COST_WINDOW_S = 5.0;
  /** The PDH's device number in the lists: this plus its CAN id. */
  static final int PDH_KEY = 800;
  /** Reads in a row with no frame from a device before that is a quiet spell. */
  static final int QUIET_LOOPS = 2;
  /** The robot loop's usual period, seconds: only for turning a status period into a number of reads. */
  static final double LOOP_S = 0.02;
  /** Failed reads in a row before it gives up. */
  static final int MAX_FAILS = 5;
  private static final int NUMBERS = 64;
  private static final int REV = 5;
  private static final int MOTOR_CONTROLLER = 2;
  private static final int POWER_DISTRIBUTION = 8;
  private static final int SPARK_STATUS_CLASS = 46;
  private static final int SPARK_STATUS_FRAMES = 10;
  private static final int PDH_STATUS_CLASS = 6;
  private static final int PDH_STATUS_FRAMES = 5;
  private static final double[] NO_PAIRS = new double[0];
  private static final String[] NO_DEVICES = new String[0];

  private final Source source;
  private final Consumer<String> warn;
  private final int[] ids = new int[512];
  /** By slot: a SPARK's CAN id, or 64 plus a PDH's. */
  private final double[] lastS = new double[2 * NUMBERS];
  private final boolean[] known = new boolean[2 * NUMBERS];
  private final boolean[] silent = new boolean[2 * NUMBERS];
  private final double[] limitS = new double[2 * NUMBERS];
  private final String[] names = new String[2 * NUMBERS];
  /** Quiet spells: the read that last heard each device, reads missed since, and the tally. */
  private final int[] heardTick = new int[2 * NUMBERS];
  private final int[] missed = new int[2 * NUMBERS];
  private final int[] quietLoops = new int[2 * NUMBERS];
  private final boolean[] inSpell = new boolean[2 * NUMBERS];
  private final int[] quietCount = new int[2 * NUMBERS];
  private final double[] quietLongestS = new double[2 * NUMBERS];
  private int tick;
  private double[] triples = NO_PAIRS;
  private double[] quietSent = NO_PAIRS;
  private int knownCount;
  private boolean on;
  private boolean opened;
  private double startedS;
  private int fails;
  private double nowS;
  private double lastPublishS = Double.NEGATIVE_INFINITY;
  private boolean heardDue;
  private boolean silentChanged;
  private boolean wentOff;
  private double[] pairs = NO_PAIRS;
  private double[] sent = NO_PAIRS;
  private long costNs;
  private int costLoops;
  private double costWindowS = Double.NaN;
  private boolean firstWindow = true;

  /**
   * @param warn takes the one line said when it switches itself off
   */
  CanHeard(Source source, Consumer<String> warn) {
    this.source = source;
    this.warn = warn;
    java.util.Arrays.fill(lastS, Double.NaN);
    java.util.Arrays.fill(limitS, SILENT_S);
    java.util.Arrays.fill(names, "");
    java.util.Arrays.fill(quietLoops, QUIET_LOOPS);
  }

  /** Starts listening at the next {@link #update}. Until this is called nothing is opened or read. */
  void switchOn() {
    on = true;
  }

  /** Whether it is listening (switched on, and not switched off by its cost or a failure). */
  boolean on() {
    return on;
  }

  /**
   * Which device a frame is from, as a slot (a SPARK's CAN id, 64 plus a PDH's), or -1 for a frame
   * that doesn't count: not a REV SPARK's or PDH's periodic status frame, or a remote request.
   */
  static int slot(int messageId) {
    if ((messageId & (CANJNI.CAN_IS_FRAME_REMOTE | CANJNI.CAN_IS_FRAME_11BIT)) != 0) {
      return -1;
    }
    if (((messageId >>> 16) & 0xFF) != REV) {
      return -1;
    }
    int type = (messageId >>> 24) & 0x1F;
    int apiClass = (messageId >>> 10) & 0x3F;
    int apiIndex = (messageId >>> 6) & 0xF;
    int number = messageId & 0x3F;
    if (type == MOTOR_CONTROLLER && apiClass == SPARK_STATUS_CLASS && apiIndex < SPARK_STATUS_FRAMES) {
      return number;
    }
    if (type == POWER_DISTRIBUTION && apiClass == PDH_STATUS_CLASS && apiIndex < PDH_STATUS_FRAMES) {
      return NUMBERS + number;
    }
    return -1;
  }

  /** A slot's number in the lists: a SPARK's CAN id, {@value #PDH_KEY} plus a PDH's. */
  static int device(int slot) {
    return slot < NUMBERS ? slot : PDH_KEY + slot - NUMBERS;
  }

  /**
   * Says a device should be there, so it is listed, and counted silent, before it is ever heard.
   *
   * @param periodS its status 0 period where the code set one, seconds; NaN or less when unknown:
   *     the limit is then {@value #SILENT_S} s, and a quiet spell {@value #QUIET_LOOPS} reads
   */
  void expect(boolean pdh, int canId, String name, double periodS) {
    if (canId < 0 || canId >= NUMBERS) {
      return;
    }
    int slot = pdh ? NUMBERS + canId : canId;
    if (!known[slot]) {
      known[slot] = true;
      knownCount++;
    }
    names[slot] = name == null ? "" : StickyLog.safe(name);
    limitS[slot] = Math.max(SILENT_S, periodS > 0 ? 2.5 * periodS : 0);
    quietLoops[slot] = Math.max(QUIET_LOOPS, periodS > 0 ? (int) Math.ceil(2.5 * periodS / LOOP_S - 1e-9) : 0);
  }

  /** Call every loop: reads the frames that came in, works out who is silent, and counts quiet spells. */
  void update(double nowS) {
    if (!on) {
      return;
    }
    this.nowS = nowS;
    if (!opened) {
      if (!source.open()) {
        off("[slothtune] The CAN listener could not open its sessions: switched off.");
        return;
      }
      opened = true;
      startedS = nowS;
    }
    int n = source.read(ids);
    if (n < 0) {
      if (++fails >= MAX_FAILS) {
        off("[slothtune] The CAN listener could not read the bus " + MAX_FAILS
            + " loops running: switched off.");
        return;
      }
    } else {
      fails = 0;
    }
    tick++;
    for (int i = 0; i < n; i++) {
      int slot = slot(ids[i]);
      if (slot < 0) {
        continue;
      }
      if (inSpell[slot]) {
        // Heard again: the spell ran from the loop of its last frame to this one.
        inSpell[slot] = false;
        quietLongestS[slot] = Math.max(quietLongestS[slot], nowS - lastS[slot]);
      }
      missed[slot] = 0;
      heardTick[slot] = tick;
      lastS[slot] = nowS;
      if (!known[slot]) {
        known[slot] = true;
        knownCount++;
      }
    }
    for (int slot = 0; slot < known.length; slot++) {
      if (known[slot]) {
        double since = nowS - (Double.isNaN(lastS[slot]) ? startedS : lastS[slot]);
        boolean quiet = since > limitS[slot] + 1e-9;
        if (quiet != silent[slot]) {
          silent[slot] = quiet;
          silentChanged = true;
        }
        // A quiet spell is counted in reads, not seconds, so a late loop is not one: only a device
        // heard before, only a read that worked, and once, when it begins.
        if (n >= 0 && heardTick[slot] != tick && !Double.isNaN(lastS[slot]) && !inSpell[slot]
            && ++missed[slot] >= quietLoops[slot]) {
          inSpell[slot] = true;
          quietCount[slot]++;
        }
      }
    }
    if (nowS - lastPublishS >= PUBLISH_S - 1e-9) {
      lastPublishS = nowS;
      heardDue = true;
    }
  }

  /**
   * Adds what this loop's listening cost (the lap timer's nanoseconds); over a window, an average
   * above {@value #COST_LIMIT_MS} ms switches it off with one warning.
   */
  void cost(long ns, double nowS) {
    if (!on) {
      return;
    }
    if (Double.isNaN(costWindowS)) {
      costWindowS = nowS;
    }
    costNs += ns;
    costLoops++;
    if (nowS - costWindowS < COST_WINDOW_S) {
      return;
    }
    double ms = costNs / 1e6 / costLoops;
    costNs = 0;
    costLoops = 0;
    costWindowS = nowS;
    if (firstWindow) {
      firstWindow = false;
    } else if (ms > COST_LIMIT_MS) {
      off(String.format(Locale.ROOT, "[slothtune] The CAN listener took %.2f ms a loop (its limit is"
          + " %.1f): switched off until the robot code restarts.", ms, COST_LIMIT_MS));
    }
  }

  private void off(String why) {
    on = false;
    wentOff = true;
    if (opened) {
      opened = false;
      source.close();
    }
    warn.accept(why);
  }

  /** Whether {@link #drain} has anything to hand over. */
  boolean dirty() {
    return heardDue || silentChanged || wentOff;
  }

  /**
   * Hands over the list and the quiet spells ten times a second, each if it changed, and the silent
   * devices when they change.
   */
  void drain(Sink sink) {
    if (wentOff) {
      wentOff = false;
      heardDue = false;
      silentChanged = false;
      sent = NO_PAIRS;
      quietSent = NO_PAIRS;
      sink.heard(NO_PAIRS);
      sink.silent(NO_DEVICES);
      sink.quiet(NO_PAIRS);
      return;
    }
    if (heardDue) {
      heardDue = false;
      if (pairs.length != 2 * knownCount) {
        pairs = new double[2 * knownCount];
      }
      int k = 0;
      for (int slot = 0; slot < known.length; slot++) {
        if (known[slot]) {
          pairs[k++] = device(slot);
          pairs[k++] = Double.isNaN(lastS[slot]) ? -1 : Math.round((nowS - lastS[slot]) * 1000.0) / 1000.0;
        }
      }
      if (!java.util.Arrays.equals(pairs, sent)) {
        if (sent.length != pairs.length) {
          sent = new double[pairs.length];
        }
        System.arraycopy(pairs, 0, sent, 0, pairs.length);
        sink.heard(pairs);
      }
      if (triples.length != 3 * knownCount) {
        triples = new double[3 * knownCount];
      }
      k = 0;
      for (int slot = 0; slot < known.length; slot++) {
        if (known[slot]) {
          triples[k++] = device(slot);
          triples[k++] = quietCount[slot];
          triples[k++] = Math.round(quietLongestS[slot] * 1000.0) / 1000.0;
        }
      }
      if (!java.util.Arrays.equals(triples, quietSent)) {
        quietSent = triples.clone();
        sink.quiet(quietSent);
      }
    }
    if (silentChanged) {
      silentChanged = false;
      int count = 0;
      for (int slot = 0; slot < known.length; slot++) {
        if (known[slot] && silent[slot]) {
          count++;
        }
      }
      String[] out = new String[count];
      int k = 0;
      for (int slot = 0; slot < known.length; slot++) {
        if (known[slot] && silent[slot]) {
          out[k++] = device(slot) + "|" + names[slot];
        }
      }
      sink.silent(out);
    }
  }

  /**
   * Seconds since the PDH's newest frame: since listening began if it has never been heard; NaN
   * when the listener is off or knows of no PDH.
   */
  double pdhSinceS(double nowS) {
    if (!on || !opened) {
      return Double.NaN;
    }
    double best = Double.NaN;
    for (int slot = NUMBERS; slot < known.length; slot++) {
      if (known[slot]) {
        double since = nowS - (Double.isNaN(lastS[slot]) ? startedS : lastS[slot]);
        if (Double.isNaN(best) || since < best) {
          best = since;
        }
      }
    }
    return best;
  }

  /**
   * The roboRIO's CAN stream: two sessions, one for every SPARK's status 0 frame and one for the
   * PDH's status frames. Reading one copies out what its queue holds; nothing is sent on the bus.
   */
  static final class Hal implements Source {
    /** Type 2 (motor controller), REV, API class 46, index 0, any device number. */
    static final int SPARK_ID = (MOTOR_CONTROLLER << 24) | (REV << 16) | (SPARK_STATUS_CLASS << 10);
    static final int SPARK_MASK = 0x1FFFFFC0;
    /** Type 8 (power distribution), REV, API class 6, any index (the read drops all but 0-4). */
    static final int PDH_ID = (POWER_DISTRIBUTION << 24) | (REV << 16) | (PDH_STATUS_CLASS << 10);
    static final int PDH_MASK = 0x1FFFFC00;
    /** Frames each queue can hold between reads: about a third of a second of a full robot's. */
    private static final int SPARK_QUEUE = 512;
    private static final int PDH_QUEUE = 128;
    private final CANStreamMessage[] buffer = new CANStreamMessage[256];
    private int spark;
    private int pdh;

    Hal() {
      for (int i = 0; i < buffer.length; i++) {
        buffer[i] = new CANStreamMessage();
      }
    }

    @Override
    public boolean open() {
      try {
        spark = CANJNI.openCANStreamSession(SPARK_ID, SPARK_MASK, SPARK_QUEUE);
        pdh = CANJNI.openCANStreamSession(PDH_ID, PDH_MASK, PDH_QUEUE);
        return true;
      } catch (RuntimeException | LinkageError e) {
        return false;
      }
    }

    @Override
    public int read(int[] ids) {
      int n = take(spark, ids, 0);
      return n < 0 ? n : take(pdh, ids, n);
    }

    private int take(int session, int[] ids, int at) {
      int room = Math.min(buffer.length, ids.length - at);
      if (room <= 0) {
        return at;
      }
      int got;
      try {
        got = CANJNI.readCANStreamSession(session, buffer, room);
      } catch (CANStreamOverflowException e) {
        got = e.getMessagesRead();  // the queue overflowed: what was read is still good
      } catch (RuntimeException e) {
        return -1;
      }
      int end = at;
      for (int i = 0; i < Math.min(got, room); i++) {
        ids[end++] = buffer[i].messageID;
      }
      return end;
    }

    @Override
    public void close() {
      try {
        CANJNI.closeCANStreamSession(spark);
        CANJNI.closeCANStreamSession(pdh);
      } catch (RuntimeException | LinkageError e) {
        // Nothing more to do: it is not read again.
      }
    }
  }
}
