package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.hal.HAL;
import edu.wpi.first.wpilibj.simulation.DriverStationSim;
import edu.wpi.first.wpilibj2.command.Command;
import edu.wpi.first.wpilibj2.command.CommandScheduler;
import edu.wpi.first.wpilibj2.command.Commands;
import edu.wpi.first.wpilibj2.command.ParallelCommandGroup;
import edu.wpi.first.wpilibj2.command.SequentialCommandGroup;
import edu.wpi.first.wpilibj2.command.Subsystem;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/**
 * Decision 440: the running commands as the match log lists them, with WPILib's real scheduler and
 * real command groups (the simulator's Driver Station enabled, no robot).
 */
class CommandLogTest {
  /** A subsystem with a name of its own; it never registers itself with the scheduler. */
  private static final class Sub implements Subsystem {
    private final String name;

    Sub(String name) {
      this.name = name;
    }

    @Override
    public String getName() {
      return name;
    }
  }

  /** The scheduler's hooks can't be taken off again: they are put on once and point at this. */
  private static CommandLog current;

  private final CommandScheduler scheduler = CommandScheduler.getInstance();
  private final List<String> warnings = new ArrayList<>();
  private final List<String> writes = new ArrayList<>();
  private String[] active = new String[0];
  private final List<String> ended = new ArrayList<>();
  private final CommandLog.Sink sink = new CommandLog.Sink() {
    @Override
    public void active(String[] entries) {
      active = entries;
      writes.add("active");
    }

    @Override
    public void ended(String[] entries) {
      ended.addAll(Arrays.asList(entries));
      writes.add("ended");
    }
  };
  private final Sub arm = new Sub("Arm");
  private final Sub drive = new Sub("Drive");
  private final Sub shooter = new Sub("Shooter");
  private CommandLog log;

  @BeforeAll
  static void hookOnce() {
    assertTrue(HAL.initialize(500, 0));
    CommandScheduler s = CommandScheduler.getInstance();
    s.onCommandInitialize(c -> {
      if (current != null) {
        current.started(c);
      }
    });
    s.onCommandFinish(c -> {
      if (current != null) {
        current.ended(c, false, null);
      }
    });
    s.onCommandInterrupt((c, by) -> {
      if (current != null) {
        current.ended(c, true, by.orElse(null));
      }
    });
  }

  @BeforeEach
  void setUp() {
    current = null;
    scheduler.cancelAll();
    scheduler.enable();
    scheduler.clearComposedCommands();
    scheduler.unregisterAllSubsystems();
    setEnabled(true);
    log = new CommandLog(scheduler::getDefaultCommand, warnings::add);
    current = log;
  }

  @AfterEach
  void tearDown() {
    current = null;
    scheduler.cancelAll();
    scheduler.unregisterAllSubsystems();
    scheduler.clearComposedCommands();
  }

  @AfterAll
  static void disable() {
    setEnabled(false);
  }

  private static void setEnabled(boolean enabled) {
    DriverStationSim.setDsAttached(true);
    DriverStationSim.setEnabled(enabled);
    DriverStationSim.notifyNewData();
  }

  /** One robot loop: the scheduler, then the log, as robotPeriodic does. */
  private void loop() {
    scheduler.run();
    log.update();
    log.drain(sink);
  }

  private static Command idle(String name, Subsystem... needs) {
    return Commands.idle(needs).withName(name);
  }

  @Test
  void aNamedCommandIsOneEntryWithWhatItNeeds() {
    loop();
    assertEquals(List.of("active"), writes, "the empty list is written once, at the start");
    assertEquals(0, active.length);
    scheduler.schedule(idle("Hold", arm, drive));
    loop();
    assertArrayEquals(new String[] {"Hold|Arm,Drive|"}, active, "the wrapper's name; subsystems sorted");
    assertTrue(warnings.isEmpty(), warnings.toString());
    assertTrue(log.deep());
  }

  @Test
  void aSequenceShowsItsStepAndItsNumber() {
    boolean[] gate = {false, false};
    Command score = Commands.sequence(
        Commands.waitUntil(() -> gate[0]).withName("Aim"),
        Commands.waitUntil(() -> gate[1]).withName("Fire"),
        idle("Hold", shooter)).withName("Score");
    scheduler.schedule(score);
    loop();
    assertArrayEquals(new String[] {"Score|Shooter|seq", "Score/Aim#1||"}, active,
        "withName's wrapper and the sequence are one entry");
    gate[0] = true;
    loop();
    assertArrayEquals(new String[] {"Score|Shooter|seq", "Score/Fire#2||"}, active);
    gate[1] = true;
    loop();
    assertArrayEquals(new String[] {"Score|Shooter|seq", "Score/Hold#3|Shooter|"}, active);
  }

  @Test
  void aParallelGroupListsWhatStillRunsAndASecondOfANameKeepsItsNumber() {
    boolean[] done = {false};
    Command both = Commands.parallel(
        Commands.waitUntil(() -> done[0]).withName("Spin"),
        idle("Spin", arm),
        idle("Feed", shooter));
    scheduler.schedule(both);
    loop();
    assertArrayEquals(new String[] {"ParallelCommandGroup|Arm,Shooter|par", "ParallelCommandGroup/Spin||",
        "ParallelCommandGroup/Spin#2|Arm|", "ParallelCommandGroup/Feed|Shooter|"}, active);
    done[0] = true;
    loop();
    assertArrayEquals(new String[] {"ParallelCommandGroup|Arm,Shooter|par", "ParallelCommandGroup/Spin#2|Arm|",
        "ParallelCommandGroup/Feed|Shooter|"}, active, "the one that finished is gone; the other is still #2");
  }

  @Test
  void aTimeoutIsARaceAndADeadlineGroupIsADeadline() {
    scheduler.schedule(idle("Hold", arm).withTimeout(30));
    loop();
    assertEquals(3, active.length, Arrays.toString(active));
    assertEquals("ParallelRaceGroup|Arm|race", active[0]);
    // A race keeps its commands in a set: either order.
    List<String> kids = new ArrayList<>(List.of(active[1], active[2]));
    kids.sort(null);
    assertEquals("ParallelRaceGroup/Hold|Arm|", kids.get(0));
    assertTrue(kids.get(1).startsWith("ParallelRaceGroup/WaitCommand"), kids.get(1));
    assertTrue(kids.get(1).endsWith("||"), kids.get(1));
    scheduler.cancelAll();

    boolean[] done = {false};
    scheduler.schedule(Commands.deadline(Commands.waitUntil(() -> done[0]).withName("Until seen"),
        idle("Creep", drive)).withName("Find"));
    loop();
    assertArrayEquals(new String[] {"Find|Drive|deadline", "Find/Until seen||", "Find/Creep|Drive|"}, active);
    done[0] = true;
    loop();
    assertEquals(0, active.length, "the deadline ended the group");
    assertEquals("finished", ended.get(ended.size() - 1).split("\\|", -1)[2]);
  }

  @Test
  void aConditionalAndASelectShowTheOneTheyPicked() {
    boolean[] high = {true};
    scheduler.schedule(Commands.either(idle("High", arm), idle("Low", arm), () -> high[0]).withName("Place"));
    loop();
    assertArrayEquals(new String[] {"Place|Arm|pick", "Place/High|Arm|"}, active);
    scheduler.cancelAll();

    String[] key = {"b"};
    Command pick = Commands.select(Map.of("a", idle("Near", drive), "b", idle("Far", drive)), () -> key[0]);
    scheduler.schedule(pick);
    loop();
    assertArrayEquals(new String[] {"SelectCommand|Drive|pick", "SelectCommand/Far|Drive|"}, active);
    scheduler.cancel(pick);
    key[0] = "a";
    scheduler.schedule(pick);
    loop();
    assertArrayEquals(new String[] {"SelectCommand|Drive|pick", "SelectCommand/Near|Drive|"}, active);
  }

  @Test
  void aRepeatAndADeferredCommandShowWhatTheyRun() {
    scheduler.schedule(Commands.defer(() -> idle("Made now"), Set.of(arm)).withName("Later"));
    loop();
    assertArrayEquals(new String[] {"Later|Arm|defer", "Later/Made now||"}, active);
    scheduler.cancelAll();

    int[] runs = {0};
    scheduler.schedule(Commands.runOnce(() -> runs[0]++).withName("Pulse").repeatedly().withName("Blink"));
    loop();
    loop();
    loop();
    assertTrue(runs[0] >= 2, "it ran again");
    assertArrayEquals(new String[] {"Blink||repeat", "Blink/Pulse||"}, active);
  }

  @Test
  void aProxyIsNotLookedInto() {
    scheduler.schedule(idle("Inner", arm).asProxy().withName("Outer"));
    loop();
    loop();
    assertArrayEquals(new String[] {"Inner|Arm|", "Outer||"}, active,
        "what a proxy starts is scheduled on its own: its own entry, not a child (and it starts first)");
  }

  @Test
  void aDefaultCommandIsMarkedAndItsInterruptorIsNamed() {
    Command teleop = idle("Teleop", drive);
    scheduler.setDefaultCommand(drive, teleop);
    loop();
    assertArrayEquals(new String[] {"Teleop|Drive|default"}, active);
    Command aim = idle("Auto aim", drive);
    scheduler.schedule(aim);
    loop();
    assertArrayEquals(new String[] {"Auto aim|Drive|"}, active);
    assertEquals(List.of("1|Teleop|interrupted|Auto aim"), ended);
    scheduler.cancel(aim);
    loop();
    assertArrayEquals(new String[] {"Teleop|Drive|default"}, active, "the default command came back");
    assertEquals(List.of("1|Teleop|interrupted|Auto aim", "2|Auto aim|interrupted|"), ended);
  }

  @Test
  void twoScheduledCommandsOfOneNameAreToldApart() {
    Command first = idle("Hold", arm);
    Command second = idle("Hold", drive);
    scheduler.schedule(first);
    scheduler.schedule(second);
    loop();
    assertArrayEquals(new String[] {"Hold|Arm|", "Hold#2|Drive|"}, active);
    scheduler.cancel(first);
    loop();
    assertArrayEquals(new String[] {"Hold#2|Drive|"}, active, "it keeps its number while it runs");
    Command third = idle("Hold", shooter);
    scheduler.schedule(third);
    loop();
    assertArrayEquals(new String[] {"Hold#2|Drive|", "Hold|Shooter|"}, active, "the free number is used again");
    scheduler.cancel(second);
    loop();
    assertEquals(List.of("1|Hold|interrupted|", "2|Hold#2|interrupted|"), ended,
        "an ended command is named exactly as Active had it");
  }

  @Test
  void aCommandThatStartsAndEndsInOneLoopIsOnlyInEnded() {
    loop();
    writes.clear();
    int[] ran = {0};
    scheduler.schedule(Commands.runOnce(() -> ran[0]++).withName("Zero gyro"));
    loop();
    assertEquals(1, ran[0]);
    assertEquals(List.of("ended"), writes, "Active never changed");
    assertEquals(List.of("1|Zero gyro|finished|"), ended);
    scheduler.schedule(Commands.runOnce(() -> ran[0]++).withName("Zero gyro"));
    loop();
    assertEquals(List.of("1|Zero gyro|finished|", "2|Zero gyro|finished|"), ended, "the counter tells them apart");
  }

  @Test
  void aQuietLoopWritesNothing() {
    scheduler.schedule(Commands.sequence(idle("Wait here", arm)).withName("Auto"));
    scheduler.setDefaultCommand(drive, idle("Teleop", drive));
    loop();
    loop();
    writes.clear();
    for (int i = 0; i < 100; i++) {
      scheduler.run();
      log.update();
      assertFalse(log.dirty(), "nothing started, stepped or ended");
      log.drain(sink);
    }
    assertTrue(writes.isEmpty(), writes.toString());
    assertArrayEquals(new String[] {"Auto|Arm|seq", "Auto/Wait here#1|Arm|", "Teleop|Drive|default"}, active);
  }

  @Test
  void groupsInsideGroupsMakeLongerPaths() {
    boolean[] gate = {false};
    Command auto = new SequentialCommandGroup(
        Commands.waitUntil(() -> gate[0]).withName("Leave"),
        new ParallelCommandGroup(
            idle("Spin up", shooter),
            Commands.sequence(idle("Line up", drive)).withName("Approach")).withName("Shoot on the move"));
    auto.setName("Two piece");
    scheduler.schedule(auto);
    loop();
    assertArrayEquals(new String[] {"Two piece|Drive,Shooter|seq", "Two piece/Leave#1||"}, active);
    gate[0] = true;
    loop();
    assertArrayEquals(new String[] {"Two piece|Drive,Shooter|seq",
        "Two piece/Shoot on the move#2|Drive,Shooter|par",
        "Two piece/Shoot on the move#2/Spin up|Shooter|",
        "Two piece/Shoot on the move#2/Approach|Drive|seq",
        "Two piece/Shoot on the move#2/Approach/Line up#1|Drive|"}, active);
  }

  @Test
  void namesAreMadeSafeForAPath() {
    assertEquals("Intake-Feed-fast-now", CommandLog.clean("Intake/Feed|fast\tnow", null));
    assertEquals("Sub", CommandLog.clean("  ", arm), "a blank name becomes its class's");
    scheduler.schedule(idle("Left/Right|x", new Sub("Arm,2|b")));
    loop();
    assertArrayEquals(new String[] {"Left-Right-x|Arm-2-b|"}, active);
  }

  @Test
  void aRenamedFieldFallsBackToTheScheduledCommandsWithOneWarning() {
    current = null;
    log = new CommandLog(scheduler::getDefaultCommand, warnings::add, (owner, name) -> {
      if (name.equals("m_currentCommandIndex")) {
        throw new NoSuchFieldException(name);
      }
      return CommandLog.REFLECTION.find(owner, name);
    });
    current = log;
    assertEquals(1, warnings.size(), warnings.toString());
    assertFalse(log.deep());
    scheduler.schedule(Commands.sequence(idle("Step", arm)).withName("Score"));
    for (int i = 0; i < 50; i++) {
      loop();
    }
    assertArrayEquals(new String[] {"Score|Arm|"}, active, "only the scheduled command, never its steps");
    scheduler.cancelAll();
    loop();
    assertEquals(List.of("1|Score|interrupted|"), ended, "starts and ends still come from the scheduler");
    assertEquals(1, warnings.size(), "said once");
  }

  @Test
  void aFieldThatIsNotWhatItWasFallsBackWhileRunning() {
    current = null;
    // A parallel group's commands answered with a sequence's field: reading it fails on the robot loop.
    log = new CommandLog(scheduler::getDefaultCommand, warnings::add, (owner, name) ->
        CommandLog.REFLECTION.find(owner == ParallelCommandGroup.class ? SequentialCommandGroup.class : owner, name));
    current = log;
    assertTrue(warnings.isEmpty(), "found at the start");
    scheduler.schedule(idle("Fine", drive));
    scheduler.schedule(Commands.parallel(idle("Spin", arm)).withName("Both"));
    for (int i = 0; i < 20; i++) {
      loop();  // never throws
    }
    assertFalse(log.deep());
    assertEquals(1, warnings.size(), warnings.toString());
    assertArrayEquals(new String[] {"Fine|Drive|", "Both|Arm|"}, active);
  }
}
