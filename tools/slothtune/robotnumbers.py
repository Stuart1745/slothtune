"""Decision 308: the robot's physical numbers, shared by every laptop through the robot itself.

The numbers are the ones about the robot rather than its code: its weight (and the three parts
it was weighed as), its turning inertia, and each mechanism's physics, CAD numbers, limits found by
hand, speed caps, units and measured model, plus each mechanism design's calculator link. Each laptop
keeps them where it always has, in its copy of the robot code's ``slothtune.json``, and the robot
keeps them too, in a file beside its program that a code deploy never touches
(``RobotNumbers.java``). The robot file is where laptops meet, with no internet: on connecting, and
after each save, :func:`sync` merges the two and writes each side what it lacks.

Every number carries where it came from and when, kept in ``slothtune.json``'s ``"numbersMeta"``
(``{"robotMassKg": {"source": "measured", "at": "2026-12-11T04:00:00Z", "fp": "..."}}``). Two
copies of one number are settled by:

1. the better source: measured on the robot, then CAD, then a calculator or a typed setting, then
   drafted from the code;
2. between equal sources, the newer;
3. still equal, this laptop's.

A number this laptop has that doesn't match its stamp (``fp``, a fingerprint of the value) was
changed here since the last sync - by a save, a hand edit or a git pull - and is stamped now. A
number that was never stamped takes ``slothtune.json``'s file time, so an old copy on a laptop
that has been away doesn't beat a fresh one only because it synced later. A number cleared here
(a design forgotten) is kept as a cleared stamp, so the robot's copy doesn't bring it back.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import threading

from . import contract as C

FORMAT = 1
FILE = "slothtune.json"
META = "numbersMeta"

# carpetCorrection (decision 311a): the odometry correction for the carpet the team last calibrated
# on; the robot's library reads it from this file and applies it while it is "on".
TOP = ("robotMassKg", "robotInspectionMassKg", "bumperMassKg", "batteryMassKg", "robotMoiKgM2", "carpetCorrection")
SYSTEM_KEYS = ("physics", "link", "cad", "unitsPerRadian", "min", "max", "maxVelocity", "maxAccel", "model")

# Better sources first. "setting" is a choice the team typed (a speed cap, a unit), not a measurement.
RANK = {"measured": 5, "cad": 4, "calculator": 3, "setting": 3, "code": 2, "assumed": 1}
SOURCE_WORDS = {"measured": "measured on the robot", "cad": "from CAD", "calculator": "from a calculator",
                "setting": "set by the team", "code": "drafted from the code", "assumed": "assumed"}

_LOCK = threading.Lock()


def now_iso(now=None):
    t = _dt.datetime.fromtimestamp(now, _dt.timezone.utc) if isinstance(now, (int, float)) else (
        now or _dt.datetime.now(_dt.timezone.utc))
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def fingerprint(value):
    """A short fingerprint of a value: the same for equal values however the file spells them."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def path_of(key):
    """``"systems/Shooter/min"`` -> ``("systems", "Shooter", "min")``; a mechanism's name may hold a slash."""
    if key.startswith("systems/"):
        name, k = key[len("systems/"):].rsplit("/", 1)
        return ("systems", name, k)
    if key.startswith("designs/"):
        return ("designs", key[len("designs/"):])
    return (key,)


def source_of(key, value):
    """Where a number came from, by what it is."""
    path = path_of(key)
    if path[0] in TOP or (path[0] == "systems" and path[2] in ("min", "max", "model")):
        return "measured"
    if path[0] == "designs" or (path[0] == "systems" and path[2] == "link"):
        return "calculator"
    if path[0] == "systems" and path[2] == "cad":
        return "cad"
    if path[0] == "systems" and path[2] == "physics":
        return "code" if isinstance(value, dict) and value.get("calculator") == "the robot code" else "calculator"
    return "setting"


def label(key):
    """The number in words, for the page: "the robot's weight", "Shooter's limits"."""
    path = path_of(key)
    words = {"robotMassKg": "the robot's weight", "robotInspectionMassKg": "its inspection weight",
             "bumperMassKg": "its bumpers' weight", "batteryMassKg": "its battery's weight",
             "robotMoiKgM2": "its turning inertia", "carpetCorrection": "the carpet correction"}
    if path[0] in words:
        return words[path[0]]
    if path[0] == "designs":
        return f"{path[1]}'s design link"
    k = {"physics": "physics", "link": "calculator link", "cad": "CAD numbers", "unitsPerRadian": "units",
         "min": "low limit", "max": "high limit", "maxVelocity": "speed cap", "maxAccel": "acceleration cap",
         "model": "measured model"}.get(path[2], path[2])
    return f"{path[1]}'s {k}"


def local_numbers(tune):
    """``{key: value}`` for each robot number this copy of slothtune.json holds (cleared ones as None)."""
    tune = tune or {}
    out = {k: tune.get(k) for k in TOP if k in tune}
    for name, entry in (tune.get("systems") or {}).items():
        for k in SYSTEM_KEYS:
            if isinstance(entry, dict) and k in entry:
                out[f"systems/{name}/{k}"] = entry[k]
    for name, v in (tune.get("designs") or {}).items():
        out[f"designs/{name}"] = v
    return out


def stamped(tune, file_time, now):
    """Each number with its source and time: ``({key: {"value", "source", "at"}}, {key: new meta})``.
    The second holds the stamps that must be written back (numbers changed or seen for the first time)."""
    meta = dict((tune or {}).get(META) or {})
    nums = local_numbers(tune)
    out, fresh = {}, {}
    for key, value in nums.items():
        m = meta.get(key) or {}
        fp = fingerprint(value)
        if m.get("fp") == fp and m.get("at"):
            out[key] = {"value": value, "source": m.get("source") or source_of(key, value), "at": m["at"]}
            continue
        if value is None and not m:
            continue   # a null nobody stamped: nothing to share
        src = m.get("source") if value is None and m.get("source") else source_of(key, value)
        at = now if m else file_time   # changed here since its stamp, or never stamped: the file's time
        out[key] = {"value": value, "source": src, "at": at}
        fresh[key] = {"source": src, "at": at, "fp": fp}
    # A number stamped but gone from the file was cleared by hand: kept as cleared.
    for key, m in meta.items():
        if key not in nums and m.get("fp") != fingerprint(None):
            out[key] = {"value": None, "source": m.get("source") or "setting", "at": now}
            fresh[key] = {"source": out[key]["source"], "at": now, "fp": fingerprint(None)}
        elif key not in nums:
            out[key] = {"value": None, "source": m.get("source") or "setting", "at": m.get("at") or now}
    return out, fresh


def better(a, b):
    """True when number ``a`` beats ``b``: the better source, then the newer; a tie keeps ``b``."""
    ra, rb = RANK.get(a.get("source"), 0), RANK.get(b.get("source"), 0)
    if ra != rb:
        return ra > rb
    return str(a.get("at") or "") > str(b.get("at") or "")


def merge(mine, robot):
    """``(merged, take, give)``: every number from both, the keys this laptop takes from the robot,
    and the keys the robot takes from this laptop."""
    merged, take, give = {}, [], []
    for key in sorted(set(mine) | set(robot)):
        a, b = mine.get(key), robot.get(key)
        if a is None:
            merged[key] = b
            take.append(key)
        elif b is None:
            merged[key] = a
            give.append(key)
        elif fingerprint(a.get("value")) == fingerprint(b.get("value")):
            merged[key] = a if not better(b, a) else b
        elif better(b, a):
            merged[key] = b
            take.append(key)
        else:
            merged[key] = a
            give.append(key)
    return merged, take, give


def document(numbers, robot_name="", now=None):
    """The file the robot keeps."""
    return {"format": FORMAT, "robot": robot_name, "savedAt": now or now_iso(), "numbers": numbers}


def parse(text):
    """The robot's numbers from its file's text; {} for none, a damaged file, or a newer format."""
    try:
        d = json.loads(text) if text else {}
    except ValueError:
        return {}
    if not isinstance(d, dict) or d.get("format") != FORMAT or not isinstance(d.get("numbers"), dict):
        return {}
    return {k: v for k, v in d["numbers"].items() if isinstance(v, dict) and "value" in v}


def _file_time(project):
    try:
        return now_iso(os.path.getmtime(os.path.join(project.swerve, FILE)))
    except (OSError, AttributeError):
        return now_iso()


def edits_to_take(keys, merged):
    """The edits that bring the robot's numbers into slothtune.json, with their stamps."""
    e = []
    for key in keys:
        n = merged[key]
        e.append((FILE, path_of(key), n.get("value")))
        e.append((FILE, (META, key), {"source": n.get("source"), "at": n.get("at"),
                                      "fp": fingerprint(n.get("value"))}))
    return e


def status(project, link):
    """What the robot keeps, without changing anything: ``{"keeps", "where", "count", "differ"}``."""
    where, text = robot_side(link)
    if not where:
        return {"keeps": False, "where": "", "count": 0, "differ": []}
    tune = (project.data.get(FILE) or {}) if project else {}
    mine, _ = stamped(tune, _file_time(project), now_iso())
    _, take, give = merge(mine, parse(text))
    return {"keeps": True, "where": where, "count": len(parse(text)), "differ": sorted(set(take) | set(give))}


def robot_side(link):
    """``(where, text)``: where the robot keeps its numbers ("" when its code keeps none), and the file."""
    if link is None or getattr(link, "readonly", False):
        return "", ""
    try:
        return link.robot_numbers()
    except Exception:  # noqa: BLE001 - a robot without the library, or gone: it keeps none
        return "", ""


SAVING = threading.local()


def saving():
    """True while :func:`sync` itself is writing slothtune.json (its own save starts no sync)."""
    return bool(getattr(SAVING, "on", False))


def sync(project, link, now=None, robot_name=""):
    """Merges this laptop's robot numbers with the robot's and writes each side what it lacks.

    Returns ``{"ok", "keeps", "took", "sent", "message"}``: ``took`` and ``sent`` are the numbers in
    words. ``keeps`` is False for robot code without the library's RobotNumbers (deploy it)."""
    with _LOCK:
        where, text = robot_side(link)
        if not where:
            return {"ok": False, "keeps": False, "took": [], "sent": [],
                    "message": "This robot's code keeps no robot numbers yet: deploy it with Sloth Tune's library."}
        now = now or now_iso()
        tune = project.data.get(FILE) or {}
        mine, fresh = stamped(tune, _file_time(project), now)
        robot = parse(text)
        merged, take, give = merge(mine, robot)
        edits = [(FILE, (META, k), v) for k, v in fresh.items()] + edits_to_take(take, merged)
        if edits:
            SAVING.on = True
            try:
                project.apply(edits)
            finally:
                SAVING.on = False
        sent_ok, msg = True, ""
        doc_numbers = {k: v for k, v in merged.items() if v is not None}
        if give or (robot != doc_numbers):
            body = json.dumps(document(doc_numbers, robot_name or getattr(project, "name", ""), now),
                              indent=1, sort_keys=True)
            sent_ok, msg = link.save_robot_numbers(body)
        took = [label(k) for k in take]
        sent = [label(k) for k in give] if sent_ok else []
        if not sent_ok:
            message = f"The robot didn't keep this laptop's numbers: {msg}"
        elif took or sent:
            message = "; ".join(filter(None, [f"took {', '.join(took)} from the robot" if took else "",
                                              f"gave the robot {', '.join(sent)}" if sent else ""])) + "."
            message = message[0].upper() + message[1:]
        else:
            message = "This laptop and the robot have the same robot numbers."
        return {"ok": sent_ok, "keeps": True, "took": took, "sent": sent, "message": message,
                "where": where}
