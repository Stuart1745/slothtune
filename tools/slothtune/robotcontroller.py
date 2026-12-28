"""Decisions 550 and 551: the two robot controllers Sloth Tune copies from and puts code back on.

A 2026 robot has a roboRIO and a 2027 one a SystemCore. A deploy lays its files out differently on each, and each
has its own sign-in, addresses, commands and log folders. The SystemCore's are read from WPILib 2027.1-1.0-beta's
own deploy plugin (GradleRIO: Systemcore, WPILibJavaArtifact, RobotCommandArtifact, RobotProgramKillArtifact,
RobotProgramStartArtifact) and DataLogManager. Nothing here has met a real SystemCore yet.

Which one a robot has is told by the sign-in it takes, not by the project picked: 10.TE.AM.2 is either.
"""

from __future__ import annotations

import dataclasses
import glob
import os
import re
import zipfile

from . import wpiyear


@dataclasses.dataclass(frozen=True)
class Controller:
    word: str               # what people call it
    user: str               # who owns the robot's program and settings
    home: str
    jars: str               # the folder the robot's own program is in
    stop: str
    start: str
    own: str                # after a swap: makes {jar} and the deploy folder the robot program's; "" when they are
    logs: tuple             # a USB stick's folder first, then its own storage

    @property
    def deploy(self):
        return self.home + "/deploy"

    def hosts(self, teams):
        """Where it may answer, the likeliest first."""
        from . import utilities as UT

        if self is ROBORIO:
            return UT.controller_hosts(teams)
        out = [UT.address(int(t), 2) for t in teams or () if UT.valid_team(t)]
        return list(dict.fromkeys(out + ["172.26.0.1", "172.27.0.1", "172.30.0.1", "robot.local"]))


_NI = ". /etc/profile.d/natinst-path.sh; /usr/local/frc/bin/frcKillRobot.sh -t {}2> /dev/null"
ROBORIO = Controller(
    word="roboRIO", user="lvuser", home="/home/lvuser", jars="/home/lvuser", stop=_NI.format(""), start=_NI.format("-r "),
    own="chmod +x {jar} /home/lvuser/robotCommand && chown lvuser {jar} /home/lvuser/robotCommand && "
        "{{ chmod -R 777 /home/lvuser/deploy || true; chown -R lvuser:ni /home/lvuser/deploy; }}",
    logs=("/U/logs", "/home/lvuser/logs"))          # AkLogging.USB_LOGS, AkLogging.SD_LOGS
SYSTEMCORE = Controller(
    word="SystemCore", user="systemcore", home="/home/systemcore", jars="/home/systemcore/wpilib/classpath",
    stop="sudo systemctl stop robot 2> /dev/null",
    start="sudo systemctl enable robot 2> /dev/null; sudo systemctl start robot && sudo sync",
    own="chmod +x /home/systemcore/robotCommand", logs=("/u/logs", "/home/systemcore/logs"))
BOTH = (ROBORIO, SYSTEMCORE)


def of(project):
    """The controller a project's code is for: a SystemCore from 2027, else a roboRIO."""
    return SYSTEMCORE if wpiyear.systemcore(getattr(project, "year", None)) else ROBORIO


def named(word):
    """A kept copy's controller by its word. Copies made before decision 550 don't say: they are all roboRIOs."""
    return SYSTEMCORE if word == SYSTEMCORE.word else ROBORIO


def nobody(c=None):
    return (f"No {c.word if c else 'roboRIO or SystemCore'} answered over USB or at the team's address. Plug in its USB "
            "cable, or join the robot's network.")


def find(teams, first=ROBORIO, only=False, probe=None):
    """The first address answering SSH, ``first``'s own before the other's (``only``: no other), or None. This
    laptop's own addresses are left out: Windows' Hyper-V switch takes the SystemCore's USB address."""
    from . import link as L, utilities as UT

    hosts = first.hosts(teams) + [h for c in BOTH if c is not first and not only for h in c.hosts(teams)]
    mine = L.own_addresses()
    return UT.first_answering([h for h in dict.fromkeys(hosts) if h not in mine], **({"probe": probe} if probe else {}))


def sign_in_word():
    """The password every SystemCore ships with, as WPILib's own deploy uses it: read out of WPILib's plugin on
    this laptop each time, so it is in nothing of ours. None without WPILib 2027 here."""
    found = glob.glob(os.path.join(wpiyear.install_dir(f"{wpiyear.SYSTEMCORE}*"), "maven", "org", "wpilib", "GradleRIO", "*",
                                   "GradleRIO-*-sources.jar"))
    for path in sorted(found, key=os.path.getmtime, reverse=True):
        try:
            with zipfile.ZipFile(path) as z:
                src = next((n for n in z.namelist() if n.endswith("/Systemcore.java")), None)
                m = re.search(r'String\s+password\s*=\s*"([^"]*)"', z.read(src).decode("utf-8", "replace")) if src else None
        except (OSError, zipfile.BadZipFile):
            continue
        if m:
            return m[1]
    return None


def sign_in(host, c, timeout=6.0, ssh=None):
    """An SSH session as the account that owns the robot's program."""
    from . import utilities as UT

    if c is ROBORIO:
        return (ssh or UT.Ssh)(host, timeout=timeout, user=c.user)
    word = sign_in_word()
    if word is None:
        raise OSError("signing in to a SystemCore needs WPILib 2027 on this laptop")
    return (ssh or UT.Ssh)(host, timeout=timeout, user=c.user, password=word)


def connect(host, first=ROBORIO, ssh=None):
    """``(ssh, sftp, controller)``: signs in as ``first``'s account, else as the other's."""
    from paramiko.ssh_exception import AuthenticationException

    other = next(c for c in BOTH if c is not first)
    try:
        s, c = sign_in(host, first, ssh=ssh), first
    except AuthenticationException as e:
        try:
            s, c = sign_in(host, other, ssh=ssh), other
        except AuthenticationException:
            raise OSError(f"it answered, but took neither a roboRIO's sign-in nor a SystemCore's ({e})") from e
        except OSError as e2:
            raise OSError(f"it isn't a {first.word}, and {e2}") from e2
    try:
        return s, s.client.open_sftp(), c
    except Exception:
        s.close()
        raise


def own_jar(args):
    """The robot's own program among the jars ``robotCommand.args`` lists on a SystemCore: every library is a jar
    beside it, named with its version, and the robot's has none. ``[path]``, likeliest first."""
    every = classpath(args)
    plain = [p for p in every if not re.search(r"-\d+(\.\d+)+", os.path.basename(p))]
    return plain or every


def classpath(args):
    """The jars ``robotCommand.args`` runs with (WPILibJavaArtifact.generateArgFile: one a line, ``:\\`` after each)."""
    return re.findall(r"^(?:-cp\s+\")?(" + re.escape(SYSTEMCORE.jars) + r"/[^:\"\\\n]+\.jar)(?::\\?|\")?\s*$", args or "", re.M)
