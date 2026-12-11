"""Where to put the robot on a field for the field jobs (Stuart 12-09: "a field map with the robot as
to where we should put it and how we should test it").

From the field's AprilTag layout (official or surveyed, as server.field_view gives it: meters, each
tag's yaw in degrees counterclockwise from +x, the way it faces) this picks:

* look spots: one in front of each group of tags that hang together (a hub face, an outpost, a
  tower), far enough back that a camera sees the whole group at once. In order, they are the route
  for the Field tags survey, which wants two or more tags in view at a time.
* the light spot: the look spot that sees the most tags, for New field's Light (robot still, two or
  more tags 6 to 13 ft away).
* sweep spots: two or three open places that see the most tags within survey range all round, for
  New field's sweep (the robot spins a full turn, 3 ft clear all round).

It knows only the tags, not the field's other elements: a spot is kept clear of every tag's
structure, and the page says to move off anything in the way.

Decision 311 (Stuart 12-11: "we may be put on one side or the other ... also we may be put on the
top or bottom so 4 possible locations for field calibration"): a ``zone`` keeps every spot in the
quarter of the field the team was given (blue or red half, top or bottom as the map draws it), and
a floor spot ``F`` has room for the floor check's 10 ft legs along and across the field there
(fieldfloor.py: the carpet, bumps and slope).
"""

from __future__ import annotations

import math

LOOK_M = (2.5, 2.0, 3.0, 1.8, 3.5)   # how far in front of a tag group, first that fits the field
GROUP_M = 1.6                        # tags this close, facing the same way, are one group
GROUP_DOT = 0.7                      # ... within about 45 degrees
RANGE_M = 4.0                        # fieldsurvey.MAX_RANGE_M: survey close up (13 ft)
LIGHT_MIN_M = 1.8                    # New field's Light: 6 to 13 ft from the tags
CLEAR_OF_TAGS_M = 1.2                # a sweep spins: stay this far from anything a tag hangs on
SWEEP_APART_M = 3.0
SWEEPS = 3
GRID_M = 0.25
ROBOT_HALF_DIAG_M = 0.45             # without PathPlanner's bumpers: a 25 in square robot, about
FLOOR_LEGS = ((10 * 0.3048, "OB_same_straight10ft"), (5 * 0.3048, "OB_same_straight5ft"))   # the floor check: 10 ft out and
                                     # back where it fits, else 5 ft (maneuvers.py)
ZONES = ("blue-top", "blue-bottom", "red-top", "red-bottom")


def zone_box(zone, length, width):
    """``(x0, x1, y0, y1)``: the quarter of the field ``zone`` names, or the whole field. Blue is the
    half at x = 0; top is the half at the larger y, as the map draws it."""
    if zone not in ZONES:
        return 0.0, length, 0.0, width
    side, end = zone.split("-")
    x0, x1 = (0.0, length / 2) if side == "blue" else (length / 2, length)
    y0, y1 = (width / 2, width) if end == "top" else (0.0, width / 2)
    return x0, x1, y0, y1


def _normal(t):
    a = math.radians(t["yaw_deg"])
    return math.cos(a), math.sin(a)


def _in_view(px, py, t, rng=RANGE_M):
    """True when a camera at (px, py) could read tag t: within range and in front of its face."""
    nx, ny = _normal(t)
    dx, dy = px - t["x"], py - t["y"]
    d = math.hypot(dx, dy)
    return 0.3 < d <= rng and (dx * nx + dy * ny) > 0.3 * d


def groups(tags):
    """The tags that hang together: close, and facing about the same way (union-find)."""
    parent = list(range(len(tags)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, a in enumerate(tags):
        for j in range(i + 1, len(tags)):
            b = tags[j]
            (ax, ay), (bx, by) = _normal(a), _normal(b)
            if math.hypot(a["x"] - b["x"], a["y"] - b["y"]) <= GROUP_M and ax * bx + ay * by >= GROUP_DOT:
                parent[root(i)] = root(j)
    out = {}
    for i, t in enumerate(tags):
        out.setdefault(root(i), []).append(t)
    return sorted(out.values(), key=lambda g: (min(t["x"] for t in g), min(t["y"] for t in g)))


def _inside(x, y, length, width, margin):
    return margin <= x <= length - margin and margin <= y <= width - margin


def _clear(x, y, tags, gap):
    return all(math.hypot(x - t["x"], y - t["y"]) >= gap for t in tags)


def plan(view, robot=None, zone=None):
    """The spots for a field view ({"length", "width", "tags"}) and the robot's bumpers (server.
    robot_outline, or None), in ``zone`` (a ZONES name) or the whole field. Meters and degrees, field
    coordinates (blue wall at x = 0)."""
    tags = [t for t in (view.get("tags") or []) if all(k in t for k in ("x", "y", "yaw_deg"))]
    length, width = float(view.get("length") or 0), float(view.get("width") or 0)
    if not tags or length <= 0 or width <= 0:
        return {"look": [], "light": None, "sweeps": [], "floor": None, "zone": None}
    half = math.hypot(robot["length"] / 2, robot["width"] / 2) if robot else ROBOT_HALF_DIAG_M
    margin = half + 0.15
    zone = zone if zone in ZONES else None
    zx0, zx1, zy0, zy1 = zone_box(zone, length, width)

    def in_zone(x, y):
        return zx0 <= x <= zx1 and zy0 <= y <= zy1

    look = []
    for g in groups(tags):
        # Every group, a lone tag too (a trench's): the survey covers every tag. A spot stands still,
        # so it only has to keep its bumpers off whatever the other tags hang on.
        cx, cy = sum(t["x"] for t in g) / len(g), sum(t["y"] for t in g) / len(g)
        nx, ny = sum(_normal(t)[0] for t in g), sum(_normal(t)[1] for t in g)
        n = math.hypot(nx, ny) or 1.0
        nx, ny = nx / n, ny / n
        others = [t for t in tags if t not in g]
        spot = None
        for d in LOOK_M:
            # Slid along the wall where the group hangs near it (a trench tag is 2 ft from the side):
            # still in front of the tags, with the bumpers inside the field.
            x = min(max(cx + nx * d, margin), length - margin)
            y = min(max(cy + ny * d, margin), width - margin)
            if _clear(x, y, others, half + 0.1) and all(_in_view(x, y, t) for t in g):
                spot = (x, y, d)
                break
        if spot is None or not in_zone(spot[0], spot[1]):
            continue
        x, y, d = spot
        seen = sorted(t["id"] for t in tags if _in_view(x, y, t))
        # Facing the group's middle, which a slid spot no longer has straight ahead.
        look.append({"x": round(x, 3), "y": round(y, 3), "heading_deg": round(math.degrees(math.atan2(cy - y, cx - x)), 1),
                     "group": sorted(t["id"] for t in g), "sees": seen, "back_m": d})

    # The route: the blue half, then the red half, each a loop counterclockwise round its middle,
    # starting from the side toward the blue wall: no walk back across the field.
    def order(s):
        right = s["x"] > length / 2
        mx, my = (0.75 if right else 0.25) * length, width / 2
        return right, (180.0 - math.degrees(math.atan2(s["y"] - my, s["x"] - mx))) % 360.0
    route = sorted(look, key=order)
    for i, s in enumerate(route, 1):
        s["id"] = str(i)

    # Light: the look spot that sees the most tags 6 to 13 ft away.
    def light_score(s):
        return sum(1 for t in tags if _in_view(s["x"], s["y"], t) and
                   math.hypot(s["x"] - t["x"], s["y"] - t["y"]) >= LIGHT_MIN_M)
    light = max(route, key=lambda s: (light_score(s), -s["x"]), default=None)

    # Sweeps: open floor that sees the most tags all round.
    scored = []
    nxg, nyg = int(length / GRID_M), int(width / GRID_M)
    for i in range(nxg + 1):
        for j in range(nyg + 1):
            x, y = i * GRID_M, j * GRID_M
            if not in_zone(x, y) or not _inside(x, y, length, width, margin) or not _clear(x, y, tags, CLEAR_OF_TAGS_M + half):
                continue
            n = sum(1 for t in tags if _in_view(x, y, t))
            if n >= 2:
                scored.append((n, -abs(y - width / 2), -x, x, y))
    scored.sort(reverse=True)
    sweeps = []
    for n, _, _, x, y in scored:
        if all(math.hypot(x - s["x"], y - s["y"]) >= SWEEP_APART_M for s in sweeps):
            sweeps.append({"x": round(x, 3), "y": round(y, 3), "sees": sorted(t["id"] for t in tags if _in_view(x, y, t))})
            if len(sweeps) == SWEEPS:
                break
    sweeps.sort(key=lambda s: (s["x"], s["y"]))
    for i, s in enumerate(sweeps, 1):
        s["id"] = f"S{i}"
    floor = _floor(tags, length, width, margin, half, (zx0, zx1, zy0, zy1))
    return {"look": route, "light": light["id"] if light else None, "sweeps": sweeps, "floor": floor,
            "zone": {"name": zone, "x0": zx0, "x1": zx1, "y0": zy0, "y1": zy1} if zone else None}


def _floor(tags, length, width, margin, half, box):
    """The floor check's two spots: F1 with room for a 10 ft leg along the field toward its middle,
    F2 for one across it, each inside the zone and clear of the tags' structures, seeing the most
    tags at both ends (the vision pose is the ruler). A 5 ft leg where 10 ft doesn't fit (a quarter is
    only about 13 ft across); a spot that doesn't fit either is left out."""
    x0, x1, y0, y1 = box
    along = 0.0 if (x0 + x1) / 2 < length / 2 else 180.0
    across = -90.0 if (y0 + y1) / 2 > width / 2 else 90.0
    gap = half + 0.1

    def end(x, y, deg, leg):
        a = math.radians(deg)
        return x + math.cos(a) * leg, y + math.sin(a) * leg

    def path_ok(x, y, deg, leg):
        ex, ey = end(x, y, deg, leg)
        for k in range(0, 11):
            px, py = x + (ex - x) * k / 10, y + (ey - y) * k / 10
            if not (x0 <= px <= x1 and y0 <= py <= y1) or not _inside(px, py, length, width, margin) or not _clear(px, py, tags, gap):
                return False
        return True

    def seen(x, y):
        return [t["id"] for t in tags if _in_view(x, y, t, RANGE_M * 1.5)]

    out = []
    for sid, deg, axis in (("F1", along, "along"), ("F2", across, "across")):
        best = None
        for leg, name in FLOOR_LEGS:
            for i in range(int((x1 - x0) / GRID_M) + 1):
                for j in range(int((y1 - y0) / GRID_M) + 1):
                    x, y = x0 + i * GRID_M, y0 + j * GRID_M
                    if not path_ok(x, y, deg, leg):
                        continue
                    ex, ey = end(x, y, deg, leg)
                    key = (min(len(seen(x, y)), len(seen(ex, ey))), len(seen(x, y)) + len(seen(ex, ey)),
                           -abs(x - (x0 + x1) / 2) - abs(y - (y0 + y1) / 2))
                    if best is None or key > best[0]:
                        best = (key, x, y, leg, name)
            if best is not None:
                break
        if best is None:
            continue
        _, x, y, leg, name = best
        ex, ey = end(x, y, deg, leg)
        out.append({"id": sid, "axis": axis, "x": round(x, 3), "y": round(y, 3), "heading_deg": deg,
                    "end": [round(ex, 3), round(ey, 3)], "leg_m": round(leg, 3), "maneuver": name,
                    "sees": sorted(set(seen(x, y)) | set(seen(ex, ey)))})
    return out
