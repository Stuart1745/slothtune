"""Decision 418: one problem followed from run to run, so a new one reads differently from an old one.

A run's report says what it found by code and part (decision 417: ``advisor.finding``), and each saved
run's summary keeps them (``runs.finding_codes``). This lines up one test's runs on one robot in one
place (blocks or floor), a SESSION being one day's runs of it, and says of each problem:

- ``new``: not in any session before this one;
- ``every``: in every session there is a record of;
- ``again``: back, after sessions without it;
- ``worse`` / ``better``: in more, or fewer, of each session's runs lately;
- ``gone``: in earlier sessions, in neither of the last two.

The words and the rule are the ones a match's troubles are followed with (``postmatch.trend``), fed
the share of each session's runs that showed the problem, so the two screens mean the same thing by
the same word. What it can't say: WHY. A problem that comes back every session after being tuned out
may be gains that were never saved, a part wearing, or a battery; "What changed" (decision 420) sets
the last clean run beside the first bad one for that.

A run from before codes existed has none: ``fill`` judges it again from its samples (a run keeps
them for exactly this), at most FILL_MAX at a time, and its summary keeps the answer.
"""
from __future__ import annotations

import time

SESSIONS = 8          # sessions looked back over, the one being read included
FILL_MAX = 30         # older runs judged again in one request
SHARE_RUNS = 3        # a session of fewer runs than this only says "there" or "not there"
ROWS_MAX = 400        # runs of one test looked through for its sessions
# Not followed: what is about the run itself (stopped, no data, a practice pod), and the battery,
# which has a history of its own (the Battery screen).
NOT_FOLLOWED = ("run.", "battery.")
UNFINISHED = ("run.stopped", "run.no_data", "run.aborted")
WORDS = {"new": "New", "every": "Every session", "again": "Back again", "worse": "More often lately",
         "better": "Less often lately", "gone": "Gone", "once": ""}


def followed(code):
    return bool(code) and not str(code).startswith(NOT_FOLLOWED)


def key(code, part=None):
    return f"{code}|{part}" if part else str(code)


def _day(stamp):
    return str(stamp or "")[:8]


def day_words(day, today=None):
    """"today", or the month and day: 12-05."""
    today = today or time.strftime("%Y%m%d")
    if not day or len(day) < 8:
        return "an earlier day"
    return "today" if day == today else f"{day[4:6]}-{day[6:8]}"


def fill(rows, judge, limit=FILL_MAX):
    """Gives each run without codes its codes, newest first, by judging it again: ``judge(file)`` is
    its ``[[code, part, level, title]]`` or None. At most ``limit`` runs; the rest wait for the next
    look. Returns how many it judged."""
    from . import runs
    done = 0
    for r in rows:
        if done >= limit:
            break
        if r.get("codes") is not None:
            continue
        try:
            codes = judge(r["file"])
        except Exception:  # noqa: BLE001 - a run that can't be judged again is left out, never fatal
            codes = None
        done += 1
        if codes is None:
            continue
        r["codes"] = codes
        runs.set_codes(r["file"], codes)
    if done:
        runs.flush()
    return done


def sessions(rows, upto=None, most=SESSIONS):
    """``rows`` (run summaries, any order) as sessions, oldest first: ``[{"day", "runs": [row]}]``,
    each session's runs oldest first. Only runs whose codes are known, none saved after ``upto``."""
    by_day = {}
    for r in rows:
        if r.get("codes") is None or not r.get("saved") or (upto and str(r["saved"]) > str(upto)):
            continue
        by_day.setdefault(_day(r["saved"]), []).append(r)
    days = sorted(by_day)[-most:]
    return [{"day": d, "runs": sorted(by_day[d], key=lambda r: str(r["saved"]))} for d in days]


def keys_of(row):
    """A run summary's followed problems: ``{key: {"code", "part", "level", "title"}}``."""
    out = {}
    for c in row.get("codes") or []:
        code, part, level = c[0], c[1], c[2]
        if followed(code):
            out[key(code, part)] = {"code": code, "part": part, "level": level, "title": c[3] if len(c) > 3 else ""}
    return out


def tested(row, part):
    """Whether a run tested ``part``: a whole-robot run tests every pod, a one-pod run only its own.
    A part that isn't a pod (a sensor, a mechanism) is tested by every run.

    Decision 475: the pod is found the way the robot finds it (runs.tested_pods). The page asks for
    "FL" and the robot's files name the pod "frontleft"; comparing the two as written left a pod's own
    one-pod runs out of its history, and a problem such a run named for its pod stopped the history."""
    from . import runs
    pods = row.get("pods")
    if not part or (pods and part not in pods):
        return True
    return part in (row.get("tested") or runs.tested_pods(row.get("module"), pods or [part]))


def finished(row):
    """Whether a run can say a problem was not there (decision 600): it ran to its end and recorded something.
    A run stopped partway found nothing because it never got to look. One from before outcomes were kept counts."""
    return row.get("outcome") in (None, "DONE") and not any(c[0] in UNFINISHED for c in row.get("codes") or [])


def history(rows, upto=None, today=None):
    """What the sessions say of each problem.

    ``{"sessions": [{"day", "label", "runs"}], "items": {key: item}, "gone": [item]}``, an item being
    ``{"code", "part", "level", "title", "days", "counts", "shares", "word", "label", "text", "first",
    "last"}``: ``days`` the sessions in which its part was tested (oldest first), ``counts`` the runs
    that showed it in each, ``shares`` those as a share of the runs that tested the part. ``items``
    holds the problems in the newest session; ``gone`` those in earlier sessions and in neither of
    the last two."""
    from . import postmatch
    S = sessions(rows, upto)
    out = {"sessions": [{"day": s["day"], "label": day_words(s["day"], today), "runs": len(s["runs"])} for s in S],
           "items": {}, "gone": []}
    seen = {}
    for s in S:
        for r in s["runs"]:
            for k, f in keys_of(r).items():
                it = seen.setdefault(k, dict(f))
                it.update(level=f["level"], title=f["title"] or it.get("title") or "")
    for k, it in seen.items():
        # Its own sessions: those with a run that tested its part (a one-pod run of another pod says
        # nothing of this one, neither that it was there nor that it had gone).
        # Decision 600: nor does a run stopped partway, unless it found the problem before it stopped.
        mine = [(s["day"], [r for r in s["runs"] if tested(r, it["part"]) and (finished(r) or k in keys_of(r))]) for s in S]
        mine = [(d, rr) for d, rr in mine if rr]
        counts = [sum(1 for r in rr if k in keys_of(r)) for _, rr in mine]
        shares = [c / len(rr) for c, (_, rr) in zip(counts, mine)]
        # "In more of the runs lately" needs sessions long enough for a share to mean something: one run
        # with it out of one is 100%. Shorter sessions are read as there or not there.
        long_enough = all(len(rr) >= SHARE_RUNS for _, rr in mine)
        word, _ = postmatch.trend([round(100 * x) if long_enough else int(c > 0) for x, c in zip(shares, counts)],
                                  noun="session")
        at = [i for i, c in enumerate(counts) if c]
        if not at:
            continue        # only in runs that are said not to have tested its part: nothing to tell
        newest = bool(mine) and mine[-1][0] == S[-1]["day"]
        it.update(days=[d for d, _ in mine], counts=counts, shares=[round(x, 2) for x in shares], word=word,
                  label=WORDS.get(word, ""), first=mine[at[0]][0], last=mine[at[-1]][0])
        ended = len(mine) >= 2 and k in keys_of(mine[-2][1][-1])
        it["text"] = _text(it, [len(rr) for _, rr in mine], at, ended, today)
        if newest and counts[-1]:
            out["items"][k] = it
        elif word == "gone" and newest:
            # Gone only when its part was tested in the newest session: a pod nobody ran lately isn't fixed.
            out["gone"].append(it)
    out["gone"].sort(key=lambda it: it["last"], reverse=True)
    return out


def _text(it, sizes, at, ended_with_it, today):
    n, word = len(sizes), it["word"]
    first, last = day_words(it["first"], today), day_words(it["last"], today)
    before = f"the {n - 1} session{'s' if n - 1 != 1 else ''} before this one"
    pct = ", ".join(f"{round(100 * x)}%" for x in it["shares"])
    if word == "gone":
        return f"In {len(at)} of {n} sessions (last on {last}), in neither of the last two: fixed, or not yet seen again."
    if n == 1:
        t = "The first session on record for this test: nothing to compare it with yet."
    elif word == "new":
        t = f"New: in none of {before} (back to {day_words(it['days'][0], today)})."
    elif word == "every":
        t = f"Every session: in all {n} on record since {first}."
    elif word == "worse":
        t = f"In {len(at)} of {n} sessions, and in more of each session's runs lately: {pct} (oldest first)."
    elif word == "better":
        t = f"In {len(at)} of {n} sessions, but in fewer of each session's runs lately: {pct} (oldest first)."
    else:
        t = f"Back again: in {len(at)} of the last {n} sessions, first on {first}."
    if n >= 2 and it["counts"][-1]:
        if it["counts"][-2]:
            t += (" The session before ended with it still there." if ended_with_it
                  else " It was gone by the end of the session before, and is back.")
        if sizes[-1] >= 2:
            t += f" This session: in {it['counts'][-1]} of {sizes[-1]} runs."
    return t


# ---------------------------------------------------------------------------- decision 420: what changed

GAIN_TOL = 1e-3       # two gains this close (as a share of the larger) are the same gain
REST_STEP_V = 0.3     # a battery's resting voltage this different is worth saying
MOHM_RATIO = 1.25     # and its resistance, this many times the other
HEAT_STEP_C = 10.0    # motors this much warmer or cooler


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x


def conditions(doc):
    """What a run was run under: its gains, battery, how warm the motors were, and (runs saved since
    decision 420) the robot code's boot, its configuration files and this tool's version."""
    rep = doc.get("report") or {}
    b = rep.get("battery") or {}
    fit = b.get("fit") or {}
    hot = [x for v in (doc.get("temps_c") or {}).values() for x in (v or []) if _num(x)]
    st = doc.get("state") or {}
    return {"gains": doc.get("gains") or {}, "battery": doc.get("battery") or b.get("id"),
            "rest_v": fit.get("v_rest"), "mohm": fit["r_ohm"] * 1000 if _num(fit.get("r_ohm")) else None,
            "hottest_c": max(hot) if hot else None, "boot": st.get("boot"), "files": st.get("files"),
            "tool": st.get("tool"), "args": doc.get("args") or {}, "saved": doc.get("saved"),
            "flags": {f"{f.get('rule')}|{f.get('module')}": f.get("text") or f.get("rule") for f in doc.get("flags") or []}}


def when_words(stamp, today=None):
    """"12-05 at 6:40 PM" (or "today at ...") from a run's saved stamp."""
    try:
        t = time.strptime(str(stamp)[:15], "%Y%m%d-%H%M%S")
    except ValueError:
        return day_words(_day(stamp), today)
    return f"{day_words(_day(stamp), today)} at {time.strftime('%I:%M %p', t).lstrip('0')}"


def changed(clean, bad, prefixes=(), today=None):
    """Decision 420: what differs between the run that last went without a problem and the first run
    that had it. ``{"clean", "bad"}`` (when each ran), ``"items"`` (a sentence each) and ``"unknown"``
    (what neither run recorded). It lists differences; it does not say which one is the cause."""
    a, b = conditions(clean), conditions(bad)
    items, unknown = [], []
    keys = sorted(k for k in set(a["gains"]) | set(b["gains"]) if not prefixes or k.startswith(tuple(prefixes)))
    diff = []
    for k in keys:
        x, y = a["gains"].get(k), b["gains"].get(k)
        if _num(x) and _num(y) and abs(x - y) > GAIN_TOL * max(abs(x), abs(y), 1e-6):
            diff.append(f"{k} {x:.4g} → {y:.4g}")
    if diff:
        items.append("Gains: " + ", ".join(diff[:5]) + (f" and {len(diff) - 5} more" if len(diff) > 5 else "") + ".")
    if a["battery"] and b["battery"] and str(a["battery"]) != str(b["battery"]):
        items.append(f"A different battery: {a['battery']} then, {b['battery']} now.")
    if _num(a["rest_v"]) and _num(b["rest_v"]) and abs(a["rest_v"] - b["rest_v"]) >= REST_STEP_V:
        items.append(f"The battery rested at {a['rest_v']:.1f} V then, {b['rest_v']:.1f} V now.")
    if _num(a["mohm"]) and _num(b["mohm"]) and max(a["mohm"], b["mohm"]) >= MOHM_RATIO * max(min(a["mohm"], b["mohm"]), 1e-6):
        items.append(f"The battery sagged {a['mohm']:.0f} mΩ then, {b['mohm']:.0f} mΩ now.")
    if not (a["battery"] and b["battery"]):
        unknown.append("the battery")
    if _num(a["hottest_c"]) and _num(b["hottest_c"]):
        if abs(a["hottest_c"] - b["hottest_c"]) >= HEAT_STEP_C:
            items.append(f"The hottest motor was {a['hottest_c']:.0f} °C then, {b['hottest_c']:.0f} °C now.")
    else:
        unknown.append("how warm the motors were")
    if a["boot"] and b["boot"]:
        if a["boot"] != b["boot"]:
            items.append("The robot code was restarted in between (a deploy, a power cycle or a crash).")
    else:
        unknown.append("whether the robot was restarted")
    if isinstance(a["files"], dict) and isinstance(b["files"], dict):
        moved = sorted(k for k in set(a["files"]) | set(b["files"]) if a["files"].get(k) != b["files"].get(k))
        if moved:
            items.append("Configuration files changed: " + ", ".join(moved[:4]) + ("…" if len(moved) > 4 else "") + ".")
    else:
        unknown.append("the configuration files")
    if a["tool"] and b["tool"] and a["tool"] != b["tool"]:
        items.append("Sloth Tune was updated in between: its rules may judge the same run differently.")
    live = [t for k, t in b["flags"].items() if k not in a["flags"]]
    if live:
        items.append("The live watch was flagging, at the run with it and not the one without: " + " ".join(live[:3]))
    args = sorted(k for k in set(a["args"]) | set(b["args"]) if a["args"].get(k) != b["args"].get(k))
    if args:
        items.append("The test's own settings differ: " + ", ".join(args[:4]) + ".")
    return {"clean": {"file": clean.get("_file"), "when": when_words(clean.get("saved"), today)},
            "bad": {"file": bad.get("_file"), "when": when_words(bad.get("saved"), today)},
            "items": items, "unknown": unknown}


def clean_then_bad(rows, code, part=None, upto=None):
    """The last finished run that tested ``part`` and went without ``code``, and the first run after it that
    had it (the start of the streak the run at ``upto`` is in): two run summaries, or None when the
    problem is in every run on record."""
    k = key(code, part)
    known = sorted((r for r in rows if r.get("codes") is not None and r.get("saved")
                    and (not upto or str(r["saved"]) <= str(upto))
                    and tested(r, part) and (finished(r) or k in keys_of(r))), key=lambda r: str(r["saved"]))
    has = [k in keys_of(r) for r in known]
    if not known or not has[-1]:
        return None
    i = len(known) - 1
    while i > 0 and has[i - 1]:
        i -= 1
    return (known[i - 1], known[i]) if i > 0 else None


def annotate(report, hist, pod=None):
    """Marks each followed problem in ``report`` with what its history says (``f["seen"]``: ``{"word",
    "label", "text"}``) and adds ``report["history"]``: the sessions, and what has gone. ``pod``: the
    one pod this report is the view of (Tune's Each pod), whose problems are followed under its name."""
    if not isinstance(report, dict):
        return report
    for f in report.get("findings") or []:
        if not isinstance(f, dict) or f.get("level") not in ("error", "warn") or not followed(f.get("code")):
            continue
        part = f.get("part") or pod
        hits = [hist["items"].get(key(f["code"], p)) for p in (part if isinstance(part, list) else [part])]
        hits = [h for h in hits if h and h.get("word") and h["word"] != "once"]
        if hits:
            # A finding about several parts takes the most pressing of their histories.
            order = {"worse": 0, "new": 1, "every": 2, "again": 3, "better": 4}
            h = min(hits, key=lambda h: order.get(h["word"], 9))
            f["seen"] = {"word": h["word"], "label": h["label"], "text": h["text"]}
    gone = [g for g in hist["gone"] if not pod or g["part"] in (None, pod)]
    report["history"] = {"sessions": hist["sessions"],
                         "gone": [{"title": g["title"], "part": g["part"], "text": g["text"]} for g in gone[:4]]}
    return report
