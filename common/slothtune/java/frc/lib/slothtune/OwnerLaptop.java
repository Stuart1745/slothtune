package frc.lib.slothtune;

import edu.wpi.first.networktables.BooleanSubscriber;
import edu.wpi.first.networktables.DoubleSubscriber;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.Topic;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.BooleanSupplier;

/**
 * Decision 593: the laptop that started the running test. Every laptop writes the one shared heartbeat
 * and Hold to run, so with two on the robot, one that dropped off the network looked alive for as long
 * as the other was there: its test ran on with nobody holding. Each laptop also writes its own pair,
 * under an id it sends with the command, and a running test listens to that pair alone.
 *
 * <p>A command line has no Hold to run button: a person holds the page's, often on the same laptop. So a
 * test it starts takes any page's hold, each only while that page's own heartbeat moves (decision 595).
 *
 * <p>An older Sloth Tune sends no id: its tests follow the shared pair, as before.
 */
final class OwnerLaptop implements AutoCloseable {
  /** How often a command line's test looks for pages that have connected since. */
  private static final double LOOK_S = 0.25;

  /** One laptop's heartbeat and Hold to run. */
  private static final class Pair {
    final DoubleSubscriber heartbeat;
    final BooleanSubscriber held;
    double lastValue;
    double lastS;

    Pair(NetworkTableInstance nt, String id, double lastS) {
      heartbeat = nt.getDoubleTopic(SlothTuneTopics.CLIENT + id + "/Heartbeat").subscribe(Double.NaN);
      held = nt.getBooleanTopic(SlothTuneTopics.CLIENT + id + "/Deadman").subscribe(false);
      lastValue = heartbeat.get();
      this.lastS = lastS;
    }

    void update(double now) {
      double v = heartbeat.get();
      if (Double.isFinite(v) && Double.compare(v, lastValue) != 0) {
        lastValue = v;
        lastS = now;
      }
    }

    void close() {
      heartbeat.close();
      held.close();
    }
  }

  private final NetworkTableInstance nt;
  private final Map<String, Pair> pages = new LinkedHashMap<>();
  private String handled = "";
  private Pair owner;
  /** The owner is a page, with a Hold to run of its own; remembered, so none other counts once it drops. */
  private boolean ownerIsPage;
  private double lookedS = Double.NEGATIVE_INFINITY;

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
    owner = new Pair(nt, id, now);
    update(now);
  }

  void update(double now) {
    if (owner == null) {
      return;
    }
    owner.update(now);
    ownerIsPage |= owner.held.exists();
    if (!ownerIsPage && now - lookedS >= LOOK_S) {
      lookedS = now;
      for (Topic t : nt.getTopics(SlothTuneTopics.CLIENT)) {
        String[] parts = t.getName().substring(SlothTuneTopics.CLIENT.length()).split("/", -1);
        if (parts.length == 2 && parts[1].equals("Deadman")) {
          // Not there until its heartbeat is seen to move: one left by a page that is gone never does.
          pages.computeIfAbsent(parts[0], id -> new Pair(nt, id, Double.NEGATIVE_INFINITY));
        }
      }
    }
    for (Pair p : pages.values()) {
      p.update(now);
    }
  }

  /** Whether a test is following one laptop; false between tests, and for an older Sloth Tune's. */
  boolean known() {
    return owner != null;
  }

  double ageS(double now) {
    return owner == null ? Double.POSITIVE_INFINITY : now - owner.lastS;
  }

  /**
   * Whether a person holds Hold to run for this test: on the page that started it; for a command line's
   * test, on any page that is there.
   *
   * @param shared the value every laptop writes, for a page too old to have its own
   */
  boolean held(double now, double timeoutS, BooleanSupplier shared) {
    if (owner == null) {
      return false;
    }
    if (ownerIsPage) {
      return owner.held.get() && ageS(now) < timeoutS;
    }
    if (pages.isEmpty()) {
      return shared.getAsBoolean() && ageS(now) < timeoutS;
    }
    for (Pair p : pages.values()) {
      if (p.held.get() && now - p.lastS < timeoutS) {
        return true;
      }
    }
    return false;
  }

  @Override
  public void close() {
    if (owner != null) {
      owner.close();
    }
    owner = null;
    ownerIsPage = false;
    pages.values().forEach(Pair::close);
    pages.clear();
    lookedS = Double.NEGATIVE_INFINITY;
  }
}
