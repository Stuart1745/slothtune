"""Decision 310: After the match - what the robot's last matches say needs fixing, from its own logs.

Stuart 12-11: "plug slothtune into the robot and auto pull the logs from the previous match (and
previous several matches) to get a list of things that we may need to fix on the robots: issues that
arose from the logs, or issues that appear to be getting worse ... with the evidence it's looking at
and possible causes and solutions for each ... a debug and post match repair and diagnostic check on
the robot from empirical evidence."

1. **Pull.** With the robot on and disabled, sign in to the roboRIO as AdvantageScope does (SFTP as
   ``lvuser``, blank password) and copy the newest match logs this laptop doesn't have yet from where
   Sloth Tune's robot library writes them (AkLogging.java: a USB stick's ``/U/logs``, else the roboRIO
   2's SD card ``/home/lvuser/logs``). They keep the robot's times and go to ``runs/data/robotlogs/<robot>``.
   A USB stick or a folder on this laptop works the same, without the robot.
2. **Read each match** with what already reads one: :mod:`logsummary` (brownouts, the CAN bus,
   breakers, reboots, the motor guard, the robot's own swerve checks, long loops) and
   :mod:`buildquality` (wiring resistance, flickers, dropouts after hits, drag, heat); and, from this
   laptop's Driver Station logs (:mod:`dslog`), the session that ran at the same time (the link).
   Each read is kept, so a match is read once.
3. **Follow each trouble across the matches**: how often in each, and the trend - new in the last
   match, getting worse, every match, again, once, or gone lately. Each issue carries its evidence
   (match, time, what was seen, which file it came from), where on the robot to look (the wiring map),
   and its possible causes, the common ones first, each with its check and its fix.

What the logs can't show is said too: a clean report is never read as a clean robot.

Decision 339 (Stuart 12-18: "help detect brownouts and prevent brown outs"): every brownout and NEAR
miss (the bus under battery.NEAR_MISS_V without browning out, or most SPARKs warning of low voltage at
once) with when, how low, how long and why (:mod:`powerdips`: the motors pulling, the total current,
the battery in); the count per match and its trend; and per battery, so one that sags more than the
others is named as tired.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time

from . import autocompare as AC
from . import buildquality as BQ
from . import robotcontroller as CT
from . import diagnose
from . import dsjoin
from . import dslog
from . import logsummary as L
from . import battery as BATT
from . import otherlogs
from . import powerdips as PD
from . import tagcheck
from . import wiring as W
from . import wpilog
from .runs import DATA

READ_VERSION = 23                     # bump when a match's read changes shape: old reads are read again
ROBOT_DIRS = CT.ROBORIO.logs
CONSOLE = "/RealOutputs/Console"                 # what the robot code printed (AdvantageKit; activity.CONSOLE)
CACHE = os.path.join(DATA, "robotlogs")
READS = os.path.join(DATA, "postmatch_reads")
NEWEST = 5
MATCH_TYPES = {1: "Practice", 2: "Qual", 3: "Elim"}
LIKELY = {1: "common", 2: "less common", 3: "rare"}
FT = 3.28084                          # m/s to ft/s: people hear ft/s
# A jam (12-11, Stuart: "hard hits or jams or something that indicates acute damage"): a mechanism or
# steering motor powered (at least JAM_V) and drawing real current (JAM_A) but not turning (under
# JAM_RPM) for JAM_S or longer. Drive motors stall whenever the robot pushes, so they don't count.
JAM_V, JAM_A, JAM_RPM, JAM_S = 3.0, 20.0, 60.0, 0.3
AFTER_S = 5.0                         # what goes wrong this soon after a hit or jam may be its damage
AFTER_KINDS = ("dropout", "reboot", "breaker", "guard", "watch", "watch_group", "motor_flag", "busoff",
               "radio_lost", "log_cut")


# ---------------------------------------------------------------------------- pulling from the robot

def cache_dir(robot):
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", robot or "robot")
    return os.path.join(CACHE, safe)


def open_sftp(host, timeout=6.0):
    """SFTP to a roboRIO as ``lvuser`` (blank password), as AdvantageScope downloads its logs."""
    from . import utilities as UT

    s = UT.Ssh(host, timeout=timeout, user="lvuser")
    return s, s.client.open_sftp()


def remote_logs(sftp, dirs=ROBOT_DIRS):
    """The robot's ``.wpilog`` files, newest first: ``[{"dir", "name", "size", "mtime"}]``."""
    out = []
    for d in dirs:
        try:
            entries = sftp.listdir_attr(d)
        except (OSError, IOError):
            continue
        for e in entries:
            if wpilog.is_log(e.filename):
                out.append({"dir": d, "name": e.filename, "size": int(e.st_size or 0), "mtime": int(e.st_mtime or 0)})
    out.sort(key=lambda f: -f["mtime"])
    return out


def remote_revlogs(sftp, logs, dirs=ROBOT_DIRS):
    """REVLib's own logs written around the time of these match logs (decision 393), at most two a match."""
    every, out = [], []
    for d in dirs:
        try:
            every += [{"dir": d, "name": e.filename, "size": int(e.st_size or 0), "mtime": int(e.st_mtime or 0)}
                      for e in sftp.listdir_attr(d) if e.filename.lower().endswith(".revlog") and e.st_size]
        except (OSError, IOError):
            continue
    for f in logs:
        near = sorted((r for r in every if abs(r["mtime"] - f["mtime"]) <= otherlogs.WINDOW_S and r not in out),
                      key=lambda r: abs(r["mtime"] - f["mtime"]))
        out += near[:2]
    return out


def pull(host, dest, newest=NEWEST, opener=None, progress=None, c=None):
    """Copies the robot's newest ``newest`` logs that ``dest`` doesn't already hold (same name and
    size). ``progress(name, done, total)`` is told as it goes. The newest log may still be being
    written by the running robot code: it is copied as it is, and again next time if it has grown.
    ``c``: the controller to expect (robotcontroller.py); the robot's sign-in says which it is (decision 551)."""
    os.makedirs(dest, exist_ok=True)
    c = c or CT.ROBORIO
    if opener:
        ssh, sftp = opener(host)
    else:
        ssh, sftp, c = CT.connect(host, c)
    pulled, kept = [], []
    try:
        files = remote_logs(sftp, c.logs)
        if not files:
            return {"ok": True, "pulled": [], "kept": [], "found": 0, "message": "The robot has no match logs in "
                    + " or ".join(c.logs) + ". Is a USB stick in, or AdvantageKit logging on?"}
        for i, f in enumerate(files[:newest] + remote_revlogs(sftp, files[:newest], c.logs)):
            local = os.path.join(dest, f["name"])
            if os.path.exists(local) and os.path.getsize(local) == f["size"]:
                kept.append(f["name"])
                continue
            part = local + ".part"

            def cb(done, total, name=f["name"]):
                if progress:
                    progress(name, done, total)
            sftp.get(f"{f['dir']}/{f['name']}", part, callback=cb)
            os.replace(part, local)
            os.utime(local, (f["mtime"], f["mtime"]))   # the robot's time, so matches sort as they ran
            pulled.append({"name": f["name"], "size": f["size"], "growing": i == 0})
    finally:
        try:
            sftp.close()
        finally:
            ssh.close()
    return {"ok": True, "pulled": pulled, "kept": kept, "found": len(files),
            "message": (f"Copied {len(pulled)} new log{'s' if len(pulled) != 1 else ''} from the robot"
                        if pulled else "Nothing new on the robot") + (f"; {len(kept)} already here." if kept else ".")}


def local_logs(folder, newest=NEWEST):
    """A folder's newest ``.wpilog`` files, newest first."""
    if not folder or not os.path.isdir(folder):
        return []
    files = [os.path.join(folder, f) for f in os.listdir(folder) if wpilog.is_log(f)]
    return sorted(files, key=os.path.getmtime, reverse=True)[:newest]


# ---------------------------------------------------------------------------- reading one match

def _read_key(path, ds_files=(), ids=None):
    st = os.stat(path)
    raw = f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}|{READ_VERSION}|{otherlogs.key(path, ds_files)}|{sorted((ids or {}).items())}"
    return hashlib.sha1(raw.encode()).hexdigest()[:20]


def partly(reads):
    """For "Couldn't read": the logs damaged partway, and up to when each was read (decision 586)."""
    return [f"{m['name']} after {m.get('read_to') or 0:.0f} s (the file is damaged there; {m['unread']:.0%} of it comes after)"
            for m in reads if m.get("unread")]


def label(info, mtime):
    """'Qual 12' for a match the field ran, else the local time it ended."""
    try:
        kind, num = int(info.get("MatchType") or 0), int(info.get("MatchNumber") or 0)
    except (TypeError, ValueError):
        kind, num = 0, 0
    if kind in MATCH_TYPES and num:
        return f"{MATCH_TYPES[kind]} {num}"
    return time.strftime("%b %d, %I:%M %p", time.localtime(mtime)).replace(" 0", " ")


def read_match(path, wiring_map=None, cache=READS, ds_files=None):
    """One match log, read (or its kept read) with its other logs beside it (decision 393: REV's own, and
    the Driver Station's from ``ds_files``, None for this laptop's): its summary's events and findings,
    build quality's measurements, and when it ran."""
    ds_files = [f for f, _ in dslog.find_logs()] if ds_files is None else ds_files
    key = _read_key(path, ds_files, (wiring_map or {}).get("canIds"))
    kept = os.path.join(cache, key + ".json")
    if os.path.exists(kept):
        try:
            with open(kept, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            pass
    series = L.read(path)
    others = otherlogs.add_all(series, path, (wiring_map or {}).get("canIds"), ds_files)
    s = L.summarize(series, wiring_map)
    ports = (wiring_map or {}).get("pdhPorts") or {}
    mtime = os.path.getmtime(path)
    info = s.get("info") or {}
    out = {"name": os.path.basename(path), "path": path, "mtime": mtime, "label": label(info, mtime),
           "info": info, "fms": bool(info.get("FMSAttached")), "duration_s": s.get("duration_s"),
           "unread": series.unread, "read_to": max((v[-1][0] for v in series.values() if v), default=0),     # decision 586
           "simulated": s.get("simulated"), "battery": (s.get("battery") or {}).get("id"),
           "battery_fit": (s.get("battery") or {}).get("fit"),   # decision 421: for the battery history
           "battery_min": s.get("battery_min"), "loop_overruns": s.get("loop_overruns"),
           "others": others, "enabled_s": s.get("enabled_s") or 0, "looked": s.get("looked") or {},
           "events": [e for e in s.get("events") or [] if e.get("kind") != "gain"],
           "findings": s.get("findings") or [], "bq": BQ.read_log(series, os.path.basename(path), ports),
           # Decisions 320 and 321: the radio's answers and the robot's own alerts, counted.
           "faults": s.get("faults") or {}, "faults_logged": bool(s.get("faults_logged")),
           "radio_logged": bool(s.get("radio_logged")), "radio_answered": bool(s.get("radio_answered"))}
    # Decision 624: what the roboRIO's clock read as this log began and ended.
    out["clock"] = [round(series.clock0, 2), round(series.clock0 + float(s.get("duration_s") or 0), 2)]
    # Decision 477: what the robot code printed, read as the Driver Station's log is. Not the simulator's:
    # its console holds only what Java printed, and no controller or camera in it is real.
    out["told"] = None if s.get("simulated") else dslog.told_from_console(series.get(CONSOLE))
    out["acute"] = acute(series, out["events"], s.get("phases") or [])
    power(out, series, s.get("phases") or [])
    out["measures"] = measures(out)
    out["auto"] = AC.auto_track(series)
    from . import activity, pathends
    out["steps"] = activity.last_auto(series, s.get("phases") or [], float(s.get("duration_s") or 0))     # decision 568
    if out["steps"]:
        out["steps"]["stood"] = pathends.stood(series, out["steps"]["at"])                                # decision 569
    out["tags"] = tagcheck.read(series, time.localtime(mtime).tm_year)
    out["looked"] = dict(out["looked"], tag=out["tags"]["why"] or (None if out["tags"]["logged"] else "the tags the camera saw"))
    try:
        os.makedirs(cache, exist_ok=True)
        with open(kept, "w", encoding="utf-8") as fh:
            json.dump(out, fh, default=str)
    except OSError:
        pass
    return out


# ---------------------------------------------------------------------------- the battery history (421)

_LEDGER_LOCK = threading.Lock()     # two reports at once (recent and season) write one ledger file


def battery_key(name, mtime):
    """A match log's key in the battery history's ledger: its file name and time, as Runs > Summarize
    (server.api_logsummary) writes it, so a log read in both places is one measurement, not two."""
    return f"{os.path.basename(name)}:{int(mtime)}"


def feed_battery_history(reads, have=None, add=None):
    """Decision 421: each match's battery measurement (which battery was in, and its fit: how far it
    sags for each amp) into the battery history's ledger (runs.battery_ledger_add). Until now only
    Runs > Summarize wrote it, so batteries used in matches had no history unless someone opened each
    log by hand. A log already in the ledger is left alone; one with no battery picked or no fit (too
    little current drawn to measure) adds nothing; the simulator's battery isn't one. Returns how many
    were added. ``have`` and ``add`` stand in for the ledger in tests."""
    from . import runs

    n = 0
    with _LEDGER_LOCK:
        have = dict(runs.battery_ledger() if have is None else have)
        add = add or runs.battery_ledger_add
        for m in reads:
            if m.get("simulated") or not m.get("battery") or not m.get("battery_fit"):
                continue
            key = battery_key(m["name"], m["mtime"])
            if key in have:
                continue
            try:
                ok = add(key, time.strftime("%Y%m%d-%H%M%S", time.localtime(m["mtime"])), m["battery"],
                         m["battery_fit"], "match log " + m["name"])
            except OSError:
                break       # the ledger can't be written now: the report still stands, and the next one tries again
            if ok:
                have[key] = True
                n += 1
    return n


# ---------------------------------------------------------------------------- hits, jams and what followed

def hit_sizes(series):
    """Each hit build quality finds, with how much speed the robot lost in it (m/s)."""
    sp = [(t, v) for t, v, _ in BQ._speeds(series) if v is not None]
    out = []
    for t in BQ.hits(series):
        before = [v for ts, v in sp if t - BQ.HIT_WINDOW_S <= ts <= t]
        now = next((v for ts, v in sp if ts >= t), None)
        out.append((t, (max(before) - now) if before and now is not None else None))
    return out


def jams(series):
    """``[(start, seconds, peak amps, motor)]``: a mechanism or steering motor powered and pulling
    current but not turning."""
    out = []
    for m in L.motors_in(series):
        if BQ.role(m) == "drive":
            continue
        b = f"/RealOutputs/Motors/{m}/"
        rpm = series.get(b + "Rpm") or []
        volts, amps = BQ._At(series.get(b + "AppliedVolts")), BQ._At(series.get(b + "Amps"))
        if not rpm or not volts or not amps:
            continue
        start, peak = None, 0.0
        for t, r in list(rpm) + [(math.inf, None)]:
            v, a = (volts(t), amps(t)) if r is not None else (None, None)
            on = r is not None and v is not None and a is not None and abs(v) >= JAM_V and a >= JAM_A and abs(r) < JAM_RPM
            if on:
                start = t if start is None else start
                peak = max(peak, a)
            elif start is not None:
                end = t if t != math.inf else rpm[-1][0]
                if end - start >= JAM_S:
                    out.append((start, end - start, peak, m))
                start, peak = None, 0.0
    return sorted(out)


def acute(series, events, phases):
    """Each hard hit and jam in a match, with what went wrong in the AFTER_S seconds that followed:
    something that broke at that moment. ``suspect`` when anything did."""
    out = []

    def after(t):
        return [e for e in events if t < e["t"] <= t + AFTER_S and e.get("kind") in AFTER_KINDS]

    def parts(evs):
        got = []
        for e in evs:
            w = e.get("where") or {}
            got += w.get("devices") or []
            got += [w["module"]] if w.get("module") and w.get("module") != "Robot" else []
            got += w.get("modules") or []
        return list(dict.fromkeys(got))

    for t, drop in hit_sizes(series):
        evs = after(t)
        size = f"lost {drop * FT:.1f} ft/s in an instant" if drop else "a sudden stop"
        out.append({"t": t, "when": L._when(t, phases), "kind": "hit", "text": f"Hard hit: {size}, without the driver asking.",
                    "drop_fts": round(drop * FT, 1) if drop else None, "after": [f"{e['when']}: {e['text']}" for e in evs],
                    "parts": parts(evs), "suspect": bool(evs)})
    for t, dur, peak, m in jams(series):
        evs = after(t)
        what = "steering" if BQ.role(m) == "steer" else "motor"
        out.append({"t": t, "when": L._when(t, phases), "kind": "jam", "motor": m,
                    "text": f"{m} jammed: its {what} was powered, pulling {peak:.0f} A, but didn't turn, for {dur:.1f} s.",
                    "after": [f"{e['when']}: {e['text']}" for e in evs], "parts": [m] + [p for p in parts(evs) if p != m],
                    "suspect": bool(evs)})
    out.sort(key=lambda x: x["t"])
    return out


# ---------------------------------------------------------------------------- brownouts and near misses (339)

def power(m, series, ph):
    """Decision 339: a match's brownouts and near misses (:func:`powerdips.read`) kept on its read as
    ``power``; each brownout event's words carry its cause, each near miss becomes an event, and the SPARK
    warnings that were part of a dip are marked so they aren't counted again by themselves."""
    dips, _ = PD.read(series, m["events"], ph)
    m["power"] = [{k: d.get(k) for k in ("t", "when", "kind", "low_v", "dur_s", "source", "battery", "sparks", "text")}
                  | {"cause": {k: d["cause"][k] for k in ("total_a", "motors", "kinds")}} for d in dips]
    for d in dips:
        if d["kind"] == "brownout":
            e = next((e for e in m["events"] if e.get("kind") == "brownout" and abs(e["t"] - d["t"]) < 1e-6), None)
            if e:
                e["text"] = d["text"]
                continue
        m["events"].append({"t": d["t"], "when": d["when"], "level": "error" if d["kind"] == "brownout" else "warn",
                            "text": d["text"], "learn": "voltage_sag", "where": {}, "kind": d["kind"],
                            "value": d["low_v"]})
    for e in m["events"]:
        if e.get("kind") == "low_supply" and any(d["t"] - 0.3 <= e["t"] <= d["t"] + (d["dur_s"] or 0) + 0.3 for d in dips):
            e["in_dip"] = True
    m["events"].sort(key=lambda e: e["t"])


def by_battery(matches):
    """Per battery across the matches: ``{id: {"matches", "brownouts", "near_misses", "lowest", "labels"}}``.
    A dip counts for the battery in at that moment; a match for every battery in during it."""
    out = {}
    for m in matches:
        ids = {d.get("battery") for d in m.get("power") or [] if d.get("battery")} | ({m["battery"]} if m.get("battery") else set())
        for bid in ids:
            b = out.setdefault(bid, {"matches": 0, "brownouts": 0, "near_misses": 0, "lowest": None, "labels": []})
            b["matches"] += 1
            b["labels"].append(m["label"])
            low = m.get("battery_min")
            if isinstance(low, (int, float)) and math.isfinite(low) and low > 1 and ids == {bid}:
                b["lowest"] = low if b["lowest"] is None else min(b["lowest"], low)
        for d in m.get("power") or []:
            bid = d.get("battery") or m.get("battery")
            if bid in out:
                out[bid]["brownouts" if d["kind"] == "brownout" else "near_misses"] += 1
    return out


def _battery_line(bid, b):
    n = b["brownouts"] + b["near_misses"]
    return (f"Battery {bid}: {b['brownouts']} brownout{'s' if b['brownouts'] != 1 else ''} and {b['near_misses']} near "
            f"miss{'es' if b['near_misses'] != 1 else ''} in {b['matches']} match{'es' if b['matches'] != 1 else ''} "
            f"({n / b['matches']:.1f} a match)" + (f", lowest {b['lowest']:.1f} V" if b["lowest"] is not None else ""))


TIRED_RATIO = 2.0     # a battery with this many times the others' dips a match, and
TIRED_EXTRA = 1.0     # at least this many more a match, is tired
TIRED_LOWER_V = 0.5   # or one whose lowest voltage is this much under the others' lowest


def _power_issues(found, matches):
    """Decision 339: the brownout and near-miss issues get each battery's tally as evidence, and the causes
    the logs pointed at move up; a battery that sags more than the others is an issue of its own."""
    per = by_battery(matches)
    rows = sorted(per.items(), key=lambda kv: str(kv[0]))
    tally = {"match": "By battery", "file": "", "count": 1, "more": 0,
             "items": [{"text": _battery_line(bid, b), "source": "the match logs, with the battery picked for each"}
                       for bid, b in rows]}
    for x in found:
        if x["kind"] not in ("brownout", "near_miss"):
            continue
        if len(rows) >= 1:
            x["evidence"].append(dict(tally))
        seen = set()
        for i, m in enumerate(matches):
            if x["counts"][i]:
                seen |= {k for d in m.get("power") or [] if d["kind"] == x["kind"] for k in d["cause"]["kinds"]}
        x["causes"] = _causes_seen(x["causes"], seen)
    n = len(matches)
    for bid, b in rows:
        others = [o for k, o in per.items() if k != bid and o["matches"]]
        if not others or bid == BATT.BORROWED:
            continue
        rate = (b["brownouts"] + b["near_misses"]) / b["matches"]
        orate = sum(o["brownouts"] + o["near_misses"] for o in others) / sum(o["matches"] for o in others)
        olow = [o["lowest"] for o in others if o["lowest"] is not None]
        more = rate >= TIRED_EXTRA + orate and rate >= TIRED_RATIO * orate
        lower = b["lowest"] is not None and olow and b["lowest"] <= min(olow) - TIRED_LOWER_V
        if not (more or lower):
            continue
        counts = [sum(1 for d in m.get("power") or [] if (d.get("battery") or m.get("battery")) == bid)
                  if bid in ({m.get("battery")} | {d.get("battery") for d in m.get("power") or []}) else 0 for m in matches]
        used = [m.get("battery") == bid or any(d.get("battery") == bid for d in m.get("power") or []) for m in matches]
        word, sentence = match_trend(counts, matches, could=used) if any(counts) else ("once", f"In {b['matches']} of {n} matches.")
        cat = CATALOG["tired_battery"]
        why = (f"{rate:.1f} brownouts and near misses a match against {orate:.1f} for the other batteries" if more else
               f"lowest {b['lowest']:.1f} V against {min(olow):.1f} V at worst for the others")
        found.append({"key": f"tired_battery:{bid}", "kind": "tired_battery", "level": cat["level"],
                      "title": f"Battery {bid} sags more than the others", "what": f"{cat['what']} Here: {why}.",
                      "counts": counts, "could": used, "trend": word or "once", "trend_text": sentence, "worst": None,
                      "evidence": [dict(tally)], "where": [f"Battery {bid}: its lugs, its leads and its SB50, then the battery."],
                      "causes": list(cat["causes"]), "learn": list(cat["learn"]), "symptom": cat["symptom"],
                      "check": cat["check"], "from": "logs"})


def _causes_seen(causes, seen):
    """Causes the logs pointed at (their ``seen_as`` kinds) say so; one the logs saw is common here,
    whatever it is in general. The order stays the catalog's: common first, and within them the battery,
    the main power path, the drive, then a mechanism."""
    out = []
    for c in causes:
        c = dict(c)
        if seen & set(c.get("seen_as") or ()):
            c["likely"] = "common"
            c["check"] = "Seen in these logs. " + c["check"]
            c["seen"] = True
        out.append(c)
    order = {"common": 0, "less common": 1, "rare": 2}
    return sorted(out, key=lambda c: order.get(c["likely"], 1))


# ---------------------------------------------------------------------------- numbers, match by match

def measures(m):
    """The numbers followed from match to match: the robot's (battery, CAN, loops, hits, jams) and
    each motor's (its wiring's resistance, how much harder it works than its siblings, its peak heat)."""
    bq = m.get("bq") or {}
    can = bq.get("can") or {}
    mins, errs = can.get("on_min") or 0, can.get("on_errors") or 0         # around the driving (decision 627)
    ac = m.get("acute") or []
    out = {"battery_min": m.get("battery_min"), "can_per_min": round(errs / mins, 2) if mins > 0.2 else None,
           "overruns": m.get("loop_overruns"), "hits": sum(1 for a in ac if a["kind"] == "hit"),
           "jams": sum(1 for a in ac if a["kind"] == "jam"),
           "near_misses": sum(1 for d in m.get("power") or [] if d["kind"] == "near_miss")}
    for mot, f in (bq.get("feeds") or {}).items():
        if f.get("feed_r") is not None:
            out[f"feed|{mot}"] = round(f["feed_r"] * 1000, 1)
    for mot, d in (bq.get("drag") or {}).items():
        if d and d[0] is not None:
            out[f"drag|{mot}"] = round(d[0], 2)
    for mot, c in (bq.get("temps") or {}).items():
        if c is not None:
            out[f"temp|{mot}"] = round(c, 1)
    return out


# key: (label, unit, worse when "higher" or "lower" or None, absolute step, relative step, lesson)
MEASURES = {"battery_min": ("Lowest battery voltage", "V", "lower", 0.3, 0.0, "voltage_sag"),
            "can_per_min": ("CAN errors a minute", "/min", "higher", 2.0, 0.3, "can_bus"),
            "overruns": ("Long robot loops", "", "higher", 5.0, 0.5, "zero_order_hold"),
            "hits": ("Hard hits", "", None, 0, 0, "build_quality"),
            "jams": ("Jams", "", "higher", 0.5, 0.0, "build_quality"),
            "near_misses": (f"Near brownouts (under {BATT.NEAR_MISS_V:.1f} V)", "", "higher", 0.5, 0.0, "voltage_sag"),
            "feed": ("{m}: wiring resistance", "mΩ", "higher", 5.0, 0.25, "wire_loss"),
            "drag": ("{m}: current against its siblings", "×", "higher", 0.15, 0.0, "build_quality"),
            "temp": ("{m}: hottest", "°C", "higher", 8.0, 0.0, "heat_estimate")}


def direction(values, worse_when, step, rel):
    """``worse``, ``better`` or ``steady``: the newest value against the middle of the ones before
    it; None with fewer than 3 values or no right way."""
    vals = [v for v in values if v is not None]
    if worse_when is None or len(vals) < 3 or values[-1] is None:
        return None
    before = sorted(vals[:-1])
    mid = before[len(before) // 2]
    tol = max(step, rel * abs(mid))
    d = values[-1] - mid
    if abs(d) <= tol:
        return "steady"
    up = d > 0
    return "worse" if (up == (worse_when == "higher")) else "better"


def trends(reads):
    """Every number followed across the matches (oldest first), each with its direction. The robot's
    own rows always; a motor's only when it moved (worse or better)."""
    keys = []
    for r in reads:
        keys += [k for k in (r.get("measures") or {}) if k not in keys]
    rows = []
    for k in keys:
        kind, _, mot = k.partition("|")
        lab, unit, worse_when, step, rel, learn = MEASURES.get(kind, (k, "", None, 0, 0, None))
        vals = [(r.get("measures") or {}).get(k) for r in reads]
        if all(v is None for v in vals):
            continue
        d = direction(vals, worse_when, step, rel)
        if mot and d not in ("worse", "better"):
            continue
        rows.append({"key": k, "label": lab.format(m=mot), "unit": unit, "values": vals, "dir": d, "learn": learn,
                     "motor": mot or None})
    order = {"worse": 0, "better": 1, "steady": 2, None: 3}
    rows.sort(key=lambda x: (order[x["dir"]], x["motor"] is not None))
    return rows


_DS_NAME = re.compile(r"(\d{4})_(\d\d)_(\d\d) (\d\d)_(\d\d)_(\d\d)")


_FIRST_DS_READ = {}      # {(path, mtime, size): summary or None}: each log is read once, however many matches


def _first_ds_for(match, files):
    """The FIRST Driver Station's (2027) session that ran with a match, or None. Its file is written until
    the session ends, so it ran from its length before its last write; the one that overlaps the match most."""
    end = match["mtime"]
    start = end - float(match.get("duration_s") or 0)
    best = None
    for f in files:
        try:
            st = os.stat(f)
        except OSError:
            continue
        if st.st_mtime < start:
            continue        # it ended before the match began
        key = (f, st.st_mtime, st.st_size)
        if key not in _FIRST_DS_READ:
            try:
                _FIRST_DS_READ[key] = dslog.first_ds_file_summary(f)
            except Exception:  # noqa: BLE001 - a damaged Driver Station log is just not evidence
                _FIRST_DS_READ[key] = None
        s = _FIRST_DS_READ[key]
        if not s or not s["heard_s"]:
            continue
        overlap = min(end, st.st_mtime) - max(start, st.st_mtime - s["duration_s"])
        if overlap > 0 and (best is None or overlap > best[0]):
            best = (overlap, s)
    return best[1] if best else None


def ds_session_for(match, sessions):
    """The Driver Station session that ran with this match: its start (from its name, local time)
    inside the match log's span, or up to 10 minutes before it. ``sessions``: dslog.find_logs()."""
    end = match["mtime"]
    start = end - float(match.get("duration_s") or 0) - 600
    best = None
    first = [f for f, _ in sessions if wpilog.is_log(f)]
    if first:
        got = _first_ds_for(match, first)
        if got:
            return got
    for dsl, _ in sessions:
        m = _DS_NAME.search(os.path.basename(dsl))
        if not m:
            continue
        t0 = time.mktime(tuple(int(x) for x in m.groups()) + (0, 0, -1))
        if start <= t0 <= end and (best is None or t0 > best[0]):
            best = (t0, dsl)
    if not best:
        return None
    try:
        # Decision 623: back over a lost link, which the match log ran on through, and on to the robot code's
        # next start, which began another match log.
        begun = dsjoin.head(best[1], links_only=True)
        log, events = dsjoin.read(begun, whole=False)
    except Exception:  # noqa: BLE001 - a damaged Driver Station log is just not evidence
        return None
    if not any(log["connected"]):
        return None
    return dslog.summary(log, events, os.path.basename(begun)[:-6])


_DS_SUMMARY = {}         # {dsjoin.stamp: summary or None}: a session is read once
_DS_TEAM = {}            # {dsjoin.stamp: the team its messages name}: from the small messages file
DS_LOOK = 40             # how many of the newest sessions the fallback looks through for this robot's


def _ds_counts(d):
    """Whether a Driver Station session stands for a match: it heard the robot, or (decision 486) the roboRIO
    answered for longer than a start takes and the robot code never reported. A crash loop's sessions are
    not rows of their own: in the real ones the Driver Station began a new 15 s log each time the code
    started, fourteen in a row."""
    return bool(d and (d.get("heard_s") or d.get("no_code")))


def _ds_summaries(sessions, team=None):
    """``(start, summary)`` for each of these Driver Station sessions (dslog.find_logs(), newest first), one
    at a time, each read once and kept; one that can't be read, or has no start time in its name, is left
    out. With a ``team``, a session whose messages name another robot is left out by its small messages
    file alone: its log (a record every 20 ms) is never opened."""
    for dsl, dse in sessions:
        m = _DS_NAME.search(os.path.basename(dsl))
        if not m:
            continue
        try:
            if dsjoin.before(dsl):
                continue                    # decision 623: part of the one before it
            key = dsjoin.stamp(dsl)
            if key not in _DS_SUMMARY:
                if key not in _DS_TEAM:
                    events = []
                    if dse:
                        with open(dse, "rb") as fh:
                            events = dslog.read_dsevents(fh.read())
                    _DS_TEAM[key] = dslog._team(events)
                if team and _DS_TEAM[key] not in (None, team):
                    continue
                log, events = dsjoin.read(dsl)
                read = dslog.summary(log, events, os.path.basename(dsl)[:-6])
                _DS_SUMMARY[key] = read if _ds_counts(read) else None
            got = _DS_SUMMARY[key]
        except Exception:  # noqa: BLE001 - a damaged Driver Station log is just not evidence
            continue
        if got:
            yield time.mktime(tuple(int(x) for x in m.groups()) + (0, 0, -1)), got


def ds_paths(team=None, newest=NEWEST):
    """Decision 473: the Driver Station sessions :func:`ds_only` reads for this robot, oldest first, as
    ``[(name, label, .dslog path, .dsevents path or None)]``: the same sessions by the same rule, so the
    timeline's list is After the match's list."""
    out = []
    for dsl, dse in dslog.find_logs()[:DS_LOOK]:
        if len(out) >= newest:
            break
        for start, d in _ds_summaries([(dsl, dse)], team):
            if _ds_counts(d) and not (team and d.get("team") != team):
                out.append((d["name"], label({}, start + float(d.get("duration_s") or 0)), dsl, dse))
    out.reverse()
    return out


def _none_in(words, could, of, noun, why="couldn't show it"):
    """A "clean" line that says how many logs it is true of (decision 598): the ``could`` that would have
    shown the trouble, and how many of the ``of`` would not."""
    return (f"{words} in {could} {noun if could == 1 else plural(noun)}"
            + (f" ({of - could} more {why})" if of > could else ""))


def ds_only(team=None, newest=NEWEST, summaries=None, noun="session", wiring_map=None):
    """Decision 459: After the match for a robot with no match logs on this laptop, from the Driver
    Station's own sessions. The newest ``newest`` sessions that heard a robot (or, decision 486, heard its
    roboRIO and never its code: :func:`_ds_counts`) stand in for the matches;
    with a ``team``, only that robot's (a session that doesn't say which robot it was is left out and
    counted). The report has :func:`report`'s shape with ``ds_only`` true. None when no session qualifies.
    ``summaries`` (tests): ``[(start, dslog.summary)]``, newest first. ``wiring_map``: the robot's map, for
    where along the CAN cable to look (decision 494)."""
    if summaries is None:
        summaries = _ds_summaries(dslog.find_logs()[:DS_LOOK], team)
    rows, unnamed = [], 0
    for start, d in summaries:
        if len(rows) >= newest:
            break                       # the rest are never read
        if not _ds_counts(d):
            continue
        if team and d.get("team") != team:
            unnamed += d.get("team") is None
            continue
        rows.append((start, d))
    if not rows:
        return None
    rows.reverse()                      # oldest first, as the matches are
    reads = []
    for start, d in rows:
        end = start + float(d.get("duration_s") or 0)
        reads.append({"name": d["name"], "label": label({}, end), "mtime": end, "fms": None, "simulated": False,
                      "duration_s": d.get("duration_s"), "enabled_s": d.get("enabled_s"), "battery": None,
                      "battery_min": d.get("min_volts"), "events": []})
    ds = [d for _, d in rows]
    found = issues(reads, ds, wiring_map, noun)
    kinds = {x["kind"] for x in found}
    k = len(reads)
    # Decision 598: a line counts only the sessions that could have shown it. What happens "while enabled"
    # needs one that was enabled, and what the robot code said needs the session's messages file.
    on = {i for i, d in enumerate(ds) if (d.get("enabled_s") or 0) > 0}
    heard = {i for i, d in enumerate(ds) if d.get("said", True)}
    judged = {i for i, d in enumerate(ds) if d.get("judged") == "enabled"}
    needs = {"can_busy": {i for i in judged if ds[i].get("can_typical_pct") is not None},
             "cpu_full": {i for i in judged if ds[i].get("cpu_p95_pct") is not None}, "ds_stall": on, "log_cut": on, "comms_stop": on & heard, "code_crash": heard, "library_loop": heard, "rio_storage": heard}
    clean = [_none_in(words, len(needs.get(kind, reads)), k, noun)
             for kind, words in (("ds_drop", "The Driver Station's link: no drops"),
                                             ("ds_stall", "The robot program freezing while enabled: none"),
                                             ("brownout", "Brownouts: none"),
                                             ("can_busy", f"The CAN bus mostly over {dslog.CAN_BUSY_PCT}% busy while driving: no"),
                                             ("cpu_full", "The roboRIO's CPU full while driving: no"),
                                             ("code_crash", "The robot code crashing: no sign of it"),
                                             ("log_cut", "The roboRIO restarting while enabled: none"),
                                             ("no_code", "The robot code failing to start: no sign of it"),
                                             ("library_loop", "Sloth Tune's own library taking over half of the "
                                                              "robot's loop: it didn't say so"),
                                             ("comms_stop", "The roboRIO losing the Driver Station while enabled: never"),
                                             ("estop", "Emergency stops: none"),
                                             ("rio_storage", "The roboRIO's storage running out: no sign of it"))
             if kind not in kinds and needs.get(kind, reads)]
    if "ds_stall" not in kinds and any(dslog.test_stall_words(d.get("stalls")) for d in ds):
        clean = [c.replace("freezing while enabled: none", "freezing while enabled: only as Sloth Tune's own tests "
                           "started and ended, which is expected") for c in clean]
    no_log = any((d.get("rio") or {}).get("no_log_kept") for d in ds)
    cant = ["Motors, currents, the CAN bus's errors, commands, vision and the robot's own checks: a Driver Station log has "
            "none of them, only what the robot code said in words. They are in the robot's own match log"
            + (", and this robot said it keeps none: put a FAT32 USB stick in the roboRIO."
               if no_log else ": connect to the robot and press Pull now.")]
    if unnamed:
        cant.append(f"{unnamed} Driver Station {'session doesn' if unnamed == 1 else 'sessions don'}'t say which robot "
                    "it was (a USB cable gives no team address): not used.")
    cant.append("What only eyes and hands find: a loose bolt with no electrical sign, worn tread, a bent or cracked "
                "part, a frayed belt. The Post-flight list's checks are still a person's.")
    matches = [{"name": m["name"], "label": m["label"], "mtime": m["mtime"], "fms": None, "simulated": False,
                "duration_s": m["duration_s"], "enabled_s": m["enabled_s"], "battery": None, "battery_min": m["battery_min"],
                "events": 0, "ds": m["name"]} for m in reads]
    return {"ok": True, "ds_only": True, "matches": matches, "issues": found, "clean": clean, "cant_see": cant, "used": [],
            "unreadable": [], "enabled_s": sum(m["enabled_s"] or 0 for m in reads), "trends": [], "acute": [], "faults": [],
            "faults_logged": False}


# ---------------------------------------------------------------------------- what each trouble means

# Decision 476: dslog.told_findings' kinds as After the match's. A controller Sloth Tune's motor check
# said dropped off the bus is the match log's own dropout. A missing controller button is left out: it
# is how the Driver Station was set up that day, not something to repair on the robot.
TOLD_KINDS = {"crash": "code_crash", "code_restart": "code_crash", "rio_restart": "log_cut", "can_gone": "dropout", "spark_config": "spark_config", "spark_quiet": "spark_quiet",
              "spark_kind": "spark_kind", "gyro_config": "gyro_config", "gyro_reboot": "gyro_reboot", "camera_gone": "camera_gone",
              "camera_name": "camera_name", "camera_version": "camera_version", "rio_rail": "rio_rail",
              "ds_slow": "ds_laptop", "comms_timeout": "comms_stop", "estop": "estop",
              "library_loop": "library_loop", "late_loops": "late_loops", "rebooted": "reboot"}
# What a match log shows for itself: the Driver Station's word for the same thing is then not counted again.
# Decision 623: and that it stopped with the robot enabled, which is what a restart of the roboRIO leaves in it.
TOLD_OWN = ("dropout", "comms_stop", "estop", "reboot", "log_cut")      # decision 490: a match log's motor rows count reboots
# Decision 485: REVLib saying a controller's reports stopped coming is the match log's own dropout, seen from
# the code's side: a match whose log shows the dropout doesn't count it again.
TOLD_SAME = {"spark_quiet": "dropout"}


def _c(likely, cause, check, fix, seen_as=()):
    """A possible cause. ``seen_as``: the :func:`powerdips.cause` kinds that point at it, so a cause the
    logs show moves up (decision 339)."""
    out = {"likely": likely, "cause": cause, "check": check, "fix": fix}
    if seen_as:
        out["seen_as"] = list(seen_as)
    return out


CATALOG = {
    "tag": {
        "title": "A tag isn't where the field layout says", "level": "warn",
        "what": "The robot works out where it is from where the layout says each tag is, so near this one its position is off by about as much.",
        "causes": [
            _c("common", "The tag was hung off its mark, or was knocked during a match", "Look at it from outside the field, next to its "
               "twin on the other side: height, tilt, a loose corner.", "Tell the field staff (the FTA): only they may touch the field. "
               "Until it is fixed, survey the tags (Calibrate: Field tags) so the robot uses where it really is."),
            _c("less common", "This event uses the other tag layout (2026: welded or AndyMark)", "Several tags on one structure off the "
               "same way by an inch or so. Ask the event which field it is.", "Load that layout in the robot code."),
            _c("less common", "The camera's lens calibration is off, which bends where tags near the picture's edge seem to be",
               "Is it off on other fields too, or after the camera was refocused or changed resolution?",
               "Calibrate the lens again (Calibrate: Camera lens)."),
        ],
        "learn": ["field_survey", "vision_pose"],
    },
    "brownout": {
        "title": "Brownouts: the battery sagged so far the roboRIO cut the motors", "level": "bad",
        "what": "The battery's voltage fell so low that the roboRIO turned the motors off to keep itself running. "
                "The robot goes limp for a moment, often while pushing or accelerating.",
        "causes": [
            _c("common", "A tired or part-charged battery", "Which battery was in, and "
               "its history on the Battery screen. Test it on the Battery Beak.", "Charge it fully and let it rest; "
               "retire a battery whose resistance keeps climbing."),
            _c("common", "Too much current at once: the drive and mechanisms all pulling hard together",
               "When it happened: pushing, or accelerating hard? The drive's current limits in the code.",
               "Lower the drive motors' current limits; don't start every mechanism at the same moment.",
               ("drive_accel", "drive_stall", "drive_hard", "hit", "mech")),
            _c("less common", "A loose or high-resistance main power path: the battery leads, the SB50, the main "
               "breaker, the PDH's input", "Tug each with the robot off; look for discolored or hot parts. Build quality "
               "measures the main path across batteries.", "Tighten the lugs, re-crimp the SB50."),
            _c("less common", "A mechanism stalled: held against a hard stop or jammed, pulling its full current",
               "The evidence names it (stalled: amps but not turning).", "Stop it short of the hard stop, free the jam, "
               "lower its current limit.", ("mech_stall",)),
            _c("rare", "A short, or a damaged wire drawing current", "Look along the wiring for pinched, rubbed or "
               "melted insulation.", "Replace the wire; protect it where it rubs.")],
        "learn": ["voltage_sag", "battery", "current_limit", "power_path"]},
    # Decision 339: the same sag stopping short of a brownout. Fixes common first: the battery, the main
    # power path, the drive's current, then a mechanism stalling.
    "near_miss": {
        "title": f"Near brownouts: the battery dipped under {BATT.NEAR_MISS_V:.1f} V", "level": "warn",
        "what": f"The bus voltage fell under {BATT.NEAR_MISS_V:.1f} V without browning out (the roboRIO cuts the motors "
                f"at {BATT.BROWNOUT_V:g} V), or most SPARKs warned of low voltage at once. Nothing stopped yet, but a "
                "harder push or a more tired battery turns this into a brownout. Each one below says why: which "
                "motors pulled the current, the total, and which battery was in.",
        "causes": [
            _c("common", "A part-charged or tired battery", "Which battery was in (By battery, below): does one dip more "
               "than the others? Was it fresh before the match (the Checklist, Pre-flight)?", "Charge it fully and let it "
               "rest before a match, or swap it for a fresh one; take a battery that dips more than the others out of "
               "matches."),
            _c("common", "The main power path: the SB50 connector, the battery lugs, the main breaker's bolts, the PDH's "
               "input", "Robot off: tug the SB50 and each lug; after a match, feel for a warm joint and look for "
               "discolored metal. Build quality measures the path across batteries.", "Tighten the lugs and breaker "
               "bolts; re-crimp or replace a worn SB50."),
            _c("common", "The drive pulling too much at once: accelerating hard, or pushing with the wheels stalled",
               "The evidence says when: \"the drive accelerating hard\" or \"the drive stalled, pushing\". The drive "
               "motors' current limit in the code, and how fast the stick ramps.", "Lower the drive motors' current "
               "limit, or ramp the acceleration (a slew rate on the stick); ease off when pinned against a robot.",
               ("drive_accel", "drive_stall", "drive_hard", "hit")),
            _c("less common", "A mechanism stalling: held against a hard stop or jammed, pulling its full current",
               "The evidence names it (stalled: amps but not turning).", "Stop it short of the hard stop, free the jam, "
               "lower its current limit.", ("mech_stall",))],
        "learn": ["voltage_sag", "battery", "power_path", "current_limit"]},
    "low_supply": {
        "title": "Warned of low voltage by itself", "level": "warn",
        "what": "A SPARK warned that its input voltage fell low (its brownout warning) while the rest of the robot "
                "didn't: the trouble is between the PDH and that controller.",
        "causes": [
            _c("common", "A loose or high-resistance power connection to this controller: its Powerpole, lever nut or "
               "PDH port screw", "Robot off: tug its power wires at both ends.", "Re-seat and tighten; re-crimp a "
               "connector that pulls out."),
            _c("less common", "Wire too thin or too long for its current", "The wire's gauge and length to that "
               "controller.", "Use 12 AWG for a 40 A port; keep it short."),
            _c("rare", "A failing controller", "Swap it with a spare: does the warning follow it?", "Replace it.")],
        "learn": ["power_path", "crimp_powerpole", "pdh"]},
    "tired_battery": {
        "title": "Tired battery", "level": "warn",
        "what": "This battery's matches had more brownouts and near misses than the other batteries', or sagged lower: "
                "it holds less than they do.",
        "causes": [
            _c("common", "The battery is worn: its resistance has grown", "Its sag on the Battery screen (How each "
               "battery is doing); a battery tester.", "Practice only, or retire it."),
            _c("less common", "It went into matches part-charged", "Whether the Checklist said FRESH before those matches.",
               "Charge it fully and let it rest; check it is fresh before a match."),
            _c("less common", "Its own leads or SB50 are worn (they go with the battery)", "Its lugs and SB50: tight, "
               "clean, not discolored.", "Tighten or replace its leads and connector.")],
        "learn": ["battery", "battery_charging", "voltage_sag"]},
    "busoff": {
        "title": "The CAN bus shut itself down (bus-off)", "level": "bad",
        "what": "The roboRIO saw so many CAN errors that it switched its CAN bus off: every CAN controller stopped "
                "getting commands until it came back.",
        "causes": [
            _c("common", "A loose or broken CAN wire or connector somewhere on the chain", "With the robot on and "
               "disabled, gently tug each CAN connection while watching the Wiring tab for devices dropping.",
               "Re-seat or re-crimp the connector, and strain-relieve the wire so it can't pull."),
            _c("common", "Termination missing or doubled", "With the robot off, measure between CAN high and CAN low: "
               "about 60 ohms means one 120-ohm terminator at each end.", "One terminator at each end only: the roboRIO "
               "is one end; the PDH's termination switch the other."),
            _c("less common", "CAN high and low swapped at one device, or a wire rubbed through", "Follow the yellow "
               "and green wires from the roboRIO along the chain.", "Fix the swapped or damaged section."),
            _c("rare", "A failing device flooding the bus", "Unplug devices from the end of the chain one at a time "
               "until the errors stop.", "Replace that device.")],
        "learn": ["can_termination", "can_bus", "crimp_molex_sl"]},
    "can_errors": {
        "title": "CAN errors", "level": "warn",
        "what": "Messages on the CAN bus arrived damaged. A few are normal; runs of them mean a connection that is "
                "about to fail.",
        "causes": [
            _c("common", "A CAN connector that moves: loose, or without strain relief", "Build quality says whether "
               "the errors come with motion. Tug-test each CAN connection with the robot on.",
               "Re-seat or re-crimp, and tie the wire down near each connector."),
            _c("less common", "Termination wrong", "Measure about 60 ohms between CAN high and low with the robot off.",
               "One terminator at each end."),
            _c("rare", "Electrical noise: CAN wires run alongside motor power wires", "Where the CAN wires run.",
               "Twist the CAN pair; route it away from motor wires.")],
        "learn": ["can_bus", "can_termination", "build_quality"]},
    "dropout": {
        "title": "Off the CAN bus", "level": "bad",
        "what": "These controllers stopped answering on the CAN bus: while they were gone, their motors did "
                "nothing the code asked.",
        "causes": [
            _c("common", "The CAN connection into the first of them: when several drop together, the plug before the "
               "first one in the chain", "Where to look (below) names it, from the wiring map. Tug it with the robot on.",
               "Re-seat or re-crimp it; strain-relieve it."),
            _c("common", "The controller lost power (a reboot at the same moment says so)", "Its power wires and PDH "
               "port (below).", "Fix the power connection: see its reboot."),
            _c("less common", "A wire that pulls when the robot is hit or a mechanism moves", "Build quality: dropouts "
               "within a second of a hit.", "Strain relief and cable management at that device."),
            _c("rare", "A failing controller", "Swap it with a spare; does the trouble follow the controller?",
               "Replace it.")],
        "learn": ["can_bus", "power_path", "build_quality"]},
    "reboot": {
        "title": "Lost power and rebooted", "level": "bad",
        "what": "The controller's power was cut for an instant and it restarted: its motor stopped until it was back. "
                "Its own encoder then started again from zero: a steering controller leaves its pod pointing the wrong way, "
                "a drive one makes the robot's place on the field jump, and an arm or elevator needs homing again.",
        "causes": [
            _c("common", "A loose power connection: its Powerpole, a lever nut, or its PDH port's screw", "With the "
               "robot off, tug each power wire to this controller, at both ends.", "Re-seat and tighten; re-crimp a "
               "connector that pulls out."),
            _c("common", "A bad crimp on its power wire", "Look at the crimp: is the wire's insulation inside the "
               "contact, or strands outside it?", "Re-crimp with the right tool."),
            _c("less common", "The whole robot browned out at the same moment", "A brownout at the same time in the "
               "same match.", "Fix the brownout first."),
            _c("rare", "A failing controller, or a damaged wire", "Swap it with a spare.", "Replace it.")],
        "learn": ["power_path", "crimp_powerpole", "pdh"]},
    "breaker": {
        "title": "A breaker tripped", "level": "bad",
        "what": "A PDH port's breaker opened: everything on that port lost power until the breaker cooled and reset.",
        "causes": [
            _c("common", "The mechanism stalled or bound: pushing, jammed, or held against a hard stop", "When it "
               "happened, and whether the mechanism moves freely by hand.", "Free the binding; stop holding against "
               "a hard stop."),
            _c("common", "Its current limit is higher than its breaker allows for long", "The motor's current limit in "
               "the code against the breaker's size.", "Lower the current limit."),
            _c("less common", "A smaller breaker than the motor's wiring calls for", "The breaker in that port.",
               "Fit the right breaker."),
            _c("rare", "A short in the motor or its wiring", "Look for damaged insulation; check the motor.",
               "Replace the damaged part.")],
        "learn": ["current_limit", "pdh", "heat_estimate"]},
    "pdh_fault": {
        "title": "The PDH reported a fault", "level": "warn",
        "what": "The Power Distribution Hub flagged a fault of its own.",
        "causes": [
            _c("common", "A loose CAN or power connection at the PDH", "Its CAN connector and its input lugs.",
               "Re-seat and tighten."),
            _c("rare", "A PDH fault", "Its status light, and REV Hardware Client.", "Clear its sticky faults; ask REV "
               "support if it returns.")],
        "learn": ["pdh", "power_path"]},
    "guard": {
        "title": "The motor guard stepped in (too hot)", "level": "warn",
        "what": "Sloth Tune's motor guard estimated the motor was getting too hot and warned, cut its current, or "
                "shut it off.",
        "causes": [
            _c("common", "Binding or rubbing: the mechanism is hard to move", "Turn it by hand with the robot off: "
               "does it move freely and evenly?", "Loosen, align or lubricate what binds; tighten what has worked loose."),
            _c("common", "Stalling: held against a hard stop or pushing for long", "When in the match it happened.",
               "Stop short of the hard stop; limit how long it pushes."),
            _c("less common", "Geared too fast for the load, or its current limit too high", "The gear ratio and current "
               "limit against the mechanism's load.", "Gear it down, or lower the current limit."),
            _c("rare", "A failing motor", "One motor of a pair much hotter than the other.", "Replace it.")],
        "learn": ["heat_estimate", "current_limit", "build_quality"]},
    "motor_flag": {
        "title": "The robot's motor check flagged a motor", "level": "warn",
        "what": "The robot's own motor check flagged this while it ran.",
        "causes": [
            _c("common", "What the flag names", "The Live tab's motor list with the robot on, and Troubleshoot.",
               "Follow Troubleshoot's steps for what the flag names.")],
        "learn": ["build_quality"]},
    "overrun": {
        "title": "The robot code's loop ran long", "level": "warn",
        "what": "Each loop of the robot code should take 20 ms. Long loops make every control loop late and the robot "
                "stutter.",
        "causes": [
            _c("common", "Too much work in a loop: vision, path building, or printing to the console every loop",
               "AdvantageScope: LoggedRobot/UserCodeMS shows which part took the time.", "Move the slow work out "
               "of the loop, or do it once."),
            _c("less common", "Java's garbage collection pausing", "AdvantageScope: LoggedRobot/GCTimeMS.",
               "Make fewer new objects in each loop."),
            _c("rare", "The roboRIO's CPU full", "The Driver Station log's CPU.", "Less work each loop.")],
        "learn": ["zero_order_hold"]},
    "ds_stall": {
        "title": "The robot program froze for a moment", "level": "warn",
        "what": "The Driver Station kept hearing the roboRIO, but the robot program reported nothing for three "
                "loops or more: its loop was stuck, and the motors kept their last command until it came back. "
                "This is the code, not the radio or a cable. Sloth Tune's own tests do it as they start and "
                "end, and so does sending gains: that is expected, and a freeze beside a saved test is left out.",
        "causes": [
            _c("common", "A motor controller configured while the robot runs: the call waits for the controller "
               "to answer", "Search the robot code for configure( outside the constructors.", "Configure once, "
               "when the code starts."),
            _c("common", "Too much work in a loop: vision, path building, writing a file, or printing every loop",
               "AdvantageScope: LoggedRobot/FullCycleMS and UserCodeMS at that time.", "Move the slow work out "
               "of the loop, or do it once."),
            _c("less common", "Java's garbage collection pausing", "AdvantageScope: LoggedRobot/GCTimeMS.",
               "Make fewer new objects in each loop."),
            _c("rare", "The roboRIO's CPU full", "The Driver Station log's CPU.", "Less work each loop.")],
        "learn": ["zero_order_hold"]},
    "ds_drop": {
        "title": "The Driver Station lost the robot", "level": "bad",
        "what": "The Driver Station heard nothing from the robot for a while: on the field, the robot stops.",
        "causes": [
            _c("common", "The radio's power: a loose power connection, or the radio rebooting", "With the robot on, "
               "wiggle the radio's power and Ethernet cables while watching the Driver Station.", "Secure both "
               "connectors; strain-relieve them."),
            _c("common", "The Ethernet cable between the radio and the roboRIO", "Seated firmly at both ends, latch "
               "intact.", "Replace a cable with a broken latch."),
            _c("less common", "The roboRIO rebooted (a brownout at the same moment)", "A brownout in the same match.",
               "Fix the brownout first."),
            _c("less common", "The robot code crashed", "The Driver Station's messages for that match.",
               "Fix the crash; deploy again.")],
        "learn": ["robot_network", "radio_program"]},
    "damage": {
        "title": "Possible damage", "level": "bad",
        "what": "Right after a hard hit or a jam, something went wrong that hadn't a moment before: what was hit or "
                "jammed may be damaged.",
        "causes": [
            _c("common", "The hit pulled a connector or wire, or loosened something", "Look closely at the parts named: "
               "every connector seated and latched, no wire pulled tight, nothing loose. Wiggle-test them with the robot on.",
               "Re-seat, re-crimp, strain-relieve; tighten what is loose."),
            _c("common", "The hit bent or cracked something: a bracket, a module, a shaft, a mount", "With the robot off: "
               "turn each wheel and mechanism by hand (smooth, no grinding or tight spots); look for bent plates, cracked "
               "parts, a wheel no longer square.", "Replace or straighten it, then run the pit test before the next match."),
            _c("less common", "The trouble was there already, and the hit only shook it out", "Whether the same trouble "
               "shows in matches without a hit (its other issues, and Trends).", "Fix it as that trouble.")],
        "learn": ["build_quality", "wiggle_test"]},
    "jam": {
        "title": "Jammed", "level": "warn",
        "what": "The motor was powered and pulling real current but its mechanism didn't move: something stopped it.",
        "causes": [
            _c("common", "A game piece stuck in the mechanism", "When it happened: holding or moving a piece?",
               "Clear it; look at why it caught (a gap, a sharp edge, a roller too tight)."),
            _c("common", "The mechanism binds: bent, rubbing, a bearing failing, or damaged by a hit", "With the robot off, "
               "move it through its whole travel by hand: smooth and even, no tight spot?", "Free, straighten or replace "
               "what binds."),
            _c("less common", "The code drives it into a hard stop: a setpoint or limit past the end of its travel",
               "Its soft limits and setpoints in the code against where it really stops.", "Pull the limits in from the "
               "hard stop."),
            _c("rare", "The motor or its gearbox failing", "Run it with nothing on it: does it spin freely?", "Replace it.")],
        "learn": ["current_limit", "heat_estimate"]},
    # Decision 320: the robot asks its radio how it is every 5.81 s; these read its answers.
    "radio_lost": {
        "title": "The radio stopped answering the roboRIO", "level": "bad",
        "what": "The roboRIO kept running and logging, but its radio stopped answering: while it was silent the "
                "robot had no link to the Driver Station. About a minute silent is the radio restarting; a few "
                "seconds is the cable between them.",
        "causes": [
            _c("common", "The radio's power: its barrel plug or the PoE cable that powers it works loose on a hit",
               "With the robot on, wiggle the radio's power cable at both ends while watching its PWR light.",
               "Seat it fully and tie the cable down near the plug (strain relief), so a hit pulls the tie, not the plug."),
            _c("common", "The Ethernet cable between the radio and the roboRIO", "Seated at both ends, latch intact; "
               "wiggle it with the robot on and watch the radio's lights.", "Replace a cable with a broken latch; "
               "tie it down near each end."),
            _c("less common", "The radio's power source sagging: a brownout, or a loose lead to whatever powers it",
               "A brownout at the same moment in this match.", "Fix the brownout first; then the radio's power path."),
            _c("rare", "A failing radio", "The same in every match, with tight cables.", "Swap the radio.")],
        "learn": ["robot_network", "radio_program", "wiggle_test"]},
    "log_cut": {
        "title": "The log stops while the robot was enabled: the roboRIO restarted", "level": "bad",
        "what": "The robot code's log ends mid-run, while the robot was enabled: the roboRIO lost power or rebooted, "
                "or the robot code crashed. A roboRIO is back in about 30 s; a radio restart instead leaves the log "
                "running with the radio silent.",
        "causes": [
            _c("common", "The roboRIO's power: its power connector, or its PDH port's lead, works loose on a hit",
               "Robot off: tug the roboRIO's power wires at both ends.", "Reseat and tighten; tie the leads down near the "
               "plug."),
            _c("common", "The whole robot lost power: the SB50, a battery lug, or the main breaker", "Robot off: is the "
               "SB50 latched, each lug tight, the main breaker's lever in?", "Tighten the lugs, reseat the SB50, mount "
               "the breaker where nothing can press its button."),
            _c("less common", "The robot code crashed", "The Driver Station's messages for that match: an exception, "
               "then Robot Code red then green.", "Fix the crash from its first lines; deploy again."),
            _c("rare", "Someone switched the robot off while it was enabled", "Ask the drive team.",
               "Disable before switching off.")],
        "learn": ["power_path", "robot_network"]},
    "ds_link": {
        "title": "A slow or lossy link to the robot", "level": "warn",
        "what": "Packets took long or got lost between the Driver Station and the robot: the robot answers late "
                "or stutters.",
        "causes": [
            _c("common", "A busy or weak wireless link", "On the field or at home? At home, a cable to the access "
               "point helps.", "Use a cable to the access point; keep the radio high on the robot."),
            _c("less common", "The radio low on the robot, surrounded by metal or next to motors", "Where the radio "
               "sits.", "Mount it high and in the open."),
            _c("rare", "A failing radio", "The same in every place and every match.", "Swap the radio.")],
        "learn": ["robot_network"]},
    # Decision 630: the Driver Station's reading, while the robot was enabled and no saved Sloth Tune test ran (631).
    "can_busy": {
        "title": "The CAN bus was busy while driving", "level": "warn",
        "what": f"Over {dslog.CAN_BUSY_PCT}% there is little room for a burst: messages wait their turn, so commands and "
                "readings arrive late, the robot can lurch, and a controller can look as if it dropped off.",
        "causes": [
            _c("common", "The motor controllers report more often than anything needs: each one sends every status "
               "message whether or not the code reads it", "The match log's build quality adds up each SPARK's status "
               "messages and names the busiest. In the code: signals settings in each SPARK's config.",
               "Make the periods longer for what the code never reads. Keep the applied output fast on motors that "
               "others follow."),
            _c("less common", "A bad CAN joint: each error makes a device send again", "The Wiring tab's CAN error "
               "counters while someone wiggles the cable.", "Fix the joint it points at."),
            _c("rare", "More devices than one bus has room for", "REV Hardware Client lists every device on the bus.",
               "Take off what the robot doesn't use.")],
        "learn": ["can_load", "can_bus"]},
    "cpu_full": {
        "title": "The robot controller's CPU was full while driving", "level": "warn",
        "what": "With no CPU to spare the robot code misses its 20 ms loops, the robot stutters, and the Driver Station "
                "can report lost communication on a good link.",
        "causes": [
            _c("common", "Too much work in a loop: vision, path building, or printing to the console every loop",
               "AdvantageScope: LoggedRobot/UserCodeMS shows which part took the time.", "Move the slow work out "
               "of the loop, or do it once."),
            _c("less common", "Another program on the robot controller: a camera stream, or a dashboard server",
               "Its CPU with the robot code running but disabled.", "Move camera work to a coprocessor."),
            _c("rare", "Java's garbage collection running all the time", "AdvantageScope: LoggedRobot/GCTimeMS.",
               "Make fewer new objects in each loop.")],
        "learn": ["zero_order_hold"]},
    "no_match_log": {
        "title": "The robot keeps no match log", "level": "warn",
        "what": "When the robot code started it said it has nowhere to keep a match log. After the match then has "
                "only the Driver Station's log to go on: no motors, no currents, no commands.",
        "causes": [
            _c("common", "No USB stick in the roboRIO (a roboRIO 1 has no SD card to log to)", "Look at the "
               "roboRIO's two USB ports.", "Put a FAT32 USB stick in one and restart the robot code."),
            _c("less common", "The stick is there but can't be written: the wrong format, or full", "The robot "
               "code's first messages in the Driver Station say where it logs.", "Format it FAT32, or empty it.")],
        "learn": []},
    "pdh_gone": {
        "title": "The PDH went off the CAN bus", "level": "bad",
        "what": "The Driver Station logs the PDH's channel currents every 20 ms. They stopped changing while current "
                "was flowing: the roboRIO was repeating the last report it got, so it no longer heard the PDH on the "
                "CAN bus. The PDH has power whenever the roboRIO does, so this is the CAN wiring and never a power fault.",
        "causes": [
            _c("common", "A break in the CAN chain before the PDH: a plug pulled out or a wire broken. Every device "
               "after the break goes with it", "Which controllers dropped off the bus in the same moment (their own "
               "row). The break is between the last device that stayed and the first that left.", "Re-seat and latch "
               "that plug, or replace the damaged cable. Then tug each CAN plug with the robot on."),
            _c("common", "The PDH's own CAN plug", "Nothing else dropped with it. With the robot on, wiggle the CAN "
               "plug at the PDH and watch its status light.", "Re-seat it; re-strip and re-clamp wires that pull out."),
            _c("rare", "The PDH itself", "Does the REV Hardware Client find it over USB?", "Update its firmware; "
               "replace it if it stays gone.")],
        "learn": ["can_bus", "pdh"]},
    "rio_storage": {
        "title": "The roboRIO's storage is nearly full", "level": "warn",
        "what": "The roboRIO has little storage left. Logs stop being kept, and a deploy can fail.",
        "causes": [
            _c("common", "REVLib's status logger writing to the roboRIO's own storage: without a USB stick it logs "
               "every SPARK there, deletes its oldest logs under 50 MB free and stops under 5 MB", "The Driver "
               "Station's messages: 'It is not recommended to log to RoboRIO internal storage'.", "Put a FAT32 USB "
               "stick in the roboRIO: REV's logs and the match logs then go there. On a roboRIO 1 with no stick, "
               "Sloth Tune's robot library now turns REV's logging off at startup: deploy it if this robot's is older."),
            _c("common", "Old logs left on the roboRIO", "The folder /home/lvuser/logs on the roboRIO.",
               "Pull the ones worth keeping to this laptop first (Pull now), then delete the old ones: Utilities, "
               "Robot controller, Old logs.")],
        "learn": []},
    # Decision 476: what the robot code and its libraries said in words (dslog.told_findings). ``title_sub``
    # is the title when the trouble names one device.
    "code_crash": {
        "title": "The robot code crashed", "level": "bad",
        "what": "The robot code stopped and had to start again. While it is down nothing on the robot "
                "runs, and a crash as the code starts means it never ran at all. The Driver Station's messages name "
                "the error and the line it came from, when the code printed one. After a restart with the robot being "
                "driven, field-relative forward has to be zeroed again and the auto picked again.",
        "causes": [
            _c("common", "The code uses something that was never made (a null)", "A NullPointerException in the error; "
               "the line of the robot's own code is in the evidence.", "Make it before it is used."),
            _c("common", "A setting a motor controller's or a sensor's library refuses: a value outside its range, or "
               "a device that isn't there", "The error's first line names what was refused.", "Fix the value or the "
               "ID, and deploy again."),
            _c("less common", "A file the code reads is missing or misspelled on the robot: a path, an auto, a swerve "
               "json", "The error names the file.", "Deploy the file; match its name exactly, capitals included."),
            _c("less common", "Someone deployed, or restarted the robot code, with the robot enabled", "Nothing was printed as it "
               "stopped. Ask the drive team.", "Disable first, every time."),
            _c("rare", "The program was ended from outside, or crashed below Java: the roboRIO out of memory, or a vendor library's "
               "own fault", "Nothing was printed as it stopped, and nobody touched it. Look on the roboRIO for a file named "
               "hs_err_pid with that time.", "Update that vendor library; stop what is filling the memory."),
            _c("rare", "A deploy that was cut short, so the robot runs half of a build", "It crashes right after a "
               "deploy that ended in an error.", "Deploy again, with the laptop on a cable.")],
        "learn": []},
    # Decision 486: the roboRIO answered, and the robot code never reported.
    "no_code": {
        "title": "The robot code never finished starting", "level": "bad",
        "what": "The roboRIO answered the Driver Station and the robot code never reported, for far longer than the "
                "15 s or so a start takes. The Driver Station showed No Robot Code, and the robot could not be enabled.",
        "causes": [
            _c("common", "A motor controller or sensor the code sets up as it starts is off the CAN bus, and the code "
               "waits for it again and again", "The row for controllers that didn't answer when sent their settings "
               "names the CAN IDs; their status lights with the robot on.", "Get them back on the bus (CAN plugs, "
               "power), then restart the robot code."),
            _c("common", "The code crashes as it starts and is started again, over and over", "The Driver Station's "
               "console shows the same error every 15 s or so.", "Fix the error and deploy."),
            _c("less common", "No robot code on the roboRIO, or a deploy that was cut short", "Deploy again and read "
               "what it prints.", "Deploy with the laptop on a cable."),
            _c("rare", "The code waits for something else as it starts: a file, a camera, a network name",
               "The console's last lines before it goes quiet.", "Take the wait out of the start, or give it a time "
               "limit.")],
        "learn": []},
    # Decision 488: the robot library's own word for what its call costs each loop.
    "library_loop": {
        "title": "Sloth Tune's own library took over half of the robot's loop time", "level": "warn",
        "what": "Sloth Tune's robot library times its own call in every robot loop, and says so in the Driver "
                "Station's messages when it averages over 10 ms: half of the 20 ms the whole robot has. The robot's "
                "own code is left the other half, so the loop runs late sooner, and a late loop sends the motors "
                "their commands late. It is this tool's time, not the robot code's.",
        "causes": [
            _c("common", "The library on the robot is an older one, which reads every motor's slow data "
               "(temperatures, faults, bus voltage) every loop", "When the robot was last deployed from Sloth Tune.",
               "Deploy the robot with this version of Sloth Tune: it reads the slow data ten times a second."),
            _c("less common", "The roboRIO was busy with something else at the same time, so everything on it "
               "took longer, the library's call too", "The roboRIO's CPU in the Driver Station's log for the same "
               "session.", "Find what keeps the roboRIO busy: the row for loop overruns, a camera stream, a log "
               "written every loop."),
            _c("rare", "It still says so with the current library on a roboRIO that isn't busy", "The parts its "
               "line names.", "That is Sloth Tune's to fix, not the robot code's: pass the line on to whoever looks "
               "after Sloth Tune.")],
        "learn": []},
    # Decision 489: the robot library's count of late loops, under whose time they were.
    "late_loops": {
        "title": "The robot's loop ran late, from more than one cause",
        "title_sub": "The robot's loop ran late, mostly {sub}", "level": "warn",
        "what": "Sloth Tune's robot library counts the loops that take half as long again as they should (30 ms or "
                "more from one of its calls to the next) while the robot is enabled, and puts each under whatever "
                "took half or more of its extra time: Java's garbage collector, its own call, or the robot's other "
                "code. A late loop sends the motors their commands late: the robot hesitates, then catches up.",
        "causes": [
            _c("common", "Java's garbage collector stopping the program: the code makes many new objects every loop",
               "The row's count with garbage collection.", "Make them once and use them again: text put together "
               "for a dashboard or a log, new lists, new poses and rotations. Send the dashboard less each loop."),
            _c("common", "A step of the robot's own code that takes too long now and then: a camera read, a print "
               "or a log line every loop, a motor set up while enabled", "WPILib's list after each 'Loop time of "
               "0.02s overrun' in the Driver Station's messages names the slow step.", "Move that work out of the "
               "loop, or to startup."),
            _c("less common", "Sloth Tune's own call", "The row's count in Sloth Tune's own call.", "Deploy the "
               "robot with this version of Sloth Tune. If it still counts them as its own, it is Sloth Tune's to "
               "fix.")],
        "learn": []},
    "spark_config": {
        "title": "A motor controller didn't answer when sent its settings",
        "title_sub": "Didn't answer when sent its settings: {sub}", "level": "warn",
        "what": "As the robot code started it sent this controller its settings, and the controller didn't answer in "
                "time. A setting that wasn't taken keeps its old value, so the motor can run with the wrong current "
                "limit, ramp or gains, or not report what the code reads.",
        "causes": [
            _c("common", "The controller wasn't on the CAN bus yet, or isn't at all: no power, or a loose CAN plug",
               "Its status light with the robot on; the REV Hardware Client's list of devices.", "Fix its power or "
               "its CAN plug, then restart the robot code."),
            _c("common", "Its CAN ID isn't the one the code names", "The REV Hardware Client: each controller's ID "
               "against the code.", "Set the ID, or the code, so they match."),
            _c("less common", "The CAN bus was too busy as everything started at once", "The Driver Station log's CAN "
               "use; the same line for many controllers at the same moment.", "Slow the status frames the code never "
               "reads."),
            _c("rare", "A failing controller", "Swap it with a spare; does the trouble follow the controller?",
               "Replace it.")],
        "learn": ["can_bus"]},
    # Decision 485: a controller's own reports stopped coming while the code ran.
    "spark_quiet": {
        "title": "A motor controller stopped reporting on the CAN bus",
        "title_sub": "Stopped reporting on the CAN bus: {sub}", "level": "warn",
        "what": "The robot code read a value from this controller, and the report that carries it had not come: REVLib "
                "printed a timeout. The controller was off the CAN bus, for a moment or for good. While it doesn't "
                "report, the code works from old readings, and its motor may do nothing the code asks.",
        "causes": [
            _c("common", "A loose CAN plug or wire: at this controller, or before it in the chain when several stop "
               "together", "With the robot on, wiggle each CAN plug and watch the controller's status light.",
               "Reseat or replace the plug; fix the wire."),
            _c("common", "The controller restarted because its power dipped: a loose power wire, or the battery "
               "sagging under load", "The REV Hardware Client shows a 'has reset' sticky fault; the battery voltage in "
               "the log at that moment.", "Fix the power wire; use a fresh battery; lower the current limits if the "
               "battery sags."),
            _c("less common", "Old SPARK Flex firmware (before 25.0.2) had a fault that gave these timeouts",
               "The firmware version in the REV Hardware Client.", "Update the firmware and REVLib."),
            _c("rare", "The code turned that report down or off and still reads from it", "The status periods "
               "(signals) the code sets for that controller.", "Leave on the reports the code reads.")],
        "learn": ["can_bus"]},
    "spark_kind": {
        "title": "The code names another kind of motor controller than the one there",
        "title_sub": "{sub}: the code names another kind of motor controller than the one there",
        "level": "warn",
        "what": "REVLib found a controller at this CAN ID that is not the kind the code makes: a SPARK MAX where "
                "the code says SPARK Flex, or the other way around. REVLib warns that some functions may not work.",
        "causes": [
            _c("common", "The config names the wrong controller: a SPARK Flex mounts on a NEO Vortex, a SPARK MAX is "
               "wired to a NEO or a NEO 550", "The motor's \"type\" in that module's json (YAGSL), or the class the motor is made "
               "with.", "Name the controller that is really there, and deploy."),
            _c("less common", "Two controllers have each other's CAN IDs", "The REV Hardware Client: each "
               "controller's ID against the code.", "Set the IDs to match the code.")],
        "learn": ["can_bus"]},
    "gyro_reboot": {
        "title": "The gyro lost power and restarted", "level": "bad",
        "what": "The gyro's power was cut for an instant, so it started and calibrated again in the middle of the run. The robot's "
                "heading can start over: field-relative driving and the autos point the wrong way until the gyro is zeroed.",
        "causes": [
            _c("common", "A loose power wire at the gyro or where its power comes from", "With the robot off, tug its red and "
               "black wires at both ends.", "Re-strip and re-seat the wire until it can't be pulled out."),
            _c("less common", "What feeds it lost power too: a breaker, a fuse, or a dip in the battery's voltage", "Whether "
               "anything else on the same feed restarted at that moment, and the lowest battery voltage.",
               "Feed the gyro from its own PDH port."),
            _c("rare", "The gyro itself", "It happens again with new wires.", "Swap the gyro.")],
        "learn": ["can_bus"]},
    "gyro_config": {
        "title": "The gyro didn't take its settings", "title_sub": "The Canandgyro ({sub}) didn't take its settings",
        "level": "warn",
        "what": "As the robot code started it sent the Canandgyro its settings, and the gyro didn't confirm them all "
                "in time. It runs on its old settings until the code starts again.",
        "causes": [
            _c("common", "The gyro wasn't on the CAN bus yet as the code started", "The same line at every start, or "
               "only at some.", "If it comes back at every start, check the gyro's light and its CAN plugs."),
            _c("less common", "Its CAN ID isn't the one the code names", "Redux's Alchemist: the gyro's ID against "
               "the code.", "Set the ID, or the code, so they match."),
            _c("less common", "A busy CAN bus", "The Driver Station log's CAN use.", "Slow the status frames the code "
               "never reads.")],
        "learn": ["can_bus"]},
    "camera_gone": {
        "title": "The robot code couldn't find the camera computer", "level": "warn",
        "what": "PhotonLib in the robot code looked for PhotonVision's camera computer and found none, or got no "
                "answer from it, for more than a minute and a half. Without it the robot sees no tags, so its place "
                "on the field comes from the wheels alone.",
        "causes": [
            _c("common", "The camera computer has no power", "Its lights with the robot on.", "Fix its power wires "
               "and their connectors."),
            _c("common", "Its network cable, or the switch it plugs into", "The link lights at both ends of its cable.",
               "Re-seat or replace the cable."),
            _c("less common", "Its address isn't on the robot's network", "Its PhotonVision page at its static address, "
               "port 5800.", "Give it a static address on 10.TE.AM.x."),
            _c("less common", "The camera itself isn't started in PhotonVision", "Its PhotonVision page: does the camera "
               "show a picture?", "Re-seat the camera's USB cable.")],
        "learn": ["vision_pose", "robot_network"]},
    "camera_name": {
        "title": "PhotonVision has no camera by the code's name", "title_sub": "PhotonVision has no camera named {sub}",
        "level": "warn",
        "what": "PhotonVision was running, with other cameras, but none had the name the robot code asks for. The "
                "code gets nothing from that camera.",
        "causes": [
            _c("common", "The name in PhotonVision and the name in the code differ: a capital, a space, a typo",
               "PhotonVision's camera page against the robot code's camera name.", "Make them exactly the same."),
            _c("less common", "That camera is unplugged, so PhotonVision doesn't list it", "PhotonVision's page: is "
               "the camera there at all?", "Re-seat its USB cable.")],
        "learn": ["vision_pose"]},
    "camera_version": {
        "title": "PhotonLib and PhotonVision are different versions", "level": "warn",
        "what": "The robot code's PhotonLib and the camera computer's PhotonVision are different releases. They must "
                "be the same, or the code can't read what the camera sends.",
        "causes": [
            _c("common", "One of the two was updated and the other wasn't", "Both versions are in the evidence.",
               "Update the older one: PhotonVision from its Settings page, or PhotonLib's vendor file in the robot "
               "code.")],
        "learn": ["vision_pose"]},
    "rio_rail": {
        "title": "One of the roboRIO's own power rails faulted", "title_sub": "The roboRIO's {sub} rail faulted",
        "level": "warn",
        "what": "The roboRIO feeds the sensors and servos on its pins from its own small rails, and counts each "
                "time one is shorted or overloaded. It then shuts that rail off: everything on it stops reading or "
                "moving until the fault clears.",
        "causes": [
            _c("common", "A sensor or servo cable pinched, chafed through, or shorted to the frame", "Follow each cable "
               "from the roboRIO's pins; look where it passes metal or a moving part.", "Replace the cable; route and "
               "tie it clear."),
            _c("common", "A plug on backwards or off by one pin", "Each plug on the roboRIO: signal toward the inside, "
               "ground at the edge.", "Re-seat it the right way."),
            _c("less common", "Too many servos, or a stalled one, on the PWM pins", "Unplug the servos one at a time.",
               "Power the servos from a REV Servo Hub instead.")],
        "learn": ["power_path"]},
    "comms_stop": {
        "title": "The roboRIO switched the motors off: it had stopped hearing the Driver Station", "level": "bad",
        "what": "The roboRIO heard nothing from the Driver Station for long enough that it switched every motor off "
                "until it heard it again, and counted it (the Driver Station's CAN/Power tab: Comms Faults). On the "
                "floor that is a twitch or a short stop, even when the Driver Station never showed the link as lost.",
        "causes": [
            _c("common", "The radio's power, or the Ethernet cable between the radio and the roboRIO", "With the robot "
               "on, wiggle the radio's power and Ethernet cables while watching the Driver Station.", "Secure both "
               "connectors; strain-relieve them."),
            _c("common", "The Wi-Fi losing packets in bursts: distance, metal in the way, a busy channel",
               "Lost packets in the Driver Station's log at those moments; is it the same on a cable?",
               "At home, test on a cable and move the radio clear of metal. At an event, tell the field staff when "
               "it happened."),
            _c("less common", "The Driver Station laptop sending late: busy, on battery, or its Wi-Fi adapter saving "
               "power", "The Driver Station's messages (not keeping up with protocol rates), its CPU, the battery icon.",
               "Close what the match doesn't need, plug the laptop in, and turn off the adapter's power saving.")],
        "learn": ["robot_network"]},
    "ds_laptop": {
        "title": "The Driver Station laptop fell behind", "level": "warn",
        "what": "The Driver Station said it wasn't keeping up with the rate it must send the robot its packets. The "
                "sticks then reach the robot late, and the robot can stutter.",
        "causes": [
            _c("common", "The laptop is busy: a dashboard with camera streams, a browser, an update, a virus scan",
               "Task Manager's CPU while the Driver Station runs.", "Close what the match doesn't need."),
            _c("common", "The laptop is saving power: on battery, or a power mode that slows it", "The battery icon; "
               "Windows power mode.", "Plug it in; set Best performance."),
            _c("less common", "A slow or old laptop", "Is it the same on a faster laptop?", "Drive from the faster "
               "one.")],
        "learn": []},
    # Decision 482: the Driver Station's own reading of its laptop's battery.
    "ds_battery": {
        "title": "The Driver Station laptop ran on battery", "level": "warn",
        "what": "The Driver Station's own reading of its laptop's battery fell while the robot was connected: the "
                "laptop was not on its charger. On battery, Windows can slow the laptop and let its Wi-Fi adapter "
                "save power, and both make the link to the robot worse. It is listed when the battery got low, or "
                "when the same session shows the link suffering.",
        "causes": [
            _c("common", "The laptop was not plugged in", "The charger, where the robot is driven from.", "At home, "
               "plug it in whenever the robot is driven. For a match, which is driven on the battery, go out charged."),
            _c("common", "Windows saving power on battery: a slower processor, the network adapter paused", "Windows "
               "power mode; Device Manager, the network adapter, Power Management.", "Set Best performance, and untick "
               "'Allow the computer to turn off this device to save power'."),
            _c("less common", "A charger or dock that can't keep up, or a worn battery", "Does the battery number "
               "still fall with the charger in?", "Use the laptop's own charger; replace a battery that no longer "
               "holds.")],
        "learn": ["robot_network"]},
    # Decision 479. A person pressed it (or a keyboard did): something to ask about, not a part to repair.
    "estop": {
        "title": "The robot was E-stopped", "level": "warn",
        "what": "An emergency stop switches every motor off at once and holds until the robot code restarts (Driver "
                "Station, Diagnostics tab, Restart Robot Code, about 20 s; if it stays, Reboot roboRIO). On the "
                "Driver Station laptop the space bar "
                "is the emergency stop, from any keyboard and any window; on a field it is the team station's E-Stop "
                "button.",
        "causes": [
            _c("common", "A space typed on the Driver Station laptop while the robot was enabled: a chat, a search "
               "box, a prompt, a note", "Ask who was at the laptop then, and what was open on it.", "While the robot "
               "is connected, type on another device. Sloth Tune never uses the space bar, for this reason."),
            _c("common", "Pressed on purpose: the robot was about to hurt someone, or itself", "Ask the driver. The "
               "timeline at that moment shows what the robot was doing.", "That is what it is for. Find what the robot "
               "did, and fix that."),
            _c("less common", "Something resting on the space bar: an elbow, a controller, a notebook", "Where the "
               "laptop sits while the robot is driven, and what is on it.", "Keep the keyboard clear; set the "
               "controllers beside the laptop, not on it.")],
        "learn": ["robot_mode"]},
    # Decision 570: the team's own (ownchecks.py): its name, words and note are the team's, put in by issues().
    "own": {"title": "Your own check", "level": "warn", "what": "", "causes": [], "learn": []},
    # Decision 568: pathends.py, for each match's auto. The robot's own position, so it is about following the path.
    "path_end": {
        "title": "Auto paths ended with the robot somewhere else", "level": "warn",
        "what": "PathPlanner ends a path when its planned time is up, wherever the robot is. By its own position the "
                "robot was over 6 inches or 5 degrees from where the path file ends, so what comes next in the auto "
                "starts from the wrong place.",
        "causes": [
            _c("common", "The path asks for more speed than the robot has, most of all on a tired battery",
               "Is the fastest path the farthest off? Look at the battery during auto in What the robot was doing.",
               "Start on a fresh battery, and lower the path's speed and acceleration limits in PathPlanner."),
            _c("common", "The drive feedforward isn't measured, so the robot runs behind the path",
               "Do most of the paths stop short?", "Run the Feedforward test on the floor and save what it finds."),
            _c("less common", "Another robot or a field piece held it", "What the robot was doing: a hit or a jam "
               "during auto. Only one match has it.", "Nothing on the robot, if the other matches ended well."),
            _c("less common", "A camera moved the robot's position late in the path", "Compare autos: the line "
               "jumps.", "Calibrate that camera, or trust it less while driving."),
            _c("rare", "PathPlanner is planning for a different robot", "Config tab, PathPlanner.",
               "Fix the listed values in the PathPlanner app.")],
        "learn": ["holonomic_follower", "ff_uses_setpoint", "pathplanner_settings"]},
    # Decision 569: what a camera saw before Reset Odom told the robot it stood at the start.
    "set_down": {
        "title": "The robot wasn't set down where its auto starts", "level": "warn",
        "what": "Just before auto a camera that saw two tags had the robot over 3 inches or 3 degrees from the auto's "
                "start. Reset Odom then tells the robot it is at the start, so the whole auto is off by that much, "
                "and a degree is 2 inches after 10 feet.",
        "causes": [
            _c("common", "Nothing shows the drive team where the robot goes", "Is it off another way each match?",
               "Mark the start, or push the bumpers against something on the field, the same way each time."),
            _c("less common", "The camera's place on the robot is wrong in the code", "Off the same way every match, "
               "and a tape measure says the robot was right.", "Calibrate the camera: Field tab, Cameras."),
            _c("rare", "The auto's start in PathPlanner isn't where the team means", "PathPlanner, the auto's first "
               "path.", "Move its first point, or its heading, and redeploy.")],
        "learn": ["pathplanner_settings", "vision_pose"]},
}

# Decision 505: the Troubleshoot problem each of these is, and the check there its evidence points at (by its
# short name). The page opens on that check, with what the logs saw beside it. Until then most had no link.
LINKS = {
    "brownout": ("cuts_out", "No brownouts under load"), "near_miss": ("cuts_out", "Battery 12.5 V at rest"),
    "tired_battery": ("cuts_out", "Battery 12.5 V at rest"), "low_supply": ("cuts_out", "Powerpoles clicked and flush"),
    "reboot": ("cuts_out", "Powerpoles clicked and flush"), "log_cut": ("cuts_out", "Powerpoles clicked and flush"),
    "pdh_fault": ("cuts_out", "PDH terminals clamped"), "busoff": ("cuts_out", "CAN plugs latched"),
    "can_errors": ("cuts_out", "CAN plugs latched"), "dropout": ("cuts_out", "CAN plugs latched"),
    "pdh_gone": ("cuts_out", "CAN plugs latched"), "breaker": ("motor_hot", "Turns freely by hand"),
    "guard": ("motor_hot", "Turns freely by hand"), "jam": ("motor_hot", "No jams, stall time 0"),
    "motor_flag": ("motor_dead", "Controller free of faults"), "spark_kind": ("motor_dead", "Controller free of faults"),
    "spark_config": ("motor_dead", "Controller on the CAN bus"), "spark_quiet": ("motor_dead", "Controller on the CAN bus"),
    "overrun": ("jerky", "No loop overruns"), "ds_stall": ("jerky", "No loop overruns"),
    "late_loops": ("jerky", "No loop overruns"), "library_loop": ("jerky", "No loop overruns"),
    "can_busy": ("jerky", "CAN bus under 70%"), "cpu_full": ("jerky", "No loop overruns"),
    "ds_laptop": ("jerky", "Link steady in the log"), "ds_link": ("comms_drops", "Laptop on a cable at home"),
    "comms_stop": ("comms_drops", "Laptop on a cable at home"), "ds_battery": ("comms_drops", "Adapter never paused"),
    "ds_drop": ("comms_drops", "Radio power, Ethernet tight"), "radio_lost": ("comms_drops", "Radio power, Ethernet tight"),
    "damage": ("hit_wall", None), "code_crash": ("no_robot_code", "Robot code running"),
    "no_code": ("no_robot_code", "Robot code running"), "estop": ("wont_enable", "Not E-stopped"),
    "gyro_reboot": ("gyro", "Gyro kept its power"),
    "gyro_config": ("gyro", "Gyro connected and ready"), "camera_gone": ("camera", "PhotonVision page opens"),
    "camera_name": ("camera", "Camera name matches the code"), "camera_version": ("camera", "PhotonVision matches PhotonLib"),
    "path_end": ("auto_inaccurate", "It followed the path"), "set_down": ("auto_inaccurate", "Set down where the auto starts"),
}
# No problem in Troubleshoot is this one: its own causes say what to do.
NO_LINK = ("tag", "no_match_log", "rio_storage", "rio_rail", "own")
for _kind, (_symptom, _check) in LINKS.items():
    CATALOG[_kind].update(symptom=_symptom, check=_check)


def _watch_causes(symptom):
    """A swerve check's causes from Troubleshoot's own list for its symptom, in its order."""
    s = next((x for x in diagnose.SYMPTOMS if x["id"] == symptom), None)
    if not s:
        return [], None
    out = []
    for c in s["checks"][:5]:
        out.append(_c(LIKELY.get(c.get("tier") or 2, "less common"), c["if_no"], c["q"], c["fix"]))
    return out, s["title"]


# ---------------------------------------------------------------------------- following trouble across matches

def _key(e):
    k, w = e.get("kind"), e.get("where") or {}
    if k in ("brownout", "busoff", "can_errors", "radio_lost", "log_cut", "near_miss", "estop"):
        return k, None
    if k == "comms_disable":      # decision 478: only the ones that stopped an enabled robot
        return ("comms_stop", None) if e.get("level") == "error" else (None, None)
    if k == "pdh_fault":
        v = e.get("value")
        return ("brownout", None) if v == "brownout" else ("can_errors", None) if v == "CAN warning" else (k, v)
    if k == "breaker":
        return k, f"port {e.get('value')}"
    if k in ("reboot", "low_supply", "guard", "dropout"):
        devs = w.get("devices") or []
        return k, ", ".join(devs)
    if k == "motor_flag":
        return k, f"{(w.get('devices') or ['?'])[0]}: {e.get('value')}"
    if k == "watch":
        return k, f"{w.get('module')}|{w.get('symptom') or e.get('value')}"
    if k == "watch_group":
        return k, f"{w.get('symptom') or e.get('value')}"
    return None, None


def plural(noun):
    return "matches" if noun == "match" else noun + "s"


# Decision 624: the robot code starting again begins another match log, in the middle of a match too.
AGAIN_MIN_S = 5.0       # a start of the code takes longer than this: a nearer clock is a chance of numbers


def same_power_on(a, b):
    """How long after match log ``a`` ended ``b`` began, by the roboRIO's own clock, when that shows the roboRIO
    kept its power in between (the clock counts from power-on, so it can only have gone on); else None."""
    ca, cb = a.get("clock"), b.get("clock")
    gap = cb[0] - ca[1] if ca and cb else None
    return gap if gap is not None and AGAIN_MIN_S <= gap <= dsjoin.JOIN_MAX_S else None


def carries_on(a, b):
    """Whether ``b`` is the rest of the match ``a`` is the start of: the field's own word for which match (the
    same event, kind and number), and no more than two minutes between them. A replay comes later than that."""
    ia, ib = a.get("info") or {}, b.get("info") or {}
    if not (a.get("fms") and b.get("fms") and ia.get("MatchNumber")
            and all(ia.get(k) == ib.get(k) for k in ("EventName", "MatchType", "MatchNumber"))):
        return False
    return (same_power_on(a, b) is not None
            or -5 <= b["mtime"] - float(b.get("duration_s") or 0) - a["mtime"] <= dsjoin.JOIN_MAX_S)


def runs(matches):
    """The match logs as matches: ``[[which logs]]``, more than one where the code started again in it."""
    out = []
    for i, m in enumerate(matches):
        if i and carries_on(matches[i - 1], m):
            out[-1].append(i)
        else:
            out.append([i])
    return out


def told_apart(matches):
    """The reads with the second log of a match named so ("Qual 12, after a restart"), and not twice alike."""
    out = list(matches)
    for g in runs(matches):
        for i in g[1:]:
            out[i] = dict(matches[i], label=matches[i]["label"] + ", after a restart")
    return out


def match_trend(counts, matches, noun="match", could=None):
    """:func:`trend` by the match and not by the log: a short clean log after a restart is no sign that what
    stopped the code is gone."""
    parts = runs(matches)
    return trend([sum(counts[i] for i in g) for g in parts], noun,
                 None if could is None else [any(could[i] for i in g) for g in parts])


def trend(counts, noun="match", could=None):
    """``(word, sentence)`` for how often something happened, oldest first. ``noun``: "match" after a
    match, "log" in the shop (Troubleshoot's From the logs, decision 310b). ``could`` (decision 599):
    which of them could have shown it (:func:`could_show`). The others are left out, or a trouble would
    be "gone" after two pit logs that were never enabled, and "new" with the first log that records it."""
    if could is not None and not all(could):
        kept = [c for c, k in zip(counts, could) if k or c]
        if len(kept) < len(counts):
            word, sentence = trend(kept, noun)
            return word, (f"{len(kept)} of the {len(counts)} {plural(noun)} could show it. Of those, "
                          f"{sentence[0].lower()}{sentence[1:]}" if word else sentence)
    n = len(counts)
    seen = [i for i, c in enumerate(counts) if c]
    where = f"In {len(seen)} of {n} {noun if n == 1 else plural(noun)}"
    if not seen:
        return None, ""
    if n >= 3 and len(seen) >= 2 and counts[-1]:
        k = max(1, n // 2)
        late, early = counts[-k:], counts[:-k]
        mean = sum(late) / len(late)
        if early and sum(early) > 0 and mean > 1.5 * sum(early) / len(early) and mean > max(early):
            return "worse", f"{where}, and more often lately: {', '.join(str(c) for c in counts)} (oldest first)."
        if all(counts[i] < counts[i + 1] for i in range(seen[0], n - 1)) and len(seen) >= 3:
            return "worse", f"{where}, more each {noun}: {', '.join(str(c) for c in counts)} (oldest first)."
    if n >= 3 and counts[-1] and len(seen) >= 2:
        k = max(1, n // 2)
        late, early = counts[-k:], [c for c in counts[:-k]]
        if early and sum(early) > 0 and sum(late) / len(late) < 0.67 * sum(early) / len(early) and max(late) < max(early):
            return "better", f"{where}, but less often lately: {', '.join(str(c) for c in counts)} (oldest first)."
    if seen == [n - 1] and n >= 2:
        return "new", f"New: only in the last {noun}, not in the {n - 1} before it."
    if len(seen) == n and n >= 2:
        return "every", f"Every {noun}: {', '.join(str(c) for c in counts)} (oldest first)."
    if n >= 3 and not counts[-1] and not counts[-2]:
        return "gone", f"{where}, but not in the last 2: fixed, or not yet seen again."
    if len(seen) == 1:
        return "once", f"Once, in 1 of {n} {noun if n == 1 else plural(noun)}."
    return "again", f"{where}: {', '.join(str(c) for c in counts)} (oldest first)."


# Decision 599: what only the Driver Station's own log shows, and which of it needs no enabled robot.
DS_KINDS = {"ds_drop", "ds_stall", "ds_battery", "ds_link", "can_busy", "cpu_full", "pdh_gone", "no_code", "rio_storage", "no_match_log"}
ANY_TIME = DS_KINDS - {"ds_stall", "can_busy", "cpu_full"} | {"code_crash", "camera_gone", "camera_name", "camera_version", "spark_config",
                                      "spark_kind", "gyro_config"}


def one_can_row(found):
    """The Driver Station's busy CAN bus (decision 630) leaves when build quality has it from the match log's own
    budget, which says more: which SPARKs send the most."""
    told = any(x["kind"] in ("bq:can_load", "bq:can_budget") for x in found)
    return [x for x in found if not (told and x["kind"] == "can_busy")]


def could_show(kind, sub, matches, ds, counts):
    """Which matches could have shown this trouble (decision 599): the ones that had it, and the ones that
    were enabled for :data:`SHORT_S` and logged what its check reads. A match read before these were kept
    counts, as it always did."""
    look, out = "watch" if kind == "watch_group" else kind, []
    for m, d, c in zip(matches, ds, counts):
        on = m.get("enabled_s")
        ok = kind in ANY_TIME or on is None or on >= SHORT_S
        if kind in DS_KINDS:
            ok = ok and bool(d)
        elif kind == "own":
            ok = ok and bool(((m.get("own") or {}).get(sub) or {}).get("has"))
        elif (m.get("looked") or {}).get(look):
            ok = ok and bool(d) and kind in ("brownout",) + TOLD_OWN      # the Driver Station's log says these too
        out.append(bool(ok or c))
    return out


TREND_RANK = {"worse": 0, "new": 1, "every": 2, "again": 3, "better": 4, "once": 5, "gone": 6}
LEVEL_RANK = {"bad": 0, "warn": 1, "info": 2}


def _where(kind, sub, wiring_map, pdh=None):
    """Where on the robot to look, from the wiring map: each device's PDH port, and for controllers that
    dropped off the bus, where along the CAN cable (decision 494: by the map's chain order, the one nearest
    the robot controller first, with what the others past it did). ``pdh``: True, the PDH went off the bus
    with them (decision 493), which makes it the cable and not their power, map or no map; False, it
    plainly stayed on (decision 495), so the cable to it was whole."""
    if kind not in ("reboot", "dropout", "guard", "low_supply") or not sub:
        return []
    ports = (wiring_map or {}).get("pdhPorts") or {}
    out = []
    devs = [d.strip() for d in sub.split(",")]
    if kind == "dropout":
        placed = W.dropped_together(wiring_map, devs, pdh)
        many = len((wiring_map or {}).get("buses") or []) > 1
        out += [W.dropped_look(p, many) for p in placed]
        if pdh and not any(p["pdh"] for p in placed):
            out.append("The PDH went off the bus with them, and it has power whenever the roboRIO does: one break in the "
                       "CAN cable, not their power. Everything that stayed on the bus is before the break and everything "
                       "that left is past it.")
        if pdh is False and not any(p["pdh_stayed"] for p in placed):
            out.append("The PDH stayed on the bus while they were gone (its readings kept changing), so the CAN cable from "
                       "the roboRIO to the PDH was whole all through it. If these controllers sit on that cable before the "
                       "PDH, it was not the cable: look at their power. If they hang off a branch of their own, look at "
                       "where the branch joins.")
    for d in devs:
        if d in ports and kind in ("reboot", "dropout", "low_supply") and not (kind == "dropout" and pdh):
            out.append(f"{d}: its power wires to PDH port {ports[d]}, at both ends.")
    return out


def _order_fix(kind, sub, wiring_map, pdh=None):
    """Decision 507: the map's chain in the order this drop needs, when the drop proves the map's wrong."""
    if kind != "dropout" or not sub:
        return None
    placed = W.dropped_together(wiring_map, [d.strip() for d in sub.split(",")], pdh)
    return next((x for x in map(W.dropped_order, placed) if x), None)


def path_ends(matches, wiring_map):
    """Decision 568: each match's auto with how far from its planned end each path stopped (pathends.py), or None.
    Also says in each match's ``looked`` whether there was a path to compare: that depends on the project's path
    files today, so it isn't in the kept read."""
    from . import pathends
    table, out = (wiring_map or {}).get("pathEnds") or {}, []
    for m in matches:
        got = pathends.gaps(m["steps"], table, m.get("mtime")) if m.get("steps") else None
        got = got if got and got["ends"] else None
        m["looked"] = dict(m.get("looked") or {}, path_end=None if got else
                           "an auto path that ran to its end and whose file here is no newer than the log")
        out.append(got)
    return out


def set_downs(matches, wiring_map):
    """Decision 569: each match's :func:`pathends.set_down`, or None; and in ``looked``, as :func:`path_ends`."""
    from . import pathends
    begins, out = (wiring_map or {}).get("autoStarts") or {}, []
    for m in matches:
        got = pathends.set_down(m.get("steps"), begins, m.get("mtime"))
        m["looked"] = dict(m.get("looked") or {}, set_down=None if got else
                           "a camera that saw two tags just before auto, and an auto file here no newer than the log")
        out.append(got)
    return out


def issues(matches, ds=None, wiring_map=None, noun="match"):
    """Every trouble across ``matches`` (oldest first), worst and most urgent first."""
    from . import ownchecks, pathends
    n = len(matches)
    ds = ds or [None] * n
    own_checks = {c["id"]: c for c in (wiring_map or {}).get("ownChecks") or []}
    ends, placed = path_ends(matches, wiring_map), set_downs(matches, wiring_map)
    groups = {}

    def add(kind, sub, i, item, source, value=None, level=None):
        g = groups.setdefault((kind, sub), {"kind": kind, "sub": sub, "counts": [0] * n, "items": [[] for _ in range(n)],
                                            "values": [[] for _ in range(n)], "level": level})
        g["counts"][i] += 1
        g["items"][i].append({"text": item, "source": source})
        if value is not None:
            g["values"][i].append(value)

    for i, m in enumerate(matches):
        src = f"match log {m['name']}"
        # Decision 623: a match log that stops is the roboRIO or only the code. The Driver Station heard which.
        again = ((ds[i] or {}).get("told") or {}).get("restarts") or []
        only_code = bool(again) and all(r["kind"] == "code" for r in again)
        # Decision 624: with no Driver Station log, the roboRIO's clock says it: it went on into the next log.
        later = same_power_on(m, matches[i + 1]) if i + 1 < n and not again else None
        for e in m.get("events") or []:
            kind, sub = _key(e)
            if kind == "log_cut" and only_code:
                continue                    # the code's own row has it, from the Driver Station's log below
            if kind == "log_cut" and later is not None:
                add("code_crash", None, i, f"The log stops here with the robot enabled, and the next one began {later:.0f} s later with "
                    "the roboRIO's clock still running: the robot code stopped, and the roboRIO kept its power.", src)
                continue
            if not kind or (kind == "low_supply" and e.get("in_dip")):
                continue
            add(kind, sub, i, f"{e['when']}: {e['text']}", src, e.get("value") if isinstance(e.get("value"), (int, float)) else None,
                "bad" if e["level"] == "error" else "warn" if e["level"] == "warn" else "info")
            if kind == "comms_stop":       # one event can be the count going up by several
                groups[(kind, sub)]["counts"][i] += max(0, int(e.get("value") or 1) - 1)
        if (m.get("loop_overruns") or 0) > 0:
            add("overrun", None, i, f"{m['loop_overruns']} loops ran longer than {L.OVERRUN_MS:g} ms while enabled.", src, m["loop_overruns"])
            groups[("overrun", None)]["counts"][i] = m["loop_overruns"]
        for s in (ends[i] or {}).get("steps") or []:
            if s.get("far"):
                add("path_end", None, i, f"{s['name']}, in {ends[i]['auto']} on {ends[i]['alliance']}: stopped {s['off_in']:.0f} in "
                    f"and {s['off_deg']:.0f} degrees from its end.", src, s["off_in"])
        for cid, got in (m.get("own") or {}).items():            # decision 570
            for e in got["events"] if cid in own_checks else []:
                add("own", cid, i, e["text"] + ".", src, e.get("value"), own_checks[cid]["level"])
            if got["events"] and cid in own_checks:
                groups[("own", cid)]["counts"][i] = got["count"]
        if (placed[i] or {}).get("far"):
            add("set_down", None, i, f"{m['steps']['auto']} on {m['steps']['alliance']}: it stood "
                f"{pathends.set_down_words(placed[i])}, by the camera.", src, placed[i]["off_in"])
        for a in m.get("acute") or []:
            if a["kind"] == "jam":
                add("jam", a["motor"], i, f"{a['when']}: {a['text']}" + (" Then: " + "; ".join(a["after"]) if a["after"] else ""), src)
            if a["suspect"]:
                add("damage", ", ".join(a["parts"][:3]) or "the robot", i,
                    f"{a['when']}: {a['text']} Then, within {AFTER_S:g} s: " + "; ".join(a["after"]), src)
        d = ds[i]
        if d:
            dsrc = f"Driver Station log {d['name']}"
            for x in d.get("drops") or []:
                add("ds_drop", None, i, f"{x['at_s']:g} s into the session: no robot for {x['length_s']:g} s"
                    + (" while enabled" if x["while_enabled"] else "") + ".", dsrc, x["length_s"])
            for x in d.get("stalls") or []:
                # Disabled, nothing was being driven, and a deploy does it too. As a Sloth Tune test started
                # or ended, it is the test's own (decision 474).
                if x["while_enabled"] and not x.get("test"):
                    add("ds_stall", None, i, f"{x['at_s']:g} s into the session: the robot program reported nothing "
                        f"for {x['length_s']:g} s while enabled; the Driver Station still heard the roboRIO.",
                        dsrc, x["length_s"])
            clue = dslog.stall_words(d.get("stall_clues"))
            if clue and ("ds_stall", None) in groups and groups[("ds_stall", None)]["items"][i]:
                # First, so it shows however many stalls follow: when they come, and what the robot blamed.
                groups[("ds_stall", None)]["items"][i].insert(0, {"text": clue, "source": dsrc})
            own = dslog.test_stall_words(d.get("stalls"))
            if own and ("ds_stall", None) in groups and groups[("ds_stall", None)]["items"][i]:
                groups[("ds_stall", None)]["items"][i].append({"text": own, "source": dsrc})
            rio = d.get("rio") or {}
            if rio.get("no_log_kept"):
                add("no_match_log", None, i, "The robot code said at startup that no match log is kept.", dsrc)
            if dslog.storage_low(rio):
                add("rio_storage", None, i, dslog.storage_words(rio), dsrc, rio.get("disk_mb"))
        # Decisions 476 and 477: what the robot said in words. From the Driver Station's log when this
        # laptop has the session (it hears the code start too), else from what the match log's console
        # kept. A controller the match log already shows off the bus is the same drop, so only a match
        # with none of its own takes it; the same for the roboRIO losing the Driver Station (478).
        told = (d or {}).get("told")
        tsrc = (f"Driver Station log {d['name']}" if told
                else f"match log {m['name']}: what the robot code printed (a line it repeats is kept once)")
        own = {k for (k, _), g in groups.items() if k in TOLD_OWN and g["counts"][i]}
        with_pdh = set(dslog.pdh_with(d)) if d else set()
        kept_pdh = set((d or {}).get("pdh_stayed") or ())       # decision 495
        for f in dslog.told_findings(told or m.get("told")):
            kind = TOLD_KINDS.get(f["kind"])
            for p in f["parts"] if kind and kind not in own and TOLD_SAME.get(kind) not in own else []:
                add(kind, p["sub"], i, p["text"], tsrc, p.get("value"))      # decision 496: how long it was gone
                groups[(kind, p["sub"])]["counts"][i] += max(0, int(p.get("count") or 1) - 1)
                names = {x.strip() for x in (p["sub"] or "").split(",")}
                if kind == "dropout" and with_pdh & names:
                    groups[(kind, p["sub"])]["pdh"] = True       # decision 494: the PDH went with them
                elif kind == "dropout" and names <= kept_pdh:
                    groups[(kind, p["sub"])].setdefault("pdh", False)
        if d:
            # The match log's own brownouts are the same ones: only what it missed is added, or each counted twice.
            logged = (groups.get(("brownout", None)) or {}).get("counts", [0] * n)[i]
            for _ in range((d.get("brownouts") or 0) - logged):
                add("brownout", None, i, "The Driver Station logged a brownout"
                    + (f" (lowest {d['min_volts']:g} V)." if d.get("min_volts") else "."), dsrc)
            lap = dslog.laptop_battery(d)        # decision 482: only when it was low, or the link suffered too
            if lap and lap["level"] == "warn":
                add("ds_battery", None, i, lap["title"] + ".", dsrc)
            if d.get("pdh_gone"):                # decision 493
                add("pdh_gone", None, i, dslog.pdh_gone_words(d["pdh_gone"]), dsrc)
            nc = d.get("no_code")                # decision 486
            if nc and nc.get("never"):
                add("no_code", None, i, f"The roboRIO answered for {nc['s']:.0f} s and the robot code never reported: "
                    "the Driver Station showed No Robot Code.", dsrc)
            trip, loss = d.get("trip_ms") or {}, d.get("loss_pct") or {}
            if (trip.get("median") or 0) > 20 or (loss.get("mean") or 0) > 5:
                add("ds_link", None, i, f"Trip time {trip.get('median')} ms typically ({trip.get('p95')} ms at worst); "
                    f"packet loss {loss.get('mean')}% on average.", dsrc)
            if d.get("judged") == "enabled":     # decision 630
                can, cpu = d.get("can_typical_pct") or 0, d.get("cpu_p95_pct") or 0
                if can > dslog.CAN_BUSY_PCT:
                    bus = f"CAN bus {d['can_bus']}" if d.get("can_bus") is not None else "The CAN bus"
                    add("can_busy", None, i, f"{bus} was {can:g}% busy typically and {d.get('can_p95_pct'):g}% at worst (95%) while enabled.", dsrc, can)
                if cpu > dslog.CPU_FULL_PCT:
                    add("cpu_full", None, i, f"The CPU was over {cpu:g}% for 5% of the time enabled.", dsrc, cpu)

    out = []
    for (kind, sub), g in groups.items():
        could = could_show(kind, sub, matches, ds, g["counts"])
        word, sentence = match_trend(g["counts"], matches, noun, could)
        if not word:
            continue
        cat = CATALOG.get(kind) or {}
        causes, learn, symptom = list(cat.get("causes") or []), list(cat.get("learn") or []), cat.get("symptom")
        title, what = cat.get("title") or kind, cat.get("what") or ""
        level = cat.get("level") or g["level"] or "warn"
        if kind in ("watch", "watch_group"):
            part, _, symptom = (sub or "").rpartition("|") if kind == "watch" else ("", "", sub)
            causes, stitle = _watch_causes(symptom)
            title = (f"{part}: " if part and part != "Robot" else "") + (stitle or "The robot's own check")
            if kind == "watch_group":
                title = "Several modules at once: " + (stitle or "the robot's own check")
            what = g["items"][next(i for i, c in enumerate(g["counts"]) if c)][0]["text"].split(": ", 1)[-1]
            level = "warn"
        elif kind == "damage":
            title = f"Possible damage after a hit or jam: {sub}"
        elif kind == "jam":
            title = f"{sub} jammed (powered, but not turning)"
        elif kind in ("reboot", "dropout", "guard", "low_supply"):
            title = f"{sub}: {title[0].lower() + title[1:]}" if kind != "dropout" else f"{title}: {sub}"
        elif kind == "breaker":
            devs = next((it["text"] for row in g["items"] for it in row), "")
            m = re.search(r"\(([^)]*)\)", devs)
            title = f"PDH {sub}'s breaker tripped" + (f" ({m.group(1)})" if m else "")
        elif kind == "motor_flag":
            title = f"{sub}"
        elif kind == "own":
            mine = own_checks[sub]
            title, level = mine["name"], mine["level"]
            what = f"Your team's own check: {ownchecks.words(mine)}." + (f" What to do: {mine['do']}" if mine["do"] else "")
        elif kind == "ds_drop" and not any(dslog.felt(x) for d in ds if d for x in d.get("drops") or []):
            level = "warn"              # decision 635 (asked in 484): none came while driving and was long enough to feel
            what = ("The Driver Station missed the robot for a moment. None of these came while it was driving and lasted long enough "
                    "to feel, but a loose connection often begins like this.")
        elif sub and cat.get("title_sub"):
            title = cat["title_sub"].format(sub=sub)
        worst = None
        vals = [v for row in g["values"] for v in row]
        vals = [v for v in vals if isinstance(v, (int, float)) and math.isfinite(v)]
        if kind in ("brownout", "near_miss") and vals:
            worst = f"lowest {min(vals):.1f} V"
        elif kind in ("dropout", "ds_drop", "ds_stall") and vals:
            worst = f"longest {max(vals):.2f} s"
        elif kind == "rio_storage" and vals:
            worst = f"lowest {min(vals):g} MB free"
        elif kind in ("can_busy", "cpu_full") and vals:
            worst = f"highest {max(vals):g}%"
        elif kind == "radio_lost" and vals:
            worst = f"longest {max(vals):.0f} s"
        elif kind in ("path_end", "set_down") and vals:
            worst = f"farthest {max(vals):.0f} in"
        evidence = [{"match": matches[i]["label"], "file": matches[i]["name"], "count": g["counts"][i],
                     "items": g["items"][i][:6], "more": max(0, len(g["items"][i]) - 6)}
                    for i in range(n - 1, -1, -1) if g["counts"][i]]
        out.append({"key": f"{kind}:{sub or ''}", "kind": kind, "level": level, "title": title, "what": what,
                    "counts": g["counts"], "could": could, "trend": word, "trend_text": sentence, "worst": worst,
                    "evidence": evidence, "where": _where(kind, sub, wiring_map, g.get("pdh")), "causes": causes,
                    "learn": learn, "symptom": symptom, "check": cat.get("check"), "from": "logs",
                    "do": own_checks[sub]["do"] if kind == "own" else "",
                    "reorder": _order_fix(kind, sub, wiring_map, g.get("pdh"))})
    out = _merge_dropouts(out)
    _power_issues(out, matches)
    out.sort(key=lambda x: (LEVEL_RANK.get(x["level"], 2), TREND_RANK.get(x["trend"], 9), -sum(1 for c in x["counts"] if c)))
    return out


def tag_issues(reads, known=None, noun="match"):
    """Decision 396: each tag that sat out of place in match after match, as an issue; and what to say of the rest."""
    found, notes = tagcheck.across([m.get("tags") or {} for m in reads], known)
    cat, out = CATALOG["tag"], []
    for f in found:
        i = str(f["tag"])
        counts = [1 if x else 0 for x in f["off"]]
        measured = [x is not None for x in f["off"]]
        saw = sum(measured)
        word, sentence = match_trend(counts, reads, noun, measured)
        evidence = [{"match": m["label"], "file": m["name"], "count": 1, "more": 0, "items": [{"source": f"match log {m['name']}", "text":
                     f"{q['moved_cm'] / 2.54:.1f} in and {q['turned_deg']:.1f}° from its place, over {q['views']} views with other tags."}]}
                    for m, q in reversed([(m, ((m.get("tags") or {}).get("tags") or {}).get(i)) for m in reads]) if q and q["off"]]
        out.append({"key": f"tag:{i}", "kind": "tag", "level": cat["level"], "title": f"Tag {i} isn't where the field layout says: {f['words']}",
                    "what": f"In {sum(counts)} of the {saw} {noun if saw == 1 else plural(noun)} that measured it against other tags, it sat away "
                            "from its place, the same way each time. " + cat["what"],
                    "counts": counts, "could": measured, "trend": word, "trend_text": sentence, "worst": f"{f['far_in']} in off" if f["far_in"] >= 0.5 else None,
                    "evidence": evidence, "where": [f"Tag {i} on the field, not the robot."], "causes": list(cat["causes"]),
                    "learn": list(cat["learn"]), "symptom": None, "from": "logs"})
    return out, notes


def _merge_dropouts(found):
    """Single devices that dropped exactly when another group did are already in that group."""
    groups = [x for x in found if x["kind"] == "dropout"]
    keep = []
    for x in found:
        if x["kind"] == "dropout":
            mine = set((x["key"].split(":", 1)[1] or "").split(", "))
            if any(y is not x and mine < set((y["key"].split(":", 1)[1] or "").split(", ")) and y["counts"] == x["counts"]
                   for y in groups):
                continue
        keep.append(x)
    return keep


def from_build_quality(findings, n, found=()):
    """Build quality's findings (across the same logs) as issues: their own words, cause and check. Its
    dropouts and reboots are the logs' own issues seen again: folded into those as evidence (with a hit
    nearby, its cause goes first), not listed twice."""
    out = []
    for f in findings:
        if f["id"] in ("drops", "resets", "boot_gone"):
            # boot_gone (decision 437): not heard at startup is the same device's dropout, from its first second.
            m = re.split(r" (?:dropped off the CAN bus|rebooted|was not on the CAN bus) ", f["title"])[0]
            kind = "reboot" if f["id"] == "resets" else "dropout"
            same = next((x for x in found if x["kind"] == kind
                         and m in [d.strip() for d in (x["key"].split(":", 1)[1] or "").split(",")]), None)
            if same:
                same["evidence"].append({"match": "Across the logs", "file": "build quality", "count": f.get("logs") or 1,
                                         "items": [{"text": f.get("seen") or "", "source": "build quality, from the match logs"}],
                                         "more": 0})
                if "hit" in (f.get("seen") or ""):
                    same["causes"].insert(0, _c("common", f.get("cause") or "", f.get("check") or "", ""))
                continue
        out.append({"key": f"bq:{f['id']}:{f['title']}", "kind": "bq:" + f["id"],
                    "level": "bad" if f["level"] == "bad" else "warn" if f["level"] == "warn" else "info",
                    "title": f["title"], "what": f.get("seen") or "", "counts": None, "trend": "every" if f.get("logs", 0) >= max(2, n) else "again" if f.get("logs", 0) >= 2 else "once",
                    "trend_text": f"Seen in {f.get('logs', 0)} of {n} logs (build quality)." if f.get("logs") else "",
                    "worst": None, "evidence": [{"match": "Across the logs", "file": "build quality", "count": f.get("logs") or 1,
                                                 "items": [{"text": f.get("seen") or "", "source": "build quality, from the match logs"}], "more": 0}],
                    "where": [f["where"]] if f.get("where") else [],
                    "causes": [_c("common", f.get("cause") or "", f.get("check") or "", "")],
                    "learn": list(f.get("learn") or []) or ["build_quality"], "symptom": None, "from": "build quality"})
    return out


# ---------------------------------------------------------------------------- the robot's own alerts, counted

# Decision 321: the last part of a Robot Health alert's key (DashboardAlerts.java) in words, and whether
# it is a red line (broken now) or a yellow one (it happened).
FAULT_PARTS = {"gone": ("is off the CAN bus", "bad"), "drops": ("dropped off the CAN bus", "warn"),
               "resets": ("lost power and rebooted", "warn"), "brownouts": ("got low voltage", "warn"),
               "shutoff": ("was cut off by the motor guard (too hot, or stalled)", "bad"),
               "hot": ("got hot: the motor guard eased it off", "warn"), "overheated": ("overheated", "warn"),
               "flags": ("reported a fault of its own", "bad"), "history": ("had a fault earlier", "warn"),
               "busoff": ("shut down (bus-off)", "bad"), "errors": ("saw errors", "warn")}


def fault_title(key):
    """``(title, level)`` for a Robot Health alert's key, as After the match shows it."""
    parts = key.split("/")
    head, last = parts[0], parts[-1]
    if key == "protection":
        return "Motor protection was switched off (slothtune.json)", "bad"
    if head == "flood":
        return ("Most motors got low voltage at once: the battery or its leads" if last == "brownouts"
                else "Most motors dropped off the CAN bus at once: the CAN chain itself"), "warn"
    if head == "watch" and len(parts) >= 3:
        what = L.watch_words().get(last, (last, None))[0]
        who = {"modules": "Several modules at once", "robot": "The robot"}.get(parts[1], parts[1])
        return f"{who}: {what}", "warn"
    if head == "module" and len(parts) >= 3:
        word, level = FAULT_PARTS.get(last, (last, "warn"))
        return f"The {parts[1]} module {word}, all its controllers together", level
    if head == "can":
        bus = "The CAN bus" if len(parts) == 2 else f"The {parts[1]} CAN bus"
        word, level = FAULT_PARTS.get(last, (last, "warn"))
        return f"{bus} {word}", level
    if head == "cut" and len(parts) >= 3:
        bus = f"{parts[1]} CAN" if parts[1] else "CAN"
        if parts[2] == "now":
            return f"{bus} cut: the devices past one point went silent together", "bad"
        return f"{bus}: the cable before {parts[-1]} comes and goes (devices dropped off together)", "warn"
    word, level = FAULT_PARTS.get(last, (last, "warn"))
    return f"{'/'.join(parts[:-1]) or key} {word}", level


def alerts_kept(m):
    """Whether this log's robot counts its alerts. The library writes the counts once there is an alert, so a
    log with none has no counts either: decision 604, the radio checks, which came in the same library and are
    written from the start, say it is new enough. The page called such a robot's library too old."""
    return bool(m.get("faults_logged") or m.get("radio_logged"))


def acute_blind(reads, noun="match"):
    """What Hits and jams can't say of these logs (decision 604): ``{kind: sentence}``, empty when at least one
    log could show each."""
    out = {}
    for kind, word in (("damage", "Hard hits"), ("jam", "Jams")):
        if reads and not any((m.get("enabled_s") or 0) > 0 and not (m.get("looked") or {}).get(kind) for m in reads):
            lacks = next((m["looked"][kind] for m in reversed(reads) if (m.get("looked") or {}).get(kind)), None)
            out[kind] = f"{word} can't be judged: " + (f"these {plural(noun)} don't have {lacks}." if lacks else "the robot was never enabled.")
    return out


def fault_rows(reads, noun="match"):
    """Every alert the robot raised across ``reads`` (oldest first): how many times it began in each, when
    (the times in each), whether it was still up when the log ended, and its trend in :func:`trend`'s words.
    Red lines first, then the worst trends."""
    keys = []
    for r in reads:
        keys += [k for k in (r.get("faults") or {}) if k not in keys]
    rows = []
    # Decision 599. The library writes its counts once there is one, so a log without any is judged by its motor rows.
    ran = [(r.get("enabled_s") is None or r["enabled_s"] >= SHORT_S)
           and (alerts_kept(r) or not (r.get("looked") or {}).get("watch")) for r in reads]
    for k in keys:
        per = [(r.get("faults") or {}).get(k) or {} for r in reads]
        counts = [p.get("count") or 0 for p in per]
        could = [bool(a or c) for a, c in zip(ran, counts)]
        word, sentence = match_trend(counts, reads, noun, could)
        if not word:
            continue
        title, level = fault_title(k)
        rows.append({"key": k, "title": title, "level": level, "counts": counts, "could": could, "trend": word, "trend_text": sentence,
                     "when": [list(p.get("when") or []) for p in per], "on_at_end": [bool(p.get("on_at_end")) for p in per]})
    rows.sort(key=lambda x: (LEVEL_RANK.get(x["level"], 2), TREND_RANK.get(x["trend"], 9), -sum(x["counts"])))
    return rows


_TOLD_RANK = {"info": 1, "warn": 2, "fail": 3}


MATCH_LOG = "the newest match log off this robot on this laptop"
CLOCK_SET = 1.5e9               # a log stamped before 2017 was written by a robot whose clock was never set


def log_checks(read, have=None, now=None):
    """Decision 320: the robot's newest match log, read (:func:`read_match`), as checks in the network
    check's shape for Troubleshoot: the radio going silent (``robotlog-radio``) and the log stopping while
    enabled, a roboRIO restart (``robotlog-restart``). Nothing for a log from before the robot logged its
    radio, or from the simulator.

    Decision 477: and what the Driver Station's last session is read for (dslog.told_findings), each
    under its own id: ``robotlog-can-gone`` for ``dslog-can-gone``, and so on. A controller off the CAN
    bus comes from the log's own motor rows, which see every drop; the rest from what the robot code
    printed. ``have``: the level of each check already made, by id; one the Driver Station's log
    already made, as bad or worse, is not said again.

    Decision 683: ``now``, the time to judge the log's age against. A log from an earlier day (as the
    Driver Station's session, decision 682) fails nothing and passes nothing: a failure then is a warning
    with its age in the line, a pass then says nothing. With no ``now`` the log is judged as it is."""
    if not read or read.get("simulated"):
        return []
    group = "The robot's match log"
    lab = read.get("label") or read.get("name") or "its last log"
    evs = read.get("events") or []
    out = []
    lost = [e for e in evs if e.get("kind") == "radio_lost"]
    if lost:
        longest = max(float(e.get("value") or 0) for e in lost)
        out.append({"id": "robotlog-radio", "group": group, "level": "fail",
                    "title": f"The radio stopped answering the roboRIO {len(lost)} time{'s' if len(lost) != 1 else ''} "
                             f"in the robot's last log, {lab} (longest {longest:.0f} s)",
                    "why": " ".join(f"{e['when']}: {e['text']}" for e in lost[:3])})
    elif read.get("radio_answered"):
        out.append({"id": "robotlog-radio", "group": group, "level": "ok",
                    "title": f"The radio answered the roboRIO all through the robot's last log, {lab}",
                    "why": "The robot asks its radio for its status every 6 s or so; it never went quiet."})
    cut = [e for e in evs if e.get("kind") == "log_cut"]
    if cut:
        out.append({"id": "robotlog-restart", "group": group, "level": "fail",
                    "title": f"The robot's last log, {lab}, stops while the robot was enabled",
                    "why": cut[0]["text"]})
    elif read.get("duration_s"):
        out.append({"id": "robotlog-restart", "group": group, "level": "ok",
                    "title": f"The robot's last log, {lab}, ran to the end without a restart",
                    "why": "It ended with the robot disabled: no roboRIO reboot or crash mid-run."})
    new = lambda cid, level: _TOLD_RANK.get((have or {}).get(cid), 0) < _TOLD_RANK.get(level, 0)  # noqa: E731
    drops = [e for e in evs if e.get("kind") == "dropout"]
    reboots = [e for e in evs if e.get("kind") == "reboot"]
    if drops and new("dslog-can-gone", "warn"):
        names = []
        for e in drops:
            names += [x for x in (e.get("where") or {}).get("devices") or [] if x not in names]
        longest = max(float(e.get("value") or 0) for e in drops)
        out.append({"id": "robotlog-can-gone", "group": group, "level": "warn",
                    "title": f"{', '.join(names[:4])}{f' and {len(names) - 4} more' if len(names) > 4 else ''} dropped "
                             f"off the CAN bus in the robot's last log, {lab} ({len(drops)} time"
                             f"{'s' if len(drops) != 1 else ''}, longest {longest:.2f} s)",
                    "why": " ".join(f"{e['when']}: {e['text']}" for e in drops[:3])
                           + " While a controller is gone, its motor does nothing the code asks. With the robot "
                             "on, wiggle its CAN plugs and its power wires and watch for it to drop again."})
    # Decision 490: the log's own motor rows count each time a controller rebooted (it lost power for a moment).
    if reboots and new("dslog-rebooted", "warn"):
        names = []
        for e in reboots:
            names += [x for x in (e.get("where") or {}).get("devices") or [] if x not in names]
        near = [d for d in drops for e in reboots if d.get("t") is not None and e.get("t") is not None
                and 0 <= d["t"] - e["t"] <= dslog.REBOOT_NEAR_S]
        out.append({"id": "robotlog-rebooted", "group": group, "level": "warn",
                    "title": f"{', '.join(names[:4])}{f' and {len(names) - 4} more' if len(names) > 4 else ''} rebooted "
                             f"in the robot's last log, {lab} ({len(reboots)} time{'s' if len(reboots) != 1 else ''}): "
                             "lost power for a moment",
                    "devices": names,
                    "why": " ".join(f"{e['when']}: {e['text']}" for e in reboots[:3])
                           + " A controller restarts when its power drops out: a loose power lead or connector, a PDH "
                             "terminal that isn't clamped, or the battery sagging under a heavy load. With the robot "
                             "off, tug each power wire to it, at both ends." + dslog.after_reboot(names)
                           + (" A controller dropped off the CAN bus within seconds of it: a CAN cable that comes loose "
                              "doesn't restart a controller, so check the power first." if near else "")})
    # Decision 478: the roboRIO's own count of the times it stopped hearing the Driver Station while enabled.
    stops = [e for e in evs if e.get("kind") == "comms_disable" and e.get("level") == "error"]
    if stops and new("dslog-comms-timeout", "warn"):
        n = sum(max(1, int(e.get("value") or 1)) for e in stops)
        out.append({"id": "robotlog-comms-timeout", "group": group, "level": "warn",
                    "title": f"The roboRIO switched the motors off {n} time{'s' if n != 1 else ''} in the robot's last "
                             f"log, {lab}: it had stopped hearing the Driver Station",
                    "why": " ".join(f"{e['when']}: {e['text']}" for e in stops[:3])})
    for f in dslog.told_findings(read.get("told"), f"In the robot's last log, {lab}"):
        if (new(f["id"], f["level"]) and not (drops and f["kind"] in ("can_gone", "spark_quiet"))
                and not (reboots and f["kind"] == "rebooted")):
            out.append({"id": "robotlog-" + f["id"].split("-", 1)[1], "group": group, "level": f["level"],
                        "title": f["title"],
                        "why": f["why"] + " A match log keeps a printed line once when it repeats word for word, "
                                          "so it may have been said more often."})
    mtime = read.get("mtime") or 0
    old = dslog.aged({"ended": mtime}, now) if now is not None and mtime > CLOCK_SET else ""
    return [dslog.earlier(c, old, MATCH_LOG) for c in out] if old else out


CHECKED = [("brownout", "Brownouts"), ("near_miss", f"Near brownouts (dips under {BATT.NEAR_MISS_V:.1f} V)"), ("busoff", "The CAN bus shutting down"), ("dropout", "Devices dropping off CAN"),
           ("reboot", "Controllers rebooting"), ("breaker", "Breakers tripping"), ("guard", "Motors overheating"),
           ("overrun", "Long robot loops"), ("watch", "The robot's swerve checks"), ("jam", "Jams"),
           ("damage", "Trouble right after a hit"), ("tag", "Tags in the wrong place"),
           ("path_end", "Autos stopping away from their path's end"), ("set_down", "The robot set down away from its auto's start"), ("estop", "Emergency stops")]


SHORT_S = 10          # a log enabled for less than this says little


def compare_autos(paths, pick=None, wiring_map=None, cache=READS):
    """Decision 322, Compare autos: each match's auto path, oldest first, and where the picked ones
    split. ``pick``: the match files to compare; None picks the newest match's auto and every other
    that ran it (:func:`autocompare.default_pick`)."""
    reads, bad = [], []
    for p in paths:
        try:
            reads.append(read_match(p, wiring_map, cache))
        except Exception as e:  # noqa: BLE001 - one unreadable log never hides the rest
            bad.append(f"{os.path.basename(p)}: {e}")
    reads.sort(key=lambda m: m["mtime"])
    ms = [{"name": m["name"], "label": m["label"], "auto": m.get("auto") or {"ran": False, "why": "Read before autos "
           "were compared: read again."}} for m in reads]
    if pick is None:
        picked, why = AC.default_pick(ms)
    else:
        names = {m["name"] for m in ms if m["auto"].get("ran")}
        picked, why = [x for x in pick if x in names], "Picked by hand."
    by = {m["name"]: m for m in ms}
    tracks = [(by[x]["label"], by[x]["auto"]["points"]) for x in picked]
    sides = {by[x]["auto"].get("alliance") for x in picked} - {None}
    names = {by[x]["auto"].get("name") for x in picked} - {None}
    warn = []
    if len(sides) > 1:
        warn.append("These ran from both alliances' sides: PathPlanner flips an auto for red, so the runs are on "
                    "opposite halves of the field. Compare one side's at a time.")
    if len(names) > 1:
        warn.append("These ran different autos (" + ", ".join(sorted(names)) + "): their paths are meant to differ.")
    out = {"ok": True, "dt": AC.DT, "split_in": round(AC.SPLIT_M * AC.IN), "split_deg": AC.SPLIT_DEG,
           "matches": [{"name": m["name"], "label": m["label"], "ran": m["auto"].get("ran", False),
                        "auto": m["auto"].get("name"), "alliance": m["auto"].get("alliance"),
                        "length_s": m["auto"].get("length_s"), "why": m["auto"].get("why"),
                        "points": m["auto"].get("points") or []} for m in ms],
           "picked": picked, "picked_why": why, "warn": warn, "unreadable": bad + partly(reads),
           "named": any(m["auto"].get("name") for m in ms)}
    out.update(AC.compare(tracks))
    return out


def report(paths, wiring_map=None, ds_sessions=None, cache=READS, noun="match", ledger=False):
    """The whole after-the-match report for these match logs (any order). ``noun``: "log" words it for
    the shop (Troubleshoot's From the logs). ``ledger``: also keep each match's battery measurement in
    the battery history (decision 421: the app does; a test reading made-up logs doesn't)."""
    # Both Driver Stations' logs: NI's .dslog and the FIRST Driver Station's .wpilog (2027).
    sessions = dslog.find_logs() + [(f, None) for f in dslog.find_first_ds_logs()] if ds_sessions is None else ds_sessions
    reads, bad = [], []
    for p in paths:
        try:
            reads.append(read_match(p, wiring_map, cache, [f for f, _ in sessions if f.lower().endswith(".dslog")]))
        except Exception as e:  # noqa: BLE001 - one unreadable log never hides the rest
            bad.append(f"{os.path.basename(p)}: {e}")
    reads.sort(key=lambda m: m["mtime"])
    if ledger:
        feed_battery_history(reads)
    reads = told_apart(reads)
    ds = [ds_session_for(m, sessions) for m in reads]
    mine = (wiring_map or {}).get("ownChecks") or []
    if mine:
        from . import ownchecks
        for m in reads:
            try:
                m["own"] = ownchecks.run(m["path"], mine, cache)
            except Exception:  # noqa: BLE001 - a team's check never costs it the rest of the report
                m["own"] = ownchecks.none(mine)
    found = issues(reads, ds, wiring_map, noun)
    bq = BQ.judge_logs([m["bq"] for m in reads], wiring_map) if reads else []
    found += from_build_quality(bq, len(reads), found)
    found = one_can_row(found)
    tags, tag_notes = tag_issues(reads, (wiring_map or {}).get("tagOffsets"), noun)
    found += tags
    found.sort(key=lambda x: (LEVEL_RANK.get(x["level"], 2), TREND_RANK.get(x["trend"], 9)))
    kinds = {x["kind"] for x in found} | {"watch" for x in found if x["kind"] == "watch_group"}
    # Decision 391: a check counts only the logs that could have shown the trouble.
    clean, blind = [], []
    for k, words in CHECKED:
        could = [m for m in reads if (m.get("enabled_s") or 0) > 0 and not (m.get("looked") or {}).get(k)]
        short = len(reads) - len(could)
        if short and not could and reads:
            lacks = next((m["looked"][k] for m in reversed(reads) if (m.get("looked") or {}).get(k)), None)
            why = next((m["tags"]["why"] for m in reversed(reads) if (m.get("tags") or {}).get("why")), None) if k == "tag" else None
            blind.append(f"{words}: " + (f"{why}." if why else f"these {plural(noun)} don't have {lacks}." if lacks else "the robot was never enabled."))
        elif could and k not in kinds:
            clean.append(_none_in(f"{words}: none", len(could), len(reads), noun))
    for c in mine if reads else []:         # decision 570
        could = [m for m in reads if m["own"][c["id"]]["has"]]
        if not could:
            blind.append(f"Your check \"{c['name']}\": these {plural(noun)} don't have {ownchecks.label(c['key'])}.")
        elif not any(m["own"][c["id"]]["count"] for m in could):
            clean.append(_none_in(f"Your check \"{c['name']}\": none", len(could), len(reads), noun))
    # Decision 598: these three said "none" without saying of how many, or of logs that could not show it.
    linked = sum(1 for d in ds if d)
    if linked and "ds_drop" not in kinds:
        clean.append(_none_in("The Driver Station's link: no drops", linked, len(reads), noun,
                              "without a Driver Station log on this laptop"))
    radio = [m for m in reads if m.get("radio_answered")]
    if radio and "radio_lost" not in kinds:
        clean.append(_none_in("The radio answering the roboRIO: never went quiet", len(radio), len(reads), noun))
    ran = [m for m in reads if (m.get("enabled_s") or 0) > 0 and not m.get("simulated")]
    if ran and "log_cut" not in kinds:
        clean.append(_none_in("The roboRIO restarting mid-run: none", len(ran), len(reads), noun))
    cant = blind + [f"{x}." for x in tag_notes]
    off = [m["label"] for m in reads if (m.get("enabled_s") or 0) < SHORT_S]
    if off and len(off) < len(reads):
        cant.append(f"{', '.join(off)}: enabled under {SHORT_S} s, so there was little to see.")
    used = [f"{m['label']}: {x}" for m in reads for x in (m.get("others") or {}).get("used") or []]
    cant += [f"{m['label']}: not used. {x}" for m in reads for x in (m.get("others") or {}).get("unused") or []]
    if reads and not any(ds):
        cant.append(f"The link to the robot, and the error behind a robot code crash: no Driver Station log on this laptop for these "
                    f"{plural(noun)}. The drive team's laptop has them: run this there too, or copy its Log Files folder.")
    real = [m for m in reads if not m.get("simulated")]
    if real and not any(m.get("radio_logged") for m in real):
        cant.append("The radio: these logs don't have the robot's own radio checks (its Sloth Tune library is too old). "
                    "Deploy the current robot library and the next logs will.")
    sims = sum(1 for m in reads if m.get("simulated"))
    if sims:
        cant.append(f"{sims} of these logs came from the simulator: build quality skips them, and no wiring was tested.")
    cant.append("What only eyes and hands find: a loose bolt with no electrical sign, worn tread, a bent or cracked "
                "part, a frayed belt. " + ("Look and touch: the logs can't." if noun == "log"
                                          else "The Post-flight list's checks are still a person's."))
    matches = [{"name": m["name"], "label": m["label"], "mtime": m["mtime"], "fms": m["fms"], "simulated": m["simulated"],
                "duration_s": m["duration_s"], "enabled_s": m.get("enabled_s"), "battery": m["battery"], "battery_min": m["battery_min"],
                "events": len(m.get("events") or []), "ds": (d or {}).get("name")} for m, d in zip(reads, ds)]
    acute_all = [dict(a, match=m["label"], file=m["name"]) for m in reversed(reads) for a in (m.get("acute") or [])]
    return {"ok": True, "matches": matches, "issues": found, "clean": clean, "cant_see": cant, "used": used, "unreadable": bad + partly(reads),
            "enabled_s": sum(m.get("enabled_s") or 0 for m in reads), "trends": trends(reads), "acute": acute_all, "faults": fault_rows(reads, noun),
            "faults_logged": any(alerts_kept(m) for m in reads), "acute_blind": acute_blind(reads, noun)}
