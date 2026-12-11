"""Finding robots: robot code on this laptop, and robots it can see on the network.

Stuart 12-10: "I would like it to auto detect the ipaddress of the robot using the team number", "the
ability to type in a team number at the top to select more than just the pea shooter and black team
robots", and "auto discover robot code and names local to the computer so it gives you the option of
connecting to robots the laptop its on knows about or can see".

* Robot code: any WPILib project (a folder with ``.wpilib/wpilib_preferences.json``) in the places
  people keep code: Documents, Desktop, the user's folder's FRC, git, GitHub and source folders, a few
  folders deep. A YAGSL swerve project (``src/main/deploy/swerve``) can be picked as the robot code;
  any other only gives its team number, to connect to.
* Robots seen: each team this laptop knows of (its robot code, its Driver Station, the robot network
  it is on) is tried at 10.TE.AM.2 on NetworkTables' port 5810, with the USB address and SystemCore's
  name, all at once with a short timeout. A robot answers there only while its code runs.

It reads folder names and each project's team number only, never anything else in them.
"""

from __future__ import annotations

import json
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait

NT_PORT = 5810
SKIP = {"node_modules", "build", "bin", "out", "dist", "vendordeps", "appdata", "_internal", "gradle",
        "wpilib", "site-packages", "venv", ".venv", "__pycache__", "src", "logs", "runs"}
MAX_DIRS = 4000           # folders looked in per search: a big Documents folder stays quick
CACHE_S = 60.0
_cache = {"at": 0.0, "key": None, "found": []}
_lock = threading.Lock()


def roots(home=None):
    """Where people keep robot code, the ones that exist."""
    home = home or os.path.expanduser("~")
    cands = [os.path.join(home, d) for d in ("Documents", "Desktop", os.path.join("OneDrive", "Documents"),
                                              os.path.join("OneDrive", "Desktop"), "FRC", "frc", "git", "GitHub",
                                              "source", "Projects", "code", "dev", "repos")]
    out, seen = [], set()
    for c in cands:
        key = os.path.normcase(os.path.abspath(c))
        if os.path.isdir(c) and key not in seen:
            seen.add(key)
            out.append(c)
    return out


def team_of_project(path):
    try:
        with open(os.path.join(path, ".wpilib", "wpilib_preferences.json"), encoding="utf-8") as fh:
            t = int(json.load(fh).get("teamNumber"))
        return t if t > 0 else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def is_project(path):
    return os.path.isfile(os.path.join(path, ".wpilib", "wpilib_preferences.json"))


def is_yagsl(path):
    return os.path.isdir(os.path.join(path, "src", "main", "deploy", "swerve"))


def find_code(search=None, depth=4, budget=MAX_DIRS):
    """Every WPILib project under ``search`` (default :func:`roots`), ``depth`` folders down at most:
    ``[{"name", "path", "team", "yagsl"}]``, sorted by name. A project's own folders aren't searched."""
    found, looked = [], 0
    seen = set()
    for top in search if search is not None else roots():
        stack = [(top, 0)]
        while stack and looked < budget:
            d, n = stack.pop()
            key = os.path.normcase(os.path.abspath(d))
            if key in seen:
                continue
            seen.add(key)
            looked += 1
            if is_project(d):
                found.append({"name": os.path.basename(d.rstrip("\\/")), "path": os.path.abspath(d),
                              "team": team_of_project(d), "yagsl": is_yagsl(d)})
                continue
            if n >= depth:
                continue
            try:
                with os.scandir(d) as it:
                    subs = [e.path for e in it if e.is_dir(follow_symlinks=False)
                            and not e.name.startswith((".", "$")) and e.name.lower() not in SKIP]
            except OSError:
                continue
            stack.extend((s, n + 1) for s in sorted(subs, reverse=True))
    return sorted(found, key=lambda f: (f["name"].lower(), f["path"].lower()))


def code_on_laptop(extra=(), now=None, search=None):
    """:func:`find_code`, kept a minute (it walks folders); ``extra`` are folders always included
    (Sloth Tune's own robots)."""
    now = time.monotonic() if now is None else now
    key = (tuple(extra), tuple(search) if search is not None else None)
    with _lock:
        if _cache["key"] == key and now - _cache["at"] < CACHE_S:
            return list(_cache["found"])
    found = find_code(search=search)
    have = {os.path.normcase(f["path"]) for f in found}
    for p in extra:
        if os.path.normcase(os.path.abspath(p)) not in have and is_project(p):
            found.append({"name": os.path.basename(p.rstrip("\\/")), "path": os.path.abspath(p),
                          "team": team_of_project(p), "yagsl": is_yagsl(p)})
    found.sort(key=lambda f: (f["name"].lower(), f["path"].lower()))
    with _lock:
        _cache.update(at=now, key=key, found=list(found))
    return found


def _answers(host, timeout):
    try:
        socket.create_connection((host, NT_PORT), timeout=timeout).close()
        return True
    except OSError:
        return False


def seen_robots(teams, own=(), timeout=0.6, probe=_answers):
    """The robots answering NetworkTables now: ``[{"host", "team"}]`` (team None for the USB address
    and SystemCore's name). Every address at once, so the whole look takes about ``timeout``."""
    cands = [(f"10.{int(t) // 100}.{int(t) % 100}.2", int(t)) for t in dict.fromkeys(t for t in teams if t)]
    cands += [("172.22.11.2", None), ("robot.local", None)]
    cands = [(h, t) for h, t in cands if h not in set(own)]
    if not cands:
        return []
    # A name (robot.local) can stall in Windows' lookup far past the timeout: whatever hasn't answered
    # by then is left to finish on its own, and counts as not seen.
    ex = ThreadPoolExecutor(max_workers=min(16, len(cands)))
    futs = [ex.submit(probe, h, timeout) for h, _ in cands]
    wait(futs, timeout=timeout + 0.4)
    ex.shutdown(wait=False)
    return [{"host": h, "team": t} for (h, t), f in zip(cands, futs) if f.done() and not f.exception() and f.result()]
