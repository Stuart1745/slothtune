package frc.lib.slothtune;

import edu.wpi.first.networktables.DoubleArrayPublisher;
import edu.wpi.first.networktables.DoubleSubscriber;
import edu.wpi.first.networktables.IntegerPublisher;
import edu.wpi.first.networktables.IntegerSubscriber;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringArrayPublisher;
import edu.wpi.first.networktables.StringPublisher;
import edu.wpi.first.networktables.StringSubscriber;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * The registered LED devices on NetworkTables: what each is, what the team's code asks it to show,
 * and what it is sent now, ten times a second. The dashboard's "Try a pattern" shows a pattern on
 * one of them for a few seconds and then hands it back to the team's code.
 *
 * <p>A try moves nothing, so it needs no deadman and no test environment; it follows the command
 * rules the other laptop actions do: it must echo this boot's id, it is answered on its own
 * acknowledgement, and it is refused while the FMS is attached. It runs after the team's code in
 * each robot loop ({@code SlothTune.periodic} is called after the command scheduler), so it wins
 * that loop; an AddressableLED the team's code sends again later in the same loop shows the team's
 * colors until the next loop.
 */
final class LedBoard {
  /** How long a try lasts when the laptop doesn't say, and the most it may. */
  static final double DEFAULT_TRY_S = 5;
  static final double MAX_TRY_S = 15;
  /** How often the colors are published, seconds. */
  static final double PUBLISH_S = 0.1;

  /** A registered device; compared by identity (one entry per registration). */
  private static final class Entry {
    final String name;
    final LedDevice device;

    Entry(String name, LedDevice device) {
      this.name = name;
      this.device = device;
    }
  }

  private final List<Entry> leds = new ArrayList<>();
  private final long bootId;
  private final StringArrayPublisher names;
  private final StringArrayPublisher kinds;
  private final StringArrayPublisher info;
  private final StringArrayPublisher code;
  private final StringArrayPublisher shown;
  private final StringArrayPublisher reported;
  private final DoubleArrayPublisher tryLeft;
  private final IntegerSubscriber trySeq;
  private final IntegerSubscriber tryBoot;
  private final StringSubscriber tryName;
  private final StringSubscriber tryPattern;
  private final DoubleSubscriber trySeconds;
  private final IntegerPublisher ackSeq;
  private final StringPublisher ackMessage;
  private long lastSeq;
  private boolean described;
  private double lastPublish = Double.NEGATIVE_INFINITY;
  private Entry trying;
  private String pattern = "";
  private double tryStart;
  private double tryEnd;

  LedBoard(NetworkTableInstance nt, long bootId) {
    this.bootId = bootId;
    names = nt.getStringArrayTopic(SlothTuneTopics.LEDS_NAMES).publish();
    kinds = nt.getStringArrayTopic(SlothTuneTopics.LEDS_KINDS).publish();
    info = nt.getStringArrayTopic(SlothTuneTopics.LEDS_INFO).publish();
    code = nt.getStringArrayTopic(SlothTuneTopics.LEDS_CODE).publish();
    shown = nt.getStringArrayTopic(SlothTuneTopics.LEDS_SHOWN).publish();
    reported = nt.getStringArrayTopic(SlothTuneTopics.LEDS_REPORTED).publish();
    tryLeft = nt.getDoubleArrayTopic(SlothTuneTopics.LEDS_TRY_LEFT).publish();
    trySeq = nt.getIntegerTopic(SlothTuneTopics.LEDS_TRY_SEQ).subscribe(0);
    tryBoot = nt.getIntegerTopic(SlothTuneTopics.LEDS_TRY_BOOT_ID).subscribe(0);
    tryName = nt.getStringTopic(SlothTuneTopics.LEDS_TRY_NAME).subscribe("");
    tryPattern = nt.getStringTopic(SlothTuneTopics.LEDS_TRY_PATTERN).subscribe("");
    trySeconds = nt.getDoubleTopic(SlothTuneTopics.LEDS_TRY_SECONDS).subscribe(DEFAULT_TRY_S);
    ackSeq = nt.getIntegerTopic(SlothTuneTopics.LEDS_TRY_ACK_SEQ).publish();
    ackMessage = nt.getStringTopic(SlothTuneTopics.LEDS_TRY_ACK_MESSAGE).publish();
    // A command left on the server from an earlier boot is never acted on: start from its value.
    lastSeq = trySeq.get();
    ackSeq.set(lastSeq);
    ackMessage.set("");
  }

  /** Registers an LED device; registering a name again replaces the first. */
  void add(String name, LedDevice device) {
    leds.removeIf(e -> e.name.equals(name));
    leds.add(new Entry(name, device));
    described = false;
  }

  int size() {
    return leds.size();
  }

  /**
   * One robot loop: the dashboard's try (a new one, the one running, or its end), then what each
   * shows, at most ten times a second.
   *
   * @param enabled whether the robot is enabled (a real Blinkin shows nothing from the roboRIO
   *     while it is disabled)
   * @param fmsAttached a match: no tries
   * @param simulation the simulator, where PWM outputs carry on while disabled
   */
  void periodic(double now, boolean enabled, boolean fmsAttached, boolean simulation) {
    handleTry(now, enabled, fmsAttached, simulation);
    if (trying != null) {
      if (now >= tryEnd || fmsAttached) {
        trying.device.handBack();
        trying = null;
      } else {
        trying.device.showTry(pattern, now - tryStart);
      }
    }
    if (now - lastPublish >= PUBLISH_S) {
      lastPublish = now;
      publish(now);
    }
  }

  private void handleTry(double now, boolean enabled, boolean fmsAttached, boolean simulation) {
    long seq = trySeq.get();
    if (seq == lastSeq) {
      return;
    }
    lastSeq = seq;
    ackMessage.set(answer(now, enabled, fmsAttached, simulation));
    ackSeq.set(seq);
  }

  private String answer(double now, boolean enabled, boolean fmsAttached, boolean simulation) {
    if (tryBoot.get() != bootId) {
      return "Ignored: that was sent to an earlier boot of the robot.";
    }
    String name = tryName.get();
    Entry e = leds.stream().filter(x -> x.name.equals(name)).findFirst().orElse(null);
    if (e == null) {
      return "The robot code has no LED device called " + name + ".";
    }
    String p = tryPattern.get().trim();
    if (p.isEmpty()) {
      if (trying == e) {
        e.device.handBack();
        trying = null;
      }
      return name + " is back with the team's code.";
    }
    if (fmsAttached) {
      return "Not during a match: the FMS is attached.";
    }
    String why = e.device.refuse(p);
    if (why != null) {
      return why;
    }
    if (trying != null && trying != e) {
      trying.device.handBack();
    }
    double s = trySeconds.get();
    s = Double.isFinite(s) && s > 0 ? Math.min(s, MAX_TRY_S) : DEFAULT_TRY_S;
    trying = e;
    pattern = p;
    tryStart = now;
    tryEnd = now + s;
    String msg = String.format(Locale.ROOT, "%s shows %s for %.0f s, then goes back to the team's code.", name, p, s);
    if (e.device.kind().equals("BLINKIN") && !enabled && !simulation) {
      msg += " The robot is disabled: the roboRIO keeps its PWM outputs off, so the Blinkin shows its"
          + " own no-signal pattern until the robot is enabled.";
    }
    return msg;
  }

  private void publish(double now) {
    int n = leds.size();
    if (!described) {
      described = true;
      String[] nm = new String[n];
      String[] kd = new String[n];
      String[] in = new String[n];
      for (int i = 0; i < n; i++) {
        nm[i] = leds.get(i).name;
        kd[i] = leds.get(i).device.kind();
        in[i] = leds.get(i).device.info();
      }
      names.set(nm);
      kinds.set(kd);
      info.set(in);
    }
    String[] c = new String[n];
    String[] s = new String[n];
    String[] r = new String[n];
    double[] left = new double[n];
    for (int i = 0; i < n; i++) {
      Entry e = leds.get(i);
      c[i] = e.device.code();
      s[i] = e.device.shown();
      r[i] = e.device.reported();
      left[i] = e == trying ? Math.max(0, tryEnd - now) : 0;
    }
    code.set(c);
    shown.set(s);
    reported.set(r);
    tryLeft.set(left);
  }
}
