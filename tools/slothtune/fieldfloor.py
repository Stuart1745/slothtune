"""Decision 311: the floor where the team calibrates at a venue - the carpet, bumps and slope.

Stuart 12-11: "we may be put on one side or the other ... also we may be put on the top or bottom so
4 possible locations for field calibration. when we are there we also need to tune for carpet drift
or bumps or bowling in the field and lighting in the arena."

The robot drives the accuracy maneuver OB_same_straight10ft (10 ft out and 10 ft back along the same
line, each leg on its own odometry), once along the field and once across it, while the laptop
records its odometry, the vision pose and the gyro's roll and pitch. Stopped at each end, the vision
pose is the ruler:

* carpet: how far the robot really went each way for the same wheel turns. Carpet has a nap (its
  fibers lean one way): wheels grip and slip differently with it and against it, so one way goes
  farther than the other. Both ways short (or long) by the same amount is the wheel size on this
  carpet instead.
* drift: how far it slid sideways on a leg that should be straight.
* bumps and slope: its tilt while it drove, against its tilt standing at the start. A step of a
  degree or more in a fraction of a second is a bump (a carpet seam, a cable cover, a tape edge); a
  steady lean is the floor sloping (a field laid on an uneven floor bows: it dips in places).

Meters, seconds and degrees in; the words say ft, in and deg.
"""

from __future__ import annotations

import math

MANEUVER = "OB_same_straight10ft"
FT, IN = 0.3048, 0.0254
STILL_MPS = 0.03        # slower than this, the robot is standing...
STILL_S = 0.4           # ...for at least this long
MIN_LEG_M = 1.0         # a stop-to-stop move shorter than this isn't a leg
MIN_VISION = 3          # vision poses a stop needs to be a ruler
CARPET_PCT = 1.0        # one way against the other: more than this is the nap
WHEEL_PCT = 1.0         # both ways off by more than this: the wheel size on this carpet
SIDE_IN = 1.0           # sideways on a 10 ft leg
BUMP_DEG = 1.0          # a tilt step this big...
BUMP_S = 0.3            # ...this fast, and back within
BUMP_BACK_S = 0.6       # this long: a bump passes, a slope stays
SLOPE_DEG = 1.0         # a steady lean
AXES = {"along": "along the field", "across": "across the field"}


def _median(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return None
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def _wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


def still_windows(samples):
    """``(first, last)`` sample indexes of each time the robot stood still for STILL_S or longer."""
    out, start = [], None
    for i in range(1, len(samples) + 1):
        moving = True
        if i < len(samples):
            a, b = samples[i - 1], samples[i]
            dt = b["t"] - a["t"]
            if dt > 0:
                moving = math.hypot(b["pose"][0] - a["pose"][0], b["pose"][1] - a["pose"][1]) / dt > STILL_MPS
        if not moving and start is None:
            start = i - 1
        if (moving or i == len(samples)) and start is not None:
            end = i - 1 if moving else i - 1
            if samples[end]["t"] - samples[start]["t"] >= STILL_S:
                out.append((start, end))
            start = None
    return out


def stop(samples, w):
    """Where the robot stood in window ``w``: its odometry and, with enough of them, its vision pose."""
    s = samples[w[0]:w[1] + 1]
    odo = [_median([p["pose"][k] for p in s]) for k in range(3)]
    vis = [p["vision"] for p in s if p.get("vision") and len(p["vision"]) >= 3]
    v = [_median([p[k] for p in vis]) for k in range(3)] if len(vis) >= MIN_VISION else None
    return {"odo": odo, "vision": v, "t": s[0]["t"]}


def direction(dx, dy):
    """Which way on the field a move went, as the map draws it: red to the right, the top up."""
    a = math.degrees(math.atan2(dy, dx))
    if -45 <= a <= 45:
        return "toward red"
    if a >= 135 or a <= -135:
        return "toward blue"
    return "toward the top" if a > 0 else "toward the bottom"


def legs(samples):
    """Each stop-to-stop move: how far the wheels said, how far the vision pose saw it go, and how far
    it slid sideways."""
    stops = [stop(samples, w) for w in still_windows(samples)]
    out = []
    for a, b in zip(stops, stops[1:]):
        ox, oy = b["odo"][0] - a["odo"][0], b["odo"][1] - a["odo"][1]
        odo_m = math.hypot(ox, oy)
        if odo_m < MIN_LEG_M:
            continue
        leg = {"odo_m": round(odo_m, 4), "true_m": None, "pct": None, "side_m": None,
               "t0": a["t"], "t1": b["t"], "dir": None}
        if a["vision"] and b["vision"]:
            # The odometry's frame turned to the field's: the two headings, standing at the start.
            r = math.radians(_wrap(a["vision"][2] - a["odo"][2]))
            fx, fy = ox * math.cos(r) - oy * math.sin(r), ox * math.sin(r) + oy * math.cos(r)
            vx, vy = b["vision"][0] - a["vision"][0], b["vision"][1] - a["vision"][1]
            true_m = math.hypot(vx, vy)
            ux, uy = fx / odo_m, fy / odo_m
            leg.update(true_m=round(true_m, 4), pct=round(100.0 * (true_m - odo_m) / odo_m, 2),
                       side_m=round(ux * vy - uy * vx, 4), dir=direction(vx, vy))
        else:
            leg["dir"] = None
        out.append(leg)
    return out


def tilt(samples):
    """Bumps and slope while it moved, against its tilt standing at the start (a gyro is rarely
    mounted dead level). ``roll``/``pitch`` in degrees; samples without them are skipped."""
    pts = [p for p in samples if p.get("roll") is not None and p.get("pitch") is not None]
    ws = still_windows(pts)
    if not pts or not ws:
        return {"ok": False, "bumps": [], "slope_deg": None, "max_deg": None}
    s0 = pts[ws[0][0]:ws[0][1] + 1]
    r0, p0 = _median([p["roll"] for p in s0]), _median([p["pitch"] for p in s0])
    still = set()
    for a, b in ws:
        still.update(range(a, b + 1))
    moving = [i for i in range(len(pts)) if i not in still]
    lean = [math.hypot(pts[i]["roll"] - r0, pts[i]["pitch"] - p0) for i in range(len(pts))]
    # How far along the drive each sample is: odometry distance from the start, summed.
    along, d = [0.0], 0.0
    for a, b in zip(pts, pts[1:]):
        d += math.hypot(b["pose"][0] - a["pose"][0], b["pose"][1] - a["pose"][1])
        along.append(d)
    bumps, skip_until = [], -1.0
    for i in moving:
        if pts[i]["t"] < skip_until:
            continue
        j = i + 1
        while j < len(pts) and pts[j]["t"] - pts[i]["t"] <= BUMP_S:
            back = any(abs(lean[m] - lean[i]) < BUMP_DEG / 2 for m in range(j, len(pts))
                       if pts[m]["t"] - pts[j]["t"] <= BUMP_BACK_S)
            if abs(lean[j] - lean[i]) >= BUMP_DEG and back:
                bumps.append({"at_m": round(along[j], 3), "deg": round(abs(lean[j] - lean[i]), 1), "t": pts[j]["t"]})
                skip_until = pts[j]["t"] + 0.5
                break
            j += 1
    # The steady lean: where it stood at each stop after the first (a bump passes; a slope stays).
    stops = [_median([lean[k] for k in range(a, b + 1)]) for a, b in ws[1:]]
    slope = max(stops) if stops else None
    return {"ok": True, "bumps": bumps, "slope_deg": None if slope is None else round(slope, 1),
            "max_deg": round(max(lean[i] for i in moving), 1) if moving else 0.0}


def analyze(samples, axis="along"):
    """One floor run: its legs, bumps and slope, and what they mean."""
    return _judge(legs(samples), tilt(samples), axis)


def combine(reps):
    """Decision 395 (Stuart 12-24): several drives of one axis (:func:`analyze`'s reports, oldest first) as one:
    each way's numbers averaged, with ``passes`` and ``spread`` ({"gap": %, way: {"pct", "side_m"}}, the
    largest less the smallest). Nothing smaller than that spread is called out or corrected. A drive
    that ended early or saw no tags adds nothing but its own words."""
    good = [r for r in reps if any(g.get("pct") is not None for g in r.get("legs") or [])]
    if not good:
        return dict(reps[-1], passes=0) if reps else None
    last = good[-1]
    by = {}
    for r in good:
        for g in r["legs"]:
            if g.get("pct") is not None:
                by.setdefault(g["dir"], []).append(g)
    wide = lambda v: max(v) - min(v)  # noqa: E731
    spread = {d: {"pct": round(wide([g["pct"] for g in gs]), 2), "side_m": round(wide([g["side_m"] for g in gs]), 4)}
              for d, gs in by.items()}
    gaps = [(a["pct"] - b["pct"]) * (1 if a["dir"] < b["dir"] else -1) for r in good
            for a, b in [[g for g in r["legs"] if g.get("pct") is not None][:2]] if a["dir"] != b["dir"]] if all(
        len([g for g in r["legs"] if g.get("pct") is not None]) >= 2 for r in good) else []
    spread["gap"] = round(wide(gaps), 2) if gaps else 0.0
    L = []
    for g in last["legs"]:
        gs = by.get(g["dir"]) if g.get("pct") is not None else None
        if gs:
            pct = sum(x["pct"] for x in gs) / len(gs)
            g = dict(g, pct=round(pct, 2), true_m=round(g["odo_m"] * (1 + pct / 100), 4),
                     side_m=round(sum(x["side_m"] for x in gs) / len(gs), 4))
        L.append(g)
    T = {"ok": last.get("slope_deg") is not None or bool(last.get("bumps")) or last.get("max_tilt_deg") is not None,
         "bumps": last.get("bumps") or [], "slope_deg": last.get("slope_deg"), "max_deg": last.get("max_tilt_deg")}
    out = dict(last, **_judge(L, T, last["axis"], spread, len(good)), passes=len(good), spread=spread)
    if reps[-1] is not last:
        out["findings"] = out["findings"] + list(reps[-1].get("findings") or [])
    return out


def _judge(L, T, axis, spread=None, passes=None):
    """What one axis's legs and tilt mean, or several passes' averages (``spread``: how far they differed)."""
    finds = []
    spread = spread or {}
    seen = [g for g in L if g["pct"] is not None]
    if not L:
        finds.append(("warn", "No legs to judge: the robot didn't drive 10 ft and stop. Run it again with the deadman held."))
    elif not seen:
        finds.append(("warn", "No vision pose at the stops, so no ruler for the carpet: face the robot so its camera sees "
                              "tags at both ends, or measure it with a tape (Calibrate: Accuracy)."))
    if len(seen) >= 2:
        a, b = seen[0], seen[1]
        gap = a["pct"] - b["pct"]
        mean = (a["pct"] + b["pct"]) / 2
        fast, slow = (a, b) if gap > 0 else (b, a)
        if CARPET_PCT < abs(gap) <= spread.get("gap", 0.0):
            finds.append(("info", f"One way went {abs(gap):.1f}% farther than the other, but the passes differ by "
                                  f"{spread['gap']:.1f}% themselves: no nap shown. Drive it again."))
        elif abs(gap) > CARPET_PCT:
            over = abs(gap) / 100 * 10 * 12
            finds.append(("warn", f"The carpet's nap: for the same wheel turns the robot goes {abs(gap):.1f}% farther "
                                  f"{fast['dir']} than {slow['dir']}. A 10 ft auto path {fast['dir']} ends about "
                                  f"{over:.1f} in past one {slow['dir']}. Correct for this carpet (below) and the robot corrects its "
                                  "odometry for it; still test autos in the direction you'll run them."))
        if abs(mean) > WHEEL_PCT:
            finds.append(("warn", f"Both ways the robot really went {abs(mean):.1f}% {'farther' if mean > 0 else 'less'} than its "
                                  "wheels said: the wheels are effectively a different size on this carpet. Measure the wheel "
                                  "size here (Calibrate: Wheel size)."))
    elif len(seen) == 1:
        g = seen[0]
        if abs(g["pct"]) > WHEEL_PCT:
            finds.append(("warn", f"{g['dir'].capitalize()}, the robot really went {abs(g['pct']):.1f}% "
                                  f"{'farther' if g['pct'] > 0 else 'less'} than its wheels said."))
    for g in seen:
        side_in = abs(g["side_m"]) / IN * (10 * FT / max(g["odo_m"], 1e-6))
        if side_in > SIDE_IN and abs(g["side_m"]) > spread.get(g["dir"], {}).get("side_m", 0.0):
            finds.append(("warn", f"Driving {g['dir']} it slid {side_in:.1f} in sideways over 10 ft: the carpet pulls it. "
                                  "Heading correction holds the way it faces, not where it goes: correct for this carpet (below), and "
                                  "let vision correct the rest."))
    if T["ok"]:
        for b in T["bumps"]:
            finds.append(("info", f"A bump {b['at_m'] / FT:.1f} ft along the drive: the robot tipped {b['deg']}° in under "
                                  f"{BUMP_S} s (a carpet seam, a cable cover, a tape edge). The odometry can skip there; "
                                  "the vision pose puts it right."))
        if T["slope_deg"] is not None and T["slope_deg"] >= SLOPE_DEG:
            finds.append(("warn", f"The floor slopes here: standing still, the robot leans {T['slope_deg']}° more than it did "
                                  "at the start. Stopped on it, a robot in coast mode can creep: keep the drive motors in brake. "
                                  "A gyro auto-balance reads the slope too."))
    else:
        finds.append(("info", "No roll or pitch from the gyro: bumps and slope couldn't be checked."))
    if passes == 1 and seen:
        finds.append(("info", "One pass so far: drive it once more. Two show how much passes differ, and only a "
                              "difference bigger than that is corrected."))
    ok = bool(seen) and not any(lvl == "warn" for lvl, _ in finds)
    if ok:
        finds.insert(0, ("ok", "This floor is fair: within 1% both ways, under 1 in sideways over 10 ft, no slope over 1°."))
    return {"ok": ok if seen else None, "axis": axis, "axis_words": AXES.get(axis, axis),
            "legs": [dict(g, odo_ft=round(g["odo_m"] / FT, 2),
                          true_ft=None if g["true_m"] is None else round(g["true_m"] / FT, 2),
                          side_in=None if g["side_m"] is None else round(g["side_m"] / IN, 1)) for g in L],
            "bumps": T["bumps"], "slope_deg": T["slope_deg"], "max_tilt_deg": T["max_deg"],
            "findings": [{"level": lvl, "text": t} for lvl, t in finds]}


# ---------------------------------------------------------------------------- decision 311a: the correction

# Stuart 12-11 (311a): "yes that would be nice" - the robot corrects its odometry for this carpet.
DIRS = {"toward red": "xPlus", "toward blue": "xMinus", "toward the top": "yPlus", "toward the bottom": "yMinus"}
MAX_SCALE = 0.05    # more than 5% one way is not a carpet's nap: a wheel, a module or the vision
MAX_DRIFT = 0.03    # more than 3 in sideways per 100 in: the steering, not the carpet


OTHER_WAY = {"xPlus": "xMinus", "xMinus": "xPlus", "yPlus": "yMinus", "yMinus": "yPlus"}


def correction(runs, frame="corner"):
    """What the robot's library applies to its odometry on this carpet, from the floor drives:
    ``{"dirs": {key: {"scale", "drift"}}, "words": [...], "refused": [...]}``, or None with nothing
    to correct.

    For each way the robot drove (``xPlus`` toward red, ``xMinus`` toward blue, ``yPlus`` toward the
    top, ``yMinus`` toward the bottom; the field's own axes, blue in the corner):

    * ``scale``: how far it really goes for each meter its wheels say, the carpet's nap only. The
      two ways of one drive are set about their mean, so a wheel size that is off both ways stays
      the Wheel size calibration's to fix, and isn't fixed twice.
    * ``drift``: how far it really slides to its left for each meter driven (right is negative).

    Only what the floor check called out is corrected: a nap over 1% between the two ways, a slide
    over 1 in per 10 ft, each bigger than the passes differ from one another (:func:`combine`), and only
    after two passes. ``frame`` (decision 388): the robot's; in 2027's its x and y point the other way,
    so the keys are swapped. Anything bigger than a carpet does is refused and said."""
    dirs, words, refused = {}, [], []
    for run in runs or []:
        seen = [g for g in run.get("legs") or [] if g.get("pct") is not None and g.get("dir") in DIRS]
        if not seen:
            continue
        mean = sum(g["pct"] for g in seen) / len(seen) if len(seen) >= 2 else None
        spread = run.get("spread") or {}
        once = run.get("passes") == 1
        nap = mean is not None and abs(seen[0]["pct"] - seen[1]["pct"]) > max(CARPET_PCT, spread.get("gap", 0.0))
        for g in seen:
            key = DIRS[g["dir"]]
            scale = 1 + (g["pct"] - mean) / 100 if nap else 1.0
            drift = g["side_m"] / g["odo_m"] if g.get("side_m") is not None and g.get("odo_m") else 0.0
            if abs(drift) * 10 * FT / IN <= SIDE_IN or abs(g["side_m"]) <= spread.get(g["dir"], {}).get("side_m", 0.0):
                drift = 0.0
            if abs(scale - 1) > MAX_SCALE:
                refused.append(f"{g['dir'].capitalize()}: {abs(scale - 1) * 100:.1f}% is more than a carpet's nap does. "
                               "Check the wheels and the modules, and that the camera saw tags at both stops.")
                scale = 1.0
            if abs(drift) > MAX_DRIFT:
                refused.append(f"{g['dir'].capitalize()}: {abs(drift) * 10 * FT / IN:.1f} in sideways per 10 ft is "
                               "more than a carpet pulls. Check the steering's offsets (Calibrate: Straight line).")
                drift = 0.0
            if scale == 1.0 and drift == 0.0:
                continue
            if once:
                need = f"Drive {run.get('axis_words') or 'this way'} once more: a correction needs two passes that agree."
                if need not in refused:
                    refused.append(need)
                continue
            dirs[key] = {"scale": round(scale, 4), "drift": round(drift, 4)}
            bits = []
            if scale != 1.0:
                bits.append(f"{'adds' if scale > 1 else 'takes off'} {abs(scale - 1) * 100:.1f}% of the distance")
            if drift:
                bits.append(f"{abs(drift) * 10 * FT / IN:.1f} in to the {'left' if drift > 0 else 'right'} per 10 ft")
            words.append(f"Driving {g['dir']}: {' and '.join(bits)}.")
    if not dirs and not refused:
        return None
    if frame == "center":
        dirs = {OTHER_WAY[k]: v for k, v in dirs.items()}
    return {"dirs": dirs, "words": words, "refused": refused}
