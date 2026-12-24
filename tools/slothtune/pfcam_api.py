"""Decision 329: the practice field camera's server side (Calibrate: Practice field camera; Help > Settings).

Every answer is JSON except three, which the page opens in an <img> or a new tab and which carry this
run's token in their address instead of a header: the live view (an MJPEG stream, only while the
section is open), a still, and the printable sheets. None needs a robot connected (draft 3); writing
the field layout needs a robot project picked, as every save does.
"""

from __future__ import annotations

import base64
import hmac
import html
import json
import math
import os
import re
import threading
import time
import uuid

from . import fieldframe, fieldsurvey, pfcam, pfcam_src, wpiyear

G = pfcam_src.Grabber()
STATE = {"views": [], "floor": None, "elements": None, "check": None, "scene": "field", "lens_fit": None, "lines": None}
_LOCK = threading.RLock()
HOOKS = {"project": lambda: None, "token": "", "variant": lambda: "welded"}

SIZE_KEY = "{width}x{height}"
PRACTICE_ID = "practice"


def _cv():
    from . import pfcam_cv
    return pfcam_cv


def _missing():
    from . import pfcam_cv
    return pfcam_cv.missing()


# ---------------------------------------------------------------------------- profiles

def _profile_path(pid):
    return pfcam.folder("profiles", re.sub(r"[^a-z0-9_-]", "", str(pid).lower()) + ".json")


def practice_profile():
    return {"id": PRACTICE_ID, "name": "Practice camera (made-up pictures)", "source": {"kind": "synthetic"},
            "mode": {"width": 1920, "height": 1080, "fps": 30}, "controls": {"exposure": 8.0, "gain": 0.0},
            "detect": {}, "targets": {"board": "letter", "board_ruler_mm": 100.0, "floor": "large", "floor_ruler_mm": 100.0, "marker": "large"},
            "lenses": {}, "fields": {}}


def profiles():
    out = []
    try:
        names = sorted(os.listdir(pfcam.folder("profiles")))
    except OSError:
        names = []
    for n in names:
        if n.endswith(".json"):
            p = pfcam._read_json(pfcam.folder("profiles", n), None)
            if isinstance(p, dict) and p.get("id"):
                out.append(p)
    if not any(p["id"] == PRACTICE_ID for p in out):
        out.insert(0, practice_profile())
    return out


def get_profile(pid=None):
    pid = pid or setup().get("profile") or PRACTICE_ID
    return next((p for p in profiles() if p["id"] == pid), None) or practice_profile()


def save_profile(p):
    pfcam._write_json(_profile_path(p["id"]), p)


def size_key(p):
    return SIZE_KEY.format(**p["mode"])


def lens_of(p):
    return (p.get("lenses") or {}).get(size_key(p))


def field_of(p):
    return (p.get("fields") or {}).get(size_key(p))


def setup():
    s = pfcam._read_json(pfcam.folder("setup.json"), {})
    return s if isinstance(s, dict) else {}


def save_setup(changes):
    s = setup()
    s.update(changes)
    pfcam._write_json(pfcam.folder("setup.json"), s)
    return s


def accuracy(p):
    f = field_of(p)
    return (f or {}).get("accuracy")


# ---------------------------------------------------------------------------- the season

def _season_key():
    s = setup()
    keys = [x["key"] for x in pfcam.seasons()]
    return s.get("season") if s.get("season") in keys else (keys[0] if keys else None)


def _variant():
    v = setup().get("variant")
    return v if v in ("welded", "andymark") else (HOOKS["variant"]() or "welded")


def layout_entry(key=None, variant=None):
    key, variant = key or _season_key(), variant or _variant()
    if not key:
        return None
    every = fieldsurvey.layouts()
    return (next((L for L in every if L["key"] == f"{key}-{variant}"), None)
            or next((L for L in every if L["key"] == key), None)
            or next((L for L in every if L["key"].startswith(key + "-")), None))


def load_layout(key=None, variant=None):
    L = layout_entry(key, variant)
    if not L:
        return None, None
    return fieldframe.load_layout(L["path"]), L


def alliance():
    a = setup().get("alliance")
    return a if a in ("blue", "red") else "blue"


def area(al=None, layout=None):
    """The practice field: the alliance's wall to 10 ft past the center line, the field's width (a half
    field plus about 10 ft, the doc's space)."""
    al = al or alliance()
    f = (layout or {}).get("field") or {"length": 16.541, "width": 8.069}
    L, W = float(f["length"]), float(f["width"])
    reach = L / 2 + 10 * 0.3048
    return (0.0, reach, 0.0, W) if al == "blue" else (L - reach, L, 0.0, W)


def _inside(x, y, box, margin=0.0):
    return box[0] - margin <= x <= box[1] + margin and box[2] - margin <= y <= box[3] + margin


def field_model():
    """The season's marks and elements for this alliance, inside the practice area, with the
    official places the robot's layout gives (its variant)."""
    key = _season_key()
    d = pfcam.season(key)
    if not d:
        return None
    layout, L = load_layout(key)
    r = pfcam.resolved(d, layout, alliance(), (get_profile().get("targets") or {}).get("marker", "large"))
    box = area(layout=layout)
    r["marks"] = [m for m in r["marks"] if _inside(m["x"], m["y"], box)]
    r["elements"] = [e for e in r["elements"] if _inside(e["official"][0], e["official"][1], box, 0.3)]
    r["area"] = box
    r["layout_key"] = L["key"] if L else None
    r["field"] = (layout or {}).get("field")
    r["pairs"] = pfcam.mark_pairs(r["marks"])
    r["custom"] = [m for m in setup().get("custom_marks") or [] if isinstance(m, dict)]
    r["marks"] += r["custom"]
    r["lines"] = [n for n in r["lines"] if box[0] <= (n["x0"] + n["x1"]) / 2 <= box[1]]
    r["tape"] = tape_plan(r, layout)
    return r


# ---------------------------------------------------------------------------- decision 387: by tape measure

def tape_plan(fm, layout):
    """What to measure with a tape measure, and what each number should be: for every element, the floor
    under one or two of its tags; for every tape line, its edge nearer the wall, at both ends."""
    tags = pfcam.tag_poses(layout) if layout else {}
    L, W = float((layout or {}).get("field", {}).get("length", 16.541)), float((layout or {}).get("field", {}).get("width", 8.069))
    wall = alliance()
    els, lines = [], []
    for e in fm["elements"]:
        rows, rail = [], pfcam.rail_of(e["official"][1], W)[0]      # one guardrail for the whole element
        for i in pfcam.tape_tags(e, tags):
            x, y, z, _ = tags[i]
            across = y if rail == "bottom" else W - y
            rows.append({"tag": i, "wall_m": pfcam.from_wall(x, wall, L), "rail": rail, "rail_m": across, "up_m": z})
        els.append({"id": e["id"], "name": e["name"], "tags": rows})
    for n in fm["lines"]:
        # Only lines across the field so far (every one in 2026): measured from the alliance's own wall.
        if abs(n["x1"] - n["x0"]) > 0.05:
            continue
        lines.append({"id": n["id"], "name": n["name"], "how": n.get("how") or "",
                      "edge_m": pfcam.from_wall(n["x0"], wall, L) - float(n.get("width", 0.0508)) / 2})
    return {"wall": wall, "length": L, "width": W, "elements": els, "lines": lines}


def _tape_got(kind):
    """The numbers typed for this field (season, variant and alliance), in inches as they were typed."""
    t = setup().get("tape") or {}
    return dict(((t.get(f"{_season_key()}|{_variant()}|{alliance()}") or {}).get(kind)) or {})


def tape_results(fm=None):
    """What the numbers typed so far say: elements, tape lines and the floor marks' diagonals. No camera,
    no OpenCV: the rows are the camera's own, so Save takes either."""
    fm = fm or field_model()
    if not fm:
        return None
    plan, st = fm["tape"], pfcam.load_settings()
    L, W, wall = plan["length"], plan["width"], plan["wall"]
    layout, _ = load_layout()
    tags = pfcam.tag_poses(layout) if layout else {}
    typed = _tape_got("elements")
    rows = []
    for e, p in zip(fm["elements"], plan["elements"]):
        got = {}
        for t in p["tags"]:
            v = typed.get(str(t["tag"])) or {}
            if v.get("wall") is None or v.get("rail") is None:
                continue
            y = v["rail"] * pfcam.IN
            got[t["tag"]] = (pfcam.from_wall(v["wall"] * pfcam.IN, wall, L), y if t["rail"] == "bottom" else W - y)
        rows.append(pfcam.tape_element(e, tags, got, st["field_m"], st["field_deg"]))
    lines, typed_l = [], _tape_got("lines")
    by_id = {n["id"]: n for n in fm["lines"]}
    for p in plan["lines"]:
        n, v = by_id[p["id"]], typed_l.get(p["id"]) or {}
        half = float(n.get("width", 0.0508)) / 2
        pts = [(pfcam.from_wall(v[k] * pfcam.IN + half, wall, L), y) for k, y in (("bottom", 0.3), ("top", W - 0.3)) if v.get(k) is not None]
        lines.append(pfcam.line_check(n, pts, st["field_m"]))
    names = {m["id"]: m["name"] for m in fm["marks"]}
    marks = pfcam.check_pairs(fm["pairs"], {k: v * pfcam.IN for k, v in _tape_got("marks").items()}, names, st["target_m"])
    return {"elements": {"rows": rows, "tol_m": st["field_m"], "tol_deg": st["field_deg"]},
            "lines": {"rows": lines, "tol_m": st["field_m"]}, "marks": marks,
            "typed": {k: _tape_got(k) for k in ("elements", "lines", "marks")}}


def _inches(v, most):
    """A number typed in inches, or None for an empty box. Raises ValueError for anything else."""
    if v is None or str(v).strip() == "":
        return None
    f = float(v)
    if not (math.isfinite(f) and -24.0 <= f <= most):
        raise ValueError(v)
    return f


def api_tape(body):
    """Numbers from a tape measure: {"kind": "elements", "got": {tag: {"wall", "rail"}}}, {"kind": "lines",
    "got": {line: {"bottom", "top"}}} or {"kind": "marks", "got": {"a|b": distance}}, in inches. Kept with
    the field's setup, so closing the page loses nothing."""
    bad = _need(cv=False)
    if bad:
        return bad
    b = body or {}
    kind, got = b.get("kind"), b.get("got")
    fm = field_model()
    if not fm:
        return {"ok": False, "error": "No practice-field file for this season (tools/slothtune/fields)."}
    plan = fm["tape"]
    known = {"elements": {str(t["tag"]) for e in plan["elements"] for t in e["tags"]}, "lines": {n["id"] for n in plan["lines"]},
             "marks": {f"{a}|{b_}" for a, b_, _ in fm["pairs"]}}
    if kind not in known or not isinstance(got, dict) or not set(got) <= known[kind]:
        return {"ok": False, "error": "Nothing on this field by that name."}
    most = (plan["length"] + plan["width"]) / pfcam.IN
    clean = {}
    try:
        for k, v in got.items():
            if kind == "marks":
                n = _inches(v, most)
                if n is not None:
                    clean[k] = n
            else:
                keys = ("wall", "rail") if kind == "elements" else ("bottom", "top")
                n = {q: _inches((v or {}).get(q), most) for q in keys}
                if any(x is not None for x in n.values()):
                    clean[k] = n
    except (TypeError, ValueError, AttributeError):
        return {"ok": False, "error": "Each one is a number of inches, from the wall or guardrail it names."}
    with _LOCK:
        t = dict(setup().get("tape") or {})
        key = f"{_season_key()}|{_variant()}|{alliance()}"
        t[key] = dict(t.get(key) or {}, **{kind: clean})
        save_setup({"tape": t})
    return dict(tape_results(), ok=True)


def api_lines(_body):
    """The field's tape lines, checked by the ceiling camera: a printed floor target slid up against each
    line's tape, near both ends. The targets that placed the camera don't count (it was fitted to them)."""
    bad = _need()
    if bad:
        return bad
    V = _cv()
    p = get_profile()
    lens, fld = lens_of(p), field_of(p)
    if not (lens and fld):
        return {"ok": False, "error": "Calibrate the lens (step 2) and the camera over the field (step 3) first."}
    fm = field_model()
    if not (fm and fm["lines"]):
        return {"ok": False, "error": "This season's practice-field file lists no tape lines."}
    placed = {int(t["id"]) for t in fld.get("targets") or []}
    tags, why = _detect_now(p, set(pfcam.FLOOR_IDS) - placed)
    if tags is None:
        return {"ok": False, "error": why}
    size = (p.get("targets") or {}).get("floor", "large")
    paper = pfcam.PAPER[pfcam.FLOOR_SIZES[size if size in pfcam.FLOOR_SIZES else "large"]["paper"]]
    st = pfcam.load_settings()
    pts, used = {n["id"]: [] for n in fm["lines"]}, {n["id"]: [] for n in fm["lines"]}
    for t in _masked(p, tags):
        sheet = V.tag_on_plane(lens, fld["pose"], t["corners"], 0.0)
        near = [(abs(q[0] - n["x0"]) + abs(q[1] - sheet[1]), n["id"], q) for n in fm["lines"] for q in [pfcam.on_line(n, sheet, paper)] if q]
        if near:
            _, lid, q = min(near)
            pts[lid].append(q)
            used[lid].append(t["id"])
    rows = [dict(pfcam.line_check(n, pts[n["id"]], st["field_m"]), targets=used[n["id"]]) for n in fm["lines"]]
    STATE["lines"] = _jsonable({"rows": rows, "when": time.time(), "tol_m": st["field_m"], "accuracy": fld.get("accuracy")})
    return dict(STATE["lines"], ok=True)


# ---------------------------------------------------------------------------- the Practice camera's scene
# A known answer: the floor targets on these marks, and the elements off by these (x in, y in, turn deg).
PRACTICE_MARKS = {100: "blue-1", 101: "blue-2", 102: "blue-3", 103: "blue-4", 104: "center-bottom", 105: "center-top"}
# Decision 387: the center line's tape is laid 2 in too far at its bottom end, the starting line's right.
PRACTICE_LINES = {"center-line": ((106, 0.75, 1.75), (107, 7.30, 0.0)), "blue-start": ((108, 2.60, 0.0), (109, 5.45, 0.0))}
PRACTICE_OFF = {"blue-hub": (3.0, -1.0, 2.0), "blue-trench-top": (0.0, 0.0, 3.0), "blue-tower": (0.0, 2.5, 0.0)}


def _practice_frame(scene, k):
    V = _cv()
    lens = V.PRACTICE_LENS
    p = get_profile(PRACTICE_ID)
    if scene == "board":
        kind = (p.get("targets") or {}).get("board", "letter")
        poses = V.board_poses(lens, kind, 16)
        return V.board_scene(lens, kind, poses[k % len(poses)], ss=2, noise=0.0)
    d = pfcam.season("2026-rebuilt")
    layout, _ = load_layout("2026-rebuilt", "welded")
    r = pfcam.resolved(d, layout, "blue")
    marks = {m["id"]: m for m in r["marks"]}
    sheets = [(tid, pfcam.FLOOR_SIZES["large"]["tag_in"] * pfcam.IN, marks[mid]["x"], marks[mid]["y"], 15.0 * (tid - 100))
              for tid, mid in PRACTICE_MARKS.items() if mid in marks]
    extra = []
    _, np = V._cv()
    paper = pfcam.PAPER[pfcam.FLOOR_SIZES["large"]["paper"]]
    for n in r["lines"]:
        at = PRACTICE_LINES.get(n["id"])
        if not at:
            continue
        (_, ya, da), (_, yb, db) = at
        for tid, y, d in at:      # each sheet's long edge against the tape's blue side, the paper's top toward the top guardrail
            sheets.append((tid, pfcam.FLOOR_SIZES["large"]["tag_in"] * pfcam.IN, n["x0"] + d * pfcam.IN - (paper[0] / 2 + 1.0) * pfcam.IN, y, 90.0))
        k = (db - da) * pfcam.IN / (yb - ya)
        x0, x1 = n["x0"] + da * pfcam.IN + k * (n["y0"] - ya), n["x0"] + da * pfcam.IN + k * (n["y1"] - ya)
        strip = np.full((int(math.dist((x0, n["y0"]), (x1, n["y1"])) / 0.0254), 2), 225 if n.get("color") == "white" else 135, dtype=np.uint8)
        extra.append(V.sheet_layer(strip, (x0 + x1) / 2, (n["y0"] + n["y1"]) / 2, math.degrees(math.atan2(n["y1"] - n["y0"], x1 - x0)), 0.0254, z=0.0001))
    for e in r["elements"]:
        dx, dy, dt = PRACTICE_OFF.get(e["id"], (0.0, 0.0, 0.0))
        pose = (e["official"][0] - dx * pfcam.IN, e["official"][1] - dy * pfcam.IN, e["official"][2] - dt)
        for mk in e["markers"]:
            x, y, yaw = pfcam.compose(pose, pfcam.marker_local(mk))
            sheets.append((mk["id"], pfcam.MARKER_TAG_IN * pfcam.IN, x, y, yaw))
        bx = e.get("box") or [0, 0, 0, 0]
        w, h = max(2, int((bx[1] - bx[0]) / 0.01)), max(2, int((bx[3] - bx[2]) / 0.01))
        img = np.full((h, w), 150 if e["alliance"] == "blue" else 120, dtype=np.uint8)
        # the element's box, lying on the floor (the picture's top toward the element's own +x)
        cx, cy = pfcam.compose(pose, ((bx[0] + bx[1]) / 2, (bx[2] + bx[3]) / 2, 0.0))[:2]
        extra.append(V.sheet_layer(np.ascontiguousarray(np.rot90(img)), cx, cy, pose[2], 0.01, z=0.0002))
    return V.floor_scene(lens, V.practice_pose(), sheets, ss=1, noise=0.0, extra=extra)


def practice_truth():
    """The Practice camera's own numbers: its lens and where it hangs (to compare a student's result)."""
    V = _cv()
    return {"lens": V.PRACTICE_LENS, "pose": V.practice_pose(), "mount": V.mount(V.practice_pose()), "marks": PRACTICE_MARKS,
            "off_in": PRACTICE_OFF}


# ---------------------------------------------------------------------------- the camera

def _open(p):
    """Opens the profile's source in the grabber (if it isn't already)."""
    src = p.get("source") or {}
    desc = json.dumps([p["id"], src, p.get("mode")], sort_keys=True)
    if G.is_open() and G.desc == desc:
        return None
    kind = src.get("kind")
    try:
        if kind == "usb":
            s = pfcam_src.UsbSource(src.get("index", 0), p.get("mode"), p.get("controls"))
        elif kind == "file":
            s = pfcam_src.FileSource(str(src.get("path") or ""))
        else:
            s = pfcam_src.SynthSource(_practice_frame)
            s.scene = STATE["scene"]
            s.board_k = len(STATE["views"]) % 16      # reopened partway: the board's next place, not its first again
            s.set_controls(p.get("controls") or {})
    except Exception as e:  # noqa: BLE001 - a camera that won't open says why
        return str(e)
    G.open(s, desc)
    return None


def _frame(wait_s=3.0):
    p = get_profile()
    why = _open(p)
    if why:
        return None, why
    src = G.src
    if getattr(src, "kind", "") == "synthetic":
        G.touch()                  # in use: it closes only when nobody asks
        return src.read(), None    # made on asking: never a frame from before the board moved
    f, _ = G.latest(wait_s)
    return (f, None) if f is not None else (None, G.error or "No picture from the camera yet.")


def _summary(p):
    lens, fld = lens_of(p), field_of(p)
    return {"id": p["id"], "name": p["name"], "source": p.get("source"), "mode": p.get("mode"), "controls": p.get("controls") or {},
            "detect": p.get("detect") or {}, "targets": p.get("targets") or {},
            "lens": {k: lens[k] for k in ("model", "rms_px", "when", "views", "other") if k in lens} if lens else None,
            "lens_sizes": sorted((p.get("lenses") or {}).keys()),
            "field": {k: fld[k] for k in ("mount", "rms_m", "targets", "accuracy", "when", "n") if k in fld} if fld else None,
            "size": size_key(p)}


def api_state(_q=None):
    s = pfcam.load_settings()
    out = {"ok": True, "enabled": s["enabled"], "settings": s, "tolerances": {k: list(v) for k, v in pfcam.TOLERANCES.items()}}
    if not s["enabled"]:
        return out      # off: nothing of it but the switch
    why = _missing()
    out["missing"] = why
    p = get_profile()
    st = setup()
    fm = field_model()      # no OpenCV needed: the tape measure's half works without it (decision 387)
    out.update(tape=tape_results(fm), lines=STATE.get("lines"))
    out.update(profiles=[{"id": x["id"], "name": x["name"], "kind": (x.get("source") or {}).get("kind")} for x in profiles()],
               profile=_summary(p), seasons=[{"key": x["key"], "label": x["label"], "checked": x["checked"]} for x in pfcam.seasons()],
               season=_season_key(), alliance=alliance(), variant=_variant(), setup={k: st.get(k) for k in ("floor_assign", "saved", "elements_saved")},
               model=fm, robots=pfcam.load_robots(), robot_ids=[pfcam.ROBOT_IDS.start, pfcam.ROBOT_IDS.stop - 1],
               floor_ids=[pfcam.FLOOR_IDS.start, pfcam.FLOOR_IDS.stop - 1], boards={k: {kk: v[kk] for kk in ("name", "use", "square_mm", "marker_mm", "squares")} for k, v in pfcam.BOARDS.items()},
               floor_sizes=pfcam.FLOOR_SIZES, marker_sizes=pfcam.MARKER_SIZES, views=len(STATE["views"]), coverage=_coverage(p) if not why else None,
               lens_fit=_fit_summary(STATE["lens_fit"]), floor=STATE["floor"], elements=STATE["elements"], check=STATE["check"] or st.get("check"),
               floor_limit=pfcam.accuracy_floor(accuracy(p)), open=G.is_open(), project=bool(HOOKS["project"]()))
    return out


def _need(enabled=True, cv=True):
    if enabled and not pfcam.enabled():
        return {"ok": False, "error": "The practice field camera is off: turn it on in Help > Settings."}
    if cv:
        why = _missing()
        if why:
            return {"ok": False, "error": why}
    return None


def api_settings(body):
    p = get_profile() if pfcam.enabled() else None
    s, errors = pfcam.save_settings(body or {}, accuracy(p) if p else None)
    if errors:
        return {"ok": False, "error": " ".join(errors)}
    if not s["enabled"]:
        G.close()
    return {"ok": True, "settings": s}


def api_source(body):
    """Picks or changes the camera: {"profile"} to switch, or {"new": {"kind", "index"|"path", "name"}}, or
    {"mode"}, {"controls"}, {"detect"}, {"targets"}, {"name"} on the one in use."""
    bad = _need()
    if bad:
        return bad
    body = body or {}
    msg = ""
    with _LOCK:
        if body.get("profile"):
            if not any(x["id"] == body["profile"] for x in profiles()):
                return {"ok": False, "error": "No camera profile by that name."}
            save_setup({"profile": body["profile"]})
            _reset_work()
        if body.get("new"):
            n = body["new"]
            kind = n.get("kind")
            if kind not in ("usb", "file"):
                return {"ok": False, "error": "A USB camera or a file."}
            src = {"kind": kind}
            if kind == "usb":
                src["index"] = int(n.get("index") or 0)
            else:
                path = str(n.get("path") or "").strip().strip('"')
                if not os.path.exists(path):
                    return {"ok": False, "error": "No file or folder at that path."}
                src["path"] = path
            p = {"id": uuid.uuid4().hex[:8], "name": str(n.get("name") or (f"USB camera {src.get('index')}" if kind == "usb" else os.path.basename(src["path"]))).strip()[:40],
                 "source": src, "mode": {"width": 1920, "height": 1080, "fps": 30}, "controls": {}, "detect": {},
                 "targets": dict(practice_profile()["targets"]), "lenses": {}, "fields": {}}
            G.close()
            try:
                s = pfcam_src.UsbSource(src["index"]) if kind == "usb" else pfcam_src.FileSource(src["path"])
                m = s.mode()
                s.close()
                if m.get("width"):
                    p["mode"] = {"width": m["width"], "height": m["height"], "fps": m.get("fps") or 30}
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": str(e)}
            save_profile(p)
            save_setup({"profile": p["id"]})
            _reset_work()
        p = get_profile()
        if "name" in body and str(body["name"]).strip():
            p["name"] = str(body["name"]).strip()[:40]
        if body.get("mode"):
            m = body["mode"]
            try:
                new = {"width": int(m["width"]), "height": int(m["height"]), "fps": float(m.get("fps") or 30)}
            except (KeyError, TypeError, ValueError):
                return {"ok": False, "error": "A mode is a width, a height and a frame rate."}
            old = size_key(p)
            p["mode"] = new
            if size_key(p) != old:
                _reset_work()
                if (p.get("lenses") or {}).get(old) and not lens_of(p):
                    msg = (f"The lens was calibrated at {old}: at {size_key(p)} it must be calibrated again (step 2), and "
                           "the camera placed over the field again (step 3). The calibration for "
                           f"{old} is kept, for going back to it.")
            G.close()
        if isinstance(body.get("controls"), dict):
            c = {k: float(v) for k, v in body["controls"].items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
            p.setdefault("controls", {}).update(c)
            src = G.src
            if src is not None and hasattr(src, "set_controls"):
                try:
                    src.set_controls(c)
                except Exception:  # noqa: BLE001
                    pass
        if isinstance(body.get("detect"), dict):
            p["detect"] = _cv().detect_settings({**(p.get("detect") or {}), **body["detect"]})
        if isinstance(body.get("targets"), dict):
            t = dict(p.get("targets") or {})
            for k, v in body["targets"].items():
                if k in ("board",) and v in pfcam.BOARDS:
                    t[k] = v
                elif k in ("floor", "marker") and v in pfcam.FLOOR_SIZES:
                    t[k] = v
                elif k in ("board_ruler_mm", "floor_ruler_mm") and isinstance(v, (int, float)) and 80 <= v <= 120:
                    t[k] = float(v)
            if t.get("board") != (p.get("targets") or {}).get("board"):
                STATE["views"] = []
            p["targets"] = t
        if p["id"] != PRACTICE_ID or body.get("save_practice", True):
            save_profile(p)
    return dict(api_state(), message=msg)


def _reset_work():
    STATE.update(views=[], floor=None, elements=None, lines=None, lens_fit=None)
    G.close()


def api_cameras(_body):
    bad = _need()
    if bad:
        return bad
    G.close()
    return {"ok": True, "cameras": pfcam_src.find_usb()}


def api_modes(_body):
    bad = _need()
    if bad:
        return bad
    p = get_profile()
    if (p.get("source") or {}).get("kind") != "usb":
        return {"ok": True, "modes": [dict(p["mode"], fps=[p["mode"].get("fps") or 0])], "controls": p.get("controls") or {}}
    G.close()
    try:
        s = pfcam_src.UsbSource(p["source"].get("index", 0))
        try:
            return {"ok": True, "modes": s.modes(), "controls": s.controls()}
        finally:
            s.close()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}


def api_close(_body):
    G.close()
    return {"ok": True}


def api_scene(body):
    """Which step is showing: the Practice camera shows the board in step 2, the field otherwise."""
    STATE["scene"] = "board" if (body or {}).get("step") == "lens" else "field"
    src = G.src
    if src is not None and getattr(src, "kind", "") == "synthetic":
        src.scene = STATE["scene"]
    return {"ok": True}


def api_light(_body):
    """The shortest exposure that still sees the tags (for a moving robot), like New field's Light: each
    exposure from short to long, counting the tags seen; the shortest that sees nearly as many as the
    best is kept."""
    bad = _need()
    if bad:
        return bad
    V = _cv()
    p = get_profile()
    why = _open(p)
    if why:
        return {"ok": False, "error": why}
    src = G.src
    steps = ([(v, f"{v:g} ms") for v in (1, 2, 4, 8, 16)] if src.kind == "synthetic"
             else [(v, f"{1000 * 2.0 ** v:.2f} ms") for v in range(-13, -4)] if src.kind == "usb" else [])
    if not steps:
        return {"ok": False, "error": "A file has no exposure to set."}
    rows = []
    for v, words in steps:
        src.set_controls({"exposure": v})
        time.sleep(0.3)
        frames = G.frames(3)
        n = max((len(V.detect_tags(f, p.get("detect"))) for f in frames), default=0)
        rows.append({"exposure": v, "words": words, "tags": n})
    best = max(r["tags"] for r in rows)
    if not best:
        src.set_controls({"exposure": (p.get("controls") or {}).get("exposure", steps[len(steps) // 2][0])})
        return {"ok": False, "error": "No tags seen at any exposure: put floor targets in view first.", "rows": rows}
    pick = next(r for r in rows if r["tags"] >= 0.9 * best)
    src.set_controls({"exposure": pick["exposure"]})
    p.setdefault("controls", {})["exposure"] = pick["exposure"]
    save_profile(p)
    return {"ok": True, "rows": rows, "pick": pick,
            "message": f"Exposure {pick['words']}: the shortest that sees {pick['tags']} of the {best} tags. Raise the gain if the picture is too dark to see."}


# ---------------------------------------------------------------------------- C1: the lens

def _board(p):
    t = p.get("targets") or {}
    return _cv().board(t.get("board", "letter"), t.get("board_ruler_mm", 100.0))


def _coverage(p):
    V = _cv()
    return V.coverage(STATE["views"], [p["mode"]["width"], p["mode"]["height"]])


def api_lens_capture(_body):
    """Takes the board's picture now: kept as a view when enough of its corners show."""
    bad = _need()
    if bad:
        return bad
    V = _cv()
    p = get_profile()
    STATE["scene"] = "board"
    api_scene({"step": "lens"})
    f, why = _frame()
    if f is None:
        return {"ok": False, "error": why}
    brd = _board(p)
    got = V.detect_board(f, brd)
    if not got:
        return {"ok": False, "error": "The board isn't in the picture, or too little of it: hold it so the camera sees it whole and sharp.",
                "coverage": _coverage(p)}
    if (f.shape[1], f.shape[0]) != (p["mode"]["width"], p["mode"]["height"]):
        p["mode"].update(width=int(f.shape[1]), height=int(f.shape[0]))
        save_profile(p)
    corners, ids = got
    v = {"corners": corners.tolist(), "ids": ids.tolist(), "tilt": V.tilt_of(brd, corners, ids), "n": len(ids)}
    for old in STATE["views"]:
        if len(old["ids"]) == len(v["ids"]) and max(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(old["corners"], v["corners"])) < 3:
            return {"ok": False, "error": "That's the same view as before: move the board somewhere new.", "coverage": _coverage(p)}
    STATE["views"].append(v)
    if getattr(G.src, "kind", "") == "synthetic":
        G.src.advance()     # the practice board moves on to its next place
    # the still stays on this laptop, for a calibration to be checked again (never in git, never shared)
    try:
        folder = pfcam_src.stills_folder(p["id"])
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, f"view-{len(STATE['views']):02d}.jpg"), "wb") as fh:
            fh.write(V.jpeg(f, 90))
    except OSError:
        pass
    return {"ok": True, "views": len(STATE["views"]), "corners": len(ids), "tilt": v["tilt"], "coverage": _coverage(p)}


def api_lens_reset(body):
    drop = (body or {}).get("drop")
    if isinstance(drop, list) and drop:
        keep = [v for i, v in enumerate(STATE["views"]) if i + 1 not in set(int(x) for x in drop)]
        STATE["views"] = keep
    else:
        STATE["views"] = []
    STATE["lens_fit"] = None
    p = get_profile()
    return {"ok": True, "views": len(STATE["views"]), "coverage": _coverage(p) if not _missing() else None}


def _fit_summary(fit):
    if not fit:
        return None
    out = {"pick": fit.get("pick"), "why_not": fit.get("why_not") or [], "worst": fit.get("worst") or [], "errors": fit.get("errors") or {}}
    for m in ("pinhole", "fisheye"):
        f = fit.get(m)
        out[m] = {"rms_px": f["rms_px"], "fx": f["K"][0][0], "fy": f["K"][1][1], "per_view": f["per_view"]} if f else None
    return out


def api_lens_fit(_body):
    bad = _need()
    if bad:
        return bad
    V = _cv()
    p = get_profile()
    if len(STATE["views"]) < 4:
        return {"ok": False, "error": f"{len(STATE['views'])} views: take at least {V.MIN_VIEWS} first."}
    views = [{"corners": V._cv()[1].array(v["corners"]), "ids": V._cv()[1].array(v["ids"]), "tilt": v["tilt"]} for v in STATE["views"]]
    fit = V.fit_lens(_board(p), views, [p["mode"]["width"], p["mode"]["height"]])
    STATE["lens_fit"] = fit
    return {"ok": bool(fit.get("pick")), "fit": _fit_summary(fit), "coverage": _coverage(p),
            "error": "" if fit.get("pick") else " ".join(fit.get("why_not") or [])}


def api_lens_save(body):
    bad = _need()
    if bad:
        return bad
    fit = STATE["lens_fit"]
    model = (body or {}).get("model") or (fit or {}).get("pick")
    if not fit or not fit.get(model):
        return {"ok": False, "error": "Fit the lens first."}
    with _LOCK:
        p = get_profile()
        lens = dict(fit[model])
        lens.pop("per_view", None)
        other = "fisheye" if model == "pinhole" else "pinhole"
        lens.update(when=time.time(), views=len(STATE["views"]), board=(p.get("targets") or {}).get("board"),
                    other={"model": other, "rms_px": fit[other]["rms_px"]} if fit.get(other) else None)
        p.setdefault("lenses", {})[size_key(p)] = lens
        # a new lens moves where the camera is over the field: that calibration is done again
        (p.get("fields") or {}).pop(size_key(p), None)
        save_profile(p)
    STATE["floor"] = None
    return {"ok": True, "lens": {k: lens[k] for k in ("model", "rms_px", "when", "views", "other")},
            "message": f"Saved: {model} lens, {lens['rms_px']:.2f} px." + ("" if lens["rms_px"] < pfcam.LENS_GOOD_PX else
                                                                         " Over 0.5 px: the measurements on the floor will be rougher.")}


# ---------------------------------------------------------------------------- C2: over the field

def _detect_now(p, ids, count=5):
    V = _cv()
    STATE["scene"] = "field"
    api_scene({"step": "floor"})
    why = _open(p)
    if why:
        return None, why
    src = G.src
    frames = [src.read()] if getattr(src, "kind", "") == "synthetic" else G.frames(count)
    if not frames:
        return None, G.error or "No picture from the camera."
    tags = V.average_tags([V.detect_tags(f, p.get("detect"), ids=ids) for f in frames])
    return tags, None


def _masked(p, tags, z_of=lambda i: 0.0):
    """Tags outside the practice area (plus the mask's margin) don't count, once the camera's place is known."""
    V = _cv()
    lens, fld = lens_of(p), field_of(p)
    d = V.detect_settings(p.get("detect"))
    if not (lens and fld and d["mask"]):
        return tags
    box = area()
    out = []
    for t in tags:
        x, y, _ = V.tag_on_plane(lens, fld["pose"], t["corners"], z_of(t["id"]))
        if _inside(x, y, box, d["mask_margin_m"]):
            out.append(t)
    return out


def api_floor_detect(_body):
    """Which floor targets the camera sees now, each with the mark it was on last time (or, on the
    Practice camera, the mark it is really on)."""
    bad = _need()
    if bad:
        return bad
    p = get_profile()
    if not lens_of(p):
        return {"ok": False, "error": "Calibrate the lens first (step 2): every floor measurement goes through it."}
    tags, why = _detect_now(p, set(pfcam.FLOOR_IDS))
    if tags is None:
        return {"ok": False, "error": why}
    last = setup().get("floor_assign") or {}
    hint = {str(k): v for k, v in PRACTICE_MARKS.items()} if p["id"] == PRACTICE_ID else {}
    rows = [{"id": t["id"], "px": [float(v) for v in t["corners"].mean(axis=0)], "side_px": t["side_px"], "frames": t["frames"],
             "mark": last.get(str(t["id"])) or hint.get(str(t["id"]))} for t in tags]
    STATE["floor"] = {"seen": rows, "solved": None}
    return {"ok": True, "seen": rows}


def api_floor_solve(body):
    """Fits the camera over the field from the targets seen and the mark each is on ({"assign": {id: mark}})."""
    bad = _need()
    if bad:
        return bad
    V = _cv()
    p = get_profile()
    lens = lens_of(p)
    if not lens:
        return {"ok": False, "error": "Calibrate the lens first (step 2)."}
    assign = {str(k): v for k, v in ((body or {}).get("assign") or {}).items() if v}
    fm = field_model()
    marks = {m["id"]: m for m in fm["marks"]} if fm else {}
    bad_marks = [v for v in assign.values() if v not in marks]
    if bad_marks:
        return {"ok": False, "error": f"No mark called {bad_marks[0]} on this field."}
    tags, why = _detect_now(p, set(int(k) for k in assign))
    if tags is None:
        return {"ok": False, "error": why}
    seen = [{"id": t["id"], "corners": t["corners"], "mark": marks[assign[str(t["id"])]]} for t in tags if str(t["id"]) in assign]
    missing = sorted(set(int(k) for k in assign) - {t["id"] for t in tags})
    sol = V.solve_floor(lens, seen)
    save_setup({"floor_assign": assign})
    if sol.get("error"):
        STATE["floor"] = {"seen": (STATE["floor"] or {}).get("seen") or [], "solved": None}
        return {"ok": False, "error": sol["error"]}
    st = pfcam.load_settings()
    acc = V.floor_accuracy(lens, sol["pose"], area(), sol["rms_m"])
    for r in sol["targets"]:
        worst = max(r["off_m"], r["loo_m"] or 0.0)
        r["flag"] = worst > st["target_m"]
    sol.update(accuracy=acc, when=time.time(), missing=missing,
               ok=not any(r["flag"] for r in sol["targets"]))
    STATE["floor"] = dict(STATE["floor"] or {}, solved=_jsonable(sol))
    out = _jsonable(sol)
    if p["id"] == PRACTICE_ID:
        out["truth"] = {"mount": V.mount(V.practice_pose())}
    return dict(out, ok=True, solved_ok=sol["ok"])


def _jsonable(o):
    _, np = _cv()._cv()
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, np.generic):
        return o.item()
    return o


def api_floor_save(_body):
    bad = _need()
    if bad:
        return bad
    sol = (STATE["floor"] or {}).get("solved")
    if not sol:
        return {"ok": False, "error": "Work out where the camera is first."}
    with _LOCK:
        p = get_profile()
        p.setdefault("fields", {})[size_key(p)] = {k: sol[k] for k in ("pose", "mount", "targets", "rms_m", "accuracy", "when", "n")}
        save_profile(p)
    save_setup({"floor_saved": time.time(), "check": None})
    STATE["check"] = None
    return {"ok": True, "message": "Saved: the camera's place over the field. Each session, the 30 s check says whether it moved."}


def api_marks(body):
    """The marks a person measured themselves (custom), added to the season's: {"marks": [{"name", "x_in", "y_in"}]}."""
    bad = _need(cv=False)
    if bad:
        return bad
    out = []
    for i, m in enumerate((body or {}).get("marks") or []):
        try:
            x, y = float(m["x_in"]) * pfcam.IN, float(m["y_in"]) * pfcam.IN
        except (KeyError, TypeError, ValueError):
            return {"ok": False, "error": f"Mark {i + 1}: x and y are numbers, in inches."}
        name = str(m.get("name") or f"My mark {i + 1}").strip()[:60]
        if not (-1 <= x <= 20 and -1 <= y <= 10):
            return {"ok": False, "error": f"{name}: not on the field."}
        out.append({"id": f"custom-{i + 1}", "alliance": "both", "name": name, "x": round(x, 4), "y": round(y, 4), "custom": True,
                    "how": "Measured by the team."})
    save_setup({"custom_marks": out})
    return {"ok": True, "marks": out}


def api_field_pick(body):
    """The season, the alliance color being set up and the field's variant (welded or AndyMark)."""
    bad = _need(cv=False)
    if bad:
        return bad
    ch = {}
    b = body or {}
    if b.get("season") in [x["key"] for x in pfcam.seasons()]:
        ch["season"] = b["season"]
    if b.get("alliance") in ("blue", "red"):
        ch["alliance"] = b["alliance"]
    if b.get("variant") in ("welded", "andymark"):
        ch["variant"] = b["variant"]
    save_setup(ch)
    STATE["elements"] = STATE["lines"] = None
    return api_state()


# ---------------------------------------------------------------------------- C3: the session check

def api_check(_body):
    bad = _need()
    if bad:
        return bad
    V = _cv()
    p = get_profile()
    lens, fld = lens_of(p), field_of(p)
    if not (lens and fld):
        return {"ok": False, "error": "Calibrate the lens (step 2) and the camera over the field (step 3) first."}
    tags, why = _detect_now(p, {t["id"] for t in fld["targets"]})
    if tags is None:
        return {"ok": False, "error": why}
    st = pfcam.load_settings()
    r = V.session_check(lens, fld["pose"], [{"id": t["id"], "px": t["px"], "mark": t["mark"]} for t in fld["targets"]],
                        tags, st["moved_m"], st["target_m"])
    r["when"] = time.time()
    STATE["check"] = _jsonable(r)
    save_setup({"check": STATE["check"]})
    return dict(STATE["check"], ok=True, passed=r["ok"])


# ---------------------------------------------------------------------------- A: the elements

def api_elements(_body):
    """Each element's readout from its marker sheets, now."""
    bad = _need()
    if bad:
        return bad
    V = _cv()
    p = get_profile()
    lens, fld = lens_of(p), field_of(p)
    if not (lens and fld):
        return {"ok": False, "error": "Calibrate the lens (step 2) and the camera over the field (step 3) first."}
    fm = field_model()
    if not fm:
        return {"ok": False, "error": "No practice-field file for this season (tools/slothtune/fields)."}
    heights = {mk["id"]: float(mk.get("z", 0.0)) for e in fm["elements"] for mk in e["markers"]}
    tags, why = _detect_now(p, set(heights))
    if tags is None:
        return {"ok": False, "error": why}
    tags = _masked(p, tags, lambda i: heights.get(i, 0.0))
    st = pfcam.load_settings()
    size = (p.get("targets") or {}).get("marker", "large")
    rows, _ = V.measure_elements(lens, fld["pose"], tags, fm["elements"], st["field_m"], st["field_deg"],
                                 noise_px=lens.get("rms_px"), tag_m=pfcam.MARKER_SIZES[size]["tag_in"] * pfcam.IN)
    STATE["elements"] = _jsonable({"rows": rows, "when": time.time(), "tol_m": st["field_m"], "tol_deg": st["field_deg"],
                                   "accuracy": fld.get("accuracy")})
    return dict(STATE["elements"], ok=True)


def api_layout(_body):
    """A3: the robot's field layout with every measured element's tags moved with it: its text, for the
    usual save preview (no robot needed, only a robot project to write into). {"source": "tape"}: from
    the tape measure's numbers instead of the camera's (decision 387)."""
    tape = (_body or {}).get("source") == "tape"
    bad = _need(cv=not tape)
    if bad:
        return bad
    if not HOOKS["project"]():
        return {"ok": False, "error": "Pick a robot project first (the header's Robot code): the layout is written into its files."}
    el = (tape_results() or {}).get("elements") if tape else STATE["elements"]
    found = {r["id"]: tuple(r["found"]) for r in (el or {}).get("rows") or [] if r.get("found")}
    if not found:
        return {"ok": False, "error": "Measure the elements first (step 4)" + (": no element has its numbers yet." if tape else ": no element's marker has been seen.")}
    fm = field_model()
    layout, L = load_layout()
    new, moved = pfcam.layout_with_elements(layout, fm["elements"], found)
    save_setup({"elements_saved": {"when": time.time(), "found": {k: list(v) for k, v in found.items()}, "layout": L["key"],
                                   "source": "tape" if tape else "camera"}})
    return {"ok": True, "text": json.dumps(new, indent=2) + "\n", "layout": L["key"], "elements": len(found),
            "moved": {str(k): {"in": v[0] / pfcam.IN, "deg": v[1]} for k, v in sorted(moved.items())}}


def api_robots(body):
    bad = _need(cv=False)
    if bad:
        return bad
    clean, errors = pfcam.save_robots((body or {}).get("robots"))
    if errors:
        return {"ok": False, "error": " ".join(errors[:4])}
    return {"ok": True, "robots": clean}


# ---------------------------------------------------------------------------- the pictures the page shows

_OVERLAY = {}


def _picture_for(season_key):
    try:
        with open(os.path.join(fieldsurvey.FIELDS, "pictures.json"), encoding="utf-8") as fh:
            pics = json.load(fh)
    except (OSError, ValueError):
        return None
    return next((x for x in pics if x.get("season") == season_key), None)


def _field_overlay_maps(lens, pose, out_w, out_h, pic, field_w):
    """For each pixel of the preview, where it falls on the field picture (cached per camera place)."""
    V = _cv()
    cv2, np = V._cv()
    key = (repr(pose), repr(lens["K"]), out_w, out_h, pic["src"])
    if key in _OVERLAY:
        return _OVERLAY[key]
    W, H = lens["size"]
    n = V._rays(lens, (W, H), 1)
    sx, sy = W / out_w, H / out_h
    ys = np.clip(((np.arange(out_h) + 0.5) * sy).astype(int), 0, H - 1)
    xs = np.clip(((np.arange(out_w) + 0.5) * sx).astype(int), 0, W - 1)
    nn = n[ys][:, xs]
    R, t = V.rot(pose)
    C = -R.T @ t
    d = nn[..., 0:1] * R.T[:, 0] + nn[..., 1:2] * R.T[:, 1] + R.T[:, 2]
    s = -C[2] / d[..., 2]
    x, y = C[0] + d[..., 0] * s, C[1] + d[..., 1] * s
    ppm, margin = float(pic.get("ppm", 100)), float(pic.get("margin", 0.5))
    col = ((x + margin) * ppm).astype(np.float32)
    row = ((field_w + margin - y) * ppm).astype(np.float32)
    img = cv2.imread(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", *pic["src"].split("/")), cv2.IMREAD_COLOR)
    if img is not None and pic.get("turned"):      # decision 388: drawn with the blue wall on the right
        img = cv2.rotate(img, cv2.ROTATE_180)
    if len(_OVERLAY) > 3:
        _OVERLAY.clear()
    _OVERLAY[key] = (col, row, img)
    return _OVERLAY[key]


def _poly_px(V, lens, pose, pts_xy, z=0.0, steps=8):
    pts = []
    for k in range(len(pts_xy)):
        a, b = pts_xy[k], pts_xy[(k + 1) % len(pts_xy)]
        for i in range(steps):
            f = i / steps
            pts.append([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, z])
    return V.project(lens, pose, pts)


def _box_xy(pose, box):
    return [pfcam.compose(pose, (bx, by, 0))[:2] for bx, by in ((box[0], box[2]), (box[1], box[2]), (box[1], box[3]), (box[0], box[3]))]


BLUE, RED, GREEN, ORANGE, WHITE, YELLOW = (230, 140, 40), (60, 60, 220), (90, 200, 90), (40, 150, 245), (245, 245, 245), (60, 220, 240)


def view_image(view, frame, p):
    """The live picture with what the step needs drawn on it, scaled for the page."""
    V = _cv()
    cv2, np = V._cv()
    h, w = frame.shape[:2]
    k = min(1.0, 1280.0 / w)
    out_w, out_h = int(w * k), int(h * k)
    img = cv2.resize(frame, (out_w, out_h), interpolation=cv2.INTER_AREA) if k < 1 else frame.copy()
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    lens, fld = lens_of(p), field_of(p)
    font, lw = cv2.FONT_HERSHEY_SIMPLEX, max(1, int(round(2 * k)))
    if view == "fixed":
        # Stuart 12-19: the lens-corrected picture: straight lines straight. Measurements never use it
        # (they undistort their own points); it is for people to look at.
        if lens:
            img = V.undistort_image(img, lens)
        return img

    def label(text, at, color):
        at = (int(at[0]), int(at[1]))
        cv2.putText(img, text, at, font, 0.55, (20, 20, 20), 4, cv2.LINE_AA)
        cv2.putText(img, text, at, font, 0.55, color, 1, cv2.LINE_AA)

    if view == "lens":
        cov = V.coverage(STATE["views"], [w, h])
        for r in range(3):
            for c in range(3):
                x0, y0, x1, y1 = int(c * out_w / 3), int(r * out_h / 3), int((c + 1) * out_w / 3), int((r + 1) * out_h / 3)
                if cov["cells"][r][c] >= V.CELL_CORNERS:
                    sub = img[y0:y1, x0:x1]
                    sub[:] = cv2.addWeighted(sub, 0.8, np.full_like(sub, GREEN), 0.2, 0)
                cv2.rectangle(img, (x0, y0), (x1 - 1, y1 - 1), WHITE, 1)
        got = V.detect_board(frame, _board(p))
        if got:
            for x, y in got[0]:
                cv2.circle(img, (int(x * k), int(y * k)), 3, YELLOW, -1, cv2.LINE_AA)
            label(f"{len(got[1])} corners", (10, out_h - 12), YELLOW)
        else:
            label("No board in view", (10, out_h - 12), ORANGE)
        return img
    if view in ("floor", "field"):
        ids = set(pfcam.FLOOR_IDS) | (set(pfcam.ELEMENT_IDS) if view == "field" else set())
        tags = V.detect_tags(frame, p.get("detect"), ids=ids)
        if view == "field" and lens and fld:
            fm = field_model()
            pic = _picture_for(fm["key"]) if fm else None
            if pic and fm.get("field"):
                col, row, src = _field_overlay_maps(lens, fld["pose"], out_w, out_h, pic, float(fm["field"]["width"]))
                if src is not None:
                    warped = cv2.remap(src, col, row, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
                    inside = (col >= 0) & (col < src.shape[1]) & (row >= 0) & (row < src.shape[0])
                    blend = cv2.addWeighted(img, 0.6, warped, 0.4, 0)
                    img[inside] = blend[inside]
            if fm:
                rows = {r["id"]: r for r in ((STATE["elements"] or {}).get("rows") or [])}
                for e in fm["elements"]:
                    color = BLUE if e.get("alliance") == "blue" else RED
                    bx = e.get("box")
                    if bx:
                        pp = (_poly_px(V, lens, fld["pose"], _box_xy(e["official"], bx)) * k).astype(np.int32)
                        cv2.polylines(img, [pp.reshape(-1, 1, 2)], True, color, lw, cv2.LINE_AA)
                    r = rows.get(e["id"])
                    if r and r.get("found") and bx:
                        good = r.get("ok")
                        pp = (_poly_px(V, lens, fld["pose"], _box_xy(r["found"], bx)) * k).astype(np.int32)
                        cv2.polylines(img, [pp.reshape(-1, 1, 2)], True, GREEN if good else ORANGE, lw + 1, cv2.LINE_AA)
                        c = V.project(lens, fld["pose"], [[r["found"][0], r["found"][1], 0]])[0] * k
                        label(f"{e['name']}: " + ("in place" if good else f"{r['off_m'] / pfcam.IN:.1f} in, {abs(r['dyaw_deg']):.1f} deg"),
                              (c[0] - 60, c[1]), GREEN if good else ORANGE)
                rows = {r["id"]: r for r in ((STATE.get("lines") or {}).get("rows") or [])}
                for n in fm["lines"]:
                    # The official tape, both its edges; green or orange once a target has checked it.
                    half, r = float(n.get("width", 0.0508)) / 2, rows.get(n["id"]) or {}
                    color = (GREEN if r.get("ok") else ORANGE) if r.get("n") else BLUE if n.get("color") == "blue" else RED if n.get("color") == "red" else WHITE
                    pp = (_poly_px(V, lens, fld["pose"], [[n["x0"] - half, n["y0"]], [n["x0"] + half, n["y0"]], [n["x1"] + half, n["y1"]],
                                                          [n["x1"] - half, n["y1"]]]) * k).astype(np.int32)
                    cv2.polylines(img, [pp.reshape(-1, 1, 2)], True, color, 1, cv2.LINE_AA)
                for m in fm["marks"]:
                    c = V.project(lens, fld["pose"], [[m["x"], m["y"], 0]])[0] * k
                    cv2.drawMarker(img, (int(c[0]), int(c[1])), WHITE, cv2.MARKER_CROSS, 14, 1, cv2.LINE_AA)
        solved = {r["id"]: r for r in (((STATE["floor"] or {}).get("solved") or {}).get("targets") or [])}
        for t in tags:
            q = (t["corners"] * k).astype(np.int32)
            floor_t = t["id"] in pfcam.FLOOR_IDS
            r = solved.get(t["id"])
            color = (ORANGE if r and r.get("flag") else GREEN if r else YELLOW) if floor_t else WHITE
            cv2.polylines(img, [q.reshape(-1, 1, 2)], True, color, lw, cv2.LINE_AA)
            text = f"{t['id']}" + (f"  {max(r['off_m'], r.get('loo_m') or 0) / pfcam.IN:.2f} in" if r else "")
            label(text, (q[:, 0].max() + 4, q[:, 1].min() + 6), color)
        if not tags:
            label("No floor targets in view" if view == "floor" else "No targets or markers in view", (10, out_h - 12), ORANGE)
        return img
    return img


def _token_ok(q):
    return hmac.compare_digest(str((q or {}).get("t", "")), HOOKS["token"])


def raw_stream(handler, q):
    """GET /api/pfcam/stream?view=…&t=token: the live picture as MJPEG, while the page keeps it open."""
    if not _token_ok(q) or not pfcam.enabled() or _missing():
        return handler._send(403, {"ok": False, "error": "refused"})
    V = _cv()
    p = get_profile()
    why = _open(p)
    if why:
        return handler._send(503, {"ok": False, "error": why})
    view = q.get("view") or "raw"
    handler.send_response(200)
    handler.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    last, end = None, time.monotonic() + 15 * 60
    try:
        while time.monotonic() < end and G.is_open():
            f, n = G.latest(wait_s=2.0, after=last)
            if f is None or n == last:
                continue
            last = n
            data = V.jpeg(view_image(view, f, get_profile()), 75)
            handler.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
            handler.wfile.flush()
            time.sleep(0.12)
    except (BrokenPipeError, ConnectionError, OSError):
        pass
    return None


def raw_still(handler, q):
    """GET /api/pfcam/still?view=…&t=token: one picture, as the stream would show it."""
    if not _token_ok(q) or not pfcam.enabled() or _missing():
        return handler._send(403, {"ok": False, "error": "refused"})
    V = _cv()
    f, why = _frame()
    if f is None:
        return handler._send(503, {"ok": False, "error": why})
    return handler._send(200, V.jpeg(view_image(q.get("view") or "raw", f, get_profile()), 85), "image/jpeg")


# ---------------------------------------------------------------------------- printed sheets

def _img_uri(png_bytes):
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode()


def _ruler(x_mm, y_mm):
    ticks = "".join(f'<line x1="{i}" y1="0" x2="{i}" y2="{5 if i % 10 == 0 else 3 if i % 5 == 0 else 2}" />' for i in range(0, 101))
    return (f'<svg class="ruler" style="left:{x_mm}mm;top:{y_mm}mm" width="104mm" height="12mm" viewBox="-2 -1 104 12">'
            f'<g stroke="#000" stroke-width="0.25">{ticks}<line x1="0" y1="0" x2="100" y2="0"/></g>'
            '<text x="0" y="10" font-size="3">0</text><text x="100" y="10" font-size="3" text-anchor="end">100 mm</text></svg>'
            f'<div class="small" style="left:{x_mm}mm;top:{y_mm + 12}mm">Measure this: 100 mm exactly, or the printer scaled the page.</div>')


PAGE_CSS = """
@page { margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font: 12pt system-ui, sans-serif; color: #000; background: #888; }
.page { position: relative; background: #fff; margin: 0 auto 10mm; overflow: hidden; break-after: page; }
.page > * { position: absolute; margin: 0; }
.tag { image-rendering: pixelated; }
.small { font-size: 10pt; }
.big { font-size: 22pt; font-weight: 700; }
.cut { border-top: 0.6mm dashed #000; }
.hair { background: #000; }
.note { background: #ffd; padding: 3mm; font-size: 11pt; position: static; max-width: 190mm; margin: 6mm auto; border: 1px solid #aa8; }
@media print { body { background: #fff; } .page { margin: 0; } .note { display: none; } }
"""


def _page(paper, inner):
    w, h = pfcam.PAPER[paper]
    return f'<section class="page" style="width:{w}in;height:{h}in">{inner}</section>'


def _doc(title, paper, pages, note):
    w, h = pfcam.PAPER[paper]
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{PAGE_CSS} @page {{ size: {w}in {h}in; }}</style></head><body>'
            f'<p class="note">{note} Print at <b>100% (actual size)</b>, not "fit to page", on {paper} paper. Then measure the 100 mm ruler.</p>'
            + "".join(pages) + "</body></html>")


def _hairs(cx_in, cy_in, half_in, w_in, h_in):
    """Crosshair lines through a tag's center, from just outside the tag to the sheet's edges."""
    gap = half_in + 0.25
    t = 0.5  # mm
    return "".join([
        f'<div class="hair" style="left:0;top:calc({cy_in}in - {t / 2}mm);width:{cx_in - gap}in;height:{t}mm"></div>',
        f'<div class="hair" style="left:{cx_in + gap}in;top:calc({cy_in}in - {t / 2}mm);width:{w_in - cx_in - gap}in;height:{t}mm"></div>',
        f'<div class="hair" style="top:0;left:calc({cx_in}in - {t / 2}mm);height:{cy_in - gap}in;width:{t}mm"></div>',
        f'<div class="hair" style="top:{cy_in + gap}in;left:calc({cx_in}in - {t / 2}mm);height:{h_in - cy_in - gap}in;width:{t}mm"></div>'])


def _tag(V, tag_id, cx_in, cy_in, size_in):
    return (f'<img class="tag" src="{_img_uri(V.png(V.tag_image(tag_id, 10)))}" alt="AprilTag {tag_id}" '
            f'style="left:{cx_in - size_in / 2}in;top:{cy_in - size_in / 2}in;width:{size_in}in;height:{size_in}in">')


def print_board(kind):
    V = _cv()
    b = pfcam.BOARDS[kind]
    cols, rows = b["squares"]
    bw, bh = cols * b["square_mm"], rows * b["square_mm"]
    uri = _img_uri(V.png(V.board_image(kind, px_per_mm=4)))
    info = (f'ChArUco board, {b["name"]}: {cols} x {rows} squares of {b["square_mm"]:g} mm, markers {b["marker_mm"]:g} mm, '
            f'AprilTag 36h11 from ID {pfcam.BOARD_FIRST_ID}. Sloth Tune: practice field camera.')
    paper = b["paper"]
    pw, ph = (v * 25.4 for v in pfcam.PAPER[paper])
    tx, ty = b["tiles"]
    pages = []
    if tx == 1 and ty == 1:
        left, top = (pw - bw) / 2, 30.0
        pages.append(_page(paper, f'<div class="small" style="left:12mm;top:10mm;width:{pw - 24}mm">{html.escape(info)} Tape it flat to something stiff.</div>'
                                  f'<img class="tag" src="{uri}" alt="ChArUco board" style="left:{left}mm;top:{top}mm;width:{bw}mm;height:{bh}mm">'
                                  + _ruler(12, top + bh + 8)))
    else:
        # tiles: each page shows its part of the board, 190 x 250 mm, with its row and column to tape them in order
        tw, th = (bw + tx - 1) / tx, (bh + ty - 1) / ty
        for r in range(ty):
            for c in range(tx):
                left, top = 12.0, 18.0
                pages.append(_page(paper, f'<div class="small" style="left:12mm;top:6mm;width:{pw - 24}mm">Tile row {r + 1} of {ty}, column {c + 1} of {tx}. '
                                          'Trim to the box and butt the edges together, squares lined up. ' + html.escape(info) + '</div>'
                                          f'<div style="left:{left}mm;top:{top}mm;width:{tw}mm;height:{th}mm;overflow:hidden;outline:0.3mm dashed #555">'
                                          f'<img class="tag" src="{uri}" alt="ChArUco board tile" style="position:absolute;left:{-c * tw}mm;top:{-r * th}mm;width:{bw}mm;height:{bh}mm"></div>'
                                          + _ruler(12, top + th + 4)))
    return _doc("ChArUco board", paper, pages, "The board for step 2, the lens.")


def print_floor(size, ids):
    V = _cv()
    f = pfcam.FLOOR_SIZES[size]
    paper = f["paper"]
    w, h = pfcam.PAPER[paper]
    s = f["tag_in"]
    pages = []
    for i in ids:
        cx, cy = w / 2, h / 2
        pages.append(_page(paper, _tag(V, i, cx, cy, s) + _hairs(cx, cy, s / 2, w, h)
                           + f'<div class="big" style="left:0.6in;top:0.5in">Floor target {i}</div>'
                           f'<div class="small" style="left:0.6in;top:1.05in;width:{w / 2 - 0.8}in">Crosshair on a floor mark: the lines along the tape. '
                           f'Tag {s:g} in, AprilTag 36h11. Sloth Tune: practice field camera.</div>'
                           + _ruler(15, (h - 1.05) * 25.4)))
    return _doc("Floor targets", paper, pages, "Floor targets for step 3 (and the 30 s check), and step 5's tape lines.")


def print_elements(fm, size="large"):
    V = _cv()
    ms = pfcam.MARKER_SIZES[size]
    paper = ms["paper"]
    w, h = pfcam.PAPER[paper]
    s, edge = ms["tag_in"], ms["edge_in"]
    cx, cy = w / 2, h - 2.0 - edge
    pages = []
    for e in fm["elements"]:
        for mk in e["markers"]:
            pages.append(_page(paper, f'<div class="big" style="left:0.6in;top:0.45in;width:{w - 1.2}in">{html.escape(e["name"])}</div>'
                               f'<div style="left:0.6in;top:1.0in;width:{w - 1.2}in">{html.escape(mk.get("where") or "")}</div>'
                               f'<div class="small" style="left:0.6in;top:2.05in">Marker {mk["id"]} · tag {s:g} in · {html.escape(fm.get("label") or "")}</div>'
                               + _tag(V, mk["id"], cx, cy, s)
                               + f'<div class="cut" style="left:0;top:{cy + edge}in;width:{w}in"></div>'
                               f'<div class="small" style="left:0.6in;top:{cy + edge + 0.08}in">Cut along the dashed line. This edge goes against the element.</div>'
                               + _ruler(15, 2.35 * 25.4)))
    return _doc("Element markers", paper, pages, "Element marker sheets for step 4: one per element (two for each hub).")


def print_robots(robots):
    V = _cv()
    pages, paper = [], "letter"
    if any(r["size_m"] / pfcam.IN > 6.5 for r in robots):
        paper = "tabloid"
    w, h = pfcam.PAPER[paper]
    for r in robots:
        s = r["size_m"] / pfcam.IN
        cx, cy = w / 2, h / 2 + 0.4
        pages.append(_page(paper, f'<div class="big" style="left:0.6in;top:0.45in">{html.escape(r["name"])}: tag {r["tag_id"]}</div>'
                           f'<div class="small" style="left:0.6in;top:1.0in;width:{w - 1.2}in">Flat on top of the robot, this way up: the arrow toward the robot\'s front. '
                           f'Tag {s:g} in across the black square. Measure its height above the floor and its offset from the robot\'s center once.</div>'
                           f'<div class="big" style="left:{cx - 0.2}in;top:{cy - s / 2 - 0.75}in">↑</div>'
                           + _tag(V, r["tag_id"], cx, cy, s) + _ruler(15, (h - 1.05) * 25.4)))
    return _doc("Robot tags", paper, pages, "Robot top tags (tracking them is a later part of the practice field camera).")


def raw_print(handler, q):
    """GET /api/pfcam/print?kind=board|floor|elements|robots&…&t=token: a page to print at true size."""
    if not _token_ok(q) or not pfcam.enabled():
        return handler._send(403, {"ok": False, "error": "refused"})
    why = _missing()
    if why:
        return handler._send(200, f"<p>{html.escape(why)}</p>".encode(), "text/html; charset=utf-8")
    kind = q.get("kind")
    try:
        if kind == "board":
            page = print_board(q.get("paper") if q.get("paper") in pfcam.BOARDS else "letter")
        elif kind == "floor":
            n = max(1, min(12, int(q.get("count") or 6)))
            # first: the tape lines' own targets start past the six that place the camera (decision 387)
            first = max(pfcam.FLOOR_IDS.start, min(pfcam.FLOOR_IDS.stop - n, int(q.get("first") or pfcam.FLOOR_IDS.start)))
            page = print_floor(q.get("size") if q.get("size") in pfcam.FLOOR_SIZES else "large", list(range(first, first + n)))
        elif kind == "elements":
            fm = field_model()
            if not fm:
                return handler._send(404, {"ok": False, "error": "no season file"})
            page = print_elements(fm, (get_profile().get("targets") or {}).get("marker", "large"))
        elif kind == "robots":
            page = print_robots(pfcam.load_robots())
        else:
            return handler._send(404, {"ok": False, "error": "no such sheet"})
    except Exception as e:  # noqa: BLE001
        return handler._send(500, {"ok": False, "error": str(e)})
    return handler._send(200, page.encode("utf-8"), "text/html; charset=utf-8")


GET = {"/api/pfcam": api_state}
POST = {"/api/pfcam/settings": api_settings, "/api/pfcam/source": api_source, "/api/pfcam/cameras": api_cameras,
        "/api/pfcam/modes": api_modes, "/api/pfcam/close": api_close, "/api/pfcam/scene": api_scene, "/api/pfcam/light": api_light,
        "/api/pfcam/lens/capture": api_lens_capture, "/api/pfcam/lens/reset": api_lens_reset, "/api/pfcam/lens/fit": api_lens_fit,
        "/api/pfcam/lens/save": api_lens_save, "/api/pfcam/floor/detect": api_floor_detect, "/api/pfcam/floor/solve": api_floor_solve,
        "/api/pfcam/floor/save": api_floor_save, "/api/pfcam/marks": api_marks, "/api/pfcam/field": api_field_pick,
        "/api/pfcam/check": api_check, "/api/pfcam/elements": api_elements, "/api/pfcam/layout": api_layout,
        "/api/pfcam/robots": api_robots,
        "/api/pfcam/tape": api_tape, "/api/pfcam/lines": api_lines}
RAW_GET = {"/api/pfcam/stream": raw_stream, "/api/pfcam/still": raw_still, "/api/pfcam/print": raw_print}


def install(get, post, raw_get, project, token, variant):
    """Hooks the practice field camera into the server's tables."""
    get.update(GET)
    post.update(POST)
    raw_get.update(RAW_GET)
    HOOKS.update(project=project, token=token, variant=variant)
