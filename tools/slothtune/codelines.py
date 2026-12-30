"""Decision 513: the lines of the robot's own code a Troubleshoot question asks about.

"Is the forward stick negated where it enters the drive command?" is answered by reading two or three lines
of code, and finding them is the slow part. This finds them and says where they are. It gives no verdict: one
robot negates a stick in Robot.java and another in Drive.java, and a wrong guess would send people to the
wrong place. Comments are taken out first, so a line somebody turned off is never shown as one that runs.
"""

from __future__ import annotations

import re

MOST = 8            # the lines a check asks about are few; more than this is a search result
LONGEST = 12        # lines of one statement

_TOKEN = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/', re.S)


def no_comments(src):
    """Java with its comments blanked, each line still on its own number."""
    return _TOKEN.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)) if m.group(0)[0] == "/" else m.group(0), src)


_SUPPLIED = r"\.getAsDouble\(\)"     # a stick handed to the drive as a supplier: its sign can be here instead
_FIELD = r"\bfield(?:R\w*|Oriented\w*)?\s*=[^=]|\bboolean\s+field\w*"
_ZERO = r"\b(?:zeroGyro\w*|zeroHeading|zeroYaw|resetGyro|resetHeading|resetPose|resetOdometry|setGyro|setYaw)\s*\("
_SHAPE = r"Math\.pow\(|copySign\(|copyDirectionPow\(|square\w*\(|cube\w*\("

# (problem, check) -> what to look for; "none": what the page says no line does; "missing": a second thing
# worth saying when no line has it; "brief": a list to scan, so the first line of each, and twice as many.
ASKS = {
    ("robot_wrong_direction", "Forward stick negated"):
        {"find": r"getLeftY\(\)|getRawAxis\(\s*1\s*\)", "drive": _SUPPLIED, "none": "reads the left stick's Y"},
    ("robot_wrong_direction", "Side and turn sticks negated"):
        {"find": r"getLeftX\(\)|getRightX\(\)|getRawAxis\(\s*[04]\s*\)", "drive": _SUPPLIED, "none": "reads the left or right stick's X"},
    ("field_relative_wrong", "Red alliance forward is away"):
        {"find": r"getAlliance\(|\bisRed\w*\(|allianceRelative\w*\(", "none": "asks which alliance the robot is on"},
    ("twitchy", "Stick inputs shaped"):
        {"find": r"applyDeadband\(|\.deadband\(|" + _SHAPE, "none": "gives a stick a deadband, or squares or cubes one",
         "missing": (_SHAPE, "No line was found that squares or cubes a stick.")},
    ("always_robot_centric", "Drive command is field-relative"):
        {"find": r"\bdriveFieldOriented\w*\(|\bdriveRobotOriented\w*\(|\b\w*(?:[dD]rive|[sS]werve)\w*\.drive\(|" + _FIELD, "none": "drives the robot"},
    ("always_robot_centric", "Robot-centric button is off"):
        {"find": r"(?i:robot_?(?:relative|centric|oriented))|" + _FIELD, "none": "names robot-centric driving"},
    ("always_robot_centric", "Heading zeroed only on request"): {"find": _ZERO, "none": "zeroes the heading"},
    ("always_robot_centric", "Uses the robot's heading"):
        {"find": r"fromFieldRelativeSpeeds\(|toRobotRelativeSpeeds\(|\.toRobotRelative\(", "none": "turns field speeds into robot speeds itself"},
    # Decision 661: where the code makes each controller (its port), and where it binds buttons to commands.
    ("button_wrong", "Controller on the code's port"):
        {"find": r"\bnew\s+(?:Command)?(?:XboxController|PS4Controller|PS5Controller|Joystick|GenericHID)\s*\(",
         "none": "makes a controller"},
    ("button_wrong", "Button bound as you expect"):
        {"find": r"\.(?:onTrue|onFalse|whileTrue|whileFalse|toggleOnTrue|toggleOnFalse)\s*\(|\bnew\s+JoystickButton\s*\("
                 r"|\.get(?:[ABXY]|LeftBumper|RightBumper|Start|Back|Raw)Button\w*\(",
         "none": "binds a button to a command or reads one", "brief": True},
    # Decision 667: where the code makes each digital input (its port), or reads a SPARK's own limit switch.
    ("switch_wrong", "Cable in the code's port"):
        {"find": r"\bnew\s+DigitalInput\s*\(|\.get(?:Forward|Reverse)LimitSwitch\s*\(",
         "none": "makes a digital input or reads a SPARK's limit switch"},
    # Decision 669: where the code makes each SPARK, with the CAN ID it names. One line to a controller.
    ("can_errors", "Each device its own ID"):
        {"find": r"\bnew\s+Spark(?:Max|Flex)\s*\(", "none": "makes a SPARK MAX or a SPARK Flex", "brief": True},
    # Decision 701: the four checks of a mechanism that shakes which are answered by reading its code.
    ("mechanism_shaky", "Second motor follows the first"):
        {"find": r"\.follow\s*\(", "none": "makes one SPARK follow another"},
    ("mechanism_shaky", "Gains tuned in today's units"):
        {"find": r"ConversionFactor\s*\(", "none": "sets an encoder's conversion factor: its loops work in the SPARK's own turns and RPM"},
    ("mechanism_shaky", "kI zero, or in an I-zone"):
        {"find": r"\.pidf?\s*\(|\.i\s*\(|\.iZone\s*\(|\.setI\s*\(|\.setPID\s*\(|\bnew\s+(?:Profiled)?PIDController\s*\(",
         "none": "sets a loop's gains", "brief": True},
    ("mechanism_shaky", "Goal moves on a profile"):
        {"find": r"(?i:maxmotion)|ProfiledPIDController|TrapezoidProfile|\.cruiseVelocity\s*\(|\.maxAcceleration\s*\(",
         "none": "plans a move with a motion profile", "brief": True},
    # Decision 703: the two checks of a mechanism that sags which are answered by reading its code.
    ("mechanism_sags", "Motors set to brake"):
        {"find": r"\bidleMode\s*\(|\bsetIdleMode\s*\(|\bIdleMode\.k(?:Brake|Coast)\b", "none": "sets a motor to brake or coast",
         "brief": True},
    ("mechanism_sags", "Holds after a move ends"):
        {"find": r"\bsetDefaultCommand\s*\(|\.stopMotor\s*\(|\.set(?:Voltage)?\s*\(\s*0(?:\.0*)?\s*\)",
         "none": "sets a default command or stops a motor", "brief": True},
    # Decision 709: the two checks of shots that vary which are answered by reading the shooter's code.
    ("shots_vary", "Feeds only at speed"):
        {"find": r"\b\w*(?:[aA]tSetpoint|[aA]tSpeed|[aA]tGoal|[uU]pToSpeed|isNear|[aA]tTarget|isReady)\w*\b",
         "none": "asks whether something is at its speed or its goal", "brief": True},
    ("shots_vary", "Speed held by a loop"):
        {"find": r"ControlType\.k\w*Velocity\w*", "none": "runs a motor on a velocity loop", "brief": True},
    # Decision 708: where the drive's sticks are limited, for a robot that tips.
    ("robot_tips", "Speed changes are limited"):
        {"find": r"\bSlewRateLimiter\b", "none": "limits how fast a stick's value can change", "brief": True},
    # Decision 707: the two checks of an intake that jams which are answered by reading its code.
    ("intake_jams", "Current limit fits its motor"):
        {"find": r"\bsmartCurrentLimit\s*\(|\bsetSmartCurrentLimit\s*\(", "none": "sets a motor's current limit", "brief": True},
    ("intake_jams", "Runs until the piece is in"):
        {"find": r"\.until\s*\(|\.withTimeout\s*\(|\.onlyWhile\s*\(|\bisFinished\s*\(",
         "none": "ends a command on a sensor or a timer", "brief": True},
    ("creeps_when_idle", "Brake mode when enabled"):
        {"find": r"setMotorBrake\(|setMotorIdleMode\(|\bidleMode\(|setIdleMode\(", "only_drive": True,
         "none": "sets the drive motors' brake or coast",
         # SwerveModule's constructor, read from YAGSL 2026.4.1: drive setMotorBrake(true), angle false.
         "yagsl": "YAGSL itself puts them in brake mode when the code starts."},
}

_METHOD = re.compile(r"^\s*(?:@\w+\s+)*(?:(?:public|private|protected|static|final|synchronized)\s+)+(?:[\w<>\[\],.? ]+\s+)?(\w+)\s*\([^;]*$")
_IS_DRIVE = re.compile(r"\bSwerveDrive\b|\bSwerveModule\b|\bChassisSpeeds\b")
_SHOWS = re.compile(r"SmartDashboard\.|Shuffleboard\.|System\.out|Logger\.|DogLog\.|DataLogManager\.")   # shown, not driven


def _inside(lines, i):
    """The method line ``i`` is in, or None at the top of the class (or when line ``i`` starts it)."""
    depth = 0
    for k in range(i - 1, -1, -1):
        depth += lines[k].count("}") - lines[k].count("{")
        if depth < 0:
            m = _METHOD.match(lines[k])
            if m:
                return m.group(1)
            depth = 0       # an if, a lambda or a loop around it: keep going out
    return None


def _statement(lines, i):
    """The lines of the call that starts on ``i``: through its last closing bracket."""
    depth, out = 0, []
    for text in lines[i:i + LONGEST]:
        out.append(text)
        depth += text.count("(") - text.count(")")
        if depth <= 0 or text.rstrip().endswith("{"):
            break
    return out


def _dedent(rows):
    rows = [r.expandtabs(4).rstrip() for r in rows if r.strip()]
    left = min((len(r) - len(r.lstrip()) for r in rows), default=0)
    return "\n".join(r[left:] for r in rows)


def answer(project, symptom, short):
    """``{"rows": [{"file", "line", "inside", "code"}], "more", "said"}``: what the code has for this check, or
    None when the check asks nothing of the code or no code is open. ``said``: what no line was found to do."""
    ask = ASKS.get((symptom, short))
    java = getattr(project, "java", None) if project else None
    if not ask or not java:
        return None
    rows, then = [], []      # the stick's own line first, then where the drive uses it
    for name, src in sorted(java.items()):
        src = no_comments(src)
        lines, done = src.split("\n"), -1
        drive = ask.get("drive") if _IS_DRIVE.search(src) else None
        if ask.get("only_drive") and not _IS_DRIVE.search(src):
            continue
        for i, text in enumerate(lines):
            if i <= done or text.lstrip().startswith("import ") or _SHOWS.search(text):
                continue
            own = re.search(ask["find"], text)
            if own or drive and re.search(drive, text):
                part = _statement(lines, i)
                done = i + len(part) - 1
                code = _dedent(part)
                if ask.get("brief") and "\n" in code:      # the first line names the button
                    code = code.split("\n")[0] + " \u2026"
                (rows if own else then).append({"file": name.replace("\\", "/").split("/")[-1], "line": i + 1, "inside": _inside(lines, i),
                                               "code": code})
    said = None
    if not rows:
        said = f"Sloth Tune found no line in this robot's code that {ask['none']}."
        if ask.get("yagsl") and any("swervelib." in src for src in java.values()):
            said += " " + ask["yagsl"]
        then = []
    elif ask.get("missing") and not any(re.search(ask["missing"][0], r["code"]) for r in rows):
        said = ask["missing"][1]
    rows += then
    most = MOST * 2 if ask.get("brief") else MOST
    got = {"rows": rows[:most], "more": max(0, len(rows) - most), "said": said}
    if ask.get("brief"):
        got["brief"] = True      # the page puts these one to a line
    return got


def add(ev, project):
    """Puts each check's lines on it as ``code``. It never answers or suggests anything."""
    for c in ev.get("checks") or []:
        got = answer(project, ev.get("id"), c.get("short"))
        if got:
            c["code"] = got
    return ev
