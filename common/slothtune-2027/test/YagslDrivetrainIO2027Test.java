package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.abort;
import static org.wpilib.units.Units.Inches;
import static org.wpilib.units.Units.Meters;
import static org.wpilib.units.Units.MetersPerSecond;
import static org.wpilib.units.Units.Rotations;

import com.revrobotics.spark.SparkLowLevel.MotorType;
import com.revrobotics.spark.SparkMax;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.wpilib.hardware.bus.CANPort;
import org.wpilib.hardware.hal.HAL;
import org.wpilib.math.controller.SimpleMotorFeedforward;
import org.wpilib.math.geometry.Rotation3d;
import org.wpilib.math.system.DCMotor;
import yams.commands2.config.SmartMotorControllerConfig;
import yams.commands2.config.SwerveDriveConfig;
import yams.commands2.swerve.SwerveDrive;
import yams.core.mechanisms.config.SwerveModuleConfig;
import yams.core.mechanisms.swerve.SwerveModule;
import yams.core.motorcontrollers.SmartMotorController;
import yams.core.motorcontrollers.enums.ControlMode;
import yams.core.motorcontrollers.local.SparkWrapper;
import yams.core.telemetry.enums.TelemetryVerbosity;

/**
 * Decision 553: a gain keeps its meaning. On 2026 a steering kP is duty per degree, a drive kP duty per m/s, and
 * the SPARK counted in those itself. A 2027 SPARK counts its motor's rotations and RPM, and YAGSL's files hold volts
 * per rotation; each check here is worked out from the motor, not from the adapter's own formula.
 */
class YagslDrivetrainIO2027Test {
  private static final double STEER_RATIO = 12.8;
  private static final double DRIVE_RATIO = 6.75;
  private static final double WHEEL_M = Math.PI * 4 * 0.0254;
  private static final List<SparkMax> sparks = new ArrayList<>();
  private static SwerveDrive drive;
  private static YagslDrivetrainIO io;
  private static double[][] started;

  private static SparkMax spark(int id) {
    SparkMax s = new SparkMax(CANPort.CAN_S0, id, MotorType.kBrushless);
    sparks.add(s);
    return s;
  }

  /** One robot for every test: YAMS can't be built twice in a program. */
  @BeforeAll
  static void robot() {
    assertTrue(HAL.initialize());
    try {
      build();
    } catch (LinkageError e) {
      abort("this YAGSL wasn't built for this WPILib: " + e);
    }
    started = new double[][] {io.steerPid(), io.drivePid(), io.driveFeedforward(2)};
  }

  private static void build() {
    SwerveModule[] pods = new SwerveModule[4];
    for (int m = 0; m < 4; m++) {
      SmartMotorController d = new SparkWrapper(spark(21 + 2 * m), DCMotor.getNeo(1), new SmartMotorControllerConfig()
          .withControlMode(ControlMode.CLOSED_LOOP).withWheelDiameter(Inches.of(4)).withGearing(DRIVE_RATIO)
          .withClosedLoopController(2.4, 0, 0).withFeedforward(new SimpleMotorFeedforward(0.1, 0.8, 0.05))
          .withTelemetry("drive" + m, TelemetryVerbosity.LOW));
      SmartMotorController s = new SparkWrapper(spark(22 + 2 * m), DCMotor.getNeo(1), new SmartMotorControllerConfig()
          .withControlMode(ControlMode.CLOSED_LOOP).withGearing(STEER_RATIO)
          .withClosedLoopController(43.2, 0, 0).withContinuousWrapping(Rotations.of(-0.5), Rotations.of(0.5))
          .withTelemetry("azimuth" + m, TelemetryVerbosity.LOW));
      pods[m] = new SwerveModule(new SwerveModuleConfig(d, s).withTelemetry("pod" + m, TelemetryVerbosity.LOW)
          .withLocation(Meters.of(m < 2 ? 0.3 : -0.3), Meters.of(m % 2 == 0 ? 0.3 : -0.3)));
    }
    drive = new SwerveDrive(new SwerveDriveConfig().withModules(pods).withGyro(() -> new Rotation3d())
        .withMaximumModuleSpeed(MetersPerSecond.of(4.5)).withTelemetry("Swerve", TelemetryVerbosity.LOW));
    io = new YagslDrivetrainIO(drive);
  }

  @AfterAll
  static void close() {
    for (SwerveModule m : drive == null ? new SwerveModule[0] : drive.getModules()) {
      m.getDriveMotorController().close();
      m.getAzimuthMotorController().close();
    }
    sparks.forEach(SparkMax::close);
  }

  /** What the SPARK puts out for an error of {@code motorUnits} rotations or RPM. */
  private static double duty(SparkMax s, double motorUnits) {
    return s.configAccessor.closedLoop.getP() * motorUnits;
  }

  @Test
  void itReadsTheRobotAsItIs() {
    assertEquals(4, io.moduleCount());
    assertEquals("pod1", io.moduleName(1));
    assertArrayEquals(new double[] {0.3, -0.3}, io.moduleLocationM(1), 1e-9);
    assertEquals(DRIVE_RATIO, io.driveGearRatio(), 1e-9);
    assertEquals(STEER_RATIO, io.steerGearRatio(), 1e-9);
    assertEquals(4.5, io.maxModuleSpeedMps(), 1e-9);
    assertEquals("motor", io.steerFeedback());
    assertEquals(MotorKind.NEO_UNKNOWN, io.driveMotorKind());
    // 43.2 V per pod rotation is 0.01 of 12 V per degree.
    assertEquals(0.01, started[0][0], 1e-9);
    // 2.4 V per wheel rotation per second is 0.2 of 12 V; one rotation per second is the wheel's circumference.
    assertEquals(0.2 / WHEEL_M, started[1][0], 1e-9);
    assertArrayEquals(new double[] {0.1, 0.8 / WHEEL_M, 0.05 / WHEEL_M}, started[2], 1e-9);
  }

  @Test
  void aSteeringGainMeansTheSameDutyPerDegree() {
    assertTrue(io.applySteerPid(0.02, 1e-5, 0.5, 0).ok());
    SparkMax s = sparks.get(1);
    assertEquals(0.02 * 10, duty(s, STEER_RATIO * 10 / 360), 1e-6, "10 degrees off");
    assertArrayEquals(new double[] {0.02, 1e-5, 0.5, 0}, io.steerPid(), 1e-12);
    double kI = s.configAccessor.closedLoop.getI();
    double kD = s.configAccessor.closedLoop.getD();
    // YAMS sends its own whole configuration again when it changes modes: the gain has to survive that.
    drive.getModules()[0].getAzimuthMotorController().setKp(43.2 * 2);
    assertEquals(0.02 * 10, duty(s, STEER_RATIO * 10 / 360), 1e-6, "YAMS works out the same number");
    assertEquals(kI, s.configAccessor.closedLoop.getI(), kI * 1e-6);
    assertEquals(kD, s.configAccessor.closedLoop.getD(), Math.abs(kD) * 1e-6);
  }

  @Test
  void aDriveGainMeansTheSameDutyPerMeterPerSecond() {
    double rpm = 1 / WHEEL_M * DRIVE_RATIO * 60;   // the motor's RPM at 1 m/s
    io.setModuleState(0, 0, 0);                    // YAMS's first velocity setpoint: it changes to velocity gains
    assertTrue(io.applyDrivePid(0.3, 0, 0, 0).ok());
    assertTrue(io.applyDriveFeedforward(0, 0.2, 2.5, 0.1).ok());
    SparkMax d = sparks.get(0);
    assertEquals(0.3, duty(d, rpm), 1e-5, "1 m/s off");
    assertEquals(2.5, d.configAccessor.closedLoop.feedForward.getkV() * rpm, 1e-4, "volts at 1 m/s");
    assertEquals(0.2, d.configAccessor.closedLoop.feedForward.getkS(), 1e-6);
    drive.getModules()[0].getDriveMotorController().setKs(0.2);
    assertEquals(0.3, duty(d, rpm), 1e-5, "and it stays when YAMS writes again");
    assertEquals(2.5, d.configAccessor.closedLoop.feedForward.getkV() * rpm, 1e-4);
    assertEquals(0.3, io.drivePid(0)[0], 1e-12);
  }

  @Test
  void aDriveGainSetBeforeTheFirstDriveSurvivesIt() {
    double rpm = 1 / WHEEL_M * DRIVE_RATIO * 60;
    assertTrue(io.applyDrivePid(0.3, 0, 0, 0).ok());
    io.setModuleState(3, 0.1, 0);
    assertEquals(0.3, duty(sparks.get(6), rpm), 1e-5);
  }

  @Test
  void onePodsGainsLeaveTheOthers() {
    assertTrue(io.applySteerPid(0.01, 0, 0, 0).ok());
    double before = sparks.get(3).configAccessor.closedLoop.getP();
    assertTrue(io.applySteerPid(0, 0.03, 0, 0, 0).ok());
    assertEquals(0.03, io.steerPid(0)[0], 1e-12);
    assertEquals(0.01, io.steerPid(1)[0], 1e-9);
    assertEquals(before, sparks.get(3).configAccessor.closedLoop.getP(), 1e-9);
  }

  @Test
  void rampsAreSentAndRemembered() {
    assertTrue(io.applyRampRates(0.25, 0.1).ok());
    assertArrayEquals(new double[] {0.25, 0.1}, io.rampRates(), 1e-12);
    assertEquals(0.25, sparks.get(1).configAccessor.getClosedLoopRampRate(), 1e-6);
    assertEquals(0.1, sparks.get(0).configAccessor.getClosedLoopRampRate(), 1e-6);
  }
}
