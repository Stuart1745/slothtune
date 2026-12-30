"""Decision 546: Deploy from the page.

Half the steps in this tool end in "redeploy", and the page couldn't do it: a person left for a terminal or
VS Code. A deploy from VS Code also skips decision 545's look at what is on the robot.

One job at a time, in a thread the page asks about: look at the robot (deploylook: keeps a copy, and stops to
ask when the settings there came from elsewhere), then the project's own ``gradlew deploy`` as ``slothtune robot
deploy`` runs it. A person's yes covers exactly what they were shown: if the robot says something else the
second time, it asks again. A library that isn't cached and can't be downloaded gets one more try with what is on
this laptop (at the robot there is no internet).
"""

from __future__ import annotations

import collections
import hashlib
import json
import os
import re
import signal
import subprocess
import threading
import time

from . import deploylook, putback, teamcode

KEEP_LINES = 400
NO_NET = re.compile(r"Could not (?:resolve|GET|HEAD|download)\b|No such host is known|UnknownHostException|Unable to load Maven meta-data")
NO_CACHE = re.compile(r"No cached (?:version|resource)|for offline mode")
NO_ROBOT = re.compile(r"Are you connected to the robot|could not be found at any location|Missing Target!")
JAVAC = re.compile(r"^(?:.*[\\/])?([\w$]+\.java):(\d+): error: (.*)$")
TASK = re.compile(r"^> Task :(\S+)")
# The robot's program is stopped, written over and started again in these: never stopped half way.
WRITES = re.compile(r"^deploy")


def stage_of(task):
    """What Gradle is doing, for the page: a task's name to a few words."""
    if WRITES.match(task):
        return "Writing to the robot"
    if task.startswith("discover"):
        return "Finding the robot"
    return "Building the code"


def explain(lines):
    """Why a deploy failed, in words: ``{"why", "text", "lines"}``."""
    text = "\n".join(lines)
    errors = [m for m in map(JAVAC.match, lines) if m]
    if errors:
        n = len(errors)
        return {"why": "compile", "text": f"The code doesn't compile: {n} error{'' if n == 1 else 's'}. Nothing on the robot changed.",
                "lines": [f"{m[1]} line {m[2]}: {m[3]}" for m in errors[:6]]}
    if NO_ROBOT.search(text):
        return {"why": "no_robot", "text": "The robot wasn't found, so nothing on it changed. Is it on, and is this laptop on its "
                "network or USB cable? Is the team number in the code this robot's?", "lines": []}
    if NO_CACHE.search(text) or NO_NET.search(text):
        return {"why": "library", "text": "A library this code needs isn't on this laptop. Join the internet, deploy once (it may "
                "not find the robot, and that is fine), then come back to the robot's network. Nothing on the robot changed.",
                "lines": [s.strip() for s in lines if NO_CACHE.search(s) or NO_NET.search(s)][:3]}
    wrong = next((i for i, s in enumerate(lines) if s.startswith("* What went wrong")), None)
    said = [s.strip() for s in (lines[wrong + 1:wrong + 5] if wrong is not None else lines[-4:]) if s.strip() and not s.startswith("*")]
    return {"why": "other", "text": "The deploy failed. What Gradle said:", "lines": said}


def token(project, seen):
    """What a person says yes to: this robot's code over exactly what was shown."""
    rows = [[r["what"], r["mine"], r["theirs"]] for r in seen["rows"]]
    return hashlib.sha256(json.dumps([project.path, seen["why"], seen.get("runs"), rows]).encode()).hexdigest()[:16]


def words(name, seen):
    if seen["why"] == "no_robot":
        return (f"No {seen.get('controller') or 'roboRIO'} answered over USB or at the team's address, so what it runs can't be copied first. "
                "WPILib's deploy looks in a few more places.")
    if seen["why"] == "other":
        return f"This robot runs {seen['runs']}, not {name}. Is it the right robot?"
    n = len(seen["rows"])
    return (f"The robot has {n} setting{'' if n == 1 else 's'} this Sloth Tune didn't put there. They may be newer "
            "measurements, and this deploy would replace them.")


def pending(project):
    """The settings saved in this copy since Sloth Tune last deployed it, or None when it never did."""
    last = deploylook._last_put(project.name)
    if last is None:
        return None
    return [{"what": r["what"], "group": r["group"], "was": r["theirs"], "now": r["mine"]}
            for r in teamcode.compare(teamcode.texts(project.path), last)["rows"]]


def wrong(project):
    """Decision 561: the configuration check's errors in this copy as its files are now (the app may have opened
    it hours ago): ``[{"title", "why"}]``. Something to know before a deploy, never a reason to refuse one."""
    from . import badfile, yagslcfg
    try:
        found = yagslcfg.lint(yagslcfg.Project(project.path))
    except badfile.BadFile as e:   # decision 582: the robot's code reads these files as it starts
        return [{"title": f"{e.rel} {'isn' if e.shape else 'can'}'t {'right' if e.shape else 'be read'}", "why": f"{e.why[:1].upper()}{e.why[1:]}. {e.robot_does}", "stops": True}]
    except Exception:  # noqa: BLE001 - a copy the check can't read still builds or doesn't
        return []
    return [{"title": f["title"], "why": f.get("why") or ""} for f in found if f["level"] == "error"]


def _end(proc):
    """Ends a build this job started, and what it started."""
    if os.name == "nt":
        subprocess.call(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        os.killpg(proc.pid, signal.SIGTERM)


class Job:
    """The page's one deploy at a time."""

    def __init__(self):
        self.lock = threading.Lock()
        self.thread = self.proc = None
        self.stopping = False
        self.lines = collections.deque(maxlen=KEEP_LINES)   # everything said, for the page
        self.said = []                                      # what the last Gradle run said, for explain()
        self.state = {"state": "idle"}

    def view(self):
        with self.lock:
            return dict(self.state, running=self.running(), log=list(self.lines)[-60:])

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def _set(self, **kw):
        if kw.get("state") in ("done", "error", "stopped"):
            kw["ended"] = time.time()       # decision 671: the page says when the last one stopped
        with self.lock:
            self.state.update(kw)

    def start(self, project, team, gradle, blocked=lambda: None, yes=None, done=lambda ok, view: None, look=None):
        """``gradle(offline)``: the command, folder and environment. ``blocked()``: why not now, asked again
        at each step until the robot is written to. ``yes``: the :func:`token` of what the person agreed to."""
        return self._begin(project, self._work, (project, team, gradle, blocked, yes, done, look or deploylook.look))

    def back(self, project, team, kept_id, blocked=lambda: None, yes=None, done=lambda ok, view: None, look=None, put=None):
        """Decision 547: puts the kept copy ``kept_id`` back on the robot (putback.py)."""
        return self._begin(project, self._back, (project, team, kept_id, blocked, yes, done, look or deploylook.look, put or putback.put), back=kept_id)

    def _begin(self, project, work, args, **more):
        with self.lock:
            if self.running():
                return False
            self.stopping, self.proc = False, None
            self.lines.clear()
            self.state = dict({"state": "looking", "robot": project.name, "stage": "Copying what the robot runs"}, **more)
            self.thread = threading.Thread(target=work, args=args, name="deploy", daemon=True)
            self.thread.start()
        return True

    def stop(self):
        """Stops it, unless it is writing to the robot. Returns why not, or None."""
        with self.lock:
            if not self.running():
                return None
            if self.state.get("writing"):
                return "It is writing to the robot: let it finish."
            self.stopping, proc = True, self.proc
        if proc:
            _end(proc)
        return None

    def _work(self, project, team, gradle, blocked, yes, done, look):
        ok = False
        try:
            seen = look(project, team, lambda s: self.lines.append(s))
            self._set(kept=seen.get("kept"))
            if (not seen["go"] or seen["why"] == "no_robot") and yes != token(project, seen):
                self._set(state="asks", why=seen["why"], text=words(project.name, seen), token=token(project, seen),
                          rows=[{"what": r["what"], "mine": r["mine"], "theirs": r["theirs"], "mine_set": r["mine_set"],
                                 "theirs_set": r["theirs_set"]} for r in seen["rows"][:40]])
                return
            why = blocked()
            if why:
                self._set(state="error", text=why, lines_out=[])
                return
            changed = pending(project)
            code, offline = self._gradle(gradle(False), blocked), False
            if code and not self.stopping and explain(self.said)["why"] == "library":
                self.lines.append("No internet: trying again with the libraries on this laptop.")
                offline = True
                code = self._gradle(gradle(True), blocked)
            if self.stopping and self.state.get("held"):
                self._set(state="error", why="held", text=self.state["held"] + " Nothing on the robot changed.", lines_out=[])
            elif self.stopping:
                self._set(state="stopped", writing=False, text="Stopped. Nothing on the robot changed.")
            elif code:
                wrote, e = self.state.get("writing"), explain(self.said)
                if wrote:
                    e = {"why": "half", "text": "It stopped while writing to the robot, so the robot may have only part of the new code. "
                         "Check the cable or the network, then deploy again.", "lines": e["lines"]}
                self._set(state="error", writing=False, why=e["why"], text=e["text"], lines_out=e["lines"])
            else:
                deploylook.deployed(project)
                ok = True
                self._set(state="done", writing=False, offline=offline, changed=changed,
                          text="Deployed. The robot code is starting, which takes 10 to 20 seconds.")
        except Exception as e:  # noqa: BLE001 - said on the page, not raised in a thread nobody reads
            self._set(state="error", writing=False, why="other", text=f"The deploy couldn't run: {e}", lines_out=[])
        finally:
            done(ok, dict(self.state))

    def _back(self, project, team, kept_id, blocked, yes, done, look, put):
        ok = False
        fail = lambda text, why="other": self._set(state="error", writing=False, why=why, text=text, lines_out=[])  # noqa: E731
        try:
            folder = putback.folder_of(project.name, kept_id)
            seen = look(project, team, lambda s: self.lines.append(s), spare=folder) if folder else None
            if not folder:
                return fail("That copy isn't on this laptop any more.")
            if seen["why"] in ("no_robot", "unread"):
                return fail("The robot couldn't be read, so nothing was put on it. Is it on, and is this laptop on its network or USB cable?", "no_robot")
            self._set(kept=seen.get("kept"))
            if os.path.normcase(seen["kept"]) == os.path.normcase(folder):
                return fail("That is what the robot runs now. Nothing was changed.", "same")
            if seen["why"] == "other" and yes != token(project, seen):
                return self._set(state="asks", why="other", text=words(project.name, seen), token=token(project, seen), rows=[])
            why = putback.unfit(folder, seen["kept"])
            if why:
                return fail(why + " Nothing on the robot changed.", "unfit")

            def stage(text, writing=False):
                self.lines.append(text)
                self._set(state="building", stage=text, **({"writing": True} if writing else {}))

            def held():
                return "Stopped." if self.stopping else blocked()
            put(folder, seen["host"], stage=stage, blocked=held)
            ok = True
            self._set(state="done", writing=False, text="Put back. The robot code is starting, which takes 10 to 20 seconds.")
        except putback.Half as e:
            fail(f"It failed after the robot's program was stopped ({e}), so the robot may have no working code. Check the cable or the "
                 "network, then try again, or deploy.", "half")
        except Exception as e:  # noqa: BLE001 - said on the page, not raised in a thread nobody reads
            said = str(e).rstrip(".")
            if self.stopping:
                self._set(state="stopped", writing=False, text="Stopped. Nothing on the robot changed.")
            else:
                fail(f"{said}. Nothing on the robot changed.")
        finally:
            done(ok, dict(self.state))

    def _gradle(self, how, blocked):
        argv, cwd, env = how
        kw = {} if os.name == "nt" else {"start_new_session": True}
        if os.name == "nt":
            kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        self.said = []
        self._set(state="building", stage="Building the code")
        with self.lock:
            if self.stopping:
                return 1
            self.proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **kw)
        for line in self.proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            self.lines.append(line)
            self.said.append(line)
            m = TASK.match(line)
            if m:
                why = None if self.state.get("writing") or WRITES.match(m[1]) or self.stopping else blocked()
                if why:   # enabled, or a test started, while it was building
                    self._set(held=why)
                    self.stopping = True
                    _end(self.proc)
                    continue
                self._set(stage=stage_of(m[1]), **({"writing": True} if WRITES.match(m[1]) else {}))
        return self.proc.wait()
