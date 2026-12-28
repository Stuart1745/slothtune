"""Decision 548: gains the robot runs that no file has.

A gain applied live lasts until the robot code restarts, and a deploy, a reboot and putting an earlier version
back all restart it. Nothing said what that would lose. This works it out from what the robot reports:

- the gains it runs now against the ones it started with (:class:`First`, kept per start of the robot code), when
  Sloth Tune was connected before anything was changed live;
- else, connected later: against the files, for the gains the files set. The robot's own status says when nothing
  was applied since it started, and then there is nothing to lose.

A gain that is what the last deploy put there isn't unsaved: the file is newer than the robot, which a deploy fixes.
"""

from __future__ import annotations

import json
import math
import time

from . import contract as C, teamcode, yagslcfg

# LiveGains.java's words while the robot runs only what it loaded (a test holds the two together).
AS_LOADED = ("Running the gains from the JSON files.", "Ignored a gain change meant for an earlier run")
AS_CODED = ("", "Refused: those gain values are from before the robot code restarted.")
SETTLE_S = 4.0     # after connecting: how long the robot's values take to arrive, at most
CLOSE = 1e-4       # a save rounds; closer than this (relative) is the same gain
LOOPS = {"steer": "steering", "drive": "drive"}


def same(a, b):
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    return abs(a - b) <= CLOSE * max(abs(a), abs(b)) + 1e-12 if num(a) and num(b) else a == b


def _finite(d):
    return {k: float(v) for k, v in d.items() if isinstance(v, (int, float)) and math.isfinite(v)}


def mechanism_gains(link):
    return _finite({f"{s['name']}/{k}": g.get("value") for s in link.systems() for k, g in (s.get("gains") or {}).items()})


class First:
    """The gains the robot code started with, as first seen after each start."""

    def __init__(self):
        self.boot, self.until, self.swerve, self.mech, self.clean, self.coded = None, 0.0, {}, {}, False, True

    def note(self, link, now=None):
        now = time.monotonic() if now is None else now
        boot = link.get("int", C.BOOT_ID) or None
        if boot is None:
            return
        if boot != self.boot:
            self.__init__()
            self.boot, self.until = boot, now + SETTLE_S
        if now > self.until:
            return
        self.clean = self.clean or str(link.get("str", C.GAINS_APPLY_STATUS) or "").startswith(AS_LOADED)
        self.coded = self.coded and str(link.get("str", C.SYSTEMS_APPLY_STATUS) or "") in AS_CODED
        for keep, live in ((self.swerve, _finite(link.gains())), (self.mech, mechanism_gains(link))):
            for k, v in live.items():
                keep.setdefault(k, v)


def _values(texts):
    out = {}
    for rel, text in texts.items():
        try:
            out.update({(rel, p): v for p, v in teamcode._leaves(json.loads(text))})
        except ValueError:
            pass    # a file that isn't JSON: the save says so
    return out


def _name(rel, path):
    if rel == "slothtune.json" and path[0] == "driveFeedforward":
        return f"{path[1]} drive feedforward {path[2]}"
    if rel == "slothtune.json" and path[0] == "podGains":
        return f"{path[1]} {LOOPS.get(path[2], path[2])} {teamcode.GAIN.get(path[3], path[3])}"
    if rel == "slothtune.json" and path[0] == "systems":
        return f"{path[1]} {path[3]}"
    return teamcode.label("swerve/" + rel, path)[1]


def unsaved(project, link, first, last_put=None):
    """``{"rows": [{"what", "robot", "file", "file_set"}], "edits": [{"file", "path", "value"}]}``: what a restart of
    the robot code loses, and the edits that save it."""
    live, status = _finite(link.gains()), str(link.get("str", C.GAINS_APPLY_STATUS) or "")
    known = first.boot is not None and first.boot == link.get("int", C.BOOT_ID)
    edits = []
    if live and not status.startswith(AS_LOADED):
        edits = yagslcfg.edits_for_gains(project, live)
        if known and first.clean:
            changed = {k for k, v in live.items() if k in first.swerve and not same(v, first.swerve[k])}
            # The same map, from the gains as they were: what comes out the same wasn't changed.
            was = {(f, tuple(p)): v for f, p, v in yagslcfg.edits_for_gains(project, {**live, **{k: first.swerve[k] for k in changed}})}
            edits = [(f, p, v) for f, p, v in edits if (f, tuple(p)) not in was or not same(was[(f, tuple(p))], v)]
    swerve = {(f, tuple(p)) for f, p, _v in edits}
    if known and first.coded and first.mech:
        for k, v in mechanism_gains(link).items():
            if k in first.mech and not same(v, first.mech[k]):
                name, _, gain = k.rpartition("/")
                edits.append(("slothtune.json", ("systems", name, "gains", gain), float(f"{v:.6g}")))
    if not edits:
        return {"rows": [], "edits": []}
    put = _values({f[len("swerve/"):]: t for f, t in (last_put or {}).items() if f.startswith("swerve/")})
    rows, out = [], []
    for f, p, v in edits:
        # Alone, through the save's own path: it knows the file's units and names in each YAGSL year.
        for rel, (o, n) in project.preview([(f, p, v)]).items():
            old, new = _values({rel: o}), _values({rel: n})
            moved = [at for at in new if (at not in old or not same(old[at], new[at])) and not (at in put and same(put[at], new[at]))]
            if (f, tuple(p)) in swerve and not (known and first.clean):
                # A default no file sets, or a filter the file leaves at 0 for the controller's own: no telling
                # whether it was changed.
                moved = [at for at in moved if at in old and not (at[1][0] == "driveVelocityFilter" and not old[at])]
            if moved:
                rows += [{"what": _name(*at), "robot": new[at], "file": old.get(at), "file_set": at in old} for at in moved]
                out.append({"file": f, "path": list(p), "value": v})
    return {"rows": rows, "edits": out}
