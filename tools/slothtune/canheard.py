"""Decisions 428 and 429, the laptop's side: when each REV device was last heard on the CAN bus, and
the short interruptions nothing else sees.

REVLib calls a controller gone after about half a second of silence, so a plug that opens for a tenth
of a second never shows. The robot library's CAN listener (CanHeard.java, off unless slothtune.json has
``"canHeard": true``) notes the time of each device's newest frame and counts its quiet spells. Here
that is read (:func:`state`), turned into findings for the Wiring tab and the off-the-field list
(:func:`findings`), and, for the wiggle test, into what just blinked and which cable that points at
(:func:`blinks`).

Where a set of quiet devices points (:func:`place`), by the same rule as the rest of the tool: the
roboRIO hears nothing past a break, so devices that go quiet together and are every device from one
point to the far end share the cable before the first of them. One device alone, with devices still
heard on both sides, is its own two plugs. Anything else has no single cable.

Limits. It names the cable between two devices, not which of its two plugs. A device is told from
its CAN ID, so a controller the code doesn't have is listed by number. Only REV SPARKs and the REV
PDH are listened for. None of this has run on a real robot yet.
"""

from __future__ import annotations

from . import wiring as W

PDH_KEY = 800         # CanHeard.PDH_KEY: the PDH's number in the lists is this plus its CAN ID
QUIET_S = 0.1         # CanHeard.SILENT_S: quiet for longer than this is quiet right now
SOURCE = "the robot's CAN listener, since the robot code started"


def state(heard, quiet=None, ids=None):
    """``/SlothTune/Can/Heard`` (pairs: device, seconds since its newest frame, -1 never heard) and
    ``/SlothTune/Can/Quiet`` (triples: device, quiet spells, the longest in seconds) as
    ``{"on", "devices": [{"device", "can_id", "name", "pdh", "since", "count", "longest"}]}``.
    ``ids``: ``{CAN ID: motor name}`` from the robot's code; a SPARK not in it has no name. ``on`` is
    False with the listener off (no entries)."""
    h, q = list(heard or ()), list(quiet or ())
    if len(h) < 2:
        return {"on": False, "devices": []}
    names = {int(k): v for k, v in (ids or {}).items()}
    counts = {int(q[i]): (int(q[i + 1]), float(q[i + 2])) for i in range(0, len(q) - 2, 3)}
    out = []
    for i in range(0, len(h) - 1, 2):
        dev, since = int(h[i]), float(h[i + 1])
        pdh = dev >= PDH_KEY
        n, longest = counts.get(dev, (0, 0.0))
        out.append({"device": dev, "can_id": dev - PDH_KEY if pdh else dev, "name": "PDH" if pdh else names.get(dev),
                    "pdh": pdh, "since": None if since < 0 else since, "count": n, "longest": longest})
    return {"on": True, "devices": out}


def place(quiet, chain, told):
    """Where devices that went quiet together point. ``quiet`` and ``told``: names (told: everything the
    listener reports). Returns None when none of them is on this ``chain``, else ``{"kind", "names",
    "segment"}``: ``run`` (every reporting controller from one point to the far end: ``segment`` is the
    cable before the first), ``one`` (a single device with others heard past it: its own plugs) or
    ``scattered`` (no single cable).

    The PDH, last on the cable, sends its frames less often than a SPARK, so a short gap may not show
    on it: a run of two or more controllers to the far end is a run whether or not the PDH went quiet
    with them. A single last controller with the PDH still heard past it is its own plugs."""
    on = [n for n in chain if n in told]
    mine = [n for n in on if n in quiet]
    if not mine:
        return None
    ctl, mine_ctl = [n for n in on if n != "PDH"], [n for n in mine if n != "PDH"]
    if not mine_ctl:                                   # the PDH alone: the last stretch of cable
        at = chain.index("PDH")
        return {"kind": "run", "names": mine, "segment": [chain[at - 1], "PDH"] if at > 0 else None}
    if ctl[ctl.index(mine_ctl[0]):] == mine_ctl:
        pdh_heard = "PDH" in on and "PDH" not in mine and on.index("PDH") > on.index(mine_ctl[0])
        if not (len(mine_ctl) == 1 and pdh_heard):
            at = chain.index(mine_ctl[0])
            return {"kind": "run", "names": mine, "segment": [chain[at - 1], mine_ctl[0]] if at > 0 else None}
    return {"kind": "one" if len(mine) == 1 else "scattered", "names": mine, "segment": None}


def look(p, confirmed=True):
    """Where to look for a :func:`place`, in words."""
    guess = "" if confirmed else " (a guess until the chain order in the map is confirmed)"
    if p["kind"] == "run" and p["segment"]:
        a, b = p["segment"]
        return f"The CAN cable between {a} and {b}, or the plugs at either end of it{guess}."
    if p["kind"] == "one":
        return f"{p['names'][0]}'s own two CAN plugs."
    return "No single cable explains them: the bus's two end resistors, a short to the frame, or noise."


def _ms(seconds):
    return f"{seconds * 1000:.0f} ms" if seconds < 1 else f"{seconds:.1f} s"


def findings(st, m, silent=()):
    """The Wiring tab's findings from the listener: who is quiet right now (told sooner than REVLib's
    half second; ``silent``: names the robot already reports gone, said elsewhere), who went quiet for
    a moment since the robot code started, and a REV controller on the bus that the code doesn't have.
    Each is a wiring finding with ``look`` (where, in words) beside it."""
    if not st or not st.get("on"):
        return []
    F, buses = [], (m or {}).get("buses") or []
    many = len(buses) > 1
    devs = [d for d in st["devices"] if d["name"]]
    told = {d["name"] for d in devs}
    by = {d["name"]: d for d in devs}
    now = {d["name"] for d in devs if d["since"] is None or d["since"] > QUIET_S} - set(silent)
    blinked = {d["name"] for d in devs if d["count"] > 0}
    placed = set()
    for bus in buses:
        chain, words, confirmed = bus.get("chain") or [], W._bus_words(bus, many), bool(bus.get("orderConfirmed"))
        placed.update(chain)
        for level, who, title, tell in (
                ("error", now, "quiet on the CAN bus right now", lambda d: "never heard" if d["since"] is None else f"last heard {_ms(d['since'])} ago"),
                ("warn", blinked, "went quiet for a moment", lambda d: f"{W._times(d['count'])} (longest {_ms(d['longest'])})")):
            p = place(who, chain, told)
            if not p:
                continue
            names = p["names"]
            where = {"devices": names, "bus_name": bus.get("name")}
            if p["segment"]:
                where["segment"] = p["segment"]
                if not confirmed:
                    where["guess"] = True
            subject = W._and(names) if len(names) <= 3 else f"{len(names)} devices"
            link = f", so look between {p['segment'][0]} and {p['segment'][1]}" if p["segment"] and confirmed else ""
            F.append(dict(W._level(
                level, f"{words}: {subject} {title}{link}",
                "; ".join(f"{n} {tell(by[n])}" for n in names) + ". "
                + ("They are every device from " + names[0] + " to the far end of the cable. " if p["kind"] == "run" and len(names) > 1 else "")
                + "The robot's CAN listener sees a gap far shorter than the half second a controller must be silent "
                  "before it is called gone.",
                where, "Reseat and tug those plugs; the wiggle test, walking the cable, names it as it happens."),
                look=look(p, confirmed)))
    for d in devs:
        if d["name"] not in placed and d["name"] in blinked:
            F.append(dict(W._level("warn", f"{d['name']} went quiet for a moment",
                                   f"{W._times(d['count'])} (longest {_ms(d['longest'])}). It isn't in the wiring map's "
                                   "chain, so its place on the cable isn't known.", {"devices": [d["name"]]},
                                   "Add it to the map (Edit the map), then reseat its CAN plugs."),
                          look=f"{d['name']}'s own two CAN plugs."))
    strangers = sorted(d["can_id"] for d in st["devices"] if not d["name"])
    if strangers:
        ids = W._and([str(i) for i in strangers])
        F.append(dict(W._level(
            "warn", f"A REV motor controller the code doesn't have is on the CAN bus: CAN ID {ids}",
            "The robot hears its frames, and no motor in the code has that ID. A spare left plugged in, a controller "
            "whose ID was never set (a new one is ID 0), or an ID typed wrong in the code.",
            {"bus": True}, "Find it with REV Hardware Client: unplug it, or give it the ID the code expects."),
            look="REV Hardware Client lists every controller on the bus with its ID."))
    return F


def counts(st):
    """``{name: quiet spells}``, what the wiggle test keeps between two looks."""
    return {d["name"]: d["count"] for d in (st or {}).get("devices", []) if d["name"]}


def blinks(prev, st, m):
    """What went quiet since ``prev`` (an earlier :func:`counts`): one entry for each bus where a count
    went up, ``{"names", "kind", "segment", "longest", "text", "guess"}``, the text ready for the wiggle
    test's list (the same words each time the same place blinks, so they can be counted). A device with
    no earlier count is new, not a blink."""
    if not prev or not st or not st.get("on"):
        return []
    devs = {d["name"]: d for d in st["devices"] if d["name"]}
    rose = {n for n, d in devs.items() if n in prev and d["count"] > int(prev[n] or 0)}
    out = []
    if not rose:
        return out
    placed = set()
    for bus in (m or {}).get("buses") or []:
        chain, confirmed = bus.get("chain") or [], bool(bus.get("orderConfirmed"))
        placed.update(chain)
        p = place(rose, chain, set(devs))
        if p:
            longest = max(devs[n]["longest"] for n in p["names"])
            who = W._and(p["names"]) if len(p["names"]) <= 3 else f"{len(p['names'])} devices from {p['names'][0]} on"
            out.append(dict(p, longest=longest, guess=bool(p["segment"]) and not confirmed,
                            text=f"{who} went quiet for a moment. {look(p, confirmed)}"))
    for n in sorted(rose - placed):
        out.append({"kind": "one", "names": [n], "segment": None, "longest": devs[n]["longest"], "guess": False,
                    "text": f"{n} went quiet for a moment. It isn't in the map's chain: its own two CAN plugs."})
    return out
