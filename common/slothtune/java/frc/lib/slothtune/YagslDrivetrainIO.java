package frc.lib.slothtune;

import com.reduxrobotics.canand.CanandFirmwareVersion;
import com.reduxrobotics.sensors.canandgyro.Canandgyro;
import com.reduxrobotics.sensors.canandgyro.CanandgyroFaults;
import com.reduxrobotics.sensors.canandgyro.CanandgyroSettings;
import com.revrobotics.PersistMode;
import com.revrobotics.REVLibError;
import com.revrobotics.ResetMode;
import com.revrobotics.spark.SparkBase;
import com.revrobotics.spark.SparkFlex;
import com.revrobotics.spark.SparkLowLevel;
import com.revrobotics.spark.SparkMax;
import com.revrobotics.spark.config.AbsoluteEncoderConfig;
import com.revrobotics.spark.config.SparkBaseConfig;
import com.revrobotics.spark.config.SparkBaseConfig.IdleMode;
import com.revrobotics.spark.config.SparkFlexConfig;
import com.revrobotics.spark.config.SparkMaxConfig;
import com.studica.frc.AHRS;
import edu.wpi.first.math.VecBuilder;
import edu.wpi.first.math.controller.SimpleMotorFeedforward;
import edu.wpi.first.math.geometry.Pose2d;
import edu.wpi.first.math.geometry.Rotation2d;
import edu.wpi.first.math.geometry.Rotation3d;
import edu.wpi.first.math.geometry.Translation2d;
import edu.wpi.first.math.kinematics.ChassisSpeeds;
import edu.wpi.first.math.kinematics.SwerveModuleState;
import edu.wpi.first.wpilibj.RobotController;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.function.Consumer;
import swervelib.SwerveDrive;
import swervelib.SwerveModule;
import swervelib.motors.SwerveMotor;
import swervelib.parser.PIDFConfig;
import swervelib.telemetry.SwerveDriveTelemetry;

/**
 * {@link DrivetrainIO} for YAGSL 2026.4.x on REV SPARK MAX and SPARK Flex.
 *
 * <p>The only class in the library that knows YAGSL or REVLib exist. Facts it depends on, each
 * checked against the YAGSL 2026.4.1 and REVLib 2026.0.5 sources rather than assumed:
 *
 * <ul>
 *   <li>YAGSL's {@code setAnglePIDF} and {@code setDrivePIDF} only edit YAGSL's own copy of the
 *       configuration. Nothing reaches the controller until the configuration is re-sent, and YAGSL
 *       re-sends it <b>with flash persistence whenever the robot is disabled</b>. So live changes are
 *       also sent here directly, as a minimal configuration, with {@link PersistMode#kNoPersistParameters}.
 *       REVLib only sends the parameters a configuration object actually sets.
 *   <li>The {@code "f"} value in {@code pidfproperties.json} is never sent to a SPARK by YAGSL. The
 *       drive feedforward is a separate {@link SimpleMotorFeedforward} on each module, which defaults
 *       to kS = 0, kV = 12 / theoretical free speed, kA = 0. {@link #applyDriveFeedforward} replaces it.
 *   <li>YAGSL's ramp rate applies to the <b>closed</b> loop as well as open loop, so a steering ramp
 *       rate slows every steering correction.
 *   <li>YAGSL sets the {@code quadrature} velocity filter, which a NEO's built-in hall sensor does not
 *       use; on a SPARK MAX the hall sensor's filter is the separate {@code uvw} setting.
 *   <li>The steering PID runs on the absolute encoder only when the steering conversion factor is
 *       exactly 360, and even then YAGSL keeps the offset in software unless
 *       {@code useExternalFeedbackSensor()} pushes it into the SPARK. {@link #useAbsoluteSteerFeedback}
 *       does both checks.
 *   <li>In simulation YAGSL's modules are driven by maple-sim's own controllers. Gains do nothing
 *       there; module angle and voltage go through maple-sim's characterisation hooks instead.
 * </ul>
 */
public final class YagslDrivetrainIO implements DrivetrainIO {
  private final SwerveDrive drive;
  private final SwerveModule[] modules;
  private final double[] steerCommandDeg;
  private final double[] driveCommandMps;
  private final double[] driveCommandVolts;
  private final double[][] feedforward;
  private final boolean sim;

  public YagslDrivetrainIO(SwerveDrive drive) {
    this.drive = drive;
    this.modules = drive.getModules();
    this.sim = SwerveDriveTelemetry.isSimulation;
    int n = modules.length;
    steerCommandDeg = new double[n];
    driveCommandMps = new double[n];
    driveCommandVolts = new double[n];
    feedforward = new double[n][];
    for (int m = 0; m < n; m++) {
      steerCommandDeg[m] = Double.NaN;
      driveCommandMps[m] = Double.NaN;
      SimpleMotorFeedforward ff = modules[m].getDefaultFeedforward();
      feedforward[m] = new double[] {ff.getKs(), ff.getKv(), ff.getKa()};
    }
  }

  // ------------------------------------------------------------------ identity

  @Override
  public int moduleCount() {
    return modules.length;
  }

  @Override
  public String moduleName(int m) {
    return modules[m].configuration.name;
  }

  @Override
  public double[] moduleLocationM(int m) {
    Translation2d t = modules[m].configuration.moduleLocation;
    return new double[] {t.getX(), t.getY()};
  }

  @Override
  public double maxModuleSpeedMps() {
    return drive.getMaximumModuleDriveVelocity();
  }

  @Override
  public double driveCurrentLimitA() {
    return modules[0].configuration.physicalCharacteristics.driveMotorCurrentLimit;
  }

  @Override
  public double driveGearRatio() {
    return modules[0].configuration.conversionFactors.drive.gearRatio;
  }

  @Override
  public double steerGearRatio() {
    return modules[0].configuration.conversionFactors.angle.gearRatio;
  }

  @Override
  public String steerFeedback() {
    return modules[0].getAngleMotor().usingExternalFeedbackSensor() ? "absolute" : "motor";
  }

  // ------------------------------------------------------------------ reads

  @Override
  public double steerDeg(int m) {
    return modules[m].getAbsolutePosition();
  }

  @Override
  public double steerRawDeg(int m) {
    if (sim || modules[m].getAbsoluteEncoder() == null) {
      return modules[m].getAbsolutePosition();
    }
    return modules[m].getAbsoluteEncoder().getAbsolutePosition();
  }

  @Override
  public double steerMotorDeg(int m) {
    return modules[m].getRelativePosition();
  }

  @Override
  public double steerSetpointDeg(int m) {
    if (Double.isFinite(steerCommandDeg[m])) {
      return steerCommandDeg[m];
    }
    SwerveModuleState[] desired = SwerveDriveTelemetry.desiredStatesObj;
    return desired != null && desired[m] != null ? desired[m].angle.getDegrees() : Double.NaN;
  }

  @Override
  public double driveMps(int m) {
    return sim ? modules[m].getState().speedMetersPerSecond : modules[m].getDriveMotor().getVelocity();
  }

  @Override
  public double drivePositionM(int m) {
    return sim ? modules[m].getPosition().distanceMeters : modules[m].getDriveMotor().getPosition();
  }

  @Override
  public double driveSetpointMps(int m) {
    if (Double.isFinite(driveCommandMps[m])) {
      return driveCommandMps[m];
    }
    SwerveModuleState[] desired = SwerveDriveTelemetry.desiredStatesObj;
    return desired != null && desired[m] != null ? desired[m].speedMetersPerSecond : Double.NaN;
  }

  private static SparkBase spark(SwerveMotor motor) {
    return motor.getMotor() instanceof SparkBase s ? s : null;
  }

  private static double volts(SwerveMotor motor) {
    SparkBase s = spark(motor);
    return s == null ? motor.getVoltage() : s.getAppliedOutput() * s.getBusVoltage();
  }

  @Override
  public double driveVolts(int m) {
    // In simulation YAGSL drives maple-sim directly and the SPARK never sees the command, so its
    // applied output reads zero; report what was commanded instead.
    return sim ? driveCommandVolts[m] : volts(modules[m].getDriveMotor());
  }

  @Override
  public double steerVolts(int m) {
    return volts(modules[m].getAngleMotor());
  }

  @Override
  public double driveAmps(int m) {
    SparkBase s = spark(modules[m].getDriveMotor());
    return s == null ? Double.NaN : s.getOutputCurrent();
  }

  @Override
  public double steerAmps(int m) {
    SparkBase s = spark(modules[m].getAngleMotor());
    return s == null ? Double.NaN : s.getOutputCurrent();
  }

  @Override
  public double driveTempC(int m) {
    SparkBase s = spark(modules[m].getDriveMotor());
    return s == null ? Double.NaN : s.getMotorTemperature();
  }

  @Override
  public double steerTempC(int m) {
    SparkBase s = spark(modules[m].getAngleMotor());
    return s == null ? Double.NaN : s.getMotorTemperature();
  }

  @Override
  public String faults(int m) {
    List<String> out = new ArrayList<>();
    describe("drive", spark(modules[m].getDriveMotor()), out);
    describe("steer", spark(modules[m].getAngleMotor()), out);
    return String.join(", ", out);
  }

  private static void describe(String which, SparkBase s, List<String> out) {
    if (s == null) {
      return;
    }
    // Decision 492: no flag is read from a fault frame that has timed out (SparkChannel.faultFrameHeard).
    boolean heard = SwerveDriveTelemetry.isSimulation || s.getPeriodicStatus1() != null;
    if (heard && s.hasActiveFault()) {
      SparkBase.Faults f = s.getFaults();
      if (f.can) out.add(which + " CAN fault");
      if (f.sensor) out.add(which + " sensor fault");
      if (f.motorType) out.add(which + " motor type fault");
      if (f.temperature) out.add(which + " over temperature");
      if (f.gateDriver) out.add(which + " gate driver fault");
      if (f.escEeprom) out.add(which + " EEPROM fault");
      if (f.firmware) out.add(which + " firmware fault");
      if (f.other) out.add(which + " fault");
    }
    if (heard && s.hasActiveWarning()) {
      SparkBase.Warnings w = s.getWarnings();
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

  @Override
  public boolean absoluteReadIssue(int m) {
    return !sim && modules[m].getAbsoluteEncoderReadIssue();
  }

  /** Each module's Through Bore check; null where the steering SPARK MAX doesn't read its own data port. */
  private ThroughBore.Detector[] absDetectors;

  @Override
  public void checkSteerAbsEncoders(boolean disabled, double nowS) {
    if (sim) {
      return;
    }
    if (absDetectors == null) {
      absDetectors = new ThroughBore.Detector[modules.length];
      for (int m = 0; m < modules.length; m++) {
        // YAGSL's "attached" encoder: the SPARK MAX's own absolute input, the one with the period.
        if (spark(modules[m].getAngleMotor()) instanceof SparkMax max
            && modules[m].getAbsoluteEncoder() instanceof swervelib.encoders.SparkMaxEncoderSwerve) {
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

  /** A SPARK MAX's absolute input for ThroughBore: its status frame 6, and settings not saved. */
  private static ThroughBore.Port throughBorePort(SparkMax max) {
    return new ThroughBore.Port() {
      @Override
      public double periodUs() {
        SparkLowLevel.PeriodicStatus6 s6 = max.getPeriodicStatus6();
        return s6 == null ? Double.NaN : s6.dutyCyclePeriod;
      }

      @Override
      public boolean noSignal() {
        SparkLowLevel.PeriodicStatus6 s6 = max.getPeriodicStatus6();
        return s6 != null && s6.dutyCycleNoSignal;
      }

      @Override
      public boolean sendPeriod(boolean on) {
        SparkMaxConfig cfg = new SparkMaxConfig();
        cfg.signals.dutyCyclePeriodAlwaysOn(on);
        boolean ok = max.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters)
            == REVLibError.kOk;
        if (ok) {
          SparkChannel.noteFrameAlwaysOn(max, 6, on);  // decision 433: status 6 is the duty cycle frame
        }
        return ok;
      }

      @Override
      public boolean apply(ThroughBore.Version v) {
        SparkMaxConfig cfg = new SparkMaxConfig();
        cfg.absoluteEncoder.apply(v == ThroughBore.Version.V2
            ? AbsoluteEncoderConfig.Presets.REV_ThroughBoreEncoderV2
            : AbsoluteEncoderConfig.Presets.REV_ThroughBoreEncoder);
        cfg.signals.dutyCyclePeriodAlwaysOn(false);
        boolean ok = max.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters)
            == REVLibError.kOk;
        if (ok) {
          SparkChannel.noteFrameAlwaysOn(max, 6, false);
        }
        return ok;
      }
    };
  }

  @Override
  public double headingDeg() {
    return drive.getYaw().getDegrees();
  }

  @Override
  public double[] gyroTiltDeg() {
    if (sim) {
      return new double[] {0, 0};
    }
    Rotation3d r = drive.getGyro().getRawRotation3d();
    return new double[] {Math.toDegrees(r.getX()), Math.toDegrees(r.getY())};
  }

  @Override
  public Optional<double[]> accelMps2() {
    if (!sim && drive.getGyro().getIMU() instanceof Canandgyro c) {
      // YAGSL 2026.4.1 multiplies the Canandgyro's acceleration, already in g, by 9.81 / 16384,
      // so it reads about 16,384 times too small and impact detection would never fire. Read it
      // directly instead.
      return Optional.of(new double[] {
          c.getAccelerationX() * 9.81, c.getAccelerationY() * 9.81, c.getAccelerationZ() * 9.81});
    }
    return drive.getAccel().map(a -> new double[] {a.getX(), a.getY(), a.getZ()});
  }

  @Override
  public GyroStatus gyroStatus() {
    if (sim) {
      return new GyroStatus("simulated", true, false, "");
    }
    Object imu = drive.getGyro().getIMU();
    if (imu instanceof Canandgyro c) {
      CanandgyroFaults f = c.getActiveFaults();
      // isCalibrating() reports only a calibration the code started; the one at power-on shows as a
      // fault bit (ReduxLib 2026.1.2's source).
      return new GyroStatus("Canandgyro", c.isConnected(), c.isCalibrating() || f.calibrating(),
          String.join(", ", faultWords(f, false)));
    }
    if (imu instanceof AHRS navx) {
      return new GyroStatus("navX", navx.isConnected(), navx.isCalibrating(), "");
    }
    return new GyroStatus(imu == null ? "unknown" : imu.getClass().getSimpleName(), true, false, "");
  }

  @Override
  public boolean gyroStarting() {
    if (sim) {
      return false;
    }
    Object imu = drive.getGyro().getIMU();
    if (imu instanceof Canandgyro c) {
      return !c.isCalibrating() && c.getActiveFaults().calibrating();
    }
    return imu instanceof AHRS navx && navx.isConnected() && navx.isCalibrating();
  }

  /** A Canandgyro's faults in words, the same words the laptop's status lights match. */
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
    return !sim && drive.getGyro().getIMU() instanceof Canandgyro c ? c : null;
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
    // Not written to its flash: applied again at every startup, so nothing wears it out.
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
    // Not a vision measurement: one with tiny standard deviations would stay the estimator's
    // default for every later camera frame given without its own.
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
    try {
      return drive.getModules()[0].getConfiguration().physicalCharacteristics.optimalVoltage;
    } catch (RuntimeException e) {
      return Double.NaN;
    }
  }

  // ------------------------------------------------------------------ actuation

  @Override
  public void setSteerDeg(int m, double degrees) {
    double wrapped = ((degrees % 360) + 360) % 360;
    steerCommandDeg[m] = wrapped;
    if (sim) {
      return; // applied with the drive voltage below, through maple-sim
    }
    modules[m].getAngleMotor().setReference(wrapped, 0);
  }

  @Override
  public void setDriveVolts(int m, double volts) {
    driveCommandMps[m] = Double.NaN;
    driveCommandVolts[m] = volts;
    if (sim) {
      double angle = Double.isFinite(steerCommandDeg[m]) ? steerCommandDeg[m] : steerDeg(m);
      modules[m].getSimModule().runDriveMotorCharacterization(Rotation2d.fromDegrees(angle), volts);
      return;
    }
    modules[m].getDriveMotor().setVoltage(volts);
  }

  @Override
  public void setModuleState(int m, double speedMps, double angleDeg) {
    steerCommandDeg[m] = Double.NaN;
    driveCommandMps[m] = speedMps;
    modules[m].setDesiredState(new SwerveModuleState(speedMps, Rotation2d.fromDegrees(angleDeg)), false, true);
  }

  @Override
  public void driveRobotRelative(double vx, double vy, double omega) {
    clearCommands();
    drive.drive(new ChassisSpeeds(vx, vy, omega), false, new Translation2d());
  }

  private void clearCommands() {
    for (int m = 0; m < modules.length; m++) {
      steerCommandDeg[m] = Double.NaN;
      driveCommandMps[m] = Double.NaN;
      driveCommandVolts[m] = Double.NaN;
    }
  }

  @Override
  public void stop() {
    clearCommands();
    if (sim) {
      drive.drive(new ChassisSpeeds(), false, new Translation2d());
      return;
    }
    // Zero volts in brake mode, rather than a closed-loop "go to zero": if the velocity loop is the
    // thing misbehaving, asking it to stop is asking the faulty part for help.
    for (SwerveModule module : modules) {
      module.getDriveMotor().setVoltage(0);
      module.getAngleMotor().setReference(module.getAbsolutePosition(), 0);
    }
  }

  // ------------------------------------------------------------------ live configuration

  /** Sends a minimal configuration to every SPARK of one kind, never persisted. */
  private ApplyResult configureAll(boolean driveMotors, boolean steerMotors, Consumer<SparkBaseConfig> edit) {
    return configure(-1, driveMotors, steerMotors, edit);
  }

  /** As {@link #configureAll}, for one pod ({@code only} its index) or every pod ({@code only} -1). */
  private ApplyResult configure(int only, boolean driveMotors, boolean steerMotors, Consumer<SparkBaseConfig> edit) {
    if (sim) {
      return ApplyResult.ok("simulation: recorded only");
    }
    List<String> failures = new ArrayList<>();
    for (int i = 0; i < modules.length; i++) {
      if (only >= 0 && i != only) {
        continue;
      }
      SwerveModule module = modules[i];
      List<SwerveMotor> targets = new ArrayList<>();
      if (driveMotors) {
        targets.add(module.getDriveMotor());
      }
      if (steerMotors) {
        targets.add(module.getAngleMotor());
      }
      for (SwerveMotor motor : targets) {
        SparkBase s = spark(motor);
        if (s == null) {
          failures.add(module.configuration.name + " is not a SPARK");
          continue;
        }
        SparkBaseConfig cfg = s instanceof SparkFlex ? new SparkFlexConfig() : new SparkMaxConfig();
        edit.accept(cfg);
        REVLibError err = s.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters);
        if (err != REVLibError.kOk) {
          failures.add(module.configuration.name + " CAN " + s.getDeviceId() + ": " + err);
        }
      }
    }
    return failures.isEmpty() ? ApplyResult.ok("") : ApplyResult.failed(String.join("; ", failures));
  }

  private static ApplyResult label(ApplyResult r, String what) {
    return r.ok()
        ? ApplyResult.ok(what + (r.message().isEmpty() ? "" : " (" + r.message() + ")"))
        : ApplyResult.failed(what + " failed: " + r.message());
  }

  @Override
  public ApplyResult setCoast(boolean coast) {
    // Restoring puts back YAGSL's own choice: drive in brake, steering in coast.
    ApplyResult d = configureAll(true, false, c -> c.idleMode(coast ? IdleMode.kCoast : IdleMode.kBrake));
    ApplyResult s = configureAll(false, true, c -> c.idleMode(IdleMode.kCoast));
    return d.ok() && s.ok()
        ? ApplyResult.ok(coast ? "all motors coasting" : "drive motors back in brake")
        : ApplyResult.failed(d.message() + " " + s.message());
  }

  @Override
  public ApplyResult applySteerPid(double kP, double kI, double kD, double iZone) {
    for (SwerveModule module : modules) {
      module.setAnglePIDF(new PIDFConfig(kP, kI, kD, 0, iZone));
      SparkChannel.note(spark(module.getAngleMotor()), "kP", kP, "kI", kI, "kD", kD, "iZone", iZone);
    }
    return label(configureAll(false, true, c -> c.closedLoop.pid(kP, kI, kD).iZone(iZone)),
        String.format("steer PID %.5g/%.3g/%.4g", kP, kI, kD));
  }

  @Override
  public ApplyResult applyDrivePid(double kP, double kI, double kD, double iZone) {
    for (SwerveModule module : modules) {
      module.setDrivePIDF(new PIDFConfig(kP, kI, kD, 0, iZone));
      SparkChannel.note(spark(module.getDriveMotor()), "kP", kP, "kI", kI, "kD", kD, "iZone", iZone);
    }
    return label(configureAll(true, false, c -> c.closedLoop.pid(kP, kI, kD).iZone(iZone)),
        String.format("drive PID %.5g/%.3g/%.4g", kP, kI, kD));
  }

  @Override
  public ApplyResult applySteerPid(int m, double kP, double kI, double kD, double iZone) {
    modules[m].setAnglePIDF(new PIDFConfig(kP, kI, kD, 0, iZone));
    SparkChannel.note(spark(modules[m].getAngleMotor()), "kP", kP, "kI", kI, "kD", kD, "iZone", iZone);
    return label(configure(m, false, true, c -> c.closedLoop.pid(kP, kI, kD).iZone(iZone)),
        String.format("%s steer PID %.5g/%.3g/%.4g", modules[m].configuration.name, kP, kI, kD));
  }

  @Override
  public ApplyResult applyDrivePid(int m, double kP, double kI, double kD, double iZone) {
    modules[m].setDrivePIDF(new PIDFConfig(kP, kI, kD, 0, iZone));
    SparkChannel.note(spark(modules[m].getDriveMotor()), "kP", kP, "kI", kI, "kD", kD, "iZone", iZone);
    return label(configure(m, true, false, c -> c.closedLoop.pid(kP, kI, kD).iZone(iZone)),
        String.format("%s drive PID %.5g/%.3g/%.4g", modules[m].configuration.name, kP, kI, kD));
  }

  @Override
  public ApplyResult applyDriveFeedforward(int m, double kS, double kV, double kA) {
    modules[m].setFeedforward(new SimpleMotorFeedforward(kS, kV, kA));
    feedforward[m] = new double[] {kS, kV, kA};
    return ApplyResult.ok(String.format("%s feedforward kS %.3f kV %.3f kA %.3f",
        moduleName(m), kS, kV, kA));
  }

  @Override
  public ApplyResult applyRampRates(double steerSeconds, double driveSeconds) {
    ApplyResult s = configureAll(false, true,
        c -> c.closedLoopRampRate(steerSeconds).openLoopRampRate(steerSeconds));
    ApplyResult d = configureAll(true, false,
        c -> c.closedLoopRampRate(driveSeconds).openLoopRampRate(driveSeconds));
    for (SwerveModule module : modules) {
      SparkChannel.note(spark(module.getAngleMotor()), "rampS", steerSeconds, "openRampS", steerSeconds);
      SparkChannel.note(spark(module.getDriveMotor()), "rampS", driveSeconds, "openRampS", driveSeconds);
    }
    return s.ok() && d.ok()
        ? ApplyResult.ok(String.format("ramp steer %.2f s, drive %.2f s", steerSeconds, driveSeconds))
        : ApplyResult.failed("ramp rates failed: " + s.message() + " " + d.message());
  }

  @Override
  public ApplyResult applyDriveVelocityFilter(int periodMs, int depth) {
    if (sim) {
      return ApplyResult.ok("simulation: velocity filter recorded only");
    }
    List<String> failures = new ArrayList<>();
    for (SwerveModule module : modules) {
      SparkBase s = spark(module.getDriveMotor());
      if (s == null) {
        continue;
      }
      REVLibError err;
      if (s instanceof SparkMax max) {
        SparkMaxConfig cfg = new SparkMaxConfig();
        // A NEO's built-in encoder is a hall sensor: the uvw settings, not quadrature.
        cfg.encoder.uvwMeasurementPeriod(periodMs).uvwAverageDepth(depth);
        err = max.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters);
      } else {
        SparkFlexConfig cfg = new SparkFlexConfig();
        cfg.encoder.quadratureMeasurementPeriod(periodMs).quadratureAverageDepth(depth);
        err = s.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kNoPersistParameters);
      }
      if (err != REVLibError.kOk) {
        failures.add(module.configuration.name + ": " + err);
      }
    }
    return failures.isEmpty()
        ? ApplyResult.ok(String.format("drive velocity filter %d ms x %d", periodMs, depth))
        : ApplyResult.failed("velocity filter failed: " + String.join("; ", failures));
  }

  @Override
  public ApplyResult applyFastTelemetry(boolean fast) {
    // Restores YAGSL's own periods: absolute and motor position 20 ms, applied output 10 ms.
    int pos = fast ? 5 : 20;
    int out = fast ? 5 : 10;
    ApplyResult s = configureAll(false, true, c -> c.signals
        .absoluteEncoderPositionPeriodMs(pos)
        .primaryEncoderPositionPeriodMs(pos)
        .appliedOutputPeriodMs(out));
    ApplyResult d = configureAll(true, false, c -> c.signals
        .primaryEncoderVelocityPeriodMs(fast ? 5 : 20)
        .appliedOutputPeriodMs(out));
    // Decision 433: the bus-load log follows what was just set (status 5 absolute encoder, 2 the
    // motor's encoder, 0 applied output).
    for (SwerveModule module : modules) {
      if (!sim && s.ok()) {
        SparkChannel.noteFrames(spark(module.getAngleMotor()), 5, pos, 2, pos, 0, out);
      }
      if (!sim && d.ok()) {
        SparkChannel.noteFrames(spark(module.getDriveMotor()), 2, fast ? 5 : 20, 0, out);
      }
    }
    return s.ok() && d.ok()
        ? ApplyResult.ok(fast ? "fast status frames" : "normal status frames")
        : ApplyResult.failed(s.message() + " " + d.message());
  }

  @Override
  public ApplyResult applyEncoderAutoSync(boolean enabled, double deadbandDeg) {
    drive.setModuleEncoderAutoSynchronize(enabled, deadbandDeg);
    return ApplyResult.ok(enabled
        ? String.format("steering encoder auto-sync on, %.2f deg deadband", deadbandDeg)
        : "steering encoder auto-sync off");
  }

  @Override
  public ApplyResult applyAngularVelocityCompensation(boolean teleop, boolean auto, double coefficient) {
    drive.setAngularVelocityCompensation(teleop, auto, coefficient);
    return ApplyResult.ok(String.format("angular velocity compensation %.3f (teleop %s, auto %s)%s",
        coefficient, teleop, auto, sim ? " - YAGSL ignores this in simulation" : ""));
  }

  // Decision 305: YAGSL's heading PID is SwerveController.thetaController, built from
  // controllerproperties.json "heading"; headingCalculate is what drive() uses for heading correction.

  @Override
  public double[] headingPid() {
    var c = drive.swerveController.thetaController;
    return new double[] {c.getP(), c.getI(), c.getD()};
  }

  @Override
  public ApplyResult applyHeadingPid(double kP, double kI, double kD) {
    var c = drive.swerveController.thetaController;
    c.setPID(kP, kI, kD);
    c.reset();
    return ApplyResult.ok(String.format("heading PID %.3f / %.3f / %.3f", kP, kI, kD));
  }

  @Override
  public boolean headingCorrection() {
    return drive.headingCorrection;
  }

  @Override
  public ApplyResult applyHeadingCorrection(boolean on, double deadband) {
    drive.setHeadingCorrection(on, deadband);
    headingDeadband = deadband;
    return ApplyResult.ok(on ? String.format("heading correction on, %.3f deadband", deadband) : "heading correction off");
  }

  /** The deadband we last set; YAGSL keeps its own private, so a team's own value is read once. */
  private double headingDeadband = Double.NaN;

  @Override
  public double headingCorrectionDeadband() {
    if (Double.isNaN(headingDeadband)) {
      try {
        var f = SwerveDrive.class.getDeclaredField("HEADING_CORRECTION_DEADBAND");
        f.setAccessible(true);
        headingDeadband = f.getDouble(drive);
      } catch (ReflectiveOperationException | RuntimeException e) {
        headingDeadband = 0.01;
      }
    }
    return headingDeadband;
  }

  @Override
  public double headingHoldRadPerS(double targetDeg) {
    return drive.swerveController.headingCalculate(
        drive.getOdometryHeading().getRadians(), Math.toRadians(targetDeg));
  }

  @Override
  public double odometryHeadingDeg() {
    return drive.getOdometryHeading().getDegrees();
  }

  @Override
  public ApplyResult applyChassisDiscretization(boolean teleop, boolean auto, double dtSeconds) {
    drive.setChassisDiscretization(teleop, auto, dtSeconds);
    return ApplyResult.ok(String.format("chassis discretization teleop %s, auto %s, dt %.3f%s",
        teleop, auto, dtSeconds, sim ? " - YAGSL ignores this in simulation" : ""));
  }

  @Override
  public ApplyResult setDriveCurrentLimit(int amps) {
    // The same stall-only limit YAGSL sets from physicalproperties.json, so putting it back
    // restores exactly what YAGSL configured.
    return label(configureAll(true, false, c -> c.smartCurrentLimit(amps)),
        "drive current limit " + amps + " A");
  }

  /**
   * Decision 223: a steering SPARK's own word on its absolute encoder, read from the controller (not
   * YAGSL's copy): {feedback is the absolute encoder ? 1 : 0, zero offset, position factor}, or null.
   */
  private static double[] steerSpark(SwerveModule module) {
    SparkBase s = spark(module.getAngleMotor());
    com.revrobotics.spark.config.SparkBaseConfigAccessor a = s instanceof SparkMax max ? max.configAccessor
        : s instanceof SparkFlex flex ? flex.configAccessor : null;
    if (a == null) {
      return null;
    }
    try {
      return new double[] {
          a.closedLoop.getFeedbackSensor() == com.revrobotics.spark.FeedbackSensor.kAbsoluteEncoder ? 1 : 0,
          // REVLib keeps the zero offset in rotations, 0 to 1, whatever the scale (12-05: YAGSL sent 90.5).
          a.absoluteEncoder.getZeroOffset() * 360.0, a.absoluteEncoder.getPositionConversionFactor()};
    } catch (RuntimeException e) {
      return null;
    }
  }

  /** Degrees between two angles, 0 to 180. */
  private static double apart(double a, double b) {
    double d = Math.abs(((a - b) % 360 + 540) % 360 - 180);
    return d;
  }

  /**
   * Startup only (decision 223, from YAGSL 2026.4.1's bytecode): with the steering factor at 360 YAGSL
   * has already switched every pod to its attached absolute encoder while building the drive. Before
   * pushing each pod's offset into its SPARK's flash, every SPARK must itself say it closes its loop on
   * the absolute encoder, scaled 360; if any doesn't, all four go back to the motor encoder (the right
   * scale, YAGSL's offsets, re-seeded from the absolute reading) and nothing is pushed. After the push
   * each SPARK's saved offset is read back.
   */
  @Override
  public ApplyResult useAbsoluteSteerFeedback() {
    for (SwerveModule module : modules) {
      if (module.configuration.conversionFactors.angle.factor != 360) {
        return ApplyResult.failed(String.format(
            "needs \"angle\": {\"factor\": 360} in physicalproperties.json; %s has %.4f. Steering"
                + " stays on the motor encoder.",
            module.configuration.name, module.configuration.conversionFactors.angle.factor));
      }
    }
    if (sim) {
      return ApplyResult.failed("simulation: maple-sim steers the modules; nothing to switch.");
    }
    List<String> why = new ArrayList<>();
    for (SwerveModule module : modules) {
      String n = module.configuration.name;
      double[] s = steerSpark(module);
      if (module.getAbsoluteEncoder() == null) {
        why.add(n + " has no absolute encoder");
      } else if (!module.getAngleMotor().usingExternalFeedbackSensor()) {
        why.add(n + ": YAGSL did not put it on the absolute encoder (an encoder on the SPARK's data port is needed)");
      } else if (s == null) {
        why.add(n + ": its SPARK's settings couldn't be read");
      } else if (s[0] != 1) {
        why.add(n + "'s SPARK still closes its loop on the motor encoder");
      } else if (Math.abs(s[2] - 360) > 1e-6) {
        why.add(String.format("%s's absolute encoder is scaled %.4f, not 360", n, s[2]));
      }
    }
    if (!why.isEmpty()) {
      return ApplyResult.failed(String.join("; ", why) + ". " + backToMotor());
    }
    try {
      drive.useExternalFeedbackSensor();
    } catch (RuntimeException e) {
      // 12-05: YAGSL 2026.4.1 sends the offset in degrees and REVLib refuses it (0 to 1 only); thrown
      // out of startup that crashed the robot code. Back to the motor encoder instead.
      return ApplyResult.failed("a SPARK refused the switch (" + e.getMessage() + "). " + backToMotor());
    }
    List<String> saved = new ArrayList<>();
    List<String> off = new ArrayList<>();
    for (SwerveModule module : modules) {
      double[] s = steerSpark(module);
      double want = ((module.configuration.angleOffset % 360) + 360) % 360;
      if (s == null || apart(s[1], want) > 0.5) {
        off.add(String.format("%s saved %s, its file says %.1f", module.configuration.name,
            s == null ? "nothing readable" : String.format("%.1f", s[1]), want));
      } else {
        saved.add(String.format("%s %.1f", module.configuration.name, s[1]));
      }
    }
    if (!off.isEmpty()) {
      return ApplyResult.failed("the offsets didn't save: " + String.join("; ", off)
          + ". RESTART THE ROBOT CODE before driving, and set \"factor\" back to 0 in physicalproperties.json");
    }
    return ApplyResult.ok("steering on the absolute encoder; every SPARK says so, offsets saved: "
        + String.join(", ", saved));
  }

  @Override
  public boolean seedSteer(int m) {
    SwerveModule module = modules[m];
    if (sim || "absolute".equals(steerFeedback()) || module.getAbsoluteEncoder() == null) {
      return false;
    }
    module.invalidateCache();
    module.getAngleMotor().setPosition(module.getAbsolutePosition());
    return true;
  }

  @Override
  public boolean setDrivePosition(int m, double metres) {
    if (sim) {
      return false;
    }
    modules[m].getDriveMotor().setPosition(metres);
    return true;
  }

  /** Every pod back on its motor encoder, scaled by its gear ratio, re-seeded from the absolute reading. */
  private String backToMotor() {
    for (SwerveModule module : modules) {
      module.setAngleMotorConversionFactor(360.0 / module.configuration.conversionFactors.angle.gearRatio);
      module.useInternalFeedbackSensor();
      module.invalidateCache();
      module.getAngleMotor().setPosition(module.getAbsolutePosition());
    }
    return "Every pod is back on its motor encoder; set \"factor\" back to 0 in physicalproperties.json.";
  }

  /**
   * Startup, steering on the motor encoder (decision 223): YAGSL never clears the zero offset it saved in
   * a SPARK for absolute feedback, so a pod that ran absolute once would have its offset taken twice
   * (YAGSL's own, and the SPARK's) and point off by it. A saved offset that matches the pod's file is
   * that leftover: cleared (saved, the robot is disabled at startup) and the pod re-seeded. Any other
   * saved offset was set on purpose (REV Hardware Client) and is only reported.
   */
  @Override
  public ApplyResult clearLeftoverSteerOffsets() {
    if (sim || "absolute".equals(steerFeedback())) {
      return ApplyResult.ok("");
    }
    List<String> cleared = new ArrayList<>();
    List<String> kept = new ArrayList<>();
    for (SwerveModule module : modules) {
      double[] s = steerSpark(module);
      if (s == null || module.getAbsoluteEncoder() == null || Math.abs(s[1]) < 1e-6) {
        continue;
      }
      double want = ((module.configuration.angleOffset % 360) + 360) % 360;
      if (Math.abs(want) > 1e-6 && apart(s[1], want) <= 0.5) {
        SparkBase spark = spark(module.getAngleMotor());
        SparkBaseConfig cfg = spark instanceof SparkFlex ? new SparkFlexConfig() : new SparkMaxConfig();
        cfg.absoluteEncoder.zeroOffset(0);
        REVLibError err = spark.configure(cfg, ResetMode.kNoResetSafeParameters, PersistMode.kPersistParameters);
        module.invalidateCache();
        module.queueSynchronizeEncoders();
        cleared.add(String.format("%s (%.1f, %s)", module.configuration.name, s[1], err == REVLibError.kOk ? "cleared" : "NOT cleared: " + err));
      } else {
        kept.add(String.format("%s %.1f", module.configuration.name, s[1]));
      }
    }
    String out = "";
    if (!cleared.isEmpty()) {
      out = "absolute-encoder offsets left in the SPARKs from absolute steering: " + String.join(", ", cleared)
          + ". Restart the robot code before driving";
    }
    if (!kept.isEmpty()) {
      out += (out.isEmpty() ? "" : "; ") + "absolute-encoder offsets saved in the SPARKs (kept): " + String.join(", ", kept);
    }
    return out.isEmpty() ? ApplyResult.ok("") : cleared.isEmpty() ? ApplyResult.ok(out) : ApplyResult.failed(out);
  }

  // ------------------------------------------------------------------ what is applied

  @Override
  public double[] steerPid() {
    PIDFConfig p = modules[0].getAnglePIDF();
    return new double[] {p.p, p.i, p.d, p.iz};
  }

  @Override
  public double[] drivePid() {
    PIDFConfig p = modules[0].getDrivePIDF();
    return new double[] {p.p, p.i, p.d, p.iz};
  }

  @Override
  public double[] steerPid(int m) {
    PIDFConfig p = modules[m].getAnglePIDF();
    return new double[] {p.p, p.i, p.d, p.iz};
  }

  @Override
  public double[] drivePid(int m) {
    PIDFConfig p = modules[m].getDrivePIDF();
    return new double[] {p.p, p.i, p.d, p.iz};
  }

  @Override
  public double[] rampRates() {
    var pc = modules[0].configuration.physicalCharacteristics;
    return new double[] {pc.angleMotorRampRate, pc.driveMotorRampRate};
  }

  @Override
  public double[] driveFeedforward(int m) {
    return feedforward[m].clone();
  }

  // ------------------------------------------------------------------ motor protection

  @Override
  public MotorGuard.MotorChannel driveMotorChannel(int m) {
    SparkBase s = spark(modules[m].getDriveMotor());
    return s == null ? null : new SparkChannel(s, sim);
  }

  @Override
  public MotorGuard.MotorChannel steerMotorChannel(int m) {
    SparkBase s = spark(modules[m].getAngleMotor());
    return s == null ? null : new SparkChannel(s, sim);
  }

  @Override
  public MotorKind driveMotorKind() {
    return kindOf(modules[0].getDriveMotor());
  }

  @Override
  public MotorKind steerMotorKind() {
    return kindOf(modules[0].getAngleMotor());
  }

  /**
   * From the motor model YAGSL picked for the JSON {@code type} ({@code sparkmax_neo550} gives a
   * NEO 550's free speed). A NEO V1.1 and a NEO 2.0 share one model, so a NEO stays "unknown"
   * until slothtune.json's motor inventory says which.
   */
  private static MotorKind kindOf(SwerveMotor motor) {
    if (motor.getMotor() instanceof SparkFlex) {
      return MotorKind.VORTEX;
    }
    double rpm = motor.getSimMotor().freeSpeedRadPerSec * 60 / (2 * Math.PI);
    return rpm > 9000 ? MotorKind.NEO_550 : rpm > 6200 ? MotorKind.VORTEX : MotorKind.NEO_UNKNOWN;
  }
}
