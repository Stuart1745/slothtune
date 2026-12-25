"""Decision 298: the A Check, before and after every match (Stuart 12-10: "we do a check before we go out
and after we come back"). The team's own A Check, six seasons of it, made the default: a Pre-flight
and a Post-flight do/confirm list, in its order - the battery on the Battery Beak, look and touch every
part, everything home, the robot on and enabling, the Driver Station, test drive, test each mechanism,
vision and auto, reset, a fresh battery (decision 340: fully charged, rested and not used since, which
the robot checks); after: the Driver Station on its charger, wipe the wheels,
go over the log with the drive team, the battery's numbers, swap bumpers.

Sloth Tune adds what it can see: an item with ``live`` ticks itself from the robot (robot on, it
enables, the battery at rest, every motor OK, the robot's own checks, a controller on port 1, a tag in
view, the newest match log read). The rest stay a person's. The parts to look at and test come from
the robot's code: the swerve modules and each mechanism it registers.

A team's own list lives in slothtune.json (``matchChecks``: ``{"pre": [...], "post": [...]}``, each
item ``{"text", "sub": [...], "live"}``), saved after a preview like every other change. One line
``{"each": "mechanism"}`` stands for every mechanism. Each saved check is one line of
``runs/data/match_checks.jsonl`` on this laptop.

Decision 425: a saved check keeps the items left open by their IDs too (``open_ids``, beside their
words in ``open``), so the same item can be followed from check to check: one left open ``STUCK``
checks running, in the same phase, is named on the page (``left_open``). It says the item was not
ticked, not why: skipped, or tried and not passing. Checks saved before this kept only the words;
they still read, matched to today's list by those words.
"""

from __future__ import annotations

import json
import os
import re
import time

from . import runs

PATH = os.path.join(runs.DATA, "match_checks.jsonl")
PHASES = ("pre", "post")
TITLES = {"pre": "Pre-flight", "post": "Post-flight"}

# What the page can tick by itself, and how it says so (match.js reads the robot for each).
LIVE = {
    "on": "the robot is connected",
    "enables": "seen enabled since this check started",
    "battery": "12.8 V or more at rest",
    # Decision 340 (Stuart 12-18: "I want the battery before a match to be fresh"): the robot's verdict.
    "fresh": "the battery in is fresh: fully charged, rested, not used since",
    "motors": "every motor OK, none broken or hot",
    "checks": "nothing in the robot's own checks",
    "controller": "a controller on Driver Station port 1",
    "tags": "the camera sees a tag",
    "log": "the newest match log was read",
    "auto": "the auto the robot will run, and its file",   # decision 298b: autopick.py
    "pit": "the pit test passed, on blocks",                 # decision 298a: match.js runPit
}

INSPECT = "Look and touch: damage, loose parts, chain and belt tension, axles and collars"


def _mech_subs(kind):
    k = (kind or "").upper()
    if k in ("PIVOT", "ELEVATOR"):
        return ["Home position", "Moves to each setpoint", "Stops at its limits"]
    if k in ("FLYWHEEL", "ROLLER"):
        return ["Spins in", "Spins out", "With a game piece"]
    return ["Moves both ways", "With a game piece"]


def default(phase):
    """The A Check as the team runs it, for a swerve robot. ``{"each": "mechanism"}`` expands later."""
    if phase == "pre":
        return [
            {"text": "Battery Beak the robot's battery: replace it if under 100%", "battery": "beak"},
            {"text": INSPECT, "sub": ["All four swerve modules", {"each": "mechanism"}, "Bumpers: on tight, the right color",
                                      "Electronics: plugs seated, battery strapped, main breaker"]},
            {"text": "Every mechanism at its home position"},
            {"text": "Robot turns on", "live": "on"},
            {"text": "Driver Station", "sub": ["Laptop charged", {"text": "All controllers plugged in", "live": "controller"},
                                               "All buttons register (Joysticks, Press every button)"]},
            {"text": "Robot enables", "live": "enables"},
            # Decision 298a (Stuart 12-10: "always on blocks in pits"): Sloth Tune runs it, on blocks only.
            {"text": "Pit test on blocks: every wheel steers and spins, every mechanism moves", "live": "pit"},
            {"text": "The robot's own checks are clear", "sub": [{"text": "Every motor OK", "live": "motors"},
                                                                 {"text": "Nothing in What looks wrong", "live": "checks"}]},
            {"text": "Test drive", "sub": ["Forward and back", "Side to side", "Turn both ways",
                                           "Field-relative: forward stays forward after a turn"]},
            {"each": "mechanism", "text": "Test {name}"},
            {"text": "Dry-test vision", "sub": [{"text": "The camera sees a tag", "live": "tags"}]},
            {"text": "Dry-test auto", "sub": [{"text": "The right auto is selected", "live": "auto"}, "Auto enables"]},
            {"text": "Turn the robot off, and reset every mechanism to its start position"},
            # Decision 340: fresh, not a load test - fully charged, rested, and not used since.
            {"text": "A fresh battery in: fully charged, rested, not used since it was charged", "battery": "fresh"},
            {"text": "The used battery on the charger"},
        ]
    return [
        {"text": "Driver Station on its charger"},
        {"text": INSPECT, "sub": ["All four swerve modules", {"each": "mechanism"}, "Bumpers", "Electronics"]},
        {"text": "Wipe ALL wheels with a rag and isopropyl alcohol", "sub": ["Drive wheels", "Intake wheels"]},
        {"text": "Reset the robot to its start position"},
        {"text": "Robot turns on", "live": "on"},
        {"text": "Robot enables", "live": "enables"},
        {"text": "Programmers go over the log with the drive team",
         "sub": [{"text": "The newest match log read: out-of-bounds conditions", "live": "log"},
                 "The driver's complaints written down"]},
        {"text": "Test drive", "sub": ["Forward and back", "Side to side", "Turn both ways"]},
        {"each": "mechanism", "text": "Test {name}"},
        {"text": "Turn the robot off, and reset it to start"},
        {"text": "Battery Beak the old battery and note it; a fresh one in", "battery": "swap"},
        {"text": "Swap bumpers for the next match"},
    ]


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")[:40] or "item"


def _norm(it):
    if isinstance(it, str):
        return {"text": it}
    return dict(it) if isinstance(it, dict) else {"text": str(it)}


def expand(items, mechanisms, phase):
    """The list as the page shows it: each ``{"each": "mechanism"}`` made one item (or sub-item) per
    mechanism, and every item and sub-item given an ID that stays put between matches."""
    mechs = mechanisms or [{"name": "each mechanism", "kind": None}]
    out, seen = [], set()

    def uid(text):
        base = f"{phase}.{_slug(text)}"
        n, k = base, 2
        while n in seen:
            n, k = f"{base}-{k}", k + 1
        seen.add(n)
        return n

    for raw in items or []:
        it = _norm(raw)
        if it.get("each") == "mechanism":
            for m in mechs:
                text = (it.get("text") or "Test {name}").replace("{name}", m["name"])
                subs = [{"id": uid(text + " " + s), "text": s} for s in _mech_subs(m.get("kind"))]
                out.append({"id": uid(text), "text": text, "sub": subs, "live": None, "battery": None})
            continue
        subs = []
        for s in it.get("sub") or []:
            s = _norm(s)
            if s.get("each") == "mechanism":
                subs += [{"id": uid(it["text"] + " " + m["name"]), "text": m["name"][:1].upper() + m["name"][1:],
                          "live": None} for m in mechs]
            else:
                subs.append({"id": uid(it["text"] + " " + s.get("text", "")), "text": s.get("text", ""),
                             "live": s.get("live") if s.get("live") in LIVE else None})
        live = it.get("live") if it.get("live") in LIVE else None
        # Decision 340: a fresh-battery line ticks itself when the robot says the battery in is fresh.
        live = live or ("fresh" if it.get("battery") == "fresh" and not subs else None)
        out.append({"id": uid(it.get("text", "")), "text": it.get("text", ""), "sub": subs, "live": live,
                    "battery": it.get("battery") if it.get("battery") in ("beak", "fresh", "swap") else None})
    return out


def lists(tune, mechanisms):
    """Both lists, from the team's own (slothtune.json ``matchChecks``) or the A Check, expanded."""
    own = (tune or {}).get("matchChecks") if isinstance(tune, dict) else None
    own = own if isinstance(own, dict) else {}
    return {p: {"title": TITLES[p], "from": "slothtune.json" if isinstance(own.get(p), list) and own.get(p) else "default",
                "items": expand(own[p] if isinstance(own.get(p), list) and own.get(p) else default(p), mechanisms, p)}
            for p in PHASES}


def as_text(items):
    """A list as the editor shows it: one item a line, each sub-item under it starting with "- ",
    a live check after the words in brackets ("[live: on]"), every mechanism as "{each mechanism}"."""
    lines = []
    for raw in items or []:
        it = _norm(raw)
        if it.get("each") == "mechanism":
            lines.append("{each mechanism} " + (it.get("text") or "Test {name}"))
            continue
        tail = f" [live: {it['live']}]" if it.get("live") else f" [battery: {it['battery']}]" if it.get("battery") else ""
        lines.append(it.get("text", "") + tail)
        for s in it.get("sub") or []:
            s = _norm(s)
            if s.get("each") == "mechanism":
                lines.append("- {each mechanism}")
            else:
                lines.append("- " + s.get("text", "") + (f" [live: {s['live']}]" if s.get("live") else ""))
    return "\n".join(lines)


_TAG = re.compile(r"\s*\[(live|battery):\s*([a-z]+)\]\s*$")


def from_text(text):
    """The editor's lines back into a list; refuses a sub-item before any item, or an unknown tag."""
    items, errors = [], []
    for n, line in enumerate((text or "").splitlines(), 1):
        if not line.strip():
            continue
        sub = line.lstrip().startswith("- ")
        body = line.lstrip()[2:].strip() if sub else line.strip()
        tag = _TAG.search(body)
        kind = val = None
        if tag:
            kind, val = tag.group(1), tag.group(2)
            body = body[:tag.start()].rstrip()
            if (kind == "live" and val not in LIVE) or (kind == "battery" and val not in ("beak", "fresh", "swap")):
                errors.append(f"Line {n}: no {kind} check called {val}.")
                continue
        if sub:
            if not items:
                errors.append(f"Line {n}: a sub-item (starting with -) needs an item above it.")
                continue
            entry = {"each": "mechanism"} if body == "{each mechanism}" else {"text": body, **({"live": val} if kind == "live" else {})}
            items[-1].setdefault("sub", []).append(entry)
        elif body.startswith("{each mechanism}"):
            items.append({"each": "mechanism", "text": body[len("{each mechanism}"):].strip() or "Test {name}"})
        else:
            items.append({"text": body, **({kind: val} if kind else {})})
    return items, errors


def save(robot, record, path=None):
    """One check, appended to this laptop's record. Returns what was written."""
    path = path or PATH
    rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "robot": robot, **record}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


STUCK = 3     # an item left open this many checks running, in the same phase, is flagged (decision 425)


def _leaves(items):
    """What a check ticks, as match.js counts it: an item's sub-items, or the item itself when it has none.
    ``[(id, the words as saved, its name on the page)]``: a sub-item is named with its item."""
    out = []
    for it in items or []:
        subs = it.get("sub") or []
        for s in subs:
            out.append((s["id"], s.get("text", ""), f"{it.get('text', '')}: {s.get('text', '')}"))
        if not subs:
            out.append((it["id"], it.get("text", ""), it.get("text", "")))
    return out


def open_items(record, items):
    """The items one saved check left open: ``{id: its words then}``. A check from before decision 425
    (or saved by a page from before it) kept only the words: each is matched to today's list by them,
    and words that fit more than one item (the same sub-item under two mechanisms) count only when
    every one of those was open, so an item is never called open on a guess."""
    words = [str(x).strip() for x in record.get("open") or []]
    ids = record.get("open_ids")
    if isinstance(ids, list) and len(ids) == len(words):      # the page writes them in step, one for one
        return {str(i): w for i, w in zip(ids, words)}
    by_words = {}
    for i, text, _ in _leaves(items):
        by_words.setdefault(str(text).strip()[:200], []).append(i)
    out = {}
    for w in set(words):
        same = by_words.get(w) or []
        if same and words.count(w) >= len(same):
            out.update({i: w for i in same})
    return out


def left_open(records, lists, n=STUCK):
    """Decision 425: for each phase, the items left open in every one of its newest ``n`` saved checks
    or more: ``{"pre": [{"id", "text", "checks", "since"}], "post": [...]}``, in the list's order.
    ``records``: this robot's saved checks, newest first (:func:`history`); ``lists``: :func:`lists`.
    ``checks`` is how many checks running, ``since`` the match of the first of them. A check saved in the
    simulator is practice and isn't counted. An item no longer on the list keeps the words it was saved
    with."""
    out = {}
    for p in PHASES:
        items = ((lists or {}).get(p) or {}).get("items") or []
        names = {i: name for i, _, name in _leaves(items)}
        recs = [r for r in records or [] if r.get("phase") == p and not r.get("sim")]
        rows = []
        if len(recs) >= n:
            opens = [open_items(r, items) for r in recs]
            for i, words in opens[0].items():
                run = 0
                for o in opens:
                    if i not in o:
                        break
                    run += 1
                if run >= n:
                    rows.append({"id": i, "text": names.get(i) or words or i, "checks": run,
                                 "since": recs[run - 1].get("match") or ""})
        order = {i: k for k, i in enumerate(names)}
        out[p] = sorted(rows, key=lambda r: order.get(r["id"], len(order)))
    return out


def history(robot, n=30, path=None):
    """This robot's saved checks, newest first."""
    path = path or PATH
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("robot") == robot:
                    out.append(r)
    except OSError:
        return []
    return out[::-1][:n]
