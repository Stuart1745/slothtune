"""Decision 437, the boot audit: what the robot found about two seconds after its code started, read
from the match log. The robot library writes it once (``SlothTune/Boot/Report``, StickyLog.java): each
motor controller as ``name|present|firmware|stickyFaults|stickyWarnings``, read before the library
cleared what the controller remembered. So it holds the one thing no other part of the log has: what
happened before the log began (in the queue, on the cart, at the end of the run before).

One log's report is read here (:func:`read`), and the reports of several logs are judged together
(:func:`judge`), in build quality's shape, so After the match can say "the same controller, three
matches running":

* a controller not heard at startup;
* the controllers that remembered a CAN fault, in cable order (a run of them to the far end names the
  cable before its first; anything else names none);
* a controller that remembered a fault of its own (its sensor, its temperature, its insides);
* controllers that had restarted, or seen low voltage, when the rest had not;
* a controller on firmware from a different year than the rest;
* a swerve SPARK whose settings aren't the other corners' (decision 556, ``SlothTune/Boot/Settings``: what
  each SPARK said it had). Corner against corner, not against the files: the files on the laptop may have
  changed since that match.

What it leaves alone, and why. Every controller remembering the same thing says nothing about one
place: a robot just switched on has every controller restarted, and a bus waking up before the roboRIO
talks may latch a CAN fault on all of them. Stall and overcurrent warnings are part of normal play. The
PDH's own remembered faults are never cleared by the library, so the same old one would be read at
every start: the log's own PDH record (logsummary) already says when each happened.

Limits. A remembered fault says that it happened since the faults were last cleared, not when. A
REV device the code doesn't own can't be seen from this report: that needs the robot's CAN listener
(decision 428). None of this has run on a real robot yet.
"""

from __future__ import annotations

import re

from . import health as H
from . import sparkset
from . import wiring as W

_YEAR = re.compile(r"(\d+)\.\d+")

KEY = "/RealOutputs/SlothTune/Boot/"
REPORT = KEY + "Report"
# REVLib's fault names (StickyLog.FAULT_NAMES) in a student's words, with where each one is.
FAULTS = {
    "sensor": ("a sensor fault", "Its encoder, or the encoder's cable: the small plug on the controller.",
               "Reseat the encoder cable at both ends; look for a pinched or pulled wire.", "motor_encoder"),
    "temperature": ("an overheat fault", "The motor and what it drives: something made it work too hard.",
                    "Robot off: turn that mechanism by hand; it should move freely and evenly.", "heat_estimate"),
    "gateDriver": ("a gate driver fault (inside the controller)", "The controller itself, and its three motor wires.",
                   "Check the three motor wires for a short; if it returns, swap the controller.", "motor_inverter"),
    "escEeprom": ("a memory fault (inside the controller)", "The controller itself.",
                  "Open it in REV Hardware Client; if it returns, swap the controller.", "spark_firmware"),
    "firmware": ("a firmware fault", "The controller's firmware.", "Update it in REV Hardware Client.", "spark_firmware"),
    "motorType": ("a motor type fault", "Its settings: it is set for a different kind of motor than the one wired to it.",
                  "Check the motor type in the code against the motor on the robot.", "motor_inventory"),
    "other": ("a fault it doesn't name", "The controller: REV Hardware Client shows more.",
              "Open it in REV Hardware Client and read its faults there.", "spark_firmware"),
}
# Warnings that mean something only when some controllers have them and the rest don't.
LONE = (
    ("hasReset", "boot_reset", "had restarted (lost power for a moment)",
     "A controller that restarts while the others stay up lost its own power: its two power wires, its breaker "
     "or its PDH port, not the battery (that would restart them all).",
     "Pull on each of its power wires at both ends: none should move.", "power_path", "its power wires to {port}"),
    ("brownout", "boot_lowv", "had seen its voltage fall too low",
     "One controller going low while the rest held is its own feed: a wire or a crimp with too much resistance.",
     "Look at its power wires and crimps, and its breaker's seat in the PDH.", "voltage_sag", "its power wires to {port}"),
)


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def read(series):
    """One log's boot report: ``{"motors": [{"name", "present", "firmware", "faults", "warnings"}],
    "pdh_firmware", "settings"}``, or None from a log without one (robot code from before December 2026).
    ``settings``: ``{name: {...}}`` as link.motor_settings reads them, empty from code before decision 556."""
    lines = next((v for _, v in series.get(REPORT) or [] if v), None)
    if not lines:
        return None
    motors = []
    for line in lines:
        p = (str(line).split("|") + [""] * 5)[:5]
        if p[0]:
            motors.append({"name": p[0], "present": p[1] == "1", "firmware": p[2],
                           "faults": H._names(p[3]), "warnings": H._names(p[4])})
    pdh = H.pdh(next((v for _, v in series.get(KEY + "Pdh") or [] if v), None))
    from .link import motor_settings

    told = (str(x).partition("|") for x in next((v for _, v in series.get(KEY + "Settings") or [] if v), None) or [])
    return {"motors": motors, "pdh_firmware": (pdh or {}).get("firmware") or "",
            "settings": {name: motor_settings(text) for name, _, text in told if name and text}}


def odd_settings(report):
    """One startup's swerve SPARKs whose settings aren't the other corners': ``{name: sentence}`` (sparkset)."""
    said = report.get("settings") or {}
    modules = [n[:-len(" steer")] for n in said if n.endswith(" steer")]
    result = sparkset.compare(modules, [{"name": n, "settings": s} for n, s in said.items()])
    return {r["name"]: text for r, (_, text) in zip(result["odd"], sparkset.lines(result))}


def _logs(k, n):
    return f"in {k} of the {n} logs with a startup check" if n > 1 else "in this log"


def judge(logs, wiring_map=None):
    """Findings across the logs' boot reports (``g["boot"]`` from :func:`read`), as keyword arguments
    for build quality's ``_finding``. Nothing from logs without a report."""
    reads = [g["boot"] for g in logs if g.get("boot")]
    if not reads:
        return []
    n, F = len(reads), []
    buses = (wiring_map or {}).get("buses") or []
    chains = [b.get("chain") or [] for b in buses]
    ports = (wiring_map or {}).get("pdhPorts") or {}

    def port(name):
        return f"PDH port {ports[name]}" if ports.get(name) is not None else "its PDH port"

    def add(fid, level, title, seen, cause, check, where, learn, problems, k):
        F.append({"fid": fid, "level": level, "title": title, "seen": seen, "cause": cause, "check": check,
                  "where": where, "learn": learn, "problems": problems, "logs": k})

    # 1. Every expected device heard.
    gone = {}
    for b in reads:
        for m in b["motors"]:
            if not m["present"]:
                gone[m["name"]] = gone.get(m["name"], 0) + 1
    for name, k in gone.items():
        add("boot_gone", "bad", f"{name} was not on the CAN bus when the robot code started",
            f"About two seconds after the robot code started, the roboRIO had not heard {name}, {_logs(k, n)}.",
            "It had no power, its CAN plug was out, or the code has a different CAN ID than the controller does.",
            "Robot on: its status light. Dark is power; then its CAN plugs; then its ID in REV Hardware Client "
            "against the code.", f"{name}: its CAN plugs and {port(name)}", ["can_bus", "frc_can_id"], ["motor_dead"], k)

    # 2. The controllers that remembered a CAN fault, in cable order. All of them at once is not a place.
    runs = {}
    for b in reads:
        rows = [{"name": m["name"], "sticky_faults": m["faults"]} for m in b["motors"] if m["present"]]
        if len(rows) > 1 and all("can" in r["sticky_faults"] for r in rows):
            continue
        for g in H.can_latched(rows, chains):
            runs.setdefault((g["bus"], tuple(g["names"]), g["from"], g["before"]), []).append(g)
    for (bus, names, first, before), got in runs.items():
        k = len(got)
        confirmed = bus is not None and bool(buses[bus].get("orderConfirmed"))
        who = W._and(names) if len(names) <= 4 else f"{len(names)} controllers ({W._and(names)})"
        if first:
            add("boot_can", "bad" if k >= 2 and confirmed else "warn",
                f"Before the run, every controller from {first} on had latched a CAN fault",
                f"When the robot code started, {who} each still remembered a CAN fault from before it, {_logs(k, n)}. "
                f"In the wiring map they are every controller from {first} to the far end of the cable.",
                f"A run of controllers to the far end shares the cable before its first: between {before} and {first}, "
                "or the plugs at either end of it. It happened before the log began, so the log can't show the moment."
                + ("" if confirmed else " The chain order in the map isn't confirmed: the Wiring tab's one-plug check proves it."),
                f"Reseat and tug the CAN plugs between {before} and {first}; then the Wiring tab's wiggle test, robot on.",
                f"CAN cable: {before} to {first}", ["can_bus", "wiggle_test", "new_or_chronic"], ["cuts_out"], k)
        else:
            alone = len(names) == 1
            add("boot_can", "warn" if k >= 2 else "info",
                f"{who} remembered a CAN fault from before the run",
                f"When the robot code started, {who} still remembered a CAN fault from before it, {_logs(k, n)}"
                + (", and the controllers either side of it did not." if alone else
                   ". They are not one run to the far end of the cable." if bus is not None else
                   ". They are not in the wiring map's chain, so their place on the cable isn't known."),
                "Its own two CAN plugs." if alone else
                "No single cable explains them: an end resistor, a short to the frame or noise reaches the whole bus.",
                "Reseat and tug its CAN plugs." if alone else
                "The Wiring tab's termination check (robot off, a multimeter at the far end).",
                f"{names[0]}: its two CAN plugs" if alone else "CAN bus: both ends",
                ["can_bus", "can_termination"], ["cuts_out"], k)

    # 3. A fault of the controller's own.
    for fault, (words, where, check, learn) in FAULTS.items():
        who = {}
        for b in reads:
            for m in b["motors"]:
                if fault in m["faults"]:
                    who[m["name"]] = who.get(m["name"], 0) + 1
        for name, k in who.items():
            add("boot_fault", "warn", f"{name} remembered {words} from before the run",
                f"When the robot code started, {name} still remembered {words}, {_logs(k, n)}. It happened since its "
                "faults were last cleared (the robot library clears them each time the code starts), before this log began.",
                where, check, f"{name}", [learn, "build_quality"], ["motor_dead"] if fault != "temperature" else ["motor_hot"], k)

    # 4. Some controllers restarted, or saw low voltage, and the rest did not.
    for warning, fid, words, cause, check, learn, where in LONE:
        who = {}
        for b in reads:
            told = [m for m in b["motors"] if m["present"]]
            mine = [m["name"] for m in told if warning in m["warnings"]]
            if len(told) > 1 and 0 < len(mine) < len(told) and len(mine) * 2 <= len(told):
                for name in mine:
                    who[name] = who.get(name, 0) + 1
        for name, k in who.items():
            add(fid, "warn" if k >= 2 else "info", f"{name} {words} before the run, and most of the others had not",
                f"When the robot code started, {name} {words} since its flags were last cleared, {_logs(k, n)}, "
                "while most of the other controllers had not.",
                cause, check, f"{name}: " + where.format(port=port(name)), [learn, "build_quality"], ["cuts_out"], k)

    # 5. Firmware, as the newest log found it. SPARK MAX and SPARK Flex number theirs apart in the last
    # place (26.1.5 beside 26.1.6 is two up-to-date controllers), so only the year is compared.
    by = {}
    for m in reads[-1]["motors"]:
        year = _YEAR.search(m["firmware"] or "")
        if m["present"] and year:
            by.setdefault(year.group(1), []).append(m)
    if len(by) > 1:
        most = max(by, key=lambda y: len(by[y]))
        odd = [m for y in sorted(by) if y != most for m in by[y]]
        names = [m["name"] for m in odd]
        add("boot_firmware", "warn",
            f"{W._and(names)} {'runs' if len(names) == 1 else 'run'} firmware from a different year than the rest",
            f"At startup in the newest log: {most}.x on {_plural(len(by[most]), 'controller')}; "
            + "; ".join(f"{m['firmware']} on {m['name']}" for m in odd) + ".",
            "A controller swapped in from the spares box keeps the firmware it came with. REVLib talks to firmware of "
            "its own year: a controller a year behind may ignore settings or report a firmware fault.",
            "Update it with REV Hardware Client, and check the version after every swap.",
            "Motor controllers: firmware", ["spark_firmware"], [], 1)

    # 6. A swerve SPARK that started with other settings than the other corners (decision 556).
    who = {}
    for b in reads:
        for name, text in odd_settings(b).items():
            who.setdefault(name, []).append(text)
    for name, texts in who.items():
        k = len(texts)
        add("boot_settings", "bad" if k >= 2 else "warn", f"{name} started with other settings than the other corners",
            f"As the robot code started, {texts[-1]}, {_logs(k, n)}.",
            "It missed a setting: the controller didn't take it in time and kept an old one. Or the code gives that corner its own.",
            "Connected, Troubleshoot's 'Every SPARK took its settings' compares it with the files. If it differs, restart the robot "
            "code with everything powered; the same one again: its CAN plugs and its power wires.",
            f"{name}: its CAN plugs and {port(name)}", ["can_bus", "new_or_chronic"], ["pod_slow", "pod_oscillates"], k)
    return F
