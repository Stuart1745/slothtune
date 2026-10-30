package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;

import org.junit.jupiter.api.Test;

/** The live gains show the drive speed filter in force, not 0 for "not set". */
class LiveGainsFilterTest {
  @Test
  void theRobotsOwnSettingWins() {
    assertArrayEquals(new int[] {16, 2}, LiveGains.driveFilterInForce(16, 2, MotorKind.VORTEX));
    assertArrayEquals(new int[] {16, 2}, LiveGains.driveFilterInForce(16, 2, MotorKind.NEO_V1_1));
  }

  @Test
  void unsetIsWhatStandsOnTheMotor() {
    // YAGSL's quadrature window on a Vortex's encoder; the SPARK's hall default on a NEO.
    assertArrayEquals(new int[] {10, 2}, LiveGains.driveFilterInForce(0, 0, MotorKind.VORTEX));
    assertArrayEquals(new int[] {32, 8}, LiveGains.driveFilterInForce(0, 0, MotorKind.NEO_2_0));
    assertArrayEquals(new int[] {32, 8}, LiveGains.driveFilterInForce(16, 0, MotorKind.NEO_UNKNOWN), "half set is unset");
  }
}
