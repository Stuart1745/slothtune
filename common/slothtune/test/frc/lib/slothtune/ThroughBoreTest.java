package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

class ThroughBoreTest {
  /** A steering SPARK's input, scripted: what it reports and what it was asked to do. */
  static final class FakePort implements ThroughBore.Port {
    double period = Double.NaN;
    boolean noSignal;
    boolean writesWork = true;
    final List<String> calls = new ArrayList<>();

    @Override
    public double periodUs() {
      return period;
    }

    @Override
    public boolean noSignal() {
      return noSignal;
    }

    @Override
    public boolean sendPeriod(boolean on) {
      calls.add("send " + on);
      return writesWork;
    }

    @Override
    public boolean apply(ThroughBore.Version v) {
      calls.add("apply " + v);
      return writesWork;
    }
  }

  @Test
  void tellsTheVersionsApartByPeriod() {
    assertEquals(ThroughBore.Version.V2, ThroughBore.fromPeriodUs(1000.0));
    assertEquals(ThroughBore.Version.V2, ThroughBore.fromPeriodUs(1004.0));
    assertEquals(ThroughBore.Version.V1, ThroughBore.fromPeriodUs(1025.0));
    assertEquals(ThroughBore.Version.V1, ThroughBore.fromPeriodUs(1021.0));
    assertEquals(ThroughBore.Version.OTHER, ThroughBore.fromPeriodUs(1012.5), "halfway is neither");
    assertEquals(ThroughBore.Version.OTHER, ThroughBore.fromPeriodUs(4096.0), "another encoder's period");
    assertEquals(ThroughBore.Version.OTHER, ThroughBore.fromPeriodUs(1.0), "a period in other units is no match");
  }

  @Test
  void blackTeamsV1sAreV1s() {
    // Decision 196: they measured 1018, 1033, 1035 and 1051 us on 12-03 and were all "not a Through Bore".
    for (double us : new double[] {1018, 1033, 1035, 1051}) {
      assertEquals(ThroughBore.Version.V1, ThroughBore.fromPeriodUs(us), us + " us");
    }
    assertEquals(ThroughBore.Version.V2, ThroughBore.fromPeriodUs(985.0), "a V2 a little fast");
    assertEquals(ThroughBore.Version.OTHER, ThroughBore.fromPeriodUs(1080.0), "past 5% of a V1's");
    assertEquals(ThroughBore.Version.OTHER, ThroughBore.fromPeriodUs(1014.0), "too near halfway to tell");
  }

  @Test
  void aV2GetsItsSettingOnceWhileDisabled() {
    FakePort port = new FakePort();
    ThroughBore.Detector d = new ThroughBore.Detector(port);
    d.step(true, 0.0);
    assertEquals(List.of("send true"), port.calls);
    d.step(true, 0.02);
    assertFalse(d.done(), "no period yet");
    port.period = 1000.2;
    d.step(true, 0.04);
    assertTrue(d.done());
    assertEquals(List.of("send true", "apply V2"), port.calls);
    assertEquals("Through Bore V2 (a pulse every 1000 us): V2 setting applied", d.note());
    d.step(true, 0.06);
    assertEquals(2, port.calls.size(), "applied once");
  }

  @Test
  void nothingIsWrittenWhileEnabled() {
    FakePort port = new FakePort();
    ThroughBore.Detector d = new ThroughBore.Detector(port);
    d.step(false, 0.0);
    assertTrue(port.calls.isEmpty());
    assertEquals("waits for the robot to be disabled", d.note());
    d.step(true, 0.02);
    port.period = 1025.0;
    d.step(false, 0.04);
    assertEquals(List.of("send true"), port.calls, "a period read while enabled waits to be applied");
    assertTrue(d.note().endsWith("its setting waits for the robot to be disabled"));
    d.step(true, 0.06);
    assertEquals(List.of("send true", "apply V1"), port.calls);
  }

  @Test
  void anotherEncoderIsLeftAlone() {
    FakePort port = new FakePort();
    ThroughBore.Detector d = new ThroughBore.Detector(port);
    d.step(true, 0.0);
    port.period = 4096.0;
    d.step(true, 0.02);
    assertTrue(d.done());
    assertEquals(List.of("send true", "send false"), port.calls);
    assertTrue(d.note().endsWith("left as configured"), d.note());
  }

  @Test
  void noFrameGivesUpAndLeavesItAlone() {
    FakePort port = new FakePort();
    ThroughBore.Detector d = new ThroughBore.Detector(port);
    d.step(true, 10.0);
    d.step(true, 12.0);
    assertFalse(d.done());
    d.step(true, 15.1);
    assertTrue(d.done());
    assertEquals(List.of("send true", "send false"), port.calls);
    assertEquals("the SPARK never sent its pulse period: left as configured", d.note());
  }

  @Test
  void noSignalPointsAtTheCable() {
    FakePort port = new FakePort();
    ThroughBore.Detector d = new ThroughBore.Detector(port);
    d.step(true, 0.0);
    port.noSignal = true;
    d.step(true, 0.02);
    assertTrue(d.done());
    assertEquals("no pulses at the absolute encoder input: check its cable", d.note());
  }

  @Test
  void aFailedWriteSaysSo() {
    FakePort port = new FakePort();
    port.writesWork = false;
    ThroughBore.Detector d = new ThroughBore.Detector(port);
    d.step(true, 0.0);
    assertTrue(d.done());
    assertEquals("the SPARK didn't take the request for its pulse period", d.note());
  }
}
