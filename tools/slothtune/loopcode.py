"""Decision 530: what a mechanism's own code gets wrong about its SPARK's closed loop, read before anything moves.

Each of these ran fine, tuned badly and was found only by running every tuner on the example robot (decisions 520
to 529): a profile followed with no volts for its speed, a kV in a mode that ignores it, gravity held up by the
code and by the SPARK, and a mode REVLib can't report. Read from every file, whether or not the mechanism is
registered with Sloth Tune, so new code is checked the day it is written. Nothing here is a verdict on the robot:
the rows are advice, and a file this can't read plainly says nothing.
"""

from __future__ import annotations

import os
import re

from . import systems
from .codelines import no_comments

CALL = re.compile(r"(?:\b(\w+)\s*\.\s*getClosedLoopController\(\)|\b(\w+))\s*\.\s*(?:setSetpoint|setReference)\s*\(")
PROFILES = r"\b(?:TrapezoidProfile|ExponentialProfile|ProfiledPIDController)\b"
GRAVITY = r"\b(?:Arm|Elevator)Feedforward\b"


def calls(src):
    """Each closed-loop call of a file (comments out): ``{"on", "args", "mode", "state", "sent"}``."""
    out = []
    for m in CALL.finditer(src):
        args = systems._arguments(src, m.end())
        mode = next(iter({systems.control_name(t) for t in re.findall(r"\bk(\w+)", args[1] if len(args) > 1 else "")}
                         & set(systems.MODE_GAINS)), None)
        if not mode:
            continue
        state = re.fullmatch(r"(\w+)\.position", args[0])
        out.append({"on": re.sub(r"\s+", "", m.group(0)).rsplit(".", 1)[0], "args": args, "mode": mode,
                    "state": state.group(1) if state else None, "sent": systems.sent_volts(args, src)})
    return out


def _spark_sets(src, name):
    """Whether a file's SPARK configuration sets this feedforward to something other than 0."""
    return any(not re.fullmatch(r"0+(?:\.0*)?[dDfF]?", v.strip())
               for v in re.findall(r"feedForward\b[^;]*?\.\s*" + name + r"\(\s*([^()]+?)\s*\)", src))


# Decision 536: the sensors a roboRIO port holds for the code alone, and what reads each.
SENSORS = {"DigitalInput": "get", "AnalogInput": "getVoltage", "AnalogPotentiometer": "get", "AnalogEncoder": "get",
           "DutyCycleEncoder": "get", "Encoder": "getDistance"}
SENSOR = re.compile(r"\b(\w+)\s*=\s*new\s+(" + "|".join(SENSORS) + r")\s*\(")


def unseen_sensors(project):
    """Decision 536: sensors a file makes that no file registers (``watchSensor``) or gives a mechanism to read by."""
    from .yagslcfg import _f
    files = {rel: no_comments(raw) for rel, raw in sorted((getattr(project, "java", None) or {}).items())
             if "slothtune" not in rel.replace("\\", "/").lower().split("/")}
    F = []
    for rel, src in files.items():
        shown = " ".join(m.group(0) for m in re.finditer(r"\.\s*(?:watchSensor|position|velocity)\([^;]*?(?=;|\.\s*\w+\(\s*\w+\s*->)", src))
        left = [(n, kind) for n, kind in SENSOR.findall(src) if not re.search(rf"\b{n}\b", shown)]
        if not left:
            continue
        lines = " ".join(f'tune.watchSensor("{n}", {n}::{SENSORS[kind]});' for n, kind in left)
        many = len(left) > 1
        F.append(_f("info", "sensor_unseen", f"{os.path.basename(rel)} reads {'sensors' if many else 'a sensor'} Sloth Tune can't show",
                    f"{'These hold their ports' if many else 'It holds its port'} for the robot code, so bring-up's sensor readout can't open "
                    f"{'them' if many else 'it'}: unplugged, wired wrong or stuck, it shows up nowhere until something doesn't work.",
                    {"kind": "manual", "file": rel, "instruction": f"Where the code sets Sloth Tune up, add {lines} "
                     "Give each the name people call it by."}))
    return F


def findings(project):
    """Rows for the configuration check (:func:`yagslcfg.lint`), one of each kind for a file."""
    from .yagslcfg import _f
    F = unseen_sensors(project)
    for rel, raw in sorted((getattr(project, "java", None) or {}).items()):
        if "setSetpoint" not in raw and "setReference" not in raw:
            continue
        src, name = no_comments(raw), os.path.basename(rel)
        found = calls(src)
        if not found:
            continue
        manual = lambda text, rel=rel: {"kind": "manual", "file": rel, "instruction": text}   # noqa: E731
        slow = next((c for c in found if c["mode"] == "Position" and c["state"]
                     and all(systems.moves_with(t, src) is False for t in c["sent"])), None)
        if slow and re.search(PROFILES, src):
            a = slow["args"]
            line = systems.speed_line({"on": slow["on"], "state": slow["state"], "slot": a[2] if len(a) > 2 else "",
                                       "volts": a[3] if slow["sent"] else ""}, 1.0).replace("1 * ", "kV * ")
            F.append(_f("warn", "loop_no_speed_volts", f"{name} follows a profile without the volts for its speed",
                        "In plain Position mode REV applies no kV, so the mechanism has to fall behind its profile before kP "
                        "moves it, and no kP takes all of that away. Sent with the setpoint, the volts for its speed carry it "
                        "and kP only corrects.",
                        manual(f"{' '.join(line.split())} The Systems tab's measuring run gives kV and writes this line with it. "
                               + systems.LINE_NEEDS)))
        if {c["mode"] for c in found} == {"Position"} and _spark_sets(src, "kV"):
            F.append(_f("warn", "loop_kv_ignored", f"{name} sets a kV its SPARK never uses",
                        "REV applies kV and kA in its velocity and MAXMotion modes only. This file runs its SPARK in plain "
                        "Position mode, so that kV does nothing, however it is tuned.",
                        manual("Send it with the setpoint (kV times the profile's speed), or change the mode to "
                               "kMAXMotionPositionControl, which has a speed for it to use.")))
        both = [k for k in ("kG", "kCos") if _spark_sets(src, k)]
        if both and len({c["on"] for c in found}) == 1 and re.search(GRAVITY, src) \
                and any("calculate" in t for c in found for t in c["sent"]):
            F.append(_f("warn", "loop_gravity_twice", f"{name} holds gravity up twice",
                        f"Its code sends a WPILib feedforward with the setpoint, which has gravity in it, and its SPARK's own "
                        f"{both[0]} adds the same volts again. It rises, or sits above its goal, by itself.",
                        manual(f"Keep one of them: take {both[0]} out of the SPARK's configuration, or give the WPILib "
                               "feedforward a kG of 0.")))
        told = re.search(r"\.sparkGains\(", src)
        if told and not re.search(r"\.control\(", src) and all(len(c["args"]) > 2 for c in found):
            F.append(_f("info", "loop_mode_unsaid", f"{name} doesn't say which mode it runs its SPARK in",
                        "REVLib 2026 only remembers the mode when setSetpoint is given two values. This code also gives a slot "
                        "or a feedforward, so the robot reports open loop, and the live watch can't judge its loop.",
                        manual(f"Add .control(ControlType.k{found[0]['mode']}{'Control' if 'MAX' in found[0]['mode'] else ''}) "
                               "where it calls sparkGains.")))
    return F
