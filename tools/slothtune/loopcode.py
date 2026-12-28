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


# Decision 557: a method the robot runs every loop, and a SPARK the file makes.
EVERY_LOOP = re.compile(r"\bvoid\s+(\w*[pP]eriodic|execute)\s*\(\s*\)\s*\{")
SPARK_MADE = re.compile(r"\b(\w+)\s*=\s*new\s+Spark(?:Max|Flex)\s*\(")
CONFIGURE = re.compile(r"\b(\w+)\s*\.\s*configure(?:Async)?\s*\(")


def _every_loop(src):
    """The stretches of a file (comments out) the robot runs every loop: ``[(start, end, method)]``."""
    out = []
    for m in EVERY_LOOP.finditer(src):
        depth, i = 1, m.end()
        while i < len(src) and depth:
            depth += {"{": 1, "}": -1}.get(src[i], 0)
            i += 1
        out.append((m.end(), i, m.group(1)))
    return out


def unsaved_sparks(project):
    """Decision 557: a SPARK set up without saving, which restarts with its old settings, and one saved every
    loop. REV's page "Configuring a SPARK" says to save as the program starts and not while it runs."""
    from .yagslcfg import _f
    F = []
    for rel, name, src in _own_files(project):
        if "PersistParameters" not in src:
            continue
        loops, saved, unsaved, late = _every_loop(src), set(), [], []
        for m in CONFIGURE.finditer(src):
            said = re.search(r"\bk(No)?PersistParameters\b", " ".join(systems._arguments(src, m.end())))
            at = next((x for a, b, x in loops if a <= m.start() < b), None)
            if said and not said.group(1):
                saved.add(m.group(1))
                if at:
                    late.append((m.group(1), at))
            elif said:
                unsaved.append(m.group(1))
        made = set(SPARK_MADE.findall(src))
        # A SPARK saved under another name (a loop over them all) could be any of them: nothing is said then.
        left = [n for n in dict.fromkeys(unsaved) if n in made and n not in saved] if saved <= made else []
        if left:
            many = len(left) > 1
            F.append(_f("warn", "spark_not_saved", f"{name}: {', '.join(left)} {'lose' if many else 'loses'} "
                        f"{'their' if many else 'its'} settings if {'a SPARK' if many else 'the SPARK'} restarts",
                        "It is set up with kNoPersistParameters, so its limit, direction and gains are not saved in it. A breaker "
                        "trip, a loose power wire or a brownout restarts it, and it runs the rest of the match on whatever was "
                        "saved before.",
                        {"kind": "manual", "file": rel, "instruction": "Where the code sets it up as it starts, use "
                         "PersistMode.kPersistParameters. Keep kNoPersistParameters for a change made while the robot runs."}))
        if late:
            who, method = late[0]
            F.append(_f("warn", "spark_saved_running", f"{name} saves {who}'s settings in {method}(), which runs every loop",
                        "Saving takes the SPARK a long time, and the robot's loop waits for it: every motor gets its next command "
                        "late.",
                        {"kind": "manual", "file": rel, "instruction": "Set it up once, in the constructor. For a change while the "
                         "robot runs, make it only when it changes, with PersistMode.kNoPersistParameters."}))
    return F


def _own_files(project):
    """The team's own files, comments out: ``[(path, file name, source)]``."""
    return [(rel, os.path.basename(rel), no_comments(raw)) for rel, raw in sorted((getattr(project, "java", None) or {}).items())
            if "slothtune" not in rel.replace("\\", "/").lower().split("/")]


def _has_limit(src, config):
    """Whether a ``configure(config, ...)`` gives a current limit; None when the file alone can't say."""
    if "smartCurrentLimit" in config:
        return True
    if re.match(r"new\s+Spark(?:Max|Flex)Config\b", config):
        return None if ".apply(" in config else False
    if not re.fullmatch(r"\w+", config) or not re.search(rf"\b{config}\s*=\s*new\s+Spark(?:Max|Flex)Config\b", src):
        return None                                     # built by a method, or in another file
    if re.search(rf"\b{config}\b[^;]*\bsmartCurrentLimit\b", src):
        return True
    # Copied from another configuration, or handed to a method that may set it.
    given = re.sub(rf"\.\s*configure(?:Async)?\s*\(\s*{config}\b", "", src)
    return None if re.search(rf"\b{config}\b[^;]*\.\s*apply\s*\(|[(,]\s*{config}\s*[,)]", given) else False


def unlimited_sparks(project):
    """Decision 558: a SPARK set up with no current limit, unless the motor guard holds it to its motor's."""
    from .yagslcfg import _f
    F = []
    for rel, name, src in _own_files(project):
        watched = set(re.findall(r'\.\s*watch\(\s*"[^"]*"\s*,\s*(\w+)\s*,\s*MotorKind\.', src))
        said = {}
        for m in CONFIGURE.finditer(src):
            config = (systems._arguments(src, m.end()) or [""])[0]
            said.setdefault(m.group(1), []).append(_has_limit(src, config))
        left = [n for n in dict.fromkeys(SPARK_MADE.findall(src))
                if n not in watched and said.get(n) and all(x is False for x in said[n])]
        if left:
            many = len(left) > 1
            F.append(_f("warn", "spark_no_limit", f"{name}: {', '.join(left)} {'have' if many else 'has'} no current limit",
                        "With none in the code a SPARK allows 80 A, its default. In REV's stall test a NEO 550 failed in about 2 s "
                        "at 80 A, and a jam at that limit can trip a 40 A breaker.",
                        {"kind": "manual", "file": rel, "instruction": "Add .smartCurrentLimit(...) to its configuration: 20 for a "
                         "NEO 550, 40 to 60 for a NEO V1.1, 80 at most for a NEO 2.0 or a Vortex. Less if it does its job with less."}))
    return F


DIO = ("digital", "dutycycle", "encoder")      # three kinds of sensor on the roboRIO's one set of DIO ports
SMART_PORTS = 6                                 # SystemCore: six ports, 0 to 5, each digital, PWM or analog


def ports_twice(project):
    """Decision 560: a port the code opens twice, which stops it at startup, and on 2027 a port SystemCore
    hasn't got. There every kind shares the same six ports (WPILib 2027, "Systemcore introduction")."""
    from . import design
    from .yagslcfg import _f
    y27, users, F = getattr(project, "yagsl_year", 2026) == 2027, {}, []
    for p in design.code_ports(project):
        kind = "Smart I/O" if y27 else "DIO" if p["kind"] in DIO else {"analog": "analog", "pwm": "PWM"}.get(p["kind"], p["kind"])
        for port in p["ports"]:
            users.setdefault((kind, port), []).append(f"{p['class']} in {p['file']}")
    for (kind, port), who in sorted(users.items()):
        if len(who) > 1:
            F.append(_f("error", "port_twice", f"{kind} port {port} is opened twice: {', '.join(who)}",
                        "The second one stops the robot code as it starts: WPILib lets a port be opened once."
                        + (" On a SystemCore digital, PWM and analog share the same six ports." if y27 else ""),
                        {"kind": "manual", "file": who[1].rsplit(" in ", 1)[-1],
                         "instruction": "Correct the port that is wrong. If both read one sensor, make it once and hand it to both."}))
        elif y27 and port >= SMART_PORTS:
            F.append(_f("error", "port_missing", f"Port {port} ({who[0]}) is not on a SystemCore",
                        "It has six Smart I/O ports, 0 to 5, for digital, PWM and analog together.",
                        {"kind": "manual", "file": who[0].rsplit(" in ", 1)[-1], "instruction": "Move it to a free port, 0 to 5, "
                         "or its sensor to a SPARK's data port."}))
    return F


WAIT = re.compile(r"\b(Thread\s*\.\s*sleep|Timer\s*\.\s*delay)\s*\(")
OWN_THREAD = re.compile(r"\bnew\s+Thread\b|\bextends\s+Thread\b|\bNotifier\b|\bCompletableFuture\b|\bExecutor\w*\b|\bimplements\s+Runnable\b")


def waits(project):
    """Decision 559: code that waits, in a program whose every part runs in one 20 ms loop. A file that starts
    a thread of its own may well wait there: it gets no row."""
    from .yagslcfg import _f
    F = []
    for rel, name, src in _own_files(project):
        found = None if OWN_THREAD.search(src) else WAIT.search(src)
        if not found:
            continue
        call = re.sub(r"\s+", "", found.group(1))
        F.append(_f("warn", "code_waits", f"{name} stops the whole robot with {call}",
                    "Everything runs in one loop, every 20 ms. While this waits nothing else in the code runs: no driving, "
                    "no stopping at a limit, no other mechanism. The motors keep doing what they were last told.",
                    {"kind": "manual", "file": rel, "instruction": "In a command, use Commands.waitSeconds(...) between two steps, or "
                     "withTimeout(...). Elsewhere, start a Timer and check hasElapsed(...) each loop."}))
    return F


ALLIANCE_GET = re.compile(r"\bgetAlliance\s*\(\s*\)\s*\.\s*(?:get|orElseThrow)\s*\(\s*\)")
MAYBE = re.compile(r"\bOptional\s*<[^;=(){}]*>\s+(\w+)\s*=|\bvar\s+(\w+)\s*=[^;]*\bgetAlliance\s*\(\s*\)\s*;")
# A command made of plain functions, and how many of them come before the subsystems it needs.
PLAIN = re.compile(r"(?:Commands\s*\.\s*(run|runOnce|startEnd|runEnd)|new\s+(RunCommand|InstantCommand|StartEndCommand|FunctionalCommand))\s*\(")
PLAIN_ARGS = {"run": 1, "runOnce": 1, "RunCommand": 1, "InstantCommand": 1, "startEnd": 2, "runEnd": 2, "StartEndCommand": 2, "FunctionalCommand": 4}
JOINS = r"(?:sequence|parallel|race|deadline|repeatingSequence|andThen|beforeStarting|alongWith|raceWith|deadlineFor|deadlineWith)"
JOINED = re.compile(rf"\b{JOINS}\s*\(")
SENSED = re.compile(r"\bwhile\s*\((?=[^;{]*(?:\.\s*get\s*\(\s*\)|\bget(?:Position|Velocity|Distance|Angle|Voltage|FPGATimestamp)\s*\(|\bhasElapsed\s*\())")


# Text compared with == or !=: a word in quotes on one side, and something other than null or a word on the other.
SAME_TEXT = re.compile(r'(?<![\w"])(?!null\b)([A-Za-z_][\w.]*(?:\([^()";]*\))?)\s*[!=]=\s*"[^"\n]*"|"[^"\n]*"\s*[!=]=\s*(?!null\b)[A-Za-z_]')
# Only run while the robot is enabled, so the Driver Station is there and has said the alliance.
ENABLED_ONLY = re.compile(r"(?:teleop|autonomous)(?:Init|Periodic)")
A_METHOD = re.compile(r"\b(\w+)\s*\([^(){};]*\)\s*(?:throws\s+[\w.,\s]+)?\{")


def _in_method(src, at):
    """The name of the method the code at ``at`` is in, or ""."""
    names = [m.group(1) for m in A_METHOD.finditer(src, 0, at) if m.group(1) not in ("if", "for", "while", "switch", "catch", "synchronized")]
    return names[-1] if names else ""


def _joined_twice(src):
    """The commands kept in one variable and put into more than one group, by name."""
    names = re.findall(r"\bCommand\s+(\w+)\s*=", src)
    uses = {n: 0 for n in names if names.count(n) == 1 and len(re.findall(rf"\b{n}\s*=(?!=)", src)) == 1}
    for m in JOINED.finditer(src):
        for a in systems._arguments(src, m.end()):
            if a in uses:
                uses[a] += 1
    for n in uses:
        uses[n] += len(re.findall(rf"\b{n}\s*\.\s*(?:{JOINS}|withTimeout|until|onlyIf|onlyWhile|unless|repeatedly|asProxy)\s*\(", src))
    return [n for n, k in uses.items() if k > 1]


def stops(project):
    """Decision 592: code that throws the first time it runs, which ends the whole robot program. Each was run
    against WPILib 2026 to see it throw."""
    from .yagslcfg import _f
    F = []
    ends = "An error nobody catches ends the whole robot program: nothing moves until it has started again, and then it may happen again."
    for rel, name, src in _own_files(project):
        manual = lambda text, rel=rel: {"kind": "manual", "file": rel, "instruction": text}   # noqa: E731
        if any(not ENABLED_ONLY.fullmatch(_in_method(src, m.start())) for m in ALLIANCE_GET.finditer(src)) and not re.search(r"getAlliance\s*\(\s*\)\s*\.\s*(?:isPresent|isEmpty)", src):
            F.append(_f("error", "code_alliance", f"{name} asks for the alliance before it has to be known",
                        "Until the Driver Station has connected there is no alliance, and getAlliance().get() then throws. In code that "
                        "runs as the robot starts, that is every time. " + ends,
                        manual("DriverStation.getAlliance().map(a -> a == DriverStation.Alliance.Red).orElse(false), asked when it is needed.")))
        for m in MAYBE.finditer(src):
            who = m.group(1) or m.group(2)
            if re.search(rf"\b{who}\s*\.\s*(?:get|orElseThrow)\s*\(\s*\)", src) and not re.search(
                    rf"\b{who}\s*\.\s*(?:isPresent|isEmpty|ifPresent\w*|or|orElse|orElseGet|map|filter)\s*\(", src):
                F.append(_f("error", "code_maybe_empty", f"{name} uses {who} without asking whether there is one",
                            f"It is an Optional: it can be empty, and {who}.get() then throws. A camera that sees no tag gives an empty one. " + ends,
                            manual(f"if ({who}.isPresent()) {{ ... {who}.get() ... }}")))
                break
        for m in re.finditer(r"\bsetDefaultCommand\s*\(", src):
            first = (systems._arguments(src, m.end()) or [""])[0]
            p = PLAIN.match(first)
            if p and "addRequirements" not in first and len(systems._arguments(first, p.end())) <= PLAIN_ARGS[p.group(1) or p.group(2)]:
                F.append(_f("error", "code_default_command", f"{name} gives a subsystem a default command that doesn't name it",
                            "WPILib refuses it: \"Default commands must require their subsystem\". That happens as the robot starts. " + ends,
                            manual("Name the subsystem at the end, Commands.run(() -> ..., subsystem), or make it from the subsystem: subsystem.run(() -> ...).")))
                break
        for who in _joined_twice(src)[:1]:
            F.append(_f("error", "code_command_twice", f"{name} puts the command {who} into two groups",
                        "A command can be part of one group only, and the second one throws: \"Commands that have been composed may not be "
                        "added to another composition\". " + ends,
                        manual(f"Make {who} a method that returns a new command each time, and call it in both places.")))
        same = next((ln for ln in src.splitlines() if SAME_TEXT.search(ln)), None)
        if same:
            F.append(_f("warn", "code_text_compared", f"{name} compares text with == instead of equals",
                        "In Java == asks whether two pieces of text are the same one in memory, not whether they say the same. Text that came "
                        "from the Driver Station, a dashboard or a file never is, so the answer is always no.",
                        manual("\"text\".equals(value) in place of value == \"text\". It is here: " + " ".join(same.split())[:110])))
        if SENSED.search(src) and not OWN_THREAD.search(src):
            F.append(_f("warn", "code_waits_loop", f"{name} waits in a while loop for something to change",
                        "Everything runs in one loop, every 20 ms. While this one goes round nothing else in the code runs, and a sensor that "
                        "never gets there stops the robot for good. The motors keep doing what they were last told.",
                        manual("In a command, use Commands.waitUntil(() -> ...) or until(() -> ...). Elsewhere, check it once each loop with an if.")))
    return F


SET_UP = re.compile(r"\bAutoBuilder\s*\.\s*configure\s*\(")
ALWAYS = re.compile(r"\(\s*\)\s*->\s*(?:\{\s*return\s+)?(true|false)\s*(?:;\s*\})?")


def auto_setup(project):
    """Decision 566: what ``AutoBuilder.configure`` (PathPlannerLib 2026.1.2) is handed: its third argument is the
    robot's own speeds, its fourth drives by them, its seventh says when to mirror a path. Read from the words
    in the call itself: a method of the team's own with a neutral name says nothing here."""
    from .yagslcfg import _f
    F = []
    for rel, name, src in _own_files(project):
        for m in SET_UP.finditer(src):
            a = systems._arguments(src, m.end())
            if len(a) < 7:
                continue
            manual = lambda text, rel=rel: {"kind": "manual", "file": rel, "instruction": text}   # noqa: E731
            if re.search(r"(?i)\bget\w*field\w*(?:velocity|speed)|\bfield\w*speeds\b", a[2]) and "toRobotRelative" not in a[2] \
                    and "fromFieldRelative" not in a[2]:
                F.append(_f("error", "auto_field_speeds", f"{name} gives PathPlanner the robot's speeds in the field's directions",
                            "PathPlanner takes them as the robot's own forward and left. They agree while the robot faces away from the "
                            "blue wall; turned, it corrects for a motion that isn't there and leaves the path.",
                            manual("Give AutoBuilder.configure the robot-relative speeds: with YAGSL, getRobotVelocity.")))
            if re.search(r"\bdriveFieldOriented\b|\bdriveFieldRelative\b|\bfromFieldRelativeSpeeds\b|\bfromRobotRelativeSpeeds\b", a[3]):
                F.append(_f("error", "auto_field_output", f"{name} drives PathPlanner's speeds in the field's directions",
                            "PathPlanner sends the robot's own forward and left. Driven as the field's, a robot that isn't facing away "
                            "from the blue wall goes off in another direction.",
                            manual("In AutoBuilder.configure, drive by them as they are: with YAGSL, setChassisSpeeds(speeds).")))
            flip = ALWAYS.fullmatch(a[6])
            fix = manual("As the seventh argument of AutoBuilder.configure: () -> DriverStation.getAlliance().map(a -> a == "
                         "DriverStation.Alliance.Red).orElse(false)")
            if flip and flip.group(1) == "false":
                F.append(_f("warn", "auto_never_mirrored", f"{name} never mirrors its paths for the red alliance",
                            "Paths are drawn from the blue side. On red this robot drives the blue path as it is drawn, from the wrong end of "
                            "the field. (On purpose if the team draws its red autos by hand.)", fix))
            elif flip:
                F.append(_f("error", "auto_always_mirrored", f"{name} mirrors its paths on the blue alliance too",
                            "Paths are drawn from the blue side, and a blue robot must drive them as they are.", fix))
    return F


def findings(project):
    """Rows for the configuration check (:func:`yagslcfg.lint`), one of each kind for a file."""
    from .yagslcfg import _f
    F = unseen_sensors(project) + unsaved_sparks(project) + unlimited_sparks(project) + ports_twice(project) + waits(project) \
        + stops(project) + auto_setup(project)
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
