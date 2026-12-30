"""Build quality: what the robot's own records say about how it is built (decision 284).

Stuart 12-08, after Peashooter's season ("no loctite, no strain relief, shoddy wiring, no cable
management"): the tool should help students find quality problems that are already showing in the
robot. A loose bolt, a bad crimp or a cable that flexes every time the robot is hit rarely fails
outright at first: it leaves marks in what the robot records, match after match. This module reads
them, from two sources, and says what each points at on the robot.

From match logs (AdvantageKit ``.wpilog``, one or many):

* **A motor's power wiring** (a bad crimp, a loose WAGO or Anderson Powerpole, a loose PDH screw):
  the volts lost between the PDH and the controller per amp (``wiring.feed_resistance``), against
  the same motors on the other modules. A good 12 AWG feed loses about 15 to 25 milliohms.
* **A connection that flickers**: the controller's own supply dipping well below what its wiring
  explains, for an instant, while the PDH holds steady.
* **Dropouts and reboots that follow hits**: a device leaving the CAN bus, or rebooting (its power
  cut for an instant), within a second of a jolt, or in several logs: a plug without strain relief.
* **CAN errors that come with motion**: errors counted far more while the robot moves than while it
  sits still: a CAN wire or plug that moves (cable management).
* **Rubbing or binding**: one motor drawing more current than the same motors on the other modules
  at the same speed, or running hotter: a bolt backing out and rubbing, a bent plate, a dry bearing.
* **The main power path**: the battery-to-PDH resistance high with every battery, not just one:
  the battery lugs, the main breaker or the Anderson SB50 rather than the batteries.
* **CAN frames that go missing** (decision 427, :mod:`framegaps`): from REV's own log beside the match
  log, which SPARKs went quiet together for an instant too short to count as a dropout, and so which
  CAN cable to look at; lined up with the hits.
* **The main power path flickering** (decision 435): the whole robot's voltage falling for an instant,
  further than the battery explains, seen by the PDH, the roboRIO and every controller together.
* **The roboRIO's own rails and feed** (decision 434): a 3.3 V, 5 V or 6 V rail counting a fault, the
  roboRIO turning its outputs off because it stopped hearing the Driver Station, and its own input
  sitting or dipping under the PDH's reading.
* **The radio** (decision 436): each time it went quiet lined up with the battery's voltage just before,
  its own status when it wasn't up, and its Wi-Fi link dropping or graded poorly by the radio itself.

From saved test runs (no log needed):

* **Backlash growing**: the steering's slack (decision 197, from every steering run), each drive
  gearbox's (decision 198) and each mechanism's that has its own sensor after the gears (a
  through-bore on an arm, from its system_id runs). Slack that grows from one session to the next is
  something working loose (a bolt, a set screw without Loctite, a pulley on its shaft) or wearing.

Every finding says what was seen, what it usually means, what to check and where, and how sure it
is: one log is a hint; the same mark in several is a pattern. What the records can't show is said
too, so a clean report is never read as a clean robot.
"""

from __future__ import annotations

import bisect
import math
import os
import re

from . import analysis as A
from . import battery as B
from . import bootaudit as BA
from . import canbudget as CB
from . import canheard as CH
from . import framegaps as FG
from . import logsummary as L
from . import wiring as W
from . import wpilog

# A motor's feed: over the wiring check's own limit (decision 395: one limit, wiring.py's), or well above
# the same motors on the other modules, is a bad joint.
FEED_WARN_OHM = W.FEED_R_WARN
FEED_BAD_OHM = W.FEED_R_BAD
SIBLING_RATIO = 1.6
SIBLING_EXTRA_OHM = 0.012
# A flicker: the controller's supply more than this below what its wiring explains, for an instant.
FLICKER_V = 1.5
FLICKER_GAP_S = 0.5
# A hit: the robot's speed dropping this fast without being asked to (about 2 g).
HIT_DROP_MPS = 1.2
HIT_WINDOW_S = 0.11         # five loops back, and half a loop so that rounding never decides if the fifth counts (628)
AFTER_HIT_S = 1.0
# CAN errors with motion: this many a minute while moving, and this many times the rate while still.
CAN_MOVING_PER_MIN = 5.0
CAN_RATIO = 4.0
# Rubbing: this much more current than its siblings at the same speed, and this many amps more.
DRAG_RATIO = 1.5
DRAG_EXTRA_A = 3.0
# Heat: this many degrees over its siblings, and at least this hot.
HOT_EXTRA_C = 15.0
HOT_MIN_C = 45.0
# Backlash growing between the first session and the latest (degrees for steering and the wheel).
STEER_GROW_DEG = 0.25
STEER_GROW_BAD_DEG = 0.6
DRIVE_GROW_DEG = 0.5
GROW_RATIO = 1.5
MECH_GROW_RATIO = 1.75
# Decision 435: the main power path flickering: a sudden dip every meter on the robot sees together,
# this much deeper than the battery explains when its fitted resistance is credited MAIN_R_MARGIN times
# over (a tired battery late in a match can read well above its whole-match fit).
MAIN_DIP_V = FLICKER_V
MAIN_R_MARGIN = 2.0
MAIN_BASE_S = 1.0          # "steady": each meter's middle reading over this long before
MAIN_SUDDEN_S = 0.1        # from steady to the dip in this long
MAIN_NEAR_S = 0.15         # the meters are read at different instants: this close counts as together
MAIN_JOIN_S = 0.3          # dips this close together are one
MAIN_SHARE = 0.5           # every other meter must show this share of the dip
MAIN_MIN_CONTROLLERS = 2
MAIN_MIN_SAMPLES = 50
# Decision 436: a Driver Station drop lined up with the robot's voltage this long before it.
LINK_BEFORE_S = 1.0
KEEP = 40                  # of each kind of instant kept from one log

LOOSE_LESSONS = ["build_quality", "wiggle_test", "crimp_molex_sl"]


def role(name):
    """The job a motor does, so it can be compared with the same motors on the other modules:
    "drive", "steer", or None (a mechanism's motor has no siblings to compare)."""
    n = str(name or "").lower()
    if re.search(r"\bdrive\b", n):
        return "drive"
    if re.search(r"\b(steer|angle|turn|azimuth)\b", n):
        return "steer"
    return None


def _finite(x):
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


class _At:
    """A logged value at any time: the latest sample at or before it (AdvantageKit logs a value only
    when it changes, so it holds until the next), or None before the first or past ``hold`` seconds."""

    def __init__(self, seq, hold=math.inf):
        seq = [(t, v) for t, v in seq or [] if t is not None]
        self.t = [t for t, _ in seq]
        self.v = [v for _, v in seq]
        self.hold = hold

    def __bool__(self):
        return bool(self.t)

    def __call__(self, t):
        i = bisect.bisect_right(self.t, t) - 1
        if i < 0 or t - self.t[i] > self.hold:
            return None
        return self.v[i]


def _speeds(series):
    """``[(t, measured chassis speed m/s, asked chassis speed m/s)]`` from the logged module states."""
    meas, asked = L.wheel_states(series), _At(L.wheel_states(series, L.SETPOINTS))

    def chassis(row):
        if not row:
            return None
        x = sum(s * math.cos(math.radians(a)) for s, a in row) / len(row)
        y = sum(s * math.sin(math.radians(a)) for s, a in row) / len(row)
        return math.hypot(x, y)
    return [(t, chassis(row), chassis(asked(t))) for t, row in meas]


def hits(series):
    """Times the robot was jolted: its speed fell more than HIT_DROP_MPS within HIT_WINDOW_S while
    what it was asked for didn't (a collision, a hard landing, a bump into the field wall)."""
    sp = [(t, v, a) for t, v, a in _speeds(series) if v is not None]
    out, j = [], 0
    for i, (t, v, a) in enumerate(sp):
        while sp[j][0] < t - HIT_WINDOW_S:
            j += 1
        k = max(range(j, i + 1), key=lambda n: sp[n][1])
        _, v0, a0 = sp[k]
        asked_drop = (a0 - a) if (a0 is not None and a is not None) else 0.0
        if v0 - v > HIT_DROP_MPS and asked_drop < 0.5 * (v0 - v) and (not out or t - out[-1] > 1.0):
            out.append(t)
    return out


def _moving_at(series):
    """A function of time: whether the robot (or any motor) was moving then."""
    sp = _At([(t, v) for t, v, _ in _speeds(series) if v is not None])
    volts = [_At(series.get(f"/RealOutputs/Motors/{m}/AppliedVolts")) for m in L.motors_in(series)]

    def moving(t):
        v = sp(t)
        if v is not None and v > 0.3:
            return True
        return any((x := f(t)) is not None and abs(x) > 1.0 for f in volts if f)
    return moving


def _pdh_volts(series):
    return _At(series.get("/PowerDistribution/Voltage") or series.get("/SystemStats/BatteryVoltage"))


def _channel_amps(series, port):
    seq = series.get("/PowerDistribution/ChannelCurrent") or []
    return _At([(t, v[port]) for t, v in seq if isinstance(v, (list, tuple)) and len(v) > port])


def motor_feeds(series, ports=None):
    """Per motor: its feed's resistance (ohms, or None) and its flickers (times its supply dipped
    more than FLICKER_V below what the wiring explains while the PDH held). The current in the feed
    is the PDH port's own reading when the wiring map names the port, else the motor's current
    scaled by its duty cycle (what the controller draws from the battery)."""
    pdh, near = _pdh_volts(series), B.around_driving(series)
    out = {}
    if not pdh:
        return out
    for m in L.motors_in(series):
        b = f"/RealOutputs/Motors/{m}/"
        bus = series.get(b + "BusVolts") or []
        amps, volts = _At(series.get(b + "Amps")), _At(series.get(b + "AppliedVolts"))
        port = (ports or {}).get(m)
        chan = _channel_amps(series, port) if isinstance(port, int) else None
        samples = []
        for t, vb in bus:
            vp = pdh(t)
            if not (_finite(vb) and _finite(vp)) or vb < 4:
                continue
            i = chan(t) if chan else None
            if not _finite(i):
                a, u = amps(t), volts(t)
                i = abs(a) * min(1.0, abs(u) / vb) if _finite(a) and _finite(u) else None
            if _finite(i):
                samples.append((t, vp, vb, i))
        r = W.feed_resistance([(vp, vb, i) for t, vp, vb, i in samples if near(t)])       # not the wait (decision 628)
        flick, last = [], None
        if r is not None and r > 0:
            drops = sorted(vp - vb - r * i for _, vp, vb, i in samples)
            base = drops[len(drops) // 2] if drops else 0.0
            for t, vp, vb, i in samples:
                if vp - vb - r * i - base > FLICKER_V and (last is None or t - last > FLICKER_GAP_S):
                    flick.append(t)
                    last = t
        out[m] = {"feed_r": r, "flickers": flick, "samples": len(samples), "port": port}
    return out


def motor_events(series):
    """Per motor: the times it dropped off the CAN bus, and the times it rebooted."""
    out = {}
    for m in L.motors_in(series):
        b = f"/RealOutputs/Motors/{m}/"
        out[m] = {"drops": [t for t, _ in L._increments(series.get(b + "Dropouts"))],
                  "resets": [t for t, _ in L._increments(series.get(b + "Resets"))]}
    return out


def can_by_motion(series):
    """CAN errors counted while the robot moved and while it sat still, and the minutes of each; and those around
    the driving (``on_*``, decision 627), which a long wait before the match doesn't thin out."""
    moving = _moving_at(series)
    errs = []
    for k in ("ReceiveErrorCount", "TransmitErrorCount"):
        errs += L._increments(series.get("/SystemStats/CANBus/" + k))
    ts = sorted(t for k, seq in series.items() if k.startswith("/SystemStats/CANBus/") for t, _ in seq)
    if len(ts) < 2:
        return None
    near = B.around_driving(series)
    mv = st = on = 0.0
    for a, b in zip(ts, ts[1:]):
        if b - a < 1.0:
            on += b - a if near(a) else 0.0
            if moving(a):
                mv += b - a
            else:
                st += b - a
    e_mv = sum(n for t, n in errs if moving(t))
    e_st = sum(n for t, n in errs) - e_mv
    return {"moving_min": mv / 60, "still_min": st / 60, "moving_errors": e_mv, "still_errors": e_st,
            "on_min": on / 60, "on_errors": sum(n for t, n in errs if near(t))}


def drag(series):
    """Per motor with siblings: its current over its siblings' median at the same moments, while all
    of them turned steadily at about the same speed. ``{motor: (ratio, extra amps, samples)}``."""
    groups = {}
    for m in L.motors_in(series):
        if role(m) == "drive":
            groups.setdefault("drive", []).append(m)
    out = {}
    for ms in groups.values():
        if len(ms) < 3:
            continue
        rpm = {m: _At(series.get(f"/RealOutputs/Motors/{m}/Rpm")) for m in ms}
        amps = {m: _At(series.get(f"/RealOutputs/Motors/{m}/Amps")) for m in ms}
        prev = {}
        ratios = {m: [] for m in ms}
        extras = {m: [] for m in ms}
        for t, _ in series.get(f"/RealOutputs/Motors/{ms[0]}/Rpm") or []:
            r = {m: rpm[m](t) for m in ms}
            a = {m: amps[m](t) for m in ms}
            if not all(_finite(x) for x in list(r.values()) + list(a.values())):
                continue
            speeds = [abs(x) for x in r.values()]
            steady = all(abs(abs(r[m]) - prev.get(m, 0.0)) < 0.03 * abs(r[m]) for m in ms)
            prev = {m: abs(r[m]) for m in ms}
            if not steady or min(speeds) < 1500 or max(speeds) > 1.1 * min(speeds):
                continue
            for m in ms:
                others = sorted(abs(a[o]) for o in ms if o != m)
                med = others[len(others) // 2]
                if med > 0.5:
                    ratios[m].append(abs(a[m]) / med)
                    extras[m].append(abs(a[m]) - med)
        for m in ms:
            if len(ratios[m]) >= 25:
                out[m] = (A.median(ratios[m]), A.median(extras[m]), len(ratios[m]))
    return out


def temps(series):
    """Each motor's hottest reading in the log, degrees C."""
    out = {}
    for m in L.motors_in(series):
        vals = [v for _, v in series.get(f"/RealOutputs/Motors/{m}/TempC") or [] if _finite(v)]
        if vals:
            out[m] = max(vals)
    return out


class _Win:
    """A logged value's readings in a window of time, with the one held from before it (a value is
    logged only when it changes, so the reading before the window is still the reading as it opens)."""

    def __init__(self, seq):
        self.t = [t for t, _ in seq]
        self.v = [v for _, v in seq]

    def __len__(self):
        return len(self.t)

    def values(self, a, b):
        i, j = bisect.bisect_left(self.t, a), bisect.bisect_right(self.t, b)
        return self.v[max(0, i - 1):max(i, j)]


def main_flickers(series, fit=None, jolts=(), ph=None):
    """Decision 435: the instants the whole robot's voltage fell suddenly, further than the battery
    explains. ``{"r_ohm", "controllers", "steps": [{"t", "when", "s", "dip_v", "low_v", "hit"}], "more",
    "not_all"}``, or None when the log can't show it (no PDH voltage and current the battery's resistance
    can be fitted from, no roboRIO voltage, or fewer than MAIN_MIN_CONTROLLERS controllers' voltages).

    A step: the PDH's voltage MAIN_DIP_V or more under its own middle reading of the second before, after
    taking off what the battery explains: its fitted resistance (:func:`battery.fit`) MAIN_R_MARGIN times
    over, times how far the PDH's current rose (the highest reading within MAIN_NEAR_S either side, so a
    current frame that arrives late still counts for the battery). It must be sudden (the voltage
    MAIN_SUDDEN_S earlier had fallen less than half as far), and the roboRIO and every controller on the
    bus then must each show at least MAIN_SHARE of it in their own readings. ``dip_v`` is the part the
    battery doesn't explain; ``hit``: within AFTER_HIT_S after a jolt; ``not_all``: sudden dips the PDH
    saw that the roboRIO or a controller did not, which are not counted.

    What it can't tell: which part of the shared path (nothing measures between the battery and the
    PDH); and a dip shorter than the 20 ms between readings can slip past a meter, and then isn't counted."""
    def num(key, floor=None):
        return [(t, v) for t, v in series.get(key) or [] if _finite(v) and (floor is None or v > floor)]

    pdh, amps = num("/PowerDistribution/Voltage", 1), num("/PowerDistribution/TotalCurrent")
    rio = num("/SystemStats/BatteryVoltage", 1)
    fit = B.fit(B.pairs_from_log(series)) if fit is None else fit
    ctrl = {m: _Win(num(f"/RealOutputs/Motors/{m}/BusVolts")) for m in L.motors_in(series)}
    ctrl = {m: w for m, w in ctrl.items() if len(w)}
    if not fit or len(pdh) < MAIN_MIN_SAMPLES or not amps or not rio or len(ctrl) < MAIN_MIN_CONTROLLERS:
        return None
    r = fit["r_ohm"]
    V, I, R = _Win(pdh), _Win(amps), _Win(rio)
    steps = []
    for t, v in pdh:
        base = V.values(t - MAIN_BASE_S, t - MAIN_SUDDEN_S)
        if not base or max(base) - v < MAIN_DIP_V:
            continue
        vb = A.median(base)
        was, near = I.values(t - MAIN_BASE_S, t - MAIN_SUDDEN_S), I.values(t - MAIN_NEAR_S, t + MAIN_NEAR_S)
        if not was or not near:
            continue
        dip = vb - v - MAIN_R_MARGIN * r * max(0.0, max(near) - A.median(was))
        if dip < MAIN_DIP_V:
            continue
        if steps and t - steps[-1]["end"] <= MAIN_JOIN_S:
            s = steps[-1]
            s["end"], s["dip_v"], s["low_v"] = t, max(s["dip_v"], dip), min(s["low_v"], v)
        else:
            before = V.values(t - MAIN_SUDDEN_S, t - MAIN_SUDDEN_S)
            steps.append({"t": t, "end": t, "dip_v": dip, "low_v": v,
                          "sudden": bool(before) and vb - before[-1] < MAIN_SHARE * (vb - v)})
    present = {m: _At(series.get(f"/RealOutputs/Motors/{m}/Present")) for m in ctrl}
    ph = L.phases(series) if ph is None else ph
    out, not_all = [], 0
    for s in steps:
        if not s["sudden"]:
            continue
        a, b = s["t"], s["end"]

        def fell(w):
            base, low = w.values(a - MAIN_BASE_S, a - MAIN_SUDDEN_S), w.values(a - MAIN_NEAR_S, b + MAIN_NEAR_S)
            if not base or not low or A.median(base) < 4:
                return None        # no reading before it, or a controller that isn't powered
            return A.median(base) - min(low) >= MAIN_SHARE * s["dip_v"]
        saw = [x for x in (fell(w) for m, w in ctrl.items() if present[m](a) is not False) if x is not None]
        if fell(R) and len(saw) >= MAIN_MIN_CONTROLLERS and all(saw):
            out.append({"t": a, "when": L._when(a, ph), "s": round(b - a, 3), "dip_v": round(s["dip_v"], 2),
                        "low_v": round(s["low_v"], 2), "hit": any(0 <= a - h <= AFTER_HIT_S for h in jolts)})
        else:
            not_all += 1
    return {"r_ohm": r, "controllers": len(ctrl), "steps": out[:KEEP], "more": max(0, len(out) - KEEP),
            "not_all": not_all}


def electrical(series, jolts=(), ph=None):
    """Decisions 434 and 436, one log's measurements for judging across logs: the roboRIO's rails
    (``rails``), its comms-disables (``comms``), its own input against the PDH's (``rio``), and the radio
    (``radio``: its gaps lined up with the battery's voltage, its status when not up, its Wi-Fi link
    dropping, its own grade of the link and its numbers in words), each from :mod:`logsummary`, with when
    in the match and whether a hit came just before. ``link``: the Driver Station's drops, once its log is
    lined up with this one (``series.link``, :func:`dslog.link`), each with the lowest the robot's own
    voltage read in the LINK_BEFORE_S before it."""
    ph = L.phases(series) if ph is None else ph

    def mark(x, hit=False):
        x = dict(x, when=L._when(x["t"], ph))
        if hit:
            x["hit"] = any(0 <= x["t"] - h <= AFTER_HIT_S for h in jolts)
        return x

    said = L.radio_report(series)
    feed = L.rio_feed(series)
    nets = (said or {}).get("nets", {})
    volts = L._bus_volts(series)
    link = getattr(series, "link", None)
    if link:
        drops = []
        for d in [x for x in link["drops"] if not x.get("up")][:KEEP]:      # not the link coming up (decision 484)
            low = L._lowest(volts, d["t"] - LINK_BEFORE_S, d["t"] + 0.1) if volts else d.get("volts")
            drops.append(mark(dict(d, low_v=low, dip=low is not None and low < B.NEAR_MISS_V)))
        link = dict(link, drops=drops)
    return {"rails": [mark(g, True) for g in L.rail_faults(series)[:KEEP]],
            # A comms-disable while enabled is placed as it began: by the time it is counted the robot is disabled.
            "comms": [dict(c, when=L._when(c["t"] - (L.COMMS_BEFORE_S if c["enabled"] else 0.0), ph))
                      for c in L.comms_disables(series, None, said)[:KEEP]],
            "rio": {"under_v": feed["under_v"], "dips": [mark(d, True) for d in feed["dips"][:KEEP]]} if feed else None,
            "radio": {"logged": bool(series.get(L.RADIO)),
                      "gaps": [mark(g) for g in L.radio_power(series)[:KEEP]],
                      "status": [mark(x) for x in (said or {}).get("status", [])[:KEEP]],
                      "drops": [mark(dict(x, band=band)) for band, n in nets.items() for x in n["drops"]][:KEEP],
                      "poor": sum(n["poor_answers"] for n in nets.values()),
                      "linked": sum(n["linked"] for n in nets.values()), "words": L.radio_words(said, grade=False)},
            "link": link}


def read_log(series, name="", ports=None):
    """Everything this module measures in one match log, before judging."""
    bat = series.get("/RealOutputs/SlothTune/Battery") or []
    jolts = hits(series)
    ph = L.phases(series)
    fit = B.fit(B.pairs_from_log(series))
    return {"name": name, "simulated": bool(getattr(series, "simulated", False)),
            "motors": L.motors_in(series), "hits": jolts, "feeds": motor_feeds(series, ports),
            "frames": FG.read(series, jolts, ph), "main": main_flickers(series, fit, jolts, ph),
            "boot": BA.read(series),                                # decision 437
            "quiet": CH.read_log(series, jolts, ph),                # decision 428
            "budget": CB.read(series, ph),                          # decision 433
            "electrical": electrical(series, jolts, ph),
            "events": motor_events(series), "can": can_by_motion(series), "drag": drag(series),
            "temps": temps(series), "battery": {"id": bat[-1][1] if bat else None, "fit": fit}}


# ---------------------------------------------------------------- judging

def _finding(fid, level, title, seen, cause, check, where=None, learn=None, problems=None, logs=0):
    return {"id": fid, "level": level, "title": title, "seen": seen, "cause": cause, "check": check,
            "where": where, "learn": learn or [], "problems": problems or [], "logs": logs}


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _before(name, wiring_map):
    """The device before ``name`` in its CAN chain, so a finding can name the cable."""
    for b in (wiring_map or {}).get("buses") or []:
        ch = b.get("chain") or []
        if name in ch and ch.index(name) > 0:
            return ch[ch.index(name) - 1]
    return None


def judge_logs(logs, wiring_map=None):
    """Findings from the per-log measurements (:func:`read_log`), across every log."""
    F = []
    logs = [g for g in logs if not g.get("simulated")]
    if not logs:
        return F
    n = len(logs)
    ports = (wiring_map or {}).get("pdhPorts") or {}
    motors = sorted({m for g in logs for m in g["motors"]})

    # A motor's power wiring: its resistance (median over the logs that measured it), against its siblings'.
    feed = {}
    for m in motors:
        vals = [g["feeds"][m]["feed_r"] for g in logs if m in g["feeds"] and g["feeds"][m]["feed_r"] is not None]
        if vals:
            feed[m] = (A.median(vals), len(vals))
    for m, (r, k) in feed.items():
        sib = [feed[o][0] for o in feed if o != m and role(o) and role(o) == role(m)]
        med = A.median(sib) if len(sib) >= 2 else None
        outlier = med is not None and r > SIBLING_RATIO * med and r - med > SIBLING_EXTRA_OHM
        if r < FEED_WARN_OHM and not outlier:
            continue
        port = ports.get(m)
        cmp_ = f", where the same motors on the other modules lose {med * 1000:.0f} mΩ" if med is not None else ""
        F.append(_finding(
            "feed", "bad" if r >= FEED_BAD_OHM else "warn", f"{m}: its power wiring loses too much",
            f"Its feed loses {r * 1000:.0f} mΩ between the PDH and the controller{cmp_} ({_plural(k, 'log')}).",
            "A joint with too much resistance: a bad crimp, a loose WAGO lever or Powerpole, a loose PDH "
            "screw terminal, or a wire nicked or too thin. It heats under load and can cut out when hit.",
            "With the robot off, tug each joint of that feed: the PDH terminal, the breaker, any WAGO or "
            "Powerpole, and the controller's own leads. Re-crimp or re-seat what moves; feel for a warm joint after a match.",
            where=f"PDH port {port}" if port is not None else None, learn=["power_path", "crimp_powerpole", "build_quality"],
            problems=["cuts_out"], logs=k))

    # A connection that flickers.
    for m in motors:
        fl = [(g, len(g["feeds"].get(m, {}).get("flickers") or [])) for g in logs]
        total = sum(c for _, c in fl)
        in_logs = sum(1 for _, c in fl if c)
        if total >= 3 or in_logs >= 2:
            port = ports.get(m)
            F.append(_finding(
                "flicker", "bad" if total >= 6 else "warn", f"{m}: its power flickers",
                f"Its supply dipped {_plural(total, 'time')} more than {FLICKER_V:g} V below what its wiring "
                f"explains while the PDH held steady ({_plural(in_logs, 'log')}).",
                "A connection that opens for an instant: a loose crimp or a wire held only by its insulation, "
                "a WAGO lever not fully closed, or a lead with no strain relief that flexes when the robot moves.",
                "Wiggle test that motor's power leads with the robot on and disabled; the Wiring tab's Wiggle "
                "test watches for the dip. Then add strain relief (a zip tie to the frame near each plug).",
                where=f"PDH port {port}" if port is not None else None, learn=LOOSE_LESSONS,
                problems=["cuts_out", "motor_dead"], logs=in_logs))

    # Dropouts and reboots, across logs and after hits.
    for m in motors:
        drops = [(g, t) for g in logs for t in (g["events"].get(m) or {}).get("drops") or []]
        resets = [(g, t) for g in logs for t in (g["events"].get(m) or {}).get("resets") or []]
        for kind, evs in (("drops", drops), ("resets", resets)):
            if not evs:
                continue
            in_logs = len({id(g) for g, _ in evs})
            after = sum(1 for g, t in evs if any(0 <= t - h <= AFTER_HIT_S for h in g["hits"]))
            if in_logs < 2 and after == 0 and len(evs) < 3:
                continue
            word = "dropped off the CAN bus" if kind == "drops" else "rebooted"
            hit_txt = f", {after} of them within a second of a hit" if after else ""
            prev = _before(m, wiring_map)
            if kind == "drops":
                cause = ("A CAN plug that loosens when the robot moves: a JST or Molex not latched, a crimp holding "
                         "by its insulation, or a cable pulled tight with no slack or strain relief.")
                check = ("Wiggle test its CAN plugs" + (f" and the cable from {prev}" if prev else "") +
                         "; latch or hot-glue the plugs, leave a little slack, and zip tie the cable near each plug.")
                problems = ["cuts_out", "motor_dead"]
            else:
                cause = ("Its power cut for an instant: a loose power plug, a WAGO not fully closed, a breaker that "
                         "isn't seated, or a lead flexing with no strain relief.")
                check = "Wiggle test its power leads from its PDH port to the controller; strain relieve them near the controller."
                problems = ["cuts_out"]
            F.append(_finding(
                "drops" if kind == "drops" else "resets",
                "bad" if in_logs >= 2 or after >= 2 else "warn", f"{m} {word} {_plural(len(evs), 'time')}",
                f"It {word} {_plural(len(evs), 'time')} in {_plural(in_logs, 'log')}{hit_txt}.", cause, check,
                where=(f"CAN: between {prev} and {m}" if kind == "drops" and prev else
                       f"PDH port {ports[m]}" if kind == "resets" and m in ports else None),
                learn=LOOSE_LESSONS, problems=problems, logs=in_logs))

    # CAN errors that come with motion.
    mv = sum((g["can"] or {}).get("moving_errors", 0) for g in logs)
    st = sum((g["can"] or {}).get("still_errors", 0) for g in logs)
    mv_min = sum((g["can"] or {}).get("moving_min", 0) for g in logs)
    st_min = sum((g["can"] or {}).get("still_min", 0) for g in logs)
    if mv_min >= 0.5:
        rate_mv = mv / mv_min
        rate_st = st / st_min if st_min >= 0.5 else 0.0
        if rate_mv >= CAN_MOVING_PER_MIN and rate_mv >= CAN_RATIO * max(rate_st, 0.25):
            F.append(_finding(
                "can_motion", "warn", "CAN errors come with motion",
                f"{rate_mv:.0f} CAN errors a minute while the robot moved, {rate_st:.1f} a minute while it sat still "
                f"({_plural(n, 'log')}).",
                "A CAN wire or plug that moves: a cable rubbing on the frame or a moving part, a plug pulled on as "
                "the robot flexes, or a chafed wire. Cable management keeps CAN wires still.",
                "Run the Wiring tab's Wiggle test, then route every CAN cable along the frame, tie it down every few "
                "inches, keep it clear of anything that moves, and look for shiny or flattened insulation.",
                learn=["wiggle_test", "can_bus", "build_quality"], problems=["cuts_out"], logs=n))

    # Rubbing or binding: drawing more than its siblings at the same speed.
    for m in motors:
        got = [g["drag"][m] for g in logs if m in g["drag"]]
        if not got:
            continue
        ratio = A.median([x[0] for x in got])
        extra = A.median([x[1] for x in got])
        if ratio >= DRAG_RATIO and extra >= DRAG_EXTRA_A:
            F.append(_finding(
                "drag", "warn", f"{m}: works harder than the others",
                f"At the same speed it draws {ratio:.1f}× the current of the same motors on the other modules "
                f"(+{extra:.0f} A, {_plural(len(got), 'log')}).",
                "Something rubbing or binding in that module: a bolt backing out and dragging, a bent plate, a "
                "bearing that's dry or not seated, a wheel rubbing, or debris in the gears.",
                "Robot off: spin that wheel by hand and compare it with the others. Feel for a rough spot, check "
                "every bolt with a hex key (thread-locker on the ones that came loose), and look for metal shavings.",
                learn=["build_quality"], problems=["motor_hot", "wont_drive_straight", "robot_slow"], logs=len(got)))

    # Heat: hotter than its siblings.
    for m in motors:
        if not role(m):
            continue
        rows = []
        for g in logs:
            sib = [g["temps"][o] for o in g["temps"] if o != m and role(o) == role(m)]
            if m in g["temps"] and len(sib) >= 2:
                rows.append(g["temps"][m] - A.median(sib))
        hot = [x for x in rows if x >= HOT_EXTRA_C]
        hottest = max((g["temps"].get(m) or 0) for g in logs)
        if hot and hottest >= HOT_MIN_C and len(hot) >= max(1, len(rows) // 2):
            F.append(_finding(
                "hot", "warn", f"{m}: runs hotter than the others",
                f"It ran {max(hot):.0f} °C hotter than the same motors on the other modules (up to {hottest:.0f} °C, "
                f"{_plural(len(hot), 'log')}).",
                "It is working harder than its siblings: something rubbing or binding, a tight belt or chain, or a "
                "loose mount letting it twist.",
                "Robot off: turn that mechanism by hand and compare it with the others; check its bolts and mounts.",
                learn=["build_quality"], problems=["motor_hot", "robot_slow"], logs=len(hot)))

    # Decision 427: CAN frames that went missing, and where on the chain that points.
    F += [_finding(**d) for d in FG.judge(logs, wiring_map)]
    # Decision 437: what each controller had remembered when the robot code started.
    F += [_finding(**d) for d in BA.judge(logs, wiring_map)]
    # Decision 428: devices going quiet for a moment, which only the robot's CAN listener sees.
    F += [_finding(**d) for d in CH.judge(logs, wiring_map)]
    # Decision 433: how full the CAN bus should be from the SPARKs' frame rates, against how full it was.
    F += [_finding(**d) for d in CB.judge(logs)]
    # Decisions 434 to 436: the roboRIO's rails and its own feed, the main power path, and the radio.
    return F + judge_main(logs) + judge_electrical(logs)


def _across(logs, part, key):
    """``[(log, one instant)]`` of one kind (``key`` under ``part``) from every log's measurements. A read
    kept from before the measurement existed has none."""
    out = []
    for g in logs:
        d = g.get("electrical") or {}
        for p in part.split("."):
            d = (d.get(p) or {}) if p else d
        out += [(g, x) for x in d.get(key) or []]
    return out


def _list(evs, most=6):
    """When each happened, the first few, with the log's name when there are several logs."""
    many = len({id(g) for g, _ in evs}) > 1
    parts = [(x.get("when") or f"{x['t']:.1f} s") + (f" in {g['name']}" if many and g.get("name") else "")
             for g, x in evs[:most]]
    return ", ".join(parts) + (f" and {len(evs) - most} more" if len(evs) > most else "")


def _in_logs(evs):
    return len({id(g) for g, _ in evs})


def judge_main(logs):
    """Decision 435: the main power path flickering, across the logs' :func:`main_flickers`: three times,
    or in two logs. It names the path every device shares, never which part of it."""
    steps = [(g, x) for g in logs for x in (g.get("main") or {}).get("steps") or []]
    k = _in_logs(steps)
    total = len(steps) + sum((g.get("main") or {}).get("more") or 0 for g in logs)
    if not (total >= 3 or k >= 2):
        return []
    after = sum(1 for _, x in steps if x.get("hit"))
    lo, hi = min(x["dip_v"] for _, x in steps), max(x["dip_v"] for _, x in steps)
    low = min(x["low_v"] for _, x in steps)
    ohm = A.median([g["main"]["r_ohm"] for g in logs if (g.get("main") or {}).get("steps")])
    ctrl = min(g["main"]["controllers"] for g in logs if (g.get("main") or {}).get("steps"))
    by = f"{lo:.1f} V" if hi - lo < 0.05 else f"{lo:.1f} to {hi:.1f} V"
    return [_finding(
        "main_flicker", "bad" if total >= 6 or after >= 2 else "warn",
        f"The whole robot's voltage dips for an instant, {W._times(total)}: the main power path",
        f"The voltage fell suddenly {W._times(total)} in {_plural(k, 'log')}, to as low as {low:.1f} V"
        + (f", {after} of them within a second after a hit" if after else "")
        + f": {by} further than the battery explains for the current drawn then (its resistance measured "
        f"{ohm * 1000:.0f} mΩ in these logs, and it was allowed {MAIN_R_MARGIN:g} times that). The PDH, the roboRIO and "
        f"all {ctrl} motor controllers saw each one at the same instant. When: {_list(steps)}.",
        "A dip every device sees together, deeper than the battery explains, comes from the path they all "
        "share: the battery's lugs, the battery connector, the main breaker, or the PDH's input. The logs can't "
        "say which of those: nothing measures between them.",
        "Robot off: try to turn each battery lug and each main breaker nut by hand (none should move), push the "
        "two halves of the battery connector together and look inside each for a contact that is burned or has "
        "backed out, and tug the wires at the PDH's input. If it happens with one battery only, look at that "
        "battery's lugs and its half of the connector.",
        where="Battery to PDH: lugs, battery connector, main breaker, PDH input",
        learn=["power_path", "build_quality", "wiggle_test"], problems=["cuts_out"], logs=k)]


def judge_electrical(logs):
    """Decisions 434 and 436 across the logs' :func:`electrical`: the roboRIO's rails, its comms-disables,
    its own feed, and the radio. Each says what was seen, where to look and what the logs can't tell."""
    F = []

    def hit_txt(evs):
        n = sum(1 for _, x in evs if x.get("hit"))
        return f", {n} of them within a second after a hit" if n else ""

    # 434: a rail's fault count going up.
    for _, rail in L.RAILS:
        evs = [(g, x) for g, x in _across(logs, "", "rails") if x["rail"] == rail]
        if not evs:
            continue
        n, k = sum(x["n"] for _, x in evs), _in_logs(evs)
        browned = sum(1 for _, x in evs if x.get("brownout"))
        volts = [x["volts"] for _, x in evs if x.get("volts") is not None]
        amps = [x["amps"] for _, x in evs if x.get("amps") is not None]
        extra = "; ".join(([f"the rail read {min(volts):.1f} V at its lowest"] if volts else [])
                          + ([f"{max(amps):.1f} A at its highest"] if amps else [])
                          + (["the roboRIO switched the rail off"] if any(x.get("off") for _, x in evs) else []))
        F.append(_finding(
            "rail", "bad" if k >= 2 or n >= 3 else "warn", f"The roboRIO's {rail} rail faulted {W._times(n)}",
            f"The roboRIO's fault count for its {rail} rail went up {W._times(n)} in {_plural(k, 'log')}{hit_txt(evs)}. "
            f"When: {_list(evs)}." + (f" Around then {extra}." if extra else "")
            + (f" {browned} of them came while the roboRIO was browned out." if browned else ""),
            f"The roboRIO feeds {L.RAIL_FEEDS[rail]}, and counts a fault when that rail is shorted or asked for "
            "more current than it can give. The count says that it happened, not which pin or wire."
            + (" A brownout switches the rails off as well: where the two came together, fix the brownout first, "
               "then see whether the rail still faults." if browned else ""),
            f"Look for {L.RAIL_LOOK[rail]}.",
            where=f"roboRIO: {rail} rail", learn=["servo_motor" if rail == "6 V" else "power_path", "build_quality"],
            problems=["cuts_out"], logs=k))

    # 434: the roboRIO turning its outputs off because it stopped hearing the Driver Station.
    evs = [(g, x) for g, x in _across(logs, "", "comms") if x.get("enabled")]
    if evs:
        n, k = sum(x["n"] for _, x in evs), _in_logs(evs)
        quiet = sum(1 for _, x in evs if x.get("radio"))
        wifi = sum(1 for _, x in evs if x.get("wifi") and not x.get("radio"))
        logged = sum(1 for g, x in evs if (g["electrical"].get("radio") or {}).get("logged"))
        rest = logged - sum(1 for g, x in evs if (g["electrical"].get("radio") or {}).get("logged")
                            and (x.get("radio") or x.get("wifi")))
        F.append(_finding(
            "comms_disable", "bad" if n >= 2 or k >= 2 else "warn",
            f"The roboRIO stopped hearing the Driver Station {W._times(n)} while enabled",
            f"The roboRIO's comms-disable count went up {W._times(n)} with the robot enabled, in {_plural(k, 'log')}. "
            f"When: {_list(evs)}."
            + (f" {quiet} came while the radio was not answering the roboRIO." if quiet else "")
            + (f" {wifi} came as the radio said its Wi-Fi link had dropped." if wifi else "")
            + (f" Around the other {rest}, the radio kept answering the roboRIO's checks." if rest and (quiet or wifi) else
               " The radio kept answering the roboRIO's checks around each." if rest else ""),
            "The roboRIO turns its outputs off when it stops hearing the Driver Station, and counts it: the robot "
            "stops until the link is back. The robot's log shows only the robot's end of the link.",
            "Where the radio was not answering the roboRIO: the radio's power and the Ethernet cable between them. "
            f"Where it kept answering: the Wi-Fi or the Driver Station laptop (a break shorter than the {L.RADIO_ASK_S:g} s "
            "between the roboRIO's checks could still be that cable). The Driver Station's log of the same match "
            "shows the other end: keep it on this laptop so the log check can read it.",
            where="The link: radio, Ethernet cable, Wi-Fi, Driver Station", learn=["robot_network"],
            problems=["no_comms", "cuts_out"], logs=k))

    # 434: the roboRIO's own input against the PDH's.
    unders = [g["electrical"]["rio"]["under_v"] for g in logs if (g.get("electrical") or {}).get("rio")]
    if unders and A.median(unders) >= L.RIO_UNDER_V:
        F.append(_finding(
            "rio_feed", "warn", f"The roboRIO reads about {A.median(unders):.1f} V under the PDH",
            f"Through {_plural(len(unders), 'log')} the roboRIO's own input voltage sat about {A.median(unders):.1f} V "
            "under the PDH's reading"
            + (f" (each log's middle difference: {min(unders):.1f} to {max(unders):.1f} V)." if len(unders) > 1 else "."),
            "Either about that much is lost in the roboRIO's feed (its PDH port and fuse, its wires, its power "
            "plug), or the two meters disagree: the logs can't tell those apart. A roboRIO that sees less than "
            "the battery browns out early.",
            "With a multimeter, robot on and disabled, measure at the roboRIO's power plug and at the PDH's input. "
            "If the plug really reads low: reseat the roboRIO's fuse in the PDH, strip and clamp its wires again, "
            "and tighten its plug's screws.",
            where="roboRIO power feed", learn=["power_path"], problems=["cuts_out"], logs=len(unders)))
    evs = _across(logs, "rio", "dips")
    if len(evs) >= 2:
        k, after = _in_logs(evs), sum(1 for _, x in evs if x.get("hit"))
        F.append(_finding(
            "rio_dip", "bad" if k >= 2 or after >= 2 else "warn",
            f"The roboRIO's own power dipped {W._times(len(evs))} while the PDH held",
            f"The roboRIO's input fell {L.RIO_DIP_V:g} V or more under the PDH's reading {W._times(len(evs))} in "
            f"{_plural(k, 'log')}{hit_txt(evs)}, down to {min(x['rio_v'] for _, x in evs):.1f} V. When: {_list(evs)}.",
            "A dip the roboRIO sees and the PDH does not is in the roboRIO's own feed: a connection that opens for "
            "an instant (its fuse in the PDH, its wires, or its power plug). The logs can't say which of those.",
            "Wiggle test the roboRIO's power plug and its wires to the PDH with the robot on and disabled; reseat "
            "its fuse; tie the wires down near the plug so they can't pull on it.",
            where="roboRIO power feed", learn=["wiggle_test", "power_path", "build_quality"], problems=["cuts_out"], logs=k))

    # 436: each time the radio went quiet, against the battery's voltage just before.
    gaps, link = _across(logs, "radio", "gaps"), _across(logs, "link", "drops")
    g_dip, l_dip = [e for e in gaps if e[1].get("dip")], [e for e in link if e[1].get("dip")]
    g_ok = [e for e in gaps if e[1].get("low_v") is not None and not e[1].get("dip")]
    l_ok = [e for e in link if e[1].get("low_v") is not None and not e[1].get("dip")]
    reach = L.RADIO_ASK_S + L.RADIO_TIMEOUT_S + 1.0
    seen = []
    if gaps:
        seen.append(f"The radio stopped answering the roboRIO {W._times(len(gaps))} in {_plural(_in_logs(gaps), 'log')}"
                    + ((f"; before {len(g_dip)} of them" if len(g_dip) < len(gaps) else
                        ", after" if len(gaps) == 1 else ", each time after")
                       + f" the battery had fallen under {B.NEAR_MISS_V:g} V (to "
                       f"{min(x['low_v'] for _, x in g_dip):.1f} V) in the {reach:.0f} s or so before the roboRIO noticed "
                       f"(it asks every {L.RADIO_ASK_S:g} s): {_list(g_dip)}." if g_dip else
                       f", and the battery held {min(x['low_v'] for _, x in g_ok):.1f} V or more in the {reach:.0f} s or so "
                       f"before {'it' if len(g_ok) == 1 else 'each'}: {_list(g_ok)}." if g_ok else "."))
    if link:
        seen.append(f"The Driver Station lost the robot {W._times(len(link))}"
                    + ((f"; {len(l_dip)} came" if len(l_dip) < len(link) else "," if len(link) == 1 else ", each time")
                       + f" within about a second after the battery fell under {B.NEAR_MISS_V:g} V (to "
                       f"{min(x['low_v'] for _, x in l_dip):.1f} V): {_list(l_dip)}." if l_dip else
                       f", with the battery at {min(x['low_v'] for _, x in l_ok):.1f} V or more in the second before "
                       f"{'it' if len(l_ok) == 1 else 'each'}: {_list(l_ok)}." if l_ok else "."))
        seen.append(_link_words(link))
    k = _in_logs(gaps + link)
    if g_dip or l_dip:
        n = len(g_dip) or len(l_dip)
        steady = len(g_ok) if g_dip else len(l_ok)
        F.append(_finding(
            "radio_power", "bad" if n >= 2 else "warn",
            (f"The radio went quiet just after a deep battery dip {W._times(n)}" if g_dip else
             f"The Driver Station lost the robot just after a deep battery dip {W._times(n)}"),
            " ".join(s for s in seen if s),
            "A deep dip just before the radio goes quiet points at the radio's power feed: it did not ride through "
            "the dip. The radio's own supply voltage is not logged, so this says where to look, not what failed."
            + (f" The other {steady} came with the battery steady: for those, the radio's power plug, the Ethernet "
               "cable or the Wi-Fi." if steady else ""),
            "Check what powers the radio and every joint in its leads, then fix the dips themselves: the battery, "
            "and how much current the robot asks for at once (After the match lists them).",
            where="Radio power feed", learn=["robot_network", "power_path"], problems=["no_comms", "cuts_out"], logs=k))
    elif len(g_ok) >= 2 or len(l_ok) >= 2 or (g_ok and l_ok):
        F.append(_finding(
            "radio_steady", "warn",
            (f"The radio went quiet {W._times(len(g_ok))} with the battery steady" if g_ok else
             f"The Driver Station lost the robot {W._times(len(l_ok))} with the battery steady"),
            " ".join(s for s in seen if s),
            "Steady voltage points away from the battery. "
            + ("The roboRIO reaches the radio over the Ethernet cable, so a radio that stops answering it is the "
               "radio's own power plug or that cable." if g_ok else
               "The Driver Station reaches the robot through the Wi-Fi (or a tether cable), the radio, and the "
               "Ethernet cable to the roboRIO: one of those, and the logs can't say which."),
            ("Wiggle test the radio's power plug and the Ethernet cable at both ends with the robot on; replace a "
             "cable whose latch is broken." if g_ok else
             "Wiggle test the Ethernet cable between the radio and the roboRIO; compare the Wi-Fi numbers above "
             "with a match that had no drop."),
            where="Radio: power plug, Ethernet cable, Wi-Fi", learn=["robot_network", "wiggle_test"],
            problems=["no_comms", "cuts_out"], logs=k))

    # 436: what the radio said of itself.
    evs = _across(logs, "radio", "status")
    if evs:
        texts = sorted({x["text"] for _, x in evs})
        F.append(_finding(
            "radio_status", "warn", f"The radio said it was not up {W._times(len(evs))}: {', '.join(texts)}",
            f"The radio's own status read {W._and(texts)}, not {L.RADIO_UP}, {W._times(len(evs))} in "
            f"{_plural(_in_logs(evs), 'log')}. When: {_list(evs)}.",
            f"The radio says {L.RADIO_UP} when it is up and passing traffic. Anything else in a match means it "
            "had restarted or was being set up. The log can't say why it restarted.",
            "Its power first: a radio that restarts lost power. Then whether anything set it up again mid-event.",
            where="Radio", learn=["robot_network"], problems=["no_comms"], logs=_in_logs(evs)))
    evs = _across(logs, "radio", "drops")
    poor = [(g, (g["electrical"]["radio"]["poor"], g["electrical"]["radio"]["linked"])) for g in logs
            if ((g.get("electrical") or {}).get("radio") or {}).get("poor")]
    poor_n = sum(p for _, (p, _) in poor)
    if evs or poor_n >= 3 or len(poor) >= 2:
        words = next((w for g in reversed(logs) if (w := ((g.get("electrical") or {}).get("radio") or {}).get("words"))), "")
        dips = sum(1 for _, x in evs if x.get("dip"))
        steady = sum(1 for _, x in evs if x.get("low_v") is not None and not x.get("dip"))
        sig = [x["signal"] for _, x in evs if x.get("signal") is not None]
        seen = []
        if evs:
            seen.append(f"The radio said its Wi-Fi link had dropped {W._times(len(evs))} in "
                        f"{_plural(_in_logs(evs), 'log')}: {_list(evs)}.")
            if sig:
                seen.append(f"Its signal read {min(sig):.0f} dBm in the answer before." if min(sig) == max(sig) else
                            f"Its signal read {min(sig):.0f} to {max(sig):.0f} dBm in the answer before.")
            if dips:
                seen.append(f"{dips} came just after the battery fell under {B.NEAR_MISS_V:g} V.")
            if steady:
                seen.append("The battery was steady before "
                            + ("it." if len(evs) == 1 else "each." if steady == len(evs) else f"the other {steady}."))
        if poor_n:
            seen.append(f"The radio graded the link caution or warning (its own grade, from its bit rate) in {poor_n} "
                        f"of {sum(n for _, (_, n) in poor)} answers while linked.")
        if words:
            seen.append(f"In the latest log with its numbers: {words}")
        F.append(_finding(
            "radio_wifi", "warn",
            (f"The radio's Wi-Fi link dropped {W._times(len(evs))}" if evs else
             f"The radio graded its Wi-Fi link caution or warning in {poor_n} of its answers"),
            " ".join(seen),
            "These are the radio's own words and numbers, one answer every "
            f"{L.RADIO_ASK_S:g} s. " + ("A drop just after a deep battery dip points at the radio's power. " if dips else "")
            + "With the battery steady, a link that drops or is graded poorly is the wireless link itself: range, "
            "something between the radios, a crowded band, or the other end. No limit for signal or bit rate is "
            "documented for this radio here, so those numbers are reported, not judged.",
            "Compare the radio's numbers in a bad match with a good one. Look at where the radio sits: metal and "
            "motors around it block its signal. At an event, ask the field crew what their end saw.",
            where="Radio: Wi-Fi link", learn=["robot_network"], problems=["no_comms"], logs=max(_in_logs(evs), len(poor))))
    return F


def _link_words(link):
    """The Wi-Fi numbers the Driver Station logged before its drops, in a sentence, or "" with none.
    Reported only: no limit for them is documented, nor the scale of the signal number."""
    sig = [x["signal"] for _, x in link if x.get("signal") is not None]
    mbit = [x["mbit"] for _, x in link if x.get("mbit") is not None]
    usual = next((g["electrical"]["link"] for g, _ in link if g["electrical"]["link"].get("signal")
                  or g["electrical"]["link"].get("mbit")), None)
    if not (sig or mbit) or not usual:
        return ""
    parts = []
    if sig and usual.get("signal"):
        parts.append(f"a Wi-Fi signal of {min(sig):g} to {max(sig):g} (typically {usual['signal']['mid']:g} through the "
                     f"session; {usual['signal']['first']:g} early and {usual['signal']['last']:g} late)")
    if mbit and usual.get("mbit"):
        parts.append(f"a bit rate of {min(mbit):.0f} to {max(mbit):.0f} Mbit/s (typically {usual['mbit']['mid']:.0f})")
    return ("In the second before those drops the Driver Station logged " + " and ".join(parts)
            + ", as it gives them: no limit for these is documented here.") if parts else ""


def judge_batteries(entries):
    """The main power path, from every battery measurement (``[(when, battery id, fit, source)]``):
    high with every battery is the robot's path (lugs, the main breaker, the Anderson SB50), not
    the batteries. The latest measurement of each battery counts."""
    latest = {}
    for when, bid, fit, _ in sorted([e for e in entries if e[1] and e[2]], key=lambda e: str(e[0] or "")):
        latest[str(bid)] = fit.get("r_ohm") if isinstance(fit, dict) else None
    vals = {b: r for b, r in latest.items() if _finite(r)}
    if len(vals) < 2:
        return []
    lo = min(vals.values())
    if lo <= B.GOOD_MAX_OHM:
        return []
    return [_finding(
        "main_path", "bad" if lo > B.PRACTICE_MAX_OHM else "warn", "The robot's main power path loses too much",
        f"Every battery measures high on this robot: the best of {len(vals)} reads {lo * 1000:.0f} mΩ "
        f"(a healthy battery and path read under {B.GOOD_MAX_OHM * 1000:.0f}).",
        "When one battery reads high, it's the battery; when they all do, it's what they share: the battery "
        "lugs and their crimps, the main breaker's terminals, the Anderson SB50, or the PDH's input lugs.",
        "Robot off: try to turn each lug and breaker nut by hand (none should move), look for crimps that "
        "spin on the wire, and feel for a warm lug after a match. Tighten, re-crimp, add heat shrink.",
        learn=["power_path", "build_quality"], problems=["cuts_out"], logs=len(vals))]


# ---------------------------------------------------------------- backlash from saved runs

def _day(saved):
    return str(saved or "")[:8]


def _growth(per_session, grow, bad, ratio, unit, what, fid, where_word, problems, learn):
    """A finding for each part whose slack grew from its first session to its latest."""
    F = []
    for part, rows in per_session.items():
        rows = sorted(rows)
        if len(rows) < 2:
            continue
        (d0, v0), (d1, v1) = rows[0], rows[-1]
        if v1 - v0 >= grow and v1 >= ratio * max(v0, 1e-6):
            F.append(_finding(
                fid, "bad" if v1 - v0 >= bad else "warn", f"{part}: its {what} slack is growing",
                f"{v0:.2f}{unit} on {d0[:4]}-{d0[4:6]}-{d0[6:]}, {v1:.2f}{unit} on {d1[:4]}-{d1[4:6]}-{d1[6:]} "
                f"({_plural(len(rows), 'session')}).",
                "Slack that grows is something working loose or wearing: a bolt or set screw backing out (no "
                "thread-locker), a pulley or gear sliding on its shaft, a cracked hub, or worn teeth.",
                f"Robot off: hold the {where_word} and rock it back and forth; watch which part moves first. Tighten "
                "and thread-lock (blue Loctite) every bolt and set screw on that path, and check for shavings.",
                learn=learn, problems=problems, logs=len(rows)))
    return F


def judge_backlash(runs_list, load, analyze_steer, drive_report, system_backlash):
    """Backlash growing, per part, from saved runs. ``runs_list``: run summaries (runs.list_runs);
    ``load``: a run's document by file; the three analyzers turn one run into ``{part: slack}``."""
    real = [r for r in runs_list if not r.get("practice") and r.get("outcome") == "DONE" and r.get("env") != "SIM"]
    steer, drive, mech, units = {}, {}, {}, {}

    def add(store, part, day, v):
        if _finite(v):
            store.setdefault(part, {}).setdefault(day, []).append(v)
    for r in real:
        test, day = r.get("test"), _day(r.get("saved"))
        if test not in ("steer_step", "drive_backlash", "system_id") or not day:
            continue
        try:
            doc = load(r["file"])
        except (OSError, ValueError, KeyError):
            continue
        if test == "steer_step":
            for part, v in (analyze_steer(doc) or {}).items():
                add(steer, part, day, v)
        elif test == "drive_backlash":
            for part, v in (drive_report(doc) or {}).items():
                add(drive, part, day, v)
        else:
            got = system_backlash(doc)
            if got:
                name, v, unit = got
                add(mech, name, day, v)
                units[name] = unit
    sess = lambda store: {p: [(d, A.median(v)) for d, v in days.items()] for p, days in store.items()}  # noqa: E731
    F = _growth(sess(steer), STEER_GROW_DEG, STEER_GROW_BAD_DEG, GROW_RATIO, "°", "steering", "backlash_steer",
                "wheel (lifted)", ["pod_oscillates", "wont_drive_straight"], ["backlash", "steer_on_absolute"])
    F += _growth(sess(drive), DRIVE_GROW_DEG, 2 * DRIVE_GROW_DEG, GROW_RATIO, "°", "drive gearbox", "backlash_drive",
                 "wheel (robot on the floor)", ["wont_drive_straight"], ["backlash"])
    # A mechanism's units differ (degrees, meters, rotations): only how much it grew, as a ratio.
    for name, days in sess(mech).items():
        u = units.get(name) or ""
        F += _growth({name: days}, 0.0, math.inf, MECH_GROW_RATIO, f" {u}" if u else "", "gearing",
                     "backlash_mech", "mechanism", ["mechanism_shaky", "mechanism_off"], ["backlash"])
    return F, {"steer": sess(steer), "drive": sess(drive), "mech": sess(mech), "units": units}


def system_backlash(doc, note=None):
    """A mechanism's slack from one system_id run, when it has its own sensor after the gears: the
    gap between its position and its SPARK's (scaled) that flips when it reverses. ``(name, slack,
    units)``, or None when its position is the SPARK's own (no second sensor to compare) or it never
    reversed. ``note``: the run's (name, kind, units), else read from the run."""
    ch = doc.get("channels") or {}
    pos, spos, svel = ch.get("pos") or [], ch.get("spos") or [], ch.get("svel") or []
    n = min(len(pos), len(spos), len(svel))
    pts = [(p, s, v) for p, s, v in zip(pos[:n], spos[:n], svel[:n]) if _finite(p) and _finite(s) and _finite(v)]
    if len(pts) < 50:
        return None
    ss = [s for _, s, _ in pts]
    ps = [p for p, _, _ in pts]
    ms, mp = sum(ss) / len(ss), sum(ps) / len(ps)
    sxx = sum((s - ms) ** 2 for s in ss)
    if sxx <= 0:
        return None
    k = sum((s - ms) * (p - mp) for p, s, _ in pts) / sxx
    res = [p - k * s for p, s, _ in pts]
    span = max(ps) - min(ps)
    if span <= 0 or (max(res) - min(res)) < 1e-6 * span:
        return None   # the same sensor: nothing after the gears to compare with
    vmax = max(abs(v) for _, _, v in pts)
    up = [r for r, (_, _, v) in zip(res, pts) if v > 0.1 * vmax]
    dn = [r for r, (_, _, v) in zip(res, pts) if v < -0.1 * vmax]
    if len(up) < 10 or len(dn) < 10:
        return None
    if note is None:
        from . import systems
        note = systems._system_note(doc)
    name, _, units = note
    return (name or "mechanism", abs(A.median(up) - A.median(dn)), units or "")


def can_not_see(logs, backlash_seen):
    """What these records can't show, so a clean report isn't read as a clean robot."""
    out = []
    real = [g for g in logs if not g.get("simulated")]
    if not real:
        out.append("No match logs read: the power wiring, flickers, dropouts after hits, CAN errors with "
                   "motion, rubbing and heat come from logs. Add the robot's logs (its USB stick).")
    elif not any(g["feeds"] for g in real):
        out.append("The logs have no PDH voltage, so each motor's power wiring couldn't be measured.")
    if real and not any(g["hits"] for g in real):
        out.append("No hits found in the logs (or they don't have the module states), so nothing could be "
                   "matched to a jolt.")
    if real and not any(g.get("frames") for g in real):
        out.append("CAN frames that go missing for an instant: no REV's own log (REV_*.revlog) was found beside "
                   "these match logs, or it couldn't be lined up with them. Copy the robot's .revlog files into "
                   "the same folder.")
    elif real:
        out.append(f"CAN frames that go missing: {FG.UNSEEN} {FG.PLUG}")
    if real and not any(g.get("main") for g in real):
        out.append("The main power path flickering: that needs the PDH's voltage and current, the roboRIO's "
                   "voltage and two or more motor controllers' voltages in the same log, with the current moving "
                   "enough to measure the battery. These logs lack one of them.")
    if real and not any(((g.get("electrical") or {}).get("radio") or {}).get("logged") for g in real):
        out.append("The radio: these logs don't have the radio's answers to the roboRIO (the robot library logs "
                   "them), so nothing says when it went quiet or what it said of its Wi-Fi link.")
    if not backlash_seen.get("steer"):
        out.append("No steering runs to measure the steering's slack: run Tune drive train's steering test a few "
                   "times over the season.")
    if not backlash_seen.get("drive"):
        out.append("No drive backlash runs (the floor test): run it now and again later to see slack grow.")
    out.append("Mechanisms show their slack only with their own sensor after the gears (a through-bore on the "
               "arm); one read only through its motor's encoder can't show it.")
    out.append("Logs can't see thread-locker, a frayed wire or a cracked part: the inspection by eye still counts.")
    return out


def report(log_reads, battery_entries, backlash, wiring_map=None):
    """The whole report: findings worst first, what was read, and what it can't see."""
    F = judge_logs(log_reads, wiring_map) + judge_batteries(battery_entries) + backlash[0]
    order = {"bad": 0, "warn": 1}
    F.sort(key=lambda f: (order.get(f["level"], 2), -f.get("logs", 0)))
    real = [g for g in log_reads if not g.get("simulated")]
    seen = backlash[1]
    return {"ok": True, "findings": F,
            "read": {"logs": len(real), "simulated_skipped": len(log_reads) - len(real),
                     "frame_logs": sum(1 for g in real if g.get("frames")),
                     # Decision 433: the newest log's bus-load budget beside what was measured, in a sentence.
                     "can_budget": CB.words(next((g["budget"] for g in reversed(real) if g.get("budget")), None)),
                     "hits": sum(len(g["hits"]) for g in real),
                     "steer_sessions": max((len(v) for v in seen["steer"].values()), default=0),
                     "drive_sessions": max((len(v) for v in seen["drive"].values()), default=0),
                     "mechanisms": sorted(seen["mech"])},
            "backlash": {k: {p: sorted(v) for p, v in seen[k].items()} for k in ("steer", "drive", "mech")},
            "units": seen["units"], "cant_see": can_not_see(log_reads, seen)}


def read_folder(folder, newest=10, ports=None):
    """The newest ``newest`` match logs in a folder, each read and measured (errors skipped). REV's own
    log beside one is read for its missing frames only (decision 427).

    A script's or a test's way in. The app doesn't call it (decision 422): its Build quality judges the
    reads After the match keeps (postmatch.read_match), so the two screens can't disagree about a log."""
    from . import otherlogs

    files = sorted((os.path.join(folder, f) for f in os.listdir(folder) if wpilog.is_log(f)),
                   key=os.path.getmtime, reverse=True)[:newest]
    out, bad = [], []
    for f in files:
        try:
            series = L.read(f)
            otherlogs.add_all(series, f, fill=False)
            out.append(read_log(series, os.path.basename(f), ports))
        except (OSError, ValueError) as e:
            bad.append(f"{os.path.basename(f)}: {e}")
    return out, bad
