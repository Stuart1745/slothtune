"""The laptop's connection to the robot, over NetworkTables 4.

Everything that touches ``pyntcore`` lives in this file. Two reasons:

* pyntcore's method names change in 2027 (``getDefault`` becomes ``get_default`` and so on), so
  every call goes through :func:`_call`, which tries both spellings.
* the GUI, the command line and an AI agent all use this one class, so they all talk to the robot
  the same way.

The robot never trusts this end: it bounds every gain, enforces every safety rule, and needs a
boot id echoed on every command (see SlothTuneTopics.BOOT_ID). This class just makes those
rules easy to follow.
"""

from __future__ import annotations

import json
import math
import os
import re
import socket
import threading
import time
import uuid
from dataclasses import dataclass, field

from . import contract as C

try:  # pyntcore is only needed when talking to a robot; analysis and lint work without it.
    import ntcore  # type: ignore
except ImportError:  # pragma: no cover - exercised on machines without pyntcore
    ntcore = None


NT_PORT = 5810
NOT_PUBLISHED = "\u0000not published"  # a string topic's default that no robot sends
INSTALL_HINT = ("pyntcore is not installed. From the repository folder, run:  "
                "py -3.12 -m pip install -r tools/requirements.txt")


def _call(obj, camel, *args):
    """Calls ``obj.camelName(*args)`` or, on 2027 pyntcore, ``obj.camel_name(*args)``."""
    fn = getattr(obj, camel, None)
    if fn is None:
        snake = "".join("_" + c.lower() if c.isupper() else c for c in camel).lstrip("_")
        fn = getattr(obj, snake)
    return fn(*args)


def team_from_project(project_dir):
    """Team number from ``.wpilib/wpilib_preferences.json``, or None."""
    try:
        with open(os.path.join(project_dir, ".wpilib", "wpilib_preferences.json"), encoding="utf-8") as fh:
            return int(json.load(fh).get("teamNumber"))
    except (OSError, ValueError, TypeError):
        return None


def own_addresses():
    """This laptop's own IPv4 addresses: never a robot's."""
    try:
        return {ai[4][0] for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        return set()


def ds_team(public=None):
    """The team number this laptop's Driver Station is set to, or None: NI's (2026) ``FRC DS Data
    Storage.ini``, else the FIRST Driver Station's (2027) ``DriverStationSettings.json``. A Driver
    Station laptop is set up for the robot it drives, so this beats the robot code's own number."""
    base = os.path.join(public or os.environ.get("PUBLIC") or r"C:\Users\Public", "Documents")
    try:
        with open(os.path.join(base, "FRC", "FRC DS Data Storage.ini"), encoding="utf-8", errors="replace") as fh:
            m = re.search(r'(?im)^\s*team\s*_?number\s*=\s*"?(\d+)', fh.read())
        if m and int(m.group(1)) > 0:
            return int(m.group(1))
    except OSError:
        pass
    try:
        with open(os.path.join(base, "FIRSTDriverStation", "DriverStationSettings.json"), encoding="utf-8") as fh:
            t = int(str(json.load(fh).get("TeamNumber") or "0").strip())
        return t if t > 0 else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def network_teams(own=None):
    """Teams whose robot network this laptop has an address on (10.TE.AM.5, or .20 to .219 from a
    radio or the field). Team 1 (10.0.1.x) is a radio on its factory setting, never a robot."""
    out = []
    for ip in sorted(own_addresses() if own is None else own):
        m = re.fullmatch(r"10\.(\d+)\.(\d+)\.(\d+)", ip)
        if not m or int(m.group(2)) >= 100:
            continue
        last, team = int(m.group(3)), int(m.group(1)) * 100 + int(m.group(2))
        if team > 1 and (last == 5 or 20 <= last <= 219) and team not in out:
            out.append(team)
    return out


def robot_teams(project_team=None, ds=None, own=None):
    """Every team the robot could be, best first (12-10: Stuart's Driver Station laptop on Peashooter
    looked for team 9990, the Black team project's number, and never found the robot at 10.17.45.2;
    this laptop's own Driver Station was set to 9990 too): the team of the robot network this laptop
    is on (the robot it can actually reach), the Driver Station's, then the robot code's. ``ds``
    False skips reading the Driver Station (tests)."""
    out = []
    for t in [*network_teams(own), ds_team() if ds is None else (ds or None), project_team]:
        if t and int(t) > 0 and int(t) not in out:
            out.append(int(t))
    return out


def candidate_hosts(team=None, host=None, sim=False, own=None):
    """Addresses to try, best first. ``team`` is one team number or a list of them, best first
    (:func:`robot_teams`): every one's 10.TE.AM.2 comes before any mDNS name.

    A literal address beats mDNS: with a robot NIC and a VPN both up, mDNS answers from whichever
    interface replies first. Covers the roboRIO (2026) and SystemCore (2027): SystemCore keeps
    10.TE.AM.2 but its hostname is always ``robot`` and it adds its own USB and Wi-Fi addresses.
    Any of those that is this laptop's own is skipped: Windows' Hyper-V switch takes 172.26.0.1 too,
    and with the simulator running there "the robot" would quietly be the simulator.
    """
    if host:
        return [host]
    if sim:
        return ["127.0.0.1"]
    hosts = []
    teams = [int(t) for t in (team if isinstance(team, (list, tuple)) else [team]) if t]
    hosts += [f"10.{t // 100}.{t % 100}.2" for t in teams]
    hosts += [f"roborio-{t}-frc.local" for t in teams]
    hosts += ["172.22.11.2", "robot.local", "172.26.0.1", "172.27.0.1", "172.30.0.1"]
    mine = own_addresses() if own is None else set(own)
    return [h for h in hosts if h not in mine]


def motor_settings(text):
    """A controller's settings as the robot publishes them, ``"kP=0.01;idle=brake"``, as a dict:
    numbers as floats, the rest as text. Empty for none."""
    out = {}
    for part in (text or "").split(";"):
        k, _, v = part.partition("=")
        if not k or not v:
            continue
        try:
            out[k] = float(v)
        except ValueError:
            out[k] = v
    return out


def parse_model(text):
    """Decision 296: a system's model as the robot loaded it from slothtune.json, from its
    ``"kS=0.12;kV=1.9|2026-12-10"``: ``{"values": {"kS": 0.12, ...}, "measured": "2026-12-10"}``, or None
    (none saved, or robot code from before decision 296)."""
    body, _, when = (text or "").partition("|")
    values = {}
    for part in body.split(";"):
        k, _, v = part.partition("=")
        try:
            values[k.strip()] = float(v)
        except ValueError:
            continue
    return {"values": values, "measured": when} if values else None


def parse_tables(text):
    """Decision 456: the saved tables a system loaded from slothtune.json, from its
    ``"hold|measured|33|Lift|41.20;limits|Lift|310.00"``: ``{"hold": {"source", "points", "with", "sum"},
    "limits": {"with", "sum"}}`` with only the ones it loaded, so ``{}`` when it loaded none. None when
    the robot doesn't say (robot code from before decision 456): not the same as none loaded."""
    if text is None:
        return None

    def number(fields, i, kind):
        try:
            return kind(fields[i])
        except (IndexError, ValueError):
            return None
    out = {}
    for part in str(text).split(";"):
        f = part.split("|")
        if f[0] == "hold" and len(f) >= 4:
            out["hold"] = {"source": f[1], "points": number(f, 2, int), "with": f[3], "sum": number(f, 4, float)}
        elif f[0] == "limits" and len(f) >= 2:
            out["limits"] = {"with": f[1], "sum": number(f, 2, float)}
    return out


@dataclass
class TestResult:
    """What came back from one test run."""

    test: str
    module: str
    args: dict
    accepted: bool
    message: str
    outcome: str = ""
    seq: int = 0
    channels: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    robot: dict = field(default_factory=dict)
    env: str = ""
    started: float = field(default_factory=time.time)
    battery: str = ""

    @property
    def ok(self):
        return self.accepted and self.outcome == "DONE"

    def to_json(self):
        return {
            "test": self.test, "module": self.module, "args": self.args,
            "accepted": self.accepted, "message": self.message, "outcome": self.outcome,
            "seq": self.seq, "meta": self.meta, "notes": self.notes, "robot": self.robot,
            "env": self.env, "started": self.started, "channels": self.channels,
            "battery": self.battery,
        }

    @staticmethod
    def from_json(d):
        return TestResult(
            test=d["test"], module=d.get("module", "ALL"), args=d.get("args", {}),
            accepted=d.get("accepted", True), message=d.get("message", ""),
            outcome=d.get("outcome", ""), seq=d.get("seq", 0), channels=d.get("channels", {}),
            meta=d.get("meta", {}), notes=d.get("notes", []), robot=d.get("robot", {}),
            env=d.get("env", ""), started=d.get("started", 0.0), battery=d.get("battery", ""))


class RobotLink:
    """One connection to one robot (or the simulator)."""

    readonly = False   # standardnt.StandardLink, for robot code without Sloth Tune's library, is True
    _closed = False

    def __init__(self, hosts, client_name="slothtune"):
        if ntcore is None:
            raise RuntimeError(INSTALL_HINT)
        self.hosts = list(hosts)
        self.inst = _call(ntcore.NetworkTableInstance, "create")
        _call(self.inst, "startClient4", client_name)
        _call(self.inst, "setServer", [(h, NT_PORT) for h in self.hosts])
        # A new NT4 subscriber reads its default until the server's first value arrives. Subscribing
        # to the whole /SlothTune tree up front keeps every value cached here, so the first read of
        # any topic is the robot's value, not a stale default.
        self._everything = ntcore.MultiSubscriber(
            self.inst, [C.ROOT + "/", C.AK + "/PowerDistribution/", C.AK + "/SystemStats/", "/SmartDashboard/"])
        self._pubs = {}
        self._subs = {}
        self._hb_value = 0.0
        self._hb_stop = threading.Event()
        self._hb_thread = None
        self._gate = None  # the heartbeat's "still watching?" check; see start_heartbeat
        self._deadman = False
        self._gui_deadman = False
        # Decision 593: this laptop's own name on the robot, new each time. A test listens to the heartbeat
        # and Hold to run of the laptop that started it, not to any laptop's.
        self.laptop = uuid.uuid4().hex[:12]
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ plumbing
    def _topic(self, kind, name):
        getter = {"double": "getDoubleTopic", "int": "getIntegerTopic", "bool": "getBooleanTopic",
                  "str": "getStringTopic", "double[]": "getDoubleArrayTopic",
                  "str[]": "getStringArrayTopic", "bool[]": "getBooleanArrayTopic"}[kind]
        return _call(self.inst, getter, name)

    def _pub(self, kind, name):
        key = (kind, name)
        if key not in self._pubs:
            self._pubs[key] = _call(self._topic(kind, name), "publish")
        return self._pubs[key]

    def _sub(self, kind, name, default):
        key = (kind, name)
        if key not in self._subs:
            self._subs[key] = _call(self._topic(kind, name), "subscribe", default)
        return self._subs[key]

    def get(self, kind, name, default=None):
        defaults = {"double": float("nan"), "int": 0, "bool": False, "str": "", "double[]": [],
                    "str[]": [], "bool[]": []}
        d = defaults[kind] if default is None else default
        if self._closed:
            return d
        return _call(self._sub(kind, name, d), "get")

    def says(self, kind, name):
        """Whether the robot publishes this at all: an older library, or none, leaves things out."""
        return not self._closed and bool(_call(self._topic(kind, name), "exists"))

    def put(self, kind, name, value):
        with self._lock:
            if not self._closed:      # its number may be the next robot's connection by now
                _call(self._pub(kind, name), "set", value)

    def flush(self):
        if not self._closed:
            _call(self.inst, "flush")

    def close(self):
        """Ends the connection. A closed link reads defaults and writes nothing.

        Decision 531: ntcore gives the next connection this one's number, and its readers the same numbers
        too. A reader left for Python to free later then ended the new connection's reader of the same
        number: it read 0 from then on, and the robot refused every test as one "sent to an earlier run of
        the robot program". So every reader and writer is closed here, while the numbers are still ours.
        """
        if self._closed:
            return
        self.stop_heartbeat()
        try:
            _call(self.inst, "stopClient")
        except Exception:  # noqa: BLE001 - closing must never raise
            pass
        with self._lock:
            self._closed = True
        held = [*self._subs.values(), *self._pubs.values(), *getattr(self, "_generic", {}).values(), self._everything]
        for h in held:
            try:
                h.close()
            except Exception:  # noqa: BLE001
                pass
        # ntcore keeps at most 16 instances in a process; one never destroyed stays counted, so a
        # page that connected 16 times could never connect again.
        try:
            if self._hb_thread and self._hb_thread.is_alive():
                self._hb_thread.join(0.5)
            ntcore.NetworkTableInstance.destroy(self.inst)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ connection
    def is_connected(self):
        return not self._closed and bool(_call(self.inst, "isConnected"))

    def wait_connected(self, timeout=6.0):
        end = time.time() + timeout
        while time.time() < end:
            if self.is_connected() and self.get("int", C.BOOT_ID) != 0:
                return True
            time.sleep(0.05)
        return self.is_connected()

    def connected_to(self):
        try:
            conns = _call(self.inst, "getConnections")
            return conns[0].remote_ip if conns else ""
        except Exception:  # noqa: BLE001
            return ""

    def has_harness(self):
        return self.get("int", C.PROTOCOL) != 0

    def robot_info(self):
        names = list(self.get("str[]", C.MODULE_NAMES))
        locs = list(self.get("double[]", C.MODULE_LOCATIONS))
        return {
            "protocol": self.get("int", C.PROTOCOL),
            "boot_id": self.get("int", C.BOOT_ID),
            "name": self.get("str", C.ROBOT_NAME),
            "image": self.get("str", C.ROBOT_IMAGE),
            "wpilib": self.get("str", C.ROBOT_WPILIB),
            "modules": names,
            "locations": [locs[2 * i:2 * i + 2] for i in range(len(locs) // 2)],
            "max_module_speed": self.get("double", C.MAX_MODULE_SPEED),
            "steer_feedback": self.get("str", C.STEER_FEEDBACK),
            "startup_report": list(self.get("str[]", C.STARTUP_REPORT)),
            "address": self.connected_to(),
        }

    # ------------------------------------------------------------------ heartbeat and deadman
    def start_heartbeat(self, gate=None):
        """Tells the robot a laptop is watching. Motion tests stop within half a second of this ending.

        ``gate``, if given, is asked before every beat. The GUI passes "has the browser checked in
        within the last half second", so closing the browser tab stops a running test even though
        this process keeps running.
        """
        # Review 12-02: only a caller that brings a gate replaces it. run_test() calls this with none, and
        # wiping the GUI's "browser still here" gate there kept the heartbeat (and a held deadman) alive
        # after the tab closed.
        if gate is not None:
            self._gate = gate
        if self._hb_thread and self._hb_thread.is_alive():
            return
        self._hb_started = time.time()

        def beat():
            while not self._hb_stop.wait(0.05):
                alive = self._gate() if self._gate else True
                if alive:
                    self._hb_value += 1
                    self.put("double", C.CLIENT_HEARTBEAT, self._hb_value)
                    self.put("double", f"{C.CLIENT}{self.laptop}/Heartbeat", self._hb_value)
                # Only the GUI publishes the deadman: a command-line client publishing "not held"
                # on the same topic made the robot read the GUI's Hold to run as released.
                if self._gui_deadman:
                    self.put("bool", C.CLIENT_DEADMAN, self._deadman and alive)
                    self.put("bool", f"{C.CLIENT}{self.laptop}/Deadman", self._deadman and alive)
                self.flush()

        self._hb_stop.clear()
        self._hb_thread = threading.Thread(target=beat, name="slothtune-heartbeat", daemon=True)
        self._hb_thread.start()

    def wait_heartbeat_established(self, seconds=0.3):
        """The robot refuses motion tests until it has seen a heartbeat; give it time to see one."""
        started = getattr(self, "_hb_started", None)
        if started is not None:
            time.sleep(max(0.0, started + seconds - time.time()))

    def stop_heartbeat(self):
        self._hb_stop.set()
        self._deadman = False

    def set_gui_deadman(self, held):
        """Only the GUI calls this, while its Hold to run button is held."""
        self._gui_deadman = True
        self._deadman = bool(held)

    # ------------------------------------------------------------------ environment
    def put_retained(self, kind, name, value):
        """Publishes a value the robot must keep after this program exits. NT4 drops a topic when its
        last publisher goes away, so a one-shot command line (``env --mode BLOCKS``) would set the
        environment and lose it the moment it closed; a retained topic keeps its last value until
        the robot restarts."""
        with self._lock:
            _call(self._pub(kind, name), "set", value)
            # After publishing: the server ignores the property on a topic nobody has published.
            _call(self._topic(kind, name), "setRetained", True)

    def set_environment(self, mode=None, apriltags=None, space_forward=None, space_side=None,
                        speed_cap=None):
        if mode is not None:
            if mode.upper() not in C.ENVIRONMENTS:
                raise ValueError(f"environment must be one of {', '.join(C.ENVIRONMENTS)}")
            self.put_retained("str", C.ENV_MODE, mode.upper())
        if apriltags is not None:
            self.put_retained("bool", C.ENV_APRILTAGS, bool(apriltags))
        if space_forward is not None:
            self.put_retained("double", C.ENV_SPACE_FORWARD, float(space_forward))
        if space_side is not None:
            self.put_retained("double", C.ENV_SPACE_SIDE, float(space_side))
        if speed_cap is not None:
            self.put_retained("double", C.ENV_SPEED_CAP, float(speed_cap))
        self.flush()

    def environment(self):
        return {
            "active": self.get("str", C.ENV_ACTIVE) or "UNSET",
            "requested": self.get("str", C.ENV_MODE) or "UNSET",
            "apriltags": self.get("bool", C.ENV_APRILTAGS),
            "vision_available": self.get("bool", C.ENV_VISION_AVAILABLE),
            "vision_in_use": self.get("bool", C.ENV_VISION_IN_USE),
            "space_forward": self.get("double", C.ENV_SPACE_FORWARD, 0.0),
            "space_side": self.get("double", C.ENV_SPACE_SIDE, 0.0),
            "speed_cap": self.get("double", C.ENV_SPEED_CAP, 1.0),
        }

    def radio(self):
        """Decision 320: the robot radio as the roboRIO last found it (``{"connected", "status"}``), or None
        before the robot has asked (the simulator never does)."""
        unset = "\x01unset"
        status = self.get("str", C.RADIO_STATUS, unset)
        if status == unset:
            return None
        return {"connected": bool(self.get("bool", C.RADIO_CONNECTED)), "status": status}

    # ------------------------------------------------------------------ live telemetry
    pose_in = None      # server._pose_reader: a 2027 robot's pose into Sloth Tune's frame

    def _pose(self, p):
        p = list(p or [])
        return self.pose_in(p) if self.pose_in and p else p

    def live(self):
        from . import wiring
        out = {k: list(self.get("double[]", t)) for k, t in C.LIVE_MODULE_ARRAYS.items()}
        out.update({
            "faults": list(self.get("str[]", C.LIVE_FAULTS)),
            "abs_encoder": list(self.get("str[]", C.LIVE_ABS_ENCODER)),
            "gyro": list(self.get("str[]", C.LIVE_GYRO)),
            "gyro_details": dict(x.split("=", 1) for x in self.get("str[]", C.LIVE_GYRO_DETAILS) if "=" in x),
            "heading": self.get("double", C.LIVE_HEADING_DEG),
            "gyro_numbers": list(self.get("double[]", C.LIVE_GYRO_NUMBERS)),
            "accel": list(self.get("double[]", C.LIVE_ACCEL)),
            # Decision 388: a 2027 robot's poses, turned into the frame every page here uses.
            "pose": self._pose(self.get("double[]", C.LIVE_POSE)),
            "vision_pose": self._pose(self.get("double[]", C.LIVE_VISION_POSE)),
            "vision_counts": list(self.get("double[]", C.LIVE_VISION_COUNTS)),
            "vision_last_reject": self.get("str", C.LIVE_VISION_LAST_REJECT),
            "bus": self.get("double", C.LIVE_BUS_VOLTS),
            "mode": self.get("str", C.LIVE_ROBOT_MODE) or "UNKNOWN",
            "fms": self.get("bool", C.LIVE_FMS_ATTACHED),
            "t": self.get("double", C.LIVE_TIMESTAMP),
            "motors": self.motors()["motors"],
            "can": list(self.get("double[]", C.WIRING_CAN)),
            "can_buses": wiring.can_buses(self.get("double[]", C.WIRING_CAN_BUSES)),
            "pdh": {"currents": list(self.get("double[]", C.AK_PDH_CURRENTS)),
                    "voltage": self.get("double", C.AK_PDH_VOLTAGE)},
            "battery": self.get("double", C.AK_BATTERY),
            "battery_id": self.get("str", C.BATTERY_ID),
            "battery_rest": self.get("double", C.BATTERY_REST_VOLTS),
            # Decision 340: None from robot code that doesn't say (before the fresh check).
            "battery_fresh": self._fresh(),
            "battery_options": list(self.get("str[]", C.BATTERY_OPTIONS)),
            "watch": self.watch(),
            # Decisions 430, 431, 434: each SPARK's faults by name, and the roboRIO's and the PDH's own
            # health; empty or None from robot code without them.
            "sticky": self.sticky(),
            "health": self.health(),
            # Decisions 428, 429: the robot's CAN listener as it sends it (canheard.state reads them);
            # empty with the listener off.
            "can_heard": list(self.get("double[]", C.CAN_HEARD) or []),
            "can_quiet": list(self.get("double[]", C.CAN_QUIET) or []),
        })
        return out

    def _fresh(self):
        """The robot's fresh-battery verdict ("fresh", why not, or "" not read yet), or None from robot
        code that doesn't publish one."""
        v = self.get("str", C.BATTERY_FRESH, NOT_PUBLISHED)
        return None if v == NOT_PUBLISHED else v

    def watch(self):
        """The robot's own checks (ModuleWatch), as :func:`monitor.robot_checks` reads them; empty
        from robot code that doesn't run them."""
        from . import monitor

        return monitor.robot_checks(list(self.get("str[]", C.WATCH_RULES)), list(self.get("str[]", C.WATCH_WHO)),
                                    list(self.get("double[]", C.WATCH_VALUES)))

    def test_live(self):
        """A running test's newest rows: ``{"names": [...], "rows": [[t, ...], ...]}`` (time first)."""
        names = list(self.get("str[]", C.STATUS_LIVE_NAMES))
        flat = list(self.get("double[]", C.STATUS_LIVE_ROWS))
        n = len(names)
        rows = [flat[i:i + n] for i in range(0, len(flat) - n + 1, n)] if n else []
        return {"names": names, "rows": rows}

    def alerts(self):
        """The robot's WPILib Alerts showing now, every group: ``[(level, text), ...]``. A group is a
        table under /SmartDashboard whose ".type" is "Alerts", with string arrays of errors and
        warnings (infos are left out)."""
        out = []
        try:
            topics = _call(self.inst, "getTopics", "/SmartDashboard/")
        except Exception:  # noqa: BLE001 - no topics yet
            return out
        for t in topics:
            name = _call(t, "getName")
            for suffix, level in (("/errors", "error"), ("/warnings", "warning")):
                if name.endswith(suffix) and self.get("str", name[: -len(suffix)] + "/.type") == "Alerts":
                    out.extend((level, str(x)) for x in self.get("str[]", name))
        return out

    def set_battery(self, battery_id, timeout=5.0):
        """Picks which battery is in, as the dashboard's drop-down does, and waits for the robot to
        take it. The robot clears a pick that arrives in the first seconds after a client connects
        (it may be a dashboard putting back the battery from before a swap), so a pick made right
        after connecting is sent again once that window has passed. True if the robot took it."""
        bid = str(battery_id)
        start = time.time()
        resent = False
        self.put("str", C.BATTERY_SELECTED, bid)
        self.flush()
        while time.time() - start < timeout:
            if self.get("str", C.BATTERY_ID) == bid:
                return True
            if not resent and time.time() - start > 3.3:
                # Our last value is still this id; go through "" so the robot sees a change.
                self.put("str", C.BATTERY_SELECTED, "")
                self.flush()
                time.sleep(0.05)
                self.put("str", C.BATTERY_SELECTED, bid)
                self.flush()
                resent = True
            time.sleep(0.05)
        return False

    def sightings(self):
        """The tags in each camera's newest frame, as dicts (see ``camcal``)."""
        flat = list(self.get("double[]", C.LIVE_VISION_SIGHTINGS))
        cams = list(self.get("str[]", C.LIVE_VISION_SIGHTING_CAMERAS))
        out = []
        for i in range(len(flat) // 10):
            v = flat[10 * i:10 * i + 10]
            out.append({"camera": cams[i] if i < len(cams) else "", "tag": int(v[0]), "x": v[1], "y": v[2],
                        "z": v[3], "qw": v[4], "qx": v[5], "qy": v[6], "qz": v[7], "ambiguity": v[8],
                        "t": v[9]})
        return out

    def status(self):
        return {
            "seq": self.get("int", C.STATUS_SEQ),
            "test": self.get("str", C.STATUS_TEST),
            "state": self.get("str", C.STATUS_STATE) or "IDLE",
            "message": self.get("str", C.STATUS_MESSAGE),
            "progress": self.get("double", C.STATUS_PROGRESS, 0.0),
            "deadman_held": self.get("bool", C.STATUS_DEADMAN_HELD),
        }

    def laptops(self):
        """Decision 593: the address of each Sloth Tune on the robot now, this one's included."""
        return [x.rsplit(" ", 1)[-1] for x in self.get("str[]", C.STATUS_LAPTOPS) or []]

    def _others_beats(self):
        out = {}
        for tp in _call(self.inst, "getTopics", C.CLIENT):
            parts = str(_call(tp, "getName"))[len(C.CLIENT):].split("/")
            if len(parts) == 2 and parts[1] == "Heartbeat" and parts[0] != self.laptop:
                out[parts[0]] = self.get("double", f"{C.CLIENT}{parts[0]}/Heartbeat", 0.0)
        return out

    def another_is_here(self, seconds=0.5):
        """Decision 594: whether another laptop's page is open on this robot now: its own heartbeat moves.
        Quick when there is none, the usual case."""
        first, end = self._others_beats(), time.time() + seconds
        while first and time.time() < end:
            time.sleep(0.05)
            if any(k in first and v != first[k] for k, v in self._others_beats().items()):
                return True
        return False

    # ------------------------------------------------------------------ tests
    def _send(self, test, module="ALL", args=None):
        args = dict(args or {})
        keys = [str(k) for k in args]
        values = [float(args[k]) for k in args]
        seq = int(time.time() * 1000) % (2 ** 52)
        self.put("str[]", C.CMD_ARG_KEYS, keys)
        self.put("double[]", C.CMD_ARG_VALUES, values)
        self.put("str", C.CMD_TEST, test)
        self.put("str", C.CMD_MODULE, module or "ALL")
        self.put("int", C.CMD_BOOT_ID, self.get("int", C.BOOT_ID))
        self.put("str", C.CMD_LAPTOP, f"{self.laptop}:{seq}")
        self.flush()
        time.sleep(0.05)  # let the arguments land before the sequence number that triggers them
        self.put("int", C.CMD_SEQ, seq)
        self.flush()
        return seq

    NO_ANSWER = "No answer from the robot. Is robot code running with SlothTune installed?"

    def _wait_ack(self, seq, timeout=3.0):
        end = time.time() + timeout
        while time.time() < end:
            if self.get("int", C.ACK_SEQ) == seq:
                return self.get("bool", C.ACK_ACCEPTED), self.get("str", C.ACK_MESSAGE)
            # Decision 177: its status already names this command: it took it, and the ack is late or
            # lost on the way (a busy Wi-Fi link). Read as a refusal, the robot ran a test nobody watched.
            if self.get("int", C.STATUS_SEQ) == seq:
                return True, ""
            time.sleep(0.02)
        return False, self.NO_ANSWER

    def run_test(self, test, module="ALL", args=None, timeout=None, on_status=None):
        """Runs one test and blocks until its data is back.

        ``on_status`` is called with each status dict while waiting, which is how the GUI shows
        "hold the deadman" and progress, and how the CLI prints them.
        """
        self.start_heartbeat()
        self.wait_heartbeat_established()
        env = self.environment()["active"]
        seq = self._send(test, module, args)
        accepted, msg = self._wait_ack(seq)
        if not accepted and msg == self.NO_ANSWER:
            # Decision 177: no answer is not a no. The command may still reach the robot and start a
            # test nobody is watching: ABORT it now, and stop it again if it shows up in the next 2 s.
            self.abort()
            end = time.time() + 2.0
            while time.time() < end:
                if seq in (self.get("int", C.ACK_SEQ), self.get("int", C.STATUS_SEQ)):
                    self.abort()
                    msg = "The robot answered late, after the laptop had given up: ABORT sent, nothing runs. Run it again."
                    break
                time.sleep(0.05)
            else:
                msg += " ABORT sent, in case the command reaches it late."
        result = TestResult(test=test, module=module or "ALL", args=dict(args or {}),
                            accepted=accepted, message=msg, seq=seq, robot=self.robot_info(),
                            env=env, battery=self.get("str", C.BATTERY_ID))
        if not accepted:
            return result
        deadline = time.time() + (timeout or 180)
        last = None
        ran = False  # the robot reported RUNNING for this test: it may have recorded something
        while time.time() < deadline:
            st = self.status()
            if st["seq"] == seq:
                if on_status and st != last:
                    on_status(st)
                last = st
                ran = ran or st["state"] == "RUNNING"
                if st["state"] in ("DONE", "ABORTED"):
                    result.message = st["message"]
                    result.outcome = st["state"]
                    break
            time.sleep(0.05)
        else:
            self.abort()
            result.outcome = "ABORTED"
            result.message = "Timed out waiting for the robot; abort sent."
            return result
        # Results follow the status; wait for the data to land. A test stopped before it ever ran
        # (ABORT or "gave up" while WAITING) recorded nothing: waiting 5 s for data that never comes
        # kept the laptop "running" and refused the next test (decision 153). Half a second is
        # still left for a status that skipped past RUNNING between two polls.
        end = time.time() + (5 if ran or result.outcome != "ABORTED" else 0.5)
        while time.time() < end and self.get("int", C.RESULT_SEQ) != seq:
            time.sleep(0.05)
        if self.get("int", C.RESULT_SEQ) != seq:
            result.notes.append("The robot ended before any data was recorded.")
            return result
        time.sleep(0.15)
        names = list(self.get("str[]", C.RESULT_CHANNELS))
        result.channels = {n: list(self.get("double[]", C.RESULT_DATA + n)) for n in names}
        keys = list(self.get("str[]", C.RESULT_META_KEYS))
        vals = list(self.get("double[]", C.RESULT_META_VALUES))
        result.meta = dict(zip(keys, vals))
        result.notes = list(self.get("str[]", C.RESULT_NOTES))
        result.outcome = self.get("str", C.RESULT_OUTCOME) or result.outcome
        lengths = {len(v) for v in result.channels.values()}
        if len(lengths) > 1:
            result.notes.append("Channels arrived with different lengths; trimmed to the shortest.")
            n = min(lengths)
            result.channels = {k: v[:n] for k, v in result.channels.items()}
        return result

    def abort(self):
        self.put("int", C.CLIENT_ABORT_SEQ, int(time.time() * 1000) % (2 ** 52))
        self.flush()

    def stop(self):
        seq = self._send("stop")
        return self._wait_ack(seq)

    def gyro_command(self, action, seconds=None):
        """The gyro's own commands: calibrate, identify (blink its light), identify_stop, clear_faults.
        Returns (accepted, message)."""
        seq = self._send("gyro_" + action, "ALL", {"seconds": seconds} if seconds else None)
        return self._wait_ack(seq)

    # ------------------------------------------------------------------ gains
    def gains(self):
        """Every gain the robot is actually running, from its echo."""
        out = {}
        for key in list(C.GAIN_SPECS) + self._ff_keys() + self._pod_keys():
            out[key] = self.get("double", C.GAINS_APPLIED + key)
        return out

    def _pod_keys(self):
        return [C.pod_key(m, loop, k) for m in self.get("str[]", C.MODULE_NAMES) for loop in C.POD_LOOPS for k in C.PID_KEYS]

    def _ff_keys(self):
        return [f"FF/{m}/{k}" for m in self.get("str[]", C.MODULE_NAMES) for k in C.FF_SPECS]

    def set_gains(self, values, timeout=3.0, reason=""):
        """Applies several gains together. Returns (status text, gains now running). ``reason`` (a
        short sentence) goes into the robot's match log with the change."""
        self.put("str", C.GAINS_REASON, str(reason or "")[:200])
        # Decision 178: the whole set, the rest as the robot runs them now. The robot applies every box,
        # and after a robot restart this laptop's NetworkTables client sends its last values again: a
        # gain tried before the restart then rode along with the next change of any other gain.
        full = {k: v for k, v in self.gains().items() if isinstance(v, (int, float)) and math.isfinite(v)}
        full.update(values)
        for key, value in full.items():
            self.put("double", C.GAINS + key, float(value))
        self.put("int", C.GAINS_BOOT_ID, self.get("int", C.BOOT_ID))
        self.flush()
        time.sleep(0.05)
        seq = int(time.time() * 1000) % (2 ** 52)
        self.put("int", C.GAINS_APPLY_SEQ, seq)
        self.flush()
        end = time.time() + timeout
        while time.time() < end:
            if self.get("int", C.GAINS_APPLIED_SEQ) == seq:
                time.sleep(0.1)
                return self.get("str", C.GAINS_APPLY_STATUS), self.gains()
            time.sleep(0.02)
        return "No answer from the robot about the gain change.", self.gains()

    # ------------------------------------------------------------------ systems
    def pieces(self):
        """Game-piece current sensors: ``[{"index", "name", "motor", "mode", "system", "amps",
        "detected", "has_piece", "threshold"}]``."""
        names = list(self.get("str[]", C.PIECE_NAMES))
        info = list(self.get("str[]", C.PIECE_INFO))
        v = list(self.get("double[]", C.PIECE_VALUES))
        out = []
        for i, n in enumerate(names):
            motor, mode, system = ((info[i] if i < len(info) else "") + "||").split("|")[:3]
            x = v[4 * i:4 * i + 4] + [float("nan")] * 4
            out.append({"index": i, "name": n, "motor": motor, "mode": mode, "system": system, "amps": x[0],
                        "detected": x[1] > 0.5, "has_piece": x[2] > 0.5, "threshold": x[3]})
        return out

    def holds(self):
        """Holds: ``[{"index", "motor", "amps", "duty", "on", "tuned"}]``."""
        names = list(self.get("str[]", C.HOLD_NAMES))
        v = list(self.get("double[]", C.HOLD_VALUES))
        return [{"index": i, "motor": n, "amps": (v + [0] * 4 * (i + 1))[4 * i], "duty": (v + [0] * 4 * (i + 1))[4 * i + 1],
                 "on": (v + [0] * 4 * (i + 1))[4 * i + 2] > 0.5, "tuned": (v + [0] * 4 * (i + 1))[4 * i + 3] > 0.5}
                for i, n in enumerate(names)]

    def systems(self):
        """Every mechanism the robot code registered (TunableSystem), with its live state, limits
        and gains: ``[{"index", "name", "kind", "units", "motors", "position", "velocity", "goal",
        "min", "max", "max_velocity", "max_accel", "limits_from", "gains": {name: {value, min, max}},
        "tables" (decision 456: the saved tables the robot loaded, :func:`parse_tables`; None when its library doesn't say),
        "control", "homed"}]``: ``control`` is the mode its code runs its SPARK in ("Position", "Velocity", ...);
        ``homed`` whether its limits fit this boot's readings (robot code from before homing says nothing,
        read as homed: that code doesn't ask)."""
        from .systems import control_name
        names = list(self.get("str[]", C.SYSTEMS_NAMES))
        col = lambda t: list(self.get("str[]", t))
        num = lambda t: list(self.get("double[]", t))
        kinds, units, motors, frm = col(C.SYSTEMS_KINDS), col(C.SYSTEMS_UNITS), col(C.SYSTEMS_MOTORS), col(C.SYSTEMS_LIMITS_FROM)
        control = col(C.SYSTEMS_CONTROL)
        models = col(C.SYSTEMS_MODEL)
        tabs = col(C.SYSTEMS_TABLES)
        homed = list(self.get("bool[]", C.SYSTEMS_HOMED))
        pos, vel, goal, lim = num(C.SYSTEMS_POSITION), num(C.SYSTEMS_VELOCITY), num(C.SYSTEMS_GOAL), num(C.SYSTEMS_LIMITS)
        at = lambda xs, i, d=None: xs[i] if i < len(xs) else d
        gains = {}
        for entry in col(C.SYSTEMS_GAIN_NAMES):
            key, _, rng = entry.partition("|")
            lo, _, hi = rng.partition("|")
            sysname, _, g = key.partition("/")
            gains.setdefault(sysname, {})[g] = {"value": self.get("double", C.SYSTEMS_GAINS_APPLIED + key),
                                                "min": float(lo or "nan"), "max": float(hi or "nan")}
        out = []
        for i, n in enumerate(names):
            out.append({"index": i, "name": n, "kind": at(kinds, i, ""), "units": at(units, i, ""),
                        "motors": [m for m in (at(motors, i, "") or "").split(",") if m],
                        "position": at(pos, i), "velocity": at(vel, i), "goal": at(goal, i),
                        "min": at(lim, 4 * i), "max": at(lim, 4 * i + 1), "max_velocity": at(lim, 4 * i + 2),
                        "max_accel": at(lim, 4 * i + 3), "limits_from": at(frm, i, ""), "gains": gains.get(n, {}),
                        "control": control_name(at(control, i, "")), "homed": bool(at(homed, i, True)),
                        "model": parse_model(at(models, i, "")), "tables": parse_tables(at(tabs, i))})
        return out

    def set_system_gains(self, values, timeout=3.0):
        """Applies systems' gains together, ``{"Shooter/kV": 0.002}``. Returns the robot's sentence."""
        for key, value in values.items():
            self.put("double", C.SYSTEMS_GAINS + key, float(value))
        self.put("int", C.SYSTEMS_APPLY_BOOT_ID, self.get("int", C.BOOT_ID))
        self.flush()
        time.sleep(0.05)
        seq = int(time.time() * 1000) % (2 ** 52)
        self.put("int", C.SYSTEMS_APPLY_SEQ, seq)
        self.flush()
        end = time.time() + timeout
        while time.time() < end:
            if self.get("int", C.SYSTEMS_APPLIED_SEQ) == seq:
                time.sleep(0.1)
                return self.get("str", C.SYSTEMS_APPLY_STATUS)
            time.sleep(0.02)
        return "No answer from the robot about the gain change."

    # ------------------------------------------------------------------ motor guard
    def motors(self):
        """Every watched motor as a dict, with the guard's startup report and recent events."""
        cols = {k: list(self.get("str[]", t)) for k, t in C.MOTOR_STRINGS.items()}
        cols.update({k: list(self.get("double[]", t)) for k, t in C.MOTOR_NUMBERS.items()})
        rows = [{k: (v[i] if i < len(v) else None) for k, v in cols.items()}
                for i in range(len(cols["name"]))]
        for r in rows:
            r["settings"] = motor_settings(r.get("settings"))
        return {
            "guard_on": bool(self.get("bool", C.MOTORS_GUARD_ON, True)),
            "motors": rows,
            "report": list(self.get("str[]", C.MOTORS_REPORT)),
            "events": list(self.get("str[]", C.MOTORS_EVENTS)),
            "brownout": self.brownout(),
        }

    def sticky(self):
        """Decision 431: every watched SPARK's faults and warnings by name, the remembered ones too
        (health.sticky); empty from robot code without them."""
        from . import health

        return health.sticky(self.get("str[]", C.MOTORS_STICKY))

    def health(self):
        """Decisions 430 and 434: the roboRIO's own numbers and the PDH's faults (health.rio,
        health.pdh), each None from robot code without it."""
        from . import health

        return {"rio": health.rio(self.get("double[]", C.HEALTH_RIO)), "pdh": health.pdh(self.get("str[]", C.HEALTH_PDH))}

    def brownout(self):
        """Decision 341: the brownout guard as the robot reports it; None from robot code without it."""
        mode = self.get("str", C.BROWNOUT_MODE, "")
        if not mode:
            return None
        state = list(self.get("double[]", C.BROWNOUT_STATE))
        out = {k: (state[i] if i < len(state) else None) for i, k in enumerate(C.BROWNOUT_STATE_KEYS)}
        out.update(mode=mode, settings=self.get("str", C.BROWNOUT_SETTINGS, ""),
                   now=self.get("str", C.BROWNOUT_NOW, ""), last=self.get("str", C.BROWNOUT_LAST, ""))
        return out

    def override_motors(self, name="ALL", seconds=C.MAX_OVERRIDE_S, timeout=3.0):
        """Holds heat shutoffs at half current for a while (0 cancels). Returns the robot's answer."""
        self.put("str", C.MOTORS_OVERRIDE_NAME, name)
        self.put("double", C.MOTORS_OVERRIDE_SECONDS, float(seconds))
        self.put("int", C.MOTORS_OVERRIDE_BOOT_ID, self.get("int", C.BOOT_ID))
        self.flush()
        time.sleep(0.05)
        seq = int(time.time() * 1000) % (2 ** 52)
        self.put("int", C.MOTORS_OVERRIDE_SEQ, seq)
        self.flush()
        end = time.time() + timeout
        while time.time() < end:
            if self.get("int", C.MOTORS_OVERRIDE_ACK_SEQ) == seq:
                return self.get("str", C.MOTORS_OVERRIDE_ACK_MESSAGE)
            time.sleep(0.02)
        return "No answer from the robot about the override."

    def clear_sticky(self, timeout=3.0):
        """Clears every sticky fault on the robot: each controller's, the gyro's, and the guard's
        counts of drop-outs, reboots and low supply. Returns the robot's answer."""
        self.put("int", C.MOTORS_CLEAR_BOOT_ID, self.get("int", C.BOOT_ID))
        self.flush()
        time.sleep(0.05)
        seq = int(time.time() * 1000) % (2 ** 52)
        self.put("int", C.MOTORS_CLEAR_SEQ, seq)
        self.flush()
        end = time.time() + timeout
        while time.time() < end:
            if self.get("int", C.MOTORS_CLEAR_ACK_SEQ) == seq:
                return self.get("str", C.MOTORS_CLEAR_ACK_MESSAGE)
            time.sleep(0.02)
        return "No answer from the robot about clearing the sticky faults."

    # ------------------------------------------------------------------ robot numbers (decision 308)
    def robot_numbers(self, wait=2.0):
        """``(where, text)``: the file the robot keeps its physical numbers in ("" from robot code
        without the library's RobotNumbers), and the file as the robot has it ("" for none yet).
        Just after connecting the robot's values may still be on their way: waits up to ``wait``."""
        end = time.time() + wait
        where = self.get("str", C.NUMBERS_WHERE)
        while not where and time.time() < end:
            time.sleep(0.05)
            where = self.get("str", C.NUMBERS_WHERE)
        return where, self.get("str", C.NUMBERS_JSON)

    def save_robot_numbers(self, text, timeout=5.0):
        """Sends the robot its new numbers file and waits for it to be written. ``(ok, message)``."""
        self.put("str", C.NUMBERS_WRITE, text)
        self.put("int", C.NUMBERS_WRITE_BOOT_ID, self.get("int", C.BOOT_ID))
        self.flush()
        time.sleep(0.05)
        seq = int(time.time() * 1000) % (2 ** 52)
        self.put("int", C.NUMBERS_WRITE_SEQ, seq)
        self.flush()
        end = time.time() + timeout
        while time.time() < end:
            if self.get("int", C.NUMBERS_ACK_SEQ) == seq:
                msg = self.get("str", C.NUMBERS_ACK_MESSAGE)
                return self.get("str", C.NUMBERS_JSON) == text, msg
            time.sleep(0.02)
        return False, "No answer from the robot about its numbers."

    # ------------------------------------------------------------------ LED controllers
    def leds(self):
        """The LED devices the robot code registered (LedBoard.java): ``[{"name", "kind", "info",
        "code", "shown", "reported", "try_left"}]``, ``code`` what the code asks for, ``shown`` what is
        sent now, in each kind's words (leds.describe names and draws them), and ``reported`` what the
        device says back about itself (``ok|words`` / ``bad|words``; empty when it can't, or from robot
        code older than the topic)."""
        names = list(self.get("str[]", C.LEDS_NAMES))
        col = lambda t: list(self.get("str[]", t)) + [""] * len(names)
        kinds, info, code, shown = col(C.LEDS_KINDS), col(C.LEDS_INFO), col(C.LEDS_CODE), col(C.LEDS_SHOWN)
        reported = col(C.LEDS_REPORTED)
        left = list(self.get("double[]", C.LEDS_TRY_LEFT)) + [0.0] * len(names)
        return [{"name": n, "kind": kinds[i], "info": info[i], "code": code[i], "shown": shown[i],
                 "reported": reported[i], "try_left": left[i]} for i, n in enumerate(names)]

    def try_led(self, name, pattern, seconds, timeout=3.0):
        """Shows ``pattern`` on one LED device for ``seconds``, then the robot hands it back to the
        team's code; an empty pattern hands it back now. Returns the robot's answer."""
        self.put("int", C.LEDS_TRY_BOOT_ID, self.get("int", C.BOOT_ID))
        self.put("str", C.LEDS_TRY_NAME, str(name))
        self.put("str", C.LEDS_TRY_PATTERN, str(pattern))
        self.put("double", C.LEDS_TRY_SECONDS, float(seconds))
        self.flush()
        time.sleep(0.05)
        seq = int(time.time() * 1000) % (2 ** 52)
        self.put("int", C.LEDS_TRY_SEQ, seq)
        self.flush()
        end = time.time() + timeout
        while time.time() < end:
            if self.get("int", C.LEDS_TRY_ACK_SEQ) == seq:
                return self.get("str", C.LEDS_TRY_ACK_MESSAGE)
            time.sleep(0.02)
        return "No answer from the robot about the LED try."

    # ------------------------------------------------------------------ simulation
    def sim_enable(self, on):
        self.put("bool", C.SIM_REQUEST_ENABLE, bool(on))
        self.flush()
