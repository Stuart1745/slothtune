package frc.lib.slothtune;

import java.util.Locale;

/**
 * Which REV Through Bore Encoder a SPARK MAX's absolute input has, told by its pulse period, and the
 * REVLib setting that reads it right (decision 101). A V1 pulses every 1025 us (975.6 Hz, high for 1
 * to 1024 us); a V2 every 1000 us (1 kHz, high for 3.884 to 998.06 us). Read with V1's pulse widths,
 * a V2 is off by up to about 1.4 degrees, and YAGSL 2026 never sets them. The SPARK measures the
 * period itself and sends it in its status frame 6, so each module is told on its own: a team can mix
 * V1s and V2s, or swap one, without a setting to keep up to date.
 *
 * <p>The setting is applied without saving it to the SPARK, at every boot, and only while the robot
 * is disabled. A period that is neither version's leaves the input exactly as it was configured.
 */
final class ThroughBore {
  enum Version {
    V1("Through Bore V1"),
    V2("Through Bore V2"),
    OTHER("not a Through Bore");

    final String label;

    Version(String label) {
      this.label = label;
    }
  }

  static final double V1_PERIOD_US = 1025.0;
  static final double V2_PERIOD_US = 1000.0;
  /**
   * Decision 196 (Black team 12-03): the nearer version's, split halfway between them. Within 6 us of
   * a period was too strict: Black team's four V1s measured 1018, 1033, 1035 and 1051 us (an encoder's
   * own clock runs a few percent off) and were all called "not a Through Bore".
   */
  static final double SPLIT_US = (V1_PERIOD_US + V2_PERIOD_US) / 2;
  /** Further than this from both, by a fraction of the period: some other sensor (5%). */
  static final double TOLERANCE_FRAC = 0.05;
  /** This close to halfway can't be told apart: left as configured rather than guessed. */
  static final double UNSURE_US = 3.0;

  private ThroughBore() {}

  static Version fromPeriodUs(double us) {
    if (!(us >= V2_PERIOD_US * (1 - TOLERANCE_FRAC) && us <= V1_PERIOD_US * (1 + TOLERANCE_FRAC))
        || Math.abs(us - SPLIT_US) < UNSURE_US) {
      return Version.OTHER;
    }
    return us < SPLIT_US ? Version.V2 : Version.V1;
  }

  /** One steering SPARK's absolute input, as the detector needs it. */
  interface Port {
    /** The pulse period last reported, microseconds; NaN before any report. */
    double periodUs();

    /** True once the SPARK says no pulses arrive at the input. */
    boolean noSignal();

    /** Asks the SPARK to send (or stop sending) the frame with the period. False if the write failed. */
    boolean sendPeriod(boolean on);

    /** Applies the version's REVLib setting, not saved, and stops the period frame. False if it failed. */
    boolean apply(Version v);
  }

  /** One module's detection: started while disabled, settled once, and the line the tool shows. */
  static final class Detector {
    /** The SPARK sends the frame within a few loops of being asked; this long is a missing frame. */
    static final double GIVE_UP_S = 5.0;

    private final Port port;
    private double startedS = Double.NaN;
    private boolean done;
    private String note = "";

    Detector(Port port) {
      this.port = port;
    }

    String note() {
      return note;
    }

    boolean done() {
      return done;
    }

    /** One loop. Writes to the SPARK only while the robot is disabled. */
    void step(boolean disabled, double nowS) {
      if (done) {
        return;
      }
      if (Double.isNaN(startedS)) {
        if (!disabled) {
          note = "waits for the robot to be disabled";
          return;
        }
        if (!port.sendPeriod(true)) {
          finish("the SPARK didn't take the request for its pulse period");
          return;
        }
        startedS = nowS;
        note = "reading the pulse period";
        return;
      }
      if (port.noSignal()) {
        port.sendPeriod(false);
        finish("no pulses at the absolute encoder input: check its cable");
        return;
      }
      double us = port.periodUs();
      if (!(us > 0)) {
        if (nowS - startedS > GIVE_UP_S) {
          port.sendPeriod(false);
          finish("the SPARK never sent its pulse period: left as configured");
        }
        return;
      }
      Version v = fromPeriodUs(us);
      String seen = String.format(Locale.ROOT, "%s (a pulse every %.0f us)", v.label, us);
      if (v == Version.OTHER) {
        port.sendPeriod(false);
        finish(seen + ": left as configured");
        return;
      }
      if (!disabled) {
        note = seen + ": its setting waits for the robot to be disabled";
        return;
      }
      finish(port.apply(v) ? seen + ": " + v.name() + " setting applied" : seen + ": applying its setting failed");
    }

    private void finish(String text) {
      note = text;
      done = true;
    }
  }
}
