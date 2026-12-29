"""Decisions 542 and 544: this copy's settings against the team's own code, or what the robot runs.

Sloth Tune tunes the robot code it has open and saves the values in that copy. The team's matches are
played from the team's repository, and the next deploy from there puts the old values back with nobody
told. This reads another copy of the same robot on this laptop (a git checkout's branches, as last
fetched, or a plain folder), lists every setting that differs, and writes the ones a person picks as a
patch for the team to look at and apply.

The other way round (decision 544), the ticked values are taken into this copy, from the team's code or from
the deploy files last pulled off the robot (robotcode.py): what the robot runs may have been tuned since.

It only reads the other side: nothing is fetched, checked out, committed or written in the other copy. It doesn't say
which side is right, because it can't know: the team may have measured something since.
Only settings files (deploy/swerve and PathPlanner's settings) are compared, not Java.
"""

from __future__ import annotations

import difflib
import io
import json
import os
import re
import subprocess
import tarfile
import time

from . import yagslcfg

DEPLOY = "src/main/deploy"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_BRANCHES = 12
SAME = 1e-9
PULLED = "pulled"       # a source's ``ref`` for the deploy files last pulled off the robot
FILES_NOW = ""          # a source's ``ref`` for a folder that isn't in git

POD = {"frontleft": "Front left", "frontright": "Front right", "backleft": "Back left", "backright": "Back right"}
LOOP = {"angle": "Steering", "drive": "Drive", "heading": "Heading"}
GAIN = {"p": "kP", "i": "kI", "d": "kD", "f": "feedforward (f)", "iz": "I zone"}
MODULE = {"absoluteEncoderOffset": "encoder zero (deg)", "absoluteEncoderInverted": "encoder inverted", "inverted/drive": "drive motor inverted",
          "inverted/angle": "steering motor inverted", "drive/type": "drive motor", "angle/type": "steering motor", "encoder/type": "encoder",
          "drive/id": "drive CAN ID", "angle/id": "steering CAN ID", "encoder/id": "encoder ID", "location/front": "distance forward (in)",
          "location/left": "distance left (in)"}
PHYS = {"conversionFactors/drive/gearRatio": "Drive gear ratio", "conversionFactors/drive/diameter": "Wheel diameter (in)",
        "conversionFactors/angle/gearRatio": "Steering gear ratio", "currentLimit/drive": "Drive current limit (A)",
        "currentLimit/angle": "Steering current limit (A)", "rampRate/drive": "Drive ramp (s)", "rampRate/angle": "Steering ramp (s)",
        "optimalVoltage": "Voltage compensation (V)", "wheelGripCoefficientOfFriction": "Wheel grip"}


def _git(path, *args):
    try:
        r = subprocess.run(["git", "-C", path, *args], capture_output=True, timeout=15, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _line(path, *args):
    out = _git(path, *args)
    return None if out is None else out.decode("utf-8", "replace").strip()


def repo_of(path):
    """``(the repository's own folder, this folder inside it, which repository)``, or None outside git. Every
    worktree of one repository has the same last part."""
    top, inside, common = (_line(path, "rev-parse", a) for a in ("--show-toplevel", "--show-prefix", "--git-common-dir"))
    if not top or inside is None or not common:
        return None
    if not os.path.isabs(common):
        common = os.path.join(path, common)
    return top, inside.strip("/"), os.path.realpath(common)


def branches(path):
    """The other copy's branches that have this robot, newest first: ``[{"ref", "name", "commit", "when",
    "subject"}]``. A branch both here and on the server is listed once, as the server's (last fetched)."""
    repo = repo_of(path)
    if repo is None:
        return []
    top, inside, _ = repo
    out = _line(top, "for-each-ref", "--sort=-committerdate", "--format=%(refname)%09%(objectname:short)%09%(committerdate:unix)%09%(subject)",
                "refs/remotes", "refs/heads")
    rows, seen = [], set()
    lines = [x.split("\t", 3) for x in (out or "").splitlines() if x.count("\t") >= 3]
    lines.sort(key=lambda x: (-int(x[2] or 0), x[0].startswith("refs/heads/")))
    for ref, commit, when, subject in lines:
        name = re.sub(r"^refs/(heads|remotes/[^/]+)/", "", ref)
        if name == "HEAD" or name in seen:
            continue
        if _git(top, "cat-file", "-e", f"{ref}:{(inside + '/' if inside else '')}{DEPLOY}/swerve") is None:
            continue
        seen.add(name)
        rows.append({"ref": ref, "name": name, "commit": commit, "when": int(when), "subject": subject[:80]})
        if len(rows) >= MAX_BRANCHES:
            break
    return rows


def fetched(path):
    """When this checkout last asked its server for news (unix time), or None: its branches are as old as that."""
    repo = repo_of(path)
    try:
        return int(os.path.getmtime(os.path.join(repo[2], "FETCH_HEAD"))) if repo else None
    except OSError:
        return None


def copies(name, mine, found):
    """The other copies of robot ``name`` on this laptop, from ``found`` (robotfind's list): not the one open
    (``mine``), not another worktree of its repository, and one per repository. Newest first."""
    own = repo_of(mine)
    skip, out = {own[2]} if own else set(), []
    here = os.path.normcase(os.path.abspath(mine))
    for f in found:
        if not f.get("yagsl") or f["name"].lower() != name.lower() or os.path.normcase(os.path.abspath(f["path"])) == here:
            continue
        repo = repo_of(f["path"])
        if repo:
            if repo[2] in skip:
                continue
            skip.add(repo[2])
            # Of several worktrees, the repository's own folder: the one a person knows it by.
            main = os.path.join(os.path.dirname(repo[2]), *repo[1].split("/"))
            if os.path.isdir(main):
                f = dict(f, path=os.path.realpath(main))
        b = branches(f["path"]) if repo else [{"ref": FILES_NOW, "name": "the folder's files now", "commit": "", "when": None, "subject": ""}]
        if b:
            out.append({"path": f["path"], "git": bool(repo), "branches": b, "fetched": fetched(f["path"]) if repo else None})
    return sorted(out, key=lambda c: -(c["branches"][0]["when"] or 0))


def _wanted(rel):
    return rel.endswith(".json") and (rel.startswith("swerve/") or rel == "pathplanner/settings.json")


def texts(path, ref=FILES_NOW):
    """``{file under deploy: its text}`` of the settings files in a folder, or in a branch of its repository."""
    if ref in (FILES_NOW, PULLED):
        out, top = {}, os.path.join(path, "deploy") if ref == PULLED else os.path.join(path, *DEPLOY.split("/"))
        for d, _, names in os.walk(top):
            for n in names:
                rel = os.path.relpath(os.path.join(d, n), top).replace("\\", "/")
                if _wanted(rel):
                    with open(os.path.join(d, n), encoding="utf-8", newline="") as fh:
                        out[rel] = fh.read()
        return out
    repo = repo_of(path)
    if repo is None or not ref.startswith("refs/"):
        raise ValueError("No such branch in that folder.")
    where = (repo[1] + "/" if repo[1] else "") + DEPLOY
    # core.autocrlf would hand the text over with this laptop's line endings; the patch needs the repository's.
    tar = _git(repo[0], "-c", "core.autocrlf=false", "archive", "--format=tar", ref, where)
    if tar is None:
        raise ValueError(f"Couldn't read {where} on that branch.")
    out = {}
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        for m in t.getmembers():
            rel = m.name[len(where) + 1:]
            if m.isfile() and _wanted(rel):
                out[rel] = t.extractfile(m).read().decode("utf-8")
    return out


IN_CODE = re.compile(r"new\s+(?:swervelib\.parser\.)?PIDFConfig\(\s*-?[\d.]")


def gains_in_java(path, ref=FILES_NOW):
    """Where the robot's Java gives a swerve pod its gains as numbers, ``["Drive.java:51"]``: those are set after
    YAGSL reads the settings files, so there the files' gains aren't what runs."""
    found = []
    if ref in (FILES_NOW, PULLED):
        for d, _, names in os.walk(os.path.join(path, *(["source"] if ref == PULLED else []), "src", "main", "java")):
            for n in sorted(names):
                if n.endswith(".java"):
                    with open(os.path.join(d, n), encoding="utf-8", errors="replace") as fh:
                        found += [(n, i, line) for i, line in enumerate(fh, 1)]
    else:
        repo = repo_of(path)
        out = _git(repo[0], "grep", "-n", "-I", "-e", "PIDFConfig(", ref, "--", (repo[1] + "/" if repo[1] else "") + "src/main/java") if repo else None
        for x in (out or b"").decode("utf-8", "replace").splitlines():
            m = re.match(r".*?:(.*?\.java):(\d+):(.*)$", x)
            if m:
                found.append((m.group(1).rsplit("/", 1)[-1], int(m.group(2)), m.group(3)))
    return [f"{n}:{i}" for n, i, line in found if IN_CODE.search(line.split("//")[0])]


def _leaves(node, path=()):
    if isinstance(node, dict) and node:
        for k, v in node.items():
            yield from _leaves(v, path + (k,))
    elif isinstance(node, list) and node:
        for i, v in enumerate(node):
            yield from _leaves(v, path + (i,))
    else:
        yield path, node


def _same(a, b):
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    if num(a) and num(b):
        return abs(a - b) <= SAME * max(1.0, abs(a), abs(b))
    return a == b and type(a) is type(b)


def label(rel, path):
    """``(group, what it is)`` in a person's words, else the file's own key."""
    key, name = "/".join(str(p) for p in path), os.path.basename(rel)[:-5]
    if name in ("pidfproperties", "controllerproperties") and path and path[0] in LOOP and len(path) == 2:
        return "Gains", f"{LOOP[path[0]]} {GAIN.get(path[1], path[1])}"
    if rel.startswith("swerve/modules/") and name.lower() in POD:
        return "Swerve pods", f"{POD[name.lower()]}: {MODULE.get(key, key)}"
    if name == "physicalproperties":
        return "Drive base", PHYS.get(key, key)
    if name == "swervedrive":
        return "Drive base", {"imu/type": "Gyro", "imu/id": "Gyro CAN ID"}.get(key, key)
    if rel == "pathplanner/settings.json":
        return "PathPlanner", key
    return os.path.basename(rel), key


def year(files):
    """The YAGSL year a side's files are written for, 2026 or 2027, or None: the same key can be in another unit."""
    try:
        d = json.loads(files.get("swerve/modules/physicalproperties.json", "{}"))
    except ValueError:
        return None
    return 2027 if "gearing" in d or "statorCurrentLimit" in d else 2026 if "conversionFactors" in d or "currentLimit" in d else None


GROUPS = ["Gains", "Swerve pods", "Drive base", "PathPlanner"]


def compare(mine, theirs):
    """``{"rows", "only_mine", "only_theirs", "bad", "both"}`` from two :func:`texts` (``both``: how many files
    both have and could be read): a row for each setting that
    differs (``mine``/``theirs`` None where a side doesn't set it; ``pick`` where a patch can carry it), and
    whole files only one side has."""
    rows, bad = [], []
    years = (year(mine), year(theirs))
    apart = None not in years and years[0] != years[1]
    for rel in sorted(mine.keys() & theirs.keys()):
        try:
            a, b = (dict(_leaves(json.loads(t[rel]))) for t in (mine, theirs))
        except ValueError:
            bad.append(rel)
            continue
        for path in dict.fromkeys([*a, *b]):
            if path == ("$schema",) or (path in a and path in b and _same(a[path], b[path])):
                continue
            group, what = label(rel, path)
            rows.append({"id": rel + "#" + json.dumps(list(path)), "file": rel, "path": list(path), "group": group, "what": what,
                         "mine": a.get(path), "theirs": b.get(path), "mine_set": path in a, "theirs_set": path in b,
                         # One loop's gains were tuned together: half of a set is worse than either whole one.
                         "set": f"{rel}#{path[0]}" if group == "Gains" else None,
                         "pick": not apart and path in a and not isinstance(a[path], (dict, list)),
                         "take": not apart and path in a and path in b and not isinstance(b[path], (dict, list))})
    order = lambda r: (GROUPS.index(r["group"]) if r["group"] in GROUPS else len(GROUPS))  # noqa: E731
    return {"rows": sorted(rows, key=order), "only_mine": sorted(mine.keys() - theirs.keys()),
            "only_theirs": sorted(theirs.keys() - mine.keys()), "bad": bad, "years": list(years) if apart else None,
            "both": len(mine.keys() & theirs.keys()) - len(bad)}


def _udiff(old, new, name):
    """A unified diff git can apply: a last line with no line ending says so."""
    out = []
    for line in difflib.unified_diff(old.splitlines(True), new.splitlines(True), fromfile="a/" + name, tofile="b/" + name):
        out.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return "".join(out)


def patch(mine, theirs, ids, inside=""):
    """The picked rows' values put into the other copy's files, as one patch: only those values change there.
    ``inside``: the robot's folder in that repository."""
    picked = {r["id"]: r for r in compare(mine, theirs)["rows"] if r["pick"]}
    unknown = [i for i in ids if i not in picked]
    if unknown:
        raise ValueError("The files changed since they were compared: compare them again.")
    out = []
    for rel in sorted({picked[i]["file"] for i in ids}):
        text = theirs[rel]
        for i in ids:
            if picked[i]["file"] == rel:
                text = yagslcfg.json_set(text, picked[i]["path"], picked[i]["mine"])
        out.append(_udiff(theirs[rel], text, "/".join(x for x in (inside, DEPLOY, rel) if x)))
    return "".join(out)


def take(mine, theirs, ids):
    """Decision 544: the picked rows' values from the other side put into this copy's files: ``({file: its new
    text}, the change as a diff)``. Only those values change."""
    picked = {r["id"]: r for r in compare(mine, theirs)["rows"] if r["take"]}
    if any(i not in picked for i in ids):
        raise ValueError("The files changed since they were compared, or this copy has no such setting: compare them again.")
    new = {}
    for i in ids:
        r = picked[i]
        new[r["file"]] = yagslcfg.json_set(new.get(r["file"], mine[r["file"]]), r["path"], r["theirs"])
    return new, "".join(_udiff(mine[f], t, f) for f, t in sorted(new.items()))


def save(text, robot, folder, now=None):
    os.makedirs(folder, exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9]+", "-", str(robot or "robot")).strip("-").lower() or "robot"
    path = os.path.join(folder, f"for-the-team-{slug}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}.patch")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return path
