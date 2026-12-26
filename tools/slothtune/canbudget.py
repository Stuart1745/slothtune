"""Decision 433, the bus-load budget: how full the CAN bus should be from what each SPARK is set to
send, against how full the roboRIO measured it.

The robot library logs how often each SPARK sends each of its ten status frames
(``SlothTune/Can/Frames``, CanFrames.java: ``name|canId|periods``, ten periods in milliseconds, ``d``
after one that wasn't read from the SPARK, ``?`` after one REVLib sends only if the code reads its
signals). A frame on the FRC CAN bus is 131 bits with its eight data bytes, up to 160 with the most
stuff bits it can carry, and the bus carries a million bits a second. So frames a second times bits a
frame is the share of the bus the SPARKs' status frames take: a low figure (the frames certainly sent,
shortest frames) and a high one (every frame, longest frames).

The roboRIO adds its own: a heartbeat, and a command to each motor the code drives, at most one a robot
loop each. That is said as an upper figure, not counted as fact. Other devices (the PDH, a gyro, a
sensor) aren't counted at all: nothing in the log says what they send.

One log is read (:func:`read`), and the newest log's budget is judged against what the logs measured
(:func:`judge`), in build quality's shape.

Limits. The periods are read once when the robot code starts, so a period the team's own code changes
later isn't seen. The roboRIO's measured figure is its own, over its own window. None of this has run
on a real robot yet.
"""

from __future__ import annotations

from . import timeweight
from . import wiring as W

KEY = "/RealOutputs/SlothTune/Can/Frames"
UTIL = "/SystemStats/CANBus/Utilization"
BITS_MIN = 131.0          # an extended frame with 8 data bytes and no stuff bits
BITS_MAX = 160.0          # the same with the most stuff bits it can carry
BIT_RATE = 1_000_000.0    # the FRC CAN bus
LOOP_HZ = 50.0            # the robot loop: at most one command a loop to each motor
HIGH_PCT = 70.0           # above this there is little room for a burst: frames queue and arrive late
FULL_PCT = 90.0
OVER_PCT = 15.0           # measured this many points above everything counted: something else is talking


def parse(lines):
    """``SlothTune/Can/Frames`` as rows: ``[{"name", "can_id", "frames": [{"ms", "read", "sure"}]}]``
    (``read``: its period came from the SPARK or the library; ``sure``: it is certainly sent)."""
    out = []
    for line in lines or ():
        p = str(line).split("|")
        if len(p) < 3 or not p[0]:
            continue
        frames = []
        for f in p[2].split(","):
            digits = "".join(c for c in f if c.isdigit())
            if digits:
                frames.append({"ms": int(digits), "read": "d" not in f, "sure": "?" not in f})
        try:
            can_id = int(p[1])
        except ValueError:
            can_id = None
        out.append({"name": p[0], "can_id": can_id, "frames": frames})
    return out


def _fps(row, sure_only):
    return sum(1000.0 / f["ms"] for f in row["frames"] if f["ms"] > 0 and (f["sure"] or not sure_only))


def _pct(fps, bits):
    return fps * bits / BIT_RATE * 100.0


def _percentile(vals, q):
    vals = sorted(vals)
    return vals[min(len(vals) - 1, int(q * len(vals)))] if vals else None


def read(series, ph=None):
    """One log's budget and what the roboRIO measured: ``{"sparks", "low_pct", "high_pct", "rio_pct",
    "unread", "busiest": [[name, frames a second]], "measured": {"median", "p95", "max"} or None}``
    (percent; measured while enabled when the log has enabled time). None from a log with neither."""
    from . import logsummary as L

    lines = next((v for _, v in series.get(KEY) or [] if v), None)
    rows = parse(lines)
    ph = L.phases(series) if ph is None else ph
    on = [(a, b) for a, b, name in ph if name != "disabled"]
    util = [(t, v) for t, v in series.get(UTIL) or [] if isinstance(v, (int, float)) and v == v]
    vals = [v * 100.0 for t, v in util if any(a <= t < b for a, b in on)] or [v * 100.0 for _, v in util]
    # Decision 447: by time, not by sample count. The log has a value only when it changed, so a busy
    # second has many samples and a steady ten seconds one.
    pct = [(t, v * 100.0) for t, v in util]
    pairs = (timeweight.held(pct, on) if on else []) or timeweight.held(pct) or [(v, 1.0) for v in vals]
    measured = ({"median": round(timeweight.percentile(pairs, 0.5), 1), "p95": round(timeweight.percentile(pairs, 0.95), 1),
                 "max": round(max(vals), 1), "enabled": bool(on)} if vals else None)
    if not rows and not measured:
        return None
    if not rows:
        return {"sparks": 0, "measured": measured}
    sure, every = sum(_fps(r, True) for r in rows), sum(_fps(r, False) for r in rows)
    busiest = sorted(((r["name"], round(_fps(r, False))) for r in rows), key=lambda x: -x[1])[:3]
    return {"sparks": len(rows), "low_pct": round(_pct(sure, BITS_MIN), 1), "high_pct": round(_pct(every, BITS_MAX), 1),
            # The roboRIO's own, at most: a heartbeat and one command a loop to each SPARK.
            "rio_pct": round(_pct((len(rows) + 1) * LOOP_HZ, BITS_MAX), 1),
            "unread": sum(1 for r in rows for f in r["frames"] if not f["read"]),
            "busiest": [list(x) for x in busiest], "measured": measured}


def words(b):
    """One sentence for the build quality view's 'What it read', or '' with nothing to say."""
    if not b:
        return ""
    m = b.get("measured")
    said = (f"the roboRIO measured {m['median']:.0f}% typically and {m['p95']:.0f}% at its busiest"
            + (" while enabled" if m.get("enabled") else "")) if m else "the log has no measured figure"
    if not b.get("sparks"):
        return f"CAN bus load: {said}. This robot's code doesn't log its SPARKs' frame rates, so there is no budget to compare."
    return (f"CAN bus load: {b['sparks']} SPARKs' status frames should fill {b['low_pct']:.0f} to {b['high_pct']:.0f}% of the bus, "
            f"and the roboRIO's own commands up to {b['rio_pct']:.0f}% more; {said}.")


def judge(logs):
    """Findings from the newest log's budget and what the logs measured (``g["budget"]`` from
    :func:`read`), as keyword arguments for build quality's ``_finding``."""
    reads = [g["budget"] for g in logs if g.get("budget")]
    if not reads:
        return []
    F = []
    b = next((x for x in reversed(reads) if x.get("sparks")), None)
    got = [x["measured"] for x in reads if x.get("measured")]
    median = _percentile([m["median"] for m in got], 0.5) if got else None
    p95 = max((m["p95"] for m in got), default=None)

    def add(fid, level, title, seen, cause, check, learn=("can_load",)):
        F.append({"fid": fid, "level": level, "title": title, "seen": seen, "cause": cause, "check": check,
                  "where": "CAN bus: every device on it", "learn": list(learn), "problems": ["cuts_out"], "logs": len(got) or 1})

    if b and b["low_pct"] >= HIGH_PCT:
        busiest = W._and([f"{n} ({fps:.0f} frames a second)" for n, fps in b["busiest"]])
        add("can_budget", "bad" if b["low_pct"] >= FULL_PCT else "warn",
            f"The SPARKs' status frames alone should fill {b['low_pct']:.0f}% of the CAN bus",
            f"From the periods the {b['sparks']} SPARKs are set to: at least {b['low_pct']:.0f}% of the bus, and up to "
            f"{b['high_pct']:.0f}% if every frame is sent. The busiest: {busiest}."
            + (f" The roboRIO measured {median:.0f}% typically." if median is not None else ""),
            f"Every status frame is sent whether or not anything reads it. Above about {HIGH_PCT:.0f}% there is no room for "
            "a burst: frames queue, arrive late, and controllers start to look as if they drop out.",
            "Make the periods longer for the frames nothing needs fast, in each SPARK's config in the code; keep the "
            "applied-output frame fast only on motors that are followed or being tuned.")
    if b and median is not None:
        explained = b["high_pct"] + b["rio_pct"]
        if median - explained >= OVER_PCT:
            add("can_budget_over", "warn",
                f"The CAN bus is busier than the SPARKs and the roboRIO explain: {median:.0f}% measured, {explained:.0f}% at most explained",
                f"The roboRIO measured {median:.0f}% typically. The SPARKs' status frames account for at most {b['high_pct']:.0f}%, "
                f"and the roboRIO's own commands for at most {b['rio_pct']:.0f}% more.",
                "Something else is talking: another device on the bus (the PDH, a gyro, sensors), a controller the code "
                "doesn't have, or frames being sent again because of errors (each error costs a resend).",
                "The Wiring tab's CAN counters for errors; REV Hardware Client lists every device on the bus.",
                ("can_load", "can_bus"))
    if p95 is not None and p95 >= FULL_PCT:
        add("can_load", "bad", f"The CAN bus was nearly full: {p95:.0f}% at its busiest",
            f"The roboRIO measured the bus {p95:.0f}% full at its busiest" + (f" and {median:.0f}% typically" if median is not None else "")
            + f", across {len(got)} log{'' if len(got) == 1 else 's'}.",
            "A bus this full delays frames: commands arrive late, and a controller whose frames are crowded out looks "
            "as if it dropped off.",
            "Make the status frame periods longer in the code (the budget above says which SPARKs send the most), or move "
            "devices to a second CAN bus.")
    elif median is not None and median >= HIGH_PCT:
        add("can_load", "warn", f"The CAN bus ran {median:.0f}% full",
            f"The roboRIO measured the bus {median:.0f}% full typically and {p95:.0f}% at its busiest, across {len(got)} "
            f"log{'' if len(got) == 1 else 's'}.",
            f"Above about {HIGH_PCT:.0f}% there is little room for a burst: frames queue and arrive late.",
            "Make the status frame periods longer in the code, starting with the SPARKs that send the most.")
    return F
