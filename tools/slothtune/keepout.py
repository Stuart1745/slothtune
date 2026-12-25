"""Where an arm may be: keep-out zones, the limits they give, and a clear way between two poses.

Decision 410. An arm (one joint, a shoulder and an elbow, or an arm riding an elevator) can reach places
it must never be: under the floor, into the robot's own frame and bumpers, through an elevator tower,
past the reach or the height that is allowed. A minimum and a maximum typed in for each joint cannot say
that, because with two joints the safe range of one depends on where the other is. So the team draws the
places to stay out of as zones in the robot's side view, and this module turns that drawing into numbers:

* which joint readings keep every part of the mechanism clear of every zone,
* the plain minimum and maximum for each joint that are safe in any combination,
* how one joint's limits move with the other joint,
* whether a move between two poses stays clear, and a route for when the straight move does not.

The side view has x forward and z up, in meters. This module never works out where the mechanism is: the
caller passes ``body(q)``, which returns its shape at the joint readings ``q`` (a tuple, radians or
meters) as a list of parts ``{"name", "a": (x, z), "b": (x, z), "r"}``. A part is every point within
``r`` of the line from a to b. ``body(q)`` returns ``None`` for a pose the mechanism cannot take (a
linkage that cannot assemble), and that pose is reported as blocked by ``"unreachable"``.

Zones are plain dicts (see ``normalize_zone``), and everything in and out is plain data, ready for JSON.
A map is a grid of samples: something thinner than the spacing of the grid can fall between two samples,
so give a zone a margin instead of drawing it thin.
"""

import heapq
import math
from itertools import groupby

UNREACHABLE = "unreachable"   # what blocks a pose the mechanism cannot take at all
_TINY = 1e-9                  # a polygon that is only just crossed still counts as entered


def _num(value, what, none_ok=False):
    if value is None and none_ok:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{what} must be a number, not {value!r}.")
    return float(value)


def normalize_zone(zone):
    """A checked copy of one zone with every optional setting filled in; ``ValueError`` says what to fix.

    ``{"name", "kind": "box", "x": (x0, x1), "z": (z0, z1)}`` is a rectangle to stay out of (``None`` for a
    bound: no limit that way); ``{"name", "kind": "poly", "points": [(x, z), ...]}`` a polygon whose edges do
    not cross. Optional: ``"margin"`` (meters kept around it), ``"parts"`` (the only parts it applies to)
    and ``"except"`` (parts that may enter it).
    """
    if not isinstance(zone, dict):
        raise ValueError(f"A zone must be a dict with a name and a kind, not {zone!r}.")
    out = dict(zone)                       # anything else the caller keeps on a zone (a color) stays
    name = zone.get("name") or "zone"
    if not isinstance(name, str):
        raise ValueError(f"A zone's name must be text, not {name!r}.")
    who = f'Zone "{name}"'
    if zone.get("kind") == "box":
        for axis in ("x", "z"):
            pair = (None, None) if zone.get(axis) is None else zone[axis]
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError(f'{who}: "{axis}" must be two numbers, low then high; use None for no limit that way.')
            lo, hi = (_num(v, f'{who}: each end of "{axis}"', True) for v in pair)
            if lo is not None and hi is not None and lo > hi:
                raise ValueError(f'{who}: "{axis}" is ({lo:g}, {hi:g}); put the smaller number first.')
            out[axis] = (lo, hi)
        if all(v is None for v in out["x"] + out["z"]):
            raise ValueError(f"{who} has no limit on any side, so it would cover everything; give it at least one.")
    elif zone.get("kind") == "poly":
        pts = zone.get("points")
        if (not isinstance(pts, (list, tuple)) or len(pts) < 3
                or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in pts)):
            raise ValueError(f'{who}: a "poly" zone needs "points", a list of 3 or more (x, z) corners.')
        pts = [(_num(p[0], f"{who}: a corner's x"), _num(p[1], f"{who}: a corner's z")) for p in pts]
        if len(pts) > 3 and pts[0] == pts[-1]:
            pts.pop()                      # drawn closed: the last corner repeats the first
        if abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1]))) < 1e-12:
            raise ValueError(f"{who}: its corners are all in one line, so it has no inside; move one.")
        out["points"] = pts
    else:
        raise ValueError(f'{who}: "kind" must be "box" or "poly", not {zone.get("kind")!r}.')
    margin = _num(0.0 if zone.get("margin") is None else zone["margin"], f'{who}: "margin"')
    if margin < 0:
        raise ValueError(f'{who}: "margin" is {margin:g}; it must be zero or more meters.')
    for key in ("parts", "except"):
        names = [zone[key]] if isinstance(zone.get(key), str) else zone.get(key)
        if names is not None and not (isinstance(names, (list, tuple)) and all(isinstance(n, str) for n in names)):
            raise ValueError(f'{who}: "{key}" must be a list of part names, not {names!r}.')
        out[key] = list(names) if names is not None else (None if key == "parts" else [])
    out.update(name=name, margin=margin)
    return out


def standard_zones(frame_front, frame_back, frame_top, reach_front=None, reach_back=None, height=None,
                   floor=True, bumper=0.0):
    """The usual zones for a robot: ``"floor"``, ``"frame"``, ``"reach front"``, ``"reach back"``, ``"height"``.

    The frame runs ``frame_back`` behind x = 0 and ``frame_front`` ahead of it, and its zone is that plus
    the bumper, from the floor up to ``frame_top``. A reach limit is measured outward from the frame's
    own end, without the bumper. Each of the other four is only made when it is asked for.
    """
    def box(name, x=(None, None), z=(None, None)):
        return {"name": name, "kind": "box", "x": x, "z": z}
    zones = [box("floor", z=(None, 0.0))] if floor else []
    zones.append(box("frame", (-frame_back - bumper, frame_front + bumper), (0.0, frame_top)))
    if reach_front is not None:
        zones.append(box("reach front", x=(frame_front + reach_front, None)))
    if reach_back is not None:
        zones.append(box("reach back", x=(None, -(frame_back + reach_back))))
    if height is not None:
        zones.append(box("height", z=(height, None)))
    for zone in zones:
        normalize_zone(zone)               # a frame with its top under the floor is refused here
    return zones


def _box_sd(a, b, xr, zr):
    """The least signed distance from the line a-b to a box; below zero is how deep its deepest point is."""
    # Going along the line (t from 0 to 1), "how far past this side, outward" is a straight line c + s*t for
    # each side the box has. The larger of a pair is how far outside that way; it is negative between the two.
    def sides(lo, hi, p, u):
        return ([(lo - p, -u)] if lo is not None else []) + ([(p - hi, u)] if hi is not None else [])
    fx = sides(xr[0], xr[1], a[0], b[0] - a[0])
    fz = sides(zr[0], zr[1], a[1], b[1] - a[1])

    def at(t):
        qx = max([c + s * t for c, s in fx], default=-math.inf)
        qz = max([c + s * t for c, s in fz], default=-math.inf)
        return math.hypot(max(qx, 0.0), max(qz, 0.0)) + min(max(qx, qz), 0.0)
    # That distance is bowl-shaped along the line and made of straight and square-root pieces, so its
    # lowest point is at an end, where one of those lines crosses zero or another, or at the bottom of a
    # square-root piece. Trying every one of them makes the answer exact, with no step size to choose.
    both = fx + fz
    ts = [0.0, 1.0]
    for k, (c, s) in enumerate(both):
        if s:
            ts.append(-c / s)
        ts += [(c2 - c) / (s - s2) for c2, s2 in both[k + 1:] if s != s2]
    ts += [-(cx * sx + cz * sz) / (sx * sx + sz * sz) for cx, sx in fx for cz, sz in fz if sx or sz]
    return min(at(t) for t in ts if 0.0 <= t <= 1.0)


def _pt_seg(p, a, b):
    ux, uz = b[0] - a[0], b[1] - a[1]
    den = ux * ux + uz * uz
    t = max(0.0, min(1.0, ((p[0] - a[0]) * ux + (p[1] - a[1]) * uz) / den)) if den else 0.0
    return math.hypot(a[0] + t * ux - p[0], a[1] + t * uz - p[1])


def _inside(p, pts):
    # Count the edges a ray going out to +x crosses: an odd count is inside, for either winding.
    odd = False
    for (x0, z0), (x1, z1) in zip(pts, pts[1:] + pts[:1]):
        if (z0 > p[1]) != (z1 > p[1]) and p[0] < x0 + (p[1] - z0) * (x1 - x0) / (z1 - z0):
            odd = not odd
    return odd


def _poly_sd(a, b, pts):
    """The same for a polygon: exact when outside, and an estimate of the depth when in or across it."""
    ux, uz = b[0] - a[0], b[1] - a[1]
    edges = list(zip(pts, pts[1:] + pts[:1]))
    gap, cuts = math.inf, {0.0, 1.0}
    for p, q in edges:
        ex, ez = q[0] - p[0], q[1] - p[1]
        wx, wz = p[0] - a[0], p[1] - a[1]
        den = ux * ez - uz * ex
        if den:                            # not parallel: where the two lines meet, if on both
            t, s = (wx * ez - wz * ex) / den, (wx * uz - wz * ux) / den
            if 0.0 <= t <= 1.0 and 0.0 <= s <= 1.0:
                cuts.add(t)
                gap = 0.0
        gap = min(gap, _pt_seg(a, p, q), _pt_seg(b, p, q), _pt_seg(p, a, b), _pt_seg(q, a, b))
    # Between two crossings the line is wholly in or wholly out, so one look at the middle of each stretch (and
    # at both ends) finds every stretch that is inside. The deepest of those looks is the depth: shallow, never deep.
    cuts = sorted(cuts)
    deep = None
    for t in [0.0, 1.0] + [(s + e) / 2.0 for s, e in zip(cuts, cuts[1:])]:
        pt = (a[0] + t * ux, a[1] + t * uz)
        if _inside(pt, pts):
            deep = max(deep or 0.0, min(_pt_seg(pt, p, q) for p, q in edges))
    return gap if deep is None and gap > 0.0 else -max(deep or 0.0, _TINY)


def _gap(a, b, r, zone):
    sd = _box_sd(a, b, zone["x"], zone["z"]) if zone["kind"] == "box" else _poly_sd(a, b, zone["points"])
    return sd - r - zone["margin"]


def _prep(zones):
    """Each zone checked once, with the rectangle that bounds it (margin included) for a cheap first look."""
    out = []
    for zone in zones:
        z = normalize_zone(zone)
        xs, zs = z.get("x"), z.get("z")
        if z["kind"] == "poly":
            xs, zs = ((min(p[k] for p in z["points"]), max(p[k] for p in z["points"])) for k in (0, 1))
        m = z["margin"]
        out.append((z, (-math.inf if xs[0] is None else xs[0] - m, math.inf if xs[1] is None else xs[1] + m,
                        -math.inf if zs[0] is None else zs[0] - m, math.inf if zs[1] is None else zs[1] + m)))
    return out


def _pairs(parts, zs, only_close=False):
    """(clearance, zone index, part name) for each part against each zone that applies to it."""
    for part in parts:
        name, a, b, r = part.get("name"), part["a"], part["b"], part.get("r") or 0.0
        for k, (zone, (x0, x1, z0, z1)) in enumerate(zs):
            if (zone["parts"] is not None and name not in zone["parts"]) or name in zone["except"]:
                continue
            # A map asks this tens of thousands of times and only wants to know what is hit: a part
            # whose own rectangle misses the zone's cannot be touching it, so skip the exact work.
            if only_close and (max(a[0], b[0]) + r < x0 or min(a[0], b[0]) - r > x1
                               or max(a[1], b[1]) + r < z0 or min(a[1], b[1]) - r > z1):
                continue
            yield _gap(a, b, r, zone), k, name


def distance(part, zone):
    """Signed clearance in meters between one part and one zone, margin included.

    Positive is clear; zero or negative is touching or inside, by that much. Exact for a box; for a polygon
    exact when clear, and an estimate of the depth (it can read shallow) when inside. The margin is kept all
    the way round the zone, so at a corner it follows a rounded line.
    """
    return _gap(part["a"], part["b"], part.get("r") or 0.0, normalize_zone(zone))


def hits(parts, zones):
    """Every zone a part is touching or inside: ``[{"zone", "part", "depth"}]``, worst first; empty when clear."""
    if parts is None:
        return [{"zone": UNREACHABLE, "part": None, "depth": math.inf}]
    zs = _prep(zones)
    return sorted(({"zone": zs[k][0]["name"], "part": name, "depth": abs(gap)}
                   for gap, k, name in _pairs(parts, zs, True) if gap <= 0.0), key=lambda h: -h["depth"])


def clearance(parts, zones):
    """The smallest signed clearance of all and against what: ``{"m", "zone", "part"}`` (inf when no zone applies)."""
    if parts is None:
        return {"m": -math.inf, "zone": UNREACHABLE, "part": None}
    zs = _prep(zones)
    m, k, name = min(_pairs(parts, zs), key=lambda found: found[0], default=(math.inf, None, None))
    return {"m": m, "zone": None if k is None else zs[k][0]["name"], "part": name}


def _state(body, q, zs):
    """-1 when clear at q, -2 when the mechanism cannot be there, else the index of the zone it is deepest in."""
    parts = body(q)
    if parts is None:
        return -2
    hit = [found for found in _pairs(parts, zs, True) if found[0] <= 0.0]
    return min(hit, key=lambda found: found[0])[1] if hit else -1


def _grid(lo, hi, n, what):
    if int(n) < 2 or not hi > lo:
        raise ValueError(f"{what}: the range must run from a low reading up to a higher one, in 2 or more steps.")
    return [lo + (hi - lo) * k / (n - 1) for k in range(n - 1)] + [hi]


def _runs(col):
    """The (first, last) index of each unbroken stretch of True in a list."""
    groups = ((clear, list(ks)) for clear, ks in groupby(range(len(col)), key=col.__getitem__))
    return [(ks[0], ks[-1]) for clear, ks in groups if clear]


def allowed_1d(body, lo, hi, zones, n=721):
    """The clear stretches of one joint's travel, and what stops each end.

    ``{"intervals": [{"from", "to", "low_block", "high_block"}], "n"}``. ``n`` looks are taken from lo to
    hi, then each end is narrowed to about 1e-4 of the span and reported from its clear side. A block is
    a zone's name, ``"unreachable"``, or ``None`` when the stretch simply runs to lo or hi.
    """
    zs = _prep(zones)
    qs = _grid(lo, hi, n, "The joint's travel")

    def edge(q_ok, q_bad):
        state = _state(body, (q_bad,), zs)
        while abs(q_bad - q_ok) > 1e-4 * (hi - lo):
            mid = (q_ok + q_bad) / 2.0
            s = _state(body, (mid,), zs)
            if s == -1:
                q_ok = mid
            else:
                q_bad, state = mid, s
        return q_ok, UNREACHABLE if state < 0 else zs[state][0]["name"]
    intervals = []
    for i, j in _runs([_state(body, (q,), zs) == -1 for q in qs]):
        q0, low = (qs[i], None) if i == 0 else edge(qs[i], qs[i - 1])
        q1, high = (qs[j], None) if j == len(qs) - 1 else edge(qs[j], qs[j + 1])
        intervals.append({"from": q0, "to": q1, "low_block": low, "high_block": high})
    return {"intervals": intervals, "n": n}


def allowed_map(body, range1, range2, zones, n1=121, n2=121):
    """Two joints: a grid of which pairs of readings are clear, and what blocks the rest.

    ``{"q1", "q2", "ok", "block", "zones"}``: ``ok[i][j]`` is for ``(q1[i], q2[j])``, and ``block[i][j]``
    is -1 when clear, -2 when the mechanism cannot be there, else the index in ``zones`` (the names, in
    the order given) of the zone it is deepest in.
    """
    zs = _prep(zones)
    q1 = _grid(range1[0], range1[1], n1, "Joint 1")
    q2 = _grid(range2[0], range2[1], n2, "Joint 2")
    block = [[_state(body, (a, b), zs) for b in q2] for a in q1]
    return {"q1": q1, "q2": q2, "ok": [[s == -1 for s in col] for col in block], "block": block,
            "zones": [z["name"] for z, _ in zs]}


def _cell(amap, q, clamp=False):
    """The grid cell nearest q. Without clamp, ``None`` when q is more than half a cell off the map."""
    grids = (amap["q1"], amap["q2"])
    cell = tuple(int(math.floor((v - g[0]) * (len(g) - 1) / (g[-1] - g[0]) + 0.5)) for v, g in zip(q, grids))
    if clamp:
        return tuple(min(max(k, 0), len(g) - 1) for k, g in zip(cell, grids))
    return cell if all(0 <= k < len(g) for k, g in zip(cell, grids)) else None


def _region(ok, i0, j0):
    """The cells joined to one cell through clear cells that share a side (all False from a blocked one)."""
    n1, n2 = len(ok), len(ok[0])
    seen = [[False] * n2 for _ in range(n1)]
    todo = [(i0, j0)] if ok[i0][j0] else []
    while todo:
        i, j = todo.pop()
        if 0 <= i < n1 and 0 <= j < n2 and ok[i][j] and not seen[i][j]:
            seen[i][j] = True
            todo += [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)]
    return seen


def safe_box(amap, home):
    """The plain limits that are safe in any combination: the largest all-clear rectangle around home.

    ``{"q1": (lo, hi), "q2": (lo, hi), "cells"}``, largest by count of cells, or ``None`` when the cell
    nearest ``home = (q1, q2)`` is not clear.
    """
    ok = amap["ok"]
    i0, j0 = _cell(amap, home, True)
    if not ok[i0][j0]:
        return None
    # Any rectangle through home is a run of q1 columns that are clear at home's q2. For each of those keep how
    # far its clear run through home's q2 reaches; a rectangle is then two ends in q1 and the narrowest reach
    # between them, which makes trying every pair of ends cheap.
    reach = {}
    for step in (1, -1):
        i = i0
        while 0 <= i < len(ok) and ok[i][j0]:
            reach[i] = next(r for r in _runs(ok[i]) if r[0] <= j0 <= r[1])
            i += step
    best = (0,)
    lo_a, hi_a, ia = 0, len(ok[0]) - 1, i0
    while ia in reach:
        lo_a, hi_a = max(lo_a, reach[ia][0]), min(hi_a, reach[ia][1])
        lo, hi, ib = lo_a, hi_a, i0
        while ib in reach:
            lo, hi = max(lo, reach[ib][0]), min(hi, reach[ib][1])
            if (ib - ia + 1) * (hi - lo + 1) > best[0]:
                best = ((ib - ia + 1) * (hi - lo + 1), ia, ib, lo, hi)
            ib += 1
        ia -= 1
    cells, ia, ib, lo, hi = best
    return {"q1": (amap["q1"][ia], amap["q1"][ib]), "q2": (amap["q2"][lo], amap["q2"][hi]), "cells": cells}


def limits_by_other(amap, home):
    """How joint 2's limits depend on joint 1: ``[{"q1", "lo", "hi"}]`` for each q1 that can be reached from home.

    Only the clear region joined to home counts (through cells that share a side). In each q1 column the
    stretch given is the one that holds home's q2, or else the one nearest to it; a column with nothing
    in the region is left out, and the list is empty when home is not clear.
    """
    i0, j0 = _cell(amap, home, True)
    out = []
    for q1, col in zip(amap["q1"], _region(amap["ok"], i0, j0)):
        if any(col):
            lo, hi = min(_runs(col), key=lambda r: 0 if r[0] <= j0 <= r[1] else min(abs(j0 - r[0]), abs(j0 - r[1])))
            out.append({"q1": q1, "lo": amap["q2"][lo], "hi": amap["q2"][hi]})
    return out


def describe(amap, home):
    """Shares of the grid for a plain summary: ``{"clear_share", "reachable_share", "blocked_by"}``.

    ``blocked_by`` has every zone (0.0 for one that never blocks) and ``"unreachable"`` when there is
    any. A cell inside two zones counts for the one it is deepest in, so the shares add up to 1.
    """
    ok = amap["ok"]
    total = float(len(ok) * len(ok[0]))
    count = {name: 0 for name in amap["zones"]}
    for ok_col, block_col in zip(ok, amap["block"]):
        for clear, k in zip(ok_col, block_col):
            if not clear:
                name = amap["zones"][k] if k >= 0 else UNREACHABLE
                count[name] = count.get(name, 0) + 1
    return {"clear_share": sum(map(sum, ok)) / total,
            "reachable_share": sum(map(sum, _region(ok, *_cell(amap, home, True)))) / total,
            "blocked_by": {name: c / total for name, c in count.items()}}


def _cells_apart(amap, p, q):
    """How many cells apart two points are, along the joint where that is more."""
    return max(abs(b - a) * (len(g) - 1) / (g[-1] - g[0]) for a, b, g in zip(p, q, (amap["q1"], amap["q2"])))


def _walk(amap, qa, qb, steps):
    """Evenly spaced points on the straight line from qa to qb: (fraction, point, cell or None)."""
    # At least two looks for each cell crossed, so on a fine map a wall one cell thick is never stepped over.
    steps = max(int(steps), 1, int(2.0 * _cells_apart(amap, qa, qb)) + 1)
    for k in range(steps + 1):
        p = (qa[0] + (qb[0] - qa[0]) * k / steps, qa[1] + (qb[1] - qa[1]) * k / steps)
        yield k / steps, p, _cell(amap, p)


def path_check(amap, qa, qb, steps=200):
    """Does the straight move in joint space from qa to qb stay clear?

    ``{"ok", "at", "zone", "fraction"}``: the first blocked point on the line, what blocks it and how far
    along it is (0 to 1), or ``None`` for all three when clear. A point is clear only when the grid cell
    nearest it is clear, and one off the map reads ``"unreachable"``: it is not known to be clear. More
    than ``steps`` looks are taken when the move crosses more than half that many cells.
    """
    for f, p, c in _walk(amap, qa, qb, steps):
        if c is None or not amap["ok"][c[0]][c[1]]:
            k = -2 if c is None else amap["block"][c[0]][c[1]]
            return {"ok": False, "at": p, "zone": amap["zones"][k] if k >= 0 else UNREACHABLE, "fraction": f}
    return {"ok": True, "at": None, "zone": None, "fraction": None}


def route(amap, qa, qb, keep=1):
    """Waypoints ``[qa, ..., qb]`` in joint space that stay clear, or ``None`` (no way, or an end is not clear).

    The way is found over the grid cells, staying more than ``keep`` cells from every blocked cell; a cell
    closer than that is used only where there is no other way (an end right beside a zone, a narrow gap).
    It is then cut down to few straight legs: ``path_check`` passes on every one, and a leg comes that
    close to a blocked cell only right beside where the way itself had to.
    """
    ok = amap["ok"]
    n1, n2 = len(ok), len(ok[0])
    keep = max(int(keep), 0)
    ca, cb = _cell(amap, qa), _cell(amap, qb)
    if ca is None or cb is None or not (ok[ca[0]][ca[1]] and ok[cb[0]][cb[1]]):
        return None
    room = [[keep + 1] * n2 for _ in range(n1)]      # cells to the nearest blocked cell, counted up to keep + 1
    for i, j in ((i, j) for i in range(n1) for j in range(n2) if not ok[i][j]):
        for a in range(max(i - keep, 0), min(i + keep + 1, n1)):
            for b in range(max(j - keep, 0), min(j + keep + 1, n2)):
                room[a][b] = min(room[a][b], max(abs(a - i), abs(b - j)))
    # A cell with too little room costs more to enter than the longest way there could be (and more the
    # less room it has), so the search takes one only when it must. Refusing them outright would throw the
    # whole margin away whenever an end is beside a zone, which is where an arm picking up from the floor starts.
    fine = 2.0 * n1 * n2
    cost, came, heap = {ca: 0.0}, {}, [(0.0, 0.0, ca)]
    while heap:
        _, g, c = heapq.heappop(heap)
        if c == cb:
            break
        if g > cost[c]:
            continue
        for i in (c[0] - 1, c[0], c[0] + 1):
            for j in (c[1] - 1, c[1], c[1] + 1):
                # The two cells beside a diagonal step must be clear too: never squeeze between corners.
                if (i, j) != c and 0 <= i < n1 and 0 <= j < n2 and ok[i][j] and ok[c[0]][j] and ok[i][c[1]]:
                    g2 = g + math.hypot(i - c[0], j - c[1]) + fine * (keep + 1 - room[i][j])
                    if g2 < cost.get((i, j), math.inf):
                        cost[(i, j)], came[(i, j)] = g2, c
                        d1, d2 = abs(cb[0] - i), abs(cb[1] - j)
                        heapq.heappush(heap, (g2 + max(d1, d2) + 0.4142 * min(d1, d2), g2, (i, j)))
    else:
        return None
    cells = [cb]
    while cells[-1] != ca:
        cells.append(came[cells[-1]])
    cells.reverse()
    pts = [tuple(qa)] + [(amap["q1"][i], amap["q2"][j]) for i, j in cells[1:-1]] + [tuple(qb)]
    # Where the way itself had to pass close to a zone, a shortcut right beside it may be as close. Everywhere
    # else a shortcut keeps the full distance, or it would cut the very corners the search went round.
    tight = {}
    for i, j in cells:
        for c in ((a, b) for a in (i - 1, i, i + 1) for b in (j - 1, j, j + 1)) if room[i][j] <= keep else ():
            tight[c] = min(tight.get(c, keep), room[i][j])

    def see(p, q):
        return all(c is not None and room[c[0]][c[1]] >= tight.get(c, keep + 1) for _, _, c in _walk(amap, p, q, 200))
    way, i = [pts[0]], 0
    while i < len(pts) - 1:
        j = len(pts) - 1
        while j > i + 1 and not see(pts[i], pts[j]):   # the farthest point one straight leg reaches
            j -= 1
        way.append(pts[j])
        i = j

    # Those corners are all on the way that was found, which turns into a doorway at the last moment. Making
    # the leg through the doorway longer often reaches the corner before directly, and then one corner can go.
    def slide(a, c, d):
        """A point past c on the line from d through c that a reaches in one straight leg, or None."""
        far = _cells_apart(amap, c, d)
        for t in range(1, max(n1, n2)) if far else ():
            c2 = (c[0] + t * (c[0] - d[0]) / far, c[1] + t * (c[1] - d[1]) / far)
            if not see(c2, d):
                return None
            if see(a, c2):
                return c2
        return None
    k = 1
    while k < len(way) - 1:                # can corner k go, by moving the corner after it or the one before?
        new, at = (slide(way[k - 1], way[k + 1], way[k + 2]) if k + 2 < len(way) else None), k
        if new is None and k >= 2:
            new, at = slide(way[k + 1], way[k - 1], way[k - 2]), k - 1
        if new is not None:
            way[at:at + 2] = [new]
        k = k + 1 if new is None else 1
    return way
