package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

/** Decision 311a: the robot corrects its odometry for the carpet, as the robot numbers file says. */
class CarpetCorrectionTest {
  private static final String FILE = "{\"format\": 1, \"numbers\": {\"carpetCorrection\": {\"value\": "
      + "{\"on\": true, \"dirs\": {\"xPlus\": {\"scale\": 1.01, \"drift\": 0.0}, "
      + "\"xMinus\": {\"scale\": 0.99, \"drift\": 0.02}}}, \"source\": \"measured\", \"at\": \"x\"}}}";

  @Test
  void readsTheFile() {
    CarpetCorrection c = CarpetCorrection.fromNumbers(FILE);
    assertTrue(c.on());
    assertEquals(1.01, c.scales().get(0), 1e-12);
    assertEquals(0.99, c.scales().get(1), 1e-12);
    assertEquals(1.0, c.scales().get(2), 1e-12);
  }

  @Test
  void offMissingOrDamagedIsNone() {
    assertFalse(CarpetCorrection.fromNumbers("").on());
    assertFalse(CarpetCorrection.fromNumbers("{\"format\": 1, \"numbers\": {}}").on());
    assertFalse(CarpetCorrection.fromNumbers(FILE.replace("\"on\": true", "\"on\": false")).on());
    assertFalse(CarpetCorrection.fromNumbers("{not json").on());
  }

  @Test
  void eachWayItsOwnCorrection() {
    CarpetCorrection c = CarpetCorrection.fromNumbers(FILE);
    // 1 m toward red: 1% farther than the wheels said.
    assertArrayEquals(new double[] {0.01, 0.0}, c.correct(1, 0), 1e-12);
    // 1 m toward blue: 1% less far, and 2 cm to its left (left of -x is -y).
    assertArrayEquals(new double[] {0.01, -0.02}, c.correct(-1, 0), 1e-12);
    // Across: nothing measured, nothing changed.
    assertArrayEquals(new double[] {0.0, 0.0}, c.correct(0, 1), 1e-12);
  }

  @Test
  void aBadFileIsClamped() {
    CarpetCorrection c = CarpetCorrection.of(new double[][] {{1.5, 0.5}, {1, 0}, {1, 0}, {1, 0}});
    assertEquals(1 + CarpetCorrection.MAX_SCALE, c.scales().get(0), 1e-12);
    assertArrayEquals(new double[] {CarpetCorrection.MAX_SCALE, CarpetCorrection.MAX_DRIFT}, c.correct(1, 0), 1e-12);
  }

  /** Drives every wheel from {@code from} to {@code to} meters in 5 cm loops; the last shift it gave. */
  private static double[] drive(CarpetCorrection c, double from, double to, double headingDeg, double speed) {
    double[] steer = {0, 0, 0, 0};
    double[] out = null;
    int n = (int) Math.round((to - from) / 0.05);
    for (int k = 1; k <= n; k++) {
      double x = from + 0.05 * k;
      double[] s = c.update(new double[] {x, x, x, x}, steer, headingDeg, speed, true);
      out = s != null ? s : out;
    }
    return out;
  }

  @Test
  void appliedWhenSlowNotWhileFast() {
    CarpetCorrection c = CarpetCorrection.of(new double[][] {{1.02, 0}, {1, 0}, {1, 0}, {1, 0}});
    double[] steer = {0, 0, 0, 0};
    assertNull(c.update(new double[] {0, 0, 0, 0}, steer, 0, 0, true));   // the first loop only remembers
    // Driving fast toward red, heading 0: 1 m adds 2 cm, kept until the robot slows.
    assertNull(drive(c, 0, 1, 0, 3.0));
    double[] s = c.update(new double[] {1, 1, 1, 1}, steer, 0, 0.1, true);
    assertNotNull(s);
    assertArrayEquals(new double[] {0.02, 0.0}, s, 1e-9);
    // Fast for long enough: applied anyway at 10 cm.
    assertNotNull(drive(c, 1, 6.5, 0, 3.0));
    assertEquals(0.12, c.appliedM(), 0.011);
  }

  @Test
  void turnedToTheField() {
    // Facing the top (heading 90): the wheels driving "forward" go +y on the field.
    CarpetCorrection c = CarpetCorrection.of(new double[][] {{1, 0}, {1, 0}, {1.02, 0}, {1, 0}});
    c.update(new double[] {0, 0, 0, 0}, new double[] {0, 0, 0, 0}, 90, 0, true);
    drive(c, 0, 1, 90, 3.0);
    assertArrayEquals(new double[] {0.0, 0.02},
        c.update(new double[] {1, 1, 1, 1}, new double[] {0, 0, 0, 0}, 90, 0.1, true), 1e-9);
  }

  @Test
  void notDuringTestsOrDisabledNorAcrossAnEncoderReset() {
    CarpetCorrection c = CarpetCorrection.of(new double[][] {{1.02, 0}, {1, 0}, {1, 0}, {1, 0}});
    double[] steer = {0, 0, 0, 0};
    c.update(new double[] {0, 0, 0, 0}, steer, 0, 0, false);
    assertNull(c.update(new double[] {0.3, 0.3, 0.3, 0.3}, steer, 0, 0.1, false));
    assertNull(c.update(new double[] {50, 50, 50, 50}, steer, 0, 0.1, true));
    assertNull(c.update(new double[] {50, 50, 50, 50}, steer, 0, 0.1, true));
    assertEquals(0.0, c.appliedM(), 0.0);
  }
}
