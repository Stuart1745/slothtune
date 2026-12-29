"""Command line for Sloth Tune - for people, and for AI agents (add ``--json``).

    py -3.12 tools/slothtune lint                      # check both robots' configs, no robot needed
    py -3.12 tools/slothtune gui                       # the student GUI in a browser
    py -3.12 tools/slothtune status --project Peashooter
    py -3.12 tools/slothtune env --mode BLOCKS
    py -3.12 tools/slothtune run steer_step --module FL
    py -3.12 tools/slothtune gains set Steer/kP=0.015
    py -3.12 tools/slothtune save gains --yes
    py -3.12 tools/slothtune practice steer --kp 0.02 --surface floor
    py -3.12 tools/slothtune design --project Peashooter   # the code against the design file
    py -3.12 tools/slothtune brief                     # the rules an agent must follow

With ``--json`` every command prints exactly one JSON object, so an agent can parse it. The
safety rules an agent cannot get round live on the robot (bounds, deadman, interlocks); the ones
here keep it from wasting a run: a gain may change by at most 2x per step unless --force, and
nothing is written to the repository without --yes.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time

from . import (advisor, akit, analysis, badfile, contract as C, diagnose, explain, logsummary, monitor, motorinv,
               netcheck, paths, pdhports, plant, ppcheck, predict, rehearse, robotrepo, runs, units as U, wiring, wpilog, yagslcfg)

REPO = runs.REPO
MAX_STEP_RATIO = 2.0
# The least floor (--space, --side) or straight-test distance (--tape-forward) a person would type,
# inches: anything under it was typed in meters, as these flags took before they took inches.
MIN_FLOOR_IN = 12


# ---------------------------------------------------------------------------- output


class Out:
    def __init__(self, as_json):
        self.json = as_json
        self.data = {"ok": True}

    def say(self, text=""):
        if not self.json:
            print(text)

    def put(self, **kw):
        self.data.update(kw)

    def fail(self, message, **kw):
        self.data.update(ok=False, error=message, **kw)
        if not self.json:
            print(f"ERROR: {message}", file=sys.stderr)
        return 2

    def done(self, code=0):
        if self.json:
            # Strict JSON: NaN and infinity become null, anywhere in the output.
            print(json.dumps(_clean(self.data), default=_jsonable, indent=1, allow_nan=False))
        return code


def _jsonable(o):
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return str(o)


def _clean(o):
    """NaN and infinity are not JSON; agents get null instead."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def print_report(out, rep):
    if not rep:
        return
    out.say(f"\n{rep.get('summary', '')}")
    if rep.get("score") is not None:
        out.say(f"score {rep['score']}/100   cost {rep.get('cost')}")
    for t in rep.get("targets", []):
        v = t["value"]
        vs = f"{v:.3f}" if isinstance(v, float) and math.isfinite(v) else str(v)
        out.say(f"  [{'x' if t['met'] else ' '}] {t['name']}: {vs} (target {t['target']})")
    for f in rep.get("findings", []):
        out.say(f"\n  {f['level'].upper()}: {f['title']}")
        out.say("    " + f["why"])
        if f.get("action"):
            out.say("    -> " + json.dumps(f["action"]))


# ---------------------------------------------------------------------------- projects and links


def project_dirs():
    return yagslcfg.find_projects(runs.ROBOTS)


def all_projects():
    """Every robot project, for a command run without --project; none at all is an error that says
    how to fix it, not a command that quietly checks nothing."""
    dirs = project_dirs()
    if not dirs:
        raise CliError(robotrepo.none_found(runs.ROBOTS), code="NO_PROJECT")
    return [yagslcfg.Project(d) for d in dirs]


class CliError(Exception):
    """A command that can't go on: becomes one JSON object with a code under --json."""

    def __init__(self, message, code="BAD_ARGS"):
        super().__init__(message)
        self.code = code


def resolve_project(name):
    if not name:
        return None
    for d in project_dirs():
        if os.path.basename(d).lower() == name.lower() or os.path.abspath(d) == os.path.abspath(name):
            return yagslcfg.Project(d)
    if os.path.isdir(name):
        return yagslcfg.Project(name)
    if not project_dirs():
        raise CliError(robotrepo.none_found(runs.ROBOTS), code="NO_PROJECT")
    raise CliError(f"No robot project called {name!r}. Known: "
                   + ", ".join(os.path.basename(d) for d in project_dirs()), code="NO_PROJECT")


def open_link(args, out, readonly_ok=False):
    """The robot's link. Robot code without Sloth Tune's library (or ``--read-only``) gets a
    read-only one for the commands that only read (``readonly_ok``: status, watch, motors, setup
    --live); every other command refuses with code READ_ONLY."""
    from . import link as L
    from . import standardnt

    if L.ntcore is None:
        out.fail(L.INSTALL_HINT)
        return None
    team = args.team
    if not team and args.project:
        team = L.team_from_project(resolve_project(args.project).path)
    if not team and not args.host and not args.sim:
        # No --project (decision 177): the robots here are two teams now (Peashooter 1745, Black team
        # 9990), and the first one found was tried silently, so a command meant for one robot reached
        # the other. One team among them: its address. Several: say so, never guess.
        teams = {}
        for path in yagslcfg.find_projects(runs.ROBOTS):
            t = L.team_from_project(path)
            if t:
                teams.setdefault(t, []).append(os.path.basename(path))
        if len(teams) == 1:
            team = next(iter(teams))
        elif teams:
            out.fail("Which robot? This repo has more than one team: "
                     + "; ".join(f"{', '.join(names)} ({t})" for t, names in sorted(teams.items()))
                     + ". Pass --project (or --team, --host or --sim).", code="NO_PROJECT")
            return None
    hosts = L.candidate_hosts(team=L.robot_teams(team) if team else team, host=args.host, sim=args.sim)
    lk = L.RobotLink(hosts, client_name="slothtune-cli")
    if not lk.wait_connected(args.connect_timeout):
        lk.close()
        out.fail("Could not reach the robot at " + ", ".join(hosts) + ". Is robot code running? "
                 "With two networks or a VPN on this laptop, run: slothtune netcheck.", tried=hosts, code="NOT_CONNECTED")
        return None
    if getattr(args, "read_only", False) or not lk.has_harness():
        if not readonly_ok:
            lk.close()
            out.fail(standardnt.READ_ONLY, code="READ_ONLY")
            return None
        ro = standardnt.StandardLink(lk.hosts, inst=lk.inst)
        project = resolve_project(args.project) if args.project else None
        if project:
            ro.order = list(project.module_names())
        out.put(readonly=True)
        if not args.json:
            print("Read-only: Sloth Tune's library isn't running in this robot's code (it isn't in it, or the code "
                  "is still starting), so this only reads what it publishes (YAGSL, AdvantageKit, FMSInfo)."
                  if not getattr(args, "read_only", False) else
                  "Read-only, as asked: this only reads what the robot publishes (YAGSL, AdvantageKit, FMSInfo).",
                  file=sys.stderr)
        return ro
    proto = lk.get("int", C.PROTOCOL)
    if proto != C.PROTOCOL_VERSION:
        lk.close()
        out.fail(f"Robot speaks SlothTune protocol {proto}, this tool speaks "
                 f"{C.PROTOCOL_VERSION}. Deploy matching code or update the tool.")
        return None
    lk.start_heartbeat()
    return lk


def project_for_robot(args, lk):
    if args.project:
        return resolve_project(args.project)
    name = lk.robot_info().get("name") if lk else None
    try:
        return resolve_project(name) if name else None
    except SystemExit:
        return None


def current_limits(project):
    if not project:
        return {}
    lim = project.phys.get("currentLimit", {})
    return {"steer": float(lim.get("angle", 20)), "drive": float(lim.get("drive", 40))}


# ---------------------------------------------------------------------------- commands


def cmd_lint(args, out):
    projects = [resolve_project(args.project)] if args.project else all_projects()
    result = {}
    for p in projects:
        findings = yagslcfg.lint(p)
        result[p.name] = {"summary": yagslcfg.summary(p), "findings": findings}
        s = result[p.name]["summary"]
        out.say(f"\n=== {p.name}  (team {p.team})")
        out.say(f"  drive {s['drive_motor']} {s['drive_gear']}:1 on {s['wheel_diameter_in']} in wheels,"
                f" free speed {U.speed(s['max_module_speed_mps'])}; steering {s['steer_motor']}"
                f" {s['steer_gear']}:1")
        if s.get("traction_current_a"):
            out.say(f"  wheels slip at about {s['traction_current_a']:.0f} A per motor"
                    f" ({U.mass(s['mass_kg'])}, {s['mass_source']})")
        for f in findings:
            out.say(f"\n  [{f['level'].upper()}] {f['title']}")
            out.say("    " + f["why"])
            if f.get("fix"):
                out.say("    fix: " + json.dumps(f["fix"]))
    out.put(projects=_clean(result))
    return out.done()


def cmd_status(args, out):
    lk = open_link(args, out, readonly_ok=True)
    if not lk:
        return out.done(2)
    try:
        info = lk.robot_info()
        env = lk.environment()
        live = lk.live()
        # Decision 222 (12-05): straight after connecting, NetworkTables hasn't sent the values yet, and
        # robot_day printed "UNKNOWN, battery 0.0 V" for a robot that was disabled at 11.9 V. Up to 3 s.
        until = time.monotonic() + 3.0
        while (live.get("mode") in (None, "UNKNOWN") or not live.get("bus")) and time.monotonic() < until:
            time.sleep(0.1)
            live = lk.live()
        mon = monitor.Monitor(current_limits(project_for_robot(args, lk)).get("drive", 40))
        for _ in range(int(args.watch / 0.05) or 1):
            flags = mon.update(lk.live(), info["modules"], env["active"])
            time.sleep(0.05)
        out.put(robot=info, environment=env, live=_clean(live), status=lk.status(),
                gains=_clean(lk.gains()), flags=flags)
        out.say(f"{info['name'] or 'Robot (read-only)'} at {info['address']}  mode {live['mode']}"
                f"  battery {_fmt(live['bus'], '.1f')} V")
        out.say(f"where {env['active']}  apriltags {'on' if env['apriltags'] else 'off'}"
                f"  space {U.inches(env['space_forward']):.0f} x {U.inches(env['space_side']):.0f} in"
                f"  cap {U.speed(env['speed_cap'], 1)}")
        for line in info["startup_report"]:
            out.say("  startup: " + line)
        at = lambda k, i: live[k][i] if i < len(live.get(k) or []) else None  # noqa: E731
        for i, n in enumerate(info["modules"]):
            v = at("v", i)
            out.say(f"  {n:11s} steer {_fmt(at('steer', i), '7.1f')}° (sp {_fmt(at('steer_sp', i), '7.1f')})"
                    f"  speed {_fmt(U.fps(v) if v is not None else None, '+6.2f')} ft/s"
                    f"  drive {_fmt(at('drive_amps', i), '4.1f')} A  {at('faults', i) or ''}")
        for f in flags:
            out.say(f"  ! {f['text']} {f['detail']}  (troubleshoot: {f['symptom']})")
        return out.done()
    finally:
        lk.close()


def cmd_env(args, out):
    lk = open_link(args, out)
    if not lk:
        return out.done(2)
    try:
        if args.mode and args.mode.upper() == "FIELD" and not (args.space and args.side):
            return out.done(out.fail("FIELD needs --space and --side: inches of clear floor ahead "
                                     "and to each side. Measure them."))
        if args.mode and args.mode.upper() == "FIELD" and not args.bumpers:
            return out.done(out.fail("FIELD needs --bumpers: ask a person to check the bumpers are on "
                                     "before the robot goes on the floor."))
        for flag, v in (("--space", args.space), ("--side", args.side)):
            if v is not None and 0 < v < MIN_FLOOR_IN:
                # Under a foot of floor is no test space: most likely meters, from before the
                # flags took inches. Refused rather than sent as a cramped space.
                return out.done(out.fail(f"{flag} {v:g} is under {MIN_FLOOR_IN} inches: {flag} takes inches "
                                         f"({v:g} m would be {U.inches(v):.0f}).", code="BAD_ARGS"))
        # The robot takes meters and m/s; a person types inches and ft/s.
        lk.set_environment(args.mode, None if args.tags is None else args.tags == "on",
                           None if args.space is None else U.m_from_in(args.space),
                           None if args.side is None else U.m_from_in(args.side),
                           None if args.cap is None else U.mps_from_fps(args.cap))
        time.sleep(0.3)
        env = lk.environment()
        out.put(environment=env)
        out.say(f"robot now says: {env['active']}, apriltags {'on' if env['apriltags'] else 'off'},"
                f" space {U.inches(env['space_forward']):.0f} x {U.inches(env['space_side']):.0f} in,"
                f" cap {U.speed(env['speed_cap'], 1)}")
        return out.done()
    finally:
        lk.close()


def _parse_kv(items):
    out = {}
    for it in items or []:
        if "=" not in it:
            raise CliError(f"expected key=value, got {it!r}")
        k, v = it.split("=", 1)
        try:
            out[k.strip()] = float(v)
        except ValueError:
            raise CliError(f"{k.strip()}: {v!r} is not a number") from None
    return out


def cmd_run(args, out):
    if args.test not in C.TESTS:
        return out.done(out.fail(f"unknown test {args.test!r}; known: {', '.join(C.TESTS)}", code="BAD_ARGS"))
    lk = open_link(args, out)
    if not lk:
        return out.done(2)
    try:
        project = project_for_robot(args, lk)
        gains = lk.gains()
        last = {}

        def on_status(st):
            if st["message"] != last.get("m"):
                out.say(f"  [{st['state']}] {st['message']}")
                last["m"] = st["message"]

        res = lk.run_test(args.test, args.module, _parse_kv(args.arg), on_status=on_status)
        doc = res.to_json()
        if not res.accepted:
            out.put(accepted=False, message=res.message)
            return out.done(out.fail("Refused: " + res.message, code=C.stop_code(res.message)))
        lim = current_limits(project)
        rep = advisor.analyze(doc, gains,
                              current_limit=lim.get("steer" if args.test == "steer_step" else "drive", 40),
                              **advisor.robot_context(project))
        path = runs.save(doc, rep, gains)
        # ok means the test finished: a run stopped part-way is not ok, and says why in a code.
        out.put(ok=res.outcome == "DONE", outcome=res.outcome, message=res.message, notes=res.notes,
                run_file=os.path.basename(path), report=_clean(rep), samples=len(res.channels.get("t", [])),
                **({} if res.outcome == "DONE" else {"code": C.stop_code(res.message)}))
        out.say(f"{res.outcome}: {res.message}  ({len(res.channels.get('t', []))} samples, saved {os.path.basename(path)})")
        for n in res.notes:
            out.say("  note: " + n)
        print_report(out, rep)
        return out.done(0 if res.outcome == "DONE" else 1)
    finally:
        lk.close()


def run_kind(r):
    """Where a saved run came from. Only "robot" runs are evidence about a robot."""
    return "practice" if r.get("practice") else "sim" if r.get("env") == "SIM" else "robot"


def cmd_runs(args, out):
    rows = []
    for r in runs.list_runs(1000, test=args.test or None, robot=args.robot or None,
                            where=None if args.show == "all" else (lambda r: run_kind(r) == args.show)):
        kind = run_kind(r)
        if args.show != "all" and kind != args.show:
            continue
        if args.test and r["test"] != args.test:
            continue
        if args.robot and (r["robot"] or "").lower() != args.robot.lower():
            continue
        done = r["outcome"] == "DONE"
        # As in the Runs tab: a run that stopped part-way has no score and no cost.
        rows.append({"file": r["file"], "kind": kind, "robot": r["robot"], "test": r["test"],
                     "module": r["module"], "env": r["env"], "outcome": r["outcome"],
                     "score": r["score"] if done else None, "cost": r["cost"] if done else None,
                     "summary": r["summary"], "gains": r["gains"]})
        if len(rows) >= args.limit:
            break
    out.put(runs=_clean(rows))
    if not rows:
        out.say(f"No {'' if args.show == 'all' else args.show + ' '}runs saved yet.")
    for x in rows:
        score = "-" if x["score"] is None else x["score"]
        out.say(f"{x['file']}  {x['kind']:8} {x['test'] or '?':11} {(x['outcome'] or '?').lower():9} "
                f"score {score}")
    return out.done()


def cmd_analyze(args, out):
    try:
        doc = runs.load(args.run)
    except OSError:
        raise CliError(f"No saved run called {args.run!r}: `runs` lists them.", code="NOT_FOUND") from None
    project = resolve_project(args.project) if args.project else None
    if project is None:
        # The run says which robot it came from: its files give exact values to write.
        try:
            project = resolve_project((doc.get("robot") or {}).get("name"))
        except CliError:
            project = None
    if getattr(args, "pod", None):
        doc = advisor.pod_doc(doc, args.pod)  # one pod, with its own gains
    if args.tape_forward is not None and 0 < args.tape_forward < MIN_FLOOR_IN and doc.get("test") == "straight":
        # The straight test drives feet, not inches: a number this small was typed in meters. (A
        # maneuver that comes home really does stop an inch or two from its start mark.)
        raise CliError(f"--tape-forward {args.tape_forward:g} is under {MIN_FLOOR_IN} inches: it takes "
                       f"inches ({args.tape_forward:g} m would be {U.inches(args.tape_forward):.1f}).")
    # Typed in inches; the report works in meters.
    rep = advisor.analyze(doc, doc.get("gains"),
                          measured_forward_m=None if args.tape_forward is None else U.m_from_in(args.tape_forward),
                          measured_lateral_m=None if args.tape_lateral is None else U.m_from_in(args.tape_lateral),
                          measured_heading_deg=getattr(args, "tape_heading", None),
                          **advisor.robot_context(project))
    out.put(report=_clean(rep), run_file=doc["_file"])
    print_report(out, rep)
    return out.done()


def _run_limits(args, doc):
    if doc.get("practice"):
        return {"steer": 20.0, "drive": 40.0}
    try:
        return current_limits(resolve_project(args.project) if args.project else None) or {"steer": 20.0, "drive": 40.0}
    except Exception:  # noqa: BLE001 - limits only sharpen the explanation
        return {"steer": 20.0, "drive": 40.0}


def _pod_motor(args):
    """The practice pod's drive motor: --motor, else the --project robot's, else a NEO."""
    if getattr(args, "motor", None):
        return args.motor
    try:
        kind = resolve_project(args.project).drive_kind() if getattr(args, "project", None) else None
    except Exception:  # noqa: BLE001 - the pod still runs, as a NEO
        kind = None
    return kind if kind in plant.MOTORS and kind != "neo550" else "neo"


def _drive_kind(args, doc):
    """The drive motor of the robot a run came from: its project, or the one named on the command line."""
    if doc.get("practice"):
        return None
    try:
        name = args.project or (doc.get("robot") or {}).get("name")
        return resolve_project(name).drive_kind() if name else None
    except Exception:  # noqa: BLE001 - without it the prediction assumes a NEO
        return None


def cmd_explain(args, out):
    doc = runs.load(args.run)
    e = explain.explain(doc, doc.get("gains"), _run_limits(args, doc))
    if not e or not e["modules"]:
        out.say("Only steer_step and drive_step runs can be explained.")
        return out.done(1)
    mods = e["modules"] if args.module is None else [m for m in e["modules"] if m["index"] == args.module]
    slim = [{k: m[k] for k in ("module", "index", "loop", "units", "sensor", "gains", "story")} for m in mods]
    out.put(explain=_clean(slim), run_file=doc["_file"])
    for m in mods:
        out.say(f"{m['module']} ({m['loop']}, the loop sees {m['sensor']}):")
        for n in m["story"]:
            if args.step is None or n["step"] == args.step:
                out.say(f"  {n['t']:6.2f} s  [{n['learn']}] {n['text']}")
    return out.done()


def cmd_predict(args, out):
    doc = runs.load(args.run)
    new = dict(doc.get("gains") or {})
    for kv in args.gains:
        k, _, v = kv.partition("=")
        new[k.strip()] = float(v)
    loop = "steer" if doc.get("test") == "steer_step" else "drive"
    kind = _drive_kind(args, doc) if loop == "drive" else None
    p = predict.predict(doc, doc.get("gains") or {}, new, args.module,
                        current_limit=_run_limits(args, doc).get(loop), motor_kind=kind)
    if not p.get("ok"):
        out.put(prediction=_clean(p))
        out.say(p.get("reason", "No prediction."))
        return out.done(1)
    out.put(prediction=_clean({k: v for k, v in p.items() if k not in ("t", "sp", "measured", "replay", "predicted")}))
    out.say(f"{p['module']}: model {p['quality']} ({p['relative_error'] * 100:.1f}% replay error, recording "
            f"{p['delay_ms']} ms late). {p['note']}")
    rows = (("rise_time", "rise", 1000, "ms"), ("overshoot_pct", "overshoot", 1, "%"),
            ("settling_time", "settle", 1000, "ms"),
            # The prediction is in the loop's own units (m/s for drive); a person reads ft/s.
            ("steady_state_error", "left over", *((U.FT_PER_M, " ft/s") if p["units"] == "m/s" else (1, p["units"]))),
            ("oscillations", "swings", 1, ""))
    out.say(f"  {'':10s} {'this run':>10s} {'replay':>10s} {'predicted':>10s}")
    for key, label, scale, unit in rows:
        cells = []
        for col in ("measured", "replay", "predicted"):
            v = p["summary"][col].get(key)
            cells.append("never" if key == "settling_time" and p["summary"][col].get("settled") is False
                         else "-" if v is None else f"{v * scale:.3g}{unit}")
        out.say(f"  {label:10s} " + " ".join(f"{c:>10s}" for c in cells))
    return out.done()


def cmd_export(args, out):
    doc = runs.load(args.run)
    path = args.out or os.path.join(runs.RUNS, os.path.splitext(doc["_file"])[0] + ".wpilog")
    names = akit.export_run(doc, path)
    out.put(path=path, entries=names)
    out.say(f"Wrote {path}: {len(names)} entries. Open it in AdvantageScope"
            + (", or in SysId (mechanism 'drive', one motor per module)." if doc.get("test") == "drive_ff" else "."))
    return out.done()


def cmd_design(args, out):
    """The robot's design file (src/main/deploy/design/devices.json): what doesn't add up in it, and
    where the code disagrees. --draft drafts one from the code; --csv imports a spreadsheet; --yes
    writes either (only when there is no file yet). Exit 1 on any error, for CI."""
    from . import design as D
    project = resolve_project(args.project)
    if not project:
        return out.done(out.fail("Which robot? Pass --project.", code="NO_PROJECT"))
    path = D.path(project)
    rel = os.path.relpath(path, project.path).replace(os.sep, "/")
    have = D.load(project)
    new = None
    if args.csv:
        with open(args.csv, encoding="utf-8-sig") as fh:
            new = D.from_csv(fh.read(), robot=project.name, controller=args.controller)
    elif args.draft:
        new = D.from_code(project)
        if args.controller:
            new["controller"] = args.controller
    if new is not None:
        F = D.check(new)
        out.put(design=new, findings=F, path=rel)
        out.say(f"{'Imported' if args.csv else 'Drafted from the code'}: {len(new['motors'])} motors, "
                f"{len(new.get('sensors') or [])} sensors")
        for f in F:
            out.say(f"  [{f['level'].upper()}] {f['title']}")
        if have is not None:
            out.say(f"  {rel} already exists: edit it, or move it aside first. Nothing written.")
        elif args.yes:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(D.text(new))
            out.say(f"  wrote {rel}: now check it against the robot with the mechanical and electrical teams")
        else:
            out.say(f"  (add --yes to write {rel})")
        return out.done(0)
    if have is None:
        return out.done(out.fail(f"No design file yet ({rel}). Draft one from the code with --draft, "
                                 "or import the design team's spreadsheet with --csv FILE.", code="NOT_FOUND"))
    F = D.check(have) + D.compare(project, have)
    out.put(path=rel, findings=F, motors=len(have.get("motors") or []), sensors=len(have.get("sensors") or []))
    out.say(f"=== {project.name}: {rel}")
    for f in F:
        out.say(f"  [{f['level'].upper()}] {f['title']}")
    if not F:
        out.say("  The code matches the design.")
    return out.done(1 if any(f["level"] == "error" for f in F) else 0)


def cmd_ppcheck(args, out):
    """Does PathPlanner describe the same robot as the code? Exit 1 on any error, for CI."""
    projects = [resolve_project(args.project)] if args.project else all_projects()
    errors = 0
    results = {}
    for p in projects:
        r = ppcheck.check(p)
        results[p.name] = _clean({k: v for k, v in r.items() if k != "fixes"})
        if not r["used"]:
            out.say(f"=== {p.name}: doesn't use PathPlanner")
            continue
        out.say(f"=== {p.name}")
        for row in r["rows"]:
            if row["status"] != "ok":
                out.say(f"  {row['status']:8s} {row['key']:18s} PathPlanner {row['pathplanner']!s:10s} code "
                        f"{row['code']!s:10s} ({row['source']})")
        for f in r["findings"]:
            out.say(f"  [{f['level'].upper()}] {f['title']}")
        errors += sum(1 for f in r["findings"] if f["level"] == "error")
        if args.fix and r["fixes"]:
            path, new = ppcheck.fixed_text(p, r["fixes"])
            with open(path, encoding="utf-8") as fh:
                old = fh.read()
            out.say(yagslcfg.diff(old, new, os.path.relpath(path, p.path).replace(os.sep, "/")))
            if args.yes:
                with open(path, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(new)
                out.say(f"  wrote {path}: reopen the PathPlanner app so it doesn't write its old values back")
            else:
                out.say("  (add --yes to write it)")
    out.put(pathplanner=results, errors=errors)
    return out.done(1 if errors else 0)


def cmd_pdhports(args, out):
    """Which PDH port feeds each motor, from a pdh_map run or a practice log."""
    project = resolve_project(args.project) if args.project else None
    m = wiring.load_map(project) if project else None
    src = args.source
    if wpilog.is_log(src):
        rep = pdhports.from_log(logsummary.read(src), m)
    else:
        rep = pdhports.from_pulses(runs.load(src), m)
    out.put(pdh=_clean(rep))
    for r in rep["rows"]:
        port = r["port"] if r["port"] is not None else "-"
        extra = (f"rise {r['rise_a']:.2f} A" if r.get("rise_a") is not None
                 else f"match {r['corr']:.2f}" if r.get("corr") is not None else "")
        out.say(f"  {r['name']:24s} port {port!s:>3}  {r['status']:9s} {extra:14s} map: "
                f"{r['mapped'] if r['mapped'] is not None else '-'} ({r['verdict']})")
    for f in rep["findings"]:
        out.say(f"  {f['level']}: {f['title']}. {f['why']}")
    if not project:
        out.say("  (add --project Peashooter to compare with that robot's wiring map)")
    return out.done()


def cmd_logsummary(args, out):
    project = resolve_project(args.project) if args.project else None
    m = wiring.load_map(project) if project else None
    rep = logsummary.summarize_file(args.log, m)
    out.put(summary=_clean(rep))
    info = rep["info"]
    out.say(f"{os.path.basename(args.log)}: {rep['summary']}"
            + (f"  ({info.get('EventName', '')} {info.get('MatchType', '')} {info.get('MatchNumber', '')})"
               if info.get("FMSAttached") else ""))
    for e in rep["events"]:
        out.say(f"  {e['when']:>18s}  {e['level']:5s}  {e['text']}")
    for f in rep["findings"]:
        out.say(f"  where to look: {f['title']}. {f['why']}")
    if not project:
        out.say("  (add --project Peashooter to judge dropouts with that robot's wiring map)")
    return out.done()


def cmd_logtune(args, out):
    """Tuning from logged driving (decision 127). Prints; never writes: the gains go into the files
    only through the GUI's save preview or a `config` change a person agrees to."""
    from . import passivetune
    project = resolve_project(args.project) if args.project else None
    try:
        if args.log.lower().endswith(".revlog"):
            from . import revlog
            series = revlog.to_series(revlog.read(args.log), project)
        else:
            series = logsummary.read(args.log)
        rep = passivetune.analyze(series, project)
    except (ValueError, OSError) as e:
        return out.done(out.fail(f"Can't read {args.log}: {e}", code="BAD_LOG"))
    out.put(logtune=_clean(rep))
    out.say(f"{os.path.basename(args.log)}: {rep['summary']}")
    for n, m in rep["modules"].items():
        d, s, cur = m["drive"], m["steer"], m["current"]
        if d.get("ok"):
            now = f"  (files: kS {cur['kS']}, kV {cur['kV']}, kA {cur['kA']})" if cur else ""
            reach = (f"{d['cover'] * 100:.0f}% of top speed" if d.get("cover") is not None
                     else f"up to {d['top_mps'] / 0.3048:.1f} ft/s")
            out.say(f"  {n:11s} kS {d['kS']:.3f} V  kV {d['kV']:.3f} V per m/s  kA {d['kA']:.3f} V per m/s^2"
                    f"  [{d['confidence']}: {d['samples']} loops, {reach}, r2 {d['r2']:.3f}]{now}")
        if d.get("reason") and len(rep["reasons"]) > 1:
            out.say(f"  {n:11s} {d['reason']}")
        if s.get("p95_deg") is not None:
            lag = f", about {s['lag_ms']:.0f} ms late" if s.get("lag_ms") is not None else ""
            out.say(f"  {n:11s} steering: {s['median_deg']:.1f} deg typical, worst 5% {s['p95_deg']:.1f} deg{lag}")
    for note in rep["steer_notes"]:
        out.say("  " + note)
    if rep["edits"]:
        out.say("  To use these gains: the GUI's Runs tab (Logs, Tune from this log) shows the change to"
                " slothtune.json and writes it when you press Write.")
    if not project:
        out.say("  (add --project Peashooter for its module order, top speed and current gains)")
    return out.done()


def cmd_lessons(args, out):
    from . import course_export, lessons_export, teks_doc
    path = lessons_export.write()
    cpath, tpath = course_export.write(), teks_doc.write()      # course_export writes web/quiz.js too
    out.put(lessons=path, courses=cpath, teks=tpath)
    out.say(f"Wrote {path}, {cpath} and {tpath}. Commit them: the team's site and the Classroom builder read them from main.")
    return out.done()


def cmd_layout(args, out):
    projects = [resolve_project(args.project)] if args.project else all_projects()
    paths = [akit.write_layout(p, args.out_dir) for p in projects]
    out.put(layouts=paths)
    for p in paths:
        out.say(f"Wrote {p}. In AdvantageScope: File > Import Layout.")
    return out.done()


MAX_RUN_AGE_H = 24.0


def _in_sim(lk):
    """Decision 519: the robot this link talks to is the simulator."""
    try:
        return (lk.environment() or {}).get("active") == "SIM"
    except Exception:  # noqa: BLE001 - no answer: a robot, as far as we know
        return False


def _from_run_problem(file, info, force, sim=False):
    """Why the values a saved run measured must not go onto the connected robot: (code, message) or None.

    A feedforward fitted on Black team means nothing on Peashooter (the gain names are the same on
    both), the practice pod's numbers mean nothing on any robot, and a day-old fit was made on other
    wheels, carpet or battery: rerun the test (``--force`` takes an old one anyway).
    """
    try:
        doc = runs.load(file)
    except (OSError, ValueError):
        return "NOT_FOUND", f"No saved run {file!r}: `runs` lists them."
    kind = run_kind(doc)
    here = (info or {}).get("name") or ""
    there = (doc.get("robot") or {}).get("name") or ""
    if kind == "practice":
        return "WRONG_ROBOT", f"{doc['_file']} is a practice-pod run: its numbers belong to no robot."
    if kind == "sim" and not sim:
        return "SIM_RUN", f"{doc['_file']} is a simulator run: its numbers fit no robot. Run the test on the robot."
    if here and there and here != there:
        return "WRONG_ROBOT", f"{doc['_file']} was measured on {there}; this robot is {here}. Run the test here."
    try:
        age_h = (time.time() - time.mktime(time.strptime(str(doc.get("saved")), "%Y%m%d-%H%M%S"))) / 3600
    except ValueError:
        age_h = None
    if age_h is not None and age_h > MAX_RUN_AGE_H and not force:
        return "STALE_RUN", (f"{doc['_file']} is {age_h:.0f} hours old: wheels, carpet and battery have changed "
                             "since. Run the test again (or --force with a person's OK).")
    return None


def cmd_gains(args, out):
    lk = open_link(args, out)
    if not lk:
        return out.done(2)
    try:
        now = lk.gains()
        if args.action == "show" or not args.values:
            out.put(gains=_clean(now))
            for k, v in now.items():
                out.say(f"  {k:28s} {v}")
            return out.done()
        want = _parse_kv(args.values)
        if args.from_run:
            bad = _from_run_problem(args.from_run, lk.robot_info(), args.force, _in_sim(lk))
            if bad:
                return out.done(out.fail(bad[1], code=bad[0]))
        problems = []
        for k, v in want.items():
            if k not in now:
                problems.append(f"{k} is not a live gain")
                continue
            spec = C.gain_spec(k)
            if spec and not (spec[0] <= v <= spec[1]):
                problems.append(f"{k}={v} is outside the robot's range {spec}")
            old = now[k]
            if (not args.force and isinstance(old, float) and math.isfinite(old) and old > 0 and v > 0
                    and (v / old > MAX_STEP_RATIO or old / v > MAX_STEP_RATIO)):
                problems.append(f"{k}: {old} -> {v} is more than a {MAX_STEP_RATIO:g}x step; change"
                                " one thing a little at a time (or --force)")
        if problems:
            return out.done(out.fail("; ".join(problems)))
        status, after = lk.set_gains(want, reason=args.why or "from the command line, no reason given")
        out.put(status=status, gains=_clean(after))
        out.say(status)
        if status.startswith("No answer"):
            return out.done(out.fail(status, code="NOT_CONNECTED"))
        if "REFUSED" in status:
            return out.done(out.fail(status, code="GAINS_REFUSED"))
        return out.done()
    finally:
        lk.close()


def cmd_save(args, out):
    lk = open_link(args, out)
    if not lk:
        return out.done(2)
    try:
        project = project_for_robot(args, lk)
        if not project:
            return out.done(out.fail("Which project? Pass --project."))
        live = lk.gains()
        edits = yagslcfg.edits_for_gains(project, {k: v for k, v in live.items()
                                                   if isinstance(v, float) and math.isfinite(v)
                                                   and (not args.keys or any(k.startswith(p) for p in args.keys))})
        changes = project.preview(edits)
        text = "".join(yagslcfg.diff(o, n, f) for f, (o, n) in changes.items())
        out.put(diff=text, files=list(changes))
        if not changes:
            out.say("The files already hold these gains. Nothing to save.")
            return out.done()
        out.say(text)
        if _in_sim(lk) and not args.from_sim:
            return out.done(out.fail("Not written: these are the simulator's gains, and it has no gearbox friction or "
                                     "real current. --from-sim writes them anyway (only with a person's OK).", code="SIM_RUN"))
        if not args.yes:
            out.say("Not written. Rerun with --yes to write these changes, then redeploy.")
            out.put(written=False)
            return out.done()
        project.apply(edits)
        out.put(written=True)
        out.say("Written. Redeploy for them to load at boot; review with git diff and commit.")
        return out.done()
    finally:
        lk.close()


def cmd_config(args, out):
    """A report's ``config`` action: shows the file change; ``--yes`` writes it."""
    if not args.project:
        return out.done(out.fail("Which robot? Pass --project.", code="NO_PROJECT"))
    project = resolve_project(args.project)
    try:
        value = json.loads(args.value)
    except ValueError:
        value = args.value
    path = [p for p in (json.loads(args.path) if args.path.startswith("[") else args.path.split("."))]
    # A value of the wrong kind (text where the file has a number or true/false) would break the
    # robot's config: refuse it.
    cur = (project.data or {}).get(args.file)
    for k in path:
        cur = cur.get(k) if isinstance(cur, dict) else None
    if isinstance(cur, bool) and not isinstance(value, bool):
        return out.done(out.fail(f"{args.path} is true or false in {args.file}; {args.value!r} isn't.", code="BAD_ARGS"))
    if isinstance(cur, (int, float)) and not isinstance(cur, bool) and (isinstance(value, bool) or not isinstance(value, (int, float))):
        return out.done(out.fail(f"{args.path} is a number in {args.file}; {args.value!r} isn't.", code="BAD_ARGS"))
    try:
        changes = project.preview([(args.file, tuple(path), value)])
    except ValueError as e:
        return out.done(out.fail(str(e), code="NOT_A_CONFIG_FILE"))
    text = "".join(yagslcfg.diff(o, n, f) for f, (o, n) in changes.items())
    out.put(diff=text, files=list(changes))
    if not changes:
        out.say("The file already says that. Nothing to change.")
        return out.done()
    out.say(text)
    if not args.yes:
        out.say("Not written. Show this to a person; with their yes, rerun with --yes, then redeploy.")
        out.put(written=False)
        return out.done()
    project.apply([(args.file, tuple(path), value)])
    out.put(written=True)
    out.say("Written. Redeploy for it to load at boot; review with git diff and commit.")
    return out.done()


def cmd_offsets(args, out):
    doc = runs.load(args.run)
    if doc.get("test") != "capture":
        return out.done(out.fail("Offsets come from a capture run with every wheel set straight ahead."))
    if run_kind(doc) != "robot":
        return out.done(out.fail(f"That capture is from the {'practice pod' if doc.get('practice') else 'simulator'}: its "
                                 "wheel angles are no robot's. Capture again on the robot.", code="SIM_RUN"))
    project = resolve_project(args.project or (doc.get("robot") or {}).get("name"))
    res = advisor.offsets_from_capture(doc, project.offsets())
    out.put(offsets=res)
    unsteady = [n for n, r in res.items() if not r["steady"]]
    for n, r in res.items():
        out.say(f"  {n:11s} read {r['reading_deg']:+7.2f}°  offset {r['old']:7.2f} -> {r['new']:7.2f}"
                + ("   (moved during capture!)" if not r["steady"] else ""))
    if unsteady:
        return out.done(out.fail("A module moved during the capture: " + ", ".join(unsteady)
                                 + ". Hold them still and capture again."))
    edits = [(f"modules/{n}.json", ("absoluteEncoderOffset",), r["new"]) for n, r in res.items()]
    changes = project.preview(edits)
    out.say("".join(yagslcfg.diff(o, n, f) for f, (o, n) in changes.items()))
    if args.yes:
        project.apply(edits)
        out.say("Written. Redeploy, then check every wheel reads 0° when straight.")
    else:
        out.say("Not written. Rerun with --yes to write, then redeploy.")
    out.put(written=bool(args.yes))
    return out.done()


def cmd_diagnose(args, out):
    if args.log and not args.all:
        return out.done(out.fail("--log goes with --all: every problem at once, from that log", code="USAGE"))
    if args.all:
        # Every problem at once from the robot's files (Troubleshoot's Run diagnostics also has the
        # robot's live checks and the network check); with --log, also what a match log shows.
        if not args.project:
            # With no robot named it would read no files and say nothing looks wrong.
            return out.done(out.fail("Which robot? --project, one of: "
                                     + ", ".join(os.path.basename(d) for d in project_dirs()), code="NO_PROJECT"))
        project = resolve_project(args.project)
        lint = yagslcfg.lint(project)
        if args.log:
            from . import logreplay
            try:
                series = logsummary.read(args.log)
            except (ValueError, OSError) as e:
                return out.done(out.fail(f"Can't read {args.log}: {e}", code="BAD_LOG"))
            limit = float(project.phys.get("currentLimit", {}).get("drive", 40))
            rep = logreplay.diagnostics(series, lint, project.module_names(), limit)
            found = rep["findings"]
            out.put(findings=_clean(found), log={"file": args.log, "about": logreplay.describe(rep),
                                                 "simulated": rep["simulated"], "flags": _clean(rep["flags"])})
            out.say(logreplay.describe(rep))
        else:
            found = diagnose.sweep(lint, [])
            out.put(findings=found)
        where = "in the files and the log" if args.log else "in the files"
        out.say(f"{len(found)} finding{'' if len(found) == 1 else 's'} {where}, easiest first:" if found
                else f"Nothing {where} looks wrong."
                + ("" if args.log else " Troubleshoot's Run diagnostics also checks the robot live."))
        for f in found:
            at = f" (from {f['at_s']:.1f} s into the log)" if f.get("at_s") is not None else ""
            out.say(f"\n [{f['state']}] tier {f['tier']}: {'; '.join(f['evidence'])}{at}")
            if f["problems"]:
                out.say(f"    shows up as: {', '.join(p['title'] for p in f['problems'])}")
            if f["fix"]:
                out.say(f"    fix: {f['fix']}")
        return out.done(1 if any(f["state"] == "bad" for f in found) else 0)
    if not args.symptom:
        out.put(symptoms=[{"id": s["id"], "title": s["title"], "looks_like": s["looks_like"]}
                          for s in diagnose.SYMPTOMS])
        for s in diagnose.SYMPTOMS:
            out.say(f"  {s['id']:22s} {s['title']}")
        return out.done()
    args.symptom = diagnose.MERGED.get(args.symptom, args.symptom)
    if args.symptom not in diagnose.BY_ID:
        return out.done(out.fail(f"unknown symptom; run 'diagnose' to list them"))
    lint, p = [], None
    if args.project:
        p = resolve_project(args.project)
        lint = yagslcfg.lint(p)
    ev = diagnose.evaluate(args.symptom, lint, [], unread=yagslcfg.not_judged(p))
    robot = resolve_project(args.project).name if args.project else None
    diagnose.add_runs(ev, lambda t: runs.list_runs(40, test=t, real=True, robot=robot), robot, load=runs.load)
    out.put(symptom=ev)
    out.say(f"{ev['title']}: {ev['looks_like']}")
    for i, c in enumerate(ev["checks"]):
        mark = {"no": "PROBLEM", "yes": "ok"}.get(c.get("auto_answer"), "check")
        out.say(f"\n {i + 1}. [{mark}] {c['q']}")
        out.say(f"    how ({c['where']}): {c['how']}")
        if c.get("auto_answer") == "no":
            out.say(f"    found: {', '.join(c['evidence'])}")
        if c.get("last_run"):
            r = c["last_run"]
            out.say(f"    last run, {r['ago']}: {r['summary']}" + "".join(f" {x}" for x in r["doubts"]))
        out.say(f"    if not: {c['if_no']}  ->  {c['fix']}")
    return out.done()


def cmd_watch(args, out):
    lk = open_link(args, out, readonly_ok=True)
    if not lk:
        return out.done(2)
    try:
        names = lk.robot_info()["modules"]
        env = lk.environment()["active"]
        mon = monitor.Monitor(current_limits(project_for_robot(args, lk)).get("drive", 40))
        end = time.time() + args.seconds
        seen = set()
        while time.time() < end:
            for f in mon.update(lk.live(), names, env):
                key = (f["rule"], f["module"])
                if key not in seen:
                    seen.add(key)
                    out.say(f"{time.strftime('%H:%M:%S')}  {f['text']} {f['detail']}  -> {f['symptom']}")
            time.sleep(0.02)
        out.put(flags=mon.flags())
        return out.done()
    finally:
        lk.close()


def _fmt(x, spec):
    if isinstance(x, (int, float)) and x == x:
        return format(x, spec)
    width = re.match(r"\d*", spec).group(0)
    return format("-", ">" + width) if width else "-"


def cmd_motors(args, out):
    lk = open_link(args, out, readonly_ok=args.override is None)
    if not lk:
        return out.done(2)
    try:
        if args.override is not None:
            reply = lk.override_motors(args.override, args.seconds)
            out.put(override=reply)
            out.say(reply)
        m = lk.motors()
        out.put(motors=_clean(m))
        if not m["guard_on"]:
            out.say("Motor guard is switched OFF in slothtune.json: no heat, stall or failure protection.")
        for line in m["report"]:
            out.say("  startup: " + line)
        if not m["motors"]:
            out.say("No motors are being watched.")
        out.say(f"  {'motor':22s} {'kind':18s} {'stage':8s} {'heat':>5s} {'temp':>5s} {'amps':>5s}"
                f" {'limit':>7s} {'stall':>5s}  why")
        for r in m["motors"]:
            limit = f"{_fmt(r['limit'], '.0f')}/{_fmt(r['base_limit'], '.0f')}"
            out.say(f"  {r['name']:22s} {r['kind']:18s} {r['stage']:8s} {_fmt(r['heat_pct'], '4.0f')}%"
                    f" {_fmt(r['temp'], '5.0f')} {_fmt(r['amps'], '5.1f')} {limit:>7s}"
                    f" {_fmt(r['stall_s'], '5.1f')}  {r['cause'] or ''}"
                    + (f"  override {r['override_s']:.0f} s" if (r['override_s'] or 0) > 0 else ""))
            if r["flags"]:
                out.say(f"  {'':22s} ! {r['flags']}")
        for line in m["events"][-args.events:]:
            out.say("  event: " + line)
        b = m.get("brownout")
        if b:   # decision 341
            out.say(f"  brownout guard: {'on' if b['mode'] == 'on' else 'off (shadow)'}; "
                    f"battery {_fmt(b['volts'], '.1f')} V, at rest {_fmt(b['rest_v'], '.1f')} V, "
                    f"{_fmt(1000 * b['ohms'] if isinstance(b['ohms'], (int, float)) else None, '.0f')} mOhm"
                    + (f"; {b['now']}" if b["now"] else "") + (f"; last: {b['last']}" if b["last"] else ""))
        if args.project:
            # What each motor and controller is, and any fix: an "edits" list, one config change each.
            inv = motorinv.table(resolve_project(args.project), m["motors"])
            out.put(inventory=_clean(inv["findings"]))
            for f in inv["findings"]:
                out.say(f"  {f['level']}: {f['title']}")
        return out.done()
    finally:
        lk.close()


PRACTICE_NOTE = "PRACTICE POD - a model, not your robot. Its numbers never set a robot's gains."


def cmd_practice(args, out):
    surface = args.surface
    if args.loop == "steer":
        ch = plant.steer_step(rehearse.STEER_PATTERN, kP=args.kp, kI=args.ki, kD=args.kd,
                              i_zone=args.izone, ramp_s=args.ramp, surface=surface)
        doc = {"test": "steer_step", "channels": ch}
        gains = {"Steer/kP": args.kp, "Steer/kI": args.ki, "Steer/kD": args.kd,
                 "Steer/IZone": args.izone, "Steer/RampS": args.ramp}
    else:
        motor = _pod_motor(args)
        kv = args.kv if args.kv is not None else plant.nominal_kv(motor)
        ch = plant.drive_step(rehearse.DRIVE_PATTERN, kP=args.kp, kI=args.ki, kD=args.kd,
                              ramp_s=args.ramp, surface=surface, ff=(args.ks, kv, args.ka), motor=motor,
                              meas_period_ms=args.vel_period or None, meas_depth=args.vel_depth or None)
        doc = {"test": "drive_step", "channels": ch, "meta": {"pod_motor": motor}}
        gains = {"Drive/kP": args.kp, "Drive/kI": args.ki, "Drive/kD": args.kd,
                 "Drive/RampS": args.ramp, "Drive/VelPeriodMs": args.vel_period,
                 "Drive/VelDepth": args.vel_depth}
        gains.update({f"FF/frontleft/{k}": v for k, v in (("kS", args.ks), ("kV", kv), ("kA", args.ka))})
    doc.update(practice=True, env="FIELD" if surface == "floor" else "BLOCKS",
               robot={"name": "practice pod", "modules": rehearse.MODULES})
    rep = advisor.analyze(doc, gains)
    path = runs.save(doc, rep, gains, practice=True)
    out.put(practice=True, note=PRACTICE_NOTE, report=_clean(rep), run_file=os.path.basename(path))
    out.say(PRACTICE_NOTE)
    print_report(out, rep)
    return out.done()


def cmd_rehearse(args, out):
    out.say(PRACTICE_NOTE)
    if args.loop == "steer":
        start = {"Steer/kP": args.kp, "Steer/kI": 0.0, "Steer/kD": args.kd, "Steer/IZone": 0.0,
                 "Steer/RampS": args.ramp}
    else:
        start = {"Drive/kP": args.kp, "Drive/kI": 0.0, "Drive/kD": args.kd, "Drive/RampS": args.ramp,
                 "Drive/VelPeriodMs": 0, "Drive/VelDepth": 0}
    hist = rehearse.rehearse(args.loop, start, surface=args.surface, rounds=args.rounds, motor=_pod_motor(args),
                             log=lambda e: out.say(f"  round {e['round']}: score {e['score']} cost"
                                                   f" {e['cost']} -> {e['advice']}"))
    out.put(practice=True, note=PRACTICE_NOTE, history=_clean(hist), final=_clean(hist[-1] if hist else None))
    return out.done()


def cmd_sim(args, out):
    args.sim = True
    lk = open_link(args, out)
    if not lk:
        return out.done(2)
    try:
        lk.sim_enable(args.state == "on")
        time.sleep(0.4)
        out.put(mode=lk.live()["mode"])
        out.say("simulated robot mode: " + lk.live()["mode"])
        return out.done()
    finally:
        lk.close()


LIBRARY_SCRIPT = os.path.join(paths.TOOL_REPO, "tools", "use_this_library.gradle")
GRADLE_TASKS = {"build": "build", "test": "test", "sim": "simulateJava", "deploy": "deploy"}


def robot_gradle(project, task, headless=False, offline=False, ds=False):
    """The command, folder and environment that run a robot project's Gradle with this repo's robot
    library (tools/use_this_library.gradle) and WPILib's own JDK. ``ds``: the simulator also opens its
    Driver Station socket (-PsimDS), for ``fakeds``."""
    gradlew = os.path.join(project.path, "gradlew.bat" if os.name == "nt" else "gradlew")
    argv = [gradlew, GRADLE_TASKS[task], "--init-script", LIBRARY_SCRIPT]
    argv += (["-PheadlessSim"] if task == "sim" and headless else []) + (["-PsimDS"] if task == "sim" and ds else [])
    argv += ["--offline"] if offline else []
    env = dict(os.environ)
    # WPILib's JDK: C:/Users/Public/wpilib/<year> on Windows, ~/wpilib/<year> on a Mac (decision 263).
    wpi = os.environ.get("PUBLIC", "C:/Users/Public") if os.name == "nt" else os.path.expanduser("~")
    jdk = os.path.join(wpi, "wpilib", str(project.year or 2026), "jdk")
    if os.path.isdir(jdk):
        env["JAVA_HOME"] = jdk
    return argv, project.path, env


def sim_ds_ready(project):
    """Whether the robot's build.gradle opens the simulator's Driver Station socket for -PsimDS."""
    try:
        with open(os.path.join(project.path, "build.gradle"), encoding="utf-8") as fh:
            return "hasProperty('simDS')" in fh.read()
    except OSError:
        return False


def cmd_fakeds(args, out):
    from . import fakeds

    if not args.check and not args.axis and args.enable is None:
        return out.done(out.fail("Say what to do: --check, or --enable/--disable with --axis lx=-1 and --seconds.",
                                 code="BAD_ARGS"))
    if args.check:
        try:
            res = fakeds.check(tuple(args.alliance or ("blue", "red")), args.connect_timeout)
        except RuntimeError as e:
            return out.done(out.fail(str(e), code="NOT_CONNECTED"))
        out.put(ok=all(r["ok"] for r in res), alliances=res)
        for r in res:
            out.say(f"{r['alliance']:5s} {'OK ' if r['ok'] else 'BAD'}  " + "; ".join(c["text"] for c in r["checks"]))
        blue_ok = all(r["ok"] for r in res if r["alliance"].startswith("blue"))
        if blue_ok and any(not r["ok"] for r in res if r["alliance"].startswith("red")):
            hint = ("Blue is right and red drives as if on blue. That is right on the field only for a robot whose "
                    "'field' is where the driver zeroed the gyro facing away (no autos, no vision setting its "
                    "position). Once autos or vision set the position, red drives toward the driver.")
            out.put(red_hint=hint)
            out.say(hint)
        return out.done(0 if all(r["ok"] for r in res) else 1)
    axes = {}
    for a in args.axis or []:
        k, _, v = a.partition("=")
        if k not in fakeds.AXES:
            return out.done(out.fail(f"No axis {k!r}: use {', '.join(fakeds.AXES)}.", code="BAD_ARGS"))
        try:
            axes[k] = float(v)
        except ValueError:
            return out.done(out.fail(f"{a}: the value must be a number from -1 to 1.", code="BAD_ARGS"))
    side = (args.alliance or ["blue"])[0]
    ds = fakeds.FakeDS()
    try:
        ds.send_for(args.seconds, enabled=bool(args.enable), station=side, axes=axes, mode=args.mode)
    finally:
        ds.close()
    out.put(ok=True, alliance=side, enabled=bool(args.enable), axes=axes, seconds=args.seconds)
    out.say(f"Sent {args.seconds:g} s of Driver Station to the simulator: {side}, "
            f"{'enabled ' + args.mode if args.enable else 'disabled'}, {axes or 'sticks centered'}.")
    return out.done()


def stale_class_dirs(project):
    """Compiled-class folders whose name differs from their source folder only by letter case.

    Windows ignores case, so when a package folder is renamed (Black team's subsystems ->
    Subsystems, the team's Daily, synced 11-28), javac keeps writing into the old build folder, the
    jar stores the classes under the old spelling, and the robot dies at boot with
    ClassNotFoundException: inside a jar, case matters. A fresh checkout never has it."""
    src_root = os.path.join(project.path, "src", "main", "java")
    out_root = os.path.join(project.path, "build", "classes", "java", "main")
    stale = []
    for here, dirs, _files in os.walk(out_root):
        rel = os.path.relpath(here, out_root)
        src_here = os.path.normpath(os.path.join(src_root, rel))
        try:
            src_dirs = [d for d in os.listdir(src_here) if os.path.isdir(os.path.join(src_here, d))]
        except OSError:
            continue
        for d in dirs:
            twin = [s for s in src_dirs if s.lower() == d.lower()]
            if twin and twin[0] != d:
                stale.append(os.path.join(rel, d) if rel != "." else d)
    return stale


def clean_stale_classes(project):
    """Removes the compiled classes (and javac's incremental state) when a folder's case is stale, so
    Gradle compiles them again under the source's spelling. Returns what was stale."""
    import shutil

    stale = stale_class_dirs(project)
    if stale:
        for part in (("classes",), ("tmp", "compileJava"), ("libs",)):
            shutil.rmtree(os.path.join(project.path, "build", *part), ignore_errors=True)
    return stale


def builds_the_library(project):
    """Whether a robot project's build compiles Sloth Tune's robot library: its build.gradle adds
    ../common/slothtune/java. The robots in Sloth Tune's repo do, as do the team repo's on its
    StuartTesting branch; its main branch doesn't."""
    try:
        with open(os.path.join(project.path, "build.gradle"), encoding="utf-8", errors="replace") as fh:
            return "common/slothtune/java" in fh.read().replace("\\", "/")
    except OSError:
        return False


def cmd_robot(args, out):
    """A robot project's build, test, simulator or deploy, with Sloth Tune's robot library from this
    repo. The robots beside it build this common/ already; another checkout's (SLOTHTUNE_ROBOT_REPO)
    has its common/ copy swapped out as Gradle reads the build, and no file there changes."""
    import subprocess

    if not args.project:
        return out.done(out.fail('robot needs --project, e.g. --project "Black team".'))
    project = resolve_project(args.project)
    if not builds_the_library(project):
        # Deployed, it would leave the robot without the library: the session's link step would then
        # ask for a deploy that can never fix it.
        return out.done(out.fail(
            f"{project.name}'s build.gradle never adds Sloth Tune's library (../common/slothtune/java), so "
            f"this would build the robot without it. {os.path.dirname(project.path)} isn't Sloth Tune's repo or "
            "a checkout of the team repo's StuartTesting branch: clear SLOTHTUNE_ROBOT_REPO to use the robots "
            "in Sloth Tune's repo, or point it at one that has the library, then open a new terminal.",
            code="NO_LIBRARY"))
    stale = clean_stale_classes(project)
    if stale:
        out.say(f"{project.name}: compiled folders spelled differently from the source ({', '.join(stale)}): "
                "removed them so this build puts every class where the robot looks for it.")
    if args.ds and args.task == "sim" and not sim_ds_ready(project):
        out.say(f"{project.name}'s build.gradle doesn't read -PsimDS, so its simulator won't open the Driver Station "
                "socket: set wpi.sim.addDriverstation().defaultEnabled = project.hasProperty('simDS') there.")
    if args.task == "sim":
        for w in yagslcfg.sim_warnings(project):   # a 2027 Canandgyro crashes the simulator on Windows
            out.say(w)
    if args.task == "deploy":
        # Decision 545: what is on the robot is kept, and settings from elsewhere are never replaced unasked.
        from . import deploying, deploylook, link as L
        wrong = deploying.wrong(project)                 # decision 561: said, never a reason to stop
        out.put(config_errors=[w["title"] for w in wrong])
        for w in wrong:
            out.say(f"The configuration check finds an error in this copy: {w['title']}")
        seen = deploylook.look(project, L.team_from_project(project.path), out.say)
        out.put(robot_had=seen.get("kept"), looked=seen["why"])
        if not seen["go"] and not args.replace:
            return out.done(out.fail(deploylook.words(project.name, seen), code="ROBOT_DIFFERS"))
    argv, cwd, env = robot_gradle(project, args.task, args.headless, args.offline, args.ds)
    out.say(f"{project.name}: gradlew {GRADLE_TASKS[args.task]} with this repo's library "
            f"({os.path.join(os.path.dirname(os.path.dirname(LIBRARY_SCRIPT)), 'common')})")
    # Gradle's own output streams as it runs; under --json it goes to stderr, so stdout stays one object.
    code = subprocess.call(argv, cwd=cwd, env=env, stdout=sys.stderr if args.json else None)
    out.put(ok=code == 0, task=args.task, project=project.name, gradle_exit=code)
    if code:
        return out.done(out.fail(f"gradlew {GRADLE_TASKS[args.task]} failed (exit {code}): read Gradle's output above.",
                                 code="GRADLE"))
    if args.task == "deploy":
        deploylook.deployed(project)
    return out.done()


def _say_plan(out, plan):
    mark = {"done": "x", "attention": "!", "todo": " ", "later": "~", "optional": "o", "skip": "-"}
    out.say(f"{plan['title']}  ({plan['done']} of {plan['of']} done)")
    for j in plan["jobs"]:
        out.say(f"  [{mark.get(j['status'], ' ')}] {j['title']}: {j.get('detail', '')}")
    if plan.get("next"):
        out.say(f"  next: {plan['next']['title']}")
    elif plan.get("after"):
        out.say(f"  then: {plan['after']['label']}")


def SP_wiring():
    from . import wiring
    return wiring


def cmd_setup(args, out):
    """Where to start and what to do next: a tool's checklist, or one part's."""
    from . import progress, setup as SP
    project = resolve_project(args.project)
    if not project:
        return out.done(out.fail("Which robot? Pass --project.", code="NO_PROJECT"))
    lk = open_link(args, out, readonly_ok=True) if args.live else None
    if args.live and not lk:
        return out.done(2)
    try:
        ctx = SP.gather(project, link=lk)
        if args.part:
            kind, _, which = args.part.partition(":")
            # The robot's own names: FL is frontleft, as the tuner and the robot accept.
            short = {v.lower(): k for k, v in SP.ABBR.items()}
            which = short.get(which.strip().lower(), which.strip())
            names = {"module": project.module_names(),
                     "motor": [d["name"] for d in SP_wiring().discover(project) if d["kind"] == "controller"],
                     "camera": None}.get(SP.PARTS.get(kind, {}).get("pick") or "", None)
            if kind in SP.PARTS and SP.PARTS[kind]["pick"] and not which:
                return out.done(out.fail(f"Which {SP.PARTS[kind]['pick']}? e.g. --part {kind}:"
                                         + (names[0] if names else "front"), code="BAD_ARGS"))
            if names is not None and which and which not in names:
                return out.done(out.fail(f"No {SP.PARTS[kind]['pick']} called {which!r}. This robot's: "
                                         + ", ".join(names), code="BAD_ARGS"))
            if kind not in SP.PARTS:
                return out.done(out.fail(f"No part {kind!r}. Parts: " + ", ".join(SP.PARTS), code="BAD_ARGS"))
            key = SP.part_key(kind, which)
            if args.start:
                # The same locked change the GUI makes: a GUI writing at the same moment loses nothing.
                ctx["prog"] = progress.change(project.name, lambda p: p.setdefault("parts", {}).__setitem__(
                    key, {"started": SP.stamp(), "marks": {}}))
            started = ((ctx["prog"].get("parts") or {}).get(key) or {}).get("started")
            if not started:
                # Not started: its jobs as the GUI previews them, nothing counted yet (a start far ahead).
                plan = SP.part_plan(kind, which, ctx, "99999999-999999")
                out.put(part=key, started=None, preview=True, plan=plan,
                        hint="Not started. Add --start: only what is done from then on counts for it.")
                _say_plan(out, plan)
                out.say("  not started: add --start; only what is done from then on counts.")
                return out.done()
            plan = SP.part_plan(kind, which, ctx, started)
            out.put(part=key, started=started, plan=plan)
            _say_plan(out, plan)
            return out.done()
        tabs = [args.tab] if args.tab else list(SP.TOOLS)
        if args.tab and args.tab not in SP.TOOLS:
            return out.done(out.fail(f"No tool {args.tab!r}. Tools: " + ", ".join(SP.TOOLS), code="BAD_ARGS"))
        plans = {t: SP.with_order(t, ctx) for t in tabs}
        out.put(tools=plans)
        for t in tabs:
            _say_plan(out, plans[t])
        return out.done()
    finally:
        if lk:
            lk.close()


def cmd_installers(args, out):
    from . import installers as I

    projects = yagslcfg.find_projects(runs.ROBOTS)
    year = args.year or I.season(projects)
    if not year:
        return out.done(out.fail("Which FRC year? No robot project here says: give --year."))
    out.say(f"Finding the newest FRC {year} installers and vendor libraries (about a minute)…")
    try:
        cat = I.catalog(year, projects)
    except Exception as e:  # noqa: BLE001 - no internet, a publisher down: say which, in plain words
        what, raw = I.plain_error(e)
        return out.done(out.fail(f"Couldn't find them all. {what}" + (f" (Details: {raw})" if raw and raw != what else "")))
    s = I.summary(cat)
    out.put(catalog=s)
    for i in s["items"]:
        out.say(f"  {i['name']:22s} {i['version']:12s} {i['size'] / 1e6:7.0f} MB" + (f"   {i['note']}" if i["note"] else ""))
    for lib in s["libraries"]:
        out.say(f"    {lib['name']:20s} {lib['version']:12s} {lib['from']}" + (f" ({lib['why']})" if lib["why"] else ""))
        for m in lib["missing"]:
            out.say(f"      not found: {m}")
    out.say(f"  In all: {s['size'] / 1e9:.1f} GB")
    if args.list:
        return out.done()
    path = os.path.abspath(args.out) if args.out else I.default_out(year)
    last = [None, -1]

    def progress(stage, label, done, total):
        pct = int(100 * done / total) if total else 0
        if stage != last[0] or pct >= last[1] + 5:
            last[:] = [stage, pct]
            if stage == "check":
                out.say("  Checking each file (SHA-256)…")
            word = {"download": "Downloading", "zip": "Zipping"}.get(stage)
            if word:
                out.say(f"  {word}: {pct:3d}%  {label}")

    try:
        m = I.build(cat, path, progress=progress)
    except Exception as e:  # noqa: BLE001
        what, raw = I.plain_error(e)
        return out.done(out.fail(f"{what} What was downloaded is kept in {I.cache_dir(year)}: run it again to carry on."
                                 + (f" (Details: {raw})" if raw and raw != what else "")))
    out.put(zip=m["zip"], bytes=m["zip_bytes"], cache=I.cache_dir(year))
    out.say(f"Written: {m['zip']} ({m['zip_bytes'] / 1e9:.1f} GB). The downloads stay in {I.cache_dir(year)} for next time.")
    return out.done()


def cmd_dslog(args, out):
    from . import dslog
    if args.file and wpilog.is_log(args.file):
        # The FIRST Driver Station's log (2027, SystemCore): a WPILOG, not a .dslog.
        try:
            s = dslog.first_ds_file_summary(args.file)
        except (OSError, ValueError, ImportError, RuntimeError) as e:
            return out.done(out.fail(f"Can't read that FIRST Driver Station log: {e}", code="BAD_ARGS"))
    elif args.file:
        try:
            with open(args.file, "rb") as fh:
                log = dslog.read_dslog(fh.read())
            ev = args.file[:-6] + ".dsevents" if args.file.endswith(".dslog") else None
            events = []
            if ev and os.path.exists(ev):
                with open(ev, "rb") as fh:
                    events = dslog.read_dsevents(fh.read())
        except (OSError, ValueError) as e:
            return out.done(out.fail(f"Can't read that Driver Station log: {e}", code="BAD_ARGS"))
        s = dslog.summary(log, events, os.path.basename(args.file)[:-6])
    else:
        s = dslog.latest_summary()
        if not s:
            return out.done(out.fail("No Driver Station log with a robot in it on this laptop ("
                                     + dslog.LOG_DIRS[0] + ", or the FIRST Driver Station's "
                                     + dslog.FIRST_DS_DIRS[0] + ").", code="NOT_FOUND"))
    found = dslog.checks(s)
    out.put(summary=s, checks=found)
    out.say(f"Driver Station session {s['name']}: {s['duration_s']:g} s, {s['heard_s']:g} s with the robot, "
            f"{s['enabled_s']:g} s enabled")
    for c in found:
        out.say(f"  [{c['level'].upper():4s}] {c['title']}")
        out.say(f"         {c['why']}")
    for text, n in s.get("messages") or []:
        out.say(f"  {n:4d}x {text}")
    return out.done(0 if not any(c["level"] == "fail" for c in found) else 1)


def _version_checks(camera_version):
    from . import versions
    projects = [(os.path.basename(p), p, None) for p in yagslcfg.find_projects(runs.ROBOTS) if os.path.basename(p) != "Examples"]
    return versions.checks(projects, camera_version)


def cmd_versions(args, out):
    found = _version_checks(args.camera)
    out.put(checks=found)
    for c in found:
        out.say(f"  [{c['level'].upper():4s}] {c['title']}")
        out.say(f"         {c['why']}")
    return out.done(1 if any(c["level"] == "fail" for c in found) else 0)


def cmd_netcheck(args, out):
    from . import link as L

    team, year = args.team, None
    proj = resolve_project(args.project) if args.project else None
    name = proj.name if proj else (args.project or "robot")
    if proj:
        team = team or L.team_from_project(proj.path)
        year = proj.year
    from . import dslog
    try:
        ds_log = dslog.latest_summary()
    except Exception:  # noqa: BLE001 - a log this can't read leaves the rest of the check alone
        ds_log = None
    vchecks = _version_checks(None)
    if team:
        r = netcheck.run(team, args.adapter, year=year, ds_log=ds_log, versions=vchecks)
    else:
        # No robot named: try each robot's team in this repo, and report the one this laptop is on.
        # Projects sharing a number are named together; Examples (simulator only) last.
        robots = {}
        for p in sorted(yagslcfg.find_projects(runs.ROBOTS), key=lambda d: os.path.basename(d) == "Examples"):
            t = L.team_from_project(p)
            if t:
                robots.setdefault(t, []).append(os.path.basename(p))
        robots = {t: " / ".join(n) for t, n in robots.items()} or {1745: "robot"}
        for t in robots:
            r = netcheck.run(t, args.adapter, ds_log=ds_log, versions=vchecks)
            if r.get("robot_adapter") or r.get("error"):
                name, team = robots[t].split(" / ")[0], t
                break
        else:
            for c in r.get("checks", []):
                if c.get("id") == "robot-adapter":
                    c["title"] = "No adapter on a robot's network yet (" + ", ".join(
                        f"{n} 10.{t // 100}.{t % 100}.x" for t, n in robots.items()) + ")"
    if r.get("error"):
        return out.done(out.fail(r["error"], code="BAD_ARGS"))
    saved = netcheck.save(r, name, team or r.get("team")) if args.save else None
    out.put(**{k: r.get(k) for k in ("ok", "team", "robot_adapter", "internet_adapter", "vpn", "checks", "fix")}, saved=saved)
    for c in r["checks"]:
        out.say(f"  [{c['level'].upper():4s}] {c['title']}")
        out.say(f"         {c['why']}")
    if r.get("fix"):
        out.say("  As Administrator: " + r["fix"])
    return out.done(0 if r.get("ok") else 1)


# The brief's reference parts, printed only when asked for (decision 172); every other part prints every time.
BRIEF_ON_DEMAND = ("The commands", "Why a test was refused or stopped")


def brief_parts(text):
    """The brief as (heading, text) pairs; the intro before the first heading has the heading ''."""
    parts, head, lines = [], "", []
    for line in text.splitlines():
        if line.startswith("## "):
            parts.append((head, "\n".join(lines).strip()))
            head, lines = line[3:].strip(), []
        lines.append(line)
    parts.append((head, "\n".join(lines).strip()))
    return parts


def cmd_uxreport(args, out):
    """Decision 210: what the page's UX log says (uxreport.py)."""
    from . import uxreport
    events = uxreport.load(day=args.day, all_days=args.all)
    if not events:
        out.put(events=0)
        out.say(f"No UX log for {'any day' if args.all else args.day or 'today'} in {uxreport.DIR} "
                "(the page writes it while open, unless Help > UX log is off).")
        return out.done()
    r = uxreport.report(events)
    out.put(**r)
    out.say(uxreport.text(r))
    return out.done()


def cmd_sessionwatch(args, out):
    """Decision 211: what changed since the last look, during a robot session (sessionwatch.py)."""
    from . import sessionwatch
    if args.reset:
        sessionwatch.gather(port=args.port, mark=True)
        out.put(reset=True)
        out.say("Watching from now.")
        return out.done()
    d = sessionwatch.gather(port=args.port, mark=not args.peek)
    out.put(**d)
    out.say(sessionwatch.text(d))
    return out.done()


def cmd_firstday(args, out):
    """Decision 622: what was found on the first day back."""
    from . import firstday
    v = firstday.view(None)
    out.put(done=v["done"], total=v["total"], groups=v["groups"])
    out.say(firstday.report())
    return out.done()


def cmd_brief(args, out):
    path = os.path.join(REPO, "docs", "AGENT_TUNING.md")
    if not os.path.exists(path):
        out.put(brief="docs/AGENT_TUNING.md is missing.", sections=[])
        out.say("docs/AGENT_TUNING.md is missing.")
        return out.done(1)
    with open(path, encoding="utf-8") as fh:
        parts = brief_parts(fh.read())
    heads = [h for h, _ in parts if h]
    if args.section:
        want = [w.lower() for w in args.section]
        chosen = [(h, s) for h, s in parts if h and any(w in h.lower() for w in want)]
        if not chosen:
            out.put(brief="", sections=heads)
            out.say("No part of the brief matches " + ", ".join(args.section) + ". Its parts: " + "; ".join(heads))
            return out.done(1)
    elif args.all:
        chosen = parts
    else:
        chosen = [(h, s) for h, s in parts if h not in BRIEF_ON_DEMAND]
    text = "\n\n".join(s for _, s in chosen)
    if not (args.section or args.all):
        more = [f"`brief --section {h.split()[-1].lower()}` ({h}, {len(s) // 1000 + 1} KB)"
                for h, s in parts if h in BRIEF_ON_DEMAND]
        text += "\n\nReference parts, printed when you need them: " + "; ".join(more) + ". `brief --all` prints everything."
    out.put(brief=text, sections=heads)
    out.say(text)
    return out.done()


def cmd_gui(args, out):
    from . import server

    if paths.FROZEN and not os.environ.get("SLOTHTUNE_ROBOT_REPO"):
        # Decision 263: the installed app's first run puts the robot projects where Save can write them.
        got = paths.seed_robots()
        if got:
            out.say(f"Copied {', '.join(got)} to {paths.user_robots()}: Sloth Tune's robot projects live there.")

    return server.main(args)


# ---------------------------------------------------------------------------- parser


def _common(parser, suppress):
    """Options that work before or after the command: ``lint --project X`` and ``--project X lint``."""
    d = (lambda v: argparse.SUPPRESS) if suppress else (lambda v: v)
    parser.add_argument("--json", action="store_true", default=d(False),
                        help="print one JSON object (for agents)")
    parser.add_argument("--project", default=d(None), help="robot project folder, e.g. Peashooter")
    parser.add_argument("--host", default=d(None),
                        help="robot address (default: from the project's team number)")
    parser.add_argument("--team", type=int, default=d(None), help="team number, if not in the project")
    parser.add_argument("--sim", action="store_true", default=d(False),
                        help="talk to the simulator on this laptop")
    parser.add_argument("--connect-timeout", type=float, default=d(6.0))
    parser.add_argument("--read-only", action="store_true", default=d(False),
                        help="only read the robot, as for robot code without Sloth Tune's library")


class _Sub(argparse.ArgumentParser):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        _common(self, suppress=True)


def build_parser():
    p = argparse.ArgumentParser(prog="slothtune", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    _common(p, suppress=False)
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=_Sub)

    sub.add_parser("lint", help="check YAGSL configs (no robot needed)").set_defaults(fn=cmd_lint)

    s = sub.add_parser("status", help="robot, where it is, live modules, problems")
    s.add_argument("--watch", type=float, default=1.0, help="seconds of live data to judge")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("env", help="tell the robot where it is")
    s.add_argument("--mode", choices=["BLOCKS", "FIELD", "UNSET", "blocks", "field", "unset"])
    s.add_argument("--tags", choices=["on", "off"], help="AprilTags present")
    s.add_argument("--space", type=float, help="clear floor ahead, inches (e.g. 120)")
    s.add_argument("--side", type=float, help="clear floor to each side, inches (e.g. 60)")
    s.add_argument("--cap", type=float, help="speed cap for tests, ft/s (e.g. 3)")
    s.add_argument("--bumpers", action="store_true", help="a person checked the bumpers are on (FIELD needs it)")
    s.set_defaults(fn=cmd_env)

    s = sub.add_parser("run", help="run a test on the robot and analyze it")
    s.add_argument("test", help=", ".join(C.TESTS))
    s.add_argument("--module", default="ALL", help="ALL, FL, FR, BL, BR or a module name")
    s.add_argument("--arg", action="append", help="test argument key=value, repeatable")
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("runs", help="saved runs, newest first, with score and cost")
    s.add_argument("--show", choices=["robot", "sim", "practice", "all"], default="robot",
                   help="robot (default): the real robot only; sim; practice (the practice pod); all")
    s.add_argument("--test", help="only this test, e.g. steer_step")
    s.add_argument("--robot", help="only this robot, e.g. Peashooter")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_runs)

    s = sub.add_parser("analyze", help="re-analyze a saved run")
    s.add_argument("run")
    s.add_argument("--tape-forward", type=float, help="straight or maneuver: tape-measured forward, inches")
    s.add_argument("--tape-lateral", type=float, help="straight or maneuver: tape-measured sideways (left +), inches")
    s.add_argument("--tape-heading", type=float, help="maneuver: degrees it faces off the plan, left +")
    s.add_argument("--pod", help="one pod only, judged against its own gains, e.g. frontleft")
    s.set_defaults(fn=cmd_analyze)

    s = sub.add_parser("explain", help="what the controller saw and did in a saved step run")
    s.add_argument("run")
    s.add_argument("--module", type=int, help="channel index, e.g. 0")
    s.add_argument("--step", type=int, help="only this step")
    s.set_defaults(fn=cmd_explain)

    s = sub.add_parser("predict", help="'what if': a saved step run predicted with changed gains")
    s.add_argument("run")
    s.add_argument("gains", nargs="+", help="Name=value, e.g. Steer/kP=0.02 FF/frontleft/kS=0.15")
    s.add_argument("--module", type=int, default=0, help="channel index, e.g. 0")
    s.set_defaults(fn=cmd_predict)

    s = sub.add_parser("export", help="a saved run as a WPILOG for AdvantageScope (and SysId for drive_ff)")
    s.add_argument("run")
    s.add_argument("--out", help="output .wpilog path (default: next to the run)")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("logsummary", help="what went wrong in a match log (.wpilog), and where to look")
    s.add_argument("log")
    s.set_defaults(fn=cmd_logsummary)

    s = sub.add_parser("logtune", help="drive feedforward and steering from the driving in a match log "
                                       "(.wpilog), or drive feedforward from REVLib's .revlog (needs --project)")
    s.add_argument("log")
    s.set_defaults(fn=cmd_logtune)

    s = sub.add_parser("design", help="the robot's design file: check it, compare the code with it, draft or import one")
    s.add_argument("--draft", action="store_true", help="draft a design file from what the code says")
    s.add_argument("--csv", help="import the design team's spreadsheet, saved as CSV")
    s.add_argument("--controller", choices=("roborio", "roborio2", "systemcore"), default="roborio2",
                   help="the robot controller, for a draft or an import (default roborio2)")
    s.add_argument("--yes", action="store_true", help="with --draft or --csv: write the file (only if none exists)")
    s.set_defaults(fn=cmd_design)

    s = sub.add_parser("ppcheck", help="does PathPlanner describe the same robot as the code? (exit 1 if not)")
    s.add_argument("--fix", action="store_true", help="show the settings.json change that makes it match")
    s.add_argument("--yes", action="store_true", help="with --fix: write it")
    s.set_defaults(fn=cmd_ppcheck)

    s = sub.add_parser("pdhports", help="which PDH port feeds each motor: from a pdh_map run or a .wpilog")
    s.add_argument("source", help="a saved pdh_map run (file name) or a practice log (.wpilog)")
    s.set_defaults(fn=cmd_pdhports)

    sub.add_parser("lessons", help="write lessons.json and courses.json, the lessons and courses for the team's site and Classroom").set_defaults(fn=cmd_lessons)

    s = sub.add_parser("layout", help="write the AdvantageScope layout for each robot")
    s.add_argument("--out-dir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "advantagescope"))
    s.set_defaults(fn=cmd_layout)

    s = sub.add_parser("gains", help="show or change live gains")
    s.add_argument("action", nargs="?", default="show", choices=["show", "set"])
    s.add_argument("values", nargs="*", help="Name=value, e.g. Steer/kP=0.015")
    s.add_argument("--force", action="store_true", help="allow more than a 2x step")
    s.add_argument("--why", help="why this change, logged with it on the robot: e.g. the finding's title")
    s.add_argument("--from-run", help="the saved run whose report gave these values: refused if it is "
                   "another robot's, the practice pod's, or more than a day old")
    s.set_defaults(fn=cmd_gains)

    s = sub.add_parser("save", help="write the robot's live gains into the JSON files")
    s.add_argument("what", choices=["gains"])
    s.add_argument("--keys", nargs="*", help="only gains starting with these, e.g. Steer FF")
    s.add_argument("--yes", action="store_true", help="actually write")
    s.add_argument("--from-sim", action="store_true", help="write the simulator's gains (refused without this)")
    s.set_defaults(fn=cmd_save)

    s = sub.add_parser("config", help="a report's config action: show the file change (--yes writes it)")
    s.add_argument("--file", required=True, help="e.g. swervedrive.json or modules/physicalproperties.json")
    s.add_argument("--path", required=True, help="dot-separated, e.g. conversionFactors.drive.diameter, or a JSON list")
    s.add_argument("--value", required=True, help="JSON (2.95, true, \"text\") or plain text")
    s.add_argument("--yes", action="store_true", help="write it (only with a person's OK)")
    s.set_defaults(fn=cmd_config)
    s = sub.add_parser("offsets", help="new absolute offsets from a straight-wheels capture")
    s.add_argument("run")
    s.add_argument("--yes", action="store_true")
    s.set_defaults(fn=cmd_offsets)

    s = sub.add_parser("diagnose", help="the troubleshooter")
    s.add_argument("symptom", nargs="?")
    s.add_argument("--all", action="store_true", help="every problem at once: what the robot's files show (needs --project)")
    s.add_argument("--log", help="with --all: also replay this match log (.wpilog) through the live checks")
    s.set_defaults(fn=cmd_diagnose)

    s = sub.add_parser("watch", help="print problems as the monitor spots them")
    s.add_argument("--seconds", type=float, default=30)
    s.set_defaults(fn=cmd_watch)

    s = sub.add_parser("motors", help="heat, stalls and failures for every watched motor")
    s.add_argument("--override", metavar="NAME", help="hold heat shutoffs at half current: a motor"
                   " name or ALL (stalls still cut out)")
    s.add_argument("--seconds", type=float, default=C.MAX_OVERRIDE_S,
                   help=f"override length, at most {C.MAX_OVERRIDE_S} s; 0 cancels")
    s.add_argument("--events", type=int, default=10, help="recent stage changes to show")
    s.set_defaults(fn=cmd_motors)

    for name, fn, help_ in (("practice", cmd_practice, "one run on the practice pod"),
                            ("rehearse", cmd_rehearse, "the full advice loop on the practice pod")):
        s = sub.add_parser(name, help=help_)
        s.add_argument("loop", choices=["steer", "drive"])
        s.add_argument("--surface", choices=["floor", "blocks"], default="floor")
        s.add_argument("--kp", type=float, default=0.01)
        s.add_argument("--ki", type=float, default=0.0)
        s.add_argument("--kd", type=float, default=0.0)
        s.add_argument("--izone", type=float, default=0.0)
        s.add_argument("--ramp", type=float, default=0.0)
        s.add_argument("--ks", type=float, default=0.0)
        s.add_argument("--kv", type=float, default=None, help="default: YAGSL's, 12 V over the free speed")
        s.add_argument("--motor", choices=["neo", "vortex"], default=None,
                       help="the pod's drive motor; default: the --project robot's, else neo")
        s.add_argument("--ka", type=float, default=0.0)
        s.add_argument("--vel-period", type=int, default=0)
        s.add_argument("--vel-depth", type=int, default=0)
        s.add_argument("--rounds", type=int, default=12)
        s.set_defaults(fn=fn)

    s = sub.add_parser("sim", help="enable or disable the simulated robot")
    s.add_argument("state", choices=["on", "off"])
    s.set_defaults(fn=cmd_sim)

    s = sub.add_parser("robot", help="build, test, simulate or deploy a robot with this repo's robot library"
                                     " (another checkout's robot: no file there changes)")
    s.add_argument("task", choices=list(GRADLE_TASKS))
    s.add_argument("--headless", action="store_true", help="sim: no simulator window")
    s.add_argument("--offline", action="store_true", help="only Gradle's cached libraries")
    s.add_argument("--replace", action="store_true", help="deploy: over settings or code Sloth Tune didn't put on the robot")
    s.add_argument("--ds", action="store_true", help="sim: open the simulator's Driver Station socket, for fakeds")
    s.set_defaults(fn=cmd_robot)

    from . import fakeds

    s = sub.add_parser("fakeds", help="play Driver Station to the simulator on this laptop (never a robot): "
                                      "--check drives each alliance and judges the stick directions")
    s.add_argument("--check", action="store_true", help="stick up, left stick right and right stick right on "
                   "each alliance: away from the driver, to the driver's right, clockwise")
    s.add_argument("--alliance", action="append", choices=sorted(fakeds.STATIONS),
                   help="blue (default) or red, or a station like red2; repeat for --check")
    en = s.add_mutually_exclusive_group()
    en.add_argument("--enable", dest="enable", action="store_true", default=None)
    en.add_argument("--disable", dest="enable", action="store_false")
    s.add_argument("--mode", choices=["teleop", "auto", "test"], default="teleop")
    s.add_argument("--axis", action="append", help="an Xbox axis and value, e.g. ly=-1 (stick up), rx=0.5; repeatable")
    s.add_argument("--seconds", type=float, default=1.0, help="how long to send it")
    s.set_defaults(fn=cmd_fakeds)

    s = sub.add_parser("netcheck", help="the robot and the internet (Claude, over a VPN) at the same time")
    s.add_argument("--adapter", help="the network adapter on the robot's Wi-Fi, if it can't be found")
    s.add_argument("--save", action="store_true", help="also save it to tools/slothtune/reports/, to send")
    s.set_defaults(fn=cmd_netcheck)
    s = sub.add_parser("versions", help="is each robot's software the newest for its year (vendor libraries, PhotonLib, the camera)")
    s.add_argument("--camera", help="the camera's PhotonVision version, if known (the page reads it from the robot)")
    s.set_defaults(fn=cmd_versions)
    s = sub.add_parser("installers", help="one zip of the season's offline installers and the robots' vendor libraries, "
                                          "for a laptop with no internet")
    s.add_argument("--year", help="the FRC year (default: the robots' own)")
    s.add_argument("--out", help="where to write the zip (default: Downloads)")
    s.add_argument("--list", action="store_true", help="only say what it would hold")
    s.set_defaults(fn=cmd_installers)
    s = sub.add_parser("dslog", help="what a Driver Station log recorded of the link: drops, packet loss, brownouts")
    s.add_argument("file", nargs="?", help="a .dslog file, or the FIRST Driver Station's *FIRST_DS*.wpilog (2027) "
                                           "(default: this laptop's newest session with a robot)")
    s.set_defaults(fn=cmd_dslog)
    s = sub.add_parser("setup", help="where to start and what to do next: each tool's checklist, or one part's")
    s.add_argument("--tab", help="one tool: bringup, config, motors, wiring, calibrate or controllers")
    s.add_argument("--part", help="one part that changed, e.g. module:frontleft, camera:front, field, gyro, wheels, "
                   "motor:'frontleft drive'")
    s.add_argument("--start", action="store_true", help="start (or start over) that part's checklist")
    s.add_argument("--live", action="store_true", help="also ask the robot (connects)")
    s.set_defaults(fn=cmd_setup)
    sub.add_parser("firstday", help="the first day back with the robots: what was found, and what is left").set_defaults(fn=cmd_firstday)
    s = sub.add_parser("brief", help="the rules an AI agent follows (the reference parts with --section or --all)")
    s.add_argument("--section", action="append", help="only the part(s) whose heading has this word, e.g. commands")
    s.add_argument("--all", action="store_true", help="the whole brief, reference parts too")
    s.set_defaults(fn=cmd_brief)

    s = sub.add_parser("uxreport", help="how the GUI was used, from its UX log: screens, clicks, back-and-forth, errors")
    s.add_argument("--day", help="YYYY-MM-DD (default today)")
    s.add_argument("--all", action="store_true", help="every day's log")
    s.set_defaults(fn=cmd_uxreport)

    s = sub.add_parser("sessionwatch", help="during a robot session: what changed since the last look (GUI, UX log, runs, tool errors)")
    s.add_argument("--port", type=int, default=1745, help="the running GUI's port")
    s.add_argument("--peek", action="store_true", help="don't mark what it showed as read")
    s.add_argument("--reset", action="store_true", help="start counting from now")
    s.set_defaults(fn=cmd_sessionwatch)

    from . import session
    session.add_parser(sub).set_defaults(fn=session.cmd_session)

    s = sub.add_parser("gui", help="open the GUI in a browser")
    s.add_argument("--port", type=int, default=1745)
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(fn=cmd_gui)
    return p


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    if "--json" in raw:
        # Bad input still answers with one JSON object, as --json promises.
        def json_error(message):
            print(json.dumps({"ok": False, "error": message, "code": "BAD_ARGS"}))
            raise SystemExit(2)
        parser.error = json_error
        for action in parser._actions:
            sub = getattr(action, "choices", None)
            if isinstance(sub, dict):
                for p in sub.values():
                    p.error = json_error
    args = parser.parse_args(argv)
    out = Out(args.json)
    try:
        return args.fn(args, out)
    except KeyboardInterrupt:
        return out.done(130)
    except CliError as e:
        return out.done(out.fail(str(e), code=e.code))
    except badfile.BadFile as e:   # decision 582
        can = badfile.fixes(e)
        how = (" Sloth Tune's page can fix it: " + " or ".join(f["say"][:1].lower() + f["say"][1:] for f in can) + ".") if can else ""
        return out.done(out.fail(f"{e}. The file: {e.path}.{how}", code="BAD_FILE", file=e.rel, line=e.line))
    except RuntimeError as e:
        if getattr(e, "code", None) != "READ_ONLY":
            raise
        return out.done(out.fail(str(e), code="READ_ONLY"))
    except Exception as e:  # noqa: BLE001 - --json promises one JSON object, whatever happened
        if not args.json:
            raise
        return out.done(out.fail(f"{type(e).__name__}: {e}", code="TOOL_ERROR"))
