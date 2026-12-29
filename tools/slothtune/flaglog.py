"""Decision 424: a record of what the live watch flagged and what Troubleshoot found.

Until now both lived only in memory: a flag was gone a second after its condition cleared, and a
Troubleshoot walk-through was forgotten when the page closed. So "this wheel has dropped out on four
of the last five days" could not be said, and neither could "the same cause was found last week".

Two small files beside the runs (``data/``), one line each:

- ``live_flags.jsonl``: an EPISODE of one flag on one robot: when it began, how many times it was
  raised before it stayed clear for QUIET_S, and for how long in all. Plus one line for each day a
  robot was watched at all, and one once it had been enabled for ENABLED_S that day (decision 600): a
  day it only sat there disabled can't say a flag was gone.
- ``troubleshoot.jsonl``: a walk-through's outcome: the check that failed ("cause"), or every check
  passing ("clear").

Both are capped by age (KEEP_DAYS) when they are read at start. Nothing here holds a person's name:
a robot's name, a rule, a module, a symptom id and the question that failed.

What it can't say: a flag is recorded only while a Sloth Tune page is open and polling the robot, so
a day with no flag means "none while someone was watching".
"""
from __future__ import annotations

import json
import os
import threading
import time

from . import keep, runs

FLAGS = os.path.join(runs.DATA, "live_flags.jsonl")
OUTCOMES = os.path.join(runs.DATA, "troubleshoot.jsonl")
KEEP_DAYS = 180
QUIET_S = 30.0        # a flag clear this long has ended its episode
DAYS = 10             # watched days looked back over
ENABLED_S = 10.0      # a day counts as one without a flag once the robot was enabled this long
POLL_S = 2.0          # polls further apart than this are not one stretch of enabled time
SAME_S = 600.0        # the same outcome again within this long is the same walk-through
_LOCK = threading.Lock()


def _append(path, row):
    with _LOCK:
        keep.append(path, json.dumps(row, separators=(",", ":")) + "\n")


def read(path, now=None, keep_days=KEEP_DAYS):
    """Every line of a record, oldest first, none older than ``keep_days``."""
    since = (now or time.time()) - keep_days * 86400.0
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(r, dict) and isinstance(r.get("t"), (int, float)) and r["t"] >= since:
                    out.append(r)
    except OSError:
        pass
    return out


def prune(path, now=None, keep_days=KEEP_DAYS):
    """Drops the lines older than ``keep_days``. True when the file was rewritten."""
    rows = read(path, now, keep_days)
    with _LOCK:
        try:
            with open(path, encoding="utf-8") as fh:
                total = sum(1 for _ in fh)
        except OSError:
            return False
        if total == len(rows):
            return False
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, separators=(",", ":")) + "\n")
        os.replace(tmp, path)
    return True


def _day(t):
    return time.strftime("%Y%m%d", time.localtime(t))


class Recorder:
    """Fed the live flags on every poll; writes a flag's episode once it has ended."""

    def __init__(self, path=None, clock=time.time):
        self.path, self.clock = path or FLAGS, clock
        self.open = {}        # (robot, rule, module) -> its episode so far
        self.days = set()     # (robot, day) already written
        self.on_s = {}        # (robot, day) -> seconds seen enabled, None once written
        self.last_on = None   # when the robot was last seen enabled
        self.changed = 0      # bumps when a line is written: readers refresh then

    def _enabled(self, day, now, on):
        """Counts the day's enabled time, and writes its line once there is enough of it."""
        if on and self.last_on is not None and 0 < now - self.last_on <= POLL_S and self.on_s.get(day, 0.0) is not None:
            self.on_s[day] = self.on_s.get(day, 0.0) + now - self.last_on
            if self.on_s[day] >= ENABLED_S:
                self.on_s[day] = None
                _append(self.path, {"t": round(now, 1), "robot": day[0], "kind": "ran"})
                self.changed += 1
        self.last_on = now if on else None

    def update(self, flags, robot, boot=None, env=None, enabled=False):
        if not robot:
            return
        now = self.clock()
        day = (robot, _day(now))
        if day not in self.days:
            self.days.add(day)
            _append(self.path, {"t": round(now, 1), "robot": robot, "kind": "day", "ran": False})
            self.changed += 1
        self._enabled(day, now, enabled)
        on = set()
        for f in flags or []:
            k = (robot, f.get("rule"), f.get("module"))
            on.add(k)
            ep = self.open.get(k)
            if ep is None:
                ep = self.open[k] = {"t": round(now, 1), "robot": robot, "boot": boot, "env": env, "rule": f.get("rule"),
                                     "module": f.get("module"), "symptom": f.get("symptom"),
                                     "text": str(f.get("text") or "")[:200], "n": 1, "active_s": 0.0,
                                     "_on": True, "_since": now, "_last": now}
            elif not ep["_on"]:
                ep.update(_on=True, _since=now, n=ep["n"] + 1)
            ep["_last"] = now
        for k, ep in list(self.open.items()):
            if k in on:
                continue
            if ep["_on"]:
                ep["_on"] = False
                ep["active_s"] += ep["_last"] - ep["_since"]
            if k[0] != robot or now - ep["_last"] >= QUIET_S:
                self._write(k)

    def _write(self, k):
        ep = self.open.pop(k)
        if ep["_on"]:
            ep["active_s"] += ep["_last"] - ep["_since"]
        ep["active_s"] = round(ep["active_s"], 1)
        _append(self.path, {a: b for a, b in ep.items() if not a.startswith("_")})
        self.changed += 1

    def flush(self):
        """Writes every episode still open (the robot went away, or the tool is closing)."""
        for k in list(self.open):
            self._write(k)


def flag_history(rows, robot, today=None):
    """What the record says of each flag on ``robot``: ``{"rule|module": {"word", "label", "text",
    "days", "counts"}}``, over the last DAYS days the robot was watched. The words and the rule are
    those of a match's troubles (``postmatch.trend``)."""
    from . import postmatch, runtrend
    mine = [r for r in rows if r.get("robot") == robot]
    # Decision 600: a day counts when the robot ran, when it had a flag, or when its line is from before
    # running was kept (no "ran" in it).
    days = sorted({_day(r["t"]) for r in mine if r.get("kind") != "day" or "ran" not in r})[-DAYS:]
    if not days:
        return {}
    at = {d: i for i, d in enumerate(days)}
    per = {}
    for r in mine:
        d = _day(r["t"])
        if r.get("kind") in ("day", "ran") or d not in at or not r.get("rule"):
            continue
        k = f"{r['rule']}|{r.get('module')}"
        per.setdefault(k, [0] * len(days))[at[d]] += int(r.get("n") or 1)
    out = {}
    for k, counts in per.items():
        word, text = postmatch.trend(counts, noun="day")
        first = next(d for d, c in zip(days, counts) if c)
        out[k] = {"word": word, "label": {"new": "New", "every": "Every day", "again": "Again", "worse": "More often lately",
                                          "better": "Less often lately", "gone": "Gone lately", "once": ""}.get(word, ""),
                  "text": f"{text} First on {runtrend.day_words(first, today)}; days are the ones this robot ran while Sloth Tune watched.",
                  "days": days, "counts": counts}
    return out


def add_outcome(robot, symptom, outcome, check=None, title=None, path=None, now=None):
    """Keeps a walk-through's outcome: ``"cause"`` with the check that failed, ``"fixed"`` with the check whose
    fix ended the problem (decision 649), or ``"clear"``. The same one again within SAME_S is the same
    walk-through and is not written twice."""
    path, now = path or OUTCOMES, now or time.time()
    if not symptom or outcome not in ("cause", "clear", "fixed"):
        return False
    for r in reversed(read(path, now)):
        if now - r["t"] > SAME_S:
            break
        if (r.get("robot"), r.get("symptom"), r.get("outcome"), r.get("check")) == (robot, symptom, outcome, check):
            return False
    _append(path, {"t": round(now, 1), "robot": robot, "symptom": symptom, "outcome": outcome, "check": check,
                   "title": str(title or "")[:160]})
    return True


def outcomes_for(robot, symptom, path=None, now=None, today=None, before=None):
    """What earlier walk-throughs of ``symptom`` on ``robot`` found: ``{"times", "days", "text",
    "last": [{"when", "outcome", "title"}]}``, or None when there are none. ``before``: only what was
    kept before that time, so the walk a person is in isn't read back to them as history (decision 652)."""
    from . import runtrend
    rows = [r for r in read(path or OUTCOMES, now) if r.get("robot") == robot and r.get("symptom") == symptom
            and (before is None or r["t"] < before)]
    if not rows:
        return None
    days = sorted({_day(r["t"]) for r in rows})
    causes = [r for r in rows if r.get("outcome") == "cause"]
    fixed = [r for r in rows if r.get("outcome") == "fixed"]
    on = lambda day: (lambda w: w if w == "today" else f"on {w}")(runtrend.day_words(day, today))  # noqa: E731
    text = ("Walked through earlier today." if len(days) == 1 and on(days[0]) == "today" else
            f"Walked through on {len(days)} earlier day{'s' if len(days) != 1 else ''}, the last {on(days[-1])}.")
    if causes:
        top = {}
        for r in causes:
            top.setdefault(r.get("check"), []).append(r)
        chk, hits = max(top.items(), key=lambda kv: len({_day(r['t']) for r in kv[1]}))
        n = len({_day(r["t"]) for r in hits})
        if n >= 2:
            text += (f" The same check failed on {n} of those days: \"{hits[-1].get('title') or 'check ' + str(chk)}\". A fix that keeps "
                     "coming undone needs a different fix: look for why it comes back.")
        else:
            text += f" It found: \"{causes[-1].get('title') or 'a failed check'}\"."
    elif not fixed:
        text += " Every check passed each time: the cause isn't one of these checks, or it comes and goes."
    if fixed:   # decision 649: what ended it, said last so it is what a person reads before starting
        text += (f" What ended it {on(_day(fixed[-1]['t']))}: the fix for "
                 f"\"{fixed[-1].get('title') or 'a check'}\".")
    return {"times": len(rows), "days": len(days), "text": text,
            "last": [{"when": runtrend.day_words(_day(r["t"]), today), "outcome": r.get("outcome"),
                      "title": r.get("title") or ""} for r in rows[-5:]]}
