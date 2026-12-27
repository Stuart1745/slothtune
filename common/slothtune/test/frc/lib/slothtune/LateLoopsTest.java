package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

import org.junit.jupiter.api.Test;

/** Late robot loops are counted under whose time they were, and said once for each minute enabled. */
class LateLoopsTest {
  /**
   * A minute of loops: every {@code every}th one is {@code lateMs} long; the last line said, or null.
   * A late loop is longer, so fewer loops fit in the minute than 3000.
   */
  private static String minute(LateLoops l, int every, double lateMs, double ownMs, long gcMs) {
    String said = null;
    double ms = 0;
    for (int i = 1; ms < 60_000; i++) {
      boolean late = every > 0 && i % every == 0;
      double loop = late ? lateMs : 20.0;
      String line = l.loop(loop, late ? ownMs : 6.0, late ? gcMs : 0);
      said = line != null ? line : said;
      ms += loop;
    }
    return said;
  }

  @Test
  void loopsOnTimeSayNothing() {
    LateLoops l = new LateLoops();
    assertNull(minute(l, 0, 0, 0, 0));
    assertNull(minute(l, 10, 29.9, 6.0, 0), "under half a loop over is not late");
  }

  @Test
  void oneOrTwoInAMinuteAreNotWorthALine() {
    LateLoops l = new LateLoops();
    assertNull(minute(l, 1400, 45.0, 6.0, 20));
    assertEquals("[slothtune] 3 robot loops ran late in 60 s enabled (over 30 ms, the longest 45 ms):"
        + " 3 with garbage collection, 0 in Sloth Tune's own call, 0 in the robot's other code.",
        minute(l, 900, 45.0, 6.0, 20));
  }

  @Test
  void eachIsCountedUnderWhatTookHalfOrMoreOfItsExtraTime() {
    LateLoops l = new LateLoops();
    minute(l, 0, 0, 0, 0);                              // its own call is 6 ms of an ordinary loop
    for (int i = 0; i < 4; i++) {
      assertNull(l.loop(34.0, 6.0, 7));                 // 14 ms over: 7 ms of garbage collection is half
    }
    for (int i = 0; i < 2; i++) {
      assertNull(l.loop(34.0, 13.0, 0));                // its own call took 7 ms more than usual
    }
    assertNull(l.loop(34.0, 12.9, 6));                  // neither took half
    assertNull(l.loop(52.0, 6.0, 0));
    String said = null;
    for (int i = 0; i < 3000 && said == null; i++) {
      said = l.loop(20.0, 6.0, 0);
    }
    assertEquals("[slothtune] 8 robot loops ran late in 60 s enabled (over 30 ms, the longest 52 ms):"
        + " 4 with garbage collection, 2 in Sloth Tune's own call, 2 in the robot's other code.", said);
  }

  @Test
  void itsOwnUsualTimeIsNotBlamed() {
    LateLoops l = new LateLoops();
    minute(l, 0, 0, 0, 0);
    // The call took its usual 6 ms in a 32 ms loop: 6 is half of the 12 over, and it is still not its doing.
    String said = minute(l, 100, 32.0, 6.0, 0);
    assertEquals("[slothtune] 29 robot loops ran late in 60 s enabled (over 30 ms, the longest 32 ms):"
        + " 0 with garbage collection, 0 in Sloth Tune's own call, 29 in the robot's other code.", said);
  }

  @Test
  void eachLineCountsOnlyItsOwnMinute() {
    LateLoops l = new LateLoops();
    assertEquals("[slothtune] 5 robot loops ran late in 60 s enabled (over 30 ms, the longest 40 ms):"
        + " 5 with garbage collection, 0 in Sloth Tune's own call, 0 in the robot's other code.",
        minute(l, 500, 40.0, 6.0, 15));
    assertNull(minute(l, 0, 0, 0, 0), "a quiet minute after it says nothing");
    assertEquals("[slothtune] 5 robot loops ran late in 60 s enabled (over 30 ms, the longest 35 ms):"
        + " 0 with garbage collection, 0 in Sloth Tune's own call, 5 in the robot's other code.",
        minute(l, 500, 35.0, 6.0, 0));
  }
}
