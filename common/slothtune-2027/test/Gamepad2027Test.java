package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.wpilib.driverstation.GenericHID;
import org.wpilib.hardware.hal.HAL;
import org.wpilib.simulation.DriverStationSim;

/**
 * Decision 552: slothtune.json keeps its 2026 Xbox numbers (deadman button 6 is the right bumper, driver axes 0, 1
 * and 4). WPILib 2027 calls the right bumper 10 and the right stick's x axis 2. A robot must stop for the same
 * physical button and stick as before.
 */
class Gamepad2027Test {
  private static final int RIGHT_BUMPER = 10;
  private static final int LEFT_STICK_PRESS = 7;
  private final RobotSignals.Wpilib signals = new RobotSignals.Wpilib(0, new int[] {0, 1, 4}, 0, 6);

  @BeforeEach
  void plugInAGamepad() {
    assertTrue(HAL.initialize());
    DriverStationSim.resetData();
    DriverStationSim.setDsAttached(true);
    DriverStationSim.setJoystickIsGamepad(0, true);
    DriverStationSim.setJoystickGamepadType(0, GenericHID.HIDType.XBOX_ONE.value);
    DriverStationSim.setJoystickName(0, "Controller");
    DriverStationSim.setJoystickAxesMaximumIndex(0, 6);
    DriverStationSim.setJoystickAxesAvailable(0, 0x3F);
    DriverStationSim.setJoystickButtonsMaximumIndex(0, 15);
    DriverStationSim.setJoystickButtonsAvailable(0, 0x7FFF);
    DriverStationSim.notifyNewData();
  }

  @AfterEach
  void unplug() {
    DriverStationSim.resetData();
    DriverStationSim.notifyNewData();
  }

  private static void press(int button, boolean down) {
    DriverStationSim.setJoystickButton(0, button, down);
    DriverStationSim.notifyNewData();
  }

  @Test
  void theDeadmanIsStillTheRightBumper() {
    assertTrue(signals.deadmanControllerConnected());
    assertFalse(signals.controllerDeadman());
    press(RIGHT_BUMPER, true);
    assertTrue(signals.controllerDeadman(), "the right bumper");
    press(RIGHT_BUMPER, false);
    assertFalse(signals.controllerDeadman(), "let go");
    press(6, true);
    press(5, true);
    assertFalse(signals.controllerDeadman(), "2027's own 5 and 6 are Guide and Start");
  }

  @Test
  void aDriverOnEitherStickIsSeen() {
    double[] at = {0, 0, 0, 0, 0, 0};
    assertEquals(0, signals.driverStickMax(), 1e-9);
    DriverStationSim.setJoystickAxis(0, 2, -0.6);   // the right stick's x: the turn axis
    DriverStationSim.notifyNewData();
    assertEquals(0.6, signals.driverStickMax(), 0.01);
    at[4] = -0.6;
    assertArrayEquals(at, signals.stickAxes(0), 0.01, "axis 4 to the laptop, as on 2026");
    DriverStationSim.setJoystickAxis(0, 2, 0);
    DriverStationSim.setJoystickAxis(0, 4, 1);      // the left trigger is not a driving axis
    DriverStationSim.notifyNewData();
    assertEquals(0, signals.driverStickMax(), 0.01);
  }

  @Test
  void theLaptopsControllerCheckSeesTheSameNumbers() {
    press(RIGHT_BUMPER, true);
    press(LEFT_STICK_PRESS, true);
    assertEquals(1 << 5 | 1 << 8, signals.stickButtons(0), "buttons 6 and 9 of a 2026 Xbox controller");
    assertEquals(-1, signals.stickPov(0));
    press(11, true);
    press(14, true);
    assertEquals(45, signals.stickPov(0), "up and right");
    press(11, false);
    assertEquals(90, signals.stickPov(0));
    assertTrue(signals.stickIsXbox(0));
  }

  @Test
  void anUnpluggedControllerHoldsNothing() {
    unplug();
    assertFalse(signals.controllerDeadman());
    assertEquals(0, signals.driverStickMax(), 1e-9);
    assertEquals(0, signals.stickButtons(0));
  }
}
