package frc.lib.slothtune;

import static org.wpilib.units.Units.Amps;
import static org.wpilib.units.Units.Celsius;
import static org.wpilib.units.Units.Degrees;
import static org.wpilib.units.Units.Meters;
import static org.wpilib.units.Units.MetersPerSecond;
import static org.wpilib.units.Units.MetersPerSecondPerSecond;
import static org.wpilib.units.Units.RadiansPerSecond;
import static org.wpilib.units.Units.Rotations;
import static org.wpilib.units.Units.Seconds;
import static org.wpilib.units.Units.Volts;

import com.reduxrobotics.canand.CanandFirmwareVersion;
import com.reduxrobotics.canandgyro.Canandgyro;
import com.reduxrobotics.canandgyro.CanandgyroFaults;
import com.reduxrobotics.canandgyro.CanandgyroSettings;
import com.revrobotics.PersistMode;
import com.revrobotics.REVLibError;
import com.revrobotics.ResetMode;
import com.revrobotics.config.EncoderPreset;
import com.revrobotics.spark.ClosedLoopSlot;
import com.revrobotics.spark.SparkAbsoluteEncoder;
import com.revrobotics.spark.SparkBase;
import com.revrobotics.spark.SparkFlex;
import com.revrobotics.spark.SparkMax;
import com.revrobotics.spark.config.SparkBaseConfig;
import com.revrobotics.spark.config.SparkBaseConfig.IdleMode;
import com.revrobotics.spark.config.SparkFlexConfig;
import com.revrobotics.spark.config.SparkMaxConfig;
import com.studica.frc.Navx;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.function.BiConsumer;
import java.util.function.Consumer;
import org.wpilib.math.controller.PIDController;
import org.wpilib.math.controller.SimpleMotorFeedforward;
import org.wpilib.math.geometry.Pose2d;
import org.wpilib.math.geometry.Rotation2d;
import org.wpilib.math.geometry.Rotation3d;
import org.wpilib.math.geometry.Translation2d;
import org.wpilib.math.kinematics.ChassisVelocities;
import org.wpilib.math.kinematics.SwerveModuleVelocity;
import org.wpilib.math.linalg.VecBuilder;
import org.wpilib.framework.RobotBase;
import org.wpilib.system.RobotController;
import yams.core.gearing.MechanismGearing;
import yams.core.mechanisms.swerve.SwerveDrive;
import yams.core.mechanisms.swerve.SwerveModule;
import yams.core.motorcontrollers.SmartMotorController;
import yams.core.motorcontrollers.SmartMotorControllerConfig;

/**
 * {@link DrivetrainIO} for YAGSL 2027 on REV hardware (decision 553): the 2026 one, for a YAGSL that was
 * written again on YAMS.
 *
 * <p>THE GAINS KEEP THEIR 2026 UNITS, on the laptop and in every saved run: duty cycle per degree for steering,
 * per m/s for drive, with kI and kD per 1 ms loop. YAGSL 2027's files and objects hold volts per rotation (and
 * per second) instead, and a 2027 SPARK counts its own sensor's rotations and RPM, with no conversion factor to
 * make degrees of them. {@link Gains} is the one place that turns one into another.
 *
 * <p>A change goes to the SPARK in a small configuration of its own, never saved, as on 2026. YAMS's own setters
 * save to the SPARK's flash whenever the robot is disabled, so they aren't used; but YAMS sends its whole
 * configuration again on its own (its first velocity setpoint does), so its copy gets every change too.
 */
public final class YagslDrivetrainIO implements DrivetrainIO {
  private final SwerveDrive drive;
  private final SwerveModule[] modules;
  private final double[] steerCommandDeg;
  private final double[] driveCommandMps;
  private final double[][] feedforward;
  private final double[][] steerPid;
  private final double[][] drivePid;
  private final double[] ramps;
  private final boolean sim;

  public YagslDrivetrainIO(SwerveDrive drive) {
    this.drive = drive;
    this.modules = drive.getModules();
    this.sim = RobotBase.isSimulation();
    int n = modules.length;
    steerCommandDeg = new double[n];
    driveCommandMps = new double[n];
    feedforward = new double[n][];
    steerPid = new double[n][];
    drivePid = new double[n][];
    for (int m = 0; m < n; m++) {
      steerCommandDeg[m] = Double.NaN;
      driveCommandMps[m] = Double.NaN;
      SmartMotorController d = driveOf(m);
      SmartMotorController s = steerOf(m);
      drivePid[m] = driveGains(d).ours(pid(d));
      steerPid[m] = steerGains(s).ours(pid(s));
      double wheelM = wheelM(d);
      SimpleMotorFeedforward ff = d.getConfig().getSimpleFeedforward(d.getClosedLoopControllerSlot()).orElse(null);
      feedforward[m] = ff == null ? new double[3]
          : new double[] {ff.getKs(), ff.getKv() / wheelM, ff.getKa() / wheelM};
    }
    ramps = new double[] {rampS(steerOf(0)), rampS(driveOf(0))};
  }

  private SmartMotorController driveOf(int m) {
    return modules[m].getDriveMotorController();
  }

  private SmartMotorController steerOf(int m) {
    return modules[m].getAzimuthMotorController();
  }

  private static double rampS(SmartMotorController c) {
    return c.getConfig().getClosedLoopRampRate().map(t -> t.in(Seconds)).orElse(0.0);
  }

  // ------------------------------------------------------------------ units

  /**
   * One motor's gains in three units. Ours: duty per unit (a degree, or a m/s), per 1 ms loop. YAMS's: volts per
   * module rotation (or wheel rotation per second), per second. The SPARK's: duty per rotation (or RPM) of the
   * sensor its loop runs on, per 1 ms loop.
   *
   * @param perRotation our units in one of YAMS's: 360 degrees, or the wheel's circumference in meters
   * @param sensor what the SPARK counts in one of YAMS's: sensor rotations, or RPM
   * @param volts what a duty cycle of 1 means
   */
  record Gains(double perRotation, double sensor, double volts) {
    private static final double LOOP_S = 0.001;

    double[] ours(double[] yams) {
      double k = volts * perRotation;
      return new double[] {yams[0] / k, yams[1] * LOOP_S / k, yams[2] / LOOP_S / k, 0};
    }

    double[] yams(double kP, double kI, double kD) {
      double k = volts * perRotation;
      return new double[] {kP * k, kI * k / LOOP_S, kD * k * LOOP_S};
    }

    double[] spark(double kP, double kI, double kD) {
      double k = perRotation / sensor;
      return new double[] {kP * k, kI * k, kD * k};
    }

    /** A zone or an error in our unit, as the SPARK counts it. */
    double sparkUnits(double ours) {
      return ours / perRotation * sensor;
    }
  }

  private static double[] pid(SmartMotorController c) {
    PIDController p = c.getConfig().getPID(c.getClosedLoopControllerSlot()).orElse(null);
    return p == null ? new double[3] : new double[] {p.getP(), p.getI(), p.getD()};
  }

  /** How far the sensor the SPARK's loop runs on turns for one turn of the module or wheel. */
  private static double sensorTurns(SmartMotorController c) {
    SmartMotorControllerConfig<?> cfg = c.getConfig();
    MechanismGearing g = onAbsolute(c) ? cfg.getExternalEncoderGearing().orElse(MechanismGearing.kOne) : cfg.getGearing();
    return g.getMechanismToRotorRatio();
  }

  private static boolean onAbsolute(SmartMotorController c) {
    return c.getConfig().getUseExternalFeedback() && c.getConfig().getExternalEncoder().isPresent();
  }

  private static double wheelM(SmartMotorController c) {
    return c.getConfig().convertFromMechanism(Rotations.of(1)).in(Meters);
  }

  private static double dutyVolts(SmartMotorController c) {
    return c.getConfig().getVoltageCompensation().map(v -> v.in(Volts)).orElse(12.0);
  }

  private static Gains steerGains(SmartMotorController c) {
    return new Gains(360, sensorTurns(c), dutyVolts(c));
  }

  private static Gains driveGains(SmartMotorController c) {
    return new Gains(wheelM(c), sensorTurns(c) * 60, dutyVolts(c));
  }

  // ------------------------------------------------------------------ identity

  @Override
  public int moduleCount() {
    return modules.length;
  }

  @Override
  public String moduleName(int m) {
    return modules[m].getName();
  }

  @Override
  public double[] moduleLocationM(int m) {
    Translation2d t = modules[m].getConfig().getLocation().orElseThrow();
    return new double[] {t.getX(), t.getY()};
  }

  @Override
  public double maxModuleSpeedMps() {
    return drive.getConfig().getMaximumModuleLinearVelocity().map(v -> v.in(MetersPerSecond)).orElseGet(() ->
        driveOf(0).getConfig().convertFromMechanism(RadiansPerSecond.of(
            driveOf(0).getDCMotor().freeSpeed / driveGearRatio())).in(MetersPerSecond));
  }

  @Override
  public double driveCurrentLimitA() {
    return driveOf(0).getConfig().getStatorStallCurrentLimit().orElse(0);
  }

  @Override
  public double driveGearRatio() {
    return driveOf(0).getConfig().getGearing().getMechanismToRotorRatio();
  }

  @Override
  public double steerGearRatio() {
    return steerOf(0).getConfig().getGearing().getMechanismToRotorRatio();
  }

  @Override
  public String steerFeedback() {
    return onAbsolute(steerOf(0)) ? "absolute" : "motor";
  }

  // ------------------------------------------------------------------ per-module reads

  private static double wrap360(double deg) {
    return ((deg % 360) + 360) % 360;
  }

  @Override
  public double steerDeg(int m) {
    return wrap360((sim ? steerOf(m).getMechanismPosition() : modules[m].getConfig().getAbsoluteEncoderAngle()).in(Degrees));
  }

  @Override
  public double steerRawDeg(int m) {
    return sim ? steerDeg(m) : wrap360(modules[m].getRawAbsoluteEncoderAngle().in(Degrees));
  }

  @Override
  public double steerMotorDeg(int m) {
    return steerOf(m).getRelativeMechanismPosition().in(Degrees);
  }

  @Override
  public boolean seedSteer(int m) {
    if (sim || onAbsolute(steerOf(m)) || modules[m].getAbsoluteEncoder().isEmpty()) {
      return false;
    }
    modules[m].seedAzimuthEncoder();
    return true;
  }

  @Override
  public boolean setDrivePosition(int m, double metres) {
    if (sim) {
      return false;
    }
    driveOf(m).setEncoderPosition(Meters.of(metres));
    return true;
  }

  @Override
  public double steerSetpointDeg(int m) {
    return Double.isFinite(steerCommandDeg[m]) ? steerCommandDeg[m] : drive.getDesiredModuleStates()[m].angle.getDegrees();
  }

  @Override
  public double driveMps(int m) {
    return driveOf(m).getMeasurementVelocity().in(MetersPerSecond);
  }

  @Override
  public double drivePositionM(int m) {
    return driveOf(m).getMeasurementPosition().in(Meters);
  }

  @Override
  public double driveSetpointMps(int m) {
    return Double.isFinite(driveCommandMps[m]) ? driveCommandMps[m] : drive.getDesiredModuleStates()[m].velocity;
  }

  private static SparkBase spark(SmartMotorController motor) {
    return motor.getMotorController() instanceof SparkBase s ? s : null;
  }

  @Override
  public double driveVolts(int m) {
    return driveOf(m).getVoltage().in(Volts);
  }

  @Override
  public double steerVolts(int m) {
    return steerOf(m).getVoltage().in(Volts);
  }

  @Override
  public double driveAmps(int m) {
    return driveOf(m).getStatorCurrent().in(Amps);
  }

  @Override
  public double steerAmps(int m) {
    return steerOf(m).getStatorCurrent().in(Amps);
  }

  @Override
  public double driveTempC(int m) {
    return driveOf(m).getTemperature().in(Celsius);
  }

  @Override
  public double steerTempC(int m) {
    return steerOf(m).getTemperature().in(Celsius);
  }

  @Override
  public String faults(int m) {
    List<String> out = new ArrayList<>();
    describe("drive", spark(driveOf(m)), out);
    describe("steer", spark(steerOf(m)), out);
    return String.join(", ", out);
  }

  /** As on 2026: a silent controller's faults and warnings are only the last ones heard, so they aren't said. */
  private void describe(String which, SparkBase s, List<String> out) {
    if (s == null) {
      return;
    }
    boolean heard = sim || s.getPeriodicStatus1().isValid();
    if (heard && s.hasActiveFault().get()) {
      SparkBase.Faults f = s.getFaults().get();
      if (f.can) out.add(which + " CAN fault");
      if (f.sensor) out.add(which + " sensor fault");
      if (f.motorType) out.add(which + " motor type fault");
      if (f.temperature) out.add(which + " over temperature");
      if (f.gateDriver) out.add(which + " gate driver fault");
      if (f.escEeprom) out.add(which + " EEPROM fault");
      if (f.firmware) out.add(which + " firmware fault");
      if (f.other) out.add(which + " fault");
    }
    if (heard && s.hasActiveWarning().get()) {
      SparkBase.Warnings w = s.getWarnings().get();
      if (w.brownout) out.add(which + " brownout");
      if (w.overcurrent) out.add(which + " overcurrent");
      if (w.stall) out.add(which + " stall");
      if (w.sensor) out.add(which + " sensor warning");
      if (w.hasReset) out.add(which + " controller reset");
      if (w.escEeprom || w.extEeprom) out.add(which + " EEPROM warning");
    }
    if (s.getLastError() != REVLibError.kOk) {
      out.add(which + " " + s.getLastError());
    }
  }

  /** The absolute encoder on a steering SPARK's own data port, or null. */
  private SparkAbsoluteEncoder dataPort(int m) {
    return steerOf(m).getConfig().getExternalEncoder().orElse(null) instanceof SparkAbsoluteEncoder e ? e : null;
  }

  @Override
  public boolean absoluteReadIssue(int m) {
    SparkAbsoluteEncoder e = sim ? null : dataPort(m);
    return e != null && !e.getPosition().isValid();
  }

  private ThroughBore.Detector[] absDetectors;

  @Override
  public void checkSteerAbsEncoders(boolean disabled, double nowS) {
    if (sim) {
      return;
    }
    if (absDetectors == null) {
      absDetectors = new ThroughBore.Detector[modules.length];
      for (int m = 0; m < modules.length; m++) {
        if (spark(steerOf(m)) instanceof SparkMax max && dataPort(m) != null) {
          absDetectors[m] = new ThroughBore.Detector(throughBorePort(max));
        }
      }
    }
    for (ThroughBore.Detector d : absDetectors) {
      if (d != null) {
        d.step(disabled, nowS);
      }
    }
  }

  @Override
  public String steerAbsEncoder(int m) {
    ThroughBore.Detector d = absDetectors == null ? null : absDetectors[m];
    return d == null ? "" : d.note();
  }

  private static ThroughBore.Port throughBorePort(SparkMax max) {
    return new ThroughBore.Port() {
      @Override
      public double periodUs() {
        var s6 = max.getPeriodicStatus6();
        return s6.isValid() ? s6.get().dutyCyclePeriod() : Double.NaN;
      }

      @Override
      public boolean noSignal() {
        var s6 = max.getPeriodicStatus6();
        return s6.isValid() && s6.get().dutyCycleNoSignal();
      }

      private boolean send(SparkMaxConfig cfg, boolean on) {
        cfg.signals.dutyCyclePeriodAlwaysOn(on);
        boolean ok = max.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters)
            == REVLibError.kOk;
        if (ok) {
          SparkChannel.noteFrameAlwaysOn(max, 6, on);
        }
        return ok;
      }

      @Override
      public boolean sendPeriod(boolean on) {
        return send(new SparkMaxConfig(), on);
      }

      @Override
      public boolean apply(ThroughBore.Version v) {
        SparkMaxConfig cfg = new SparkMaxConfig();
        cfg.absoluteEncoder.apply(v == ThroughBore.Version.V2
            ? EncoderPreset.kREV_ThroughBoreEncoderV2
            : EncoderPreset.kREV_ThroughBoreEncoder);
        return send(cfg, false);
      }
    };
  }

  // ------------------------------------------------------------------ chassis reads

  @Override
  public double headingDeg() {
    return Math.toDegrees(drive.getGyroRotation3d().getZ());
  }

  @Override
  public double[] gyroTiltDeg() {
    if (sim) {
      return new double[] {0, 0};
    }
    Rotation3d r = drive.getGyroRotation3d();
    return new double[] {Math.toDegrees(r.getX()), Math.toDegrees(r.getY())};
  }

  private Object gyro() {
    return drive.getGyro().orElse(null);
  }

  @Override
  public Optional<double[]> accelMps2() {
    if (!sim && gyro() instanceof Canandgyro c) {
      return Optional.of(new double[] {
          c.getAccelerationX() * 9.81, c.getAccelerationY() * 9.81, c.getAccelerationZ() * 9.81});
    }
    if (!sim && gyro() instanceof Navx n) {
      return n.getLinearAcceleration().map(a -> new double[] {a.x().in(MetersPerSecondPerSecond),
          a.y().in(MetersPerSecondPerSecond), a.z().in(MetersPerSecondPerSecond)});
    }
    return Optional.empty();
  }

  @Override
  public GyroStatus gyroStatus() {
    if (sim) {
      return new GyroStatus("simulated", true, false, "");
    }
    Object imu = gyro();
    if (imu instanceof Canandgyro c) {
      CanandgyroFaults f = c.getActiveFaults();
      return new GyroStatus("Canandgyro", c.isConnected(), c.isCalibrating() || f.calibrating(),
          String.join(", ", faultWords(f, false)));
    }
    if (imu instanceof Navx navx) {
      return new GyroStatus("navX", navx.isConnected(), navx.isConnected() && navx.getRotation3d().isEmpty(), "");
    }
    return new GyroStatus(imu == null ? "unknown" : imu.getClass().getSimpleName(), true, false, "");
  }

  @Override
  public boolean gyroStarting() {
    if (sim) {
      return false;
    }
    Object imu = gyro();
    if (imu instanceof Canandgyro c) {
      return !c.isCalibrating() && c.getActiveFaults().calibrating();
    }
    return imu instanceof Navx navx && navx.isConnected() && navx.getRotation3d().isEmpty();
  }

  private static List<String> faultWords(CanandgyroFaults f, boolean sticky) {
    List<String> out = new ArrayList<>();
    if (sticky && f.powerCycle()) out.add("restarted");
    if (f.canIDConflict()) out.add("CAN ID conflict");
    if (f.canGeneralError()) out.add("CAN error");
    if (f.hardwareFault()) out.add("hardware fault");
    if (f.outOfTemperatureRange()) out.add("out of temperature range");
    if (f.angularVelocitySaturation()) out.add("rotation rate saturated");
    if (f.accelerationSaturation()) out.add("acceleration saturated");
    return out;
  }

  private Canandgyro canandgyro() {
    return !sim && gyro() instanceof Canandgyro c ? c : null;
  }

  @Override
  public ApplyResult gyroCalibrate() {
    Canandgyro c = canandgyro();
    if (c == null) {
      return DrivetrainIO.super.gyroCalibrate();
    }
    c.startCalibration();
    return ApplyResult.ok("Calibrating: keep the robot completely still for about 7 seconds. Its light is"
        + " solid yellow until it finishes.");
  }

  @Override
  public ApplyResult gyroIdentify(boolean on) {
    Canandgyro c = canandgyro();
    if (c == null) {
      return DrivetrainIO.super.gyroIdentify(on);
    }
    c.setPartyMode(on ? 1 : 0);
    return ApplyResult.ok(on ? "Its light is blinking: look for it on the robot." : "Stopped blinking.");
  }

  @Override
  public ApplyResult gyroClearStickyFaults() {
    Canandgyro c = canandgyro();
    if (c == null) {
      return DrivetrainIO.super.gyroClearStickyFaults();
    }
    c.clearStickyFaults();
    return ApplyResult.ok("Its sticky faults are cleared.");
  }

  @Override
  public String[] gyroDetails() {
    Canandgyro c = canandgyro();
    if (c == null) {
      return new String[0];
    }
    List<String> out = new ArrayList<>();
    out.add(String.format(Locale.ROOT, "temperature=%.1f", c.getTemperature()));
    CanandFirmwareVersion fw = c.getFirmwareVersion();
    if (fw != null) {
      out.add("firmware=" + fw.year() + "." + fw.minor() + "." + fw.patch());
    }
    out.add("sticky=" + String.join(", ", faultWords(c.getStickyFaults(), true)));
    return out.toArray(new String[0]);
  }

  @Override
  public ApplyResult applyGyroFramePeriods(double yawS, double angularPositionS, double angularVelocityS,
      double accelerationS, double statusS) {
    Canandgyro c = canandgyro();
    if (c == null) {
      return ApplyResult.ok("");
    }
    CanandgyroSettings s = new CanandgyroSettings();
    if (yawS > 0) s.setYawFramePeriod(yawS);
    if (angularPositionS > 0) s.setAngularPositionFramePeriod(angularPositionS);
    if (angularVelocityS > 0) s.setAngularVelocityFramePeriod(angularVelocityS);
    if (accelerationS > 0) s.setAccelerationFramePeriod(accelerationS);
    if (statusS > 0) s.setStatusFramePeriod(statusS);
    s.setEphemeral(true);
    String what = String.format(Locale.ROOT, "yaw %s, angular position %s, angular velocity %s, acceleration %s, status %s",
        ms(yawS), ms(angularPositionS), ms(angularVelocityS), ms(accelerationS), ms(statusS));
    return c.setSettings(s, 0.5)
        ? ApplyResult.ok("Canandgyro reports every " + what + ", until it powers off.")
        : ApplyResult.failed("The Canandgyro didn't take all of its report rates (" + what
            + "). Check it is on the CAN bus.");
  }

  private static String ms(double s) {
    return s > 0 ? Math.round(s * 1000) + " ms" : "as it was";
  }

  @Override
  public double[] pose() {
    Pose2d p = drive.getPose();
    return new double[] {p.getX(), p.getY(), p.getRotation().getDegrees()};
  }

  @Override
  public void shiftPose(double dxM, double dyM) {
    Pose2d p = drive.getPose();
    drive.resetOdometry(new Pose2d(p.getX() + dxM, p.getY() + dyM, p.getRotation()));
  }

  @Override
  public void addVisionMeasurement(double xM, double yM, double headingDeg, double timestampS,
      double sdXyM, double sdHeadingRad) {
    drive.addVisionMeasurement(new Pose2d(xM, yM, Rotation2d.fromDegrees(headingDeg)), timestampS,
        VecBuilder.fill(sdXyM, sdXyM, sdHeadingRad));
  }

  @Override
  public double busVolts() {
    return RobotController.getBatteryVoltage();
  }

  @Override
  public double compensationVolts() {
    return driveOf(0).getConfig().getVoltageCompensation().map(v -> v.in(Volts)).orElse(Double.NaN);
  }

  // ------------------------------------------------------------------ actuation

  @Override
  public void setSteerDeg(int m, double degrees) {
    double wrapped = wrap360(degrees);
    steerCommandDeg[m] = wrapped;
    steerOf(m).setPosition(Degrees.of(wrapped > 180 ? wrapped - 360 : wrapped));
  }

  @Override
  public void setDriveVolts(int m, double volts) {
    driveCommandMps[m] = Double.NaN;
    driveOf(m).setVoltage(Volts.of(volts));
  }

  @Override
  public void setModuleState(int m, double speedMps, double angleDeg) {
    steerCommandDeg[m] = Double.NaN;
    driveCommandMps[m] = speedMps;
    drive.getDesiredModuleStates()[m] = modules[m].setSwerveModuleState(
        new SwerveModuleVelocity(speedMps, Rotation2d.fromDegrees(angleDeg)), false);
  }

  @Override
  public void driveRobotRelative(double vx, double vy, double omega) {
    clearCommands();
    drive.setRobotRelativeChassisSpeeds(new ChassisVelocities(vx, vy, omega));
  }

  private void clearCommands() {
    for (int m = 0; m < modules.length; m++) {
      steerCommandDeg[m] = Double.NaN;
      driveCommandMps[m] = Double.NaN;
    }
  }

  @Override
  public void stop() {
    clearCommands();
    for (int m = 0; m < modules.length; m++) {
      driveOf(m).setVoltage(Volts.of(0));
      steerOf(m).setPosition(steerOf(m).getMechanismPosition());
    }
  }

  // ------------------------------------------------------------------ live configuration

  /**
   * The same small change to every SPARK of one kind, or one pod's ({@code only}, else -1): sent by itself and
   * never saved, and put in the configuration YAMS sends again later.
   */
  private ApplyResult configure(int only, boolean drives, boolean steers, BiConsumer<SmartMotorController, SparkBaseConfig> edit) {
    List<String> failures = new ArrayList<>();
    for (int m = 0; m < modules.length; m++) {
      if (only >= 0 && m != only) {
        continue;
      }
      List<SmartMotorController> targets = new ArrayList<>();
      if (drives) targets.add(driveOf(m));
      if (steers) targets.add(steerOf(m));
      for (SmartMotorController motor : targets) {
        SparkBase s = spark(motor);
        if (s == null) {
          failures.add(moduleName(m) + " is not a SPARK");
          continue;
        }
        if (motor.getMotorControllerConfig() instanceof SparkBaseConfig whole) {
          edit.accept(motor, whole);
        }
        SparkBaseConfig cfg = s instanceof SparkFlex ? new SparkFlexConfig() : new SparkMaxConfig();
        edit.accept(motor, cfg);
        REVLibError err = s.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters);
        if (err != REVLibError.kOk) {
          failures.add(moduleName(m) + " CAN " + s.getDeviceId() + ": " + err);
        }
      }
    }
    return failures.isEmpty() ? ApplyResult.ok("") : ApplyResult.failed(String.join("; ", failures));
  }

  private ApplyResult configureAll(boolean drives, boolean steers, Consumer<SparkBaseConfig> edit) {
    return configure(-1, drives, steers, (motor, c) -> edit.accept(c));
  }

  private static ApplyResult label(ApplyResult r, String what) {
    return r.ok()
        ? ApplyResult.ok(what + (r.message().isEmpty() ? "" : " (" + r.message() + ")"))
        : ApplyResult.failed(what + " failed: " + r.message());
  }

  @Override
  public ApplyResult setCoast(boolean coast) {
    ApplyResult d = configureAll(true, false, c -> c.idleMode(coast ? IdleMode.kCoast : IdleMode.kBrake));
    ApplyResult s = configureAll(false, true, c -> c.idleMode(IdleMode.kCoast));
    return d.ok() && s.ok()
        ? ApplyResult.ok(coast ? "all motors coasting" : "drive motors back in brake")
        : ApplyResult.failed(d.message() + " " + s.message());
  }

  private static ClosedLoopSlot slot(SmartMotorController c) {
    return ClosedLoopSlot.values()[c.getClosedLoopControllerSlot().ordinal()];
  }

  private ApplyResult applyPid(int only, boolean steer, double kP, double kI, double kD, double iZone) {
    for (int m = 0; m < modules.length; m++) {
      if (only < 0 || m == only) {
        SmartMotorController c = steer ? steerOf(m) : driveOf(m);
        double[] y = (steer ? steerGains(c) : driveGains(c)).yams(kP, kI, kD);
        c.getConfig().getPID(c.getClosedLoopControllerSlot()).ifPresent(p -> p.setPID(y[0], y[1], y[2]));
        (steer ? steerPid : drivePid)[m] = new double[] {kP, kI, kD, iZone};
        double[] k = (steer ? steerGains(c) : driveGains(c)).spark(kP, kI, kD);
        SparkChannel.note(spark(c), "kP", k[0], "kI", k[1], "kD", k[2]);
      }
    }
    return configure(only, !steer, steer, (c, cfg) -> {
      Gains g = steer ? steerGains(c) : driveGains(c);
      double[] k = g.spark(kP, kI, kD);
      cfg.closedLoop.pid(k[0], k[1], k[2], slot(c)).iZone(g.sparkUnits(iZone), slot(c));
    });
  }

  @Override
  public ApplyResult applySteerPid(double kP, double kI, double kD, double iZone) {
    return label(applyPid(-1, true, kP, kI, kD, iZone), String.format("steer PID %.5g/%.3g/%.4g", kP, kI, kD));
  }

  @Override
  public ApplyResult applyDrivePid(double kP, double kI, double kD, double iZone) {
    return label(applyPid(-1, false, kP, kI, kD, iZone), String.format("drive PID %.5g/%.3g/%.4g", kP, kI, kD));
  }

  @Override
  public ApplyResult applySteerPid(int m, double kP, double kI, double kD, double iZone) {
    return label(applyPid(m, true, kP, kI, kD, iZone),
        String.format("%s steer PID %.5g/%.3g/%.4g", moduleName(m), kP, kI, kD));
  }

  @Override
  public ApplyResult applyDrivePid(int m, double kP, double kI, double kD, double iZone) {
    return label(applyPid(m, false, kP, kI, kD, iZone),
        String.format("%s drive PID %.5g/%.3g/%.4g", moduleName(m), kP, kI, kD));
  }

  /** On 2027 the SPARK works out the feedforward itself, in volts per RPM of its sensor. */
  @Override
  public ApplyResult applyDriveFeedforward(int m, double kS, double kV, double kA) {
    SmartMotorController c = driveOf(m);
    double wheelM = wheelM(c);
    c.getConfig().getSimpleFeedforward(c.getClosedLoopControllerSlot()).ifPresent(ff -> {
      ff.setKs(kS);
      ff.setKv(kV * wheelM);
      ff.setKa(kA * wheelM);
    });
    feedforward[m] = new double[] {kS, kV, kA};
    double perRpm = wheelM / (sensorTurns(c) * 60);
    return label(configure(m, true, false, (motor, cfg) ->
        cfg.closedLoop.feedForward.kS(kS, slot(c)).kV(kV * perRpm, slot(c)).kA(kA * perRpm, slot(c))),
        String.format("%s feedforward kS %.3f kV %.3f kA %.3f", moduleName(m), kS, kV, kA));
  }

  @Override
  public ApplyResult applyRampRates(double steerSeconds, double driveSeconds) {
    ApplyResult s = configureAll(false, true,
        c -> c.closedLoopRampRate(steerSeconds).openLoopRampRate(steerSeconds));
    ApplyResult d = configureAll(true, false,
        c -> c.closedLoopRampRate(driveSeconds).openLoopRampRate(driveSeconds));
    for (int m = 0; m < modules.length; m++) {
      SparkChannel.note(spark(steerOf(m)), "rampS", steerSeconds, "openRampS", steerSeconds);
      SparkChannel.note(spark(driveOf(m)), "rampS", driveSeconds, "openRampS", driveSeconds);
    }
    ramps[0] = steerSeconds;
    ramps[1] = driveSeconds;
    return s.ok() && d.ok()
        ? ApplyResult.ok(String.format("ramp steer %.2f s, drive %.2f s", steerSeconds, driveSeconds))
        : ApplyResult.failed("ramp rates failed: " + s.message() + " " + d.message());
  }

  @Override
  public ApplyResult applyDriveVelocityFilter(int periodMs, int depth) {
    if (!(spark(driveOf(0)) instanceof SparkFlex)) {
      return ApplyResult.ok("drive velocity filter: a SPARK MAX's is its own on 2027, with nothing to set");
    }
    return label(configureAll(true, false, c -> {
      if (c instanceof SparkFlexConfig f) {
        f.encoder.quadratureMeasurementPeriod(periodMs).quadratureAverageDepth(depth);
      }
    }), String.format("drive velocity filter %d ms x %d", periodMs, depth));
  }

  @Override
  public ApplyResult applyFastTelemetry(boolean fast) {
    int pos = fast ? 5 : 20;
    int out = fast ? 5 : 10;
    ApplyResult s = configureAll(false, true, c -> c.signals
        .absoluteEncoderPositionPeriodMs(pos)
        .primaryEncoderPositionPeriodMs(pos)
        .appliedOutputPeriodMs(out));
    ApplyResult d = configureAll(true, false, c -> c.signals
        .primaryEncoderVelocityPeriodMs(pos)
        .appliedOutputPeriodMs(out));
    for (int m = 0; m < modules.length; m++) {
      if (!sim && s.ok()) {
        SparkChannel.noteFrames(spark(steerOf(m)), 5, pos, 2, pos, 0, out);
      }
      if (!sim && d.ok()) {
        SparkChannel.noteFrames(spark(driveOf(m)), 2, pos, 0, out);
      }
    }
    return s.ok() && d.ok()
        ? ApplyResult.ok(fast ? "fast status frames" : "normal status frames")
        : ApplyResult.failed(s.message() + " " + d.message());
  }

  @Override
  public ApplyResult applyEncoderAutoSync(boolean enabled, double deadbandDeg) {
    return ApplyResult.ok(!enabled ? "steering encoder auto-sync off"
        : onAbsolute(steerOf(0)) ? "steering encoder auto-sync: nothing to do, steering is on the absolute encoder"
        : "steering encoder auto-sync: YAGSL 2027 has none; it sets the motor encoders once, at startup");
  }

  @Override
  public ApplyResult applyAngularVelocityCompensation(boolean teleop, boolean auto, double coefficient) {
    boolean on = (teleop || auto) && coefficient != 0;
    if (on || skewSet) {
      drive.getConfig().withGyroAngularVelocityScaleFactor(on ? coefficient : 0);
      skewSet = true;
    }
    return ApplyResult.ok(String.format("angular velocity compensation %.3f%s", on ? coefficient : 0,
        on && teleop != auto ? " (YAGSL 2027 has one setting: teleop and auto both use it)" : ""));
  }

  /** YAGSL 2027 warns about a gyro rate it hasn't got as soon as this is set, even to 0. */
  private boolean skewSet;

  // ------------------------------------------------------------------ heading

  /**
   * The robot's top turn speed: 2026's heading PID gives a fraction of it, 2027's a turn rate. The gains here stay
   * the 2026 kind.
   */
  private double topOmega() {
    double[] at = moduleLocationM(0);
    return drive.getConfig().getMaximumChassisAngularVelocity().map(w -> w.in(RadiansPerSecond))
        .orElse(maxModuleSpeedMps() / Math.max(0.05, Math.hypot(at[0], at[1])));
  }

  private PIDController headingController() {
    return drive.getConfig().getRotationPID().orElse(null);
  }

  @Override
  public double[] headingPid() {
    PIDController c = headingController();
    double w = topOmega();
    return c == null ? null : new double[] {c.getP() / w, c.getI() / w, c.getD() / w};
  }

  @Override
  public ApplyResult applyHeadingPid(double kP, double kI, double kD) {
    PIDController c = headingController();
    if (c == null) {
      return ApplyResult.failed("YAGSL has no rotation PID: give its config withRotationController(...) in the robot code.");
    }
    double w = topOmega();
    c.setPID(kP * w, kI * w, kD * w);
    c.reset();
    return ApplyResult.ok(String.format("heading PID %.3f / %.3f / %.3f", kP, kI, kD));
  }

  @Override
  public ApplyResult applyHeadingCorrection(boolean on, double deadband) {
    return on
        ? ApplyResult.failed("YAGSL 2027 has no heading correction; its rotation PID turns only to a pose or a heading it is given.")
        : ApplyResult.ok("heading correction off");
  }

  @Override
  public double headingHoldRadPerS(double targetDeg) {
    PIDController c = headingController();
    double w = topOmega();
    return c == null ? Double.NaN : Math.max(-w, Math.min(w,
        c.calculate(drive.getRotation().getRadians(), Math.toRadians(targetDeg))));
  }

  @Override
  public double odometryHeadingDeg() {
    return drive.getRotation().getDegrees();
  }

  @Override
  public ApplyResult applyChassisDiscretization(boolean teleop, boolean auto, double dtSeconds) {
    boolean on = teleop || auto;
    drive.getConfig().withDiscretizationTime(Seconds.of(on ? dtSeconds : 1e-6));
    return ApplyResult.ok(String.format("chassis discretization %s, dt %.3f%s", on ? "on" : "off", dtSeconds,
        teleop != auto ? " (YAGSL 2027 has one setting: teleop and auto both use it)" : ""));
  }

  @Override
  public ApplyResult setDriveCurrentLimit(int amps) {
    return label(configureAll(true, false, c -> c.smartCurrentLimit(amps)), "drive current limit " + amps + " A");
  }

  /** YAGSL 2027 does this itself, as it starts, for an encoder on the steering SPARK's data port. */
  @Override
  public ApplyResult useAbsoluteSteerFeedback() {
    List<String> not = new ArrayList<>();
    for (int m = 0; m < modules.length; m++) {
      if (!onAbsolute(steerOf(m))) {
        not.add(moduleName(m));
      }
    }
    return not.isEmpty()
        ? ApplyResult.ok("steering on the absolute encoder; YAGSL 2027 set every pod up that way")
        : ApplyResult.failed("steering on the motor encoder at " + String.join(", ", not) + ": YAGSL 2027 steers on the"
            + " absolute encoder only when it is plugged into the steering SPARK's data port.");
  }

  // ------------------------------------------------------------------ applied values

  @Override
  public double[] steerPid() {
    return steerPid(0);
  }

  @Override
  public double[] drivePid() {
    return drivePid(0);
  }

  @Override
  public double[] steerPid(int m) {
    return steerPid[m].clone();
  }

  @Override
  public double[] drivePid(int m) {
    return drivePid[m].clone();
  }

  @Override
  public double[] rampRates() {
    return ramps.clone();
  }

  @Override
  public double[] driveFeedforward(int m) {
    return feedforward[m].clone();
  }

  // ------------------------------------------------------------------ motor protection

  @Override
  public MotorGuard.MotorChannel driveMotorChannel(int m) {
    SparkBase s = spark(driveOf(m));
    return s == null ? null : new SparkChannel(s, sim);
  }

  @Override
  public MotorGuard.MotorChannel steerMotorChannel(int m) {
    SparkBase s = spark(steerOf(m));
    return s == null ? null : new SparkChannel(s, sim);
  }

  @Override
  public MotorKind driveMotorKind() {
    return kindOf(driveOf(0));
  }

  @Override
  public MotorKind steerMotorKind() {
    return kindOf(steerOf(0));
  }

  private static MotorKind kindOf(SmartMotorController motor) {
    if (motor.getMotorController() instanceof SparkFlex) {
      return MotorKind.VORTEX;
    }
    double rpm = motor.getDCMotor().freeSpeed * 60 / (2 * Math.PI);
    return rpm > 9000 ? MotorKind.NEO_550 : rpm > 6200 ? MotorKind.VORTEX : MotorKind.NEO_UNKNOWN;
  }
}
