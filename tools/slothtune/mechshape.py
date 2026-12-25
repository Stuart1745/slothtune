"""A mechanism's shape from slothtune.json, and what the shape says (decisions 409, 410, 413).

A mechanism's entry in slothtune.json's ``"systems"`` may carry a ``"shape"``: how it looks from the
robot's side. From it the Systems tab draws the mechanism, predicts the volts that hold it still across
its travel before the first run (a seed and a check for the feedforward), and turns the team's keep-out
zones into limits. The math is in :mod:`linkage` (arms, four-bars), :mod:`liftrig` (multi-stage lifts)
and :mod:`keepout` (zones); this module reads the settings, joins the three, and speaks in the
mechanism's own readings (what its code reports), not radians and meters.

The side view: x forward from the middle of the robot, z up from the floor, meters. An angle is measured
from straight forward, up being positive.

``"shape"`` for each type (lengths in meters, masses in kg, angles in radians; the page types inches,
pounds and degrees):

* ``{"type": "arm", "pivot_m": [x, z], "length_m", "thickness_m", "level_at", "sign",
  "masses": [{"kg", "along_m", "off_m"}], "on": "<mechanism>", "absolute": false}``: a link that turns.
  ``level_at`` is its reading when it points straight forward (for an arm riding on another arm: in
  line with it), ``sign`` +1 when a larger reading lifts it from there. ``on`` names the mechanism that
  carries it: a shoulder for an elbow, a lift for an arm on a lift. ``absolute`` says an arm riding on
  another arm reads its angle to the floor, not to the arm that carries it.
* ``{"type": "fourbar", "pivot_m", "crank_m", "coupler_m", "rocker_m", "ground_m": [dx, dz], "branch",
  "level_at", "sign", "masses": [{"link", "kg", "along_m", "off_m"}], "thickness_m"}``: the motor turns
  the crank about ``pivot_m``; the rocker turns about ``pivot_m + ground_m``.
* ``{"type": "lift", "base_m": [x, z], "angle_rad", "rigging": "cascade" | "continuous",
  "stages": [{"name", "travel_m", "mass_kg"}], "load_kg", "bottom_at", "thickness_m"}``: sliding
  sections from the lowest up to the carriage. ``bottom_at`` is its reading at the bottom, and
  ``angle_rad`` its direction: from forward for one on the frame (straight up when not given), from the
  arm for one that rides on an arm (along it when not given: a telescoping arm).

A mechanism is drawn with everything it carries, since that is what its motor holds up: asking for a
lift with an arm on it gives both, and the arm's weight is in the lift's holding volts.

Without masses of its own a shape uses the physics entry's ``load_kg`` at its ``arm_length_m`` (a lift:
on its carriage), so a ReCalc link and a few lengths already give a drawing and a curve.

slothtune.json's ``"keepouts"`` is the list of zones (:func:`keepout.normalize_zone`), and ``"frame"``
(``{"front_m", "back_m", "top_m", "bumper_m", "reach_m", "height_m"}``) makes the usual ones: the floor,
the frame, and how far out and how high anything may go.

Standard library only. Nothing here moves a robot.
"""

from __future__ import annotations

import math

from . import keepout, linkage, liftrig, mechanics

G = mechanics.G_ACCEL
TYPES = ("arm", "fourbar", "lift")
MAX_JOINTS = 3
DEFAULT_THICK_M = 0.05
SWEEP = 73                 # points in a hold curve
COS_OK_V = 0.15            # a plain kG (or kCos) within this many volts everywhere is good enough
_LINEAR = {"m": 1.0, "meter": 1.0, "meters": 1.0, "cm": 100.0, "mm": 1000.0, "in": 1 / 0.0254,
           "inch": 1 / 0.0254, "inches": 1 / 0.0254, "ft": 1 / 0.3048}
LIMIT_MARGIN = 0.02        # limits offered sit this share of the clear stretch inside each end a zone blocks
TABLE_N, TABLE_M = 33, 13  # a holding-volts table: points along its own travel, rows for the other mechanism
MAP_N = 91                 # a keep-out map is this many looks each way


class ShapeError(ValueError):
    """A shape that can't be read: the message says what to fix."""


def _num(d, key, what, default=None, low=None):
    v = d.get(key, default)
    if v is None:
        raise ShapeError(f"{what}: {key} is missing")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ShapeError(f"{what}: {key} must be a number, not {v!r}")
    if low is not None and v <= low:
        raise ShapeError(f"{what}: {key} must be above {low:g}")
    return float(v)


def _pair(d, key, what, default=None):
    v = d.get(key, default)
    if (not isinstance(v, (list, tuple)) or len(v) != 2
            or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v)):
        raise ShapeError(f"{what}: {key} must be two numbers, forward then up, in meters")
    return float(v[0]), float(v[1])


def _sign(d, what):
    s = d.get("sign", 1)
    if s not in (1, -1):
        raise ShapeError(f"{what}: sign is 1 (a larger reading lifts it) or -1")
    return int(s)


def shape_of(entry):
    s = (entry or {}).get("shape")
    return s if isinstance(s, dict) and s.get("type") in TYPES else None


def lift_of(shape, mech=None):
    """The :class:`liftrig.Lift` a lift's shape describes. With no masses of its own the physics entry's
    ``load_kg`` rides on the carriage."""
    stages = shape.get("stages")
    if not isinstance(stages, list) or not stages:
        raise ShapeError("a lift needs its stages, the lowest first: each one's travel")
    load = shape.get("load_kg") or 0.0
    if not any((s or {}).get("mass_kg") for s in stages) and not load:
        load = (mech or {}).get("gravity_kg") or (mech or {}).get("load_kg") or 0.0
    try:
        return liftrig.Lift([dict(s) for s in stages], shape.get("rigging") or "cascade", load_kg=float(load))
    except (KeyError, TypeError, ValueError) as e:
        raise ShapeError(f"the lift's stages don't read: {e}") from e


class Shape:
    """One mechanism with whatever carries it and whatever it carries, base first: up to three joints,
    or a four-bar.

    ``names`` are the mechanisms in order and ``at`` is the index of the asked-for one. ``q`` everywhere
    is one value per joint in radians or meters from each joint's zero; ``readings`` are what the code
    reports. ``notes`` says anything left out."""

    def __init__(self, name, settings, registered=None):
        settings, registered = settings or {}, registered or {}
        self.name = name
        names, at = [], name
        while at:
            if at in names:
                raise ShapeError(f"{at} rides on itself: check each shape's 'on'")
            s = shape_of(settings.get(at))
            if not s:
                raise ShapeError(f"{at} has no shape yet" if at == name else f"{name} rides on {at}, which has no shape yet")
            names.insert(0, at)
            at = s.get("on")
        self.notes = []
        # What it carries: the mechanism whose shape says it rides on this one, and so on outward.
        while len(names) < MAX_JOINTS:
            riders = [n for n, e in settings.items() if (shape_of(e) or {}).get("on") == names[-1] and n not in names]
            if not riders:
                break
            if len(riders) > 1:
                self.notes.append(f"{', '.join(riders)} all ride on {names[-1]}: only {riders[0]} is drawn and weighed.")
            names.append(riders[0])
        if len(names) > MAX_JOINTS:
            raise ShapeError(f"{name}: at most {MAX_JOINTS} mechanisms in a row")
        self.names = names
        self.at = names.index(name)
        self.shapes = [shape_of(settings[n]) for n in names]
        self.entries = [settings[n] for n in names]
        self.mechs = []
        for n, e in zip(names, self.entries):
            try:
                from . import systems
                m = systems.physics(e, (registered.get(n) or {}).get("kind"))
            except ValueError:
                m = None
            self.mechs.append(m)
        self.scales, self.units = [], []
        for n, e, m, s in zip(names, self.entries, self.mechs, self.shapes):
            from . import systems
            lift = s["type"] == "lift"
            units = (registered.get(n) or {}).get("units") or e.get("units") or s.get("units")
            if not units and not e.get("unitsPerRadian"):
                # Designed before its code exists: readings in plain units until the code says its own.
                units = "m" if lift else "deg"
                self.notes.append(f"{n} isn't in the robot's code yet: its readings here are in "
                                  f"{'meters' if lift else 'degrees'} until the code registers it.")
            k = systems.scale(e, units, m)
            if k is None and lift:
                k = _LINEAR.get(str(units or "").lower())
            self.scales.append(k)
            self.units.append(units or "")
        self.fourbar = None
        self.lifts = [None] * len(names)
        kinds = [s["type"] for s in self.shapes]
        if "fourbar" in kinds:
            if len(names) > 1:
                raise ShapeError(f"{name}: a four-bar stands alone here (nothing rides on it, and it rides on nothing)")
            self.fourbar = self._fourbar(self.shapes[0], self.mechs[0], names[0])
            self.chain = None
        else:
            self.chain = self._chain()

    # ------------------------------------------------------------------ building
    def _own_masses(self, shape, mech, what, length):
        masses = shape.get("masses")
        if isinstance(masses, list) and masses:
            out = []
            for m in masses:
                if not isinstance(m, dict):
                    raise ShapeError(f"{what}: each mass is {{kg, along_m}}")
                out.append({"kg": _num(m, "kg", what, low=0), "along": _num(m, "along_m", what, 0.0),
                            "off": _num(m, "off_m", what, 0.0)})
            return out
        load = (mech or {}).get("load_kg")
        if load:
            arm = (mech or {}).get("arm_length_m")
            return [{"kg": float(load), "along": float(arm) if arm else length, "off": 0.0}]
        return []

    def _chain(self):
        joints, masses = [], []
        base = None
        for i, (n, s, m) in enumerate(zip(self.names, self.shapes, self.mechs)):
            what = n
            if i == 0:
                base = _pair(s, "pivot_m" if s["type"] == "arm" else "base_m", what)
            if s["type"] == "arm":
                length = _num(s, "length_m", what, low=0)
                absolute = bool(s.get("absolute")) and i > 0
                # An arm on a lift is read from level, as one on the frame is: the lift's own direction is
                # taken back out. An arm on an arm is read from the arm that carries it.
                zero = -joints[i - 1]["angle"] if i and joints[i - 1]["kind"] == "linear" else 0.0
                joints.append({"name": n, "kind": "rotary", "length": length, "sign": _sign(s, what), "zero": zero})
                for mass in self._own_masses(s, m, what, length):
                    masses.append(dict(mass, joint=i))
                if absolute and self.shapes[i - 1]["type"] != "arm":
                    raise ShapeError(f"{n}: 'absolute' is for an arm that rides on another arm")
            else:
                lift = lift_of(s, m)
                self.lifts[i] = lift
                if i + 1 < len(self.names) and not any((st or {}).get("mass_kg") for st in s.get("stages") or []) \
                        and not s.get("load_kg") and lift.load_kg:
                    self.notes.append(f"{n}'s load comes from its physics entry, which probably already counts "
                                      f"{self.names[i + 1]}: type each section's own weight in its shape to "
                                      "keep them apart.")
                angle = _num(s, "angle_rad", what, math.pi / 2 if i == 0 else 0.0)
                joints.append({"name": n, "kind": "linear", "length": 0.0, "angle": angle})
                # The carriage's own mass and load ride with the slide; the lower sections are liftrig's.
                top = lift.masses[-1] + lift.load_kg
                if top > 0:
                    masses.append({"joint": i, "kg": top, "along": 0.0, "off": 0.0, "rides": True})
        try:
            return linkage.Chain(base, joints, masses)
        except ValueError as e:
            raise ShapeError(str(e)) from e

    def _fourbar(self, s, mech, what):
        masses = []
        for m in s.get("masses") or []:
            if not isinstance(m, dict):
                raise ShapeError(f"{what}: each mass is {{link, kg, along_m}}")
            masses.append({"link": m.get("link"), "kg": _num(m, "kg", what, low=0),
                           "along": _num(m, "along_m", what, 0.0), "off": _num(m, "off_m", what, 0.0)})
        if not masses and (mech or {}).get("load_kg"):
            # No masses typed: the physics entry's load sits in the middle of the coupler, where the tool usually is.
            masses.append({"link": "coupler", "kg": float(mech["load_kg"]), "along": _num(s, "coupler_m", what, low=0) / 2,
                           "off": 0.0})
        try:
            return linkage.FourBar(_num(s, "crank_m", what, low=0), _num(s, "coupler_m", what, low=0),
                                   _num(s, "rocker_m", what, low=0), _pair(s, "ground_m", what),
                                   base=_pair(s, "pivot_m", what), sign=_sign(s, what),
                                   branch=s.get("branch", 1), masses=masses)
        except ValueError as e:
            raise ShapeError(f"{what}: {e}") from e

    # ------------------------------------------------------------------ readings and q
    def _zero(self, i):
        s = self.shapes[i]
        return float(s.get("bottom_at" if s["type"] == "lift" else "level_at") or 0.0)

    def _k(self, i):
        k = self.scales[i]
        if not k:
            raise ShapeError(f"{self.names[i]}: how many of its units are one "
                             f"{'meter' if self.shapes[i]['type'] == 'lift' else 'radian'} isn't known yet")
        return k

    def to_q(self, readings):
        """Joint values (rad, m) from the code's readings, base first. A riding arm read to the floor
        (``absolute``) is turned into its angle to the link that carries it."""
        readings = [float(r) for r in readings]
        if len(readings) != len(self.names):
            raise ShapeError(f"{len(self.names)} readings needed ({', '.join(self.names)}), not {len(readings)}")
        q, direction = [], 0.0
        for i, (s, r) in enumerate(zip(self.shapes, readings)):
            v = (r - self._zero(i)) / self._k(i)
            if s["type"] == "arm":
                sign = _sign(s, self.names[i])
                if s.get("absolute") and i > 0:
                    v = sign * (sign * v - direction)     # its own angle less the direction of what carries it
                direction += sign * v
            q.append(v)
        return q if not self.fourbar else q[:1]

    # ------------------------------------------------------------------ drawing and keep-outs
    def _thick(self, i):
        t = self.shapes[i].get("thickness_m")
        return float(t) if isinstance(t, (int, float)) and t > 0 else DEFAULT_THICK_M

    def body(self, q):
        """The mechanism at ``q`` as parts for :mod:`keepout`: ``[{"name", "a", "b", "r"}]``, or None for
        a pose it can't take. A lift is drawn from its base to its carriage."""
        q = [float(q)] if isinstance(q, (int, float)) else [float(v) for v in q]
        if self.fourbar:
            segs = self.fourbar.segments(q[0])
            if segs is None:
                return None
            r = self._thick(0) / 2
            return [dict(s, r=r) for s in segs if s["name"] != "ground"]
        if len(q) != len(self.names):
            raise ShapeError(f"{len(self.names)} joint values needed, not {len(q)}")
        return [dict(s, r=self._thick(i) / 2) for i, s in enumerate(self.chain.segments(q))]

    def masses_at(self, q):
        q = [float(q)] if isinstance(q, (int, float)) else list(q)
        pts = self.fourbar.mass_points(q[0]) if self.fourbar else self.chain.mass_points(q)
        return [list(p) for p in pts or []]

    # ------------------------------------------------------------------ holding volts
    def _volts_per(self, i):
        """Volts for each N m at joint ``i`` (a lift: for each N along the carriage's travel), or None
        without its motor and gearing."""
        m = self.mechs[i]
        if not m or not m.get("ratio") or m.get("motor") not in mechanics.MOTORS:
            return None
        r, _, kt, _ = mechanics.dc_motor(m["motor"], m.get("count", 1))
        per = r / (m["ratio"] * kt * (m.get("efficiency") or 1.0))
        if self.shapes[i]["type"] == "lift":
            d = m.get("spool_diameter_m")
            if not d:
                return None
            per *= (d / 2) / self.lifts[i].rope_per_height()
        return per

    def hold(self, q):
        """What holds everything still at ``q``, for each joint: N m (a lift: N along its travel), toward
        a larger reading being positive. None for a pose a four-bar can't take."""
        q = [float(q)] if isinstance(q, (int, float)) else [float(v) for v in q]
        if self.fourbar:
            t = self.fourbar.hold(q[0])
            return None if t is None else [t]
        out = self.chain.hold(q)
        for i, lift in enumerate(self.lifts):
            if lift is None:
                continue
            # The chain knows the carriage and everything past it; the lower sections, and how the rigging
            # shares them out along the height, are the lift's own.
            sin = math.sin(self.chain.pose(q)["angles"][i])
            h = max(0.0, min(lift.total(), q[i]))
            carried = out[i] - G * (lift.masses[-1] + lift.load_kg) * sin
            out[i] = lift.hold_force(h) * sin + carried
        return out

    def hold_volts(self, q):
        """:meth:`hold` in volts at each joint's motor, None where the motor and gearing aren't known."""
        effort = self.hold(q)
        if effort is None:
            return None
        return [None if self._volts_per(i) is None else e * self._volts_per(i) for i, e in enumerate(effort)]


# ---------------------------------------------------------------------------- what the page asks for
def _real(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _span(shape, i, registered=None):
    """Joint ``i``'s travel in its own readings: ``(low, high, limited)``. Its limits when it has them,
    else what its shape allows: a lift's whole travel, an arm half a turn each way from level."""
    reg = (registered or {}).get(shape.names[i]) or {}
    entry = shape.entries[i] or {}
    lo, hi = entry.get("min", reg.get("min")), entry.get("max", reg.get("max"))
    if _real(lo) and _real(hi) and hi > lo:
        return float(lo), float(hi), True
    s, k, z = shape.shapes[i], shape._k(i), shape._zero(i)
    if s["type"] == "lift":
        return z, z + shape.lifts[i].total() * k, False
    return z - math.pi * k, z + math.pi * k, False


def _spans(shape, registered=None):
    return [_span(shape, i, registered) for i in range(len(shape.names))]


def _full(shape, spans, readings=None):
    """A reading for every mechanism, base first: ``readings`` by name, the middle of its travel for
    one that isn't given."""
    readings = readings or {}
    return [float(readings[n]) if _real(readings.get(n)) else 0.5 * (spans[i][0] + spans[i][1])
            for i, n in enumerate(shape.names)]


def _effort(shape, readings, i):
    """Joint ``i``'s holding effort at ``readings``: (q, N m or N), the effort None where there is none."""
    q = shape.to_q(readings)
    e = shape.hold(q)
    return q, None if e is None or not math.isfinite(e[i]) else e[i]


def hold_curve(shape, registered=None, others=None, n=SWEEP):
    """The volts that hold the asked-for mechanism still across its travel, the rest held at ``others``
    (their readings by name; the middle of its travel for one not given).

    ``{"joint", "unit": "V" | "N m" | "N", "from", "to", "limited", "points": [[reading, volts]],
    "others", "plain", "steps"}``. ``plain`` compares the curve with the one number a plain feedforward
    has: for an arm ``kCos`` (the volts when level, toward a larger reading) and for a lift ``kG``, with
    the worst miss and whether that is close enough. A lift whose rigging hands the load over along the
    height lists each stretch as a step. Without the motor and gearing the unit is N m (a lift: N).
    """
    at = shape.at
    spans = _spans(shape, registered)
    full = _full(shape, spans, others)
    lo, hi, limited = spans[at]
    per = shape._volts_per(at)
    lift = None if shape.fourbar else shape.lifts[at]
    unit = "V" if per is not None else ("N" if lift else "N m")
    gain = per if per is not None else 1.0

    def look(r):
        return _effort(shape, full[:at] + [r] + full[at + 1:], at)
    pts, cs = [], []
    for k in range(n):
        r = lo + (hi - lo) * k / (n - 1)
        q, e = look(r)
        if e is None:
            continue
        pts.append([r, e * gain])
        if not lift:
            cs.append(math.cos(shape.fourbar.zero + shape.fourbar.sign * q[0] if shape.fourbar
                               else shape.chain.pose(q)["angles"][at]))
    out = {"joint": shape.names[at], "unit": unit, "from": lo, "to": hi, "limited": limited, "points": pts,
           "others": {nm: full[i] for i, nm in enumerate(shape.names) if i != at}}
    if not pts:
        return out
    vals = [v for _, v in pts]
    if lift:
        mean = sum(vals) / len(vals)
        miss = max(abs(v - mean) for v in vals)
        out["plain"] = {"gain": "kG", "value": mean, "miss": miss, "ok": miss <= COS_OK_V if unit == "V" else None}
        k, z = shape._k(at), shape._zero(at)
        out["steps"] = []
        for p in lift.phases():
            _, e = look(z + 0.5 * (p["from"] + p["to"]) * k)
            out["steps"].append({"from": z + p["from"] * k, "to": z + p["to"] * k, "moving": p["moving"],
                                 "value": None if e is None else e * gain})
    else:
        # The plain law: volts = kCos x cos(angle to the floor). Least squares over the travel.
        den = sum(c * c for c in cs)
        kcos = sum(c * v for c, v in zip(cs, vals)) / den if den > 1e-9 else 0.0
        miss = max(abs(v - kcos * c) for c, v in zip(cs, vals))
        out["plain"] = {"gain": "kCos", "value": kcos, "miss": miss, "ok": miss <= COS_OK_V if unit == "V" else None}
    return out


def _partner(shape, spans, full, at):
    """The other mechanism whose position changes joint ``at``'s holding effort the most, and by how
    much each of them does: ``(index or None, {name: change})`` in N m or N."""
    change = {}
    for i, nm in enumerate(shape.names):
        if i == at:
            continue
        seen = []
        for own in (spans[at][0], 0.5 * (spans[at][0] + spans[at][1]), spans[at][1]):
            got = []
            for k in range(5):
                r = list(full)
                r[at], r[i] = own, spans[i][0] + (spans[i][1] - spans[i][0]) * k / 4
                e = _effort(shape, r, at)[1]
                if e is not None:
                    got.append(e)
            if got:
                seen.append(max(got) - min(got))
        change[nm] = max(seen) if seen else 0.0
    best = max(change, key=change.get) if change else None
    return (shape.names.index(best) if best is not None and change[best] > 1e-9 else None), change


def hold_table(shape, registered=None, others=None, n=TABLE_N, m=TABLE_M):
    """The holding volts as a table the robot code looks up (slothtune.json ``"gravity"``), or None
    without the motor and gearing.

    One mechanism, or one nothing else moves: ``{"unit": "V", "from", "to", "volts": [n numbers]}``,
    evenly spaced over its travel. One that another mechanism's position changes:
    ``{..., "with": "<that mechanism>", "with_from", "with_to", "volts": [m rows of n]}``, a row for each
    of the other's readings. A pose a four-bar can't take holds the nearest one that it can.
    ``"also"`` names any third mechanism that matters too, and where it was held.
    """
    at = shape.at
    per = shape._volts_per(at)
    if per is None:
        return None
    spans = _spans(shape, registered)
    full = _full(shape, spans, others)
    lo, hi, _ = spans[at]
    other, change = (None, {}) if len(shape.names) == 1 else _partner(shape, spans, full, at)

    def row(base):
        vals = []
        for k in range(n):
            r = list(base)
            r[at] = lo + (hi - lo) * k / (n - 1)
            e = _effort(shape, r, at)[1]
            vals.append(None if e is None else e * per)
        known = [i for i, v in enumerate(vals) if v is not None]
        if not known:
            return None
        return [vals[min(known, key=lambda i: abs(i - k))] if v is None else v for k, v in enumerate(vals)]
    out = {"unit": "V", "from": lo, "to": hi}
    if other is None:
        vals = row(full)
        if vals is None:
            return None
        out["volts"] = vals
        return out
    o_lo, o_hi, _ = spans[other]
    rows = []
    for j in range(m):
        base = list(full)
        base[other] = o_lo + (o_hi - o_lo) * j / (m - 1)
        vals = row(base)
        if vals is None:
            return None
        rows.append(vals)
    out.update({"with": shape.names[other], "with_from": o_lo, "with_to": o_hi, "volts": rows})
    also = {nm: full[shape.names.index(nm)] for nm, c in change.items()
            if nm != shape.names[other] and c * per > COS_OK_V}
    if also:
        out["also"] = also
    return out


def table_volts(table, reading, other=None):
    """What the robot code reads from a :func:`hold_table`: straight-line between its points, held at
    the ends. The robot library does the same sum."""
    def at(vals, x, lo, hi):
        if hi <= lo or len(vals) < 2:
            return vals[0]
        t = max(0.0, min(1.0, (x - lo) / (hi - lo))) * (len(vals) - 1)
        i = min(int(t), len(vals) - 2)
        return vals[i] + (vals[i + 1] - vals[i]) * (t - i)
    if "with" not in table:
        return at(table["volts"], reading, table["from"], table["to"])
    rows = [at(r, reading, table["from"], table["to"]) for r in table["volts"]]
    return at(rows, table["with_from"] if other is None else other, table["with_from"], table["with_to"])


def zones(data):
    """The robot's keep-out zones from slothtune.json: the usual ones its ``"frame"`` makes, then its own
    ``"keepouts"``. ``(zones, problems)``: a zone that doesn't read is left out and named."""
    data = data or {}
    out, problems = [], []
    f = data.get("frame")
    if isinstance(f, dict) and all(_real(f.get(k)) for k in ("front_m", "back_m", "top_m")):
        try:
            out.extend(keepout.standard_zones(f["front_m"], f["back_m"], f["top_m"], reach_front=f.get("reach_m"),
                                              reach_back=f.get("reach_m"), height=f.get("height_m"),
                                              bumper=f.get("bumper_m") or 0.0))
        except (TypeError, ValueError) as e:
            problems.append(f"The frame's numbers don't read: {e}")
    for z in data.get("keepouts") or []:
        try:
            out.append(keepout.normalize_zone(z))
        except ValueError as e:
            problems.append(str(e))
    return out, problems


def _zones_for(shape, zs):
    """A mechanism's first link starts where it is bolted on, which is often inside a zone (the
    frame's): a zone that holds that point lets that link through, and still stops everything past it."""
    if shape.fourbar:
        a = shape.fourbar.base
        fixed = {"crank": a, "rocker": (a[0] + shape.fourbar.ground[0], a[1] + shape.fourbar.ground[1])}
    else:
        fixed = {shape.names[0]: shape.chain.base}
    out = []
    for z in zs:
        z = keepout.normalize_zone(z)
        inside = [nm for nm, p in fixed.items() if keepout.distance({"a": p, "b": p, "r": 0.0}, dict(z, margin=0.0)) <= 0]
        out.append(dict(z, **{"except": list(z["except"]) + inside}) if inside else z)
    return out


def limits(shape, zs, registered=None, home=None, n=721, m=MAP_N):
    """What the zones allow, in the mechanisms' own readings. ``home`` is where it is now, by name (the
    middle of its travel for one not given): the limits offered are the clear stretch that holds it.

    Always ``{"joints", "home", "zones"}``; ``"none"`` when there are no zones. One mechanism (or a
    four-bar): ``"clear"`` (``[{"from", "to", "low_block", "high_block"}]``) and ``"offer"`` (``{"min",
    "max", "low_block", "high_block"}``, pulled in a little from each end a zone blocks). More than one:
    the asked-for mechanism is mapped against the one that carries it (the base: against what it
    carries), any third held at home: ``"map"`` (``{"a", "b", "r1", "r2", "block", "zones"}``; -1 clear,
    -2 a pose it can't take, else the zone), ``"box"`` (limits safe in any combination), ``"by_other"``
    (``{"of", "with", "rows": [{"at", "min", "max"}]}``: how the second one's limits move with the first)
    and ``"shares"``. ``"home_blocked"`` says what home itself is touching.
    """
    zs = _zones_for(shape, zs)
    spans = _spans(shape, registered)
    full = _full(shape, spans, home)
    names = shape.names
    out = {"joints": list(names), "home": dict(zip(names, full)), "zones": [z["name"] for z in zs]}
    if not zs:
        out["none"] = True
        return out

    def body(readings):
        return shape.body(shape.to_q(readings))
    if len(names) == 1:
        lo, hi, _ = spans[0]
        got = keepout.allowed_1d(lambda q: body([q[0]]), lo, hi, zs, n=n)
        out["clear"] = got["intervals"]
        mine = next((iv for iv in got["intervals"] if iv["from"] <= full[0] <= iv["to"]), None)
        if mine:
            pad = LIMIT_MARGIN * (mine["to"] - mine["from"])
            out["offer"] = {"min": mine["from"] + (pad if mine["low_block"] else 0.0),
                            "max": mine["to"] - (pad if mine["high_block"] else 0.0),
                            "low_block": mine["low_block"], "high_block": mine["high_block"]}
        else:
            out["home_blocked"] = keepout.hits(body(full), zs)[:1]
        return out
    a = shape.at - 1 if shape.at else 0
    b = a + 1

    def pair(q):
        r = list(full)
        r[a], r[b] = q[0], q[1]
        return body(r)
    amap = keepout.allowed_map(pair, spans[a][:2], spans[b][:2], zs, n1=m, n2=m)
    spot = (full[a], full[b])
    out["map"] = {"a": names[a], "b": names[b], "r1": amap["q1"], "r2": amap["q2"], "block": amap["block"],
                  "zones": amap["zones"]}
    out["shares"] = keepout.describe(amap, spot)
    held = [nm for i, nm in enumerate(names) if i not in (a, b)]
    if held:
        out["held"] = {nm: full[names.index(nm)] for nm in held}
    box = keepout.safe_box(amap, spot)
    if box:
        out["box"] = {names[a]: {"min": box["q1"][0], "max": box["q1"][1]},
                      names[b]: {"min": box["q2"][0], "max": box["q2"][1]}}
        out["by_other"] = {"of": names[b], "with": names[a],
                           "rows": [{"at": r["q1"], "min": r["lo"], "max": r["hi"]}
                                    for r in keepout.limits_by_other(amap, spot)]}
    else:
        out["home_blocked"] = keepout.hits(body(full), zs)[:1]
    return out


def _reach(shape):
    """The corners of a rectangle nothing of the mechanism can leave, for a drawing that holds still."""
    if shape.fourbar:
        f = shape.fourbar
        pts = [(f.base, f.crank + f.coupler), ((f.base[0] + f.ground[0], f.base[1] + f.ground[1]), f.rocker)]
    else:
        far = sum(j["length"] for j in shape.chain.joints) + sum(lift.total() for lift in shape.lifts if lift)
        pts = [(shape.chain.base, far)]
    return [(p[0] + sx * r, p[1] + sz * r) for p, r in pts for sx in (-1, 1) for sz in (-1, 1)]


def view(shape, registered=None, readings=None, zs=()):
    """What to draw at ``readings`` (by name; the middle of its travel for one not given): ``{"names",
    "readings", "parts", "masses", "zones", "hits", "clearance", "bounds"}``. ``parts`` is None for a
    pose a four-bar can't take. ``bounds`` holds the zones' corners and everywhere the mechanism can be."""
    spans = _spans(shape, registered)
    full = _full(shape, spans, readings)
    q = shape.to_q(full)
    parts = shape.body(q)
    pts = _reach(shape) + [(0.0, 0.0)]
    for z in zs:
        if z.get("kind") == "box":
            pts.extend((x, 0.0) for x in z["x"] if x is not None)
            pts.extend((0.0, v) for v in z["z"] if v is not None)
        else:
            pts.extend(z.get("points") or [])
    mine = _zones_for(shape, list(zs))
    clear = keepout.clearance(parts, mine) if mine else None
    return {"names": list(shape.names), "readings": dict(zip(shape.names, full)),
            "units": dict(zip(shape.names, shape.units)),
            "spans": {nm: {"from": s[0], "to": s[1], "limited": s[2]} for nm, s in zip(shape.names, spans)},
            "parts": parts, "masses": shape.masses_at(q) if parts is not None else [],
            "zones": [dict(z) for z in zs], "hits": keepout.hits(parts, mine) if mine else [],
            "clearance": None if not clear or not math.isfinite(clear["m"]) else clear,
            "bounds": {"x": [min(p[0] for p in pts), max(p[0] for p in pts)],
                       "z": [min(p[1] for p in pts), max(p[1] for p in pts)]}}


def lift_report(shape):
    """A lift's rigging in words and numbers: its travel, how much rope a meter of height takes, and each
    stretch of height with the sections that move in it. None when the asked-for mechanism isn't a lift."""
    at = shape.at
    lift = None if shape.fourbar else shape.lifts[at]
    if lift is None:
        return None
    k, z = shape._k(at), shape._zero(at)
    return {"rigging": lift.rigging, "travel_m": lift.total(), "rope_per_height": lift.rope_per_height(),
            "handoffs": [z + h * k for h in lift.handoffs()],
            "phases": [{"from": z + p["from"] * k, "to": z + p["to"] * k, "moving": p["moving"],
                        "hold_force_N": p["hold_force_N"], "mass_kg": p["mass_kg"]} for p in lift.phases()]}


def report(name, data, registered=None, readings=None):
    """Everything the Systems tab shows for one mechanism's shape, from the whole of slothtune.json:
    ``{"ok": True, "name", "names", "notes", "view", "curve", "limits", "lift", "table"}``, or
    ``{"ok": False, "error"}`` with what to fix. Nothing is saved."""
    data = data or {}
    try:
        shape = Shape(name, data.get("systems") or {}, registered)
        zs, problems = zones(data)
        return {"ok": True, "name": name, "names": list(shape.names), "notes": shape.notes + problems,
                "view": view(shape, registered, readings, zs),
                "curve": hold_curve(shape, registered, readings),
                "limits": limits(shape, zs, registered, readings),
                "lift": lift_report(shape),
                "table": hold_table(shape, registered, readings)}
    except ShapeError as e:
        return {"ok": False, "error": str(e)}
    except ValueError as e:                 # the math modules' own refusals
        return {"ok": False, "error": str(e)}
