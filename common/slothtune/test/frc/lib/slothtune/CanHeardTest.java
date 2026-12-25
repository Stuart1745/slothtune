package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/** Decisions 428 and 429: who was last heard on the CAN bus, with a made-up bus. */
class CanHeardTest {
  /** A SPARK's status frame, the PDH's, and frames that must not count. */
  static int sparkStatus(int index, int canId) {
    return 2 << 24 | 5 << 16 | 46 << 10 | index << 6 | canId;
  }

  static int pdhStatus(int index, int canId) {
    return 8 << 24 | 5 << 16 | 6 << 10 | index << 6 | canId;
  }

  /** The bus: the test queues frames, the listener reads them. */
  private static final class Bus implements CanHeard.Source {
    final List<Integer> queue = new ArrayList<>();
    boolean opens = true;
    boolean fails;
    int opened;
    int closed;
    int reads;

    @Override
    public boolean open() {
      opened++;
      return opens;
    }

    @Override
    public int read(int[] ids) {
      reads++;
      if (fails) {
        return -1;
      }
      int n = Math.min(ids.length, queue.size());
      for (int i = 0; i < n; i++) {
        ids[i] = queue.remove(0);
      }
      return n;
    }

    @Override
    public void close() {
      closed++;
    }
  }

  private static final class Seen implements CanHeard.Sink {
    final List<double[]> heard = new ArrayList<>();
    final List<String[]> silent = new ArrayList<>();

    @Override
    public void heard(double[] pairs) {
      heard.add(pairs.clone());
    }

    @Override
    public void silent(String[] devices) {
      silent.add(devices.clone());
    }

    final List<double[]> quiet = new ArrayList<>();

    @Override
    public void quiet(double[] triples) {
      quiet.add(triples.clone());
    }

    double[] lastQuiet() {
      return quiet.get(quiet.size() - 1);
    }

    double[] lastHeard() {
      return heard.get(heard.size() - 1);
    }

    String[] lastSilent() {
      return silent.get(silent.size() - 1);
    }
  }

  private final Bus bus = new Bus();
  private final List<String> warnings = new ArrayList<>();
  private final CanHeard can = new CanHeard(bus, warnings::add);
  private final Seen seen = new Seen();
  private double t = 20;
  /** The frames every loop brings, and what each loop's listening costs, for the lap timer. */
  private int[] everyLoop = {};
  private long costNs = 20_000;

  private void loop(int n) {
    for (int i = 0; i < n; i++) {
      t += 0.02;
      for (int id : everyLoop) {
        bus.queue.add(id);
      }
      can.update(t);
      if (can.dirty()) {
        can.drain(seen);
      }
      can.cost(costNs, t);
    }
  }

  // ------------------------------------------------------------------ which frames count

  @Test
  void onlyADevicesOwnPeriodicStatusFramesCount() {
    assertEquals(12, CanHeard.slot(sparkStatus(0, 12)));
    assertEquals(12, CanHeard.slot(sparkStatus(9, 12)), "any of a SPARK's ten status frames");
    assertEquals(-1, CanHeard.slot(sparkStatus(10, 12)), "not a status frame");
    assertEquals(-1, CanHeard.slot(2 << 24 | 5 << 16 | 2 << 6 | 12), "a SPARK frame of another class");
    assertEquals(-1, CanHeard.slot(2 << 24 | 5 << 16 | 48 << 10 | 12), "and another");
    assertEquals(-1, CanHeard.slot(2 << 24 | 4 << 16 | 46 << 10 | 12), "another maker's motor controller");
    assertEquals(64 + 1, CanHeard.slot(pdhStatus(0, 1)));
    assertEquals(64 + 1, CanHeard.slot(pdhStatus(4, 1)));
    assertEquals(-1, CanHeard.slot(0x8051b80 | 1), "the roboRIO's clear-faults frame to the PDH");
    assertEquals(-1, CanHeard.slot(0x8052600 | 1), "its version request");
    assertEquals(-1, CanHeard.slot(sparkStatus(0, 12) | 0x80000000), "a remote request for the frame");
    assertEquals(0x0205B800, CanHeard.Hal.SPARK_ID, "status 0 of any SPARK, as URCL's filter has the class");
    assertEquals(0x08051800, CanHeard.Hal.PDH_ID, "WPILib's PDHFrames.h: status 0 is 0x8051800");
    assertEquals(0x1FFFFFC0, CanHeard.Hal.SPARK_MASK, "type, maker, class and index; any device number");
    assertEquals(0x1FFFFC00, CanHeard.Hal.PDH_MASK, "type, maker and class; any index, any device number");
    assertEquals(12, CanHeard.device(12));
    assertEquals(801, CanHeard.device(64 + 1), "the PDH is 800 plus its CAN id");
  }

  // ------------------------------------------------------------------ off unless switched on

  @Test
  void itDoesNothingUntilSwitchedOn() {
    everyLoop = new int[] {sparkStatus(0, 3)};
    loop(50);
    assertEquals(0, bus.opened, "no session is opened");
    assertEquals(0, bus.reads);
    assertTrue(seen.heard.isEmpty() && seen.silent.isEmpty());
    assertFalse(can.on());
    assertTrue(Double.isNaN(can.pdhSinceS(t)));
  }

  // ------------------------------------------------------------------ heard and silent

  @Test
  void eachDeviceIsListedWithTheSecondsSinceItsNewestFrame() {
    can.switchOn();
    can.expect(false, 9, "Arm", Double.NaN);
    everyLoop = new int[] {sparkStatus(0, 3), pdhStatus(2, 1)};
    loop(1);
    assertArrayEquals(new double[] {3, 0, 9, -1, 801, 0}, seen.lastHeard(), 1e-9,
        "in order of number, the PDH last; an expected one never heard is -1");
    loop(10);
    assertEquals(1, seen.heard.size(), "nothing changed: not sent again");
    everyLoop = new int[] {pdhStatus(2, 1)};  // SPARK 3 stops
    loop(5);
    double[] now = seen.lastHeard();
    assertEquals(3.0, now[0], 0);
    assertEquals(0.1, now[1], 1e-9, "five loops of 20 ms");
    assertEquals(0.0, now[5], 1e-9);
    int sends = seen.heard.size();
    loop(50);
    assertTrue(seen.heard.size() - sends <= 11, "ten times a second, not every loop: " + (seen.heard.size() - sends));
    assertEquals(1.1, seen.lastHeard()[1], 1e-9);
  }

  @Test
  void aDeviceQuietForOverATenthOfASecondIsSilentUntilItIsHeardAgain() {
    can.switchOn();
    can.expect(false, 3, "Feeder", Double.NaN);
    everyLoop = new int[] {sparkStatus(0, 3), sparkStatus(0, 4)};
    loop(20);
    assertTrue(seen.silent.isEmpty(), "everyone is talking: nothing to log");
    everyLoop = new int[] {sparkStatus(0, 4)};
    loop(5);
    assertTrue(seen.silent.isEmpty(), "0.1 s is not over 0.1 s");
    loop(1);
    assertArrayEquals(new String[] {"3|Feeder"}, seen.lastSilent());
    loop(100);
    assertEquals(1, seen.silent.size(), "logged when it changes, not while it lasts");
    everyLoop = new int[] {};
    loop(7);
    assertArrayEquals(new String[] {"3|Feeder", "4|"}, seen.lastSilent(), "a SPARK nobody registered has no name");
    everyLoop = new int[] {sparkStatus(0, 3), sparkStatus(0, 4)};
    loop(1);
    assertEquals(0, seen.lastSilent().length, "both back");
  }

  @Test
  void anExpectedDeviceNeverHeardIsSilentOnceTheListenerHasRunLongEnough() {
    can.switchOn();
    can.expect(false, 5, "Lift", Double.NaN);
    can.expect(true, 1, "PDH", Double.NaN);
    everyLoop = new int[] {pdhStatus(0, 1)};
    loop(5);
    assertTrue(seen.silent.isEmpty(), "not judged in the first tenth of a second");
    loop(3);
    assertArrayEquals(new String[] {"5|Lift"}, seen.lastSilent());
    assertEquals(-1.0, seen.lastHeard()[1], 0);
  }

  @Test
  void aSlowerStatusFrameStretchesTheLimit() {
    can.switchOn();
    can.expect(false, 6, "Climber", 0.2);  // its code set status 0 to 200 ms
    bus.queue.add(sparkStatus(0, 6));
    loop(20);  // 0.4 s since its one frame
    assertTrue(seen.silent.isEmpty(), "two and a half periods: 0.5 s");
    loop(7);
    assertArrayEquals(new String[] {"6|Climber"}, seen.lastSilent());
  }

  @Test
  void howLongThePdhHasBeenQuietIsForItsHealthEntry() {
    can.switchOn();
    loop(1);
    assertTrue(Double.isNaN(can.pdhSinceS(t)), "no PDH known of");
    can.expect(true, 1, "PDH", Double.NaN);
    loop(10);
    assertEquals(0.2, can.pdhSinceS(t), 1e-6, "never heard: since listening began");
    bus.queue.add(pdhStatus(4, 1));
    loop(1);
    assertEquals(0.0, can.pdhSinceS(t), 1e-9);
    loop(4);
    assertEquals(0.08, can.pdhSinceS(t), 1e-6);
  }

  // ------------------------------------------------------------------ quiet spells

  /** Loops with nothing from the bus, then ten with the usual frames so the tally is published. */
  private void gap(int loops, int... thenEveryLoop) {
    everyLoop = new int[] {};
    loop(loops);
    everyLoop = thenEveryLoop;
    loop(10);
  }

  @Test
  void aGapOfTwoLoopsIsAQuietSpellCountedOnceAndOneLoopIsNot() {
    can.switchOn();
    everyLoop = new int[] {sparkStatus(0, 3)};
    loop(20);
    assertArrayEquals(new double[] {3, 0, 0}, seen.lastQuiet(), 0);
    gap(1, sparkStatus(0, 3));
    assertArrayEquals(new double[] {3, 0, 0}, seen.lastQuiet(), 0, "one loop without a frame is jitter");
    assertEquals(1, seen.quiet.size(), "and nothing is sent");
    gap(2, sparkStatus(0, 3));
    // Its last frame, two loops with none, heard again on the third: 0.06 s.
    assertArrayEquals(new double[] {3, 1, 0.06}, seen.lastQuiet(), 1e-9);
    everyLoop = new int[] {};
    loop(10);
    assertEquals(2.0, seen.lastQuiet()[1], 0, "counted when it begins, while it is still going");
    assertEquals(0.06, seen.lastQuiet()[2], 1e-9, "its length is known when it ends");
    loop(40);
    assertEquals(2.0, seen.lastQuiet()[1], 0, "once, however long it lasts");
    everyLoop = new int[] {sparkStatus(0, 3)};
    loop(10);
    assertArrayEquals(new double[] {3, 2, 1.02}, seen.lastQuiet(), 1e-9, "fifty loops with none, heard on the next");
    gap(4, sparkStatus(0, 3));
    assertArrayEquals(new double[] {3, 3, 1.02}, seen.lastQuiet(), 1e-9, "a shorter one doesn't lower the longest");
    int sends = seen.quiet.size();
    loop(100);
    assertEquals(sends, seen.quiet.size(), "nothing changed: not sent again");
  }

  @Test
  void aLateLoopWithFramesWaitingIsNotAQuietSpell() {
    can.switchOn();
    can.expect(true, 1, "PDH", Double.NaN);
    everyLoop = new int[] {sparkStatus(0, 3), pdhStatus(0, 1)};
    loop(20);
    for (int late = 0; late < 5; late++) {
      // The robot loop stalls 0.3 s; the frames that arrived meanwhile are in the queue.
      t += 0.3;
      for (int i = 0; i < 15; i++) {
        bus.queue.add(sparkStatus(0, 3));
        bus.queue.add(pdhStatus(0, 1));
      }
      can.update(t);
      if (can.dirty()) {
        can.drain(seen);
      }
      loop(3);
    }
    loop(10);
    assertArrayEquals(new double[] {3, 0, 0, 801, 0, 0}, seen.lastQuiet(), 0);
  }

  @Test
  void aSlowStatusFrameIsNotCountedForItsNormalSpacing() {
    can.switchOn();
    can.expect(false, 6, "Climber", 0.2);  // status 0 every 200 ms: 25 reads make a spell
    can.expect(false, 7, "Lift", 0.02);    // every 20 ms: 3 reads
    for (int i = 0; i < 300; i++) {
      everyLoop = i % 10 == 0 ? new int[] {sparkStatus(0, 6), sparkStatus(0, 7)} : new int[] {sparkStatus(0, 7)};
      loop(1);
    }
    assertArrayEquals(new double[] {6, 0, 0, 7, 0, 0}, seen.lastQuiet(), 0, "nine loops between frames is its way");
    gap(2, sparkStatus(0, 7));
    assertEquals(0.0, seen.lastQuiet()[4], 0, "two loops is not yet a spell at 20 ms a frame");
    gap(3, sparkStatus(0, 7));
    assertEquals(1.0, seen.lastQuiet()[4], 0, "three is");
    assertEquals(0.08, seen.lastQuiet()[5], 1e-9);
    // The slow one: by now it has had no frame for 9 + 2 + 10 + 3 + 10 = 34 reads, over its 25.
    assertEquals(1.0, seen.lastQuiet()[1], 0);
    everyLoop = new int[] {sparkStatus(0, 6), sparkStatus(0, 7)};
    loop(10);
    assertEquals(0.7, seen.lastQuiet()[2], 1e-9, "from its last frame to the loop that heard it again");
  }

  @Test
  void aDeviceNeverHeardHasNoQuietSpells() {
    can.switchOn();
    can.expect(false, 5, "Lift", Double.NaN);
    loop(200);
    assertArrayEquals(new double[] {5, 0, 0}, seen.lastQuiet(), 0, "its -1 in the heard list already says so");
    assertEquals(1, seen.quiet.size());
  }

  @Test
  void aReadThatFailedIsNotAMissedFrame() {
    can.switchOn();
    everyLoop = new int[] {sparkStatus(0, 3)};
    loop(20);
    bus.fails = true;
    loop(CanHeard.MAX_FAILS - 1);
    bus.fails = false;
    loop(20);
    assertArrayEquals(new double[] {3, 0, 0}, seen.lastQuiet(), 0);
  }

  @Test
  void switchedOffThereAreNoQuietSpellsToShow() {
    everyLoop = new int[] {sparkStatus(0, 3)};
    loop(50);
    assertTrue(seen.quiet.isEmpty(), "never switched on: nothing published");
    can.switchOn();
    loop(20);
    gap(3, sparkStatus(0, 3));
    assertEquals(1.0, seen.lastQuiet()[1], 0);
    costNs = 900_000;
    loop(600);
    assertFalse(can.on(), "it cost too much and switched itself off");
    assertEquals(0, seen.lastQuiet().length, "and the tally is emptied with the list");
  }

  // ------------------------------------------------------------------ switching itself off

  @Test
  void itSwitchesItselfOffWithOneWarningWhenItCostsTooMuch() {
    can.switchOn();
    everyLoop = new int[] {sparkStatus(0, 3)};
    costNs = 900_000;  // 0.9 ms while the JVM warms up: the first window is not judged
    loop(260);
    assertTrue(can.on());
    costNs = 200_000;
    loop(260);
    assertTrue(can.on(), "0.2 ms a loop is within the limit");
    assertTrue(warnings.isEmpty());
    costNs = 600_000;
    loop(520);
    assertFalse(can.on());
    assertEquals(1, warnings.size(), warnings.toString());
    assertTrue(warnings.get(0).contains("ms a loop") && warnings.get(0).contains("switched off"), warnings.get(0));
    assertEquals(1, bus.closed, "its sessions are closed");
    assertEquals(0, seen.lastHeard().length, "and the list is emptied, so nothing stale is left on show");
    assertEquals(0, seen.lastSilent().length);
    int reads = bus.reads;
    int sends = seen.heard.size();
    loop(300);
    assertEquals(reads, bus.reads, "off for the rest of the run");
    assertEquals(sends, seen.heard.size());
    assertEquals(1, warnings.size(), "one warning");
    assertTrue(Double.isNaN(can.pdhSinceS(t)));
  }

  @Test
  void oneSlowLoopInAGoodWindowDoesNotSwitchItOff() {
    can.switchOn();
    loop(260);
    costNs = 30_000_000;  // one loop stalled 30 ms (a garbage collection)
    loop(1);
    costNs = 20_000;
    loop(600);
    assertTrue(can.on(), "30 ms over 250 loops is 0.12 ms a loop");
  }

  @Test
  void sessionsThatWontOpenSwitchItOffAtOnce() {
    bus.opens = false;
    can.switchOn();
    loop(10);
    assertFalse(can.on());
    assertEquals(1, bus.opened);
    assertEquals(0, bus.reads);
    assertEquals(1, warnings.size());
  }

  @Test
  void readsThatKeepFailingSwitchItOff() {
    can.switchOn();
    everyLoop = new int[] {sparkStatus(0, 3)};
    loop(10);
    bus.fails = true;
    loop(CanHeard.MAX_FAILS - 1);
    assertTrue(can.on(), "a few bad reads are ridden out");
    bus.fails = false;
    loop(3);
    bus.fails = true;
    loop(CanHeard.MAX_FAILS);
    assertFalse(can.on());
    assertEquals(1, warnings.size());
    assertEquals(1, bus.closed);
  }
}
