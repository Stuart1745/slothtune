package frc.lib.slothtune;

/**
 * Every NetworkTables name the robot shares with the laptop tools.
 *
 * <p>The Python side keeps the same names in {@code tools/slothtune/contract.py}, and
 * {@code tools/slothtune/tests/test_contract.py} reads this file and fails if the two disagree.
 * Change a name here and that test tells you where else it has to change.
 *
 * <p>Everything lives under one root so a dashboard filter of {@code /SlothTune} shows the whole
 * conversation, and nothing here collides with YAGSL's own {@code SmartDashboard/swerve} tables.
 */
public final class SlothTuneTopics {
  private SlothTuneTopics() {}

  /** Bump when a topic's meaning changes, so an old laptop tool refuses a newer robot. */
  public static final int PROTOCOL_VERSION = 1;

  public static final String ROOT = "/SlothTune";

  // ---------------------------------------------------------------- robot identity (robot -> laptop)
  public static final String PROTOCOL = ROOT + "/Protocol";
  /**
   * Random number chosen at every robot program start. Commands and gain changes must echo it.
   *
   * <p>NT4 servers keep a client's last values and a reconnecting client republishes them, so
   * without this a laptop reconnecting after a robot reboot would replay its last command — and
   * the robot would re-run a test nobody asked for.
   */
  public static final String BOOT_ID = ROOT + "/BootId";
  public static final String ROBOT_NAME = ROOT + "/RobotName";
  /** The roboRIO's image, e.g. {@code FRC_roboRIO2_2026_v2.0}; empty in the simulator. */
  public static final String ROBOT_IMAGE = ROOT + "/RobotImage";
  /** The WPILib the running code was built with, e.g. {@code 2026.2.1}. */
  public static final String ROBOT_WPILIB = ROOT + "/RobotWpilib";
  /** Lines describing what {@code slothtune.json} changed at startup, and any problems. */
  public static final String STARTUP_REPORT = ROOT + "/StartupReport";
  /** YAGSL module names in kinematics order, e.g. {@code frontleft}. */
  public static final String MODULE_NAMES = ROOT + "/ModuleNames";
  /** Module locations, meters, flattened {@code x0, y0, x1, y1, ...}. +x forward, +y left. */
  public static final String MODULE_LOCATIONS = ROOT + "/ModuleLocationsM";
  /** Free speed of a module from motor, gearing and wheel, m/s. What YAGSL desaturates to. */
  public static final String MAX_MODULE_SPEED = ROOT + "/MaxModuleSpeedMps";
  /** Where the steering PID gets its feedback: {@code motor} or {@code absolute}. */
  public static final String STEER_FEEDBACK = ROOT + "/SteerFeedback";

  // ---------------------------------------------------------------- environment (laptop -> robot)
  /** {@code UNSET}, {@code SIM}, {@code BLOCKS} or {@code FIELD}. See {@link TestEnvironment}. */
  public static final String ENV_MODE = ROOT + "/Env/Mode";
  /** Whether field AprilTags are present. Off on a practice field without tags. */
  public static final String ENV_APRILTAGS = ROOT + "/Env/AprilTags";
  /** Clear floor in front of the robot, meters. Motion tests are sized to fit inside it. */
  public static final String ENV_SPACE_FORWARD = ROOT + "/Env/SpaceForwardM";
  /** Clear floor to each side, meters. */
  public static final String ENV_SPACE_SIDE = ROOT + "/Env/SpaceSideM";
  /** Fastest any test may drive, m/s. */
  public static final String ENV_SPEED_CAP = ROOT + "/Env/SpeedCapMps";

  // ---------------------------------------------------------------- environment as the robot sees it
  public static final String ENV_ACTIVE = ROOT + "/Env/Active";
  /** True once robot code has registered a vision pose source. */
  public static final String ENV_VISION_AVAILABLE = ROOT + "/Env/VisionAvailable";
  /** True when tags are switched on AND a vision source exists, so ground truth is real. */
  public static final String ENV_VISION_IN_USE = ROOT + "/Env/VisionInUse";

  // ---------------------------------------------------------------- client presence
  /** Any increasing number, written by the laptop at 10 Hz or faster. Stale means the laptop is gone. */
  public static final String CLIENT_HEARTBEAT = ROOT + "/Client/Heartbeat";
  /** GUI hold-to-run. Only the GUI writes it, and only while a key is physically held. */
  public static final String CLIENT_DEADMAN = ROOT + "/Client/Deadman";
  /** Bump to abort whatever is running. */
  public static final String CLIENT_ABORT_SEQ = ROOT + "/Client/AbortSeq";
  /** Decision 593: then a laptop's id and {@code /Heartbeat} or {@code /Deadman}: that laptop's own pair. */
  public static final String CLIENT = ROOT + "/Client/";

  // ---------------------------------------------------------------- commands (laptop -> robot)
  /** Bump after writing the other Cmd topics; the robot acts once per new value. */
  public static final String CMD_SEQ = ROOT + "/Cmd/Seq";
  /** Must equal {@link #BOOT_ID} or the command is ignored. */
  public static final String CMD_BOOT_ID = ROOT + "/Cmd/BootId";
  public static final String CMD_TEST = ROOT + "/Cmd/Test";
  /** {@code ALL}, a YAGSL module name, or {@code FL}/{@code FR}/{@code BL}/{@code BR}. */
  public static final String CMD_MODULE = ROOT + "/Cmd/Module";
  public static final String CMD_ARG_KEYS = ROOT + "/Cmd/ArgKeys";
  public static final String CMD_ARG_VALUES = ROOT + "/Cmd/ArgValues";
  /** Decision 593: whose command it is, {@code id:seq}, written with the arguments. */
  public static final String CMD_LAPTOP = ROOT + "/Cmd/Laptop";

  // ---------------------------------------------------------------- acknowledgement (robot -> laptop)
  // The answer to the most recent command: accepted, or refused and why. Kept apart from Status
  // so a command refused while another test runs is not lost under that test's progress updates.
  public static final String ACK_SEQ = ROOT + "/Ack/Seq";
  public static final String ACK_ACCEPTED = ROOT + "/Ack/Accepted";
  public static final String ACK_MESSAGE = ROOT + "/Ack/Message";

  // ---------------------------------------------------------------- status (robot -> laptop)
  public static final String STATUS_SEQ = ROOT + "/Status/Seq";
  public static final String STATUS_TEST = ROOT + "/Status/Test";
  /** {@code IDLE}, {@code WAITING}, {@code RUNNING}, {@code DONE}, {@code ABORTED}, {@code REFUSED}. */
  public static final String STATUS_STATE = ROOT + "/Status/State";
  public static final String STATUS_MESSAGE = ROOT + "/Status/Message";
  public static final String STATUS_PROGRESS = ROOT + "/Status/Progress";
  public static final String STATUS_DEADMAN_HELD = ROOT + "/Status/DeadmanHeld";
  /**
   * Whether a controller is plugged in on the deadman's Driver Station port (the tester's, port 1).
   * With one controller plugged in it lands on port 0, where its right bumper is the robot code's own
   * button (Peashooter: the feeder), not the deadman.
   */
  public static final String STATUS_DEADMAN_CONTROLLER = ROOT + "/Status/DeadmanController";
  /** Decision 593: each Sloth Tune connected now, as {@code name address}. */
  public static final String STATUS_LAPTOPS = ROOT + "/Status/Laptops";
  /** A running test's live view: the channels in it (time first), and its newest rows, flattened. */
  public static final String STATUS_LIVE_NAMES = ROOT + "/Status/LiveNames";
  public static final String STATUS_LIVE_ROWS = ROOT + "/Status/LiveRows";

  // ---------------------------------------------------------------- results (robot -> laptop)
  public static final String RESULT_SEQ = ROOT + "/Result/Seq";
  public static final String RESULT_TEST = ROOT + "/Result/Test";
  /** {@code DONE} or {@code ABORTED}. An aborted run still publishes what it gathered. */
  public static final String RESULT_OUTCOME = ROOT + "/Result/Outcome";
  public static final String RESULT_CHANNELS = ROOT + "/Result/Channels";
  /** Prefix for one {@code double[]} per channel: {@code RESULT_DATA + channelName}. */
  public static final String RESULT_DATA = ROOT + "/Result/Data/";
  public static final String RESULT_META_KEYS = ROOT + "/Result/MetaKeys";
  public static final String RESULT_META_VALUES = ROOT + "/Result/MetaValues";
  /** Free-text notes, one per line, e.g. why a run was cut short. */
  public static final String RESULT_NOTES = ROOT + "/Result/Notes";

  // ---------------------------------------------------------------- live gains (both directions)
  /** Prefix for gain topics, e.g. {@code /SlothTune/Gains/Steer/kP}. See {@link LiveGains}. */
  public static final String GAINS = ROOT + "/Gains/";

  /**
   * Every live gain again, in the table AdvantageScope's tuning mode can edit (when
   * {@code advantageScopeTuning} is on), plus {@code Status}: what happened to the last edit.
   */
  public static final String TUNING = "/Tuning/SlothTune/";
  /** Bump after writing gain topics; the robot applies the whole set once per new value. */
  public static final String GAINS_APPLY_SEQ = ROOT + "/Gains/ApplySeq";
  /** Must equal {@link #BOOT_ID} or the gain change is ignored. */
  public static final String GAINS_BOOT_ID = ROOT + "/Gains/BootId";
  /** Why the laptop asked for this change, a short sentence; logged with the gains. */
  public static final String GAINS_REASON = ROOT + "/Gains/Reason";
  /** Robot's echo of every gain it is actually running, {@code GAINS_APPLIED + key}. */
  public static final String GAINS_APPLIED = ROOT + "/Gains/Applied/";
  public static final String GAINS_APPLIED_SEQ = ROOT + "/Gains/AppliedSeq";
  public static final String GAINS_APPLY_STATUS = ROOT + "/Gains/ApplyStatus";

  // ---------------------------------------------------------------- live telemetry (robot -> laptop)
  // Arrays are indexed by module, in MODULE_NAMES order. Published every robot loop.
  public static final String LIVE = ROOT + "/Live/";
  public static final String LIVE_STEER_DEG = LIVE + "SteerDeg";
  public static final String LIVE_STEER_SETPOINT_DEG = LIVE + "SteerSetpointDeg";
  /** Steering motor's own encoder, in module degrees. Should track SteerDeg within a degree or two. */
  public static final String LIVE_STEER_MOTOR_DEG = LIVE + "SteerMotorDeg";
  /** Absolute encoder before the YAGSL offset is subtracted. This is what offsets are taken from. */
  public static final String LIVE_STEER_RAW_DEG = LIVE + "SteerRawDeg";
  public static final String LIVE_DRIVE_MPS = LIVE + "DriveMps";
  public static final String LIVE_DRIVE_SETPOINT_MPS = LIVE + "DriveSetpointMps";
  public static final String LIVE_DRIVE_POSITION_M = LIVE + "DrivePositionM";
  public static final String LIVE_DRIVE_VOLTS = LIVE + "DriveVolts";
  public static final String LIVE_STEER_VOLTS = LIVE + "SteerVolts";
  public static final String LIVE_DRIVE_AMPS = LIVE + "DriveAmps";
  public static final String LIVE_STEER_AMPS = LIVE + "SteerAmps";
  public static final String LIVE_DRIVE_TEMP_C = LIVE + "DriveTempC";
  public static final String LIVE_STEER_TEMP_C = LIVE + "SteerTempC";
  public static final String LIVE_FAULTS = LIVE + "Faults";
  public static final String LIVE_ABS_READ_ISSUE = LIVE + "AbsoluteReadIssue";
  /** Each module's steering absolute encoder: its Through Bore version and setting (ThroughBore). */
  public static final String LIVE_ABS_ENCODER = LIVE + "AbsEncoder";
  /**
   * The gyro's yaw (DrivetrainIO.headingDeg): degrees, counter-clockwise positive. Odometry
   * integrates it; the pose's own heading, which a reset or vision moves, is the pose's third value.
   */
  public static final String LIVE_HEADING_DEG = LIVE + "HeadingDeg";
  /** Field-relative acceleration from the IMU, m/s^2, {@code x, y, z}. Empty if the IMU has none. */
  public static final String LIVE_ACCEL = LIVE + "AccelMps2";
  /** Gyro {@code {type, connected|NOT CONNECTED, calibrating|ready, faults}}. */
  public static final String LIVE_GYRO = LIVE + "Gyro";
  /**
   * The gyro's numbers, {@code {yaw deg, turn rate deg/s, roll deg, pitch deg}}: the yaw odometry
   * integrates (counter-clockwise positive), its rate from the yaw's own change, and the
   * gyro's raw roll and pitch (how far it is mounted off level, on a level floor). NaN where unknown.
   */
  public static final String LIVE_GYRO_NUMBERS = LIVE + "GyroNumbers";
  /** Game-piece current sensors: names, "motor|mode|system" each, and {amps, detected, hasPiece, threshold} each. */
  public static final String PIECE_NAMES = ROOT + "/Pieces/Names";
  public static final String PIECE_INFO = ROOT + "/Pieces/Info";
  public static final String PIECE_VALUES = ROOT + "/Pieces/Values";
  /** Holds: motor names, and {amps, duty, on, tuned} each. */
  public static final String HOLD_NAMES = ROOT + "/Holds/Names";
  public static final String HOLD_VALUES = ROOT + "/Holds/Values";
  /** More about the gyro, "name=value" lines: temperature, firmware, sticky faults (a Canandgyro's). */
  public static final String LIVE_GYRO_DETAILS = LIVE + "GyroDetails";
  /** Odometry pose, {@code x m, y m, heading deg}. */
  public static final String LIVE_POSE = LIVE + "Pose";
  /** Vision pose when one is in use, same layout as LIVE_POSE; empty otherwise. */
  public static final String LIVE_VISION_POSE = LIVE + "VisionPose";

  // ---------------------------------------------------------------- motor guard, robot -> laptop
  /** Every watched motor, swerve and mechanism alike; the arrays below follow this order. */
  public static final String MOTORS = ROOT + "/Motors/";
  public static final String MOTORS_NAMES = MOTORS + "Names";
  /** {@link MotorKind#label}, e.g. {@code "NEO 550"}. */
  public static final String MOTORS_KINDS = MOTORS + "Kinds";
  /** OK, WARN, DERATE or SHUTOFF. */
  public static final String MOTORS_STAGE = MOTORS + "Stage";
  /** Heat estimate, percent of what burns the windings out. */
  public static final String MOTORS_HEAT_PCT = MOTORS + "HeatPct";
  public static final String MOTORS_TEMP_C = MOTORS + "TempC";
  public static final String MOTORS_AMPS = MOTORS + "Amps";
  /** Current limit in force now, amps. */
  public static final String MOTORS_LIMIT_A = MOTORS + "LimitA";
  /** Current limit when cool, amps. */
  public static final String MOTORS_BASE_LIMIT_A = MOTORS + "BaseLimitA";
  public static final String MOTORS_STALL_S = MOTORS + "StallS";
  public static final String MOTORS_OVERRIDE_S = MOTORS + "OverrideS";
  /** Why each motor is at its stage; empty when OK. */
  public static final String MOTORS_CAUSE = MOTORS + "Cause";
  /** Failures the guard cannot fix: unplugged, open phase, faults. Empty when none. */
  public static final String MOTORS_FLAGS = MOTORS + "Flags";
  /** Faults latched earlier and no longer active ("faults since last cleared: ..."). Empty when none. */
  public static final String MOTORS_HISTORY = MOTORS + "History";
  /** Each motor's speed now, rpm. */
  public static final String MOTORS_RPM = MOTORS + "Rpm";
  /** Stage changes, newest last. */
  public static final String MOTORS_EVENTS = MOTORS + "Events";
  /** What registration found: limits over policy, unknown motor types. */
  public static final String MOTORS_REPORT = MOTORS + "Report";
  /** 1 while the controller is heard on the CAN bus, 0 when it is not. */
  public static final String MOTORS_PRESENT = MOTORS + "Present";
  /** Times each has dropped off the CAN bus since the robot code started. */
  public static final String MOTORS_DROPOUTS = MOTORS + "Dropouts";
  /** Times each has rebooted, which means it lost power. */
  public static final String MOTORS_RESETS = MOTORS + "Resets";
  /** Times each has warned of low supply voltage. */
  public static final String MOTORS_BROWNOUTS = MOTORS + "Brownouts";
  /** Supply voltage at each controller, volts. */
  public static final String MOTORS_BUS_VOLTS = MOTORS + "BusVolts";
  public static final String MOTORS_CAN_IDS = MOTORS + "CanIds";

  /** What each controller says it is ("SPARK MAX", "SPARK Flex"), empty if it can't say. */
  public static final String MOTORS_CONTROLLERS = MOTORS + "Controllers";

  /** What the code created each controller as. */
  public static final String MOTORS_CODE_CONTROLLERS = MOTORS + "CodeControllers";

  /** Each controller's firmware version. */
  public static final String MOTORS_FIRMWARE = MOTORS + "Firmware";

  /**
   * Each controller's settings as it reported them at startup, "name=value;name=value": idle,
   * inverted, stallA, freeA, secondaryA, rampS, openRampS, kP, kI, kD, iZone, allowedErr (the largest
   * allowed closed-loop error of its slots), kS, kV, kA, kG, kCos,
   * mmCruise, mmAccel, mmError (MAXMotion), sensor, follows. Empty when it can't say. {@code live}
   * lists the ones changed since, and {@code unsure} the ones it may not have answered for.
   */
  public static final String MOTORS_SETTINGS = MOTORS + "Settings";

  /**
   * Decisions 431, 437: each motor's faults and warnings by name ({@link StickyLog}), one entry per
   * motor: {@code name|faults|stickyFaults|warnings|stickyWarnings}, the names in each field joined
   * by commas (REVLib's own: {@code can}, {@code sensor}, {@code brownout}, {@code hasReset}...).
   * Sticky ones are what the SPARK remembers since they were last cleared. Published when any
   * changes; every field is empty for a controller that can't say (a simulated one).
   */
  public static final String MOTORS_STICKY = MOTORS + "Sticky";

  /** Each controller's output now, -1 to 1 (NaN when unknown). */
  public static final String MOTORS_DUTY = MOTORS + "Duty";

  // ---------------------------------------------------------------- battery

  /**
   * Which battery is in, as a "String Chooser": the topics WPILib's SendableChooser publishes, which
   * Elastic and Shuffleboard show as a drop-down named Battery. A dashboard writes {@code selected}.
   */
  public static final String BATTERY_CHOOSER = "/SmartDashboard/Battery/";

  public static final String BATTERY_SELECTED = BATTERY_CHOOSER + "selected";
  public static final String BATTERY_OPTIONS = BATTERY_CHOOSER + "options";
  public static final String BATTERY_ACTIVE = BATTERY_CHOOSER + "active";
  // Decision 337 (12-18): WPILib and Elastic 2027's chooser: the dashboard writes its pick to
  // selected/tune (2026: selected) and the robot says what's in on selected/value (2026: active).
  // Both are kept, so Elastic 2026.1.2 and 2027 both work.
  public static final String BATTERY_SELECTED_TUNE = BATTERY_CHOOSER + "selected/tune";
  public static final String BATTERY_ACTIVE_VALUE = BATTERY_CHOOSER + "selected/value";

  /** The battery picked since this boot; empty until someone picks. */
  public static final String BATTERY_ID = ROOT + "/Battery/Id";

  /** The battery voltage when it was picked with the robot disabled: its resting voltage. */
  public static final String BATTERY_REST_VOLTS = ROOT + "/Battery/RestVolts";
  /** One line for the drive team: "Battery 7: 12.84 V at rest, charged". */
  public static final String BATTERY_CHECK = ROOT + "/Battery/Check";
  /** The battery to put in next: graded best, then the one picked longest ago; empty if none. */
  public static final String BATTERY_NEXT = ROOT + "/Battery/Next";
  /**
   * Decision 340: whether the battery in is fresh (fully charged, rested, not used since): "fresh",
   * why it isn't ("in a match since charged", "not fully charged", ...), or "" until it is read.
   */
  public static final String BATTERY_FRESH = ROOT + "/Battery/Fresh";

  // ---------------------------------------------------------------- robot numbers (decision 308)

  /**
   * The robot's physical numbers (its weight, each mechanism's physics and limits), kept in a file
   * on the robot itself so they travel with it: every laptop that connects reads them, and adds its
   * own. A code deploy never touches the file. {@code Json} is the file as the robot has it ("" for
   * none yet); {@code Where} is the file's path on the robot, "" from robot code that keeps none.
   */
  public static final String NUMBERS = ROOT + "/RobotNumbers/";

  public static final String NUMBERS_JSON = NUMBERS + "Json";
  public static final String NUMBERS_WHERE = NUMBERS + "Where";
  /**
   * The laptop's save: the new file in {@code Write}, then {@code WriteBootId} (the robot's {@link
   * #BOOT_ID}, so a save sent to an earlier boot is ignored), then a new {@code WriteSeq}. The robot
   * answers with {@code AckSeq} and a sentence in {@code AckMessage}.
   */
  public static final String NUMBERS_WRITE = NUMBERS + "Write";
  public static final String NUMBERS_WRITE_BOOT_ID = NUMBERS + "WriteBootId";
  public static final String NUMBERS_WRITE_SEQ = NUMBERS + "WriteSeq";
  public static final String NUMBERS_ACK_SEQ = NUMBERS + "AckSeq";
  public static final String NUMBERS_ACK_MESSAGE = NUMBERS + "AckMessage";

  /**
   * The CAN bus: utilization 0-1, bus-off count, TX-full count, receive errors, transmit errors,
   * and how many robot loops have seen any receive or transmit error since the code started.
   */
  public static final String WIRING_CAN = ROOT + "/Wiring/Can";

  /**
   * Decision 274: every CAN bus the wiring map lists (a SystemCore has up to five), seven numbers
   * each: the robot controller's port (SystemCore's S0-S4 as 0-4; 0 on a roboRIO), then
   * {@link #WIRING_CAN}'s six for that bus, NaN where it can't be read.
   */
  public static final String WIRING_CAN_BUSES = ROOT + "/Wiring/CanBuses";

  /**
   * Decision 320: whether the robot radio answered the roboRIO's last ask for its status page
   * ({@code http://10.TE.AM.1/status}, every 5.81 s). Never published in simulation.
   */
  public static final String RADIO_CONNECTED = ROOT + "/Radio/Connected";
  /** Decision 320: the radio's status page as it last answered (empty when it didn't), cut at 2000 characters. */
  public static final String RADIO_STATUS = ROOT + "/Radio/Status";

  /**
   * Decision 440: the commands running now ({@link CommandLog}), one entry each, a parent before its
   * children: {@code path|needs|kinds}. {@code path} is the names from the scheduled command down,
   * joined by {@code /}, a sequence's step as {@code name#3}; {@code needs} the subsystems it
   * requires, joined by commas; {@code kinds} any of {@code default}, {@code seq}, {@code par},
   * {@code race}, {@code deadline}, {@code pick}, {@code repeat}, {@code defer}. Written only when it
   * changes. The match log has the same list under {@code SlothTune/Commands/Active}, and each
   * scheduled command's end under {@code SlothTune/Commands/Ended}.
   */
  public static final String COMMANDS_ACTIVE = ROOT + "/Commands/Active";

  /**
   * Decision 430: the roboRIO's own health ({@link HealthLog}), a double[] in a fixed order: 0 input
   * voltage, 1 input current, 2 browned out (0 or 1), 3 comms-disable count, 4 CPU temperature (C);
   * then the 3.3 V, 5 V and 6 V rails in turn (5-8, 9-12, 13-16), each as voltage, current, fault
   * count, on (0 or 1); 17 the brownout voltage setting. The counts are since the roboRIO powered
   * on. Read once a second, written when it changes.
   */
  public static final String HEALTH_RIO = ROOT + "/Health/Rio";

  /**
   * Decision 434: the REV PDH's health ({@link HealthLog}), four entries: {@code faults|a,b,c}
   * (happening now), {@code sticky|a,b,c} (since last cleared), {@code firmware|1.2.3} and
   * {@code heard|seconds} since its newest frame (empty unless the CAN listener is on). Names:
   * {@code ch0}-{@code ch23} (that channel's breaker), {@code brownout}, {@code canWarning},
   * {@code canBusOff}, {@code hasReset}, {@code hardware}, {@code firmware}. No entries at all with
   * no REV PDH. Read once a second, written when it changes.
   */
  public static final String HEALTH_PDH = ROOT + "/Health/Pdh";

  /**
   * Decision 428: when each REV device on the CAN bus was last heard ({@link CanHeard}), a double[]
   * of pairs: the device, then the seconds since its newest frame (-1: expected, never heard). A
   * SPARK is its CAN id; the PDH is 800 plus its CAN id. Ten times a second, when it changed. Only
   * with {@code "canHeard": true} in slothtune.json: otherwise the topic is never published, and if
   * the listener switches itself off it is published once more with no entries.
   */
  public static final String CAN_HEARD = ROOT + "/Can/Heard";

  /**
   * Decisions 428, 429: each REV device's quiet spells ({@link CanHeard}), a double[] of triples:
   * the device (numbered as in {@link #CAN_HEARD}), how many spells since the listener started, and
   * the longest that has ended, seconds, to a millisecond. A spell is two robot loops running with
   * no frame from a device heard before (more for a slow status frame); a count only goes up, so
   * an interruption too short to show in {@link #CAN_HEARD} is still seen. Published with it, when
   * changed; no entries when the listener is off. The match log has it as
   * {@code SlothTune/Can/Quiet}.
   */
  public static final String CAN_QUIET = ROOT + "/Can/Quiet";

  /**
   * The robot's own checks ({@code ModuleWatch}), one entry per check: the laptop monitor's rule
   * name, and the module or motor it is about ("" for the whole robot). The laptop shows these in
   * place of judging the same rules itself.
   */
  public static final String WATCH = ROOT + "/Watch/";
  public static final String WATCH_RULES = WATCH + "Rules";
  public static final String WATCH_WHO = WATCH + "Who";
  /** Five numbers per check: active 0/1, episodes this session, since (robot s), two readings. */
  public static final String WATCH_VALUES = WATCH + "Values";

  /** False when slothtune.json switched the guard off. */
  public static final String MOTORS_GUARD_ON = MOTORS + "GuardOn";

  // ---------------------------------------------------------------- brownout guard (decision 341)
  public static final String BROWNOUT = MOTORS + "Brownout/";
  /** "on" (its trims reach the motors) or "shadow" (off: it only says what it would have done). */
  public static final String BROWNOUT_MODE = BROWNOUT + "Mode";
  /** Its settings in words, e.g. "floor 7.50 V, starts at 8.00 V, trims mechanisms then drive ...". */
  public static final String BROWNOUT_SETTINGS = BROWNOUT + "Settings";
  /**
   * Nine numbers: battery volts, volts predicted for the next loop, resting volts, ohms, fitted
   * (1 once a fit was trusted), drive cap A, mechanism cap A (0 when not trimming), depth into the
   * band 0-1, episodes so far.
   */
  public static final String BROWNOUT_STATE = BROWNOUT + "State";
  /** What it is doing now ("trimming the drive to 45 A: battery 7.8 V"); empty when nothing. */
  public static final String BROWNOUT_NOW = BROWNOUT + "Now";
  /** Its last episode, once it was over; empty before the first. */
  public static final String BROWNOUT_LAST = BROWNOUT + "Last";

  // ---------------------------------------------------------------- systems (TunableSystem)
  public static final String SYSTEMS = ROOT + "/Systems/";
  /** Each registered system, in order: its name, kind (FLYWHEEL, PIVOT...), units and motors (comma list). */
  public static final String SYSTEMS_NAMES = SYSTEMS + "Names";
  public static final String SYSTEMS_KINDS = SYSTEMS + "Kinds";
  public static final String SYSTEMS_UNITS = SYSTEMS + "Units";
  public static final String SYSTEMS_MOTORS = SYSTEMS + "Motors";
  /** Live, one entry per system: position, velocity (units/s, or the flywheel's speed), last goal. */
  public static final String SYSTEMS_POSITION = SYSTEMS + "Position";
  public static final String SYSTEMS_VELOCITY = SYSTEMS + "Velocity";
  public static final String SYSTEMS_GOAL = SYSTEMS + "Goal";
  /** Four per system: min, max, max velocity, max acceleration (NaN where unknown). */
  public static final String SYSTEMS_LIMITS = SYSTEMS + "Limits";
  /** Where each system's limits came from: "slothtune.json", "moved by hand", or "". */
  public static final String SYSTEMS_LIMITS_FROM = SYSTEMS + "LimitsFrom";
  /**
   * Decision 456: the saved tables each system loaded from slothtune.json, one string a system, so the
   * page can say the robot is using a table and not only that the file has one. Parts joined by
   * {@code ;}: {@code hold|measured|33||41.20} (its holding volts: {@code measured} or {@code shape},
   * how many points, the mechanism whose position it is also looked up by, empty for none, and every
   * number in it added up) and {@code limits|Lift|310.00} (limits by another mechanism's position,
   * and every limit added up). The sum tells a table from a newer one of the same size, saved since
   * the code started. Empty: it loaded none.
   */
  public static final String SYSTEMS_TABLES = SYSTEMS + "Tables";
  /**
   * Whether each system's limits fit this boot's position readings: an absolute sensor, limits moved
   * by hand this boot, or homed this boot. A pivot or elevator that isn't is never moved by a test.
   */
  public static final String SYSTEMS_HOMED = SYSTEMS + "Homed";
  /** Every live gain as "system/gain|min|max". */
  public static final String SYSTEMS_GAIN_NAMES = SYSTEMS + "GainNames";
  /** The mode each mechanism's code runs its SPARK in ("Position", "Velocity", ...); empty if none. */
  public static final String SYSTEMS_CONTROL = SYSTEMS + "Control";
  /**
   * Each system's model as the robot loaded it from slothtune.json (decision 296): "kS=0.12;kV=1.9;...|when
   * measured", or "" when it has none.
   */
  public static final String SYSTEMS_MODEL = SYSTEMS + "Model";
  /** Requested gains, laptop -> robot: SYSTEMS_GAINS + "system/gain". */
  public static final String SYSTEMS_GAINS = SYSTEMS + "Gains/";
  /** What each gain really is now. */
  public static final String SYSTEMS_GAINS_APPLIED = SYSTEMS + "Applied/";
  /** Bumped to apply the requested gains; ignored unless the boot id matches. */
  public static final String SYSTEMS_APPLY_SEQ = SYSTEMS + "ApplySeq";
  public static final String SYSTEMS_APPLY_BOOT_ID = SYSTEMS + "ApplyBootId";
  public static final String SYSTEMS_APPLIED_SEQ = SYSTEMS + "AppliedSeq";
  public static final String SYSTEMS_APPLY_STATUS = SYSTEMS + "ApplyStatus";

  // ---------------------------------------------------------------- motor guard, laptop -> robot
  /** Bumped to request an override; ignored unless {@link #MOTORS_OVERRIDE_BOOT_ID} matches. */
  public static final String MOTORS_OVERRIDE_SEQ = MOTORS + "Override/Seq";
  public static final String MOTORS_OVERRIDE_BOOT_ID = MOTORS + "Override/BootId";
  /** A motor name, or ALL. */
  public static final String MOTORS_OVERRIDE_NAME = MOTORS + "Override/Name";
  /** Seconds, at most {@link MotorGuard#MAX_OVERRIDE_S}; 0 cancels. */
  public static final String MOTORS_OVERRIDE_SECONDS = MOTORS + "Override/Seconds";
  public static final String MOTORS_OVERRIDE_ACK_SEQ = MOTORS + "Override/AckSeq";
  public static final String MOTORS_OVERRIDE_ACK_MESSAGE = MOTORS + "Override/AckMessage";
  /**
   * Bumped to clear every sticky fault: each controller's, the gyro's, and the counts the tool
   * keeps (dropped off, rebooted, low supply). Ignored unless {@link #MOTORS_CLEAR_BOOT_ID} matches.
   */
  public static final String MOTORS_CLEAR_SEQ = MOTORS + "ClearSticky/Seq";
  public static final String MOTORS_CLEAR_BOOT_ID = MOTORS + "ClearSticky/BootId";
  public static final String MOTORS_CLEAR_ACK_SEQ = MOTORS + "ClearSticky/AckSeq";
  public static final String MOTORS_CLEAR_ACK_MESSAGE = MOTORS + "ClearSticky/AckMessage";
  /** Vision observations so far, {@code {accepted, rejected}}. */
  public static final String LIVE_VISION_COUNTS = LIVE + "VisionCounts";
  /** Why the most recent rejected observation was rejected. */
  public static final String LIVE_VISION_LAST_REJECT = LIVE + "VisionLastReject";

  /**
   * The tags in each camera's newest frame, 10 numbers a tag: tag ID, the tag's x, y, z (meters)
   * and quaternion w, x, y, z in the camera frame, ambiguity, timestamp. For the camera calibration.
   */
  public static final String LIVE_VISION_SIGHTINGS = LIVE + "VisionSightings";

  /** Which camera saw each tag in {@link #LIVE_VISION_SIGHTINGS}, in the same order. */
  public static final String LIVE_VISION_SIGHTING_CAMERAS = LIVE + "VisionSightingCameras";
  public static final String LIVE_BUS_VOLTS = LIVE + "BusVolts";
  /** {@code DISABLED}, {@code TELEOP}, {@code AUTO}, {@code TEST}, or {@code ESTOP}. */
  public static final String LIVE_ROBOT_MODE = LIVE + "RobotMode";
  public static final String LIVE_FMS_ATTACHED = LIVE + "FmsAttached";
  /** Robot-side timestamp of this sample, seconds. */
  public static final String LIVE_TIMESTAMP = LIVE + "Timestamp";

  // ---------------------------------------------------------------- LED controllers (LedBoard)
  /** Every registered LED device, in order; the arrays below follow it. */
  public static final String LEDS = ROOT + "/Leds/";
  public static final String LEDS_NAMES = LEDS + "Names";
  /** Each one's kind ({@link LedDevice#kind}): {@code BLINKIN}, {@code STRIP}, {@code PDH}, {@code LIMELIGHT}, ... */
  public static final String LEDS_KINDS = LEDS + "Kinds";
  /** One line about each, e.g. {@code PWM 9} or {@code 60 LEDs}. */
  public static final String LEDS_INFO = LEDS + "Info";
  /**
   * What the team's code asks each to show, in its kind's words: a Blinkin's SPARK value
   * ({@code 0.57}), a strip's colors as hex ({@code rrggbb} an LED, at most 120 LEDs, sampled evenly).
   */
  public static final String LEDS_CODE = LEDS + "Code";
  /** What each is sent now: the code's, or the dashboard's try while one runs. */
  public static final String LEDS_SHOWN = LEDS + "Shown";
  /**
   * What each says back about itself ({@link LedDevice#reported}): {@code ok|words} or
   * {@code bad|words}, empty for a kind that can't (a Blinkin, a strip).
   */
  public static final String LEDS_REPORTED = LEDS + "Reported";
  /** Seconds left of each one's try; 0 when the team's code has it. */
  public static final String LEDS_TRY_LEFT = LEDS + "TryLeft";
  /** Bumped to try a pattern; ignored unless {@link #LEDS_TRY_BOOT_ID} matches. */
  public static final String LEDS_TRY_SEQ = LEDS + "Try/Seq";
  public static final String LEDS_TRY_BOOT_ID = LEDS + "Try/BootId";
  /** The LED device's registered name. */
  public static final String LEDS_TRY_NAME = LEDS + "Try/Name";
  /** In its kind's words ({@link LedDevice#refuse}); empty hands it back to the team's code now. */
  public static final String LEDS_TRY_PATTERN = LEDS + "Try/Pattern";
  /** How long, seconds, at most {@link LedBoard#MAX_TRY_S}. */
  public static final String LEDS_TRY_SECONDS = LEDS + "Try/Seconds";
  public static final String LEDS_TRY_ACK_SEQ = LEDS + "Try/AckSeq";
  public static final String LEDS_TRY_ACK_MESSAGE = LEDS + "Try/AckMessage";

  // ---------------------------------------------------------------- simulation only
  /** Lets a laptop tool enable the simulated robot without the sim GUI. Ignored on a real robot. */
  public static final String SIM_REQUEST_ENABLE = ROOT + "/Sim/RequestEnable";
}
