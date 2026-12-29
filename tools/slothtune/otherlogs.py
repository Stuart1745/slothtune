"""A match's other logs, read beside the robot's own (decision 393).

Two more logs are written in every match without anyone asking: REVLib's (``REV_*.revlog`` beside the
match log: each SPARK's own supply voltage, current, output, temperature and faults, every 10 to 20 ms)
and the Driver Station's (``.dslog`` on the drive team's laptop: the current on every PDH channel).

**Lining them up.** Each has its own clock, and file names and times are only close (a roboRIO without a
network starts in 1970). The battery's voltage is in all of them, and it dips at the same instants. So the
offsets worth trying come from the moments two logs share (enabled, disabled, the deepest dips), and the
one where the two voltages move together wins. A log that doesn't match well, or matches two ways, isn't
used, and the report says so: the wrong match's log would blame the wrong wire.

**What is added** goes under the names the checks already read, and only where the match log has nothing.
"""

from __future__ import annotations

import glob
import math
import os
import re
import time

STEP = 0.1              # the voltages are compared ten times a second
SLOW_S = 5.0            # what changes slower than this (the battery running down) isn't compared
DIPS = 8                # the deepest dips tried as shared moments
MIN_OVERLAP_S = 15.0
MIN_MATCH = 0.6         # the two voltages' correlation, lined up
CLEAR_BY = 0.1          # and how much better than the next best place
SAME_EDGES, EDGE_S = 0.9, 0.15   # or this share of the enables and disables at the same moments (4 or more)...
EDGE_MATCH = 0.3        # ...with the voltages at least this alike
FINE, FINE_S = 0.02, 60.0        # then to a robot loop, on the minute round the deepest dip
MIN_WIGGLE_V = 0.015    # a voltage steadier than this has nothing to line up on
WINDOW_S = 1800         # how far from the match log's file time another log is looked for
MOST = 3
BATTERY = ("/SystemStats/BatteryVoltage", "/PowerDistribution/Voltage")
ROW = "/RealOutputs/Motors/"
CHANNELS, TOTAL = "/PowerDistribution/ChannelCurrent", "/PowerDistribution/TotalCurrent"
_DS_NAME = re.compile(r"(\d{4})_(\d\d)_(\d\d) (\d\d)_(\d\d)_(\d\d)")


# ---------------------------------------------------------------------------- lining two logs up

def _grid(pts, step=STEP):
    """``(first time, [mean over each step])``, the last value held through a gap, the slow part removed."""
    pts = [(t, v) for t, v in pts if isinstance(v, (int, float)) and math.isfinite(v) and v > 1]
    if len(pts) < 10:
        return None
    t0, n = pts[0][0], int((pts[-1][0] - pts[0][0]) / step) + 1
    raw, i, held = [], 0, pts[0][1]
    for k in range(n):
        end, tot, m = t0 + (k + 1) * step - 1e-9, 0.0, 0
        while i < len(pts) and pts[i][0] < end:
            held = pts[i][1]
            tot, m, i = tot + held, m + 1, i + 1
        raw.append(tot / m if m else held)
    half, total = int(SLOW_S / step / 2), [0.0]
    for v in raw:
        total.append(total[-1] + v)
    out = []
    for k, v in enumerate(raw):
        a, b = max(0, k - half), min(n, k + half + 1)
        out.append(v - (total[b] - total[a]) / (b - a))
    return t0, out


def _corr(a, b, lag, step=STEP):
    """How alike ``a[k]`` and ``b[k + lag]`` move, -1 to 1; None with too little to compare."""
    lo, hi = max(0, -lag), min(len(a), len(b) - lag)
    n = hi - lo
    if n * step < MIN_OVERLAP_S:
        return None
    xs, ys = a[lo:hi], b[lo + lag:hi + lag]
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if min(sxx, syy) < n * MIN_WIGGLE_V ** 2:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sxx * syy)


def _moments(volts, enabled):
    """Times another log would show too: enabled and disabled, and the deepest dips."""
    edges = [b[0] for a, b in zip(enabled or [], (enabled or [])[1:]) if bool(a[1]) != bool(b[1])]
    t0, v = volts
    order, dips = sorted(range(len(v)), key=v.__getitem__), []
    for k in order:
        t = t0 + k * STEP
        if all(abs(t - d) > 1.0 for d in dips):
            dips.append(t)
        if len(dips) >= DIPS:
            break
    return edges[:40], dips


def _same_edges(ea, eb, offset, a_span, b_span):
    """The share of both logs' enables and disables, where they overlap, that the other has too; None under 4."""
    eb = [t + offset for t in eb]
    lo, hi = max(a_span[0], b_span[0] + offset), min(a_span[1], b_span[1] + offset)
    ea, eb = ([t for t in e if lo <= t <= hi] for e in (ea, eb))
    if len(ea) + len(eb) < 8:
        return None
    hit = sum(any(abs(x - y) <= EDGE_S for y in eb) for x in ea) + sum(any(abs(x - y) <= EDGE_S for y in ea) for x in eb)
    return hit / (len(ea) + len(eb))


def _finely(a_volts, b_volts, offset, dip):
    """``offset`` to a robot loop, from the minute round the deepest dip; as it came when that says nothing."""
    near = lambda pts, off: [(t, v) for t, v in pts if abs(t + off - dip) <= FINE_S / 2]  # noqa: E731
    a, b = _grid(near(a_volts, 0.0), FINE), _grid(near(b_volts, offset), FINE)
    if not a or not b:
        return offset
    k0 = round((b[0] + offset - a[0]) / FINE)
    got = [(c, k) for k in range(k0 - 8, k0 + 9) if (c := _corr(a[1], b[1], -k, FINE)) is not None]
    return a[0] - b[0] + max(got)[1] * FINE if got else offset


def line_up(a_volts, b_volts, a_enabled=None, b_enabled=None):
    """``{"offset", "match"}``: add ``offset`` to B's times to get A's; or ``{"why"}`` when they can't be."""
    a, b = _grid(a_volts), _grid(b_volts)
    if not a or not b:
        return {"why": "no battery voltage to line it up by"}
    (ea, da), (eb, db) = _moments(a, a_enabled), _moments(b, b_enabled)
    tries = {round((x - y - a[0] + b[0]) / STEP) for p, q in ((ea, eb), (da, db)) for x in p for y in q}
    tries.add(round((b[0] - a[0]) / STEP))          # the same clock
    scored = []
    for k in tries:             # B's sample j is A's sample j + k
        c = _corr(a[1], b[1], -k)
        if c is not None:
            scored.append((c, k))
    if not scored:
        return {"why": "they share too little time, or the battery's voltage never moved"}
    # The exact step: the best of its neighbors.
    best = max(scored)
    best = max([best] + [(c, best[1] + d) for d in range(-5, 6) if (c := _corr(a[1], b[1], -(best[1] + d))) is not None])
    other = max((c for c, k in scored if abs(k - best[1]) > 1.0 / STEP), default=-1.0)
    at = a[0] - b[0] + best[1] * STEP
    same = _same_edges(ea, eb, at, (a[0], a[0] + len(a[1]) * STEP), (b[0], b[0] + len(b[1]) * STEP))
    edges = same is not None and same >= SAME_EDGES and best[0] >= EDGE_MATCH
    if best[0] < MIN_MATCH and not edges:
        return {"why": f"its battery voltage doesn't follow this log's (match {max(0.0, best[0]):.0%}): another run's log"}
    if best[0] - other < CLEAR_BY and not edges:
        return {"why": "it matches at more than one place, so the right one can't be told"}
    return {"offset": _finely(a_volts, b_volts, at, da[0]), "match": round(best[0], 3)}


# ---------------------------------------------------------------------------- finding them

def beside(path, ds_files=()):
    """The other logs that may be this match's, nearest in time first: ``{"revlogs", "dslogs"}``."""
    when = os.path.getmtime(path)
    revs = [f for f in glob.glob(os.path.join(glob.escape(os.path.dirname(os.path.abspath(path))), "*.revlog"))
            if os.path.getsize(f) and abs(os.path.getmtime(f) - when) <= WINDOW_S]
    ds = []
    for f in ds_files or ():
        m = _DS_NAME.search(os.path.basename(f))
        if m and f.lower().endswith(".dslog"):
            t = time.mktime(tuple(int(x) for x in m.groups()) + (0, 0, -1))
            if when - WINDOW_S <= t <= when:
                ds.append((abs(when - t), f))
    return {"revlogs": sorted(revs, key=lambda f: abs(os.path.getmtime(f) - when))[:MOST],
            "dslogs": [f for _, f in sorted(ds)[:MOST]]}


def _battery(series):
    return next((series[k] for k in BATTERY if series.get(k)), [])


def _span(series):
    ts = [s[i][0] for s in series.values() if s for i in (0, -1)]
    return (min(ts), max(ts)) if ts else (0.0, 0.0)


# ---------------------------------------------------------------------------- what each one adds

def _fill(series, key, pts, span):
    """Puts ``pts`` under ``key`` when the match log has nothing there; whether it did."""
    if series.get(key):
        return False
    pts = [(t, v) for t, v in pts if span[0] <= t <= span[1]]
    if pts:
        series[key] = pts
    return bool(pts)


def add_revlog(series, log, offset, names):
    """Every SPARK's own readings under its motor's name. ``names``: ``{CAN id: motor}``. Returns the
    motors it added to, and the CAN IDs no motor has."""
    span, got, strangers = _span(series), set(), set()
    for (_bus, cid), s in log.sparks.items():
        m = names.get(cid)
        if not m:
            strangers.add(cid)
            continue
        t0 = [t + offset for t in s.t0]
        had = any(k.startswith(f"{ROW}{m}/") and series[k] for k in series)
        rows = {"BusVolts": s.bus_v, "Amps": s.amps, "AppliedVolts": s.volts(), "TempC": s.temp_c}
        # All four share one set of times: mixing a robot row with a SPARK's would pair the wrong moments.
        if not any(series.get(f"{ROW}{m}/{k}") for k in rows):
            for k, vals in rows.items():
                if _fill(series, f"{ROW}{m}/{k}", list(zip(t0, vals)), span):
                    got.add(m)
        elif _fill(series, f"{ROW}{m}/BusVolts", list(zip(t0, s.bus_v)), span):
            got.add(m)
        if had:
            continue            # the robot's own guard already counted these
        for warning, key in (("HAS_RESET", "Resets"), ("BROWNOUT", "Brownouts")):
            n, seq = 0, [(span[0], 0)]
            for t, kind, name in s.events:
                if kind == "warning" and name == warning:
                    n += 1
                    seq.append((t + offset, n))
            _fill(series, f"{ROW}{m}/{key}", seq, span)
        faults = [(t + offset, f"SPARK fault: {FAULT_WORDS.get(name, name)}") for t, kind, name in s.events if kind == "fault"]
        _fill(series, f"{ROW}{m}/Flags", [(span[0], "")] + faults, span)
    return sorted(got), sorted(strangers)


FAULT_WORDS = {"OTHER": "other", "MOTOR_TYPE": "wrong motor type set", "SENSOR": "its motor's sensor", "CAN": "CAN",
               "TEMPERATURE": "too hot", "DRV": "gate driver (its power stage)", "ESC_EEPROM": "its settings memory",
               "FIRMWARE": "firmware"}


def add_dslog(series, log, offset, period):
    """The Driver Station's PDH channel currents, when the robot logged none. Whether it added any."""
    span, last, pts = _span(series), None, []
    for i, c in enumerate(log.get("pdh_amps") or []):
        if c and c != last:
            t = i * period + offset
            if t < span[0]:         # what the ports read as the match log began (the list holds only changes)
                t, pts = span[0], []
            pts.append((t, list(c)))
            last = c
    if not _fill(series, CHANNELS, pts, span):
        return False
    _fill(series, TOTAL, [(t, sum(c)) for t, c in pts], span)
    return True


def add_all(series, path, names=None, ds_files=(), fill=True):
    """Adds to ``series`` what this match's other logs have. Returns what was used and what wasn't:
    ``{"used": [sentence], "unused": [sentence]}``.

    Decision 427: REV's log, once lined up, also leaves each SPARK's missing frames on the series
    (``series.frames``, :func:`framegaps.measure`, on the match log's clock). Decision 436: the Driver
    Station's log, once lined up, leaves its drops and Wi-Fi numbers (``series.link``, :func:`dslog.link`).
    ``fill=False`` does only those: no readings are added to the series (build quality's own folder read)."""
    from . import dsjoin, dslog, framegaps, revlog

    out = {"used": [], "unused": []}
    volts, on = _battery(series), series.get("/DriverStation/Enabled") or []
    near = beside(path, ds_files)
    if not volts or getattr(series, "simulated", False):
        return out

    def best(files, read, title):
        fits, why = [], None
        for f in files:
            try:
                log, v, e = read(f)
            except Exception as err:  # noqa: BLE001 - a damaged second log never costs the first
                why = why or f"it can't be read ({err})"
                continue
            fit = line_up(volts, v, on, e)
            if "offset" in fit:
                fits.append((fit["match"], f, log, fit["offset"]))
            else:
                why = why or fit["why"]
        if fits:
            return max(fits, key=lambda x: x[0])
        if files:
            out["unused"].append(f"{title} ({os.path.basename(files[0])}): {why}.")
        return None

    def rev(f):
        log = revlog.read(f)
        if log.clock_problem():
            raise ValueError("its clock is broken")
        sparks = sorted(log.sparks.values(), key=lambda s: -len(s.t0))[:4]
        pts = sorted((t, v) for s in sparks for t, v in zip(s.t0, s.bus_v))
        # Four SPARKs' readings in turn: each moment's middle one, so a bad wire doesn't stand for the battery.
        mids = [(pts[k + 1][0], sorted(v for _, v in pts[k:k + 3])[1]) for k in range(len(pts) - 2)] if len(sparks) > 2 else pts
        return log, mids, log.enabled

    def ds(f):
        log, _ = dsjoin.read(f, whole=False)
        return (log, [(i * dslog.PERIOD, v) for i, v in enumerate(log["volts"]) if log["connected"][i]],
                [(i * dslog.PERIOD, v) for i, v in enumerate(log["enabled"])])

    hit = best(near["revlogs"], rev, "REV's own log")
    if hit:
        series.frames = framegaps.measure(hit[2], hit[3], os.path.basename(hit[1]))
    if hit and not fill:
        out["used"].append(f"REV's own log ({os.path.basename(hit[1])}), lined up by the battery's voltage (match {hit[0]:.0%})"
                           ": each SPARK's missing frames")
    elif hit:
        got, strangers = add_revlog(series, hit[2], hit[3], names or {})
        out["used"].append(f"REV's own log ({os.path.basename(hit[1])}), lined up by the battery's voltage (match {hit[0]:.0%})"
                           + (f": each SPARK's own readings for {len(got)} motors" if got else ": the match log already had its readings"))
        if strangers and names:
            out["unused"].append("REV's own log has SPARKs no motor in the code matches: CAN ID "
                                 + ", ".join(str(c) for c in strangers) + ".")
    # Decision 623: a log that carries on from another after a lost link is read as part of it.
    hit = best(list(dict.fromkeys(dsjoin.head(f, links_only=True) for f in near["dslogs"])), ds, "The Driver Station's log")
    if hit:
        series.link = dslog.link(hit[2], hit[3])
        got = fill and add_dslog(series, hit[2], hit[3], dslog.PERIOD)
        out["used"].append(f"The Driver Station's log ({os.path.basename(hit[1])}), lined up by the battery's voltage (match {hit[0]:.0%})"
                           + (": the current on every PDH channel" if got else ""))
    return out


def key(path, ds_files=()):
    """What a kept read depends on besides the match log itself."""
    near = beside(path, ds_files)
    return "|".join(f"{os.path.basename(f)}:{os.path.getsize(f)}" for f in near["revlogs"] + near["dslogs"])


