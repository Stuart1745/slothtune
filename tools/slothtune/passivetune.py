"""Tuning from driving the robot already did (decision 127): no test, just a match or practice log.

**Drive feedforward**, per module: every loop the robot logs each drive motor's applied volts
(``Motors/<module> drive/AppliedVolts``) and each wheel's measured speed
(``SwerveStates/Measured``, or the motor's ``Rpm`` through the gear ratio and wheel). While the
robot is enabled and the wheel turns, those fit ``V = kS*sgn(v) + kV*v + kA*a`` the way the
``drive_ff`` test does (:func:`analysis.fit_feedforward`, SysId's discrete model, which never
differentiates a noisy speed), pooled over every stretch of driving instead of one run.

**Steering**, per module: how far each wheel's angle sits from where it was told to point while it
drives, and how late it follows (the shift that lines the measured angle up with the setpoint).
That is advice (run the ``steer_step`` test), never a gain.

**Confidence**: samples, how much of the module's top speed the driving covered, both directions,
acceleration in it, and how well the model fits. A log that can't support a fit says why (no
voltage logged, too little speed, a sign that points at wiring) and points at the ``drive_ff``
test. Gains are only offered at medium or high confidence, and written only through the save
preview the person confirms (``slothtune.json``'s ``driveFeedforward``, as the test's are).
"""

from __future__ import annotations

import math

from . import analysis as A
from . import logreplay as R
from . import logsummary as L

MIN_SPEED = 0.05           # m/s: below it, static friction and encoder quantization rule
MIN_PAIRS = 150            # loop pairs to fit at all (3 s of driving)
HIGH_PAIRS, MID_PAIRS = 1000, 300
HIGH_COVER, MID_COVER = 0.5, 0.25   # share of the module's top speed the driving reached
HIGH_R2 = 0.97          # the model run on its own from the volts (decision 390)
MAX_LAG_LOOPS = 12
NO_VOLTS = ("This log has no drive motor voltages to fit: {why} Run the drive_ff test on blocks "
            "(Tune tab), which drives the wheels itself and measures them.")


def _speed_source(series, names, i, project):
    """``(cursor, how)``: the wheel speed in m/s, from the logged states, the drive SPARK's own
    velocity (a REVLib .revlog), or the motor's rpm."""
    mps = series.get(f"{R.M}{names[i]} drive/Mps")
    if mps:
        return R._Cursor(mps), "the drive SPARK's velocity"
    states = L.wheel_states(series)
    if states and all(len(row) > i for _, row in states):
        return R._Cursor([(t, row[i][0]) for t, row in states]), "SwerveStates/Measured"
    rpm = series.get(f"{R.M}{names[i]} drive/Rpm") or []
    if rpm and project is not None:
        try:
            per_rpm = math.pi * project.wheel_d_in() * 0.0254 / 60.0 / project.drive_gear()
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            return None, None
        return R._Cursor([(t, v * per_rpm) for t, v in rpm if isinstance(v, (int, float))]), "motor rpm"
    return None, None


def _enabled(series):
    en = R._Cursor(series.get("/DriverStation/Enabled"))
    es = R._Cursor(series.get("/DriverStation/EmergencyStop"))
    return lambda t: bool(en.at(t)) and not es.at(t)


def _grid(series, enabled):
    t = [x for x in R.loop_times(series) if enabled(x)]
    if len(t) < 3:
        return t, 0.02
    gaps = sorted(b - a for a, b in zip(t, t[1:]) if b > a)
    return t, gaps[len(gaps) // 2] if gaps else 0.02


def fit_pooled(pairs, dt):
    """SysId's discrete model ``v[k+1] = alpha*v[k] + beta*V[k] + gamma*sgn(v[k])`` over loop pairs
    ``(v_k, V_k, v_k1)`` from any number of stretches, converted to kS, kV, kA as
    :func:`analysis.fit_feedforward` does."""
    out = {"samples": len(pairs), "dt": dt}
    if len(pairs) < MIN_PAIRS:
        out.update(ok=False, reason=f"only {len(pairs)} loops of driving with the wheel turning")
        return out
    rows, ys = [[v, V, math.copysign(1.0, v)] for v, V, _ in pairs], [v1 for _, _, v1 in pairs]
    beta, r2 = A.ols(rows, ys)
    if beta is None:
        out.update(ok=False, reason="the driving never changed speed, so speed and push can't be told apart")
        return out
    gains = A.discrete_gains(beta, dt)
    if gains is None:
        out.update(ok=False, reason=f"the fit came out unphysical (alpha {beta[0]:.4f}): usually a sign or "
                                    "inversion problem, or wheels slipping")
        return out
    kS, kV, kA = gains["kS"], gains["kV"], gains["kA"]
    out.update(gains, r2=r2, **A.fit_quality(rows, ys, dt, beta, lambda x: A.discrete_gains(x, dt)))
    if kV <= 0:
        out.update(ok=False, reason="volts and speed disagree in sign: a wiring or inversion fault, not tuning")
        return out
    if kA < 0:
        out.update(ok=False, reason="the robot was pushed (a collision, defense or slipping): kA came out negative")
        return out
    if kS < A.KS_FLOOR:
        out.update(ok=False, reason=A.negative_ks(kS))
        return out
    out["ok"] = True
    return out


def _confidence(fit, cover, both_ways):
    """``cover`` None: the robot's top speed isn't known (no project), so at most medium."""
    if not fit.get("ok"):
        return "none"
    n, r2 = fit["samples"], fit.get("speed_r2", 0)
    if A.doubtful(fit):
        return "low"
    if n >= HIGH_PAIRS and cover is not None and cover >= HIGH_COVER and r2 >= HIGH_R2 and both_ways:
        return "high"
    if n >= MID_PAIRS and (cover is None or cover >= MID_COVER):
        return "medium"
    return "low"


def drive(series, names, i, project=None, top_mps=None):
    """One module's drive feedforward from the log."""
    name = names[i]
    vkey = f"{R.M}{name} drive/AppliedVolts"
    enabled = _enabled(series)
    volts = [(t, v) for t, v in series.get(vkey) or [] if isinstance(v, (int, float)) and math.isfinite(v)]
    moving_volts = {round(v, 2) for t, v in volts if enabled(t) and abs(v) > 0.05}
    if getattr(series, "clock_problem", None):
        return {"ok": False, "confidence": "none", "reason": series.clock_problem}
    if getattr(series, "source", None) == "revlog" and name in (getattr(series, "missing", None) or []):
        cid = (getattr(series, "drive_ids", None) or {}).get(name)
        ids = ", ".join(str(i) for i in getattr(series, "log_ids", []) or []) or "none"
        return {"ok": False, "confidence": "none",
                "reason": f"This log has no SPARK with CAN ID {cid}, which the robot's files say drives {name} "
                          f"(the log has SPARKs {ids}). Is it from another robot, or was the CAN ID changed?"}
    if getattr(series, "source", None) == "revlog" and not series.get(vkey):
        cid = (getattr(series, "drive_ids", None) or {}).get(name)
        return {"ok": False, "confidence": "none",
                "reason": f"SPARK {cid} ({name}'s drive) is in this log but sent no speed frames (STATUS_2), so "
                          "its volts can't be matched to a speed. The robot code may have turned that frame "
                          "off; with it on, the next log can be tuned from."}
    if not series.get(vkey):
        return {"ok": False, "confidence": "none",
                "reason": NO_VOLTS.format(why="it doesn't record the drive motors' volts (robot code without "
                                              "Sloth Tune's library logs no motor volts). REVLib's own "
                                              ".revlog files from the robot do: tune from one of those.")}
    if len(moving_volts) < 2:
        if getattr(series, "source", None) == "revlog":
            # A .revlog is always a real robot's: the SPARKs logged, but nobody drove.
            why = ("the drive motors' volts never changed: nobody drove the robot while this log was "
                   "recording. Use a log from a session where it was driven.")
        else:
            why = ("the drive motors' volts never changed while it was enabled. A simulated robot's drive "
                   "bypasses the SPARKs, so a simulator's log never has them.")
        return {"ok": False, "confidence": "none", "reason": NO_VOLTS.format(why=why)}
    speed, how = _speed_source(series, names, i, project)
    if speed is None:
        return {"ok": False, "confidence": "none", "reason": "This log has no wheel speeds (SwerveStates or "
                                                              "the motor's rpm with the robot's gearing)."}
    vc = R._Cursor(volts)
    t, dt = _grid(series, enabled)
    # The volts a loop logs may be what the SPARK applied through that loop, or (its status frame
    # coming late) through the loop before: both pairings are fitted and the one the model explains
    # better is kept (``volts_late``).
    fits = []
    for late in (0, 1):
        pairs, top, signs = [], 0.0, set()
        for k in range(len(t) - 1 - late):
            a, b = t[k], t[k + 1]
            if not (0.5 * dt <= b - a <= 1.5 * dt) or (late and not 0.5 * dt <= t[k + 2] - b <= 1.5 * dt):
                continue
            v0, v1, V = speed.at(a), speed.at(b), vc.at(t[k + late])
            if None in (v0, v1, V) or not all(map(math.isfinite, (v0, v1, V))):
                continue
            if abs(v0) < MIN_SPEED or abs(v1) < MIN_SPEED:
                continue
            pairs.append((v0, V, v1))
            top = max(top, abs(v0))
            signs.add(v0 > 0)
        f = fit_pooled(pairs, dt)
        f["volts_late"] = bool(late)
        fits.append((f, top, signs))
    fit, top, signs = max(fits, key=lambda x: (bool(x[0].get("ok")), x[0].get("r2", 0)))
    cover = top / top_mps if top_mps and math.isfinite(top_mps) and top_mps > 0 else None
    fit.update(source=how, top_mps=top, cover=cover, both_ways=len(signs) == 2)
    fit["confidence"] = _confidence(fit, cover, len(signs) == 2)
    if fit.get("ok") and A.doubtful(fit):
        fit["reason"] = A.doubtful(fit) + " Pushing, slipping or noisy readings do that: the drive_ff test measures it cleanly."
    elif fit.get("ok") and fit["confidence"] == "low":
        fit["reason"] = (f"Too little driving to trust: {fit['samples']} loops, up to {top / 0.3048:.1f} ft/s"
                         + (f" ({cover * 100:.0f}% of top speed)" if cover is not None else "")
                         + ". Drive more (fast and slow, both ways) or run the drive_ff test.")
    elif not fit.get("ok"):
        fit["reason"] = f"Can't fit {name}: {fit['reason']}. The drive_ff test on blocks measures it directly."
    return fit


def steering(series, names, i):
    """How one module's steering followed its setpoint while driving: ``{"samples", "median_deg",
    "p95_deg", "lag_ms"}`` (lag None when the setpoint barely moved)."""
    enabled = _enabled(series)
    meas, sp = L.wheel_states(series), L.wheel_states(series, L.SETPOINTS)
    if not meas or not sp:
        return {"samples": 0, "reason": "This log has no steering setpoints (SwerveStates/Setpoints)."}
    mc = R._Cursor([(t, row[i]) for t, row in meas if len(row) > i])
    sc = R._Cursor([(t, row[i]) for t, row in sp if len(row) > i])
    t, dt = _grid(series, enabled)
    ang, cmd = [], []
    for x in t:
        m, s = mc.at(x), sc.at(x)
        if m is None or s is None or abs(s[0]) < 0.1:
            ang.append(None)
            cmd.append(None)
            continue
        ang.append(m[1])
        cmd.append(s[1])
    errs = sorted(abs(A.wrap180(c - a)) for a, c in zip(ang, cmd) if a is not None)
    out = {"samples": len(errs)}
    if len(errs) < MIN_PAIRS:
        out["reason"] = "Too little driving to judge the steering."
        return out
    out["median_deg"] = errs[len(errs) // 2]
    out["p95_deg"] = errs[min(len(errs) - 1, int(0.95 * len(errs)))]
    moved = sum(abs(A.wrap180(b - a)) for a, b in zip(cmd, cmd[1:]) if a is not None and b is not None)
    lag = None
    if moved >= 90:
        best = None
        for L_ in range(MAX_LAG_LOOPS + 1):
            e = [abs(A.wrap180(cmd[k] - ang[k + L_])) for k in range(len(cmd) - L_)
                 if cmd[k] is not None and ang[k + L_] is not None]
            if len(e) > 50:
                score = sum(e) / len(e)
                if best is None or score < best[1] - 1e-9:
                    best = (L_, score)
        lag = best[0] * dt * 1000 if best else None
    out["lag_ms"] = lag
    return out


def _current(project, name):
    ff = ((project.tune if project is not None else {}) or {}).get("driveFeedforward") or {}
    got = ff.get(name) or {}
    return {k: got.get(k) for k in ("kS", "kV", "kA")} if got else None


def analyze(series, project=None, names=None):
    """The whole log: per module drive feedforward and steering, which gains it offers, and a
    summary. ``edits`` are the slothtune.json changes to show in the save preview (only for fits at
    medium or high confidence); nothing is written here."""
    names = R.module_names(series, names or (project.module_names() if project is not None else None))
    try:
        top = project.max_module_speed() if project is not None else None
    except (KeyError, TypeError, ValueError):
        top = None
    if not top or not math.isfinite(top):
        top = None   # unknown: coverage can't be judged, so no fit is offered as high
    mods = {}
    for i, n in enumerate(names):
        mods[n] = {"drive": drive(series, names, i, project, top), "steer": steering(series, names, i),
                   "current": _current(project, n)}
    good = {n: m["drive"] for n, m in mods.items() if m["drive"].get("confidence") in ("high", "medium")}
    edits = [{"file": "slothtune.json", "path": ["driveFeedforward", n, k], "value": round(f[k], 5)}
             for n, f in good.items() for k in ("kS", "kV", "kA")]
    kvs = [f["kV"] for f in good.values()]
    spread = A.spread_percent(kvs) if len(kvs) > 1 else None
    reasons = sorted({m["drive"].get("reason") for m in mods.values() if m["drive"].get("reason")})
    if good:
        summary = (f"Feedforward fitted for {len(good)} of {len(names)} modules from the logged driving"
                   + (f", kV spread {spread:.0f}%" if spread is not None else "") + ".")
    else:
        summary = reasons[0] if len(reasons) == 1 else "No module's feedforward could be fitted from this log."
    steer_notes = []
    for n, m in mods.items():
        s = m["steer"]
        if s.get("p95_deg") is not None and (s["p95_deg"] > 10 or (s.get("lag_ms") or 0) > 100):
            steer_notes.append(f"{n} steering trails its setpoint (worst 5% {s['p95_deg']:.0f}°"
                               + (f", about {s['lag_ms']:.0f} ms late" if s.get("lag_ms") is not None else "")
                               + "): run the steer_step test.")
    return {"ok": True, "names": names, "modules": mods, "edits": edits, "kv_spread_pct": spread,
            "summary": summary, "reasons": reasons, "steer_notes": steer_notes, "top_mps": top,
            "simulated": bool(getattr(series, "simulated", False))}
