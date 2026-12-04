"""Decision 211 (Stuart 12-04: "when we're running a robot session, be watching every 5-10 minutes for
the logs and how it's going, looking for issues, doing RCAs and coming up with fixes"): one compact
digest of everything new since the last look.

    py -3.12 tools/slothtune sessionwatch            what changed since the last look (then marks it read)
    py -3.12 tools/slothtune sessionwatch --peek     the same, without marking it read
    py -3.12 tools/slothtune sessionwatch --reset    start counting from now

It reads, all on this laptop:
- the running GUI (http://127.0.0.1:5806): connected, robot, mode, Where, a test running, live flags,
  the robot's own errors and warnings
- the UX log (uxlog/<date>.jsonl) since the last look: errors, refusals, slow answers, rage and dead
  clicks, back-and-forth, spaces while connected, screens and minutes, runs
- runs saved since the last look: test, where, outcome, score, and what stopped a stopped one
- the tool's own caught exceptions (uxlog/server-<date>.log) since the last look
Where it last looked is kept in uxlog/watch_state.json.
"""
import json
import os
import time
import urllib.request

from . import runs, uxreport

STATE = os.path.join(uxreport.DIR, "watch_state.json")


def _state():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _get(port, path, timeout=2.0):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001 - the GUI isn't running, or is busy: say so
        return {"_error": str(e)[:120]}


def _tail(path, offset):
    """The lines added to ``path`` past ``offset`` bytes, and the new offset."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return [], 0
    if size < offset:      # a new day's file, or one cleared: from the start
        offset = 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        fh.seek(offset)
        text = fh.read()
    return text.splitlines(), size


def gather(port=5806, mark=True, now=None):
    """The digest dict; ``mark`` remembers where this look ended."""
    now = now or time.time()
    st = _state()
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    out = {"at": now, "since": st.get("at")}

    # The GUI, live.
    s = _get(port, "/api/state")
    if "_error" in s:
        out["gui"] = {"running": False, "error": s["_error"]}
    else:
        lv = _get(port, "/api/live")
        rl = _get(port, "/api/robotlog")
        robot = s.get("robot") or {}
        out["gui"] = {"running": True, "connected": s.get("connected"), "target": s.get("target"), "project": s.get("project"),
                      "robot": robot.get("name"), "mode": (lv.get("live") or {}).get("mode") if isinstance(lv, dict) else None,
                      "where": (s.get("environment") or {}).get("active"), "test": s.get("test") or {},
                      "flags": [f.get("text") for f in (lv.get("flags") or [])] if isinstance(lv, dict) else [],
                      "robot_messages": [{"text": m.get("text") or m.get("message"), "count": m.get("count"), "level": m.get("level")}
                                         for m in (rl.get("messages") or [])][:15] if isinstance(rl, dict) else []}

    # The UX log since the last look.
    ux_path = os.path.join(uxreport.DIR, day + ".jsonl")
    off = st.get("ux", {}).get(day, 0)
    lines, ux_end = _tail(ux_path, off)
    events = []
    for line in lines:
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    out["ux"] = uxreport.report(events) if events else {"events": 0}

    # Runs saved since the last look.
    seen = set(st.get("runs") or [])
    new = []
    for r in runs.list_runs(limit=40):
        if r["file"] in seen:
            continue
        msg = ""
        if r.get("outcome") not in (None, "DONE"):
            try:
                with open(os.path.join(runs.RUNS, r["file"]), encoding="utf-8") as fh:
                    msg = (json.load(fh).get("message") or "")[:300]
            except (OSError, ValueError):
                pass
        new.append({"file": r["file"], "test": r.get("test"), "module": r.get("module"), "env": r.get("env"),
                    "outcome": r.get("outcome"), "score": r.get("score"), "summary": (r.get("summary") or "")[:200],
                    "stopped": msg, "robot": r.get("robot")})
    out["runs"] = list(reversed(new)) if st.get("runs") is not None else []   # the first look only marks
    out["runs_first_look"] = st.get("runs") is None

    # The tool's own caught exceptions.
    srv_path = os.path.join(uxreport.DIR, f"server-{day}.log")
    srv_lines, srv_end = _tail(srv_path, st.get("server", {}).get(day, 0))
    out["server_errors"] = [ln for ln in srv_lines if ln.strip()][-60:]

    if mark:
        os.makedirs(uxreport.DIR, exist_ok=True)
        with open(STATE, "w", encoding="utf-8") as fh:
            json.dump({"at": now, "ux": {day: ux_end}, "server": {day: srv_end},
                       "runs": sorted(seen | {r["file"] for r in runs.list_runs(limit=200)})}, fh)
    return out


def _clock(t):
    """Central time first, UTC after (Stuart's rule)."""
    if not t:
        return "never"
    loc = time.localtime(t)
    return time.strftime("%I:%M %p %Z", loc).lstrip("0") + time.strftime(" (%H:%M UTC)", time.gmtime(t))


def text(d):
    out = [f"Session watch at {_clock(d['at'])}; last look {_clock(d.get('since'))}."]
    g = d["gui"]
    if not g.get("running"):
        out.append(f"GUI: not answering on its port ({g.get('error')}).")
    else:
        t = g.get("test") or {}
        out.append(f"GUI: {g.get('project')} | {'connected to ' + str(g.get('target')) if g.get('connected') else 'NOT connected'}"
                   f" | robot code {g.get('robot') or '?'} | mode {g.get('mode') or '?'} | Where {g.get('where') or 'not set'}"
                   + (f" | running {t.get('test')} ({t.get('state')})" if t.get("running") else ""))
        if g.get("project") and g.get("robot") and g["project"].lower() != str(g["robot"]).lower():
            out.append(f"  ! the robot runs {g['robot']}'s code, the files open are {g['project']}'s")
        for f in g.get("flags") or []:
            out.append(f"  flag: {f}")
        for m in g.get("robot_messages") or []:
            out.append(f"  robot says ({m.get('level') or ''} x{m.get('count')}): {m.get('text')}")
    u = d["ux"]
    if u.get("events"):
        out.append(f"UX: {u['events']} events, {u['page_loads']} page load(s); minutes: "
                   + ", ".join(f"{k} {v}" for k, v in list(u["minutes_per_tab"].items())[:6]))
        for key, title in (("errors", "page error"), ("refused", "refused"), ("api_refused", "tool refused"),
                           ("api_slow", "slow"), ("rage_clicks", "rage click"), ("dead_clicks", "dead click"),
                           ("toasts", "toast"), ("robot_modes", "robot mode")):
            for x in u.get(key) or []:
                out.append(f"  {title} x{x['count']}: {x['what']}")
        for p in u.get("back_and_forth") or []:
            out.append(f"  back-and-forth x{p['count']}: {' <-> '.join(p['between'])}")
        for s in (u.get("screens") or []):
            out.append(f"  screen: {s['screen']}, window {s['window']}, scale {s['scale']}, {s['input']}")
        if u.get("spaces_while_connected"):
            out.append(f"  ! space pressed while connected x{u['spaces_while_connected']} (Driver Station e-stop)")
    else:
        out.append("UX: nothing new.")
    if d.get("runs_first_look"):
        out.append("Runs: first look, existing runs marked as seen.")
    elif d["runs"]:
        out.append(f"Runs: {len(d['runs'])} new")
        for r in d["runs"]:
            out.append(f"  {r['test']} {r.get('module') or ''} ({r.get('env')}): {r.get('outcome')}"
                       + (f", score {r['score']}" if r.get("score") is not None else "")
                       + (f" | {r['stopped']}" if r.get("stopped") else f" | {r['summary']}" if r.get("summary") else ""))
    else:
        out.append("Runs: none new.")
    if d["server_errors"]:
        out.append(f"Tool exceptions: {len(d['server_errors'])} new line(s)")
        out.extend("  " + ln for ln in d["server_errors"][-25:])
    return "\n".join(out)
