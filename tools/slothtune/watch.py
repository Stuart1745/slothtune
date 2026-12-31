"""Troubleshoot's live watch: while the robot is connected, what it reports and what its live checks
flag, turned into a short list of what might be wrong, each with its likely cause, what to do and
the problems to open.

Three sources, read every few seconds by the page (server.api_watch):
- the robot's messages (robotlog: its console and its alerts), matched against the patterns below;
- the robot's own live checks (monitor flags), through diagnose.sweep;
- the wiring map's live diagnosis (a CAN cut, a device dropping out, a bus with errors).

A message no pattern knows still shows when it keeps coming back, as itself, so nothing is hidden.
"""
import re

# (pattern, title, likely cause, what to do, problems to open). Checked in order: the first match wins.
MESSAGES = [
    (r"\bcan\b.*(time ?out|timed out|not received|stale)|(time ?out|timed out).*\bcan\b|spark.*(time ?out|timed out)"
     r"|\[rev\].*(time ?out|timed out)",
     "A CAN device stopped answering",
     "A loose or cut CAN wire, or a controller that lost power: the code's messages to it time out.",
     "Open the Wiring tab: it shows where the chain went silent. Then check that bus's plugs and the device's power.",
     ["motor_dead", "cuts_out"]),
    (r"brown ?out|voltage.*(low|drop)|under ?volt",
     "The battery voltage sagged (a brownout)",
     "A weak or old battery, a loose battery or main-breaker lug, or too many motors pulling hard at once.",
     "Swap in a charged battery and wiggle the battery leads and main breaker. If it keeps happening, lower the current limits.",
     ["cuts_out"]),
    (r"loop time of .*overrun|loop overrun|watchdog not fed|overrun",
     "The robot code's loop runs late",
     "Something in the code takes longer than 20 ms (a slow print, a file write, a wait on a sensor), so the robot reacts late.",
     "Read the times printed right after this message: the slow part has the biggest number.",
     ["twitchy", "pod_oscillates"]),
    (r"joystick.*(not available|unplugged|port \d)|controller is plugged",
     "A joystick isn't where the code expects it",
     "It's unplugged, or the Driver Station put it on a different port than the code reads.",
     "Plug it in, then in the Driver Station's USB tab (the Gamepad tab on the 2027 FIRST Driver Station) drag "
     "it to the port the code reads (usually 0).",
     ["nothing_moves"]),
    (r"output not updated often enough|motor ?safety",
     "A motor's output wasn't updated in time",
     "The code stopped sending that motor commands (a stuck command, or the loop running late), so it was shut off.",
     "Check that a command is driving it every loop, and look for loop overrun messages too.",
     ["cuts_out", "nothing_moves"]),
    (r"unhandled exception|exception in thread|nullpointerexception|traceback|robots? should not quit|robot code.*crash",
     "The robot code crashed and restarted",
     "An error in the code stopped it. Everything stops until it restarts.",
     "Read the first line under the error that names your code (at frc.robot...): that's the line that failed. Fix it and deploy again.",
     ["no_robot_code"]),
    (r"(navx|pigeon|canandgyro|gyro|\bimu\b).*(not|fail|disconnect|time ?out|error)",
     "The gyro isn't answering",
     "Its cable, its CAN ID, or it was moved while it calibrated at boot.",
     "Check its cable and CAN ID, then reboot with the robot sitting still.",
     ["gyro", "field_relative_wrong"]),
    (r"(encoder|cancoder|duty ?cycle).*(not connected|disconnect|fail|invalid|error)",
     "An encoder isn't reading",
     "Its cable is loose or in the wrong port, or its ID or port in the config is wrong.",
     "Check the cable from the encoder to the controller, then its ID or port in the robot's config.",
     ["drive_encoder", "pod_wrong_direction"]),
    (r"photon|limelight|camera.*(not|disconnect|fail)",
     "A camera isn't answering",
     "It lost power or network, or its name in the code doesn't match the name on the coprocessor.",
     "Check its power and network cable, then that the camera name in the code matches.",
     ["camera"]),
    (r"firmware",
     "A device's firmware doesn't match",
     "The library in the code expects a newer (or older) firmware than the device has.",
     "Update the device with the REV Hardware Client, then reboot the robot.",
     ["motor_dead"]),
    (r"over ?current|sticky fault|\bstall|temperature|overheat|too hot",
     "A motor is overloaded or too hot",
     "It's stalled against something, its current limit is too high, or the mechanism binds.",
     "Let it cool, free the mechanism by hand, and check the current limit.",
     ["motor_hot"]),
    # Decision 563: PathPlannerLib's own words for a name it doesn't have; the row below would blame a file.
    (r"has not been registered with NamedCommands",
     "The auto uses a named command the code hasn't registered",
     "The code never registers that name, or does it after the auto is built, so that step does nothing.",
     "Register it above the line that builds the auto, with the same name, capitals and spaces too.",
     ["auto_skips_step"]),
    (r"pathplanner|failed to load (path|auto)|(path|auto).*not found",
     "An auto or path didn't load",
     "Its file name in the code doesn't match the file deployed, or the file wasn't deployed.",
     "Check the name, then deploy again so the deploy folder goes to the robot.",
     ["auto_first_run", "auto_inaccurate"]),
]
_COMPILED = [(re.compile(p, re.I), t, c, f, s) for p, t, c, f, s in MESSAGES]
MAX = 6


def match(text):
    for rx, title, cause, fix, syms in _COMPILED:
        if rx.search(text or ""):
            return {"title": title, "cause": cause, "fix": fix, "symptoms": syms}
    return None


def known(text, titles=None):
    """Decision 736: what a message the tool knows means, for the list of every message: ``{"title",
    "cause", "fix", "problems": [{"id", "title"}]}``, or None for one no pattern knows. The watch showed
    this for its first few; the list it sends people to for the rest had only the robot's own words."""
    hit = match(text)
    if not hit:
        return None
    if titles is None:
        from . import diagnose
        titles = {s["id"]: s["title"] for s in diagnose.SYMPTOMS}
    return {"title": hit["title"], "cause": hit["cause"], "fix": hit["fix"],
            "problems": [{"id": i, "title": titles[i]} for i in hit["symptoms"] if i in titles]}


def _ago(s):
    s = float(s)
    return f"{round(s)} s ago" if s < 60 else f"{round(s / 60)} min ago" if s < 3600 else f"{s / 3600:.1f} h ago"


def suggestions(messages=(), flags=(), wiring_findings=(), titles=None, radio=None):
    """What might be wrong now, most urgent first: ongoing errors, then the robot's live checks, then
    the wiring, then what stopped or only warns. Each: ``state`` (bad, warn), ``title``, ``seen`` (what
    the tool saw), ``cause``, ``fix``, ``source`` (messages, check, wiring), ``problems`` ([{id, title}])
    and, for the wiring, ``tab``."""
    from . import diagnose
    titles = titles or {s["id"]: s["title"] for s in diagnose.SYMPTOMS}
    probs = lambda ids: [{"id": i, "title": titles[i]} for i in ids if i in titles]
    out = {}

    for m in messages:
        hit = match(m.get("text"))
        if not hit and not (m.get("repeating") or m.get("level") == "error"):
            continue
        state = "bad" if m.get("level") == "error" and m.get("ongoing") else "warn"
        key = ("msg", hit["title"] if hit else m.get("text"))
        seen = (f"The robot said “{m.get('text', '')[:140]}” {m.get('count', 1)}×"
                f"{', still happening' if m.get('ongoing') else ', last ' + _ago(m.get('last_ago_s', 0))}.")
        rank = (0 if m.get("ongoing") and m.get("level") == "error" else 3 if not m.get("ongoing") else 2)
        prev = out.get(key)
        if prev and prev["_rank"] <= rank:
            prev["more"] += 1
            continue
        out[key] = {"state": state, "title": hit["title"] if hit else m.get("text", "")[:120], "seen": seen,
                    "cause": hit["cause"] if hit else "", "fix": hit["fix"] if hit else "",
                    "source": "messages", "problems": probs(hit["symptoms"]) if hit else [],
                    "more": prev["more"] + 1 if prev else 0, "_rank": rank}

    for f in diagnose.sweep((), flags, None):
        key = ("check", tuple(f["evidence"]))
        out[key] = {"state": f["state"], "title": "; ".join(f["evidence"]),
                    "seen": "The robot's live check flags it now.", "cause": f.get("cause") or "",
                    "fix": f.get("fix") or "", "source": "check", "problems": [
                        {"id": p["id"], "title": p["title"]} for p in f["problems"] if p.get("id")],
                    "more": 0, "_rank": 1}

    for w in wiring_findings:
        if w.get("level") not in ("error", "warn"):
            continue
        out[("wiring", w["title"])] = {"state": "bad" if w["level"] == "error" else "warn", "title": w["title"],
                                       "seen": "The wiring map's live check, from the devices that answer on CAN.",
                                       "cause": w.get("why") or "", "fix": w.get("fix") or "", "source": "wiring",
                                       "problems": probs(["motor_dead"]), "tab": "wiring", "more": 0,
                                       "_rank": 1 if w["level"] == "error" else 2}

    # Decision 320: the roboRIO asks its own radio how it is every 5.81 s. No answer while this laptop still
    # hears the robot: a laptop on a tether or USB, and a radio that is off or rebooting, or its cable out.
    if radio and radio.get("connected") is False:
        out[("radio", "")] = {"state": "warn", "title": "The roboRIO can't reach its radio",
                              "seen": "The robot asks its radio for its status every 6 s or so; the last ask got no answer.",
                              "cause": "The radio is off or restarting (about a minute), or the Ethernet cable between "
                                       "the radio and the roboRIO is out.",
                              "fix": "Look at the radio's lights; reseat its power and the Ethernet cable to the roboRIO, "
                                     "and tie both down near their plugs.",
                              "source": "check", "problems": probs(["comms_drops", "hit_wall"]), "more": 0, "_rank": 1}

    rows = sorted(out.values(), key=lambda r: (r["_rank"], r["state"] != "bad"))
    for r in rows:
        r.pop("_rank")
    return {"items": rows[:MAX], "hidden": max(0, len(rows) - MAX)}
