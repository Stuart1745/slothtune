package frc.lib.slothtune;

import java.util.List;
import java.util.Map;

/**
 * Decision 409: the volts that hold a mechanism still across its travel, as the Systems tab's Shape
 * and limits worked them out from its shape (or measured them on the robot) and saved them to
 * slothtune.json's {@code systems.<name>.gravity}. One row for a mechanism nothing else moves; a row
 * for each of another mechanism's readings when that one changes what this one holds up (a shoulder
 * under an elbow, a lift under an arm).
 *
 * <p>The robot only looks numbers up: straight-line between the table's points, held at its ends.
 * tools/slothtune/mechshape.py's {@code table_volts} is the laptop's twin of {@link #volts}; its
 * tests and HoldTableTest check the same numbers.
 */
final class HoldTable {
  /** The readings of this mechanism the table runs between, in its own units. */
  final double from;
  final double to;
  /** Volts: one row, or a row for each of the other mechanism's readings from withFrom to withTo. */
  final double[][] rows;
  /** The mechanism whose position picks the row; "" when there is one row. */
  final String with;
  final double withFrom;
  final double withTo;
  /** "shape" when predicted from its shape, "measured" when measured on the robot. */
  final String source;

  private HoldTable(double from, double to, double[][] rows, String with, double withFrom, double withTo,
      String source) {
    this.from = from;
    this.to = to;
    this.rows = rows;
    this.with = with;
    this.withFrom = withFrom;
    this.withTo = withTo;
    this.source = source;
  }

  /** The table in a slothtune.json entry as parsed, or null when there is none or it doesn't read. */
  static HoldTable parse(Object o) {
    if (!(o instanceof Map<?, ?> m) || !(m.get("volts") instanceof List<?> v) || v.isEmpty()) {
      return null;
    }
    double from = number(m.get("from"));
    double to = number(m.get("to"));
    if (!Double.isFinite(from) || !Double.isFinite(to)) {
      return null;
    }
    String with = m.get("with") instanceof String s ? s : "";
    String source = m.get("source") instanceof String s ? s : "";
    if (with.isEmpty()) {
      double[] row = row(v);
      return row == null ? null : new HoldTable(from, to, new double[][] {row}, "", 0, 0, source);
    }
    double withFrom = number(m.get("with_from"));
    double withTo = number(m.get("with_to"));
    if (!Double.isFinite(withFrom) || !Double.isFinite(withTo)) {
      return null;
    }
    double[][] rows = new double[v.size()][];
    for (int i = 0; i < rows.length; i++) {
      rows[i] = v.get(i) instanceof List<?> r ? row(r) : null;
      if (rows[i] == null || rows[i].length != rows[0].length) {
        return null;
      }
    }
    return new HoldTable(from, to, rows, with, withFrom, withTo, source);
  }

  static double number(Object o) {
    return o instanceof Number n ? n.doubleValue() : Double.NaN;
  }

  private static double[] row(List<?> v) {
    double[] out = new double[v.size()];
    for (int i = 0; i < out.length; i++) {
      out[i] = number(v.get(i));
      if (!Double.isFinite(out[i])) {
        return null;
      }
    }
    return out.length == 0 ? null : out;
  }

  /**
   * The volts that hold it at {@code reading}. {@code other} is the other mechanism's reading, for
   * a table with a row for each: not known (NaN), its lowest row is used. NaN for a reading that
   * isn't a number. Nothing is made here, so it is safe to call every loop.
   */
  double volts(double reading, double other) {
    if (Double.isNaN(reading)) {
      return Double.NaN;
    }
    if (rows.length == 1) {
      return along(rows[0], reading, from, to);
    }
    double t = share(Double.isFinite(other) ? other : withFrom, withFrom, withTo) * (rows.length - 1);
    int i = Math.min((int) t, rows.length - 2);
    double low = along(rows[i], reading, from, to);
    return low + (along(rows[i + 1], reading, from, to) - low) * (t - i);
  }

  /** How many numbers it holds across its travel. */
  int points() {
    return rows[0].length;
  }

  /** Every number in it added up: tells this table from a newer one of the same size (decision 456). */
  double sum() {
    double total = 0;
    for (double[] row : rows) {
      for (double v : row) {
        total += v;
      }
    }
    return total;
  }

  /** Where {@code x} is from {@code lo} (0) to {@code hi} (1), held at the ends. */
  static double share(double x, double lo, double hi) {
    return hi > lo ? Math.max(0.0, Math.min(1.0, (x - lo) / (hi - lo))) : 0.0;
  }

  private static double along(double[] vals, double x, double lo, double hi) {
    if (hi <= lo || vals.length < 2) {
      return vals[0];
    }
    double t = share(x, lo, hi) * (vals.length - 1);
    int i = Math.min((int) t, vals.length - 2);
    return vals[i] + (vals[i + 1] - vals[i]) * (t - i);
  }
}
