"""Decision 419: the season view of After the match - every match this robot has a log of on this
laptop, not only the newest few.

After the match (postmatch.py) reads the newest 5 logs, 12 at most. A fault that comes back every
sixth match never read as recurring there, and a number that slides a little each match read
"steady", because the newest value was only ever compared with the few before it. Every match's
read is kept on disk, so the whole season can be looked at for the cost of opening those reads.

* **Every kept log, oldest first, grouped by day** (and by the event's name when the log carries
  one). Left out, and counted on the page: the simulator's logs, and logs the robot was enabled in
  for under ``postmatch.SHORT_S`` seconds (switched on in the pit, not driven).
* **Each trouble, by the same key After the match uses** (``postmatch.issues``): its trend word
  (``postmatch.trend``), "in n of m matches", when it was first and last seen, and how many matches a
  day had it. A trouble that ``trend`` calls gone, but that has stayed away this long before and
  come back, reads "again": it comes and goes.
* **Chronic or new.** Chronic: in every match, getting worse, or coming back. New: only in the last
  match, or first seen on the newest day. The rest happened once or have stayed away.
* **Slow drift** (:func:`drift`): for each number After the match follows that has a worse
  direction, the middle of the last three matches against the middle of the first three. Past that
  number's own step (``postmatch.MEASURES``), it is said with both values and the match count:
  "Lowest battery voltage: 11.4 V early in the season, 10.6 V lately (14 matches)".

Limits, said on the page too. A slide is stated, never its cause: a lower battery voltage may be a
tired battery, a different battery or harder driving. The Driver Station's own logs, Build quality
and the tag check are not followed across a season (the recent view has them): a link that drops
shows here only when the robot logged its radio going quiet. A log with no kept read is read once
and kept (a few seconds each); one answer spends at most ``BUDGET_S`` on that and says how many
are still to read, so the page stays quick and asks again.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time

from . import dslog
from . import otherlogs
from . import ownchecks
from . import postmatch as PM
from . import wpilog

MOST = 400            # the newest logs a season reads
BUDGET_S = 8.0        # one answer's time for logs with no kept read yet
DRIFT_MIN = 6         # matches with a value before a slide is said
DRIFT_ENDS = 3        # the first and the last this many are compared
EVIDENCE = 4          # the newest matches whose evidence a season's trouble carries
# What of a kept read the season uses: the rest (the auto's path, build quality's rows) stays on disk.
KEEP = ("name", "label", "mtime", "info", "fms", "duration_s", "simulated", "battery", "battery_fit", "battery_min",
        "loop_overruns", "enabled_s", "looked", "clock", "events", "acute", "power", "measures", "steps")

_LOCK = threading.Lock()   # one season is gathered at a time: two would read the same logs twice
_KEYS = {}                 # {(log, its size and time, the logs beside it, the CAN IDs): its kept read's key}
_SLIM = {}                 # {a kept read's key: the part of it the season uses}
_BAD = {}                  # {(log, its size and time): why it couldn't be read}, so it isn't tried each time


def all_logs(folder, most=MOST):
    """``(paths, found)``: a folder's newest ``most`` match logs, oldest first, and how many it has."""
    if not folder or not os.path.isdir(folder):
        return [], 0
    files = [os.path.join(folder, f) for f in os.listdir(folder) if wpilog.is_log(f)]
    files.sort(key=os.path.getmtime)
    return files[-most:], len(files)


def _beside(folder):
    """REV's own logs in a folder, listed once: ``[(name, size, time)]``."""
    out = []
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.name.lower().endswith(".revlog"):
                    st = e.stat()
                    out.append((e.name, st.st_size, st.st_mtime))
    except OSError:
        pass
    return out


def _ds_times(ds_files):
    """Each Driver Station log's start, from its name: ``[(time, name)]``."""
    out = []
    for f in ds_files or ():
        m = otherlogs._DS_NAME.search(os.path.basename(f))
        if m:
            try:
                out.append((time.mktime(tuple(int(x) for x in m.groups()) + (0, 0, -1)), f))
            except (OverflowError, ValueError):
                pass
    return out


def _key(path, st, revs, ds, ds_files, ids):
    """A match's kept read's key (``postmatch._read_key``), remembered for as long as nothing it depends
    on changed: the log itself, the other logs near it in time (wider than ``otherlogs.beside`` looks,
    so never too few) and the CAN IDs. Working it out anew lists the folder once for every log."""
    w = otherlogs.WINDOW_S + 60
    near = tuple(sorted(r for r in revs if abs(r[2] - st.st_mtime) <= w))
    near_ds = tuple(sorted((f, os.path.getsize(f)) for t, f in ds if abs(t - st.st_mtime) <= w and os.path.exists(f)))
    memo = (os.path.abspath(path), st.st_size, int(st.st_mtime), PM.READ_VERSION, near, near_ds,
            tuple(sorted((ids or {}).items())))
    if memo not in _KEYS:
        _KEYS[memo] = PM._read_key(path, ds_files, ids)
    return _KEYS[memo]


def _slim(read):
    return {k: read.get(k) for k in KEEP}


def gather(paths, wiring_map=None, cache=PM.READS, ds_files=None, budget_s=BUDGET_S, clock=time.monotonic):
    """``(reads, pending, unreadable)``: each log's kept read (the part the season uses), oldest
    first; the names of the logs still to read; and the ones that can't be. A log with a kept read is
    never read again. One without is read now and kept, newest first, until ``budget_s`` is spent (the
    first always is, so asking again always gets further)."""
    ds_files = [f for f, _ in dslog.find_logs()] if ds_files is None else ds_files
    ids, checks = (wiring_map or {}).get("canIds"), (wiring_map or {}).get("ownChecks") or []
    start, read_now = clock(), 0
    reads, pending, bad = [], [], []
    folders, ds = {}, _ds_times(ds_files)
    stats = {}
    for p in paths:
        try:
            stats[p] = os.stat(p)
        except OSError:
            pass                # gone since it was listed
    with _LOCK:
        for p in sorted(stats, key=lambda p: stats[p].st_mtime, reverse=True):
            st = stats[p]
            folder = os.path.dirname(os.path.abspath(p))
            if folder not in folders:
                folders[folder] = _beside(folder)
            was_bad = _BAD.get((p, st.st_size, int(st.st_mtime)))
            if was_bad:
                bad.append(was_bad)
                continue
            key = _key(p, st, folders[folder], ds, ds_files, ids)
            m = _SLIM.get((cache, key))
            if m is None:
                try:
                    with open(os.path.join(cache, key + ".json"), encoding="utf-8") as fh:
                        m = _slim(json.load(fh))
                except (OSError, ValueError):
                    m = None
            if m is None:
                if read_now and clock() - start > budget_s:
                    pending.append(os.path.basename(p))
                    continue
                read_now += 1
                try:
                    m = _slim(PM.read_match(p, wiring_map, cache, ds_files))
                except Exception as e:  # noqa: BLE001 - one unreadable log never hides the rest
                    _BAD[(p, st.st_size, int(st.st_mtime))] = f"{os.path.basename(p)}: {e}"
                    bad.append(_BAD[(p, st.st_size, int(st.st_mtime))])
                    continue
            _SLIM[(cache, key)] = m
            if checks:              # decision 571: the team's own, each answer kept too, on the same budget
                try:
                    own = ownchecks.run(p, checks, cache, kept_only=True)
                    if own is None:
                        if read_now and clock() - start > budget_s:
                            pending.append(os.path.basename(p))
                            continue
                        read_now += 1
                        own = ownchecks.run(p, checks, cache)
                except Exception:  # noqa: BLE001 - a team's check never costs it the rest of the season
                    own = ownchecks.none(checks)
                m = dict(m, own=own)
            reads.append(m)
    reads.sort(key=lambda m: m["mtime"])
    return reads, pending, bad


def _day(t):
    return time.strftime("%b %d", time.localtime(t)).replace(" 0", " ")


def groups(ms):
    """The matches by day, and by the event's name when the log carries one: ``[{"day", "label",
    "event", "idx": [which matches]}]`` in the order each began. A day's event matches and its other
    logs (the pit, the practice field) are two groups."""
    out, by = [], {}
    for i, m in enumerate(ms):
        day = time.strftime("%Y-%m-%d", time.localtime(m["mtime"]))
        event = str((m.get("info") or {}).get("EventName") or "").strip() or None
        g = by.get((day, event))
        if g is None:
            g = by[(day, event)] = {"day": day, "label": _day(m["mtime"]), "event": event, "idx": []}
            out.append(g)
        g["idx"].append(i)
    return out


def _rate(xs):
    return f"{sum(xs) / len(xs):.1f}" if xs else "0"


def season_trend(counts, ms, could=None, noun="match"):
    """``(word, sentence)`` for one trouble across a season: ``postmatch.trend``'s word for how many
    times it happened in each match (oldest first), with a sentence that fits a long list. ``could``:
    which of the matches could have shown it; only those are counted (decision 599). A trouble ``trend`` calls gone that has stayed away this
    long before, and come back, is "again": its record says it returns."""
    if any(len(g) > 1 for g in PM.runs(ms)):     # decision 624: a match in two logs is one match
        parts = PM.runs(ms)
        could = None if could is None else [any(could[i] for i in g) for g in parts]
        counts, ms = [sum(counts[i] for i in g) for g in parts], [ms[g[0]] for g in parts]
    of_all = len(counts)
    if could is not None:
        kept = [(c, m) for c, m, k in zip(counts, ms, could) if k or c]
        counts, ms = [c for c, _ in kept], [m for _, m in kept]
    word, _ = PM.trend(counts, noun)
    n = len(counts)
    seen = [i for i, c in enumerate(counts) if c]
    if not word:
        return None, ""
    nouns = PM.plural(noun)
    where = f"In {len(seen)} of {n} {noun if n == 1 else nouns}" + (" that could show it" if n < of_all else "")
    last, clean = ms[seen[-1]], n - 1 - seen[-1]
    k = max(1, n // 2)
    halves = (f"{_rate(counts[:-k])} a {noun} over the first {n - k}, {_rate(counts[-k:])} a {noun} over the last {k}"
              if n - k > 0 else "")
    if word == "gone":
        gaps = [b - a - 1 for a, b in zip(seen, seen[1:])]
        if gaps and max(gaps) >= clean:
            return "again", (f"{where}. It comes and goes: none in the last {clean}, but it has stayed away for "
                             f"{max(gaps)} {noun if max(gaps) == 1 else nouns} before and come back.")
        return word, f"{where}; none in the last {clean}, since {last['label']} ({_day(last['mtime'])})."
    if word == "every":
        return word, f"Every {noun}{' that could show it' if n < of_all else ''}: all {n}."
    if word == "worse":
        return word, f"{where}, and more often lately: {halves}."
    if word == "better":
        return word, f"{where}, but less often lately: {halves}."
    if word == "new":
        return word, f"New: only in the last {noun}, {last['label']}."
    if word == "once":
        return word, f"Once, in {last['label']} ({_day(last['mtime'])})."
    return word, f"{where}, last in {last['label']} ({_day(last['mtime'])})."


def troubles(ms, days, wiring_map=None, noun="match"):
    """Each trouble across the season's matches ``ms`` (oldest first), by ``postmatch.issues``' keys:
    its trend, how many matches had it of those that could show it, first and last seen, how many
    matches each day had it, and whether it is chronic, new or past. Chronic first, then new."""
    n = len(ms)
    newest = set(next(g["idx"] for g in days if n - 1 in g["idx"])) if days else set()   # the newest match's day
    out = []
    for x in PM.issues(ms, None, wiring_map, noun):
        counts = x["counts"]
        seen = [i for i, c in enumerate(counts) if c]
        could = x.get("could") or [True] * n
        word, sentence = season_trend(counts, ms, could, noun)
        if not word:
            continue
        first, last = ms[seen[0]], ms[seen[-1]]
        cls = ("new" if word == "new" or (len(days) > 1 and seen[0] in newest)
               else "past" if word in ("gone", "once") else "chronic")
        ev = x.get("evidence") or []
        out.append({"key": x["key"], "kind": x["kind"], "level": x["level"], "title": x["title"], "what": x["what"],
                    "trend": word, "trend_text": sentence, "seen": sum(any(counts[i] for i in g) for g in PM.runs(ms)),
                    "of": sum(any(could[i] for i in g) for g in PM.runs(ms)), "times": sum(counts),
                    "first": {"label": first["label"], "day": _day(first["mtime"])},
                    "last": {"label": last["label"], "day": _day(last["mtime"])}, "class": cls,
                    "days": [[sum(1 for i in g["idx"] if counts[i]), sum(could[i] for i in g["idx"])] for g in days],
                    "worst": x.get("worst"), "where": x.get("where") or [], "causes": x.get("causes") or [],
                    "learn": x.get("learn") or [], "symptom": x.get("symptom"),
                    "evidence": ev[:EVIDENCE], "evidence_more": max(0, len(ev) - EVIDENCE)})
    order = {"chronic": 0, "new": 1, "past": 2}
    out.sort(key=lambda r: (order[r["class"]], PM.LEVEL_RANK.get(r["level"], 2), PM.TREND_RANK.get(r["trend"], 9), -r["seen"]))
    return out


def _num(v, unit=""):
    """A number as the page says it: whole numbers whole, a ratio to two places."""
    if float(v).is_integer():
        return str(int(v))
    places = 0 if abs(v) >= 100 else 2 if abs(v) < 1 or (unit == "×" and abs(v) < 10) else 1
    return f"{v:.{places}f}"


def drift(ms, noun="match"):
    """The slow-drift rule: each number in ``postmatch.MEASURES`` that has a worse direction, the middle
    of its last ``DRIFT_ENDS`` values against the middle of its first ``DRIFT_ENDS``, across the matches
    that have it (``DRIFT_MIN`` at least). Past that number's own step, and the worse way, it is a row:
    ``{"key", "label", "unit", "early", "late", "n", "text", ...}``. It states the slide, not a cause:
    which battery was in, how hard the matches were and what was changed on the robot all move these."""
    keys = []
    for m in ms:
        keys += [k for k in (m.get("measures") or {}) if k not in keys]
    rows = []
    for k in keys:
        kind, _, mot = k.partition("|")
        lab, unit, worse_when, step, rel, learn = PM.MEASURES.get(kind, (k, "", None, 0, 0, None))
        if worse_when is None:
            continue
        got = [(i, v) for i, m in enumerate(ms) for v in [(m.get("measures") or {}).get(k)]
               if isinstance(v, (int, float)) and math.isfinite(v) and not (kind == "battery_min" and v <= 1)]
        if len(got) < DRIFT_MIN:
            continue
        vals = [v for _, v in got]
        early, late = sorted(vals[:DRIFT_ENDS])[DRIFT_ENDS // 2], sorted(vals[-DRIFT_ENDS:])[DRIFT_ENDS // 2]
        d = late - early
        if abs(d) <= max(step, rel * abs(early)) or (d > 0) != (worse_when == "higher"):
            continue
        u = f" {unit}" if unit else ""
        label = lab.format(m=mot)
        rows.append({"key": k, "label": label, "unit": unit, "early": early, "late": late, "n": len(vals), "learn": learn,
                     "motor": mot or None, "from": ms[got[0][0]]["label"], "to": ms[got[-1][0]]["label"],
                     "text": f"{label}: {_num(early, unit)}{u} early in the season, {_num(late, unit)}{u} lately "
                             f"({len(vals)} {PM.plural(noun)})"})
    rows.sort(key=lambda r: r["motor"] is not None)
    return rows


def report(paths, wiring_map=None, cache=PM.READS, ds_files=None, budget_s=BUDGET_S, noun="match", ledger=False,
           found=None, clock=time.monotonic):
    """The season for these match logs (any order): the matches, the days, each trouble, each number
    that slid, what was left out and how many logs are still to read. ``found``: how many logs the
    folder holds, when ``paths`` is only its newest ``MOST``. ``ledger``: also keep each match's battery
    measurement in the battery history (decision 421: the app does)."""
    reads, pending, bad = gather(paths, wiring_map, cache, ds_files, budget_s, clock)
    if ledger:
        PM.feed_battery_history(reads)
    return build(reads, wiring_map, noun, len(pending), bad, found if found and found > len(paths) else None, len(paths))


def build(reads, wiring_map=None, noun="match", pending=0, bad=(), found=None, listed=0):
    """The season from its matches' reads (oldest first): what :func:`report` answers. ``found``: how
    many logs the folder holds when only its newest ``listed`` were looked at."""
    sims = sum(1 for m in reads if m.get("simulated"))
    short = sum(1 for m in reads if not m.get("simulated") and (m.get("enabled_s") or 0) < PM.SHORT_S)
    ms = [m for m in reads if not m.get("simulated") and (m.get("enabled_s") or 0) >= PM.SHORT_S]
    ms = PM.told_apart(ms)
    days = groups(ms)
    which = {i: k for k, g in enumerate(days) for i in g["idx"]}
    left = []
    if short:
        left.append(f"{short} log{'s' if short != 1 else ''} with the robot enabled for under {PM.SHORT_S} s "
                    "(switched on, not driven).")
    if sims:
        left.append(f"{sims} log{'s' if sims != 1 else ''} from the simulator.")
    if found:
        left.append(f"All but the newest {listed} of this robot's {found} logs.")
    return {"ok": True, "scope": "season",
            "matches": [{"name": m["name"], "label": m["label"], "mtime": m["mtime"], "day": which[i],
                         "battery": m.get("battery"), "battery_min": m.get("battery_min"),
                         "enabled_s": m.get("enabled_s")} for i, m in enumerate(ms)],
            "days": [{"day": g["day"], "label": g["label"], "event": g["event"], "n": len(g["idx"]),
                      "from": ms[g["idx"][0]]["label"], "to": ms[g["idx"][-1]]["label"]} for g in days],
            "issues": troubles(ms, days, wiring_map, noun), "drift": drift(ms, noun),
            "enabled_s": sum(m.get("enabled_s") or 0 for m in ms), "left_out": left,
            "not_followed": "The Driver Station's own logs, Build quality and the tag check aren't followed across "
                            "the season: the recent view has them.",
            "pending": pending, "read": len(reads), "unreadable": list(bad) + PM.partly(reads)}
