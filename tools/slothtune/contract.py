"""NetworkTables names shared with the robot.

The robot keeps the same names in
``common/slothtune/java/frc/lib/slothtune/SlothTuneTopics.java``; ``tests/test_contract.py``
reads that file and fails if the two disagree, so a rename on one side cannot silently break the
other.
"""

PROTOCOL_VERSION = 1

ROOT = "/SlothTune"

# robot identity
PROTOCOL = ROOT + "/Protocol"
BOOT_ID = ROOT + "/BootId"
ROBOT_NAME = ROOT + "/RobotName"
ROBOT_IMAGE = ROOT + "/RobotImage"
ROBOT_WPILIB = ROOT + "/RobotWpilib"
STARTUP_REPORT = ROOT + "/StartupReport"
MODULE_NAMES = ROOT + "/ModuleNames"
MODULE_LOCATIONS = ROOT + "/ModuleLocationsM"
MAX_MODULE_SPEED = ROOT + "/MaxModuleSpeedMps"
STEER_FEEDBACK = ROOT + "/SteerFeedback"

# environment
ENV_MODE = ROOT + "/Env/Mode"
ENV_APRILTAGS = ROOT + "/Env/AprilTags"
ENV_SPACE_FORWARD = ROOT + "/Env/SpaceForwardM"
ENV_SPACE_SIDE = ROOT + "/Env/SpaceSideM"
ENV_SPEED_CAP = ROOT + "/Env/SpeedCapMps"
ENV_ACTIVE = ROOT + "/Env/Active"
ENV_VISION_AVAILABLE = ROOT + "/Env/VisionAvailable"
ENV_VISION_IN_USE = ROOT + "/Env/VisionInUse"

# client presence
CLIENT_HEARTBEAT = ROOT + "/Client/Heartbeat"
CLIENT_DEADMAN = ROOT + "/Client/Deadman"
CLIENT_ABORT_SEQ = ROOT + "/Client/AbortSeq"
CLIENT = ROOT + "/Client/"      # decision 593: then this laptop's id and /Heartbeat or /Deadman

# commands
CMD_SEQ = ROOT + "/Cmd/Seq"
CMD_BOOT_ID = ROOT + "/Cmd/BootId"
CMD_TEST = ROOT + "/Cmd/Test"
CMD_MODULE = ROOT + "/Cmd/Module"
CMD_ARG_KEYS = ROOT + "/Cmd/ArgKeys"
CMD_ARG_VALUES = ROOT + "/Cmd/ArgValues"
CMD_LAPTOP = ROOT + "/Cmd/Laptop"       # decision 593: "id:seq", whose command it is

# acknowledgement
ACK_SEQ = ROOT + "/Ack/Seq"
ACK_ACCEPTED = ROOT + "/Ack/Accepted"
ACK_MESSAGE = ROOT + "/Ack/Message"

# status
STATUS_SEQ = ROOT + "/Status/Seq"
STATUS_TEST = ROOT + "/Status/Test"
STATUS_STATE = ROOT + "/Status/State"
STATUS_MESSAGE = ROOT + "/Status/Message"
STATUS_PROGRESS = ROOT + "/Status/Progress"
STATUS_DEADMAN_HELD = ROOT + "/Status/DeadmanHeld"
STATUS_DEADMAN_CONTROLLER = ROOT + "/Status/DeadmanController"
STATUS_LAPTOPS = ROOT + "/Status/Laptops"
STATUS_LIVE_NAMES = ROOT + "/Status/LiveNames"
STATUS_LIVE_ROWS = ROOT + "/Status/LiveRows"

# results
RESULT_SEQ = ROOT + "/Result/Seq"
RESULT_TEST = ROOT + "/Result/Test"
RESULT_OUTCOME = ROOT + "/Result/Outcome"
RESULT_CHANNELS = ROOT + "/Result/Channels"
RESULT_DATA = ROOT + "/Result/Data/"
RESULT_META_KEYS = ROOT + "/Result/MetaKeys"
RESULT_META_VALUES = ROOT + "/Result/MetaValues"
RESULT_NOTES = ROOT + "/Result/Notes"

# live gains
GAINS = ROOT + "/Gains/"
# The same gains, where AdvantageScope's tuning mode can edit them (with advantageScopeTuning on),
# plus Status: what happened to the last edit.
TUNING = "/Tuning/SlothTune/"
GAINS_APPLY_SEQ = ROOT + "/Gains/ApplySeq"
GAINS_BOOT_ID = ROOT + "/Gains/BootId"
GAINS_REASON = ROOT + "/Gains/Reason"
GAINS_APPLIED = ROOT + "/Gains/Applied/"
GAINS_APPLIED_SEQ = ROOT + "/Gains/AppliedSeq"
GAINS_APPLY_STATUS = ROOT + "/Gains/ApplyStatus"

# live telemetry
LIVE = ROOT + "/Live/"
LIVE_STEER_DEG = LIVE + "SteerDeg"
LIVE_STEER_SETPOINT_DEG = LIVE + "SteerSetpointDeg"
LIVE_STEER_MOTOR_DEG = LIVE + "SteerMotorDeg"
LIVE_STEER_RAW_DEG = LIVE + "SteerRawDeg"
LIVE_DRIVE_MPS = LIVE + "DriveMps"
LIVE_DRIVE_SETPOINT_MPS = LIVE + "DriveSetpointMps"
LIVE_DRIVE_POSITION_M = LIVE + "DrivePositionM"
LIVE_DRIVE_VOLTS = LIVE + "DriveVolts"
LIVE_STEER_VOLTS = LIVE + "SteerVolts"
LIVE_DRIVE_AMPS = LIVE + "DriveAmps"
LIVE_STEER_AMPS = LIVE + "SteerAmps"
LIVE_DRIVE_TEMP_C = LIVE + "DriveTempC"
LIVE_STEER_TEMP_C = LIVE + "SteerTempC"
LIVE_FAULTS = LIVE + "Faults"
LIVE_ABS_READ_ISSUE = LIVE + "AbsoluteReadIssue"
# Each module's steering absolute encoder: its Through Bore version and setting (ThroughBore.java).
LIVE_ABS_ENCODER = LIVE + "AbsEncoder"
LIVE_HEADING_DEG = LIVE + "HeadingDeg"
LIVE_ACCEL = LIVE + "AccelMps2"
LIVE_GYRO = LIVE + "Gyro"
# Game pieces by current: each sensor's name, "motor|mode|system", and {amps, detected, hasPiece,
# threshold}; each hold's motor and {amps, duty, on, tuned}.
PIECE_NAMES = ROOT + "/Pieces/Names"
PIECE_INFO = ROOT + "/Pieces/Info"
PIECE_VALUES = ROOT + "/Pieces/Values"
HOLD_NAMES = ROOT + "/Holds/Names"
HOLD_VALUES = ROOT + "/Holds/Values"
LIVE_GYRO_DETAILS = LIVE + "GyroDetails"   # "name=value": temperature, firmware, sticky (a Canandgyro's)
LIVE_GYRO_NUMBERS = LIVE + "GyroNumbers"   # heading deg, turn rate deg/s, roll deg, pitch deg
LIVE_POSE = LIVE + "Pose"
LIVE_VISION_POSE = LIVE + "VisionPose"

# motor guard, robot -> laptop: every watched motor, swerve and mechanism; arrays follow Names
MOTORS = ROOT + "/Motors/"
MOTORS_NAMES = MOTORS + "Names"
MOTORS_KINDS = MOTORS + "Kinds"
MOTORS_STAGE = MOTORS + "Stage"
MOTORS_HEAT_PCT = MOTORS + "HeatPct"
MOTORS_TEMP_C = MOTORS + "TempC"
MOTORS_AMPS = MOTORS + "Amps"
MOTORS_LIMIT_A = MOTORS + "LimitA"
MOTORS_BASE_LIMIT_A = MOTORS + "BaseLimitA"
MOTORS_STALL_S = MOTORS + "StallS"
MOTORS_OVERRIDE_S = MOTORS + "OverrideS"
MOTORS_CAUSE = MOTORS + "Cause"
MOTORS_FLAGS = MOTORS + "Flags"
MOTORS_HISTORY = MOTORS + "History"
MOTORS_RPM = MOTORS + "Rpm"
MOTORS_EVENTS = MOTORS + "Events"
MOTORS_REPORT = MOTORS + "Report"
MOTORS_GUARD_ON = MOTORS + "GuardOn"
MOTORS_PRESENT = MOTORS + "Present"
MOTORS_DROPOUTS = MOTORS + "Dropouts"
MOTORS_RESETS = MOTORS + "Resets"
MOTORS_BROWNOUTS = MOTORS + "Brownouts"
MOTORS_BUS_VOLTS = MOTORS + "BusVolts"
MOTORS_CAN_IDS = MOTORS + "CanIds"
MOTORS_CONTROLLERS = MOTORS + "Controllers"            # what each controller says it is
MOTORS_CODE_CONTROLLERS = MOTORS + "CodeControllers"   # what the code created it as
MOTORS_FIRMWARE = MOTORS + "Firmware"
# Each controller's settings read at startup, "name=value;..." (see motor_settings), and its output now.
MOTORS_SETTINGS = MOTORS + "Settings"
MOTORS_DUTY = MOTORS + "Duty"

# Decision 341: the brownout guard (BrownoutGuard.java). Mode "on" or "shadow" (off: it only says what
# it would have done); State is nine numbers, BROWNOUT_STATE_KEYS; Now and Last are sentences.
BROWNOUT = MOTORS + "Brownout/"
BROWNOUT_MODE = BROWNOUT + "Mode"
BROWNOUT_SETTINGS = BROWNOUT + "Settings"
BROWNOUT_STATE = BROWNOUT + "State"
BROWNOUT_NOW = BROWNOUT + "Now"
BROWNOUT_LAST = BROWNOUT + "Last"
BROWNOUT_STATE_KEYS = ("volts", "predicted_v", "rest_v", "ohms", "fitted", "drive_cap_a", "mechanism_cap_a",
                       "depth", "episodes")
# Its settings when slothtune.json says nothing (BrownoutGuard.Settings): test_brownout checks they match.
BROWNOUT_DEFAULTS = {"enabled": False, "floorV": 7.5, "startV": 8.0, "hysteresisV": 0.3, "restoreS": 1.5,
                     "driveMinA": 20, "mechanismMinA": 10, "order": ["mechanisms", "drive"], "never": []}

# Which battery is in: a "String Chooser" a dashboard shows as a drop-down; a client writes "selected".
BATTERY_CHOOSER = "/SmartDashboard/Battery/"
BATTERY_SELECTED = BATTERY_CHOOSER + "selected"
BATTERY_OPTIONS = BATTERY_CHOOSER + "options"
BATTERY_ACTIVE = BATTERY_CHOOSER + "active"
# Decision 337: WPILib and Elastic 2027's chooser topics, beside 2026's.
BATTERY_SELECTED_TUNE = BATTERY_CHOOSER + "selected/tune"
BATTERY_ACTIVE_VALUE = BATTERY_CHOOSER + "selected/value"
BATTERY_ID = ROOT + "/Battery/Id"
BATTERY_REST_VOLTS = ROOT + "/Battery/RestVolts"
BATTERY_CHECK = ROOT + "/Battery/Check"
BATTERY_NEXT = ROOT + "/Battery/Next"
# Decision 340: "fresh", why the battery in isn't, or "" until its resting voltage is read.
BATTERY_FRESH = ROOT + "/Battery/Fresh"

# Decision 308: the robot's physical numbers, in a file on the robot (RobotNumbers.java).
NUMBERS = ROOT + "/RobotNumbers/"
NUMBERS_JSON = NUMBERS + "Json"
NUMBERS_WHERE = NUMBERS + "Where"
NUMBERS_WRITE = NUMBERS + "Write"
NUMBERS_WRITE_BOOT_ID = NUMBERS + "WriteBootId"
NUMBERS_WRITE_SEQ = NUMBERS + "WriteSeq"
NUMBERS_ACK_SEQ = NUMBERS + "AckSeq"
NUMBERS_ACK_MESSAGE = NUMBERS + "AckMessage"
# Utilization 0-1, bus-off count, TX-full count, receive errors, transmit errors, and the running
# count of robot loops that saw any receive or transmit error (the wiggle test watches that one).
WIRING_CAN = ROOT + "/Wiring/Can"
# Decision 274: every CAN bus, seven numbers each: the robot controller's port (SystemCore's S0-S4 as
# 0-4; 0 on a roboRIO), then WIRING_CAN's six for that bus (NaN where it can't be read).
WIRING_CAN_BUSES = ROOT + "/Wiring/CanBuses"
# Decision 320: the robot asks its radio for its status page every 5.81 s (never in the simulator).
RADIO_CONNECTED = ROOT + "/Radio/Connected"    # did the radio answer the roboRIO's last ask
RADIO_STATUS = ROOT + "/Radio/Status"          # its status page as it answered, "" when it didn't
# Decision 440 (CommandLog.java): the commands running now, a parent before its children, each
# "path|needs|kinds": names joined by "/" (a sequence's step is "name#3"), the subsystems it requires
# joined by commas, and any of default, seq, par, race, deadline, pick, repeat, defer, path (564). On change only.
COMMANDS_ACTIVE = ROOT + "/Commands/Active"
# Decisions 431, 437 (StickyLog.java): one entry per motor, "name|faults|stickyFaults|warnings|
# stickyWarnings", REVLib's names in each field joined by commas; every field empty in the simulator.
MOTORS_STICKY = MOTORS + "Sticky"
# Decision 430 (HealthLog.java): the roboRIO's own health, a double[] in a fixed order: 0 input volts,
# 1 input amps, 2 browned out 0/1, 3 comms-disable count, 4 CPU temperature C; then the 3.3 V, 5 V and
# 6 V rails (5-8, 9-12, 13-16), each volts, amps, fault count, on 0/1; 17 the brownout voltage setting.
HEALTH_RIO = ROOT + "/Health/Rio"
# Decision 434: the REV PDH, four entries: "faults|a,b,c", "sticky|a,b,c", "firmware|1.2.3",
# "heard|seconds" (empty unless the CAN listener is on). Names: ch0-ch23, brownout, canWarning,
# canBusOff, hasReset, hardware, firmware. No entries with no REV PDH.
HEALTH_PDH = ROOT + "/Health/Pdh"
# Decision 428 (CanHeard.java): pairs, a device then the seconds since its newest CAN frame (-1:
# expected, never heard). A SPARK is its CAN id, the PDH 800 plus its CAN id. 10 Hz, on change. Only
# with "canHeard": true in slothtune.json; no entries once the listener has switched itself off.
CAN_HEARD = ROOT + "/Can/Heard"
# Decisions 428, 429: triples, a device (numbered as in CAN_HEARD), its quiet spells since the
# listener started, and the longest that has ended, seconds (to a millisecond). A spell is two robot
# loops running with no frame from a device heard before (more for a slow status frame). The count
# only goes up. With CAN_HEARD, on change; no entries when the listener is off.
CAN_QUIET = ROOT + "/Can/Quiet"
# The robot's own checks (ModuleWatch), one entry per check: the monitor's rule name, and the module
# or motor it is about ("" for the whole robot); then five numbers each: active 0/1, episodes this
# session, since (robot seconds), and two readings for its detail. See monitor.robot_checks.
WATCH = ROOT + "/Watch/"
WATCH_RULES = WATCH + "Rules"
WATCH_WHO = WATCH + "Who"
WATCH_VALUES = WATCH + "Values"

# Systems (TunableSystem): a team's mechanism, its live state and its live gains.
SYSTEMS = ROOT + "/Systems/"
SYSTEMS_NAMES = SYSTEMS + "Names"
SYSTEMS_KINDS = SYSTEMS + "Kinds"
SYSTEMS_UNITS = SYSTEMS + "Units"
SYSTEMS_MOTORS = SYSTEMS + "Motors"
SYSTEMS_POSITION = SYSTEMS + "Position"
SYSTEMS_VELOCITY = SYSTEMS + "Velocity"
SYSTEMS_GOAL = SYSTEMS + "Goal"
SYSTEMS_LIMITS = SYSTEMS + "Limits"
SYSTEMS_LIMITS_FROM = SYSTEMS + "LimitsFrom"
# Decision 456: the saved tables each system loaded, one string a system: "hold|measured|33||41.20" and
# "limits|Lift|310.00" joined by ";" (the last number is the table added up); "" when it loaded none.
# Not published at all by an older library.
SYSTEMS_TABLES = SYSTEMS + "Tables"
SYSTEMS_HOMED = SYSTEMS + "Homed"
SYSTEMS_GAIN_NAMES = SYSTEMS + "GainNames"
SYSTEMS_CONTROL = SYSTEMS + "Control"
# Decision 296: each system's model as the robot loaded it: "kS=0.12;kV=1.9|2026-12-10", or "".
SYSTEMS_MODEL = SYSTEMS + "Model"
SYSTEMS_GAINS = SYSTEMS + "Gains/"
SYSTEMS_GAINS_APPLIED = SYSTEMS + "Applied/"
SYSTEMS_APPLY_SEQ = SYSTEMS + "ApplySeq"
SYSTEMS_APPLY_BOOT_ID = SYSTEMS + "ApplyBootId"
SYSTEMS_APPLIED_SEQ = SYSTEMS + "AppliedSeq"
SYSTEMS_APPLY_STATUS = SYSTEMS + "ApplyStatus"

# AdvantageKit's own live topics (NT4Publisher), read for power and CAN health.
AK = "/AdvantageKit"
AK_PDH_CURRENTS = AK + "/PowerDistribution/ChannelCurrent"
AK_PDH_VOLTAGE = AK + "/PowerDistribution/Voltage"
AK_PDH_FAULTS = AK + "/PowerDistribution/Faults"
AK_PDH_STICKY = AK + "/PowerDistribution/StickyFaults"
AK_BATTERY = AK + "/SystemStats/BatteryVoltage"
AK_BROWNED_OUT = AK + "/SystemStats/BrownedOut"

# motor guard, laptop -> robot
MOTORS_OVERRIDE_SEQ = MOTORS + "Override/Seq"
MOTORS_OVERRIDE_BOOT_ID = MOTORS + "Override/BootId"
MOTORS_OVERRIDE_NAME = MOTORS + "Override/Name"
MOTORS_OVERRIDE_SECONDS = MOTORS + "Override/Seconds"
MOTORS_OVERRIDE_ACK_SEQ = MOTORS + "Override/AckSeq"
MOTORS_OVERRIDE_ACK_MESSAGE = MOTORS + "Override/AckMessage"
# Clear every sticky fault (each controller's, the gyro's, the guard's counts), as the override is sent.
MOTORS_CLEAR_SEQ = MOTORS + "ClearSticky/Seq"
MOTORS_CLEAR_BOOT_ID = MOTORS + "ClearSticky/BootId"
MOTORS_CLEAR_ACK_SEQ = MOTORS + "ClearSticky/AckSeq"
MOTORS_CLEAR_ACK_MESSAGE = MOTORS + "ClearSticky/AckMessage"
LIVE_VISION_COUNTS = LIVE + "VisionCounts"
LIVE_VISION_LAST_REJECT = LIVE + "VisionLastReject"
# Each camera's newest tags, 10 numbers a tag: ID, x y z (m) and quaternion w x y z of the tag in the
# camera frame, ambiguity, timestamp; and which camera saw each.
LIVE_VISION_SIGHTINGS = LIVE + "VisionSightings"
LIVE_VISION_SIGHTING_CAMERAS = LIVE + "VisionSightingCameras"
LIVE_BUS_VOLTS = LIVE + "BusVolts"
LIVE_ROBOT_MODE = LIVE + "RobotMode"
LIVE_FMS_ATTACHED = LIVE + "FmsAttached"
LIVE_TIMESTAMP = LIVE + "Timestamp"

# simulation only
# LED controllers (LedBoard.java): every registered device, what the code asks it to show, and a try.
LEDS = ROOT + "/Leds/"
LEDS_NAMES = LEDS + "Names"
LEDS_KINDS = LEDS + "Kinds"
LEDS_INFO = LEDS + "Info"
LEDS_CODE = LEDS + "Code"
LEDS_SHOWN = LEDS + "Shown"
LEDS_REPORTED = LEDS + "Reported"
LEDS_TRY_LEFT = LEDS + "TryLeft"
LEDS_TRY_SEQ = LEDS + "Try/Seq"
LEDS_TRY_BOOT_ID = LEDS + "Try/BootId"
LEDS_TRY_NAME = LEDS + "Try/Name"
LEDS_TRY_PATTERN = LEDS + "Try/Pattern"
LEDS_TRY_SECONDS = LEDS + "Try/Seconds"
LEDS_TRY_ACK_SEQ = LEDS + "Try/AckSeq"
LEDS_TRY_ACK_MESSAGE = LEDS + "Try/AckMessage"
# LedBoard.MAX_TRY_S: the longest a try may last, seconds.
LEDS_MAX_TRY_S = 15
SIM_REQUEST_ENABLE = ROOT + "/Sim/RequestEnable"

# Live per-module arrays, in the order the GUI shows them.
LIVE_MODULE_ARRAYS = {
    "steer": LIVE_STEER_DEG,
    "steer_sp": LIVE_STEER_SETPOINT_DEG,
    "steer_motor": LIVE_STEER_MOTOR_DEG,
    "steer_raw": LIVE_STEER_RAW_DEG,
    "v": LIVE_DRIVE_MPS,
    "v_sp": LIVE_DRIVE_SETPOINT_MPS,
    "pos": LIVE_DRIVE_POSITION_M,
    "drive_volts": LIVE_DRIVE_VOLTS,
    "steer_volts": LIVE_STEER_VOLTS,
    "drive_amps": LIVE_DRIVE_AMPS,
    "steer_amps": LIVE_STEER_AMPS,
    "drive_temp": LIVE_DRIVE_TEMP_C,
    "steer_temp": LIVE_STEER_TEMP_C,
    "abs_issue": LIVE_ABS_READ_ISSUE,
}

# Per-motor columns of the motor guard's table.
MOTOR_STRINGS = {
    "name": MOTORS_NAMES,
    "kind": MOTORS_KINDS,
    "stage": MOTORS_STAGE,
    "cause": MOTORS_CAUSE,
    "flags": MOTORS_FLAGS,
    "history": MOTORS_HISTORY,
    "controller": MOTORS_CONTROLLERS,
    "code_controller": MOTORS_CODE_CONTROLLERS,
    "firmware": MOTORS_FIRMWARE,
    "settings": MOTORS_SETTINGS,
}
MOTOR_NUMBERS = {
    "heat_pct": MOTORS_HEAT_PCT,
    "rpm": MOTORS_RPM,
    "temp": MOTORS_TEMP_C,
    "amps": MOTORS_AMPS,
    "limit": MOTORS_LIMIT_A,
    "base_limit": MOTORS_BASE_LIMIT_A,
    "stall_s": MOTORS_STALL_S,
    "override_s": MOTORS_OVERRIDE_S,
    "present": MOTORS_PRESENT,
    "dropouts": MOTORS_DROPOUTS,
    "resets": MOTORS_RESETS,
    "brownouts": MOTORS_BROWNOUTS,
    "bus_volts": MOTORS_BUS_VOLTS,
    "can_id": MOTORS_CAN_IDS,
    "duty": MOTORS_DUTY,
}
STAGES = ("OK", "WARN", "DERATE", "SHUTOFF")

# Mirrors MotorKind.java: label, the team's current policy in amps, and the sensor temperatures
# that warn, derate and shut off, in C. The contract test checks every number.
MOTOR_KINDS = {
    "NEO_550": ("NEO 550", 20, 45, 55, 65),
    "NEO_V1_1": ("NEO V1.1", 60, 70, 80, 90),
    "NEO_2_0": ("NEO 2.0", 80, 70, 80, 90),
    "NEO_UNKNOWN": ("NEO (1.1 or 2.0?)", 60, 70, 80, 90),
    "VORTEX": ("NEO Vortex", 80, 85, 100, 110),
}
# Why the robot refused or stopped a test, as a short code an agent can act on. The robot sends
# sentences for people; these match them, most specific first. OTHER means read the message.
STOP_CODES = [
    # Bring-up's sensor readout and motor test.
    ("No sensors to read", "NO_SENSORS"), ("can't read the CAN bus", "NO_CAN_STATUS"), ("without turning", "JAMMED"),
    # Systems: a mechanism's limits and its closed-loop test.
    # Homing a relative encoder (system_home), and what refuses a mechanism that isn't homed.
    ("never needs homing", "HOME_NOT_NEEDED"), (", outside its limits (", "OUTSIDE_LIMITS"),
    ("first: its encoder starts wherever", "NOT_HOMED"), ("no saved limits to home to", "NO_LIMITS"),
    ("first: its controller lost power", "NOT_HOMED"), ("lost power and restarted during", "MOTOR_RESTARTED"),
    ("being sent to it again", "BUSY"),
    ("is homed;", "BAD_ARGS"), ("while it was read", "HOMING_MOVED"),
    # A reading that dropped out (more specific than "can't read", a missing hook, below).
    ("position reading stopped:", "SENSOR_LOST"), ("has no position reading", "SENSOR_LOST"),
    ("It can't read", "SENSOR_LOST"),
    # Enabled while a person had their hands on the mechanism (limits by hand, homing).
    ("The robot was enabled while", "ENABLED_BY_HAND"),
    # The lift check couldn't judge enough wheels to know the robot is on its blocks.
    ("Couldn't tell the wheels are off the ground", "LIFT_UNKNOWN"),
    # Its identification (system_id): what it found while finding the volts that hold it.
    ("looked for the volts that hold it", "NEEDS_HOLD_GUESS"), ("inversion", "INVERTED"),
    ("didn't start moving", "JAMMED"), ("didn't move with", "JAMMED"), ("wouldn't stay still", "WONT_HOLD"),
    ("find the volts that hold", "WONT_HOLD"), ("took over 30 s", "TIMEOUT"), ("can't be run by voltage", "NOT_SUPPORTED"),
    # Its own motion checks: the volts it chose weren't controlling it.
    ("kept going past the end of its test window", "PAST_LIMITS"), ("sped up while braking", "RUNAWAY"),
    ("went the wrong way in a sweep", "RUNAWAY"), ("ran away in a sweep", "RUNAWAY"),
    ("position reading stopped changing", "SENSOR_FROZEN"), ("speed reading stayed near zero", "SENSOR_FROZEN"),
    ("Give the test a top speed", "BAD_ARGS"), ("is watched by the motor guard", "NO_SYSTEM_HOOK"),
    ("follows another", "NO_SYSTEM_HOOK"), ("Every motor of", "NO_SYSTEM_HOOK"), ("can't read", "NO_SYSTEM_HOOK"),
    ("No such system", "BAD_ARGS"), ("has limits to find", "BAD_ARGS"), ("Disable the robot first", "NEEDS_DISABLED"),
    # Game pieces: a current sensor's calibration and a hold's tuning.
    ("No such hold", "BAD_ARGS"), ("No such current sensor", "BAD_ARGS"), ("Start above the lowest current", "BAD_ARGS"),
    ("The hold's motor", "NO_SYSTEM_HOOK"), ("reads a motor the motor guard doesn't watch", "NO_SYSTEM_HOOK"),
    ("Pick the mechanism that runs it", "NO_SYSTEM_HOOK"), ("Give the sweep a speed", "BAD_ARGS"),
    ("Give the roller the speed", "BAD_ARGS"),
    # The accuracy maneuvers: which one, the two catalogs agreeing, and a pose that froze mid-run.
    ("Pick a maneuver", "BAD_ARGS"), ("No maneuver at index", "BAD_ARGS"),
    ("No maneuver has that id", "CATALOG_MISMATCH"), ("pose stopped changing while", "ODOMETRY_FROZEN"),
    ("doesn't give", "NO_SYSTEM_HOOK"), ("Give the test a maximum speed", "BAD_ARGS"), ("Set the limits of", "NO_LIMITS"),
    ("went past its limits", "PAST_LIMITS"), ("faster than the test allows", "OVERSPEED"), ("above the test's top speed", "OVERSPEED"), ("No motors are registered", "NO_MOTORS"), ("can't be run by a test", "NOT_SUPPORTED"),
    # Decision 342, the sag test: on the floor only (before "attery" reads it as a battery refusal), flat out only.
    ("The sag test measures the battery", "WRONG_PLACE"), ("The sag test runs flat out", "BAD_ARGS"),
    # Decision 305: a drivetrain without YAGSL's heading PID (not YAGSL, or a library before 305).
    ("no heading PID to test", "NOT_SUPPORTED"),
    ("names a motor the robot", "BAD_ARGS"), ("No motor to run", "BAD_ARGS"),
    ("took the drivetrain", "DRIVETRAIN_TAKEN"), ("FMS", "FMS_ATTACHED"), ("autonomous", "AUTONOMOUS"), ("Say where the robot is", "ENV_UNSET"),
    # Decision 198, the drive backlash test: its push moved the robot; a drivetrain without four modules.
    ("harder than the carpet holds", "ROBOT_MOVED"), ("pushes the diagonals against each other", "NEEDS_FOUR_MODULES"),
    ("answering on the CAN", "MOTOR_LOST"),      # decisions 611 and 612
    ("environment changed", "ENV_CHANGED"), ("heartbeat", "NO_HEARTBEAT"), ("gyro", "GYRO"),
    ("clear floor", "NO_SPACE"), ("eadman", "DEADMAN"), ("stick", "DRIVER_INPUT"),
    ("NOT on blocks", "NOT_ON_BLOCKS"), ("Impact", "IMPACT"), ("Left the declared space", "GEOFENCE"),
    ("solid wall", "NO_WALL"), ("motor is at", "MOTOR_GUARD"), ("stalled", "STALL"), ("Wheel speed", "OVERSPEED"),
    ("current limit was cut", "MOTOR_GUARD"), ("of floor only allows", "NO_SPACE"), ("Spinning needs", "NO_SPACE"),
    ("cannot run with the robot declared", "WRONG_PLACE"), ("Busy:", "BUSY"), ("not applied while", "GAINS_REFUSED"),
    ("attery", "BATTERY"), ("Robot disabled", "DISABLED"), ("only allowed while the robot is disabled", "NEEDS_DISABLED"),
    ("time limit", "TIMEOUT"), ("Aborted from the laptop", "ABORTED_BY_PERSON"), ("joystick", "NO_JOYSTICK"),
    ("PDH", "NO_PDH"), ("already running", "BUSY"), ("Not connected", "NOT_CONNECTED"), ("No answer", "NOT_CONNECTED"),
    ("error", "ROBOT_ERROR"), ("could not start", "ROBOT_ERROR"),
    # The test's own arguments: fix the command, not the robot.
    ("current ceiling", "BAD_ARGS"), ("At most", "BAD_ARGS"), ("Steps must stay", "BAD_ARGS"), ("Pick at least", "BAD_ARGS"),
    # Robot messages may word a speed in m/s or in the team's ft/s.
    ("m/s cap", "BAD_ARGS"), ("ft/s cap", "BAD_ARGS"), ("Unknown module", "BAD_ARGS"),
    # Waited a minute for a condition; the reason after the colon usually matched above.
    ("Gave up", "WAITED_TOO_LONG"),
    # Stopped mid lift check: the reason after the colon (the deadman, above) usually matched.
    ("Enable the robot", "DISABLED"), ("lift check", "ABORTED_BY_PERSON"),
]


def stop_code(message):
    """``"IMPACT"`` for "Impact: 14.2 m/s^2. ...": the code for a refusal or abort message."""
    m = str(message or "")
    return next((code for key, code in STOP_CODES if key in m), "OTHER")


# Longest thermal override the robot grants, seconds (MotorGuard.MAX_OVERRIDE_S).
MAX_OVERRIDE_S = 20


def motor_kind_from_text(text):
    """MotorKind.parse in Python: an inventory name or YAGSL type to a MOTOR_KINDS key."""
    t = (text or "").lower().replace(" ", "").replace(".", "")
    if "550" in t:
        return "NEO_550"
    if "vortex" in t or "sparkflex" in t:
        return "VORTEX"
    if "neo20" in t or "neo2_0" in t or "neo_2_0" in t or t == "neo2":
        return "NEO_2_0"
    if "neo11" in t or "neov11" in t or "neo_v1_1" in t or "neo1_1" in t:
        return "NEO_V1_1"
    return "NEO_UNKNOWN"


# Gains the robot accepts live, and the range it accepts them in. Mirrors LiveGains.SPECS; the
# contract test checks both the names and the bounds.
GAIN_SPECS = {
    "Steer/kP": (0, 0.2),
    "Steer/kI": (0, 0.01),
    "Steer/kD": (0, 2.0),
    "Steer/IZone": (0, 90),
    "Drive/kP": (0, 2.0),
    "Drive/kI": (0, 0.5),
    "Drive/kD": (0, 5.0),
    "Drive/IZone": (0, 5),
    "Steer/RampS": (0, 1.0),
    "Drive/RampS": (0, 1.0),
    "Drive/VelPeriodMs": (0, 64),
    "Drive/VelDepth": (0, 8),
    "Chassis/AngVelCoeff": (-0.3, 0.3),
    "EncoderSync/Enabled": (0, 1),
    "EncoderSync/DeadbandDeg": (0.25, 10),
    # Decision 305: YAGSL's heading PID (fraction of top turn speed per radian) and heading correction.
    "Heading/kP": (0, 3.0),
    "Heading/kI": (0, 1.0),
    "Heading/kD": (0, 0.5),
    "Heading/Enabled": (0, 1),
}
FF_SPECS = {"kS": (0, 1.5), "kV": (0.5, 8.0), "kA": (0, 4.0)}
# Each pod's own PID: Pod/<module>/Steer/kP and so on, in the shared gain's range (LiveGains.podKey).
POD_LOOPS = ("Steer", "Drive")
PID_KEYS = ("kP", "kI", "kD", "IZone")


def pod_key(module, loop, k):
    return f"Pod/{module}/{loop}/{k}"


def gain_spec(key):
    """The robot's range for any live gain: shared, a module's feedforward, or a pod's own."""
    if key in GAIN_SPECS:
        return GAIN_SPECS[key]
    parts = key.split("/")
    if parts[0] == "Pod" and len(parts) == 4:
        return GAIN_SPECS.get(f"{parts[2]}/{parts[3]}")
    if parts[0] == "FF" and len(parts) == 3:
        return FF_SPECS.get(parts[2])
    return None

ENVIRONMENTS = ("UNSET", "SIM", "BLOCKS", "FIELD")
TESTS = ("capture", "steer_step", "drive_step", "drive_ff", "spin", "straight", "heading", "maneuver", "slip", "pdh_map", "spin_ff",
         "controller", "motor_test", "sensors", "can_load", "system_limits", "system_home", "system_step", "system_piece", "system_hold",
         "system_id", "drive_backlash")
