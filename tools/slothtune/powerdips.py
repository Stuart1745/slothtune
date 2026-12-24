"""Decision 339: brownouts and NEAR misses in a match log, each with what caused it.

Stuart 12-18: "help detect brownouts and prevent brown outs." A brownout is the bus voltage sagging
under the roboRIO's line (battery.BROWNOUT_V, 6.75 V): it cuts the motors to keep itself running. A
near miss is the same sag that stopped short of it: the bus (the PDH's voltage, else the roboRIO's)
under battery.NEAR_MISS_V without browning out. The SPARKs warn of a low input voltage too (their
brownout warning, which the robot library's MotorGuard counts per motor): many at once is the bus
sagging; one by itself is that controller's own power wiring.

For each brownout and near miss: when, how low, how long, and why, from what the log shows in that
moment - which motors pulled the current and what they were doing (the drive accelerating, the drive
stalled while pushing, a mechanism stalled, a hit), the total current, and which battery was in (the
one the drive team picked: BatteryPicker, logged as SlothTune/Battery).
"""

from __future__ import annotations

import math

from . import battery as B
from . import buildquality as BQ
from . import logsummary as L

PDH_V, RIO_V = "/PowerDistribution/Voltage", "/SystemStats/BatteryVoltage"
TOTAL_A, CHANNEL_A = "/PowerDistribution/TotalCurrent", "/PowerDistribution/ChannelCurrent"
BATTERY = "/RealOutputs/SlothTune/Battery"
MERGE_S = 0.3        # dips closer than this are one
BEFORE_S = 0.25      # the moment looked at: from this long before the dip to its end
PULL_A = 20.0        # a motor pulling at least this much is named
STALL_RPM = 400.0    # drive motors under this, pulling hard: barely turning, so pushing or stalled
ACCEL_RPM = 500.0    # drive motors this much faster than half a second before: accelerating
MECH_STALL_RPM = 60.0  # postmatch.JAM_RPM: a mechanism powered but not turning
SPARK_TOGETHER = 0.5   # a share of the SPARKs warning within a moment: the bus, not one controller's wiring


def _bus(series):
    """``(name, [(t, volts)])``: the PDH's voltage, else the roboRIO's; samples of 0 (not read) left out."""
    for key, name in ((PDH_V, "the PDH"), (RIO_V, "the roboRIO")):
        pts = [(t, v) for t, v in series.get(key) or [] if isinstance(v, (int, float)) and v > 1]
        if pts:
            return name, pts
    return None, []


def _under(pts, line):
    """``[(start, end, lowest)]``: each stretch the voltage sat under ``line`` (a logged value holds
    until the next), stretches closer than MERGE_S joined."""
    out, start, low = [], None, None
    for t, v in pts:
        if v < line:
            if start is None:
                start, low = t, v
            low = min(low, v)
        elif start is not None:
            out.append([start, t, low])
            start = None
    if start is not None:
        out.append([start, pts[-1][0] + 0.02, low])
    merged = []
    for d in out:
        if merged and d[0] - merged[-1][1] <= MERGE_S:
            merged[-1][1], merged[-1][2] = d[1], min(merged[-1][2], d[2])
        else:
            merged.append(d)
    return [tuple(d) for d in merged]


def _peak(seq, a, b):
    """The highest value from ``a`` to ``b``, counting the one held from before ``a`` (AdvantageKit logs a
    value only when it changes)."""
    vals = [v for t, v in seq or [] if a <= t <= b] + [L._value_at(seq, a)]
    vals = [v for v in vals if isinstance(v, (int, float)) and math.isfinite(v)]
    return max(vals) if vals else None


def _mean_abs_rpm(series, motors, t):
    vals = []
    for m in motors:
        r = L._value_at(series.get(f"/RealOutputs/Motors/{m}/Rpm"), t)
        if isinstance(r, (int, float)) and math.isfinite(r):
            vals.append(abs(r))
    return sum(vals) / len(vals) if vals else None


def cause(series, start, end, hits=None):
    """What the log shows from just before a dip to its end: ``{"total_a", "motors": [{"name", "amps",
    "role"}], "kinds": [...], "text"}``. ``kinds``: "hit", "drive_stall", "drive_accel", "drive_hard",
    "mech_stall", "mech", for the fixes."""
    a, b = start - BEFORE_S, end + 0.05
    total = _peak(series.get(TOTAL_A), a, b)
    rows = []
    for m in L.motors_in(series):
        amps = _peak(series.get(f"/RealOutputs/Motors/{m}/Amps"), a, b)
        if amps is not None and amps >= PULL_A:
            rows.append({"name": m, "amps": round(amps), "role": BQ.role(m) or "mechanism"})
    rows.sort(key=lambda r: -r["amps"])
    kinds, words = [], []
    near = [h for h in (hits if hits is not None else BQ.hits(series)) if start - 0.5 <= h <= end + 0.3]
    if near:
        kinds.append("hit")
        words.append("a hit: the robot was stopped hard and the drive pushed back")
    drives = [r for r in rows if r["role"] == "drive"]
    if drives:
        names = [r["name"] for r in drives]
        now, before = _mean_abs_rpm(series, names, (start + end) / 2), _mean_abs_rpm(series, names, start - 0.5)
        amps = sum(r["amps"] for r in drives)
        many = f"{len(drives)} drive motor{'s' if len(drives) != 1 else ''} pulling {amps} A"
        if now is not None and now < STALL_RPM:
            kinds.append("drive_stall")
            words.append(f"the drive stalled, pushing: {many} with the wheels barely turning")
        elif now is not None and before is not None and now - before >= ACCEL_RPM:
            kinds.append("drive_accel")
            words.append(f"the drive accelerating hard: {many}")
        else:
            kinds.append("drive_hard")
            words.append(f"the drive working hard: {many}")
    for r in rows:
        if r["role"] != "mechanism":
            continue
        rpm = L._value_at(series.get(f"/RealOutputs/Motors/{r['name']}/Rpm"), (start + end) / 2)
        if isinstance(rpm, (int, float)) and abs(rpm) < MECH_STALL_RPM:
            kinds.append("mech_stall")
            words.append(f"{r['name']} stalled: {r['amps']} A but not turning")
        else:
            kinds.append("mech")
            words.append(f"{r['name']} pulling {r['amps']} A")
    text = "; ".join(words[:3]) if words else "no motor logged pulling hard (the log may not carry motor currents)"
    if total is not None:
        text += f". {total:.0f} A in all"
    return {"total_a": round(total) if total is not None else None, "motors": rows[:6], "kinds": kinds, "text": text}


WIRE_V = 1.0           # a motor's supply falling this much further than the others': its own wiring


def supply(series, start, end):
    """Decision 393: each motor's own supply against the battery's in a dip. ``{"kind": "one_wire" |
    "together", "motors", "text"}``, or None without three motors' own readings: a bad wire is one motor
    falling further than the rest; a weak battery is all of them falling together."""
    a, b = start - 0.05, end + 0.05
    lows = {}
    for m in L.motors_in(series):
        seq = series.get(f"/RealOutputs/Motors/{m}/BusVolts") or []
        vals = [v for t, v in seq if a <= t <= b and isinstance(v, (int, float)) and v > 1]
        if vals:
            lows[m] = min(vals)
    if len(lows) < 3:
        return None
    mid = sorted(lows.values())[len(lows) // 2]
    odd = sorted((m for m, v in lows.items() if mid - v >= WIRE_V), key=lows.get)
    if odd:
        return {"kind": "one_wire", "motors": odd, "text": f"{_names(odd)} fell to {lows[odd[0]]:.1f} V while the other motors "
                f"held {mid:.1f} V: look at that motor's own wiring as well"}
    return {"kind": "together", "motors": [], "text": f"all {len(lows)} motors' supplies fell together (to about {mid:.1f} V): the "
            "battery, its leads or the load, not one motor's wire"}


def _battery_at(series, t):
    ids = [(ts, v) for ts, v in series.get(BATTERY) or [] if v]
    v = L._value_at(ids, t)
    return v or (ids[-1][1] if ids else None)


def read(series, events, ph=None):
    """Every brownout and near miss in one log: ``[{"t", "when", "kind": "brownout" | "near_miss",
    "low_v", "dur_s", "source", "battery", "cause", "sparks", "text"}]``, oldest first; and the SPARK
    low-voltage warnings that came with none, ``lone``: ``[(t, [motors])]``.

    ``events`` are :func:`logsummary.summarize`'s (its brownouts and each SPARK's warnings)."""
    ph = L.phases(series) if ph is None else ph
    src, pts = _bus(series)
    hits = BQ.hits(series)
    spark = sorted((e["t"], (e.get("where") or {}).get("devices", [None])[0]) for e in events if e.get("kind") == "low_supply")
    out = []
    browns = [e for e in events if e.get("kind") == "brownout"]
    for e in browns:
        dur = None
        for t, d in L._rising(series.get("/SystemStats/BrownedOut")):
            if abs(t - e["t"]) < 1e-6:
                dur = d
        dur = dur or 0.0
        low = e.get("value") if isinstance(e.get("value"), (int, float)) and math.isfinite(e["value"]) else None
        out.append({"t": e["t"], "end": e["t"] + dur, "kind": "brownout", "low_v": low, "dur_s": round(dur, 2),
                    "source": "the roboRIO"})
    for start, end, low in _under(pts, B.NEAR_MISS_V):
        if any(x["kind"] == "brownout" and start - 0.5 <= x["end"] and x["t"] <= end + 0.5 for x in out):
            continue   # the sag of a brownout already counted
        if low <= B.BROWNOUT_V and not browns and not series.get("/SystemStats/BrownedOut"):
            kind = "brownout"   # a log without the roboRIO's own brownout flag: judged by the voltage
        else:
            kind = "near_miss"
        out.append({"t": start, "end": end, "kind": kind, "low_v": low, "dur_s": round(end - start, 2), "source": src})
    motors = L.motors_in(series)
    used = set()
    for x in out:
        mine = [i for i, (t, _) in enumerate(spark) if x["t"] - 0.3 <= t <= x["end"] + 0.3]
        used.update(mine)
        x["sparks"] = sorted({spark[i][1] for i in mine if spark[i][1]})
    # SPARK warnings with no bus dip logged: together (the bus sagged between the PDH's samples) or alone.
    lone, rest = [], [(t, m) for i, (t, m) in enumerate(spark) if i not in used]
    while rest:
        t0 = rest[0][0]
        group = [r for r in rest if r[0] - t0 <= 0.3]
        rest = rest[len(group):]
        names = sorted({m for _, m in group if m})
        if motors and len(names) >= max(2, SPARK_TOGETHER * len(motors)):
            out.append({"t": t0, "end": group[-1][0], "kind": "near_miss", "low_v": None, "dur_s": None,
                        "source": "the SPARKs", "sparks": names})
        else:
            lone.append((t0, names))
    for x in out:
        x["when"] = L._when(x["t"], ph)
        x["battery"] = _battery_at(series, x["t"])
        x["cause"] = cause(series, x["t"], x["end"], hits)
        x["supply"] = supply(series, x["t"], x["end"])
        x["text"] = words(x)
    out.sort(key=lambda x: x["t"])
    return out, lone


def _names(names, most=4):
    return ", ".join(names[:most]) + (f", and {len(names) - most} more" if len(names) > most else "")


def words(x):
    """One dip in a sentence: how low, how long, why, and which battery."""
    if x["kind"] == "brownout":
        head = f"Brownout: {x['source']} read {x['low_v']:.1f} V" if x.get("low_v") is not None else "Brownout"
        head += f" for {x['dur_s']:.2f} s" if x.get("dur_s") else ""
    elif x.get("low_v") is None:
        head = f"Near miss: {len(x['sparks'])} SPARKs warned of low voltage at once ({_names(x['sparks'])})"
    else:
        head = (f"Near miss: {x['source']} read {x['low_v']:.1f} V (under {B.NEAR_MISS_V:.1f} V) for "
                f"{max(x['dur_s'], 0.02):.2f} s")
    tail = f" Why: {x['cause']['text']}."
    if x.get("sparks") and x.get("low_v") is not None:
        tail += f" SPARKs that warned of low voltage: {_names(x['sparks'])}."
    if x.get("supply"):
        tail += f" {x['supply']['text'][0].upper()}{x['supply']['text'][1:]}."
    if x.get("battery"):
        tail += f" Battery {x['battery']}."
    return head + "." + tail
