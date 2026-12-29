"""Where each swerve module really is, and how big each wheel really is.

Odometry multiplies every wheel turn by the configured wheel size, and every turn of the robot by
the configured module positions. Both are measured by hand once and then wear: tread compresses,
a frame gets rebuilt. Three tools, each for what it can actually measure:

* **A tape measure, for module positions.** Wheelbase (front axle to back axle) and track width
  (left wheel center to right wheel center) become YAGSL's ``location`` numbers. Driving cannot
  measure one module's position: the drive velocity loop makes every wheel report the speed it was
  asked for, so a misplaced module scrubs instead of showing up in the numbers.
* **A push in coast, for wheel sizes.** With the robot disabled and the motors coasting, push it in
  a straight line along a measured tape distance. Every wheel rolls freely over the same ground, so
  each wheel's encoder distance against the tape is that wheel's real size. A worn tread reads long.
* **A spin, as a check.** Turning on the spot, the gyro's turn rate against the wheels' speed says
  whether the module positions and wheel sizes agree with each other, as a whole.
"""

from __future__ import annotations

import math

from . import analysis as A
from . import ratios as R
from . import units as U

IN = 0.0254
WHEEL_SPREAD_WARN = 0.010     # one wheel this much off the others: worn or different tread
DIAMETER_EDIT = 0.004         # the average this far from the configured size is worth a change
# More than this is a measuring mistake (the distance typed isn't how far the robot moved), never
# tread: worn MAXSwerve tread is at most 1/8 in, about 4% of a 3 in wheel. The straight-line test
# refuses the same way. A saved wrong diameter scales odometry, and the geofence and the speed cap
# with it.
DIAMETER_REFUSE = 0.10
LOCATION_EDIT_IN = 0.25       # tape this far from the config is worth a change
MISALIGNED_DEG = 8.0
CURVED_DEG = 3.0
MIN_PUSH_M = 60 * IN           # 5 ft
SPIN_AGREE = 0.03


def _f(level, title, why, **extra):
    d = {"level": level, "title": title, "why": why}
    d.update(extra)
    return d


def _quadrant(name, value, word_pos, word_neg):
    n = name.lower()
    if word_pos in n:
        return 1.0
    if word_neg in n:
        return -1.0
    return 1.0 if value >= 0 else -1.0


def tape_locations(project, wheelbase_in, track_in):
    """Module locations from a tape measure: ``{"rows", "edits", "findings"}``.

    Each module keeps its quadrant (taken from its name - front/back, left/right - or else from the
    sign already configured) and gets half the wheelbase forward or back and half the track left or
    right. Inches, as YAGSL's module files use.
    """
    wb, tw = float(wheelbase_in), float(track_in)
    F = []
    if not (6 <= wb <= 40 and 6 <= tw <= 40):
        return {"rows": [], "edits": [], "findings": [_f(
            "error", "Those measurements don't look like a robot",
            "Measure in inches, from the center of a front wheel's axle to the center of the back "
            "wheel's axle (wheelbase), and from the center of a left wheel to the center of the right "
            "one (track width). A typical frame gives 18 to 30 inches.")]}
    rows, edits = [], []
    for n in project.module_names():
        loc = project.module(n).get("location") or {}
        f, l = float(loc.get("front", 0)), float(loc.get("left", 0))
        nf = round(_quadrant(n, f, "front", "back") * wb / 2, 3)
        nl = round(_quadrant(n, l, "left", "right") * tw / 2, 3)
        moved = math.hypot(nf - f, nl - l)
        rows.append({"name": n, "front": f, "left": l, "new_front": nf, "new_left": nl, "moved_in": moved,
                     "change": moved >= LOCATION_EDIT_IN})
        if moved >= LOCATION_EDIT_IN:
            edits += [(f"modules/{n}.json", ("location", "front"), nf),
                      (f"modules/{n}.json", ("location", "left"), nl)]
    if edits:
        worst = max(rows, key=lambda r: r["moved_in"])
        F.append(_f("warn", f"The module files are up to {worst['moved_in']:.2f} in from the tape",
                    "Odometry turns every rotation of the robot into module speeds using these "
                    "positions. Wrong ones make the wheels fight each other while turning (scrub), and "
                    "the robot's turns come out too big or too small."))
    else:
        F.append(_f("ok", "The module files match the tape", f"Every module within {LOCATION_EDIT_IN} in."))
    if abs(wb - tw) < 0.01 and all(abs(r["front"]) == abs(r["left"]) for r in rows):
        F.append(_f("info", "A square frame", "Fine if it really is square: measure both ways."))
    return {"rows": rows, "edits": edits, "findings": F, "wheelbase_in": wb, "track_in": tw}


# REV: a MAXSwerve wheel's center is 1.75 in from the module's outside edges, so on a module flush
# with the frame's corner it is 1.75 in from both frame edges (revspecs.MAXSWERVE).
MAXSWERVE_EDGE_IN = 1.75
SIDES_DIFFER_IN = 0.25       # the two sides' wheelbases (or tracks) this far apart: a module sits shifted
OFF_CENTER_IN = 0.25         # the wheels' middle this far off the frame's: the robot spins about the frame's


def tape_each_module(project, length_in, width_in, edges, maxswerve=False):
    """Each module's location from a tape, for a frame that isn't even: ``{"rows", "edits", "findings"}``.

    ``length_in`` and ``width_in`` are the frame's outside size, front to back and side to side;
    ``edges`` gives, for each module, ``{"fb": in, "lr": in}``: its axle center to the nearest front
    or back edge, and to the nearest left or right edge. The frame's center is the origin, as the
    files have it; each module keeps its quadrant (from its name, or the sign configured).
    """
    L, W = float(length_in), float(width_in)
    F = []
    if not (12 <= L <= 40 and 12 <= W <= 40):
        return {"rows": [], "edits": [], "findings": [_f(
            "error", "Those frame sizes don't look like a robot",
            "Measure the frame's outside, in inches, without bumpers: front to back, then side to side. "
            "A typical frame is 20 to 30 inches.")]}
    rows, edits, bad = [], [], []
    for n in project.module_names():
        e = (edges or {}).get(n) or {}
        try:
            fb, lr = float(e.get("fb")), float(e.get("lr"))
        except (TypeError, ValueError):
            bad.append(n)
            continue
        if not (0 <= fb < L / 2 and 0 <= lr < W / 2):
            bad.append(n)
            continue
        loc = project.module(n).get("location") or {}
        f, l = float(loc.get("front", 0)), float(loc.get("left", 0))
        nf = round(_quadrant(n, f, "front", "back") * (L / 2 - fb), 3)
        nl = round(_quadrant(n, l, "left", "right") * (W / 2 - lr), 3)
        moved = math.hypot(nf - f, nl - l)
        rows.append({"name": n, "front": f, "left": l, "new_front": nf, "new_left": nl, "moved_in": moved,
                     "change": moved >= LOCATION_EDIT_IN, "fb": fb, "lr": lr})
        if moved >= LOCATION_EDIT_IN:
            edits += [(f"modules/{n}.json", ("location", "front"), nf),
                      (f"modules/{n}.json", ("location", "left"), nl)]
    if bad:
        return {"rows": [], "edits": [], "findings": [_f(
            "error", f"Two readings for every module, please: {', '.join(bad)}",
            "For each wheel: its axle center to the nearest front or back edge of the frame, and to the "
            "nearest left or right edge, in inches. Each is less than half the frame.")]}
    if edits:
        worst = max(rows, key=lambda r: r["moved_in"])
        F.append(_f("warn", f"The module files are up to {worst['moved_in']:.2f} in from the tape",
                    "Odometry turns every rotation of the robot into module speeds using these "
                    "positions. Wrong ones make the wheels fight each other while turning (scrub), and "
                    "the robot's turns come out too big or too small."))
    else:
        F.append(_f("ok", "The module files match the tape", f"Every module within {LOCATION_EDIT_IN} in."))
    by = {}
    for r in rows:
        by[(r["new_front"] > 0, r["new_left"] > 0)] = r
    corners = [by.get(k) for k in ((True, True), (True, False), (False, True), (False, False))]
    if all(corners):
        fl, fr, bl, br = corners
        wb_l, wb_r = fl["new_front"] - bl["new_front"], fr["new_front"] - br["new_front"]
        tw_f, tw_b = fl["new_left"] - fr["new_left"], bl["new_left"] - br["new_left"]
        if abs(wb_l - wb_r) > SIDES_DIFFER_IN:
            F.append(_f("warn", f"The left wheels are {abs(wb_l - wb_r):.2f} in {'further apart' if wb_l > wb_r else 'closer together'} than the right",
                        f"Wheelbase {wb_l:.2f} in on the left, {wb_r:.2f} in on the right: a module sits shifted on "
                        "the frame, or a reading is off. Measure that side again; the files take each "
                        "module where it really is either way."))
        if abs(tw_f - tw_b) > SIDES_DIFFER_IN:
            F.append(_f("warn", f"The front wheels are {abs(tw_f - tw_b):.2f} in {'further apart' if tw_f > tw_b else 'closer together'} than the back",
                        f"Track width {tw_f:.2f} in at the front, {tw_b:.2f} in at the back: a module sits shifted, "
                        "or a reading is off. Measure again; the files take each module where it really is."))
        cx = (fl["new_front"] + fr["new_front"] + bl["new_front"] + br["new_front"]) / 4
        cy = (fl["new_left"] + fr["new_left"] + bl["new_left"] + br["new_left"]) / 4
        if math.hypot(cx, cy) > OFF_CENTER_IN:
            where = " and ".join(w for w in (f"{abs(cx):.2f} in toward the {'front' if cx > 0 else 'back'}" if abs(cx) > 0.05 else "",
                                             f"{abs(cy):.2f} in to the {'left' if cy > 0 else 'right'}" if abs(cy) > 0.05 else "") if w)
            F.append(_f("info", f"The wheels' middle is {where} of the frame's",
                        "The files measure from the frame's center, so the robot turns about that point and "
                        "the wheels' middle swings a little as it does. That is fine, and it is where the "
                        "camera positions and PathPlanner measure from too: keep all three on the frame's center."))
    if maxswerve:
        odd = [r for r in rows if max(abs(r["fb"] - MAXSWERVE_EDGE_IN), abs(r["lr"] - MAXSWERVE_EDGE_IN)) > 0.5]
        if odd:
            F.append(_f("info", f"{', '.join(r['name'] for r in odd)}: not {MAXSWERVE_EDGE_IN} in from the frame's edges",
                        f"REV puts a MAXSwerve wheel's center {MAXSWERVE_EDGE_IN} in from the module's outside edges, "
                        "so a module flush with the frame's corner reads that from both edges. Another number "
                        "means the module sits inset (fine, measured as it is) or the tape went to the "
                        "module's edge instead of the wheel's center."))
    return {"rows": rows, "edits": edits, "findings": F, "length_in": L, "width_in": W}


def _module_count(ch):
    return len({k.split(".")[0] for k in ch if k.startswith("m") and k.endswith(".pos")})


def wheel_sizes(capture, tape_m, configured_in, names=None, year=2026):
    """Each wheel's real diameter from a straight push in coast: ``{"rows", "average_in", ...}``.

    ``capture`` is a capture run (channels ``m<i>.pos`` meters, ``m<i>.steer`` degrees,
    ``heading`` degrees); ``tape_m`` how far the robot really went; ``configured_in`` the wheel
    diameter odometry uses now, in inches as both YAGSL years' files give it; ``year`` the robot's
    YAGSL year, which names the setting the edit writes (2026 conversionFactors, 2027 gearing).
    """
    ch = capture.get("channels") or {}
    n = _module_count(ch)
    names = list(names or [])[:n] + [f"module {i}" for i in range(len(names or []), n)]
    F, rows = [], []
    tape = float(tape_m)
    if n == 0 or tape <= 0:
        return {"rows": [], "findings": [_f("error", "Nothing to measure",
                                            "Record the push first, and type how far the robot went.")]}
    heading = A.unwrap_deg(ch.get("heading") or [])
    curved = abs(heading[-1] - heading[0]) if len(heading) > 1 else 0.0
    for i in range(n):
        pos = ch.get(f"m{i}.pos") or []
        steer = ch.get(f"m{i}.steer") or []
        if len(pos) < 2:
            continue
        d = pos[-1] - pos[0]
        # The wheel's axis while it was rolling, against straight ahead. Averaged as an axis (double
        # the angle, average the unit vectors, halve it), so 179 and -179 average to 180, not 0, and
        # a wheel pointing backwards counts as straight: it just rolls backwards.
        moving = [k for k in range(1, len(pos)) if abs(pos[k] - pos[k - 1]) > 1e-4 and k < len(steer)]
        sx = sum(math.cos(math.radians(2 * steer[k])) for k in moving)
        sy = sum(math.sin(math.radians(2 * steer[k])) for k in moving)
        off = abs(math.degrees(math.atan2(sy, sx)) / 2) if moving else 0.0
        rolled = abs(d)
        real = configured_in * tape * math.cos(math.radians(off)) / rolled if rolled > 0.05 else float("nan")
        rows.append({"name": names[i], "encoder_m": d, "angle_deg": off, "diameter_in": real})
    good = [r["diameter_in"] for r in rows if A.finite(r["diameter_in"])]
    if not good:
        return {"rows": rows, "findings": [_f("error", "No wheel turned",
                                              "Coast mode must be on while pushing: run the push "
                                              "recording, then push.")]}
    avg = A.mean(good)
    for r in rows:
        r["vs_average"] = r["diameter_in"] / avg - 1 if A.finite(r["diameter_in"]) else float("nan")
    if tape < MIN_PUSH_M:
        F.append(_f("warn", f"A short push ({U.length(tape)})",
                    f"Measuring a 1% difference needs a push of at least {U.length(MIN_PUSH_M, 0)}: a 1 in "
                    "tape error over 50 in is already 2%."))
    if curved > CURVED_DEG:
        F.append(_f("warn", f"The push curved by {curved:.1f} degrees",
                    "The wheels on the outside of a curve roll further than those inside it. Push "
                    "straight along the tape and repeat."))
    for r in rows:
        if r["angle_deg"] > MISALIGNED_DEG:
            F.append(_f("warn", f"{r['name']} pointed {r['angle_deg']:.0f} degrees off straight",
                        "Point every wheel straight ahead before pushing; a wheel at an angle rolls "
                        "less than the robot moves (corrected for here, but less accurately).",
                        where={"devices": [r["name"] + " drive"]}))
        if r["encoder_m"] < -0.05:
            F.append(_f("info", f"{r['name']}'s distance counted backwards",
                        "Fine if the robot was pushed backwards. If not, that drive motor's inversion "
                        "is wrong - the hand check would show it too."))
    pushed = list(F)   # what is wrong with this push itself
    meta = {k: (capture.get("meta") or {}).get(k) for k in ("drive_gear_ratio", "steer_gear_ratio")}
    edits = _judge_wheels(F, rows, avg, configured_in, tape, meta, year)
    return {"rows": rows, "average_in": avg, "configured_in": configured_in, "tape_m": tape,
            "curved_deg": curved, "edits": edits, "findings": F, "pushed": pushed, "meta": meta}


def wheel_passes(results, year=2026):
    """Decision 395 (Stuart 12-24): several pushes, averaged. ``results``: each push's :func:`wheel_sizes`. The
    pushes' own spread (largest average less smallest) is what a push can be off by, so the size in the
    files changes only when it is off by more than that, and only after two."""
    good = [r for r in results if r.get("average_in")]
    if not good:
        return dict(results[-1], passes=0) if results else {"rows": [], "findings": [], "edits": [], "passes": 0}
    last = good[-1]
    each = [r["average_in"] for r in good]
    out = dict(last, passes=len(good), each_in=each, edits=[])
    if len(good) == 1:
        out["findings"] = [f for f in last["findings"] if f["level"] != "ok"] + [_f(
            "info", "One more push before it can be saved",
            "One push can't show how much pushes differ: a mistaped or crooked one goes straight into the answer. "
            "Push again, the same way; two that agree can be saved.")]
        return out
    avg, spread = A.mean(each), max(each) - min(each)
    rows = []
    for k, r in enumerate(last["rows"]):
        d = [q["rows"][k]["diameter_in"] for q in good if k < len(q["rows"]) and A.finite(q["rows"][k]["diameter_in"])]
        m = A.mean(d) if d else float("nan")
        rows.append(dict(r, diameter_in=m, range_in=max(d) - min(d) if d else float("nan"),
                         vs_average=m / avg - 1 if d else float("nan")))
    F = [f for i, r in enumerate(good) for f in r.get("pushed", []) for f in [dict(f, title=f"Push {i + 1}: {f['title']}")]]
    out.update(rows=rows, average_in=avg, spread_in=spread, findings=F)
    out["edits"] = _judge_wheels(F, rows, avg, last["configured_in"], last["tape_m"], last.get("meta") or {}, year, spread)
    return out


def _judge_wheels(F, rows, avg, configured_in, tape, meta, year, spread=0.0):
    """What the wheels' sizes mean, added to ``F``, and the edits they call for. ``spread``: how far apart
    several pushes' averages were, in inches; a smaller change than that was not shown."""
    worst = max(rows, key=lambda r: abs(r["vs_average"]) if A.finite(r["vs_average"]) else 0)
    if A.finite(worst["vs_average"]) and abs(worst["vs_average"]) > max(WHEEL_SPREAD_WARN, (worst.get("range_in") or 0) / avg):
        F.append(_f("warn", f"{worst['name']}'s wheel is {abs(worst['vs_average']) * 100:.1f}% "
                            f"{'smaller' if worst['vs_average'] < 0 else 'bigger'} than the average",
                    "Worn or compressed tread, or a different wheel. The code uses one wheel size for "
                    "every module, so the best fix is new tread on that module; until then that wheel "
                    "drags while driving straight.", where={"devices": [worst["name"] + " drive"]}))
    edits = []
    change = avg / configured_in - 1
    # A wheel can't be 17% bigger, but every motor turning 17% more per wheel turn can: the gearing.
    gear = R.drive_scale_hint(1 + change, meta.get("drive_gear_ratio"), meta.get("steer_gear_ratio"))
    if abs(change) > DIAMETER_REFUSE and gear:
        F.append(_f("error", f"The push says the wheels are {abs(change) * 100:.0f}% {'smaller' if change < 0 else 'bigger'}: "
                             f"that matches {gear['name']} ({gear['ratio']:.2f}:1), not the configured {gear['configured']:g}:1",
                    "No wheel wears or grows that much, but a different pinion turns the motor that much more (or "
                    "less) per wheel turn. Count a pinion's teeth; with the right gear ratio in the files, push again. "
                    "Nothing will be saved from this push."))
    elif abs(change) > DIAMETER_REFUSE:
        F.append(_f("error", f"The push says the wheels are {abs(change) * 100:.0f}% "
                             f"{'smaller' if change < 0 else 'bigger'} than configured: that is a measuring mistake",
                    f"Worn tread is at most about 4% smaller. Check that {U.length(tape)} is how far the robot really "
                    "moved (measure from the same point on the frame at the start and the end), and push "
                    "again. Nothing will be saved from this push."))
    elif spread and DIAMETER_EDIT < abs(change) <= spread / configured_in:
        F.append(_f("warn", f"The pushes differ by {spread:.3f} in: too much to change the wheel size",
                    f"They average {avg:.3f} in against {configured_in:g} in configured, which is less than they differ from "
                    "each other. Push again, straight along the tape, and measure from the same point on the frame."))
    elif abs(change) > DIAMETER_EDIT:
        edits.append(("modules/physicalproperties.json", ("gearing" if year == 2027 else "conversionFactors", "drive", "diameter"),
                      round(avg, 4)))
        F.append(_f("warn", f"The wheels are {abs(change) * 100:.1f}% {'smaller' if change < 0 else 'bigger'} "
                            f"than configured ({avg:.3f} in, not {configured_in:g} in)",
                    "Odometry turns wheel rotations into distance with this number, so every distance "
                    "the robot thinks it drove is off by the same amount. Update the wheel diameter "
                    "(and PathPlanner's wheel radius with it). It is the size on the carpet you pushed on: tread "
                    "sinks into a softer one."))
    elif len(F) == 0:
        F.append(_f("ok", "Wheel sizes match the configuration",
                    f"Average {avg:.3f} in against {configured_in:g} in configured."))
    return edits


def spin_check(spin_report_measured, configured_over_real=1.0):
    """Do the module positions and wheel sizes agree, judged from a floor spin's report?

    ``gyro_over_wheels`` is how fast the robot turned against how fast its wheels say it turned.
    With true positions and wheel sizes it is 1. Above 1 the modules sit closer to the center than
    configured (or the wheels are bigger); below 1, the other way - or the wheels slipped.
    ``configured_over_real`` is the configured wheel diameter over the real one from a push (above 1
    for worn tread, which reads long).
    """
    gw = (spin_report_measured or {}).get("gyro_over_wheels")
    if gw is None or not A.finite(gw) or gw <= 0:
        return {"findings": [_f("info", "No spin on the floor to check against",
                                "Run the spin test on the floor (Tune drive train) after updating the positions.")]}
    # Wheels read v = w_true * r_true * s with s = configured/real diameter, and are judged against
    # r_cfg: gyro/wheels = r_cfg / (r_true * s).
    radius_ratio = 1 / (gw * configured_over_real)
    F = []
    if abs(radius_ratio - 1) <= SPIN_AGREE:
        F.append(_f("ok", "The spin agrees with the module positions",
                    f"The robot turned within {abs(radius_ratio - 1) * 100:.1f}% of what its wheels and "
                    "module positions predict."))
    else:
        F.append(_f("warn", f"The robot turns as if its modules were {radius_ratio:.3f}x as far from the "
                            "center as configured",
                    "Measure wheelbase and track width again (axle center to axle center, not the frame), "
                    "and check the wheel sizes with a push. If both are right, the wheels slipped: spin "
                    "slower and repeat."))
    return {"gyro_over_wheels": gw, "radius_ratio": radius_ratio, "findings": F}


# ============================================================================ the gyro
#
# Where the gyro sits doesn't matter for localization: odometry uses only the heading, and every
# point of a rigid robot turns by the same angle. What matters is how it reads:
#
# * drift: the heading creeping while nothing moves (startup calibration with the robot moving, a
#   warm sensor);
# * scale: a gyro that reads 1% short turns ten spins into 36 degrees of heading error, and field-
#   relative driving and every auto inherit it;
# * tilt: a gyro mounted off level reads turns short (by the cosine of the tilt, unless it corrects
#   for it), and its roll and pitch read that tilt on a level floor.

DRIFT_WARN_DPM = 0.5
SCALE_OK = 0.0025
SCALE_BAD = 0.01
TILT_WARN_DEG = 3.0


def _tilt(ch):
    roll = [v for v in ch.get("roll") or [] if A.finite(v)]
    pitch = [v for v in ch.get("pitch") or [] if A.finite(v)]
    return (A.mean(roll) if roll else None, A.mean(pitch) if pitch else None)


def _tilt_finding(ch, F):
    roll, pitch = _tilt(ch)
    if roll is None or pitch is None:
        return None
    tilt = math.hypot(roll, pitch)
    if tilt > TILT_WARN_DEG:
        F.append(_f("warn", f"The gyro is mounted {tilt:.1f} degrees off level (roll {roll:.1f}, pitch {pitch:.1f})",
                    "On a level floor its roll and pitch should read near zero. A tilted gyro can read turns "
                    f"short by about {(1 - math.cos(math.radians(tilt))) * 100:.2f}%, and its startup calibration "
                    "is less sure of which way is down. Mount it flat and firm, away from vibrating mechanisms."))
    return tilt


def gyro_still(capture):
    """Drift and mount tilt from a capture with the robot standing still."""
    ch = capture.get("channels") or {}
    t, h = ch.get("t") or [], A.unwrap_deg(ch.get("heading") or [])
    F = []
    from .advisor import GYRO_DRIFT_MIN_S
    if len(t) < 20 or t[-1] - t[0] < GYRO_DRIFT_MIN_S:
        return {"findings": [_f("error", "Too short to judge drift",
                                f"Record at least {GYRO_DRIFT_MIN_S:.0f} s with the robot still: shorter, the "
                                "gyro's noise is as big as its drift.")]}
    # Least-squares slope, so one noisy sample at either end doesn't decide it.
    tm, hm = A.mean(t), A.mean(h)
    slope = sum((a - tm) * (b - hm) for a, b in zip(t, h)) / sum((a - tm) ** 2 for a in t)
    dpm = slope * 60
    moved = max(h) - min(h)
    tilt = _tilt_finding(ch, F)
    if abs(dpm) > DRIFT_WARN_DPM:
        F.append(_f("warn", f"The heading drifts {abs(dpm):.2f} degrees a minute standing still",
                    "Over a 2.5-minute match that is several degrees of field-relative error. Keep the robot "
                    "completely still while the gyro calibrates after power-on (the top bar shows it), keep it "
                    "away from motors' magnetic fields and vibration, and re-run this once it has warmed up. "
                    "AprilTags correct heading as they are seen."))
    elif moved == 0 and capture.get("env") != "SIM":        # decision 603
        F.append(_f("info", "The heading was one exact number the whole time",
                    "Either the gyro is very steady, or the robot code isn't getting fresh readings from it. Turn the robot by "
                    "hand and watch the heading: if it follows, there is no drift to fix."))
    else:
        F.append(_f("ok", f"Drift {abs(dpm):.2f} degrees a minute", "Fine for a match."))
    return {"drift_deg_per_min": dpm, "spread_deg": moved, "tilt_deg": tilt, "seconds": t[-1] - t[0],
            "findings": F}


def gyro_turns(capture, turns, year=2026):
    """Scale and direction from full counter-clockwise turns that end back on the starting line.
    ``year``: the robot's YAGSL year, which names the setting that flips the gyro."""
    ch = capture.get("channels") or {}
    h = A.unwrap_deg(ch.get("heading") or [])
    F = []
    if len(h) < 10:
        return {"findings": [_f("error", "Nothing recorded", "Record the turns first.")]}
    # The start and end values are the robot sitting on the line: average the still ends.
    k = max(3, len(h) // 40)
    delta = A.median(h[-k:]) - A.median(h[:k])
    want = 360.0 * turns
    if delta < 0 and abs(abs(delta) - want) < 180:
        F.append(_f("error", "Counter-clockwise turns read as clockwise",
                    "WPILib and YAGSL want counter-clockwise positive. With it backwards, field-relative driving "
                    f"rotates the wrong way as the robot turns. Flip {'gyroInvert' if year == 2027 else 'invertedIMU'} in swervedrive.json (the spin test "
                    "checks the same thing). If the robot really turned clockwise, record again counter-clockwise."))
    seen = abs(delta) / 360.0
    if abs(seen - turns) > 0.25:
        return {"delta_deg": delta, "findings": F + [_f(
            "error", f"It read {seen:.2f} turns, not {turns}",
            "Did it make exactly that many turns and stop on the line? Count again, or change the number of "
            "turns to what was really done.")]}
    err = abs(delta) / want - 1
    tilt = _tilt_finding(ch, F)
    if abs(err) <= SCALE_OK:
        F.append(_f("ok", f"The gyro read {abs(delta):.1f} of {want:.0f} degrees ({err * 100:+.2f}%)",
                    "Within a quarter of a percent: under a degree of error per turn."))
    else:
        F.append(_f("error" if abs(err) > SCALE_BAD else "warn",
                    f"The gyro reads turns {abs(err) * 100:.2f}% {'long' if err > 0 else 'short'} "
                    f"({abs(delta):.1f} of {want:.0f} degrees)",
                    f"About {abs(err) * 360:.1f} degrees of heading error for every turn, which field-relative "
                    "driving and every auto inherit. YAGSL can't rescale a gyro, so fix the cause: mount it level "
                    "and firm, check it isn't near a motor, and repeat. AprilTags correct heading as they are "
                    "seen. If it stays above 1%, a software correction (wrapping YAGSL's gyro) is the next step."))
    return {"delta_deg": delta, "turns": turns, "scale_error": err, "tilt_deg": tilt, "findings": F}
