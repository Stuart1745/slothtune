package frc.lib.slothtune;

import java.util.Locale;

/**
 * Robot loops that run late, and whose time it was (decision 489).
 *
 * <p>From a real robot's Driver Station logs: 1,509 "Loop time of 0.02s overrun" lines in 24 sessions,
 * 1 to 22 a minute. WPILib's own timing named {@code robotPeriodic()} in 99% of them and nothing inside
 * it, so the logs could not say whether the time went to Java's garbage collector, to Sloth Tune's own
 * call or to the robot's other code. {@link LoopFreeze} says that for one loop of 60 ms or more; the
 * usual late loop is 30 to 40 ms. This counts them, each under whatever took half or more of its extra
 * time, and says the counts at most once for each minute enabled.
 *
 * <p>A loop here is the time from one call of Sloth Tune's to the next. That call sits in the middle of
 * the robot's loop, so a step before it that takes a few ms more one loop than the last moves it without
 * the loop being late: LATE_MS is half a loop over, well past that.
 *
 * <p>No WPILib here, so it is tested on a laptop.
 */
final class LateLoops {
  /** The robot's loop. */
  static final double LOOP_MS = 20.0;
  /** Half a loop over. */
  static final double LATE_MS = 30.0;
  /** One line for this much enabled time. */
  static final double SAY_EVERY_S = 60.0;
  /** Fewer than this in that time is not worth a line: any Java program stops for its collector now and then. */
  static final int SAY_FROM = 3;
  /** How fast the usual length of Sloth Tune's own call follows it: about fifty loops. */
  static final double USUAL_STEP = 0.02;
  /** Sloth Tune's log reader finds the line by these words (dslog.py). */
  static final String FORMAT = "[slothtune] %d robot loops ran late in %d s enabled (over %d ms, the longest %d ms):"
      + " %d with garbage collection, %d in Sloth Tune's own call, %d in the robot's other code.";

  private int gc;
  private int own;
  private int other;
  private double worstMs;
  private double spanMs;
  private double usualOwnMs = Double.NaN;

  /**
   * One finished robot loop while enabled.
   *
   * @param loopMs from the start of Sloth Tune's call in the last loop to its start in this one
   * @param ownMs what Sloth Tune's own call took in that time
   * @param gcMs Java's garbage collection in that time
   * @return the line to say now, or null
   */
  String loop(double loopMs, double ownMs, long gcMs) {
    spanMs += loopMs;
    if (loopMs >= LATE_MS) {
      double extra = loopMs - LOOP_MS;
      // Its own call is 3 to 10 ms of every loop: only what it took over its usual is the late part.
      double ownExtra = Double.isNaN(usualOwnMs) ? 0.0 : ownMs - usualOwnMs;
      if (gcMs >= extra / 2) {
        gc++;
      } else if (ownExtra >= extra / 2) {
        own++;
      } else {
        other++;
      }
      worstMs = Math.max(worstMs, loopMs);
    } else {
      usualOwnMs = Double.isNaN(usualOwnMs) ? ownMs : usualOwnMs + USUAL_STEP * (ownMs - usualOwnMs);
    }
    if (spanMs < SAY_EVERY_S * 1000.0) {
      return null;
    }
    int n = gc + own + other;
    String line = n < SAY_FROM ? null : String.format(Locale.ROOT, FORMAT, n, Math.round(spanMs / 1000.0),
        Math.round(LATE_MS), Math.round(worstMs), gc, own, other);
    gc = 0;
    own = 0;
    other = 0;
    worstMs = 0;
    spanMs = 0;
    return line;
  }
}
