"""Decision 567: how far from its planned end each path of an auto finished, by the robot's own reckoning.

An auto that ends in the wrong place is one of two faults, and they are fixed in different places:

* **The robot didn't follow the path.** Its own pose is off the path's end too: it was asked for more speed than it
  has, its feedforward or its path gains are wrong, or its battery sagged.
* **The robot was lost.** Its own pose says it arrived, and a tape measure says it didn't: it was set down wrong, its
  wheels are another size, they slipped, or its gyro turned.

PathPlannerLib 2026.1.2 ends a path when its planned time is up, wherever the robot is
(``FollowPathCommand.isFinished``), so the pose at that moment against the path file's last waypoint says which.
The pose is the one the robot library logs every loop (``Odometry/Robot``); a camera that corrects it is in it.
"""

from __future__ import annotations

import json
import math
import os
import re

from .autocompare import IN, SPLIT_DEG, SPLIT_M
from .codelines import no_comments

FIELD_X, FIELD_Y = 16.54, 8.07          # PathPlannerLib 2026.1.2's FlippingUtil, m
FAR_IN = round(SPLIT_M * IN)            # 6 in, for autocompare's reasons
FAR_DEG = SPLIT_DEG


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


def planned_end(project, name, red):
    """``(x m, y m, heading deg)`` where a path should end on this alliance, or None."""
    path = os.path.join(project.path, "src", "main", "deploy", "pathplanner", "paths", name + ".path")
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        x, y = float(d["waypoints"][-1]["anchor"]["x"]), float(d["waypoints"][-1]["anchor"]["y"])
        deg = float(d["goalEndState"]["rotation"])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    how = mirroring(getattr(project, "java", None)) if red else "none"
    if how is None:
        return None
    if how == "rotational":
        return FIELD_X - x, FIELD_Y - y, deg + 180
    return (FIELD_X - x, y, 180 - deg) if how == "mirrored" else (x, y, deg)


def gaps(got, project):
    """Puts ``off_in`` and ``off_deg`` on each path of :func:`activity.auto_steps` that ran to its end and has a
    file here, and ``ends`` on the whole: ``{"paths", "far", "worst_in"}``, or None with no path to compare."""
    red, seen = got.get("alliance") == "red", []
    for s in got["steps"]:
        name = s["name"][5:] if s["name"].startswith("Path ") else None
        if not name or not s.get("pose") or s["note"] or s.get("raced") or got.get("alliance") is None:
            continue
        want = planned_end(project, name, red)
        if not want:
            continue
        x, y, deg = s["pose"]
        s["off_in"] = round(math.hypot(x - want[0], y - want[1]) * IN, 1)
        s["off_deg"] = round(abs((deg - want[2] + 180) % 360 - 180), 1)
        s["far"] = s["off_in"] > FAR_IN or s["off_deg"] > FAR_DEG
        seen.append(s)
    got["ends"] = {"paths": len(seen), "far": sum(s["far"] for s in seen), "worst_in": max(s["off_in"] for s in seen)} if seen else None
    return got
