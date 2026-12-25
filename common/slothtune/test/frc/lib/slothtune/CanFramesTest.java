package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/** Decision 433: each SPARK's status frame periods, logged at startup and when one changes. */
class CanFramesTest {
  private final MotorGuard guard = new MotorGuard();
  private final CanFrames frames = new CanFrames();
  private final List<String[]> logged = new ArrayList<>();

  private void loop(int n) {
    for (int i = 0; i < n; i++) {
      frames.update(guard);
      if (frames.dirty()) {
        frames.drain(logged::add);
      }
    }
  }

  private FakeMotorChannel motor(String name, int canId, String periods) {
    FakeMotorChannel c = new FakeMotorChannel(40);
    c.canId = canId;
    c.frames = periods;
    guard.register(name, c, MotorKind.NEO_2_0, false, false);
    return c;
  }

  private static boolean[] all(boolean value) {
    boolean[] out = new boolean[CanFrames.FRAMES];
    java.util.Arrays.fill(out, value);
    return out;
  }

  @Test
  void theDefaultsAreRevlibsDocumentedOnes() {
    assertArrayEquals(new int[] {10, 250, 20, 20, 20, 20, 20, 20, 20, 100}, CanFrames.defaults());
    CanFrames.defaults()[0] = 99;
    assertEquals(10, CanFrames.defaults()[0], "a new array each time");
  }

  @Test
  void aPeriodIsMarkedWhenItIsADefaultOrOnlySentIfAsked() {
    assertEquals("10d,250d,20d,20d?,20d?,20d?,20d?,20d?,20d?,100d?",
        CanFrames.periods(CanFrames.defaults(), all(false), all(false)), "a SPARK that didn't answer");
    assertEquals("10,250,20,20?,20?,20?,20?,20?,20?,100?",
        CanFrames.periods(CanFrames.defaults(), all(true), all(false)),
        "read: status 0 to 2 are sent (the guard reads them); the rest only if the code asks");
    int[] ms = {5, 250, 5, 20, 20, 5, 20, 20, 20, 100};
    boolean[] on = all(false);
    on[5] = true;
    assertEquals("5,250,5,20?,20?,5,20?,20?,20?,100?", CanFrames.periods(ms, all(true), on),
        "a steering SPARK with its absolute encoder frame always on");
    boolean[] known = all(false);
    known[0] = true;
    assertEquals("5,250d,5d,20d?,20d?,5d,20d?,20d?,20d?,100d?", CanFrames.periods(ms, known, on),
        "one the library set since, on a SPARK that never answered");
  }

  @Test
  void itIsLoggedOnceAtStartupAndAgainOnlyWhenAPeriodChanges() {
    FakeMotorChannel arm = motor("Arm", 11, "10,250,20,20?,20?,20?,20?,20?,20?,100?");
    motor("Feeder", 12, "10d,250d,20d,20d?,20d?,20d?,20d?,20d?,20d?,100d?");
    loop(1);
    assertEquals(1, logged.size());
    assertArrayEquals(new String[] {
        "Arm|11|10,250,20,20?,20?,20?,20?,20?,20?,100?",
        "Feeder|12|10d,250d,20d,20d?,20d?,20d?,20d?,20d?,20d?,100d?"}, logged.get(0));
    loop(500);
    assertEquals(1, logged.size(), "nothing changed, nothing logged");
    arm.frames = "5,250,5,20?,20?,20?,20?,20?,20?,100?";  // a test sped its signals up
    loop(3);
    assertEquals(2, logged.size());
    assertEquals("Arm|11|5,250,5,20?,20?,20?,20?,20?,20?,100?", logged.get(1)[0]);
    assertEquals(2, logged.get(1).length, "every SPARK's entry, each time");
  }

  @Test
  void aMotorThatCantSayHasNoEntryAndALaterOneJoins() {
    motor("Sim", 1, "");
    loop(2);
    assertEquals(1, logged.size(), "logged at startup even when empty: the log then says there were none");
    assertEquals(0, logged.get(0).length);
    motor("Lift|2", 14, "10,250,20,20?,20?,20?,20?,20?,20?,100?");
    loop(1);
    assertEquals(2, logged.size());
    assertArrayEquals(new String[] {"Lift-2|14|10,250,20,20?,20?,20?,20?,20?,20?,100?"}, logged.get(1),
        "and a | in a name can't break the fields");
    assertFalse(frames.dirty());
    assertTrue(guard.motor("Lift|2").framePeriods().startsWith("10,"));
  }
}
