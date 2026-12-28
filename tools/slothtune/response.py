"""A recorded run read as a second-order answer, and gains from the answer you want (decision 412).

:mod:`secondorder` is the math. This module takes it to the runs Sloth Tune keeps:

* :func:`steer` reads a steering step test (``steer_step``): each pod's big steps as a damping ratio,
  a natural frequency and a dead time, the mechanism those imply for the gains it ran with, and how
  much more delay the loop could take before it rings.
* :func:`mechanism` reads a mechanism's step test (``system_step``): its moves follow a motion
  profile, so the answer is read against the moving goal, and how far behind it runs is compared with
  what its measured model says the gains should do.
* :func:`model` reads a measuring run's report (``system_id``): the gains worked out from the model,
  said as a second-order answer.
* :func:`design_steer` and :func:`design_mechanism` go the other way: "a step settles within this
  long, with at most this much overshoot" to kP and kD, from the run's own reading (steering) or the
  measured model (a mechanism).

It is optional and runs when the page asks for it, not with every analysis: fitting eight steps takes
most of a second. Standard library only. Nothing here moves a robot; the design functions only work
out numbers to try, a starting point the next run judges.

What a run can and can't say. A step test shows the answer from outside: a dead time, then a
second-order rise. The dead time holds everything between the setpoint changing and the reading
moving (the 20 ms robot loop, CAN, the ramp rate, the log's own timing), and a run can't say how
much of it sits inside the control loop. So nothing here turns that dead time into a stability
margin: the margin given is the one the answer itself shows (its damping already includes whatever
delay the loop really has), and a design is held near what the run measured.
"""

from __future__ import annotations

import math

from . import analysis as A
from . import secondorder as SO

STEER_KD_S = 0.001      # REV's kD acts on the error's change each millisecond: per unit a second, a thousandth
LARGE_DEG = 20.0        # a steering step this big says how the loop moves (a small one is mostly friction and slack)
MAX_FITS = 8            # steps read in one run: the biggest of each pod first
FIT_POINTS = 90
POOR_FIT = 0.9          # under this the run isn't a simple second-order answer
RING_DEG = SO.PHASE_MARGIN_DEG
SPREAD_ZETA, SPREAD_WN = 0.3, 0.4
KP_STEP = 2.0           # a design from one run changes kP by at most this, either way: one step at a time
TIMING_S = 0.03         # a mechanism's reading reaches the log about this late (the setpoint's 20 ms hold, the status frame)
LAG_TOL_S, LAG_TOL = 0.03, 0.35
SWINGS_ZETA, SWINGS_GAP = 0.6, 0.2
RAMP_NOTE_S = 0.02


def _real(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _sig(v, n=4):
    return float(f"{v:.{n}g}")


def _short(fit):
    keys = ("wn", "hz", "zeta", "delay_s", "gain", "r2", "kind", "overshoot_pct", "rise_s", "settle_s", "steps",
            "zeta_spread", "wn_spread", "lag_s", "zeta_known")
    return {k: fit[k] for k in keys if k in fit}


def _typical(fits):
    t = SO.typical(fits)
    if not t:
        return None
    t.update({k: v for k, v in SO.times(t["zeta"], t["wn"], delay=t["delay_s"]).items() if k in ("rise_s", "settle_s")})
    return _short(t)


def _words(t):
    """One sentence for a reading: what kind of answer it is."""
    swing = (f"it goes past by about {t['overshoot_pct']:.0f}% and comes back" if t["zeta"] < 0.95 and t["overshoot_pct"] >= 1.0
             else "it all but stops at its target, hardly going past" if t["zeta"] < 0.95
             else "the quickest answer that never goes past" if t["zeta"] <= 1.05 else "it creeps in without going past")
    return (f"It answers like a weight on a spring with a damper: damping ratio {t['zeta']:.2f} ({t['kind']}: {swing}), "
            f"natural frequency {t['hz']:.1f} Hz. That description fits what was recorded {100 * t['r2']:.1f}%.")


def _interp(xs, ys, x):
    """``ys`` at ``x``, straight-line between samples, held at the ends."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= x:
            lo = mid
        else:
            hi = mid
    return ys[lo] if xs[hi] <= xs[lo] else ys[lo] + (ys[hi] - ys[lo]) * (x - xs[lo]) / (xs[hi] - xs[lo])


def _margin(kV, kA, kP, kD, lines, inside_s=0.0):
    """The loop's phase margin and how much more delay it could take, with its sentence added to
    ``lines``. ``inside_s``: dead time known to sit inside the loop (0 when the plant came from the
    run's own answer, which already includes it)."""
    m = SO.margins(kV, kA, kP, kD, inside_s)
    if not m:
        return None
    wc = 2.0 * math.pi * m["crossover_hz"]
    m["ring_margin_s"] = max(0.0, math.radians(m["phase_margin_deg"] - RING_DEG) / wc)
    if m["phase_margin_deg"] < RING_DEG:
        lines.append({"level": "warn",
                      "text": f"Its phase margin is about {m['phase_margin_deg']:.0f} degrees (under {RING_DEG:.0f} a loop rings, "
                              "and small changes in the mechanism upset it). "
                              + (f"About {1000 * m['delay_margin_s']:.0f} ms more delay inside the loop and it swings on its own."
                                 if m["delay_margin_s"] > 0 else "It is past the edge: it swings on its own.")})
    else:
        lines.append({"level": "info",
                      "text": f"Its phase margin is about {m['phase_margin_deg']:.0f} degrees ({RING_DEG:.0f} or more is steady). "
                              f"It could take about {1000 * m['ring_margin_s']:.0f} ms more delay inside the loop (a slower "
                              f"sensor, a longer status period, a busy CAN bus) before it rings, and "
                              f"{1000 * m['delay_margin_s']:.0f} ms before it swings on its own."})
    return m


# ---------------------------------------------------------------------------- steering

def steer(doc, gains=None):
    """A steering step test read as second-order answers.

    ``{"ok": True, "test", "typical", "pods": {name: typical}, "curve", "timed_on", "gains", "plant",
    "margins", "lines": [{"level", "text"}]}``: ``typical`` the robot's answer (the median of the steps
    read), ``pods`` each pod's, ``curve`` one recorded step with its description drawn over it (both 0
    to 1), ``plant`` the mechanism the reading implies for the gains it ran with (``kV``, ``kA`` in
    output per degree a second and per degree a second squared, ``delay_s``), ``margins`` the loop's
    phase margin and the delay it could still take. ``{"ok": False, "why"}`` with no big step to read."""
    from . import advisor
    ch = (doc or {}).get("channels") or {}
    gains = gains or (doc or {}).get("gains") or {}
    meta = (doc or {}).get("meta") or {}
    t = ch.get("t") or []
    mods = advisor._modules_in(ch, "sp")
    names = advisor._module_names(doc or {}, max(mods) + 1 if mods else 0)
    on_motor = meta.get("steer_feedback_absolute") == 0.0 or ((doc or {}).get("robot") or {}).get("steer_feedback") == "motor"
    found, timed = [], "absolute encoder"
    for i in mods:
        sp, y = ch[f"m{i}.sp"], ch.get(f"m{i}.steer") or []
        if len(y) < len(t) or len(sp) < len(t):
            continue
        k = next((round((s - a) / 360.0) for s, a in zip(sp, y) if A.finite(s) and A.finite(a)), 0)
        if k:
            sp = [s - 360.0 * k if A.finite(s) else s for s in sp]
        if on_motor and ch.get(f"m{i}.motor"):
            # How fast it gets there is read on the motor's encoder when the robot steers on it: a
            # reading every 5 ms, where the absolute encoder's reaches the laptop every 20 and late.
            y = advisor._on_target_turn(ch[f"m{i}.motor"], [a if A.finite(a) else b for a, b in zip(y, sp)])
            timed = "motor encoder"
        for n, (a, b, r) in enumerate(A.segments(t, sp)):
            start = max(a - 1, 0)
            if n == 0 or b - start < SO.MIN_POINTS or not A.finite(r) or not A.finite(y[start]):
                continue
            if abs(r - y[start]) > LARGE_DEG:
                found.append((abs(r - y[start]), names[i], start, b, r, y))
    if not found:
        return {"ok": False, "why": f"No step of more than {LARGE_DEG:.0f} degrees was recorded: a small step is mostly "
                                    "friction and gear slack, which says little about the loop."}
    # The biggest steps of each pod in turn, so every pod is read before any pod is read twice.
    by_pod = {}
    for f in sorted(found, key=lambda f: -f[0]):
        by_pod.setdefault(f[1], []).append(f)
    picked, depth = [], 0
    while len(picked) < MAX_FITS and any(len(v) > depth for v in by_pod.values()):
        picked += [v[depth] for v in by_pod.values() if len(v) > depth][:MAX_FITS - len(picked)]
        depth += 1

    def own(name, k):
        """A pod's own gain when it has one, else the one all four share."""
        v = gains.get(f"Pod/{name}/Steer/{k}")
        return v if _real(v) else gains.get(f"Steer/{k}")

    fits, pods, plants, best, size = [], {}, [], None, 0.0
    for step, name, a, b, r, y in picked:
        ts = [x - t[a] for x in t[a:b]]
        f = SO.fit(ts, y[a:b], r, start=y[a], max_points=FIT_POINTS)
        if not f:
            continue
        fits.append(f)
        pods.setdefault(name, []).append(f)
        size = max(size, step)
        kP, kD = own(name, "kP"), own(name, "kD") or 0.0
        if _real(kP) and kP > 0 and _real(kD):
            plants.append(SO.plant_from(kP, kD * STEER_KD_S, f["wn"], f["zeta"]))
        if best is None or f["r2"] > best[0]["r2"]:
            best = (f, ts, y[a:b], y[a], r - y[a], name)
    typ = _typical(fits)
    if not typ:
        return {"ok": False, "why": "The steps recorded were too short to read."}
    f, ts, ys, y0, span, pod = best
    keep = range(0, len(ts), max(1, len(ts) // 120))
    out = {"ok": True, "test": "steer_step", "typical": typ, "pods": {n: _typical(v) for n, v in pods.items()},
           "curve": {"t": [ts[i] for i in keep], "y": [(ys[i] - y0) / span for i in keep],
                     "fit": [f["gain"] * SO.step(f["zeta"], f["wn"], ts[i], f["delay_s"]) for i in keep], "pod": pod},
           "timed_on": timed, "gains": None, "plant": None, "margins": None, "lines": []}
    L = out["lines"]
    if typ["r2"] < POOR_FIT:
        L.append({"level": "warn", "text": f"The recorded steps don't look like a simple second-order answer (fit "
                                           f"{100 * typ['r2']:.0f}%): something else shapes them, such as slack in the gearing "
                                           "or the output hitting its limit. The numbers below are rough."})
    L.append({"level": "info", "text": _words(typ)})
    ramp = gains.get("Steer/RampS") or 0.0
    kP, kD = gains.get("Steer/kP"), gains.get("Steer/kD") or 0.0
    held = min(ramp, ramp * kP * size) if _real(ramp) and _real(kP) and kP > 0 else 0.0
    L.append({"level": "info",
              "text": f"It starts moving about {1000 * typ['delay_s']:.0f} ms after its setpoint jumps. That dead time holds the "
                      "robot loop, CAN and the log's own timing"
                      + (f", and the ramp rate: with {ramp:.2g} s of ramp the output builds over as much as {1000 * held:.0f} ms "
                         "on a step this big instead of jumping. The ramp is there on purpose (it is what steadies the "
                         "steering), so that part is not a fault." if held >= RAMP_NOTE_S else ".")})
    zs = [p["zeta"] for p in out["pods"].values()]
    ws = [p["wn"] for p in out["pods"].values()]
    if len(zs) > 1 and (max(zs) - min(zs) > SPREAD_ZETA or (max(ws) - min(ws)) / typ["wn"] > SPREAD_WN):
        L.append({"level": "warn", "text": f"The pods answer differently (damping ratio {min(zs):.2f} to {max(zs):.2f}, "
                                           f"{min(ws) / (2 * math.pi):.1f} to {max(ws) / (2 * math.pi):.1f} Hz): where they run on "
                                           "the same gains that is mechanical (friction, a tight belt, slack), not something "
                                           "a gain fixes."})
    if not (_real(kP) and kP > 0 and _real(kD)):
        L.append({"level": "info", "text": "The gains this run used weren't recorded with it, so its margin and the gains "
                                           "for another answer can't be worked out from it."})
        return out
    out["gains"] = {"kP": kP, "kD": kD}
    good = [p for p in plants if p[0] > 0 and p[1] > 0]
    if not good or 2 * len(good) < len(plants):
        L.append({"level": "info", "text": "With these gains the reading leaves no room for the motor's own damping "
                                           "(kD already accounts for more than was seen), so gains for another answer "
                                           "can't be worked out from it. Something else is shaping the step."})
        return out
    kV, kA = SO._median([p[0] for p in good]), SO._median([p[1] for p in good])
    out["plant"] = {"kV": kV, "kA": kA, "delay_s": typ["delay_s"]}
    out["margins"] = _margin(kV, kA, kP, kD * STEER_KD_S, L)
    return out


# ---------------------------------------------------------------------------- a mechanism's step test

def _dead(basis):
    """The dead time inside a mechanism's position loop: the SPARK's own (its encoder read and one
    loop), or a whole robot loop in the simulator."""
    from . import modeltune as M
    return max(M.POSITION_DELAY_S, (basis or {}).get("period") or M.SPARK_DT)


def _lead(basis, gains, name):
    """``kD / kP`` of the gains a run used, in seconds: a SPARK's D term works on the error's rate, so
    a moving goal's own speed feeds forward through it (:func:`secondorder.follow`). REV's kD is per
    millisecond (per robot loop in the simulator), which is the run's ``period``."""
    from . import modeltune as M
    kP, kD = gains.get(f"{name}/kP"), gains.get(f"{name}/kD") or 0.0
    if not (_real(kP) and kP > 0 and _real(kD) and kD > 0):
        return 0.0
    return kD * ((basis or {}).get("period") or M.SPARK_DT) / kP


def _model_gains(basis, gains, name):
    """The gains a run used, in the model's units (volts per unit, volts per unit a second): what
    :func:`modeltune.spark_gains` does, backwards."""
    volts, period = basis.get("volts") or 12.0, basis.get("period") or 0.001
    kP, kD = gains.get(f"{name}/kP"), gains.get(f"{name}/kD") or 0.0
    if not (_real(kP) and kP > 0 and _real(kD)):
        return None
    return {"kP": kP * volts, "kD": kD * volts * period}


def mechanism(doc, basis=None):
    """A mechanism's step test (``system_step``) read against its moving goal.

    ``basis`` is its measuring run's (:func:`systems.id_report`), when there is one: with it the reading
    is compared with what the model says the gains it ran with should do. ``{"ok": True, "test",
    "system", "typical", "curve", "gains", "predicted", "margins", "lines"}`` or ``{"ok": False, "why"}``."""
    from . import systems
    ch = (doc or {}).get("channels") or {}
    name, kind, units = systems._system_note(doc or {})
    if kind not in ("PIVOT", "ELEVATOR"):
        return {"ok": False, "why": "A speed loop (a flywheel, a roller) answers like one time constant, not two: "
                                    "its own report covers it."}
    t, pos, sp, goal = (ch.get(k) or [] for k in ("t", "pos", "sp", "goal"))
    n = min(len(t), len(pos), len(sp), len(goal))
    legs = systems._legs(t[:n], goal[:n])
    sp, _ = systems.asked(ch, legs)   # decision 527: what its SPARK was told, not the test's goal
    moves = []
    for k, (i0, g) in enumerate(legs):
        if k == 0 and len(legs) > 1:
            continue     # the first leg only takes it from wherever it was to the first goal
        i1 = legs[k + 1][0] if k + 1 < len(legs) else n
        if i1 - i0 >= SO.MIN_POINTS and _real(sp[i0]) and _real(g):
            moves.append((abs(g - sp[i0]), i0, i1))
    moves = sorted(moves, reverse=True)[:MAX_FITS]
    lead = _lead(basis, (doc or {}).get("gains") or {}, name)
    fits, best = [], None
    for _, i0, i1 in moves:
        f = SO.fit_tracking(t[i0:i1], pos[i0:i1], sp[i0:i1], max_points=2 * FIT_POINTS, lead=lead)
        if not f:
            continue
        fits.append(f)
        if best is None or f["r2"] > best[0]["r2"]:
            best = (f, i0, i1)
    typ = _typical(fits)
    if not typ:
        return {"ok": False, "why": "No move was long enough to read."}
    f, i0, i1 = best
    rows = [(t[i] - t[i0], pos[i], sp[i]) for i in range(i0, i1) if _real(t[i]) and _real(pos[i]) and _real(sp[i])]
    ts = [r[0] for r in rows]
    even = [ts[0] + (ts[-1] - ts[0]) * j / (2 * FIT_POINTS - 1) for j in range(2 * FIT_POINTS)]
    spi = [_interp(ts, [r[2] for r in rows], x) for x in even]
    keep = range(0, len(rows), max(1, len(rows) // 120))
    out = {"ok": True, "test": "system_step", "system": {"name": name, "kind": kind, "units": units}, "typical": typ,
           "curve": {"t": [rows[i][0] for i in keep], "y": [rows[i][1] for i in keep], "sp": [rows[i][2] for i in keep],
                     "fit_t": even, "fit": SO.follow(f["zeta"], f["wn"], even, spi, f["delay_s"], rows[0][1], f["gain"], lead)},
           "gains": None, "predicted": None, "margins": None, "lines": []}
    L = out["lines"]
    if typ["r2"] < POOR_FIT:
        L.append({"level": "warn", "text": f"Its moves don't look like a simple second-order answer to the goal (fit "
                                           f"{100 * typ['r2']:.0f}%): something else shapes them, such as slack, a limit on "
                                           "the output, or gravity the feedforward doesn't hold. The numbers below are rough."})
    lag = f"It runs {1000 * typ['lag_s']:.0f} ms behind its moving goal."
    if typ.get("zeta_known"):
        L.append({"level": "info", "text": f"{lag} {_words(typ)}"})
    else:
        L.append({"level": "info", "text": f"{lag} The moves were too gentle to tell its damping from its speed (a slow "
                                           "profile never makes a loop swing), so only that lag is certain. A quicker "
                                           "move tells them apart."})
    control = (basis or {}).get("control") or ""
    maxmotion = control.startswith("MAXMotion")
    if maxmotion:
        L.append({"level": "info", "text": "Its SPARK runs MAXMotion, where the speed feedforward carries it along the "
                                           "profile: how closely it follows says more about that feedforward than about "
                                           "kP and kD, so the lag is not compared with the model here."})
    g = _model_gains(basis, (doc or {}).get("gains") or {}, name) if basis and _real(((basis.get("model") or {}).get("kA"))) else None
    if not g:
        if not basis:
            L.append({"level": "info", "text": f"Measure {name} once (Auto-tune, measure then compute) and this is compared "
                                               "with what its model says these gains should do."})
        return out
    kV, kA = basis["model"]["kV"], basis["model"]["kA"]
    out["gains"] = g
    pred = SO.response_of(kV, kA, g["kP"], g["kD"])
    if not pred:
        return out
    wn, zeta = pred
    # Behind a goal moving steadily the D term has nothing to do (the error holds still), so what
    # holds it back is drag and back-EMF against kP alone: kV / kP, which is 2 zeta / wn less kD / kP.
    own, extra = max(2.0 * zeta / wn - g["kD"] / g["kP"], 0.0), _dead(basis) + TIMING_S
    shape = SO.times(zeta, wn, delay=_dead(basis))
    out["predicted"] = {"wn": wn, "zeta": zeta, "hz": wn / (2 * math.pi), "lag_s": own + extra, "kind": SO.kind_of(zeta),
                        "settle_s": shape["settle_s"], "overshoot_pct": shape["overshoot_pct"]}
    if not maxmotion:
        off = typ["lag_s"] - (own + extra)
        swings = typ.get("zeta_known") and typ["zeta"] < SWINGS_ZETA and zeta - typ["zeta"] > SWINGS_GAP
        if swings:
            L.append({"level": "warn", "text": f"It swings more than its model says (damping ratio {typ['zeta']:.2f}; the model "
                                               f"{zeta:.2f}): dead time or slack the model doesn't have. More kD, or a slower "
                                               "answer, steadies it."})
        if abs(off) > max(LAG_TOL_S, LAG_TOL * own):
            L.append({"level": "warn",
                      "text": f"Its model says these gains should run about {1000 * (own + extra):.0f} ms behind "
                              f"({1000 * own:.0f} ms from the gains, the rest the loop's and the log's timing); it runs "
                              f"{1000 * typ['lag_s']:.0f} ms. "
                              + ("More drag than the model has (how far behind it runs is set by drag and back-EMF "
                                 "against kP, not by how much there is to move), or its output is being held back: "
                                 "measure it again if it has changed since." if off > 0 else
                                 "Less drag than the model has: measure it again if it has changed since.")})
        elif not swings:
            L.append({"level": "ok", "text": f"That is what its measured model says these gains do (about "
                                             f"{1000 * (own + extra):.0f} ms behind): the model can be trusted for the next change."})
    out["margins"] = _margin(kV, kA, g["kP"], g["kD"], L, _dead(basis))
    return out


# ---------------------------------------------------------------------------- a measuring run's model

def model(report):
    """A measuring run's report read in second-order terms: what the gains worked out from its model
    do. ``{"ok": True, "test", "system", "worked_out", "margins", "lines"}`` or ``{"ok": False, "why"}``."""
    basis = (report or {}).get("basis") or {}
    m = basis.get("model") or {}
    if basis.get("kind") not in ("PIVOT", "ELEVATOR"):
        return {"ok": False, "why": "A speed loop (a flywheel, a roller) answers like one time constant, not two."}
    if not (_real(m.get("kV")) and _real(m.get("kA")) and m["kA"] > 0):
        return {"ok": False, "why": "The run has no model to read."}
    g = ((report or {}).get("computed") or {}).get("model_gains") or {}
    out = {"ok": True, "test": "system_id", "system": {"name": basis.get("name"), "kind": basis.get("kind")},
           "worked_out": None, "margins": None, "lines": []}
    L = out["lines"]
    delay = _dead(basis)
    if _real(g.get("kP")) and g["kP"] > 0:
        wn, zeta = SO.response_of(m["kV"], m["kA"], g["kP"], g.get("kD") or 0.0)
        shape = SO.times(zeta, wn, delay=delay)
        behind = max(2 * zeta / wn - (g.get("kD") or 0.0) / g["kP"], 0.0)     # kV / kP: see mechanism()
        out["worked_out"] = {"wn": wn, "zeta": zeta, "hz": wn / (2 * math.pi), "kind": SO.kind_of(zeta),
                             "overshoot_pct": shape["overshoot_pct"], "settle_s": shape["settle_s"], "lag_s": behind}
        L.append({"level": "info", "text": f"The gains worked out from the model make a loop with damping ratio {zeta:.2f} "
                                           f"({SO.kind_of(zeta)}) at {wn / (2 * math.pi):.1f} Hz: a jump of its goal would settle in "
                                           f"{shape['settle_s']:.2f} s, and it runs {1000 * behind:.0f} ms behind a moving goal."})
        out["margins"] = _margin(m["kV"], m["kA"], g["kP"], g.get("kD") or 0.0, L, delay)
    else:
        L.append({"level": "info", "text": "No gains were worked out from this run's model."})
    return out


# ---------------------------------------------------------------------------- from a wanted answer to gains

def design(kV, kA, delay_s, settle_s, overshoot_pct=None, kd_max=None, inside_s=None):
    """kP and kD (the model's units) for a position loop whose step settles within ``settle_s`` with at
    most ``overshoot_pct`` (None: the usual damping, a few percent), on a mechanism that takes ``kV``
    and ``kA``. ``delay_s`` is the dead time before it answers (it counts against the settling time);
    ``inside_s`` how much of it sits inside the loop (default: all of it), which is what can make it
    ring. ``{"ok": True, "kP", "kD", "wn", "hz", "zeta", "settle_s", "rise_s", "overshoot_pct",
    "phase_margin_deg", "lines"}``; ``{"ok": False, "why"}`` when it can't be had."""
    delay_s = delay_s or 0.0
    inside_s = delay_s if inside_s is None else inside_s
    if not (_real(settle_s) and settle_s > 0):
        return {"ok": False, "why": "Say how long a step may take to settle, in seconds."}
    if overshoot_pct is not None and not (_real(overshoot_pct) and 0 <= overshoot_pct < 100):
        return {"ok": False, "why": "Overshoot is a percent of the step, from 0 up."}
    if not (_real(kV) and _real(kA) and kA > 0):
        return {"ok": False, "why": "The mechanism's model isn't known, so no gains can be worked out for it."}
    w = SO.wants(settle_s, overshoot_pct, delay=delay_s)
    if not w:
        return {"ok": False, "why": f"Its dead time alone ({1000 * delay_s:.0f} ms) is longer than that: nothing settles sooner."}
    g = SO.pd_for(kV, kA, w["wn"], w["zeta"])
    lines = []
    if g["note"]:
        # The motor's own back-EMF damps it more than asked at that speed, so kD is 0 and kP alone
        # sets how quick it is: the kP that settles in the time asked, between the one first worked
        # out (too slow once it is this damped) and the one where its damping comes down to what was
        # asked (quicker than asked).
        lo, hi = g["kP"], kV * kV / (4.0 * w["zeta"] ** 2 * kA)
        for _ in range(28):
            mid = math.sqrt(lo * hi)
            wn, zeta = SO.response_of(kV, kA, mid)
            if SO.times(zeta, wn, delay=delay_s, n=1500)["settle_s"] > settle_s:
                lo = mid
            else:
                hi = mid
        g = dict(g, kP=hi, kD=0.0)
        lines.append({"level": "info", "text": "The motor's own back-EMF already damps it more than asked, so kD stays 0 "
                                               f"and kP alone sets how quick it is (damping ratio "
                                               f"{SO.response_of(kV, kA, hi)[1]:.2f}: less overshoot than asked)."})
    kD = g["kD"]
    if kd_max is not None and kD > kd_max:
        kD = kd_max
        lines.append({"level": "warn", "text": "That much kD would kick at every encoder count (a buzz): it is held "
                                               "at the most the encoder allows, so expect more overshoot than asked."})
    return _answer(kV, kA, g["kP"], kD, delay_s, inside_s, kd_max, lines)


def _answer(kV, kA, kP, kD, delay_s, inside_s, kd_max, lines):
    """What a loop with these gains does, as :func:`design` returns it."""
    wn, zeta = SO.response_of(kV, kA, kP, kD)
    shape = SO.times(zeta, wn, delay=delay_s)
    m = SO.margins(kV, kA, kP, kD, inside_s)
    if m and m["phase_margin_deg"] < RING_DEG:
        f = SO.fastest(kV, kA, inside_s, kd_max=kd_max) if inside_s > 0 else None
        lines.append({"level": "warn", "text": f"That leaves a phase margin of {m['phase_margin_deg']:.0f} degrees: it will ring. "
                                               + (f"The quickest steady answer settles in about {f['settle_s'] + delay_s - inside_s:.2f} s."
                                                  if f else "Ask for a slower answer, or less overshoot.")})
    return {"ok": True, "kP": kP, "kD": kD, "wn": wn, "hz": wn / (2 * math.pi), "zeta": zeta,
            "settle_s": shape["settle_s"], "rise_s": shape["rise_s"], "overshoot_pct": shape["overshoot_pct"],
            "phase_margin_deg": m["phase_margin_deg"] if m else None, "lines": lines}


def design_steer(reading, settle_s, overshoot_pct=None):
    """Steering gains for a wanted answer, from a step test's reading (:func:`steer`): what
    :func:`design` returns with kP and kD as the code takes them (kD per millisecond), ``values``
    (``{"Steer/kP", "Steer/kD"}``) ready to send and ``had`` (what the run used). kP moves at most
    KP_STEP from what the run used: the reading is only good near where it was measured."""
    p, had = (reading or {}).get("plant"), (reading or {}).get("gains")
    if not (p and had):
        return {"ok": False, "why": "This run gives no reading of the steering to work from (see above)."}
    d = design(p["kV"], p["kA"], p["delay_s"], settle_s, overshoot_pct, inside_s=0.0)
    if not d["ok"]:
        return d
    lo, hi = had["kP"] / KP_STEP, had["kP"] * KP_STEP
    if not lo <= d["kP"] <= hi:
        # The same damping, as quick (or as slow) as one step of kP allows.
        kP = hi if d["kP"] > hi else lo
        g = SO.pd_for(p["kV"], p["kA"], math.sqrt(kP / p["kA"]), SO.ZETA_DEFAULT if overshoot_pct is None
                      else SO.zeta_for_overshoot(overshoot_pct))
        way = "twice" if kP == hi else "half"
        d = _answer(p["kV"], p["kA"], g["kP"], g["kD"], p["delay_s"], 0.0, None, [])
        if g["note"]:
            d["lines"].append({"level": "info", "text": "The motor's own back-EMF already damps it more than asked there, "
                                                        f"so kD is 0 (damping ratio {d['zeta']:.2f})."})
        d["lines"].append({"level": "warn",
                           "text": f"That asks for more change than one run can vouch for, so kP is held at {way} what this "
                                   f"run used: it settles in about {d['settle_s']:.2f} s. The ramp, the current limit and "
                                   "delay inside the loop all bite harder further out. Apply it, run the step test again, "
                                   "and ask again from that run."})
        d["held"] = True
    d["kD"] = _sig(d["kD"] / STEER_KD_S)
    d["kP"] = _sig(d["kP"])
    d["values"] = {"Steer/kP": d["kP"], "Steer/kD": d["kD"]}
    d["had"] = dict(had)
    d["lines"].append({"level": "info", "text": "Worked out from this one run's reading of the steering: a starting "
                                                "point. Apply it, run the step test again, and let the goals judge it."})
    return d


def design_mechanism(basis, settle_s, overshoot_pct=None):
    """A mechanism's kP and kD for a wanted answer, from its measured model (a measuring run's
    ``basis``): what :func:`design` returns, in the SPARK's units, with ``values`` (``{"Name/kP", ...}``,
    inside the ranges the robot allows) ready to send and ``predicted`` (the model's own step test with
    them: the current limit, the profile and the dead time all in it)."""
    from . import modeltune as M
    from . import systems
    m = (basis or {}).get("model") or {}
    if (basis or {}).get("kind") not in ("PIVOT", "ELEVATOR"):
        return {"ok": False, "why": "A speed loop (a flywheel, a roller) is tuned by its own report, not this."}
    if basis.get("refuse"):
        return {"ok": False, "why": basis["refuse"]}
    delay = _dead(basis)
    period, count, name = basis.get("period") or M.SPARK_DT, basis.get("count"), basis["name"]
    kd_max = M.COUNT_KICK * basis["volts"] * period / count if count and count > 0 else None
    d = design(m.get("kV"), m.get("kA"), delay, settle_s, overshoot_pct, kd_max)
    if not d["ok"]:
        return d
    g = systems.model_gains(basis, pd={"kP": d["kP"], "kD": d["kD"]})
    used = g["model_gains"]
    if not basis.get("use_kd", True) and d["kD"] > 0:
        # The simulator's SPARK takes no kD: what it will really do is the answer on kP alone.
        lines = d["lines"]
        d = _answer(m["kV"], m["kA"], used["kP"], used["kD"], delay, delay, kd_max, [x for x in lines if x["level"] != "warn"])
        d["lines"].append({"level": "warn", "text": "The simulator's SPARK takes no kD (it applies it far harder than a "
                                                    "real one), so this is kP alone: expect more overshoot than asked."})
    values = {k: v for k, v in g["apply"].items() if k.rsplit("/", 1)[-1] in ("kP", "kD", "kI")}
    if f"{name}/kP" not in values:
        return {"ok": False, "why": f"The robot didn't say what range {name}'s kP may take when this model was measured, "
                                    "so nothing can be offered to send. Measure it again, connected."}
    d["kP"], d["kD"] = values[f"{name}/kP"], values.get(f"{name}/kD", 0.0)
    d["values"] = values
    d["predicted"] = {k: (g.get("predicted") or {}).get(k) for k in ("overshoot_pct", "settle_s", "error_pct", "peak_volts")}
    if _real(d["predicted"]["peak_volts"]) and d["predicted"]["peak_volts"] >= 0.98 * basis["volts"]:
        d["lines"].append({"level": "warn", "text": f"With these gains its step test asks for every volt there is "
                                                    f"({basis['volts']:.3g} V), and a loop at its limit answers slower than this "
                                                    "says. A gentler answer, or a slower profile, keeps the loop in charge."})
    if any(k in (g.get("clamped") or ()) for k in ("kP", "kD")):
        d["lines"].append({"level": "warn", "text": "The robot's own range for this gain is narrower than the answer "
                                                    "asks for: it is held at the range's edge."})
    d["lines"].append({"level": "info", "text": "From the measured model, a starting point: apply it, run the step test "
                                                "again, and compare what it did with this."})
    return d
