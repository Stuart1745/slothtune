package frc.lib.slothtune;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Decision 321 (Stuart 12-18, from DogLog's FaultLogger): every Robot Health alert the robot raises,
 * counted for the match log, so After the match can say when each began, how many times, and whether
 * it is getting worse from match to match.
 *
 * <ul>
 *   <li>{@code SlothTune/Faults/Counts/<key>}: how many times that fault began since the code started.
 *       A fault that shows "it happened N times" (a dropout, a reboot, a swerve check) passes N, so
 *       each new episode counts even though its line stays up; any other fault counts each time it
 *       goes from off to on.
 *   <li>{@code SlothTune/Faults/Seen}: every fault seen since the code started, in the order first seen.
 *   <li>{@code SlothTune/Faults/Active}: the faults showing now.
 * </ul>
 *
 * <p>Each is written only when it changes, so a quiet loop costs a map lookup per alert and nothing
 * more. Runs on the main loop only: {@link DashboardAlerts} feeds it, {@link AkLogging} drains it.
 */
final class FaultLog {
  /** Takes what changed: a count, then the lists when either changed. */
  interface Sink {
    void count(String key, int count);

    void lists(String[] seen, String[] active);
  }

  private static final class Fault {
    int count;
    int written = -1;
    boolean active;
  }

  private final Map<String, Fault> faults = new HashMap<>();
  private final Set<String> seen = new LinkedHashSet<>();
  private final Map<String, Boolean> activeOrder = new LinkedHashMap<>();
  private boolean listsChanged;
  private boolean countsChanged;

  /** A fault that is on or off, counted each time it turns on. */
  void set(String key, boolean active) {
    set(key, active, -1);
  }

  /**
   * @param episodes how many times it has happened, when the fault keeps its own count (a dropout
   *     count, a swerve check's episodes); below 0 when it doesn't, and each off-to-on edge counts
   */
  void set(String key, boolean active, int episodes) {
    Fault f = faults.get(key);
    if (f == null) {
      if (!active) {
        return;  // never on: nothing to log, and no entry made for it
      }
      f = new Fault();
      faults.put(key, f);
    }
    int before = f.count;
    if (active && !f.active) {
      if (episodes < 0) {
        f.count++;
      }
      f.active = true;
      activeOrder.put(key, Boolean.TRUE);
      seen.add(key);
      listsChanged = true;
    } else if (!active && f.active) {
      f.active = false;
      activeOrder.remove(key);
      listsChanged = true;
    }
    if (episodes >= 0 && active) {
      f.count = Math.max(f.count, Math.max(1, episodes));
    }
    if (f.count != before) {
      countsChanged = true;
    }
  }

  /** Whether anything changed since the last {@link #drain}. */
  boolean dirty() {
    return countsChanged || listsChanged;
  }

  /** How many times a fault began; 0 if never. */
  int count(String key) {
    Fault f = faults.get(key);
    return f == null ? 0 : f.count;
  }

  List<String> active() {
    return new ArrayList<>(activeOrder.keySet());
  }

  List<String> seen() {
    return new ArrayList<>(seen);
  }

  /** Hands what changed since the last call to {@code sink}, and nothing when nothing did. */
  void drain(Sink sink) {
    if (countsChanged) {
      countsChanged = false;
      for (Map.Entry<String, Fault> e : faults.entrySet()) {
        Fault f = e.getValue();
        if (f.count != f.written) {
          f.written = f.count;
          sink.count(e.getKey(), f.count);
        }
      }
    }
    if (listsChanged) {
      listsChanged = false;
      sink.lists(seen.toArray(new String[0]), activeOrder.keySet().toArray(new String[0]));
    }
  }
}
