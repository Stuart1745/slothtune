"""Decision 501: the running commands of a Commands v3 (2027) robot, from WPILib's own scheduler data.

Sloth Tune's robot library lists the running commands itself (``CommandLog.java``), by hooking the
Commands v2 scheduler. WPILib's Commands v3 has a different scheduler, which logs itself: a protobuf
``wpi.proto.ProtobufScheduler`` each loop, with every running command's number, name, parent, what it
requires and whether it is a default command. This turns those into the very list ``CommandLog`` writes
(``path|needs|kinds``, parents first), so the timeline draws both alike.

What it doesn't have: how a command ended (finished, or interrupted and by what), and what kind of group
a parent is. Read by the message's published field numbers, checked against the example log its authors
put on AdvantageScope's pull request 565 (a simulator's). No real robot has written one here yet.
"""

from .dslog import pb_fields

TYPE = "proto:wpi.proto.ProtobufScheduler"
ACTIVE = "/RealOutputs/SlothTune/Commands/Active"       # activity.ACTIVE: the list this stands in for
_RUNNING = 2                                            # ProtobufScheduler
_ID, _PARENT, _NAME, _NEEDS, _DEFAULT = 1, 2, 3, 5, 8   # ProtobufCommand; a mechanism's name is its field 1


def _clean(b):
    """A name fit for a path, by CommandLog.clean's rule."""
    s = bytes(b).decode("utf-8", "replace").strip()
    return "".join("-" if c in "/|" or c < " " or c == "\x7f" else c for c in s) or "Command"


def _command(data):
    c = {"id": None, "parent": None, "name": "Command", "needs": [], "default": False}
    for num, wt, v in pb_fields(data):
        if num == _ID and wt == 0:
            c["id"] = v
        elif num == _PARENT and wt == 0:
            c["parent"] = v
        elif num == _NAME and wt == 2:
            c["name"] = _clean(v)
        elif num == _NEEDS and wt == 2:
            c["needs"] += [_clean(x).replace(",", "-") for n, w, x in pb_fields(v) if n == 1 and w == 2]
        elif num == _DEFAULT and wt == 0:
            c["default"] = bool(v)
    return c


def pick(entries):
    """The scheduler entry to read, of ``{entry name: [(seconds, bytes)]}``: the one with the most in it. A log
    can hold the same scheduler twice, logged and as NetworkTables ("NT:") saw it, and in the example log the
    logged one is 1,929 snapshots with no command in any while the other has them all."""
    return max(entries.values(), key=lambda seq: sum(len(b) for _, b in seq), default=[])


def active(snapshots):
    """``[(seconds, [path|needs|kinds])]`` from ``[(seconds, bytes)]``, one entry each time the list changed.

    A command's number is its own for as long as it runs, so one that ended and started again between two
    snapshots gets a new path (``name#2``) and is drawn as two. A snapshot that can't be read is skipped."""
    out, paths, was = [], {}, None
    for t, raw in snapshots:
        try:
            now = [_command(v) for num, wt, v in pb_fields(bytes(raw)) if num == _RUNNING and wt == 2]
        except (ValueError, IndexError):
            continue
        by_id = {c["id"]: c for c in now if c["id"] is not None}
        ids = tuple(by_id)
        if ids == was:
            continue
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
        out.append((t, sorted(lines.values(), key=lambda s: s.partition("|")[0].count("/"))))
    return out
