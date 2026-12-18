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
import swervelib.SwerveDrive;
import swervelib.encoders.SwerveAbsoluteEncoder;
import edu.wpi.first.wpilibj.GenericHID.RumbleType;
import edu.wpi.first.wpilibj2.command.Commands;
import frc.lib.slothtune.SlothTune;

public class Robot extends LoggedRobot {

  Canandgyro m_gyro = new Canandgyro(40);
  Drive drive = new Drive();
  // Sloth Tune (our copy only): swerve tuning and troubleshooting; see docs/SWERVE_TUNING_GUIDE.md.
  // The team's c103462 (12-05, "cut down 1745") removed the feeder, intake and shooter: drive only.
  SlothTune tune = SlothTune.install(drive.getSwerveDrive(), drive, "Peashooter");
  CommandXboxController controller = new CommandXboxController(0);
  //CommandGenericHID controller = new CommandGenericHID(0);

  private Command autonomousCommand; 
  public Robot() {
    // Our copy: AdvantageKit first (LoggedRobot), as before the team's 11-21 code: every session is
    // logged to the USB stick, and Sloth Tune's PDH readings and PDH map step work.
    AkLogging.start("Peashooter");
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
    
   
    drive.setupPathPlanner();
    // Our copy: the auto is built here, at boot, not when auto starts. The first path command after a
    // boot has to load every PathPlanner class, and building the auto reads its files: done in
    // autonomousInit, that held up the first auto after every boot (the second always worked). The
    // warmup follows a made-up path in the background while disabled so that loading is done before
    // the match; it never drives the robot (PathPlanner's docs: pathplanner.dev).
    autonomousCommand = AutoBuilder.buildAuto("W auto");
    CommandScheduler.getInstance().schedule(FollowPathCommand.warmupCommand());

    // Our copy (decisions 131, 132): the left stick negated. An Xbox stick reads -1 pushed forward
    // and -1 pushed left, the field's +x is away from the blue driver and +y to their left: so forward
    // drives away and left goes left. The turn is the team's own fix since c103462 (12-05): Drive
    // negates the rotation, so it is passed as read here (negating it here too turned it back).
    drive.setDefaultCommand(drive.drive(
        () -> MathUtil.applyDeadband(-controller.getLeftY(), 0.1),
        () -> MathUtil.applyDeadband(-controller.getLeftX(), 0.1),
        () -> MathUtil.applyDeadband(controller.getRightX(), 0.1)
      )
    );

    

   
    controller.y().onTrue(drive.resetPosition());
    
    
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
    // Our copy (decision 322): the match log names the auto, so Sloth Tune compares only the
    // matches that ran it. The same name as buildAuto above.
    AkLogging.recordAuto("W auto");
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
