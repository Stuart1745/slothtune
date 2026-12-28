"""Slips in the settings files that nothing else speaks up about (decision 589).

A misspelled name, a word where a number goes, or a number that can't be right reads without an error:
the robot takes its usual value, or the wrong one, and says nothing on the laptop until it is deployed.
:func:`check` compares slothtune.json with every setting the robot library and these tools read, and the
YAGSL files' gains and limits with what they can be. Each slip is one finding of the configuration check.

A name is only called wrong where the list of names is complete (``closed``), or when it is one or two
letters from a name that is read. A name that starts with "_" is a note, as everywhere in these files.
"""
import difflib
import math

NUM, YES_NO, WORD, LIST, GROUP, ANY = "number", "true or false", "word", "list", "group", "any"


def num(lo=None, hi=None, why=""):
    return {"is": NUM, "lo": lo, "hi": hi, "why": why}


def group(closed=True, each=None, **keys):
    """Settings in { }: ``keys`` are those read, ``each`` what every other name holds (a group by name)."""
    return {"is": GROUP, "keys": keys, "closed": closed, "each": each}


B, W, L, A = {"is": YES_NO}, {"is": WORD}, {"is": LIST}, {"is": ANY}


def word(*choices):
    return {"is": WORD, "choices": choices}


NEG = "A gain below 0 pushes away from the target instead of toward it, so the motor runs away."
PORT = ("The Driver Station has ports 0 to 5. The robot code asks for this one on every loop, and a robot "
        "with an older Sloth Tune library stops there.")
FRAME = num(0, 65535)
VOLTS = num(9, 13.5, "Tests don't start below this battery voltage. Set too high, none ever starts; set too low, "
                     "they run on a flat battery and measure the battery.")
PID = dict(p=num(0, None, NEG), i=num(0, None, NEG), d=num(0, None, NEG), iz=num(0))
GAINS = dict(PID, kP=PID["p"], kI=PID["i"], kD=PID["d"], kS=num(0), kV=num(0))
METERS = "It is in meters from the robot's center, so this looks like inches. 12 in is 0.305."

# Every setting slothtune.json has (SlothTuneConfig.java, and what these tools keep there).
SLOTHTUNE = group(
    closed=False,
    steerFeedback=word("motor", "absolute"), steerEncoderWarnDeg=num(0, 45),
    robotMassKg=num(1, 100), robotInspectionMassKg=num(1, 100), bumperMassKg=num(0, 30), batteryMassKg=num(0, 15),
    robotMoiKgM2=num(0.01, 50), carpetCorrection=A, advantageScopeTuning=B, canHeard=B,
    angularVelocityCompensation=group(teleop=B, auto=B, coefficient=num(-0.3, 0.3)),
    chassisDiscretization=group(teleop=B, auto=B, dtSeconds=num(
        0.001, 0.2, "It is the time between loops in seconds, 0.02 as a rule. The speeds are divided by it.")),
    headingCorrection=group(enabled=B, deadband=num(0, 1)),
    driveVelocityFilter=group(periodMs=num(0, 100), depth=num(0, 64)),
    encoderAutoSync=group(enabled=B, deadbandDeg=num(0, 45)),
    canandgyro=group(apply=B, yawFramePeriodMs=FRAME, angularPositionFramePeriodMs=FRAME,
                     angularVelocityFramePeriodMs=FRAME, accelerationFramePeriodMs=FRAME, statusFramePeriodMs=num(1, 16383)),
    operator=group(driverPort=num(0, 5, PORT), deadmanPort=num(0, 5, PORT), deadmanButton=num(0, 32),
                   overrideAxes=L, overrideThreshold=num(0.02, 0.9, "It is how far a stick is moved before the "
                                                                    "driver takes over from a test: 0.2 is a fifth of the way.")),
    testLimits=group(
        defaultSpeedCapMps=num(0.1, 7), maxSpeedCapMps=num(0.1, 7), blocksSpeedCapMps=num(0, 7),
        minStartVoltsField=VOLTS, minStartVoltsBlocks=VOLTS,
        impactMps2=num(2, 100, "A test stops at a bump this hard, in m/s²."), blocksYawRateDps=num(1, 360),
        liftMinMpsPerAmpS=num(0.01, 10), carryAmps=num(1, 120)),
    motors=group(closed=False, each=W, guard=B, enforcePolicy=B),
    podGains={"pods": group(steer=group(**PID), drive=group(**PID))},
    driveFeedforward={"pods": group(closed=False, kS=num(0), kV=num(0.01), kA=num())},
    systems=group(each=group(
        closed=False, min=num(), max=num(), maxVelocity=num(0), maxAccel=num(0),
        gains=group(closed=False, **GAINS), model=group(closed=False), gravity=A, keepout=A, shape=A, physics=A,
        units=A, cad=A, link=A)),
    currentSensors=group(each=group(closed=False, mode=word("rise", "drop", "aboveBaseline"), thresholdA=num(0, 200),
                                    holdS=num(0, 5), ignoreS=num(0, 10), baseline=L)),
    holds=group(each=group(closed=False, currentA=num(0, 120), duty=num(-1, 1))),
    cameras=group(each=group(closed=False, x=num(-1.5, 1.5, METERS), y=num(-1.5, 1.5, METERS), z=num(-0.5, 3, METERS),
                             roll=num(-360, 360), pitch=num(-360, 360), yaw=num(-360, 360))),
    vision=group(closed=False, cameras=L, feedPoseEstimator=B, field=word("welded", "andymark")),
    brownoutGuard=group(enabled=B, floorV=num(6.8, 10), startV=num(7, 11), hysteresisV=num(0.05, 2), restoreS=num(0.1, 10),
                        driveMinA=num(10, 80), mechanismMinA=num(5, 80), order=L, never=L),
    batteries=L, batteryGrades=group(each=word("good", "practice", "retire")), batteryRenames=A,
    designs=A, matchChecks=A, logChecks=A, currentBudget=A, keepouts=A, frame=A, knownFailures=L, pathplanner=A)

SOFT = ("The steering kP is motor power for each degree of error: at 0.2 the motor is at full power 5 degrees "
        "from its target. Above that the wheel slams back and forth. 0.01 is a usual start.")
OFF = "At 0 or below the motor has no current to work with."


def _yagsl(year):
    """What the YAGSL files' numbers can be, by file: only what is wrong on any robot."""
    gains = group(closed=False, **PID)
    steer = group(closed=False, **dict(PID, p=num(0, 0.2, SOFT) if year != 2027 else PID["p"]))
    amps = group(closed=False, drive=num(1, 200, OFF), angle=num(1, 200, OFF))
    ramp = group(closed=False, drive=num(0, 5), angle=num(0, 5))
    return {
        "modules/pidfproperties.json": group(closed=False, drive=gains, angle=steer),
        "controllerproperties.json": group(closed=False, heading=group(closed=False, **PID)),
        "modules/physicalproperties.json": group(
            closed=False, currentLimit=amps, statorCurrentLimit=amps, rampRate=ramp, optimalVoltage=num(6, 13),
            wheelGripCoefficientOfFriction=num(0.2, 3)),
    }


def _say(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return f"\"{v[:40]}\""
    if isinstance(v, (int, float)):
        return f"{v:g}"
    return "a list" if isinstance(v, list) else "a group" if isinstance(v, dict) else str(v)


def _meant(v, want):
    """The value a word was meant as: "11.8" is 11.8 and "true" is true; None when it can't be told."""
    if isinstance(v, str):
        t = v.strip()
        if want == YES_NO:
            return {"true": True, "false": False, "on": True, "off": False, "yes": True, "no": False}.get(t.lower())
        try:
            f = float(t)
            return (int(f) if f == int(f) and "." not in t else f) if math.isfinite(f) else None
        except (ValueError, OverflowError):
            return None
    if want == YES_NO and v in (0, 1):
        return bool(v)
    return None


def _near(name, known):
    low = {k.lower(): k for k in known}
    if name.lower() in low:
        return low[name.lower()]
    got = difflib.get_close_matches(name.lower(), low, 1, 0.8)
    return low[got[0]] if got else None


class _Look:
    def __init__(self, rel, pods, ours):
        self.rel, self.pods, self.ours, self.out = rel, pods, ours, []
        self.file = rel.split("/")[-1]

    def add(self, level, fid, title, why, fix=None):
        self.out.append({"level": level, "id": fid, "title": title, "why": why, **({"fix": fix} if fix else {})})

    def edit(self, path, value):
        return {"kind": "edit", "file": self.rel, "path": list(path), "value": value}

    def hand(self, text):
        return {"kind": "manual", "file": self.rel, "instruction": text}

    def group(self, d, spec, path):
        if "pods" in spec:
            spec = group(**{n: spec["pods"] for n in self.pods})
        keys, each = spec["keys"], spec["each"]
        for name, v in d.items():
            if name.startswith("_"):
                continue
            here = path + (name,)
            if name in keys:
                self.one(v, keys[name], here)
                continue
            near = _near(name, keys)
            if near and (each is None or keys[near]["is"] == YES_NO):
                self.name(here, near, there=near in d)
            elif each is not None:
                self.one(v, each, here)
            elif spec["closed"]:
                self.name(here, None, keys)

    def name(self, path, near, keys=(), there=False):
        under = f" under \"{'.'.join(path[:-1])}\"" if len(path) > 1 else ""
        self.add("warn", "setting_name", f"\"{path[-1]}\"{under} in {self.file} isn't a name anything reads",
                 (f"It looks like \"{near}\" misspelled. " if near else f"The names there are {', '.join(keys)}. ")
                 + "A setting under a wrong name is skipped without a word, so the robot runs as if it weren't there.",
                 self.hand(f"take out \"{path[-1]}\"{under}, or move what it holds to \"{near}\", which is there too" if there else
                           f"rename \"{path[-1]}\"{under} to \"{near}\"" if near else f"rename or take out \"{path[-1]}\"{under}"))

    def one(self, v, spec, path):
        want = spec.get("is", GROUP)
        if v is None or want == ANY:                     # null: not set
            return
        dotted = f"{'.'.join(path)} in {self.file}"
        ok = {NUM: isinstance(v, (int, float)) and not isinstance(v, bool), YES_NO: isinstance(v, bool), WORD: isinstance(v, str),
              LIST: isinstance(v, list), GROUP: isinstance(v, dict)}[want]
        if not ok:
            meant = _meant(v, want)
            self.add("warn", "setting_kind", f"{dotted} is {_say(v)}: it has to be a {want}" if want in (NUM, WORD, LIST, GROUP)
                     else f"{dotted} is {_say(v)}: it has to be true or false",
                     ("In quotes it is a word. " if isinstance(v, str) else "")
                     + ("The robot skips it and uses its usual value." if self.ours else "The robot's code can't read it as one."),
                     self.edit(path, meant) if meant is not None else None)
        elif want == GROUP:
            self.group(v, spec, path)
        elif want == WORD:
            c = spec.get("choices")
            if c and v.strip().lower() not in [x.lower() for x in c]:
                near = _near(v.strip(), c)
                self.add("warn", "setting_kind", f"{dotted} is {_say(v)}: it can be {' or '.join(c)}",
                         "The robot doesn't know this word and uses its usual one.", self.edit(path, near) if near else None)
        elif want == NUM:
            lo, hi = spec["lo"], spec["hi"]
            if math.isfinite(v) and (lo is None or v >= lo) and (hi is None or v <= hi):
                return
            can = f"it can be {lo:g} to {hi:g}" if None not in (lo, hi) else f"it can't be below {lo:g}" if lo is not None else "it has to be a number"
            runaway = spec["why"] == NEG or (v < 0 and spec["why"] == SOFT)
            self.add("error" if runaway else "warn", "setting_range", f"{dotted} is {_say(v)}: {can}",
                     (NEG if runaway else spec["why"]) or "A number outside that is a slip: a wrong unit, or a digit too many.",
                     self.edit(path, abs(v)) if runaway and v else None)


def check(data, pods, year=2026):
    """Every slip in a project's files (``Project.data``), as configuration findings."""
    out = []
    for rel, spec in [("slothtune.json", SLOTHTUNE), *_yagsl(year).items()]:
        d = data.get(rel)
        if isinstance(d, dict):
            look = _Look(rel, pods, rel == "slothtune.json")
            look.group(d, spec, ())
            out += look.out
    return out
