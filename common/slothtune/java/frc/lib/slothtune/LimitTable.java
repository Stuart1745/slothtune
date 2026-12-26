package frc.lib.slothtune;

import java.util.List;
import java.util.Map;

/**
 * Decision 410: how far a mechanism may go at each position of another one, as the Systems tab's
 * Shape and limits worked it out from the robot's keep-out zones and saved it to slothtune.json's
 * {@code systems.<name>.keepout}: a low and a high for each of the other mechanism's readings.
 *
 * <p>The library never moves a goal by itself: it warns when the mechanism is outside the table,
 * its own tests refuse to start there, and the team's code may ask ({@link TunableSystem#allowed},
 * {@link TunableSystem#clampAllowed}). Between two of the table's readings the answer is what both
 * allow, so it never says yes where the map behind it said no; past either end it is the end's.
 * tools/slothtune/mechshape.py's {@code table_limits} is the laptop's twin of {@link #low} and
 * {@link #high}; its tests and LimitTableTest check the same numbers.
 */
final class LimitTable {
  /** The mechanism whose position sets these limits. */
  final String with;
  /** That mechanism's readings the table runs between, in its own units. */
  final double from;
  final double to;
  /** The low and high allowed at each of its readings; NaN where nothing is. */
  final double[] min;
  final double[] max;

  private LimitTable(String with, double from, double to, double[] min, double[] max) {
    this.with = with;
    this.from = from;
    this.to = to;
    this.min = min;
    this.max = max;
  }

  /** The table in a slothtune.json entry as parsed, or null when there is none or it doesn't read. */
  static LimitTable parse(Object o) {
    if (!(o instanceof Map<?, ?> m) || !(m.get("with") instanceof String with) || with.isEmpty()
        || !(m.get("min") instanceof List<?> lo) || !(m.get("max") instanceof List<?> hi)
        || lo.isEmpty() || lo.size() != hi.size()) {
      return null;
    }
    double from = HoldTable.number(m.get("from"));
    double to = HoldTable.number(m.get("to"));
    if (!Double.isFinite(from) || !Double.isFinite(to)) {
      return null;
    }
    double[] min = new double[lo.size()];
    double[] max = new double[min.length];
    for (int i = 0; i < min.length; i++) {
      // null in the file: nothing is allowed with the other one there.
      min[i] = HoldTable.number(lo.get(i));
      max[i] = HoldTable.number(hi.get(i));
      if ((lo.get(i) != null && !Double.isFinite(min[i])) || (hi.get(i) != null && !Double.isFinite(max[i]))) {
        return null;
      }
    }
    return new LimitTable(with, from, to, min, max);
  }

  /** Every limit in it added up: tells this table from a newer one of the same size (decision 456). */
  double sum() {
    double total = 0;
    for (int i = 0; i < min.length; i++) {
      total += (Double.isFinite(min[i]) ? min[i] : 0) + (Double.isFinite(max[i]) ? max[i] : 0);
    }
    return total;
  }

  /** The lowest reading allowed with the other mechanism at {@code other}; NaN where nothing is. */
  double low(double other) {
    return end(other, true);
  }

  /** The highest reading allowed with the other mechanism at {@code other}; NaN where nothing is. */
  double high(double other) {
    return end(other, false);
  }

  private double end(double other, boolean low) {
    if (Double.isNaN(other)) {
      return Double.NaN;
    }
    int n = min.length;
    double t = n > 1 ? HoldTable.share(other, from, to) * (n - 1) : 0.0;
    // On one of the table's readings (or past an end): that one alone. Between two: what both allow.
    int i = Math.min((int) t, n - 1);
    int j = t == i ? i : i + 1;
    if (Double.isNaN(min[i]) || Double.isNaN(max[i]) || Double.isNaN(min[j]) || Double.isNaN(max[j])) {
      return Double.NaN;
    }
    double lo = Math.max(min[i], min[j]);
    double hi = Math.min(max[i], max[j]);
    if (lo > hi) {
      return Double.NaN;
    }
    return low ? lo : hi;
  }
}
