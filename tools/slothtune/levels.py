"""Decisions 266-269 (Stuart 12-07: "for testing and auto tuning for all tuning checks I want to make sure
that we check for both small light changes normal driving and flat out driving").

Every tuning test runs at three driving levels, sent to the robot as the test argument ``level``:

- 0, gentle: small light changes - steering 2-5 degree corrections, the wheels 0.25-0.5 m/s;
- 1, normal: everyday driving - the sizes the tests always used (and what a run without ``level`` is);
- 2, flat out: full stick - steering 90-170 degree swings, the wheels at the robot's top speed (on the
  floor, the fastest the clear floor declared allows, never past the robot's configured maximum).

Each level judges the goals that mean something at its size (advisor.LEVEL_GOALS); a goal is met only
when it is met at every level a test ran. An auto-tune round runs every level, each ``repeats`` times
(decision 268: three runs at each level, nine a round). Slip and backlash measure a limit and a gap, not
driving: one size.
"""
from __future__ import annotations

GENTLE, NORMAL, FLAT_OUT = 0, 1, 2
ALL = (GENTLE, NORMAL, FLAT_OUT)
WORDS = {GENTLE: "Gentle", NORMAL: "Normal", FLAT_OUT: "Flat out"}
KEYS = {GENTLE: "gentle", NORMAL: "normal", FLAT_OUT: "flat_out"}
# The tests that run at three levels; every other test runs once, as before.
LEVELED = ("steer_step", "drive_step", "spin", "straight", "maneuver")
# The feedforward ramp is one measurement: it reaches up to flat out when the tune covers flat out.
RAMPS = ("drive_ff", "spin_ff")


def word(level):
    return WORDS.get(as_level(level), "Normal")


def as_level(v, default=NORMAL):
    """A level from a number, a key or a word ("flat out", "flat_out", 2): ``default`` when unreadable."""
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        n = int(round(v))
        return n if n in ALL else default
    s = str(v or "").strip().lower().replace("-", " ").replace("_", " ")
    for lv, w in WORDS.items():
        if s in (w.lower(), str(lv)):
            return lv
    return default


def parse(v):
    """The levels to run: "all" (or nothing) -> all three; one level -> (it,); a list -> those, in order."""
    if v is None or (isinstance(v, str) and v.strip().lower() in ("", "all", "all three")):
        return ALL
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            lv = as_level(x, None)
            if lv is not None and lv not in out:
                out.append(lv)
        return tuple(sorted(out)) or ALL
    lv = as_level(v, None)
    return (lv,) if lv is not None else ALL


def of(result):
    """The level a run ran at: the robot's own record (meta.level), else what was asked (args.level)."""
    for src in ((result or {}).get("meta") or {}, (result or {}).get("args") or {}):
        if src.get("level") is not None:
            return as_level(src["level"])
    # Before the levels, the Tuning tab's steering "Steps" picked the same sizes: Small (1), Large (2).
    pattern = ((result or {}).get("args") or {}).get("pattern")
    if (result or {}).get("test") == "steer_step" and isinstance(pattern, (int, float)):
        return {1: GENTLE, 2: FLAT_OUT}.get(int(pattern), NORMAL)
    return NORMAL


def args_for(test, level, base=None):
    """The test's arguments at a level: ``base`` plus ``level`` for a leveled test (and flat out for a
    feedforward ramp); untouched otherwise."""
    a = dict(base or {})
    if test in LEVELED:
        a["level"] = as_level(level)
    elif test in RAMPS and as_level(level) == FLAT_OUT:
        a["level"] = FLAT_OUT
    return a


def combine(scores):
    """One score for several levels' scores: their mean, at most 99 unless every level scored 100."""
    xs = [s for s in scores if isinstance(s, (int, float))]
    if not xs:
        return None
    s = round(sum(xs) / len(xs))
    return s if all(x >= 100 for x in xs) and len(xs) == len(scores) else min(s, 99)
