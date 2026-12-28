"""What is inside each PathPlanner path and auto that the robot can't run, or runs as nobody drew it (decision 590).

What each slip does was found by building it with PathPlannerLib 2026.1.2 itself:

- a path that isn't there or can't be read turns the whole auto that uses it into one that does nothing;
- a path or auto with a piece missing, or a word where a number goes, throws as it is built. The code builds
  its auto as it starts, so that stops the robot code; ``AutoBuilder.buildAutoChooser()`` builds every auto,
  so one bad file stops it whichever auto is picked;
- a speed limit of 0 or less is no limit at all: the robot drives that path as fast as it can. An acceleration
  of 0 plans the path to take no time.
"""
from __future__ import annotations

import math

from . import badfile, units as U
from .pathends import FIELD_X, FIELD_Y

STOPS = ("PathPlanner can't build an auto from it, and stops the robot code as it starts. If the code has an auto chooser that "
         "happens whichever auto is picked. ")
AGAIN = "Open it in the PathPlanner app and save it again, or put back the last good copy from Git."
IDLE = "Every auto that uses it does nothing at all: the robot sits still. "
LIMITS = {"maxVelocity": "speed", "maxAcceleration": "acceleration", "maxAngularVelocity": "turn rate",
          "maxAngularAcceleration": "turn acceleration"}
LISTS = ("rotationTargets", "constraintZones", "pointTowardsZones", "eventMarkers")
OFF_M = 0.5          # a point this far outside the field is a slip, not a robot against the wall
JOIN_M = 0.15        # paths that follow each other this far apart make the robot lurch to the next one's line
JOIN_DEG = 15.0
SAME_M = 0.01


def _row(level, title, why, kind="names"):
    return {"level": level, "kind": kind, "title": title, "why": why}


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _missing(d):
    """The first thing PathPlannerLib needs in a path that isn't there or isn't what it has to be, in words."""
    w = d.get("waypoints")
    if not isinstance(w, list):
        return "it has no points"
    if len(w) < 2:
        return f"it has {len(w)} point{'' if len(w) == 1 else 's'}, and a path needs at least 2"
    for i, p in enumerate(w):
        for part in ("anchor", *(("prevControl",) if i else ()), *(("nextControl",) if i < len(w) - 1 else ())):
            at = p.get(part) if isinstance(p, dict) else None
            if not (isinstance(at, dict) and _number(at.get("x")) and _number(at.get("y"))):
                return f"point {i + 1} has no {'position' if part == 'anchor' else 'handle for its curve'}"
    for group, keys in (("globalConstraints", LIMITS), ("goalEndState", ("velocity", "rotation")), ("idealStartingState", ("velocity", "rotation"))):
        g = d.get(group)
        if not isinstance(g, dict):
            return f"\"{group}\" is missing"
        for k in keys:
            if not _number(g.get(k)):
                return f"\"{k}\" in \"{group}\" " + ("isn't there" if g.get(k) is None else "isn't a number")
        if "nominalVoltage" in g and not _number(g["nominalVoltage"]):
            return f"\"nominalVoltage\" in \"{group}\" isn't a number"
    for k in LISTS:
        if not isinstance(d.get(k), list):
            return f"the list \"{k}\" is missing"
    return None if isinstance(d.get("reversed"), bool) else "\"reversed\" isn't true or false"


def _no_limit(where, c):
    out = []
    if not isinstance(c, dict) or c.get("unlimited"):
        return out
    for k in ("maxVelocity", "maxAcceleration"):
        v = c.get(k)
        if _number(v) and v <= 0:
            out.append(_row("error", f"{where}: {LIMITS[k]} limit is {v:g}",
                            "PathPlanner takes that as no limit: the robot drives it as fast as it can." if k == "maxVelocity" else
                            "PathPlanner then plans the path to take no time, so the robot is asked to be at its end at once.", "limits"))
    return out


def path(name, d):
    """What is wrong inside one path."""
    lost = _missing(d)
    if lost:
        return [_row("error", f"Path '{name}' can't be used: {lost}", STOPS + AGAIN)]
    out = _no_limit(f"Path '{name}'", d["globalConstraints"])
    for z in d["constraintZones"]:
        if isinstance(z, dict):
            out += _no_limit(f"Path '{name}', zone '{z.get('name', '')}'", z.get("constraints"))
    at = [(p["anchor"]["x"], p["anchor"]["y"]) for p in d["waypoints"]]
    for i, (x, y) in enumerate(at):
        if not (-OFF_M <= x <= FIELD_X + OFF_M and -OFF_M <= y <= FIELD_Y + OFF_M):
            out.append(_row("warn", f"Path '{name}': point {i + 1} is off the field",
                            f"It is at {x * U.FT_PER_M:.1f} ft, {y * U.FT_PER_M:.1f} ft, and the field is {FIELD_X * U.FT_PER_M:.0f} by "
                            f"{FIELD_Y * U.FT_PER_M:.0f} ft. The robot drives at the wall."))
    # Points in one spot are fine: teams turn in place with a tiny loop drawn by the curves' handles.
    line = [(p[k]["x"], p[k]["y"]) for p in d["waypoints"] for k in ("prevControl", "anchor", "nextControl") if isinstance(p.get(k), dict)
            and _number(p[k].get("x")) and _number(p[k].get("y"))]
    if sum(math.dist(a, b) for a, b in zip(line, line[1:])) < SAME_M:
        out.append(_row("warn", f"Path '{name}' has no length", "Its points and their handles are all in one spot, so PathPlanner plans it to take "
                        "no time and the robot doesn't drive it, or turn. To turn in place, pull the handles out into a small loop."))
    return out


def order(cmd):
    """The paths of an auto's command in the order they are driven."""
    d = (cmd or {}).get("data") or {}
    if (cmd or {}).get("type") == "path":
        return [d["pathName"]] if d.get("pathName") else []
    return [p for c in d.get("commands") or [] for p in order(c)]


def _steps(name, cmd, out):
    t, d = cmd.get("type"), cmd.get("data") or {}
    if t == "path" and not d.get("pathName"):
        out.append(_row("error", f"Auto '{name}' has a path step with no path picked",
                        "PathPlanner can't find it, so the whole auto does nothing: the robot sits still. Pick the path in the "
                        "PathPlanner app, or take the step out."))
    if t == "named" and not d.get("name"):
        out.append(_row("warn", f"Auto '{name}' has a named command step with no command picked",
                        "That step does nothing. Pick the command in the PathPlanner app, or take the step out."))
    kids = [c for c in d.get("commands") or [] if isinstance(c, dict)]
    if t in ("parallel", "race", "deadline"):
        both = [p for c in kids if (p := order(c))]
        if len(both) > 1:
            out.append(_row("error", f"Auto '{name}' drives two paths at once: '{both[0][0]}' and '{both[1][0]}'",
                            "They are in one group that runs its steps together, and both need the drive train. " + STOPS
                            + "Put one after the other."))
    for c in kids:
        _steps(name, c, out)


def auto(name, d, paths):
    """What is wrong inside one auto. ``paths``: the project's paths that read, by name."""
    cmd = d.get("command")
    if not (isinstance(cmd, dict) and cmd.get("type") and isinstance(cmd.get("data"), dict)):
        return [_row("error", f"Auto '{name}' can't be used: it has no steps", STOPS + AGAIN)]
    out = []
    _steps(name, cmd, out)
    run = order(cmd)
    for a, b in zip(run, run[1:]):
        if a not in paths or b not in paths or _missing(paths[a]) or _missing(paths[b]):
            continue
        end, start = paths[a]["waypoints"][-1]["anchor"], paths[b]["waypoints"][0]["anchor"]
        gap = math.hypot(end["x"] - start["x"], end["y"] - start["y"])
        turn = abs((paths[a]["goalEndState"]["rotation"] - paths[b]["idealStartingState"]["rotation"] + 180) % 360 - 180)
        if gap > JOIN_M or turn > JOIN_DEG:
            far = " and ".join(([f"{gap / 0.0254:.0f} in"] if gap > JOIN_M else []) + ([f"{turn:.0f} degrees"] if turn > JOIN_DEG else []))
            out.append(_row("warn", f"Auto '{name}': path '{b}' starts {far} from where '{a}' ends",
                            "The robot lurches across to it at the start of the second path. In the PathPlanner app, link the two "
                            "points so they move together" + (", and give both the same rotation." if turn > JOIN_DEG else ".")))
    return out


def unread(kind, name, file):
    """The finding for a file that can't be read at all: what is wrong in it, and what the robot does."""
    try:
        with open(file, "rb") as fh:
            why = badfile.explain(fh.read())
    except OSError:
        why = None
    said = f"{why[0][:1].upper()}{why[0][1:]}. " if why else ""
    return _row("error", f"{kind} '{name}' can't be read",
                said + (IDLE if kind == "Path" else "It does nothing at all: the robot sits still. ") + AGAIN)
