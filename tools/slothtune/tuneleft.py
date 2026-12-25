"""Decision 415: the tune that stopped short, kept so one press carries on from it.

Black team's 12-05 session ran for 222 minutes and its runs took 20 of them. Most of the rest went to
stops (a robot restart, a stopped run, an ABORT), and after each one the tune began again at its first
stage with the robot back on its saved gains. What a stopped tune had reached is kept here, one record
for each robot: the choices it was started with, the stage it was in, and the gains it had put on the
robot. Carry on starts a new tune from there: the gains go back on the robot, the stages already done
are left alone, and the search counts the earlier rounds as tried (decision 405).

The record sits with the runs, on this laptop only. Nothing in it is a secret and nothing here moves
a robot."""

from __future__ import annotations

import json
import math
import os
import threading
import time

from . import runs

PATH = os.path.join(runs.DATA, "tune_left.json")
HOURS = 12   # older than this it isn't offered: the robot, its battery and the room have moved on
KEYS = ("loop", "full", "shared", "repeats", "explore", "ff_first", "method", "levels", "until_met", "rounds")
TUNED = ("Steer/", "Drive/", "FF/", "Pod/", "Heading/")
NAME = {"steer": "Steering", "drive": "Drive"}
_LOCK = threading.Lock()


def _read():
    try:
        with open(PATH, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    os.replace(tmp, PATH)


def _numbers(gains):
    return {k: v for k, v in (gains or {}).items()
            if k.startswith(TUNED) and isinstance(v, (int, float)) and math.isfinite(v)}


def record(tuner, body, env, clock=time.time):
    """What a stopped tune had reached. ``tuner``: any of autotune's; ``body``: what it was started with;
    ``env``: FIELD or BLOCKS. The gains are the ones the robot runs now (a tune ends on its best), unless
    the robot has gone or restarted since the last round: then the ones that round ran on, with each
    pod's best over them."""
    runner = getattr(tuner, "runner", None)
    up, boot = getattr(runner, "connected", None), getattr(runner, "boot", None)
    live = {}
    try:
        if (up is None or up()) and (boot is None or boot() == getattr(runner, "held_boot", None)):
            live = _numbers(runner.gains())
    except Exception:  # noqa: BLE001 - no robot to ask: what the last round ran on
        live = {}
    stages = getattr(tuner, "STAGES", None)
    gains = live
    if not gains:
        gains = dict(getattr(runner, "held", None) or {})
        if not stages:
            try:
                gains.update(_numbers(tuner.best_gains()))
            except Exception:  # noqa: BLE001 - a tuner with no best yet
                pass
    rec = {"when": clock(), "env": env, "body": {k: body[k] for k in KEYS if k in (body or {})}, "gains": gains,
           "why": str(getattr(tuner, "message", "") or "")[:300], "round": int(getattr(tuner, "round", 0) or 0)}
    if stages:
        i = max(0, min(int(getattr(tuner, "stage", 0) or 0), len(stages) - 1))
        rec.update(stage=i, stage_title=stages[i]["title"], stage_count=len(stages),
                   stages=[{"state": d.get("state"), "summary": d.get("summary", "")} for d in tuner.done],
                   flags=tuner.carry_flags())
    return rec


def save(robot, rec):
    if not robot:
        return
    with _LOCK:
        d = _read()
        d[robot] = rec
        _write(d)


def clear(robot, full=None, loop=None):
    """Forgets a robot's record. With ``full`` given, only one of that kind: a steering tune that finishes
    doesn't forget a Tune everything that stopped."""
    with _LOCK:
        d = _read()
        b = (d.get(robot) or {}).get("body")
        if b is None:
            return
        if full is not None and (bool(b.get("full")) != bool(full) or (not full and b.get("loop") != loop)):
            return
        d.pop(robot)
        _write(d)


def load(robot, clock=time.time):
    """A robot's record, or None: none kept, or older than HOURS."""
    if not robot:
        return None
    with _LOCK:
        rec = _read().get(robot)
    if not isinstance(rec, dict) or not isinstance(rec.get("when"), (int, float)) \
            or clock() - rec["when"] > HOURS * 3600:
        return None
    return rec


def summary(rec, clock=time.time):
    """The record in words, for the page: what carrying on would do, and why the tune stopped."""
    b = rec.get("body") or {}
    mins = max(0, int((clock() - rec["when"]) / 60))
    ago = "just now" if mins < 1 else f"{mins} min ago" if mins < 90 else f"{mins / 60:.0f} h ago"
    if b.get("full"):
        n = int(rec.get("stage") or 0) + 1
        title = f"Tune everything, from stage {n} of {rec.get('stage_count', '?')} ({rec.get('stage_title', '')})"
        short = f"Carry on from stage {n}"
    else:
        title = (f"{NAME.get(b.get('loop'), 'Auto')} auto-tune, from the gains it had reached"
                 + (f" by round {rec['round']}" if rec.get("round") else ""))
        short = "Carry on from its gains"
    return {"title": title, "short": short, "ago": ago, "why": rec.get("why") or "", "full": bool(b.get("full")),
            "loop": b.get("loop"), "shared": bool(b.get("shared")), "env": rec.get("env"),
            "gains": len(rec.get("gains") or {})}
