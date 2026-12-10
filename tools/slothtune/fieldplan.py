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


def plan(view, robot=None):
    """The spots for a field view ({"length", "width", "tags"}) and the robot's bumpers (server.
    robot_outline, or None). Meters and degrees, field coordinates (blue wall at x = 0)."""
    tags = [t for t in (view.get("tags") or []) if all(k in t for k in ("x", "y", "yaw_deg"))]
    length, width = float(view.get("length") or 0), float(view.get("width") or 0)
    if not tags or length <= 0 or width <= 0:
        return {"look": [], "light": None, "sweeps": []}
    half = math.hypot(robot["length"] / 2, robot["width"] / 2) if robot else ROBOT_HALF_DIAG_M
    margin = half + 0.15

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
        if spot is None:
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
            if not _inside(x, y, length, width, margin) or not _clear(x, y, tags, CLEAR_OF_TAGS_M + half):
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
    return {"look": route, "light": light["id"] if light else None, "sweeps": sweeps}
