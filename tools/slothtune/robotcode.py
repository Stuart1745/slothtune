"""Decision 312: the robot code that is on the robot, pulled onto this laptop.

A deploy puts two things on a roboRIO (GradleRIO's FRCJavaArtifact and its FileTreeArtifact): the
robot program's jar, named in ``/home/lvuser/robotCommand``, and ``src/main/deploy`` copied to
``/home/lvuser/deploy``. On a 2027 SystemCore (decision 550) the program is one jar among its libraries',
listed in ``/home/systemcore/robotCommand.args`` (robotcontroller.py). No source - except that WPILib's 2026 template, which the team's robots use,
packs ``src/``, ``vendordeps/`` and ``build.gradle`` into the jar's ``backup/`` folder. Our copies of
the team's robots (Peashooter, Black team) add the rest a build needs (``settings.gradle``, the
Gradle wrapper, the shared Sloth Tune library in ``../common``) and ``backup/slothtune-source.json``:
git's commit, branch and folder for what was built, and how many files had changes not committed.

So a pull gives, from any robot, its jar and deploy files; from one whose jar carries ``backup/``, the
project itself. Often the same code is already in a git checkout on this laptop:
:func:`compare` ranks the laptop's robot projects by how well they match what the robot runs (the
same commit, the same source files, the same deploy files), so the person can open that one
instead; :func:`make_project` writes the pulled source out as a project of its own.
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import time
import zipfile

from . import robotcontroller as CT

ARGS = "robotCommand.args"
INFO = "slothtune-source.json"
# The deploy folder is settings and paths, rarely more than a few MB: a cap against a stray video.
MAX_FILES = 3000
MAX_BYTES = 300 * 1024 * 1024
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _read_text(sftp, path):
    try:
        with sftp.open(path, "r") as fh:
            return fh.read().decode("utf-8", "replace")
    except (OSError, IOError):
        return None


def jar_name(robot_command):
    """The jar ``robotCommand`` runs (``... -jar "/home/lvuser/Peashooter.jar" ...``), or None."""
    # Quoted, the name can have a space in it ("Black team.jar"): until decision 545 that one wasn't found.
    m = re.search(r'-jar\s+(?:"([^"]+\.jar)"|([^"\s]+\.jar))', robot_command or "")
    return (m.group(1) or m.group(2)) if m else None


def _walk(sftp, top):
    """``[(remote path, relative path, size, mtime)]`` under ``top`` (files only)."""
    out, todo = [], [(top, "")]
    while todo and len(out) < MAX_FILES:
        d, rel = todo.pop()
        try:
            entries = sftp.listdir_attr(d)
        except (OSError, IOError):
            continue
        for e in entries:
            full, r = f"{d}/{e.filename}", posixpath.join(rel, e.filename) if rel else e.filename
            if stat.S_ISDIR(e.st_mode or 0):
                todo.append((full, r))
            else:
                out.append((full, r, int(e.st_size or 0), int(e.st_mtime or 0)))
    return out


def _newest(sftp, paths):
    """The one written last: a deploy sends the program again each time, and a library only when it changed."""
    def when(p):
        try:
            return int(sftp.stat(p).st_mtime or 0)
        except (OSError, IOError):
            return -1
    return max(paths, key=when) if paths else None


def pull(host, dest, opener=None, progress=None, now=None, c=None):
    """Copies the robot's jar and deploy folder to ``dest`` (replacing an earlier pull there), and
    unpacks the jar's ``backup/`` source when it has one. ``progress(what, done, total)`` is told as
    it goes. ``c``: the controller to expect (robotcontroller.py); the robot's sign-in says which it is.
    Returns :func:`summary` of what came."""
    part = dest.rstrip("\\/") + ".part"
    shutil.rmtree(part, ignore_errors=True)
    os.makedirs(os.path.join(part, "deploy"))
    c = c or CT.ROBORIO
    if opener:
        ssh, sftp = opener(host)
    else:
        ssh, sftp, c = CT.connect(host, c)
    args = None
    try:
        cmd = _read_text(sftp, c.home + "/robotCommand")
        if c is CT.SYSTEMCORE:
            args = _read_text(sftp, f"{c.home}/{ARGS}")
            jar = _newest(sftp, CT.own_jar(args))
        else:
            jar = jar_name(cmd)
            if not jar:
                jars = [e.filename for e in sftp.listdir_attr(c.jars) if e.filename.lower().endswith(".jar")]
                jar = f"{c.jars}/{jars[0]}" if jars else None
        files = _walk(sftp, c.deploy)
        total = sum(f[2] for f in files)
        if total > MAX_BYTES:
            raise ValueError(f"The robot's deploy folder holds {total / 1e6:.0f} MB: too much to copy here.")
        jar_mtime = None
        if jar:
            try:
                a = sftp.stat(jar)
                jar_mtime = int(a.st_mtime or 0)
                sftp.get(jar, os.path.join(part, "robot.jar"),
                         callback=lambda d, t: progress and progress(posixpath.basename(jar), d, t))
            except (OSError, IOError):
                jar = None
        for i, (remote, rel, size, mtime) in enumerate(files):
            local = os.path.join(part, "deploy", *rel.split("/"))
            os.makedirs(os.path.dirname(local), exist_ok=True)
            sftp.get(remote, local)
            os.utime(local, (mtime, mtime))
            if progress:
                progress("deploy files", i + 1, len(files))
    finally:
        try:
            sftp.close()
        finally:
            ssh.close()
    if args is not None:
        with open(os.path.join(part, ARGS), "w", encoding="utf-8", newline="") as fh:
            fh.write(args)
    source = unpack(os.path.join(part, "robot.jar"), os.path.join(part, "source")) if jar else None
    meta = {"host": host, "controller": c.word, "pulled": int(now or time.time()), "robot_command": (cmd or "").strip()[:4000],
            "command_cut": len((cmd or "").strip()) > 4000,
            "jar": jar, "jar_mtime": jar_mtime, "deploy_files": len(files), "source": source}
    with open(os.path.join(part, "pulled.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(part, dest)
    return summary(dest)


def unpack(jar_path, dest):
    """The jar's ``backup/`` folder into ``dest``: ``{"files", "info"}`` (``info``: its
    slothtune-source.json, or None), or None for a jar with no source in it."""
    try:
        z = zipfile.ZipFile(jar_path)
    except (OSError, zipfile.BadZipFile):
        return None
    with z:
        names = [n for n in z.namelist() if n.startswith("backup/") and not n.endswith("/")]
        if not names:
            return None
        root = os.path.abspath(dest)
        for n in names:
            rel = n[len("backup/"):]
            out = os.path.abspath(os.path.join(root, *rel.split("/")))
            if not out.startswith(root + os.sep):
                continue   # a name climbing out of the folder: never written
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(n) as src, open(out, "wb") as fh:
                shutil.copyfileobj(src, fh)
        info = None
        if f"backup/{INFO}" in z.namelist():
            try:
                info = json.loads(z.read(f"backup/{INFO}").decode("utf-8"))
            except ValueError:
                info = None
    return {"files": len(names), "info": info}


def summary(dest):
    """What the last pull in ``dest`` holds, or None: its pulled.json, with the project name the
    jar's source says (its info's, else the jar's name)."""
    try:
        with open(os.path.join(dest, "pulled.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        return None
    info = (meta.get("source") or {}).get("info") or {}
    jar = meta.get("jar") or ""
    meta["name"] = info.get("project") or (posixpath.basename(jar)[:-4] if jar else None)
    meta["folder"] = dest
    meta["has_source"] = bool(meta.get("source")) and os.path.isfile(os.path.join(dest, "source", "build.gradle"))
    return meta


# ---------------------------------------------------------------------------- matching the laptop's code

def _hashes(top, skip=()):
    out = {}
    if not os.path.isdir(top):
        return out
    for d, dirs, files in os.walk(top):
        dirs[:] = [x for x in dirs if x not in skip and not x.startswith(".")]
        for f in files:
            p = os.path.join(d, f)
            try:
                with open(p, "rb") as fh:
                    # Line endings differ between a Windows checkout and a jar built elsewhere.
                    out[os.path.relpath(p, top).replace("\\", "/")] = hashlib.sha1(fh.read().replace(b"\r\n", b"\n")).hexdigest()
            except OSError:
                continue
    return out


_TOP_FILES = ("build.gradle", "settings.gradle")


def _code_hashes(top):
    """A project's code as a build sees it: ``src/``, ``vendordeps/``, build.gradle and settings.gradle."""
    out = {"src/" + k: v for k, v in _hashes(os.path.join(top, "src")).items()}
    out.update({"vendordeps/" + k: v for k, v in _hashes(os.path.join(top, "vendordeps")).items()})
    for f in _TOP_FILES:
        try:
            with open(os.path.join(top, f), "rb") as fh:
                out[f] = hashlib.sha1(fh.read().replace(b"\r\n", b"\n")).hexdigest()
        except OSError:
            pass
    return out


def _same(a, b):
    """``(same, differ, only_a, only_b)`` file counts between two hash maps."""
    common = a.keys() & b.keys()
    same = sum(1 for k in common if a[k] == b[k])
    return same, len(common) - same, len(a.keys() - b.keys()), len(b.keys() - a.keys())


def _git(path, *args):
    try:
        r = subprocess.run(["git", "-C", path, *args], capture_output=True, timeout=10, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else None


def git_state(path, commit=None):
    """The laptop checkout's side: ``{"head", "branch", "changed", "commit_known", "ahead", "behind"}``
    (ahead/behind: the checkout's commits the robot's lacks, and the reverse), or None for no git."""
    head = _git(path, "rev-parse", "HEAD")
    if not head:
        return None
    changed = _git(path, "status", "--porcelain", "--untracked-files=no", "--", ".")
    out = {"head": head, "branch": _git(path, "rev-parse", "--abbrev-ref", "HEAD"),
           "changed": len(changed.splitlines()) if changed else 0, "commit_known": None, "ahead": None, "behind": None}
    if commit and re.fullmatch(r"[0-9a-f]{7,40}", commit):
        out["commit_known"] = _git(path, "cat-file", "-e", commit + "^{commit}") is not None
        if out["commit_known"]:
            lr = _git(path, "rev-list", "--left-right", "--count", f"{commit}...HEAD")
            if lr and len(lr.split()) == 2:
                out["behind"], out["ahead"] = (int(x) for x in lr.split())
    return out


def _apart(ahead, behind):
    """How far a checkout's commit is from the robot's, in words."""
    c = lambda n: f"{n} commit{'' if n == 1 else 's'}"  # noqa: E731
    if ahead is None:
        return "Knows the robot's commit, on another line of work."
    if ahead and behind:
        return f"{c(ahead)} newer and {c(behind)} older than the robot's: another branch."
    if ahead:
        return f"{c(ahead)} newer than what the robot runs."
    return f"{c(behind)} behind what the robot runs."


def compare_one(pulled, project, robot_hashes=None, with_git=True):
    """How well one laptop project matches the pull: ``{"path", "name", "score", "verdict",
    "source": (same, differ, robot_only, laptop_only), "deploy": (...), "git": {...}}``.
    ``robot_hashes``: the pull's ``(source, deploy)`` hashes, worked out once for many projects."""
    dest = pulled["folder"]
    info = ((pulled.get("source") or {}).get("info")) or {}
    src_robot, dep_robot = robot_hashes or (_code_hashes(os.path.join(dest, "source")), _hashes(os.path.join(dest, "deploy")))
    src_here = _code_hashes(project["path"])
    # A jar from the team's template carries no settings.gradle: the laptop's isn't held against it.
    for f in _TOP_FILES:
        if f not in src_robot:
            src_here.pop(f, None)
    dep_here = _hashes(os.path.join(project["path"], "src", "main", "deploy"))
    src = _same(src_robot, src_here) if src_robot else None
    dep = _same(dep_robot, dep_here)
    g = git_state(project["path"], info.get("commit")) if with_git else None
    same_commit = bool(g and info.get("commit") and g["head"] == info["commit"])
    score = 0.0
    if src:
        score += 60 * src[0] / max(1, sum(src))
    score += 25 * dep[0] / max(1, dep[0] + dep[1] + dep[2])
    if same_commit:
        score += 15
    elif g and g.get("commit_known"):
        score += 8
    exact_src = bool(src) and src[1] == src[2] == src[3] == 0
    if same_commit and exact_src:
        verdict = "The same commit, and its files match what the robot runs."
    elif exact_src:
        verdict = "Its source files match what the robot runs" + (" (other commit)." if info.get("commit") else ".")
    elif same_commit:
        n = src[1] + src[2] + src[3] if src else None
        verdict = (f"The same commit, but {n} file{'' if n == 1 else 's'} differ{'s' if n == 1 else ''} (changes not committed)."
                   if n else "The same commit, but some files differ (changes not committed).")
    elif g and g.get("commit_known"):
        verdict = _apart(g.get("ahead"), g.get("behind"))
    elif src:
        verdict = f"{src[0]} of {src[0] + src[1] + src[2]} source files the same."
    else:
        verdict = f"{dep[0]} of {dep[0] + dep[1] + dep[2]} deploy files the same."
    return {"path": project["path"], "name": project.get("name") or os.path.basename(project["path"]),
            "yagsl": project.get("yagsl"), "team": project.get("team"), "score": round(score, 1), "verdict": verdict,
            "source": src, "deploy": dep, "git": g, "same_commit": same_commit, "exact": exact_src}


def compare(pulled, projects, limit=60, ask_git=8):
    """The laptop's robot projects, best match first (only ones that share something). Every one's
    files are compared; git (a tenth of a second a call on Windows) is asked only about the
    ``ask_git`` best of those, side by side, and they are ranked again with its answer."""
    from concurrent.futures import ThreadPoolExecutor

    dest = pulled["folder"]
    hashes = (_code_hashes(os.path.join(dest, "source")), _hashes(os.path.join(dest, "deploy")))
    first = [compare_one(pulled, p, hashes, with_git=False) for p in projects[:limit]]
    first.sort(key=lambda r: -r["score"])
    best = {r["path"] for r in first[:ask_git]}
    keep = [p for p in projects[:limit] if p["path"] in best]
    with ThreadPoolExecutor(max_workers=4) as pool:
        again = list(pool.map(lambda p: compare_one(pulled, p, hashes), keep))
    out = again + [r for r in first if r["path"] not in best]
    out = [r for r in out if r["score"] > 0]
    out.sort(key=lambda r: -r["score"])
    return out


def make_project(pulled, parent, wrapper_from=None, today=None):
    """Writes the pulled source out as a robot project: ``parent/<name> from the robot <date>/<name>``,
    with the shared library beside it in ``common/`` (as in our repo) when the jar carried it, and
    the Gradle wrapper from ``wrapper_from`` (one of our robots) when the jar didn't. Returns the
    project's folder. Never overwrites: a second one the same day is numbered."""
    if not pulled.get("has_source"):
        raise ValueError("The robot's jar carries no source: only its jar and deploy files came.")
    name = re.sub(r"[^A-Za-z0-9 _.-]+", "", pulled.get("name") or "Robot").strip() or "Robot"
    day = today or time.strftime("%Y-%m-%d")
    base = os.path.join(parent, f"{name} from the robot {day}")
    top, n = base, 2
    while os.path.exists(top):
        top, n = f"{base} ({n})", n + 1
    src = os.path.join(pulled["folder"], "source")
    proj = os.path.join(top, name)
    shutil.copytree(src, proj, ignore=shutil.ignore_patterns("common"))
    if os.path.isdir(os.path.join(src, "common")):
        shutil.copytree(os.path.join(src, "common"), os.path.join(top, "common"))
    if wrapper_from and not os.path.isfile(os.path.join(proj, "gradlew")):
        for f in ("gradlew", "gradlew.bat"):
            if os.path.isfile(os.path.join(wrapper_from, f)):
                shutil.copy2(os.path.join(wrapper_from, f), os.path.join(proj, f))
        if os.path.isdir(os.path.join(wrapper_from, "gradle")) and not os.path.isdir(os.path.join(proj, "gradle")):
            shutil.copytree(os.path.join(wrapper_from, "gradle"), os.path.join(proj, "gradle"))
    # The robot's own deploy folder, for files the jar's copy of src/main/deploy lacks.
    dep = os.path.join(pulled["folder"], "deploy")
    for d, _, files in os.walk(dep):
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), dep)
            out = os.path.join(proj, "src", "main", "deploy", rel)
            if not os.path.exists(out):
                os.makedirs(os.path.dirname(out), exist_ok=True)
                shutil.copy2(os.path.join(d, f), out)
    info = ((pulled.get("source") or {}).get("info")) or {}
    with open(os.path.join(top, "FROM THE ROBOT.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"Pulled from the robot at {pulled.get('host')} on {day} by Sloth Tune.\n"
                 + (f"Built from commit {info['commit']} ({info.get('branch')}), folder {info.get('folder') or '/'}"
                    + (f", with {info['changed']} files changed and not committed" if info.get("changed") else "") + ".\n"
                    if info.get("commit") else "The jar did not say which commit it was built from.\n"))
    return proj
