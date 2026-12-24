"""Decision 396 (Stuart 12-24): tags in the wrong place, from the match logs.

The robot logs which tags each camera saw, in the camera's own frame (``SlothTune/Vision/Tags``). A
picture with two or more tags says where they sit from one another, whatever the robot thought its own
position was, so :mod:`fieldsurvey` can solve a match's worth of them against the official layout.

One match says little: the robot is moving and the views are few. A tag that sits away from its place the
same way in match after match has moved, or was hung wrong. When most of the tags are off, it is the layout
that is wrong (a practice field, another season), and no tag is named.
"""

from __future__ import annotations

import math

from . import fieldsurvey as FS

TAGS, CAMERAS = "/RealOutputs/SlothTune/Vision/Tags", "/RealOutputs/SlothTune/Vision/Cameras"
WIDTH = 10               # numbers a tag: ID, x, y, z, qw, qx, qy, qz, ambiguity, when the picture was taken
MAX_FRAMES = 200         # pictures solved from one match: plenty, and it keeps the read quick
ROUNDS = 12              # of the solve: enough for an inch, and a match has many to read
MIN_VIEWS = 8            # a tag seen beside others in fewer pictures than this isn't judged
OFF_CM, OFF_DEG = 3.0, 3.0   # a match's drive-by views can't show less
AGREE_CM = 3.0           # the matches' offsets are one offset when they lie this close together
MANY = 4                 # this many tags measured, and more than half of them off: it's the layout


def sightings(series):
    """The log's tag sightings, as :func:`fieldsurvey.frames` takes them: pictures with two or more tags."""
    cams = series.get(CAMERAS) or []
    out, k, seen = [], -1, set()
    for t, flat in series.get(TAGS) or []:
        while k + 1 < len(cams) and cams[k + 1][0] <= t + 1e-6:
            k += 1
        names = cams[k][1] if k >= 0 else []
        by = {}
        for i in range(len(flat or []) // WIDTH):
            v = flat[WIDTH * i:WIDTH * (i + 1)]
            if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in v):
                continue
            by.setdefault((names[i] if i < len(names) else "", v[9]), []).append(v)
        for (cam, at), tags in by.items():
            if len(tags) < 2 or (cam, at) in seen:   # the newest picture stays the newest until the next one
                continue
            seen.add((cam, at))
            out.append([{"camera": cam, "tag": int(v[0]), "x": v[1], "y": v[2], "z": v[3], "qw": v[4], "qx": v[5],
                         "qy": v[6], "qz": v[7], "ambiguity": v[8], "t": at} for v in tags])
    if len(out) > MAX_FRAMES:
        out = [out[int(i * len(out) / MAX_FRAMES)] for i in range(MAX_FRAMES)]
    return [s for frame in out for s in frame]


def _solve(seen, year):
    """``(rows, layout key)``: each tag against the season's layout that fits the match best."""
    fl = FS.frames(seen)
    if not fl:
        return [], None
    kinds = [FS.official(v, year) for v in FS.variants(year)] if year is not None else [FS.official()]
    shape = FS.solve(fl, kinds[0], ROUNDS)
    fits = [(FS.compare(shape, k), k["key"]) for k in kinds]
    best = min(fits, key=lambda f: f[0]["rms_cm"] if math.isfinite(f[0]["rms_cm"]) else 1e9)
    return [q for q in best[0]["rows"] if q["measured"] and q["views"] >= MIN_VIEWS], best[1]


def read(series, year=None):
    """One match: ``{"logged", "layout", "tags": {id: {...}}, "why"}``. ``why``: what kept it from judging."""
    if not series.get(TAGS):
        return {"logged": False, "tags": {}, "why": ""}
    out = {"logged": True, "tags": {}, "why": ""}
    if year is not None and not any(L["year"] == year for L in FS.layouts()):
        return dict(out, why=f"there is no {year} field layout here to compare the tags with")
    rows, key = _solve(sightings(series), year)
    if not rows:
        return dict(out, why="the camera seldom had two tags in one picture")
    out["layout"] = key
    for q in rows:
        off = bool(q["significant"] and (q["moved_cm"] >= OFF_CM or q["turned_deg"] >= OFF_DEG))
        out["tags"][str(q["id"])] = {"off": off, "cm": [round(q[k], 1) for k in ("dx_cm", "dy_cm", "dz_cm")],
                                     "moved_cm": round(q["moved_cm"], 1), "turned_deg": round(q["turned_deg"], 1), "views": q["views"]}
    off = [t for t in out["tags"].values() if t["off"]]
    if len(rows) >= MANY and len(off) * 2 > len(rows):
        return dict(out, tags={}, why=f"{len(off)} of {len(rows)} tags sat away from the {out['layout']} layout: another field, "
                                      "or another layout, so no tag was judged on its own")
    return out


def _way(cm):
    """An offset in words, as the Field map draws it: red to the right, the top up."""
    x, y, z = (v / 2.54 for v in cm)
    bits = [f"{abs(v):.1f} in {a if v > 0 else b}" for v, a, b in ((x, "toward red", "toward blue"), (y, "toward the top", "toward the bottom"),
                                                                 (z, "up", "down")) if abs(v) >= 0.5]
    return " and ".join([", ".join(bits[:-1]), bits[-1]] if len(bits) > 2 else bits)


def across(reads, known=None):
    """Every tag off in match after match: ``(found, notes)``. ``reads``: each match's :func:`read`, oldest
    first. ``known``: ``{id: [dx, dy, dz] cm}`` the robot's own surveyed layout already has. Each found:
    ``{"tag", "off": [bool or None a match], "cm", "turned_deg", "words"}``."""
    found, notes, once = [], [], []
    ids = sorted({int(i) for r in reads for i in r.get("tags") or {}})
    for i in ids:
        rows = [(r.get("tags") or {}).get(str(i)) for r in reads]
        seen = [q for q in rows if q]
        off = [q for q in seen if q["off"]]
        if not off:
            continue
        lately = len(seen) >= 2 and all(q["off"] for q in seen[-2:])
        if len(off) < 2 or not (lately or len(off) * 3 >= len(seen) * 2):
            once.append(i)
            continue
        mean = [sum(q["cm"][k] for q in off) / len(off) for k in range(3)]
        far = math.sqrt(sum(v * v for v in mean))
        turned = sum(q["turned_deg"] for q in off) / len(off)
        same = all(math.dist(q["cm"], mean) <= max(AGREE_CM, 0.5 * far) for q in off)
        if not same or (far < OFF_CM and turned < OFF_DEG):
            once.append(i)
            continue
        if (known or {}).get(i) and math.dist(known[i], mean) <= AGREE_CM:
            notes.append(f"Tag {i} hangs {far / 2.54:.1f} in off its place, and the robot's surveyed layout already says so")
            continue
        way = _way(mean)
        found.append({"tag": i, "off": [None if q is None else q["off"] for q in rows], "cm": [round(v, 1) for v in mean],
                      "turned_deg": round(turned, 1), "far_in": round(far / 2.54, 1), "words": (
                          " and ".join(w for w in (way, f"turned {turned:.0f}°" if turned >= OFF_DEG else "") if w)
                          or f"{far / 2.54:.1f} in off")})
    if once:
        notes.append(("Tags " if len(once) > 1 else "Tag ") + ", ".join(map(str, once)) + " looked out of place, but not the same way "
                     "in two matches or more: not enough to say")
    return found, notes


def offsets(layout_tags, official_tags):
    """How far each tag of the robot's own layout sits from the official one: ``{id: [dx, dy, dz] cm}``, moved ones only."""
    out = {}
    for i, (_, t) in layout_tags.items():
        if i in official_tags:
            d = [100 * (t[k] - official_tags[i][1][k]) for k in range(3)]
            if math.sqrt(sum(v * v for v in d)) >= 0.1:
                out[i] = d
    return out
