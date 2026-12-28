"""Reads, checks and edits a robot project's YAGSL configuration.

Three jobs:

* **load** a project: YAGSL's JSON, ``slothtune.json``, PathPlanner's settings, the vendordep
  versions, and the few things only the Java says (the max speed passed to YAGSL, CAN IDs).
* **lint** it: every finding says what is wrong, why it matters on the robot, and the exact edit.
* **edit** it surgically: only the value being changed is rewritten, so a student's git diff
  shows one changed line, not a reformatted file.

Physics here uses datasheet motor constants (the same ones WPILib's DCMotor uses) and is meant for
sanity checks: free speed, the current at which a wheel breaks traction, nominal kV.
"""

from __future__ import annotations

import difflib
import glob
import json
import math
import os
import re

from . import badfile, contract as C, keep
from .plant import MOTORS
from . import revspecs, settingcheck
from . import units as U
from . import wpiyear

G = 9.81
PP_DEFAULT_MASS = 74.088  # what a new PathPlanner project starts with
PP_DEFAULT_MOI = 6.883

# ---------------------------------------------------------------------------- the two YAGSL schemas
# YAGSL 2026.4.x reads the 2026 schema (imu, encoder, conversionFactors, currentLimit). YAGSL 2026.8
# and later - YAGSL 2027, for SystemCore - was rebuilt on YAMS with a new schema whose loader ignores
# keys it doesn't know: an old file loads without an error and silently drops every renamed field
# (https://yagsl.yassrobotics.com/upgrading-from-2026-to-2027). The tool reads either year into the
# same values - the 2026 names and units, the wheel diameter in inches as both years give it - and
# writes each file with its own year's names.
YAGSL_2026_MAX = (2026, 4, 99)      # the last YAGSL on the 2026 schema
YAGSL_SCHEMA_MAX = (2026, 12, 99)   # the newest schema read here: 2026.12.03 is YAGSL 2027's prerelease

# (file, the 2026 key, the 2027 key): top-level keys the 2027 schema renamed.
RENAMED = (("swervedrive", "imu", "gyro"), ("swervedrive", "invertedIMU", "gyroInvert"),
           ("module", "encoder", "absoluteEncoder"), ("module", "conversionFactors", "gearing"),
           ("physical", "conversionFactors", "gearing"), ("physical", "currentLimit", "statorCurrentLimit"))
# Keys 2027 dropped with nothing in their place ("pidf": inside drive and angle).
REMOVED_2027 = {"swervedrive": (), "module": ("useCosineCompensator",),
                "physical": ("rampRate", "optimalVoltage", "friction", "steerRotationalInertia", "robotMass",
                             "wheelGripCoefficientOfFriction", "conversionFactor"),
                "pidf": ("f", "iz", "output"), "controller": ()}
# Keys only 2027 has.
NEW_2027 = {"swervedrive": ("gyroAxis", "cosineCompensation"), "module": ("absoluteEncoderGearRatio",),
            "physical": (), "pidf": ("s", "v", "a"), "controller": ()}
# 2026 type names and the 2027 names that replaced them (the upgrade guide's hardware tables).
TYPE_2027 = {
    "motor": {"neo": "sparkmax_neo", "sparkmax": "sparkmax_neo", "neo550": "sparkmax_neo550",
              "sparkflex": "sparkflex_vortex"},
    "gyro": {"canandgyro": "canandgyro_can", "navx3": "navx3_can"},
    "encoder": {"attached": "revthroughbore_attached", "integrated": "revthroughbore_attached",
                "sparkflex_integrated": "revthroughbore_attached", "sparkflex_attached": "revthroughbore_attached",
                "thrifty_nova_rev": "revthroughbore_attached", "canandmag": "canandmag_attached",
                "canandcoder": "canandmag_attached", "sparkflex_canandmag": "canandmag_attached",
                "sparkflex_canandcoder": "canandmag_attached", "thrifty_nova_redux": "canandmag_attached",
                "canandcoder_can": "canandmag_can", "sparkmax_analog": "analog_attached",
                "sparkmax_analog5v": "analog5v_attached", "throughbore": "revthroughbore_dio",
                "rev_hex": "revthroughbore_dio", "dutycycle": "revthroughbore_dio", "thrifty": "thrifty_analog"},
}
# Going back: only the 2027 names 2026 never had.
TYPE_2026 = {"motor": {}, "gyro": {"canandgyro_can": "canandgyro", "navx3_can": "navx3"},
             "encoder": {"revthroughbore_attached": "attached", "canandmag_attached": "canandmag",
                         "analog_attached": "sparkmax_analog", "analog5v_attached": "sparkmax_analog5v"}}
# Gyros YAGSL 2027 can't build (no 2027 library, or no SPI on SystemCore).
GYROS_GONE_2027 = ("navx", "navx_spi", "navx_i2c", "navx_usb", "navx_mxp_serial", "adis16448", "adis16470",
                   "adxrs450", "analog")
GYRO_AXES = ("yaw", "pitch", "roll")
# Every type YAGSL 2027's config schema lists (config.yagsl.com/schemas, read 12-09): a type not here
# is one YAGSL doesn't know. Listed whole so a valid robot never gets a finding; Sloth Tune's advice
# stays REV.
TYPES_KNOWN_2027 = {
    "motor": {f"{c}_{m}" for c in ("sparkmax", "sparkflex", "nova", "talonfxs")
              for m in ("neo", "neo2", "neo550", "vortex", "pulsar", "minion")} | {"talonfx_krakenx44", "talonfx_krakenx44foc", "talonfx_krakenx60", "talonfx_krakenx60foc",
        "talonfx_falcon", "talonfx_falconfoc", "talonfx_falcon500", "talonfx_falcon500foc"},
    "encoder": {"revthroughbore_attached", "revthroughbore_dio", "splineencoder_can", "cancoder_can",
                "canandmag_attached", "canandmag_dio", "canandmag_can", "srxmag_attached", "srxmag_analog",
                "andymarkhexbore_attached", "andymarkhexbore_dio", "andymarkhexbore_analog", "andymarkhexbore_can",
                "thrifty_attached", "thrifty_analog", "analog5v_attached", "analog_attached", "dutycycle_attached"},
    "gyro": {"navx3_can", "navx3_usb", "pigeon2_can", "canandgyro_can", "systemcore_internal", "custom"},
}
YAGSL_SETUP_URL = "https://config.yagsl.com/beta"   # YAGSL's Guided Setup: builds a 2027 swerve folder
# 2027's closed loops output volts, from an error in the module's rotations (steering) or the wheel's
# rotations per second (drive), with kI and kD per second. The tool keeps the 2026 SPARK units: duty
# cycle at a nominal 12 V, per degree and per m/s, with kI and kD per 1 ms controller loop.
# (Decision 554: read from YAMS 2026.12.18's SparkWrapper.writeSparkPID and YAGSL's SwerveParser.)
PID_VOLTS = 12.0
SPARK_LOOP_S = 0.001


def pid_scale(loop, k, wheel_m):
    """2027 gain = 2026 gain x this, for ``k`` p, i or d; ``wheel_m`` the drive wheel's diameter, meters."""
    turn = 360.0 if loop == "angle" else math.pi * wheel_m
    return PID_VOLTS * turn * {"p": 1.0, "i": 1 / SPARK_LOOP_S, "d": SPARK_LOOP_S}[k]


def version_tuple(v):
    try:
        return tuple(int(x) for x in str(v or "").split(".")[:3])
    except ValueError:
        return ()


def yagsl_vendordep(vendordeps):
    """The YAGSL vendordep's version: named "YAGSL" in 2026, "YAGSL (Commands v2)" or v3 in 2027."""
    for name, v in sorted((vendordeps or {}).items()):
        if str(name).upper().startswith("YAGSL"):
            return str(v or "")
    return ""


def wpilib_year(path, project_year=None):
    """The WPILib year a project builds with: .wpilib's projectYear ("2026", "2027_alpha7"), else
    settings.gradle's frcYear (2026) or wpilibYear (2027). None when neither says."""
    m = re.match(r"(\d{4})", str(project_year or ""))
    if m:
        return int(m.group(1))
    try:
        with open(os.path.join(path, "settings.gradle"), encoding="utf-8", errors="replace") as fh:
            m = re.search(r"\b(?:frcYear|wpilibYear)\s*=\s*['\"](\d{4})", fh.read())
    except OSError:
        return None
    return int(m.group(1)) if m else None


def can_port(canbus):
    """YAGSL 2027's bus for a device's ``canbus``: 0-4 for SystemCore's can_s0-can_s4 ("", null or
    missing is can_s0), 5-24 for a Motioncore's can_d0-can_d19, None for a name passed to the vendor.
    Any other number raises ValueError: YAGSL refuses it for every vendor."""
    if canbus is None or isinstance(canbus, bool):
        return 0
    t = str(canbus).strip()
    if t == "":
        return 0
    if re.fullmatch(r"-?\d+(\.0+)?", t):
        n = int(float(t))
        if 0 <= n <= 24:
            return n
        raise ValueError(f"canbus \"{t}\" isn't a bus: use \"\" or \"0\" to \"4\" for SystemCore's can_s0 to can_s4")
    m = re.fullmatch(r"CAN_([SD])(\d+)", t.upper())
    if m and m.group(1) == "S" and int(m.group(2)) <= 4:
        return int(m.group(2))
    if m and m.group(1) == "D" and int(m.group(2)) <= 19:
        return 5 + int(m.group(2))
    return None


def bus_name(port):
    """``can_s0`` for 0, ``can_d0`` for 5 (a Motioncore's first bus)."""
    return f"can_s{port}" if 0 <= port <= 4 else f"can_d{port - 5}"


def motor_kind(yagsl_type):
    t = (yagsl_type or "").lower()
    if "neo550" in t or "neo_550" in t:
        return "neo550"
    if "vortex" in t or t == "sparkflex":   # 2026's "sparkflex" is a SPARK Flex with a Vortex
        return "vortex"
    if "kraken" in t:
        return "krakenx60"
    if "falcon" in t or "talonfx" in t:
        return "falcon500"
    if "neo" in t or t in ("sparkmax", "sparkmax_brushless"):
        return "neo"
    return None


def free_speed_mps(kind, gear, wheel_d_in):
    rpm = MOTORS[kind][3]
    return rpm / 60.0 / gear * math.pi * wheel_d_in * 0.0254


def traction_current(kind, gear, wheel_d_in, mass_kg, mu):
    """Per-motor current at which one wheel's push equals what the carpet can hold."""
    stall_t, stall_i, free_i, _ = MOTORS[kind]
    kt = stall_t / stall_i
    r = wheel_d_in * 0.0254 / 2
    force = mu * mass_kg * G / 4
    return force * r / gear / kt + free_i


def wheel_force(kind, gear, wheel_d_in, amps):
    stall_t, stall_i, free_i, _ = MOTORS[kind]
    return max(0.0, amps - free_i) * stall_t / stall_i * gear / (wheel_d_in * 0.0254 / 2)


# ---------------------------------------------------------------------------- surgical JSON edits


class _Spans:
    """Finds where each value sits in a JSON text, by path, so it can be replaced in place."""

    def __init__(self, text):
        self.s = text
        self.i = 0
        self.spans = {}

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def value(self, path):
        self.ws()
        start = self.i
        c = self.s[self.i]
        if c == "{":
            self.i += 1
            self.ws()
            if self.s[self.i] == "}":
                self.i += 1
            else:
                while True:
                    self.ws()
                    key = self.string()
                    self.ws()
                    assert self.s[self.i] == ":"
                    self.i += 1
                    self.value(path + (key,))
                    self.ws()
                    if self.s[self.i] == ",":
                        self.i += 1
                        continue
                    assert self.s[self.i] == "}"
                    self.i += 1
                    break
        elif c == "[":
            self.i += 1
            self.ws()
            if self.s[self.i] == "]":
                self.i += 1
            else:
                k = 0
                while True:
                    self.value(path + (k,))
                    k += 1
                    self.ws()
                    if self.s[self.i] == ",":
                        self.i += 1
                        continue
                    assert self.s[self.i] == "]"
                    self.i += 1
                    break
        elif c == '"':
            self.string()
        else:
            while self.i < len(self.s) and self.s[self.i] not in ",}] \t\r\n":
                self.i += 1
        self.spans[path] = (start, self.i)

    def string(self):
        assert self.s[self.i] == '"'
        j = self.i + 1
        while self.s[j] != '"':
            j += 2 if self.s[j] == "\\" else 1
        out = json.loads(self.s[self.i:j + 1])
        self.i = j + 1
        return out


def _fmt(value):
    """JSON text for a value, numbers kept short: 263.0 -> 263, 0.050600 -> 0.0506. Six digits, not six
    decimals: a kI of 0.0000015 must not be saved as 0.000002, or a smaller one as 0 (decision 554)."""
    if isinstance(value, float) and not isinstance(value, bool):
        return f"{value:.6g}" if abs(value) > 1e-12 else "0"
    return json.dumps(value)


def json_set(text, path, value):
    """Returns ``text`` with the value at ``path`` replaced, everything else byte-identical.

    A key that does not exist yet is inserted into the deepest object that does, so adding the
    first measured feedforward to an empty ``"driveFeedforward": {}`` changes only those lines.
    Objects that have to be made on the way down (the first mechanism in a file with no ``"systems"``)
    are laid out one member a line when the object they go in is, so what is saved beside them later
    adds a line each and the file stays readable in a diff.
    """
    path = tuple(path)
    sp = _Spans(text)
    sp.value(())
    if path in sp.spans:
        a, b = sp.spans[path]
        return text[:a] + _fmt(value) + text[b:]
    # Deepest existing ancestor that is an object.
    depth = len(path) - 1
    while depth > 0 and path[:depth] not in sp.spans:
        depth -= 1
    parent = path[:depth]
    a, b = sp.spans[parent]
    if text[a] != "{":
        raise ValueError(f"cannot add {path}: {parent} is not an object")
    missing = path[depth:]
    node = value
    for k in reversed(missing[1:]):
        node = {k: node}
    member_value = node
    inner = text[a + 1:b - 1]
    rendered = json.dumps(member_value) if not isinstance(member_value, float) else _fmt(member_value)
    member = f'"{missing[0]}": {rendered}'
    line = k = text.rfind("\n", 0, a) + 1
    while text[k] in " \t":
        k += 1
    own = text[line:k]                      # the indent of the line the object opens on

    def spread(indent, step):
        """The member with each new object on the way down opened over lines; the value itself is one line."""
        leaf = json.dumps(value) if not isinstance(value, float) else _fmt(value)
        for i in range(len(missing) - 1, 0, -1):
            leaf = "{\n" + indent + step * i + f'"{missing[i]}": ' + leaf + "\n" + indent + step * (i - 1) + "}"
        return f'"{missing[0]}": {leaf}'
    if inner.strip() == "":
        if len(missing) > 1 and "\n" in text:
            step = "\t" if own.startswith("\t") else "  "
            return text[:a] + "{\n" + own + step + spread(own + step, step) + "\n" + own + "}" + text[b:]
        return text[:a] + "{ " + member + " }" + text[b:]
    # Add after the last existing member, matching how the object is already laid out.
    last_member_end = b - 1
    while text[last_member_end - 1] in " \t\r\n":
        last_member_end -= 1
    if "\n" in inner:
        first_nl = text.index("\n", a)
        indent = ""
        k = first_nl + 1
        while text[k] in " \t":
            indent += text[k]
            k += 1
        if len(missing) > 1:
            step = indent[len(own):] if indent.startswith(own) and len(indent) > len(own) else "  "
            member = spread(indent, step)
        return text[:last_member_end] + ",\n" + indent + member + text[last_member_end:]
    return text[:last_member_end] + ", " + member + text[last_member_end:]


def diff(old, new, name):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        fromfile=f"a/{name}", tofile=f"b/{name}"))


# ---------------------------------------------------------------------------- loading


class Project:
    """One robot project folder, e.g. ``Peashooter``."""

    # Defaults for a Project made without __init__ (tests build one from a few files): no vendordep or
    # WPILib year, so the files' own keys say which YAGSL year it is.
    lib_year = wpilib_year = None
    module_files = ()

    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.name = os.path.basename(self.path.rstrip("\\/"))
        self.swerve = os.path.join(self.path, "src", "main", "deploy", "swerve")
        if not os.path.isdir(self.swerve):
            raise FileNotFoundError(f"{self.swerve} not found: is {path} a robot project?")
        self.files = {}
        self.data = {}
        self._load("swervedrive.json")
        if os.path.exists(os.path.join(self.swerve, "controllerproperties.json")):
            self._load("controllerproperties.json")   # 2026 only: 2027 has no such file
        self._load("modules/physicalproperties.json")
        self._load("modules/pidfproperties.json")
        mods = self.data["swervedrive.json"].get("modules")
        self.module_files = [m for m in mods if isinstance(m, str)] if isinstance(mods, list) else []
        for mf in self.module_files:
            self._load("modules/" + mf)
        if os.path.exists(os.path.join(self.swerve, "slothtune.json")):
            self._load("slothtune.json")
        else:
            self.data["slothtune.json"] = {}
        self.pathplanner = self._read_json(os.path.join(self.path, "src", "main", "deploy",
                                                        "pathplanner", "settings.json"))
        self.java = {}
        for f in glob.glob(os.path.join(self.path, "src", "main", "java", "**", "*.java"),
                           recursive=True):
            with open(f, encoding="utf-8", errors="replace") as fh:
                self.java[os.path.relpath(f, self.path)] = fh.read()
        self.vendordeps = {}
        for f in glob.glob(os.path.join(self.path, "vendordeps", "*.json")):
            d = self._read_json(f) or {}
            self.vendordeps[d.get("name", os.path.basename(f))] = d.get("version", "?")
        prefs = self._read_json(os.path.join(self.path, ".wpilib", "wpilib_preferences.json")) or {}
        self.team = prefs.get("teamNumber")
        # "2026", or a 2027 alpha's "2027_alpha7"; else settings.gradle's or GradleRIO's (wpiyear).
        self.year = prefs.get("projectYear") or wpiyear.of_project(self.path)
        self.wpilib_year = wpilib_year(self.path, self.year)
        # The YAGSL the robot code builds with says which schema the robot reads; WPILib's year when
        # there is no YAGSL vendordep. None: neither says, and the files' own keys decide.
        v = version_tuple(yagsl_vendordep(self.vendordeps))
        self.lib_year = ((2026 if v <= YAGSL_2026_MAX else 2027) if v else
                         (2027 if self.wpilib_year >= 2027 else 2026) if self.wpilib_year else None)
        self._shape()

    @staticmethod
    def _read_json(path):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    # Decision 585: what each file has to hold for the robot's numbers to be worked out, and what each
    # setting is when it is there. (path, "group", "number", "above 0" or "word", needed). A path part with "|" is
    # the 2026 name and the 2027 one.
    SHAPE = {
        "swervedrive.json": ((("imu|gyro",), "group", False),),
        "modules/physicalproperties.json": (
            (("conversionFactors|gearing", "drive", "gearRatio"), "above 0", True),
            (("conversionFactors|gearing", "drive", "diameter"), "above 0", True),
            (("conversionFactors|gearing", "angle", "gearRatio"), "above 0", True),
            (("conversionFactors|gearing", "drive", "factor"), "number", False),
            (("conversionFactors|gearing", "angle", "factor"), "number", False),
            (("currentLimit|statorCurrentLimit", "drive"), "number", False),
            (("currentLimit|statorCurrentLimit", "angle"), "number", False),
            (("rampRate", "drive"), "number", False), (("rampRate", "angle"), "number", False),
            (("wheelGripCoefficientOfFriction",), "number", False)),
        "modules/pidfproperties.json": tuple(((loop, k), "number", False) for loop in ("drive", "angle") for k in ("p", "i", "d", "f")),
        "module": (
            (("drive", "type"), "word", True), (("drive", "id"), "number", True),
            (("angle", "type"), "word", True), (("angle", "id"), "number", True),
            (("location", "front"), "number", True), (("location", "left"), "number", True),
            (("encoder|absoluteEncoder",), "group", False), (("inverted",), "group", False),
            (("absoluteEncoderOffset",), "number", False)),
        "slothtune.json": tuple(((k,), "group", False) for k in ("encoderAutoSync", "motors", "pathplanner", "systems")),
    }

    def _shape(self):
        """Raises BadFile for the first setting that is missing or isn't what it has to be. Read further
        in, one missing gear ratio broke the configuration check itself, with only ``'gearRatio'`` said."""
        mods = self.data["swervedrive.json"].get("modules")
        if not (isinstance(mods, list) and mods and all(isinstance(m, str) for m in mods)):
            raise self._not_right("swervedrive.json", ("modules",), "has to be the list of the module files, like [\"frontleft.json\", ...]")
        for rel in [r for r in self.SHAPE if r != "module" and r in self.data] + ["modules/" + m for m in mods]:
            if rel not in self.data:   # the module files aren't read yet
                continue
            for path, kind, needed in self.SHAPE["module" if rel[8:] in mods else rel]:
                self._one(rel, path, kind, needed)
        for n in self.data["slothtune.json"].get("systems") or {}:
            for path in (("systems", n), ("systems", n, "physics")):
                self._one("slothtune.json", path, "group", False)

    def _one(self, rel, path, kind, needed):
        at, went = self.data[rel], ()
        for i, part in enumerate(path):
            names = part.split("|")
            name = next((n for n in names if n in at), names[-1] if self.yagsl_year == 2027 else names[0])
            if name not in at:
                full = went + (name,) + path[i + 1:]
                if needed and not (path[0].endswith("|gearing") and len(self.module_gearing(*path[1:])) == len(self.module_files)):
                    raise self._not_right(rel, full, "is missing", went)
                return
            at, went = at[name], went + (name,)
            want = kind if i == len(path) - 1 else "group"
            if want == "group":
                if not isinstance(at, dict):
                    raise self._not_right(rel, went, "has to be a group of settings between { and }")
            elif want == "word":
                if not isinstance(at, str):
                    raise self._not_right(rel, went, "has to be a \"word\"")
            else:
                try:
                    ok = math.isfinite(float(at))
                except (TypeError, ValueError):
                    ok = False
                if not ok:
                    raise self._not_right(rel, went, "has to be a number")
                if want == "above 0" and not float(at) > 0:    # 589: every speed is worked out from it
                    raise self._not_right(rel, went, f"is {float(at):g}: it has to be more than 0")

    def _not_right(self, rel, path, what, inside=None):
        line = None
        try:
            sp = _Spans(self.files[rel])
            sp.value(())
            a = sp.spans.get(tuple(path if inside is None else inside))
            line = self.files[rel].count("\n", 0, a[0]) + 1 if a else None
        except (AssertionError, IndexError):
            pass
        name = " > ".join(path)
        why = f"{name} {what}" + (f" (line {line})" if line and inside is None else f" (it goes in the group on line {line})" if line and inside else "")
        return badfile.BadFile(self.path, rel, why, line, shape=True)

    def _load(self, rel):
        # Decision 582: a file that doesn't read is named, with the line and what is wrong (badfile.py).
        self.files[rel], self.data[rel] = badfile.check(self.path, rel)

    # ------------------------------------------------------------------ which YAGSL year
    def file_kind(self, rel):
        """Which YAGSL file ``rel`` is: swervedrive, module, physical, pidf, controller; None for
        anything else (slothtune.json)."""
        r = str(rel or "").replace("\\", "/")
        if r == "swervedrive.json":
            return "swervedrive"
        if r == "controllerproperties.json":
            return "controller"
        if r in ("modules/physicalproperties.json",):
            return "physical"
        if r in ("modules/pidfproperties.json", "modules/pidfproperties_sim.json"):
            return "pidf"
        if r.startswith("modules/") and r[len("modules/"):] in self.module_files:
            return "module"
        return None

    def year_markers(self):
        """Every key (or file) only one year's schema has, as (year, file, key)."""
        out = []
        for rel, d in self.data.items():
            kind = self.file_kind(rel)
            if kind == "controller":
                out.append((2026, rel, None))
                continue
            if not kind or not isinstance(d, dict):
                continue
            for k, old, new in RENAMED:
                if k == kind:
                    out += [(2026, rel, old)] if old in d else []
                    out += [(2027, rel, new)] if new in d else []
            if kind == "pidf":
                for loop in ("drive", "angle"):
                    sub = d.get(loop) if isinstance(d.get(loop), dict) else {}
                    out += [(2026, rel, f"{loop}.{k}") for k in REMOVED_2027["pidf"] if k in sub]
                    out += [(2027, rel, f"{loop}.{k}") for k in NEW_2027["pidf"] if k in sub]
                continue
            out += [(2026, rel, k) for k in REMOVED_2027[kind] if k in d]
            out += [(2027, rel, k) for k in NEW_2027[kind] if k in d]
        return out

    @property
    def yagsl_year(self):
        """2026 or 2027: the schema the robot reads. The YAGSL vendordep says (WPILib's year without
        one); with neither, the year most of the files' own keys belong to."""
        if self.lib_year:
            return self.lib_year
        m = self.year_markers()
        n27 = sum(1 for y, _, _ in m if y == 2027)
        return 2027 if n27 > len(m) - n27 else 2026

    def year_mix(self):
        """The keys of the other year than the robot reads, as (file, key): YAGSL 2027 silently skips
        a 2026 key, and YAGSL 2026 a 2027 one."""
        y = self.yagsl_year
        return [(rel, key) for yr, rel, key in self.year_markers() if yr != y]

    def _either(self, d, key26, key27, default=None):
        """d's value under this year's key, else under the other year's."""
        a, b = (key27, key26) if self.yagsl_year == 2027 else (key26, key27)
        return d[a] if a in d else d.get(b, default)

    # ------------------------------------------------------------------ convenience views
    # 2026 projects get their files' own dicts, exactly as before. A 2027 project's are read into the
    # same shape: the 2026 names (the 2027 ones beside them), and the gains in 2026 units.
    @property
    def phys(self):
        raw = self.data["modules/physicalproperties.json"]
        if self.yagsl_year != 2027:
            return raw
        renamed = ("gearing", "conversionFactors", "statorCurrentLimit", "currentLimit")
        out = {k: v for k, v in raw.items() if k not in renamed and k not in REMOVED_2027["physical"]}
        gear = self._either(raw, "conversionFactors", "gearing")
        if isinstance(gear, dict):
            gear = {part: ({k: v for k, v in sub.items() if k != "factor"} if isinstance(sub, dict) else sub)
                    for part, sub in gear.items()}
            out["conversionFactors"] = out["gearing"] = gear
        lim = self._either(raw, "currentLimit", "statorCurrentLimit")
        if lim is not None:
            out["currentLimit"] = out["statorCurrentLimit"] = lim
        return out

    def _pid_scale(self, loop, k):
        """pid_scale for this robot; None for a drive gain when its files give no wheel diameter."""
        try:
            wheel = self.wheel_d_m() if loop == "drive" else 1.0
        except (KeyError, TypeError, ValueError):
            return None
        return pid_scale(loop, k, wheel) if wheel > 0 else None

    @property
    def pidf(self):
        raw = self.data["modules/pidfproperties.json"]
        if self.yagsl_year != 2027:
            return raw
        out = {k: v for k, v in raw.items() if k not in ("drive", "angle")}
        for loop in ("drive", "angle"):
            sub = raw.get(loop) if isinstance(raw.get(loop), dict) else {}
            g = {k: v for k, v in sub.items() if k not in REMOVED_2027["pidf"]}
            for k in ("p", "i", "d"):
                if isinstance(g.get(k), (int, float)) and not isinstance(g.get(k), bool):
                    scale = self._pid_scale(loop, k)
                    if scale is None:
                        del g[k]
                    else:
                        g[k] = float(f"{g[k] / scale:.5g}")   # the file keeps six digits: 0.05 comes back 0.05
            out[loop] = g
        return out

    @property
    def swervedrive(self):
        raw = self.data["swervedrive.json"]
        if self.yagsl_year != 2027:
            return raw
        out = dict(raw)
        g = self.gyro()
        out["imu"], out["invertedIMU"] = self._either(raw, "imu", "gyro"), g["inverted"]
        return out

    def gyro(self):
        """The gyro as either year names it: type, id, canbus, channel, inverted, axis, and ``key``,
        the name of its entry in swervedrive.json (imu or gyro)."""
        sd = self.data.get("swervedrive.json") or {}
        cfg = self._either(sd, "imu", "gyro") or {}
        y27 = self.yagsl_year == 2027
        # The inversion is the year's key alone: the robot reads no other (Black team's 2026 file has a
        # gyroInvert from the newer config generator, which YAGSL 2026 never reads).
        return {"type": str(cfg.get("type") or ""), "id": cfg.get("id"), "canbus": cfg.get("canbus"),
                "channel": cfg.get("channel"), "inverted": bool(sd.get("gyroInvert" if y27 else "invertedIMU", False)),
                "axis": sd.get("gyroAxis", "yaw") if y27 else "yaw", "key": "gyro" if y27 else "imu"}

    def encoder(self, name):
        """A module's absolute encoder: ``encoder`` in 2026, ``absoluteEncoder`` in 2027."""
        return self._either(self.module(name), "encoder", "absoluteEncoder") or {}

    @property
    def tune(self):
        return self.data["slothtune.json"]

    def module(self, name):
        return self.data["modules/" + (name if name.endswith(".json") else name + ".json")]

    def module_names(self):
        return [m[:-5] for m in self.module_files]

    def drive_kind(self):
        return motor_kind(self.module(self.module_names()[0])["drive"]["type"])

    def steer_kind(self):
        return motor_kind(self.module(self.module_names()[0])["angle"]["type"])

    def module_gearing(self, part, key):
        """2027: each module's own ``gearing`` value where its file overrides physicalproperties.json,
        {module: value}. A 2026 project's tools read the shared value only, as before."""
        if self.yagsl_year != 2027:
            return {}
        out = {}
        for n in self.module_names():
            v = ((self.module(n).get("gearing") or {}).get(part) or {}).get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[n] = float(v)
        return out

    def _gearing(self, part, key):
        shared = float(self.phys["conversionFactors"][part][key])
        own = self.module_gearing(part, key)
        vals = {own.get(n, shared) for n in self.module_names()}
        # Every module the same (overridden or not): that. Modules that differ: the shared value, and
        # the config check says they differ.
        return vals.pop() if len(vals) == 1 else shared

    def drive_gear(self):
        return self._gearing("drive", "gearRatio")

    def steer_gear(self):
        return self._gearing("angle", "gearRatio")

    def wheel_d_in(self):
        """Wheel diameter in inches, as both years' files give it."""
        return self._gearing("drive", "diameter")

    def wheel_d_m(self):
        return self.wheel_d_in() * 0.0254

    def grip(self, default):
        """The wheels' grip (coefficient of friction): physicalproperties.json's in 2026; YAGSL 2027 has
        none, so PathPlanner's wheelCOF there; else ``default``."""
        if self.yagsl_year == 2027:
            return float((self.pathplanner or {}).get("wheelCOF") or default)
        return float(self.phys.get("wheelGripCoefficientOfFriction", default))

    def max_module_speed(self):
        kind = self.drive_kind()
        return free_speed_mps(kind, self.drive_gear(), self.wheel_d_in()) if kind else float("nan")

    def offsets(self):
        return {n: float(self.module(n).get("absoluteEncoderOffset", 0)) for n in self.module_names()}

    def mass_parts(self):
        """How the saved mass is made up, kg each: the inspection weight (no bumpers, no battery: how
        the rules weigh a robot), the bumpers and the battery. None when only a total is saved."""
        keys = {"inspection_kg": "robotInspectionMassKg", "bumpers_kg": "bumperMassKg",
                "battery_kg": "batteryMassKg"}
        got = {k: self.tune.get(v) for k, v in keys.items()}
        if not all(isinstance(v, (int, float)) and v >= 0 for v in got.values()) or not got["inspection_kg"]:
            return None
        return {k: float(v) for k, v in got.items()}

    def mass(self):
        """Robot mass and where it came from. Bumpers and battery included."""
        if self.tune.get("robotMassKg"):
            m, parts = float(self.tune["robotMassKg"]), self.mass_parts()
            # robotMassKg is what everything reads; the parts, saved with it, say where it came from.
            if parts and abs(sum(parts.values()) - m) < 0.05:
                return m, (f"slothtune.json: {U.mass(parts['inspection_kg'], 1)} at inspection + "
                           f"{U.mass(parts['bumpers_kg'], 1)} bumpers + {U.mass(parts['battery_kg'], 1)} battery")
            return m, "slothtune.json"
        pp = self.pathplanner or {}
        if pp.get("robotMass") and abs(pp["robotMass"] - PP_DEFAULT_MASS) > 0.5:
            return float(pp["robotMass"]), "PathPlanner settings"
        dm = self._design_mass()
        if dm:
            return dm, "assumed: the drivetrain design's, until the robot is weighed"
        return 55.0, "assumed: nobody has saved its weight yet"

    def _design_mass(self):
        """A saved drivetrain design's mass, when its link set it (not the calculator's default)."""
        from . import designlinks
        for v in ((self.data.get("slothtune.json") or {}).get("designs") or {}).values():
            try:
                d = designlinks.parse((v or {}).get("url", ""))
            except Exception:  # noqa: BLE001 - a link that no longer reads gives no mass
                continue
            if d.get("kind") == "drivetrain" and d.get("mass_kg") and "mass_kg" not in (d.get("assumed") or []):
                return round(d["mass_kg"], 1)
        return None

    def moi(self):
        """Robot moment of inertia about its center, kg m^2, and where it came from.

        Until it is measured, a uniform slab the size of the frame plus bumpers: m (L^2 + W^2) / 12.
        Real robots carry weight near the edges (bumpers, battery), so expect 10-30% more.
        """
        if self.tune.get("robotMoiKgM2"):
            return float(self.tune["robotMoiKgM2"]), "slothtune.json"
        pp = self.pathplanner or {}
        if pp.get("robotMOI") and abs(pp["robotMOI"] - PP_DEFAULT_MOI) > 0.001:
            return float(pp["robotMOI"]), "PathPlanner settings"
        mods = [self.module(n) for n in self.module_names()]
        xs = [abs(m["location"]["front"]) * 0.0254 for m in mods]
        ys = [abs(m["location"]["left"]) * 0.0254 for m in mods]
        bumper = 0.12  # module center to bumper face, each side
        length, width = 2 * (max(xs) + bumper), 2 * (max(ys) + bumper)
        mass, _ = self.mass()
        return mass * (length ** 2 + width ** 2) / 12, (
            f"estimated as a {U.inches(length):.0f} x {U.inches(width):.0f} in slab (set robotMoiKgM2 in slothtune.json)")

    def create_swerve_max_speed(self):
        """The maxSpeed literal passed to SwerveParser.createSwerveDrive, resolved if a constant: in its own
        file, or (decision 601) one other file has it under that name with one value, in m/s or in feet."""
        for rel, src in self.java.items():
            m = re.search(r"createSwerveDrive\(\s*([^,\)]+)", src)
            if not m:
                continue
            arg = m.group(1).strip()
            try:
                return float(arg.rstrip("dDfF")), rel, arg
            except ValueError:
                pass
            c = re.search(r"\b" + re.escape(arg) + r"\s*=\s*([0-9.]+)", src)
            if c:
                return float(c.group(1)), rel, arg
            name = re.escape(arg.split(".")[-1])
            found = {float(v) * (0.3048 if feet else 1.0) for s in self.java.values() for feet, v in re.findall(
                r"\b" + name + r"\s*=\s*(Units\s*\.\s*feetToMeters\s*\(\s*)?([0-9]+(?:\.[0-9]*)?)[dDfF]?\s*\)?\s*;", s)}
            return (found.pop() if len(found) == 1 else None), rel, arg
        return None, None, None

    def can_devices(self):
        """YAGSL's CAN devices as (port, CAN ID, who): port as can_port reads ``canbus`` (2027
        honors it; None for a vendor's bus name or a bad number), always 0 in 2026, which opens REV
        and Redux devices on the controller's one bus whatever ``canbus`` says."""
        y27 = self.yagsl_year == 2027

        def port(cfg):
            if not y27:
                return 0
            try:
                return can_port((cfg or {}).get("canbus"))
            except ValueError:
                return None

        out = []
        for n in self.module_names():
            m = self.module(n)
            for part in ("drive", "angle"):
                out.append((port(m[part]), int(m[part]["id"]), f"{n} {part}"))
            enc = self.encoder(n)
            t = str(enc.get("type") or "")
            on_can = t.endswith("_can") if y27 else t not in ("", "attached", "none")
            if on_can and "id" in enc:
                out.append((port(enc), int(enc["id"]), f"{n} encoder"))
        return out

    def can_ids(self):
        ids = {}
        if self.yagsl_year == 2027:
            for _port, cid, who in self.can_devices():
                ids.setdefault(cid, []).append(who)
        for n in self.module_names() if self.yagsl_year != 2027 else ():
            m = self.module(n)
            for part in ("drive", "angle"):
                ids.setdefault(int(m[part]["id"]), []).append(f"{n} {part}")
            enc = m.get("encoder", {})
            if enc.get("type") not in (None, "attached", "none") and "id" in enc:
                ids.setdefault(int(enc["id"]), []).append(f"{n} encoder")
        # A constant (Black team's Intake: new SparkMax(CAN_ID, ...)) is looked up in its own file
        # first, then in any file that defines that name only once.
        per_file = {rel: dict(re.findall(r"\b([A-Z_][A-Z0-9_]*)\s*=\s*(\d+)\s*;", src)) for rel, src in self.java.items()}
        seen = {}
        for consts in per_file.values():
            for k, v in consts.items():
                seen.setdefault(k, set()).add(v)
        anywhere = {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}
        for rel, src in self.java.items():
            for mm in re.finditer(r"new\s+(SparkMax|SparkFlex|TalonFX|TalonFXS|CANcoder)\s*\(\s*([\w.]+)", src):
                arg = mm.group(2).split(".")[-1]
                cid = arg if arg.isdigit() else per_file[rel].get(arg) or anywhere.get(arg)
                if cid is not None:
                    ids.setdefault(int(cid), []).append(f"{os.path.basename(rel)} {mm.group(1)}")
        return ids

    # ------------------------------------------------------------------ editing
    def writable(self, rel):
        """Whether a save may write ``rel``: one of the swerve config files this project loaded, or
        slothtune.json. Never a path that climbs out ("../"), an absolute path, or anything that
        isn't JSON - a save must not be able to overwrite the robot's code."""
        r = str(rel or "").replace("\\", "/")
        if not r.endswith(".json") or r.startswith("/") or ":" in r or ".." in r.split("/"):
            return False
        return r in self.files or r == "slothtune.json"

    def _fresh(self, rel):
        """Decision 177: the file as it is on disk now, not as it was when the project was opened. The
        app keeps a project open for hours; a CLI save (or a hand edit) in between was written over by
        the next GUI save, which edited its stale copy. A file that doesn't parse now refuses the save
        (ValueError, said on the page) rather than writing over a half-edited file."""
        full = os.path.join(self.swerve, rel)
        try:
            with open(full, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            return
        if text != self.files.get(rel):
            try:
                self.files[rel], self.data[rel] = badfile.check(getattr(self, "path", self.swerve), rel, self.swerve)
            except badfile.BadFile as e:
                raise ValueError(f"{rel} can't be read now ({e.why}): fix it, then save again") from e

    def key_path(self, rel, path):
        """``path`` in ``rel`` with its top key spelled as this robot's YAGSL year spells it (either
        year's name in): ("currentLimit", "drive") is ("statorCurrentLimit", "drive") in 2027."""
        kind, path = self.file_kind(rel), tuple(path)
        if not kind or not path:
            return path
        y27 = self.yagsl_year == 2027
        for k, old, new in RENAMED:
            if k == kind and path[0] == (old if y27 else new):
                return ((new if y27 else old),) + path[1:]
        return path

    def _type_name(self, kind, path, value):
        """A device type written in this year's name: sparkflex is sparkflex_vortex in 2027."""
        if not isinstance(value, str) or len(path) != 2 or path[1] != "type":
            return value
        names = TYPE_2027 if self.yagsl_year == 2027 else TYPE_2026
        what = ("motor" if kind == "module" and path[0] in ("drive", "angle") else
                "encoder" if kind == "module" and path[0] in ("encoder", "absoluteEncoder") else
                "gyro" if kind == "swervedrive" and path[0] in ("imu", "gyro") else None)
        return names[what].get(value.lower(), value) if what else value

    def year_edits(self, edits):
        """Each edit in this robot's YAGSL year: the year's key, its type names, its units, whichever
        year's names it came in. The other year's key is never written, because the robot would skip
        it without a word: a setting the year doesn't have raises ValueError, in words for the page.
        A 2027 shared gearing value also goes to each module file that overrides it."""
        out = []
        y27 = self.yagsl_year == 2027
        for rel, path, value in edits:
            kind = self.file_kind(rel)
            if kind is None:
                out.append((rel, path, value))
                continue
            path = self.key_path(rel, path)
            top, last = (path[0], path[-1]) if path else (None, None)
            number = isinstance(value, (int, float)) and not isinstance(value, bool)
            if y27:
                if kind == "controller":
                    raise ValueError("controllerproperties.json is gone in YAGSL 2027: heading control is set "
                                     "in the robot code now")
                gone = (kind == "pidf" and len(path) >= 2 and path[1] in REMOVED_2027["pidf"]) or \
                    top in REMOVED_2027[kind] or (top == "gearing" and last == "factor")
                if gone:
                    raise ValueError(f"{'.'.join(map(str, path))} was removed in YAGSL 2027, so the robot would "
                                     "never read it: nothing to save")
                if kind == "pidf" and len(path) == 2 and path[0] in ("drive", "angle") and path[1] in ("p", "i", "d") \
                        and number:
                    scale = self._pid_scale(path[0], path[1])   # the tool's duty units to 2027's volts
                    if scale is None:
                        raise ValueError("YAGSL 2027's drive gains are per turn of the wheel, and physicalproperties.json "
                                         "gives no wheel diameter: fill in gearing > drive > diameter first")
                    value = value * scale
                if kind == "physical" and top == "statorCurrentLimit" and number:
                    value = int(round(value))            # whole amps, as 2027's schema takes them
            else:
                new = (kind == "pidf" and len(path) >= 2 and path[1] in NEW_2027["pidf"]) or top in NEW_2027[kind]
                if new:
                    raise ValueError(f"{'.'.join(map(str, path))} is a YAGSL 2027 setting, and this robot is on "
                                     "YAGSL 2026, which would never read it")
            value = self._type_name(kind, path, value)
            out.append((rel, path, value))
            if y27 and kind == "physical" and top == "gearing" and len(path) == 3:
                for n, _ in sorted(self.module_gearing(path[1], path[2]).items()):
                    out.append((f"modules/{n}.json", path, value))
        return out

    def preview(self, edits):
        """``edits``: list of (file, path, value), in either YAGSL year's names. Returns {file: (old,
        new)} for changed files, each from the file as it is on disk now, in the robot's year."""
        out = {}
        edits = list(edits)
        for rel in {e[0] for e in edits}:
            if self.writable(rel):
                self._fresh(rel)
        edits = self.year_edits(edits)
        for rel in {e[0] for e in edits}:
            if self.writable(rel):
                self._fresh(rel)
        for rel, path, value in edits:
            if not self.writable(rel):
                raise ValueError(f"{rel!r} is not one of this robot's config files")
            old = out[rel][1] if rel in out else self.files.get(rel, "{}\n")
            new = json_set(old, path, value)
            out[rel] = (self.files.get(rel, "{}\n"), new)
        return {k: v for k, v in out.items() if v[0] != v[1]}

    def apply(self, edits):
        """Writes the edits. Returns the unified diff of everything written."""
        changes = self.preview(edits)
        text = []
        for rel, (old, new) in changes.items():
            keep.write_text(os.path.join(self.swerve, rel), new, newline="", insist=True)   # decision 583
            self.files[rel] = new
            self.data[rel] = json.loads(new)
            text.append(diff(old, new, rel))
        return "".join(text)


# ---------------------------------------------------------------------------- gains <-> files


def edits_for_gains(project, gains):
    """Maps live gain names to the JSON fields that keep them. Unknown names are ignored.

    A pod's own gains go to slothtune.json's "podGains", only where they differ from the shared
    ones (pidfproperties.json): a pod running the shared gains needs no entry, and one it already
    has is set back to the shared values so it no longer overrides them."""
    e = []
    pid_map = {"kP": "p", "kI": "i", "kD": "d", "IZone": "iz"}
    pidf = (project.data.get("modules/pidfproperties.json") or {}) if project else {}
    if getattr(project, "yagsl_year", 2026) == 2027:
        # YAGSL 2027 has no ramp rate and no integral zone: those live gains have no file to go to.
        # The shared gains are read in the tool's units; the save converts them to the file's.
        gains = {k: v for k, v in gains.items() if not k.endswith(("/RampS", "/IZone"))}
        pidf = project.pidf
    pods_in_file = ((project.data.get("slothtune.json") or {}).get("podGains") or {}) if project else {}

    def shared(loop, k):
        if f"{loop}/{k}" in gains:
            return gains[f"{loop}/{k}"]
        return (pidf.get("angle" if loop == "Steer" else "drive") or {}).get(pid_map[k], 0.0)

    for key, value in gains.items():
        parts = key.split("/")
        if parts[0] == "Pod" and len(parts) == 4 and parts[2] in ("Steer", "Drive") and parts[3] in pid_map:
            pod, loop, k = parts[1], parts[2], parts[3]
            has = loop.lower() in (pods_in_file.get(pod) or {})
            differs = abs(float(value) - float(shared(loop, k))) > 1e-12
            if differs or has:
                e.append(("slothtune.json", ("podGains", pod, loop.lower(), pid_map[k]), value))
            continue
        if parts[0] in ("Steer", "Drive") and parts[1] in pid_map:
            e.append(("modules/pidfproperties.json",
                      ("angle" if parts[0] == "Steer" else "drive", pid_map[parts[1]]), value))
        elif key == "Steer/RampS":
            e.append(("modules/physicalproperties.json", ("rampRate", "angle"), value))
        elif key == "Drive/RampS":
            e.append(("modules/physicalproperties.json", ("rampRate", "drive"), value))
        elif key == "Drive/VelPeriodMs":
            e.append(("slothtune.json", ("driveVelocityFilter", "periodMs"), int(value)))
        elif key == "Drive/VelDepth":
            e.append(("slothtune.json", ("driveVelocityFilter", "depth"), int(value)))
        elif parts[0] == "FF" and len(parts) == 3:
            e.append(("slothtune.json", ("driveFeedforward", parts[1], parts[2]), value))
        elif key == "Chassis/AngVelCoeff":
            on = value != 0
            e += [("slothtune.json", ("angularVelocityCompensation", "coefficient"), value),
                  ("slothtune.json", ("angularVelocityCompensation", "teleop"), on),
                  ("slothtune.json", ("angularVelocityCompensation", "auto"), on)]
        elif key == "EncoderSync/Enabled":
            e.append(("slothtune.json", ("encoderAutoSync", "enabled"), bool(value)))
        elif key == "EncoderSync/DeadbandDeg":
            e.append(("slothtune.json", ("encoderAutoSync", "deadbandDeg"), value))
        elif parts[0] == "Heading" and len(parts) == 2 and parts[1] in ("kP", "kI", "kD"):
            # Decision 305: YAGSL 2026 keeps the heading PID in controllerproperties.json; 2027 sets it in
            # the robot code, so there it has no file to go to.
            if getattr(project, "yagsl_year", 2026) != 2027:
                e.append(("controllerproperties.json", ("heading", pid_map[parts[1]]), value))
        elif key == "Heading/Enabled":
            e.append(("slothtune.json", ("headingCorrection", "enabled"), bool(value)))
    return e


# ---------------------------------------------------------------------------- lint


def _f(level, fid, title, why, fix=None, **evidence):
    d = {"level": level, "id": fid, "title": title, "why": why}
    if fix:
        d["fix"] = fix
    if evidence:
        d["evidence"] = evidence
    return d


def _braced(src, i):
    """The text between the brace at src[i] and its partner (comments and strings not skipped:
    enough for a method body)."""
    depth = 0
    for j in range(i, len(src)):
        depth += {"{": 1, "}": -1}.get(src[j], 0)
        if depth == 0:
            return src[i + 1:j]
    return src[i + 1:]


def _uses_pp_autos(code):
    """Used, not just imported: Black team's 11-21 code imports AutoBuilder and never calls it (11-28)."""
    return bool(re.search(r"\bAutoBuilder\b|\bPathPlannerAuto\b", re.sub(r"(?m)^\s*import\s+[^;]*;", "", code)))


_BUILDS_AUTO = re.compile(r"AutoBuilder\s*\.\s*(buildAuto|buildAutoChooser)\s*\(|new\s+PathPlannerAuto\s*\(")


def _builds_auto(body, code, seen=(), depth=3):
    """Whether this method body builds an auto, itself or in a method of the team's own that it calls
    (decision 601: WPILib's template calls ``getAutonomousCommand()``, and the auto is built in there)."""
    if _BUILDS_AUTO.search(body):
        return True
    if depth <= 0:
        return False
    for name in sorted(set(re.findall(r"\b([a-z]\w*)\s*\(", body)) - set(seen)):
        for m in re.finditer(r"\b(?:void|\w*Command|PathPlannerAuto|Optional\s*<\s*Command\s*>)\s+" + name + r"\s*\([^)]*\)\s*\{", code):
            if _builds_auto(_braced(code, m.end() - 1), code, (*seen, name), depth - 1):
                return True
    return False


def not_judged(p):
    """Decision 601: the config checks that had nothing to read on this robot, ``{finding id: why}``, or
    ``{"*": why}`` with no robot code open. Such a check finding nothing says nothing: Troubleshoot must
    not suggest its question's answer is yes."""
    if p is None:
        return {"*": "no robot code is open."}
    out = {}
    code = "\n".join((p.java or {}).values())
    if not code:
        out.update(dict.fromkeys(("auto_built_late", "pathplanner_no_warmup"), "it can't find this robot's Java code."))
    elif not _uses_pp_autos(code):
        out.update(dict.fromkeys(("auto_built_late", "pathplanner_no_warmup"), "this robot's code doesn't build a PathPlanner auto."))
    autos = glob.glob(os.path.join(p.path, "src", "main", "deploy", "pathplanner", "autos", "*.auto"))
    if not autos:
        out["auto_no_reset_odom"] = "this robot has no PathPlanner autos saved."
    ms, _where_, literal = p.create_swerve_max_speed()
    if ms is None or not A_finite(p.max_module_speed()):
        out.update(dict.fromkeys(("max_speed_unreal", "max_speed_low"),
                                 f"it can't work out what number {literal} is in the code." if ms is None and literal else
                                 "it can't find the speed in the code." if ms is None else
                                 "the files don't give enough to work out the modules' top speed."))
    from . import ppcheck
    pp = ppcheck.check(p)
    if p.pathplanner is None and not pp["findings"] or not pp["used"]:
        out.update(dict.fromkeys(("pathplanner_mismatch", "pathplanner_defaults"), "this robot's code doesn't set up PathPlanner."))
    elif any("built in code" in f["title"] for f in pp["findings"]):
        out.update(dict.fromkeys(("pathplanner_mismatch", "pathplanner_defaults"),
                                 "the code builds its own robot config: compare its numbers with the YAGSL files by hand."))
    if p.yagsl_year == 2027 or (p.phys.get("rampRate") or {}).get("angle") is None:
        out.update(dict.fromkeys(("steer_ramp", "steer_ramp_low"), "the files have no steering ramp."))
    return out


def first_auto_findings(p):
    """Why the first auto after a boot fails and the second works, as far as the code and the autos
    show it. PathPlanner's docs: the first path command after a boot loads every class it uses and
    runs much slower than later ones, so build the auto at startup and run its warmup command. An auto
    that doesn't reset odometry starts from wherever odometry is, which after a boot is the code's
    starting pose - and pushing the robot back by hand carries odometry with it, so a second run
    looks fine."""
    java = p.java or {}
    code = "\n".join(java.values())
    if not _uses_pp_autos(code):
        return []
    F = []
    for rel, src in sorted(java.items()):
        for m in re.finditer(r"\bvoid\s+autonomousInit\s*\(\s*\)\s*\{", src):
            if _builds_auto(_braced(src, m.end() - 1), code):
                F.append(_f("warn", "auto_built_late", f"{rel} builds its auto when auto starts",
                            "Building an auto reads its .auto and .path files, and the first time after a "
                            "boot it also loads every PathPlanner class, so the robot loop stalls just as "
                            "auto begins: the first auto after a boot misbehaves and the second works.",
                            {"kind": "manual", "file": rel,
                             "instruction": "Build it once in the Robot constructor (AutoBuilder.buildAuto(...) "
                                            "or an auto chooser) and only schedule it in autonomousInit."}))
    if not re.search(r"\bwarmupCommand\s*\(", code):
        F.append(_f("warn", "pathplanner_no_warmup", "The robot code never runs PathPlanner's warmup",
                    "PathPlanner's docs: the first path command after a boot runs much slower than later "
                    "ones, because every class it uses has to load. Its warmup command follows a made-up "
                    "path in the background at startup and never drives the robot.",
                    {"kind": "manual",
                     "instruction": "In the Robot constructor: CommandScheduler.getInstance().schedule("
                                    "FollowPathCommand.warmupCommand()); and PathfindingCommand.warmupCommand() "
                                    "too if the code pathfinds."}))
    autos = os.path.join(p.path, "src", "main", "deploy", "pathplanner", "autos")
    for f in sorted(glob.glob(os.path.join(autos, "*.auto"))):
        try:
            with open(f, encoding="utf-8") as fh:
                reset = json.load(fh).get("resetOdom", True)
        except (OSError, ValueError):
            continue
        if reset is False:
            name = os.path.splitext(os.path.basename(f))[0]
            F.append(_f("warn", "auto_no_reset_odom", f"The auto \"{name}\" doesn't reset odometry to its start",
                        "It starts from wherever odometry thinks the robot is. Right after a boot that is the "
                        "code's starting pose, not where the robot stands, so the first run drives somewhere "
                        "else; pushing the robot back by hand carries odometry with it, so a second run can "
                        "look fine.",
                        {"kind": "pathplanner"}, auto=name))
    return F


def _where(rel, key):
    """``imu in swervedrive.json``, ``drive.f in pidfproperties.json``."""
    return f"{key} in {rel.split('/')[-1]}" if key else rel.split("/")[-1]


def _listed(items, most=6):
    items = list(dict.fromkeys(items))
    return ", ".join(items[:most]) + (f" and {len(items) - most} more" if len(items) > most else "")


def year_findings(p):
    """The YAGSL year's own rules. A 2027 robot: the names 2027 renamed or removed, what it requires,
    its new keys' values, its CAN buses. Either year: files with the other year's names in them."""
    F = []
    y = p.yagsl_year
    mix = p.year_mix()
    sd = p.data.get("swervedrive.json") or {}
    if mix and y == 2027:
        F.append(_f("error", "yagsl_mixed_years",
                    f"This robot is on YAGSL 2027, but {len(mix)} setting{'s' if len(mix) != 1 else ''} "
                    f"still use{'s' if len(mix) == 1 else ''} YAGSL 2026's names",
                    "YAGSL 2027 skips any name it doesn't know without a word, so those settings do nothing on the "
                    "robot. Sloth Tune reads and saves the 2027 names only. The findings below list each one.",
                    {"kind": "manual", "instruction": "Rename or delete each one as the findings say, or make a "
                                                      "new swerve folder with YAGSL's Guided Setup ("
                                                      + YAGSL_SETUP_URL + ")."},
                    keys=[_where(f, k) for f, k in mix]))
    elif mix:
        # A 2026 robot ignores 2027 names (YAGSL's newer config generator adds gyroAxis and gyroInvert):
        # harmless, unless one says something different from the 2026 setting the robot does read.
        differs = "gyroInvert" in sd and bool(sd["gyroInvert"]) != bool(sd.get("invertedIMU", False))
        F.append(_f("warn" if differs else "info", "yagsl_mixed_years",
                    f"YAGSL 2027 settings this robot's YAGSL 2026 doesn't read: {_listed(_where(f, k) for f, k in mix)}",
                    ("gyroInvert says the gyro is " + ("inverted" if sd.get("gyroInvert") else "not inverted") +
                     ", but YAGSL 2026 reads invertedIMU, which says the opposite. Make invertedIMU say what you "
                     "mean; gyroInvert only counts once the robot moves to YAGSL 2027." if differs else
                     "YAGSL 2026 skips names it doesn't know, so these do nothing yet. Harmless; they count once "
                     "the robot moves to YAGSL 2027. Sloth Tune saves the 2026 names."),
                    keys=[_where(f, k) for f, k in mix]))
    if y != 2027:
        return F

    renamed = {old: new for _, old, new in RENAMED}
    old_names = [f"{_where(f, k)} is {renamed[k]} now" for f, k in mix if k in renamed]
    if old_names:
        F.append(_f("error", "yagsl2027_renamed", "Settings with their 2026 names: YAGSL 2027 ignores them",
                    f"{_listed(old_names)}. The robot reads only the new names, so until they are renamed these "
                    "settings do nothing, and a missing gyro or absoluteEncoder stops the robot code at startup.",
                    {"kind": "manual", "instruction": "Rename each one (the values stay the same, except the gains, "
                                                      "which need tuning again in 2027's units)."}))
    removed = [_where(f, k) for f, k in mix if k is None or k.split(".")[-1] in
               REMOVED_2027["physical"] + REMOVED_2027["module"] + REMOVED_2027["pidf"]]
    if removed:
        F.append(_f("warn", "yagsl2027_removed", f"Settings removed in YAGSL 2027 are still in the files: {_listed(removed)}",
                    "YAGSL 2027 has no ramp rate, voltage compensation, grip setting, f or integral zone, and no "
                    "controllerproperties.json: the robot never reads them. Delete them, so nobody changes a "
                    "number that does nothing.", {"kind": "manual", "instruction": "Delete each one from its file."}))

    # ---- device types: 2026 names, and devices 2027 can't run
    types = []
    for n in p.module_names():
        m = p.module(n)
        for part, label in (("drive", "drive"), ("angle", "steering")):
            t = str((m.get(part) or {}).get("type") or "")
            if t.lower() in TYPE_2027["motor"]:
                types.append(f"{n} {label} {t} is {TYPE_2027['motor'][t.lower()]} now")
            if t.lower() == "sparkmax_brushed":
                types.append(f"{n} {label} {t}: YAGSL 2027 has brushless motors only")
        t = str(p.encoder(n).get("type") or "")
        if t.lower() in TYPE_2027["encoder"]:
            types.append(f"{n} encoder {t} is {TYPE_2027['encoder'][t.lower()]} now")
    g = p.gyro()
    if g["type"].lower() in TYPE_2027["gyro"]:
        types.append(f"gyro {g['type']} is {TYPE_2027['gyro'][g['type'].lower()]} now")
    if types:
        F.append(_f("error", "yagsl2027_type_names", "Device types with their 2026 names",
                    f"{_listed(types)}. YAGSL 2027 doesn't know the old names, so the robot code stops at startup.",
                    {"kind": "manual", "instruction": "Change each type to its 2027 name."}))
    # A type that is neither a 2026 name nor in 2027's schema: a typo, or a device YAGSL doesn't make.
    unknown = []
    for n in p.module_names():
        m = p.module(n)
        for part, label in (("drive", "drive"), ("angle", "steering")):
            t = str((m.get(part) or {}).get("type") or "")
            if t and t.lower() not in TYPES_KNOWN_2027["motor"] and t.lower() not in TYPE_2027["motor"] \
                    and t.lower() != "sparkmax_brushed":
                unknown.append(f"{n} {label} \"{t}\"")
        t = str(p.encoder(n).get("type") or "")
        if t and t.lower() != "none" and t.lower() not in TYPES_KNOWN_2027["encoder"] \
                and t.lower() not in TYPE_2027["encoder"]:
            unknown.append(f"{n} encoder \"{t}\"")
    gt = g["type"].lower()
    if gt and gt not in TYPES_KNOWN_2027["gyro"] and gt not in TYPE_2027["gyro"] and gt not in GYROS_GONE_2027 \
            and "spi" not in gt:
        unknown.append(f"gyro \"{g['type']}\"")
    if unknown:
        F.append(_f("error", "yagsl2027_unknown_type", f"Device types YAGSL 2027 doesn't list: {_listed(unknown)}",
                    "YAGSL makes each device from its type name, and these aren't in its 2027 list, so it can't "
                    "make them. Usually a typo. A SPARK MAX steering a NEO 550 is \"sparkmax_neo550\"; a SPARK "
                    "Flex driving a Vortex is \"sparkflex_vortex\"; a Through Bore plugged into the steering SPARK "
                    "is \"revthroughbore_attached\".",
                    {"kind": "manual", "instruction": "Fix each type, or pick it from the lists in YAGSL's Guided "
                                                      "Setup (" + YAGSL_SETUP_URL + ")."}))
    if g["type"].lower() in GYROS_GONE_2027 or "spi" in g["type"].lower():
        F.append(_f("error", "yagsl2027_gyro_gone", f"YAGSL 2027 can't use the {g['type']} gyro",
                    "It needs SPI or a library that has no 2027 version. Use the Canandgyro (canandgyro_can), a "
                    "NavX3 on CAN or USB, or SystemCore's own IMU (systemcore_internal). See docs/GYRO_CANANDGYRO.md."))

    # ---- what 2027 requires (a missing one stops the robot code at startup)
    if not isinstance(sd.get("gyro"), dict):
        F.append(_f("error", "yagsl2027_no_gyro", "swervedrive.json has no gyro",
                    "YAGSL 2027 needs a \"gyro\" entry and stops the robot code at startup without one.",
                    {"kind": "manual", "instruction": "Add \"gyro\": {\"type\": \"canandgyro_can\", \"id\": 12, "
                                                      "\"canbus\": \"\"} with your gyro's type and ID."}))
    if "gyroInvert" not in sd:
        F.append(_f("warn", "yagsl2027_no_gyro_invert", "swervedrive.json has no gyroInvert",
                    "YAGSL 2027 asks for it. Set it to false, then check the heading goes up when the robot "
                    "turns counterclockwise (the Guide's gyro check).",
                    {"kind": "edit", "file": "swervedrive.json", "path": ["gyroInvert"], "value": False}))
    if "gyroAxis" in sd and sd["gyroAxis"] not in GYRO_AXES:
        F.append(_f("error", "yagsl2027_gyro_axis", f"gyroAxis is {sd['gyroAxis']!r}",
                    "It says which of the gyro's axes points up through the robot: \"yaw\" for a gyro lying flat, "
                    "\"pitch\" or \"roll\" for one mounted on its side.",
                    {"kind": "edit", "file": "swervedrive.json", "path": ["gyroAxis"], "value": "yaw"}))
    if "cosineCompensation" in sd and not isinstance(sd["cosineCompensation"], bool):
        F.append(_f("warn", "yagsl2027_cosine", f"cosineCompensation is {sd['cosineCompensation']!r}, not true or false",
                    "It slows each wheel while its module is still turning, so it doesn't push the robot the wrong "
                    "way. true (the default) or false only."))
    no_enc, no_parts, attach, ratio, nova, unset = [], [], [], [], [], []
    for n in p.module_names():
        m = p.module(n)
        enc = m.get("absoluteEncoder") if isinstance(m.get("absoluteEncoder"), dict) else None
        steer = str((m.get("angle") or {}).get("type") or "").lower()
        et = str((enc or {}).get("type") or "").lower()
        if not enc or et in ("", "none"):
            no_enc.append(n)
        elif et.endswith("_attached") and not steer.startswith(("sparkmax", "sparkflex", "nova")):
            attach.append(n)
        # YAGSL's schema: Thrifty's own attached encoder only on a Thrifty Nova, a 5 V analog one never on it.
        elif et == "thrifty_attached" and steer and not steer.startswith("nova"):
            nova.append(f"{n} (thrifty_attached on {steer})")
        elif et == "analog5v_attached" and steer.startswith("nova"):
            nova.append(f"{n} (analog5v_attached on {steer})")
        # What the schema requires and a hand-written file tends to leave out.
        for part in ("drive", "angle"):
            if isinstance(m.get(part), dict) and "canbus" not in m[part]:
                unset.append(f"{n} {part}.canbus")
        if enc:
            unset += [f"{n} absoluteEncoder.{k}" for k in ("channel", "canbus") if k not in enc]
        no_parts += [f"{n} {k}" for k in ("inverted", "location") if not isinstance(m.get(k), dict)]
        r = m.get("absoluteEncoderGearRatio")
        if r is not None and not (isinstance(r, (int, float)) and not isinstance(r, bool) and 0 < r <= 1):
            ratio.append(f"{n} ({r!r})")
    if no_enc:
        F.append(_f("error", "yagsl2027_no_absolute_encoder", f"No absoluteEncoder on {_listed(no_enc)}",
                    "YAGSL 2027 needs an absolute encoder on every module, set as \"absoluteEncoder\" in the "
                    "module's file, and stops the robot code at startup without one. A Through Bore plugged into "
                    "the steering SPARK is {\"type\": \"revthroughbore_attached\", \"id\": 0, \"channel\": 0, "
                    "\"canbus\": \"\"}.", {"kind": "manual", "instruction": "Add absoluteEncoder to each module file."}))
    if attach:
        F.append(_f("error", "yagsl2027_attached_needs_spark", f"An attached encoder with no SPARK to read it: {_listed(attach)}",
                    "An encoder plugged into the steering controller is read through it, and only a SPARK MAX, "
                    "SPARK Flex or Thrifty Nova can do that."))
    if nova:
        F.append(_f("error", "yagsl2027_encoder_controller", f"An encoder its steering controller can't read: {_listed(nova)}",
                    "YAGSL 2027 reads thrifty_attached only through a Thrifty Nova, and a Thrifty Nova can't read "
                    "a 5 V analog encoder (analog5v_attached). On a SPARK, a Through Bore is revthroughbore_attached."))
    if isinstance(sd.get("gyro"), dict) and "canbus" not in sd["gyro"]:
        unset.append("gyro.canbus")
    gch = (sd.get("gyro") or {}).get("channel") if isinstance(sd.get("gyro"), dict) else None
    if gch is not None and not (isinstance(gch, int) and not isinstance(gch, bool) and 0 <= gch <= 3):
        F.append(_f("warn", "yagsl2027_gyro_channel", f"gyro.channel is {gch!r}",
                    "YAGSL 2027's schema takes a whole number from 0 to 3. Most gyros don't use it: leave it 0."))
    if unset:
        F.append(_f("warn", "yagsl2027_schema_required", f"Settings YAGSL 2027's schema requires, missing: {_listed(unset)}",
                    "YAGSL's Guided Setup always writes them. canbus \"\" is SystemCore's first bus (can_s0); an "
                    "encoder's channel is 0 unless it plugs into a numbered port. Write them in, so nobody has to "
                    "guess which bus or port the robot uses.",
                    {"kind": "manual", "instruction": "Add each one: \"canbus\": \"\" (or the bus the device is wired "
                                                      "to) and \"channel\": 0."}))
    if no_parts:
        F.append(_f("error", "yagsl2027_module_parts", f"Missing from the module files: {_listed(no_parts)}",
                    "YAGSL 2027 needs each module's inverted and location, and stops the robot code at startup "
                    "without them."))
    if ratio:
        F.append(_f("error", "yagsl2027_encoder_ratio", f"absoluteEncoderGearRatio out of range: {_listed(ratio)}",
                    "It is how many times the encoder turns for each turn of the module: above 0 and at most 1, "
                    "because an absolute encoder only reads one turn. Leave it out when the encoder turns with "
                    "the module."))
    pidf = p.data.get("modules/pidfproperties.json") or {}
    missing = [loop for loop in ("drive", "angle") if not isinstance(pidf.get(loop), dict)]
    if missing:
        F.append(_f("error", "yagsl2027_pidf_parts", f"pidfproperties.json has no {' or '.join(missing)} gains",
                    "YAGSL 2027 needs both, each with p, i and d (s, v and a are optional)."))

    # ---- the current limit: statorCurrentLimit, whole amps
    phys = p.data.get("modules/physicalproperties.json") or {}
    lim = phys.get("statorCurrentLimit")
    if lim is None:
        F.append(_f("info", "yagsl2027_stator_default", "No statorCurrentLimit: YAGSL 2027 uses 40 A drive, 20 A steering",
                    "Set it in physicalproperties.json, so the limit is written down where the team can see it. "
                    "It limits the motor's own current on every controller.",
                    {"kind": "edit", "file": "modules/physicalproperties.json", "path": ["statorCurrentLimit"],
                     "value": {"drive": 40, "angle": 20}}))
    elif isinstance(lim, dict):
        odd = [f"{k} {v!r}" for k, v in lim.items() if not (isinstance(v, int) and not isinstance(v, bool))]
        if odd:
            F.append(_f("warn", "yagsl2027_stator_whole", f"statorCurrentLimit takes whole amps: {_listed(odd)}",
                        "YAGSL 2027 reads the limit as a whole number of amps. Round it."))

    # ---- gearing: a module's own overrides the shared one
    for part, key, what in (("drive", "gearRatio", "drive gear ratio"), ("angle", "gearRatio", "steering gear ratio"),
                            ("drive", "diameter", "wheel diameter")):
        own = p.module_gearing(part, key)
        if not own:
            continue
        shared = float(((p.phys.get("conversionFactors") or {}).get(part) or {}).get(key) or 0)
        vals = {n: own.get(n, shared) for n in p.module_names()}
        if len(set(vals.values())) > 1:
            F.append(_f("warn", f"yagsl2027_gearing_{part}_{key}", f"The modules' {what}s differ: "
                        + ", ".join(f"{n} {v:g}" for n, v in vals.items()),
                        "In YAGSL 2027 a module's own gearing overrides physicalproperties.json. Identical modules "
                        "should agree; a different one drives or steers at another speed than the rest."))

    # ---- CAN buses: 2027 honors canbus
    bad, names = [], []
    devices = [(f"{n} {part}", (p.module(n).get(part) or {})) for n in p.module_names() for part in ("drive", "angle")]
    devices += [(f"{n} encoder", p.encoder(n)) for n in p.module_names()
                if str(p.encoder(n).get("type") or "").lower().endswith("_can")]
    devices += [("gyro", sd.get("gyro") or {})] if isinstance(sd.get("gyro"), dict) else []
    for who, cfg in devices:
        try:
            port = can_port(cfg.get("canbus"))
        except ValueError:
            bad.append(f"{who} (\"{cfg.get('canbus')}\")")
            continue
        t = str(cfg.get("type") or "").lower()
        if port is None and t.startswith(("sparkmax", "sparkflex", "nova", "thrifty", "navx")):
            names.append(f"{who} (\"{cfg.get('canbus')}\")")
    if bad:
        F.append(_f("error", "yagsl2027_canbus_number", f"A canbus that isn't a bus: {_listed(bad)}",
                    "YAGSL 2027 takes \"\" (or nothing) for SystemCore's can_s0, \"0\" to \"4\" for can_s0 to "
                    "can_s4, and \"5\" to \"24\" for a Motioncore's buses. Any other number stops the robot code."))
    if names:
        F.append(_f("error", "yagsl2027_canbus_name", f"A bus name REV, ThriftyBot and Studica devices can't use: {_listed(names)}",
                    "These devices take only a bus number (\"\" or \"0\" to \"4\") or its name (\"CAN_S0\" to "
                    "\"CAN_S4\"). Set the SystemCore port the device is wired to, as the Wiring tab shows it."))
    return F


def sim_warnings(project):
    """What to know before starting this robot's simulator on this laptop (cli ``robot sim``)."""
    out = []
    if project.yagsl_year == 2027 and project.gyro()["type"].lower().startswith("canandgyro") and os.name == "nt":
        out.append("This robot's gyro is a Canandgyro, and ReduxLib 2027 opens it only through Linux's SocketCAN: "
                   "on Windows the robot program crashes as the simulator starts. Give the simulator another gyro "
                   "type, as YAGSL's own examples do, or simulate on Linux.")
    return out


def lint(project, battery=None):
    """Every config check's findings. ``battery`` is ``(r_ohm, words)`` for the current budget (the
    battery measured for this robot, brownout.battery_for_budget); None plans with a good one."""
    p = project
    F = []
    names = p.module_names()
    mods = {n: p.module(n) for n in names}

    # ---- module geometry and naming
    for n, m in mods.items():
        loc = m.get("location", {})
        front, left = loc.get("front", 0), loc.get("left", 0)
        nl = n.lower()
        want_front = 1 if "front" in nl else -1 if ("back" in nl or "rear" in nl) else 0
        want_left = 1 if "left" in nl else -1 if "right" in nl else 0
        if (want_front and front * want_front <= 0) or (want_left and left * want_left <= 0):
            F.append(_f("error", "location_sign", f"{n}: location does not match its name",
                        f"{n} is at front={front}, left={left}. +front is toward the front of the "
                        "robot and +left toward its left. A swapped sign makes the kinematics send "
                        "this corner the wrong speed whenever the robot turns."))
    # YAGSL's module locations are inches; no FRC drive train has its wheels within 2 in of its center.
    spans = [max(abs(m.get("location", {}).get("front", 0)), abs(m.get("location", {}).get("left", 0)))
             for m in mods.values()]
    if spans and 0 < max(spans) < 2:
        F.append(_f("error", "location_units", "Module locations look like meters",
                    f"The largest is {max(spans):g}: YAGSL's module files take inches, so this is a "
                    "robot about an inch across, and every turn is wrong. Measure axle center to axle "
                    "center, halve it, and write it in inches (12 for a wheel 12 in from the center)."))

    # ---- inversions
    drive_inv = {n: bool(m.get("inverted", {}).get("drive", False)) for n, m in mods.items()}
    if len(set(drive_inv.values())) > 1:
        majority = max(set(drive_inv.values()), key=list(drive_inv.values()).count)
        odd = [n for n, v in drive_inv.items() if v != majority]
        F.append(_f(
            "warn", "drive_inversion_mixed",
            f"Drive inversion differs on {', '.join(odd)}",
            "Identical modules should all have the same drive inversion. One that differs is the "
            "classic sign of an absolute-encoder offset that is 180 degrees out: the wheel points "
            "backwards, so it was 'fixed' by inverting the motor. It drives, but the module's angle "
            "reads 180 degrees wrong, which confuses odometry and every tool that reads it. Redo "
            "that module's offset with the bevel gear facing the same way as the others, then set "
            "its drive inversion to match the rest.",
            {"kind": "guide", "step": "offsets", "symptom": "wheel_backwards"}, inversions=drive_inv))
    for key in ("absoluteEncoderInverted",):
        vals = {n: bool(m.get(key, False)) for n, m in mods.items()}
        if len(set(vals.values())) > 1:
            F.append(_f("warn", "abs_inversion_mixed", f"{key} differs between modules",
                        "Identical modules read their absolute encoders the same way. A different one "
                        "steers backwards: it turns away from its target and never settles.",
                        evidence_values=vals))
    vals = {n: bool(m.get("inverted", {}).get("angle", False)) for n, m in mods.items()}
    if len(set(vals.values())) > 1:
        F.append(_f("warn", "angle_inversion_mixed", "Steering motor inversion differs between modules",
                    "Identical modules turn their steering motors the same way. A different one fights "
                    "its own encoder and runs away.", evidence_values=vals))

    # ---- offsets
    offs = p.offsets()
    seen = {}
    for n, o in offs.items():
        key = round(o % 360, 1)
        seen.setdefault(key, []).append(n)
    dup = [v for v in seen.values() if len(v) > 1]
    if dup:
        F.append(_f("warn", "offsets_duplicate",
                    f"Modules share an identical offset: {'; '.join(', '.join(d) for d in dup)}",
                    "Two hand-measured offsets agreeing to a tenth of a degree is very unlikely. "
                    "Usually one was copied from the other. Capture fresh offsets with the tool.",
                    {"kind": "guide", "step": "offsets"}, offsets=offs))
    round_ones = [n for n, o in offs.items() if abs(o % 90) < 1e-9]
    steer_ratio = ((p.phys.get("conversionFactors") or {}).get("angle") or {}).get("gearRatio")
    from . import ratios as _R
    if round_ones and len(round_ones) >= 2 and _R.family(steer_ratio) != "maxswerve":
        # (MAXSwerve modules zeroed with REV's Hardware Client sit at whole quarter turns by design.)
        F.append(_f("info", "offsets_round",
                    f"Offsets that are exact multiples of 90: {', '.join(round_ones)}",
                    "Real measured offsets are rarely whole quarter turns. These may be template or "
                    "placeholder values. If the wheels line up perfectly, fine - otherwise capture "
                    "them.", {"kind": "guide", "step": "offsets"}, offsets=offs))

    # ---- ramp rates (YAGSL 2027 has none)
    y27 = p.yagsl_year == 2027
    ramp = p.phys.get("rampRate", {})
    team_ramp = revspecs.STEER_RAMP_S
    if not y27 and float(ramp.get("angle", 0)) > team_ramp + 0.02:
        F.append(_f(
            "warn", "steer_ramp",
            f"Steering ramp rate is {ramp.get('angle')} s",
            "YAGSL applies the ramp rate to the closed loop as well as open loop, so every steering "
            f"correction is slew-limited: added lag in a position loop. Our robots run {team_ramp:g} s, the "
            "steadiest found so far (lower jittered); more than that adds lag nothing has been found to repay.",
            {"kind": "edit", "file": "modules/physicalproperties.json", "path": ["rampRate", "angle"],
             "value": team_ramp}))
    elif not y27 and float(ramp.get("angle", 0)) < team_ramp - 0.02:
        F.append(_f(
            "info", "steer_ramp_low",
            f"Steering ramp rate is {ramp.get('angle')} s",
            f"Under {team_ramp:g} s our robots' steering jittered. If a wheel shakes while it holds an "
            f"angle, {team_ramp:g} s steadied it there; if it holds steady, a lower ramp corrects faster.",
            {"kind": "edit", "file": "modules/physicalproperties.json", "path": ["rampRate", "angle"],
             "value": team_ramp}))
    if not y27 and float(ramp.get("drive", 0)) > 0.1:
        F.append(_f(
            "info", "drive_ramp",
            f"Drive ramp rate is {ramp.get('drive')} s",
            "The ramp slows the velocity loop's corrections too, which PathPlanner sees as lag. The "
            "current limit is what keeps the wheels from slipping. 0.05 s is usually enough.",
            {"kind": "edit", "file": "modules/physicalproperties.json", "path": ["rampRate", "drive"],
             "value": 0.05}))

    # ---- steering feedback
    # (YAGSL 2027 has no factor, and an attached absolute encoder is always the SPARK's own sensor.)
    angle_factor = float(p.phys["conversionFactors"]["angle"].get("factor", 0) or 0)
    attached = not y27 and all(m.get("encoder", {}).get("type") == "attached" for m in mods.values())
    sync = bool((p.tune.get("encoderAutoSync") or {}).get("enabled"))
    if attached and angle_factor != 360 and not sync:
        F.append(_f(
            "info", "steer_feedback",
            "Steering runs on the motor encoder, set once at boot and never re-checked",
            "With the absolute encoder plugged into the SPARK and the steering factor computed from "
            "the gear ratio, YAGSL closes the steering loop on the NEO 550's own encoder, copied from "
            "the absolute encoder at startup. If that read is bad, or a gear skips, the module points "
            "wrong until the next reboot. The fix, tested on blocks first: turn on encoderAutoSync "
            "in slothtune.json, which copies the absolute angle in again whenever the modules are "
            "still. Steering on the absolute encoder itself is not an option on YAGSL 2026: a SPARK "
            "refuses the offset YAGSL sends it.",
            {"kind": "edit", "file": "slothtune.json", "path": ["encoderAutoSync", "enabled"],
             "value": True}))
    if not y27 and angle_factor == 360:
        # Decision 471. Until 12-26 this asked for steerFeedback "absolute" beside the 360; that pair is
        # what a SPARK refuses (12-05), so the fix now takes the 360 out.
        pushes = (p.tune.get("steerFeedback") or "motor") == "absolute"
        geared = bool(p.phys["conversionFactors"]["angle"].get("gearRatio"))
        F.append(_f(
            "error", "steer_factor_360",
            "Steering factor is 360: a SPARK can't steer on its absolute encoder with YAGSL 2026",
            "With factor 360 YAGSL points the SPARK's steering loop at the absolute encoder. "
            + ("steerFeedback \"absolute\" then sends each module's offset to its SPARK in degrees; a SPARK "
               "takes 0 to 1 of a turn and refuses it. Sloth Tune's library catches that and puts every "
               "module back on its motor encoder; without the library the robot code stops at startup. "
               if pushes else
               "Without steerFeedback \"absolute\" the offset stays in software, so every module points off "
               "by its own offset; with it, the SPARK refuses the offset, which YAGSL sends in degrees. ")
            + "Set the factor back to 0, so YAGSL works it out from the gear ratio and steers on the motor "
            "encoder. To keep the two encoders together, turn on encoderAutoSync."
            + (" steerFeedback \"absolute\" then does nothing: set it to \"motor\"." if pushes else ""),
            {"kind": "edit", "file": "modules/physicalproperties.json",
             "path": ["conversionFactors", "angle", "factor"], "value": 0} if geared else
            {"kind": "manual", "file": "modules/physicalproperties.json",
             "instruction": "set conversionFactors.angle to {\"gearRatio\": the steering ratio, \"factor\": 0}"}))

    # ---- "f" does nothing on a SPARK in YAGSL 2026.4
    for loop in ("drive", "angle"):
        f = float(p.pidf.get(loop, {}).get("f", 0) or 0)
        if f:
            F.append(_f("info", f"{loop}_f_ignored", f"pidfproperties {loop}.f = {f} does nothing",
                        "YAGSL 2026.4 never sends f to a SPARK. The drive feedforward comes from the "
                        "module feedforward (kS, kV, kA), which the tool measures and stores in "
                        "slothtune.json."))

    # ---- gains sanity
    dk = p.drive_kind()
    d_p = float(p.pidf.get("drive", {}).get("p", 0) or 0)
    d_d = float(p.pidf.get("drive", {}).get("d", 0) or 0)
    if dk:
        vmax = p.max_module_speed()
        kv_duty = 1.0 / vmax  # duty per (m/s) the feedforward supplies
        if 0 <= d_p < 0.05 * kv_duty:      # below 0 is a slip, and settingcheck says so
            F.append(_f("info", "drive_p_tiny", f"Drive kP {d_p:g} barely corrects anything",
                        f"At 1 m/s of error it adds {d_p * 100:.2f}% output; the feedforward alone "
                        f"is {kv_duty * 100:.0f}% per m/s. The drive is effectively open loop: fine "
                        "if the feedforward is measured, slow and battery-sensitive if not. Measure "
                        "the feedforward, then tune kP (around 0.04 to start)."))
        if d_p > 2.0 * kv_duty or d_d > 0.05:
            F.append(_f("warn", "drive_p_hot", f"Drive kP {d_p:g}, kD {d_d:g} is very aggressive",
                        f"kP {d_p:g} is {d_p / kv_duty:.1f}x the feedforward's own slope. The speed "
                        f"comes from {revspecs.drive_speed_sensor(dk)[3]}, measured a little late, "
                        "so a gain this large turns every bump and flicker into a voltage kick: the "
                        "drive buzzes and overshoots, and kD on a velocity loop multiplies it. Expect "
                        "twitchy, hot drive motors.",
                        {"kind": "tune", "loop": "drive"}))
    a_p = float(p.pidf.get("angle", {}).get("p", 0) or 0)
    if 0 < a_p < 0.015:
        F.append(_f("info", "steer_p_soft", f"Steering kP {a_p:g} may be soft on carpet",
                    f"Carpet scrub holds a wheel still until kP times the error overcomes it. At kP "
                    f"{a_p:g}, small corrections can stop a few degrees short on the floor, and each "
                    "degree is about 2 in of sideways drift per 10 ft. Measure it: run steer_step "
                    "on the floor.", {"kind": "tune", "loop": "steer"}))

    # ---- current limits and traction
    mass, mass_src = p.mass()
    mu = p.grip(1.1)
    lim = p.phys.get("currentLimit", {})
    d_lim, a_lim = float(lim.get("drive", 40)), float(lim.get("angle", 20))
    if dk:
        slip = traction_current(dk, p.drive_gear(), p.wheel_d_in(), mass, mu)
        rec = 5 * round(0.85 * slip / 5)
        if d_lim > 1.1 * slip:
            assumed = "assumed" in str(mass_src)
            F.append(_f(
                "info" if assumed else "warn", "drive_current_over_traction",
                f"Drive current limit {d_lim:.0f} A may be above where the wheels slip (about {slip:.0f} A)",
                f"An estimate from {U.mass(mass)} ({mass_src}) and a datasheet grip of {mu}: each wheel "
                f"should break loose near {slip:.0f} A. Above that, hard acceleration only spins the "
                "wheels and odometry counts distance the robot never covered. Don't change the limit "
                "from this estimate: the slip test measures it on your carpet and recommends the "
                "number.", {"kind": "tune", "loop": "slip"}))
        elif 0 < d_lim < 0.6 * slip:
            F.append(_f("info", "drive_current_low",
                        f"Drive current limit {d_lim:.0f} A leaves acceleration on the table",
                        f"Wheels would grip up to about {slip:.0f} A. Fine if brownouts are the worry."))
    # ---- decision 338: the current budget, the lowest voltage the robot's limits allow
    from . import brownout as _BO
    F.extend(_BO.findings(p, *(battery or (None, None))))
    # ---- every module the same motors, offsets in a turn, a ratio REV sells
    for part in ("drive", "angle"):
        types = {n: (m.get(part) or {}).get("type") for n, m in mods.items()}
        if len(set(types.values())) > 1:
            F.append(_f("error", f"modules_mixed_{part}_types",
                        f"The modules' {'drive' if part == 'drive' else 'steering'} motor types differ: "
                        + ", ".join(f"{n} {t}" for n, t in types.items()),
                        "YAGSL builds each module from its own file; a module with another type gets another "
                        "controller and another free speed. Make them match what is fitted (Motors tab)."))
    for n, o in offs.items():
        if not (0 <= o < 360):
            F.append(_f("warn", "offset_out_of_range", f"{n}'s offset is {o:g}°",
                        "An offset is an angle within one turn, 0 to 360. YAGSL wraps it, but a number outside "
                        "that range is usually a typo or a copy from another robot: capture it again.",
                        {"kind": "guide", "step": "offsets"}))
    drive_ratio = ((p.phys.get("conversionFactors") or {}).get("drive") or {}).get("gearRatio")
    if _R.family(steer_ratio) == "maxswerve" and drive_ratio and not _R.candidates(float(drive_ratio), "maxswerve", 0.005):
        F.append(_f("warn", "drive_ratio_not_sold", f"Drive gear ratio {drive_ratio}:1 isn't one REV sells for MAXSwerve",
                    "REV sells " + ", ".join(f"{r:.2f}" for _, r in _R.MAXSWERVE_DRIVE) + ". Count the pinion's "
                    "teeth and set the matching ratio: every distance and speed scales with it."))

    # ---- a velocity setpoint the motor can never reach (Peashooter's shootX asked a Vortex for 9999 rpm)
    from . import designcheck as _DC, revspecs as _RS
    kinds = {"VORTEX": "vortex", "NEO_550": "neo550", "NEO_V1_1": "neo", "NEO_2_0": "neo", "NEO_UNKNOWN": "neo"}
    for fname, src in (p.java or {}).items():
        if "velocityConversionFactor" in src:
            continue  # setpoints in its own units, not motor rpm
        ks = [kinds[k] for k in re.findall(r"MotorKind\.(\w+)", src) if k in kinds]
        if not ks:
            continue
        free = max(_RS.MOTORS[k]["free_rpm"] for k in ks)
        label = _RS.MOTORS[max(ks, key=lambda k: _RS.MOTORS[k]["free_rpm"])]["label"]
        for sp in _DC.velocity_setpoints(src):
            if sp > free:
                F.append(_f("error", "setpoint_unreachable",
                            f"{os.path.basename(fname)} asks for {sp:g} rpm; a {label} tops out at {free} rpm",
                            "The loop runs the motor flat out and never gets there, so it never settles and every "
                            "shot is different. Pick a speed the motor can hold with margin (about 80% of free "
                            "speed), or gear it differently: a ReCalc or AMBcalc link in Config shows what the "
                            "mechanism can reach."))

    # ---- the team's current policy (Stuart, 2026-10): Vortex 80, NEO 1.1 60, NEO 2.0 80, NEO 550 20
    inventory = p.tune.get("motors", {}) if isinstance(p.tune.get("motors"), dict) else {}
    for key, what in (("guard", "the motor guard (heat, stall and failure protection)"),
                      ("enforcePolicy", "the team's current-limit policy")):
        if inventory.get(key) is False:
            F.append(_f("error", f"slothtune_{key}_off", f"slothtune.json turns off {what}",
                        f'"motors": {{"{key}": false}} switches it off on every motor, and nothing on the robot '
                        "says so. Remove it before the robot drives in a match.",
                        {"kind": "edit", "file": "slothtune.json", "path": ["motors", key], "value": True}))
    for part, kind, limit, key in (("drive", dk, d_lim, "drive"), ("steer", p.steer_kind(), a_lim, "angle")):
        mk = C.motor_kind_from_text(inventory.get(part) or {"neo550": "neo550", "vortex": "vortex",
                                                            "neo": "neo"}.get(kind or "", ""))
        if kind not in ("neo550", "vortex", "neo"):
            continue
        label, policy = C.MOTOR_KINDS[mk][0], C.MOTOR_KINDS[mk][1]
        if limit > policy:
            unknown = (" A NEO V1.1 and a NEO 2.0 look identical to the robot; if these are NEO 2.0s"
                       f", say so in slothtune.json (\"motors\": {{\"{part}\": \"NEO 2.0\"}}) and"
                       " the policy is 80 A." if mk == "NEO_UNKNOWN" else "")
            F.append(_f(
                "warn", f"{part}_current_over_policy",
                f"{'Drive' if part == 'drive' else 'Steering'} current limit {limit:.0f} A is over the "
                f"{policy} A policy for a {label}",
                f"The team limits a {label} to {policy} A. The motor guard lowers it at every boot and "
                f"says so; set it here so the code and the robot agree.{unknown}",
                {"kind": "edit", "file": "modules/physicalproperties.json",
                 "path": list(p.key_path("modules/physicalproperties.json", ("currentLimit", key))), "value": policy}))
    if a_lim < 15:
        F.append(_f("info", "steer_current", f"Steering current limit {a_lim:.0f} A",
                    "Below about 15 A a NEO 550 steers sluggishly on carpet."))

    # ---- the max speed handed to YAGSL
    ms, where, literal = p.create_swerve_max_speed()
    vmax = p.max_module_speed()
    if ms is not None and A_finite(vmax):
        if ms > 1.3 * vmax:
            F.append(_f(
                "error", "max_speed_unreal",
                f"{where} gives YAGSL a max speed of {U.speed(ms)} ({ms:g} m/s in the code); the modules "
                f"top out at {U.speed(vmax)}",
                f"YAGSL desaturates to the real module speed, so nothing breaks outright, but "
                f"anything that scales a stick by getMaximumChassisVelocity() asks for {U.speed(ms)}: "
                f"full speed arrives at about {100 * vmax / ms:.0f}% stick, so fine control is gone, "
                "and when translation is saturated the desaturation shrinks rotation with it - the "
                "robot will not turn while driving. Pass the real top speed to createSwerveDrive: "
                f"{vmax * 0.95:.1f}, in the m/s the code takes ({U.speed(vmax * 0.95, 1)}).",
                {"kind": "manual", "file": where,
                 "instruction": f"change createSwerveDrive({literal}, ...) to createSwerveDrive({vmax * 0.95:.1f}, ...)"},
                literal=literal, value=ms, module_free_speed=vmax))
        elif ms < 0.6 * vmax:
            F.append(_f("info", "max_speed_low", f"Max speed {U.speed(ms)} is well under {U.speed(vmax)}",
                        "Deliberate speed limits are fine; just know this one is in effect."))

    # ---- CAN IDs (2027: one ID may be used once on each of SystemCore's buses)
    if not y27:
        for cid, users in sorted(p.can_ids().items()):
            if len(users) > 1:
                F.append(_f("error", "can_duplicate", f"CAN ID {cid} used twice: {', '.join(users)}",
                            "Two devices on one ID answer each other's messages; both misbehave."))
    else:
        yagsl = p.can_devices()
        mine = {who for _, _, who in yagsl}
        by_bus = {}
        for port, cid, who in yagsl:
            by_bus.setdefault((port, cid), []).append(who)
        for (port, cid), users in sorted(by_bus.items(), key=lambda kv: (kv[0][0] is None, kv[0][0] or 0, kv[0][1])):
            if len(users) > 1:
                on = f" on {bus_name(port)}" if port is not None else ""
                F.append(_f("error", "can_duplicate", f"CAN ID {cid} used twice{on}: {', '.join(users)}",
                            "Two devices on one ID on the same bus answer each other's messages; both misbehave."))
        # The code's own devices: which bus each is on isn't read from the code, so any match counts.
        for cid, users in sorted(p.can_ids().items()):
            code = [u for u in users if u not in mine]
            if code and len(users) > 1:
                F.append(_f("error", "can_duplicate", f"CAN ID {cid} used twice: {', '.join(users)}",
                            "Two devices on one ID answer each other's messages if they share a bus. Give one "
                            "of them another ID, or check they are on different buses."))

    # ---- PathPlanner agreement (the whole check lives in ppcheck)
    from . import ppcheck

    for f in ppcheck.check(p)["findings"]:
        lvl, title, why, fix = f["level"], f["title"], f["why"], {"kind": "pathplanner"}
        if lvl == "info":
            continue
        if f["kind"] == "names":
            F.append(_f(lvl, "pathplanner_names", title, why, fix))
        elif f["kind"] == "limits":
            F.append(_f(lvl, "pathplanner_limits", title, why, fix))
        elif "default" in title:
            F.append(_f(lvl, "pathplanner_defaults", title, why, fix))
        else:
            F.append(_f(lvl, "pathplanner_mismatch", title, why, fix))
    F.extend(first_auto_findings(p))
    from . import loopcode
    F.extend(loopcode.findings(p))   # decision 530: a mechanism's closed loop, before anything moves

    # ---- library versions and the 2027 road
    yv = yagsl_vendordep(p.vendordeps)
    parts = version_tuple(yv)
    if parts and parts > YAGSL_SCHEMA_MAX:
        F.append(_f("error", "yagsl_schema",
                    f"YAGSL {yv} is newer than these tools know, and may use JSON names they don't read yet",
                    "YAGSL's loader skips names it doesn't know without a word, so a renamed field just stops "
                    "working. These tools know YAGSL 2026 and YAGSL 2027 up to 2026.12. Check YAGSL's "
                    "upgrade notes before trusting a config check here."))
    gyro = p.gyro()
    imu, imu_cfg, key = gyro["type"], gyro, gyro["key"]
    if imu.lower() in ("canandgyro", "canandgyro_can"):
        if imu_cfg.get("id") in (0, None):
            F.append(_f("warn", "canandgyro_id_0", "The Canandgyro is set to CAN ID 0",
                        "A new Canandgyro comes as ID 0, and Redux advise against using 0. Give it its own ID in "
                        f"Alchemist (docs/GYRO_CANANDGYRO.md), then put that ID in swervedrive.json's {key}.id."))
        # 2026 opens it on the controller's one bus whatever canbus says; 2027 honors canbus.
        if not y27 and str(imu_cfg.get("canbus") or "").strip():
            F.append(_f("info", "canandgyro_canbus", f"imu.canbus is \"{imu_cfg.get('canbus')}\": YAGSL 2026.4.1 ignores it",
                        "It always opens the Canandgyro on the robot controller's own CAN bus, and the Canandgyro "
                        "can't work on a CANivore (it isn't CAN FD). Wire it to the main bus."))
        if y27:
            F.append(_f("info", "canandgyro_sim_windows", "The Canandgyro crashes the simulator on Windows",
                        "ReduxLib 2027 opens its devices only through Linux's SocketCAN, so on a Windows or Mac "
                        "laptop the robot program stops as soon as the simulator starts. The robot itself is "
                        "fine. To practice in the simulator, give the simulator another gyro type (YAGSL's own "
                        "examples do), or use a Linux laptop."))
    if not y27 and "spi" in imu.lower():
        F.append(_f("info", "imu_spi_2027", f"Gyro is {imu}: there is no SPI on SystemCore",
                    "The 2027 control system has no MXP or SPI port. Plan on its onboard IMU (YAGSL "
                    "2027 type 'systemcore_internal') or a CAN gyro. See docs/MIGRATION_2027.md."))
    F.extend(year_findings(p))
    F.extend(settingcheck.check(p.data, p.module_names(), p.yagsl_year))   # decision 589

    mark_known_failures(F, p.tune.get("knownFailures"))
    order = {"error": 0, "warn": 1, "info": 2}
    F.sort(key=lambda f: order[f["level"]])
    return F


def mark_known_failures(findings, known):
    """Decision 175: a failure the team has seen and will fix later stays a failure, marked ``known`` with the
    reason from slothtune.json's ``knownFailures`` ({"id", "match", "why"}; ``match``: text in the title).
    A check that reads every finding (robot_day.ps1's Ready line) can then tell old news from new."""
    for k in known or []:
        if not isinstance(k, dict) or not k.get("id"):
            continue
        for f in findings:
            if f["id"] == k["id"] and str(k.get("match") or "") in f["title"]:
                f["known"] = str(k.get("why") or "known: fix later")
                if "Known, to fix later:" not in f["why"]:
                    f["why"] += " Known, to fix later: " + f["known"]


def A_finite(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def summary(project):
    p = project
    dk, sk = p.drive_kind(), p.steer_kind()
    mass, src = p.mass()
    mu = p.grip(1.1)
    out = {
        "project": p.name, "team": p.team, "modules": p.module_names(),
        "drive_motor": dk, "steer_motor": sk, "drive_gear": p.drive_gear(),
        "steer_gear": p.steer_gear(), "wheel_diameter_in": p.wheel_d_in(),
        "max_module_speed_mps": p.max_module_speed(), "mass_kg": mass, "mass_source": src,
        "mass_parts": p.mass_parts(),
        "offsets": p.offsets(), "pidf": p.pidf, "ramp": p.phys.get("rampRate"),
        "current_limit": p.phys.get("currentLimit"), "vendordeps": p.vendordeps,
        "kv_nominal": 12.0 / p.max_module_speed() if dk else None,
        "yagsl_year": p.yagsl_year,
    }
    if dk:
        out["traction_current_a"] = traction_current(dk, p.drive_gear(), p.wheel_d_in(), mass, mu)
    ms = p.create_swerve_max_speed()
    out["create_swerve_max_speed"] = {"value": ms[0], "file": ms[1], "literal": ms[2]}
    return out


def find_projects(repo_root):
    out = []
    for d in sorted(os.listdir(repo_root)):
        if os.path.isdir(os.path.join(repo_root, d, "src", "main", "deploy", "swerve")):
            out.append(os.path.join(repo_root, d))
    return out
