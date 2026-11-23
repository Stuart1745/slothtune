"""A read-only link to any robot, from the NetworkTables every robot publishes (decision 124).

Robot code without Sloth Tune's library publishes no /SlothTune topics, so the tool can run no test
on it, but it still publishes plenty to read: YAGSL's own telemetry (/SmartDashboard/swerve/, its
per-module encoders at HIGH verbosity), AdvantageKit's (/AdvantageKit/: the module states, odometry,
power distribution, battery, Driver Station), WPILib's /FMSInfo/, PathPlanner's /PathPlanner/ and
WPILib Alerts. :class:`StandardLink` reads those into the same dict :meth:`link.RobotLink.live`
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
import time

from . import contract as C
from . import structs
from .link import NT_PORT, RobotLink, _call, ntcore

READ_ONLY = ("Read-only: this robot code doesn't have Sloth Tune's library in it, so Sloth Tune can only "
             "watch it (Live, the robot's messages, Run diagnostics). Tests, gains, where the robot is, the "
             "battery pick and the deadman need the library: deploy the robot with it "
             "(py -3.12 tools/slothtune robot deploy --project <robot>).")

PREFIXES = ["/SmartDashboard/", "/AdvantageKit/RealOutputs/", "/AdvantageKit/PowerDistribution/",
            "/AdvantageKit/SystemStats/", "/AdvantageKit/DriverStation/", "/AdvantageKit/Drive/",
            "/AdvantageKit/.schema/", "/.schema/", "/FMSInfo/", "/PathPlanner/"]

YAGSL = "/SmartDashboard/swerve/"
YAGSL_MODULES = YAGSL + "modules/"
AK = C.AK
AKO = AK + "/RealOutputs/"
# FMSInfo/FMSControlData: WPILib's control word (HAL_ControlWord) as bits.
CW_ENABLED, CW_AUTO, CW_TEST, CW_ESTOP, CW_FMS = 1, 2, 4, 8, 16
CANON = ("frontleft", "frontright", "backleft", "backright")
INCH = 0.0254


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
        self._hb_thread = None
        self._deadman = self._gui_deadman = False
        self.order = list(order or [])   # the project's module order, when the server knows it
        self.locations_in = None         # the project's module locations, inches, same order
        self.registry = structs.registry()
        self._schemas_seen = 0
        self._sources = (0.0, [])

    # ------------------------------------------------------------------ reading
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
                             ("FMSInfo", "/FMSInfo/")):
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
                return [(m["speed"], math.degrees(m["angle"]["value"])) for m in s]
        s = self.val(YAGSL + "advantagescope/" + ys[which])
        if isinstance(s, list) and s:
            return [(m["speed"], math.degrees(m["angle"]["value"])) for m in s]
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
        FMSInfo control word; "UNKNOWN" without either."""
        en = self.val(AK + "/DriverStation/Enabled")
        if en is not None:
            if self.val(AK + "/DriverStation/EmergencyStop"):
                return "ESTOP"
            if not en:
                return "DISABLED"
            return "AUTO" if self.val(AK + "/DriverStation/Autonomous") else \
                "TEST" if self.val(AK + "/DriverStation/Test") else "TELEOP"
        cw = self.val("/FMSInfo/FMSControlData")
        if not isinstance(cw, int):
            return "UNKNOWN"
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
        return bool(cw & CW_FMS) if isinstance(cw, int) else None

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
        for name in (AKO + "SwerveStates/Measured", YAGSL + "measuredStates", "/FMSInfo/FMSControlData"):
            stamp.append(self._value(name)[1])
        stamp = [t for t in stamp if _finite(t) and t > 0]
        pose = self.pose()
        bus = self.val(AK + "/SystemStats/BatteryVoltage")
        pdh_v = self.val(AK + "/PowerDistribution/Voltage")
        out.update({
            "faults": [], "gyro": [], "gyro_details": {}, "heading": self.heading(pose),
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
