package frc.robot;

import java.io.File;
import java.io.IOException;
import java.util.function.DoubleSupplier;



import com.pathplanner.lib.auto.AutoBuilder;
import com.pathplanner.lib.config.PIDConstants;
import com.pathplanner.lib.config.RobotConfig;
import com.pathplanner.lib.controllers.PPHolonomicDriveController;

import edu.wpi.first.math.geometry.Pose2d;
import edu.wpi.first.math.geometry.Rotation2d;
import edu.wpi.first.math.geometry.Translation2d;
import edu.wpi.first.wpilibj.DriverStation;
import edu.wpi.first.wpilibj.Filesystem;
import edu.wpi.first.wpilibj.smartdashboard.SmartDashboard;
import edu.wpi.first.wpilibj2.command.Command;
import edu.wpi.first.wpilibj2.command.SubsystemBase;
import swervelib.SwerveDrive;
import swervelib.parser.SwerveParser;
import swervelib.telemetry.SwerveDriveTelemetry;
import swervelib.telemetry.SwerveDriveTelemetry.TelemetryVerbosity;

public class Drive extends SubsystemBase {
    // NEO Vortex, 5.50:1, 3 in wheel: about 4.9 m/s free; 3.9 leaves headroom for the loop to correct.
    // This is what full stick means: getMaximumChassisVelocity() returns it.
    private static final double MAX_SPEED = 3.9;
    private SwerveDrive swerveDrive;
    private boolean fieldR = true;

    public Drive() {
        File swerveConfigDirectory = new File(Filesystem.getDeployDirectory(), "swerve");
        // Before createSwerveDrive: YAGSL reads the verbosity while it builds the drive and its
        // modules, so set after, some of its telemetry (and Sloth Tune's read of it) is never set up.
        SwerveDriveTelemetry.verbosity = TelemetryVerbosity.HIGH;
        try {
            swerveDrive = new SwerveParser(swerveConfigDirectory).createSwerveDrive(MAX_SPEED,
                new Pose2d(new Translation2d(2, 2), new Rotation2d()));
        } catch (IOException e) {
            throw new RuntimeException(e);
        }
    }
        public void setupPathPlanner() {

        RobotConfig config;

        try {
            config = RobotConfig.fromGUISettings();
        } catch (Exception e) {
            throw new RuntimeException(
                    "Failed to load PathPlanner RobotConfig",
                    e
            );
        }

        AutoBuilder.configure(
                // Robot pose supplier
                swerveDrive::getPose,

                // Reset robot odometry
                swerveDrive::resetOdometry,

                // Current robot-relative chassis speeds
                swerveDrive::getRobotVelocity,

                // Drive robot-relative
                (speeds, feedforwards) -> {
                    swerveDrive.setChassisSpeeds(speeds);
                },

                // Holonomic controller
                new PPHolonomicDriveController(
                        new PIDConstants(5.0, 0.0, 0.1),
                        new PIDConstants(5.0, 0.0, 0.0)
                ),

                // PathPlanner robot configuration
                config,

                // Mirror paths for red alliance
                () -> DriverStation.getAlliance()
                        .map(alliance ->
                                alliance == DriverStation.Alliance.Red)
                        .orElse(false),

                // Subsystem requirement
                this
        );
    }

    public Command drive(DoubleSupplier translationX, DoubleSupplier translationY, DoubleSupplier rotation) {
        

        return this.run(() -> {
            SmartDashboard.putNumber("x", translationX.getAsDouble());
            SmartDashboard.putNumber("y", translationY.getAsDouble());
            swerveDrive.drive(
                new Translation2d(
                    translationX.getAsDouble()*swerveDrive.getMaximumChassisVelocity(),
                    translationY.getAsDouble()*swerveDrive.getMaximumChassisVelocity()
                ),
                rotation.getAsDouble()*3,
                fieldR,
                false
            );
        });
    }
    
    public Command toggleFieldRelative() {
        return this.runOnce(() -> fieldR = !fieldR);
    }
    public Command resetPosition() {
        return this.runOnce(() -> swerveDrive.zeroGyro());
    }

    /** The YAGSL drive, for the swerve tuning tools. */
    public SwerveDrive getSwerveDrive() {
        return swerveDrive;
    }
    
}