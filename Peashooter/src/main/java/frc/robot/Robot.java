package frc.robot;

import edu.wpi.first.math.MathUtil;
import edu.wpi.first.math.geometry.Rotation2d;
import edu.wpi.first.math.kinematics.ChassisSpeeds;
import edu.wpi.first.units.measure.Angle;

import com.pathplanner.lib.auto.AutoBuilder;
import com.pathplanner.lib.auto.NamedCommands;
import com.pathplanner.lib.commands.FollowPathCommand;
import com.reduxrobotics.canand.CanandEventLoop;
import com.reduxrobotics.sensors.canandgyro.Canandgyro;

import edu.wpi.first.wpilibj2.command.Command;
import org.littletonrobotics.junction.LoggedRobot;
import frc.lib.slothtune.AkLogging;
import edu.wpi.first.wpilibj.smartdashboard.SmartDashboard;
import edu.wpi.first.wpilibj2.command.CommandScheduler;
import edu.wpi.first.wpilibj2.command.button.CommandXboxController;
import frc.robot.Subsystems.Feeder;
import frc.robot.Subsystems.Intake;
import frc.robot.Subsystems.Shooter;
import swervelib.SwerveDrive;
import swervelib.encoders.SwerveAbsoluteEncoder;
import edu.wpi.first.wpilibj.GenericHID.RumbleType;
import edu.wpi.first.wpilibj2.command.Commands;
import frc.lib.slothtune.SlothTune;

public class Robot extends LoggedRobot {

  Canandgyro m_gyro = new Canandgyro(40);
  Drive drive = new Drive();
  Feeder feeder = new Feeder();
  Intake intake = new Intake();
  Shooter shooter = new Shooter();
  // Sloth Tune (our copy only): swerve tuning and troubleshooting; see docs/SWERVE_TUNING_GUIDE.md.
  SlothTune tune = SlothTune.install(drive.getSwerveDrive(), drive, "Peashooter");
  CommandXboxController controller = new CommandXboxController(0);
  //CommandGenericHID controller = new CommandGenericHID(0);

  private Command autonomousCommand; 
  public Robot() {
    // Our copy: AdvantageKit first (LoggedRobot), as before the team's 11-21 code: every session is
    // logged to the USB stick, and Sloth Tune's PDH readings and PDH map step work.
    AkLogging.start("Peashooter");
    // Sloth Tune (our copy only): heat, stall and failure protection for every mechanism motor (the
    // swerve motors are already watched), and the mechanisms the Systems tab tunes.
    feeder.watchMotors(tune::watchMotor);
    intake.watchMotors(tune::watchMotor);
    shooter.watchMotors(tune::watchMotor);
    shooter.tuneWith(tune);
    intake.tuneWith(tune);
    // Back button: hold off heat shutoffs for 20 s in a match (stalls still cut out). A short buzz
    // says it took; a long one says a motor is still off and Robot Health names it.
    controller.back().onTrue(Commands.runOnce(() -> tune.overrideMotorShutoffs(20))
        .andThen(Commands.either(
            Commands.startEnd(() -> controller.setRumble(RumbleType.kBothRumble, 1.0),
                () -> controller.setRumble(RumbleType.kBothRumble, 0)).withTimeout(1.0),
            Commands.startEnd(() -> controller.setRumble(RumbleType.kBothRumble, 0.6),
                () -> controller.setRumble(RumbleType.kBothRumble, 0)).withTimeout(0.3),
            () -> !tune.motorsStillOff().isEmpty())));
    CanandEventLoop.getInstance();
    m_gyro.startCalibration();
    NamedCommands.registerCommand("Shoot Hub", shooter.shootA());
    NamedCommands.registerCommand("Shoot Corner", shooter.shootCorner());
    NamedCommands.registerCommand("Shoot Tower", shooter.shootB());
    NamedCommands.registerCommand("Intake Balls", intake.spinIntakeCommand());
    NamedCommands.registerCommand("Reverse Intake", intake.reverseIntakeCommand());
    NamedCommands.registerCommand("Move Intake Up", intake.retractIntakeCommand());
    NamedCommands.registerCommand("Move Intake Down", intake.deployIntakeCommand());
    NamedCommands.registerCommand("Load Feeder", feeder.load(true));
    NamedCommands.registerCommand("Unload Feeder", feeder.load(false));

    drive.setupPathPlanner();
    // Our copy: the auto is built here, at boot, not when auto starts. The first path command after a
    // boot has to load every PathPlanner class, and building the auto reads its files: done in
    // autonomousInit, that held up the first auto after every boot (the second always worked). The
    // warmup follows a made-up path in the background while disabled so that loading is done before
    // the match; it never drives the robot (PathPlanner's docs: pathplanner.dev).
    autonomousCommand = AutoBuilder.buildAuto("W auto");
    CommandScheduler.getInstance().schedule(FollowPathCommand.warmupCommand());

    // Our copy (decisions 131, 132): every stick axis negated. An Xbox stick reads -1 pushed forward
    // and -1 pushed left, the field's +x is away from the blue driver and +y to their left, and a
    // positive turn is counterclockwise: so forward drives away, left goes left, right turns right.
    drive.setDefaultCommand(drive.drive(
        () -> MathUtil.applyDeadband(-controller.getLeftY(), 0.1),
        () -> MathUtil.applyDeadband(-controller.getLeftX(), 0.1),
        () -> MathUtil.applyDeadband(-controller.getRightX(), 0.1)
      )
    );

    

    controller.rightBumper().whileTrue(feeder.load(true));
    controller.leftBumper().whileTrue(feeder.load(false));
    controller.y().onTrue(drive.resetPosition());
    controller.rightTrigger().whileTrue(intake.spinIntakeCommand());
    controller.leftTrigger().whileTrue(intake.reverseIntakeCommand());
    controller.povUp().whileTrue(intake.retractIntakeCommand());
    controller.povDown().whileTrue(intake.deployIntakeCommand());
    controller.b().whileTrue(shooter.shootB());
    controller.a().whileTrue(shooter.shootA());
    controller.x().whileTrue(shooter.shootX());

    // Drive tests: click these on the dashboard while enabled. Distance/speeds/PIDs are under "Tuning/".
  }

  @Override
  public void robotPeriodic() {
    CommandScheduler.getInstance().run();
    tune.periodic();
  }

  @Override
  public void autonomousInit() {
    autoRan = true;   // the auto's own starting pose sets the heading
    if (autonomousCommand != null) { CommandScheduler.getInstance().schedule(autonomousCommand); }
  }

  @Override
  public void autonomousPeriodic() {}

  @Override
  public void teleopInit() {
    // Our copy: no auto since boot, so nothing set the heading for red (see Drive.faceAwayOnRedOnce).
    if (!autoRan) {
      drive.faceAwayOnRedOnce();
    }
  }

  private boolean autoRan = false;

  @Override
  public void teleopPeriodic() {
    double heading = m_gyro.getYaw();
  
    double degrees = heading * 360.0;
    SmartDashboard.putNumber("Robot Heading", degrees);
  }

  @Override
  public void disabledInit() {}

  @Override
  public void disabledPeriodic() {}

  @Override
  public void testInit() {}

  @Override
  public void testPeriodic() {}

  @Override
  public void simulationInit() {}

  @Override
  public void simulationPeriodic() {}
}
