package frc.lib.slothtune;

import edu.wpi.first.networktables.BooleanSubscriber;
import edu.wpi.first.networktables.DoubleSubscriber;
import edu.wpi.first.networktables.NetworkTableInstance;

/**
 * Decision 593: the laptop that started the running test. Every laptop writes the one shared heartbeat
 * and Hold to run, so with two on the robot, one that dropped off the network looked alive for as long
 * as the other was there: its test ran on with nobody holding. Each laptop also writes its own pair,
 * under an id it sends with the command, and a running test listens to that pair alone.
 *
 * <p>An older Sloth Tune sends no id: its tests follow the shared pair, as before.
 */
final class OwnerLaptop implements AutoCloseable {
  private final NetworkTableInstance nt;
  private String handled = "";
  private DoubleSubscriber heartbeat;
  private BooleanSubscriber held;
  private double lastValue = Double.NaN;
  private double lastS = Double.NEGATIVE_INFINITY;

  OwnerLaptop(NetworkTableInstance nt) {
    this.nt = nt;
  }

  /** What came with a command: whose it is, or that another laptop's command is mixed into it. */
  record Sender(String id, boolean mixed) {}

  /**
   * Reads "id:seq", which a laptop writes with a command's test and arguments, before the number that
   * sends it. Another number there means a second laptop has written over this command's arguments.
   */
  Sender sender(String text, long seq) {
    if (text.equals(handled)) {
      return new Sender("", false); // left from an earlier command: this one is an older Sloth Tune's
    }
    int colon = text.lastIndexOf(':');
    String id = colon > 0 ? text.substring(0, colon) : "";
    if (!id.matches("[A-Za-z0-9]{1,32}")) {
      return new Sender("", false);
    }
    if (!text.substring(colon + 1).equals(Long.toString(seq))) {
      return new Sender("", true);
    }
    handled = text;
    return new Sender(id, false);
  }

  /** A test of this laptop's starts; its command has just arrived, so it is there now. */
  void follow(String id, double now) {
    close();
    if (id.isEmpty()) {
      return;
    }
    heartbeat = nt.getDoubleTopic(SlothTuneTopics.CLIENT + id + "/Heartbeat").subscribe(Double.NaN);
    held = nt.getBooleanTopic(SlothTuneTopics.CLIENT + id + "/Deadman").subscribe(false);
    lastValue = heartbeat.get();
    lastS = now;
  }

  void update(double now) {
    if (heartbeat == null) {
      return;
    }
    double v = heartbeat.get();
    if (Double.isFinite(v) && Double.compare(v, lastValue) != 0) {
      lastValue = v;
      lastS = now;
    }
  }

  /** Whether a test is following one laptop; false between tests, and for an older Sloth Tune's. */
  boolean known() {
    return heartbeat != null;
  }

  double ageS(double now) {
    return now - lastS;
  }

  boolean held() {
    return held != null && held.get();
  }

  @Override
  public void close() {
    if (heartbeat != null) {
      heartbeat.close();
      held.close();
    }
    heartbeat = null;
    held = null;
    lastValue = Double.NaN;
    lastS = Double.NEGATIVE_INFINITY;
  }
}
