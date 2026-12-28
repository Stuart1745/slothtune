"""Decision 545: a deploy looks at what is on the robot before it writes over it.

A deploy replaces the robot's program and settings, and nothing kept what was there. On 12-10 the team tuned a
robot from its own repository; the next deploy from here would have put the older gains back with nobody told.

So ``slothtune robot deploy`` first copies the robot's code off it (robotcode.pull: a few seconds) and keeps the
last few copies. It goes on when the robot runs what this laptop's Sloth Tune last put there, or the same
settings as this copy. It stops, and says what differs, when the settings are someone else's, or when the robot
runs another robot's code. ``--replace`` deploys anyway; the copy is kept either way.

A robot it can't read (new, with no code yet) is never a reason to stop: it says so and deploys.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time

from . import robotcontroller as CT, paths, robotcode, teamcode

KEEP = 5


def _slug(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(name or "robot")).strip("-").lower() or "robot"


def _record(name):
    return paths.data("robotcode", f"deployed-{_slug(name)}.json")


def deployed(project):
    """After a deploy that worked: the settings it put on the robot, to know them again next time."""
    os.makedirs(os.path.dirname(_record(project.name)), exist_ok=True)
    with open(_record(project.name), "w", encoding="utf-8") as fh:
        json.dump(teamcode.texts(project.path), fh)


def _last_put(name):
    try:
        with open(_record(name), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _differ(a, b):
    c = teamcode.compare(a, b)
    return c["rows"] or c["only_mine"] or c["only_theirs"] or c["bad"]


def judge(name, on_robot, robot_name, here, last_put=None):
    """``{"go", "why", "rows"}``: whether to deploy ``name`` (its settings ``here``) over ``on_robot``."""
    if robot_name and robot_name.lower() != name.lower():
        return {"go": False, "why": "other", "rows": []}
    if not on_robot or (last_put is not None and not _differ(last_put, on_robot)):
        return {"go": True, "why": "ours" if on_robot else "empty", "rows": []}
    rows = teamcode.compare(here, on_robot)["rows"]
    return {"go": not rows, "why": "differs" if rows else "same", "rows": rows}


def _is(folder):
    """What a pulled copy is, to know the same one again: its program (name, time written and size) and settings."""
    m = robotcode.summary(folder) or {}
    prog = os.path.join(folder, "robot.jar")
    return m.get("jar"), m.get("jar_mtime"), os.path.getsize(prog) if os.path.isfile(prog) else None, teamcode.texts(folder, teamcode.PULLED)


def keep(pulled, name, now=None, spare=None):
    """A copy of the pull that the next pull doesn't replace; the oldest beyond KEEP for this robot go, but never
    ``spare``. The robot running what was kept last is no new copy: five looks would push out the older versions."""
    top = paths.data("robotcode", "kept")
    os.makedirs(top, exist_ok=True)
    slug = _slug(name)
    ours = lambda: sorted(d for d in os.listdir(top) if re.fullmatch(re.escape(slug) + r"-\d{8}-\d{6}", d))  # noqa: E731
    what = _is(pulled)
    same = next((d for d in reversed(ours()) if what[1] and _is(os.path.join(top, d)) == what), None)
    if same:
        return os.path.join(top, same)
    path = os.path.join(top, f"{slug}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}")
    if not os.path.isdir(path):
        shutil.copytree(pulled, path)
    for d in ours()[:-KEEP]:
        if d != os.path.basename(spare or ""):
            shutil.rmtree(os.path.join(top, d), ignore_errors=True)
    return path


def look(project, team, say, find=None, pull=None, spare=None):
    """Copies the robot's code off it, keeps it, and judges: :func:`judge`'s answer, with ``kept`` (its folder)
    and ``runs`` (the name of what the robot runs)."""
    c = CT.of(project)
    host = (find or (lambda teams: CT.find(teams, c)))([team] if team else [])
    if not host:
        say(f"No {c.word} answered, so what is on it wasn't looked at.")
        return {"go": True, "why": "no_robot", "rows": [], "controller": c.word}
    dest = paths.data("robotcode", "last")
    say(f"Keeping a copy of what the robot at {host} runs (a few seconds)...")
    try:
        got = (pull or (lambda h, d: robotcode.pull(h, d, c=c)))(host, dest)
        if CT.named(got.get("controller")) is not c:
            raise ValueError(f"it has a {CT.named(got.get('controller')).word}, and this code is for a {c.word}")
        kept = keep(dest, got.get("name") or "robot", spare=spare)
        on_robot = teamcode.texts(dest, teamcode.PULLED)
    except Exception as e:  # noqa: BLE001 - a robot with no code yet, or one with the other year's controller: nothing this could replace
        say(f"Couldn't copy it ({e}): deploying without one.")
        return {"go": True, "why": "unread", "rows": []}
    say(f"Kept in {kept}")
    return dict(judge(project.name, on_robot, got.get("name"), teamcode.texts(project.path), _last_put(project.name)),
                kept=kept, runs=got.get("name"), host=host)


def words(name, v, most=12):
    """What it says when it stops."""
    if v["why"] == "other":
        return (f"Stopped: the robot runs {v['runs']}, not {name}. Is this the right robot? To put {name} on it anyway, "
                "add --replace.")
    show = lambda x, there: json.dumps(x) if there else "not set"  # noqa: E731
    lines = [f"  {r['what']}: {show(r['theirs'], r['theirs_set'])} on the robot, {show(r['mine'], r['mine_set'])} here" for r in v["rows"][:most]]
    more = len(v["rows"]) - most
    return ("Stopped: the robot has settings this Sloth Tune didn't put there, and this deploy would replace them:\n"
            + "\n".join(lines) + (f"\n  and {more} more" if more > 0 else "")
            + "\nThey may be newer measurements. Utilities, Robot code, Compare settings takes the ones to keep into this "
              "copy. To replace them all, add --replace.")
