"""After a match or a practice run: what went wrong, when, and where to look.

Reads an AdvantageKit log (a ``.wpilog`` from the robot's USB stick, or downloaded by
AdvantageScope) and lists every event worth a look - brownouts, CAN dropouts, controllers that
rebooted, the CAN bus shutting down, breakers tripping, motors the guard stepped in on, loop
overruns - each with its time in the match and, through the robot's wiring map, the cable, plug or
power feed to check. Devices that dropped out together are judged together, the way the Wiring tab
judges them live: a run of them to the end of the chain is the cable at its start.
"""

from __future__ import annotations

from . import battery
from . import diagnose, monitor, wiring, wpilog

PREFIXES = ("/DriverStation/", "/SystemStats/", "/PowerDistribution/", "/RealOutputs/Motors/",
            "/RealOutputs/LoggedRobot/FullCycleMS", "/RealOutputs/SlothTune/Test",
            "/RealOutputs/SlothTune/Battery", "/RealOutputs/SlothTune/Watch/", "/RealOutputs/SlothTune/Auto",
            # The auto picked on a dashboard (AdvantageKit's LoggedDashboardChooser), for Compare autos.
            "/DashboardInputs/", "/TunableInputs/",
            "/RealOutputs/SlothTune/Gains/", "/RealMetadata/", "/RealOutputs/Wiring/",
            # The drive as the robot saw it (decision 126): wheel states, pose and heading, and the
            # loop's own clock, so a log can be replayed through the monitor and tuned from.
            "/RealOutputs/SwerveStates/", "/RealOutputs/Odometry/", "/RealOutputs/Drive/", "/Timestamp",
            # Decision 320: the robot radio's answers; decision 321: the robot's own alerts, counted.
            "/RealOutputs/Radio/", "/RealOutputs/SlothTune/Faults/",
            # Decision 440: the commands that were running, and what the robot code printed.
            "/RealOutputs/SlothTune/Commands/", "/RealOutputs/Console",
            # Decision 341: the brownout guard's trims and its battery estimate.
            "/RealOutputs/SlothTune/Brownout/",
            # Decision 396: the tags each camera saw.
            "/RealOutputs/SlothTune/Vision/")
# Every struct the robot logged as its own output is read, whatever its name. A replayed log's
# ReplayOutputs are what the laptop's copy of the code computed, not what the robot did: never read.
STRUCT_PREFIX = "/RealOutputs/"
REPLAY_PREFIX = "/ReplayOutputs/"
MEASURED, SETPOINTS = "/RealOutputs/SwerveStates/Measured", "/RealOutputs/SwerveStates/Setpoints"
POSE = "/RealOutputs/Odometry/Robot"


class Series(dict):
    """``{key: [(seconds, value), ...]}``, and what the log said about itself: ``replayed`` (it has
    ReplayOutputs, so it came out of AdvantageKit's replay), ``simulated`` (a simulator wrote it),
    ``undecoded`` (struct entries with no schema, by type), ``year`` (which AdvantageKit's names it had:
    2027's are given their 2026 names too, :mod:`wpilog`) and ``cut_short`` (a compressed log with no end)."""

    replayed = False
    simulated = False
    year = 2026
    cut_short = False

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.undecoded = {}
GAINS = "/RealOutputs/SlothTune/Gains/"
PDH_FAULT_BITS = {24: "brownout", 25: "CAN warning", 26: "hardware fault"}
PDH_STICKY_BITS = {24: "brownout", 25: "CAN warning", 26: "CAN bus-off", 27: "hardware fault",
                   28: "firmware fault", 29: "reset"}
GROUP_S = 0.3          # dropouts this close together are one event
OVERRUN_MS = 25.0
# Decision 320: the robot asks its radio for its status page every 5.81 s (RadioStatus.java), and logs
# Radio/Connected when the answer changes. One missed answer is a busy radio, not evidence; silent for
# RADIO_REBOOT_S or more while the robot code keeps logging is the radio restarting (it takes about a
# minute; a roboRIO about 30 s, and a roboRIO restarting ends the log instead).
RADIO = "/RealOutputs/Radio/Connected"
RADIO_MISS_S = 7.0
RADIO_REBOOT_S = 25.0
FAULTS = "/RealOutputs/SlothTune/Faults/"
BROWNOUT = "/RealOutputs/SlothTune/Brownout/"
BROWNOUT_JOIN_S = 0.5


def read(path):
    """``{key: [(seconds, value), ...]}`` for the keys the summary reads (a :class:`Series`).

    Structs (``struct:Pose2d``, ``struct:SwerveModuleState[]``...) come out as dicts and lists of
    dicts (:mod:`structs`), decoded by the schemas the log carries; WPILib's own geometry decodes
    even before its schema record."""
    from . import structs

    reader, cut = wpilog.open_reader(path)
    starts, out = {}, Series()
    out.cut_short = cut
    schemas = structs.registry()
    getters = {"boolean": "getBoolean", "int64": "getInteger", "double": "getDouble", "float": "getFloat",
               "string": "getString", "double[]": "getDoubleArray", "string[]": "getStringArray",
               # A controller's axes and D-pad (decision 440's buttons lane).
               "float[]": "getFloatArray", "int64[]": "getIntegerArray", "boolean[]": "getBooleanArray"}
    for rec in reader:
        if rec.isStart():
            d = rec.getStartData()
            if d.name.startswith(REPLAY_PREFIX):
                out.replayed = True
            elif d.type == "structschema":
                starts[d.entry] = (d.name, "schema")
            elif d.type.startswith(structs.SCHEMA_PREFIX) and d.name.startswith(STRUCT_PREFIX):
                starts[d.entry] = (d.name, d.type)
            elif d.name.startswith(PREFIXES) and d.type in getters:
                starts[d.entry] = (d.name, getters[d.type])
            continue
        if rec.isControl():
            continue
        e = starts.get(rec.getEntry())
        if not e:
            continue
        try:
            if e[1] == "schema":
                schemas.add_entry(e[0], rec.getRaw())
                continue
            if e[1].startswith(structs.SCHEMA_PREFIX):
                try:
                    v = schemas.decode(e[1], rec.getRaw())
                except structs.SchemaError:
                    out.undecoded[e[1]] = out.undecoded.get(e[1], 0) + 1
                    continue
            else:
                v = getattr(rec, e[1])()
        except Exception:  # noqa: BLE001 - a malformed record is skipped, not fatal
            continue
        if isinstance(v, tuple) or e[1].endswith("Array"):
            v = list(v)
        out.setdefault(e[0], []).append((rec.getTimestamp() / 1e6, v))
    out.simulated = is_simulated(out)
    out.year = 2027 if wpilog.old_names(out) else 2026
    return out


def is_simulated(series):
    """Whether a simulator wrote the log: Sloth Tune's robot library says so where it logs
    (RealMetadata/LogDestination), and AdvantageKit's own metadata does on newer versions."""
    for key in ("/RealMetadata/LogDestination", "/RealMetadata/RuntimeType"):
        for _, v in series.get(key) or []:
            if isinstance(v, str) and "simulat" in v.lower():
                return True
    return False


def wheel_states(series, key=MEASURED):
    """``[(t, [(speed m/s, angle deg), ...]), ...]``: a logged SwerveModuleState[] per loop."""
    import math

    out = []
    for t, states in series.get(key) or []:
        if isinstance(states, list):
            # 2027 renamed SwerveModuleState to SwerveModuleVelocity, and its speed with it.
            out.append((t, [(s["speed"] if "speed" in s else s["velocity"], math.degrees(s["angle"]["value"])) for s in states]))
    return out


def driving(series):
    """How the robot drove: top wheel speed (m/s) and the distance its odometry covered (m), or
    None for a log without them."""
    import math

    top = max((abs(sp) for _, row in wheel_states(series) for sp, _ in row), default=None)
    pts = [(p["translation"]["x"], p["translation"]["y"]) for _, p in series.get(POSE) or []
           if isinstance(p, dict)]
    dist = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])) if len(pts) > 1 else None
    if top is None and dist is None:
        return None
    return {"top_speed_mps": top, "distance_m": dist}


def _value_at(series, t):
    v = None
    for ts, x in series or []:
        if ts > t:
            break
        v = x
    return v


def _rising(series, test=bool):
    """Times a condition becomes true, with how long it lasted."""
    out, start = [], None
    for ts, v in series or []:
        if test(v) and start is None:
            start = ts
        elif not test(v) and start is not None:
            out.append((start, ts - start))
            start = None
    if start is not None:
        out.append((start, (series[-1][0] - start) if series else 0.0))
    return out


def _increments(series):
    """Times an integer counter goes up, and by how much."""
    out, last = [], None
    for ts, v in series or []:
        if last is not None and v is not None and v > last:
            out.append((ts, v - last))
        last = v
    return out


def phases(series):
    """[(start, end, 'auto' | 'teleop' | 'disabled')] from the Driver Station."""
    enabled, auto = series.get("/DriverStation/Enabled", []), series.get("/DriverStation/Autonomous", [])
    times = sorted({t for t, _ in enabled} | {t for t, _ in auto})
    out = []
    for i, t in enumerate(times):
        e, a = _value_at(enabled, t), _value_at(auto, t)
        name = "disabled" if not e else "auto" if a else "teleop"
        if out and out[-1][2] == name:
            continue
        if out:
            out[-1] = (out[-1][0], t, out[-1][2])
        out.append((t, t, name))
    if out and times:
        out[-1] = (out[-1][0], max(t for s in series.values() for t, _ in s[-1:]), out[-1][2])
    return out


def _when(t, ph):
    """'teleop +12.3 s' - time into the phase it happened in."""
    for i, (a, b, name) in enumerate(ph):
        if a <= t < b or (i == len(ph) - 1 and t >= a):
            return f"{name} +{t - a:.1f} s" if name != "disabled" else f"disabled, {t:.1f} s"
    return f"{t:.1f} s"


def motors_in(series):
    names = set()
    for k in series:
        if k.startswith("/RealOutputs/Motors/"):
            names.add(k[len("/RealOutputs/Motors/"):].rsplit("/", 1)[0])
    return sorted(names)


def motor_stats(series):
    """Per motor, from the motor guard's logged rows (robot code from October 2026 on logs ``Rpm``
    and ``AppliedVolts``): ``{"peak_rpm", "rpm_per_volt", "at_limit_frac", "samples"}``.

    ``rpm_per_volt`` is taken only while the motor runs free - plenty of volts, a few amps - where
    speed is the motor's own constant times the volts: 473 for a NEO, 565 for a Vortex, 917 for a
    NEO 550. That tells the motors apart whatever the code says. ``at_limit_frac`` is the share of
    the time it was driven that it sat at its current limit. Either is None with too little data.
    """
    out = {}
    for m in motors_in(series):
        b = f"/RealOutputs/Motors/{m}/"
        rpm = series.get(b + "Rpm") or []
        if not rpm:
            continue
        volts, amps, lim = (dict(series.get(b + k) or []) for k in ("AppliedVolts", "Amps", "LimitA"))
        kvs, driven, at, peak = [], 0, 0, 0.0
        for t, r in rpm:
            if r is None or r != r:
                continue
            peak = max(peak, abs(r))
            v, a, L = volts.get(t), amps.get(t), lim.get(t)
            if v is None or v != v or abs(v) < 1.0:
                continue
            driven += 1
            if a is not None and L and a >= 0.9 * L:
                at += 1
            if abs(v) > 3 and a is not None and a < 8 and abs(r) > 300 and r * v > 0:
                kvs.append(abs(r) / abs(v))
        kvs.sort()
        out[m] = {"peak_rpm": peak, "rpm_per_volt": kvs[len(kvs) // 2] if len(kvs) >= 25 else None,
                  "at_limit_frac": at / driven if driven >= 50 else None, "samples": len(rpm)}
    return out


def snapshot_at(series, t):
    """The robot's motor rows as the Wiring tab would have seen them at time ``t``."""
    rows = []
    for m in motors_in(series):
        b = f"/RealOutputs/Motors/{m}/"
        present = _value_at(series.get(b + "Present"), t)
        rows.append({"name": m, "present": None if present is None else int(bool(present)),
                     "dropouts": _value_at(series.get(b + "Dropouts"), t) or 0,
                     "resets": _value_at(series.get(b + "Resets"), t) or 0,
                     "brownouts": _value_at(series.get(b + "Brownouts"), t) or 0,
                     "bus_volts": _value_at(series.get(b + "BusVolts"), t)})
    can = [_value_at(series.get("/SystemStats/CANBus/" + k), t) or 0
           for k in ("Utilization", "OffCount", "TxFullCount", "ReceiveErrorCount", "TransmitErrorCount")]
    # Decision 274: each bus's own counters, from robot code that logs them.
    per = _value_at(series.get("/RealOutputs/Wiring/CanBuses"), t)
    return {"motors": rows, "can": can,
            "can_buses": wiring.can_buses(per) if isinstance(per, (list, tuple)) else {}}


def radio_gaps(series, end=None):
    """``[(start, seconds, to_the_end)]``: each stretch the robot's radio stopped answering the roboRIO,
    after it had answered once (at power-on the radio takes longer to start than the roboRIO).
    ``to_the_end`` when it never answered again before the log ended."""
    pts = series.get(RADIO) or []
    if end is None:
        end = max((s[-1][0] for s in series.values() if s), default=0.0)
    out, start, answered = [], None, False
    for t, v in pts:
        if v:
            if start is not None:
                out.append((start, t - start, False))
                start = None
            answered = True
        elif answered and start is None:
            start = t
    if start is not None:
        out.append((start, max(0.0, end - start), True))
    return out


def watch_words():
    """The robot's own checks (ModuleWatch's log names), each as ``(what it means, symptom)``."""
    words = {"SteerOff": ("steering more than 10\u00b0 from where it was told to point", "pod_wrong_direction"),
             "SensorsDisagree": ("steering motor encoder and absolute encoder more than 3\u00b0 apart", "pod_drifts"),
             "Backwards": ("wheel turned against its command", "wheel_backwards")}
    for name, rule in monitor.ROBOT_LOG_NAMES.items():
        symptom, text = monitor.RULES[rule]
        words.setdefault(name, (text[3:] if text.startswith("is ") else text, symptom))
    return words


def faults(series, ph=None):
    """Decision 321: each Robot Health fault the robot counted, ``{key: {"count", "t": [...], "when":
    [...], "on_at_end"}}``: how many times it began in this log, and when each began."""
    ph = phases(series) if ph is None else ph
    pre = FAULTS + "Counts/"
    active = series.get(FAULTS + "Active") or []
    on_now = set(active[-1][1] or []) if active else set()
    out = {}
    for key in sorted(k for k in series if k.startswith(pre)):
        ts, last = [], 0
        for t, v in series[key]:
            try:
                v = int(v or 0)
            except (TypeError, ValueError):
                continue
            if v > last:
                ts += [t] * (v - last)
            last = max(last, v)
        name = key[len(pre):]
        if ts:
            out[name] = {"count": len(ts), "t": ts, "when": [_when(t, ph) for t in ts], "on_at_end": name in on_now}
    return out


def brownout_trims(series):
    """Decision 341: each stretch the brownout guard trimmed (or, off, would have trimmed) current limits:
    ``[{"t", "s", "drive_a", "mechanism_a", "mode", "volts"}]``, the lowest caps in the stretch (0: not
    trimmed). Stretches less than BROWNOUT_JOIN_S apart are one."""
    drive, mech = series.get(BROWNOUT + "DriveCapA") or [], series.get(BROWNOUT + "MechanismCapA") or []
    if not drive and not mech:
        return []
    modes = series.get(BROWNOUT + "Mode") or []
    points = sorted({t for t, _ in drive} | {t for t, _ in mech})
    out, cur = [], None
    for t in points:
        d, m = _value_at(drive, t) or 0, _value_at(mech, t) or 0
        if d > 0 or m > 0:
            if cur is None or (cur["end"] is not None and t - cur["end"] > BROWNOUT_JOIN_S):
                cur = {"t": t, "end": None, "drive_a": 0, "mechanism_a": 0}
                out.append(cur)
            cur["end"] = None
            cur["drive_a"] = d if d > 0 and (not cur["drive_a"] or d < cur["drive_a"]) else cur["drive_a"]
            cur["mechanism_a"] = m if m > 0 and (not cur["mechanism_a"] or m < cur["mechanism_a"]) else cur["mechanism_a"]
        elif cur is not None and cur["end"] is None:
            cur["end"] = t
    end = max((s[-1][0] for s in series.values() if s), default=0.0)
    volts = series.get("/SystemStats/BatteryVoltage") or series.get("/PowerDistribution/Voltage") or []
    for e in out:
        stop = e.pop("end")
        stop = end if stop is None else stop
        e["s"] = max(0.02, stop - e["t"])
        e["mode"] = _value_at(modes, e["t"]) or "shadow"
        vs = [v for ts, v in volts if e["t"] - 0.1 <= ts <= stop and isinstance(v, (int, float)) and v > 1]
        e["volts"] = min(vs) if vs else None
    return out


# Decision 391: what each check reads. A log without it can't show the trouble, which is not the same as
# the trouble not being there. (kind, what a person calls it, (keys, all needed; a "*" motor row is any
# motor's), what the log is missing)
_ROW = "/RealOutputs/Motors/*/"
NEEDS = [
    ("brownout", "Brownouts", ("/SystemStats/BrownedOut",), "the roboRIO's brownout flag"),
    ("near_miss", "Near brownouts", ("volts",), "a battery voltage"),
    ("busoff", "The CAN bus shutting down", ("/SystemStats/CANBus/OffCount",), "the CAN bus counters"),
    ("can_errors", "CAN errors", ("/SystemStats/CANBus/ReceiveErrorCount",), "the CAN error counters"),
    ("dropout", "Devices dropping off CAN", (_ROW + "Present",), "Sloth Tune's motor rows"),
    ("reboot", "Controllers rebooting", (_ROW + "Resets",), "Sloth Tune's motor rows"),
    ("breaker", "Breakers tripping", ("/PowerDistribution/Faults",), "the PDH's faults"),
    ("guard", "Motors overheating", (_ROW + "Stage",), "the motor guard's rows"),
    ("overrun", "Long robot loops", ("/RealOutputs/LoggedRobot/FullCycleMS",), "loop times"),
    # A check is logged when it first starts, so the library being there is what says they ran.
    ("watch", "The robot's swerve checks", (_ROW + "Present",), "Sloth Tune's robot library"),
    ("jam", "Jams", (_ROW + "Rpm", _ROW + "AppliedVolts", _ROW + "Amps"), "each motor's speed, volts and amps"),
    ("damage", "Trouble right after a hit", (MEASURED,), "the wheels' speeds (SwerveStates)"),
]


def enabled_s(ph):
    """Seconds enabled, from :func:`phases`."""
    return sum(b - a for a, b, name in ph if name != "disabled")


def looked(series):
    """``{kind: what the log lacks, or None when that check had something to read}`` (decision 391)."""
    ends = {k.rsplit("/", 1)[-1] for k in series if k.startswith("/RealOutputs/Motors/") and series[k]}

    def has(key):
        if key == "volts":
            return bool(series.get("/SystemStats/BatteryVoltage") or series.get("/PowerDistribution/Voltage"))
        return key[len(_ROW):] in ends if key.startswith(_ROW) else bool(series.get(key))
    return {kind: None if all(has(k) for k in keys) else lacks for kind, _, keys, lacks in NEEDS}


def summarize(series, wiring_map=None):
    """The report: match info, phases, a timeline of events, and where to look."""
    ph = phases(series)
    end = max((s[-1][0] for s in series.values() if s), default=0.0)
    events = []

    # ``kind`` and ``value`` (decision 310): what sort of event, and its number, so the same trouble can
    # be followed from one match to the next (postmatch.py).
    def ev(t, level, text, learn=None, where=None, kind=None, value=None):
        events.append({"t": t, "when": _when(t, ph), "level": level, "text": text,
                       "learn": learn, "where": where or {}, "kind": kind, "value": value})

    for t, dur in _rising(series.get("/SystemStats/BrownedOut")):
        vmin = min((v for ts, v in series.get("/SystemStats/BatteryVoltage", []) if t - 1 <= ts <= t + dur + 1),
                   default=float("nan"))
        ev(t, "error", f"Brownout for {dur:.2f} s (battery down to {vmin:.1f} V): the roboRIO cut motor output.",
           "voltage_sag", kind="brownout", value=vmin)
    # Decision 341: the brownout guard's trims; off (shadow), what it would have trimmed.
    for b in brownout_trims(series):
        parts = ([f"the mechanisms to {b['mechanism_a']:.0f} A"] if b["mechanism_a"] else []) + (
            [f"the drive to {b['drive_a']:.0f} A"] if b["drive_a"] else [])
        on = b["mode"] == "on"
        low = f" (battery down to {b['volts']:.1f} V)" if b["volts"] else ""
        ev(b["t"], "warn" if on else "info",
           f"The brownout guard {'trimmed' if on else 'would have trimmed'} {' and '.join(parts)} for {b['s']:.1f} s"
           f"{low}{'' if on else ': it is off, so nothing changed'}.", "voltage_sag",
           kind="brownout_trim" if on else "brownout_shadow", value=b["drive_a"] or b["mechanism_a"])
    batt = [v for _, v in series.get("/SystemStats/BatteryVoltage", []) if v and v > 1]
    for t, n in _increments(series.get("/SystemStats/CANBus/OffCount")):
        ev(t, "error", f"The CAN bus shut itself down{'' if n == 1 else f' {n} times'} (bus-off).",
           "can_termination", {"bus": True}, kind="busoff", value=n)
    for t, dur in _rising(series.get("/SystemStats/CANBus/ReceiveErrorCount"), lambda v: (v or 0) > 0):
        ev(t, "warn", f"CAN receive errors for {dur:.1f} s.", "can_termination", {"bus": True}, kind="can_errors", value=dur)
    for t, dur in _rising(series.get("/SystemStats/CANBus/TransmitErrorCount"), lambda v: (v or 0) > 0):
        ev(t, "warn", f"CAN transmit errors for {dur:.1f} s.", "can_termination", {"bus": True}, kind="can_errors", value=dur)

    ports = (wiring_map or {}).get("pdhPorts", {})
    by_port = {}
    for name, p in ports.items():
        by_port.setdefault(p, []).append(name)
    for key, bits, label in (("/PowerDistribution/Faults", PDH_FAULT_BITS, "PDH"),):
        last = 0
        for ts, v in series.get(key, []):
            v = int(v or 0)
            new = v & ~last
            for bit in range(24):
                if new & (1 << bit):
                    who = ", ".join(by_port.get(bit, [])) or "nothing mapped"
                    ev(ts, "error", f"PDH port {bit}'s breaker tripped ({who}).", "power_path",
                       {"pdh_port": bit, "devices": by_port.get(bit, [])}, kind="breaker", value=bit)
            for bit, what in bits.items():
                if new & (1 << bit):
                    ev(ts, "warn", f"{label} reported a {what}.", "power_path", kind="pdh_fault", value=what)
            last = v

    drops = []
    for m in motors_in(series):
        b = f"/RealOutputs/Motors/{m}/"
        for t, dur in _rising(series.get(b + "Present"), lambda v: v is False or v == 0):
            drops.append((t, dur, m))
        for t, n in _increments(series.get(b + "Resets")):
            ev(t, "warn", f"{m} lost power and rebooted.", "power_path",
               {"devices": [m], "pdh_port": ports.get(m)}, kind="reboot")
        for t, n in _increments(series.get(b + "Brownouts")):
            ev(t, "info", f"{m} saw low supply voltage.", "power_path", {"devices": [m]}, kind="low_supply")
        last = "OK"
        for ts, stage in series.get(b + "Stage", []):
            if stage != last and stage in ("WARN", "DERATE", "SHUTOFF"):
                ev(ts, "error" if stage == "SHUTOFF" else "warn", f"{m}: motor guard {stage}.",
                   "heat_estimate", {"devices": [m]}, kind="guard", value=stage)
            last = stage
        seen = set()
        for ts, flags in series.get(b + "Flags", []):
            for f in (flags or "").split("; "):
                if f and f not in seen and "not heard" not in f:
                    seen.add(f)
                    ev(ts, "warn", f"{m}: {f}.", None, {"devices": [m]}, kind="motor_flag", value=f)

    # The robot's own checks (ModuleWatch): each new episode, with who and what to look at. The
    # same check starting on most modules within a second is one event: something they share.
    words = watch_words()
    watched, starts = {}, []
    for key in sorted(k for k in series if k.startswith("/RealOutputs/SlothTune/Watch/")):
        module, _, rule = key[len("/RealOutputs/SlothTune/Watch/"):].rpartition("/")
        watched.setdefault(rule, set()).add(module)
        starts += [(t, rule, module) for t, _ in _increments(series.get(key))]
    starts.sort()
    told = set()
    for i, (t, rule, module) in enumerate(starts):
        if i in told:
            continue
        what, symptom = words.get(rule, (rule, None))
        title = next((x["title"] for x in diagnose.SYMPTOMS if x["id"] == symptom), None)
        look = f" Troubleshoot: \"{title}\"." if title else ""
        together = [j for j in range(i, len(starts)) if j not in told and starts[j][1] == rule
                    and starts[j][0] - t <= 1.0]
        mods = sorted({starts[j][2] for j in together})
        # Modules share a battery and a bus; mechanisms are each their own (and not modules).
        swerve = not monitor.ROBOT_LOG_NAMES.get(rule, "").startswith("system_")
        if swerve and len(mods) >= 3 and 2 * len(mods) > len(watched[rule]):
            told.update(together)
            ev(t, "warn", f"{len(mods)} modules at once ({', '.join(mods)}): {what}. Look first at what they"
               f" share: pushing or being pushed, the battery, the CAN bus.{look}", None,
               {"modules": mods, "symptom": symptom}, kind="watch_group", value=rule)
            continue
        told.add(i)
        who = "The robot" if module == "Robot" else module
        ev(t, "warn", f"{who}: {what}.{look}", None, {"module": module, "symptom": symptom}, kind="watch", value=rule)

    # Decision 320: the radio stopped answering the roboRIO while the robot code ran and logged on: the
    # radio, not the roboRIO (a roboRIO restarting ends the log, below).
    sim = bool(getattr(series, "simulated", False))
    for t, dur, to_end in radio_gaps(series, end):
        if to_end:
            if dur < RADIO_MISS_S:
                continue
            ev(t, "error", f"The radio stopped answering the roboRIO {dur:.0f} s before this log ended, and never "
               "answered again: the radio lost power, or the whole robot did.", "robot_network", {"radio": True},
               kind="radio_lost", value=dur)
        elif dur >= RADIO_REBOOT_S:
            ev(t, "error", f"The radio stopped answering the roboRIO for {dur:.0f} s while the robot code kept running: "
               "about as long as a radio takes to restart, so the radio lost power or rebooted, not the roboRIO.",
               "robot_network", {"radio": True}, kind="radio_lost", value=dur)
        elif dur >= RADIO_MISS_S:
            ev(t, "warn", f"The radio didn't answer the roboRIO for {dur:.0f} s while the robot code kept running: "
               "too short for a radio restart, so the Ethernet cable between the radio and the roboRIO, or the "
               "radio's power flickering.", "robot_network", {"radio": True}, kind="radio_lost", value=dur)
    enabled = series.get("/DriverStation/Enabled") or []
    if enabled and enabled[-1][1] and not sim:
        radio = series.get(RADIO) or []
        tail = (" The radio answered the roboRIO right up to the end, so the radio didn't go first."
                if radio and radio[-1][1] else "")
        ev(end, "error", "The log stops while the robot was enabled: the roboRIO lost power or rebooted, or the robot "
           "code crashed (a roboRIO is back in about 30 s, a radio in about a minute)." + tail, "power_path",
           {"radio": bool(tail)}, kind="log_cut")

    # Gains changed while the robot code ran (from the laptop or AdvantageScope): a robot that
    # drove differently halfway through has its reason here.
    # The robot logs why with every change (SlothTune/Gains/Reason, a string): say it.
    reasons = series.get(GAINS + "Reason") or []

    def why(ts):
        r = [v for t, v in reasons if t <= ts + 1e-6]
        return f": {r[-1]}" if r and r[-1] else ""

    for key in sorted(k for k in series if k.startswith(GAINS) and k != GAINS + "Reason"):
        pts = [(t, v) for t, v in series[key] if isinstance(v, (int, float))]
        for (_, a), (ts, b) in zip(pts, pts[1:]):
            if a != b:
                ev(ts, "info", f"Gain {key[len(GAINS):]} changed from {a:g} to {b:g} (live, not saved){why(ts)}.", kind="gain")

    # Group dropouts that happened together, and judge each group with the wiring rules.
    drops.sort()
    groups, cur = [], []
    for d in drops:
        if cur and d[0] - cur[0][0] > GROUP_S:
            groups.append(cur)
            cur = []
        cur.append(d)
    if cur:
        groups.append(cur)
    where_to_look = []
    for g in groups:
        t0 = g[0][0]
        names = sorted({m for _, _, m in g})
        longest = max(d for _, d, _ in g)
        ev(t0, "error", f"Off the CAN bus for up to {longest:.2f} s: {', '.join(names)}.", "can_bus",
           {"devices": names}, kind="dropout", value=longest)
        if wiring_map:
            snap = {"motors": [{"name": n, "present": 0 if n in names else 1} for n in motors_in(series)]}
            for f in wiring.diagnose(wiring_map, snap):
                f = dict(f)
                f["when"] = _when(t0, ph)
                where_to_look.append(f)

    cycles = [v for _, v in series.get("/RealOutputs/LoggedRobot/FullCycleMS", []) if v is not None]
    over = [v for v in cycles if v > OVERRUN_MS]
    events.sort(key=lambda e: e["t"])

    findings = []
    seen_titles = set()
    for f in where_to_look:
        if f["title"] not in seen_titles:
            seen_titles.add(f["title"])
            findings.append(f)
    resets = {}
    for e in events:
        if e.get("kind") == "reboot":
            m = e["where"]["devices"][0]
            resets[m] = resets.get(m, 0) + 1
    if wiring_map or resets:
        snap = {"motors": [{"name": m, "present": 1, "resets": n} for m, n in resets.items()]}
        for f in wiring.diagnose(wiring_map or {"buses": [], "pdhPorts": {}}, snap):
            if f["title"] not in seen_titles:
                seen_titles.add(f["title"])
                findings.append(f)
    if over and len(over) > 0.01 * max(1, len(cycles)):
        findings.append({"level": "warn", "title": f"{len(over)} robot loops ran long (worst {max(over):.0f} ms)",
                         "why": "Each loop should take 20 ms. Long loops make the robot stutter and every "
                                "control loop run late. AdvantageScope shows which part of the code took the "
                                "time (LoggedRobot/UserCodeMS, GCTimeMS)."})
    info = {k.split("/")[-1]: v[-1][1] for k, v in series.items()
            if k in ("/DriverStation/EventName", "/DriverStation/MatchNumber", "/DriverStation/MatchType",
                     "/DriverStation/FMSAttached") and v}
    errors = sum(1 for e in events if e["level"] == "error")
    warns = sum(1 for e in events if e["level"] == "warn")
    on, look = enabled_s(ph), looked(series)
    blind = [words.lower() if not words.startswith("The CAN") and not words.startswith("CAN") else words
             for kind, words, _, _ in NEEDS if look[kind]]
    summary = ("The robot was never enabled in this log: there is nothing to judge." if not events and on <= 0 else
               f"Nothing wrong found in {on:.0f} s enabled"
               + (f", but this log can't show {len(blind)} of the {len(NEEDS)} things checked." if blind else ".")
               if not events else
               f"{errors} errors and {warns} warnings in {end:.0f} s"
               + (f"; battery low {min(batt):.1f} V" if batt else ""))
    ids = [v for _, v in series.get("/RealOutputs/SlothTune/Battery", []) if v]
    bat = battery.report({"battery": ids[-1] if ids else None}, pairs=battery.pairs_from_log(series),
                         source="the PDH's voltage and total current over the whole log")
    findings.extend(bat["findings"])
    if not ids and series.get("/RealOutputs/SlothTune/Battery") is not None:
        findings.append({"level": "info", "title": "Nobody picked which battery was in",
                         "why": "Pick it on the dashboard (Battery) after each swap, so this log counts "
                                "toward that battery's history.", "learn": "battery"})
    findings.extend(log_notes(series))
    return {"info": info, "duration_s": end, "phases": ph, "battery_min": min(batt) if batt else None,
            "loop_overruns": len(over), "enabled_s": on, "looked": look,
            "cant_see": [f"{words}: this log doesn't have {look[kind]}." for kind, words, _, _ in NEEDS if look[kind]],
            "events": events, "findings": findings, "summary": summary,
            "battery": bat["battery"], "driving": driving(series),
            "faults": faults(series, ph), "faults_logged": any(k.startswith(FAULTS) for k in series),
            "radio_logged": bool(series.get(RADIO)), "radio_answered": any(v for _, v in series.get(RADIO) or []),
            "simulated": bool(getattr(series, "simulated", False)),
            "replayed": bool(getattr(series, "replayed", False))}


def log_notes(series):
    """What kind of log this is, where that changes what its numbers mean."""
    out = []
    if getattr(series, "simulated", False):
        out.append({"level": "info", "title": "A simulator wrote this log",
                    "why": "Its motors, battery and CAN bus are the simulator's, not a robot's: a clean "
                           "summary says nothing about the real wiring, and the drive's voltages are not "
                           "the SPARKs' (the simulated drive bypasses them), so it can't tune the drive."})
    if getattr(series, "replayed", False):
        out.append({"level": "info", "title": "A replayed log: read for what the robot did",
                    "why": "AdvantageKit's replay added ReplayOutputs, what this laptop's copy of the code "
                           "worked out afterwards. They are left out: this summary is the robot's own "
                           "outputs (RealOutputs) from the match."})
    if getattr(series, "cut_short", False):
        out.append({"level": "info", "title": "The log's last moments are missing",
                    "why": "The robot was switched off while it was writing a compressed log, so the end never "
                           "reached the file. Everything before that is read."})
    skipped = getattr(series, "undecoded", None) or {}
    if skipped:
        out.append({"level": "info", "title": f"{sum(skipped.values())} logged values had no description to read them by",
                    "why": "The log has no schema for " + ", ".join(sorted(k.split(":", 1)[-1] for k in skipped))
                           + ". The rest of the log is read."})
    return out


def summarize_file(path, wiring_map=None):
    return summarize(read(path), wiring_map)

