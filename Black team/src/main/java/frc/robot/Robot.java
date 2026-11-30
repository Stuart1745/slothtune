package frc.robot;

import com.reduxrobotics.canand.CanandEventLoop;
import com.reduxrobotics.sensors.canandgyro.Canandgyro;

import org.littletonrobotics.junction.LoggedRobot;
import frc.lib.slothtune.AkLogging;
import edu.wpi.first.wpilibj2.command.CommandScheduler;
import edu.wpi.first.wpilibj2.command.button.CommandXboxController;
import frc.robot.Subsystems.*;
import edu.wpi.first.wpilibj.GenericHID.RumbleType;
import edu.wpi.first.wpilibj2.command.Commands;
import frc.lib.slothtune.SlothTune;

public class Robot extends LoggedRobot {
  Canandgyro canandgyro = new Canandgyro(12);
  Vision vision = new Vision();
  Drive drive = new Drive();
  Shooter shooter = new Shooter();
  Intake intake = new Intake();
  // Sloth Tune (our copy only): swerve tuning and troubleshooting; see docs/SWERVE_TUNING_GUIDE.md.
  SlothTune tune = SlothTune.install(drive.getSwerveDrive(), drive, "Black team");
  CommandXboxController controller = new CommandXboxController(0);


  public Robot() {
    // Our copy: AdvantageKit first (LoggedRobot), as before the team's 11-21 code: every session is
    // logged to the USB stick, and Sloth Tune's PDH readings and PDH map step work.
    AkLogging.start("Black team");
    // Sloth Tune (our copy only): heat, stall and failure protection for every mechanism motor (the
    // swerve motors are already watched), and the mechanisms the Systems tab tunes.
    shooter.watchMotors(tune::watchMotor);
    intake.watchMotors(tune::watchMotor);
    shooter.tuneWith(tune);
    // Back button: hold off heat shutoffs for 20 s in a match (stalls still cut out). A short buzz
    // says it took; a long one says a motor is still off and Robot Health names it.
    controller.back().onTrue(Commands.runOnce(() -> tune.overrideMotorShutoffs(20))
        .andThen(Commands.either(
            Commands.startEnd(() -> controller.setRumble(RumbleType.kBothRumble, 1.0),
                () -> controller.setRumble(RumbleType.kBothRumble, 0)).withTimeout(1.0),
            Commands.startEnd(() -> controller.setRumble(RumbleType.kBothRumble, 0.6),
                () -> controller.setRumble(RumbleType.kBothRumble, 0)).withTimeout(0.3),
            () -> !tune.motorsStillOff().isEmpty())));
   

    drive.setDefaultCommand(drive.drive(
        () -> controller.getLeftX(),
        () -> controller.getLeftY(),
        // Our copy (decision 165): not negated here. Drive.drive negates the turn itself, so the team's
        // -getRightX() (11-19, "new gyro (in progress)") made right on the stick turn the robot left.
        () -> controller.getRightX()));

        controller.y().onTrue(drive.zeroGyro());
    controller.rightTrigger().whileTrue(shooter.shootHub());
    controller.b().whileTrue(shooter.shootCornerA());
    controller.leftTrigger().whileTrue(shooter.shootIntake());
    controller.leftTrigger().whileTrue(intake.intakeIn());
    controller.povDown().whileTrue(intake.intakeOut());

    controller.povLeft().whileTrue(intake.intakeIn());
    // other intakes during shoots
    //controller.a().whileTrue(intake.intakeIn());
    //controller.b().whileTrue(intake.intakeIn());
  
}

 
  public void robotInit(){
    CanandEventLoop.getInstance();
    canandgyro.startCalibration();
  }
  @Override
  public void robotPeriodic() {
    CommandScheduler.getInstance().run();
    tune.periodic();
    // Our copy: only when switched on (Constants.Vision), and never while Sloth Tune measures the drive.
    if (Constants.Vision.VISION_ENABLED && !tune.isTestActive()) {
      drive.addVisionMeasurement(vision.poseEstimations, vision.poseEstimationsTimestamps, vision.calculateStdDeviations());
    }
    vision.clearResults();
  }

  @Override
  public void autonomousInit() {}

  @Override
  public void autonomousPeriodic() {}

  @Override
  public void teleopInit() {    if(canandgyro.isCalibrating()) {System.err.println("Teleop started before Gyro finished calibrating;\nyou're on your own now");}
    // Our copy (decision 174): does nothing until vision is on (Drive.FIELD_IS_ABSOLUTE).
    drive.faceAwayOnRedOnce();
}

  @Override
  public void teleopPeriodic() {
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
