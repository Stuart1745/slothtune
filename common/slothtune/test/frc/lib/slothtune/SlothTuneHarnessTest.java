package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.hal.HAL;
import edu.wpi.first.math.geometry.Transform3d;
import edu.wpi.first.networktables.BooleanPublisher;
import edu.wpi.first.networktables.DoubleEntry;
import edu.wpi.first.networktables.DoubleArrayPublisher;
import edu.wpi.first.networktables.DoublePublisher;
import edu.wpi.first.networktables.IntegerPublisher;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringArrayPublisher;
import edu.wpi.first.networktables.StringPublisher;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/**
 * The harness end to end, over a real (local) NetworkTables instance, with this test playing both
 * the laptop tool and the Driver Station.
 */
class SlothTuneHarnessTest {
  private NetworkTableInstance nt;
  private FakeDrivetrain io;
  private SlothTune tune;
  private final double[] now = {100.0};
  private final Signals ds = new Signals();
  private final Ownership owner = new Ownership();
  private long seq;
  private double heartbeat;

  private IntegerPublisher cmdSeq;
  private IntegerPublisher cmdBoot;
  private StringPublisher cmdTest;
  private StringPublisher cmdModule;
  private StringArrayPublisher argKeys;
  private DoubleArrayPublisher argValues;
  private StringPublisher envMode;
  private DoublePublisher spaceFwd;
  private DoublePublisher spaceSide;
  private DoublePublisher hb;
  private BooleanPublisher guiDeadman;

  static final class Signals implements RobotSignals {
    boolean enabled = true;
    boolean auto;
    boolean fms;
    double stick;
    boolean deadman;
    boolean deadmanController = true;

    @Override
    public boolean deadmanControllerConnected() {
      return deadmanController;
    }

    @Override
    public boolean enabled() {
      return enabled;
    }

    @Override
    public boolean autonomous() {
      return auto;
    }

    @Override
    public boolean testMode() {
      return false;
    }

    @Override
    public boolean eStopped() {
      return false;
    }

    @Override
    public boolean fmsAttached() {
      return fms;
    }

    @Override
    public double driverStickMax() {
      return stick;
    }

    double[] port1Axes = {0.02, -0.01, 0, 0, 0, 0};
    int port1Buttons;

    @Override
    public double[] stickAxes(int port) {
      return port == 1 ? port1Axes.clone() : new double[0];
    }

    @Override
    public int stickButtons(int port) {
      return port == 1 ? port1Buttons : 0;
    }

    @Override
    public String stickName(int port) {
      return port == 1 ? "Controller (Xbox One For Windows)" : "";
    }

    @Override
    public boolean controllerDeadman() {
      return deadman;
    }

    double[] rio = new double[0];
    long[] pdh = new long[0];
    String pdhFirmware = "";
    int pdhCanId = -1;

    @Override
    public int pdhCanId() {
      return pdhCanId;
    }

    @Override
    public double[] rioHealth() {
      return rio.clone();
    }

    @Override
    public long[] pdhFaults() {
      return pdh.clone();
    }

    @Override
    public String pdhFirmware() {
      return pdhFirmware;
    }
  }

  static final class Ownership implements DriveOwnership {
    int acquired;
    int released;
    boolean held;

    @Override
    public void acquire() {
      acquired++;
      held = true;
    }

    @Override
    public void release() {
      released++;
      held = false;
    }

    @Override
    public boolean isHeld() {
      return held;
    }
  }

  /**
   * As on a robot, the hardware layer starts first. Starting it sets the clock back to zero: begun by the
   * first error a test reported, that made every value written after it older than the ones before, and
   * NetworkTables drops those.
   */
  @BeforeAll
  static void startHardware() {
    HAL.initialize(500, 0);
  }

  @BeforeEach
  void setUp() {
    nt = NetworkTableInstance.create();
    io = new FakeDrivetrain();
    SlothTuneConfig config = SlothTuneConfig.parse(
        "{\"driveFeedforward\": {\"backright\": {\"kS\": 0.2, \"kV\": 2.5, \"kA\": 0.4}},"
        + " \"cameras\": {\"front\": {\"x\": 0.3, \"y\": -0.1, \"z\": 0.5, \"pitch\": -15, \"yaw\": 10},"
        + " \"rear\": {\"x\": 0.3}}, \"advantageScopeTuning\": true}");
    tune = new SlothTune(io, nt, ds, () -> now[0], "test robot", config, false, owner, true);
    cmdSeq = nt.getIntegerTopic(SlothTuneTopics.CMD_SEQ).publish();
    cmdBoot = nt.getIntegerTopic(SlothTuneTopics.CMD_BOOT_ID).publish();
    cmdTest = nt.getStringTopic(SlothTuneTopics.CMD_TEST).publish();
    cmdModule = nt.getStringTopic(SlothTuneTopics.CMD_MODULE).publish();
    argKeys = nt.getStringArrayTopic(SlothTuneTopics.CMD_ARG_KEYS).publish();
    argValues = nt.getDoubleArrayTopic(SlothTuneTopics.CMD_ARG_VALUES).publish();
    envMode = nt.getStringTopic(SlothTuneTopics.ENV_MODE).publish();
    spaceFwd = nt.getDoubleTopic(SlothTuneTopics.ENV_SPACE_FORWARD).publish();
    spaceSide = nt.getDoubleTopic(SlothTuneTopics.ENV_SPACE_SIDE).publish();
    hb = nt.getDoubleTopic(SlothTuneTopics.CLIENT_HEARTBEAT).publish();
    guiDeadman = nt.getBooleanTopic(SlothTuneTopics.CLIENT_DEADMAN).publish();
  }

  @AfterEach
  void tearDown() {
    nt.close();
  }

  /** On blocks, as a person would set it up: the chassis held still, the deadman held. */
  private void onBlocks() {
    envMode.set("BLOCKS");
    io.chassisMoves = false;
    ds.deadman = true;
  }

  private void loop(int n) {
    for (int i = 0; i < n; i++) {
      io.step(0.02);
      now[0] += 0.02;
      hb.set(++heartbeat);
      tune.periodic();
    }
  }

  private void send(String test, String module, String... args) {
    String[] keys = new String[args.length / 2];
    double[] vals = new double[args.length / 2];
    for (int i = 0; i < keys.length; i++) {
      keys[i] = args[2 * i];
      vals[i] = Double.parseDouble(args[2 * i + 1]);
    }
    argKeys.set(keys);
    argValues.set(vals);
    cmdTest.set(test);
    cmdModule.set(module);
    cmdBoot.set(tune.bootId());
    cmdSeq.set(++seq);
  }

  private String ackMessage() {
    return nt.getStringTopic(SlothTuneTopics.ACK_MESSAGE).subscribe("").get();
  }

  private boolean ackAccepted() {
    return nt.getBooleanTopic(SlothTuneTopics.ACK_ACCEPTED).subscribe(false).get();
  }

  private long resultSeq() {
    return nt.getIntegerTopic(SlothTuneTopics.RESULT_SEQ).subscribe(-1).get();
  }

  private double[] data(String channel) {
    return nt.getDoubleArrayTopic(SlothTuneTopics.RESULT_DATA + channel).subscribe(new double[0]).get();
  }

  @Test
  void aCommandTakingTheDrivetrainMidTestStopsIt() {
    onBlocks();
    loop(2);
    send("steer_step", "FL", "hold_s", "0.3", "settle_s", "0.2");
    loop(10);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
    owner.held = false; // a button bound to the drive subsystem took it
    loop(2);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("Another command took the drivetrain"), tune.message());
  }

  @Test
  void steerStepOnBlocksRunsToTheEndAndPublishesEverySample() {
    onBlocks();
    loop(2);
    send("steer_step", "FL", "hold_s", "0.3", "settle_s", "0.2");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(200);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message());
    assertEquals(seq, resultSeq());
    double[] sp = data("m0.sp");
    double[] steer = data("m0.steer");
    assertTrue(sp.length > 100, "one row per loop with manual sampling");
    assertEquals(sp.length, steer.length);
    double start = sp[0];
    assertTrue(Arrays.stream(sp).anyMatch(v -> Math.abs(v - (start + 90)) < 1e-6), "the 90 degree step ran");
    assertEquals(1, owner.acquired);
    assertFalse(owner.held, "the driver gets the robot back");
    assertTrue(io.stopped);
    List<String> channels = Arrays.asList(
        nt.getStringArrayTopic(SlothTuneTopics.RESULT_CHANNELS).subscribe(new String[0]).get());
    assertEquals("t", channels.get(0));
    assertTrue(channels.contains("m0.motor"));
    assertFalse(channels.contains("m1.sp"), "only the module asked for");
  }

  @Test
  void aHotSteeringMotorStopsATestAndSaysWhich() {
    onBlocks();
    loop(2);
    send("steer_step", "FL", "hold_s", "2", "settle_s", "0.5");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(10);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
    io.steerMotors[1].tempC = 56; // a NEO 550 past its 55 C derate line
    // Decision 318: the guard reads temperature ten times a second, so within 0.1 s (5 loops) and one more.
    loop(6);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("frontright steer") && tune.message().contains("cool"),
        tune.message());
    loop(5); // the motor data goes out every fifth loop (decision 256)
    String[] names = nt.getStringArrayTopic(SlothTuneTopics.MOTORS_NAMES).subscribe(new String[0]).get();
    String[] stages = nt.getStringArrayTopic(SlothTuneTopics.MOTORS_STAGE).subscribe(new String[0]).get();
    assertEquals("frontright steer", names[1]);
    assertEquals("DERATE", stages[1]);
    assertEquals(10, io.steerMotors[1].limit, "half of its 20 A");
    assertFalse(owner.held, "the driver gets the robot back");
  }

  @Test
  void aThermalOverrideFromTheLaptopIsAcknowledgedOnlyForThisBoot() {
    loop(2);
    IntegerPublisher oSeq = nt.getIntegerTopic(SlothTuneTopics.MOTORS_OVERRIDE_SEQ).publish();
    IntegerPublisher oBoot = nt.getIntegerTopic(SlothTuneTopics.MOTORS_OVERRIDE_BOOT_ID).publish();
    StringPublisher oName = nt.getStringTopic(SlothTuneTopics.MOTORS_OVERRIDE_NAME).publish();
    DoublePublisher oSecs = nt.getDoubleTopic(SlothTuneTopics.MOTORS_OVERRIDE_SECONDS).publish();
    var ack = nt.getStringTopic(SlothTuneTopics.MOTORS_OVERRIDE_ACK_MESSAGE).subscribe("");
    oName.set("ALL");
    oSecs.set(15);
    oBoot.set(tune.bootId() + 1);
    oSeq.set(1);
    loop(2);
    assertTrue(ack.get().contains("earlier boot"), ack.get());
    oBoot.set(tune.bootId());
    oSeq.set(2);
    loop(2);
    assertTrue(ack.get().contains("Thermal override for every motor: 15 s"), ack.get());
    double[] left = nt.getDoubleArrayTopic(SlothTuneTopics.MOTORS_OVERRIDE_S).subscribe(new double[0]).get();
    assertEquals(4, left.length);
    assertTrue(left[0] > 14 && left[0] <= 15, Arrays.toString(left));
  }

  private double meta(String key) {
    String[] keys = nt.getStringArrayTopic(SlothTuneTopics.RESULT_META_KEYS).subscribe(new String[0]).get();
    double[] vals = nt.getDoubleArrayTopic(SlothTuneTopics.RESULT_META_VALUES).subscribe(new double[0]).get();
    for (int i = 0; i < keys.length; i++) {
      if (keys[i].equals(key)) {
        return vals[i];
      }
    }
    return Double.NaN;
  }

  private String notes() {
    return String.join(" | ", nt.getStringArrayTopic(SlothTuneTopics.RESULT_NOTES).subscribe(new String[0]).get());
  }

  @Test
  void slipTestFindsEachWheelsBreakawayAndPutsTheLimitBack() {
    double[] truth = {38, 42, 45, 41};
    io.wallSlipA = truth.clone();
    envMode.set("FIELD");
    ds.deadman = true;
    loop(2);
    send("slip", "ALL", "ceiling_a", "80"); // over the 60 A policy for a NEO of unknown version
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(900);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message() + " " + notes());
    for (int m = 0; m < 4; m++) {
      assertEquals(truth[m], meta("slip_a_m" + m), 0.5, "module " + m);
      assertTrue(io.slipping[m]);
    }
    assertEquals(60, meta("ceiling_a"), 1e-9, "never above the policy");
    assertEquals(List.of(60, 40), io.limitsSet, "raised for the run, then put back");
    assertEquals(0, meta("wall_lost"), 1e-9);
    assertFalse(owner.held);
  }

  @Test
  void theDriveBacklashTestPushesTheDiagonalsAgainstEachOtherBothWays() {
    // Decision 198: on the floor, front left and back right one way, the other diagonal the other.
    envMode.set("FIELD");
    ds.deadman = true;
    loop(2);
    send("drive_backlash", "ALL", "volts", "0.4");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(300);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message() + " " + notes());
    double[] phase = data("phase");
    double[] v0 = data("m0.volts");
    double[] v1 = data("m1.volts");
    double[] v3 = data("m3.volts");
    boolean sawBoth = false;
    int flips = 0;
    for (int i = 1; i < phase.length; i++) {
      if (phase[i] != 0 && Math.abs(v0[i]) > 0.3) {
        assertTrue(v0[i] * v1[i] < 0, "the diagonals push opposite ways (sample " + i + ")");
        assertTrue(v0[i] * v3[i] > 0, "front left and back right together (sample " + i + ")");
        sawBoth = true;
      }
      if (phase[i] * phase[i - 1] < 0) {
        flips++;
      }
    }
    assertTrue(sawBoth);
    assertEquals(DriveBacklashProcedure.PUSHES - 1, flips, "each push the other way");
    assertEquals(0.4, meta("push_volts"), 1e-9);
    assertTrue(io.stopped);
  }

  @Test
  void theDriveBacklashTestStopsIfTheRobotTurns() {
    envMode.set("FIELD");
    ds.deadman = true;
    loop(2);
    send("drive_backlash", "ALL");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(45);   // past the alignment, pushing
    io.heading += 5;   // the carpet let go
    loop(5);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("The robot moved"), tune.message());
  }

  @Test
  void theDriveBacklashTestIsFloorOnly() {
    onBlocks();
    loop(2);
    send("drive_backlash", "ALL");
    loop(1);
    assertFalse(ackAccepted(), "a free wheel has no slack to find");
  }

  @Test
  void aCarpetThatOutgripsTheCeilingIsReportedNotForced() {
    io.wallSlipA = new double[] {70, 70, 70, 70};
    envMode.set("FIELD");
    ds.deadman = true;
    loop(2);
    send("slip", "ALL", "ceiling_a", "50");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(900);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message());
    for (int m = 0; m < 4; m++) {
      assertTrue(Double.isNaN(meta("slip_a_m" + m)), "nothing slipped");
      assertEquals(50, meta("peak_a_m" + m), 0.5);
    }
    assertEquals(40, io.driveLimitA, 1e-9);
  }

  @Test
  void slipTestStopsIfTheRobotIsNotAgainstAWall() {
    envMode.set("FIELD");
    ds.deadman = true;
    loop(2);
    send("slip", "ALL");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(200);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message());
    assertEquals(1, meta("wall_lost"), 1e-9);
    assertTrue(notes().contains("driving, not slipping"), notes());
    assertEquals(40, io.driveLimitA, 1e-9);
  }

  @Test
  void slipTestIsRefusedOnBlocks() {
    onBlocks();
    loop(2);
    send("slip", "ALL");
    loop(1);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("cannot run"), ackMessage());
  }

  @Test
  void aCommandForAnEarlierRobotProgramIsIgnored() {
    onBlocks();
    loop(1);
    cmdTest.set("steer_step");
    cmdModule.set("ALL");
    cmdBoot.set(tune.bootId() + 1);
    cmdSeq.set(++seq);
    loop(3);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("earlier run"));
    assertEquals(SlothTune.State.IDLE, tune.state());
  }

  @Test
  void motionNeedsADeclaredEnvironment() {
    loop(1);
    send("steer_step", "ALL");
    loop(2);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("Say where the robot is"), ackMessage());
  }

  @Test
  void aMechanismTestStopsWhenOneOfItsControllersDropsOffTheCanBus() {
    // Decision 612: 611 watched only the drive and steering controllers.
    FakeMotorChannel lead = new FakeMotorChannel(60);
    FakeMotorChannel second = new FakeMotorChannel(60);
    second.follower = true;
    tune.motors().register("Shooter lead", lead, MotorKind.VORTEX, false);
    tune.motors().register("Shooter second", second, MotorKind.VORTEX, false);
    double[] speed = {0};
    tune.system("Shooter", TunableSystem.Kind.FLYWHEEL).units("RPM").motors("Shooter lead", "Shooter second")
        .velocity(() -> speed[0]).goal(v -> speed[0] = v).stop(() -> speed[0] = 0);
    onBlocks();
    String[] args = {"system", "0", "vmax", "3000", "amax", "2000", "a", "2000", "b", "3000"};
    loop(2);
    second.present = false;  // unplugged before it starts: what it measured would be one motor's
    loop(2);
    send("system_step", "ALL", args);
    loop(1);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("Shooter second controller isn't answering on the CAN bus"), ackMessage());
    second.present = true;
    loop(2);
    send("system_step", "ALL", args);
    loop(20);
    assertEquals(SlothTune.State.RUNNING, tune.state(), ackMessage() + tune.message());
    second.present = false;
    loop(2);
    assertEquals(SlothTune.State.ABORTED, tune.state(), tune.message());
    assertTrue(tune.message().contains("Shooter second controller stopped answering on the CAN bus"), tune.message());
    assertEquals(0, speed[0], "the mechanism is told to stop");
    send("drive_step", "ALL");  // the shooter isn't the drivetrain's: its missing motor stops no drive test
    loop(40);  // the lift check first
    assertEquals(SlothTune.State.RUNNING, tune.state(), ackMessage() + tune.message());
  }

  /** A pivot on its own relative encoder, homed, with one gain that lives in its SPARK. */
  private TunableSystem pivot(FakeMotorChannel motor, double[] pos, double[] kP) {
    tune.motors().register("Intake pivot", motor, MotorKind.VORTEX, false);
    TunableSystem s = tune.system("Intake pivot", TunableSystem.Kind.PIVOT).units("degrees").motors("Intake pivot")
        .position(() -> pos[0]).velocity(() -> 0).goal(g -> pos[0] = g).stop(() -> { })
        .gain("kP", () -> kP[0], v -> kP[0] = v, 0, 1);
    s.setLimits(0, 90, "moved by hand");
    return s;
  }

  @Test
  void aMechanismWhoseControllerIsOffTheBusIsNotHomedOnItsLastReading() {
    // Decision 615: its position reads the last value it sent, wherever a person has moved it since.
    FakeMotorChannel motor = new FakeMotorChannel(60);
    double[] pos = {12};
    TunableSystem s = pivot(motor, pos, new double[] {0.1});
    envMode.set("BLOCKS");
    ds.enabled = false;
    motor.present = false;
    loop(2);
    for (String test : new String[] {"system_home", "system_limits"}) {
      send(test, "ALL", "system", "0");
      loop(1);
      assertFalse(ackAccepted(), test);
      assertTrue(ackMessage().contains("Intake pivot controller isn't answering on the CAN bus"), ackMessage());
    }
    assertEquals(0, s.min, 1e-12, "its limits stay where they were");
    motor.present = true;
    loop(2);
    send("system_home", "ALL", "system", "0");
    loop(200);
    assertEquals(SlothTune.State.DONE, tune.state(), ackMessage() + tune.message());
    assertEquals(12, s.min, 1e-9);
  }

  @Test
  void aControllerThatRestartsMidTestStopsItNeedsHomingAndGetsItsGainsAgain() {
    // Decisions 616 and 617: back within half a second, so never missing, but its encoder reads zero.
    FakeMotorChannel motor = new FakeMotorChannel(60);
    double[] pos = {45};
    double[] kP = {0.1};
    TunableSystem s = pivot(motor, pos, kP);
    onBlocks();
    loop(2);
    nt.getDoubleTopic(SlothTuneTopics.SYSTEMS_GAINS + "Intake pivot/kP").publish().set(0.3);
    nt.getIntegerTopic(SlothTuneTopics.SYSTEMS_APPLY_BOOT_ID).publish().set(tune.bootId());
    nt.getIntegerTopic(SlothTuneTopics.SYSTEMS_APPLY_SEQ).publish().set(1);
    loop(2);
    assertEquals(0.3, kP[0], 1e-12);
    String[] args = {"system", "0", "vmax", "60", "amax", "120", "a", "20", "b", "70", "hold_s", "3"};
    send("system_step", "ALL", args);
    loop(30);
    assertEquals(SlothTune.State.RUNNING, tune.state(), ackMessage() + tune.message());
    assertNull(s.notReady());
    motor.resetFlag = true;  // its breaker blinked
    kP[0] = 0.1;             // what is saved in it
    loop(8);
    assertEquals(SlothTune.State.ABORTED, tune.state(), tune.message());
    assertTrue(tune.message().contains("Intake pivot controller lost power and restarted during the test"), tune.message());
    assertTrue(s.notReady().contains("Home Intake pivot first: its controller lost power"), s.notReady());
    assertEquals(0.1, kP[0], 1e-12, "left alone for a second: it may drop again");
    send("drive_step", "ALL");
    loop(1);
    assertTrue(ackMessage().contains("being sent to it again"), ackMessage());
    loop(60);
    assertEquals(0.3, kP[0], 1e-12, "the gain being tried is back");
    s.home(false, 0);
    assertNull(s.notReady(), "homed again");
    send("system_step", "ALL", args);
    loop(20);
    assertEquals(SlothTune.State.RUNNING, tune.state(), "an old restart stops nothing: " + ackMessage() + tune.message());
  }

  @Test
  void aSteeringControllerThatRestartsIsSetFromThePodsAbsoluteEncoder() {
    // Decision 618: its own encoder starts at zero, so the pod would point off by where it was.
    ds.enabled = false;
    loop(60);
    int before = io.applied.size();
    io.steerOff[1] = -77;
    io.steerMotors[1].resetFlag = true;
    loop(40);
    assertEquals(0, io.steerOff[1], 1e-12);
    assertEquals(1, io.seeds, "once, and only that pod");
    assertTrue(tune.motors().events().stream().anyMatch(e -> e.contains("set from the pod's absolute encoder")),
        tune.motors().events().toString());
    assertEquals(before, io.applied.size(), "no gain was being tried, so none is sent");

    io.seedFails = true;
    io.steerOff[2] = 40;
    io.steerMotors[2].resetFlag = true;
    loop(120);
    assertTrue(tune.motors().events().stream().anyMatch(e -> e.contains("may point the wrong way")),
        "said, when it didn't take");

    io.absoluteFeedback = true;
    int seeds = io.seeds;
    io.steerMotors[3].resetFlag = true;
    loop(60);
    assertEquals(seeds, io.seeds, "a pod that steers on its absolute encoder lost nothing");
  }

  @Test
  void aWheelsDistanceIsPutBackAfterItsDriveControllerRestarts() {
    // Decision 620: odometry takes the fall to zero as the wheel rolling all the way back.
    io.driveMotors = new FakeMotorChannel[] {
      new FakeMotorChannel(60), new FakeMotorChannel(60), new FakeMotorChannel(60), new FakeMotorChannel(60)};
    tune = new SlothTune(io, nt, ds, () -> now[0], "test robot", SlothTuneConfig.parse("{}"), false, owner, true);
    ds.enabled = false;
    io.position[1] = 30;
    loop(20);
    io.position[1] = 0;     // the code starting: YAGSL sets them all to zero
    loop(200);
    assertEquals(0, io.distancesSet, "not in the first seconds");

    java.util.Arrays.fill(io.position, -12);
    loop(5);
    java.util.Arrays.fill(io.position, 0);
    loop(120);
    assertEquals(0, io.distancesSet, "code set the wheels to zero: no controller restarted");

    java.util.Arrays.fill(io.position, -12);
    loop(5);
    io.position[1] = 0.1;   // it came back, and the wheel has rolled a little since
    loop(3);
    assertEquals(0, io.distancesSet, "not before the controller says it restarted");
    io.driveMotors[1].resetFlag = true;
    loop(40);
    assertEquals(-11.9, io.position[1], 1e-9);
    assertEquals(1, io.distancesSet, "once, and only that wheel");
    assertTrue(tune.motors().events().stream().anyMatch(e -> e.contains("place on the field holds")),
        tune.motors().events().toString());

    io.seedFails = true;
    io.position[2] = 0;
    io.driveMotors[2].resetFlag = true;
    loop(120);
    assertTrue(io.distancesSet <= 5, "it gives up: " + io.distancesSet);
    assertTrue(tune.motors().events().stream().anyMatch(e -> e.contains("until a camera sees a tag")),
        "said, when it didn't take");
  }

  @Test
  void aGyroThatRestartsIsSaidWithItsHeadingBeforeAndAfter() {
    // Decision 621. Switching the robot on is no restart.
    ds.enabled = false;
    io.gyroStarting = true;
    loop(30);
    io.gyroStarting = false;
    loop(100);
    assertTrue(tune.motors().events().stream().noneMatch(e -> e.contains("gyro")), tune.motors().events().toString());

    io.heading = 143;
    loop(100);
    io.gyroStarting = true;   // for one look only: its two flags changing
    loop(4);
    io.gyroStarting = false;
    loop(20);
    assertTrue(tune.motors().events().stream().noneMatch(e -> e.contains("gyro")), tune.motors().events().toString());

    io.heading = 2;           // it falls a moment before the gyro says why
    loop(4);
    io.gyroStarting = true;
    loop(100);
    assertEquals(1, tune.motors().events().stream()
        .filter(e -> e.contains("The gyro lost power for a moment and restarted")).count(), "once");
    io.gyroStarting = false;
    loop(10);
    assertTrue(tune.motors().events().stream().anyMatch(e -> e.contains("read 143 degrees just before and 2 now")),
        tune.motors().events().toString());
  }

  @Test
  void gainsBeingTriedAreSentAgainAfterARestartButNeverOnAMatchField() {
    loop(1);
    nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kP").publish().set(0.02);
    nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).publish().set(tune.bootId());
    nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).publish().set(1);
    loop(2);
    assertEquals(0.02, io.steerPid[0], 1e-12);
    io.applied.clear();
    ds.fms = true;
    io.steerMotors[0].resetFlag = true;
    loop(100);
    assertFalse(io.applied.contains("steerPid:0"), "not on a match field: " + io.applied);
    ds.fms = false;
    loop(60);
    assertTrue(io.applied.contains("steerPid:0") && io.applied.contains("steerPid:3"), io.applied.toString());
    assertEquals(0.02, io.podSteerPid[0][0], 1e-12);
    int n = io.applied.size();
    loop(100);
    assertEquals(n, io.applied.size(), "once");
  }

  @Test
  void aTestThatCannotStartStopsWithoutEndingTheRobotProgram() {
    // Review 12-02: a throw in a test's start once threw out of robotPeriodic, ending the robot program.
    tune.system("Broken", TunableSystem.Kind.FLYWHEEL).units("RPM")
        .velocity(() -> { throw new IllegalStateException("no encoder"); })
        .goal(v -> { }).stop(() -> { });
    onBlocks();
    loop(2);
    send("system_step", "ALL", "system", "0", "vmax", "100", "amax", "1000", "a", "50", "b", "80");
    assertDoesNotThrow(() -> loop(5));
    assertEquals(SlothTune.State.ABORTED, tune.state(), tune.message());
    assertTrue(tune.message().contains("could not start"), tune.message());
    assertDoesNotThrow(() -> loop(5));
  }

  @Test
  void aFloorSpaceThatIsNotANumberIsNoSpace() {
    // Review 12-02: NaN slipped through Math.max and every space check (NaN < 1.5 is false).
    envMode.set("FIELD");
    spaceFwd.set(Double.NaN);
    spaceSide.set(Double.NaN);
    ds.deadman = true;
    loop(2);
    send("straight", "ALL");
    loop(2);
    assertFalse(ackAccepted(), ackMessage());
    assertTrue(ackMessage().contains("60 in"), ackMessage());
  }

  @Test
  void straightLineIsRefusedOnBlocks() {
    onBlocks();
    loop(1);
    send("straight", "ALL");
    loop(2);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("on the floor"), ackMessage());
  }

  @Test
  void aSecondCommandWhileBusyIsRefusedAndTheFirstCarriesOn() {
    onBlocks();
    loop(1);
    send("steer_step", "ALL");
    loop(5);
    send("drive_step", "ALL");
    loop(1);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().startsWith("Busy"));
    assertEquals(SlothTune.State.RUNNING, tune.state());
  }

  @Test
  void disablingMidRunAbortsCleanlyAndStillPublishesTheData() {
    onBlocks();
    loop(1);
    send("steer_step", "ALL");
    loop(30);
    ds.enabled = false;
    loop(2);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("disabled"));
    assertEquals(seq, resultSeq());
    assertEquals("ABORTED", nt.getStringTopic(SlothTuneTopics.RESULT_OUTCOME).subscribe("").get());
    assertTrue(data("m0.sp").length > 10);
    assertFalse(owner.held);
  }

  @Test
  void theChassisTurningOnBlocksStopsTheTest() {
    onBlocks();
    loop(1);
    send("drive_step", "ALL");
    loop(10);
    io.injectedYawRate = 60;
    loop(20);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("NOT on blocks"), tune.message());
  }

  @Test
  void onBlocksNothingSpinsUntilTheDeadmanIsHeld() {
    onBlocks();
    ds.deadman = false;
    loop(1);
    send("drive_step", "ALL");
    loop(10);
    assertTrue(ackAccepted(), ackMessage());
    assertEquals(SlothTune.State.WAITING, tune.state());
    assertTrue(tune.message().contains("deadman"), tune.message());
    assertEquals(0, io.speed[0], 1e-9);
    ds.deadman = true;
    loop(30); // the lift check first: a 0.12 s pulse, then the wheels coast still
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
    loop(10);
    ds.deadman = false;
    loop(1);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("Deadman released"), tune.message());
  }

  @Test
  void aRobotOnTheFloorCalledBlocksStopsWhenItsWheelsCarryIt() {
    // B1 in the review: a drive test on carpet, told "blocks", drove 1.4 m without one abort.
    onBlocks();
    io.chassisMoves = true; // it is really on the floor,
    // so each wheel speeds up like one pushing a quarter of a 55 kg robot (kA/kV, about 0.13 s). The
    // lift check is an open-loop pulse, so whatever gains the test would use don't matter.
    io.driveLagS = 0.13;
    loop(1);
    send("drive_step", "ALL");
    loop(200);
    assertEquals(SlothTune.State.ABORTED, tune.state(), tune.message());
    assertTrue(tune.message().startsWith("NOT on blocks"), tune.message());
    // The lift check stops it before the test itself starts: a pulse of a few centimeters.
    assertTrue(tune.message().contains("short pulse"), tune.message());
    double travel = Math.hypot(io.x, io.y);
    assertTrue(travel < 0.15, "stopped within a few centimeters: " + travel);
  }

  @Test
  void onBlocksTheLiftCheckPassesAndTheTestRuns() {
    onBlocks();
    loop(1);
    send("drive_step", "ALL");
    loop(3);
    assertEquals(SlothTune.State.WAITING, tune.state());
    assertTrue(tune.message().contains("off the floor"), tune.message());
    loop(30);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
  }

  @Test
  void aLiftCheckThatCanJudgeOnlyTwoWheelsStopsAndSaysWhy() {
    // Two drive motors read no current: the two left can't vouch that the robot is off the floor.
    onBlocks();
    io.noCurrent[1] = true;
    io.noCurrent[3] = true;
    loop(1);
    send("drive_step", "ALL");
    loop(30);
    assertEquals(SlothTune.State.ABORTED, tune.state(), tune.message());
    assertTrue(tune.message().startsWith("Couldn't tell the wheels are off the ground"), tune.message());
    assertTrue(tune.message().contains("only 2 of 4") && tune.message().contains("frontright, backright"),
        tune.message());
    assertTrue(tune.message().contains("too little"), "says why: " + tune.message());
    assertEquals(0, io.volts[0], 1e-9, "the pulse stopped");
  }

  @Test
  void aLiftCheckThatCanJudgeNoWheelIsNoPass() {
    onBlocks();
    Arrays.fill(io.noCurrent, true);
    loop(1);
    send("drive_step", "ALL");
    loop(30);
    assertEquals(SlothTune.State.ABORTED, tune.state(), tune.message());
    assertTrue(tune.message().contains("only 0 of 4"), tune.message());
  }

  @Test
  void threeJudgedWheelsAreEnoughForTheLiftCheck() {
    onBlocks();
    io.noCurrent[2] = true;
    loop(1);
    send("drive_step", "ALL");
    loop(30);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
  }

  @Test
  void lettingGoMidPulseStopsTheLiftCheck() {
    onBlocks();
    loop(1);
    send("drive_step", "ALL");
    loop(4); // inside the 0.12 s pulse
    ds.deadman = false;
    loop(1);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().startsWith("Stopped during the lift check"), tune.message());
    assertEquals(0, io.volts[0], 1e-9, "the motors stopped");
  }

  @Test
  void aSteeringTestOnBlocksNeedsNoLiftCheck() {
    onBlocks();
    loop(1);
    send("steer_step", "FL", "hold_s", "0.3", "settle_s", "0.2");
    loop(3);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
  }

  @Test
  void onTheFieldNothingMovesUntilTheDeadmanIsHeld() {
    envMode.set("FIELD");
    spaceFwd.set(6);
    spaceSide.set(6);
    loop(1);
    send("drive_step", "ALL");
    loop(10);
    assertTrue(ackAccepted(), ackMessage());
    assertEquals(SlothTune.State.WAITING, tune.state());
    assertTrue(tune.message().contains("deadman"));
    assertEquals(0, io.speed[0], 1e-9);
    ds.deadman = true;
    loop(3);
    assertEquals(SlothTune.State.RUNNING, tune.state());
    loop(20);
    ds.deadman = false;
    loop(1);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("Deadman released"));
  }

  @Test
  void guiDeadmanOnlyCountsWhileTheLaptopIsAlive() {
    envMode.set("FIELD");
    spaceFwd.set(6);
    spaceSide.set(6);
    guiDeadman.set(true);
    loop(1);
    send("spin", "ALL");
    loop(5);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
    // the laptop freezes: heartbeat stops, deadman topic still reads true
    for (int i = 0; i < 40; i++) {
      io.step(0.02);
      now[0] += 0.02;
      tune.periodic();
    }
    assertEquals(SlothTune.State.ABORTED, tune.state());
  }

  /** Decision 593: one laptop's own heartbeat and Hold to run, as link.py writes them. */
  private final class Laptop {
    final String id;
    final DoublePublisher beat;
    final BooleanPublisher hold;
    double n;

    Laptop(String id) {
      this.id = id;
      beat = nt.getDoubleTopic(SlothTuneTopics.CLIENT + id + "/Heartbeat").publish();
      hold = nt.getBooleanTopic(SlothTuneTopics.CLIENT + id + "/Deadman").publish();
    }

    void send(String test) {
      nt.getStringTopic(SlothTuneTopics.CMD_LAPTOP).publish().set(id + ":" + (seq + 1));
      SlothTuneHarnessTest.this.send(test, "ALL");
    }
  }

  /** The shared heartbeat goes on (another laptop writes it); only the laptops given here beat. */
  private void loopWith(int n, Laptop... there) {
    for (int i = 0; i < n; i++) {
      for (Laptop l : there) {
        l.beat.set(++l.n);
      }
      loop(1);
    }
  }

  private void onTheField() {
    envMode.set("FIELD");
    spaceFwd.set(6);
    spaceSide.set(6);
  }

  @Test
  void aTestStopsWhenTheLaptopThatStartedItIsGoneThoughAnotherIsThere() {
    onTheField();
    Laptop a = new Laptop("aaaa1111");
    Laptop b = new Laptop("bbbb2222");
    guiDeadman.set(true); // held on the first laptop when it dropped: the robot keeps the last value
    a.hold.set(true);
    loopWith(1, a, b);
    a.send("spin");
    loopWith(10, a, b);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
    loopWith(40, b);
    assertEquals(SlothTune.State.ABORTED, tune.state(), tune.message());
    // The other laptop can then run its own, with its own Hold to run.
    b.send("spin");
    loopWith(10, b);
    assertEquals(SlothTune.State.WAITING, tune.state(), "the first laptop's hold isn't this one's");
    b.hold.set(true);
    loopWith(10, b);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
  }

  @Test
  void anotherLaptopsHoldToRunNeitherRunsNorStopsThisOnesTest() {
    onTheField();
    Laptop a = new Laptop("aaaa1111");
    Laptop b = new Laptop("bbbb2222");
    loopWith(1, a, b);
    a.send("spin");
    b.hold.set(true);
    guiDeadman.set(true);
    loopWith(10, a, b);
    assertEquals(SlothTune.State.WAITING, tune.state(), tune.message());
    a.hold.set(true);
    b.hold.set(false);
    guiDeadman.set(false); // the other laptop writes "not held" on the shared one
    loopWith(10, a, b);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
    a.hold.set(false);
    loopWith(1, a, b);
    assertEquals(SlothTune.State.ABORTED, tune.state());
  }

  @Test
  void aCommandLinesTestRunsOnThePagesHoldAndStopsIfThePageGoes() {
    // The session's steps: a command starts the test, a person holds Hold to run on the page.
    onTheField();
    Laptop page = new Laptop("aaaa1111");
    page.hold.set(false);
    DoublePublisher beat = nt.getDoubleTopic(SlothTuneTopics.CLIENT + "cccc3333/Heartbeat").publish();
    double[] n = {0};
    java.util.function.BiConsumer<Integer, Boolean> run = (loops, pageThere) -> {
      for (int i = 0; i < loops; i++) {
        beat.set(++n[0]);
        if (pageThere) {
          loopWith(1, page);
        } else {
          loopWith(1);
        }
      }
    };
    run.accept(2, true);
    nt.getStringTopic(SlothTuneTopics.CMD_LAPTOP).publish().set("cccc3333:" + (seq + 1));
    send("spin", "ALL");
    run.accept(10, true);
    assertEquals(SlothTune.State.WAITING, tune.state(), ackMessage() + tune.message());
    page.hold.set(true);
    guiDeadman.set(true);
    run.accept(10, true);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
    run.accept(40, false); // the page's laptop drops with the button held
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("Deadman released"), tune.message());
  }

  @Test
  void twoLaptopsCommandsAtOnceAreRefusedNotMixed() {
    onTheField();
    Laptop a = new Laptop("aaaa1111");
    loopWith(1, a);
    // The other laptop has written its own command over this one's, and not sent it yet.
    nt.getStringTopic(SlothTuneTopics.CMD_LAPTOP).publish().set("bbbb2222:900");
    send("spin", "ALL");
    loopWith(1, a);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("Two laptops"), ackMessage());
    // An older Sloth Tune sends no id: what a newer one left there doesn't stop it.
    a.send("gyro_identify");
    loopWith(1, a);
    guiDeadman.set(true);
    send("spin", "ALL");
    loopWith(10);
    assertEquals(SlothTune.State.RUNNING, tune.state(), ackMessage() + tune.message());
  }

  @Test
  void flatOutOnTheFloorRaisesThisRunsCapToTheTopSpeed() {
    // Decisions 266-267: normal keeps the laptop's cap (1.0 m/s, the default); flat out runs up to
    // min(maxSpeedCapMps, the robot's top speed): 3.0 m/s here, the library default, under 4.12 m/s.
    envMode.set("FIELD");
    spaceFwd.set(10);
    spaceSide.set(10);
    ds.deadman = true;
    loop(2);
    send("spin", "ALL", "level", "2", "duration_s", "1");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(400);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message() + " " + notes());
    assertEquals(3.0, meta("speed_cap"), 1e-9);
    assertEquals(2, meta("level"), 1e-9);
    assertEquals(3.0 / SpinProcedure.maxRadius(io), meta("omega"), 1e-9);

    send("spin", "ALL", "duration_s", "1");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(400);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message() + " " + notes());
    assertEquals(1.0, meta("speed_cap"), 1e-9, "no level: the laptop's cap, as before");
    assertEquals(1, meta("level"), 1e-9);
  }

  @Test
  void driverTouchingTheSticksTakesTheRobotBack() {
    onBlocks();
    loop(1);
    send("drive_step", "ALL");
    loop(10);
    ds.stick = 0.6;
    loop(1);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertFalse(owner.held);
  }

  @Test
  void captureRunsDisabledAndCoastIsAlwaysUndone() {
    ds.enabled = false;
    loop(1);
    send("capture", "ALL", "duration_s", "0.5", "coast", "1");
    loop(40);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message());
    assertEquals(List.of("coast=true", "coast=false"),
        io.applied.stream().filter(s -> s.startsWith("coast")).toList());
    assertEquals(0, owner.acquired, "a capture never takes the drivetrain");
  }

  @Test
  void enablingWhileCoastingEndsTheCapture() {
    ds.enabled = false;
    loop(1);
    send("capture", "ALL", "duration_s", "30", "coast", "1");
    loop(5);
    ds.enabled = true;
    loop(2);
    assertEquals(SlothTune.State.DONE, tune.state());
    assertFalse(io.coast);
  }

  @Test
  void aPartThatFailsEveryLoopDoesNotStopTheRest() {
    // Decision 591: vision throwing on every loop used to stop everything after it, for the whole match.
    tune.setVisionSource(new VisionSource() {
      @Override
      public List<Observation> poll() {
        throw new IllegalStateException("a camera answered with something odd");
      }

      @Override
      public List<TagSighting> sightings() {
        return List.of();
      }
    });
    loop(1);
    DoublePublisher kp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kP").publish();
    IntegerPublisher apply = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).publish();
    IntegerPublisher boot = nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).publish();
    kp.set(0.02);
    boot.set(tune.bootId());
    apply.set(1);
    loop(2);
    assertEquals(0.02, io.steerPid[0], 1e-12, "the gains come after vision in the loop");
    assertEquals(3, tune.partErrorCount(), "and nothing else failed");
  }

  @Test
  void aSettingThatThrowsAsItIsAppliedDoesNotStopTheRobotFromStarting() {
    io.throwsOnFeedforward = true;
    SlothTuneConfig config = SlothTuneConfig.parse("{\"driveFeedforward\": {\"backright\": {\"kS\": 0.2, \"kV\": 2.5}},"
        + " \"podGains\": {\"frontleft\": {\"steer\": {\"p\": 0.03}}}}");
    SlothTune t = new SlothTune(io, nt, ds, () -> now[0], "test robot", config, false, owner, true);
    String said = String.join("\n", nt.getStringArrayTopic(SlothTuneTopics.STARTUP_REPORT).subscribe(new String[0]).get());
    assertTrue(said.contains("driveFeedforward wasn't applied"), said);
    assertEquals(0.03, io.podSteerPid[0][0], 1e-12, "the settings after it are");
    t.periodic();
  }

  @Test
  void liveGainsApplyTogetherAndRefuseOutOfRangeGroupsWhole() {
    loop(1);
    DoublePublisher kp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kP").publish();
    DoublePublisher kd = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kD").publish();
    DoublePublisher driveKp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Drive/kP").publish();
    IntegerPublisher apply = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).publish();
    IntegerPublisher boot = nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).publish();
    kp.set(0.02);
    kd.set(0.05);
    driveKp.set(50); // absurd
    boot.set(tune.bootId());
    apply.set(1);
    loop(2);
    assertArrayEquals(new double[] {0.02, 0, 0.05, 0}, io.steerPid, 1e-12);
    assertEquals(0.002, io.drivePid[0], 1e-12, "the out-of-range group never reached the motor");
    String status = nt.getStringTopic(SlothTuneTopics.GAINS_APPLY_STATUS).subscribe("").get();
    assertTrue(status.contains("REFUSED") && status.contains("Drive/kP"), status);
    double echoed = nt.getDoubleTopic(SlothTuneTopics.GAINS_APPLIED + "Drive/kP").subscribe(-1).get();
    assertEquals(0.002, echoed, 1e-12, "the echo shows what is really running");
  }

  @Test
  void onePodsGainsChangeThatPodOnlyAndTheSharedGainsResetEveryPod() {
    loop(1);
    String fl = io.moduleName(0);
    DoublePublisher podKp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Pod/" + fl + "/Steer/kP").publish();
    DoublePublisher kp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kP").publish();
    IntegerPublisher apply = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).publish();
    IntegerPublisher boot = nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).publish();
    boot.set(tune.bootId());
    podKp.set(0.03);
    apply.set(1);
    loop(2);
    assertArrayEquals(new double[] {0.03, 0, 0.001, 0}, io.podSteerPid[0], 1e-12, "the pod's own, the rest kept");
    assertNull(io.podSteerPid[1], "the other pods untouched");
    assertEquals(0.01, io.steerPid[0], 1e-12, "the shared gains untouched");
    double echoed = nt.getDoubleTopic(SlothTuneTopics.GAINS_APPLIED + "Pod/" + fl + "/Steer/kP").subscribe(-1).get();
    assertEquals(0.03, echoed, 1e-12);
    // The shared gains go to every pod, and every pod's echo says so.
    kp.set(0.02);
    apply.set(2);
    loop(2);
    assertNull(io.podSteerPid[0], "the shared gains replaced the pod's own");
    echoed = nt.getDoubleTopic(SlothTuneTopics.GAINS_APPLIED + "Pod/" + fl + "/Steer/kP").subscribe(-1).get();
    assertEquals(0.02, echoed, 1e-12);
  }

  @Test
  void aPodsOwnGainKeepsTheSharedOnesItDoesNotGive() {
    assertArrayEquals(new double[] {0.03, 0, 0.002, 0},
        SlothTune.merge(new double[] {0.03, Double.NaN, 0.002, Double.NaN}, new double[] {0.01, 0, 0.001, 0}), 1e-12);
  }

  @Test
  void aGainChangeCarriesItsReasonIntoTheLog() {
    loop(1);
    assertEquals("the values in the files, at startup", tune.gainsReason());
    DoublePublisher kp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kP").publish();
    StringPublisher why = nt.getStringTopic(SlothTuneTopics.GAINS_REASON).publish();
    IntegerPublisher apply = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).publish();
    IntegerPublisher boot = nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).publish();
    boot.set(tune.bootId());
    kp.set(0.015);
    why.set("Tune tab, advice: Steering overshoots 18%");
    apply.set(1);
    loop(2);
    assertEquals(0.015, io.steerPid[0], 1e-12);
    assertEquals("Tune tab, advice: Steering overshoots 18%", tune.gainsReason());
    kp.set(0.012);
    why.set("");
    apply.set(2);
    loop(2);
    assertEquals("from the laptop, no reason given", tune.gainsReason());
  }

  @Test
  void changingTheEnvironmentMidTestStopsIt() {
    onBlocks();
    loop(2);
    send("steer_step", "FL", "hold_s", "2", "settle_s", "0.5");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(10);
    assertEquals(SlothTune.State.RUNNING, tune.state(), tune.message());
    envMode.set("UNSET"); // what someone would naturally do when it looks wrong
    loop(2);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("environment changed"), tune.message());
    assertTrue(io.stopped);
  }

  @Test
  void noGainChangesWithTheFmsAttached() {
    ds.fms = true;
    loop(1);
    DoublePublisher kp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kP").publish();
    IntegerPublisher apply = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).publish();
    IntegerPublisher boot = nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).publish();
    kp.set(0.02);
    boot.set(tune.bootId());
    apply.set(1);
    loop(2);
    assertEquals(0.01, io.steerPid[0], 1e-12, "a match is no time to change gains");
    String status = nt.getStringTopic(SlothTuneTopics.GAINS_APPLY_STATUS).subscribe("").get();
    assertTrue(status.contains("REFUSED") && status.contains("FMS"), status);
    double echoed = nt.getDoubleTopic(SlothTuneTopics.GAINS_APPLIED + "Steer/kP").subscribe(-1).get();
    assertEquals(0.01, echoed, 1e-12);
  }

  @Test
  void aCaptureStopsWhenTheFmsAttaches() {
    ds.enabled = false;
    loop(1);
    send("capture", "ALL", "duration_s", "30");
    loop(5);
    ds.fms = true;
    loop(2);
    assertEquals(SlothTune.State.ABORTED, tune.state());
    assertTrue(tune.message().contains("FMS"), tune.message());
  }

  @Test
  void startupConfigAppliesMeasuredFeedforwardByModuleName() {
    assertArrayEquals(new double[] {0.2, 2.5, 0.4}, io.ff[3], 1e-12);
    assertArrayEquals(new double[] {0, 2.9, 0}, io.ff[0], 1e-12);
  }

  @Test
  void thePdhMapPulsesOneMotorAtATimeAndRecordsEveryChannel() {
    // Drive motor m on PDH port 2m, steering motor m on port 2m + 1; a steady 3 A on port 20.
    tune.setPdhSource(() -> {
      double[] a = new double[24];
      for (int m = 0; m < 4; m++) {
        a[2 * m] = Math.abs(io.driveVolts(m)) * 0.5;
        a[2 * m + 1] = Math.abs(io.steerSetpointDeg(m) - io.steerDeg(m)) > 1 ? 1.5 : 0;
      }
      a[20] = 3;
      return a;
    });
    io.chassisMoves = false; // on blocks
    onBlocks();
    loop(2);
    send("pdh_map", "ALL");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(700);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message());
    double[] slot = data("slot");
    double[] on = data("on");
    double[] p2 = data("pdh2");
    assertEquals(24, Arrays.stream(nt.getStringArrayTopic(SlothTuneTopics.RESULT_CHANNELS)
        .subscribe(new String[0]).get()).filter(c -> c.startsWith("pdh")).count());
    // The PDH snapshot is taken at the start of a loop, so it lags the command by one sample.
    for (int i = 1; i < slot.length; i++) {
      boolean pulsedNowOrJustBefore = (slot[i] == 2 && on[i] == 1) || (slot[i - 1] == 2 && on[i - 1] == 1);
      if (!pulsedNowOrJustBefore) {
        assertTrue(p2[i] < 0.01, "port 2 only draws while its own motor is pulsed (sample " + i + ")");
      }
    }
    assertTrue(Arrays.stream(p2).max().orElse(0) > 1, "and it does draw then");
    assertTrue(io.stopped);
  }

  @Test
  void theControllerCheckRecordsWhatTheRobotReceives() {
    ds.enabled = false;
    loop(2);
    send("controller", "ALL", "port", "1", "duration_s", "1");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    for (int i = 0; i < 80 && tune.state() != SlothTune.State.DONE; i++) {
      ds.port1Buttons = (i / 10) % 2 == 0 ? 0b10 : 0; // B pressed and released
      loop(1);
    }
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message());
    double[] a0 = data("a0");
    double[] b = data("buttons");
    assertTrue(a0.length > 10);
    assertEquals(0.02, a0[0], 1e-12);
    assertTrue(Arrays.stream(b).anyMatch(v -> v == 2) && Arrays.stream(b).anyMatch(v -> v == 0));
    assertEquals(1, meta("port"), 1e-12);
    assertTrue(notes().contains("Xbox One"), notes());
  }

  @Test
  void theJoystickCheckRefusesAnEmptyPort() {
    ds.enabled = false;
    loop(2);
    send("controller", "ALL", "port", "3");
    loop(1);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("No joystick on Driver Station port 3"), ackMessage());
  }

  @Test
  void wheelTestsRecordTheBatteryAsThePdhSeesIt() {
    // A 12.6 V battery that sags 20 milliohms per amp; the drive motors draw 3 A per volt.
    double[] amps = {0};
    tune.setPdhSource(() -> new double[24]);
    tune.setPdhPowerSource(() -> new double[] {12.6 - 0.020 * amps[0], amps[0]});
    io.chassisMoves = false;
    onBlocks();
    loop(2);
    send("pdh_map", "ALL");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    for (int i = 0; i < 900 && tune.state() != SlothTune.State.DONE; i++) {
      double sum = 0;
      for (int m = 0; m < 4; m++) {
        sum += Math.abs(io.driveVolts(m)) * 3;
      }
      amps[0] = sum;
      loop(1);
    }
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message());
    double[] v = data("pdh_v");
    double[] a = data("ibatt");
    assertTrue(v.length > 10 && v.length == a.length);
    assertTrue(Arrays.stream(a).max().orElse(0) > 5, "it saw the motors draw");
    for (int i = 0; i < v.length; i++) {
      assertEquals(12.6 - 0.020 * a[i], v[i], 1e-9, "volts and amps are from the same loop");
    }
    assertTrue(Double.isNaN(meta("comp_volts")), "the fake drivetrain does not compensate");
  }

  @Test
  void onAVortexTheBlocksPulsesDoNotTripTheOverspeedStopAtTheDefaultCap() {
    // 4 V spins a free Vortex wheel at 5.50:1 to 1.64 m/s; the speed cap is 1.0. The stop must
    // allow for the volts the test itself commands, or the PDH finder can never finish.
    io.freeSpeedMps = 4.92;
    tune.setPdhSource(() -> new double[24]);
    io.chassisMoves = false;
    onBlocks();
    loop(2);
    send("pdh_map", "ALL");
    loop(1);
    assertTrue(ackAccepted(), ackMessage());
    loop(700);
    assertEquals(SlothTune.State.DONE, tune.state(), tune.message());
  }

  @Test
  void thePdhMapRefusesWithoutAPdhToRead() {
    onBlocks();
    loop(2);
    send("pdh_map", "ALL");
    loop(1);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("No PDH currents"), ackMessage());
  }

  @Test
  void cameraMountsComeFromTheConfigAndAnIncompleteOneIsNotUsed() {
    Transform3d front = tune.cameraMount("front").orElseThrow();
    assertEquals(0.3, front.getX(), 1e-12);
    assertEquals(-0.1, front.getY(), 1e-12);
    assertEquals(0.5, front.getZ(), 1e-12);
    assertEquals(-15, Math.toDegrees(front.getRotation().getY()), 1e-9, "pitch, negative looking up");
    assertEquals(10, Math.toDegrees(front.getRotation().getZ()), 1e-9);
    assertTrue(tune.cameraMount("rear").isEmpty(), "x alone is not a mount");
    assertTrue(tune.cameraMount("left").isEmpty());
  }

  private VisionSource oneGoodPose() {
    return new VisionSource() {
      @Override
      public List<Observation> poll() {
        double[] p = io.pose();
        return List.of(new Observation(p[0] + 0.05, p[1], 0.0, p[2], now[0], 2, 0.05, 2.0, "front"));
      }
    };
  }

  @Test
  void visionPosesStayOutOfThePoseEstimatorUntilSwitchedOn() {
    tune.setVisionSource(oneGoodPose());
    loop(10);
    assertEquals(0, io.visionFed.size(), "off by default: a wrong mount would pull the pose off");
    assertEquals(0, tune.visionPosesFed());
  }

  @Test
  void switchedOnAcceptedPosesFeedThePoseEstimatorWithTheirTrust() {
    SlothTuneConfig on = SlothTuneConfig.parse("{\"vision\": {\"cameras\": [\"front\"], \"feedPoseEstimator\": true},"
        + " \"cameras\": {\"front\": {\"x\": 0.3, \"y\": 0, \"z\": 0.5}}}");
    tune = new SlothTune(io, nt, ds, () -> now[0], "test robot", on, false, owner, true);
    tune.setVisionSource(oneGoodPose());
    loop(10);
    assertTrue(io.visionFed.size() >= 5, "fed " + io.visionFed.size());
    double[] f = io.visionFed.get(0);
    assertEquals(0.02 + 0.04 * 4 / 2, f[4], 1e-9, "two tags at 2 m");
    assertEquals(tune.visionPosesFed(), io.visionFed.size());
    assertEquals(List.of("front"), tune.visionCameras());
  }

  @Test
  void everyTagInTheNewestFramesIsPublishedForCalibration() {
    tune.setVisionSource(new VisionSource() {
      @Override
      public List<Observation> poll() {
        return List.of();
      }

      @Override
      public List<TagSighting> sightings() {
        return List.of(new TagSighting("front", 7, 1.5, 0.1, 0.2, 1, 0, 0, 0, 0.05, 12.5),
            new TagSighting("rear", 3, 2.0, -0.4, 0.1, 0, 0, 0, 1, -1, 12.6));
      }
    });
    loop(1);
    double[] flat = nt.getDoubleArrayTopic(SlothTuneTopics.LIVE_VISION_SIGHTINGS).subscribe(new double[0]).get();
    String[] cams = nt.getStringArrayTopic(SlothTuneTopics.LIVE_VISION_SIGHTING_CAMERAS).subscribe(new String[0]).get();
    assertEquals(20, flat.length);
    assertArrayEquals(new double[] {7, 1.5, 0.1, 0.2, 1, 0, 0, 0, 0.05, 12.5}, Arrays.copyOf(flat, 10), 1e-12);
    assertEquals(3, flat[10]);
    assertArrayEquals(new String[] {"front", "rear"}, cams);
  }

  private DoubleEntry tuning(String key) {
    return nt.getDoubleTopic(SlothTuneTopics.TUNING + key).getEntry(Double.NaN);
  }

  private String tuningStatus() {
    return nt.getStringTopic(SlothTuneTopics.TUNING + "Status").subscribe("").get();
  }

  @Test
  void anAdvantageScopeEditAppliesAndBothViewsAgree() {
    loop(1);
    assertEquals(0.01, tuning("Steer/kP").get(), 1e-12, "AdvantageScope sees what is running");
    tuning("Steer/kP").set(0.02);
    loop(2);
    assertEquals(0.02, io.steerPid[0], 1e-12);
    assertEquals(0.001, io.steerPid[2], 1e-12, "the rest of the group is kept");
    double echoed = nt.getDoubleTopic(SlothTuneTopics.GAINS_APPLIED + "Steer/kP").subscribe(-1).get();
    assertEquals(0.02, echoed, 1e-12, "the laptop sees it too");
    assertTrue(tuningStatus().startsWith("Applied"), tuningStatus());
  }

  @Test
  void anOutOfRangeEditSnapsBack() {
    loop(1);
    tuning("Drive/kP").set(50);
    loop(2);
    assertEquals(0.002, io.drivePid[0], 1e-12, "never reached the motor");
    assertEquals(0.002, tuning("Drive/kP").get(), 1e-12, "AdvantageScope shows what is really running");
    assertTrue(tuningStatus().contains("REFUSED"), tuningStatus());
  }

  @Test
  void editsWaitUntilNoTestIsRunning() {
    onBlocks();
    loop(2);
    send("steer_step", "FL", "hold_s", "0.3", "settle_s", "0.2");
    loop(5);
    tuning("Steer/kP").set(0.03);
    loop(2);
    assertEquals(0.01, io.steerPid[0], 1e-12, "a mid-test change would spoil the measurement");
    assertEquals(0.01, tuning("Steer/kP").get(), 1e-12);
    assertTrue(tuningStatus().contains("a test is running"), tuningStatus());
  }

  @Test
  void aLaptopChangeShowsUpInAdvantageScope() {
    loop(1);
    DoublePublisher kp = nt.getDoubleTopic(SlothTuneTopics.GAINS + "Steer/kP").publish();
    IntegerPublisher apply = nt.getIntegerTopic(SlothTuneTopics.GAINS_APPLY_SEQ).publish();
    IntegerPublisher boot = nt.getIntegerTopic(SlothTuneTopics.GAINS_BOOT_ID).publish();
    kp.set(0.015);
    boot.set(tune.bootId());
    apply.set(7);
    loop(2);
    assertEquals(0.015, tuning("Steer/kP").get(), 1e-12);
    loop(2);
    String status = nt.getStringTopic(SlothTuneTopics.GAINS_APPLY_STATUS).subscribe("").get();
    assertTrue(status.startsWith("Applied"), "AdvantageScope's echo is not mistaken for an edit: " + status);
  }

  @Test
  void unknownTestsAndModulesAreNamedInTheRefusal() {
    onBlocks();
    loop(1);
    send("wiggle", "ALL");
    loop(1);
    assertTrue(ackMessage().contains("Known:"));
    send("steer_step", "XX");
    loop(1);
    assertTrue(ackMessage().contains("Unknown module"));
  }

  @Test
  void theGyroCalibratesOnlyWithTheRobotDisabled() {
    loop(1);
    send("gyro_calibrate", "ALL");
    loop(1);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("Disable the robot first"), ackMessage());
    ds.enabled = false;
    send("gyro_calibrate", "ALL");
    loop(1);
    // The fake drivetrain's gyro has no calibration a program can start, like a navX.
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("calibrates itself when it powers on"), ackMessage());
  }

  @Test
  void aGyroWithoutALightSaysSo() {
    loop(1);
    send("gyro_identify", "ALL", "seconds", "5");
    loop(1);
    assertFalse(ackAccepted());
    assertTrue(ackMessage().contains("no light"), ackMessage());
    send("gyro_dance", "ALL");
    loop(1);
    assertTrue(ackMessage().contains("Unknown gyro command"), ackMessage());
  }

  // ---------------------------------------------------------------- homing, and the deadman's port
  @Test
  void aRealRobotsPivotIsNotHomedUntilThisBootSaysSoAndTheLaptopSeesIt() {
    TunableSystem s = tune.system("Intake pivot", TunableSystem.Kind.PIVOT).units("rot").position(() -> 4.0);
    s.setLimits(0, 18, "slothtune.json");
    loop(2);
    boolean[] homed = nt.getBooleanArrayTopic(SlothTuneTopics.SYSTEMS_HOMED).subscribe(new boolean[0]).get();
    assertArrayEquals(new boolean[] {false}, homed, "a relative encoder starts wherever it was at power-on");
    assertTrue(s.notReady().startsWith("Home Intake pivot first"), s.notReady());
    s.home(false, 4.0);
    loop(2);
    homed = nt.getBooleanArrayTopic(SlothTuneTopics.SYSTEMS_HOMED).subscribe(new boolean[0]).get();
    assertArrayEquals(new boolean[] {true}, homed);
    assertNull(s.notReady());
  }

  @Test
  void anAbsoluteSensorOrLimitsMovedByHandNeedNoHoming() {
    TunableSystem arm = tune.system("Arm", TunableSystem.Kind.PIVOT).absolute();
    arm.setLimits(0, 90, "slothtune.json");
    assertNull(arm.notReady(), "an absolute encoder reads the same place after a power cycle");
    TunableSystem lift = tune.system("Lift", TunableSystem.Kind.ELEVATOR);
    lift.setLimits(0, 1.2, "slothtune.json");
    assertTrue(lift.notReady() != null, "saved limits alone aren't enough");
    lift.setLimits(0.1, 1.3, "moved by hand");
    assertNull(lift.notReady(), "limits found by hand this boot fit this boot's readings");
  }

  @Test
  void theLaptopIsToldWhetherAControllerIsOnTheDeadmansPort() {
    BooleanSubscriberHolder h = new BooleanSubscriberHolder(nt);
    ds.deadmanController = false;
    loop(2);
    assertFalse(h.get(), "one controller plugged in sits on port 0: its right bumper isn't the deadman");
    ds.deadmanController = true;
    loop(2);
    assertTrue(h.get());
  }

  /** The robot's word on the deadman's port, read as the laptop reads it. */
  private static final class BooleanSubscriberHolder {
    private final edu.wpi.first.networktables.BooleanSubscriber sub;

    BooleanSubscriberHolder(NetworkTableInstance nt) {
      sub = nt.getBooleanTopic(SlothTuneTopics.STATUS_DEADMAN_CONTROLLER).subscribe(true);
    }

    boolean get() {
      return sub.get();
    }
  }

  /** Decision 320: the radio's answer reaches NetworkTables from the robot loop, only when it changes. */
  @Test
  void theRadiosAnswerIsPublishedFromTheLoopOnChange() {
    String[] page = {"{\"ok\": 1}"};
    boolean[] down = {false};
    RadioStatus radio = RadioStatus.create(false, 1745, url -> {
      if (down[0]) {
        throw new java.io.IOException("no answer");
      }
      return page[0];
    }, false);
    tune.setRadio(radio);
    var connected = nt.getBooleanTopic(SlothTuneTopics.RADIO_CONNECTED).subscribe(false);
    var status = nt.getStringTopic(SlothTuneTopics.RADIO_STATUS).subscribe("unset");
    loop(3);
    assertEquals("unset", status.get(), "not asked yet: nothing published");
    radio.poll();
    assertEquals("unset", status.get(), "the poller itself publishes nothing");
    loop(1);
    assertTrue(connected.get());
    assertEquals("{\"ok\": 1}", status.get());
    down[0] = true;
    radio.poll();
    loop(1);
    assertFalse(connected.get());
    assertEquals("", status.get());
  }

  /** Decision 321: the loop drains the alerts' fault counts (to AdvantageKit, when it runs). */
  @Test
  void faultCountsSurviveTheLoopWithoutAdvantageKit() {
    DashboardAlerts alerts = new DashboardAlerts(false);
    tune.setDashboard(alerts);
    alerts.protectionOff(true, false);
    assertTrue(alerts.faults.dirty());
    assertDoesNotThrow(() -> loop(2));
    assertEquals(1, alerts.faults.count("protection"));
  }

  /** Decision 440: the loop reads the running commands and publishes the list when it changes. */
  @Test
  void theRunningCommandsArePublishedFromTheLoopOnChange() {
    CommandLog commands = new CommandLog(subsystem -> null, warning -> { });
    tune.setCommandLog(commands);
    var active = nt.getStringArrayTopic(SlothTuneTopics.COMMANDS_ACTIVE).subscribe(new String[] {"unset"});
    loop(1);
    assertEquals(0, active.get().length, "nothing running: the empty list, written once");
    edu.wpi.first.wpilibj2.command.Command hold = new edu.wpi.first.wpilibj2.command.Command() { };
    hold.setName("Hold");
    commands.started(hold);
    loop(1);
    assertEquals(java.util.List.of("Hold||"), java.util.Arrays.asList(active.get()));
    long stamp = active.getLastChange();
    loop(20);
    assertEquals(stamp, active.getLastChange(), "a quiet loop publishes nothing");
    commands.ended(hold, false, null);
    loop(1);
    assertEquals(0, active.get().length);
  }

  /** Decisions 431, 437: the SPARKs' fault words go out when they change; the boot report is made once. */
  @Test
  void theMotorsFaultWordsArePublishedOnChangeAndTheBootReportIsMadeAfterTwoSeconds() {
    io.steerMotors[0].firmware = "26.1.0";
    io.steerMotors[0].bootBits = StickyLog.pack(0, 0, 0, 1 | 1 << 6);
    io.steerMotors[0].faultBits = StickyLog.pack(0, 0, 0, 0);
    var sticky = nt.getStringArrayTopic(SlothTuneTopics.MOTORS_STICKY).subscribe(new String[0]);
    loop(1);
    assertEquals("frontleft steer||||", sticky.get()[0]);
    assertEquals("frontright steer||||", sticky.get()[1], "one that can't say: every field empty");
    io.steerMotors[0].faultBits = StickyLog.pack(0, 1 << 3, 1 << 5, 0);
    loop(6);
    assertEquals("frontleft steer||can|stall|", sticky.get()[0]);
    long stamp = sticky.getLastChange();
    loop(80);
    assertEquals(stamp, sticky.getLastChange(), "quiet loops publish nothing");
    assertNull(tune.bootReport(), "not before two seconds");
    loop(20);
    String[] boot = tune.bootReport();
    assertEquals("frontleft steer|1|26.1.0||brownout,hasReset", boot[0]);
    assertEquals("frontright steer|1|||", boot[1]);
    loop(120);
    assertArrayEquals(boot, tune.bootReport(), "made once");
  }

  /** Decision 556: the match log gets what each SPARK said it is set to, and none that said nothing. */
  @Test
  void theBootReportHasEachSparksSettings() {
    io.steerMotors[0].settingsText = "idle=brake;stallA=20;kP=0.01";
    loop(1);
    assertArrayEquals(new String[] {"frontleft steer|idle=brake;stallA=20;kP=0.01"},
        tune.bootSettings());
  }

  /** Decisions 430, 434: the roboRIO's and the PDH's health go out once a second, only on change. */
  @Test
  void theRioAndPdhHealthArePublishedWhenTheyChange() {
    ds.rio = new double[HealthLog.RIO_LENGTH];
    ds.rio[HealthLog.INPUT_VOLTS] = 12.4;
    ds.pdh = new long[] {0, 1L << 27};
    var rio = nt.getDoubleArrayTopic(SlothTuneTopics.HEALTH_RIO).subscribe(new double[0]);
    var pdh = nt.getStringArrayTopic(SlothTuneTopics.HEALTH_PDH).subscribe(new String[0]);
    loop(1);
    assertEquals(12.4, rio.get()[HealthLog.INPUT_VOLTS], 1e-9);
    assertEquals(List.of("faults|", "sticky|hasReset", "firmware|", "heard|"), Arrays.asList(pdh.get()));
    long rioStamp = rio.getLastChange();
    long pdhStamp = pdh.getLastChange();
    ds.rio[HealthLog.RAILS + 6] = 2;  // the 5 V rail tripped twice
    ds.pdh = new long[] {1L << 7, 1L << 7 | 1L << 27};
    ds.pdhFirmware = "25.0.1";
    loop(40);
    assertEquals(rioStamp, rio.getLastChange(), "read once a second, not every loop");
    loop(15);
    assertEquals(2.0, rio.get()[HealthLog.RAILS + 6], 1e-9);
    assertEquals(List.of("faults|ch7", "sticky|ch7,hasReset", "firmware|25.0.1", "heard|"),
        Arrays.asList(pdh.get()));
    assertTrue(pdh.getLastChange() != pdhStamp);
    rioStamp = rio.getLastChange();
    pdhStamp = pdh.getLastChange();
    loop(150);
    assertEquals(rioStamp, rio.getLastChange(), "nothing changed: nothing sent");
    assertEquals(pdhStamp, pdh.getLastChange());
  }

  /** Decision 428: the CAN listener is off unless asked for; on, the loop publishes who was heard. */
  @Test
  void theCanListenerPublishesOnlyWhenSwitchedOn() {
    loop(20);
    assertFalse(nt.getTopic(SlothTuneTopics.CAN_HEARD).exists(), "off by default: nothing published");
    List<Integer> bus = new java.util.ArrayList<>();
    CanHeard can = new CanHeard(new CanHeard.Source() {
      @Override
      public boolean open() {
        return true;
      }

      @Override
      public int read(int[] ids) {
        int n = bus.size();
        for (int i = 0; i < n; i++) {
          ids[i] = bus.get(i);
        }
        bus.clear();
        return n;
      }

      @Override
      public void close() { }
    }, warning -> { });
    var quiet = nt.getDoubleArrayTopic(SlothTuneTopics.CAN_QUIET).subscribe(new double[0]);
    can.switchOn();
    tune.setCanHeard(can);
    ds.pdh = new long[] {0, 0};
    ds.pdhCanId = 1;
    var heard = nt.getDoubleArrayTopic(SlothTuneTopics.CAN_HEARD).subscribe(new double[0]);
    var pdh = nt.getStringArrayTopic(SlothTuneTopics.HEALTH_PDH).subscribe(new String[0]);
    for (int i = 0; i < 60; i++) {
      bus.add(CanHeardTest.sparkStatus(0, 7));
      bus.add(CanHeardTest.pdhStatus(0, 1));
      loop(1);
    }
    // The fake drivetrain's steer motors all sit on CAN id 7; the PDH is 800 plus its id.
    assertArrayEquals(new double[] {7, 0, 801, 0}, heard.get(), 1e-9);
    assertEquals("heard|0.0", pdh.get()[3], "and the PDH's health entry says when it was last heard");
    assertArrayEquals(new double[] {7, 0, 0, 801, 0, 0}, quiet.get(), 0, "no quiet spells yet");
    loop(60);
    assertArrayEquals(new double[] {7, 1, 0, 801, 1, 0}, quiet.get(), 0, "one each, begun and still going");
    assertEquals(7.0, heard.get()[0], 0);
    assertTrue(heard.get()[1] > 1.0, "gone quiet: the seconds count up");
    // The health entry is read once a second, so it is up to a second behind.
    assertTrue(pdh.get()[3].length() > 6 && !pdh.get()[3].equals("heard|0.0"), pdh.get()[3]);
  }

  /** Decision 433: each SPARK's status frame periods are logged from the loop, at startup and on change. */
  @Test
  void theStatusFramePeriodsAreLoggedAtStartupAndWhenOneChanges() {
    assertNull(tune.canFrames(), "not before the first loop");
    io.steerMotors[0].frames = "10,250,20,20?,20?,20,20?,20?,20?,100?";
    loop(1);
    assertArrayEquals(new String[] {"frontleft steer|7|10,250,20,20?,20?,20,20?,20?,20?,100?"}, tune.canFrames(),
        "the motors that can't say have no entry");
    io.steerMotors[0].frames = "5,250,5,20?,20?,5,20?,20?,20?,100?";
    loop(1);
    assertEquals("frontleft steer|7|5,250,5,20?,20?,5,20?,20?,20?,100?", tune.canFrames()[0]);
  }
}
