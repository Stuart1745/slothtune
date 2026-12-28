"""Decision 439 (Stuart 12-25): just off the field.

Plug the laptop into the robot right after a match, before anyone switches it off, and get one list
of what to fix or look at before the next one. Two sources, each said beside its evidence:

* **The robot itself, since it was switched on**: the counts it keeps while it runs (each motor
  controller's drops off the CAN bus, restarts and low-voltage moments; the CAN bus's own error
  counters), what its controllers latched (faults since they were last cleared), which motors are hot
  right now, what its own checks and alerts show, the radio and the battery. All of it is gone the
  moment the robot is switched off, which is why the check wants the robot still on.
* **The match's log**, pulled off the robot: After the match's own read of that one file (its issues,
  with their causes and where to look), and from the timeline (activity.py) what the robot was doing
  at the first of each.

It never names a cause it can't see. A count says how often and which device; the cable, plug or
feed is for a person to look at, and each item says where. A robot switched off and on since the match
has lost its counts: the list says so, and the log carries the match alone.
"""

from __future__ import annotations

import re

RESTARTED_S = 240.0      # a robot up for less than this was started after the match, most likely
MANY = 3                 # this many motors with the same trouble point at what they share
HOT_PCT = 60.0           # a motor this far into its heat budget right after a match is worth a look
HOT_C = 70.0             # or this warm
REST_LOW_V = 12.0        # a battery resting under this after a match is one to charge, not reuse
LOG_FRESH_S = 1800.0     # a log that ended longer ago than this is not the match just played
LOG_ITEMS = 10           # the most issues taken from the log; After the match has every one
NEAR_S = 1.5             # an evidence line and a timeline mark this close are the same moment
LEVELS = {"bad": 0, "warn": 1, "info": 2}
BOOT = "the robot, since it was switched on"
NOW = "the robot, right now"
LOG = "the match log"
# The robot's count and the log's issue about the same trouble sit together in the list.
TOPIC = {"gone": "can", "drops": "can", "busoff": "can", "canerr": "can", "dropout": "can",
         "restarts": "power", "reboot": "power", "log_cut": "power",
         "lowv": "volts", "brownout": "volts", "near_miss": "volts", "low_supply": "volts", "trim": "volts",
         "tired_battery": "volts", "battery": "volts",
         "hot": "heat", "guard": "heat", "latched": "faults", "faults": "faults", "motor_flag": "faults",
         "radio": "radio", "radio_lost": "radio", "ds_drop": "radio", "comms": "radio",
         "canlatched": "can", "pdhcan": "can", "pdh": "power", "pdhnow": "power", "rail": "power", "heard": "can"}
SAID_BY_COUNTS = ("motor_hot", "hot", "faults", "module_off_can", "motor_failing")


def item(level, key, title, seen, where="", do="", source=BOOT, symptom=None, learn=None, **more):
    """One thing to look at: what was seen (a list of sentences), where to look and what to do."""
    learn = [learn] if isinstance(learn, str) else list(learn or [])
    return dict({"level": level, "key": key, "title": title, "seen": [s for s in seen if s], "where": where,
                 "do": do, "source": source, "symptom": symptom, "learn": learn,
                 "topic": TOPIC.get(key.split(":")[0], "")}, **more)


def _n(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0
    return int(v) if v == v and v > 0 else 0


def _f(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0.0
    return v if v == v else 0.0


def _names(xs, most=6):
    xs = list(xs)
    return ", ".join(xs[:most]) + (f" and {len(xs) - most} more" if len(xs) > most else "")


def _times(n):
    return "once" if n == 1 else "twice" if n == 2 else f"{n} times"


def _counted(motors, field):
    return [(m["name"], _n(m.get(field))) for m in motors if _n(m.get(field))]


def how_long(seconds):
    """'45 s', '12 min', '3 h': a length of time a person reads at a glance."""
    if seconds is None or seconds != seconds or seconds < 0:
        return ""
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min" if seconds < 5400 else f"{seconds / 3600:.0f} h"


COUNTS = (
    ("dropouts", "drops", "dropped off the CAN bus",
     "Its CAN plugs, both of them: a plug that is nearly out comes and goes with every hit.",
     "What they share: the CAN cable before the first of them in the chain, or the bus's two ends.",
     "Tug each plug; reseat any that moves. The Wiring tab's wiggle test finds one that only fails when moved.",
     "cuts_out", "can_bus"),
    ("resets", "restarts", "restarted (lost power for a moment)",
     "Its power feed: both ends of its two power wires, its breaker, and its PDH port.",
     "What they share: the battery's leads, the main breaker and the PDH's own supply.",
     "Pull on each power wire: none should move. A wire that slides in its terminal is the cause.",
     "cuts_out", "pdh"),
    ("brownouts", "lowv", "saw the voltage fall too low",
     "That controller's power feed: one alone going low while the rest held is its own wires.",
     "What they share: the battery, its leads and the main breaker.",
     "Check the battery's resistance (Field calibration, Batteries) and the main breaker's bolts.",
     "cuts_out", "voltage_sag"),
)


def own_health(live, chains=(), ports=None, wmap=None):
    """Decisions 428 to 431 and 434: what the robot's own health topics add (robot code from December
    2026 on): the controllers that remember a CAN fault, in cable order; what the PDH, at the far end of
    the cable, saw; what the roboRIO counted on its rails and its link; and, with the robot's CAN
    listener on, who went quiet for a moment. ``chains``: each bus's chain from the wiring map;
    ``ports``: its PDH ports; ``wmap``: the map itself, for the listener's findings (its buses' names
    and whether their order is confirmed)."""
    from . import canheard as CH
    from . import health as H

    out = []
    gone = [m["name"] for m in (live or {}).get("motors") or [] if m.get("present") is not None and not _n(m.get("present"))]
    heard_map = wmap or {"buses": [{"chain": c, "orderConfirmed": True} for c in chains]}
    for i, f in enumerate(CH.findings((live or {}).get("heard"), heard_map, gone)):
        out.append(item("bad" if f["level"] == "error" else "warn", f"heard:{i}", f["title"], [f["why"]], f["look"],
                        f.get("fix") or "", CH.SOURCE, "cuts_out", "can_bus",
                        motors=(f.get("where") or {}).get("devices") or []))
    for g in H.can_latched((live or {}).get("sticky") or [], chains):
        names = g["names"]
        if g["from"]:
            title = f"Every controller from {g['from']} on remembers a CAN fault"
            where = (f"The cable between {g['before']} and {g['from']}, or the plugs at either end of it: a run "
                     "of controllers to the far end, all with the fault, share the cable before the first.")
        elif len(names) == 1:
            title, where = f"{names[0]} remembers a CAN fault", "Its two CAN plugs, and the cable either side of it."
        else:
            title = f"{len(names)} controllers remember a CAN fault"
            where = ("They are not one run to the far end, so no single cable explains them: the bus's two end "
                     "resistors, a short to the frame, or noise. The Wiring tab's termination check comes first."
                     if g["bus"] is not None else "They are not in the wiring map's chain: add them, so the order can say where.")
        out.append(item("warn", f"canlatched:{g['bus']}", title,
                        ["In cable order: " + _names(names, 10) + f" ({len(names)} of the {g['told']} that report)."],
                        where, "Reseat and tug those plugs, then Clear sticky faults (the Wiring tab) and see which come back.",
                        "the motor controllers, since the robot code started", "cuts_out", "can_bus", motors=names))
    h = (live or {}).get("health") or {}
    p = h.get("pdh")
    if p:
        now, kept = p.get("faults") or [], [n for n in p.get("sticky") or [] if n not in (p.get("faults") or [])]
        if now:
            out.append(item("bad", "pdhnow", "The PDH has a fault right now", [x[0].upper() + x[1:] + "." for x in H.pdh_words(now, ports)],
                            "The PDH: its status light, and for a tripped breaker the port it names.",
                            "A breaker that trips resets itself when it cools: find what stalled or shorted on that port.",
                            NOW, "cuts_out", "pdh"))
        can = [n for n in kept if n in H.PDH_CAN]
        if can:
            out.append(item("warn", "pdhcan", "The PDH, at the far end of the CAN cable, saw CAN errors",
                            [x[0].upper() + x[1:] + "." for x in H.pdh_words(can)],
                            "The PDH hears the whole cable: errors that reach it, with no controller dropping off, are the "
                            "bus itself (an end resistor missing, a short, noise), not one plug.",
                            "The Wiring tab's termination check, robot off, a multimeter at the far end. Then clear the "
                            "PDH's sticky faults in REV Hardware Client, so the next check shows only new ones.",
                            "the PDH, since its faults were last cleared", "cuts_out", "can_termination"))
        rest = [n for n in kept if n not in H.PDH_CAN and n not in H.PDH_NORMAL]
        if rest:
            out.append(item("warn", "pdh", "The PDH remembers a fault", [x[0].upper() + x[1:] + "." for x in H.pdh_words(rest, ports)],
                            "A tripped breaker: what that port feeds was stalled or shorted. A restart or a low input: "
                            "the battery's leads, the main breaker and the PDH's input lugs.",
                            "Fix what it names, then clear the PDH's sticky faults in REV Hardware Client.",
                            "the PDH, since its faults were last cleared", "cuts_out", "pdh"))
    r = h.get("rio")
    if r:
        n = _n(r.get("comms_disables"))
        if n:
            out.append(item("warn", "comms", f"The roboRIO stopped hearing the Driver Station {_times(n)}",
                            ["It disables the robot each time, until the link is back. On the field that is the radio, "
                             "its power or the Ethernet cable to it; in the pit, unplugging the laptop counts too."],
                            "The radio's power plug and the cable from the roboRIO to the radio.",
                            "After the match's log says when each one was, and whether the radio went quiet with it.",
                            "the roboRIO, since it was switched on", "comms_drops", "robot_network"))
        for key, name, feeds, look in H.RAILS:
            n = _n(r.get(key + "_faults"))
            if n:
                out.append(item("warn", f"rail:{key}", f"The roboRIO's {name} rail faulted {_times(n)}",
                                [f"That rail feeds {feeds}. It counts a fault when the rail is shorted or overloaded."],
                                f"Look for {look}.", "Unplug what is on that rail one at a time until the count stops rising.",
                                "the roboRIO, since it was switched on", None, "power_path"))
    return out


def since_boot(live, flags=(), alerts=(), radio=None, guard=None, chains=(), ports=None, wmap=None):
    """What the robot shows now and has counted since it was switched on, as items."""
    live = live or {}
    motors = [m for m in live.get("motors") or [] if m.get("name")]
    out = []

    gone = [m["name"] for m in motors if m.get("present") is not None and not _n(m.get("present"))]
    if gone:
        one = len(gone) == 1
        out.append(item("bad", "gone", f"{_names(gone)} {'is' if one else 'are'} not answering",
                        [f"{'It is' if one else 'They are'} off the CAN bus right now."],
                        "Its light first: off is no power (its feed and breaker); on but not answering is its CAN "
                        "plugs. Several next to each other in the chain: the cable before the first of them.",
                        "Reseat the plugs and tug each one. The Wiring tab shows the chain and names the cable.",
                        NOW, "motor_dead", "can_bus", motors=gone))

    for field, key, verb, where_one, where_many, do, sym, learn in COUNTS:
        got = sorted(_counted(motors, field), key=lambda g: -g[1])
        if not got:
            continue
        many = len(got) >= MANY
        title = f"{len(got)} motor controllers {verb}" if many else f"{_names(n for n, _ in got)} {verb}"
        out.append(item("warn" if key == "lowv" and not many else "bad", key, title,
                        [f"{name}: {_times(n)}" for name, n in got[:8]]
                        + ([f"and {len(got) - 8} more"] if len(got) > 8 else []),
                        where_many if many else where_one, do, BOOT, sym, learn, motors=[n for n, _ in got]))

    can = list(live.get("can") or [])
    buses = live.get("can_buses") or {}
    rows = [(str(p), list(v)) for p, v in sorted(buses.items(), key=lambda kv: str(kv[0]))] or ([("", can)] if can else [])
    for port, c in rows:
        c = (c + [0] * 6)[:6]
        off, full, rx, tx = _n(c[1]), _n(c[2]), _n(c[3]), _n(c[4])
        which = f"CAN bus {port}" if len(rows) > 1 else "The CAN bus"
        if off:
            out.append(item("bad", f"busoff:{port}", f"{which} shut itself down {_times(off)}",
                            ["So many errors that the roboRIO stopped talking on it for a moment (bus-off). "
                             "Every motor loses its commands when it does."],
                            "A short between the two CAN wires or to the frame, a missing end resistor, or a plug half out.",
                            "The Wiring tab, CAN: check the two ends first, then wiggle each plug with the test running.",
                            BOOT, "cuts_out", "can_termination"))
        elif rx or tx or full:
            parts = [f"{rx} receive errors" if rx else "", f"{tx} transmit errors" if tx else "",
                     f"its send queue filled {_times(full)}" if full else ""]
            out.append(item("warn", f"canerr:{port}", f"{which} has errors on its counters",
                            [", ".join(p for p in parts if p) + ", as the roboRIO counts them now."],
                            "A loose plug, a damaged cable or a bus with one end resistor missing.",
                            "The Wiring tab, CAN: watch the counter while you wiggle each plug.",
                            NOW, "cuts_out", "can_termination"))

    active = [(m["name"], str(m["flags"])) for m in motors if m.get("flags")]
    if active:
        out.append(item("bad", "faults", f"{_names(n for n, _ in active)}: a fault right now",
                        [f"{name}: {words}" for name, words in active[:8]],
                        "That controller: its status light blinks the same fault.",
                        "Troubleshoot's Status lights says what its pattern means.", NOW, "motor_dead", None,
                        motors=[n for n, _ in active]))
    latched = [(m["name"], str(m["history"])) for m in motors if m.get("history")]
    if latched:
        out.append(item("warn", "latched", f"{_names(n for n, _ in latched)}: a fault earlier, now gone",
                        [f"{name}: {words}" for name, words in latched[:8]],
                        "The fault's own name says where: a sensor fault is the encoder cable, a CAN fault its CAN plugs, "
                        "a brownout its power.",
                        "Fix what it points at, then clear them (the Wiring tab's Clear sticky faults) so the next match "
                        "starts from none.",
                        "the motor controllers, since their faults were last cleared", "motor_dead", None,
                        motors=[n for n, _ in latched]))

    hot = sorted(((m["name"], _f(m.get("temp")), _f(m.get("heat_pct")), str(m.get("stage") or "OK"))
                  for m in motors if _f(m.get("temp")) >= HOT_C or _f(m.get("heat_pct")) >= HOT_PCT
                  or str(m.get("stage") or "OK") in ("WARN", "DERATE", "SHUTOFF")), key=lambda h: -h[1])
    if hot:
        cut = any(h[3] in ("DERATE", "SHUTOFF") for h in hot)
        out.append(item("bad" if cut else "warn", "hot", f"{_names(h[0] for h in hot)} {'is' if len(hot) == 1 else 'are'} hot",
                        [f"{name}: {temp:.0f} °C now, {pct:.0f}% of its heat budget"
                         + (": the motor guard has cut its current" if stage in ("DERATE", "SHUTOFF") else "")
                         for name, temp, pct, stage in hot[:8]],
                        "What that motor drives: something binding, a mechanism held against its stop, or a current "
                        "limit set too high.",
                        "Let it cool before the next match (a fan helps). Hot every match: turn it by hand with the "
                        "robot off. It should move freely.",
                        NOW, "motor_hot", "heat_estimate", motors=[h[0] for h in hot]))

    out += own_health(live, chains, ports, wmap)

    said = " ".join([x["title"] for x in out] + [s for x in out for s in x["seen"]]).lower()
    for f in flags or ():
        who = str(f.get("module") or "")
        if f.get("rule") in SAID_BY_COUNTS and who and who.lower() in said:
            continue                # the counts above already name it
        out.append(item("warn", f"flag:{f.get('rule')}:{who}", str(f.get("text") or f.get("rule") or "A live check"),
                        [str(f.get("detail") or "")], "", "Open its problem: the checks go cheapest first.",
                        "the robot's own live checks, right now", f.get("symptom"), None))
    for level, text in alerts or ():
        out.append(item("bad" if level == "error" else "warn", "alert:" + str(text)[:60], str(text), [],
                        "", "", "the robot's alerts, showing now", None, None))

    if radio is not None and not radio.get("connected"):
        out.append(item("warn", "radio", "The radio is not answering the roboRIO",
                        ["The roboRIO asks the radio for its status page every few seconds; the last ask got no answer."],
                        "The radio's power plug and the Ethernet cable from the roboRIO to the radio's RIO port.",
                        "Tug both. A radio that restarts during a match is gone for most of a minute.",
                        NOW, "comms_drops", "robot_network"))

    last = ((guard or {}).get("brownout") or {}).get("last")
    if last:
        out.append(item("info", "trim", "The brownout guard stepped in", [str(last)],
                        "", "Every match: the battery or the current limits are the place to look.",
                        BOOT, "cuts_out", "voltage_sag"))

    rest, bid, fresh = live.get("battery_rest"), live.get("battery_id") or "", live.get("battery_fresh")
    who = f"Battery {bid}" if bid else "This battery"
    if isinstance(rest, (int, float)) and rest == rest and 1 < rest < REST_LOW_V:
        out.append(item("warn", "battery", f"{who} rests at {rest:.1f} V: charge it before it plays again",
                        ["A charged battery rests near 12.7 V; one under 12.0 V has little left."],
                        "", "Swap it now and put this one on a charger.", NOW, None, "battery"))
    elif fresh not in (None, "", "fresh"):
        out.append(item("info", "battery", f"{who} has been used: swap it before the next match",
                        [str(fresh)], "", "A fresh battery goes in before every match.", NOW, None, "battery"))
    return out


def _doing(near):
    """What the robot was doing at a moment, from the timeline's read of it, as one sentence or ''."""
    n, parts = near or {}, []
    if n.get("commands"):
        parts.append("running " + _names(n["commands"], 3))
    if n.get("began"):
        name, dt = n["began"][0]          # the outermost: its steps began with it
        parts.append(f"{name} had started {dt:.1f} s before")
    if n.get("motors"):
        parts.append("working: " + _names(n["motors"], 4))
    if n.get("buttons"):
        parts.append("held: " + _names(n["buttons"], 3))
    return "At the first one the robot was " + "; ".join(parts) + "." if parts else ""


_WHEN = re.compile(r"^(?:([a-z]+) \+(\d+(?:\.\d+)?) s|disabled, (\d+(?:\.\d+)?) s|(\d+(?:\.\d+)?) s): ")


def when_t(text, phases):
    """The log time an evidence line starts with ("teleop +31.8 s: ..." is 31.8 s into teleop;
    "disabled, 4.0 s: ..." and "4.0 s: ..." are log times), or None when it has none."""
    m = _WHEN.match(text or "")
    if not m:
        return None
    if not m.group(1):
        return float(m.group(3) or m.group(4))
    dt, last = float(m.group(2)), None
    for a, b, name in phases or ():
        if name == m.group(1):
            last = a + dt
            if a + dt <= b + 0.05:
                return last
    return last


def _mark_at(t, marks):
    """The timeline's mark nearest ``t``, within :data:`NEAR_S`, or None."""
    best = min(marks, key=lambda m: abs(m["t"] - t), default=None)
    return best if best is not None and abs(best["t"] - t) <= NEAR_S else None


def from_log(issues, activity=None, most=LOG_ITEMS):
    """After the match's issues for the one log as items, worst first, each with (from the timeline's
    read) what the robot was doing at the first of its moments. Returns the items and how many more
    were left out."""
    marks, phases = (activity or {}).get("marks") or [], (activity or {}).get("phases") or []
    out = []
    for x in issues or []:
        if x.get("level") not in LEVELS:
            continue
        texts = [i["text"] for e in x.get("evidence") or [] for i in e.get("items") or []]
        more = len(texts) - 3 + sum(e.get("more") or 0 for e in x.get("evidence") or [])
        seen = texts[:3] + ([f"and {more} more like it"] if more > 0 else [])
        t0 = next((t for t in (when_t(s, phases) for s in texts) if t is not None), None)
        first = _mark_at(t0, marks) if t0 is not None else None
        seen.append(_doing((first or {}).get("near")))
        out.append(item(x["level"], "log:" + str(x.get("key")), x.get("title") or str(x.get("kind")),
                        seen if any(seen) else [x.get("what") or ""], " ".join(x.get("where") or []),
                        (x.get("causes") or [{}])[0].get("check") or x.get("do") or "", LOG, x.get("symptom"), x.get("learn"),
                        t=t0, causes=len(x.get("causes") or [])))
        out[-1]["topic"] = TOPIC.get(str(x.get("kind")), "")
    return out[:most], max(0, len(out) - most)


def report(live=None, flags=(), alerts=(), radio=None, guard=None, log=None, connected=False, library=True,
           chains=(), ports=None, wmap=None):
    """The whole list: what to fix, what to look at, what is worth knowing, what was checked and found
    clean, and what could not be told. ``log``: ``{"name", "label", "age_s", "simulated", "issues",
    "clean", "cant", "activity", "error"}`` for the newest match log (After the match's read of it),
    or None when there isn't one on this laptop."""
    cant, items, clean, left = [], [], [], 0
    up = (live or {}).get("t") if connected else None
    up = up if isinstance(up, (int, float)) and up == up and up > 0 else None
    restarted = up is not None and up < RESTARTED_S
    if not connected:
        cant.append("Anything the robot counts while it runs (drops off the CAN bus, restarts, hot motors, faults "
                    "it latched): the robot is not connected. Plug in before it is switched off.")
    elif not library:
        cant.append("What the robot counts while it runs: this robot's code doesn't run Sloth Tune's library, so it "
                    "doesn't publish its counts. Its log still says what it recorded.")
    else:
        items += since_boot(live, flags, alerts, radio, guard, chains, ports, wmap)
        listening = bool(((live or {}).get("heard") or {}).get("on"))
        if (live or {}).get("motors") and not (live or {}).get("sticky") and not ((live or {}).get("health") or {}).get("rio"):
            cant.append("Which controllers remember a CAN fault, what the PDH saw and what the roboRIO counted on its "
                        "rails: this robot's code is from before December 2026. Deploy the current robot library.")
        elif (live or {}).get("motors") and not listening and (live or {}).get("simulated"):
            # Seen 12-25 with the listener switched on: the simulator has no devices, so nothing is published.
            cant.append("A device going quiet on the CAN bus for less than half a second: the simulator has no CAN "
                        "bus, so the robot's CAN listener has nothing to hear.")
        elif (live or {}).get("motors") and not listening:
            cant.append("A device going quiet on the CAN bus for less than half a second: the robot's CAN listener is "
                        "off. It is switched on in the robot's slothtune.json (canHeard), once its cost has been measured.")
        if restarted:
            cant.append(f"What the robot counted during the match: it has only been up for {how_long(up)}, so it was "
                        "switched off or restarted since. Its counts start from then; the match is in its log. If "
                        "nobody switched it off, it restarted by itself: open Stutters, browns out or reboots.")
        elif (live or {}).get("motors"):
            keys = {x["key"].split(":")[0] for x in items}
            clean += [words for key, words in (
                ("gone", "Every motor controller answers"), ("drops", "No motor controller dropped off the CAN bus"),
                ("restarts", "No motor controller restarted"), ("busoff", "The CAN bus never shut down"),
                ("latched", "No controller has an earlier fault latched"), ("hot", "No motor is hot")) if key not in keys]
            if (live or {}).get("sticky"):
                clean += [w for k, w in (("canlatched", "No controller remembers a CAN fault"),) if k not in keys]
            if ((live or {}).get("health") or {}).get("pdh"):
                clean += ["The PDH remembers no fault"] if not keys & {"pdh", "pdhcan", "pdhnow"} else []
            if ((live or {}).get("health") or {}).get("rio"):
                clean += ["The roboRIO's rails never faulted"] if "rail" not in keys else []
            if listening and "heard" not in keys:
                clean += ["No device went quiet on the CAN bus, even for a moment"]
    if log and log.get("error"):
        cant.append("What the match's log says: " + str(log["error"]))
    elif log:
        age = log.get("age_s")
        if age is not None and age > LOG_FRESH_S:
            cant.append(f"Whether {log.get('label') or 'the newest log'} is the match just played: by the robot's clock "
                        f"it ended {how_long(age)} ago. With the robot connected and disabled, Check now copies its newest log.")
        if log.get("simulated"):
            cant.append("A simulator wrote the newest log: no wiring was tested in it.")
        got, left = from_log(log.get("issues"), log.get("activity"))
        items += got
        clean += ["In the log: " + c[0].lower() + c[1:] for c in (log.get("clean") or [])[:6]]
    else:
        cant.append("What the match's log says: no log from this robot is on this laptop yet. With the robot connected "
                    "and disabled, Check now copies its newest.")
    items.sort(key=lambda x: (LEVELS[x["level"]], x["topic"] or "zz", x["source"] == LOG))
    return {"ok": True, "items": items, "clean": clean, "cant": cant, "connected": bool(connected),
            "library": bool(library), "uptime_s": up, "restarted": bool(restarted),
            "counts": {k: sum(1 for x in items if x["level"] == k) for k in LEVELS},
            "log": {"name": log.get("name"), "label": log.get("label"), "age_s": log.get("age_s"),
                    "simulated": bool(log.get("simulated")), "left_out": left,
                    "cant": list(log.get("cant") or [])} if log and not log.get("error") else None}
