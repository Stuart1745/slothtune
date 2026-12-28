"""Decision 329: the practice field's overhead camera, part 1: setting up the camera and the field.

A USB camera on the ceiling of the team's own practice field (2027 season, decision 331) looks
straight down. Before it can measure anything it is calibrated, and then it helps set the field up:

* C1 the lens (a ChArUco board Sloth Tune prints, held under the camera or on a table first);
* C2 where the camera is over the field (printed floor targets on floor marks whose field position the
  season file gives);
* C3 a 30 s check each session that the camera hasn't moved;
* C5 the robots' top tags (a registry and printed tags; tracking them is a later part);
* A1-A5 the field elements: each one's printed marker sheet, seen from above, says how far to move and
  turn it, and the elements found give the game tags' places for the robot's field layout.

None of it needs a robot connected (draft 3): printed sheets do every job. The whole feature is behind
a switch that is off by default (Settings): with it off, nothing of it shows except the switch.

This module is the part with no OpenCV: the numbers (tag IDs, paper, tolerances), the season's floor
marks and elements (fields/<season>.practice.json), the robot tag registry, plane geometry and the
words a student reads. pfcam_cv.py does the pictures. Meters, radians or degrees and seconds in; the
words say in and deg. Field frame as WPILib's: x from the blue wall toward the red wall, y to the blue
drivers' left ("top" as the field map draws it), z up.
"""

from __future__ import annotations

import json
import math
import os
import re
import threading

from . import fieldframe, keep, paths

IN = 0.0254
MM = 0.001

# ---------------------------------------------------------------------------- tag IDs
# AprilTag 36h11 has 587 codes. A game uses the low ones (2026: 1-32), so every tag Sloth Tune prints
# sits well above them, each kind in its own range, so a camera never mistakes one kind for another.
ROBOT_IDS = range(50, 100)      # C5: a robot's top tag (the doc: "from 50 up")
FLOOR_IDS = range(100, 140)     # C2/C3: floor targets
ELEMENT_IDS = range(140, 200)   # A2: element marker sheets
BOARD_FIRST_ID = 200            # C1: the ChArUco board's own markers (36h11 too, from 200 up)
GAME_MAX_ID = 49                # anything up to here is left to the game

# ---------------------------------------------------------------------------- printed sheets
# Paper, inches. Every printed page carries a 100 mm ruler: measured, it says whether the printer scaled.
PAPER = {"letter": (8.5, 11.0), "tabloid": (11.0, 17.0)}
RULER_MM = 100.0

# The ChArUco boards (C1): squares across x down, square and marker side in mm, on which paper. The
# poster prints in tiles on letter paper (taped together on something flat and stiff).
BOARDS = {
    "letter": {"squares": (7, 9), "square_mm": 25.0, "marker_mm": 18.75, "paper": "letter", "tiles": (1, 1),
               "name": "Letter", "use": "On a table, the camera 1 to 3 ft away, before it goes up."},
    "tabloid": {"squares": (8, 12), "square_mm": 30.0, "marker_mm": 22.5, "paper": "tabloid", "tiles": (1, 1),
                "name": "Tabloid (11 x 17 in)", "use": "On a table or held up, the camera 2 to 5 ft away."},
    "poster": {"squares": (7, 10), "square_mm": 75.0, "marker_mm": 56.0, "paper": "letter", "tiles": (3, 3),
               "name": "Poster (9 letter sheets)", "use": "Held under a camera already on the ceiling (5 ft or closer)."},
}

# Floor targets (C2, C3): an AprilTag with a crosshair through its center, out to the sheet's edges.
# The tag size is the black square's side, as FRC sizes tags.
FLOOR_SIZES = {"large": {"tag_in": 8.0, "paper": "tabloid", "name": "Large: 8 in tag on tabloid"},
               "small": {"tag_in": 6.0, "paper": "letter", "name": "Small: 6 in tag on letter"}}

# Element marker sheets (A2): a tag with the element's name, cut along a line this far from the tag's
# center: that edge goes against the element. The season file places each sheet by that edge (where it
# goes and which way the sheet's words face), so either size goes in the same place.
MARKER_SIZES = {"large": {"tag_in": 8.0, "paper": "tabloid", "edge_in": 5.0, "name": "Large: 8 in tag on tabloid"},
                "small": {"tag_in": 6.0, "paper": "letter", "edge_in": 4.0, "name": "Small: 6 in tag on letter"}}
MARKER_TAG_IN = MARKER_SIZES["large"]["tag_in"]

# ---------------------------------------------------------------------------- settings (3a)
# Every tolerance is a setting with the doc's numbers as defaults. Kept in SI (meters, degrees); the
# page shows inches. (default, lowest, highest).
TOLERANCES = {
    "field_m": (1.0 * IN, 0.25 * IN, 6.0 * IN),     # A4: an element counts as placed within this...
    "field_deg": (1.0, 0.25, 10.0),                  # ...and this turn
    "target_m": (1.0 * IN, 0.25 * IN, 6.0 * IN),    # C2: a floor target further off than this is flagged
    "moved_m": (1.0 * IN, 0.25 * IN, 6.0 * IN),     # C3: the camera moved more than this: recalibrate
}
TOLERANCE_WORDS = {"field_m": "Field: an element is placed within", "field_deg": "Field: an element is turned within",
                   "target_m": "Calibration: a floor target may sit off by", "moved_m": "Calibration: the camera may move by"}
LENS_GOOD_PX = 0.5      # C1's acceptance: reprojection error under this


def folder(*parts):
    """Sloth Tune's data folder for the practice field camera: settings, camera profiles, the field's
    setup, the robot tags and the lens's calibration stills. Never in git (.gitignore), never sent by
    Help > Share logs (telemetry.py sends only what it lists, and this is not on it)."""
    return paths.data("pfcam", *parts)


_LOCK = threading.Lock()


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except OSError:
        return default
    except ValueError:
        # Decision 583: the camera's calibration took an hour; it isn't written over because a line of it broke.
        keep.set_aside(path, "The practice field camera's " + os.path.basename(path))
        return default


def _write_json(path, data):
    with _LOCK:
        keep.write_json(path, data, indent=1, sort_keys=True)


def default_settings():
    return {"enabled": False, **{k: v[0] for k, v in TOLERANCES.items()}}


def load_settings():
    """The switch and the tolerances. A missing file, or one that doesn't read, is the defaults: the
    switch off (the whole feature is opt-in, decision 331)."""
    s = default_settings()
    got = _read_json(folder("settings.json"), {})
    if isinstance(got, dict):
        if isinstance(got.get("enabled"), bool):
            s["enabled"] = got["enabled"]
        for k, (_, lo, hi) in TOLERANCES.items():
            v = got.get(k)
            if isinstance(v, (int, float)) and math.isfinite(v) and lo <= v <= hi:
                s[k] = float(v)
    return s


def enabled():
    return bool(load_settings()["enabled"])


def accuracy_floor(accuracy):
    """The tightest each tolerance may be, from the camera's own measured accuracy (``{"floor_m",
    "yaw_deg"}``, from the profile in use), or {} before it is measured."""
    if not accuracy:
        return {}
    out = {}
    m = accuracy.get("floor_m")
    if isinstance(m, (int, float)) and m > 0:
        out.update(field_m=m, target_m=m, moved_m=m)
    d = accuracy.get("yaw_deg")
    if isinstance(d, (int, float)) and d > 0:
        out["field_deg"] = d
    return out


def check_settings(changes, accuracy=None):
    """(new settings, errors) for a change. A tolerance outside its range, or tighter than the camera
    can measure, is refused with why (3a: a student never reads camera noise as a misplaced element)."""
    s = load_settings()
    errors = []
    floor = accuracy_floor(accuracy)
    for k, v in (changes or {}).items():
        if k == "enabled":
            if not isinstance(v, bool):
                errors.append("The switch is on or off.")
            else:
                s["enabled"] = v
            continue
        if k not in TOLERANCES:
            errors.append(f"No setting called {k}.")
            continue
        _, lo, hi = TOLERANCES[k]
        deg = k.endswith("_deg")
        show = (lambda x: f"{x:.2f}°") if deg else (lambda x: f"{x / IN:.2f} in")
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            errors.append(f"{TOLERANCE_WORDS[k]}: a number.")
        elif not lo <= v <= hi:
            errors.append(f"{TOLERANCE_WORDS[k]}: between {show(lo)} and {show(hi)}.")
        elif k in floor and v < floor[k] - 1e-9:
            errors.append(f"{TOLERANCE_WORDS[k]} {show(v)} is tighter than this camera can measure ({show(floor[k])}): "
                          "it would report the camera's own noise as a mistake. Use a better camera setup, or a looser number.")
        else:
            s[k] = float(v)
    return s, errors


def save_settings(changes, accuracy=None):
    s, errors = check_settings(changes, accuracy)
    if errors:
        return None, errors
    _write_json(folder("settings.json"), s)
    return s, []


# ---------------------------------------------------------------------------- plane geometry

def wrap_deg(a):
    """An angle in degrees, in (-180, 180]."""
    a = math.fmod(a + 180.0, 360.0)
    if a <= 0:
        a += 360.0
    return a - 180.0


def compose(a, b):
    """Pose a then pose b in a's frame: (x, y, yaw degrees)."""
    t = math.radians(a[2])
    c, s = math.cos(t), math.sin(t)
    return (a[0] + c * b[0] - s * b[1], a[1] + s * b[0] + c * b[1], wrap_deg(a[2] + b[2]))


def inverse(a):
    t = math.radians(a[2])
    c, s = math.cos(t), math.sin(t)
    return (-(c * a[0] + s * a[1]), -(-s * a[0] + c * a[1]), wrap_deg(-a[2]))


def fit_rigid(local, seen):
    """The pose (x, y, yaw deg) that best carries points ``local`` (an element's own frame) onto
    ``seen`` (the field), least squares; two points or more."""
    n = len(local)
    lx, ly = sum(p[0] for p in local) / n, sum(p[1] for p in local) / n
    sx, sy = sum(p[0] for p in seen) / n, sum(p[1] for p in seen) / n
    a = b = 0.0
    for (px, py), (qx, qy) in zip(local, seen):
        px, py, qx, qy = px - lx, py - ly, qx - sx, qy - sy
        a += px * qx + py * qy
        b += px * qy - py * qx
    t = math.atan2(b, a)
    c, s = math.cos(t), math.sin(t)
    return (sx - (c * lx - s * ly), sy - (s * lx + c * ly), wrap_deg(math.degrees(t)))


# ---------------------------------------------------------------------------- the season's field

FIELDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fields")
_SEASON = re.compile(r"^(\d{4})-([a-z0-9_]+)\.practice\.json$")


def seasons():
    """Every season with a practice-field file (fields/<year>-<game>.practice.json), newest first."""
    out = []
    try:
        names = os.listdir(FIELDS)
    except OSError:
        names = []
    for n in names:
        m = _SEASON.match(n.lower())
        if m:
            d = _read_json(os.path.join(FIELDS, n), None)
            if isinstance(d, dict):
                out.append({"key": f"{m.group(1)}-{m.group(2)}", "year": int(m.group(1)), "label": d.get("label") or n,
                            "checked": bool(d.get("checked")), "path": os.path.join(FIELDS, n)})
    return sorted(out, key=lambda s: -s["year"])


def season(key=None):
    """A season's floor marks and elements (the file as it is), or None. ``key`` "2026-rebuilt"; else
    the newest."""
    every = seasons()
    pick = next((s for s in every if s["key"] == key), None) if key else (every[0] if every else None)
    if not pick:
        return None
    d = _read_json(pick["path"], None)
    if isinstance(d, dict):
        d = fieldframe.read_practice(d)      # decision 388: a 2027 file's numbers, turned into our frame
    if not isinstance(d, dict):
        return None
    d["key"] = pick["key"]
    return d


def check_season(d):
    """What is wrong with a season file, as a list of sentences: what a person filling in next season's
    file needs to hear (fields/README.md says how)."""
    bad = []
    marks, elements = d.get("marks") or [], d.get("elements") or []
    ids = set()
    for m in marks:
        if not (isinstance(m.get("id"), str) and isinstance(m.get("x"), (int, float)) and isinstance(m.get("y"), (int, float))):
            bad.append(f"Mark {m.get('id')!r} needs an id, x and y (meters).")
        if m.get("id") in ids:
            bad.append(f"Mark {m.get('id')!r} is listed twice.")
        ids.add(m.get("id"))
    for n in d.get("lines") or []:
        if not (isinstance(n.get("id"), str) and all(isinstance(n.get(k), (int, float)) for k in ("x0", "y0", "x1", "y1"))):
            bad.append(f"Tape line {n.get('id')!r} needs an id, and x0, y0, x1, y1 (meters, the middle of the tape).")
        elif math.dist((n["x0"], n["y0"]), (n["x1"], n["y1"])) < 0.5:
            bad.append(f"Tape line {n['id']!r} is shorter than 0.5 m.")
    seen = {}
    for e in elements:
        eid = e.get("id")
        if not isinstance(eid, str):
            bad.append("An element has no id.")
        if not (e.get("tags") or "pose" in e):
            bad.append(f"Element {eid!r} needs its tags (to place it from the layout) or a pose.")
        if e.get("tags") and e.get("front_tag") not in e["tags"]:
            bad.append(f"Element {eid!r}: front_tag must be one of its tags.")
        for mk in e.get("markers") or []:
            i = mk.get("id")
            if i not in ELEMENT_IDS:
                bad.append(f"Element {eid!r}: marker ID {i} is outside {ELEMENT_IDS.start}-{ELEMENT_IDS.stop - 1}.")
            if i in seen:
                bad.append(f"Marker ID {i} is on both {seen[i]!r} and {eid!r}.")
            seen[i] = eid
    return bad


def tag_poses(layout):
    """{id: (x, y, z, yaw deg)} from a WPILib layout file's dict."""
    out = {}
    for t in layout.get("tags") or []:
        tr, q = t["pose"]["translation"], t["pose"]["rotation"]["quaternion"]
        w, x, y, z = (float(q[k]) for k in ("W", "X", "Y", "Z"))
        yaw = math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
        out[int(t["ID"])] = (float(tr["x"]), float(tr["y"]), float(tr["z"]), yaw)
    return out


def element_pose(e, tags):
    """Where the official field puts an element: (x, y, yaw deg). From its tags in the layout the robot
    loads (the middle of the box round them, facing the way its front tag faces), or its own pose."""
    if e.get("tags"):
        pts = [tags[i] for i in e["tags"] if i in tags]
        if not pts or e.get("front_tag") not in tags:
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, wrap_deg(tags[e["front_tag"]][3]))
    p = e.get("pose") or {}
    return (float(p["x"]), float(p["y"]), wrap_deg(float(p.get("yaw_deg", 0.0))))


def marker_local(mk, size="large"):
    """A marker's tag center and facing in its element's own frame: its arrow edge's place, plus the
    sheet's edge-to-center along the way the sheet faces."""
    yaw = float(mk.get("yaw_deg", 0.0))
    e = MARKER_SIZES.get(size, MARKER_SIZES["large"])["edge_in"] * IN
    t = math.radians(yaw)
    return (float(mk["x"]) + e * math.cos(t), float(mk["y"]) + e * math.sin(t), yaw)


def resolved(d, layout, alliance=None, size="large"):
    """The season's marks and elements with every element's official pose and each marker's field
    pose worked out: what the page draws and the camera compares against. ``alliance``: only that
    color's and the neutral ones."""
    tags = tag_poses(layout) if layout else {}
    keep = (lambda a: True) if not alliance else (lambda a: a in (alliance, None, "", "both"))
    marks = [dict(m) for m in d.get("marks") or [] if keep(m.get("alliance"))]
    els = []
    for e in d.get("elements") or []:
        if not keep(e.get("alliance")):
            continue
        p = element_pose(e, tags)
        if p is None:
            continue
        r = dict(e, official=p, size=size, markers=[dict(mk, field=compose(p, marker_local(mk, size))) for mk in e.get("markers") or []])
        els.append(r)
    return {"key": d.get("key"), "label": d.get("label"), "checked": bool(d.get("checked")), "note": d.get("note") or "",
            "marks": marks, "elements": els, "lines": [dict(n) for n in d.get("lines") or [] if keep(n.get("alliance"))]}


def element_found(e, seen):
    """Where an element really is, from its markers seen on the field (``seen``: {marker id: (x, y, yaw
    deg)}): one marker gives the whole pose; two or more are fitted together (their positions, which
    turn it far better than one tag's own angle). None when none of its markers is seen."""
    got = [(marker_local(mk, e.get("size", "large")), seen[mk["id"]]) for mk in e.get("markers") or [] if mk["id"] in seen]
    if not got:
        return None
    if len(got) == 1:
        loc, m = got[0]
        return compose(m, inverse(loc))
    return fit_rigid([(g[0][0], g[0][1]) for g in got], [(g[1][0], g[1][1]) for g in got])


def _in(m):
    v = abs(m) / IN
    return f"{v:.1f} in" if v < 10 else f"{v:.0f} in"


def readout(official, found, tol_m, tol_deg):
    """How far to move and turn an element to put it where the official field has it, in a student's
    words: {"ok", "dx_m", "dy_m", "dyaw_deg", "words"}. Positive dx: toward the red wall."""
    dx, dy = official[0] - found[0], official[1] - found[1]
    dyaw = wrap_deg(official[2] - found[2])
    off = math.hypot(dx, dy)
    ok = off <= tol_m and abs(dyaw) <= tol_deg
    if ok:
        words = f"In place: {_in(off)} off, turned {abs(dyaw):.1f}°"
    else:
        parts = []
        if abs(dx) > tol_m / 2:
            parts.append(f"{_in(dx)} toward the {'red' if dx > 0 else 'blue'} wall")
        if abs(dy) > tol_m / 2:
            parts.append(f"{_in(dy)} toward the blue drivers' {'left' if dy > 0 else 'right'}")
        move = "Move it " + " and ".join(parts) if parts else ""
        turn = (f"turn it {abs(dyaw):.1f}° {'counterclockwise' if dyaw > 0 else 'clockwise'} (seen from above)"
                if abs(dyaw) > tol_deg else "")
        words = (move + ("; " if move and turn else "") + (turn if move else turn[:1].upper() + turn[1:]))
    return {"ok": ok, "dx_m": dx, "dy_m": dy, "dyaw_deg": dyaw, "off_m": off, "words": words + "."}


def layout_with_elements(layout, elements, found):
    """The robot's AprilTag layout with each measured element's tags carried along with it (A3): a tag
    keeps its place on its element, and the element is where the camera found it. ``elements`` as
    :func:`resolved` gives them, ``found`` {element id: (x, y, yaw deg)}. Returns (layout dict, {tag id:
    (moved m, turned deg)})."""
    moved = {}
    out = json.loads(json.dumps(layout))
    shift = {}
    for e in elements:
        f = found.get(e["id"])
        if f is None:
            continue
        # field <- element(found) <- element(official)^-1: the move that carries the official element onto the found one
        step = compose(f, inverse(e["official"]))
        for i in e.get("tags") or []:
            shift[i] = step
    for t in out.get("tags") or []:
        i = int(t["ID"])
        if i not in shift:
            continue
        sx, sy, syaw = shift[i]
        tr, q = t["pose"]["translation"], t["pose"]["rotation"]["quaternion"]
        x, y = float(tr["x"]), float(tr["y"])
        c, s = math.cos(math.radians(syaw)), math.sin(math.radians(syaw))
        nx, ny = sx + c * x - s * y, sy + s * x + c * y
        tr["x"], tr["y"] = round(nx, 6), round(ny, 6)
        # turn the tag about z: q' = qz(syaw) * q
        h = math.radians(syaw) / 2
        zw, zz = math.cos(h), math.sin(h)
        w, qx, qy, qz = (float(q[k]) for k in ("W", "X", "Y", "Z"))
        q["W"], q["X"], q["Y"], q["Z"] = (round(zw * w - zz * qz, 12), round(zw * qx - zz * qy, 12),
                                          round(zw * qy + zz * qx, 12), round(zw * qz + zz * w, 12))
        moved[i] = (math.hypot(nx - x, ny - y), syaw)
    return out, moved


# ---------------------------------------------------------------------------- decision 387: the field's tape,
# and the elements, with a tape measure (Stuart 12-24: "help me calibrate the ceiling camera and practice
# field field element locations and tape"). A tape measure needs no camera, so the field can be set up before
# one is bought; the ceiling camera checks the same tape lines with printed floor targets.

RAIL_WORDS = {"bottom": "the bottom guardrail", "top": "the top guardrail"}
TAPE_SD_M = 0.25 * IN       # what a student reads a tape measure to, over a field's length
TURN_SPAN_M = 12.0 * IN     # two tags closer than this say where an element is, not how it is turned
PAIR_OFF_M = 1.5 * IN       # two tags' measured places this much too near or far apart: one was misread
LINE_REACH_M = 24.0 * IN    # a floor target this near an official tape line is checking that line


def from_wall(x, wall, length):
    """A place along the field as a tape measure reads it from the blue or red wall (and back again)."""
    return length - x if wall == "red" else x


def rail_of(y, width):
    """The guardrail nearer a place, and how far it is from it."""
    return ("bottom", y) if y <= width / 2 else ("top", width - y)


def tape_tags(e, tags):
    """The tags of an element to measure to: its front tag and the one furthest from it. Their places are
    the layout's own numbers, and a tag's center is something a person can find and drop a line from."""
    have = [i for i in e.get("tags") or [] if i in tags]
    front = e.get("front_tag")
    if front not in have:
        return have[:2]
    far = max((i for i in have if i != front), default=None,
              key=lambda i: math.hypot(tags[i][0] - tags[front][0], tags[i][1] - tags[front][1]))
    return [front] + ([far] if far is not None else [])


def tape_element(e, tags, got, tol_m, tol_deg):
    """An element's place from a tape measure: ``got`` {tag id: (x, y)}, the floor under each tag's center
    in field coordinates. The same row the camera gives (see pfcam_cv.measure_elements), so the page and
    the save read either. Two tags 12 in apart or more say how it is turned as well; one tag, or two back
    to back, only where it is, and the words say so."""
    row = {"id": e["id"], "name": e["name"], "alliance": e.get("alliance"), "official": e["official"], "source": "tape"}
    ids = [i for i in got if i in tags]
    if not ids:
        return row
    back = inverse(e["official"])
    local = [compose(back, (tags[i][0], tags[i][1], 0.0))[:2] for i in ids]
    seen = [got[i] for i in ids]
    span = max((math.dist(a, b) for a in local for b in local), default=0.0)
    if len(ids) == 2:
        want, have = math.dist(local[0], local[1]), math.dist(seen[0], seen[1])
        if abs(want - have) > PAIR_OFF_M:
            row["error"] = (f"Tags {ids[0]} and {ids[1]} are {_in(want)} apart on the element, but these numbers put them "
                            f"{_in(have)} apart: measure both again.")
            return row
    if span >= TURN_SPAN_M:
        found = fit_rigid(local, seen)
        row["noise_deg"] = math.degrees(math.sqrt(2) * TAPE_SD_M / span)
    else:
        turned = [compose((0.0, 0.0, e["official"][2]), (p[0], p[1], 0.0)) for p in local]
        found = (sum(s[0] - p[0] for s, p in zip(seen, turned)) / len(ids),
                 sum(s[1] - p[1] for s, p in zip(seen, turned)) / len(ids), e["official"][2])
    row["found"] = found
    row["noise_m"] = TAPE_SD_M
    row.update(readout(e["official"], found, tol_m, tol_deg))
    if span < TURN_SPAN_M:
        row["turn_unknown"] = True
        row["words"] = row["words"].replace(", turned 0.0°", "") + " Its turn isn't measured: check it with a square against the guardrail."
    elif row["noise_deg"] > tol_deg / 2:
        row["words"] += f" A tape measure reads its turn to about {row['noise_deg']:.1f}°."
    return row


def line_ends(line):
    """What a tape line's two ends are called on the field: along the field's width, by guardrail."""
    across = abs(line["y1"] - line["y0"]) >= abs(line["x1"] - line["x0"])
    return ("the bottom guardrail end", "the top guardrail end") if across else ("the blue end", "the red end")


def line_check(line, points, tol_m):
    """How far a tape line is from its official place. ``points``: (x, y) on the middle of the real tape,
    two or more spread along it (one point: only how far off it is there). Words say which way to move
    each end; "ends" are the offsets there, positive toward the red wall (or the blue drivers' left)."""
    ax, ay, bx, by = line["x0"], line["y0"], line["x1"], line["y1"]
    n = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / n, (by - ay) / n
    across = abs(uy) >= abs(ux)
    nx, ny = (abs(uy), -ux if uy > 0 else ux) if across else (-uy if ux > 0 else uy, abs(ux))
    pts = sorted(((p[0] - ax) * ux + (p[1] - ay) * uy, (p[0] - ax) * nx + (p[1] - ay) * ny) for p in points)
    out = {"id": line["id"], "name": line["name"], "n": len(pts)}
    if not pts:
        return out
    ms, md = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    ss = sum((p[0] - ms) ** 2 for p in pts)
    slope = sum((p[0] - ms) * (p[1] - md) for p in pts) / ss if len(pts) > 1 and pts[-1][0] - pts[0][0] > 1.0 else None
    off = [md + (slope or 0.0) * (s - ms) for s in (0.0, n)]
    bend = max((abs(p[1] - (md + slope * (p[0] - ms))) for p in pts), default=0.0) if slope is not None and len(pts) > 2 else 0.0
    way = lambda d: ("the blue wall" if d > 0 else "the red wall") if across else ("the blue drivers' right" if d > 0 else "the blue drivers' left")  # noqa: E731
    out.update(ends_m=off, off_m=max(abs(d) for d in off), one_place=slope is None, bend_m=bend, ok=max(abs(d) for d in off) <= tol_m)
    names = line_ends(line)
    if slope is None:
        out["words"] = (f"In place where it was measured: {_in(off[0])} off." if out["ok"] else f"Move it {_in(off[0])} toward {way(off[0])}.") \
            + " Measure near both ends to check that it's straight across."
    elif out["ok"]:
        out["words"] = f"In place: {_in(out['off_m'])} off at most."
    else:
        out["words"] = " ".join(f"Move {name} {_in(d)} toward {way(d)}." if abs(d) > tol_m / 2 else f"Leave {name}."
                                for name, d in zip(names, off))
    if bend > tol_m:
        out["ok"] = False
        out["words"] += f" It isn't straight: {_in(bend)} off a straight line between the ends."
    return out


def on_line(line, sheet, paper_in):
    """The middle of the tape a floor target lies against: the sheet's edge touches the tape's edge, so the
    tape is half a sheet and half a tape from the target's center, on the official line's side. ``sheet``:
    (x, y, yaw deg) on the floor; ``paper_in``: the sheet's (width, height). None when it is too far from
    the line, or past its ends. Beside the tape, not on it: some lines run along a structure's foot."""
    ax, ay, bx, by = line["x0"], line["y0"], line["x1"], line["y1"]
    n = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / n, (by - ay) / n
    rx, ry = sheet[0] - ax, sheet[1] - ay
    s, d = rx * ux + ry * uy, rx * -uy + ry * ux
    if not (-0.3 <= s <= n + 0.3) or abs(d) > LINE_REACH_M:
        return None
    # which pair of the sheet's edges lies along the tape: its long edges (up along the line) or its short ones
    turn = abs(math.cos(math.radians(sheet[2]) - math.atan2(uy, ux)))
    half = (paper_in[0] if turn > math.sqrt(0.5) else paper_in[1]) * IN / 2 + float(line.get("width", 2 * IN)) / 2
    step = -math.copysign(half, d)
    return (sheet[0] - uy * step, sheet[1] + ux * step)


def mark_pairs(marks, most=6):
    """Which floor marks to measure between, to check they were laid out square: each with the one furthest
    from it (a rectangle's diagonals), the longest first. [(id a, id b, meters)]."""
    out = {}
    for m in marks:
        far = max((o for o in marks if o["id"] != m["id"]), default=None, key=lambda o: math.dist((m["x"], m["y"]), (o["x"], o["y"])))
        if far:
            a, b = sorted((m["id"], far["id"]))
            out[(a, b)] = math.dist((m["x"], m["y"]), (far["x"], far["y"]))
    return [(a, b, d) for (a, b), d in sorted(out.items(), key=lambda kv: -kv[1])][:most]


def check_pairs(pairs, got, names, tol_m):
    """The distances measured between floor marks against what they should be: rows, and the mark that
    explains the bad ones when just one does (every pair with it is off, every pair without it is right)."""
    rows, bad, good = [], [], []
    for a, b, want in pairs:
        v = got.get(f"{a}|{b}")
        row = {"id": f"{a}|{b}", "a": names.get(a, a), "b": names.get(b, b), "want_m": want}
        if v is not None:
            row.update(got_m=v, off_m=v - want, ok=abs(v - want) <= tol_m)
            (good if row["ok"] else bad).append((a, b))
        rows.append(row)
    if not bad:
        words = "Every distance is right: the marks are square." if good else ""
    else:
        blame = [m for m in set(bad[0]) if all(m in p for p in bad) and not any(m in p for p in good)] if len(bad) > 1 else []
        words = (f"{names.get(blame[0], blame[0])} looks misplaced: every distance to it is off, and the others are right. Measure it again."
                 if len(blame) == 1 else "One end of each flagged distance is misplaced: measure both again from the wall and the guardrail.")
    return {"rows": rows, "words": words, "ok": bool(good) and not bad}


# ---------------------------------------------------------------------------- C5: robots' top tags

ROBOT_DEFAULT = {"size_m": 8.0 * IN, "height_m": 20.0 * IN, "offset_m": [0.0, 0.0]}


def default_robots():
    return [{"name": "Peashooter", "tag_id": 50, "kind": "ours", **json.loads(json.dumps(ROBOT_DEFAULT))},
            {"name": "Black team", "tag_id": 51, "kind": "ours", **json.loads(json.dumps(ROBOT_DEFAULT))}]


def load_robots():
    got = _read_json(folder("robots.json"), None)
    return got if isinstance(got, list) else default_robots()


def check_robots(robots):
    """(clean list, errors). Each robot: a name, a tag ID from 50 to 99 that no other robot has, the tag's
    size (2 to 12 in), its height above the floor (0 to 4 ft) and its offset from the robot's center."""
    out, errors, ids, names = [], [], set(), set()
    if not isinstance(robots, list) or len(robots) > 40:
        return [], ["A list of up to 40 robots."]
    for i, r in enumerate(robots):
        name = str((r or {}).get("name") or "").strip()[:40]
        where = f"Robot {i + 1}" + (f" ({name})" if name else "")
        if not name:
            errors.append(f"{where}: give it a name.")
        elif name.lower() in names:
            errors.append(f"{where}: two robots called {name}.")
        names.add(name.lower())
        try:
            tid = int(r.get("tag_id"))
            size, height = float(r.get("size_m")), float(r.get("height_m"))
            off = [float(v) for v in (r.get("offset_m") or [0, 0])][:2]
        except (TypeError, ValueError):
            errors.append(f"{where}: the tag ID, size, height and offset are numbers.")
            continue
        if tid not in ROBOT_IDS:
            errors.append(f"{where}: tag ID {tid} is outside {ROBOT_IDS.start}-{ROBOT_IDS.stop - 1} (below 50 is the game's).")
        elif tid in ids:
            errors.append(f"{where}: tag ID {tid} is already another robot's.")
        ids.add(tid)
        if not 2 * IN <= size <= 12 * IN:
            errors.append(f"{where}: the tag is 2 to 12 in across.")
        if not 0 <= height <= 48 * IN:
            errors.append(f"{where}: the tag's height is 0 to 48 in above the floor.")
        if len(off) != 2 or any(abs(v) > 30 * IN for v in off):
            errors.append(f"{where}: the tag's offset from the robot's center is within 30 in each way.")
        out.append({"name": name, "tag_id": tid, "size_m": size, "height_m": height, "offset_m": off,
                    "kind": "guest" if r.get("kind") == "guest" else "ours"})
    return out, errors


def save_robots(robots):
    clean, errors = check_robots(robots)
    if errors:
        return None, errors
    _write_json(folder("robots.json"), clean)
    return clean, []
