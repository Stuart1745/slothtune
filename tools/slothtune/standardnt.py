"""A read-only link to any robot, from the NetworkTables every robot publishes (decision 124).

Robot code without Sloth Tune's library publishes no /SlothTune topics, so the tool can run no test
on it, but it still publishes plenty to read: YAGSL's own telemetry (/SmartDashboard/swerve/, its
per-module encoders at HIGH verbosity), AdvantageKit's (/AdvantageKit/: the module states, odometry,
power distribution, battery, Driver Station), WPILib's /FMSInfo/ (2026) or /DriverStation/ControlWord
(2027, SystemCore), PathPlanner's /PathPlanner/ and WPILib Alerts. :class:`StandardLink` reads those into the same dict :meth:`link.RobotLink.live`
returns, so the Live tab, the monitor's rules and Run diagnostics work unchanged. What it can't know
is left empty (an empty list) or None.

It never writes to the robot: every action that would (a test, where the robot is, a battery pick,
gains, the deadman's heartbeat) raises :class:`ReadOnly` with the reason, and the server and CLI
refuse those actions up front. Struct values (``struct:SwerveModuleState[]``, ``struct:Pose2d``) are
decoded by :mod:`structs` from the schemas the robot publishes beside them.

Units as the robot publishes them: YAGSL's angles in degrees, speeds in m/s, its wheel locations in
inches (converted to meters here, as Sloth Tune's own link gives them); WPILib structs in meters and
radians (angles converted to degrees here).
"""

from __future__ import annotations

import math
import threading
import time

from . import contract as C
from . import structs
from .link import NT_PORT, RobotLink, _call, ntcore

# Decision 487: the library not answering is not the library not being there. A robot's NetworkTables
# answer as soon as its program starts; the library starts when the robot code makes it, 10 to 17 s later
# on the real robots, and never in code that is stuck starting. In one real session this tool connected
# twice to code that spent 260 s setting up controllers that didn't answer, and told the person both
# times that the code had no library and to deploy.
READ_ONLY = ("Read-only: Sloth Tune's library isn't running in this robot's code, so Sloth Tune can only "
             "watch it (Live, the robot's messages, Run diagnostics). Tests, gains, where the robot is, the "
             "battery pick and the deadman need the library. Code that is still starting has not started "
             "it yet, and neither has code that is stuck starting (the Driver Station shows No Robot Code): "
             "the app connects in full by itself once the library is there. Code deployed without it: deploy the robot with it "
             "(Utilities, Robot code, Deploy; or py -3.12 tools/slothtune robot deploy --project <robot>).")
READ_ONLY_NOW = ("Read-only, but Sloth Tune's library has started in the robot's code since this connected. "
                 "The app connects again by itself, once no test is running, for tests, gains, where the robot is, the "
                 "battery pick and the deadman.")
READ_ONLY_ASKED = ("Read-only, as asked: Sloth Tune only watches this robot (Live, the robot's messages, Run "
                   "diagnostics). Connect again without read-only for tests, gains and the deadman.")

PREFIXES = ["/SmartDashboard/", "/AdvantageKit/RealOutputs/", "/AdvantageKit/PowerDistribution/",
            "/AdvantageKit/SystemStats/", "/AdvantageKit/DriverStation/", "/AdvantageKit/Drive/",
            "/AdvantageKit/.schema/", "/.schema/", "/FMSInfo/", "/DriverStation/", "/PathPlanner/"]

YAGSL = "/SmartDashboard/swerve/"
YAGSL_MODULES = YAGSL + "modules/"
AK = C.AK
AKO = AK + "/RealOutputs/"
# FMSInfo/FMSControlData (2026): WPILib's control word (HAL_ControlWord) as bits.
CW_ENABLED, CW_AUTO, CW_TEST, CW_ESTOP, CW_FMS = 1, 2, 4, 8, 16
# /DriverStation/ControlWord (2027): a struct:ControlWord, one little-endian uint64 (allwpilib
# hal ControlWord.java and ControlWordStruct.java): bits 0-55 the op mode's hash, 56-57 the robot
# mode (0 unknown, 1 autonomous, 2 teleoperated, 3 utility: what 2026 called test), 58 enabled,
# 59 e-stop, 60 FMS attached, 61 Driver Station attached.
CONTROL_WORD = "/DriverStation/ControlWord"
CW27_MODE_SHIFT, CW27_ENABLED, CW27_ESTOP, CW27_FMS, CW27_DS = 56, 1 << 58, 1 << 59, 1 << 60, 1 << 61
CW27_MODES = {0: "UNKNOWN", 1: "AUTO", 2: "TELEOP", 3: "UTILITY"}
CANON = ("frontleft", "frontright", "backleft", "backright")
INCH = 0.0254


def control_word(v):
    """A 2027 /DriverStation/ControlWord as ``{"op_mode", "mode", "enabled", "estop", "fms", "ds"}``
    (``mode`` 0-3), from the struct decoded by its schema (a dict), its 8 raw bytes or the number;
    None for anything else."""
    if isinstance(v, dict):
        return {"op_mode": int(v.get("opModeHash") or 0), "mode": int(v.get("robotMode") or 0) & 3,
                "enabled": bool(v.get("enabled")), "estop": bool(v.get("eStop")),
                "fms": bool(v.get("fmsAttached")), "ds": bool(v.get("dsAttached"))}
    if isinstance(v, (bytes, bytearray)) and len(v) >= 8:
        v = int.from_bytes(bytes(v[:8]), "little")
    if not isinstance(v, int) or isinstance(v, bool):
        return None
    return {"op_mode": v & ((1 << 56) - 1), "mode": (v >> CW27_MODE_SHIFT) & 3, "enabled": bool(v & CW27_ENABLED),
            "estop": bool(v & CW27_ESTOP), "fms": bool(v & CW27_FMS), "ds": bool(v & CW27_DS)}


def mode_of_control_word(cw):
    """DISABLED, AUTO, TELEOP, UTILITY (2027's name for test), ESTOP or UNKNOWN."""
    if cw is None:
        return "UNKNOWN"
    if cw["estop"]:
        return "ESTOP"
    if not cw["enabled"]:
        return "DISABLED"
    return CW27_MODES[cw["mode"]]


class ReadOnly(RuntimeError):
    """An action that writes to the robot, asked of a read-only link."""

    code = "READ_ONLY"

    def __init__(self, what=""):
        super().__init__((what + ": " if what else "") + READ_ONLY)


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _canon_key(name):
    n = name.lower().replace(" ", "").replace("_", "")
    return (CANON.index(n), n) if n in CANON else (len(CANON), n)


class StandardLink(RobotLink):
    """A passive link: reads standard and AdvantageKit NetworkTables, writes nothing."""

    readonly = True
    asked = False       # decision 487: read-only because it was asked for, not because the library was missing

    def __init__(self, hosts=(), client_name="slothtune-readonly", inst=None, order=None):
        if ntcore is None:
            raise RuntimeError("pyntcore is not installed")
        self.hosts = list(hosts)
        if inst is None:
            self.inst = _call(ntcore.NetworkTableInstance, "create")
            _call(self.inst, "startClient4", client_name)
            _call(self.inst, "setServer", [(h, NT_PORT) for h in self.hosts])
        else:
            self.inst = inst   # adopted from a RobotLink that found no Sloth Tune library
        # Narrow on purpose: never "/" (a robot can publish thousands of topics).
        self._everything = ntcore.MultiSubscriber(self.inst, PREFIXES)
        self._pubs, self._subs, self._generic = {}, {}, {}
        self._lock = threading.Lock()
        self._hb_thread = None
        self._deadman = self._gui_deadman = False
        self.order = list(order or [])   # the project's module order, when the server knows it
        self.locations_in = None         # the project's module locations, inches, same order
        self.registry = structs.registry()
        self._schemas_seen = 0
        self._sources = (0.0, [])

    # ------------------------------------------------------------------ reading
    def library_there(self):
        """Decision 487: whether Sloth Tune's library is publishing now. A link made read-only because the
        library wasn't there reads this one topic of the library's (its protocol number), to say when the
        robot code has finished starting. Every other topic of the library's is still never read."""
        try:
            return RobotLink.get(self, "int", C.PROTOCOL) != 0
        except Exception:  # noqa: BLE001 - a link that is closing has nothing to say
            return False

    def get(self, kind, name, default=None):
        # Sloth Tune's own topics are never read here: a robot that has them is connected normally,
        # and forcing read-only on one must not mix its library's numbers in.
        if name.startswith(C.ROOT + "/"):
            return {"double": float("nan"), "int": 0, "bool": False, "str": "", "double[]": [],
                    "str[]": [], "bool[]": []}[kind] if default is None else default
        return super().get(kind, name, default)

    def _value(self, name):
        """(python value, server time in s) of a topic, or (None, None) when it isn't there. Struct
        values come back decoded; a struct with no schema yet, as None."""
        sub = self._generic.get(name)
        if sub is None:
            topic = _call(self.inst, "getTopic", name)
            if not topic.exists():
                return None, None
            sub = self._generic[name] = topic.genericSubscribe()
        v = sub.get()
        if not v.isValid():
            return None, None
        t = v.server_time() / 1e6
        if v.isRaw():
            typ = sub.getTopic().getTypeString()
            if not typ.startswith(structs.SCHEMA_PREFIX):
                return None, t
            self._load_schemas()
            try:
                return self.registry.decode(typ, v.getRaw()), t
            except structs.SchemaError:
                return None, t
        for is_, get in (("isDouble", "getDouble"), ("isFloat", "getFloat"), ("isInteger", "getInteger"),
                         ("isBoolean", "getBoolean"), ("isString", "getString"),
                         ("isDoubleArray", "getDoubleArray"), ("isFloatArray", "getFloatArray"),
                         ("isIntegerArray", "getIntegerArray"), ("isBooleanArray", "getBooleanArray"),
                         ("isStringArray", "getStringArray")):
            if getattr(v, is_)():
                x = getattr(v, get)()
                return (list(x) if isinstance(x, (list, tuple)) else x), t
        return None, t

    def val(self, name):
        return self._value(name)[0]

    def _raw(self, name):
        """A topic's raw bytes (a struct whose schema hasn't arrived), or None."""
        sub = self._generic.get(name)
        v = sub.get() if sub is not None else None
        return bytes(v.getRaw()) if v is not None and v.isValid() and v.isRaw() else None

    def control_word(self):
        """2027's /DriverStation/ControlWord, decoded (:func:`control_word`), or None."""
        v = self.val(CONTROL_WORD)
        return control_word(v if v is not None else self._raw(CONTROL_WORD))

    def _load_schemas(self):
        topics = list(_call(self.inst, "getTopics", "/.schema/")) + list(_call(self.inst, "getTopics", AK + "/.schema/"))
        if len(topics) == self._schemas_seen:
            return
        for tp in topics:
            name = tp.getName()
            sub = self._generic.get(name) or self._generic.setdefault(name, tp.genericSubscribe())
            v = sub.get()
            if v.isValid() and v.isRaw():
                self.registry.add_entry(name[len(AK):] if name.startswith(AK + "/") else name, v.getRaw())
        self._schemas_seen = len(topics)

    def _names_under(self, prefix):
        out = []
        for tp in _call(self.inst, "getTopics", prefix):
            rest = tp.getName()[len(prefix):]
            if "/" in rest and rest.split("/", 1)[0] not in out:
                out.append(rest.split("/", 1)[0])
        return out

    def sources(self):
        """What this robot publishes that the link reads: "YAGSL", "AdvantageKit", "PathPlanner",
        "FMSInfo". Looked up at most once a second."""
        at, found = self._sources
        if time.monotonic() - at < 1.0:
            return found
        found = []
        for word, prefix in (("YAGSL", YAGSL), ("AdvantageKit", AK + "/"), ("PathPlanner", "/PathPlanner/"),
                             ("FMSInfo", "/FMSInfo/"), ("ControlWord", CONTROL_WORD)):
            if list(_call(self.inst, "getTopics", prefix)):
                found.append(word)
        self._sources = (time.monotonic(), found)
        return found

    # ------------------------------------------------------------------ modules
    def module_names(self):
        """YAGSL's module names (its modules/<name> tables) in the drive's order: the project's
        order when its names match, else front-left, front-right, back-left, back-right. A robot
        without YAGSL's tables: the project's names, if as many as its module states, else module0.."""
        names = self._names_under(YAGSL_MODULES)
        if names:
            if self.order and sorted(self.order) == sorted(names):
                return list(self.order)
            return sorted(names, key=_canon_key)
        states = self._states("measured")
        n = len(states or [])
        if n and len(self.order) == n:
            return list(self.order)
        return [f"module{i}" for i in range(n)]

    def _states(self, which):
        """Module states as [(speed m/s, angle deg)], or None: AdvantageKit's struct first, then
        YAGSL's struct, then YAGSL's double array ([angle deg, speed] per module)."""
        ak = {"measured": ("SwerveStates/Measured",), "desired": ("SwerveStates/Setpoints", "SwerveStates/SetpointsOptimized")}
        ys = {"measured": "currentStates", "desired": "desiredStates"}
        for key in ak[which]:
            s = self.val(AKO + key)
            if isinstance(s, list) and s:
                return [(m["speed"] if "speed" in m else m["velocity"], math.degrees(m["angle"]["value"])) for m in s]
        s = self.val(YAGSL + "advantagescope/" + ys[which])
        if isinstance(s, list) and s:
            return [(m["speed"] if "speed" in m else m["velocity"], math.degrees(m["angle"]["value"])) for m in s]
        a = self.val(YAGSL + ("measuredStates" if which == "measured" else "desiredStates"))
        if isinstance(a, list) and len(a) >= 2:
            return [(a[2 * i + 1], a[2 * i]) for i in range(len(a) // 2)]
        return None

    def _per_module(self, names, key):
        out = []
        for n in names:
            x = self.val(YAGSL_MODULES + n + "/" + key)
            if x is None:
                return []
            out.append(float(x))
        return out

    def _motor_numbers(self, names, kind, key, template_key):
        """One number per module from AdvantageKit: Sloth Tune's Motors/<name> drive|steer/<key>, or
        AdvantageKit's swerve template's Drive/Module<i>/<template_key>; [] unless every module has it."""
        out = []
        for i, n in enumerate(names):
            x = self.val(f"{AKO}Motors/{n} {kind}/{key}")
            if x is None:
                x = self.val(f"{AK}/Drive/Module{i}/{template_key}")
            if not _finite(x):
                return []
            out.append(float(x))
        return out

    # ------------------------------------------------------------------ RobotLink's reads
    def wait_connected(self, timeout=6.0):
        end = time.time() + timeout
        while time.time() < end:
            if self.is_connected() and self.sources():
                return True
            time.sleep(0.05)
        return self.is_connected()

    def has_harness(self):
        return False

    def robot_info(self):
        names = self.module_names()
        locs = self.val(YAGSL + "wheelLocation")
        if isinstance(locs, list) and len(locs) == 2 * len(names) and names:
            locations = [[locs[2 * i] * INCH, locs[2 * i + 1] * INCH] for i in range(len(names))]
        elif self.locations_in and len(self.locations_in) == len(names):
            locations = [[x * INCH, y * INCH] for x, y in self.locations_in]
        else:
            locations = []
        team = self.val(AK + "/SystemStats/TeamNumber")
        return {"protocol": 0, "boot_id": 0, "name": "", "image": "", "wpilib": "",
                "modules": names, "locations": locations,
                "max_module_speed": self.val(YAGSL + "maxSpeed"), "steer_feedback": "",
                "startup_report": [], "address": self.connected_to(),
                "team": team, "readonly": True, "source": self.sources()}

    def mode(self):
        """DISABLED, AUTO, TELEOP, TEST or ESTOP, from AdvantageKit's DriverStation inputs or WPILib's
        FMSInfo control word (2026); from 2027's /DriverStation/ControlWord, UTILITY where 2026 said
        TEST. "UNKNOWN" without any."""
        en = self.val(AK + "/DriverStation/Enabled")
        if en is not None:
            if self.val(AK + "/DriverStation/EmergencyStop"):
                return "ESTOP"
            if not en:
                return "DISABLED"
            # AdvantageKit 2027's name for utility mode isn't published yet: "Utility" is a guess.
            return "AUTO" if self.val(AK + "/DriverStation/Autonomous") else \
                "TEST" if self.val(AK + "/DriverStation/Test") else \
                "UTILITY" if self.val(AK + "/DriverStation/Utility") else "TELEOP"
        cw = self.val("/FMSInfo/FMSControlData")
        if not isinstance(cw, int):
            return mode_of_control_word(self.control_word())
        if cw & CW_ESTOP:
            return "ESTOP"
        if not cw & CW_ENABLED:
            return "DISABLED"
        return "AUTO" if cw & CW_AUTO else "TEST" if cw & CW_TEST else "TELEOP"

    def fms_attached(self):
        x = self.val(AK + "/DriverStation/FMSAttached")
        if x is not None:
            return bool(x)
        cw = self.val("/FMSInfo/FMSControlData")
        if isinstance(cw, int):
            return bool(cw & CW_FMS)
        word = self.control_word()
        return word["fms"] if word else None

    def pose(self):
        """[x m, y m, heading deg]: AdvantageKit's odometry, else YAGSL's field (POSE verbosity), else []."""
        p = self.val(AKO + "Odometry/Robot")
        if isinstance(p, dict):
            return [p["translation"]["x"], p["translation"]["y"], math.degrees(p["rotation"]["value"])]
        f = self.val("/SmartDashboard/Field/Robot")
        if isinstance(f, list) and len(f) >= 3:
            return [float(f[0]), float(f[1]), float(f[2])]
        return []

    def heading(self, pose=None):
        """The gyro's heading in degrees, counter-clockwise positive: YAGSL's robotRotation, Sloth Tune's
        AdvantageKit yaw, the AdvantageKit template's gyro, else the pose's heading; None without one."""
        for name in (YAGSL + "robotRotation", AKO + "Drive/GyroYawDeg"):
            x = self.val(name)
            if _finite(x):
                return float(x)
        g = self.val(AK + "/Drive/Gyro/YawPosition")
        if isinstance(g, dict):
            return math.degrees(g["value"])
        pose = self.pose() if pose is None else pose
        return pose[2] if pose else None

    def live(self):
        names = self.module_names()
        n = len(names)
        out = {k: [] for k in C.LIVE_MODULE_ARRAYS}
        stamp = []
        if self._names_under(YAGSL_MODULES):
            for key, topic in (("steer", "Adjusted Absolute Encoder"), ("steer_sp", "Angle Setpoint"),
                               ("steer_motor", "Raw Angle Encoder"), ("steer_raw", "Raw Absolute Encoder"),
                               ("v", "Raw Drive Velocity"), ("v_sp", "Speed Setpoint"), ("pos", "Raw Drive Encoder")):
                out[key] = self._per_module(names, topic)
            issue = []
            for nm in names:
                x = self.val(YAGSL_MODULES + nm + "/Absolute Encoder Read Issue")
                issue.append(1.0 if x else 0.0)
            out["abs_issue"] = issue
            if names:
                stamp.append(self._value(YAGSL_MODULES + names[0] + "/Raw Drive Velocity")[1])
        measured, desired = self._states("measured"), self._states("desired")
        if not out["steer"] and measured and len(measured) == n:
            out["steer"] = [a for _, a in measured]
            out["v"] = [s for s, _ in measured]
        if not out["steer_sp"] and desired and len(desired) == n:
            out["steer_sp"] = [a for _, a in desired]
            out["v_sp"] = [s for s, _ in desired]
        for key, kind, ak, tmpl in (("drive_volts", "drive", "AppliedVolts", "DriveAppliedVolts"),
                                    ("steer_volts", "steer", "AppliedVolts", "TurnAppliedVolts"),
                                    ("drive_amps", "drive", "Amps", "DriveCurrentAmps"),
                                    ("steer_amps", "steer", "Amps", "TurnCurrentAmps"),
                                    ("drive_temp", "drive", "TempC", "DriveTempCelsius"),
                                    ("steer_temp", "steer", "TempC", "TurnTempCelsius")):
            out[key] = self._motor_numbers(names, kind, ak, tmpl)
        for name in (AKO + "SwerveStates/Measured", YAGSL + "measuredStates", "/FMSInfo/FMSControlData", CONTROL_WORD):
            stamp.append(self._value(name)[1])
        stamp = [t for t in stamp if _finite(t) and t > 0]
        pose = self.pose()
        heading = self.heading(pose)                      # the robot's own words, before any turn
        if self.pose_in and pose:
            pose = self.pose_in(pose)                     # decision 388: a 2027 robot's pose, in our frame
        bus = self.val(AK + "/SystemStats/BatteryVoltage")
        pdh_v = self.val(AK + "/PowerDistribution/Voltage")
        out.update({
            "faults": [], "gyro": [], "gyro_details": {}, "heading": heading,
            "gyro_numbers": [], "accel": [], "pose": pose, "vision_pose": [], "vision_counts": [],
            "vision_last_reject": "",
            "bus": bus if _finite(bus) else pdh_v if _finite(pdh_v) else None,
            "mode": self.mode(), "fms": self.fms_attached(),
            "t": max(stamp) if stamp else None,
            "motors": self.motors()["motors"], "can": [],
            "pdh": {"currents": self.val(AK + "/PowerDistribution/ChannelCurrent") or [], "voltage": pdh_v},
            "battery": bus if _finite(bus) else None, "battery_id": None, "battery_rest": None,
            "battery_options": [], "watch": [],
            "readonly": True, "source": self.sources(),
        })
        return out

    def motors(self):
        """Sloth Tune's AdvantageKit motor table (Motors/<name>/...), when the robot logs one."""
        rows = []
        for name in self._names_under(AKO + "Motors/"):
            b = f"{AKO}Motors/{name}/"
            g = lambda k: self.val(b + k)  # noqa: E731
            present = g("Present")
            rows.append({"name": name, "kind": None, "stage": g("Stage"), "cause": None, "flags": g("Flags"),
                         "history": None, "controller": None, "code_controller": None, "firmware": None,
                         "settings": {}, "heat_pct": g("HeatPct"), "rpm": g("Rpm"), "temp": g("TempC"),
                         "amps": g("Amps"), "limit": g("LimitA"), "base_limit": None, "stall_s": None,
                         "override_s": None, "present": None if present is None else (1.0 if present else 0.0),
                         "dropouts": g("Dropouts"), "resets": g("Resets"), "brownouts": g("Brownouts"),
                         "bus_volts": g("BusVolts"), "can_id": None, "duty": None})
        return {"guard_on": False, "motors": rows, "report": [], "events": []}

    def environment(self):
        return {"active": "UNSET", "requested": "UNSET", "apriltags": False, "vision_available": False,
                "vision_in_use": False, "space_forward": 0.0, "space_side": 0.0, "speed_cap": 1.0}

    def status(self):
        return {"seq": 0, "test": "", "state": "IDLE", "message": "", "progress": 0.0, "deadman_held": False}

    def gains(self):
        return {}

    def watch(self):
        return []

    def test_live(self):
        return {"names": [], "rows": []}

    def sightings(self):
        return []

    def pieces(self):
        return []

    def holds(self):
        return []

    def systems(self):
        return []

    def leds(self):
        return []

    # ------------------------------------------------------------------ nothing is written
    def put(self, kind, name, value):
        raise ReadOnly("Writing " + name)

    def put_retained(self, kind, name, value):
        raise ReadOnly("Writing " + name)

    def start_heartbeat(self, gate=None):
        raise ReadOnly("The deadman's heartbeat")

    def stop_heartbeat(self):
        pass   # there is none

    def set_gui_deadman(self, held):
        if held:
            raise ReadOnly("Hold to run")

    def set_environment(self, *a, **k):
        raise ReadOnly("Telling the robot where it is")

    def run_test(self, test, *a, **k):
        raise ReadOnly(f"The {test} test")

    def abort(self):
        return True, "Nothing is running: this link is read-only."

    def stop(self):
        return True, "Nothing is running: this link is read-only."

    def gyro_command(self, action, seconds=None):
        raise ReadOnly("The gyro's commands")

    def set_gains(self, *a, **k):
        raise ReadOnly("Changing gains")

    def set_system_gains(self, *a, **k):
        raise ReadOnly("Changing a mechanism's gains")

    def set_battery(self, *a, **k):
        raise ReadOnly("Picking the battery")

    def override_motors(self, *a, **k):
        raise ReadOnly("Overriding the motor guard")

    def clear_sticky(self, *a, **k):
        raise ReadOnly("Clearing sticky faults")

    def sim_enable(self, on):
        raise ReadOnly("Enabling the simulator")


# The page's actions that write to the robot: refused up front on a read-only link.
ROBOT_WRITES = frozenset({
    "/api/test", "/api/env", "/api/gyro/command", "/api/gains", "/api/motors/clear-sticky",
    "/api/motors/override", "/api/systems/gains", "/api/battery/pick", "/api/controllers/robot",
    "/api/newfield/sweep", "/api/sim", "/api/deadman", "/api/autotune/start", "/api/autotune/continue",
    "/api/systems/autotune/start", "/api/systems/autotune/continue", "/api/leds/try",
})


def is_readonly(link):
    return bool(getattr(link, "readonly", False))


def why(link):
    """Decision 487: what a read-only link says of itself, "" for a link that isn't read-only. Asked for:
    that. The library has started since it connected (the robot code was still starting): that, and that the
    app connects again (decision 538: server.Session.refit). Else the library isn't running, with the three reasons that can be."""
    if not is_readonly(link):
        return ""
    if getattr(link, "asked", False):
        return READ_ONLY_ASKED
    there = getattr(link, "library_there", None)
    return READ_ONLY_NOW if there and there() else READ_ONLY
