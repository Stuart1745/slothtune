package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

import org.junit.jupiter.api.Test;

/** One long robot loop is named: how long, how much of it was Sloth Tune's, and the garbage collector. */
class LoopFreezeTest {
  @Test
  void ordinaryLoopsSayNothing() {
    LoopFreeze f = new LoopFreeze();
    for (int i = 0; i < 5000; i++) {
      assertNull(f.loop(i * 0.02, 20.0, 6.0, "motor data", 3.0, 0));
    }
    assertNull(f.loop(100.0, 59.9, 40.0, "motor data", 30.0, 0), "under three loops is not a freeze");
  }

  @Test
  void aFreezeIsSaidOnceWithItsParts() {
    LoopFreeze f = new LoopFreeze();
    assertEquals("[slothtune] The robot loop froze for 81 ms (1 time since the last report)."
        + " Sloth Tune's part: 66 ms, most in motor data (61 ms). Garbage collection: 0 ms.",
        f.loop(50.0, 81.2, 65.6, "motor data", 61.4, 0));
    assertNull(f.loop(50.02, 20.0, 6.0, "motor data", 3.0, 0), "said once");
  }

  @Test
  void freezesCloseTogetherAreOneLineWithTheLongest() {
    LoopFreeze f = new LoopFreeze();
    f.loop(50.0, 70.0, 3.0, "live data", 1.0, 0);            // said at once: the first for a long while
    assertNull(f.loop(57.7, 90.0, 4.0, "live data", 2.0, 72));
    assertNull(f.loop(65.4, 75.0, 3.0, "live data", 1.0, 60));
    assertNull(f.loop(79.9, 20.0, 3.0, "live data", 1.0, 0), "not yet: 30 s since the last line");
    assertEquals("[slothtune] The robot loop froze for 90 ms (2 times since the last report)."
        + " Sloth Tune's part: 4 ms, most in live data (2 ms). Garbage collection: 72 ms.",
        f.loop(80.0, 20.0, 3.0, "live data", 1.0, 0));
    assertNull(f.loop(120.0, 20.0, 3.0, "live data", 1.0, 0), "nothing new to say");
  }
}
