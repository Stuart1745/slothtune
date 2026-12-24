"""Decision 322: compare autos - the same auto, match after match, on one field.

From DogLog Studio's "Compare autos" (Stuart 12-18): replay several matches that ran the same auto
on one field and see where the runs start to drift apart. After the match already reads each match
log (:mod:`postmatch`); this takes each one's autonomous period and the robot's pose through it
(``Odometry/Robot``, a Pose2d the robot library logs every loop), on one clock from the moment auto
started, and finds the first moment the runs separate.

1. **Each match's auto** (:func:`auto_track`): the first enabled-and-autonomous stretch the Driver
   Station logged; the pose sampled every ``DT`` seconds from its start (sample and hold, as the
   log keeps a value only when it changes); the auto's name when the log says it (the robot
   library's ``SlothTune/Auto``, or an AdvantageKit ``LoggedDashboardChooser`` with "auto" in its
   key); and the alliance (PathPlanner flips an auto for red, so red runs are on the other half).
2. **Which matches** (:func:`default_pick`): the newest match's auto, and every other match that
   ran the same one from the same alliance. A log that doesn't name its auto is grouped with the
   unnamed runs that started near it; the student can change the pick.
3. **Where they split** (:func:`compare`): at each moment, the widest gap between any two runs.
   The first moment it passes ``SPLIT_M`` and stays past it for ``HOLD_S`` is the split, with which
   run left the others; the heading the same with ``SPLIT_DEG``. Early (``START_S``) points at the
   start pose or the gyro; late at wheel slip, a bump or a hit, or a module that lost its angle.

``SPLIT_M`` is 0.15 m (6 in): a well-tuned swerve's odometry wanders 1 to 3 in over an auto, run to
run, so 6 in is past that noise; and it is about what turns a scored shot into a miss or a pickup
into a push, so a smaller gap rarely matters on the field.
"""

from __future__ import annotations

import math
from itertools import combinations

from . import logsummary as L

DT = 0.1                 # s between the drawn points: 10 a second is smooth at the map's size
MAX_S = 30.0             # an auto runs 15 to 20 s; a longer "auto" (in the shop) is cut here
SPLIT_M = 0.15           # 6 in: past run-to-run odometry noise, about what misses a target (above)
SPLIT_DEG = 5.0          # 5 deg: past gyro noise over an auto; at 10 ft it is 10 in sideways
HOLD_S = 0.3             # a gap must last this long to count: one jumpy camera fix is not a split
START_S = 1.0            # a split this soon after auto starts was there from the start
NEAR_START_M = 1.0       # unnamed autos that started this close are taken as the same auto
IN = 39.3701
AUTO_KEY = "/RealOutputs/SlothTune/Auto"
DASH = ("/DashboardInputs/", "/TunableInputs/")      # 2026's, 2027's
ALLIANCE_KEY = "/DriverStation/AllianceStation"


def alliance_of(series, t):
    """"red", "blue" or None, from AdvantageKit's AllianceStation (the HAL's: 1 to 3 red, 4 to 6 blue)."""
    v = L._value_at(series.get(ALLIANCE_KEY), t + 0.5)
    if isinstance(v, (int, float)):
        return "red" if 1 <= v <= 3 else "blue" if 4 <= v <= 6 else None
    return None


def auto_name(series, t):
    """The auto the log says was picked when auto started at ``t``, or None. Sloth Tune's own
    ``SlothTune/Auto`` first, then any dashboard chooser with "auto" in its key."""
    keys = [AUTO_KEY] + sorted(k for k in series if k.startswith(DASH) and "auto" in k.lower())
    for k in keys:
        v = L._value_at(series.get(k), t + 0.5)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def _pose(p):
    try:
        return p["translation"]["x"], p["translation"]["y"], math.degrees(p["rotation"]["value"])
    except (KeyError, TypeError):
        return None


def auto_track(series, dt=DT):
    """This match's auto: ``{"ran", "name", "alliance", "length_s", "points", "why"}``. ``points``:
    ``[x m, y m, heading deg]`` every ``dt`` s from auto's start. ``ran`` False (and ``why``) for a
    log with no auto, or no pose through it."""
    ph = L.phases(series)
    a = next(((s, e) for s, e, n in ph if n == "auto"), None)
    if not a:
        return {"ran": False, "why": "No auto in this log: the robot was never enabled in autonomous."}
    start, end = a
    length = min(MAX_S, max(0.0, end - start))
    out = {"ran": False, "name": auto_name(series, start), "alliance": alliance_of(series, start),
           "length_s": round(length, 2), "points": []}
    poses = [(t, q) for t, p in series.get(L.POSE) or [] if (q := _pose(p))]
    inside = [q for t, q in poses if start <= t <= start + length]
    if not inside:
        out["why"] = "The log has no robot pose (Odometry/Robot) during auto."
        return out
    pts, j, last = [], 0, None
    for i in range(int(length / dt + 1e-9) + 1):
        t = start + i * dt
        while j < len(poses) and poses[j][0] <= t + 1e-6:
            last = poses[j][1]
            j += 1
        q = last or next(q for tq, q in poses if tq >= start)
        pts.append([round(q[0], 3), round(q[1], 3), round(q[2], 1)])
    out.update(ran=True, points=pts)
    return out


def _turn(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _first_held(gaps, limit, dt):
    """The first index whose gap reaches ``limit`` and stays there for HOLD_S (or to the end)."""
    k = max(1, int(round(HOLD_S / dt)))
    for i, g in enumerate(gaps):
        if g is None or g < limit:
            continue
        run = [x for x in gaps[i:i + k] if x is not None]
        if all(x >= limit for x in run):
            return i
    return None


def _outlier(rows):
    """With 3 or more runs, the one farthest (on average) from the rest, else None."""
    if len(rows) < 3:
        return None
    far = [(sum(math.hypot(a[1][0] - b[1][0], a[1][1] - b[1][1]) for b in rows if b is not a) / (len(rows) - 1), a[0])
           for a in rows]
    far.sort(reverse=True)
    # Only when it stands out: farther from the others than the next one is by half again.
    return far[0][1] if far[0][0] >= 1.5 * far[1][0] else None


def compare(tracks, dt=DT, split_m=SPLIT_M, split_deg=SPLIT_DEG):
    """``tracks``: ``[(label, points)]``. Where the runs split, and what that points at::

        {"gaps_in": [...], "split": {"t", "gap_in", "pair", "left"} | None, "heading_split": {...} | None,
         "end_gap_in", "verdict": {"kind", "headline", "means", "look", "learn"}}

    ``gaps_in``: the widest gap between any two runs at each moment, in inches (None where fewer than
    two runs are still going). ``left``: the run that left the others, when one clearly did."""
    tracks = [(lab, pts) for lab, pts in tracks if pts]
    if len(tracks) < 2:
        return {"gaps_in": [], "split": None, "heading_split": None, "end_gap_in": None,
                "verdict": {"kind": "pick", "headline": "Pick two or more matches that ran the same auto.",
                            "means": "", "look": [], "learn": []}}
    n = max(len(p) for _, p in tracks)
    gaps, turns, pairs = [], [], []
    for i in range(n):
        rows = [(lab, p[i]) for lab, p in tracks if i < len(p)]
        if len(rows) < 2:
            gaps.append(None), turns.append(None), pairs.append(None)
            continue
        d, pair = max(((math.hypot(a[1][0] - b[1][0], a[1][1] - b[1][1]), (a[0], b[0])) for a, b in combinations(rows, 2)),
                      key=lambda x: x[0])
        gaps.append(d)
        pairs.append(pair)
        turns.append(max(_turn(a[1][2], b[1][2]) for a, b in combinations(rows, 2)))
    i = _first_held(gaps, split_m, dt)
    h = _first_held(turns, split_deg, dt)
    split = heading = None
    if i is not None:
        rows = [(lab, p[i]) for lab, p in tracks if i < len(p)]
        split = {"t": round(i * dt, 2), "gap_in": round(gaps[i] * IN, 1), "pair": list(pairs[i]), "left": _outlier(rows)}
    if h is not None:
        heading = {"t": round(h * dt, 2), "deg": round(turns[h], 1)}
    shared = min(len(p) for _, p in tracks) - 1
    end_gap = gaps[shared] if 0 <= shared < len(gaps) else None
    out = {"gaps_in": [None if g is None else round(g * IN, 1) for g in gaps], "split": split, "heading_split": heading,
           "end_gap_in": None if end_gap is None else round(end_gap * IN, 1)}
    out["verdict"] = verdict(split, heading, out["end_gap_in"], len(tracks))
    return out


def length(inches):
    """A distance as people read it: under 2 ft in inches (whole ones past 2 in), else feet."""
    if inches >= 24:
        return f"{inches / 12:.1f} ft"
    return f"{round(inches)} in" if inches >= 2 else f"{inches:.1f} in"


def _who(split):
    if split.get("left"):
        return f"{split['left']} left the others"
    return f"{split['pair'][0]} and {split['pair'][1]} were farthest apart"


def verdict(split, heading, end_gap_in, k):
    """What the split means for the students: the headline, why, where to look, the lessons."""
    lim = f"{SPLIT_M * IN:.0f} in"
    if split is None and heading is None:
        return {"kind": "together", "headline": f"These {k} runs stayed within {lim} of each other the whole auto.",
                "means": f"As repeatable as the logs can show: they ended {length(end_gap_in or 0)} apart. If the auto still "
                         "misses on the field, the robot is wrong the same way every time: where it thinks it is "
                         "drifts from where it really is (wheel size, the gyro, a camera mount), or the path "
                         "itself is off.",
                "look": ["Measure where the robot really stops against where the path ends: a steady miss is "
                         "odometry, fixed once."],
                "learn": ["odometry", "pose_fusion", "pathplanner_settings"]}
    if split is None:
        return {"kind": "heading", "headline": f"Their headings split at {heading['t']:g} s ({heading['deg']:g}° apart), "
                                               "though their paths stayed together.",
                "means": "The robot faced different ways in the same spot: the gyro drifted or was knocked, or it "
                         "was zeroed facing a different way.",
                "look": ["Zero the gyro with the robot square to the wall, and check it holds still on the Live tab.",
                         "Mount the gyro firmly near the robot's middle: a loose one counts every bump as a turn."],
                "learn": ["gyro", "odometry"]}
    t, who = split["t"], _who(split)
    early_heading = heading is not None and heading["t"] <= split["t"]
    if t <= START_S:
        return {"kind": "start", "headline": f"They were apart from the start: {length(split['gap_in'])} at {t:g} s ({who}).",
                "means": "Drifting from the very start points at the start, not the drive: the robot was set down "
                         "in a different spot or facing a different way, or the auto didn't reset its pose to the "
                         "path's start." + (" The headings were apart from the start too: the gyro, zeroed facing a "
                                            "different way." if early_heading else ""),
                "look": ["Mark the starting spot on the carpet (tape, or a jig against the wall) and set the robot "
                         "down the same way every match.",
                         "Check the auto resets odometry to its starting pose (PathPlanner: Reset odometry, on).",
                         "Zero the gyro with the robot square to the wall before every match."],
                "learn": ["odometry", "gyro", "pathplanner_settings"]}
    return {"kind": "late", "headline": f"They ran together for {t:g} s, then split: {length(split['gap_in'])} apart at {t:g} s "
                                        f"({who}).",
            "means": "Drifting partway through points at what happened right then: a wheel slipping (accelerating or "
                     "stopping hard, worn tread, a dusty field), a bump or a hit, or a swerve module that lost its "
                     "angle." + (f" The headings split first, at {heading['t']:g} s: the robot turned without the "
                                 "gyro knowing, or the gyro was knocked." if early_heading else ""),
            "look": [f"Scrub to {t:g} s: what was the robot doing? Speeding up, braking or turning hard is wheel slip; "
                     "crossing a bump or meeting a robot is a hit.",
                     "That match's Hits and jams, and its To fix list: a module dropping off CAN or rebooting there "
                     "loses its angle.",
                     "Worn tread slips first: look at the wheels of the run that left the others."],
            "learn": ["odometry", "slip_current", "absolute_encoder", "gyro"]}


def default_pick(matches):
    """``matches``: ``[{"name", "auto": auto_track(...)}]``, oldest first. The newest match that drew
    an auto, with every other that ran the same one from the same side. ``(names, why)``."""
    ran = [m for m in matches if (m.get("auto") or {}).get("ran")]
    if not ran:
        return [], "None of these logs has an auto with the robot's pose in it."
    last = ran[-1]["auto"]
    same = lambda a: a.get("alliance") == last.get("alliance")  # noqa: E731
    if last.get("name"):
        pick = [m for m in ran if m["auto"].get("name") == last["name"] and same(m["auto"])]
        why = f"Every match that ran \"{last['name']}\"" + (f" from the {last['alliance']} side" if last.get("alliance") else "") + "."
    else:
        x0, y0 = last["points"][0][:2]
        pick = [m for m in ran if not m["auto"].get("name") and same(m["auto"])
                and math.hypot(m["auto"]["points"][0][0] - x0, m["auto"]["points"][0][1] - y0) <= NEAR_START_M]
        why = ("These logs don't say which auto ran, so the matches that started within "
               f"{NEAR_START_M * 3.28084:.0f} ft of the newest one are picked. Untick any that ran a different auto.")
    return [m["name"] for m in pick], why
