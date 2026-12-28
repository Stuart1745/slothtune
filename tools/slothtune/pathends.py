"""Decision 567: how far from its planned end each path of an auto finished, by the robot's own reckoning.

An auto that ends in the wrong place is one of two faults, and they are fixed in different places:

* **The robot didn't follow the path.** Its own pose is off the path's end too: it was asked for more speed than it
  has, its feedforward or its path gains are wrong, or its battery sagged.
* **The robot was lost.** Its own pose says it arrived, and a tape measure says it didn't: it was set down wrong, its
  wheels are another size, they slipped, or its gyro turned.

PathPlannerLib 2026.1.2 ends a path when its planned time is up, wherever the robot is
(``FollowPathCommand.isFinished``), so the pose at that moment against the path file's last waypoint says which.
The pose is the one the robot library logs every loop (``Odometry/Robot``); a camera that corrects it is in it.

Decision 569, the other end of the auto: PathPlanner's Reset Odom tells the robot it stands at the auto's start,
wherever it was set down. A camera that sees two tags before auto says where that was (``SlothTune/Vision/Pose``).
"""

from __future__ import annotations

import json
import math
import os
import re
import statistics

from .autocompare import IN, SPLIT_DEG, SPLIT_M
from .codelines import no_comments

FIELD_X, FIELD_Y = 16.54, 8.07          # PathPlannerLib 2026.1.2's FlippingUtil, m
FAR_IN = round(SPLIT_M * IN)            # 6 in, for autocompare's reasons
FAR_DEG = SPLIT_DEG
CAMERA = "/RealOutputs/SlothTune/Vision/Pose"
BEFORE_S = 5.0                          # the camera's poses in the last of the wait before auto
MIN_SEEN = 3
SET_IN, SET_DEG = 3.0, 3.0              # what a still camera with two tags can be trusted to, a few meters off


def mirroring(java):
    """How the code mirrors a path for red: "rotational" (PathPlanner's own), "mirrored", "none", or None when it
    changes the field's size and the numbers here would be wrong."""
    code = "\n".join(no_comments(s) for s in (java or {}).values())
    if re.search(r"FlippingUtil\s*\.\s*fieldSize[XY]\s*=[^=]", code):
        return None
    if re.search(r"FlippingUtil\s*\.\s*symmetryType\s*=\s*[\w.]*kMirrored", code):
        return "mirrored"
    from . import loopcode, systems
    for m in loopcode.SET_UP.finditer(code):
        a = systems._arguments(code, m.end())
        flip = loopcode.ALWAYS.fullmatch(a[6]) if len(a) > 6 else None
        if flip and flip.group(1) == "false":
            return "none"
    return "rotational"


def planned_end(path, how):
    """``(x m, y m, heading deg)`` where the path file ``path`` ends, mirrored ``how`` (:func:`mirroring`), or None."""
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        x, y = float(d["waypoints"][-1]["anchor"]["x"]), float(d["waypoints"][-1]["anchor"]["y"])
        deg = float(d["goalEndState"]["rotation"])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    return turned(x, y, deg, how)


def turned(x, y, deg, how):
    """A place on the blue side, mirrored ``how``; None when how isn't known."""
    if how is None:
        return None
    if how == "rotational":
        return FIELD_X - x, FIELD_Y - y, deg + 180
    return (FIELD_X - x, y, 180 - deg) if how == "mirrored" else (x, y, deg)


def table(project):
    """Where each path file of the project ends: ``{name: {"blue", "red", "saved"}}``, ``saved`` when the file was
    last written."""
    folder, out = os.path.join(project.path, "src", "main", "deploy", "pathplanner", "paths"), {}
    names = [f for f in os.listdir(folder) if f.endswith(".path")] if os.path.isdir(folder) else []
    how = mirroring(getattr(project, "java", None)) if names else None
    for f in names:
        path = os.path.join(folder, f)
        out[f[:-5]] = {"blue": planned_end(path, "none"), "red": planned_end(path, how), "saved": os.path.getmtime(path)}
    return out


def gaps(got, ends, ran=None):
    """:func:`activity.auto_steps` again, with ``off_in`` and ``off_deg`` on each path that ran to its end and is in
    ``ends`` (:func:`table`), and ``ends`` on the whole: ``{"paths", "far", "worst_in"}``, or None with no path to
    compare. ``ran``: when the log was made. A path file saved after it is not the path the robot drove, so it is
    counted in ``edited`` and not compared (decision 568)."""
    got = dict(got, steps=[dict(s) for s in got["steps"]], edited=0)
    seen = []
    for s in got["steps"]:
        name = s["name"][5:] if s["name"].startswith("Path ") else None
        if not name or not s.get("pose") or s["note"] or s.get("raced") or got.get("alliance") is None:
            continue
        plan = ends.get(name) or {}
        want = plan.get(got["alliance"])
        if not want:
            continue
        if ran is not None and plan["saved"] > ran:
            got["edited"] += 1
            continue
        x, y, deg = s["pose"]
        s["off_in"] = round(math.hypot(x - want[0], y - want[1]) * IN, 1)
        s["off_deg"] = round(abs((deg - want[2] + 180) % 360 - 180), 1)
        s["far"] = s["off_in"] > FAR_IN or s["off_deg"] > FAR_DEG
        seen.append(s)
    got["ends"] = {"paths": len(seen), "far": sum(s["far"] for s in seen), "worst_in": max(s["off_in"] for s in seen)} if seen else None
    return got


def _first_path(command):
    """The name of the first path in an auto file's command, the way PathPlannerAuto finds its start."""
    d = (command or {}).get("data") or {}
    if command and command.get("type") == "path":
        return d.get("pathName")
    return next((n for c in d.get("commands") or [] if (n := _first_path(c))), None)


def starts(project):
    """Where each auto that resets odometry starts: ``{auto: {"blue", "red", "saved"}}``, as :func:`table`."""
    base, out = os.path.join(project.path, "src", "main", "deploy", "pathplanner"), {}
    folder = os.path.join(base, "autos")
    names = [f for f in os.listdir(folder) if f.endswith(".auto")] if os.path.isdir(folder) else []
    how = mirroring(getattr(project, "java", None)) if names else None
    for f in names:
        try:
            with open(os.path.join(folder, f), encoding="utf-8") as fh:
                auto = json.load(fh)
            path = os.path.join(base, "paths", f"{_first_path(auto.get('command'))}.path")
            if auto.get("resetOdom", True) is False or auto.get("choreoAuto"):
                continue
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
            at = d["waypoints"][0]["anchor"]
            x, y, deg = float(at["x"]), float(at["y"]), float(d["idealStartingState"]["rotation"])
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            continue
        out[f[:-5]] = {"blue": (x, y, deg), "red": turned(x, y, deg, how),
                       "saved": max(os.path.getmtime(os.path.join(folder, f)), os.path.getmtime(path))}
    return out


def stood(series, at):
    """``[x m, y m, heading deg]`` where a camera had the robot standing just before auto began at ``at``: the middle
    of its poses. None with too few of them, or with the robot still being moved."""
    from .autocompare import _pose
    seen = [q for t, p in series.get(CAMERA) or [] if at - BEFORE_S <= t <= at and (q := _pose(p))]
    if len(seen) < MIN_SEEN:
        return None
    x, y = (statistics.median(q[k] for q in seen) for k in (0, 1))
    turn = statistics.median((q[2] - seen[-1][2] + 180) % 360 - 180 for q in seen)
    if statistics.median(math.hypot(q[0] - x, q[1] - y) for q in seen) * IN > SET_IN / 2:
        return None
    return [round(x, 3), round(y, 3), round(seen[-1][2] + turn, 1)]


def set_down(steps, begins, ran=None):
    """Decision 569: how far from the auto's start the robot stood, as someone placing it would say it:
    ``{"ahead_in", "left_in", "turned_deg", "off_in", "far"}``, or None with nothing to compare. ``begins``:
    :func:`starts`. ``ran``: as in :func:`gaps`."""
    plan = begins.get((steps or {}).get("auto")) or {}
    want, got = plan.get((steps or {}).get("alliance")), (steps or {}).get("stood")
    if not want or not got or (ran is not None and plan["saved"] > ran):
        return None
    dx, dy, a = (got[0] - want[0]) * IN, (got[1] - want[1]) * IN, math.radians(want[2])
    out = {"ahead_in": round(dx * math.cos(a) + dy * math.sin(a), 1), "left_in": round(dy * math.cos(a) - dx * math.sin(a), 1),
           "turned_deg": round((got[2] - want[2] + 180) % 360 - 180, 1), "off_in": round(math.hypot(dx, dy), 1)}
    return dict(out, far=out["off_in"] > SET_IN or abs(out["turned_deg"]) > SET_DEG)


def set_down_words(g):
    """"4 in too far left and 2 in too far forward, turned 3 degrees right"."""
    bits = [f"{abs(v):.0f} in too far {a if v > 0 else b}" for v, a, b in ((g["left_in"], "left", "right"),
                                                                         (g["ahead_in"], "forward", "back")) if abs(v) >= 1]
    turn = f"turned {abs(g['turned_deg']):.0f} degrees {'left' if g['turned_deg'] > 0 else 'right'}" if abs(g["turned_deg"]) >= 1 else ""
    return ", ".join(x for x in (" and ".join(bits), turn) if x)
