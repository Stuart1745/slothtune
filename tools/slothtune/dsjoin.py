"""One run of the robot across two of the Driver Station's logs (decision 623).

NI's Driver Station closes its log and begins another whenever it loses the robot for about two seconds, or
the robot code starts again. In the 48 real sessions on this laptop no gap inside a log is longer than 2 s,
and every start of the robot code begins a new log. So the worst things a match can hold, the robot code
dying, the roboRIO restarting or the link gone for a minute, fall between two files, and a reader of one file
sees neither the trouble nor what came before it.

Here a log that ends with the robot still enabled is read together with the one that follows it, on the first
one's clock, as if the Driver Station had never split it. ``log["breaks"]`` says where, and what each was:

* ``"link"``: the robot code was already running when the robot was heard again. Only the link was lost.
* ``"code"``: the roboRIO went on answering with no robot code, and then the code started.
* ``"rio"``: everything stopped at once, and the robot code started again: the roboRIO restarted.

A log that ends with the robot disabled is left alone: a deploy, a restart of the code and switching the
robot off between runs all look like that, and they are not trouble. In the real sessions every one of the
restarts came 47 s or more after the robot was last enabled, so none of them is joined.
"""

import glob
import os
import struct

from . import dslog as D

JOIN_MAX_S = 120.0      # a roboRIO is back in about half a minute and a radio in about one; a battery swap can be this quick
DRIVEN_S = 1.0          # enabled this close to the last time the robot code was heard: it was being driven
CODE_TAIL_S = 5.0       # the log goes on this long after the code was last heard: the roboRIO still answered (10 to 16 s
                        # in the real restarts, 2 s when the link or the robot's power went)
CODE_UP_S = 3.0         # the code heard within this of the next log's start was running already (0.0 s in every real one)
SMALLEST = 14           # bytes in the shortest record: how long a log can be at most, from its size alone

_ENDS = {}              # {(path, mtime, size): _end's reading}: each log's end is looked at once


def _events(dsl):
    p = dsl[:-6] + ".dsevents"
    try:
        with open(p, "rb") as fh:
            return D.read_dsevents(fh.read())
    except (OSError, ValueError, struct.error):
        return []


def _end(dsl):
    """How a log ended, from its flags alone (a tenth of the time a whole read takes): ``{"start", "end",
    "heard", "driven", "real"}``. ``driven``: the robot was enabled as its code was last heard. ``real``: its
    battery reading moves, as a simulator's never does. None when the file can't be read."""
    try:
        st = os.stat(dsl)
        key = (dsl, st.st_mtime, st.st_size)
        if key not in _ENDS:
            with open(dsl, "rb") as fh:
                data = fh.read()
            if len(data) < D.HEADER or struct.unpack_from(">i", data, 0)[0] != 4:
                raise ValueError("not a version 4 log")
            start, pos, at = D._lv_time(data, 4), D.HEADER, []
            while pos + SMALLEST <= len(data):
                at.append(pos)
                n = data[pos + 13]
                pos += SMALLEST + (n if n in (25, 33) else 0)
            # A bit set means the flag is off: 0 disabled, 1 autonomous, 2 teleop.
            mode = lambda i: ~data[at[i] + 5] & 7  # noqa: E731
            last = next((i for i in range(len(at) - 1, -1, -1) if mode(i)), None)
            near = range(max(0, (last or 0) - int(DRIVEN_S / D.PERIOD)), (last or 0) + 1)
            _ENDS[key] = {"start": start, "end": start + len(at) * D.PERIOD, "heard": last is not None,
                          "driven": last is not None and any(mode(i) & 6 and not mode(i) & 1 for i in near),
                          "real": len({data[p + 3:p + 5] for p in at}) > 1}
        return _ENDS[key]
    except (OSError, ValueError, struct.error):
        return None


def _beside(dsl):
    """Every session in this one's folder, oldest first."""
    return sorted(glob.glob(os.path.join(glob.escape(os.path.dirname(os.path.abspath(dsl))), "*.dslog")), key=os.path.basename)


def _next_to(dsl, step):
    files = _beside(dsl)
    names = [os.path.basename(f) for f in files]
    name = os.path.basename(dsl)
    i = names.index(name) + step if name in names else -1
    return files[i] if 0 <= i < len(files) else None


def before(dsl):
    """The log this one carries on from, or None: the one just before it ended with the robot being driven,
    :data:`JOIN_MAX_S` or less before this one began. One that never heard the robot code carries a break on
    (code that crashes again and again as it starts writes a log each time)."""
    prev = _next_to(dsl, -1)
    a0, b0 = D.start_of(prev) if prev else None, D.start_of(dsl)
    if a0 is None or b0 is None or not a0 < b0:
        return None
    try:
        if b0 - (a0 + os.path.getsize(prev) / SMALLEST * D.PERIOD) > JOIN_MAX_S:
            return None         # too long ago, however short its records: not worth opening
    except OSError:
        return None
    a = _end(prev)
    if not a or not a["real"] or not -2.0 <= b0 - a["end"] <= JOIN_MAX_S:
        return None
    if not (a["driven"] or (not a["heard"] and before(prev))):
        return None
    b = _end(dsl)
    if not b or not b["real"]:
        return None             # a simulator, straight after the robot
    ta, tb = D._team(_events(prev)), D._team(_events(dsl))
    return None if ta and tb and ta != tb else prev


def chain(dsl):
    """This log and those that carry on from it, in order."""
    out = [dsl]
    while True:
        nxt = _next_to(out[-1], 1)
        if not nxt or before(nxt) is None:
            return out
        out.append(nxt)


def stamp(dsl):
    """What a kept read of this run depends on: each of its files' path, time and size."""
    out = []
    for f in chain(dsl):
        st = os.stat(f)
        out.append((f, st.st_mtime, st.st_size))
    return tuple(out)


def head(dsl, links_only=False):
    """The log the run this one belongs to began with. ``links_only``: back over a lost link and no further.
    The robot's own match log runs on through one, and starts again with the robot code."""
    while True:
        prev = before(dsl)
        if not prev or (links_only and any(b["kind"] != "link" for b in read(prev, whole=False)[0]["breaks"])):
            return dsl
        dsl = prev


def _load(dsl):
    with open(dsl, "rb") as fh:
        return D.read_dslog(fh.read()), _events(dsl)


def _append(log, events, more, said):
    """``more`` after ``log``, on its clock, with nothing heard in between. Returns where it begins."""
    n = max(0, int(round((more["start"] - log["start"]) / D.PERIOD)) - len(log["connected"]))
    nothing = {"brownout": False, "watchdog": False, "connected": False, "enabled": False, "auto": False, "pdh_amps": None}
    for k, vals in log.items():
        if isinstance(vals, list) and k in more:
            vals += [nothing.get(k, 0.0)] * n + more[k]
    at = len(log["connected"]) - len(more["connected"])
    events += [(t + at * D.PERIOD, x) for t, x in said]
    return at


def _breaks(log, events, joins):
    """What each join was. ``joins``: ``[(the first log's length, where the next begins)]``. ``at``: the first
    record without the robot code; ``to``: the record it was heard again in, None when it never was."""
    conn, out = log["connected"], []
    for z, b in joins:
        at = next((i for i in range(z - 1, -1, -1) if conn[i]), -1) + 1
        if out and out[-1]["at"] == at:
            continue            # the same break: the code never reported in the log between
        to = next((i for i in range(z, len(conn)) if conn[i]), None)
        till = (len(conn) if to is None else to) * D.PERIOD + CODE_UP_S
        began = to is None or any(z * D.PERIOD - 1 <= t <= till and D._PROGRAM_START in (x or "") for t, x in events)
        nearest = max(x for _, x in joins if to is None or x <= to)
        if not began and (to - nearest) * D.PERIOD <= CODE_UP_S:
            kind = "link"
        else:
            kind = "code" if (z - at) * D.PERIOD >= CODE_TAIL_S else "rio"
        out.append({"at": at, "to": to, "kind": kind})
    return out


def read(dsl, whole=True):
    """``(log, events)`` for the run that began in this file, as :func:`dslog.read_dslog` and
    :func:`dslog.read_dsevents` give them, with ``log["breaks"]``.

    ``whole=False`` stops as the robot code is heard again after the first restart: what one of the robot's
    own match logs can be laid beside, since the next start of the code begins another."""
    files = chain(dsl)
    log, events = _load(files[0])
    joins = []
    for f in files[1:]:
        try:
            more, said = _load(f)
        except (OSError, ValueError, struct.error):
            break
        z = len(log["connected"])
        joins.append((z, _append(log, events, more, said)))
    log["breaks"] = _breaks(log, events, joins)
    if not whole:
        stop = next((b for b in log["breaks"] if b["kind"] != "link"), None)
        if stop and stop["to"] is not None:
            n = stop["to"] + 1
            for k, vals in log.items():
                if isinstance(vals, list) and k != "breaks":
                    del vals[n:]
            events = [(t, x) for t, x in events if t <= n * D.PERIOD]
            log["breaks"] = [b for b in log["breaks"] if b["at"] <= stop["at"]]
    return log, events


def restarts(log):
    """Each time the robot code had to start again with the robot being driven: ``[{"at_s", "length_s",
    "kind"}]``. ``length_s``: how long the robot was without its code, None when it never came back."""
    return [{"at_s": round(b["at"] * D.PERIOD, 1), "kind": b["kind"],
             "length_s": None if b["to"] is None else round((b["to"] - b["at"]) * D.PERIOD, 1)}
            for b in log.get("breaks") or [] if b["kind"] != "link"]
