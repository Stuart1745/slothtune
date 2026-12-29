package frc.lib.slothtune;

import edu.wpi.first.math.geometry.Pose2d;
import edu.wpi.first.math.geometry.Rotation3d;
import edu.wpi.first.math.geometry.Transform3d;
import edu.wpi.first.math.util.Units;
import edu.wpi.first.net.WebServer;
import edu.wpi.first.networktables.BooleanPublisher;
import edu.wpi.first.networktables.BooleanSubscriber;
import edu.wpi.first.networktables.DoubleArrayPublisher;
import edu.wpi.first.networktables.DoubleArraySubscriber;
import edu.wpi.first.networktables.DoublePublisher;
import edu.wpi.first.networktables.DoubleSubscriber;
import edu.wpi.first.networktables.IntegerPublisher;
import edu.wpi.first.networktables.IntegerSubscriber;
import edu.wpi.first.networktables.NetworkTableInstance;
import edu.wpi.first.networktables.StringArrayPublisher;
import edu.wpi.first.networktables.StringArraySubscriber;
import edu.wpi.first.networktables.StringPublisher;
import edu.wpi.first.networktables.StringSubscriber;
import edu.wpi.first.wpilibj.AddressableLED;
import edu.wpi.first.wpilibj.AddressableLEDBuffer;
import edu.wpi.first.wpilibj.DriverStation;
import edu.wpi.first.wpilibj.Filesystem;
import edu.wpi.first.wpilibj.Notifier;
import edu.wpi.first.wpilibj.PowerDistribution;
import edu.wpi.first.wpilibj.RobotBase;
import edu.wpi.first.wpilibj.RobotController;
import edu.wpi.first.wpilibj.Timer;
import edu.wpi.first.wpilibj.motorcontrol.PWMMotorController;
import edu.wpi.first.wpilibj.simulation.DriverStationSim;
import com.revrobotics.spark.SparkBase;
import edu.wpi.first.wpilibj2.command.CommandScheduler;
import edu.wpi.first.wpilibj2.command.Subsystem;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Random;
import java.util.function.DoubleSupplier;
import java.util.function.Supplier;
import swervelib.SwerveDrive;

/**
 * The robot side of the swerve tuning and troubleshooting tools.
 *
 * <p>Two lines put it on a robot:
 *
 * <pre>
 *   SlothTune tune = SlothTune.install(drive.getSwerveDrive(), drive, "Peashooter");
 *   // in robotPeriodic(), after CommandScheduler.getInstance().run():
 *   tune.periodic();
 * </pre>
 *
 * <p>From then on the laptop tool ({@code tools/slothtune}) can, over NetworkTables:
 *
 * <ul>
 *   <li>watch every module live — angle, setpoint, speed, current, temperature, faults;
 *   <li>run a test and get back every sample it recorded ({@link Procedure});
 *   <li>change gains on the running robot without a redeploy ({@link LiveGains}).
 * </ul>
 *
 * <p>The robot never judges a test. It moves the motors, records, and keeps everyone safe
 * ({@link SafetySupervisor}). Analysis, advice and config editing live in the laptop tool, so the
 * GUI a student uses and the command line an AI agent uses always give the same answer.
 *
 * <p><b>Nothing here changes how the robot drives</b> until a test is requested, a gain is changed
 * live, or {@code slothtune.json} asks for something at startup. A test only ever takes the
 * drivetrain while it runs, and hands it straight back to the driver when it ends.
 */
public final class SlothTune {
  /** Where a test is in its life. */
  public enum State {
    IDLE,
    WAITING,
    RUNNING,
    DONE,
    ABORTED
  }

  private static final double MAX_WAIT_S = 60;
  /** Floor space assumed in simulation when none is declared: the simulated field has no walls nearby. */
  private static final double SIM_SPACE_M = 8.0;

  private final DrivetrainIO io;
  /** What slothtune.json changed at startup, and each mechanism's saved gains as it registers. */
  private final List<String> startup = new ArrayList<>();
  private StringArrayPublisher startupReport;
  private final NetworkTableInstance nt;
  private final RobotSignals signals;
  private final DoubleSupplier clock;
  private final boolean simulation;
  private final DriveOwnership ownership;
  private final SlothTuneConfig config;
  private final SafetySupervisor supervisor;
  private final LiveGains gains;
  private final BatteryPicker battery;
  /** Decision 308: the robot's physical numbers, kept in a file on the robot. */
  private final RobotNumbers numbers;
  /** The checks the laptop's monitor makes, here too, so they watch matches. */
  private ModuleWatch watch;
  /** Its readings, filled in place each loop, and where the laptop reads its flags. */
  private final ModuleWatch.Inputs watchIn = new ModuleWatch.Inputs();
  private ModuleWatch.Board watchBoard;
  private final long bootId;
  private final boolean manualSampling;
  private final Map<String, Supplier<Procedure>> procedures = new LinkedHashMap<>();
  private Supplier<double[]> pdhSource = AkLogging::pdhCurrents;
  private Supplier<double[]> pdhPowerSource = AkLogging::pdhPower;
  // The PDH's voltage and total current, read once per robot loop: the sampler runs on its own
  // thread and must not reach into AdvantageKit's snapshot while the loop is updating it.
  private volatile double pdhVolts = Double.NaN;
  private volatile double pdhAmps = Double.NaN;

  // laptop -> robot
  private final StringSubscriber envMode;
  private final BooleanSubscriber envTags;
  private final DoubleSubscriber spaceForward;
  private final DoubleSubscriber spaceSide;
  private final DoubleSubscriber speedCap;
  private final DoubleSubscriber heartbeat;
  private final BooleanSubscriber guiDeadman;
  private final IntegerSubscriber abortSeq;
  private final IntegerSubscriber cmdSeq;
  private final IntegerSubscriber cmdBootId;
  private final StringSubscriber cmdTest;
  private final StringSubscriber cmdModule;
  private final StringArraySubscriber cmdArgKeys;
  private final DoubleArraySubscriber cmdArgValues;
  private final BooleanSubscriber simEnable;

  // robot -> laptop
  private final StringPublisher envActive;
  private final BooleanPublisher visionAvailable;
  private final BooleanPublisher visionInUse;
  private final IntegerPublisher ackSeq;
  private final BooleanPublisher ackAccepted;
  private final StringPublisher ackMessage;
  private final IntegerPublisher statusSeq;
  private final StringPublisher statusTest;
  private final StringPublisher statusState;
  private final StringPublisher statusMessage;
  private final DoublePublisher statusProgress;
  private final BooleanPublisher statusDeadman;
  private final BooleanPublisher statusDeadmanController;
  private final StringArrayPublisher statusLiveNames;
  private final DoubleArrayPublisher statusLiveRows;
  /** The channels a live view shows (those a test records), time first; and how many rows each loop. */
  private List<String> liveNames = List.of();
  private int liveRowCount;
  private final IntegerPublisher resultSeq;
  private final StringPublisher resultTest;
  private final StringPublisher resultOutcome;
  private final StringArrayPublisher resultChannels;
  private final StringArrayPublisher resultMetaKeys;
  private final DoubleArrayPublisher resultMetaValues;
  private final StringArrayPublisher resultNotes;
  private final Map<String, DoubleArrayPublisher> resultData = new HashMap<>();
  private final Map<String, DoubleArrayPublisher> live = new HashMap<>();

  // motor guard
  private final MotorGuard guard = new MotorGuard();
  /** Decision 341: trims current limits near brownout; off (shadow) unless slothtune.json says. */
  private final BrownoutGuard brownout;
  private final StringPublisher brownoutNow;
  private final StringPublisher brownoutLast;
  /** Whether a bring-up motor test paused the robot's code: resumed when the test ends, however. */
  private boolean robotCodePaused;
  private final Map<String, StringArrayPublisher> liveStrings = new HashMap<>();
  private final List<String> drivetrainMotors = new ArrayList<>();
  /** The motors the running test must keep hearing: the drivetrain's, and its mechanism's (decision 612). */
  private List<String> heardMotors = drivetrainMotors;
  /** What a controller loses when its power blinks, put back (decisions 616 to 618). */
  private Restarts restarts;
  private final List<Sensors.Registered> sensors = new ArrayList<>();
  private final List<TunableSystem> systems = new ArrayList<>();
  /** Bumped as a mechanism registers, so the watch is given the new list. */
  private int systemsVersion;
  private int watchedSystems = -1;
  /** Each watched mechanism's SPARK as the motor guard reads it: its closed loop's own sensor. */
  private SparkChannel[] watchChannels = new SparkChannel[0];
  private final List<CurrentSensor> currentSensors = new ArrayList<>();
  private final List<HoldCurrent> holds = new ArrayList<>();
  private StringArrayPublisher pieceNames;
  private StringArrayPublisher pieceInfo;
  private DoubleArrayPublisher pieceValues;
  private StringArrayPublisher holdNames;
  private DoubleArrayPublisher holdValues;
  private SystemBoard systemBoard;
  private List<Sensors.Designed> designedSensors = List.of();
  private Sensors.Opener sensorPorts;
  private final IntegerSubscriber overrideSeq;
  private final IntegerSubscriber overrideBootId;
  private final StringSubscriber overrideName;
  private final DoubleSubscriber overrideSeconds;
  private final IntegerPublisher overrideAckSeq;
  private final StringPublisher overrideAckMessage;
  private final StringArrayPublisher motorsReport;
  private final StringArrayPublisher motorsEvents;
  private long lastOverrideSeq;
  private IntegerSubscriber clearSeq;
  private IntegerSubscriber clearBootId;
  private IntegerPublisher clearAckSeq;
  private StringPublisher clearAckMessage;
  private long lastClearSeq;
  private final LedBoard ledBoard;
  private int publishedReportLines = -1;
  private DashboardAlerts dashboard;
  /**
   * Decision 320: the radio's own status, asked on its own thread; null in simulation. Its answer is
   * logged and published from the robot loop only, when it changes.
   */
  private RadioStatus radio;
  private BooleanPublisher radioConnected;
  private StringPublisher radioStatus;
  private final java.util.function.Consumer<RadioStatus.Result> radioSink = this::recordRadio;
  /**
   * Decisions 431, 437: each SPARK's fault and warning words, logged and published when they
   * change; and the boot report, made once, {@value #BOOT_REPORT_S} s after the first loop.
   */
  private final StickyLog sticky = new StickyLog();
  private StringArrayPublisher motorsSticky;
  private final StickyLog.Sink stickySink = new StickyLog.Sink() {
    @Override
    public void motor(String name, int[] words, String[][] names) {
      AkLogging.recordMotorFaults(name, words, names);
    }

    @Override
    public void lines(String[] lines) {
      if (motorsSticky == null) {
        motorsSticky = nt.getStringArrayTopic(SlothTuneTopics.MOTORS_STICKY).publish();
      }
      motorsSticky.set(lines);
    }
  };
  /** Decision 433: how often each SPARK sends each status frame, logged at startup and on change. */
  private final CanFrames canFrames = new CanFrames();
  private String[] canFramesLogged;
  private final CanFrames.Sink canFramesSink = lines -> {
    canFramesLogged = lines;
    AkLogging.recordCanFrames(lines);
  };
  /**
   * Decision 428: who was last heard on the CAN bus; null unless slothtune.json switched it on
   * ({@link SlothTuneConfig#canHeard}).
   */
  private CanHeard canHeard;
  private DoubleArrayPublisher canHeardTopic;
  private DoubleArrayPublisher canQuietTopic;
  private int canExpectedMotors = -1;
  private boolean canExpectedPdh;
  private final CanHeard.Sink canSink = new CanHeard.Sink() {
    @Override
    public void heard(double[] pairs) {
      if (canHeardTopic == null) {
        canHeardTopic = nt.getDoubleArrayTopic(SlothTuneTopics.CAN_HEARD).publish();
      }
      canHeardTopic.set(pairs);
    }

    @Override
    public void silent(String[] devices) {
      AkLogging.recordCanSilent(devices);
    }

    @Override
    public void quiet(double[] triples) {
      if (canQuietTopic == null) {
        canQuietTopic = nt.getDoubleArrayTopic(SlothTuneTopics.CAN_QUIET).publish();
      }
      canQuietTopic.set(triples);
      AkLogging.recordCanQuiet(triples);
    }
  };
  /** Decisions 430, 434: the roboRIO's and the PDH's own health, read once a second. */
  private final HealthLog health = new HealthLog();
  private DoubleArrayPublisher healthRio;
  private StringArrayPublisher healthPdh;
  private final HealthLog.Sink healthSink = new HealthLog.Sink() {
    @Override
    public void rio(double[] values) {
      if (healthRio == null) {
        healthRio = nt.getDoubleArrayTopic(SlothTuneTopics.HEALTH_RIO).publish();
      }
      healthRio.set(values);
    }

    @Override
    public void pdh(String[] lines) {
      if (healthPdh == null) {
        healthPdh = nt.getStringArrayTopic(SlothTuneTopics.HEALTH_PDH).publish();
      }
      healthPdh.set(lines);
    }
  };
  static final double BOOT_REPORT_S = 2.0;
  private double bootReportAtS = Double.NaN;
  private String[] bootReport;
  /** Motors whose SPARK hadn't sent its fault frame when registered: their startup line comes later. */
  private final List<String> bootPending = new ArrayList<>();
  /**
   * Decision 440: the commands running now, read from the scheduler each loop; null for a robot
   * built without {@link #install} (the unit tests). Logged and published only when they change.
   */
  private CommandLog commands;
  private StringArrayPublisher commandsActive;
  private final CommandLog.Sink commandSink = new CommandLog.Sink() {
    @Override
    public void active(String[] entries) {
      if (commandsActive == null) {
        commandsActive = nt.getStringArrayTopic(SlothTuneTopics.COMMANDS_ACTIVE).publish();
      }
      commandsActive.set(entries);
      AkLogging.recordCommandsActive(entries);
    }

    @Override
    public void ended(String[] entries) {
      AkLogging.recordCommandsEnded(entries);
    }
  };
  /**
   * Decision 274: the CAN ports read each loop, one per bus in the wiring map (SystemCore's S0-S4 as
   * 0-4); port 0 alone on a roboRIO or with no map. Each bus's counters and its count of loops that
   * saw errors, in the same order.
   */
  private int[] canPorts = {0};
  private double[][] canByBus = {new double[0]};
  private long[] canErrorLoopsByBus = {0};
  private long publishedEvents = -1;
  private final DoubleArrayPublisher livePose;
  private final DoubleArrayPublisher liveVisionPose;
  private final DoubleArrayPublisher liveAccel;
  private final DoublePublisher liveHeading;
  private final DoubleArrayPublisher liveGyroNumbers;
  /** The heading last loop, and when, for the turn rate; and the rate, smoothed over a few loops. */
  private double gyroLastDeg = Double.NaN;
  private double gyroLastS = Double.NaN;
  private double turnRateDegS = Double.NaN;
  private final DoublePublisher liveBus;
  private final DoublePublisher liveTimestamp;
  private final StringPublisher liveMode;
  private final BooleanPublisher liveFms;
  private final StringArrayPublisher liveFaults;
  private final StringArrayPublisher liveAbsEncoder;
  private final StringArrayPublisher liveGyro;
  private final StringArrayPublisher liveGyroDetails;
  private double lastGyroDetails = -1;
  // When the gyro's light stops blinking (identify), in robot seconds; 0 when it isn't.
  private double identifyUntil = 0;
  private final DoubleArrayPublisher liveAbsIssue;

  // the run in progress, or the last one
  private Procedure proc;
  private TestContext ctx;
  private State state = State.IDLE;
  private String message = "Ready.";
  private String lastTest = "";
  private long activeSeq;
  private double requestedAtS;
  private double startedAtS;
  private double timeoutS;
  private double progress;
  private double[] startPose;
  private SafetySupervisor.TestProfile profile;
  private Notifier notifier;

  // bookkeeping
  private long lastCmdSeq;
  private long lastAbortSeq;
  private double lastHeartbeatValue = Double.NaN;
  private double lastHeartbeatS = Double.NEGATIVE_INFINITY;
  private final OwnerLaptop ownerLaptop;
  private final StringSubscriber cmdLaptop;
  private final StringArrayPublisher laptops;
  private List<String> laptopsNow = List.of();
  private double lastHeadingDeg = Double.NaN;
  private double lastHeadingS;
  private double yawRateDps;
  private final double[] accelWindow = new double[5];
  private int accelSamples;
  // Decision 226 (Stuart 12-05: feedforward on blocks stopped twice, "it shook at 8.4" then 14.1 ft/s^2,
  // while the gyro's heading moved 0.006 deg): the gyro's x and y include gravity wherever it isn't
  // level (a robot tilted on its blocks), and the shake of wheels spinning is a vibration. The blocks
  // check uses the AVERAGE acceleration vector over about a quarter second (a vibration averages out,
  // a chassis that is really moving doesn't) LESS the vector measured at rest before the test.
  private static final int ACCEL_MOVE_SAMPLES = 12;
  private static final double ACCEL_REST_ALPHA = 0.05;
  private final double[][] accelVec = new double[ACCEL_MOVE_SAMPLES][2];
  private double accelRestX = Double.NaN;
  private double accelRestY = Double.NaN;
  // Decision 231 (Stuart 12-05: still "accelerated at 11.8 ft/s^2, 0.3 read at rest taken out", the
  // heading still): the frame really shakes about 0.37 g with the wheels spinning on blocks. Moving is
  // SPEED built up in one direction: the acceleration less the rest reading, integrated with a 1 s
  // leak (a rest reading a little off never adds up), from the start of the test. A shake back and
  // forth integrates to almost nothing; driving off the blocks builds speed.
  private static final double CHASSIS_SPEED_LEAK_S = 1.0;
  private double chassisVx;
  private double chassisVy;
  private double lastAccelS = Double.NaN;
  private boolean lastSimEnable;
  private Supplier<Optional<Pose2d>> vision;
  private VisionSource visionSource;
  private long visionFed;
  private final VisionGate visionGate = new VisionGate();
  // Read by the sampler thread (the straight-line test's vision channels).
  private volatile double[] lastVisionPose;

  /** Decision 396: the tags go in the match log five times a second, and only with two or more. */
  private static final double TAG_LOG_S = 0.2;
  private double lastTagLogS = Double.NEGATIVE_INFINITY;
  private volatile double lastVisionTimeS = Double.NEGATIVE_INFINITY;
  private final DoubleArrayPublisher liveVisionCounts;
  private final StringPublisher liveVisionReject;

  /**
   * Builds the harness for a YAGSL drivetrain and reads {@code deploy/swerve/slothtune.json}.
   *
   * @param swerveDrive the YAGSL drive
   * @param driveSubsystem the subsystem that owns it; held while a test runs
   * @param robotName shown on the laptop, e.g. the project folder name
   */
  public static SlothTune install(SwerveDrive swerveDrive, Subsystem driveSubsystem, String robotName) {
    Path file = Filesystem.getDeployDirectory().toPath().resolve("swerve").resolve("slothtune.json");
    SlothTuneConfig config = SlothTuneConfig.load(file);
    SlothTune tune = new SlothTune(
        new YagslDrivetrainIO(swerveDrive),
        NetworkTableInstance.getDefault(),
        new RobotSignals.Wpilib(
            config.driverPort, config.overrideAxes, config.deadmanPort, config.deadmanButton),
        Timer::getFPGATimestamp,
        robotName,
        config,
        RobotBase.isSimulation(),
        new DriveOwnership.CommandsV2(driveSubsystem),
        false);
    // Decision 333: new red lines pop up on Elastic. In simulation only when asked (ElasticNotifier).
    boolean popups = RobotBase.isReal() || ElasticNotifier.simulationAsked();
    tune.dashboard = new DashboardAlerts(new ElasticNotifier(Timer::getFPGATimestamp,
        popups ? NetworkTableInstance.getDefault() : null));
    // Decision 332: Elastic's File > Download From Robot reads the drive team's layout from here.
    serveDeployFolder();
    // Decision 320: the radio's own status page, every 5.81 s on its own thread. Not in simulation.
    tune.radio = RadioStatus.create(RobotBase.isSimulation(), RobotController.getTeamNumber(), RadioStatus::httpGet, true);
    tune.dashboard.protectionOff(!config.motorGuard, !config.enforceCurrentPolicy);
    // The Wiring tab's map, if one has been saved and deployed: alerts then name PDH ports and CAN
    // neighbors.
    WiringMap wiring = WiringMap.load(Filesystem.getDeployDirectory().toPath().resolve("wiring.json"));
    tune.dashboard.setWiring(wiring);
    tune.setCanBuses(wiring);
    // Bring-up's sensor readout: the design file's sensors, opened from their ports while it runs.
    tune.designedSensors = Sensors.loadDesign(
        Filesystem.getDeployDirectory().toPath().resolve("design").resolve("devices.json"));
    tune.sensorPorts = new Sensors.Wpilib();
    tune.guard.setAlertSink(text -> {
      System.out.println("[slothtune] motors: " + text);
      DriverStation.reportWarning("[motors] " + text, false);
    });
    // Decision 428: the CAN listener, only when slothtune.json asks for it.
    if (config.canHeard) {
      tune.canHeard = new CanHeard(new CanHeard.Hal(), text -> {
        System.out.println(text);
        DriverStation.reportWarning(text, false);
      });
      tune.canHeard.switchOn();
      System.out.println("[slothtune] The CAN listener is on (\"canHeard\" in slothtune.json).");
    }
    // Decision 440: the scheduler says when each command it scheduled starts and ends.
    try {
      tune.commands = CommandLog.hook(CommandScheduler.getInstance(), text -> DriverStation.reportWarning(text, false));
    } catch (RuntimeException e) {
      DriverStation.reportWarning("[slothtune] No command log: " + e, false);
    }
    return tune;
  }

  /** WPILib's web server port: Elastic's Download From Robot asks it for the deploy folder's layouts. */
  static final int LAYOUT_PORT = 5800;
  private static final java.util.Set<Integer> SERVING = new java.util.HashSet<>();

  /**
   * Decision 332: serves the deploy folder on port 5800, once per robot program, so Elastic's File >
   * Download From Robot finds the drive team's layout ({@code deploy/drive-team-layout.json}, made
   * by {@code tools/slothtune/elastic.py}). Starting WPILib's web server twice on one port binds it
   * twice, so robot code must not start it itself: Sloth Tune does (test_our_robot_changes checks).
   * A port already taken (in simulation, a laptop's VNC server often has 5800) fails quietly.
   */
  static void serveDeployFolder() {
    serve(LAYOUT_PORT, Filesystem.getDeployDirectory().getPath());
  }

  /** Starts WPILib's web server on a port over a folder, once per program; false if already serving it. */
  static synchronized boolean serve(int port, String folder) {
    if (!SERVING.add(port)) {
      return false;
    }
    WebServer.start(port, folder);
    return true;
  }

  SlothTune(
      DrivetrainIO io,
      NetworkTableInstance nt,
      RobotSignals signals,
      DoubleSupplier clock,
      String robotName,
      SlothTuneConfig config,
      boolean simulation,
      DriveOwnership ownership,
      boolean manualSampling) {
    this.io = io;
    this.nt = nt;
    this.signals = signals;
    this.clock = clock;
    this.simulation = simulation;
    this.ownership = ownership;
    this.config = config;
    this.manualSampling = manualSampling;
    this.supervisor = new SafetySupervisor(config.limits);
    this.bootId = 1L + new Random().nextInt(Integer.MAX_VALUE - 1);

    procedures.put("capture", CaptureProcedure::new);
    procedures.put("steer_step", SteerStepProcedure::new);
    procedures.put("drive_step", DriveStepProcedure::new);
    procedures.put("drive_ff", DriveFeedforwardProcedure::new);
    procedures.put("spin", SpinProcedure::new);
    procedures.put("straight", StraightLineProcedure::new);
    procedures.put("heading", HeadingHoldProcedure::new);
    procedures.put("maneuver", ManeuverProcedure::new);
    procedures.put("slip", SlipProcedure::new);
    procedures.put("pdh_map", PdhMapProcedure::new);
    procedures.put("drive_backlash", DriveBacklashProcedure::new);   // decision 198
    procedures.put("spin_ff", SpinFeedforwardProcedure::new);
    procedures.put("controller", ControllerProcedure::new);
    procedures.put("motor_test", MotorTestProcedure::new);
    procedures.put("sensors", SensorProcedure::new);
    procedures.put("can_load", CanLoadProcedure::new);
    procedures.put("system_limits", SystemLimitsProcedure::new);
    procedures.put("system_home", SystemHomeProcedure::new);
    procedures.put("system_step", SystemStepProcedure::new);
    procedures.put("system_id", SystemIdProcedure::new);
    procedures.put("system_piece", PieceSenseProcedure::new);
    procedures.put("system_hold", HoldProcedure::new);

    startup.addAll(applyStartupConfig());

    envMode = nt.getStringTopic(SlothTuneTopics.ENV_MODE).subscribe("UNSET");
    envTags = nt.getBooleanTopic(SlothTuneTopics.ENV_APRILTAGS).subscribe(false);
    spaceForward = nt.getDoubleTopic(SlothTuneTopics.ENV_SPACE_FORWARD).subscribe(0);
    spaceSide = nt.getDoubleTopic(SlothTuneTopics.ENV_SPACE_SIDE).subscribe(0);
    speedCap = nt.getDoubleTopic(SlothTuneTopics.ENV_SPEED_CAP).subscribe(config.defaultSpeedCapMps);
    heartbeat = nt.getDoubleTopic(SlothTuneTopics.CLIENT_HEARTBEAT).subscribe(Double.NaN);
    guiDeadman = nt.getBooleanTopic(SlothTuneTopics.CLIENT_DEADMAN).subscribe(false);
    abortSeq = nt.getIntegerTopic(SlothTuneTopics.CLIENT_ABORT_SEQ).subscribe(0);
    cmdSeq = nt.getIntegerTopic(SlothTuneTopics.CMD_SEQ).subscribe(0);
    cmdBootId = nt.getIntegerTopic(SlothTuneTopics.CMD_BOOT_ID).subscribe(0);
    cmdTest = nt.getStringTopic(SlothTuneTopics.CMD_TEST).subscribe("");
    cmdModule = nt.getStringTopic(SlothTuneTopics.CMD_MODULE).subscribe("ALL");
    cmdArgKeys = nt.getStringArrayTopic(SlothTuneTopics.CMD_ARG_KEYS).subscribe(new String[0]);
    cmdArgValues = nt.getDoubleArrayTopic(SlothTuneTopics.CMD_ARG_VALUES).subscribe(new double[0]);
    cmdLaptop = nt.getStringTopic(SlothTuneTopics.CMD_LAPTOP).subscribe("");
    ownerLaptop = new OwnerLaptop(nt);
    laptops = nt.getStringArrayTopic(SlothTuneTopics.STATUS_LAPTOPS).publish();
    simEnable = nt.getBooleanTopic(SlothTuneTopics.SIM_REQUEST_ENABLE).subscribe(false);
    overrideSeq = nt.getIntegerTopic(SlothTuneTopics.MOTORS_OVERRIDE_SEQ).subscribe(0);
    overrideBootId = nt.getIntegerTopic(SlothTuneTopics.MOTORS_OVERRIDE_BOOT_ID).subscribe(0);
    overrideName = nt.getStringTopic(SlothTuneTopics.MOTORS_OVERRIDE_NAME).subscribe("ALL");
    overrideSeconds = nt.getDoubleTopic(SlothTuneTopics.MOTORS_OVERRIDE_SECONDS).subscribe(0);
    overrideAckSeq = nt.getIntegerTopic(SlothTuneTopics.MOTORS_OVERRIDE_ACK_SEQ).publish();
    overrideAckMessage = nt.getStringTopic(SlothTuneTopics.MOTORS_OVERRIDE_ACK_MESSAGE).publish();
    clearSeq = nt.getIntegerTopic(SlothTuneTopics.MOTORS_CLEAR_SEQ).subscribe(0);
    clearBootId = nt.getIntegerTopic(SlothTuneTopics.MOTORS_CLEAR_BOOT_ID).subscribe(0);
    clearAckSeq = nt.getIntegerTopic(SlothTuneTopics.MOTORS_CLEAR_ACK_SEQ).publish();
    clearAckMessage = nt.getStringTopic(SlothTuneTopics.MOTORS_CLEAR_ACK_MESSAGE).publish();
    ledBoard = new LedBoard(nt, bootId);
    motorsReport = nt.getStringArrayTopic(SlothTuneTopics.MOTORS_REPORT).publish();
    motorsEvents = nt.getStringArrayTopic(SlothTuneTopics.MOTORS_EVENTS).publish();
    nt.getBooleanTopic(SlothTuneTopics.MOTORS_GUARD_ON).publish().set(config.motorGuard);
    watchDrivetrain();
    // Decision 341: never acts in simulation, whose SPARKs draw no real current.
    brownout = new BrownoutGuard(config.brownout, !simulation);
    nt.getStringTopic(SlothTuneTopics.BROWNOUT_MODE).publish().set(brownout.mode());
    nt.getStringTopic(SlothTuneTopics.BROWNOUT_SETTINGS).publish().set(config.brownout.describe());
    brownoutNow = nt.getStringTopic(SlothTuneTopics.BROWNOUT_NOW).publish();
    brownoutLast = nt.getStringTopic(SlothTuneTopics.BROWNOUT_LAST).publish();
    if (config.motorGuard) {
      guard.note(brownout.acting()
          ? "Brownout guard on: " + config.brownout.describe() + "."
          : "Brownout guard off" + (config.brownout.enabled && simulation ? " in simulation" : "")
              + ": it only says what it would have done (shadow). " + config.brownout.describe() + ".");
    }

    envActive = nt.getStringTopic(SlothTuneTopics.ENV_ACTIVE).publish();
    visionAvailable = nt.getBooleanTopic(SlothTuneTopics.ENV_VISION_AVAILABLE).publish();
    visionInUse = nt.getBooleanTopic(SlothTuneTopics.ENV_VISION_IN_USE).publish();
    ackSeq = nt.getIntegerTopic(SlothTuneTopics.ACK_SEQ).publish();
    ackAccepted = nt.getBooleanTopic(SlothTuneTopics.ACK_ACCEPTED).publish();
    ackMessage = nt.getStringTopic(SlothTuneTopics.ACK_MESSAGE).publish();
    statusSeq = nt.getIntegerTopic(SlothTuneTopics.STATUS_SEQ).publish();
    statusTest = nt.getStringTopic(SlothTuneTopics.STATUS_TEST).publish();
    statusState = nt.getStringTopic(SlothTuneTopics.STATUS_STATE).publish();
    statusMessage = nt.getStringTopic(SlothTuneTopics.STATUS_MESSAGE).publish();
    statusProgress = nt.getDoubleTopic(SlothTuneTopics.STATUS_PROGRESS).publish();
    statusDeadman = nt.getBooleanTopic(SlothTuneTopics.STATUS_DEADMAN_HELD).publish();
    statusDeadmanController = nt.getBooleanTopic(SlothTuneTopics.STATUS_DEADMAN_CONTROLLER).publish();
    statusLiveNames = nt.getStringArrayTopic(SlothTuneTopics.STATUS_LIVE_NAMES).publish();
    statusLiveRows = nt.getDoubleArrayTopic(SlothTuneTopics.STATUS_LIVE_ROWS).publish();
    resultSeq = nt.getIntegerTopic(SlothTuneTopics.RESULT_SEQ).publish();
    resultTest = nt.getStringTopic(SlothTuneTopics.RESULT_TEST).publish();
    resultOutcome = nt.getStringTopic(SlothTuneTopics.RESULT_OUTCOME).publish();
    resultChannels = nt.getStringArrayTopic(SlothTuneTopics.RESULT_CHANNELS).publish();
    resultMetaKeys = nt.getStringArrayTopic(SlothTuneTopics.RESULT_META_KEYS).publish();
    resultMetaValues = nt.getDoubleArrayTopic(SlothTuneTopics.RESULT_META_VALUES).publish();
    resultNotes = nt.getStringArrayTopic(SlothTuneTopics.RESULT_NOTES).publish();
    livePose = nt.getDoubleArrayTopic(SlothTuneTopics.LIVE_POSE).publish();
    liveVisionPose = nt.getDoubleArrayTopic(SlothTuneTopics.LIVE_VISION_POSE).publish();
    liveVisionCounts = nt.getDoubleArrayTopic(SlothTuneTopics.LIVE_VISION_COUNTS).publish();
    liveVisionReject = nt.getStringTopic(SlothTuneTopics.LIVE_VISION_LAST_REJECT).publish();
    liveAccel = nt.getDoubleArrayTopic(SlothTuneTopics.LIVE_ACCEL).publish();
    liveHeading = nt.getDoubleTopic(SlothTuneTopics.LIVE_HEADING_DEG).publish();
    liveGyroNumbers = nt.getDoubleArrayTopic(SlothTuneTopics.LIVE_GYRO_NUMBERS).publish();
    liveBus = nt.getDoubleTopic(SlothTuneTopics.LIVE_BUS_VOLTS).publish();
    liveTimestamp = nt.getDoubleTopic(SlothTuneTopics.LIVE_TIMESTAMP).publish();
    liveMode = nt.getStringTopic(SlothTuneTopics.LIVE_ROBOT_MODE).publish();
    liveFms = nt.getBooleanTopic(SlothTuneTopics.LIVE_FMS_ATTACHED).publish();
    liveFaults = nt.getStringArrayTopic(SlothTuneTopics.LIVE_FAULTS).publish();
    liveAbsEncoder = nt.getStringArrayTopic(SlothTuneTopics.LIVE_ABS_ENCODER).publish();
    liveGyro = nt.getStringArrayTopic(SlothTuneTopics.LIVE_GYRO).publish();
    liveGyroDetails = nt.getStringArrayTopic(SlothTuneTopics.LIVE_GYRO_DETAILS).publish();
    liveAbsIssue = nt.getDoubleArrayTopic(SlothTuneTopics.LIVE_ABS_READ_ISSUE).publish();

    // Identity. Published once; the laptop reads it on connect.
    nt.getIntegerTopic(SlothTuneTopics.PROTOCOL).publish().set(SlothTuneTopics.PROTOCOL_VERSION);
    nt.getIntegerTopic(SlothTuneTopics.BOOT_ID).publish().set(bootId);
    nt.getStringTopic(SlothTuneTopics.ROBOT_NAME).publish().set(robotName);
    // Versions, for the laptop's network check: a Driver Station, image and code from different years
    // is one reason a robot won't run.
    nt.getStringTopic(SlothTuneTopics.ROBOT_IMAGE).publish().set(RobotImage.version());
    nt.getStringTopic(SlothTuneTopics.ROBOT_WPILIB).publish().set(edu.wpi.first.wpilibj.util.WPILibVersion.Version);
    String[] names = new String[io.moduleCount()];
    double[] locations = new double[2 * io.moduleCount()];
    for (int m = 0; m < io.moduleCount(); m++) {
      names[m] = io.moduleName(m);
      double[] xy = io.moduleLocationM(m);
      locations[2 * m] = xy[0];
      locations[2 * m + 1] = xy[1];
    }
    nt.getStringArrayTopic(SlothTuneTopics.MODULE_NAMES).publish().set(names);
    nt.getDoubleArrayTopic(SlothTuneTopics.MODULE_LOCATIONS).publish().set(locations);
    nt.getDoubleTopic(SlothTuneTopics.MAX_MODULE_SPEED).publish().set(io.maxModuleSpeedMps());
    nt.getStringTopic(SlothTuneTopics.STEER_FEEDBACK).publish().set(io.steerFeedback());
    startupReport = nt.getStringArrayTopic(SlothTuneTopics.STARTUP_REPORT).publish();
    startupReport.set(startup.toArray(new String[0]));

    gains = new LiveGains(nt, io, config, bootId);
    // The FPGA clock restarts only when the roboRIO powers up: early in it, this is a fresh power-on
    // (maybe a new battery); later, only the robot code restarted (the same battery).
    battery = new BatteryPicker(nt, config.batteries, clock.getAsDouble() < BatteryPicker.FRESH_POWER_ON_S,
        config.batteryGrades,
        // On the roboRIO, next to the robot program (survives power-offs); the simulator keeps none.
        RobotBase.isReal() ? Filesystem.getOperatingDirectory().toPath().resolve("slothtune-battery-picks.txt") : null);
    // Beside the robot program on the roboRIO (/home/lvuser), where a deploy never writes; the
    // simulator keeps it in the project's build folder.
    numbers = new RobotNumbers(nt, bootId, RobotBase.isReal()
        ? Filesystem.getOperatingDirectory().toPath().resolve(RobotNumbers.FILE_NAME)
        : Filesystem.getOperatingDirectory().toPath().resolve("build").resolve(RobotNumbers.FILE_NAME), false);
    lastCmdSeq = cmdSeq.get();
    lastAbortSeq = abortSeq.get();
    lastOverrideSeq = overrideSeq.get();
    lastClearSeq = clearSeq.get();
    publishStatus(false);
  }

  // ------------------------------------------------------------------ motor guard

  private void watchDrivetrain() {
    if (!config.motorGuard) {
      guard.note("Motor guard switched off in slothtune.json: no heat, stall or failure"
          + " protection.");
      return;
    }
    if (simulation) {
      guard.note("Simulation: the SPARKs report no current or temperature here, so the heat, stall"
          + " and failure checks have nothing to judge. They run on the real robot.");
    }
    MotorKind drive = config.motorKinds.getOrDefault("drive", io.driveMotorKind());
    MotorKind steer = config.motorKinds.getOrDefault("steer", io.steerMotorKind());
    boolean anyDrive = false;
    boolean anySteer = false;
    for (int m = 0; m < io.moduleCount(); m++) {
      String module = io.moduleName(m);
      anyDrive |= watch(module + " drive", io.driveMotorChannel(m), drive, false, false);
      anySteer |= watch(module + " steer", io.steerMotorChannel(m), steer, false, true);
    }
    unknownNote(anyDrive, "Drive", drive, "drive");
    unknownNote(anySteer, "Steering", steer, "steer");
  }

  private void unknownNote(boolean watched, String what, MotorKind kind, String key) {
    if (watched && kind == MotorKind.NEO_UNKNOWN) {
      guard.note(String.format("%s motors: NEO V1.1 or NEO 2.0? They look identical electrically,"
          + " so the stricter %d A policy applies until slothtune.json says, e.g."
          + " \"motors\": {\"%s\": \"NEO 2.0\"}.", what, kind.policyAmps, key));
    }
  }

  /** Registers one motor; false if there was nothing to watch or the name was taken. */
  private boolean watch(String name, MotorGuard.MotorChannel channel, MotorKind kind,
      boolean mechanism, boolean stallTimer) {
    if (channel == null) {
      return false;
    }
    MotorKind k = config.motorKinds.getOrDefault(name, kind);
    try {
      guard.register(name, channel, k, config.enforceCurrentPolicy, stallTimer);
    } catch (IllegalArgumentException e) {
      guard.note(e.getMessage() + "; the second one is not watched.");
      return false;
    }
    if (channel instanceof SparkChannel sc) {
      if (!sc.bootReport().isEmpty()) {
        guard.note(String.format("%s (CAN %d) reported since it powered on: %s.", name, channel.canId(),
            sc.bootReport()));
      } else if (sc.bootPending()) {
        bootPending.add(name);  // decision 437: its fault frame isn't in yet; said with the boot report
      }
    }
    if (!mechanism) {
      drivetrainMotors.add(name);
    } else if (k == MotorKind.NEO_UNKNOWN) {
      guard.note(String.format("%s: a NEO of unknown version, so %d A. If it is a NEO 550 it needs"
          + " 20 A: say so in slothtune.json, \"motors\": {\"%s\": \"NEO 550\"}.", name,
          k.policyAmps, name));
    }
    return true;
  }

  /**
   * Watches a mechanism motor for heat, stalls and failure, and holds it to the team's current
   * policy. Call once per motor at startup, typically through a subsystem's {@code watchMotors}:
   *
   * <pre>
   *   shooter.watchMotors(tune::watchMotor);
   * </pre>
   *
   * @param name unique and readable, e.g. {@code "Shooter leader"}; slothtune.json's motor
   *     inventory can override the kind by this name
   * @param kind what the motor is. A SPARK MAX cannot tell a NEO 550 from a NEO: say which
   */
  public void watchMotor(String name, SparkBase spark, MotorKind kind) {
    if (config.motorGuard) {
      watch(name, new SparkChannel(spark, simulation), kind, true, true);
    }
  }

  /**
   * Shows a switch-like sensor (a beam break, a limit switch) in bring-up's live sensor readout, as
   * the code reads it. Call once per sensor at startup:
   *
   * <pre>
   *   tune.watchSensor("Intake beam", intakeBeam::get);
   * </pre>
   *
   * <p>The readout reads it from its own thread: pass the sensor's own read, not a field the robot
   * loop copies it into. A sensor the code reads must be registered to be seen: its port is taken,
   * so the readout can't open it.
   *
   * @param name as the design file names it, so the two are one sensor
   */
  public void watchSensor(String name, java.util.function.BooleanSupplier read) {
    addSensor(new Sensors.Registered(name, true, () -> read.getAsBoolean() ? 1 : 0));
  }

  /** As {@link #watchSensor(String, java.util.function.BooleanSupplier)}, for a number: an encoder, a distance. */
  public void watchSensor(String name, DoubleSupplier read) {
    addSensor(new Sensors.Registered(name, false, read));
  }

  /**
   * Registers a mechanism for the Systems tab and returns it to describe: how to read it, how to
   * set its goal, its subsystem, its motors and gains (see {@link TunableSystem}). slothtune.json's
   * {@code "systems"} entry of the same name gives its limits and its saved gains.
   */
  public TunableSystem system(String name, TunableSystem.Kind kind) {
    systems.removeIf(s -> s.name.equals(name));
    TunableSystem s = new TunableSystem(name, kind);
    // On a robot nothing is homed until this boot says so (TunableSystem#homed); the simulator
    // starts where it always does, so its saved limits still fit.
    s.homed = simulation;
    s.saved = config.systemGains.getOrDefault(name, Map.of());
    s.report = this::startupLine;
    // Decision 296: its measured model, for the code to read (TunableSystem#model), said at startup.
    s.model = config.systemModels.getOrDefault(name, Map.of());
    s.modelMeasured = config.systemModelMeasured.getOrDefault(name, "");
    if (s.hasModel()) {
      startupLine(name + ": model " + s.modelText().replace('|', ' ').replace(";", ", ").trim()
          + " from slothtune.json" + (s.modelMeasured.isEmpty() ? "" : " (measured)"));
    }
    // Decisions 409, 410: its saved tables (Systems tab, Shape and limits), for the code to ask.
    s.gravity = config.systemGravity.get(name);
    s.keepout = config.systemKeepouts.get(name);
    s.others = this::systemNamed;
    s.sayTables();
    double[] lim = config.systems.get(name);
    if (lim != null) {
      if (Double.isFinite(lim[0]) && Double.isFinite(lim[1])) {
        s.setLimits(lim[0], lim[1], "slothtune.json");
      }
      s.maxVelocity = lim[2];
      s.maxAccel = lim[3];
    }
    systems.add(s);
    systemsVersion++;
    return s;
  }

  /** The mechanism the code registered under that name, or null: one whose position a table goes by. */
  private TunableSystem systemNamed(String name) {
    for (TunableSystem s : systems) {
      if (s.name.equals(name)) {
        return s;
      }
    }
    return null;
  }

  /** A line for the startup report after startup: a mechanism's saved gains, as it registers. */
  private void startupLine(String line) {
    startup.add(line);
    if (startupReport != null) {
      startupReport.set(startup.toArray(new String[0]));
    }
  }

  /**
   * A game piece sensed through a motor's own current (see {@link CurrentSensor}): the motor by the
   * name the motor guard watches it under, so watch it first. Its calibration comes from
   * slothtune.json's {@code "currentSensors"}, which the Systems tab writes.
   */
  public CurrentSensor currentSensor(String name, String motorName) {
    return currentSensor(name, motorName, null);
  }

  /**
   * As {@link #currentSensor(String, String)}, for an arm or elevator: {@code system} gives its
   * position, for the current it draws empty at each position ({@code aboveBaseline}).
   */
  public CurrentSensor currentSensor(String name, String motorName, TunableSystem system) {
    MotorGuard.Motor m = guard.motor(motorName);
    if (m == null) {
      DriverStation.reportWarning("SlothTune: current sensor '" + name + "' reads motor '" + motorName
          + "', which isn't watched; it will never see a piece. Watch the motor first.", false);
    }
    CurrentSensor s = new CurrentSensor(name, motorName, m, system == null ? null : system.position);
    s.configure(config.currentSensors.get(name));
    currentSensors.removeIf(x -> x.name.equals(name));
    currentSensors.add(s);
    return s;
  }

  /**
   * Holding a game piece by its motor's current limit (see {@link HoldCurrent}): the motor by its
   * watched name, and how to set its power. slothtune.json's {@code "holds"} gives the current.
   */
  public HoldCurrent holdCurrent(String motorName, java.util.function.DoubleConsumer setDuty) {
    MotorGuard.Motor m = guard.motor(motorName);
    if (m == null) {
      DriverStation.reportWarning("SlothTune: the hold for '" + motorName
          + "' has no watched motor of that name: its current limit won't change. Watch the motor first.", false);
    }
    HoldCurrent h = new HoldCurrent(motorName, m, setDuty);
    h.configure(config.holds.get(motorName));
    holds.removeIf(x -> x.motorName.equals(motorName));
    holds.add(h);
    return h;
  }

  /** The mechanisms for the watch, and the arrays their readings go into each loop. */
  private void bindWatchSystems() {
    int k = systems.size();
    String[] names = new String[k];
    boolean[] moves = new boolean[k];
    for (int i = 0; i < k; i++) {
      names[i] = systems.get(i).name;
      moves[i] = systems.get(i).kind.positional;
    }
    watch.bindSystems(names, moves);
    ModuleWatch.Inputs in = watchIn;
    in.sysPos = new double[k];
    in.sysMin = new double[k];
    in.sysMax = new double[k];
    in.sysHomed = new double[k];
    in.sysKeep = new double[k];
    in.sysLoop = new int[k];
    in.sysSp = new double[k];
    in.sysFbPos = new double[k];
    in.sysFbVel = new double[k];
    in.sysTol = new double[k];
    watchChannels = new SparkChannel[k];
  }

  /**
   * Each mechanism's readings for the watch. A SPARK's setpoint is asked for only while its code runs
   * a closed loop on it (REVLib reads it from the SPARK; the mode is the last one the code set).
   */
  private void watchSystems(ModuleWatch.Inputs in) {
    for (int i = 0; i < in.sysPos.length && i < systems.size(); i++) {
      TunableSystem s = systems.get(i);
      in.sysPos[i] = read(s.position);
      in.sysMin[i] = s.min;
      in.sysMax[i] = s.max;
      in.sysHomed[i] = s.homed ? 1 : 0;
      in.sysKeep[i] = s.outsideAllowed();
      in.sysLoop[i] = ModuleWatch.OPEN;
      in.sysSp[i] = Double.NaN;
      in.sysFbPos[i] = Double.NaN;
      in.sysFbVel[i] = Double.NaN;
      in.sysTol[i] = 0;
      if (s.spark == null) {
        continue;
      }
      if (watchChannels[i] == null) {
        watchChannels[i] = SparkChannel.of(s.spark);
      }
      SparkChannel ch = watchChannels[i];
      try {
        var cl = s.spark.getClosedLoopController();
        int loop = loopOf(s.controlType());
        // A mode the code declared holds from startup: its loop is judged once it has been given a setpoint.
        if (loop != ModuleWatch.OPEN && ch != null && (s.declared == null || cl.getSetpoint() != 0)) {
          in.sysLoop[i] = loop;
          in.sysSp[i] = cl.getSetpoint();
          in.sysFbPos[i] = ch.feedbackPosition();
          in.sysFbVel[i] = ch.feedbackVelocity();
          in.sysTol[i] = ch.allowedError();
        }
      } catch (RuntimeException e) {
        // It won't say: nothing about its loop is judged this time.
      }
    }
  }

  /** What a SPARK's control type is to the watch: a position loop, a speed loop, or neither. */
  static int loopOf(com.revrobotics.spark.SparkBase.ControlType t) {
    if (t == null) {
      return ModuleWatch.OPEN;
    }
    switch (t) {
      case kPosition:
      case kMAXMotionPositionControl:
        return ModuleWatch.POSITION;
      case kVelocity:
      case kMAXMotionVelocityControl:
        return ModuleWatch.SPEED;
      default:
        return ModuleWatch.OPEN;
    }
  }

  private static double read(java.util.function.DoubleSupplier s) {
    try {
      return s.getAsDouble();
    } catch (RuntimeException e) {
      return Double.NaN;
    }
  }

  /**
   * A REV Blinkin LED Driver on a PWM port, created as a SPARK as REV says to (new Spark(channel)):
   * the Live tab shows the pattern the code sets, by its name in REV's table, and can try another.
   */
  public void led(String name, PWMMotorController blinkin) {
    led(name, LedDevice.blinkin(blinkin));
  }

  /**
   * An addressable LED strip: its AddressableLED and the buffer the code fills and sends with
   * setData. The Live tab draws the buffer's colors and can try a color, a rainbow or a walk along it.
   */
  public void led(String name, AddressableLED strip, AddressableLEDBuffer buffer) {
    led(name, LedDevice.strip(strip, buffer));
  }

  /**
   * A REV PDH's switchable channel powering a 12 V strip: the Live tab shows it on or off, as the PDH
   * reports it, and can try the other for a few seconds. Anything but a REV PDH has no switchable
   * channel: it is not shown, and the Driver Station says why.
   */
  public void led(String name, PowerDistribution pdh) {
    try {
      led(name, LedDevice.pdhSwitch(pdh));
    } catch (IllegalArgumentException e) {
      DriverStation.reportWarning("SlothTune: LED '" + name + "' is not shown: " + e.getMessage() + ".", false);
    }
  }

  /** Any other LED controller, as a {@link LedDevice} of its own kind. */
  public void led(String name, LedDevice device) {
    ledBoard.add(name, device);
  }

  /** The game-piece sensors and holds on NetworkTables, for the Systems tab. */
  private void publishPieces() {
    if (pieceNames == null) {
      pieceNames = nt.getStringArrayTopic(SlothTuneTopics.PIECE_NAMES).publish();
      pieceInfo = nt.getStringArrayTopic(SlothTuneTopics.PIECE_INFO).publish();
      pieceValues = nt.getDoubleArrayTopic(SlothTuneTopics.PIECE_VALUES).publish();
      holdNames = nt.getStringArrayTopic(SlothTuneTopics.HOLD_NAMES).publish();
      holdValues = nt.getDoubleArrayTopic(SlothTuneTopics.HOLD_VALUES).publish();
    }
    String[] n = new String[currentSensors.size()];
    String[] info = new String[n.length];
    double[] v = new double[4 * n.length];
    for (int i = 0; i < n.length; i++) {
      CurrentSensor s = currentSensors.get(i);
      n[i] = s.name;
      String sys = "";
      for (TunableSystem y : systems) {
        if ((s.position != null && y.position == s.position) || y.motors.contains(s.motorName)) {
          sys = y.name;
          break;
        }
      }
      info[i] = s.motorName + "|" + s.mode.key() + "|" + sys;
      v[4 * i] = s.amps();
      v[4 * i + 1] = s.detected() ? 1 : 0;
      v[4 * i + 2] = s.hasPiece() ? 1 : 0;
      v[4 * i + 3] = s.thresholdA;
    }
    pieceNames.set(n);
    pieceInfo.set(info);
    pieceValues.set(v);
    String[] hn = new String[holds.size()];
    double[] hv = new double[4 * hn.length];
    for (int i = 0; i < hn.length; i++) {
      HoldCurrent h = holds.get(i);
      hn[i] = h.motorName;
      hv[4 * i] = h.currentA;
      hv[4 * i + 1] = h.duty;
      hv[4 * i + 2] = h.isOn() ? 1 : 0;
      hv[4 * i + 3] = h.tuned ? 1 : 0;
    }
    holdNames.set(hn);
    holdValues.set(hv);
  }

  private void addSensor(Sensors.Registered s) {
    sensors.removeIf(x -> x.name().equals(s.name()));
    sensors.add(s);
  }

  /** The team's current policy for the drive motors, from slothtune.json's inventory. */
  private double drivePolicyA() {
    return config.motorKinds.getOrDefault("drive", io.driveMotorKind()).policyAmps;
  }

  /** The drive current limit in force now: the guard's, if it is watching, else YAGSL's. */
  private double driveLimitA() {
    for (String name : drivetrainMotors) {
      MotorGuard.Motor m = guard.motor(name);
      if (m != null && name.endsWith(" drive")) {
        return m.baseLimitA();
      }
    }
    return io.driveCurrentLimitA();
  }

  /** The guard itself, for robot code that wants to read a motor's state. */
  public MotorGuard motors() {
    return guard;
  }

  /** The brownout guard (decision 341), for robot code that wants to read what it is doing. */
  public BrownoutGuard brownoutGuard() {
    return brownout;
  }

  /**
   * Holds every motor's heat shutoff at half current for a while: for a match where losing a
   * motor costs more than the motor. Bind it to a button. Stalls still cut out.
   *
   * @return what happened, for a log or a dashboard
   */
  public String overrideMotorShutoffs(double seconds) {
    return guard.override("ALL", seconds, clock.getAsDouble());
  }

  /**
   * Motors cut off that the heat override can't bring back, e.g. {@code "Intake pivot (stalled:
   * clear the jam)"}; empty when none. Read it after {@link #overrideMotorShutoffs} to tell the
   * driver whether the override took: a long buzz when it didn't.
   */
  public List<String> motorsStillOff() {
    return guard.beyondOverride();
  }

  private void handleMotorOverride(double now) {
    long seq = overrideSeq.get();
    if (seq == lastOverrideSeq) {
      return;
    }
    lastOverrideSeq = seq;
    String msg = overrideBootId.get() != bootId
        ? "Ignored: that override was sent to an earlier boot of the robot."
        : guard.override(overrideName.get(), overrideSeconds.get(), now);
    overrideAckMessage.set(msg);
    overrideAckSeq.set(seq);
  }

  /** The laptop's Clear sticky faults: every controller's, the gyro's, and the guard's counts. */
  private void handleClearSticky() {
    long seq = clearSeq.get();
    if (seq == lastClearSeq) {
      return;
    }
    lastClearSeq = seq;
    String msg;
    if (clearBootId.get() != bootId) {
      msg = "Ignored: that was sent to an earlier boot of the robot.";
    } else {
      int n = guard.clearSticky();
      boolean gyro = io.gyroClearStickyFaults().ok();
      boolean pdh = AkLogging.clearPdhStickyFaults();
      msg = String.format(Locale.ROOT, "Cleared the sticky faults on %d controller%s%s%s, and the counts of drop-outs, "
          + "reboots and low supply.%s",
          n, n == 1 ? "" : "s", gyro ? ", the gyro" : "", pdh ? ", the PDH" : "",
          pdh ? "" : " No REV PDH answered, so its own faults are as they were.");
    }
    clearAckMessage.set(msg);
    clearAckSeq.set(seq);
  }

  private StringArrayPublisher liveStrings(String topic) {
    return liveStrings.computeIfAbsent(topic, k -> nt.getStringArrayTopic(k).publish());
  }

  private static final int MOTORS_EVERY = 5;
  private long motorsLoop;

  /** Decision 274: read each bus the wiring map lists, by the port it is plugged into. */
  void setCanBuses(WiringMap wiring) {
    int[] ports = wiring.buses().stream().mapToInt(b -> b.port).distinct().toArray();
    canPorts = ports.length == 0 ? new int[] {0} : ports;
    canByBus = new double[canPorts.length][];
    java.util.Arrays.fill(canByBus, new double[0]);
    canErrorLoopsByBus = new long[canPorts.length];
  }

  /**
   * Decision 256: every loop: each CAN bus's status, and a running count of the loops that saw an
   * error on it (decision 274: one per bus).
   */
  private void countCanErrors() {
    for (int b = 0; b < canPorts.length; b++) {
      double[] s = signals.canStatus(canPorts[b]);
      canByBus[b] = s;
      // The error counters recover within milliseconds, so a laptop polling a few times a second
      // misses most glitches; a running count of loops that saw any does not.
      if (s.length >= 5 && (s[3] > 0 || s[4] > 0)) {
        canErrorLoopsByBus[b]++;
      }
    }
  }

  /** A bus's five counters and its error-loop count; empty when its status can't be read. */
  private double[] withErrorLoops(int b) {
    if (canByBus[b].length < 5) {
      return canByBus[b];
    }
    double[] out = java.util.Arrays.copyOf(canByBus[b], 6);
    out[5] = canErrorLoopsByBus[b];
    return out;
  }

  private void publishMotors() {
    List<MotorGuard.Motor> list = guard.motors();
    int n = list.size();
    String[] names = new String[n];
    String[] kinds = new String[n];
    String[] stages = new String[n];
    String[] causes = new String[n];
    String[] flags = new String[n];
    String[] history = new String[n];
    String[] settings = new String[n];
    double[] duty = new double[n];
    double[] rpm = new double[n];
    double[] heat = new double[n];
    double[] temp = new double[n];
    double[] amps = new double[n];
    double[] limit = new double[n];
    double[] base = new double[n];
    double[] stall = new double[n];
    double[] override = new double[n];
    double[] present = new double[n];
    double[] drops = new double[n];
    double[] resets = new double[n];
    double[] brownouts = new double[n];
    double[] busVolts = new double[n];
    double[] canIds = new double[n];
    String[] models = new String[n];
    String[] classes = new String[n];
    String[] firmware = new String[n];
    double now = clock.getAsDouble();
    for (int i = 0; i < n; i++) {
      MotorGuard.Motor m = list.get(i);
      names[i] = m.name;
      kinds[i] = m.kind.label;
      stages[i] = m.stage().name();
      causes[i] = m.cause();
      flags[i] = m.flags();
      history[i] = m.history();
      settings[i] = m.settings();
      duty[i] = m.duty();
      rpm[i] = m.rpm();
      heat[i] = 100 * m.heatFraction();
      temp[i] = m.tempC();
      amps[i] = m.amps();
      limit[i] = m.activeLimitA();
      base[i] = m.baseLimitA();
      stall[i] = m.stallSeconds();
      override[i] = m.overrideRemainingS(now);
      present[i] = m.present() ? 1 : 0;
      drops[i] = m.dropouts();
      resets[i] = m.resets();
      brownouts[i] = m.brownouts();
      busVolts[i] = m.busVolts();
      canIds[i] = m.canId();
      models[i] = m.controllerModel();
      classes[i] = m.controllerClass();
      firmware[i] = m.firmware();
    }
    liveStrings(SlothTuneTopics.MOTORS_CONTROLLERS).set(models);
    liveStrings(SlothTuneTopics.MOTORS_CODE_CONTROLLERS).set(classes);
    liveStrings(SlothTuneTopics.MOTORS_FIRMWARE).set(firmware);
    liveStrings(SlothTuneTopics.MOTORS_SETTINGS).set(settings);
    liveArray(SlothTuneTopics.MOTORS_DUTY).set(duty);
    liveArray(SlothTuneTopics.MOTORS_PRESENT).set(present);
    liveArray(SlothTuneTopics.MOTORS_DROPOUTS).set(drops);
    liveArray(SlothTuneTopics.MOTORS_RESETS).set(resets);
    liveArray(SlothTuneTopics.MOTORS_BROWNOUTS).set(brownouts);
    liveArray(SlothTuneTopics.MOTORS_BUS_VOLTS).set(busVolts);
    liveArray(SlothTuneTopics.MOTORS_CAN_IDS).set(canIds);
    countCanErrors();
    liveArray(SlothTuneTopics.WIRING_CAN).set(withErrorLoops(0));
    // Decision 274: every bus, seven numbers each: its port, then the six above (NaN when unknown).
    double[] buses = new double[canPorts.length * 7];
    Map<Integer, double[]> byPort = new java.util.HashMap<>();
    for (int b = 0; b < canPorts.length; b++) {
      double[] c = withErrorLoops(b);
      byPort.put(canPorts[b], c);
      buses[7 * b] = canPorts[b];
      for (int k = 0; k < 6; k++) {
        buses[7 * b + 1 + k] = k < c.length ? c[k] : Double.NaN;
      }
    }
    liveArray(SlothTuneTopics.WIRING_CAN_BUSES).set(buses);
    AkLogging.recordCan(buses);
    lap(7);
    if (dashboard != null) {
      dashboard.update(list, byPort, guard.overrideRemainingS(now));
    }
    lap(8);
    liveStrings(SlothTuneTopics.MOTORS_NAMES).set(names);
    liveStrings(SlothTuneTopics.MOTORS_KINDS).set(kinds);
    liveStrings(SlothTuneTopics.MOTORS_STAGE).set(stages);
    liveStrings(SlothTuneTopics.MOTORS_CAUSE).set(causes);
    liveStrings(SlothTuneTopics.MOTORS_FLAGS).set(flags);
    liveStrings(SlothTuneTopics.MOTORS_HISTORY).set(history);
    liveArray(SlothTuneTopics.MOTORS_RPM).set(rpm);
    liveArray(SlothTuneTopics.MOTORS_HEAT_PCT).set(heat);
    liveArray(SlothTuneTopics.MOTORS_TEMP_C).set(temp);
    liveArray(SlothTuneTopics.MOTORS_AMPS).set(amps);
    liveArray(SlothTuneTopics.MOTORS_LIMIT_A).set(limit);
    liveArray(SlothTuneTopics.MOTORS_BASE_LIMIT_A).set(base);
    liveArray(SlothTuneTopics.MOTORS_STALL_S).set(stall);
    liveArray(SlothTuneTopics.MOTORS_OVERRIDE_S).set(override);
    // Decision 341: what the brownout guard sees and does (or would do, in shadow), at 10 Hz.
    liveArray(SlothTuneTopics.BROWNOUT_STATE).set(brownout.state());
    brownoutNow.set(brownout.now());
    brownoutLast.set(brownout.last());
    List<String> report = guard.report();
    if (report.size() != publishedReportLines) {
      publishedReportLines = report.size();
      motorsReport.set(report.toArray(new String[0]));
      for (String line : report) {
        System.out.println("[slothtune] motors: " + line);
      }
    }
    if (guard.eventCount() != publishedEvents) {
      publishedEvents = guard.eventCount();
      motorsEvents.set(guard.events().toArray(new String[0]));
    }
  }

  /** Applies what {@code slothtune.json} asks for, once, and says what it did. */
  /** A pod's values over the shared ones: NaN keeps the shared value. */
  static double[] merge(double[] own, double[] shared) {
    double[] out = shared.clone();
    for (int i = 0; i < Math.min(own.length, out.length); i++) {
      if (!Double.isNaN(own[i])) {
        out[i] = own[i];
      }
    }
    return out;
  }

  /**
   * The gyro's own commands, from the laptop's Calibrate tab: calibrate (robot disabled, so nothing
   * moves it), blink its light for a while so a person can find it, or clear its sticky faults.
   */
  private DrivetrainIO.ApplyResult gyroCommand(String cmd, TestArgs args, double now) {
    switch (cmd) {
      case "gyro_calibrate":
        if (signals.enabled()) {
          return DrivetrainIO.ApplyResult.failed("Disable the robot first: the gyro must stay still while it calibrates.");
        }
        return io.gyroCalibrate();
      case "gyro_identify":
        DrivetrainIO.ApplyResult r = io.gyroIdentify(true);
        if (r.ok()) {
          identifyUntil = now + args.get("seconds", 10, 1, 60);
        }
        return r;
      case "gyro_identify_stop":
        identifyUntil = 0;
        return io.gyroIdentify(false);
      case "gyro_clear_faults":
        return io.gyroClearStickyFaults();
      default:
        return DrivetrainIO.ApplyResult.failed("Unknown gyro command '" + cmd + "'.");
    }
  }

  /** Applies one setting and says how it went: one that throws is said, and the robot starts all the same (591). */
  private static String applied(String setting, java.util.function.Supplier<DrivetrainIO.ApplyResult> apply) {
    try {
      return apply.get().message();
    } catch (RuntimeException e) {
      DriverStation.reportError("[slothtune] slothtune.json's " + setting + " wasn't applied: " + e, e.getStackTrace());
      return setting + " wasn't applied: " + e;
    }
  }

  private List<String> applyStartupConfig() {
    List<String> report = new ArrayList<>(config.warnings);
    if (config.canandgyroApply) {
      String g = applied("canandgyro", () -> io.applyGyroFramePeriods(config.canandgyroYawMs / 1000.0,
          config.canandgyroAngularPositionMs / 1000.0, config.canandgyroAngularVelocityMs / 1000.0,
          config.canandgyroAccelerationMs / 1000.0, config.canandgyroStatusMs / 1000.0));
      if (!g.isEmpty()) {
        report.add(g);
      }
    }
    if (!config.visionCameras.isEmpty()) {
      report.add("Vision: " + String.join(", ", config.visionCameras) + (config.feedPoseEstimator
          ? "; accepted poses feed the pose estimator"
          : "; poses shown on the Live tab only (vision.feedPoseEstimator is off)"));
    }
    if ("absolute".equals(config.steerFeedback)) {
      report.add("Steer feedback: " + applied("steerFeedback", io::useAbsoluteSteerFeedback));
    } else {
      // Decision 223: an offset absolute steering left in a SPARK would be taken twice on the motor encoder.
      String left = applied("steerFeedback", io::clearLeftoverSteerOffsets);
      if (!left.isEmpty()) {
        report.add("Steer feedback: " + left);
      }
    }
    if (config.encoderAutoSync) {
      report.add(applied("encoderAutoSync",
          () -> io.applyEncoderAutoSync(true, config.encoderAutoSyncDeadbandDeg)));
    }
    if (config.driveVelocityPeriodMs > 0 && config.driveVelocityDepth > 0) {
      report.add(applied("driveVelocityFilter",
          () -> io.applyDriveVelocityFilter(config.driveVelocityPeriodMs, config.driveVelocityDepth)));
    }
    for (Map.Entry<String, double[]> e : config.driveFeedforward.entrySet()) {
      int m = moduleIndex(e.getKey());
      if (m < 0) {
        report.add("driveFeedforward names a module that does not exist: " + e.getKey());
        continue;
      }
      double[] f = e.getValue();
      report.add(applied("driveFeedforward", () -> io.applyDriveFeedforward(m, f[0], f[1], f[2])));
    }
    // A pod's own gains, over the shared ones: a value it doesn't give keeps the shared one.
    for (Map.Entry<String, Map<String, double[]>> e : config.podGains.entrySet()) {
      int m = moduleIndex(e.getKey());
      if (m < 0) {
        report.add("podGains names a module that does not exist: " + e.getKey());
        continue;
      }
      double[] s = e.getValue().get("steer");
      if (s != null) {
        double[] k = merge(s, io.steerPid(m));
        report.add(applied("podGains", () -> io.applySteerPid(m, k[0], k[1], k[2], k[3])));
      }
      double[] d = e.getValue().get("drive");
      if (d != null) {
        double[] k = merge(d, io.drivePid(m));
        report.add(applied("podGains", () -> io.applyDrivePid(m, k[0], k[1], k[2], k[3])));
      }
    }
    if (config.angularVelocityCompensationTeleop || config.angularVelocityCompensationAuto) {
      report.add(applied("angularVelocityCompensation", () -> io.applyAngularVelocityCompensation(
              config.angularVelocityCompensationTeleop,
              config.angularVelocityCompensationAuto,
              config.angularVelocityCoefficient)));
    }
    if (config.chassisDiscretizationTeleop != null || config.chassisDiscretizationAuto != null) {
      report.add(applied("chassisDiscretization", () -> io.applyChassisDiscretization(
              config.chassisDiscretizationTeleop == null || config.chassisDiscretizationTeleop,
              config.chassisDiscretizationAuto != null && config.chassisDiscretizationAuto,
              config.chassisDiscretizationDtS)));
    }
    if (config.headingCorrection != null) {
      report.add(applied("headingCorrection",
          () -> io.applyHeadingCorrection(config.headingCorrection, config.headingCorrectionDeadband)));
    }
    if (report.isEmpty()) {
      report.add("slothtune.json changes nothing in the drive train; YAGSL runs exactly as configured.");
    }
    for (String line : report) {
      System.out.println("[slothtune] " + line);
    }
    return report;
  }

  /**
   * Gives tests AprilTag ground truth. Call once from robot code that has a vision pose; the
   * laptop's AprilTags switch then decides whether it is used. Without this, tests use the gyro and
   * a tape measure instead — tuning works on a practice field with no tags at all.
   */
  public void setVisionPoseSupplier(Supplier<Optional<Pose2d>> visionPose) {
    this.vision = visionPose;
  }

  /**
   * Gives tests AprilTag ground truth from cameras, every observation checked by
   * {@link VisionGate} first. Preferred over {@link #setVisionPoseSupplier}: rejected frames are
   * counted with a reason, so a bad camera transform shows up as a rejection count, not as a
   * confidently wrong test result. For the Luma P1/P2, wrap PhotonLib; see
   * docs/VISION_LUMA_PHOTONVISION.md.
   */
  public void setVisionSource(VisionSource source) {
    this.visionSource = source;
  }

  /** The gate the tools use, so robot code can apply the same rules to its pose estimator. */
  public VisionGate visionGate() {
    return visionGate;
  }

  private void pollVision(double now) {
    if (visionSource == null) {
      return;
    }
    double[] pose = io.pose();
    for (VisionSource.Observation o : visionSource.poll()) {
      VisionGate.Verdict v = visionGate.check(o, now, new double[] {pose[0], pose[1]});
      if (v.accepted() && o.timestampS() >= lastVisionTimeS) {
        lastVisionPose = new double[] {o.xM(), o.yM(), o.headingDeg()};
        lastVisionTimeS = o.timestampS();
        if (o.tagCount() >= 2) {
          AkLogging.recordVisionPose(lastVisionPose);
        }
      }
      if (v.accepted() && config.feedPoseEstimator) {
        double[] sd = VisionTrust.stdDevs(o);
        io.addVisionMeasurement(o.xM(), o.yM(), o.headingDeg(), o.timestampS(), sd[0], sd[1]);
        visionFed++;
      }
    }
    liveVisionCounts.set(new double[] {visionGate.accepted(), visionGate.rejected()});
    liveVisionReject.set(visionGate.lastReject());
    List<VisionSource.TagSighting> seen = visionSource.sightings();
    double[] flat = new double[seen.size() * 10];
    String[] cams = new String[seen.size()];
    for (int i = 0; i < seen.size(); i++) {
      VisionSource.TagSighting s = seen.get(i);
      System.arraycopy(new double[] {s.tagId(), s.xM(), s.yM(), s.zM(), s.qw(), s.qx(), s.qy(), s.qz(),
          s.ambiguity(), s.timestampS()}, 0, flat, 10 * i, 10);
      cams[i] = s.camera();
    }
    liveArray(SlothTuneTopics.LIVE_VISION_SIGHTINGS).set(flat);
    liveStrings(SlothTuneTopics.LIVE_VISION_SIGHTING_CAMERAS).set(cams);
    if (seen.size() >= 2 && now - lastTagLogS >= TAG_LOG_S) {
      lastTagLogS = now;
      AkLogging.recordTags(flat, cams);
    }
  }

  /** The cameras slothtune.json's {@code "vision"} lists, for {@code PhotonVisionSetup}. */
  public List<String> visionCameras() {
    return List.copyOf(config.visionCameras);
  }

  /** Which official AprilTag layout the cameras start from: "welded" or "andymark". */
  public String visionField() {
    return config.visionField;
  }

  /** Camera poses handed to the drivetrain's pose estimator since boot. */
  public long visionPosesFed() {
    return visionFed;
  }

  /**
   * Where camera {@code name} sits on the robot, from slothtune.json's {@code "cameras"} (which the
   * Calibrate tab measures), for {@code PhotonVisionSource}. Empty when it isn't there yet.
   */
  public Optional<Transform3d> cameraMount(String name) {
    double[] v = config.cameras.get(name);
    if (v == null) {
      return Optional.empty();
    }
    return Optional.of(new Transform3d(v[0], v[1], v[2],
        new Rotation3d(Math.toRadians(v[3]), Math.toRadians(v[4]), Math.toRadians(v[5]))));
  }

  /** True while a test is driving the motors. A drive command can check this and stand down. */
  public boolean isTestActive() {
    return state == State.RUNNING && proc != null && proc.spinsWheels();
  }

  /** Why the live gains last changed, as the match log records it. */
  String gainsReason() {
    return gains.reason();
  }

  /** The environment the robot believes it is in. Simulation always reports SIM. */
  public TestEnvironment environment() {
    if (simulation) {
      return TestEnvironment.SIM;
    }
    TestEnvironment env = TestEnvironment.parse(envMode.get());
    return env == TestEnvironment.SIM ? TestEnvironment.UNSET : env;
  }

  // Decision 221 (Stuart 12-05): what this loop costs on the robot, part by part. Black team's loop ran
  // 31 ms of its 20 ms every loop, and WPILib's own timing names only robotPeriodic. Once a minute, while
  // the average is over LOOP_WARN_MS, one line says which parts take it.
  // Decision 318 (12-14): live data and the module watch, motor data and its alerts, timed apart.
  private static final String[] LOOP_PARTS = {"tracking", "motor guard", "PDH", "battery", "vision",
      "live data", "module watch", "motor data", "motor alerts", "overrides", "LEDs", "AdvantageKit",
      "gains", "systems", "sensors", "tests", "status", "radio and faults", "brownout guard", "commands",
      "health", "CAN listener"};
  private static final double LOOP_WARN_MS = 10.0;
  private static final double LOOP_WINDOW_S = 5.0;
  private static final double LOOP_SAY_EVERY_S = 60.0;
  private final long[] loopNs = new long[LOOP_PARTS.length];
  // One loop that freezes (12-25): this call's own parts, and the whole robot loop from one call to the
  // next, so LoopFreeze can say whose time a 70 ms loop was. The average above can't: it moves 0.2 ms.
  private final long[] thisNs = new long[LOOP_PARTS.length];
  private final LoopFreeze freeze = new LoopFreeze();
  private final LateLoops lateLoops = new LateLoops();
  private static final List<java.lang.management.GarbageCollectorMXBean> GC_BEANS =
      java.lang.management.ManagementFactory.getGarbageCollectorMXBeans();
  private long loopStartNs;
  private long loopGcMs;
  private double ownMs;
  private double ownPartMs;
  private String ownPart = "";
  private long loopMark;
  private int loopCount;
  private double loopWindowS = Double.NaN;
  private double loopSaidS = -1e9;
  // Decision 488: the first window is the code starting, when every signal is read once: 22 to 31 ms a
  // loop on a real robot, said at every start, and it kept the next minute's report from being said.
  private boolean loopStarted;

  /** Books the time since the last lap to a part of the loop, and says how long that was, ns. */
  private long lap(int part) {
    long t = System.nanoTime();
    long ns = t - loopMark;
    loopNs[part] += ns;
    thisNs[part] += ns;
    loopMark = t;
    return ns;
  }

  /** Java's garbage collection so far, ms. No iterator: this runs every loop. */
  private static long gcTotalMs() {
    long ms = 0;
    for (int i = 0; i < GC_BEANS.size(); i++) {
      ms += Math.max(0L, GC_BEANS.get(i).getCollectionTime());
    }
    return ms;
  }

  /**
   * The whole robot loop that just ended, from the last call's start to this one's: a frozen one is
   * said (LoopFreeze). Only on a real robot while enabled: a laptop's simulator stalls for its own
   * reasons, and disabled is when code deploys and starts.
   */
  private void noteLoop(double now) {
    long gc = gcTotalMs();
    if (loopStartNs != 0 && !simulation && signals.enabled()) {
      double loopMs = (loopMark - loopStartNs) / 1e6;
      String line = freeze.loop(now, loopMs, ownMs, ownPart, ownPartMs, gc - loopGcMs);
      if (line != null) {
        DriverStation.reportWarning(line, false);
      }
      // Decision 489: the ordinary late loops, counted under whose time they were.
      String late = lateLoops.loop(loopMs, ownMs, gc - loopGcMs);
      if (late != null) {
        DriverStation.reportWarning(late, false);
      }
    }
    loopStartNs = loopMark;
    loopGcMs = gc;
    java.util.Arrays.fill(thisNs, 0L);
  }

  /** What this call took, and its slowest part, kept for noteLoop at the next call. */
  private void ownLoop() {
    long total = 0;
    int slowest = 0;
    for (int i = 0; i < thisNs.length; i++) {
      total += thisNs[i];
      if (thisNs[i] > thisNs[slowest]) {
        slowest = i;
      }
    }
    ownMs = total / 1e6;
    ownPart = LOOP_PARTS[slowest];
    ownPartMs = thisNs[slowest] / 1e6;
  }

  /** The loop's cost, said when it is high: "Sloth Tune's loop: 24.1 ms: motor guard 8.2, ..." */
  private void loopReport(double now) {
    ownLoop();
    loopCount++;
    if (Double.isNaN(loopWindowS)) {
      loopWindowS = now;
    }
    if (now - loopWindowS < LOOP_WINDOW_S) {
      return;
    }
    double total = 0;
    for (long ns : loopNs) {
      total += ns;
    }
    double avgMs = total / 1e6 / loopCount;
    if (loopStarted && avgMs > LOOP_WARN_MS && now - loopSaidS >= LOOP_SAY_EVERY_S) {
      loopSaidS = now;
      Integer[] order = new Integer[LOOP_PARTS.length];
      for (int i = 0; i < order.length; i++) {
        order[i] = i;
      }
      java.util.Arrays.sort(order, (a, b) -> Long.compare(loopNs[b], loopNs[a]));
      // Sloth Tune's log reader finds the line by these words (dslog.py, decision 488).
      StringBuilder sb = new StringBuilder(String.format(Locale.ROOT,
          "[slothtune] Sloth Tune's loop: %.1f ms a loop on average (warns over %.0f):", avgMs, LOOP_WARN_MS));
      for (int k = 0; k < 5; k++) {
        sb.append(String.format(Locale.ROOT, " %s %.1f;", LOOP_PARTS[order[k]], loopNs[order[k]] / 1e6 / loopCount));
      }
      DriverStation.reportWarning(sb.toString(), false);
    }
    loopStarted = true;
    java.util.Arrays.fill(loopNs, 0L);
    loopCount = 0;
    loopWindowS = now;
  }

  /** Call every robot loop, after the command scheduler. Never throws. */
  /** Decision 311a: the carpet correction, re-read whenever the robot numbers change. */
  private CarpetCorrection carpet = CarpetCorrection.none();

  private String carpetFrom;

  private void applyCarpet() {
    String text = numbers.text();
    if (!text.equals(carpetFrom)) {
      carpetFrom = text;
      carpet = CarpetCorrection.fromNumbers(text);
      System.out.println("[slothtune] carpet correction " + carpet.describe());
    }
    if (!carpet.on()) {
      return;
    }
    int n = io.moduleCount();
    double[] pos = new double[n];
    double[] steer = new double[n];
    double speed = 0;
    for (int i = 0; i < n; i++) {
      pos[i] = io.drivePositionM(i);
      steer[i] = io.steerDeg(i);
      speed = Math.max(speed, Math.abs(io.driveMps(i)));
    }
    boolean allowed = signals.enabled() && !simulation && state != State.RUNNING && state != State.WAITING;
    double[] shift = carpet.update(pos, steer, io.pose()[2], speed, allowed);
    if (shift != null) {
      io.shiftPose(shift[0], shift[1]);
    }
  }

  public void periodic() {
    double now = clock.getAsDouble();
    loopMark = System.nanoTime();
    // Decision 591: each part on its own, so one that fails every loop doesn't take the rest with it.
    // First what a match needs: the PDH, then the brownout guard, which sets its caps from this loop's
    // battery before the motor guard sends any limit (decision 341).
    part("loop times", now, () -> noteLoop(now));
    part("the laptop's connection", now, () -> trackClient(now));
    part("the robot's motion", now, () -> trackChassis(now));
    lap(0);
    part("PDH power", now, this::readPdhPower);
    lap(2);
    if (!part("the brownout guard", now, () -> guardBrownout(now))) {
      brownout.letGo();
    }
    lap(18);
    part("the motor guard", now, () -> guard.update(now));
    lap(1);
    part("a controller's restart", now, () -> {
      if (restarts == null) {
        restarts = new Restarts(io, guard, gains, systems);
      }
      restarts.update(now, gainsBlocked());
    });
    part("the battery", now, () -> trackBattery(now));
    lap(3);
    part("vision", now, () -> pollVision(now));
    lap(4);
    part("live data", now, () -> publishLive(now));
    lap(6);
    // Decision 256 (12-05: Sloth Tune's own loop took 10.6 ms of every 20, "motor data" the most): every
    // motor's settings, firmware and status at 10 Hz (the laptop reads them at 10 Hz); the CAN error
    // count, which catches glitches that last milliseconds, still every loop.
    boolean all = motorsLoop++ % MOTORS_EVERY == 0;
    part("motor data", now, all ? this::publishMotors : this::countCanErrors);
    lap(7);
    part("the laptop's requests", now, () -> {
      handleMotorOverride(now);
      handleClearSticky();
      numbers.poll();
      applyCarpet();
    });
    lap(9);
    part("the LEDs", now, () -> ledBoard.periodic(now, signals.enabled(), signals.fmsAttached(), simulation));
    lap(10);
    // Decision 318: the module readings live data took this loop, and each motor at 10 Hz.
    part("the match log", now, () -> AkLogging.record(io, akSteer, akDriveV, akSteerSp, akDriveSp, guard.motors(),
        state == State.RUNNING ? lastTest : "", motorsLoop));
    lap(11);
    // No gain changes during a match or a test, from any path: the laptop, an agent, AdvantageScope.
    part("gains", now, () -> {
      handleSimEnable();
      gains.poll(gainsBlocked());
      gains.pollTuning(gainsBlocked());
    });
    lap(12);
    part("mechanisms", now, () -> {
      if (systemBoard == null) {
        systemBoard = new SystemBoard(nt, bootId, systems);
      }
      systemBoard.periodic(gainsBlocked());
    });
    lap(13);
    part("game pieces", now, () -> {
      for (CurrentSensor s : currentSensors) {
        s.update(now);
      }
      publishPieces();
      Map<String, Double> gainsNow = gains.takeChanged();
      if (gainsNow != null) {
        AkLogging.recordGains(gainsNow, gains.reason());
      }
    });
    lap(14);
    part("tests", now, () -> {
      handleAbort();
      handleCommand(now);
      runActive(now);
    });
    lap(15);
    // Decisions 320 and 321: the radio's newest answer and the alerts' counts, each only when it changed.
    part("the radio", now, () -> {
      if (radio != null) {
        radio.record(radioSink);
      }
      if (dashboard != null && dashboard.faults.dirty()) {
        AkLogging.recordFaults(dashboard.faults);
      }
    });
    lap(17);
    // Decision 440: what is running, walked every loop; written only on a loop where it changed.
    part("the command log", now, () -> {
      if (commands != null) {
        commands.update();
        if (commands.dirty()) {
          commands.drain(commandSink);
        }
      }
    });
    lap(19);
    part("device health", now, () -> logHealth(now));
    lap(20);
    // Decision 428: who was last heard on the CAN bus. Off (null) unless slothtune.json asks; it
    // is handed its own cost, and switches itself off if that is too much.
    part("the CAN listener", now, () -> {
      if (canHeard != null) {
        if (canHeard.on()) {
          expectCanDevices();
          canHeard.update(now);
        }
        if (canHeard.dirty()) {
          canHeard.drain(canSink);
        }
      }
    });
    long canNs = lap(21);
    part("status", now, () -> {
      if (canHeard != null) {
        canHeard.cost(canNs, now);
      }
      publishStatus(isDeadmanHeld(now));
      publishLive();
    });
    lap(16);
    part("loop times", now, () -> loopReport(now));
  }

  /** Why no gain may change now, or null. */
  private String gainsBlocked() {
    return signals.fmsAttached() ? "the FMS is attached"
        : state == State.RUNNING || state == State.WAITING ? "a test is running" : null;
  }

  private void trackBattery(double now) {
    edu.wpi.first.networktables.ConnectionInfo[] conns = nt.getConnections();
    // Decision 340: enabled time with the FMS attached is a match, for the battery's freshness.
    String batteryId = battery.update(now, conns.length, io.busVolts(), !signals.enabled(), signals.fmsAttached());
    List<String> peerIds = new ArrayList<>(conns.length);
    List<String> tools = new ArrayList<>(2);
    for (edu.wpi.first.networktables.ConnectionInfo c : conns) {
      peerIds.add(c.remote_id + "@" + c.remote_ip + ":" + c.remote_port);
      // Decision 593: the pages and command lines of Sloth Tune; not its stand-in Driver Station.
      if (c.remote_id.startsWith("slothtune") && !c.remote_id.startsWith("slothtune-fakeds")) {
        tools.add(c.remote_id + " " + c.remote_ip);
      }
    }
    if (!tools.equals(laptopsNow)) {
      laptopsNow = tools;
      laptops.set(tools.toArray(new String[0]));
    }
    gains.peers(peerIds, now);  // decision 178: values re-sent on connecting aren't edits
    if (dashboard != null) {
      dashboard.battery(batteryId);
    }
    AkLogging.recordBattery(batteryId);
  }

  private void logHealth(double now) {
    // Decisions 431, 437: each SPARK's fault words when they change, and the boot report, once.
    sticky.update(now, guard);
    if (sticky.dirty()) {
      sticky.drain(stickySink);
    }
    // Decision 433: each SPARK's status frame periods, for the bus-load budget, when they change.
    canFrames.update(guard);
    if (canFrames.dirty()) {
      canFrames.drain(canFramesSink);
    }
    // Decisions 430, 434: the roboRIO's and the PDH's health, once a second, sent on change.
    health.update(now, signals, canHeard == null ? Double.NaN : canHeard.pdhSinceS(now));
    if (health.dirty()) {
      health.drain(healthSink);
    }
    if (bootReport == null) {
      makeBootReport(now);
    } else if (!bootPending.isEmpty()) {
      bootNotes();
    }
  }

  /** How often a part that keeps failing is said again, seconds. */
  static final double PART_AGAIN_S = 10;

  /** The errors each part of the loop has had: {how many, when last said}. */
  private final Map<String, double[]> partErrors = new java.util.HashMap<>();

  /**
   * Runs one part of the loop. An error in it is caught here: said at once with where it came from, then
   * every {@value #PART_AGAIN_S} s in one line while it goes on, and a running test is stopped.
   *
   * @return whether it ran to its end
   */
  private boolean part(String what, double now, Runnable work) {
    try {
      work.run();
      return true;
    } catch (RuntimeException e) {
      double[] seen = partErrors.computeIfAbsent(what + " " + e.getClass().getName(), k -> new double[] {0, now});
      seen[0]++;
      if (seen[0] == 1) {
        DriverStation.reportError("[slothtune] An error in " + what + "; the rest keeps running: " + e, e.getStackTrace());
      } else if (now - seen[1] >= PART_AGAIN_S) {
        seen[1] = now;
        DriverStation.reportWarning("[slothtune] The error in " + what + " has now happened "
            + (long) seen[0] + " times: " + e, false);
      }
      if (proc != null) {
        finish(State.ABORTED, "The tuning harness hit an error and stopped the test: " + e);
      }
      return false;
    }
  }

  /** For tests: how many errors the loop's parts have had. */
  int partErrorCount() {
    double n = 0;
    for (double[] seen : partErrors.values()) {
      n += seen[0];
    }
    return (int) n;
  }

  /** Tells the CAN listener which devices should be there: the guard's real SPARKs, and the PDH. */
  private void expectCanDevices() {
    if (guard.motorCount() != canExpectedMotors) {
      canExpectedMotors = guard.motorCount();
      for (MotorGuard.Motor m : guard.motors()) {
        if (!m.channel.simulated()) {
          canHeard.expect(false, m.canId(), m.name, m.channel.statusPeriodS());
        }
      }
    }
    if (!canExpectedPdh) {
      int pdh = signals.pdhCanId();
      if (pdh >= 0) {
        canExpectedPdh = true;
        canHeard.expect(true, pdh, "PDH", Double.NaN);
      }
    }
  }

  /** The status frame entries as last logged ({@link CanFrames}); null before the first loop. */
  String[] canFrames() {
    return canFramesLogged == null ? null : canFramesLogged.clone();
  }

  /** For tests: a CAN listener of their own (the robot's comes from {@link #install}, when asked for). */
  void setCanHeard(CanHeard canHeard) {
    this.canHeard = canHeard;
  }

  /** For tests: a radio poller of their own (the robot's comes from {@link #install}). */
  void setRadio(RadioStatus radio) {
    this.radio = radio;
  }

  /**
   * Decision 437: the boot report, made once, {@value #BOOT_REPORT_S} s after the first loop (time
   * for every SPARK's fault frame to come in and for mechanisms to register their motors): what each
   * SPARK still remembered from before this run, read before the library cleared it. With it go
   * the roboRIO's and the PDH's health as last read (decisions 430, 434).
   */
  private void makeBootReport(double now) {
    if (Double.isNaN(bootReportAtS)) {
      bootReportAtS = now + BOOT_REPORT_S;
    }
    if (now < bootReportAtS) {
      return;
    }
    bootReport = StickyLog.bootReport(guard.motors());
    AkLogging.recordBoot(bootReport);
    AkLogging.recordBootSettings(bootSettings());
    AkLogging.recordBootHealth(health.rio(), health.pdh());
    bootNotes();
  }

  /**
   * The startup line of each SPARK whose fault frame came in after it was registered, once it has
   * been read; one still unread (a SPARK not on the bus yet) stays listed and is asked again.
   */
  private void bootNotes() {
    for (int i = 0; i < bootPending.size(); i++) {
      String name = bootPending.get(i);
      MotorGuard.Motor m = guard.motor(name);
      if (m != null && m.channel instanceof SparkChannel sc) {
        if (sc.bootPending()) {
          continue;
        }
        if (!sc.bootReport().isEmpty()) {
          guard.note(String.format("%s (CAN %d) reported since it powered on: %s.", name, m.canId(),
              sc.bootReport()));
        }
      }
      bootPending.remove(i--);
    }
  }

  /** Decision 556: {@code name|settings} for each motor whose controller said what it is set to. */
  String[] bootSettings() {
    return guard.motors().stream().filter(m -> m.settings() != null && !m.settings().isEmpty())
        .map(m -> m.name + "|" + m.settings()).toArray(String[]::new);
  }

  /** The boot report as logged; null until it is made. */
  String[] bootReport() {
    return bootReport == null ? null : bootReport.clone();
  }

  /** For tests: a command log of their own (the robot's is hooked to the scheduler by {@link #install}). */
  void setCommandLog(CommandLog commands) {
    this.commands = commands;
  }

  /** For tests: the alerts the robot shows (the robot's own are made by {@link #install}). */
  void setDashboard(DashboardAlerts dashboard) {
    this.dashboard = dashboard;
  }

  /** Robot loop only (RadioStatus.record calls it): the radio's answer, logged and on NT. */
  private void recordRadio(RadioStatus.Result r) {
    if (radioConnected == null) {
      radioConnected = nt.getBooleanTopic(SlothTuneTopics.RADIO_CONNECTED).publish();
      radioStatus = nt.getStringTopic(SlothTuneTopics.RADIO_STATUS).publish();
    }
    radioConnected.set(r.connected());
    radioStatus.set(r.body());
    AkLogging.recordRadio(r.connected(), r.body());
  }

  /**
   * Decision 341: the battery as the PDH reads it (its input voltage and the robot's total current);
   * without a PDH, the roboRIO's voltage and the motors' own currents times their outputs.
   */
  private void guardBrownout(double now) {
    if (brownout.boundCount() != guard.motorCount()) {
      brownout.bind(guard, guard.motors(), m -> !drivetrainMotors.contains(m.name)
          ? BrownoutGuard.Role.MECHANISM
          : m.name.endsWith(" drive") ? BrownoutGuard.Role.DRIVE : BrownoutGuard.Role.STEER);
    }
    boolean pdh = Double.isFinite(pdhVolts) && Double.isFinite(pdhAmps);
    brownout.update(now, pdh ? pdhVolts : io.busVolts(), pdh ? pdhAmps : guard.supplyAmps());
    AkLogging.recordBrownout(brownout);
  }

  private void readPdhPower() {
    double[] p = pdhPowerSource.get();
    boolean ok = p != null && p.length >= 2 && Double.isFinite(p[0]) && p[0] > 1;
    pdhVolts = ok ? p[0] : Double.NaN;
    pdhAmps = ok ? p[1] : Double.NaN;
  }

  // ------------------------------------------------------------------ client and chassis tracking

  private void trackClient(double now) {
    double hb = heartbeat.get();
    if (Double.isFinite(hb) && Double.compare(hb, lastHeartbeatValue) != 0) {
      lastHeartbeatValue = hb;
      lastHeartbeatS = now;
    }
    ownerLaptop.update(now);
  }

  /** Decision 593: while a test runs, how long since the laptop that started it was heard; else any laptop. */
  private double heartbeatAgeS(double now) {
    return ownerLaptop.known() ? ownerLaptop.ageS(now) : now - lastHeartbeatS;
  }

  private void trackChassis(double now) {
    double heading = io.headingDeg();
    if (Double.isFinite(lastHeadingDeg) && now > lastHeadingS) {
      double d = heading - lastHeadingDeg;
      d = ((d + 540) % 360) - 180;
      yawRateDps = d / (now - lastHeadingS);
    }
    lastHeadingDeg = heading;
    lastHeadingS = now;

    Optional<double[]> a = io.accelMps2();
    if (a.isPresent()) {
      double ax = a.get()[0];
      double ay = a.get()[1];
      if (state != State.RUNNING && state != State.WAITING) {
        // At rest, or driven by the team's code: the slow average is gravity's part (decision 226).
        if (Double.isNaN(accelRestX)) {
          accelRestX = ax;
          accelRestY = ay;
        } else {
          accelRestX += ACCEL_REST_ALPHA * (ax - accelRestX);
          accelRestY += ACCEL_REST_ALPHA * (ay - accelRestY);
        }
      }
      double dt = Double.isNaN(lastAccelS) ? 0 : Math.max(0, Math.min(0.1, now - lastAccelS));
      lastAccelS = now;
      if (state == State.RUNNING && !Double.isNaN(accelRestX)) {
        chassisVx += ((ax - accelRestX) - chassisVx / CHASSIS_SPEED_LEAK_S) * dt;
        chassisVy += ((ay - accelRestY) - chassisVy / CHASSIS_SPEED_LEAK_S) * dt;
      } else {
        chassisVx = 0;
        chassisVy = 0;
      }
      accelVec[accelSamples % ACCEL_MOVE_SAMPLES][0] = ax;
      accelVec[accelSamples % ACCEL_MOVE_SAMPLES][1] = ay;
      accelWindow[accelSamples % accelWindow.length] = Math.hypot(ax, ay);
      accelSamples++;
    }
  }

  private boolean isDeadmanHeld(double now) {
    return laptopHolds(now) || signals.controllerDeadman();
  }

  /** Hold to run on a laptop that is there: while a test runs, the one that started it (decision 593). */
  private boolean laptopHolds(double now) {
    double timeoutS = config.limits.heartbeatTimeoutS;
    return ownerLaptop.known() ? ownerLaptop.held(now, timeoutS, guiDeadman::get)
        : guiDeadman.get() && now - lastHeartbeatS < timeoutS;
  }

  private SafetySupervisor.Inputs gatherInputs(double now) {
    SafetySupervisor.Inputs in = new SafetySupervisor.Inputs();
    in.env = environment();
    in.enabled = signals.enabled();
    in.fmsAttached = signals.fmsAttached();
    in.autonomous = signals.autonomous();
    in.nowS = now;
    in.heartbeatAgeS = heartbeatAgeS(now);
    in.guiDeadman = laptopHolds(now);
    in.controllerDeadman = signals.controllerDeadman();
    in.driverStickMax = signals.driverStickMax();
    if (startPose != null) {
      double[] p = io.pose();
      in.displacementM = Math.hypot(p[0] - startPose[0], p[1] - startPose[1]);
    }
    double limit = Math.max(1, io.driveCurrentLimitA());
    int modules = io.moduleCount();
    in.driveAmps = new double[modules];
    in.wheelSpeedsMps = new double[modules];
    in.moduleNames = new String[modules];
    for (int m = 0; m < modules; m++) {
      double v = Math.abs(io.driveMps(m));
      in.maxWheelSpeedMps = Math.max(in.maxWheelSpeedMps, v);
      in.driveAmps[m] = io.driveAmps(m);
      in.wheelSpeedsMps[m] = v;
      in.moduleNames[m] = io.moduleName(m);
      double frac = in.driveAmps[m] / limit;
      if (frac > in.maxDriveCurrentFraction) {
        in.maxDriveCurrentFraction = frac;
        in.speedAtMaxCurrentMps = v;
      }
    }
    in.yawRateDps = yawRateDps;
    if (accelSamples > 0) {
      in.horizontalAccelMps2 = accelWindow[(accelSamples - 1) % accelWindow.length];
      int n = Math.min(accelSamples, accelWindow.length);
      double sum = 0;
      for (int k = 0; k < n; k++) {
        sum += accelWindow[k];
      }
      in.horizontalAccelSmoothedMps2 = sum / n;
      // Decision 226: the blocks check's reading, vibration and gravity taken out.
      int m = Math.min(accelSamples, ACCEL_MOVE_SAMPLES);
      double sx = 0;
      double sy = 0;
      for (int k = 0; k < m; k++) {
        sx += accelVec[k][0];
        sy += accelVec[k][1];
      }
      double restX = Double.isNaN(accelRestX) ? 0 : accelRestX;
      double restY = Double.isNaN(accelRestY) ? 0 : accelRestY;
      in.chassisAccelMps2 = Math.hypot(sx / m - restX, sy / m - restY);
      in.restAccelMps2 = Math.hypot(restX, restY);
      in.chassisSpeedMps = Double.isNaN(accelRestX) ? Double.NaN : Math.hypot(chassisVx, chassisVy);
    }
    in.busVolts = io.busVolts();
    DrivetrainIO.GyroStatus gyro = io.gyroStatus();
    in.gyroConnected = gyro.connected();
    in.gyroCalibrating = gyro.calibrating();
    in.silentMotors = guard.silent(heardMotors);
    in.restartedMotors = proc == null ? List.of() : guard.restarted(heardMotors, requestedAtS);
    MotorGuard.Motor worst = guard.worst(drivetrainMotors);
    if (worst != null && worst.stage().compareTo(MotorGuard.Stage.DERATE) >= 0) {
      in.hotMotor = String.format("The %s motor is at %s (%s).", worst.name, worst.stage(),
          worst.cause());
    }
    return in;
  }

  // ------------------------------------------------------------------ commands

  private void handleAbort() {
    long seq = abortSeq.get();
    if (seq != lastAbortSeq) {
      lastAbortSeq = seq;
      if (proc != null) {
        finish(State.ABORTED, "Aborted from the laptop.");
      }
    }
  }

  private void ack(long seq, boolean accepted, String why) {
    ackAccepted.set(accepted);
    ackMessage.set(why);
    ackSeq.set(seq);
  }

  private void handleCommand(double now) {
    long seq = cmdSeq.get();
    if (seq == lastCmdSeq) {
      return;
    }
    lastCmdSeq = seq;
    OwnerLaptop.Sender sender = ownerLaptop.sender(cmdLaptop.get(), seq);
    if (cmdBootId.get() != bootId) {
      ack(seq, false, "Ignored: this command was sent to an earlier run of the robot program.");
      return;
    }
    String test = cmdTest.get().trim().toLowerCase(Locale.ROOT);
    if (test.equals("stop")) {
      if (proc != null) {
        proc.requestStop();
      }
      ack(seq, true, "Stop requested.");
      return;
    }
    if (test.equals("abort")) {
      if (proc != null) {
        finish(State.ABORTED, "Aborted from the laptop.");
      }
      ack(seq, true, "Aborted.");
      return;
    }
    if (proc != null) {
      ack(seq, false, "Busy: '" + proc.name() + "' is still " + state.name().toLowerCase(Locale.ROOT)
          + ". Stop or abort it first.");
      return;
    }
    if (sender.mixed()) {
      ack(seq, false, "Two laptops sent the robot a command at the same moment, so neither is certain. Run it again.");
      return;
    }
    if (test.startsWith("gyro_")) {
      DrivetrainIO.ApplyResult r = gyroCommand(test, TestArgs.of(cmdArgKeys.get(), cmdArgValues.get()), now);
      ack(seq, r.ok(), r.message());
      return;
    }
    Supplier<Procedure> factory = procedures.get(test);
    if (factory == null) {
      ack(seq, false, "Unknown test '" + test + "'. Known: " + String.join(", ", procedures.keySet()));
      return;
    }
    int[] modules = parseModules(cmdModule.get());
    if (modules == null) {
      ack(seq, false, "Unknown module '" + cmdModule.get() + "'. Use ALL, FL, FR, BL, BR or a"
          + " module name.");
      return;
    }

    TestEnvironment env = environment();
    Procedure p = factory.get();
    if (!p.allowedIn(env)) {
      ack(seq, false, "'" + test + "' cannot run with the robot declared " + env + "."
          + (env == TestEnvironment.BLOCKS ? " It needs the robot on the floor." : "")
          + (env == TestEnvironment.UNSET ? " Say where the robot is first." : ""));
      return;
    }
    // Review 12-02: a NaN passes through Math.max/min, and a NaN cap or space turns the overspeed and space
    // checks off (every comparison with NaN is false). Not a number: the default cap, and no space.
    TestArgs args = TestArgs.of(cmdArgKeys.get(), cmdArgValues.get());
    double rawCap = speedCap.get();
    double cap = Math.max(0.1, Math.min(config.maxSpeedCapMps,
        Double.isFinite(rawCap) ? rawCap : config.defaultSpeedCapMps));
    if (env == TestEnvironment.BLOCKS && config.blocksSpeedCapMps > 0) {
      // Decision 237: on blocks the wheels spin free, so up to the blocks cap and the robot's top speed.
      double top = io.maxModuleSpeedMps();
      cap = Math.max(0.1, Math.min(config.blocksSpeedCapMps, Double.isFinite(top) && top > 0 ? top : config.blocksSpeedCapMps));
    } else {
      // Decisions 266-267: flat out (level 2) where the chassis moves runs up to the robot's top speed,
      // the configured maxSpeedCapMps still the ceiling; the overspeed stop follows this run's cap.
      cap = DriveLevel.cap(test, args, env, cap, config.maxSpeedCapMps, io.maxModuleSpeedMps());
    }
    Sampler sampler = Sampler.create(16);
    double rawFwd = spaceForward.get();
    double rawSide = spaceSide.get();
    double fwd = Double.isFinite(rawFwd) ? Math.max(0, rawFwd) : 0;
    double side = Double.isFinite(rawSide) ? Math.max(0, rawSide) : 0;
    if (env == TestEnvironment.SIM) {
      fwd = Math.max(fwd, SIM_SPACE_M);
      side = Math.max(side, SIM_SPACE_M);
    }
    TestContext c = new TestContext(io, args, env, modules, cap, fwd, side, visionInUseNow(),
        sampler, signals.enabled(),
        signals::enabled, this::visionPoseArray);
    c.drivePolicyA = drivePolicyA();
    c.driveLimitA = driveLimitA();
    c.pdhCurrents = pdhSource;
    c.signals = signals;
    c.motors = guard.motors();
    c.sensors = List.copyOf(sensors);
    c.designedSensors = designedSensors;
    c.sensorPorts = sensorPorts;
    c.systems = List.copyOf(systems);
    c.currentSensors = List.copyOf(currentSensors);
    c.holds = List.copyOf(holds);
    String why = p.validate(c);
    if (why != null) {
      ack(seq, false, why);
      return;
    }
    if (p.spinsWheels() && restarts != null && restarts.sending()) {
      ack(seq, false, "A motor controller restarted a moment ago, and its gains are being sent to it again. Try again in"
          + " a few seconds.");
      return;
    }
    // Decision 612: a mechanism measured without one of its motors gives numbers for a different one.
    List<String> mechanism = p.mechanismMotors(c);
    List<String> gone = guard.silent(mechanism);
    if (!gone.isEmpty()) {
      ack(seq, false, "The " + String.join(" and ", gone) + (gone.size() == 1 ? " controller isn't" : " controllers aren't")
          + " answering on the CAN bus, and this test measures what " + (gone.size() == 1 ? "it moves" : "they move")
          + ". Look at the status light, then the CAN and power connectors.");
      return;
    }
    // A test that commands volts, not speed, says how fast its volts can spin the wheels, so the
    // overspeed stop sits above that rather than at the speed cap it never asked for.
    SafetySupervisor.TestProfile prof = new SafetySupervisor.TestProfile(
        p.spinsWheels(), p.movesChassis(c), Math.max(cap, p.expectedTopSpeedMps(c)),
        p.spaceBudgetM(c), p.pushesWall(), p.onlySteers());
    why = supervisor.refuseStart(gatherInputs(now), prof, p.needsEnabled());
    if (why != null) {
      ack(seq, false, why);
      return;
    }

    int capacity = (int) Math.min(40000, p.sampleRateHz(c) * (p.timeoutS(c) + 2) + 16);
    ctx = new TestContext(io, args, env, modules, cap, c.spaceForwardM, c.spaceSideM,
        c.visionInUse, Sampler.create(capacity), c.enabledAtStart, signals::enabled,
        this::visionPoseArray);
    ctx.drivePolicyA = c.drivePolicyA;
    ctx.driveLimitA = c.driveLimitA;
    ctx.pdhCurrents = pdhSource;
    ctx.signals = signals;
    ctx.motors = c.motors;
    ctx.sensors = c.sensors;
    ctx.designedSensors = c.designedSensors;
    ctx.sensorPorts = c.sensorPorts;
    ctx.systems = c.systems;
    ctx.currentSensors = c.currentSensors;
    ctx.holds = c.holds;
    proc = p;
    heardMotors = drivetrainMotors;
    if (!mechanism.isEmpty()) {
      heardMotors = new ArrayList<>(drivetrainMotors);
      heardMotors.addAll(mechanism);
    }
    profile = prof;
    activeSeq = seq;
    ownerLaptop.follow(sender.id(), now);
    lastTest = test;
    resetLift();
    state = State.WAITING;
    message = "Accepted, waiting to start.";
    progress = 0;
    requestedAtS = now;
    ack(seq, true, "Accepted.");
  }

  /** {@code ALL}, empty, a comma list of module names or FL/FR/BL/BR. Null if anything is unknown. */
  int[] parseModules(String text) {
    int n = io.moduleCount();
    if (text == null || text.isBlank() || text.trim().equalsIgnoreCase("ALL")) {
      int[] all = new int[n];
      for (int m = 0; m < n; m++) {
        all[m] = m;
      }
      return all;
    }
    List<Integer> picked = new ArrayList<>();
    for (String part : text.split(",", -1)) {
      if (part.isBlank()) {
        continue;
      }
      int m = moduleIndex(part.trim());
      if (m < 0) {
        return null;
      }
      if (!picked.contains(m)) {
        picked.add(m);
      }
    }
    return picked.stream().mapToInt(Integer::intValue).toArray();
  }

  private int moduleIndex(String key) {
    String k = key.toLowerCase(Locale.ROOT);
    for (int m = 0; m < io.moduleCount(); m++) {
      String name = io.moduleName(m).toLowerCase(Locale.ROOT);
      if (name.equals(k) || abbreviation(name).equals(k)) {
        return m;
      }
    }
    return -1;
  }

  /** {@code frontleft} becomes {@code fl}, {@code back_right} becomes {@code br}. */
  static String abbreviation(String name) {
    String n = name.toLowerCase(Locale.ROOT);
    String fb = n.contains("front") ? "f" : n.contains("back") || n.contains("rear") ? "b" : "";
    String lr = n.contains("left") ? "l" : n.contains("right") ? "r" : "";
    return fb + lr;
  }

  // ------------------------------------------------------------------ the run

  private void runActive(double now) {
    if (proc == null) {
      return;
    }
    boolean guarded = proc.needsEnabled() || proc.spinsWheels();
    // The environment is fixed when the test is accepted. Changing it mid-test (to "unset" when
    // something looks wrong, say) would otherwise switch off the field checks while it still drives.
    TestEnvironment declared = environment();
    if (declared != ctx.env) {
      finish(State.ABORTED, "The environment changed from " + ctx.env + " to " + declared
          + " during the test. Set it before a test, never during one.");
      return;
    }
    SafetySupervisor.Inputs in = gatherInputs(now);

    if (state == State.WAITING) {
      if (guarded) {
        SafetySupervisor.Verdict v = supervisor.check(in, profile, false);
        if (v.action() == SafetySupervisor.Action.ABORT) {
          finish(State.ABORTED, v.reason());
          return;
        }
        if (v.action() == SafetySupervisor.Action.WAIT) {
          if (!Double.isNaN(liftStartS) && !liftPassed) {
            // Mid-pulse, a wait (the deadman let go) is a stop: the motors are running.
            finish(State.ABORTED, "Stopped during the lift check: " + v.reason());
            return;
          }
          message = v.reason();
          if (now - requestedAtS > MAX_WAIT_S) {
            finish(State.ABORTED, "Gave up after a minute waiting: " + v.reason());
          }
          return;
        }
      } else if (in.fmsAttached) {
        finish(State.ABORTED, "FMS attached.");
        return;
      }
      if (guarded && needsLift()) {
        liftCheck(now);
        if (state != State.WAITING || !liftPassed) {
          return;
        }
      }
      begin(now);
      return;
    }

    double t = now - startedAtS;
    if (guarded) {
      SafetySupervisor.Verdict v = supervisor.check(in, profile, true);
      if (v.action() != SafetySupervisor.Action.CONTINUE) {
        finish(State.ABORTED, v.reason());
        return;
      }
    } else if (in.fmsAttached) {
      // A capture or joystick check started in the pit must not run on into a match.
      finish(State.ABORTED, "FMS attached: a match is starting.");
      return;
    }
    if (t > timeoutS) {
      finish(State.ABORTED, String.format("Ran past its %.0f s time limit.", timeoutS));
      return;
    }
    String stop = proc.abortReason(ctx);
    if (stop != null) {
      finish(State.ABORTED, stop);
      return;
    }
    if (proc.spinsWheels() && !proc.pausesRobotCode() && !ownership.isHeld()) {
      finish(State.ABORTED, "Another command took the drivetrain during the test, so nothing it"
          + " measured from there is the test's. Keep drive buttons alone while a test runs.");
      return;
    }
    boolean done = proc.execute(ctx, t);
    progress = proc.progress(ctx, t);
    String live = proc.liveMessage(ctx, t);
    if (live != null) {
      message = live;
    }
    if (manualSampling || proc.samplesEachLoop()) {
      ctx.sampler.sampleNow();
    }
    if (done) {
      finish(State.DONE, "Finished.");
    }
  }

  // ------------------------------------------------------------------ the lift check
  private double liftStartS = Double.NaN;
  private double liftLastS;
  private double[] liftAmpS;
  private double[] liftPeakMps;
  private boolean liftJudged;
  private boolean liftPassed;

  private void resetLift() {
    liftStartS = Double.NaN;
    liftJudged = false;
    liftPassed = false;
  }

  private boolean needsLift() {
    return ctx.env == TestEnvironment.BLOCKS && proc.drivesWheels() && !liftPassed;
  }

  /**
   * Before a blocks test that drives the wheels: a short pulse on every drive motor. A wheel in the
   * air gains speed fast for little current; one carrying the robot needs many times the current for
   * less speed. Two or more wheels like that and the robot is on the floor, whatever it was told:
   * the test stops before it starts. Decided by physics, not by the test's own gains. A wheel that
   * draws too little current can't be judged, and fewer than three judged is no pass either: it
   * stops, so a person checks the blocks.
   */
  private void liftCheck(double now) {
    SafetySupervisor.Limits lim = supervisor.limits();
    int n = io.moduleCount();
    if (Double.isNaN(liftStartS)) {
      ownership.acquire();
      liftStartS = now;
      liftLastS = now;
      liftAmpS = new double[n];
      liftPeakMps = new double[n];
      for (int m = 0; m < n; m++) {
        io.setDriveVolts(m, lim.liftVolts);
      }
      message = "Checking the wheels are off the floor: a short pulse.";
      return;
    }
    double dt = now - liftLastS;
    liftLastS = now;
    double el = now - liftStartS;
    for (int m = 0; m < n; m++) {
      if (el <= lim.liftPulseS + 1e-6) {
        liftAmpS[m] += Math.abs(io.driveAmps(m)) * dt;
      }
      // The speed reading lags a status frame: watch one loop past the pulse.
      if (el <= lim.liftPulseS + 0.025) {
        liftPeakMps[m] = Math.max(liftPeakMps[m], Math.abs(io.driveMps(m)));
      }
    }
    if (el < lim.liftPulseS) {
      return;
    }
    for (int m = 0; m < n; m++) {
      io.setDriveVolts(m, 0);
    }
    if (!liftJudged && el >= lim.liftPulseS + 0.02) {
      liftJudged = true;
      double[] ratio = new double[n];
      int carrying = 0;
      int judged = 0;
      for (int m = 0; m < n; m++) {
        if (liftAmpS[m] < 0.05) {
          ratio[m] = Double.NaN; // no current read: can't judge this wheel
          continue;
        }
        judged++;
        ratio[m] = liftPeakMps[m] / liftAmpS[m];
        if (ratio[m] < lim.liftMinMpsPerAmpS) {
          carrying++;
        }
      }
      double[] sorted = java.util.Arrays.stream(ratio).filter(Double::isFinite).sorted().toArray();
      double median = sorted.length == 0 ? Double.NaN : sorted[sorted.length / 2];
      ctx.meta("lift_mps_per_amp_s", median);
      if (carrying >= Math.max(2, (judged + 1) / 2)) {
        finish(State.ABORTED, String.format("NOT on blocks: a short pulse sped the wheels up only %.2f ft/s per"
                + " amp-second (wheels in the air reach over %.1f), so they are carrying weight: the robot is on"
                + " the floor, or the wheels touch the blocks. Put it on blocks, or set On the floor.",
            Units.metersToFeet(median), Units.metersToFeet(lim.liftMinMpsPerAmpS)));
        return;
      }
      if (judged < 3) {
        List<String> quiet = new ArrayList<>();
        for (int m = 0; m < n; m++) {
          if (Double.isNaN(ratio[m])) {
            quiet.add(io.moduleName(m));
          }
        }
        finish(State.ABORTED, String.format("Couldn't tell the wheels are off the ground: only %d of %d wheels drew"
                + " enough current in the short pulse to judge (%s drew under 0.05 amp-seconds, too little to tell a"
                + " wheel in the air from one carrying weight). Check the robot is on blocks with every wheel clear,"
                + " and that those drive motors run and report their current.",
            judged, n, String.join(", ", quiet)));
        return;
      }
      ctx.note(String.format("Lift check: wheels free (%.2f ft/s per amp-second).", Units.metersToFeet(median)));
    }
    if (el >= lim.liftPulseS + lim.liftSettleS) {
      liftPassed = true;
    }
  }

  private void begin(double now) {
    supervisor.reset();
    startPose = io.pose();
    if (proc.pausesRobotCode()) {
      // The drivetrain stopped first: with the scheduler paused nothing else will command it.
      io.stop();
      ownership.pauseRobotCode();
      robotCodePaused = true;
    } else if (proc.spinsWheels()) {
      ownership.acquire();
    }
    try {
      proc.start(ctx);
    } catch (RuntimeException e) {
      state = State.RUNNING; // so finish() publishes what little there is
      finish(State.ABORTED, "The test could not start: " + e);
      return;
    }
    if (proc.spinsWheels() && ctx.env != TestEnvironment.SIM && Double.isFinite(pdhVolts)) {
      // The battery as the PDH sees it: with the motors' current, the laptop measures how far
      // this battery sags per amp, which is what decides brownouts and top speed.
      ctx.sampler.channel("pdh_v", () -> pdhVolts).channel("ibatt", () -> pdhAmps);
    }
    double comp = io.compensationVolts();
    if (Double.isFinite(comp) && comp > 0) {
      ctx.meta("comp_volts", comp);
    }
    double rate = proc.sampleRateHz(ctx);
    ctx.meta("sample_rate_hz", rate);
    // The run file keeps the environment as its number in TestEnvironment's order (the laptop reads
    // its name from the request): reorder that enum and old runs read the wrong one.
    @SuppressWarnings("EnumOrdinal")
    int envCode = ctx.env.ordinal();
    ctx.meta("env_code", envCode);
    ctx.meta("speed_cap", ctx.speedCapMps);
    ctx.meta("space_forward_m", ctx.spaceForwardM);
    ctx.meta("space_side_m", ctx.spaceSideM);
    ctx.meta("vision_in_use", ctx.visionInUse ? 1 : 0);
    ctx.meta("boot_id", (double) bootId);
    // Self-describing results: the laptop checks real against configured ratios from these.
    ctx.meta("drive_gear_ratio", io.driveGearRatio());
    ctx.meta("steer_gear_ratio", io.steerGearRatio());
    ctx.meta("steer_feedback_absolute", "absolute".equals(io.steerFeedback()) ? 1 : 0);
    ctx.note("Environment: " + ctx.env + (ctx.visionInUse ? ", AprilTags in use" : ", no AprilTags"));
    ctx.note("Battery: " + (battery.current().isEmpty() ? "not picked" : battery.current()));
    ctx.sampler.start(clock);
    // The live view: what a mechanism's tests record that a person wants to watch (its target, where
    // it is, the volts asked), the newest 0.6 s of it each loop. NetworkTables sends about every
    // 100 ms, so each send overlaps the last and the laptop misses no row.
    List<String> recorded = ctx.sampler.names();
    liveNames = new ArrayList<>(List.of("t"));
    for (String n : LIVE_CHANNELS) {
      if (recorded.contains(n)) {
        liveNames.add(n);
      }
    }
    liveRowCount = (int) Math.min(64, Math.ceil(0.6 * rate) + 1);
    statusLiveNames.set(liveNames.toArray(new String[0]));
    statusLiveRows.set(new double[0]);
    if (!manualSampling && !proc.samplesEachLoop()) {
      notifier = new Notifier(ctx.sampler::sampleNow);
      notifier.setName("SlothTune sampler");
      notifier.startPeriodic(1.0 / rate);
    }
    timeoutS = proc.timeoutS(ctx);
    startedAtS = now;
    state = State.RUNNING;
    message = "Running.";
  }

  /**
   * Puts every swerve SPARK's status frames back to YAGSL's periods after a wheel test sped them up.
   * Left fast, they keep the CAN bus about 60% busier until the robot restarts, so a refusal is
   * tried once more and then reported.
   */
  private void restoreStatusFrames() {
    DrivetrainIO.ApplyResult r;
    try {
      r = io.applyFastTelemetry(false);
      if (!r.ok()) {
        r = io.applyFastTelemetry(false);
      }
    } catch (RuntimeException e) {
      r = DrivetrainIO.ApplyResult.failed(e.toString());
    }
    if (!r.ok()) {
      String why = "Couldn't put the status frames back to normal (" + r.message() + "): the CAN bus"
          + " stays busier until the robot restarts.";
      ctx.note(why);
      DriverStation.reportWarning("[slothtune] " + why, false);
    }
  }

  private void finish(State outcome, String reason) {
    boolean started = state == State.RUNNING;
    try {
      if (started) {
        proc.end(ctx, outcome != State.DONE);
      }
    } catch (RuntimeException e) {
      // A mechanism's own end() zeroes its motors if the team's stop throws, and notes it; here the drivetrain.
      ctx.note("Cleanup raised " + e + (proc.spinsWheels() ? "; the drivetrain was stopped anyway." : "."));
      DriverStation.reportError("[slothtune] " + proc.name() + "'s cleanup raised " + e, e.getStackTrace());
    }
    if (proc.spinsWheels()) {
      try {
        io.stop();
      } catch (RuntimeException e) {
        DriverStation.reportError("[slothtune] could not stop motors: " + e, false);
      }
      restoreStatusFrames();
    }
    if (notifier != null) {
      notifier.stop();
      notifier.close();
      notifier = null;
    }
    ctx.sampler.stop();
    ownership.release();
    if (robotCodePaused) {
      ownership.resumeRobotCode();
      robotCodePaused = false;
    }
    if (outcome == State.ABORTED) {
      ctx.note("Stopped early: " + reason);
    }
    if (started) {
      try {
        publishResult(outcome);
      } catch (RuntimeException e) {
        // Review 12-02: a throw here once left the test half-finished, and periodic()'s catch then called
        // finish() again, which threw out of robotPeriodic and ended the robot program.
        DriverStation.reportError("[slothtune] could not publish the result: " + e, e.getStackTrace());
      }
    }
    state = outcome;
    message = reason;
    progress = outcome == State.DONE ? 1 : progress;
    startPose = null;
    proc = null;
    ownerLaptop.close();
  }

  private void publishResult(State outcome) {
    Map<String, double[]> data = ctx.sampler.snapshot();
    if (ctx.sampler.overflowed()) {
      ctx.note("Sample buffer filled; the end of the run was not recorded.");
    }
    for (Map.Entry<String, double[]> e : data.entrySet()) {
      resultData
          .computeIfAbsent(e.getKey(),
              k -> nt.getDoubleArrayTopic(SlothTuneTopics.RESULT_DATA + k).publish())
          .set(e.getValue());
    }
    String[] keys = ctx.meta().keySet().toArray(new String[0]);
    double[] values = new double[keys.length];
    for (int i = 0; i < keys.length; i++) {
      values[i] = ctx.meta().get(keys[i]);
    }
    resultMetaKeys.set(keys);
    resultMetaValues.set(values);
    resultNotes.set(ctx.notes().toArray(new String[0]));
    resultTest.set(lastTest);
    resultOutcome.set(outcome.name());
    resultChannels.set(data.keySet().toArray(new String[0]));
    resultSeq.set(activeSeq); // last: the laptop reads everything else once this changes
    nt.flush();
  }

  // ------------------------------------------------------------------ telemetry

  /**
   * The gyro's numbers for the Live tab. The turn rate is the heading's change over each loop
   * (wrapped across 180), smoothed over about 0.1 s, so it reads the same from any gyro and in the
   * simulator.
   */
  private void publishGyroNumbers(double now) {
    double h = io.headingDeg();
    if (Double.isFinite(h) && Double.isFinite(gyroLastDeg) && now > gyroLastS) {
      double d = ((h - gyroLastDeg + 540) % 360) - 180;
      double rate = d / (now - gyroLastS);
      turnRateDegS = Double.isFinite(turnRateDegS) ? turnRateDegS + 0.3 * (rate - turnRateDegS) : rate;
    } else if (!Double.isFinite(h)) {
      turnRateDegS = Double.NaN;  // no heading, no rate: never the last one, frozen
    }
    gyroLastDeg = h;
    gyroLastS = now;
    double[] tilt = io.gyroTiltDeg();
    liveGyroNumbers.set(new double[] {h, turnRateDegS, tilt.length > 0 ? tilt[0] : Double.NaN,
        tilt.length > 1 ? tilt[1] : Double.NaN});
  }

  /** What a running test's live view shows, when the test records it. */
  static final List<String> LIVE_CHANNELS = List.of("pos", "vel", "sp", "goal", "cmd", "stage", "volts0");

  private void publishLive() {
    if (state == State.RUNNING && ctx != null && liveNames.size() > 1) {
      statusLiveRows.set(ctx.sampler.tail(liveNames, liveRowCount));
    }
  }

  private void publishStatus(boolean deadmanHeld) {
    envActive.set(environment().name());
    visionAvailable.set(vision != null || visionSource != null);
    visionInUse.set(visionInUseNow());
    statusSeq.set(activeSeq);
    statusTest.set(lastTest);
    statusState.set(state.name());
    statusMessage.set(message);
    statusProgress.set(progress);
    statusDeadman.set(deadmanHeld);
    statusDeadmanController.set(signals.deadmanControllerConnected());
  }

  private boolean visionInUseNow() {
    return (vision != null || visionSource != null) && envTags.get();
  }

  private double[] visionPoseArray() {
    if (!visionInUseNow()) {
      return null;
    }
    if (visionSource != null) {
      boolean fresh = clock.getAsDouble() - lastVisionTimeS < visionGate.limits().maxAgeS;
      return fresh ? lastVisionPose : null;
    }
    return vision.get()
        .map(p -> new double[] {p.getX(), p.getY(), p.getRotation().getDegrees()})
        .orElse(null);
  }

  private DoubleArrayPublisher liveArray(String topic) {
    return live.computeIfAbsent(topic, k -> nt.getDoubleArrayTopic(k).publish());
  }

  /**
   * Decision 318 (Stuart 12-14; Sloth Tune's own loop took 22-31 ms of every 20): what changes slowly
   * (temperatures, fault words, the Through Bore notes, the gyro's status) is read ten times a second
   * and kept between; angles, speeds, volts and amps every loop. The module watch still judges every
   * loop; what it publishes goes out at 10 Hz.
   */
  private static final double LIVE_SLOW_S = 0.1;
  private double liveSlowDueS = Double.NaN;
  private double[] liveDriveTempC = new double[0];
  private double[] liveSteerTempC = new double[0];
  private String[] liveFaultWords = new String[0];
  private String[] liveAbsNotes = new String[0];
  private DrivetrainIO.GyroStatus liveGyroStatus;
  /** This loop's module readings, for AdvantageKit (decision 318: read once, used twice). */
  private double[] akSteer;
  private double[] akDriveV;
  private double[] akSteerSp;
  private double[] akDriveSp;

  private void publishLive(double now) {
    int n = io.moduleCount();
    // Each steering Through Bore's version and setting: written only while disabled (ThroughBore).
    io.checkSteerAbsEncoders(!signals.enabled(), now);
    boolean slow = !(now < liveSlowDueS) || liveDriveTempC.length != n || liveGyroStatus == null;
    if (slow) {
      liveSlowDueS = now + LIVE_SLOW_S;
      liveDriveTempC = new double[n];
      liveSteerTempC = new double[n];
      liveFaultWords = new String[n];
      liveAbsNotes = new String[n];
    }
    String[] absEncoder = liveAbsNotes;
    double[] steer = new double[n];
    double[] steerSp = new double[n];
    double[] steerMotor = new double[n];
    double[] steerRaw = new double[n];
    double[] driveV = new double[n];
    double[] driveSp = new double[n];
    double[] drivePos = new double[n];
    double[] driveVolts = new double[n];
    double[] steerVolts = new double[n];
    double[] driveAmps = new double[n];
    double[] steerAmps = new double[n];
    double[] driveTemp = liveDriveTempC;
    double[] steerTemp = liveSteerTempC;
    double[] absIssue = new double[n];
    String[] faults = liveFaultWords;
    for (int m = 0; m < n; m++) {
      steer[m] = io.steerDeg(m);
      steerSp[m] = io.steerSetpointDeg(m);
      steerMotor[m] = io.steerMotorDeg(m);
      steerRaw[m] = io.steerRawDeg(m);
      driveV[m] = io.driveMps(m);
      driveSp[m] = io.driveSetpointMps(m);
      drivePos[m] = io.drivePositionM(m);
      driveVolts[m] = io.driveVolts(m);
      steerVolts[m] = io.steerVolts(m);
      driveAmps[m] = io.driveAmps(m);
      steerAmps[m] = io.steerAmps(m);
      absIssue[m] = io.absoluteReadIssue(m) ? 1 : 0;
      if (slow) {
        driveTemp[m] = io.driveTempC(m);
        steerTemp[m] = io.steerTempC(m);
        faults[m] = io.faults(m);
        absEncoder[m] = io.steerAbsEncoder(m);
      }
    }
    akSteer = steer;
    akDriveV = driveV;
    akSteerSp = steerSp;
    akDriveSp = driveSp;
    liveArray(SlothTuneTopics.LIVE_STEER_DEG).set(steer);
    liveArray(SlothTuneTopics.LIVE_STEER_SETPOINT_DEG).set(steerSp);
    liveArray(SlothTuneTopics.LIVE_STEER_MOTOR_DEG).set(steerMotor);
    liveArray(SlothTuneTopics.LIVE_STEER_RAW_DEG).set(steerRaw);
    liveArray(SlothTuneTopics.LIVE_DRIVE_MPS).set(driveV);
    liveArray(SlothTuneTopics.LIVE_DRIVE_SETPOINT_MPS).set(driveSp);
    liveArray(SlothTuneTopics.LIVE_DRIVE_POSITION_M).set(drivePos);
    liveArray(SlothTuneTopics.LIVE_DRIVE_VOLTS).set(driveVolts);
    liveArray(SlothTuneTopics.LIVE_STEER_VOLTS).set(steerVolts);
    liveArray(SlothTuneTopics.LIVE_DRIVE_AMPS).set(driveAmps);
    liveArray(SlothTuneTopics.LIVE_STEER_AMPS).set(steerAmps);
    liveAbsIssue.set(absIssue);
    if (slow) {
      liveArray(SlothTuneTopics.LIVE_DRIVE_TEMP_C).set(driveTemp);
      liveArray(SlothTuneTopics.LIVE_STEER_TEMP_C).set(steerTemp);
      liveFaults.set(faults);
      liveAbsEncoder.set(absEncoder);
    }
    lap(5);
    if (watch == null) {
      String[] mods = new String[n];
      for (int m = 0; m < n; m++) {
        mods[m] = io.moduleName(m);
      }
      watch = new ModuleWatch(mods);
      watchBoard = new ModuleWatch.Board(nt);
    }
    if (slow) {
      liveGyroStatus = io.gyroStatus();
      liveGyro.set(new String[] {liveGyroStatus.type(), liveGyroStatus.connected() ? "connected" : "NOT CONNECTED",
          liveGyroStatus.calibrating() ? "calibrating" : "ready", liveGyroStatus.faults()});
    }
    DrivetrainIO.GyroStatus gyro = liveGyroStatus;
    if (guard.motorCount() != watch.motorCount()) {
      watch.bindMotors(guard.motors());
    }
    if (watchedSystems != systemsVersion) {
      watchedSystems = systemsVersion;
      bindWatchSystems();
    }
    ModuleWatch.Inputs in = watchIn;
    watchSystems(in);
    in.enabled = signals.enabled();
    // A tuning test makes big steering errors on purpose: it isn't a module going wrong.
    in.testing = state == State.RUNNING || state == State.WAITING;
    in.onField = environment() == TestEnvironment.FIELD || signals.fmsAttached();
    in.driveLimitA = io.driveCurrentLimitA();
    in.steer = steer;
    in.steerSp = steerSp;
    in.steerMotor = steerMotor;
    in.v = driveV;
    in.vSp = driveSp;
    in.pos = drivePos;
    in.driveAmps = driveAmps;
    in.driveTemp = driveTemp;
    in.steerTemp = steerTemp;
    in.absIssue = absIssue;
    in.faults = faults;
    in.headingDeg = io.headingDeg();
    in.busVolts = io.busVolts();
    in.gyroType = gyro.type();
    in.gyroConnected = gyro.connected();
    in.gyroCalibrating = gyro.calibrating();
    in.gyroFaults = gyro.faults();
    watch.update(now, in);
    if (slow) {
      watchBoard.publish(watch);
      if (dashboard != null) {
        dashboard.modules(watch);
      }
      AkLogging.recordWatch(watch.flags());
    }
    if (now - lastGyroDetails >= 0.5) {
      lastGyroDetails = now;
      liveGyroDetails.set(io.gyroDetails());
    }
    if (identifyUntil > 0 && now >= identifyUntil) {
      identifyUntil = 0;
      io.gyroIdentify(false);
    }
    livePose.set(io.pose());
    double[] vp = visionPoseArray();
    liveVisionPose.set(vp == null ? new double[0] : vp);
    liveAccel.set(io.accelMps2().orElse(new double[0]));
    liveHeading.set(io.headingDeg());
    publishGyroNumbers(now);
    liveBus.set(io.busVolts());
    liveTimestamp.set(now);
    liveFms.set(signals.fmsAttached());
    liveMode.set(
        signals.eStopped() ? "ESTOP"
            : !signals.enabled() ? "DISABLED"
            : signals.autonomous() ? "AUTO"
            : signals.testMode() ? "TEST"
            : "TELEOP");
  }

  private void handleSimEnable() {
    if (!simulation) {
      return;
    }
    // Act only on values a client actually wrote. Reading the current value instead would see the
    // default (false) as soon as the client that enabled the robot disconnected, and disable it.
    for (var v : simEnable.readQueue()) {
      boolean want = v.value;
      if (want != lastSimEnable) {
        lastSimEnable = want;
        DriverStationSim.setDsAttached(true);
        DriverStationSim.setAutonomous(false);
        DriverStationSim.setTest(false);
        DriverStationSim.setEnabled(want);
        DriverStationSim.notifyNewData();
      }
    }
  }

  // ------------------------------------------------------------------ for tests
  State state() {
    return state;
  }

  String message() {
    return message;
  }

  long bootId() {
    return bootId;
  }

  /** Where tests read the PDH's channel currents from, in place of AdvantageKit. */
  void setPdhSource(Supplier<double[]> source) {
    pdhSource = source;
  }

  /** The battery picked since boot, or "". */
  String batteryId() {
    return battery.current();
  }

  /** Where the PDH's {@code {volts, total amps}} are read from, in place of AdvantageKit. */
  void setPdhPowerSource(Supplier<double[]> source) {
    pdhPowerSource = source;
  }
}
