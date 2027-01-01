"""The swerve troubleshooter: symptoms in a student's words, causes in order of likelihood.

Each symptom is a list of checks. Every check is a yes/no question where **yes means healthy**,
asked in the order a good mentor would ask them: cheapest and most likely first, nothing that
needs the robot moving until the motionless checks have passed. The first check that answers
"no" names the cause and the fix.

A check can carry automatic evidence the tool gathers itself:

* ``lint``    - config findings from :mod:`yagslcfg` (no robot needed)
* ``monitor`` - live telemetry rules from :mod:`monitor` (robot on, any mode)
* ``test``    - a test to run, judged by :mod:`advisor`
* ``net``     - the network check's findings (:mod:`station`): the Driver Station, this laptop's
  address, the firewall and the radios. Its ``netcheck`` action runs that check.

When evidence exists the tool pre-answers the question and shows why; the student confirms.
Where only eyes can tell - which way the top of a tire moves - the check says exactly what to
watch for.
"""

from __future__ import annotations

import re

from . import dslog, sparkset

# Shorthand for the "where" of each check.
DISABLED = "DISABLED"   # robot on, disabled: safest, nothing can move
LAPTOP = "LAPTOP"       # at the Driver Station laptop: its settings, nothing on the robot
BLOCKS = "BLOCKS"       # wheels in the air
FIELD = "FIELD"         # on the floor, it moves


# A hand test the page runs beside a check (web/handtest.js): "wheel" (each wheel rolled), "steer"
# (each module turned), "both", or "straight" (every wheel set straight reads 0°).
HANDTESTS = ("wheel", "steer", "both", "straight")


# The flow chart's three tiers (decision 118, Stuart: "starting with the easiest fixes (firmware
# network connections plugging things in), then the electrical connections and mechanical
# functions, then the hardest things"). Every check names its tier, and a symptom's checks never go
# back down a tier:
#   1  seconds, no tools: power and battery, firmware and versions, network and Driver Station,
#      things plugged in, and the config files the tool reads itself
#   2  hands on the robot: electrical connections, then mechanical functions, hand checks, on blocks
#   3  under load or on the floor: tests, intermittent faults, brownouts, settings and tuning, logs
TIERS = [
    (1, "Easiest: power, firmware, network, plugged in"),
    (2, "Electrical connections, then mechanical"),
    (3, "Hardest: under load, intermittent, settings"),
]


# The Driver Station's lights: NI's (2026), and the FIRST Driver Station's status pane (2027,
# SystemCore). The page shows the one for the robot code's year (``y2027``), and offers both when
# it doesn't know the year.
DS_LIGHTS = {"src": "img/ts/ds-lights.svg",
             "alt": "The Driver Station's Communications, Robot Code and Joysticks lights, and what green and red mean.",
             "y2027": {"src": "img/ts/ds-status-2027.svg",
                       "alt": "The 2027 FIRST Driver Station's status pane: its pings, Connection, Robot Code, Gamepad, "
                              "battery and status line, and what green and red mean."}}


ROBOT_OFF = re.compile(r"\b[Rr]obot off\b")

# Decision 727: a check that takes several actions prints them numbered, like a fix. A sentence of ``how`` is a
# step when it begins with one of these words, alone or after "Then". Any other sentence says what the step
# before it shows, and the page prints it under that step. The first sentence is always a step.
HOW_VERBS = frozenset(
    "ask bind build check clear compare connect count disable disconnect do drive enable feel find follow grab hold "
    "keep lean let lift listen load look mark measure open plug press pull push put read recall roll run search set "
    "shoot show sight sort squeeze stand start stop try tug turn unplug wait walk watch wiggle work zero".split())
_SENTENCE_END = re.compile(r"[.!?][\"')]*(?=\s+[A-Z0-9'\"(])")
_NO_END = re.compile(r"\b(e\.g|i\.e|vs)\.$")


def sentences(text):
    """A check's words, a sentence at a time, split where the page splits them (``sentences`` in web/trouble.js)."""
    out, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        if _NO_END.search(text[start:m.end()]):
            continue
        out.append(text[start:m.end()].strip())
        start = m.end()
    if text[start:].strip():
        out.append(text[start:].strip())
    return out


def how_do(how):
    """For each sentence of a how-to, whether it is a step: something to do."""
    out = []
    for n, line in enumerate(sentences(how)):
        w = [x.strip(":,.;").lower() for x in line.split()[:2]]
        out.append(n == 0 or w[0] in HOW_VERBS or (w[0] == "then" and len(w) > 1 and w[1] in HOW_VERBS))
    return out


# Decision 737: a question asks one thing. Some fifty also said, after a colon, what counts as yes ("Is the
# robot on: the PDH's display lit and the radio's PWR light on?"), and some ended with when the check does not
# apply ("(One motor: yes.)"): three things in one heading. The page prints them apart.
_ASKS = r"(?:is|are|does|do|can|has|have|did|will|was|were|should)\b"
_ASIDE = re.compile(r"\?\s*\(([^()]*)\)\s*$")


def ask(q):
    """``{"q", "yes", "aside"}`` for a question that says more than what it asks, else None. ``q``: what is
    asked. ``yes``: what counts as yes, as a sentence. ``aside``: when the check does not apply, and what to
    answer then. A colon after a condition ("Robot disabled: is the battery ...") is no split: the question
    is what follows it."""
    text, aside = q.strip(), ""
    m = _ASIDE.search(text)
    if m:
        aside, text = m.group(1).strip(), text[:m.start() + 1]
        if aside.endswith(": yes."):
            aside = aside[:-len(": yes.")] + ": answer Yes."
    head, sep, tail = text.partition(": ")
    yes = ""
    if sep and text.endswith("?") and re.search(r"(?:^|, )" + _ASKS, head, re.I) and not re.match(_ASKS, tail, re.I):
        yes, text = tail[:-1].strip() + ".", head + "?"
    return {"q": text, "yes": yes, "aside": aside} if yes or aside else None


def check(q, how, where, if_no, fix, action=None, auto=None, diagram=None, handtest=None,
          tier=None, short=None, figure=None):
    """One yes/no question. ``tier`` (1-3) places it on the flow chart, ``short`` (32 characters at
    most) names it there, and ``figure`` ({"src", "alt"}) is its drawing, when it has its own."""
    c = {"q": q, "how": how, "where": where, "if_no": if_no, "fix": fix, "tier": tier, "short": short}
    # Decision 719: a check that asks for the robot off says so where the page names its place. The page said
    # "Robot disabled" over a question that began "Robot off": disabled, the robot still has power.
    if where == DISABLED and ROBOT_OFF.search(f"{q} {how}"):
        c["off"] = True
    steps = how_do(how)
    if sum(steps) > 1:
        c["how_do"] = steps      # which of its sentences the page numbers
    asked = ask(q)
    if asked:
        c["ask"] = asked        # decision 737: the question, what counts as yes, when it does not apply
    if figure:
        c["figure"] = figure
    if handtest:
        c["handtest"] = handtest
    if action:
        c["action"] = action
    if auto:
        c["auto"] = auto
    if diagram:
        c["diagram"] = diagram
        if diagram.get("lights"):
            c["lights"] = diagram["lights"]   # Troubleshoot's Status lights (web/blinks.js), by device
    return c


# Decision 699: a mechanism's own test, Auto-tune and gains live in the Systems tab.
SYSTEMS_TAB = {"type": "tab", "tab": "systems",
               "why": "Test it runs a step and says if it buzzes, overshoots or never settles"}
STEER_LOST = "The controller started again with its encoder at zero, so its pod points off by wherever it was."
# Decision 751: where a swerve module's current limit lives, for a fix that changes one.
LIMIT_AT = "in physicalproperties.json (currentLimit, or statorCurrentLimit on 2027 code)"
# Decision 742: the PDH clamps a wire under a lever, so nothing on it is tightened: a loose wire is seated again.
PDH_SEAT = "Seat a loose one again at the PDH: lever up, wire in fully, lever down."
STEER_BACK = ("Restart the robot code to line it up again. Then, robot off: tug that controller's power wires at both ends. "
              + PDH_SEAT + " Deploy a Sloth Tune library from 2026-12-28 or later: it lines the pod up by itself.")
# Decision 742: the battery's lugs are on its own two terminals and on the main breaker's two studs: the PDH
# takes bare wire under a lever. With the main breaker off the battery's lead is still live up to the breaker,
# and the battery's terminals are live always: the battery is unplugged before a wrench goes near either.
LUGS_HOW = ("Pull the SB50 gently. Try to turn each lug by hand, on the battery's two terminals and on the main "
            "breaker's two studs: one that turns has a loose nut.")
LUGS_FIX = ("Unplug the battery at the SB50 first: turning the main breaker off leaves the battery's lead live. "
            "Tighten the loose nut, and put back any cover you moved. On the battery itself, do one terminal at a "
            "time and keep the wrench off the other one: a wrench across both is a dead short. Push the SB50 "
            "together until it latches.")


def _powered(who, q, if_no, fix, tier):
    """Decision 619: a controller of this kind ("steer", "drive" or "mechanism") that lost power for a moment, as
    the last logs say. ``who`` keeps another kind's restart from answering it (:func:`evaluate`)."""
    return check(q, "Run the network check. It reads the last log for a controller that rebooted. "
                 "The From the logs view, on Troubleshoot's first page, lists them too.",
                 DISABLED, if_no, fix, NETCHECK, {"net": ["dslog-rebooted", "robotlog-rebooted"], "who": who}, SEE_FEED,
                 tier=tier, short="Controller kept its power")


def _gyro_powered():
    """Decision 621: a gyro that lost power for a moment, as the robot library said in the last logs."""
    return check("Did the gyro keep its power the whole time?",
                 "Run the network check. It reads the last log for a gyro that restarted. The From the logs view, on Troubleshoot's first page, lists it too.", DISABLED,
                 "It started and calibrated again in the middle of the run, so its heading can start over.",
                 "Zero the gyro with the robot facing straight away from the driver station. Then, robot off: tug its power and "
                 "CAN wires at both ends.", NETCHECK, None, SEE_FEED, tier=1, short="Gyro kept its power")


def _code_kept_running():
    """Decision 623: the robot code starting again mid-run, which starts the heading over."""
    return check("Did the robot code run the whole time, with no restart after the heading was zeroed?",
                 "Run the network check. It reads the Driver Station's last log for a crash or a restart. The From the logs view, on Troubleshoot's first page, lists it too.", DISABLED,
                 "The code started again in the middle of the run. Its heading starts at whichever way the robot faced then.",
                 "Face the robot straight away from the driver station and press the zero-gyro button. Then find why it restarted: "
                 "see 'Stutters, browns out or reboots'.", NETCHECK,
                 {"net": ["dslog-crash", "dslog-code-restart", "dslog-rio-restart"]}, tier=1, short="Robot code never restarted")


# Where to look, on FIRST's drawing of the control system (web/frcmap.js: a view, parts to outline).
def _spot(part, label):
    return {"part": part, "state": "here", "label": label}


SEE_POWER = {"view": "power", "lights": ["REV PDH", "roboRIO"], "focus": [_spot("battery", "Battery: 12.5 V or more at rest"),
                                        _spot("breaker", "120 A main breaker: tight lugs"),
                                        _spot("pdh_battery", "Battery leads into the PDH: no wobble"),
                                        _spot("pdh_display", "The PDH shows the voltage")]}
SEE_CAN = {"view": "can", "wires": "can", "lights": ["SPARK MAX", "SPARK Flex", "REV PDH"], "focus": [_spot("rio_can", "One end: the roboRIO, 120 ohms inside"),
                                                    _spot("pdh_can", "CAN at the PDH"),
                                                    _spot("pdh_term", "The other end: TERM ON")]}
SEE_FAULT = {"view": "controllers", "lights": ["SPARK MAX", "SPARK Flex"], "focus": [_spot("sparkmax", "SPARK MAX: its light blinks on a fault"),
                                              _spot("sparkflex", "SPARK Flex: the same light")]}
SEE_RADIO = {"view": "radio", "lights": ["VH-109 radio"], "focus": [_spot("radio", "The radio: PWR and SYS lights"),
                                        _spot("radio_power", "Its power: tight")]}
# A Luma P2 on its LumaSwitch 2: the switch's fifth port (no PoE) goes to the radio.
SEE_CAMERA_POWER = {"view": "radio", "lights": ["Luma P2", "LumaSwitch 2"],
                    "focus": [_spot("radio", "The radio: Ethernet from the LumaSwitch 2's radio port")]}
SEE_RIO_LINK = {"view": "rio", "lights": ["roboRIO"], "focus": [_spot("rio_ethernet", "Ethernet to the radio's RIO port"),
                                         _spot("rio_leds", "Its power and status lights")]}
SEE_RIO_LEDS = {"view": "rio", "lights": ["roboRIO"], "focus": [_spot("rio_leds", "Its Comm light: blinking red is an E-stop")]}
NETCHECK = {"type": "netcheck"}
# Decision 765: a check that asks for a wiggle of the plugs runs the Wiring tab's Wiggle test. It steps along
# the CAN cable, then each controller's power leads, then the main power, and watches every controller for a
# drop-out, a restart and a low supply: more than a person watching the Live view can.
WIGGLE_HOW = ("Run the Wiring tab's Wiggle test. It walks you a cable and a power lead at a time while it watches "
              "every controller: the step where one drops out or restarts is the bad spot.")
WIGGLE_TEST = {"type": "tab", "tab": "wiring", "panel": "w-wiggle", "name": "Wiggle test",
               "why": "it walks the cables and the power leads with you and marks the step where a controller drops out or restarts"}
# Decision 679: how long before a walk starts a network check may have run and still answer its checks. It
# reads one moment: a robot that answered an hour ago says nothing about one that won't connect now.
NET_FRESH_S = 900.0
SEE_FEED = {"view": "controllers", "lights": ["SPARK MAX", "SPARK Flex", "REV PDH"], "focus": [_spot("sparkmax", "Its V+ and V- leads"), _spot("sparkflex", "Its V+ and V- leads"),
                                             _spot("pdh", "Its PDH port and breaker (Wiring tab: which port)")]}


SYMPTOMS = [
    {
        "id": "pod_wrong_direction",
        "title": "A wheel points the wrong way",
        "looks_like": "While driving, one or more wheels point a different direction from the "
                      "others, sideways, or backwards.",
        "checks": [
            check("Were the absolute encoder offsets captured on this robot?",
                  "Open the Guide's Set the wheel offsets step and read each module's offset. Copied, duplicated "
                  "or round-number offsets are the most common cause of a misaimed wheel.",
                  DISABLED,
                  "The offsets do not describe these modules.",
                  "Robot disabled: set every wheel straight ahead with a straight-edge, every bevel gear facing "
                  "the robot's LEFT. Capture offsets: the tool writes the numbers.",
                  {"type": "guide", "step": "offsets"},
                  {"lint": ["offsets_duplicate", "offsets_round"]}, tier=2, short="Offsets captured on this robot"),
            check("With every wheel set straight by hand, does each module read 0° within a degree in the "
                  "Live view?",
                  "Disable the robot, square each wheel to the frame, look at the four pods.",
                  DISABLED,
                  "A module reading far from 0° (often 90° or 180°) has a wrong offset.",
                  "Recapture offsets for that module. If it reads near 180° with its drive motor inverted, that is "
                  "the same mistake in disguise: see 'One wheel drives backwards'.",
                  {"type": "guide", "step": "offsets"}, handtest="straight", tier=2, short="Wheels straight read 0°"),
            check("Turning a module counter-clockwise by hand (seen from above), does its angle "
                  "go UP?",
                  "Open the Guide's Hand check and turn the module by hand. The tool records it with the motors in "
                  "coast.",
                  DISABLED,
                  "The absolute encoder counts backwards for that module.",
                  "Flip absoluteEncoderInverted in that module's JSON. On MAXSwerve, give every module the same "
                  "value. Deploy the code.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["abs_inversion_mixed"]}, tier=2, short="Angle counts up turned by hand"),
            check("In the hand check, did the steering motor's encoder move about the same number "
                  "of degrees as the absolute encoder?",
                  "Read 'motor degrees per module degree' in the hand check's result. It should be 1.00.",
                  DISABLED,
                  "If it is near -1, the steering motor inversion is wrong. If it is a different "
                  "positive number, the steering gear ratio in the config is wrong.",
                  "Fix the ratio or the angle inversion: MAXSwerve steering is 46.42:1 (angle gearRatio in "
                  "physicalproperties.json). Redeploy. Then repeat the hand check.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["angle_inversion_mixed"]}, tier=2, short="Steering motor turns x1.00"),
            _powered("steer", "Did that wheel's steering controller keep its power the whole time?", STEER_LOST, STEER_BACK, 2),
            check("Does the Steering test on blocks move the module you picked, and does it reach each target?",
                  "Open Tune drive train, Steering, pick FL only and run it on blocks. Watch which physical module "
                  "turns.",
                  BLOCKS,
                  "Another module turned (CAN IDs swapped between module files), or it ran away "
                  "(motor and encoder disagree on direction), or it barely moved.",
                  "If another module moved, swap the drive/angle IDs between the two module JSON files and deploy. If it ran "
                  "away, go back to this problem's two hand checks: its motor and encoder disagree. If it barely moved, see 'A module "
                  "won't steer'.",
                  {"type": "run", "test": "steer_step", "env": BLOCKS}, tier=2, short="Steering test moves that module"),
            check("After a few minutes of driving, does the motor encoder still agree with the "
                  "absolute encoder within 2°?",
                  "Open the Live view after driving: each module shows both encoders. Or run the Guide's Sensor "
                  "health step after driving.",
                  FIELD,
                  "The steering motor encoder has drifted from the truth since boot (a gear skip, "
                  "a bad boot read).",
                  "Turn on encoder auto-sync. See 'Lines up at "
                  "boot, worse later'.",
                  {"type": "troubleshoot", "symptom": "pod_drifts"},
                  {"monitor": ["motor_vs_absolute"], "lint": ["steer_feedback"]}, tier=3, short="Encoders agree after driving"),
        ],
    },
    {
        "id": "wheel_backwards",
        "title": "One wheel drives backwards or fights the others",
        "looks_like": "One wheel spins the opposite way to the rest, the robot scrubs or "
                      "shudders, or it pulls to one side.",
        "checks": [
            check("Do all four modules have the same drive inversion in their JSON files?",
                  "Open the Config tab and compare the four modules' drive inversion. Identical modules should be "
                  "identical here.",
                  DISABLED,
                  "One module's drive was inverted to hide an offset that is 180° out.",
                  "Set inverted.drive in that module's file to match the rest. Recapture its offset with its bevel gear "
                  "facing LEFT like the others. Deploy the code.",
                  {"type": "guide", "step": "offsets"},
                  {"lint": ["drive_inversion_mixed"]}, tier=1, short="Same drive inversion, all four"),
            check("On blocks, with all wheels pointed forward and driving slowly forward, does the "
                  "TOP of every tire roll toward the front of the robot?",
                  "Open Tune drive train, Drive speed, run it on blocks and watch the tops of the tires. That is "
                  "the direction the robot would go.",
                  BLOCKS,
                  "That wheel would push the robot backwards.",
                  "Look at its module in the Live view: if it shows about 180° while the others show "
                  "0°, its offset is 180° out (recapture it). If it shows 0° like the others, its "
                  "drive motor inversion is wrong: flip inverted.drive in that module's JSON. Deploy the code.",
                  {"type": "run", "test": "drive_step", "env": BLOCKS}, tier=2, short="Every tire rolls forward"),
            check("Driving slowly on the floor, does the Live view show every wheel's measured speed with the same sign as its "
                  "setpoint?",
                  "Open the Live view and drive slowly on the floor. The speed arrows should point the same way as "
                  "the setpoint arrows.",
                  FIELD,
                  "That wheel is being dragged backward by the other three: it points 180° from where the code thinks, or its "
                  "drive motor is inverted. On blocks this always reads fine: a brushless motor's encoder counts with its motor.",
                  "On blocks, watch its tire (the check before this one). If it rolls backward, flip inverted.drive in its "
                  "module file. If it rolls forward, capture its offset again. Deploy the code.",
                  None, {"monitor": ["drive_backwards"]}, tier=2, short="Speed sign matches the command"),
        ],
    },
    {
        "id": "robot_wrong_direction",
        "title": "Goes the wrong way for the stick",
        "looks_like": "Forward on the stick drives toward the driver station, left goes right, or it turns the "
                      "opposite way to the stick.",
        "checks": [
            check("Is the forward stick negated where it enters the drive command?",
                  "Find the drive command in the code and read how it takes the forward stick. An Xbox "
                  "stick pushed forward reads -1, so the command needs -getLeftY().", LAPTOP,
                  "The missing minus sign drives the robot backwards.",
                  "Negate getLeftY() where it enters the drive command. Deploy the code.", None,
                  tier=1, short="Forward stick negated"),
            check("Are the sideways and turning sticks negated where they enter the drive command?",
                  "Read how the drive command takes the sideways and turning sticks. An Xbox stick pushed left "
                  "reads -1, and robot left is +y: it needs -getLeftX() and -getRightX().", LAPTOP,
                  "Left and right, or the turning direction, are reversed by a missing minus sign.",
                  "Negate getLeftX() and getRightX() where they enter the drive command. Deploy the code.", None,
                  tier=1, short="Side and turn sticks negated"),
            check("Do all four modules have the same drive inversion in their files?",
                  "Open the Config tab and compare the four modules' drive inversion. Identical modules "
                  "should be identical here.", DISABLED,
                  "One module's drive was inverted to hide an offset 180° out.",
                  "Set inverted.drive in that module's file to match the rest. Capture its offset again, bevel gear "
                  "LEFT. Deploy the code.", {"type": "guide", "step": "offsets"}, {"lint": ["drive_inversion_mixed"]},
                  tier=1, short="Same drive inversion, all four"),
            check("Does every module file's location match its name?",
                  "Open the Config tab and read each module's location. It is +front toward the robot's "
                  "front and +left toward its left.", DISABLED,
                  "A corner's location has a sign swapped: turns go the wrong way.",
                  "Fix the signs in that module file's location. Deploy the code.", None, {"lint": ["location_sign"]},
                  tier=1, short="Locations match their names"),
            check("Rolling each wheel forward by hand (its top toward the front), does its drive "
                  "distance count up?",
                  "Set every wheel straight, bevel gears LEFT, robot disabled and motors coasting. Roll "
                  "each wheel forward by hand and watch its drive distance.", DISABLED,
                  "Counting down: that drive motor's inversion is wrong. All four down: every one is. "
                  "Another corner moves: CAN IDs are swapped between two module files.",
                  "If another corner counts, see 'Drives sideways when pushed forward'. If a wheel counts down, flip "
                  "inverted.drive in its module file. Deploy the code.",
                  {"type": "guide", "step": "hand"}, handtest="wheel",
                  tier=2, short="Wheels count up rolled forward",
                  figure={"src": "img/ts/hand-check.svg", "alt": "A wheel rolled by hand, top toward the front, its drive distance counting up; counting down means flip its drive inversion."}),
            check("With every wheel set straight, bevel gears to the LEFT, does each module read 0°?",
                  "Set the wheels straight with a straight-edge along each side, robot disabled. Then "
                  "read each module's angle.", DISABLED,
                  "Every module near 180°: the offsets were captured with the bevel gears to the right, "
                  "so the robot drives backwards.",
                  "Capture all four offsets again, bevel gears LEFT.", {"type": "guide", "step": "offsets"},
                  handtest="straight", tier=2, short="Wheels straight read 0°"),
            check("Turning the robot counter-clockwise by hand, does the heading go UP?",
                  "Robot disabled, on the floor: push it round by hand and watch the heading in the Live "
                  "view.", DISABLED,
                  "The gyro is inverted: field-relative directions swing round the wrong way.",
                  "Flip invertedIMU in swervedrive.json (gyroInvert on 2027 code). Deploy the code.", {"type": "troubleshoot", "symptom": "gyro"},
                  tier=2, short="Heading goes up turned by hand"),
            check("Have the wheel and offset checks passed ('A wheel points the wrong way', 'One "
                  "wheel drives backwards')?",
                  "Walk those two problems first, if they have not been walked. Each module has to be right on its "
                  "own before the chassis can be.",
                  BLOCKS,
                  "A module-level problem is showing up as a chassis-level one.",
                  "Work through those two first.",
                  {"type": "troubleshoot", "symptom": "wheel_backwards"}, tier=2, short="Wheel and offset checks pass"),
            check("Pushing the left stick FORWARD, does the robot drive away from you AND does the "
                  "Live view's pose x go UP?",
                  "Set the Driver Station to a Blue station (Team Station): on Red, away from you is x going down. "
                  "Drive slowly on the floor, field-relative, with the robot facing away from the driver "
                  "station. Watch both the robot and the Pose readout.",
                  FIELD,
                  "Robot goes backwards with x going down: the code asks for -x - the stick is "
                  "not negated (an Xbox stick pushed forward reads -1). Robot goes forward but x "
                  "goes DOWN: every module is 180° out (or every drive motor inverted), so "
                  "odometry runs backwards even though teleop looks fine.",
                  "If the stick is backwards, negate getLeftY() (and getLeftX(), getRightX()) where they enter the "
                  "drive command. If all modules are flipped, recapture all offsets with bevels LEFT and make every "
                  "drive inversion the same. Deploy the code. Get this right before autos and heading control: both depend on it.",
                  None, tier=3, short="Stick forward drives away"),
            check("Pushing the right stick LEFT, does the robot turn counter-clockwise (seen from "
                  "above) AND does the heading go UP?",
                  "Push the stick slowly, with the robot on the floor. Watch the heading in the Live view.",
                  FIELD,
                  "Turns the wrong way: the rotation stick needs negating. Turns right way but "
                  "heading goes down: the gyro is inverted.",
                  "Negate getRightX() in the drive command, or flip invertedIMU in "
                  "swervedrive.json. Deploy the code. Run the spin test to confirm.",
                  {"type": "run", "test": "spin", "env": FIELD}, tier=3, short="Stick left turns CCW"),
            check("Does the spin test show gyro, wheels and command agreeing?",
                  "Open Tune drive train, Spin, and run it on the floor. Read what its result says about the "
                  "gyro, the wheels and the command.", FIELD,
                  "Something above is still wrong, or the gyro's scale is off.",
                  "Work back up this list.", {"type": "run", "test": "spin", "env": FIELD},
                  tier=3, short="Spin test agrees"),
        ],
    },
    {
        "id": "drives_sideways",
        "title": "Drives sideways when pushed forward",
        "looks_like": "Forward on the stick goes diagonally or sideways, or a spin in place sweeps "
                      "round in an arc: a corner is wired, numbered or placed where the code "
                      "thinks another one is.",
        "checks": [
            check("Does every module file's location match its name (+front toward the robot's "
                  "front, +left toward its left)?",
                  "Open the Config tab and read each module's location. Front-left is +front +left, front-right "
                  "+front -left, back-left -front +left, back-right -front -left.",
                  DISABLED,
                  "A corner's location has a sign swapped, so the robot's turning sends it the "
                  "wrong speed and direction.",
                  "Fix the signs in that module file's location. Deploy the code.",
                  None, {"lint": ["location_sign"]}, tier=1, short="Locations match their names"),
            check("Are the locations in inches, each about half the axle-to-axle distance?",
                  "Read each module's location in the Config tab against a tape measure. YAGSL's module files take "
                  "inches: meters typed in (0.3 for 12 in) make a robot an inch across, and every turn becomes a "
                  "lurch.",
                  DISABLED,
                  "The locations are in the wrong units, or measured from the frame rail rather "
                  "than the wheel's axle.",
                  "Measure axle center to axle center, front to back and side to side. Halve each. Put the halves, in inches, "
                  "in each module file's location, keeping its sign. Deploy the code.",
                  None, {"lint": ["location_units"]}, tier=1, short="Locations in inches"),
            check("Rolling one wheel at a time by hand, does only that corner's Speed move in the Live "
                  "view?",
                  "Roll one wheel at a time by hand, the others still, robot disabled and motors coasting. Rolling "
                  "all four together, as the hand check does, can't show a swap.",
                  DISABLED,
                  "Another corner's number moved: that corner's drive SPARK has the CAN ID the "
                  "other module's file names (IDs swapped between two files).",
                  "Swap the drive IDs between the two module files, or set the SPARKs' IDs with the "
                  "REV Hardware Client to match their labels. Redeploy. Then roll the wheels again.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["can_duplicate"]}, handtest="wheel", tier=2, short="One wheel rolled, one moves"),
            check("Turning one module at a time by hand, does only that corner's angle change?",
                  "Turn one module at a time by hand, robot disabled, and watch the angles. The absolute encoder "
                  "plugs into the steering SPARK's data port, so it reports under that SPARK's CAN ID: a swapped "
                  "steering ID moves another corner's angle.",
                  DISABLED,
                  "That corner's steering SPARK (and the encoder on it) has the ID another "
                  "module's file names.",
                  "Swap the angle IDs between the two module files, or renumber the SPARKs in the "
                  "REV Hardware Client. Deploy the code. Then capture the offsets again: they belong to the "
                  "encoders, and those just moved files.",
                  {"type": "guide", "step": "hand"}, handtest="steer", tier=2, short="One module turned, one moves"),
            check("Does the spin test turn the robot in place, without sliding off?",
                  "Open Tune drive train, Spin, and run it on the floor. Watch whether the robot stays on its spot.",
                  FIELD,
                  "Something above is still wrong, or a corner is weaker than the rest.",
                  "Work back up this list; then 'Turns or curves when it shouldn't'.",
                  {"type": "run", "test": "spin", "env": FIELD}, tier=3, short="Spins in place on the floor"),
        ],
    },
    {
        "id": "field_relative_wrong",
        "title": "Field-relative forward is off",
        "looks_like": "Forward is not away from the driver station, it drifts further off as the robot turns, "
                      "or it points at the driver station after an auto on the red alliance.",
        "checks": [
            check("Was the robot facing straight away from the driver station when the heading "
                  "was zeroed?",
                  "Recall which way the robot faced when it booted, or when the zero-gyro button was last pressed, "
                  "where the code has one. Field-relative uses the heading at that moment as forward.",
                  DISABLED,
                  "Forward is wherever the robot faced when the heading was zeroed.",
                  "Face the robot away from the driver station and press the zero-gyro button "
                  "(Peashooter: Y).", None, tier=1, short="Zeroed facing away"),
            _code_kept_running(),
            _gyro_powered(),
            check("Turning the robot counter-clockwise by hand, does the heading go UP?",
                  "Robot disabled, on the floor: push it round by hand and watch the heading.",
                  DISABLED,
                  "Goes DOWN: the gyro is inverted, so field-relative rotates the wrong way as the "
                  "robot turns. Doesn't change at all: the gyro isn't reporting, so 'forward' "
                  "turns with the robot and anything that holds a heading turns without stopping.",
                  "If down, flip invertedIMU in swervedrive.json (2027: gyroInvert). If unchanged, check the "
                  "gyro's connection (Black team's navX: its SPI on the roboRIO's MXP port, and its lights) and "
                  "that swervedrive.json names the right gyro. Deploy the code after a change to that file.",
                  {"type": "tab", "tab": "live", "why": "its Gyro check reads UP or DOWN as you turn it"}, tier=2, short="Heading goes up turned by hand"),
            check("Sitting still for a minute, does the heading stay within 0.5°?",
                  "Run the Guide's Sensor health step with the robot sitting still, or watch the heading in the "
                  "Live view for a minute.",
                  DISABLED,
                  "The gyro is drifting.",
                  "Keep the robot completely still for the first few seconds after power-on while "
                  "the navX calibrates. Check it is mounted solidly.",
                  {"type": "run", "test": "capture", "env": "ANY", "args": {"duration_s": 30}}, tier=2, short="Heading steady for a minute"),
            check("After an auto has set the robot's position on the red alliance, does stick forward "
                  "still drive away from the driver?",
                  "After an auto on red, push the stick forward and watch which way the robot drives. Peashooter "
                  "flips its PathPlanner paths for red and resets odometry from them, but its teleop drive doesn't "
                  "flip: forward then points at the red driver station. Black team has no auto yet, so forward is "
                  "the way it booted.", FIELD,
                  "Teleop field-relative driving uses the blue alliance's field while the pose came from "
                  "a red auto.",
                  "When DriverStation.getAlliance() is red, negate the driver's x and y in the drive "
                  "command (a 180° turn of the stick). Deploy the code.", None,
                  tier=3, short="Red alliance forward is away"),
            check("Does the spin test show gyro, wheels and command agreeing?",
                  "Open Tune drive train, Spin, and run it on the floor. Read what its result says about the gyro, "
                  "the wheels and the command.",
                  FIELD,
                  "Module locations in the config do not match the robot, or the gyro scale is "
                  "off.",
                  "Measure axle center to axle center and fix the module location values.",
                  {"type": "run", "test": "spin", "env": FIELD}, tier=3, short="Spin test agrees"),
        ],
    },
    {
        "id": "sim_ok_robot_wrong",
        "title": "Right in the simulator, wrong on the robot",
        "looks_like": "Every test passes in the simulator, but the real robot points, drives or "
                      "turns wrong.",
        "note": "The simulator never reads a CAN ID, an inversion, an encoder offset or how the gyro is "
                "mounted. Only the real robot answers these checks.",
        "checks": [
            check("Does every SPARK the code creates answer, with no faults?",
                  "Open the Live view, or the session's controllers step, and look for a SPARK that is missing or "
                  "shows a fault. A SPARK on the wrong ID, or two on the same one, shows up here first.",
                  DISABLED,
                  "A SPARK is missing, duplicated or faulted on the CAN bus.",
                  "See 'A motor does nothing': its CAN ID in the REV Hardware Client, the CAN "
                  "wiring, its status light.",
                  {"type": "troubleshoot", "symptom": "motor_dead"},
                  {"monitor": ["faults"], "lint": ["can_duplicate"]}, tier=2, short="Every SPARK answers, no faults"),
            check("Does each corner's hand check move only that corner's numbers?",
                  "Roll one wheel, turn one module: only its own row should change.",
                  DISABLED,
                  "CAN IDs are swapped between module files.",
                  "See 'Drives sideways when pushed forward'.",
                  {"type": "troubleshoot", "symptom": "drives_sideways"}, handtest="both", tier=2, short="Each corner moves alone"),
            check("Do the hand checks pass: wheels, steering and gyro all count the right way?",
                  "Run the Guide's hand checks, with the motors coasting.",
                  DISABLED,
                  "An inversion the simulator can't see.",
                  "Flip the setting the hand check names, for that module only. Deploy the code.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["drive_inversion_mixed", "abs_inversion_mixed", "angle_inversion_mixed"]}, tier=2, short="Hand checks count right"),
            check("Were the offsets captured on this robot?",
                  "Open the Guide's Set the wheel offsets step and read each module's offset. Copied, duplicated "
                  "or round-number offsets come from a template, not these modules.",
                  DISABLED,
                  "The offsets describe some other set of modules.",
                  "Capture them: wheels straight against a straight-edge, bevel gears to the LEFT.",
                  {"type": "guide", "step": "offsets"},
                  {"lint": ["offsets_duplicate", "offsets_round"]}, tier=2, short="Offsets captured on this robot"),
            check("On blocks, does the top of every tire roll toward the front when driving forward?",
                  "Open Tune drive train, Drive speed, run it on blocks and watch the tops of the tires.",
                  BLOCKS,
                  "A drive inversion is wrong on that module.",
                  "See 'One wheel drives backwards'.",
                  {"type": "run", "test": "drive_step", "env": BLOCKS}, tier=2, short="Every tire rolls forward"),
        ],
    },
    {
        "id": "pod_oscillates",
        "title": "A module shakes, buzzes or twitches",
        "looks_like": "A wheel wobbles back and forth around its angle, twitches with the sticks centered, or a "
                      "drive motor buzzes or whines while holding speed.",
        "checks": [
            check("Is the steering ramp near the 0.25 s our robots run?",
                  "Open the Config tab and read the steering ramp rate. Under 0.25 s our robots' steering "
                  "jittered; over it the ramp adds lag, and lag plus kP is how oscillation starts.",
                  DISABLED,
                  "The steering ramp is off the 0.25 s that steadied our robots.",
                  "Set the steering Ramp to 0.25 s live, run the Steering test, compare.",
                  {"type": "tune", "loop": "steer"},
                  {"lint": ["steer_ramp", "steer_ramp_low"]}, tier=1, short="Steering ramp near 0.25 s"),
            check("Is the drive kP gentle (under about 0.3) with kD at 0?",
                  "Open the Config tab and read the drive kP and kD. Too much drive kP, or any drive kD, is almost "
                  "always what makes a drive buzz.",
                  DISABLED,
                  "The measured speed is a little late and a little noisy; big gains turn every "
                  "flicker into a voltage kick.",
                  "Measure the feedforward, then tune drive kP down from there.",
                  {"type": "tune", "loop": "drive"},
                  {"lint": ["drive_p_hot"]}, tier=1, short="Drive kP gentle, kD 0"),
            check("Is steering kD modest (not more than about kP x 10)?", "Open the Config tab and read "
                                                                          "the steering kP and kD.", DISABLED,
                  "Too much kD amplifies encoder noise into motion.",
                  "Halve steering kD and rerun the Steering test.", {"type": "tune", "loop": "steer"}, tier=1, short="Steering kD modest"),
            check("Turning the module counter-clockwise by hand, do its absolute encoder AND its "
                  "steering motor both count up?",
                  "Run the Guide's hand check, with the motors coasting. When the two disagree it is worst on slow "
                  "turns: the modules fight or grind instead of settling.",
                  DISABLED,
                  "The steering motor and the absolute encoder disagree on direction, so the loop "
                  "pushes the wrong way: the module slams back and forth or runs away.",
                  "Flip the setting the hand check names, for that module. "
                  "On MAXSwerve, set both the same on every module (Black team: absoluteEncoderInverted "
                  "true, inverted.angle false). Deploy the code.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["abs_inversion_mixed", "angle_inversion_mixed"]}, tier=2, short="Encoder and motor agree"),
            check("With the robot disabled, does the module wiggle freely by less than a degree?",
                  "Grab the wheel and rock it. Free play here becomes oscillation under a stiff "
                  "loop.",
                  DISABLED,
                  "Backlash or something loose: set screw, pinion, bearing, module bolts.",
                  "Fix the mechanism; then retune, since the gains were fighting the slop.",
                  None, tier=2, short="Module play under 1°"),
            check("Is the absolute encoder quiet at rest (no read issues, under 0.3° noise)?",
                  "Run the Guide's Sensor health step with the robot sitting still.",
                  DISABLED,
                  "A noisy or flickering sensor feeds noise straight into the loop.",
                  "Robot off: reseat the encoder cable and check the magnet.",
                  {"type": "run", "test": "capture", "env": "ANY", "args": {"duration_s": 3}},
                  {"monitor": ["absolute_read_issue"]}, tier=2, short="Absolute encoder quiet"),
            check("With sticks centered, do the setpoints in the Live view stay still?",
                  "Open the Live view, enabled on blocks, and let go of the sticks. Stick drift below the "
                  "deadband should command nothing.", BLOCKS,
                  "The sticks are drifting through the deadband.",
                  "Raise the deadband (0.08-0.1) in the code, or replace the joystick. Deploy the code if you changed it.", None, tier=2, short="Setpoints still, sticks centered"),
            check("Does the Steering test show under 10% overshoot and no ringing?",
                  "Open Tune drive train, Steering, and run it on blocks, then on the floor.",
                  BLOCKS,
                  "Steering gains are too aggressive for this module.",
                  "Follow the tuner's advice: add kD (about kP x 5 on a SPARK), or lower kP.",
                  {"type": "run", "test": "steer_step", "env": BLOCKS},
                  {"monitor": ["steer_oscillation"]}, tier=3, short="Steering test settles"),
        ],
    },
    {
        "id": "pod_slow",
        "title": "Steering is slow to line up",
        "looks_like": "Wheels take a visible moment to point where the stick says, the robot "
                      "skids on direction changes, or one module lags the others.",
        "checks": [
            check("Is the steering ramp rate no more than the 0.25 s our robots run?", "Open the Config "
                                                                                       "tab and read the steering "
                                                                                       "ramp rate.", DISABLED,
                  "Every steering correction is slew-limited more than it needs.",
                  "Set it to 0.25 s. Lower lines up faster if the wheels stay steady: try it live.",
                  {"type": "tune", "loop": "steer"}, {"lint": ["steer_ramp"]}, tier=1, short="Steering ramp at most 0.25 s"),
            check("Is the steering current limit 15 A or more?", "Open the Config tab and read its check. "
                                                                 "It names a steering current limit under that.", DISABLED,
                  "Below about 15 A the steering motor runs out of push on carpet: the wheel turns, slowly.",
                  "Raise the steering current limit " + LIMIT_AT + ", up to the team's limit for the motor. Deploy the code.", None,
                  {"lint": ["steer_current"]}, tier=1, short="Steering limit 15 A or more"),
            check("Does the Steering test show both directions equally fast?",
                  "Run the Steering test on blocks and read its result. The tuner reports direction "
                  "asymmetry.", BLOCKS,
                  "Gains are symmetric, so asymmetry is mechanical: rubbing, a tight bearing, a "
                  "wire dragging.",
                  "Turn the module by hand in coast, both ways, and compare with the others.",
                  {"type": "run", "test": "steer_step", "env": BLOCKS}, tier=2, short="Steers as fast both ways"),
            check("Does the Steering test ON THE FLOOR meet the rise-time target (under 120 ms)?",
                  "Open Tune drive train, Steering, and run it on the floor. The robot does not drive: its wheels "
                  "turn in place.",
                  FIELD,
                  "Steering kP is soft for carpet, or the current limit is the ceiling.",
                  "Follow the tuner: it says whether kP or the current limit is the lever.",
                  {"type": "run", "test": "steer_step", "env": FIELD},
                  {"lint": ["steer_p_soft"]}, tier=3, short="Rise time met on carpet"),
        ],
        # Not a check: its yes would have to mean "a fault", so it is said up front instead.
        "note": "Only at a crawl? Below about 1% of top speed YAGSL deliberately holds each wheel's "
                "last angle so the wheels don't jitter around a stick at rest. That is intended, "
                "not a fault; if it bothers the drivers, the stick deadband is the place to look.",
    },
    {
        "id": "pod_not_moving",
        "title": "A module won't steer at all",
        "looks_like": "One wheel never changes direction, or drifts freely.",
        "checks": [
            # Decision 270 (12-07: a cut cable to the module on CAN 1 and 2).
            check("Are all of that module's motor controllers on the CAN bus?",
                  "Open the Wiring tab, or the Robot Health list on the dashboard. Both of that module's "
                  "controllers should be heard.",
                  DISABLED,
                  "The whole module went off the bus together: a cable to it is cut, crushed or unplugged.",
                  "Robot off: follow the cable run to that module for a cut or pinched wire, and reseat each controller's "
                  "power and CAN plugs. Power up and look at both controllers' LEDs: both dark means no power reaches them.",
                  {"type": "tab", "tab": "wiring", "why": "it shows every controller the robot hears, along the chain"},
                  {"monitor": ["module_off_can"]}, tier=1,
                  short="Module's controllers on the bus"),
            check("Does the Driver Station or the Live view show no faults on that module?",
                  "Open the Live view and read that module's line. It lists SPARK faults per module.",
                  DISABLED,
                  "A CAN, sensor or motor-type fault on that controller.",
                  "Check its CAN wiring and ID with the REV Hardware Client; a motor-type fault "
                  "means it is set to brushed or the wrong motor.",
                  None, {"monitor": ["faults"]}, diagram=SEE_FAULT, tier=2, short="No faults on that module"),
            check("Turning it by hand, does its angle change in the Live view?",
                  "Turn the module by hand, robot disabled, and watch its angle in the Live view.", DISABLED,
                  "The absolute encoder is not reporting.",
                  "Robot off: reseat the encoder cable at the SPARK's data port.",
                  {"type": "guide", "step": "hand"}, {"monitor": ["absolute_read_issue"]}, tier=2, short="Angle changes turned by hand",
                  figure={"src": "img/ts/throughbore-cable.svg", "alt": "The Through Bore encoder's cable seated fully at the SPARK MAX's adapter, beside one half-seated."}),
            check("Is the steering motor's breaker or PDH channel fine, and does the motor make a "
                  "sound when the Steering test runs?",
                  "Run the Steering test on blocks with only that module.", BLOCKS,
                  "No power to the motor, or the motor is not turning the gears.",
                  "Check the breaker/fuse and the pinion set screw.",
                  {"type": "run", "test": "steer_step", "env": BLOCKS}, diagram=SEE_FEED, tier=2, short="Steering motor powered, turning"),
        ],
    },
    {
        "id": "wont_drive_straight",
        "title": "Turns or curves when it shouldn't",
        "looks_like": "On a straight command it curves, crabs or turns; with the turning stick let go it turns "
                      "by itself; or it starts spinning and won't stop, especially in auto.",
        "checks": [
            check("Let go, does the turning stick read 0 on the Driver Station's USB tab (Gamepad tab in 2027)?",
                  "Watch its axis with nobody touching it.", LAPTOP,
                  "The stick drifts, and the code turns the robot by that much.",
                  "Add a deadband of 0.08 to 0.1 on that axis in the code, or swap in a new controller. "
                  "Deploy the code if you changed it.",
                  {"type": "tab", "tab": "controllers", "why": "hands off, it measures how far each stick rests from center"},
                  tier=1, short="Turning stick reads 0"),
            check("Is the turning stick given a deadband where it enters the drive command?",
                  "Find the drive command in the code and look for MathUtil.applyDeadband on getRightX().", LAPTOP,
                  "Any drift at all turns the robot.", "Add a deadband (0.08 to 0.1), then square it, "
                  "keeping its sign. Deploy the code.", None, tier=1, short="Turning stick has a deadband"),
            check("With every wheel set straight, bevel gears to the LEFT, does each module read 0° "
                  "within a degree?",
                  "Set the wheels straight with a straight-edge along each side, robot disabled. Then "
                  "read each module's angle.", DISABLED,
                  "A module's offset is off (180° out is the worst): it pushes the robot round.",
                  "Capture that module's offset again. Deploy the code.", {"type": "guide", "step": "offsets"},
                  {"lint": ["offsets_duplicate", "offsets_round"]}, handtest="straight",
                  tier=2, short="Wheels straight read 0°"),
            check("Turning the robot counter-clockwise by hand, does the heading go UP?",
                  "Robot disabled, on the floor: push it round by hand and watch the heading.", DISABLED,
                  "The gyro is inverted: anything that holds a heading turns the wrong way and never "
                  "stops.",
                  "Flip invertedIMU in swervedrive.json (gyroInvert on 2027 code). Deploy the code.", {"type": "troubleshoot", "symptom": "gyro"},
                  tier=2, short="Heading goes up turned by hand"),
            check("In auto or with heading lock on, does it hold its heading without spinning out?",
                  "Run an auto, or drive with heading lock on, and watch whether it spins. Fine in plain teleop but "
                  "spinning when something controls heading is positive feedback on heading.",
                  FIELD,
                  "Heading control is pushing the wrong way: an inverted gyro, or every module "
                  "180° out. With every module 180° out, teleop looks fine, but commanded rotation goes the other way while "
                  "the gyro measures the truth.",
                  "Run 'Goes the wrong way for the stick' to find which, then the spin test to "
                  "confirm.",
                  {"type": "troubleshoot", "symptom": "robot_wrong_direction"}, tier=3, short="Holds heading under control"),
            check("Does the Steering test on the floor show small-step error under 0.75°?",
                  "Run the Steering test on the floor and read its small-step error. Carpet holds a soft "
                  "steering loop a few degrees short.", FIELD,
                  "Wheels settle a little off their target angle.",
                  "Raise steering kP following the tuner.",
                  {"type": "run", "test": "steer_step", "env": FIELD}, tier=3, short="Small steering steps settle"),
            check("Do all four modules hold the same speed in the Drive speed test (spread under 5%)?",
                  "Run the Drive speed test on the floor and read the spread between modules. One weak "
                  "corner pulls the robot round.", FIELD,
                  "A corner is weaker or slower.",
                  "Measure the per-module feedforward (the Feedforward test); a big difference is mechanical.",
                  {"type": "run", "test": "drive_step", "env": FIELD}, tier=3, short="All four drive the same speed"),
            check("Driving while it spins, does it keep going the way it's pushed?",
                  "On the floor, slowly: drive one way and turn at the same time.", FIELD,
                  "Steering lag skews the path as the robot turns.",
                  "See 'Its path bends when it spins while driving'.",
                  {"type": "troubleshoot", "symptom": "skew_when_rotating"},
                  tier=3, short="Holds its course while spinning"),
            check("Does the straight-line test hold heading within 1° with no correction?",
                  "Open Tune drive train, Straight, and run it on the floor. Tape-measure where it stops if there "
                  "are no AprilTags.",
                  FIELD,
                  "The drivetrain itself is not straight.",
                  "Work back up this list. Turn on heading correction only once the cause is "
                  "fixed - it hides problems rather than solving them.",
                  {"type": "run", "test": "straight", "env": FIELD}, tier=3, short="Straight test holds heading"),
        ],
    },
    {
        "id": "skew_when_rotating",
        "title": "Its path bends when it spins while driving",
        "looks_like": "Driving one way while spinning, the robot's path curves instead of going "
                      "straight.",
        "checks": [
            check("Is steering fast (Steering test rise under 120 ms)?",
                  "Run the Steering test on the floor and read its rise time. Slow steering lags the "
                  "rotating wheel directions.", FIELD,
                  "Steering lag skews the path.", "Tune steering first.",
                  {"type": "run", "test": "steer_step", "env": FIELD}, tier=3, short="Steering rise under 120 ms"),
            check("Have you tried YAGSL's angular velocity compensation?",
                  "Open Live gains, Chassis/AngVelCoeff. Drive straight while spinning and adjust it in 0.02 steps "
                  "until the path straightens. The expected range is -0.15 to 0.15.",
                  FIELD,
                  "Some skew remains from the loop's delay even when everything is tuned.",
                  "Find the coefficient live, then Save.",
                  {"type": "tune", "loop": "chassis"}, tier=3, short="Angular velocity compensation"),
        ],
    },
    {
        "id": "robot_slow",
        "title": "The robot is slow",
        "looks_like": "Full stick does not reach the speed it should, or it feels sluggish.",
        "checks": [
            check("Is the battery at 12.5 V or more at rest?", "Open the Live view and read the battery's "
                                                               "voltage with the robot disabled.", DISABLED,
                  "A tired battery.", "Swap it.", None, diagram=SEE_POWER, tier=1, short="Battery 12.5 V at rest"),
            check("Is the max speed handed to YAGSL close to the module's real top speed: no more than 30% over "
                  "it, and not under 60% of it?",
                  "Open the Config tab and read its check. It compares the two.", DISABLED,
                  "The code's speed scaling does not match the hardware.",
                  "Fix the createSwerveDrive max speed.", None,
                  {"lint": ["max_speed_unreal", "max_speed_low"]}, tier=1, short="Max speed is the real top speed"),
            check("Do the drive current limit and the drive ramp let it accelerate: no 'leaves acceleration on the "
                  "table' line and no drive ramp line in the Config tab's check?",
                  "Open the Config tab and read its check. It compares the limit with where the wheels "
                  "would slip, and names a long ramp.", DISABLED,
                  "A low current limit or a long ramp holds back every start, which feels like a slow robot.",
                  "Raise the drive limit toward where the wheels slip (the slip test measures it) and shorten the ramp: "
                  "the check's line gives each number.", None,
                  {"lint": ["drive_current_low", "drive_ramp"]}, tier=1, short="Limit and ramp let it launch"),
            check("On blocks, does every module need about the same voltage to start turning?",
                  "Run the Feedforward test on blocks. It compares kS per module.", BLOCKS,
                  "One module is binding.",
                  "Spin it by hand against the others. Fix the drag.",
                  {"type": "run", "test": "drive_ff", "env": BLOCKS}, tier=2, short="Same voltage to start, all four"),
            check("Does the measured kV match the motor physics (within 15%)?",
                  "Run the Feedforward test on the floor; the report compares kV with the theoretical value.",
                  FIELD,
                  "The configured gear ratio or wheel size is not what is on the robot.",
                  "Count the pinion and spur teeth (MAXSwerve base kit, 22T spur: 12T = 5.50, 13T = 5.08, 14T = 4.71; "
                  "Gear Ratio Upgrade Kit: 14T/21T = 4.50, 14T/20T = 4.29, 15T/20T = 4.00, 16T/20T = 3.75, 16T/19T = 3.56) and "
                  "measure the wheel's diameter with calipers. Put the ratio and the diameter, in inches, in "
                  "physicalproperties.json. Deploy the code. Then run the Feedforward test on the floor again.",
                  {"type": "run", "test": "drive_ff", "env": FIELD}, tier=3, short="kV matches the motor"),
            check("At full stick on the floor, does every wheel reach the speed it is told?",
                  "Open the Live view and drive at full stick. Compare each wheel's speed arrow with its faint "
                  "setpoint arrow. A wheel that stays well short for a second is flagged.", FIELD,
                  "The feedforward is too small for this robot and the drive kP too weak to make up the rest, so the "
                  "wheels are given fewer volts than the speed needs. A low battery does the same.",
                  "Measure the feedforward on the floor, then tune drive speed.",
                  {"type": "run", "test": "drive_ff", "env": FIELD},
                  {"monitor": ["drive_lagging"], "lint": ["drive_p_tiny"]}, tier=3, short="Wheels reach the speed told"),
        ],
    },
    {
        "id": "wheel_slip",
        "title": "Wheels spin when accelerating",
        "looks_like": "Wheels break loose on hard acceleration, and autos end short.",
        "checks": [
            check("Is the tread in good shape: no bald or glazed patches, and still the diameter in the config?",
                  "Look at it, and measure its diameter with calipers against the Config tab's wheel diameter.", DISABLED,
                  "Worn tread grips less and changes the wheel diameter.", "Replace it.", None, tier=2, short="Tread in good shape"),
            check("Is the drive current limit at or below where the wheels really slip?",
                  "Run the Guide's 'Find where the wheels slip': it measures it with a bumper against a wall. "
                  "Until then the Config tab gives an estimate from the robot's weight.", FIELD,
                  "The motors can push harder than the carpet holds, so they spin the wheels.",
                  "Run the slip test and use the limit it recommends: 90% of the weakest corner.",
                  {"type": "run", "test": "slip", "env": FIELD},
                  {"lint": ["drive_current_over_traction"]}, tier=3, short="Current limit under slip"),
        ],
    },
    {
        "id": "auto_inaccurate",
        "title": "Autos end in the wrong place",
        "looks_like": "Paths run but finish off target, or drift through the path.",
        "checks": [
            check("Was the robot set down where the auto starts, facing the way PathPlanner shows?",
                  "Open the auto's first path in PathPlanner and read its start, and the robot's heading there. "
                  "Measure from the wall or a tape mark to the robot.", DISABLED,
                  "Reset Odom tells the robot it is at the start of the auto, wherever it stands. An inch or a "
                  "degree off there stays for the whole auto, and a degree is 2 inches after 10 feet.",
                  "Mark the start, or push the bumpers against something on the field, and set the robot down there "
                  "each time.", None, tier=1, short="Set down where the auto starts"),
            # Decision 567: the two faults behind this problem, told apart by the robot's own pose.
            check("In the newest log, did the robot think it ended each path near its end: none marked off its end? "
                  "(All near, yet it stood in the wrong place: yes.)",
                  "Read the list on this page. Each path of the last auto is there, with how far off its end the "
                  "robot's own position was: within 6 in and 5° is near.",
                  LAPTOP,
                  "The robot knew it was off, so it didn't follow the path: PathPlanner ends a path when its time is up, "
                  "wherever the robot is.",
                  "Measure the feedforward (the Feedforward test in Tune drive train). Start each auto on a fresh battery. Lower "
                  "the path's speed and acceleration limits in PathPlanner to what the robot can do. Deploy the code.", None,
                  {"log": "ends"}, tier=1, short="It followed the path"),
            check("Does the code mirror its paths for red, and only for red?",
                  "Open the Config tab, or read the seventh argument of AutoBuilder.configure in the drive code. "
                  "The sign of it being wrong: right on blue, wrong on red.", LAPTOP,
                  "Paths are drawn from the blue side. Not mirrored, a red robot drives the blue path from the "
                  "wrong end of the field.",
                  "Have it return true when DriverStation.getAlliance() is red, asked each time. Redeploy.", None,
                  {"lint": ["auto_never_mirrored", "auto_always_mirrored"]}, tier=1, short="Paths mirrored for red only"),
            check("Are the speeds PathPlanner reads and sends the robot's own?",
                  "Open the Config tab, or read the third and fourth arguments of AutoBuilder.configure: "
                  "getRobotVelocity and setChassisSpeeds on YAGSL. The sign of it being wrong: good while it faces "
                  "forward, off once it turns.", LAPTOP,
                  "Speeds in the field's directions match the robot's own only while it faces away from the blue "
                  "wall. Turned, it leaves the path.",
                  "Give PathPlanner robot-relative speeds, and drive its speeds as robot-relative. Redeploy.", None,
                  {"lint": ["auto_field_speeds", "auto_field_output"]}, tier=1, short="PathPlanner uses robot speeds"),
            check("Does PathPlanner's robot config match YAGSL's?", "Open the Config tab and read what it "
                                                                    "says about PathPlanner's robot config.", DISABLED,
                  "PathPlanner is planning for a different robot.",
                  "Fix the listed values in the PathPlanner app. Deploy the code.", None,
                  {"lint": ["pathplanner_mismatch", "pathplanner_defaults"]}, tier=1, short="PathPlanner matches YAGSL"),
            check("Is the drive current limit below the traction limit?", "Open the Config tab and read "
                                                                          "what it says about the drive current "
                                                                          "limit.", DISABLED,
                  "Slipping wheels lose distance odometry never sees.",
                  "Run the slip test (the Guide's 'Find where the wheels slip') and use the limit it recommends. Deploy the code.",
                  None, {"lint": ["drive_current_over_traction"]}, tier=1, short="Current limit under traction"),
            _powered("drive", "Did every drive controller keep its power during the auto?",
                     "The controller started again with its encoder at zero, so the robot thought it had jumped across the field and "
                     "drove the rest of the auto from there.",
                     "Robot off: tug that controller's power wires at both ends. " + PDH_SEAT + " Deploy a "
                     "Sloth Tune library from 2026-12-29 or later: it puts the place back by itself. Until then, let "
                     "the auto set its starting pose: the next enable then starts from the right place.", 1),
            _gyro_powered(),
            check("On Blue, does odometry go the right way: forward is pose x going up?",
                  "Set the Driver Station to a Blue station (Team Station). Push the stick forward and watch the robot's "
                  "pose: its x should go up. 'Goes the wrong way for the stick' walks this.", FIELD,
                  "Odometry runs backwards, so every path is mirrored.",
                  "See 'Goes the wrong way for the stick'.",
                  {"type": "troubleshoot", "symptom": "robot_wrong_direction"}, tier=3, short="Odometry runs the right way"),
            check("Does the straight-line test agree with a tape measure within 1%?",
                  "Run the Straight test, then enter the tape distance.", FIELD,
                  "The wheel diameter in the config is not the real one.",
                  "Apply the measured wheel scale.", {"type": "run", "test": "straight", "env": FIELD}, tier=3, short="Straight test matches the tape"),
            check("Has the Feedforward test been run on the floor, and its result saved?",
                  "Recall the last Feedforward test: on the floor, not on blocks, and saved. If nobody knows, the answer is No.", FIELD,
                  "PathPlanner's velocity requests are reached late or not at all.",
                  "Run the Feedforward test on the floor and save what it finds.", {"type": "run", "test": "drive_ff", "env": FIELD}, tier=3, short="Feedforward measured"),
        ],
    },
    # Decision 563: each cause read from PathPlannerLib 2026.1.2 or WPILib's groups, not from a robot.
    {
        "id": "auto_skips_step",
        "title": "The auto drives, but skips a step",
        "looks_like": "The path runs, but the robot doesn't shoot, pick up or raise its arm along the way, or it "
                      "starts to and stops part way.",
        "checks": [
            check("Does the robot code know every name the auto uses, before it builds the auto?",
                  "Open the Config tab and read its PathPlanner part. It lists each name that isn't registered, "
                  "and each one registered too late.", LAPTOP,
                  "PathPlanner looks a name up as it builds the auto. One it doesn't know yet becomes a step that "
                  "does nothing, with one warning as the code starts.",
                  "Register it with NamedCommands.registerCommand above the line that builds the auto or its "
                  "chooser. Match the name to PathPlanner's, capitals and spaces too. Redeploy.", None,
                  {"lint": ["pathplanner_names"]}, tier=1, short="The code knows every step's name"),
            check("In PathPlanner, does the group the step is in last long enough for it? (Not in one: yes.)",
                  "Open the auto and find the step. A race group ends when its first command to finish does; a "
                  "deadline group ends with the command at its top.", LAPTOP,
                  "The group ended first, and stopped the step part way.",
                  "Put the step in a sequential group to wait for it, or a parallel group to run beside the path "
                  "until both are done.", None, tier=1, short="Its group lasts long enough"),
            check("If the step is an event marker on a path, is it done before the path ends? (Not a marker: yes.)",
                  "Open the path: find its marker, and how much of the path is left after it.", LAPTOP,
                  "PathPlanner stops a marker's command when its path ends, so a slow one is cut off.",
                  "Move the marker earlier, or take the step off the path and put it in the auto, in a parallel "
                  "group with the path.", None, tier=1, short="Marker done before the path ends"),
            check("In the robot's newest log, does the step start, and run as long as it needs?",
                  "Read the steps it ran, listed on this page. Match log, at the right, draws them beside the "
                  "motors and errors.",
                  LAPTOP,
                  "Never there: the auto didn't reach it. There for an instant: its command says it is finished as "
                  "soon as it starts. There, but short: something stopped it.",
                  "For an instant one, give the command an end that waits for the job: until(...) with the sensor "
                  "or the speed it needs. Add a withTimeout(...) so it can't hang the auto. Deploy the code.", None,
                  {"log": "steps"}, tier=1, short="The log shows the step running"),
            check("In teleop, does the same command do its job from a button?",
                  "Bind it to a spare button, robot on blocks or clear all round, and press it once.", BLOCKS,
                  "The mechanism or its command is at fault, not the auto.",
                  "Fix the mechanism first: 'An arm, elevator or shooter doesn't get where it's told'.",
                  {"type": "troubleshoot", "symptom": "mechanism_off"}, tier=2, short="Same command works in teleop"),
        ],
    },
    {
        "id": "auto_first_run",
        "title": "The first auto after a boot fails or doesn't run; the second works",
        "looks_like": "Right after the robot is turned on, the first auto (a match, or Practice on the "
                      "Driver Station) doesn't run at all, stalls, lurches or goes the wrong way. Put the "
                      "robot back and run it again, and it works every time after.",
        "note": "Think about what happens only once after a boot: the auto chooser starts on its "
                "default, the code loads PathPlanner and reads its files, odometry starts from the code's "
                "pose and the gyro calibrates. Each check below is one of those.",
        "checks": [
            check("After this boot, is the auto the robot will run the one you picked?",
                  "Open the Checklist's Dry-test auto and read 'The right auto is selected'. It shows the robot's "
                  "own pick, not what the dashboard shows.", DISABLED,
                  "When the robot code restarts, its auto chooser starts again on its default pick, often "
                  "one that does nothing. A dashboard left open can still show the pick from before the "
                  "reboot, so the first run does the default; picking again makes every run after work.",
                  "After every reboot, pick the auto again on the dashboard and check the Checklist shows "
                  "it. Make the chooser's default the auto you run most, not an empty one.", None,
                  tier=1, short="Robot's own auto pick"),
            check("Was the Robot Code light green, and the robot left disabled about 10 s, before Practice?",
                  "Watch Robot Code on the Driver Station's left side. After a boot it turns green only once the "
                  "code has finished starting; the warmup and the gyro's calibration run just after.", DISABLED,
                  "Practice runs its countdown and auto on a timer, ready or not. A robot still starting "
                  "up when auto begins can miss all of it; by the second run it has long been ready.",
                  "After a boot, wait for a green Robot Code light and about 10 s more before pressing Enable "
                  "in Practice: an event gives it minutes on the field before auto.", None,
                  tier=1, short="Code ready before Practice"),
            check("Does the robot code build the auto at startup, not when auto starts?",
                  "Open the Config tab, or look at autonomousInit in the code. It should only schedule the "
                  "auto.", LAPTOP,
                  "Building an auto in autonomousInit reads its files and, the first time after a boot, "
                  "loads every PathPlanner class, so the robot loop stalls just as auto begins.",
                  "Build the auto once in the Robot constructor (AutoBuilder.buildAuto or an auto "
                  "chooser) and only schedule it in autonomousInit. Redeploy.", None,
                  {"lint": ["auto_built_late"]}, tier=1, short="Auto built at startup"),
            check("Does the robot code run PathPlanner's warmup at startup?",
                  "Look for FollowPathCommand.warmupCommand() in the Robot constructor.", LAPTOP,
                  "PathPlanner's docs: the first path command after a boot runs much slower than later "
                  "ones, while every class it uses loads.",
                  "Add CommandScheduler.getInstance().schedule(FollowPathCommand.warmupCommand()); to the Robot "
                  "constructor (and PathfindingCommand.warmupCommand() if you pathfind): it never drives the robot. "
                  "Redeploy.", None,
                  {"lint": ["pathplanner_no_warmup"]}, tier=1, short="PathPlanner warmup at startup"),
            check("Does every auto reset odometry to its start pose?",
                  "In PathPlanner, open the auto: Reset Odom is on.", LAPTOP,
                  "The auto starts from wherever odometry thinks the robot is. After a boot that is the "
                  "code's starting pose, not where the robot stands; pushing it back by hand moves "
                  "odometry with it, so the second run looks right.",
                  "Turn Reset Odom on for the auto, or set the pose from vision before auto starts.", None,
                  {"lint": ["auto_no_reset_odom"]}, tier=1, short="Every auto resets odometry"),
            check("Was the robot kept still after it was turned on, until its gyro finished calibrating?",
                  "Ask whoever turned it on whether the robot was touched in its first seconds. Both robots' navX "
                  "calibrates its gyro as it powers up and must be held still while it does. That takes about 15 s "
                  "on an original navX-MXP and about 1 s on a navX2 (Kauai Labs). Next year's Canandgyro takes about 7 s "
                  "(docs/GYRO_CANANDGYRO.md).", DISABLED,
                  "A gyro moved while it calibrates drifts more, so the heading wanders through the auto.",
                  "Turn the robot on where it sits and touch nothing for 15 seconds. Then check its drift: "
                  "Calibrate: Gyro.", None, tier=1, short="Still while the gyro calibrates"),
            check("Is the Driver Station log free of loop overruns as the first auto starts?",
                  "Open the Driver Station log viewer and look for 'Loop time of 0.02s overrun' in the first "
                  "second of auto. Its timing list names the slow part.", DISABLED,
                  "Something else holds up the loop the first time: a log, a camera or a motor being "
                  "set up when auto starts.",
                  "Move that work to startup, so it is done before the match.", None, tier=3, short="No loop overruns at auto start"),
        ],
    },
    {
        # Decision 708: the driving problems were shaking, lurching, slipping and going slow. A robot that rocks on a
        # hard stop, lifts its wheels or falls over had no walk, though a lesson explains why it happens.
        "id": "robot_tips",
        "title": "The robot rocks, lifts its wheels or tips over",
        "looks_like": "It rocks forward on a hard stop, lifts two wheels on a fast start or a quick change of "
                      "direction, leans when the arm or elevator is up, or has fallen over.",
        "note": "A robot that tips can land on a person. Test on clear floor with nobody beside it, start slow, "
                "and never try to catch it.",
        "near": ["jerky", "wheel_slip", "twitchy", "mechanism_sags"],
        "checks": [
            check("Does the code slow the drive while the arm or elevator is raised or reaching out? (Nothing "
                  "that raises or reaches: yes.)",
                  "Read the drive command in the code. It should multiply the sticks, or the top speed, by a "
                  "smaller number while the mechanism is up or out.", LAPTOP,
                  "Raising a mechanism raises the robot's center of mass, and reaching out moves it toward that "
                  "side. A stop that only slides the wheels with it stowed tips the robot with it up.",
                  "Scale the drive's speed down as the mechanism goes up: half speed at full height is a starting "
                  "point. Stow the mechanism before a long drive. Deploy.",
                  None, tier=1, short="Slows down when raised"),
            check("Does the code limit how fast the drive sticks' values can change, with a SlewRateLimiter?",
                  "Look in the code for a SlewRateLimiter where the drive command reads the forward and the "
                  "sideways stick. The drive ramp in physicalproperties.json is not this, and stays short.", LAPTOP,
                  "With no limit, letting go of the stick at full speed asks for a stop at once. The wheels stop "
                  "and the robot's weight carries on over them.",
                  "Add a SlewRateLimiter to the forward and the sideways stick values in the drive command. "
                  "Start at a rate of 2: stopped to full speed in half a second. Deploy.",
                  None, tier=1, short="Speed changes are limited"),
            check("Robot disabled: is the battery mounted low, near the middle of the frame, and strapped so it "
                  "cannot slide or lift?",
                  "Look at where it sits, then pull on it by hand in every direction: it does not move.", DISABLED,
                  "The battery is the heaviest single part. High up or out at one end it moves the center of mass "
                  "there, and a loose one shifts just as the robot stops.",
                  "Mount it as low and as near the middle as the frame allows. Strap it so it cannot slide or lift.",
                  None, tier=2, short="Battery low and strapped"),
            check("On a flat floor, do all four wheels touch, with no rocking when each corner is pushed down?",
                  "Push down on each corner in turn and feel for the robot rocking across a diagonal. Try to slide "
                  "a sheet of paper under each wheel: it does not go.", DISABLED,
                  "A twisted frame or a module seated crooked leaves the robot on three wheels. It rocks across "
                  "the diagonal at every start and stop, and the light wheel slips.",
                  "Loosen that module's mounting bolts, seat it flat on the frame and tighten them evenly. "
                  "Straighten or replace a bent frame rail.",
                  None, tier=2, short="All four wheels touch",
                  figure={"src": "img/ts/wheels-touch.svg",
                          "alt": "A robot rocking on a flat floor with one wheel lifted, and a sheet of paper slid under that wheel."}),
            check("On the floor with everything stowed: from half speed, then from full speed, does it stop with "
                  "all four wheels down?",
                  "Clear the floor: nobody stands beside the robot. Drive straight, then let go of the stick. Do it forward, "
                  "backward and to each side. Live view: Pitch and Roll stay within a few degrees.", FIELD,
                  "The stop is harder than the robot's shape allows. It tips when it slows faster than g times "
                  "half the wheelbase over the height of its center of mass: low and wide is stable.",
                  "Lower the SlewRateLimiter's rate a step at a time until the wheels stay down (in autos, lower the "
                  "path's max acceleration instead). Deploy the code after each step. Leave the drive ramp short: a long "
                  "one slows every correction the drive makes.",
                  {"type": "tab", "tab": "live", "why": "Pitch and Roll, while the robot stops"}, tier=3,
                  short="Stops flat when stowed"),
            check("From full speed one way straight to full speed sideways, do all four wheels stay down?",
                  "Drive fast forward, stowed and on clear floor, and push the stick straight to one side, then "
                  "the other. In the Live view, Roll stays within a few degrees.", FIELD,
                  "A quick change of direction moves the load to the outside wheels, the way a stop moves it "
                  "forward. A robot that is narrower one way than the other tips sooner that way.",
                  "Lower the SlewRateLimiter's rate on both sticks a step at a time until the wheels stay down. Deploy the "
                  "code after each step. Use the rate its narrower way needs: driving field-relative, either stick can push "
                  "it that way.",
                  {"type": "tab", "tab": "live", "why": "Roll, while the robot changes direction"}, tier=3,
                  short="Stays flat changing direction"),
            check("With the arm or elevator up, at the speed the code allows there, does it stop and change "
                  "direction with all four wheels down? (Nothing that raises: yes.)",
                  "Keep everyone clear of the side it would fall toward. Start at a crawl and work up to the speed "
                  "the code allows with it raised. Stop, then change direction, each way.", FIELD,
                  "Raised, the center of mass is higher, so the robot tips at a gentler stop than it does stowed: "
                  "the limit that is fine stowed is too much here.",
                  "Lower the speed the code allows with it raised, and use a lower limiter rate there. In autos, "
                  "raise it only near the end of a path. Deploy the code.",
                  None, tier=3, short="Stops flat when raised"),
        ],
    },
    {
        "id": "twitchy",
        "title": "Driving is twitchy, hard to control slowly",
        "looks_like": "Small stick movements give big speed changes; hard to line up precisely.",
        "checks": [
            check("Is the max speed handed to YAGSL no more than 30% above the module's real top speed?",
                  "Open the Config tab and read its check. It compares the two.", DISABLED,
                  "The stick is scaled to a speed the robot cannot reach, so it saturates early.",
                  "Fix createSwerveDrive's max speed.", None, {"lint": ["max_speed_unreal"]}, tier=1, short="Max speed realistic"),
            check("Is the drive kP gentle (under about 0.3) with kD at 0?", "Open the Config tab and read "
                                                                            "the drive p and d in "
                                                                            "pidfproperties.json.", DISABLED,
                  "An aggressive velocity loop makes every stick change a lurch.",
                  "Tune drive following the tuner.", {"type": "tune", "loop": "drive"},
                  {"lint": ["drive_p_hot"]}, tier=1, short="Drive kP gentle"),
            check("Are stick inputs shaped (deadband plus squaring or cubing)?",
                  "Look at the drive command: applyDeadband, and squaring keeps the sign.",
                  DISABLED,
                  "A linear stick gives coarse control at low speed.",
                  "Square or cube the stick magnitude (keeping its sign) after the deadband. On YAGSL, use "
                  "SwerveInputStream: it has deadband() and cubes the sticks with "
                  "cubeTranslationControllerAxis(true). Deploy the code.", None, tier=3,
                  short="Stick inputs shaped"),
        ],
    },
    {
        "id": "jerky",
        "title": "Jerky: lurches, hesitates, or stops and goes",
        "looks_like": "With a steady stick the robot lurches, hesitates and catches up, or stops and goes, "
                      "instead of driving smoothly. Not one module shaking, and not the stick being too touchy.",
        "checks": [
            check("Is the battery at 12.5 V or more at rest, and above 10 V while driving?",
                  "Read the Driver Station's voltage with the robot disabled, and then while driving.", DISABLED,
                  "A tired battery sags with every push of the stick; the motors get less than the code "
                  "asks, then catch up as it recovers.",
                  "Swap in a charged battery; grade the team's batteries (Battery chip).", None,
                  {"monitor": ["low_battery"]}, SEE_POWER, tier=1, short="Battery holds while driving"),
            check("Is the drive kP gentle (under about 0.3) with kD at 0?", "Open the Config tab and read "
                                                                            "the drive p and d in "
                                                                            "pidfproperties.json.", DISABLED,
                  "A drive velocity loop that is too strong overshoots each speed change, then corrects: "
                  "a lurch at every stick change.",
                  "Lower the drive kP, or tune the drive with the tuner.", {"type": "tune", "loop": "drive"},
                  {"lint": ["drive_p_hot"]}, tier=1, short="Drive kP gentle"),
            check("Robot off, does each wheel turn freely by hand, with no tight spot, click or catch?",
                  "Lift the robot or tip it on its side. Turn each wheel slowly a full turn, then steer each "
                  "module by hand a full turn.", DISABLED,
                  "Something catches once a turn: a chipped gear or bevel gear, a loose pinion, a wheel or "
                  "bolt rubbing, a dry or broken bearing, a rock in the tread.",
                  "Open that module and find what catches. Replace a damaged gear or bearing. Tighten the pinion and the wheel's "
                  "bolts. Clear the tread.", None, None, None, tier=2, short="Wheels turn freely by hand"),
            check("Robot disabled, does a wiggle of each SPARK's power and CAN plugs leave every SPARK "
                  "on CAN, with no resets?",
                  WIGGLE_HOW, DISABLED,
                  "A joint that opens for an instant makes that SPARK stop and restart: one corner "
                  "drops out, and the robot lurches.",
                  "Robot off: reseat the plug that dropped it, or crimp it again.", dict(WIGGLE_TEST),
                  {"monitor": ["faults", "module_off_can"]}, SEE_CAN, tier=2, short="Wiggle test clean",
                  figure={"src": "img/ts/can-break.svg", "alt": "A CAN chain from the roboRIO through three SPARKs to the PDH, the signal stopping at a loose plug; the devices past it are not heard."}),
            check("Do the modules point where they're told before the wheels push hard?",
                  "Open the Live view and compare each module's angle with its target while driving and changing "
                  "direction.",
                  BLOCKS,
                  "Steering that lags makes every change of direction a stop and a go: the wheels wait "
                  "for their angle, then drive.",
                  "See 'Steering is slow to line up'.", {"type": "troubleshoot", "symptom": "pod_slow"},
                  {"monitor": ["steer_not_reaching"]}, tier=3, short="Modules line up in time"),
            check("Does the Driver Station log show the link steady: under 5% of packets lost, and a trip time under 20 ms?",
                  "Run the network check after a hard drive or a match: it reads the newest Driver Station log.", FIELD,
                  "Lost or late packets: the robot keeps the last stick command, then jumps to the new one.",
                  "Use a cable to the access point radio, and see 'The robot keeps losing communication'.",
                  NETCHECK, {"net": ["dslog-loss", "dslog-trip"]}, SEE_RADIO, tier=3,
                  short="Link steady in the log"),
            check("Does the robot code keep its 20 ms loop: no 'Loop time of 0.02s overrun' messages?",
                  "Run the network check: it counts them in the newest log; the Driver Station's messages show "
                  "them live.", FIELD,
                  "A loop that runs late sends the motors their commands late: the robot hesitates, then "
                  "catches up.",
                  "Find the slow work: the message's list says which part took the time. Look for a print or a log "
                  "line every loop, a camera or file read, or a motor or an auto set up while enabled. Move it "
                  "out of the loop or to startup. Deploy the code.", NETCHECK, {"net": ["dslog-overrun", "dslog-cpu"]},
                  tier=3, short="No loop overruns"),
            check("Is the CAN bus under 70% busy?",
                  "Run the network check after a hard drive or a match: it reads it from the newest Driver Station log.", FIELD,
                  "A busy bus delivers commands and readings late, so motors act late.",
                  "Slow the status frames the code never reads (REVLib's signals settings). Deploy the code. Check for a bad "
                  "CAN joint that makes devices resend.", NETCHECK, {"net": ["dslog-can"]}, SEE_CAN,
                  tier=3, short="CAN bus under 70%"),
            check("In an auto, does the robot's pose move smoothly, without jumps?",
                  "Open the auto's log in AdvantageScope and follow the robot's pose over the auto. A jump is the "
                  "pose moving further in one loop than the robot can.", FIELD,
                  "A vision reading trusted too much, or a gyro that jumps, moves the pose all at once; the "
                  "path follower then lurches to correct it.",
                  "Trust vision less (larger standard deviations), reject readings far from the pose, and "
                  "check the gyro.", {"type": "troubleshoot", "symptom": "camera"}, None, tier=3,
                  short="Pose moves smoothly in autos"),
        ],
    },
    {
        "id": "gear_ratio",
        "title": "A module seems geared differently",
        "looks_like": "One corner scrubs or fights the others, the robot crabs, a module's angle "
                      "drifts away on every move, or the tool says a ratio looks wrong.",
        "checks": [
            check("Are the gear ratios in the files real ones: a drive ratio REV sells for the module, and the same "
                  "motors on all four modules?",
                  "Open the Config tab and read its check. It names a ratio REV doesn't sell and modules "
                  "whose motors differ.", DISABLED,
                  "A ratio nobody sells is usually a typo, and it scales every distance and speed. Modules with "
                  "different motors can't share one ratio and one set of gains.",
                  "Count the pinion and spur teeth and put that ratio in physicalproperties.json. Give all four "
                  "modules the same motors, or the type each really has. Deploy the code.", None,
                  {"lint": ["drive_ratio_not_sold", "modules_mixed_drive_types", "modules_mixed_steer_types"]},
                  tier=1, short="Ratios and motors are real"),
            check("In the hand check, did every module's steering motor move 1.00 times as far "
                  "as the module (within 3%)?",
                  "Open the Guide's Hand check and press Record steering. The motor encoder is converted with the "
                  "configured steering ratio and the absolute encoder sits on the module itself, so their ratio is "
                  "the real ratio over the configured one.",
                  DISABLED,
                  "The steering ratio in physicalproperties.json is not the module's real ratio, or "
                  "one module has a different gearbox.",
                  "If every module is off by the same factor, fix the config: MAXSwerve steering is 46.42:1. If "
                  "only one module is off, inspect that module.",
                  {"type": "guide", "step": "hand"}, tier=2, short="Steering motor turns x1.00"),
            check("Driving straight on the floor, do all four modules report the same distance "
                  "(within 3%)?",
                  "Open the Live view and drive straight for 10 ft or so, or read the module comparison in a "
                  "Feedforward or Spin run on the floor. On blocks this cannot be seen: the motor encoder cannot see "
                  "the gearbox, only the floor couples the wheels.",
                  FIELD,
                  "A module reporting more or less distance than the others has a different "
                  "reduction. On MAXSwerve the ratio is 3 x spur / pinion. With the 22T spur, a 12T pinion is 5.50, 13T "
                  "5.08, 14T 4.71. The Gear Ratio Upgrade Kit's 4.50, 4.29, 4.00, 3.75 and 3.56 pair other "
                  "pinions with 21T, 20T and 19T spurs.",
                  "Count that module's pinion and spur teeth. Fix the part, or give every module "
                  "the same gearing; YAGSL uses one drive ratio for all four.",
                  {"type": "run", "test": "drive_ff", "env": FIELD},
                  {"monitor": ["drive_ratio_mismatch"]}, tier=3, short="All four report one distance"),
            check("Does the straight-line test agree with a tape measure within 3%?",
                  "Run the Straight line test, then enter the tape distance in Runs.",
                  FIELD,
                  "Every module is geared differently from the config (more than 4% off matches a "
                  "pinion step), or the wheel size is wrong (1-3% is tread wear).",
                  "Read the likely gearing the report names. Count a pinion before changing the wheel diameter. "
                  "Put the real ratio in physicalproperties.json, or apply the measured wheel scale. Deploy the code.",
                  {"type": "run", "test": "straight", "env": FIELD}, tier=3, short="Straight test within 3%"),
        ],
    },
    {
        "id": "motor_hot",
        "title": "A motor gets hot, goes weak or cuts out",
        "looks_like": "A wheel or mechanism loses power partway through a match or a practice, "
                      "the Driver Station shows a [motors] warning, or the Motors panel shows "
                      "WARN, DERATE or SHUTOFF.",
        "checks": [
            check("Is every motor's current limit within the team policy: NEO 550 20 A, NEO V1.1 "
                  "60 A, NEO 2.0 80 A, NEO Vortex 80 A?",
                  "Open the Config tab, and read the startup report at the top of the Motors panel. The robot "
                  "lowers any limit over the policy at boot and says which.",
                  DISABLED,
                  "A limit over the policy lets a motor make heat faster than it can shed it. In "
                  "REV's tests a NEO 550 at 40 A burnt out in about 27 s.",
                  "Set the limit in the code (or physicalproperties.json for swerve: currentLimit, or statorCurrentLimit on "
                  "2027 code) to the policy. "
                  "Tell slothtune.json what each NEO really is: a NEO 1.1 and a NEO 2.0 look "
                  "identical to the robot. Deploy the code.",
                  {"type": "config", "file": "modules/physicalproperties.json"},
                  {"lint": ["drive_current_over_policy", "steer_current_over_policy"]}, tier=1, short="Current limits within policy"),
            check("Robot disabled and in coast, does the mechanism turn freely by hand?",
                  "Turn the mechanism slowly by hand through its travel and feel for a tight spot. Binding, a "
                  "rubbing belt, a bent shaft or a tight bearing makes a motor work all the time. On swerve, the "
                  "tool compares each motor with the same motor on the other modules.",
                  DISABLED,
                  "Drag: the motor is working against friction, not the job.",
                  "Find and free the binding: a swerve motor much hotter than its three siblings is the giveaway.",
                  None,
                  {"monitor": ["motor_hotter_than_siblings"]}, tier=2, short="Turns freely by hand",
                  figure={"src": "img/ts/wheel-bind.svg", "alt": "A swerve wheel turned by hand that goes stiff at one rub point."}),
            check("Is the motor free of jams and hard stops (stall time stays at 0 in the Motors "
                  "panel)?",
                  "Watch the Stall column in the Motors panel while the mechanism is used.",
                  BLOCKS,
                  "A motor pushing into a hard stop draws its full limit and does nothing; the "
                  "stall timer derates it and then cuts it.",
                  "Add a soft limit or a limit switch, hold with less current, or end the command "
                  "at the target instead of pushing on. Deploy the code.",
                  None,
                  {"monitor": ["motor_hot"]}, tier=2, short="No jams, stall time 0"),
            check("Does it stay under 70 °C through a full, hard practice match?",
                  "Watch the heat estimate across a practice match. A NEO 550 has very little "
                  "metal to soak up heat. Its windings heat in seconds and its sensor lags by tens "
                  "of seconds, which is why the guard trusts its heat estimate first.",
                  FIELD,
                  "The motor is too small or geared too fast for the job.",
                  "Gear it down, add a fan (a NEO 550 benefits most), share the load between two motors, or move "
                  "up a motor size. Keep the thermal override for the last seconds of a match only: it never lifts a "
                  "stall cut.", tier=3, short="Cool through a hard match"),
        ],
    },
    {
        "id": "motor_dead",
        "title": "A motor does nothing, or runs weak or rough",
        "looks_like": "A motor that should run does not, buzzes, cogs, or is clearly weaker than "
                      "its twin; or the Motors panel shows a flag next to it.",
        "checks": [
            # Decision 506: a controller off the bus is the commonest reason a motor does nothing.
            check("Does the robot hear its motor controller on the CAN bus?",
                  "Open the Wiring tab and find it along the chain. If it isn't heard, look at its LED: dark means "
                  "no power reaches it, lit means its CAN cable.",
                  DISABLED,
                  "The controller has no power, or its CAN cable is loose or broken: nothing the code sends reaches it.",
                  "Robot off before you touch a plug. If its LED was off, check its power plug, then its port on the "
                  "PDH. If its LED was lit, reseat its two CAN plugs, then the plugs of the controller before it in "
                  "the chain. Power up and look again.",
                  {"type": "tab", "tab": "wiring", "why": "it shows every controller the robot hears, along the chain"},
                  {"monitor": ["module_off_can"]}, tier=1, short="Controller on the CAN bus",
                  figure={"src": "img/ts/can-break.svg", "alt": "A CAN chain from the roboRIO through three SPARKs to the PDH, the signal stopping at a loose plug; the devices past it are not heard."}),
            check("Is its controller free of faults?",
                  "Open the Motors tab and read the Why column. The SPARK's LED blinks orange or red on a fault.",
                  DISABLED,
                  "The fault names the problem: 'sensor' is the encoder or hall cable, 'gate "
                  "driver' is a shorted phase or a burnt motor.",
                  "Robot off: reseat the encoder cable and check the power leads. If a gate driver fault comes back after "
                  "clearing, replace the motor or the controller.",
                  None,
                  {"monitor": ["motor_failing"]}, diagram=SEE_FAULT, tier=2, short="Controller free of faults"),
            check("Robot off, its leads unplugged: does the motor turn smoothly by hand, with no grinding or cogging?",
                  "Disconnect the phase leads first: a shorted winding makes a motor feel lumpy "
                  "even unpowered.",
                  DISABLED,
                  "Damaged bearings or windings.",
                  "Replace the motor.", tier=2, short="Motor smooth by hand, unplugged"),
            check("When it is told to run, does current flow?",
                  "Open the Motors tab and watch the Current column while it is told to run. Output with no "
                  "current and no motion is flagged automatically after half a second.",
                  BLOCKS,
                  "Output without current: an unplugged power lead, a broken phase wire, or a "
                  "burnt winding.",
                  "Check all three motor phase leads and the power connector. Turn the motor by hand and smell it: "
                  "a burnt motor often turns lumpy and smells of varnish.",
                  None,
                  {"monitor": ["motor_failing"]}, diagram=SEE_FEED, tier=2, short="Current flows when told to run",
                  figure={"src": "img/ts/powerpole-seat.svg", "alt": "A red and black Powerpole pair slid together until flush, and a contact not clicked into its housing."}),
            check("For a drive motor: does the Feedforward test measure the same kV as on the other modules "
                  "and in its own earlier runs?",
                  "Run the Feedforward test on blocks; the report compares each module's kV and kS with the "
                  "others and with earlier saved runs.",
                  BLOCKS,
                  "kV falling over weeks means magnets weakened by heat; kS rising means growing "
                  "drag in the bearings or gearbox.",
                  "Robot off: replace the motor, or clean and re-shim the module, before it fails in a match.",
                  {"type": "run", "test": "drive_ff", "env": BLOCKS}, tier=3, short="Feedforward kV matches"),
        ],
    },
    # Decision 716: a noise is often the first thing a student notices, and no problem asked about one. Typed
    # into Start here, "chain skipping" found the auto that skips a step, and "squeaking" found nothing.
    {
        "id": "new_noise",
        "title": "A new noise: grinding, clicking, squealing or rattling",
        "looks_like": "A module, a gearbox, a chain or a belt makes a sound it did not make before: a grind, a "
                      "click or pop when it pushes hard, a squeal, a scrape or a rattle. A buzz while it holds "
                      "still is the shaking problem, not this one.",
        "note": "Find a noise with your eyes and ears, not your fingers. Nobody touches a gear, chain, belt or "
                "wheel while the robot is enabled. Turn things by hand only with the robot off.",
        "near": ["pod_oscillates", "mechanism_shaky", "motor_dead", "motor_hot", "wheel_slip"],
        "checks": [
            check("Robot off: is everything near the noise tight, with nothing loose to rattle or tap?",
                  "Push and pull by hand on what is near the noise: wheels, gearbox plates, guards, the battery, "
                  "wires and zip tie ends. Nothing shifts or taps.", DISABLED,
                  "A loose part rattles when the robot drives. A bolt that has backed out lets a gearbox or a "
                  "wheel shift until its gears grind.",
                  "Tighten what is loose, with thread locker on a bolt that backs out again. Tie wires and trim "
                  "zip tie ends clear of everything that turns.",
                  None, tier=2, short="Nothing loose near it"),
            check("Robot off: does the noisy part turn smoothly by hand, with no tight spot, click or gritty feel?",
                  "Turn the wheel, or move the mechanism, slowly by hand through its whole travel. Feel and "
                  "listen: it is the same all the way, and nothing catches.", DISABLED,
                  "Something is in the way or worn. It can be a chip or carpet fiber in the gears, a bent shaft, a bearing "
                  "that has failed, or a damaged tooth that catches once each turn.",
                  "Open it where it catches and look. Clear out what is in the gears. Replace a rough bearing, a "
                  "bent shaft or a gear with a damaged tooth.",
                  None, tier=2, short="Turns smoothly by hand",
                  figure={"src": "img/ts/wheel-bind.svg",
                          "alt": "A swerve wheel turned by hand that goes stiff at one rub point."}),
            check("Are the gears greased, with every tooth whole and none worn to a point?",
                  "Robot off: look at the open gears, and at a swerve module's bevel gears. They should show a film of grease, "
                  "no metal dust, and no chipped or pointed teeth.", DISABLED,
                  "Dry gears whine and wear fast. Metal dust or pointed teeth mean the gears are wearing each "
                  "other away, and a chipped tooth clicks once each turn.",
                  "Wipe out the old grease and grit. Replace a gear with chipped or pointed teeth, and look at "
                  "the gear it runs against. Grease them with the grease the gearbox's maker names.",
                  None, tier=2, short="Gears greased, teeth whole",
                  figure={"src": "img/ts/gear-teeth.svg",
                          "alt": "Two meshing gears with grease where their teeth meet, one chipped tooth ringed, and metal dust under them."}),
            check("Is each chain and belt tight, in line, and seated on its teeth?",
                  "Robot off: press the middle of each run with a finger. It gives a little and does not hang slack. Sight "
                  "along it: its sprockets or pulleys sit in one line.", DISABLED,
                  "A slack chain or belt jumps teeth when the motor pushes hard: a loud click, a pop or a "
                  "ratcheting burst. One out of line rubs its guard or climbs the side of its sprocket.",
                  "Tension it with its tensioner, or by moving the gearbox or bearing block. Line the sprockets "
                  "or pulleys up with spacers. Replace a chain with a stiff link, or a belt with missing teeth.",
                  None, tier=2, short="Chains and belts tight, in line",
                  figure={"src": "img/ts/chain-line.svg",
                          "alt": "A finger pressing the middle of a chain's run, which gives a little; a chain that hangs slack; two sprockets out of line."}),
            check("Is every pinion, gear, sprocket, pulley and wheel fast on its shaft?",
                  "Robot off: draw a paint-pen line across each hub and its shaft. Run it, then look. A line "
                  "that has split means that part slips on its shaft.", DISABLED,
                  "A pinion or hub that slips whirs or squeals while the part behind it lags. A loose key, or a "
                  "hex bore worn round, knocks each time the load reverses.",
                  "Tighten its set screw or clamp, with thread locker. Replace a missing key, a part whose bore "
                  "is worn round, or a shaft whose corners are rounded off.",
                  None, tier=2, short="Nothing slips on its shaft",
                  figure={"src": "img/ts/paint-pen.svg", "alt": "Paint-pen marks across a pulley and its hex shaft drifting apart as the pulley slips: a loose set screw."}),
            check("Does everything that turns clear the frame, the guards, the wires and the bolt heads?",
                  "Robot off, on blocks: spin each wheel and steer each module a full turn by hand, and move "
                  "the mechanism through its travel. Look for shiny rub marks.", DISABLED,
                  "Something scrapes once each turn, or all the time: a tick in step with the wheel, or a steady "
                  "scrape, and a shiny mark where the two touch.",
                  "Move, trim or tie back what it touches. Space the wheel or pulley over with spacers. Swap a "
                  "bolt whose head sticks into its path for a lower one.",
                  None, tier=2, short="Nothing rubs as it turns"),
            check("On blocks, run slowly, does each module and each side of a mechanism sound like its twin?",
                  "Drive slowly on blocks, forward and then turning, and run each mechanism slowly. Stand clear "
                  "and listen: the four modules against each other, the two sides of a mechanism against each other.",
                  BLOCKS,
                  "One sounds different from its twins: the noise is in that one's gears, bearings, wheel or motor.",
                  "Robot off: go through this problem's hand checks again, on the odd one out alone. Swap its wheel, or one gear at a "
                  "time, with a quiet twin's: the noise follows the bad part.",
                  None, tier=2, short="Sounds like its twins"),
            check("Enabled on blocks, is it quiet while it holds still, with the sticks let go?",
                  "Enable on blocks and let the sticks go. Let a mechanism hold its place. Listen for a buzz, a "
                  "whine or a chatter with nothing driving.", BLOCKS,
                  "A buzz or chatter while it holds still is the control loop hunting back and forth across the "
                  "slack in the gears: its gains, not a broken part.",
                  "For a swerve module, walk the problem whose button is below. For an arm, elevator or shooter, "
                  "open \"An arm, elevator or shooter shakes or overshoots\" from the list of problems.",
                  {"type": "troubleshoot", "symptom": "pod_oscillates"}, tier=3, short="Quiet while it holds still"),
            check("Driven hard on the floor, is it free of a click, pop or burst when it speeds up or stops?",
                  "On the floor, with room: speed up hard and stop hard, forward and back. Run a mechanism "
                  "against its real load. Listen for a sound that only comes when it pushes.", FIELD,
                  "Teeth skip under load: a chain or belt too slack to hold, gears pushed apart by a plate or "
                  "bearing block that flexes, or teeth already worn.",
                  "Robot off: tension the chain or belt again. Push on it by hand and watch for a plate or bearing block "
                  "that moves: brace or tighten it. Replace worn teeth, or it skips again.",
                  None, tier=3, short="Quiet when it pushes hard"),
        ],
    },
    # The robot's mechanism checks (ModuleWatch) point here: each compares a SPARK's setpoint
    # with its own encoder, and Robot Health and the Live tab name the mechanism.
    {
        "id": "mechanism_off",
        "title": "An arm, elevator or shooter doesn't get where it's told",
        "looks_like": "An arm or elevator stops short of its target, a shooter never gets up to speed, or a "
                      "mechanism ends up past its limits; Robot Health or the Live tab names it.",
        # Decision 699: the problems close to it are the mechanism ones, not every part that can be weak.
        "near": ["mechanism_shaky", "mechanism_sags", "switch_wrong", "motor_dead", "motor_hot"],
        "checks": [
            # Each flag sits on the question it answers: Troubleshoot marks that one "no" while it shows.
            _powered("mechanism", "Did its motor controller keep its power since it was homed?",
                     "The controller started again with its own encoder at zero, wherever the mechanism was: its targets and "
                     "limits sit in the wrong place from then on.",
                     "Robot off: tug its power wires at both ends. " + PDH_SEAT + " Then home it again "
                     "(Systems tab), unless it has an absolute encoder: that doesn't lose its place.", 1),
            check("Is it homed this boot, or does it read an absolute encoder? (A shooter or roller: yes.)",
                  "Open the Systems tab: it offers Home it until its limits line up this boot. A relative encoder "
                  "starts at wherever the mechanism was at power-on.",
                  DISABLED,
                  "It started somewhere else (a battery swap with the arm resting up), so its targets and "
                  "limits sit in the wrong place.",
                  "Home it from the Systems tab, start the robot with it resting at its home, or read an "
                  "absolute encoder (a REV Through Bore).", tier=1, short="Homed, or an absolute encoder"),
            # Decision 534: an absolute encoder passes the question above, and its zero can still be wrong.
            check("Held against one of its hard stops, does it read what that end should? (No absolute encoder: yes.)",
                  "Robot disabled: move it by hand to a stop you know and read its position in the Systems tab. The "
                  "same amount off at both ends is the zero, not the mechanism.",
                  DISABLED,
                  "The encoder's zero is wrong. The encoder was swapped, remounted or slipped on its shaft. Or the zero was "
                  "set only in REV Hardware Client, and the code resets the SPARK's settings as it starts.",
                  "Check its hex shaft or magnet is tight first. Then set the zero offset in the robot code, in turns "
                  "from 0 to 1, so every start sends it again. Deploy the code. Don't move the limits to fit a wrong zero.",
                  tier=1, short="Absolute encoder's zero is right"),
            check("Robot disabled and in coast, does it move freely by hand through all its travel?",
                  "Feel for a tight spot: a rubbing belt, a bent shaft, a cable caught in it.",
                  DISABLED,
                  "Something blocks or drags it: the motor works against that, not the job.",
                  "Free the binding, then try it again.", tier=2, short="Moves freely by hand",
                  figure={"src": "img/ts/wheel-bind.svg", "alt": "A swerve wheel turned by hand that goes stiff at one rub point."}),
            check("Does its belt or chain stay tight, with its pulleys and sprockets fast on their shafts?",
                  "Mark a pulley and its shaft with a paint pen: after a few moves the marks still line up. "
                  "Past its limits once homed means it lost its place.",
                  DISABLED,
                  "A belt or chain that skips, or a pulley slipping on its shaft, loses the mechanism's place. "
                  "It then stops off its target, or runs past the limits it was given.",
                  "Tension the belt or chain and tighten the set screws or clamping hubs. Then home it, or set "
                  "its limits by hand again (Systems tab).",
                  None,
                  {"monitor": ["system_past_limit"]}, tier=2, short="Belts tight, pulleys fast",
                  figure={"src": "img/ts/paint-pen.svg", "alt": "Paint-pen marks across a pulley and its hex shaft drifting apart as the pulley slips: a loose set screw."}),
            check("Is it clear of the robot's keep-out zones, for where the mechanism it shares space with is?",
                  "Open the Systems tab, Shape and limits. The map shows which positions of the two go together, "
                  "and the drawing shows where it is now.",
                  DISABLED,
                  "Its code sent it somewhere its saved limits don't allow with the other mechanism there. "
                  "The two can meet, or it can reach into the frame or out past where the robot may reach.",
                  "Hold its goal inside what the saved limits allow (the mechanism's clampAllowed in the robot "
                  "code), or move the other mechanism first. If the drawing is wrong, fix its shape and save "
                  "it again. Deploy the code if you changed it.",
                  None,
                  {"monitor": ["system_keep_out"]}, tier=2, short="Clear of the keep-out zones"),
            check("On a charged battery, does a shooter or roller reach its speed? (An arm or elevator: yes.)",
                  "Open the Systems tab and compare its speed with its goal, with the battery at 12.5 V or more at "
                  "rest.",
                  BLOCKS,
                  "More speed than the motor can give, or a weak battery: its loop runs out of volts.",
                  "Ask for a speed it reaches with volts to spare, or gear it for less speed. Check the battery "
                  "(Batteries).",
                  None,
                  {"monitor": ["system_below_speed"]}, tier=3, short="Shooter reaches its speed"),
            check("Do its gains hold it there: a kG for an arm or elevator, a kV for a shooter?",
                  "Open the Systems tab and press Test it. A step shows how far short it settles and how long it "
                  "takes.",
                  BLOCKS,
                  "With kP alone an arm or elevator settles short, where gravity balances the push, and a "
                  "shooter runs under its speed.",
                  "Run the Systems tab's tests (or Auto-tune) and save the gains they find: kG for an arm "
                  "or elevator, kV for a shooter.",
                  None,
                  {"monitor": ["system_off_target"]}, tier=3, short="Gains hold it there"),
        ],
    },
    {
        # Decision 699: a mechanism that gets there and won't sit still. "Doesn't get where it's told" (above) is the
        # one that stops short. Quick reads of the code first, then slack and a loose encoder (no gain fixes
        # those), then the tests that move it: one change at a time, with the Systems tab's test after each.
        "id": "mechanism_shaky",
        "title": "An arm, elevator or shooter shakes or overshoots",
        "looks_like": "It buzzes or rattles while it holds still, swings back and forth around its goal, bounces at "
                      "the end of a move or slams past it. Or a shooter's speed surges up and down.",
        "note": "Change one thing at a time, and run the Systems tab's test after each change: its graph shows "
                "whether the shake got smaller.",
        "near": ["mechanism_off", "mechanism_sags", "motor_hot", "pod_oscillates"],
        "checks": [
            check("If two motors drive it, does one follow the other? (One motor: yes.)",
                  "Read its code: the second SPARK's settings call follow(...) with the first one's CAN ID. Two "
                  "SPARKs that are each sent the goal run two loops.", LAPTOP,
                  "Each SPARK chases the goal by its own encoder. They never agree exactly, so they push against "
                  "each other: it buzzes, runs hot and wears.",
                  "Make the second one a follower of the first in its settings, inverted if it is mounted mirrored. "
                  "Send goals to the first only. Deploy.",
                  None, tier=1, short="Second motor follows the first"),
            check("Were its gains tuned after its units or gearing last changed?",
                  "Find the encoder's conversion factors in its code: they set the units its loop works in. Look "
                  "at whether that line, or the gear ratio, has changed since it last behaved.", LAPTOP,
                  "Gains are per unit. Go from turns to degrees and every error reads 360 times bigger: the same "
                  "kP pushes 360 times as hard, and it slams back and forth.",
                  "Scale kP, kI and kD by the same change (turns to degrees: divide them by 360), or run Auto-tune "
                  "again in the Systems tab and save what it finds.",
                  None, tier=1, short="Gains tuned in today's units"),
            check("Is its kI zero, or kept to a small I-zone?",
                  "Open the Systems tab and read its kI. Its gains are shown with its test.", DISABLED,
                  "kI adds up the error for the whole move (windup). It arrives still pushing, passes the goal "
                  "and swings slowly back.",
                  "Set kI to 0: kG holds the weight and kV carries the speed. If the last bit still needs a little "
                  "kI, set an I-zone in its SPARK settings so it only counts close to the goal.",
                  SYSTEMS_TAB, tier=1, short="kI zero, or in an I-zone"),
            check("Robot disabled: is it free of slack between its motor and what it moves?",
                  "Hold the motor's first pulley or gear still and rock the arm or carriage by hand. It should "
                  "not move until the motor does.", DISABLED,
                  "Slack (backlash): the motor turns a little before the mechanism follows. The loop pushes across "
                  "the gap, lands too far and pushes back, over and over.",
                  "Tension the chain or belt, and tighten set screws and clamping hubs. Replace a "
                  "worn hex bore or a chewed gear. Lower kP and kD for slack that has to stay.",
                  None, tier=2, short="No slack in its drive",
                  figure={"src": "img/ts/drive-slack.svg",
                          "alt": "An arm rocked by hand while its motor's sprocket is held still: an arm that moves first has slack in its drive."}),
            check("Is its encoder tight on the shaft it reads? (The motor's own encoder: yes.)",
                  "Mark the encoder's bore and the shaft with a paint pen and move the mechanism by hand a few "
                  "times: the marks still line up. Then wiggle its cable while you watch its position in the "
                  "Systems tab.", DISABLED,
                  "The reading jumps when the mechanism hasn't moved, so the loop chases a position that isn't real.",
                  "Robot off: tighten or replace the encoder's mount and seat its cable. Then power up and check its "
                  "zero against a hard stop.",
                  None, tier=2, short="Encoder tight on its shaft",
                  figure={"src": "img/ts/paint-pen.svg", "alt": "Paint-pen marks across a pulley and its hex shaft drifting apart as the pulley slips: a loose set screw."}),
            check("Does its goal move there at a set speed and acceleration, instead of jumping?",
                  "Look in its code for a motion profile (the SPARK's MAXMotion, or WPILib's "
                  "ProfiledPIDController): it moves the goal a little each loop. Code that sends the far position in "
                  "one go has none.", LAPTOP,
                  "The goal jumps, so kP asks for full power at once: it leaps off, arrives too fast and "
                  "overshoots, and a long arm whips at the end.",
                  "Give it a profile. Start with a top speed and an acceleration it reaches easily, then raise "
                  "them a little at a time.",
                  None, tier=3, short="Goal moves on a profile"),
            check("Holding at a goal, is it quiet: no buzz or hum?",
                  "Open the Systems tab, Test it: run its step test and listen while it holds. The result says so "
                  "when it buzzes, and by how many volts.", BLOCKS,
                  "kD kicks at every encoder count, or kP is fighting slack: the output jumps back and forth "
                  "while the mechanism barely moves.",
                  "Halve kD until the buzz stops. If it still buzzes with kD at 0, halve kP. Save the gains that "
                  "hold quietly.",
                  SYSTEMS_TAB, tier=3, short="Holds without buzzing"),
            check("After a move, does it stop at its goal without swinging past and back?",
                  "Open the Systems tab, Test it, and run a step. The graph draws its position against its goal. "
                  "Passing the goal a little, once, is fine. Swinging past and back, or never settling, is not.", BLOCKS,
                  "Too much kP for its kD: it is still moving fast when it reaches the goal, so it passes it and "
                  "comes back.",
                  "Run Auto-tune in the Systems tab and save what it finds. To do it by hand, halve kP until the "
                  "swinging stops, then add kD a little at a time to brake it.",
                  SYSTEMS_TAB, tier=3, short="Stops without swinging past"),
            check("Does it stop as cleanly going down as going up? (A shooter or roller: yes.)",
                  "Open the Systems tab, Test it, and compare a move up with the same move down.", BLOCKS,
                  "Gravity has no term of its own, so kP carries the weight. Set high enough to lift it, kP is "
                  "too much on the way down, where gravity helps.",
                  "Give gravity its own term: kG for an elevator, kCos for an arm, whose weight changes with its "
                  "angle. Find it with Auto-tune. Then lower kP.",
                  SYSTEMS_TAB, tier=3, short="Same going down as up"),
            check("Does a shooter's speed hold steady, without surging up and down? (An arm or elevator: yes.)",
                  "Open the Systems tab, Test it, and watch its speed against its goal, spinning with no "
                  "game piece.", BLOCKS,
                  "The SPARK's speed reading is an average, so it runs late. The gain kP acts on that late reading: it "
                  "keeps adding power after the speed has come back, and the speed surges.",
                  "Let kV carry the speed and keep kP small: Auto-tune finds both. For a quicker reading, lower "
                  "the encoder's average depth and measurement period in its SPARK settings.",
                  SYSTEMS_TAB, tier=3, short="Shooter speed holds steady"),
        ],
    },
    {
        # Decision 703: a mechanism that gets there and can't stay: it sinks, hangs low or falls. "Doesn't get where
        # it's told" stops short on the way, and "shakes or overshoots" won't sit still. The code's two quick reads
        # first (brake mode, what the end of a move does), then what slips or broke, then the tests that hold it up.
        "id": "mechanism_sags",
        "title": "An arm or elevator sags or drops when it should hold",
        "looks_like": "It sinks when a move ends or its button is let go, hangs a little under its goal, creeps "
                      "lower through a match, or falls when the robot is disabled.",
        "note": "A disabled robot holds nothing up: brake mode only slows a fall. Lower it or prop it before you "
                "disable, and keep hands out from under it.",
        "near": ["mechanism_off", "mechanism_shaky"],      # two, so its first page fits a touch screen
        "checks": [
            check("Is every motor that drives it set to brake, not coast?",
                  "Read its code: each SPARK's settings call idleMode(IdleMode.kBrake). A second motor has a "
                  "setting of its own.", LAPTOP,
                  "In coast a motor with no output spins freely: the mechanism falls the moment the code stops "
                  "driving it, and at every disable. Brake slows that fall; it does not hold the weight.",
                  "Set brake on every motor of the mechanism in its SPARK settings. Deploy.",
                  None, tier=1, short="Motors set to brake"),
            check("When a move ends or its button is let go, does the code keep holding its position?",
                  "Read in its code how its move command ends, and the subsystem's default command. A line there "
                  "that stops the motor or sets it to 0 lets go of it.", LAPTOP,
                  "A loop holds only while something tells it to. Stop the motor at the end of a move and brake "
                  "mode is all that is left.",
                  "Give the subsystem a default command that holds its last goal, so something always holds it. "
                  "Take any stop out of the end of the move command. Deploy.",
                  None, tier=1, short="Holds after a move ends"),
            check("Robot disabled: when you lean on it, does every hub stay lined up with its shaft?",
                  "Mark the motor's pinion or first pulley across onto its shaft with a paint pen, and each hub "
                  "after it. Lean on the arm or carriage about as hard as its load pulls. The marks still line up.",
                  DISABLED,
                  "A set screw, key or clamping hub slips under the weight. The motor holds its place and the "
                  "mechanism creeps away from it, and an encoder on the motor never sees it.",
                  "Tighten the hub whose marks split: a set screw onto a flat, or a clamping hub. Then home it "
                  "again (Systems tab), since it lost its place.",
                  None, tier=2, short="Nothing slips under its weight",
                  figure={"src": "img/ts/paint-pen.svg", "alt": "Paint-pen marks across a pulley and its hex shaft drifting apart as the pulley slips: a loose set screw."}),
            check("Is its counterbalance whole: springs, gas springs or tubing attached and pulling as before? "
                  "(None fitted: yes.)",
                  "Look at both ends of each one and along its length. Lift it slowly by hand, robot disabled: it "
                  "feels as light as it used to, and the same on both sides.", DISABLED,
                  "A broken or tired spring leaves the motor carrying weight its gains were tuned without: it "
                  "hangs low and its motor runs hot.",
                  "Replace the spring or tubing, both sides alike. Then run Auto-tune in the Systems tab and save "
                  "what it finds: the old gravity term was tuned with the spring's help.",
                  None, tier=2, short="Counterbalance springs whole"),
            check("Enabled at a goal in the middle of its travel, does it stay there for ten seconds?",
                  "Open the Systems tab, Test it: run a step to the middle of its travel and watch its position "
                  "against its goal after it arrives. A steady gap under the goal, or a slow sink, is a No.", BLOCKS,
                  "With kP alone it has to sag before the loop pushes back, so it hangs under its goal. Nothing "
                  "in the loop carries the weight itself.",
                  "Give gravity its own term: kG for an elevator, kCos for an arm. Run Auto-tune in the Systems "
                  "tab to find it, and save what it finds. Leave kP alone: raising it to hide the sag brings a "
                  "shake.",
                  SYSTEMS_TAB, tier=3, short="Holds mid travel for 10 s"),
            check("Does an arm hold as well sticking out level as pointing up? (An elevator: yes.)",
                  "Open the Systems tab, Test it: hold it level, then near upright, and compare the gap under its "
                  "goal.",
                  BLOCKS,
                  "An arm's weight pulls hardest when it is level and not at all straight up. One steady push "
                  "fits one angle only: too little when level, too much when upright.",
                  "Use kCos, not kG, for an arm: the SPARK scales it with the arm's angle. Run Auto-tune in the "
                  "Systems tab: it says what zero and kCosRatio the angle needs before it sets kCos. Save what "
                  "it finds.",
                  SYSTEMS_TAB, tier=3, short="Arm holds level and upright"),
            check("Holding there, is its motor's current well under its current limit?",
                  "Open the Motors tab while it holds and read its Current. Its limit is in its SPARK settings "
                  "(smartCurrentLimit).", BLOCKS,
                  "At its limit the SPARK cuts its output back, so the mechanism sinks until less is asked of "
                  "it. Holding near the limit also cooks the motor through a match.",
                  "Carry the weight another way: a counterbalance spring, or more gear reduction, so holding "
                  "takes only a few amps. Raise the limit only inside the team's policy for that motor.",
                  {"type": "tab", "tab": "motors", "why": "its Current column, while the mechanism holds"},
                  tier=3, short="Hold current under its limit"),
            check("After ten moves up and down, back on its hard stop, does it read what it read there before?",
                  "Open the Systems tab and read its position resting on the hard stop. Run it up and down ten "
                  "times, bring it back to the stop and read it again.", BLOCKS,
                  "It lost its place on the way: a belt skipped a tooth, a hub slipped, or its encoder did. The "
                  "loop holds the number faithfully, but the number is wrong, so it sits lower each time.",
                  "Find what slipped with paint-pen marks on each pulley, each hub and the encoder, and fix "
                  "that. Then home it again. If it keeps happening, fit an absolute encoder on the joint itself: "
                  "that can't lose its place.",
                  SYSTEMS_TAB, tier=3, short="Reads its stop after ten moves"),
        ],
    },
    {
        # Decision 707: the mechanism problems were an arm, elevator or shooter that stops short, shakes or sags.
        # The part that takes the game piece in had no walk, and it is the one that fails most in a match.
        "id": "intake_jams",
        "title": "An intake or roller won't pick up, or jams",
        "looks_like": "The rollers spin but the game piece doesn't come in, it comes in part way and stops, it "
                      "sticks between two stages, or the rollers stall as soon as a piece touches them.",
        "note": "Rollers pull in whatever touches them: sleeves, hair, lanyards and fingers. Keep clear of them "
                "whenever the robot is enabled, and feed a piece in from arm's length.",
        "near": ["motor_dead", "motor_hot", "switch_wrong", "mechanism_off"],
        "checks": [
            check("Does every intake motor have a current limit within the team policy: NEO 550 20 A, NEO V1.1 "
                  "60 A, NEO 2.0 80 A, NEO Vortex 80 A?",
                  "Find smartCurrentLimit(...) in each intake SPARK's settings in its code. Read the number set "
                  "for each intake motor.", LAPTOP,
                  "With no limit, a jammed roller stalls its motor at full current, and a stall can brown the "
                  "robot out. In REV's tests a NEO 550 at 40 A burnt out in about 27 s.",
                  "Set smartCurrentLimit on every intake motor to the policy for that motor. Deploy.",
                  None, tier=1, short="Current limit fits its motor"),
            check("Does the code keep the intake running until the piece is all the way in, and stop it there?",
                  "Read the intake command in its code and see what ends it: the driver letting go of the button, "
                  "a sensor that sees the piece, or a timer.", LAPTOP,
                  "A command on a timer, or one that ends when a sensor first sees the piece's front edge, stops "
                  "the rollers with the piece half in. One that never ends pushes the piece into the next stage "
                  "and jams it there.",
                  "End the intake command on the sensor that sees the piece fully in, or run it only while the "
                  "button is held. Stop the next stage on that sensor too, if it must not take the piece yet. "
                  "Deploy.",
                  None, tier=1, short="Runs until the piece is in"),
            check("Robot disabled: are the rollers and their shafts clear, with nothing wound round them or "
                  "wedged between them?",
                  "Look along each roller and at both ends of each shaft for string, tape, a zip-tie tail, carpet "
                  "fuzz or hair wound round it. A broken bit of a game piece can be wedged in too.", DISABLED,
                  "Anything wound on a shaft works like a brake, and pulls tighter as the roller turns. It "
                  "works its way into the gap beside the bearing, where it is hard to see.",
                  "Cut it away and pull it out of the gap beside each bearing. Turn the roller by hand "
                  "afterward: it spins freely.",
                  None, tier=1, short="Nothing wound on the rollers"),
            check("Robot disabled: does each roller turn smoothly by hand, the same all the way round?",
                  "Turn each roller a full turn. Feel for a tight spot, a gritty bearing, a shaft that wobbles, "
                  "or a side plate that pinches the roller's end. Motors in brake mode drag evenly: that is fine.",
                  DISABLED,
                  "A bent shaft, a failed bearing or side plates squeezed together use up the motor's push "
                  "before any piece arrives, so the first bit of load stalls it.",
                  "Loosen the side plates' bolts and see whether the roller frees up. Replace a bent shaft or a "
                  "rough bearing. Space the plates so the roller has a little end play.",
                  None, tier=2, short="Rollers turn freely by hand"),
            check("Are the belts, bands or chain that drive the rollers whole, on their pulleys, and tight enough "
                  "not to slip?",
                  "Follow the drive from the motor to every roller. Hold one roller still and turn the one "
                  "before it by hand: nothing slips. Round belt and bands stretch with use.", DISABLED,
                  "The motor spins and a roller down the line doesn't, or it slows as soon as a piece loads it. "
                  "A stretched band slips only under load, so it looks fine spinning free.",
                  "Replace a stretched or cracked belt or band, and put any that came off back on its pulley. "
                  "Line the pulleys up, so it stays on.",
                  None, tier=2, short="Belts and bands whole"),
            check("Robot disabled: pushed in by hand, is a game piece gripped the whole way, without falling out "
                  "or needing a hard shove?",
                  "Push a piece in the way it arrives on the field: centered, then off to each side. It is "
                  "squeezed a little the whole way. Try a worn piece and a new one.", DISABLED,
                  "With too little squeeze the rollers slide on the piece; with too much they stall on it. A gap "
                  "that is right in the middle and wrong at the edges takes only a centered piece.",
                  "Move a roller or the surface it squeezes against a small step at a time, trying by hand after "
                  "each, until the piece is squeezed a little everywhere. Set the gap on the robot: the CAD gap is a "
                  "starting point. Give a roller that still slides a grippier cover.",
                  None, tier=2, short="Grips a piece pushed in by hand",
                  figure={"src": "img/ts/roller-squeeze.svg",
                          "alt": "A game piece under an intake roller three ways: too loose and it falls out, squeezed a little, and too tight to push in."}),
            check("On blocks with the intake running, does every roller turn the way that pulls a piece in?",
                  "Run the intake from its button and stand clear. Look at each roller from the side: all of "
                  "them carry a piece the same way, inward.", BLOCKS,
                  "One roller turning outward fights the others: the piece spins in place, or comes in and is "
                  "thrown back out.",
                  "Flip that motor's inverted setting in its SPARK settings. If it follows another motor, flip "
                  "the invert in its follow call instead. Deploy the code.",
                  None, tier=3, short="Every roller pulls inward"),
            check("Do the rollers keep turning while a piece goes through?",
                  "Open the Motors tab and read the intake motor's Current and its speed. Roll a piece in from "
                  "arm's length and let go of it; never follow it with a hand.", BLOCKS,
                  "The speed drops to zero while the current sits at its limit: the motor is stalled. The squeeze "
                  "is too much, or the roller is geared too fast to pull that hard.",
                  "Ease the squeeze first, as in the check of the grip by hand. If the gap is right, gear the "
                  "roller slower, so it pulls harder for the same current. Raise the current limit only within "
                  "the team policy for that motor.",
                  {"type": "tab", "tab": "motors", "why": "its Current and its speed, while a piece goes through"},
                  tier=3, short="Keeps turning with a piece in"),
            check("Does the sensor that tells the code a piece is in change every time one is? (No sensor: yes.)",
                  "Watch the sensor's value on the dashboard. Put a piece in and take it out five times: slowly "
                  "and fast, centered and off to each side.", BLOCKS,
                  "The code stops the intake, or starts the next stage, on that sensor. One that misses a piece "
                  "lets it run on into a jam; one that is stuck on stops the intake before anything comes in.",
                  "Robot disabled: aim or move the sensor so the piece always crosses it, and tighten its mount. If it reads "
                  "wrong with nothing in front of it, walk the limit switch problem: its button is below.",
                  {"type": "troubleshoot", "symptom": "switch_wrong"}, tier=3, short="Sensor sees the piece"),
        ],
    },
    {
        # Decision 709: the shooter checks were one that never reaches its speed and one whose speed surges. A
        # shooter that reaches its speed and still puts each shot somewhere else had no walk.
        "id": "shots_vary",
        "title": "Shots land in a different place each time",
        "looks_like": "Some shots land short and some long, the first is good and the next ones fall off, or "
                      "they drop lower as a match goes on. The shooter does get up to speed.",
        "note": "A shooter throws hard things fast. Everyone stands behind it or well to the side, safety "
                "glasses on, and nobody reaches in while its wheels turn.",
        "near": ["mechanism_off", "mechanism_shaky", "intake_jams", "camera"],
        "checks": [
            check("Does the code feed a piece only once the shooter wheel is at its speed?",
                  "Read in its code what the command that feeds waits for. It should be a test of the wheel's "
                  "speed against its goal, within a tolerance. A fixed wait is not that test.", LAPTOP,
                  "A piece fed while the wheel is still spinning up, or still recovering from the last shot, "
                  "leaves slow and lands short. It is the usual cause of a good first shot and poor ones after.",
                  "Make the feed wait until the wheel's speed is within a few percent of its goal. Ask the "
                  "same test before every shot of a burst. Deploy.",
                  None, tier=1, short="Feeds only at speed"),
            check("Is the wheel's speed held by a velocity loop, not run at a fixed percent or voltage?",
                  "Read in its code how the shooter is run. It should be given a speed to hold, with "
                  "ControlType.kVelocity, not set(0.7) or setVoltage(8).", LAPTOP,
                  "A fixed percent gives less speed as the battery sags through a match, and nothing pulls the "
                  "wheel back up after a shot: each shot leaves at a different speed.",
                  "Run the wheel on the SPARK's velocity loop: kV carries the speed and a small kP holds it. Find "
                  "both with the Systems tab's Auto-tune. Deploy.",
                  None, tier=1, short="Speed held by a loop"),
            check("Robot disabled: are the shooter wheels clean, round and tight on their shafts, with their "
                  "grip not worn smooth?",
                  "Turn each wheel by hand: no wobble, no flat or shiny patch. Hold the wheel and turn its "
                  "shaft: the hub does not slip.", DISABLED,
                  "A worn or dirty wheel grips each piece a different amount. A hub that slips gives the piece "
                  "less than the motor's speed, and not the same each time.",
                  "Clean the wheels' grip. Replace a wheel that is worn smooth or out of round. Tighten or "
                  "replace a hub that slips.",
                  None, tier=2, short="Wheels grip and run true"),
            check("Is the gap the piece is squeezed through the same every time: the hood or backplate tight, "
                  "nothing flexing?",
                  "Push on the hood, the backplate and the wheel's supports by hand: nothing moves. Measure the "
                  "gap at both ends of the wheel.", DISABLED,
                  "A hood or plate that flexes opens the gap by a different amount on each shot, so each piece "
                  "is squeezed, and thrown, differently.",
                  "Tighten or brace what flexes, and set the gap the same at both ends. Set it by shooting: the "
                  "CAD gap is a starting point.",
                  None, tier=2, short="Same squeeze every shot"),
            check("Are the game pieces you test with alike: none worn soft, torn or out of shape?",
                  "Sort the test pieces. Squeeze each one: set aside any that is softer, torn or out of shape.",
                  DISABLED,
                  "A worn piece squeezes more and leaves slower. Tuning with mixed pieces chases a difference "
                  "the robot did not make.",
                  "Tune with a marked set of good pieces. Then shoot the worn ones once, to see how far off a "
                  "match's worst piece lands.",
                  None, tier=2, short="Test pieces are alike"),
            check("Does every piece wait at the same place before it is fed: the same sensor or stop?",
                  "Load five pieces one at a time. Look at where each rests before the shot: the same spot, "
                  "not touching the shooter wheel.", BLOCKS,
                  "A piece that waits closer to the wheel reaches it sooner and slower, and one that touches "
                  "the wheel drags its speed down before the shot.",
                  "Stop each piece at the same sensor or hard stop, clear of the wheel. If the sensor misses "
                  "pieces or reads late, walk the limit switch problem: its button is below.",
                  {"type": "troubleshoot", "symptom": "switch_wrong"}, tier=3, short="Pieces wait at one spot"),
            check("Shooting three in a row, is the wheel back at its speed before each piece reaches it?",
                  "Open the Systems tab and watch the wheel's speed against its goal while it shoots three. It "
                  "dips at each shot and is back at the goal before the next.", BLOCKS,
                  "The wheel has not recovered when the next piece arrives, so the second and third shots "
                  "leave slower than the first.",
                  "Hold each feed until the at-speed test passes again. If the wait costs too much, a heavier "
                  "wheel dips less: add flywheel weight.",
                  {"type": "tab", "tab": "systems", "why": "the wheel's speed against its goal, while it shoots three"},
                  tier=3, short="Speed back before each shot"),
            check("Does the wheel hold its goal speed on a used battery as it does on a fresh one?",
                  "Open the Systems tab and run the shooter at its goal on a fresh battery, then on one that has "
                  "run a match. It reaches the same speed both times.", BLOCKS,
                  "The goal is more than the motor can reach once the battery sags, so late in a match the "
                  "wheel runs under its goal and shots fall short.",
                  "Start every match on a fresh battery. If shots still fall off late, lower the goal to a "
                  "speed the wheel holds on a used battery, and make up the distance with the angle.",
                  {"type": "tab", "tab": "systems", "why": "the speed the wheel holds, on each battery"},
                  tier=3, short="Holds speed on a used battery"),
            check("Does the robot shoot from the distance and the angle it was tuned at?",
                  "Mark the spot it was tuned from. Shoot five good pieces from there, square and still: they land "
                  "together. Then watch where it shoots from when it is driven.", FIELD,
                  "The shooter is the same each time; the shot differs because the robot is nearer, farther "
                  "or turned, or is still moving when it shoots.",
                  "Shoot from marked spots, stopped and square. Or set the speed and angle from the measured "
                  "distance: if a camera gives it, walk the camera problem, whose button is below.",
                  {"type": "troubleshoot", "symptom": "camera"}, tier=3, short="Shoots from where it was tuned"),
        ],
    },
    {
        "id": "pod_drifts",
        "title": "Lines up at boot, gets worse during a match",
        "looks_like": "Wheels are straight after a restart but slowly stop lining up as the "
                      "robot drives, or one goes crooked all at once.",
        "checks": [
            _powered("steer", "Did every steering controller keep its power the whole match?", STEER_LOST, STEER_BACK, 1),
            check("Is the steering pinion tight, and are the gears intact?",
                  "Robot off: draw a paint-pen line across the pinion and its shaft, drive, then look. A line that has split "
                  "means the pinion slips.", DISABLED,
                  "The motor turns without the module following.",
                  "Tighten or replace the set screw / pinion.", None, tier=2, short="Steering pinion tight",
                  figure={"src": "img/ts/paint-pen.svg", "alt": "Paint-pen marks across a pulley and its hex shaft drifting apart as the pulley slips: a loose set screw."}),
            check("Does the steering motor encoder stay within 2° of the absolute encoder while "
                  "driving?",
                  "Open the Live view while driving. Each module shows both encoders.", FIELD,
                  "The loop runs on the motor encoder, which has drifted from the truth.",
                  "Turn on encoderAutoSync in slothtune.json (resyncs whenever the modules are still). Deploy the code. Don't steer "
                  "on the absolute encoder yet: YAGSL 2026 sends the SPARK its offset in degrees, and the SPARK "
                  "takes 0 to 1 turns and refuses it. Try on blocks first.",
                  {"type": "config", "file": "slothtune.json",
                   "path": ["encoderAutoSync", "enabled"], "value": True},
                  {"monitor": ["motor_vs_absolute"], "lint": ["steer_feedback"]}, tier=3, short="Motor encoder holds driving"),
        ],
    },
    {
        "id": "wrong_after_restart",
        "title": "Wrong after a restart or a battery change",
        "looks_like": "A wheel, or the heading, is wrong straight after the robot boots, and "
                      "another restart fixes it; or it went wrong after a battery swap or repair.",
        "note": "The absolute encoder keeps its position with the power off: a restart never needs it "
                "zeroed again. A boot sets the steering motor's encoder (from the absolute one) and the "
                "gyro's zero: a bad boot shows there.",
        "checks": [
            check("Is the steering resynced from the absolute encoder after boot?",
                  "Open the Config tab and look for encoderAutoSync in slothtune.json, or steering on the absolute "
                  "encoder. Without either, YAGSL copies the absolute encoder into the NEO 550's encoder once at "
                  "boot and never looks again.",
                  DISABLED,
                  "One bad read at boot leaves that module pointing wrong until the next restart.",
                  "Turn on encoderAutoSync (resyncs whenever the modules are still). Deploy the code. "
                  "Try it on blocks first.",
                  {"type": "config", "file": "slothtune.json",
                   "path": ["encoderAutoSync", "enabled"], "value": True},
                  {"lint": ["steer_feedback"]}, tier=1, short="Steering resynced after boot"),
            check("Was the robot completely still for the first few seconds after power-on, facing "
                  "away from the driver station?",
                  "Ask whoever turned it on how the robot sat in its first seconds. The navX calibrates while the "
                  "robot sits still at boot, and the heading starts from wherever it faced.",
                  DISABLED,
                  "The gyro calibrated while moving, or zeroed facing the wrong way.",
                  "Power on with the robot still. Face it away from the driver station and press "
                  "the zero-gyro button.",
                  {"type": "troubleshoot", "symptom": "field_relative_wrong"}, tier=1, short="Still, facing away at power-on"),
            check("Is every absolute encoder reporting cleanly, its cable seated at the SPARK's "
                  "data port?",
                  "Run the Guide's Sensor health step. A loose cable reads fine some boots and not others.",
                  DISABLED,
                  "An absolute encoder drops out or reads garbage.",
                  "Robot off: reseat the cable at both ends; replace it if it is pinched or worn.",
                  {"type": "run", "test": "capture", "env": "ANY", "args": {"duration_s": 3}},
                  {"monitor": ["absolute_read_issue"]}, tier=2, short="Absolute encoders read cleanly",
                  figure={"src": "img/ts/throughbore-cable.svg", "alt": "The Through Bore encoder's cable seated fully at the SPARK MAX's adapter, beside one half-seated."}),
            check("Has nobody taken a module apart, or swapped a steering motor or encoder, since "
                  "the offsets were captured?",
                  "Ask the people who work on the modules what was taken apart or swapped since. A module put back "
                  "together can be any number of degrees out, often 180.",
                  DISABLED,
                  "The offset no longer describes that module.",
                  "Capture that module's offset again, bevel gear to the LEFT. Deploy the code.",
                  {"type": "guide", "step": "offsets"}, tier=2, short="Offsets still match modules"),
        ],
    },
    {
        "id": "no_comms",
        "near": ["after_event", "no_robot_code", "comms_drops"],      # decision 710
        "title": "The Driver Station shows no communications",
        "looks_like": "The Driver Station's Communications light stays red (on the 2027 FIRST Driver Station, Robot "
                      "Ping): it can't reach the robot at all.",
        "checks": [
            # Decision 718: the first thing to rule out is a robot that is off. The walk asked about the laptop
            # four times before it looked at the robot, and with the robot off every one of them fails.
            check("Is the robot on: the PDH's display lit and the radio's PWR light on?",
                  "Look at the robot. The main breaker's lever is pressed in, the PDH shows a voltage, and the "
                  "radio's PWR light is lit.", DISABLED,
                  "The robot is off, or the radio has no power: the battery is unplugged, the 120 A main breaker "
                  "is off or tripped, or a power lead is loose.",
                  "Plug the battery in and press the main breaker's lever in until it latches. If the PDH lights "
                  "and the radio stays dark, turn the robot off, reseat the radio's power wires at both ends and turn it "
                  "on again. Give the radio a minute "
                  "to start. If the breaker trips again, turn the robot off and look for a short before trying again.",
                  None, None, SEE_POWER, tier=1, short="Robot on, radio powered",
                  figure={"src": "img/ts/main-breaker.svg", "alt": "A 120 A main breaker tripped, its lever popped out, beside one set, pressed in until it latches."}),
            check("Is the Driver Station the same year as the robot code?",
                  "Open the Driver Station's Diagnostics tab and read its version: 26.x for 2026. 2027 code "
                  "(SystemCore) uses the FIRST Driver Station instead.", LAPTOP,
                  "A Driver Station from another year can't run this robot.",
                  "Install that year's FRC Game Tools, then its latest update (for 2027 code, the FIRST Driver "
                  "Station).", NETCHECK, {"net": ["ds-version"]}, tier=1, short="Driver Station this season's"),
            check("Is the Driver Station set to this robot's team number?",
                  "Open the Driver Station's Setup tab (the gear) and read Team Number; on the 2027 FIRST Driver "
                  "Station, its Settings tab. Test robots have their own (17451, 17452).", LAPTOP,
                  "It looks for the robot at another team's address: this robot's is 10.TE.AM.2.",
                  "Set Team Number to this robot's.", NETCHECK, {"net": ["ds-team"]}, tier=1, short="Driver Station team number"),
            check("Is this laptop on the robot's network?",
                  "Look at how the laptop is joined: a cable into the radio's DS port, or Wi-Fi on the "
                  "team's access point.", LAPTOP,
                  "Nothing reaches the robot from another network.",
                  "Join the robot's network: the radio's DS port, or the team's Wi-Fi.", NETCHECK,
                  {"net": ["robot-adapter", "wifi-other-team"]}, tier=1, short="Laptop on the robot network"),
            check("Does the laptop have a good address for this team?",
                  "Run the network check: it reads the laptop's address. A good one is automatic (DHCP) "
                  "from the radio, or 10.TE.AM.5 with mask 255.0.0.0.", LAPTOP,
                  "A leftover address (another team's, an old event's, 192.168.69.2 from setting up a radio) or "
                  "none at all (169.254.x) can't reach the robot.",
                  "Set the adapter to automatic: Settings, Network, the adapter, IP assignment: Automatic (DHCP).",
                  NETCHECK, {"net": ["ip-config", "ip-none", "ip-setup", "ip-other-team", "ip-factory"]}, tier=1, short="Laptop address right"),
            check("Is the robot radio on and linked: PWR solid, SYS solid? (Laptop on a cable into the radio, PWR solid: yes.)",
                  "Look at the radio's PWR and SYS lights. SYS blinking once a second: it can't reach the access "
                  "point (10.TE.AM.4), which only matters over Wi-Fi. SYS off with PWR on: still booting, about a minute.", DISABLED,
                  "The robot radio isn't linked. After an event it usually still has the kiosk's settings; "
                  "otherwise its team number, suffix or key differs from the access point's.",
                  "Set it again: Ethernet into its DS port, http://radio.local/, Robot Radio Mode, and the team "
                  "number, suffix and keys the access point has.", NETCHECK, {"net": ["radio-link"]}, diagram=SEE_RADIO, tier=1, short="Radio PWR and SYS solid"),
            check("Is the radio set up for this team, with current firmware?",
                  "Run the network check. The address a radio hands out tells its team (10.TE.AM.x); its "
                  "page shows its firmware.", DISABLED,
                  "A radio on its factory setting (team 1), set for another team, or on old firmware won't "
                  "connect as it should.",
                  "Configure it for your team at http://radio.local/ (Robot Radio Mode on the robot, Access Point "
                  "Mode on the one at home), with current firmware (2.0.1 or newer).", NETCHECK,
                  {"net": ["ip-other-team", "ip-factory", "radio-firmware"]}, tier=1, short="Radio set up, firmware current"),
            check("Does the robot (10.TE.AM.2) answer?",
                  "Run the network check, once the robot has been on for half a minute. The roboRIO takes "
                  "about 30 seconds to boot.", DISABLED,
                  "The radio is up but the roboRIO isn't reachable: still booting, or the Ethernet cable between "
                  "the radio's RIO port and the roboRIO is loose.",
                  "Give it half a minute to boot. If it still doesn't answer, reseat that cable at both ends.", NETCHECK, {"net": ["robot-ping"]},
                  diagram=SEE_RIO_LINK, tier=1, short="Robot answers",
                  figure={"src": "img/ts/rj45-latch.svg", "alt": "An Ethernet plug pushed into the radio or roboRIO until its latch clicks."}),
            check("Does the firewall let the Driver Station in?",
                  "Run the network check and read what it says about the firewall. Windows Firewall needs a rule "
                  "allowing the Driver Station on the robot's kind of network; an antivirus firewall can block it "
                  "too.", LAPTOP,
                  "The robot's replies are blocked.",
                  "Open Windows Security, Firewall, Allow an app through firewall, and tick Driver Station for "
                  "Private and Public. Allow it in any antivirus firewall too.", NETCHECK, {"net": ["fw-ds", "fw-other"]}, tier=1, short="Firewall lets the DS in"),
        ],
    },
    {
        # Decision 663: the deploy itself. "Deploy again and read the console" left a student alone with the red
        # text. This follows a deploy through its steps, in the order it does them.
        "id": "wont_deploy",
        "near": ["no_robot_code", "wont_enable", "no_comms"],      # decision 710
        "title": "The code won't build or deploy",
        "looks_like": "Deploy ends in red: BUILD FAILED, or it can't find the robot. Or it says it worked, and "
                      "the robot still does what the old code did.",
        "note": "A deploy is a chain: build the code, find the robot, check its image, write the program, start "
                "it. It stops at the first step that fails, and each check here is one of those steps.",
        "checks": [
            check("Does the code build with no errors?",
                  "Build the code: Deploy on this page builds first and lists each error in words. In WPILib VS "
                  "Code: Ctrl+Shift+P, then WPILib: Build Robot Code. A build needs no robot. An error line names a "
                  "file, a line number and what is wrong.", LAPTOP,
                  "The compiler found an error in the code, so nothing was sent. The robot still runs what it had.",
                  "Open the file the first error names, at its line. Fix that one error: later ones often come "
                  "from it. Build again.",
                  {"type": "deploy"}, tier=1, short="Code compiles"),
            check("Does this laptop have every library the code uses?",
                  "Read the build's error for Could not resolve, or No cached version. The first build on a "
                  "laptop, and the first after a vendor library is added or updated, downloads libraries from the "
                  "internet. The robot's network has none.", LAPTOP,
                  "A library the code needs was never downloaded to this laptop, and the robot's network can't "
                  "fetch it.",
                  "Join the internet. Build once: it may not find the robot, and that is fine. Come back to the "
                  "robot's network. Deploy.",
                  {"type": "deploy"}, tier=1, short="Libraries on this laptop"),
            check("Does the laptop reach the robot?",
                  "Look at the Driver Station's Communications light (2027: Robot Ping): it answers this soonest. "
                  "A deploy copies the code over the robot's network or its USB cable. The error says Are you "
                  "connected to the robot, and is it on?", LAPTOP,
                  "The laptop isn't on the robot's network or cable, or the robot is off.",
                  "Join the robot's network, or plug the USB cable into the robot. If Communications is still red, "
                  "that is its own problem: open it below.",
                  {"type": "troubleshoot", "symptom": "no_comms"}, {"net": ["robot-ping"]}, tier=1,
                  short="Laptop reaches the robot"),
            check("Is the team number in the code this robot's?",
                  "Read the team number in the code's .wpilib/wpilib_preferences.json: a deploy looks for the "
                  "robot by it. With another robot's number it looks in the wrong place, even on a good connection. "
                  "Deploy on this page names the team before it starts.", LAPTOP,
                  "The code holds another team number, so the deploy looks for a robot that isn't there.",
                  "In WPILib VS Code press Ctrl+Shift+P and run WPILib: Set Team Number. Enter this robot's "
                  "number. Deploy.",
                  {"type": "deploy"}, tier=1, short="Team number is this robot's"),
            check("Is the roboRIO's image the same year as the code?",
                  "Run the network check once connected: it reads the image from the robot (on the 2027 FIRST "
                  "Driver Station, its Reporting tab lists the robot's versions). A deploy reads the image first and "
                  "stops when it isn't one this year's WPILib accepts.", DISABLED,
                  "Code for one year doesn't deploy to another year's image.",
                  "Image the roboRIO with the roboRIO Imaging Tool from that year's FRC Game Tools. On a "
                  "SystemCore (2027), update its image from its own web page, or with Limelight Hardware Manager.", NETCHECK,
                  {"net": ["robot-image"]}, tier=1, short="roboRIO image this season's"),
            check("Does the deploy run to its end without stopping part way?",
                  "Watch the deploy to its last line: BUILD SUCCESSFUL is the last thing it says. A deploy stops "
                  "the robot's program, writes the new one and starts it. A cable or link that drops while it writes "
                  "leaves part of the new code on the robot.", DISABLED,
                  "The link to the robot dropped while the code was being written.",
                  "Check both ends of the cable, or move the laptop closer to the radio. Deploy again: a deploy "
                  "that ends well replaces everything. If the link keeps dropping, that is its own problem: open it "
                  "below.",
                  {"type": "troubleshoot", "symptom": "comms_drops"}, tier=2, short="Deploy runs to the end"),
            check("After a deploy that ends well, does Robot Code turn green, and does the robot do what the new "
                  "code says?",
                  "Wait 10 to 20 seconds after the deploy and look at Robot Code on the Driver Station: green "
                  "means the code started. A change that doesn't show means another copy of the code was deployed: "
                  "VS Code deploys the folder it has open.", DISABLED,
                  "The new code stopped as it started, or the deploy came from another folder than the one you "
                  "changed.",
                  "Robot Code red: open the problem below, which starts at the code's first seconds. Robot Code "
                  "green and the change isn't there: read the folder's name in VS Code's title bar, save every "
                  "file, and deploy from that one.",
                  {"type": "troubleshoot", "symptom": "no_robot_code"}, tier=3, short="New code is what runs",
                  figure=DS_LIGHTS),
        ],
    },
    {
        "id": "no_robot_code",
        "near": ["wont_deploy", "wont_enable", "no_comms"],      # decision 710
        "title": "Communications, but no robot code",
        "looks_like": "Communications is green but Robot Code stays red.",
        "checks": [
            # Decision 499: the one real session of this problem was a start held by controllers that didn't
            # answer, and "deploy again" was the wrong fix for it. It is first so that its evidence opens the page.
            check("Does every motor controller answer as the code starts?",
                  "Run the network check: it reads the Driver Station's console lines from the last session. The "
                  "console names any controller that doesn't answer as the code starts (REVLib says its CAN ID timed "
                  "out). On the robot, a controller that is off the CAN bus shows it on its status light.", DISABLED,
                  "The code is on the roboRIO and running, but it hasn't finished starting. It waits and tries "
                  "again for each setting it sends a controller that doesn't answer, which can take minutes.",
                  "Get each one back on the CAN bus: its power, its CAN plugs, and the chain before it (several at "
                  "once is most often one break in the chain). Then restart the robot code from the Driver Station, "
                  "not by deploying again: the code is already there.", NETCHECK,
                  None, SEE_CAN, tier=1, short="Controllers answer at startup"),
            check("Is the robot code deployed and running?",
                  "Run the network check. When the code runs, its NetworkTables port (5810) answers; a crash at "
                  "startup shows in the robot's messages here and in the console (RioLog).", DISABLED,
                  "There's no code on the roboRIO, or it crashed at startup.",
                  "Deploy again. If the deploy fails, that is its own problem: open The code won't build or "
                  "deploy. If it ends well and leaves Robot Code red, the code stops as it starts: read the error in "
                  "the robot's messages here.", NETCHECK, {"net": ["nt4"]}, tier=1, short="Robot code running",
                  figure=DS_LIGHTS),
            check("Is the roboRIO's image the same year as the code?",
                  "Run the network check once connected: it reads the image from the robot (on the 2027 FIRST "
                  "Driver Station, its Reporting tab lists the robot's versions).", DISABLED,
                  "Code for one year doesn't run on another year's image.",
                  "Image the roboRIO with the roboRIO Imaging Tool from that year's FRC Game Tools. On a "
                  "SystemCore (2027), update its image from its own web page, or with Limelight Hardware Manager.", NETCHECK,
                  {"net": ["robot-image"]}, tier=1, short="roboRIO image this season's"),
            check("Is the Driver Station the same year as the robot code?",
                  "Open the Driver Station's Diagnostics tab and read its version: 26.x for 2026. 2027 code "
                  "(SystemCore) uses the FIRST Driver Station instead.", LAPTOP,
                  "A Driver Station from another year can't run this robot.",
                  "Install that year's FRC Game Tools, then its latest update (for 2027 code, the FIRST Driver "
                  "Station).", NETCHECK, {"net": ["ds-version"]}, tier=1, short="Driver Station this season's"),
            check("Does the firewall let the Driver Station in?",
                  "Run the network check and read what it says about the firewall. Sloth Tune connecting "
                  "fine while the Driver Station shows no code points here.", LAPTOP,
                  "The robot's status replies to the Driver Station are blocked.",
                  "Open Windows Security, Firewall, Allow an app through firewall, and tick Driver Station for "
                  "Private and Public.", NETCHECK, {"net": ["fw-ds", "fw-other"]}, tier=1, short="Firewall lets the DS in"),
        ],
    },
    {
        "id": "comms_drops",
        "title": "The robot keeps losing communication",
        "looks_like": "Communications goes red for a moment, the robot stops, then it comes back.",
        "checks": [
            check("Is the radio's firmware current?",
                  "Run the network check: it reads the radio's version. The radio's own page shows it "
                  "too.", DISABLED,
                  "Older firmware has known link problems. The 2026 events required 2.0.0 or newer, and their kiosk 2.0.1.",
                  "Update it from Vivid-Hosting's releases on its page (about 3 minutes; don't cut its power).",
                  NETCHECK, {"net": ["radio-firmware"]}, tier=1, short="Radio firmware current"),
            check("At home, is the laptop on a cable to the access point, not 2.4 GHz Wi-Fi?",
                  "Look at how the laptop is joined to the access point. 2.4 GHz is for checking things; it is "
                  "slow in a busy building. The Driver Station's log shows packet loss and trip time.", LAPTOP,
                  "Busy 2.4 GHz Wi-Fi drops packets.",
                  "Plug the laptop into the access point radio's network by Ethernet.", NETCHECK,
                  {"net": ["dslog-loss", "dslog-trip"]}, tier=1, short="Laptop on a cable at home"),
            check("Is Windows kept from pausing the network adapter?",
                  "Open Device Manager, the adapter, Power Management: 'Allow the computer to turn off this "
                  "device' is unticked, and the laptop is plugged in.", LAPTOP,
                  "Windows pauses the adapter to save power, and the link drops.",
                  "Untick that box, and use the Best performance power mode while driving.", None, tier=1, short="Adapter never paused"),
            check("Are the radio's power and Ethernet connections tight?",
                  "Wiggle each one with the robot on and watch the radio's lights. The Driver Station's log "
                  "(Check the networks reads it) shows each drop; the robot's own match log shows its radio "
                  "going quiet.", DISABLED,
                  "A loose connection drops the link whenever the robot is bumped.",
                  "Robot off: reseat and secure them, with strain relief on the cables.", NETCHECK,
                  {"net": ["dslog-drops", "robotlog-radio"]},
                  diagram=SEE_RADIO, tier=2, short="Radio power, Ethernet tight",
                  figure={"src": "img/ts/rj45-latch.svg", "alt": "An Ethernet plug pushed into the radio or roboRIO until its latch clicks."}),
            check("Does the battery stay above the brownout voltage while driving, with no brownouts in the log?",
                  "Watch the battery's voltage in the Live view while driving. The Driver Station's log "
                  "records each brownout.", FIELD,
                  "A sagging battery browns the robot out.",
                  "Charge or swap it.", NETCHECK, {"net": ["dslog-brownout"]}, tier=3, short="Battery holds under load"),
        ],
    },
    {
        "id": "after_event",
        "near": ["no_comms", "comms_drops"],      # decision 710
        "title": "Back from an event, it won't connect at home",
        "looks_like": "It worked at the competition; at the shop the Driver Station can't reach it.",
        "checks": [
            check("Has the robot radio linked to the access point (SYS solid)?",
                  "Look at the robot radio's SYS light. Blinking once a second means it can't reach the "
                  "access point (10.TE.AM.4).", DISABLED,
                  "The event's kiosk set the robot radio for the event's network, so it can't link to your access "
                  "point.",
                  "Plug Ethernet into the robot radio's DS port and open http://radio.local/ (or 192.168.69.1 with "
                  "the laptop at 192.168.69.2). Set Robot Radio Mode, your team number, and the suffix and keys your "
                  "access point uses. Press Configure.", NETCHECK, {"net": ["radio-link"]}, diagram=SEE_RADIO, tier=1, short="Radio linked: SYS solid"),
            check("Is the access point radio on its wall adapter, not a battery?",
                  "Look at the access point radio's lights and at what powers it. PWR solid with SYS, "
                  "2.4G and 6G all blinking fast means it found battery power: its Wi-Fi stays off.", DISABLED,
                  "An access point radio refuses to run its Wi-Fi on a battery.",
                  "Power it from its wall adapter (PoE), then power cycle it.", None, tier=1, short="Access point on wall power"),
            check("Is the laptop back on automatic (DHCP), or 10.TE.AM.5?",
                  "Run the network check: it reads the laptop's address. Addresses set by hand at the event "
                  "can stay behind.", LAPTOP,
                  "A leftover address can't reach the robot at home.",
                  "Set the adapter to automatic: Settings, Network, the adapter, IP assignment: Automatic (DHCP).",
                  NETCHECK, {"net": ["ip-config", "ip-setup", "ip-other-team"]}, tier=1, short="Laptop back on automatic"),
            check("Is the Driver Station still set to this robot's team number?",
                  "Open the Driver Station's Setup tab (the gear) and read Team Number; on the 2027 FIRST "
                  "Driver Station, its Settings tab.", LAPTOP,
                  "It looks for another team's robot.",
                  "Set Team Number to this robot's.", NETCHECK, {"net": ["ds-team"]}, tier=1, short="Driver Station team number"),
            check("Is the radio's firmware what the event left it on, and current?",
                  "Run the network check: it reads the radio's version. Events update radios; a radio "
                  "that skipped the kiosk may be older.", DISABLED,
                  "Older firmware than the access point's can fail to link.",
                  "Update both radios to the same current firmware (2.0.1 or newer).", NETCHECK,
                  {"net": ["radio-firmware"]}, tier=1, short="Radio firmware current"),
        ],
    },

    # ------------------------------------------------------------- the flow chart's own (decision 118)
    # The FRC mentor review's checks, and the driving and sensor problems Stuart asked for: REV
    # hardware only. Each opens from "What is the robot doing?" (ENTRY, below).
    {
        "id": "wont_enable",
        "near": ["no_robot_code", "nothing_moves", "wont_deploy"],      # decision 710
        "title": "Code runs, but it won't enable",
        "looks_like": "The Driver Station shows communications and robot code, but Enable does nothing, "
                      "or it disables again at once.",
        "checks": [
            check("Is the robot free of an E-stop (the roboRIO's Comm light not blinking red)?",
                  "Look at the roboRIO's Comm light, or the Driver Station's messages.", DISABLED,
                  "An E-stop holds until the robot code restarts. The space bar on the Driver Station "
                  "laptop is the emergency stop, from any window: a space typed into a chat is enough.",
                  "Restart the robot code: the Driver Station's Diagnostics tab, Restart Robot Code, about 20 s. "
                  "If it is still E-stopped, Reboot roboRIO on the same tab. On the 2027 FIRST Driver Station, hold "
                  "Esc and I for a second to clear the E-stop (or Settings, Restart Robot Code). Then enable.",
                  None, None, SEE_RIO_LEDS, tier=1, short="Not E-stopped"),
            check("Are the Driver Station's Communications and Robot Code lights both green?",
                  "Look at the three lights on the Driver Station's left; on the 2027 FIRST Driver Station, Robot "
                  "Ping, Connection and Robot Code in its status pane.", LAPTOP,
                  "No robot code to enable: see 'Communications, but no robot code'.",
                  "Open that problem.", {"type": "troubleshoot", "symptom": "no_robot_code"},
                  tier=1, short="Comms and Robot Code green",
                  figure=DS_LIGHTS),
            check("Is the battery at 12.5 V or more at rest?",
                  "Read the Driver Station's voltage with the robot disabled.", DISABLED,
                  "A flat battery browns the robot out as soon as anything pulls current.",
                  "Swap in a charged battery.", None, None, SEE_POWER,
                  tier=1, short="Battery 12.5 V at rest"),
            check("Enabled, does the robot code keep running: Robot Code stays green, no exception in "
                  "the RioLog?",
                  "On blocks, deadman ready: enable, then watch Robot Code and the RioLog.", BLOCKS,
                  "The code throws as it enables (teleopInit, or a command it starts), so it "
                  "restarts and the robot disables.",
                  "Read the exception in the RioLog. Fix that line. Deploy the code.", None,
                  tier=3, short="Code survives Enable"),
        ],
    },
    {
        "id": "nothing_moves",
        "near": ["wont_enable", "no_robot_code", "motor_dead"],      # decision 710
        "title": "Enables, but nothing moves",
        "looks_like": "It enables without complaint, but no wheel turns and nothing moves: it doesn't "
                      "drive at all.",
        "checks": [
            check("Is the battery at 12.5 V or more at rest?",
                  "Read the Driver Station's voltage with the robot disabled.", DISABLED,
                  "A flat or tired battery.", "Swap in a charged battery.", None, None, SEE_POWER,
                  tier=1, short="Battery 12.5 V at rest"),
            check("Is the robot powered: the roboRIO's Power light green and the PDH lit?",
                  "Look at the roboRIO and the PDH's display.", DISABLED,
                  "The 120 A main breaker is off or tripped, or a battery lead is loose.",
                  "Reset the main breaker. If it trips again, turn the robot off and look for a short "
                  "before trying again.", None, None, SEE_POWER, tier=1, short="roboRIO and PDH powered",
                  figure={"src": "img/ts/main-breaker.svg", "alt": "A 120 A main breaker tripped, its lever popped out, beside one set, pressed in until it latches."}),
            check("Is the driver's controller on Driver Station port 0, and do its sticks move on the "
                  "USB tab (the Gamepad tab in 2027)?",
                  "Open the Driver Station's USB tab and move a stick: drag the controllers to reorder them. The "
                  "2027 FIRST Driver Station's Gamepad tab works the same, and its Locked box keeps a controller on "
                  "its port.", LAPTOP,
                  "The controller is on another port, so the code reads sticks that never move.",
                  "Drag it to port 0 (the deadman's to port 1).", None,
                  tier=1, short="Controller on port 0"),
            check("Does every SPARK answer on CAN, with no faults?",
                  "Open the Live view, or the session's controllers step: a SPARK the robot can't hear is missing "
                  "there. Its light blinking orange and yellow, slowly, is a CAN fault.", DISABLED,
                  "A break in the CAN chain: every SPARK past it is silent.",
                  "Wiggle along the chain to find it, robot disabled; then, robot off, reseat or "
                  "recrimp that plug.", None, {"monitor": ["faults"]}, SEE_CAN,
                  tier=2, short="Every SPARK on CAN",
                  figure={"src": "img/ts/can-break.svg", "alt": "A CAN chain from the roboRIO through three SPARKs to the PDH, the signal stopping at a loose plug; the devices past it are not heard."}),
            check("Robot off, does a meter across CAN High and CAN Low read about 60 ohms?",
                  "Unplug the battery. Set the meter to ohms and put one probe on CAN High (yellow), the other on CAN Low (green), at a SPARK's CAN plug or the PDH's CAN terminals.", DISABLED,
                  "About 120 ohms: the meter sees only one end (the PDH's TERM switch is off, or the chain is broken between "
                  "the meter and an end). About 40: one "
                  "terminator too many. No reading: the meter reaches neither end.",
                  "Give the bus exactly two 120-ohm ends: the roboRIO and the PDH with TERM on.",
                  None, None, SEE_CAN, tier=2, short="CAN reads 60 ohms, robot off"),
            check("Is every SPARK powered: its light on, its PDH breaker seated, its Powerpoles "
                  "clicked together?",
                  "Look at each SPARK's light; the Wiring tab says which PDH port feeds it.", DISABLED,
                  "No power to those controllers: a tripped or unseated breaker, or a half-seated "
                  "Powerpole.",
                  "Robot off, then reseat the breaker and push the Powerpoles together until they click.",
                  None, None, SEE_FEED, tier=2, short="Every SPARK powered",
                  figure={"src": "img/ts/pdh-channel.svg", "alt": "A REV PDH channel with its breaker lifted and the light red, beside a seated breaker with the light off."}),
        ],
    },
    {
        # Decision 661: the controls themselves. Every other problem starts at the robot; this one follows a
        # press from the controller to the command, the way the Driver Station and WPILib pass it along.
        "id": "button_wrong",
        "title": "A button or stick does nothing, or does the wrong thing",
        # Decision 703: its own close-by list. A stick that does the wrong thing is closest to a robot that goes
        # the wrong way, which sits in another branch; the LEDs and a hot motor are not close to it at all.
        "near": ["motor_dead", "mechanism_off", "nothing_moves", "robot_wrong_direction"],
        "looks_like": "You press a button and its mechanism doesn't run, or something else does. Or one stick or "
                      "trigger does nothing, while the rest of the robot works.",
        "note": "Follow the press along its path: the controller, the laptop, the port the code reads, the "
                "binding, the command, then the mechanism. Each check is one step of that path.",
        "checks": [
            check("Does the Driver Station list the controller?",
                  "Open the Driver Station's USB tab (the Gamepad tab in 2027): it lists every controller on the "
                  "laptop. In 2026, pressing a button on one turns its name green there, which tells two alike "
                  "apart.", LAPTOP,
                  "The laptop doesn't see the controller: a loose or worn USB cable, a hub with no power, or a "
                  "wireless controller that is asleep. The Driver Station also looks for a newly plugged-in "
                  "controller by itself only while the robot is disabled.",
                  "Robot disabled: plug it straight into the laptop. Make the Driver Station look again: Rescan on "
                  "that tab or F1 in 2026, the left Ctrl key in 2027. If it is still not listed, try another cable, then "
                  "another controller.",
                  None, tier=1, short="Laptop sees the controller"),
            check("Is each controller on the port the code reads it from?",
                  "Find where the code makes each controller: new CommandXboxController(0) reads port 0. Compare "
                  "it with the USB tab, which numbers its list from 0 at the top.", LAPTOP,
                  "A controller is on a port the code doesn't read, or two have traded places, so the code reads "
                  "buttons nobody is pressing.",
                  "Drag each controller to its port on that tab: dragging also locks it there, shown by an "
                  "underline, so plugging it in again doesn't move it. To lock one that is already on its port, "
                  "double-click it (2027: check its Locked box).",
                  None, tier=1, short="Controller on the code's port"),
            check("Is the controller in the mode the code expects? (An Xbox controller has no switch: yes.)",
                  "Turn the controller over: a Logitech F310 has a switch on its underside. X is the mode WPILib's "
                  "XboxController reads. On D its triggers are plain buttons and its buttons have other numbers. Its "
                  "MODE light should be off: lit, the D-pad and the left stick trade places.", LAPTOP,
                  "The controller is in the other mode, so the button the code reads is a different button on it.",
                  "Robot disabled: slide the switch to X, and press MODE until its light is off. Then check its "
                  "port again: a controller that changes mode is listed as a new one.",
                  None, tier=1, short="Controller in X mode"),
            check("Does the button, stick or trigger itself work?",
                  "Open the Joysticks tab, with the controller plugged into this laptop, and work each control. A "
                  "button lights while it is held, a stick should reach its edge every way, and a trigger should "
                  "travel all the way.", LAPTOP,
                  "That button, stick or trigger is worn out. The rest of the controller can still work.",
                  "Swap in another controller, and mark the worn one so it doesn't come back.",
                  {"type": "tab", "tab": "controllers", "why": "it lights each button as you press it and measures each stick, with no robot needed"},
                  tier=2, short="The button itself works"),
            check("Is that button bound in the code to what you expect?",
                  "Find the button's line in the code, most often in Robot or RobotContainer. "
                  "With controller.a().onTrue(...) a command starts once for each press. With whileTrue(...) it runs only "
                  "while the button is held. With toggleOnTrue(...) it starts on one press and stops on the next.", LAPTOP,
                  "The button is bound to something else or to nothing, or bound the other way: onTrue where "
                  "whileTrue was meant.",
                  "Change the binding. Deploy. Try it with the robot on blocks.",
                  None, tier=2, short="Button bound as you expect"),
            check("When you press it, does its command start, and run as long as it should?",
                  "Robot on blocks, enabled: press the button, then disable. Match log, at the right, draws each "
                  "command as a bar beside the motors and the errors: press Read again there.", BLOCKS,
                  "No bar: the press never reached a command. A bar an instant long: the command says it is "
                  "finished as soon as it starts. A bar cut short: another command that needs the same subsystem "
                  "took over, or its default command did.",
                  "Give an instant one an end that waits for the job: until(...) with its sensor. For one cut "
                  "short, find the other command that uses that subsystem: a subsystem runs one command at a time. "
                  "Deploy the code.",
                  None, tier=3, short="Its command runs when pressed"),
            check("Run another way, does the mechanism do its job?",
                  "Run it from Sloth Tune and not from the button: Motors, or Systems for an arm, an elevator or "
                  "a shooter.", BLOCKS,
                  "The controls are fine. The fault is in the mechanism: its motor, its wiring or its settings.",
                  "Go on with 'A motor does nothing, or runs weak or rough'.",
                  {"type": "troubleshoot", "symptom": "motor_dead"}, tier=3, short="Mechanism works another way"),
        ],
    },
    {
        "id": "always_robot_centric",
        "title": "Always robot-centric, never field-centric",
        "looks_like": "Forward on the stick always drives the way the robot faces, not away from the "
                      "driver station, however the robot is turned.",
        "checks": [
            check("Does the drive command ask for field-relative driving?",
                  "Read the default drive command in the code: YAGSL's driveFieldOriented(...), or drive(..., "
                  "fieldRelative true, ...). With false in drive(...), or speeds handed straight to drive(), it is "
                  "robot-centric.",
                  LAPTOP,
                  "The code drives robot-centric, on purpose or by mistake.",
                  "Use driveFieldOriented, or pass true for field-relative.", None,
                  tier=1, short="Drive command is field-relative"),
            check("If a button switches to robot-centric, is it off, and does it start off?",
                  "Look in RobotContainer for a robot-centric toggle (often a bumper). A toggle that starts "
                  "on robot-centric, or a whileTrue on a stuck button, keeps it there.", LAPTOP,
                  "The button, or its starting value, keeps the robot robot-centric.",
                  "Start on field-relative, and bind a held robot-centric button with whileTrue so letting "
                  "go returns to field-relative.", None,
                  tier=1, short="Robot-centric button is off"),
            check("Is the heading zeroed only when you ask, never every loop?",
                  "Search the code for zeroGyro, zeroHeading and resetPose. One inside periodic(), inside "
                  "the drive command's execute(), or on a button bound with whileTrue runs every 20 ms.",
                  LAPTOP,
                  "The heading is reset all the time, so forward is always wherever the robot faces: "
                  "exactly robot-centric.",
                  "Call it once: from a button bound with onTrue, or at the start of auto.", None,
                  tier=1, short="Heading zeroed only on request"),
            check("Turning the robot by hand, does the heading change?",
                  "Robot disabled, on the floor: push it round by hand and watch the heading in the Live view.",
                  DISABLED,
                  "The gyro isn't reporting: a heading stuck at 0 makes field-relative drive exactly like "
                  "robot-centric.",
                  "See 'The gyro isn't working': its cable and CAN ID, its light, and that swervedrive.json "
                  "names the gyro it really is.", {"type": "troubleshoot", "symptom": "gyro"},
                  tier=2, short="Heading changes turned by hand"),
            check("Where the code turns field speeds into robot speeds itself, does it use the robot's heading?",
                  "Look in the code for ChassisSpeeds.fromFieldRelativeSpeeds(..., angle): the angle should be the "
                  "drive's own heading (getHeading() or getPose().getRotation()), not new Rotation2d() or 0.", LAPTOP,
                  "A fixed angle of 0 makes field-relative the same as robot-centric.",
                  "Pass the drive's current heading.", None,
                  tier=2, short="Uses the robot's heading"),
            check("Zeroed facing away, then turned 90° by hand, does forward still drive away from the "
                  "driver station?",
                  "Zero the gyro with the robot facing away, turn it 90° by hand, then push the stick "
                  "forward slowly, on the floor.", FIELD,
                  "Something above is still robot-centric, or the gyro turns the wrong way.",
                  "Work back up this list; if forward is right but turning is flipped, see 'Goes the wrong way "
                  "for the stick'.",
                  {"type": "troubleshoot", "symptom": "robot_wrong_direction"},
                  tier=3, short="Forward stays away, turned 90°"),
        ],
    },
    {
        "id": "creeps_when_idle",
        "title": "Creeps or drifts with the sticks let go",
        "looks_like": "Nobody is touching the sticks, and the robot slowly rolls, slides one way, or a "
                      "wheel keeps turning.",
        "checks": [
            check("Let go, do both drive sticks read 0 on the Driver Station?",
                  "Open the Driver Station's USB tab (the Gamepad tab on the 2027 Driver Station) and watch each "
                  "axis with nobody touching it.", LAPTOP,
                  "A stick rests a little off center, and the code drives that slowly.",
                  "Add a deadband of 0.08 to 0.1 on each axis in the code, or swap in a new controller. "
                  "Deploy the code if you changed it.",
                  {"type": "tab", "tab": "controllers", "why": "hands off, it measures how far each stick rests from center"},
                  tier=1, short="Sticks read 0 let go"),
            check("Does every stick get a deadband where it enters the drive command?",
                  "Look in the drive command for MathUtil.applyDeadband on getLeftY(), getLeftX() and "
                  "getRightX().", LAPTOP,
                  "Any stick drift at all moves the robot.",
                  "Add a deadband (0.08 to 0.1) to each, then square it, keeping its sign. Deploy the code.", None,
                  tier=1, short="Every stick has a deadband"),
            check("Are the drive motors in brake mode while the robot is enabled?",
                  "Look in the code for YAGSL's setMotorBrake(true) when enabled, or read each SPARK's idle mode "
                  "in the code or the REV Hardware Client.", DISABLED,
                  "Coast mode lets it roll on a slope or keep going after a push.",
                  "Set brake while enabled; coast only while disabled, so it can be pushed by hand.", None,
                  tier=1, short="Brake mode when enabled"),
            check("With the sticks let go, does every drive motor read 0 speed?",
                  "Open the Live view with the robot enabled on blocks, nobody touching the controller, and "
                  "read each drive motor's speed.", BLOCKS,
                  "A module is still told to drive: another command (an aim or auto command) never "
                  "ended, or a controller answers on another module's CAN ID.",
                  "Check that command's isFinished and its button binding (onTrue, not toggleOnTrue). Fix the one that "
                  "is wrong. Deploy the code. If no command is still running, see 'A motor does nothing' for the CAN ID.",
                  {"type": "tab", "tab": "live", "why": "each motor's speed with the sticks let go"},
                  tier=2, short="Every wheel stops let go"),
            check("Sticks let go, does it hold its heading without turning?",
                  "Enable on the floor, let go of the sticks and watch the robot's heading.", FIELD,
                  "It turns rather than slides.",
                  "See 'Turns or curves when it shouldn't'.", {"type": "troubleshoot", "symptom": "wont_drive_straight"},
                  tier=3, short="Holds its heading let go"),
        ],
    },
    {
        "id": "cuts_out",
        "title": "Stutters, browns out or reboots",
        "looks_like": "It drives, then stutters, stops for a moment, loses communication or reboots, often when "
                      "driving hard or after a bump.",
        "checks": [
            check("Is the battery at 12.5 V or more at rest?",
                  "Read the Driver Station's voltage with the robot disabled.", DISABLED,
                  "A tired battery sags below brownout under load.",
                  "Swap in a charged battery; grade the team's batteries (Battery chip).", None, None,
                  SEE_POWER, tier=1, short="Battery 12.5 V at rest"),
            check("Is four times the drive current limit sensible for a 120 A main breaker: no 'could sag' and no "
                  "'above where the wheels slip' line in the Config tab's check?",
                  "Open the Config tab and read its check. It estimates where the wheels slip, and the "
                  "lowest voltage these limits allow.", DISABLED,
                  "Four drive motors at a high limit draw far more than the breaker and the battery sustain.",
                  "Lower the drive current limit " + LIMIT_AT + ": the check's line gives a number. Deploy the code.", None,
                  {"lint": ["drive_current_over_traction", "brownout_budget"]}, tier=1, short="Drive limits fit 120 A breaker"),
            check("Did the robot code keep running: no crash in the Driver Station's last log?",
                  "Run the network check. It reads the Driver Station's last log; a crash is listed with "
                  "the robot's messages.", LAPTOP,
                  "A crash stops every motor until the code starts again: from the field it looks "
                  "like a reboot, with the battery fine.",
                  "Read the crash's first lines: the exception names the file and the line. Fix that. Deploy the code.",
                  NETCHECK, {"net": ["dslog-crash"]}, tier=1, short="Robot code kept running"),
            check("Robot off, is the battery's SB50 latched and is every battery lug tight?",
                  LUGS_HOW, DISABLED,
                  "A loose connector or lug opens under load or on a bump: the whole robot browns out "
                  "or reboots.",
                  LUGS_FIX, None, None, SEE_POWER,
                  tier=2, short="SB50 latched, lugs tight",
                  figure={"src": "img/ts/sb50-wiggle.svg", "alt": "A half-mated SB50 wiggled while the battery voltage flickers, then pushed fully home and steady at 12.6 V."}),
            check("Robot off, is every Powerpole pair slid together flush, each contact clicked into its housing?",
                  "Push each Powerpole pair on the SPARK power and motor leads together, and tug each wire. A "
                  "contact that pushes back into its housing wasn't clicked in.", DISABLED,
                  "A contact sitting back, or a pair half-mated, opens on a bump or under load: that "
                  "SPARK browns out.",
                  "Robot off: push the contact in until it clicks (crimp it again if it won't), slide the pair "
                  "together on its dovetails until flush. Use 12 AWG wire on a 40 A breaker.",
                  None, None, None, tier=2, short="Powerpoles clicked and flush",
                  figure={"src": "img/ts/powerpole-seat.svg", "alt": "A red and black Powerpole pair slid together until flush, and a contact not clicked into its housing."}),
            check("Robot off, is every wire at the PDH clamped: lever down, bare copper only, one wire each?",
                  "Tug each wire at the PDH. Channels 0-19 strip 0.5 in; the main input 0.75 in.", DISABLED,
                  "A lever left up, insulation under the clamp or splayed strands lose contact under "
                  "load: that channel's device resets, or the whole robot browns out at the main input.",
                  "Robot off: lever up, strip to length, insert fully, lever down, tug. Put one wire in each "
                  "terminal (R618).",
                  None, None, None, tier=2, short="PDH terminals clamped",
                  figure={"src": "img/ts/wago-pdh.svg", "alt": "A REV PDH lever terminal: lever up, insert the wire stripped 0.5 in, lever down, tug; the lever left up, insulation under the clamp and splayed strands are wrong."}),
            check("Robot off, are the roboRIO's CAN wires, the radio's 12 V wires and the Canandgyro's "
                  "wires held in their push-button terminals, one wire per hole?",
                  "Tug each: they mustn't move. Look at each: stripped about 5/16 in, no whiskers outside the hole.", DISABLED,
                  "A wire loose at the roboRIO's CAN terminal drops the whole bus. One at the radio's "
                  "input reboots the radio, and the link drops. One at the Canandgyro loses the heading.",
                  "Robot off: hold the button down, insert the wire fully, release, tug. Put one wire in each hole "
                  "(R716).",
                  None, None, None, tier=2, short="Push-button terminals held",
                  figure={"src": "img/ts/weidmuller.svg", "alt": "A Weidmüller push-button terminal: press, insert the stripped wire fully, release, tug; whiskers, clamped insulation and two wires in one hole are wrong."}),
            check("Robot off, is every ferrule full: all strands inside the sleeve, crimped square?",
                  "Look at the radio PoE adapter's leads into PDH 20-22, and at any stranded wire in a lever or "
                  "push-button terminal.", DISABLED,
                  "A stray strand shorts to the next terminal; a loose ferrule pulls out: the radio or "
                  "the roboRIO reboots.",
                  "Robot off: cut it off, strip again, all strands into a ferrule of the right size, crimp "
                  "square.",
                  None, None, None, tier=2, short="Ferrules full, crimped square",
                  figure={"src": "img/ts/ferrule.svg", "alt": "Every strand into a ferrule's sleeve and crimped square; strands outside or a crushed ferrule are wrong."}),
            check("Are the CAN plugs latched: each 2-pin Molex SL joint locked, each SPARK's JST-PH clip "
                  "caught, yellow to yellow and green to green?",
                  "Look at every CAN joint along the chain; a gentle tug mustn't move one.", DISABLED,
                  "A plug not caught works loose: every device past it drops off CAN.",
                  "Robot off: push each plug until its clip or latch catches; match the colors on both halves.",
                  None, None, SEE_CAN, tier=2, short="CAN plugs latched",
                  figure={"src": "img/ts/jst-molex.svg", "alt": "A JST-PH plug pushed into the SPARK MAX until its clip catches, and a Molex SL pair latched with yellow to yellow, green to green."}),
            check("Is every wire at least as thick as its breaker needs?",
                  "Read the AWG printed on the insulation against the breaker on its PDH channel. A smaller AWG "
                  "number is a thicker wire.", DISABLED,
                  "A wire thinner than its breaker heats and sags the voltage under load, and fails "
                  "inspection.",
                  "Robot off: replace it with the gauge the 2026 Game Manual's R622 table gives for that breaker, "
                  "or a thicker one.",
                  None, None, None, tier=2, short="Wire gauge fits each breaker",
                  figure={"src": "img/ts/wire-gauge-chart.svg", "alt": "The smallest wire for each breaker from the 2026 Game Manual: 6 AWG for the battery and main, 12 AWG for 40 A SPARK channels, down to 28 AWG for CAN."}),
            check("Are the radio's power and Ethernet connections tight?",
                  "Tug each gently; the Driver Station log shows drops if not.", DISABLED,
                  "A loose radio lead reboots the radio on a bump: the link drops for about a minute.",
                  "Robot off: reseat and strain-relieve both cables.", NETCHECK, {"net": ["dslog-drops", "robotlog-radio"]}, SEE_RADIO,
                  tier=2, short="Radio power, Ethernet tight"),
            check("Robot disabled, does a wiggle of each cable bundle leave every SPARK on CAN, with "
                  "no resets?",
                  WIGGLE_HOW, DISABLED,
                  "A connector that opens when moved: on the field, a bump does the same.",
                  "Robot off, then reseat or recrimp the plug that dropped it.", dict(WIGGLE_TEST),
                  {"monitor": ["faults"]}, SEE_CAN, tier=2, short="Wiggle test clean",
                  figure={"src": "img/ts/can-break.svg", "alt": "A CAN chain from the roboRIO through three SPARKs to the PDH, the signal stopping at a loose plug; the devices past it are not heard."}),
            check("Does the Driver Station log show no brownouts while driving hard?",
                  "Run the network check after a hard drive or a match: it reads the newest Driver Station log.", FIELD,
                  "The battery or its wiring can't hold the voltage under load.",
                  "Charge or swap the battery, then work back up this list: its leads, the main breaker, "
                  "the current limits.", NETCHECK, {"net": ["dslog-brownout"]},
                  tier=3, short="No brownouts under load",
                  figure={"src": "img/ts/brownout.svg", "alt": "The battery voltage diving under hard acceleration below the 6.75 V brownout line, the motors cut, then recovering above 7.5 V."}),
            check("Does the Driver Station log show the link steady: under 5% of packets lost, and a trip time under 20 ms?",
                  "Run the network check after a hard drive or a match: it reads the newest Driver Station log.", FIELD,
                  "The radio link drops or lags.",
                  "See 'The robot keeps losing communication'.", NETCHECK,
                  {"net": ["dslog-loss", "dslog-trip"]}, tier=3, short="Link steady in the log"),
            check("Do the motors stay under 70 °C, with no stalls?",
                  "Read the temperatures and the stall time in the Motors panel, right after a hard drive: they "
                  "fall within minutes.", FIELD,
                  "A hot or stalled motor is cut back by the motor guard: it feels like the robot cutting out.",
                  "See 'A motor gets hot, goes weak or cuts out'.",
                  {"type": "troubleshoot", "symptom": "motor_hot"},
                  {"monitor": ["motor_hot", "hot", "stall"]}, tier=3, short="Motors cool, no stalls"),
        ],
    },
    {
        "id": "hit_wall",
        "title": "Dies or stops after hitting a wall",
        "looks_like": "It hits a wall, a field element or another robot, then stops, goes limp, loses "
                      "communication or reboots. It may come back by itself after a while, or only after "
                      "a power cycle.",
        "checks": [
            check("After it died, was the 120 A main breaker still on?",
                  "Look at the main breaker: if its red button is in and the black lever has popped out, "
                  "it tripped.", DISABLED,
                  "A hit can press the breaker's red trip button, and pushing against a wall draws enough "
                  "current to trip it.",
                  "Reset it (press the lever back in). Mount it where a bumper, a game piece or a hand "
                  "can't press the button. Lower the drive current limit " + LIMIT_AT + " to near the slip current. Deploy the code.", None,
                  {"lint": ["drive_current_over_traction"]}, SEE_POWER, tier=1, short="Main breaker still on"),
            check("Is the battery strapped down so it can't slide, with slack in its leads?",
                  "Push the battery hard by hand in each direction.", DISABLED,
                  "A battery that slides on a hit yanks its leads: the SB50 or a lug opens for an instant "
                  "and the whole robot reboots.",
                  "Strap it so it can't move, and leave its leads a little slack.", None, None, SEE_POWER,
                  tier=1, short="Battery strapped, leads slack"),
            check("Robot off, is the battery's SB50 latched and is every battery lug tight?",
                  LUGS_HOW, DISABLED,
                  "A loose lug or half-mated SB50 opens on a hit: the whole robot browns out or reboots.",
                  LUGS_FIX, None, None, SEE_POWER,
                  tier=2, short="SB50 latched, lugs tight",
                  figure={"src": "img/ts/sb50-wiggle.svg", "alt": "A half-mated SB50 wiggled while the battery voltage flickers, then pushed fully home and steady at 12.6 V."}),
            check("Robot off, are the roboRIO's and the radio's power and Ethernet held tight, with strain "
                  "relief?",
                  "Tug each; tie the cables down a few inches from each plug. The network check reads the "
                  "robot's last match log. In it, the radio quiet for a minute while the log runs on is the radio; "
                  "a log that stops while enabled is the roboRIO.", DISABLED,
                  "A hit that moves one reboots it: the roboRIO comes back in about 30 s, the radio in "
                  "about a minute. Back by itself after a minute points at the radio.",
                  "Reseat each and tie the cable down near its plug, so a hit pulls on the tie, not the plug.",
                  NETCHECK, {"net": ["dslog-drops", "robotlog-radio", "robotlog-restart"]}, SEE_RADIO, tier=2,
                  short="roboRIO, radio power held"),
            check("Are the CAN plugs latched: each Molex SL locked, each SPARK's JST-PH clip caught?",
                  "Robot off: look at every CAN joint along the chain. A gentle tug mustn't move one.", DISABLED,
                  "A hit pops a plug that wasn't caught: every device past it drops off CAN, and that "
                  "part of the robot stops.",
                  "Push each plug until its clip or latch catches. Tie the chain down so a hit can't pull it.",
                  None, {"monitor": ["module_off_can", "faults"]}, SEE_CAN, tier=2, short="CAN plugs latched",
                  figure={"src": "img/ts/jst-molex.svg", "alt": "A JST-PH plug pushed into the SPARK MAX until its clip catches, and a Molex SL pair latched with yellow to yellow, green to green."}),
            check("Is the electrical system isolated from the frame: more than 120 ohms from either PDH input "
                  "to the frame?",
                  "Robot off, battery out: put a multimeter on ohms from the PDH's + terminal to bare frame, then "
                  "from its - terminal. A good robot reads no connection at all.", DISABLED,
                  "A wire or a device case touching the frame lets a hit's static discharge, or a short, "
                  "reach the electronics: the roboRIO or the radio resets.",
                  "Find the touch: a nicked wire on a frame edge, or a camera, light or sensor with a grounded "
                  "case. Put insulation between it and the frame: the Game Manual requires the isolation (R611 in 2026: "
                  "more than 120 ohms). "
                  "Leave motor controllers with metal cases on the frame: they are isolated inside and may sit "
                  "there.", None, None, None, tier=2,
                  short="Frame isolated, over 120 ohms"),
            check("Do the roboRIO, radio and SPARKs sit firm, with no metal chips inside or around them?",
                  "Push each; look in their vents and under them.", DISABLED,
                  "A hit shakes loose metal chips into a vent or across terminals: a short that resets it.",
                  "Robot off: blow out the chips, cover the vents while drilling or cutting, mount each part firm.",
                  None, None, None, tier=2, short="Parts firm, no metal chips"),
            check("Does the Driver Station log show no brownout at the hit?",
                  "Run the network check after a hard drive or a match: it reads the newest Driver Station log.", FIELD,
                  "Pushing against a wall stalls all four drive motors. At a high current limit they pull "
                  "the battery below the brownout voltage, and the roboRIO cuts the motors. That voltage is 6.3 V on a "
                  "roboRIO 1 and about 6.75 V on a roboRIO 2.",
                  "Lower the drive current limit " + LIMIT_AT + " to near the slip current the slip test measures. Deploy the code. "
                  "Charge or swap the battery.",
                  NETCHECK, {"net": ["dslog-brownout"]}, tier=3, short="No brownout at the hit",
                  figure={"src": "img/ts/brownout.svg", "alt": "The battery voltage diving under hard acceleration below the 6.75 V brownout line, the motors cut, then recovering above 7.5 V."}),
            check("Does the robot code keep running after the hit: Robot Code stays green, no crash in the "
                  "Driver Station's messages?",
                  "Read the Driver Station's messages after the hit. A crash prints an exception and Robot Code "
                  "goes red, then green as the code restarts.", FIELD,
                  "The hit made the code throw: a mechanism past a limit, a divide by a near-zero speed, or "
                  "a sensor reading that jumped.",
                  "Read the exception's first lines for the file and line. Fix that line so the code handles the value "
                  "the hit gave it. Deploy the code.", None, None,
                  None, tier=3, short="Code keeps running after a hit"),
            check("Pushing against a wall, do the drive motors stay under 70 °C, with no long stall?",
                  "Read the temperatures and the stall time in the Motors panel.", FIELD,
                  "Holding the stick into a wall stalls the drive motors; they heat, and the motor guard "
                  "cuts them back, so the robot feels dead.",
                  "Tell the drivers to back off a wall instead of pushing it. Check the drive current limit " + LIMIT_AT + ": "
                  "it belongs near the slip current the slip test measures. Lower it if it is higher. Deploy the code if "
                  "you changed it.", {"type": "troubleshoot", "symptom": "motor_hot"},
                  {"monitor": ["stall", "motor_hot", "hot"]}, tier=3, short="Motors cool against a wall"),
        ],
    },
    {
        # Decision 669: the CAN bus by its own symptom. Its checks sat inside other problems (a dead motor, nothing
        # moves, cuts out); a student who sees CAN errors had no problem named for them. This one follows the
        # chain from the roboRIO to its far end, with the tools the Wiring tab already has.
        "id": "can_errors",
        "title": "Controllers drop off the CAN bus, or it shows CAN errors",
        "looks_like": "Several motors stop together, or one comes and goes. A SPARK's light blinks orange and "
                      "yellow, the Driver Station prints CAN errors or timeouts, or the Wiring tab shows "
                      "controllers the robot can't hear.",
        "note": "The CAN bus is one chain, from the roboRIO to the PDH. The roboRIO hears nothing past a break, so "
                "the first silent controller says where to look. Each check is one step along that chain.",
        "checks": [
            check("Is every motor controller powered: its light on?",
                  "Look at every controller's status light. A dark one has no power: the Wiring tab says which PDH port "
                  "feeds it. A controller with no power is as silent as one with a broken CAN wire.", DISABLED,
                  "No power reaches it: a breaker not seated, or a Powerpole pair not clicked together.",
                  "Robot off: reseat its breaker and push the Powerpoles together until they click. Power up "
                  "and see whether the robot hears it.",
                  None, None, SEE_FEED, tier=1, short="Every controller has power",
                  figure={"src": "img/ts/pdh-channel.svg", "alt": "A REV PDH channel with its breaker lifted and the light red, beside a seated breaker with the light off."}),
            check("Robot on and disabled: does the robot hear every controller on the chain?",
                  "Open the Wiring tab: it draws the chain in cable order and marks each controller the robot "
                  "hears. Count from the roboRIO: the break is just before the first silent one. One silent "
                  "controller with others heard on both sides: its own two plugs.", DISABLED,
                  "A break in the chain: a plug out, a wire pulled from its crimp, or a cut cable. Every device "
                  "past it is silent.",
                  "Turn the robot off. Reseat the plug before the first silent controller and tug each of its wires. "
                  "Recrimp one that pulls out. Power up and look at the chain again.",
                  {"type": "tab", "tab": "wiring", "why": "it shows every controller the robot hears, along the chain"},
                  {"monitor": ["module_off_can"]}, SEE_CAN, tier=1, short="Every controller heard",
                  figure={"src": "img/ts/can-break.svg", "alt": "A CAN chain from the roboRIO through three SPARKs to the PDH, the signal stopping at a loose plug; the devices past it are not heard."}),
            check("Does every device on the bus have its own CAN ID, the one the code names?",
                  "Plug the laptop into one SPARK's USB port and open the REV Hardware Client. It lists the bus's "
                  "other devices beside it, each with its ID.", DISABLED,
                  "Two devices answer to one ID, or a swapped-in controller still has the ID it came with (a "
                  "SPARK MAX fresh from its box is ID 0). The code's commands reach the wrong one, and their "
                  "replies collide.",
                  "Connect the laptop to that controller's own USB port and give it the ID on its label in the "
                  "REV Hardware Client. Label it if it has none.",
                  None, {"lint": ["can_duplicate"]}, None, tier=1, short="Each device its own ID"),
            check("Robot off, does a meter across CAN High and CAN Low read about 60 ohms?",
                  "Unplug the battery. Set the meter to ohms and put one probe on CAN High (yellow), the other on CAN Low (green), at a SPARK's CAN plug or the PDH's CAN terminals. The Wiring tab's "
                  "Termination check takes your reading with the far terminator in and out, and names the end that "
                  "is missing.", DISABLED,
                  "About 120 ohms: the meter sees only one end (the PDH's TERM switch is off, or the chain is "
                  "broken between the meter and an end). About 40: one terminator too many. No reading: the "
                  "meter reaches neither end.",
                  "Give the bus exactly two 120-ohm ends: the roboRIO and the PDH with TERM on.",
                  {"type": "tab", "tab": "wiring", "panel": "w-ohms-panel", "name": "Termination check",
                   "why": "it takes your two meter readings and names the end that is missing"},
                  None, SEE_CAN, tier=2, short="CAN reads 60 ohms, robot off"),
            check("Are the CAN plugs latched: each 2-pin Molex SL joint locked, each SPARK's JST-PH clip "
                  "caught, yellow to yellow and green to green?",
                  "Look at every CAN joint along the chain; a gentle tug mustn't move one.", DISABLED,
                  "A plug not caught works loose: every device past it drops off CAN. Yellow on green at one "
                  "joint: the devices past it can't read the bus.",
                  "Robot off: push each plug until its clip or latch catches; match the colors on both halves.",
                  None, None, SEE_CAN, tier=2, short="CAN plugs latched",
                  figure={"src": "img/ts/jst-molex.svg", "alt": "A JST-PH plug pushed into the SPARK MAX until its clip catches, and a Molex SL pair latched with yellow to yellow, green to green."}),
            check("Robot disabled, does a wiggle of each cable leave every controller on the bus?",
                  "Run the Wiring tab's Wiggle test. It walks you along the chain a cable at a time while it "
                  "watches which controllers the robot hears: the step where one blinks off is the bad spot.", DISABLED,
                  "A connector that opens when moved: on the field, a bump does the same.",
                  "Robot off, then reseat or recrimp the plug that dropped it. Tie the cable down a few "
                  "inches from the plug, so a pull lands on the tie.",
                  {"type": "tab", "tab": "wiring", "panel": "w-wiggle", "name": "Wiggle test",
                   "why": "it walks the chain with you and marks the step where a controller blinks off"},
                  None, SEE_CAN, tier=2, short="Wiggle test finds no blink"),
            check("Robot on: are the bus's own error counts at zero, with no shut-downs?",
                  "Open the Wiring tab's Where to look: it reads the roboRIO's counters for the bus. Errors above "
                  "zero mean bad frames are on the wire now. A shut-down (bus-off) means sending kept failing.",
                  DISABLED,
                  "Something garbles the frames. It can be CAN-H and CAN-L crossed or shorted at one joint, a wire "
                  "rubbed bare on the frame, the wrong number of terminators, or a device that is failing.",
                  "Look at each joint for crossed colors and stray strands, and along the cable for a pinch or "
                  "bare copper. Go back to the 60-ohm check. Then take one device at a time out of the "
                  "chain, joining the cable past it, to find one that brings the errors with it.",
                  {"type": "tab", "tab": "wiring", "why": "its Where to look lists the bus's error counts"},
                  None, SEE_CAN, tier=3, short="Bus error counts at zero"),
            check("In the last match log, did every controller stay on the bus?",
                  "Run the network check. It reads the newest Driver Station log and the robot's own: which "
                  "controller dropped, when, and for how long.", LAPTOP,
                  "It drops only while the robot drives or is hit: a plug or a crimp that opens when shaken.",
                  "Read the controller's name in the log. Robot off: reseat and tie down the plugs on both sides of it. "
                  "Then power up and run the wiggle test there. If it drops at a hit, see Dies or stops after hitting a wall.",
                  NETCHECK, {"net": ["dslog-can-gone", "dslog-spark-quiet", "dslog-pdh-gone", "robotlog-can-gone",
                                     "robotlog-spark-quiet"]}, SEE_CAN, tier=3, short="No drops in the match log"),
            check("Is the CAN bus under 70% busy?",
                  "Run the network check. It reads it from the newest Driver Station log.", LAPTOP,
                  "A busy bus delivers frames late: commands act late, and readings that come late print as "
                  "timeouts.",
                  "Slow the status frames the code never reads (REVLib's signals settings). Deploy the code. Check for a bad "
                  "CAN joint that makes devices resend.",
                  NETCHECK, {"net": ["dslog-can"]}, SEE_CAN, tier=3, short="CAN bus under 70%"),
        ],
    },
    {
        "id": "drive_encoder",
        "title": "A drive encoder reads wrong, or not at all",
        "looks_like": "A wheel's speed or distance stays at 0, jumps, or counts backwards; odometry "
                      "drifts, or one wheel fights the rest.",
        "note": "A drive motor's encoder is inside the motor: a NEO's comes through its sensor cable "
                "into the SPARK MAX's ENCODER port, and a Vortex docks straight onto its SPARK Flex. "
                "It isn't on the data port, where the steering's absolute encoder plugs in.",
        "checks": [
            check("Is every SPARK's firmware the robot code's year: 26.x for 2026 code, 27.x for 2027 code?",
                  "Open the Motors tab, or the REV Hardware Client, and read each SPARK's firmware.", LAPTOP,
                  "On 2026 code, 27.x firmware drops the conversion factors the library sets, so distances "
                  "and speeds come out in rotations: wrong.",
                  "Install the firmware of the code's year with REV Hardware Client 2.",
                  {"type": "tab", "tab": "motors", "why": "it lists every SPARK's firmware"},
                  tier=1, short="SPARK firmware: the code's year"),
            check("Do all four modules have the same drive inversion in their files?",
                  "Open the Config tab and compare the four modules' drive inversion.", DISABLED,
                  "One module's drive was inverted to hide an offset 180° out.",
                  "Set inverted.drive in that module's file to match the rest. Capture its offset again, bevel gear "
                  "LEFT. Deploy the code.",
                  {"type": "guide", "step": "offsets"}, {"lint": ["drive_inversion_mixed"]},
                  tier=1, short="Same drive inversion, all four"),
            check("Rolling each wheel forward by hand, does only its own drive distance count up?",
                  "Roll one wheel at a time forward by hand, robot disabled and motors coasting, and "
                  "watch the drive distances.", DISABLED,
                  "Nothing moves: that encoder isn't read. Counts down: inverted.drive is wrong. "
                  "Another corner moves: CAN IDs are swapped between two module files.",
                  "If nothing is read, go on to the next check. If it counts down, flip inverted.drive in that "
                  "file and deploy. If another corner counts, see 'Drives sideways when pushed forward'.", {"type": "guide", "step": "hand"},
                  handtest="wheel", tier=2, short="Each wheel counts up, alone",
                  figure={"src": "img/ts/hand-check.svg", "alt": "A wheel rolled by hand, top toward the front, its drive distance counting up; counting down means flip its drive inversion."}),
            check("Is the motor's sensor connection seated: a NEO's cable firm in the SPARK MAX's ENCODER "
                  "port, a Vortex's docking screws all in?",
                  "Robot off: look at each connection and push it home.", DISABLED,
                  "Without its sensor cable a brushless motor doesn't run and reads nothing.",
                  "Robot off: seat the sensor plug, or tighten the Vortex's docking screws.", None,
                  None, SEE_FAULT, tier=2, short="Sensor cable or dock seated"),
            check("Driving slowly on the floor, does every wheel's speed have the same sign as its "
                  "command?",
                  "Open the Live view and compare the speed arrows with their faint setpoint arrows.", FIELD,
                  "That wheel is being dragged backward by the other three: it points 180° from where the code thinks, or its "
                  "drive motor is inverted. On blocks this always reads fine: a brushless motor's encoder counts with its motor.",
                  "See 'One wheel drives backwards or fights the others': it finds which.",
                  {"type": "troubleshoot", "symptom": "wheel_backwards"}, {"monitor": ["drive_backwards"]},
                  tier=2, short="Speed sign matches the command"),
            check("Driving straight on the floor, do all four modules report the same distance "
                  "(within 3%)?",
                  "Open the Live view while driving straight and compare the four modules' distances.", FIELD,
                  "One module's drive gear ratio or wheel size in the files differs from the robot.",
                  "See 'A module seems geared differently'.",
                  {"type": "troubleshoot", "symptom": "gear_ratio"}, {"monitor": ["drive_ratio_mismatch"]},
                  tier=3, short="All four report one distance"),
            check("Does the straight-line test agree with a tape measure within 1%?",
                  "Run the Straight test, then enter the tape distance.", FIELD,
                  "The wheel diameter in the config isn't the real one.",
                  "Apply the measured wheel scale.", {"type": "run", "test": "straight", "env": FIELD},
                  tier=3, short="Straight test matches the tape"),
        ],
    },
    {
        "id": "gyro",
        "title": "The gyro isn't working, or isn't calibrated",
        "looks_like": "The heading doesn't change, jumps, drifts while the robot sits still, or turns the "
                      "wrong way; field-relative driving wanders.",
        "checks": [
            check("Does the Live view's gyro say connected and ready?",
                  "Open the Live tab and read the Gyro panel. On the navX, its 3.3V light is on.", DISABLED,
                  "Not powered, not seated, still calibrating, or faulted.",
                  "Robot off: reseat the navX on the MXP port. Then power on with the robot still.",
                  None, {"monitor": ["gyro_problem"]}, tier=1, short="Gyro connected and ready"),
            _gyro_powered(),
            check("Was the robot still and flat for the first seconds after power-on, until the navX's "
                  "CAL light went off?",
                  "Watch the navX's CAL light after power-on, with nobody touching the robot. It goes off "
                  "after about a second on a navX2, up to about 15 s on an older navX.", DISABLED,
                  "It calibrated while moving: its heading drifts.",
                  "Power on with the robot still and flat, and wait for CAL to go off.", None,
                  tier=1, short="Still while it calibrated"),
            check("Does swervedrive.json name the gyro the robot really has (navx_spi for a navX on the "
                  "MXP port)?",
                  "Open the Config tab and read the gyro's type (imu.type; gyro.type on 2027 code).", LAPTOP,
                  "YAGSL looks for a different gyro and reads nothing.",
                  "Set it to the gyro fitted.", None, tier=1, short="swervedrive.json names it"),
            check("Robot off, is the navX seated firmly on the MXP port, with its lid on?",
                  "Look along the MXP header: every pin in, none bent.", DISABLED,
                  "A loose or crooked navX drops out; a bare MXP pin touching another can short the "
                  "roboRIO's power.",
                  "Robot off: reseat it straight; keep its lid on.", None,
                  tier=2, short="navX seated, lid on"),
            check("With a Canandgyro, robot off: is each wire held in its push-button terminal, yellow "
                  "to CANH, green to CANL, red to VIN, black to GND?",
                  "Tug each wire; read the colored labels beside the terminals. Its light shows it has "
                  "power and CAN.", DISABLED,
                  "A wire loose or in the wrong terminal: no CAN, so no heading, or no power at all.",
                  "Robot off: press the button, insert the stripped wire fully, release, tug; match the colors. "
                  "Power it with 4.3 to 16 V.", None,
                  tier=2, short="Canandgyro wires held",
                  figure={"src": "img/ts/canandgyro.svg", "alt": "A Canandgyro from above with its four push-button terminals, VIN red, GND black, CANH yellow, CANL green, and a wire of each color pushed into its terminal."}),
            check("Turning the robot counter-clockwise by hand, does the heading go UP?",
                  "Robot disabled, on the floor: push it round by hand.", DISABLED,
                  "The gyro is inverted: field-relative driving turns the wrong way.",
                  "Flip invertedIMU in swervedrive.json (gyroInvert on 2027 code). Deploy the code.", {"type": "tab", "tab": "live", "why": "its Gyro check reads UP or DOWN as you turn it"},
                  tier=2, short="Heading goes up turned by hand"),
            check("Sitting still for a minute, does the heading stay within 0.5°?",
                  "Run the Guide's Sensor health step, or the Live view's Gyro check, with the robot "
                  "sitting still.", DISABLED,
                  "The gyro drifts: it calibrated while moving, or it's mounted loosely.",
                  "Power on with the robot still. Mount the gyro solidly.",
                  {"type": "run", "test": "capture", "env": "ANY", "args": {"duration_s": 30}},
                  tier=2, short="Heading steady for a minute"),
            check("Does the spin test show gyro and wheels agreeing?",
                  "Open Tune drive train, Spin, and run it on the floor. Read what its result says about the "
                  "gyro and the wheels.", FIELD,
                  "The gyro's scale, or the module locations, are off.",
                  "Measure axle center to axle center, front to back and side to side. Put half of each, in inches, in each "
                  "module file's location, keeping its sign. Check the gyro type in swervedrive.json. Deploy the code.",
                  {"type": "run", "test": "spin", "env": FIELD}, tier=3, short="Spin test agrees"),
        ],
    },
    {
        # Decision 667: a switch or a beam on a mechanism. The sensors branch had the drive encoders, the gyro and
        # the camera. This follows a switch's signal from the sensor to what the code does with it.
        "id": "switch_wrong",
        "title": "A limit switch or beam break reads wrong",
        "looks_like": "A mechanism runs past its end, or won't move one way at all. An intake doesn't stop when it "
                      "has a piece, or stops with none. Or a switch's reading never changes, or flickers.",
        "note": "Follow the signal: the sensor, its cable, its port, the way the code reads it, then what the code "
                "does with it. Each check is one step of that path.",
        "checks": [
            check("Is the sensor lined up with what it senses, and powered?",
                  "Look at the sensor and at what it senses. A beam break has two halves that must face each "
                  "other, and both need power. A magnetic switch needs its magnet to pass close: REV's sees its own "
                  "magnet about 0.4 in (10 mm) from its top. A lever switch needs the mechanism to push its lever to "
                  "the click. A SystemCore's power pin gives 3.3 V where a roboRIO's gives 5 V: a sensor that needs "
                  "5 V won't run from it.", DISABLED,
                  "The sensor never sees the thing it is there for, or has no power to say so.",
                  "Line the two halves up and tighten them. Move the bracket so the magnet passes closer or the "
                  "lever is pushed all the way. Check the power wire at both ends.",
                  None, tier=1, short="Sensor lined up, powered"),
            check("Is its cable seated in the port the code reads?",
                  "Follow its cable to its port and read the port's number. The code makes each one with a port "
                  "number: new DigitalInput(3) reads DIO 3. The roboRIO's case marks the three rows of pins: S for "
                  "signal, 5V and ground. A plug turned around puts the signal wire on ground.", DISABLED,
                  "The sensor is on another port than the code reads, or its plug is turned around or half out.",
                  "Move it to the port the code names, signal wire on S. Push it in until it seats. Keep it there "
                  "with hot glue or a clip.",
                  None, tier=1, short="Cable in the code's port"),
            check("Robot disabled: does its reading change when you work it by hand?",
                  "Open Design check's Every sensor reads: it shows each sensor as the robot reads it, and ticks "
                  "it the moment it changes. Press the switch, block the beam or pass the magnet. A sensor the code "
                  "reads shows there once the code registers it (tune.watchSensor).", DISABLED,
                  "The signal doesn't reach the controller: a broken wire, a pulled pin or a dead sensor.",
                  "Robot off for each swap. Swap in a cable that is known to work. If it still reads nothing, swap the sensor. "
                  "Power up and work it by hand after each swap: the readout shows the change at once.",
                  {"type": "tab", "tab": "bringup", "panel": "br-sensors", "name": "Every sensor reads",
                   "why": "its live readout ticks each sensor the moment it changes"},
                  tier=1, short="Reading changes by hand"),
            check("Does it read the way round the code expects?",
                  "Find the line in the code that reads it, and compare it with what the sensor does. A roboRIO "
                  "and a SystemCore both pull an input up inside, so with nothing closing it to ground it reads "
                  "true. A normally open switch reads true when free and false when pressed, and the usual beam "
                  "break reads false while its beam is blocked. Code often flips it where it reads it: !beam.get().", DISABLED,
                  "The code has it backwards: it takes free for pressed, or a clear beam for a piece.",
                  "Flip it in the code, in the one place the sensor is read. Don't rewire to fix code. Deploy. "
                  "Work the sensor by hand and watch what the mechanism's code does.",
                  None, tier=2, short="Reads the right way round"),
            check("Does the reading hold steady, without flickering?",
                  "Watch it in the live readout while the mechanism moves slowly. A lever's contacts bounce as "
                  "they close. A beam break flickers on a shiny or see-through piece, or with sunlight on its "
                  "receiver. A loose plug flickers when the robot shakes.", BLOCKS,
                  "One event reaches the code as several, so code that acts on each change acts too often or too "
                  "early.",
                  "Debounce it in the code: WPILib's Debouncer passes a change on only once it has lasted (its own "
                  "example uses 0.1 s). Deploy the code. Shade a beam break's receiver. Robot off: seat or replace a loose plug.",
                  {"type": "tab", "tab": "bringup", "panel": "br-sensors", "name": "Every sensor reads",
                   "why": "its live readout ticks each sensor the moment it changes"},
                  tier=2, short="Reading holds steady"),
            check("When it switches, does the code do what it should: stop, hold or move on?",
                  "Work the sensor while its command runs, then open Match log beside this walk and press Read "
                  "again. It shows which command ran and when: a command that should end on the sensor shows there "
                  "ending, or running on.", BLOCKS,
                  "The reading is right and the code doesn't use it: the command has no end on that sensor, or "
                  "reads another one.",
                  "Give the command its end: .until(...) with that sensor's reading. For an end a mechanism must "
                  "never pass, use the SPARK itself, which is safer: wire the switch to its limit input and turn "
                  "that limit on in its settings. Deploy. Test slowly.",
                  None, tier=3, short="Code acts on the sensor"),
        ],
    },
    {
        "id": "camera",
        "title": "The camera isn't working, or isn't calibrated",
        "looks_like": "No camera on the robot, no tags seen, or vision poses that jump around or sit "
                      "away from where the robot really is.",
        "note": "Neither robot has a camera fitted yet (docs/VISION_LUMA_PHOTONVISION.md): these are "
                "the checks for when one is, a Luma P1 or P2 (the team's are P2s with the PoE module).",
        "checks": [
            check("Does the camera's PhotonVision page open (its address, port 5800)?",
                  "Open a browser on the robot network and go to the camera's static address, e.g. "
                  "10.TE.AM.11:5800 (photonvision.local:5800 finds it too, while it is the only camera on).",
                  LAPTOP,
                  "The camera isn't powered, isn't on the robot network, or has another address.",
                  "Check its power and Ethernet. Give it the team's static address.", None,
                  tier=1, short="PhotonVision page opens"),
            check("Is a Luma P2 powered the way Luma allows: PoE with its PoE module fitted, or its "
                  "Weidmuller connector on a 5 or 10 A fuse, never from a VRM?",
                  "Follow its power back. On PoE: an Ethernet cable to a LumaSwitch 2 PoE port (1 to 4), whose red "
                  "PoE light is on. The switch is fed from the PDH through a Wago on a 15 to 20 A fuse. On its "
                  "Weidmuller connector: two wires to a PDH port with a 5 or 10 A fuse. Wiring: Cameras, power and "
                  "Ethernet draws what the design file says.", DISABLED,
                  "A VRM can't supply a P2 enough, passive 12 V PoE can't power it at all, and PoE without the "
                  "module gives it nothing: it stays dark, or keeps restarting.",
                  "Robot off: wire it as Luma says. Use PoE from a LumaSwitch 2 port with the module fitted, or the Weidmuller "
                  "connector from a PDH port with a 5 or 10 A fuse. If the PoE light on the switch blinks, that port "
                  "has a fault: plug it in again with a store-bought cable.",
                  {"type": "tab", "tab": "wiring", "panel": "w-net", "name": "Cameras: power and Ethernet",
                   "why": "it draws each camera's power from the design file and checks it"},
                  diagram=SEE_CAMERA_POWER, tier=1, short="P2 powered as Luma allows"),
            check("Is the camera's name in PhotonVision exactly the name in the robot code?",
                  "Compare the name on PhotonVision's camera page with the camera name in the robot code.", LAPTOP,
                  "With the wrong name there are no poses. Every 5 seconds the Driver Station's messages say 'not found on "
                  "NetworkTables. Double check that your camera names match!', with the names PhotonVision has.",
                  "Make the two names match exactly.", None, tier=1, short="Camera name matches the code"),
            check("Is the camera's PhotonVision the same version as the robot code's PhotonLib?",
                  "Open Calibrate: Camera lens and press Connect to the camera. It shows both versions.", LAPTOP,
                  "PhotonVision and PhotonLib must match. When they differ PhotonLib stops the robot code: the Driver "
                  "Station's messages say 'does not match coprocessor version'.",
                  "Update both to the same release.", {"type": "tab", "tab": "calibrate", "panel": "cal-lens", "name": "Camera lens", "why": "its camera steps check it"}, tier=1, short="PhotonVision matches PhotonLib"),
            check("Is the AprilTag pipeline set: family 36h11, 3D on, multi-target on, tag size 0.1651 m?",
                  "Open PhotonVision's pipeline page and read its settings. On PhotonVision 2026 its type is "
                  "AprilTag (ArUco is a type of its own). PhotonVision 2027 has one AprilTag pipeline: its Algorithm "
                  "choice, on its AprilTag tab, picks UMich or ArUco.", LAPTOP,
                  "A wrong family or tag size gives no tags, or poses at the wrong distance.",
                  "Set the pipeline as docs/VISION_LUMA_PHOTONVISION.md says. On 2027 keep Algorithm on UMich "
                  "(the default, more accurate) unless the frame rate is too low.", None,
                  tier=1, short="AprilTag pipeline set"),
            check("Is the camera calibrated at the pipeline's resolution, mean error under about 1 px, "
                  "and its lens not refocused since?",
                  "Open Calibrate: Camera lens and read the camera's calibration: its resolution and its "
                  "mean error.", DISABLED,
                  "Uncalibrated (a Luma ships that way) or refocused since: every pose is off.",
                  "Calibrate it again, the tool leading.", {"type": "tab", "tab": "calibrate", "panel": "cal-lens", "name": "Camera lens", "why": "its camera steps check it"}, tier=2, short="Lens calibrated, under 1 px"),
            check("Is the camera mounted solidly, and its place on the robot measured?",
                  "Try to move the camera's mount by hand: it should not give. Then open Calibrate: "
                  "Camera positions and read where it says the camera is.", DISABLED,
                  "A camera that moves, or sits somewhere other than the code thinks, puts every pose off.",
                  "Fix the mount. Measure its position with the tool. Save it. Deploy the code.", {"type": "tab", "tab": "calibrate", "panel": "cal-camera", "name": "Camera positions", "why": "its camera steps check it"},
                  tier=2, short="Mounted solid, place measured"),
            check("On the field, do vision poses sit close to odometry, with most estimates accepted?",
                  "Open the Live tab and compare the vision poses with odometry. It shows accepted and "
                  "rejected counts.", FIELD,
                  "A wrong camera position, the wrong field layout (2026 welded or AndyMark, up to "
                  "1.4 in apart) or a bad calibration.",
                  "Measure the position again; use the event's layout; survey the field (Calibrate, "
                  "Field tags).", {"type": "tab", "tab": "live", "why": "it shows vision poses beside odometry"},
                  tier=3, short="Vision agrees with odometry"),
        ],
    },
    {
        "id": "leds_dark",
        "title": "The LEDs are dark, stuck, or show the wrong thing",
        "looks_like": "A Blinkin, an LED strip, a strip on the PDH's switchable channel, a Limelight's "
                      "LEDs or a ConnectorX stays dark, plays its own pattern, lights only partly, or "
                      "shows the wrong colors.",
        "note": "Only LED controllers the robot code registers with Sloth Tune (tune.led) show on the "
                "Live tab. Black team and Peashooter register none yet; Examples has a Blinkin and "
                "two strips.",
        "checks": [
            check("Does the LED controller have power: a Blinkin's Status light on, and its 12V or 5V "
                  "light showing the kind of strip you have?",
                  "Look at the Blinkin. A strip on the roboRIO has no light of its own: look at the "
                  "5 V supply feeding it.", DISABLED,
                  "No power, or a Blinkin driving the other kind of strip.",
                  "Check its supply (a Blinkin takes 12 V through its XT30, from a PDH channel with a "
                  "breaker). Hold Strip Select until the light for your strip comes on.",
                  None,
                  diagram={"view": "power", "lights": ["Blinkin"],
                           "focus": [_spot("breaker", "Its supply: a PDH channel and its breaker")]},
                  tier=1, short="LED controller has power"),
            check("Does the Live tab's LEDs panel show what the code should be asking for now?",
                  "Open the Live tab's LEDs panel. It lists each controller the code registered, with the pattern "
                  "or colors it is sending.", LAPTOP,
                  "The code isn't asking for what you expect, or never registered the controller "
                  "(no LEDs panel at all).",
                  "Fix the code's logic for that state. To see a controller here, register it: "
                  "tune.led(\"Name\", blinkin) or tune.led(\"Name\", strip, buffer). Deploy the code.",
                  {"type": "tab", "tab": "live", "why": "it shows what the code asks each LED controller for"},
                  tier=1, short="Live shows what the code asks"),
            check("Where the Live tab shows what a device reports back, is it good: a PDH switch "
                  "reporting on, a Limelight answering, a ConnectorX connected?",
                  "Open the Live tab's LEDs panel and read the \"It reports\" line under each device that can say "
                  "something back (a Blinkin and a strip can't).", LAPTOP,
                  "The device says what is wrong: a PDH switch off, a camera that doesn't answer, a "
                  "ConnectorX not connected.",
                  "If a switch is off, the code never turns it on, or turns it off: press Try a pattern, On, to "
                  "check the strip. If the camera gives no answer, check its power and Ethernet, and the name the "
                  "code gives it. If a ConnectorX is not connected, go on to the checks for its cable below.",
                  {"type": "tab", "tab": "live", "why": "it shows what each LED device reports back"},
                  tier=1, short="Devices report back fine"),
            check("Does your Limelight have illumination LEDs at all?",
                  "Look at the camera's face: the Limelight 1, 2 and 3 have a ring of green LEDs. The "
                  "Limelight 3G, 3A and 4 have none (Limelight's hardware comparison).", DISABLED,
                  "No LEDs to light: ledMode changes nothing on that camera.",
                  "Nothing to fix: light the target another way, or leave the camera off the LEDs "
                  "panel.", None,
                  tier=1, short="The Limelight has LEDs"),
            check("Is the strip fed from the right end: the arrows printed on it pointing away from "
                  "the controller?",
                  "Look along the strip at the end the cable joins.", DISABLED,
                  "Addressable LEDs pass their data one way. Fed from the far end, none light.",
                  "Move the connector to the end the arrows point away from.", None,
                  tier=2, short="Strip fed from its input end"),
            check("Is the strip powered at its own voltage: a 5 V addressable strip on 5 V, sharing "
                  "a ground with what drives its data?",
                  "Check the strip's label and what feeds it: the Blinkin's 5V output, or a 5 V "
                  "regulator for a strip on the roboRIO.", DISABLED,
                  "12 V on a 5 V strip ruins it; no shared ground leaves the data unreadable, so the "
                  "colors come out random or not at all.",
                  "Robot off: feed it the voltage on its label, from a supply sized for the strip, with a ground "
                  "shared with the controller.", None,
                  tier=2, short="Strip at its own voltage"),
            check("Does Walk (Try a pattern on a strip) reach the strip's last LED?",
                  "Open the Live tab's LEDs panel and press Try a pattern, Walk. One white LED moves along from the "
                  "red first one.",
                  DISABLED,
                  "It stops short: the code's length is less than the strip's, or one LED is dead and "
                  "every LED after it stays dark.",
                  "Set the length (setLength and the buffer) to the strip's count. Robot off: cut out a dead LED "
                  "and join the strip again.", {"type": "tab", "tab": "live", "why": "Try a pattern is there"},
                  tier=2, short="Walk reaches the last LED"),
            check("Is a strip on the PDH's switchable channel a 12 V strip, its fuse in place and "
                  "good, and its draw under the channel's 15 A?",
                  "Look at the PDH's switchable channel, its fuse, and the strip's label.", DISABLED,
                  "The switchable channel gives 12 V and at most 15 A (REV's PDH specs). A 5 V strip "
                  "on it is ruined, and a blown fuse leaves it dark however the switch reports.",
                  "Robot off: put a 12 V strip on it and replace the fuse. Give a 5 V addressable strip a Blinkin "
                  "or a 5 V supply instead. Keep the strip's draw under 15 A.", None,
                  diagram={"view": "power", "lights": [],
                           "focus": [_spot("breaker", "The PDH: its switchable channel and fuse")]},
                  tier=2, short="PDH switch: 12 V strip, fuse"),
            check("Does the Limelight's ledMode leave its LEDs to a pipeline whose LEDs are on, or "
                  "force them on?",
                  "Open the Live tab's LEDs panel and read the camera's ledMode. With \"pipeline\" (0), the "
                  "pipeline's own LED setting in the Limelight's web page decides.", LAPTOP,
                  "The code forces them off (ledMode 1), or leaves them to a pipeline set to LEDs "
                  "off.",
                  "Set the mode you want in the code (LimelightHelpers setLEDMode), or turn the "
                  "pipeline's LEDs on in the Limelight's web page. Deploy the code if you changed it.",
                  {"type": "tab", "tab": "live", "why": "it shows the camera's ledMode"},
                  tier=2, short="Limelight's LED mode is on"),
            check("Is a ConnectorX's cable seated (USB, or UART on a roboRIO's MXP), and does the Live "
                  "tab say it is connected?",
                  "Look at the cable at both ends; Live tab, LEDs: \"It reports: connected\".", DISABLED,
                  "Not connected: the robot can't reach it, so it shows nothing the code asks. On "
                  "SystemCore its UART doesn't connect yet: use USB (Lumyn's docs).",
                  "Seat the cable. Check the port the code connects on. See that the adapter "
                  "(docs/LEDS.md) reports connected.",
                  {"type": "tab", "tab": "live", "why": "it shows whether the ConnectorX is connected"},
                  tier=2, short="ConnectorX is connected"),
            check("With the robot enabled, is a Blinkin's Status light solid blue (it hears the PWM "
                  "signal)?",
                  "Enable the robot on blocks and look at the Blinkin's Status light.", BLOCKS,
                  "Blinking blue is no PWM signal: the Blinkin shows its own no-signal pattern. That "
                  "is normal while the robot is disabled, since the roboRIO keeps its PWM outputs off.",
                  "Check the PWM cable is on the port the code names (new Spark(port)), its signal wire "
                  "on the S pin, and that the Blinkin and the roboRIO share a ground.",
                  None,
                  diagram={"view": "rio", "lights": ["Blinkin", "roboRIO"],
                           "focus": [_spot("rio", "The roboRIO: the PWM port the code names")]},
                  tier=2, short="Blinkin hears the PWM signal"),
            check("Does Try a pattern on the Live tab light the LEDs as it says?",
                  "Open the Live tab's LEDs panel and press Try a pattern: a solid color first, the robot enabled "
                  "on blocks (a Blinkin needs it enabled; a strip works either way).", BLOCKS,
                  "It lights for a try but not for the code: the code is the problem. Dark for a try "
                  "too: the wiring or the controller.",
                  "For the code, see the check above. For the wiring, see the checks below.",
                  {"type": "tab", "tab": "live", "why": "Try a pattern is there"},
                  tier=2, short="Try a pattern lights it"),
            check("Are the LEDs near the end of the strip as bright and as true in color as the "
                  "first ones?",
                  "Show a solid white or a bright color along the whole strip, and compare its last LEDs "
                  "with its first.", BLOCKS,
                  "The strip draws more current than its supply gives, or the voltage drops along "
                  "it (REV's Blinkin troubleshooting).",
                  "Turn the brightness down, light fewer LEDs at once, or shorten the strip and feed "
                  "a second length in parallel.", None,
                  tier=3, short="End of the strip as bright"),
        ],
    },
]


BY_ID = {s["id"]: s for s in SYMPTOMS}


def _named(sid, short):
    """A problem's check by its short name (a wrong name stops the program at startup, on purpose)."""
    return next(c for c in BY_ID[sid]["checks"] if c["short"] == short)


# Decision 466: evidence the tool already gathers that no check read. Each is added to a check whose
# question it answers, by problem and check name, so the catalog above stays the words a person reads.
MORE_EVIDENCE = {
    ("cuts_out", "Drive limits fit 120 A breaker"): {"lint": ["brownout_mechanism"]},
    # dslog-stall is the robot PROGRAM freezing, not a motor stalling: it answers the loop, never a motor
    # check (it was on two of them until decision 474 found it).
    ("jerky", "No loop overruns"): {"net": ["dslog-stall"]},
    ("pod_wrong_direction", "Offsets captured on this robot"): {"lint": ["offset_out_of_range"]},
    ("wont_drive_straight", "Wheels straight read 0\u00b0"): {"lint": ["offset_out_of_range"]},
    ("mechanism_off", "Shooter reaches its speed"): {"lint": ["setpoint_unreachable"]},
    ("gyro", "swervedrive.json names it"): {"lint": ["canandgyro_id_0", "yagsl2027_no_gyro", "yagsl2027_gyro_gone",
                                                    "yagsl2027_gyro_axis", "yagsl2027_gyro_channel"]},
    ("no_robot_code", "Robot code running"): {"net": ["dslog-crash", "dslog-code-restart"]},
    # Decision 623: the code or the roboRIO starting again with the robot being driven (dsjoin.py).
    ("cuts_out", "Robot code kept running"): {"net": ["dslog-code-restart"]},
    ("cuts_out", "SB50 latched, lugs tight"): {"net": ["dslog-rio-restart"]},
    ("hit_wall", "roboRIO, radio power held"): {"net": ["dslog-rio-restart"]},
    # Decision 476: what the robot code and its libraries said in words in the Driver Station's last
    # session (dslog.told_findings). None of them has an "ok": saying nothing proves nothing.
    ("wont_enable", "Code survives Enable"): {"net": ["dslog-crash", "dslog-code-restart"]},
    ("hit_wall", "Code keeps running after a hit"): {"net": ["dslog-crash", "dslog-code-restart"]},
    ("nothing_moves", "Controller on port 0"): {"net": ["dslog-joystick"]},
    ("button_wrong", "Controller on the code's port"): {"net": ["dslog-joystick"]},   # decision 661
    ("jerky", "Link steady in the log"): {"net": ["dslog-ds-slow", "dslog-comms-timeout"]},
    # Decision 478: the roboRIO's own count of the times it stopped hearing the Driver Station while enabled
    # and switched the motors off. It answers the link, and it outranks "no dropped link in the log".
    ("cuts_out", "Link steady in the log"): {"net": ["dslog-comms-timeout"]},
    ("comms_drops", "Laptop on a cable at home"): {"net": ["dslog-comms-timeout"]},
    ("nothing_moves", "Every SPARK on CAN"): {"net": ["dslog-spark-config", "dslog-can-gone"]},
    ("sim_ok_robot_wrong", "Every SPARK answers, no faults"): {"net": ["dslog-spark-config", "dslog-spark-kind",
                                                                       "dslog-can-gone"]},
    ("pod_not_moving", "Module's controllers on the bus"): {"net": ["dslog-spark-config", "dslog-can-gone"]},
    ("motor_dead", "Controller free of faults"): {"net": ["dslog-spark-kind"]},
    ("motor_dead", "Controller on the CAN bus"): {"net": ["dslog-spark-config", "dslog-can-gone"]},
    ("gear_ratio", "Ratios and motors are real"): {"net": ["dslog-spark-kind"]},
    ("cuts_out", "CAN plugs latched"): {"net": ["dslog-can-gone"]},
    ("hit_wall", "CAN plugs latched"): {"net": ["dslog-can-gone"]},
    ("gyro", "Gyro connected and ready"): {"net": ["dslog-gyro-config"]},
    ("gyro", "Gyro kept its power"): {"net": ["dslog-gyro-reboot"]},                    # decision 621
    ("field_relative_wrong", "Gyro kept its power"): {"net": ["dslog-gyro-reboot"]},
    ("auto_inaccurate", "Gyro kept its power"): {"net": ["dslog-gyro-reboot"]},
    ("camera", "PhotonVision page opens"): {"net": ["dslog-camera-gone"]},
    ("camera", "Camera name matches the code"): {"net": ["dslog-camera-name"]},
    ("camera", "PhotonVision matches PhotonLib"): {"net": ["dslog-camera-version"]},
}
# Decision 555: a SPARK that missed a setting keeps its old one, with every file reading right. The same check
# in each problem it can cause, last of its tier's checks that move nothing.
SPARK_SETTINGS = "Every SPARK took its settings"
SPARK_SETTINGS_FIX = ("If files changed since the last deploy, deploy them. If none did, restart the robot code with everything powered "
                      "and look again. If the same SPARK shows again, check its CAN plugs and its power, and look for code that sets "
                      "that motor by itself.")
for _sid, _tier in (("pod_oscillates", 1), ("pod_slow", 1), ("robot_slow", 1), ("pod_not_moving", 1), ("sim_ok_robot_wrong", 2)):
    _checks = BY_ID[_sid]["checks"]
    _checks.insert(next((i for i, c in enumerate(_checks) if c["tier"] > _tier or c["where"] in (BLOCKS, FIELD)), len(_checks)), check(
        "Does every drive and steering SPARK have the gains, limit and ramp the files give it?",
        "Connect to the robot: the tool compares what each SPARK said as the robot code started. By eye: open the Wiring tab and tap a motor.",
        DISABLED, "That SPARK missed a setting as the code started and kept an old one, so its motor behaves unlike the rest.",
        SPARK_SETTINGS_FIX, auto={"live": ["live-spark-settings"]}, tier=_tier, short=SPARK_SETTINGS))
# Decision 482: the Driver Station's own reading of its laptop. On battery answers the check that asks whether
# Windows is kept from saving power on the adapter ("the laptop plugged in"); busy, the link checks.
MORE_EVIDENCE[("comms_drops", "Adapter never paused")] = {"net": ["dslog-laptop-battery"]}
MORE_EVIDENCE[("jerky", "Link steady in the log")]["net"].append("dslog-laptop-cpu")
# Decision 511: the radio's firmware as the Driver Station read it, for when the radio isn't here to ask.
for _key in (("comms_drops", "Radio firmware current"), ("after_event", "Radio firmware current")):
    MORE_EVIDENCE[_key] = {"net": ["dslog-radio-firmware"]}
# Decision 485: REVLib saying a controller's own reports stopped coming is a controller off the bus: it
# answers the checks that Sloth Tune's motor check saying so answers.
for _key in (("nothing_moves", "Every SPARK on CAN"), ("sim_ok_robot_wrong", "Every SPARK answers, no faults"),
             ("pod_not_moving", "Module's controllers on the bus"), ("cuts_out", "CAN plugs latched"),
             ("hit_wall", "CAN plugs latched"), ("motor_dead", "Controller on the CAN bus")):
    MORE_EVIDENCE[_key]["net"].append("dslog-spark-quiet")
# Decision 486: the roboRIO answering with no robot code, for longer than a start takes, is that check itself.
MORE_EVIDENCE[("no_robot_code", "Robot code running")]["net"].append("dslog-no-code")
# Decision 499: controllers that didn't answer as the code set them up hold its start. In a session where the
# code never finished starting that line is a failure (dslog._held_start), so it answers this check.
MORE_EVIDENCE[("no_robot_code", "Controllers answer at startup")] = {"net": ["dslog-spark-config"]}
# Decision 488: Sloth Tune's robot library saying its own call took over half the loop answers the loop check.
MORE_EVIDENCE[("jerky", "No loop overruns")]["net"].append("dslog-library-loop")
# Decision 489: and its count of the late loops, under whose time they were.
MORE_EVIDENCE[("jerky", "No loop overruns")]["net"].append("dslog-late-loops")
# Decision 490: Sloth Tune's motor check saying a controller rebooted (it lost power for a moment) answers the
# two checks that ask whether the power connections are sound.
MORE_EVIDENCE[("cuts_out", "Powerpoles clicked and flush")] = {"net": ["dslog-rebooted"]}
MORE_EVIDENCE[("cuts_out", "PDH terminals clamped")] = {"net": ["dslog-rebooted"]}
# Decision 493: the PDH going off the bus (its readings stuck in the Driver Station's log) is the CAN wiring.
MORE_EVIDENCE[("cuts_out", "CAN plugs latched")]["net"].append("dslog-pdh-gone")
MORE_EVIDENCE[("hit_wall", "CAN plugs latched")]["net"].append("dslog-pdh-gone")
# Decision 479: what the robot itself says right now (live_checks). Connected, the first check of
# "won't enable" is answered: E-stopped or not.
MORE_EVIDENCE[("wont_enable", "Not E-stopped")] = {"live": ["live-estop"]}
# Decision 477: the same words read from the robot's own match log (postmatch.log_checks, robotlog-...)
# answer the same checks. Not a crash, the rails or the Driver Station falling behind: a match log has
# none of those (dslog.CONSOLE_TOLD).
ROBOTLOG_TOLD = ("joystick", "spark-config", "spark-kind", "spark-quiet", "can-gone", "gyro-config", "camera-gone",
                 "camera-name", "camera-version", "library-loop", "late-loops", "rebooted", "gyro-reboot")
# Decision 478: the match log has that count itself (logsummary.comms_disables), not from its console.
ROBOTLOG_OWN = ("comms-timeout",)
for (_sid, _short), _more in MORE_EVIDENCE.items():
    _auto = _named(_sid, _short).setdefault("auto", {})
    for _k, _ids in _more.items():
        _ids = list(_ids) + ["robotlog-" + x[6:] for x in _ids
                             if x.startswith("dslog-") and x[6:] in ROBOTLOG_TOLD + ROBOTLOG_OWN]
        _auto[_k] = list(_auto.get(_k, [])) + [x for x in _ids if x not in _auto.get(_k, [])]

# Decision 750: a how-to that says to open one of this tool's tabs has a button that opens it. Twenty-eight said
# "Open the Config tab" (or Live, Motors, Systems, the Checklist) and left the student to find it, while fifty-one others had
# the button. ``why`` is what the page says as the tab opens. A Config action that names no value opens the tab.
CONFIG_TAB = {"type": "config", "file": "swervedrive.json"}


def _opens(tab, why):
    return {"type": "tab", "tab": tab, "why": why}


OPENS = {
    ("wheel_backwards", "Speed sign matches the command"): _opens("live", "each wheel's speed arrow beside its setpoint arrow"),
    ("pod_oscillates", "Setpoints still, sticks centered"): _opens("live", "the setpoints, with the sticks let go"),
    ("pod_not_moving", "No faults on that module"): _opens("live", "each module's line lists its SPARK's faults"),
    ("robot_slow", "Battery 12.5 V at rest"): _opens("live", "the battery's voltage, with the robot disabled"),
    ("nothing_moves", "Every SPARK on CAN"): _opens("live", "a SPARK the robot can't hear is missing there"),
    ("gyro", "Gyro connected and ready"): _opens("live", "its Gyro panel says whether the gyro answers"),
    ("motor_dead", "Controller free of faults"): _opens("motors", "its Why column names a controller's fault"),
    ("motor_dead", "Current flows when told to run"): _opens("motors", "its Current column, while the motor is told to run"),
    ("mechanism_off", "Homed, or an absolute encoder"): _opens("systems", "it offers Home it until the limits line up this boot"),
    ("mechanism_off", "Clear of the keep-out zones"): _opens("systems", "Shape and limits maps which positions of the two go together"),
    ("mechanism_off", "Shooter reaches its speed"): _opens("systems", "its speed beside its goal"),
    ("mechanism_off", "Gains hold it there"): SYSTEMS_TAB,
    ("auto_first_run", "Robot's own auto pick"): _opens("match", "its Dry-test auto item shows the robot's own pick"),
}
for _key in (("robot_wrong_direction", "Locations match their names"), ("drives_sideways", "Locations match their names"),
             ("pod_slow", "Steering limit 15 A or more"), ("robot_slow", "Max speed is the real top speed"),
             ("robot_slow", "Limit and ramp let it launch"), ("auto_inaccurate", "Paths mirrored for red only"),
             ("auto_inaccurate", "PathPlanner uses robot speeds"), ("auto_inaccurate", "PathPlanner matches YAGSL"),
             ("auto_inaccurate", "Current limit under traction"), ("auto_skips_step", "The code knows every step's name"),
             ("auto_first_run", "Auto built at startup"), ("twitchy", "Max speed realistic"),
             ("gear_ratio", "Ratios and motors are real"), ("cuts_out", "Drive limits fit 120 A breaker"),
             ("gyro", "swervedrive.json names it")):
    OPENS[_key] = CONFIG_TAB
for (_sid, _short), _open in OPENS.items():
    _c = _named(_sid, _short)
    assert not _c.get("action"), (_sid, _short)      # a check has one button: never in place of one it has
    _c["action"] = _open

# Decision 480: every check that asks for the battery at rest reads it from the robot while it is disabled.
for _s in SYMPTOMS:
    for _c in _s["checks"]:
        if _c.get("short") == "Battery 12.5 V at rest":
            _c.setdefault("auto", {})["live"] = ["live-battery-rest"]

# Decision 762: six checks ask what a connected robot shows while it sits still: is every controller heard
# on CAN, does a SPARK report a fault, is the gyro connected and ready. With a robot connected, 41 Test
# pages said "Answer from: The robot, live" and 35 of them showed nothing from it: the robot's own checks
# speak only when something is wrong. These six get the reading itself (live_checks).
MOMENT_EVIDENCE = {
    ("pod_not_moving", "Module's controllers on the bus"): ["live-swerve-heard"],
    ("pod_not_moving", "No faults on that module"): ["live-swerve-faults"],
    ("can_errors", "Every controller heard"): ["live-can-heard"],
    ("sim_ok_robot_wrong", "Every SPARK answers, no faults"): ["live-sparks-fine"],
    ("nothing_moves", "Every SPARK on CAN"): ["live-sparks-fine"],
    ("gyro", "Gyro connected and ready"): ["live-gyro"],
}
for (_sid, _short), _ids in MOMENT_EVIDENCE.items():
    _c = _named(_sid, _short)
    assert not (_c.get("auto") or {}).get("live"), (_sid, _short)
    _c.setdefault("auto", {})["live"] = list(_ids)

LIVE_REST_V = 12.5          # those checks' own line: "12.5 V or more at rest"
LIVE_MODES = ("DISABLED", "TELEOP", "AUTO", "TEST", "UTILITY")


def _some(names, most=3):
    """Names as a sentence holds them: "a", "a and b", "a, b, c and 2 more"."""
    names = list(names)
    shown, more = names[:most], len(names) - most
    if more > 0:
        return ", ".join(shown) + f" and {more} more"
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def _moment_checks(live, names=None):
    """Decision 762: what the robot shows at this moment about things that come and go, as live_checks'
    readings. Each is "ok" or "warn" (a suggestion, never an answer) and carries ``moment``: fine now is
    not fine an hour ago, so a log's warning on the same check outranks it (evaluate).

    ``live-can-heard``: every motor controller the robot's code watches (the Motors tab's rows) is heard
    on CAN, or which are not. ``live-swerve-heard``: the same for the swerve modules' drive and steering
    controllers (``names``: the modules). ``live-swerve-faults``: no module's line has a fault, or which
    do. ``live-sparks-fine``: every watched controller is heard and none has a fault or a failure now, or
    what is not so, for the checks that ask both in one question.
    ``live-gyro``: the gyro says connected and ready, or what it says. Nothing for a reading the robot
    doesn't publish (code without the library, or an older one). A SPARK that is not heard reports no
    fault (decision 492: its fault frame has timed out), which is not "no fault": with one of them silent
    and no fault told, ``live-swerve-faults`` says nothing."""
    out, names = [], list(names or ())

    def say(cid, bad, fine):
        out.append({"id": cid, "level": "warn" if bad else "ok", "title": bad or fine, "moment": True})

    rows = [m for m in live.get("motors") or [] if m.get("name") and m.get("present") in (0, 1)]
    swerve = [m for m in rows if m["name"] in {f"{n} {part}" for n in names for part in ("drive", "steer")}]
    def silent(part):
        off = [m["name"] for m in part if m["present"] == 0]
        return off and f"{_some(off)} {'does' if len(off) == 1 else 'do'} not answer on CAN"

    if rows:
        say("live-can-heard", silent(rows), f"All {len(rows)} motor controllers in the Motors tab answer on CAN")
    if swerve:
        say("live-swerve-heard", silent(swerve), f"All {len(swerve)} swerve motor controllers answer on CAN")
    faults = [str(f or "") for f in live.get("faults") or []]
    if names and len(faults) == len(names):
        bad = [f"{n}: {f}" for n, f in zip(names, faults) if f]
        if bad or not silent(swerve):
            say("live-swerve-faults", bad and "A fault on " + "; ".join(bad), "No swerve SPARK reports a fault")
        told = {r.get("name"): ", ".join(r.get("faults") or ()) for r in live.get("sticky") or [] if r.get("name")}
        for m in rows:
            if m.get("flags") and not told.get(m["name"]):
                told[m["name"]] = str(m["flags"])
        bad = [f"{n}: {f}" for n, f in told.items() if f] or bad
        wrong = [x for x in (silent(rows), bad and "A fault on " + "; ".join(bad)) if x]
        if rows and (wrong or all(m["name"] in told for m in rows)):
            say("live-sparks-fine", "; ".join(wrong),
                f"All {len(rows)} motor controllers in the Motors tab answer on CAN, with no faults")
    gyro = [str(x or "") for x in live.get("gyro") or []]
    if len(gyro) >= 4:
        bad = gyro[1] != "connected" or gyro[2] != "ready" or bool(gyro[3])
        say("live-gyro", bad and "The gyro says: " + ", ".join(x for x in gyro[1:4] if x),
            "The gyro is connected and ready")
    return out


def live_checks(live, battery=True, settings=None, names=None, hardware=True):
    """Decisions 479 and 480: what the robot itself says right now (one ``link.RobotLink.live()``
    snapshot) as evidence a check reads: ``[{"id", "level", "title"}]``, the network check's levels.

    ``live-estop``: "fail" while the robot reports it is E-stopped, "ok" in any other mode it names.
    ``live-battery-rest``: the battery's voltage while the robot is not enabled, "ok" at LIVE_REST_V
    or more, else "warn": a battery just worked reads low for a while, so a low reading suggests and
    never answers. Nothing while enabled (that is not at rest), with ``battery`` false (a simulated
    battery is not a battery), or from a robot that doesn't say.
    ``live-spark-settings`` (decision 555): ``settings`` is sparkset.of_robot's comparison. "fail" for a SPARK
    that says it has other settings than the files or its three twins, "warn" when a whole kind does.
    Decision 769: with ``hardware`` false those two only. A simulated SPARK keeps every setting it is sent, so
    "they have the files' settings" says nothing of the robot's; other settings there are still other files.
    Decision 762: and :func:`_moment_checks`' readings (``names``: the swerve modules, as the robot names them).
    None of those with ``hardware`` false (the simulator): the library counts every simulated controller as
    heard and its gyro is always ready, so "all heard" there is not something the robot found out."""
    live = live or {}
    out, mode = [], live.get("mode")
    if mode == "ESTOP":
        out.append({"id": "live-estop", "level": "fail", "title": "The robot says it is E-stopped right now"})
    elif mode in LIVE_MODES:
        out.append({"id": "live-estop", "level": "ok", "title": "The robot says it is not E-stopped"})
    volts = next((v for v in (live.get("battery"), live.get("bus"))
                  if isinstance(v, (int, float)) and v == v and 1 < v < 20), None)
    if battery and volts is not None and mode in ("DISABLED", "ESTOP"):
        low = volts < LIVE_REST_V
        out.append({"id": "live-battery-rest", "level": "warn" if low else "ok",
                    "title": f"The battery reads {volts:.2f} V with the robot disabled"
                             + (f": under {LIVE_REST_V:g} V" if low else "")})
    told = sparkset.lines(settings) if settings else []
    if settings and (told or hardware):
        fails = [t for level, t in told if level == "fail"]
        out.append({"id": "live-spark-settings", "level": "fail" if fails else "warn" if told else "ok",
                    "title": ". ".join(fails or [t for _, t in told]) or f"The {settings['compared']} swerve SPARKs say they have "
                             + ("the files' settings" if settings["files"] else "the same settings as each other")})
    return out + (_moment_checks(live, names) if hardware else [])


# Decision 467: a fix that is one true/false setting is flipped from the check itself, through the
# usual preview. ``flip``: which settings ("drive", "angle" and "absolute" are each module's; "gyro").
FLIPS = {
    ("pod_wrong_direction", "Angle counts up turned by hand"): ["absolute"],
    ("wheel_backwards", "Every tire rolls forward"): ["drive"],
    ("robot_wrong_direction", "Wheels count up rolled forward"): ["drive"],
    ("robot_wrong_direction", "Heading goes up turned by hand"): ["gyro"],
    ("robot_wrong_direction", "Stick left turns CCW"): ["gyro"],
    ("field_relative_wrong", "Heading goes up turned by hand"): ["gyro"],
    ("sim_ok_robot_wrong", "Hand checks count right"): ["drive", "angle", "absolute"],
    ("pod_oscillates", "Encoder and motor agree"): ["angle", "absolute"],
    ("wont_drive_straight", "Heading goes up turned by hand"): ["gyro"],
    ("drive_encoder", "Each wheel counts up, alone"): ["drive"],
    ("gyro", "Heading goes up turned by hand"): ["gyro"],
}
for (_sid, _short), _what in FLIPS.items():
    _named(_sid, _short)["flip"] = list(_what)


# Troubleshoot finds a problem two ways: by the kind of problem it is, and by the device or system it
# involves. A problem sits in every group it belongs to (a motor that cuts out is a power problem and
# a drive, steering or mechanism one), so whichever way a student looks, it is there.
ISSUES = [            # (key, name, a short name for a card)
    ("connect", "Won't connect or start, or keeps dropping", "Connect or start"),
    ("direction", "Goes or points the wrong way", "Wrong way"),
    ("shaky", "Shakes, twitches or oscillates", "Shaky"),
    ("weak", "Slow, weak, or does nothing", "Slow or weak"),
    ("power", "Cuts out, browns out or gets hot", "Power or heat"),
    ("accuracy", "Drifts, slips or ends up off", "Drift or accuracy"),
]
DEVICES = [
    ("network", "Radio, network and Driver Station", "Network"),
    ("controller", "roboRIO or SystemCore, and its code", "roboRIO and code"),
    ("power", "Battery, PDH and breakers", "Power"),
    ("can", "CAN bus and wiring", "CAN and wiring"),
    ("drive", "Drive motors and wheels", "Drive"),
    ("steer", "Steering and its absolute encoders", "Steering"),
    ("gyro", "Gyro", "Gyro"),
    ("joysticks", "Joysticks and how driving feels", "Joysticks"),
    ("autos", "Autos, PathPlanner and odometry", "Autos"),
    ("mechanisms", "Mechanisms: arms, elevators, shooters", "Mechanisms"),
    ("settings", "Code settings: gains, limits, YAGSL", "Settings"),
    ("vision", "Cameras and vision", "Vision"),
    ("leds", "LED controllers and strips", "LEDs"),
]
# Each problem's groups: (kinds of problem, devices or systems).
GROUPS = {
    "no_comms": (["connect"], ["network", "controller"]),
    "after_event": (["connect"], ["network"]),
    "wont_deploy": (["connect"], ["controller", "network", "settings"]),   # decision 663
    "no_robot_code": (["connect"], ["controller", "can"]),
    "wont_enable": (["connect"], ["controller", "power"]),
    "nothing_moves": (["weak"], ["power", "can", "drive", "joysticks"]),
    "motor_dead": (["weak", "power"], ["drive", "steer", "mechanisms", "can", "power"]),
    "new_noise": (["shaky", "weak"], ["drive", "steer", "mechanisms"]),   # decision 716
    "pod_not_moving": (["weak"], ["steer", "power", "can"]),
    "mechanism_off": (["weak", "accuracy"], ["mechanisms", "settings"]),
    "mechanism_shaky": (["shaky"], ["mechanisms", "settings"]),   # decision 699
    "mechanism_sags": (["weak", "accuracy"], ["mechanisms", "settings"]),   # decision 703
    "intake_jams": (["weak"], ["mechanisms"]),   # decision 707
    "shots_vary": (["accuracy"], ["mechanisms", "settings"]),   # decision 709
    "button_wrong": (["weak"], ["joysticks", "mechanisms", "settings"]),
    "motor_hot": (["power"], ["drive", "steer", "mechanisms", "settings"]),
    "leds_dark": (["weak"], ["leds", "power"]),
    "robot_wrong_direction": (["direction"], ["joysticks", "drive", "gyro", "settings"]),
    "wheel_backwards": (["direction"], ["drive", "settings"]),
    "pod_wrong_direction": (["direction"], ["steer"]),
    "drives_sideways": (["direction", "accuracy"], ["can", "drive", "steer", "settings"]),
    "field_relative_wrong": (["direction", "accuracy"], ["gyro", "settings"]),
    "always_robot_centric": (["direction"], ["gyro", "joysticks", "settings"]),
    "wrong_after_restart": (["direction", "accuracy"], ["steer", "gyro"]),
    "sim_ok_robot_wrong": (["direction"], ["can", "steer", "drive", "gyro", "settings"]),
    "wont_drive_straight": (["accuracy", "direction"], ["steer", "drive", "gyro", "joysticks"]),
    "creeps_when_idle": (["accuracy"], ["joysticks", "drive", "settings"]),
    "skew_when_rotating": (["accuracy"], ["steer", "settings"]),
    "pod_drifts": (["accuracy"], ["steer"]),
    "gear_ratio": (["accuracy"], ["drive", "steer", "settings"]),
    "pod_oscillates": (["shaky"], ["steer", "joysticks", "settings"]),
    "twitchy": (["shaky"], ["joysticks", "settings"]),
    "jerky": (["shaky"], ["drive", "power", "can", "network", "controller", "settings", "autos"]),
    "pod_slow": (["weak"], ["steer", "settings"]),
    "robot_slow": (["weak"], ["drive", "settings", "power"]),
    "wheel_slip": (["accuracy"], ["drive", "settings", "autos"]),
    "robot_tips": (["shaky"], ["joysticks", "settings", "mechanisms"]),   # decision 708
    "auto_inaccurate": (["accuracy"], ["autos", "drive", "settings"]),
    "auto_first_run": (["accuracy"], ["autos", "controller"]),
    "auto_skips_step": (["weak"], ["autos", "mechanisms"]),
    "drive_encoder": (["accuracy", "direction"], ["drive", "settings"]),
    "gyro": (["accuracy", "direction"], ["gyro"]),
    "camera": (["accuracy"], ["vision", "autos"]),
    "switch_wrong": (["accuracy"], ["mechanisms", "settings"]),   # decision 667
    "can_errors": (["connect", "power"], ["can", "power"]),   # decision 669
    "cuts_out": (["power", "connect"], ["power", "network", "can", "drive"]),
    "comms_drops": (["connect", "power"], ["network", "power"]),
    "hit_wall": (["power", "connect"], ["power", "network", "can", "controller", "drive"]),
}


# The flow chart's first question, "What is the robot doing?" (decision 118; regrouped in decision
# 299, Stuart 12-10: problems that were one thing under two names merged, and each problem under
# exactly one branch): each answer, what it looks like, and the problems it opens, most likely first.
ENTRY = [            # (key, label, what it looks like, problems)
    # Decision 710: the bring-up ladder is one choice, in the order a robot comes up; a mechanism's problems are
    # one choice of their own. They had been split by kind of trouble across "one part" and "shaky".
    ("connect", "Won't connect, or won't start", "The Communications light (2027: Robot Ping) is red, "
     "the code won't deploy, Robot Code stays red, Enable does nothing, or nothing moves.",
     ["no_comms", "after_event", "wont_deploy", "no_robot_code", "wont_enable", "nothing_moves"]),
    ("one", "One part doesn't work, is weak, or is noisy", "One motor or module does nothing, runs weak, rough "
     "or hot, or makes a new noise; a button or stick does nothing; or the LEDs stay dark.",
     ["motor_dead", "pod_not_moving", "button_wrong", "motor_hot", "new_noise", "leds_dark"]),
    ("mech", "An arm, elevator, shooter or intake acts up", "It stops short of where it's told, sags or drops, "
     "shakes or overshoots, an intake jams, or shots land in a different place each time.",
     ["mechanism_off", "mechanism_sags", "mechanism_shaky", "intake_jams", "shots_vary"]),
    ("wrong", "Goes, points or turns the wrong way", "The stick says one way and the robot goes another, "
     "a wheel points wrong, or forward isn't away from the driver station.",
     ["robot_wrong_direction", "wheel_backwards", "pod_wrong_direction", "drives_sideways",
      "field_relative_wrong", "always_robot_centric", "wrong_after_restart", "sim_ok_robot_wrong"]),
    ("drift", "Drifts, or won't hold a line", "It turns by itself, curves, creeps with the sticks let "
     "go, or a wheel slowly stops lining up.",
     ["wont_drive_straight", "creeps_when_idle", "skew_when_rotating", "pod_drifts", "gear_ratio"]),
    ("feel", "Shaky, sluggish or slipping", "A module shakes or twitches, it lurches, driving is "
     "twitchy, steering lags, it's slow, the wheels spin, or the robot rocks or tips.",
     ["pod_oscillates", "jerky", "twitchy", "pod_slow", "robot_slow", "wheel_slip", "robot_tips"]),
    ("autos", "Autos go wrong", "Paths run but end off target, a step is skipped, or the first auto after a "
     "boot fails.", ["auto_inaccurate", "auto_skips_step", "auto_first_run"]),
    ("sensors", "A sensor reads wrong", "A drive encoder, the gyro, the camera, a limit switch or a beam break "
     "reads nothing, jumps or reads the wrong way.", ["drive_encoder", "gyro", "camera", "switch_wrong"]),
    ("cuts", "Works, then cuts out", "It stutters, stops, loses communication, drops controllers off the CAN bus "
     "or reboots, often driving hard, after a bump or a hit.", ["cuts_out", "hit_wall", "comms_drops", "can_errors"]),
]
# Problems merged in decision 299, and the one that took each in: old links, saved findings and the
# robot's own messages still land on the right page.
MERGED = {"goes_backwards": "robot_wrong_direction", "directions_flipped": "robot_wrong_direction",
          "brownout": "cuts_out", "pod_jitter": "pod_oscillates", "rotates_on_its_own": "wont_drive_straight"}


# ------------------------------------------------------------------- the four causes, for mentors
# Every swerve fault that makes the robot go, point or turn wrong comes down to one of four causes:
# Troubleshoot's Group by cause (decision 119). Students start from what the robot is doing (ENTRY),
# so the easy checks come first; a mentor who suspects a cause finds its problems there. Adapted for YAGSL on
# REV hardware (SPARK MAX and SPARK Flex, NEO, NEO 550 and Vortex, a Through Bore absolute encoder
# on each steering SPARK's data port) from Industrial Monitor Direct's swerve troubleshooting guide.
CAUSES = [            # (key, name, what it is, where it lives)
    ("ids", "A CAN ID in the wrong module file",
     "A SPARK answers on an ID that the code gives to another corner. Each MAXSwerve corner has two: "
     "its drive SPARK and its steering SPARK. Its absolute encoder has none of its own: it reports "
     "through the steering SPARK, so it moves with that ID.",
     "drive.id and angle.id in each module file; each SPARK's ID in the REV Hardware Client"),
    ("location", "A corner in the wrong place",
     "The module file says the corner is somewhere it isn't: a swapped sign, or the wrong units "
     "(YAGSL takes inches).",
     "location.front and location.left in each module file"),
    ("inversion", "Something counting the wrong way",
     "A motor, an encoder or the gyro counts opposite to what the code expects.",
     "inverted.drive, inverted.angle and absoluteEncoderInverted in each module file; invertedIMU in "
     "swervedrive.json"),
    ("calibration", "A zero or a size that's off",
     "An absolute encoder offset, the gyro's zero, a gear ratio or the wheel size doesn't describe "
     "this robot, or the steering motor's encoder was set from a bad read at boot.",
     "absoluteEncoderOffset in each module file; physicalproperties.json; the gyro's zero"),
]
# The configuration checks (yagslcfg.lint ids) that show each cause in the files, no robot needed.
CAUSE_LINT = {
    "ids": ["can_duplicate"],
    "location": ["location_sign", "location_units"],
    "inversion": ["drive_inversion_mixed", "abs_inversion_mixed", "angle_inversion_mixed"],
    "calibration": ["offsets_duplicate", "offsets_round"],
}


def causes_of(symptom_id):
    """The causes a problem is listed under in CAUSES_OF, most likely first: Troubleshoot's Group by
    cause, for mentors (decision 119: students start from what the robot is doing)."""
    return list(CAUSES_OF.get(symptom_id, []))


def cause_states(lint_findings):
    """Each cause as the files show it: ``bad`` for an error, ``warn`` for a warning, ``ok`` with
    neither, and the findings' titles. Only the files: a clean file can still hide a swapped cable."""
    out = []
    for key, name, _what, _where in CAUSES:
        hits = [f for i in CAUSE_LINT[key] for f in lint_findings if f["id"] == i]
        state = "bad" if any(h["level"] == "error" for h in hits) else "warn" if hits else "ok"
        out.append({"id": key, "name": name, "state": state, "found": [h["title"] for h in hits]})
    return out


def deployed_state(files, motors, settings=None):
    """The robot's own CAN IDs against the module files: does the robot run these files?

    ``files`` is {module: {"drive": id, "angle": id}} from the laptop's module files; ``motors``
    is the robot's published motor list (names "<module> drive" and "<module> steer", each with its
    can_id). ``idle`` with no robot, or a robot that doesn't publish its IDs.

    Decision 555: ``settings`` (sparkset.of_robot) is what each SPARK says it has against the files. The same
    CAN IDs alone don't say the robot runs these files, so without it the chip says only that. ``chip`` is the
    result in a few words."""
    if not motors:
        return {"state": "idle", "text": "Connect to compare the robot's CAN IDs with these files.", "found": []}
    robot = {r.get("name"): r.get("can_id") for r in motors if r.get("name")}
    found, compared = [], 0
    for module, ids in files.items():
        for part, word in (("drive", "drive"), ("angle", "steer")):
            have = robot.get(f"{module} {word}")
            if have is None or ids.get(part) is None:
                continue
            compared += 1
            if int(have) != int(ids[part]):
                found.append(f"{module} {word}: the robot runs CAN ID {int(have)}, the file says {int(ids[part])}")
    if not compared:
        return {"state": "idle", "text": "The robot doesn't publish its CAN IDs.", "found": []}
    if found:
        return {"state": "bad", "text": "The robot runs other CAN IDs than these files: deploy them.", "found": found,
                "chip": "Found: the robot runs other CAN IDs"}
    if not settings:
        return {"state": "ok", "text": f"The robot runs these files' CAN IDs ({compared} motors).", "found": [],
                "chip": "Checked: the robot runs these files' CAN IDs"}
    told, odd = [t for _, t in sparkset.lines(settings)], settings["odd"]
    if odd:
        return {"state": "bad", "text": SPARK_SETTINGS_FIX, "found": told + [SPARK_SETTINGS_FIX],
                "chip": f"Found: {'a SPARK has' if len(odd) == 1 else f'{len(odd)} SPARKs have'} other settings"}
    if settings["all"]:
        fix = "Deploy these files, or look for robot code that sets them after YAGSL does."
        return {"state": "warn", "text": fix, "found": told + [fix], "chip": "Maybe: the robot runs other files"}
    if not settings["files"]:
        return {"state": "ok", "text": f"The robot runs these files' CAN IDs, and its {settings['compared']} swerve SPARKs "
                "agree on their settings.", "found": [], "chip": "Checked: the robot runs these files' CAN IDs"}
    return {"state": "ok", "text": f"The robot runs these files' CAN IDs, and its {settings['compared']} swerve SPARKs "
            "say they have the files' gains, limits, ramps and directions.", "found": [],
            "chip": "Checked: the robot runs these files"}


# Each problem's likely causes, most likely first: Group by cause.
CAUSES_OF = {
    "robot_wrong_direction": ["inversion"],
    "drives_sideways": ["ids", "location"],
    "field_relative_wrong": ["inversion", "calibration"],
    "pod_oscillates": ["inversion"],
    "pod_wrong_direction": ["calibration", "inversion"],
    "wheel_backwards": ["inversion", "calibration"],
    "sim_ok_robot_wrong": ["ids", "inversion", "calibration"],
    "wrong_after_restart": ["calibration"],
    "auto_inaccurate": ["calibration", "location"],
}


def groups(symptom_id):
    """``{"issues": [...], "devices": [...]}``: the groups a problem shows under."""
    issues, devices = GROUPS[symptom_id]
    return {"issues": list(issues), "devices": list(devices)}


# Questions the configuration files fully answer: when the linter finds nothing, "fine" is offered
# as a suggestion. Every other question a clean config can't settle - copied offsets look like real
# ones, all four modules inverted alike look consistent, a rise time needs a run, a slip current
# needs measuring - so nothing is suggested there, and a person answers.
SETTLED_BY_CONFIG = {
    ("wheel_backwards", "Do all four modules have the same drive inversion"),
    ("pod_oscillates", "Is the steering ramp near"),
    ("pod_oscillates", "Is the drive kP gentle"),
    ("pod_slow", "Is the steering ramp rate no more than"),
    ("pod_slow", "Is the steering current limit 15 A or more"),
    ("robot_slow", "Do the drive current limit and the drive ramp"),
    ("gear_ratio", "Are the gear ratios in the files real ones"),
    ("robot_slow", "Is the max speed handed to YAGSL"),
    ("cuts_out", "Is four times the drive current limit sensible"),
    ("auto_inaccurate", "Does PathPlanner's robot config match YAGSL's"),
    ("auto_first_run", "Does the robot code build the auto at startup"),
    ("auto_first_run", "Does the robot code run PathPlanner's warmup"),
    ("auto_first_run", "Does every auto reset odometry"),
    ("twitchy", "Is the max speed handed to YAGSL"),
    ("twitchy", "Is the drive kP gentle"),
}


def sweep(lint_findings=(), monitor_flags=(), net=None, live=None):
    """Every problem at once (Run diagnostics, decision 123): what the robot's files, its live checks
    and the network check show, as findings a student can act on.

    A finding is one piece of evidence (a lint title, a live flag's sentence, a failed network check)
    with the problems it shows up in, the check that failed in each (so the page opens the problem
    there), and the cause and fix of the easiest such check. One inverted drive shows up in several
    problems; it is one finding. Evidence no check asks about still counts. Easiest tier first, then
    the finding that explains the most problems.
    """
    lint_said = {f.get("title") or f["id"]: f for f in lint_findings}
    flag_said = {" ".join(x for x in (f.get("module"), f.get("text") or f["rule"]) if x): f for f in monitor_flags}
    net_bad = {x.get("title"): x for x in (net or {}).get("checks") or [] if x.get("level") == "fail"}
    live_bad = {x.get("title") for x in live or [] if x.get("level") == "fail"}       # decision 479

    def source(evidence):
        if any(e in flag_said or e in live_bad for e in evidence):
            return "robot"
        if any(e in net_bad for e in evidence):
            return "network"
        return "files"

    def state(evidence):
        if any(e in flag_said or e in net_bad or e in live_bad for e in evidence):
            return "bad"
        return "bad" if any((lint_said.get(e) or {}).get("level") == "error" for e in evidence) else "warn"

    groups = {}
    for s in SYMPTOMS:
        ev = evaluate(s["id"], lint_findings, monitor_flags, net, live)
        i = ev.get("first_failing")
        if i is None:
            continue
        c = ev["checks"][i]
        key = tuple(c.get("evidence") or ())
        g = groups.get(key)
        if g is None or c.get("tier", 1) < g["tier"]:
            g = groups[key] = dict(g or {"problems": []}, evidence=list(key), tier=c.get("tier", 1),
                                   short=c.get("short"), cause=c["if_no"], fix=c["fix"], where=c["where"])
        g["problems"].append({"id": s["id"], "title": s["title"], "check": i, "short": c.get("short")})
    covered = {e for k in groups for e in k}
    for title, f in lint_said.items():
        if f.get("level") in ("error", "warn") and title not in covered:
            groups[(title,)] = {"evidence": [title], "tier": 1, "short": None, "cause": f.get("why", ""),
                                "fix": "", "where": LAPTOP, "problems": []}
    for said, f in flag_said.items():
        if said not in covered:
            sym = MERGED.get(f.get("symptom"), f.get("symptom"))
            groups[(said,)] = {"evidence": [said], "tier": 1, "short": None, "cause": f.get("detail") or "",
                               "fix": "", "where": DISABLED,
                               "problems": [{"id": sym, "title": BY_ID[sym]["title"], "check": None, "short": None}]
                               if sym in BY_ID else []}
    for title, x in net_bad.items():
        if title not in covered:
            groups[(title,)] = {"evidence": [title], "tier": 1, "short": None, "cause": x.get("why", ""),
                                "fix": "", "where": LAPTOP, "problems": []}
    out = []
    for g in groups.values():
        out.append(dict(g, source=source(g["evidence"]), state=state(g["evidence"])))
    out.sort(key=lambda g: (g["tier"], g["state"] != "bad", -len(g["problems"])))
    return out


NET_WALKS_MOST = 3     # a line names this many problems at most: the report is a way in, not a second list


def net_walks(net_checks):
    """Decision 735: for each line of the network check that is not fine, the problems whose walk reads it:
    ``{line id: [{"id", "title", "check", "short"}]}``. The report showed such a line with a paragraph on
    what to look at, and left a person to guess which problem to open; the walk that asks its checks one at
    a time was a list away. A problem is named once, for its easiest check that reads the line; the easiest
    such checks first, then the order of the problems' own list. A line about one kind of controller
    (decision 619) names only the checks about that kind, as :func:`evaluate` reads it. A line no check
    reads, and a line that is fine, are not in it."""
    out = {}
    for x in net_checks or []:
        lid = x.get("id")
        if not lid or lid in out or x.get("level") not in ("fail", "warn"):
            continue
        who = dslog.reboot_kinds(x["devices"]) if x.get("devices") else None
        found = []
        for order, s in enumerate(SYMPTOMS):
            reads = [(c.get("tier", 1), i) for i, c in enumerate(s["checks"])
                     if lid in (c.get("auto") or {}).get("net", ())
                     and (not c["auto"].get("who") or who is None or c["auto"]["who"] in who)]
            if reads:
                tier, i = min(reads)
                found.append((tier, order, {"id": s["id"], "title": s["title"], "check": i,
                                            "short": s["checks"][i].get("short")}))
        if found:
            out[lid] = [p for _tier, _order, p in sorted(found, key=lambda f: f[:2])[:NET_WALKS_MOST]]
    return out


OLD_DAYS = 7           # a result older than this was a different robot, near enough
# Which gains a test's result depends on: changed since, the result is of another tune.
TEST_GAINS = {"steer_step": ("Steer/",), "drive_step": ("Drive/", "FF/"), "straight": ("Drive/", "FF/"),
              "spin": ("Steer/", "Drive/", "FF/", "Chassis/"), "drive_ff": (), "slip": ()}


def _ago(seconds):
    m = max(0, seconds) / 60
    for size, word in ((1440, "day"), (60, "hour"), (1, "minute")):
        if m >= size:
            n = int(m // size)
            return f"{n} {word}{'' if n == 1 else 's'} ago"
    return "just now"


def _changed(was, live, prefixes):
    """The gains under ``prefixes`` the robot has now that aren't what the run had."""
    num = lambda v: isinstance(v, (int, float))  # noqa: E731
    return sorted(k for k, v in (live or {}).items() if any(k.startswith(p) for p in prefixes) and num(v) and num(was.get(k))
                  and abs(v - was[k]) > 1e-3 * max(abs(v), abs(was[k]), 1e-6))


def add_runs(ev, runs, robot=None, now=None, live=None, load=None):
    """Decision 394: beside each check that asks for a test, the newest finished run of it already saved
    for this robot, in the same place (blocks or floor): ``last_run`` ``{"file", "ago", "env", "summary",
    "missed", "doubts"}``, or None. It never answers the check: ``doubts`` says why it may no longer hold
    (old, or the gains it ran with aren't ``live``, the robot's now). ``runs``: run summaries newest
    first, or (decision 416) a function giving them for one test, so a test's last run is found however
    many other runs were saved since."""
    import datetime

    now = now or datetime.datetime.now()
    for c in ev["checks"]:
        a = c.get("action") or {}
        if a.get("type") != "run" or a.get("test") == "capture":
            continue
        c["last_run"] = None
        rows = runs(a["test"]) if callable(runs) else runs
        r = next((r for r in rows if r.get("test") == a["test"] and r.get("outcome") == "DONE" and not r.get("practice")
                  and r.get("env") not in ("SIM", None) and a.get("env") in (None, "ANY", r["env"])
                  and (not robot or r.get("robot") == robot)), None)
        try:
            age = (now - datetime.datetime.strptime(str(r["saved"])[:15], "%Y%m%d-%H%M%S")).total_seconds()
        except (KeyError, TypeError, ValueError):
            continue
        doubts = ["It's old: parts, carpet and code change."] if age > OLD_DAYS * 86400 else []
        changed = _changed(r.get("gains") or {}, live, TEST_GAINS.get(a["test"], ()))
        if changed:
            doubts.append(f"The robot's gains have changed since ({', '.join(changed[:3])}{' and more' if len(changed) > 3 else ''}).")
        missed = []
        if load:
            try:
                rep = (load(r["file"]) or {}).get("report") or {}
                missed = [f["title"] for f in rep.get("findings") or [] if f.get("level") in ("error", "warn")][:3]
            except (OSError, ValueError):
                pass
        c["last_run"] = {"file": r["file"], "ago": _ago(age), "env": r["env"], "summary": r.get("summary") or "",
                         "missed": missed, "doubts": doubts, "age_s": round(age)}
    return ev


BEFORE_FIX = "It was made before the fix."


def runs_before_fix(ev, fixed, now=None):
    """Decision 689: a run made before a check's fix was marked done says what the robot did before the fix.
    ``fixed``: ``{check: when its newest fix was marked done, unix seconds}``. Such a check's ``last_run``
    gets the doubt :data:`BEFORE_FIX`, so the page says to run it again and :func:`fresh_runs` takes no
    answer from it. Call it before :func:`fresh_runs`."""
    import time

    now = time.time() if now is None else now
    for i, c in enumerate(ev.get("checks") or []):
        r = c.get("last_run")
        if r and i in (fixed or {}) and r.get("age_s") is not None and now - r["age_s"] <= fixed[i] and BEFORE_FIX not in r["doubts"]:
            r["doubts"] = [*r["doubts"], BEFORE_FIX]
    return ev


def fresh_runs(ev, files):
    """Decision 468: a test run made while this problem's case is open speaks to the check that asked
    for it. ``files``: the case's saved runs. When a check's newest run is one of them and nothing has
    changed since (no ``doubts``), it suggests the answer: Yes when it found nothing wrong, No with
    what it found as the ``evidence``. A suggestion: the person still answers. A check the evidence
    already answered keeps that answer."""
    for c in ev.get("checks") or []:
        r = c.get("last_run")
        if not r or r.get("file") not in files or r.get("doubts") or c.get("auto_answer"):
            continue
        c["suggest"] = "no" if r.get("missed") else "yes"
        c["suggest_by"] = "run"
        if r.get("missed"):
            c["evidence"] = list(r["missed"])
        else:
            c.pop("evidence", None)
    return ev


# Decision 512: what each of the stick questions can be answered from.
STICK_CHECKS = {("wont_drive_straight", "Turning stick reads 0"): "rest", ("creeps_when_idle", "Sticks read 0 let go"): "rest",
                ("wont_drive_straight", "Turning stick has a deadband"): "code",
                ("creeps_when_idle", "Every stick has a deadband"): "code"}
# Decision 771: the checks whose fix changes the sticks, their deadband or the controller itself. A joystick check
# counts for days, so only these make a saved one old: a CAN plug pushed home says nothing of a stick.
STICK_FIXES = frozenset(STICK_CHECKS) | {("pod_oscillates", "Setpoints still, sticks centered"), ("twitchy", "Stick inputs shaped"),
                                         ("button_wrong", "The button itself works"), ("button_wrong", "Laptop sees the controller")}


def add_sticks(ev, code=None, rest=None):
    """Decision 512: the stick questions' suggestions. ``code``: ``controllers.deadband_answer``, what the
    robot's code does; ``rest``: ``controllers.rest_answer``, what the last saved joystick checks measured.
    Each ``{"level": "ok" or "warn", "said"}`` or None. A suggestion: the person still answers.

    Decision 693: ``rest`` with the level "before" is from joystick checks saved before this check's fix. It
    suggests nothing: the check carries its words as ``sticks_before`` and the page says to run it again.
    Decision 771: with ``for``, the fix was another check's (STICK_FIXES), and the page names it: ``before_for``."""
    for c in ev.get("checks") or []:
        by = STICK_CHECKS.get((ev.get("id"), c.get("short")))
        x = {"code": code, "rest": rest}.get(by)
        if x and not c.get("auto_answer") and not c.get("suggest"):
            if x["level"] == "before":
                c["sticks_before"] = x["said"]
                if x.get("for"):
                    c["before_for"] = x["for"]
                continue
            c.update(suggest="yes" if x["level"] == "ok" else "no", suggest_by="code" if by == "code" else "sticks",
                     evidence=[x["said"]])
    return ev


# Decision 766: the checks that run the Wiring tab's Wiggle test. Its result speaks to them for this long after
# it ended: a plug can be moved and a cable pulled in the time since.
WIGGLE_CHECKS = frozenset({("jerky", "Wiggle test clean"), ("cuts_out", "Wiggle test clean"),
                           ("can_errors", "Wiggle test finds no blink")})
# Decision 767: the check that opens the Wiring tab's Termination check (two meter readings, robot off), which
# its verdict speaks to in the same way and for as long.
OHMS_CHECKS = frozenset({("can_errors", "CAN reads 60 ohms, robot off")})
TOOL_FRESH_S = WIGGLE_FRESH_S = 900.0
# Decision 768: the checks with the hand test beside them (web/handtest.js), and for each what it asks: which parts
# are moved ("wheel" rolled, "steer" turned), and which findings answer it No. "swap": another corner moved.
# "back": it counted backwards. "nothing": no corner moved. The straight check is a live reading, not a test that ends.
HAND_CHECKS = {
    ("robot_wrong_direction", "Wheels count up rolled forward"): (("wheel",), ("back", "swap")),
    ("drives_sideways", "One wheel rolled, one moves"): (("wheel",), ("swap",)),
    ("drives_sideways", "One module turned, one moves"): (("steer",), ("swap",)),
    ("sim_ok_robot_wrong", "Each corner moves alone"): (("wheel", "steer"), ("swap",)),
    ("drive_encoder", "Each wheel counts up, alone"): (("wheel",), ("back", "swap", "nothing")),
}


def hand_said(found):
    """What a hand test found, as one line: the first finding in its own words, and how many more there are."""
    first = str(found[0].get("text") or "").split(". ")[0].strip().rstrip(".?")
    more = len(found) - 1
    return first + (f", and {more} more finding{'s' if more > 1 else ''}" if more else "")


def hand_says(hand, kinds, whats):
    """What the last hand test says to a check that asks about ``kinds`` and is answered No by ``whats``:
    ``{"ok", "said", "t"}``, or None. Yes only from a test walked to its end with nothing at all found on those
    parts. A finding the check does not ask about (a wheel that counts backwards, for "does only that corner
    move?") is neither: the person answers, with the finding shown beside the question."""
    if not hand or not set(kinds) <= set(hand.get("kinds") or ()):
        return None
    mine = [r for r in hand.get("results") or [] if r.get("kind") in kinds and r.get("what") != "ok"]
    bad = [r for r in mine if r.get("what") in whats]
    if bad:
        return {"ok": False, "said": hand_said(bad), "t": hand.get("t")}
    if hand.get("done") and not mine:
        return {"ok": True, "said": "Every corner moved alone, and the right way", "t": hand.get("t")}
    return None


def add_hand(ev, hand, fixed, now, last=None):
    """Decision 768: the hand test's verdict, laid on the check it runs beside as :func:`add_wiggle` lays the
    Wiggle test's. ``hand``: ``{"kinds", "done", "results": [{"kind", "what", "text"}], "t"}`` or None; a test
    from before the check's fix is ``hand_before``."""
    for (sid, short), (kinds, whats) in HAND_CHECKS.items():
        if sid == ev.get("id"):
            _add_tool(ev, {(sid, short)}, "hand", hand_says(hand, kinds, whats), fixed, now, last)
    return ev


def add_ohms(ev, found, fixed, now, last=None):
    """Decision 767: the Termination check's newest verdict, laid on the check that asks for the reading as
    :func:`add_wiggle` lays the Wiggle test's. ``found`` as there; before the fix it is ``ohms_before``."""
    return _add_tool(ev, OHMS_CHECKS, "ohms", found, fixed, now, last)


def add_wiggle(ev, found, fixed, now, last=None):
    """Decision 766: what the last whole Wiggle test on this robot says to the check that sent a person to it.
    ``found``: ``{"ok": bool, "said": str, "t": unix seconds}`` or None; ``fixed``: ``{check: unix seconds}``, when
    each check's fix was marked done in the open case; ``now``: unix seconds. A test that ended in the last
    WIGGLE_FRESH_S suggests the answer: Yes when nothing dropped, No with what it found. A suggestion: the
    person still answers. One from before the check's fix suggests nothing: the check carries its words as
    ``wiggle_before`` and the page says to run it again. An answer the tool already has stands.
    Decision 770: ``last`` (caselog.last_fix) is the newest fix marked done in any problem. A result from before
    it is from before a change to the robot too: ``before_for`` then says which check that fix was for."""
    return _add_tool(ev, WIGGLE_CHECKS, "wiggle", found, fixed, now, last)


def _add_tool(ev, checks, by, found, fixed, now, last=None):
    """What one of the tool's own tests, opened from a check, found: on ``checks`` as a suggestion from ``by``."""
    if not found or not found.get("t") or not 0 <= now - found["t"] <= TOOL_FRESH_S:
        return ev
    for i, c in enumerate(ev.get("checks") or []):
        if (ev.get("id"), c.get("short")) not in checks or c.get("auto_answer") or c.get("suggest"):
            continue
        own = bool((fixed or {}).get(i) and found["t"] < fixed[i])
        if own or (last and found["t"] < last["t"]):
            c[by + "_before"] = found["said"]
            if not own and last.get("for"):
                c["before_for"] = last["for"]
            continue
        c.update(suggest="yes" if found.get("ok") else "no", suggest_by=by, evidence=[found["said"]])
    return ev


# Decision 664: the checks of "The code won't build or deploy" that a deploy from this page settles, and how far
# each way a deploy can end got. True: it got past that step. False: it stopped there. Only what is certain: a
# compile error says nothing of the robot, and a robot that wasn't found says nothing of the code.
DEPLOY_CHECKS = {"Code compiles": "compile", "Libraries on this laptop": "library", "Laptop reaches the robot": "robot",
                 "roboRIO image this season's": "image", "Deploy runs to the end": "end"}
_DEPLOY_PAST = dict.fromkeys(("compile", "library", "robot", "image"), True)
_DEPLOY_GOT = {"compile": {"compile": False}, "library": {"library": False}, "no_robot": {"robot": False},
               "half": dict(_DEPLOY_PAST, end=False), "done": dict(_DEPLOY_PAST, end=True)}


def add_deploy(ev, job):
    """Decision 664: how the last deploy from this page ended speaks to those checks. ``job``: deploying.Job's
    view. The step it stopped at suggests No, in the deploy's own words; the steps it got past suggest Yes. A
    suggestion: the code may have changed since, so the person still answers. Putting an earlier copy back
    builds nothing, so it says nothing here."""
    job = job or {}
    how = None if job.get("back") else "done" if job.get("state") == "done" else job.get("why") if job.get("state") == "error" else None
    got = _DEPLOY_GOT.get(how)
    if ev.get("id") != "wont_deploy" or not got:
        return ev
    said = " ".join(x for x in (str(job.get("text") or "").strip(), "; ".join(job.get("lines_out") or [])[:240]) if x)
    for c in ev.get("checks") or []:
        step = DEPLOY_CHECKS.get(c.get("short"))
        if got.get(step) is None or c.get("auto_answer") or c.get("suggest"):
            continue
        c.update(suggest="yes" if got[step] else "no", suggest_by="deploy",
                 evidence=[said if not got[step] else "It ran to its end." if step == "end" else "It got past this step."])
    return ev


def from_log(ev, log, before=()):
    """Decision 505: the problem was opened from one the match logs show. ``log``: ``{"check", "said"}``,
    the check its evidence points at and what the logs saw. That check carries the words as ``from_log``
    and the page asks it first. It answers nothing: a log can't see whether a plug is latched.

    Decision 692: ``before``: the checks, by number, whose fix was marked done after the logs pointed here.
    No match has been played since, so for them the logs are from before the fix: the check carries
    ``from_log_before`` and the page says so, where it used to read as if the logs had looked again."""
    short, said = str((log or {}).get("check") or ""), str((log or {}).get("said") or "").strip()[:240]
    for i, c in enumerate(ev.get("checks") or []):
        if said and c.get("short") == short:
            c["from_log"] = said
            if i in (before or ()):
                c["from_log_before"] = True
    return ev


TEAM_NET = "10.TE.AM"       # how a check writes an address on a robot's network, for any team


def team_net(team):
    """``"10.17.45"`` for team 1745: how every address on its robot's network starts (254 is 10.2.54, 17451 is
    10.174.51). None when there is no team to name."""
    try:
        t = int(team)
    except (TypeError, ValueError):
        return None
    return f"10.{t // 100}.{t % 100}" if 0 < t <= 25599 else None


def _ours(text, net3):
    return text.replace(TEAM_NET, net3) if isinstance(text, str) else text


def own_address(ev, team):
    """Decision 746: a check that names an address names this robot's. "Does the robot (10.TE.AM.2) answer?" left a
    student to work the numbers out of the team number; with the team known the page says 10.17.45.2. Only what a
    person reads changes: the question, how to look, the cause and the fix. ``short`` is what an answer is filed
    under (caselog.short_of) and stays as written. Each check is copied first, so SYMPTOMS is not touched."""
    net3 = team_net(team)
    if not net3 or "checks" not in ev:
        return ev
    out = []
    for c in ev["checks"]:
        c = dict(c)
        for f in ("q", "how", "if_no", "fix"):
            if f in c:
                c[f] = _ours(c[f], net3)
        if c.get("ask"):
            c["ask"] = {k: _ours(v, net3) for k, v in c["ask"].items()}
        out.append(c)
    ev["checks"] = out
    return ev


def own_findings(findings, team):
    """The same for what a sweep found (decision 746): the cause and the fix it shows are a check's."""
    net3 = team_net(team)
    for f in findings if net3 else ():
        for k in ("cause", "fix"):
            if k in f:
                f[k] = _ours(f[k], net3)
    return findings


def unasked(symptom_id, lint_findings=()):
    """Decision 466: the errors in the robot's files that none of this problem's checks asks about,
    as their titles. A problem's page names them, because a file the robot can't read right explains
    more than one symptom."""
    sym = BY_ID[MERGED.get(symptom_id, symptom_id)]
    asked = {x for c in sym["checks"] for x in (c.get("auto") or {}).get("lint", [])}
    return [f.get("title") or f["id"] for f in lint_findings if f.get("level") == "error" and f["id"] not in asked]


def evaluate(symptom_id, lint_findings=(), monitor_flags=(), net=None, live=None, unread=None, net_before=None):
    """Pre-answers what the evidence settles.

    Each check may get ``auto_answer = "no"`` when evidence shows the problem (the linter or the
    live monitor found it), and ``suggest = "yes"`` when the configuration fully answers the question
    and the linter found nothing. A suggestion is never an answer: the person still presses Yes or
    No. ``first_failing`` is the index of the first check the evidence says fails.

    Decision 466: a warning from the network check (it reads the Driver Station's last log too) is
    softer than a failure, so it gives ``suggest = "no"`` with its line as the ``evidence``.
    Decision 467: a check a config finding answered carries that finding's own change, ``fixes``
    ``[{"title", "kind": "edit", "file", "path", "value"}`` or ``{"kind": "manual", "file", "instruction"}]``.
    Decisions 479 and 480: ``live`` is what the robot itself says right now (:func:`live_checks`). A
    reading that fails answers "no" like any other evidence. One that warns gives ``suggest = "no"``,
    and one that is fine ``suggest = "yes"``, both with ``suggest_by = "live"`` and the reading as the
    ``evidence``. What the robot says now outranks a warning from an older log on the same check.
    Decision 762: except a reading of something that comes and goes (``moment``: a controller on CAN, a
    fault) that is fine now: the log's warning stands.
    Decision 601: ``unread`` is yagslcfg.not_judged: the config checks that had nothing to read. A question
    they were to settle gets no suggestion, and ``not_judged`` says why.
    Decision 687: ``net_before`` is ``{check: {"ids": [...], "ran": bool}}``, for the checks a fix was marked
    done on: the network check's lines that say nothing newer than that fix (a Driver Station session that
    has added nothing to them since, a match log from before it, or a network check that has not run since:
    ``ran`` False). They are no evidence against the fix. With nothing else found, the check gets
    ``net_before`` (those lines) and ``net_before_ran``, and a person tests it again.
    Decision 690: a failure of the network check on such a check that is not one of those lines, from a
    run after the fix, gives ``since_fix``: it is new since the fix.
    """
    symptom_id = MERGED.get(symptom_id, symptom_id)   # an old link to a problem merged in decision 299
    sym = BY_ID[symptom_id]
    lint_ids = {f["id"] for f in lint_findings}
    flags = {f["rule"] for f in monitor_flags}
    # Evidence in words a student reads: the finding's title and the flag's sentence, not their ids.
    lint_said, flag_said = {}, {}
    for f in lint_findings:
        lint_said.setdefault(f["id"], []).append(f.get("title") or f["id"])
    for f in monitor_flags:
        flag_said.setdefault(f["rule"], []).append(" ".join(x for x in (f.get("module"), f.get("text") or f["rule"]) if x))
    # The last network check: what failed, by id, with its title as the evidence; and what passed.
    net_checks = (net or {}).get("checks") or []
    net_bad = {}
    for x in net_checks:
        if x.get("level") == "fail":
            net_bad.setdefault(x.get("id"), x.get("title"))
    net_warn = {}
    for x in net_checks:
        if x.get("level") == "warn" and x.get("id") not in net_bad:
            net_warn.setdefault(x.get("id"), x.get("title"))
    net_ok = {x.get("id") for x in net_checks if x.get("level") == "ok"} - set(net_bad) - set(net_warn)
    # Decisions 682 and 683: the lines read from a log of an earlier day (the Driver Station's last session, the
    # robot's last match log), with their age in words.
    net_old = {x.get("id"): x["old"] for x in net_checks if x.get("old")}
    # Decision 685: the lines of a session that could not have shown the fault: neither fine nor not fine.
    net_thin = {x.get("id"): x.get("title") for x in net_checks if x.get("thin")}
    # Decision 619: which kinds of controller a line is about, when it names them.
    net_who = {x["id"]: dslog.reboot_kinds(x["devices"]) for x in net_checks if x.get("devices")}
    now = {x["id"]: x for x in live or []}
    fixes = {}
    for f in lint_findings:
        fix = f.get("fix") or {}
        if fix.get("kind") in ("edit", "manual"):
            fixes.setdefault(f["id"], []).append(dict(fix, title=f.get("title") or f["id"]))
    out = {k: v for k, v in sym.items() if k != "checks"}
    checks, first = [], None
    for i, c in enumerate(sym["checks"]):
        c = dict(c)
        auto = c.get("auto") or {}
        hits = [t for x in auto.get("lint", []) if x in lint_ids for t in lint_said[x]]
        hits += [t for x in auto.get("monitor", []) if x in flags for t in flag_said[x]]
        asks = [x for x in auto.get("net", []) if not auto.get("who") or x not in net_who or auto["who"] in net_who[x]]
        # Decision 687: what the network check said before this check's fix is not held against the fix.
        gone = (net_before or {}).get(i) or {}
        was = [net_bad.get(x) or net_warn[x] for x in asks if x in (gone.get("ids") or ()) and (x in net_bad or x in net_warn)]
        if was:
            asks = [x for x in asks if x not in gone["ids"]]
        new = [net_bad[x] for x in asks if x in net_bad]
        hits += new
        seen = [now[x] for x in auto.get("live", []) if x in now]
        hits += [x["title"] for x in seen if x["level"] == "fail"]
        # Decision 762: "fine right now" is never said over a log's warning about something that comes and goes.
        if seen and all(x["level"] == "ok" and x.get("moment") for x in seen) and any(x in net_warn for x in asks):
            seen = []
        if auto:
            if hits:
                c["auto_answer"] = "no"
                c["evidence"] = hits
                # Decision 690: found by a network check that ran after this check's fix, in a line that is not
                # from before it: the fix did not hold, and the page says so.
                if new and gone.get("ran"):
                    c["since_fix"] = True
                found = [x for lid in auto.get("lint", []) for x in fixes.get(lid, [])]
                if found:
                    c["fixes"] = found
                if first is None:
                    first = i
            elif seen and all(x["level"] in ("ok", "warn") for x in seen):
                c["suggest"] = "no" if any(x["level"] == "warn" for x in seen) else "yes"
                c["suggest_by"] = "live"
                c["evidence"] = [x["title"] for x in seen if x["level"] == "warn"] or [x["title"] for x in seen]
            elif any(x in net_warn for x in asks):
                c["suggest"] = "no"
                c["suggest_by"] = "net"
                c["evidence"] = [net_warn[x] for x in asks if x in net_warn]
                # Decision 682: when every line of it is that old, the page asks whether it is still so.
                then = [net_old.get(x) for x in asks if x in net_warn]
                if all(then):
                    c["suggest_old"] = then[0] if len(set(then)) == 1 else "on earlier days"
            elif "lint" in auto and "monitor" not in auto and any(
                    symptom_id == sid and c["q"].startswith(prefix) for sid, prefix in SETTLED_BY_CONFIG):
                why = next(((unread or {})[x] for x in ("*", *auto["lint"]) if x in (unread or {})), None)
                c.update({"not_judged": why} if why else {"suggest": "yes"})
            elif any(x in net_ok for x in asks):
                # The network check found this part fine. A suggestion: the person still answers.
                c["suggest"] = "yes"
                c["suggest_by"] = "net"
        # Decision 677: where a check the network check looks at stands. "unrun": no network check has run
        # (it needs no robot connected, so the page offers it instead of asking a person to connect first);
        # "said": its last run has a line on this check; "quiet": it ran with nothing to read for it, which
        # is not the same as fine.
        if was and c.get("auto_answer") != "no" and c.get("suggest") != "no":
            c["net_before"] = was
            if gone.get("ran"):
                c["net_before_ran"] = True
            if c.get("suggest_by") == "net":      # another of its lines was fine: not an answer for what was fixed
                del c["suggest"], c["suggest_by"]
        if auto.get("net"):
            c["net"] = ("unrun" if not net_checks
                        else "said" if was or any(x in net_bad or x in net_warn or x in net_ok for x in asks) else "quiet")
            # Decision 685: it looked, and the session was too short or too quiet to say. The page says why.
            if c["net"] == "quiet" and any(x in net_thin for x in asks):
                c["net_thin"] = [net_thin[x] for x in asks if x in net_thin]
        checks.append(c)
    out["checks"] = checks
    out["first_failing"] = first
    return out
