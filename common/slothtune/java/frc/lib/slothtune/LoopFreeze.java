package frc.lib.slothtune;

import java.util.Locale;

/**
 * One robot loop that takes three loops' time or more: a freeze. The Driver Station's log shows it as
 * the robot program going quiet while the roboRIO is still heard, and the motors keep their last
 * command until the loop comes back.
 *
 * <p>From a real robot's Driver Station logs (12-25): 850 of these in four hours, 55 of them exactly
 * 7.70 s apart, WPILib's own timing naming only {@code robotPeriodic()} and never the command
 * scheduler. (Most of those turned out to be Sloth Tune's own wheel tests starting and ending, 7.70 s
 * being how long the steering test records: decision 474. The rest are the robot's own.) The
 * five-second average ({@code SlothTune.loopReport}) cannot show one: a 70 ms loop every
 * 7.7 s adds 0.2 ms to it. This says, for the longest freeze since it last spoke, how long the whole
 * loop took, how much of that was Sloth Tune's own call and which part of it, and how much was Java's
 * garbage collector - so the Driver Station's messages name the cause without a match log.
 *
 * <p>No WPILib here, so it is tested on a laptop.
 */
final class LoopFreeze {
  /** Three 20 ms loops: the shortest gap the Driver Station's log counts. */
  static final double FREEZE_MS = 60.0;
  /** At most one line this often: a robot that freezes every few seconds must not fill the console. */
  static final double SAY_EVERY_S = 30.0;
  /** Sloth Tune's log reader finds the line by these words (dslog.py). */
  static final String FORMAT = "[slothtune] The robot loop froze for %d ms (%d time%s since the last report)."
      + " Sloth Tune's part: %d ms, most in %s (%d ms). Garbage collection: %d ms.";

  private int count;
  private double worstMs;
  private double worstOwnMs;
  private double worstPartMs;
  private long worstGcMs;
  private String worstPart = "";
  private double saidS = -1e9;

  /**
   * One finished robot loop.
   *
   * @param nowS the robot's clock
   * @param loopMs from the start of Sloth Tune's call in the last loop to its start in this one
   * @param ownMs what Sloth Tune's own call took in that time
   * @param part the slowest part of that call
   * @param partMs what that part took
   * @param gcMs Java's garbage collection in that time
   * @return the line to say now, or null
   */
  String loop(double nowS, double loopMs, double ownMs, String part, double partMs, long gcMs) {
    if (loopMs >= FREEZE_MS) {
      count++;
      if (loopMs > worstMs) {
        worstMs = loopMs;
        worstOwnMs = ownMs;
        worstPart = part;
        worstPartMs = partMs;
        worstGcMs = gcMs;
      }
    }
    if (count == 0 || nowS - saidS < SAY_EVERY_S) {
      return null;
    }
    String line = String.format(Locale.ROOT, FORMAT, Math.round(worstMs), count, count == 1 ? "" : "s",
        Math.round(worstOwnMs), worstPart, Math.round(worstPartMs), worstGcMs);
    saidS = nowS;
    count = 0;
    worstMs = 0;
    return line;
  }
}
