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


def plan(test, args=None, env="", speed_cap=1.0, positional=True):
    """The steps a test will run: ``{"steps": n, "lead_s", "hold_s", "targets", "unit"}`` for a
    timed test, ``{"steps": n, "legs": True}`` for a mechanism's moves; None when it has no fixed plan."""
    args = dict(args or {})
    if test == "steer_step":
        targets = _custom(args, "s") or STEER_PATTERNS.get(int(_arg(args, "pattern", 0, 0, 2)), STEER_PATTERNS[0])
        return {"steps": len(targets), "lead_s": _arg(args, "settle_s", 0.5, 0.2, 2),
                "hold_s": _arg(args, "hold_s", 0.6, 0.2, 3), "targets": list(targets), "unit": "deg"}
    if test == "drive_step":
        speeds = _custom(args, "s")
        if speeds is None:
            frac = DRIVE_MOVES if (env or "").upper() in CHASSIS_MOVES else DRIVE_BLOCKS
            speeds = [f * (speed_cap or 1.0) for f in frac]
        return {"steps": len(speeds), "lead_s": _arg(args, "align_s", 0.6, 0.3, 2),
                "hold_s": _arg(args, "hold_s", 0.8, 0.3, 3), "targets": list(speeds), "unit": "m/s"}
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
