package frc.lib.slothtune;

import edu.wpi.first.wpilibj.DriverStation;

/**
 * What the harness needs to know from the Driver Station.
 *
 * <p>An interface so the unit tests can play the Driver Station, and so the 2027 change —
 * {@code DriverStation} splitting into {@code MatchState} and {@code RobotState}, and Test mode
 * becoming Utility mode — is confined to {@link Wpilib}.
 */
public interface RobotSignals {
  boolean enabled();

  boolean autonomous();

  boolean testMode();

  boolean eStopped();

  boolean fmsAttached();

  /** Largest absolute deflection of the driver's override axes, 0..1. */
  double driverStickMax();

  /** Whether the driver is holding the deadman button. */
  boolean controllerDeadman();

  /**
   * Whether a controller is plugged in on the deadman's port at all. With one controller plugged in it
   * lands on port 0, where its right bumper is the robot code's own button, not the deadman.
   */
  default boolean deadmanControllerConnected() {
    return true;
  }

  /**
   * The CAN bus: {@code {utilization 0-1, busOffCount, txFullCount, receiveErrors, transmitErrors}}.
   * The error numbers are the CAN controller's live error counters, not totals: above zero means
   * errors are happening now. Bus-off and TX-full are counts since power-on. Empty if unknown.
   */
  default double[] canStatus() {
    return new double[0];
  }

  /**
   * One CAN bus, as {@link #canStatus()}: the robot controller's port, SystemCore's S0-S4 as 0-4
   * (WPILib 2027's {@code CANPort} numbers). A roboRIO has one bus, port 0. Empty if unknown.
   * Decision 274: each of a SystemCore's buses is judged on its own counters.
   */
  default double[] canStatus(int port) {
    return port == 0 ? canStatus() : new double[0];
  }

  /**
   * Decision 430: the roboRIO's own health numbers, in {@link HealthLog}'s fixed order (input
   * voltage and current, browned out, comms-disable count, CPU temperature, the 3.3 V, 5 V and 6 V
   * rails, the brownout voltage setting). A new array each call. Empty if unknown.
   */
  default double[] rioHealth() {
    return new double[0];
  }

  /**
   * Decision 434: the REV PDH's two fault words, {@code {happening now, sticky}}, packed as
   * {@link HealthLog#pdhNames} reads them. Empty with no REV PDH, or if unknown.
   */
  default long[] pdhFaults() {
    return new long[0];
  }

  /** The REV PDH's CAN id, for the CAN listener to expect it; -1 with no REV PDH, or if unknown. */
  default int pdhCanId() {
    return -1;
  }

  /** The PDH's firmware version, "1.2.3"; empty until known. Never waits for the PDH. */
  default String pdhFirmware() {
    return "";
  }

  /** A Driver Station port's axes as the robot code receives them; empty with no joystick there. */
  default double[] stickAxes(int port) {
    return new double[0];
  }

  /** A port's buttons pressed now: bit 0 is button 1. */
  default int stickButtons(int port) {
    return 0;
  }

  /** A port's first D-pad (POV) in degrees, -1 when released or missing. */
  default int stickPov(int port) {
    return -1;
  }

  /** The joystick's name as the Driver Station reports it. */
  default String stickName(int port) {
    return "";
  }

  default boolean stickIsXbox(int port) {
    return false;
  }

  /** WPILib 2026 Driver Station implementation. */
  final class Wpilib implements RobotSignals {
    private final int port;
    private final int[] axes;
    private final int deadmanPort;
    private final int deadmanButton;

    public Wpilib(int driverPort, int[] overrideAxes, int deadmanPort, int deadmanButton) {
      this.port = driverPort;
      this.axes = overrideAxes.clone();
      this.deadmanPort = deadmanPort;
      this.deadmanButton = deadmanButton;
    }

    @Override
    public boolean enabled() {
      return DriverStation.isEnabled();
    }

    @Override
    public boolean autonomous() {
      return DriverStation.isAutonomous();
    }

    @Override
    public boolean testMode() {
      return DriverStation.isTest();
    }

    @Override
    public boolean eStopped() {
      return DriverStation.isEStopped();
    }

    @Override
    public boolean fmsAttached() {
      return DriverStation.isFMSAttached();
    }

    @Override
    public double driverStickMax() {
      if (!DriverStation.isJoystickConnected(port)) {
        return 0;
      }
      double max = 0;
      int count = DriverStation.getStickAxisCount(port);
      for (int a : axes) {
        if (a >= 0 && a < count) {
          max = Math.max(max, Math.abs(DriverStation.getStickAxis(port, a)));
        }
      }
      return max;
    }

    @Override
    public double[] canStatus() {
      edu.wpi.first.hal.can.CANStatus s = edu.wpi.first.wpilibj.RobotController.getCANStatus();
      return new double[] {s.percentBusUtilization, s.busOffCount, s.txFullCount,
          s.receiveErrorCount, s.transmitErrorCount};
    }

    /** Each is one call into the HAL, none over CAN; asked once a second. */
    @Override
    public double[] rioHealth() {
      double[] out = new double[HealthLog.RIO_LENGTH];
      out[HealthLog.INPUT_VOLTS] = edu.wpi.first.wpilibj.RobotController.getInputVoltage();
      out[HealthLog.INPUT_AMPS] = edu.wpi.first.wpilibj.RobotController.getInputCurrent();
      out[HealthLog.BROWNED_OUT] = edu.wpi.first.wpilibj.RobotController.isBrownedOut() ? 1 : 0;
      out[HealthLog.COMMS_DISABLES] = edu.wpi.first.wpilibj.RobotController.getCommsDisableCount();
      out[HealthLog.CPU_TEMP_C] = edu.wpi.first.wpilibj.RobotController.getCPUTemp();
      int r = HealthLog.RAILS;
      out[r] = edu.wpi.first.wpilibj.RobotController.getVoltage3V3();
      out[r + 1] = edu.wpi.first.wpilibj.RobotController.getCurrent3V3();
      out[r + 2] = edu.wpi.first.wpilibj.RobotController.getFaultCount3V3();
      out[r + 3] = edu.wpi.first.wpilibj.RobotController.getEnabled3V3() ? 1 : 0;
      out[r + 4] = edu.wpi.first.wpilibj.RobotController.getVoltage5V();
      out[r + 5] = edu.wpi.first.wpilibj.RobotController.getCurrent5V();
      out[r + 6] = edu.wpi.first.wpilibj.RobotController.getFaultCount5V();
      out[r + 7] = edu.wpi.first.wpilibj.RobotController.getEnabled5V() ? 1 : 0;
      out[r + 8] = edu.wpi.first.wpilibj.RobotController.getVoltage6V();
      out[r + 9] = edu.wpi.first.wpilibj.RobotController.getCurrent6V();
      out[r + 10] = edu.wpi.first.wpilibj.RobotController.getFaultCount6V();
      out[r + 11] = edu.wpi.first.wpilibj.RobotController.getEnabled6V() ? 1 : 0;
      out[HealthLog.BROWNOUT_VOLTS] = edu.wpi.first.wpilibj.RobotController.getBrownoutVoltage();
      return out;
    }

    @Override
    public long[] pdhFaults() {
      return AkLogging.pdhFaultWords();
    }

    @Override
    public String pdhFirmware() {
      return AkLogging.pdhFirmware();
    }

    @Override
    public int pdhCanId() {
      return AkLogging.pdhCanId();
    }

    @Override
    public double[] canStatus(int port) {
      double[] perBus = PerBus.read(port);
      if (perBus != null) {
        return perBus;
      }
      return port == 0 ? canStatus() : new double[0];
    }

    @Override
    public boolean deadmanControllerConnected() {
      return DriverStation.isJoystickConnected(deadmanPort);
    }

    @Override
    public boolean controllerDeadman() {
      return deadmanButton > 0
          && DriverStation.isJoystickConnected(deadmanPort)
          && deadmanButton <= DriverStation.getStickButtonCount(deadmanPort)
          && DriverStation.getStickButton(deadmanPort, deadmanButton);
    }

    @Override
    public double[] stickAxes(int p) {
      // Only axes the joystick has: asking for more makes the Driver Station print a warning.
      int n = DriverStation.getStickAxisCount(p);
      double[] out = new double[Math.max(0, n)];
      for (int i = 0; i < out.length; i++) {
        out[i] = DriverStation.getStickAxis(p, i);
      }
      return out;
    }

    @Override
    public int stickButtons(int p) {
      return DriverStation.getStickButtons(p);
    }

    @Override
    public int stickPov(int p) {
      return DriverStation.getStickPOVCount(p) > 0 ? DriverStation.getStickPOV(p, 0) : -1;
    }

    @Override
    public String stickName(int p) {
      return DriverStation.getJoystickName(p);
    }

    @Override
    public boolean stickIsXbox(int p) {
      return DriverStation.getJoystickIsXbox(p);
    }
  }

  /**
   * SystemCore's buses, one by one: WPILib 2027's {@code org.wpilib.system.RobotController
   * .getCANStatus(CANPort)}, found by name so this file builds against 2026 (where it doesn't exist,
   * and the roboRIO's one bus is read directly) and keeps working, unchanged, once the code moves
   * to 2027. Names as in allwpilib's 2027 source (read 2026-12-08); see docs/MIGRATION_2027.md.
   */
  final class PerBus {
    private static final java.lang.reflect.Method GET;
    private static final Object[] PORTS;
    private static final java.lang.reflect.Field[] FIELDS;

    static {
      java.lang.reflect.Method get = null;
      Object[] ports = null;
      java.lang.reflect.Field[] fields = null;
      try {
        Class<?> rc = Class.forName("org.wpilib.system.RobotController");
        Class<?> portEnum = Class.forName("org.wpilib.hardware.bus.CANPort");
        Class<?> status = Class.forName("org.wpilib.hardware.hal.can.CANStatus");
        get = rc.getMethod("getCANStatus", portEnum);
        ports = portEnum.getEnumConstants();
        fields = new java.lang.reflect.Field[5];
        String[] names = {"percentBusUtilization", "busOffCount", "txFullCount", "receiveErrorCount",
            "transmitErrorCount"};
        for (int i = 0; i < names.length; i++) {
          fields[i] = status.getField(names[i]);
        }
      } catch (ReflectiveOperationException | LinkageError e) {
        get = null;  // WPILib 2026: no per-bus status; the roboRIO's one bus is read directly
      }
      GET = get;
      PORTS = ports;
      FIELDS = fields;
    }

    private PerBus() {}

    /** Whether this WPILib reads each bus on its own (2027 and later). */
    static boolean available() {
      return GET != null;
    }

    /** One port's counters, or null where this WPILib can't read buses one by one. */
    static double[] read(int port) {
      if (GET == null || port < 0 || port >= PORTS.length) {
        return null;
      }
      try {
        Object s = GET.invoke(null, PORTS[port]);
        double[] out = new double[FIELDS.length];
        for (int i = 0; i < FIELDS.length; i++) {
          out[i] = ((Number) FIELDS[i].get(s)).doubleValue();
        }
        return out;
      } catch (ReflectiveOperationException | RuntimeException e) {
        return new double[0];
      }
    }
  }
}
