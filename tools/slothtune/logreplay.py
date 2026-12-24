"""A match log played back through the laptop's live checks (decision 126).

Troubleshoot's Run diagnostics judges what the robot is doing now. With a log, it judges what the
robot did: every loop of an AdvantageKit ``.wpilog`` becomes the same snapshot
:meth:`link.RobotLink.live` returns (wheel angles and speeds asked and measured, drive current,
motor temperatures, the motor guard's stage and flags, battery voltage, enabled or not), fed to
:class:`monitor.Monitor` on the log's own clock, so every hold time is the one the live checks use.
The robot's own checks (ModuleWatch) were logged as they started; those come straight from the log.

What a log doesn't carry stays unknown rather than guessed: the steering motor's own encoder (so
"encoders disagree" is the robot's own check or nothing), the gyro's status and the controllers'
fault words. A simulator's log is replayed too, and says so: its motors are not real ones.
"""

from __future__ import annotations

import bisect

from . import logsummary as L
from . import monitor

NAN = float("nan")
ORDER = ("frontleft", "frontright", "backleft", "backright")
M = "/RealOutputs/Motors/"


class _Cursor:
    """The last value logged at or before a time (AdvantageKit logs a value only when it changes)."""

    def __init__(self, series):
        self.t = [t for t, _ in series or []]
        self.v = [v for _, v in series or []]

    def at(self, t, default=None):
        i = bisect.bisect_right(self.t, t) - 1
        return self.v[i] if i >= 0 else default


def module_names(series, names=None):
    """The modules in the order the log's SwerveStates list them: the project's order when given
    (the robot logs them in its own module order), else the standard four from the motors' names."""
    if names:
        return list(names)
    drives = [m[:-len(" drive")] for m in L.motors_in(series) if m.endswith(" drive")]
    ordered = [n for n in ORDER if n in drives] + sorted(n for n in drives if n not in ORDER)
    if ordered:
        return ordered
    rows = next((row for _, row in L.wheel_states(series)), [])
    return [f"module {i + 1}" for i in range(len(rows))]


def loop_times(series):
    """The robot's loops: AdvantageKit's own timestamp entry, else every logged wheel state."""
    t = [ts for ts, _ in series.get("/Timestamp") or []]
    if len(t) < 2:
        t = sorted({ts for ts, _ in series.get(L.MEASURED) or []}
                   | {ts for ts, _ in series.get("/RealOutputs/LoggedRobot/FullCycleMS") or []})
    return t


def frames(series, names=None):
    """Yields ``(t, live)`` per robot loop: what :meth:`link.RobotLink.live` would have returned."""
    names = module_names(series, names)
    n = len(names)
    meas, sp = _Cursor(L.wheel_states(series)), _Cursor(L.wheel_states(series, L.SETPOINTS))
    enabled, auto = _Cursor(series.get("/DriverStation/Enabled")), _Cursor(series.get("/DriverStation/Autonomous"))
    estop = _Cursor(series.get("/DriverStation/EmergencyStop"))
    batt = _Cursor(series.get("/SystemStats/BatteryVoltage"))
    yaw = _Cursor(series.get("/RealOutputs/Drive/GyroYawDeg"))
    motors = L.motors_in(series)
    cur = {(m, k): _Cursor(series.get(f"{M}{m}/{k}")) for m in motors for k in ("Amps", "TempC", "Stage", "Flags")}

    def num(m, k, t):
        v = cur[(m, k)].at(t) if (m, k) in cur else None
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else NAN

    for t in loop_times(series):
        mrow, srow = meas.at(t), sp.at(t)
        if mrow is None:
            continue
        mrow = list(mrow)[:n] + [(NAN, NAN)] * (n - len(mrow))
        srow = list(srow or [])[:n]
        srow += [(NAN, NAN)] * (n - len(srow))
        mode = ("ESTOP" if estop.at(t) else "DISABLED" if not enabled.at(t) else
                "AUTO" if auto.at(t) else "TELEOP")
        live = {
            "steer": [a for _, a in mrow], "steer_sp": [a for _, a in srow],
            "steer_motor": [NAN] * n, "v": [s for s, _ in mrow], "v_sp": [s for s, _ in srow],
            "pos": [], "abs_issue": [NAN] * n, "faults": [""] * n, "gyro": [],
            "drive_amps": [num(f"{x} drive", "Amps", t) for x in names],
            "drive_temp": [num(f"{x} drive", "TempC", t) for x in names],
            "steer_temp": [num(f"{x} steer", "TempC", t) for x in names],
            "motors": [{"name": m, "stage": cur[(m, "Stage")].at(t) or "OK", "cause": "",
                        "flags": cur[(m, "Flags")].at(t) or "", "temp": num(m, "TempC", t)} for m in motors],
            "bus": batt.at(t, NAN), "heading": yaw.at(t, NAN), "mode": mode, "t": t, "watch": [],
        }
        yield t, live


def robot_flags(series):
    """The robot's own checks as they started in the log (SlothTune/Watch/<who>/<check> counts
    episodes): one flag per check and who, with when it first started."""
    out = {}
    base = "/RealOutputs/SlothTune/Watch/"
    for key in sorted(k for k in series if k.startswith(base)):
        who, _, name = key[len(base):].rpartition("/")
        rule = monitor.ROBOT_LOG_NAMES.get(name)
        if not rule:
            continue
        starts = L._increments(series.get(key))
        if not starts:
            continue
        module = None if who in ("", "Robot") else who
        out[(rule, module)] = {"rule": rule, "module": module, "symptom": monitor.RULES[rule][0],
                               "text": monitor.sentence(rule, module), "detail": "", "since": starts[0][0],
                               "count": len(starts), "source": "robot"}
    return out


def replay(series, names=None, drive_current_limit=40.0):
    """Every flag the live checks raised over the log, and the robot's own: ``{"flags", "loops",
    "enabled_s", "duration_s", "simulated", "replayed", "names"}``. A flag carries ``since`` (log
    seconds it first held), ``count`` (times it was raised) and ``detail`` from its worst moment
    (the first time it held)."""
    clock = [0.0]
    mon = monitor.Monitor(drive_current_limit=drive_current_limit, clock=lambda: clock[0])
    names = module_names(series, names)
    seen, loops, enabled_s, last = {}, 0, 0.0, None
    active_before = set()
    for t, live in frames(series, names):
        clock[0] = t
        loops += 1
        if last is not None and live["mode"] not in ("DISABLED", "ESTOP") and t - last < 0.5:
            enabled_s += t - last
        last = t
        now = set()
        for f in mon.update(live, names):
            key = (f["rule"], f["module"])
            now.add(key)
            if key not in seen:
                seen[key] = dict(f, count=0, source="log")
            if key not in active_before:
                seen[key]["count"] += 1
        active_before = now
    for key, f in robot_flags(series).items():
        seen.setdefault(key, f)
    flags = sorted(seen.values(), key=lambda f: (f["since"], f["rule"]))
    end = max((s[-1][0] for s in series.values() if s), default=0.0)
    return {"flags": flags, "loops": loops, "enabled_s": enabled_s, "duration_s": end, "names": names,
            "simulated": bool(getattr(series, "simulated", False)),
            "replayed": bool(getattr(series, "replayed", False))}


def diagnostics(series, lint=(), names=None, drive_current_limit=40.0):
    """Run diagnostics on a log: the robot's files (``lint``) and every flag the log raised, swept
    across every problem (:func:`diagnose.sweep`). No network check: a log can't say how this laptop
    reaches the robot. Findings from the log have source "log"."""
    from . import diagnose

    rep = replay(series, names, drive_current_limit)
    findings = diagnose.sweep(lint, rep["flags"], None)
    for f in findings:
        if f.get("source") == "robot":
            f["source"] = "log"
    first = {}
    for fl in rep["flags"]:
        words = " ".join(x for x in (fl.get("module"), fl.get("text") or fl["rule"]) if x)
        first.setdefault(words, fl["since"])
    for f in findings:
        ts = [first[e] for e in f.get("evidence") or () if e in first]
        if ts:
            f["at_s"] = min(ts)
    rep["findings"] = findings
    return rep


def describe(rep):
    """One line on what was replayed, and never "no checks raised" for a log that gave them nothing to read."""
    if not rep["loops"]:
        return ("This log has no wheel states (SwerveStates/Measured), so the live checks had nothing to read: "
                "it says nothing about the robot either way.")
    if rep["enabled_s"] <= 0:
        return "The robot was never enabled in this log, so the live checks had nothing to judge."
    mins = rep["duration_s"] / 60
    kind = "a simulator's log" if rep["simulated"] else "the log"
    return (f"Replayed {kind}: {rep['loops']} robot loops over {mins:.1f} min, enabled "
            f"{rep['enabled_s']:.0f} s; {len(rep['flags'])} check{'' if len(rep['flags']) == 1 else 's'} raised.")
