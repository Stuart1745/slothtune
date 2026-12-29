"""Reads a test result and says what to do next.

Every report has the same shape, so the GUI, the command line and an AI agent all consume it the
same way::

    {
      "test": "steer_step", "env": "FIELD", "practice": False,
      "summary": "one line a person can read",
      "score": 0-100,          # each goal's share, earned by how close it came; 100 = every goal met
      "cost": float,           # lower is better; what an agent should minimize
      "targets": [{"name", "value", "target", "met"}],
      "modules": {name: {...metrics...}},
      "findings": [ {level, title, why, action?} ],   # most important first
      "next": the first finding with an action, or None
    }

An ``action`` is one of:

* ``{"type": "gains", "values": {"Steer/kP": 0.015, ...}}`` - try these live; Save keeps them.
* ``{"type": "run", "test": "drive_ff", "env": "FIELD", "args": {...}}`` - run this test next.
* ``{"type": "config", "file": ..., "path": [...], "value": ...}`` - a JSON edit (needs redeploy).
* ``{"type": "troubleshoot", "symptom": "..."}`` - open that troubleshooting guide.

The rules come from control theory applied to these specific mechanisms, and the reasons are
written for a student who has done the basic training: what is happening physically, and why the
suggested change helps. Each recommendation moves one thing at a time and never more than doubles
or halves a gain, because two changes at once cannot be told apart in the next run.
"""

from __future__ import annotations

import math
import re

from . import analysis as A
from . import battery
from . import explain
from . import levels as LV
from . import revspecs
from . import ratios as R
from . import units as U

# What "tight" means, per loop. Steering numbers are for a MAXSwerve-class module (NEO 550 at
# 46.42:1): about 1400 deg/s free speed at the module, so a 90 degree move cannot take much under
# 70 ms; the targets leave room for current limiting and carpet scrub.
STEER_TARGETS = {
    "large_rise_s": 0.12,      # 10-90% of a 45-90 degree step
    "overshoot_pct": 5.0,
    "settle_s": 0.30,          # into +/-max(2%, 1 degree)
    "small_sse_deg": 0.75,     # what friction leaves behind on a small correction
    "noise_deg": 0.25,         # jitter once settled
}
# With a measured feedforward, a steady speed error bigger than this means the feedforward
# doesn't fit (measured on blocks or other carpet, another motor), not that kP is low.
FF_MISFIT_FRAC = 0.08
DRIVE_TARGETS = {
    # Includes up to one 20 ms robot loop before the setpoint even reaches the controller.
    "dead_time_s": 0.05,
    "jitter_mps": 0.04,        # speed noise while holding a constant command
    "overshoot_pct": 10.0,
    "sse_frac": 0.03,          # steady-state speed error as a fraction of the setpoint
    "module_spread_pct": 5.0,
}
# Decision 269 (Stuart 12-07): each driving level judges the goals that mean something at its size, and
# no goal passes without being measured. Gentle steering makes no big moves to time; flat out makes no
# small corrections. Gentle driving's speed error has a floor (GENTLE_SSE_MPS): 3% of 0.25 m/s is under
# a centimeter a second, below what the wheel's speed reading resolves. Flat out can't hold a setpoint at
# the motor's own top speed, so it is judged on how much of it the wheels reach (FLAT_OUT_REACH).
LEVEL_SKIPS = {
    "steer_step": {LV.GENTLE: ("rise", "settle"), LV.FLAT_OUT: ("sse",)},
    "drive_step": {LV.FLAT_OUT: ("sse",)},
}
GENTLE_SSE_MPS = 0.02
FLAT_OUT_REACH = 0.90
STEER_FLAT_OUT_REF_DEG = 90.0   # the rise and settle goals are for 45-90 deg; a 170 deg swing gets longer

STEER_CURRENT_LIMIT_DEFAULT = 20.0
DRIVE_CURRENT_LIMIT_DEFAULT = 40.0


def finding(level, title, why, action=None, *, code=None, part=None, **extra):
    """One thing a report says. ``code`` (decision 417) names WHAT it found, the same in every run
    however its numbers and its words change; ``part`` names the pod, motor or sensor it is about (a
    name, or several). Together they are how one problem is followed from run to run (runtrend.py):
    a title can't be, since it carries the run's own numbers."""
    f = {"level": level, "title": title, "why": why}
    if action:
        f["action"] = action
    if code:
        f["code"] = code
    if part:
        f["part"] = part if isinstance(part, str) else [str(p) for p in part]
    f.update(extra)
    return f


POD_TESTS = ("steer_step", "drive_step")   # the tests Tune drive train shows one pod at a time


def run_codes(result, gains=None, report=None, **kw):
    """Decision 417: everything a run found, by code and part, for its summary (``runs.finding_codes``'
    rows). For a test read pod by pod, each pod's own view is judged too and what it finds is kept
    under that pod's name, so one pod's history can be told from another's: the whole-robot report
    says "rings" for the worst pod, and which pod that is changes from run to run."""
    from . import runs
    rep = report if report is not None else analyze(result, gains, **kw)
    out = list(runs.finding_codes(rep) or [])
    names = list((result.get("robot") or {}).get("modules") or [])
    mod = result.get("module") or "ALL"
    mine = runs.tested_pods(mod, names)     # decision 475: "FL" is frontleft, as the robot takes it

    def add(c, part):
        if not any(o[0] == c[0] and o[1] == part for o in out):
            out.append([c[0], part, c[2], c[3] if len(c) > 3 else ""])
    if result.get("test") in POD_TESTS and runs.whole(mod) and len(names) > 1:
        base = dict(result, gains=gains or result.get("gains") or {})
        more = {k: v for k, v in kw.items() if k != "tried"}
        for n in names:
            try:
                pd = pod_doc(base, n)
                found = runs.finding_codes(analyze(pd, pd.get("gains"), **more)) or []
            except Exception:  # noqa: BLE001 - one pod that can't be judged alone never costs the run its codes
                continue
            for c in found:
                add(c, c[1] or n)
    elif not runs.whole(mod) and len(mine) == 1:
        for c in list(out):
            if not c[1]:
                add(c, mine[0])   # a one-pod run: what it found is that pod's
    return out[:runs.CODES_MAX]


def auto_code(title):
    """A code for a finding that was given none: its title without its numbers. Only as stable as the
    words are, so every finding() call names its own (tests/test_finding_codes_417.py)."""
    words = re.findall(r"[a-z]+", re.sub(r"\d[\d.,]*", " ", str(title or "").lower()))
    return "auto." + "_".join(words[:6])


def gains_action(**values):
    return {"type": "gains", "values": {k.replace("__", "/"): round(v, 6) for k, v in values.items()}}


def _module_names(result, count):
    names = (result.get("robot") or {}).get("modules") or []
    return [names[i] if i < len(names) else f"m{i}" for i in range(count)]


def pod_doc(doc, pod):
    """One pod's view of a run: only its channels (the time and whole-robot channels kept), and the
    gains that pod ran with in place of the shared ones, so the report and its advice are that
    pod's. ``pod`` is a module name or index; an unknown one returns the run unchanged."""
    names = list((doc.get("robot") or {}).get("modules") or [])
    i = names.index(pod) if pod in names else (int(pod) if str(pod).isdigit() else -1)
    if i < 0:
        return doc
    out = dict(doc)
    pre = f"m{i}."
    out["channels"] = {k: v for k, v in (doc.get("channels") or {}).items()
                       if not (k.startswith("m") and "." in k and k[1:k.index(".")].isdigit()) or k.startswith(pre)}
    g = dict(doc.get("gains") or {})
    name = names[i] if i < len(names) else str(i)
    for loop in ("Steer", "Drive"):
        for k in ("kP", "kI", "kD", "IZone"):
            v = g.get(f"Pod/{name}/{loop}/{k}")
            if v is not None:
                g[f"{loop}/{k}"] = v
    out["gains"] = g
    out["pod"] = name
    return out


def _modules_in(channels, suffix):
    out = []
    for key in channels:
        if key.startswith("m") and key.endswith("." + suffix):
            try:
                out.append(int(key[1:key.index(".")]))
            except ValueError:
                pass
    return sorted(set(out))


def _clamp_ratio(new, old, lo=0.5, hi=2.0):
    """Never more than doubles or halves in one step. Zero can become anything sensible."""
    if old <= 0:
        return new
    return max(old * lo, min(old * hi, new))


def _ff_misfit(gains, kind, result, wheel_d_in, kP):
    """Whether a steady speed error means the feedforward in force is for another robot, motor or
    surface (measure it again) rather than something kP should fix.

    A measured kV more than 10% from what this motor and gearing need on a free wheel is the
    signature of a feedforward measured elsewhere. Close to it, the feedforward is right and the
    error is drag it can't model (carpet nap, a rubbing bumper): kP is the tool, and asking to
    re-measure would only return the same numbers forever.
    """
    kvs = [v for k, v in gains.items() if k.startswith("FF/") and k.endswith("/kV") and A.finite(v) and v > 0]
    gear = (result.get("meta") or {}).get("drive_gear_ratio") or 5.5
    nominal = _nominal_kv(kind, gear, wheel_d_in or 3.0)
    if kvs and A.finite(nominal):
        return abs(A.median(kvs) / nominal - 1) > 0.10
    return A.finite(kP) and kP >= 0.04


def _worse(cur, value):
    """The worse of a running worst and a new value, where "never" (NaN: the step never got there)
    is worst of all. ``max(0.0, nan)`` is 0.0 in Python, which once graded a step that never
    finished as "0 ms, met"."""
    if value is None:
        return cur
    return float("inf") if not A.finite(value) else max(cur, value)


def _grade(name, value, target, lower_is_better=True, unit=None):
    """One goal. ``unit`` "s": a time, kept in seconds; the page writes one under a second in ms."""
    met = A.finite(value) and (value <= target if lower_is_better else value >= target)
    g = {"name": name, "value": value, "target": target, "met": bool(met), "lower_is_better": lower_is_better}
    if unit:
        g["unit"] = unit
    return g


def _credit(t):
    """How much of one goal a run earned, 0..1: all of it when met, else how close it came (the goal
    over the value for lower-is-better, the value over the goal otherwise). Never reached: none."""
    if t["met"]:
        return 1.0
    v, target = t.get("value"), t.get("target")
    if not (isinstance(v, (int, float)) and A.finite(v) and isinstance(target, (int, float)) and A.finite(target)):
        return 0.0
    if t.get("lower_is_better", True):
        return max(0.0, min(1.0, target / v)) if v > 0 else 0.0
    return max(0.0, min(1.0, v / target)) if target > 0 else 0.0


def score(targets):
    """Decision 180 (Black team 12-03: "0, 20, 40 isn't useful"): 0-100, each goal's share of it earned
    by how close it came, not only met or missed. 100 only when every goal is met: a run that misses
    one tops out at 99, so "meets every goal" (the auto-tuner's finish) still means exactly that."""
    if not targets:
        return None
    s = round(100.0 * sum(_credit(t) for t in targets) / len(targets))
    return s if all(t["met"] for t in targets) else min(s, 99)


def _sim_only(report):
    """Decision 637: a simulated wheel ignores its gains (202 runs on three simulators, kP moved up
    to seven times over: nothing changed by more than 2.5%), so a steering or drive run there gives no advice about them: only that, a wheel that
    did not turn as told, and samples that never arrived."""
    if report.get("env") == "SIM" and not report.get("practice"):
        report["findings"] = [f for f in report["findings"] if f.get("level") == "error"
                              or f.get("code") in ("steer.sim_no_effect", "drive.sim_no_effect", "run.holes")]


def _finish(report):
    targets = report.get("targets", [])
    report["score"] = score(targets)
    report["next"] = next((f for f in report["findings"] if f.get("action")), None)
    return report


def _practice_note(result, report):
    if result.get("practice"):
        note = finding(
            "info", "Practice pod, not the robot",
            "These numbers come from a physics model of a MAXSwerve module. Use it to learn what "
            "each gain does. Keep only gains measured on the robot.", code="run.practice")
        note["kind"] = "practice"  # the GUI already says this in a banner, so it can skip this one
        report["findings"].insert(0, note)


# ============================================================================ steering


# A steering tune's kP probes. Each run says whether its kP was too soft (stopped short of a small
# move, or slow on a big one with the motor not flat out) or went past (overshot or rang). Earlier runs at the same kD, kI, ramp and surface bracket the kP that does
# both, so a change aims inside the bracket instead of jumping back over it: under our 0.25 s ramp
# on carpet the bracket can be narrow. One this narrow, as a share of kP, has nothing left to find.
BRACKET_CLOSED = 0.08
SOFT_WORDS = {"short": "stopped short of small moves", "slow": "was slow on big moves"}


def _same(a, b):
    a, b = a or 0.0, b or 0.0
    return abs(a - b) <= 0.01 * max(abs(a), abs(b), 1e-9)


def steer_targets(ramp):
    """Decision 187: the steering goals for the ramp the robot runs. A closed-loop ramp slew-limits
    every correction, so a 0.12 s rise and a 0.3 s settle are out of reach behind one: Black team at a
    0.25 s ramp (12-03) did 0.145-0.154 s at under 7% overshoot and settled in 0.395 s at best, and
    tuned for a rise it could not reach. With no ramp these are STEER_TARGETS unchanged."""
    r = max(0.0, ramp or 0.0)
    return dict(STEER_TARGETS, large_rise_s=round(STEER_TARGETS["large_rise_s"] + 0.15 * r, 3),
                settle_s=round(STEER_TARGETS["settle_s"] + 0.4 * r, 3))


SMALL_OS_DEG = 1.0   # decision 186: a small step's overshoot counts only past this many degrees
# Decision 400 (Black team's 12-05 logs): a settled wheel that rocks 1-3.5 deg from side to side goes
# "past" a 10 deg step by up to that much whenever a swing happens to follow the step. The same gains
# read 0%, 12% and 18% overshoot on runs seconds apart. A small step's overshoot counts only past this
# many times the pod's own rocking; the rocking itself is graded, as its own goal.
ROCK_OVERSHOOT = 1.5
ROCK_STEP_DEG = 0.35   # the absolute encoder's own step: a wheel can't be seen to sit stiller than this
# Decision 195 (Stuart 12-04): how far apart a settled pod's motor encoder and absolute encoder may be
# before it is flagged, per robot (slothtune.json "steerEncoderWarnDeg"). 1 deg by default: the two
# sensors' own resolution allows about 0.5 (a NEO 550's 42 counts through 46.42:1 is 0.185 deg at the
# wheel, a Through Bore V1's 10 bits 0.35), and Black team's gearing backlash is about 1.
ENCODER_WARN_DEG = 1.0


def mixed_pods(gains, names, loop="Steer"):
    """Decision 184: the pods (of ``names``) whose own PID for ``loop`` differs from the shared one,
    each with what differs, e.g. {"frontright": "kP 0.004685"}. A run where pods differ is not one
    run of the shared gains: Black team 12-03 recorded two at kP 0.006693 that only one pod ran."""
    out = {}
    for name in names:
        diff = [f"{k} {gains[f'Pod/{name}/{loop}/{k}']:.4g}" for k in ("kP", "kI", "kD", "IZone")
                if isinstance(gains.get(f"Pod/{name}/{loop}/{k}"), (int, float))
                and isinstance(gains.get(f"{loop}/{k}"), (int, float))
                and abs(gains[f"Pod/{name}/{loop}/{k}"] - gains[f"{loop}/{k}"]) > 1e-12]
        if diff:
            out[name] = ", ".join(diff)
    return out


def steer_backlash(t, sp, absolute, motor):
    """Decision 197 (Stuart 12-04: the NEO 550's gearing has backlash, "measure and calibrate it as part
    of tuning"): the module's steering backlash, degrees, from one steering run. The absolute encoder is
    on the shaft and the motor encoder on the motor side of the gearing, so once settled the gap between
    them differs by the slack depending on which way the wheel arrived: the median gap after steps from
    above, less the median after steps from below. Within one run, so a drift between the two (which
    moved up to 1.7 deg run to run on Black team) cancels. None with under two settled steps each way.
    Black team 12-03, 31 runs: about 0.45 deg on three pods, under the 0.35 deg absolute step on one."""
    up, dn, prev = [], [], None
    for a, b, r in A.segments(t, sp):
        if prev is not None and abs(r - prev) > 0.5:
            g = [A.wrap180(absolute[k] - motor[k]) for k in range(a + int(0.7 * (b - a)), b)
                 if A.finite(absolute[k]) and A.finite(motor[k])]
            if len(g) > 5:
                (up if r > prev else dn).append(A.median(g))
        prev = r
    if len(up) < 2 or len(dn) < 2:
        return None
    return round(abs(A.median(dn) - A.median(up)), 3)


def steer_hunting(t, sp, absolute, slack):
    """Decision 200 (B): whether a settled wheel rocks back and forth across its gear slack, the way a
    loop closed on the shaft's encoder does when kI or a high kP keeps pushing the motor from one side of
    the slack to the other. On the absolute encoder (the wheel), the second half of each step, its creep
    taken out: swings past a quarter of the slack on alternate sides, at least twice, half the slack or
    more from top to bottom. None without a slack to judge against; else {"steps", "of", "p2p"} or None."""
    if not slack or slack < 0.2:
        return None
    hunted, judged, p2ps = 0, 0, []
    thr = max(0.15, 0.25 * slack)
    for a, b, r in A.segments(t, sp)[1:]:
        ks = [k for k in range(a + int(0.5 * (b - a)), b) if A.finite(absolute[k])]
        if len(ks) < 10:
            continue
        judged += 1
        e = A.detrend([t[k] for k in ks], [absolute[k] - r for k in ks])
        p2p = max(e) - min(e)
        flips, last = 0, 0
        for x in e:
            if abs(x) < thr:
                continue
            s = 1 if x > 0 else -1
            if last and s != last:
                flips += 1
            last = s
        if flips >= 2 and p2p >= max(0.3, 0.5 * slack):
            hunted += 1
            p2ps.append(p2p)
    if judged and hunted >= max(2, judged // 3):
        return {"steps": hunted, "of": judged, "p2p": round(A.median(p2ps), 2)}
    return None


def holes_finding(modules):
    """Decision 406: one line for the steps left out of the score for a hole in their samples, or None."""
    left = max(((m.get("summary") or {}).get("all", {}).get("holes", 0) for m in modules.values()), default=0)
    if not left:
        return None
    worst = max((s.get("hole_s", 0.0) for m in modules.values() for s in m.get("steps") or []), default=0.0)
    return finding(
        "info", f"{left} step{'s' if left > 1 else ''} not judged: a hole in the samples (up to {U.duration(worst)})",
        "The laptop got no samples from the robot for that long: the Wi-Fi link, a full CAN bus or a robot "
        "loop that ran late. A step measured across a hole reads late or misses its peak, so it is left out "
        "of the score. One now and then is normal; holes in most runs mean the link needs looking at "
        "(Troubleshoot, the connection checks).", code="run.holes")


def steer_rest(t, sp, absolute):
    """Decision 400: how far a settled wheel moves from side to side, in degrees top to bottom: the
    second half of each step on the absolute encoder, its creep taken out, the median over the steps.
    A plain measurement with no yes or no in it (:func:`steer_hunting` decides whether it is hunting),
    so it reads the same from run to run. None with fewer than three steps to judge."""
    p2ps = []
    for a, b, r in A.segments(t, sp)[1:]:
        ks = [k for k in range(a + int(0.5 * (b - a)), b) if A.finite(absolute[k])]
        if len(ks) < 10:
            continue
        e = A.detrend([t[k] for k in ks], [absolute[k] - r for k in ks])
        p2ps.append(max(e) - min(e))
    return round(A.median(p2ps), 3) if len(p2ps) >= 3 else None


BACKLASH_RUNS = 10
_BACKLASH_CACHE = {}


def robot_backlash(robot):
    """Decision 200: a robot's measured gear slack, for the tuning advice and the Tuning tab.
    ``{"steer": {pod: deg}, "steer_runs": n, "drive_motor": {pod: deg}, "drive_wheel": {pod: deg}}``:
    steering, the median over its last BACKLASH_RUNS steering runs on the robot (one run is noisy);
    drive, its latest drive_backlash run on the floor. Cached until a new run is saved."""
    from . import runs   # runs never imports the advisor; a late import keeps it that way
    # Decision 416: this robot's finished slack runs, however many other runs were saved since.
    mine = runs.list_runs(60, robot=robot, test=("steer_step", "drive_backlash"),
                          where=lambda r: not r.get("practice") and r.get("outcome") == "DONE")
    key = (robot, mine[0]["file"] if mine else None)
    if key in _BACKLASH_CACHE:
        return _BACKLASH_CACHE[key]
    per, used = {}, 0
    for r in [r for r in mine if r.get("test") == "steer_step" and r.get("env") in ("BLOCKS", "FIELD")][:BACKLASH_RUNS]:
        try:
            d = runs.load(r["file"])
        except (OSError, ValueError):
            continue
        ch = d.get("channels") or {}
        got = False
        for i, name in enumerate((d.get("robot") or {}).get("modules") or []):
            sp, ab, mo = ch.get(f"m{i}.sp"), ch.get(f"m{i}.steer"), ch.get(f"m{i}.motor")
            if sp and ab and mo and ch.get("t"):
                v = steer_backlash(ch["t"], sp, ab, mo)
                if v is not None:
                    per.setdefault(name, []).append(v)
                    got = True
        used += got
    out = {"steer": {n: round(A.median(v), 2) for n, v in per.items()}, "steer_runs": used,
           "drive_motor": {}, "drive_wheel": {}}
    drive = next((r for r in mine if r.get("test") == "drive_backlash" and r.get("env") == "FIELD"), None)
    if drive:
        try:
            rep = drive_backlash_report(runs.load(drive["file"]))
            for n, m in (rep.get("modules") or {}).items():
                if m.get("motor_deg") is not None:
                    out["drive_motor"][n] = m["motor_deg"]
                out["drive_wheel"][n] = m["wheel_deg"]
            out["drive_run"] = drive["file"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    _BACKLASH_CACHE.clear()
    _BACKLASH_CACHE[key] = out
    return out


def backlash_suggestions(backlash):
    """Decision 197: the lines a measured backlash suggests, degrees. The warning just past the slack
    plus the two sensors' own resolution (about 0.5); auto-sync's deadband past the slack, in its 0.25
    steps, so it never resets on every change of direction."""
    worst = max((v for v in backlash.values() if v is not None), default=None)
    if worst is None:
        return None
    return {"encoder_warn_deg": math.ceil((worst + 0.5) * 10) / 10,
            "sync_deadband_deg": max(0.25, math.ceil((worst + 0.1) * 4) / 4)}


def _on_target_turn(y, ref):
    """``y`` (degrees) moved by whole turns onto the turn of ``ref``, sample by sample: the motor
    encoder's angle wraps differently from the absolute encoder's (-89 against 271 is the same)."""
    out = []
    for a, b in zip(y, ref):
        out.append(a + 360.0 * round((b - a) / 360.0) if A.finite(a) and A.finite(b) else a)
    return out


def steer_bracket(tried, probe):
    """(the highest kP below this run's that was too soft, why it was, the lowest kP above it that
    went past), from earlier probes at this run's kD, kI, ramp and surface. None where there is none."""
    kP = probe["kP"]
    same = [t for t in (tried or []) if t and t.get("env") == probe.get("env")
            and all(_same(t.get(k), probe.get(k)) for k in ("kD", "kI", "ramp"))]
    below = [(t["kP"], t["soft"]) for t in same if t.get("soft") and not t.get("over") and t["kP"] < kP]
    above = [t["kP"] for t in same if t.get("over") and t["kP"] > kP]
    lo, why = max(below) if below else (None, None)
    return lo, why, (min(above) if above else None)


def steer_rise_bound(tried, probe):
    """Whether big moves stay as slow however high kP goes at this ramp and surface: an earlier slow
    run, at least 30% lower in kP at any damping, took within 10% as long. Something else sets the
    pace then (the ramp, mostly), and raising kP only trades it for overshoot."""
    rise = probe.get("rise")
    if probe.get("soft") != "slow" or not rise:
        return False
    return any(t and t.get("soft") == "slow" and t.get("env") == probe.get("env")
               and _same(t.get("ramp"), probe.get("ramp")) and t.get("rise")
               and t["kP"] * 1.3 <= probe["kP"] and abs(t["rise"] - rise) <= 0.1 * rise
               for t in (tried or []))


def steer_report(result, gains=None, current_limit=STEER_CURRENT_LIMIT_DEFAULT, tried=None,
                 encoder_warn_deg=ENCODER_WARN_DEG, known_slack=None):
    """``tried``: earlier probes of this tune (each report's ``probe``), to bracket kP with.
    ``encoder_warn_deg``: the robot's line for its two steering encoders disagreeing (decision 195).
    ``known_slack``: the robot's measured slack per pod, degrees (robot_backlash; decision 200); this
    run's own measurement stands in where it has none."""
    ch = result["channels"]
    env = result.get("env", "")
    gains = gains or result.get("gains") or {}
    t = ch.get("t", [])
    vbus = A.mean(ch.get("vbus", [12.0])) or 12.0
    # The most a motor can be given: the battery, but never more than the 12 V the SPARKs are
    # compensated to. On a fresh 12.8 V battery a motor pinned at 12 V is flat out.
    u_cap = min(vbus, explain.compensation_volts(result.get("meta") or {}))
    mods = _modules_in(ch, "sp")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    report = {"test": "steer_step", "env": env, "practice": bool(result.get("practice")),
              "modules": {}, "findings": [], "targets": []}
    meta = result.get("meta") or {}
    # Decision 191 (Stuart 12-04, correcting 185): where the wheel ends up is graded on the absolute
    # encoder: it is on the module shaft, past the gearing, so it reads where the wheel points; the
    # NEO 550's hall sensor reads the motor side of the gearing's backlash (about 0.5 deg on Black team,
    # decision 197) and counts coarsely. How fast it gets there (rise) is timed on the motor
    # encoder when the robot steers on it: a value every 5 ms, where the absolute reaches the laptop
    # every 20-25 ms and 10-15 ms late, which blurs a 0.15 s rise. A run from before the robot said
    # which encoder it steers on (no key) is timed on the absolute too.
    on_motor = meta.get("steer_feedback_absolute") == 0.0 or (result.get("robot") or {}).get("steer_feedback") == "motor"
    # Decision 200 (B): a loop closed on the absolute encoder has the slack inside it, and can hunt across it.
    on_abs_loop = meta.get("steer_feedback_absolute") == 1.0 or (result.get("robot") or {}).get("steer_feedback") == "absolute"
    report["graded_on"] = "absolute encoder"
    report["timed_on"] = "absolute encoder"
    ramp = (gains.get("Steer/RampS", 0.0) or 0.0)
    T = steer_targets(ramp)   # decision 187

    worst = {"rise": 0.0, "os": 0.0, "settle": 0.0, "sse": 0.0, "osc": 0, "noise": 0.0,
             "sat": 0.0, "unsettled": 0, "asym": 0.0, "steps": 0, "disagree": 0.0,
             "os_large": 0.0, "os_small": 0.0, "large_seen": False, "small_seen": False, "biggest": 0.0}
    rocks = {}
    level = LV.of(result)
    report["level"] = level
    for i in mods:
        sp, y = ch[f"m{i}.sp"], ch[f"m{i}.steer"]
        # Decision 233 (Black team 12-05): a setpoint counted a whole turn away from the angle (359.8 to
        # 369.8 for a wheel reading 0.4 to 9.6) read as a 369 deg step never finished: "frontleft:
        # steering barely moved" for a pod that turned like the others. Brought into the angle's turn.
        k = next((round((s - a) / 360.0) for s, a in zip(sp, y) if A.finite(s) and A.finite(a)), 0)
        if k:
            sp = [s - 360.0 * k if A.finite(s) else s for s in sp]
        absolute = y
        volts = ch.get(f"m{i}.volts")
        amps = ch.get(f"m{i}.amps")
        steps = A.analyze_steps(t, sp, y, volts, tol_abs=1.0, u_max=u_cap, amps=amps,
                                amp_limit=current_limit)
        summ = A.summarize_steps(steps)
        timing = summ
        if on_motor and ch.get(f"m{i}.motor") and env != "SIM":   # decision 637: the simulator never turns the motor's encoder
            ym = _on_target_turn(ch[f"m{i}.motor"], [a if A.finite(a) else b for a, b in zip(absolute, sp)])
            timing = A.summarize_steps(A.analyze_steps(t, sp, ym, volts, tol_abs=1.0, u_max=u_cap, amps=amps,
                                                       amp_limit=current_limit))
            report["timed_on"] = "motor encoder"
        name = names[i]
        moved = max((abs(s["peak_progress"]) for s in steps), default=0.0)
        runaway = any(s["peak_progress"] < -0.5 for s in steps)
        motor = ch.get(f"m{i}.motor")
        disagree = 0.0
        if motor and env != "SIM":  # simulated encoders are not two physical sensors
            # Only where the module has settled: mid-move the two sensors legitimately differ
            # (different update rates, backlash taking up), which says nothing about drift.
            settled = []
            for a0, b0, _ in A.segments(t, sp):
                tail = range(a0 + int(0.7 * (b0 - a0)), b0)
                settled += [abs(A.wrap180(absolute[k] - motor[k])) for k in tail
                            if A.finite(absolute[k]) and A.finite(motor[k])]
            disagree = A.median(settled) if settled else 0.0
        report["modules"][name] = {
            "steps": steps, "summary": summ, "asymmetry": A.direction_asymmetry(summ),
            "moved": moved, "runaway": runaway, "motor_vs_absolute_deg": disagree,
            "backlash_deg": steer_backlash(t, sp, absolute, motor) if motor and env != "SIM" else None,
        }
        # Decision 200: the robot's measured slack for this pod (this run's where it has none), and
        # whether the wheel hunts across it.
        slack = (known_slack or {}).get(name)
        if slack is None:
            slack = report["modules"][name]["backlash_deg"]
        report["modules"][name]["slack_deg"] = slack
        report["modules"][name]["hunting"] = steer_hunting(t, sp, absolute, slack) if env != "SIM" else None
        report["modules"][name]["rest_p2p_deg"] = steer_rest(t, sp, absolute) if env != "SIM" else None
        if runaway:
            report["findings"].append(finding(
                "error", f"{name}: steering runs away from its setpoint",
                "The module turned the opposite way to the command and kept going. That is positive "
                "feedback: the steering motor and the sensor it is controlled by disagree about which "
                "way is positive. No gain fixes it.",
                {"type": "troubleshoot", "symptom": "pod_wrong_direction"}, code="steer.runaway", part=name))
        # No step at all (a run stopped inside its settle phase) says nothing about the module: "barely
        # moved" there blamed a CAN ID for a setpoint that never changed.
        if steps and moved < 0.2 and not runaway:
            report["findings"].append(finding(
                "error", f"{name}: steering barely moved",
                "The setpoint changed but the angle did not follow. Usually a CAN ID, an unplugged "
                "encoder, a breaker, or kP so small the motor cannot overcome friction.",
                {"type": "troubleshoot", "symptom": "pod_not_moving"}, code="steer.barely_moved", part=name))
        L, S = summ.get("large", {}), summ.get("small", {})
        worst["large_seen"] = worst["large_seen"] or bool(L)
        worst["small_seen"] = worst["small_seen"] or bool(S)
        worst["biggest"] = max([worst["biggest"]] + [abs(s.get("size") or 0) for s in steps])
        worst["rise"] = _worse(worst["rise"], (timing.get("large") or L).get("rise_time"))
        # Decision 186: a small step's overshoot counts past SMALL_OS_DEG degrees. 15-23% of a 10 deg
        # step was 1.5-2 deg, all of it from kI, while every 45 and 90 deg step stayed under 5%.
        os_large = (L.get("overshoot_pct", 0) or 0) if L else 0.0
        rock = report["modules"][name].get("rest_p2p_deg") or 0.0   # decision 400
        if (env != "SIM" and not result.get("practice") and report["modules"][name].get("slack_deg")
                and report["modules"][name].get("rest_p2p_deg") is not None):
            rocks[name] = rock
        os_small = (S.get("overshoot_pct", 0) or 0) if S else 0.0
        if S and L:
            # Counted by how far it goes past what the wheel does anyway: nothing up to the allowance,
            # nearly all of it well past. A yes or no at the line scored 0% and 26% for the same gains.
            allow = max(SMALL_OS_DEG, ROCK_OVERSHOOT * rock)
            past = (S.get("overshoot_abs", 0) or 0) - allow
            os_small = round(os_small * past / (past + allow), 3) if past > 0 else 0.0
        worst["os_large"] = max(worst["os_large"], os_large)
        worst["os_small"] = max(worst["os_small"], os_small)
        worst["os"] = max(worst["os"], os_large, os_small)
        worst["settle"] = _worse(worst["settle"], L.get("settling_time"))
        worst["sse"] = _worse(worst["sse"], S.get("steady_state_error"))
        worst["osc"] = max(worst["osc"], summ["all"].get("oscillations", 0) or 0)
        worst["noise"] = max(worst["noise"], summ["all"].get("steady_state_noise", 0) or 0)
        worst["sat"] = max(worst["sat"], L.get("saturation", 0) or 0)
        worst["unsettled"] += summ["all"].get("unsettled", 0) or 0
        worst["steps"] += summ["all"].get("count", 0) or 0
        worst["asym"] = max(worst["asym"], report["modules"][name]["asymmetry"])
        worst["disagree"] = max(worst["disagree"], disagree)

    def nz(x):
        return x if A.finite(x) else float("inf")

    holes = holes_finding(report["modules"])   # decision 406
    if holes:
        report["findings"].append(holes)
    # Decision 200 (A): no loop gets a wheel nearer its target than half its gear slack (where it rests
    # depends on which way it came), plus half the absolute encoder's 0.35 deg step. The small-step goal
    # never asks for less, so no advice raises kP or kI chasing what the gearing leaves.
    slacks = [m["slack_deg"] for m in report["modules"].values() if m.get("slack_deg") is not None]
    slack_floor = round(max(slacks) / 2 + 0.2, 2) if slacks else 0.0
    report["slack_floor_deg"] = slack_floor
    goal_raised = slack_floor > T["small_sse_deg"]
    if goal_raised:
        T = dict(T, small_sse_deg=slack_floor)
    # Decision 269: the goals this level judges. A big move's goals stretch with a swing past 90 deg (the
    # module turns at its top speed for longer); a goal this level should have measured and didn't is
    # "never", not "0 ms, met".
    skip = LEVEL_SKIPS["steer_step"].get(level, ())
    if level == LV.FLAT_OUT and worst["biggest"] > STEER_FLAT_OUT_REF_DEG:
        stretch = min(worst["biggest"], 180.0) / STEER_FLAT_OUT_REF_DEG
        T = dict(T, large_rise_s=round(T["large_rise_s"] * stretch, 3), settle_s=round(T["settle_s"] * stretch, 3))
    if worst["steps"] and not worst["large_seen"] and "rise" not in skip:
        worst["rise"] = worst["settle"] = float("inf")
    if worst["steps"] and not worst["small_seen"] and "sse" not in skip:
        worst["sse"] = float("inf")
    goals = [
        ("rise", _grade("large-step rise time, 45-90°" if level != LV.FLAT_OUT else "big-swing rise time",
                        nz(worst["rise"]), T["large_rise_s"], unit="s"), min(nz(worst["rise"]), 1.0) / T["large_rise_s"]),
        ("os", _grade("overshoot (%)", worst["os"], T["overshoot_pct"]), worst["os"] / 10.0),
        ("settle", _grade("settling time", nz(worst["settle"]), T["settle_s"], unit="s"),
         min(nz(worst["settle"]), 1.0) / T["settle_s"]),
        ("sse", _grade("small-step error (deg)", nz(worst["sse"]), T["small_sse_deg"]),
         min(nz(worst["sse"]), 10.0) / T["small_sse_deg"]),
        ("noise", _grade("jitter when settled (deg)", worst["noise"], T["noise_deg"]), 0.0),
    ]
    # Decision 400: rocking once settled, on a real robot whose gear slack is known. Its goal is the
    # slack plus the encoder's step (a wheel rests anywhere in its slack); the typical pod is graded,
    # so one pod's bad moment doesn't swing the cost, and the finding names the worst.
    worst["rock"] = round(A.median(list(rocks.values())), 2) if rocks else 0.0
    rock_goal = round(max(1.0, max(slacks) + ROCK_STEP_DEG), 2) if slacks else 1.0
    report["rocking"] = {"goal_deg": rock_goal, "pods": rocks} if rocks else None
    if rocks:
        goals.append(("rock", _grade("rocking when settled (deg)", worst["rock"], rock_goal), worst["rock"] / rock_goal))
    report["targets"] = [g for k, g, _ in goals if k not in skip]
    unsettled_frac = worst["unsettled"] / max(1, worst["steps"])
    report["cost"] = round(
        sum(c for k, _, c in goals if k not in skip)
        + 2.0 * max(0, worst["osc"] - 1)
        + 3.0 * unsettled_frac, 3)
    report["worst"] = worst

    if worst["steps"] == 0:
        if not report["findings"]:
            return no_data_report(dict(result, message="No step could be analyzed: the setpoint "
                                       "never changed or the angle never moved."))
        report["targets"], report["cost"] = [], None  # nothing measured, so nothing is met
    if any(f["level"] == "error" for f in report["findings"]):
        report["summary"] = "Steering has a fault to fix before any tuning."
        _practice_note(result, report)
        return _finish(report)

    kP = gains.get("Steer/kP", float("nan"))
    kI = gains.get("Steer/kI", 0.0) or 0.0
    kD = gains.get("Steer/kD", 0.0) or 0.0
    ramp = gains.get("Steer/RampS", 0.0) or 0.0
    have_gains = A.finite(kP)
    F = report["findings"]

    # Decision 184: pods on different gains make this no single run of the gains it shows. Say so, offer
    # to put every pod on the shared ones, and give no advice from it and no probe for the kP bracket.
    mixed = mixed_pods(gains, [names[i] for i in mods], "Steer")
    if mixed:
        report["mixed"] = mixed
        shared = {k: gains[f"Steer/{k}"] for k in ("kP", "kI", "kD", "IZone") if isinstance(gains.get(f"Steer/{k}"), (int, float))}
        F.append(finding(
            "warn", "The pods ran different steering gains",
            "Not one run of the gains shown: " + "; ".join(f"{n} ran {d}" for n, d in mixed.items())
            + ". Its numbers can't say what the shared gains do, so no advice comes from it and the auto-tuner "
            "doesn't learn from it. Put every pod on the shared gains (this does it) and run again, or judge "
            "each pod on its own under Each pod.",
            gains_action(**{f"Steer__{k}": v for k, v in shared.items()}), code="steer.pods_differ"))
        have_gains = False

    if env == "SIM":
        F.append(finding(
            "info", "Simulation: gains have no effect here",
            "YAGSL drives simulated modules with its own controller, so this run proves the test "
            "and the tools work: there is nothing here to change or save. To see what each gain does, use the "
            "practice pod. On the robot, tune on blocks first, then on the floor.", code="steer.sim_no_effect"))
    if env == "BLOCKS":
        F.append(finding(
            "info", "On blocks: confirm on the floor before keeping these",
            "Carpet scrub loads the steering several times harder than air. Gains that look perfect "
            "on blocks usually leave the wheel short of its target on the floor. Finish this step "
            "with the robot on the floor (it does not drive, the wheels only turn in place).", code="steer.on_blocks"))

    floor = env in ("FIELD", "") or result.get("practice_surface") == "floor"
    sse_limit = max(T["small_sse_deg"] if floor else 0.5, slack_floor)   # decision 200 (A)
    if goal_raised:
        F.append(finding(
            "info", f"Small-step goal {slack_floor:.2f}°: the gear slack allows no better",
            f"The steering gearing has up to {max(slacks):.2f}° of slack, so a wheel rests up to half of it off "
            "its target depending on which way it came, and the absolute encoder reads in 0.35° steps. No gain "
            "removes that, so the goal and the advice stop there.", code="steer.slack_floor"))
    # Decision 200 (B): a loop on the absolute encoder rocking across the slack.
    # Decision 400: and a loop on the motor's encoder whose wheels rock past the goal (the integral
    # term and friction do it there). Before, only a loop on the absolute encoder was told.
    hunt = ({n: m["hunting"] for n, m in report["modules"].items() if m.get("hunting")}
            if on_abs_loop or worst["rock"] > rock_goal else {})
    if hunt:
        report["hunting"] = hunt
    over = worst["os"] > T["overshoot_pct"] or worst["osc"] >= 1
    slow = nz(worst["rise"]) > T["large_rise_s"] and worst["sat"] < 0.5
    soft = None if over else "short" if nz(worst["sse"]) > sse_limit else "slow" if slow else None
    probe = ({"kP": kP, "kD": kD, "kI": kI, "ramp": ramp, "env": "floor" if floor else "blocks",
              "over": bool(over), "soft": soft, "rise": worst["rise"] if A.finite(worst["rise"]) else None}
             if have_gains else None)
    report["probe"] = probe
    lo, lo_why, hi = steer_bracket(tried, probe) if probe else (None, None, None)
    # kP can't go up without reaching one that went past, or down without one that stopped short.
    shut_above = hi is not None and kP > 0 and (hi - kP) / kP <= BRACKET_CLOSED
    shut_below = lo is not None and lo > 0 and (kP - lo) / lo <= BRACKET_CLOSED
    if have_gains and abs(ramp - revspecs.STEER_RAMP_S) <= 0.02 and nz(worst["rise"]) > T["large_rise_s"]:
        F.append(finding(
            "info", f"The {ramp:.2f} s steering ramp is part of this lag",
            "It is what steadied our robots' steering (lower jittered), the best found so far, not a "
            "rule. The goals allow for it (rise under "
            f"{U.duration(T['large_rise_s'])}, settle under {U.duration(T['settle_s'])}). With these gains a lower "
            "ramp may hold steady and line up faster: try it live, watch for jitter, and keep it only if the "
            "wheels stay steady.", code="steer.ramp_lag"))

    team_ramp = revspecs.STEER_RAMP_S
    if have_gains and hunt:
        # Decision 200 (B): first, because it also reads as overshoot, ringing and jitter, whose own
        # advice (halve kD, lower kP for the wrong reason) would not reach it.
        worst_hunt = max(hunt.items(), key=lambda kv: kv[1]["p2p"])
        F.append(finding(
            "warn", f"Hunts across the gear slack: {', '.join(hunt)}",
            f"Settled, the wheel rocks back and forth about {worst_hunt[1]['p2p']:.1f}° (in {worst_hunt[1]['steps']} of "
            f"{worst_hunt[1]['of']} steps on {worst_hunt[0]}): "
            + ("with the steering loop on the absolute encoder the slack is inside the loop, and " if on_abs_loop else
               "the loop is on the motor's encoder, so the motor itself is being pushed back and forth, and ")
            + ("the integral term winds up while the motor crosses the slack, then carries it through. Halve kI."
               if kI > 0 and on_abs_loop else
               "the integral term is what does it: it builds while friction holds the wheel a hair off, breaks it "
               "loose, and carries it past. Halve kI. (This is also what reads as overshoot on small steps: the "
               "same gains can show none on one run and 15% on the next.)" if kI > 0 else
               "kP pushes the motor across the slack every time the wheel is a hair off. Lower kP 20%.")
            + " (A SPARK can also be told to leave errors under half the slack alone, REVLib's allowed closed-loop "
            "error; Sloth Tune doesn't set it yet.)",
            gains_action(Steer__kI=kI * 0.5) if kI > 0 else gains_action(Steer__kP=kP * 0.8), code="steer.hunts", part=hunt))
    elif have_gains and ramp > team_ramp + 0.02 and (worst["os"] > 5 or worst["osc"] >= 1
                                                     or nz(worst["rise"]) > T["large_rise_s"]):
        F.append(finding(
            "warn", f"Steering ramp rate is {ramp:.2f} s: take it to {team_ramp:g}",
            "YAGSL applies the ramp rate to the closed loop too, so every steering correction is "
            "slew-limited. That is added lag in a position loop: it slows the response and, with any "
            f"real kP, makes it overshoot. Our robots run {team_ramp:g} s, the steadiest found so far "
            "(lower jittered). Change only this, then run the same test again.",
            gains_action(Steer__RampS=team_ramp), code="steer.ramp_rate"))
    elif (have_gains and kI > 0 and worst["os_small"] > T["overshoot_pct"]
          and worst["os_large"] <= T["overshoot_pct"] and worst["osc"] < 2):
        # Decision 186 (Black team 12-03): kI alone took overshoot from 3.8% to 16.9%, all of it on the
        # 10 deg steps; the advice said lower kP, and big moves only got slower.
        F.append(finding(
            "warn", f"Overshoots {worst['os_small']:.0f}% on small steps only: the integral term",
            "Big moves arrive cleanly and only the small corrections go past: that is kI, building up "
            "while the wheel closes the last few degrees (inside IZone) and carrying it through. Halve kI; "
            "lowering kP would only make the big moves slower.",
            gains_action(Steer__kI=kI * 0.5), code="steer.overshoot_small"))
    elif worst["osc"] >= 2 or worst["os"] > 15:
        if have_gains and kD < 3 * kP:
            new_kd = min(2.0, max(kP * 5, kD * 2 if kD > 0 else kP * 5))
            F.append(finding(
                "warn", f"Rings or overshoots {worst['os']:.0f}%: add damping",
                "The module swings past its target and back. kD pushes back in proportion to how "
                "fast the error is closing, which brakes the module as it arrives. On a SPARK, kD is "
                f"per 1 ms step, so kD = kP x 5 means 'look 5 ms ahead'. Try kD {new_kd:.4g}.",
                gains_action(Steer__kD=new_kd), code="steer.rings"))
        elif have_gains and shut_below:
            integral = lo_why == "short" and kI == 0
            F.append(finding(
                "warn", f"No kP between {lo:.4g} and {kP:.4g} does both: back to {lo:.4g}"
                + (" with a little integral" if integral else ""),
                f"At kP {lo:.4g} it {SOFT_WORDS[lo_why]}; at {kP:.4g} it rings even with this damping, and "
                "there is nothing left between them. Go back to the steady one"
                + (", and let a small integral term, limited to the last few degrees by IZone, finish "
                   "small moves." if integral else ": that is as quick as steering gets at this ramp and damping."),
                gains_action(Steer__kP=lo, Steer__kI=min(0.01, lo / 100), Steer__IZone=3.0) if integral
                else gains_action(Steer__kP=lo), code="steer.kp_window"))
        elif have_gains:
            new_kp = _clamp_ratio(kP * 0.7, kP)
            halfway = lo is not None and new_kp <= lo
            F.append(finding(
                "warn", "Still ringing with damping: lower kP" + (" halfway" if halfway else ""),
                "kD is already several times kP and it still rings, so the loop is simply too "
                "aggressive for the delay in it. "
                + (f"At kP {lo:.4g} it {SOFT_WORDS[lo_why]}, so go halfway: {(kP + lo) / 2:.4g}."
                   if halfway else "Back kP off by 30%."),
                gains_action(Steer__kP=(kP + lo) / 2 if halfway else new_kp), code="steer.rings_damped"))
    elif worst["os"] > T["overshoot_pct"] and have_gains:
        new_kd = max(kD, kP * 3) if kD < kP * 3 else kD * 1.5
        F.append(finding(
            "warn", f"Overshoots {worst['os']:.0f}%",
            "A little past and back. More kD will catch it at the end of the move without slowing "
            "the start much.", gains_action(Steer__kD=min(2.0, new_kd)), code="steer.overshoot"))
    elif nz(worst["sse"]) > sse_limit or unsettled_frac > 0.25:
        if have_gains:
            if worst["os"] < 3 and not shut_above:
                new_kp = _clamp_ratio(kP * 1.5, kP)
                halfway = hi is not None and new_kp >= hi
                new_kp = (kP + hi) / 2 if halfway else new_kp
                # Sideways drift over 10 ft of driving, inches: 120 in times the tangent.
                lateral = math.tan(math.radians(min(nz(worst["sse"]), 20))) * 120
                F.append(finding(
                    "warn", f"Small corrections stop {worst['sse']:.1f}° short",
                    "Friction (carpet scrub, mostly) holds the wheel until the error is big enough "
                    "for kP to push through it. Every degree of steering error is about "
                    f"{math.tan(math.radians(1)) * 120:.1f} in of sideways drift per 10 ft driven, "
                    f"so this one is about {lateral:.1f} in per 10 ft. "
                    + (f"kP {hi:.4g} went past earlier, so go halfway: {new_kp:.4g}." if halfway
                       else "Raise kP 50%."),
                    gains_action(Steer__kP=new_kp), code="steer.stops_short"))
            elif kI == 0:
                F.append(finding(
                    "warn", "Friction leaves an error and kP cannot go higher without overshoot",
                    (f"kP {hi:.4g} already went past. " if shut_above else "")
                    + "Add a small integral term, limited to the last few degrees by IZone so it cannot "
                    "wind up during big moves. kI = kP / 100 per ms with a 3 degree IZone is a safe "
                    "start.", gains_action(Steer__kI=min(0.01, kP / 100), Steer__IZone=3.0), code="steer.friction_error"))
    elif nz(worst["rise"]) > T["large_rise_s"]:
        if worst["sat"] >= 0.5:
            F.append(finding(
                "info", f"Big moves take {U.duration(worst['rise'])}, but the motor is already "
                "giving everything",
                f"The steering motor sat at its {current_limit:.0f} A limit or full voltage for "
                f"{worst['sat'] * 100:.0f}% of the move, so a higher kP cannot make it faster. "
                f"A steering NEO 550 is held to a low limit ({current_limit:.0f} A here) because it has the least "
                "heat capacity of any motor on the robot, so this is as fast as the hardware allows. What still helps: "
                "less steering friction (worn tread scrubbing, a tight bearing), and later a motion "
                "profile that plans each move instead of slamming into it.", code="steer.slow_saturated"))
        elif have_gains and steer_rise_bound(tried, probe):
            F.append(finding(
                "info", f"Big moves take {U.duration(worst['rise'])} however high kP goes",
                "An earlier run with kP 30% lower took about as long, so something other than kP sets "
                f"the pace: at a {ramp:.2f} s steering ramp, mostly the ramp. More kP would only trade it "
                "for overshoot, so this is as quick as steering gets here.", code="steer.slow_any_kp"))
        elif have_gains and not shut_above:
            new_kp = _clamp_ratio(kP * 1.4, kP)
            halfway = hi is not None and new_kp >= hi
            F.append(finding(
                "warn", f"Big moves are slow ({U.duration(worst['rise']) if A.finite(worst['rise']) else 'never finished'}) with no overshoot",
                "There is room to be more aggressive: no overshoot and the motor is not working "
                "flat out. " + (f"kP {hi:.4g} went past earlier, so go halfway: {(kP + hi) / 2:.4g}."
                                if halfway else "Raise kP 40%."),
                gains_action(Steer__kP=(kP + hi) / 2 if halfway else new_kp), code="steer.slow"))

    F.extend(steer_ratio_findings(result))
    if worst["asym"] > 0.3:
        F.append(finding(
            "warn", f"Turns {worst['asym'] * 100:.0f}% faster one way than the other",
            "Gains are symmetric, so a direction-dependent response is mechanical: a rubbing belt or "
            "gear, a tight bearing, or a wire dragging. Fix the mechanism, not the gains.",
            {"type": "troubleshoot", "symptom": "pod_slow"}, code="steer.asymmetric"))
    if worst["noise"] > T["noise_deg"] and not hunt:   # hunting is said above, with its own advice
        F.append(finding(
            "warn", f"Jitters {worst['noise']:.2f}° once settled",
            "A settled module should sit still. Jitter comes from too much kD amplifying encoder "
            "noise, from backlash with high kP, or from a loose encoder magnet.",
            gains_action(Steer__kD=kD * 0.5) if have_gains and kD > 0 else
            {"type": "troubleshoot", "symptom": "pod_oscillates"}, code="steer.jitter"))
    report["encoder_warn_deg"] = encoder_warn_deg
    # Decision 197: each pod's steering backlash, and the lines it suggests.
    backlash = {n: m.get("backlash_deg") for n, m in report["modules"].items() if m.get("backlash_deg") is not None}
    if backlash:
        report["backlash"] = backlash
        report["backlash_suggest"] = backlash_suggestions(backlash)
        s = report["backlash_suggest"]
        F.append(finding(
            "info", "Steering backlash: " + ", ".join(f"{n} {v:.2f}°" for n, v in backlash.items()),
            "The slack in each steering gearbox, measured in this run: how far the motor side and the wheel side "
            "settle apart depending on which way the wheel arrived. Under about 0.35° is the absolute encoder's "
            f"own step. It suggests warning past {s['encoder_warn_deg']}° (the slack plus the sensors' own "
            f"resolution) and an auto-sync deadband of {s['sync_deadband_deg']}° (past the slack, so it doesn't "
            "reset on every change of direction): Use these, under the steering gains.", code="steer.backlash"))
    if worst["disagree"] > encoder_warn_deg:   # decisions 194-195: the robot's line, 1 deg by default (was 1.5)
        F.append(finding(
            "info", f"Motor encoder and absolute encoder differ by {worst['disagree']:.1f}°",
            "Steering is controlled by one sensor and measured by the other. A gap this size is "
            "gear backlash or the motor encoder drifting since boot; it shows up as a module that "
            "is 'aligned' by one sensor and not the other. Encoder auto-sync takes out the drift: it "
            "copies the absolute angle in again whenever the module is still.", {"type": "troubleshoot", "symptom": "pod_drifts"}, code="steer.encoders_differ"))

    met = sum(t["met"] for t in report["targets"])
    if not any(f["level"] in ("warn", "error") for f in F):
        all_met = met == len(report["targets"])
        if not all_met:
            report["limited"] = True  # nothing left to tune: the Guide counts it done
        F.append(finding(
            "ok", "Steering meets every goal" if all_met else "Steering is as good as its limits allow",
            "Save these gains so they survive a restart. Then run it once more on the floor if this "
            "was on blocks.", {"type": "save", "what": "steer_pid"}, code="steer.ok"))
    rise = f"{U.duration(worst['rise'])}" if A.finite(worst["rise"]) else "never finished"
    sse = f"{worst['sse']:.2f}°" if A.finite(worst["sse"]) else "never settled"
    report["summary"] = (f"Steering: {met} of {len(report['targets'])} goals met; large-step rise "
                         f"{rise}, overshoot {worst['os']:.0f}%, small-step error {sse}.")
    _sim_only(report)
    _practice_note(result, report)
    return _finish(report)


# ============================================================================ drive velocity


# The config check's line for an aggressive drive loop (yagslcfg: drive_p_hot).
HOT_DRIVE_P = 2.0
HOT_DRIVE_D = 0.05


def _nominal_kv(kind, gear, wheel_d_in):
    """12 V over the module's free speed: the kV a free wheel on this motor and gearing needs."""
    m = revspecs.MOTORS.get(kind)
    if not (m and gear and wheel_d_in):
        return float("nan")
    return 12.0 / (m["free_rpm"] / 60.0 / gear * math.pi * wheel_d_in * 0.0254)


def drive_backlash_report(result, wheel_d_in=None, drive_gear=None):
    """Decision 198 (Stuart 12-04): each drive gearbox's backlash from a drive_backlash run on the floor
    (DriveBacklashProcedure). Each push stops the motor against the loaded wheel; the distance between
    where it settles pushing one way and pushing the other is the slack. In tread millimeters, degrees
    at the wheel and degrees at the motor."""
    ch = result.get("channels") or {}
    meta = result.get("meta") or {}
    phase = ch.get("phase") or []
    d_m = (wheel_d_in or 3.0) * 0.0254
    gear = meta.get("drive_gear_ratio") or drive_gear or float("nan")
    mods = _modules_in(ch, "pos")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    report = {"test": "drive_backlash", "env": result.get("env", ""), "practice": bool(result.get("practice")),
              "modules": {}, "findings": [], "targets": []}
    F = report["findings"]
    segs, i = [], 0
    while i < len(phase):
        j = i
        while j < len(phase) and phase[j] == phase[i]:
            j += 1
        if A.finite(phase[i]) and phase[i] != 0:
            segs.append((i, j))
        i = j
    for i in mods:
        pos = ch[f"m{i}.pos"]
        ends = []
        for a, b in segs:
            tail = [pos[k] for k in range(a + int(0.6 * (b - a)), b) if A.finite(pos[k])]
            if len(tail) >= 3:
                ends.append(A.median(tail))
        gaps = [abs(q - p) for p, q in zip(ends, ends[1:])]
        if len(gaps) < 2:
            continue
        slack = A.median(gaps)
        wheel_deg = slack / (math.pi * d_m) * 360.0
        report["modules"][names[i]] = {"slack_mm": round(slack * 1000, 3), "wheel_deg": round(wheel_deg, 3),
                                       "motor_deg": round(wheel_deg * gear, 2) if A.finite(gear) else None,
                                       "spread_mm": round((max(gaps) - min(gaps)) * 1000, 3)}
    M = report["modules"]
    if not M:
        return no_data_report(dict(result, message="No push could be measured: the run has fewer than two pushes "
                                                   "each way."))
    volts = meta.get("push_volts")
    report["backlash"] = {n: m["wheel_deg"] for n, m in M.items()}
    sim = result.get("env") == "SIM"
    if sim:
        F.append(finding("info", "Simulation: no gear slack here",
                         "The simulator's gearboxes have no backlash, so this run checks the push sequence only. "
                         "Measure it on the robot, on the floor.", code="dbacklash.sim"))
    still = [] if sim else [n for n, m in M.items() if m["slack_mm"] < 0.05]
    rolled = [] if sim else [n for n, m in M.items() if m["slack_mm"] > 15]
    if still:
        push = f"A {volts:g} V push" if isinstance(volts, (int, float)) else "The push"
        F.append(finding("warn", f"{', '.join(still)}: the motor didn't turn",
                         push + " wasn't enough to turn that gearbox at all, so its slack wasn't found. Run it again "
                         "with a little more push (Push volts, under the gains), still too little to move the robot.", code="dbacklash.no_turn", part=still))
    if rolled:
        F.append(finding("warn", f"{', '.join(rolled)}: turned far more than gear slack",
                         "Over 15 mm at the tread is the wheel itself turning: slipping on the floor, or the robot "
                         "shifting. Run it again with less push, on carpet that grips.", code="dbacklash.rolled", part=rolled))
    tread = ", ".join(f"{n} {m['slack_mm']:.2f} mm" for n, m in M.items())
    at_motor = ", ".join(f"{n} {m['motor_deg']:.0f}°" for n, m in M.items() if m["motor_deg"] is not None)
    F.append(finding(
        "info", "Drive backlash: " + ", ".join(f"{n} {m['wheel_deg']:.2f}° at the wheel" for n, m in M.items()),
        "The slack in each drive gearbox: how far the motor turns between pushing one way and the other before "
        f"it meets the loaded wheel. At the tread that is {tread}" + (f"; at the motor {at_motor}" if at_motor else "")
        + ". It shows in the speed loop as a dead spot whenever a wheel changes from driving to braking, and in "
        "odometry as distance that never reached the floor.", code="dbacklash.measured"))
    report["summary"] = "Drive backlash at the wheel: " + ", ".join(f"{n} {m['wheel_deg']:.2f}°" for n, m in M.items()) + "."
    return _finish(report)


def turned_around(result, mods, names):
    """Decision 188: the modules a drive run found pointing more than 90 deg from the angle it asked
    for (meta angle_deg): YAGSL turned them around and drives them backward, so their speed is the
    command's opposite on purpose (Black team 12-03: front right and back left at 178-180 deg, flagged
    "turns the opposite way" though they tracked -0.25 m/s exactly)."""
    ch = result.get("channels") or {}
    want = (result.get("meta") or {}).get("angle_deg")
    if not isinstance(want, (int, float)) or result.get("practice"):
        return []
    out = []
    for i in mods:
        angles = [a for a in ch.get(f"m{i}.steer") or [] if A.finite(a)]
        if angles and abs(A.wrap180(A.median(angles) - want)) > 90:
            out.append(names[i])
    return out


def slack_crossing_steps(steps):
    """Decision 200 (C): the steps where the motor's push reverses (from speeding up to slowing down, or
    back), which is where a drive motor crosses its gearbox's slack before it can act on the wheel: a
    jump and a dip in its own speed reading that are the gearing, not the loop."""
    out = []
    for k, s in enumerate(steps):
        if k and (s["size"] > 0) != (steps[k - 1]["size"] > 0):
            out.append(s)
    return out


def drive_chatter(t, sp, v):
    """Decision 200 (C): a wheel told to stop that keeps flipping direction: the speed loop knocking the
    motor back and forth across the gear slack. The number of flips past 0.03 m/s once a stop has had
    0.3 s to settle, in the run's worst stop."""
    worst = 0
    for a, b, r in A.segments(t, sp):
        if abs(r) > 0.01:
            continue
        flips, last = 0, 0
        for k in range(a, b):
            if t[k] - t[a] < 0.3 or not A.finite(v[k]) or abs(v[k]) < 0.03:
                continue
            s = 1 if v[k] > 0 else -1
            if last and s != last:
                flips += 1
            last = s
        worst = max(worst, flips)
    return worst


def ramp_bound(t, sp, volts, ramp, dead_t, bus=12.0):
    """Decision 655: True when the ramp alone sets how soon a wheel answers every step of a run. Each step
    ends on a voltage further from the last step's than the ramp lets through in the delay measured, so
    until then the output climbs at the ramp's own rate whatever the PID asks for on top: no kP, kI or
    kD shortens it. (Flat out it is; a gentle step asks for less than the ramp gives, so there it isn't.)"""
    if not (ramp and ramp > 0 and A.finite(dead_t)) or not volts or len(volts) != len(sp):
        return False
    can = bus / ramp * dead_t
    last, asked = 0.0, []
    for a, b, _ in A.segments(t, sp)[1:]:
        tail = [x for x in volts[a + int(0.6 * (b - a)):b] if A.finite(x)]
        if not tail:
            return False
        now = A.mean(tail)
        asked.append(abs(now - last))
        last = now
    return bool(asked) and min(asked) >= can


def held_scatter(tt, tail):
    """A step's tail (its last 40%): ``(scatter, moving)``. ``moving`` says the wheel was still changing
    speed over it. ``scatter`` is its speed's spread: over the whole tail when it held a speed (as
    always), else around the trend of its second half when that half holds one, else None.

    Decision 654: jitter is the scatter around a held speed, not a wheel still getting to its speed (as
    steering's jitter isn't a module still creeping, decision 186). Flat out on the floor a wheel
    carrying the robot is still gaining speed when its 0.8 s step ends: that climb read as 1.1 ft/s of
    "jitter" against a goal of 0.13, which no gain could change. A tail counts as changing when its
    first and last quarters differ by more than twice the jitter goal, and by more than chance allows
    given the scatter inside each quarter (so a real buzz, whose quarters differ by luck, stays graded).
    """
    def changing(xs):
        ys = [x for x in xs if A.finite(x)]
        q = len(ys) // 4
        if q < 2:
            return False
        local = A.mean([A.stdev(A.detrend(range(q), ys[i * q:(i + 1) * q])) for i in range(4)])
        climb = abs(A.mean(ys[-q:]) - A.mean(ys[:q]))
        return climb > max(2 * DRIVE_TARGETS["jitter_mps"], 4 * local * (2 / q) ** 0.5)

    if not changing(tail):
        return A.stdev(tail), False
    h = len(tail) // 2
    if changing(tail[h:]):
        return None, True
    return (A.stdev(A.detrend(tt[h:], tail[h:])) if len(tt) == len(tail) else A.stdev(tail[h:])), True


def drive_report(result, gains=None, current_limit=DRIVE_CURRENT_LIMIT_DEFAULT, drive_kind=None,
                 wheel_d_in=None, drive_backlash=None):
    """``drive_backlash``: the robot's measured drive slack per pod, degrees at the motor (robot_backlash;
    decision 200). With it, steps that cross the slack aren't graded for overshoot or settling."""
    ch = result["channels"]
    # A practice run says which motor the pod modeled; a robot run uses the robot's drive motor.
    kind = ((result.get("meta") or {}).get("pod_motor") or "neo") if result.get("practice") else (drive_kind or "neo")
    sensor_period, _, sensor_counts, sensor_words = revspecs.drive_speed_sensor(kind)
    env = result.get("env", "")
    gains = gains or result.get("gains") or {}
    t, sp = ch.get("t", []), ch.get("sp", [])
    vbus = A.mean(ch.get("vbus", [12.0])) or 12.0
    u_cap = min(vbus, explain.compensation_volts(result.get("meta") or {}))
    mods = _modules_in(ch, "v")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    report = {"test": "drive_step", "env": env, "practice": bool(result.get("practice")),
              "modules": {}, "findings": [], "targets": []}
    F = report["findings"]
    dead, os_, osc, sse_frac, steady = [], 0.0, 0, 0.0, {}
    low_err, high_err, jitter = [], [], 0.0
    held, unsettled = False, {}   # decision 654: a tail graded for jitter; speeds whose tails were still changing
    level = LV.of(result)
    report["level"] = level
    reach = []   # flat out: each wheel's speed over its command at the run's top speed
    flipped = turned_around(result, mods, names)
    for i in mods:
        v = ch[f"m{i}.v"]
        name = names[i]
        if name in flipped:
            # Decision 188: YAGSL turned this module around and drives it backward on purpose; the
            # logged setpoint is from before that flip, so its speed is judged flipped back.
            v = [-x if A.finite(x) else x for x in v]
        steps = A.analyze_steps(t, sp, v, ch.get(f"m{i}.volts"), tol_abs=0.05, u_max=u_cap,
                                amps=ch.get(f"m{i}.amps"), amp_limit=current_limit, window=5)
        summ = A.summarize_steps(steps, small=0.6)
        d = A.response_delay(t, sp, v)
        backwards = sum(1 for a, b in zip(sp, v) if abs(a) > 0.2 and a * b < 0) > 0.3 * sum(
            1 for a in sp if abs(a) > 0.2)
        speeds, ends = {}, {}
        for a, b, r in A.segments(t, sp)[1:]:
            if abs(r) < 0.1:
                continue
            i0 = a + int(0.6 * (b - a))
            tail = v[i0:b]
            if tail:
                scatter, moving = held_scatter(t[i0:b], tail)
                if scatter is not None:
                    held, jitter = True, max(jitter, scatter)
                if moving:
                    unsettled.setdefault(round(abs(r), 3), set()).add(name)
                speeds[round(r, 3)] = A.mean(tail)
                # What the wheel reached: its speed at the step's end when it was still getting there.
                ends[round(r, 3)] = A.mean(tail[-max(3, len(tail) // 4):]) if moving else speeds[round(r, 3)]
                # Decision 269: a gentle run's error is judged against a floor the speed reading resolves.
                floor = GENTLE_SSE_MPS / DRIVE_TARGETS["sse_frac"] if level == LV.GENTLE else 0.0
                err = abs(A.mean(tail) - r) / max(abs(r), floor)
                (low_err if abs(r) < 0.6 else high_err).append(err)
        if level == LV.FLAT_OUT and speeds:
            top = max(abs(r) for r in speeds)
            reach.extend(abs(mv) / top for r, mv in ends.items() if abs(r) >= top - 1e-6 and A.finite(mv))
        report["modules"][name] = {"steps": steps, "summary": summ, "dead_time": d,
                                   "backwards": backwards, "steady_speeds": speeds}
        if backwards:
            F.append(finding(
                "error", f"{name}: wheel turns the opposite way to its command",
                "The drive motor and its own encoder agree, but the wheel goes the wrong way for "
                "the angle the module is pointing. Either this drive motor's inversion is wrong, or "
                "the module's absolute offset is 180° out and the other modules are right. Check "
                "the offset first: a mixed set of drive inversions is how that mistake hides.",
                {"type": "troubleshoot", "symptom": "wheel_backwards"}, code="drive.backwards", part=name))
        if A.finite(d):
            dead.append(d)
        # Decision 200 (C): with this pod's slack measured, the steps that cross it are left out of
        # overshoot and ringing: what the speed reading does there is the gearing, not the loop.
        graded = summ
        crossing = slack_crossing_steps(steps) if (drive_backlash or {}).get(name) else []
        if crossing:
            keep = [s for s in steps if s not in crossing]
            graded = A.summarize_steps(keep, small=0.6) if keep else summ
            report["modules"][name]["slack_steps_skipped"] = len(steps) - len(keep)
        os_ = max(os_, graded["all"].get("overshoot_pct", 0) or 0)
        osc = max(osc, graded["all"].get("oscillations", 0) or 0)
        report["modules"][name]["chatter_flips"] = drive_chatter(t, sp, v)
        for r, mv in speeds.items():
            steady.setdefault(r, []).append(mv)
    holes = holes_finding(report["modules"])   # decision 406
    if holes:
        F.append(holes)
    skipped = {n: m["slack_steps_skipped"] for n, m in report["modules"].items() if m.get("slack_steps_skipped")}
    if skipped:
        F.append(finding(
            "info", "Steps that cross the gear slack aren't graded for overshoot",
            "Where the motor's push reverses (from speeding up to slowing down, or back), it first turns "
            "through its gearbox's slack, measured at " + ", ".join(f"{n} {drive_backlash[n]:.0f}°" for n in skipped)
            + " at the motor, and its speed reading jumps and dips before the wheel answers. That is the "
            "gearing, so those steps are left out of overshoot and ringing.", code="drive.slack_steps"))
    # Only where the slack is measured: without slack a flip after a stop is the loop's ringing, which the
    # overshoot advice below already answers (the practice pod rings so at a high kP).
    chatter = {n: m["chatter_flips"] for n, m in report["modules"].items()
               if m.get("chatter_flips", 0) >= 3 and n in (drive_backlash or {})}
    if chatter and env != "SIM" and not result.get("practice"):
        report["chatter"] = chatter
        kD_now = (gains.get("Drive/kD", 0.0) or 0.0)
        kP_now = gains.get("Drive/kP", float("nan"))
        slack_words = " Its gearbox slack (" + ", ".join(f"{n} {drive_backlash[n]:.0f}°" for n in chatter) + " at the motor) is what it rattles across."
        F.append(finding(
            "warn", f"Chatters around a stop: {', '.join(chatter)}",
            "Told to stop, the wheel kept flipping direction: the speed loop knocks the motor back and forth "
            "across the gear slack, which wears the gears and wastes battery." + slack_words
            + (" kD on a velocity loop drives it hardest: set it to 0." if kD_now > 0 else " Lower kP 30%."),
            gains_action(Drive__kD=0.0) if kD_now > 0 else
            gains_action(Drive__kP=_clamp_ratio(kP_now * 0.7, kP_now)) if A.finite(kP_now) else None, code="drive.chatter", part=chatter))
    if flipped:
        report["flipped"] = flipped
        F.append(finding(
            "info", f"Turned around 180°: {', '.join(flipped)}",
            "Rather than swing a module more than 90°, YAGSL points it the other way and runs its wheel "
            "backward, so these wheels turned opposite to the command on purpose. Each is judged with that "
            "flip; nothing is wrong with them. (Their speed lines on the graph read negative.)", code="drive.flipped", part=flipped))
    errs = low_err + high_err
    sse_frac = max(errs) if errs else float("nan")
    spread = max((A.spread_percent(vs) for vs in steady.values() if len(vs) > 1), default=0.0)
    dead_t = A.median(dead)

    # Decision 269: flat out can't hold a command at the motor's own top speed (that is where the battery
    # runs out), so instead of the steady error it is judged on how much of the top speed every wheel
    # reaches: the weakest wheel, the one that pulls the robot sideways at full stick.
    reached = min(reach) if reach else float("nan")
    skip = LEVEL_SKIPS["drive_step"].get(level, ())
    report["targets"] = [
        _grade("response delay", dead_t, DRIVE_TARGETS["dead_time_s"], unit="s"),
        _grade("overshoot (%)", os_, DRIVE_TARGETS["overshoot_pct"]),
    ] + ([_grade("steady speed error (fraction)", sse_frac, DRIVE_TARGETS["sse_frac"])] if "sse" not in skip else []) + (
        [_grade("top speed reached (fraction)", reached, FLAT_OUT_REACH, lower_is_better=False)]
        if level == LV.FLAT_OUT else []) + [
        _grade("module-to-module spread (%)", spread, DRIVE_TARGETS["module_spread_pct"]),
    ] + ([
        # A goal reads as its name, value and target, so this one is all in ft/s (the cost below
        # and report["worst"] keep m/s). Decision 654: no goal when no step held a speed to grade.
        _grade("speed jitter at constant command (ft/s)", U.fps(jitter), U.fps(DRIVE_TARGETS["jitter_mps"])),
    ] if held or not unsettled else [])
    if unsettled:
        flat = level == LV.FLAT_OUT
        F.append(finding(
            "info", "Still changing speed when the step ended: " + ", ".join(U.speed(s, 1) for s in sorted(unsettled)),
            "Carrying the robot, the wheels take longer to get to this speed than the step lasts, so the end "
            "of the step is still the climb, not a held speed. Jitter is the scatter around a held speed: it "
            + ("is graded only on the part of a step that holds" if held else "isn't graded on this run")
            + (", and top speed reached is read at the step's end, not averaged over the climb." if flat else "."),
            code="drive.still_changing", part=sorted(set().union(*unsettled.values()))))
    speed_term = ((max(0.0, 1.0 - reached) if A.finite(reached) else 1.0) / (1.0 - FLAT_OUT_REACH)
                  if level == LV.FLAT_OUT else
                  (sse_frac if A.finite(sse_frac) else 1.0) / DRIVE_TARGETS["sse_frac"])
    report["cost"] = round(
        (dead_t if A.finite(dead_t) else 0.2) / DRIVE_TARGETS["dead_time_s"]
        + os_ / 10.0 + speed_term
        + spread / DRIVE_TARGETS["module_spread_pct"] + 2.0 * max(0, osc - 1)
        + jitter / DRIVE_TARGETS["jitter_mps"], 3)
    report["worst"] = {"dead_time": dead_t, "overshoot": os_, "oscillations": osc,
                       "sse_frac": sse_frac, "spread": spread,
                       "jitter": jitter if held or not unsettled else float("nan"),
                       "low_speed_error": max(low_err) if low_err else float("nan"),
                       "high_speed_error": max(high_err) if high_err else float("nan"),
                       "top_reached": reached}
    if not dead and not steady:
        if not F:
            return no_data_report(dict(result, message="No speed step could be analyzed: the "
                                       "wheels never moved."))
        report["targets"], report["cost"] = [], None
    if any(f["level"] == "error" for f in F):
        report["summary"] = "A wheel is driving backwards; fix that before tuning."
        _practice_note(result, report)
        return _finish(report)

    kP = gains.get("Drive/kP", float("nan"))
    kD = gains.get("Drive/kD", 0.0) or 0.0
    ramp = gains.get("Drive/RampS", 0.0) or 0.0
    period = gains.get("Drive/VelPeriodMs", 0) or 0
    have = A.finite(kP)
    ff_measured = any((gains.get(k, 0) or 0) > 0 for k in gains if k.endswith("/kS"))
    ka_measured = any((gains.get(k, 0) or 0) > 0 for k in gains if k.endswith("/kA"))
    # Decision 402 (Black team 12-05: 44 runs changed kP from 0.03 to 0.45 on a default kV 17% off, and
    # 14 of 14 changes moved the score less than luck did; with the feedforward measured, the starting kP
    # scored 100): with no measured feedforward and the speed held off target, measuring it comes before
    # any advice about overshoot, which a wrong kV alone produces.
    ff_first = (not ff_measured and level != LV.FLAT_OUT and A.finite(sse_frac)
                and sse_frac > DRIVE_TARGETS["sse_frac"])

    if env == "BLOCKS":
        F.append(finding(
            "info", "On blocks: direction, friction and delay only",
            "With the wheels in the air the motor turns about a fiftieth of the inertia it sees "
            "carrying the robot, so every gain looks far stronger here than on carpet. Use this "
            "run to confirm direction and delay; tune the velocity loop on the floor.", code="drive.on_blocks"))
    if env == "SIM":
        F.append(finding("info", "Simulation: gains have no effect here",
                         "The simulator's wheels run on its own controllers, which hold a speed 15 to 30% low "
                         "whatever the gains or the feedforward. This proves the test runs: there is nothing here "
                         "to change or save. To see what each gain does, use the practice pod; tune the robot on "
                         "the floor.", code="drive.sim_no_effect"))

    if A.finite(dead_t) and dead_t > DRIVE_TARGETS["dead_time_s"]:
        # Attribute the delay before prescribing for it: ramp first, then the sensor filter.
        if ramp > 0.05 and have:
            F.append(finding(
                "warn", f"{U.duration(dead_t)} before the wheel responds: the ramp rate is part of it",
                f"A {ramp:.2f} s ramp lets the output climb only {12 / ramp:.0f} V per second, so the "
                "first volts of every correction arrive late. The current limit is what protects the "
                "wheels and gearbox; 0.05 s is plenty of ramp.", gains_action(Drive__RampS=0.05), code="drive.dead_ramp"))
        elif (period or sensor_period) > 16:
            F.append(finding(
                "warn", f"Speed is measured {U.duration(dead_t)} late",
                f"Before the controller can correct an error it has to see it. The speed comes from "
                f"{sensor_words}, and YAGSL doesn't shorten that window for a NEO (it sets a different, "
                "quadrature, filter). Delay caps how hard the velocity loop can push before it "
                "oscillates. Try a 16 ms x 2 window and run this again: less delay, a little more noise.",
                gains_action(Drive__VelPeriodMs=16, Drive__VelDepth=2), code="drive.speed_late"))
        else:
            F.append(finding(
                "info", f"{U.duration(dead_t)} of delay remains",
                "With the ramp and the sensor window already short, what is left is the 20 ms robot "
                "loop and CAN. That is normal; tune the gains around it.", code="drive.delay"))
        if ramp > 0.05 and mods and all(ramp_bound(t, sp, ch.get(f"m{i}.volts"), ramp, dead_t, vbus) for i in mods):
            # Decision 655: the auto-tuner reads this, and stops spending rounds on a goal out of its reach.
            for g in report["targets"]:
                if g["name"] == "response delay" and not g["met"]:
                    g["beyond"] = (f"the {ramp:.2f} s ramp sets it: every step asks for more volts than the ramp "
                                   "lets through that soon")
    if jitter > DRIVE_TARGETS["jitter_mps"] and have and (kP > 0.15 or kD > 0):
        F.append(finding(
            "warn", f"Speed buzzes ±{U.speed(jitter)} while holding a constant command",
            ("A NEO's built-in sensor counts 42 steps a turn, so the measured speed moves in coarse "
             "jumps. A large kP turns every jump into a voltage kick, and kD on a velocity loop "
             "multiplies them again - you hear it as a buzz and see it as heat. Set kD to 0 and "
             "halve kP; a measured feedforward does the real work.") if sensor_counts < 100 else
            (f"The Vortex's encoder counts {sensor_counts} steps a turn, so this isn't a coarse sensor: a "
             "large kP turns every bump in the carpet and every flicker of the short speed window into "
             "a voltage kick, and kD on a velocity loop multiplies them again - you hear it as a buzz and "
             "see it as heat. Set kD to 0 and halve kP; a measured feedforward does the real work."),
            gains_action(Drive__kP=_clamp_ratio(kP * 0.5, kP), Drive__kD=0.0), code="drive.buzz"))
    elif (osc >= 2 or os_ > 20) and not (ka_measured and A.finite(kP) and kP <= 0.06) and not ff_first:
        if have:
            F.append(finding(
                "warn", f"Speed overshoots {os_:.0f}% and rings",
                "The velocity loop is too aggressive for its measurement delay. kD on a velocity "
                "loop mostly amplifies encoder noise; set it to 0 and lower kP 40%.",
                gains_action(Drive__kP=_clamp_ratio(kP * 0.6, kP), Drive__kD=0.0), code="drive.rings"))
    elif level == LV.FLAT_OUT and A.finite(reached) and reached < FLAT_OUT_REACH:
        # Decision 269: at full stick the wheels run out of battery, not gains: no gain to change.
        F.append(finding(
            "warn", f"Reaches {reached * 100:.0f}% of its top speed at full stick",
            "Flat out, the slowest wheel got to " + f"{reached * 100:.0f}% of the {U.fps(max(abs(r) for r in steady) if steady else 0):.1f} ft/s "
            "it was told. Above about 90% is the battery and the motor's own limit; under it, look for a tired "
            "battery (the voltage graph), a drive current limit set low, or a module that binds or rubs. The "
            "speed loop's gains can't add speed the motor doesn't have.", code="drive.top_speed"))
    elif level != LV.FLAT_OUT and A.finite(sse_frac) and sse_frac > DRIVE_TARGETS["sse_frac"]:
        lo = report["worst"]["low_speed_error"]
        hi = report["worst"]["high_speed_error"]
        if not ff_measured:
            F.append(finding(
                "warn", f"Holds speed {sse_frac * 100:.0f}% off target: measure the feedforward first",
                "YAGSL's default feedforward is kV from the datasheet with no kS and no kA, so the "
                "PID is doing work the feedforward should do. Measure kS, kV and kA per module "
                "(drive_ff, on the floor), then come back here."
                + (f" The {os_:.0f}% overshoot it also shows is measured against a speed the wrong kV alone "
                   "drives past: judge it once the feedforward is measured, not by changing kP now."
                   if os_ > 20 or osc >= 2 else "")
                + (" The error is worst at low speed, which is the missing kS." if
                   A.finite(lo) and A.finite(hi) and lo > 1.5 * hi else ""),
                {"type": "run", "test": "drive_ff", "env": "FIELD", "args": {}}, code="drive.off_target_no_ff"))
        elif sse_frac > FF_MISFIT_FRAC and _ff_misfit(gains, kind, result, wheel_d_in, kP):
            F.append(finding(
                "warn", f"Holds speed {sse_frac * 100:.0f}% off target: the feedforward doesn't fit this robot",
                "A measured feedforward on its own gets within a few percent; kP only cleans up the rest. "
                "Off by this much, it was measured somewhere else (on blocks, on other carpet), with "
                "another motor, or the robot has changed since. Raising kP to cover it makes the loop "
                "ring before it fixes the error. Measure drive_ff again, on this floor.",
                {"type": "run", "test": "drive_ff", "env": "FIELD", "args": {}}, code="drive.off_target_ff_misfit"))
        elif have:
            new_kp = 0.04 if kP < 0.01 else _clamp_ratio(kP * 1.5, kP)
            F.append(finding(
                "warn", f"Holds speed {sse_frac * 100:.0f}% off target",
                "With a measured feedforward this is what kP is for. REV's own MAXSwerve example "
                f"uses about 0.04 duty per m/s. Try kP {new_kp:.3g}.",
                gains_action(Drive__kP=new_kp), code="drive.off_target"))
    elif os_ > DRIVE_TARGETS["overshoot_pct"] and have:
        if ka_measured and kP <= 0.06:
            F.append(finding(
                "info", f"Overshoots {os_:.0f}% on an instant step: that is the feedforward kick",
                "With kA in the feedforward, an instant step asks for kA x (change in speed) / 20 ms "
                "for one loop - a big voltage kick - so a step test overshoots even with a gentle "
                "kP. PathPlanner paths are smooth and never ask for that. If drivers feel a lurch "
                "when slamming the stick, add a slew-rate limiter to the stick inputs rather than "
                "detuning the loop.", code="drive.overshoot_ff_kick"))
        else:
            F.append(finding(
                "warn", f"Overshoots {os_:.0f}% on a step",
                "Some overshoot on a hard step is expected, but this much shows up as a lurch. "
                "Lower kP 25%.", gains_action(Drive__kP=_clamp_ratio(kP * 0.75, kP)), code="drive.overshoot"))
    F.extend(drive_ratio_findings(result))
    if spread > DRIVE_TARGETS["module_spread_pct"]:
        F.append(finding(
            "warn", f"Modules disagree by {spread:.0f}% at the same command",
            "One corner runs slower than the others for the same request, which pulls the robot "
            "off a straight line. A per-module feedforward fixes small differences; a big one is "
            "mechanical (a dragging brake, worn tread, a different gear).",
            {"type": "run", "test": "drive_ff", "env": "FIELD", "args": {}}, code="drive.modules_disagree"))
    if ramp > 0.1 and have:
        F.append(finding(
            "info", f"Drive ramp rate {ramp:.2f} s slows every correction",
            "The ramp limits how fast the motor's output can change, including the velocity loop's "
            "own corrections, so it reads as lag to PathPlanner. The current limit is what protects "
            "the wheels from slipping. 0.05 s keeps the gearbox happy without the lag.",
            gains_action(Drive__RampS=0.05), code="drive.ramp"))
    # The pod has no sensor noise, module flex or gear lash, so a gain far past the feedforward's
    # own slope can pass every goal here and still buzz on a robot. The same line as the config
    # check (yagslcfg drive_p_hot): kP over twice the feedforward's slope, or kD over 0.05.
    kvs = [v for k, v in gains.items() if k.startswith("FF/") and k.endswith("/kV") and A.finite(v) and v > 0]
    kv = A.median(kvs) if kvs else _nominal_kv(kind, (result.get("meta") or {}).get("drive_gear_ratio") or 5.5,
                                                wheel_d_in or 3.0)
    slope = kv / 12.0 if A.finite(kv) and kv > 0 else float("nan")
    if have and A.finite(slope) and (kP > HOT_DRIVE_P * slope or kD > HOT_DRIVE_D):
        halve = {}
        if kP > HOT_DRIVE_P * slope:
            halve["Drive/kP"] = kP / 2
        if kD > HOT_DRIVE_D:
            halve["Drive/kD"] = kD / 2
        F.append(finding(
            "warn", f"Drive kP {kP:g}{f', kD {kD:g}' if kD else ''} is too aggressive for a robot",
            f"kP is {kP / slope:.1f}× the feedforward's own slope ({slope:.3f} output per m/s). On a robot, "
            "every bump in the carpet, flex in the module and lash in the gears shows up in the speed "
            "reading, and a gain this large turns each one into a voltage kick: the drive buzzes, runs hot "
            "and overshoots. The practice pod has none of that, so it can pass here and still fail on the "
            "robot. Halve it, run, and repeat until it is under "
            f"{HOT_DRIVE_P:g}× ({HOT_DRIVE_P * slope:.2f}){'; kD stays under ' + format(HOT_DRIVE_D, 'g') if kD > HOT_DRIVE_D else ''}.",
            {"type": "gains", "values": halve}, code="drive.too_aggressive"))
    met = sum(t["met"] for t in report["targets"])
    if not any(f["level"] in ("warn", "error") for f in F):
        F.append(finding("ok", "Drive velocity meets every goal",
                         "Save these gains.", {"type": "save", "what": "drive_pid"}, code="drive.ok"))
    if have and kP > 0.3 and not ff_measured:
        F.append(finding(
            "info", f"kP {kP:.2f} is doing the feedforward's job",
            "This meets the goals, but only because a large kP is making up for a feedforward "
            "that was never measured. Large kP amplifies sensor noise and battery sag. Measuring the "
            "feedforward lets kP drop to a gentle correction (around 0.04), which holds up better "
            "over a match.", code="drive.kp_doing_ff"))
    report["summary"] = (f"Drive: {met} of {len(report['targets'])} goals met; delay "
                         f"{dead_t * 1000 if A.finite(dead_t) else float('nan'):.0f} ms, overshoot "
                         f"{os_:.0f}%, speed error {sse_frac * 100 if A.finite(sse_frac) else float('nan'):.1f}%.")
    _sim_only(report)
    _practice_note(result, report)
    return _finish(report)


# ============================================================================ feedforward


def motor_trend_findings(fits, history):
    """Compares this run's per-module kV and kS with earlier runs of the same robot.

    Each module is judged relative to the others in the same run, so a cold morning, a fresh
    battery or a firmware change that moves every module together cannot raise a false alarm; one
    motor drifting away from its siblings can. A motor's magnets weaken when it is cooked: it then
    spins faster per volt, so its kV (volts per m/s) falls. Growing drag - a dry bearing, debris,
    a pinion working loose - shows as kS climbing instead.
    """
    F = []
    now = {n: f for n, f in fits.items() if f.get("ok")}
    if len(now) < 3:
        return F

    def shares(mods, key):
        vals = {n: f[key] for n, f in mods.items() if f.get("ok") and A.finite(f.get(key))}
        med = A.median(list(vals.values()))
        return {n: v / med for n, v in vals.items()} if A.finite(med) and med > 0 else {}

    earlier_kv = [shares(h["modules"], "kV") for h in history]
    earlier_ks = [shares(h["modules"], "kS") for h in history]
    since = next((h.get("saved") for h in history), None)
    kv_now, ks_now = shares(now, "kV"), shares(now, "kS")
    ks_med_now = A.median([f["kS"] for f in now.values()])
    for n in now:
        past = [e[n] for e in earlier_kv if n in e]
        if len(past) >= 2 and n in kv_now:
            change = kv_now[n] / A.median(past) - 1
            if change < -0.05:
                F.append(finding(
                    "warn", f"{n}: kV down {-change * 100:.0f}% against the other modules since "
                            f"{_day(since)}",
                    "That motor now spins faster per volt than it used to, compared with its "
                    "siblings: the signature of magnets weakened by overheating (or a different "
                    "motor fitted since). A weakened motor makes less torque per amp and runs "
                    "hotter for the same work. Check the Motors panel's heat history for it, and "
                    "plan to replace it before it fails in a match.",
                    {"type": "troubleshoot", "symptom": "motor_dead"}, code="ff.kv_down", part=n))
        past_s = [e[n] for e in earlier_ks if n in e]
        if len(past_s) >= 2 and n in ks_now and A.finite(ks_med_now):
            base = A.median(past_s)
            grew = ks_now[n] / base if base > 0 else float("inf")
            if grew > 1.5 and (ks_now[n] - base) * ks_med_now > 0.05:
                F.append(finding(
                    "warn", f"{n}: needs {(grew - 1) * 100:.0f}% more voltage to start turning than "
                            f"it used to, against the other modules",
                    "Friction in that module is growing: a dry or failing bearing, debris in the "
                    "gears, a rubbing wheel or a pinion working loose. Spin it by hand with the "
                    "others for comparison.",
                    {"type": "troubleshoot", "symptom": "motor_hot"}, code="ff.ks_up", part=n))
    return F


def _day(stamp):
    s = str(stamp or "")
    return f"{s[0:4]}-{s[4:6]}-{s[6:8]}" if len(s) >= 8 and s[:8].isdigit() else "earlier runs"


def _ramp_stopped(stopped, of, env, blocks):
    """Decision 636: the finding for wheels that stopped in the middle of a ramp (``{module: when}``)."""
    first = min(stopped.values())
    who = "The wheels" if len(stopped) == of else " and ".join(stopped)
    if env == "SIM":
        why = ("The simulated robot ran into the field's wall, an obstacle or a game piece. Restart the simulator, "
               "which puts the robot back in its corner with clear floor ahead, then run this first.")
    elif blocks:
        why = ("On blocks nothing should stop a wheel: something touched it, or its motor controller cut out. Look at the "
               "wheel, then run the motor check.")
    else:
        why = ("The robot ran into something, or a motor controller cut out. Measure the clear floor again and run it with "
               "that much; if nothing was in the way, run the motor check.")
    return finding("error", f"{who} stopped at {first:.1f} s with the volts still rising", why
                   + " No gains come from this run.", code="ff.stopped")


def feedforward_report(result, gains=None, history=None, ctx=None):
    ch = result["channels"]
    env = result.get("env", "")
    meta = result.get("meta", {})
    t = ch.get("t", [])
    phase = ch.get("phase", [])
    mods = _modules_in(ch, "volts")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    blocks = env == "BLOCKS" or meta.get("env_blocks") == 1
    report = {"test": "drive_ff", "env": env, "practice": bool(result.get("practice")),
              "modules": {}, "findings": [], "targets": []}
    F = report["findings"]
    fits, stopped = {}, {}
    for i in mods:
        V, v = ch[f"m{i}.volts"], ch[f"m{i}.v"]
        if blocks:
            q = [k for k, p in enumerate(phase) if p in (1, 2)] if phase else range(len(t))
            fit = A.fit_static([V[k] for k in q], [v[k] for k in q])
        else:
            fit = A.fit_feedforward(t, V, v, ks_floor=A.SIM_KS_FLOOR if env == "SIM" else None)
        at = A.ramp_stopped(t, phase, V, v) if phase else None
        if at is not None:              # decision 636: whatever a line through it says
            fit = {"ok": False, "samples": fit.get("samples"), "stopped_s": round(at, 2),
                   "reason": f"the wheel stopped at {at:.1f} s with the volts still rising"}
            stopped[names[i]] = at
        fits[names[i]] = fit
        report["modules"][names[i]] = fit
        if not fit.get("ok") and at is None:
            F.append(finding("error", f"{names[i]}: no usable fit",
                             fit.get("reason", "the fit failed"),
                             {"type": "troubleshoot", "symptom": "wheel_backwards"}
                             if "sign" in fit.get("reason", "") else None, code="ff.no_fit", part=names[i]))
    if stopped:
        F.append(_ramp_stopped(stopped, len(mods), env, blocks))
    good = {n: f for n, f in fits.items() if f.get("ok")}
    kvs = [f["kV"] for f in good.values()]
    kss = [f["kS"] for f in good.values()]
    kv_spread = A.spread_percent(kvs)
    # Decision 390: on the floor, the model run on its own from the volts (SysId's test); on blocks only
    # steady samples are fitted, and their volts are what R² explains.
    r2_min = min((f.get("speed_r2", f.get("r2", 0)) for f in good.values()), default=0)
    a2_min = min((f["accel_r2"] for f in good.values() if "accel_r2" in f), default=None)
    report["targets"] = [
        _grade("modules fitted", len(good), len(mods), lower_is_better=False),
        _grade("worst volts R²", r2_min, 0.95, lower_is_better=False) if a2_min is None else
        _grade("worst speed R²", r2_min, A.SPEED_R2_MIN, lower_is_better=False),
        *([] if a2_min is None else [_grade("worst acceleration R²", a2_min, A.ACCEL_R2_MIN, lower_is_better=False)]),
        _grade("kV spread (%)", kv_spread, 8.0),
    ]
    report["cost"] = round((len(mods) - len(good)) * 5 + max(0, 0.98 - r2_min) * 50 + kv_spread / 8, 3)

    if blocks:
        F.append(finding(
            "info", "On blocks: friction per module, not a feedforward to keep",
            "In the air there is no robot to accelerate, so kA means nothing and kV is the free "
            "wheel's. What this run is good for is comparing kS between modules: a corner that "
            "needs noticeably more voltage to start turning is binding.", code="ff.on_blocks"))
        med = A.median(kss)
        for n, f in good.items():
            if A.finite(med) and med > 0 and f["kS"] > 1.6 * med and f["kS"] - med > 0.08:
                F.append(finding(
                    "warn", f"{n} needs {f['kS']:.2f} V to start turning, the others {med:.2f} V",
                    "That module is binding: a rubbing wheel, a tight bearing, debris in the "
                    "gears or a misaligned pinion. Spin it by hand and compare with the others.",
                    {"type": "troubleshoot", "symptom": "robot_slow"}, code="ff.ks_high", part=n))
        # Decision 404 (Black team 12-05: 554 rpm per volt on drive motors configured as NEOs, 473): which
        # motor it is shows on blocks too, where the wheel spins free.
        ident_findings, ident = motor_identity_findings(kvs, ctx or {}, blocks=True)
        F.extend(ident_findings)
        if ident:
            report["motor"] = ident
    else:
        phase = ch.get("phase") or []
        powered = [p in (1, 2, 3, 4) for p in phase] if phase else None
        F.extend(drive_ratio_findings(result, mask=powered))
        for n, f in good.items():
            why = A.doubtful(f)
            if why:
                F.append(finding("warn", f"{n}: the fit is doubtful",
                                 why + " Something besides the volts pushed on the wheel, or its speed reading is "
                                 "noisy. Look for wheel slip or a bump during the run, then repeat it.",
                                 {"type": "run", "test": "drive_ff", "env": "FIELD", "args": {}}, code="ff.doubtful", part=n))
            if f.get("kA", 0) < 0:
                F.append(finding("error", f"{n}: negative kA is not physical",
                                 "Something else pushed on the robot during the run - a collision, "
                                 "a slipping wheel. Repeat it on clear carpet.", code="ff.negative_ka", part=n))
        if kv_spread > 8 and len(kvs) > 1:
            odd = max(good, key=lambda n: abs(good[n]["kV"] / A.median(kvs) - 1))
            # Up to 15% the per-module feedforward below still applies, so this is a note to follow
            # up, not the next step: as the next step it sent people to blocks, where no gains come out,
            # and the floor feedforward never came up.
            mild = kv_spread <= 15
            F.append(finding(
                "info" if mild else "warn", f"kV differs {kv_spread:.0f}% between modules; {odd} is the odd one out",
                "Up to about 8% is normal motor-to-motor variation and a per-module feedforward "
                "absorbs it. On carpet the chassis drives every wheel at the robot's speed, so a worn "
                "or smaller wheel, a slipping wheel and a different pinion all show up here the same "
                "way a weak motor would. Check that corner's wheel size first (Calibrate tab, Wheel "
                "sizes); to judge the motor itself, run the feedforward on blocks, where each wheel "
                "spins free.", None if mild else {"type": "run", "test": "drive_ff", "env": "BLOCKS", "args": {}}, code="ff.kv_spread", part=odd))
        top = (ctx or {}).get("max_speed")
        reached = max((abs(x) for i in mods for x in ch.get(f"m{i}.v", []) if A.finite(x)), default=0.0)
        if not blocks and top and reached < 0.4 * top:
            F.append(finding(
                "info", f"kV was measured over 0 to {U.speed(reached, 1)}; full speed is about {U.fps(top):.1f}",
                "The ramp stops at the speed cap, so kV is a straight line stretched far past what was "
                "measured. It is usually close, but for a kV that holds at full speed, set a higher speed "
                "cap (8 ft/s or more) with the space to match, and run this again.", learn="kV", code="ff.kv_range"))
        # Decision 636: a simulator's wheels turn as its own motor model does: no word on this robot's motors.
        ident_findings, ident = motor_identity_findings(kvs, ctx or {}) if env != "SIM" else ([], None)
        F.extend(ident_findings)
        if ident:
            report["motor"] = ident
        if len(good) == len(mods) and not any(A.doubtful(f) for f in good.values()) and kv_spread <= 15:
            values = {}
            for n, f in good.items():
                values[f"FF/{n}/kS"] = max(0.0, f["kS"])
                values[f"FF/{n}/kV"] = f["kV"]
                values[f"FF/{n}/kA"] = max(0.0, f.get("kA", 0.0))
            F.append(finding(
                "ok", "Per-module feedforward measured",
                "Apply these live, then run drive_step on the floor (not this test again): the speed "
                "error should collapse and the drive kP can come down to a gentle correction. Saving "
                "the drive gains writes them to slothtune.json.",
                {"type": "gains", "values": {k: round(v, 4) for k, v in values.items()},
                 "then": {"test": "drive_step", "env": "FIELD"}}, code="ff.ok"))
    # A motor's health is judged on blocks only: on carpet the chassis couples the wheels, so a
    # module drifting from its siblings could be its wheel, its grip or its gearing.
    if history and blocks:
        F.extend(motor_trend_findings(fits, history))
    met = sum(t["met"] for t in report["targets"])
    report["summary"] = (f"Feedforward: {len(good)}/{len(mods)} modules fitted, kV spread "
                         f"{kv_spread:.0f}%" + (" (blocks: friction only)" if blocks else ""))
    _practice_note(result, report)
    return _finish(report)


# ============================================================================ spin


def spin_report(result):
    ch, meta, env = result["channels"], result.get("meta", {}), result.get("env", "")
    t, cmd = ch.get("t", []), ch.get("cmd_omega", [])
    heading = A.unwrap_deg(ch.get("heading", []))
    mods = _modules_in(ch, "v")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    report = {"test": "spin", "env": env, "modules": {}, "findings": [], "targets": []}
    F = report["findings"]
    gyro, wheel, want = [], [], []
    for a, b, w in A.segments(t, cmd)[1:]:
        if abs(w) < 0.05 or b - a < 20:
            continue
        a2 = a + int(0.35 * (b - a))
        dt = t[b - 1] - t[a2]
        if dt <= 0:
            continue
        g = math.radians(heading[b - 1] - heading[a2]) / dt
        wheel_rates = []
        for i in mods:
            r = math.hypot(meta.get(f"m{i}.x", 0.3), meta.get(f"m{i}.y", 0.3))
            wheel_rates.append(A.mean([abs(x) for x in ch[f"m{i}.v"][a2:b]]) / r)
        gyro.append(g)
        wheel.append(math.copysign(A.mean(wheel_rates), w))
        want.append(w)
    if not want:
        report["summary"] = "No spin segments to analyze."
        return _finish(report)
    g_ratio = A.mean([g / w for g, w in zip(gyro, want)])
    w_ratio = A.mean([x / w for x, w in zip(wheel, want)])
    report["measured"] = {"gyro_over_command": g_ratio, "wheels_over_command": w_ratio,
                          "gyro_over_wheels": g_ratio / w_ratio if w_ratio else float("nan")}
    if env == "BLOCKS":
        report["targets"] = [_grade("gyro rotation on blocks (ratio)", abs(g_ratio), 0.05),
                             # Decision 610: wheels that never turned kept the gyro still too, and scored 100.
                             _grade("wheels reach the speed asked (ratio)", w_ratio, 0.8, lower_is_better=False)]
        report["summary"] = f"On blocks: wheels at {w_ratio * 100:.0f}% of command, gyro still."
        if w_ratio < 0.8:
            F.append(finding("warn", "Wheels did not reach the commanded spin speed",
                             "Check drive gains and that every module turned to its tangent.",
                             {"type": "troubleshoot", "symptom": "robot_slow"}, code="spin.wheels_short_of_command"))
        return _finish(report)
    report["targets"] = [
        _grade("gyro agrees with command (|1 - ratio|)", abs(1 - g_ratio), 0.08),
        _grade("wheels agree with command (|1 - ratio|)", abs(1 - w_ratio), 0.08),
    ]
    report["cost"] = round(abs(1 - g_ratio) * 10 + abs(1 - w_ratio) * 10, 3)
    # Turning more than the wheels allow can't be slip: it is gearing on every module, or module
    # positions bigger than the real ones. A step that is one of the known ratios names the gearing.
    gw = g_ratio / w_ratio if w_ratio else float("nan")
    gear = (R.drive_scale_hint(gw, meta.get("drive_gear_ratio"), meta.get("steer_gear_ratio"))
            if A.finite(gw) and gw > 1 else None)
    if gear:
        report["measured"]["drive_ratio_from_spin"] = gear["real"]
    if g_ratio < 0:
        F.append(finding(
            "error", "The gyro says the robot turned the other way",
            "Commanded counter-clockwise, gyro read clockwise. With an inverted gyro, field-relative "
            "driving rotates the wrong way as the robot turns and every heading controller fights "
            "itself. Flip invertedIMU in swervedrive.json.",
            {"type": "config", "file": "swervedrive.json", "path": ["invertedIMU"], "value": "toggle"}, code="spin.gyro_reversed"))
    elif g_ratio / max(w_ratio, 1e-6) < 0.9:
        F.append(finding(
            "warn", f"Robot turned {g_ratio / w_ratio * 100:.0f}% as fast as its wheels imply",
            "Either the wheels are slipping (try a lower spin rate), or the module locations in the "
            "module JSON files are smaller than the real ones. Measure axle center to axle center.", code="spin.rate_mismatch"))
    elif gear:
        F.append(finding(
            "warn", f"The spin points to {gear['name']} ({gear['ratio']:.2f}:1), not the configured {gear['configured']:g}:1",
            "Spinning in place, the gyro measures how far the robot really turned while every wheel rolls its own "
            f"circle, so the drive encoders should agree with it. The robot turned {(gw - 1) * 100:.0f}% more than the "
            f"wheels counted: the step from {gear['configured']:g}:1 to that ratio. Count a pinion's teeth before "
            "changing anything. If the gearing is right after all, the module positions in the files are bigger "
            "than the real ones (Calibrate, Module positions).",
            {"type": "config", "file": "modules/physicalproperties.json",
             "path": ["conversionFactors", "drive", "gearRatio"], "value": gear["ratio"]}, code="spin.gear_guess"))
    elif g_ratio / max(w_ratio, 1e-6) > 1.05:
        F.append(finding(
            "warn", f"Robot turned {g_ratio / w_ratio * 100:.0f}% as fast as its wheels imply",
            "Turning faster than the wheels allow means the module locations in the config are "
            "larger than the real ones - often the frame size was entered instead of the distance "
            "between wheel centers. Measure axle center to axle center.", code="spin.rate_mismatch"))
    radius = [math.hypot(meta.get(f"m{i}.x", 0.3), meta.get(f"m{i}.y", 0.3)) for i in range(max(mods) + 1)]
    spinning = [abs(c) > 0.05 for c in cmd]
    F.extend(drive_ratio_findings(result, mask=spinning, radius=radius))
    if w_ratio < 0.92 and g_ratio > 0 and env == "SIM":   # decision 638: no gain changes a simulated wheel (637)
        F.append(finding("info", "The simulator's wheels fall short of the commanded spin",
                         "They run on its own controllers, which hold a speed 15 to 30% low whatever the gains. "
                         "There is nothing here to tune.", code="spin.sim_wheels_short"))
    elif w_ratio < 0.92 and g_ratio > 0:
        F.append(finding("warn", "Wheels fall short of the commanded spin",
                         "The drive velocity loop is not keeping up; tune drive first.",
                         {"type": "run", "test": "drive_step", "env": "FIELD", "args": {}}, code="spin.wheels_short"))
    if not F:
        F.append(finding("ok", "Spin is consistent",
                         "Gyro, wheels and command agree: module locations and gyro are right.", code="spin.ok"))
    report["summary"] = (f"Spin: gyro {g_ratio * 100:.0f}% of command, wheels {w_ratio * 100:.0f}%.")
    return _finish(report)


# ============================================================================ straight line


# ============================================================================ heading (decision 305)

# What a good heading PID does with a 10 deg jump while the robot drives (HeadingHoldProcedure): there
# in half a second, past it by no more than a tenth, steady inside a degree within a second, and no
# more than 3/4 deg off once it has settled. The same shape of goals as steering's step.
HEADING_GOALS = {"rise_s": 0.5, "overshoot_pct": 10.0, "settle_s": 1.0, "final_deg": 0.75}
HEADING_SETTLE_DEG = 1.0
HEADING_WINDOW_S = 2.0


def _heading_gain(gains, meta, k):
    v = (gains or {}).get(f"Heading/{k}")
    if isinstance(v, (int, float)) and A.finite(v):
        return float(v)
    v = meta.get(f"heading_{k}")
    return float(v) if isinstance(v, (int, float)) and A.finite(v) else 0.0


def heading_jumps(result):
    """Each jump of the heading to hold, and how the robot followed it: its size, rise (10-90%),
    overshoot, settling inside ``HEADING_SETTLE_DEG``, the error left over its last 0.4 s, and how
    many times the error swung through zero. Up to ``HEADING_WINDOW_S`` after the jump, or the next."""
    ch = result.get("channels") or {}
    t, target = ch.get("t") or [], ch.get("target") or []
    heading = A.unwrap_deg(ch.get("heading") or [])
    n = min(len(t), len(target), len(heading))
    starts = [i for i in range(1, n) if abs(target[i] - target[i - 1]) > 1.0]
    out = []
    for j, i0 in enumerate(starts):
        end_t = t[i0] + HEADING_WINDOW_S
        i1 = starts[j + 1] if j + 1 < len(starts) else n
        while i1 > i0 + 1 and t[i1 - 1] > end_t:
            i1 -= 1
        if i1 - i0 < 10:
            continue
        err = [((target[i] - heading[i] + 540) % 360) - 180 for i in range(i0, i1)]
        e0 = ((target[i0] - heading[i0 - 1] + 540) % 360) - 180
        if abs(e0) < 1.0:
            continue
        sgn = 1 if e0 > 0 else -1
        prog = [1 - e * sgn / abs(e0) for e in err]          # 0 at the jump, 1 on the new heading
        tt = [t[i] - t[i0] for i in range(i0, i1)]
        t10 = next((x for x, p in zip(tt, prog) if p >= 0.1), float("nan"))
        t90 = next((x for x, p in zip(tt, prog) if p >= 0.9), float("nan"))
        over = max(0.0, max(prog) - 1) * 100
        settle = float("nan")
        for k in range(len(err) - 1, -1, -1):
            if abs(err[k]) > HEADING_SETTLE_DEG:
                settle = tt[k + 1] if k + 1 < len(tt) else float("nan")
                break
        else:
            settle = 0.0
        tail = [abs(e) for x, e in zip(tt, err) if x >= tt[-1] - 0.4]
        swings = sum(1 for a, b in zip(err, err[1:]) if (a > 0) != (b > 0) and abs(a - b) > 0.2)
        out.append({"t": t[i0], "size_deg": e0, "rise_s": t90 - t10 if A.finite(t10) and A.finite(t90) else float("nan"),
                    "overshoot_pct": over, "settle_s": settle, "final_deg": A.mean(tail) if tail else float("nan"),
                    "swings": swings})
    return out


def heading_report(result, gains=None):
    """Decision 305: the heading test, read as the heading PID's step response while driving."""
    ch, meta, env = result.get("channels") or {}, result.get("meta") or {}, result.get("env", "")
    report = {"test": "heading", "env": env, "findings": [], "targets": []}
    F = report["findings"]
    jumps = heading_jumps(result)
    kP, kI, kD = (_heading_gain(gains, meta, k) for k in ("kP", "kI", "kD"))
    report["gains"] = {"kP": kP, "kI": kI, "kD": kD}
    report["jumps"] = jumps
    if not jumps:
        report["summary"] = "No heading jump to read: the run ended before the heading was asked to change."
        report["cost"] = None
        return _finish(report)
    worst = {k: 0.0 for k in HEADING_GOALS}
    for j in jumps:
        for k in HEADING_GOALS:
            worst[k] = _worse(worst[k], j[k])
    swings = max(j["swings"] for j in jumps)
    report["metrics"] = dict(worst, swings=swings)
    report["targets"] = [
        _grade("rise time (10-90%)", worst["rise_s"], HEADING_GOALS["rise_s"], unit="s"),
        _grade("overshoot (%)", worst["overshoot_pct"], HEADING_GOALS["overshoot_pct"]),
        _grade(f"settling inside {HEADING_SETTLE_DEG:g} deg", worst["settle_s"], HEADING_GOALS["settle_s"], unit="s"),
        _grade("heading error left (deg)", worst["final_deg"], HEADING_GOALS["final_deg"]),
    ]
    # Lower is better, every goal on the same footing; a step that never got there costs the most.
    report["cost"] = round(sum(min(10.0, worst[k] / HEADING_GOALS[k]) if A.finite(worst[k]) else 10.0
                               for k in HEADING_GOALS), 3)
    om = [abs(x) for x in ch.get("cmd_omega") or [] if A.finite(x)]
    cap = meta.get("max_omega") or math.pi
    pinned = sum(1 for x in om if x >= 0.98 * cap) / len(om) if om else 0.0
    if pinned > 0.15:
        F.append(finding("warn", "The heading PID asked for the test's top turn rate",
                         f"It sat at {math.degrees(cap):.0f} deg/s for {pinned * 100:.0f}% of the run, so the "
                         "response is the cap's, not the PID's. Lower kP.", code="heading.saturated"))
    over = worst["overshoot_pct"] > HEADING_GOALS["overshoot_pct"] or swings >= 2
    slow = not over and (not A.finite(worst["rise_s"]) or worst["rise_s"] > HEADING_GOALS["rise_s"]
                         or not A.finite(worst["settle_s"]) or worst["settle_s"] > HEADING_GOALS["settle_s"])
    left = not over and not slow and worst["final_deg"] > HEADING_GOALS["final_deg"]
    size = abs(jumps[0]["size_deg"])
    if all(g["met"] for g in report["targets"]):
        F.append(finding("info", "Save the heading PID",
                         "It turns to a new heading quickly, barely passes it and holds it: every goal met.",
                         {"type": "save", "what": "heading", "keys": ["Heading"]}, code="heading.save"))
    elif over:
        if kD < 0.15 * kP:
            F.append(finding("warn", f"Overshoots a {size:.0f} deg jump by {worst['overshoot_pct']:.0f}%: add kD",
                             "kD pushes back as the heading closes in, so it stops on the new heading instead of "
                             "swinging past it, without slowing the start.",
                             gains_action(Heading__kD=max(kD * 1.5, 0.05 * kP, 0.005)), code="heading.overshoot_kd"))
        F.append(finding("warn", f"Overshoots a {size:.0f} deg jump by {worst['overshoot_pct']:.0f}%: lower kP",
                         "Less push per degree of error: slower to start, but it arrives without swinging past.",
                         gains_action(Heading__kP=kP * 0.7), code="heading.overshoot_kp"))
    elif slow:
        F.append(finding("warn", f"Slow to turn {size:.0f} deg (rise {worst['rise_s'] * 1000:.0f} ms): raise kP"
                         if A.finite(worst["rise_s"]) else f"Never reached a {size:.0f} deg jump: raise kP",
                         "More push per degree of error turns it to the new heading sooner.",
                         gains_action(Heading__kP=max(kP * 1.4, 0.1)), code="heading.slow"))
    elif left:
        F.append(finding("warn", f"Settles {worst['final_deg']:.1f} deg off the heading: raise kP",
                         "Something keeps pushing it round as it drives (a weak or dragging corner): a stronger kP "
                         "holds it closer. If raising kP makes it overshoot, a small kI clears what is left.",
                         gains_action(Heading__kP=kP * 1.25), code="heading.offset"))
    if not meta.get("heading_correction_was_on") and not result.get("practice"):
        F.append(finding("info", "Heading correction is off on this robot",
                         "This PID holds the heading only once heading correction is on (Heading/Enabled, or "
                         "\"headingCorrection\" in slothtune.json). Turn it on after the straight line passes "
                         "without it: it hides a drivetrain fault rather than fixing it.", learn="heading_correction", code="heading.off"))
    report["summary"] = (f"Heading: {len(jumps)} jump(s) of {size:.0f} deg; rise "
                         + (f"{worst['rise_s'] * 1000:.0f} ms" if A.finite(worst["rise_s"]) else "never")
                         + f", overshoot {worst['overshoot_pct']:.0f}%, settled "
                         + (f"{worst['settle_s']:.2f} s" if A.finite(worst["settle_s"]) else "never")
                         + f", {worst['final_deg']:.2f} deg left (kP {kP:.3g}, kD {kD:.3g}).")
    _practice_note(result, report)
    return _finish(report)


STRAIGHT_FAR = 0.7        # decision 610: a run that went less of its distance than this shows nothing about drift


def straight_report(result, measured_forward_m=None, measured_lateral_m=None):
    ch, meta = result["channels"], result.get("meta", {})
    t, cmd = ch.get("t", []), ch.get("cmd_vx", [])
    heading = A.unwrap_deg(ch.get("heading", []))
    x, y = ch.get("x", []), ch.get("y", [])
    report = {"test": "straight", "env": result.get("env", ""), "findings": [], "targets": []}
    F = report["findings"]
    if not t:
        report["summary"] = "No data."
        return _finish(report)
    # End of the outbound leg: last sample before the commanded speed first returns to zero.
    started = next((k for k, v in enumerate(cmd) if abs(v) > 1e-3), 0)
    stop = next((k for k in range(started, len(cmd)) if abs(cmd[k]) < 1e-6 and k > started + 5),
                len(cmd) - 1)
    end = min(len(t) - 1, stop + int(0.5 / max(1e-3, (t[1] - t[0]) if len(t) > 1 else 0.01)))
    h0 = math.radians(heading[0])
    dx, dy = x[end] - x[0], y[end] - y[0]
    fwd = dx * math.cos(h0) + dy * math.sin(h0)
    lat = -dx * math.sin(h0) + dy * math.cos(h0)
    dh = heading[end] - heading[0]
    dist = meta.get("distance_m", fwd)
    report["measured"] = {"odometry_forward_m": fwd, "odometry_lateral_m": lat,
                          "heading_change_deg": dh, "commanded_m": dist}
    if A.finite(dist) and dist > 0 and not (A.finite(fwd) and fwd >= STRAIGHT_FAR * dist):
        # Decision 610: a robot that stood still kept its heading, and scored 100: "Straight and true".
        went = f"went {U.length(fwd)}" if A.finite(fwd) and fwd >= 0.02 else "went backward" if A.finite(fwd) and fwd <= -0.02 else \
            "didn't move" if A.finite(fwd) else "has no position"
        F.append(finding(
            "error", f"By its odometry the robot {went}: the test asked for {U.length(dist)}",
            "Its heading over a distance it didn't drive says nothing about drifting, so this run isn't scored. If the robot did drive "
            "it, the odometry isn't following the wheels: check each pod's drive reading on Live. If it didn't, find what held it "
            "(a motor with no power, a wheel on blocks, or something in the way), then run it again.",
            {"type": "troubleshoot", "symptom": "robot_slow"}, code="straight.short"))
        report["summary"] = f"Straight: the robot {went} of {U.length(dist)}. Not scored." if A.finite(fwd) and fwd >= 0.02 else \
            f"Straight: the robot {went}. Not scored."
        return _finish(report)
    report["targets"] = [_grade("heading change (deg)", abs(dh), 1.0)]
    # AprilTags, when a camera saw them standing still at the start and at the far end: the ground
    # truth without a tape. The distance between the two poses (field frame, so its length).
    vx, vy = ch.get("vx_vision") or [], ch.get("vy_vision") or []

    def seen(k0, k1):
        pts = [(vx[k], vy[k]) for k in range(max(0, k0), min(k1, len(vx), len(vy))) if A.finite(vx[k]) and A.finite(vy[k])]
        return (A.mean([p[0] for p in pts]), A.mean([p[1] for p in pts])) if len(pts) >= 3 else None
    v0, v1 = seen(0, started), seen(stop, end + 1)
    truth = "the tape"
    if measured_forward_m is None and v0 and v1:
        measured_forward_m = math.hypot(v1[0] - v0[0], v1[1] - v0[1])
        report["measured"]["vision_forward_m"] = measured_forward_m
        truth = "AprilTags"
    if measured_forward_m is not None and fwd and not (0.9 <= measured_forward_m / fwd <= 1.1):
        # Wheels wear a few percent; 10% off is a measuring mistake (measured after the robot came
        # back, the wrong mark, feet for meters), never a wheel size to write into the files.
        F.append(finding(
            "error", f"{truth.capitalize()} say{'s' if truth == 'the tape' else ''} {U.length(measured_forward_m)} but the robot went out {U.length(fwd)}",
            "That is too far apart to be the wheels. Measure from the start mark to the robot's center "
            "where it stopped at the far end, in inches, and enter it again.",
            {"type": "troubleshoot", "symptom": "auto_inaccurate"}, code="straight.distance_wrong"))
        report["measured"]["tape_forward_m"] = measured_forward_m
        measured_forward_m = None
    if measured_forward_m is not None:
        report["measured"]["tape_forward_m"] = measured_forward_m
        scale = measured_forward_m / fwd if fwd else float("nan")
        report["measured"]["wheel_scale"] = scale
        report["targets"].append(_grade(f"odometry vs {truth} (|1 - ratio|)", abs(1 - scale), 0.01))
        cfg = meta.get("drive_gear_ratio")
        if A.finite(scale) and abs(1 - scale) > 0.04 and cfg:
            # Odometry reads distance x configured/real; the tape is the truth.
            real = cfg / scale
            c = R.candidates(real, R.family(meta.get("steer_gear_ratio")))
            if c:
                F.append(finding(
                    "warn", f"Every module is off by {abs(1 - scale) * 100:.0f}%: more than tread wear",
                    f"Worn or compressed tread changes the effective wheel size by 1-3%. "
                    f"{abs(1 - scale) * 100:.0f}% matches a different gear ratio on every module: "
                    f"{c[0]['name']} ({c[0]['ratio']:.2f}:1) instead of the configured {cfg}:1. Count "
                    "a pinion before changing the wheel size.",
                    {"type": "troubleshoot", "symptom": "gear_ratio"}, code="straight.all_modules_off"))
        if A.finite(scale) and abs(1 - scale) > 0.01:
            F.append(finding(
                "warn", f"Odometry says {U.length(fwd)}, {truth} say{'s' if truth == 'the tape' else ''} {U.length(measured_forward_m)}",
                f"Wheels are effectively {scale:.4f} times their configured size - tread wears and "
                "compresses. Multiply the wheel diameter in physicalproperties.json by this, and the "
                "PathPlanner wheel radius with it.",
                {"type": "config", "file": "modules/physicalproperties.json",
                 "path": ["conversionFactors", "drive", "diameter"], "value": f"x{scale:.4f}"}, code="straight.odometry_off"))
    if measured_lateral_m is not None:
        report["measured"]["tape_lateral_m"] = measured_lateral_m
        report["targets"].append(_grade("sideways drift (fraction of the distance)",
                                        abs(measured_lateral_m) / max(dist, 0.1), 0.01))
    if abs(dh) > 1.0:
        F.append(finding(
            "warn", f"Heading changed {dh:.1f}° over {U.length(dist)} with no correction",
            "A robot drifting in heading on a straight command has a corner that is weaker or "
            "pointed differently from the others. Check the offsets with a straight-edge, compare "
            "modules in drive_ff, and only then turn on heading correction - it hides the cause.",
            {"type": "troubleshoot", "symptom": "wont_drive_straight"}, code="straight.heading_drift"))
    if not F:
        F.append(finding("ok", "Straight and true", "Heading held without correction.", code="straight.ok"))
    report["cost"] = round(abs(dh) + (abs(1 - report["measured"].get("wheel_scale", 1)) * 100), 3)
    report["summary"] = f"Straight: {U.length(fwd)} by odometry, heading {dh:+.1f}°, lateral {U.length(lat, sign=True)}."
    return _finish(report)


# ============================================================================ accuracy maneuvers


def _maneuver_legs(meta):
    """The legs the robot ran, from its meta: ``[("drive", m) | ("turn", deg)]``, or None."""
    n = int(meta.get("legs") or 0)
    legs = []
    for i in range(n):
        v = meta.get(f"leg{i}_value")
        if not A.finite(v):
            return None
        legs.append(("turn" if meta.get(f"leg{i}_turn") else "drive", float(v)))
    return legs or None


def _still_vision(ch, leg_value):
    """The AprilTag pose averaged over the rows where the robot stood still at one end of the run
    (``leg`` -1 at the start, the leg count at the end): ``(x, y, deg or None)`` or None."""
    legs, vx, vy, vd = (ch.get(k) or [] for k in ("leg", "vx_vision", "vy_vision", "vdeg_vision"))
    rows = [k for k in range(min(len(legs), len(vx), len(vy)))
            if legs[k] == leg_value and A.finite(vx[k]) and A.finite(vy[k])]
    if len(rows) < 3:
        return None
    degs = [vd[k] for k in rows if k < len(vd) and A.finite(vd[k])]
    return (A.mean([vx[k] for k in rows]), A.mean([vy[k] for k in rows]),
            A.mean(degs) if len(degs) >= 3 else None)


def maneuver_report(result, measured_forward_m=None, measured_lateral_m=None, measured_heading_deg=None):
    """One accuracy maneuver: where it ended against the plan, in inches and degrees, judged against
    the 2026 requirement of 1 in for every 10 ft driven.

    The robot steered every leg on its own pose, so its odometry ends on the plan almost by
    construction: odometry measures itself. That number only shows the closed loop worked. The
    accuracy comes from outside: a tape from the start mark to the robot's center where it stopped
    (forward along the starting direction, left of it; ``measured_heading_deg`` is how far it faces
    from where it should, left positive), or AprilTags seen standing still at both ends.
    """
    from . import maneuvers as MV

    meta, ch = result.get("meta") or {}, result.get("channels") or {}
    report = {"test": "maneuver", "env": result.get("env", ""), "findings": [], "targets": []}
    F = report["findings"]
    i = meta.get("maneuver_index")
    known = MV.CATALOG[int(i)] if A.finite(i) and 0 <= int(i) < len(MV.CATALOG) else None
    noted = next((n.split()[1] for n in result.get("notes") or [] if n.startswith("Maneuver ") and len(n.split()) > 1), None)
    name = noted or (known or {}).get("name") or "maneuver"
    legs = _maneuver_legs(meta) or (known or {}).get("legs") or []
    family = int(meta["family"]) if A.finite(meta.get("family")) else (known or {}).get("family", MV.PERMUTATION)
    fam = MV.FAMILIES.get(family, MV.FAMILIES[MV.PERMUTATION])
    if known and (known["name"] != name or any(a[0] != b[0] or abs(a[1] - b[1]) > 1e-6 for a, b in zip(known["legs"], legs))
                  or len(known["legs"]) != len(legs)):
        F.append(finding("warn", "The tool's maneuver list and the robot's differ",
                         f"The robot ran {name}; the tool's list has {known['name']} at that place. This "
                         "report uses the legs the robot sent. Update the older of the robot library and "
                         "the tool so the picker asks for what it shows.", code="maneuver.list_differs"))
    ex, ey, edeg = MV.expected_pose(legs)
    travel = MV.travel(legs)
    budget = travel * MV.BUDGET_PER_M
    returns = family != MV.PERMUTATION
    # Where the odometry ended, in the start's frame (the robot sends it; a run stopped before the
    # start was laid out has none, and reads from its first row instead).
    ox, oy, odeg = (meta.get(k) for k in ("end_x", "end_y", "end_deg"))
    if not (A.finite(ox) and A.finite(oy) and A.finite(odeg)):
        x, y, h = ch.get("x") or [], ch.get("y") or [], ch.get("heading") or []
        if x and y and h:
            h0 = math.radians(h[0])
            dx, dy = x[-1] - x[0], y[-1] - y[0]
            ox, oy, odeg = (dx * math.cos(h0) + dy * math.sin(h0), -dx * math.sin(h0) + dy * math.cos(h0),
                            MV.wrap_deg(h[-1] - h[0]))
        else:
            ox = oy = odeg = float("nan")
    resid = math.hypot(ox - ex, oy - ey)
    resid_deg = MV.wrap_deg(odeg - edeg) if A.finite(odeg) else float("nan")
    m = report["measured"] = {
        "maneuver": name, "family": fam["key"], "returns_to_start": returns, "travel_m": travel,
        "budget_m": budget, "heading_budget_deg": MV.HEADING_BUDGET_DEG,
        "expected_x_m": ex, "expected_y_m": ey, "expected_deg": edeg,
        "odometry_x_m": ox, "odometry_y_m": oy, "odometry_deg": odeg,
        "odometry_residual_m": resid, "odometry_residual_deg": resid_deg}
    budget_words = f"{U.length(budget)} for {travel / MV.FT:.0f} ft driven (1 in per 10 ft)"

    # Ground truth: the tape, else AprilTags standing still at both ends.
    truth = None
    if measured_forward_m is not None or measured_lateral_m is not None:
        tf = float(measured_forward_m or 0.0)
        tl = float(measured_lateral_m or 0.0)
        th = None if measured_heading_deg is None else edeg + float(measured_heading_deg)
        truth = ("the tape", tf, tl, th)
        m.update(tape_forward_m=tf, tape_lateral_m=tl)
        if measured_heading_deg is not None:
            m["tape_heading_deg"] = float(measured_heading_deg)
        if measured_forward_m is None or measured_lateral_m is None:
            F.append(finding("info", "Only one tape distance entered: the other is taken as 0",
                             "Measure both: forward along the starting direction, and left of the start line.", code="maneuver.one_tape"))
    else:
        v0, v1 = _still_vision(ch, -1), _still_vision(ch, len(legs))
        if v0 and v1:
            h0 = math.radians(v0[2]) if v0[2] is not None else math.radians((ch.get("heading") or [0])[0])
            dx, dy = v1[0] - v0[0], v1[1] - v0[1]
            th = MV.wrap_deg(v1[2] - v0[2]) if v0[2] is not None and v1[2] is not None else None
            truth = ("AprilTags", dx * math.cos(h0) + dy * math.sin(h0), -dx * math.sin(h0) + dy * math.cos(h0), th)
            m.update(vision_forward_m=truth[1], vision_lateral_m=truth[2])
    if truth and math.hypot(truth[1] - ex, truth[2] - ey) > max(MV.FT, 0.1 * travel):
        # A drivetrain is never this far off after a closed loop: a measuring mistake.
        F.append(finding(
            "error", f"{truth[0].capitalize()} put the end {U.length(math.hypot(truth[1] - ex, truth[2] - ey))} from the plan",
            "That is too far to be the drivetrain. Measure from the start mark to the robot's center: "
            f"forward along the direction it started in, and left of that line (right is negative). The "
            f"plan ends {U.length(ex)} forward and {U.length(ey)} left. Enter it again.",
            {"type": "troubleshoot", "symptom": "auto_inaccurate"}, code="maneuver.end_off_plan"))
        m["truth_rejected"] = truth[0]
        truth = None

    if truth:
        src, tx, ty, th = truth
        dx, dy = tx - ex, ty - ey
        err = math.hypot(dx, dy)
        h = math.radians(edeg)
        along, cross = dx * math.cos(h) + dy * math.sin(h), -dx * math.sin(h) + dy * math.cos(h)
        hdg = MV.wrap_deg(th - edeg) if th is not None else None
        odo = math.hypot(ox - tx, oy - ty)
        m.update(truth=src, truth_x_m=tx, truth_y_m=ty, error_m=err, along_m=along, cross_m=cross,
                 odometry_vs_truth_m=odo)
        if returns:
            m["closure_m"] = math.hypot(tx, ty)
        if hdg is not None:
            m["heading_error_deg"] = hdg
        report["targets"].append(_grade("end-pose error (in)", U.inches(err), round(U.inches(budget), 2)))
        if hdg is not None:
            report["targets"].append(_grade("heading error (deg)", abs(hdg), MV.HEADING_BUDGET_DEG))
        where = (f"{U.length(along, sign=True)} along its last heading and {U.length(cross, sign=True)} across it "
                 "(left positive)")
        what = {MV.SAME_PATH: "On a same-path return wheel size cancels, so this is heading error, backlash or "
                              "hysteresis: Calibrate's gyro check, the wheel offsets, and play in the modules.",
                MV.DIFFERENT_PATH: "Here wheel size and heading add up. Along-track error is mostly wheel size "
                                   "(Calibrate's wheel sizes, then the Straight line test); across it, heading "
                                   "(the gyro's scale, the wheel offsets).",
                MV.PERMUTATION: "Along the last leg is mostly wheel size (Calibrate's wheel sizes); across it, "
                                "the turn's heading error or a wheel offset. Run its mirror to see whether the "
                                "error follows the turn's direction."}[family]
        if err <= budget and (hdg is None or abs(hdg) <= MV.HEADING_BUDGET_DEG):
            F.append(finding("ok", f"Within the budget: {U.length(err)} off after {travel / MV.FT:.0f} ft",
                             f"{src.capitalize()} put the end {where}. The budget is {budget_words}.", code="maneuver.ok"))
        else:
            over = [f"{U.length(err)} off, budget {U.length(budget)}"] if err > budget else []
            if hdg is not None and abs(hdg) > MV.HEADING_BUDGET_DEG:
                over.append(f"facing {hdg:+.1f}° off, budget {MV.HEADING_BUDGET_DEG:g}°")
            F.append(finding(
                "error", "Over the accuracy budget: " + "; ".join(over),
                f"{src.capitalize()} put the end {where}. {what}"
                + (f" Facing {MV.HEADING_BUDGET_DEG:g}° off alone drifts about 1 in over the next 10 ft."
                   if hdg is not None and abs(hdg) > MV.HEADING_BUDGET_DEG else ""),
                {"type": "troubleshoot", "symptom": "auto_inaccurate"}, code="maneuver.over_budget"))
        # The pose the robot steered by against where it really was: an auto's error at this point.
        level = "warn" if odo > budget else "info"
        F.append(finding(
            level, f"The odometry thought it ended {U.length(odo)} from where it really did",
            "This is what an auto would get wrong here: the pose it steers by was off by this much. "
            + ("Most of it is along the last heading: wheel size. Calibrate's wheel sizes measure it; the "
               "Straight line test confirms it." if abs(along) >= abs(cross) else
               "Most of it is across the last heading: the heading. Check the gyro on the Calibrate tab and "
               "the wheel offsets."),
            {"type": "run", "test": "straight", "env": "FIELD"} if level == "warn" and abs(along) >= abs(cross)
            else ({"type": "troubleshoot", "symptom": "wont_drive_straight"} if level == "warn" else None), code="maneuver.odometry_end"))
        report["cost"] = round(err / budget + (abs(hdg) / MV.HEADING_BUDGET_DEG if hdg is not None else 0), 3) if budget else None
        report["summary"] = (f"{name}: {U.length(err)} off by {src} after {travel / MV.FT:.0f} ft (budget "
                             f"{U.length(budget)})" + (f", facing {hdg:+.1f}° off." if hdg is not None else "."))
    else:
        report["needs_truth"] = True
        report["cost"] = None
        F.append(finding(
            "warn", "Not measured yet: odometry can't grade a run it steered",
            f"Every leg steered on the robot's own pose, so the odometry ends on the plan "
            f"({U.length(resid)} from it here) even with worn wheels: 2% small tread drives 2% too far and "
            "still reports the planned distance. Measure from the start mark to the robot's center where it "
            f"stopped: forward along the starting direction, and left of it. The plan ends {U.length(ex)} "
            f"forward, {U.length(ey)} left. Enter it (or have AprilTags in view at both ends) to score it "
            f"against {budget_words}.", code="maneuver.not_measured"))
        report["summary"] = (f"{name}: not measured yet; the odometry ended {U.length(resid)} from the plan "
                             f"after {travel / MV.FT:.0f} ft.")

    # The closed loop itself: every leg should settle on the plan before the next starts.
    loose = [k for k in range(len(legs)) if meta.get(f"leg{k}_settled") == 0 and A.finite(meta.get(f"leg{k}_residual"))]
    if loose or (A.finite(resid) and resid > budget):
        bits = []
        for k in loose[:3]:
            r = meta.get(f"leg{k}_residual")
            bits.append(f"leg {k + 1} stopped {r:+.1f}° short" if legs[k][0] == "turn" else f"leg {k + 1} stopped {U.length(r, sign=True)} short")
        F.append(finding(
            "warn", "The closed loop didn't settle on the plan" + (": " + ", ".join(bits) if bits else ""),
            f"The odometry ended {U.length(resid)} from the plan. Each leg gets 1.5 s to creep the last fraction "
            "of an inch; a wheel that won't move at a crawl needs its feedforward's kS measured on the floor.",
            {"type": "run", "test": "drive_ff", "env": "FIELD"}, code="maneuver.not_settled"))
    mir = MV.mirror(name)
    F.append(finding(
        "info", f"What {fam['label'].lower()} isolates", fam["isolates"] + (f" Its mirror: {mir}." if mir else ""),
        {"type": "run", "test": "maneuver", "env": "FIELD", "args": {"id": MV.ident(mir)}} if mir else None,
        kind="family", code="maneuver.isolates"))
    if meta.get("vision_in_use"):
        F.append(finding("info", "It steered on the AprilTag-corrected pose",
                         "Closing on the fused pose takes wheel size out of where it stops, and puts the camera's "
                         "calibration and the field's tag layout in: Calibrate's camera and field steps decide "
                         "its accuracy now.", code="maneuver.tag_pose"))
    return _finish(report)


# ============================================================================ capture: health


def health_report(result):
    ch = result["channels"]
    t = ch.get("t", [])
    mods = _modules_in(ch, "steer")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    report = {"test": "capture", "env": result.get("env", ""), "modules": {}, "findings": [],
              "targets": []}
    F = report["findings"]
    worst_noise, worst_gap = 0.0, 0.0
    judged, compared, same = 0, 0, []      # decision 603: only what was measured is called healthy
    for i in mods:
        steer = ch[f"m{i}.steer"]
        motor = ch.get(f"m{i}.motor", [])
        noise = A.stdev(steer)
        gap = A.median([abs(A.wrap180(a - b)) for a, b in zip(steer, motor)]) if motor else 0.0
        moved = max(steer) - min(steer) if steer else 0.0
        report["modules"][names[i]] = {"noise_deg": noise, "motor_vs_absolute_deg": gap,
                                       "range_deg": moved, "mean_deg": A.mean(steer)}
        if _stuck(t, steer) and result.get("env") != "SIM" and not result.get("practice"):
            same.append(names[i])
        elif moved < 5:
            judged += 1
            compared += bool(motor)
            worst_noise = max(worst_noise, noise)
            worst_gap = max(worst_gap, gap)
            if noise > 0.3:
                F.append(finding(
                    "warn", f"{names[i]}: absolute encoder noisy at rest ({noise:.2f}°)",
                    "A still module should read within a few hundredths of a degree. Check the "
                    "encoder's magnet and that the cable is seated.",
                    {"type": "troubleshoot", "symptom": "pod_oscillates"}, code="health.abs_noisy", part=names[i]))
            if gap > 2.0:
                F.append(finding(
                    "warn", f"{names[i]}: motor encoder {gap:.1f}° away from the absolute encoder",
                    "The steering loop is closed on the motor encoder, which was set from the "
                    "absolute encoder at boot. A gap this size means it slipped or the boot read was "
                    "bad - the module will point wrong by this much until the robot restarts.",
                    {"type": "troubleshoot", "symptom": "pod_drifts"}, code="health.encoders_apart", part=names[i]))
    heading = A.unwrap_deg(ch.get("heading", []))
    drift = 0.0
    # Over a few seconds the gyro's noise is as big as its drift: a 3-second capture failed good
    # gyros 10-40% of the time. Drift is judged from 20 seconds or more (Calibrate's "Record a
    # minute still").
    stuck = gyro_stuck(result)
    # Standing still, a good sensor may hold one number (no real capture here says), so these only ask for a hand check.
    if stuck:
        F.append(finding(
            "info", "The gyro read one exact number all through",
            "Either it is very steady, or the robot code isn't getting fresh readings, and a recording of a still robot can't "
            "tell which. Turn the robot by hand and watch the heading on the Live tab: it should follow.", code="health.gyro_same"))
    if same:
        F.append(finding(
            "info", f"{', '.join(same)}: the absolute encoder read one exact number all through",
            "Either it is very steady, or it is unplugged and reading its default. Turn each of these wheels by hand and watch "
            "its angle on the Live tab: it should follow. If it doesn't, check the encoder's cable at the SPARK's data port.",
            code="health.encoder_same", part=same if len(same) > 1 else same[0]))
    if not judged and not same:
        F.append(finding("info", "The steering encoders weren't judged",
                         "Their noise and agreement are measured on wheels standing still, and "
                         + ("every wheel turned during this capture." if mods else "this capture has no steering angles."),
                         code="health.not_still"))
    long_enough = len(t) > 10 and t[-1] - t[0] >= GYRO_DRIFT_MIN_S and len(heading) > 10 and not stuck
    if long_enough:
        drift = (heading[-1] - heading[0]) / (t[-1] - t[0]) * 60
        if abs(drift) > 0.5:
            F.append(finding(
                "warn", f"Gyro drifts {drift:.1f}°/min sitting still",
                "Field-relative driving inherits this. Keep the robot still for the first few "
                "seconds after power-on while the gyro calibrates.", code="health.gyro_drift"))
    bus = A.mean(ch.get("vbus", []))
    if A.finite(bus) and bus < battery.REST_LOW_V:
        F.append(finding("info", f"Battery at rest {bus:.2f} V",
                         f"Under {battery.REST_LOW_V} V at rest, swap it and charge it: tuning numbers "
                         "move with the battery.", code="health.battery_rest"))
    report["targets"] = ([_grade("encoder noise at rest (deg)", worst_noise, 0.3)] if judged else []) \
        + ([_grade("motor vs absolute (deg)", worst_gap, 2.0)] if compared else [])
    if long_enough:
        report["targets"].append(_grade("gyro drift (deg/min)", abs(drift), 0.5))
    elif len(t) > 10 and not stuck:
        F.append(finding("info", "Gyro drift not judged from a short capture" if heading else "This capture has no gyro reading",
                         f"A capture under {GYRO_DRIFT_MIN_S:.0f} s can't tell drift from noise. The Calibrate "
                         "tab's Gyro panel records a minute standing still for that.", code="health.gyro_short"))
    if not F:
        F.append(finding("ok", "Sensors healthy", "Quiet encoders" + (", encoders agree" if compared else "")
                         + (", gyro steady." if long_enough else "."), code="health.ok"))
    # Only what was measured: a short capture says nothing about the gyro.
    report["summary"] = ("Health: " + (f"noise {worst_noise:.2f}°, " if judged else "encoder noise not judged, ")
                         + (f"motor/absolute gap {worst_gap:.1f}°, " if compared else "")
                         + ("gyro drift not judged (it read one exact number)." if stuck else f"gyro drift {drift:.2f}°/min." if long_enough
                            else f"gyro drift not judged (under {GYRO_DRIFT_MIN_S:.0f} s)."))
    return _finish(report)


# ============================================================================ offsets and hand checks


def offsets_from_capture(result, current_offsets):
    """New absoluteEncoderOffset per module, from a capture with every wheel set straight ahead.

    Works whichever sensor steers: YAGSL's reported angle is the physical angle relative to the
    configured zero in both modes, so new = old + what it reads when straight.
    """
    ch = result["channels"]
    mods = _modules_in(ch, "steer")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    out = {}
    for i in mods:
        s = ch[f"m{i}.steer"]
        reading = A.wrap180(A.median(s))
        spread = max(s) - min(s) if s else 0
        old = current_offsets.get(names[i], 0.0)
        out[names[i]] = {"reading_deg": reading, "old": old,
                         "new": round((old + reading) % 360, 2), "steady": spread < 1.0}
    return out


def hand_check(result, kind, expected_sign=1):
    """One hand-motion step: ``kind`` is ``wheel`` (drive encoder), ``steer`` (both steering sensors)
    or ``gyro`` (the whole robot turned counter-clockwise by hand: the heading must go up)."""
    ch = result["channels"]
    if kind == "gyro":
        # WPILib and YAGSL: counter-clockwise positive, seen from above. A quarter turn is plenty.
        return {"gyro": {"heading": A.hand_motion(A.unwrap_deg(ch.get("heading") or []), expected_sign, min_travel=20)}}
    mods = _modules_in(ch, "steer")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    out = {}
    for i in mods:
        if kind == "wheel":
            v = A.hand_motion(ch[f"m{i}.pos"], expected_sign, min_travel=0.05)
            out[names[i]] = {"drive": v}
        else:
            absolute = A.hand_motion(A.unwrap_deg(ch[f"m{i}.steer"]), expected_sign, min_travel=20)
            motor = A.hand_motion(A.unwrap_deg(ch[f"m{i}.motor"]), expected_sign, min_travel=20)
            r = A.ratio(A.unwrap_deg(ch[f"m{i}.motor"]), A.unwrap_deg(ch[f"m{i}.steer"]))
            out[names[i]] = {"absolute": absolute, "motor": motor, "motor_per_module_deg": r}
    return out


# ============================================================================ gear ratios


def _travel(ch, t, mods, names, mask=None, radius=None):
    """Distance each module reported, from positions if recorded, else integrated speed."""
    out = {}
    for i in mods:
        pos = ch.get(f"m{i}.pos")
        v = ch.get(f"m{i}.v")
        d = 0.0
        for k in range(1, len(t)):
            if mask is not None and not mask[k]:
                continue
            if pos:
                step = pos[k] - pos[k - 1]
            elif v:
                step = v[k] * (t[k] - t[k - 1])
            else:
                continue
            if A.finite(step):
                d += abs(step)
        out[names[i]] = d / radius[i] if radius else d
    return out


def drive_ratio_findings(result, mask=None, radius=None):
    """On the floor only: a module whose reported travel differs from the rest has another ratio."""
    if result.get("env") not in ("FIELD",):
        return []
    ch, meta = result["channels"], result.get("meta", {})
    t = ch.get("t", [])
    mods = _modules_in(ch, "v") or _modules_in(ch, "pos")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    cfg = meta.get("drive_gear_ratio")
    fam = R.family(meta.get("steer_gear_ratio"))
    travel = _travel(ch, t, mods, names, mask, radius)
    if min(travel.values() or [0]) < (0.5 if not radius else 1.0):
        return []  # not enough travel to judge
    out = []
    for f in R.module_ratio_findings(travel, cfg or 1.0, fam):
        if cfg and f["candidates"]:
            # A ratio REV sells fits: one pinion tooth different.
            out.append(finding(
                "warn", f"{f['module']}: drive gear ratio looks different from the other modules",
                R.describe(f) + " On the floor every wheel covers the same ground, so a different reported "
                "distance means a different reduction - the motor encoder cannot see the gearbox. Count "
                "that module's pinion teeth.", {"type": "troubleshoot", "symptom": "gear_ratio"},
                ratio=f, code="ratio.drive_gear", part=f['module']))
        else:
            # No sold ratio fits: a worn or different wheel (MAXSwerve tread wears up to about 4%
            # smaller), or one that slipped. Not a reason to open the gearbox.
            more = "less" if f["travel_ratio"] < 1 else "more"
            out.append(finding(
                "info", f"{f['module']} reports {abs(1 - f['travel_ratio']) * 100:.1f}% {more} travel than the others",
                "On the floor every wheel covers the same ground. No gear ratio REV sells explains this, so "
                "it is that wheel: worn or different tread, or it slipped. Check its size (Calibrate tab, "
                "Wheel sizes) and its tread.", ratio=f, code="ratio.drive_travel", part=f['module']))
    return out


def steer_ratio_findings(result):
    """Motor encoder against the absolute encoder: their ratio is real over configured reduction."""
    ch, meta = result["channels"], result.get("meta", {})
    if result.get("env") == "SIM" or meta.get("steer_feedback_absolute") == 1:
        return []  # one physical sensor, or none: nothing to compare
    cfg = meta.get("steer_gear_ratio")
    mods = _modules_in(ch, "motor")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    out = []
    for i in mods:
        motor = A.unwrap_deg(ch[f"m{i}.motor"])
        absolute = A.unwrap_deg(ch.get(f"m{i}.steer", []))
        if not absolute or (max(absolute) - min(absolute)) < 30:
            continue
        r = A.ratio(motor, absolute)
        if A.finite(r) and abs(r) > 0.01 and abs(r - 1) > 0.03:
            real = (cfg or 0) * r
            known = [f"{n} ({v:.2f}:1)" for n, v in R.STEER if cfg and abs(v - real) / real < 0.03]
            out.append(finding(
                "warn", f"{names[i]}: steering motor moves {r:.3f}x as far as the module",
                (f"The configured steering ratio is {cfg}:1 but this module behaves like {real:.2f}:1."
                 if cfg else "The steering ratio in the config does not match this module.")
                + (f" That matches {known[0]}." if known else "")
                + " With a wrong steering ratio the motor encoder drifts away from the real angle on "
                "every move. If r is near -1 instead, the steering motor inversion is wrong.",
                {"type": "troubleshoot", "symptom": "gear_ratio"}, ratio=r, code="ratio.steer_gear", part=names[i]))
    return out


# ============================================================================ dispatch


# ============================================================================ slip


SLIP_MARGIN = 0.90  # the limit sits this far below the weakest corner's breakaway current


def _abbr(name):
    """frontleft -> FL, back_right -> BR; anything else unchanged."""
    n = name.lower()
    fb = "F" if "front" in n else "B" if "back" in n or "rear" in n else ""
    lr = "L" if "left" in n else "R" if "right" in n else ""
    return fb + lr if fb and lr else name


GRIP_OFF = 0.10   # a measured grip this far from the one in the settings is worth changing


def grip(modules, ctx):
    """The carpet's grip (the wheels' coefficient of friction) from a wall push:
    ``{"mu", "how", "push_n"}``, or None without the robot's motor, gearing, wheel and weight.

    The wall pushes back at bumper height, so pushing tips weight off the front wheels onto the rear
    ones (h, the bumper's height; L, the wheelbase; W, the robot's weight; f, one wheel's push):

    * the fronts slip first, all four pushing f: f = grip x (W x share / 2 - 2 f h / L);
    * the rears, after the fronts are cut and two push: f = grip x (W x (1 - share) / 2 + f h / L).

    With both, the front/back share of the weight drops out (``how`` "measured"). With only the
    fronts, the weight is taken as even front to back (``how`` "even"). With none, the grip is at
    least the four pushes over the weight, whatever the tipping (``how`` "at_least")."""
    from . import plant
    from . import yagslcfg as Y

    c = ctx or {}
    kind, gear, wheel, mass = c.get("drive_kind"), c.get("drive_gear"), c.get("wheel_d_in"), c.get("mass_kg")
    if not (kind in Y.MOTORS and gear and wheel and mass and modules):
        return None
    k = plant.BUMPER_H_M / (c.get("wheelbase_m") or plant.WHEELBASE_M)
    W = mass * Y.G
    ends = {"F": [], "B": []}
    pushes = []
    for i, (name, m) in enumerate(modules.items()):
        a = m["slip_a"] if m.get("slipped") else m.get("peak_a")
        if a is None or not A.finite(a):
            return None
        f = Y.wheel_force(kind, gear, wheel, a)
        pushes.append(f)
        ab = _abbr(name)
        end = ab[0] if ab in ("FL", "FR", "BL", "BR") else ("F" if i < 2 else "B") if len(modules) == 4 else None
        if end:
            ends[end].append((f, bool(m.get("slipped"))))
    floor = sum(pushes) / (W * len(pushes) / 4)
    front = [f for f, s in ends["F"] if s]
    rear = [f for f, s in ends["B"] if s]
    mu, how = floor, "at_least"
    if front and len(rear) == len(ends["B"]) and rear:
        f1, f2 = A.mean(front), A.mean(rear)
        d = W / 2 - k * (2 * f1 - f2)
        if d > 0:
            mu, how = (f1 + f2) / d, "measured"
    elif front:
        f1 = A.mean(front)
        d = W / 4 - 2 * f1 * k
        if d > 0:
            mu, how = max(floor, f1 / d), "even"
    return {"mu": round(mu, 2), "how": how, "push_n": round(sum(pushes), 1)}


def _grip_findings(report, ctx):
    """Decision 311 follow-up: the grip measured on this carpet, against the one the settings plan with."""
    g = grip(report["modules"], ctx)
    if not g:
        return
    ctx = ctx or {}
    report["grip"] = g
    have = ctx.get("grip_cof")
    y27 = ctx.get("yagsl_year") == 2027
    where = "PathPlanner's Wheel COF (Settings, Robot Config)" if y27 else \
        "the grip in modules/physicalproperties.json and PathPlanner's Wheel COF (Settings, Robot Config)"
    at_least = g["how"] == "at_least"
    words = f"at least {g['mu']:.2f}" if at_least else f"{g['mu']:.2f}"
    how = {"measured": "From where the front wheels slipped and then the rear ones, with the wall's tipping "
                       "taken out",
           "even": "From where the front wheels slipped, with the wall's tipping taken out and the weight "
                   "taken as even front to back (the rear wheels never slipped; a rear-heavy robot grips more "
                   "than this)",
           "at_least": f"No wheel slipped, so from the {g['push_n'] / 4.448:.0f} lb the four pushed at the "
                       "ceiling: the carpet held all of it"}[g["how"]]
    why = (f"{how}, on a robot of {U.mass(ctx['mass_kg'], 1)}: a coefficient of friction of {words}. It sets "
           "how hard the robot can accelerate, brake and turn on this carpet before the wheels slide; "
           "PathPlanner plans its paths with it.")
    if "assumed" in str(ctx.get("mass_source") or ""):
        why += " The weight is assumed: weigh the robot (Calibrate) and this number is right."
    change = have and (abs(g["mu"] - have) / have > GRIP_OFF) and not (at_least and have >= g["mu"])
    if change:
        why += f" The settings plan with {have:.2f}: change {where} to {g['mu']:.2f}."
    elif have and at_least and have > g["mu"]:
        why += f" The settings plan with {have:.2f}: this push stopped before the carpet let go, so that stands."
    elif have:
        why += f" The settings plan with {have:.2f}: close enough."
    act = ({"type": "config", "file": "modules/physicalproperties.json", "path": ["wheelGripCoefficientOfFriction"],
            "value": g["mu"]} if change and not y27 else None)
    report["findings"].append(finding("warn" if change else "ok", f"This carpet's grip: {words}", why, act,
                                      learn="traction", code="slip.grip"))


# Decision 606: a wheel that didn't slip has only shown its grip if it carried this much of the ceiling (the
# robot calls it held at 95%, and samples are averaged).
PUSHED = 0.9


def slip_report(result, ctx=None):
    """The wall push: each wheel's breakaway current, the drive current limit to use, and the
    carpet's grip."""
    ch = result["channels"]
    meta = result.get("meta", {})
    env = result.get("env", "")
    t = ch.get("t", [])
    mods = _modules_in(ch, "amps")
    names = _module_names(result, max(mods) + 1 if mods else 0)
    thr = meta.get("slip_mps", 0.15)
    ceiling = meta.get("ceiling_a")
    policy = meta.get("policy_a") or ceiling
    before = meta.get("limit_before_a")
    report = {"test": "slip", "env": env, "practice": bool(result.get("practice")), "modules": {},
              "findings": [], "targets": [], "annotations": []}
    F = report["findings"]
    if meta.get("wall_lost") == 1:
        F.append(finding(
            "error", "The robot drove instead of pushing: it was not against a wall",
            "A wheel turned at a current far too low to be slipping, so the chassis was free to move. "
            "Put the front bumper flat against something solid - the field wall, or a wall in the "
            "shop - with every wheel pointing into it, and run again.",
            {"type": "run", "test": "slip", "env": "FIELD"}, code="slip.drove"))
        report["summary"] = "Slip test: not against a wall, nothing measured"
        return _finish(report)
    if env == "SIM":
        F.append(finding("info", "Simulation has no carpet",
                         "This proves the test runs; the numbers mean nothing. Run it on the robot.", code="slip.sim"))

    found, slid = {}, set()
    for i in mods:
        amps = [abs(a) if A.finite(a) else float("nan") for a in ch[f"m{i}.amps"]]
        v = ch.get(f"m{i}.v") or [0.0] * len(amps)
        k = next((j for j in range(len(v) - 1)
                  if A.finite(v[j]) and A.finite(v[j + 1]) and abs(v[j]) > thr and abs(v[j + 1]) > thr), None)
        upto = [a for a in amps[:(k + 1 if k is not None else len(amps))] if A.finite(a)]
        peak = max(upto) if upto else float("nan")
        m = {"slipped": k is not None, "peak_a": peak,
             "slip_a": peak if k is not None else None, "slip_t": t[k] if k is not None else None}
        report["modules"][names[i]] = m
        if k is not None:
            found[names[i]] = peak
            slid.add(i)
            if not A.finite(peak):
                continue
            report["annotations"].append({
                "type": "point", "t": t[k], "y": peak, "learn": "traction", "label": f"{_abbr(names[i])} {peak:.0f} A",
                "text": f"{names[i]} breaks loose at {peak:.1f} A: past this its push is more than the carpet "
                        "holds, so the wheel spins instead of pushing harder."})
    if ceiling:
        report["annotations"].append({"type": "band", "x0": t[0] if t else 0, "x1": t[-1] if t else 1,
                                      "y0": 0.95 * ceiling, "y1": ceiling, "learn": "current_limit",
                                      "text": f"The ceiling for this run, {ceiling:.0f} A: never above the team's policy."})

    n = len(mods)
    # Decision 606: a wheel with no power, or whose current can't be read, "never slipped" either. Any of the
    # four can be the one that slips first, so no limit comes from a run that left one out.
    weak = [names[i] for i in mods if not A.finite(report["modules"][names[i]]["peak_a"])
            or (ceiling and i not in slid and report["modules"][names[i]]["peak_a"] < PUSHED * ceiling)
            or (i in slid and report["modules"][names[i]]["peak_a"] < 1.0)]      # it can't slip on no current
    if weak or not mods:
        found_words = f" {', '.join(f'{k} slipped at {a:.0f} A' for k, a in found.items() if A.finite(a))}." if any(A.finite(a) for a in found.values()) else ""
        most = {k: report["modules"][k]["peak_a"] for k in weak}
        report["wheels_slipped"] = len(found)
        report["summary"] = "Slip test: " + (f"{len(weak)} of {n} wheels not tested" if mods else "nothing recorded") + ", no limit found"
        if (result.get("outcome") or "DONE") == "DONE":
            F.append(finding(
                "error", f"Not tested: {', '.join(weak)}" if mods else "No wheel's current was recorded",
                ("; ".join(f"{k} " + (f"only reached {a:.0f} A" + (f" of the {ceiling:.0f} A ceiling" if ceiling else "") if A.finite(a)
                                      else "sent no current reading") for k, a in most.items()) + ". So this doesn't show how well it grips."
                 if mods else "Nothing to judge.") + found_words + " The wheel that slips first sets the limit, so none is suggested. Check "
                "that motor's power (its breaker and power leads) and its controller's lights, charge the battery, and run it again.",
                {"type": "run", "test": "slip", "env": "FIELD"}, code="slip.not_pushed", part=weak or None))
        return _finish(report)

    # The test's job is a drive limit: from the weakest breakaway, or the policy itself when the carpet
    # grips past the ceiling. Either is a pass; how many wheels slipped is information (a grippy
    # carpet slipping none used to score 0, and the Guide step could never tick).
    report["targets"] = [_grade("a drive limit found", 1, 1, lower_is_better=False)]
    report["wheels_slipped"] = len(found)
    if not found:
        rec = int(min(x for x in (policy, ceiling) if x))
        report["recommended_a"] = rec
        F.append(finding(
            "ok", f"No wheel slipped up to {ceiling:.0f} A",
            "This carpet grips better than the ceiling allows, so traction is not what limits "
            f"acceleration here - the team's {policy:.0f} A policy is. "
            + ("" if not before or before >= rec else f"The robot ran at {before:.0f} A; {rec} A is allowed. ")
            + "Keep the policy limit.",
            {"type": "config", "file": "modules/physicalproperties.json", "path": ["currentLimit", "drive"],
             "value": rec} if before and abs(before - rec) >= 1 else None, code="slip.none"))
        _grip_findings(report, ctx)
        report["summary"] = f"Slip test: no slip up to {ceiling:.0f} A"
        return _finish(report)

    weakest = min(found, key=found.get)
    low, high = found[weakest], max(found.values())
    spread = (high - low) / low * 100 if low > 0 else 0.0
    rec = int(SLIP_MARGIN * low)
    if policy:
        rec = min(rec, int(policy))
    report["recommended_a"] = rec
    # Front against rear is the test itself (the wall tips weight onto the rear wheels); the robot's
    # balance shows only left against right on the same axle.
    axles = []
    for a, b in (("frontleft", "frontright"), ("backleft", "backright")):
        if a in found and b in found:
            axles.append((a, b, abs(found[a] - found[b]) / min(found[a], found[b]) * 100))
    lr = max((x[2] for x in axles), default=0.0)
    report["targets"].append(_grade("left/right difference on an axle (%)", lr, 20.0))
    listing = ", ".join(f"{n2} {a:.1f} A" for n2, a in sorted(found.items(), key=lambda kv: kv[1]))
    F.append(finding(
        "ok", f"Drive current limit: {rec} A",
        f"Breakaway currents: {listing}. The weakest corner, {weakest}, sets the limit: 90% of "
        f"{low:.1f} A leaves room for a different carpet at an event and for tread that wears. Just "
        "below slip is the hardest the carpet lets the robot accelerate; above it the wheel only "
        "spins, wasting battery and making odometry count distance the robot never traveled. "
        "Change PathPlanner's drive current limit to match (Settings, Robot Config); the linter "
        "checks they agree. Then redeploy and measure the feedforward again.",
        {"type": "config", "file": "modules/physicalproperties.json", "path": ["currentLimit", "drive"],
         "value": rec}, code="slip.limit"))
    if before and before > low:
        F.append(finding(
            "warn", f"The limit in use, {before:.0f} A, is above where {weakest} slips",
            "Hard acceleration spins that wheel today. The robot loses push it could have had, the "
            "tread wears, and the odometry drifts.", code="slip.limit_above", part=weakest))
    fronts = [found[n2] for n2 in ("frontleft", "frontright") if n2 in found]
    rears = [found[n2] for n2 in ("backleft", "backright") if n2 in found]
    if fronts and (not rears or A.mean(rears) > 1.1 * A.mean(fronts)):
        F.append(finding(
            "info", "The front wheels slipped first, as a wall push makes them",
            "The wheels push at the floor and the wall pushes back at bumper height, which tips weight "
            "off the front wheels onto the rear ones: the fronts break loose at a lower current, the "
            "rears at a higher one" + ("" if rears else ", above this run's ceiling") + ". That is the test, "
            "not the robot's balance. Accelerating hard tips weight the same way, so the front pair's "
            "number is the right one for the limit.", learn="traction", code="slip.front_first"))
    if lr > 20:
        a, b, _ = max(axles, key=lambda x: x[2])
        F.append(finding(
            "warn", f"{a} and {b} slip at different currents ({found[a]:.0f} and {found[b]:.0f} A)",
            "Two wheels on the same axle feel the wall's tipping alike, so a difference between them is "
            "the robot's weight sitting to one side (a battery or a heavy mechanism off center), or one "
            "wheel's tread. The lighter side sets the limit for all four; evening it out raises it.", code="slip.uneven", part=[a, b]))
    never = [names[i] for i in mods if not report["modules"][names[i]]["slipped"]]
    if never:
        F.append(finding("info", f"{', '.join(never)} never slipped up to {ceiling:.0f} A",
                         "Those corners carry more weight. The limit still has to protect the "
                         "lightest one.", code="slip.never", part=never))
    _grip_findings(report, ctx)
    report["summary"] = f"Slip test: weakest corner {weakest} at {low:.1f} A; recommended limit {rec} A"
    _practice_note(result, report)
    return _finish(report)


def pdh_map_report(result):
    """The PDH-port pulse test: what was found. The Wiring tab compares it with the map and saves."""
    from . import pdhports

    r = pdhports.from_pulses(result)
    n, found = len(r["rows"]), len(r["proposed"])
    bad = any(f["level"] == "error" for f in r["findings"])
    return {"test": "pdh_map", "env": result.get("env", ""),
            "summary": (f"Found the PDH port of {found} of {n} swerve motors: "
                        + ", ".join(f"{k} on {v}" for k, v in r["proposed"].items())
                        + ". Open the Wiring tab to compare them with the map and save them.") if found
            else "No PDH port found for any motor.",
            "findings": [finding(f["level"], f["title"], f["why"], code=f.get("id") and f"pdhmap.{f['id']}")
                         for f in r["findings"]],
            "targets": [], "score": 100 if n and found == n and not bad else None, "cost": None,
            "next": None, "modules": {}, "pdh": r}


MOI_PLAUSIBLE = (1.5, 15.0)    # kg m^2: an FRC robot with bumpers and battery
SCRUB_TOLERANCE = 0.15


def robot_context(project):
    """What only the laptop knows about the robot, for the reports that need it (spin_ff, and
    drive_ff's motor check)."""
    if project is None:
        return {}
    mass, source = project.mass()
    moi, _ = project.moi()
    inv = ((project.data.get("slothtune.json") or {}).get("motors") or {}).get("drive")
    warn = (project.data.get("slothtune.json") or {}).get("steerEncoderWarnDeg")   # decision 195
    try:
        vmax = project.create_swerve_max_speed()[0] or project.max_module_speed()
    except (OSError, ValueError, KeyError, TypeError):
        vmax = None
    return {"mass_kg": mass, "mass_source": source, "moi_estimate": moi, "drive_gear": project.drive_gear(),
            "wheel_d_in": project.wheel_d_in(), "drive_kind": project.drive_kind(), "drive_inventory": inv,
            "max_speed": vmax, "grip_cof": _grip_setting(project), "wheelbase_m": _wheelbase(project), "yagsl_year": getattr(project, "yagsl_year", None),
            "inverted_imu": (project.gyro()["inverted"] if hasattr(project, "gyro") else  # either YAGSL year
                                    bool((project.data.get("swervedrive.json") or {}).get("invertedIMU", False))),
            "design": _design(project),
            "systems": (project.data.get("slothtune.json") or {}).get("systems") or {},
            "encoder_warn_deg": float(warn) if isinstance(warn, (int, float)) and warn > 0 else ENCODER_WARN_DEG,
            **_backlash_context(getattr(project, "name", None))}


def _grip_setting(project):
    """The grip the robot's settings plan with, or None when they hold none."""
    try:
        g = project.grip(0)
    except (AttributeError, TypeError, ValueError):
        return None
    return float(g) if g else None


def _wheelbase(project):
    """Front wheels to rear wheels, meters, from the modules' locations; None when they can't be read."""
    try:
        xs = [float(project.module(n)["location"]["front"]) for n in project.module_names()]
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    return (max(xs) - min(xs)) * 0.0254 if len(xs) >= 2 and max(xs) > min(xs) else None


def _backlash_context(robot):
    """Decision 200: the robot's measured slack for the reports, or nothing for a project without a name."""
    if not robot:
        return {}
    try:
        b = robot_backlash(robot)
    except (OSError, ValueError):
        return {}
    return {"steer_backlash": b["steer"], "drive_backlash": b["drive_motor"]}


def _design(project):
    """The robot's design file, for bring-up's motor test; None without one."""
    from . import design
    try:
        return design.load(project)
    except (OSError, ValueError):
        return None


# Free speed at 12 V, rpm (REV's spec tables). A NEO V1.1 and a NEO 2.0 spin alike, so this can't
# tell them apart.
MOTOR_FREE_RPM = {k: revspecs.MOTORS[k]["free_rpm"] for k in ("neo", "vortex", "neo550")}
MOTOR_LABEL = {"neo": "NEO", "vortex": "NEO Vortex", "neo550": "NEO 550"}
# A measured kV includes friction and a loaded wheel, so motors read a little under the datasheet.
MEASURED_SHARE = 0.94
# Decision 404: a free wheel on blocks carries nothing, so it reads nearer the datasheet (Black team's
# Vortexes on 12-05: 554 rpm per volt, 0.98 of 565).
FREE_SHARE = 0.98


def motor_from_kv(kv, gear, wheel_d_in, share=MEASURED_SHARE):
    """Which motor a drive feedforward's kV (volts per m/s) belongs to.

    The speed in kV came from the motor's own encoder through the configured gear ratio and wheel
    size, so undoing those with the same numbers gives the motor's own rpm per volt, whatever the
    real gearing is. Returns ``(rpm_per_volt, best_kind, {kind: share_of_datasheet})``.
    """
    rpm_per_v = 60.0 * gear / (kv * math.pi * wheel_d_in * 0.0254)
    shares = {k: rpm_per_v / (rpm / 12.0) for k, rpm in MOTOR_FREE_RPM.items()}
    best = min(shares, key=lambda k: abs(math.log(shares[k] / share)))
    return rpm_per_v, best, shares


def motor_identity_findings(kvs, ctx, blocks=False):
    """The drive motors as measured, against the configuration. ``blocks``: the kV is a free wheel's."""
    gear, wheel, kind = ctx.get("drive_gear"), ctx.get("wheel_d_in"), ctx.get("drive_kind")
    if not (kvs and gear and wheel):
        return [], None
    share = FREE_SHARE if blocks else MEASURED_SHARE
    rpm_per_v, best, shares = motor_from_kv(A.median(kvs), gear, wheel, share)
    ident = {"rpm_per_volt": rpm_per_v, "kind": best, "label": MOTOR_LABEL[best]}
    fit = abs(math.log(shares[best] / share))
    if fit > 0.12:
        return [finding("warn", f"The drive motors spin at {rpm_per_v:.0f} rpm per volt, like no REV motor",
                        "A NEO is about 473, a Vortex 565, a NEO 550 917. Heavy drag (a binding module, a "
                        "dragging bumper) lowers it; check the modules spin freely by hand.", code="motor.unknown")], ident
    if kind in MOTOR_FREE_RPM and kind != best:
        return [finding("error", f"The config says {MOTOR_LABEL[kind]}, but the drive motors spin like a "
                                 f"{MOTOR_LABEL[best]} ({rpm_per_v:.0f} rpm per volt)",
                        f"A NEO is about 473 rpm per volt, a Vortex 565, a NEO 550 917. The gear ratio and the "
                        "wheel size cancel in this check (the speed was worked out with the same numbers), so it "
                        "reads the motor alone. Set the YAGSL drive "
                        f"type (modules/*.json) and slothtune.json's motor inventory to {MOTOR_LABEL[best]}, "
                        "and check the controller type matches (the Motors tab shows what each controller "
                        "says it is, and has the one-click fix).", {"type": "troubleshoot", "symptom": "gear_ratio"}, code="motor.config_mismatch")], ident
    return [finding("info", f"The drive motors spin like a {MOTOR_LABEL[best]}, as configured "
                            f"({rpm_per_v:.0f} rpm per volt)",
                    "Measured from the feedforward: the motor's own speed per volt, whatever the gearing.", code="motor.as_configured")], ident


def spin_ff_report(result, history=None, mass_kg=None, mass_source="", moi_estimate=None):
    """The spin_ff run: the robot's angular feedforward, and from it the moment of inertia.

    Each module rolls along its tangent, so the drive feedforward applies with the wheel speed
    r*w: V = kS sgn(w) + (kV r) w + kA_ang alpha, and kA_ang = kA_lin MOI / (mass r). With the
    linear kA from drive_ff and the mass, MOI = mass r kA_ang / kA_lin.
    """
    ch, meta, env = result["channels"], result.get("meta", {}), result.get("env", "")
    report = {"test": "spin_ff", "env": env, "practice": bool(result.get("practice")), "modules": {},
              "findings": [], "targets": []}
    F = report["findings"]
    if env == "BLOCKS":
        report["summary"] = "On blocks nothing turns: run it on the floor."
        F.append(finding("error", "spin_ff needs the robot on the floor",
                         "The moment of inertia is the robot resisting being turned; on blocks there is no "
                         "robot to turn.", {"type": "run", "test": "spin_ff", "env": "FIELD"}, code="spinff.needs_floor"))
        return _finish(report)
    t = ch.get("t", [])
    heading = [math.radians(h) for h in A.unwrap_deg(ch.get("heading", []))]
    mods = _modules_in(ch, "volts")
    n = len(t)
    w = [0.0] * n
    for k in range(1, n - 1):
        w[k] = (heading[k + 1] - heading[k - 1]) / max(1e-6, t[k + 1] - t[k - 1])
    volts = [A.mean([ch[f"m{i}.volts"][k] for i in mods]) for k in range(n)]
    fit = A.fit_feedforward(t, volts, w, min_speed=0.05)
    radii = [math.hypot(meta.get(f"m{i}.x", 0), meta.get(f"m{i}.y", 0)) for i in mods]
    good_r = [x for x in radii if x > 0]
    r = A.mean(good_r) if good_r else float("nan")
    report["measured"] = {"angular": fit, "radius_m": r}
    if not fit.get("ok"):
        report["summary"] = "No usable angular fit."
        F.append(finding("error", "The spin couldn't be fitted", fit.get("reason", "the fit failed")
                         + ". Check every module pointed along its tangent during the run, and the gyro "
                           "reads the turn (the spin test checks both).", code="spinff.no_fit"))
        return _finish(report)
    kA_ang, kV_ang = fit["kA"], fit["kV"]
    lin = []
    for entry in reversed(history or []):
        lin = [m for m in (entry.get("modules") or {}).values() if m.get("ok") and m.get("kA", 0) > 0]
        if lin:
            break
    report["targets"] = [_grade("turning speed R²", fit["speed_r2"], A.SPEED_R2_MIN, lower_is_better=False),
                         _grade("turning acceleration R²", fit["accel_r2"], A.ACCEL_R2_MIN, lower_is_better=False)]
    if A.doubtful(fit):
        F.append(finding("warn", "The turning fit is doubtful", A.doubtful(fit) + " The moment of inertia comes from "
                         "kA, so run the spin again on clear carpet before using it.",
                         {"type": "run", "test": "spin_ff", "env": "FIELD"}, code="spinff.doubtful"))
    if not lin:
        report["summary"] = f"Angular kA {kA_ang:.3f} V/(rad/s²); the MOI needs the linear one from drive_ff."
        F.append(finding("warn", "Measure the drive feedforward on the floor first",
                         "The moment of inertia comes from comparing how hard the robot is to turn with how "
                         "hard it is to push, so it needs drive_ff's linear kA from the floor.",
                         {"type": "run", "test": "drive_ff", "env": "FIELD"}, code="spinff.needs_ff"))
        return _finish(report)
    kA_lin = A.median([m["kA"] for m in lin])
    kV_lin = A.median([m["kV"] for m in lin])
    scrub = (kV_ang / r) / kV_lin if r > 0 and kV_lin > 0 else float("nan")
    report["measured"].update(kA_lin=kA_lin, kV_lin=kV_lin, turn_vs_straight_kv=scrub)
    if A.finite(scrub) and abs(scrub - 1) > SCRUB_TOLERANCE:
        more = "more" if scrub > 1 else "less"
        F.append(finding("warn", f"Turning took {abs(scrub - 1) * 100:.0f}% {more} voltage per wheel speed "
                                 "than driving straight",
                         "Rolling along their tangents, the wheels should need the same voltage per ft/s as "
                         "driving straight. More means they scrub: modules not quite on their tangents, or "
                         "module positions in the config that don't match the robot (measure them in the "
                         "Calibrate tab). The MOI is still a fair estimate, but check that first.",
                         {"type": "troubleshoot", "symptom": "skew_when_rotating"}, code="spinff.scrub"))
    if mass_kg is None:
        report["summary"] = f"Angular kA {kA_ang:.3f}; the MOI needs the robot's mass."
        F.append(finding("warn", "Weigh the robot to get its moment of inertia",
                         "Save its weight in the Calibrate tab (the inspection weight plus bumpers and battery), "
                         "then re-open this run.", code="spinff.needs_weight"))
        return _finish(report)
    moi = mass_kg * r * kA_ang / kA_lin
    report["measured"]["moi_kg_m2"] = moi
    plausible = MOI_PLAUSIBLE[0] <= moi <= MOI_PLAUSIBLE[1]
    report["targets"].append(_grade("MOI plausible (1 = yes)", 1.0 if plausible else 0.0, 1.0,
                                    lower_is_better=False))
    est = f" (the estimate was {U.inertia(moi_estimate)})" if moi_estimate else ""
    assumed = "assumed" in (mass_source or "")
    report["summary"] = f"Moment of inertia {U.inertia(moi)}{est}, from {U.mass(mass_kg)}."
    if not plausible:
        F.append(finding("error", f"{U.inertia(moi)} is not a plausible moment of inertia",
                         f"FRC robots come out between {U.inertia(MOI_PLAUSIBLE[0])} and {U.inertia(MOI_PLAUSIBLE[1])}. Check the "
                         "linear kA came from a floor drive_ff run on this robot, and the mass.", code="spinff.moi_implausible"))
        return _finish(report)
    if assumed:
        # The moment of inertia scales with the mass it was worked out from: a guessed mass gives a
        # guessed MOI, and saving it would put a guess into every auto PathPlanner plans.
        F.append(finding("warn", f"Moment of inertia: {U.inertia(moi)}{est}, from an assumed {U.mass(mass_kg)}",
                         "It scales with the mass, and nobody has weighed the robot yet. Save its weight in "
                         "the Calibrate tab (the inspection weight plus bumpers and battery), then "
                         "re-open this run to save the moment of inertia.", code="spinff.moi_assumed"))
        return _finish(report)
    F.append(finding("warn",
                     f"Moment of inertia: {U.inertia(moi)}{est}",
                     "PathPlanner uses it for how hard the robot can start and stop turning. Save it to "
                     "slothtune.json, then copy it into PathPlanner (Settings, Robot Config, MOI), which "
                     f"takes it in kg·m²: {moi:.2f}.",
                     {"type": "config", "file": "slothtune.json", "path": ["robotMoiKgM2"],
                      "value": round(moi, 2)}, code="spinff.moi"))
    return _finish(report)


GYRO_DRIFT_MIN_S = 30.0  # one threshold everywhere: the health capture and Calibrate's minute


NO_DATA = "Nothing was measured"


def no_data_report(result):
    """A run that recorded nothing gets no score. An empty run must never read as a pass."""
    why = result.get("message") or "The run recorded no samples."
    return {"test": result.get("test"), "env": result.get("env", ""), "summary": "No usable data: " + why,
            "findings": [finding("error", NO_DATA, why
                                 + " Fix whatever stopped it (the message says), then run it again.", code="run.no_data")],
            "targets": [], "score": None, "cost": None, "next": None, "modules": {}}


WHEEL_TESTS = ("drive_step", "drive_ff", "straight", "heading", "maneuver", "slip", "spin", "spin_ff", "pdh_map")


MAX_STEP = 2.0
# A drive save keeps the measured feedforward too: it was applied live, and a reboot would lose it.
_SAVE_KEYS = {"steer_pid": ["Steer"], "drive_pid": ["Drive", "FF"]}


def _concrete(rep, gains, kw):
    """Makes every action something the command line can carry out as written:

    * a gain change is held to at most double or half the gain now (a gain at 0 may be set to its
      first value), and says so when it was held;
    * a file change carries the real value, not "toggle" or "x1.0123", when the robot's files are
      known;
    * a save names the gain groups ``save gains --keys`` takes.
    """
    gains = gains or {}
    for f in rep.get("findings") or []:
        a = f.get("action")
        if not a:
            continue
        if a.get("type") == "gains":
            held = []
            for k, v in list((a.get("values") or {}).items()):
                g = gains.get(k)
                if isinstance(g, (int, float)) and A.finite(g) and g > 0 and A.finite(v):
                    c = min(max(float(v), g / MAX_STEP), g * MAX_STEP)
                    if abs(c - v) > 1e-12:
                        a["values"][k] = float(f"{c:.6g}")
                        held.append(k.split("/")[-1])
            if held:
                a["clamped"] = True
                f["why"] = f["why"].rstrip() + (f" ({', '.join(held)} held to {MAX_STEP:g}× this run: one step of at "
                                                "most double or half. Run again and the advice continues.)")
        elif a.get("type") == "config":
            v = a.get("value")
            if v == "toggle" and kw.get("inverted_imu") is not None:
                a["value"] = not kw["inverted_imu"]
            elif isinstance(v, str) and v.startswith("x") and kw.get("wheel_d_in"):
                try:
                    a["value"] = round(kw["wheel_d_in"] * float(v[1:]), 4)
                except ValueError:
                    pass
            if a["value"] == "toggle" or (isinstance(a["value"], str) and a["value"].startswith("x")):
                # Without the robot's files the real value can't be worked out, and "x1.0163"
                # written as-is would be a string where YAGSL needs a number.
                f.pop("action", None)
                f["why"] = f["why"].rstrip() + " (Name the robot, --project, to get the exact value to write.)"
        elif a.get("type") == "save" and "keys" not in a:
            a["keys"] = _SAVE_KEYS.get(a.get("what"), [])
    return rep


def analyze(result, gains=None, **kw):
    """Picks the report for a test result (a dict from TestResult.to_json or a practice run), and
    adds what the run says about the battery to any test that spun the wheels."""
    rep = _concrete(_analyze_test(result, gains, **kw), gains, kw)
    outcome = result.get("outcome")
    if outcome and outcome != "DONE" and isinstance(rep.get("findings"), list):
        rep = _stopped(result, rep)
    if result.get("test") in WHEEL_TESTS and isinstance(rep.get("findings"), list) \
            and len((result.get("channels") or {}).get("t", [])) >= 5:
        kv = ks = None
        if result.get("test") == "drive_ff" and rep.get("env") != "BLOCKS":
            good = [f for f in (rep.get("modules") or {}).values() if f.get("ok")]
            if good:
                kv, ks = A.median([f["kV"] for f in good]), A.median([f["kS"] for f in good])
        b = battery.report(result, kv, ks, kw.get("max_speed"))
        rep["battery"] = b["battery"]
        rep["findings"].extend(b["findings"])
    if result.get("test") in WHEEL_TESTS and result.get("test") not in GYRO_TESTS and isinstance(rep.get("findings"), list):
        stuck = gyro_stuck(result)      # decision 603: this test doesn't use it; the next one may
        if stuck:
            rep["findings"].append(dict(stuck, level="warn"))
    for f in rep.get("findings") or []:
        if isinstance(f, dict) and not f.get("code"):
            f["code"] = auto_code(f.get("title"))   # decision 417: nothing a report says goes without one
    return rep


# Decision 403 (Black team 12-05): three feedforward runs the robot stopped after 3 to 5 s had already
# fitted kV within 1.5% of what the complete runs gave (R² 0.992 to 0.999 on 225 to 395 samples each).
# A stopped run's fit is kept when every wheel's passes this bar.
PART_R2, PART_SAMPLES = 0.99, 200


def partial_ff(rep):
    """Decision 403: ``{gain: value}`` from a drive_ff run that was stopped part-way, when every wheel's
    fit is good enough to keep; else None. On blocks kS and kV (the free wheel's), on the floor kA too."""
    fits = rep.get("modules") or {}
    if rep.get("test") != "drive_ff" or not fits:
        return None
    out = {}
    for name, f in fits.items():
        r2 = f.get("speed_r2", f.get("r2"))
        if not (f.get("ok") and isinstance(r2, (int, float)) and r2 >= PART_R2 and f.get("kV", 0) > 0
                and (f.get("samples") or 0) >= PART_SAMPLES and not A.doubtful(f)):
            return None
        out[f"FF/{name}/kS"] = round(max(0.0, f["kS"]), 4)
        out[f"FF/{name}/kV"] = round(f["kV"], 4)
        if "kA" in f and rep.get("env") != "BLOCKS":
            out[f"FF/{name}/kA"] = round(max(0.0, f["kA"]), 4)
    return out


def stopped_by_person(message):
    """A run a person stopped with ABORT (Esc, the button, the phone's bar): the robot says "Aborted
    from the laptop.", the auto-tuner "Stopped by ABORT.". Anything else stopped it for a reason."""
    from .contract import stop_code
    m = str(message or "")
    return (stop_code(m) == "ABORTED_BY_PERSON" and "lift check" not in m) or "Stopped by ABORT" in m


def _stopped(result, rep):
    """A run that was stopped part-way: no score, no gains to change, and the next step is to find
    out why it stopped. What it did measure stays, for reading only."""
    why = result.get("message") or "it was stopped before the end"
    kept = partial_ff(rep) if not result.get("practice") else None   # decision 403, before the advice is cleared
    if stopped_by_person(why):
        # Only a fault seen in what it did record stays (it points to Troubleshoot: a wheel driving
        # backwards, a pod that ignored its setpoint), since that may be why they pressed ABORT. Gain
        # advice ("Raise kP 40%"), a fit that failed and a kV range judge a test the person cut short.
        rep["findings"] = [f for f in rep["findings"] if (f.get("action") or {}).get("type") == "troubleshoot"]
    for f in rep["findings"]:
        f.pop("action", None)
    if stopped_by_person(why):
        # Pressing ABORT was the right call, not a fault: one calm line, no red ERROR, and nothing
        # about what it failed to measure (decision 152). Red stays for real faults.
        stop = finding("info", "Stopped by you (ABORT)",
                       "Nothing changed: it has no score, changes no gains and counts toward no step. "
                       "Run it again when you are ready.", {"type": "stop", "reason": why, "by": "person"}, code="run.aborted")
        rep["findings"] = [stop] + [f for f in rep["findings"] if f.get("title") != NO_DATA]
        rep.update(targets=[], score=None, cost=None, next=stop, summary="Stopped by you (ABORT). Nothing changed.")
        return rep
    stop = finding("error", f"Stopped before it finished: {why}",
                   "Its numbers cover only part of the test, so they can't be scored or used to change "
                   "gains. Find out why it stopped (the reason above), fix that, and run it again.",
                   {"type": "stop", "reason": why}, code="run.stopped")
    rep["findings"].insert(0, stop)
    if kept:
        kvs = [v for k, v in kept.items() if k.endswith("/kV")]
        rep["partial_ff"] = kept
        rep["findings"].insert(1, finding(
            "ok", f"It had already measured the feedforward: kV {min(kvs):.3g} to {max(kvs):.3g}",
            "Every wheel's fit was complete enough to keep before the run stopped (each explains "
            f"{PART_R2:.0%} or more of what it measured, on {PART_SAMPLES} samples or more). Apply it live "
            "and the drive PID is tuned on a feedforward that fits; still find out why the run stopped."
            + (" On blocks these are the free wheels' numbers: live only, not ones to save."
               if rep.get("env") == "BLOCKS" else ""),
            {"type": "gains", "values": kept}, code="run.partial_ff"))
    rep["targets"] = []
    rep["score"] = None
    rep["cost"] = None
    rep["next"] = stop
    rep["summary"] = "Stopped: " + why
    return rep


# Decision 603: a working gyro never sits on one exact number. The fewest different headings in any of this
# team's real runs is 7, from a robot standing on blocks for a few seconds.
STUCK_SAMPLES, STUCK_S = 100, 1.5
GYRO_TESTS = ("straight", "spin", "heading", "maneuver", "spin_ff")     # judged by the heading


def _stuck(t, xs):
    """Whether a recorded reading never changed at all, over long enough to tell. None counts as no reading."""
    return (len(t) >= STUCK_SAMPLES and len(xs) >= STUCK_SAMPLES and t[-1] - t[0] >= STUCK_S
            and len({x for x in xs if x is not None and A.finite(x)}) <= 1)


# Decision 608: the longest a real heading has held one exact number with the wheels turning is 0.46 s, on blocks.
GYRO_HELD_S = 1.0


def _gyro_froze(ch):
    """The finding for a gyro that worked and then held one exact number while the wheels turned, or None."""
    t, h = ch.get("t") or [], ch["heading"]
    vs = [ch[f"m{i}.v"] for i in _modules_in(ch, "v")]
    if not vs or len(h) != len(t):
        return None
    rolls = lambda k: A.median([abs(v[k]) if k < len(v) and v[k] is not None and A.finite(v[k]) else 0.0 for v in vs]) > FROZEN_MPS  # noqa: E731
    for a, b in _held(h):
        if t[b] - t[a] >= GYRO_HELD_S and sum(map(rolls, range(a, b + 1))) > 0.9 * (b - a + 1):
            return finding(
                "error", f"The gyro stopped changing {t[a] - t[0]:.1f} s into the test",
                f"It held one exact number for {t[b] - t[a]:.1f} s while the wheels turned. A working gyro's last digits move even "
                "when the robot drives perfectly straight, so the robot code had stopped getting fresh readings: check the gyro's "
                "power and its CAN or USB cable, and tug each connector. Nothing that uses the heading can be judged from this run.",
                {"type": "troubleshoot", "symptom": "gyro"}, code="gyro.froze")
    return None


def gyro_stuck(result):
    """The finding for a gyro that never changed during a run on the real robot, or None. The robot stops a
    test by itself when the gyro says it is disconnected; this is one that says it is fine."""
    ch = result.get("channels") or {}
    h = ch.get("heading")
    if not h or result.get("practice") or result.get("env") == "SIM":
        return None
    if not _stuck(ch.get("t") or [], h):
        return _gyro_froze(ch)
    at = next((x for x in h if x is not None and A.finite(x)), None)
    return finding(
        "error", "The gyro never changed" + (f": it read {at:.1f}° for the whole run" if at is not None else ": it gave no heading"),
        "Even on a robot standing still the last digits of a working gyro's reading move. One exact number all through "
        "means the robot code is not getting fresh readings: check the gyro's power and its CAN or USB cable, and that "
        "the imu type and id in swervedrive.json are this gyro's. Nothing that uses the heading can be judged until it moves.",
        {"type": "troubleshoot", "symptom": "gyro"}, code="gyro.stuck")


# Decision 607: a pod that is moving never sends one exact number twenty times over. In 182 real runs the longest
# such stretch while it should have been moving is 0.085 s (steering) and none at all (drive speed).
FROZEN_STEER_S, FROZEN_DRIVE_S, FROZEN_MIN = 0.4, 0.5, 10
FROZEN_STEP_DEG, FROZEN_MPS = 8.0, 0.3


def _held(xs):
    """``(first, last)`` of each stretch of ``xs`` that is one exact number, or no number."""
    same = lambda a, b: a == b or not (A.finite(a) or A.finite(b))  # noqa: E731
    xs, a = [x if x is not None else float("nan") for x in xs], 0
    for k in range(1, len(xs) + 1):
        if k == len(xs) or not same(xs[k], xs[a]):
            if k - a >= FROZEN_MIN:
                yield a, k - 1
            a = k


def pods_frozen(result):
    """The finding for swerve modules whose readings stopped changing while they should have been moving, or
    None: ``part`` names them. The robot stops a test when the gyro goes quiet, not when a pod does, and the
    steering score takes the middle of its steps, so half of them could be frozen and it said 99."""
    ch, test = result.get("channels") or {}, result.get("test")
    if result.get("practice") or result.get("env") == "SIM" or test in ("slip", "capture", "pdh_map"):
        return None
    t, kind = ch.get("t") or [], "steer" if test == "steer_step" else "v"
    pods = [i for i in _modules_in(ch, kind) if len(ch[f"m{i}.{kind}"]) == len(t)]
    speed = lambda xs, k: abs(xs[k]) if k < len(xs) and xs[k] is not None and A.finite(xs[k]) else 0.0  # noqa: E731
    out = {}
    for i in pods:
        sp = ch.get(f"m{i}.sp") or []
        others = [ch[f"m{j}.v"] for j in pods if j != i] if kind == "v" else []
        for a, b in _held(ch[f"m{i}.{kind}"]):
            if kind == "steer":
                turn = next((k for k in range(a + 1, min(b + 1, len(sp))) if None not in (sp[k], sp[k - 1])
                             and abs((sp[k] - sp[k - 1] + 180) % 360 - 180) >= FROZEN_STEP_DEG), None)
                if turn is not None and t[b] - t[turn] >= FROZEN_STEER_S:
                    out[i] = t[turn]
            elif t[b] - t[a] >= FROZEN_DRIVE_S:
                # Moving: most of the others roll, or (a pod on its own) it was told to.
                on = sum(1 for k in range(a, b + 1) if (A.median([speed(o, k) for o in others]) if len(others) >= 2
                                                        else speed(sp, k)) > FROZEN_MPS)
                if on > 0.9 * (b - a + 1):
                    out[i] = t[a]
            if i in out:
                break
    if not out:
        return None
    names = _module_names(result, max(out) + 1)
    who = [names[i] for i in out]
    when = "; ".join(f"{names[i]} from {s - t[0]:.1f} s" for i, s in out.items())
    many = len(who) > 1
    return finding(
        "error", f"{', '.join(who)} stopped sending {'steering angles' if kind == 'steer' else 'wheel speeds'} during the test",
        f"The reading stayed on one exact number while the pod should have been moving ({when}). Even a jammed pod's last "
        f"digits move, so the robot had stopped hearing from {'those controllers' if many else 'that controller'}: look at its "
        "status light, then its CAN and power connectors (tug each one). Nothing in this run is scored, since the robot was "
        "driving on a pod it couldn't read.",
        {"type": "troubleshoot", "symptom": "motor_dead"}, code="pod.frozen", part=who if many else who[0])


def _analyze_test(result, gains=None, **kw):
    test = result.get("test")
    if len((result.get("channels") or {}).get("t", [])) < 5:
        return no_data_report(result)
    if test in WHEEL_TESTS or test == "steer_step":
        stuck = (gyro_stuck(result) if test in GYRO_TESTS else None) or pods_frozen(result)
        if stuck:
            return {"test": test, "env": result.get("env", ""), "summary": stuck["title"] + ". Not scored.", "findings": [stuck],
                    "targets": [], "score": None, "cost": None, "next": stuck, "modules": {}}
    if test == "steer_step":
        return steer_report(result, gains, known_slack=kw.get("steer_backlash"),
                            **{k: v for k, v in kw.items() if k in ("current_limit", "tried", "encoder_warn_deg")})
    if test == "drive_backlash":   # decision 198
        return drive_backlash_report(result, wheel_d_in=kw.get("wheel_d_in"), drive_gear=kw.get("drive_gear"))
    if test == "drive_step":
        return drive_report(result, gains, **{k: v for k, v in kw.items()
                                              if k in ("current_limit", "drive_kind", "wheel_d_in", "drive_backlash")})
    if test == "drive_ff":
        history = kw.get("history")
        if history is None and not result.get("practice"):
            from . import runs
            history = runs.ff_history((result.get("robot") or {}).get("name"),
                                      result.get("env") == "BLOCKS", before=result.get("saved"),
                                      exclude=result.get("_file"), env=result.get("env") or None)
        return feedforward_report(result, gains, history, ctx=kw)
    if test == "spin":
        return spin_report(result)
    if test == "heading":
        return heading_report(result, gains)
    if test == "straight":
        return straight_report(result, kw.get("measured_forward_m"), kw.get("measured_lateral_m"))
    if test == "maneuver":
        return maneuver_report(result, kw.get("measured_forward_m"), kw.get("measured_lateral_m"),
                               kw.get("measured_heading_deg"))
    if test == "capture":
        return health_report(result)
    if test == "slip":
        return slip_report(result, kw)
    if test == "pdh_map":
        return pdh_map_report(result)
    if test == "motor_test":
        from . import bringup
        return bringup.motor_test_report(result, kw.get("design"))
    if test == "sensors":
        from . import bringup
        return bringup.sensors_report(result, kw.get("design"))
    if test == "can_load":
        from . import wiring
        return wiring.can_load_report(result)
    if test == "system_step":
        from . import systems
        return systems.step_report(result, kw.get("systems"), gains)
    if test == "system_limits":
        from . import systems
        return systems.limits_report(result)
    if test == "system_home":
        from . import systems
        return systems.home_report(result)
    if test == "system_id":
        from . import systems
        name = systems._system_note(result)[0]
        facts = result.get("mechanism") or {}   # decision 521: what the robot said of it as it ran
        return systems.id_report(result, (kw.get("systems") or {}).get(name), facts.get("registered"), facts.get("motor"))
    if test in ("system_piece", "system_hold"):
        from . import piecesense
        rep = piecesense.calibration_report(result) if test == "system_piece" else piecesense.hold_report(result)
        rep["save"] = [{"file": f, "path": list(p), "value": v} for f, p, v in piecesense.edits(rep.get("suggest"))
                       if result.get("env") != "SIM"]     # decision 537: a simulator's number never reaches a robot's file
        return rep
    if test == "spin_ff":
        history = kw.get("history")
        if history is None and not result.get("practice"):
            from . import runs
            history = runs.ff_history((result.get("robot") or {}).get("name"), False,
                                      before=result.get("saved"), exclude=result.get("_file"),
                                      env=result.get("env") or None)
        return spin_ff_report(result, history, kw.get("mass_kg"), kw.get("mass_source", ""),
                              kw.get("moi_estimate"))
    return {"test": test, "summary": "No analysis for this test.", "findings": [], "targets": [],
            "next": None, "score": None}
