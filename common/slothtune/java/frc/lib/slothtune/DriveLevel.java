package frc.lib.slothtune;

import java.util.Set;

/**
 * How hard a tuning test drives (decisions 266-267): the {@code level} argument.
 *
 * <ul>
 *   <li>{@link #GENTLE} (0): small, light changes;
 *   <li>{@link #NORMAL} (1): what every test did before levels, and the default when the laptop
 *       sends no level, so nothing changes for a caller that does not know about them;
 *   <li>{@link #FLAT_OUT} (2): the robot's top speed and its biggest steps.
 * </ul>
 *
 * <p>A level only picks defaults: an argument the caller sends itself (a custom step list, a speed,
 * a pattern, a voltage) still wins.
 */
final class DriveLevel {
  static final int GENTLE = 0;
  static final int NORMAL = 1;
  static final int FLAT_OUT = 2;

  /** The tests that read a level. Slip and drive backlash ignore it. */
  static final Set<String> TESTS =
      Set.of("steer_step", "drive_step", "spin", "straight", "maneuver", "drive_ff", "spin_ff");

  private DriveLevel() {}

  /** The level asked for, clamped to 0..2; normal when absent. */
  static int of(TestArgs args) {
    return (int) Math.round(args.get("level", NORMAL, GENTLE, FLAT_OUT));
  }

  /**
   * The speed cap for one run. Flat out on the floor or in the simulator runs up to the robot's top
   * speed, never above the configured ceiling; otherwise the cap the laptop asked for stands.
   */
  static double cap(String test, TestArgs args, TestEnvironment env, double cap, double ceilingMps,
      double topSpeedMps) {
    if (!env.chassisCanMove || !TESTS.contains(test) || of(args) != FLAT_OUT) {
      return cap;
    }
    double top = Double.isFinite(topSpeedMps) && topSpeedMps > 0 ? topSpeedMps : ceilingMps;
    return Math.max(0.1, Math.min(ceilingMps, top));
  }
}
