package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Decision 321: a count per fault on each start, Seen and Active, written only when they change. */
class FaultLogTest {
  private final FaultLog log = new FaultLog();
  private final Map<String, Integer> counts = new LinkedHashMap<>();
  private final List<String> writes = new ArrayList<>();
  private String[] seen = new String[0];
  private String[] active = new String[0];
  private final FaultLog.Sink sink = new FaultLog.Sink() {
    @Override
    public void count(String key, int count) {
      counts.put(key, count);
      writes.add(key + "=" + count);
    }

    @Override
    public void lists(String[] s, String[] a) {
      seen = s;
      active = a;
      writes.add("lists");
    }
  };

  @Test
  void eachOffToOnEdgeCounts() {
    log.set("frontleft drive/gone", false);
    assertFalse(log.dirty(), "never on: nothing to write");
    log.set("frontleft drive/gone", true);
    log.set("frontleft drive/gone", true);
    log.drain(sink);
    assertEquals(1, counts.get("frontleft drive/gone"));
    assertEquals(List.of("frontleft drive/gone"), Arrays.asList(active));
    log.set("frontleft drive/gone", false);
    log.drain(sink);
    assertEquals(0, active.length);
    assertEquals(List.of("frontleft drive/gone"), Arrays.asList(seen), "seen stays");
    log.set("frontleft drive/gone", true);
    log.drain(sink);
    assertEquals(2, counts.get("frontleft drive/gone"), "a second start");
  }

  @Test
  void aQuietLoopWritesNothing() {
    log.set("can/busoff", true, 1);
    log.drain(sink);
    writes.clear();
    for (int i = 0; i < 50; i++) {
      log.set("can/busoff", true, 1);
      log.set("arm/gone", false);
    }
    assertFalse(log.dirty());
    log.drain(sink);
    assertEquals(List.of(), writes);
  }

  @Test
  void aLineThatStaysUpCountsEachNewEpisode() {
    // "dropped off the CAN bus 3 times" stays up: its own count says when each new one began.
    log.set("arm/drops", true, 1);
    log.drain(sink);
    assertEquals(1, counts.get("arm/drops"));
    log.set("arm/drops", true, 1);
    assertFalse(log.dirty());
    log.set("arm/drops", true, 3);
    log.drain(sink);
    assertEquals(3, counts.get("arm/drops"));
    assertEquals(List.of("arm/drops=1", "lists", "arm/drops=3"), writes, "the lists only when they changed");
    // Hidden for a moment (several motors at once) and back: no new episode, no new count.
    log.set("arm/drops", false, 3);
    log.set("arm/drops", true, 3);
    log.drain(sink);
    assertEquals(3, counts.get("arm/drops"));
  }

  @Test
  void dashboardAlertsFeedIt() {
    DashboardAlerts alerts = new DashboardAlerts(false);
    MotorGuard guard = new MotorGuard();
    FakeMotorChannel c = new FakeMotorChannel(20);
    List<MotorGuard.Motor> motors = List.of(guard.register("Arm", c, MotorKind.NEO_550, false, false));
    double t = 0;
    for (int i = 0; i < 50; i++) {
      t += 0.02;
      guard.update(t);
    }
    alerts.update(motors, new double[0], 0);
    assertFalse(alerts.faults.dirty(), "nothing wrong: nothing counted");
    alerts.battery("");
    assertFalse(alerts.faults.dirty(), "which battery is in is a question, not a fault");
    for (int k = 0; k < 2; k++) {
      c.present = false;
      for (int i = 0; i < 10; i++) {
        t += 0.02;
        guard.update(t);
      }
      alerts.update(motors, new double[0], 0);
      c.present = true;
      for (int i = 0; i < 10; i++) {
        t += 0.02;
        guard.update(t);
      }
      alerts.update(motors, new double[0], 0);
    }
    assertEquals(2, alerts.faults.count("Arm/gone"), "off the bus twice: two starts");
    assertEquals(2, alerts.faults.count("Arm/drops"), "its yellow line's own count");
    assertEquals(List.of("Arm/drops"), alerts.faults.active());
  }
}
