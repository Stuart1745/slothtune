package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.pathplanner.lib.auto.NamedCommands;
import com.pathplanner.lib.commands.FollowPathCommand;
import com.pathplanner.lib.commands.PathPlannerAuto;
import com.pathplanner.lib.config.ModuleConfig;
import com.pathplanner.lib.config.PIDConstants;
import com.pathplanner.lib.config.RobotConfig;
import com.pathplanner.lib.controllers.PPHolonomicDriveController;
import com.pathplanner.lib.path.EventMarker;
import com.pathplanner.lib.path.GoalEndState;
import com.pathplanner.lib.path.PathConstraints;
import com.pathplanner.lib.path.PathPlannerPath;
import edu.wpi.first.hal.HAL;
import edu.wpi.first.math.geometry.Pose2d;
import edu.wpi.first.math.geometry.Rotation2d;
import edu.wpi.first.math.geometry.Translation2d;
import edu.wpi.first.math.kinematics.ChassisSpeeds;
import edu.wpi.first.math.system.plant.DCMotor;
import edu.wpi.first.wpilibj.simulation.SimHooks;
import edu.wpi.first.wpilibj2.command.Command;
import edu.wpi.first.wpilibj2.command.Commands;
import edu.wpi.first.wpilibj2.command.FunctionalCommand;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/**
 * Decision 564: what a PathPlanner auto is running, read with PathPlannerLib's real classes. The commands are
 * run by hand, as the scheduler would. Left out of the 2027 build: PathPlannerLib has none yet.
 */
class CommandLogPathPlannerTest {
  private final List<String> warnings = new ArrayList<>();
  private final CommandLog log = new CommandLog(null, warnings::add);
  private Command running;

  @BeforeEach
  void setUp() {
    assertTrue(HAL.initialize(500, 0));
    NamedCommands.clearAll();
    SimHooks.pauseTiming();
  }

  @AfterEach
  void tearDown() {
    SimHooks.resumeTiming();
    NamedCommands.clearAll();
  }

  private void start(Command c) {
    running = c;
    log.started(c);
    c.initialize();
  }

  private String[] loop() {
    SimHooks.stepTiming(0.02);
    running.execute();
    log.update();
    return log.active();
  }

  private static FollowPathCommand follow(EventMarker... markers) {
    PathConstraints limits = new PathConstraints(2, 2, 6, 6);
    PathPlannerPath path = new PathPlannerPath(
        PathPlannerPath.waypointsFromPoses(new Pose2d(1, 1, Rotation2d.kZero), new Pose2d(3, 1, Rotation2d.kZero)),
        List.of(), List.of(), List.of(), List.of(markers), limits, null, new GoalEndState(0, Rotation2d.kZero), false);
    path.name = "hub shoot";
    double at = 0.3;
    RobotConfig robot = new RobotConfig(50, 5, new ModuleConfig(0.05, 4.5, 1.1, DCMotor.getNEO(1).withReduction(6.75), 40, 1),
        new Translation2d(at, at), new Translation2d(at, -at), new Translation2d(-at, at), new Translation2d(-at, -at));
    return new FollowPathCommand(path, () -> new Pose2d(1, 1, Rotation2d.kZero), ChassisSpeeds::new, (speeds, feed) -> { },
        new PPHolonomicDriveController(new PIDConstants(5), new PIDConstants(5)), robot, () -> false);
  }

  @Test
  void anAutoShowsItsStepsByTheNamesTheyAreRegisteredBy() {
    boolean[] done = {false};
    NamedCommands.registerCommand("Shoot Hub", Commands.waitUntil(() -> done[0]));
    NamedCommands.registerCommand("Intake", Commands.sequence(Commands.idle().withName("Down"), Commands.none()));
    Command auto = new PathPlannerAuto(Commands.sequence(
        NamedCommands.getCommand("Shoot Hub"), NamedCommands.getCommand("Intake")));
    auto.setName("W auto");
    start(auto);
    assertArrayEquals(new String[] {"W auto||seq", "W auto/Shoot Hub#1||"}, loop());
    done[0] = true;
    loop();
    assertArrayEquals(new String[] {"W auto||seq", "W auto/Intake#2||seq", "W auto/Intake#2/Down#1||"}, loop(),
        "the registered command's own steps too");
    assertTrue(warnings.isEmpty(), warnings.toString());
  }

  @Test
  void aPathHasItsNameAndTheMarkersCommandsWhileTheyRun() {
    boolean[] done = {false};
    NamedCommands.registerCommand("Spin", Commands.waitUntil(() -> done[0]));
    NamedCommands.registerCommand("Feed", Commands.idle());
    start(follow(new EventMarker("spin", 0, NamedCommands.getCommand("Spin")),
        new EventMarker("feed", 0.5, NamedCommands.getCommand("Feed"))));
    String[] first = loop();
    assertEquals("Path hub shoot||path", first[0]);
    assertArrayEquals(new String[] {"Path hub shoot||path", "Path hub shoot/Spin||"}, first);
    done[0] = true;
    loop();
    assertArrayEquals(new String[] {"Path hub shoot||path"}, loop(), "Spin is done; Feed's marker is half way along");
    for (int i = 0; i < 100 && log.active().length < 2; i++) {
      loop();
    }
    assertArrayEquals(new String[] {"Path hub shoot||path", "Path hub shoot/Feed||"}, log.active());
    running.end(false);
    log.ended(running, false, null);
    // The same auto again, as in practice: the map was emptied, and the names come out the same.
    done[0] = false;
    start(running);
    assertArrayEquals(new String[] {"Path hub shoot||path", "Path hub shoot/Spin||"}, loop());
    assertTrue(warnings.isEmpty(), warnings.toString());
  }

  @Test
  void aTeamsOwnFunctionalCommandStaysAsItIs() {
    NamedCommands.registerCommand("Shoot Hub", Commands.idle());
    Command other = Commands.idle();
    start(new FunctionalCommand(other::initialize, other::execute, other::end, other::isFinished));
    assertArrayEquals(new String[] {"FunctionalCommand||"}, loop());
  }

  @Test
  void aPathPlannerThisCantReadIsSaidOnceAndTheRestStillShows() {
    CommandLog old = new CommandLog(null, warnings::add, (owner, name) -> {
      if (name.equals("autoCommand")) {
        throw new NoSuchFieldException(name);
      }
      return CommandLog.REFLECTION.find(owner, name);
    });
    assertEquals(1, warnings.size(), warnings.toString());
    assertTrue(warnings.get(0).contains("PathPlannerLib"), warnings.get(0));
    Command auto = new PathPlannerAuto(Commands.sequence(Commands.idle()));
    auto.setName("W auto");
    Command own = Commands.sequence(Commands.idle().withName("Aim")).withName("Score");
    old.started(auto);
    old.started(own);
    own.initialize();
    old.update();
    assertArrayEquals(new String[] {"W auto||", "Score||seq", "Score/Aim#1||"}, old.active(), Arrays.toString(old.active()));
    assertTrue(old.deep());
  }
}
