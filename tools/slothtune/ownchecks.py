"""Decision 570: the team's own checks, run on every match log.

Sloth Tune looks for the troubles it knows. A team learns others from its own robot: the arm's current over 40 A
for a second is the belt again. A check is one number or on/off value the robot logs, a limit, how long it must
stay past it, and when to look. After the match runs each on every log and follows it from match to match.

They live in slothtune.json (``logChecks``), like the team's match checks, so they go where the robot code goes::

    {"id": "arm-belt", "name": "Arm belt slipping", "key": "/RealOutputs/Arm/Current", "op": "over", "value": 40,
     "for_s": 1.0, "when": "enabled", "level": "bad", "do": "Tighten the belt."}
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re

from . import logsummary as L, wpilog

OPS = {"over": "over", "under": "under", "on": "on", "off": "off"}
WHEN = {"enabled": "while enabled", "auto": "in auto", "teleop": "in teleop", "any": "at any time"}
LEVELS = ("bad", "warn")
SHORT = ("/RealOutputs/",)              # left off a name on the page
GETTERS = {"boolean": "getBoolean", "int64": "getInteger", "double": "getDouble", "float": "getFloat"}
MOST, EVENTS, KEYS = 30, 50, 2000       # checks a robot, times kept a log, names offered
DS = "/DriverStation/"
_MEMO = {}              # {a kept answer's file: the answer}: a season asks for hundreds each time it is shown
VERSION = 3             # bump when an answer changes: kept ones are worked out again


def label(key):
    return next((key[len(p):] for p in SHORT if key.startswith(p)), key.lstrip("/"))


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def clean(raw):
    """``(check, errors)``: one check as it is kept, or what is wrong with it."""
    raw = raw if isinstance(raw, dict) else {}
    text = lambda k, n: re.sub(r"\s+", " ", str(raw.get(k) or "")).strip()[:n]  # noqa: E731
    c = {"id": re.sub(r"[^a-z0-9]+", "-", (text("id", 60) or text("name", 60)).lower()).strip("-"), "name": text("name", 60),
         "key": text("key", 200), "op": raw.get("op"), "when": raw.get("when") or "enabled", "level": raw.get("level") or "warn",
         "do": text("do", 300)}
    errors = []
    if not c["name"] or not c["id"]:
        errors.append("Give it a name.")
    if not c["key"].startswith("/"):
        errors.append("Pick what to watch from the list.")
    if c["op"] not in OPS:
        errors.append("Pick over, under, on or off.")
    elif c["op"] in ("over", "under"):
        c["value"] = _num(raw.get("value"))
        if c["value"] is None:
            errors.append("The limit has to be a number.")
    c["for_s"] = _num(raw.get("for_s") or 0)
    if c["for_s"] is None or not 0 <= c["for_s"] <= 150:
        errors.append("How long has to be from 0 to 150 seconds.")
    if c["when"] not in WHEN:
        errors.append("Pick when to look.")
    if c["level"] not in LEVELS:
        errors.append("Pick Fix or Check.")
    return c, errors


def of(tune):
    """The checks in slothtune.json that can be run, each ID once."""
    out = {}
    for raw in ((tune or {}).get("logChecks") or []) if isinstance((tune or {}).get("logChecks"), list) else []:
        c, errors = clean(raw)
        if not errors:
            out.setdefault(c["id"], c)
    return list(out.values())[:MOST]


def words(c):
    """"Arm/Current over 40 for 1 s or more, while enabled"."""
    limit = f"{OPS[c['op']]} {c['value']:g}" if c["op"] in ("over", "under") else OPS[c["op"]]
    return f"{label(c['key'])} {limit}" + (f" for {c['for_s']:g} s or more" if c["for_s"] else "") + f", {WHEN[c['when']]}"


def _scan(path, keep):
    """``(series, starts)``: the numbers and on/off values whose name ``keep`` takes, and every such name's type."""
    reader, _ = wpilog.open_reader(path)
    ids, out, types = {}, L.Series(), {}
    for rec in reader:
        if rec.isStart():
            d = wpilog.start_of(rec)
            if d is None:       # damaged: the rest is still read (decision 586)
                continue
            if d.type in GETTERS and not d.name.startswith((L.REPLAY_PREFIX, "/RealMetadata/")):
                types[d.name] = d.type
                if keep(d.name):
                    ids[d.entry] = (d.name, GETTERS[d.type])
            elif d.name == DS + "RobotMode":        # AdvantageKit 2027 says auto here (wpilog.old_names)
                ids[d.entry] = (d.name, "getString")
            continue
        got = None if rec.isControl() else ids.get(rec.getEntry())
        if got:
            try:
                out.setdefault(got[0], []).append((rec.getTimestamp() / 1e6, getattr(rec, got[1])()))
            except Exception:  # noqa: BLE001 - a malformed record is skipped, not fatal
                continue
    wpilog.old_names(out)
    L.own_clock(out)            # decision 624
    return out, types


MODES = (DS + "Enabled", DS + "Autonomous", DS + "RobotMode")


def windows(ph, when, end):
    if when == "any":
        return [(0.0, end)]
    return [(a, b) for a, b, mode in ph if mode == when or (when == "enabled" and mode != "disabled")]


def _held(points, a, b):
    """Every value held at some moment from ``a`` to ``b``: the one it came in with too."""
    return [v for i, (t, v) in enumerate(points) if t < b and (i + 1 == len(points) or points[i + 1][0] > a)]


def spans(points, c, wins, end):
    """``[(t, seconds, worst value)]``: each stretch past the limit, inside ``wins``. The log keeps a value when it
    changes, so each holds until the next."""
    test = {"over": lambda v: v > c["value"], "under": lambda v: v < c["value"], "on": bool, "off": lambda v: not v}[c["op"]]
    worst = min if c["op"] == "under" else max
    runs, cur = [], None
    for i, (t, v) in enumerate(points):
        t1 = points[i + 1][0] if i + 1 < len(points) else end
        bad = (isinstance(v, bool) or math.isfinite(v)) and test(v)
        if bad and cur:
            cur[1], cur[2] = t1, cur[2] + [(t, v)]
        elif bad:
            cur = [t, t1, [(t, v)]]
            runs.append(cur)
        else:
            cur = None
    out = []
    for a, b, vals in runs:
        for wa, wb in wins:
            t0, t1 = max(a, wa), min(b, wb)
            if t1 <= t0 or t1 - t0 < c["for_s"] - 1e-6:
                continue
            out.append((t0, t1 - t0, worst(_held(vals, t0, t1))))
    return sorted(out)


def _s(s):
    """Seconds as said: a loop or two isn't "0.0 s"."""
    return f"{s:.1f} s" if s >= 0.1 else f"{s:.2f} s"


def judge(series, checks):
    """``{id: {"has", "count", "events": [{"text", "value"}]}}`` for one log."""
    ph = L.phases(series)
    end = max((s[-1][0] for s in series.values() if s), default=0.0)
    out = {}
    for c in checks:
        pts = series.get(c["key"])
        if not pts:
            out[c["id"]] = {"has": False, "count": 0, "events": []}
            continue
        got = spans(pts, c, windows(ph, c["when"], end), end)
        onoff = c["op"] in ("on", "off")
        out[c["id"]] = {"has": True, "count": len(got), "events": [
            {"text": f"{L._when(t, ph)}: " + (f"{c['op']} for {_s(s)}" if onoff else f"{v:.4g} at {'least' if c['op'] == 'under' else 'most'}, for {_s(s)}"),
             "value": None if onoff else float(v)} for t, s, v in got[:EVENTS]]}
    return out


def _kept(path, c, cache):
    st = os.stat(path)
    rule = {k: c.get(k) for k in ("key", "op", "value", "for_s", "when")}
    raw = f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}|own{VERSION}|{json.dumps(rule, sort_keys=True)}"
    return os.path.join(cache, "own_" + hashlib.sha1(raw.encode()).hexdigest()[:20] + ".json")


def none(checks):
    """What a log that can't be read says: nothing, about each."""
    return {c["id"]: {"has": False, "count": 0, "events": []} for c in checks}


def run(path, checks, cache=None, kept_only=False):
    """:func:`judge` for a log file. Each answer is kept beside After the match's reads, so a new check reads the
    logs once and the others aren't read again. ``kept_only``: None instead of reading the log."""
    out, left = {}, []
    for c in checks:
        try:
            kept = _kept(path, c, cache)
            if kept not in _MEMO:
                with open(kept, encoding="utf-8") as fh:
                    _MEMO[kept] = json.load(fh)
            out[c["id"]] = _MEMO[kept]
        except (OSError, ValueError, TypeError):
            left.append(c)
    if left and kept_only:
        return None
    if left:
        want = {c["key"] for c in left}
        series, _ = _scan(path, lambda n: n in want or n in MODES)
        for cid, got in judge(series, left).items():
            out[cid] = got
            if cache:
                try:
                    os.makedirs(cache, exist_ok=True)
                    with open(_kept(path, next(c for c in left if c["id"] == cid), cache), "w", encoding="utf-8") as fh:
                        json.dump(got, fh)
                except OSError:
                    pass
    return out


def names(path):
    """What a log has to watch: ``[{"key", "label", "onoff", "min", "max"}]``, by name. ``min`` and ``max`` over the
    time the robot was enabled (over the whole log when it never was)."""
    series, types = _scan(path, lambda n: True)
    ph = L.phases(series)
    end = max((s[-1][0] for s in series.values() if s), default=0.0)
    wins = windows(ph, "enabled", end) or [(0.0, end)]
    out = []
    for key in sorted(types, key=lambda k: label(k).lower()):
        pts = series.get(key)
        if not pts or key == "/Timestamp" or key.startswith(DS + "Joystick"):
            continue
        row = {"key": key, "label": label(key), "onoff": types[key] == "boolean", "min": None, "max": None}
        if not row["onoff"]:
            vals = [v for a, b in wins for v in _held(pts, a, b) if math.isfinite(v)]
            if vals:
                row["min"], row["max"] = float(min(vals)), float(max(vals))
        out.append(row)
    return out[:KEYS]
