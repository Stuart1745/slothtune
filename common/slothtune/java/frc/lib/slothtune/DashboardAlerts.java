package frc.lib.slothtune;

import edu.wpi.first.wpilibj.Alert;
import edu.wpi.first.wpilibj.Alert.AlertType;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

/**
 * Robot health on the Driver Station dashboard: WPILib Alerts in the group "Robot Health", which
 * Elastic and Shuffleboard both show as a list with red (error), yellow (warning) and info marks.
 * Glanceable mid-match; the laptop's Wiring tab says where to look.
 *
 * <p>The rule the drive team can trust: <b>red means broken now</b> - fix it before queuing.
 * Yellow is something that happened (a dropout, a reboot, a motor that overheated and has cooled)
 * or something to watch; it stays up with its count until the robot code restarts, so the team
 * sees after a match what happened during it. Info is for a programmer. Every line ends with what
 * to do.
 *
 * <p>An alert's color can't change once it is shown, so each severity has its own alert. And a
 * battery dip or a CAN glitch hits most motors at once: that becomes one line naming the shared
 * cause instead of one line per motor with the cause at the bottom.
 *
 * <p>Decision 333: a red line that newly comes on also pops up on Elastic ({@link ElasticNotifier}),
 * once per line per 30 s.
 */
final class DashboardAlerts {
  static final String GROUP = "Robot Health";
  private final Map<String, Alert> alerts = new HashMap<>();
  private final boolean live;
  /** What is showing now, key to "kError: text", for tests and the log. */
  final Map<String, String> showing = new TreeMap<>();
  /** Where each motor is wired, so a line can say where to look. */
  private WiringMap wiring = WiringMap.NONE;
  /** The robot's checks as last drawn ({@link ModuleWatch#changes}). */
  private int watchSeen = -1;
  /** Every CAN cut line shown since the code started: one that no longer applies is taken down. */
  private final Set<String> cutKeys = new HashSet<>();
  /**
   * Decision 321: every red and yellow line counted for the match log (info lines are for a
   * programmer; the battery question and the driver's heat override are not faults).
   */
  final FaultLog faults = new FaultLog();
  private static final Set<String> NOT_FAULTS = Set.of("battery", "override");
  /** Decision 333: new red lines pop up on Elastic. */
  final ElasticNotifier popups;

  /** @param popups where new red lines pop up: Elastic on a real robot */
  DashboardAlerts(ElasticNotifier popups) {
    this(true, popups);
  }

  /** @param live false in tests: record what would show without creating WPILib Alerts or pop-ups */
  DashboardAlerts(boolean live) {
    this(live, ElasticNotifier.recordOnly(() -> 0.0));
  }

  DashboardAlerts(boolean live, ElasticNotifier popups) {
    this.live = live;
    this.popups = popups;
  }

  private void set(String key, AlertType type, boolean on, String text) {
    set(key, type, on, text, -1);
  }

  /**
   * @param episodes how many times it has happened, for a line that stays up with its count ("dropped
   *     off the CAN bus 3 times"): the match log counts each new one. Below 0 for a line that is
   *     simply on or off.
   */
  private void set(String key, AlertType type, boolean on, String text, int episodes) {
    if (type != AlertType.kInfo && !NOT_FAULTS.contains(key)) {
      faults.set(key, on, episodes);
    }
    if (on) {
      if (showing.put(key, type.name() + ": " + text) == null) {
        popups.raised(key, level(type), text);
      }
    } else {
      showing.remove(key);
    }
    if (!live) {
      return;
    }
    Alert a = alerts.get(key);
    if (a == null) {
      if (!on) {
        return;
      }
      a = new Alert(GROUP, text, type);
      alerts.put(key, a);
    }
    a.setText(text);
    a.set(on);
  }

  private static ElasticNotifier.Level level(AlertType type) {
    return switch (type) {
      case kError -> ElasticNotifier.Level.ERROR;
      case kWarning -> ElasticNotifier.Level.WARNING;
      default -> ElasticNotifier.Level.INFO;
    };
  }

  void setWiring(WiringMap wiring) {
    this.wiring = wiring == null ? WiringMap.NONE : wiring;
  }

  /** Red while slothtune.json switches protection off: nothing else on the robot would say so. */
  /**
   * The robot's own checks (ModuleWatch): yellow while one is happening and afterwards with its
   * count, like every other "it happened" line, so the drive team sees it after the match. Only the
   * checks a drive team acts on ({@link ModuleWatch.Rule#shows}). A check most modules have raised
   * is one line naming the shared cause, not a line per module. Redrawn only when a check starts,
   * stops or counts, so a quiet loop builds no text.
   */
  void modules(ModuleWatch w) {
    if (w.changes() == watchSeen) {
      return;
    }
    watchSeen = w.changes();
    boolean guarded = w.guarded();
    int n = w.moduleCount();
    for (ModuleWatch.Rule r : ModuleWatch.RULES) {
      if (r.scope != ModuleWatch.Scope.MODULE) {
        continue;
      }
      int hit = 0;
      int total = 0;
      StringBuilder who = new StringBuilder();
      for (int m = 0; m < n; m++) {
        ModuleWatch.Flag f = w.flag(m, r);
        if (f.count > 0) {
          who.append(hit++ > 0 ? ", " : "").append(f.module);
          total += f.count;
        }
      }
      boolean flood = n >= 4 && hit * 2 > n;
      set("watch/modules/" + r.key, AlertType.kWarning, r.shows(guarded) && flood, hit + " modules (" + who
          + "): " + r.what + ", " + times(total) + " in all this session. Several at once point at"
          + " something they share (the battery, the CAN bus, the code's settings) before any one"
          + " module. " + r.look, total);
      for (int m = 0; m < n; m++) {
        ModuleWatch.Flag f = w.flag(m, r);
        set("watch/" + f.module + "/" + r.key, AlertType.kWarning, r.shows(guarded) && !flood && f.count > 0,
            watchLine(f), f.count);
      }
    }
    for (ModuleWatch.Flag f : w.flags()) {
      if (f.rule.scope != ModuleWatch.Scope.MODULE) {
        set("watch/" + (f.module.isEmpty() ? "robot" : f.module) + "/" + f.rule.key, AlertType.kWarning,
            f.rule.shows(guarded) && f.count > 0, watchLine(f), f.count);
      }
    }
  }

  private static String watchLine(ModuleWatch.Flag f) {
    String detail = f.active ? f.detail() : "";
    return f.label() + ": " + f.rule.what + (f.active ? " now" + (detail.isEmpty() ? "" : " (" + detail + ")") : "")
        + ", " + times(f.count) + " this session. " + f.rule.look;
  }

  void protectionOff(boolean guardOff, boolean policyOff) {
    set("protection", AlertType.kError, guardOff || policyOff,
        (guardOff ? "Motor heat and stall protection is OFF" : "The team's current limits are NOT enforced")
            + " (slothtune.json): turn it back on before a match");
  }

  /** Asks which battery is in until someone picks one (each boot may be a new battery). */
  void battery(String id) {
    set("battery", AlertType.kWarning, id == null || id.isEmpty(),
        "Which battery is in? Pick its number under Battery.");
  }

  /**
   * One CAN bus, port 0: a roboRIO, or a robot with no wiring map.
   *
   * @param can {@code {utilization 0-1, busOffCount, txFullCount, receiveErrors, transmitErrors,
   *     loopsWithErrors}}, or empty if unknown
   * @param overrideS seconds left on the driver's thermal override, 0 when off
   */
  void update(List<MotorGuard.Motor> motors, double[] can, double overrideS) {
    update(motors, Map.of(0, can), overrideS);
  }

  /**
   * @param canByPort each bus's counters, as {@link #update(List, double[], double)} takes them, by
   *     the robot controller's port it is plugged into (decision 274: SystemCore's S0-S4 as 0-4)
   * @param overrideS seconds left on the driver's thermal override, 0 when off
   */
  void update(List<MotorGuard.Motor> motors, Map<Integer, double[]> canByPort, double overrideS) {
    // Decisions 271, 274 and 275: each bus on its own. Devices silent together on one bus are one red
    // line about the cut before them, not a line each; devices that keep dropping together are one
    // yellow line about the cable before them (a nicked or half-cut wire when the bus sees errors).
    List<Group> groups = groups(motors);
    boolean many = groups.size() > 1;
    Set<String> grouped = new HashSet<>();
    Set<String> cutNow = new HashSet<>();
    for (Group g : groups) {
      double[] can = canByPort.getOrDefault(g.port, new double[0]);
      cuts(g, many, can.length >= 6 ? (int) can[5] : 0, grouped, cutNow);
      canLines(g, many, can);
    }
    for (String k : cutKeys) {
      if (!cutNow.contains(k)) {
        set(k, AlertType.kWarning, false, "");
      }
    }
    cutKeys.addAll(cutNow);
    List<MotorGuard.Motor> rest = motors.stream().filter(m -> !grouped.contains(m.name)).toList();
    int n = motors.size();
    long browned = motors.stream().filter(m -> m.brownouts() > 0).count();
    long dropped = rest.stream().filter(m -> m.present() && m.dropouts() > 0).count();
    boolean brownFlood = n >= 4 && browned * 2 > n;
    boolean dropFlood = n >= 4 && dropped * 2 > n;
    set("flood/brownouts", AlertType.kWarning, brownFlood, browned + " motors saw low voltage at the same"
        + " time: the battery or its leads, not the motors. Check the battery and the main breaker.");
    set("flood/drops", AlertType.kWarning, dropFlood, dropped + " motors dropped off the CAN bus: the"
        + " CAN chain itself. Check the termination and the plugs nearest the roboRIO.");
    // Decision 270 (12-07, a cut cable to the module on CAN 1 and 2): every controller of one swerve
    // module off the bus together is one red line naming the module and the cable to it, not a line
    // per controller each pointing at its own power.
    Map<String, List<MotorGuard.Motor>> modules = new TreeMap<>();
    for (MotorGuard.Motor m : motors) {
      String mod = moduleOf(m.name);
      if (mod != null) {
        modules.computeIfAbsent(mod, k -> new ArrayList<>()).add(m);
      }
    }
    for (Map.Entry<String, List<MotorGuard.Motor>> e : modules.entrySet()) {
      List<MotorGuard.Motor> ms = e.getValue();
      // A module inside a bigger cut is that cut's line (decision 271), not its own.
      boolean whole = ms.size() >= 2 && ms.stream().noneMatch(m -> grouped.contains(m.name));
      boolean allGone = whole && ms.stream().noneMatch(MotorGuard.Motor::present);
      int drops = ms.get(0).dropouts();
      double first = Double.POSITIVE_INFINITY;
      double last = Double.NEGATIVE_INFINITY;
      boolean same = whole && drops > 0;
      for (MotorGuard.Motor m : ms) {
        same &= m.present() && m.dropouts() == drops;
        first = Math.min(first, m.lastDropS());
        last = Math.max(last, m.lastDropS());
      }
      boolean together = same && last - first <= TOGETHER_S && !dropFlood;
      String who = e.getKey() + " module (" + ids(ms) + ")";
      set("module/" + e.getKey() + "/gone", AlertType.kError, allGone,
          who + " is off the CAN bus now: all its controllers went silent together, so a cable to that"
              + " module is cut, crushed or unplugged. Follow its cable run and reseat its plugs");
      set("module/" + e.getKey() + "/drops", AlertType.kWarning, together,
          who + " dropped off the CAN bus " + times(drops) + ", all its controllers together: wiggle-test"
              + " the cable run to that module", drops);
      if (allGone || together) {
        ms.forEach(m -> grouped.add(m.name));
      }
    }
    for (MotorGuard.Motor m : motors) {
      String who = m.name + (m.canId() >= 0 ? " (CAN " + m.canId() + ")" : "");
      String power = wiring.power(m.name);
      String cable = wiring.can(m.name);
      boolean inModule = grouped.contains(m.name);
      set(m.name + "/gone", AlertType.kError, !m.present() && !inModule,
          who + " is off the CAN bus now: check its power" + power + " and CAN plugs" + cable);
      set(m.name + "/drops", AlertType.kWarning, m.present() && m.dropouts() > 0 && !dropFlood && !inModule,
          who + " dropped off the CAN bus " + times(m.dropouts()) + ": wiggle-test its CAN plugs" + cable, m.dropouts());
      set(m.name + "/resets", AlertType.kWarning, m.resets() > 0,
          who + " lost power and rebooted " + times(m.resets()) + ": check its power leads and breaker" + power,
          m.resets());
      set(m.name + "/brownouts", AlertType.kWarning, m.brownouts() > 0 && !brownFlood,
          who + " got low voltage " + times(m.brownouts()) + ": check its power leads" + power, m.brownouts());
      MotorGuard.Stage s = m.stage();
      set(m.name + "/shutoff", AlertType.kError, s == MotorGuard.Stage.SHUTOFF, m.stalledOff()
          ? who + " stalled and is cut to " + MotorGuard.SHUTOFF_LIMIT_A + " A (" + m.cause() + "): stop"
              + " driving it and clear the jam; it comes back once nothing pushes it"
          : who + " is cut to " + MotorGuard.SHUTOFF_LIMIT_A + " A until it cools (" + m.cause() + ")");
      set(m.name + "/hot", AlertType.kWarning, s == MotorGuard.Stage.DERATE || s == MotorGuard.Stage.WARN,
          s == MotorGuard.Stage.DERATE ? who + " is at half power to cool (" + m.cause() + "): ease off"
              : who + " is getting hot (" + m.cause() + "): ease off");
      boolean cooledOff = s == MotorGuard.Stage.OK && (m.shutoffs() > 0 || m.derates() > 0);
      set(m.name + "/overheated", AlertType.kWarning, cooledOff, who + " overheated this session ("
          + (m.shutoffs() > 0 ? "cut off " + times(m.shutoffs()) : "")
          + (m.shutoffs() > 0 && m.derates() > 0 ? ", " : "")
          + (m.derates() > 0 ? "half power " + times(m.derates()) : "")
          + "): give it less load or more cooling", m.shutoffs() + m.derates());
      set(m.name + "/flags", AlertType.kError, !m.flags().isEmpty() && m.present(), who + ": " + m.flags());
      set(m.name + "/code", AlertType.kInfo, !m.codeIssue().isEmpty() && m.present(),
          who + " " + m.codeIssue() + " (for a programmer)");
      set(m.name + "/history", AlertType.kWarning, !m.history().isEmpty() && m.present(),
          who + ": " + m.history() + ", clear now: watch it");
    }
    // A motor still cut off while the override runs is one it couldn't save: say which, and why.
    List<String> stillOff = new ArrayList<>();
    for (MotorGuard.Motor m : motors) {
      if (m.stage() == MotorGuard.Stage.SHUTOFF) {
        stillOff.add(m.name + (m.stalledOff() ? " (stalled: clear the jam)" : " (too hot to save)"));
      }
    }
    set("override", AlertType.kWarning, overrideS > 0, String.format("Heat override ON, %.0f s left:"
        + " shut-off motors run at half power; stalls still cut out. Back again restarts the 20 s.", overrideS)
        + (stillOff.isEmpty() ? "" : " Still off: " + String.join(", ", stillOff) + "."));
  }

  /** A bus's own counters: shut down, errors, too busy. One bus keeps the keys it always had. */
  private void canLines(Group g, boolean many, double[] can) {
    if (can.length < 5) {
      return;
    }
    String k = many ? "can/" + g.name + "/" : "can/";
    String bus = many ? busWords(g) + " bus" : "CAN bus";
    set(k + "busoff", AlertType.kError, can[1] > 0,
        bus + " shut down " + times((int) can[1]) + ": check termination and every CAN connector", (int) can[1]);
    // The error counters recover in milliseconds; the running count of loops that saw any keeps
    // the alert steady instead of blinking.
    int seen = can.length >= 6 ? (int) can[5] : (can[3] > 0 || can[4] > 0 ? 1 : 0);
    set(k + "errors", AlertType.kWarning, seen > 0,
        bus + " errors in " + seen + " loop" + (seen == 1 ? "" : "s") + ": wiggle-test the CAN chain");
    set(k + "busy", AlertType.kInfo, can[0] > 0.8, String.format("%s %.0f%% busy (too many status"
        + " frames): tell a programmer", bus, 100 * can[0]));
  }

  /** One CAN bus's motors: a bus in the wiring map, or every motor when there is no map. */
  private static final class Group {
    final String name;
    final int port;
    final WiringMap.Bus bus;
    final List<MotorGuard.Motor> motors = new ArrayList<>();

    Group(String name, int port, WiringMap.Bus bus) {
      this.name = name;
      this.port = port;
      this.bus = bus;
    }
  }

  /** Each bus in the map with its motors; a motor the map doesn't list goes with the first. */
  private List<Group> groups(List<MotorGuard.Motor> motors) {
    List<Group> out = new ArrayList<>();
    for (WiringMap.Bus b : wiring.buses()) {
      out.add(new Group(b.name.isEmpty() ? "bus" + out.size() : b.name, b.port, b));
    }
    if (out.isEmpty()) {
      out.add(new Group("", 0, null));
    }
    for (MotorGuard.Motor m : motors) {
      WiringMap.Bus b = wiring.busOf(m.name);
      Group g = out.get(0);
      for (Group x : out) {
        if (x.bus != null && x.bus == b) {
          g = x;
        }
      }
      g.motors.add(m);
    }
    return out;
  }

  /** "CAN", or with several buses "Drive train CAN (yellow cable, port S1)". */
  private String busWords(Group g) {
    if (g.bus == null) {
      return "CAN";
    }
    String called = g.bus.called().replaceAll("(?i)\\s*(CAN)?\\s*(bus)?$", "").trim();
    String color = g.bus.color.isEmpty() ? "" : g.bus.color.replace("lightblue", "light blue") + " cable";
    String port = "SystemCore".equalsIgnoreCase(wiring.controller()) ? "port S" + g.port : "";
    String paren = color.isEmpty() ? port : port.isEmpty() ? color : color + ", " + port;
    return (called.isEmpty() ? g.bus.called() : called) + " CAN" + (paren.isEmpty() ? "" : " (" + paren + ")");
  }

  /**
   * Decisions 271 and 275. Controllers pass CAN through even unpowered, so devices on one bus going
   * silent together are past a cut: one red line. Devices that dropped off together (the same number
   * of times, at the same moments) and came back are past a cable that comes and goes: one yellow
   * line, a nicked or half-cut wire when the bus has seen errors. One whole swerve module alone is
   * decision 270's line about the cable run to that module.
   */
  private void cuts(Group g, boolean many, int errorLoops, Set<String> grouped, Set<String> shown) {
    String words = many ? busWords(g) : "CAN";
    String ctl = wiring.controller();
    List<MotorGuard.Motor> silent = g.motors.stream().filter(m -> !m.present()).toList();
    if (silent.size() >= 2 && together(silent) && !oneModule(silent, g.motors)) {
      String key = "cut/" + g.name + "/now";
      String[] seg = tail(g, silent);
      String line;
      if (silent.size() == g.motors.size()) {
        String plug = "SystemCore".equalsIgnoreCase(ctl) ? "the plug in the SystemCore's port S" + g.port
            : "the plug in the " + ctl;
        line = words + ": nothing on " + (many ? "this bus" : "the CAN bus") + " is heard (" + ids(silent)
            + "): the cable is cut or unplugged at its start, " + plug + " or the first cable. Reseat those first";
      } else if (seg != null) {
        line = words + " cut between " + seg[0] + " and " + seg[1] + ": " + silent.size()
            + " devices past it are silent (" + ids(silent) + "). Reseat and inspect that cable and both plugs";
      } else {
        line = words + " cut: " + silent.size() + " devices went silent together (" + ids(silent)
            + "). A CAN cable is cut or unplugged just before them: follow the cable from the " + ctl
            + ", the cut is just before the first of them you reach";
      }
      set(key, AlertType.kError, true, line);
      shown.add(key);
      silent.forEach(m -> grouped.add(m.name));
    }
    List<MotorGuard.Motor> dropped = g.motors.stream()
        .filter(m -> m.present() && m.dropouts() > 0 && !grouped.contains(m.name)).toList();
    for (List<MotorGuard.Motor> c : clusters(dropped)) {
      if (c.size() < 2 || oneModule(c, g.motors)) {
        continue;
      }
      String key = "cut/" + g.name + "/drops/" + c.get(0).name;
      String[] seg = tail(g, c);
      String what = c.size() + " devices dropped off together " + times(c.get(0).dropouts()) + " (" + ids(c) + ")";
      String errors = errorLoops > 0 ? ", and the bus saw errors in " + errorLoops + " loop"
          + (errorLoops == 1 ? "" : "s") : "";
      String line = seg != null
          ? words + " cable between " + seg[0] + " and " + seg[1] + " comes and goes: " + what + errors
              + (errorLoops > 0 ? ". A nicked or half-cut wire there: wiggle-test it"
                  : ". A loose plug or a nicked wire there: wiggle-test it")
          : words + ": " + what + errors + (errorLoops > 0
              ? ". A nicked or half-cut wire just before them: wiggle-test the cable from the " + ctl
              : ". A loose plug or a nicked wire just before them: wiggle-test the cable from the " + ctl);
      set(key, AlertType.kWarning, true, line, c.get(0).dropouts());
      shown.add(key);
      c.forEach(m -> grouped.add(m.name));
    }
  }

  /** Whether they all went silent within {@link #TOGETHER_S} of each other. */
  private static boolean together(List<MotorGuard.Motor> ms) {
    double first = Double.POSITIVE_INFINITY;
    double last = Double.NEGATIVE_INFINITY;
    for (MotorGuard.Motor m : ms) {
      first = Math.min(first, m.lastDropS());
      last = Math.max(last, m.lastDropS());
    }
    return Double.isFinite(first) && Double.isFinite(last) && last - first <= TOGETHER_S;
  }

  /** Motors that dropped the same number of times, the last time together: [[a, b], [c, d, e]]. */
  private static List<List<MotorGuard.Motor>> clusters(List<MotorGuard.Motor> dropped) {
    Map<Integer, List<MotorGuard.Motor>> byCount = new TreeMap<>();
    dropped.forEach(m -> byCount.computeIfAbsent(m.dropouts(), k -> new ArrayList<>()).add(m));
    List<List<MotorGuard.Motor>> out = new ArrayList<>();
    for (List<MotorGuard.Motor> same : byCount.values()) {
      List<MotorGuard.Motor> sorted = new ArrayList<>(same);
      sorted.sort(Comparator.comparingDouble(MotorGuard.Motor::lastDropS));
      List<MotorGuard.Motor> cur = new ArrayList<>();
      for (MotorGuard.Motor m : sorted) {
        if (!cur.isEmpty() && m.lastDropS() - cur.get(0).lastDropS() > TOGETHER_S) {
          out.add(cur);
          cur = new ArrayList<>();
        }
        cur.add(m);
      }
      if (!cur.isEmpty()) {
        out.add(cur);
      }
    }
    return out;
  }

  /** Exactly every controller of one swerve module (decision 270 says that one). */
  private static boolean oneModule(List<MotorGuard.Motor> set, List<MotorGuard.Motor> all) {
    String mod = moduleOf(set.get(0).name);
    if (mod == null || set.stream().anyMatch(m -> !mod.equals(moduleOf(m.name)))) {
      return false;
    }
    return all.stream().filter(m -> mod.equals(moduleOf(m.name))).count() == set.size();
  }

  /**
   * With a confirmed chain, and {@code set} being every motor from one point to the end of it: the
   * device before that point and the first of them; else null (an unconfirmed order is a guess).
   */
  private static String[] tail(Group g, List<MotorGuard.Motor> set) {
    if (g.bus == null || !g.bus.confirmed) {
      return null;
    }
    Set<String> in = new HashSet<>();
    set.forEach(m -> in.add(m.name));
    Set<String> mine = new HashSet<>();
    g.motors.forEach(m -> mine.add(m.name));
    List<String> chain = g.bus.chain;
    int first = -1;
    for (int i = 0; i < chain.size(); i++) {
      String n = chain.get(i);
      if (!mine.contains(n)) {
        continue;
      }
      if (in.contains(n) && first < 0) {
        first = i;
      } else if (!in.contains(n) && first >= 0) {
        return null;  // a device still heard after the first silent one: not one cut
      }
    }
    return first > 0 ? new String[] {chain.get(first - 1), chain.get(first)} : null;
  }

  /** Dropouts this close together are one event (logsummary.GROUP_S on the laptop). */
  static final double TOGETHER_S = 0.3;

  /** The swerve module a motor belongs to ("frontright" for "frontright drive"), or null. */
  static String moduleOf(String name) {
    for (String part : new String[] {" drive", " steer"}) {
      if (name.endsWith(part) && name.length() > part.length()) {
        return name.substring(0, name.length() - part.length());
      }
    }
    return null;
  }

  /** "CAN 1, 2", or "drive, steer" when the IDs aren't known. */
  private static String ids(List<MotorGuard.Motor> ms) {
    StringBuilder b = new StringBuilder();
    boolean known = ms.stream().allMatch(m -> m.canId() >= 0);
    for (MotorGuard.Motor m : ms) {
      b.append(b.length() > 0 ? ", " : known ? "CAN " : "")
          .append(known ? String.valueOf(m.canId()) : m.name.substring(m.name.lastIndexOf(' ') + 1));
    }
    return b.toString();
  }

  private static String times(int n) {
    return n == 1 ? "once" : n + " times";
  }
}
