  /**
   * WPILib 2027 Driver Station implementation.
   *
   * <p>2027 numbers a gamepad's buttons and axes its own way (buttons from 0, the right bumper 10, the right
   * stick axes 2 and 3). slothtune.json's deadman button and driver axes, and the laptop's controller check, are
   * in 2026's Xbox numbers, so a gamepad is turned into those here. A plain joystick keeps its own order, its
   * buttons counted from 1 as before.
   */
  final class Wpilib implements RobotSignals {
    /** 2026's Xbox axis (left x, y, left and right trigger, right x, y) to 2027's gamepad axis. */
    private static final int[] AXIS = {0, 1, 4, 5, 2, 3};
    /** 2026's Xbox button 1 to 10 (A, B, X, Y, LB, RB, Back, Start, left and right stick) to 2027's. */
    private static final int[] BUTTON = {0, 1, 2, 3, 9, 10, 4, 6, 7, 8};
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

    private static GenericHID hid(int p) {
      return DriverStation.getGenericHID(p);
    }

    private static boolean gamepad(GenericHID h) {
      return h.getGamepadType() != GenericHID.HIDType.UNKNOWN;
    }

    /** How many axes, in 2026's order. Never more than it has: asking for one prints a warning. */
    private static int axisCount(GenericHID h) {
      int n = Math.max(0, h.getAxesMaximumIndex());
      return gamepad(h) ? Math.min(n, AXIS.length) : n;
    }

    private static double axis(GenericHID h, int a) {
      int real = gamepad(h) ? AXIS[a] : a;
      return (h.getAxesAvailable() >> real & 1) != 0 ? h.getRawAxis(real) : 0;
    }

    /** Whether 2026's button {@code b} (from 1) is held; false when it has no such button. */
    private static boolean button(GenericHID h, int b) {
      if (b < 1 || gamepad(h) && b > BUTTON.length) {
        return false;
      }
      int real = gamepad(h) ? BUTTON[b - 1] : b - 1;
      return real < 64 && (h.getButtonsAvailable() >>> real & 1) != 0 && h.getRawButton(real);
    }

    @Override
    public boolean enabled() {
      return RobotState.isEnabled();
    }

    @Override
    public boolean autonomous() {
      return RobotState.isAutonomous();
    }

    @Override
    public boolean testMode() {
      return RobotState.isUtility();
    }

    @Override
    public boolean eStopped() {
      return RobotState.isEStopped();
    }

    @Override
    public boolean fmsAttached() {
      return RobotState.isFMSAttached();
    }

    @Override
    public double driverStickMax() {
      GenericHID h = hid(port);
      if (!h.isConnected()) {
        return 0;
      }
      double max = 0;
      int count = axisCount(h);
      for (int a : axes) {
        if (a >= 0 && a < count) {
          max = Math.max(max, Math.abs(axis(h, a)));
        }
      }
      return max;
    }

    /** The first bus; {@link #canStatus(int)} reads the others. */
    @Override
    public double[] canStatus() {
      return canStatus(0);
    }

    /**
     * What a SystemCore says about itself, asked once a second. It has no input current, 5 V or 6 V rail and
     * no brownout voltage to read: those stay unknown.
     */
    @Override
    public double[] rioHealth() {
      double[] out = new double[HealthLog.RIO_LENGTH];
      java.util.Arrays.fill(out, Double.NaN);
      out[HealthLog.INPUT_VOLTS] = RobotController.getBatteryVoltage();
      out[HealthLog.BROWNED_OUT] = RobotController.isBrownedOut() ? 1 : 0;
      out[HealthLog.COMMS_DISABLES] = RobotController.getCommsDisableCount();
      out[HealthLog.CPU_TEMP_C] = RobotController.getCPUTemp();
      int r = HealthLog.RAILS;
      out[r + 1] = RobotController.getCurrent3V3();
      out[r + 2] = RobotController.getFaultCount3V3();
      out[r + 3] = RobotController.getEnabled3V3() ? 1 : 0;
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
      return perBus != null ? perBus : new double[0];
    }

    @Override
    public boolean deadmanControllerConnected() {
      return hid(deadmanPort).isConnected();
    }

    @Override
    public boolean controllerDeadman() {
      GenericHID h = hid(deadmanPort);
      return deadmanButton > 0 && h.isConnected() && button(h, deadmanButton);
    }

    @Override
    public double[] stickAxes(int p) {
      GenericHID h = hid(p);
      double[] out = new double[axisCount(h)];
      for (int i = 0; i < out.length; i++) {
        out[i] = axis(h, i);
      }
      return out;
    }

    @Override
    public int stickButtons(int p) {
      GenericHID h = hid(p);
      int out = 0;
      for (int b = 1; b <= (gamepad(h) ? BUTTON.length : 32); b++) {
        if (button(h, b)) {
          out |= 1 << (b - 1);
        }
      }
      return out;
    }

    /** Degrees clockwise from up, -1 when it isn't pressed. A 2027 gamepad's D-pad is four buttons. */
    @Override
    public int stickPov(int p) {
      GenericHID h = hid(p);
      if (gamepad(h)) {
        int x = (held(h, 14) ? 1 : 0) - (held(h, 13) ? 1 : 0);
        int y = (held(h, 11) ? 1 : 0) - (held(h, 12) ? 1 : 0);
        return x == 0 && y == 0 ? -1 : (int) Math.round((Math.toDegrees(Math.atan2(x, y)) + 360) % 360);
      }
      return (h.getPOVsAvailable() & 1) == 0 ? -1
          : h.getPOV(0).getAngle().map(a -> (int) Math.round((a.getDegrees() + 360) % 360)).orElse(-1);
    }

    private static boolean held(GenericHID h, int real) {
      return (h.getButtonsAvailable() >>> real & 1) != 0 && h.getRawButton(real);
    }

    @Override
    public String stickName(int p) {
      return hid(p).getName();
    }

    @Override
    public boolean stickIsXbox(int p) {
      return gamepad(hid(p));
    }
  }
