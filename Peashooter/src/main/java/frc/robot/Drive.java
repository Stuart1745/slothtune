package frc.robot;

import java.io.File;
import java.io.IOException;
import java.util.function.DoubleSupplier;

import com.pathplanner.lib.auto.AutoBuilder;
import com.pathplanner.lib.config.PIDConstants;
import com.pathplanner.lib.config.RobotConfig;
import com.pathplanner.lib.controllers.PPHolonomicDriveController;

import edu.wpi.first.apriltag.AprilTag;
import edu.wpi.first.apriltag.AprilTagFieldLayout;
import edu.wpi.first.apriltag.AprilTagFields;
import edu.wpi.first.math.geometry.Pose2d;
import edu.wpi.first.math.geometry.Rotation2d;
import edu.wpi.first.math.geometry.Translation2d;
import edu.wpi.first.math.kinematics.ChassisSpeeds;
import edu.wpi.first.wpilibj.DriverStation;
import edu.wpi.first.wpilibj.Filesystem;
import edu.wpi.first.wpilibj.smartdashboard.SmartDashboard;
import edu.wpi.first.wpilibj2.command.Command;
import edu.wpi.first.wpilibj2.command.SubsystemBase;
import swervelib.SwerveDrive;
import swervelib.SwerveModule;
import swervelib.parser.PIDFConfig;
import swervelib.parser.SwerveParser;
import swervelib.telemetry.SwerveDriveTelemetry;
import swervelib.telemetry.SwerveDriveTelemetry.TelemetryVerbosity;

public class Drive extends SubsystemBase {
    private SwerveDrive swerveDrive;
    private boolean fieldR = true;
    private final AprilTagFieldLayout tags = AprilTagFieldLayout.loadField(AprilTagFields.kDefaultField);

    public Drive() {
        File swerveConfigDirectory = new File(Filesystem.getDeployDirectory(), "swerve");
        // Our copy (decision 128): before createSwerveDrive. YAGSL reads the verbosity while it builds
        // the drive and its modules, so set after, some of its telemetry (and Sloth Tune's read of it)
        // is never set up.
        SwerveDriveTelemetry.verbosity = TelemetryVerbosity.HIGH;
        try {
            swerveDrive = new SwerveParser(swerveConfigDirectory).createSwerveDrive(4.1,
                new Pose2d(new Translation2d(2, 2), new Rotation2d()));
        } catch (IOException e) {
            throw new RuntimeException(e);
        }

        swerveDrive.setChassisDiscretization(true, 0.02);

        // Our copy: the team set every module's PID here at boot (drive P 0.05; steer P 0.01, D 0.0001),
        // over modules/pidfproperties.json. Those numbers are in pidfproperties.json now, so the robot
        // runs the same gains, and a gain Sloth Tune saves there is the one that runs after a restart.
    }

    public ChassisSpeeds getSpeeds() {
        return swerveDrive.getRobotVelocity();
    }

    @Override
    public void periodic() {
        var v = swerveDrive.getFieldVelocity();
        SmartDashboard.putNumber("Velocity X (mps)", v.vxMetersPerSecond);
        SmartDashboard.putNumber("Velocity Y (mps)", v.vyMetersPerSecond);
        SmartDashboard.putNumber("Speed (mps)", Math.hypot(v.vxMetersPerSecond, v.vyMetersPerSecond));
        SmartDashboard.putNumber("Direction (deg)", Math.toDegrees(Math.atan2(v.vyMetersPerSecond, v.vxMetersPerSecond)));

        // Distance from odometry pose to the nearest AprilTag on the field
        Translation2d pos = swerveDrive.getPose().getTranslation();
        AprilTag nearest = null;
        double best = Double.MAX_VALUE;
        for (AprilTag t : tags.getTags()) {
            double d = pos.getDistance(t.pose.toPose2d().getTranslation());
            if (d < best) { best = d; nearest = t; }
        }
        if (nearest != null) {
            SmartDashboard.putNumber("Nearest Tag ID", nearest.ID);
            SmartDashboard.putNumber("Nearest Tag Dist (m)", best);
        }
    }

    private void setModulePID(SwerveModule module, PIDFConfig drive, PIDFConfig angle) {
        module.getDriveMotor().configurePIDF(drive);
        module.getAngleMotor().configurePIDF(angle);
    }
//`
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
                
                swerveDrive::getPose,

                
                swerveDrive::resetOdometry,

                swerveDrive::getRobotVelocity,

                
                (speeds, feedforwards) -> {
                    swerveDrive.setChassisSpeeds(speeds);
                },

               
                new PPHolonomicDriveController(
                        new PIDConstants(5.0, 0.0, 0.1),
                        new PIDConstants(5.0, 0.0, 0.0)
                ),

                
                config,

                
                () -> DriverStation.getAlliance()
                        .map(alliance ->
                                alliance == DriverStation.Alliance.Red)
                        .orElse(false),

                
                this
        );
    }

    public Command drive(DoubleSupplier translationX, DoubleSupplier translationY, DoubleSupplier rotation) {

        return this.run(() -> {
            SmartDashboard.putNumber("x", translationX.getAsDouble());
            SmartDashboard.putNumber("y", translationY.getAsDouble());
            SmartDashboard.putNumber("rot", rotation.getAsDouble());

            double max = swerveDrive.getMaximumChassisVelocity()*0.8;

            // Our copy (decision 129): field-relative is from the blue wall, forward toward the red wall. A
            // red driver stands at the red wall, so their forward is the other way.
            double flip = fieldR && isRed() ? -1 : 1;
            swerveDrive.drive(
                new Translation2d(
                    flip * translationX.getAsDouble() * max,
                    flip * translationY.getAsDouble() * max
                ),
                -rotation.getAsDouble()*3,
                fieldR,
                false
            );
        });
    }

    public Command toggleFieldRelative() {
        return this.runOnce(() -> fieldR = !fieldR);
    }

    /** Our copy (decision 130): zeroes the heading facing away from the driver: 0 for blue, 180 for red. */
    public Command resetPosition() {
        return this.runOnce(() -> {
            swerveDrive.zeroGyro();
            if (isRed()) {
                swerveDrive.resetOdometry(new Pose2d(swerveDrive.getPose().getTranslation(), Rotation2d.k180deg));
            }
            headingSet = true;
        });
    }

    private boolean headingSet = false;

    /**
     * Our copy (review 11-28): teleop with no auto since boot on red. The heading starts at 0 (the way
     * the robot faced at boot, as on blue), and the red flip then drove forward stick toward the
     * driver until someone pressed Y. Once per boot, red's heading is turned 180 so the robot's boot
     * facing is "away from the red driver", as Y would set it.
     */
    public void faceAwayOnRedOnce() {
        if (!headingSet && isRed()) {
            Pose2d p = swerveDrive.getPose();
            swerveDrive.resetOdometry(new Pose2d(p.getTranslation(), p.getRotation().plus(Rotation2d.k180deg)));
        }
        headingSet = true;
    }

    private static boolean isRed() {
        return DriverStation.getAlliance().map(a -> a == DriverStation.Alliance.Red).orElse(false);
    }

    /** Sloth Tune (our copy only): the YAGSL drive it tunes and watches. */
    public SwerveDrive getSwerveDrive() {
        return swerveDrive;
    }
}
