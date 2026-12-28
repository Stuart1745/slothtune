"""Where CAN and power faults come from: a map of the robot's wiring, and rules that read it.

**The map** (``<robot>/src/main/deploy/wiring.json``, versioned with the robot) says, for each CAN
bus, the order the devices sit in along the daisy chain, which device ends the chain with its
terminator, which PDH port feeds each controller, and how long the cable segments are. It starts
pre-filled from the code - YAGSL's module files, every ``new SparkMax(id)`` / ``new SparkFlex(id)``,
the PDH - with the chain in CAN-ID order and marked unconfirmed, because the real order cannot be
read electrically: CAN has no notion of position. A student confirms it by looking, once.

**The rules** turn what the robot reports into where to look:

* A controller passes CAN straight through, even unpowered. So **one device missing on its own,
  with its neighbors present, is that device**: its power (PDH port, breaker, leads) or the
  controller itself. **Everything from some point to the end of the chain missing together is the
  cable or plug at that point** - and that break also cuts the far terminator off, so the devices
  still connected see errors.
* **Devices silent together on one bus are past a cut** (decision 271): one finding naming the cable
  before the first of them, on that bus (decision 274: a SystemCore has up to five buses, each with
  its own counters). With the chain order unconfirmed it says only what is certain - these are past
  the cut, follow the cable from the controller - and when the map puts a device still heard after
  them, that the map's order can't be right, with the order that fits (decision 272). Devices that
  keep dropping together while the bus counts errors are past a nicked or half-cut wire (decision 275).
* **Every controller of one swerve module missing together**, the rest of the robot still heard, is
  the cable run to that module (decision 270: a cut cable took CAN 1 and 2 off together, 12-07):
  one finding for the module, not "check its own power" for each controller.
* A controller that **rebooted** lost power, however briefly: its power leads, its PDH port or
  breaker. Many rebooting at once with the battery dipping is the main power path instead.
* A controller warning of **low supply voltage** while the PDH holds steady has too much resistance
  in its own feed: a loose Wago, a bad crimp, a breaker not seated. With a PDH port mapped, the
  voltage drop over the current measures that resistance.
* **Bus errors**: the CAN controller's receive and transmit error counters climbing, or the bus
  shutting itself down (bus-off), mean termination is missing, doubled or shorted, or a connection is
  bad. A healthy bus reads about 60 ohms between CAN-H and CAN-L with the power off - two 120 ohm
  terminators, one at each end.
* **Length**: CAN at 1 Mbit/s is specified to 40 m; a robot never gets near that, so length is
  reported, and only flagged far beyond what a robot needs.
"""

from __future__ import annotations

import json
import math
import os
import re

from . import badfile, units as U

DEFAULT_SEGMENT_M = 0.5
MAX_BUS_M = 40.0          # ISO 11898 high-speed CAN at 1 Mbit/s
LONG_BUS_M = 20.0         # unusual on a robot; worth a look
# Ohms, PDH to controller and back. A good 12 AWG run of about a meter each way, its PDH port and its
# plugs lose 0.015 to 0.025. Decision 395: the one limit, for the wiring check and the logs' (buildquality).
FEED_R_WARN = 0.040
FEED_R_BAD = 0.070


def _times(n):
    n = int(n)
    return "once" if n == 1 else f"{n} times"


def _level(lvl, title, why, where=None, fix=None):
    d = {"level": lvl, "title": title, "why": why}
    if where:
        d["where"] = where
    if fix:
        d["fix"] = fix
    return d


# ============================================================================ discovery


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _yagsl_port(y27, cfg):
    """The SystemCore port (0-4 for S0-S4) a YAGSL 2027 device's canbus names; None in 2026 (one bus),
    for a Motioncore bus or a name."""
    if not y27:
        return None
    from .yagslcfg import can_port
    try:
        port = can_port((cfg or {}).get("canbus"))
    except ValueError:
        return None
    return port if port is not None and port <= 4 else None


def discover(project):
    """Every CAN device the robot code names, as dicts: name, kind, can_id, model, source, and for a
    YAGSL 2027 device the SystemCore ``port`` its canbus names."""
    out = []
    y27 = getattr(project, "yagsl_year", 2026) == 2027

    def add(d, cfg):
        port = _yagsl_port(y27, cfg)
        if port is not None:
            d["port"] = port
        out.append(d)

    for n in project.module_names():
        mod = project.module(n)
        for part, label in (("drive", "drive"), ("angle", "steer")):
            m = mod.get(part) or {}
            add({"name": f"{n} {label}", "kind": "controller", "can_id": _int(m.get("id")),
                 "model": m.get("type", ""), "source": f"swerve/modules/{n}.json"}, m)
        enc = project.encoder(n) if hasattr(project, "encoder") else (mod.get("encoder") or {})
        t = str(enc.get("type") or "")
        # 2027: only a _can encoder is on CAN (attached, SmartIO and analog ones are not).
        on_can = t.endswith("_can") if y27 else (
            enc.get("type") not in (None, "attached", "none", "sparkmax_attached", "sparkflex_attached"))
        if on_can:
            add({"name": f"{n} encoder", "kind": "encoder", "can_id": _int(enc.get("id")),
                 "model": enc.get("type", ""), "source": f"swerve/modules/{n}.json"}, enc)
    sd = project.data.get("swervedrive.json") or {}
    imu = (sd.get("gyro") if y27 else sd.get("imu")) or sd.get("imu") or {}
    if (imu.get("type") and "spi" not in imu["type"] and "usb" not in imu["type"] and "mxp" not in imu["type"]
            and imu["type"] not in ("systemcore_internal", "custom")):
        add({"name": "gyro", "kind": "gyro", "can_id": _int(imu.get("id")), "model": imu["type"],
             "source": "swerve/swervedrive.json"}, imu)
    for rel, src in project.java.items():
        if "Drive.java" in rel:
            continue
        consts = {k: int(v) for k, v in re.findall(r"\b([A-Z_][A-Z0-9_]*)\s*=\s*(\d+)\s*;", src)}
        names = dict((var, label) for label, var in re.findall(r'\.watch\(\s*"([^"]+)"\s*,\s*(\w+)', src))
        for var, cls, arg in re.findall(r"(\w+)\s*=\s*new\s+(Spark(?:Max|Flex))\(\s*(\w+)", src):
            cid = _int(arg) if arg.isdigit() else consts.get(arg)
            out.append({"name": names.get(var, f"{os.path.splitext(os.path.basename(rel))[0]} {var}"),
                        "kind": "controller", "can_id": cid, "model": cls,
                        "source": os.path.basename(rel)})
    return out


def _design(project):
    """The robot's design file, or None (imported here: design.py imports this module)."""
    from . import design
    try:
        return design.load(project)
    except (OSError, ValueError):
        return None


def _design_bus(design, name):
    """Which of the design's CAN buses a device is on, by its name; None if the design doesn't say."""
    for m in (design or {}).get("motors") or []:
        if m.get("name") == name:
            return (m.get("motor") or {}).get("canbus")
    return None


def bus_colors(m, design=None):
    """Each bus's cable color, by name: the map's own, else the design's bus of the same name, else
    the design's bus in the same place, else yellow then the next unused. CAN-L is green on all."""
    from .design import BUS_COLORS
    dbuses = (design or {}).get("canBuses") or []
    by_name = {b.get("name"): b.get("color") for b in dbuses}
    out, used = [], set()
    for i, b in enumerate(m.get("buses") or []):
        c = b.get("color") or by_name.get(b.get("name")) or (dbuses[i].get("color") if i < len(dbuses) else None)
        if c not in BUS_COLORS or c in used:
            c = next((k for k in BUS_COLORS if k not in used), "yellow")
        out.append(c)
        used.add(c)
    return out


def bus_labels(m, design=None):
    """Each bus's label (Drive train, Intake): the map's own, else the design's bus of the same name."""
    by_name = {b.get("name"): b.get("label") for b in ((design or {}).get("canBuses") or [])}
    return [b.get("label") or by_name.get(b.get("name")) or "" for b in m.get("buses") or []]


def default_map(project):
    devices = [d for d in discover(project) if d["can_id"] is not None]
    devices.sort(key=lambda d: d["can_id"])
    design = _design(project)
    dbuses = (design or {}).get("canBuses") or []
    if len(dbuses) > 1:
        # Several buses (a SystemCore robot): one chain each, every device on its designed bus.
        first = dbuses[0].get("name")
        buses = []
        for b in dbuses:
            on = [d["name"] for d in devices if (_design_bus(design, d["name"]) or first) == b.get("name")]
            pdh_bus = ((design.get("pdh") or {}).get("canbus") or first) == b.get("name")
            buses.append({"name": b.get("name"), "label": b.get("label") or "", "color": b.get("color"),
                          "chain": ["roboRIO"] + on + (["PDH"] if pdh_bus else []), "orderConfirmed": False, "segmentLengthsM": {}})
            if b.get("port"):
                buses[-1]["port"] = b.get("port")
        out = {
            "_readme": "The robot's wiring for Sloth Tune's Wiring tab: one entry per CAN bus, each with its "
                       "cable color (CAN-H; CAN-L is green on every bus). 'chain' is the order devices sit along "
                       "that bus from the robot controller to the far end; check it on the robot and set "
                       "orderConfirmed. pdhPorts: which PDH port feeds each controller.",
            "pdh": {"model": "REV PDH", "canId": 1, "terminationOn": True},
            "buses": buses, "pdhPorts": {}, "extraDevices": []}
        _from_design(out, design)
        return out
    return {
        "_readme": "The robot's wiring for Sloth Tune's Wiring tab. 'chain' is the order devices "
                   "sit along the CAN cable from the roboRIO to the far end; check it on the robot and "
                   "set orderConfirmed. pdhPorts: which PDH port feeds each controller.",
        "pdh": {"model": "REV PDH", "canId": 1, "terminationOn": True},
        "buses": [{
            "name": "roboRIO CAN",
            "chain": ["roboRIO"] + [d["name"] for d in devices] + ["PDH"],
            "orderConfirmed": False,
            "segmentLengthsM": {},
            "color": (dbuses[0].get("color") if dbuses else None) or "yellow",
            "label": (dbuses[0].get("label") if dbuses else None) or "",
        }],
        "pdhPorts": {},
        "extraDevices": [],
    }


def _from_design(m, design):
    """What the design file says that the map needs on the robot (decision 274): which SystemCore port
    each bus is plugged into, and that the controller is a SystemCore. Set only where the map is silent."""
    if not design:
        return
    if str(design.get("controller") or "").lower() == "systemcore":
        m.setdefault("controller", "SystemCore")
    by_name = {b.get("name"): b for b in design.get("canBuses") or [] if b.get("name")}
    for b in m.get("buses") or []:
        p = (by_name.get(b.get("name")) or {}).get("port")
        if p and not b.get("port"):
            b["port"] = p


def map_path(project):
    return os.path.join(project.path, "src", "main", "deploy", "wiring.json")


def saved_map(project, strict=False):
    """The map in the robot's files, or None. One that can't be read (decision 582) is none here, as it is
    to the robot; ``strict`` raises instead, for a save that would write over it."""
    if not os.path.exists(map_path(project)):
        return None
    try:
        return badfile.check(project.path, "wiring.json", within=badfile.DEPLOY)[1]
    except badfile.BadFile:
        if strict:
            raise
        return None


def load_map(project):
    """The robot's map, or a fresh one from the code. New devices in the code are added unconfirmed."""
    m = saved_map(project) or default_map(project)
    if not (isinstance(m.get("buses"), list) and m["buses"]):   # a map with no bus in it
        m["buses"] = default_map(project)["buses"]
    known = {name for bus in m["buses"] for name in bus["chain"]}
    design = _design(project)
    _from_design(m, design)
    for d in discover(project):
        if d["can_id"] is not None and d["name"] not in known:
            # On its designed bus when the design says which; else on the bus plugged into the
            # SystemCore port its YAGSL 2027 canbus names (S0-S4); else the first.
            want = _design_bus(design, d["name"])
            bus = (next((b for b in m["buses"] if want and b.get("name") == want), None) or
                   next((b for i, b in enumerate(m["buses"]) if d.get("port") is not None and bus_port(b, i) == d["port"]),
                        m["buses"][0]))
            chain = bus["chain"]
            chain.insert(len(chain) - 1 if chain and chain[-1] == "PDH" else len(chain), d["name"])
            bus["orderConfirmed"] = False
    return m


def map_text(m):
    return json.dumps(m, indent=2) + "\n"


# What a device is, in the words on its label: YAGSL's types ("sparkflex_vortex"), the code's Java
# classes ("SparkMax") and gyro/encoder types.
CONTROLLER_NAMES = {"sparkmax": "SPARK MAX", "sparkflex": "SPARK Flex", "talonfx": "Talon FX", "talonfxs": "Talon FXS",
                    "talonsrx": "Talon SRX", "victorspx": "Victor SPX", "cancoder": "CANcoder", "canandmag": "Canandmag",
                    "pigeon2": "Pigeon 2", "pigeon": "Pigeon", "navx": "NavX", "navx_spi": "NavX", "navx_mxp_spi": "NavX",
                    "adis16470": "ADIS16470", "adxrs450": "ADXRS450", "analytical": "roboRIO's own", "canandgyro": "Canandgyro",
                    "thrifty": "Thrifty encoder", "attached": "on the motor controller", "cancoder_v6": "CANcoder"}
MOTOR_NAMES = {"neo": "NEO", "neo2": "NEO 2.0", "neo550": "NEO 550", "vortex": "NEO Vortex", "krakenx60": "Kraken X60",
               "krakenx44": "Kraken X44", "falcon500": "Falcon 500", "minion": "Minion"}


def device_type(model):
    """``"SPARK Flex · NEO Vortex"`` for ``sparkflex_vortex``, ``"SPARK MAX"`` for ``SparkMax``."""
    t = str(model or "").strip()
    key = t.lower().replace(" ", "")
    ctl, _, motor = key.partition("_")
    if ctl in CONTROLLER_NAMES and (not motor or motor in MOTOR_NAMES):
        return CONTROLLER_NAMES[ctl] + (f" · {MOTOR_NAMES[motor]}" if motor else "")
    return CONTROLLER_NAMES.get(key, t)


def devices_by_name(project, m):
    found = {d["name"]: dict(d) for d in discover(project)}
    for d in m.get("extraDevices", []):
        found[d["name"]] = dict(d)
    for d in found.values():
        d["type"] = device_type(d.get("model"))
    found["roboRIO"] = {"name": "roboRIO", "kind": "roborio", "can_id": None, "model": "roboRIO", "type": "roboRIO",
                        "source": "built in: 120 ohm terminator"}
    pdh = m.get("pdh", {})
    found["PDH"] = {"name": "PDH", "kind": "pdh", "can_id": pdh.get("canId", 1), "type": pdh.get("model", "REV PDH"),
                    "model": pdh.get("model", "REV PDH"), "source": "power distribution"}
    return found


def bus_length(bus):
    lengths = bus.get("segmentLengthsM", {})
    total = 0.0
    measured = 0
    for a, b in zip(bus["chain"], bus["chain"][1:]):
        v = lengths.get(f"{a}|{b}")
        if v is not None:
            measured += 1
            total += float(v)
        else:
            total += DEFAULT_SEGMENT_M
    return total, measured, max(0, len(bus["chain"]) - 1)


# ============================================================================ checks


def termination_verdict(ohms):
    """What a multimeter reading across CAN-H and CAN-L, robot powered off, means."""
    if ohms is None or not math.isfinite(ohms):
        return _level("info", "No reading", "Measure between CAN-H (yellow, or the bus's color) and CAN-L (green) with every "
                      "device unpowered: powered devices make the reading meaningless.")
    if ohms < 30:
        return _level("error", f"{ohms:.0f} ohms: too low",
                      "A short between CAN-H and CAN-L (a pinched or stray strand) or three or more "
                      "terminators. Look for crushed wire and for a device with termination switched on "
                      "in the middle of the chain.")
    if ohms < 50:
        return _level("warn", f"{ohms:.0f} ohms: one terminator too many",
                      "About 40 ohms is three 120 ohm terminators. Only the two ends of the chain may "
                      "terminate: the roboRIO (always on) and the far end, usually the PDH's switch.")
    if ohms <= 70:
        return _level("ok", f"{ohms:.0f} ohms: correctly terminated",
                      "Two 120 ohm terminators, one at each end. Termination is not the problem.")
    if ohms <= 150:
        return _level("error", f"{ohms:.0f} ohms: one terminator missing",
                      "About 120 ohms is one terminator. Either the far end is not terminated (the PDH's "
                      "termination switch is off, or the chain does not end at the PDH) or the cable is "
                      "broken between where you measured and one end.")
    return _level("error", f"{ohms:.0f} ohms: open",
                  "No terminator reached: a broken CAN wire right where you measured, or both ends "
                  "unterminated.")


def can_load_report(doc):
    """A can_load run (CanLoadProcedure): errors on a quiet bus, then on a loaded one. Errors that
    show only under load point at a terminator or a connection that is nearly bad; a clean result
    proves little, since a short robot bus can run cleanly with one terminator missing."""
    ch = doc.get("channels") or {}
    phase = ch.get("phase") or []
    sim = doc.get("env") == "SIM"

    def rows(p):
        return [i for i, x in enumerate(phase) if x == p]

    def col(name, idx):
        v = ch.get(name) or []
        return [v[i] for i in idx if i < len(v) and v[i] == v[i]]

    quiet, loaded = rows(0), rows(1)
    util_q = col("util", quiet)
    util_l = col("util", loaded)
    mean = lambda xs: sum(xs) / len(xs) if xs else float("nan")
    uq, ul = mean(util_q), mean(util_l)
    err = lambda idx: sum(1 for a, b in zip(col("rxerr", idx), col("txerr", idx)) if a > 0 or b > 0)
    eq, el = err(quiet), err(loaded)
    off = col("busoff", range(len(phase)))
    full = col("txfull", range(len(phase)))
    busoff = (max(off) - min(off)) if off else 0
    txfull = (max(full) - min(full)) if full else 0
    pct = lambda u: f"{u * 100:.0f}%" if u == u else "unknown"
    meter = "Take the two meter readings in the termination check, robot off, on each bus."
    F = []
    if sim:
        summary = "Simulator: there is no real bus, so only the sequence was checked."
    elif busoff:
        F.append(_level("error", f"The bus shut itself down {_times(busoff)} during the test",
                        "Transmissions kept failing: a missing or doubled terminator, CAN-H and CAN-L swapped, a short or a "
                        "break. " + meter))
        summary = "Bus-off under load."
    elif eq:
        F.append(_level("error", f"Errors even on the quiet bus ({eq} of {len(quiet)} samples)",
                        "Something is wrong now, not only under load: termination or a connection. " + meter
                        + " Then wiggle-test the plugs while watching the errors."))
        summary = f"Errors quiet and loaded ({pct(uq)} then {pct(ul)} busy)."
    elif el:
        F.append(_level("warn", f"Errors only when the bus got busy ({el} of {len(loaded)} samples at {pct(ul)})",
                        "A terminator or a connection that is nearly bad: fine when quiet, garbling frames when the bus "
                        "is busy, as it is in a match. " + meter))
        summary = f"Errors under load only, at {pct(ul)} busy."
    elif ul == ul and ul < 0.4:
        F.append(_level("info", f"The bus only reached {pct(ul)} busy",
                        "Too little load to say much. The swerve controllers' faster status frames are what loads it: "
                        "check they took (the run's notes)."))
        summary = f"No errors, but only {pct(ul)} busy."
    else:
        F.append(_level("ok", f"No errors at {pct(ul)} busy",
                        "This does not prove both terminators are there: a short robot bus can run cleanly with one "
                        "missing. " + meter))
        summary = f"No errors at {pct(ul)} busy (quiet {pct(uq)})."
    if txfull and not sim:
        F.append(_level("info", f"The roboRIO's transmit queue filled {_times(txfull)}",
                        "Frames waited to be sent: a very busy bus, or nobody acknowledging them."))
    return {"test": "can_load", "env": doc.get("env", ""), "summary": summary, "findings": F, "targets": [],
            "score": None, "next": None, "modules": {},
            "can": {"quiet_util": uq, "loaded_util": ul, "quiet_error_samples": eq, "loaded_error_samples": el,
                    "busoff": busoff, "txfull": txfull}}


def parse_ohms(text):
    """A multimeter reading as typed: a number of ohms; "OL" (or "open") is no connection at all,
    infinite; blank is no reading."""
    t = str(text if text is not None else "").strip().lower().replace("ω", "").replace("ohms", "").strip()
    if not t:
        return None
    if t in ("ol", "o.l", "o.l.", "open", "inf"):
        return math.inf  # the meter's "out of range": no connection at all
    try:
        v = float(t)
    except ValueError:
        return None
    return v if v >= 0 else None


def _band(ohms):
    """short, three (about 40), two (about 60), one (about 120), or open."""
    if ohms is None:
        return None
    if ohms < 30:
        return "short"
    if ohms < 50:
        return "three"
    if ohms <= 75:
        return "two"
    if ohms <= 160:
        return "one"
    return "open"


def far_end(bus):
    """Where a bus's far terminator is, in words: the PDH's switch, or a plug-in terminator."""
    chain = (bus or {}).get("chain") or []
    if chain and chain[-1] == "PDH":
        return "the PDH (its TERM switch)"
    last = next((n for n in reversed(chain) if n not in ("roboRIO", "PDH")), None)
    return f"the terminator plugged in after {last}" if last else "the far end of the bus"


def termination_pair(with_ohms, without_ohms=None, bus=None):
    """Two readings at a bus's far end, robot off: with its terminator in (the PDH's TERM switch ON,
    or the plug-in terminator fitted), then without it. Together they tell a missing terminator from
    one fitted but not working, and both from a broken cable. One reading alone says only how many
    terminators the meter sees."""
    far = far_end(bus)
    a, b = _band(with_ohms), _band(without_ohms)
    if a is None:
        return dict(termination_verdict(None), kind="none")
    if b is None:
        v = dict(termination_verdict(with_ohms), kind={"two": "ok", "one": "one", "open": "open", "three": "extra", "short": "short"}[a])
        if a == "one":
            v["why"] += (f" To tell which: take the second reading at {far} with its terminator out. Same 120: that "
                         "terminator isn't working. OL: it works, and the cable to the robot controller is broken.")
        return v
    fmt = lambda x: "OL" if x == math.inf else f"{x:.0f}"
    pair = f"{fmt(with_ohms)} then {fmt(without_ohms)} ohms"
    if a == "two" and b == "one":
        return _level("ok", f"{pair}: both terminators work",
                      f"In: both ends, side by side. Out: only the robot controller's end. Put {far} back in.") | {"kind": "ok"}
    if a == "one" and b == "one":
        return _level("error", f"{pair}: the far terminator isn't working",
                      f"Removing {far} changed nothing, so it was never in the circuit: a TERM switch not "
                      "fully across, a terminator not seated or on the wrong plug, or a broken resistor. Reseat or "
                      "replace it and measure again.") | {"kind": "far_dead"}
    if a == "one" and b == "open":
        return _level("error", f"{pair}: the cable is broken between here and the robot controller",
                      f"{far[0].upper() + far[1:]} works (120 with it, nothing without), but the robot controller's "
                      "terminator never reaches this point. A CAN wire is open somewhere along the bus, or a plug "
                      "isn't latched. Wiggle-test the plugs, or measure at each plug toward the controller: where "
                      "it reads 60 again, the break is just past it.") | {"kind": "broken"}
    if a == "open" and b == "open":
        return _level("error", f"{pair}: no terminator reaches this point",
                      f"Both ends missing, or the meter isn't on CAN-H and CAN-L. Check the probes, then {far} and "
                      "the cable.") | {"kind": "open"}
    if a == "two" and b == "two":
        return _level("error", f"{pair}: the far terminator isn't working, and another one is on",
                      f"Removing {far} changed nothing, yet the meter still sees two terminators: a device in the "
                      "middle of the bus has termination on (or a second terminator is fitted), and the one at the "
                      "far end isn't doing anything. Only the two ends may terminate.") | {"kind": "far_dead"}
    if a == "three" and b == "two":
        return _level("warn", f"{pair}: one terminator too many, in the middle",
                      f"{far[0].upper() + far[1:]} works, but a third terminator is on somewhere in the middle: a "
                      "device with termination switched on. Switch it off.") | {"kind": "extra"}
    if a == "short" or b == "short":
        return dict(termination_verdict(min(x for x in (with_ohms, without_ohms) if x is not None)), kind="short")
    return _level("warn", f"{pair}: these don't add up",
                  "Taking a 120 ohm terminator out should raise the reading (60 to 120, or 120 to OL). Check the "
                  "probes are on CAN-H and CAN-L, every device is off, and measure both again.") | {"kind": "odd"}


def bus_label(bus):
    """What people call a bus ("Drive train"), else the name the code uses."""
    return (bus or {}).get("label") or (bus or {}).get("name") or "CAN bus"


def feed_resistance(samples):
    """Ohms of one controller's power path from (pdh_volts, controller_volts, amps) samples.

    Fits drop = R * I + offset by least squares, so a constant meter offset between the PDH and the
    controller cancels. Needs a spread of currents; returns None without one.
    """
    pts = [(i, p - c) for p, c, i in samples
           if all(x is not None and math.isfinite(x) for x in (p, c, i))]
    if len(pts) < 10:
        return None
    xs = [i for i, _ in pts]
    if max(xs) - min(xs) < 8.0:
        return None
    n = len(pts)
    mx = sum(xs) / n
    my = sum(d for _, d in pts) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (d - my) for x, d in pts)
    return sxy / sxx if sxx > 0 else None


MODULE_PARTS = (" drive", " steer", " encoder")


def _and(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def whole_modules(names, rows):
    """Swerve modules every one of whose devices the robot reports is in ``names``, at least two of
    them: [(module, [device names])]. A module is the devices named "<module> drive", "<module>
    steer" and "<module> encoder" (decision 270: a cut cable to a module takes them all)."""
    by_mod = {}
    for n in rows:
        for part in MODULE_PARTS:
            if n.endswith(part):
                by_mod.setdefault(n[: -len(part)], []).append(n)
    return [(mod, devs) for mod, devs in by_mod.items() if len(devs) >= 2 and all(d in names for d in devs)]


def module_off(mod, names, ports, confirmed=True):
    """Decision 270: every controller of one swerve module off the CAN bus together, the rest of the
    robot still heard. One finding for the module, not one per controller: they share the cable run
    to that corner, and a cut there (12-07, on the robot) takes them all."""
    return _level(
        "error", f"The whole {mod} module is off the CAN bus",
        f"{_and(names)} went silent together while the rest of the robot is still heard. One controller "
        "that loses power goes alone; all of a module at once is something they share on the way to it: "
        "the wire bundle running to that corner (power leads and CAN cable usually travel together, and a "
        "cut or crushed bundle takes them all), or a plug they share. A cut in the CAN cable alone would "
        "silence every device after it in the chain too"
        + (", so it's the power wires or a plug." if confirmed else
           ", unless this module is last in the chain (the chain order in the map is not confirmed yet)."),
        {"devices": list(names), "module": mod, "pdh_ports": [ports.get(n) for n in names]},
        "Follow the cable run to that module: look for a cut, nicked or crushed wire where it passes a "
        "frame edge, the bumper or the wheel, and reseat each controller's power and CAN plugs. Both "
        "controllers' LEDs dark means no power reaches them.")


def _can_counters(bus, many, can, ctl):
    """A bus's own counters: shut down, errors now, the transmit queue, how busy (decision 274: each of
    a SystemCore's buses on its own)."""
    F = []
    if len(can) < 5 or any(x != x for x in can[:5]):
        return F
    util, bus_off, tx_full, rx_err, tx_err = can[:5]
    the = "The CAN bus" if not many else f"The {_bus_words(bus, many)} bus"
    where = {"bus": True, "bus_name": bus.get("name")}
    if bus_off > 0:
        F.append(_level(
            "error", f"{the} shut itself down {_times(bus_off)}",
            "Bus-off happens when transmissions keep failing: missing or doubled termination, CAN-H and "
            "CAN-L swapped somewhere, a short, or a break. Check termination with a multimeter "
            "(about 60 ohms, powered off).", where))
    if rx_err > 0 or tx_err > 0:
        F.append(_level(
            "warn", f"{_bus_words(bus, many)} errors happening now ({rx_err:.0f} receive, {tx_err:.0f} transmit)",
            "The error counters climb with every bad frame and fall with good ones, so above zero means "
            "it is happening now: a bad connection or termination. Wiggle-test while watching this.",
            where))
    if tx_full > 0:
        F.append(_level(
            "info", f"The {ctl}'s transmit queue{' for ' + bus_label(bus) if many else ''} filled {_times(tx_full)}",
            "Frames waited to be sent: a busy bus, or nobody acknowledging (a disconnected bus).",
            where))
    u = util if util <= 1 else util / 100
    if u > 0.8:
        F.append(_level("warn", f"{the} is {u * 100:.0f}% busy",
                        "Above about 80% frames start to wait. Slow down status frames you do not use.",
                        where))
    return F


def bus_port(bus, place=0):
    """The robot controller's CAN port a bus is plugged into: SystemCore's S0-S4 as 0-4 (WPILib 2027's
    CANPort numbers). A bus that doesn't say is numbered by its place in the map; a roboRIO's one bus is 0."""
    p = (bus or {}).get("port")
    if isinstance(p, bool):
        return place
    if isinstance(p, (int, float)):
        return int(p)
    t = str(p or "").strip().upper()
    return int(t[1]) if re.fullmatch(r"S\d", t) else place


def can_buses(flat):
    """The robot's per-bus CAN counters (contract.WIRING_CAN_BUSES: seven numbers a bus, its port then
    six counters) as {port: [six counters]}; a bus it can't read is left out."""
    out = {}
    flat = list(flat or [])
    for k in range(0, len(flat) - 6, 7):
        vals = [float(x) for x in flat[k + 1:k + 7]]
        if all(v == v for v in vals[:5]):
            out[int(flat[k])] = vals
    return out


def bus_can(snapshot, bus, place):
    """One bus's counters from the robot (decision 274: each of a SystemCore's buses on its own); robot
    code that reports one bus only reports the first."""
    per = snapshot.get("can_buses") or {}
    got = per.get(bus_port(bus, place))
    if got is None:
        got = per.get(str(bus_port(bus, place)))
    if got is not None:
        return [x for x in got]
    return list(snapshot.get("can") or []) if place == 0 else []


def _bus_words(bus, many):
    """"CAN", or with several buses "Drive train CAN": what a finding calls the bus."""
    if not many:
        return "CAN"
    called = bus_label(bus)
    short = re.sub(r"(?i)\s*(CAN)?\s*(bus)?$", "", called).strip()
    return f"{short or called} CAN"


def _controller(m):
    return "SystemCore" if str(m.get("controller") or "").lower() == "systemcore" else "roboRIO"


def _same_drops(names, rows):
    """Whether they all dropped the same number of times, at least once: together, every time."""
    counts = {int(rows[n].get("dropouts") or 0) for n in names}
    return len(counts) == 1 and counts.pop() > 0


def _reordered(chain, gone):
    """The chain with ``gone`` moved after every device still heard, each side in its old order: the
    order a cut that silenced exactly them needs (decision 272). The robot controller stays first and
    the PDH last."""
    head = chain[:1]
    tail = ["PDH"] if chain and chain[-1] == "PDH" else []
    middle = chain[1:len(chain) - len(tail)]
    return head + [n for n in middle if n not in gone] + [n for n in middle if n in gone] + tail


def dropped_together(m, names, pdh=None):
    """Decision 494: where controllers that dropped off the bus together sit along each bus's chain in the
    map. ``pdh``: True when the PDH went off the bus with them (decision 493), False when it plainly
    stayed on (decision 495), None when nothing says.
    One entry for each bus that has any of them: ``first`` is the one nearest the robot controller,
    ``before`` the device before it, ``names`` they in cable order, ``stayed`` the controllers the map
    puts past ``first`` that did not drop. ``kind``: ``run`` (they are every controller from ``first`` to
    the far end: the cable before it), ``one`` (one alone, with others past it still heard: its own
    plugs, or its power), ``mixed`` (others past ``first`` stayed: the map's order is wrong, or it was
    not one break) or ``power`` (several, with the PDH at the far end of the cable still heard: the cable
    was whole). ``m["canIds"]``, when the map has it, says which devices are controllers: nothing
    else is reported, so nothing else can be said to have stayed."""
    out, names = [], set(names or ())
    ctl = set(((m or {}).get("canIds") or {}).values())
    for bus in (m or {}).get("buses") or []:
        chain = list(bus.get("chain") or [])
        on = [n for n in chain[1:] if n in names and n != "PDH"]
        if not on:
            continue
        told = [n for n in chain[1:] if n != "PDH" and (not ctl or n in ctl or n in names)]
        stayed = [n for n in told[told.index(on[0]):] if n not in names]
        went = bool(pdh) and "PDH" in chain
        kept = pdh is False and chain[-1] == "PDH"       # decision 495: the PDH, past them all, was still heard
        if kept:
            kind = "power" if len(on) > 1 else "one"
        elif not stayed:
            kind = "run"
        else:
            kind = "mixed" if len(on) > 1 or went else "one"
        out.append({"bus": bus, "first": on[0], "before": chain[chain.index(on[0]) - 1], "names": on, "stayed": stayed,
                    "confirmed": bool(bus.get("orderConfirmed")), "pdh": went, "pdh_stayed": kept,
                    "unsure": [n for n in chain[1:] if n != "PDH" and n not in told],
                    "controller": chain[0], "kind": kind})
    return out


def dropped_order(p):
    """Decision 507: the chain order one :func:`dropped_together` needs, ``{"bus", "chain", "unsure"}`` for the
    map's editor, or None. ``unsure``: devices on the chain that no log reports, so where they go isn't known. Only where one break is certain (the PDH left with them, and it has its own power) and
    the map has controllers that stayed past the first that left, so its order can't be right."""
    if p["kind"] != "mixed" or not p["pdh"]:
        return None
    return {"bus": p["bus"].get("name"), "chain": _reordered(list(p["bus"]["chain"]), set(p["names"])),
            "unsure": list(p["unsure"])}


def dropped_look(p, many=False):
    """Where to look for one :func:`dropped_together`, in words."""
    words, first, names, stayed = _bus_words(p["bus"], many), p["first"], p["names"], p["stayed"]
    guess = ("" if p["confirmed"] else " The map's chain order isn't confirmed, so this is a guess until the one-plug "
             "check (Wiring tab) proves it.")
    if p["kind"] == "run":
        out = (f"The {words} cable between {p['before']} and {first}, or the plugs at either end of it"
               + (f". {_and(names)} are every controller from there to the far end of the cable, and a break silences "
                  "everything past it." if len(names) > 1 else f": {first} is the last controller on the cable."))
        if p["pdh"]:
            out += (f" The PDH went off the bus with {'them' if len(names) > 1 else 'it'}, and it has power whenever the "
                    f"{p['controller']} does: so it is the cable, not their power.")
        return out + guess
    if p["kind"] == "power":
        return (f"The PDH stayed on the bus while they were gone (its readings kept changing), so the {words} cable from "
                f"the {p['controller']} to the PDH was whole all through it. If these controllers sit on that cable before "
                "the PDH, as the map has them" + ("" if p["confirmed"] else " (not confirmed)") + ", it was not the "
                "cable: look at their power, the wires and PDH ports that feed them and anything they share. If they hang "
                "off a branch of their own, look at where the branch joins.")
    if p["kind"] == "one":
        past = (f"The map has {_and(stayed)} past it on the cable, still on the bus" if stayed else
                "The PDH, past it at the far end of the cable, stayed on the bus")
        return f"{first}'s own {words} plugs, or its power. {past}, so the cable through it is whole." + guess
    follow = (f"everything that stayed is before the break and everything that left is past it, so follow the cable from "
              f"the {p['controller']} to the first of the ones that dropped and look at the cable and plugs just before it")
    if p["pdh"]:
        return (f"The PDH went off the bus with them, and it has power whenever the {p['controller']} does: one break in "
                f"the {words} cable took them all. A break silences everything past it, but the map has {_and(stayed)} past "
                f"{first}, still on the bus. So the map's chain order "
                + ("can't be right, though it is marked confirmed" if p["confirmed"] else "(not confirmed) can't be right")
                + f". {follow[0].upper()}{follow[1:]}.")
    if p["confirmed"]:
        return (f"Not one break in the {words} cable: the map's confirmed chain order has {_and(stayed)} past {first}, still "
                "on the bus, and a break silences everything past it. Look at what else the ones that dropped share: "
                "their power, or the plugs at each of them.")
    return (f"The map has {_and(stayed)} past {first} on the {words} cable, still on the bus. A break silences everything "
            "past it, so either the map's chain order is wrong (it isn't confirmed) or these didn't drop for one reason. "
            f"If it was one break, {follow}. If the order is right, look at what else they share: their power.")


def _cut(bus, many, names, before, first, confirmed, ctl, past=None, errors=0, reorder=None, mapped=None,
         together=True):
    """Decisions 271, 272 and 275: devices past a cut in one bus's CAN cable, silent now (``past`` None)
    or that dropped off together ``past`` times and came back. One finding for the cut, not one per
    device. ``before``/``first``: the link the map puts it at (None when the map can't place it);
    ``errors``: loops the bus saw errors in; ``reorder``: the map's chain with them moved past the cut,
    when the map's order can't be right."""
    words, n = _bus_words(bus, many), len(names)
    known = confirmed and before is not None
    where = {"devices": list(names), "cut": True, "bus_name": bus.get("name")}
    if before is not None:
        where["segment"] = [before, first]
        if not confirmed:
            where["guess"] = True
    if reorder:
        where["reorder"] = {"bus": bus.get("name"), "chain": reorder}
    nick = errors > 0
    if past is None:
        title = (f"{words} cut between {before} and {first}: {n} devices past it are silent" if known
                 else f"{words} cut: {n} devices past it are silent")
        why = (f"{_and(names)} went silent together. Controllers pass CAN through even when unpowered, so "
               "devices silent together are past a break in the CAN cable, and everything still heard is "
               "before it. The break also cuts off the far terminator, so the devices still connected may "
               "see errors.")
        fix = "Reseat and inspect that cable and both plugs; look for a cut, crushed or pulled wire."
    else:
        title = ((f"Nicked or half-cut {words} wire between {before} and {first}" if nick else
                  f"{words} cable between {before} and {first} comes and goes") if known else
                 (f"Nicked or half-cut {words} wire before {n} devices" if nick else
                  f"{words} cable comes and goes before {n} devices"))
        title += f": they dropped off together {_times(past)}" if together else ": each past it has dropped off"
        why = ((f"{_and(names)} each dropped off the bus {_times(past)}, together, and came back. " if together else
                f"{_and(names)}, every device from that point on, each dropped off the bus and came back. ")
               + "Controllers pass CAN through, so devices dropping together share a stretch of cable that "
               "loses contact: ")
        why += (f"and the bus has seen errors in {errors:.0f} robot loops, which a wire that is nicked or half cut "
                "does: it carries frames until the robot is hit or turns, then garbles them." if nick else
                "a loose plug, or a wire that is nicked or pulled.")
        fix = "Wiggle test: watch the Wiring tab live while flexing that cable and its plugs."
    if known:
        why += f" That is the cable between {before} and {first}, or the plugs at either end of it."
    else:
        why += (f" The chain order in the map isn't confirmed, so which cable isn't certain: follow the cable "
                f"from the {ctl}, and the cut is just before the first of them you reach.")
        if before is not None:
            why += f" If the map's order is right, that's between {before} and {first}."
        if mapped:
            heard, silent = mapped
            why += (f" The map's order can't be right: it puts {heard} (still heard) after {silent}, and a cut "
                    "silences everything past it.")
        fix += " Then check the chain order on the robot and confirm it in the map."
        if reorder:
            fix += " \"Fix the order from this\" moves them after the devices still heard, for you to check."
    return _level("error" if past is None else "warn", title, why, where, fix)


# ---------------------------------------------------------------------------- the one-plug check (decision 426)
# Every alert that names a cable trusts the map's chain order, and so far the only proof of it was a
# person saying they followed the cable. The robot can prove it: with one CAN plug pulled, everything
# past it goes silent and everything before it is still heard. If those are the devices the map puts
# past that plug, the map is right about that split; if not, the devices themselves say what is wrong.

def plug_spots(bus, rows):
    """The plugs a one-plug check can pull on this bus, in cable order: ``[{"first", "before", "past"}]``,
    the device a plug goes into, the one before it, and how many devices the robot reports from there on.
    Only a device the robot reports (a motor controller it watches) can be a spot: pulling a plug with
    nothing reported past it shows nothing."""
    chain, out = list(bus.get("chain") or []), []
    told = [n for n in chain[1:] if n in rows and rows[n].get("present") is not None]
    for i, name in enumerate(chain):
        if i == 0 or name not in told:
            continue
        out.append({"first": name, "before": chain[i - 1], "past": sum(1 for n in chain[i:] if n in told)})
    return out


def plug_check(bus, first, rows, many=False):
    """What one pulled plug proves. ``first``: the device the pulled plug goes into; ``rows``: the
    robot's motor rows by name, as they are now (the plug out). ``verdict``: "agrees" (the devices the
    map puts past the plug, and only they, are silent), "differs" (with what is wrong and the order the
    cut needs), "none" (nothing went silent) or "cant" (nothing to judge by)."""
    chain = list(bus.get("chain") or [])
    words = _bus_words(bus, many)
    if first not in chain[1:]:
        return {"ok": False, "verdict": "cant", "title": f"{first} isn't on this bus in the map.", "text": ""}
    at = chain.index(first)
    told = [n for n in chain[1:] if n in rows and rows[n].get("present") is not None]
    untold = [n for n in chain[1:] if n not in told and n != "PDH"]     # the PDH is the far end: nothing to place
    if not told:
        return {"ok": False, "verdict": "cant", "title": "The robot reports none of this bus's devices.",
                "text": "Connect to the robot, with Sloth Tune's library in its code: the check reads which "
                        "motor controllers it still hears.", "untold": untold}
    silent = [n for n in told if not int(rows[n].get("present") or 0)]
    want = [n for n in chain[at:] if n in told]
    keep = [n for n in chain[1:at] if n in told]
    out = {"ok": True, "bus": bus.get("name"), "first": first, "before": chain[at - 1], "silent": silent,
           "heard": [n for n in told if n not in silent], "expected": want, "untold": untold}
    cant_say = (f" The robot doesn't report {_and(untold)}, so this says nothing about where "
                f"{'it sits' if len(untold) == 1 else 'they sit'}." if untold else "")
    if not silent:
        out.update(verdict="none", title="Nothing went silent",
                   text=f"Every device the robot reports on {words} is still heard. The plug is still in, or it is "
                        f"not a CAN plug. Pull the plug going into {first} (the cable coming from {chain[at - 1]}) "
                        "and check again.")
    elif silent == want:
        out.update(verdict="agrees", title=f"The map is right about this plug: {len(want)} past it went silent, "
                                           f"{len(keep)} before it are still heard",
                   text=(f"Silent: {_and(want)}. " + (f"Still heard: {_and(keep)}. " if keep else "")
                         + "That is the split the map has at this plug. It proves which side of this plug each device is "
                         "on, not the order within a side: check a plug on each side to narrow it, or every plug to "
                         "prove the whole order." + cant_say))
    else:
        wrong_silent = [n for n in silent if n not in want]     # the map has them before the plug
        wrong_heard = [n for n in want if n not in silent]      # the map has them past it
        said = []
        if wrong_silent:
            said.append(f"{_and(wrong_silent)} went silent, but the map puts "
                        f"{'it' if len(wrong_silent) == 1 else 'them'} before this plug")
        if wrong_heard:
            said.append(f"{_and(wrong_heard)} {'is' if len(wrong_heard) == 1 else 'are'} still heard, but the map "
                        f"puts {'it' if len(wrong_heard) == 1 else 'them'} past it")
        out.update(verdict="differs", title="The map's order can't be right at this plug",
                   wrong_silent=wrong_silent, wrong_heard=wrong_heard,
                   reorder={"bus": bus.get("name"), "chain": _reordered(chain, set(silent))},
                   text="; ".join(said) + ". A pulled plug silences everything past it and nothing before it, so the "
                        "robot is right and the map is wrong. Was it the plug going into " + first + "? If so, \"Fix the "
                        "order from this\" moves the silent ones after the ones still heard, for you to check against "
                        "the cable." + cant_say)
    return out


def plug_practice(bus, first=None, wrong=False, only=None):
    """A made-up robot's rows with the plug into ``first`` pulled (None: every plug in); ``wrong``: one
    device sits somewhere the map doesn't have it (the device after ``first`` is really before the plug),
    to show a map that is wrong. ``only``: the devices a robot would report (its motor controllers)."""
    chain = [n for n in (bus.get("chain") or [])[1:] if n != "PDH" and (only is None or n in only)]
    at = chain.index(first) if first in chain else len(chain)
    rows = {n: {"name": n, "present": 0 if i >= at else 1} for i, n in enumerate(chain)}
    if wrong and at + 1 < len(chain):
        rows[chain[at + 1]]["present"] = 1
    return rows


def diagnose(m, snapshot, devices=None):
    """Findings for one moment: which device, link or feed to look at, and why.

    ``snapshot``: ``motors`` (the robot's motor rows), ``can`` (utilization, bus-off, TX-full,
    receive errors, transmit errors, loops with errors), optionally ``can_buses`` ({port: the same, one
    bus}, decision 274), ``pdh`` ({voltage}) and ``feed_r`` ({name: ohms}).
    """
    F = []
    rows = {r["name"]: r for r in snapshot.get("motors") or [] if r.get("name")}
    ports = m.get("pdhPorts", {})
    buses = m.get("buses", [])
    many = len(buses) > 1
    ctl = _controller(m)

    def port(name):
        p = ports.get(name)
        return f"PDH port {p}" if p is not None else "its PDH port"

    for bi, bus in enumerate(buses):
        chain = bus["chain"]
        confirmed = bus.get("orderConfirmed", False)
        can = bus_can(snapshot, bus, bi)
        errors = can[5] if len(can) >= 6 and can[5] == can[5] else 0
        tracked = [i for i, n in enumerate(chain) if n in rows]
        absent = [i for i in tracked if rows[chain[i]].get("present") == 0]
        if absent:
            first = absent[0]
            tail = [i for i in tracked if i >= first]
            names = [chain[i] for i in absent]
            mods = whole_modules(set(names), rows)
            one = mods[0][0] if len(mods) == 1 and len(mods[0][1]) == len(absent) else None
            if len(absent) >= 2 and absent == tail and one:
                # The last stretch is one whole module: name it (decision 270), it's what people look for.
                before = chain[first - 1]
                F.append(_level(
                    "error", f"The whole {one} module is off the CAN bus, and it ends the chain",
                    f"{len(absent)} devices in a row, from {chain[first]} onward, went silent together. "
                    f"Controllers pass CAN through even when unpowered, so this is the CAN cable between "
                    f"{before} and {chain[first]}, or the CAN connectors at either end of it. The break also "
                    "cuts off the far terminator, so the devices still connected will see errors."
                    + ("" if confirmed else " (The chain order in the map is not confirmed yet, so check "
                       "the order first.)"),
                    {"devices": names, "segment": [before, chain[first]], "module": one, "cut": True,
                     "bus_name": bus.get("name")},
                    "Reseat and inspect that cable and both plugs; look for a crushed or pulled wire."))
            elif len(absent) >= 2 and absent == tail:
                F.append(_cut(bus, many, names, chain[first - 1], chain[first], confirmed, ctl))
            elif len(absent) >= 2 and not confirmed and not one and _same_drops(names, rows):
                # Decision 272: silent together, but the map has devices still heard after them. A cut is
                # likelier than its guessed order: say so, and offer the order that fits.
                heard = next(chain[i] for i in tracked if i > first and i not in absent)
                F.append(_cut(bus, many, names, None, None, confirmed, ctl,
                              reorder=_reordered(chain, set(names)), mapped=(heard, chain[first])))
            else:
                gone = set(names)
                for mod, mnames in whole_modules(gone, rows):
                    F.append(module_off(mod, mnames, ports, confirmed))
                    gone -= set(mnames)
                for i in absent:
                    name = chain[i]
                    if name not in gone:
                        continue
                    # Only neighbors still heard: one that is off too says nothing about the cable.
                    nb = [chain[j] for j in (i - 1, i + 1) if 0 <= j < len(chain)
                          and (chain[j] not in rows or rows[chain[j]].get("present") != 0)]
                    if not nb:
                        F.append(_level(
                            "error", f"{name} is off the CAN bus",
                            "The devices either side of it in the chain are off too. Find the first one in the "
                            "chain that is off: the cable or plug just before it, or the power they share.",
                            {"devices": [name], "pdh_port": ports.get(name)},
                            "Check its LED: dark means no power; blinking a fault code means the controller."))
                        continue
                    F.append(_level(
                        "error", f"{name} is off the CAN bus on its own",
                        f"Its neighbors ({', '.join(nb)}) are still heard, and CAN passes through a "
                        f"controller even unpowered, so the cable is fine. Most likely {name} has no "
                        f"power: {port(name)}, its breaker, or its power leads. Otherwise the controller "
                        "itself (a blink code on its LED says which).",
                        {"devices": [name], "pdh_port": ports.get(name)},
                        "Check its LED: dark means no power; blinking a fault code means the controller."))
        # Past drops: a run of devices that each dropped out, starting at the same point.
        dropped = [i for i in tracked if (rows[chain[i]].get("dropouts") or 0) > 0]
        if dropped and not absent:
            first = dropped[0]
            run = [i for i in tracked if i >= first]
            names = [chain[i] for i in dropped]
            mods = whole_modules(set(names), rows)
            one = len(mods) == 1 and len(mods[0][1]) == len(names)
            together = _same_drops(names, rows)
            n_times = int(rows[names[0]].get("dropouts") or 0)
            if len(dropped) >= 2 and dropped == run and not one:
                F.append(_cut(bus, many, names, chain[first - 1], chain[first], confirmed, ctl,
                              past=n_times, errors=errors, together=together))
            elif len(dropped) >= 2 and not confirmed and not one and together:
                heard = next(chain[i] for i in tracked if i > first and i not in dropped)
                F.append(_cut(bus, many, names, None, None, confirmed, ctl, past=n_times, errors=errors,
                              reorder=_reordered(chain, set(names)), mapped=(heard, chain[first])))
            else:
                left = set(names)
                for mod, mnames in whole_modules(left, rows):
                    counts = {int(rows[n].get("dropouts") or 0) for n in mnames}
                    if len(counts) != 1:
                        continue   # different counts: they didn't drop together every time
                    k = counts.pop()
                    F.append(_level(
                        "warn", f"The whole {mod} module has dropped off the CAN bus {_times(k)}",
                        f"{_and(mnames)} each dropped out {_times(k)}: together, while the rest of the "
                        "robot stayed on the bus. Something they share on the way to that module comes and "
                        "goes: the wire bundle running to it (nicked, pinched, or pulled when the robot is hit "
                        "or turns), or a shared plug.",
                        {"devices": mnames, "module": mod, "pdh_ports": [ports.get(n) for n in mnames]},
                        "Wiggle test: watch the Wiring tab live while flexing the cable run to that module."))
                    left -= set(mnames)
                for i in dropped:
                    name = chain[i]
                    if name not in left:
                        continue
                    F.append(_level(
                        "warn", f"{name} has dropped off the CAN bus {_times(rows[name]['dropouts'])}",
                        "Only it dropped, so its own power is the likeliest cause (a brief loss of power "
                        "makes a controller vanish from the bus while it restarts), then its CAN plugs.",
                        {"devices": [name], "pdh_port": ports.get(name)}))
        F.extend(_can_counters(bus, many, can, ctl))

    for name, r in rows.items():
        if (r.get("resets") or 0) > 0:
            F.append(_level(
                "warn", f"{name} lost power and rebooted {_times(r['resets'])}",
                f"A controller only reboots when its supply drops out. Check its power leads, {port(name)} "
                "and the breaker in it (fully seated?), and the Wago or crimp joints in between.",
                {"devices": [name], "pdh_port": ports.get(name)}))
        if (r.get("brownouts") or 0) > 0:
            F.append(_level(
                "warn", f"{name} saw low supply voltage {_times(r['brownouts'])}",
                "If the battery and PDH held up at the same time, the voltage was lost in this "
                "controller's own feed: a loose joint or a thin wire.",
                {"devices": [name], "pdh_port": ports.get(name)}))
    resets = [n for n, r in rows.items() if (r.get("resets") or 0) > 0]
    if len(resets) >= 3:
        F.append(_level(
            "warn", f"{len(resets)} controllers have rebooted",
            "Several at once points upstream of them all: the battery connection, the main breaker, "
            "the Anderson connector, or the PDH's own input lugs - or a battery that sags badly.",
            {"devices": resets}, "Check the main power path from the battery to the PDH, tight and clean."))

    # Each controller's own reports: what it says is wrong now, and what it latched since the robot
    # code started (cleared then, so anything here happened since).
    for r in snapshot.get("motors") or []:
        n = r.get("name")
        if not n:
            continue
        if r.get("flags") and r.get("present") != 0:
            F.append(_level(
                "error", f"{n}: {r['flags']}",
                "The controller reports it now. A CAN fault points at its CAN plugs and the cable either side; "
                "a sensor fault at its encoder cable; a gate driver fault at its motor leads.",
                {"devices": [n]}))
        if r.get("history"):
            F.append(_level(
                "warn", f"{n}: {r['history']}",
                "Latched since the robot code started and not active now: it happened, and may again. Wiggle-test "
                "that controller's plugs while watching for it.", {"devices": [n]}))

    for name, ohms in (snapshot.get("feed_r") or {}).items():
        if ohms is None:
            continue
        if ohms >= FEED_R_WARN:
            F.append(_level(
                "error" if ohms >= FEED_R_BAD else "warn",
                f"{name}'s power wiring measures {ohms * 1000:.0f} milliohms",
                f"Normal is 15 to 25 milliohms there and back. Every amp loses voltage across it and heats "
                f"the joint. Look at {port(name)}, its breaker, and each joint to the controller.",
                {"devices": [name], "pdh_port": ports.get(name)}))

    for bus in m.get("buses", []):
        total, measured, segs = bus_length(bus)
        # A cable run is worded in feet: hundreds of inches say less.
        if total > MAX_BUS_M:
            F.append(_level("error", f"{bus['name']} is about {U.inches(total) / 12:.0f} ft long",
                            f"Over the {U.inches(MAX_BUS_M) / 12:.0f} ft (40 m) CAN allows at 1 Mbit/s.", {"bus": True}))
        elif total > LONG_BUS_M:
            F.append(_level("warn", f"{bus['name']} is about {U.inches(total) / 12:.0f} ft long",
                            f"Within the {U.inches(MAX_BUS_M) / 12:.0f} ft CAN allows, but long for a robot: check for "
                            "coiled spare cable.",
                            {"bus": True}))
    F += _own_health(m, snapshot, many, ctl)
    return F


def _own_health(m, snapshot, many, ctl):
    """Decisions 430 and 431: the controllers that remember a CAN fault, in cable order (a run of them to
    the far end says which cable), and what the PDH at the far end saw. Nothing from robot code that
    doesn't publish them."""
    from . import health as H

    F, buses = [], m.get("buses", [])
    silent = {r["name"] for r in snapshot.get("motors") or [] if r.get("name") and r.get("present") is not None
              and not int(r.get("present") or 0)}
    for g in H.can_latched(snapshot.get("sticky") or [], [b.get("chain") or [] for b in buses]):
        names = [n for n in g["names"] if n not in silent]      # one silent now has its own finding
        if not names:
            continue
        bus = buses[g["bus"]] if g["bus"] is not None else None
        words = _bus_words(bus, many) if bus else "CAN"
        confirmed = bool(bus and bus.get("orderConfirmed"))
        where = {"devices": names}
        if bus:
            where["bus_name"] = bus.get("name")
        if g["from"] and names == g["names"]:
            where["segment"] = [g["before"], g["from"]]
            if not confirmed:
                where["guess"] = True
            title = (f"{words}: every controller from {g['from']} on remembers a CAN fault"
                     + (f", so look between {g['before']} and {g['from']}" if confirmed else ""))
            why = (f"{_and(names)} each latched a CAN fault since the robot code started, and they are every "
                   f"controller from {g['from']} to the far end. A run like that shares the cable before its first: "
                   f"between {g['before']} and {g['from']}, or the plugs at either end of it."
                   + ("" if confirmed else " The chain order in the map isn't confirmed, so check it first (the one-plug check)."))
        elif len(names) == 1:
            title = f"{names[0]} remembers a CAN fault"
            why = "It latched one since the robot code started, and the controllers either side of it did not: its own two CAN plugs."
        else:
            title = f"{words}: {len(names)} controllers remember a CAN fault, not in one run"
            why = (f"{_and(names)} each latched a CAN fault since the robot code started. They are not one run to the far "
                   "end, so no single cable explains them: an end resistor, a short to the frame or noise reaches the whole bus.")
        F.append(_level("warn", title, why, where,
                        "Reseat and tug those plugs, then Clear sticky faults and watch which come back."))
    p = (snapshot.get("health") or {}).get("pdh") or {}
    can = [n for n in p.get("sticky") or [] if n in H.PDH_CAN]
    if can:
        F.append(_level("warn", "The PDH, at the far end, saw CAN errors",
                        "It remembers: " + "; ".join(H.pdh_words(can)) + ". The PDH hears the whole cable, so errors that "
                        "reach it are on the bus itself. With controllers dropping off too, look at the cable they share; "
                        "with none, at the two end resistors.", {"devices": ["PDH"]},
                        "The termination check (robot off, a multimeter at the far end); then clear the PDH's sticky "
                        "faults in REV Hardware Client."))
    # Decisions 428, 429: the robot's CAN listener: who is quiet right now (a PDH gone quiet is the last
    # stretch of cable), who went quiet for a moment, and a controller the code doesn't have.
    from . import canheard as CH

    F += [{k: v for k, v in f.items() if k != "look"} for f in CH.findings(snapshot.get("heard"), m, silent)]
    return F


# ============================================================================ cameras and their power
# The design file's "network" section (design.py): the LumaSwitch 2 and the cameras, and how each is
# powered. Not on CAN, so not in the chains above: its own drawing on the Wiring tab, and its own
# checks, run by design.check. The numbers are Luma's (https://docs.luma.vision/p2/wiring/ and
# https://docs.luma.vision/lumaswitch2/wiring/).

SWITCH_TYPES = {"lumaswitch2": "LumaSwitch 2"}
CAMERA_TYPES = {"luma_p2": "Luma P2", "luma_p1": "Luma P1"}
POE_PORTS = 4             # a LumaSwitch 2's PoE ports; its fifth (beside the power input) has none: the radio's
POE_PORT_W = 30.0         # up to 30 W from each PoE port
POE_TOTAL_W = 90.0        # shared by all four
SWITCH_FUSE_A = (15, 20)  # from the PDH through a Wago, powering PoE devices ("depending on what the port allows")
SWITCH_FUSE_NO_POE_A = 5  # with nothing on it drawing PoE
P2_VOLTS = (3.3, 22.5)    # on its Weidmuller connector: battery voltage, unregulated
P2_FUSES_A = (5, 10)      # the Weidmuller's PDH fuse: 5 A or 10 A
# How a camera is powered: "poe" (802.3at, from the switch or a radio V2), "weidmuller" (a PDH port and
# fuse), and two ways a P2 can never be: a VRM, and passive 12 V PoE.
POWER_WAYS = ("poe", "weidmuller", "vrm", "passive_poe")
NO_DRAW = ("Luma doesn't publish a Luma P2's power draw. Measure one (or ask Luma) and put each camera's watts in "
           "its \"drawW\": until then the PoE budget is checked by port count only.")


def _pdh_limit(port):
    """The most a REV PDH port takes: ports 0-19 40 A, 20-23 15 A."""
    return 40 if port <= 19 else 15


def _feed(F, who, pdh, ports, need, where):
    """A PDH feed (``{"port", "fuse"}``; "breaker" is read too): the port in range and not shared, and
    the fuse within what the port takes. Returns the fuse in amps, or None."""
    p = pdh.get("port")
    fuse = pdh.get("fuse", pdh.get("breaker"))
    if p is None:
        F.append(_level("warn", f"{who}: which PDH port feeds it?", f"Set its \"pdh\": {{\"port\", \"fuse\"}} ({need}).", where))
        return fuse if isinstance(fuse, (int, float)) else None
    if not isinstance(p, int) or not 0 <= p <= 23:
        F.append(_level("error", f"{who}: PDH port {p!r} out of range", "A REV PDH has ports 0 to 23.", where))
        return None
    if p in ports:
        F.append(_level("error", f"{who} and {ports[p]} are both on PDH port {p}", "One port, one feed.", where))
    ports[p] = who
    if not isinstance(fuse, (int, float)):
        F.append(_level("warn", f"{who}: no fuse size for PDH port {p}", f"Say its fuse in amps ({need}).", where))
        return None
    if fuse > _pdh_limit(p):
        F.append(_level("error", f"{who}: a {fuse:g} A fuse on PDH port {p}", "PDH ports 0-19 take at most 40 A, 20-23 at most 15 A.", where))
    return fuse


def check_network(design, ports=None):
    """What doesn't add up in the design's cameras and switch: how each Luma P2 is powered (never a
    VRM, never passive PoE, its PoE module fitted for PoE, 5 or 10 A on its Weidmuller), the switch's
    feed (15 to 20 A through a Wago), its PoE ports (four, one device each), and its budget (30 W a
    port, 90 W in all) from each camera's ``drawW``. ``ports``: the PDH ports the motors already use."""
    net = (design or {}).get("network")
    if not net:
        return []
    F, ports = [], dict(ports or {})
    sw = net.get("switch") or None
    sname = SWITCH_TYPES.get(str((sw or {}).get("type") or "").lower(), (sw or {}).get("name") or "The switch")
    cams = net.get("cameras") or []
    if sw and str(sw.get("type") or "").lower() not in SWITCH_TYPES:
        F.append(_level("warn", f"Switch type {sw.get('type')!r} is not one this file knows",
                        "Set \"type\" to lumaswitch2, so its ports and PoE budget can be checked.", {"network": "switch"}))
    on_switch = [c for c in cams if str(c.get("power") or "").lower() == "poe" and (c.get("from") or "switch") == "switch"]
    if sw:
        fuse = _feed(F, sname, sw.get("pdh") or {}, ports, "15 to 20 A when it powers PoE devices, through a Wago lever terminal",
                     {"network": "switch"})
        if fuse is not None:
            lo, hi = SWITCH_FUSE_A
            if fuse > hi:
                F.append(_level("error", f"{sname}: a {fuse:g} A fuse", f"Luma's limit is {hi} A: a bigger fuse won't protect it.",
                                {"network": "switch"}))
            elif on_switch and fuse < lo:
                F.append(_level("warn", f"{sname}: a {fuse:g} A fuse with PoE cameras on it",
                                f"Luma says {lo} to {hi} A when it powers PoE devices: {fuse:g} A can blow under their load.",
                                {"network": "switch"}))
    names, by_port, draws, unknown = {}, {}, [], False
    for c in cams:
        n = c.get("name") or ""
        if not n:
            F.append(_level("error", "A camera has no name", "Give each camera the name PhotonVision and the robot code use.",
                            {"network": "cameras"}))
            continue
        if n in names:
            F.append(_level("error", f"Two cameras are called {n!r}", "Each camera needs its own name.", {"devices": [n]}))
        names[n] = c
        where = {"devices": [n]}
        t = str(c.get("type") or "").lower()
        label = CAMERA_TYPES.get(t, c.get("type") or "camera")
        who = f"{n} ({label})"
        power = str(c.get("power") or "").lower()
        p2 = t == "luma_p2"
        if t and t not in CAMERA_TYPES:
            F.append(_level("info", f"{n}: camera type {c.get('type')!r} isn't one this file knows",
                            "luma_p2 or luma_p1 are checked against Luma's wiring rules; any other is only counted.", where))
        if power not in POWER_WAYS:
            F.append(_level("warn", f"{who}: how is it powered?",
                            "Set \"power\" to poe (802.3at, from the LumaSwitch 2) or weidmuller (a PDH port and fuse).", where))
            continue
        if power == "vrm":
            F.append(_level("error" if p2 else "warn", f"{who}: powered from a VRM",
                            "Luma: never power a P2 from a VRM, it can't supply enough. Use PoE from the LumaSwitch 2, or its "
                            f"Weidmuller connector from a PDH port with a {P2_FUSES_A[0]} or {P2_FUSES_A[1]} A fuse."
                            if p2 else "Check the camera maker's wiring page: a VRM supplies little current.", where))
            continue
        if power == "passive_poe":
            F.append(_level("error" if p2 else "warn", f"{who}: passive 12 V PoE",
                            "Luma: a P2 can't be powered at all by passive 12 V PoE. Only 802.3at (active) PoE, from a "
                            "LumaSwitch 2 or a radio V2's PoE port, with the P2's PoE module fitted." if p2
                            else "Check the camera maker's wiring page for which PoE it takes.", where))
            continue
        if power == "poe":
            if p2 and c.get("poeModule") is False:
                F.append(_level("error", f"{who}: PoE without the PoE module",
                                "A P2 takes PoE only with its PoE module fitted. Fit it, or power it on the Weidmuller connector.", where))
            elif p2 and c.get("poeModule") is None:
                F.append(_level("warn", f"{who}: is its PoE module fitted?",
                                "A P2 takes PoE only with the module (sold with it, or on its own). Set \"poeModule\": true once checked.",
                                where))
            src = c.get("from") or "switch"
            if src == "switch":
                if not sw:
                    F.append(_level("error", f"{who}: PoE from a switch the design doesn't have",
                                    "Add the LumaSwitch 2 under \"network\": \"switch\", or say \"from\": \"radio\".", where))
                port = c.get("switchPort")
                if not isinstance(port, int) or not 1 <= port <= POE_PORTS:
                    F.append(_level("error" if port is not None else "warn", f"{who}: switch port {port!r}",
                                    f"Set \"switchPort\" to the PoE port it's plugged into, 1 to {POE_PORTS} (the fifth port, by "
                                    "the power input, has no PoE: that one is the radio's).", where))
                elif port in by_port:
                    F.append(_level("error", f"{n} and {by_port[port]} are both on switch port {port}", "One PoE device a port.", where))
                else:
                    by_port[port] = n
                w = c.get("drawW")
                if isinstance(w, (int, float)) and w > 0:
                    draws.append(w)
                    if w > POE_PORT_W:
                        F.append(_level("warn", f"{who}: {w:g} W on one PoE port",
                                        f"A LumaSwitch 2 port gives up to {POE_PORT_W:g} W.", where))
                else:
                    unknown = True
            elif src != "radio":
                F.append(_level("warn", f"{who}: PoE from {src!r}", "Set \"from\" to switch (the LumaSwitch 2) or radio.", where))
        if power == "weidmuller":
            fuse = _feed(F, who, c.get("pdh") or {}, ports, f"{P2_FUSES_A[0]} or {P2_FUSES_A[1]} A for a P2" if p2 else "its maker's fuse",
                         where)
            if p2 and fuse is not None:
                if fuse > max(P2_FUSES_A):
                    F.append(_level("error", f"{who}: a {fuse:g} A fuse on its Weidmuller feed",
                                    f"Luma: a {P2_FUSES_A[0]} A or {P2_FUSES_A[1]} A fuse. A bigger one won't protect the camera.", where))
                elif fuse < min(P2_FUSES_A):
                    F.append(_level("warn", f"{who}: a {fuse:g} A fuse on its Weidmuller feed",
                                    f"Luma: a {P2_FUSES_A[0]} A or {P2_FUSES_A[1]} A fuse; a smaller one can blow at start-up.", where))
    if len(on_switch) > POE_PORTS:
        F.append(_level("error", f"{len(on_switch)} PoE cameras on the {sname}", f"It has {POE_PORTS} PoE ports.", {"network": "switch"}))
    total = sum(draws)
    if total > POE_TOTAL_W:
        F.append(_level("warn", f"{sname}: {total:g} W of PoE", f"Its {POE_PORTS} ports share {POE_TOTAL_W:g} W: over that, "
                                "a camera can lose power. Move one to its Weidmuller connector.", {"network": "switch"}))
    if unknown and any(str(c.get("type") or "").lower() == "luma_p2" for c in on_switch):
        F.append(_level("info", "A Luma P2's power draw is not set", NO_DRAW, {"network": "switch"}))
    if sw and not on_switch:
        fuse = ((sw.get("pdh") or {}).get("fuse"))
        if isinstance(fuse, (int, float)) and fuse > SWITCH_FUSE_NO_POE_A:
            F.append(_level("info", f"{sname}: a {fuse:g} A fuse, and nothing on it uses PoE",
                            f"Luma: {SWITCH_FUSE_NO_POE_A} A when it powers no PoE devices.", {"network": "switch"}))
    return F


def network(design):
    """The design's cameras and switch, ready to draw (web/wiring.js), with their findings; None when
    the design lists neither."""
    net = (design or {}).get("network")
    if not net or not (net.get("switch") or net.get("cameras")):
        return None
    sw = net.get("switch") or None
    cams = []
    for c in net.get("cameras") or []:
        t = str(c.get("type") or "").lower()
        pdh = c.get("pdh") or {}
        cams.append({"name": c.get("name") or "", "type": t, "label": CAMERA_TYPES.get(t, c.get("type") or "camera"),
                     "power": str(c.get("power") or "").lower(), "from": c.get("from") or "switch",
                     "port": c.get("switchPort"), "poeModule": c.get("poeModule"), "drawW": c.get("drawW"),
                     "pdh_port": pdh.get("port"), "fuse": pdh.get("fuse", pdh.get("breaker")), "address": c.get("address") or ""})
    out = {"cameras": cams, "findings": check_network(design),
           "limits": {"port_w": POE_PORT_W, "total_w": POE_TOTAL_W, "ports": POE_PORTS, "switch_fuse_a": list(SWITCH_FUSE_A),
                      "p2_fuses_a": list(P2_FUSES_A), "p2_volts": list(P2_VOLTS)}}
    if sw:
        pdh = sw.get("pdh") or {}
        poe = [c for c in cams if c["power"] == "poe" and c["from"] == "switch"]
        draws = [c["drawW"] for c in poe if isinstance(c["drawW"], (int, float)) and c["drawW"] > 0]
        out["switch"] = {"type": str(sw.get("type") or "").lower(),
                         "label": SWITCH_TYPES.get(str(sw.get("type") or "").lower(), sw.get("name") or "Switch"),
                         "pdh_port": pdh.get("port"), "fuse": pdh.get("fuse", pdh.get("breaker")),
                         "used": len(poe), "draw_w": sum(draws) if draws else None, "draw_known": len(draws) == len(poe)}
    return out
