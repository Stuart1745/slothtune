"""Saved test runs: one JSON file per run, so any result can be re-analyzed or compared later.

Runs live in ``tools/slothtune/runs/`` (git-ignored: they are data, not code). A run file holds
the raw channels, the gains in effect when it ran, and the analysis report at the time - re-running
the analysis later with a newer advisor is always possible from the channels.
"""

from __future__ import annotations

import glob
import json
import os
import re
import time

from . import paths  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = paths.data("runs")   # beside the code from the repo; installed, the user's data folder (decision 263)
REPO = paths.TOOL_REPO
# Where the robot projects are: this repo, unless SLOTHTUNE_ROBOT_REPO says otherwise.
from .robotrepo import ROBOTS  # noqa: E402


# Ledgers that aren't runs live apart, so nothing reading runs/*.json mistakes one for a run.
DATA = os.path.join(RUNS, "data")


def _is_run(d):
    return isinstance(d, dict) and bool(d.get("test"))


def _slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(s)).strip("-").lower() or "x"


def save(result_json, report=None, gains=None, practice=False, codes=None):
    os.makedirs(RUNS, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    robot = (result_json.get("robot") or {}).get("name") or ("practice" if practice else "robot")
    name = f"{stamp}_{_slug(robot)}_{result_json.get('test')}_{_slug(result_json.get('module', 'all'))}.json"
    doc = dict(result_json)
    doc["gains"] = gains or doc.get("gains") or {}
    doc["report"] = report
    doc["practice"] = practice or doc.get("practice", False)
    doc["saved"] = stamp
    if codes is not None:
        doc["codes"] = codes   # decision 417: what it found by code and part (advisor.run_codes)
    path = os.path.join(RUNS, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    # Decision 230 (12-05: /api/battery took 2.2 s mid-session): a run is summarized as it is saved,
    # from the document in hand, so no list of runs ever reads a new run in full.
    try:
        st = os.stat(path)
        _SUMMARIES[path] = ((st.st_mtime_ns, st.st_size), _summarize(doc, path))
        _INDEX["dirty"] = True
    except OSError:
        pass
    return path


def load(path_or_name):
    path = path_or_name if os.path.exists(path_or_name) else os.path.join(RUNS, path_or_name)
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["_file"] = os.path.basename(path)
    return doc


# A run's summary, by file and its modification time: a run's file carries every sample, and the
# checklists and the Runs tab list hundreds of them on every request.
_SUMMARIES = {}
# Decision 212 (Stuart 12-04, A): the summaries are also kept in one small file beside the runs, so a
# fresh start reads it instead of every run in full (77 runs took 0.7 s, twice over with the battery
# history, on the first Get connected). A file whose time or size changed is read again. A dot file:
# runs/*.json never lists it. SUMMARY_V changes whenever a summary gains a field.
SUMMARY_V = 4
_INDEX = {"loaded_for": None, "dirty": False}
# What older runs were found to hold when they were judged again (decision 417), from an index of an
# earlier SUMMARY_V: it is in no run's file, so it is carried over (decision 475), or a new version of
# the tool judges every older run again, ten at each look.
_OLD_CODES = {}


def _index_path():
    return os.path.join(RUNS, ".summaries.json")


def _load_index():
    if _INDEX["loaded_for"] == RUNS:
        return
    _INDEX["loaded_for"] = RUNS
    try:
        with open(_index_path(), encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return
    if d.get("v") != SUMMARY_V:
        for name, row in (d.get("runs") or {}).items():
            try:
                mtime_ns, size, s = row
            except (TypeError, ValueError):
                continue
            if isinstance(s, dict) and isinstance(s.get("codes"), list):
                _OLD_CODES[os.path.join(RUNS, name)] = ((mtime_ns, size), s["codes"])
        return
    for name, (mtime_ns, size, s) in (d.get("runs") or {}).items():
        _SUMMARIES.setdefault(os.path.join(RUNS, name), ((mtime_ns, size), s))


def _save_index():
    if not _INDEX["dirty"]:
        return
    _INDEX["dirty"] = False
    keep = {os.path.basename(f): [k[0], k[1], s] for f, (k, s) in list(_SUMMARIES.items())
            if os.path.dirname(f) == RUNS and os.path.exists(f)}
    tmp = _index_path() + f".{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"v": SUMMARY_V, "runs": keep}, fh, separators=(",", ":"))
        os.replace(tmp, _index_path())
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _summary(f):
    try:
        st = os.stat(f)
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    hit = _SUMMARIES.get(f)
    if hit and tuple(hit[0]) == key:
        return hit[1]
    try:
        with open(f, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    s = _summarize(d, f)
    old = _OLD_CODES.pop(f, None)
    if s is not None and "codes" not in s and old and tuple(old[0]) == key:
        s["codes"] = _pod_codes(old[1], s)
    _SUMMARIES[f] = (key, s)
    _INDEX["dirty"] = True
    return s


def whole(module):
    """Whether a run's ``module`` means the whole robot: none given, or ALL in any case."""
    return module is None or str(module).strip().upper() in ("", "ALL")


def pod_code(name):
    """frontleft -> fl, back_right -> br: how the robot shortens a module's name
    (SlothTune.abbreviation; a test holds the two together)."""
    n = str(name).lower()
    fb = "f" if "front" in n else "b" if "back" in n or "rear" in n else ""
    lr = "l" if "left" in n else "r" if "right" in n else ""
    return fb + lr


def tested_pods(module, names):
    """Decision 475: which of a robot's pods (``names``, its module names) a run tested, by the rule the
    robot itself takes ``module`` by (SlothTune.parseModules): every pod for ALL or nothing; else each
    key of a comma list, a pod's name or its FL, FR, BL, BR, in any case. The page sends "FL" and the
    robot's files say "frontleft": a run saved with either is that pod's."""
    names = [str(n) for n in names or []]
    if whole(module):
        return names
    keys = {k.strip().lower() for k in str(module).split(",") if k.strip()}
    return [n for n in names if n.lower() in keys or (pod_code(n) and pod_code(n) in keys)]


def _pod_codes(codes, s):
    """A one-pod run's codes: what it found without naming a part is that pod's too (as
    advisor.run_codes gives a run judged today), so the pod's history has it."""
    mine = s.get("tested") or []
    if len(mine) != 1 or not isinstance(codes, list):
        return codes
    out = [list(c) for c in codes]
    for c in codes:
        if len(c) > 2 and not c[1] and not any(o[0] == c[0] and o[1] == mine[0] for o in out):
            out.append([c[0], mine[0], c[2], c[3] if len(c) > 3 else ""])
    return out[:CODES_MAX]


def _summarize(d, f):
    """A run document's summary (None for a file that isn't a run)."""
    s = None
    if _is_run(d):
        rep = d.get("report") or {}
        s = {"file": os.path.basename(f), "test": d.get("test"), "module": d.get("module"),
             "env": d.get("env"), "outcome": d.get("outcome"), "saved": d.get("saved"),
             "practice": d.get("practice", False), "score": rep.get("score"),
             "cost": rep.get("cost"), "summary": rep.get("summary"),
             "robot": (d.get("robot") or {}).get("name"), "gains": d.get("gains") or {},
             # The battery it ran on, and what its sag said (the battery history; decision 212), and
             # what stopped a run that stopped (the session watch).
             "battery": d.get("battery") or (rep.get("battery") or {}).get("id"),
             "battery_fit": (rep.get("battery") or {}).get("fit"),
             "message": (d.get("message") or "")[:300]}
        s["started"], s["length_s"] = _when(d)
        if whole(d.get("module")) and d.get("module") is not None:
            s["module"] = "ALL"     # "all" and "" are the whole robot too: every reader compares with ALL
        pods = (d.get("robot") or {}).get("modules")
        if pods and not whole(d.get("module")):
            s["pods"] = list(pods)   # not the whole robot: which names are pods, so its history skips the others
            mine = tested_pods(d.get("module"), pods)
            if len(mine) < len(pods):
                s["tested"] = mine  # decision 475: the pods it did test, by name
        codes = d["codes"] if isinstance(d.get("codes"), list) else finding_codes(rep)
        if codes is not None:
            s["codes"] = _pod_codes(codes, s)   # decision 417: what it found, by code, so a problem can be followed
        if d.get("test") == "drive_step" and ((d.get("meta") or {}).get("sag") == 1 or str((d.get("args") or {}).get("sag")) in ("1", "1.0")):
            s["sag"] = True   # decision 342: a full-acceleration sag test
        if str(d.get("test") or "").startswith("system_"):
            # Which mechanism, and how fast or how far it went: the Systems walkthrough reads these.
            m = next((re.match(r"system: (.+) \((\w*)", n) for n in d.get("notes") or [] if str(n).startswith("system: ")), None)
            meta = d.get("meta") or {}
            s.update(system=m.group(1) if m else None, message=d.get("message"),
                     vmax=meta.get("vmax"), min=meta.get("min"), max=meta.get("max"))
    return s


def _when(d):
    """Decision 474: when a run started (unix seconds) and how long it recorded (its last sample's time),
    None for either the file doesn't say."""
    started = d.get("started")
    t = d["channels"].get("t") if isinstance(d.get("channels"), dict) else None
    try:
        length = float(t[-1]) if t else None
    except (TypeError, ValueError):
        length = None
    return (float(started) if isinstance(started, (int, float)) and started > 0 else None), length


def test_windows():
    """Decision 474: when each saved test ran on a robot, ``[(start, end, test)]`` in unix seconds, oldest
    first: every run but the simulator's, from its summary (never its samples). A wheel test changes how
    fast the motor controllers report as it starts and puts that back as it ends, and the robot loop waits
    for each controller: about 70 ms each time on a real robot (the December 2026 sessions)."""
    out = []
    for s in list_runs(None):
        if s.get("env") == "SIM" or not s.get("started") or s.get("length_s") is None:
            continue
        out.append((s["started"], s["started"] + s["length_s"], s.get("test")))
    return sorted(out, key=lambda w: w[0])


# The levels a problem is followed at, and the most codes kept for one run.
CODE_LEVELS = ("error", "warn")
CODES_MAX = 60


def finding_codes(report):
    """Decision 417: what a run's report found, as ``[[code, part or None, level, title]]`` (a finding
    about several parts is one row for each), errors and warnings only. None when the report is from before
    findings carried codes: its run is judged again when its history is first asked for
    (runtrend.fill), never guessed from its words."""
    F = (report or {}).get("findings")
    if not isinstance(F, list):
        return None
    if F and not any(isinstance(f, dict) and f.get("code") for f in F):
        return None
    out = []
    for f in F:
        if not isinstance(f, dict) or f.get("level") not in CODE_LEVELS or not f.get("code"):
            continue
        part = f.get("part")
        for p in (part if isinstance(part, list) else [part]):
            if not any(o[0] == f["code"] and o[1] == p for o in out):
                out.append([f["code"], p, f["level"], str(f.get("title") or "")[:90]])
    return out[:CODES_MAX]


def summary_of(file):
    """One saved run's summary by its file name, or None."""
    _load_index()
    s = _summary(os.path.join(RUNS, os.path.basename(file)))
    return dict(s) if s else None


def set_codes(file, codes):
    """Keeps a run's codes in its summary, once an older run has been judged again."""
    path = os.path.join(RUNS, os.path.basename(file))
    hit = _SUMMARIES.get(path)
    if not hit or not isinstance(hit[1], dict):
        return False
    hit[1]["codes"] = _pod_codes(codes, hit[1])
    _INDEX["dirty"] = True
    return True


def flush():
    """Writes the summaries' file if anything in it changed."""
    _save_index()


def list_runs(limit=50, *, test=None, robot=None, real=False, env=None, where=None):
    """Saved runs' summaries, newest first: at most ``limit`` (None: every one).

    Decision 416: with ``test`` (a name or several), ``robot`` (any case), ``real`` (never a practice
    run or the simulator's), ``env`` (one or several) or ``where`` (a test of the summary), the limit
    counts the runs that MATCH. It used to count the newest files of any kind and filter afterwards,
    so a busy day of other tests (179 runs in one day, 12-05) pushed a robot's history out of every
    window without a word. Every file is looked at by its summary, never its samples."""
    _load_index()
    files = sorted(glob.glob(os.path.join(RUNS, "*.json")), reverse=True)
    if test is None and robot is None and not real and env is None and where is None:
        out = [dict(s) for s in map(_summary, files if limit is None else files[:limit]) if s]
        _save_index()
        return out
    tests = None if test is None else {test} if isinstance(test, str) else set(test)
    envs = None if env is None else {env} if isinstance(env, str) else set(env)
    who = str(robot).lower() if robot is not None else None
    out = []
    for f in files:
        if limit is not None and len(out) >= limit:
            break
        s = _summary(f)
        if (not s or (tests is not None and s.get("test") not in tests)
                or (envs is not None and s.get("env") not in envs)
                or (real and (s.get("practice") or s.get("env") == "SIM"))
                or (who is not None and str(s.get("robot") or "").lower() != who)
                or (where is not None and not where(s))):
            continue
        out.append(dict(s))
    _save_index()
    return out


def newest(test, robot=None, system=None, real=True, limit=1):
    """The newest runs of one test, newest first: their summaries, at most ``limit``. For one robot
    and one mechanism when given; with ``real``, never a practice run or the simulator's. Every saved
    run of that test is looked through (by its summary, not its samples), however many other runs
    have been saved since."""
    _load_index()
    out = []
    for f in sorted(glob.glob(os.path.join(RUNS, f"*_{test}_*.json")), reverse=True):
        s = _summary(f)
        if (not s or s.get("test") != test or (real and (s.get("practice") or s.get("env") == "SIM"))
                or (robot is not None and s.get("robot") != robot)
                or (system is not None and s.get("system") != system)):
            continue
        out.append(dict(s))
        if len(out) >= limit:
            break
    _save_index()
    return out


LEDGER = os.path.join(DATA, "batteries.json")


def battery_ledger():
    """Battery measurements from match logs: ``{key: {"when", "id", "fit", "source"}}``."""
    try:
        with open(LEDGER, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def battery_ledger_add(key, when, battery_id, fit, source):
    """Keeps one match log's battery measurement, once per log (``key`` names the log)."""
    if not battery_id or not fit:
        return False
    led = battery_ledger()
    led[key] = {"when": when, "id": battery_id, "fit": fit, "source": source}
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    tmp = LEDGER + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(led, fh, indent=1)
    os.replace(tmp, LEDGER)
    return True


CONTROLLER_LOG = os.path.join(DATA, "controllers.json")


def controller_log():
    """Every joystick check saved, oldest first."""
    try:
        with open(CONTROLLER_LOG, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return []


def controller_log_add(entry):
    log = controller_log()
    log.append(entry)
    os.makedirs(os.path.dirname(CONTROLLER_LOG), exist_ok=True)
    tmp = CONTROLLER_LOG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(log[-1000:], fh, indent=1)
    os.replace(tmp, CONTROLLER_LOG)


def ff_history(robot, blocks, before=None, exclude=None, limit=200, env=None):
    """Earlier drive_ff fits for one robot, oldest first: ``[{"saved", "modules"}]``.

    Only runs in the same place (blocks or floor: a free wheel's kV is not a loaded one's; and with
    ``env``, exactly that environment, so the simulator's runs never stand in for the robot's), not
    practice runs, and only those saved before ``before`` so re-analyzing an old run never compares
    it with its own future.
    """
    out = []
    # The newest `limit` matching runs, not the newest `limit` files of any kind: practice runs and
    # other tests used to push a robot's baseline out of the window.
    named = re.compile(r"^\d{8}-\d{6}_")  # how save() names a run: the test is in the name
    files = [f for f in sorted(glob.glob(os.path.join(RUNS, "*.json")))
             if "_drive_ff_" in os.path.basename(f) or not named.match(os.path.basename(f))]
    for f in reversed(files):
        if len(out) >= limit:
            break
        if exclude and os.path.basename(f) == exclude:
            continue
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if not _is_run(d):
            continue
        rep = d.get("report") or {}
        if (d.get("test") != "drive_ff" or d.get("practice") or not rep.get("modules")
                or (d.get("robot") or {}).get("name") != robot
                or (d.get("env") == "BLOCKS") != bool(blocks)
                or (env and d.get("env") != env)
                or (before and str(d.get("saved", "")) >= str(before))):
            continue
        out.append({"saved": d.get("saved"), "modules": rep["modules"]})
    return out[::-1]
