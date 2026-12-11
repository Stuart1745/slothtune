"""Progress, kept for each robot: the ONE record of what is done (decision 146).

Each robot code project (Black team, Peashooter) has its own record:

* ``steps``: the newest verdict for each of the session's steps (session.STEPS), whoever set it:
  a ``session check`` or ``session mark`` on the command line, the Day page, a Guide mark or a real
  run. Day, the Guide, the tools' rails and the command line all read it through
  ``step_states``, so a step done in one place is done in all of them, with one name and one count;
* what a person marked done in the Guide and the tools: the hand check, the offsets, the
  measurements, the commit (the Guide's own keys, kept in step with ``steps``);
* the newest real run of each Guide test with its score, recorded the moment the run is saved,
  so a step stays done however many runs come after it.

Files from before ``steps`` still read: a step with no entry takes its state from the Guide's marks
and runs, and a session record's checks and marks are copied in when it is read (``absorb``), so no
pass recorded anywhere is lost.

Only runs on the real robot count. The simulator's sensors are perfect and the practice pod is a
model, so neither may tick a step that is about the robot, and a run stopped part-way has no
score to count. A session in the simulator keeps its verdicts in its own file only.
"""

from __future__ import annotations

import json
import threading
import time
import os

from . import runs

PATH = os.path.join(runs.DATA, "guide_progress.json")

# Where each Guide test can count. A steering run on blocks and one on the floor are different
# steps; anything else (the simulator, an environment never set) is not a Guide result.
REAL_ENVS = ("BLOCKS", "FIELD")


# The GUI's threads write progress too: one read-change-write at a time, or one loses the other's.
# Reads take it as well: on Windows a file another thread has open can't be replaced.
_LOCK = threading.RLock()
# Another process (the command line, a virus scanner) may hold the file for a moment: wait this long.
BUSY_TRIES, BUSY_WAIT_S = 40, 0.025


def _busy(fn):
    """Runs fn, waiting out a file another process holds open for a moment (Windows' PermissionError)."""
    for i in range(BUSY_TRIES):
        try:
            return fn()
        except PermissionError:
            if i == BUSY_TRIES - 1:
                raise
            time.sleep(BUSY_WAIT_S)


def _open_read():
    with open(PATH, encoding="utf-8") as fh:
        return fh.read()


def _read():
    try:
        text = _busy(_open_read)
    except FileNotFoundError:
        return {}
    # Anything else (still held after the wait) is raised: an empty read here would be written back
    # and erase every robot's progress.
    try:
        d = json.loads(text)
    except ValueError:
        # Unreadable: keep it aside rather than let the next write erase every robot's progress.
        try:
            os.replace(PATH, PATH + time.strftime(".unreadable-%Y%m%d-%H%M%S"))
        except OSError:
            pass
        return {}
    return d if isinstance(d, dict) else {}


def _write(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    # A temp file of its own: two processes (the GUI and the command line) never share one.
    tmp = f"{PATH}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    try:
        _busy(lambda: os.replace(tmp, PATH))
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def load(robot):
    """One robot's progress: the marks a person set, plus ``runs`` keyed ``"<test>/<env>"``. The Guide's
    own marks (hand, offsets...) are brought in line with ``steps``, so a step checked on the
    command line or on Day reads as done in the Guide and the rails too."""
    if not robot:
        return {}
    with _LOCK:
        p = _read().get(robot) or {}
    p.setdefault("runs", {})
    _guide_marks_from_steps(p)
    return p


def update(robot, changes, clock=time.time):
    """Merges a person's marks into one robot's progress. Run results and step states are never set
    this way; a Guide mark that decides session steps (the hand check, the offsets...) sets them too."""
    if not robot:
        return {}
    with _LOCK:
        d = _read()
        p = d.setdefault(robot, {})
        for k, v in (changes or {}).items():
            if k in ("runs", "steps"):
                continue
            p[k] = v
            for sid in MARK_STEPS.get(k, ()):
                _put_step(p, sid, _mark_verdict(k, v), "guide", t=clock())
        _write(d)
    return load(robot)


def change(robot, fn):
    """Read, change and write one robot's progress under the lock: ``fn(progress)`` edits it."""
    if not robot:
        return {}
    with _LOCK:
        d = _read()
        fn(d.setdefault(robot, {}))
        _write(d)
    return load(robot)


def counts(doc):
    """Whether a saved run is a real-robot result the Guide may count, and under which key."""
    if doc.get("practice") or doc.get("outcome") != "DONE":
        return None
    env, test = doc.get("env"), doc.get("test")
    if doc.get("module") not in (None, "", "ALL"):
        # A run on one module (troubleshooting one corner) says nothing about the other three.
        return None
    if env not in REAL_ENVS or not test or test == "capture":
        # Captures are the Guide's own (health, hand check, offsets) and it records those itself.
        return None
    return f"{test}/{env}"


def record_run(robot, doc, report, file):
    """Keeps the newest real result of a Guide test for this robot."""
    key = counts(doc)
    if not robot or not key:
        return False
    rep = report or {}
    measured = rep.get("measured") or {}
    with _LOCK:
        d = _read()
        p = d.setdefault(robot, {})
        p.setdefault("runs", {})[key] = {
            "score": rep.get("score"), "file": file, "saved": doc.get("saved") or doc.get("started"),
            # Steering as good as its hardware allows is done; a straight line with no tape and no
            # AprilTags hasn't measured the one thing it is for.
            "limited": bool(rep.get("limited")),
            "needs_truth": doc.get("test") == "straight" and not (measured.get("tape_forward_m") or measured.get("vision_forward_m"))}
        if key in RUN_STEPS:
            _put_step(p, RUN_STEPS[key], run_verdict(key, p["runs"][key]), "run", note=rep.get("summary") or "")
        _write(d)
    return True


# ---------------------------------------------------------------------------- the session's steps

DONE = ("pass", "warn", "skip")  # session.DONE: passed, passed with a warning, or not needed
HAND = ("hand-wheels", "hand-steer", "hand-gyro")
# A Guide mark and the session steps it decides.
MARK_STEPS = {"health": ("health",), "hand": HAND, "offsets": ("offsets",), "directions": ("directions",),
              "sticks": ("sticks",)}
# A Guide test's newest real run and the session step it decides (the Guide's own pass rules).
RUN_STEPS = {"steer_step/BLOCKS": "steer-blocks", "steer_step/FIELD": "steer-floor", "slip/FIELD": "slip",
             "drive_ff/FIELD": "ff", "drive_step/FIELD": "drive", "spin/FIELD": "spin", "straight/FIELD": "straight",
             "heading/FIELD": "heading"}


def _mark_verdict(key, value):
    """A Guide mark as a session verdict: None when it says nothing (cleared, or never set)."""
    if key == "offsets":
        # Written but not yet checked straight: a person still has to look.
        return {"verified": "pass", "written": "person"}.get(value)
    return {"pass": "pass", "fail": "fail"}.get(value)


def run_verdict(key, r):
    """A Guide test's newest real run as a session verdict, by the Guide's own rule for that step."""
    r = r or {}
    score = r.get("score") or 0
    if key == "steer_step/BLOCKS":
        ok = score >= 80
    elif key == "steer_step/FIELD":
        ok = score >= 100 or bool(r.get("limited"))  # as good as the hardware allows is done
    elif key == "straight/FIELD" and r.get("needs_truth"):
        return "person"  # no tape and no AprilTags: a person has to measure it
    else:
        ok = score >= 100
    return "pass" if ok else "fail"


def _stamp_epoch(s):
    try:
        return time.mktime(time.strptime(str(s)[:15], "%Y%m%d-%H%M%S"))
    except (TypeError, ValueError, OverflowError):
        return 0.0


def _put_step(p, sid, verdict, by, note="", session=None, t=None):
    """One step's newest verdict. None is an undo: kept as an entry, so it outranks an older mark."""
    e = {"verdict": verdict or None, "t": time.time() if t is None else t, "by": by}
    if note:
        e["note"] = str(note)[:300]
    if session:
        e["session"] = session
    p.setdefault("steps", {})[sid] = e


def step_states(p):
    """Each session step's state for this robot: ``{step id: {"verdict", "t", "by", ...}}`` for the
    steps something says something about. The newest wins: an entry in ``steps`` (a session check
    or mark, Day, a Guide mark or a run, since decision 146), else what the Guide's marks and runs
    from before it say (time 0 for a mark, the run's own time for a run)."""
    p = p or {}
    out = {}
    for key, sids in MARK_STEPS.items():
        v = _mark_verdict(key, p.get(key))
        if v:
            for sid in sids:
                out[sid] = {"verdict": v, "t": 0.0, "by": "guide"}
    for key, sid in RUN_STEPS.items():
        r = (p.get("runs") or {}).get(key)
        if r:
            out[sid] = {"verdict": run_verdict(key, r), "t": _stamp_epoch(r.get("saved")), "by": "run"}
    for sid, e in (p.get("steps") or {}).items():
        if isinstance(e, dict) and (sid not in out or (e.get("t") or 0) >= out[sid]["t"]):
            out[sid] = dict(e)
    return {sid: e for sid, e in out.items() if e.get("verdict")}


def _guide_marks_from_steps(p):
    """Brings the Guide's marks in line with ``steps``: all of a mark's steps done is a pass, one
    failed is a fail, one undone or not done clears it. A mark no step entry speaks to stays."""
    have = p.get("steps") or {}
    if not have:
        return
    st = step_states(p)
    for key, sids in MARK_STEPS.items():
        if not any(sid in have for sid in sids):
            continue
        vs = [(st.get(sid) or {}).get("verdict") for sid in sids]
        if all(v in DONE for v in vs):
            p[key] = "verified" if key == "offsets" else "pass"
        elif any(v in ("fail", "error") for v in vs):
            if key != "offsets":
                p[key] = "fail"
        elif key == "offsets" and "person" in vs:
            p[key] = "written"
        else:
            p[key] = ""


def set_step(robot, sid, verdict, by, note="", session=None, clock=time.time):
    """Records a session step's verdict for a robot (None undoes it): a ``session check`` or
    ``mark``, or a mark on the Day page. The simulator's never come here (session.py, server.py)."""
    if not robot:
        return {}
    return change(robot, lambda p: _put_step(p, sid, verdict, by, note, session, clock()))


def absorb(robot, events, session=None):
    """Copies a session record's checks and marks into the robot's steps where they are newer: files
    from before decision 146 kept them in the session only. Writes only when something is new."""
    if not robot:
        return False
    evs = [e for e in events or () if e.get("kind") in ("check", "mark") and e.get("step") and e.get("verdict")]
    if not evs:
        return False
    with _LOCK:
        d = _read()
        p = d.setdefault(robot, {})
        new = False
        for e in evs:
            old = (p.get("steps") or {}).get(e["step"]) or {}
            if (e.get("t") or 0) > (old.get("t") or 0):
                _put_step(p, e["step"], e["verdict"], e["kind"], e.get("summary") or e.get("note") or "",
                          session, e.get("t"))
                new = True
        if new:
            _write(d)
    return new
