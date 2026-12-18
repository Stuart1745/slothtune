package frc.lib.slothtune;

import edu.wpi.first.networktables.DoublePublisher;
import edu.wpi.first.networktables.IntegerPublisher;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringArrayPublisher;
import edu.wpi.first.networktables.StringPublisher;
import edu.wpi.first.networktables.StringSubscriber;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Which battery is in, picked by the drive team.
 *
 * <p>Batteries are swapped with the robot off, so every boot may be a different battery: the pick
 * starts empty, a dashboard alert asks for it, and the drive team picks the number written on the
 * battery - from the "Battery" drop-down on the Driver Station dashboard (Elastic and Shuffleboard
 * show it as one), or the big buttons in the laptop's Live tab. From then on every test run and
 * the match log carry it, so the laptop can follow each battery's sag over the season and name the
 * tired one before it browns out a match.
 *
 * <p>It is published as the same topics WPILib's {@code SendableChooser} uses, so it needs no
 * SmartDashboard (gone in WPILib 2027). A dashboard that reconnects sends back the pick it had
 * before - including one already connected when the robot code starts. After a fresh power-on that
 * pick is the battery from before the swap, so until the first pick of this power-on, a pick arriving
 * within {@link #RESTORE_WINDOW_S} of a dashboard connecting is cleared and the drive team picks
 * again. (After that first pick a new connection, which every laptop command is, never blanks it.)
 * After a code restart (a redeploy, the roboRIO still powered) it is the same battery, and the
 * restored pick is kept.
 *
 * <p>The resting voltage is the bus voltage once the robot has been disabled for {@link
 * #REST_SETTLE_S}: at the pick when it already has been, otherwise as soon as it has, with no second
 * pick (a dashboard doesn't send a pick of the number it already shows).
 *
 * <p>Each battery's grade comes from the laptop, saved into {@code slothtune.json} and deployed;
 * the order batteries were picked in is kept on the roboRIO across power-ons. From those it names
 * the battery to put in next, as the laptop's Battery tab does: never the one in now, a borrowed or
 * a retired one; good before practice before not yet measured; then the one picked longest ago,
 * the likeliest to be charged and cool.
 *
 * <p>Decision 340 (Stuart 12-18: "I want the battery before a match to be fresh"): FRESH is fully
 * charged and rested ({@link #CHARGED_V} or more at rest) and not used since. The robot can't see the
 * charger, so it keeps, per battery and across power-ons, what it was used for since the last time
 * it read charged at a pick: its enabled time, and whether that was in a match (the FMS attached).
 * A battery that ran a match, or {@link #USED_S} or more of driving, since it last read charged isn't
 * fresh, whatever it reads now; a pick that reads charged again starts it over. The verdict goes on
 * {@link SlothTuneTopics#BATTERY_FRESH} and into the check line Elastic shows.
 */
final class BatteryPicker {
  static final double RESTORE_WINDOW_S = 3.0;
  /** Disabled this long, the battery has recovered from the last load enough to read at rest. */
  static final double REST_SETTLE_S = 2.0;
  /** Robot code starting this soon after the roboRIO powered up counts as a fresh power-on. */
  static final double FRESH_POWER_ON_S = 120.0;
  static final List<String> DEFAULT_ROSTER = numbers(12);
  static final String BORROWED = "Borrowed";
  /**
   * Resting voltage of a fully charged ES17-12 as the robot reads it (battery.py REST_FULL_V): a full,
   * rested AGM is 12.8 to 13.0 V on a meter, and the robot reads it a few hundredths lower with its
   * own few amps drawn through the leads. One match leaves about 12.5 to 12.65 V once rested. Under
   * CHARGE_IT_V, WPILib says charge it before a match (battery.py REST_LOW_V).
   */
  static final double CHARGED_V = 12.8;
  static final double CHARGE_IT_V = 12.5;
  /** Enabled this long on a battery since it last read charged, it is used: not fresh (battery.py FRESH_USE_S). */
  static final double USED_S = 60.0;
  /** The verdict when the battery in is fresh ({@link SlothTuneTopics#BATTERY_FRESH}). */
  static final String FRESH = "fresh";
  /**
   * The longest check line this can send ("Battery 2025-12: 12.71 V at rest, NOT FRESH: not fully
   * charged - RETIRE it: it sagged hard - swap for 2025-10" is 109): elastic.py sizes the widget for it.
   */
  static final int CHECK_MAX_CHARS = 112;

  private final List<String> roster;
  private final Map<String, String> grades;
  private final Path useLog;
  /** Battery id to the order it was last picked in (higher is more recent), across power-ons. */
  private final Map<String, Long> lastPicked = new LinkedHashMap<>();
  /** Battery id to its enabled seconds since it last read charged, across power-ons. */
  private final Map<String, Double> usedS = new LinkedHashMap<>();
  /** Batteries enabled with the FMS attached (a match) since they last read charged. */
  private final java.util.Set<String> inMatch = new java.util.LinkedHashSet<>();
  private final StringPublisher next;
  private final StringSubscriber selected;
  private final StringPublisher clearSelected;
  private final StringPublisher active;
  // Decision 337: the 2027 chooser's topics beside 2026's (SlothTuneTopics).
  private final StringSubscriber selectedTune;
  private final StringPublisher clearSelectedTune;
  private final StringPublisher activeValue;
  private final StringPublisher id;
  private final DoublePublisher restVolts;
  private final StringPublisher check;
  private final StringPublisher fresh;
  // Held so they stay published for the life of the robot program.
  private final StringPublisher type;
  private final IntegerPublisher instance;
  private final StringArrayPublisher options;
  private final StringPublisher defaultPick;

  private String current = "";
  private String lastSeen = "";
  private String lastSeenTune = "";
  private int dashboards = 0;
  private final boolean freshPowerOn;
  private double ignoreUntilS = Double.NEGATIVE_INFINITY;
  private double disabledSinceS = Double.NaN;
  private double rest = Double.NaN;
  private double lastNowS = Double.NaN;
  private boolean wasEnabled = false;
  // This pick's own use: a charged reading after the pick forgets only what came before it.
  private double usedSincePickS = 0;
  private boolean matchSincePick = false;

  BatteryPicker(NetworkTableInstance nt, List<String> roster) {
    this(nt, roster, true);
  }

  BatteryPicker(NetworkTableInstance nt, List<String> roster, boolean freshPowerOn) {
    this(nt, roster, freshPowerOn, Map.of(), null);
  }

  /**
   * @param freshPowerOn true when the roboRIO has just powered up (a battery may have been swapped);
   *     false when only the robot code restarted
   * @param grades battery id to "good", "practice" or "retire", from the laptop's measurements
   * @param useLog where the order of picks is kept across power-ons, or null to keep it in memory
   */
  BatteryPicker(NetworkTableInstance nt, List<String> roster, boolean freshPowerOn,
      Map<String, String> grades, Path useLog) {
    this.freshPowerOn = freshPowerOn;
    this.grades = grades == null ? Map.of() : Map.copyOf(grades);
    this.useLog = useLog;
    readUseLog();
    this.roster = roster == null || roster.isEmpty() ? DEFAULT_ROSTER : List.copyOf(roster);
    String t = SlothTuneTopics.BATTERY_CHOOSER;
    type = nt.getStringTopic(t + ".type").publish();
    type.set("String Chooser");
    instance = nt.getIntegerTopic(t + ".instance").publish();
    instance.set(0);
    options = nt.getStringArrayTopic(SlothTuneTopics.BATTERY_OPTIONS).publish();
    // "Borrowed" for a battery without a team number, so the drive team never has to guess one.
    List<String> choices = new ArrayList<>(this.roster);
    if (!choices.contains(BORROWED)) {
      choices.add(BORROWED);
    }
    options.set(choices.toArray(new String[0]));
    defaultPick = nt.getStringTopic(t + "default").publish();
    defaultPick.set("");
    active = nt.getStringTopic(SlothTuneTopics.BATTERY_ACTIVE).publish();
    active.set("");
    selected = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED).subscribe("");
    clearSelected = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED).publish();
    activeValue = nt.getStringTopic(SlothTuneTopics.BATTERY_ACTIVE_VALUE).publish();
    activeValue.set("");
    selectedTune = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED_TUNE).subscribe("");
    clearSelectedTune = nt.getStringTopic(SlothTuneTopics.BATTERY_SELECTED_TUNE).publish();
    id = nt.getStringTopic(SlothTuneTopics.BATTERY_ID).publish();
    id.set("");
    restVolts = nt.getDoubleTopic(SlothTuneTopics.BATTERY_REST_VOLTS).publish();
    restVolts.set(Double.NaN);
    check = nt.getStringTopic(SlothTuneTopics.BATTERY_CHECK).publish();
    fresh = nt.getStringTopic(SlothTuneTopics.BATTERY_FRESH).publish();
    next = nt.getStringTopic(SlothTuneTopics.BATTERY_NEXT).publish();
    publishCheck();
  }

  /** The battery to put in next, or "" when every other one is in use, borrowed or retired. */
  String next() {
    String best = "";
    int bestRank = Integer.MAX_VALUE;
    long bestPicked = Long.MAX_VALUE;
    for (String id : roster) {
      String g = grades.get(id);
      if (id.equals(current) || id.equals(BORROWED) || "retire".equals(g)) {
        continue;
      }
      // Grade first; then one not used since it last read charged (decision 340: prefer a fresh one),
      // then the one picked longest ago, the longest on the charger.
      int rank = ("good".equals(g) ? 0 : "practice".equals(g) ? 1 : 2) * 2 + (used(id) ? 1 : 0);
      long picked = lastPicked.getOrDefault(id, -1L); // never picked here: as rested as any
      if (rank < bestRank || (rank == bestRank && picked < bestPicked)) {
        best = id;
        bestRank = rank;
        bestPicked = picked;
      }
    }
    return best;
  }

  /** What the grade adds to the check line. */
  static String gradeText(String grade) {
    return grade == null ? "" : switch (grade) {
      case "practice" -> " \u00b7 practice only";
      case "retire" -> " \u00b7 RETIRE it: it sagged hard";
      default -> "";
    };
  }

  /** Whether this battery ran a match or {@link #USED_S} of driving since it last read charged. */
  boolean used(String id) {
    return inMatch.contains(id) || usedS.getOrDefault(id, 0.0) >= USED_S;
  }

  /**
   * Decision 340: {@link #FRESH}, why the battery isn't ("in a match since charged", "used 3 min since
   * charged", "not fully charged", "CHARGE IT"), or "" until its resting voltage is read.
   */
  static String freshness(double rest, double usedSeconds, boolean match) {
    if (match) {
      return "in a match since charged";
    }
    if (usedSeconds >= USED_S) {
      return String.format("used %.0f min since charged", Math.max(1.0, Math.floor(usedSeconds / 60.0)));
    }
    if (!Double.isFinite(rest)) {
      return "";
    }
    return rest < CHARGE_IT_V ? "CHARGE IT" : rest < CHARGED_V ? "not fully charged" : FRESH;
  }

  /** The check line with the battery's grade and the one to use next. */
  static String checkText(String battery, double rest, String grade, String nextId) {
    return checkText(battery, rest, 0.0, false, grade, nextId);
  }

  /**
   * The drive team's one line, as Elastic shows it: which battery, FRESH or NOT FRESH and why, its
   * grade, and the battery to swap in (or to use next).
   */
  static String checkText(String battery, double rest, double usedSeconds, boolean match, String grade,
      String nextId) {
    String n = nextId == null || nextId.isEmpty() ? "" : nextId;
    if (battery.isEmpty()) {
      return "Pick the battery number" + (n.isEmpty() ? "" : " (next to use: " + n + ")");
    }
    String f = freshness(rest, usedSeconds, match);
    String head = "Battery " + battery + ": ";
    if (f.isEmpty()) {
      return head + "resting voltage read once the robot is disabled" + gradeText(grade)
          + (n.isEmpty() ? "" : " \u00b7 next: " + n);
    }
    // After use the voltage read at the pick is out of date: leave it off.
    boolean usedNow = match || usedSeconds >= USED_S;
    String volts = Double.isFinite(rest) && !usedNow ? String.format("%.2f V at rest, ", rest) : "";
    if (FRESH.equals(f)) {
      return head + volts + "FRESH" + gradeText(grade) + (n.isEmpty() ? "" : " \u00b7 next: " + n);
    }
    return head + volts + "NOT FRESH: " + f + gradeText(grade) + (n.isEmpty() ? "" : " \u00b7 swap for " + n);
  }

  private void publishCheck() {
    String n = next();
    next.set(n);
    double u = current.isEmpty() ? 0 : usedS.getOrDefault(current, 0.0);
    boolean m = !current.isEmpty() && inMatch.contains(current);
    fresh.set(current.isEmpty() ? "" : freshness(rest, u, m));
    check.set(checkText(current, rest, u, m, grades.get(current), n));
  }

  private void readUseLog() {
    if (useLog == null || !Files.exists(useLog)) {
      return;
    }
    try {
      for (String line : Files.readAllLines(useLog, StandardCharsets.UTF_8)) {
        if (line.startsWith("#")) {
          continue;
        }
        // "id=seq", and from decision 340 ";used=seconds;match=1" after it.
        String[] parts = line.split(";", -1);   // -1 keeps empty fields: the loop skips them
        int eq = parts[0].lastIndexOf('=');
        if (eq > 0) {
          String bid = parts[0].substring(0, eq).trim();
          try {
            lastPicked.put(bid, Long.parseLong(parts[0].substring(eq + 1).trim()));
            for (int i = 1; i < parts.length; i++) {
              String p = parts[i].trim();
              if (p.startsWith("used=")) {
                usedS.put(bid, Double.parseDouble(p.substring(5)));
              } else if (p.equals("match=1")) {
                inMatch.add(bid);
              }
            }
          } catch (NumberFormatException e) {
            // a damaged line is a battery with no record, nothing worse
          }
        }
      }
    } catch (IOException e) {
      // no record: every battery is as rested as any
    }
  }

  private void recordPick(String id) {
    long seq = lastPicked.values().stream().mapToLong(Long::longValue).max().orElse(0) + 1;
    lastPicked.remove(id);
    lastPicked.put(id, seq);
    saveUseLog();
  }

  private void saveUseLog() {
    if (useLog == null) {
      return;
    }
    StringBuilder sb = new StringBuilder("# Order batteries were picked in, and their use since each last read charged "
        + "(slothtune). Safe to delete.\n");
    lastPicked.forEach((k, v) -> {
      sb.append(k).append('=').append(v);
      double u = usedS.getOrDefault(k, 0.0);
      if (u > 0) {
        sb.append(";used=").append(String.format(java.util.Locale.ROOT, "%.1f", u));
      }
      if (inMatch.contains(k)) {
        sb.append(";match=1");
      }
      sb.append('\n');
    });
    try {
      Files.createDirectories(useLog.toAbsolutePath().getParent());
      Files.writeString(useLog, sb.toString(), StandardCharsets.UTF_8);
    } catch (IOException e) {
      // The next-battery choice falls back to this boot's picks; nothing else depends on it.
    }
  }

  /** The drive team's one line: which battery, its resting voltage, and whether it is fresh. */
  static String checkText(String battery, double rest) {
    return checkText(battery, rest, 0.0, false, null, "");
  }

  /** A resting voltage read for the battery in: a charged one starts its use over (decision 340). */
  private void restRead(double volts) {
    rest = volts;
    restVolts.set(rest);
    if (rest >= CHARGED_V) {
      usedS.put(current, usedSincePickS);
      if (matchSincePick) {
        inMatch.add(current);
      } else {
        inMatch.remove(current);
      }
      saveUseLog();
    }
    publishCheck();
  }

  /** Enabled time on the battery in: counted toward its use; kept when the robot disables. */
  private void countUse(double nowS, boolean disabled, boolean fms) {
    double dt = nowS - lastNowS;
    lastNowS = nowS;
    boolean enabled = !disabled;
    if (current.isEmpty()) {
      wasEnabled = enabled;
      return;
    }
    if (enabled && wasEnabled && dt > 0 && dt <= 1.0) {
      boolean before = used(current);
      usedS.merge(current, dt, Double::sum);
      usedSincePickS += dt;
      if (fms) {
        inMatch.add(current);
        matchSincePick = true;
      }
      if (used(current) != before) {
        saveUseLog();
        publishCheck();
      }
    }
    if (wasEnabled && !enabled) {
      saveUseLog();
      publishCheck();
    }
    wasEnabled = enabled;
  }

  /** {@link #update(double, int, double, boolean, boolean)} without the FMS: not a match. */
  String update(double nowS, int dashboards, double busVolts, boolean disabled) {
    return update(nowS, dashboards, busVolts, disabled, false);
  }

  /**
   * Once per robot loop.
   *
   * @param dashboards how many NetworkTables clients are connected now
   * @param busVolts the battery voltage now, kept as its resting voltage if the robot is disabled
   * @param fms whether the FMS is attached: enabled time with it counts as a match
   * @return the battery picked since boot, or "" until someone picks
   */
  String update(double nowS, int dashboards, double busVolts, boolean disabled, boolean fms) {
    countUse(nowS, disabled, fms);
    // A dashboard appearing (including one already there at the first loop) may put back its old pick.
    if (dashboards > this.dashboards && current.isEmpty()) {
      ignoreUntilS = nowS + RESTORE_WINDOW_S;
    }
    this.dashboards = dashboards;
    if (!disabled) {
      disabledSinceS = Double.NaN;
    } else if (Double.isNaN(disabledSinceS)) {
      disabledSinceS = nowS;
    }
    boolean atRest = disabled && nowS - disabledSinceS >= REST_SETTLE_S && Double.isFinite(busVolts) && busVolts > 1;
    if (!current.isEmpty() && Double.isNaN(rest) && atRest) {
      // Picked while enabled (or just after): read it now that it has rested.
      restRead(busVolts);
    }
    // A pick from Elastic 2026 (selected) or 2027 (selected/tune), whichever changed.
    String s = selected.get();
    s = s == null ? "" : s.trim();
    boolean tune = false;
    if (s.equals(lastSeen)) {
      String u = selectedTune.get();
      u = u == null ? "" : u.trim();
      if (u.equals(lastSeenTune)) {
        return current;
      }
      lastSeenTune = u;
      s = u;
      tune = true;
    } else {
      lastSeen = s;
    }
    if (s.isEmpty() || s.equals(current)) {
      return current;
    }
    if (nowS < ignoreUntilS && freshPowerOn) {
      // A dashboard putting back what it had before this power-on: clear it so the next pick, even
      // of the same number, is a change the robot sees.
      if (tune) {
        clearSelectedTune.set("");
        lastSeenTune = "";
      } else {
        clearSelected.set("");
        lastSeen = "";
      }
      return current;
    }
    current = s;
    id.set(s);
    active.set(s);
    activeValue.set(s);
    usedSincePickS = 0;
    matchSincePick = false;
    wasEnabled = !disabled;
    recordPick(s);
    if (atRest) {
      restRead(busVolts);
    } else {
      rest = Double.NaN;
      restVolts.set(rest);
      publishCheck();
    }
    return current;
  }

  String current() {
    return current;
  }

  List<String> roster() {
    return roster;
  }

  private static List<String> numbers(int n) {
    List<String> out = new ArrayList<>();
    for (int i = 1; i <= n; i++) {
      out.add(Integer.toString(i));
    }
    return List.copyOf(out);
  }
}
