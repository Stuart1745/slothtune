package frc.lib.slothtune;

import java.util.Arrays;
import java.util.Locale;

/**
 * Decisions 430 and 434: the roboRIO's and the REV PDH's own health, for a laptop plugged in after
 * a match, read once a second and published only when something changed.
 *
 * <p>{@code /SlothTune/Health/Rio} is a double[] in this fixed order (new numbers only ever go on
 * the end):
 *
 * <pre>
 *  0 input voltage, V           6 3.3 V rail current, A      12 5 V rail on, 0 or 1
 *  1 input current, A           7 3.3 V rail fault count     13 6 V rail voltage, V
 *  2 browned out, 0 or 1        8 3.3 V rail on, 0 or 1      14 6 V rail current, A
 *  3 comms-disable count        9 5 V rail voltage, V        15 6 V rail fault count
 *  4 CPU temperature, C        10 5 V rail current, A        16 6 V rail on, 0 or 1
 *  5 3.3 V rail voltage, V     11 5 V rail fault count       17 brownout voltage setting, V
 * </pre>
 *
 * <p>The counts are the roboRIO's own, since it powered on (not since the robot code started): a
 * rail fault is a short or an overload on that rail's pins, and the comms-disable count is how many
 * times the roboRIO disabled the robot because it stopped hearing the Driver Station. Voltages and
 * currents are rounded to a hundredth and the temperature to a tenth, so noise below that isn't
 * sent.
 *
 * <p>{@code /SlothTune/Health/Pdh} is a String[] of four entries: {@code faults|a,b,c} (happening
 * now), {@code sticky|a,b,c} (since they were last cleared), {@code firmware|1.2.3} and
 * {@code heard|0.0} (seconds since its newest frame, only when the CAN listener {@link CanHeard}
 * is switched on; empty otherwise). With no REV PDH, or AdvantageKit not started, it has no
 * entries. The fault names: {@code ch0} to {@code ch23} (that channel's breaker tripped),
 * {@code brownout}, {@code canWarning}, {@code canBusOff}, {@code hasReset}, {@code hardware},
 * {@code firmware}; a bit with no name is {@code bit30} and so on.
 *
 * <p>The match log already has all of it: AdvantageKit writes {@code /SystemStats/*} and
 * {@code /PowerDistribution/*} every loop, so nothing here is logged a second time. Only the boot
 * report keeps a copy, once: {@code SlothTune/Boot/Rio} and {@code SlothTune/Boot/Pdh}, the same
 * two shapes as they stood about two seconds after the code started.
 *
 * <p>Limits, stated plainly. None of this has run on a real robot. The PDH's two fault words come
 * from AdvantageKit's Conduit, and which bit means what was read from AdvantageKit 26.0.2's source
 * ({@code pdp_reader.cc}), where the sticky word is not laid out as WPILib's own is: bits 0-23 the
 * channels, then brownout, CAN warning, CAN bus off, has reset, hardware, firmware (the word of
 * faults happening now ends brownout, CAN warning, hardware). A different AdvantageKit could pack
 * them differently. Conduit keeps the last values of a PDH that has gone quiet, so these words alone
 * can't say whether it is still there: {@code heard} can, when the listener is on. A sticky fault
 * says it happened since the last clear, not when.
 */
final class HealthLog {
  /** Takes what changed. */
  interface Sink {
    /** The roboRIO's numbers, in the order of the class comment. */
    void rio(double[] values);

    /** The PDH's entries; none when there is no REV PDH to speak of. */
    void pdh(String[] lines);
  }

  static final int INPUT_VOLTS = 0;
  static final int INPUT_AMPS = 1;
  static final int BROWNED_OUT = 2;
  static final int COMMS_DISABLES = 3;
  static final int CPU_TEMP_C = 4;
  /** The 3.3 V rail's four numbers start here: volts, amps, fault count, on; then 5 V, then 6 V. */
  static final int RAILS = 5;
  static final int BROWNOUT_VOLTS = 17;
  static final int RIO_LENGTH = 18;
  /** How often the numbers are read, seconds. */
  static final double PERIOD_S = 1.0;
  static final int PDH_CHANNELS = 24;
  /** After the channels, bit 24 up: the PDH's faults happening now, as AdvantageKit 26.0.2 packs them. */
  private static final String[] PDH_NOW = {"brownout", "canWarning", "hardware"};
  /** After the channels, bit 24 up: its sticky faults, as AdvantageKit 26.0.2 packs them on a roboRIO. */
  private static final String[] PDH_STICKY = {"brownout", "canWarning", "canBusOff", "hasReset", "hardware",
      "firmware"};
  private static final double[] NO_NUMBERS = new double[0];
  private static final String[] NO_LINES = new String[0];

  private double lastReadS = Double.NEGATIVE_INFINITY;
  private double[] rio = NO_NUMBERS;
  private boolean rioChanged;
  private boolean seen;
  private boolean pdhKnown;
  private long pdhFaults;
  private long pdhSticky;
  private String pdhFirmware = "";
  private String pdhHeard = "";
  private String[] pdh = NO_LINES;
  private boolean pdhChanged;

  /** Rounds the voltages and currents to a hundredth and the temperature to a tenth, in place. */
  static double[] rounded(double[] values) {
    for (int i = 0; i < values.length; i++) {
      boolean count = i == BROWNED_OUT || i == COMMS_DISABLES
          || (i >= RAILS && i < BROWNOUT_VOLTS && (i - RAILS) % 4 >= 2);
      if (!count && Double.isFinite(values[i])) {
        double scale = i == CPU_TEMP_C ? 10.0 : 100.0;
        values[i] = Math.round(values[i] * scale) / scale;
      }
    }
    return values;
  }

  /** The names of a PDH fault word's set bits, joined by commas. */
  static String pdhNames(long word, boolean sticky) {
    if (word == 0) {
      return "";
    }
    String[] table = sticky ? PDH_STICKY : PDH_NOW;
    StringBuilder out = new StringBuilder();
    for (int bit = 0; bit < 32; bit++) {
      if ((word & (1L << bit)) == 0) {
        continue;
      }
      if (out.length() > 0) {
        out.append(',');
      }
      int named = bit - PDH_CHANNELS;
      if (named < 0) {
        out.append("ch").append(bit);
      } else if (named < table.length) {
        out.append(table[named]);
      } else {
        out.append("bit").append(bit);
      }
    }
    return out.toString();
  }

  /**
   * Call every loop: once a second reads the numbers and notes what changed; every other loop does
   * nothing.
   *
   * @param pdhHeardS seconds since the PDH's newest frame, NaN when nothing is listening
   */
  void update(double nowS, RobotSignals signals, double pdhHeardS) {
    if (nowS - lastReadS < PERIOD_S) {
      return;
    }
    lastReadS = nowS;
    double[] now = rounded(signals.rioHealth());
    if (!seen || !Arrays.equals(now, rio)) {
      rio = now;
      rioChanged = true;
    }
    long[] words = signals.pdhFaults();
    boolean known = words.length >= 2;
    long faults = known ? words[0] : 0;
    long sticky = known ? words[1] : 0;
    String firmware = known ? signals.pdhFirmware() : "";
    String heard = known && Double.isFinite(pdhHeardS) ? String.format(Locale.ROOT, "%.1f", pdhHeardS) : "";
    if (!seen || known != pdhKnown || faults != pdhFaults || sticky != pdhSticky
        || !firmware.equals(pdhFirmware) || !heard.equals(pdhHeard)) {
      pdhKnown = known;
      pdhFaults = faults;
      pdhSticky = sticky;
      pdhFirmware = firmware;
      pdhHeard = heard;
      pdh = !known ? NO_LINES : new String[] {"faults|" + pdhNames(faults, false),
          "sticky|" + pdhNames(sticky, true), "firmware|" + StickyLog.safe(firmware), "heard|" + heard};
      pdhChanged = true;
    }
    seen = true;
  }

  /** Whether {@link #drain} has anything to hand over. */
  boolean dirty() {
    return rioChanged || pdhChanged;
  }

  /** Hands over what changed since the last drain. */
  void drain(Sink sink) {
    if (rioChanged) {
      rioChanged = false;
      sink.rio(rio);
    }
    if (pdhChanged) {
      pdhChanged = false;
      sink.pdh(pdh);
    }
  }

  /** The roboRIO's numbers as last read (for the boot report); empty before the first read. */
  double[] rio() {
    return rio.clone();
  }

  /** The PDH's entries as last read (for the boot report). */
  String[] pdh() {
    return pdh.clone();
  }
}
