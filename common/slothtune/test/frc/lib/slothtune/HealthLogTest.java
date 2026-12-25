package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/** Decisions 430 and 434: the roboRIO's and the PDH's own health, read once a second, sent on change. */
class HealthLogTest {
  /** A robot whose numbers the test sets; it counts how often it is asked. */
  private static final class Fake implements RobotSignals {
    double[] rio = new double[HealthLog.RIO_LENGTH];
    long[] pdh = new long[0];
    String firmware = "";
    int reads;

    @Override
    public double[] rioHealth() {
      reads++;
      return rio.clone();
    }

    @Override
    public long[] pdhFaults() {
      return pdh.clone();
    }

    @Override
    public String pdhFirmware() {
      return firmware;
    }

    @Override
    public boolean enabled() {
      return false;
    }

    @Override
    public boolean autonomous() {
      return false;
    }

    @Override
    public boolean testMode() {
      return false;
    }

    @Override
    public boolean eStopped() {
      return false;
    }

    @Override
    public boolean fmsAttached() {
      return false;
    }

    @Override
    public double driverStickMax() {
      return 0;
    }

    @Override
    public boolean controllerDeadman() {
      return false;
    }
  }

  private static final class Seen implements HealthLog.Sink {
    final List<double[]> rio = new ArrayList<>();
    final List<String[]> pdh = new ArrayList<>();

    @Override
    public void rio(double[] values) {
      rio.add(values.clone());
    }

    @Override
    public void pdh(String[] lines) {
      pdh.add(lines.clone());
    }
  }

  private final Fake robot = new Fake();
  private final HealthLog log = new HealthLog();
  private final Seen seen = new Seen();
  private double t = 50;
  private double heardS = Double.NaN;

  private void loop(int n) {
    for (int i = 0; i < n; i++) {
      t += 0.02;
      log.update(t, robot, heardS);
      if (log.dirty()) {
        log.drain(seen);
      }
    }
  }

  @Test
  void theNumbersAreReadOnceASecondAndSentOnlyWhenTheyChange() {
    robot.rio[HealthLog.INPUT_VOLTS] = 12.5;
    loop(1);
    assertEquals(1, robot.reads);
    assertEquals(1, seen.rio.size());
    assertEquals(12.5, seen.rio.get(0)[HealthLog.INPUT_VOLTS], 1e-9);
    loop(45);
    assertEquals(1, robot.reads, "not every loop");
    loop(260);
    assertTrue(robot.reads >= 5 && robot.reads <= 7, "about once a second: " + robot.reads);
    assertEquals(1, seen.rio.size(), "nothing changed, nothing sent");
    robot.rio[HealthLog.RAILS + 2] = 1;  // the 3.3 V rail tripped
    loop(55);
    assertEquals(2, seen.rio.size());
    assertEquals(1.0, seen.rio.get(1)[HealthLog.RAILS + 2], 1e-9);
  }

  @Test
  void noiseBelowAHundredthOfAVoltIsNotAChange() {
    robot.rio[HealthLog.INPUT_VOLTS] = 12.501;
    robot.rio[HealthLog.CPU_TEMP_C] = 41.02;
    loop(1);
    robot.rio[HealthLog.INPUT_VOLTS] = 12.504;
    robot.rio[HealthLog.CPU_TEMP_C] = 41.04;
    loop(60);
    assertEquals(1, seen.rio.size());
    assertEquals(12.5, seen.rio.get(0)[HealthLog.INPUT_VOLTS], 1e-9);
    assertEquals(41.0, seen.rio.get(0)[HealthLog.CPU_TEMP_C], 1e-9);
    robot.rio[HealthLog.INPUT_VOLTS] = 12.44;
    loop(60);
    assertEquals(2, seen.rio.size());
  }

  @Test
  void countsAndFlagsAreNeverRounded() {
    double[] v = new double[HealthLog.RIO_LENGTH];
    for (int i = 0; i < v.length; i++) {
      v[i] = 3.14159;
    }
    HealthLog.rounded(v);
    int[] exact = {HealthLog.BROWNED_OUT, HealthLog.COMMS_DISABLES, HealthLog.RAILS + 2, HealthLog.RAILS + 3,
        HealthLog.RAILS + 6, HealthLog.RAILS + 7, HealthLog.RAILS + 10, HealthLog.RAILS + 11};
    for (int i : exact) {
      assertEquals(3.14159, v[i], 0.0, "index " + i);
    }
    assertEquals(3.14, v[HealthLog.INPUT_VOLTS], 1e-12);
    assertEquals(3.14, v[HealthLog.RAILS + 4], 1e-12, "the 5 V rail's voltage");
    assertEquals(3.14, v[HealthLog.BROWNOUT_VOLTS], 1e-12);
    assertEquals(3.1, v[HealthLog.CPU_TEMP_C], 1e-12);
    assertEquals(HealthLog.BROWNOUT_VOLTS, HealthLog.RAILS + 12, "three rails of four numbers, then the setting");
    assertEquals(HealthLog.RIO_LENGTH, HealthLog.BROWNOUT_VOLTS + 1);
  }

  @Test
  void aPdhFaultWordBecomesNamesAsAdvantageKitPacksThem() {
    assertEquals("", HealthLog.pdhNames(0, false));
    assertEquals("ch0,ch23", HealthLog.pdhNames(1L | 1L << 23, false));
    // Happening now: channels, then brownout, CAN warning, hardware.
    assertEquals("brownout,canWarning,hardware", HealthLog.pdhNames(0b111L << 24, false));
    // Sticky (AdvantageKit 26.0.2 on a roboRIO): brownout, CAN warning, CAN bus off, has reset,
    // hardware, firmware.
    assertEquals("brownout,canWarning,canBusOff,hasReset,hardware,firmware",
        HealthLog.pdhNames(0b111111L << 24, true));
    assertEquals("ch5,hasReset", HealthLog.pdhNames(1L << 5 | 1L << 27, true));
    assertEquals("bit27,bit31", HealthLog.pdhNames(1L << 27 | 1L << 31, false), "a bit with no name still shows");
  }

  @Test
  void thePdhEntriesGoOutOnChangeAndAreEmptyWithNoRevPdh() {
    loop(1);
    assertEquals(1, seen.pdh.size());
    assertEquals(0, seen.pdh.get(0).length, "no REV PDH: no entries");
    robot.pdh = new long[] {0, 1L << 27};
    loop(55);
    assertEquals(2, seen.pdh.size());
    assertArrayEquals(new String[] {"faults|", "sticky|hasReset", "firmware|", "heard|"}, seen.pdh.get(1));
    robot.firmware = "25.0.1";  // its answer came in
    robot.pdh = new long[] {1L << 24, 1L << 24 | 1L << 27};
    loop(55);
    assertArrayEquals(new String[] {"faults|brownout", "sticky|brownout,hasReset", "firmware|25.0.1", "heard|"},
        seen.pdh.get(2));
    loop(200);
    assertEquals(3, seen.pdh.size(), "nothing changed, nothing sent");
    assertArrayEquals(seen.pdh.get(2), log.pdh(), "and the boot report can ask for the last read");
  }

  @Test
  void heardIsFilledOnlyWhenSomethingIsListening() {
    robot.pdh = new long[] {0, 0};
    loop(1);
    assertEquals("heard|", seen.pdh.get(0)[3]);
    heardS = 0.004;
    loop(55);
    assertEquals("heard|0.0", seen.pdh.get(1)[3]);
    loop(120);
    assertEquals(2, seen.pdh.size(), "still fresh: not sent again");
    heardS = 3.26;
    loop(55);
    assertEquals("heard|3.3", seen.pdh.get(2)[3], "gone quiet");
  }

  @Test
  void beforeTheFirstReadThereIsNothing() {
    assertEquals(0, log.rio().length);
    assertEquals(0, log.pdh().length);
    assertFalse(log.dirty());
  }
}
