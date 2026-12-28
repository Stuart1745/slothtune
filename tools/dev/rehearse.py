"""Runs every Sloth Tune test on each robot's simulator, before anybody does on the robot (decision 514).

    py -3.12 tools/dev/rehearse.py                          every robot and test (about 20 minutes)
    py -3.12 tools/dev/rehearse.py --robot Peashooter       one robot
    py -3.12 tools/dev/rehearse.py --only steer_step,spin   some tests
    py -3.12 tools/dev/rehearse.py --tunes                  every auto-tuner instead (decision 520; about an hour)

It builds the robot with this checkout's library, starts its simulator (no window), enables it, runs each
test with the arguments the app sends, and reads each result as the app does. A line a test: it finished and
was read (OK), the robot refused it and said why (WARN: some need a part this robot or a simulator hasn't
got), or it stopped, timed out, came back empty or could not be read (FAIL). Anything the robot's code threw
is a FAIL too, and so is a robot that refused every test, or one it says was sent to an earlier run of its
program: nothing was rehearsed (decision 531). The simulator has no friction, slip or real current, so the scores mean nothing: this finds a
test that is broken, not a robot that is. (Its steering jumps to the target, so a large step has no rise
to time, with no friction the turning feedforward sometimes has no usable fit, and its field has pieces in
the way, so a maneuver can end far from its plan.) Nothing is saved to the runs folder, and only a simulator this
script started is ever stopped.

With ``--tunes`` it runs the auto-tuners through the app's own code: steering, drive and heading, then Tune
everything on both robots, and each mechanism's model and round-by-round tune in Examples. A person's Continue is
pressed for them. One that ends is OK, whatever its gains; one that stops for a person says why (WARN); one
that never ends, or throws, is a FAIL. Their runs go to a folder of their own, never the app's.
"""
import argparse
import contextlib
import os
import re
import subprocess
import sys
import tempfile
import time

import devlib as D

sys.path.insert(0, D.TOOLS)
PORT = 5810
STALE = "earlier run of the robot program"      # the laptop's fault, never a part that is missing
BY_HAND = ("capture", "system_limits", "system_home")      # moved by hand: the app asks for it disabled
ROBOTS = ("Peashooter", "Black team", "Examples")      # Examples: a lift, a pivot, a two-jointed arm, wheels
START_S = 300          # Gradle's first build of the day
TUNE_S, CONTINUES = 3600, 40      # the longest an auto-tune may take, and the Continue presses it may ask for
THROWN = re.compile(r"Exception|\bError at\b|^\s+at frc\.|Unhandled|Warning at frc\.lib\.slothtune")
# A simulator has no joystick, no gyro and no CAN bus, and says so over and over: not the robot's code.
NOISE = re.compile(r"Joystick (?:Button|axis|POV|Axis)|not available, check if controller is plugged in|Loop time of|overrun"
                   r"|reportMissingDevice|reduxrobotics|likely disconnected|MapleSim", re.I)


def listener():
    """The process that has NetworkTables' port on this laptop, or None."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    m = re.search(rf"[:.]{PORT}\s+\S+\s+LISTENING\s+(\d+)", out)
    return int(m.group(1)) if m else None


def plan(lk, only, project):
    """``[(name, test, args)]``: what the app would send this robot."""
    from slothtune import levels, maneuvers, server, systems

    out = [("Record, wheels free", "capture", {"duration_s": 4, "coast": 1}), ("Sensors", "sensors", {"duration_s": 5}),
           ("Joystick", "controller", {"duration_s": 5}), ("CAN load", "can_load", {})]
    for test in dict.fromkeys(levels.LEVELED + levels.RAMPS):
        if test != "maneuver":
            out += [(f"{test}, {levels.WORDS[v].lower()}", test, levels.args_for(test, v)) for v in levels.ALL]
    out += [("heading", "heading", {}), ("slip", "slip", {}), ("pdh_map", "pdh_map", {}), ("drive_backlash", "drive_backlash", {}),
            ("motor_test, one motor", "motor_test", {"drive": 1, "zero": 0, "watch": 0})]
    out += [(f"maneuver: {m['name']}", "maneuver", {"id": maneuvers.ident(m["name"])}) for m in maneuvers.CATALOG]
    cfg = systems.settings(project)
    server.S.project, server.S.link = project, lk      # its own arguments for the measuring run
    for s in lk.systems():
        i, who = s["index"], s["name"]
        p = systems.plan(cfg.get(who) or {}, s) or {}
        by_hand = s["kind"] in ("PIVOT", "ELEVATOR")
        if by_hand:
            out.append((f"{who}: limits by hand", "system_limits", {"system": i, "duration_s": 10, "coast": 1}))
        # Half the planned speed, as a mechanism's first run.
        out += [(f"{who}: step", "system_step", {"system": i, "a": p.get("a", 0), "b": p.get("b", 0), "vmax": (p.get("vmax") or 0) / 2,
                                                 "amax": (p.get("amax") or 0) / 2, "hold_s": 1, "moves": 2}),
                (f"{who}: identify", "system_id", dict(server.id_args(who) or {}, **({"vmax": p["vmax"]} if p.get("vmax") else {})))]
        if by_hand:      # last: nobody holds it at its end here, so its limits are wrong from then on
            out.append((f"{who}: home", "system_home", {"system": i, "end": 0}))
    # These wait for a game piece, and a simulator has none: only their sequence is checked (decision 537).
    for n, p in enumerate(lk.pieces()):
        who = next((s for s in lk.systems() if p.get("motor") in (s.get("motors") or []) and s["kind"] not in ("PIVOT", "ELEVATOR")), None)
        if who:
            out.append((f"{p['name']}: calibrate", "system_piece", {"sensor": n, "system": who["index"], "pieces": 1, "goal": who.get("max_velocity") or 1000}))
    out += [(f"{h.get('motor')}: hold", "system_hold", {"hold": n}) for n, h in enumerate(lk.holds())]
    return [x for x in out if not only or x[1] in only]


@contextlib.contextmanager
def simulator(robot, s, keep):
    """The robot's simulator, enabled: ``(link, project, what it has said so far)``, or None when it didn't start."""
    from slothtune import link as L, yagslcfg

    if listener():
        s.line("fail", f"{robot}: something on this laptop already answers on port {PORT}. Close that simulator first.")
        yield None
        return
    project = yagslcfg.Project(os.path.join(D.REPO, robot))
    path = os.path.join(tempfile.mkdtemp(prefix="slothtune-rehearse-"), "sim.log")
    with open(path, "w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([sys.executable, "-m", "slothtune", "robot", "sim", "--headless", "--offline", "--project", robot],
                                cwd=D.TOOLS, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    ours, lk = None, None
    said = lambda: open(path, encoding="utf-8", errors="replace").read().split("\n")
    try:
        end = time.time() + START_S
        while not (ours := listener()):
            if proc.poll() is not None or time.time() > end:
                s.line("fail", f"{robot}: its simulator never started. The end of what it said: {' / '.join(said()[-8:])[:600]}")
                yield None
                return
            time.sleep(1)
        lk = L.RobotLink(["127.0.0.1"], client_name="slothtune-rehearse")
        if not lk.wait_connected(20) or not lk.has_harness():
            s.line("fail", f"{robot}: no answer from its simulator.")
            yield None
            return
        time.sleep(3)
        lk.set_environment(space_forward=6.0, space_side=4.0, speed_cap=1.5)
        lk.start_heartbeat()
        lk.sim_enable(True)
        time.sleep(1)
        s.line("ok", f"{robot}: simulator up, {lk.live().get('mode')}, {len(lk.systems())} mechanisms.")
        yield lk, project, said
    finally:
        if lk:
            try:
                lk.sim_enable(False)
            finally:
                lk.close()
        if ours and listener() == ours:
            subprocess.run(["taskkill", "/PID", str(ours), "/F"], capture_output=True)
        try:
            proc.wait(20)
        except subprocess.TimeoutExpired:
            proc.kill()
        if keep:
            print(f"       {robot}'s console: {path}")


def threw_in(lines):
    return [x.strip() for x in lines if THROWN.search(x) and not NOISE.search(x)]


def tests(robot, only, s, keep):
    from slothtune import advisor, systems

    unmodeled = set()      # mechanisms this robot's simulator has no physics for: their step test says so

    with simulator(robot, s, keep) as sim:
        if not sim:
            return
        lk, project, said = sim
        ran = refused = 0
        for name, test, args in plan(lk, only, project):
            before, t0 = len(said()), time.time()
            lk.sim_enable(test not in BY_HAND)
            time.sleep(4 if test == "system_home" else 0.3)      # disabled, a lift falls to its stop first
            try:
                res = lk.run_test(test, "ALL", args, timeout=120)
            except Exception as e:  # noqa: BLE001 - one broken test must not hide the ones after it
                s.line("fail", f"{robot}, {name}: the laptop's side failed: {type(e).__name__}: {e}")
                continue
            took, n = time.time() - t0, len(res.channels.get("t", []))
            threw = threw_in(said()[before:])
            words = f"{robot}, {name}: "
            if threw:
                s.line("fail", words + f"the robot's code said: {threw[0][:200]}")
            if not res.accepted:
                refused += 1
                s.line("fail" if STALE in res.message or not res.message else "warn",
                       words + "refused. " + (res.message[:200] or "It gave no reason."))
                continue
            ran += 1
            if test == "system_id" and args["system"] in unmodeled:
                s.line("warn", words + systems.UNMODELED)
                continue
            if res.outcome != "DONE" or not n:
                s.line("fail", words + f"{res.outcome}, {n} samples, {took:.0f} s. {res.message[:200]}")
                continue
            try:
                gains = lk.gains()
                rep = advisor.analyze(res.to_json(), gains, current_limit=40, **advisor.robot_context(project))
                advisor.run_codes(res.to_json(), gains, rep, current_limit=40, **advisor.robot_context(project))
            except Exception as e:  # noqa: BLE001
                s.line("fail", words + f"it ran, and reading it failed: {type(e).__name__}: {e}")
                continue
            if rep.get("summary") == systems.UNMODELED:
                unmodeled.add(args.get("system"))
            if not threw:
                s.line("ok", words + f"{took:.0f} s, {n} samples. {str(rep.get('summary') or '')[:110]}")
        s.line("ok" if ran else "fail", f"{robot}: {ran} tests ran, {refused} refused.")


def tune_plan(lk, project):
    """``[(name, start, tuner, body)]``: each auto-tuner as the page starts it, shortened. ``tuner`` is where the app
    keeps it (``S.autotune`` or ``S.sys_autotune``)."""
    from slothtune import server, systems

    out = []
    if lk.robot_info().get("modules"):
        few = {"target": "robot", "shared": True}
        out = [("steering", server.api_autotune_start, "autotune", dict(few, loop="steer", rounds=3)),
               ("drive", server.api_autotune_start, "autotune", dict(few, loop="drive", rounds=3)),
               ("heading", server.api_autotune_start, "autotune", dict(few, loop="heading", rounds=4)),
               ("Tune everything", server.api_autotune_start, "autotune", dict(few, full=True, explore=False, levels=["normal"]))]
    cfg = systems.settings(project)
    for s in lk.systems():
        p = systems.plan(cfg.get(s["name"]) or {}, s) or {}
        args = {"system": s["index"], "a": p.get("a", 0), "b": p.get("b", 0), "vmax": p.get("vmax") or 0, "amax": p.get("amax") or 0,
                "hold_s": 1, "moves": 2}
        out += [(f"{s['name']}, {words}", server.api_sys_autotune_start, "sys_autotune",
                 {"system": s["name"], "mode": mode, "args": args, "rounds": 4, "id_args": {"vmax": p["vmax"]} if p.get("vmax") else {}})
                for mode, words in (("model", "from its model"), ("rounds", "round by round"))]
    return out


def tunes(robot, only, s, keep):
    from slothtune import runs, server

    if os.environ.get("SLOTHTUNE_DATA", "?") not in runs.RUNS:
        s.line("fail", "The tunes would save among the app's own runs: not started.")
        return
    with simulator(robot, s, keep) as sim:
        if not sim:
            return
        lk, project, said = sim
        server.S.project, server.S.link = project, lk
        for name, start, where, body in tune_plan(lk, project):
            if only and not any(o.lower() in name.lower() for o in only):
                continue
            before, t0, words = len(said()), time.time(), f"{robot}, {name}: "
            lk.sim_enable(True)
            r = start(body)
            if not r.get("ok"):
                s.line("warn", words + "refused. " + str(r.get("error"))[:200])
                continue
            tuner, pressed = getattr(server.S, where), 0
            while tuner.state in ("running", "paused") and time.time() - t0 < TUNE_S:
                if tuner.state == "paused" and pressed < CONTINUES:
                    pressed += 1
                    tuner.resume()
                elif tuner.state == "paused":
                    break
                time.sleep(1)
            state, took = tuner.state, time.time() - t0
            if state in ("running", "paused"):
                tuner.stop("The rehearsal went on.")
                tuner.thread.join(150)
            threw = threw_in(said()[before:])
            if threw:
                s.line("fail", words + f"the robot's code said: {threw[0][:200]}")
            told = f"{took:.0f} s. {str(tuner.message or '')[:220]}"
            s.line("ok" if state == "finished" else "warn" if state == "stopped" else "fail",
                   words + (told if state in ("finished", "stopped") else f"still {state} after {told}"))
            for x in tuner.to_json().get("stages") or []:
                print(f"         {x['state']:8s} {x['title']}: {x['summary'][:150]}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--robot", action="append", help="one robot, repeatable (all of them without it)")
    ap.add_argument("--only", default="", help="test ids, comma between (with --tunes: part of a tune's name)")
    ap.add_argument("--tunes", action="store_true", help="run every auto-tuner instead of every test")
    ap.add_argument("--keep", action="store_true", help="say where the simulator's console was kept")
    a = ap.parse_args(argv)
    s = D.Steps()
    if a.tunes:
        # Before slothtune is imported: its saved runs, and its log of how the page is used.
        os.environ["SLOTHTUNE_DATA"] = tempfile.mkdtemp(prefix="slothtune-tunes-")
        os.environ["SLOTHTUNE_UXLOG"] = "0"
        print("       The tunes' runs: " + os.environ["SLOTHTUNE_DATA"])
    for robot in a.robot or ROBOTS:
        (tunes if a.tunes else tests)(robot, {x for x in a.only.split(",") if x}, s, a.keep)
    return s.done("Every tune ended." if a.tunes else "Every test ran, or was refused for the reason on its line.")


if __name__ == "__main__":
    sys.exit(main())
