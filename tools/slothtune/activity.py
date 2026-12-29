"""Decision 440 (Stuart 12-25): what the robot was doing when something went wrong.

One match log read as a timeline: the commands that were running (nested the way the robot code
grouped them), which motors were working, which buttons were held and the mode the robot was in, and
on the same clock every error, warning and alert the log holds, with the battery, the current, the
CAN bus and the loop time under them. Pick a problem and it says what was running at that moment,
what had just started and what had just ended.

What each part needs:

* **Commands** need robot code with Sloth Tune's command log (``CommandLog.java``, December 2026). It
  writes ``SlothTune/Commands/Active``, every running command as ``path|needs|kinds`` (parents first),
  and ``SlothTune/Commands/Ended``, each top-level command that ended as ``seq|element|how|by``. A
  command is drawn from the first sample it is in to the first sample it is missing from. A 2027 robot
  on Commands v3 needs none of that: WPILib's scheduler logs itself (:mod:`commandsv3`, decision 501).
* **Motors, buttons, the mode and the numbers** come from any log the library wrote.
* **Console lines** come from AdvantageKit's ``Console`` output when the log has one.

A robot with no match log on this laptop is read from the Driver Station's own session instead
(:func:`read_ds`, decision 473): the mode, the battery, the roboRIO and the link, with every drop,
freeze, brownout, error and warning on the same clock, and no commands, motors or buttons.

What it can't say: that a command CAUSED a problem. A problem that came while a command ran, or just
after it started, is a place to look (decision 432): the same problems can come from the battery, a
hit or a loose plug whatever the code was doing. A command that ran the whole time explains nothing,
so only ones that ran for part of it are named, and only when the problems bunch up under them more
than chance would (a one-sided binomial test, :data:`CHANCE`).
"""

from __future__ import annotations

import bisect
import hashlib
import json
import math
import os
import re

from . import logsummary as L

ACT_VERSION = 7
COMMANDS = "/RealOutputs/SlothTune/Commands/"
ACTIVE, ENDED = COMMANDS + "Active", COMMANDS + "Ended"
CONSOLE = "/RealOutputs/Console"
PREFIXES = (COMMANDS, CONSOLE)            # added to what logsummary reads
MOTORS = "/RealOutputs/Motors/"
TEST = "/RealOutputs/SlothTune/Test"

EDGE_S = 0.06          # an end logged this close to a block's end is that block's end (three loops)
BEFORE_S = 1.0         # "had just started" and "had just ended": within this long before a problem
MOMENT_S = 0.3         # problems this close together are one moment, counted once
WORK_V, WORK_A = 1.0, 3.0   # a motor is working with this many volts on it, or drawing this many amps
JOIN_S = 0.35          # the motors are logged ten times a second: gaps under this are one stretch
BLIP_S = 0.08          # a stretch shorter than this is one sample: not drawn
SAME_S = 2.0           # the same console line again within this long is the same mark, counted
MARKS_MAX = 600
BLOCKS_MAX = 4000      # per lane
BUCKETS = 1500         # points across the log for each number drawn under the lanes (0.1 s in a match) ...
BUCKET_S = 0.1         # ... and as many more as a longer log needs for that (decision 625), up to
BUCKETS_MAX = 12000    # this many: 20 minutes of it, and a point is wider past that
CHANCE = 0.05          # a suspect's problems would bunch up like this by luck less often than this
SHARE_MAX = 0.6        # a thing running more of the enabled time than this explains nothing
FT = 3.28084

KIND_WORDS = {"default": "the default command", "seq": "runs its steps in order",
              "par": "runs these together", "race": "runs these together; the first to finish ends them all",
              "deadline": "runs these together until its deadline command finishes",
              "pick": "picks one to run", "repeat": "runs it again each time it finishes",
              "defer": "built when it started", "path": "drives a path; its markers' commands show under it"}
XBOX = ["A", "B", "X", "Y", "Left bumper", "Right bumper", "Back", "Start", "Left stick", "Right stick"]
POV = {0: "D-pad up", 45: "D-pad up-right", 90: "D-pad right", 135: "D-pad down-right", 180: "D-pad down",
       225: "D-pad down-left", 270: "D-pad left", 315: "D-pad up-left"}
STRIPS = [("battery", "Battery", "V", ("/SystemStats/BatteryVoltage", "/PowerDistribution/Voltage"), "min", 1.0),
          ("amps", "Total current", "A", ("/PowerDistribution/TotalCurrent",), "max", 1.0),
          ("can", "CAN bus use", "%", ("/SystemStats/CANBus/Utilization",), "max", 100.0),
          ("loop", "Loop time", "ms", ("/RealOutputs/LoggedRobot/FullCycleMS",), "max", 1.0),
          ("cmdms", "Commands' time", "ms", (COMMANDS + "SchedulerMS",), "max", 1.0)]      # 2027 only (502)


# ------------------------------------------------------------------------------------------- commands

def node(entry):
    """One ``path|needs|kinds`` entry as a dict. A path element is ``name``, ``name#3`` for step 3 of a
    sequence, or ``name#2`` for the second of two running commands with one name."""
    path, needs, kinds = (str(entry).split("|") + ["", ""])[:3]
    parts = path.split("/")
    name, _, n = parts[-1].partition("#")
    return {"path": path, "name": name or "(no name)", "n": int(n) if n.isdigit() else None,
            "depth": len(parts) - 1, "parent": "/".join(parts[:-1]) or None,
            "needs": [x for x in needs.split(",") if x], "kinds": [x for x in kinds.split(",") if x]}


def label_of(path):
    """'Score > Drive to tag' from 'Score/Drive to tag#2'."""
    return " > ".join(p.partition("#")[0] or "(no name)" for p in str(path).split("/"))


GROUP_NAME = re.compile(r"(?:Sequential|Parallel)CommandGroup|Parallel(?:Race|Deadline)Group|ProxyCommand")


def said_of(path):
    """Decision 575: ``(words, unnamed)``: a command's label without the groups inside it that nobody named, and
    whether it is one of those itself. "W auto > SequentialCommandGroup > Path one" says no more than
    "W auto > Path one". A group that was scheduled by itself keeps its name: it is all there is to say."""
    parts = label_of(path).split(" > ")
    return (" > ".join(parts[:1] + [p for p in parts[1:] if not GROUP_NAME.fullmatch(p)]),
            len(parts) > 1 and bool(GROUP_NAME.fullmatch(parts[-1])))


def command_blocks(series, end):
    """``(blocks, instants)`` from the robot's command log. A block: one command from the first sample
    it was running in to the first it was missing from (``how``: finished, interrupted, or running when
    the log ended; None for a child, whose end the robot doesn't report). An instant: a top-level
    command that started and ended inside one loop, so it was never seen running."""
    open_, blocks = {}, []
    for t, entries in series.get(ACTIVE) or []:
        now = {}
        for e in entries or []:
            n = node(e)
            now[n["path"]] = n
        for path in [p for p in open_ if p not in now]:
            b = open_.pop(path)
            b["t1"] = t
            blocks.append(b)
        for path, n in now.items():
            if path not in open_:
                up = now.get(n["parent"])
                # Its number is its step when its parent runs its children in order.
                # Decision 504: a default command's own steps run whenever it does, so they are the default too.
                idle = "default" in n["kinds"] or bool((open_.get(n["parent"]) or {}).get("idle"))
                open_[path] = dict(n, t0=t, t1=None, how=None, by=None, idle=idle,
                                   step=n["n"] if up and "seq" in up["kinds"] else None)
    for b in open_.values():
        b.update(t1=max(end, b["t0"]), how="running")
        blocks.append(b)
    instants = []
    for t, entries in series.get(ENDED) or []:
        for e in entries or []:
            parts = (str(e).split("|") + ["", "", ""])[:4]
            el, how, by = parts[1], parts[2] or "finished", parts[3] or None
            tops = [b for b in blocks if b["depth"] == 0 and b["path"] == el]
            mine = next((b for b in tops if abs(b["t1"] - t) <= EDGE_S and b["how"] in (None, "running")), None)
            if mine is None:
                # The same command started again in the loop it ended in: the robot's list never
                # changed, so one block covers both. The end splits it, and its children with it.
                over = next((b for b in tops if b["t0"] + EDGE_S < t < b["t1"] - EDGE_S), None)
                if over is not None:
                    for b in [x for x in blocks if (x is over or x["path"].startswith(el + "/"))
                              and x["t0"] < t < x["t1"]]:
                        blocks.append(dict(b, t0=t))
                        b.update(t1=t, how=how if b is over else b["how"], by=by if b is over else b["by"])
                    continue
                instants.append({"t": t, "name": el.partition("#")[0], "how": how, "by": by})
                continue
            mine.update(how=how, by=by)
            if how == "interrupted":       # what it was running stopped with it
                for b in blocks:
                    if b["path"].startswith(el + "/") and abs(b["t1"] - mine["t1"]) <= EDGE_S and b["how"] is None:
                        b["how"] = "interrupted"
    for b in blocks:
        b["label"] = label_of(b["path"])
        b["said"], b["unnamed"] = said_of(b["path"])
        b["top"] = b["path"].split("/")[0].partition("#")[0]
    blocks.sort(key=lambda b: (b["t0"], b["depth"], b["path"]))
    return blocks, instants


def layout(blocks):
    """Gives each block its ``row`` and returns how many rows there are. Top-level commands that overlap
    get their own tracks (a command keeps the track its name had before when it is free); a command's
    children sit under it, one row a level."""
    tracks = []                     # each: {"end", "name", "deep"}
    tops = [b for b in blocks if b["depth"] == 0]
    kids = {}
    for b in blocks:
        if b["depth"]:
            kids.setdefault(b["path"].split("/")[0], []).append(b)
    place = {}
    for b in tops:
        free = [k for k, tr in enumerate(tracks) if tr["end"] <= b["t0"] + 1e-9]
        k = next((k for k in free if tracks[k]["name"] == b["name"]), free[0] if free else None)
        if k is None:
            tracks.append({"end": 0.0, "name": None, "deep": 0})
            k = len(tracks) - 1
        mine = [c for c in kids.get(b["path"], []) if c["t0"] >= b["t0"] - EDGE_S and c["t1"] <= b["t1"] + EDGE_S]
        tracks[k].update(end=b["t1"], name=b["name"],
                         deep=max([tracks[k]["deep"]] + [c["depth"] for c in mine]))
        place[id(b)] = k
        for c in mine:
            place[id(c)] = k
    base, at = [], 0
    for tr in tracks:
        base.append(at)
        at += tr["deep"] + 1
    for b in blocks:
        k = place.get(id(b))
        b["row"] = (base[k] if k is not None else at) + b["depth"]
    return max(b["row"] for b in blocks) + 1 if blocks else 0


# ------------------------------------------------------------------------------- motors, buttons, tests

def _steps(seq):
    """A logged value holds until its next record: ``[(t, value)]`` with empty values dropped."""
    return [(t, v) for t, v in seq or [] if v is not None and v == v]


def _stretches(times, on, end):
    """``[(t0, t1)]`` where ``on(t)`` holds, judged at each time and held to the next."""
    out, start = [], None
    for t in times:
        if on(t) and start is None:
            start = t
        elif not on(t) and start is not None:
            out.append((start, t))
            start = None
    if start is not None:
        out.append((start, max(end, start)))
    return out


def join(spans, gap=JOIN_S, least=BLIP_S):
    """Stretches closer than ``gap`` made one; ones shorter than ``least`` dropped."""
    out = []
    for a, b in sorted(spans):
        if out and a - out[-1][1] <= gap:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return [(a, b) for a, b in out if b - a >= least]


class _Held:
    """A step series read at rising times."""

    def __init__(self, seq):
        self.seq, self.i, self.v = seq, 0, None

    def at(self, t):
        while self.i < len(self.seq) and self.seq[self.i][0] <= t:
            self.v = self.seq[self.i][1]
            self.i += 1
        return self.v


def motor_spans(series, name, end):
    """``[(t0, t1, peak amps)]``: when this motor was working (volts on it, or drawing current)."""
    volts, amps = _steps(series.get(f"{MOTORS}{name}/AppliedVolts")), _steps(series.get(f"{MOTORS}{name}/Amps"))
    if not volts and not amps:
        return []
    times = sorted({t for t, _ in volts} | {t for t, _ in amps})
    hv, ha = _Held(volts), _Held(amps)
    state = {}
    for t in times:
        v, a = hv.at(t), ha.at(t)
        state[t] = (abs(v or 0.0) >= WORK_V or (a or 0.0) >= WORK_A, a or 0.0)
    out = []
    for a, b in join(_stretches(times, lambda t: state[t][0], end)):
        i, j = bisect.bisect_left(times, a), bisect.bisect_right(times, b)
        out.append((a, b, max((state[t][1] for t in times[i:j]), default=0.0)))
    return out


def motor_lanes(series, end):
    """One lane for the drive motors, one for the steering, and one for each other motor: a block
    wherever any of its motors was working, with the most current any drew."""
    groups = {}
    for m in L.motors_in(series):
        low = m.lower()
        g = "Drive motors" if low.endswith(" drive") else "Steer motors" if low.endswith(" steer") else m
        groups.setdefault(g, []).append(m)
    lanes = []
    order = sorted(groups, key=lambda g: (g not in ("Drive motors", "Steer motors"), g != "Drive motors", g.lower()))
    for g in order:
        spans = [s for m in groups[g] for s in motor_spans(series, m, end)]
        if not spans:
            continue
        blocks = []
        for a, b in join([(a, b) for a, b, _ in spans]):
            peak = max((p for x, y, p in spans if x < b and y > a), default=0.0)
            blocks.append({"row": 0, "t0": a, "t1": b, "name": g if len(groups[g]) > 1 else "Working",
                           "note": f"up to {peak:.0f} A" if peak >= 1 else ""})
        lanes.append({"key": "motor:" + g, "label": g, "kind": "motor", "rows": 1, "blocks": blocks[:BLOCKS_MAX],
                      "motors": groups[g]})
    return lanes


def button_lanes(series, end):
    """One lane per controller that had a button pressed: a block for each press, a row for each
    button used. An Xbox-style controller's buttons, triggers and D-pad are named; others are numbered."""
    lanes = []
    for p in range(6):
        b = f"/DriverStation/Joystick{p}/"
        xbox = bool(L._value_at(series.get(b + "Xbox") or [], end))
        presses = {}                    # name -> [(t0, t1)]
        vals = [(t, int(v)) for t, v in series.get(b + "ButtonValues") or [] if isinstance(v, (int, float))]
        if vals:
            times = [t for t, _ in vals]
            held = dict(vals)
            for bit in range(max(v for _, v in vals).bit_length()):
                spans = _stretches(times, lambda t, bit=bit: held[t] >> bit & 1, end)
                if spans:
                    presses[XBOX[bit] if xbox and bit < len(XBOX) else f"Button {bit + 1}"] = spans
        axes = [(t, v) for t, v in series.get(b + "AxisValues") or [] if isinstance(v, list)]
        if xbox and axes:
            times, held = [t for t, _ in axes], dict(axes)
            for i, name in ((2, "Left trigger"), (3, "Right trigger")):
                spans = _stretches(times, lambda t, i=i: len(held[t]) > i and (held[t][i] or 0) > 0.5, end)
                if spans:
                    presses[name] = spans
        povs = [(t, v) for t, v in series.get(b + "POVs") or [] if isinstance(v, list)]
        if povs:
            times, held = [t for t, _ in povs], dict(povs)
            for ang, name in POV.items():
                spans = _stretches(times, lambda t, ang=ang: bool(held[t]) and held[t][0] == ang, end)
                if spans:
                    presses[name] = spans
        if not presses:
            continue
        blocks = []
        for row, (name, spans) in enumerate(presses.items()):
            blocks += [{"row": row, "t0": a, "t1": b_, "name": name, "note": ""} for a, b_ in spans]
        blocks.sort(key=lambda x: x["t0"])
        lanes.append({"key": f"buttons:{p}", "label": f"Controller {p} buttons", "kind": "button",
                      "rows": len(presses), "blocks": blocks[:BLOCKS_MAX]})
    return lanes


def test_lane(series, end):
    """Sloth Tune's own tests, when one ran in this log."""
    seq = [(t, str(v or "")) for t, v in series.get(TEST) or []]
    blocks = []
    for i, (t, v) in enumerate(seq):
        if v:
            blocks.append({"row": 0, "t0": t, "t1": seq[i + 1][0] if i + 1 < len(seq) else max(end, t), "name": v, "note": ""})
    return [{"key": "test", "label": "Sloth Tune test", "kind": "test", "rows": 1, "blocks": blocks}] if blocks else []


# --------------------------------------------------------------------------------------------- marks

_ERR = re.compile(r"^\s*(error\b|.*\bunhandled\b|.*exception\b)", re.I)
_WARN = re.compile(r"^\s*(warning\b|.*\boverrun\b|.*\bnot fed\b|.*\btimed? ?out\b)", re.I)
_TRACE = re.compile(r"^\s+at\s|^\s*\.\.\. \d+ more")
_DIGITS = re.compile(r"\d+(\.\d+)?")


def console_marks(series, ph):
    """The errors and warnings the robot code printed, each line a mark. The same line again within
    :data:`SAME_S` (its numbers ignored) is counted on the first, not listed again."""
    out, last = [], {}
    for t, text in series.get(CONSOLE) or []:
        for line in str(text or "").splitlines():
            if not line.strip() or _TRACE.match(line):
                continue
            level = "error" if _ERR.match(line) else "warn" if _WARN.match(line) else None
            if not level:
                continue
            words = line.strip()[:300]
            key = _DIGITS.sub("#", words)
            m = last.get(key)
            if m is not None and t - m["t1"] <= SAME_S:
                m["n"] += 1
                m["t1"] = t
                continue
            m = {"t": t, "t1": t, "n": 1, "level": level, "text": words, "kind": "console",
                 "when": L._when(t, ph), "src": "what the robot code printed"}
            last[key] = m
            out.append(m)
    return out


def slow_marks(series, ph):
    """Decision 502: the loops the 2027 command scheduler alone made late, by the command that took the most.
    The same command again within SAME_S is the same mark, counted, with its worst loop's words."""
    out, last = [], {}
    for s in (getattr(series, "command_times", None) or {}).get("slow") or []:
        top = s["top"][0][0] if s["top"] else None
        text = f"The commands took {s['ms']:.0f} ms of a 20 ms loop"
        if s["top"]:
            text += ": " + " and ".join(f"{x:.0f} ms in {n}" for n, x in s["top"])
        if s["rest_ms"] >= 5:
            text += f"{';' if s['top'] else ':'} {s['rest_ms']:.0f} ms outside any command (triggers and what runs beside them)"
        m = last.get(top)
        if m and s["t"] - m["t1"] <= SAME_S:
            m["t1"], m["n"] = s["t"], m["n"] + 1
            if s["ms"] > m["ms"]:
                m["ms"], m["text"] = s["ms"], text
            continue
        on = any(a <= s["t"] < b for a, b, mode in ph if mode != "disabled")
        last[top] = {"t": s["t"], "t1": s["t"], "n": 1, "level": "warn" if on else "info", "text": text, "ms": s["ms"],
                     "kind": "slow_command", "when": L._when(s["t"], ph), "src": "the command scheduler's own timing"}
        out.append(last[top])
    for m in out:
        del m["ms"]
    return out


def marks_of(summary, series, ph):
    """Every error, warning and alert in the log on one clock: the summary's events, the robot's own
    alerts as they began (decision 321), and the console's errors and warnings."""
    out = []
    for e in summary.get("events") or []:
        if e.get("kind") == "gain" or e.get("level") not in ("error", "warn", "info"):
            continue
        out.append({"t": e["t"], "t1": e["t"], "n": 1, "level": e["level"], "text": e["text"],
                    "kind": e.get("kind") or "event", "when": e.get("when") or L._when(e["t"], ph),
                    "src": "the match log"})
    faults = summary.get("faults") or {}
    if faults:
        from . import postmatch as PM
        for key, f in faults.items():
            title, level = PM.fault_title(key)
            for t in f.get("t") or []:
                out.append({"t": t, "t1": t, "n": 1, "level": "error" if level == "bad" else "warn",
                            "text": "The robot raised an alert: " + title,
                            "kind": "alert", "when": L._when(t, ph), "src": "the robot's own alerts"})
    out += console_marks(series, ph) + slow_marks(series, ph)
    out.sort(key=lambda m: (m["t"], {"error": 0, "warn": 1}.get(m["level"], 2)))
    left_out = 0
    if len(out) > MARKS_MAX:
        keep = sorted(out, key=lambda m: ({"error": 0, "warn": 1}.get(m["level"], 2), m["t"]))[:MARKS_MAX]
        left_out = len(out) - len(keep)
        out = sorted(keep, key=lambda m: m["t"])
    return out, left_out


def near(t, blocks, lanes):
    """What was going on at ``t``: the commands running (the innermost of each branch, named with its
    parents), the ones that had started or ended within :data:`BEFORE_S` before it, the motors working
    and the buttons held. A group nobody named is left out of all of them (decision 575)."""
    on = [b for b in blocks if b["t0"] <= t < b["t1"] or (b["t0"] == b["t1"] == t)]
    paths = {b["path"] for b in on}
    leaves = [b for b in on if not any(p.startswith(b["path"] + "/") for p in paths)]
    out = {"commands": list(dict.fromkeys(b["said"] for b in leaves if not b.get("idle"))),
           "defaults": list(dict.fromkeys(b["said"] for b in leaves if b.get("idle"))),
           "began": [[b["said"], round(t - b["t0"], 2)] for b in on if 0 <= t - b["t0"] <= BEFORE_S and not b["unnamed"]],
           "ended": [[b["said"], round(t - b["t1"], 2), b["how"]] for b in blocks
                     if 0 < t - b["t1"] <= BEFORE_S and not b["unnamed"]],
           "motors": [], "buttons": []}
    for ln in lanes:
        hit = [b for b in ln["blocks"] if b["t0"] <= t < b["t1"]]
        if ln["kind"] == "motor" and hit:
            out["motors"].append(ln["label"] + (f" ({hit[0]['note']})" if hit[0]["note"] else ""))
        elif ln["kind"] == "button":
            out["buttons"] += [f"{b['name']} (controller {ln['key'].split(':')[1]})" for b in hit]
    return out


# ------------------------------------------------------------------------------------------ suspects

def _overlap(spans, windows):
    return sum(max(0.0, min(b, d) - max(a, c)) for a, b in spans for c, d in windows)


def _merged(spans):
    return join(spans, gap=0.0, least=0.0)


def tail(n, total, share):
    """The chance of ``n`` or more of ``total`` landing in a ``share`` of the time by luck alone."""
    share = min(1.0, max(0.0, share))
    return sum(math.comb(total, k) * share ** k * (1 - share) ** (total - k) for k in range(n, total + 1))


def moments(marks, enabled):
    """Problem moments: the errors and warnings that came while the robot was enabled, with ones closer
    than :data:`MOMENT_S` counted as one (a brownout, the alert it raised and the line it printed are
    one thing that happened)."""
    out = []
    for m in sorted(marks, key=lambda m: m["t"]):
        if m["level"] not in ("error", "warn") or not any(a <= m["t"] <= b for a, b in enabled):
            continue
        if out and m["t"] - out[-1]["t1"] <= MOMENT_S:
            out[-1]["t1"] = m["t"]
            out[-1]["kinds"].add(m["kind"])
            continue
        out.append({"t": m["t"], "t1": m["t"], "kinds": {m["kind"]}})
    return out


def suspects(marks, things, enabled):
    """Decision 432: the things (commands, motors, buttons) the problems bunch up under.

    ``things``: ``{(kind, name): [(t0, t1), ...]}``. One is named when two or more problem moments came
    while it ran, it ran for at most :data:`SHARE_MAX` of the enabled time, and that many landing there
    by luck is less likely than :data:`CHANCE`. Each says how many also came within :data:`BEFORE_S` of
    it starting. A suggestion of where to look, never proof."""
    ms = moments(marks, enabled)
    total = sum(b - a for a, b in enabled)
    out = []
    if len(ms) < 2 or total <= 0:
        return out, len(ms)
    for (kind, name), spans in things.items():
        spans = _merged(spans)
        ran = _overlap(spans, enabled)
        share = ran / total
        if not 0 < share <= SHARE_MAX:
            continue
        inside = [m for m in ms if any(a <= m["t"] < b for a, b in spans)]
        n = len(inside)
        if n < 2:
            continue
        p = tail(n, len(ms), share)
        if p >= CHANCE:
            continue
        starts = [a for a, _ in spans if any(c <= a <= d for c, d in enabled)]
        soon = sum(1 for m in ms if any(0 <= m["t"] - a <= BEFORE_S for a in starts))
        kinds = sorted({k for m in inside for k in m["kinds"]})
        many = kind == "motor" and name.endswith("motors")
        doing = "held" if kind == "button" else "working" if kind == "motor" else "running"
        text = (f"{n} of the {len(ms)} problem moments came while {name} {'were' if many else 'was'} {doing}, "
                f"and {'they were' if many else 'it was'} only {doing} for {max(1, round(100 * share))}% of the enabled time.")
        if soon >= 2:
            text += (f" {soon} came within a second of {'them' if many else 'it'} starting "
                     f"({len(starts)} start{'' if len(starts) == 1 else 's'} in all).")
        out.append({"kind": kind, "name": name, "n": n, "of": len(ms), "share": round(share, 3), "p": p,
                    "soon": soon, "starts": len(starts), "kinds": kinds, "text": text,
                    "t": [round(m["t"], 2) for m in inside]})
    out.sort(key=lambda s: (s["p"], -s["n"]))
    # A command, the motor it runs and the button that starts it cover the very same moments: one
    # suspect, the one that ran least of the time first, the others named after it.
    one = []
    for s in out:
        same = next((m for m in one if m["t"] == s["t"]), None)
        if same is None:
            one.append(dict(s, also=[]))
        else:
            same["also"].append({"kind": s["kind"], "name": s["name"]})
    doing = {"button": "held", "motor": "working", "command": "running"}
    for s in one:
        if s["also"]:
            names = [f"{a['name']} {doing[a['kind']]}" for a in s["also"]]
            s["text"] += " The same moments also had " + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]) + "."
    return one[:6], len(ms)


# --------------------------------------------------------------------------------------------- strips

def points(end):
    """Decision 625: how many points a log ``end`` seconds long is drawn with. A robot waits its turn with its
    code running, so the log of one match can be 20 minutes long: at 1500 points that is one in 0.8 s, and a
    brownout is over in 0.2."""
    return min(max(BUCKETS, math.ceil(end / BUCKET_S)), BUCKETS_MAX)


def strip(series, keys, how, scale, end, buckets=BUCKETS):
    """A number across the log in ``buckets`` points: the lowest (``min``) or highest (``max``) in each
    slice of time, so a dip or a spike between two points is never lost; a slice with no record holds the
    value before it (a log writes a value only when it changes)."""
    seq = next((s for s in (_steps(series.get(k)) for k in keys) if s), None)
    if not seq or end <= 0:
        return None
    dt = end / buckets
    out, held, i = [], None, 0
    pick = min if how == "min" else max
    for k in range(buckets):
        hi = (k + 1) * dt
        got = []
        while i < len(seq) and seq[i][0] < hi:
            got.append(seq[i][1] * scale)
            i += 1
        if got:
            v = pick(got + ([held] if held is not None else []))
            held = got[-1]
        else:
            v = held
        out.append(None if v is None else round(v, 2))
    return out


def speed_strip(series, end, buckets=BUCKETS):
    """The wheels' average speed, ft/s (people hear ft/s), the highest in each slice."""
    states = L.wheel_states(series)
    if not states or end <= 0:
        return None
    seq = [(t, FT * sum(abs(s) for s, _ in st) / len(st)) for t, st in states if st]
    return strip({"k": seq}, ("k",), "max", 1.0, end, buckets)


# ---------------------------------------------------------------------------------------- the whole read

def path_poses(series, ph, blocks):
    """Decision 567: puts on each path's block where the robot thought it was as the path ended (``pose``), and
    answers with the alliance."""
    from . import autocompare as AC
    poses = [(t, q) for t, p in series.get(L.POSE) or [] if (q := AC._pose(p))]
    for b in blocks:
        if "path" in b["kinds"]:
            i = bisect.bisect_right(poses, b["t1"] + 1e-6, key=lambda q: q[0]) - 1
            b["pose"] = [round(v, 3) for v in poses[i][1]] if i >= 0 else None
    auto = next((a for a, _b, mode in ph if mode == "auto"), None)
    return AC.alliance_of(series, auto) if auto is not None else None


def last_auto(series, ph, end):
    """Decision 568: :func:`auto_steps` of a log, without the rest of its timeline."""
    blocks, _ = command_blocks(series, end)
    layout(blocks)
    blocks = blocks[:BLOCKS_MAX]
    alliance = path_poses(series, ph, blocks)
    return auto_steps({"commands": {"blocks": blocks}, "phases": ph, "alliance": alliance})


def read(series, summary=None, name=None):
    """The timeline of one log (see the module's docstring)."""
    summary = summary if summary is not None else L.summarize(series)
    ph = summary.get("phases") or L.phases(series)
    end = float(summary.get("duration_s") or max((s[-1][0] for s in series.values() if s), default=0.0))
    enabled = [(a, b) for a, b, mode in ph if mode != "disabled"]
    blocks, instants = command_blocks(series, end)
    rows = layout(blocks)
    lanes = test_lane(series, end) + motor_lanes(series, end) + button_lanes(series, end)
    marks, left_out = marks_of(summary, series, ph)
    for m in marks:
        m["near"] = near(m["t"], blocks, lanes)
    things = {}
    for b in blocks:
        if not b["idle"] and not b["unnamed"]:     # unnamed groups share a name: together they'd be one suspect
            things.setdefault(("command", b["name"]), []).append((b["t0"], b["t1"]))
    for ln in lanes:
        if ln["kind"] == "motor":
            things[("motor", ln["label"])] = [(b["t0"], b["t1"]) for b in ln["blocks"]]
        elif ln["kind"] == "button":
            for b in ln["blocks"]:
                things.setdefault(("button", f"{b['name']} on controller {ln['key'].split(':')[1]}"), []).append((b["t0"], b["t1"]))
    sus, n_moments = suspects(marks, things, enabled)
    strips = []
    for key, label, unit, keys, how, scale in STRIPS:
        v = strip(series, keys, how, scale, end, points(end))
        if v:
            strips.append({"key": key, "label": label, "unit": unit, "how": how, "values": v})
    sp = speed_strip(series, end, points(end))
    if sp:
        strips.append({"key": "speed", "label": "Wheel speed", "unit": "ft/s", "how": "max", "values": sp})
    needs = sorted({n for b in blocks for n in b["needs"]})
    cant = []
    if not series.get(ACTIVE):
        cant.append("Which commands were running: this log has no command list. The robot code needs Sloth Tune's "
                    "library from December 2026 or later (deploy it, then the next log has them).")
    if getattr(series, "commands_v3", False):
        cant.append("How each command ended, and what kind of group it was: the 2027 command scheduler (Commands v3) logs "
                    "what is running, not why it stopped.")
    if not series.get(CONSOLE):
        cant.append("What the robot code printed: this log has no console lines.")
    if not any(ln["kind"] == "motor" for ln in lanes):
        cant.append("Which motors were working: this log has no motor rows.")
    if not enabled:
        cant.append("The robot was never enabled in this log." if series.get("/DriverStation/Enabled") else
                    "When the robot was enabled: this log doesn't say.")
    if getattr(series, "clock0", 0.0) >= 1:      # decision 624
        cant.append(f"The roboRIO's own clock, which read {series.clock0:.0f} s as this log began (it counts from power-on). "
                    f"AdvantageScope shows that clock: a time here is {series.clock0:.0f} s later there.")
    alliance = path_poses(series, ph, blocks[:BLOCKS_MAX])
    out_blocks = [{k: b[k] for k in ("name", "n", "step", "depth", "row", "t0", "t1", "needs", "kinds", "idle", "how", "by", "label", "said", "unnamed", "top")} | ({"pose": b["pose"]} if "pose" in b else {})
                  for b in blocks[:BLOCKS_MAX]]
    for b in out_blocks:
        b["t0"], b["t1"] = round(b["t0"], 3), round(b["t1"], 3)
    for ln in lanes:
        for b in ln["blocks"]:
            b["t0"], b["t1"] = round(b["t0"], 3), round(b["t1"], 3)
    return {"ok": True, "v": ACT_VERSION, "name": name, "end": round(end, 3),
            "phases": [[round(a, 3), round(b, 3), mode] for a, b, mode in ph],
            "commands": {"logged": bool(series.get(ACTIVE)), "rows": rows, "blocks": out_blocks,
                         "instants": instants[:BLOCKS_MAX], "needs": needs, "kind_words": KIND_WORDS,
                         "times": getattr(series, "command_times", None)},
            "lanes": lanes, "marks": marks, "marks_left_out": left_out,
            "moments": n_moments, "suspects": sus, "strips": strips, "buckets": points(end),
            "before_s": BEFORE_S, "cant_see": cant,
            "alliance": alliance,
            "simulated": bool(getattr(series, "simulated", False))}


STEPS_MAX = 40


def auto_steps(act):
    """Decision 565: what the last auto of a timeline (:func:`read`) ran, step by step: ``{"auto", "steps":
    [{"name", "level", "t", "s", "note"}]}`` with ``t`` in seconds from the start of auto, or None when no command
    started in one. ``note`` says only what the log shows: over within a loop or two, or stopped as its path,
    its group or the auto period ended. A group nobody named is left out, and its steps kept."""
    blocks = act["commands"]["blocks"]
    for a, b, mode in reversed(act["phases"]):
        if mode != "auto":
            continue
        # A command can be scheduled as auto starts, a loop before the log says auto.
        tops = [x for x in blocks if not x["depth"] and not x["idle"] and a - 0.5 <= x["t0"] < b]
        if not tops:
            continue
        top = max(tops, key=lambda x: x["t1"] - x["t0"])
        inside = [x for x in blocks if x["label"].startswith(top["label"] + " > ") and top["t0"] <= x["t0"] <= x["t1"] <= top["t1"] + EDGE_S]
        steps = []
        for x in inside:
            up = [p for p in [top] + inside if p["depth"] < x["depth"] and x["label"].startswith(p["label"] + " > ")
                  and p["t0"] <= x["t0"] and x["t1"] <= p["t1"] + EDGE_S]
            if GROUP_NAME.fullmatch(x["name"]):
                continue
            over = max(up, key=lambda p: p["depth"])
            together = abs(x["t1"] - over["t1"]) <= EDGE_S / 2
            note = None
            if abs(x["t1"] - b) <= EDGE_S:
                note = "still running when auto ended"
            elif x["t1"] - x["t0"] <= EDGE_S / 2 and not any(k["label"].startswith(x["label"] + " > ") for k in inside):
                note = "over as soon as it started"
            elif together and "path" in over["kinds"]:
                note = "stopped as its path ended"
            elif together and {"race", "deadline"} & set(over["kinds"]) and "path" not in x["kinds"]:   # a path is what times its group
                note = "ended with its group"
            steps.append({"name": x["name"], "level": sum(1 for p in up if p["depth"] and not GROUP_NAME.fullmatch(p["name"])),
                          "t": round(x["t0"] - a, 2), "s": round(x["t1"] - x["t0"], 2), "note": note,
                          "pose": x.get("pose"), "raced": "race" in over["kinds"]})
        return {"auto": top["name"], "at": a, "alliance": act.get("alliance"), "s": round(top["t1"] - top["t0"], 2), "steps": steps[:STEPS_MAX],
                "more": max(0, len(steps) - STEPS_MAX)}
    return None


def read_file(path, wiring_map=None, cache=None):
    """:func:`read` for a log file, kept beside After the match's reads so a second look is instant."""
    st = os.stat(path)
    raw = f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}|act{ACT_VERSION}"
    kept = os.path.join(cache, "act_" + hashlib.sha1(raw.encode()).hexdigest()[:20] + ".json") if cache else None
    if kept and os.path.exists(kept):
        try:
            with open(kept, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            pass
    series = L.read(path)
    out = read(series, L.summarize(series, wiring_map), os.path.basename(path))
    if kept:
        try:
            os.makedirs(cache, exist_ok=True)
            with open(kept, "w", encoding="utf-8") as fh:
                json.dump(out, fh, default=str)
        except OSError:
            pass
    return out


# --------------------------------------------------------- a Driver Station session (decision 473)

DS_SRC = "the Driver Station's log"
DS_HOLD = 50           # records (1 s): a shorter gap with the same mode each side does not end the mode
DS_STRIPS = [("battery", "Battery", "V", "volts", "min", 1.0),
             ("cpu", "roboRIO CPU", "%", "cpu", "max", 100.0),
             ("can", "CAN bus use", "%", "can", "max", 100.0),
             ("loss", "Lost packets", "%", "loss", "max", 100.0),
             ("trip", "Trip time", "ms", "trip_ms", "max", 1.0)]
DS_CANT = ("Which commands were running, which motors were working and which buttons were held: a Driver "
           "Station log has none of them. They are in the robot's own match log (a FAT32 USB stick in the "
           "roboRIO keeps one).")


def _ds_phases(log, period):
    """``[(t0, t1, mode)]`` through the session: auto, teleop or disabled. A gap with nothing from the
    robot shorter than :data:`DS_HOLD` records, with the same mode each side, is that mode; a longer
    one, or one the mode changed across, is disabled (a robot that isn't heard isn't driving)."""
    conn, on = log["connected"], log["enabled"]
    auto = log.get("auto") or [False] * len(conn)
    modes = [(("auto" if auto[i] else "teleop") if on[i] else "disabled") if conn[i] else None for i in range(len(conn))]
    i = 0
    while i < len(modes):
        if modes[i] is not None:
            i += 1
            continue
        j = i
        while j < len(modes) and modes[j] is None:
            j += 1
        before = modes[i - 1] if i else "disabled"
        after = modes[j] if j < len(modes) else "disabled"
        fill = before if before == after and j - i < DS_HOLD else "disabled"
        modes[i:j] = [fill] * (j - i)
        i = j
    out = []
    for i, m in enumerate(modes):
        if out and out[-1][2] == m:
            out[-1][1] = (i + 1) * period
        else:
            out.append([i * period, (i + 1) * period, m])
    return [tuple(p) for p in out]


def _capped(marks):
    """Marks in time order, at most :data:`MARKS_MAX` (errors kept first), and how many were left out."""
    rank = {"error": 0, "warn": 1}
    marks.sort(key=lambda m: (m["t"], rank.get(m["level"], 2)))
    if len(marks) <= MARKS_MAX:
        return marks, 0
    keep = sorted(marks, key=lambda m: (rank.get(m["level"], 2), m["t"]))[:MARKS_MAX]
    return sorted(keep, key=lambda m: m["t"]), len(marks) - len(keep)


def _ds_tests(log, tests, end):
    """Sloth Tune's own tests in a session, as the timeline's test lane (``tests``: ``[(start, end, test)]``
    in unix seconds): what the robot was doing, from the runs this laptop saved."""
    from . import dslog

    began = float(log.get("start") or 0.0)
    blocks = [{"row": 0, "t0": round(max(w[0] - began, 0.0), 2), "t1": round(min(w[1] - began, end), 2),
               "name": dslog.test_name(w[2] if len(w) > 2 else None), "note": ""}
              for w in tests or () if w[1] - began > 0 and w[0] - began < end]
    return [{"key": "test", "label": "Sloth Tune test", "kind": "test", "rows": 1, "blocks": blocks[:BLOCKS_MAX]}] if blocks else []


def _ds_marks(log, events, ph, period, tests=()):
    """What went wrong in a session, on its clock: each time the link dropped, each time the robot
    program froze, each brownout (the flag as the robot is switched off is a note, decision 483), the
    robot code not starting (decision 486), and
    every error and warning the Driver Station was told (the same
    line again within :data:`SAME_S`, its numbers ignored, is counted on the first). A freeze that came
    as a Sloth Tune test started or ended is a note, not a problem (decision 474)."""
    from . import dsjoin, dslog

    out = []

    def mark(t, s, level, text, kind, src=DS_SRC):
        m = {"t": round(t, 2), "t1": round(t + s, 2), "n": 1, "level": level, "text": text, "kind": kind,
             "when": L._when(t, ph), "src": src}
        out.append(m)
        return m

    lk = dslog.link(log, tests=tests)
    for x in lk["stalls"]:
        if x.get("test"):
            mark(x["t"], x["s"], "info", f"The robot loop paused for {round(x['s'] * 1000)} ms as a Sloth Tune test "
                 f"{'started' if x['test'] == 'start' else 'ended'}: expected. A test changes how fast the motor "
                 "controllers report, and the loop waits for each one.", "test")
            continue
        mark(x["t"], x["s"], "warn", f"The robot program froze for {round(x['s'] * 1000)} ms: the roboRIO kept "
             "reporting and the robot code did not.", "stall")
    for x in lk["drops"]:
        if x.get("up"):         # decision 484
            mark(x["t"], x["s"], "info", f"Nothing from the robot for {x['s']:.2f} s in the first seconds of the "
                 "link: it was still coming up. Not a dropped link.", "link_up")
            continue
        volts = f" The battery read {x['volts']:.1f} V just before." if x.get("volts") else ""
        mark(x["t"], x["s"], "error", f"Nothing from the robot for {x['s']:.1f} s: the link dropped.{volts}", "drop")
    for x in dsjoin.restarts(log):       # decision 623
        mark(x["at_s"], x["length_s"] or 0.0, "error", ("The robot code stopped with the robot enabled, and had to start again: the "
             "roboRIO went on answering." if x["kind"] == "code" else "Everything from the robot stopped at once with the robot "
             "enabled, and the robot code started from the beginning: the roboRIO restarted.")
             + (f" It was {x['length_s']:.0f} s without its code." if x["length_s"] else " It had not come back when the log ended."),
             "restart")
    real, off = dslog.brownouts(log)
    for s, n in real:
        mark(s * period, n * period, "error", f"Brownout for {n * period:.2f} s: the battery sagged far enough "
             "that the roboRIO cut the motors.", "brownout")
    for s, n in off:            # decision 483
        mark(s * period, n * period, "info", "The robot was switched off: the roboRIO raised its brownout flag as "
             "its power went, and nothing was heard from it after. Not a brownout: nobody was driving.", "power_off")
    _, nc = dslog.starting(log, events or ())          # decision 486
    if nc:
        first = next((i for i, v in enumerate(log["volts"]) if v >= dslog.RIO_VOLTS), 0)
        mark(first * period, nc["s"], "error" if nc["never"] else "warn",
             (f"No robot code for {nc['s']:.0f} s: the roboRIO answered and the robot code never reported." if nc["never"]
              else f"The robot code took {nc['s']:.0f} s to start: the roboRIO answered that long before it reported.")
             + " A start takes about 15 s.", "no_code")
    end = len(log["connected"]) * period
    last = {}
    for t, text in events or ():
        line = next((ln for ln in str(text or "").splitlines() if ln.strip()), "")
        if not line or _TRACE.match(line) or not 0 <= t <= end + 1:
            continue
        level = "error" if _ERR.match(line) else "warn" if _WARN.match(line) else None
        if not level:
            continue
        words = line.strip()[:300]
        key = _DIGITS.sub("#", words)
        m = last.get(key)
        if m is not None and t - m["t1"] <= SAME_S:
            m["n"] += 1
            m["t1"] = round(t, 2)
            continue
        last[key] = mark(t, 0.0, level, words, "console", "what the Driver Station was told")
    return _capped(out)


def _ds_strip(vals, ok, how, scale, buckets=BUCKETS):
    """A number through the session in ``buckets`` points, the lowest or highest in each slice; None
    where the robot wasn't heard (a Driver Station log repeats its last number then)."""
    n = len(vals)
    pick = min if how == "min" else max
    out = []
    for k in range(buckets):
        i0 = k * n // buckets
        i1 = max(i0 + 1, (k + 1) * n // buckets)
        got = [vals[i] * scale for i in range(i0, min(i1, n)) if ok[i]]
        out.append(round(pick(got), 2) if got else None)
    return out if any(v is not None for v in out) else None


def read_ds(log, events=(), name=None, tests=None):
    """Decision 473: a Driver Station session (``dslog.read_dslog`` and ``dslog.read_dsevents``) as the
    timeline, for a robot with no match log on this laptop. It has the mode, the battery, the roboRIO's
    CPU, the CAN bus, the link (lost packets and trip time) and the messages, and on the same clock every
    drop, freeze, brownout, error and warning. It has no commands, motors or buttons, and says so.
    ``tests``: when Sloth Tune's own tests ran (``dslog.test_windows`` when not given): they are a lane,
    and a freeze as one started or ended is a note (decision 474)."""
    from . import dslog

    period = dslog.PERIOD
    conn = log["connected"]
    end = len(conn) * period
    tests = dslog.test_windows() if tests is None else tests
    ph = _ds_phases(log, period)
    enabled = [(a, b) for a, b, mode in ph if mode != "disabled"]
    lanes = _ds_tests(log, tests, end)
    marks, left_out = _ds_marks(log, events, ph, period, tests)
    for m in marks:
        m["near"] = near(m["t"], [], lanes)
    strips = []
    for key, label, unit, field, how, scale in DS_STRIPS:
        ok = [c and v > 0 for c, v in zip(conn, log[field])] if field == "volts" else conn
        v = _ds_strip(log[field], ok, how, scale, points(end))
        if v:
            strips.append({"key": key, "label": label, "unit": unit, "how": how, "values": v})
    cant = [DS_CANT]
    if not events:
        cant.append("What the robot code printed: this session has no messages file beside it.")
    if not enabled:
        cant.append("The robot was never enabled in this session.")
    return {"ok": True, "v": ACT_VERSION, "source": "ds", "name": name, "end": round(end, 3),
            "phases": [[round(a, 3), round(b, 3), mode] for a, b, mode in ph],
            "commands": {"logged": False, "rows": 0, "blocks": [], "instants": [], "needs": [], "kind_words": KIND_WORDS,
                         "none": "Not in a Driver Station log: the commands are in the robot's own match log."},
            "lanes": lanes, "marks": marks, "marks_left_out": left_out,
            "moments": len(moments(marks, enabled)), "suspects": [], "strips": strips, "buckets": points(end),
            "before_s": BEFORE_S, "cant_see": cant, "simulated": False}


def read_ds_file(dsl, dse=None, cache=None):
    """:func:`read_ds` for a session's files, kept beside After the match's reads like :func:`read_file`."""
    from . import dsjoin, dslog

    files = dsjoin.chain(dsl)           # decision 623: with the logs that carry on from it
    raw = "|".join(f"{os.path.abspath(p)}|{os.stat(p).st_size}|{int(os.stat(p).st_mtime)}" for p in [*files, dse] if p)
    # The read also holds the tests saved while the session ran: a run saved since is a new read.
    tests = dslog.test_windows()
    born, last = dslog.start_of(dsl), os.stat(files[-1]).st_mtime
    mine = [w for w in tests if born is None or (w[1] > born - 10 and w[0] < last + 10)]
    raw += "|" + hashlib.sha1(repr(mine).encode()).hexdigest()[:12]
    kept = os.path.join(cache, "act_" + hashlib.sha1(f"{raw}|ds{ACT_VERSION}".encode()).hexdigest()[:20] + ".json") if cache else None
    if kept and os.path.exists(kept):
        try:
            with open(kept, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            pass
    log, events = dsjoin.read(dsl)      # a damaged messages file is a session with no messages
    out = read_ds(log, events, os.path.basename(dsl)[:-len(".dslog")], mine)
    if kept:
        try:
            os.makedirs(cache, exist_ok=True)
            with open(kept, "w", encoding="utf-8") as fh:
                json.dump(out, fh)
        except OSError:
            pass
    return out
