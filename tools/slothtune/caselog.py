"""Decision 464: a case file for every problem worked in Troubleshoot: what was tried, and what it showed.

Stuart 12-26: "a log of what we have tried and the history so we can go back and check our work if
needed". Until now a walk-through kept its answers only in the open page (going back lost them), and
the record (decision 424) kept one line: the check that failed, or all clear.

A case is one problem worked on one robot. It collects, in order and with the time:

* each check's answer, and who gave it (a person, or the tool from its evidence);
* each test run while the case was open (the saved run it can open again, and what the run found);
* each change made through the tool: a file edit (what it was, what it became, so it can be put
  back), the robot's gains (the old and the new numbers, whoever changed them), a network check,
  cleared faults;
* notes a person types ("swapped the front left CAN cable");
* how it ended: fixed, not fixed, or left open.

One file beside the runs (``data/trouble_cases.jsonl``), one line an entry, capped by age when it is
read at start. A note is a person's own words: it stays on this laptop with the rest of the data
folder, which is never committed and never shared (telemetry.py sends runs, not this folder).

A case that was left open is carried on from where it stopped when its problem is opened again
within RESUME_DAYS: the answers come back, as long as the check they answered still reads the same.
One last worked more than PICKUP_HOURS ago asks first (decision 676): carry on, or start over.
"""
from __future__ import annotations

import os
import time

from . import flaglog, runs

CASES = os.path.join(runs.DATA, "trouble_cases.jsonl")
KEEP_DAYS = 400          # a season and its off-season
RESUME_DAYS = 14         # an open case older than this starts a new one
PICKUP_HOURS = 4         # decision 676: one last worked longer ago than this asks before it carries on
IDLE_S = 3600.0          # a case nobody touched this long stops collecting what the tool does
MERGE_S = 600.0          # runs of one test this close together are one line (a tune's many runs)
NOTE_MAX = 600
DIFF_MAX = 4000
RESULTS = {"fixed": "Fixed", "not_fixed": "Not fixed"}
KINDS = ("open", "answer", "note", "run", "gains", "edit", "deploy", "netcheck", "wiggle", "ohms", "hand", "faults", "close", "reopen", "pickup")


_READ = {}   # decision 760: a file as it was last parsed, {path: ((size, time), every row)}


def _rows(path=None, now=None):
    """Every entry no older than KEEP_DAYS, oldest first.

    Decision 760: one press on a walk looks its case up four to six times, and each look parsed the whole file.
    The file is parsed again only when its size or its time has changed (every entry added grows it). What a
    look gets is unchanged: the age limit is applied at each look, to a list of its own, and _build copies
    each entry it keeps, so nothing a caller does to a case reaches the rows held here."""
    p = path or CASES
    try:
        st = os.stat(p)
    except OSError:
        _READ.pop(p, None)
        return []
    key = (st.st_size, st.st_mtime_ns)
    hit = _READ.get(p)
    if hit is None or hit[0] != key:
        hit = _READ[p] = (key, flaglog.read(p, now, float("inf")))
    since = (now or time.time()) - KEEP_DAYS * 86400.0
    return [r for r in hit[1] if r["t"] >= since]


def _id(now, taken):
    base = "c" + time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    cid, n = base, 1
    while cid in taken:
        n += 1
        cid = f"{base}-{n}"
    return cid


def short_of(check):
    """A check's short name, as an answer is filed under."""
    return str(check.get("short") or check.get("q") or "")[:80]


def clip(text, n=NOTE_MAX):
    """A person's words on one line, capped."""
    return " ".join(str(text or "").split())[:n]


def add(case_id, kind, path=None, now=None, **fields):
    """Adds one entry to the end of a case. An unknown kind or an empty id is refused (False)."""
    if not case_id or kind not in KINDS:
        return False
    row = {"t": round(now or time.time(), 1), "case": str(case_id), "kind": kind}
    row.update({k: v for k, v in fields.items() if v is not None})
    flaglog._append(path or CASES, row)
    return True


def _build(rows):
    """Cases from their entries, oldest first: ``{id: case}``."""
    out = {}
    for r in rows:
        cid = r.get("case")
        if not cid:
            continue
        c = out.get(cid)
        if c is None:
            if r.get("kind") != "open":
                continue   # entries of a case whose opening line aged out
            c = out[cid] = {"id": cid, "robot": r.get("robot"), "symptom": r.get("symptom"), "title": r.get("title") or "",
                            "opened": r["t"], "touched": r["t"], "status": "open", "result": None, "answers": {},
                            "entries": []}
        c["touched"] = max(c["touched"], r["t"])
        c["entries"].append({k: v for k, v in r.items() if k != "case"})
        kind = r.get("kind")
        if kind == "answer" and isinstance(r.get("check"), int):
            i = r["check"]
            if r.get("a") in ("yes", "no"):
                c["answers"][i] = {"a": r["a"], "by": r.get("by") or "you", "short": r.get("short") or "", "t": r["t"]}
                if r.get("over"):   # decision 472: a person's Yes over what the tool found
                    c["answers"][i]["over"] = True
            else:   # asked again: this check, and with "after" every check behind it
                for k in [k for k in c["answers"] if k == i or (r.get("after") and k > i)]:
                    del c["answers"][k]
        elif kind == "close":
            c["status"], c["result"] = "closed", r.get("result")
        elif kind == "reopen":
            c["status"], c["result"] = "open", None
        elif kind == "pickup" and r.get("how") == "start":
            c["answers"].clear()   # decision 676: started over, every check is asked again
    return out


def case(case_id, path=None, now=None):
    """One case with every entry, or None."""
    return _build(_rows(path, now)).get(str(case_id))


def summary(c):
    """A case as History lists it."""
    kinds = [e.get("kind") for e in c["entries"]]
    no = [a for _i, a in sorted(c["answers"].items()) if a["a"] == "no"]
    return {"id": c["id"], "robot": c["robot"], "symptom": c["symptom"], "title": c["title"], "opened": c["opened"],
            "touched": c["touched"], "status": c["status"], "result": c["result"],
            "result_word": RESULTS.get(c["result"], "Closed") if c["status"] == "closed" else "Open",
            "cause": no[0]["short"] if no else None,
            "counts": {"answers": sum(1 for e in c["entries"] if e.get("kind") == "answer" and e.get("a")),
                       "runs": kinds.count("run"), "changes": kinds.count("gains") + kinds.count("edit"),
                       "notes": kinds.count("note")}}


def cases(robot=None, path=None, now=None):
    """Every case, newest first; with ``robot``, that robot's only."""
    out = [summary(c) for c in _build(_rows(path, now)).values() if robot is None or c["robot"] == robot]
    return sorted(out, key=lambda c: -c["touched"])


def open_case(robot, symptom, title, snapshot=None, path=None, now=None, create=True):
    """The case to work this problem in: the newest one for this robot and problem that is still open
    and was touched within RESUME_DAYS, else a new one (``create`` False: else none). Returns
    ``(case, resumed)``."""
    now = now or time.time()
    built = _build(_rows(path, now))
    old = [c for c in built.values() if c["robot"] == robot and c["symptom"] == symptom and c["status"] == "open"
           and now - c["touched"] <= RESUME_DAYS * 86400.0]
    if old:
        return max(old, key=lambda c: c["touched"]), True
    if not create:
        return None, False
    cid = _id(now, set(built))
    add(cid, "open", path, now, robot=robot, symptom=symptom, title=clip(title, 160), snapshot=snapshot or None)
    return case(cid, path, now), False


def last_fix(robot, since, path=None, now=None, of=None):
    """Decision 770: the newest fix marked done on this robot at ``since`` (unix seconds) or later, in the case
    of any problem, open or closed: ``{"t", "for"}`` (the check it was for, by its short name), or None.
    ``of`` (decision 771): only the fixes of these checks, ``{(problem, short name)}``."""
    rows = _rows(path, now)
    for r in reversed(rows):
        if r["t"] >= since and r.get("kind") == "answer" and r.get("why") == "fixed":
            if any(o.get("kind") == "open" and o.get("case") == r.get("case") and o.get("robot") == robot
                   and (of is None or (o.get("symptom"), r.get("short")) in of) for o in rows):
                return {"t": r["t"], "for": str(r.get("short") or "")}
    return None


def last_worked(c):
    """Decision 676: when a person last did something in this case (an answer, a note, a run, a change),
    or None. Its opening line, the tool's own findings and a deploy asking a check again are nobody's work."""
    ts = [e["t"] for e in (c or {}).get("entries") or []
          if e.get("kind") != "open" and not (e.get("kind") == "answer" and (e.get("by") == "tool" or e.get("why") == "deploy"))]
    return max(ts) if ts else None


def answers_for(c, checks):
    """A case's answers laid over today's checks: ``[{"a", "by"} or None]``, one a check. An answer
    comes back only when the check at that place still has the same short name: a catalog that
    changed since must not mark the wrong check."""
    out = []
    for i, k in enumerate(checks):
        a = (c.get("answers") or {}).get(i)
        same = a and (a.get("short") or "") == short_of(k)
        out.append(dict({"a": a["a"], "by": a["by"]}, **({"over": True} if a.get("over") else {})) if same else None)
    return out


def net_changes(groups):
    """Several lists of ``{"key", "old", "new"}`` in order, as one: each key's first old and last new,
    without the keys that ended where they began."""
    first, last, order = {}, {}, []
    for g in groups:
        for ch in g or []:
            k = ch.get("key")
            if k not in first:
                first[k] = ch.get("old")
                order.append(k)
            last[k] = ch.get("new")
    return [{"key": k, "old": first[k], "new": last[k]} for k in order if first[k] != last[k]]


def merged(entries):
    """Entries as the page lists them. A tune's many runs of one test in a row become one line that
    counts them and opens the last; the gain changes between them fold into it as one net change."""
    out = []
    for e in entries:
        e = dict(e)
        if e.get("kind") == "run":
            j = len(out) - 1
            while j >= 0 and out[j].get("kind") == "gains":
                j -= 1
            last = out[j] if j >= 0 else None
            if last and last.get("kind") == "run" and last.get("test") == e.get("test") and e["t"] - last["t"] <= MERGE_S:
                between = [g.get("changes") for g in out[j + 1:]]
                del out[j:]
                e.update(n=last.get("n", 1) + 1, first=last.get("first", last["t"]))
                net = net_changes([last.get("changes"), *between])
                if net:
                    e["changes"] = net
        out.append(e)
    return out
