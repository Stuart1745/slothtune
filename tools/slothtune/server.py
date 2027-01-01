"""The GUI's server: a small local web server between the browser and the robot.

Started by ``py -3.12 tools/slothtune gui``. It listens on 127.0.0.1 only, serves the page in
``web/``, and answers the page's JSON requests by calling the same modules the command line uses.
Nothing here is reachable from another computer, and it needs no internet - it works in a pit.

Two safety details:

* The robot's heartbeat is gated on the **browser**: the page polls ``/api/live`` ten times a
  second, and if it stops (tab closed, laptop asleep) the heartbeat stops and any test on the
  robot ends within half a second.
* The GUI deadman (the page's Hold to run button, held by mouse or touch; never a key, since SPACE
  is the Driver Station's E-STOP) must be refreshed every 100 ms by the page while it is held. A
  dropped refresh releases it.
* Where the robot is ("On blocks", "On the floor") is a person's word about now. Each new connection
  tells the robot UNSET and the page asks again; so does a restart of the robot code, except that "On
  blocks" said on this laptop is kept across one (decision 181).
"""

from __future__ import annotations

import base64
import calendar
import gzip
import hmac
import json
import math
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, unquote, urlparse


class Server(ThreadingHTTPServer):
    """Decision 204: a page asks for 33 scripts at once; the default queue of 5 waiting connections
    refused some when two or three pages loaded together, and a page without app.js showed an ABORT
    that did nothing."""
    request_queue_size = 64

from . import setup as setup_plans
from . import testplan
from . import (robotcontroller as CT, advisor, akit, badfile, battery, brownout, camcal, codelines, contract as C, controllers, diagnose, explain, fieldframe, fieldplan, fieldsurvey, findproblem, geometry, keep,
               designcheck, designlinks, leds, levels, logsummary, monitor, motorinv, netcheck, pdhports, plant, ppcheck, predict, progress,
               paths, pfcam_api, rehearse, response, revspecs, robotlog, robotrepo, runs, session, sparkset, stages, standardnt, systems, watch, wiring, wpilog, wpiyear, yagslcfg)

# A fresh secret each run: only the page this run served can change anything (see Handler).
TOKEN = secrets.token_urlsafe(18)
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


OLD_PORT = 5806


class LegacyHandler(BaseHTTPRequestHandler):
    """Sloth Tune moved from port 5806 to 1745 (12-08). The old address still answers: a bookmark or
    an old shortcut is sent to the new one, and /carry is a page that hands the choices this browser
    saved under the old address to the new page (web/carry.js). Nothing else: no API, no token."""

    def _new(self):
        return f"http://127.0.0.1:{self.server.new_port}"

    def do_GET(self):
        if urlparse(self.path).path == "/carry":
            body = ("<!DOCTYPE html><meta charset=\"utf-8\"><title>Sloth Tune moved</title><script>"
                    "var o={};for(var i=0;i<localStorage.length;i++){var k=localStorage.key(i);"
                    "if(k.indexOf('slothtune.')===0)o[k]=localStorage.getItem(k);}"
                    f"parent.postMessage({{slothtuneCarry:o}},'{self._new()}');</script>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
        else:
            body = f"Sloth Tune moved to {self._new()}/".encode()
            self.send_response(302)
            self.send_header("Location", self._new() + "/")
            self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        # What was sent is read before the answer: closing on unread bytes resets the connection, and the
        # answer is lost now and then.
        n = self.headers.get("Content-Length") or ""
        self.rfile.read(min(int(n), 1 << 20) if n.isdigit() else 0)
        body = f"Sloth Tune moved to {self._new()}/: reload the page there.".encode()
        self.send_response(410)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class LegacyServer(Server):
    # Python's HTTP server asks for SO_REUSEADDR, which on Windows lets a second program take a port
    # another is still listening on: then an older Sloth Tune on 5806 would share it with this one.
    allow_reuse_address = False


def legacy_port(port):
    """Answer on the old port beside the new one; quietly nothing if it is busy (an older Sloth Tune
    still running, or another program)."""
    if port == OLD_PORT:
        return None
    try:
        old = LegacyServer(("127.0.0.1", OLD_PORT), LegacyHandler)
    except OSError:
        return None
    old.new_port = port
    threading.Thread(target=old.serve_forever, name="old-port", daemon=True).start()
    return old


def clean(o):
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def others_stood(before, after, system):
    """Decision 411: where every mechanism but the tested one stood as its run began and as it ended:
    ``{name: [before, after]}`` (None for a reading the robot didn't give). What an arm holds up depends
    on where the arm it carries is, so its measured holding volts are only worth comparing with its
    shape, or saving, with that known. ``before`` and ``after`` are the robot's lists of mechanisms
    (:meth:`link.Link.systems`) and ``system`` the tested one's index, as the test was asked for."""
    real = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None   # noqa: E731
    try:
        own = int(float(system))
    except (TypeError, ValueError):
        own = None
    now = {s["name"]: s.get("position") for s in after}
    return {s["name"]: [real(s.get("position")), real(now.get(s["name"]))] for s in before if s.get("index") != own}


def _stamp_of(path):
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


class Session:
    """Everything the GUI is connected to. One per server."""

    def __init__(self):
        self.lock = threading.RLock()
        self.link = None
        self.target = None
        self.project = None
        self.bad_file = None    # decision 582: a settings file of the robot code picked that can't be read
        self._bad_seen = None
        self.monitor = monitor.Monitor()
        self.flags = []
        # Decision 424: what the live watch flagged, kept (flaglog.py), and what the record says of each.
        from . import flaglog
        self.flaglog = flaglog.Recorder()
        self.flag_seen = (None, {})
        self.netcheck_last = None   # the last network check, for Troubleshoot's evidence
        self.netcheck_at = None     # when it ran (decision 679)
        self.hand = None            # the last hand test that ended on this robot (api_trouble_hand): decision 768
        self.netcheck_match = None  # (the ids of its lines from the robot's newest match log, when that log was made): 687
        self.case = None            # decision 464: the Troubleshoot case being worked ({"id", "robot", "symptom", "touched", "gains", "boot"})
        self.case_left = None       # the problem whose case the page just left: a late "check again" for it starts nothing
        self.case_since = None      # (problem, when its case was opened): what this walk found isn't "this problem before"
        self.last_poll = 0.0
        self.deadman_until = 0.0
        self.test_thread = None
        self.test_state = {"running": False}
        self.last_run = None
        self.last_report = None
        # This server's steering runs, oldest first: the advice brackets kP with a robot's earlier ones.
        self.steer_probes = []
        self.autotune = None        # the auto-tuner, while it runs and after (its result, to save)
        self.sys_autotune = None    # a mechanism's auto-tuner (the Systems tab), the same way
        self.connect_error = ""
        # Decision 538: how the person connected (None once they disconnect), to connect the same way again
        # when the robot's code comes back with something else in it; and each time that has happened.
        self.wanted = None
        self.relinking = False
        self.refused = None         # the "how" a library with another protocol ended
        self.relinker = None        # the "how" being tried: a newer Connect's own try is never ended by an older one
        self.waiting = False        # decision 541: it is a first connection being tried until the robot answers
        self.no_library_since = None
        self.relinked = {"n": 0, "why": "", "error": ""}
        # What the robot keeps reporting: its console (a real roboRIO) and its alerts, counted.
        self.robotlog = robotlog.Tally()
        self.console = None
        self.alerts_at = 0.0
        # The robot code's boot id when this laptop last told it UNSET, and how often it has, and
        # why: the page asks where the robot is each time the count goes up.
        self.where_boot = None
        self.where_asked = {"n": 0, "why": ""}
        # Decision 181: what a person last said on this laptop, and how often "On blocks" was kept
        # across a restart of the robot code (the page says so each time the count goes up).
        self.where_said = "UNSET"
        self.where_kept = {"n": 0, "mode": ""}

    # ------------------------------------------------------------------ browser presence
    def browser_alive(self):
        """The heartbeat's gate, asked every 50 ms: has the page checked in within half a second? A held
        Hold to run counts only until 300 ms after the page's last refresh of it."""
        alive = time.monotonic() - self.last_poll < 0.5
        if self.link is not None:
            self.link.set_gui_deadman(alive and time.monotonic() < self.deadman_until)
            try:
                self.watch_restart()
            except Exception:  # noqa: BLE001 - never stop the heartbeat; the next beat looks again
                _trace()
        return alive

    # ------------------------------------------------------------------ where the robot is
    def forget_where(self, link, why):
        """Tells the robot UNSET. The environment is a retained NetworkTables value, so "On blocks"
        outlives the laptop that said it; a new connection must not inherit it unticked."""
        link.set_environment("UNSET")
        self.where_said = "UNSET"
        self.where_boot = link.get("int", C.BOOT_ID)
        self.where_asked = {"n": self.where_asked["n"] + 1, "why": why}

    def where_on_connect(self, link):
        """A new connection asks where the robot is, unless another laptop is on it now (decision 594): a
        person there has said so, and saying UNSET over that stopped the test they were running."""
        mode = link.environment().get("active")
        if mode in ("BLOCKS", "FIELD") and link.another_is_here():
            self.where_said, self.where_boot = mode, link.get("int", C.BOOT_ID)
            self.where_kept = {"n": self.where_kept["n"] + 1, "mode": mode, "why": "another"}
        else:
            self.forget_where(link, "connect")

    def watch_restart(self):
        """Robot code that restarted: "On the floor" (or nothing said) goes back to UNSET for a person
        to say again. On reconnecting, NetworkTables sends a restarted robot this laptop's last value,
        so without this it would come back "On the floor" unasked.

        Decision 181 (Stuart 12-03): "On blocks", said on this laptop, stays across a restart, and the
        page says so with the Where chip one tap away. Black team's e-stops each needed a restart, and
        ticking the checklist every time wore thin. Blocks is the place where a wheel can't carry the
        robot anywhere, and the robot's own checks (lift, gyro, carrying weight) still stop a test that
        finds it on the floor. A new connection still starts UNSET (forget_where on connect)."""
        boot = self.link.get("int", C.BOOT_ID)
        if boot and self.where_boot is not None and boot != self.where_boot:
            if self.where_said == "BLOCKS":
                self.link.set_environment("BLOCKS")   # what reconnecting sends anyway; said again to be sure
                self.where_boot = boot
                self.where_kept = {"n": self.where_kept["n"] + 1, "mode": "BLOCKS"}
            else:
                self.forget_where(self.link, "restart")

    # ------------------------------------------------------------------ project
    def steer_tried(self, robot, before=None):
        """The kP probes of this robot's steering runs since the tool started (the advice keeps to
        those at the same kD, kI, ramp and surface). ``before``: only those before that run; None if
        that run isn't one of them (an older run is judged on its own)."""
        out = []
        for e in list(self.steer_probes):
            if before is not None and e["run"] == before:
                return out
            if e["robot"] == robot:
                out.append(e["probe"])
        return None if before is not None else out

    def set_project(self, name):
        for d in yagslcfg.find_projects(runs.ROBOTS):
            if os.path.basename(d) == name:
                self.open_project(d)
                return True
        return False

    def open_project(self, path):
        """Opens a robot project. One with a file that can't be read (decision 582) is remembered as
        ``bad_file``: read before, it stays open as it was; picked now, none is open, so nothing is done to
        the robot code that was open before it. True when it opened."""
        same = self.project is not None and os.path.normcase(self.project.path) == os.path.normcase(os.path.abspath(path))
        try:
            self.project = yagslcfg.Project(path)
        except badfile.BadFile as e:
            self.bad_file, self._bad_seen = e, _stamp_of(e.path)
            if not same:
                self.project, self.monitor = None, monitor.Monitor()
            return False
        # The wiring map and the design file: the project is open without them.
        was, self.bad_file = self.bad_file, badfile.extra(self.project.path)
        if (was is None) != (self.bad_file is None):
            self._wiring = None
        self._bad_seen = _stamp_of(self.bad_file.path) if self.bad_file else None
        self.monitor = monitor.Monitor(float(self.project.phys.get("currentLimit", {}).get("drive", 40)))
        return True

    def look_again(self):
        """The file that couldn't be read, once it has changed (someone mended it in their editor)."""
        if self.bad_file and _stamp_of(self.bad_file.path) != self._bad_seen:
            self.reload_project() if self.project else self.open_project(self.bad_file.project)

    def reload_project(self):
        """Re-reads the robot's files (a save may have changed them). The live monitor keeps what it
        has seen: rebuilding it on every card refresh cleared its timers and the drive-ratio check."""
        if self.project:
            keep = self.monitor
            # By its folder, not its name (decision 584): another folder's "Peashooter" was swapped for Sloth
            # Tune's own copy at the first look, and what was saved after that went into the wrong one.
            if os.path.isdir(self.project.path):
                self.open_project(self.project.path)
            if keep is not None:
                keep.limit = float(self.project.phys.get("currentLimit", {}).get("drive", 40))
                self.monitor = keep

    # ------------------------------------------------------------------ robot
    def connect(self, target, host=None, readonly=False, team=None, how=None):
        """Connects to the robot. Robot code without Sloth Tune's library (or ``readonly``, or
        SLOTHTUNE_READONLY=1) gets a read-only link: Live, the robot's messages and Run diagnostics
        from the NetworkTables every robot publishes, and nothing written to the robot.

        ``how`` is :meth:`refit`'s own copy of what the person asked for (decision 538)."""
        from . import link as L

        self.disconnect()
        self.refused = None
        self.wanted = how = how or {"target": target, "host": host, "readonly": readonly, "team": team}
        if L.ntcore is None:
            self.connect_error = L.INSTALL_HINT
            return False
        teams = L.robot_teams(L.team_from_project(self.project.path) if self.project else None)
        # 12-10: a team number typed at the top comes first: its 10.TE.AM.2, then the rest.
        if team:
            teams = [int(team)] + [t for t in teams if t != int(team)]
        hosts = L.candidate_hosts(team=teams, host=host if target == "host" else None,
                                  sim=target == "sim")
        lk = L.RobotLink(hosts, client_name="slothtune-gui")
        if not lk.wait_connected(6.0):
            lk.close()
            self.connect_error = ("No robot answered at " + ", ".join(hosts) + ". Is robot code "
                                  "running? Is the laptop on the robot's network?")
            return False
        if self.wanted is not how:      # Disconnect was pressed while this was still connecting
            lk.close()
            self.connect_error = ""
            return False
        asked = bool(readonly or os.environ.get("SLOTHTUNE_READONLY") == "1")
        if asked or not lk.has_harness():
            self.link, self.target, self.connect_error = read_only_link(lk, self.project), target, ""
            self.link.asked = asked     # decision 487: else the library wasn't there, yet or at all
            return True
        proto = lk.get("int", C.PROTOCOL)
        if proto != C.PROTOCOL_VERSION:
            lk.close()
            self.wanted, self.refused = None, how   # trying again can't change it: only a deploy can
            self.connect_error = (f"Robot speaks protocol {proto}, this tool {C.PROTOCOL_VERSION}: the robot code "
                                  "and this tool come from different versions of Sloth Tune. Deploy the robot code "
                                  "with this one (Utilities, Robot code, Deploy; or py -3.12 tools/slothtune robot deploy --project <robot>), so the "
                                  "two match.")
            return False
        lk.set_gui_deadman(False)  # this client owns the deadman topic
        self.where_on_connect(lk)
        lk.start_heartbeat(gate=self.browser_alive)
        self.link, self.target, self.connect_error = lk, target, ""
        name = lk.robot_info().get("name")
        if name and (not self.project or self.project.name != name):
            self.set_project(name)
        lk.pose_in = _pose_reader(self.project)
        return True

    # Decision 538: the library starts 10 to 17 s after the robot's program does on the real robots. A robot
    # connected this long without it isn't starting: its code was deployed without the library, or is stuck.
    NO_LIBRARY_S = 30.0

    def misfit(self, now=None):
        """Decision 538: why this connection no longer suits what the robot is running, or "". A dropped
        robot comes back on the same connection by itself (ntcore keeps trying), and that is all it needs
        when its code is the same. It isn't when:

        - ``"library"``: a read-only connection, and the library has started since;
        - ``"gone"``: a full connection, and the robot has run NO_LIBRARY_S without the library (code deployed
          from somewhere else): every test button would send to nobody;
        - ``"version"``: a full connection, and the library that came back speaks another protocol."""
        now = time.monotonic() if now is None else now
        lk = self.link
        if lk is None or self.wanted is None or self.relinking or not lk.is_connected():
            self.no_library_since = None
            return ""
        if standardnt.is_readonly(lk):
            self.no_library_since = None
            return "library" if not lk.asked and lk.library_there() else ""
        proto = lk.get("int", C.PROTOCOL)
        if proto != 0:
            self.no_library_since = None
            return "" if proto == C.PROTOCOL_VERSION else "version"
        if self.no_library_since is None:
            self.no_library_since = now
        return "gone" if now - self.no_library_since >= self.NO_LIBRARY_S else ""

    def refit(self):
        """Connects again the way the person did when :meth:`misfit` says to: never while a test or a tune
        is on, and never starting one. Where the robot is gets asked again, as on any new connection."""
        why = self.misfit()
        if not why or self.test_state.get("running") or _test_under_way():
            return False
        self.relinking, self.relinker, self.no_library_since = True, self.wanted, None
        threading.Thread(target=self._relink, args=(self.wanted, why), name="slothtune-relink", daemon=True).start()
        return True

    def keep_trying(self, target, host=None, readonly=False, team=None):
        """Decision 541: Connect, tried until the robot answers (one still starting up). It ends when the robot
        answers, on Disconnect or another Connect, or a minute after the page closes."""
        self.disconnect()
        self.wanted = {"target": target, "host": host, "readonly": readonly, "team": team}
        self.relinking, self.waiting, self.relinker = True, True, self.wanted
        threading.Thread(target=self._relink, args=(self.wanted, "waited"), name="slothtune-relink", daemon=True).start()

    def _relink(self, how, why):
        try:
            while True:
                with self.lock:
                    if self.wanted is not how:
                        return          # disconnected, or connected to something else, meanwhile
                    ok = self.connect(**how, how=how)
                    if ok or self.refused is how:
                        self.relinked = {"n": self.relinked["n"] + 1, "why": why if ok else "version",
                                         "error": "" if ok else self.connect_error}
                        return
                # It went away in between: keep trying while the page is still open.
                if time.monotonic() - self.last_poll > 60:
                    self.wanted = None
                    return
                time.sleep(2.0)
        except Exception:  # noqa: BLE001 - the page still has its Connect button
            _trace()
        finally:
            if self.relinker is how:    # else a newer one is trying, and these are its
                self.relinking, self.waiting, self.relinker = False, False, None

    def disconnect(self):
        self.wanted = None
        try:
            self.flaglog.flush()   # decision 424: an episode still open ends with the connection
        except OSError:
            pass
        if self.console:
            self.console.stop()
            self.console = None
        if self.link:
            try:
                self.link.close()
            finally:
                self.link = None
                self.target = None
                self.where_boot = None

    def wiring_map(self):
        if not self.project:
            return None
        if getattr(self, "_wiring", None) is None or self._wiring[0] != self.project.path:
            self._wiring = (self.project.path, wiring.load_map(self.project))
        return self._wiring[1]

    def feed_sample(self, live, m):
        """Collects (PDH volts, controller volts, PDH port current) per mapped controller."""
        hist = self.__dict__.setdefault("_feed", {})
        pdh = live.get("pdh") or {}
        currents, pv = pdh.get("currents") or [], pdh.get("voltage")
        for r in live.get("motors") or []:
            port = (m or {}).get("pdhPorts", {}).get(r.get("name"))
            if port is None or port >= len(currents) or r.get("bus_volts") is None:
                continue
            h = hist.setdefault(r["name"], [])
            h.append((pv, r["bus_volts"], currents[port]))
            del h[:-3000]

    def feed_resistances(self):
        return {n: wiring.feed_resistance(h) for n, h in self.__dict__.get("_feed", {}).items()}

    def limits(self):
        if not self.project:
            return {"steer": 20.0, "drive": 40.0}
        lim = self.project.phys.get("currentLimit", {})
        return {"steer": float(lim.get("angle", 20)), "drive": float(lim.get("drive", 40))}

    # ------------------------------------------------------------------ tests
    def start_test(self, test, module, args):
        if self.test_state.get("running"):
            return False, "A test is already running."
        if not self.link:
            return False, "Not connected to a robot."
        if standardnt.is_readonly(self.link):
            return False, standardnt.why(self.link)
        if self.autotune and self.autotune.state in ("running", "paused"):
            return False, "The auto-tuner is running: stop it first."

        def work():
            try:
                self.run_test_sync(test, module, args)
            except Exception as e:  # noqa: BLE001 - the GUI must hear about any failure
                _trace()
                self.test_state.update(running=False, state="ERROR", message=str(e))

        self.test_state = {"running": True, "test": test, "module": module, "state": "SENDING",
                           "message": "Sending to the robot...", "progress": 0.0, "args": dict(args or {}),
                           "plan": self.test_plan(test, args)}
        self.test_thread = threading.Thread(target=work, name="slothtune-test", daemon=True)
        self.test_thread.start()
        return True, "Started."

    def test_plan(self, test, args):
        """The steps this test will run (testplan.plan), from where the robot is now; None when it
        has no fixed plan or the robot can't say."""
        try:
            env = self.link.environment() if self.link else {}
            positional = True
            if test == "system_step":
                idx = int((args or {}).get("system", -1))
                kinds = [s.get("kind") for s in self.link.systems() if int(s.get("index", -2)) == idx]
                positional = bool(kinds) and kinds[0] in ("PIVOT", "ELEVATOR")
            cap, space = env.get("speed_cap", 1.0), None
            if levels.of({"args": args or {}}) == levels.FLAT_OUT and env.get("active") in ("FIELD", "SIM"):
                # Decision 267: flat out runs at the robot's own most (SlothTune.java), sized to the floor.
                cap, space = self.flat_out_cap(cap), env.get("space_forward") or None
                if env.get("active") == "SIM":
                    space = max(space or 0.0, 8.0)   # SlothTune.SIM_SPACE_M
            return testplan.plan(test, args, env.get("active", ""), cap, positional, space_m=space)
        except Exception:  # noqa: BLE001 - a step count is a nicety: never stop a test over it
            return None

    def flat_out_cap(self, fallback=1.0):
        """Decision 267: the speed flat out runs at on the floor, as the robot works it out: its configured
        maximum (slothtune.json testLimits.maxSpeedCapMps, 3.0 by default) and never past its top speed."""
        try:
            cfg = (self.project.data.get("slothtune.json") or {}) if self.project else {}
            cap = float((cfg.get("testLimits") or {}).get("maxSpeedCapMps", 3.0))
            top = self.project.create_swerve_max_speed()[0] if self.project else None
            return min(cap, float(top)) if isinstance(top, (int, float)) and top > 0 else cap
        except Exception:  # noqa: BLE001 - only the test bar's numbers: the robot decides the speed
            return fallback

    def run_test_sync(self, test, module, args):
        """Runs one test to its end, the banner following it, and saves the run like any other:
        ``(result, document, saved run's file name)``; the document is None when it was refused."""
        plan = self.test_plan(test, args)
        self.test_state = {"running": True, "test": test, "module": module, "state": "SENDING",
                           "message": "Sending to the robot...", "progress": 0.0, "args": dict(args or {}),
                           "plan": plan}
        gains = self.link.gains()
        before = []
        if test.startswith("system_"):
            # A mechanism's run keeps the mechanism's own gains ("Elevator/kP"): its report's next
            # change, and the auto-tuner, work from them.
            before = self.link.systems()
            for s in before:
                gains.update({f"{s['name']}/{k}": g["value"] for k, g in (s.get("gains") or {}).items()})

        def on_status(st):
            self.test_state.update(state=st["state"], message=st["message"], progress=st["progress"], seq=st["seq"])
            # Decision 157: the step it is on, "step 4 of 12", when the test's plan says (testplan.py).
            self.test_state["step"] = testplan.step(plan, st["progress"]) if st["state"] == "RUNNING" else None

        res = self.link.run_test(test, module, args, on_status=on_status)
        doc = res.to_json()
        if not res.accepted:
            self.test_state.update(running=False, state="REFUSED", message=res.message)
            return res, None, None
        if before:
            try:
                doc["others"] = others_stood(before, self.link.systems(), (args or {}).get("system"))
            except Exception:  # noqa: BLE001 - a position that can't be read never costs a run
                pass
        if test in ("system_id", "system_step"):
            try:
                name = systems._system_note(doc)[0]
                reg = next((s for s in self.link.systems() if s["name"] == name), None)
                if reg:
                    doc["mechanism"] = systems.run_facts(self.project, reg, self.link.motors().get("motors") or [])
            except Exception:  # noqa: BLE001 - its report is then read without them, as before decision 521
                pass
        try:
            # Decision 401: how warm each motor was as the run ended, kept with it (a motor's resistance, and
            # so its torque for a given volt, changes as it warms: one of the things that moves a score).
            live = self.link.live()
            temps = {k: [round(x, 1) if isinstance(x, (int, float)) and x == x else None for x in live.get(k + "_temp") or []]
                     for k in ("drive", "steer")}
            if any(x is not None for v in temps.values() for x in v):
                doc["temps_c"] = temps
        except Exception:  # noqa: BLE001 - a temperature that can't be read never costs a run
            pass
        lim = self.limits()
        robot = self.project.name if self.project else None
        rep = advisor.analyze(doc, gains, current_limit=lim["steer" if test == "steer_step" else "drive"],
                              tried=self.steer_tried(robot) if test == "steer_step" else None,
                              **advisor.robot_context(self.project))
        # Decision 420: what else was true when it ran, so two runs can be set side by side later.
        try:
            from . import buildinfo
            doc["state"] = {"boot": self.link.get("int", C.BOOT_ID) or None, "files": _config_marks(self.project),
                            "tool": ((buildinfo.RUNNING or {}).get("sha") or "")[:10] or None}
            if self.flags:   # decision 424: what the live watch was flagging as it ended
                doc["flags"] = [{"rule": f.get("rule"), "module": f.get("module"), "text": str(f.get("text") or "")[:160]}
                                for f in self.flags][:20]
        except Exception:  # noqa: BLE001 - never costs a run
            pass
        try:
            codes = advisor.run_codes(doc, gains, rep, current_limit=lim["steer" if test == "steer_step" else "drive"],
                                      **advisor.robot_context(self.project))
        except Exception:  # noqa: BLE001 - never costs a run
            codes = None
        path = runs.save(doc, rep, gains, codes=codes)
        self.last_run = os.path.basename(path)
        self.last_report = rep
        _case_run(test, self.last_run, res, rep)   # decision 464: on the record of the problem being worked
        if rep.get("probe"):
            self.steer_probes.append({"run": self.last_run, "robot": robot, "probe": rep["probe"]})
        # A real run of a Guide test ticks (or un-ticks) its step for this robot.
        progress.record_run(self.project.name if self.project else None, doc, rep, self.last_run)
        self.test_state.update(running=False, state=res.outcome, message=res.message, run=self.last_run, progress=1.0)
        return res, doc, self.last_run


def _config_marks(project):
    """A short mark of each configuration file's contents: ``{file: mark}``, so a later run can say
    which file changed without keeping the files."""
    import hashlib
    if not project:
        return None
    return {name: hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()[:8]
            for name, d in sorted((project.data or {}).items())}


S = Session()


# ---------------------------------------------------------------------------- handlers


def _short_where(path):
    """A discovered project's folder, short: the two folders above it, from the user's folder."""
    parent = os.path.dirname(os.path.abspath(path))
    home = os.path.expanduser("~")
    rel = os.path.relpath(parent, home) if os.path.normcase(parent).startswith(os.path.normcase(home)) else parent
    parts = [x for x in rel.replace("\\", "/").split("/") if x and x != "."]
    return "/".join(parts[-2:]) if parts else "~"


def api_projects(_):
    """Sloth Tune's robots, and (12-10) every other robot code this laptop has: a YAGSL swerve project
    can be picked as the robot code, any other gives only its team number to connect to."""
    from . import link as L
    from . import robotfind

    mine = yagslcfg.find_projects(runs.ROBOTS)
    names = [os.path.basename(d) for d in mine]
    have = {os.path.normcase(os.path.abspath(d)) for d in mine}
    try:
        found = robotfind.code_on_laptop()
    except Exception:  # noqa: BLE001 - a folder it can't read leaves the robots it can
        found = []
    code = [dict(f, where=_short_where(f["path"])) for f in found if os.path.normcase(f["path"]) not in have]
    cur_path = os.path.abspath(S.project.path) if S.project else None
    # Decision 312: robot code picked in a folder the search doesn't reach (or pulled off the robot)
    # is listed while it is the one in use.
    if cur_path and os.path.normcase(cur_path) not in have and not any(os.path.normcase(c["path"]) == os.path.normcase(cur_path) for c in code):
        code.insert(0, {"name": os.path.basename(cur_path.rstrip("\\/")), "path": cur_path, "team": robotfind.team_of_project(cur_path),
                        "yagsl": True, "where": _short_where(cur_path)})
    return {"projects": names, "current": S.project.name if S.project else None,
            "current_path": cur_path if cur_path and os.path.normcase(cur_path) not in have else None,
            "teams": {os.path.basename(d): L.team_from_project(d) for d in mine},
            "code": code, "ds_team": L.ds_team(), "network_teams": L.network_teams(),
            "none_found": "" if names else robotrepo.none_found(runs.ROBOTS)}


def api_set_project(body):
    """By name (Sloth Tune's robots), or by ``path`` for robot code found on this laptop (12-10): only
    a YAGSL project the search found, never any folder the page names."""
    path = body.get("path")
    if path:
        from . import robotfind

        key = os.path.normcase(os.path.abspath(path))
        # Decision 312: or one the person picked on the laptop, or one pulled off the robot - a folder
        # that is YAGSL robot code, never just any folder.
        ok = any(f["yagsl"] and os.path.normcase(f["path"]) == key for f in robotfind.code_on_laptop()) or (
            os.path.isdir(path) and robotfind.is_project(path) and robotfind.is_yagsl(path))
        if not ok:
            return {"ok": False, "error": "That isn't YAGSL robot code: Sloth Tune tunes YAGSL swerve robots."}
        try:
            opened = S.open_project(path)
        except (OSError, ValueError, KeyError) as e:
            return {"ok": False, "error": f"Can't read that robot code: {e}"}
        return {"ok": True, "current": S.project.name} if opened else _bad_pick()
    if not S.set_project(body.get("name", "")):
        return {"ok": False, "error": "No such project."}
    return {"ok": True, "current": S.project.name} if S.project else _bad_pick()


def _bad_pick():
    return {"ok": False, "code": "BAD_FILE", "error": f"{S.bad_file}.", "bad_file": badfile.view(S.bad_file)}


def api_badfile(_query=None):
    """Decision 582: the robot's settings file that can't be read, the lines round the fault, and what can
    be done about it (each with the change it would make)."""
    S.look_again()
    if not S.bad_file:
        return {"ok": True, "bad": None}
    v = badfile.view(S.bad_file, full=True)
    v["robot_does"] = S.bad_file.robot_does
    return {"ok": True, "bad": v}


def api_badfile_fix(body):
    """Writes the change shown, keeping the file as it was in the data folder."""
    with S.lock:
        if not S.bad_file:
            return {"ok": True, "message": "The file reads now: nothing to fix."}
        bad = S.bad_file
        try:
            kept = badfile.fix(bad, body.get("id"), body.get("diff"), os.path.join(runs.DATA, "setaside"))
        except (ValueError, OSError) as e:
            return {"ok": False, "error": f"Not fixed: {e}"}
        S.open_project(bad.project)
    if S.bad_file:
        return {"ok": True, "message": f"That one is fixed. Next: {S.bad_file}.", "more": True, "kept": kept}
    return {"ok": True, "message": f"Fixed: {bad.name} is open.", "kept": kept}


def api_robots(query=None):
    """12-10: the robots answering on the network now, tried by every team this laptop knows of (its
    robot code's, its Driver Station's, the robot network it is on, and ``team`` if typed)."""
    from . import link as L
    from . import robotfind

    teams = []
    try:
        teams.append(int((query or {}).get("team") or 0) or None)
    except ValueError:
        pass
    teams += L.robot_teams(L.team_from_project(S.project.path) if S.project else None)
    teams += [L.team_from_project(d) for d in yagslcfg.find_projects(runs.ROBOTS)]
    try:
        teams += [f["team"] for f in robotfind.code_on_laptop()]
    except Exception:  # noqa: BLE001
        pass
    teams = [t for t in dict.fromkeys(t for t in teams if t)][:24]
    return {"ok": True, "robots": robotfind.seen_robots(teams, own=L.own_addresses()), "teams": teams}


def api_lint(_):
    if not S.project:
        none = not yagslcfg.find_projects(runs.ROBOTS)
        return {"ok": False, "error": robotrepo.none_found(runs.ROBOTS) if none else "Pick a robot project first."}
    S.reload_project()
    if S.bad_file and S.bad_file.stops:   # decision 582: never a clean check of what the files said before
        b = S.bad_file
        return {"ok": False, "code": "BAD_FILE", "error": f"{b}. The check needs it first."}
    bat = _budget_battery()
    try:
        worst = brownout.budget(S.project, *bat).get("worst")
    except Exception:  # noqa: BLE001 - the summary row is a nicety
        worst = None
    return {"ok": True, "project": S.project.name, "summary": dict(yagslcfg.summary(S.project), brownout=worst),
            "findings": yagslcfg.lint(S.project, battery=bat),
            "modules": {n: S.project.module(n) for n in S.project.module_names()},
            "pidf": S.project.pidf, "physical": S.project.phys, "slothtune": S.project.tune,
            "swervedrive": S.project.swervedrive, "yagsl_year": S.project.yagsl_year}


def read_only_link(lk, project):
    """A read-only link on ``lk``'s connection, told the project's module order and locations (YAGSL
    publishes its modules by name, its states in the drive's order)."""
    ro = standardnt.StandardLink(lk.hosts, inst=lk.inst)
    ro.pose_in = _pose_reader(project)
    if project:
        try:
            names = project.module_names()
            ro.order = list(names)
            ro.locations_in = [[float(project.module(n)["location"]["front"]), float(project.module(n)["location"]["left"])]
                               for n in names]
        except (KeyError, TypeError, ValueError):
            ro.locations_in = None
    return ro


def api_connect(body):
    with S.lock:
        try:
            team = int(str(body.get("team") or "").strip() or 0) or None
        except ValueError:
            return {"ok": False, "error": "A team number is digits only, like 1745."}
        if team is not None and not 0 < team < 100000:
            return {"ok": False, "error": "A team number is 1 to 99999."}
        if body.get("keep"):
            S.keep_trying(body.get("target", "robot"), body.get("host"), readonly=bool(body.get("readonly")), team=team)
            return {"ok": True, "trying": True}
        ok = S.connect(body.get("target", "robot"), body.get("host"), readonly=bool(body.get("readonly")), team=team)
        if not ok:
            S.wanted = None
    return {"ok": ok, "error": S.connect_error, "retry": not ok and S.refused is None,
            "address": (S.link.connected_to() if ok and hasattr(S.link, "connected_to") else ""),
            "readonly": bool(ok and standardnt.is_readonly(S.link)),
            "message": standardnt.why(S.link) if ok else ""}


def api_netcheck(body=None):
    """The robot and the internet (Claude, over a VPN) at the same time: tools/robot_preflight.ps1."""
    from . import link as L

    from . import station

    # 12-10: the Driver Station's team (or the robot network the laptop is on) before the robot code's.
    team = next(iter(L.robot_teams(L.team_from_project(S.project.path) if S.project else None)), None)
    robot = None
    if S.link and S.link.is_connected():
        try:
            info = S.link.robot_info()
            robot = {"image": info.get("image"), "wpilib": info.get("wpilib")}
        except Exception:  # noqa: BLE001 - a robot without the newer topics: no versions to compare
            robot = None
    from . import dslog
    try:
        ds_log = dslog.latest_summary()
    except Exception:  # noqa: BLE001 - a log this can't read leaves the rest of the check alone
        ds_log = None
    r = netcheck.run(team or 1745, (body or {}).get("adapter") or None, year=getattr(S.project, "year", None),
                     robot=robot, accepted=station.accepted_images(S.project) if S.project else [], ds_log=ds_log,
                     versions=_version_checks())
    # Decision 320: the newest log off the robot (After the match keeps them): did its radio go quiet, did
    # the log stop while enabled (a roboRIO restart)? Troubleshoot's radio and power checks read these.
    match = None
    if r.get("checks") is not None and S.project:
        try:
            from . import postmatch as PM
            newest = PM.local_logs(PM.cache_dir(S.project.name), 1)
            read = PM.read_match(newest[0], _log_map()) if newest else None
            mine = (PM.log_checks(read, {c.get("id"): c.get("level") for c in r["checks"]},
                                  now=time.time())      # decision 683: a log from an earlier day says what was wrong then
                    if newest else [])
            match = ({c.get("id") for c in mine}, read.get("mtime") or 0) if mine else None
        except Exception:  # noqa: BLE001 - a log this can't read leaves the rest of the check alone
            mine = []
        if mine:
            order = station.ORDER
            r["checks"] = sorted(r["checks"] + mine, key=lambda c: order.index(c["group"]) if c.get("group") in order else len(order))
            r["ok"] = not any(c.get("level") == "fail" for c in r["checks"])
    # The design's cameras answering on port 5800, and their PhotonVision version (none listed: skipped).
    if r.get("checks") is not None and S.project:
        from . import versions
        lib = next((d["version"] for d in versions.local(S.project.path) if d["name"].lower() == "photonlib"), None)
        have = {c.get("id") for c in r["checks"]}
        cams = netcheck.camera_checks(team or 1745, wiring._design(S.project), photonlib=lib,
                                      compare="camera-photonvision" not in have)
        if cams:
            order = station.ORDER
            r["checks"] = sorted(r["checks"] + cams, key=lambda c: order.index(c["group"]) if c.get("group") in order else len(order))
            r["ok"] = not any(c.get("level") == "fail" for c in r["checks"])
    # Decision 735: the problems whose walk reads each line that is not fine: the report's way into them.
    if r.get("checks") is not None:
        try:
            r["walks"] = diagnose.net_walks(r["checks"])
        except Exception:  # noqa: BLE001 - the links never cost the check
            _trace()
    S.netcheck_last = r
    S.netcheck_at = time.time()
    S.netcheck_match = match
    try:   # decision 464: on the record of the problem being worked
        bad = [c for c in r.get("checks") or [] if c.get("level") == "fail"]
        # Decision 687: how many of them say nothing newer than a fix marked done in this case.
        old = {x for v in _net_before_fix(S.case.get("symptom"), r).values() for x in v["ids"]} if S.case else set()
        _case_add("netcheck", fails=len(bad), warns=sum(1 for c in r.get("checks") or [] if c.get("level") == "warn"),
                  found=[str(c.get("title") or "")[:120] for c in bad][:5] or None,
                  before_fix=sum(1 for c in bad if c.get("id") in old) or None)
    except Exception:  # noqa: BLE001 - the record never costs the check
        _trace()
    return r


def _version_checks():
    """Each robot's libraries against the newest for its year, and the camera's PhotonVision (from the
    connected robot) against PhotonLib: :mod:`versions`. Examples runs only in the simulator."""
    from . import versions, yagslcfg

    projects = [(os.path.basename(p), p, None) for p in yagslcfg.find_projects(runs.ROBOTS) if os.path.basename(p) != "Examples"]
    cam = None
    if S.link and S.link.is_connected():
        try:
            cam = S.link.get("str", "/photonvision/version") or None
        except Exception:  # noqa: BLE001 - no camera on this robot
            cam = None
    try:
        return versions.checks(projects, cam)
    except Exception as e:  # noqa: BLE001 - a version check never stops the network check
        return [{"id": "versions-error", "group": versions.GROUP, "level": "info",
                 "title": "Couldn't check the software versions", "why": str(e)[:200]}]


def api_netcheck_save(_body=None):
    """The last network check, saved to send: reports/netcheck-<robot>-<time>.json."""
    from . import link as L

    if not S.netcheck_last or S.netcheck_last.get("error"):
        return {"ok": False, "error": "Check the networks first."}
    team = L.team_from_project(S.project.path) if S.project else None
    path = netcheck.save(S.netcheck_last, S.project.name if S.project else "robot", team)
    # From the repository folder, as docs/NETWORK_CHECK.md gives it.
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if paths.FROZEN:   # installed (decision 263): the report is in the data folder, no repo to be relative to
        return {"ok": True, "path": path}
    return {"ok": True, "path": os.path.relpath(path, repo).replace(os.sep, "/")}


def api_numbers_sync(_body=None):
    """Decision 308: this laptop's robot numbers and the robot's, merged; each side gets what it lacks."""
    from . import robotnumbers

    if not S.project:
        return {"ok": False, "keeps": False, "message": "Pick the robot code first."}
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "keeps": False, "message": "Not connected to a robot."}
    with S.lock:
        try:
            return robotnumbers.sync(S.project, S.link)
        except ValueError as e:   # slothtune.json doesn't read as JSON now: said, nothing written
            return {"ok": False, "keeps": True, "message": str(e)}


def api_numbers(_query=None):
    """Decision 308: every robot number this laptop has, with where it came from and when, and
    whether the connected robot has the same."""
    from . import robotnumbers as RN

    if not S.project:
        return {"ok": False, "numbers": []}
    tune = S.project.data.get(RN.FILE) or {}
    mine, _ = RN.stamped(tune, RN._file_time(S.project), RN.now_iso())
    link = S.link if S.link and S.link.is_connected() else None
    where, text = RN.robot_side(link) if link else ("", "")
    robot = RN.parse(text)
    rows = []
    for key in sorted(set(mine) | set(robot)):
        a, b = mine.get(key), robot.get(key)
        n = a or b
        if (a or {}).get("value") is None and (b or {}).get("value") is None:
            continue
        rows.append({"key": key, "label": RN.label(key), "value": (a or {}).get("value"),
                     "source": RN.SOURCE_WORDS.get(n.get("source"), n.get("source")), "at": n.get("at"),
                     "robot": None if not where else ("same" if a and b and RN.fingerprint(a.get("value")) == RN.fingerprint(b.get("value"))
                                                      else "only here" if not b else "only on the robot" if not a else "differs")})
    return {"ok": True, "numbers": rows, "connected": bool(link), "keeps": bool(where), "where": where}


# ---------------------------------------------------------------------------- Utilities tab (decision 309)


def _util_teams(typed=None):
    """Every team this laptop knows of, the typed one first: where to look for the robot and radio."""
    from . import link as L

    out = [typed] if typed else []
    out += L.robot_teams(L.team_from_project(S.project.path) if S.project else None)
    return [t for t in dict.fromkeys(out) if t]


def _robot_enabled():
    """Why the robot controller mustn't be renamed or rebooted now, or None."""
    if not (S.link and S.link.is_connected()):
        return None
    try:
        mode = (S.link.live() or {}).get("mode") or ""
    except Exception:  # noqa: BLE001 - a robot without the live topics: not known to be enabled
        return None
    return f"The robot is {mode.lower()}: disable it first." if mode and mode.upper() not in ("DISABLED", "UNKNOWN") else None


def api_util_tools(query=None):
    from . import utilities as UT

    year = getattr(S.project, "year", None) if S.project else None
    return {"ok": True, "tools": UT.tools(year), "years": UT.installed_years()}


def api_util_launch(body):
    from . import utilities as UT

    return UT.launch(str((body or {}).get("name") or ""), getattr(S.project, "year", None) if S.project else None)


def api_util_teams(body):
    """Each place the team number is set, read now: the robot code, the Driver Station, the laptop's
    network, the robot controller (over SSH) and the radio (its /status)."""
    from . import link as L
    from . import utilities as UT

    body = body or {}
    typed = UT.valid_team(body.get("typed"))
    teams = _util_teams(typed)
    if body.get("only") == "radio":   # the firmware watch: the radio alone, every 10 s
        return {"ok": True, "radio": UT.find_radio(teams, str(body.get("radio_password") or ""))}
    host = UT.find_controller(teams)
    ctl = {"ok": False, "error": "No roboRIO answered over USB or at any known team's address."}
    if host:
        try:
            ctl = UT.controller_status(host)
        except Exception as e:  # noqa: BLE001 - an SSH that won't sign in: said, not raised
            ctl = {"ok": False, "host": host, "error": f"{host} answered but wouldn't sign in as admin ({e})."}
    radio = UT.find_radio(teams, str(body.get("radio_password") or ""))
    nets = L.network_teams()
    table = UT.team_numbers(project_team=L.team_from_project(S.project.path) if S.project else None,
                            ds=L.ds_team(), network=nets[0] if nets else None,
                            controller=ctl.get("team") if ctl.get("ok") else None,
                            radio=radio.get("team") if radio.get("ok") else None, typed=typed)
    return {"ok": True, "table": table, "controller": ctl, "radio": radio}


def api_util_controller(body):
    from . import utilities as UT

    body = body or {}
    action = str(body.get("action") or "")
    if action in ("team", "reboot", "web_on", "web_off"):
        why = _robot_enabled()
        if why:
            return {"ok": False, "error": why}
    host = str(body.get("host") or "")
    if host not in UT.controller_hosts(_util_teams(UT.valid_team(body.get("typed")))):
        return {"ok": False, "error": "Find the roboRIO first: Read them all."}
    try:
        return UT.controller_action(host, action, body.get("team"))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{host}: {e}"}


def api_util_logs(body):
    """Decision 462: the old logs on the roboRIO (riologs). ``action``: "list" reads its own log folder and
    changes nothing; "delete" deletes the old logs the rules allow (with ``uncopied``, the ones this
    laptop has no copy of too), on a disabled robot. The page names no file: the server decides."""
    from . import riologs
    from . import utilities as UT

    body = body or {}
    action = str(body.get("action") or "list")
    if action not in ("list", "delete"):
        return {"ok": False, "error": f"Unknown action {action!r}."}
    if action == "delete":
        why = _robot_enabled()
        if why:
            return {"ok": False, "error": why.replace("disable it first", "disable it first: its logs are deleted on a disabled robot")}
    if S.project and wpiyear.systemcore(_project_year(S.project)):
        # WPILib's own DataLogManager keeps room free there, and which files may go hasn't been seen on a real one.
        return {"ok": False, "error": "This robot's code is for a SystemCore: its logs are managed from its own page."}
    host = str(body.get("host") or "")
    if host not in UT.controller_hosts(_util_teams(UT.valid_team(body.get("typed")))):
        return {"ok": False, "error": "Find the roboRIO first: Read them all."}
    robot = S.project.name if S.project else None
    try:
        if action == "delete":
            return riologs.delete(host, robot, uncopied=bool(body.get("uncopied")))
        return riologs.look(host, robot)
    except Exception as e:  # noqa: BLE001 - said on the page, not raised
        return {"ok": False, "error": f"{host}: {e}"}


def _radio_host(body):
    from . import utilities as UT

    host = str((body or {}).get("host") or "")
    return host if host in UT.radio_hosts(_util_teams(UT.valid_team((body or {}).get("typed")))) else None


def api_util_radio(body):
    """Programs the radio. Its Wi-Fi keys and password pass through to it, and are never kept."""
    from . import utilities as UT

    body = body or {}
    host = _radio_host(body)
    if not host:
        return {"ok": False, "error": "Find the radio first: Read them all."}
    return UT.radio_configure(host, body.get("team"), body.get("mode"), str(body.get("suffix") or ""),
                              str(body.get("key6") or ""), str(body.get("key24") or ""), str(body.get("password") or ""))


def api_util_firmware(body):
    import base64

    from . import utilities as UT

    body = body or {}
    host = _radio_host(body)
    if not host:
        return {"ok": False, "error": "Find the radio first: Read them all."}
    try:
        data = base64.b64decode(str(body.get("data") or ""), validate=True)
    except ValueError:
        return {"ok": False, "error": "The file didn't arrive whole: pick it again."}
    return UT.radio_firmware(host, str(body.get("name") or "firmware"), data, str(body.get("checksum") or ""),
                             str(body.get("password") or ""))


# ---------------------------------------------------------------------------- After the match (decision 310)

_PULL = {"state": "idle"}      # the one pull from the robot at a time: state, file, done, total, result, error
_PULL_LOCK = threading.Lock()


def _postmatch_paths(source, folder, n):
    from . import postmatch as PM

    if source == "folder":
        return PM.local_logs(os.path.expanduser(folder or ""), n)
    return PM.local_logs(PM.cache_dir(S.project.name if S.project else None), n)


def _log_map():
    """The wiring map, with which CAN ID is which motor for REV's own logs (decision 393)."""
    m = S.wiring_map()
    if not m:
        return m
    ids = {d["can_id"]: d["name"] for d in wiring.discover(S.project) if d.get("kind") == "controller" and d.get("can_id") is not None}
    from . import ownchecks, pathends
    return dict(m, canIds=ids, ownChecks=ownchecks.of(S.project.tune),                                      # decision 570
                tagOffsets=_tag_offsets(), pathEnds=pathends.table(S.project),       # decision 568
                autoStarts=pathends.starts(S.project))                                                          # decision 569


def _tag_offsets():
    """Decision 396: how far the robot's own surveyed layout already moves each tag, so After the match doesn't
    name a tag the robot knows about. Empty without one."""
    from . import tagcheck

    try:
        mine = fieldframe.load_layout(_layout_path())
        L = _field_layout(S.project)
        if not L:
            return {}
        return tagcheck.offsets({int(t["ID"]): fieldsurvey._pose_from_json(t["pose"]) for t in mine["tags"]},
                                fieldsurvey.official(key=L["key"])["tags"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def api_postmatch(query=None):
    """The last ``n`` matches read for what needs fixing: from the logs pulled off this robot, or from
    a folder on this laptop (a USB stick, AdvantageScope's downloads)."""
    from . import postmatch as PM

    q = query or {}
    source = "folder" if q.get("source") == "folder" else "robot"
    try:
        n = max(1, min(12, int(q.get("n") or PM.NEWEST)))
    except ValueError:
        n = PM.NEWEST
    folder = q.get("folder") or ""
    noun = "log" if q.get("noun") == "log" else "match"   # Troubleshoot's From the logs says "log"
    if source == "folder" and not os.path.isdir(os.path.expanduser(folder)):
        return {"ok": False, "error": "Not a folder: " + folder}
    paths = _postmatch_paths(source, folder, n)
    # ledger: each match's battery measurement also goes to the battery history (decision 421).
    if paths:
        rep = PM.report(paths, _log_map(), noun=noun, ledger=True)
    else:
        # Decision 459: a robot with no match logs here still has the Driver Station's own sessions.
        from . import link as LK
        team = LK.team_from_project(S.project.path) if S.project else None
        rep = (PM.ds_only(team, n, wiring_map=_log_map()) if source == "robot" and noun == "match" else None) \
            or {"ok": True, "matches": [], "issues": [], "clean": [], "cant_see": [], "unreadable": []}
    _frame_table(rep, paths)
    rep.update(source=source, folder=folder if source == "folder" else PM.cache_dir(S.project.name if S.project else None),
               n=n, robot=S.project.name if S.project else None, pull=dict(_PULL))
    return rep


def _own_paths(q):
    """The logs After the match is showing, newest last, as its page asked for them; or what is wrong."""
    from . import postmatch as PM
    source, folder = ("folder" if q.get("source") == "folder" else "robot"), str(q.get("folder") or "")
    if source == "folder" and not os.path.isdir(os.path.expanduser(folder)):
        return [], "Not a folder: " + folder
    try:
        n = max(1, min(12, int(q.get("n") or PM.NEWEST)))
    except (TypeError, ValueError):
        n = PM.NEWEST
    paths = sorted(_postmatch_paths(source, folder, n), key=os.path.getmtime)
    return paths, None if paths else "No match log on this laptop yet: a check picks what to watch from one."


def api_firstday(query=None):
    """Decision 622: the first day back, check by check, with what was found on this robot (firstday.py)."""
    from . import firstday
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    v = firstday.view(S.project.name)
    return dict(v, ok=True) if v["groups"] else {"ok": False, "error": "docs/ROBOT_DAY.md has no first day back in it."}


def api_firstday_set(body):
    from . import firstday
    b = body if isinstance(body, dict) else {}
    wrong = firstday.add(b.get("id"), S.project.name if S.project else None, b.get("result"), b.get("note"))
    return {"ok": False, "error": wrong} if wrong else api_firstday()


def api_firstday_report(query=None):
    from . import firstday
    return {"ok": True, "text": firstday.report()}


def api_ownchecks(query=None):
    """Decision 570: this robot's own checks, and what its newest log has to watch (ownchecks.py)."""
    from . import ownchecks as OC, postmatch as PM
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    S.reload_project()
    checks = OC.of(S.project.tune)
    out = {"ok": True, "robot": S.project.name, "checks": [dict(c, words=OC.words(c)) for c in checks], "names": [], "when": OC.WHEN}
    paths, why = _own_paths(query or {})
    if why:
        return dict(out, why=why)
    try:
        return dict(out, names=OC.names(paths[-1]), log=PM.label({}, os.path.getmtime(paths[-1])))
    except Exception as e:  # noqa: BLE001 - said on the page, not raised
        _trace()
        return dict(out, why=f"{os.path.basename(paths[-1])}: {e}")


def api_ownchecks_try(body):
    """One check as typed: what is wrong with it, or what it finds in each of the last logs. Saves nothing."""
    from . import ownchecks as OC, postmatch as PM
    b = body if isinstance(body, dict) else {}
    c, errors = OC.clean(b.get("check"))
    if errors:
        return {"ok": False, "error": " ".join(errors)}
    paths, why = _own_paths(b)
    rows = []
    for p in reversed(paths):
        try:
            got = OC.run(p, [c], PM.READS)[c["id"]]
        except Exception as e:  # noqa: BLE001 - one unreadable log never hides the rest
            _trace()
            got = {"has": False, "count": 0, "events": [], "error": str(e)}
        rows.append(dict(got, label=PM.label({}, os.path.getmtime(p)), events=got["events"][:3]))
    return {"ok": True, "check": c, "words": OC.words(c), "logs": rows, "why": why}


def api_postmatch_season(query=None):
    """Decision 419, the season: every match log kept for this robot (or in the folder picked), from
    their kept reads: each trouble's trend across all of them, and each number that slid (season.py).
    ``pending`` says how many logs are still to read: the page asks again until there are none."""
    from . import postmatch as PM
    from . import season as SE

    q = query or {}
    source = "folder" if q.get("source") == "folder" else "robot"
    folder = os.path.expanduser(q.get("folder") or "") if source == "folder" else PM.cache_dir(S.project.name if S.project else None)
    if source == "folder" and not os.path.isdir(folder):
        return {"ok": False, "error": "Not a folder: " + (q.get("folder") or "")}
    paths, found = SE.all_logs(folder)
    rep = SE.report(paths, _log_map() if paths else None, found=found, ledger=True)
    rep.update(source=source, folder=folder, robot=S.project.name if S.project else None)
    return rep


def api_postmatch_activity(query=None):
    """Decision 440, the timeline: one match log (``file``, one of the last ``n`` that
    :func:`api_postmatch` reads; without it the newest) as what the robot was doing - the commands
    running, the motors working, the buttons held - with its errors and warnings on the same clock
    (activity.py). Kept beside After the match's reads, so a second look is instant."""
    from . import activity as AV
    from . import postmatch as PM

    q = query or {}
    source = "folder" if q.get("source") == "folder" else "robot"
    try:
        n = max(1, min(12, int(q.get("n") or PM.NEWEST)))
    except ValueError:
        n = PM.NEWEST
    folder = q.get("folder") or ""
    if source == "folder" and not os.path.isdir(os.path.expanduser(folder)):
        return {"ok": False, "error": "Not a folder: " + folder}
    paths = _postmatch_paths(source, folder, n)
    if not paths:
        return (_ds_activity(str(q.get("file") or ""), n) if source == "robot" else None) \
            or {"ok": False, "error": "No logs to read yet."}
    want = os.path.basename(str(q.get("file") or ""))
    path = next((p for p in paths if os.path.basename(p) == want), None) if want else max(paths, key=os.path.getmtime)
    if not path:
        return {"ok": False, "error": "That log is not one of the last " + str(n) + "."}
    try:
        out = AV.read_file(path, _log_map(), PM.READS)
    except Exception as e:  # noqa: BLE001 - said on the page, not raised
        _trace()
        return {"ok": False, "error": f"{os.path.basename(path)}: {e}"}
    return dict(out, name=os.path.basename(path), label=PM.label({}, os.path.getmtime(path)))


def api_postmatch_steps(_query=None):
    """Decision 565: the steps of the last auto in the newest match log that has one (three logs at most: a
    first look at each takes a few seconds)."""
    from . import activity as AV
    from . import pathends
    from . import postmatch as PM

    paths = sorted(_postmatch_paths("robot", "", PM.NEWEST), key=os.path.getmtime, reverse=True)
    if not paths:
        return {"ok": False, "error": "No match log from this robot on this laptop yet. From the logs copies them."}
    for path in paths[:3]:
        try:
            got = AV.auto_steps(AV.read_file(path, _log_map(), PM.READS))
        except Exception:  # noqa: BLE001 - the next log may read
            _trace()
            continue
        if got:
            if S.project:
                # Decision 567: how far from its end each path stopped.
                got = pathends.gaps(got, pathends.table(S.project), os.path.getmtime(path))
            return dict(got, ok=True, name=os.path.basename(path), label=PM.label({}, os.path.getmtime(path)))
    return {"ok": False, "error": "The newest logs have no auto with a command in it."}


def _ds_activity(want, n):
    """Decision 473: the timeline of a Driver Station session, for a robot with no match log on this
    laptop: the session named ``want`` (one of the ``n`` After the match lists), or the newest. None
    when no session is this robot's."""
    from . import activity as AV
    from . import link as LK
    from . import postmatch as PM

    team = LK.team_from_project(S.project.path) if S.project else None
    sessions = PM.ds_paths(team, n)
    if not sessions:
        return None
    pick = next((x for x in sessions if x[0] == want), None) if want else sessions[-1]
    if not pick:
        return {"ok": False, "error": "That session is not one of the last " + str(n) + "."}
    name, label, dsl, dse = pick
    try:
        out = AV.read_ds_file(dsl, dse, PM.READS)
    except Exception as e:  # noqa: BLE001 - said on the page, not raised
        _trace()
        return {"ok": False, "error": f"{name}: {e}"}
    return dict(out, name=name, label=label)


def _offfield_robot():
    """The robot's side of the off-the-field check: ``(connected, library, live, flags, alerts, radio,
    guard)`` as it is now; not connected when it went away between two reads."""
    if not (S.link and S.link.is_connected()):
        return False, True, None, (), (), None, None
    try:
        library = not standardnt.is_readonly(S.link)
        live = S.link.live()
        live["heard"] = _can_heard(live)                    # decisions 428, 429
        live["simulated"] = S.target == "sim"
        return (True, library, live, list(S.flags), S.link.alerts(), S.link.radio(),
                {"brownout": S.link.brownout()})
    except Exception:  # noqa: BLE001
        _trace()
        return False, True, None, (), (), None, None


def _offfield_log(robot):
    """The log's side: After the match's read of this robot's newest log on this laptop, with the
    timeline's read of the same file; ``{"error"}`` when it couldn't be read, None without one."""
    from . import activity as AV
    from . import postmatch as PM

    paths = PM.local_logs(PM.cache_dir(robot), 1) if robot else []
    if not paths:
        return None
    p, wmap = paths[0], _log_map()
    try:
        rep = PM.report([p], wmap, noun="match")
        if not rep.get("matches"):
            raise ValueError((rep.get("unreadable") or ["couldn't be read"])[0].split(": ", 1)[-1])
        m = rep["matches"][0]
        try:
            act = AV.read_file(p, wmap, PM.READS)
        except Exception:  # noqa: BLE001 - the list still stands without what the robot was doing
            _trace()
            act = None
        return {"name": m["name"], "label": m["label"], "age_s": max(0.0, time.time() - m["mtime"]),
                "simulated": bool(m.get("simulated")), "issues": rep.get("issues"), "clean": rep.get("clean"),
                # One log here, where After the match words it for several.
                "cant": [c.replace("these matches don't have", "this log doesn't have") for c in rep.get("cant_see") or []
                         if not c.startswith("What only eyes and hands find")],
                "activity": act}
    except Exception as e:  # noqa: BLE001 - said on the page, not raised
        _trace()
        return {"error": f"{os.path.basename(p)}: {e}"}


def api_offfield(query=None):
    """Decision 439, just off the field: with the robot still on, what it counted since it was switched
    on and what it shows now, and (``log`` not "0") After the match's read of its newest log with the
    timeline's read of the same file, as one list of what to fix or look at (offfield.py). The page
    starts the log copy itself (/api/postmatch/pull) and asks again when it is done; while a copy is
    running the log is left alone. Nothing is written but the reads After the match keeps anyway."""
    from . import offfield as OF

    connected, library, live, flags, alerts, radio, guard = _offfield_robot()
    robot = S.project.name if S.project else None
    read = (query or {}).get("log") != "0" and _PULL.get("state") not in ("finding", "pulling")
    wmap = (S.wiring_map() if S.project else None) or {}
    out = OF.report(live, flags, alerts, radio, guard, _offfield_log(robot) if read else None, connected, library,
                    [b.get("chain") or [] for b in wmap.get("buses") or []], wmap.get("pdhPorts"), wmap)
    if not read:      # not looked for yet: nothing to say about it, either way
        out["cant"] = [c for c in out["cant"] if not c.startswith("What the match's log says")]
    out.update(robot=robot, pull=dict(_PULL), log_read=bool(read), mode=(live or {}).get("mode") if connected else None,
               when=time.strftime("%I:%M %p").lstrip("0"))
    return out


def _frame_table(rep, paths, read=None):
    """Decision 427: every SPARK's missing frames as a table, on each issue that came from them, for the
    log check screen. The matches were just read, so this takes their kept reads (``read``: one match's
    read by its path, postmatch.read_match unless a test gives its own)."""
    from . import framegaps, postmatch as PM

    mine = [x for x in rep.get("issues") or [] if str(x.get("kind") or "").startswith("bq:frame_")]
    if not mine:
        return
    wmap, reads = _log_map(), []
    for p in paths:
        try:
            reads.append((read or (lambda f: PM.read_match(f, wmap)))(p)["bq"])
        except Exception:  # noqa: BLE001 - the report already says which logs couldn't be read
            continue
    table = framegaps.table(reads, wmap)
    for x in mine:
        x["table"] = table


def api_postmatch_autos(query=None):
    """Decision 322, Compare autos: the auto path of each of the last ``n`` matches (as
    :func:`api_postmatch` reads them), and where the picked ones split. ``pick``: the match files to
    compare, joined by "|"; without it, the newest match's auto and every other that ran it."""
    from . import postmatch as PM

    q = query or {}
    source = "folder" if q.get("source") == "folder" else "robot"
    try:
        n = max(1, min(12, int(q.get("n") or PM.NEWEST)))
    except ValueError:
        n = PM.NEWEST
    folder = q.get("folder") or ""
    if source == "folder" and not os.path.isdir(os.path.expanduser(folder)):
        return {"ok": False, "error": "Not a folder: " + folder}
    pick = q.get("pick")
    pick = None if pick is None else [x for x in str(pick).split("|") if x]
    paths = _postmatch_paths(source, folder, n)
    return PM.compare_autos(paths, pick, _log_map())


def _pull_run(host, dest, n, c=None):
    from . import postmatch as PM

    def progress(name, done, total):
        _PULL.update(state="pulling", file=name, done=done, total=total)
    try:
        r = PM.pull(host, dest, n, progress=progress, c=c)
        _PULL.update(state="done", result=r, file=None)
    except Exception as e:  # noqa: BLE001 - said on the page, not raised
        _PULL.update(state="error", error=f"{host}: {e}", file=None)


def api_postmatch_pull(body):
    """Starts copying the robot's newest logs to this laptop (the robot disabled), or says why not."""
    from . import postmatch as PM
    from . import utilities as UT

    body = body or {}
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    why = _robot_enabled()
    if why:
        return {"ok": False, "error": why.replace("disable it first", "disable it first: logs come off a disabled robot")}
    with _PULL_LOCK:
        if _PULL.get("state") in ("finding", "pulling"):
            return {"ok": True, "pull": dict(_PULL)}
        _PULL.clear()
        _PULL.update(state="finding")
    c = CT.of(S.project)
    host = CT.find(_util_teams(UT.valid_team(body.get("typed"))), c)
    if not host:
        _PULL.update(state="error", error=CT.nobody())
        return {"ok": False, "error": _PULL["error"], "pull": dict(_PULL)}
    try:
        n = max(1, min(12, int(body.get("n") or PM.NEWEST)))
    except ValueError:
        n = PM.NEWEST
    _PULL.update(state="pulling", host=host)
    threading.Thread(target=_pull_run, args=(host, PM.cache_dir(S.project.name), n, c), name="postmatch-pull",
                     daemon=True).start()
    return {"ok": True, "pull": dict(_PULL)}


def api_postmatch_pull_state(_query=None):
    return {"ok": True, "pull": dict(_PULL)}


def api_disconnect(_):
    S.disconnect()
    return {"ok": True}


def _project_year(project):
    """The project's WPILib year as a number (``projectYear`` "2026" or "2027_alpha7"), or None."""
    m = re.match(r"\s*(\d{4})", str(getattr(project, "year", None) or ""))
    return int(m.group(1)) if m else None


def brownout_setting(project):
    """Decision 341: slothtune.json's ``brownoutGuard`` over the robot library's defaults, as the robot
    reads it at startup (a value of the wrong type keeps its default, as there)."""
    out = {k: (list(v) if isinstance(v, list) else v) for k, v in C.BROWNOUT_DEFAULTS.items()}
    tune = (project.data.get("slothtune.json") or {}) if project else {}
    saved = tune.get("brownoutGuard") if isinstance(tune, dict) else None
    for k, v in (saved.items() if isinstance(saved, dict) else ()):
        d = out.get(k)
        if k in out and (type(v) is type(d) or (isinstance(d, (int, float)) and not isinstance(d, bool)
                                                and isinstance(v, (int, float)) and not isinstance(v, bool))):
            out[k] = v
    return out


def api_state(_):
    from . import link as L
    S.last_poll = time.monotonic()
    try:
        S.look_again()
    except (OSError, ValueError, KeyError):
        pass
    try:
        S.refit()
    except Exception:  # noqa: BLE001 - the state is still worth sending
        _trace()
    st = {"connected": S.link is not None and S.link.is_connected(), "target": S.target,
          "project": S.project.name if S.project else None, "test": S.test_state,
          "last_run": S.last_run, "connect_error": S.connect_error, "where_asked": S.where_asked,
          "where_kept": S.where_kept,
          # Decision 538: the robot dropped and this is still trying; and each time it connected afresh.
          "lost": bool(S.relinking or (S.link is not None and not S.link.is_connected())), "relinking": S.relinking, "waiting": S.waiting,
          "relinked": S.relinked,
          # Decision 160: Tune's "Run on" names the robot it runs on ("Robot 1745"), from the project.
          "team": L.team_from_project(S.project.path) if S.project else None,
          # Decision 759: the team whose addresses the page writes out (the status lights' access point): the
          # number typed at the top while that robot is wanted, else the project's, as the checks use (746).
          "robot_team": _robot_team(),
          # The FRC year the project is written for ("2027_alpha7" is 2027): the words that changed
          # between years follow it (2027's Driver Station says Utility where 2026's says Test).
          "year": _project_year(S.project)}
    st["brownout_setting"] = brownout_setting(S.project)
    st["bad_file"] = badfile.view(S.bad_file) if S.bad_file else None    # decision 582
    st["aside"] = keep.ASIDE[-5:]                                        # decision 583
    st.update(motor_kinds=C.MOTOR_KINDS, max_override_s=C.MAX_OVERRIDE_S,
              readonly=standardnt.is_readonly(S.link), readonly_why=standardnt.why(S.link))
    # Decision 487: a link made read-only while the robot code was still starting says when the library is there.
    st["library_now"] = st["readonly_why"] == standardnt.READ_ONLY_NOW
    # Decision 187 (Stuart 12-04): the current limits the robot's files set, and the steering goals for
    # the ramp it runs, so the Tuning page can say what it is tuning against.
    try:
        st["limits"] = S.limits()
    except (TypeError, ValueError, AttributeError):   # a project file without numbers: say nothing
        st["limits"] = {}
    if S.link:
        _note_first()
        st.update(robot=S.link.robot_info(), environment=S.link.environment(),
                  status=S.link.status(), gains=S.link.gains(), laptops=S.link.laptops())
    from . import advisor
    ramp = (st.get("gains") or {}).get("Steer/RampS") if isinstance(st.get("gains"), dict) else None
    st["steer_goals"] = advisor.steer_targets(ramp if isinstance(ramp, (int, float)) else 0.0)
    # Decision 220: the commit this Sloth Tune runs, and whether it is the newest (buildinfo.py).
    from . import buildinfo
    st["build"] = buildinfo.info()
    # Decision 264: the installed app's version, and whether GitHub has a newer one (updater.py).
    from . import updater
    st["update"] = updater.info()
    return st


def _test_under_way():
    """Whether anything is moving the robot: a test, the auto-tuner or a mechanism's auto-tune."""
    for t in (S.autotune, S.sys_autotune):
        if t and getattr(t, "state", None) in ("running", "paused"):
            return True
    try:
        return bool(S.link) and S.link.status().get("state") in ("RUNNING", "WAITING")
    except Exception:  # noqa: BLE001 - no answer from the robot is no test
        return False


def api_quit(_):
    """Decision 263: the installed app ends from its page (a Mac app has no window to close). Not
    during a test."""
    if _test_under_way():
        return {"ok": False, "error": "A test is running: stop it first."}
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return {"ok": True}


def api_update_start(_):
    """Decision 264: download, check and run the newer version; this Sloth Tune ends once it is running.
    Never during a test: the update restarts the app, and a running test would lose its page."""
    from . import updater
    if _test_under_way():
        return {"ok": False, "error": "A test is running: update once it ends."}
    err = updater.start(lambda: os._exit(0))
    return {"ok": not err, "error": err, "update": updater.info()}


_LISTENING = []   # the servers main() opened, closed before a restart hands the port on


def restart_command(argv=None, executable=None):
    """The command that starts this Sloth Tune again: the same Python and arguments, without opening a
    second browser tab (the page already open reloads itself)."""
    argv = list(sys.argv if argv is None else argv)
    if "--no-browser" not in argv:
        argv.append("--no-browser")
    return [executable or sys.executable, *argv]


def _restart():
    """Closes the port, starts the new Sloth Tune in this window (it waits for the port), and ends this one."""
    try:
        S.disconnect()
    except Exception:  # noqa: BLE001 - restarting anyway
        pass
    for srv in _LISTENING:
        try:
            srv.server_close()
        except OSError:
            pass
    env = dict(os.environ, SLOTHTUNE_RESTARTED="1")
    subprocess.Popen(restart_command(), cwd=os.getcwd(), env=env)
    os._exit(0)


def api_restart(body):
    """Stuart 12-10: the header's "Restart to update" restarts Sloth Tune on the files on disk, and with
    ``pull`` first brings this checkout up to GitHub's main (a fast-forward only). Not during a test, and
    not in the installed app (its Update does both)."""
    from . import buildinfo, updater
    if updater.VERSION is not None or paths.FROZEN:
        return {"ok": False, "error": "The installed app updates with its Update button."}
    if _test_under_way():
        return {"ok": False, "error": "A test is running: restart once it ends."}
    if body.get("pull"):
        err = buildinfo.pull_main()
        if err:
            return {"ok": False, "error": err}
    threading.Timer(0.5, _restart).start()
    return {"ok": True}


def live_tuner():
    """The robot's running auto-tune (the drive train's or a mechanism's), or None."""
    for t in (S.autotune, S.sys_autotune):
        if t is not None and getattr(t, "target", "robot") == "robot" and t.state in ("running", "paused"):
            return {"state": t.state, "message": t.message}
    return None


def _keeps_records():
    """False in the test suite and in a scratch copy started for a check (they set SLOTHTUNE_UXLOG=0):
    neither may write into a person's own records."""
    return os.environ.get("SLOTHTUNE_UXLOG") != "0"


def _flags_kept(live=None):
    """Decision 424: keeps what the live watch flags, and returns what the record says of each flag on
    this robot (``{"rule|module": {"word", "label", "text"}}``). The simulator's flags are not kept. The
    record is read again only when a line was written."""
    from . import flaglog
    try:
        robot = (S.link.robot_info() or {}).get("name") or (S.project.name if S.project else None)
        env = S.link.environment().get("active")
        if not robot or env == "SIM" or not _keeps_records():
            return {}
        S.flaglog.update(S.flags, robot, S.link.get("int", C.BOOT_ID) or None, env,
                         (live or {}).get("mode") not in ("DISABLED", "ESTOP", "UNKNOWN", None))
        mark = (robot, S.flaglog.changed, time.strftime("%Y%m%d"))
        if S.flag_seen[0] != mark:
            S.flag_seen = (mark, flaglog.flag_history(flaglog.read(S.flaglog.path), robot))
        return {k: {"word": v["word"], "label": v["label"], "text": v["text"]} for k, v in S.flag_seen[1].items()
                if v["label"] and len(v["days"]) >= 2}
    except Exception:  # noqa: BLE001 - the record never costs the live view
        _trace()
        return {}


def api_trouble_outcome(body):
    """Decision 424: keeps what a Troubleshoot walk-through found: the check that failed, or all clear."""
    from . import flaglog
    sid = diagnose.MERGED.get(str(body.get("symptom") or ""), str(body.get("symptom") or ""))
    sym = diagnose.BY_ID.get(sid)
    if not sym:
        return {"ok": False, "error": "No such problem."}
    i = body.get("check")
    checks = sym.get("checks") or []
    q = checks[i].get("q") if isinstance(i, int) and 0 <= i < len(checks) else None
    if not _keeps_records():
        return {"ok": True, "kept": False}
    kept = flaglog.add_outcome(S.project.name if S.project else None, sid, str(body.get("outcome") or ""),
                               check=i if isinstance(i, int) else None, title=q)
    return {"ok": True, "kept": kept}


# ---- Decision 464: the case file of the problem being worked in Troubleshoot ----------------------
_GONE = object()


def _keeps_cases():
    """The case file follows the other records: off in the test suite and in a check's scratch copy."""
    return _keeps_records()


def _case_live():
    """The case being worked, or None. It stops collecting once nobody has touched it for an hour, and
    when another robot's files are opened."""
    from . import caselog
    c = S.case
    if not c:
        return None
    if (not _keeps_cases() or time.time() - c["touched"] > caselog.IDLE_S
            or c["robot"] != (S.project.name if S.project else None)):
        S.case = None
        return None
    return c


def _case_add(kind, only=None, **fields):
    """Adds what just happened to the case being worked (True when it was). It never costs the thing it
    records. ``only`` (decision 752): the id of the case it was checked against; with another case the
    open one by now, nothing is written."""
    from . import caselog
    try:
        c = _case_live()
        if not c or (only is not None and c["id"] != only):
            return False
        if fields.get("diff"):
            fields["diff"] = str(fields["diff"])[:caselog.DIFF_MAX]
        caselog.add(c["id"], kind, **fields)
        c["touched"] = time.time()
        return True
    except Exception:  # noqa: BLE001 - the record never costs the work
        _trace()
        return False


def _boot_now():
    """Decision 761: the number the robot code picked when it started (a new one at every start, so at
    every deploy), or None: no robot connected, or one without Sloth Tune's library."""
    try:
        return (S.link.get("int", C.BOOT_ID) or None) if (S.link is not None and S.link.is_connected()) else None
    except Exception:  # noqa: BLE001 - the record never costs the work
        return None


def _case_gains(why=None):
    """The gains the robot runs now against the case's last look at them: what changed is one entry,
    whoever changed it (a slider, an auto-tune, a restart that went back to the saved values)."""
    try:
        c = _case_live()
        if not c or not (S.link and S.link.is_connected()) or standardnt.is_readonly(S.link):
            return
        now = {k: v for k, v in S.link.gains().items() if isinstance(v, (int, float)) and math.isfinite(v)}
        boot = S.link.get("int", C.BOOT_ID) or None
        was, was_boot = c.get("gains"), c.get("boot")
        if not now:
            return
        c["gains"], c["boot"] = now, boot
        if not was:
            return
        ch = [{"key": k, "old": was[k], "new": v} for k, v in now.items()
              if k in was and abs(v - was[k]) > 1e-9 * max(1.0, abs(v), abs(was[k]))]
        if ch:
            if boot and was_boot and boot != was_boot:
                why = "The robot code restarted: it runs the saved values again."
            _case_add("gains", changes=ch[:60], n=len(ch), why=why)
    except Exception:  # noqa: BLE001 - the record never costs the work
        _trace()


def _case_run(test, file, res, rep):
    """A test run while a case is open goes on its record: the saved run, and what it found."""
    try:
        if not _case_live():
            return
        _case_gains()
        rep = rep or {}
        found = [str(f.get("title") or "")[:120] for f in rep.get("findings") or [] if f.get("level") in ("error", "warn")][:4]
        _case_add("run", test=test, file=file, outcome=getattr(res, "outcome", None),
                  said=str(rep.get("summary") or getattr(res, "message", "") or "")[:240], found=found or None)
    except Exception:  # noqa: BLE001 - the record never costs a run
        _trace()


def _leaf_changes(old, new, path=()):
    """Every value that differs between two parsed files: ``[(path, old, new)]``. A key on one side only
    has ``_GONE`` on the other; a list counts as one value."""
    if isinstance(old, dict) and isinstance(new, dict):
        out = []
        for k in list(old) + [k for k in new if k not in old]:
            out += _leaf_changes(old.get(k, _GONE), new.get(k, _GONE), path + (k,))
        return out
    return [] if old == new else [(path, old, new)]


def _case_before(edits):
    """What a save is about to change, value by value (``[{"file", "path", "old", "new"}]``), so the case
    can put it back. None with no case open, or when the files don't read."""
    try:
        if not _case_live():
            return None
        out = []
        for rel, (old, new) in S.project.preview(edits).items():
            for path, a, b in _leaf_changes(json.loads(old), json.loads(new)):
                if b is _GONE:
                    continue
                row = {"file": rel, "path": list(path), "new": b}
                if a is not _GONE:
                    row["old"] = a
                out.append(row)
        return out
    except Exception:  # noqa: BLE001 - the record never costs a save
        _trace()
        return None


def _case_snapshot():
    """What was true when a case opened: connected or not, where the robot is, the battery, and what the
    live watch was flagging."""
    out = {"connected": bool(S.link and S.link.is_connected())}
    try:
        if out["connected"]:
            out["env"] = S.link.environment().get("active")
            v = S.link.get("double", C.LIVE_BUS_VOLTS)
            if isinstance(v, (int, float)) and math.isfinite(v):
                out["battery"] = round(v, 2)
        if S.flags:
            out["flags"] = [" ".join(x for x in (f.get("module"), str(f.get("text") or f.get("rule") or "")[:120]) if x)
                            for f in S.flags][:8]
    except Exception:  # noqa: BLE001
        _trace()
    return out


def _case_view(c):
    """A case for the page: its summary, and its entries with a tune's many runs as one line."""
    from . import caselog
    if not c:
        return None
    v = caselog.summary(c)
    v["entries"] = caselog.merged(c["entries"])
    v["active"] = bool(S.case and S.case["id"] == c["id"])
    return v


def _case_tool_answers(c, ev):
    """What the tool's evidence says today goes on the record: a check it now finds not fine, and one it
    found not fine before that it no longer does."""
    from . import caselog
    n = 0
    for i, k in enumerate(ev.get("checks") or []):
        was = (c.get("answers") or {}).get(i)
        tool_no = bool(was and was["a"] == "no" and was["by"] == "tool" and was["short"] == caselog.short_of(k))
        # Decision 472: a person said this finding is not the cause here. It is not found again.
        over = bool(was and was.get("over") and was["short"] == caselog.short_of(k))
        if k.get("auto_answer") == "no" and not tool_no and not over:
            # Decision 761: with the robot code's start number, so the page can say it is still the same code.
            n += caselog.add(c["id"], "answer", check=i, short=caselog.short_of(k), a="no", by="tool",
                             said="; ".join(str(x) for x in k.get("evidence") or [])[:300] or None, boot=_boot_now())
        elif k.get("auto_answer") != "no" and tool_no:
            n += caselog.add(c["id"], "answer", check=i, short=caselog.short_of(k), by="tool")
    return n


def _case_deploy_asks(c, ev):
    """Decision 672: a deploy from this page that stopped at a step, after a person called that step's check
    fine, asks the check again: the answer is older than what the deploy found. One answered since the deploy
    ended stays (the code may have been fixed). Returns the checks it asked again."""
    from . import caselog
    job = _DEPLOY["job"].view() if _DEPLOY["job"] is not None else {}
    ended = job.get("ended")
    if ev.get("id") != "wont_deploy" or not ended or job.get("running"):
        return []
    asked = []
    for i, k in enumerate(ev.get("checks") or []):
        was = (c.get("answers") or {}).get(i)
        if (k.get("suggest") == "no" and k.get("suggest_by") == "deploy" and was and was["a"] == "yes" and was["by"] == "you"
                and was["short"] == caselog.short_of(k) and was["t"] < ended
                and caselog.add(c["id"], "answer", check=i, short=caselog.short_of(k), why="deploy")):
            asked.append(i)
    return asked


def api_trouble_case(body):
    """Decision 464: the case file of the problem open in Troubleshoot. ``action``:

    - ``open`` (symptom): the problem's checks with their evidence, as /api/diagnose gives them, and its
      case: the one left open, with its answers, or a new one. ``recheck`` is the same, asked again.
      ``log`` (check, said): what After the match saw, when it was opened from there (decision 505).
    - ``answer`` (check, a): a person's Yes or No; with no ``a`` the check is asked again (``after``: and
      every check behind it; ``why``: "fixed" after a fix).
    - ``note`` (text); ``close`` (result: fixed or not_fixed, text); ``reopen`` (id); ``leave``.
      ``answer``, ``note``, ``pickup`` and ``close`` may name their problem (``symptom``): with another
      problem's case the open one they are refused with NO_CASE (decision 715).
    - ``pickup`` (how: carry or start): a case last worked hours or days ago (``picked_up`` in what
      ``open`` answers) is carried on, or started over with every answer asked again (decision 676).
    """
    from . import caselog
    action = str(body.get("action") or "")
    robot = S.project.name if S.project else None
    if action in ("open", "recheck"):
        sid = diagnose.MERGED.get(str(body.get("symptom") or ""), str(body.get("symptom") or ""))
        if sid not in diagnose.BY_ID:
            return {"ok": False, "error": "No such problem."}
        ev = api_diagnose(sid)
        none = {"ok": True, "ev": ev, "case": None, "restored": [], "resumed": False}

        def bound(reply):
            # Decision 652: what the walk a person is in has found is on the page already; "This
            # problem before" is what was found before its case was opened.
            if S.case_since and S.case_since[0] == sid and ev.get("before"):
                try:
                    from . import flaglog
                    ev["before"] = flaglog.outcomes_for(robot, ev.get("id") or sid, before=S.case_since[1])
                except Exception:  # noqa: BLE001 - the unbounded line is still true
                    _trace()
            return reply
        if action == "recheck" and (S.case.get("symptom") not in (None, sid) if S.case else S.case_left == sid):
            # Asked again by a page that has since left this problem, for another or for the list: its
            # answer can land second. Today's evidence, and the open case (or none) stays as it is.
            return dict(none, stale=True)
        if action == "open":
            S.case_since = None
        log = body.get("log") if isinstance(body.get("log"), dict) else None
        if not (_keeps_cases() and robot):
            S.case = None
            diagnose.from_log(ev, log)
            return none
        # Only opening the problem starts a case: asked again after its case was closed, none is made.
        c, resumed = caselog.open_case(robot, sid, ev.get("title"), _case_snapshot(), create=action == "open")
        if not c:
            return bound(none)
        # Decision 676: a case last worked hours or days ago is not carried on without a word: the page asks.
        left = caselog.last_worked(c) if (resumed and action == "open") else None
        S.case_left = None
        S.case_since = (sid, c["opened"])
        mine = S.case if S.case and S.case["id"] == c["id"] else {}
        S.case = {"id": c["id"], "robot": robot, "symptom": sid, "touched": time.time(), "gains": mine.get("gains"),
                  "boot": mine.get("boot"), "log": log or mine.get("log"), "log_at": time.time() if log else mine.get("log_at"),
                  "since": mine.get("since") or time.time()}
        diagnose.from_log(ev, S.case["log"], _log_before(c, S.case["log_at"]))     # decision 692
        _case_gains()
        # Decision 468: a run made for this case suggests the answer of the check that asked for it.
        diagnose.runs_before_fix(ev, _fixed_at(c))      # decision 689: a run from before a fix is no answer for it
        diagnose.fresh_runs(ev, {e.get("file") for e in c["entries"] if e.get("kind") == "run" and e.get("file")})
        told = _case_tool_answers(c, ev)
        asked = _case_deploy_asks(c, ev)
        if told or asked:
            c = caselog.case(c["id"])
        return bound({"ok": True, "ev": ev, "case": _case_view(c), "restored": caselog.answers_for(c, ev.get("checks") or []),
                      "resumed": resumed, **({"asked_again": asked} if asked else {}),
                      **({"picked_up": {"t": left}} if left and time.time() - left > caselog.PICKUP_HOURS * 3600.0 else {})})
    if action == "leave":
        S.case_left = S.case.get("symptom") if S.case else S.case_left
        S.case = None
        S.case_since = None
        return {"ok": True}
    if action == "reopen":
        c = caselog.case(str(body.get("id") or ""))
        if not c or c["robot"] != robot or not _keeps_cases():
            return {"ok": False, "error": "That case isn't in this robot's history."}
        if c["status"] == "closed" or time.time() - c["touched"] > caselog.RESUME_DAYS * 86400.0:
            caselog.add(c["id"], "reopen")   # closed, or left so long that opening the problem would start a new one
        S.case = {"id": c["id"], "robot": robot, "symptom": c.get("symptom"), "touched": time.time(), "gains": None, "boot": None}
        S.case_left = None
        S.case_since = (c.get("symptom"), c["opened"])
        _case_gains()
        return {"ok": True, "case": _case_view(caselog.case(c["id"]))}
    c = _case_live()
    # Decision 715: what a person did names the problem their page shows (``symptom``). With another
    # problem's case the open one (a second window on the tool, or a problem that opened late), it is
    # refused as if no case were open: the page opens its own again and sends it again, and nothing lands
    # in the other problem's record.
    named = str(body.get("symptom") or "")
    named = diagnose.MERGED.get(named, named)
    if c and named and c.get("symptom") != named:
        return {"ok": False, "code": "NO_CASE", "error": "Another problem's case is open: open this problem again."}
    if not c:
        return {"ok": False, "code": "NO_CASE", "error": "No case is open: open the problem again."}
    cid = c["id"]

    def add(kind, **fields):
        # Decision 752: written in the case it was checked against, or not at all. A problem opened while
        # this ran (its request runs beside this one) used to get the answer, under a check number it may
        # not have: its page then read a check that isn't there and would not open. True: that happened,
        # and it is refused below the way decision 715 refuses another problem's answer.
        return not _case_add(kind, only=cid, **fields) and (S.case or {}).get("id") != cid
    if action == "answer":
        sym = diagnose.BY_ID.get((caselog.case(cid) or {}).get("symptom")) or {}
        checks, i = sym.get("checks") or [], body.get("check")
        if not (isinstance(i, int) and 0 <= i < len(checks)):
            return {"ok": False, "error": "No such check."}
        a = body.get("a") if body.get("a") in ("yes", "no") else None
        _case_gains()
        lost = add("answer", check=i, short=caselog.short_of(checks[i]), a=a, by="you",
                   over=True if (a == "yes" and body.get("over")) else None,
                   after=True if (a is None and body.get("after")) else None,
                   why="fixed" if (a is None and body.get("why") == "fixed") else None,
                   boot=_boot_now() if a == "no" else None)   # decision 761
    elif action == "note":
        text = caselog.clip(body.get("text"))
        if not text:
            return {"ok": False, "error": "Type the note first."}
        _case_gains()
        lost = add("note", text=text)
    elif action == "pickup":
        lost = add("pickup", how="start" if body.get("how") == "start" else "carry", since=caselog.last_worked(caselog.case(cid)))
    elif action == "close":
        result = body.get("result") if body.get("result") in caselog.RESULTS else "not_fixed"
        _case_gains()
        lost = add("close", result=result, text=caselog.clip(body.get("text")) or None)
        if not lost:
            S.case = None
    else:
        return {"ok": False, "error": "Unknown case action."}
    if lost:
        return {"ok": False, "code": "NO_CASE", "error": "Another problem's case is open: open this problem again."}
    return {"ok": True, "case": _case_view(caselog.case(cid))}


def api_trouble_cases(_query=None):
    """Decision 464, History: this robot's cases, newest first."""
    from . import caselog
    robot = S.project.name if S.project else None
    kept = bool(_keeps_cases() and robot)
    return {"ok": True, "robot": robot, "kept": kept, "active": (S.case or {}).get("id") if _case_live() else None,
            "cases": caselog.cases(robot)[:300] if kept else []}


def api_trouble_case_get(query=None):
    """One case with every entry (History opens it; the problem page reads its own again)."""
    from . import caselog
    c = caselog.case(str((query or {}).get("id") or "")) if _keeps_cases() else None
    if not c:
        return {"ok": False, "error": "That case isn't in the history."}
    if _case_live() and S.case["id"] == c["id"]:   # the one being worked: a gain changed since is on it
        _case_gains()
        c = caselog.case(c["id"]) or c
    return {"ok": True, "case": _case_view(c)}


def api_live(_):
    S.last_poll = time.monotonic()
    if not S.link:
        return {"connected": False}
    live = S.link.live()
    names = S.link.robot_info()["modules"]
    S.flags = S.monitor.update(live, names, S.link.environment().get("active"))
    S.feed_sample(live, S.wiring_map())
    _watch_robot_messages()
    return {"connected": S.link.is_connected(), "live": live, "flags": S.flags, "flag_history": _flags_kept(live),
            "readonly": standardnt.is_readonly(S.link),
            "status": S.link.status(), "test": S.test_state, "names": names,
            "locations": S.link.robot_info()["locations"],
            "deadman": S.link.get("bool", C.STATUS_DEADMAN_HELD),
            # A controller on the deadman's port; None when the robot's code doesn't say (decision 597).
            "deadman_controller": S.link.get("bool", C.STATUS_DEADMAN_CONTROLLER, True)
            if S.link.says("bool", C.STATUS_DEADMAN_CONTROLLER) else None,
            # A running test's newest rows, for a live graph (the Systems tab's).
            "test_live": S.link.test_live() if S.test_state.get("running") else None,
            # Decision 180: an auto-tune on the robot between two rounds keeps the test row (and a
            # held Hold to run) up, so one long hold carries it from round to round.
            "tuner": live_tuner(),
            "seen_tags": seen_tags(S.link.sightings(), live.get("t")),
            "motor_guard": {k: v for k, v in S.link.motors().items() if k != "motors"},
            # LED controllers the code registered (leds.py): none from robot code without them.
            "leds": leds.describe(S.link.leds()) if hasattr(S.link, "leds") else []}


SEEN_S = 0.5     # a tag counts as in view while its newest sighting is this fresh


def seen_tags(sightings, now):
    """The tags a camera sees right now. Each camera's newest frame stays published after it loses
    its tags, so a sighting counts only while it is fresh against the robot's clock."""
    out = set()
    for s in sightings:
        t = s.get("t")
        if not (isinstance(now, (int, float)) and math.isfinite(now) and now > 0
                and isinstance(t, (int, float)) and math.isfinite(t) and t > 0) or now - t <= SEEN_S:
            out.add(int(s["tag"]))
    return sorted(out)


def field_view(layout):
    """The field from above for the Live tab, from an AprilTag layout file: its size, and each tag
    where it stands and which way it faces (yaw, degrees counter-clockwise from the red wall's
    direction, +x). Meters, like the file."""
    tags = []
    for t in layout.get("tags") or []:
        tr, q = t["pose"]["translation"], t["pose"]["rotation"]["quaternion"]
        w, x, y, z = (float(q[k]) for k in ("W", "X", "Y", "Z"))
        yaw = math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
        tags.append({"id": int(t["ID"]), "x": float(tr["x"]), "y": float(tr["y"]), "z": float(tr["z"]),
                     "yaw_deg": round(yaw, 3)})
    field = layout.get("field") or {}
    return {"length": float(field.get("length", 0)), "width": float(field.get("width", 0)), "tags": tags}


def robot_outline(settings):
    """The robot's bumpers as PathPlanner draws them, from its settings.json (robotLength along x,
    robotWidth along y, bumperOffsetX/Y; meters), or None without them."""
    try:
        length, width = float(settings["robotLength"]), float(settings["robotWidth"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (0.2 < length < 2.5 and 0.2 < width < 2.5):
        return None
    return {"length": length, "width": width, "offset": [float(settings.get("bumperOffsetX") or 0.0),
                                                          float(settings.get("bumperOffsetY") or 0.0)]}


def _field_layout(project, key=None):
    """The season's layout entry (fieldsurvey.layouts): ``key`` (the Field map's pick), else the
    newest season in slothtune.json's ``vision.field`` variant (welded unless it says andymark)."""
    tune = (project.data.get("slothtune.json") or {}) if project else {}
    variant = str((tune.get("vision") or {}).get("field") or "welded").lower()
    return fieldsurvey.find(key, variant if variant in fieldsurvey.VARIANTS else "welded")


def official_field_view(project, key=None):
    """The official layout the robot loads without a survey, as :func:`field_view` draws it, with
    its variant, key and label; None without one."""
    L = _field_layout(project, key)
    if L is None:
        return None
    try:
        return dict(field_view(fieldframe.load_layout(L["path"])), variant=L["variant"], key=L["key"], label=L["label"], year=L["year"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


# A field picture: the whole field from above, the blue wall on the left, any margin round it equal.
# Shipped ones are in fields/pictures.json; one loaded on the Field map is beside its layout in
# fields/added/. Matched to a layout by its season, "<year>-<game>".
WEB_ADDED_PICS = os.path.join(WEB, "img", "fields", "added")


def field_pictures():
    out = []
    try:
        with open(os.path.join(fieldsurvey.FIELDS, "pictures.json"), encoding="utf-8") as fh:
            out += json.load(fh)
    except (OSError, ValueError):
        pass
    try:
        for n in sorted(os.listdir(fieldsurvey.ADDED)):
            if n.endswith(".picture.json"):
                with open(os.path.join(fieldsurvey.ADDED, n), encoding="utf-8") as fh:
                    out.insert(0, json.load(fh))
    except (OSError, ValueError):
        pass
    return out


def picture_for(L):
    season = f"{L['year']}-{L['game']}" if L else ""
    return next((p for p in field_pictures() if p.get("season") == season), None)


def picture_scale(w, h, length, width):
    """(pixels a meter, margin in meters) for a w by h picture of a length by width field with an
    equal margin all round: w = k (length + 2 m) and h = k (width + 2 m). None when the picture's
    shape can't be that field (cropped, rotated, or another field)."""
    if length <= width or w <= h:
        return None
    k = (w - h) / (length - width)
    m = (w / k - length) / 2
    if not (20 <= k <= 1000 and -0.05 <= m <= 3):
        return None
    return round(k, 3), round(max(m, 0.0), 4)


def image_size(data):
    """(width, height) of PNG or JPEG bytes, or None: read from the header, no image library."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                return None
            marker, seg = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
            if marker in (0xC0, 0xC1, 0xC2):
                return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
            i += 2 + seg
    return None


def api_field(query=None):
    """The field the Live tab draws the robot on: this field's surveyed tags (New field's layout),
    else the official layout the robot loads without one (``surveyed: False, official: True``: the
    real field's tags may sit a little off it); and the robot's bumpers from PathPlanner. The season
    is ``layout`` (the Field map's pick, any page), else the newest; every season is listed."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    robot = None
    try:
        with open(ppcheck.settings_path(S.project), encoding="utf-8") as fh:
            robot = robot_outline(json.load(fh))
    except (OSError, ValueError):
        pass
    L = _field_layout(S.project, (query or {}).get("layout"))
    seasons = [{k: x[k] for k in ("key", "label", "year", "added")} for x in fieldsurvey.layouts()]
    common = {"robot": robot, "layouts": seasons, "picture": picture_for(L)}
    off = official_field_view(S.project, L["key"] if L else None)
    path = _layout_path()
    view = None
    if os.path.exists(path):
        try:
            view = field_view(fieldframe.load_layout(path))
        except (OSError, ValueError, KeyError, TypeError) as e:
            return {"ok": True, "surveyed": False, "error": f"Can't read {os.path.basename(path)}: {e}", **common,
                    **({"official": True, **off} if off else {})}
        # A survey is of one field: another season's (another size) doesn't apply.
        if off and (abs(view["length"] - off["length"]) > 0.15 or abs(view["width"] - off["width"]) > 0.15):
            view = None
    if view is None:
        return {"ok": True, "surveyed": False, **common, **({"official": True, **off} if off else {})}
    return {"ok": True, "surveyed": True, "file": os.path.relpath(path, S.project.path).replace(os.sep, "/"),
            "saved": os.path.getmtime(path), **common, **view,
            **({"key": off["key"], "label": off["label"], "year": off["year"]} if off else {})}


def api_fieldimport(body):
    """Field map's "Load a season" (Stuart 12-09): a WPILib AprilTag layout file and, if there is
    one, a picture of the field from above. Saved in fields/added/ (not in git), named as WPILib
    names its files, so every page can pick it."""
    text = body.get("layout_text") or ""
    d, why = fieldsurvey.check_layout(text)
    if d is None:
        return {"ok": False, "error": why}
    name = os.path.basename(str(body.get("file_name") or "")).lower()
    if not fieldsurvey._NAME.match(name):
        year, game = str(body.get("year") or "").strip(), re.sub(r"[^a-z0-9]+", "_", str(body.get("game") or "").lower()).strip("_")
        if not (re.fullmatch(r"20\d\d", year) and game):
            return {"ok": False, "error": "Say the season and the game's name (the file isn't named like WPILib's "
                                          "\"2027-gamename.json\")."}
        name = f"{year}-{game}.json"
    key = name[:-5]
    m = fieldsurvey._NAME.match(name)
    season = f"{m.group(1)}-{m.group(2)}"
    pic = None
    if body.get("picture_b64"):
        try:
            data = base64.b64decode(body["picture_b64"], validate=True)
        except (ValueError, TypeError):
            return {"ok": False, "error": "The picture didn't arrive whole: load it again."}
        if len(data) > 15_000_000:
            return {"ok": False, "error": "The picture is over 15 MB: use a smaller one."}
        size = image_size(data)
        if not size:
            return {"ok": False, "error": "The picture isn't a PNG or JPEG."}
        L, W = float(d["field"]["length"]), float(d["field"]["width"])
        scale = picture_scale(size[0], size[1], L, W)
        if not scale:
            return {"ok": False, "error": f"The picture is {size[0]} by {size[1]} pixels: not the shape of this "
                                          f"{L:.2f} m by {W:.2f} m field. Use the whole field from above, the blue "
                                          "wall on the left or the right, with no extra border on one side only."}
        ext = ".png" if data[:4] == b"\x89PNG" else ".jpg"
        os.makedirs(WEB_ADDED_PICS, exist_ok=True)
        with open(os.path.join(WEB_ADDED_PICS, season + ext), "wb") as fh:
            fh.write(data)
        pic = {"season": season, "name": f"{m.group(1)} {m.group(2).replace('_', ' ').title()}",
               "src": f"img/fields/added/{season}{ext}", "w": size[0], "h": size[1], "ppm": scale[0], "margin": scale[1]}
        # Decision 388: 2027's pictures have the blue wall on the right. The page draws those turned around.
        side = str(body.get("picture_blue") or "")
        if side == "right" or (side != "left" and fieldframe.of_layout(json.loads(text)) == fieldframe.CENTER):
            pic["turned"] = True
    os.makedirs(fieldsurvey.ADDED, exist_ok=True)
    with open(os.path.join(fieldsurvey.ADDED, name), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    if pic:
        with open(os.path.join(fieldsurvey.ADDED, season + ".picture.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(pic, fh, indent=2)
    L = fieldsurvey.find(key)
    return {"ok": True, "key": key, "label": L["label"] if L else key, "tags": len(d["tags"]), "picture": pic,
            "frame": fieldframe.SAY[fieldframe.of_layout(json.loads(text))]}


def api_fieldplan(query=None):
    """Field calibration's Field map (Stuart 12-09): the field as Live draws it, plus where to put
    the robot for each field job (fieldplan.plan)."""
    view = api_field(query)
    if view.get("ok") and view.get("tags"):
        # Decision 311: the quarter the team was given at this event (blue or red, top or bottom).
        view["plan"] = fieldplan.plan(view, view.get("robot"), (query or {}).get("zone"))
    return view


def api_motor_override(body):
    if not S.link:
        return {"ok": False, "error": "Not connected."}
    seconds = max(0.0, min(float(body.get("seconds", C.MAX_OVERRIDE_S)), C.MAX_OVERRIDE_S))
    return {"ok": True, "message": S.link.override_motors(str(body.get("name") or "ALL"), seconds)}


def api_env(body):
    if not S.link:
        return {"ok": False, "error": "Not connected."}
    mode = body.get("mode")
    if mode == "FIELD" and not (body.get("space_forward") and body.get("space_side")):
        return {"ok": False, "error": "Measure the clear floor ahead and to each side first."}
    if mode == "FIELD" and not body.get("bumpers"):
        return {"ok": False, "error": "Put the bumpers on before the robot goes on the floor."}
    S.link.set_environment(mode, body.get("apriltags"), body.get("space_forward"),
                           body.get("space_side"), body.get("speed_cap"))
    if mode:
        S.where_said = str(mode).upper()   # decision 181: kept across a restart only if it is BLOCKS
    time.sleep(0.25)
    return {"ok": True, "environment": S.link.environment()}


def api_test(body):
    ok, msg = S.start_test(body.get("test"), body.get("module", "ALL"), body.get("args") or {})
    return {"ok": ok, "message": msg}


def api_gyro_command(body):
    """The gyro's own commands (a Canandgyro's): calibrate with the robot disabled, blink its light so
    a person can find it, or clear its sticky faults."""
    action = (body or {}).get("action")
    if action not in ("calibrate", "identify", "identify_stop", "clear_faults"):
        return {"ok": False, "error": "Unknown gyro action."}
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    ok, msg = S.link.gyro_command(action, (body or {}).get("seconds"))
    return {"ok": ok, "message": msg, "error": None if ok else msg}


def api_abort(_):
    if S.autotune:
        S.autotune.stop("Stopped by ABORT.")
    if S.link:
        S.link.abort()
    return {"ok": True}


# ---------------------------------------------------------------------------- the auto-tuner


def api_autotune_start(body):
    """Starts the auto-tuner on every pod's steering or drive gains: on the robot (a person holds the
    deadman for every round) or on the practice pods."""
    from . import autotune

    body = body or {}
    carry = None
    if body.get("carry"):
        # Decision 415: carry on from the tune that stopped, with the choices it was started with.
        from . import tuneleft
        carry = tuneleft.load(S.project.name if S.project else None)
        if not carry:
            return {"ok": False, "error": "There is no stopped tune to carry on from (one older than "
                                         f"{tuneleft.HOURS} hours isn't kept)."}
        body = dict(carry.get("body") or {}, target="robot")
    loop = body.get("loop")
    full = bool(body.get("full"))   # decision 238: Tune everything
    heading = loop == "heading"   # decision 305: YAGSL's heading PID, on the floor
    if loop not in autotune.TESTS and not full and not heading:
        return {"ok": False, "error": "Pick steering, drive or heading."}
    if S.autotune and S.autotune.state in ("running", "paused"):
        return {"ok": False, "error": "The auto-tuner is already running."}
    if S.sys_autotune and S.sys_autotune.state in ("running", "paused"):
        return {"ok": False, "error": "A mechanism's auto-tune is running: stop it first."}
    if body.get("target") == "practice":
        gains = dict(body.get("gains") or {})
        runner = autotune.PracticeRunner(gains, surface="floor" if heading or body.get("surface") == "floor" else "blocks")
    else:
        if not (S.link and S.link.is_connected()):
            return {"ok": False, "error": "Connect to the robot first."}
        if S.test_state.get("running"):
            return {"ok": False, "error": "A test is running: let it finish first."}
        # Where the robot is (blocks or floor) is the robot's own check: an unset place refuses every test.
        runner = autotune.RobotRunner(S)
        if not runner.modules():
            return {"ok": False, "error": "The robot didn't say what its pods are called."}
    on_robot = body.get("target") != "practice"
    # Decision 180: from Whole drive train, the gains every pod shares; from Each pod, each pod's own.
    kind = autotune.SharedTune if body.get("shared") and body.get("target") != "practice" else autotune.AutoTune
    if heading:
        if body.get("target") != "practice" and not (runner.on_floor() or runner.in_sim()):
            return {"ok": False, "error": "The heading tune drives the robot: put it on the floor and set Where: On the floor."}
        return _begin_tune(autotune.HeadingTune(runner, max_rounds=int(body.get("rounds") or 12)), body)
    # Decision 415: carrying on, the gains the stopped tune had reached go back on the robot first.
    note = _carry_gains(runner, carry) if carry else None
    if full:
        return _begin_tune(autotune.FullTune(
            runner, shared=bool(body.get("shared")) and body.get("target") != "practice",
            repeats=int(body.get("repeats") or 1), explore=bool(body.get("explore", True)),
            method=body.get("method") or "smart",
            levels=body.get("levels", "all"),      # decision 266: all three unless asked
            until_met=bool(body.get("until_met")),   # decision 414
            ff_adapt=bool(body.get("ff_adapt")),     # decision 453: off unless asked
            use_prior=on_robot,                      # decision 405
            first_stage=(carry or {}).get("stage") or 0, earlier=(carry or {}).get("stages"),
            flags=(carry or {}).get("flags")), body, note)
    return _begin_tune(kind(
        runner, loop, max_rounds=int(body.get("rounds") or autotune.POD_MAX_ROUNDS),
        repeats=int(body.get("repeats") or 1),   # decision 180: repeat and average
        explore=bool(body.get("explore")) and not carry,   # decision 182: a coarse spread first (once)
        # Decision 228: feedforward first, then PID. Carrying on, the one already measured is back on the robot.
        ff_first=bool(body.get("ff_first")) and not (carry and autotune.ff_measured(runner.gains())),
        method=body.get("method") or "smart",    # decision 255: model, then Bayesian
        levels=body.get("levels", "all"),        # decision 266: gentle, normal, flat out
        ff_needed=on_robot,                      # decision 402: never a PID on an unmeasured feedforward
        until_met=bool(body.get("until_met")),   # decision 414: no question every few rounds
        ff_adapt=bool(body.get("ff_adapt")),     # decision 453: fewer feedforward runs when they agree
        use_prior=on_robot), body, note)         # decision 405: starts from this robot's earlier runs


def _begin_tune(tuner, body, note=None):
    """Starts a drive-train tuner. A robot's tune that stops short is kept to carry on from (decision 415)."""
    tuner.target = "practice" if body.get("target") == "practice" else "robot"
    if note and isinstance(getattr(tuner, "notes", None), list):
        tuner.notes.insert(0, note)
    # Decision 518: not a simulator's: its gains must never be carried on to the robot, nor its tune
    # replace the robot's own stopped one.
    if tuner.target == "robot" and body.get("loop") != "heading" and _place(tuner.runner) != "SIM":
        tuner.on_end = lambda t, b=dict(body): _tune_ended(t, b)
    S.autotune = tuner
    tuner.start()
    return {"ok": True, **tuner.to_json()}


def _place(runner):
    from . import autotune
    return "SIM" if autotune._in_sim(runner) else "FIELD" if runner.on_floor() else "BLOCKS"


def _carry_gains(runner, rec):
    """Decision 415: puts back the gains a stopped tune had reached (after a restart the robot runs its saved
    ones). A feedforward measured in the other place stays off: on blocks it is the free wheel's. Returns
    the note the new tune starts with."""
    from . import autotune
    now = runner.gains()
    same_place = rec.get("env") == _place(runner)
    back = {k: v for k, v in (rec.get("gains") or {}).items()
            if k in now and isinstance(v, (int, float)) and (same_place or not k.startswith("FF/"))
            and not autotune._close(now.get(k), v)}
    if back:
        runner.apply(back, "Auto-tune: carrying on, back on the gains it had reached")
    when = time.strftime("%I:%M %p", time.localtime(rec["when"])).lstrip("0")
    return (f"Carried on from the tune that stopped at {when}: "
            + (f"{len(back)} gain(s) put back on the robot" if back else "the robot already ran its gains")
            + ("" if same_place else "; its feedforward was left off (the robot is in a different place now)") + ".")


def _tune_ended(tuner, body):
    """Decision 415: a robot's tune that stopped short, after running something, is kept to carry on from;
    one that finished forgets the record of its own kind."""
    from . import tuneleft
    robot = S.project.name if S.project else None
    if not robot:
        return
    if tuner.state != "stopped":
        tuneleft.clear(robot, full=bool(body.get("full")), loop=body.get("loop"))
    elif getattr(tuner.runner, "held", None):
        try:
            env = _place(tuner.runner)
        except Exception:  # noqa: BLE001 - the robot has gone: the place it was last tuned in isn't known
            env = None
        tuneleft.save(robot, tuneleft.record(tuner, body, env))


def _carry_offer():
    """Decision 415: the stopped tune this robot can carry on from, once nothing is tuning."""
    from . import tuneleft
    t = S.autotune
    if not S.project or (t and (t.state in ("running", "paused") or (t.thread is not None and t.thread.is_alive()))):
        return None
    rec = tuneleft.load(S.project.name)
    return tuneleft.summary(rec) if rec else None


def id_args(name, args=None):
    """The measuring run's arguments for a registered mechanism: its number, its top test speed (the
    step test's), and a guess at the volts that hold it from its physics (an arm's at its angle now)."""
    reg = next((s for s in (S.link.systems() if S.link and S.link.is_connected() else []) if s["name"] == name), None)
    if not reg:
        return None
    out = {"system": reg["index"]}
    vmax = (args or {}).get("vmax") or reg.get("max_velocity")
    if isinstance(vmax, (int, float)) and vmax == vmax and vmax > 0:
        out["vmax"] = vmax
    entry = systems.settings(S.project).get(name)
    p = systems.plan(entry, reg) if entry else {}
    ff = p.get("feedforward") if p.get("ok") else None
    if not out.get("vmax") and p.get("ok") and p.get("vmax"):
        out["vmax"] = p["vmax"]
    # An elevator's gravity is the same everywhere; an arm's depends on where level is, which isn't known
    # until it is measured (its zero may be straight up): decision 515: an arm's
    # starts from the volts its own code was holding it with, read on the robot as the test begins.
    if ff and ff.get("kG") and reg.get("kind") == "ELEVATOR":
        out["hold"] = round(max(-6.0, min(6.0, ff["kG"])), 3)
    return out


def api_sys_autotune_start(body):
    """Starts the auto-tuner on one mechanism (the Systems tab), while a person holds the deadman.
    ``mode`` "model" (decision 75) measures it once (system_id, on blocks) and works every gain out
    from its model, then checks with the step test; otherwise its step test with the tab's arguments,
    a round at a time. ``practice`` runs a made-up elevator or flywheel instead, for trying it out."""
    from . import autotune

    body = body or {}
    name, args = str(body.get("system") or ""), body.get("args") or {}
    if not name or not isinstance(args, dict):
        return {"ok": False, "error": "Pick the mechanism to tune."}
    for t in (S.autotune, S.sys_autotune):
        if t and t.state in ("running", "paused"):
            return {"ok": False, "error": "An auto-tune is already running: stop it first."}
    rounds = int(body.get("rounds") or autotune.MAX_ROUNDS)
    model = body.get("mode") == "model"
    if body.get("practice"):
        kind = "FLYWHEEL" if str(body.get("kind") or "").upper() in ("FLYWHEEL", "ROLLER") else "ELEVATOR"
        runner = autotune.PracticeSystemRunner(name, kind, {k: float(v) for k, v in (body.get("gains") or {}).items()} or None,
                                               spark=model, control=body.get("control") or None)
    else:
        if not (S.link and S.link.is_connected()):
            return {"ok": False, "error": "Connect to the robot first."}
        if S.test_state.get("running"):
            return {"ok": False, "error": "A test is running: let it finish first."}
        if not any(s["name"] == name for s in S.link.systems()):
            return {"ok": False, "error": f"The robot has no mechanism called {name}."}
        ida = dict(id_args(name, args) or {}, **(body.get("id_args") or {}))
        if model and not ida.get("vmax"):
            return {"ok": False, "error": f"Give {name} a top speed for its measuring run (its physics or maxVelocity)."}
        runner = autotune.RobotSystemRunner(S, name, args, id_args=ida)
        if not runner.gains():
            return {"ok": False, "error": f"{name} registers no gains for the tuner to change."}
    S.sys_autotune = (autotune.ModelTune(runner, name, max_checks=int(body.get("checks") or autotune.ModelTune.MAX_CHECKS))
                      if model else autotune.SystemTune(runner, name, max_rounds=rounds))
    S.sys_autotune.target = "practice" if body.get("practice") else "robot"
    S.sys_autotune.start()
    return {"ok": True, **S.sys_autotune.to_json()}


def api_sys_autotune(_):
    t = S.sys_autotune
    return {"ok": True, "state": "none"} if not t else {"ok": True, "target": getattr(t, "target", "robot"), **t.to_json()}


def api_sys_autotune_continue(_):
    if not S.sys_autotune or S.sys_autotune.state != "paused":
        return {"ok": False, "error": "The auto-tuner isn't paused."}
    S.sys_autotune.resume()
    return {"ok": True}


def api_sys_autotune_stop(_):
    if S.sys_autotune:
        S.sys_autotune.stop("Stopped.")
    return {"ok": True}


def api_autotune(_):
    if not S.autotune:
        return {"ok": True, "state": "none", "carry": _carry_offer()}
    return {"ok": True, "target": getattr(S.autotune, "target", "robot"), **S.autotune.to_json(), "carry": _carry_offer()}


def practice_only(path, body):
    """True when an auto-tune call drives only a made-up practice model on this laptop (never the
    robot), so a read-only link lets it through: starting a practice run, or continuing one."""
    body = body if isinstance(body, dict) else {}
    if path == "/api/autotune/start":
        return body.get("target") == "practice"
    if path == "/api/systems/autotune/start":
        return bool(body.get("practice"))
    tuner = {"/api/autotune/continue": S.autotune, "/api/systems/autotune/continue": S.sys_autotune}.get(path)
    return bool(tuner) and getattr(tuner, "target", "robot") == "practice"


def api_autotune_continue(body):
    if not S.autotune or S.autotune.state != "paused":
        return {"ok": False, "error": "The auto-tuner isn't paused."}
    if isinstance(body, dict) and body.get("finish"):   # decision 392: check the best gains, then end
        S.autotune.resume(finish=True)
    else:
        S.autotune.resume()
    return {"ok": True}


def api_autotune_stop(_):
    if S.autotune:
        S.autotune.stop("Stopped.")
    return {"ok": True}


def api_stop(_):
    if S.link:
        S.link.stop()
    return {"ok": True}


def api_deadman(body):
    S.deadman_until = time.monotonic() + 0.3 if body.get("held") else 0.0
    S.browser_alive()
    return {"ok": True}


# Decision 154: no gains change while a test runs (a nervous second click sent them mid-test). The
# page shows those controls off too; this is the same rule for anything else that asks.
TEST_RUNNING = "A test is running: change gains after it ends, or ABORT it."


def api_gains(body):
    if not S.link:
        return {"ok": False, "error": "Not connected."}
    if S.test_state.get("running"):
        return {"ok": False, "error": TEST_RUNNING}
    values = {k: float(v) for k, v in (body.get("values") or {}).items()}
    reason = str(body.get("reason") or "from the GUI")[:200]
    _case_gains()   # decision 464: what changed before this (a tune's own changes) is its own entry
    status, gains = S.link.set_gains(values, reason=reason)
    _case_gains(why=reason)
    return {"ok": "REFUSED" not in status, "status": status, "gains": gains}


def _edits_from(body):
    kind = body.get("kind")
    if kind == "gains":
        live = S.link.gains() if S.link else {}
        prefixes = body.get("keys")
        g = {k: v for k, v in live.items() if isinstance(v, float) and math.isfinite(v)
             and (not prefixes or any(k.startswith(p) for p in prefixes))}
        return yagslcfg.edits_for_gains(S.project, g)
    if kind == "offsets":
        doc = runs.load(body["file"])
        res = advisor.offsets_from_capture(doc, S.project.offsets())
        only = body.get("module")
        return [(f"modules/{n}.json", ("absoluteEncoderOffset",), r["new"]) for n, r in res.items()
                if not only or n == only]
    if kind == "edit":
        return [(body["file"], tuple(body["path"]), body["value"])]
    if kind == "edits":
        return [(e["file"], tuple(e["path"]), e["value"]) for e in body["edits"]]
    raise ValueError("unknown save kind")


def _read_or_empty(path):
    """A file's text, or "" if it isn't there yet: what a save's diff starts from."""
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _layout_path():
    return os.path.join(S.project.path, "src", "main", "deploy", "apriltags", "surveyed.json")


def _layout_change(body):
    text = body.get("text") or ""
    raw = json.loads(text)
    d = fieldframe.read_layout(raw)
    # Decision 388: the file is written the way this robot's WPILib year reads it.
    if fieldframe.of_layout(raw) != _robot_frame():
        text = fieldframe.write_layout(d, wpiyear.of_project(S.project.path))
    path = _layout_path()
    old = _read_or_empty(path)
    return path, old, text


def _pathplanner_change(_body):
    """PathPlanner's settings.json made to match the code. The fixes come from a fresh check here,
    never from the browser."""
    S.reload_project()
    path = ppcheck.settings_path(S.project)
    with open(path, encoding="utf-8") as fh:
        old = fh.read()
    _, new = ppcheck.fixed_text(S.project, ppcheck.check(S.project)["fixes"])
    return path, old, new


def api_motor_inventory(_query=None):
    """Every controller the code creates: as coded, as the robot reports, and the drive motors as
    the latest real drive_ff measured them."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    S.reload_project()
    live = S.link.motors()["motors"] if S.link and S.link.is_connected() else []
    measured, run = _measured_motor()
    out = motorinv.table(S.project, live, measured)
    out.update(ok=True, connected=bool(live), measured_run=run)
    return out


def _measured_motor():
    """The drive motor as this robot's latest real drive_ff measured it: (identity, run file)."""
    robot = S.project.name.lower()
    for r in runs.list_runs(1, test="drive_ff", robot=robot, real=True, env=("FIELD", "BLOCKS")):   # decision 416
        if (r["test"] == "drive_ff" and not r["practice"] and r["env"] in ("FIELD", "BLOCKS")
                and (r.get("robot") or "").lower() == robot):
            doc = runs.load(r["file"])
            rep = advisor.analyze(doc, doc.get("gains"), **advisor.robot_context(S.project))
            return rep.get("motor"), r["file"]
    return None, None


def api_ppcheck(_query=None):
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    S.reload_project()
    r = ppcheck.check(S.project)
    r["ok"] = True
    return r


def _wiring_change(body):
    path = wiring.map_path(S.project)
    wiring.saved_map(S.project, strict=True)   # decision 582: one that can't be read is never written over
    old = _read_or_empty(path)
    return path, old, wiring.map_text(body["map"])


def _design_change(body):
    """The robot's design file, as the page edited, drafted or imported it."""
    from . import design as D
    d = body.get("design")
    if not isinstance(d, dict) or not isinstance(d.get("motors"), list):
        raise ValueError("not a design file (it needs a motors list)")
    path = D.path(S.project)
    if os.path.exists(path):   # decision 582
        badfile.check(S.project.path, "design/devices.json", within=badfile.DEPLOY)
    old = _read_or_empty(path)
    return path, old, D.text(d)


def _design_motors_change(body):
    """The blanks a drafted design file leaves on its motors (which way is positive, the gear ratio,
    the PDH port and its breaker), filled in on the Bring-up tab: applied to the file as it is now."""
    from . import design as D
    d = D.load(S.project)
    if d is None:
        raise ValueError("there is no design file yet: draft one from the code first")
    path = D.path(S.project)
    return path, _read_or_empty(path), D.text(D.edit_motors(d, body.get("edits")))


def _report_change(body):
    """The bring-up report: written here from the evidence, never from the browser's text."""
    from . import bringup
    ctx = _setup_ctx()
    signed = {k: str(v)[:60] for k, v in (body.get("signed") or {}).items() if k in ("programming", "mechanical", "electrical")}
    path, text = bringup.report(S.project, ctx, signed)
    old = _read_or_empty(path)
    return path, old, text


UXLOG = paths.data("uxlog")
UXLOG_DAY_CAP = 20 * 1024 * 1024   # a day's file stops growing past this (a stuck page can't fill the disk)


def _note(text):
    """A line in uxlog/server-<date>.log (decision 240), where the session watch reads it."""
    if os.environ.get("SLOTHTUNE_UXLOG") == "0":
        return
    try:
        os.makedirs(UXLOG, exist_ok=True)
        with open(os.path.join(UXLOG, "server-" + time.strftime("%Y-%m-%d") + ".log"), "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%H:%M:%S ") + text + "\n")
    except OSError:
        pass


def _trace():
    """An exception the tool caught and lived through: printed to its console as before, and (decision
    211) kept in uxlog/server-<date>.log beside the UX log, so a watch during a robot session sees it
    even when nobody is looking at the console."""
    traceback.print_exc()
    if os.environ.get("SLOTHTUNE_UXLOG") == "0":   # the test suite's exceptions are made on purpose
        return
    try:
        os.makedirs(UXLOG, exist_ok=True)
        with open(os.path.join(UXLOG, "server-" + time.strftime("%Y-%m-%d") + ".log"), "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%H:%M:%S ") + traceback.format_exc() + "\n")
    except OSError:
        pass


def api_uxlog(body):
    """Decision 210: the page's log of how it is used (uxlog.js), one JSON line an event, in
    uxlog/<date>.jsonl on this laptop (never committed; read by `slothtune uxreport`). Each line also
    says which robot and where it was, from the tool's own state, at the moment it arrived."""
    events = body.get("events")
    if not isinstance(events, list):
        return {"ok": False, "error": "no events"}
    # The test suite's pages are not a person's (tools/run_tests.py sets this): nothing kept.
    if os.environ.get("SLOTHTUNE_UXLOG") == "0":
        return {"ok": True, "kept": 0, "off": True}
    os.makedirs(UXLOG, exist_ok=True)
    path = os.path.join(UXLOG, time.strftime("%Y-%m-%d") + ".jsonl")
    try:
        if os.path.getsize(path) > UXLOG_DAY_CAP:
            return {"ok": True, "kept": 0, "full": True}
    except OSError:
        pass
    ctx = {"sid": str(body.get("sid", ""))[:16], "project": S.project.name if S.project else None, "target": S.target,
           "connected": bool(S.link and S.link.is_connected()),
           "env": (S.link.environment() or {}).get("active") if S.link and S.link.is_connected() else None}
    now = time.time()
    lines = []
    for e in events[:500]:
        if isinstance(e, dict):
            lines.append(json.dumps({"t": round(now, 3), **ctx, **{k: v for k, v in e.items() if k not in ctx}},
                                    separators=(",", ":"), default=str)[:4000])
    if lines:
        keep.append(path, "".join(line + "\n" for line in lines))
    return {"ok": True, "kept": len(lines)}


def _bad_save(e):
    return {"ok": False, "error": f"Not saved: {e}"}


def _other_robot():
    """Decision 177: the robot connected, when it runs another project's code than the files open (the
    Robot code picker on one robot, the laptop on the other's network): a save would write one robot's
    gains into the other's files. Its name, or None (no robot, read-only code, or the same one)."""
    if not (S.project and S.link and S.link.is_connected()):
        return None
    try:
        name = str((S.link.robot_info() or {}).get("name") or "")
    except Exception:  # noqa: BLE001 - robot code that publishes no name: nothing to compare
        return None
    return name if name and name.lower() != S.project.name.lower() else None


def _wrong_robot(other):
    return {"ok": False, "code": "WRONG_ROBOT",
            "error": f"Not saved: the robot connected runs {other}'s code, and the files open are {S.project.name}'s. "
                     f"Pick {other} under Robot code at the top, or connect to {S.project.name}'s robot, then save."}


def _sim_save(body):
    """Decision 519: what a save would take from the simulator or the practice pod, as ``(refusal, warning)``,
    each None when there is nothing to say. Wheel offsets from there are refused: they are no robot's. Gains
    and settings may be written (a practice copy, the examples), but never without a person being told."""
    kind = body.get("kind")
    if kind == "offsets":
        try:
            doc = runs.load(body["file"])
        except (OSError, ValueError, KeyError):
            return None, None   # the save itself says what is wrong with it
        if doc.get("practice") or doc.get("env") == "SIM":
            return {"ok": False, "code": "SIM_RUN",
                    "error": "Not saved: that capture is " + ("the practice pod's" if doc.get("practice") else "the simulator's")
                             + ". Its wheel angles are no robot's. Capture again on the robot, every wheel straight ahead."}, None
        return None, None
    if kind == "gains" and _in_sim():
        return None, ("These gains were set in the simulator. It has no gearbox friction and no real current, so gains that are "
                      "right there can shake or crawl on the robot. Written here, the robot loads them at its next deploy.")
    if kind in ("edit", "edits"):
        if _run_env(body.get("run")) == "SIM":
            return None, ("This change comes from a simulator run. Its numbers fit the simulator, not the robot: measure it on "
                          "the robot before you write it.")
        if _in_sim():
            return None, ("You are connected to the simulator. Write only what you know about the robot, not what a test "
                          "worked out here.")
    return None, None


def _run_env(name):
    """Where a saved run was made, or None (no run named, or it can't be read)."""
    if not name:
        return None
    try:
        return runs.load(name).get("env")
    except (OSError, ValueError):
        return None


def api_save_preview(body):
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    other = _other_robot()
    if other:
        return _wrong_robot(other)
    refused, warn = _sim_save(body)
    if refused:
        return refused
    if body.get("kind") in CHANGES:
        try:
            path, old, new = CHANGES[body["kind"]](body)
        except (ValueError, KeyError, OSError) as e:
            return {"ok": False, "error": f"Not saved: {e}"}
        rel = os.path.relpath(path, S.project.path).replace(os.sep, "/")
        return {"ok": True, "diff": yagslcfg.diff(old, new, rel) if old != new else "", "files": [rel]}
    try:
        changes = S.project.preview(_edits_from(body))
    except ValueError as e:
        return _bad_save(e)
    return {"ok": True, "diff": "".join(yagslcfg.diff(o, n, f) for f, (o, n) in changes.items()),
            "files": list(changes), **({"warn": warn} if warn else {})}


def api_save_apply(body):
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    other = _other_robot()
    if other:
        return _wrong_robot(other)
    refused, warn = _sim_save(body)
    if refused:
        return refused
    if warn and body.get("from_sim") is not True:
        return {"ok": False, "code": "SIM_RUN", "error": "Not saved. " + warn}
    if body.get("kind") in CHANGES:
        try:
            path, old, new = CHANGES[body["kind"]](body)
        except (ValueError, KeyError, OSError) as e:
            return {"ok": False, "error": f"Not saved: {e}"}
        keep.write_text(path, new, newline="\n", insist=True)
        S._wiring = None
        if body["kind"] == "pathplanner":
            S.reload_project()
        if body["kind"] == "bringup_report":
            progress.update(S.project.name, {"bu_signoff": {"result": "pass", "when": setup_plans.stamp(),
                                                            "detail": "Report: " + os.path.relpath(path, S.project.path).replace(os.sep, "/")}})
        text = yagslcfg.diff(old, new, os.path.basename(path))
        if body["kind"] != "bringup_report" and old != new:   # decision 464: a report is not a change to the robot
            _case_add("edit", what=body["kind"], files=[os.path.relpath(path, S.project.path).replace(os.sep, "/")], diff=text)
        return {"ok": True, "diff": text}
    try:
        edits = _edits_from(body)
        was = _case_before(edits)
        text = S.project.apply(edits)
    except ValueError as e:
        return _bad_save(e)
    if was and text:   # decision 464: value by value, so the case can put it back
        _case_add("edit", what=str(body.get("kind") or ""), files=sorted({e["file"] for e in was}), edits=was[:40], n=len(was), diff=text)
    return {"ok": True, "diff": text}


CHANGES = {"wiring": lambda b: _wiring_change(b), "layout": lambda b: _layout_change(b),
           "pathplanner": lambda b: _pathplanner_change(b), "design": lambda b: _design_change(b),
           "design_motors": lambda b: _design_motors_change(b), "bringup_report": lambda b: _report_change(b)}


def api_bringup(_query=None):
    """The design file and what it says against itself and the code; the robot's motor order (for
    the motor test's masks); and bring-up's marks."""
    from . import design as D
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    path = D.path(S.project)
    rel = os.path.relpath(path, S.project.path).replace(os.sep, "/")
    try:
        d = D.load(S.project)
    except (OSError, ValueError) as e:
        return {"ok": True, "exists": True, "path": rel, "design": None, "error": f"The design file doesn't read: {e}"}
    order = []
    if S.link and S.link.is_connected():
        try:
            order = [m.get("name") for m in (S.link.motors().get("motors") or [])]
        except Exception:  # noqa: BLE001 - a robot without the motor guard
            order = []
    prog = progress.load(S.project.name)
    marks = {k: v for k, v in prog.items() if k.startswith("bu_")}
    out = {"ok": True, "exists": d is not None, "path": rel, "design": d, "order": order, "marks": marks,
           "colors": D.BUS_COLORS}
    if d is not None:
        out["check"] = D.check(d)
        out["compare"] = D.compare(S.project, d)
    return out


def api_bringup_draft(body):
    """A design file drafted from the code, or imported from a spreadsheet (``text``); not saved."""
    from . import design as D
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    b = body or {}
    ctl = b.get("controller") if b.get("controller") in D.CONTROLLERS else "roborio2"
    if b.get("text"):
        d = D.from_csv(str(b["text"]), robot=S.project.name, controller=ctl)
    else:
        d = D.from_code(S.project)
        d["controller"] = ctl
    return {"ok": True, "design": d, "check": D.check(d)}


RUN_KINDS = {"robot": lambda r: not r.get("practice") and r.get("env") != "SIM",
             "sim": lambda r: not r.get("practice") and r.get("env") == "SIM",
             "practice": lambda r: bool(r.get("practice"))}


def api_runs(query=None):
    """The Runs tab's list. Decision 416: the newest ``limit`` runs of the ``kind`` (robot, sim, practice)
    and ``robot`` asked for, not those among the newest 100 files of any kind: a robot's runs used to
    scroll out of the list behind another robot's or the simulator's. ``more``: older ones exist."""
    q = query or {}
    kind, robot = RUN_KINDS.get(q.get("kind")), q.get("robot") or None
    try:
        limit = max(1, min(int(q.get("limit") or 100), 2000))
    except ValueError:
        limit = 100
    rows = runs.list_runs(limit + 1, where=lambda r: (kind is None or kind(r)) and (robot is None or r.get("robot") in (None, robot)))
    return {"runs": rows[:limit], "more": len(rows) > limit}


def api_backlash(_):
    """Decision 197: each pod's steering backlash, the median over this robot's last BACKLASH_RUNS
    steering runs on the robot (one run is noisy: Black team's front left read 0.40, 0.60 and 0.51 in
    three runs a few seconds apart), and the lines it suggests."""
    b = advisor.robot_backlash(S.project.name if S.project else None)   # decision 200: one place for it
    backlash = b["steer"]
    return {"ok": True, "runs": b["steer_runs"], "backlash": backlash, "drive_wheel": b["drive_wheel"],
            "drive_motor": b["drive_motor"], "suggest": advisor.backlash_suggestions(backlash) if backlash else None}


def api_run(name, query=None):
    doc = runs.load(name)
    # One pod's view (Tune drive train, Each pod): its channels and its own gains only.
    if (query or {}).get("pod"):
        doc = advisor.pod_doc(doc, query["pod"])
    # Re-analyze on every open: the advisor may be newer than the run, and the channels are kept.
    lim = S.limits()
    # A whole-robot steering run is judged with the runs before it, as it was when it ran.
    tried = (S.steer_tried(S.project.name if S.project else None, before=name)
             if doc.get("test") == "steer_step" and not (query or {}).get("pod") else None)
    doc["report"] = advisor.analyze(doc, doc.get("gains"),
                                    current_limit=lim["steer" if doc.get("test") == "steer_step" else "drive"],
                                    tried=tried, **advisor.robot_context(S.project))
    doc["explain"] = explain.explain(doc, doc.get("gains"), lim)
    _run_history(doc, name, (query or {}).get("pod") or None)
    return doc


def _judge_again(file):
    """An older run's codes (decision 417), from judging its samples again with today's rules."""
    d = runs.load(file)
    return advisor.run_codes(d, d.get("gains"), **advisor.robot_context(S.project))


def _run_history(doc, name, pod=None):
    """Decisions 418 and 420: marks each problem in a run's report with what the earlier sessions of
    that test say of it (new, every session, back again), and for one that is new or back, what
    differs from the last run that went without it. Never fails a run's opening."""
    from . import runtrend as RT
    rep = doc.get("report")
    if not isinstance(rep, dict) or doc.get("practice") or not doc.get("test"):
        return
    try:
        me = runs.summary_of(name) or {}
        saved = me.get("saved") or doc.get("saved")
        rows = runs.list_runs(RT.ROWS_MAX, test=doc["test"], robot=(doc.get("robot") or {}).get("name"), env=doc.get("env"),
                              where=lambda r: not r.get("practice") and r.get("system") == me.get("system"))
        for r in rows:
            if r["file"] == os.path.basename(name):
                r["codes"] = _judge_again(name)   # as judged now, like the report shown
        RT.fill(rows, _judge_again)
        RT.annotate(rep, RT.history(rows, upto=saved), pod)
        shown, pairs = 0, set()
        for f in rep.get("findings") or []:
            seen = f.get("seen") if isinstance(f, dict) else None
            if not seen or seen["word"] not in ("new", "again", "worse") or shown >= 2:
                continue
            part = f.get("part") or pod
            pair = RT.clean_then_bad(rows, f["code"], part[0] if isinstance(part, list) else part, upto=saved)
            if pair and (pair[0]["file"], pair[1]["file"]) in pairs:
                seen["changed"] = {"same": True}   # the same two runs as the problem above it: said once
            elif pair:
                pairs.add((pair[0]["file"], pair[1]["file"]))
                bad = doc if pair[1]["file"] == os.path.basename(name) else runs.load(pair[1]["file"])
                bad.setdefault("_file", pair[1]["file"])
                seen["changed"] = RT.changed(runs.load(pair[0]["file"]), bad, diagnose.TEST_GAINS.get(doc["test"], ()))
                shown += 1
    except Exception:  # noqa: BLE001
        _trace()


DEMOS = {
    "tail": "A CAN cable pulled out partway along the chain",
    "single": "One controller with no power",
    "resets": "A loose power lead: one controller keeps rebooting",
    "busoff": "No terminator at the far end",
    # Decision 270 (12-07: a cut cable to the module on CAN 1 and 2).
    "module": "A cut cable to one module: all its controllers off together",
    # Decisions 272 and 275 (12-08).
    "order": "A cut the map's order can't explain: some silent, one after them still heard",
    "nick": "A nicked wire: the devices past it keep dropping, with bus errors",
}


def _demo_snapshot(m, kind):
    chain = [n for n in m["buses"][0]["chain"] if n not in ("roboRIO", "PDH")]
    rows = [{"name": n, "present": 1, "dropouts": 0, "resets": 0, "brownouts": 0} for n in chain]
    can = [0.35, 0, 0, 0, 0]
    k = max(1, len(rows) // 2)
    if kind == "tail":
        for r in rows[k:]:
            r["present"], r["dropouts"] = 0, 1
        can = [0.2, 0, 3, 96, 0]
    elif kind == "single" and rows:
        rows[k]["present"], rows[k]["dropouts"] = 0, 1
    elif kind == "resets" and rows:
        rows[k]["resets"], rows[k]["brownouts"], rows[k]["dropouts"] = 3, 2, 3
    elif kind == "busoff":
        can = [0.1, 4, 25, 128, 255]
    elif kind == "module":
        # The first module in the chain: its controllers go, the ones after it stay (CAN passes through).
        mods = wiring.whole_modules({r["name"] for r in rows}, {r["name"]: r for r in rows})
        names = set(mods[0][1]) if mods else set()
        for r in rows:
            if r["name"] in names:
                r["present"], r["dropouts"] = 0, 1
    elif kind == "order" and len(rows) >= 4:
        # Silent together, but the map puts one still heard after them: the map's order is wrong.
        for r in rows[k - 1:-1]:
            r["present"], r["dropouts"] = 0, 1
        can = [0.2, 0, 2, 40, 0]
    elif kind == "nick":
        for r in rows[k:]:
            r["dropouts"] = 3
        can = [0.35, 0, 0, 0, 0, 46]
    return {"motors": rows, "can": can}


_LOG_CACHE = {}


def _log_series(path):
    if not wpilog.is_log(path) or not os.path.isfile(path):
        raise ValueError("not a .wpilog file: " + path)
    return _cached_log(path, logsummary.read)


def _tune_series(path):
    """A log to tune from: a .wpilog, or a REVLib .revlog read through the project's module files."""
    if path.lower().endswith(".revlog") and os.path.isfile(path):
        from . import revlog
        # Which SPARK is which wheel comes from the robot picked: a different robot, a new read.
        return _cached_log(path, lambda p: revlog.to_series(revlog.read(p), S.project), id(S.project))
    return _log_series(path)


def _cached_log(path, read, extra=None):
    key = (path, os.path.getmtime(path), extra)
    if key not in _LOG_CACHE:
        _LOG_CACHE.clear()
        _LOG_CACHE[key] = read(path)
    return _LOG_CACHE[key]


def _design_inventory():
    live = S.link.motors()["motors"] if S.link and S.link.is_connected() else []
    return motorinv.table(S.project, live)


def _design_out(url, mechanism, motors, inv, stats):
    try:
        out = designcheck.evaluate(url, S.project, motors, inv, stats)
    except ValueError as e:
        return {"mechanism": mechanism, "url": url, "motors": motors or [], "error": str(e)}
    out.update(mechanism=mechanism, url=url, motors=motors or [])
    return out


def api_designs(query=None):
    """The designs saved for this robot, each checked; ``log`` adds a match log's measurements."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    S.reload_project()
    log = (query or {}).get("log") or ""
    stats = designcheck.from_log(log) if log else {}
    inv = _design_inventory()
    designs = [_design_out(v.get("url", ""), name, v.get("motors") or [], inv, stats)
               for name, v in designcheck.saved(S.project).items() if v and v.get("url")]
    return {"ok": True, "designs": designs, "log": log, "log_motors": sorted(stats),
            "motors": [{"name": r["name"], "motor": r.get("motor") or ""} for r in inv["rows"]
                       if r.get("key") not in ("drive", "steer")]}


def api_design_read(body):
    """A pasted link: what it says, the motors it is probably for, and its checks."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    b = body or {}
    url, mech = str(b.get("url") or "").strip(), str(b.get("mechanism") or "").strip()
    try:
        d = designlinks.parse(url)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    inv = _design_inventory()
    motors = b.get("motors")
    mech = mech or designcheck.default_name(d)
    if motors is None and d["kind"] not in ("drivetrain", "gearing"):
        motors = designcheck.suggest_motors(d, inv, mech)
    out = _design_out(url, mech, motors, inv, designcheck.from_log(b.get("log")) if b.get("log") else {})
    out["ok"] = "error" not in out
    return out


def api_logs(query=None):
    """The .wpilog files (and REVLib's .revlog files, which only tune) in a folder, newest first."""
    folder = os.path.expanduser((query or {}).get("folder") or "")
    if not folder or not os.path.isdir(folder):
        return {"ok": False, "error": "Not a folder: " + folder}
    files = []
    for name in os.listdir(folder):
        if wpilog.is_log(name) or name.lower().endswith(".revlog"):
            full = os.path.join(folder, name)
            files.append({"name": name, "path": full, "size": os.path.getsize(full),
                          "mtime": os.path.getmtime(full), "kind": "wpilog" if wpilog.is_log(name) else "revlog"})
    files.sort(key=lambda f: -f["mtime"])
    return {"ok": True, "folder": folder, "files": files[:200]}


def api_browse(query=None):
    """12-10: one folder of this laptop, for the page's log folder browser: its sub-folders, the logs
    in it, and the places logs usually are (:mod:`logbrowse`)."""
    from . import logbrowse

    return dict(logbrowse.listing((query or {}).get("folder") or ""), places=logbrowse.places())


BACKLASH_PER_DAY, BACKLASH_RUNS_MAX = 6, 240
_SLACK = {}   # {(kind, run file): its slack}: a saved run never changes, and reading one in full is slow


def api_buildquality(query=None):
    """Decision 284: what the robot's records say about how it's built. The saved runs (backlash
    growing) and every battery measurement always, and the newest match logs (``newest`` of them, 10
    by default): the ones pulled off this robot, or those in ``folder`` when one is given.

    Decision 422: a log is read once, by After the match (postmatch.read_match, kept), and both screens
    judge that one read. They used to read the same file twice, each its own way (this one without REV's
    or the Driver Station's log beside it), so the same match could say two things."""
    from . import buildquality as BQ
    from . import postmatch as PM

    robot = S.project.name if S.project else None
    wmap = _log_map() or {}       # with each CAN ID's name, so a SPARK in REV's own log is named (decision 427)
    q = query or {}
    folder = os.path.expanduser(q.get("folder") or "")
    if folder and not os.path.isdir(folder):
        return {"ok": False, "error": "Not a folder: " + folder}
    try:
        newest = max(1, min(12, int(q.get("newest") or 10)))
    except ValueError:
        newest = 10
    reads, bad, labels = [], [], []
    paths = PM.local_logs(folder or (PM.cache_dir(robot) if robot else ""), newest)
    for p in sorted(paths, key=os.path.getmtime):       # oldest first, as After the match judges them
        try:
            m = PM.read_match(p, wmap)
            reads.append(m["bq"])
            labels.append(m["label"])
        except Exception as e:  # noqa: BLE001 - one unreadable log never hides the rest
            bad.append(f"{os.path.basename(p)}: {e}")

    def steer(doc):
        ch, out = doc.get("channels") or {}, {}
        for i, name in enumerate((doc.get("robot") or {}).get("modules") or []):
            sp, ab, mo = ch.get(f"m{i}.sp"), ch.get(f"m{i}.steer"), ch.get(f"m{i}.motor")
            if sp and ab and mo and ch.get("t"):
                out[name] = advisor.steer_backlash(ch["t"], sp, ab, mo)
        return out

    def drive(doc):
        return {n: m.get("wheel_deg") for n, m in (advisor.drive_backlash_report(doc).get("modules") or {}).items()}

    # Decision 416: every session's slack runs for this robot, at most BACKLASH_PER_DAY of each test from one
    # day (a busy day used to be the whole window), and a run is read in full once, not on every visit.
    per_day, rows = {}, []
    for r in runs.list_runs(None, robot=robot, real=True, test=("steer_step", "drive_backlash", "system_id"),
                            where=lambda r: r.get("outcome") == "DONE"):
        k = (r.get("test"), str(r.get("saved") or "")[:8])
        per_day[k] = per_day.get(k, 0) + 1
        if per_day[k] <= BACKLASH_PER_DAY and len(rows) < BACKLASH_RUNS_MAX:
            rows.append(r)

    def once(kind, fn):
        def go(stub):
            key = (kind, stub["_file"])
            if key not in _SLACK:
                if len(_SLACK) > 4000:
                    _SLACK.clear()
                _SLACK[key] = fn(runs.load(stub["_file"]))
            return _SLACK[key]
        return go
    backlash = BQ.judge_backlash(rows, lambda f: {"_file": f}, once("steer", steer), once("drive", drive),
                                 once("mech", BQ.system_backlash))
    rep = BQ.report(reads, _battery_entries(), backlash, wmap)
    rep.update(folder=folder, unreadable=bad, robot=robot)
    rep["read"].update(source="folder" if folder else "robot", labels=labels)
    return rep


def api_logsummary(query=None):
    path = (query or {}).get("file") or ""
    rep = logsummary.summarize(_log_series(path), S.wiring_map())
    rep["ok"] = True
    rep["file"] = path
    b = rep.get("battery") or {}
    # Decision 441: the simulator's battery isn't one (After the match already leaves it out).
    if b.get("id") and b.get("fit") and not rep.get("simulated"):
        mtime = os.path.getmtime(path)
        runs.battery_ledger_add(f"{os.path.basename(path)}:{int(mtime)}", time.strftime("%Y%m%d-%H%M%S",
                                time.localtime(mtime)), b["id"], b["fit"], "match log " + os.path.basename(path))
    return rep


def _battery_entries():
    """Every battery measurement: saved runs that knew their battery, then match logs. From the runs'
    summaries (decision 212): each run was read in full a second time here, 0.7 s for 77 runs."""
    out = []
    # Decision 258: a battery renamed to its year and number ("5" -> "2025-5") keeps its history.
    ren = ((S.project.data.get("slothtune.json") or {}).get("batteryRenames") or {}) if S.project else {}
    name = lambda bid: ren.get(str(bid), bid) if bid is not None else bid  # noqa: E731
    # Decision 416: every run that knew its battery, not those among the newest 400 files.
    for r in runs.list_runs(None, where=lambda r: not r["practice"] and r.get("battery") and r.get("battery_fit")):
        out.append((r.get("saved"), name(r.get("battery")), r.get("battery_fit"), f"{r.get('test')} run"))
    for e in runs.battery_ledger().values():
        out.append((e.get("when"), name(e.get("id")), e.get("fit"), e.get("source")))
    return out


def _battery_rows(live):
    """Every battery on the list (and any measured since it left), with its latest grade."""
    options = live.get("battery_options") or []
    if not options and S.project:
        options = [str(b) for b in (S.project.data.get("slothtune.json") or {}).get("batteries") or []]
    options = options or [str(i) for i in range(1, 13)]
    hist = battery.history(_battery_entries())
    if battery.BORROWED not in options:
        options = list(options) + [battery.BORROWED]
    rows = []
    for bid in list(options) + [b for b in hist if b not in options]:
        h = hist.get(bid) or []
        last = h[-1] if h else {}
        rows.append({"id": bid, "listed": bid in options, "status": last.get("status"), "mohm": last.get("mohm"),
                     "v_rest": last.get("v_rest"), "when": last.get("when"), "source": last.get("source"),
                     "n": len(h), "trend": [x["mohm"] for x in h[-12:]]})
    return rows, hist


def _grades_stale(rows):
    grades = battery.grades_for_robot(rows)
    saved = (S.project.data.get("slothtune.json") or {}).get("batteryGrades") if S.project else None
    return grades, bool(S.project) and bool(grades) and grades != (saved or {})


def api_battery(_query=None):
    """Which battery is in, the choices, and every battery's measured sag over time."""
    t0 = time.perf_counter()
    live = S.link.live() if S.link and S.link.is_connected() else {}
    t1 = time.perf_counter()
    rows, hist = _battery_rows(live)
    t2 = time.perf_counter()
    current = live.get("battery_id") or ""
    grades, stale = _grades_stale(rows)
    t3 = time.perf_counter()
    if t3 - t0 > 1.0:
        # Decision 240 (12-05: /api/battery took 2-9 s six times, 0.02 s when timed by hand): which part.
        _note(f"/api/battery took {t3 - t0:.2f} s: robot live {t1 - t0:.2f}, rows {t2 - t1:.2f}, grades {t3 - t2:.2f}")
    return {"ok": True, "connected": bool(live), "id": current,
            # What the robot shows on Elastic comes from slothtune.json: offer to send newer grades.
            "robot_grades": grades, "robot_grades_stale": stale,
            "rest_v": live.get("battery_rest"), "batteries": rows, "robot_path": battery.robot_path_suspect(hist),
            # Decision 340: fresh before a match, from the robot's own record of the battery's use.
            "fresh": battery.fresh_verdict(current, live.get("battery_rest"), live.get("battery_fresh")) if live else None,
            "fresh_v": battery.REST_FULL_V,
            "next": battery.suggest_next(rows, current),
            "good_max_mohm": battery.GOOD_MAX_OHM * 1000, "practice_max_mohm": battery.PRACTICE_MAX_OHM * 1000,
            "datasheet": battery.ES17_12}


def _budget_battery():
    """``(r_ohm, words)`` the current budget plans with: the battery in now, or the team's typical one
    (brownout.battery_for_budget); ``(None, None)``: a good one assumed."""
    try:
        live = S.link.live() if S.link and S.link.is_connected() else {}
        return brownout.battery_for_budget(_battery_rows(live)[0], live.get("battery_id"))
    except Exception:  # noqa: BLE001 - no battery data: plan with a good battery
        return None, None


def api_brownout(query=None):
    """Decision 338: the current budget, with no robot needed; ``floor`` is a what-if floor in volts.
    With the sag tests already run on this robot (decision 342), newest first."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    S.reload_project()
    try:
        floor = float((query or {}).get("floor") or 0) or None
    except ValueError:
        floor = None
    r, words = _budget_battery()
    out = brownout.budget(S.project, r, words, floor=floor)
    out["saved_floor_v"] = brownout.floor_v(S.project)
    out["sag_runs"] = [{"file": x["file"], "saved": x.get("saved"), "env": x.get("env"), "outcome": x.get("outcome"),
                        "battery": x.get("battery")}
                       for x in runs.list_runs(5, where=lambda x: x.get("sag") and x.get("robot") in (None, S.project.name))]
    return out


def api_brownout_sag(query=None):
    """Decision 342: what one sag test measured, against the budget's prediction for the same start."""
    name = (query or {}).get("run") or ""
    if not name:
        return {"ok": False, "error": "Which run?"}
    try:
        doc = runs.load(name)
    except (OSError, ValueError) as e:
        return {"ok": False, "error": f"Couldn't read that run: {e}"}
    try:
        floor = float((query or {}).get("floor") or 0) or None
    except ValueError:
        floor = None
    rep = brownout.sag_report(doc, S.project, floor=floor)
    rep["file"] = name
    return rep


# ---------------------------------------------------------------- where to start, what next

def _setup_ctx():
    if S.project:
        S.reload_project()
    try:
        stale = _grades_stale(_battery_rows({})[0])[1]
    except Exception:  # noqa: BLE001 - no battery data is not a reason to fail the plan
        stale = False
    try:
        measured = _measured_motor()[0] if S.project else None
    except Exception:  # noqa: BLE001 - a run that won't analyze leaves the inventory as coded
        measured = None
    return setup_plans.gather(S.project, link=S.link, battery_grades_stale=stale, measured=measured)


def _session_now():
    try:
        return session.Record.current()
    except session.SessionError:
        return None


def _day_states(rec):
    """Every step's state for the robot picked at the top (decision 146: one record, progress.py),
    the newest session's checks copied in. A simulator session's own practice results never show as
    done (decision 158): Day shows the robot's record, and says it is practice."""
    robot = S.project.name if S.project else None
    if rec is not None and rec.sim:
        return session.states(None, detail=True, robot=robot) if robot else {}
    if rec is not None and not robot:
        return session.states(rec, detail=True)
    return session.states(rec if rec is not None and rec.data.get("project") == robot else None,
                          detail=True, robot=robot)


def api_day(_=None):
    """The Day page: today's session (the newest record), every step by stage, the next one."""
    rec = _session_now()
    d = stages.day(rec, _day_states(rec))
    if d["session"] and d["session"].get("started"):
        from . import bringup as bu
        d["session"]["started_text"] = bu._local_and_utc(d["session"]["started"])
        # On this laptop's calendar: a session from another day is the last one, not today's.
        d["session"]["today"] = time.strftime("%Y-%m-%d", time.localtime(d["session"]["started"])) == time.strftime("%Y-%m-%d")
    d["project"] = S.project.name if S.project else None
    # Decision 158: in the simulator every progress view says "Practice: doesn't count", and its counts
    # are the robot's record. The page asks App.practice(); this is the same answer, for the record.
    d["practice"] = _in_sim() or (S.target == "sim" and bool(S.link and S.link.is_connected()))
    return d


def api_setup(query=None):
    """A tool's checklist: ``?tab=calibrate`` (config, motors, wiring, controllers), or every tool."""
    tab = (query or {}).get("tab") or ""
    ctx = _setup_ctx()
    if tab:
        if tab not in setup_plans.TOOLS:
            return {"ok": False, "error": f"No checklist for {tab}."}
        plan = setup_plans.with_order(tab, ctx)
        _steps_from_tools({tab: plan}, ctx)
        return dict(plan, ok=True, tab=tab)
    plans = {t: fn(ctx) for t, fn in setup_plans.TOOLS.items()}
    out = {t: setup_plans.with_order(t, ctx, plans) for t in plans}
    _steps_from_tools(out, ctx)
    return {"ok": True, "tools": out}


def _steps_from_tools(plans, ctx):
    """A tool job that is one of Day's steps and found done by its own evidence (every controller
    heard, every PDH port found) is recorded in the robot's one record, so Day shows it too. Never
    from the simulator."""
    if not S.project or _in_sim():
        return
    have = progress.step_states(ctx.get("prog"))
    for tab, plan in plans.items():
        for sid in setup_plans.steps_found(tab, plan):
            if (have.get(sid) or {}).get("verdict") not in progress.DONE:
                progress.set_step(S.project.name, sid, "pass", "tool")
                have[sid] = {"verdict": "pass"}


def _parts():
    return (progress.load(S.project.name) if S.project else {}).get("parts") or {}


def api_parts(_query=None):
    """What can be redone on its own, the choices for each, and the ones already started."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    tune = S.project.data.get("slothtune.json") or {}
    picks = {"module": S.project.module_names(),
             "motor": [d["name"] for d in wiring.discover(S.project) if d["kind"] == "controller"],
             "camera": [str(c) for c in (tune.get("vision") or {}).get("cameras") or []] or ["front"],
             # The mechanisms the robot registers, else the ones its code registers.
             "system": [s["name"] for s in (S.link.systems() if S.link and S.link.is_connected() else [])]
             or sorted(systems.in_code(S.project))}
    kinds = [{"kind": k, "title": v["title"], "when": v["when"], "choices": picks.get(v["pick"]) if v["pick"] else None}
             for k, v in setup_plans.PARTS.items()]
    active = []
    ctx = None
    for key, p in sorted(_parts().items(), key=lambda kv: kv[1].get("started", ""), reverse=True):
        kind, _, which = key.partition(":")
        if kind not in setup_plans.PARTS:
            continue
        ctx = ctx or _setup_ctx()
        plan = setup_plans.part_plan(kind, which, ctx, p.get("started", ""))
        active.append({"kind": kind, "which": which, "started": p.get("started"), "done": plan["done"], "of": plan["of"],
                       "title": plan["title"]})
    return {"ok": True, "kinds": kinds, "active": active}


def api_part_plan(query=None):
    q = query or {}
    kind, which = q.get("kind") or "", q.get("which") or ""
    if kind not in setup_plans.PARTS:
        return {"ok": False, "error": "Which part?"}
    p = _parts().get(setup_plans.part_key(kind, which))
    if not p:
        # Not started: the checklist as it would be, with nothing counted (a start far in the future).
        plan = setup_plans.part_plan(kind, which, _setup_ctx(), "99999999-999999")
        return dict(plan, ok=True, kind=kind, which=which, started=None, preview=True)
    plan = setup_plans.part_plan(kind, which, _setup_ctx(), p["started"])
    return dict(plan, ok=True, kind=kind, which=which, started=p["started"], marks=p.get("marks") or {})


def api_part_start(body):
    b = body or {}
    kind, which = b.get("kind") or "", str(b.get("which") or "")
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    if kind not in setup_plans.PARTS:
        return {"ok": False, "error": "Which part?"}
    if setup_plans.PARTS[kind]["pick"] and not which:
        return {"ok": False, "error": f"Which {setup_plans.PARTS[kind]['pick']}?"}
    # Starting again starts over: only what is done from now on counts.
    key = setup_plans.part_key(kind, which)
    progress.change(S.project.name, lambda p: p.setdefault("parts", {}).__setitem__(
        key, {"started": setup_plans.stamp(), "marks": {}}))
    return api_part_plan({"kind": kind, "which": which})


def _watch_robot_messages():
    """Counts what the robot reports while the page is open: its alerts twice a second, and its
    console, read in the background from a real roboRIO (the simulator has none to read)."""
    now = time.monotonic()
    if not (S.link and S.link.is_connected()) or now - S.alerts_at < 0.5:
        return
    S.alerts_at = now
    try:
        S.robotlog.alerts(S.link.alerts())
    except Exception:  # noqa: BLE001 - the counts are a convenience; never break the live view
        pass
    if _in_sim():
        return
    host = S.link.connected_to()
    if host and (S.console is None or S.console.host != host):
        if S.console:
            S.console.stop()
        S.console = robotlog.ConsoleWatch(host, S.robotlog)


def api_robotlog(_query=None):
    """Each distinct error and warning the robot has reported since the counts were cleared, with
    how often and how recently."""
    connected = bool(S.link and S.link.is_connected())
    console = ("the simulator has no console to read" if connected and _in_sim()
               else S.console.state if S.console else "not connected")
    # Decision 736: a message the tool knows carries what it means and the problems to walk through.
    msgs = S.robotlog.summary()
    titles = {s["id"]: s["title"] for s in diagnose.SYMPTOMS}
    for m in msgs:
        k = watch.known(m.get("text"), titles)
        if k:
            m["known"] = k
    return {"ok": True, "connected": connected, "console": console,
            "since_s": round(time.time() - S.robotlog.since), "recent_s": robotlog.RECENT_S,
            "messages": msgs}


_CAN_IDS = {}       # {project path: (when read, {CAN ID: motor name})}: the code is not parsed four times a second


def _can_ids():
    """Which CAN ID is which motor controller, from the robot's code (kept for half a minute)."""
    if not S.project:
        return {}
    kept = _CAN_IDS.get(S.project.path)
    if not kept or time.time() - kept[0] > 30:
        kept = _CAN_IDS[S.project.path] = (time.time(), {
            d["can_id"]: d["name"] for d in wiring.discover(S.project)
            if d.get("kind") == "controller" and d.get("can_id") is not None})
    return kept[1]


def _can_heard(live):
    """Decisions 428, 429: the robot's CAN listener, each device by its motor's name (canheard.state)."""
    from . import canheard as CH

    return CH.state((live or {}).get("can_heard"), (live or {}).get("can_quiet"), _can_ids())


def _wiring_snapshot():
    """The live robot as the wiring diagnosis reads it; empty without a robot."""
    if not (S.link and S.link.is_connected()):
        return {}
    live = S.link.live()
    return {"motors": live.get("motors"), "can": live.get("can"), "can_buses": live.get("can_buses"),
            "pdh": live.get("pdh"), "feed_r": S.feed_resistances(),
            "sticky": live.get("sticky"), "health": live.get("health"),       # decisions 430, 431
            "heard": _can_heard(live)}                                        # decisions 428, 429


def api_watch(_query=None):
    """Troubleshoot's live watch: what the robot keeps reporting, its live checks and the wiring's
    live diagnosis, as a short list of what might be wrong (watch.py). Cheap: no network check."""
    connected = bool(S.link and S.link.is_connected())
    if not connected:
        return {"ok": True, "connected": False, "items": [], "hidden": 0}
    wf = []
    if S.project:
        try:
            wf = wiring.diagnose(S.wiring_map(), _wiring_snapshot())
        except Exception:  # noqa: BLE001 - a map the diagnosis can't read: the other sources still count
            _note("watch: the wiring diagnosis failed: " + traceback.format_exc())
    try:
        radio = S.link.radio() if hasattr(S.link, "radio") else None
    except Exception:  # noqa: BLE001 - an older robot without the radio topics
        radio = None
    r = watch.suggestions(S.robotlog.summary(), list(S.flags), wf, radio=radio)
    return dict(r, ok=True, connected=True, sim=_in_sim(),
                console=S.console.state if S.console else "not connected", when=time.strftime("%I:%M:%S %p").lstrip("0"))


def api_systems(_query=None):
    """The Systems tab: the robot's subsystems and their motors and sensors, and each mechanism the
    code registers with its live state, its settings, its physics and its safe test."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    connected = bool(S.link and S.link.is_connected())
    reg = S.link.systems() if connected else []
    cfg = systems.settings(S.project)
    design = wiring._design(S.project)
    from . import mechshape
    # Decision 409: a mechanism whose saved holding or limits table was made from numbers changed since.
    behind = mechshape.stale(S.project.data.get("slothtune.json") or {})
    out = []
    for r in reg + _planned_systems(cfg, reg):
        entry = cfg.get(r["name"]) or {}
        try:
            phys, err = systems.physics(entry, r.get("kind")), None
        except ValueError as e:
            phys, err = None, str(e)
        from . import mechanics
        out.append(dict(r, settings=entry, physics=phys, physics_error=err, plan=systems.plan(entry, r),
                        feedforward=mechanics.feedforward(phys) if phys else None,
                        scale=systems.scale(entry, r.get("units"), phys), stale=behind.get(r["name"]),
                        # Decision 300: what the code and design file already give, to start from.
                        starter=None if phys else systems.starter(S.project, r, design)))
    # Game pieces by current: each sensor and hold with the mechanism it belongs to (by name, or
    # by its motor).
    pieces = S.link.pieces() if connected else []
    holds = S.link.holds() if connected else []
    for p in pieces:
        if not p["system"]:
            p["system"] = next((r["name"] for r in reg if p["motor"] in r.get("motors", [])), "")
    for h in holds:
        h["system"] = next((r["name"] for r in reg if h["motor"] in r.get("motors", [])), "")
    tune = S.project.data.get("slothtune.json") or {}
    return {"ok": True, "connected": connected, "groups": systems.groups(S.project, design, reg),
            "systems": out, "motors": mechanics_motors(), "pieces": pieces, "holds": holds,
            # Decisions 409, 410: the robot's frame and keep-out zones, for each mechanism's shape.
            "frame": tune.get("frame") or {}, "keepouts": tune.get("keepouts") or []}


def _planned_systems(cfg, reg):
    """Decision 409: mechanisms slothtune.json gives a shape that the robot's code doesn't register
    (not yet, or the robot isn't connected), as the robot would list them: a mechanism can be drawn,
    weighed and given limits before its code exists. Nothing can run on one."""
    from . import mechshape
    have = {r["name"] for r in reg}
    out = []
    for name, entry in (cfg or {}).items():
        shape = mechshape.shape_of(entry)
        if name in have or not shape:
            continue
        lift = shape["type"] == "lift"
        out.append({"index": None, "name": name, "kind": "ELEVATOR" if lift else "PIVOT",
                    "units": entry.get("units") or shape.get("units") or ("m" if lift else "deg"), "motors": [],
                    "position": None, "velocity": None, "goal": None, "min": entry.get("min"), "max": entry.get("max"),
                    "max_velocity": entry.get("maxVelocity"), "max_accel": entry.get("maxAccel"), "limits_from": "",
                    "gains": {}, "control": "", "homed": True, "model": None, "planned": True})
    return out


# Decision 411: a saved run's map of holding volts, by its file (a saved run never changes).
_HOLD_MAPS = {}


def _measured_hold(name, data, reg):
    """Decision 411: what the newest measuring run of this mechanism on this robot says of the volts
    that hold it, beside its shape (:func:`mechshape.measured`). A run that stopped before its sweeps
    has no map, so the few newest are tried. Never the simulator's or a practice run's. None without
    one."""
    from . import holdmap, mechshape
    robot = getattr(S.project, "name", None)
    if not robot:
        return None
    for s in runs.newest("system_id", robot=robot, system=name, limit=4):
        if s["file"] not in _HOLD_MAPS:
            try:
                _HOLD_MAPS[s["file"]] = holdmap.measure(runs.load(s["file"]))
            except (OSError, ValueError):
                _HOLD_MAPS[s["file"]] = {"ok": False, "why": "The run's file couldn't be read."}
        m = _HOLD_MAPS[s["file"]]
        if m.get("ok"):
            stamp = str(s.get("saved") or "")
            when = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}" if stamp[:8].isdigit() else ""
            return dict(mechshape.measured(name, data, reg, m, when), file=s["file"], env=s.get("env"))
    return None


def api_systems_shape(body):
    """Decisions 409, 410, 413: what a mechanism's shape says (its drawing from the side, the volts that
    hold it across its travel, what the keep-out zones allow), from slothtune.json with the page's
    unsaved numbers laid over it: ``shapes`` (every mechanism's typed shape, so an arm can be planned on
    a lift before either is saved), ``frame``, ``keepouts``, and this mechanism's ``settings``. With
    ``save`` it also lists the edits a save would write (``edits``): the page shows them before any is
    made; with ``table`` "shape" as well, a holding table measured on the robot gives way to the
    shape's (the page's way back). ``measured`` is what the newest measuring run says of its holding
    volts (decision 411). Nothing is saved here and nothing moves."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    import copy
    from . import mechshape
    b = body or {}
    name = b.get("name")
    if not isinstance(name, str) or not name:
        return {"ok": False, "error": "Which mechanism?"}
    saved = S.project.data.get("slothtune.json") or {}
    data = copy.deepcopy(saved)
    entries = data.setdefault("systems", {})
    entry = dict(entries.get(name) or {})
    if isinstance(b.get("settings"), dict):
        entry.update({k: v for k, v in b["settings"].items() if v not in (None, "")})
    entries[name] = entry
    for n, sh in (b.get("shapes") if isinstance(b.get("shapes"), dict) else {}).items():
        if isinstance(n, str) and isinstance(sh, dict):
            entries[n] = dict(entries.get(n) or {}, shape=sh)
    if isinstance(b.get("frame"), dict):
        data["frame"] = b["frame"]
    if isinstance(b.get("keepouts"), list):
        data["keepouts"] = b["keepouts"]
    reg = live = _cad_registered()
    if name not in reg and b.get("units"):
        reg = dict(reg, **{name: {"name": name, "kind": b.get("kind", ""), "units": b["units"]}})
    readings = b.get("readings") if isinstance(b.get("readings"), dict) else None
    out = mechshape.report(name, data, reg, readings)
    if out.get("ok"):
        # Where each one is now, when the robot says: the page's "Where it is now".
        out["live"] = {n: reg[n]["position"] for n in out["names"]
                       if isinstance((reg.get(n) or {}).get("position"), (int, float)) and math.isfinite(reg[n]["position"])}
        out["saved_table"] = (entries[name].get("gravity") or {}).get("source")
        out["saved_measured"] = (entries[name].get("gravity") or {}).get("measured")
        # Decision 456: whether the robot's code has loaded the tables the file holds. It reads the file
        # once, when it starts, so a table saved since then is in the file and not yet on the robot.
        out["robot_tables"] = {}
        for n in out["names"]:
            if n in live:
                use = mechshape.robot_loaded((saved.get("systems") or {}).get(n), live[n].get("tables"))
                if use is not None:
                    out["robot_tables"][n] = use
        try:
            out["measured"] = _measured_hold(name, data, reg)
        except Exception as e:  # noqa: BLE001 - optional: a run that can't be read never costs the view
            out["measured"] = {"ok": False, "why": f"The measuring run couldn't be read ({type(e).__name__})."}
        if b.get("save"):
            # This mechanism's unsaved settings (its physics) are the Systems tab's own Save: left out here.
            typed = entries[name].get("shape")
            entries[name] = dict(saved.get("systems", {}).get(name) or {}, **({"shape": typed} if typed else {}))
            out["edits"] = mechshape.save_edits(data, saved, _cad_registered(), readings,
                                                replace=(name,) if b.get("table") == "shape" else ())
    return out


# Decision 412: a saved run read as a second-order answer, by its file (a saved run never changes),
# the pod asked for, and the measuring run a mechanism's step test is compared with. A reading takes
# most of a second, so it is made when the page asks and kept.
_RESPONSES = {}
NOT_READ = "Only a steering step test, a mechanism's step test and its measuring run are read this way."


def _model_basis(doc):
    """The measured model a mechanism's step test is compared with: ``(basis, file)`` of its newest
    measuring run on the same robot that has a model, the simulator's for a simulator's run and never
    for a robot's. ``(None, None)`` without one."""
    name = systems._system_note(doc)[0]
    sim = doc.get("env") == "SIM"
    for s in runs.newest("system_id", robot=(doc.get("robot") or {}).get("name"), system=name, real=False, limit=8):
        if s.get("practice") or (s.get("env") == "SIM") != sim:
            continue
        try:
            basis = (runs.load(s["file"]).get("report") or {}).get("basis")
        except (OSError, ValueError):
            continue
        if basis and (basis.get("model") or {}).get("kA"):
            return basis, s["file"]
    return None, None


def _response_file(q):
    """The run a request names: its ``file``, or the newest step test (``kind`` "model": measuring
    run) of the mechanism ``system`` on this project's robot. None when there is none."""
    if q.get("file"):
        return os.path.basename(str(q["file"]))
    if not q.get("system"):
        return None
    robot = getattr(S.project, "name", None)
    test = "system_id" if q.get("kind") == "model" else "system_step"
    found = [s for s in runs.newest(test, robot=robot, system=str(q["system"]), real=False, limit=6) if not s.get("practice")]
    return found[0]["file"] if robot and found else None


def _response(file, pod=""):
    """``(reading, basis)`` for a saved run: :mod:`response`'s reading of it, and for a mechanism the
    measured model it was compared with."""
    doc = runs.load(file)
    test = doc.get("test")
    basis, bfile = _model_basis(doc) if test == "system_step" else (None, None)
    if test == "system_id":
        basis = (doc.get("report") or {}).get("basis")
    key = (file, pod or "", bfile)
    if key not in _RESPONSES:
        if len(_RESPONSES) > 60:
            _RESPONSES.clear()
        if test == "steer_step":
            out = response.steer(advisor.pod_doc(doc, pod) if pod else doc)
        elif test == "system_step":
            out = response.mechanism(doc, basis)
        elif test == "system_id":
            out = response.model(doc.get("report") or {})
        else:
            out = {"ok": False, "why": NOT_READ}
        _RESPONSES[key] = dict(out, file=file, model_file=bfile, env=doc.get("env"), practice=bool(doc.get("practice")))
    return _RESPONSES[key], basis


def api_response(query=None):
    """Decision 412: the second-order reading of a saved run (optional, made when asked for)."""
    q = query or {}
    file = _response_file(q)
    if not file:
        return {"ok": False, "why": "No step test of it has been saved yet: run one, then ask again."}
    try:
        return _response(file, str(q.get("pod") or ""))[0]
    except (OSError, ValueError):
        return {"ok": False, "why": "The run's file couldn't be read."}


def api_response_design(body):
    """Decision 412: kP and kD for a wanted answer (settle within ``settle_s``, at most
    ``overshoot_pct`` of overshoot), from a steering run's own reading or a mechanism's measured
    model. Nothing is sent: the page shows the numbers and offers them."""
    b = body or {}
    file = _response_file(b)
    if not file:
        return {"ok": False, "why": "No run to work from."}

    def num(k):
        try:
            v = float(b.get(k))
        except (TypeError, ValueError):
            return None
        return v if math.isfinite(v) else None

    settle, over = num("settle_s"), num("overshoot_pct")
    if settle is None:
        return {"ok": False, "why": "Say how long a step may take to settle, in seconds."}
    try:
        reading, basis = _response(file, str(b.get("pod") or ""))
    except (OSError, ValueError):
        return {"ok": False, "why": "The run's file couldn't be read."}
    if reading.get("test") == "steer_step":
        return response.design_steer(reading, settle, over)
    if reading.get("test") in ("system_step", "system_id"):
        if not basis:
            return {"ok": False, "why": "It has no measured model yet: measure it once (Auto-tune, measure then compute)."}
        return response.design_mechanism(basis, settle, over)
    return {"ok": False, "why": reading.get("why") or NOT_READ}


def api_systems_tables(body):
    """Decision 409: a mechanism's saved holding and limits tables are worked out from its physics, its
    travel and the shapes around it, so a save that changes any of those has to write the tables that
    follow, or the robot keeps looking up old ones. ``writing`` is what the page is about to write to
    slothtune.json (``{mechanism: {key: value}}``); the answer is the other edits that go with it, for
    the same preview. Nothing is saved here."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    import copy
    from . import mechshape
    writing = (body or {}).get("writing")
    writing = {n: keys for n, keys in (writing if isinstance(writing, dict) else {}).items()
               if isinstance(n, str) and isinstance(keys, dict)}
    saved = S.project.data.get("slothtune.json") or {}
    data = copy.deepcopy(saved)
    entries = data.setdefault("systems", {})
    for n, keys in writing.items():
        # A number is written short (yagslcfg._fmt): the tables are marked with what the file will hold.
        entries[n] = dict(entries.get(n) or {}, **{k: float(yagslcfg._fmt(v)) if isinstance(v, float) else v
                                                   for k, v in keys.items()})
    mine = {(n, k) for n, keys in writing.items() for k in keys}
    edits = [e for e in mechshape.save_edits(data, saved, _cad_registered())
             if not (len(e["path"]) == 3 and e["path"][0] == "systems" and (e["path"][1], e["path"][2]) in mine)]
    return {"ok": True, "edits": edits}


def mechanics_motors():
    from . import mechanics
    return sorted(mechanics.MOTORS)


def api_systems_physics(body):
    """A mechanism's physics and safe test from a ReCalc or AMBcalc link or typed numbers, before saving."""
    b = body or {}
    entry = {k: v for k, v in (b.get("settings") or {}).items() if v not in (None, "")}
    registered = next((r for r in (S.link.systems() if S.link and S.link.is_connected() else [])
                       if r["name"] == b.get("name")), {"name": b.get("name"), "kind": b.get("kind", ""),
                                                         "units": b.get("units", "")})
    try:
        phys = systems.physics(entry, registered.get("kind"))
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    from . import mechanics
    return {"ok": True, "physics": phys, "feedforward": mechanics.feedforward(phys) if phys else None,
            "plan": systems.plan(entry, registered), "scale": systems.scale(entry, registered.get("units"), phys)}


def api_leds_patterns(_):
    """What Live's "Try a pattern" offers: every Blinkin pattern by name, and a strip's tries."""
    return {"ok": True, **leds.patterns()}


def api_leds_try(body):
    """Shows a pattern on one LED device for a few seconds, then the robot hands it back to the
    team's code; an empty pattern hands it back now (the Live tab's Try a pattern)."""
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    body = body or {}
    name = str(body.get("name") or "")
    if not name:
        return {"ok": False, "error": "Pick the LED device."}
    try:
        seconds = float(body.get("seconds") or leds.DEFAULT_TRY_S)
    except (TypeError, ValueError):
        seconds = leds.DEFAULT_TRY_S
    seconds = max(1.0, min(float(C.LEDS_MAX_TRY_S), seconds))
    msg = S.link.try_led(name, str(body.get("pattern") or ""), seconds)
    bad = msg.startswith(("No answer", "Ignored", "Not during", "The robot code has no", "A Blinkin pattern", "A strip's"))
    return {"ok": not bad, "message": msg}


def api_motors_clear_sticky(_body):
    """Clears every sticky fault on the robot (the Wiring tab's button)."""
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    msg = S.link.clear_sticky()
    ok = not msg.startswith(("No answer", "Ignored"))
    if ok:
        _case_add("faults", said=str(msg)[:160])   # decision 464
    return {"ok": ok, "message": msg}


_MEASURED = {}   # (robot project, mechanism) -> the model its last measuring run found, this session


def api_models(_query=None):
    """Decision 296 (Calibrate, Model constants): every mechanism's model three ways - saved in
    slothtune.json (systems.<name>.model), as the robot loaded it at startup (its Model topic), and
    as its last measuring run found it this session - and the robot's own constants (weight, moment
    of inertia, wheel size) with where each came from."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    t = S.sys_autotune
    rep = getattr(t, "report", None) or {}
    if rep.get("model_save") and getattr(t, "name", None):
        _MEASURED[(S.project.name, t.name)] = rep["model_save"]
    tune = S.project.tune or {}
    saved = {n: (e or {}).get("model") for n, e in (tune.get("systems") or {}).items() if isinstance((e or {}).get("model"), dict)}
    connected = bool(S.link and S.link.is_connected())
    robot, kinds = {}, {}
    if connected:
        try:
            for s in S.link.systems():
                robot[s["name"]] = s.get("model")
                kinds[s["name"]] = s.get("kind")
        except Exception:  # noqa: BLE001 - robot code too old to say: the files still answer
            pass
    measured = {n: v for (p, n), v in _MEASURED.items() if p == S.project.name}
    # Every mechanism set up in Systems is listed, measured or not, as the Calibrate job counts them.
    names = list(dict.fromkeys([*robot, *(tune.get("systems") or {}), *measured]))
    mass, mass_from = S.project.mass()
    moi, moi_from = S.project.moi()
    try:
        wheel = S.project.wheel_d_in()
    except Exception:  # noqa: BLE001 - no wheel in the files
        wheel = None
    return {"ok": True, "connected": connected,
            "systems": [{"name": n, "kind": kinds.get(n), "saved": saved.get(n), "robot": robot.get(n),
                         "registered": n in robot, "measured": measured.get(n)} for n in names],
            "robot": {"mass_kg": mass, "mass_from": mass_from, "moi": moi, "moi_from": moi_from, "wheel_in": wheel}}


# ---------------------------------------------------------------- decision 313: physics from the CAD

def _cad_file():
    return paths.data("cad", re.sub(r"[^A-Za-z0-9 _.-]+", "", S.project.name) or "robot", "import.json")


def _cad_doc():
    try:
        with open(_cad_file(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _cad_save(doc):
    f = _cad_file()
    keep.write_json(f, doc, indent=1)


def _cad_registered():
    """The robot's registered mechanisms now (name -> its registration), when connected."""
    if not (S.link and S.link.is_connected()):
        return {}
    try:
        return {r["name"]: r for r in S.link.systems()}
    except Exception:  # noqa: BLE001 - robot code too old to say
        return {}


def api_cad(_query=None):
    """Decision 313: the CAD export imported for this robot, each mechanism in it matched to the code's
    (registered now, in the code's tune.system calls, or set up in slothtune.json), with the physics
    the CAD's weights give it on top of what it has (its calculator link or typed numbers, else the
    code's starter), beside the physics it has now. And the exports the project itself holds."""
    from . import cadphys, mechanics

    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    found = cadphys.in_project(S.project.path)
    reg = _cad_registered()
    kinds = dict(systems.in_code(S.project))
    kinds.update({n: r.get("kind") for n, r in reg.items()})
    cfg = systems.settings(S.project)
    for n in cfg:
        kinds.setdefault(n, None)
    out = {"ok": True, "found": [e["label"] for e in found["exports"]], "has_yaml": bool(found["yaml"]),
           "systems": kinds}
    doc = _cad_doc()
    if not doc:
        return out
    res = doc["result"]
    pairs = cadphys.match(res["mechanisms"], kinds, doc.get("match"))
    design = wiring._design(S.project)
    rows = []
    for mech in res["mechanisms"]:
        name = pairs.get(mech["key"])
        kind = mechanics._FOR_KIND.get(str(kinds.get(name) or "").upper()) if name else None
        entry = cfg.get(name) or {} if name else {}
        try:
            now = systems.physics(entry, kinds.get(name)) if name else None
        except ValueError:
            now = None
        base, starter = now, None
        if name and not base and name in reg:
            st = systems.starter(S.project, reg[name], design)
            starter = st.get("physics") if st.get("ok") else None
            base = starter
        ph = cadphys.physics(mech, base, kind, doc.get("source") or "")
        # Use saves the CAD's weights as the mechanism's "cad" numbers; one with no physics yet also
        # takes the code's starter (motor and ratio), so the weights have something to sit on.
        edits = []
        if name and ph["ok"]:
            edits.append({"file": "slothtune.json", "path": ["systems", name, "cad"], "value": ph["cad"]})
            if starter and not now:
                edits.insert(0, {"file": "slothtune.json", "path": ["systems", name, "physics"], "value": starter})
        saved = entry.get("cad") if isinstance(entry.get("cad"), dict) else None
        in_use = bool(saved and ph.get("cad") and all(saved.get(k) == ph["cad"].get(k) for k in cadphys.WEIGHT_KEYS))
        rows.append(dict({k: v for k, v in mech.items() if k != "tokens"}, system=name, cad=ph,
                         cad_ff=mechanics.feedforward(ph["physics"]) if ph["ok"] else None,
                         now=now, now_ff=mechanics.feedforward(now) if now else None, edits=edits,
                         in_use=in_use, saved_cad=saved, has_link=bool(entry.get("link")), registered=name in reg))
    mass, mass_from = S.project.mass()
    moi, moi_from = S.project.moi()
    head = cadphys._git(S.project.path, "rev-parse", "HEAD")
    out.update(imported={k: doc.get(k) for k in ("source", "when", "commit", "yaml")},
               stale=bool(head and doc.get("commit") and head.strip() != doc["commit"]),
               robot=res["robot"], warnings=res["warnings"], frame=res.get("frame"), mechanisms=rows,
               robot_now={"mass_kg": mass, "mass_from": mass_from, "moi": moi, "moi_from": moi_from})
    return out


def api_cad_import(body):
    """Reads an Onshape URDF export (one the project holds, by its place in GET /api/cad's ``found``, or
    a zip or .urdf sent as base64 ``data``) and keeps what it says for this robot."""
    from . import cadphys

    b = body or {}
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    try:
        if b.get("data"):
            raw = base64.b64decode(b["data"])
            if len(raw) > 200 * 1024 * 1024:
                return {"ok": False, "error": "That file is over 200 MB: export the assembly without its meshes, or zip only the .urdf."}
            urdf, y, src = cadphys.read(data=raw, name=os.path.basename(str(b.get("name") or "the upload")))
            if not y:
                yp = os.path.join(S.project.path, "cad", "advantagescope.yaml")
                if os.path.isfile(yp):
                    with open(yp, encoding="utf-8") as fh:
                        y = fh.read()
        else:
            exports = cadphys.in_project(S.project.path)["exports"]
            i = int(b.get("found", -1))
            if not 0 <= i < len(exports):
                return {"ok": False, "error": "That export is no longer in the project."}
            urdf, y, src = cadphys.load_export(S.project.path, exports[i])
        res = cadphys.analyze(urdf, y, src)
    except (cadphys.CadError, ValueError, OSError, KeyError) as e:
        return {"ok": False, "error": str(e)}
    old = _cad_doc() or {}
    keys = {m["key"] for m in res["mechanisms"]}
    head = cadphys._git(S.project.path, "rev-parse", "HEAD")
    _cad_save({"source": src, "when": int(time.time()), "project": S.project.path,
               "commit": head.strip() if head else None, "yaml": bool(y), "result": res,
               "match": {k: v for k, v in (old.get("match") or {}).items() if k in keys}})
    return api_cad()


def api_cad_match(body):
    """A person's pairing of a CAD mechanism with the code's (``system`` None: none of them)."""
    b = body or {}
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    doc = _cad_doc()
    if not doc:
        return {"ok": False, "error": "Import the CAD first."}
    if b.get("key") not in {m["key"] for m in doc["result"]["mechanisms"]}:
        return {"ok": False, "error": "No such mechanism in the CAD."}
    name = b.get("system") or None
    m = doc.setdefault("match", {})
    for k, v in list(m.items()):
        if name and v == name:
            m.pop(k)
    m[b["key"]] = name
    _cad_save(doc)
    return api_cad()


# ---------------------------------------------------------------- decision 312: the robot's code

_CODE = {"state": "idle"}     # the one pull of the robot's code at a time
_CODE_LOCK = threading.Lock()


def _code_dir():
    return paths.data("robotcode", "last")


def _code_run(host, c=None):
    from . import robotcode

    def progress(what, done, total):
        _CODE.update(state="pulling", file=what, done=done, total=total)
    try:
        r = robotcode.pull(host, _code_dir(), progress=progress, c=c)
        _CODE.update(state="done", result=r, file=None)
    except Exception as e:  # noqa: BLE001 - said on the page, not raised
        _CODE.update(state="error", error=f"{host}: {e}", file=None)


def api_code_pull(body):
    """Starts copying the robot's code (its jar, deploy files and the source its jar carries) here."""
    from . import utilities as UT

    body = body or {}
    if _deploying().running():
        return {"ok": False, "error": "A deploy is running, and it copies the robot's code itself. Try again when it ends."}
    with _CODE_LOCK:
        if _CODE.get("state") in ("finding", "pulling"):
            return {"ok": True, "pull": dict(_CODE)}
        _CODE.clear()
        _CODE.update(state="finding")
    c = CT.of(S.project)
    host = CT.find(_util_teams(UT.valid_team(body.get("typed"))), c)
    if not host:
        _CODE.update(state="error", error=CT.nobody())
        return {"ok": False, "error": _CODE["error"], "pull": dict(_CODE)}
    _CODE.update(state="pulling", host=host)
    threading.Thread(target=_code_run, args=(host, c), name="robotcode-pull", daemon=True).start()
    return {"ok": True, "pull": dict(_CODE)}


# ---------------------------------------------------------------- decision 546: Deploy from the page

_DEPLOY = {"job": None}
_FIRST = {"seen": None}     # decision 548: the gains the robot code started with (unsaved.First)


def _note_first():
    from . import unsaved

    if _FIRST["seen"] is None:
        _FIRST["seen"] = unsaved.First()
    try:
        if S.link.is_connected() and not standardnt.is_readonly(S.link):
            _FIRST["seen"].note(S.link)
    except Exception:  # noqa: BLE001 - never costs the page its state
        _trace()


def _unsaved():
    """What a restart of the robot code would lose: unsaved.unsaved's answer, or None with no robot to ask, the
    simulator, or another robot's code."""
    from . import deploylook, teamcode, unsaved

    if not (S.project and S.link and S.link.is_connected()) or standardnt.is_readonly(S.link) or _in_sim() or _other_robot():
        return None
    try:
        r = unsaved.unsaved(S.project, S.link, _FIRST["seen"] or unsaved.First(), deploylook._last_put(S.project.name))
        return dict(r, java=teamcode.gains_in_java(S.project.path)) if r["rows"] else None
    except Exception:  # noqa: BLE001 - a warning that can't be worked out never stops a deploy
        _trace()
        return None


def api_unsaved(_query=None):
    return {"ok": True, "unsaved": _unsaved()}


def _deploying():
    from . import deploying

    if _DEPLOY["job"] is None:
        _DEPLOY["job"] = deploying.Job()
    return _DEPLOY["job"]


def _deploy_blocked():
    """Why nothing may be put on the robot now, or None. The simulator being enabled is no reason."""
    if S.test_state.get("running") or _test_under_way():
        return "A test is running: let it end, or stop it."
    return None if _in_sim() else _robot_enabled()


def api_deploy_state(_query=None):
    """The deploy under way (or how the last one ended), and what is saved here since the last one."""
    from . import deploying, link as L

    if not S.project:
        return {"ok": False, "error": "Pick the robot code at the top first."}
    job = _deploying()
    from . import putback
    wrong = [] if job.running() else deploying.wrong(S.project)
    if any(x.get("stops") for x in wrong):
        S.reload_project()      # so every tab says it too, and Fix it has it
    return {"ok": True, "robot": S.project.name, "team": L.team_from_project(S.project.path), "job": job.view(),
            "kept": [] if job.running() else putback.kept(S.project.name), "unsaved": None if job.running() else _unsaved(),
            "changes": None if job.running() else deploying.pending(S.project), "blocked": _deploy_blocked(),
            "wrong": wrong,
            "bad": any(x.get("stops") for x in wrong),       # decision 587
            "reconnects": S.wanted is not None and not _in_sim()}


def _cant_run():
    """The open robot's settings file its code can't start with, as the files are now, or None (decision 587)."""
    try:
        yagslcfg.Project(S.project.path)
    except badfile.BadFile as e:
        S.reload_project()      # so every tab says it too, and Fix it has it
        return e
    except Exception:  # noqa: BLE001 - a copy this can't read still builds or doesn't
        pass
    return None


def api_deploy(body):
    """Starts one. ``yes``: the token of what the person was shown and agreed to."""
    from . import cli, link as L

    project = S.project
    if not project:
        return {"ok": False, "error": "Pick the robot code at the top first."}
    bad = _cant_run()
    if bad:   # decision 587: as the command line does
        return {"ok": False, "code": "BAD_FILE", "error": f"{bad}. {bad.robot_does} Fix it first (Fix it… at the top)."}
    if not cli.builds_the_library(project):
        return {"ok": False, "code": "NO_LIBRARY",
                "error": f"{project.name}'s code doesn't build Sloth Tune's library, so this would take it off the robot. "
                         "Deploy that code from VS Code, or open Sloth Tune's own copy of the robot at the top."}
    why = _deploy_blocked()
    if why:
        return {"ok": False, "error": why}
    if _CODE.get("state") in ("finding", "pulling"):
        return {"ok": False, "error": "The robot's code is being copied: deploy when that ends."}

    def gradle(offline):
        cli.clean_stale_classes(project)
        return cli.robot_gradle(project, "deploy", offline=offline)

    def done(ok, v):
        if v.get("state") in ("done", "error"):
            _case_add("deploy", ok=ok, said=v.get("text"), changed=[c["what"] for c in (v.get("changed") or [])[:12]] or None)

    if not _deploying().start(project, L.team_from_project(project.path), gradle, _deploy_blocked, (body or {}).get("yes"), done):
        return {"ok": False, "error": "A deploy is already running."}
    return {"ok": True}


def api_deploy_back(body):
    """Decision 547: puts a kept copy back. ``id``: one the page was listed; ``yes`` as for a deploy."""
    from . import link as L

    project, body = S.project, body or {}
    if not project:
        return {"ok": False, "error": "Pick the robot code at the top first."}
    why = _deploy_blocked()
    if why:
        return {"ok": False, "error": why}
    if _CODE.get("state") in ("finding", "pulling"):
        return {"ok": False, "error": "The robot's code is being copied: try again when that ends."}

    def done(ok, v):
        if v.get("state") in ("done", "error"):
            _case_add("deploy", ok=ok, said=v.get("text"), back=True)

    if not _deploying().back(project, L.team_from_project(project.path), str(body.get("id") or ""), _deploy_blocked, body.get("yes"), done):
        return {"ok": False, "error": "A deploy is already running."}
    return {"ok": True}


def api_deploy_stop(_body=None):
    why = _deploying().stop()
    return {"ok": not why, "error": why}


def _laptop_projects(extra=None):
    from . import robotfind

    found = list(robotfind.code_on_laptop(extra=yagslcfg.find_projects(runs.ROBOTS)))
    if extra and robotfind.is_project(extra) and not any(os.path.normcase(f["path"]) == os.path.normcase(os.path.abspath(extra)) for f in found):
        found.insert(0, {"name": os.path.basename(extra.rstrip("\\/")), "path": os.path.abspath(extra),
                         "team": robotfind.team_of_project(extra), "yagsl": robotfind.is_yagsl(extra)})
    return found


def api_code(query=None):
    """The last pull of the robot's code and, with ``compare=1``, the robot projects on this laptop
    best matching it (and ``folder``, one the person picked, compared too)."""
    from . import robotcode

    q = query or {}
    last = robotcode.summary(_code_dir())
    out = {"ok": True, "pull": dict(_CODE), "last": last}
    if last and q.get("compare"):
        folder = q.get("folder") or None
        if folder and not os.path.isdir(folder):
            return dict(out, ok=False, error="Not a folder: " + folder)
        from . import robotfind
        if folder and not robotfind.is_project(folder):
            return dict(out, ok=False, error="That folder isn't WPILib robot code (no build.gradle with GradleRIO).")
        projects = _laptop_projects(folder)
        if folder:
            key = os.path.normcase(os.path.abspath(folder))
            projects.sort(key=lambda p: os.path.normcase(p["path"]) != key)
        out["matches"] = robotcode.compare(last, projects)
        if folder and not any(os.path.normcase(m["path"]) == os.path.normcase(os.path.abspath(folder)) for m in out["matches"]):
            out["matches"].insert(0, robotcode.compare_one(last, projects[0]))
    return out


def api_code_project(_body):
    """Writes the pulled source out as a robot project (Documents/Sloth Tune/From the robot), and
    opens it when it is YAGSL code."""
    from . import robotcode, robotfind

    last = robotcode.summary(_code_dir())
    if not last:
        return {"ok": False, "error": "Pull the robot's code first."}
    parent = os.path.join(os.path.expanduser("~"), "Documents", "Sloth Tune", "From the robot")
    try:
        os.makedirs(parent, exist_ok=True)
        ours = yagslcfg.find_projects(runs.ROBOTS)
        proj = robotcode.make_project(last, parent, wrapper_from=ours[0] if ours else None)
    except (OSError, ValueError) as e:
        return {"ok": False, "error": str(e)}
    out = {"ok": True, "path": proj}
    if robotfind.is_yagsl(proj):
        out.update(api_set_project({"path": proj}))
        out["path"] = proj
    return out


_TEAMCODE = {}   # decision 542: the other copies last listed, {folder: its branches' refs}: only these are read


def api_teamcode(_query=None):
    """Decision 542: the other copies of the open robot's code on this laptop, and their branches."""
    from . import teamcode

    if not S.project:
        return {"ok": False, "error": "Pick the robot code at the top first."}
    got = teamcode.copies(S.project.name, S.project.path, _laptop_projects())
    # Decision 544: what the robot runs, as last pulled off it, when that was this robot's code.
    from . import robotcode
    last, other = robotcode.summary(_code_dir()), None
    if last:
        if (last.get("name") or "").lower() == S.project.name.lower():
            got.insert(0, {"path": _code_dir(), "git": False, "pulled": last.get("pulled"), "fetched": None, "branches": [
                {"ref": teamcode.PULLED, "name": "What the robot runs", "commit": "", "when": last.get("pulled"), "subject": ""}]})
        else:
            other = last.get("name") or "another robot's code"
    _TEAMCODE.clear()
    _TEAMCODE.update({c["path"]: [b["ref"] for b in c["branches"]] for c in got})
    return {"ok": True, "robot": S.project.name, "copies": got, "pulled_other": other}


def _teamcode_pair(q):
    from . import teamcode

    path, ref = q.get("path") or "", q.get("ref") or ""
    if not S.project or ref not in _TEAMCODE.get(path, ()):
        raise ValueError("Pick one of the copies in the list.")
    return teamcode.texts(S.project.path), teamcode.texts(path, ref)


def api_teamcode_compare(query=None):
    from . import teamcode

    try:
        q = query or {}
        return dict(teamcode.compare(*_teamcode_pair(q)), ok=True, java_mine=teamcode.gains_in_java(S.project.path),
                    java_theirs=teamcode.gains_in_java(q["path"], q["ref"]))
    except (OSError, ValueError) as e:
        return {"ok": False, "error": str(e)}


def api_teamcode_patch(body):
    """Saves the picked settings as a patch for the team, in reports/. Nothing in their copy is written."""
    from . import teamcode

    ids = [str(i) for i in (body or {}).get("ids") or []]
    if not ids:
        return {"ok": False, "error": "Pick at least one setting first."}
    try:
        mine, theirs = _teamcode_pair(body)
        if body.get("ref") == teamcode.PULLED:
            return {"ok": False, "error": "A patch is for the team's code: pick one of its branches."}
        repo = teamcode.repo_of(body["path"])
        text = teamcode.patch(mine, theirs, ids, repo[1] if repo else "")
        return {"ok": True, "path": teamcode.save(text, S.project.name, netcheck.REPORTS), "count": len(ids)}
    except (OSError, ValueError) as e:
        return {"ok": False, "error": str(e)}


def api_teamcode_take(body):
    """Decision 544: the picked settings from the other side, into this copy. ``write``: else only the change."""
    from . import teamcode

    body = body or {}
    ids = [str(i) for i in body.get("ids") or []]
    if not ids:
        return {"ok": False, "error": "Pick at least one setting first."}
    other = _other_robot()
    if other:
        return _wrong_robot(other)
    try:
        new, text = teamcode.take(*_teamcode_pair(body), ids)
        if body.get("write") is True:
            if text != body.get("diff"):
                return {"ok": False, "error": "The files changed since this was shown: look at the change again."}
            for rel, t in new.items():
                keep.write_text(os.path.join(S.project.path, *teamcode.DEPLOY.split("/"), *rel.split("/")), t, newline="", insist=True)
            S.reload_project()
            _case_add("edit", what="taken from the robot" if body.get("ref") == teamcode.PULLED else "taken from the team's code",
                      files=sorted(new), diff=text)
        return {"ok": True, "diff": text, "count": len(ids)}
    except (OSError, ValueError) as e:
        return {"ok": False, "error": str(e)}


def api_systems_gains(body):
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    if S.test_state.get("running"):
        return {"ok": False, "error": TEST_RUNNING}
    values = {k: float(v) for k, v in ((body or {}).get("values") or {}).items()}
    status = S.link.set_system_gains(values)
    return {"ok": "REFUSED" not in status and "No answer" not in status, "status": status}


def api_robotlog_clear(_body):
    S.robotlog.clear()
    return {"ok": True}


def _in_sim():
    """Whether the connected robot is the simulator: its results never count for a real part."""
    try:
        return bool(S.link and S.link.is_connected() and S.link.environment().get("active") == "SIM")
    except Exception:  # noqa: BLE001 - no answer: not the simulator as far as we know
        return False


def api_part_mark(body):
    b = body or {}
    key = setup_plans.part_key(b.get("kind") or "", str(b.get("which") or ""))
    if key not in _parts():
        return {"ok": False, "error": "Start that part first."}
    if _in_sim():
        return {"ok": False, "error": "The simulator's results never count for a real part: nothing was recorded."}
    mark = {"result": "pass" if b.get("result") == "pass" else "fail", "when": setup_plans.stamp(),
            "detail": str(b.get("detail") or "")[:300]}
    progress.change(S.project.name, lambda p: p.setdefault("parts", {}).setdefault(key, {})
                    .setdefault("marks", {}).__setitem__(str(b.get("step")), mark))
    return api_part_plan({"kind": b.get("kind"), "which": b.get("which")})


def api_part_stop(body):
    b = body or {}
    key = setup_plans.part_key(b.get("kind") or "", str(b.get("which") or ""))
    progress.change(S.project.name if S.project else None, lambda p: p.setdefault("parts", {}).pop(key, None))
    return {"ok": True}


def api_mark(body):
    """A tool's result for its checklist: ``{"key": "cal_positions", "result": "pass", "detail"}``."""
    b = body or {}
    key = str(b.get("key") or "")
    if not S.project or not key.startswith(("cal_", "wire_", "bu_")):
        return {"ok": False, "error": "Nothing to mark."}
    if _in_sim():
        return {"ok": False, "error": "The simulator's results never count: nothing was recorded."}
    progress.update(S.project.name, {key: {"result": "pass" if b.get("result") == "pass" else "fail",
                                           "when": setup_plans.stamp(), "detail": str(b.get("detail") or "")[:300]}})
    if key == "wire_wiggle":      # decision 766: the case being worked keeps what the Wiggle test found
        _case_add("wiggle", ok=b.get("result") == "pass", said=str(b.get("detail") or "")[:200])
    elif key.partition(":")[0] == "wire_ohms":      # decision 767: and what the Termination check made of the readings
        _case_add("ohms", ok=b.get("result") == "pass", said=str(b.get("detail") or "")[:200])
    return {"ok": True}


def api_battery_pick(body):
    bid = str((body or {}).get("id") or "").strip()
    if not bid:
        return {"ok": False, "error": "Which battery?"}
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    if not S.link.set_battery(bid):
        return {"ok": False, "error": "The robot did not take it. Try again, or pick it on the dashboard."}
    return {"ok": True, "id": bid}


_CONTROLLER_STEPS = {"rest": controllers.rest, "sticks": controllers.sticks, "returns": controllers.returns,
                     "triggers": controllers.triggers, "buttons": controllers.buttons}


def api_controllers_code(_query=None):
    """The deadbands the robot code applies to the sticks."""
    if not S.project:
        return {"ok": True, "deadbands": []}
    S.reload_project()
    return {"ok": True, "project": S.project.name, "deadbands": controllers.code_deadbands(S.project),
            "sticks": controllers.stick_deadbands(S.project),
            # Which Driver Station port drives and which holds the test deadman (slothtune.json).
            "operator": (S.project.data.get("slothtune.json") or {}).get("operator") or {}}


def api_controllers_step(body):
    fn = _CONTROLLER_STEPS.get((body or {}).get("step"))
    if not fn:
        return {"ok": False, "error": "Which step?"}
    samples = body.get("samples") or []
    out = fn(samples)
    out.update(ok=True, interval_ms=controllers.update_interval_ms(samples), n=len(samples))
    return out


def api_controllers_robot(body):
    """One step of the joystick check through the robot: what the robot code receives from a
    Driver Station port, recorded by the robot (disabled), judged like the laptop's own."""
    b = body or {}
    fn = _CONTROLLER_STEPS.get(b.get("step"))
    if not fn:
        return {"ok": False, "error": "Which step?"}
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    secs = max(1.0, min(90.0, float(b.get("secs") or 5)))
    res = S.link.run_test("controller", "ALL", {"port": int(b.get("port", 0)), "duration_s": secs},
                          timeout=secs + 15)
    if not res.accepted:
        return {"ok": False, "error": res.message}
    samples = controllers.rows_from_robot(res.channels)
    out = fn(samples)
    out.update(ok=True, interval_ms=controllers.update_interval_ms(samples), n=len(samples), source="robot",
               name=next((n.split(": ", 1)[1] for n in res.notes if n.startswith("Controller on port")), ""))
    return out


def api_controllers_report(body):
    db = controllers.code_deadbands(S.project) if S.project else []
    read = controllers.axes_read(S.project) if S.project else None
    out = controllers.report((body or {}).get("steps") or {}, db, read or None)
    out["ok"] = True
    return out


def api_controllers_save(body):
    b = body or {}
    label = str(b.get("label") or "").strip()
    if not label:
        return {"ok": False, "error": "Name the joystick first (Driver, Operator, Spare 1...)."}
    rep = b.get("report") or {}
    entry = {"when": time.strftime("%Y%m%d-%H%M%S"), "label": label, "device": str(b.get("device") or "")[:120],
             "worst_offset": rep.get("worst_offset"), "recommended_deadband": rep.get("recommended_deadband"),
             "verdict": rep.get("verdict"), "problems": [f["title"] for f in rep.get("findings") or []
                                                         if f.get("level") in ("warn", "error")]}
    runs.controller_log_add(entry)
    return {"ok": True, "entry": entry}


def api_controllers_history(_query=None):
    return {"ok": True, "history": runs.controller_log()[-200:]}


def api_wiring(query=None):
    """The map, every device, the bus lengths and the live diagnosis (or a practice fault, or a
    moment from a match log)."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    m = S.wiring_map()
    q = query or {}
    demo = q.get("demo")
    if q.get("log"):
        snap = logsummary.snapshot_at(_log_series(q["log"]), float(q.get("t", 0)))
        demo = None
    elif demo in DEMOS:
        snap = _demo_snapshot(m, demo)
    else:
        snap = _wiring_snapshot()
    from . import design as D
    prog = progress.load(S.project.name) or {}
    design = wiring._design(S.project)
    return {"ok": True, "map": m, "devices": wiring.devices_by_name(S.project, m),
            "lengths": [wiring.bus_length(b) for b in m["buses"]], "snapshot": snap,
            # Each bus's cable color (CAN-H; CAN-L is green on all), and the colors CTRE's cable comes in.
            "bus_colors": wiring.bus_colors(m, design), "palette": D.BUS_COLORS,
            "bus_labels": wiring.bus_labels(m, design),
            # The robot controller the design names (roborio, roborio2, systemcore): which one is drawn.
            "controller": (design or {}).get("controller") or "",
            # From the design file, for a device's hover card: its subsystem and breaker.
            "design_devices": {x.get("name"): {"subsystem": x.get("subsystem") or "",
                                               "breaker": (x.get("pdh") or {}).get("breaker"),
                                               "positive": x.get("positive") or ""}
                               for x in (design or {}).get("motors") or [] if x.get("name")},
            # Each bus's termination check, as last recorded (robot off, a multimeter).
            "termination": {b.get("name"): prog.get("wire_ohms:" + str(b.get("name")))
                            or (prog.get("wire_ohms") if len(m["buses"]) == 1 else None) for b in m["buses"]},
            "findings": wiring.diagnose(m, snap), "demos": DEMOS, "demo": demo if demo in DEMOS else None,
            # The cameras and the LumaSwitch from the design's "network" (not on CAN): their own drawing.
            "network": wiring.network(design),
            "path": os.path.relpath(wiring.map_path(S.project), S.project.path)}


def _edit_dicts(edits):
    return [{"file": f, "path": list(p), "value": v} for f, p, v in edits]


def api_geometry_tape(body):
    """Module locations from a tape: a wheelbase and track width, or (mode "each") the frame's size
    and two readings per wheel, for a frame that isn't even."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    try:
        if body.get("mode") == "each":
            from . import ratios
            r = geometry.tape_each_module(S.project, float(body.get("length_in")), float(body.get("width_in")),
                                          body.get("edges") or {},
                                          maxswerve=ratios.family(S.project.steer_gear()) == "maxswerve")
        else:
            r = geometry.tape_locations(S.project, float(body.get("wheelbase_in")), float(body.get("track_in")))
    except (TypeError, ValueError):
        return {"ok": False, "error": "Type both measurements, in inches."}
    r["edits"] = _edit_dicts(r["edits"])
    r["ok"] = True
    return r


PRACTICE_WHEELS = (0.982, 1.0, 0.998, 1.003)


def api_geometry_wheels(body):
    """Each wheel's real size from a push in coast (a capture run), or practice data."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    cfg = S.project.wheel_d_in()
    names = S.project.module_names()
    if body.get("practice"):
        k = PRACTICE_WHEELS[:len(names)] + (1.0,) * max(0, len(names) - len(PRACTICE_WHEELS))
        angles = [0.0] * len(names)
        if len(angles) > 1:
            angles[1] = 4.0   # one wheel not quite straight, to show the correction
        doc = {"channels": plant.coast_push(tape_m=3.0, real_in=tuple(cfg * x for x in k),
                                            configured_in=cfg, angles_deg=tuple(angles))}
        tape = 3.0
    else:
        # Decision 395: every push so far, averaged; one alone is shown, not offered to save.
        year, each = S.project.yagsl_year, []
        for p in body.get("pushes") or [body]:
            try:
                tape = float(p.get("tape_m"))
            except (TypeError, ValueError):
                return {"ok": False, "error": "Type how far the robot moved, in inches."}
            doc = runs.load(p["file"])
            each.append(geometry.wheel_sizes(doc, tape, cfg, (doc.get("robot") or {}).get("modules") or names, year=year))
        r = geometry.wheel_passes(each, year)
        r.update(edits=_edit_dicts(r.get("edits", [])), ok=True, practice=False)
        return r
    r = geometry.wheel_sizes(doc, tape, cfg, names, year=S.project.yagsl_year if S.project else 2026)
    r["edits"] = _edit_dicts(r.get("edits", []))
    r["ok"] = True
    r["practice"] = bool(body.get("practice"))
    return r


def api_gyro(body):
    """Drift and tilt from a still capture, or scale from full turns (or practice data)."""
    kind = body.get("kind", "still")
    if body.get("practice"):
        ch = plant.gyro_capture(kind, seconds=60 if kind == "still" else 40, drift_dpm=0.3, scale=0.985,
                                tilt=(1.2, -0.8))
        doc = {"channels": ch}
    else:
        doc = runs.load(body["file"])
    try:
        turns = int(body.get("turns", 5))
    except (TypeError, ValueError):
        return {"ok": False, "error": "How many full turns?"}
    r = geometry.gyro_still(doc) if kind == "still" else geometry.gyro_turns(doc, turns, year=S.project.yagsl_year if S.project else 2026)
    r.update(ok=True, practice=bool(body.get("practice")), kind=kind)
    return r


def api_geometry_spin(query=None):
    """The newest floor spin, judged against the module positions and (optionally) wheel sizes."""
    ratio = float((query or {}).get("configured_over_real") or 1.0)
    robot = S.project.name.lower() if S.project else ""
    spins = runs.list_runs(300, test="spin", env="FIELD",   # decision 416
                           where=lambda r: not r["practice"] and r["outcome"] == "DONE")
    mine = [r for r in spins if (r.get("robot") or "").lower() == robot]
    use = mine or spins
    if not use:
        out = geometry.spin_check({})
        out.update(ok=True, run=None)
        return out
    doc = runs.load(use[0]["file"])
    out = geometry.spin_check(advisor.spin_report(doc).get("measured"), ratio)
    # Another robot's spin is shown, never counted for this one.
    out.update(ok=True, run=use[0]["file"], saved=use[0].get("saved"), robot_match=bool(mine))
    return out


def _camera_mounts():
    return dict((S.project.data.get("slothtune.json") or {}).get("cameras") or {}) if S.project else {}


def api_camcal_sample(body):
    """About two seconds of one camera's sightings of one tag, for one spot."""
    if not S.link or not S.link.is_connected():
        return {"ok": False, "error": "Connect to the robot first (or try Practice)."}
    cam, tag = body.get("camera", ""), int(body.get("tag_id", -1))
    seconds = min(5.0, max(0.5, float(body.get("seconds", 2.0))))
    got, seen_cams, seen_tags, stamps = [], set(), set(), set()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for s in S.link.sightings():
            seen_cams.add(s["camera"])
            seen_tags.add(s["tag"])
            key = (s["camera"], s["tag"], s["t"])
            if s["camera"] == cam and s["tag"] == tag and key not in stamps:
                stamps.add(key)
                got.append(s)
        time.sleep(0.04)
    out = {"ok": True, "samples": got, "count": len(got), "cameras_seen": sorted(seen_cams),
           "tags_seen": sorted(seen_tags)}
    if not got:
        out["hint"] = (f"Camera {cam!r} reported no tag {tag}. Seen: cameras {sorted(seen_cams) or 'none'}, "
                       f"tags {sorted(seen_tags) or 'none'}. Check the name matches PhotonVision's page, the "
                       "pipeline is in AprilTag 3D mode, and robot code passes sightings (PhotonVisionSource).")
    return out


SURVEY = {"running": False, "sightings": [], "keys": set(), "thread": None, "dropped": ""}


def api_survey_start(body=None):
    """Starts recording every camera's tags until stopped (``keep``: added to what was recorded before,
    as the new-field sweep does at each spot)."""
    if not S.link or not S.link.is_connected():
        return {"ok": False, "error": "Connect to the robot first (or try Practice)."}
    if SURVEY["running"]:
        return {"ok": True}
    if (body or {}).get("keep"):
        SURVEY.update(running=True, dropped="")
    else:
        SURVEY.update(running=True, sightings=[], keys=set(), dropped="")

    def work():
        lost = None   # when the robot dropped out, while it is out
        while SURVEY["running"]:
            link = S.link
            try:
                if link is None or not link.is_connected():
                    raise ConnectionError("not connected")
                for s in link.sightings():
                    key = (s["camera"], s["tag"], s["t"])
                    if key not in SURVEY["keys"]:
                        SURVEY["keys"].add(key)
                        SURVEY["sightings"].append(s)
                if lost:
                    SURVEY["dropped"] = (f"The robot dropped out at {lost} and came back at {time.strftime('%H:%M:%S')}: "
                                         "tags seen in between weren't recorded.")
                    lost = None
            except Exception as e:  # noqa: BLE001 - a dropped connection pauses the recording, and says so
                if not lost:
                    lost = time.strftime("%H:%M:%S")
                    why = "" if isinstance(e, ConnectionError) else f" ({e})"
                    SURVEY["dropped"] = f"The robot dropped out at {lost}{why}: recording paused until it is back."
                time.sleep(0.2)
            time.sleep(0.02)

    SURVEY["thread"] = threading.Thread(target=work, name="slothtune-survey", daemon=True)
    SURVEY["thread"].start()
    return {"ok": True}


def api_survey_stop(_):
    SURVEY["running"] = False
    return api_survey_state()


def api_survey_state(_query=None):
    s = SURVEY["sightings"]
    frames = {}
    for x in s:
        frames.setdefault((x["camera"], x["t"]), set()).add(x["tag"])
    return {"ok": True, "running": SURVEY["running"], "sightings": len(s),
            "views": sum(1 for v in frames.values() if len(v) >= 2), "tags": sorted({x["tag"] for x in s}),
            "dropped": SURVEY["dropped"]}


# ---------------------------------------------------------------------------- the camera itself
# The laptop talks to the camera's PhotonVision directly (photon.py): its version, a guided lens
# calibration, and tuning it to a venue's lights. The robot code can't: PhotonLib only switches
# pipelines.
CAMERA = {"photon": None, "lighting": None}
NEWFIELD = {"sweeps": [], "samples": [], "running": False, "message": "", "floor": [], "passes": [], "grip": None}


def _camera(body=None, connect=False):
    """The connected camera, (re)connecting to ``body["host"]`` ("10.17.45.11", or "host:port")."""
    from . import photon

    host = ((body or {}).get("host") or "").strip()
    p = CAMERA["photon"]
    if host:
        h, _, port = host.partition(":")
        port = int(port) if port.isdigit() else photon.PORT
        if connect or not (p and p.alive and p.host == h and p.port == port):
            if p:
                p.close()
            p = CAMERA["photon"] = photon.Photon(h, port, timeout=4.0).connect()
    if not (p and p.alive):
        raise ConnectionError("Connect to the camera first.")
    return p


def _camera_info(p):
    from . import photon, versions

    # "api": which calibration calls its PhotonVision takes (2026, or 2027's: photon.api).
    out = {"ok": True, "host": p.host, "port": p.port, **p.hardware(), "api": p.api(), "cameras": [],
           "min_snapshots": photon.MIN_SNAPSHOTS, "pv_page_snapshots": photon.PV_PAGE_SNAPSHOTS}
    for c in p.cameras:
        cur = c.get("currentPipelineSettings") or {}
        out["cameras"].append({
            "unique": c.get("uniqueName"), "nickname": c.get("nickname"), "connected": c.get("isConnected"),
            "modes": photon.Photon.modes(c, p.api()), "pipeline": c.get("currentPipelineIndex"),
            "mode": cur.get("cameraVideoModeIndex"),
            "settings": {k: cur.get(k) for k in ("cameraAutoExposure", "cameraExposureRaw", "cameraGain", "cameraBrightness")},
            "calibrations": [photon.summarize_calibration(x) for x in c.get("calibrations") or []],
            "stream": f"http://{p.host}:{c.get('inputStreamPort') or 1181}/stream.mjpg"})
    # The camera's PhotonVision must be the robot code's PhotonLib version (PhotonLib refuses a mismatch).
    lib = None
    if S.project:
        lib = next((d["version"] for d in versions.local(S.project.path) if d["name"].lower() == "photonlib"), None)
    cam = p.version()
    out["photonlib"] = lib
    out["match"] = bool(lib and cam and versions.vkey(cam)[:3] == versions.vkey(lib)[:3])
    return out


def api_camera_connect(body):
    try:
        return _camera_info(_camera(body, connect=True))
    except (OSError, ConnectionError) as e:
        return {"ok": False, "error": f"No PhotonVision at {(body or {}).get('host')}: {e}. Is the camera on, on the "
                                      "robot's network, and is that its address (its page is on port 5800)?"}


def api_camera_cal_start(body):
    try:
        p = _camera(body)
        p.start_calibration(body["camera"], int(body.get("mode", 1)), float(body.get("square_in") or 1.0),
                            float(body.get("marker_in") or 0.75))
        return {"ok": True}
    except (OSError, ConnectionError, KeyError, ValueError) as e:
        return {"ok": False, "error": str(e)}


def api_camera_cal_snap(body):
    try:
        return {"ok": True, **_camera(body).snapshot(body["camera"])}
    except (OSError, ConnectionError, KeyError) as e:
        return {"ok": False, "error": str(e)}


def api_camera_cal_finish(body):
    """Has PhotonVision solve the calibration and save it (2026 ``/end``, 2027 ``/commit``: photon.py),
    then reads it back: mean error and field of view."""
    from . import photon

    try:
        p = _camera(body)
        ok, msg = p.finish_calibration(body["camera"])
        if not ok:
            return {"ok": False, "error": f"PhotonVision couldn't solve it ({msg}): take more snapshots, the board "
                                          "flat and tilted, all over the picture."}
        # Its new calibration comes with fresh settings: connect again to read them.
        p = _camera({"host": f"{p.host}:{p.port}"}, connect=True)
        cam = p.camera(body["camera"]) or {}
        w, h = body.get("width"), body.get("height")
        cals = [photon.summarize_calibration(x) for x in cam.get("calibrations") or []]
        mine = next((c for c in cals if (c["width"], c["height"]) == (w, h)), cals[-1] if cals else None)
        return {"ok": True, "message": msg, "calibration": mine}
    except (OSError, ConnectionError, KeyError) as e:
        return {"ok": False, "error": str(e)}


def api_camera_cal_cancel(body):
    """Leaves calibration mode: 2026 by ``/end``, as always; 2027 by ``/cancel``, nothing saved."""
    try:
        _camera(body).cancel_calibration(body["camera"], timeout=30)
    except (OSError, ConnectionError, KeyError):
        pass
    return {"ok": True}


def api_camera_lighting(body):
    """Starts tuning the camera's exposure and gain to the light it sees now (newfield.Lighting)."""
    from . import newfield, photon

    try:
        p = _camera(body)
    except (OSError, ConnectionError) as e:
        return {"ok": False, "error": str(e)}
    cam = p.camera(body.get("camera"))
    if not cam:
        return {"ok": False, "error": "Pick the camera."}
    cur = cam.get("currentPipelineSettings") or {}
    mode = next((m for m in photon.Photon.modes(cam) if m["index"] == cur.get("cameraVideoModeIndex")), None)
    cal = next((photon.summarize_calibration(c) for c in cam.get("calibrations") or []
                if mode and ((c.get("resolution") or {}).get("width"), (c.get("resolution") or {}).get("height"))
                == (mode["width"], mode["height"])), None)
    if not cal or not cal.get("fx"):
        return {"ok": False, "error": "Calibrate the lens at the resolution the pipeline uses first (Calibrate: Camera lens): "
                                      "the exposure is worked out from it."}
    if CAMERA["lighting"] and CAMERA["lighting"].state == "running":
        return {"ok": False, "error": "It's already tuning."}
    CAMERA["lighting"] = newfield.Lighting(p, cam["uniqueName"], cal["fx"])
    CAMERA["lighting"].start()
    return {"ok": True, **CAMERA["lighting"].to_json()}


def api_camera_lighting_state(_query=None):
    job = CAMERA["lighting"]
    return {"ok": True, **job.to_json()} if job else {"ok": True, "state": "none"}


def api_camera_lighting_stop(_):
    if CAMERA["lighting"]:
        CAMERA["lighting"].stop()
    return {"ok": True}


def api_camera_lighting_restore(_):
    if CAMERA["lighting"]:
        CAMERA["lighting"].restore()
        CAMERA["lighting"].message = "The camera is back on the settings it had before."
    return {"ok": True}


def api_newfield_sweep(_body=None):
    """The robot spins slowly in place, a full turn each way, while the survey records every tag and
    the vision poses are kept for the mount check. A person holds the deadman, as for any test."""
    from . import newfield

    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    if S.test_state.get("running") or NEWFIELD["running"]:
        return {"ok": False, "error": "A test is running."}
    NEWFIELD.update(running=True, message="Spinning slowly: hold the deadman. A full turn each way.")
    mounts = json.loads(json.dumps(_camera_mounts()))   # decision 395: where the files say the cameras are, for this sweep
    api_survey_start({"keep": True})

    def work():
        samples, stop = [], threading.Event()

        def poses():
            last = None
            while not stop.is_set():
                try:
                    L = S.link.live()
                    v = tuple(L.get("vision_pose") or ())
                    if len(v) >= 3 and v != last:
                        samples.append((list(L.get("pose") or []), list(v)))
                        last = v
                except Exception:  # noqa: BLE001 - a dropped sample is fine
                    pass
                time.sleep(0.05)

        th = threading.Thread(target=poses, daemon=True)
        th.start()
        try:
            res, _doc, run = S.run_test_sync("spin", "ALL", dict(newfield.SWEEP))
            outcome = res.outcome if res.accepted else "REFUSED"
            msg = res.message
        except Exception as e:  # noqa: BLE001
            outcome, msg, run = "ERROR", str(e), None
        stop.set()
        th.join(1.0)
        SURVEY["running"] = False
        NEWFIELD["samples"] += samples
        NEWFIELD["sweeps"].append({"outcome": outcome, "message": msg, "run": run, "poses": len(samples), "mounts": mounts,
                                   "when": time.strftime("%H:%M")})
        NEWFIELD.update(running=False, message=("Swept. Move the robot to another spot and sweep again (two or three "
                                                "spots), then work out where the tags are." if outcome == "DONE"
                                                else f"The sweep ended {outcome.lower()}: {msg}"))

    threading.Thread(target=work, name="slothtune-sweep", daemon=True).start()
    return {"ok": True}


def api_newfield_floor(body=None):
    """Decision 311: the floor where the team calibrates - the robot drives out and back along the
    field or across it (an accuracy maneuver, on its own odometry) while its odometry, the vision
    pose and the gyro's roll and pitch are recorded; fieldfloor.analyze reads the carpet, bumps and
    slope from them. A person holds the deadman, as for any test."""
    from . import fieldfloor, maneuvers

    b = body or {}
    axis = "across" if b.get("axis") == "across" else "along"
    name = b.get("maneuver") if b.get("maneuver") in ("OB_same_straight10ft", "OB_same_straight5ft") else fieldfloor.MANEUVER
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    if S.test_state.get("running") or NEWFIELD["running"]:
        return {"ok": False, "error": "A test is running."}
    NEWFIELD.update(running=True, message=f"Driving out and back {fieldfloor.AXES[axis]}: hold the deadman.")

    def work():
        samples, stop = [], threading.Event()
        t0 = time.monotonic()

        def record():
            last = None
            while not stop.is_set():
                try:
                    L = S.link.live()
                    pose, g = list(L.get("pose") or []), list(L.get("gyro_numbers") or [])
                    v = tuple(L.get("vision_pose") or ())
                    fresh = len(v) >= 3 and v != last   # a vision pose held over is not a new reading
                    if fresh:
                        last = v
                    if len(pose) >= 3:
                        samples.append({"t": time.monotonic() - t0, "pose": pose[:3], "vision": list(v[:3]) if fresh else None,
                                        "roll": g[2] if len(g) >= 4 else None, "pitch": g[3] if len(g) >= 4 else None})
                except Exception:  # noqa: BLE001 - a dropped sample is fine
                    pass
                time.sleep(0.05)

        th = threading.Thread(target=record, daemon=True)
        th.start()
        try:
            res, _doc, run = S.run_test_sync("maneuver", "ALL", {"id": maneuvers.ident(name)})
            outcome = res.outcome if res.accepted else "REFUSED"
            msg = res.message
        except Exception as e:  # noqa: BLE001
            outcome, msg, run = "ERROR", str(e), None
        time.sleep(0.6)   # the last stop: still a moment longer, for its vision poses
        stop.set()
        th.join(1.0)
        rep = fieldfloor.analyze(samples, axis) if outcome == "DONE" else {
            "ok": None, "axis": axis, "axis_words": fieldfloor.AXES[axis], "legs": [], "bumps": [],
            "findings": [{"level": "warn", "text": f"The drive ended {outcome.lower()}: {msg}"}]}
        rep.update(outcome=outcome, message=msg, run=run, maneuver=name, when=time.strftime("%H:%M"))
        # Decision 395: every pass of this axis, averaged, with how far they differ.
        NEWFIELD["passes"].append(rep)
        both = fieldfloor.combine([p for p in NEWFIELD["passes"] if p.get("axis") == axis])
        NEWFIELD["floor"] = [f for f in NEWFIELD["floor"] if f.get("axis") != axis] + [both]
        NEWFIELD.update(running=False, message=(("Done. Drive it once more: two passes show how much they differ." if both.get("passes") == 1
                                                 else "Done. Now the other way: move to the other spot and drive it.") if outcome == "DONE"
                                                else f"The drive ended {outcome.lower()}: {msg}"))

    threading.Thread(target=work, name="slothtune-floor", daemon=True).start()
    return {"ok": True}


def api_newfield(_query=None):
    from . import newfield

    from . import link as L

    survey = api_survey_state()
    team = L.team_from_project(S.project.path) if S.project else None
    return {"ok": True, "running": NEWFIELD["running"], "message": NEWFIELD["message"], "sweeps": NEWFIELD["sweeps"],
            # The team's convention for the camera's address (docs/VISION_LUMA_PHOTONVISION.md).
            "default_host": f"10.{team // 100}.{team % 100}.11" if team else "",
            "survey": {k: survey[k] for k in ("sightings", "views", "tags")},
            "mount": newfield.mount_check(NEWFIELD["samples"], spots=[w["poses"] for w in NEWFIELD["sweeps"]]) if NEWFIELD["sweeps"] else None,
            "place": _spin_place(),
            "floor": NEWFIELD["floor"],
            "carpet": _carpet_state(),
            "grip": NEWFIELD["grip"],
            "lighting": api_camera_lighting_state()}


def _spin_place():
    """Decision 395: the camera's position from the sweeps, with the change to save when it is off."""
    from . import newfield

    if not NEWFIELD["sweeps"]:
        return None
    r = newfield.mount_solve(NEWFIELD["samples"], [w["poses"] for w in NEWFIELD["sweeps"]], _camera_mounts(),
                             [w.get("mounts") for w in NEWFIELD["sweeps"]])
    if r.get("edit"):
        r["edit"] = _edit_dicts([tuple(r["edit"])])[0]
    return r


def _days_since(iso):
    """Days since a saved ``2026-12-24T17:00:00Z``, or None."""
    try:
        return max(0.0, (time.time() - calendar.timegm(time.strptime(iso, "%Y-%m-%dT%H:%M:%SZ"))) / 86400)
    except (TypeError, ValueError):
        return None


CARPET_OLD_DAYS = 4   # an event lasts three or four days: older than this, it is likely another carpet


def _carpet_state():
    """Decision 311a: the correction the floor drives call for, and the one saved for the robot."""
    from . import fieldfloor

    tune = (S.project.data.get("slothtune.json") or {}) if S.project else {}
    saved = tune.get("carpetCorrection")
    frame = _robot_frame()
    out = {"proposed": fieldfloor.correction(NEWFIELD["floor"], frame), "saved": saved if isinstance(saved, dict) else None}
    # Decision 395: the numbers belong to the carpet they were measured on.
    days = _days_since(out["saved"].get("at")) if out["saved"] else None
    if days is not None:
        out["days"] = round(days, 1)
        if out["saved"].get("on") and days > CARPET_OLD_DAYS:
            out["old"] = (f"This was measured {days:.0f} days ago. Its numbers belong to that carpet: on another one, stop "
                          "correcting, or drive this floor and correct for it.")
    # Decision 388: its directions are the robot's own axes, and 2027's point the other way.
    if out["saved"] and out["saved"].get("on") and out["saved"].get("frame", fieldframe.CORNER) != frame:
        out["wrong_frame"] = ("The saved carpet correction was measured with the field's zero in another place ("
                              + fieldframe.SAY[out["saved"].get("frame", fieldframe.CORNER)] + "). This robot's code would use it "
                              "backward: drive the floor again.")
    return out


def _robot_frame():
    """The field frame the picked robot's code uses (its project's WPILib year)."""
    return fieldframe.of_year(wpiyear.of_project(S.project.path)) if S.project else fieldframe.CORNER


def _pose_reader(project):
    """What turns the robot's own poses into Sloth Tune's frame, for a link; None when they already are."""
    if not project or fieldframe.of_year(wpiyear.of_project(project.path)) == fieldframe.CORNER:
        return None
    L = _field_layout(project)
    field = fieldframe.load_layout(L["path"])["field"] if L else None
    return (lambda pose: fieldframe.turn_pose(pose, field)) if field else (lambda pose: [])


def api_newfield_carpet(body=None):
    """Decision 311a: saves the carpet correction (``{"on": true}``: the one the floor drives call for;
    ``{"on": false}``: the saved one, switched off) to slothtune.json, and so to the robot, whose
    library applies it to its odometry while it is on."""
    from . import robotnumbers

    if not S.project:
        return {"ok": False, "error": "Pick the robot code first."}
    on = bool((body or {}).get("on"))
    st = _carpet_state()
    if on:
        p = st["proposed"]
        if not p or not p["dirs"]:
            return {"ok": False, "error": "Nothing to correct: drive the floor along and across first."}
        value = {"on": True, "dirs": p["dirs"], "words": p["words"], "at": robotnumbers.now_iso(), "frame": _robot_frame()}
    else:
        if not st["saved"]:
            return {"ok": True, "message": "No carpet correction is saved."}
        value = dict(st["saved"], on=False)
    with S.lock:
        S.project.apply([("slothtune.json", ("carpetCorrection",), value)])
        if not (S.link and S.link.is_connected()):
            return {"ok": True, "message": "Saved here. Connect to the robot and share the robot numbers to send it."}
        try:
            r = robotnumbers.sync(S.project, S.link)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
    if not r.get("keeps"):
        return {"ok": True, "message": "Saved here. " + r.get("message", "")}
    return {"ok": bool(r.get("ok")), "message": ("The robot corrects its odometry for this carpet." if on else
                                                 "The robot stopped correcting for the carpet.") if r.get("ok") else r.get("message", "")}


def api_newfield_grip(_body=None):
    """Decision 311 follow-up (Stuart 12-11: "when doing field calibration also redo the traction
    limiting test for the drive motors", and measure the friction): the wall push on this carpet. Its
    report gives the drive current limit and the carpet's grip; the run is saved like any other, so
    the Guide's slip step ticks too."""
    if not (S.link and S.link.is_connected()):
        return {"ok": False, "error": "Connect to the robot first."}
    if S.test_state.get("running") or NEWFIELD["running"]:
        return {"ok": False, "error": "A test is running."}
    NEWFIELD.update(running=True, message="Pushing against the wall: hold the deadman. Each wheel chirps once as it slips.")

    def work():
        rep = None
        try:
            res, doc, run = S.run_test_sync("slip", "ALL", {})
            outcome = res.outcome if res.accepted else "REFUSED"
            msg = res.message
            if doc is not None:
                rep = S.last_report
        except Exception as e:  # noqa: BLE001
            outcome, msg, run = "ERROR", str(e), None
        rep = rep or {}
        NEWFIELD["grip"] = {"outcome": outcome, "message": msg, "run": run, "when": time.strftime("%H:%M"),
                            "recommended_a": rep.get("recommended_a"), "grip": rep.get("grip"),
                            "modules": {k: {"slipped": m.get("slipped"), "amps": m.get("slip_a") or m.get("peak_a")}
                                        for k, m in (rep.get("modules") or {}).items()},
                            "findings": rep.get("findings") or []}
        NEWFIELD.update(running=False, message=("Done." if outcome == "DONE" else f"The push ended {outcome.lower()}: {msg}"))

    threading.Thread(target=work, name="slothtune-grip", daemon=True).start()
    return {"ok": True}


def api_newfield_reset(_):
    NEWFIELD.update(sweeps=[], samples=[], message="", floor=[], passes=[], grip=None)
    SURVEY.update(sightings=[], keys=set(), dropped="")
    return {"ok": True}


PRACTICE_SURVEY = {5: (0.04, 0.0, 0.0, 0, 0, 0), 26: (0.0, 0.0, 0.0, 0, 0, 3.0),
                   21: (0.0, -0.025, 0.01, 0, 0, 0), 9: (0.45, 0.0, 0.0, 0, 0, 0)}


def api_survey_solve(body):
    """Works out where every recorded tag really is (or a practice field's)."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    variant = body.get("variant") or None
    if body.get("practice"):
        sightings = plant.field_frames(moved=PRACTICE_SURVEY)
    else:
        sightings = list(SURVEY["sightings"])
    # The practice field is 2026's (plant.field_frames); a real survey is of the Field map's season.
    if body.get("practice"):
        r = fieldsurvey.survey(sightings, variant, year=2026)
    else:
        r = fieldsurvey.survey(sightings, variant, key=body.get("layout") or None)
    r["practice"] = bool(body.get("practice"))
    if r["practice"]:
        r["truth"] = {str(k): v for k, v in PRACTICE_SURVEY.items()}
    if r.get("key"):
        lay = fieldsurvey.official(r["variant"], key=r["key"])
        r["official"] = {str(i): {"x": t[1][0], "y": t[1][1], "yaw": camcal.mat_to_euler(t[0])[2]}
                         for i, t in lay["tags"].items()}
        r["field"] = lay["field"]
    r.pop("poses", None)
    if S.project:
        r["path"] = os.path.relpath(_layout_path(), S.project.path).replace(os.sep, "/")
    return r


PRACTICE_MOUNT = (0.28, -0.12, 0.52, 0.0, -18.0, 8.0)
PRACTICE_SPOTS = [{"side": "front", "distance_m": 2.0, "lateral_m": 0.0, "height_m": 0.6, "tag_id": 7},
                  {"side": "front", "distance_m": 1.5, "lateral_m": 0.5, "height_m": 0.6, "tag_id": 7},
                  {"side": "front", "distance_m": 2.6, "lateral_m": -0.4, "height_m": 0.6, "tag_id": 7}]


def api_camcal_solve(body):
    """The camera mount from every spot taken (or from practice spots)."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    cam = body.get("camera") or "front"
    if body.get("practice"):
        placements = plant.camera_sightings(PRACTICE_MOUNT, PRACTICE_SPOTS)
    else:
        placements = body.get("placements") or []
    r = camcal.solve(cam, placements, _camera_mounts().get(cam))
    r["ok"] = True
    r["practice"] = bool(body.get("practice"))
    if r["practice"]:
        r["placements"] = [{k: v for k, v in p.items() if k != "samples"} | {"count": len(p["samples"])}
                           for p in placements]
        r["true_mount"] = dict(zip(("x", "y", "z", "roll", "pitch", "yaw"), PRACTICE_MOUNT))
        r["edit"] = None
    if r.get("edit"):
        f, p, v = r["edit"]
        r["edits"] = [{"file": f, "path": list(p), "value": v}]
    r["current"] = _camera_mounts().get(cam)
    return r


PRACTICE_PORTS = (0, 1, 2, 3, 16, 17, 18, 19)


def _pdh_plot(ch, rep):
    """What the Wiring tab graphs: the channels that rose, and when each motor was pulsed."""
    ports = sorted({r["port"] if r["port"] is not None else r.get("port_guess") for r in rep["rows"]} - {None})
    t, slot, on = ch.get("t") or [], ch.get("slot") or [], ch.get("on") or []
    spans, i, n = [], 0, min(len(t), len(slot), len(on))
    while i < n:
        if not on[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and on[j + 1] and slot[j + 1] == slot[i]:
            j += 1
        k = int(slot[i])
        row = rep["rows"][k] if k < len(rep["rows"]) else {}
        spans.append({"x0": t[i], "x1": t[j], "name": row.get("name", f"pulse {k}"),
                      "port": row.get("port"), "rise_a": row.get("rise_a")})
        i = j + 1
    return {"t": t, "channels": {str(p): ch.get(f"pdh{p}") or [] for p in ports}, "pulses": spans}


def api_wiring_wiggle(query=None):
    """Practice for the wiggle test: a made-up robot's live snapshot, with one loose CAN plug and
    one loose power lead that act up only while their step is being wiggled."""
    import random

    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    m = S.wiring_map()
    chain = m["buses"][0]["chain"]
    devices = [n for n in chain if n not in ("roboRIO", "PDH")]
    q = query or {}
    st = S.__dict__.get("_wiggle")
    if q.get("reset") or not st or st["chain"] != chain:
        k = min(4, len(chain) - 2)
        st = S._wiggle = {"chain": chain, "bad_seg": [chain[k], chain[k + 1]],
                          "bad_power": devices[len(devices) // 3] if devices else None,
                          "rows": {n: {"name": n, "present": 1, "dropouts": 0, "resets": 0, "brownouts": 0}
                                   for n in devices},
                          "can": [0.35, 0, 0, 0, 0, 0], "rng": random.Random(7)}
    rng, step = st["rng"], q.get("step", "")
    if step == "can:" + "|".join(st["bad_seg"]):
        st["can"][5] += rng.randint(2, 20)
        if rng.random() < 0.25:
            for n in chain[chain.index(st["bad_seg"][1]):-1]:
                st["rows"][n]["dropouts"] += 1
    elif st["bad_power"] and step == "power:" + st["bad_power"]:
        r = st["rows"][st["bad_power"]]
        if rng.random() < 0.3:
            r["resets"] += 1
        elif rng.random() < 0.3:
            r["brownouts"] += 1
    return {"ok": True, "practice": True,
            "snapshot": {"motors": [dict(r) for r in st["rows"].values()], "can": list(st["can"])}}


def _heard_practice(m, reset):
    """A made-up robot for the one-walk wiggle test: its CAN listener is on, and one loose plug opens for
    a moment every few looks, taking everything past it with it."""
    import random

    from . import canheard as CH

    chain = m["buses"][0]["chain"]
    kinds = wiring.devices_by_name(S.project, m)
    told = [n for n in chain[1:] if n == "PDH" or (kinds.get(n) or {}).get("kind", "controller") == "controller"]
    st = S.__dict__.get("_sweep")
    if reset or not st or st["chain"] != chain:
        k = min(max(1, (2 * len(told)) // 3), len(told) - 1) if told else 0
        st = S._sweep = {"chain": chain, "told": told, "at": k, "rng": random.Random(11),
                         "rows": {n: [0, 0.0] for n in told}, "looks": 0}
    st["looks"] += 1
    if st["told"] and st["looks"] > 3 and st["rng"].random() < 0.3:
        gap = round(st["rng"].uniform(0.04, 0.14), 3)
        for n in st["told"][st["at"]:]:
            st["rows"][n][0] += 1
            st["rows"][n][1] = max(st["rows"][n][1], gap)
    devices = [{"device": i + 1, "can_id": i + 1, "name": n, "pdh": n == "PDH", "since": 0.004,
                "count": st["rows"][n][0], "longest": st["rows"][n][1]} for i, n in enumerate(st["told"])]
    motors = [{"name": n, "present": 1, "dropouts": 0, "resets": 0, "brownouts": 0} for n in st["told"] if n != "PDH"]
    return {"on": True, "devices": devices}, {"motors": motors, "can": [0.35, 0, 0, 0, 0, 0]}


def api_wiring_heard(query=None):
    """Decision 429, the one-walk wiggle test: the robot's CAN listener now, and what went quiet since
    the caller's last look (``prev``: the ``counts`` this returned then), each with the cable it points
    at (canheard.blinks). Nothing is kept here between two looks. ``practice``: a made-up robot."""
    from . import canheard as CH

    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    q = query or {}
    m = S.wiring_map()
    try:
        prev = json.loads(q.get("prev") or "null")
    except ValueError:
        prev = None
    if q.get("practice"):
        st, snap = _heard_practice(m, bool(q.get("reset")))
    else:
        snap = _wiring_snapshot()
        st = snap.get("heard") or {"on": False, "devices": []}
    return {"ok": True, "practice": bool(q.get("practice")),
            "connected": bool(q.get("practice")) or bool(S.link and S.link.is_connected()),
            "on": bool(st.get("on")), "counts": CH.counts(st),
            "blinks": CH.blinks(prev if isinstance(prev, dict) else None, st, m),
            "snapshot": {"motors": snap.get("motors"), "can": snap.get("can")}}


def api_wiring_plug(query=None):
    """Decision 426, the one-plug check: with one CAN plug pulled (the one going into ``first`` on
    ``bus``), which devices the robot still hears against which the map puts past that plug
    (wiring.plug_check). Without ``first``: the plugs that can be pulled. ``practice``: a made-up robot
    ("wrong": with one device somewhere the map doesn't have it)."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    q = query or {}
    m = S.wiring_map()
    buses = m.get("buses") or []
    bus = next((b for b in buses if b.get("name") == q.get("bus")), buses[0] if buses else None)
    if not bus:
        return {"ok": False, "error": "The map has no CAN bus yet: Edit the map."}
    practice, first = q.get("practice"), q.get("first")
    if practice:
        # Only what a robot reports: its motor controllers, not a gyro or a sensor on the same cable.
        kinds = wiring.devices_by_name(S.project, m)
        only = [n for n in bus["chain"][1:] if (kinds.get(n) or {}).get("kind", "controller") == "controller"]
        rows = wiring.plug_practice(bus, first, practice == "wrong", only)
    else:
        rows = {r["name"]: r for r in (_wiring_snapshot().get("motors") or []) if r.get("name")}
    out = {"ok": True, "bus": bus.get("name"), "practice": bool(practice),
           "connected": bool(practice) or bool(S.link and S.link.is_connected()),
           "confirmed": bool(bus.get("orderConfirmed")), "spots": wiring.plug_spots(bus, rows)}
    if first:
        out["check"] = wiring.plug_check(bus, first, rows, len(buses) > 1)
    return out


def api_wiring_pdhfind(query=None):
    """PDH ports found from a pdh_map run, a practice log, or (read-only) practice data."""
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    q = query or {}
    m = S.wiring_map()
    if q.get("practice"):
        names = [f"{n} {part}" for n in S.project.module_names() for part in ("drive", "steer")]
        ports = list(PRACTICE_PORTS[:len(names)]) + [None] * max(0, len(names) - len(PRACTICE_PORTS))
        if len(ports) > 3:
            ports[3] = None   # one motor fed from somewhere else, to show what that looks like
        ch, notes, meta = plant.pdh_pulses(names, ports, background={20: 2.5})
        rep = pdhports.from_pulses({"channels": ch, "notes": notes, "meta": meta}, m)
        rep["practice"] = True
        rep["plot"] = _pdh_plot(ch, rep)
    elif q.get("run"):
        doc = runs.load(q["run"])
        rep = pdhports.from_pulses(doc, m)
        rep["plot"] = _pdh_plot(doc.get("channels") or {}, rep)
    elif q.get("log"):
        rep = pdhports.from_log(_log_series(q["log"]), m)
    else:
        return {"ok": False, "error": "Say where to look: a run, a log, or practice."}
    rep["ok"] = True
    rep["mapped"] = m.get("pdhPorts") or {}
    return rep


def api_wiring_termination(body):
    """A bus's termination from one or two multimeter readings at its far end (with its terminator
    in, then out); "OL" is open."""
    b = body or {}
    bus = None
    if S.project and b.get("bus"):
        bus = next((x for x in S.wiring_map().get("buses") or [] if x.get("name") == b.get("bus")), None)
    return wiring.termination_pair(wiring.parse_ohms(b.get("ohms")), wiring.parse_ohms(b.get("without")), bus)


def api_export(body):
    doc = runs.load(body["file"])
    path = os.path.join(runs.RUNS, os.path.splitext(doc["_file"])[0] + ".wpilog")
    names = akit.export_run(doc, path)
    return {"ok": True, "path": path, "entries": len(names), "sysid": doc.get("test") == "drive_ff"}


def api_predict(body):
    """'What if': the same run, predicted with changed gains. Gains not given keep their value."""
    doc = runs.load(body["file"])
    if body.get("pod"):
        doc = advisor.pod_doc(doc, body["pod"])  # from that pod's own gains
    now = {k: float(v) for k, v in (doc.get("gains") or {}).items() if isinstance(v, (int, float))}
    new = dict(now)
    new.update({k: float(v) for k, v in (body.get("gains") or {}).items()})
    lim = S.limits() if not doc.get("practice") else {"steer": 20.0, "drive": 40.0}
    loop = "steer" if doc.get("test") == "steer_step" else "drive"
    if loop == "steer":
        kind = None
    elif doc.get("practice"):
        kind = (doc.get("meta") or {}).get("pod_motor")  # the pod drives with the robot's motor (a Vortex)
    else:
        kind = S.project.drive_kind() if S.project else None
    return predict.predict(doc, now, new, int(body.get("module", 0)), current_limit=lim.get(loop),
                           motor_kind=kind)


def api_analyze(body):
    doc = runs.load(body["file"])
    rep = advisor.analyze(doc, doc.get("gains"), measured_forward_m=body.get("tape_forward"),
                          measured_lateral_m=body.get("tape_lateral"),
                          measured_heading_deg=body.get("tape_heading"))
    if body.get("tape_forward") is not None and S.project:
        # The tape is what the straight-line step is graded on: it ticks (or un-ticks) the step.
        progress.record_run(S.project.name, doc, rep, doc.get("_file"))
    return rep


def api_maneuvers(_):
    """The accuracy maneuvers for the Calibrate tab's picker, in the robot library's order."""
    from . import maneuvers
    return {"ok": True, "maneuvers": maneuvers.listing(), "budget_per_m": maneuvers.BUDGET_PER_M,
            "families": {f["key"]: f for f in maneuvers.FAMILIES.values()}}


def api_offsets(body):
    doc = runs.load(body["file"])
    return advisor.offsets_from_capture(doc, S.project.offsets() if S.project else {})


def api_handcheck(body):
    doc = runs.load(body["file"])
    out = advisor.hand_check(doc, body.get("kind", "wheel"), int(body.get("sign", 1)))
    g = (out.get("gyro") or {}).get("heading") if body.get("kind") == "gyro" else None
    if g and g["verdict"] == "INVERTED" and S.project:
        # The one setting that flips it: offered as a change to review, never written here.
        now = S.project.gyro()["inverted"]
        out["gyro"]["fix"] = {"file": "swervedrive.json", "path": list(S.project.key_path("swervedrive.json", ("invertedIMU",))),
                              "value": not now}
    return out


def api_symptoms(_):
    """Every problem Troubleshoot knows, with the groups it shows under (kind of problem, and device
    or system), and those groups' names in order."""
    return {"symptoms": [{"id": s["id"], "title": s["title"], "looks_like": s["looks_like"],
                          **diagnose.groups(s["id"]), "causes": diagnose.causes_of(s["id"])} for s in diagnose.SYMPTOMS],
            "groups": {"issues": [list(g) for g in diagnose.ISSUES], "devices": [list(g) for g in diagnose.DEVICES],
                       "causes": [[k, n, n] for k, n, _w, _at in diagnose.CAUSES]},
            # The flow chart's start (decision 118): "What is the robot doing?", its branches and the tiers.
            "entry": [{"key": k, "label": label, "looks_like": looks, "symptoms": list(ids)}
                      for k, label, looks, ids in getattr(diagnose, "ENTRY", [])],
            "tiers": [{"tier": t, "name": n} for t, n in getattr(diagnose, "TIERS", [])],
            # Group by cause (decision 119): what each cause is and where it lives, for its header.
            "causes": [{"id": k, "name": n, "what": w, "where": at} for k, n, w, at in diagnose.CAUSES]}


def api_symptoms_find(q):
    """Decision 705: the problems that the words typed on Start here fit best, the closest first. Ids only:
    the page already holds every problem's title and what it looks like. ``views`` (decision 721): the
    lookups those words fit, Status lights or Build quality, which the page offers before the problems.
    ``read`` (decision 740), only when there is one: the typed words that had a slip of the fingers in
    them, each with the word it was read as."""
    words = str((q or {}).get("q") or "")[:findproblem.LONGEST]
    read = findproblem.mended(words)
    return {"ok": True, "q": words, "ids": findproblem.find(words), "views": findproblem.lookups(words),
            **({"read": read} if read else {})}


def api_causes(_):
    """Start here's files strip (decisions 115, 119): each cause as the files show it, and whether the robot runs these
    files' CAN IDs (only with a robot connected)."""
    lint = yagslcfg.lint(S.project) if S.project else []
    motors = S.link.motors().get("motors") if S.link and S.link.is_connected() else None
    return {"ok": True, "causes": diagnose.cause_states(lint),
            "deployed": diagnose.deployed_state(_module_ids(), motors, _spark_settings(motors))}


def _spark_settings(motors):
    """Decision 555: what each swerve SPARK says it has, against the robot's files (sparkset). None with nothing to
    compare, or when the robot's CAN IDs aren't these files': then it is another robot, or other files."""
    files = _module_ids()
    if not files or diagnose.deployed_state(files, motors)["state"] != "ok":
        return None
    return sparkset.of_robot(S.project, motors)


def _module_ids():
    """Each module's two CAN IDs in the robot's files: ``{module: {"drive": id, "angle": id}}``."""
    files = {}
    if S.project:
        for n in S.project.module_names():
            m = S.project.module(n)
            files[n] = {"drive": (m.get("drive") or {}).get("id"), "angle": (m.get("angle") or {}).get("id")}
    return files


def _live_evidence():
    """Decisions 479 and 480: what the robot itself says right now, for Troubleshoot's checks (E-stopped;
    the battery at rest). Nothing when not connected; a simulated battery is not read.
    Decision 762: and what it shows at rest: every controller heard on CAN, no faults, the gyro ready. Not
    from the simulator, which has none of that hardware to read."""
    try:
        if S.link and S.link.is_connected():
            live = S.link.live()
            try:
                names = list(S.link.robot_info()["modules"])
            except Exception:  # noqa: BLE001 - without the names, the readings that need none are still given
                names = []
            real = S.target != "sim"
            return diagnose.live_checks(live, battery=real, settings=_spark_settings(live.get("motors")),
                                        names=names, hardware=real)
    except Exception:  # noqa: BLE001 - evidence only: never a reason for the page to fail
        _trace()
    return []


def _now_said(readings):
    """Decision 763: the live readings in the form a page compares: ``{id: [level, words]}``. The words only
    for a reading of the moment (which controller is silent, which fault): a battery's voltage moves every
    second, and its level is what the answer hangs on."""
    return {x["id"]: [x["level"], x["title"] if x.get("moment") else ""] for x in readings}


def api_trouble_now(_=None):
    """Decision 763: what the robot says at this moment, for a Test page that shows a reading as "right now".
    The page compares it with what it was drawn from (``now`` in /api/diagnose's answer) and asks the
    evidence again when the two differ. Nothing with no robot connected."""
    return {"ok": True, "live": _now_said(_live_evidence())}


def api_diagnostics(body=None):
    """Run diagnostics (decision 123): the network check afresh, the robot's files, and what the
    robot's own live checks flag now, swept across every problem (diagnose.sweep). About 15 s, the
    network check's time; without a robot it still reads the files and this laptop."""
    net = api_netcheck({}) if not (body or {}).get("skip_net") else S.netcheck_last
    lint = yagslcfg.lint(S.project) if S.project else []
    connected = bool(S.link and S.link.is_connected())
    flags = list(S.flags) if connected else []
    findings = diagnose.own_findings(diagnose.sweep(lint, flags, net, _live_evidence()), _robot_team())   # decision 746
    return {"ok": True, "findings": findings, "connected": connected,
            "readonly": connected and standardnt.is_readonly(S.link),
            "net_error": (net or {}).get("error"), "project": S.project.name if S.project else None,
            "when": time.strftime("%I:%M %p").lstrip("0")}


def _flip_rows(p, what):
    """Decision 467: one true/false setting as the robot's files have it now, in each place it is set:
    ``[{"name", "file", "path", "now"}]``. ``what``: drive, angle or absolute (one row a module), or gyro."""
    if what == "gyro":
        return [{"name": "", "file": "swervedrive.json", "path": ["invertedIMU"], "now": bool(p.gyro()["inverted"])}]
    key = {"drive": ("inverted", "drive"), "angle": ("inverted", "angle"), "absolute": ("absoluteEncoderInverted",)}[what]
    rows = []
    for n in p.module_names():
        v = p.module(n)
        for k in key:
            v = v.get(k) if isinstance(v, dict) else None
        rows.append({"name": n, "file": f"modules/{n}.json", "path": list(key), "now": bool(v)})
    return rows


def _net_evidence(sid):
    """Decision 679: the last network check while it can answer for the robot as it is now, and else how
    many seconds old it is: ``(result or None, age or None)``. It answers when it ran no more than
    NET_FRESH_S before now, or before this problem's walk was opened: one made during a walk stays that
    walk's evidence however long the walk takes, so nothing changes under a person half way through."""
    if not S.netcheck_last:
        return None, None
    if not S.netcheck_at:
        return S.netcheck_last, None
    now = time.time()
    walk = S.case.get("since") if S.case and S.case.get("symptom") == sid else None
    if S.netcheck_at >= min(now, walk or now) - diagnose.NET_FRESH_S:
        return S.netcheck_last, None
    return None, now - S.netcheck_at


def _plain_title(c):
    """A network check line's title without the age decision 682 puts on a line from an earlier day."""
    tail = f" ({c['old']})" if c.get("old") else ""
    return c["title"][:-len(tail)] if tail and str(c.get("title") or "").endswith(tail) else c.get("title")


def _fixed_at(c):
    """When the newest fix of each check of a case was marked done: ``{check: unix seconds}`` (decision 687).
    A case started over (decision 676) asks every check again as if for the first time: the fixes marked
    before that are forgotten."""
    out = {}
    for e in (c or {}).get("entries") or []:
        if e.get("kind") == "pickup" and e.get("how") == "start":
            out.clear()
        elif e.get("kind") == "answer" and e.get("why") == "fixed" and isinstance(e.get("check"), int):
            out[e["check"]] = e["t"]
    return out


def _wiggle_found():
    """Decision 766: the last whole Wiggle test on this robot, ``{"ok", "said", "t"}``, or None. The Wiring tab
    marks one only when every step was walked against a live robot: a practice, a test that was stopped and
    the simulator's leave no mark."""
    m = progress.load(S.project.name).get("wire_wiggle") if S.project else None
    return _mark_found(m, "Nothing dropped when a plug moved", "Something dropped when a plug moved")


def _mark_found(m, fine, bad):
    """A tool's mark as what it found: ``{"ok", "said", "t"}``, or None without a mark or its time. ``said`` is
    the mark's own words, else ``fine`` or ``bad``; the page ends the sentence."""
    t = progress.mark_time(m)
    if not t:
        return None
    ok = m.get("result") == "pass"
    return {"ok": ok, "t": t, "said": str(m.get("detail") or "").strip().rstrip(".") or (fine if ok else bad)}


def _ohms_found():
    """Decision 767: the newest verdict of the Wiring tab's Termination check on this robot, ``{"ok", "said",
    "t"}``, or None. It is marked for each CAN bus, and only when the readings add up to a verdict; with more
    than one bus measured, the words say which."""
    prog = progress.load(S.project.name) if S.project else {}
    marks = {k: m for k, m in prog.items() if k.partition(":")[0] == "wire_ohms"}
    if not marks:
        return None
    key = max(marks, key=lambda k: progress.mark_time(marks[k]))
    got = _mark_found(marks[key], "About 60 ohms: correctly terminated", "Not the 60 ohms of two terminators")
    bus = key.partition(":")[2]
    if got and bus and len(marks) > 1:
        got["said"] = f"On {bus}: {got['said']}"
    return got


def api_trouble_hand(body):
    """Decision 768: a hand test ended (web/robotview.js): ``{"kinds", "done", "results": [{"kind", "name", "what",
    "text"}]}``. Kept for the checks it runs beside, and a line in the case being worked. Not from the simulator,
    where there is no wheel to roll, nor from a robot that runs other files than the ones open."""
    b = body if isinstance(body, dict) else {}
    kinds = [k for k in ("wheel", "steer") if k in (b.get("kinds") or [])]
    results = [{"kind": r["kind"], "name": str(r.get("name") or "")[:40], "what": r["what"], "text": str(r.get("text") or "")[:200]}
               for r in (b.get("results") or [])[:32]
               if isinstance(r, dict) and r.get("kind") in kinds and r.get("what") in ("ok", "swap", "back", "nothing")]
    if not (results and S.project and S.link and S.link.is_connected()) or S.target == "sim" or _in_sim() or _other_robot():
        return {"ok": True, "kept": False}
    done = b.get("done") is True
    S.hand = {"robot": S.project.name, "t": time.time(), "kinds": kinds, "done": done, "results": results}
    found = [r for r in results if r["what"] != "ok"]
    _case_add("hand", ok=done and not found, done=done, parts=kinds, said=diagnose.hand_said(found)[:200] if found else "")
    return {"ok": True, "kept": True}


def _hand_found():
    """The last hand test that ended on this robot, or None (``api_trouble_hand``)."""
    return S.hand if S.hand and S.project and S.hand["robot"] == S.project.name else None


def _open_fixes(sid):
    """``_fixed_at`` for this problem's open case on this robot, or nothing: no cases kept, or none open."""
    robot = S.project.name if S.project else None
    if not (robot and _keeps_cases()):
        return {}
    from . import caselog
    try:
        return _fixed_at(caselog.open_case(robot, sid, None, create=False)[0])
    except Exception:  # noqa: BLE001 - evidence only: without it a suggestion stands as it did
        _trace()
        return {}


def _last_fix(for_s=diagnose.TOOL_FRESH_S, of=None):
    """Decision 770: the newest fix marked done on this robot, in any problem, while a tool's result from before
    it could still speak (caselog.last_fix; ``for_s`` seconds), or None. ``of``: only these checks' fixes."""
    robot = S.project.name if S.project else None
    if not (robot and _keeps_cases()):
        return None
    from . import caselog
    try:
        return caselog.last_fix(robot, time.time() - for_s, of=of)
    except Exception:  # noqa: BLE001 - evidence only: without it a suggestion stands as it did
        _trace()
        return None


def _log_before(c, given_at):
    """Decision 692: the checks of a case whose fix was marked done after the match logs pointed at the
    problem (``given_at``, unix seconds): for them the logs are from before the fix. A problem opened from
    the logs again after a fix is left alone: that log may be a newer match. Not known when: none."""
    return {i for i, t in _fixed_at(c).items() if given_at and t >= given_at}


def _net_before_fix(sid, net):
    """Decision 687: ``{check: {"ids": [...], "ran": bool}}`` for diagnose.evaluate: for each check of this
    problem's open case that a fix was marked done on, the network check's failures and warnings that say
    nothing newer than that fix (none: ``ids`` is empty, and what it finds there is new since the fix).

    After "I did the fix" the tool reads the same Driver Station session again (the robot not yet back on, or
    never off), and the drop from before the fix made it say the fix had not worked. Now a line counts
    against a fix only when something was added to it after the fix:

    * a network check that has not run since the fix: every line of it (``ran`` False);
    * a Driver Station session's line that read the same when the fix was marked (dslog.checks_as_of);
    * a line from the robot's match log, when that log was made before the fix.
    """
    robot = S.project.name if S.project else None
    if not (net and robot and _keeps_cases()):
        return {}
    from . import caselog, dslog
    try:
        c, _ = caselog.open_case(robot, sid, None, create=False)
        fixed = _fixed_at(c)
        if not fixed:
            return {}
        said = [x for x in net.get("checks") or [] if x.get("level") in ("fail", "warn")]
        name = (net.get("ds_log") or {}).get("name")
        match_ids, match_t = S.netcheck_match or ((), 0)
        out = {}
        for i, t in fixed.items():
            ran = bool(S.netcheck_at and S.netcheck_at > t)
            if not ran:
                same = {x.get("id") for x in said}
            else:
                same = set(match_ids) if match_t and match_t <= t else set()
                ours = [x for x in said if x.get("group") == dslog.GROUP]
                if ours and name:
                    then = {(x["id"], x["level"], x["title"]) for x in dslog.checks_as_of(name, t)}
                    same |= {x["id"] for x in ours if (x["id"], x.get("then") or x["level"], _plain_title(x)) in then}
            out[i] = {"ids": sorted(x for x in same if x), "ran": ran}     # decision 690: with none, what it finds is new
        return out
    except Exception:  # noqa: BLE001 - evidence only: without it the lines count as they did
        _trace()
        return {}


def _robot_team():
    """The team of the robot being worked on: the number typed at the top while that robot is wanted, else the
    project's. None when neither says."""
    from . import link as L

    try:
        typed = int((S.wanted or {}).get("team") or 0)
    except (TypeError, ValueError):
        typed = 0
    return typed or (L.team_from_project(S.project.path) if S.project else None)


def api_diagnose(sid):
    lint = yagslcfg.lint(S.project) if S.project else []
    # Decision 601: a flag from before the robot went away is no answer about it now.
    flags = S.flags if S.link and S.link.is_connected() else []
    net, net_ago = _net_evidence(sid)
    live = _live_evidence()
    ev = diagnose.evaluate(sid, lint, flags, net, live, yagslcfg.not_judged(S.project), _net_before_fix(sid, net))
    ev["now"] = _now_said(live)      # decision 763: what the readings were when this was worked out
    if net_ago:
        ev["net_ago"] = round(net_ago)   # decision 679: it ran, too long ago to answer: the page says how long
    # Decision 466: errors in the files that this problem's checks don't ask about.
    ev["unasked"] = diagnose.unasked(sid, lint)
    if S.project:
        for c in ev.get("checks") or []:
            if not c.get("flip"):
                continue
            try:
                c["flips"] = [{"what": w, "rows": _flip_rows(S.project, w)} for w in c["flip"]]
            except Exception:  # noqa: BLE001 - a file the page can't flip is still a check a person can answer
                _trace()
    live = S.link.gains() if S.link and S.link.is_connected() and not standardnt.is_readonly(S.link) else None
    # Decision 394: what a test it asks for said the last time.
    robot = S.project.name if S.project else None
    ev = diagnose.add_runs(ev, lambda t: runs.list_runs(40, test=t, real=True, robot=robot),   # decision 416: by test
                           robot, live=live, load=runs.load)
    _last_runs_seen(ev)
    if S.project and any((ev.get("id"), c.get("short")) in diagnose.STICK_CHECKS for c in ev.get("checks") or []):
        try:      # decision 512
            # Decision 693: joystick checks saved before the fix of the check they answer suggest nothing.
            fixed = _open_fixes(sid)
            since = next((fixed[i] for i, c in enumerate(ev.get("checks") or [])
                          if i in fixed and diagnose.STICK_CHECKS.get((ev.get("id"), c.get("short"))) == "rest"), None)
            # Decision 771: nor ones saved before a fix of the sticks that was made in another problem.
            other = _last_fix(controllers.REST_DAYS * 86400.0, diagnose.STICK_FIXES)
            other = other if other and other["t"] > (since or 0) else None
            since = other["t"] if other else since
            rest = controllers.rest_answer(runs.controller_log(), S.project, since=since)
            if rest and other:
                rest["for"] = other["for"]
            diagnose.add_sticks(ev, controllers.deadband_answer(S.project), rest)
        except Exception:  # noqa: BLE001 - code it can't read is still a question a person can answer
            _trace()
    if S.project and any((ev.get("id"), c.get("short")) in diagnose.WIGGLE_CHECKS for c in ev.get("checks") or []):
        try:      # decision 766: what the Wiggle test just found, for the check that sent a person to it
            diagnose.add_wiggle(ev, _wiggle_found(), _open_fixes(sid), time.time(), _last_fix())
        except Exception:  # noqa: BLE001 - evidence only: never a reason for the page to fail
            _trace()
    if S.project and any((ev.get("id"), c.get("short")) in diagnose.OHMS_CHECKS for c in ev.get("checks") or []):
        try:      # decision 767: what the Termination check made of the meter's readings
            diagnose.add_ohms(ev, _ohms_found(), _open_fixes(sid), time.time(), _last_fix())
        except Exception:  # noqa: BLE001 - evidence only: never a reason for the page to fail
            _trace()
    if _hand_found() and any((ev.get("id"), c.get("short")) in diagnose.HAND_CHECKS for c in ev.get("checks") or []):
        try:      # decision 768: what the hand test beside the check just found
            diagnose.add_hand(ev, _hand_found(), _open_fixes(sid), time.time(), _last_fix())
        except Exception:  # noqa: BLE001 - evidence only: never a reason for the page to fail
            _trace()
    if ev.get("id") == "wont_deploy" and S.project and _DEPLOY["job"] is not None:
        try:      # decision 664: how the last deploy from this page ended
            job = _DEPLOY["job"].view()
            if not job["running"] and job.get("robot") == S.project.name:
                diagnose.add_deploy(ev, job)
        except Exception:  # noqa: BLE001 - evidence only: never a reason for the page to fail
            _trace()
    try:
        codelines.add(ev, S.project)      # decision 513: the lines a question about the code asks about
    except Exception:  # noqa: BLE001
        _trace()
    try:
        from . import flaglog
        ev["before"] = flaglog.outcomes_for(robot, ev.get("id") or diagnose.MERGED.get(sid, sid))   # decision 424
    except Exception:  # noqa: BLE001
        _trace()
    return diagnose.own_address(ev, _robot_team())      # decision 746: 10.TE.AM.2 reads as this robot's address


def _last_runs_seen(ev):
    """Decision 418: beside a check's last run, which of the problems it found are new and which were
    there in every session (``last_run["seen"]``). A few older runs are judged again on each visit."""
    from . import runtrend as RT
    for c in ev.get("checks") or []:
        r = c.get("last_run")
        if not r:
            continue
        try:
            me = runs.summary_of(r["file"]) or {}
            rows = runs.list_runs(RT.ROWS_MAX, test=me.get("test"), robot=me.get("robot"), env=me.get("env"),
                                  where=lambda x: not x.get("practice") and x.get("system") == me.get("system"))
            RT.fill(rows, _judge_again, limit=10)
            h = RT.history(rows, upto=me.get("saved"))
            mine = RT.keys_of(next((x for x in rows if x["file"] == r["file"]), {}))
            r["seen"] = [{"title": it["title"], "word": it["word"], "label": it["label"], "text": it["text"]}
                         for k, it in h["items"].items() if k in mine and it.get("label")][:4]
        except Exception:  # noqa: BLE001
            _trace()


def api_practice(body):
    loop = body.get("loop", "steer")
    surface = body.get("surface", "floor")
    g = {k: float(v) for k, v in (body.get("gains") or {}).items()}
    # The pod drives with the robot's own drive motor (a Vortex on both robots), so practice
    # teaches that motor's speeds and sensor.
    kind = S.project.drive_kind() if S.project else None
    motor = kind if kind in plant.MOTORS and kind != "neo550" else "neo"
    pod = {"pod_motor": motor}
    lim = S.limits()  # the robot's own current limits, so practice saturates where the robot would
    # Decision 266: the driving level, as the robot's tests take it (gentle 0, normal 1, flat out 2).
    level = levels.as_level(body.get("level"))
    pod["level"] = level
    if loop == "steer":
        ch = plant.steer_step(rehearse.STEER_LEVELS[level], kP=g.get("Steer/kP", 0.01),
                              kI=g.get("Steer/kI", 0), kD=g.get("Steer/kD", 0),
                              i_zone=g.get("Steer/IZone", 0), ramp_s=g.get("Steer/RampS", 0),
                              surface=surface, current_limit=lim["steer"])
        doc = {"test": "steer_step", "module": "FL", "meta": dict(pod)}
    elif loop == "drive":
        m = rehearse.MODULES[0]
        ch = plant.drive_step(rehearse.DRIVE_LEVELS[level], kP=g.get("Drive/kP", 0.002),
                              kI=g.get("Drive/kI", 0), kD=g.get("Drive/kD", 0),
                              ramp_s=g.get("Drive/RampS", 0), surface=surface, motor=motor,
                              current_limit=lim["drive"],
                              meas_period_ms=int(g.get("Drive/VelPeriodMs") or 0) or None,
                              meas_depth=int(g.get("Drive/VelDepth") or 0) or None,
                              ff=(g.get(f"FF/{m}/kS", 0), g.get(f"FF/{m}/kV", plant.nominal_kv(motor)),
                                  g.get(f"FF/{m}/kA", 0)))
        doc = {"test": "drive_step", "module": "ALL", "meta": pod}
    elif loop == "spin_ff":
        ch, meta = plant.spin_ff(moi=6.0, mass=55.0)
        doc = {"test": "spin_ff", "module": "ALL", "meta": meta, "channels": ch, "practice": True,
               "env": "FIELD", "robot": {"name": "practice pod", "modules": rehearse.MODULES}, "outcome": "DONE"}
        hist = [{"modules": {m: {"ok": True, "kA": 0.45, "kV": 2.9} for m in rehearse.MODULES}}]
        rep = advisor.analyze(doc, g, history=hist, mass_kg=55.0, mass_source="practice", moi_estimate=6.6)
        doc.update(report=rep, gains=g)
        return doc
    elif loop == "heading":
        # Decision 305: the heading test on a model robot (plant.heading_hold), on the floor.
        ch, meta = plant.heading_hold(kP=g.get("Heading/kP", 0.4), kI=g.get("Heading/kI", 0), kD=g.get("Heading/kD", 0.01))
        surface = "floor"
        doc = {"test": "heading", "module": "ALL", "meta": dict(meta, **pod)}
    elif loop == "slip":
        ch, meta = plant.wall_push(mu_static=float(body.get("mu", 1.1)),
                                   limit_before_a=g.get("Limit/Drive", 40.0), motor=motor)
        doc = {"test": "slip", "module": "ALL", "meta": dict(meta, **pod)}
    else:
        ch = plant.drive_ff(surface=surface, quasi_s=6, max_v=6, motor=motor,
                            meas_period_ms=int(g.get("Drive/VelPeriodMs") or 16),
                            meas_depth=int(g.get("Drive/VelDepth") or 2))
        doc = {"test": "drive_ff", "module": "ALL", "meta": {"kv_nominal": plant.nominal_kv(motor), **pod}}
    doc.update(channels=ch, practice=True, env="FIELD" if surface == "floor" else "BLOCKS",
               robot={"name": f"practice pod ({revspecs.MOTORS[motor]['label']} drive)", "modules": rehearse.MODULES},
               outcome="DONE")
    # The pod is a MAXSwerve on 5.50:1 and 3 inch wheels, so the report can judge its motor too.
    rep = advisor.analyze(doc, g, drive_gear=5.5, wheel_d_in=3.0, drive_kind=motor)
    path = runs.save(doc, rep, g, practice=True)
    doc["report"] = rep
    doc["explain"] = explain.explain(doc, g, {"steer": 20.0, "drive": 40.0})
    doc["_file"] = os.path.basename(path)
    doc["gains"] = g
    return doc


def api_progress_get(_):
    """One robot's progress, with ``states``: every session step's state from the one record, the
    same Day shows (decision 146), so the Guide ticks a step checked on the command line or on Day."""
    p = progress.load(S.project.name if S.project else None)
    if S.project:
        rec = _session_now()
        p["states"] = session.states(rec if rec is not None and not rec.sim and rec.data.get("project") == S.project.name
                                     else None, robot=S.project.name)
    return p


def api_progress_put(body):
    b = dict(body or {})
    if _in_sim():
        # The simulator never ticks a step for the robot (the Guide refuses too, on the page).
        for k in progress.MARK_STEPS:
            b.pop(k, None)
    progress.update(S.project.name if S.project else None, b)
    return api_progress_get(None)


def api_step(body):
    """A person marks one of Day's steps: ``{"step": "sticks", "verdict": "pass"}`` (``""`` undoes it).
    Into the robot's one record, and into today's session if one is open for this robot."""
    b = body or {}
    sid, verdict = str(b.get("step") or ""), str(b.get("verdict") or "")
    if sid not in session.BY_ID:
        return {"ok": False, "error": "Which step?"}
    if verdict not in ("", "pass", "fail", "skip"):
        return {"ok": False, "error": "Mark it pass, fail or skip."}
    if not S.project:
        return {"ok": False, "error": "Pick the robot at the top first."}
    if _in_sim():
        return {"ok": False, "error": "The simulator never ticks a step for the robot: nothing was recorded."}
    rec = _session_now()
    if rec is not None and not rec.sim and rec.data.get("project") == S.project.name:
        rec.verdict("mark", sid, verdict or None, note="In the Guide" if verdict else "Undone in the Guide")
    progress.set_step(S.project.name, sid, verdict or None, "day")
    return {"ok": True}


def api_session_start(body):
    """Starts a session from the Day page, as ``session start`` does on the command line."""
    if not S.project:
        return {"ok": False, "error": "Pick the robot at the top first."}
    sim = S.target == "sim" or _in_sim()
    who = str((body or {}).get("who") or "").strip()[:60]
    rec = session.Record.new(S.project.name, {"sim": sim, "host": None, "team": None}, who or None)
    rec.add("start", note=f"Session for {S.project.name}" + (" in the simulator" if sim else "") + ", from the Guide")
    return {"ok": True, "file": rec.path, "sim": sim}


def api_sim(body):
    if not S.link:
        return {"ok": False, "error": "Not connected."}
    S.link.sim_enable(bool(body.get("on")))
    return {"ok": True}


# ---------------------------------------------------------------------- the season's installers
# One zip of the offline installers and the robots' vendor libraries (installers.py), made in a
# thread: the page asks how it goes once a second.
INSTALLERS = {"job": None}


def _installers():
    from . import installers

    if INSTALLERS["job"] is None:
        INSTALLERS["job"] = installers.Job()
    projects = yagslcfg.find_projects(runs.ROBOTS)
    return installers, INSTALLERS["job"], projects, installers.season(projects)


def api_installers(query=None):
    """What the zip holds (once checked) and how making it goes."""
    import shutil

    I, job, _projects, year = _installers()
    v = job.view()
    out = I.default_out(year) if year else None
    try:
        free = shutil.disk_usage(os.path.dirname(out)).free if out and os.path.isdir(os.path.dirname(out)) else None
    except OSError:
        free = None
    v.update(ok=True, year=year, out=v.get("zip") or out, cache=I.cache_dir(year) if year else None, free=free)
    return v


def _installers_start(make):
    I, job, projects, year = _installers()
    if not year:
        return {"ok": False, "error": "No robot project here says which FRC year it is for."}
    if not job.start(year, projects, make=make):
        return {"ok": False, "error": "Already working on it."}
    return {"ok": True}


def api_installers_check(body=None):
    return _installers_start(False)


def api_installers_make(body=None):
    return _installers_start(True)


def api_installers_stop(body=None):
    _installers()[1].stop()
    return {"ok": True}


def api_installers_show(body=None):
    """Opens File Explorer on the zip just made (only that one: the page names no path)."""
    import subprocess

    path = _installers()[1].view().get("zip")
    if not path or not os.path.isfile(path):
        return {"ok": False, "error": "No zip made yet."}
    subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    return {"ok": True, "path": path}


def api_telemetry(_=None):
    """Decisions 291, 292: whether this laptop shares its logs with the people who build Sloth Tune,
    and how the sending is going (telemetry.py)."""
    from . import telemetry
    return dict(telemetry.status(), ok=True)


def api_telemetry_set(body):
    """Turns sharing on or off. Anyone at the laptop may (Stuart 12-09: a student too)."""
    from . import telemetry
    if not isinstance((body or {}).get("enabled"), bool):
        return {"ok": False, "error": "enabled: true or false"}
    return dict(telemetry.set_enabled(body["enabled"]), ok=True)


GET = {"/api/projects": api_projects, "/api/badfile": api_badfile, "/api/models": api_models, "/api/day": api_day, "/api/lint": api_lint, "/api/state": api_state, "/api/autotune": api_autotune,
       "/api/systems/autotune": api_sys_autotune,
       "/api/camera/lighting": api_camera_lighting_state, "/api/newfield": api_newfield, "/api/field": api_field, "/api/fieldplan": api_fieldplan,
       "/api/live": api_live, "/api/trouble/now": api_trouble_now, "/api/leds/patterns": api_leds_patterns, "/api/runs": api_runs, "/api/backlash": api_backlash, "/api/symptoms": api_symptoms, "/api/symptoms/find": api_symptoms_find, "/api/maneuvers": api_maneuvers,
       "/api/progress": api_progress_get, "/api/wiring": api_wiring, "/api/logs": api_logs, "/api/browse": api_browse, "/api/robots": api_robots, "/api/numbers": api_numbers, "/api/util/tools": api_util_tools,
       "/api/postmatch": api_postmatch, "/api/postmatch/pull": api_postmatch_pull_state,
       "/api/ownchecks": api_ownchecks, "/api/firstday": api_firstday, "/api/firstday/report": api_firstday_report,
       "/api/postmatch/autos": api_postmatch_autos, "/api/postmatch/season": api_postmatch_season,
       "/api/postmatch/activity": api_postmatch_activity, "/api/postmatch/steps": api_postmatch_steps, "/api/offfield": api_offfield,
       "/api/cad": api_cad, "/api/robotcode": api_code, "/api/deploy": api_deploy_state, "/api/unsaved": api_unsaved,
       "/api/teamcode": api_teamcode, "/api/teamcode/compare": api_teamcode_compare,
       "/api/robotlog": api_robotlog, "/api/watch": api_watch, "/api/systems": api_systems,
       "/api/designs": api_designs,
       "/api/logsummary": api_logsummary, "/api/buildquality": api_buildquality, "/api/wiring/pdhfind": api_wiring_pdhfind,
       "/api/wiring/wiggle": api_wiring_wiggle, "/api/wiring/plug": api_wiring_plug, "/api/wiring/heard": api_wiring_heard, "/api/geometry/spin": api_geometry_spin,
       "/api/survey/state": api_survey_state, "/api/ppcheck": api_ppcheck,
       "/api/motors/inventory": api_motor_inventory, "/api/battery": api_battery,
       "/api/brownout": api_brownout, "/api/brownout/sag": api_brownout_sag,
       "/api/controllers/code": api_controllers_code, "/api/controllers/history": api_controllers_history,
       "/api/setup": api_setup, "/api/parts": api_parts, "/api/parts/plan": api_part_plan,
       "/api/bringup": api_bringup, "/api/installers": api_installers, "/api/causes": api_causes,
       "/api/telemetry": api_telemetry, "/api/response": api_response}
POST = {"/api/telemetry": api_telemetry_set, "/api/project": api_set_project, "/api/badfile/fix": api_badfile_fix, "/api/connect": api_connect, "/api/numbers/sync": api_numbers_sync, "/api/util/launch": api_util_launch, "/api/util/teams": api_util_teams,
        "/api/postmatch/pull": api_postmatch_pull, "/api/ownchecks/try": api_ownchecks_try, "/api/firstday": api_firstday_set,
        "/api/cad/import": api_cad_import, "/api/cad/match": api_cad_match,
        "/api/deploy": api_deploy, "/api/deploy/stop": api_deploy_stop, "/api/deploy/back": api_deploy_back,
        "/api/teamcode/patch": api_teamcode_patch, "/api/teamcode/take": api_teamcode_take, "/api/robotcode/pull": api_code_pull, "/api/robotcode/project": api_code_project,
        "/api/util/controller": api_util_controller, "/api/util/logs": api_util_logs, "/api/util/radio": api_util_radio, "/api/util/firmware": api_util_firmware, "/api/netcheck": api_netcheck, "/api/netcheck/save": api_netcheck_save,
        "/api/disconnect": api_disconnect, "/api/env": api_env, "/api/test": api_test,
        "/api/abort": api_abort, "/api/stop": api_stop, "/api/deadman": api_deadman,
        "/api/autotune/start": api_autotune_start, "/api/autotune/continue": api_autotune_continue,
        "/api/update/start": api_update_start, "/api/quit": api_quit, "/api/restart": api_restart,
        "/api/motors/clear-sticky": api_motors_clear_sticky, "/api/leds/try": api_leds_try,
        "/api/systems/autotune/start": api_sys_autotune_start, "/api/systems/autotune/continue": api_sys_autotune_continue,
        "/api/systems/autotune/stop": api_sys_autotune_stop,
        "/api/autotune/stop": api_autotune_stop, "/api/gyro/command": api_gyro_command,
        "/api/camera/connect": api_camera_connect, "/api/camera/cal/start": api_camera_cal_start,
        "/api/camera/cal/snap": api_camera_cal_snap, "/api/camera/cal/finish": api_camera_cal_finish,
        "/api/camera/cal/cancel": api_camera_cal_cancel, "/api/camera/lighting": api_camera_lighting,
        "/api/camera/lighting/stop": api_camera_lighting_stop, "/api/camera/lighting/restore": api_camera_lighting_restore,
        "/api/newfield/sweep": api_newfield_sweep, "/api/newfield/floor": api_newfield_floor, "/api/newfield/carpet": api_newfield_carpet, "/api/newfield/grip": api_newfield_grip, "/api/fieldimport": api_fieldimport, "/api/newfield/reset": api_newfield_reset,
        "/api/gains": api_gains, "/api/save/preview": api_save_preview, "/api/uxlog": api_uxlog,
        "/api/save/apply": api_save_apply, "/api/analyze": api_analyze,
        "/api/offsets": api_offsets, "/api/handcheck": api_handcheck,
        "/api/practice": api_practice, "/api/progress": api_progress_put,
        "/api/step": api_step, "/api/session/start": api_session_start,
        "/api/designs/read": api_design_read, "/api/sim": api_sim,
        "/api/motors/override": api_motor_override, "/api/predict": api_predict,
        "/api/export": api_export, "/api/wiring/termination": api_wiring_termination,
        "/api/robotlog/clear": api_robotlog_clear, "/api/systems/physics": api_systems_physics,
        "/api/systems/gains": api_systems_gains, "/api/systems/shape": api_systems_shape, "/api/systems/tables": api_systems_tables,
        "/api/response/design": api_response_design,
        "/api/geometry/tape": api_geometry_tape, "/api/geometry/wheels": api_geometry_wheels,
        "/api/camcal/sample": api_camcal_sample, "/api/camcal/solve": api_camcal_solve,
        "/api/survey/start": api_survey_start, "/api/survey/stop": api_survey_stop,
        "/api/survey/solve": api_survey_solve, "/api/gyro": api_gyro, "/api/battery/pick": api_battery_pick,
        "/api/controllers/step": api_controllers_step, "/api/controllers/report": api_controllers_report,
        "/api/controllers/robot": api_controllers_robot,
        "/api/controllers/save": api_controllers_save, "/api/mark": api_mark,
        "/api/parts/start": api_part_start, "/api/parts/mark": api_part_mark, "/api/parts/stop": api_part_stop,
        "/api/bringup/draft": api_bringup_draft,
        "/api/installers/check": api_installers_check, "/api/installers/make": api_installers_make,
        "/api/installers/stop": api_installers_stop, "/api/installers/show": api_installers_show,
        "/api/diagnostics": api_diagnostics}


# ---------------------------------------------------------------------- a match log (126, 127)
def api_diagnostics_log(body=None):
    """Run diagnostics on a match log (decision 126): the robot's files, and every live check the
    log raises when replayed through the monitor, with the robot's own logged checks. No network
    check: a log can't say how this laptop reaches the robot."""
    from . import logreplay
    path = str((body or {}).get("file") or "")
    try:
        series = _log_series(path)
    except (ValueError, OSError) as e:
        return {"ok": False, "error": str(e)}
    lint = yagslcfg.lint(S.project) if S.project else []
    names = S.project.module_names() if S.project else None
    rep = logreplay.diagnostics(series, lint, names, S.limits()["drive"])
    return {"ok": True, "findings": rep["findings"], "connected": False, "net_error": None,
            "project": S.project.name if S.project else None, "when": time.strftime("%I:%M %p").lstrip("0"),
            "log": {"file": path, "name": os.path.basename(path), "about": logreplay.describe(rep),
                    "simulated": rep["simulated"], "replayed": rep["replayed"], "flags": len(rep["flags"])}}


def api_logtune(query=None):
    """Tuning from the driving in a match log (decision 127): per module drive feedforward with its
    confidence, steering tracking, and the slothtune.json edits for the save preview. Nothing is
    written here; the page shows the edits and the person presses Write."""
    from . import passivetune
    path = (query or {}).get("file") or ""
    S.reload_project()
    try:
        series = _tune_series(path)
    except (ValueError, OSError) as e:
        return {"ok": False, "error": str(e)}
    rep = passivetune.analyze(series, S.project)
    _revlog_notes(series, rep)
    rep["file"] = path
    return rep


def _revlog_notes(series, rep):
    """What a .revlog couldn't say: drive motors it never heard from, and speeds read as rpm."""
    if getattr(series, "source", None) != "revlog":
        return
    rep["source"] = "revlog"
    notes = []
    if getattr(series, "missing", None):
        notes.append("No SPARK frames in this log for " + ", ".join(series.missing)
                     + "'s drive motor: check its CAN ID in the module file.")
    if getattr(series, "velocity_units", None) == "rpm":
        notes.append("The drive SPARKs report rpm (no velocity conversion factor), so speeds went "
                     "through the robot's gear ratio and wheel.")
    rep["revlog_notes"] = notes


GET["/api/logtune"] = api_logtune
POST["/api/diagnostics/log"] = api_diagnostics_log


def _match_mechanisms():
    """The mechanisms the A Check names: the robot's own while connected, else slothtune.json's."""
    if S.link and S.link.is_connected():
        try:
            got = [{"name": s["name"], "kind": s.get("kind")} for s in S.link.systems()]
            if got:
                return got
        except Exception:  # noqa: BLE001 - robot code too old to say: the files still answer
            pass
    tune = (S.project.tune if S.project else None) or {}
    return [{"name": n, "kind": (e or {}).get("kind") if isinstance(e, dict) else None}
            for n, e in (tune.get("systems") or {}).items()]


def api_matchcheck(_query=None):
    """Decision 298: the A Check's two lists for this robot, the text the editor starts from, and this
    robot's saved checks."""
    from . import matchcheck as MC
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    S.reload_project()
    tune = S.project.tune or {}
    own = tune.get("matchChecks") if isinstance(tune.get("matchChecks"), dict) else {}
    mechs = _match_mechanisms()
    hist, lists = MC.history(S.project.name), MC.lists(tune, mechs)
    return {"ok": True, "robot": S.project.name, "mechanisms": mechs, "lists": lists,
            "stuck": MC.left_open(hist, lists), "stuck_n": MC.STUCK,   # decision 425: open check after check
            "text": {p: MC.as_text(own.get(p) if isinstance(own.get(p), list) and own.get(p) else MC.default(p)) for p in MC.PHASES},
            "default_text": {p: MC.as_text(MC.default(p)) for p in MC.PHASES},
            "live_words": MC.LIVE, "history": hist}


def api_matchcheck_auto(_query=None):
    """Decision 298b: the auto the robot will run - its chooser's pick, or the one its code always
    builds - and whether that auto's file is deployed (autopick.py)."""
    from . import autopick
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    link = S.link if S.link and S.link.is_connected() else None
    return {"ok": True, "state": autopick.state(S.project, link)}   # its own "ok" is the item's, not this call's


def api_matchcheck_parse(body):
    """The editor's lines as a list, for the save preview; says which lines it couldn't read."""
    from . import matchcheck as MC
    out, errors = {}, []
    for p in MC.PHASES:
        items, errs = MC.from_text((body or {}).get(p, ""))
        if not items:
            errs.append("the list is empty.")
        out[p] = items
        errors += [f"{MC.TITLES[p]}: {e}" for e in errs]
    return {"ok": not errors, "errors": errors, "value": out}


def api_matchcheck_save(body):
    """One finished (or half-finished) check, kept on this laptop."""
    from . import matchcheck as MC
    if not S.project:
        return {"ok": False, "error": "Pick a robot project first."}
    b = body or {}
    phase = b.get("phase")
    if phase not in MC.PHASES:
        return {"ok": False, "error": "Pre-flight or Post-flight?"}
    clean = lambda v, n=200: str(v or "").strip()[:n]  # noqa: E731
    num = lambda v: (float(v) if isinstance(v, (int, float)) or re.fullmatch(r"\s*\d+(\.\d+)?\s*", str(v or "")) else None)  # noqa: E731
    rec = {"phase": phase, "match": clean(b.get("match"), 20), "done": [clean(x, 80) for x in (b.get("done") or [])][:200],
           "open": [clean(x) for x in (b.get("open") or [])][:200], "total": int(b.get("total") or 0),
           # Decision 425: the open items' IDs too, in the same order, so one can be followed from check to check.
           "open_ids": [clean(x, 80) for x in (b.get("open_ids") or [])][:200],
           "battery_in": clean(b.get("battery_in"), 20), "battery_new": clean(b.get("battery_new"), 20),
           "beak_in": num(b.get("beak_in")), "beak_new": num(b.get("beak_new")),
           "notes": clean(b.get("notes"), 2000), "sim": S.target == "sim"}
    pit = b.get("pit") if isinstance(b.get("pit"), dict) else None   # decision 298a: the pit test's results
    if pit:
        rec["pit"] = {"env": clean(pit.get("env"), 10), "stopped": clean(pit.get("stopped"), 80) or None,
                      "results": [{"name": clean(r.get("name"), 80), "level": clean(r.get("level"), 8),
                                   "text": clean(r.get("text"), 200), "skipped": bool(r.get("skipped"))} for r in (pit.get("results") or [])[:40] if isinstance(r, dict)]}
    rec = MC.save(S.project.name, rec)
    hist = MC.history(S.project.name)
    return {"ok": True, "saved": rec, "history": hist,
            "stuck": MC.left_open(hist, MC.lists(S.project.tune or {}, _match_mechanisms()))}


GET["/api/matchcheck"] = api_matchcheck
GET["/api/matchcheck/auto"] = api_matchcheck_auto
POST["/api/matchcheck/parse"] = api_matchcheck_parse
POST["/api/matchcheck/save"] = api_matchcheck_save
POST["/api/trouble/outcome"] = api_trouble_outcome
POST["/api/trouble/case"] = api_trouble_case
POST["/api/trouble/hand"] = api_trouble_hand
GET["/api/trouble/cases"] = api_trouble_cases
GET["/api/trouble/case"] = api_trouble_case_get

# Decision 329: the practice field camera (pfcam_api.py). Its live view, a still and its printable sheets
# aren't JSON: RAW_GET answers them itself, and checks this run's token in the address.
RAW_GET = {}


def _project_variant():
    tune = (S.project.data.get("slothtune.json") or {}) if S.project else {}
    v = str((tune.get("vision") or {}).get("field") or "welded").lower()
    return v if v in fieldsurvey.VARIANTS else "welded"


pfcam_api.install(GET, POST, RAW_GET, lambda: S.project, TOKEN, _project_variant)


IMG_CACHE = "private, max-age=3600"
# Text files go out gzipped when the browser asks (all of them do): 1.2 MB of scripts and the 2 MB
# Wiring drawing are mostly words and coordinates, a fifth of that or less once squeezed. Each file
# is squeezed once per change, keyed by its path, size and time (the page itself every time: it
# carries this run's token and stage bar).
GZIP_TYPES = (".js", ".css", ".svg", ".html", ".json")
_GZ = {}


def accepts_gzip(header):
    """True when an Accept-Encoding header allows gzip (named, and not with q=0)."""
    for part in header.lower().split(","):
        name, _, params = part.partition(";")
        if name.strip() in ("gzip", "*"):
            q = params.strip()
            try:
                return not q.startswith("q=") or float(q[2:]) > 0
            except ValueError:
                return True
    return False


def gzipped(full, data, key=True):
    """data squeezed, remembered per (path, size, mtime) unless key is False."""
    if not key:
        return gzip.compress(data, 6, mtime=0)
    st = os.stat(full)
    k = (full, st.st_size, st.st_mtime_ns)
    hit = _GZ.get(full)
    if hit is None or hit[0] != k:
        hit = _GZ[full] = (k, gzip.compress(data, 6, mtime=0))
    return hit[1]


NO_PROJECT = ("Pick a robot project first.", "Pick the robot code at the top first.", "Pick the robot at the top first.", "Pick the robot code first.")


def _say_bad(r):
    """Decision 582: "Pick a robot project first" is no help when one is picked and a file of it can't be read."""
    if S.bad_file and not S.project and isinstance(r, dict) and r.get("error") in NO_PROJECT:
        return dict(r, error=f"{S.bad_file}. Press Fix it at the top.", code="BAD_FILE")
    return r


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):  # keep the console readable
        pass

    # Decision 241 (12-05, 13:12: 23 deadman heartbeats all answered at one instant, 2-3.8 s late, and the
    # robot stopped a round "Deadman released"): a request the server itself took over half a second to
    # answer goes to uxlog/server-<date>.log, so a stall can be told the server's from the browser's.
    SLOW_S = 0.5

    def parse_request(self):
        self._t0 = time.perf_counter()
        return super().parse_request()

    def _send(self, code, body, ctype="application/json", cache="no-store", headers=()):
        took = time.perf_counter() - getattr(self, "_t0", time.perf_counter())
        if took > self.SLOW_S and self.path.startswith("/api/"):
            _note(f"{self.command} {urlparse(self.path).path} took {took:.2f} s in the server")
        data = body if isinstance(body, bytes) else json.dumps(clean(body)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _host_ok(self):
        # Only this laptop's own address: a page from another site that points its own name at
        # 127.0.0.1 (DNS rebinding) arrives with that name as its Host.
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _guard_origin(self):
        # Only this page may drive the robot: refuse requests from any other site's page, and any
        # request without this run's token (another program, or a page from before a restart).
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if not self._host_ok() or not (origin is None or origin.endswith("//" + host)):
            return False
        return hmac.compare_digest(self.headers.get("X-SlothTune-Token", ""), TOKEN)

    def do_GET(self):
        path = urlparse(self.path).path
        if not self._host_ok():
            return self._send(403, {"ok": False, "error": "wrong host"})
        try:
            if path in GET:
                return self._send(200, _say_bad(GET[path](dict(parse_qsl(urlparse(self.path).query)))))
            if path in RAW_GET:
                return RAW_GET[path](self, dict(parse_qsl(urlparse(self.path).query)))
            if path.startswith("/api/runs/"):
                return self._send(200, api_run(unquote(path[len("/api/runs/"):]),
                                               dict(parse_qsl(urlparse(self.path).query))))
            if path.startswith("/api/diagnose/"):
                return self._send(200, api_diagnose(unquote(path[len("/api/diagnose/"):])))
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            full = os.path.normpath(os.path.join(WEB, rel))
            if not full.startswith(WEB) or not os.path.isfile(full):
                return self._send(404, {"error": "not found"})
            with open(full, "rb") as fh:
                ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
                data = fh.read()
            if rel == "index.html":
                # The stage bar, from stages.py: the one order every screen follows.
                data = data.replace(b"<!--STAGES-->", stages.nav_html().encode(), 1)
                # The page carries this run's token; every change it asks for sends it back.
                data = data.replace(b"</head>", f'<meta name="slothtune-token" content="{TOKEN}">\n</head>'.encode(), 1)
            # Pictures may be kept for an hour: the Wiring drawing is 2 MB and a view showed it twice,
            # each one fetched again. The page itself (it carries this run's token) and every answer
            # stay no-store. Decision 208: the scripts and the style sheet (about 1.5 MB) are kept but
            # checked on every load (no-cache plus an ETag from the file's size and time), so an
            # unchanged file is a 304 with no body and an edited one is never stale.
            cache = IMG_CACHE if rel.startswith("img/") else "no-store" if rel == "index.html" else "no-cache"
            gz = full.lower().endswith(GZIP_TYPES) and accepts_gzip(self.headers.get("Accept-Encoding", ""))
            headers = [("Vary", "Accept-Encoding")] if full.lower().endswith(GZIP_TYPES) else []
            if cache == "no-cache":
                st = os.stat(full)
                tag = f'"{st.st_size:x}-{st.st_mtime_ns:x}{"-gz" if gz else ""}"'
                headers.append(("ETag", tag))
                if tag in [t.strip() for t in (self.headers.get("If-None-Match") or "").split(",")]:
                    self.send_response(304)
                    self.send_header("Cache-Control", cache)
                    for k, v in headers:
                        self.send_header(k, v)
                    self.end_headers()
                    return None
            if gz:
                data = gzipped(full, data, key=rel != "index.html")
                headers.append(("Content-Encoding", "gzip"))
            return self._send(200, data, ctype, cache, headers)
        except Exception as e:  # noqa: BLE001
            _trace()
            return self._send(500, {"ok": False, "error": str(e)})

    def do_POST(self):
        path = urlparse(self.path).path
        # Read the body before anything else, even a refusal: a socket closed with its request still
        # unread is reset on Windows, and the client can lose the answer (the suite's intermittent
        # ConnectionAbortedError in the token test).
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        raw = self.rfile.read(n) if n > 0 else b""
        if not self._guard_origin():
            return self._send(403, {"ok": False, "error": "Refused: this page is out of date or isn't the tool's own. "
                                    "Reload it (the tool may have restarted)."})
        try:
            body = json.loads(raw or b"{}")
            if path not in POST:
                return self._send(404, {"ok": False, "error": "no such action"})
            if path in standardnt.ROBOT_WRITES and standardnt.is_readonly(S.link) and not practice_only(path, body):
                said = standardnt.why(S.link) or standardnt.READ_ONLY
                return self._send(200, {"ok": False, "code": "READ_ONLY", "error": said, "message": said})
            return self._send(200, _say_bad(POST[path](body)))
        except standardnt.ReadOnly as e:
            return self._send(200, {"ok": False, "code": "READ_ONLY", "error": str(e), "message": str(e)})
        except Exception as e:  # noqa: BLE001
            _trace()
            return self._send(500, {"ok": False, "error": str(e)})


def bind(port, wait_s=None):
    """The server on its port. Started by a restart, it waits up to 20 s for the old one to let go."""
    wait_s = (20.0 if os.environ.get("SLOTHTUNE_RESTARTED") else 0.0) if wait_s is None else wait_s
    end = time.monotonic() + wait_s
    while True:
        try:
            return Server(("127.0.0.1", port), Handler)
        except OSError:
            if time.monotonic() >= end:
                raise
            time.sleep(0.5)


def main(args):
    projects = yagslcfg.find_projects(runs.ROBOTS)
    if not projects:
        print(robotrepo.none_found(runs.ROBOTS))
    elif getattr(args, "project", None):
        if not S.set_project(os.path.basename(args.project)):
            print(f"No robot project called {args.project!r} here. Known: "
                  + ", ".join(os.path.basename(p) for p in projects))
    else:
        S.set_project(os.path.basename(projects[0]))
    if S.bad_file:   # decision 582: the app starts all the same, and the page says what to do
        print(f"{S.bad_file}. The page that opens shows how to fix it.")
    port = getattr(args, "port", 1745)
    srv = bind(port)
    _LISTENING.append(srv)
    old = legacy_port(port)
    if old:
        _LISTENING.append(old)
    url = f"http://127.0.0.1:{port}/"
    print(f"Sloth Tune running at {url}  (Ctrl+C to stop)")
    from . import buildinfo, updater
    # Decision 424: the kept records are capped by age once at start, and an open episode is written at exit.
    try:
        import atexit
        from . import flaglog
        if _keeps_records():
            flaglog.prune(flaglog.FLAGS)
            flaglog.prune(flaglog.OUTCOMES)
            from . import caselog
            flaglog.prune(caselog.CASES, keep_days=caselog.KEEP_DAYS)
            atexit.register(S.flaglog.flush)
    except OSError:
        pass
    if updater.VERSION is None:
        buildinfo.fetch_later()   # decision 220: is this the newest? (read-only fetch of origin/main)
    updater.check_later()     # decision 264: the installed app asks GitHub for a newer release
    # Decisions 291, 292: sends logs only while someone has turned sharing on (off by default). Never
    # from the test suite's apps.
    if os.environ.get("SLOTHTUNE_UXLOG") != "0":
        from . import telemetry
        telemetry.start(lambda: S.project)
    if not getattr(args, "no_browser", False):
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        S.disconnect()
        srv.server_close()
    return 0
