package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringPublisher;
import java.util.List;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class BatteryPickerTest {
  private NetworkTableInstance nt;
  private StringPublisher dashboard;

  @BeforeEach
  void setUp() {
    nt = NetworkTableInstance.create();
    dashboard = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED).publish();
  }

  @AfterEach
  void tearDown() {
    nt.close();
  }

  private String str(String topic) {
    return nt.getStringTopic(topic).subscribe("?").get();
  }

  private double num(String topic) {
    return nt.getDoubleTopic(topic).subscribe(-1).get();
  }

  @Test
  void startsEmptyAndOffersOneToTwelveByDefault() {
    BatteryPicker p = new BatteryPicker(nt, List.of());
    assertEquals("", p.update(0, 0, 12.7, true));
    assertEquals("String Chooser", str(SlothTuneTopics.BATTERY_CHOOSER + ".type"));
    String[] options = nt.getStringArrayTopic(SlothTuneTopics.BATTERY_OPTIONS).subscribe(new String[0]).get();
    assertEquals(13, options.length, "1 to 12, then Borrowed");
    assertEquals("1", options[0]);
    assertEquals("Borrowed", options[12]);
    assertEquals("", str(SlothTuneTopics.BATTERY_ID));
  }

  @Test
  void elastic2027sChooserTopicsWorkBesides2026s() {
    // Decision 337: Elastic 2027 writes the pick to selected/tune and reads what's in from
    // selected/value; 2026's selected and active keep working beside them.
    BatteryPicker p = new BatteryPicker(nt, List.of("2024-1", "2025-3"));
    p.update(0, 1, 12.8, true);
    StringPublisher elastic2027 = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED_TUNE).publish();
    elastic2027.set("2024-1");
    assertEquals("2024-1", p.update(10, 1, 12.75, true));
    assertEquals("2024-1", str(SlothTuneTopics.BATTERY_ACTIVE_VALUE));
    assertEquals("2024-1", str(SlothTuneTopics.BATTERY_ACTIVE));
    dashboard.set("2025-3");
    assertEquals("2025-3", p.update(11, 1, 12.8, true), "a 2026 pick after it still counts");
    assertEquals("2025-3", str(SlothTuneTopics.BATTERY_ACTIVE_VALUE));
  }

  @Test
  void aPickIsTakenWithItsRestingVoltage() {
    BatteryPicker p = new BatteryPicker(nt, List.of("2024-1", "2025-3"));
    p.update(0, 1, 12.8, true);
    dashboard.set("2025-3");
    assertEquals("2025-3", p.update(10, 1, 12.81, true));
    assertEquals("2025-3", str(SlothTuneTopics.BATTERY_ID));
    assertEquals("2025-3", str(SlothTuneTopics.BATTERY_ACTIVE));
    assertEquals(12.81, num(SlothTuneTopics.BATTERY_REST_VOLTS), 1e-9);
    assertEquals("Battery 2025-3: 12.81 V at rest, FRESH \u00b7 next: 2024-1", str(SlothTuneTopics.BATTERY_CHECK));
    assertEquals("fresh", str(SlothTuneTopics.BATTERY_FRESH));
  }

  @Test
  void theCheckLineSaysWhatToDo() {
    // Decision 340: FRESH or NOT FRESH, and why; the swap is the next battery.
    assertEquals("Pick the battery number", BatteryPicker.checkText("", Double.NaN));
    assertEquals("Battery 4: 12.84 V at rest, FRESH", BatteryPicker.checkText("4", 12.84));
    assertEquals("Battery 4: 12.72 V at rest, NOT FRESH: not fully charged", BatteryPicker.checkText("4", 12.72));
    assertEquals("Battery 4: 12.55 V at rest, NOT FRESH: not fully charged", BatteryPicker.checkText("4", 12.55));
    assertEquals("Battery 4: 12.45 V at rest, NOT FRESH: CHARGE IT", BatteryPicker.checkText("4", 12.45));
    assertEquals("Battery 4: 12.10 V at rest, NOT FRESH: CHARGE IT \u00b7 swap for 3",
        BatteryPicker.checkText("4", 12.1, null, "3"));
    assertEquals("Battery 4: NOT FRESH: in a match since charged \u00b7 swap for 3",
        BatteryPicker.checkText("4", 12.9, 150, true, null, "3"), "a reading from before the match is out of date");
    assertEquals("Battery 4: NOT FRESH: used 2 min since charged \u00b7 swap for 3",
        BatteryPicker.checkText("4", 12.9, 150, false, null, "3"));
    assertEquals("Battery 4: 12.90 V at rest, FRESH \u00b7 next: 3", BatteryPicker.checkText("4", 12.9, 30, false, null, "3"),
        "half a minute of pit testing is not a use");
    assertTrue(BatteryPicker.checkText("4", Double.NaN).contains("read once the robot is disabled"));
  }

  @Test
  void aPickMadeWhileDrivingIsReadOnceTheRobotRests() {
    BatteryPicker p = new BatteryPicker(nt, List.of());
    p.update(0, 1, 11.2, false);
    dashboard.set("4");
    p.update(10, 1, 11.2, false);
    p.update(11, 1, 12.4, true);
    assertTrue(Double.isNaN(num(SlothTuneTopics.BATTERY_REST_VOLTS)), "just disabled: still recovering");
    p.update(13.5, 1, 12.62, true);
    assertEquals(12.62, num(SlothTuneTopics.BATTERY_REST_VOLTS), 1e-9, "no second pick needed");
    assertEquals("Battery 4: 12.62 V at rest, NOT FRESH: not fully charged \u00b7 swap for 1", str(SlothTuneTopics.BATTERY_CHECK));
    p.update(30, 1, 12.75, true);
    assertEquals(12.62, num(SlothTuneTopics.BATTERY_REST_VOLTS), 1e-9, "read once per pick");
  }

  @Test
  void aNewConnectionAfterThePickNeverBlanksIt() {
    BatteryPicker p = new BatteryPicker(nt, List.of(), true);
    p.update(0, 1, 12.7, true);
    dashboard.set("5");
    assertEquals("5", p.update(5, 1, 12.7, true));
    // A laptop command connects (every CLI command is one), and the student re-picks right then.
    p.update(6, 2, 12.7, true);
    dashboard.set("8");
    assertEquals("8", p.update(6.5, 2, 12.7, true), "the restore window is only for the first pick");
    assertEquals("8", str(SlothTuneTopics.BATTERY_SELECTED));
  }

  @Test
  void aPickMadeWhileDrivingHasNoRestingVoltage() {
    BatteryPicker p = new BatteryPicker(nt, List.of());
    p.update(0, 1, 11.2, false);
    dashboard.set("4");
    p.update(10, 1, 11.2, false);
    assertTrue(Double.isNaN(num(SlothTuneTopics.BATTERY_REST_VOLTS)), "11.2 V under load is not a rest voltage");
  }

  @Test
  void aDashboardPuttingBackItsOldPickAfterARebootIsAskedAgain() {
    BatteryPicker p = new BatteryPicker(nt, List.of());
    p.update(0, 0, 12.7, true);
    // The dashboard reconnects to the rebooted robot and sends what it had: the old battery.
    dashboard.set("7");
    assertEquals("", p.update(0.5, 1, 12.7, true), "not taken: it may be the battery from before the swap");
    assertEquals("", str(SlothTuneTopics.BATTERY_SELECTED), "cleared, so the drop-down shows nothing picked");
    // The drive team picks, even the same number.
    dashboard.set("7");
    assertEquals("7", p.update(6, 1, 12.7, true));
  }

  @Test
  void aDashboardAlreadyConnectedAtTheFirstLoopIsAskedAgainAfterAPowerOn() {
    // The usual order: the NT server starts first, Elastic reconnects while the robot code is still
    // building the drivetrain, and its old pick is waiting at the first loop.
    BatteryPicker p = new BatteryPicker(nt, List.of(), true);
    dashboard.set("7");
    assertEquals("", p.update(0.2, 1, 12.7, true), "maybe the battery from before the swap");
    assertEquals("", str(SlothTuneTopics.BATTERY_SELECTED));
  }

  @Test
  void aCodeRestartKeepsThePickTheDashboardPutsBack() {
    BatteryPicker p = new BatteryPicker(nt, List.of(), false);
    dashboard.set("7");
    assertEquals("7", p.update(0.2, 1, 12.7, true), "the roboRIO stayed on, so the battery did too");
  }

  @Test
  void theCheckLineCarriesTheGradeAndTheNextBattery() {
    BatteryPicker p = new BatteryPicker(nt, List.of("1", "2", "3", "4"), true,
        java.util.Map.of("1", "retire", "2", "practice", "3", "good"), null);
    assertEquals("Pick the battery number (next to use: 3)", str(SlothTuneTopics.BATTERY_CHECK),
        "good before practice before not measured; never a retired one");
    p.update(0, 1, 12.8, true);
    dashboard.set("2");
    p.update(10, 1, 12.8, true);
    assertEquals("Battery 2: 12.80 V at rest, FRESH \u00b7 practice only \u00b7 next: 3", str(SlothTuneTopics.BATTERY_CHECK));
    dashboard.set("3");
    p.update(11, 1, 12.8, true);
    assertEquals("Battery 3: 12.80 V at rest, FRESH \u00b7 next: 2", str(SlothTuneTopics.BATTERY_CHECK),
        "3 is in now; 2 is the best of the rest");
    assertEquals("2", str(SlothTuneTopics.BATTERY_NEXT));
    dashboard.set("1");
    p.update(12, 1, 12.8, true);
    assertTrue(str(SlothTuneTopics.BATTERY_CHECK).contains("RETIRE it"), str(SlothTuneTopics.BATTERY_CHECK));
  }

  @Test
  void theBatteryPickedLongestAgoIsNextAcrossPowerOns(@org.junit.jupiter.api.io.TempDir java.nio.file.Path dir) {
    java.nio.file.Path log = dir.resolve("picks.txt");
    var grades = java.util.Map.of("1", "good", "2", "good", "3", "good");
    BatteryPicker p = new BatteryPicker(nt, List.of("1", "2", "3"), true, grades, log);
    p.update(0, 1, 12.8, true);
    for (String b : List.of("1", "2", "3")) {
      dashboard.set(b);
      p.update(10 + Integer.parseInt(b), 1, 12.8, true);
    }
    assertEquals("1", p.next(), "1 has been off the robot longest");
    nt.close();
    // A power-on later: a new robot program reads the order back.
    nt = NetworkTableInstance.create();
    dashboard = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED).publish();
    BatteryPicker after = new BatteryPicker(nt, List.of("1", "2", "3"), true, grades, log);
    assertEquals("1", after.next());
    after.update(0, 1, 12.8, true);
    dashboard.set("1");
    after.update(10, 1, 12.8, true);
    assertEquals("2", after.next(), "1 is in; 2 was picked before 3");
  }

  @Test
  void theRosterComesFromTheConfigWithoutDuplicates() {
    SlothTuneConfig c = SlothTuneConfig.parse("{\"batteries\": [1, \"2024-3\", 1, \" \", 2.0]}");
    assertEquals(List.of("1", "2024-3", "2"), c.batteries);
    BatteryPicker p = new BatteryPicker(nt, c.batteries);
    assertArrayEquals(new String[] {"1", "2024-3", "2", "Borrowed"},
        nt.getStringArrayTopic(SlothTuneTopics.BATTERY_OPTIONS).subscribe(new String[0]).get(),
        "the team's list, then Borrowed for a battery without a team number");
    assertEquals(c.batteries, p.roster());
  }

  @Test
  void gradesComeFromTheConfigAndANonsenseGradeIsAWarning() {
    SlothTuneConfig c = SlothTuneConfig.parse("{\"batteryGrades\": {\"7\": \"Practice\", \"8\": \"great\", \"_note\": \"x\"}}");
    assertEquals(java.util.Map.of("7", "practice"), c.batteryGrades);
    assertTrue(c.warnings.stream().anyMatch(w -> w.contains("battery 8")), c.warnings.toString());
  }

  // ---------------------------------------------------------------- decision 340: a fresh battery

  private static void run(BatteryPicker p, double from, double to, boolean enabled, boolean fms, double volts) {
    for (double t = from; t < to - 1e-9; t += 0.02) {
      p.update(t, 1, volts, !enabled, fms);
    }
  }

  @Test
  void aBatteryThatRanAMatchIsNotFreshAfterAPowerOn(@org.junit.jupiter.api.io.TempDir java.nio.file.Path dir) {
    java.nio.file.Path log = dir.resolve("picks.txt");
    BatteryPicker p = new BatteryPicker(nt, List.of("1", "2", "3"), true, java.util.Map.of(), log);
    p.update(0, 1, 12.86, true, false);
    dashboard.set("1");
    p.update(5, 1, 12.86, true, false);
    assertEquals("fresh", str(SlothTuneTopics.BATTERY_FRESH));
    run(p, 6, 156, true, true, 11.5);           // a match: 2.5 minutes enabled, the FMS attached
    p.update(157, 1, 12.3, true, true);
    assertEquals("in a match since charged", str(SlothTuneTopics.BATTERY_FRESH));
    assertTrue(str(SlothTuneTopics.BATTERY_CHECK).startsWith("Battery 1: NOT FRESH: in a match since charged \u00b7 swap for "),
        str(SlothTuneTopics.BATTERY_CHECK));
    assertTrue(p.used("1"));
    nt.close();
    // Powered off, not swapped, powered on: the drive team picks 1 again and it reads 12.62 V.
    nt = NetworkTableInstance.create();
    dashboard = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED).publish();
    BatteryPicker after = new BatteryPicker(nt, List.of("1", "2", "3"), true, java.util.Map.of(), log);
    after.update(0, 1, 12.62, true, false);
    dashboard.set("1");
    after.update(5, 1, 12.62, true, false);
    assertEquals("in a match since charged", str(SlothTuneTopics.BATTERY_FRESH), "the use log kept it across the power-on");
    assertEquals("2", after.next(), "swap for one not used since charged");
  }

  @Test
  void aChargedReadingStartsItsUseOver(@org.junit.jupiter.api.io.TempDir java.nio.file.Path dir) {
    java.nio.file.Path log = dir.resolve("picks.txt");
    BatteryPicker p = new BatteryPicker(nt, List.of("1", "2"), true, java.util.Map.of(), log);
    p.update(0, 1, 12.85, true, false);
    dashboard.set("1");
    p.update(5, 1, 12.85, true, false);
    run(p, 6, 100, true, false, 11.8);          // 94 s of practice driving, no FMS
    p.update(101, 1, 12.4, true, false);
    assertEquals("used 1 min since charged", str(SlothTuneTopics.BATTERY_FRESH));
    nt.close();
    // Charged overnight: picked again, it reads 12.95 V. Fresh again.
    nt = NetworkTableInstance.create();
    dashboard = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED).publish();
    BatteryPicker after = new BatteryPicker(nt, List.of("1", "2"), true, java.util.Map.of(), log);
    assertTrue(after.used("1"), "until it is read again");
    after.update(0, 1, 12.95, true, false);
    dashboard.set("1");
    after.update(5, 1, 12.95, true, false);
    assertEquals("fresh", str(SlothTuneTopics.BATTERY_FRESH));
    assertEquals("Battery 1: 12.95 V at rest, FRESH \u00b7 next: 2", str(SlothTuneTopics.BATTERY_CHECK));
  }

  @Test
  void aPickReadWhileDrivingKeepsTheUseSinceThePick() {
    BatteryPicker p = new BatteryPicker(nt, List.of("1"), false);
    p.update(0, 1, 11.0, false, false);
    dashboard.set("1");
    p.update(1, 1, 11.0, false, false);         // picked while driving: no rest reading yet
    run(p, 1.02, 90, true, false, 11.0);
    run(p, 90, 93, false, false, 12.85);       // disabled: read at rest, and it reads charged
    assertEquals("used 1 min since charged", str(SlothTuneTopics.BATTERY_FRESH),
        "the driving after the pick still counts");
  }

  @Test
  void freshPrefersABatteryNotUsedSinceCharged(@org.junit.jupiter.api.io.TempDir java.nio.file.Path dir) throws Exception {
    java.nio.file.Path log = dir.resolve("picks.txt");
    // An older use log, without use: still read (decision 340 added ";used=" and ";match=1").
    java.nio.file.Files.writeString(log, "# old\n1=1\n2=2;used=200.0;match=1\n3=3\n");
    BatteryPicker p = new BatteryPicker(nt, List.of("1", "2", "3"), true, java.util.Map.of(), log);
    assertTrue(p.used("2"));
    assertTrue(!p.used("1") && !p.used("3"));
    assertEquals("1", p.next());
    p.update(0, 1, 12.9, true, false);
    dashboard.set("1");
    p.update(5, 1, 12.9, true, false);
    assertEquals("3", p.next(), "2 was in a match since it last read charged; 3 wasn't");
  }

  @Test
  void theLongestCheckLineFitsTheElasticWidget() {
    // tools/slothtune/elastic.py sizes the Battery check widget for CHECK_MAX_CHARS (test_elastic.py).
    String[] worst = {
        BatteryPicker.checkText("2025-12", Double.NaN, 0, false, "retire", "2025-10"),
        BatteryPicker.checkText("2025-12", 12.21, 0, false, "retire", "2025-10"),
        BatteryPicker.checkText("2025-12", 12.71, 0, false, "retire", "2025-10"),
        BatteryPicker.checkText("2025-12", 12.9, 6000, false, "retire", "2025-10"),
        BatteryPicker.checkText("2025-12", 12.9, 150, true, "retire", "2025-10")};
    for (String w : worst) {
      assertTrue(w.length() <= BatteryPicker.CHECK_MAX_CHARS, w.length() + ": " + w);
    }
  }
}
