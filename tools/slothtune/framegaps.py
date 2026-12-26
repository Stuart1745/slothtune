"""Decision 427: where on the CAN bus frames go missing, from REV's own log.

CAN trouble is hard to place: the question is WHERE on the bus it is. REVLib calls a controller gone
only after about half a second without a frame (SparkChannel.canPresent), so a plug that opens for a
tenth of a second shows nowhere else. REV's StatusLogger keeps every SPARK's
status frames with a time each (:meth:`revlog.Revlog.frame_gaps`), so the frames that did not arrive can
be counted per SPARK, and the SPARKs compared at the same instant:

* **Every SPARK from one point to the end of the chain quiet together**, the ones before it still
  heard: the CAN cable just before the first of them (controllers pass CAN through, so a break quiets
  everything after it). This needs the chain order, and names a cable only when the wiring map's order
  is confirmed; with a guessed order it names the SPARKs and says the order is a guess.
* **One SPARK quiet by itself**: that controller or its power, not a CAN plug (the last SPARK on the
  chain is the exception: the cable into it can do the same, and it says so).
* **Every controller of one swerve module**: what they share on the way to that corner.
* **Every SPARK at once**: a paused roboRIO, REV's logger falling behind, or the whole bus. The log
  can't tell these apart, so no cable is named; long robot loops and CAN errors at the same moments are
  counted beside it as the only hints there are.

Each instant is lined up with the hard hits build quality finds (within AFTER_HIT_S after one), on the
match log's clock (:mod:`otherlogs` lines the two logs up by the battery's voltage).

Limits, said in the words shown as well: it names the cable between two devices, never which of its two
plugs; it hears only SPARKs, so the PDH, the gyro and CAN encoders are invisible to it (a cable named
"between A and B" may be any of the cables between those two SPARKs); a SPARK that sends its frames
slower than a gap lasted can't show that gap and is left out of that instant; and frames a full bus
delayed look the same as frames lost.
"""

from __future__ import annotations

from . import logsummary as L
from . import wiring as W

MIN_MISSED = 2          # frames missing in a row for a SPARK's gap to start an instant; one is a late frame
TOGETHER_S = 0.02       # gaps whose quiet stretches overlap, give or take this, are one instant
TRAIL_S = 1.0           # a SPARK quiet for this long before the log's last frame went quiet for good
AFTER_HIT_S = 1.0       # buildquality.AFTER_HIT_S: this soon after a hit counts as following it
MOST_INSTANTS = 1500    # kept per log; the rest are counted
MAP_MARKS = 300         # the most gaps drawn for one SPARK on the map; the table has the count
PLUG = "The logs name the cable, never which of its two plugs."
UNSEEN = "REV's log hears only SPARKs: the PDH, the gyro and CAN encoders on the same chain can't be seen in it."


def measure(log, offset=0.0, file=""):
    """One REV log's missing frames: each SPARK's own numbers, and the instants SPARKs went quiet
    (``offset`` is added to every time: the match log's clock). None for a log with no SPARK to judge.

    ``{"file", "t0", "span_s", "dropped", "devices": [{"id", "bus", "period_ms", "frames", "missed", "gaps",
    "longest_ms", "longest_t"}], "instants": [{"t", "s", "ids", "quiet", "lo", "hi", "end"}], "more"}``:
    ``ids`` went quiet, ``quiet`` could not have shown it (too slow a sender, or not on the bus then),
    ``lo`` to ``hi`` frames missing among the SPARKs that started it, ``end`` when one never came back."""
    per = {}
    for (bus, cid), p in log.frame_gaps().items():
        if cid not in per or p["frames"] > per[cid]["frames"]:
            per[cid] = dict(p, bus=bus)
    if not per:
        return None
    start, end = min(p["first"] for p in per.values()), max(p["last"] for p in per.values())
    gaps = []            # (start, end, frames missing, CAN ID, never came back)
    for cid, p in per.items():
        gaps += [(a, b, n, cid, False) for a, b, n in p["gaps"]]
        if end - p["last"] >= TRAIL_S:
            gaps.append((p["last"], end, int((end - p["last"]) / p["period_s"]), cid, True))
    gaps.sort()
    # An instant begins with the gaps (of MIN_MISSED frames or more) that start together: a SPARK's gap
    # starts at its last frame before the trouble, so within one of its periods of the others'.
    groups, cur = [], None
    for g in gaps:
        if g[2] < MIN_MISSED:
            continue
        p = per[g[3]]["period_s"]
        if cur is not None and g[0] <= cur["hi"] + TOGETHER_S and g[0] - cur["lo"] <= TOGETHER_S + max(p, cur["p"]):
            cur["hi"], cur["p"] = min(cur["hi"], g[1]), max(cur["p"], p)
            cur["seeds"].append(g)
        else:
            cur = {"lo": g[0], "hi": g[1], "p": p, "seeds": [g]}
            groups.append(cur)
    instants, i, active = [], 0, []
    for grp in groups:
        # Who was quiet as it began: any gap (one frame counts here) open in its first moments, so a SPARK
        # already quiet (rebooting, say) is counted with the ones that went quiet now.
        until = min(grp["hi"], grp["lo"] + grp["p"]) + TOGETHER_S
        while i < len(gaps) and gaps[i][0] <= until:
            active.append(gaps[i])
            i += 1
        active = [g for g in active if g[1] >= grp["lo"] - TOGETHER_S]
        ids = {g[3] for g in active if g[0] <= until}
        own = [g for g in grp["seeds"] if not g[4]] or grp["seeds"]
        longest, stop = max(g[1] - g[0] for g in own), max(g[1] for g in own)
        last = instants[-1] if instants else None
        if last and ids <= set(last["ids"]) and grp["lo"] + offset <= last["t"] + last["s"] + TOGETHER_S:
            # The same trouble still going on: one frame got through, and the gap began again.
            last["s"] = round(max(last["s"], stop + offset - last["t"]), 4)
            last["lo"], last["hi"] = min(last["lo"], min(g[2] for g in own)), max(last["hi"], max(g[2] for g in own))
            last["end"] = last["end"] or any(g[4] for g in grp["seeds"])
            continue
        quiet = {cid for cid, p in per.items() if cid not in ids and (
            1.75 * p["period_s"] > longest or grp["lo"] < p["first"] or grp["lo"] > p["last"])}
        instants.append({"t": grp["lo"] + offset, "s": round(stop - grp["lo"], 4),
                         "ids": sorted(ids), "quiet": sorted(quiet), "lo": min(g[2] for g in own),
                         "hi": max(g[2] for g in own), "end": any(g[4] for g in grp["seeds"])})
    devices = []
    for cid, p in sorted(per.items()):
        seeds = [g for g in p["gaps"] if g[2] >= MIN_MISSED]
        worst = max(seeds, key=lambda g: g[1] - g[0], default=None)
        devices.append({"id": cid, "bus": p["bus"], "period_ms": round(p["period_s"] * 1000, 2), "frames": p["frames"],
                        "missed": p["missed"], "gaps": len(seeds),
                        "longest_ms": round((worst[1] - worst[0]) * 1000, 1) if worst else None,
                        "longest_t": worst[0] + offset if worst else None})
    return {"file": file, "t0": round(start + offset, 3), "span_s": round(end - start, 2),
            "dropped": int(getattr(log, "dropped", 0) or 0),
            "devices": devices, "instants": instants[:MOST_INSTANTS], "more": max(0, len(instants) - MOST_INSTANTS)}


def read(series, hits=(), ph=None):
    """A match's missing frames, from the REV log lined up with it (``series.frames``, set by
    :func:`otherlogs.add_all`): each instant marked ``hit`` (within AFTER_HIT_S after a hard hit), ``slow``
    (a long robot loop at that moment: the roboRIO paused) and ``err`` (the bus counted CAN errors
    around it), with when in the match each happened. None without a REV log."""
    got = getattr(series, "frames", None)
    if not got:
        return None
    ph = L.phases(series) if ph is None else ph
    slow = [t for t, v in series.get("/RealOutputs/LoggedRobot/FullCycleMS") or []
            if isinstance(v, (int, float)) and v > L.OVERRUN_MS]
    errs = sorted(t for k in ("ReceiveErrorCount", "TransmitErrorCount")
                  for t, _ in L._increments(series.get("/SystemStats/CANBus/" + k)))
    out = dict(got, devices=[dict(d) for d in got["devices"]], instants=[dict(x) for x in got["instants"]])
    for x in out["instants"]:
        x["when"] = L._when(x["t"], ph)
        x["hit"] = any(0 <= x["t"] - h <= AFTER_HIT_S for h in hits)
        x["slow"] = any(x["t"] - 0.05 <= t <= x["t"] + x["s"] + 0.1 for t in slow)
        x["err"] = any(x["t"] - 0.5 <= t <= x["t"] + x["s"] + 0.5 for t in errs)
    for d in out["devices"]:
        d["longest_when"] = L._when(d["longest_t"], ph) if d["longest_t"] is not None else None
    return out


def _names(wiring_map):
    """``{CAN ID: device name}`` from the wiring map (server._log_map adds it; a kept read's keys are text)."""
    out = {}
    for k, v in ((wiring_map or {}).get("canIds") or {}).items():
        try:
            out[int(k)] = v
        except (TypeError, ValueError):
            continue
    return out


def _label(cid, names):
    return names.get(cid) or f"CAN ID {cid} (not in the robot code)"


def place(gapped, heard, names, buses):
    """Where one instant points: ``(kind, detail)`` for the SPARKs (CAN IDs) that went ``gapped`` while
    ``heard`` kept sending. Kinds: "all" (nothing kept sending), "alone" ``(name, last on its chain:
    True, False, or None when the order is a guess)``, "link" ``(bus, last SPARK heard before it, first
    quiet SPARK, the devices between them REV's log can't hear)``: only with a confirmed chain order,
    "module" ``(module, its devices)``, "bus" ``(bus,)``: every SPARK of one bus while another bus was
    heard, and "set" ``(names, order confirmed, a SPARK heard after them or None)``."""
    if not heard:
        return "all", ()
    g = [_label(c, names) for c in sorted(gapped)]
    h = [_label(c, names) for c in sorted(heard)]
    home = None
    for bus in buses or []:
        chain = bus.get("chain") or []
        if all(n in chain for n in g):
            home = bus
            break
    if home is None:
        return ("alone", (g[0], None)) if len(g) == 1 else ("set", (tuple(g), False, None))
    chain, confirmed = home["chain"], bool(home.get("orderConfirmed"))
    pos = {n: k for k, n in enumerate(chain)}
    on = [n for n in h if n in pos]
    g.sort(key=pos.get)
    if len(g) == 1:
        last = all(pos[n] < pos[g[0]] for n in on) if confirmed and on else None
        return "alone", (g[0], last)
    if not on:
        # Nothing else on this chain was heard. Another bus still sending says the controller ran; SPARKs
        # the map doesn't place say nothing about this chain.
        if any(n in (b.get("chain") or []) for b in buses if b is not home for n in h):
            return "bus", (W.bus_label(home),)
        return "set", (tuple(g), False, None)
    first = pos[g[0]]
    if confirmed and all(pos[n] < first for n in on):
        before = max(on, key=pos.get)
        return "link", (W.bus_label(home), before, g[0], tuple(chain[pos[before] + 1:first]))
    mods = W.whole_modules(set(g), {n: {} for n in g + on})
    if len(mods) == 1 and len(mods[0][1]) == len(g):
        return "module", (mods[0][0], tuple(sorted(mods[0][1], key=pos.get)))
    after = next((n for n in sorted(on, key=pos.get) if pos[n] > first), None)
    return "set", (tuple(g), confirmed, after)


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _frames(lo, hi):
    return f"{lo} status frames" if lo == hi else f"{lo} to {hi} status frames"


def judge(logs, wiring_map=None):
    """Findings across the logs' missing frames (each log's :func:`read`, under ``"frames"``), as the
    arguments of buildquality's ``_finding``. One finding for each place the instants point at that came
    three times, in two logs, or right after a hit."""
    names = _names(wiring_map)
    buses = (wiring_map or {}).get("buses") or []
    ports = (wiring_map or {}).get("pdhPorts") or {}
    found, dropped, sparks = {}, 0, set()
    for g in logs:
        fr = g.get("frames")
        if not fr:
            continue
        dropped += fr.get("dropped") or 0
        every = {d["id"] for d in fr["devices"]}
        sparks |= every
        for x in fr["instants"]:
            gapped = set(x["ids"])
            kind, detail = place(gapped, every - gapped - set(x.get("quiet") or ()), names, buses)
            f = found.setdefault((kind, detail), {"n": 0, "logs": set(), "hit": 0, "slow": 0, "err": 0, "lo": x["lo"],
                                                  "hi": x["hi"], "longest": None, "sparks": len(gapped)})
            f["n"] += 1
            f["logs"].add(id(g))
            f["hit"] += bool(x.get("hit"))
            f["slow"] += bool(x.get("slow"))
            f["err"] += bool(x.get("err"))
            f["lo"], f["hi"] = min(f["lo"], x["lo"]), max(f["hi"], x["hi"])
            f["sparks"] = max(f["sparks"], len(gapped))
            if not x.get("end") and (f["longest"] is None or x["s"] > f["longest"][0]):
                f["longest"] = (x["s"], x.get("when") or f"{x['t']:.1f} s", g.get("name") or fr.get("file") or "")
    out = []
    for (kind, detail), f in found.items():
        k = len(f["logs"])
        if not (f["n"] >= 3 or (kind not in ("all", "bus") and (k >= 2 or f["hit"]))):
            continue
        times = f"{_plural(f['n'], 'time')} in {_plural(k, 'log')}"
        hit = f", {f['hit']} of them within a second after a hit" if f["hit"] else ""
        lost = _frames(f["lo"], f["hi"])
        longest = (f" The longest lasted {f['longest'][0] * 1000:.0f} ms ({f['longest'][1]}"
                   + (f", {f['longest'][2]}" if f["longest"][2] else "") + ").") if f["longest"] else ""
        level = "bad" if k >= 2 or f["hit"] >= 2 else "warn"
        short = ("Gaps this short never count as a dropout (that takes about half a second), so only REV's own "
                 "log shows them.")
        if kind == "link":
            bus, before, first, between = detail
            out.append(dict(
                fid="frame_link", level=level,
                title=f"CAN frames go missing from {first} onward: look between {before} and {first}",
                seen=f"From {first} to the end of the chain, {_plural(f['sparks'], 'SPARK')} lost {lost} together "
                     f"{times}{hit}, while every SPARK before them kept sending.{longest}",
                cause="Every SPARK past one point going quiet at the same instant, with the ones before it still "
                      "heard, is the CAN cable between them losing contact for a moment: a plug that isn't latched, a "
                      f"crimp holding by its insulation, or a wire nicked or pulled tight. {short}",
                check=f"Wiggle test the CAN cable between {before} and {first} and the plug at each end of it. {PLUG} "
                      "Latch or hot-glue the plugs, leave a little slack, and zip tie the cable near each."
                      + (f" {W._and(between)} sit{'s' if len(between) == 1 else ''} between them and REV's log can't "
                         "hear it, so the cable either side of it counts too." if between else ""),
                where=f"CAN: between {before} and {first}", learn=["can_bus", "wiggle_test", "crimp_molex_sl"],
                problems=["cuts_out", "motor_dead"], logs=k))
        elif kind == "set":
            devs, confirmed, after = detail
            if not confirmed:
                cause = ("SPARKs going quiet at the same instant share a stretch of CAN cable that loses contact for "
                         "a moment. Which cable can't be named: the chain order in the wiring map is a guess (it "
                         f"starts in CAN-ID order), not confirmed on the robot. {short}")
                check = ("Follow the CAN cable from the roboRIO: the trouble is just before the first of these you "
                         "reach. Wiggle test that cable and its plugs. Then confirm the chain order in the Wiring tab, "
                         "so the next report names the cable.")
            else:
                cause = ("SPARKs going quiet at the same instant share something. One CAN cable losing contact would "
                         "quiet every SPARK after it" + (f", and {after}, after them in the chain, kept sending" if after else "")
                         + ": so look at what else these share (a wire bundle, a power feed), or whether the chain "
                         f"order in the wiring map is still right. {short}")
                check = ("Wiggle test the cables and plugs these SPARKs share, CAN and power; then check the chain "
                         "order on the robot against the Wiring tab.")
            out.append(dict(
                fid="frame_set", level=level, title=f"{len(devs)} SPARKs lose CAN frames together: {W._and(devs)}",
                seen=f"{W._and(devs)} lost {lost} together {times}{hit}, while the other SPARKs kept sending.{longest}",
                cause=cause, check=check, learn=["can_bus", "wiggle_test", "build_quality"],
                problems=["cuts_out", "motor_dead"], logs=k))
        elif kind == "module":
            mod, devs = detail
            out.append(dict(
                fid="frame_module", level=level, title=f"The whole {mod} module loses CAN frames together",
                seen=f"{W._and(devs)} lost {lost} together {times}{hit}, while the rest of the robot kept sending.{longest}",
                cause="Every controller of one module going quiet together, with the rest still heard, is something "
                      "they share on the way to that corner: the wire bundle running to it (CAN and power usually "
                      f"travel together) or a plug they share. {short}",
                check="Wiggle test the cable run to that module where it passes a frame edge, the bumper or the wheel; "
                      "reseat each plug and add strain relief.",
                learn=["wiggle_test", "can_bus", "build_quality"], problems=["cuts_out", "motor_dead"], logs=k))
        elif kind == "alone":
            name, last = detail
            cause = ("One controller going quiet by itself points at that controller or its power, not a CAN plug: a "
                     "CAN cable losing contact would quiet every SPARK after it too. A power lead that flickers stops "
                     "a controller sending for a moment.")
            if last:
                cause += (" It is the last SPARK on the chain, though, so the cable into it can't be ruled out: REV's "
                          "log can't hear the PDH after it.")
            elif last is None:
                cause += (" Unless it is the last device on the chain: the chain order in the wiring map is a guess, "
                          "and the cable into the last device can do the same.")
            out.append(dict(
                fid="frame_alone", level=level, title=f"{name}: loses CAN frames by itself",
                seen=f"It lost {lost} {times}{hit}, while every other SPARK kept sending.{longest}",
                cause=cause,
                check="Wiggle test its power leads from its PDH port to the controller while watching its status "
                      "light, then its CAN plug. A very busy bus can also hold one controller's frames back: the "
                      "Wiring tab shows how busy it is.",
                where=f"PDH port {ports[name]}" if ports.get(name) is not None else None,
                learn=["power_path", "wiggle_test", "build_quality"], problems=["cuts_out", "motor_dead"], logs=k))
        elif kind == "bus":
            out.append(dict(
                fid="frame_bus", level="warn", title=f"Every SPARK on the {detail[0]} bus loses frames together",
                seen=f"All {_plural(f['sparks'], 'SPARK')} on it lost {lost} together {times}{hit}, while another "
                     f"bus kept sending.{longest}",
                cause="The other bus was heard, so the robot controller was running: this is that bus as a whole. "
                      "Its first cable from the controller, its termination, or a short. No one cable past the first "
                      "can be named, because nothing on that bus was left to compare.",
                check="Check that bus's termination (the Wiring tab: about 60 ohms, robot off) and Wiggle test its "
                      "first cable from the controller.",
                learn=["can_termination", "can_bus", "wiggle_test"], problems=["cuts_out"], logs=k))
        else:
            hints = []
            if f["slow"]:
                hints.append(f"{f['slow']} came with a long robot loop (the roboRIO itself paused then)")
            if f["err"]:
                hints.append(f"{f['err']} came while the bus counted CAN errors (the bus itself)")
            if dropped:
                hints.append(f"REV's logger says it dropped {dropped} frames itself")
            out.append(dict(
                fid="frame_all", level="warn", title="Every SPARK went quiet at the same instants",
                seen=f"All {_plural(len(sparks), 'SPARK')} lost {lost} together {times}{hit}."
                     + (" " + "; ".join(hints).capitalize() + "." if hints else "") + longest,
                cause="When every SPARK goes quiet at once, the log can't tell a paused roboRIO (or REV's logger "
                      "falling behind) from trouble on the whole bus, so no cable is named.",
                check="Look at the same moments in this report: long robot loops mean the code paused, which is not "
                      "wiring. CAN errors or a bus that shut down mean the bus: its termination (about 60 ohms, robot "
                      "off), a short, or the first cable from the roboRIO.",
                learn=["can_bus", "can_termination"], problems=["cuts_out"], logs=k))
    order = {"frame_link": 0, "frame_module": 1, "frame_set": 2, "frame_alone": 3, "frame_bus": 4, "frame_all": 5}
    out.sort(key=lambda d: (order[d["fid"]], -d["logs"]))
    return out[:8]


def _gap_map(logs, ids, names):
    """Decision 445: when each SPARK's frames went missing through the newest log that has REV's own, for
    a strip drawn under the table: a line is frames arriving, a mark is a gap, so a gap is a place and a
    time and not only a count. ``{"file", "span_s", "min_frames", "rows": [{"name", "id", "gaps":
    [[seconds from the log's first frame, length]]}]}`` in the table's order, or None when no log has
    the times."""
    for g in sorted(logs, key=lambda x: x.get("mtime") or 0, reverse=True):
        fr = g.get("frames") or {}
        if fr.get("t0") is None or not fr.get("span_s"):
            continue
        have = {d["id"] for d in fr.get("devices") or []}
        rows = [{"name": names.get(c) or f"CAN {c}", "id": c,
                 "gaps": [[round(i["t"] - fr["t0"], 3), i["s"]] for i in fr.get("instants") or [] if c in i["ids"]][:MAP_MARKS]}
                for c in ids if c in have]
        if rows:
            return {"file": g.get("label") or g.get("name") or fr.get("file") or "", "span_s": fr["span_s"],
                    "min_frames": MIN_MISSED, "rows": rows}
    return None


def table(logs, wiring_map=None):
    """Every SPARK's missing frames across the logs, in chain order: ``{"head", "rows", "note"}`` for the
    log check screen, or None without a REV log. A row: the SPARK, its CAN ID, how often it sends, the
    frames missing, its gaps of MIN_MISSED or more, and its longest gap with when."""
    names = _names(wiring_map)
    per = {}
    for g in logs:
        for d in (g.get("frames") or {}).get("devices") or []:
            p = per.setdefault(d["id"], {"periods": [], "missed": 0, "gaps": 0, "longest": None})
            p["periods"].append(d["period_ms"])
            p["missed"] += d["missed"]
            p["gaps"] += d["gaps"]
            if d.get("longest_ms") is not None and (p["longest"] is None or d["longest_ms"] > p["longest"][0]):
                p["longest"] = (d["longest_ms"], d.get("longest_when") or "", g.get("name") or "")
    if not per:
        return None
    place_of, confirmed = {}, None
    for bi, bus in enumerate((wiring_map or {}).get("buses") or []):
        for k, n in enumerate(bus.get("chain") or []):
            place_of.setdefault(n, (bi, k))
        if any(names.get(c) in (bus.get("chain") or []) for c in per):
            confirmed = bool(bus.get("orderConfirmed")) if confirmed is None else confirmed and bool(bus.get("orderConfirmed"))
    ids = sorted(per, key=lambda c: (place_of.get(names.get(c), (99, 999)), c))
    rows = []
    for c in ids:
        p = per[c]
        ms = sorted(p["periods"])[len(p["periods"]) // 2]
        rows.append([names.get(c) or "not in the robot code", str(c), f"{ms:.0f} ms", str(p["missed"]), str(p["gaps"]),
                     f"{p['longest'][0]:.0f} ms, {p['longest'][1]}" + (f" ({p['longest'][2]})" if p["longest"][2] else "")
                     if p["longest"] else "none"])
    note = ("In CAN chain order, from the roboRIO out." if confirmed else
            "In the wiring map's chain order, which is a guess (CAN-ID order): confirm it in the Wiring tab." if confirmed is False
            else "By CAN ID: the wiring map doesn't place these.")
    return {"title": "Every SPARK's status frames, from REV's own log",
            "head": ["SPARK", "CAN ID", "Sends every", "Frames missing", f"Gaps ({MIN_MISSED} frames or more)", "Longest gap"],
            "rows": rows, "note": f"{note} {UNSEEN}", "map": _gap_map(logs, ids, names)}
