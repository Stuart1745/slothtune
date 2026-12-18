"""A running test's steps, so the test bar can say "step 4 of 12" (decision 157).

The robot reports only how far a test has got, 0 to 1. For the tests whose steps are a fixed
timeline that number maps exactly onto a step: the robot's own ``progress`` is the time in the
test over the timeline's total (SteerStepProcedure, DriveStepProcedure), or the legs done over the
legs planned (SystemStepProcedure). This mirrors how each procedure builds its plan from the same
arguments, defaults and clamps (TestArgs.get), so the step said is the step the robot is on.

Any other test has no plan here: the bar then says how far it has got in percent, as before.
"""

from __future__ import annotations

# SteerStepProcedure.STANDARD, SMALL and LARGE, picked by the "pattern" argument.
STEER_PATTERNS = {
    0: [10, 0, -10, 0, 45, 0, -45, 0, 90, 0, -90, 0],
    1: [2, 0, -2, 0, 5, 0, -5, 0],
    2: [90, 0, -90, 0, 170, 0, -170, 0],
}
# DriveStepProcedure.pickSpeeds, as fractions of the speed cap: where the chassis may move (the
# floor, the simulator), and on blocks.
DRIVE_MOVES = [0.5, 1.0, 0, -0.5, -1.0, 0]
DRIVE_BLOCKS = [0.25, 0.5, 1.0, 0.5, 0, -0.5, 0]
CHASSIS_MOVES = ("FIELD", "SIM")

# Decisions 266-267: the "level" argument, 0 gentle, 1 normal (the default), 2 flat out (DriveLevel).
LEVEL_GENTLE, LEVEL_NORMAL, LEVEL_FLAT_OUT = 0, 1, 2
# SteerStepProcedure.levelPattern: the pattern a level runs when no "pattern" is sent (None: as today).
STEER_LEVEL_PATTERN = {0: 1, 1: None, 2: 2}
# DriveStepProcedure.GENTLE_MOVES and GENTLE_BLOCKS, m/s, scaled down by cap / 0.5 under a 0.5 m/s cap.
DRIVE_GENTLE_MOVES = [0.25, 0.5, 0, -0.25, -0.5, 0]
DRIVE_GENTLE_BLOCKS = [0.1, 0.25, 0.5, 0.25, 0, -0.25, 0]
# DriveStepProcedure: STOPPING_DECEL, FLAT_OUT_SPACE_FRACTION.
DRIVE_STOPPING_DECEL = 2.0
DRIVE_FLAT_OUT_SPACE_FRACTION = 0.95


def drive_flat_out_mps(cap, space_m=None, hold_s=0.8):
    """DriveStepProcedure.flatOutMps: the cap, or where the floor is known the fastest v whose
    {v, 0, -v, 0} excursion (v*hold + v^2/(2*decel) + 0.15) fits 95% of it."""
    cap = float(cap or 1.0)
    if space_m is None:
        return cap
    room = DRIVE_FLAT_OUT_SPACE_FRACTION * float(space_m) - 0.15
    if not room > 0:
        return 0.0
    d = DRIVE_STOPPING_DECEL
    fit = d * (-hold_s + (hold_s * hold_s + 2 * room / d) ** 0.5)
    return min(cap, fit)


def _arg(args, key, fallback, lo, hi):
    """TestArgs.get(key, fallback, min, max): the argument, or its default, clamped."""
    v = args.get(key)
    v = fallback if v is None else float(v)
    return max(lo, min(hi, v))


def _custom(args, prefix):
    """TestArgs.list: prefix0, prefix1 ... up to the first gap; None when there is no prefix0."""
    out = []
    while f"{prefix}{len(out)}" in args:
        out.append(float(args[f"{prefix}{len(out)}"]))
    return out or None


def level(args):
    """DriveLevel.of: the "level" argument, clamped to 0..2 and rounded; normal (1) when absent."""
    return int(round(_arg(args or {}, "level", LEVEL_NORMAL, LEVEL_GENTLE, LEVEL_FLAT_OUT)))


def plan(test, args=None, env="", speed_cap=1.0, positional=True, space_m=None):
    """The steps a test will run: ``{"steps": n, "lead_s", "hold_s", "targets", "unit"}`` for a
    timed test, ``{"steps": n, "legs": True}`` for a mechanism's moves; None when it has no fixed plan.
    ``space_m`` is the clear floor drive_step's flat out is sized to (None: the cap alone)."""
    args = dict(args or {})
    lvl = level(args)
    if test == "steer_step":
        if "pattern" in args:
            pattern = int(_arg(args, "pattern", 0, 0, 2))
        else:
            pattern = STEER_LEVEL_PATTERN.get(lvl) or 0
        targets = _custom(args, "s") or STEER_PATTERNS.get(pattern, STEER_PATTERNS[0])
        return {"steps": len(targets), "lead_s": _arg(args, "settle_s", 0.5, 0.2, 2),
                "hold_s": _arg(args, "hold_s", 0.6, 0.2, 3), "targets": list(targets), "unit": "deg"}
    if test == "drive_step":
        speeds = _custom(args, "s")
        hold = _arg(args, "hold_s", 0.8, 0.3, 3)
        moves = (env or "").upper() in CHASSIS_MOVES
        cap = speed_cap or 1.0
        if speeds is None and lvl == LEVEL_GENTLE:
            speeds = list(DRIVE_GENTLE_MOVES if moves else DRIVE_GENTLE_BLOCKS)
            if cap < 0.5:
                speeds = [v * cap / 0.5 for v in speeds]
        elif speeds is None and lvl == LEVEL_FLAT_OUT:
            v = drive_flat_out_mps(cap, space_m if moves else None, hold)
            speeds = [v, 0, -v, 0]
            if _arg(args, "sag", 0, 0, 1) >= 0.5:
                # Decision 342, DriveStepProcedure.sagProfile: four starts, then maybe a reversal.
                speeds = [v, 0, -v, 0, v, 0, -v, 0] + ([v, -v, 0] if _arg(args, "reverse", 0, 0, 1) >= 0.5 else [])
        elif speeds is None:
            frac = DRIVE_MOVES if moves else DRIVE_BLOCKS
            speeds = [f * cap for f in frac]
        return {"steps": len(speeds), "lead_s": _arg(args, "align_s", 0.6, 0.3, 2),
                "hold_s": hold, "targets": list(speeds), "unit": "m/s"}
    if test == "system_step":
        moves = int(round(_arg(args, "moves", 2, 1, 6)))
        return {"steps": 1 + moves if positional else 3, "legs": True}
    return None


def step(p, progress):
    """``(step, of)`` for a plan at this progress: step 0 is the lead-in before the first (the
    robot settling or lining up); None without a plan."""
    if not p or not p.get("steps"):
        return None
    n = int(p["steps"])
    progress = max(0.0, min(1.0, float(progress or 0)))
    if p.get("legs"):
        # progress = legs done / legs: the leg under way is the next one.
        return min(n, int(progress * n + 1e-9) + 1), n
    total = p["lead_s"] + n * p["hold_s"]
    t = progress * total
    if t < p["lead_s"]:
        return 0, n
    return min(n, int((t - p["lead_s"]) / p["hold_s"] + 1e-9) + 1), n
