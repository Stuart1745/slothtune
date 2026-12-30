"""Decision 705: find a problem from the words a student types.

Start here asks two questions: what kind of trouble, then which problem. A student who already has words
for what they see ("arm falls", "wheel backwards", "keeps disconnecting") can type them instead. This
module turns those words into the few problems they fit best. It never opens a problem by itself: the
page lists what it found, each with what it looks like, and the student picks.

How it scores. Each problem has six fields, the strongest first: words students use that the problem's
own text doesn't have (``WORDS``), its title, what it looks like, its Start here group, the short names
of its checks, and the checks' questions and causes. A typed word counts once per problem, at the weight
of the strongest field it is in. The very word counts more than one that only starts the same ("twitchy"
against "twitches"), and a word found only through ``ALSO`` (a student's word for the tool's word)
counts less again. Problems are ranked by the score, then by how many of the typed words they hold: a
problem named by one typed word outranks one that only mentions three of them in its checks.
"""

import re

from . import diagnose as D

# Words that say nothing about which problem it is.
STOP = frozenset(
    "a an and are as at be but by cant do does doesnt dont for from get gets go goes going has have how i if in "
    "into is isnt it its just keep keeps let like me my no not of off on or our out robot so some sometimes still "
    "that the then there they thing this to too up very was we what when where which while will with wont wouldnt "
    "work working works you your always never "
    # the laptop program every connection problem names, and what it "says" or "shows"
    "driver station ds says say said shows show showing shown".split())

# Decision 717: two words that mean one thing are joined before the words are split. "Won't turn on" is
# about power, not about turning: read word by word it found the motor that won't turn.
PHRASES = ((re.compile(r"\b(?:(?:turn|power|switch)(?:s|ed|ing)? on|(?:boot|start|power)(?:s|ed|ing)? up)\b"), "poweron"),
           # Decision 722: a part that fell off or came loose did not "fall" the way an arm sags or a robot tips.
           (re.compile(r"\b(?:fell|fall|falls|falling|came|come|comes|coming|pop|pops|popped|popping) "
                       r"(?:off|loose|apart|undone|unplugged)\b"), "cameloose"),
           # "The robot won't move" is the whole robot; "the arm won't move" is one mechanism, or its motor.
           (re.compile(r"\b(arm|elevator|lift|wrist|pivot|climber|shooter|turret|mechanism|motor)((?: \w+){0,2}) "
                       r"(?:wont|doesnt|didnt|not|isnt|cant|never|stopped) (?:move|moving|budge|go|going)\b"), r"\1\2 mechstuck"),
           # Code that keeps restarting is a crash; a robot that keeps restarting is its power.
           (re.compile(r"\b(?:code|program) (?:keeps? |kept |is |just )?(?:restart|reboot|reset|crash)(?:s|es|ed|ing)?\b"), "codecrash"),)

# A student's word -> the words the problems use. Both sides are stemmed before they are compared.
ALSO = {
    "fall": "sag drop", "fell": "sag drop", "sink": "sag drop", "slide": "sag drop", "droop": "sag", "slump": "sag",
    "collapse": "sag drop",
    "lift": "elevator", "climber": "elevator arm", "wrist": "arm", "pivot": "arm", "conveyor": "intake roller",
    "indexer": "intake roller", "feeder": "intake roller", "pickup": "intake", "jammed": "jam",
    "flywheel": "shooter", "turret": "arm mechanism",
    "vibrate": "shake buzz", "wobble": "shake", "jitter": "shake twitch", "oscillate": "shake", "rattle": "shake buzz",
    "bounce": "shake overshoot", "jerk": "jerky lurch", "stutter": "jerky stutter",
    "dead": "nothing", "broken": "nothing", "stuck": "nothing jam", "frozen": "nothing", "unresponsive": "nothing",
    "weak": "slow weak", "sluggish": "slow", "laggy": "slow lag", "delay": "lag slow",
    "disconnect": "communication connect", "connection": "communication connect", "comms": "communication",
    "comm": "communication", "wifi": "radio communication", "network": "radio communication", "ping": "communication",
    "brownout": "brown", "reboot": "reboot restart", "reset": "reboot restart", "crash": "code restart", "die": "cut stop",
    "died": "cut stop", "shutoff": "cut", "power": "battery brown cut",
    "reverse": "backward wrong", "inverted": "backward wrong", "opposite": "wrong backward", "flipped": "wrong backward",
    "spin": "turn rotate", "rotate": "turn spin", "veer": "curve turn drift", "pull": "curve drift", "crooked": "straight curve",
    "sideway": "sideways", "strafe": "sideways",
    "joystick": "stick button", "controller": "stick button", "xbox": "stick button", "gamepad": "stick button",
    "trigger": "button stick", "bumper": "button",
    "light": "led", "rgb": "led", "blinkin": "led",
    "vision": "camera", "apriltag": "camera tag", "tag": "camera", "photonvision": "camera", "limelight": "camera",
    "navx": "gyro", "imu": "gyro", "heading": "gyro field",
    "autonomous": "auto", "path": "auto", "pathplanner": "auto",
    "hot": "hot heat", "overheat": "hot", "smoke": "hot", "burn": "hot", "warm": "hot",
    "upload": "deploy", "download": "deploy", "build": "deploy build", "compile": "build deploy",
    "sensor": "switch encoder gyro camera", "limit": "switch limit", "beam": "switch", "encoder": "encoder",
    "swerve": "module wheel", "pod": "module", "steer": "steering module", "azimuth": "steering module",
    "skid": "slip", "traction": "slip",
    "enable": "enable", "disabled": "enable disable",
    "can": "can", "canbus": "can", "spark": "controller motor", "neo": "motor", "vortex": "motor",
    "battery": "battery brown", "sim": "simulator", "simulation": "simulator",
}

# Words a student uses for a problem that its own title and description don't have.
WORDS = {
    "no_comms": "connect connection red ping radio wifi offline poweron",
    "nothing_moves": "poweron",
    "motor_dead": "dead spin spins spinning turn turning run running stuck mechstuck",
    "robot_wrong_direction": "backwards backward reversed inverted opposite direction",
    "drives_sideways": "drift drifts strafe strafes crab",
    "wont_drive_straight": "curve curves veers pulls straight crooked arc circle circles",
    "robot_slow": "slow slower sluggish speed",
    "sim_ok_robot_wrong": "sim simulation real",
    "comms_drops": "disconnect disconnects disconnecting connection drops lag radio wifi",
    "no_robot_code": "crash crashes crashed crashing exception code red codecrash",
    "wont_enable": "enable disabled estop",
    "cuts_out": "brownout battery voltage power dies resets breaker breakers tripped trips fuse restarts restarting "
                "reboots rebooting loose cameloose wire wires wiring",
    "button_wrong": "joystick controller gamepad xbox trigger bumper",
    "leds_dark": "lights led strip blinkin",
    "camera": "vision apriltag tag tags photonvision see sees seeing detect detects",
    "gyro": "navx imu heading",
    "mechanism_sags": "falls fall fell sinks slides droops gravity hold holding stay stays down",
    "mechanism_shaky": "vibrates wobbles bounces oscillates jitters",
    "mechanism_off": "stops short target setpoint position stuck mechstuck",
    "twitchy": "fast sensitive touchy jumpy",
    "robot_tips": "tip tips tipping tipped tippy topple rock rocks rocking wheelie wheelies fell over lean leans heavy",
    "shots_vary": "shot shots inconsistent consistent vary varies miss misses missed land lands scatter spread between",
    "intake_jams": "intake intakes roller rollers conveyor indexer feeder pickup pick picks jam jams jammed stuck piece ball",
    "motor_hot": "overheats smoke burning warm",
    "new_noise": "noise noises noisy sound sounds loud louder grind grinds grinding click clicks clicking pop pops popping "
                 "squeal squeals squealing squeak squeaks squeaking squeaky rattle rattles rattling whine whines whining "
                 "scrape scrapes scraping knock knocks knocking clunk clunks crunch crunching ratchet ratcheting chain "
                 "gearbox skipping loose cameloose",
    "wont_deploy": "upload build compile gradle",
    "can_errors": "canbus loose cameloose wire wires wiring",
}

# Decision 721: two things a student types about are answered by a lookup, not by a problem's walk: what a
# device's status light is showing, and parts that fell off or keep coming loose. The page offers the lookup
# before the problems. The device names are the Status lights view's own (web/blinks.js).
_LIGHT = frozenset("light lights led leds lamp indicator".split())
_LIT = frozenset("blink blinks blinking blinked flash flashes flashing flashed solid strobe strobes strobing pulse "
                 "pulses pulsing red green blue orange yellow magenta cyan white amber purple pink teal".split())
_STRIP = frozenset("strip strips underglow pattern patterns animation animations".split())   # the robot's own LEDs
LIGHT_DEVICES = (("flex", "SPARK Flex"), ("sparkflex", "SPARK Flex"), ("spark", "SPARK MAX"), ("sparks", "SPARK MAX"),
                 ("sparkmax", "SPARK MAX"), ("roborio", "roboRIO"), ("rio", "roboRIO"), ("systemcore", "SystemCore"),
                 ("rsl", "RSL"), ("signal", "RSL"), ("radio", "VH-109 radio"), ("pdh", "REV PDH"), ("navx", "navX"),
                 ("blinkin", "Blinkin"), ("canandgyro", "Canandgyro"), ("luma", "Luma P2"))
_LOOSE = re.compile(r"\b(?:(?:fell|fall|falls|falling|came|come|comes|coming|pop|pops|popped|popping) "
                    r"(?:off|loose|apart|undone|unplugged)"
                    r"|(?:shake|shakes|shook|shaking|vibrate|vibrates|vibrated|vibrating|rattle|rattles|rattled|rattling"
                    r"|work|works|worked|working) (?:loose|apart)"
                    r"|loose|loosens?|loosened|loosening)\b")

LIMIT = 6        # the most problems one search returns: more than six cards is a list to read, not a pick
LONGEST = 200    # characters of a search that are read


def stem(w):
    """A word without its ending, so "shakes", "shaking" and "shake" meet: all three are "shak"."""
    for end, put in (("ies", "y"), ("sses", "ss"), ("ches", "ch"), ("shes", "sh"), ("xes", "x"), ("zes", "z"),
                     ("ing", ""), ("ed", ""), ("s", "")):
        if w.endswith(end) and len(w) - len(end) >= 3:
            w = w[:len(w) - len(end)] + put
            break
    return w[:-1] if len(w) >= 4 and w.endswith("e") else w


def _raw(text):
    return re.sub(r"[^a-z0-9 ]+", " ", str(text or "").lower().replace("'", "").replace("\u2019", "")).split()


def _words(text):
    return {stem(w) for w in _raw(text)}


_ALSO = {stem(k): {stem(x) for x in v.split()} for k, v in ALSO.items()}


def _index():
    branch = {sid: f"{label} {looks}" for _key, label, looks, ids in D.ENTRY for sid in ids}
    return {s["id"]: [(7, _words(WORDS.get(s["id"], ""))), (6, _words(s["title"])), (4, _words(s["looks_like"])),
                      (2, _words(branch.get(s["id"], ""))),
                      (2, _words(" ".join(c.get("short") or "" for c in s["checks"]))),
                      (1, _words(" ".join(f"{c['q']} {c['if_no']}" for c in s["checks"])))]
            for s in D.SYMPTOMS}


_INDEX = _index()


def _hit(q, field):
    """2 when the field holds the very word, 1 when one starts the other ("steer" and "steering", from four
    letters up), else 0."""
    if q in field:
        return 2
    return int(any((len(q) >= 4 and f.startswith(q)) or (len(f) >= 4 and q.startswith(f)) for f in field))


def terms(query):
    """The words of a search that count, stemmed, each once, in the order typed."""
    text = " ".join(_raw(str(query or "")[:LONGEST]))
    for find, put in PHRASES:
        text = find.sub(put, text)
    return list(dict.fromkeys(stem(w) for w in text.split() if w not in STOP and len(w) >= 2))


def rank(query):
    """Every problem that holds at least one of the typed words: ``[(id, words held, score)]``, best first."""
    qs = terms(query)
    out = []
    for n, s in enumerate(D.SYMPTOMS):
        held = score = 0
        for q in qs:
            best = 0
            for weight, field in _INDEX[s["id"]]:
                how = _hit(q, field)
                if how:      # the very word: 2 x weight + 1; a word that only starts the same: 2 x weight - 2
                    best = max(best, 2 * weight + (1 if how == 2 else -2))
                elif any(_hit(a, field) for a in _ALSO.get(q, ())):
                    best = max(best, 2 * weight - 3)
            held += bool(best)
            score += best
        if held:
            out.append((-score, -held, n, s["id"]))
    return [(sid, -h, -sc) for sc, h, _n, sid in sorted(out)]


def lookups(query):
    """Decision 721: the lookups the typed words fit, in the order to offer them: ``{"view": "lights",
    "device": name or ""}`` for words about a status light, ``{"view": "quality"}`` for parts that fell off
    or keep coming loose. ``[]`` for most searches.

    A status light: a light word with a color, a blink, a device or "status"; or a device with a color or a
    blink ("spark blinking red"). Words about the robot's own LED strips are the LEDs problem, not this."""
    raw = _raw(str(query or "")[:LONGEST])
    words = set(raw)
    out = []
    device = next((name for w, name in LIGHT_DEVICES if w in words), "")
    light, lit, status = bool(words & _LIGHT), bool(words & _LIT), "status" in words
    if not words & _STRIP and ((light and (lit or device or status)) or ((device or status) and lit) or "rsl" in words):
        out.append({"view": "lights", "device": device})
    if _LOOSE.search(" ".join(raw)):
        out.append({"view": "quality"})
    return out


def find(query, limit=LIMIT):
    """The ids of the problems the typed words fit best, best first; ``[]`` when nothing fits.

    Kept: the problems that score at least half of the best one. Fewer than three: the next best fill in,
    while they score a third of it."""
    ranked = rank(query)
    if not ranked:
        return []
    top = ranked[0][2]
    keep = [r for r in ranked if r[2] * 2 >= top]
    for r in ranked[len(keep):]:
        if len(keep) >= 3 or r[2] * 3 < top:
            break
        keep.append(r)
    return [sid for sid, _h, _sc in keep][:max(0, int(limit))]
