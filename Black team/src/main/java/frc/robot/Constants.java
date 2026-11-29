package frc.robot;

import edu.wpi.first.math.Matrix;
import edu.wpi.first.math.VecBuilder;
import edu.wpi.first.math.numbers.N1;
import edu.wpi.first.math.numbers.N3;

public class Constants {
    
    public static final class Vision {
        public static final double LAST_VISION_MEASURMENT_TIMER = 0.5;
        // Our copy, 11-28: off for the first live test. Vision.java's camera position is a placeholder
        // (robot centre, facing backward), so its poses would pull the odometry, and the heading
        // field-relative driving uses, off. Measure the camera's position (Calibrate tab) first.
        public static final boolean VISION_ENABLED = false;

        public static final double STD_TRUSTABLE_DISTANCE = 6;

        public static final Matrix<N3, N1> SINGLE_STD =
            VecBuilder.fill(0.5, 0.5, 999999);

        public static final Matrix<N3, N1> MULTI_STD =
            VecBuilder.fill(0.15, 0.15, 999999);
        public static final double[] TAG_WEIGHTS = {1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1}; // how significantly important each tag is

    }
}