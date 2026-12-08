package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import frc.lib.slothtune.MotorGuard.Motor;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Red means broken now; yellow is history with its count; a shared cause is one line. */
class DashboardAlertsTest {
  static final String WIRING = "{\"pdhPorts\": {\"frontleft drive\": 7}, \"buses\": [{\"name\": \"roboRIO CAN\","
      + " \"orderConfirmed\": true, \"chain\": [\"roboRIO\", \"frontleft steer\", \"frontleft drive\","
      + " \"frontright drive\", \"PDH\"]}]}";

  @Test
  void aMappedRobotSaysWhereToLook() {
    WiringMap w = WiringMap.parse(WIRING);
    assertEquals(" (PDH port 7)", w.power("frontleft drive"));
    assertEquals(" (on the CAN cable between frontleft steer and frontright drive)", w.can("frontleft drive"));
    assertEquals("", w.power("frontright drive"), "a port nobody mapped says nothing");
    assertEquals(" (first on the CAN cable, before frontleft steer)", w.can("roboRIO"));
  }

  @Test
  void aChainNobodyConfirmedNamesNoNeighbors() {
    WiringMap w = WiringMap.parse(WIRING.replace("\"orderConfirmed\": true", "\"orderConfirmed\": false"));
    assertEquals("", w.can("frontleft drive"), "the code's guess at the order would send people to the wrong plug");
    assertEquals(" (PDH port 7)", w.power("frontleft drive"));
  }

  @Test
  void aMotorOffTheBusSaysWhichPortAndWhichPlugs() {
    alerts.setWiring(WiringMap.parse(WIRING));
    FakeMotorChannel c = add("frontleft drive");
    c.present = false;
    run(1.0);
    String gone = shown("frontleft drive/gone");
    assertTrue(gone.startsWith("kError"), gone);
    assertTrue(gone.contains("check its power (PDH port 7) and CAN plugs (on the CAN cable between frontleft steer"
        + " and frontright drive)"), gone);
  }

  /** Decision 270 (12-07): the cable to the module on CAN 1 and 2 was cut. */
  @Test
  void aWholeModuleOffTheBusIsOneRedLineAboutItsCable() {
    FakeMotorChannel drive = add("frontright drive");
    FakeMotorChannel steer = add("frontright steer");
    add("frontleft drive");
    drive.canId = 1;
    steer.canId = 2;
    run(1.0);
    drive.present = false;
    steer.present = false;
    run(0.1);
    String line = shown("module/frontright/gone");
    assertTrue(line.startsWith("kError"), alerts.showing.toString());
    assertTrue(line.contains("frontright module (CAN 1, 2) is off the CAN bus now"), line);
    assertTrue(line.contains("a cable to that module is cut"), line);
    assertEquals("", shown("frontright drive/gone"), "one line for the module, not one per controller");
    assertEquals("", shown("frontright steer/gone"));
    // Plugged back in: the red goes, a yellow says it happened, still as the module.
    drive.present = true;
    steer.present = true;
    run(0.1);
    assertEquals("", shown("module/frontright/gone"));
    assertTrue(shown("module/frontright/drops").startsWith("kWarning"), alerts.showing.toString());
    assertTrue(shown("module/frontright/drops").contains("dropped off the CAN bus once, all its controllers together"),
        shown("module/frontright/drops"));
    assertEquals("", shown("frontright drive/drops"));
  }

  @Test
  void oneControllerOfAModuleOffIsStillItsOwnPower() {
    FakeMotorChannel drive = add("frontright drive");
    add("frontright steer");
    run(1.0);
    drive.present = false;
    run(0.1);
    assertEquals("", shown("module/frontright/gone"), "its steering motor is still heard: not the module's cable");
    assertTrue(shown("frontright drive/gone").contains("check its power"), alerts.showing.toString());
  }

  @Test
  void aModulesControllersDroppingAtDifferentTimesAreTheirOwn() {
    FakeMotorChannel drive = add("frontright drive");
    FakeMotorChannel steer = add("frontright steer");
    run(1.0);
    drive.present = false;
    run(0.1);
    drive.present = true;
    run(2.0);
    steer.present = false;
    run(0.1);
    steer.present = true;
    run(0.1);
    assertEquals("", shown("module/frontright/drops"), "two seconds apart: two separate dropouts");
    assertTrue(shown("frontright drive/drops").startsWith("kWarning"), alerts.showing.toString());
    assertTrue(shown("frontright steer/drops").startsWith("kWarning"), alerts.showing.toString());
  }

  static final String CHAIN = "{\"buses\": [{\"name\": \"rio\", \"orderConfirmed\": true, \"chain\":"
      + " [\"roboRIO\", \"A\", \"B\", \"C\", \"D\", \"PDH\"]}]}";

  /** Decision 271: devices past a cut go silent together; one red line names the cable. */
  @Test
  void aCutIsOneRedLineNamingTheCableBeforeTheSilentOnes() {
    alerts.setWiring(WiringMap.parse(CHAIN));
    for (String n : new String[] {"A", "B", "C", "D"}) {
      add(n).canId = n.charAt(0) - 'A' + 1;
    }
    run(1.0);
    channels.get(2).present = false;
    channels.get(3).present = false;
    run(0.1);
    String line = shown("cut/rio/now");
    assertTrue(line.startsWith("kError"), alerts.showing.toString());
    assertTrue(line.contains("CAN cut between B and C: 2 devices past it are silent (CAN 3, 4)"), line);
    assertEquals("", shown("C/gone"), "one line for the cut, not one per device");
    assertEquals("", shown("D/gone"));
    // Plugged back in: the red goes; a yellow says the cable between B and C came and went.
    channels.get(2).present = true;
    channels.get(3).present = true;
    run(0.1);
    assertEquals("", shown("cut/rio/now"));
    String drops = shown("cut/rio/drops/C");
    assertTrue(drops.startsWith("kWarning"), alerts.showing.toString());
    assertTrue(drops.contains("CAN cable between B and C comes and goes: 2 devices dropped off together once"), drops);
    assertTrue(drops.contains("A loose plug or a nicked wire there"), drops);
    assertEquals("", shown("C/drops"));
  }

  /** Decision 272: with no confirmed order, say only what is certain. */
  @Test
  void withoutAConfirmedOrderTheCutSaysWhichDevicesAreAndWhereToStart() {
    for (String n : new String[] {"A", "B", "C", "D", "E"}) {
      add(n).canId = n.charAt(0) - 'A' + 1;
    }
    run(1.0);
    channels.get(1).present = false;
    channels.get(3).present = false;
    channels.get(4).present = false;
    run(0.1);
    String line = shown("cut//now");
    assertTrue(line.contains("CAN cut: 3 devices went silent together (CAN 2, 4, 5)"), alerts.showing.toString());
    assertTrue(line.contains("follow the cable from the roboRIO, the cut is just before the first of them you reach"), line);
  }

  @Test
  void nothingHeardOnTheBusIsItsStart() {
    add("A");
    add("B");
    run(1.0);
    channels.forEach(c -> c.present = false);
    run(0.1);
    assertTrue(shown("cut//now").contains("nothing on the CAN bus is heard"), alerts.showing.toString());
    assertTrue(shown("cut//now").contains("the plug in the roboRIO or the first cable"), shown("cut//now"));
  }

  @Test
  void devicesGoingSilentAtDifferentTimesAreEachTheirOwn() {
    add("A");
    add("B");
    add("C");
    run(1.0);
    channels.get(0).present = false;
    run(2.0);
    channels.get(1).present = false;
    run(0.1);
    assertEquals("", shown("cut//now"), "two seconds apart: not one cut");
    assertTrue(shown("A/gone").startsWith("kError"), alerts.showing.toString());
    assertTrue(shown("B/gone").startsWith("kError"), alerts.showing.toString());
  }

  /** Decision 275: dropping together while the bus counts errors is a nicked or half-cut wire. */
  @Test
  void droppingTogetherWithBusErrorsIsANickedWire() {
    alerts.setWiring(WiringMap.parse(CHAIN));
    for (String n : new String[] {"A", "B", "C", "D"}) {
      add(n);
    }
    run(1.0);
    for (int i = 0; i < 2; i++) {
      channels.get(2).present = false;
      channels.get(3).present = false;
      run(0.1);
      channels.get(2).present = true;
      channels.get(3).present = true;
      run(1.0);
    }
    alerts.update(motors, new double[] {0.3, 0, 0, 0, 0, 14}, 0);
    String line = shown("cut/rio/drops/C");
    assertTrue(line.contains("2 devices dropped off together 2 times"), alerts.showing.toString());
    assertTrue(line.contains("and the bus saw errors in 14 loops. A nicked or half-cut wire there"), line);
  }

  /** Decision 274: a SystemCore's buses each judged on their own, named by label, color and port. */
  @Test
  void eachSystemCoreBusIsJudgedOnItsOwn() {
    alerts.setWiring(WiringMap.parse("{\"controller\": \"SystemCore\", \"buses\": ["
        + "{\"name\": \"drive\", \"label\": \"Drive train\", \"color\": \"yellow\", \"port\": \"S0\","
        + " \"orderConfirmed\": false, \"chain\": [\"roboRIO\", \"A\", \"B\"]},"
        + "{\"name\": \"intake\", \"label\": \"Intake\", \"color\": \"white\", \"port\": \"S2\","
        + " \"orderConfirmed\": true, \"chain\": [\"roboRIO\", \"C\", \"D\", \"E\"]}]}"));
    for (String n : new String[] {"A", "B", "C", "D", "E"}) {
      add(n);
    }
    run(1.0);
    channels.get(3).present = false;
    channels.get(4).present = false;
    alerts.update(motors, Map.of(0, new double[] {0.3, 0, 0, 0, 0, 5}, 2, new double[] {0.2, 0, 0, 0, 0, 0}), 0);
    run(0.1);
    alerts.update(motors, Map.of(0, new double[] {0.3, 0, 0, 0, 0, 5}, 2, new double[] {0.2, 0, 0, 0, 0, 0}), 0);
    String cut = shown("cut/intake/now");
    assertTrue(cut.contains("Intake CAN (white cable, port S2) cut between C and D: 2 devices past it are silent"),
        alerts.showing.toString());
    assertEquals("", shown("cut/drive/now"), "the drive train bus is fine");
    assertTrue(shown("can/drive/errors").contains("Drive train CAN (yellow cable, port S0) bus errors in 5 loops"),
        alerts.showing.toString());
    assertEquals("", shown("can/intake/errors"), "errors on one bus are not the other's");
  }

  @Test
  void aBusSaysWhichPortItIsOn() {
    WiringMap w = WiringMap.parse("{\"buses\": [{\"name\": \"a\", \"port\": \"S3\", \"chain\": []},"
        + " {\"name\": \"b\", \"chain\": [\"x\"]}]}");
    assertEquals(3, w.buses().get(0).port);
    assertEquals(1, w.buses().get(1).port, "no port: its place in the map");
    assertEquals("b", w.busOf("x").name);
    assertEquals("roboRIO", w.controller());
    assertFalse(RobotSignals.PerBus.available(), "WPILib 2026 has no per-bus CAN status");
  }

  @Test
  void protectionSwitchedOffIsRed() {
    alerts.protectionOff(true, false);
    assertTrue(shown("protection").startsWith("kError"), shown("protection"));
    alerts.protectionOff(false, false);
    assertEquals("", shown("protection"));
  }

  @Test
  void aBrokenMapIsNoMap() {
    assertEquals("", WiringMap.parse("not json").power("frontleft drive"));
    assertEquals("", WiringMap.load(java.nio.file.Path.of("no", "such", "wiring.json")).can("x"));
  }

  private final MotorGuard guard = new MotorGuard();
  private final List<FakeMotorChannel> channels = new ArrayList<>();
  private final List<Motor> motors = new ArrayList<>();
  private final DashboardAlerts alerts = new DashboardAlerts(false);
  private double t;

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

  private String shown(String key) {
    return alerts.showing.getOrDefault(key, "");
  }

  @Test
  void aFaultThatAlreadyClearedIsYellowNotRed() {
    FakeMotorChannel c = add("Feeder");
    c.sticky = "sensor";
    run(0.1);
    assertEquals("", shown("Feeder/flags"), "nothing is broken now");
    assertTrue(shown("Feeder/history").startsWith("kWarning"), shown("Feeder/history"));
    c.faults = "gate driver";
    run(0.1);
    assertTrue(shown("Feeder/flags").startsWith("kError"), "an active fault is red");
  }

  @Test
  void aShutoffIsRedAndStaysCountedAfterItCools() {
    FakeMotorChannel c = add("Arm");
    c.ignoresLimit = true;
    c.demandA = 40;
    for (int i = 0; i < 3000 && !shown("Arm/shutoff").startsWith("kError"); i++) {
      run(0.02);
    }
    assertTrue(shown("Arm/shutoff").startsWith("kError"), "a cut motor is red, never a yellow warning");
    c.demandA = 0;
    for (int i = 0; i < 30000 && guard.motor("Arm").stage() != MotorGuard.Stage.OK; i++) {
      run(0.02);
    }
    assertEquals("", shown("Arm/shutoff"));
    assertTrue(shown("Arm/overheated").contains("cut off once"), shown("Arm/overheated"));
    assertTrue(shown("Arm/overheated").startsWith("kWarning"));
  }

  @Test
  void aBatteryDipOnMostMotorsIsOneLine() {
    for (int i = 0; i < 6; i++) {
      add("M" + i);
    }
    run(0.1);
    channels.forEach(c -> c.brownout = true);
    run(0.1);
    assertTrue(shown("flood/brownouts").contains("6 motors saw low voltage"), alerts.showing.toString());
    assertFalse(alerts.showing.keySet().stream().anyMatch(k -> k.startsWith("M") && k.endsWith("/brownouts")),
        "no line per motor: " + alerts.showing);
  }

  @Test
  void aControllerTheCodeCreatedWrongIsInfoForAProgrammer() {
    FakeMotorChannel c = add("Shooter leader");
    c.model = "SPARK Flex";
    c.codeClass = "SPARK MAX";
    run(0.1);
    assertEquals("", shown("Shooter leader/flags"), "not red: nothing to fix at the cart");
    assertTrue(shown("Shooter leader/code").startsWith("kInfo"), shown("Shooter leader/code"));
    assertTrue(shown("Shooter leader/code").contains("for a programmer"), shown("Shooter leader/code"));
  }

  @Test
  void aStalledMotorSaysClearTheJamNotWaitForItToCool() {
    FakeMotorChannel c = new FakeMotorChannel(80);
    c.demandA = 100;
    channels.add(c);
    motors.add(guard.register("Intake pivot", c, MotorKind.VORTEX, false, true));
    for (int i = 0; i < 3000 && !shown("Intake pivot/shutoff").startsWith("kError"); i++) {
      run(0.02);
    }
    String cut = shown("Intake pivot/shutoff");
    assertTrue(cut.contains("clear the jam") && !cut.contains("until it cools"), cut);
    guard.override("ALL", 20, t);
    run(0.1);
    assertTrue(shown("override").contains("Still off: Intake pivot (stalled: clear the jam)"), shown("override"));
  }

  @Test
  void theDriversOverrideShowsWithTheTimeLeft() {
    add("Arm");
    run(0.1);
    assertEquals("", shown("override"));
    guard.override("ALL", 20, t);
    run(6);
    assertTrue(shown("override").contains("14 s left"), shown("override"));
  }
}
