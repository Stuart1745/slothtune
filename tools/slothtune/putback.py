"""Decision 547: puts a kept copy of the robot's code back on the robot.

Each deploy keeps what the robot ran before it (decision 545). When the new code misbehaves in the pit, the way
back was to find the old commit and build it. This puts the kept program and its deploy files back as they were:
no build, no internet.

Everything is uploaded beside what is there and checked before the robot's program is stopped; then the two are
swapped with renames and the program is started, with the commands WPILib's own deploy uses (GradleRIO 2026.2.1:
FRCProgramKillArtifact, FRCJavaArtifact, FRCProgramStartArtifact; a 2027 SystemCore's are in robotcontroller.py, decision
550). A robot with no room for both at once has the old program taken off first, and it says so.

A program needs the native libraries it was built with, and those aren't in a copy: a copy whose WPILib or vendor
library versions aren't what the robot has now (or can't be told) is refused, with what to do instead.
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import shlex

from . import robotcontroller as CT, paths, robotcode, wpiyear
from .deploylook import _slug

SPARE = 8 * 1024 * 1024      # left free on the robot's disk


class Half(Exception):
    """It failed after the robot's program was stopped."""


def libs(folder):
    """``{library: version}`` a pulled copy was built with, WPILib's included, or None when it can't be told."""
    src = os.path.join(folder, "source")
    try:
        with open(os.path.join(src, "build.gradle"), encoding="utf-8", errors="replace") as fh:
            m = wpiyear.gradlerio(fh.read())
        out = {"WPILib": m[1]} if m else None
        for f in sorted(os.listdir(os.path.join(src, "vendordeps"))) if out else ():
            if f.endswith(".json"):
                with open(os.path.join(src, "vendordeps", f), encoding="utf-8") as fh:
                    d = json.load(fh)
                out[str(d["name"])] = str(d["version"])
        return out
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _args(folder):
    try:
        with open(os.path.join(folder, robotcode.ARGS), encoding="utf-8", newline="") as fh:
            return fh.read()
    except OSError:
        return ""


def _whole(folder, m, c):
    """Whether the copy has all it takes to run: its program, and the command that runs that program."""
    jar = m.get("jar") or ""
    if not os.path.isfile(os.path.join(folder, "robot.jar")) or m.get("command_cut") \
            or not re.fullmatch(re.escape(c.jars) + r"/[\w .+()-]+\.jar", jar):
        return False
    if c is CT.SYSTEMCORE:
        return f"@{c.home}/{robotcode.ARGS}" in (m.get("robot_command") or "") and jar in CT.classpath(_args(folder))
    return robotcode.jar_name(m.get("robot_command")) == jar


def unfit(folder, now):
    """Why the copy in ``folder`` can't go on a robot running what is in ``now`` (a fresh pull), or None."""
    m = robotcode.summary(folder) or {}
    c, has = CT.named(m.get("controller")), CT.named((robotcode.summary(now) or {}).get("controller"))
    if c is not has:
        return f"That copy came off a {c.word}, and this robot has a {has.word}."
    if not _whole(folder, m, c):
        return "That copy has no whole program in it, so it can't run."
    a, b = libs(folder), libs(now)
    if a is None or b is None:
        return ("Which libraries it was built with can't be told, and it needs the same ones on the robot. "
                "Deploy that version from its own project instead.")
    d = [f"{k} {a.get(k, 'none')} (the robot has {b.get(k, 'none')})" for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)]
    return f"It was built with other libraries: {', '.join(d)}. Those aren't in the copy: deploy that version from its own project instead." if d else None


def kept(name):
    """The kept copies of this robot's code, newest first: ``[{"id", "pulled", "deployed", "commit", "changes"}]``."""
    top, out = paths.data("robotcode", "kept"), []
    for d in sorted(os.listdir(top), reverse=True) if os.path.isdir(top) else ():
        m = robotcode.summary(os.path.join(top, d)) if re.fullmatch(re.escape(_slug(name)) + r"-\d{8}-\d{6}", d) else None
        if m and (m.get("name") or "").lower() == name.lower():
            info = (m.get("source") or {}).get("info") or {}
            out.append({"id": d, "pulled": m.get("pulled"), "deployed": m.get("jar_mtime"), "commit": str(info.get("commit") or "")[:7],
                        "branch": info.get("branch"), "changed": info.get("changed") or 0})
    return out


def folder_of(name, kept_id):
    """The folder of one of :func:`kept`'s copies, or None: never a path from the page."""
    return paths.data("robotcode", "kept", kept_id) if any(k["id"] == kept_id for k in kept(name)) else None


def _run(ssh, cmd, what):
    code, said = ssh.run(cmd, timeout=60.0)
    if code:
        raise OSError(f"{what} failed: {said[:200] or 'exit ' + str(code)}")
    return said


def _files(top):
    return [(os.path.join(d, f), os.path.relpath(os.path.join(d, f), top).replace(os.sep, "/")) for d, _s, fs in os.walk(top) for f in fs]


def put(folder, host, stage=lambda s, writing=False: None, blocked=lambda: None, opener=None):
    """Puts the copy in ``folder`` on the robot and starts it. Raises :class:`Half` when it failed with the
    robot's program already stopped, and any other error with nothing on the robot changed."""
    from . import utilities as UT

    m, q = robotcode.summary(folder), shlex.quote
    c = CT.named(m.get("controller"))
    new_jar, new_deploy, old_deploy = (f"{c.home}/slothtune-{x}" for x in ("back.jar", "back", "was"))
    jar, local, deploy = m["jar"], os.path.join(folder, "robot.jar"), os.path.join(folder, "deploy")
    files = _files(deploy)
    # A roboRIO's stop and start are for its admin account; a SystemCore's one account does it all.
    ssh = opener(host) if opener else UT.Ssh(host) if c is CT.ROBORIO else CT.sign_in(host, c)
    stopped = False
    try:
        sftp = ssh.client.open_sftp()
        clean = f"rm -rf {q(new_jar)} {q(new_deploy)}"

        def upload_jar(to):
            stage("Copying the program to the robot", stopped)
            sftp.put(local, to)
            with open(local, "rb") as fh:
                want = hashlib.md5(fh.read()).hexdigest()  # noqa: S324 - what the roboRIO has; a copy check, not security
            if _run(ssh, f"md5sum {q(to)}", "Checking the program").split()[:1] != [want]:
                raise OSError("The program didn't arrive whole.")

        def hold():
            why = blocked()
            if why:
                raise ValueError(why)
        try:
            if c is CT.SYSTEMCORE:
                there = {e.filename for e in sftp.listdir_attr(c.jars)}
                gone = [n for n in map(posixpath.basename, CT.classpath(_args(folder))) if n not in there and n != posixpath.basename(jar)]
                if gone:
                    raise OSError(f"It needs libraries the robot no longer has ({', '.join(gone[:3])}{' and more' if len(gone) > 3 else ''}). "
                                  "Deploy that version from its own project instead")
            _run(ssh, f"{clean} {q(old_deploy)}", "Making room")
            free = int(_run(ssh, f"df -Pk {q(c.home)} | tail -1", "Reading the free space").split()[3]) * 1024
            small = sum(os.path.getsize(p) for p, _r in files)
            size = os.path.getsize(local)
            roomy = free > size + small + SPARE
            if not roomy:
                try:
                    free += int(sftp.stat(jar).st_size or 0)
                except (OSError, KeyError):
                    pass   # no program of that name to take off
                if free <= size + small + SPARE:
                    raise OSError(f"The robot has {free / 1e6:.0f} MB free and this needs {(size + small + SPARE) / 1e6:.0f}. Clear old logs first (Old logs, under Robot controller)")
            stage("Copying the settings to the robot")
            _run(ssh, f"mkdir -p {q(new_deploy)}", "Making a folder")
            made = set()
            for p, rel in files:
                d = posixpath.dirname(rel)
                if d and d not in made:
                    _run(ssh, f"mkdir -p {q(new_deploy + '/' + d)}", "Making a folder")
                    made.add(d)
                sftp.put(p, f"{new_deploy}/{rel}")
            if roomy:
                upload_jar(new_jar)
            hold()
            stage("Swapping the program", True)
            stopped = True
            ssh.run(c.stop, timeout=60.0)    # as WPILib's deploy: a program that wasn't running is no failure
            if not roomy:
                _run(ssh, f"rm -f {q(jar)}", "Taking the old program off")
                upload_jar(new_jar)
            _run(ssh, f"mv -f {q(new_jar)} {q(jar)} && if [ -e {q(c.deploy)} ]; then mv {q(c.deploy)} {q(old_deploy)}; fi && "
                      f"mv {q(new_deploy)} {q(c.deploy)}", "Swapping the program")
            with sftp.open(c.home + "/robotCommand", "w") as fh:
                fh.write((m["robot_command"] + "\n").encode("utf-8"))
            if c is CT.SYSTEMCORE:
                with sftp.open(f"{c.home}/{robotcode.ARGS}", "w") as fh:
                    fh.write(_args(folder).encode("utf-8"))
            _run(ssh, f"{c.own.format(jar=q(jar))} && {{ rm -rf {q(old_deploy)}; sync; }}", "Setting it up")
            stage("Starting the robot code", True)
            _run(ssh, c.start, "Starting the robot code")
        except Exception as e:
            if stopped:
                raise Half(str(e)) from e
            try:
                ssh.run(clean)
            except Exception:  # noqa: BLE001 - the connection went: the next try makes room first
                pass
            raise
    finally:
        ssh.close()
