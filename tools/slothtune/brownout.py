"""The current budget (decision 338) and the full-acceleration sag test (decision 342).

A brownout is the battery's voltage sagging below the robot controller's threshold, ``V = V_rest - I x R``
with I the whole robot's current and R the battery plus everything between it and the PDH (leads, the
Anderson SB50, the main breaker, the lugs). The controller then cuts the motors: a roboRIO 1 at a
fixed 6.3 V, a roboRIO 2 at about 6.75-7 V (settable; WPILib's code says 6.75 V, NI's manual 7 V),
SystemCore at 6.75 V (settable 5-8 V). Outputs come back above 7.5 V. Swerve makes it easy: four
drive motors accelerating together can pull 280 A or more for under half a second, and about 250 A is
a rough ceiling before a brownout (Chief Delphi).

**The budget** predicts the lowest bus voltage in the worst realistic moments, from the robot's own
numbers, with no robot connected:

* the battery path's resistance: the one measured for the picked battery (battery.py's history), else a
  typical one from the team's batteries, else :data:`DEFAULT_R_OHM` (a good ES17-12, about 12 mOhm,
  plus typical leads, SB50, main breaker and lugs, about 6 mOhm);
* every motor and its current limit: drive x4 and steering x4 from YAGSL's files, every mechanism's
  controller from the code (``smartCurrentLimit``), the SPARK's 80 A default where the code sets none,
  and the motor guard's policy where it lowers a higher one (MotorKind.java);
* scenarios: all four drive motors accelerating from a stop; that plus the intake and other mechanisms;
  that plus a shooter spinning up; and a pushing match (drive stalled at its limit).

**The model, and where it is simple.** A SPARK's current limit caps the motor's (phase) current. The
battery sees roughly ``motor current x duty`` (battery_current lesson): power in is power out, less a
little heat. Accelerating from rest at the limit, the duty starts small (the windings need only
``limit x R_motor`` volts with no back-EMF), then rises as the motor speeds up while the current stays
at the limit. The worst moment is when the duty reaches 100% still at the limit: battery current about
equals the limit. Past that the motor current falls. So an accelerating motor is counted at
``min(limit, V / R_motor)`` (the second term: at a sagged voltage a motor may not even reach its limit at
full output), every motor at its worst moment together, which is pessimistic: in a real start the four
drive motors peak together, the mechanisms seldom exactly then. A stalled motor (pushing) has no
back-EMF: its duty stays at ``limit x R_motor / V`` and its battery current at ``limit x duty``.
Steering motors are counted at :data:`STEER_SHARE` of their limit (the modules turn as the robot starts,
briefly, at part output); the roboRIO or SystemCore, radio, PDH and sensors at :data:`BASE_A`. R_motor is
12 V over REV's published stall current. Battery resistance rises as a battery empties, and the resting
voltage falls through a match: :data:`V_REST` is a charged battery a minute or two into a match, not a
fresh one on the cart. The voltage is solved self-consistently (more sag, less current at full output).

It is an estimate to compare settings by; the sag test (:func:`sag_report`) measures the real thing and
says how far the estimate was off.

Never applying anything: each suggestion is an edit for Sloth Tune's save preview, or words for a line
of code (a mechanism's ``smartCurrentLimit``).
"""

from __future__ import annotations

import math
import statistics

from . import analysis as A
from . import battery, revspecs
from . import units as U

DEFAULT_FLOOR_V = 7.5          # stay above this: where the controller's outputs come back, a margin over the cut
V_REST = 12.5                  # a charged battery a minute or two into a match (fresh: 12.8 V or more)
DEFAULT_R_OHM = 0.018          # a good ES17-12 (about 12 mOhm) + leads, SB50, main breaker, lugs (about 6 mOhm)
BASE_A = 5.0                   # controller, radio, PDH, sensors, LEDs
STEER_SHARE = 0.5              # a steering motor's share of its limit while the robot starts
SPARK_DEFAULT_A = 80           # a SPARK MAX's and a SPARK Flex's own default smart current limit
DRIVE_MIN_A = 30               # below this a swerve feels sluggish: suggest more than drive limits
MECH_MIN_A = 10
STEP_A = 5
CONTROLLERS = {
    "roboRIO 1": {"cut_v": 6.3, "words": "a roboRIO 1 cuts the motors at a fixed 6.3 V"},
    "roboRIO 2": {"cut_v": 6.75, "words": "a roboRIO 2 cuts the motors at about 6.75-7 V (settable)"},
    "SystemCore": {"cut_v": 6.75, "words": "SystemCore cuts the motors at 6.75 V (settable 5-8 V)"},
}
RECOVER_V = 7.5
# The motor guard's policy (MotorKind.java): the most it lets each kind run at.
POLICY_A = {"neo": 60, "neo2": 80, "vortex": 80, "neo550": 20, "neo?": 60}
SOURCES = {
    "wpilib": "https://docs.wpilib.org/en/stable/docs/software/roborio-info/roborio-brownouts.html",
    "1736": "https://www.chiefdelphi.com/uploads/default/original/3X/4/4/4471663f1238c99aa13be9e3389842693f6da3b2.pdf",
}
FLYWHEEL_WORDS = ("shoot", "flywheel", "launch")


def motor_key(label):
    """A motor's revspecs key from any name for it: ``NEO 2.0`` -> ``neo2``; a NEO of unknown version
    ``neo?`` (the NEO 2.0's higher stall current, the V1.1's stricter policy: the worse of each)."""
    t = str(label or "").lower().replace(" ", "")
    if "550" in t:
        return "neo550"
    if "vortex" in t or "flex" in t:
        return "vortex"
    if "2.0" in t or "neo2" in t or "neo_2" in t:
        return "neo2"
    if "1.1" in t or "v1" in t:
        return "neo"
    return "neo?"


def motor_ohms(key):
    """One motor's resistance as REV's stall figure implies it: 12 V / stall amps."""
    spec = revspecs.MOTORS["neo2" if key == "neo?" else key]
    return 12.0 / spec["stall_a"]


def controller(project):
    """The robot controller and its brownout point: slothtune.json ``currentBudget.controller`` if set,
    else SystemCore for a 2027 robot and a roboRIO 2 otherwise."""
    tune = getattr(project, "tune", None) or {}
    name = str((tune.get("currentBudget") or {}).get("controller") or "")
    if name not in CONTROLLERS:
        name = "SystemCore" if getattr(project, "yagsl_year", 2026) == 2027 else "roboRIO 2"
    return dict(CONTROLLERS[name], name=name)


def floor_v(project):
    """The voltage floor: one setting for the budget and the robot's brownout guard (decision 341),
    slothtune.json ``brownoutGuard.floorV``, in the guard's own range (SlothTuneConfig: 6.8-10 V)."""
    tune = getattr(project, "tune", None) or {}
    v = (tune.get("brownoutGuard") or {}).get("floorV")
    try:
        v = float(v)
    except (TypeError, ValueError):
        return DEFAULT_FLOOR_V
    return v if 6.8 <= v <= 10.0 else DEFAULT_FLOOR_V


def _effective(limit, key, guard):
    """The limit the motor really runs at: the configured one (the SPARK's 80 A default when the code
    sets none), lowered to the policy when the motor guard enforces it."""
    lim = float(limit) if limit else float(SPARK_DEFAULT_A)
    return min(lim, POLICY_A[key]) if guard else lim


def motors(project):
    """Every motor the budget counts: ``{name, role, key, label, limit_a, source, set_in}``. ``role``
    is drive, steer, mech or flywheel; ``set_in`` where its limit lives (a file to edit, or code)."""
    from . import design, motorinv, systems
    tune = getattr(project, "tune", None) or {}
    inv = tune.get("motors") or {}
    guard = inv.get("guard", True) is not False and inv.get("enforcePolicy", True) is not False
    lim = (project.phys.get("currentLimit") or {}) if getattr(project, "phys", None) else {}
    kinds = {}
    try:
        kinds = systems.in_code(project)
    except Exception:  # noqa: BLE001 - a mechanism's kind only sorts it; never stop the budget
        kinds = {}
    flys = {n.lower() for n, k in kinds.items() if str(k).upper() == "FLYWHEEL"}
    for n, e in (tune.get("systems") or {}).items():
        if isinstance(e, dict) and str((e.get("physics") or {}).get("kind") or "").lower() == "flywheel":
            flys.add(n.lower())
    out = []
    for m in design.code_motors(project):
        name = m["name"]
        ikey = motorinv.inventory_key(name)
        label = inv.get(ikey) if isinstance(inv.get(ikey), str) else None
        label = label or m.get("kind") or ""
        key = motor_key(label)
        if str(m.get("source") or "").startswith("swerve/"):
            role = "drive" if name.endswith(" drive") else "steer"
            conf = lim.get("drive" if role == "drive" else "angle")
            set_in = {"file": "modules/physicalproperties.json", "path": ["currentLimit", "drive" if role == "drive" else "angle"]}
        else:
            low = name.lower()
            role = "flywheel" if (low in flys or any(w in low for w in FLYWHEEL_WORDS)) else "mech"
            conf = m.get("limit")
            set_in = {"code": m.get("source") or ""}
        out.append({"name": name, "role": role, "key": key, "label": label or "NEO (which?)",
                    "limit_a": _effective(conf, key, guard), "configured_a": float(conf) if conf else None,
                    "source": m.get("source") or "", "set_in": set_in})
    return out


# ---------------------------------------------------------------------------- the electrical model


def accel_amps(limit, ohms, volts):
    """Battery current of a motor accelerating at its limit, at its worst moment: full output, still at the
    limit, so about the limit itself; less if the sagged voltage can't push the limit through the windings."""
    return min(limit, max(volts, 0.0) / ohms)


def stall_amps(limit, ohms, volts):
    """Battery current of a stalled motor (no back-EMF) at full stick: motor current x the duty that drives it."""
    if volts <= 0:
        return 0.0
    i = min(limit, volts / ohms)
    return i * min(1.0, i * ohms / volts)


def _load(items, volts):
    tot = BASE_A
    for it in items:
        f = stall_amps if it["mode"] == "stall" else accel_amps
        tot += it["share"] * f(it["limit_a"], it["ohms"], volts)
    return tot


def solve(items, r_ohm, v_rest):
    """The bus voltage where ``V = V_rest - R x I(V)``: the highest one (scanning down from V_rest), and
    the current at it."""
    prev = v_rest
    step = 0.01
    v = v_rest
    while v > 0.2:
        g = v_rest - r_ohm * _load(items, v) - v
        if g >= 0:
            lo, hi = v, prev
            for _ in range(30):
                mid = (lo + hi) / 2
                if v_rest - r_ohm * _load(items, mid) - mid >= 0:
                    lo = mid
                else:
                    hi = mid
            return lo, _load(items, lo)
        prev = v
        v -= step
    return 0.0, _load(items, 0.0)


SCENARIOS = (
    ("drive", "All four drive motors accelerating from a stop", ("drive", "steer")),
    ("drive_mech", "Accelerating with the intake and mechanisms running", ("drive", "steer", "mech")),
    ("all", "Accelerating, mechanisms running and the shooter spinning up", ("drive", "steer", "mech", "flywheel")),
    ("push", "A pushing match: drive motors stalled at their limit", ("drive", "steer")),
)


def _items(ms, roles, push=False, override=None):
    override = override or {}
    out = []
    for m in ms:
        if m["role"] not in roles:
            continue
        lim = override.get(m["role"], m["limit_a"]) if m["role"] in ("drive",) else m["limit_a"]
        if m["role"] in ("mech", "flywheel") and "mech_cap" in override:
            lim = min(lim, override["mech_cap"])
        out.append({"name": m["name"], "role": m["role"], "limit_a": lim, "ohms": motor_ohms(m["key"]),
                    "share": STEER_SHARE if m["role"] == "steer" else 1.0,
                    "mode": "stall" if push and m["role"] == "drive" else "accel"})
    return out


def _round_down(x, step=STEP_A):
    return step * math.floor(x / step + 1e-9)


def accel_for_amps(project, amps):
    """The acceleration limit, ft/s^2, under which each drive motor needs at most ``amps``: the force
    four wheels give at that current over the mass, and never more than 90% of what the carpet grips
    (past grip the wheels slip, and slipping wheels draw the whole limit). None if unknown."""
    from . import yagslcfg
    kind = project.drive_kind()
    if not kind:
        return None
    mass, _ = project.mass()
    if not mass > 0:
        return None
    a = 4 * yagslcfg.wheel_force(kind, project.drive_gear(), project.wheel_d_in(), amps) / mass
    try:
        a = min(a, 0.9 * project.grip(1.1) * 9.80665)
    except Exception:  # noqa: BLE001 - no grip figure: the motors' number alone
        pass
    return round(a / 0.3048) if a > 0 else None


def budget(project, r_ohm=None, r_source=None, v_rest=V_REST, floor=None, drive_limit=None):
    """Per scenario the predicted lowest voltage and its margins, and suggestions that keep above the
    floor. ``drive_limit`` overrides the drive motors' limit (a run's own, or a what-if)."""
    ms = motors(project)
    if drive_limit:
        for m in ms:
            if m["role"] == "drive":
                m["limit_a"] = float(drive_limit)
    ctl = controller(project)
    floor = float(floor) if floor else floor_v(project)
    if not r_ohm:
        r_ohm, r_source = DEFAULT_R_OHM, (f"a good battery and wiring ({DEFAULT_R_OHM * 1000:.0f} mΩ, assumed: "
                                          "no battery measured yet)")
    roles = {m["role"] for m in ms}
    rows = []
    for sid, words, sroles in SCENARIOS:
        if sid == "drive_mech" and "mech" not in roles:
            continue
        if sid == "all" and "flywheel" not in roles:
            continue
        if "drive" not in roles:
            continue
        items = _items(ms, sroles, push=sid == "push")
        v, amps = solve(items, r_ohm, v_rest)
        parts = {}
        for it in items:
            f = stall_amps if it["mode"] == "stall" else accel_amps
            key = {"drive": "Drive motors", "steer": "Steering motors", "mech": "Mechanisms", "flywheel": "Shooter"}[it["role"]]
            parts[key] = parts.get(key, 0.0) + it["share"] * f(it["limit_a"], it["ohms"], v)
        parts["Controller, radio, sensors"] = BASE_A
        status = "brownout" if v < ctl["cut_v"] else "low" if v < floor else "ok"
        rows.append({"id": sid, "words": words, "min_v": round(v, 2), "amps": round(amps, 0),
                     "parts": {k: round(a, 0) for k, a in parts.items()},
                     "margin_floor_v": round(v - floor, 2), "margin_cut_v": round(v - ctl["cut_v"], 2), "status": status})
    sug = _suggest(project, ms, rows, r_ohm, v_rest, floor)
    drive = [m for m in ms if m["role"] == "drive"]
    return {"ok": True, "floor_v": floor, "controller": ctl, "recover_v": RECOVER_V, "v_rest": v_rest,
            "r_ohm": r_ohm, "r_source": r_source, "base_a": BASE_A, "steer_share": STEER_SHARE,
            "drive_limit_a": drive[0]["limit_a"] if drive else None,
            "motors": [{k: m[k] for k in ("name", "role", "label", "limit_a", "configured_a", "source")} for m in ms],
            "scenarios": rows, "suggestions": sug, "sources": SOURCES,
            "worst": min(rows, key=lambda r: r["min_v"]) if rows else None}


def _meets(ms, sroles, push, r_ohm, v_rest, floor, override):
    return solve(_items(ms, sroles, push=push, override=override), r_ohm, v_rest)[0] >= floor


def _suggest(project, ms, rows, r_ohm, v_rest, floor):
    """The drive limit that keeps the drive-only scenarios (accelerating, pushing) above the floor; then,
    with the drive there, the cap on the mechanisms' limits that keeps the rest above it."""
    out = []
    drive = [m for m in ms if m["role"] == "drive"]
    if not drive or all(r["status"] == "ok" for r in rows):
        return out
    cur = drive[0]["limit_a"]
    need = [(sid, sroles) for sid, _, sroles in SCENARIOS if sid in ("drive", "push")
            and any(r["id"] == sid and r["status"] != "ok" for r in rows)]
    x = cur
    if need:
        x = _round_down(cur - 1e-6) if cur % STEP_A == 0 else _round_down(cur)
        while x >= DRIVE_MIN_A and not all(_meets(ms, sr, sid == "push", r_ohm, v_rest, floor, {"drive": x}) for sid, sr in need):
            x -= STEP_A
        if x >= DRIVE_MIN_A:
            a = accel_for_amps(project, x)
            out.append({"kind": "drive_limit", "value": int(x), "from": cur, "accel_ftps2": a,
                        "fix": {"kind": "edit", "file": "modules/physicalproperties.json", "path": ["currentLimit", "drive"], "value": int(x)},
                        "words": (f"Lower the drive current limit from {cur:.0f} A to {x:.0f} A"
                                  + (f", or limit the drive's acceleration in the code to about {a:.0f} ft/s² (each drive motor "
                                     f"then needs at most about {x:.0f} A)" if a else "")
                                  + ". Either keeps every start above the floor.")})
        else:
            x = DRIVE_MIN_A
            out.append({"kind": "drive_limit_floor", "value": DRIVE_MIN_A, "from": cur, "fix": None,
                        "words": (f"Even {DRIVE_MIN_A} A on the drive motors doesn't keep a start above the floor: the battery path "
                                  "sags too much. Measure the battery (a fresh, charged one) and check the main breaker, the SB50 and the lugs.")})
    mech = [m for m in ms if m["role"] in ("mech", "flywheel")]
    late = [(sid, sroles) for sid, _, sroles in SCENARIOS if sid in ("drive_mech", "all")
            and any(r["id"] == sid for r in rows)]
    over = [(sid, sr) for sid, sr in late if not _meets(ms, sr, False, r_ohm, v_rest, floor, {"drive": x})]
    if mech and over:
        top = max(m["limit_a"] for m in mech)
        cap = _round_down(top - 1e-6)
        while cap >= MECH_MIN_A and not all(_meets(ms, sr, False, r_ohm, v_rest, floor, {"drive": x, "mech_cap": cap}) for _, sr in over):
            cap -= STEP_A
        if cap >= MECH_MIN_A:
            for m in mech:
                if m["limit_a"] > cap:
                    out.append({"kind": "mech_limit", "name": m["name"], "value": int(cap), "from": m["limit_a"],
                                "fix": {"kind": "manual", "file": m["source"], "instruction": f"{m['name']}: smartCurrentLimit({int(cap)})"},
                                "words": f"{m['name']}: lower its current limit from {m['limit_a']:.0f} A to {cap:.0f} A (smartCurrentLimit in {m['source']})."})
        else:
            out.append({"kind": "mech_timing", "fix": None,
                        "words": ("The mechanisms together take too much while the robot accelerates: don't run them in the same "
                                  "moment as a full-stick start (spin the shooter up before driving, or after).")})
    return out


def findings(project, r_ohm=None, r_source=None):
    """Config check findings (yagslcfg.lint): one for the drive limit, one per mechanism to lower."""
    try:
        b = budget(project, r_ohm, r_source)
    except Exception:  # noqa: BLE001 - a budget that can't be worked out is no finding
        return []
    bad = [r for r in b["scenarios"] if r["status"] != "ok"]
    if not bad:
        return []
    worst = min(bad, key=lambda r: r["min_v"])
    ctl = b["controller"]
    level = "warn" if worst["status"] == "brownout" else "info"
    F = []
    drive = next((s for s in b["suggestions"] if s["kind"] in ("drive_limit", "drive_limit_floor")), None)
    why = (f"{worst['words']}: about {worst['amps']:.0f} A in all, and with {b['r_ohm'] * 1000:.0f} mΩ in the battery path "
           f"({b['r_source']}) a {b['v_rest']:g} V battery sags to about {worst['min_v']:.1f} V. "
           f"{ctl['words'][0].upper() + ctl['words'][1:]}; the floor is {b['floor_v']:g} V. An estimate: every motor at its "
           "worst moment together. The sag test (Wiring: Brownouts) measures the real one.")
    if drive:
        why += " " + drive["words"]
    F.append({"level": level, "id": "brownout_budget",
              "title": f"{worst['words']} could sag to {worst['min_v']:.1f} V"
                       + (" and brown out" if worst["status"] == "brownout" else f", under the {b['floor_v']:g} V floor"),
              "why": why, **({"fix": drive["fix"]} if drive and drive.get("fix") else {})})
    for s in b["suggestions"]:
        if s["kind"] == "mech_limit":
            F.append({"level": "info", "id": "brownout_mechanism", "title": f"{s['name']}: {s['from']:.0f} A adds to every brownout",
                      "why": s["words"] + " With the drive accelerating too, the robot otherwise sags under the floor.",
                      "fix": s["fix"]})
        elif s["kind"] == "mech_timing":
            F.append({"level": "info", "id": "brownout_mechanism", "title": "Mechanisms and a full-stick start together sag under the floor",
                      "why": s["words"]})
    return F


# ---------------------------------------------------------------------------- the battery to plan with


def battery_for_budget(rows, current=None):
    """``(r_ohm, words)`` for the budget: the battery in now if measured, else the middle of the team's
    batteries' latest measurements (retired ones left out), else ``(None, None)`` for the default."""
    by = {b["id"]: b for b in rows or []}
    b = by.get(current) if current else None
    if b and b.get("mohm") and b["id"] != battery.BORROWED:
        return b["mohm"] / 1000, f"battery {b['id']}, measured {b['mohm']:g} mΩ"
    got = [b["mohm"] for b in rows or [] if b.get("listed") and b.get("mohm") and b.get("status") in ("good", "practice")
           and b["id"] != battery.BORROWED]
    if got:
        m = statistics.median(got)
        return m / 1000, f"the middle of the team's {len(got)} measured batteries, {m:.0f} mΩ"
    return None, None


# ---------------------------------------------------------------------------- the sag test (decision 342)

SAG_ARGS = {"level": 2, "sag": 1}
SAG_REVERSE_ARGS = {"level": 2, "sag": 1, "reverse": 1}


def is_sag_run(doc):
    meta = doc.get("meta") or {}
    args = doc.get("args") or {}
    return doc.get("test") == "drive_step" and (meta.get("sag") == 1 or str(args.get("sag")) in ("1", "1.0"))


def sag_report(doc, project=None, floor=None):
    """What a full-acceleration run measured: the lowest voltage, the peak current, the battery path's
    resistance fitted from the run, and the budget's prediction for the same moment, with this run's own
    battery (its fitted R and resting voltage) so only the current model is compared."""
    ch = doc.get("channels") or {}
    meta = doc.get("meta") or {}
    sim = doc.get("env") == "SIM"
    pairs, source = battery.pairs_from_run(doc)
    fit = battery.fit(pairs) if pairs else None
    volts = [v for v in (ch.get("pdh_v") or ch.get("vbus") or []) if A.finite(v) and v > 1]
    amps = [a for a, _ in pairs if A.finite(a)]
    out = {"ok": True, "sim": sim, "source": source, "fit": fit, "battery": doc.get("battery"),
           "min_v": min(volts) if volts else None, "peak_a": max(amps) if amps and max(amps) > 0 else None,
           "rest_v": battery.rest_from_run(doc), "measured_current": bool(ch.get("ibatt")),
           "starts": sum(1 for k, v in meta.items() if k.startswith("speed") and k[5:].isdigit() and v
                         and (int(k[5:]) == 0 or not meta.get(f"speed{int(k[5:]) - 1}"))),
           "reversal": bool(meta.get("reverse")), "drive_limit_a": meta.get("current_limit_a"), "findings": []}
    F = out["findings"]
    if project is not None:
        ctl = controller(project)
        floor = float(floor) if floor else floor_v(project)
        out.update(floor_v=floor, controller=ctl)
        r = fit["r_ohm"] if fit else None
        vr = fit["v_rest"] if fit else (out["rest_v"] if A.finite(out["rest_v"]) else V_REST)
        try:
            b = budget(project, r, "this run's", v_rest=vr, floor=floor, drive_limit=meta.get("current_limit_a"))
            pred = next((s for s in b["scenarios"] if s["id"] == "drive"), None)
        except Exception:  # noqa: BLE001 - the measurement stands without the prediction
            pred = None
        if pred:
            out["predicted"] = {"min_v": pred["min_v"], "amps": pred["amps"], "r_ohm": b["r_ohm"], "v_rest": vr}
    if sim:
        F.append({"level": "info", "title": "In the simulator: practice only",
                  "why": "The simulator's battery doesn't sag like a real one. Run it on the floor with a charged battery."})
    if out["min_v"] is None:
        F.append({"level": "warn", "title": "No voltage recorded", "why": "The run has no PDH or bus voltage: nothing to judge."})
        return out
    ctl = out.get("controller") or CONTROLLERS["roboRIO 2"]
    floor = out.get("floor_v") or DEFAULT_FLOOR_V
    mv = out["min_v"]
    if mv < ctl["cut_v"] + 0.05:
        F.append({"level": "error", "title": f"It sagged to {mv:.1f} V: a brownout",
                  "why": f"{ctl['words'][0].upper() + ctl['words'][1:]}. Use a fresh, fully charged battery, check the main breaker, "
                         "the SB50 and the lugs, and lower the drive current limit (the budget says to what)."})
    elif mv < floor:
        F.append({"level": "warn", "title": f"It sagged to {mv:.1f} V, under the {floor:g} V floor",
                  "why": "Close to a brownout. A match adds mechanisms and a tired battery to this: lower the drive limit "
                         "or the acceleration, and use a fresh battery every match."})
    else:
        F.append({"level": "info", "title": f"Lowest {mv:.1f} V: {mv - floor:.1f} V above the floor",
                  "why": "The drive alone keeps clear. The budget adds the mechanisms on top of this."})
    if fit:
        status, words = battery.grade(fit["r_ohm"])
        F.append({"level": {"good": "info", "practice": "warn", "retire": "error"}[status],
                  "title": f"Battery path {fit['r_ohm'] * 1000:.0f} mΩ, fitted from this run", "why": words, "learn": "battery"})
    p = out.get("predicted")
    if p and out["peak_a"] and out["measured_current"]:
        ratio = out["peak_a"] / max(p["amps"], 1.0)
        out["model_ratio"] = round(ratio, 2)
        if ratio > 1.15:
            F.append({"level": "warn", "title": f"It drew {out['peak_a']:.0f} A, more than the {p['amps']:.0f} A the budget predicts",
                      "why": "The budget is optimistic for this robot: read its margins as smaller than they look. "
                             "Check the drive current limit the robot really runs (the run says "
                             f"{out['drive_limit_a'] or '?'} A)."})
        elif ratio < 0.6:
            F.append({"level": "info", "title": f"It drew {out['peak_a']:.0f} A, well under the {p['amps']:.0f} A the budget predicts",
                      "why": "The budget counts every motor at its worst moment together; a start where the wheels slip, or a "
                             "short floor, peaks lower. A cautious budget is the safe side."})
        else:
            F.append({"level": "info", "title": f"It drew {out['peak_a']:.0f} A; the budget predicts {p['amps']:.0f} A",
                      "why": f"Close: the budget's numbers are a fair guide for this robot. Predicted lowest {p['min_v']:.1f} V "
                             f"with this battery, measured {mv:.1f} V."})
    return out


def sag_profile(v, reverse=False):
    """DriveStepProcedure's sag profile: four starts from a stop (two each way), then with ``reverse``
    a full-speed direction reversal. The furthest it goes is one leg, as flat out's."""
    p = [v, 0, -v, 0, v, 0, -v, 0]
    return p + [v, -v, 0] if reverse else p

