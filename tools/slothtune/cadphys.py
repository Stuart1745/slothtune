"""Decision 313: each mechanism's physics, estimated from the robot's CAD.

The design team exports the robot from Onshape as URDF (Insert > Export > URDF; a zip holding
``<name>/urdf/<name>.urdf`` and its meshes), the export FRC 1076's cad2ascope
(https://github.com/FRC1076/cad2ascope) turns into an AdvantageScope model. cad2ascope's own files
carry no weights, but the URDF does: every part (a ``<link>``) has its ``<inertial>``, the mass,
center of mass and moment of inertia Onshape worked out from its material. Every mate is a
``<joint>``; the ones that move are named ``j_...`` (cad2ascope's rule), and the robot repo's
``cad/advantagescope.yaml`` says which value in the code moves each one (its ``signals``) and how
far (``ratio``, relative to the part it is mated to: both stages of a two-stage elevator use 0.5).

From those, for each mechanism (each signal; without the yaml, each ``j_`` mate):

* a pivot (a revolute mate): its moment of inertia about the pivot, everything it carries
  included, and its weight times how far its center of mass sits from the pivot (what gravity pulls
  on), so kA and kG follow as they do from a ReCalc arm;
* an elevator (a slider): the mass the motor accelerates for each meter of its travel (a cascade's
  lower stages move at a fraction of the carriage's speed, so they count for less) and the weight
  it holds up;
* a flywheel or roller (a continuous mate): its moment of inertia.

And the whole robot: its weight, where its center of mass sits (its height above the floor) and its
moment of inertia about a vertical axis through it.

These are a starting point, as a ReCalc link is: the first safe test and the first kV, kA and kG
come from them, and the tuning on the real robot corrects them. A part with no material in
Onshape weighs nothing here, and wires, air tubing and anything not drawn are missing, so the
weights read low; the result says how many parts weigh nothing.
"""

from __future__ import annotations

import io
import math
import os
import re
import zipfile
import xml.etree.ElementTree as ET

G = 9.80665
# Onshape's helper chains (planar, cylindrical and ball mates) have limits of +-10000.
_HELPER_LIMIT = 9999.0
# A mate connector is exported as a link of 1e-9 kg: anything this light is not a part.
_TINY_KG = 1e-6
# A mechanism lighter than this is a mate connector or a sensor flag, not a mechanism.
_MIN_MECH_KG = 0.01


class CadError(ValueError):
    """The export can't be read: the message says what to do."""


# ---------------------------------------------------------------------------- small 3-D math

def _mv(m, v):
    return [m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
            m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
            m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2]]


def _mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _tr(m):
    return [[m[j][i] for j in range(3)] for i in range(3)]


def _add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _mul(a, s):
    return [a[0] * s, a[1] * s, a[2] * s]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    return math.sqrt(_dot(a, a))


def _rpy(r, p, y):
    """URDF's roll-pitch-yaw: R = Rz(yaw) Ry(pitch) Rx(roll)."""
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return [[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
            [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
            [-sp, cp * sr, cp * cr]]


_EYE = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def _compose(a, b):
    """Pose a then pose b (each ``(R, t)``): b's frame in a's parent frame."""
    return _mm(a[0], b[0]), _add(_mv(a[0], b[1]), a[1])


def _inverse(a):
    rt = _tr(a[0])
    return rt, _mul(_mv(rt, a[1]), -1.0)


def _floats(text, n, default):
    if text is None:
        return list(default)
    try:
        v = [float(x) for x in text.split()]
    except ValueError:
        raise CadError(f"A number in the export can't be read ({text!r}). Re-export it from Onshape.") from None
    if len(v) != n or not all(math.isfinite(x) for x in v):
        raise CadError(f"A position or size in the export is not {n} numbers ({text!r}). Re-export it from Onshape.")
    return v


def _origin(el):
    if el is None:
        return _EYE, [0.0, 0.0, 0.0]
    return _rpy(*_floats(el.get("rpy"), 3, (0, 0, 0))), _floats(el.get("xyz"), 3, (0, 0, 0))


# ---------------------------------------------------------------------------- reading the export

def parse(text):
    """The URDF's parts and mates: ``{"name", "links": {name: {"mass", "com", "inertia", "drawn"}},
    "joints": {name: {...}}, "root"}``; mass in kg, com (in the part's own frame) in m, inertia
    (about the center of mass, in the part's frame) in kg m^2."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise CadError(f"The URDF can't be read ({e}). Re-export the assembly from Onshape.") from None
    if root.tag != "robot":
        raise CadError("That is not a URDF robot file. In Onshape: the assembly, then Export, URDF.")
    links = {}
    for el in root.findall("link"):
        name = el.get("name")
        if not name:
            continue
        mass, com, inertia = 0.0, [0.0, 0.0, 0.0], [[0.0] * 3 for _ in range(3)]
        inn = el.find("inertial")
        if inn is not None:
            m = inn.find("mass")
            mass = _floats(m.get("value") if m is not None else None, 1, (0.0,))[0]
            rot, com = _origin(inn.find("origin"))
            i = inn.find("inertia")
            if i is not None:
                g = lambda k: _floats(i.get(k), 1, (0.0,))[0]  # noqa: E731
                ixx, iyy, izz, ixy, ixz, iyz = g("ixx"), g("iyy"), g("izz"), g("ixy"), g("ixz"), g("iyz")
                local = [[ixx, ixy, ixz], [ixy, iyy, iyz], [ixz, iyz, izz]]
                inertia = _mm(_mm(rot, local), _tr(rot))
        drawn = any(v.find("geometry") is not None for v in el.findall("visual"))
        links[name] = {"mass": max(0.0, mass), "com": com, "inertia": inertia, "drawn": drawn}
    joints = {}
    for el in root.findall("joint"):
        name, parent, child = el.get("name"), el.find("parent"), el.find("child")
        if not name or parent is None or child is None:
            continue
        p, c = parent.get("link"), child.get("link")
        if p not in links or c not in links:
            raise CadError(f"Mate {name!r} joins a part that is not in the export. Re-export it from Onshape.")
        axis = _floats((el.find("axis").get("xyz") if el.find("axis") is not None else None), 3, (1, 0, 0))
        n = _norm(axis)
        lim = el.find("limit")
        lo = hi = None
        if lim is not None and el.get("type") != "continuous":
            lo = _floats(lim.get("lower"), 1, (0,))[0] if lim.get("lower") is not None else None
            hi = _floats(lim.get("upper"), 1, (0,))[0] if lim.get("upper") is not None else None
        mim = el.find("mimic")
        mimic = None
        if mim is not None and mim.get("joint"):
            mimic = (mim.get("joint"), _floats(mim.get("multiplier"), 1, (1,))[0])
        joints[name] = {"name": name, "type": el.get("type") or "fixed", "parent": p, "child": c,
                        "origin": _origin(el.find("origin")), "axis": _mul(axis, 1 / n) if n > 1e-12 else [1.0, 0.0, 0.0],
                        "lower": lo, "upper": hi, "mimic": mimic}
    if not links:
        raise CadError("The URDF has no parts in it. Check the export configuration suppresses nothing.")
    has_parent = {j["child"] for j in joints.values()}
    roots = [n for n in links if n not in has_parent]
    if not roots:
        raise CadError("Every part in the URDF has a parent: the mates form a loop. Re-export it from Onshape.")
    return {"name": root.get("name") or "robot", "links": links, "joints": joints, "root": roots[0]}


def _kids(model):
    out = {}
    for j in model["joints"].values():
        out.setdefault(j["parent"], []).append(j)
    for v in out.values():
        v.sort(key=lambda j: j["name"])
    return out


def _subtree(kids, link):
    out, todo = [], [link]
    while todo:
        n = todo.pop()
        out.append(n)
        todo.extend(j["child"] for j in kids.get(n, []))
    return out


def _poses(model, kids, start):
    """Every link's pose ``(R, t)`` in ``start``'s frame, at the export pose."""
    poses, todo = {start: (_EYE, [0.0, 0.0, 0.0])}, [start]
    while todo:
        n = todo.pop()
        for j in kids.get(n, []):
            poses[j["child"]] = _compose(poses[n], j["origin"])
            todo.append(j["child"])
    return poses


def _robot_links(model, kids):
    """The links that are the robot: Onshape's export hangs every instance off a ``root`` link
    (``fixed_node_to_root_joint`` for the grounded one, ``hanging_node_to_root_joint`` for one mated
    to nothing). The robot is the grounded instance's tree; the loose ones are left out."""
    js = model["joints"]
    fixed = [j for n, j in js.items() if n.startswith("fixed_node_to_root")]
    loose = [j for n, j in js.items() if n.startswith("hanging_node_to_root")]
    if fixed:
        base = fixed[0]["child"]
        return base, _subtree(kids, base), [j["child"] for j in loose]
    return model["root"], _subtree(kids, model["root"]), []


# ---------------------------------------------------------------------------- the numbers

def _mass_props(model, poses, names, frame):
    """Total mass, center of mass, and the inertia tensor about that center, in ``frame``
    coordinates (``frame``: the pose of the frame to express them in, in the poses' frame)."""
    inv = _inverse(frame)
    M, mc, parts = 0.0, [0.0, 0.0, 0.0], []
    for n in names:
        lk = model["links"][n]
        if lk["mass"] <= _TINY_KG:
            continue
        pose = _compose(inv, poses[n])
        c = _add(_mv(pose[0], lk["com"]), pose[1])
        inertia = _mm(_mm(pose[0], lk["inertia"]), _tr(pose[0]))
        parts.append((lk["mass"], c, inertia))
        M += lk["mass"]
        mc = _add(mc, _mul(c, lk["mass"]))
    com = _mul(mc, 1 / M) if M > 0 else [0.0, 0.0, 0.0]
    return M, com, parts


def _about_axis(parts, point, axis):
    """Moment of inertia of ``parts`` about the line through ``point`` along unit ``axis``."""
    j = 0.0
    for m, c, inertia in parts:
        d = _sub(c, point)
        perp = _sub(d, _mul(axis, _dot(d, axis)))
        j += _dot(axis, _mv(inertia, axis)) + m * _dot(perp, perp)
    return j


def _tokens(name):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(name or ""))
    out = [t for t in re.split(r"[^a-zA-Z0-9]+", s.lower()) if t and not t.isdigit()]
    return [t for t in out if t not in _STOP]


_STOP = {"j", "joint", "mate", "the", "subsystem", "stage", "slider", "revolute", "left", "right", "rotate", "frame"}


def _scalar(text):
    t = text.strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        return t[1:-1]
    low = t.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        return t


def _uncomment(line):
    """A line without its ``# comment`` (a # inside quotes stays)."""
    quote = None
    for i, c in enumerate(line):
        if quote:
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def _flow(text):
    """``{signal: elevator, ratio: 0.5}`` (one level, as cad2ascope writes them)."""
    inner = text.strip()[1:-1] if text.strip().endswith("}") else text.strip()[1:]
    out = {}
    for part in re.split(r",(?=(?:[^\"']|\"[^\"]*\"|'[^']*')*$)", inner):
        k, sep, v = part.partition(":")
        if sep and k.strip():
            out[str(_scalar(k))] = _scalar(v)
    return out


def _yaml(text):
    """cad/advantagescope.yaml, read as far as this needs: nested mappings, one-level flow mappings
    and plain values (cad2ascope's own layout; its lists, cameras and the like, are skipped). Not a
    whole YAML reader: Sloth Tune takes no YAML library for one settings file."""
    if not text:
        return None
    root, stack = {}, [(-1, None)]
    stack[0] = (-1, root)
    for raw in text.splitlines():
        line = _uncomment(raw).rstrip()
        if not line.strip() or line.strip() in ("---", "..."):
            continue
        indent = len(line) - len(line.lstrip(" "))
        body = line.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if body.startswith("-") or not isinstance(parent, dict):
            continue
        key, sep, rest = body.partition(":")
        if not sep:
            raise CadError(f"cad/advantagescope.yaml can't be read: {raw.strip()!r} is not a setting.")
        key, rest = str(_scalar(key)), rest.strip()
        if not rest:
            parent[key] = {}
            stack.append((indent, parent[key]))
        elif rest.startswith("{"):
            parent[key] = _flow(rest)
        elif rest.startswith("["):
            parent[key] = [_scalar(x) for x in rest.strip("[]").split(",") if x.strip()]
        else:
            parent[key] = _scalar(rest)
    return root


def analyze(urdf_text, yaml_text=None, source=""):
    """The export's robot and mechanisms. ``{"ok", "name", "source", "frame", "robot": {...},
    "mechanisms": [...], "warnings": [...]}`` - SI throughout. Raises CadError for an export that
    can't be read."""
    model = parse(urdf_text)
    cfg = _yaml(yaml_text) or {}
    kids = _kids(model)
    base, robot_links, loose = _robot_links(model, kids)
    poses = _poses(model, kids, model["root"])
    warnings = []
    if loose:
        warnings.append(f"{len(loose)} part{'s' if len(loose) != 1 else ''} mated to nothing in Onshape "
                        "(left out): " + ", ".join(loose[:4]) + (" ..." if len(loose) > 4 else ""))
    origin_name = ((cfg.get("robot") or {}).get("origin_frame")) or "ascope_origin"
    if origin_name in poses and origin_name in robot_links:
        frame, frame_said = poses[origin_name], origin_name
    else:
        frame, frame_said = poses[base], None
        warnings.append(f"No {origin_name} mate connector (the center of the frame, on the floor): heights are "
                        f"from the {base} part's own origin, so the center of mass height is not known.")
    M, com, parts = _mass_props(model, poses, robot_links, frame)
    if M <= 0:
        raise CadError("No part in the export has a mass. In Onshape, give the parts their materials, then export again.")
    up = [0.0, 0.0, 1.0]
    yaw = _about_axis(parts, com, up)
    massless = [n for n in robot_links if model["links"][n]["drawn"] and model["links"][n]["mass"] <= _TINY_KG]
    if massless:
        warnings.append(f"{len(massless)} of {sum(1 for n in robot_links if model['links'][n]['drawn'])} parts weigh nothing "
                        "(no material in Onshape): the weights read low.")
    robot = {"mass_kg": M, "com_m": com, "cg_height_m": com[2] if frame_said else None, "yaw_moi_kgm2": yaw,
             "parts": len(parts), "massless": len(massless)}

    # The mechanisms: each signal in the yaml, else each j_ mate (a mate that mimics another joins it).
    js = model["joints"]
    inrobot = set(robot_links)
    movable = {n: j for n, j in js.items() if j["type"] in ("revolute", "continuous", "prismatic") and j["child"] in inrobot}
    named = {n: j for n, j in movable.items() if n.startswith("j_")}
    groups = []
    if cfg.get("joints"):
        signals = cfg.get("signals") or {}
        by_sig = {}
        for jn, spec in (cfg.get("joints") or {}).items():
            spec = spec or {}
            if jn not in movable:
                warnings.append(f"The yaml names mate {jn}, which is not a moving mate in this export.")
                continue
            by_sig.setdefault(spec.get("signal") or jn, []).append(
                (movable[jn], float(spec.get("ratio", 1.0)) * float(spec.get("direction", 1))))
        for sig, members in by_sig.items():
            groups.append({"key": sig, "units": (signals.get(sig) or {}).get("units"), "members": members})
    else:
        pool = named or {n: j for n, j in movable.items()
                         if not (j["lower"] is not None and abs(j["lower"]) > _HELPER_LIMIT)
                         and "loop_closure" not in n}
        if not named and pool:
            warnings.append("No mate is named j_... (cad2ascope's rule for the ones that move): every revolute and "
                            "slider mate is listed. Name the moving mates j_something in Onshape.")
        leaders = {}
        for n in sorted(pool):
            j = pool[n]
            lead, mult = (j["mimic"] if j["mimic"] and j["mimic"][0] in pool else (n, 1.0))
            leaders.setdefault(lead, []).append((j, mult))
        for lead, members in leaders.items():
            groups.append({"key": lead, "units": None, "members": members})

    mechanisms = []
    for g in groups:
        mech = _mechanism(model, kids, poses, frame, g)
        if mech and mech["mass_kg"] >= _MIN_MECH_KG:
            mechanisms.append(mech)
    return {"ok": True, "name": model["name"], "source": source, "frame": frame_said, "robot": robot,
            "mechanisms": mechanisms, "warnings": warnings}


def _mechanism(model, kids, poses, frame, g):
    """One mechanism's numbers, from its mates (``g["members"]``: ``(joint, ratio)`` each)."""
    inv = _inverse(frame)
    members = g["members"]
    types = {j["type"] for j, _ in members}
    kind = "elevator" if types == {"prismatic"} else ("flywheel" if types == {"continuous"} else "pivot")
    if len(types) > 1 and "prismatic" in types:
        return None   # a signal driving both a slider and a pivot: no single model fits it
    moving = []
    for j, _ in members:
        moving += [n for n in _subtree(kids, j["child"]) if n not in moving]
    M, com, parts = _mass_props(model, poses, moving, frame)
    if M <= 0:
        return None
    notes = []
    loops = [n for n in model["joints"] if "loop_closure" in n
             and (model["joints"][n]["parent"] in moving) != (model["joints"][n]["child"] in moving)]
    if loops:
        notes.append("A linkage closes across this mechanism (Onshape cut it to export it): part of its weight "
                     "is carried by another part, so these numbers are rough.")
    # Each mate's axis and point in the robot's frame (the joint frame is its child link's).
    axes = {}
    for j, _ in members:
        pose = _compose(inv, poses[j["child"]])
        axes[j["name"]] = (_mv(pose[0], j["axis"]), pose[1])
    first, ratio0 = members[0]
    out = {"key": g["key"], "label": _label(g["key"]), "kind": kind, "joints": [j["name"] for j, _ in members],
           "units": g.get("units"), "mass_kg": M, "notes": notes, "tokens": _tokens(g["key"])}
    lo, hi = first["lower"], first["upper"]
    if lo is not None and hi is not None and abs(lo) < _HELPER_LIMIT and abs(hi) < _HELPER_LIMIT and ratio0:
        a, b = sorted((lo / ratio0, hi / ratio0))
        out["travel"] = [a, b]
    if kind == "elevator":
        # Each part's velocity for one meter of the signal: the sum of the sliders under it.
        eff, grav = 0.0, 0.0
        for n in moving:
            lk = model["links"][n]
            if lk["mass"] <= _TINY_KG:
                continue
            v = [0.0, 0.0, 0.0]
            for j, r in members:
                if n in _subtree(kids, j["child"]):
                    v = _add(v, _mul(axes[j["name"]][0], r))
            eff += lk["mass"] * _dot(v, v)
            grav += lk["mass"] * v[2]
        out.update(effective_kg=eff, gravity_kg=abs(grav))
        if abs(grav) < 0.05 * max(eff, 1e-9):
            notes.append("It slides sideways: gravity barely pulls along it.")
        return out
    # A pivot or wheel: inertia about each mate's axis (a signal turning two mates, both).
    J, moment = 0.0, 0.0
    for j, r in members:
        sub = [n for n in _subtree(kids, j["child"])]
        m_j, c_j, parts_j = _mass_props(model, poses, sub, frame)
        axis, point = axes[j["name"]]
        J += r * r * _about_axis(parts_j, point, axis)
        d = _sub(c_j, point)
        perp = _norm(_sub(d, _mul(axis, _dot(d, axis))))
        # Gravity's pull about the axis at its worst angle: none for a vertical axis (a turret).
        tilt = math.sqrt(max(0.0, 1.0 - axis[2] ** 2))
        moment += abs(r) * m_j * perp * tilt
    out.update(moi_kgm2=J, gravity_moment_kgm=moment, com_m=moment / M if M else 0.0)
    if kind == "pivot" and moment < 1e-4:
        notes.append("Gravity doesn't turn it (a vertical axis, or balanced): kG is 0.")
    return out


def _label(key):
    s = re.sub(r"^j_", "", str(key))
    s = re.sub(r"[_\-]+", " ", s).strip()
    return s[:1].upper() + s[1:] if s else str(key)


# ---------------------------------------------------------------------------- physics for a mechanism

WEIGHT_KEYS = ("load_kg", "arm_length_m", "moi_kgm2", "gravity_kg")


def numbers(mech, kind=None, source=""):
    """What a mechanism's ``"cad"`` entry in slothtune.json keeps (decision 308 ranks it "from CAD",
    above a calculator): the CAD's weights in the physics' own terms, or None when the CAD's part
    can't be the code's (a slider is only ever an elevator). ``kind``: pivot, elevator or flywheel,
    as the code registers it. A pivot keeps its mass and the distance to its center of mass (what
    gravity pulls on) and its true moment of inertia; an elevator the mass it accelerates per meter
    and, for a cascade, the weight it holds up; a wheel its moment of inertia."""
    kind = kind or mech["kind"]
    if (kind == "elevator") != (mech["kind"] == "elevator"):
        return None
    out = {"kind": kind, "mechanism": mech["key"], "from": source or ""}
    if kind == "elevator":
        out["load_kg"] = round(mech["effective_kg"], 4)
        if abs(mech["gravity_kg"] - mech["effective_kg"]) > 0.01 * max(mech["effective_kg"], 1e-9):
            out["gravity_kg"] = round(mech["gravity_kg"], 4)
    elif kind == "flywheel":
        out["moi_kgm2"] = round(mech["moi_kgm2"], 7)
    else:
        out["load_kg"] = round(mech["mass_kg"], 4)
        out["arm_length_m"] = round(mech["com_m"], 4)
        out["moi_kgm2"] = round(mech["moi_kgm2"], 7)
    if mech.get("notes"):
        out["notes"] = list(mech["notes"])
    return out


def apply(base, cad):
    """``base`` physics (its motor, how many and the ratio: from a calculator link, typed in, or the
    code's starter) with the CAD's weights in place of its own. The CAD wins on weights only."""
    p = {k: v for k, v in (base or {}).items() if k not in WEIGHT_KEYS and k != "notes"}
    p.update({k: cad[k] for k in WEIGHT_KEYS if cad.get(k) is not None})
    calc = (base or {}).get("calculator")
    p["calculator"] = f"the CAD and {calc}" if calc and not str(calc).startswith("the CAD") else (calc or "the CAD")
    src = f" ({cad['from']})" if cad.get("from") else ""
    p["notes"] = [n for n in (base or {}).get("notes") or [] if not n.startswith("Weight unknown")] + [
        f"Weights from the CAD{src}: a starting point. Tuning on the robot corrects the gains."] + list(cad.get("notes") or [])
    return p


def physics(mech, base=None, kind=None, source=""):
    """The mechanism's physics with the CAD's weights in, on top of ``base`` (what it has now: its
    calculator link's or typed numbers, else the code's starter), which gives the motor, how many
    and the ratio. ``{"ok", "physics", "cad", "missing"}``; ``cad`` is what to save."""
    base = dict(base or {})
    kind = kind or base.get("kind") or mech["kind"]
    cad = numbers(mech, kind, source)
    if cad is None:
        return {"ok": False, "cad": None, "missing": [
            f"a matching mechanism: the CAD's {mech['label']} {'slides' if mech['kind'] == 'elevator' else 'turns'}, "
            f"the code's is {'an elevator' if kind == 'elevator' else 'a ' + kind}"]}
    base["kind"] = kind
    p = apply(base, cad)
    missing = []
    if not p.get("motor"):
        missing.append("its motor (Systems: a ReCalc link, the numbers typed in, or Start from the robot's code)")
    if not p.get("ratio"):
        missing.append("its gear ratio")
    if kind == "elevator" and not p.get("spool_diameter_m"):
        missing.append("its spool diameter")
    return {"ok": not missing, "physics": p, "cad": cad, "missing": missing}


# ---------------------------------------------------------------------------- matching to the code

_KIND_OF = {"PIVOT": "pivot", "ELEVATOR": "elevator", "FLYWHEEL": "flywheel", "ROLLER": "flywheel"}
_SAME = [{"arm", "pivot", "shoulder", "elbow", "wrist"}, {"elevator", "lift", "carriage"},
         {"shooter", "flywheel", "launcher"}, {"intake", "roller", "feeder", "indexer"}]


def _fits(cad_kind, code_kind):
    k = _KIND_OF.get(str(code_kind or "").upper(), code_kind)
    if not k:
        return True
    if cad_kind == "elevator" or k == "elevator":
        return cad_kind == k
    return True   # a revolute mate can be a pivot or a wheel


def _score(mech, name, kind=None):
    """Shared words count 3 each, words that mean the same part (an arm and a wrist are both
    pivots) 2, and the same kind of mechanism 1: a pair needs at least 3, so a word in common."""
    a, b = set(mech.get("tokens") or _tokens(mech["key"])), set(_tokens(name))
    s = 3 * len(a & b)
    for grp in _SAME:
        if a & grp and b & grp and not a & b & grp:
            s += 2
    if _KIND_OF.get(str(kind or "").upper()) == mech["kind"]:
        s += 1
    return s


def match(mechanisms, systems, saved=None):
    """Each CAD mechanism to the code's system it is: ``{key: name or None}``. ``systems``:
    ``{name: kind}`` (PIVOT, ELEVATOR, FLYWHEEL, ROLLER). A saved choice (``saved``) stands while
    both still exist; the rest go by shared words in their names, one CAD mechanism each, a slider
    only to an elevator."""
    saved = saved or {}
    out, used = {}, set()
    for m in mechanisms:
        name = saved.get(m["key"])
        if m["key"] in saved and (name is None or name in systems):
            out[m["key"]] = name
            if name:
                used.add(name)
    pairs = sorted(((_score(m, n, k), m["key"], n) for m in mechanisms if m["key"] not in out
                    for n, k in systems.items() if _fits(m["kind"], k)), reverse=True)
    for s, key, name in pairs:
        if s >= 3 and key not in out and name not in used:
            out[key] = name
            used.add(name)
    for m in mechanisms:
        out.setdefault(m["key"], None)
    return out


# ---------------------------------------------------------------------------- where an export is

def read(path=None, data=None, name=""):
    """``(urdf_text, yaml_text_or_None, source)`` from a zip, a folder, a .urdf file, or the bytes
    of either (``data``). A zip holds one URDF (Onshape: ``<name>/urdf/<name>.urdf``)."""
    if data is not None:
        if data[:2] == b"PK":
            return _from_zip(zipfile.ZipFile(io.BytesIO(data)), name or "the upload")
        return data.decode("utf-8", "replace"), None, name or "the upload"
    if os.path.isdir(path):
        found = [os.path.join(d, f) for d, _, fs in os.walk(path) for f in fs if f.lower().endswith(".urdf")]
        if not found:
            raise CadError(f"No .urdf file in {path}.")
        with open(sorted(found, key=len)[0], encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        y = os.path.join(path, "advantagescope.yaml")
        ytext = open(y, encoding="utf-8").read() if os.path.isfile(y) else None
        return text, ytext, os.path.basename(path.rstrip("\\/"))
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            return _from_zip(z, os.path.basename(path))
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read(), None, os.path.basename(path)


def _from_zip(z, source):
    urdfs = sorted((n for n in z.namelist() if n.lower().endswith(".urdf")), key=lambda n: ("/urdf/" not in n, len(n)))
    if not urdfs:
        raise CadError(f"{source} has no .urdf file in it: export the assembly from Onshape as URDF.")
    ys = [n for n in z.namelist() if n.lower().endswith("advantagescope.yaml")]
    y = z.read(ys[0]).decode("utf-8", "replace") if ys else None
    return z.read(urdfs[0]).decode("utf-8", "replace"), y, source


def in_project(path):
    """Exports in a robot project: cad2ascope keeps ``cad/advantagescope.yaml``, and the zip a
    student uploads to ``cad/drops/`` (its workflow builds it and then removes it, so it may only be
    in git history). ``{"yaml": path or None, "exports": [{"label", "path"} or {"label", "rev", "file"}]}``."""
    cad = os.path.join(path, "cad")
    y = os.path.join(cad, "advantagescope.yaml")
    out = {"yaml": y if os.path.isfile(y) else None, "exports": []}
    for d in (os.path.join(cad, "drops"), cad):
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.lower().endswith((".zip", ".urdf")):
                    out["exports"].append({"label": os.path.relpath(os.path.join(d, f), path).replace("\\", "/"),
                                           "path": os.path.join(d, f)})
    if not out["exports"] and os.path.isdir(os.path.join(path, ".git")):
        out["exports"] += _from_history(path)
    return out


def _git(path, *args, binary=False):
    import subprocess
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, timeout=30)
    if r.returncode:
        return None
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def _from_history(path):
    """The last few export zips git remembers under cad/drops/ (the workflow deletes each one)."""
    log = _git(path, "log", "-n", "40", "--diff-filter=AM", "--name-only", "--format=@%H %cs", "--", "cad/drops")
    out, rev, when = [], None, ""
    for line in (log or "").splitlines():
        if line.startswith("@"):
            rev, _, when = line[1:].partition(" ")
        elif line.strip().lower().endswith(".zip") and rev and len(out) < 5:
            out.append({"label": f"{line.strip()} ({when}, from git history)", "rev": rev, "file": line.strip()})
    return out


def load_export(project_path, export):
    """The bytes-or-path pair for one of :func:`in_project`'s exports: ``(urdf, yaml, source)``."""
    if export.get("rev"):
        data = _git(project_path, "show", f"{export['rev']}:{export['file']}", binary=True)
        if not data:
            raise CadError(f"git no longer has {export['file']}.")
        urdf, y, src = read(data=data, name=export["label"])
    else:
        urdf, y, src = read(export["path"])
    if not y:
        yp = os.path.join(project_path, "cad", "advantagescope.yaml")
        if os.path.isfile(yp):
            with open(yp, encoding="utf-8") as fh:
                y = fh.read()
    return urdf, y, src
