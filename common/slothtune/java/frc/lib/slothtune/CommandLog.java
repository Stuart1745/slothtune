package frc.lib.slothtune;

import edu.wpi.first.wpilibj2.command.Command;
import edu.wpi.first.wpilibj2.command.CommandScheduler;
import edu.wpi.first.wpilibj2.command.ConditionalCommand;
import edu.wpi.first.wpilibj2.command.DeferredCommand;
import edu.wpi.first.wpilibj2.command.FunctionalCommand;
import edu.wpi.first.wpilibj2.command.ParallelCommandGroup;
import edu.wpi.first.wpilibj2.command.ParallelDeadlineGroup;
import edu.wpi.first.wpilibj2.command.ParallelRaceGroup;
import edu.wpi.first.wpilibj2.command.RepeatCommand;
import edu.wpi.first.wpilibj2.command.SelectCommand;
import edu.wpi.first.wpilibj2.command.SequentialCommandGroup;
import edu.wpi.first.wpilibj2.command.Subsystem;
import edu.wpi.first.wpilibj2.command.WrapperCommand;
import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;
import java.util.function.Function;

/**
 * Decision 440 (Stuart 12-25: "a timeline of what was active on the robot aligned with errors and
 * warnings"): which commands are running, down to the step of a sequence, for the match log and the
 * laptop.
 *
 * <ul>
 *   <li>{@code SlothTune/Commands/Active}: one entry per running command, a parent before its
 *       children, each {@code path|needs|kinds}. {@code path} is the names from the scheduled
 *       command down, joined by {@code /} ({@code Score/DriveToTag#2}); {@code needs} the
 *       subsystems it requires, sorted and joined by commas; {@code kinds} any of {@code default}
 *       (it is its subsystem's default command), {@code seq}, {@code par}, {@code race},
 *       {@code deadline}, {@code pick} (a conditional or a select), {@code repeat}, {@code defer},
 *       {@code path} (a PathPlanner path, over the event markers' commands it is running),
 *       joined by commas and empty for a plain command. Written only when it changes.
 *   <li>{@code SlothTune/Commands/Ended}: on a loop where scheduled commands ended, each as
 *       {@code seq|element|how|by}: a counter that makes every entry different, the command's name
 *       exactly as Active had it, {@code finished} or {@code interrupted}, and the name of the
 *       command that interrupted it (empty when none did, such as on disable). A command that
 *       starts and ends inside one loop is never in Active and is still here.
 * </ul>
 *
 * <p>A name is the command's {@code getName()} with {@code /}, {@code |} and control characters
 * replaced by {@code -}. A step of a sequence carries its place, {@code name#3} for the third.
 * Among the commands of one parallel group, or the scheduled commands, that share a name, the
 * second and later carry {@code #2}, {@code #3}, kept for as long as that command runs. What
 * {@code withName()}, {@code ignoringDisable()} and the like make (a {@code WrapperCommand}) and the
 * command it wraps are one entry: the wrapper's name, the wrapped command's kind and children.
 *
 * <p>How it knows: the scheduler says when a command it scheduled starts and ends
 * ({@code onCommandInitialize}, {@code onCommandFinish}, {@code onCommandInterrupt}), and nothing
 * about the commands inside a group. Those are read each loop from WPILib's own private fields
 * (checked against WPILib 2026.2.1 with {@code javap -p}: a sequence's {@code m_commands} and
 * {@code m_currentCommandIndex}; a parallel or deadline group's {@code m_commands}, true while that
 * one still runs; a race's {@code m_commands}; a conditional's and a select's
 * {@code m_selectedCommand}; a repeat's, a wrapper's and a deferred command's {@code m_command}).
 * A proxy or a schedule command is not looked into: what it starts is scheduled on its own and
 * shows as its own entry.
 *
 * <p>Decision 564, PathPlanner's own commands (checked against PathPlannerLib 2026.1.2 with {@code javap -p}).
 * An auto is one entry with its steps under it ({@code PathPlannerAuto.autoCommand}). A path is named
 * for its path, with the event markers' commands under it while they run ({@code FollowPathCommand.eventScheduler},
 * {@code EventScheduler.eventCommands}). A named command, which PathPlanner wraps in a nameless
 * {@code FunctionalCommand}, has the name it was registered by. All by reflection: robot code without
 * PathPlanner needs nothing, and one with a PathPlanner this can't read warns once and lists those
 * commands with nothing inside.
 *
 * <p>Limits, stated plainly. Nothing here has run on a real robot. A later WPILib can rename a
 * private field: the first time one can't be read, this warns once and from then on lists only the
 * scheduled commands, never their insides. A command already running when this is hooked up isn't
 * listed until it is scheduled again. A name and the subsystems needed are read the first time a
 * command runs and kept; a name changed after that may not show.
 *
 * <p>Cost: a quiet loop walks the running commands (a field read each) and compares them with last
 * loop's, building no text and no objects; text is built only on a loop where something changed.
 */
final class CommandLog {
  /** Takes what changed since the last drain. */
  interface Sink {
    void active(String[] entries);

    void ended(String[] entries);
  }

  /** Finds a private field; the unit tests pass one that fails, as a renamed field would. */
  interface Finder {
    Field find(Class<?> owner, String name) throws ReflectiveOperationException;
  }

  static final Finder REFLECTION = (owner, name) -> {
    Field f = owner.getDeclaredField(name);
    f.setAccessible(true);
    return f;
  };

  private enum Kind {
    LEAF(""),
    SEQ("seq"),
    PAR("par"),
    RACE("race"),
    DEADLINE("deadline"),
    CONDITIONAL("pick"),
    SELECT("pick"),
    REPEAT("repeat"),
    DEFER("defer"),
    PATH("path");

    final String word;

    Kind(String word) {
      this.word = word;
    }
  }

  /** WPILib's private fields, found once. */
  private static final class Fields {
    final Field seqCommands;
    final Field seqIndex;
    final Field parCommands;
    final Field raceCommands;
    final Field deadlineCommands;
    final Field conditionalSelected;
    final Field selectSelected;
    final Field repeatCommand;
    final Field wrapperCommand;
    final Field deferredCommand;

    Fields(Finder finder) throws ReflectiveOperationException {
      seqCommands = finder.find(SequentialCommandGroup.class, "m_commands");
      seqIndex = finder.find(SequentialCommandGroup.class, "m_currentCommandIndex");
      parCommands = finder.find(ParallelCommandGroup.class, "m_commands");
      raceCommands = finder.find(ParallelRaceGroup.class, "m_commands");
      deadlineCommands = finder.find(ParallelDeadlineGroup.class, "m_commands");
      conditionalSelected = finder.find(ConditionalCommand.class, "m_selectedCommand");
      selectSelected = finder.find(SelectCommand.class, "m_selectedCommand");
      repeatCommand = finder.find(RepeatCommand.class, "m_command");
      wrapperCommand = finder.find(WrapperCommand.class, "m_command");
      deferredCommand = finder.find(DeferredCommand.class, "m_command");
    }
  }

  /** Decision 564: PathPlanner's private fields, found by name so nothing here needs PathPlanner. */
  private static final class PathPlannerFields {
    final Class<?> auto;
    final Field autoCommand;
    final Class<?> follow;
    final Field followPath;
    final Field pathName;
    final Field scheduler;
    final Field eventCommands;
    final Field onInit;
    final Map<?, ?> named;

    PathPlannerFields(Finder finder) throws ReflectiveOperationException {
      // The first line throws ClassNotFoundException on a robot without PathPlanner.
      auto = Class.forName("com.pathplanner.lib.commands.PathPlannerAuto");
      autoCommand = finder.find(auto, "autoCommand");
      follow = Class.forName("com.pathplanner.lib.commands.FollowPathCommand");
      followPath = finder.find(follow, "originalPath");
      pathName = finder.find(followPath.getType(), "name");
      scheduler = finder.find(follow, "eventScheduler");
      eventCommands = finder.find(scheduler.getType(), "eventCommands");
      onInit = finder.find(FunctionalCommand.class, "m_onInit");
      named = (Map<?, ?>) finder.find(Class.forName("com.pathplanner.lib.auto.NamedCommands"), "namedCommands").get(null);
    }
  }

  /** One running command as Active lists it: its line, and what it needs to find its children. */
  private static final class Node {
    /** The command as its parent (or the scheduler) holds it: the outermost wrapper. */
    final Command command;
    /** What the wrappers wrap: its kind and its children. */
    final Command core;
    final Kind kind;
    final String path;
    final String line;
    final boolean isDefault;
    /** A group's own collection of commands: a List, a Map or a Set. */
    Object group;
    /** A parallel, race or deadline group's commands, in its order, and each one's name. */
    Command[] kids;
    String[] kidNames;
    /** The nodes made so far for a group's commands, by place; a sequence's grow as it steps. */
    Node[] kidNodes;
    /** The one child of a conditional, select, repeat or deferred command, as last seen. */
    Node child;

    Node(Command command, Command core, Kind kind, String path, String line, boolean isDefault) {
      this.command = command;
      this.core = core;
      this.kind = kind;
      this.path = path;
      this.line = line;
      this.isDefault = isDefault;
    }
  }

  /** One command the scheduler started, until it ends. */
  private static final class Top {
    final Command command;
    final String base;
    final int number;
    final String element;
    final boolean isDefault;
    Node root;

    Top(Command command, String base, int number, boolean isDefault) {
      this.command = command;
      this.base = base;
      this.number = number;
      this.element = number <= 1 ? base : base + "#" + number;
      this.isDefault = isDefault;
    }
  }

  /** A deferred or repeated command can make new commands forever: past this many, start over. */
  private static final int MAX_NODES = 512;
  private static final int MAX_WRAPPERS = 32;
  private static final String[] NONE = new String[0];

  private final Function<Subsystem, Command> defaultOf;
  private final Consumer<String> warn;
  private final Map<Class<?>, Kind> kinds = new HashMap<>();
  private Fields fields;
  /** Null without PathPlanner, or with one this can't read: its commands are then plain ones. */
  private PathPlannerFields pathPlanner;
  /** Where a named command's wrapper keeps the command it wraps, by the wrapper's lambda class. */
  private final Map<Class<?>, Field> captured = new HashMap<>();
  /** False once a field couldn't be read: only the scheduled commands are listed from then on. */
  private boolean deep = true;
  /** False once even that failed: nothing more is written. */
  private boolean working = true;

  private final List<Top> tops = new ArrayList<>();
  /**
   * Every node made so far, by command, so one that runs again (a button's command, the other
   * branch of a select) isn't built again; emptied when it grows too big or nothing is running.
   */
  private final IdentityHashMap<Command, Node> nodes = new IdentityHashMap<>();
  private Node[] now = new Node[16];
  private Node[] before = new Node[16];
  private int nowCount;
  private int beforeCount = -1;
  private String[] active = NONE;
  private boolean activeChanged = true;
  private final List<String> endedLines = new ArrayList<>();
  private long endedSeq;

  /**
   * @param defaultOf a subsystem's default command, or null (the scheduler's {@code getDefaultCommand})
   * @param warn where the one warning goes if WPILib's fields can't be read
   */
  CommandLog(Function<Subsystem, Command> defaultOf, Consumer<String> warn) {
    this(defaultOf, warn, REFLECTION);
  }

  CommandLog(Function<Subsystem, Command> defaultOf, Consumer<String> warn, Finder finder) {
    this.defaultOf = defaultOf;
    this.warn = warn;
    try {
      fields = new Fields(finder);
    } catch (ReflectiveOperationException | RuntimeException e) {
      shallow(e);
      return;
    }
    try {
      pathPlanner = new PathPlannerFields(finder);
    } catch (ClassNotFoundException e) {
      pathPlanner = null;  // no PathPlanner in this robot's code
    } catch (ReflectiveOperationException | RuntimeException | LinkageError e) {
      noPathPlanner(e);
    }
  }

  /** Makes one and has the scheduler tell it when each scheduled command starts and ends. */
  static CommandLog hook(CommandScheduler scheduler, Consumer<String> warn) {
    CommandLog log = new CommandLog(scheduler::getDefaultCommand, warn);
    scheduler.onCommandInitialize(log::started);
    scheduler.onCommandFinish(c -> log.ended(c, false, null));
    scheduler.onCommandInterrupt((c, by) -> log.ended(c, true, by.orElse(null)));
    return log;
  }

  /** The scheduler started this command. */
  synchronized void started(Command command) {
    if (!working || command == null) {
      return;
    }
    try {
      if (find(command) == null) {
        tops.add(newTop(command));
      }
    } catch (RuntimeException e) {
      broken(e);
    }
  }

  /**
   * The scheduler ended this command.
   *
   * @param by the command that interrupted it, or null
   */
  synchronized void ended(Command command, boolean interrupted, Command by) {
    if (!working || command == null) {
      return;
    }
    try {
      Top top = find(command);
      if (top != null) {
        tops.remove(top);
      } else {
        top = newTop(command);  // started before this was hooked up: its end is still worth a line
      }
      endedLines.add(++endedSeq + "|" + top.element + "|" + (interrupted ? "interrupted" : "finished") + "|"
          + (by == null ? "" : nameOf(by)));
      if (tops.isEmpty()) {
        nodes.clear();  // nothing running: what it kept of commands now over can go
      }
    } catch (RuntimeException e) {
      broken(e);
    }
  }

  /** Call every loop, after the scheduler ran: reads what is running and notes whether it changed. */
  synchronized void update() {
    if (!working) {
      return;
    }
    try {
      walk();
    } catch (ReflectiveOperationException | RuntimeException e) {
      if (!deep) {
        broken(e);
        return;
      }
      shallow(e);
      try {
        walk();
      } catch (ReflectiveOperationException | RuntimeException again) {
        broken(again);
      }
    }
  }

  /** Whether {@link #drain} has anything to hand over. */
  synchronized boolean dirty() {
    return activeChanged || !endedLines.isEmpty();
  }

  /** Hands over what changed since the last call, and nothing when nothing did. */
  synchronized void drain(Sink sink) {
    if (activeChanged) {
      activeChanged = false;
      sink.active(active);
    }
    if (!endedLines.isEmpty()) {
      String[] lines = endedLines.toArray(NONE);
      endedLines.clear();
      sink.ended(lines);
    }
  }

  /** The Active list as last built. */
  synchronized String[] active() {
    return active.clone();
  }

  /** Whether it still reads inside groups (false after a field couldn't be read). */
  synchronized boolean deep() {
    return deep;
  }

  // ------------------------------------------------------------------ the walk

  private void walk() throws ReflectiveOperationException {
    nowCount = 0;
    for (int i = 0; i < tops.size(); i++) {
      Top top = tops.get(i);
      if (top.root == null) {
        top.root = node(top.command, null, top.element, top.isDefault);
      }
      visit(top.root);
    }
    boolean same = nowCount == beforeCount;
    for (int i = 0; same && i < nowCount; i++) {
      same = now[i] == before[i];
    }
    if (!same) {
      String[] lines = new String[nowCount];
      for (int i = 0; i < nowCount; i++) {
        lines[i] = now[i].line;
      }
      // The same commands can come back as new nodes (after the node list was emptied): same lines.
      if (!java.util.Arrays.equals(lines, active)) {
        active = lines;
        activeChanged = true;
      }
    }
    Node[] swap = before;
    before = now;
    now = swap;
    beforeCount = nowCount;
    if (nodes.size() > MAX_NODES) {
      nodes.clear();  // rebuilt next loop from what is running then; the lines come out the same
    }
  }

  private void visit(Node n) throws ReflectiveOperationException {
    if (nowCount == now.length) {
      now = java.util.Arrays.copyOf(now, 2 * now.length);
      // Last loop's list keeps its own length: the two are compared up to the shorter count only.
    }
    now[nowCount++] = n;
    if (!deep) {
      return;
    }
    switch (n.kind) {
      case SEQ -> {
        List<?> list = (List<?>) n.group;
        int i = fields.seqIndex.getInt(n.core);
        if (i >= 0 && i < list.size()) {
          if (n.kidNodes == null || n.kidNodes.length != list.size()) {
            n.kidNodes = new Node[list.size()];
          }
          Command kid = (Command) list.get(i);
          Node k = n.kidNodes[i];
          if (k == null || k.command != kid) {
            k = node(kid, n, nameOf(kid) + "#" + (i + 1), false);
            n.kidNodes[i] = k;
          }
          visit(k);
        }
      }
      case PAR, DEADLINE -> {
        Map<?, ?> map = (Map<?, ?>) n.group;
        if (n.kids == null || n.kids.length != map.size()) {
          snapshot(n, map.keySet());
        }
        for (int i = 0; i < n.kids.length; i++) {
          if (Boolean.TRUE.equals(map.get(n.kids[i]))) {
            visit(kid(n, i));
          }
        }
      }
      case RACE -> {
        Set<?> set = (Set<?>) n.group;
        if (n.kids == null || n.kids.length != set.size()) {
          snapshot(n, set);
        }
        for (int i = 0; i < n.kids.length; i++) {
          visit(kid(n, i));
        }
      }
      case CONDITIONAL -> only(n, fields.conditionalSelected);
      case SELECT -> only(n, fields.selectSelected);
      case REPEAT -> only(n, fields.repeatCommand);
      case DEFER -> only(n, fields.deferredCommand);
      case PATH -> {
        // PathPlanner adds a marker's command to its map as it starts it, and empties the map for the next run:
        // each keeps the place and the name it got first.
        Map<?, ?> map = (Map<?, ?>) n.group;
        int have = 0;
        for (int i = 0; n.kids != null && i < n.kids.length; i++) {
          have += map.containsKey(n.kids[i]) ? 1 : 0;
        }
        if (have != map.size()) {
          Set<Object> all = new java.util.LinkedHashSet<>(n.kids == null ? List.of() : java.util.Arrays.asList(n.kids));
          all.addAll(map.keySet());
          snapshot(n, all);
        }
        for (int i = 0; n.kids != null && i < n.kids.length; i++) {
          if (Boolean.TRUE.equals(map.get(n.kids[i]))) {
            visit(kid(n, i));
          }
        }
      }
      case LEAF -> { }
    }
  }

  /** The one command a conditional, select, repeat or deferred command is running. */
  private void only(Node n, Field field) throws ReflectiveOperationException {
    Command c = (Command) field.get(n.core);
    if (c == null) {
      return;
    }
    if (n.child == null || n.child.command != c) {
      n.child = node(c, n, nameOf(c), false);
    }
    visit(n.child);
  }

  /** A group's commands in its own order, and their names: a second one of a name is {@code name#2}. */
  private void snapshot(Node n, Collection<?> commands) {
    Command[] kids = new Command[commands.size()];
    String[] names = new String[kids.length];
    int k = 0;
    for (Object o : commands) {
      Command c = (Command) o;
      String name = nameOf(c);
      int count = 1;
      for (int j = 0; j < k; j++) {
        if (nameOf(kids[j]).equals(name)) {
          count++;
        }
      }
      kids[k] = c;
      names[k] = count == 1 ? name : name + "#" + count;
      k++;
    }
    n.kids = kids;
    n.kidNames = names;
    n.kidNodes = new Node[kids.length];
  }

  private Node kid(Node n, int i) throws ReflectiveOperationException {
    Node k = n.kidNodes[i];
    if (k == null) {
      k = node(n.kids[i], n, n.kidNames[i], false);
      n.kidNodes[i] = k;
    }
    return k;
  }

  /** The node for a command at its place in the tree: made once, then found by the command. */
  private Node node(Command command, Node parent, String element, boolean isDefault)
      throws ReflectiveOperationException {
    String path = parent == null ? element : parent.path + "/" + element;
    Node known = nodes.get(command);
    if (known != null && known.isDefault == isDefault && known.path.equals(path)) {
      return known;
    }
    Command core = command;
    for (int i = 0; deep && i < MAX_WRAPPERS; i++) {
      Command inner = core instanceof WrapperCommand
          ? fields.wrapperCommand.get(core) instanceof Command c ? c : null
          : insidePathPlanner(core);
      if (inner == null) {
        break;
      }
      core = inner;
    }
    Kind kind = kindOf(core);
    String words = kind.word;
    if (isDefault) {
      words = words.isEmpty() ? "default" : "default," + words;
    }
    Node n = new Node(command, core, kind, path, path + "|" + needs(command) + "|" + words, isDefault);
    if (deep) {
      n.group = switch (kind) {
        case SEQ -> fields.seqCommands.get(core);
        case PAR -> fields.parCommands.get(core);
        case DEADLINE -> fields.deadlineCommands.get(core);
        case RACE -> fields.raceCommands.get(core);
        case PATH -> pathPlanner.eventCommands.get(pathPlanner.scheduler.get(core));
        default -> null;
      };
      // A field of another type than this expects is as good as a renamed one.
      boolean fits = switch (kind) {
        case SEQ -> n.group instanceof List;
        case PAR, DEADLINE, PATH -> n.group instanceof Map;
        case RACE -> n.group instanceof Set;
        default -> true;
      };
      if (!fits) {
        throw new NoSuchFieldException(core.getClass().getSimpleName() + ".m_commands is not what WPILib 2026 had");
      }
    }
    nodes.put(command, n);
    return n;
  }

  private Kind kindOf(Command core) {
    Kind k = kinds.get(core.getClass());
    if (k == null) {
      k = core instanceof SequentialCommandGroup ? Kind.SEQ
          : core instanceof ParallelCommandGroup ? Kind.PAR
          : core instanceof ParallelRaceGroup ? Kind.RACE
          : core instanceof ParallelDeadlineGroup ? Kind.DEADLINE
          : core instanceof ConditionalCommand ? Kind.CONDITIONAL
          : core instanceof SelectCommand ? Kind.SELECT
          : core instanceof RepeatCommand ? Kind.REPEAT
          : core instanceof DeferredCommand ? Kind.DEFER
          : pathPlanner != null && pathPlanner.follow.isInstance(core) ? Kind.PATH
          : Kind.LEAF;
      kinds.put(core.getClass(), k);
    }
    return k;
  }

  // ------------------------------------------------------------------ PathPlanner

  /** What a PathPlanner auto or named command's wrapper runs, or null for any other command. */
  private Command insidePathPlanner(Command c) {
    if (pathPlanner == null) {
      return null;
    }
    try {
      return pathPlanner.auto.isInstance(c) ? (Command) pathPlanner.autoCommand.get(c) : namedCommand(c);
    } catch (ReflectiveOperationException | RuntimeException e) {
      noPathPlanner(e);
      return null;
    }
  }

  /**
   * The registered command a named step runs. {@code CommandUtil.wrappedEventCommand} makes it a
   * {@code FunctionalCommand} of {@code command::initialize} and so on, so the first of those holds the
   * command. Only one that is registered counts: a team's own {@code FunctionalCommand} stays as it is.
   */
  private Command namedCommand(Command c) throws ReflectiveOperationException {
    if (c.getClass() != FunctionalCommand.class || pathPlanner.named.isEmpty()) {
      return null;
    }
    Object init = pathPlanner.onInit.get(c);
    if (init == null) {
      return null;
    }
    Field holds = captured.get(init.getClass());
    if (holds == null && !captured.containsKey(init.getClass())) {
      for (Field f : init.getClass().getDeclaredFields()) {
        if (Command.class.isAssignableFrom(f.getType())) {
          f.setAccessible(true);
          holds = f;
          break;
        }
      }
      captured.put(init.getClass(), holds);
    }
    Command inner = holds == null ? null : (Command) holds.get(init);
    return inner != null && registeredAs(inner) != null ? inner : null;
  }

  private String registeredAs(Command c) {
    for (Map.Entry<?, ?> e : pathPlanner.named.entrySet()) {
      if (e.getValue() == c) {
        return (String) e.getKey();
      }
    }
    return null;
  }

  /** PathPlanner's own commands can't be read: say so once, and list them with nothing inside. */
  private void noPathPlanner(Throwable e) {
    pathPlanner = null;
    kinds.clear();
    warn.accept("[slothtune] The command log can't read inside this PathPlannerLib (" + e
        + "): an auto is listed without its steps. Sloth Tune needs an update.");
  }

  // ------------------------------------------------------------------ names

  /** A command's name in the lists: its own, a path's for one following it, or the one it is registered by. */
  private String nameOf(Command c) {
    if (pathPlanner != null) {
      try {
        // A name somebody gave it wins over ours.
        if (pathPlanner.follow.isInstance(c) && c.getName().equals(c.getClass().getSimpleName())) {
          Object path = pathPlanner.followPath.get(c);
          Object name = path == null ? null : pathPlanner.pathName.get(path);
          if (name instanceof String s && !s.isBlank()) {
            return clean("Path " + s, c);
          }
        }
        Command inner = namedCommand(c);
        if (inner != null) {
          return clean(registeredAs(inner), inner);
        }
      } catch (ReflectiveOperationException | RuntimeException e) {
        noPathPlanner(e);
      }
    }
    return clean(c.getName(), c);
  }

  private Top find(Command command) {
    for (int i = 0; i < tops.size(); i++) {
      if (tops.get(i).command == command) {
        return tops.get(i);
      }
    }
    return null;
  }

  /** A scheduled command's entry: its name, and the lowest number no running one of that name has. */
  private Top newTop(Command command) {
    String base = nameOf(command);
    int number = 1;
    for (int i = 0; i < tops.size(); i++) {
      Top t = tops.get(i);
      if (t.base.equals(base) && t.number == number) {
        number++;
        i = -1;  // taken: try the next number against them all again
      }
    }
    boolean isDefault = false;
    if (defaultOf != null) {
      for (Subsystem s : command.getRequirements()) {
        if (defaultOf.apply(s) == command) {
          isDefault = true;
        }
      }
    }
    return new Top(command, base, number, isDefault);
  }

  /** The subsystems a command requires: their names, sorted, joined by commas. */
  private static String needs(Command command) {
    Set<Subsystem> set = command.getRequirements();
    if (set == null || set.isEmpty()) {
      return "";
    }
    List<String> names = new ArrayList<>(set.size());
    for (Subsystem s : set) {
      names.add(clean(s.getName(), s).replace(',', '-'));
    }
    java.util.Collections.sort(names);
    return String.join(",", names);
  }

  /**
   * A name fit for a path: {@code /}, {@code |} and control characters become {@code -}; a blank
   * one becomes its class's name.
   */
  static String clean(String name, Object of) {
    String s = name == null ? "" : name.trim();
    if (s.isEmpty()) {
      s = of == null ? "" : of.getClass().getSimpleName();
      if (s.isEmpty()) {
        s = "Command";
      }
    }
    StringBuilder b = null;
    for (int i = 0; i < s.length(); i++) {
      char c = s.charAt(i);
      if (c == '/' || c == '|' || c < 0x20 || c == 0x7f) {
        if (b == null) {
          b = new StringBuilder(s);
        }
        b.setCharAt(i, '-');
      }
    }
    return b == null ? s : b.toString();
  }

  // ------------------------------------------------------------------ when WPILib changed

  /** A field couldn't be read: say so once, and list only the scheduled commands from now on. */
  private void shallow(Throwable e) {
    if (deep) {
      deep = false;
      warn.accept("[slothtune] The command log can't read inside command groups with this WPILib (" + e
          + "): it lists only the scheduled commands, not their steps. Sloth Tune needs an update.");
    }
    forget();
  }

  /** Even the scheduled commands couldn't be listed: say so once and write nothing more. */
  private void broken(Throwable e) {
    if (working) {
      working = false;
      warn.accept("[slothtune] The command log stopped (" + e + "): nothing more is written to"
          + " SlothTune/Commands.");
    }
    tops.clear();
    forget();
  }

  private void forget() {
    nodes.clear();
    for (int i = 0; i < tops.size(); i++) {
      tops.get(i).root = null;
    }
    beforeCount = -1;
  }
}
