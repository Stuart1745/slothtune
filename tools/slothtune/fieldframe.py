"""Which way a field file faces (decision 388).

WPILib 2027 moved the field's zero point (allwpilib pull request 9590, in 2027.1-1.0-beta):

* **corner** (2026 and before): (0, 0) is the corner on the blue drivers' right, +x toward the red wall.
* **center** (2027 on): (0, 0) is the middle of the field, +x toward the blue wall.

The two are half a turn apart, so a file read the wrong way puts every tag, tape line and robot on the
other side of the field, and nothing looks broken. WPILib says it itself: a pose on NetworkTables or in a
log doesn't say which it is.

**Sloth Tune works in one frame, corner, everywhere inside.** Whatever comes in is turned here (a layout
file, a practice field file, the robot's pose, a log), and whatever goes out to a 2027 robot is turned
back. Half a turn about the middle is its own undo, so one function does both.

A layout file says which it is by its shape: 2027's has ``field-tags`` and ``field-dimensions``, 2026's
``tags`` and ``field``.
"""

from __future__ import annotations

import json
import math

from . import wpiyear

CORNER, CENTER = "corner", "center"
SAY = {CORNER: "zero at the blue corner, +x toward red (2026 and before)",
       CENTER: "zero at the middle of the field, +x toward blue (2027 on)"}
OUTSIDE_M = 0.5      # a tag this far outside a corner-frame field means the numbers are center ones


def of_year(year):
    """The frame a season's robot code uses; a year nobody gave is 2026's. The change came in 2027's
    first beta: the alphas still had the corner."""
    early = (wpiyear.prerelease(year) or ("",))[0] == "alpha"
    return CENTER if wpiyear.systemcore(year) and not early else CORNER


def turn(x, y, deg, length, width):
    """A place and facing from either frame to the other."""
    h = (deg + 180.0) % 360.0
    return length / 2 - x, width / 2 - y, h - 360.0 if h > 180.0 else h


def turn_pose(pose, field):
    """``[x m, y m, heading deg, ...]`` to the other frame; anything after the heading is kept."""
    if not pose or len(pose) < 3 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in pose[:3]):
        return pose
    return list(turn(*pose[:3], float(field["length"]), float(field["width"]))) + list(pose[3:])


def _turn_tag(t, length, width):
    tr, q = t["pose"]["translation"], t["pose"]["rotation"]["quaternion"]
    x, y, _ = turn(float(tr["x"]), float(tr["y"]), 0.0, length, width)
    w, qx, qy, qz = (float(q[k]) for k in ("W", "X", "Y", "Z"))
    # Half a turn about z, in front: (0, 0, 0, 1) times q. The sign is free: keep W positive.
    q2 = (-qz, -qy, qx, w)
    lead = next((v for v in q2 if abs(v) > 1e-9), 1.0)
    s = -1.0 if lead < 0 else 1.0
    return {"ID": int(t["ID"]), "pose": {
        "translation": {"x": round(x, 9), "y": round(y, 9), "z": float(tr["z"])},
        "rotation": {"quaternion": {k: round(s * v, 12) + 0.0 for k, v in zip("WXYZ", q2)}}}}


def of_layout(d):
    """The frame an AprilTag layout file is in, by its shape; None when it isn't one."""
    if not isinstance(d, dict):
        return None
    if isinstance(d.get("field-tags"), list) and isinstance(d.get("field-dimensions"), dict):
        return CENTER
    if isinstance(d.get("tags"), list) and isinstance(d.get("field"), dict):
        return CORNER
    return None


def read_layout(d):
    """A layout file's dict as Sloth Tune uses it: 2026's shape, corner frame. ValueError when it isn't a
    layout, or when its numbers don't match its shape."""
    frame = of_layout(d)
    if frame is None:
        raise ValueError("It isn't an AprilTag layout: WPILib's has \"tags\" and \"field\" (2026), or \"field-tags\" and "
                         "\"field-dimensions\" (2027).")
    if frame == CENTER:
        f = {"length": float(d["field-dimensions"]["length"]), "width": float(d["field-dimensions"]["width"])}
        return {"tags": [_turn_tag(t, f["length"], f["width"]) for t in d["field-tags"]], "field": f}
    length, width = float(d["field"]["length"]), float(d["field"]["width"])
    for t in d["tags"]:
        tr = t["pose"]["translation"]
        x, y = float(tr["x"]), float(tr["y"])
        if min(x, y) < -OUTSIDE_M or x > length + OUTSIDE_M or y > width + OUTSIDE_M:
            raise ValueError(f"Tag {t['ID']} is at x {x:g}, y {y:g} m, off a field whose zero is the blue corner. This looks like "
                             "2027 numbers (zero at the middle of the field) in a 2026 file. Use WPILib's own file.")
    return d


def load_layout(path):
    with open(path, encoding="utf-8") as fh:
        return read_layout(json.load(fh))


def write_layout(d, year):
    """A corner-frame layout dict as the text a robot of that ``year`` loads: 2027's shape and frame for a
    2027 project."""
    if of_year(year) == CORNER:
        return json.dumps(d, indent=1) + "\n"
    f = {"length": float(d["field"]["length"]), "width": float(d["field"]["width"])}
    n = wpiyear.number(year)
    out = {"name": f"{n}SlothTuneSurvey", "season": str(n), "game": "Surveyed", "field-dimensions": f, "program": "frc",
           "field-tags": [_turn_tag(t, f["length"], f["width"]) for t in d["tags"]]}
    return json.dumps(out, indent=1) + "\n"


def read_practice(d):
    """A practice field file (fields/README.md) in the corner frame. It says its own frame: ``"frame":
    "center"`` for numbers from a 2027 manual, with the field's size to turn them by."""
    frame = d.get("frame", CORNER)
    if frame == CORNER:
        return d
    size = d.get("field") if isinstance(d.get("field"), dict) else {}
    if frame != CENTER or not size.get("length") or not size.get("width"):
        raise ValueError("A practice field file's \"frame\" is \"corner\" or \"center\"; \"center\" also needs \"field\": "
                         "{\"length\", \"width\"} in meters.")
    L, W = float(size["length"]), float(size["width"])
    out = json.loads(json.dumps(d))
    out["frame"] = CORNER
    for m in out.get("marks") or []:
        m["x"], m["y"], _ = turn(m["x"], m["y"], 0, L, W)
    for n in out.get("lines") or []:
        for a, b in (("x0", "y0"), ("x1", "y1")):
            n[a], n[b], _ = turn(n[a], n[b], 0, L, W)
    for e in out.get("elements") or []:
        p = e.get("pose")
        if p:
            p["x"], p["y"], p["yaw_deg"] = turn(p["x"], p["y"], p.get("yaw_deg", 0), L, W)
    return out
