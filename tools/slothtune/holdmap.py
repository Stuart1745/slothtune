"""The volts that hold a mechanism still, measured on the robot (decision 411, optional deep tuning).

A measuring run (``system_id``) sweeps a pivot or elevator slowly across its travel, once each way at
the same governed speed, then once each way again at twice that. Going toward a larger reading the
motor's volts are the hold there plus what moving costs (friction and back-EMF); coming back they are
the hold less the same. So at each place:

* the average of the two is the volts that hold it still there, whatever shapes them: gravity, a
  spring, a cable's pull, a lift's stages handing the load over;
* half their difference is what moving at that speed costs there. The speed is the same all the way,
  so where that half rises above the rest, something rubs or binds.

:func:`measure` reads that map out of a run. :func:`against` compares it with what the mechanism's
shape predicts (mechshape.py): the same everywhere, off by one factor (the weight, the reach or the
gearing typed), or different in form (something the shape doesn't have). :func:`drag_spots` names the
places it drags. :func:`lift_steps` finds where a lift's holding volts step and checks that against
where its rigging says the load is handed over. :func:`table` makes the table the robot code looks up
from the measurement, with the shape filling in what one run can't see: outside the window it swept,
and where another mechanism stands somewhere else.

Standard library only. Nothing here moves a robot.
"""

from __future__ import annotations

import math

from . import liftrig

SWEEP = 2            # SystemIdProcedure.Stage.SWEEP, as a run's "stage" channel records it
POINTS = 81          # the finest map: this many places across the window
MIN_POINTS = 9
PER_PLACE = 3        # the map is no finer than this many readings a place in its sparsest sweep
MIN_LEG = 10         # a sweep shorter than this many rows is not one
STEADY = 0.25        # a row counts while its speed is within this share of the sweep's (as the robot's own map)
STEADY_ROWS = 5      # ... for this many rows in a row: passing through the speed is not holding it
SETTLE_S = 0.5       # and not in a sweep's first half second, while the governor brings it up to speed
SAME_SPEED = 0.3     # two sweeps pair when their speeds are this close
MIN_COVER = 0.5      # a map of less than this share of the window is not offered
CLOSE_V = 0.15       # measured and predicted within this many volts agree (mechshape.COS_OK_V)
DRAG_V = 0.15        # moving costs this much more than elsewhere: it drags there
SCALE_OK = (0.5, 2.0)  # a factor outside this is not a factor: the shape is describing something else
STEP_TOL_M = 0.04    # a step this close to a handoff is that handoff


def _real(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _median(xs):
    s = sorted(xs)
    return s[len(s) // 2] if len(s) % 2 else 0.5 * (s[len(s) // 2 - 1] + s[len(s) // 2])


def _interp(points, x):
    """Straight-line between ``points`` ([[x, y]], sorted by x), held at the ends."""
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]
    lo, hi = 0, len(points) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if points[mid][0] <= x:
            lo = mid
        else:
            hi = mid
    (x0, y0), (x1, y1) = points[lo], points[hi]
    return y0 if x1 <= x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def _sweeps(stage, pos, vel, volts, t):
    """Each sweep in the run: ``{"dir", "speed", "rows": [(reading, volts)]}``, the rows only where its
    speed was steady: speeding up takes volts of its own (inertia), and it speeds up at one end going
    one way and at the other end coming back, so those rows would not cancel."""
    out, i, m = [], 0, len(stage)
    while i < m:
        if not (_real(stage[i]) and round(stage[i]) == SWEEP):
            i += 1
            continue
        j = i
        while j < m and _real(stage[j]) and round(stage[j]) == SWEEP:
            j += 1
        rows = [(pos[k], vel[k], volts[k], t[k] - t[i]) for k in range(i, j) if _real(pos[k]) and _real(vel[k]) and _real(volts[k])]
        i = j
        if len(rows) < MIN_LEG or rows[-1][0] == rows[0][0]:
            continue
        d = 1.0 if rows[-1][0] > rows[0][0] else -1.0
        speed = _median([d * v for _, v, _, _ in rows])
        if speed <= 0:
            continue
        steady, held = [], 0
        for p, v, u, age in rows:
            held = held + 1 if abs(d * v - speed) <= STEADY * speed else 0
            if held >= STEADY_ROWS and age >= SETTLE_S:
                steady.append((p, u))
        if len(steady) >= MIN_LEG:
            out.append({"dir": d, "speed": speed, "rows": steady})
    return out


def _line(rows, lo, gap, n):
    """One sweep as a line to read volts off at any place: each bin's own average place and volts,
    in order. (A bin's rows rarely sit evenly about its middle, and the two ways' rows never sit at the
    same places: averaging volts by bin alone skews a hold that changes across the bin.)"""
    total = {}
    for p, u in rows:
        k = int(round((p - lo) / gap))
        if 0 <= k < n:
            t = total.setdefault(k, [0.0, 0.0, 0])
            t[0] += p
            t[1] += u
            t[2] += 1
    return sorted([sp / c, su / c] for sp, su, c in total.values())


def _at(line, x, gap):
    """The line's volts at ``x``: None outside it, or across a stretch the sweep has no rows in."""
    if len(line) < 2 or not line[0][0] - 1e-9 <= x <= line[-1][0] + 1e-9:
        return None
    k = next((i for i in range(1, len(line)) if line[i][0] >= x), len(line) - 1)
    if line[k][0] - line[k - 1][0] > 2.5 * gap:
        return None
    return _interp(line[k - 1:k + 1], x)


def measure(doc, n=None):
    """The holding volts across a mechanism's window, from a measuring run's sweeps.

    ``{"ok": True, "unit": "V", "from", "to", "points": [[reading, volts]], "drag": [[reading, volts]],
    "moving_v", "noise_v", "pairs", "volts": "applied" | "asked", "cover", "others"}``: ``points`` the
    volts that hold it still at each place it swept both ways; ``drag`` how much more than usual moving
    cost there; ``moving_v`` the usual cost at the slow sweeps' speed; ``noise_v`` how far apart the slow
    and the fast sweeps' answers were (None with one pair); ``others`` where the other mechanisms stood,
    when the run recorded it. ``{"ok": False, "why"}`` when the run can't give one.
    """
    ch = (doc or {}).get("channels") or {}
    meta = (doc or {}).get("meta") or {}
    stage, pos, vel = ch.get("stage") or [], ch.get("pos") or [], ch.get("vel") or []
    m = min(len(stage), len(pos), len(vel))
    applied = (ch.get("volts0") or [])[:m]
    use_applied = m > 0 and len(applied) == m and sum(1 for v in applied if _real(v)) >= 0.9 * m
    volts = applied if use_applied else (ch.get("cmd") or [])[:m]
    if m < 4 * MIN_LEG or len(volts) < m:
        return {"ok": False, "why": "The run is too short to read a sweep from."}
    # The clock: the run's own, or a 20 ms step a loop (the simulator's physics, and a run without one).
    t = ch.get("t") or []
    if (doc or {}).get("env") == "SIM" or len(t) < m or not all(_real(x) for x in t[:m]):
        loops = ch.get("loop") or []
        t = [x * 0.02 for x in loops[:m]] if len(loops) >= m and all(_real(x) for x in loops[:m]) else [k * 0.02 for k in range(m)]
    sweeps = _sweeps(stage[:m], pos, vel, volts, t)
    pairs, i = [], 0
    while i + 1 < len(sweeps):
        a, b = sweeps[i], sweeps[i + 1]
        if a["dir"] != b["dir"] and abs(a["speed"] - b["speed"]) <= SAME_SPEED * max(a["speed"], b["speed"]):
            pairs.append((a, b) if a["dir"] > 0 else (b, a))
            i += 2
        else:
            i += 1
    if not pairs:
        return {"ok": False, "why": "It has no two slow sweeps, one each way: the run stopped before its sweeps were done."}
    every = [p for pr in pairs for s in pr for p, _ in s["rows"]]
    lo, hi = meta.get("lo"), meta.get("hi")
    if not (_real(lo) and _real(hi) and hi > lo):
        lo, hi = min(every), max(every)
    if hi <= lo:
        return {"ok": False, "why": "It didn't move in its sweeps."}
    if n is None:
        n = min(len(s["rows"]) for pr in pairs for s in pr) // PER_PLACE + 1
    n = max(MIN_POINTS, min(POINTS, int(n)))
    gap = (hi - lo) / (n - 1)
    holds, halves = [], []
    for up, down in pairs:
        ways = [_line(s["rows"], lo, gap, n) for s in (up, down)]
        hold, half = [None] * n, [None] * n
        for k in range(n):
            u, d = (_at(w, lo + gap * k, gap) for w in ways)
            if u is not None and d is not None:
                hold[k], half[k] = 0.5 * (u + d), 0.5 * (u - d)
        holds.append(hold)
        halves.append(half)
    usual = [_median([h for h in half if h is not None] or [0.0]) for half in halves]
    points, drag, apart = [], [], []
    for k in range(n):
        got = [(h[k], f[k] - usual[j]) for j, (h, f) in enumerate(zip(holds, halves)) if h[k] is not None]
        if not got:
            continue
        r = lo + (hi - lo) * k / (n - 1)
        points.append([r, sum(g[0] for g in got) / len(got)])
        drag.append([r, sum(g[1] for g in got) / len(got)])
        if len(got) > 1:
            apart.append(0.5 * (max(g[0] for g in got) - min(g[0] for g in got)))
    cover = len(points) / n
    if cover < MIN_COVER or len(points) < MIN_POINTS:
        return {"ok": False, "why": "Its sweeps crossed too little of its travel both ways to draw a map."}
    others = {}
    for name, where in ((doc or {}).get("others") or {}).items():
        seen = [v for v in (where if isinstance(where, (list, tuple)) else [where]) if _real(v)]
        if seen:
            others[name] = sum(seen) / len(seen)
    return {"ok": True, "unit": "V", "from": lo, "to": hi, "points": points, "drag": drag,
            "moving_v": usual[0], "noise_v": _median(apart) if apart else None, "pairs": len(pairs),
            "volts": "applied" if use_applied else "asked", "cover": cover, "others": others}


def _tol(measured):
    return max(CLOSE_V, 3.0 * (measured.get("noise_v") or 0.0))


def against(measured, predict):
    """The measured map beside a prediction (``predict(reading)`` in volts, None where it has none):
    ``{"verdict", "scale", "offset", "miss", "miss_at", "scaled_miss", "scaled_at", "offset_miss", "tol"}``
    or None with too little to compare.

    ``verdict``: ``"match"`` (within ``tol`` everywhere); ``"scale"`` (one factor, ``scale``, brings it
    within ``tol``: the form is right and a size is off); ``"offset"`` (the same number of volts more,
    or less, everywhere, ``offset``, does: a constant push the prediction lacks, or a weight that rides
    the whole way); ``"form"`` (neither does: something shapes the hold that the prediction doesn't
    have); ``"far"`` (the factor is outside :data:`SCALE_OK` and no offset explains it: the prediction is
    describing something else). When a factor and an offset both do, the closer one is named.
    """
    pts = measured["points"]
    gap = _median([b[0] - a[0] for a, b in zip(pts, pts[1:])]) if len(pts) > 1 else 0.0
    rows = []
    for r, v in pts:
        p = predict(r)
        if not _real(p):
            continue
        # The map reads each place from the rows about it, so a step the prediction has (a lift's
        # handoff) is smeared across a place either side: there, anything between the prediction's
        # values a place away is no miss.
        near = [q for q in (predict(r - gap), p, predict(r + gap)) if _real(q)]
        rows.append((r, v, p, min(near), max(near)))
    if len(rows) < MIN_POINTS:
        return None

    def off(v, a, b, k=1.0):
        a, b = sorted((k * a, k * b))
        return 0.0 if a <= v <= b else min(abs(v - a), abs(v - b))
    tol = _tol(measured)
    den = sum(p * p for _, _, p, _, _ in rows)
    scale = sum(v * p for _, v, p, _, _ in rows) / den if den > 1e-4 * len(rows) else None
    miss_at, miss = max(((r, off(v, a, b)) for r, v, _, a, b in rows), key=lambda x: x[1])
    offset = sum(v - p for _, v, p, _, _ in rows) / len(rows)
    out = {"scale": scale, "offset": offset, "miss": miss, "miss_at": miss_at, "scaled_miss": None, "scaled_at": None,
           "offset_miss": max(off(v - offset, a, b) for _, v, _, a, b in rows), "tol": tol}
    if miss <= tol:
        return dict(out, verdict="match")
    factor = scale is not None and SCALE_OK[0] <= scale <= SCALE_OK[1]
    if factor:
        out["scaled_at"], out["scaled_miss"] = max(((r, off(v, a, b, scale)) for r, v, _, a, b in rows), key=lambda x: x[1])
    by_factor = factor and out["scaled_miss"] <= tol
    by_offset = out["offset_miss"] <= tol
    if by_factor and (not by_offset or out["scaled_miss"] <= out["offset_miss"]):
        return dict(out, verdict="scale")
    if by_offset:
        return dict(out, verdict="offset")
    return dict(out, verdict="form" if factor or scale is None else "far")


def drag_spots(measured):
    """Where moving cost more than it did elsewhere: ``[{"from", "to", "extra"}]``, a stretch of at
    least two places where the cost stood above the rest by :data:`DRAG_V` (or three times the map's
    own scatter, if that is more)."""
    bar = max(DRAG_V, 3.0 * (measured.get("noise_v") or 0.0))
    out, run = [], []
    for r, extra in list(measured.get("drag") or []) + [[None, None]]:
        if extra is not None and extra > bar:
            run.append((r, extra))
            continue
        if len(run) >= 2:
            out.append({"from": run[0][0], "to": run[-1][0], "extra": max(e for _, e in run)})
        run = []
    return out


def lift_steps(measured, lift, per_m, zero):
    """A lift's measured map read for where its holding volts step, beside where its rigging says the
    load is handed over. ``lift`` is its :class:`liftrig.Lift`, ``per_m`` its readings per meter and
    ``zero`` its reading at the bottom. ``{"steps": [{"at", "from", "to"}], "pairs": [{"predicted",
    "found", "off"}], "extra": [...], "ok"}``, every place in the lift's own readings."""
    found = liftrig.detect_steps(measured["points"])
    in_m = [dict(s, at=(s["at"] - zero) / per_m) for s in found["steps"]]
    lo, hi = (measured["from"] - zero) / per_m, (measured["to"] - zero) / per_m
    got = liftrig.match_phases(lift, in_m, STEP_TOL_M)
    back = lambda h: None if h is None else zero + h * per_m   # noqa: E731
    # A handoff outside the window the run swept can't be found: it isn't one that is missing.
    pairs = [{"predicted": back(p["predicted"]), "found": back(p["found"]),
              "off": None if p["off_m"] is None else p["off_m"] * per_m}
             for p in got["pairs"] if min(lo, hi) <= p["predicted"] <= max(lo, hi)]
    extra = [dict(s, at=back(s["at"])) for s in got["extra"]]
    return {"steps": found["steps"], "pairs": pairs, "extra": extra,
            "ok": all(p["found"] is not None for p in pairs) and not extra}


def table(measured, predicted=None, other=None, n=33):
    """The holding-volts table the robot code looks up (slothtune.json ``"gravity"``), from the
    measurement.

    Without ``predicted`` (no shape, or no motor and gearing typed): the measured map alone, over the
    window the run swept, held at its ends beyond it. With ``predicted`` (:func:`mechshape.hold_table`'s
    table, and ``other`` the reading of the mechanism its rows are for, as the run had it): the shape's
    table, scaled by the one factor that fits the measurement best (or left as it is, when the same
    volts more everywhere fits better), plus what the shape still misses at each place. Where the run swept, with the other mechanism where it stood, that is the measurement
    itself; beyond the window and in the other rows it is the shape, corrected by what was learned.
    ``"source": "measured"`` marks it; ``"scale"`` is the factor used.
    """
    pts = measured["points"]
    if not predicted:
        lo, hi = pts[0][0], pts[-1][0]
        return {"unit": "V", "from": float(f"{lo:.6g}"), "to": float(f"{hi:.6g}"),
                "volts": [round(_interp(pts, lo + (hi - lo) * k / (n - 1)), 4) for k in range(n)], "source": "measured"}
    from . import mechshape
    look = lambda r: mechshape.table_volts(predicted, r, other)   # noqa: E731
    fit = against(measured, look)
    # A constant offset is carried past the window as it is (what is left over is held at its ends);
    # a factor is only used when it is one.
    scale = (fit["scale"] if fit and fit["verdict"] != "offset" and fit["scale"] is not None
             and SCALE_OK[0] <= fit["scale"] <= SCALE_OK[1] else 1.0)
    left = [[r, v - scale * look(r)] for r, v in pts]
    lo, hi = predicted["from"], predicted["to"]

    def fixed(row):
        return [round(scale * v + _interp(left, lo + (hi - lo) * k / (len(row) - 1)), 4) for k, v in enumerate(row)]
    out = dict(predicted)
    out["volts"] = [fixed(r) for r in predicted["volts"]] if "with" in predicted else fixed(predicted["volts"])
    out.update(source="measured", scale=round(scale, 4))
    return out
