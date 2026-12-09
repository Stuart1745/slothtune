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
from . import logsummary as L
from . import wiring as W

# A motor's feed: a good 12 AWG run of about a meter each way, its PDH port and its plugs lose
# 15 to 25 mOhm. Over 40 mOhm, or well above the same motors on the other modules, is a bad joint.
FEED_WARN_OHM = 0.040
FEED_BAD_OHM = 0.070
SIBLING_RATIO = 1.6
SIBLING_EXTRA_OHM = 0.012
# A flicker: the controller's supply more than this below what its wiring explains, for an instant.
FLICKER_V = 1.5
FLICKER_GAP_S = 0.5
# A hit: the robot's speed dropping this fast without being asked to (about 2 g).
HIT_DROP_MPS = 1.2
HIT_WINDOW_S = 0.1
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
    pdh = _pdh_volts(series)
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
        r = W.feed_resistance([(vp, vb, i) for _, vp, vb, i in samples])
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
    """CAN errors counted while the robot moved and while it sat still, and the minutes of each."""
    moving = _moving_at(series)
    errs = []
    for k in ("ReceiveErrorCount", "TransmitErrorCount"):
        errs += L._increments(series.get("/SystemStats/CANBus/" + k))
    ts = sorted(t for k, seq in series.items() if k.startswith("/SystemStats/CANBus/") for t, _ in seq)
    if len(ts) < 2:
        return None
    mv = st = 0.0
    for a, b in zip(ts, ts[1:]):
        if b - a < 1.0:
            if moving(a):
                mv += b - a
            else:
                st += b - a
    e_mv = sum(n for t, n in errs if moving(t))
    e_st = sum(n for t, n in errs) - e_mv
    return {"moving_min": mv / 60, "still_min": st / 60, "moving_errors": e_mv, "still_errors": e_st}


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


def read_log(series, name="", ports=None):
    """Everything this module measures in one match log, before judging."""
    bat = series.get("/RealOutputs/SlothTune/Battery") or []
    return {"name": name, "simulated": bool(getattr(series, "simulated", False)),
            "motors": L.motors_in(series), "hits": hits(series), "feeds": motor_feeds(series, ports),
            "events": motor_events(series), "can": can_by_motion(series), "drag": drag(series),
            "temps": temps(series), "battery": {"id": bat[-1][1] if bat else None,
                                                "fit": B.fit(B.pairs_from_log(series))}}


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
            problems=["cuts_out", "brownout"], logs=k))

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
    return F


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
        learn=["power_path", "build_quality"], problems=["brownout"], logs=len(vals))]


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
                "wheel (lifted)", ["pod_jitter", "wont_drive_straight"], ["backlash", "steer_on_absolute"])
    F += _growth(sess(drive), DRIVE_GROW_DEG, 2 * DRIVE_GROW_DEG, GROW_RATIO, "°", "drive gearbox", "backlash_drive",
                 "wheel (robot on the floor)", ["wont_drive_straight"], ["backlash"])
    # A mechanism's units differ (degrees, meters, rotations): only how much it grew, as a ratio.
    for name, days in sess(mech).items():
        u = units.get(name) or ""
        F += _growth({name: days}, 0.0, math.inf, MECH_GROW_RATIO, f" {u}" if u else "", "gearing",
                     "backlash_mech", "mechanism", ["mechanism_off"], ["backlash"])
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
                     "hits": sum(len(g["hits"]) for g in real),
                     "steer_sessions": max((len(v) for v in seen["steer"].values()), default=0),
                     "drive_sessions": max((len(v) for v in seen["drive"].values()), default=0),
                     "mechanisms": sorted(seen["mech"])},
            "backlash": {k: {p: sorted(v) for p, v in seen[k].items()} for k in ("steer", "drive", "mech")},
            "units": seen["units"], "cant_see": can_not_see(log_reads, seen)}


def read_folder(folder, newest=10, ports=None):
    """The newest ``newest`` match logs in a folder, each read and measured (errors skipped)."""
    files = sorted((os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".wpilog")),
                   key=os.path.getmtime, reverse=True)[:newest]
    out, bad = [], []
    for f in files:
        try:
            out.append(read_log(L.read(f), os.path.basename(f), ports))
        except (OSError, ValueError) as e:
            bad.append(f"{os.path.basename(f)}: {e}")
    return out, bad
