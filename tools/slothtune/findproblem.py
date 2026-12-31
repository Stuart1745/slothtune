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

A slip of the fingers (decision 740). A typed word that is not a word, and is one slip away from a word
the problems hold, is read as that word before anything else is done. The page says which it read as which.
"""

import functools
import os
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
PHRASES = (# Decision 739, and before the next one on purpose: lights that won't turn on are the LEDs, not the robot's power.
           (re.compile(r"\b(lights?|leds?|strip) (?:wont|dont|doesnt|didnt|not|never|arent|isnt) "
                       r"(?:turn(?:ing)? on|light(?:ing)? up|com(?:e|ing) on)\b"), r"\1 dark"),
           (re.compile(r"\b(?:(?:turn|power|switch)(?:s|ed|ing)? on|(?:boot|start|power)(?:s|ed|ing)? up)\b"), "poweron"),
           # Decision 722: a part that fell off or came loose did not "fall" the way an arm sags or a robot tips.
           (re.compile(r"\b(?:fell|fall|falls|falling|came|come|comes|coming|pop|pops|popped|popping) "
                       r"(?:off|loose|apart|undone|unplugged)\b"), "cameloose"),
           # "The robot won't move" is the whole robot; "the arm won't move" is one mechanism, or its motor.
           (re.compile(r"\b(arm|elevator|lift|wrist|pivot|climber|shooter|turret|mechanism|motor)((?: \w+){0,2}) "
                       r"(?:wont|doesnt|didnt|not|isnt|cant|never|stopped) (?:move|moving|budge|go|going)\b"), r"\1\2 mechstuck"),
           # Code that keeps restarting is a crash; a robot that keeps restarting is its power.
           (re.compile(r"\b(?:code|program) (?:keeps? |kept |is |just )?(?:restart|reboot|reset|crash)(?:s|es|ed|ing)?\b"), "codecrash"),
           # Decision 739: said in two or three words, each of which means something else alone. "Turned off"
           # is not turning, "not fast" is not fast, "flipped over" is not reversed, "spin out" is not a wheel
           # running backwards, and "not showing up" was three words that count for nothing.
           (re.compile(r"\bturn(?:s|ed|ing)? (?:it |the robot |robot )?back on\b"), "backon"),
           (re.compile(r"\b(?:turn|shut|power|switch)(?:s|es|ed|ing|ting)? (?:itself |it self )?(?:off|down)\b"), "shutoff"),
           (re.compile(r"\b(?:not|isnt|arent|doesnt|wont|never|stopped) (?:showing|show|shows|showed) up\b"), "notfound"),
           (re.compile(r"\bpush(?:es|ed|ing)? (?:the |my |our |new )?code\b"), "deploy"),
           (re.compile(r"\b(?:not|isnt|arent) (?:very |that |as )?fast(?: enough)?\b|\bfast enough\b"), "slow"),
           (re.compile(r"\b(?:almost|nearly) (?:flip(?:s|ped|ping)?|fell|fall(?:s|ing)?|tip(?:s|ped|ping)?)(?: over)?\b"
                       r"|\b(?:flip(?:s|ped|ping)?|fall(?:s|ing)?|fell|tip(?:s|ped|ping)?) over\b"), "tips"),
           (re.compile(r"\b(?:move|drive|roll|creep|turn|spin)(?:s|d|ed|ing)? (?:\w+ ){0,2}?(?:on its own|by itself|by themselves|on their own)\b"), "creeps"),
           (re.compile(r"\bspin(?:s|ning)? out\b|\bburn(?:s|ing|ed|t)? ?outs?\b|\bpeel(?:s|ing|ed)? out\b"), "wheelspin"),
           (re.compile(r"\bstuck (?:pointing|pointed|facing|aimed|turned)\b"), "wontsteer"),
           (re.compile(r"\b(module|pod)s? (?:wont|dont|doesnt|didnt|not|isnt|cant|never|stopped) (?:turn|rotat|steer)(?:s|e|es|ed|ing)?\b"), r"\1 wontsteer"),
           (re.compile(r"\b(wheel)s? (?:wont|dont|doesnt|didnt|not|isnt|cant|never|stopped) steer(?:s|ing)?\b"), r"\1 wontsteer"),
           # A wheel that does not spin is not a wheel that spins the wrong way.
           (re.compile(r"\b(?:wont|dont|doesnt|didnt|not|arent|isnt|never|stopped) spin(?:s|ning)?\b"), "nospin"),
           # "Lost" alone is power as often as it is the radio: only "lost comms" is the connection.
           (re.compile(r"\b(?:lost|lose|loses|losing|drop|drops|dropped|dropping) (?:the |our )?"
                       r"(?:comms?|connection|communications?|signal|link)\b"), "disconnects"),
           (re.compile(r"\b(?:in the )?middle of (?:a |the |our )?match\b|\bmid ?match\b"), "midmatch"),
           (re.compile(r"\bstop(?:s|ping)? and (?:go|goes|start|starts)\b|\bstart(?:s|ing)? and stop(?:s|ping)?\b"), "choppy"),
           (re.compile(r"\b(?:with no|with zero|without any|without) inputs?\b"), "letgo"),
           (re.compile(r"\b(?:cant|cannot|wont|doesnt|didnt|not|unable to) (?:find\b|reach(?= (?:the |our |my )?"
                       r"(?:robot|rio|roborio|radio|network|device|controller|spark|camera)\b))"), "notfound"),
           (re.compile(r"\blet(?:s|ting)? go\b|\bhands off\b|\b(?:not|without|nobody|no one|arent|isnt) touching\b"
                       r"|\b(?:nobody|no one|noone) (?:is |are )?(?:driving|controlling|moving)\b"), "letgo"),
           (re.compile(r"\b(?:drive|drives|driving|go|goes|going) (?:in a |in |on a )?straight(?: line)?\b"), "straight"),
           # An arm that won't hold still shakes; a robot that won't hold still creeps.
           (re.compile(r"\b(arm|elevator|lift|wrist|pivot|climber|shooter|turret|mechanism)((?: \w+){0,2}) "
                       r"(?:wont|doesnt|dont|cant|not|never) (?:hold|stay|sit|stand|keep) still\b"), r"\1\2 wobbles"),
           (re.compile(r"\b(?:wont|doesnt|dont|cant|not|never) (?:hold|stay|sit|stand|keep) still\b"), "holdstill"),
           (re.compile(r"\bhold(?:s|ing)? (?:its |the |a |in )?(?:position|place|angle|height)\b"), "holding"),
           (re.compile(r"\btak(?:e|es|ing) (?:a while|forever|a long time|too long|so long|ages)\b"), "slow"),)

# A student's word -> the words the problems use. Both sides are stemmed before they are compared.
ALSO = {
    "fall": "sag drop", "fell": "sag drop", "sink": "sag drop", "slide": "sag drop", "droop": "sag", "slump": "sag",
    "collapse": "sag drop",
    "lift": "elevator", "climber": "elevator arm", "wrist": "arm", "pivot": "arm", "conveyor": "intake roller",
    "indexer": "intake roller", "feeder": "intake roller", "pickup": "intake", "jammed": "jam",
    "flywheel": "shooter", "turret": "arm mechanism",
    "vibrate": "shake buzz", "wobble": "shake", "jitter": "shake twitch", "oscillate": "shake", "rattle": "shake buzz",
    "bounce": "shake overshoot", "jerk": "jerky lurch", "stutter": "jerky stutter", "choppy": "jerky stutter",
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
    "navx": "gyro", "imu": "gyro", "heading": "gyro field", "facing": "gyro field", "yaw": "gyro field",
    "collision": "hit wall", "impact": "hit wall", "rammed": "hit wall",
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
    "no_comms": "connect connection red ping radio wifi offline poweron notfound link comms comm ethernet tether tethered",
    "nothing_moves": "poweron nospin sits sitting",
    "motor_dead": "dead spin spins spinning turn turning run running stuck mechstuck barely hardly nospin weak",
    "robot_wrong_direction": "backwards backward reversed inverted opposite direction flipped swapped mirrored",
    "pod_wrong_direction": "crooked angled misaligned alignment offset degrees",
    "pod_not_moving": "stuck frozen locked wontsteer",
    "wheel_slip": "wheelspin burnout burnouts peel carpet grip traction",
    "creeps_when_idle": "creeps idle letgo release released crawl crawls crawling holdstill",
    "field_relative_wrong": "facing yaw oriented orientation",
    "always_robot_centric": "oriented orientation",
    "pod_drifts": "alignment gradually",
    "gear_ratio": "farther further distance far twice half double",
    "skew_when_rotating": "slides rotates rotating",
    "twitchy": "twitchy fast sensitive touchy jumpy",
    "drive_encoder": "velocity",
    "after_event": "comp competition school home shop regional",
    "auto_inaccurate": "autonomous miss misses missed short",
    "switch_wrong": "sensor true false triggered triggering pressed beam break tripped trips stuck",
    "hit_wall": "collision impact rammed bumped slammed died die dead shutoff",
    "jerky": "lag lags laggy lagging choppy freeze freezes froze hangs pauses latency delay delayed",
    "drives_sideways": "drift drifts strafe strafes crab",
    "wont_drive_straight": "curve curves veers pulls straight crooked arc circle circles",
    "robot_slow": "slow slower sluggish speed forever",
    "sim_ok_robot_wrong": "sim simulation real",
    "comms_drops": "disconnect disconnects disconnecting connection drops lag lags laggy lagging radio wifi comms freeze freezes froze "
                   "latency packet midmatch spotty intermittent flaky delay delayed",
    "no_robot_code": "crash crashes crashed crashing exception code red codecrash run runs running",
    "wont_enable": "enable disabled estop",
    "cuts_out": "brownout battery voltage power dies resets breaker breakers tripped trips fuse restarts restarting "
                "reboots rebooting loose cameloose wire wires wiring died die dead dying shutoff midmatch",
    "button_wrong": "joystick controller gamepad xbox trigger bumper",
    "leds_dark": "lights led strip blinkin dark",
    "camera": "vision apriltag tag tags photonvision limelight see sees seeing detect detects lag laggy latency delay",
    "gyro": "navx imu heading facing yaw detect detected",
    "mechanism_sags": "falls fall fell sinks slides droops gravity hold holding stay stays down",
    "mechanism_shaky": "vibrates wobbles bounces oscillates jitters hunts hunting",
    "mechanism_off": "stops short target setpoint position angle height stuck mechstuck reach reaches",
    "robot_tips": "tip tips tipping tipped tippy topple rock rocks rocking wheelie wheelies fell over lean leans heavy flipped flip",
    "shots_vary": "shot shots shoot shoots shooting inconsistent consistent vary varies miss misses missed land lands scatter spread between",
    "intake_jams": "intake intakes roller rollers conveyor indexer feeder pickup pick picks jam jams jammed stuck piece ball",
    "motor_hot": "overheats smoke burning warm smell smells smelling",
    "new_noise": "noise noises noisy sound sounds loud louder grind grinds grinding click clicks clicking pop pops popping "
                 "squeal squeals squealing squeak squeaks squeaking squeaky rattle rattles rattling whine whines whining "
                 "scrape scrapes scraping knock knocks knocking clunk clunks crunch crunching ratchet ratcheting chain "
                 "gearbox skipping loose cameloose",
    "wont_deploy": "upload build compile gradle deploy onto fails fail failed failing",
    "wrong_after_restart": "backon",
    "can_errors": "canbus loose cameloose wire wires wiring notfound missing hardware client",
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

# Decision 740: a slip of the fingers. A typed word that is not a word is read as the problems' word one
# slip away from it: two neighbors swapped, or one letter dropped, added or wrong. "Not a word" means the
# problems don't hold it and neither do the tool's own lessons, tips and manual, which stand in for a
# dictionary, so that "strange" is not read as "strong". The first letter has to be right. A word of four
# letters is only mended when two of its letters are swapped ("gryo"): four-letter words are too close to
# each other for more, and shorter ones are left alone.
MEND_FROM = 5
REAL_WORDS_IN = ("lessons.json", "courses.json", "web/tips.js", "web/manual.html")


def _slip(a, b):
    """How ``b`` is one slip away from ``a``: 3 two neighbors swapped, 2 one letter dropped or added, 1 one
    letter changed. 0 when it is not one slip away. The higher the number, the less likely it is that
    another word was meant (decision 741)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return 0
    if len(a) == len(b):
        d = [i for i in range(len(a)) if a[i] != b[i]]
        if len(d) == 1:
            return 1
        return 3 if len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]] else 0
    if len(a) > len(b):
        a, b = b, a
    i = next((i for i in range(len(a)) if a[i] != b[i]), len(a))
    return 2 if a[i:] == b[i + 1:] else 0


def _one_slip(a, b):
    """True when ``b`` is ``a`` with two neighbors swapped, or with one letter dropped, added or changed."""
    return bool(_slip(a, b))


@functools.lru_cache(maxsize=1)
def _vocabulary():
    """``(written, stems, real)``. The problems' words as they are written -> the weight of the strongest
    place one is written. Their stems -> (that weight, the shortest way the word is written). And every
    word of four letters or more in the tool's own lessons, tips and manual."""
    written, stems = {}, {}

    def add(text, weight):
        for w in _raw(text):
            if len(w) >= 3 and w.isalpha():
                written[w] = max(written.get(w, 0), weight)
                was = stems.get(stem(w))
                stems[stem(w)] = (max(weight, was[0]), min(w, was[1], key=len)) if was else (weight, w)

    branch = {sid: f"{label} {looks}" for _key, label, looks, ids in D.ENTRY for sid in ids}
    for s in D.SYMPTOMS:
        add(WORDS.get(s["id"], ""), 7)
        add(s["title"], 6)
        add(s["looks_like"], 4)
        add(branch.get(s["id"], ""), 2)
        add(" ".join(c.get("short") or "" for c in s["checks"]), 2)
        add(" ".join(f"{c['q']} {c['if_no']}" for c in s["checks"]), 1)
    add(" ".join(ALSO), 5)
    for find, _put in PHRASES:      # the words the phrases are made of, without their endings ("turn(?:s|ed|ing)?")
        add(" ".join(re.findall(r"[a-z]{4,}", re.sub(r"\(\?:[a-z|]*\)\??", " ", find.pattern))), 5)
    add(" ".join(STOP), 3)
    # Decision 741: the lookups' own words, as strong as a problem's: "magneta" is magenta, not magnets.
    add(" ".join(sorted(_LIGHT | _LIT | _STRIP) + [w for w, _name in LIGHT_DEVICES] + ["status"]), 7)
    add(" ".join(re.findall(r"[a-z]{4,}", _LOOSE.pattern.replace("?", ""))), 7)
    real = set()
    here = os.path.dirname(os.path.abspath(__file__))
    for name in REAL_WORDS_IN:
        try:
            with open(os.path.join(here, *name.split("/")), encoding="utf-8") as f:
                real.update(re.findall(r"[a-z]{4,}", f.read().lower()))
        except OSError:
            pass      # without one of them fewer words are known to be real: more are mended, nothing breaks
    return written, stems, frozenset(real)


@functools.lru_cache(maxsize=4096)
def mend(word):
    """Decision 740: the word a typed word is read as. Itself, unless it is not a word and one of the
    problems' words is one slip away: then that word (the strongest, if there are several)."""
    if len(word) < 4 or not word.isalpha() or word in STOP:
        return word
    written, stems, real = _vocabulary()
    s = stem(word)
    if word in written or word in real or s in stems:
        return word      # a word
    if len(word) < MEND_FROM:     # four letters: only two letters swapped
        near = [(weight, w) for w, weight in written.items() if w[0] == word[0] and _slip(word, w) == 3]
        return max(near)[1] if near else word
    # The strongest word wins; of two as strong, the likelier slip (decision 741): "staus" is status, not stays.
    near = [(weight, kind, w) for w, weight in written.items() if len(w) >= 4 and w[0] == word[0] and (kind := _slip(word, w))]
    if not near and len(s) >= 5:      # the slip is in a word whose ending the problems don't write: "restrting"
        near = [(weight, kind, w) for k, (weight, w) in stems.items() if len(k) >= 4 and k[0] == s[0] and (kind := _slip(s, k))]
    return max(near)[2] if near else word      # no word near it: left as typed, and still read by how it starts


def mended(query):
    """``[[typed, read as], ...]``: the words of a search that were read as another word, each once, in
    the order typed. ``[]`` for most searches."""
    out = []
    for w in _raw(str(query or "")[:LONGEST]):
        if mend(w) != w and [w, mend(w)] not in out:
            out.append([w, mend(w)])
    return out


def _hit(q, field):
    """2 when the field holds the very word, 1 when one starts the other ("steer" and "steering", from four
    letters up), else 0."""
    if q in field:
        return 2
    return int(any((len(q) >= 4 and f.startswith(q)) or (len(f) >= 4 and q.startswith(f)) for f in field))


def terms(query):
    """The words of a search that count, stemmed, each once, in the order typed. A word with a slip of the
    fingers in it is read as the word it was meant to be first (decision 740)."""
    text = " ".join(mend(w) for w in _raw(str(query or "")[:LONGEST]))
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
    raw = [mend(w) for w in _raw(str(query or "")[:LONGEST])]      # a slip is read here too (decision 741)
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
