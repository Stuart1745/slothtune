package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.revrobotics.spark.SparkBase;
import frc.lib.slothtune.MotorGuard.Motor;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.Test;

/** Decisions 431 and 437: the SPARKs' fault and warning words, and what they remembered at startup. */
class StickyLogTest {
  private static final int HAS_RESET = 1 << 6;
  private static final int BROWNOUT = 1;
  private static final int CAN = 1 << 3;

  private final MotorGuard guard = new MotorGuard();
  private final StickyLog log = new StickyLog();
  private double t;

  /** What a drain handed over. */
  private static final class Seen implements StickyLog.Sink {
    final List<String> motors = new ArrayList<>();
    final List<String[]> lines = new ArrayList<>();

    @Override
    public void motor(String name, int[] words, String[][] names) {
      motors.add(name + " " + Arrays.toString(words) + " " + String.join(",", names[1]) + "/"
          + String.join(",", names[3]));
    }

    @Override
    public void lines(String[] lines) {
      this.lines.add(lines);
    }
  }

  private final Seen seen = new Seen();

  /** One robot loop: the guard reads, the log looks, and anything changed is handed over. */
  private void loop(int n) {
    for (int i = 0; i < n; i++) {
      t += 0.02;
      guard.update(t);
      log.update(t, guard);
      if (log.dirty()) {
        log.drain(seen);
      }
    }
  }

  private FakeMotorChannel motor(String name) {
    FakeMotorChannel c = new FakeMotorChannel(40);
    guard.register(name, c, MotorKind.NEO_2_0, false, false);
    return c;
  }

  // ------------------------------------------------------------------ names

  /** The one true flag of a REVLib faults or warnings object, by its field name. */
  private static String only(Object flags) throws IllegalAccessException {
    String found = null;
    for (Field f : flags.getClass().getFields()) {
      if (f.getType() == boolean.class && !Modifier.isStatic(f.getModifiers()) && f.getBoolean(flags)) {
        assertEquals(null, found, "one bit sets one flag");
        found = f.getName();
      }
    }
    return found;
  }

  @Test
  void theNamesAreRevlibsOwnBitForBit() throws IllegalAccessException {
    for (int bit = 0; bit < 8; bit++) {
      assertEquals(only(new SparkBase.Faults(1 << bit)), StickyLog.FAULT_NAMES[bit], "fault bit " + bit);
      assertEquals(only(new SparkBase.Warnings(1 << bit)), StickyLog.WARNING_NAMES[bit], "warning bit " + bit);
    }
    assertEquals(8, StickyLog.FAULT_NAMES.length);
    assertEquals(8, StickyLog.WARNING_NAMES.length);
  }

  @Test
  void aWordBecomesTheNamesOfItsBitsLowestFirst() {
    assertArrayEquals(new String[0], StickyLog.names(0, StickyLog.FAULT_NAMES));
    assertArrayEquals(new String[] {"sensor", "can"}, StickyLog.names(0b1100, StickyLog.FAULT_NAMES));
    assertArrayEquals(new String[] {"brownout", "hasReset"},
        StickyLog.names(BROWNOUT | HAS_RESET, StickyLog.WARNING_NAMES));
    assertArrayEquals(new String[] {"other", "bit9"}, StickyLog.names(1 | 1 << 9, StickyLog.FAULT_NAMES),
        "a bit REVLib has no name for still shows");
  }

  @Test
  void fourWordsPackIntoOneNumberAndComeBackOut() {
    long bits = StickyLog.pack(0x0001, 0x00FF, 0x8000, 0xFFFF);
    assertEquals(0x0001, StickyLog.word(bits, 0));
    assertEquals(0x00FF, StickyLog.word(bits, 1));
    assertEquals(0x8000, StickyLog.word(bits, 2));
    assertEquals(0xFFFF, StickyLog.word(bits, 3));
    assertTrue(StickyLog.pack(0, 0, 0, 0) != StickyLog.UNKNOWN);
    assertTrue(StickyLog.pack(0xFF, 0xFF, 0xFF, 0xFF) != StickyLog.UNKNOWN, "no SPARK's words read as unknown");
  }

  // ------------------------------------------------------------------ the log

  @Test
  void aChangeIsWrittenOnceAndAQuietLoopBuildsNothing() {
    FakeMotorChannel arm = motor("Arm");
    FakeMotorChannel feeder = motor("Feeder");
    arm.faultBits = StickyLog.pack(0, 0, 0, 0);
    feeder.faultBits = StickyLog.pack(0, 0, 0, 0);
    loop(1);
    assertEquals(1, seen.lines.size());
    assertArrayEquals(new String[] {"Arm||||", "Feeder||||"}, seen.lines.get(0));
    assertEquals(2, seen.motors.size(), "each motor's words, the first time they are read");
    loop(20);
    assertEquals(1, seen.lines.size(), "nothing changed: the lines are not sent again");
    feeder.faultBits = StickyLog.pack(CAN, CAN, 0, BROWNOUT | HAS_RESET);
    seen.motors.clear();
    loop(6);  // the guard reads the words ten times a second
    assertEquals(2, seen.lines.size());
    assertArrayEquals(new String[] {"Arm||||", "Feeder|can|can||brownout,hasReset"}, seen.lines.get(1));
    assertEquals(List.of("Feeder [8, 8, 0, 65] can/brownout,hasReset"), seen.motors);
  }

  @Test
  void everyMotorIsWrittenAgainOnceASecond() {
    FakeMotorChannel arm = motor("Arm");
    arm.faultBits = StickyLog.pack(0, CAN, 0, 0);
    loop(1);
    assertEquals(1, seen.motors.size());
    loop(49);
    assertEquals(1, seen.motors.size(), "not yet a second");
    loop(2);
    assertEquals(2, seen.motors.size(), "the same words again, for a log that started late");
    assertEquals(seen.motors.get(0), seen.motors.get(1));
    assertEquals(1, seen.lines.size(), "the NetworkTables lines only go out on a change");
  }

  @Test
  void aControllerThatCantSayHasEmptyFieldsAndNoWords() {
    motor("Arm");  // a simulated SPARK: its words are unknown
    loop(60);
    assertEquals(0, seen.motors.size(), "no made-up zeros in the log");
    assertEquals(1, seen.lines.size());
    assertArrayEquals(new String[] {"Arm||||"}, seen.lines.get(0));
  }

  @Test
  void aMotorRegisteredLaterJoinsTheLines() {
    motor("Arm").faultBits = StickyLog.pack(0, 0, 0, 0);
    loop(3);
    motor("Lift|2").faultBits = StickyLog.pack(0, 0, 0, HAS_RESET);
    loop(1);
    assertArrayEquals(new String[] {"Arm||||", "Lift-2||||hasReset"}, seen.lines.get(seen.lines.size() - 1),
        "and a | in a name can't break the fields");
  }

  @Test
  void theWordsAreReadBeforeARebootIsCleared() {
    FakeMotorChannel c = motor("Feeder");
    c.faultBits = StickyLog.pack(0, 0, 0, 0);
    loop(10);
    // It lost power: back with its reset flag (and a brownout) remembered. The guard clears the
    // flag, which on a real SPARK wipes every sticky bit.
    c.faultBits = StickyLog.pack(0, 0, 0, BROWNOUT | HAS_RESET);
    c.bitsAfterClear = StickyLog.pack(0, 0, 0, 0);
    c.resetFlag = true;
    loop(6);
    Motor m = guard.motor("Feeder");
    assertEquals(1, m.resets());
    boolean logged = false;
    for (String[] lines : seen.lines) {
      logged |= lines[0].equals("Feeder||||brownout,hasReset");
    }
    assertTrue(logged, "what it remembered reached the log before the clear");
    loop(6);
    assertArrayEquals(new String[] {"Feeder||||"}, seen.lines.get(seen.lines.size() - 1), "then the cleared words");
  }

  // ------------------------------------------------------------------ the boot report

  @Test
  void theBootReportSaysWhatEachSparkRememberedAtStartup() {
    FakeMotorChannel arm = motor("Arm");
    arm.firmware = "26.1.0";
    arm.bootBits = StickyLog.pack(0, CAN, 0, BROWNOUT | HAS_RESET);
    FakeMotorChannel clean = motor("Feeder");
    clean.firmware = "26.1.0";
    clean.bootBits = StickyLog.pack(0, 0, 0, 0);
    FakeMotorChannel gone = motor("Lift");
    gone.present = false;
    motor("Sim");
    loop(1);
    assertArrayEquals(new String[] {
        "Arm|1|26.1.0|can|brownout,hasReset",
        "Feeder|1|26.1.0||",
        "Lift|0|||",
        "Sim|1|||"}, StickyLog.bootReport(guard.motors()));
  }

  /** A SPARK for {@link StickyLog.Boot}: its frame arrives when the test says. */
  private static final class FakeSpark implements StickyLog.Boot.Device {
    boolean heard;
    int faults;
    int warnings;
    int clears;

    @Override
    public boolean frameHeard() {
      return heard;
    }

    @Override
    public int stickyFaults() {
      return heard ? faults : 0;  // before its frame is in, the words read zero
    }

    @Override
    public int stickyWarnings() {
      return heard ? warnings : 0;
    }

    @Override
    public void clear() {
      clears++;
    }
  }

  @Test
  void whatItRememberedIsReadOnceItsFrameIsInAndOnlyThenCleared() {
    FakeSpark spark = new FakeSpark();
    spark.faults = CAN;
    spark.warnings = BROWNOUT | HAS_RESET;
    StickyLog.Boot boot = new StickyLog.Boot(spark);
    assertFalse(boot.settle(), "no frame yet");
    assertFalse(boot.settle());
    assertTrue(boot.pending());
    assertEquals(StickyLog.UNKNOWN, boot.bits());
    assertEquals(0, spark.clears, "nothing is cleared before it has been read");
    spark.heard = true;
    assertTrue(boot.settle());
    assertFalse(boot.pending());
    assertEquals(StickyLog.pack(0, CAN, 0, BROWNOUT | HAS_RESET), boot.bits());
    assertEquals(1, spark.clears);
    assertFalse(boot.settle(), "once");
    assertEquals(1, spark.clears);
  }

  @Test
  void aFrameAlreadyInIsReadAtOnce() {
    FakeSpark spark = new FakeSpark();
    spark.heard = true;
    StickyLog.Boot boot = new StickyLog.Boot(spark);
    assertTrue(boot.settle());
    assertEquals(StickyLog.pack(0, 0, 0, 0), boot.bits(), "heard and clean");
    assertEquals(1, spark.clears);
  }

  @Test
  void aSparkNeverHeardIsClearedInTheEndAndStaysUnknown() {
    FakeSpark spark = new FakeSpark();
    StickyLog.Boot boot = new StickyLog.Boot(spark);
    for (int i = 1; i < StickyLog.Boot.GIVE_UP_ASKS; i++) {
      assertFalse(boot.settle(), "ask " + i);
    }
    assertEquals(0, spark.clears);
    assertTrue(boot.settle(), "the wait has run out");
    assertEquals(1, spark.clears, "so its reboot flag can't stay set for good");
    assertEquals(StickyLog.UNKNOWN, boot.bits(), "never heard is not clean");
    assertFalse(boot.pending());
  }

  @Test
  void aFreshClearIsNotTrustedUntilANewFrameHasHadTimeToArrive() {
    long[] ns = {5_000_000_000L};
    FakeSpark spark = new FakeSpark();
    spark.heard = true;
    StickyLog.Boot boot = new StickyLog.Boot(spark, () -> ns[0]);
    assertFalse(boot.quiet(), "nothing cleared yet");
    assertTrue(boot.settle());
    assertTrue(boot.quiet(), "the frame in hand may be the one from before the clear");
    ns[0] += (StickyLog.Boot.STALE_MS - 1) * 1_000_000L;
    assertTrue(boot.quiet());
    ns[0] += 1_000_000L;
    assertFalse(boot.quiet());
    boot.cleared();  // a reboot's flag cleared later, or Clear sticky faults pressed
    assertTrue(boot.quiet());
    ns[0] += StickyLog.Boot.STALE_MS * 1_000_000L;
    assertFalse(boot.quiet());
  }

  @Test
  void clearedByHandFirstThereIsNothingLeftToRead() {
    FakeSpark spark = new FakeSpark();
    StickyLog.Boot boot = new StickyLog.Boot(spark);
    boot.giveUp();
    spark.heard = true;
    assertFalse(boot.settle());
    assertEquals(0, spark.clears);
    assertEquals(StickyLog.UNKNOWN, boot.bits());
  }
}
