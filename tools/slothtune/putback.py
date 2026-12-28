"""Decision 547: puts a kept copy of the robot's code back on the robot.

Each deploy keeps what the robot ran before it (decision 545). When the new code misbehaves in the pit, the way
back was to find the old commit and build it. This puts the kept program and its deploy files back as they were:
no build, no internet.

Everything is uploaded beside what is there and checked before the robot's program is stopped; then the two are
swapped with renames and the program is started, with the commands WPILib's own deploy uses (GradleRIO 2026.2.1:
FRCProgramKillArtifact, FRCJavaArtifact, FRCProgramStartArtifact). A roboRIO with no room for both at once has the
old program taken off first, and it says so.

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

from . import paths, robotcode
from .deploylook import _slug

HOME = robotcode.LVUSER
NEW_JAR, NEW_DEPLOY, OLD_DEPLOY = HOME + "/slothtune-back.jar", HOME + "/slothtune-back", HOME + "/slothtune-was"
KILL = ". /etc/profile.d/natinst-path.sh; /usr/local/frc/bin/frcKillRobot.sh -t 2> /dev/null"
START = ". /etc/profile.d/natinst-path.sh; /usr/local/frc/bin/frcKillRobot.sh -t -r 2> /dev/null"
SPARE = 8 * 1024 * 1024      # left free on the robot's disk
PLAIN = re.compile(r"/home/lvuser/[\w .+()-]+\.jar")


class Half(Exception):
    """It failed after the robot's program was stopped."""


def libs(folder):
    """``{library: version}`` a pulled copy was built with, WPILib's included, or None when it can't be told."""
    src = os.path.join(folder, "source")
    try:
        with open(os.path.join(src, "build.gradle"), encoding="utf-8", errors="replace") as fh:
            m = re.search(r"edu\.wpi\.first\.GradleRIO[\"']\s+version\s+[\"']([^\"']+)", fh.read())
        out = {"WPILib": m[1]} if m else None
        for f in sorted(os.listdir(os.path.join(src, "vendordeps"))) if out else ():
            if f.endswith(".json"):
                with open(os.path.join(src, "vendordeps", f), encoding="utf-8") as fh:
                    d = json.load(fh)
                out[str(d["name"])] = str(d["version"])
        return out
    except (OSError, ValueError, KeyError, TypeError):
        return None


def unfit(folder, now):
    """Why the copy in ``folder`` can't go on a robot running what is in ``now`` (a fresh pull), or None."""
    m = robotcode.summary(folder) or {}
    if not os.path.isfile(os.path.join(folder, "robot.jar")) or not PLAIN.fullmatch(m.get("jar") or "") \
            or robotcode.jar_name(m.get("robot_command")) != m["jar"] or m.get("command_cut"):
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
    jar, local, deploy = m["jar"], os.path.join(folder, "robot.jar"), os.path.join(folder, "deploy")
    files = _files(deploy)
    ssh = (opener or UT.Ssh)(host)
    stopped = False
    try:
        sftp = ssh.client.open_sftp()
        clean = f"rm -rf {q(NEW_JAR)} {q(NEW_DEPLOY)}"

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
            _run(ssh, f"{clean} {q(OLD_DEPLOY)}", "Making room")
            free = int(_run(ssh, f"df -Pk {q(HOME)} | tail -1", "Reading the free space").split()[3]) * 1024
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
            _run(ssh, f"mkdir -p {q(NEW_DEPLOY)}", "Making a folder")
            made = set()
            for p, rel in files:
                d = posixpath.dirname(rel)
                if d and d not in made:
                    _run(ssh, f"mkdir -p {q(NEW_DEPLOY + '/' + d)}", "Making a folder")
                    made.add(d)
                sftp.put(p, f"{NEW_DEPLOY}/{rel}")
            if roomy:
                upload_jar(NEW_JAR)
            hold()
            stage("Swapping the program", True)
            stopped = True
            ssh.run(KILL, timeout=60.0)    # as WPILib's deploy: a program that wasn't running is no failure
            if not roomy:
                _run(ssh, f"rm -f {q(jar)}", "Taking the old program off")
                upload_jar(NEW_JAR)
            _run(ssh, f"mv -f {q(NEW_JAR)} {q(jar)} && if [ -e {q(robotcode.DEPLOY)} ]; then mv {q(robotcode.DEPLOY)} {q(OLD_DEPLOY)}; fi && "
                      f"mv {q(NEW_DEPLOY)} {q(robotcode.DEPLOY)}", "Swapping the program")
            with sftp.open(HOME + "/robotCommand", "w") as fh:
                fh.write((m["robot_command"] + "\n").encode("utf-8"))
            _run(ssh, f"chmod +x {q(jar)} {HOME}/robotCommand && chown lvuser {q(jar)} {HOME}/robotCommand && {{ "
                      f"chmod -R 777 {robotcode.DEPLOY} || true; chown -R lvuser:ni {robotcode.DEPLOY}; rm -rf {q(OLD_DEPLOY)}; sync; }}", "Setting it up")
            stage("Starting the robot code", True)
            _run(ssh, START, "Starting the robot code")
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
