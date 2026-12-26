package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/**
 * Decisions 409, 410, 413: the tables the Systems tab's Shape and limits saves to slothtune.json, as
 * the robot looks them up. The numbers in the first two tests are the ones
 * tools/slothtune/tests/test_mechshape_409.py checks against the laptop's own sums (TheRobotsSums):
 * change one side and the other must follow.
 */
class SystemTablesTest {
  private static final double EPS = 1e-9;

  private static SlothTuneConfig config() {
    return SlothTuneConfig.parse("""
        {"systems": {
          "Arm": {"min": -10, "max": 100, "gravity": {"unit": "V", "from": 0, "to": 4, "volts": [0, 1, 4, 9, 16], "source": "shape"}},
          "Wrist": {"min": -20, "max": 60,
                    "gravity": {"unit": "V", "from": 0, "to": 2, "with": "Lift", "with_from": 0, "with_to": 1,
                                "volts": [[0, 2, 4], [10, 12, 14]], "source": "measured"},
                    "keepout": {"with": "Lift", "from": 0, "to": 2, "min": [0, 10, null], "max": [50, 40, null]}},
          "Elbow": {"keepout": {"with": "Arm", "from": 0, "to": 1, "min": [0, 30], "max": [20, 50]}},
          "Bad": {"gravity": {"from": 0, "to": 1, "volts": [1, "x"]}, "keepout": {"with": "Arm", "min": [0], "max": [1, 2]}},
          "Lift": {"min": 0, "max": 2}}}""");
  }

  @Test
  void aSystemSaysWhichSavedTablesItLoaded() {
    // Decision 456: the page shows the robot is using a table, not only that the file has one.
    SlothTuneConfig c = config();
    // tools/slothtune/tests/test_tables_loaded_456.py reads these same strings against the same file.
    assertEquals("hold|shape|5||30.00",
        TunableSystem.tablesLoaded(c.systemGravity.get("Arm"), c.systemKeepouts.get("Arm")));
    assertEquals("hold|measured|3|Lift|42.00;limits|Lift|100.00",
        TunableSystem.tablesLoaded(c.systemGravity.get("Wrist"), c.systemKeepouts.get("Wrist")));
    assertEquals("limits|Arm|100.00",
        TunableSystem.tablesLoaded(c.systemGravity.get("Elbow"), c.systemKeepouts.get("Elbow")));
    assertEquals("", TunableSystem.tablesLoaded(null, null), "none loaded: empty, which is not the same as not said");
  }

  @Test
  void theHoldingVoltsAreStraightLinesBetweenPointsAndHeldAtTheEnds() {
    SlothTuneConfig c = config();
    HoldTable arm = c.systemGravity.get("Arm");
    assertNotNull(arm);
    assertEquals("shape", arm.source);
    assertEquals(5, arm.points());
    double[][] one = {{-1, 0}, {0, 0}, {0.5, 0.5}, {2.5, 6.5}, {4, 16}, {9, 16}};
    for (double[] p : one) {
      assertEquals(p[1], arm.volts(p[0], Double.NaN), EPS, "at " + p[0]);
    }
    HoldTable wrist = c.systemGravity.get("Wrist");
    assertEquals("Lift", wrist.with);
    assertEquals("measured", wrist.source);
    double[][] two = {{1, 0, 2}, {1, 1, 12}, {0.5, 0.25, 3.5}, {3, 2, 14}, {1, -4, 2}};
    for (double[] p : two) {
      assertEquals(p[2], wrist.volts(p[0], p[1]), EPS, "at " + p[0] + " with the lift at " + p[1]);
    }
    assertEquals(2, wrist.volts(1, Double.NaN), EPS, "the other one's place not known: its lowest row");
    assertTrue(Double.isNaN(arm.volts(Double.NaN, 0)));
  }

  @Test
  void theLimitsAreWhatBothNeighborsAllowAndNothingWhereEitherAllowsNothing() {
    SlothTuneConfig c = config();
    LimitTable wrist = c.systemKeepouts.get("Wrist");
    assertNotNull(wrist);
    double[][] some = {{0, 0, 50}, {0.5, 10, 40}, {1, 10, 40}, {-5, 0, 50}};
    for (double[] p : some) {
      assertEquals(p[1], wrist.low(p[0]), EPS, "low with the lift at " + p[0]);
      assertEquals(p[2], wrist.high(p[0]), EPS, "high with the lift at " + p[0]);
    }
    for (double other : new double[] {1.5, 2, 9}) {
      assertTrue(Double.isNaN(wrist.low(other)) && Double.isNaN(wrist.high(other)), "nothing with the lift at " + other);
    }
    // Two neighbors that share no reading: nothing between them.
    LimitTable elbow = c.systemKeepouts.get("Elbow");
    assertEquals(0, elbow.low(0), EPS);
    assertEquals(50, elbow.high(1), EPS);
    assertTrue(Double.isNaN(elbow.low(0.5)));
    assertTrue(Double.isNaN(wrist.low(Double.NaN)));
  }

  @Test
  void aTableThatDoesNotReadIsLeftOutAndSaid() {
    SlothTuneConfig c = config();
    assertFalse(c.systemGravity.containsKey("Bad"));
    assertFalse(c.systemKeepouts.containsKey("Bad"));
    assertFalse(c.systemGravity.containsKey("Lift"));
    assertTrue(c.warnings.stream().anyMatch(w -> w.contains("systems.Bad.gravity")), c.warnings.toString());
    assertTrue(c.warnings.stream().anyMatch(w -> w.contains("systems.Bad.keepout")), c.warnings.toString());
    assertNull(HoldTable.parse(null));
    assertNull(LimitTable.parse("x"));
  }

  /** A lift and a wrist on it, as the code would register them, with the tables above. */
  private static TunableSystem[] pair(double[] lift, double[] wrist) {
    SlothTuneConfig c = config();
    TunableSystem l = new TunableSystem("Lift", TunableSystem.Kind.ELEVATOR).position(() -> lift[0]);
    TunableSystem w = new TunableSystem("Wrist", TunableSystem.Kind.PIVOT).position(() -> wrist[0]);
    l.setLimits(0, 2, "slothtune.json");
    w.setLimits(-20, 60, "slothtune.json");
    w.gravity = c.systemGravity.get("Wrist");
    w.keepout = c.systemKeepouts.get("Wrist");
    w.others = n -> "Lift".equals(n) ? l : null;
    return new TunableSystem[] {l, w};
  }

  @Test
  void theCodeAsksForItsHoldingVolts() {
    double[] lift = {0.25};
    double[] wrist = {0.5};
    TunableSystem w = pair(lift, wrist)[1];
    assertTrue(w.hasGravityTable());
    assertEquals(3.5, w.gravityVolts(0.5), EPS, "the lift's place is read from its own registration");
    assertEquals(12, w.gravityVolts(1, 1), EPS, "or given, for a goal being planned");
    lift[0] = Double.NaN;
    assertEquals(1, w.gravityVolts(0.5), EPS, "the lift won't say: its lowest row");
    assertEquals(0, w.gravityVolts(Double.NaN), EPS, "never a NaN into a motor");
    TunableSystem bare = new TunableSystem("Arm", TunableSystem.Kind.PIVOT);
    assertFalse(bare.hasGravityTable());
    assertEquals(0, bare.gravityVolts(1), EPS, "none saved: the code keeps its own gain");
  }

  @Test
  void theCodeAsksWhatTheKeepOutsAllowAndNothingIsMovedForIt() {
    double[] lift = {0.5};
    double[] wrist = {20};
    TunableSystem w = pair(lift, wrist)[1];
    assertTrue(w.hasKeepout());
    assertEquals(10, w.allowedMin(0.5), EPS);
    assertEquals(40, w.allowedMax(0.5), EPS);
    assertEquals(0, w.allowedMin(0), EPS, "never below what the table allows");
    assertEquals(50, w.allowedMax(0), EPS);
    assertTrue(w.allowed(20, 0.5));
    assertFalse(w.allowed(45, 0.5));
    assertFalse(w.allowed(20, 1.5), "nothing is allowed with the lift there");
    assertEquals(40, w.clampAllowed(45, 0.5, 20), EPS);
    assertEquals(25, w.clampAllowed(25, 0.5, 20), EPS);
    assertEquals(20, w.clampAllowed(45, 1.5, 20), EPS, "nothing allowed: the fallback (stay put)");
    assertEquals(40, w.clampAllowed(45), EPS, "with the lift where it is now");
    assertTrue(w.allowed(20));
    lift[0] = Double.NaN;
    assertTrue(w.allowed(999), "the lift won't say: no opinion");
    assertEquals(999, w.clampAllowed(999), EPS);
    TunableSystem bare = new TunableSystem("Arm", TunableSystem.Kind.PIVOT);
    assertTrue(bare.allowed(5, 5));
    assertEquals(7, bare.clampAllowed(7, 1, 0), EPS);
  }

  @Test
  void aTestWillNotStartInsideAKeepOutAndItsWindowIsWhatIsAllowed() {
    double[] lift = {0.5};
    double[] wrist = {20};
    TunableSystem w = pair(lift, wrist)[1];
    assertNull(w.notReady());
    assertEquals(10, w.lowNow(), EPS);
    assertEquals(40, w.highNow(), EPS);
    assertEquals(0, w.outsideAllowed(), EPS);
    wrist[0] = 50;
    assertEquals(10, w.outsideAllowed(), EPS);
    String why = w.notReady();
    assertNotNull(why);
    assertTrue(why.contains("keep-out") && why.contains("Lift"), why);
    lift[0] = 1.6;
    assertEquals(Double.POSITIVE_INFINITY, w.outsideAllowed());
    assertTrue(w.notReady().contains("nowhere"), w.notReady());
    // The lift isn't in the code, or won't say where it is: its saved limits alone.
    lift[0] = Double.NaN;
    assertNull(w.notReady());
    assertEquals(-20, w.lowNow(), EPS);
    assertEquals(60, w.highNow(), EPS);
    assertEquals(0, w.outsideAllowed(), EPS);
  }

  @Test
  void registeringSaysWhichTablesItLoaded() {
    List<String> said = new ArrayList<>();
    TunableSystem w = pair(new double[] {0}, new double[] {0})[1];
    w.report = said::add;
    w.sayTables();
    assertEquals(List.of("Wrist: holding volts from slothtune.json (measured on the robot, 3 points, by Lift's position)",
        "Wrist: limits by Lift's position from slothtune.json (the keep-out zones)"), said);
  }
}
