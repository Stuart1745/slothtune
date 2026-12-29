"""Decision 622: the first day back with the robots, as a list to tick off, with what each check said.

``docs/ROBOT_DAY.md`` ("The first day back") is the plan and the only copy of it: its tables are read here, so a
line changed there changes on the page. What a person found is kept beside the runs
(``data/first_day.jsonl``), one line an answer, the newest for a check on a robot counting. A note is a person's
own words: like the case files (caselog.py) it stays on this laptop, is never committed and never shared.

A check is known by its own words, so moving it in the plan keeps its answer, and rewriting it asks again.
"""
from __future__ import annotations

import hashlib
import os
import re
import time

from . import flaglog, runs

PLAN = os.path.join(runs.REPO, "docs", "ROBOT_DAY.md")
FOUND = os.path.join(runs.DATA, "first_day.jsonl")
SECTION = "The first day back"
KEEP_DAYS = 400
NOTE_MAX = 600
RESULTS = {"ok": "As it should", "other": "Something else", "skip": "Couldn't do it"}
# "(611)", "(491, 492)", "(464 to 472)", "(decision 507)": for whoever wrote the plan, not whoever does it.
_NUMBERS = re.compile(r"\s*\((?:decisions? )?\d{3}(?:(?:, | to | and )\d{3})*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _words(cell):
    return _LINK.sub(r"\1", _NUMBERS.sub("", cell)).strip()


def _id(do):
    return hashlib.sha256(re.sub(r"\W+", " ", do.lower()).strip().encode()).hexdigest()[:10]


def plan(text=None):
    """``{"hour": [...], "groups": [{"key", "title", "intro", "rows": [{"id", "do", "expect"}]}]}``."""
    if text is None:
        try:
            with open(PLAN, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            text = ""
    part = re.split(r"(?m)^## ", text)
    part = next((p for p in part if p.startswith(SECTION)), "")
    out = {"hour": [], "groups": []}
    for block in re.split(r"(?m)^### ", part)[1:]:
        head, _, body = block.partition("\n")
        rows, intro, table = [], [], False
        for ln in body.splitlines():
            if ln.startswith("|"):
                table = True
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if len(cells) == 3 and cells[0] == "☐":
                    do = _words(cells[1])
                    rows.append({"id": _id(do), "do": do, "expect": _words(cells[2])})
            elif ln.strip() and not table:
                intro.append(ln.strip())
        if rows:
            key, _, title = head.partition(". ")
            out["groups"].append({"key": key.strip(), "title": title.strip(), "intro": _words(" ".join(intro)), "rows": rows})
        elif not out["groups"]:
            items = re.split(r"(?m)^\d+\. ", body)[1:]
            out["hour"] = [_words(" ".join(x.split())) for x in items]
    return out


def found(path=None, now=None):
    """``{check id: {robot: {"result", "note", "t"}}}``: the newest answer for each. One taken back is gone."""
    out = {}
    for r in flaglog.read(path or FOUND, now, KEEP_DAYS):
        cid, robot = r.get("id"), r.get("robot")
        if not cid or not robot:
            continue
        if r.get("result") in RESULTS:
            out.setdefault(cid, {})[robot] = {"result": r["result"], "note": str(r.get("note") or ""), "t": r["t"]}
        else:
            out.get(cid, {}).pop(robot, None)
    return {k: v for k, v in out.items() if v}


def add(cid, robot, result, note="", path=None, now=None):
    """Keeps one answer, or takes it back (``result`` None). Returns what is wrong with it, or ""."""
    rows = {r["id"]: r for g in plan()["groups"] for r in g["rows"]}
    if cid not in rows:
        return "That check isn't in the plan any more. Close this and open it again."
    if result is not None and result not in RESULTS:
        return "Pick As it should, Something else or Couldn't do it."
    if not robot:
        return "Pick a robot project first."
    flaglog._append(path or FOUND, {"t": round(now or time.time(), 1), "id": cid, "robot": robot, "result": result,
                                    "note": " ".join(str(note or "").split())[:NOTE_MAX] if result else "", "do": rows[cid]["do"]})
    return ""


def view(robot=None, path=None, now=None):
    """The plan with what was found: each check's ``mine`` (this robot's answer) and ``others``."""
    p, got = plan(), found(path, now)
    for g in p["groups"]:
        for r in g["rows"]:
            by = got.get(r["id"], {})
            r["mine"] = by.get(robot)
            r["others"] = [dict(v, robot=k) for k, v in sorted(by.items()) if k != robot]
        said = [{a["result"] for a in by.values()} for by in (got.get(r["id"], {}) for r in g["rows"])]
        g["done"] = sum(bool(x - {"skip"}) for x in said)       # on either robot
        g["odd"] = sum("other" in x for x in said)
    return dict(p, robot=robot, results=RESULTS, done=sum(g["done"] for g in p["groups"]),
                total=sum(len(g["rows"]) for g in p["groups"]))


def report(path=None, now=None):
    """What was found, as text to send: what went differently first, then what couldn't be done, what is left, and what
    did what it should."""
    v = view(None, path, now)
    plain = lambda s: re.sub(r"\*\*|`", "", s)  # noqa: E731
    said = {k: [] for k in RESULTS}
    left = []
    for g in v["groups"]:
        for r in g["rows"]:
            if not r["others"]:
                left.append(f"- {g['key']}. {plain(r['do'])}")
            for a in r["others"]:
                when = time.strftime("%m-%d %H:%M", time.localtime(a["t"]))
                text = f"- {a['robot']}, {when}, {g['key']}. {plain(r['do'])}"
                if a["result"] == "other":
                    text += f"\n  Should: {plain(r['expect'])}"
                if a["note"] or a["result"] == "other":
                    text += f"\n  Said: {a['note'] or '(nothing written down)'}"
                said[a["result"]].append(text)
    out = [f"The first day back: {v['done']} of {v['total']} checks done."]
    for title, rows in (("Something else happened", said["other"]), ("Couldn't be done", said["skip"]), ("Not done yet", left),
                        ("As it should", said["ok"])):
        if rows:
            out += ["", f"{title} ({len(rows)})"] + rows
    return "\n".join(out)
