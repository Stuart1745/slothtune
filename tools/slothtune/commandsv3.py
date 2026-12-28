"""Decision 501: the running commands of a Commands v3 (2027) robot, from WPILib's own scheduler data.

Sloth Tune's robot library lists the running commands itself (``CommandLog.java``), by hooking the
Commands v2 scheduler. WPILib's Commands v3 has a different scheduler, which logs itself: a protobuf
``wpi.proto.ProtobufScheduler`` each loop, with every running command's number, name, parent, what it
requires and whether it is a default command. This turns those into the very list ``CommandLog`` writes
(``path|needs|kinds``, parents first), so the timeline draws both alike.

Decision 502: the scheduler also times itself and each command, every loop (:func:`times`). WPILib runs a
command's children apart from it, so its time is its own work, except in the loop a child starts in:
the child then runs at once, inside its parent (Scheduler.java, read December 27, 2026). That first
time is taken out of the parent's, so nothing is counted twice. A child that started and ended inside
one loop is never listed, and its time stays with its parent.

What it doesn't have: how a command ended (finished, or interrupted and by what), and what kind of group
a parent is. Read by the message's published field numbers, checked against the example log its authors
put on AdvantageScope's pull request 565 (a simulator's). No real robot has written one here yet.
"""

import math
import struct

from .dslog import pb_fields

TYPE = "proto:wpi.proto.ProtobufScheduler"
ACTIVE = "/RealOutputs/SlothTune/Commands/Active"       # activity.ACTIVE: the list this stands in for
TIME = "/RealOutputs/SlothTune/Commands/SchedulerMS"    # the scheduler's own time each loop, ms
_RUNNING, _LOOP_MS = 2, 3                               # ProtobufScheduler
_ID, _PARENT, _NAME, _NEEDS, _MS, _DEFAULT = 1, 2, 3, 5, 6, 8   # ProtobufCommand; a mechanism's name is its field 1
SLOW_MS = 20.0                                          # a whole robot loop: the scheduler alone made it late


def _clean(b):
    """A name fit for a path, by CommandLog.clean's rule."""
    s = bytes(b).decode("utf-8", "replace").strip()
    return "".join("-" if c in "/|" or c < " " or c == "\x7f" else c for c in s) or "Command"


def _ms(wt, v):
    """A time in ms, or None: the scheduler says -1 before a command's first run."""
    if wt != 1 or len(v) != 8:
        return None
    x = struct.unpack("<d", bytes(v))[0]
    return x if math.isfinite(x) and x >= 0 else None


def _command(data):
    c = {"id": None, "parent": None, "name": "Command", "needs": [], "default": False, "ms": None}
    for num, wt, v in pb_fields(data):
        if num == _ID and wt == 0:
            c["id"] = v
        elif num == _PARENT and wt == 0:
            c["parent"] = v
        elif num == _NAME and wt == 2:
            c["name"] = _clean(v)
        elif num == _NEEDS and wt == 2:
            c["needs"] += [_clean(x).replace(",", "-") for n, w, x in pb_fields(v) if n == 1 and w == 2]
        elif num == _MS:
            c["ms"] = _ms(wt, v)
        elif num == _DEFAULT and wt == 0:
            c["default"] = bool(v)
    return c


def pick(entries):
    """The scheduler entry to read, of ``{entry name: [(seconds, bytes)]}``: the one with the most in it. A log
    can hold the same scheduler twice, logged and as NetworkTables ("NT:") saw it, and in the example log the
    logged one is 1,929 snapshots with no command in any while the other has them all."""
    return max(entries.values(), key=lambda seq: sum(len(b) for _, b in seq), default=[])


def active(snapshots):
    """The list half of :func:`read`."""
    return read(snapshots)[0]


def label(path):
    """activity.label_of, without its import: 'Score > Raise' from 'Score/Raise#2'."""
    return " > ".join(p.partition("#")[0] or "(no name)" for p in path.split("/"))


def times(loops):
    """Decision 502: which command used the loop. ``loops`` is ``[(seconds, scheduler ms, {path: own ms})]``.
    ``{"rows": [{"label", "loops", "mean_ms", "max_ms", "max_at"}], "slow": [{"t", "ms", "top", "rest_ms"}],
    "max_ms"}``: the rows by their worst loop, the ``slow`` loops being those the scheduler alone
    took SLOW_MS or more of, with the commands that took the most of each. None when nothing was timed."""
    rows, slow, top = {}, [], 0.0
    for t, ms, own in loops:
        by = {}
        for path, x in own.items():
            by[label(path)] = by.get(label(path), 0.0) + x
        for name, x in by.items():
            r = rows.setdefault(name, {"label": name, "loops": 0, "sum": 0.0, "max_ms": -1.0, "max_at": t})
            r["loops"] += 1
            r["sum"] += x
            if x > r["max_ms"]:
                r["max_ms"], r["max_at"] = x, t
        if ms is None:
            continue
        top = max(top, ms)
        if ms >= SLOW_MS:
            most = sorted(by.items(), key=lambda kv: -kv[1])[:2]
            slow.append({"t": t, "ms": round(ms, 1), "top": [[n, round(x, 1)] for n, x in most if x >= 1.0],
                         "rest_ms": round(max(0.0, ms - sum(by.values())), 1)})
    if not rows:
        return None
    out = sorted(rows.values(), key=lambda r: (-r["max_ms"], r["label"]))
    return {"rows": [{"label": r["label"], "loops": r["loops"], "mean_ms": round(r["sum"] / r["loops"], 2),
                      "max_ms": round(r["max_ms"], 2), "max_at": round(r["max_at"], 3)} for r in out],
            "slow": slow, "max_ms": round(top, 2)}


def read(snapshots):
    """``(lists, loops)`` from ``[(seconds, bytes)]``. ``lists``: ``[(seconds, [path|needs|kinds])]``, one entry
    each time the list changed. ``loops``: :func:`times`'s, one for each snapshot.

    A command's number is its own for as long as it runs, so one that ended and started again between two
    snapshots gets a new path (``name#2``) and is drawn as two. A snapshot that can't be read is skipped."""
    out, loops, paths, was = [], [], {}, None

    def timed(new):
        own = {i: c["ms"] for i, c in by_id.items() if c["ms"] is not None}
        for i in new:           # its first run was inside its parent's
            up = by_id[i]["parent"]
            if up in own and i in own and up != i:
                own[up] -= by_id[i]["ms"]
        loops.append((t, loop_ms, {paths[i]: max(0.0, x) for i, x in own.items()}))

    for t, raw in snapshots:
        try:
            fields = pb_fields(bytes(raw))
            now = [_command(v) for num, wt, v in fields if num == _RUNNING and wt == 2]
        except (ValueError, IndexError):
            continue
        loop_ms = next((_ms(wt, v) for num, wt, v in fields if num == _LOOP_MS), None)
        by_id = {c["id"]: c for c in now if c["id"] is not None}
        ids = tuple(by_id)
        if ids == was:
            timed(())
            continue
        new = [i for i in ids if i not in paths] if was is not None else []
        was = ids
        last = set(paths.values())
        paths = {i: p for i, p in paths.items() if i in by_id}
        lines = {}

        def place(i, above=()):
            c = by_id[i]
            up = c["parent"] if c["parent"] in by_id and c["parent"] not in above and c["parent"] != i else None
            base = place(up, above + (i,)) + "/" if up is not None else ""
            if i not in paths:
                p, n = base + c["name"], 2
                while p in last or p in paths.values():
                    p, n = f"{base}{c['name']}#{n}", n + 1
                paths[i] = p
            if i not in lines:
                lines[i] = f"{paths[i]}|{','.join(c['needs'])}|{'default' if c['default'] else ''}"
            return paths[i]

        for i in by_id:
            place(i)
        timed(new)
        out.append((t, sorted(lines.values(), key=lambda s: s.partition("|")[0].count("/"))))
    return out, loops
