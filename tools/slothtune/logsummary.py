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
            # Decision 437: the boot report, what each controller remembered when the code started.
            "/RealOutputs/SlothTune/Boot/",
            # Decision 428: the CAN listener's quiet spells (canheard.read_log).
            "/RealOutputs/SlothTune/Can/",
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
    2027's are given their 2026 names too, :mod:`wpilog`), ``cut_short`` (a compressed log with no end) and
    ``frames`` (decision 427: each SPARK's missing frames from REV's own log, once :mod:`otherlogs` has lined
    it up with this one; None without it) and ``link`` (decision 436: the Driver Station's drops and Wi-Fi
    numbers from its own log, lined up the same way; None without it). ``clock0`` (decision 624): what the log's
    own clock read as it began, taken off every time in it (:func:`own_clock`)."""

    replayed = False
    simulated = False
    year = 2026
    cut_short = False
    damaged = 0         # decision 586: records that couldn't be read
    unread = 0.0        # and how much of the file (0 to 1) comes after damage the reader can't get past
    commands_v3 = False     # the running commands came from WPILib's Commands v3 scheduler (decision 501)
    command_times = None    # which command used how much of the loop (commandsv3.times, decision 502)
    frames = None
    link = None
    clock0 = 0.0

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.undecoded = {}
GAINS = "/RealOutputs/SlothTune/Gains/"
PDH_FAULT_BITS = {24: "brownout", 25: "CAN warning", 26: "hardware fault"}
# The sticky word is AdvantageKit's own packing (pdp_reader.cc, 26.0.2), not WPILib's: WPILib puts the
# hardware fault at bit 27, AdvantageKit puts "it restarted" there, and a PDH has restarted every time it
# was switched on. Read with WPILib's table, every log would show a hardware fault. The robot library's
# HealthLog.java holds the same two tables, and a test keeps the four in step.
PDH_STICKY_BITS = {24: "brownout", 25: "CAN warning", 26: "CAN bus-off", 27: "reset",
                   28: "hardware fault", 29: "firmware fault"}
GROUP_S = 0.3          # dropouts this close together are one event
OVERRUN_MS = 25.0
# Decision 320: the robot asks its radio for its status page every 5.81 s (RadioStatus.java), and logs
# Radio/Connected when the answer changes. One missed answer is a busy radio, not evidence; silent for
# RADIO_REBOOT_S or more while the robot code keeps logging is the radio restarting (it takes about a
# minute; a roboRIO about 30 s, and a roboRIO restarting ends the log instead).
RADIO = "/RealOutputs/Radio/Connected"
RADIO_MISS_S = 7.0
RADIO_REBOOT_S = 25.0
# Decision 492: a reboot counted this soon before the same controller drops off the CAN bus is not a reboot. A
# library from before 2026-12-27 read the reset flag from a fault report that had already timed out
# (dslog.REBOOT_DOUBT_S: the same number, for the same line in a Driver Station log).
REBOOT_DOUBT_S = 2.0
FAULTS = "/RealOutputs/SlothTune/Faults/"
BROWNOUT = "/RealOutputs/SlothTune/Brownout/"
BROWNOUT_JOIN_S = 0.5
# Decision 434: what AdvantageKit logs of the roboRIO itself every loop (LoggedSystemStats, read from the
# 26.0.2 jar): each user rail's Voltage, Current, Active and CurrentFaults, CommsDisableCount, and
# BatteryVoltage, which is the roboRIO's own input voltage (getVoltageVin), not the PDH's.
STATS = "/SystemStats/"
RAILS = (("3v3Rail", "3.3 V"), ("5vRail", "5 V"), ("6vRail", "6 V"))
RAIL_FEEDS = {"3.3 V": "the 3.3 V pins that power sensors", "5 V": "the 5 V pins that power sensors",
              "6 V": "the 6 V pins that power servos"}
RAIL_LOOK = {"3.3 V": "a sensor wire on a 3.3 V pin that is shorted or pulls too much: unplug the sensors on the "
                      "3.3 V pins one at a time, and look for a pinched or bare wire",
             "5 V": "a sensor wire on a 5 V pin that is shorted or pulls too much: unplug the sensors on the 5 V "
                    "pins (DIO, analog) one at a time, and look for a pinched or bare wire",
             "6 V": "the servo rail: a servo that is stalled or jammed, too many servos for the roboRIO's own "
                    "supply, or a shorted servo wire"}
RAIL_JOIN_S = 1.0      # a rail's fault count going up again this soon is the same fault
COMMS = STATS + "CommsDisableCount"
COMMS_BEFORE_S = 0.3   # "enabled just before": the count goes up as the robot is disabled
ESTOP = "/DriverStation/EmergencyStop"      # decision 479: AdvantageKit logs the Driver Station's own signal
# The roboRIO's input against the PDH's reading. The roboRIO draws a few amps through its own fused port, so
# a healthy feed loses hundredths of a volt. RIO_UNDER_V: its typical reading this far under the PDH's
# through a whole log (the two meters can disagree by a tenth or two). RIO_DIP_V (powerdips.WIRE_V): this
# far under the lowest the PDH read within RIO_NEAR_S either side, twice running, so a PDH reading that
# arrives a loop late is never mistaken for it.
RIO_UNDER_V = 0.5
RIO_DIP_V = 1.0
RIO_NEAR_S = 0.2
RIO_MIN_SAMPLES = 50
# Decision 436: the radio's own answer (Radio/Status, the body of http://10.TE.AM.1/status). Field names
# from the radio's software (github.com/patfair/frc-radio-api, README and radio/network_status.go, read
# 12-25): "status" is ACTIVE when it is up (CONFIGURING while it is being set up; BOOTING is taken from
# the name of its constant); each of networkStatus6 and networkStatus24 has isLinked, signalDbm,
# signalNoiseRatio, rxRateMbps, txRateMbps, bandwidthUsedMbps and connectionQuality, the radio's own grade
# of the link from its bit rate: excellent, good, caution, warning, or blank when nothing is linked.
# -999 is its "couldn't measure". Not yet seen from a real radio on this robot.
RADIO_STATUS = "/RealOutputs/Radio/Status"
RADIO_ASK_S = 5.81         # RadioStatus.PERIOD_S: how often the robot asks
RADIO_TIMEOUT_S = 1.0      # RadioStatus.TIMEOUT_MS
RADIO_UP = "ACTIVE"
RADIO_NOT_UP = ("BOOTING", "CONFIGURING")
RADIO_POOR = ("caution", "warning")
RADIO_NETS = (("networkStatus6", "6 GHz"), ("networkStatus24", "2.4 GHz"))
RADIO_NO_READING = -999


def own_clock(series):
    """Decision 624: puts a log on its own clock, 0 as it began, in place. Returns what its clock read then.

    AdvantageKit stamps a log with the roboRIO's clock, which counts from when the roboRIO got its power and not
    from when the code started. A log written after a deploy, or after the code restarted in a match, begins
    minutes in, and everything here takes a log's last stamp for its length: a 37 s run half an hour after
    power-on read as 1837 s, all of it in the last 2% of the timeline. The first Driver Station record is the
    first loop; what the log says of itself (its metadata) can be stamped earlier, and is put at 0."""
    first = series.get("/DriverStation/Enabled")
    t0 = first[0][0] if first else min((s[0][0] for s in series.values() if s), default=0.0)
    if t0 <= 0:
        return 0.0
    for k in list(series):
        series[k] = [(max(0.0, t - t0), v) for t, v in series[k]]
    return t0


def read(path):
    """``{key: [(seconds, value), ...]}`` for the keys the summary reads (a :class:`Series`).

    Structs (``struct:Pose2d``, ``struct:SwerveModuleState[]``...) come out as dicts and lists of
    dicts (:mod:`structs`), decoded by the schemas the log carries; WPILib's own geometry decodes
    even before its schema record."""
    from . import commandsv3, structs

    reader, cut = wpilog.open_reader(path)
    starts, out = {}, Series()
    out.cut_short = cut
    v3 = {}             # decision 501: WPILib's Commands v3 scheduler, wherever the robot logs it
    schemas = structs.registry()
    getters = {"boolean": "getBoolean", "int64": "getInteger", "double": "getDouble", "float": "getFloat",
               "string": "getString", "double[]": "getDoubleArray", "string[]": "getStringArray",
               # A controller's axes and D-pad (decision 440's buttons lane).
               "float[]": "getFloatArray", "int64[]": "getIntegerArray", "boolean[]": "getBooleanArray"}
    size = 0
    for rec in reader:
        size += wpilog.length(rec)
        if rec.isStart():
            d = wpilog.start_of(rec)
            if d is None:
                out.damaged += 1
            elif d.name.startswith(REPLAY_PREFIX):
                out.replayed = True
            elif d.type == "structschema":
                starts[d.entry] = (d.name, "schema")
            elif d.type == commandsv3.TYPE:
                starts[d.entry] = (d.name, "v3")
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
            if e[1] == "v3":
                v3.setdefault(e[0], []).append((rec.getTimestamp() / 1e6, bytes(rec.getRaw())))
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
    out.unread = wpilog.unread(path, size)
    out.year = 2027 if wpilog.old_names(out) else 2026
    alone = not out
    out.clock0 = own_clock(out)
    v3 = {k: [(max(0.0, t - out.clock0), b) for t, b in seq] for k, seq in v3.items()} if out.clock0 else v3
    if v3 and not out.get(commandsv3.ACTIVE):       # Sloth Tune's own list says more: it comes first
        snaps = commandsv3.pick(v3)
        if alone:           # WPILib's own log, not AdvantageKit's: its clock need not start near 0
            snaps = [(t - snaps[0][0], b) for t, b in snaps]
        running, loops = commandsv3.read(snaps)
        if any(lines for _, lines in running):
            out[commandsv3.ACTIVE], out.commands_v3 = running, True
            out.command_times = commandsv3.times(loops)         # decision 502
            if out.command_times:
                out[commandsv3.TIME] = [(t, ms) for t, ms, _ in loops if ms is not None]
    out.simulated = is_simulated(out)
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


def _bus_volts(series):
    """The bus voltage as the robot logged it: the roboRIO's, else the PDH's; readings of 0 left out."""
    for key in (STATS + "BatteryVoltage", "/PowerDistribution/Voltage"):
        pts = [(t, v) for t, v in series.get(key) or [] if isinstance(v, (int, float)) and v > 1]
        if pts:
            return pts
    return []


def _lowest(pts, a, b):
    """The lowest of a logged value from ``a`` to ``b``, counting the one held from before ``a``."""
    vals = [v for t, v in pts if a <= t <= b]
    held = _value_at(pts, a)
    if held is not None:
        vals.append(held)
    return min(vals) if vals else None


def rail_faults(series):
    """Decision 434: each time one of the roboRIO's user rails counted a fault during the log,
    ``[{"t", "rail", "n", "volts", "amps", "off", "brownout"}]``: the rail ("3.3 V", "5 V", "6 V"), how many
    the count went up by (rises within RAIL_JOIN_S are one), the rail's lowest voltage and highest current
    within half a second, whether the roboRIO switched the rail off then, and whether the roboRIO was
    browned out within a second (WPILib: a rail is switched off by a brownout as well as by a short, so the
    two together are said, never told apart). A count already above zero when the log began is from before
    it, and is not counted."""
    brown = _rising(series.get(STATS + "BrownedOut"))
    out = []
    for key, name in RAILS:
        base = f"{STATS}{key}/"
        for t, n in _increments(series.get(base + "CurrentFaults")):
            if out and out[-1]["rail"] == name and t - out[-1]["end"] <= RAIL_JOIN_S:
                out[-1]["n"] += n
                out[-1]["end"] = t
            else:
                out.append({"t": t, "end": t, "rail": name, "n": n, "key": base})
    for g in out:
        a, b, base = g["t"] - 0.5, g.pop("end") + 0.5, g.pop("key")
        num = lambda k: [v for ts, v in series.get(base + k) or [] if a <= ts <= b and isinstance(v, (int, float))]  # noqa: E731
        volts, amps = num("Voltage"), num("Current")
        g["volts"], g["amps"] = (min(volts) if volts else None), (max(amps) if amps else None)
        g["off"] = any(v is False for ts, v in series.get(base + "Active") or [] if a <= ts <= b)
        g["brownout"] = any(t0 - 0.5 <= b and t0 + d + 0.5 >= a for t0, d in brown)
    return sorted(out, key=lambda g: g["t"])


def comms_disables(series, end=None, radio=None):
    """Decision 434: each time the roboRIO's comms-disable count went up (it turned its outputs off
    because it stopped hearing the Driver Station), ``[{"t", "n", "enabled", "radio", "wifi"}]``:
    whether the robot was enabled just before, whether the radio was not answering the roboRIO around
    then (:func:`radio_gaps`), and whether the radio said its Wi-Fi link had dropped (:func:`radio_report`).
    A radio gap is only noticed at the next time the robot asks, so "around then" reaches RADIO_ASK_S on."""
    ups = _increments(series.get(COMMS))
    if not ups:
        return []
    gaps = radio_gaps(series, end)
    radio = radio_report(series) if radio is None else radio
    links = [x["t"] for net in (radio or {}).get("nets", {}).values() for x in net["drops"]]
    on = series.get("/DriverStation/Enabled") or []
    reach = RADIO_ASK_S + RADIO_TIMEOUT_S + 1.0
    return [{"t": t, "n": n, "enabled": bool(_value_at(on, t - COMMS_BEFORE_S)),
             "radio": any(a - reach <= t <= a + d + 1.0 for a, d, _ in gaps),
             "wifi": any(t - 1.0 <= x <= t + reach for x in links)} for t, n in ups]


def rio_feed(series):
    """Decision 434: the roboRIO's own input voltage against the PDH's, ``{"under_v", "samples", "dips":
    [{"t", "s", "rio_v", "pdh_v"}]}``, or None without enough of both. ``under_v``: how far under the
    PDH's reading the roboRIO's typically sat through the log (the middle difference). ``dips``: stretches
    its reading fell RIO_DIP_V or more under the lowest the PDH read within RIO_NEAR_S either side, on top
    of that typical difference, for two readings running.

    What it can't tell: a real loss in the roboRIO's feed from two meters that disagree, so the
    sustained difference says "compare them with a multimeter"; and nothing at all without a PDH voltage."""
    import bisect

    rio = [(t, v) for t, v in series.get(STATS + "BatteryVoltage") or [] if isinstance(v, (int, float)) and v > 1]
    pdh = [(t, v) for t, v in series.get("/PowerDistribution/Voltage") or [] if isinstance(v, (int, float)) and v > 1]
    if len(rio) < RIO_MIN_SAMPLES or len(pdh) < RIO_MIN_SAMPLES:
        return None
    pt, pv = [t for t, _ in pdh], [v for _, v in pdh]
    rows = []        # (t, the roboRIO's, the PDH's then, the PDH's lowest nearby)
    for t, v in rio:
        k = bisect.bisect_right(pt, t) - 1
        if k < 0:
            continue
        lo = max(0, bisect.bisect_right(pt, t - RIO_NEAR_S) - 1)
        rows.append((t, v, pv[k], min(pv[lo:bisect.bisect_right(pt, t + RIO_NEAR_S)])))
    if len(rows) < RIO_MIN_SAMPLES:
        return None
    diffs = sorted(p - v for _, v, p, _ in rows)
    under = diffs[len(diffs) // 2]
    dips, run = [], []
    for row in rows + [None]:
        if row is not None and row[3] - row[1] - max(0.0, under) >= RIO_DIP_V:
            run.append(row)
            continue
        if len(run) >= 2:
            worst = min(run, key=lambda r: r[1])
            if dips and run[0][0] - dips[-1]["t"] - dips[-1]["s"] <= 0.3:
                dips[-1]["s"] = round(run[-1][0] - dips[-1]["t"], 3)
                if worst[1] < dips[-1]["rio_v"]:
                    dips[-1]["rio_v"], dips[-1]["pdh_v"] = worst[1], worst[2]
            else:
                dips.append({"t": run[0][0], "s": round(run[-1][0] - run[0][0], 3), "rio_v": worst[1], "pdh_v": worst[2]})
        run = []
    return {"under_v": under, "samples": len(rows), "dips": dips}


def radio_power(series, end=None):
    """Decision 436: each radio gap (:func:`radio_gaps`) lined up with the battery's voltage:
    ``[{"t", "s", "to_end", "low_v", "dip"}]``. The robot asks its radio every RADIO_ASK_S, so a gap is
    noticed up to that long (plus the RADIO_TIMEOUT_S it waits) after it began: ``low_v`` is the bus
    voltage's lowest from then (and a second more) to when it was noticed, and ``dip`` whether that was a
    deep dip: under battery.NEAR_MISS_V, the line the tool already calls a near brownout.

    A deep dip just before points at the radio's power feed; steady voltage points away from the battery,
    at the radio's own power plug or the Ethernet cable. It can't say more than "points at": the radio's
    own supply voltage is not logged. ``low_v`` None when the log has no bus voltage. A gap shorter than
    RADIO_MISS_S is one missed answer, and is left out as the summary leaves it out."""
    volts = _bus_volts(series)
    reach = RADIO_ASK_S + RADIO_TIMEOUT_S + 1.0
    out = []
    for t, dur, to_end in radio_gaps(series, end):
        if dur < RADIO_MISS_S:
            continue
        low = _lowest(volts, t - reach, t) if volts else None
        out.append({"t": t, "s": dur, "to_end": to_end, "low_v": low,
                    "dip": low is not None and low < battery.NEAR_MISS_V})
    return out


def _radio_answer(body):
    """One answer from the radio as ``{"status", "nets": {band: {...}}}``, or None when it isn't its status
    page (an older radio answers "HTTP 404"; a page cut at 2000 characters doesn't parse)."""
    import json

    try:
        d = json.loads(body)
    except (TypeError, ValueError):
        return None
    if not isinstance(d, dict):
        return None

    def num(x):
        return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x != RADIO_NO_READING else None

    nets = {}
    for key, band in RADIO_NETS:
        n = d.get(key)
        if isinstance(n, dict):
            linked = bool(n.get("isLinked"))
            nets[band] = {"linked": linked, "quality": str(n.get("connectionQuality") or "").lower(),
                          "signal": num(n.get("signalDbm")) if linked else None,
                          "snr": num(n.get("signalNoiseRatio")) if linked else None,
                          "rx": num(n.get("rxRateMbps")) if linked else None,
                          "tx": num(n.get("txRateMbps")) if linked else None}
    st = d.get("status")
    return {"status": st.strip() if isinstance(st, str) else None, "nets": nets}


def _mid(vals):
    vals = sorted(vals)
    return vals[len(vals) // 2] if vals else None


def radio_report(series):
    """Decision 436: what the radio said of itself through the log, or None when the robot logged none of
    its answers. ``{"answers", "read", "status": [{"t", "text"}], "usual", "nets": {band: {"linked",
    "signal", "snr", "rx", "tx", "poor": [{"t", "word", "signal", "tx"}], "poor_answers", "drops": [{"t",
    "signal", "low_v", "dip"}]}}}``.

    ``status``: each time its status text turned to something other than ACTIVE: judged only when the
    radio said ACTIVE somewhere in this log, or the text is one its software is known to use while not up.
    Per band (6 GHz, 2.4 GHz) while it was linked: the signal, signal over noise and bit rates as the
    radio gave them, each ``{"mid", "low", "high", "first", "last"}`` (``first`` and ``last``: the middle of
    the first and the last third of the answers, so a signal that fell shows); ``poor``: each time the
    radio's own grade of the link turned to caution or warning; ``drops``: each time it had been linked
    and then was not, with the bus voltage's lowest since the answer before (``dip``: under
    battery.NEAR_MISS_V).

    No limit is set here for signal or bit rate: none is documented for this radio in this repo, so the
    numbers are reported with what they came with, and the only grades are the radio's own.

    An answer is logged only when it differs from the one before, so one that stood for several asks
    (RADIO_ASK_S apart) is counted once for each: the counts are of answers, not of log entries."""
    raw = series.get(RADIO_STATUS)
    if not raw:
        return None
    end = max((x[-1][0] for x in series.values() if x), default=0.0)
    answers = []
    for k, (t, b) in enumerate(raw):
        if not b:
            continue
        a = _radio_answer(b)
        until = raw[k + 1][0] if k + 1 < len(raw) else end
        again = max(1, round((until - t) / RADIO_ASK_S)) if k + 1 < len(raw) else int(max(0.0, until - t) / RADIO_ASK_S) + 1
        answers += [(t + i * RADIO_ASK_S, a) for i in range(again)]
    read = [(t, a) for t, a in answers if a]
    volts = _bus_volts(series)
    words = [a["status"] for _, a in read if a["status"]]
    usual = max(set(words), key=words.count) if words else None
    known = any(w.upper() == RADIO_UP for w in words)
    status, last = [], None
    for t, a in read:
        w = a["status"]
        bad = bool(w) and w.upper() != RADIO_UP and (known or w.upper() in RADIO_NOT_UP)
        if bad and w != last:
            status.append({"t": t, "text": w})
        last = w if bad else None
    nets = {}
    for _, band in RADIO_NETS:
        rows = [(t, a["nets"][band]) for t, a in read if band in a["nets"]]
        on = [(t, n) for t, n in rows if n["linked"]]
        if not rows:
            continue

        def spread(key):
            vals = [n[key] for _, n in on if n[key] is not None]
            if not vals:
                return None
            k = max(1, len(vals) // 3)
            return {"mid": _mid(vals), "low": min(vals), "high": max(vals), "first": _mid(vals[:k]), "last": _mid(vals[-k:])}

        poor, drops, was_poor, was = [], [], False, None
        for t, n in rows:
            is_poor = n["linked"] and n["quality"] in RADIO_POOR
            if is_poor and not was_poor:
                poor.append({"t": t, "word": n["quality"], "signal": n["signal"], "tx": n["tx"]})
            was_poor = is_poor
            if was is not None and was[1]["linked"] and not n["linked"]:
                low = _lowest(volts, was[0] - 1.0, t) if volts else None
                drops.append({"t": t, "signal": was[1]["signal"], "low_v": low,
                              "dip": low is not None and low < battery.NEAR_MISS_V})
            was = (t, n)
        nets[band] = {"linked": len(on), "answers": len(rows), "signal": spread("signal"), "snr": spread("snr"),
                      "rx": spread("rx"), "tx": spread("tx"), "poor": poor,
                      "poor_answers": sum(1 for _, n in on if n["quality"] in RADIO_POOR), "drops": drops}
    return {"answers": len(answers), "read": len(read), "status": status, "usual": usual, "nets": nets}


def radio_words(r, grade=True):
    """The radio's own numbers in a sentence or two (:func:`radio_report`), or "" with nothing to say.
    ``grade=False`` leaves out how often the radio graded its link poorly."""
    parts = []
    for band, n in (r or {}).get("nets", {}).items():
        if not n["linked"]:
            continue
        bits = []
        s, q, tx, rx = n["signal"], n["snr"], n["tx"], n["rx"]
        if s:
            bits.append(f"signal about {s['mid']:.0f} dBm (weakest {s['low']:.0f}; about {s['first']:.0f} early in "
                        f"the log and {s['last']:.0f} late)")
        if q:
            bits.append(f"signal over noise about {q['mid']:.0f} dB (lowest {q['low']:.0f})")
        if tx:
            bits.append(f"bit rate out about {tx['mid']:.0f} Mbit/s (lowest {tx['low']:.0f})")
        if rx:
            bits.append(f"in about {rx['mid']:.0f} Mbit/s (lowest {rx['low']:.0f})")
        if grade and n["poor_answers"]:
            bits.append(f"the radio graded the link caution or warning in {n['poor_answers']} of its {n['linked']} "
                        "answers while linked")
        if bits:
            parts.append(f"{band} link: " + "; ".join(bits) + ".")
    return " ".join(parts)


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
    ("estop", "Emergency stops", (ESTOP,), "the Driver Station's E-stop signal"),
]


def enabled_s(ph):
    """Seconds enabled, from :func:`phases`."""
    return sum(b - a for a, b, name in ph if name != "disabled")


def driven_loops(series, ph):
    """Decision 626: how long each robot loop took while the robot was enabled, ms; every loop of a log that
    doesn't say when that was. A robot waits its turn with its code running: counted in, 20 minutes of idle loops
    hid the long ones of a match, and the code's slow first loops counted against every match."""
    loops = [(t, v) for t, v in series.get("/RealOutputs/LoggedRobot/FullCycleMS") or [] if v is not None]
    if not ph:
        return [v for _, v in loops]
    on = [(a, b) for a, b, name in ph if name != "disabled"]
    return [v for t, v in loops if any(a <= t < b for a, b in on)]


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
        gone = _rising(series.get(b + "Present"), lambda v: v is False or v == 0)
        for t, dur in gone:
            drops.append((t, dur, m))
        for t, n in _increments(series.get(b + "Resets")):
            if any(0 <= g - t <= REBOOT_DOUBT_S for g, _ in gone):
                continue        # decision 492: counted as it dropped off the bus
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
    # radio, not the roboRIO (a roboRIO restarting ends the log, below). Decision 436: each gap lined up
    # with the battery's voltage just before it was noticed.
    sim = bool(getattr(series, "simulated", False))
    reach = RADIO_ASK_S + RADIO_TIMEOUT_S + 1.0
    for g in radio_power(series, end):
        t, dur, to_end = g["t"], g["s"], g["to_end"]
        where = {"radio": True, "low_v": g["low_v"], "dip": g["dip"]}
        volts = ("" if g["low_v"] is None else
                 f" The battery fell to {g['low_v']:.1f} V in the {reach:.0f} s or so before the roboRIO noticed (it asks "
                 f"the radio every {RADIO_ASK_S:g} s): a dip that deep just before points at the radio's power feed."
                 if g["dip"] else
                 f" The battery held {g['low_v']:.1f} V or more in the {reach:.0f} s or so before the roboRIO noticed: "
                 "steady voltage points away from the battery, at the radio's own power plug or the Ethernet cable.")
        if to_end:
            if dur < RADIO_MISS_S:
                continue
            ev(t, "error", f"The radio stopped answering the roboRIO {dur:.0f} s before this log ended, and never "
               "answered again: the radio lost power, or the whole robot did." + volts, "robot_network", where,
               kind="radio_lost", value=dur)
        elif dur >= RADIO_REBOOT_S:
            ev(t, "error", f"The radio stopped answering the roboRIO for {dur:.0f} s while the robot code kept running: "
               "about as long as a radio takes to restart, so the radio lost power or rebooted, not the roboRIO." + volts,
               "robot_network", where, kind="radio_lost", value=dur)
        elif dur >= RADIO_MISS_S:
            ev(t, "warn", f"The radio didn't answer the roboRIO for {dur:.0f} s while the robot code kept running: "
               "too short for a radio restart, so the Ethernet cable between the radio and the roboRIO, or the "
               "radio's power flickering." + volts, "robot_network", where, kind="radio_lost", value=dur)

    # Decision 436: what the radio said of itself: its status when it wasn't up, its Wi-Fi link dropping,
    # and its own grade of the link.
    said = radio_report(series)
    for x in (said or {}).get("status", []):
        ev(x["t"], "warn", f"The radio said its status was {x['text']}, not {RADIO_UP}: it was not up and passing "
           "traffic then.", "robot_network", {"radio": True}, kind="radio_status", value=x["text"])
    for band, net in (said or {}).get("nets", {}).items():
        for x in net["drops"]:
            sig = f" Its signal read {x['signal']:.0f} dBm in the answer before." if x["signal"] is not None else ""
            volts = ("" if x["low_v"] is None else
                     f" The battery fell to {x['low_v']:.1f} V just before: that points at the radio's power feed."
                     if x["dip"] else
                     f" The battery held {x['low_v']:.1f} V or more, so not the radio's power: the Wi-Fi itself (range, "
                     "something in the way, the other end).")
            ev(x["t"], "warn", f"The radio's {band} Wi-Fi link dropped: it had been linked, and in this answer it was "
               f"not.{sig}{volts}", "robot_network", {"radio": True, "band": band, "dip": x["dip"]},
               kind="radio_link", value=x["signal"])
        for x in net["poor"]:
            nums = "; ".join(([f"bit rate out {x['tx']:.0f} Mbit/s"] if x["tx"] is not None else [])
                             + ([f"signal {x['signal']:.0f} dBm"] if x["signal"] is not None else []))
            ev(x["t"], "info", f"The radio graded its {band} link \"{x['word']}\" (its own grade, from its bit rate)"
               + (f": {nums}." if nums else "."), "robot_network", {"radio": True, "band": band},
               kind="radio_quality", value=x["word"])

    # Decision 434: the roboRIO's own rails, its comms-disable count, and its input against the PDH's.
    rails = rail_faults(series)
    for g in rails:
        seen = "; ".join(([f"the rail read {g['volts']:.1f} V at its lowest"] if g["volts"] is not None else [])
                         + ([f"{g['amps']:.1f} A at its highest"] if g["amps"] is not None else [])
                         + (["the roboRIO switched the rail off"] if g["off"] else []))
        count = "a fault" if g["n"] == 1 else f"{g['n']} faults"
        ev(g["t"], "warn", f"The roboRIO's {g['rail']} rail counted {count} ({RAIL_FEEDS[g['rail']]})"
           + (f": {seen}" if seen else "") + f". Look for {RAIL_LOOK[g['rail']]}."
           + (" The roboRIO was browned out at the same time, and a brownout switches the rails off as well: fix "
              "the brownout first, then see whether the rail still faults." if g["brownout"] else ""),
           "servo_motor" if g["rail"] == "6 V" else "power_path", {"rail": g["rail"]}, kind="rail_fault", value=g["n"])
    comms = comms_disables(series, end, said)
    for c in comms:
        why = ("The radio was not answering the roboRIO around then: see the radio's own event." if c["radio"] else
               "The radio said its Wi-Fi link dropped around then: the wireless link, not the robot's wiring." if c["wifi"] else
               "The radio kept answering the roboRIO's checks around then, so it did not restart; a break shorter "
               f"than the {RADIO_ASK_S:g} s between checks could still be the Ethernet cable, else the Wi-Fi or the "
               "Driver Station laptop." if series.get(RADIO) else
               "The Driver Station's log for the same moment says which link went.")
        times = "" if c["n"] == 1 else f" {c['n']} times"
        state = " while enabled" if c["enabled"] else " (the robot was disabled)"
        ev(c["t"], "error" if c["enabled"] else "info",
           f"The roboRIO turned its outputs off{times} because it stopped hearing the Driver Station{state}. {why}",
           "robot_network", {"comms": True, "radio": c["radio"], "wifi": c["wifi"]}, kind="comms_disable", value=c["n"])
        if c["enabled"]:
            events[-1]["when"] = _when(c["t"] - COMMS_BEFORE_S, ph)     # as it began: the robot is disabled by now
    # Decision 479: an emergency stop. A person's act, not a fault: a warning to ask about.
    on = series.get("/DriverStation/Enabled") or []
    for t, _dur in _rising(series.get(ESTOP)):
        was = bool(_value_at(on, t - COMMS_BEFORE_S))
        ev(t, "warn", "E-stopped" + (" while enabled" if was else "") + ": every motor switched off, and stays off "
           "until the robot code restarts (Driver Station, Diagnostics tab, Restart Robot Code, about 20 s; if it "
           "stays, Reboot roboRIO). On the "
           "Driver Station laptop the space bar does it, from any keyboard and any window; on a field, the team "
           "station's E-Stop button. Ask who pressed it, and why.", "robot_mode", {"estop": True}, kind="estop")
        if was:
            events[-1]["when"] = _when(t - COMMS_BEFORE_S, ph)     # as it began: the robot is disabled by now
    feed = rio_feed(series)
    for d in (feed or {}).get("dips", []):
        ev(d["t"], "warn", f"The roboRIO's own input fell to {d['rio_v']:.1f} V for {max(d['s'], 0.02):.2f} s while the PDH "
           f"read {d['pdh_v']:.1f} V: the roboRIO's feed (its PDH port and fuse, its wires, its power plug), not the "
           "battery.", "power_path", {"rio_feed": True}, kind="rio_feed", value=d["rio_v"])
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

    cycles = driven_loops(series, ph)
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
        findings.append({"level": "warn", "title": f"{len(over)} robot loops ran long while enabled (worst {max(over):.0f} ms)",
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
    findings.extend(electrical_findings(rails, comms, feed, said, [e for e in events if e.get("kind") == "radio_lost"]))
    findings.extend(log_notes(series))
    return {"info": info, "duration_s": end, "phases": ph, "battery_min": min(batt) if batt else None,
            "loop_overruns": len(over), "enabled_s": on, "looked": look,
            "cant_see": [f"{words}: this log doesn't have {look[kind]}." for kind, words, _, _ in NEEDS if look[kind]],
            "events": events, "findings": findings, "summary": summary,
            "battery": bat["battery"], "driving": driving(series),
            "faults": faults(series, ph), "faults_logged": any(k.startswith(FAULTS) for k in series),
            "radio_logged": bool(series.get(RADIO)), "radio_answered": any(v for _, v in series.get(RADIO) or []),
            "radio": said, "rio_feed": feed,
            "simulated": bool(getattr(series, "simulated", False)),
            "replayed": bool(getattr(series, "replayed", False))}


def electrical_findings(rails, comms, feed, radio, lost):
    """Decisions 434 and 436, one log's findings in the summary's shape: each rail that faulted, the
    comms-disables, the roboRIO's input sitting under the PDH's, and what the radio said of itself.
    ``lost``: the summary's radio_lost events, for how many came just after a deep dip."""
    out = []
    for _, name in RAILS:
        mine = [g for g in rails if g["rail"] == name]
        if mine:
            n = sum(g["n"] for g in mine)
            out.append({"level": "warn", "title": f"The roboRIO's {name} rail faulted {wiring._times(n)}",
                        "why": f"The roboRIO feeds {RAIL_FEEDS[name]} and counts a fault when the rail is shorted or "
                               f"overloaded. Look for {RAIL_LOOK[name]}.", "learn": "power_path"})
    on = [c for c in comms if c["enabled"]]
    if on:
        n = sum(c["n"] for c in on)
        radio_n, wifi_n = sum(1 for c in on if c["radio"]), sum(1 for c in on if c["wifi"] and not c["radio"])
        out.append({"level": "error", "title": f"The roboRIO stopped hearing the Driver Station {wiring._times(n)} while enabled",
                    "why": "It turned its outputs off each time (its comms-disable count went up): the robot stops "
                           "until the link is back. "
                           + (f"{radio_n} came with the radio not answering the roboRIO (the radio or its power). " if radio_n else "")
                           + (f"{wifi_n} came with the radio saying its Wi-Fi link dropped. " if wifi_n else "")
                           + "The Driver Station's log for the same moments shows the link from the other side.",
                    "learn": "robot_network"})
    if feed and feed["under_v"] >= RIO_UNDER_V:
        out.append({"level": "warn", "title": f"The roboRIO reads about {feed['under_v']:.1f} V under the PDH all through the log",
                    "why": "Its own input sits well under what the PDH measures, so about that much is lost in the "
                           "roboRIO's feed (its PDH port and fuse, its wires, its power plug), or the two meters "
                           "disagree: compare them with a multimeter at the roboRIO's power plug and the PDH's input. "
                           "A roboRIO that sees less than the battery browns out early.", "learn": "power_path"})
    if feed and feed["dips"]:
        low = min(d["rio_v"] for d in feed["dips"])
        out.append({"level": "warn", "title": f"The roboRIO's own power dipped {wiring._times(len(feed['dips']))} while the PDH held",
                    "why": f"Its input fell {RIO_DIP_V:g} V or more under the PDH's reading (down to {low:.1f} V): a "
                           "connection in the roboRIO's own feed that opens for an instant. Wiggle test its power plug "
                           "and its wires to the PDH; check its fuse is seated.", "learn": "wiggle_test"})
    dips = [e for e in lost if (e.get("where") or {}).get("dip")]
    if dips:
        out.append({"level": "warn", "title": f"The radio went quiet just after a deep battery dip {wiring._times(len(dips))}",
                    "why": (f"{len(dips)} of the {len(lost)} times the radio stopped answering, the battery had just fallen "
                            if len(dips) < len(lost) else
                            "When the radio stopped answering, the battery had just fallen " if len(lost) == 1 else
                            "Each time the radio stopped answering, the battery had just fallen ")
                           + f"under {battery.NEAR_MISS_V:g} V. That points at the radio's power feed: it did not ride "
                           "through the dip. Check what powers the radio and its leads, and fix the dips themselves.",
                    "learn": "robot_network"})
    if radio:
        words = radio_words(radio)
        drops = sum(len(n["drops"]) for n in radio["nets"].values())
        if radio["status"]:
            texts = sorted({x["text"] for x in radio["status"]})
            out.append({"level": "warn", "title": f"The radio said it was not up {wiring._times(len(radio['status']))}: {', '.join(texts)}",
                        "why": f"Its status is {RADIO_UP} when it is passing traffic. Anything else in a match means it "
                               "restarted or was being set up: its power first, then whether something reprogrammed it.",
                        "learn": "robot_network"})
        if drops or words:
            out.append({"level": "warn" if drops else "info",
                        "title": f"The radio's Wi-Fi link dropped {wiring._times(drops)}" if drops else "The radio's own numbers for its Wi-Fi link",
                        "why": (words + " " if words else "") + "These are the radio's numbers as it gave them, one answer "
                               f"every {RADIO_ASK_S:g} s. No limit for them is documented for this radio here, so they are "
                               "reported, not judged: compare a bad match with a good one.", "learn": "robot_network"})
        elif radio["answers"] and not radio["read"]:
            out.append({"level": "info", "title": "The radio answers, but not with its status page",
                        "why": "So there is nothing to read its Wi-Fi link from: only whether it answered.",
                        "learn": "robot_network"})
    return out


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
    if getattr(series, "unread", 0):
        end = max((v[-1][0] for v in series.values() if v), default=0)
        out.append({"level": "warn", "title": f"The log is damaged after {end:.0f} s, and can't be read past that",
                    "why": f"{series.unread:.0%} of the file comes after the damage. The robot didn't stop there: only the record of it "
                           "did. Copy the log off the robot again if it is still there; a USB stick pulled while it was being "
                           "written does this, so change one that does it twice."})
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

