"""Decisions 430, 431 and 434, the laptop's side: what the robot says of its own health while it is
on. The robot library publishes three small things for a laptop plugged in after a match (StickyLog.java,
HealthLog.java): every SPARK's faults and warnings by name, the ones it still remembers too; the
roboRIO's own numbers (its rails' fault counts, how many times it disabled the robot because it stopped
hearing the Driver Station); and the REV PDH's faults, as the far end of the CAN cable.

Here they are read into plain dicts, and judged in the two ways the app uses: the controllers that
latched a CAN fault, in cable order (a run of them from one point on says which cable), and each
thing the PDH and the roboRIO counted, in a student's words.

Limits. A sticky fault says it happened since the faults were last cleared (the library clears them
when the robot code starts), not when. The roboRIO's counts are since it powered on. None of this has
run on a real robot yet.
"""

from __future__ import annotations

import re

RIO_FIELDS = ("input_v", "input_a", "browned_out", "comms_disables", "cpu_c",
              "v3_v", "v3_a", "v3_faults", "v3_on", "v5_v", "v5_a", "v5_faults", "v5_on",
              "v6_v", "v6_a", "v6_faults", "v6_on", "brownout_v")
# What each of the roboRIO's rails feeds, and so where a fault on it is.
RAILS = (("v3", "3.3 V", "the 3.3 V pins beside its DIO and analog ports",
          "a sensor on a DIO or analog port wired to the wrong pin, or a pinched sensor cable"),
         ("v5", "5 V", "the 5 V pins of its DIO, analog and PWM ports",
          "an encoder or sensor cable shorted or plugged in backward"),
         ("v6", "6 V", "the servo power pins of its PWM ports", "a servo stalled, shorted or plugged in backward"))
_CH = re.compile(r"^ch(\d+)$")
PDH_WORDS = {"brownout": "its input voltage fell too low", "canWarning": "it saw errors on the CAN bus",
             "canBusOff": "it saw so many CAN errors that it stopped talking (bus-off)",
             "hasReset": "it restarted (it lost power for a moment)", "hardware": "a hardware fault",
             "firmware": "a firmware fault"}
PDH_CAN = ("canWarning", "canBusOff")
# The robot library never clears what the PDH remembers, and a PDH that was switched on has restarted:
# said every time, "it restarted" would be a false alarm, so it is left out of what the PDH remembers.
PDH_NORMAL = ("hasReset",)


def _names(field):
    return [x for x in str(field or "").split(",") if x]


def sticky(lines):
    """``/SlothTune/Motors/Sticky`` as rows: ``[{"name", "faults", "sticky_faults", "warnings",
    "sticky_warnings"}]``, each a list of REVLib's names. Empty from robot code without it."""
    out = []
    for line in lines or ():
        p = (str(line).split("|") + [""] * 5)[:5]
        if p[0]:
            out.append({"name": p[0], "faults": _names(p[1]), "sticky_faults": _names(p[2]),
                        "warnings": _names(p[3]), "sticky_warnings": _names(p[4])})
    return out


def rio(values):
    """``/SlothTune/Health/Rio`` by name (:data:`RIO_FIELDS`), or None from robot code without it."""
    v = list(values or ())
    if len(v) < 5:
        return None
    return {k: (v[i] if i < len(v) else None) for i, k in enumerate(RIO_FIELDS)}


def pdh(lines):
    """``/SlothTune/Health/Pdh``: ``{"faults", "sticky", "firmware", "heard"}`` (``heard``: seconds since
    its newest frame, None unless the robot's CAN listener is on), or None with no REV PDH or from robot
    code without it."""
    got = {}
    for line in lines or ():
        k, _, v = str(line).partition("|")
        got[k] = v
    if not got:
        return None
    try:
        heard = float(got["heard"]) if got.get("heard") not in (None, "") else None
    except ValueError:
        heard = None
    return {"faults": _names(got.get("faults")), "sticky": _names(got.get("sticky")),
            "firmware": got.get("firmware") or "", "heard": heard}


def pdh_words(names, ports=None):
    """The PDH's fault names in a student's words. ``ports``: ``{device: port}`` from the wiring map,
    so a tripped channel names what it feeds."""
    by_port = {int(p): d for d, p in (ports or {}).items() if isinstance(p, (int, float))}
    out = []
    for n in names:
        m = _CH.match(n)
        if m:
            p = int(m.group(1))
            out.append(f"port {p}'s breaker tripped" + (f" ({by_port[p]})" if p in by_port else ""))
        else:
            out.append(PDH_WORDS.get(n, n))
    return out


def can_latched(rows, chains=()):
    """Decision 431, the sticky CAN-fault map: which controllers remember a CAN fault, in cable order.
    ``chains``: each bus's chain from the wiring map. Returns one dict per bus that has any:
    ``{"bus": index, "names": [in cable order], "told": how many controllers on it report,
    "from": the first of them when they are every reporting controller from that point on (a run to the
    far end: the cable into it), "before": the device before it}``. Controllers on no chain come last,
    under bus None."""
    hit = [r["name"] for r in rows if "can" in r.get("sticky_faults", ())]
    told = [r["name"] for r in rows]
    out, placed = [], set()
    for i, chain in enumerate(chains or ()):
        on = [n for n in chain if n in told]
        mine = [n for n in on if n in hit]
        placed.update(on)
        if not mine:
            continue
        at = on.index(mine[0])
        run = on[at:] == mine and len(mine) < len(on)      # all of them is the whole bus, not a place on it
        d = {"bus": i, "names": mine, "told": len(on), "from": mine[0] if run else None, "before": None}
        if run:
            d["before"] = chain[chain.index(mine[0]) - 1]
        out.append(d)
    rest = [n for n in hit if n not in placed]
    if rest:
        out.append({"bus": None, "names": rest, "told": len([n for n in told if n not in placed]), "from": None, "before": None})
    return out
