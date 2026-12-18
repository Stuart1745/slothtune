package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringSubscriber;
import frc.lib.slothtune.MotorGuard.Motor;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/** Decision 333: a new red line pops up on Elastic once; yellow doesn't; a flapping one can't flood. */
class ElasticNotifierTest {
  private double t = 0;
  private final ElasticNotifier popups = ElasticNotifier.recordOnly(() -> t);
  private final DashboardAlerts alerts = new DashboardAlerts(false, popups);
  private final MotorGuard guard = new MotorGuard();
  private final List<Motor> motors = new ArrayList<>();
  private final List<FakeMotorChannel> channels = new ArrayList<>();

  private FakeMotorChannel add(String name) {
    FakeMotorChannel c = new FakeMotorChannel(20);
    channels.add(c);
    motors.add(guard.register(name, c, MotorKind.NEO_550, false, false));
    return c;
  }

  private void run(double seconds) {
    for (long i = 0; i < Math.round(seconds / 0.02); i++) {
      channels.forEach(c -> c.advance(0.02));
      t += 0.02;
      guard.update(t);
    }
    alerts.update(motors, new double[0], guard.overrideRemainingS(t));
  }

  @Test
  void aMotorOffTheBusPopsUpOnceWithItsOwnLine() {
    FakeMotorChannel c = add("Feeder");
    c.canId = 9;
    run(1.0);
    assertTrue(popups.sent.isEmpty(), "nothing is broken");
    c.present = false;
    run(0.1);
    run(0.1);
    run(0.1);
    assertEquals(1, popups.sent.size(), "one pop-up while it stays red: " + popups.sent);
    ElasticNotifier.Notice n = popups.sent.get(0);
    assertEquals(ElasticNotifier.Level.ERROR, n.level());
    assertEquals("Feeder (CAN 9) is off the CAN bus now", n.title());
    assertEquals(alerts.showing.get("Feeder/gone"), "kError: " + n.description(), "the alert's own text");
  }

  @Test
  void aFlappingAlertPopsUpOncePer30Seconds() {
    FakeMotorChannel c = add("Feeder");
    run(1.0);
    for (int i = 0; i < 10; i++) {
      c.present = false;
      run(0.1);
      c.present = true;
      run(0.1);
    }
    assertEquals(1, popups.sent.size(), "ten drops in 2 s: " + popups.sent);
    run(ElasticNotifier.REPEAT_S);
    c.present = false;
    run(0.1);
    assertEquals(2, popups.sent.size(), "30 s later it may pop up again");
  }

  @Test
  void yellowLinesDoNotPopUp() {
    assertFalse(ElasticNotifier.WARNINGS_POP_UP, "decision 333's default");
    alerts.battery("");
    assertTrue(alerts.showing.get("battery").startsWith("kWarning"));
    FakeMotorChannel c = add("Feeder");
    run(1.0);
    c.present = false;
    run(0.1);
    c.present = true;
    run(0.1);
    assertTrue(alerts.showing.get("Feeder/drops").startsWith("kWarning"), alerts.showing.toString());
    assertEquals(1, popups.sent.size(), "only the red line: " + popups.sent);
    assertTrue(popups.raised("x", ElasticNotifier.Level.ERROR, "red"));
    assertFalse(popups.raised("y", ElasticNotifier.Level.INFO, "for a programmer"));
  }

  @Test
  void protectionOffPopsUpAtBoot() {
    alerts.protectionOff(true, false);
    assertEquals(1, popups.sent.size());
    assertEquals("Motor heat and stall protection is OFF (slothtune.json)", popups.sent.get(0).title());
    alerts.protectionOff(true, false);
    assertEquals(1, popups.sent.size(), "still on: not new");
  }

  @Test
  void aLongFirstClauseGetsTheGeneralTitle() {
    assertEquals(ElasticNotifier.TITLE, ElasticNotifier.title("no colon at all"));
    assertEquals(ElasticNotifier.TITLE, ElasticNotifier.title("x".repeat(61) + ": then"));
    assertEquals("CAN bus shut down once", ElasticNotifier.title("CAN bus shut down once: check termination"));
  }

  @Test
  void theJsonIsElasticLibs() {
    String j = ElasticNotifier.json(new ElasticNotifier.Notice(ElasticNotifier.Level.ERROR, "A \"b\"",
        "c\\d\ne\u0001", 0));
    assertEquals("{\"level\":\"ERROR\",\"title\":\"A \\\"b\\\"\",\"description\":\"c\\\\d\\ne\\u0001\","
        + "\"displayTime\":6000,\"width\":350.0,\"height\":-1.0}", j);
    Object parsed = MiniJson.parse(j);
    assertTrue(parsed instanceof java.util.Map, j);
    assertEquals("c\\d\ne\u0001", ((java.util.Map<?, ?>) parsed).get("description"));
  }

  @Test
  void itPublishesOnElasticsTopicOnlyWhenGivenNetworkTables() {
    NetworkTableInstance nt = NetworkTableInstance.create();
    try (StringSubscriber sub = nt.getStringTopic(ElasticNotifier.TOPIC).subscribe("")) {
      ElasticNotifier live = new ElasticNotifier(() -> t, nt);
      live.raised("k", ElasticNotifier.Level.ERROR, "Feeder is off the CAN bus now: check its plugs");
      String got = sub.get();
      assertTrue(got.startsWith("{\"level\":\"ERROR\",\"title\":\"Feeder is off the CAN bus now\""), got);
      assertEquals("/Elastic/RobotNotifications", ElasticNotifier.TOPIC);
    } finally {
      nt.close();
    }
  }
}
