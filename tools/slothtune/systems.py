"""The Systems tab's model: the robot's mechanisms grouped by subsystem, each tunable one's physics,
limits and safe test, and what a test of it showed.

* **Groups**: the code's subsystems (each class extending SubsystemBase, with the motors it gives
  the motor guard) and the design file's ``subsystem`` field, merged by name.
* **Tunable mechanisms**: what the robot code registers (``TunableSystem``), with its live state.
* **Settings**, in slothtune.json's ``"systems"``, one entry per mechanism: ``min``, ``max`` (its
  limits, found by moving it by hand), ``maxVelocity``, ``maxAccel`` (the team's caps: the robot
  enforces these four), ``link`` (its ReCalc or AMBcalc link) or ``physics`` (the same numbers typed in from
  the AMB spreadsheet), and ``unitsPerRadian`` (its units per radian of the mechanism, or for a
  flywheel per rad/s) when the units don't say.
"""

from __future__ import annotations

import math
import os
import re
import time

from . import advisor, mechanics, wiring
from . import analysis as A
from . import units as U

TWO_PI = 2 * math.pi


# ---------------------------------------------------------------------------- groups


def code_subsystems(project):
    """``{class name: [motor names]}`` for each class extending SubsystemBase, from the motors it
    hands the motor guard (the swerve modules' motors count as the drive train)."""
    out = {}
    stems = {}
    for rel, src in (getattr(project, "java", None) or {}).items():
        m = re.search(r"class\s+(\w+)\s+extends\s+SubsystemBase", src)
        if m:
            stems[os.path.basename(rel)] = m.group(1)
            out.setdefault(m.group(1), [])
    for d in wiring.discover(project):
        # Motors only: the swerve files also hold the gyro (a CAN Canandgyro since 11-28), which is
        # no drive-train motor.
        if d.get("kind") not in (None, "controller"):
            continue
        src = d.get("source") or ""
        if src.startswith("swerve/"):
            out.setdefault("Drive train", []).append(d["name"])
        elif src in stems:
            out[stems[src]].append(d["name"])
    # The drive subsystem's motors come from YAGSL's files, not its class: one group.
    for cls in [c for c, ms in out.items() if not ms and re.search(r"drive|swerve", c, re.I)]:
        if "Drive train" in out:
            del out[cls]
    return out


def in_code(project):
    """``{name: kind}`` for each mechanism the robot code registers, read from its source
    (``tune.system("Shooter", TunableSystem.Kind.FLYWHEEL)``): what it will register once it runs."""
    out = {}
    for src in (getattr(project, "java", None) or {}).values():
        for m in re.finditer(r'\.system\(\s*"([^"]+)"\s*,\s*(?:TunableSystem\.)?Kind\.(\w+)', src):
            out[m.group(1)] = m.group(2)
    return out


def groups(project, design=None, registered=()):
    """Each group: its name, where it was found (code, design), its motors and sensors, and the
    registered mechanisms in it (by a shared motor, or by name).

    A design subsystem joins the code's subsystem of the same name, or the one that holds all its
    motors: a design file drafted from the code calls the swerve motors "Drive" and a Feeder's
    motors by their own names, and those are the code's Drive train and Feeder. The design's name
    is kept in the group's ``aka``."""
    g = {}

    def grp(name):
        return g.setdefault(name, {"name": name, "from": [], "aka": [], "motors": [], "sensors": [], "systems": []})

    code = code_subsystems(project)
    for name, motors in code.items():
        e = grp(name)
        e["from"].append("code")
        e["motors"] += [m for m in motors if m not in e["motors"]]
    by_lower = {n.lower(): n for n in code}
    owner = {m: n for n, ms in code.items() for m in ms}
    design_motors = {}
    for d in (design or {}).get("motors") or []:
        if d.get("subsystem") and d.get("name"):
            design_motors.setdefault(d["subsystem"], []).append(d["name"])

    def home(sub):
        if sub.lower() in by_lower:
            return by_lower[sub.lower()]
        owners = {owner.get(m) for m in design_motors.get(sub) or []}
        return owners.pop() if len(owners) == 1 and None not in owners else sub

    for kind in ("motors", "sensors"):
        for d in (design or {}).get(kind) or []:
            if d.get("subsystem") and d.get("name"):
                name = home(d["subsystem"])
                e = grp(name)
                if "design" not in e["from"]:
                    e["from"].append("design")
                if d["subsystem"] != name and d["subsystem"] not in e["aka"]:
                    e["aka"].append(d["subsystem"])
                if d["name"] not in e[kind]:
                    e[kind].append(d["name"])
    def squash(x):
        return re.sub(r"[^a-z0-9]", "", x.lower())

    for s in registered:
        # By a shared motor, else the subsystem its name starts with, the longest: "Shooter pivot" is
        # ShooterPivot's, not Shooter's.
        named = [e for e in g.values() if squash(s["name"]).startswith(squash(e["name"]))]
        home = next((e for e in g.values() if set(s.get("motors") or []) & set(e["motors"])), None) \
            or max(named, key=lambda e: len(squash(e["name"])), default=None) \
            or grp(s["name"])
        home["systems"].append(s["name"])
    return sorted(g.values(), key=lambda e: (e["name"] != "Drive train", e["name"]))


# ---------------------------------------------------------------------------- settings and physics


def settings(project):
    return ((project.data.get("slothtune.json") or {}).get("systems") or {}) if project else {}


def physics(entry, kind=None):
    """The mechanism's physics from its ReCalc or AMBcalc link, or typed-in numbers, with the CAD's
    weights over theirs when saved; None without a link or numbers. ``kind`` is how the code
    registered it, which an AMBcalc mechanism link needs."""
    entry = entry or {}
    base = None
    if entry.get("link"):
        base = mechanics.from_link(entry["link"], kind)
    else:
        p = entry.get("physics")
        if isinstance(p, dict) and p.get("motor") in mechanics.MOTORS and p.get("ratio"):
            base = dict(p)
    # Decision 313: the CAD's weights (Calibrate, Model constants), saved as "cad", over the
    # calculator's or typed ones: the motor and ratio stay theirs. A starting point, as theirs is.
    cad = entry.get("cad")
    if base and isinstance(cad, dict) and cad.get("kind") == base.get("kind"):
        from . import cadphys
        return cadphys.apply(base, cad)
    return base


def scale(entry, units, mech):
    """How many of the system's units are one radian of the mechanism (for a flywheel, one rad/s;
    for an elevator, one meter). The entry's own, else from its units and gear ratio; None unknown."""
    if (entry or {}).get("unitsPerRadian"):
        return float(entry["unitsPerRadian"])
    u, g = (units or "").lower(), (mech or {}).get("ratio")
    if (mech or {}).get("kind") == "elevator":
        # One meter of travel: the drum turns 1 / (pi d) times (half that on a cascade), the motor g times that.
        d = mechanics.carriage_spool(mech)
        if "rot" in u and d:
            return (g if "motor" in u and g else 1.0) / (math.pi * d)
        return {"m": 1.0, "meter": 1.0, "meters": 1.0, "cm": 100.0, "mm": 1000.0,
                "in": 1 / 0.0254, "inch": 1 / 0.0254, "inches": 1 / 0.0254}.get(u)
    if "motor" in u and "rot" in u and g:
        return g / TWO_PI
    if "rpm" in u:
        # A motor's encoder in RPM is through the gearbox; "wheel RPM" is the mechanism's own.
        return (1 if "wheel" in u or "mechanism" in u else (g or 1)) * 60 / TWO_PI
    if "deg" in u:
        return 180 / math.pi
    if u.startswith("rad"):
        return 1.0
    if "rot" in u:
        return 1 / TWO_PI
    if u in ("m", "meter", "meters"):
        return 1.0
    return None


# The motor guard's motor names (MotorKind) to the physics table's (mechanics.MOTORS).
_PHYSICS_MOTOR = {"NEO_550": "NEO 550", "NEO_V1_1": "NEO", "NEO_2_0": "NEO 2.0", "VORTEX": "NEO Vortex"}


def _ratio_free(units):
    """True when a wheel's speeds are counted at the motor (motor RPM, motor rotations): the test's
    speeds in those units are the motor's own, the same whatever the gear ratio."""
    u = (units or "").lower()
    return ("rpm" in u and "wheel" not in u and "mechanism" not in u) or ("motor" in u and "rot" in u)


def starter(project, registered, design=None):
    """Decision 300: a first physics for a mechanism nobody has linked a calculator for yet, from
    what the robot already says about it - its kind (the code's ``tune.system``), its motors (the
    ones it names), their motor (the code's ``watch(..., MotorKind.X)``, else the design file's
    YAGSL type) and its gear ratio (the design file's).

    ``{"ok", "physics", "from", "missing"}``; ok only where the test it gives is safe without the
    rest: an arm with its gear ratio (a quarter of its free speed, half a second to get there), a
    flywheel or roller with its ratio or counted at the motor (its speeds then don't depend on the
    ratio). An elevator also needs its spool diameter: without it no speed in meters can be worked
    out. The weight and inertia stay unknown, so the test takes the slow default; a calculator link
    later gives the real gains."""
    from . import contract, design as D, motorinv
    registered = registered or {}
    kind = mechanics._FOR_KIND.get(str(registered.get("kind") or "").upper())
    if not kind:
        return {"ok": False, "missing": ["its kind: the code's tune.system(...) names it"]}
    names = list(registered.get("motors") or []) or [registered.get("name")]
    code = motorinv.code_kinds(project) if project else {}
    drawn = {m.get("name"): m for m in (design or {}).get("motors") or [] if m.get("name")}
    motor, said, ratio, frm, missing, notes = None, None, None, [], [], []
    for n in names:
        label = code.get(n)
        key = next((k for k, v in contract.MOTOR_KINDS.items() if v[0] == label), None) if label else None
        if key in _PHYSICS_MOTOR:
            motor, said = motor or _PHYSICS_MOTOR[key], said or "the code's motor guard"
        # The design file's YAGSL type (sparkmax_neo2): its motor half, by the design's own table.
        suffix = D.split_type(((drawn.get(n) or {}).get("motor") or {}).get("type"))[1]
        if not motor and suffix and mechanics.motor_name(D.MOTOR_SUFFIXES[suffix]):
            motor, said = mechanics.motor_name(D.MOTOR_SUFFIXES[suffix]), "the design file"
        g = (drawn.get(n) or {}).get("gearRatio")
        if ratio is None and isinstance(g, (int, float)) and g > 0:
            ratio = float(g)
    if motor:
        frm.append(f"{len(names)} × {motor} ({said})")
    else:
        missing.append("its motor: the code's watch(..., MotorKind.X) or the design file names it")
    if ratio:
        frm.append(f"ratio {ratio:g}:1 (the design file)")
    elif kind == "flywheel" and _ratio_free(registered.get("units")):
        ratio = 1.0
        notes.append("Gear ratio unknown, 1:1 used: its speeds are counted at the motor, so the test is the same either way.")
    else:
        missing.append("its gear ratio: the design file's gearRatio, or a calculator link")
    if kind == "elevator":
        missing.append("its spool diameter: type it in, or a calculator link")
    if missing:
        return {"ok": False, "from": frm, "missing": missing}
    notes.append("Weight unknown: the first test goes gently. A calculator link gives its real gains.")
    phys = {"kind": kind, "motor": motor, "count": len(names), "ratio": ratio, "efficiency": 1.0,
            "calculator": "the robot code", "notes": notes}
    return {"ok": True, "physics": phys, "from": frm, "missing": []}


def plan(entry, registered):
    """The safe test for a registered mechanism: ``{"ok", "vmax", "amax", "a", "b", "why"}``, or
    ``{"ok": False, "missing": [...]}`` saying what it still needs."""
    entry = entry or {}
    missing = []
    try:
        mech = physics(entry, registered.get("kind"))
    except ValueError as e:
        return {"ok": False, "missing": [f"its calculator link doesn't read: {e}"]}
    if not mech:
        missing.append("its physics: a ReCalc or AMBcalc link, or the numbers from the AMB spreadsheet")
    positional = registered.get("kind") in ("PIVOT", "ELEVATOR")
    lo, hi = registered.get("min"), registered.get("max")
    has_limits = all(isinstance(x, (int, float)) and math.isfinite(x) for x in (lo, hi)) and hi > lo
    if positional and not has_limits:
        missing.append("its limits: move it by hand to both ends")
    k = scale(entry, registered.get("units"), mech)
    if mech and k is None:
        missing.append(f"how many {registered.get('units') or 'units'} are one radian of it")
    if missing:
        return {"ok": False, "missing": missing}
    team = entry.get("maxVelocity") or registered.get("max_velocity")
    p = mechanics.test_plan(mech, (lo, hi) if positional else None, k,
                            team if isinstance(team, (int, float)) and math.isfinite(team) else None,
                            units=registered.get("units") or "")
    p.update(ok=True, scale=k, feedforward=mechanics.feedforward(mech), kind=mech["kind"])
    return p


# ---------------------------------------------------------------------------- what a test showed


def _legs(t, goal):
    """(start index, goal) each time the goal changes."""
    out = []
    for i, g in enumerate(goal):
        if g == g and (not out or g != out[-1][1]):
            out.append((i, g))
    return out


def told_map(told, legs, n):
    """``(a, b)`` that turn what the SPARK was told (its own units) into the mechanism's: ``a x told + b``, from
    where it stood as each move ended against that move's goal; None when the two don't fit (decision 527)."""
    ends = []
    for i, (_, g) in enumerate(legs):
        i1 = legs[i + 1][0] if i + 1 < len(legs) else n
        last = [x for x in told[max(0, i1 - 6):i1] if x is not None and x == x]
        # Still moving as the move ended: its code hadn't finished, so this end says nothing.
        if len(last) >= 3 and max(last) - min(last) <= 1e-4 * max(1e-9, abs(last[-1])):
            ends.append((last[-1], g))
    if len(ends) < 2:
        return None
    lo, hi = min(ends, key=lambda e: e[1]), max(ends, key=lambda e: e[1])
    if hi[1] - lo[1] <= 0 or abs(hi[0] - lo[0]) < 1e-9:
        return None
    a = (hi[1] - lo[1]) / (hi[0] - lo[0])
    b = lo[1] - a * lo[0]
    return (a, b) if all(abs(a * c + b - g) <= 0.01 * (hi[1] - lo[1]) for c, g in ends) else None


def asked(ch, legs):
    """The setpoint a pivot's or elevator's gains had to follow, and :func:`told_map`'s fit: what its SPARK was
    told, or the test's own moving goal (and None) when that isn't known. Decision 527: code that moves its goal
    along a profile of its own is behind the test's goal whatever its gains."""
    sp, told = ch.get("sp") or [], ch.get("told")
    fit = told_map(told, legs, len(ch.get("t") or [])) if told else None
    if not fit:
        return sp, None
    return [fit[0] * x + fit[1] if x is not None and x == x else s for x, s in zip(told, sp)], fit


TOP_WINDOW_S = 0.4      # its speed is read over this long, in two halves
TOP_VOLTS = 1.0         # the gains asked for this much more, and it went no faster


def topped_out(t, meas, sp, i0, i1, volts_per):
    """Decision 528: whether it hit a limit on this move: its speed flat and below its goal's while the error
    grew, though the growing error asked for ``TOP_VOLTS`` more (``volts_per``: kP's volts for each unit of
    error). ``{"speed", "asked"}`` (units a second), or None. A current limit, a weak battery or drag does
    this, and more kP does nothing for it."""
    if not volts_per or i1 - i0 < 8 or not all(x == x for x in t[i0:i1]):
        return None
    flat, b = [], i0
    for i in range(i0, i1):
        while b < i1 and t[b] - t[i] < TOP_WINDOW_S:
            b += 1
        if b >= i1:
            break
        m = next((k for k in range(i, b) if t[k] - t[i] >= TOP_WINDOW_S / 2), None)
        if m is None or m == i or m == b or any(meas[k] != meas[k] or sp[k] != sp[k] for k in (i, m, b)):
            continue
        v1, v2 = (meas[m] - meas[i]) / (t[m] - t[i]), (meas[b] - meas[m]) / (t[b] - t[m])
        want = (sp[b] - sp[i]) / (t[b] - t[i])
        v = (v1 + v2) / 2
        if v * want > 0 and abs(want) >= 1.1 * abs(v) and abs(v2 - v1) <= 0.05 * abs(v):
            flat.append((i, b, v, want))
    if not flat:
        return None
    first, last = flat[0][0], flat[-1][1]
    grew = abs(sp[last] - meas[last]) - abs(sp[first] - meas[first])
    if grew * abs(volts_per) < TOP_VOLTS:
        return None
    mid = flat[len(flat) // 2]
    return {"speed": abs(mid[2]), "asked": abs(mid[3])}


# What a mechanism's step test must show to be done tuning (the auto-tuner's targets).
OVERSHOOT_OK = 15.0          # percent of the move
RING_OS = 5.0                # still ringing at the next move with this much overshoot: too much kP
# Decision 700: what the step test finds, and the Troubleshoot problem that walks through it one check at a
# time. The gains are only one cause of each: slack, a loose encoder and two motors fighting shake it too.
WALK_SHAKY = {"type": "troubleshoot", "symptom": "mechanism_shaky"}
WALK_OFF = {"type": "troubleshoot", "symptom": "mechanism_off"}
ERROR_OK = {True: 2.0, False: 3.0}   # settled within, percent (positional, velocity)
LAG_OK = 10.0                # following the moving goal within this percent of the move
SLOWER, FASTER = 0.7, 1.5    # kP steps; never more than doubled or halved in one round
MUCH_SLOWER, MUCH_FASTER, FAR_LAG = 0.5, 2.0, 30.0   # when it hunts, or lags three times what is allowed
HUNT_PCT = 6.0               # a wheel's speed going up and down by this much of it, never settled: it hunts


def _gain(gains, name, k):
    v = gains.get(f"{name}/{k}")
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None


ANGLE_TO_RAD = {"deg": math.pi / 180, "degree": math.pi / 180, "degrees": math.pi / 180,
                "rad": 1.0, "radian": 1.0, "radians": 1.0}


def run_feedforward(ch, kind, units=""):
    """``{"kS", "kV", "kA", "kG", "r2"}`` fitted from a step test's own volts and speeds (the direct
    fit SysId cross-checks with): ``V = kG + kS*sgn(v) + kV*v + kA*a``, with kG for an elevator, or
    times cos(angle) for a pivot read in degrees or radians. For a mechanism with no physics
    entered; None without enough unsaturated motion or a good fit."""
    t, vel = ch.get("t") or [], ch.get("vel") or []
    pos = ch.get("pos") or []
    volts = [v for key, v in sorted(ch.items()) if re.fullmatch(r"volts\d+", key)]
    if not volts or len(t) < 40:
        return None
    n = min(len(t), len(vel), *(len(v) for v in volts))
    u = [sum(v[i] for v in volts) / len(volts) for i in range(n)]
    ang = ANGLE_TO_RAD.get((units or "").strip().lower()) if kind == "PIVOT" else None
    grav = kind == "ELEVATOR" or ang is not None
    top = max((abs(x) for x in vel[:n] if x == x), default=0.0)
    if top <= 0:
        return None
    rows, ys = [], []
    for i in range(1, n - 1):
        V, v, dt = u[i], vel[i], t[i + 1] - t[i - 1]
        if not (V == V and v == v) or abs(V) > 11.0 or dt <= 0 or abs(v) < 0.03 * top:
            continue
        a = (vel[i + 1] - vel[i - 1]) / dt
        if a != a:
            continue
        row = [math.copysign(1.0, v), v, a]
        if kind == "ELEVATOR":
            row = [1.0] + row
        elif ang is not None and i < len(pos) and pos[i] == pos[i]:
            row = [math.cos(pos[i] * ang)] + row
        elif ang is not None:
            continue
        rows.append(row)
        ys.append(V)
    if len(rows) < 30:
        return None
    beta, r2 = A.ols(rows, ys)
    if not beta or r2 < 0.8:
        return None
    kG, (kS, kV, kA) = (beta[0], beta[1:]) if grav else (0.0, beta)
    if kV <= 0:
        return None
    return {"kS": kS, "kV": kV, "kA": max(0.0, kA), "kG": kG, "r2": r2}


REFIT_R2 = 0.98             # a run that fits its volts and speeds this well measures kG and kV again
REFIT_KV, REFIT_KG = 0.10, 0.05   # and says so when a gain is off by this much of itself (kG by 0.03 V at least)


def spark_speed(ch, facts=None):
    """How many of its SPARK's speed units are one of the mechanism's units a second (9.55 for rad/s against RPM):
    a SPARK's kV is volts for each of ITS units, and a run's fit is in the code's. 1 when the gains aren't a
    SPARK's; None when they are and the run doesn't say (an older library, or nothing moved)."""
    vel, svel = ch.get("vel") or [], ch.get("svel") or []
    pairs = [(v, s) for v, s in zip(vel, svel) if v is not None and s is not None and math.isfinite(v) and math.isfinite(s)]
    if not pairs:
        return None if svel or (facts or {}).get("control") else 1.0
    top = max(abs(v) for v, _ in pairs)
    pairs = [(v, s) for v, s in pairs if top and abs(v) > 0.1 * top]
    if len(pairs) < 20:
        return None
    r = sum(v * s for v, s in pairs) / sum(v * v for v, _ in pairs)
    return None if r <= 0 else 1.0 if abs(r - 1) < 0.02 else r


UNITS_WHY = ("A SPARK's kV is volts for each of its own speed units, and this run doesn't say how those compare with the "
             "code's: a wrong one can send it to full speed. Put this version's library on the robot, then run it again.")

OWN_FF_WHY = ("Its code gives the SPARK volts of its own, so the same volts from the SPARK's gain would act twice. "
              "Change the number in its code instead.")


def tune_options(name, positional, moves, gains, ff=None, k=None, kind="", fit=None, own_ff=False, limit=None,
                 plain=False, speed=False, per_v=1.0):
    """Every change worth trying for a mechanism after its step test, the likeliest first: each
    ``{"title", "why", "action"}`` with a ``gains`` action (its own ``Name/k`` gains only) or a
    ``person`` one (a gain it doesn't have, a kP of 0); ``save`` alone when it meets every goal.

    A pivot or elevator: gravity first (kG from the physics, when it has none), then overshoot or
    ringing (kP x0.7), lag behind the moving goal (kV from the physics, then kP x1.5), settling
    short (kP x1.5). A flywheel or roller: kV from the physics, overshoot (kP x0.7), then a steady
    miss (kV scaled by goal over what it reached, kept within half and double; then kP x1.5).
    Without physics entered, kG and kV come from this run's own volts and speeds. ``own_ff`` (decision 523):
    its code adds its own feedforward, so kG and kV are named for a person to change there, never set here.
    ``plain`` (decision 529): plain Position mode, where REV applies no kV, so its speed's volts belong in the code;
    ``speed``: the code sends some already. ``per_v`` (decision 642): :func:`spark_speed`. A run that measures kV or
    kG well says so when the one set is wrong (decision 644). ``limit`` (decision 528): the title and why of a limit it hit; its lag is then no reason for more kP."""
    if not moves:
        return []
    worst_os = max(mv["overshoot_pct"] for mv in moves)
    worst_err = max(abs(mv["error_pct"]) for mv in moves)
    worst_lag = max(mv.get("track_pct") or 0.0 for mv in moves)
    unsettled = [mv for mv in moves if mv["settle_s"] is None]
    kP, kV, kG = (_gain(gains, name, x) for x in ("kP", "kV", "kG"))
    has = lambda x: f"{name}/{x}" in gains   # noqa: E731
    # A wheel that hunts swings its volts end to end: nothing it did measures its kV, and its average speed isn't a miss.
    swing = max(mv.get("swing_pct") or 0.0 for mv in moves)
    hunts = not positional and bool(unsettled) and swing > HUNT_PCT
    fit = None if hunts else fit
    phys_kv = ff["kV"] / k if ff and ff.get("kV") and k else None
    phys_kg = ff.get("kG") if ff else None
    src_kv = src_kg = "from the physics"
    if phys_kv is None and fit:
        phys_kv, src_kv = fit["kV"], "from this run"
    if phys_kg is None and fit and fit.get("kG"):
        phys_kg, src_kg = fit["kG"], "from this run"
    out = []

    def change(key, value, title, why):
        out.append({"title": title, "why": why, "action": {"type": "gains", "values": {f"{name}/{key}": round(value, 8)}}})

    def feed(key, value, src, why):
        if key == "kV" and plain and not speed:
            out.append({"title": f"Send the volts for its speed with its setpoint: kV about {value:.4g} {src_kv}",
                        "why": f"{why} REV applies no kV in plain Position mode, so the code has to send them.",
                        "action": {"type": "person"}, "in_code": True})
        elif own_ff or (key == "kV" and plain):
            # Decision 525: "in_code": a check for a person, which the tuner goes past to the kP it can change.
            # Whether the code's own number is right isn't known here, so it says check, not add.
            out.append({"title": f"Check {key} in its code: about {value:.3g} V {src}" if key == "kG" else
                        f"Check {key} in its code: about {value:.4g} {src}", "why": f"{why} {OWN_FF_WHY}",
                        "action": {"type": "person"}, "in_code": True})
        elif key == "kV" and per_v is None:
            out.append({"title": "Its kV isn't set: its SPARK's speed unit isn't known", "why": UNITS_WHY,
                        "action": {"type": "person"}, "in_code": True})
        elif key == "kV":
            change(key, value / per_v, f"Add kV {value / per_v:.4g} ({src})", why)
        else:
            change(key, value, f"Add kG {value:.3g} V ({src})", why)

    def refit():
        """Decision 644: the first run barely moves it, so what it measures is rough. A later one that fits well
        and says otherwise is believed, before kP is asked to make up for it."""
        if not (fit and (fit.get("r2") or 0) >= REFIT_R2 and per_v and not own_ff):
            return
        kg, kv = fit.get("kG"), fit["kV"] / per_v
        if kV and kV > 0 and not plain and abs(kv / kV - 1) >= REFIT_KV:
            kv = kV * min(2.0, max(0.5, kv / kV))
            change("kV", kv, f"This run measures kV better: {kV:.4g} to {kv:.4g}",
                   "It moved well enough to measure the volts for its speed, and the kV it has is off.")
        if kind == "ELEVATOR" and kG and kg and kg > 0.02 and abs(kg - kG) >= max(0.03, REFIT_KG * abs(kG)):
            change("kG", kg, f"This run measures kG better: {kG:.3g} to {kg:.3g} V",
                   "It moved well enough to measure the volts that hold it up, and the kG it has is off.")

    def kp(factor, title, why):
        if not has("kP"):
            out.append({"title": f"{title}: it has no kP to change", "why": why, "action": {"type": "person"}})
        elif not kP:
            out.append({"title": f"{title}, but its kP is 0", "why": "Give kP a starting value by hand; the tuner scales what is there.",
                        "action": {"type": "person"}})
        else:
            change("kP", kP * factor, f"{title}: kP {kP:.4g} to {kP * factor:.4g}", why)

    if positional:
        if worst_err > ERROR_OK[True] and kind in ("ELEVATOR", "PIVOT") and has("kG") and not kG and phys_kg and phys_kg > 0.02:
            feed("kG", phys_kg, src_kg,
                   "Gravity pulls it short of every goal: kG holds it up so kP only has to move it.")
        if worst_err > ERROR_OK[True] or worst_lag > LAG_OK or worst_os > OVERSHOOT_OK or unsettled:
            refit()
        if worst_os > OVERSHOOT_OK:
            kp(SLOWER, f"Overshoots {worst_os:.0f}%", "It passes the goal and comes back: less kP.")
        elif unsettled and worst_os > RING_OS:
            kp(SLOWER, "Still ringing at the next move", "It swings past and back without settling: less kP.")
        if worst_lag > LAG_OK and limit:
            out.append({"title": limit[0], "why": limit[1], "action": {"type": "person"}})
        elif worst_lag > LAG_OK:
            if has("kV") and not kV and phys_kv:
                feed("kV", phys_kv, src_kv,
                     "It falls behind the moving goal: kV gives the volts for the speed, so kP only corrects.")
            if worst_os <= OVERSHOOT_OK:
                kp(MUCH_FASTER if worst_lag > FAR_LAG else FASTER, f"Lags {worst_lag:.0f}% behind the moving goal", "It can't keep up with the goal as it moves: more kP.")
        elif (worst_err > ERROR_OK[True] or unsettled) and worst_os <= RING_OS:
            kp(FASTER, f"Settles {worst_err:.1f}% off its goals", "It stops short: more kP pulls it the rest of the way.")
    else:
        if has("kV") and not kV and phys_kv and not (own_ff and worst_err <= ERROR_OK[False] and not unsettled):
            feed("kV", phys_kv, src_kv, "kV gives the volts for each speed, so kP only corrects what is left.")
        if hunts:
            kp(MUCH_SLOWER, f"Its speed hunts, {swing:.0f}% up and down", "It swings past its speed and back without settling: "
               "kP is far too strong.")
        elif worst_os > OVERSHOOT_OK:
            kp(SLOWER, f"Overshoots {worst_os:.0f}%", "It passes its speed and comes back: less kP.")
        if hunts:
            pass   # nothing else it did this run says anything about its gains
        elif worst_err > ERROR_OK[False]:
            ratios = sorted(mv["goal"] / mv["final"] for mv in moves if mv.get("final") and mv["goal"] and mv["goal"] * mv["final"] > 0)
            if kV and ratios:
                r = min(2.0, max(0.5, ratios[len(ratios) // 2]))
                change("kV", kV * r, f"Settles {worst_err:.1f}% off its speed: kV {kV:.4g} to {kV * r:.4g}",
                       "It holds the wrong speed: kV scaled by how far off it settled.")
            if worst_os <= OVERSHOOT_OK:
                kp(FASTER, f"Settles {worst_err:.1f}% off its speed", "It holds the wrong speed: more kP.")
        elif unsettled and worst_os <= OVERSHOOT_OK:
            kp(SLOWER, "Never settles at its speed", "It hunts around its speed: less kP.")
    if not out:
        out.append({"title": "Meets every goal", "why": "Save its gains to slothtune.json.", "action": {"type": "save"}})
    return out


def tune_next(name, positional, moves, gains, ff=None, k=None, kind="", fit=None, own_ff=False):
    """The first of :func:`tune_options`: the one change to try next, or None without moves."""
    opts = tune_options(name, positional, moves, gains, ff, k, kind, fit, own_ff)
    return opts[0] if opts else None


def change_key(values, gains):
    """What a change does, to remember one that made things worse: ``(gain, "set"/"up"/"down")``."""
    (k, v), = values.items()
    now = gains.get(k)
    return k, "set" if not now else "up" if v > now else "down"


def step_cost(moves, positional):
    """One number to rank a mechanism's runs by: overshoot, the miss, lag and moves never settled
    (lower is better). The auto-tuner ends on the round with the lowest."""
    if not moves:
        return None
    return round(2 * max(mv["overshoot_pct"] for mv in moves) + 5 * max(abs(mv["error_pct"]) for mv in moves)
                 + (max(mv.get("track_pct") or 0.0 for mv in moves) if positional else 0.0)
                 + 10 * sum(mv["settle_s"] is None for mv in moves), 3)


BUZZ_V = 1.0   # the applied volts jumping this far around the hold, sitting still, is a buzz


def _buzz(hold, hv, amps, i0, i1, band):
    """How hard it buzzes holding still: the 90th percentile of how far the applied volts (and the
    current) sit from their middle, over the samples where it is still within its settle band of
    where it ends. A SPARK's D term kicks the output for a millisecond at each encoder count; the
    status frames catch some of those kicks, so a buzzing hold reads as volts that jump about while
    the position doesn't. None when there is too little still time to judge."""
    if len(hold) < 10 or len(hv) < 10:
        return None, None
    end = hold[-1]
    still = [j for j in range(min(len(hold), len(hv))) if abs(hold[j] - end) <= band]
    if len(still) < 10:
        return None, None

    def p90(xs):
        xs = sorted(xs)
        mid = xs[len(xs) // 2]
        dev = sorted(abs(x - mid) for x in xs)
        return dev[int(0.9 * (len(dev) - 1))]
    bv = p90([hv[j] for j in still])
    ia = [sum(a[i0 + j] for a in amps if i0 + j < len(a) and a[i0 + j] == a[i0 + j]) for j in still] if amps else []
    return bv, (p90(ia) if len(ia) >= 10 else None)


SETTLED_S = 0.2     # settled means it stayed inside its band this long (or a fifth of a short hold)


def settle_time(ts, hold, g, band):
    """Seconds until it was inside ``band`` of ``g`` for good, or None. Decision 643: the last reading alone inside
    the band isn't settled: a wheel swinging past its speed ten times a second is inside it now and then."""
    out = next((j for j in range(len(hold) - 1, -1, -1) if abs(hold[j] - g) > band), -1)
    if out + 1 >= len(hold) or (out >= 0 and ts[-1] - ts[out + 1] < min(SETTLED_S, 0.2 * (ts[-1] - ts[0]))):
        return None
    return ts[out + 1] - ts[0]


def step_report(doc, all_settings=None, gains=None):
    """A system_step run: per move, how closely it followed the moving goal, how far it overshot,
    how long it took to settle and what it settled at, and the volts it held with against what the
    physics say; with advice on the gains, and (from the gains it ran with) the one change to try
    next."""
    ch = doc.get("channels") or {}
    t, pos, vel, sp, goal = (ch.get(k) or [] for k in ("t", "pos", "vel", "sp", "goal"))
    notes = doc.get("notes") or []
    m = next((re.match(r"system: (.+) \((\w+), (.*)\)$", n) for n in notes if n.startswith("system: ")), None)
    name, kind, units = (m.group(1), m.group(2), m.group(3)) if m else ("the mechanism", "PIVOT", "")
    entry = (all_settings or {}).get(name)
    positional = kind in ("PIVOT", "ELEVATOR")
    meas = pos if positional else vel
    volts = [v for k, v in sorted(ch.items()) if re.fullmatch(r"volts\d+", k)]
    amps = [v for k, v in sorted(ch.items()) if re.fullmatch(r"amps\d+", k)]
    sim = doc.get("env") == "SIM"
    # A simulated mechanism with physics (the Examples robot) moves; one without never does.
    seen = [x for x in meas if x == x]
    modeled = bool(seen) and max(seen) - min(seen) > 1e-6
    F, moves = [], []
    legs = _legs(t, goal)
    test_sp, own_late, tops = sp, [], []
    kp_now = _gain(gains or doc.get("gains") or {}, name, "kP")
    sp, fit = asked(ch, legs) if positional else (sp, None)
    sizes = [abs(g - legs[n - 1][1]) for n, (_, g) in enumerate(legs) if n]
    biggest = max(sizes, default=0.0)
    for n, (i0, g) in enumerate(legs):
        # A pivot's or elevator's first leg only takes it from wherever it was to the first goal:
        # its size is chance (none at all when the last test left it there), so it isn't judged.
        if positional and n == 0 and len(legs) > 1:
            continue
        i1 = legs[n + 1][0] if n + 1 < len(legs) else len(t)
        start = meas[i0] if i0 < len(meas) else float("nan")
        step = g - (legs[n - 1][1] if n else start)
        # A tiny step makes every percentage of it huge: judged only against the moves that matter.
        if not step or step != step or (biggest and abs(step) < 0.05 * biggest):
            continue
        # Decision 646: a wheel told to stop coasts down. That is no move its gains are judged on.
        if not positional and not g:
            continue
        # The goal reaches its target when sp does; after that, the hold.
        near = 0.002 * abs(step) if fit else 1e-9
        arrive = next((i for i in range(i0, i1) if i < len(sp) and abs(sp[i] - g) <= near), i1 - 1)
        if fit:
            due = next((i for i in range(i0, i1) if i < len(test_sp) and abs(test_sp[i] - g) < 1e-9), None)
            if due is not None:
                own_late.append(t[arrive] - t[due])
        track = max((abs(meas[i] - sp[i]) for i in range(i0, arrive) if i < len(meas) and meas[i] == meas[i]), default=0.0)
        # REV's kP is the part of full output for each unit of error (the SPARK's): 12 V of it.
        top = topped_out(t, meas, sp, i0, min(i1, len(meas), len(sp)), 12.0 * kp_now / fit[0]) if fit and kp_now else None
        if top:
            tops.append(top)
        held_at = [i for i in range(arrive, i1) if i < len(meas) and meas[i] == meas[i]]
        hold = [meas[i] for i in held_at]
        if not hold:
            continue
        tail = hold[-max(1, len(hold) // 4):]
        final = sum(tail) / len(tail)
        # Overshoot is the swing past where it settled: settling off the goal is the error's.
        past = max(((x - final) * math.copysign(1, step) for x in hold), default=0.0)
        overshoot = max(0.0, past) / abs(step) * 100
        err = (final - g) / abs(step) * 100 if positional else (final - g) / abs(g) * 100 if g else 0.0
        band = 0.02 * abs(step) if positional else 0.03 * abs(g or step)
        settle = settle_time([t[i] for i in held_at], hold, g, band)
        hv = [sum(v[i] for v in volts if i < len(v)) / max(1, len(volts)) for i in range(arrive, i1)]
        hv = [x for x in hv if x == x]
        buzz_v, buzz_a = _buzz(hold, hv, amps, arrive, i1, band)
        moves.append({"goal": g, "step": step, "track_error": track, "track_pct": track / abs(step) * 100,
                      "overshoot_pct": overshoot, "error_pct": err, "final": final,
                      "settle_s": settle, "swing_pct": 0.0 if positional or not g else (max(tail) - min(tail)) / abs(g) * 100,
                      "hold_volts": sum(hv[-len(tail):]) / len(tail) if hv else None,
                      "buzz_v": buzz_v, "buzz_a": buzz_a})
    if not moves:
        return {"test": "system_step", "env": doc.get("env", ""), "summary": "Nothing to judge: no move was recorded.",
                "findings": [], "targets": [], "score": None, "next": None, "modules": {}, "moves": []}
    worst_os = max(mv["overshoot_pct"] for mv in moves)
    worst_err = max(abs(mv["error_pct"]) for mv in moves)
    slow = [mv for mv in moves if mv["settle_s"] is None]
    gains = gains or doc.get("gains") or {}
    plan_ = plan(entry, {"kind": kind, "units": units, "min": (doc.get("meta") or {}).get("min"),
                         "max": (doc.get("meta") or {}).get("max")}) if entry else {"ok": False}
    ff = plan_.get("feedforward") if plan_.get("ok") else None
    k = plan_.get("scale") if plan_.get("ok") else None
    facts = (doc.get("mechanism") or {}).get("registered") or {}
    own_ff, speed, plain = bool(facts.get("own_ff")), bool(facts.get("speed")), facts.get("control") == "Position"
    run_ff = run_feedforward(ch, kind, units)
    per_v = spark_speed(ch, facts)
    actions = []
    limit = None
    if tops and max(mv["track_pct"] for mv in moves) > LAG_OK:
        said, f_said = U.system_unit(units)
        top = max(tops, key=lambda x: x["asked"] - x["speed"])
        limit = (f"{name} stops at {top['speed'] * f_said:.3g} {said} a second while its goal moves at {top['asked'] * f_said:.3g}: "
                 "a limit, not its gains",
                 "It fell further behind, its gains asked for more volts, and it went no faster. Look at its motor's current limit "
                 "and the battery first, then for something rubbing, then its gearing. Or ask for less speed, in the test and in "
                 "its code.")
    if modeled or not sim:
        if limit:
            F.append(advisor.finding("warn", limit[0], limit[1], WALK_OFF, code="sys.topped_out"))
        lag = max(mv["track_pct"] for mv in moves) if positional else 0.0
        kv = ff["kV"] / k if ff and ff.get("kV") and k else (run_ff or {}).get("kV")
        line = speed_line(facts.get("call"), kv) if plain and not speed and not limit and lag > LAG_OK else ""
        if line:
            F.append(advisor.finding("warn", f"{name} runs {lag:.0f}% of the move behind: its setpoint carries no speed",
                                     "In plain Position mode REV applies no kV, so it has to fall behind before kP moves it. With this "
                                     f"line in its code the volts for its speed go out with the setpoint, and kP only corrects. {LINE_NEEDS}",
                                     code="sys.no_speed_volts", line=line))
        if worst_os > 15:
            F.append(advisor.finding("warn", f"{name} overshoots {worst_os:.0f}%",
                                     "It passes the goal and comes back: less kP, or some kD to brake it.", WALK_SHAKY, code="sys.overshoot"))
        if worst_err > (2 if positional else 3):
            missed = [mv for mv in moves if abs(mv["error_pct"]) > (2 if positional else 3)]
            word = "short of" if all(mv["error_pct"] * math.copysign(1, mv["step"]) < 0 for mv in missed) else "off"
            why = f"It settles {worst_err:.1f}% {word} the goal: "
            if not positional and ff and k:
                kv = ff["kV"] / k
                why += (f"the physics say a kV of {kv:.4g} volts per {units} holds it at speed "
                        "(the SPARK's own feedforward), so kP only has to correct what is left.")
                if own_ff:
                    why += " " + OWN_FF_WHY
                elif per_v:
                    actions.append({"type": "system_gains", "values": {f"{name}/kV": round(kv / per_v, 8)},
                                    "label": f"Try kV {kv / per_v:.4g} (from the physics)"})
            else:
                why += ("more kP pulls it the rest of the way; a mechanism that sags under gravity wants "
                        "kG (or kCos for an arm) so kP isn't holding it up.")
            F.append(advisor.finding("warn", f"{name} settles {worst_err:.1f}% {word} its goals", why, WALK_OFF, code="sys.settles_off"))
        buzzy = [mv for mv in moves if (mv.get("buzz_v") or 0) > BUZZ_V]
        late = sorted(own_late)[len(own_late) // 2] if own_late else 0.0
        if late >= 0.1:
            F.append(advisor.finding("info", f"{name}'s own profile ends {late:.1f} s after the test's",
                                     "Its code moves the goal at its own speed and acceleration, slower than this test asks. That "
                                     "isn't the gains' doing, so it is judged against what its SPARK was told. To make it quicker, "
                                     "raise the speed or the acceleration in its code, a little at a time.", code="sys.own_profile"))
        if buzzy and positional and not sim:
            bv = max(mv["buzz_v"] for mv in buzzy)
            ba = max((mv.get("buzz_a") or 0) for mv in buzzy)
            F.append(advisor.finding("warn", f"{name} buzzes while it holds still",
                                     f"Sitting at its goal, its output jumps about {bv:.1f} V around the hold"
                                     + (f" (its current about {ba:.0f} A)" if ba else "") + ": kD kicking at each encoder count, "
                                     "or kP fighting slack. Less kD first; you will hear it stop.", WALK_SHAKY, code="sys.buzz"))
        if slow:
            F.append(advisor.finding("warn", f"{name} never settled within {'2' if positional else '3'}% on "
                                     f"{len(slow)} of {len(moves)} moves",
                                     "It is still moving (ringing) or still short when the next move starts: watch the graph.", code="sys.not_settled"))
        if ff and volts and not positional:
            held = [mv for mv in moves if mv["hold_volts"] is not None and mv["goal"]]
            if held and k:
                mv = held[-1]
                want = ff["kV"] * mv["goal"] / k
                said, f_said = U.system_unit(units)   # its speed, in the team's units
                F.append(advisor.finding("info", f"Holding {mv['goal'] * f_said:.0f} {said} took {mv['hold_volts']:.2f} V; "
                                         f"the physics say {want:.2f} V",
                                         "Far apart means the physical data (ratio, inertia, motor) or the units are off, "
                                         "or friction the model leaves out.", code="sys.hold_volts"))
    score = None if sim else max(0, round(100 - 2 * worst_os - 5 * worst_err - 10 * len(slow)))
    judged = f"{len(moves)} moves: overshoot up to {worst_os:.0f}%, settled within {worst_err:.1f}% of the goal."
    summary = (judged if not sim else
               f"Simulator, practice only (it never counts for the real robot). {judged}" if modeled else
               UNMODELED)
    judged_ok = modeled or not sim
    options = tune_options(name, positional, moves, gains, ff, k, kind, run_ff, own_ff, limit, plain, speed, per_v) if judged_ok else []
    nxt = options[0] if options else None
    return {"test": "system_step", "env": doc.get("env", ""), "summary": summary, "findings": F, "targets": [],
            "score": score, "cost": step_cost(moves, positional) if judged_ok else None, "next": nxt, "options": options,
            "modules": {}, "moves": moves, "actions": actions, "told": list(fit) if fit else None,
            "limit": limit[0] if limit else None,
            "system": {"name": name, "kind": kind, "units": units}}


UNMODELED = "Simulator: the mechanism's physics aren't modeled, so only the sequence was checked."
# Decision 532: a measuring run in a simulator without its physics, which the robot program calls jammed.
SIM_STILL = ("Simulator: it never moved. Either its physics aren't modeled here, or something in the simulator holds it. "
             "Nothing was measured.")
# Decision 639, volts: an arm that holds less gravity than this (a spring balances it, or a simulator gives it none)
# can't say where level is, and being wrong about level then costs it under a tenth of a volt.
LEVEL_KG = 0.05


def home_report(doc):
    """A system_home run: held at one end, its saved limits moved into this boot's readings."""
    meta = doc.get("meta") or {}
    notes = doc.get("notes") or []
    m = next((re.match(r"system: (.+) \((\w+), (.*)\), held at its (.+)$", n) for n in notes if n.startswith("system: ")), None)
    name, units, end = (m.group(1), m.group(3), m.group(4)) if m else ("the mechanism", "", "end")
    shift, lo, hi = meta.get("shift"), meta.get("min"), meta.get("max")
    F = []
    if shift is None:
        summary = "It wasn't homed."
        F.append(advisor.finding("error", f"{name} isn't homed", doc.get("message") or "Disable the robot, hold it "
                                 "still at one of its ends, and home it again.", code="sys.not_homed"))
    else:
        said, f = U.system_unit(units)
        summary = f"{name} homed at its {end}: limits {lo * f:.4g} to {hi * f:.4g} {said} for this boot."
        F.append(advisor.finding("ok", f"Homed at its {end}", f"Its saved limits moved {shift * f:.4g} {said}, into "
                                 "this boot's encoder readings. Tests may move it now.", code="sys.homed"))
        if lo is not None and hi is not None and abs(shift) > hi - lo:
            F.append(advisor.finding("warn", "That moved them more than its whole range", f"If it wasn't really at "
                                     f"its {end}, set its limits by hand instead.", code="sys.home_shift"))
    return {"test": "system_home", "env": doc.get("env", ""), "summary": summary, "findings": F, "targets": [],
            "score": None, "next": None, "modules": {}, "limits": {"min": lo, "max": hi, "units": units, "name": name}}


def limits_report(doc):
    """A system_limits run: the range a person moved it through."""
    meta = doc.get("meta") or {}
    notes = doc.get("notes") or []
    m = next((re.match(r"system: (.+) \((\w+), (.*)\)$", n) for n in notes if n.startswith("system: ")), None)
    name, units = (m.group(1), m.group(3)) if m else ("the mechanism", "")
    lo, hi = meta.get("min"), meta.get("max")
    F = []
    if lo is None or hi is None:
        summary = "Nothing was recorded."
    elif hi - lo <= 1e-3 * max(1, abs(lo), abs(hi)):
        summary = "It didn't move: nobody moved it, or its position isn't being read."
        F.append(advisor.finding("error", f"{name} didn't move", "Move it by hand all the way both ways while the "
                                 "readout runs. If it moved and the numbers didn't, the code reads the wrong encoder.", code="sys.limits_no_move"))
    else:
        said, f_said = U.system_unit(units)   # the words in the team's units; "limits" keeps the code's
        summary = f"{name}: {lo * f_said:.4g} to {hi * f_said:.4g} {said}."
        F.append(advisor.finding("ok", f"Limits {lo * f_said:.4g} to {hi * f_said:.4g} {said}",
                                 "Held for this session; save them so the robot keeps them after a restart.", code="sys.limits"))
        r = meta.get("sensor_r")
        if isinstance(r, (int, float)):
            if abs(r) < 0.98:
                F.append(advisor.finding("warn", "Its reading and its motor's own encoder didn't move together",
                                         f"r {abs(r):.3f}, where 1 is a straight line: a belt or gear slipping, a loose "
                                         "magnet or set screw, or the code reading a different encoder. Find it before "
                                         "any test moves it.", code="sys.encoders_disagree"))
            else:
                F.append(advisor.finding("ok", "Its reading and its motor's own encoder agree",
                                         f"They moved together as it was moved by hand (r {abs(r):.3f}).", code="sys.encoders_agree"))
    return {"test": "system_limits", "env": doc.get("env", ""), "summary": summary, "findings": F, "targets": [],
            "score": None, "next": None, "modules": {}, "limits": {"min": lo, "max": hi, "units": units, "name": name}}


# ---------------------------------------------------------------------------- model-based tuning


# The gains the tool sets in each SPARK closed-loop mode (REV applies kV and kA only in some). A
# position loop the code profiles on the roboRIO (plain Position) gets no speed feedforward, and
# its kS is left as the team set it (modeltune.MODE_FF).
MODE_GAINS = {
    "Position": ("kP", "kD", "kG", "kCos"),
    "MAXMotionPosition": ("kP", "kD", "kS", "kV", "kA", "kG", "kCos", "mmCruise", "mmAccel"),
    "Velocity": ("kP", "kI", "kS", "kV", "iZone"),
    "MAXMotionVelocity": ("kP", "kI", "kS", "kV", "kA", "mmAccel", "iZone"),
}
# The gains each mode's design takes as zero: set to zero, so an old one doesn't act on top (an old kI
# winding up under the LQR's kP and kD; a kD in a speed loop).
# Plain Position's kS too (decision 79): with no profile to sign it, an error-signed kS dithers at the target.
MODE_ZERO = {"Position": ("kI", "kS"), "MAXMotionPosition": ("kI",), "Velocity": ("kD",), "MAXMotionVelocity": ("kD",)}


def control_name(told):
    """The robot's word for how its code runs a SPARK, as the tables here name it. REV's own names for MAXMotion
    end in Control ("MAXMotionPositionControl"); decision 520: they were never recognized, so a mechanism on
    MAXMotion was tuned as plain Position, without its kS, kV, kA, cruise and acceleration."""
    return re.sub(r"Control$", "", told or "")


def _arguments(src, start):
    """The arguments of a call whose bracket opened just before ``start``, as the code has them."""
    depth, at, out = 1, start, []
    for i in range(start, len(src)):
        c = src[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if not depth:
                return out + [src[at:i].strip()]
        elif c == "," and depth == 1:
            out.append(src[at:i].strip())
            at = i + 1
    return out


def _terms(expr):
    """The parts a sum in the code adds up, split where its + and - are outside every bracket."""
    out, depth, at = [], 0, 0
    for i, c in enumerate(expr):
        depth += (c in "([{") - (c in ")]}")
        if c in "+-" and not depth and expr[at:i].strip() and expr[:i].rstrip()[-1:] not in "*/(,+-":
            out.append(expr[at:i].strip())
            at = i + 1
    return [x for x in out + [expr[at:].strip()] if x]


def sent_volts(args, src=""):
    """The parts of the feedforward a setSetpoint call gives of its own; none for a plain 0 or no feedforward. A name
    ``src`` sets once is followed to what it is set to (``double ff = feedforward.calculate(...)``)."""
    if len(args) < 4 or re.fullmatch(r"0+(?:\.0*)?[dDfF]?", args[3]):
        return []
    out = []
    for t in _terms(args[3]):
        set_to = re.findall(r"(?<![\w.])" + re.escape(t) + r"\s*=(?!=)\s*([^;]+);", src) if re.fullmatch(r"\w+", t) else []
        out += _terms(" ".join(set_to[0].split())) if len(set_to) == 1 else [t]
    return out


def moves_with(term, src=""):
    """Whether a part of a feedforward follows its profile's speed: True, False, or None when ``term`` is a name or a
    method this file doesn't show. A method's own body is read for it."""
    if re.search("velocity", term, re.I):
        return True
    call = re.match(r"(?:this\.)?(\w+)\s*\(", term)
    if call:
        body = re.search(r"\bdouble\s+" + call.group(1) + r"\s*\([^)]*\)\s*\{([^}]*)\}", src)
        return bool(re.search("velocity", body.group(1), re.I)) if body else None
    # Another object's method: only the library's own holding volts, and arithmetic, are known to have no speed in them.
    if any(m not in ("gravityVolts",) and o != "Math" for o, m in re.findall(r"\b(\w+)\.(\w+)\s*\(", term)):
        return None
    if re.fullmatch(r"\w+", term) and not re.fullmatch(r"[A-Z][A-Z0-9_]*|k[A-Z]\w*|[\d.]+", term):
        return None
    return False


LINE_NEEDS = ("It needs ClosedLoopSlot and SparkClosedLoopController.ArbFFUnits imported, and .control(ControlType.kPosition) "
              "where the mechanism is registered.")


def speed_line(call, kV, kS=0.0):
    """Decision 529: the setSetpoint line of its code with the volts for its profile's speed added, or "" when its
    code isn't one this can write for (:func:`code_use`'s ``call``)."""
    if not call or not kV or kV != kV:
        return ""
    v = f"{call['state']}.velocity"
    volts = " + ".join(([call["volts"]] if call.get("volts") else []) + [f"{kV:.4g} * {v}"]
                       + ([f"{kS:.3g} * Math.signum({v})"] if kS and kS >= 0.02 else []))
    return (f"{call['on']}.setSetpoint({call['state']}.position, ControlType.kPosition,\n"
            f"    {call.get('slot') or 'ClosedLoopSlot.kSlot0'}, {volts}, ArbFFUnits.kVoltage);")


def code_use(project, name):
    """How a mechanism's code runs its SPARK, read from the file that registers it: ``{"mode", "own_ff",
    "speed", "call"}``.

    ``mode`` (decision 520): the one closed-loop mode it uses, or None (none, or more than one). REVLib 2026
    remembers a SPARK's control type only from ``setSetpoint(value, type)``; code that also gives a slot or a
    feedforward leaves it at "DutyCycle" for ever, so the robot can't say, and its code can.
    ``own_ff`` (decision 523): it gives setSetpoint volts of its own (an ArmFeedforward, a saved holding table),
    which the SPARK adds to its own kS, kV, kA, kG and kCos.
    ``speed`` (decision 529): those volts follow its profile's speed. In plain Position mode, where REV applies no
    kV, volts for speed alone leave gravity to the SPARK, so they don't count as ``own_ff``. ``call``: for code that
    follows a profile in that mode, what :func:`speed_line` needs to write the line.

    The calls on the SPARK it hands to sparkGains count, or every one in the file when none is found on that."""
    from .codelines import no_comments
    for src in (getattr(project, "java", None) or {}).values():
        if not name or f'"{name}"' not in src:
            continue
        src = no_comments(src)
        told = re.search(r"\bsystem\(\s*\"" + re.escape(name) + r"\"[^;]*", src)
        if not told:
            continue
        spark = re.search(r"\.sparkGains\(\s*(?:this\.)?(\w+)\s*\)", told.group(0))
        spark = spark.group(1) if spark else None
        loops = set(re.findall(r"(\w+)\s*=\s*(?:this\.)?" + re.escape(spark) + r"\s*\.\s*getClosedLoopController\(\)", src)) if spark else set()
        every, mine = [], []
        for m in re.finditer(r"(?:\b(\w+)\s*\.\s*getClosedLoopController\(\)|\b(\w+))\s*\.\s*(?:setSetpoint|setReference)\s*\(", src):
            args = _arguments(src, m.end())
            args.append(None)   # so a call's receiver can ride along at the end
            args[-1] = re.sub(r"\s+", "", m.group(0)).rsplit(".", 1)[0]
            every.append(args)
            if (m.group(1) and m.group(1) == spark) or m.group(2) in loops:
                mine.append(args)
        calls = [(a[:-1], a[-1]) for a in (mine or every)]
        receivers, calls = [r for _, r in calls], [a for a, _ in calls]
        used = {control_name(t) for a in calls for t in re.findall(r"\bk(\w+)", a[1] if len(a) > 1 else "")} & set(MODE_GAINS)
        mode = used.pop() if len(used) == 1 else None
        sent = [t for a in calls for t in sent_volts(a, src)]
        moving = [t for t in sent if moves_with(t, src)]
        only = [t for t in moving if re.search("velocity", t, re.I) and not re.search(r"\bcalculate\w*\(", t)]
        call = None
        for on, a in zip(receivers, calls):
            state = re.fullmatch(r"(\w+)\.position", a[0]) if a else None
            if mode == "Position" and state:
                call = {"on": on, "state": state.group(1), "slot": a[2] if len(a) > 2 else "",
                        "volts": a[3] if sent_volts(a) else ""}
                break
        return {"mode": mode, "own_ff": bool(sent) and not (mode == "Position" and len(only) == len(sent)),
                "speed": bool(moving), "call": call}
    return {"mode": None, "own_ff": False, "speed": False, "call": None}


def with_mode(project, registered):
    """``registered`` (one of :meth:`link.systems`) with what only its code says (:func:`code_use`): its control
    mode when the robot says open loop, which it also says when it doesn't know, and ``own_ff``."""
    if not registered:
        return {}
    use = code_use(project, registered.get("name"))
    out = dict(registered, **{k: use[k] for k in ("own_ff", "speed", "call") if use[k]})
    if use["mode"] and registered.get("control") in ("DutyCycle", "Voltage"):
        out = dict(out, control=use["mode"])
    return out


def run_facts(project, registered, motors):
    """What :func:`id_report` needs of the robot, kept with a measuring run (decision 521): read again later, its
    report knew neither the mode, the motor, kCosRatio nor a gain's range, and told people to redeploy."""
    def clean(v):
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items()}
        return None if isinstance(v, float) and not math.isfinite(v) else v
    reg = with_mode(project, registered)
    return clean({"registered": {k: reg.get(k) for k in ("name", "kind", "units", "control", "gains", "own_ff", "speed", "call")},
                  "motor": system_motor(motors, registered)})


# The sensors the robot reads for the measuring run (SparkChannel.feedback): any other, it reads none.
READ_SENSORS = ("PrimaryEncoder", "AbsoluteEncoder", "AlternateOrExternalEncoder", "")



def _num(v):
    """A setting as a number (the robot's settings parse to floats), else None."""
    return float(v) if isinstance(v, (int, float)) and v == v else None


def kcos_check(pos, spos, arpu, offset_rad, ratio, per):
    """Whether REV's kCos would see the arm's real angle. REV takes the arm's rotations from level as
    its SPARK's position times kCosRatio (0 must be level); the run measured the angle from the code's
    position (``pos`` x ``arpu`` radians, level at ``offset_rad``). ``per``: code units per SPARK
    unit. ``{"ok", "worst_deg", "ratio", "level"}``: the worst gap between the two across the run, and
    the kCosRatio and the SPARK position at level that would make them agree."""
    out = {"ok": False, "worst_deg": None, "ratio": None, "level": None}
    pairs = [(p, s) for p, s in zip(pos, spos) if p == p and s == s]
    if not arpu or not per or per != per or len(pairs) < 10:
        return out
    out["ratio"] = arpu * per / (2 * math.pi)
    offs = sorted(s - p / per for p, s in pairs)
    out["level"] = (offset_rad / arpu) / per + offs[len(offs) // 2]
    if not ratio or ratio != ratio:
        return out
    worst = 0.0
    for p, s in pairs:
        gap = (s * ratio * 2 * math.pi - (p * arpu - offset_rad) + math.pi) % (2 * math.pi) - math.pi
        worst = max(worst, abs(gap))
    out["worst_deg"] = math.degrees(worst)
    out["ok"] = out["worst_deg"] <= 5.0
    return out


def kcos_check_sim(pos, spos, arpu, offset_rad, ratio, per):
    """:func:`kcos_check` for a run in the simulator (decision 517). A SPARK takes its position times
    kCosRatio as rotations (REV's documentation); REVLib 2026's simulated one takes it as degrees, so a
    ratio that is right for the robot adds the whole kCos at every angle there. ``ok`` is whether the
    simulated SPARK sees the real angle; ``robot_ok`` that only the simulator has it wrong."""
    robot = kcos_check(pos, spos, arpu, offset_rad, ratio, per)
    here = kcos_check(pos, spos, arpu, offset_rad, ratio / 360 if ratio else ratio, per)
    if here["ok"]:
        return dict(here, robot_ok=robot["ok"])
    return dict(robot, ok=False, robot_ok=robot["ok"])
MOTOR_LABEL = {"NEO Vortex": "NEO Vortex", "NEO 2.0": "NEO 2.0", "NEO V1.1": "NEO V1.1", "NEO 550": "NEO 550"}


def _system_note(doc):
    m = next((re.match(r"system: (.+) \((\w+), (.*)\)$", n) for n in doc.get("notes") or [] if n.startswith("system: ")), None)
    return (m.group(1), m.group(2), m.group(3)) if m else ("the mechanism", "PIVOT", "")


def _finite(xs):
    return [x for x in xs if isinstance(x, (int, float)) and x == x]


def _slope(xs, ys):
    """Least-squares slope of ys against xs over the pairs both have; None without spread."""
    pairs = [(x, y) for x, y in zip(xs, ys) if isinstance(x, (int, float)) and isinstance(y, (int, float))
             and x == x and y == y]
    if len(pairs) < 10:
        return None
    mx = sum(p[0] for p in pairs) / len(pairs)
    my = sum(p[1] for p in pairs) / len(pairs)
    sxx = sum((p[0] - mx) ** 2 for p in pairs)
    return sum((p[0] - mx) * (p[1] - my) for p in pairs) / sxx if sxx > 1e-12 else None


def id_report(doc, entry=None, registered=None, motor=None, aggressiveness=1.0):
    """A system_id run (model-based tuning, decision 75): the mechanism's physics fitted from what it
    did (:func:`modeltune.fit_held`), its speed reading's delay and a filter to try (decision 78), the
    battery it held under load (decision 77), and the SPARK settings worked out from them for the
    mode its code runs the SPARK in (:func:`model_gains`).

    ``entry`` is its slothtune.json settings (physics, to compare with); ``registered`` the robot's
    view of it (its gains and their ranges, its control mode); ``motor`` its leading motor:
    ``{"motor", "limit_a", "count", "controller", "settings"}``. The fit is in the SPARK's own units
    (its closed loop's sensor, conversion factors and all), so the gains need no conversion but REV's.
    """
    from . import modeltune as M

    ch = doc.get("channels") or {}
    meta = doc.get("meta") or {}
    name, kind, units = _system_note(doc)
    registered = registered or {}
    motor = motor or {}
    positional = kind in ("PIVOT", "ELEVATOR")
    sim = doc.get("env") == "SIM"
    base = {"test": "system_id", "env": doc.get("env", ""), "targets": [], "score": None, "cost": None,
            "next": None, "options": [], "system": {"name": name, "kind": kind, "units": units}}
    t = ch.get("t") or []
    if sim and ch.get("loop"):
        t = [l * 0.02 for l in ch["loop"]]   # the simulator's physics: a 20 ms step each loop
    n = len(t)
    # Decision 532: a simulator without this mechanism's physics never moves it, and the robot calls that jammed.
    seen = [_finite(ch.get(k) or []) for k in ("pos", "vel")]
    if sim and any(seen) and all(max(x) - min(x) <= 1e-6 for x in seen if x):
        return dict(base, findings=[], summary=SIM_STILL)
    if n < 40:
        return dict(base, summary="Too short to fit: it stopped before it had moved much.", findings=[])
    pos = (ch.get("pos") or [float("nan")] * n)[:n]
    vel = (ch.get("vel") or [float("nan")] * n)[:n]
    spos, svel = (ch.get("spos") or [])[:n], (ch.get("svel") or [])[:n]
    cmd = (ch.get("cmd") or [])[:n]
    applied = (ch.get("volts0") or [])[:n]
    use_applied = len(_finite(applied)) >= 0.9 * n and len(applied) == n
    volts = applied if use_applied else cmd
    spark_units = len(_finite(spos)) >= 0.9 * n and (max(_finite(spos)) - min(_finite(spos))) > 0
    x = spos if spark_units else pos
    F = []

    # The units: the SPARK's position per the code's, and its speed reading per its position a second.
    delay = M.delay(t, spos, svel) if spark_units and len(_finite(svel)) >= 0.9 * n else None
    ratio_v = M.speed_ratio(t, spos, svel, delay or 0.0) if delay is not None else None
    if positional:
        per = _slope(spos, pos) if spark_units else 1.0      # code units per SPARK unit
    else:
        per = M.speed_ratio(t, spos, vel, delay or 0.0) if spark_units else 1.0   # code speed per SPARK unit/s
    mech = None
    try:
        mech = physics(entry, kind)
    except ValueError:
        mech = None
    k_units = scale(entry, units, mech)
    arpu = ANGLE_TO_RAD.get((units or "").strip().lower()) or (1.0 / k_units if k_units else None)
    angle = None
    if kind == "PIVOT":
        if arpu and len(_finite(pos)) >= 0.9 * n:
            angle = [p * arpu if p == p else float("nan") for p in pos]
        else:
            F.append(advisor.finding("warn", f"Say how many {units or 'units'} are one radian of {name}",
                                     "An arm's gravity follows the cosine of its angle: without the angle the fit "
                                     "can't separate gravity from friction. Set unitsPerRadian in its settings.", code="sys.units"))
    fit = M.fit_held(t, x, volts, kind, angle=angle)
    if not fit.get("ok"):
        return dict(base, summary=f"The fit didn't take: {fit.get('why')}.", findings=F, fit=fit)
    ok = lambda v: v is not None and v == v   # noqa: E731
    sp_units = "its SPARK's units" if spark_units else (units or "its units")

    # The model, shown in the code's units (what a person reads); the gains use the SPARK's.
    shown = {"kS": fit["kS"], "kG": fit["kG"]}
    if ok(per) and per:
        shown["kV"] = fit["kV"] / per
        shown["kA"] = fit["kA"] / per
    model = {k: fit[k] for k in ("kS", "kV", "kA", "kG", "offset_rad", "r2", "speed_r2", "accel_r2", "samples", "dt", "shift")}
    model["units"] = sp_units

    # The battery it held under its hardest pull (decision 77).
    batt = _finite(ch.get("batt") or [])
    low = min(batt) if batt else None
    vcomp = M.compensation_volts(low) if low and not sim else 12.0 if sim else M.compensation_volts(None)

    # The filter (decision 78): only a speed loop reads it.
    filt = M.filter_suggestion(delay, motor.get("controller") or "SPARK MAX",
                               int(registered.get("gains", {}).get("velMs", {}).get("value") or 0) or None,
                               int(registered.get("gains", {}).get("velDepth", {}).get("value") or 0) or None,
                               speed_loop=not positional)

    # The move the gains are judged on: its planned test, else half its window (or 60% of its top speed).
    plan_ = plan(entry, dict(registered, kind=kind, units=units, min=meta.get("min"), max=meta.get("max"))) if entry else {}
    if positional:
        move_code = abs(plan_["b"] - plan_["a"]) if plan_.get("ok") else 0.5 * abs((meta.get("hi") or 1) - (meta.get("lo") or 0))
    else:
        move_code = plan_.get("b") if plan_.get("ok") and plan_.get("b") else 0.6 * (meta.get("vmax") or 0)
    move = move_code / per if ok(per) and per else move_code
    control = registered.get("control") or ""
    mode = control if control in MODE_GAINS else ("Position" if positional else "Velocity")
    sensor = ((motor.get("settings") or {}).get("sensor") or "PrimaryEncoder")
    refuse = refuse_title = None
    if not spark_units:
        refuse_title, refuse = "its SPARK's own position wasn't read", (
            "The measuring run couldn't read the position its SPARK's loop uses, so the gains would be in the code's "
            "units, not the SPARK's. Redeploy the robot code and measure again.")
    elif sensor not in READ_SENSORS:
        refuse_title, refuse = f"its loop reads a {sensor}", (
            f"Its SPARK's loop reads its {sensor}, which the measuring run can't read: gains worked out from another "
            "sensor would be in the wrong units.")
    elif mode != "Position" and not ok(ratio_v):
        refuse_title, refuse = "its speed units are unknown", (
            "Its SPARK's speed reading couldn't be matched to its position, so kV, kA and a speed loop's gains can't "
            "be put in its units (a wrong guess is often 60 times off). Measure again with the robot code redeployed.")
    # One count of the SPARK's sensor: the smallest change its position made between readings (a NEO's
    # hall sensor counts 42 a turn, a Vortex's 7168): what each kick of kD acts on.
    count = None
    if spark_units and positional:
        fs = _finite(spos)
        span = (max(fs) - min(fs)) if fs else 0.0
        steps = [abs(b - a) for a, b in zip(spos, spos[1:]) if a == a and b == b and abs(b - a) > 1e-6 * span]
        count = min(steps) if steps else None
    kcos = None
    if kind == "PIVOT" and angle is not None and spark_units:
        kcos = (kcos_check_sim if sim else kcos_check)(
            pos, spos, arpu, fit["offset_rad"], _num((motor.get("settings") or {}).get("kCosRatio")),
            per if ok(per) else None)
    basis = {"name": name, "kind": kind, "model": {k: fit[k] for k in ("kS", "kV", "kA", "kG", "offset_rad")},
             "volts": vcomp, "delay_s": delay or 0.0, "move": move, "current_limit_a": motor.get("limit_a"),
             "motor": MOTOR_LABEL.get(motor.get("motor") or "", "NEO"), "motors": motor.get("count") or 1,
             "ratio_v": ratio_v if ok(ratio_v) and ratio_v else 1.0, "angle_rad_per_unit": (arpu * per) if (arpu and ok(per)) else None,
             "control": control, "spark_units": spark_units, "per": per if ok(per) and per else 1.0,
             "refuse": refuse, "refuse_title": refuse_title, "kcos": kcos, "count": count,
             "own_ff": bool(registered.get("own_ff")), "speed": bool(registered.get("speed")), "call": registered.get("call"),
             # A real SPARK's loop runs every millisecond; REVLib's simulated one once a robot loop.
             "period": 0.02 if sim else M.SPARK_DT,
             # REVLib's simulated SPARK applies kD far harder than a real one (it wrecked the Examples
             # elevator at kD 0.5): the simulator's gains use kP alone.
             "use_kd": not sim,
             "ranges": {k: (g.get("min"), g.get("max")) for k, g in (registered.get("gains") or {}).items()}}
    computed = model_gains(basis, aggressiveness)

    # What a person should know.
    doubt = A.doubtful(fit)
    level = "warn" if doubt or fit["speed_r2"] < 0.95 else "info"
    F.append(advisor.finding(level, f"From the volts alone, the model gets {fit['speed_r2']:.1%} of {name}'s speed right",
                             f"Fitted from {fit['samples']} moving samples with the "
                             f"{'volts the SPARK applied' if use_applied else 'volts asked'}."
                             + (f" {doubt}" if doubt else "")
                             + (" Below 95%: something it doesn't model (a cable, a spring, slack) is in there."
                                if fit["speed_r2"] < 0.95 else ""), code="sys.model_fit"))
    if fit["kS"] < 0:
        F.append(advisor.finding("info", "Friction came out just below zero",
                                 f"kS {fit['kS']:.3f} V: there is next to no friction to fit (a simulator's mechanism "
                                 "has none); kS is left at zero.", code="sys.friction_negative"))
    if kind == "PIVOT" and angle is not None:
        off = math.degrees(fit["offset_rad"])
        if fit["kG"] < LEVEL_KG:
            F.append(advisor.finding("info", f"{name} holds next to no gravity: {fit['kG']:.3f} V",
                                     ("The simulator gives it none. " if sim else "A spring that balances it does that, or a "
                                      "very light arm. If it is neither, check that its angle is right (unitsPerRadian). ")
                                     + "Where it is level can't be read from this run.", code="sys.no_gravity"))
        elif abs(off) > 3 and registered.get("own_ff"):
            F.append(advisor.finding("info", f"Gravity pulls hardest on {name} at {off:.1f} degrees, not 0",
                                     "Its code adds its own gravity volts, so nothing has to be zeroed for the SPARK. If that code "
                                     f"works them out from the cosine of the angle, give it this reading less {off:.1f} degrees. On a "
                                     "two-jointed arm this angle moves with the other joint: use the table of volts its Shape "
                                     "and limits view saves.", code="sys.level_offset"))
        elif abs(off) > 3:
            F.append(advisor.finding("warn", f"{name} is level at {off:.1f} degrees, not 0",
                                     "REV's kCos assumes the position reads 0 when the arm is level. Either zero the "
                                     f"encoder so level reads 0, or the gravity it holds is off by cos({off:.0f} degrees). On a "
                                     "two-jointed arm this angle moves with the other joint: don't zero for it, use the table of "
                                     "volts its Shape and limits view saves.", code="sys.level_offset"))
    # Decision 411: the hold across its travel, read straight off the slow sweeps (holdmap.py), beside
    # the one number the fit gives it. Where they part, a table follows it better than any one gain.
    hold_map = None
    if positional:
        from . import holdmap
        hm = holdmap.measure(doc)
        law = None
        if kind == "ELEVATOR":
            law = lambda p: fit["kG"]                                                # noqa: E731
        elif angle is not None and arpu:
            law = lambda p: fit["kG"] * math.cos(p * arpu - fit["offset_rad"])        # noqa: E731
        if hm.get("ok") and law:
            at, miss = max(((p, abs(v - law(p))) for p, v in hm["points"]), key=lambda q: q[1])
            hold_map = {"miss": miss, "at": at, "spots": holdmap.drag_spots(hm), "noise_v": hm.get("noise_v")}
            if miss > max(holdmap.CLOSE_V, 3.0 * (hm.get("noise_v") or 0.0)):
                F.append(advisor.finding("warn", f"One {'kG' if kind == 'ELEVATOR' else 'kG with its cosine'} misses what holds {name} by up to {miss:.2f} V",
                                         f"Read off its slow sweeps, the volts that hold it still are {miss:.2f} V from that one number at "
                                         f"{at:.4g} {units or 'of its units'}. A lift's sections handing the load over, a spring or a linkage "
                                         "does that. Its Shape and limits view draws the measured hold beside its shape and can save it as a "
                                         "table the robot looks up.", code="sys.kg_misses"))
            for spot in hold_map["spots"]:
                F.append(advisor.finding("warn", f"{name} drags between {spot['from']:.4g} and {spot['to']:.4g} {units or 'of its units'}",
                                         f"Moving cost {spot['extra']:.2f} V more there than elsewhere at the same speed: something rubs or "
                                         "binds (a bearing block, a cable, a bent tube). Friction that isn't even makes every gain a compromise.", code="sys.drag_spot"))
    if mech and positional is not None:
        ff = mechanics.feedforward(mech)
        k_rad = k_units  # code units per radian (per meter for an elevator)
        if ff and ff.get("kV") and k_rad and ok(shown.get("kV")):
            want = ff["kV"] / k_rad
            if want and abs(shown["kV"] / want - 1) > 0.3:
                F.append(advisor.finding("warn", f"kV is {shown['kV'] / want:.1f} times what its physics say",
                                         "Its gear ratio, drum or wheel in the settings, or its units, may be off; or it "
                                         "drags more than the physics know (a bearing, a belt too tight).", code="sys.kv_physics"))
    if low is not None:
        F.append(advisor.finding("info", f"The battery held {low:.2f} V at the hardest pull",
                                 f"Voltage compensation at {vcomp:.1f} V keeps the gains the same as it drains: "
                                 "the motor gets the volts asked whatever the battery holds above that.", code="sys.battery_low"))
    if not positional and sensor not in ("PrimaryEncoder", ""):
        filt = dict(filt, suggest=None)
        filt["why"] = ((filt.get("why") or "") + f" Its loop reads its {sensor}: that encoder's own filter is set in "
                       "its code (velMs and velDepth are the built-in encoder's).").strip()
    if filt.get("why"):
        F.append(advisor.finding("warn" if filt.get("suggest") else "info",
                                 f"Its speed reading is {filt['delay_ms']:.0f} ms late" if filt.get("delay_ms") is not None
                                 else "Its speed reading's delay is unknown", filt["why"], code="sys.speed_late"))
    if computed.get("note"):
        F.append(advisor.finding("info", computed["note_title"], computed["note"], code="sys.note",
                                 **({"line": computed["line"]} if computed.get("line") else {})))
    if computed.get("kd_capped"):
        F.append(advisor.finding("info", f"kD held so one encoder count kicks at most {M.COUNT_KICK:.0%}",
                                 f"Its SPARK's sensor moves in steps of {count:.4g} of its units. The SPARK's D term acts on "
                                 "each step at once, so the model's full kD would pulse the motor hard at every count "
                                 "(a buzz). kP is softened to suit the kD it keeps.", code="sys.kd_count"))
    if sim and positional:
        F.append(advisor.finding("info", "No kD in the simulator",
                                 "REVLib's simulated SPARK runs its loop once a robot loop and applies kD far harder than "
                                 "a real SPARK (any kD wrecked the Examples elevator), so the simulator's gains use kP "
                                 "alone. On the robot the same model gives kP and kD.", code="sys.kd_sim"))
    pred = computed["predicted"]
    settle = pred.get("settle_s")
    summary = (f"{name}: kS {fit['kS']:.3f} V, kV {shown.get('kV', fit['kV']):.4g}, kA {shown.get('kA', fit['kA']):.4g}"
               + (f", kG {fit['kG']:.3f} V" if kind in ("ELEVATOR", "PIVOT") else "")
               + f" (fit {fit['speed_r2']:.1%}). With the gains worked out from it, the model expects "
               + f"{pred['overshoot_pct']:.0f}% overshoot"
               + (", on target as the move ends." if settle is not None and settle < 0.01 else
                  f", settled {settle:.2f} s after the move." if settle is not None else ", never settling: check it."))
    if computed.get("clamped"):
        F.append(advisor.finding("warn", f"{', '.join(computed['clamped'])} held at the robot's allowed range",
                                 "The model wants more than the code allows for "
                                 + ("it" if len(computed["clamped"]) == 1 else "them")
                                 + ": the check run shows what that costs.", code="sys.clamped"))
    if sim:
        summary = "Simulator, practice only. " + summary
    nxt = None
    if computed["apply"]:
        nxt = {"level": "warn", "title": f"Apply the gains worked out from {name}'s model",
               "why": "Every gain at once, from one measured model: a check run of the step test follows.",
               "action": {"type": "gains", "values": computed["apply"], "model": True}}
    options = [nxt] if nxt else []
    if filt.get("suggest") and "velMs" in (registered.get("gains") or {}):
        options.append({"level": "info", "title": f"Try the speed filter at {filt['suggest']['ms']} ms, depth {filt['suggest']['depth']}",
                        "why": filt["why"],
                        "action": {"type": "gains", "values": {f"{name}/velMs": filt["suggest"]["ms"],
                                                               f"{name}/velDepth": filt["suggest"]["depth"]}}})
    current = {k: g.get("value") for k, g in (registered.get("gains") or {}).items()}
    # Decision 296: the model in the code's own units, for Save the model (slothtune.json's
    # systems.<name>.model), which the robot hands to the code at startup (TunableSystem.model).
    save = {k: round(float(v), 6) for k, v in (dict(shown, offsetRad=fit["offset_rad"], delayS=delay or 0.0,
                                                    r2=fit["speed_r2"], volts=vcomp)).items() if ok(v)}
    if kind not in ("ELEVATOR", "PIVOT"):
        save.pop("kG", None)
    if kind != "PIVOT":
        save.pop("offsetRad", None)
    save.update(units=units or "", measured=time.strftime("%Y-%m-%d"))
    return dict(base, summary=summary, findings=F, next=nxt, options=options, fit=fit, model=model, shown=shown, current=current,
                model_save=None if sim else save,
                delay_s=delay, filter=filt, ratio_v=ratio_v, per=per, battery_low=low, volts_comp=vcomp,
                computed=computed, basis=basis, applied_volts=use_applied, hold_map=hold_map)


def model_gains(basis, aggressiveness=1.0, integral=True, pd=None):
    """The SPARK settings for a fitted model (:func:`id_report`'s ``basis``): LQR position gains or
    SIMC speed gains (:func:`modeltune.compute`), REV's units, voltage compensation, and only the ones
    the mode the code runs its SPARK in uses, inside the ranges the robot allows. ``apply`` is
    ``{"Name/k": value}``; ``all`` every computed value; ``predicted`` the model's own step test.
    ``integral`` False: a speed loop on kP alone, kI and iZone 0 (decision 302); ``integral`` in the
    result says which it is (None for a position loop)."""
    from . import modeltune as M

    kind, name = basis["kind"], basis["name"]
    positional = kind in ("PIVOT", "ELEVATOR")
    model = dict(basis["model"])
    model["kS"] = max(0.0, model["kS"])
    control = basis.get("control") or ""
    mode = control if control in MODE_GAINS else ("Position" if positional else "Velocity")
    # The check runs' own profile (the step test's speed, acceleration and move), in the SPARK's units.
    test, per = basis.get("test") or {}, basis.get("per") or 1.0
    profile = {"cruise": abs(test["vmax"]) / per, "accel": abs(test["amax"]) / per} \
        if test.get("vmax") and test.get("amax") and per else None
    move = basis["move"]
    if positional and test.get("a") is not None and test.get("b") is not None and per:
        move = abs(test["b"] - test["a"]) / per
    period = basis.get("period") or M.SPARK_DT
    count = basis.get("count")
    # One count's change of error through kD: at most COUNT_KICK of the output (REV's kD per millisecond).
    kd_max = M.COUNT_KICK * basis["volts"] * period / count if positional and count and count > 0 else None
    c = M.compute(model, kind, basis["volts"], basis["delay_s"], move, basis.get("current_limit_a"),
                  basis.get("motor") or "NEO", basis.get("motors") or 1, aggressiveness,
                  basis.get("angle_rad_per_unit"), control=mode, period=period,
                  use_kd=basis.get("use_kd", True), profile=profile, kd_max=kd_max, integral=integral, pd=pd)
    spark = M.spark_gains(c["gains"], c["maxmotion"], basis["volts"], 1.0, basis.get("ratio_v") or 1.0, positional,
                          period=basis.get("period") or M.SPARK_DT)
    if basis.get("refuse"):
        # Units it can't vouch for: a gain in the wrong ones is tens of times off. Nothing applied.
        return {"apply": {}, "all": spark, "model_gains": c["gains"], "maxmotion": c["maxmotion"],
                "predicted": c["predicted"], "aggressiveness": aggressiveness, "clamped": [], "integral": c["integral"],
                "note_title": f"Nothing applied to {name}: {basis['refuse_title']}", "note": basis["refuse"]}
    spark["vComp"] = basis["volts"]
    note_title = note = line = ""
    if control not in MODE_GAINS:
        guess = "Position" if positional else "Velocity"
        if control in ("DutyCycle", "Voltage"):
            note_title = f"{name}'s code hasn't been seen to close its SPARK's loop"
            note = ("REVLib 2026 only says how a SPARK is run when setSetpoint is given two values. If its code also gives a "
                    "slot or a feedforward, add .control(ControlType.kPosition) (or the type it uses) where it registers "
                    f"{name}, and redeploy. If its code runs a closed loop when it's used (a shooter at speed), run that once and measure "
                    "again: nothing is applied until then. If it is always open loop, the SPARK's gains do nothing; "
                    f"its own feedforward would want, in volts: kS {c['gains']['kS']:.3f}, kV {c['gains']['kV']:.4g}, "
                    f"kA {c['gains']['kA']:.4g}.")
            keep = ()
        else:
            note_title = f"Not seen how {name}'s code runs its SPARK yet"
            note = (f"Gains for {guess} mode: run its code once (a move) and measure again to be sure. "
                    "REV applies kV and kA only in MAXMotion and velocity modes.")
            keep = MODE_GAINS[guess]
    else:
        keep = MODE_GAINS[control]
        if control == "Position":
            note_title = f"{name}'s code profiles on the roboRIO in plain Position mode"
            note = ("REV doesn't apply kV or kA there, so kP carries it along the profile, and its kS is set to 0: with no "
                    "profile speed to sign it, a kS pushed by the error dithers at the target. MAXMotion would add the "
                    f"speed feedforward and an onboard profile (setpoint every 10 ms, PID at 1 kHz): cruise "
                    f"{spark.get('mmCruise', 0):.4g}, acceleration "
                    f"{spark.get('mmAccel', 0):.4g} in its SPARK's units.")
            g = c["gains"]
            line = "" if basis.get("speed") else speed_line(basis.get("call"), g["kV"], g["kS"])
            if line:
                note_title = f"{name}'s setpoint carries no speed: this line in its code would"
                note = ("In plain Position mode REV applies no kV, so it has to fall behind its profile before kP moves it. "
                        f"These volts go out with the setpoint, from what this run measured. {LINE_NEEDS} " + note)
            elif basis.get("speed"):
                note_title = f"{name}'s code sends the volts for its speed itself"
                note = f"This run measured kV {g['kV']:.4g} (volts for each unit a second) and kS {g['kS']:.3g} V: check its code's numbers."
    keep = set(keep)
    zero = set(MODE_ZERO.get(mode, ())) if keep else set()
    if keep:
        keep.add("vComp")   # never for open loop: it would change what the code's duty cycle means
    own_ff = bool(basis.get("own_ff")) and bool(keep)
    if own_ff:
        # Decision 523: its code sends these volts itself, and the SPARK would add its own on top: an arm held up
        # twice. Whatever the SPARK has of them now stays too: it is what the code was written against.
        keep -= {"kS", "kV", "kA", "kG", "kCos"}
        zero -= {"kS", "kG", "kCos"}
        g = c["gains"]
        lift = "" if not positional else f", kG {model['kG']:.3g}" + (" at level" if kind == "PIVOT" else "")
        note_title = note_title or f"{name}'s code adds its own feedforward"
        note = (f"Its code gives the SPARK volts of its own, so only the feedback gains are set: kS, kV, kA and gravity set here "
                f"as well would act twice. For its code, in volts: kS {g['kS']:.3g}, kV {g['kV']:.4g}, kA {g['kA']:.4g}{lift}"
                f" (kV and kA in its SPARK's units). " + (note or "")).strip()
    if kind == "PIVOT" and not own_ff:
        keep.discard("kG")
        cos = basis.get("kcos") or {}
        if "kCos" in keep and not cos.get("ok") and abs(model["kG"]) >= LEVEL_KG:   # decision 639: no gravity, no angle to be wrong
            # REV would put gravity's volts at the wrong angle: kCos (and the code's kG) left as they are.
            keep.discard("kCos")
            ratio = f"{cos['ratio']:.5g}" if cos.get("ratio") else "the arm's rotations per sensor unit"
            level = f" (it reads {cos['level']:.4g} there now)" if cos.get("level") is not None else ""
            off = f"{cos['worst_deg']:.0f} degrees off the angle the run measured" if cos.get("worst_deg") is not None \
                else "unknown: the robot didn't say its kCosRatio (redeploy its code)"
            note_title = f"kCos not applied to {name}: REV would see the wrong angle"
            note = ("Only in the simulator: REVLib's simulated SPARK takes the arm's angle in degrees, a real one in "
                    "rotations, so here it would add the whole kCos at every angle. Its kCosRatio is right for the "
                    "robot: measure it there. " + (note or "")) if cos.get("robot_ok") else (
                    f"REV takes the arm's angle as its SPARK's position times kCosRatio, from 0 at level: that is {off}. "
                    f"Set kCosRatio to {ratio} and zero its position with the arm level{level}, then measure again. "
                    + (note or ""))
        elif "kCos" in keep:
            zero.add("kG")   # gravity once: a constant kG left on top of kCos would hold it up twice
    elif kind == "ELEVATOR" and not own_ff:
        keep.discard("kCos")
        if "kG" in keep:
            zero.add("kCos")
    ranges = basis.get("ranges") or {}
    apply, clamped = {}, []
    for k, v in spark.items():
        if k not in keep or k not in ranges:
            continue
        lo, hi = ranges[k]
        w = v
        if lo is not None and lo == lo and w < lo:
            w = lo
        if hi is not None and hi == hi and w > hi:
            w = hi
        if w != v:
            clamped.append(k)
        apply[f"{name}/{k}"] = round(w, 10)
    for k in zero:
        if k in ranges and f"{name}/{k}" not in apply:
            apply[f"{name}/{k}"] = 0.0
    return {"apply": apply, "all": spark, "model_gains": c["gains"], "maxmotion": c["maxmotion"],
            "predicted": c["predicted"], "aggressiveness": aggressiveness, "clamped": clamped,
            "note": note, "note_title": note_title, "line": line, "kd_capped": bool(c["gains"].get("kd_capped")),
            "count": count, "integral": c["integral"]}


def system_motor(motors, registered):
    """A mechanism's leading motor for :func:`id_report`, from the motor guard's list
    (:meth:`link.motors`): its kind, current limit, controller and settings, and how many of the
    mechanism's motors drive."""
    names = set((registered or {}).get("motors") or [])
    mine = [m for m in motors or [] if m.get("name") in names]
    leads = [m for m in mine if not (m.get("settings") or {}).get("follows")]
    lead = (leads or mine or [{}])[0]
    return {"motor": lead.get("kind") or "", "limit_a": lead.get("base_limit") or lead.get("limit"),
            "count": max(1, len(mine)), "controller": lead.get("controller") or lead.get("code_controller") or "",
            "settings": lead.get("settings") or {}}
