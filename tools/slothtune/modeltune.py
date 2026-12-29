"""Model-based tuning (decision 75): measure a mechanism on blocks, then compute its gains.

The round-by-round tuner guessed: change one gain, run, look, change again. This measures the
mechanism once and works the gains out from what it measured, the way WPILib's SysId does and the
way the teams that publish their methods (971, 6328) tune:

1. :func:`fit`: SysId's discrete-time least squares over a slow voltage ramp and a quick voltage
   step, each way: ``v[k+1] = a v[k] + b u[k] + c sgn(v[k])`` (``+ d`` for an elevator's gravity,
   ``+ d cos(x) + e sin(x)`` for an arm's), giving kS, kV, kA and kG (and where an arm's gravity
   pulls hardest). :func:`fit_held` is the same from position alone, exact for volts a robot loop
   holds between samples (the robot's ``system_id`` test).
2. :func:`delay`: how far the controller's own speed reading lags the position's: a SPARK's speed
   filter adds tens of milliseconds, and the feedback gains must allow for it.
3. :func:`lqr_pd`: a position loop's kP and kD as SysId computes them: a linear-quadratic regulator
   (Bryson's weights: the position error worth ``r`` volts), discretized at the SPARK's 1 ms loop,
   then compensated for the delay.
4. :func:`simc_pi`: a speed loop's kP and kI by Skogestad's SIMC rule, which writes the delay in
   explicitly (SysId's regulator gives a speed loop almost no gain once the filter's delay is in).
5. :func:`maxmotion`: MAXMotion's cruise speed and acceleration from the model, the battery the
   robot measured under load (decision 77) and the current limit.
6. :func:`predict`: the loop simulated at 1 kHz with the delay, saturation and friction, so a check
   run is judged against what the model expected: more than twice off means measure again.
7. :func:`spark_gains`: everything in the units a SPARK takes: kP, kI, kD per its own position or
   speed unit and the compensation voltage, the feedforward in volts.

Pure Python (the team laptops have no numpy or scipy): the matrices are 2 x 2 or 3 x 3.
"""

from __future__ import annotations

import cmath
import math

from . import analysis as A
from . import units as U

SPARK_DT = 0.001          # a SPARK's closed loop runs every millisecond
V_HEADROOM = 0.8          # MAXMotion plans with 80% of the voltage, leaving the rest for feedback


# ---------------------------------------------------------------------------- small matrices


def _mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]


def _madd(a, b, s=1.0):
    return [[a[i][j] + s * b[i][j] for j in range(len(a[0]))] for i in range(len(a))]


def _mscale(a, s):
    return [[x * s for x in row] for row in a]


def _eye(n):
    return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]


def _t(a):
    return [list(r) for r in zip(*a)]


def expm(a):
    """The matrix exponential (scaling and squaring with a Taylor series): small, well-scaled matrices."""
    n = len(a)
    norm = max(sum(abs(x) for x in row) for row in a)
    s = max(0, int(math.ceil(math.log2(norm))) + 1) if norm > 0.5 else 0
    x = _mscale(a, 1.0 / (2 ** s))
    out, term = _eye(n), _eye(n)
    for k in range(1, 20):
        term = _mscale(_mm(term, x), 1.0 / k)
        out = _madd(out, term)
    for _ in range(s):
        out = _mm(out, out)
    return out


def discretize(a, b, dt):
    """Zero-order-hold discretization of x' = A x + B u: (Ad, Bd), from one exponential."""
    n, m = len(a), len(b[0])
    big = [[0.0] * (n + m) for _ in range(n + m)]
    for i in range(n):
        for j in range(n):
            big[i][j] = a[i][j] * dt
        for j in range(m):
            big[i][n + j] = b[i][j] * dt
    e = expm(big)
    return [row[:n] for row in e[:n]], [row[n:] for row in e[:n]]


def _fractional_power_2x2(m, p):
    """M^p for a 2 x 2 matrix with distinct eigenvalues, through its eigendecomposition."""
    a, b, c, d = m[0][0], m[0][1], m[1][0], m[1][1]
    tr, det = a + d, a * d - b * c
    disc = cmath.sqrt(tr * tr / 4 - det)
    l1, l2 = tr / 2 + disc, tr / 2 - disc
    if abs(l1 - l2) < 1e-12:
        # Repeated eigenvalue: M = l I + N with N nilpotent, so M^p = l^p I + p l^(p-1) N.
        lp = l1 ** p
        n_ = [[a - l1, b], [c, d - l1]]
        return [[(lp + p * l1 ** (p - 1) * n_[i][j] if i == j else p * l1 ** (p - 1) * n_[i][j]).real
                 for j in range(2)] for i in range(2)]
    # Sylvester's formula.
    f1, f2 = l1 ** p, l2 ** p
    out = [[0.0, 0.0], [0.0, 0.0]]
    for i in range(2):
        for j in range(2):
            mij = m[i][j]
            i_ij = 1.0 if i == j else 0.0
            v = f1 * (mij - l2 * i_ij) / (l1 - l2) + f2 * (mij - l1 * i_ij) / (l2 - l1)
            out[i][j] = v.real
    return out


# ---------------------------------------------------------------------------- identification


def fit(t, pos, vel, volts, kind="ELEVATOR", angle_rad_per_unit=None, min_speed=None):
    """kS, kV, kA (and kG) from a run's applied volts and its measured motion, SysId's way.

    ``vel`` is the speed from the position's own differences (a filtered controller reading would
    inflate kA). ``kind`` is ELEVATOR (constant gravity), PIVOT (gravity times cos of the angle, with
    ``angle_rad_per_unit`` turning its position into radians), or FLYWHEEL/ROLLER (none). Samples
    slower than ``min_speed`` (default 2% of the fastest) are left out, as SysId leaves out the
    standstill. Returns ``{"ok", "kS", "kV", "kA", "kG", "offset_rad", "r2", "samples", "why"}``.
    """
    n = min(len(t), len(vel), len(volts))
    if n < 40:
        return {"ok": False, "why": "too few samples"}
    top = max((abs(v) for v in vel[:n] if v == v), default=0.0)
    if top <= 0:
        return {"ok": False, "why": "it never moved"}
    floor = min_speed if min_speed is not None else 0.02 * top
    arm = kind == "PIVOT" and angle_rad_per_unit
    rows, ys, dts = [], [], []
    for k in range(n - 1):
        v0, v1, u = vel[k], vel[k + 1], volts[k]
        dt = t[k + 1] - t[k]
        if not (v0 == v0 and v1 == v1 and u == u) or dt <= 0 or abs(v0) < floor or abs(v1) < floor:
            continue
        row = [v0, u, math.copysign(1.0, v0)]
        if kind == "ELEVATOR":
            row.append(1.0)
        elif arm:
            x = pos[k] * angle_rad_per_unit
            row += [math.cos(x), math.sin(x)]
        rows.append(row)
        ys.append(v1)
        dts.append(dt)
    if len(rows) < 30:
        return {"ok": False, "why": f"only {len(rows)} moving samples"}
    beta, r2 = A.ols(rows, ys)
    if not beta:
        return {"ok": False, "why": "the fit is singular: the run had no variety"}
    T = sorted(dts)[len(dts) // 2]
    alpha, b = beta[0], beta[1]
    if not (0 < alpha < 1) or abs(b) < 1e-12:
        return {"ok": False, "why": f"not a physical fit (alpha {alpha:.4f}): a sign, an inversion, or something pushed it", "r2": r2}
    out = dict({"ok": True, "kG": 0.0, "offset_rad": 0.0, "r2": r2, "samples": len(rows), "dt": T},
               **_constants(beta[0], b, beta[2], T))
    kV, kA = out["kV"], out["kA"]
    out.update(A.fit_quality(rows, ys, T, beta, lambda x: _constants(x[0], x[1], x[2], T)))
    if kind == "ELEVATOR":
        out["kG"] = -beta[3] / b
    elif arm:
        # d cos x + e sin x = -b kG cos(x - phi): phi, where gravity pulls hardest (level), is offset_rad.
        d, e = beta[3], beta[4]
        out["kG"] = math.hypot(d, e) / abs(b)
        out["offset_rad"] = math.atan2(-e, -d) if b > 0 else math.atan2(e, d)
    if kV <= 0 or kA <= 0:
        out.update(ok=False, why="kV or kA came out at or below zero: not a physical fit")
    elif out["speed_r2"] < A.SPEED_R2_MIN:
        out.update(ok=False, why=A.doubtful(out) + " Measure again")
    return out


def _constants(alpha, b, c, T):
    """kS, kV, kA from the discrete fit's speed, volts and friction terms; None when not physical."""
    if not (0 < alpha < 1) or abs(b) < 1e-12:
        return None
    kV = (1 - alpha) / b
    return {"kS": -c / b, "kV": kV, "kA": -kV * T / math.log(alpha)}


def fit_held(t, pos, volts, kind="ELEVATOR", angle_rad_per_unit=None, min_speed=None, max_shift=3, angle=None):
    """:func:`fit` from position alone, for volts held between samples.

    A robot loop sets the volts and holds them until the next loop. Over each interval the speed is
    then exactly ``(x[k+1] - x[k]) / T``, and the next interval's speed is a fixed mix of this one,
    the volts held over it and the volts held over the one before:
    ``v[k+1] = a v[k] + b0 u[k] + b1 u[k-1] + c sgn(v[k]) (+ gravity)``, with ``b0 + b1 = (1 - a) / kV``.
    A central difference would fold the next interval's volts into this sample's speed and inflate
    kA; a backward one without ``u[k-1]`` would leave half of each change unexplained.

    The volts may reach the motor a sample or more after they were recorded (CAN, status frames):
    shifts of 0 to ``max_shift`` samples are tried and the best fit kept (``shift`` in the result).
    A shift of -1 too: a SPARK's applied volts, read right after a command, are its last status
    frame's, which still hold the loop before's command.

    A recorder sampling faster than the position arrives (a status frame every 10 ms, a simulation
    every 20 ms) repeats readings: only the samples where the position changed are kept, each
    interval's volts the average of what was asked over it, and an interval much longer than the
    rest (it sat still) breaks the chain.

    ``angle`` (radians, one per sample) gives an arm's angle apart from ``pos``: the fit can then be
    in the SPARK's own units while its gravity follows the arm's real angle.
    """
    n0 = min(len(t), len(pos), len(volts))
    keep = [k for k in range(n0) if k == 0 or pos[k] != pos[k - 1]]
    rad = [angle[k] for k in keep] if angle is not None else None
    t = [t[k] for k in keep]
    pos = [pos[k] for k in keep]

    def held(shift):
        # The volts over each kept interval, recorded ``shift`` samples before they acted.
        out = []
        for j, k in enumerate(keep):
            end = keep[j + 1] if j + 1 < len(keep) else k + 1
            us = [volts[i - shift] for i in range(k, end)
                  if 0 <= i - shift < len(volts) and volts[i - shift] == volts[i - shift]]
            out.append(sum(us) / len(us) if us else float("nan"))
        return out
    n = len(t)
    if n < 40:
        return {"ok": False, "why": "too few samples"}
    gaps = sorted(t[k] - t[k - 1] for k in range(1, n))
    longest = 2.5 * gaps[len(gaps) // 2]
    sp = [float("nan")] * n
    for k in range(1, n):
        dt = t[k] - t[k - 1]
        if 0 < dt <= longest and pos[k] == pos[k] and pos[k - 1] == pos[k - 1]:
            sp[k] = (pos[k] - pos[k - 1]) / dt
    top = max((abs(v) for v in sp if v == v), default=0.0)
    if top <= 0:
        return {"ok": False, "why": "it never moved"}
    floor = min_speed if min_speed is not None else 0.02 * top
    arm = kind == "PIVOT" and (angle_rad_per_unit or rad is not None)
    best = None
    for shift in range(-1, max_shift + 1):
        u = held(shift)
        rows, ys, dts = [], [], []
        for k in range(1, n - 1):
            v0, v1 = sp[k], sp[k + 1]
            u0, um = u[k], u[k - 1]
            dt = t[k + 1] - t[k]
            if not (v0 == v0 and v1 == v1 and u0 == u0 and um == um) or dt <= 0 \
                    or abs(v0) < floor or abs(v1) < floor:
                continue
            row = [v0, u0, um, math.copysign(1.0, v0)]
            if kind == "ELEVATOR":
                row.append(1.0)
            elif arm:
                x = rad[k] if rad is not None else pos[k] * angle_rad_per_unit
                if x != x:
                    continue
                row += [math.cos(x), math.sin(x)]
            rows.append(row)
            ys.append(v1)
            dts.append(dt)
        if len(rows) < 30:
            continue
        beta, r2 = A.ols(rows, ys)
        if beta and (best is None or r2 > best[1]):
            best = (beta, r2, shift, rows, ys, sorted(dts)[len(dts) // 2])
    if best is None:
        return {"ok": False, "why": "too few moving samples, or the fit is singular: the run had no variety"}
    beta, r2, shift, rows, ys, T = best
    used = len(rows)
    alpha, b = beta[0], beta[1] + beta[2]
    if not (0 < alpha < 1) or abs(b) < 1e-12:
        return {"ok": False, "why": f"not a physical fit (alpha {alpha:.4f}): a sign, an inversion, or something pushed it",
                "r2": r2}
    kV = (1 - alpha) / b
    out = {"ok": True, "kS": -beta[3] / b, "kV": kV, "kA": -kV * T / math.log(alpha), "kG": 0.0, "offset_rad": 0.0,
           "r2": r2, "samples": used, "dt": T, "shift": shift}
    out.update(A.fit_quality(rows, ys, T, beta, lambda x: _constants(x[0], x[1] + x[2], x[3], T)))
    if kind == "ELEVATOR":
        out["kG"] = -beta[4] / b
    elif arm:
        # d cos x + e sin x = -b kG cos(x - phi): phi, where gravity pulls hardest (level), is offset_rad.
        d, e = beta[4], beta[5]
        out["kG"] = math.hypot(d, e) / abs(b)
        out["offset_rad"] = math.atan2(-e, -d) if b > 0 else math.atan2(e, d)
    if kV <= 0 or out["kA"] <= 0:
        out.update(ok=False, why="kV or kA came out at or below zero: not a physical fit")
    elif out["speed_r2"] < A.SPEED_R2_MIN:
        out.update(ok=False, why=A.doubtful(out) + " Measure again")
    return out


def delay(t, pos, ctrl_vel, max_s=0.15):
    """How far the controller's own speed reading lags the speed worked out from position, seconds:
    the lag that best lines the two up (0 to ``max_s``)."""
    n = min(len(t), len(pos), len(ctrl_vel))
    if n < 20:
        return None
    dv = [float("nan")] * n
    for k in range(1, n - 1):
        dt = t[k + 1] - t[k - 1]
        if dt > 0:
            dv[k] = (pos[k + 1] - pos[k - 1]) / dt
    dt = sorted(t[k + 1] - t[k] for k in range(n - 1))[(n - 1) // 2]
    if not dt > 0:                 # a time that couldn't be read is no time step (decision 606)
        return None
    # Its scale: the controller's speed units may not be the position's per second (RPM).
    scale = None
    num = den = 0.0
    for k in range(1, n - 1):
        a, b = ctrl_vel[k], dv[k]
        if a == a and b == b:
            num, den = num + a * b, den + b * b
    scale = num / den if den > 0 else 1.0
    best, best_err = 0.0, float("inf")
    # Fractional lags, a tenth of a sample apart: a robot loop's rows are 20 ms apart and a SPARK's
    # filter is often under that.
    steps = int(max_s / dt * 10) + 1
    for j in range(steps):
        lag = j / 10.0
        whole, frac = int(lag), lag - int(lag)
        err, used = 0.0, 0
        for k in range(2 + whole, n - 1):
            a = ctrl_vel[k]
            b0, b1 = dv[k - whole], dv[k - whole - 1]
            if a == a and b0 == b0 and b1 == b1:
                b = (1 - frac) * b0 + frac * b1
                err += (a - scale * b) ** 2
                used += 1
        if used > 10 and err / used < best_err:
            best, best_err = lag * dt, err / used
    return best


def speed_ratio(t, pos, speed, delay_s=0.0):
    """How many of the controller's speed units are one of its position units a second (60 for a
    SPARK reading RPM against rotations, 1 when the code set matching conversion factors): its speed
    reading against its position's slope, ``delay_s`` apart. None without enough motion."""
    n = min(len(t), len(pos), len(speed))
    if n < 20:
        return None
    dt = sorted(t[k + 1] - t[k] for k in range(n - 1))[(n - 1) // 2]
    lag = int(round((delay_s or 0.0) / dt)) if dt > 0 else 0
    dx = velocity_from_position(t[:n], pos[:n])
    top = max((abs(x) for x in dx if x == x), default=0.0)
    num = den = 0.0
    for k in range(lag + 1, n - 1):
        a, b = speed[k], dx[k - lag]
        if a == a and b == b and abs(b) > 0.1 * top:
            num += a * b
            den += b * b
    return num / den if den > 0 else None


# A SPARK's speed filter, as Chief Delphi measured it (the PSA "REV SPARK default velocity filtering
# is still really bad for flywheels", Feb-Mar 2026; REV doesn't document it). A quadrature encoder (a
# Vortex's own, on a SPARK Flex) takes a speed over a ``ms`` window every millisecond and averages
# ``depth`` of them, overlapping: a ms + depth window, half of it late (100 and 64, the device default
# in REV's parameter table and the PSA, are 82 ms; REVLib's API docs say 10 and 8). A NEO's hall
# sensors on a SPARK MAX took ``depth`` windows that don't overlap, "under the original parameter
# structure": ms x depth, half of it late (the defaults 32 and 8 are 128 ms). REVLib 2026.0.5's
# changelog changes neither; SPARK firmware past 24.x has no public notes. So these rules only say
# what to expect: every SPARK's own settings are read, and its delay measured, and the measurement
# is what the gains use. Its ranges are REV's.
FILTERS = {"SPARK Flex": {"ms": (1, 100), "depth": (1, 64), "name": "quadrature", "overlap": True},
           "SPARK MAX": {"ms": (8, 64), "depth": (1, 8), "name": "hall sensor (UVW)", "overlap": False}}
# What to try: about a 10 ms window, 5 ms late (Oblarg's advice there). A NEO's hall sensors count 42
# a turn, so its window stays at 16 ms (8 ms late) to keep the noise down.
FILTER_TRY = {"SPARK Flex": (10, 2), "SPARK MAX": (16, 1)}
FILTER_OK_S = 0.020


def filter_delay_s(controller, ms, depth):
    """How late a SPARK's speed reading is from its filter settings, seconds (see FILTERS); None unknown."""
    if not ms or not depth:
        return None
    spec = FILTERS.get(controller, FILTERS["SPARK MAX"])
    window = ms + depth if spec["overlap"] else ms * depth
    return window / 2 / 1000.0


def filter_suggestion(delay_s, controller, ms=None, depth=None, speed_loop=True):
    """Decision 78: the speed filter's measured delay, and a setting to try when it is long for a
    speed loop. A SPARK works its speed out over a window of positions and averages several windows:
    smooth, but late. SIMC's speed gains fall as the delay grows, so a flywheel or roller tuned
    behind a long filter answers slowly. A position loop on the SPARK never reads this filter.

    ``controller`` is "SPARK Flex" (its Vortex encoder is quadrature: 1-100 ms, depth 1-64) or
    "SPARK MAX" (a NEO's hall sensors: 8-64 ms, depth 1, 2, 4 or 8); ``ms`` and ``depth`` what it has
    now. Returns ``{"delay_ms", "expected_ms", "now", "suggest", "why"}``: ``expected_ms`` what its
    settings make it (:func:`filter_delay_s`), ``suggest`` None when it is short enough or doesn't
    matter, else ``{"ms", "depth", "expected_ms"}``. A shorter window is noisier (a NEO's 42 counts a
    turn most of all): the next measuring run reads the new delay."""
    expected = filter_delay_s(controller, ms, depth)
    out = {"delay_ms": None if delay_s is None else round(delay_s * 1000, 1),
           "expected_ms": None if expected is None else round(expected * 1000, 1),
           "now": {"ms": ms, "depth": depth} if ms else None, "suggest": None, "why": ""}
    if delay_s is None:
        out["why"] = "The run had no speed reading from the SPARK to time against its position."
        return out
    if not speed_loop:
        out["why"] = (f"Its speed reading is {U.duration(delay_s)} late; its position loop on the SPARK "
                      f"doesn't read it, so it doesn't matter here.")
        return out
    if delay_s <= FILTER_OK_S:
        out["why"] = f"Its speed reading is {U.duration(delay_s)} late: short enough for a speed loop."
        return out
    try_ms, try_depth = FILTER_TRY.get(controller, FILTER_TRY["SPARK MAX"])
    if ms and depth and ms <= try_ms and depth <= try_depth:
        out["why"] = (f"Its speed reading is {U.duration(delay_s)} late although its filter is already short "
                      f"({ms} ms, depth {depth}): the delay is elsewhere (the code's own filter, or the CAN status rate).")
        return out
    spec = FILTERS.get(controller, FILTERS["SPARK MAX"])
    after = filter_delay_s(controller, try_ms, try_depth)
    out["suggest"] = {"ms": try_ms, "depth": try_depth, "expected_ms": round(after * 1000, 1)}
    said = ""
    if ms and depth:
        said = f" (now {ms} ms, depth {depth}"
        said += f", which the filter's rule puts at {U.duration(expected)})" if expected else ")"
    out["why"] = (f"Its speed reading is {U.duration(delay_s)} late, and a speed loop can only be as quick as "
                  f"what it reads. Try the {spec['name']} filter at {try_ms} ms, depth {try_depth}{said}: about "
                  f"{U.duration(after)} late. Shorter is noisier, so measure again: the next run reads the new "
                  "delay, and its noise.")
    return out


def velocity_from_position(t, pos):
    """The speed from the position's differences (central): unfiltered, so kA isn't inflated."""
    n = len(pos)
    out = [float("nan")] * n
    for k in range(1, n - 1):
        dt = t[k + 1] - t[k - 1]
        if dt > 0:
            out[k] = (pos[k + 1] - pos[k - 1]) / dt
    if n > 1:
        out[0], out[-1] = out[1], out[-2]
    return out


# ---------------------------------------------------------------------------- feedback


def lqr_pd(kV, kA, qp, qv, r=7.0, dt=SPARK_DT, delay_s=0.0):
    """A position loop's Kp (volts per unit) and Kd (volts per unit/s), as WPILib SysId computes
    them: x = [position, velocity], A = [[0, 1], [0, -kV/kA]], B = [[0], [1/kA]], Bryson's weights
    Q = diag(1/qp^2, 1/qv^2), R = 1/r^2, discretized at ``dt``, the discrete Riccati equation solved,
    then K compensated for ``delay_s`` as WPILib's LinearQuadraticRegulator does."""
    a = [[0.0, 1.0], [0.0, -kV / kA]]
    b = [[0.0], [1.0 / kA]]
    ad, bd = discretize(a, b, dt)
    q = [[1.0 / qp ** 2, 0.0], [0.0, 1.0 / qv ** 2]]
    rr = 1.0 / r ** 2
    p = q
    for _ in range(200000):
        bt_p = _mm(_t(bd), p)
        s = rr + _mm(bt_p, bd)[0][0]
        k = _mscale(_mm(bt_p, ad), 1.0 / s)
        nxt = _madd(_madd(_mm(_mm(_t(ad), p), ad), _mm(_t(_mm(bt_p, ad)), k), -1.0), q)
        if max(abs(nxt[i][j] - p[i][j]) for i in range(2) for j in range(2)) <= 1e-12 * max(1.0, abs(p[0][0])):
            p = nxt
            break
        p = nxt
    bt_p = _mm(_t(bd), p)
    k = _mscale(_mm(bt_p, ad), 1.0 / (rr + _mm(bt_p, bd)[0][0]))
    if delay_s > 0:
        closed = _madd(ad, _mm(bd, k), -1.0)
        steps = delay_s / dt
        if abs(steps - round(steps)) < 1e-6:
            # A whole number of controller steps (the usual case): a plain matrix power, always real.
            power = _eye(2)
            for _ in range(int(round(steps))):
                power = _mm(power, closed)
        else:
            power = _fractional_power_2x2(closed, steps)
        k = _mm(k, power)
    return k[0][0], k[0][1]


def simc_pi(kV, kA, delay_s, tau_c=None):
    """A speed loop's Kp (volts per unit/s) and Ki (volts per unit), Skogestad's SIMC for a first
    order plant with delay: gain 1/kV, time constant kA/kV, delay theta; tau_c defaults to theta
    (his 'tight but robust' choice: gain margin about 3, phase margin 47 to 61 degrees), and the
    integral time is the shorter of tau and 4 (tau_c + theta), 8 theta at the default."""
    theta = max(delay_s, 0.0005)
    tc = theta if tau_c is None else tau_c
    tau = kA / kV
    kp = kA / (tc + theta)
    ti = min(tau, 4 * (tc + theta))
    return kp, kp / ti if ti > 0 else 0.0


# ---------------------------------------------------------------------------- MAXMotion


# One motor's winding resistance, 12 V over REV's published stall current (NEO 105 A, NEO 2.0 150 A,
# NEO Vortex 211 A, NEO 550 100 A), for what a current limit allows: the volts a limit lets on top of
# the back-EMF are the limit times this. REV's figures, not ReCalc's larger extrapolated ones
# (mechanics.MOTORS, which the physics starting gains use to match reca.lc): a lower stall current
# is a higher resistance, so a limit is never credited with more push than the motor's maker states
# (decision 304).
STALL_OHMS = {"NEO": 12 / 105, "NEO V1.1": 12 / 105, "NEO 2.0": 12 / 150, "NEO Vortex": 12 / 211,
              "Vortex": 12 / 211, "NEO 550": 12 / 100}


def maxmotion(model, volts, current_limit_a=None, motor="NEO", motors=1, move=None):
    """MAXMotion's limits from the model: ``{"cruise", "accel", "why"}`` in the mechanism's units.

    ``volts`` is what the battery holds under load (decision 77: measured on the robot, never an
    assumed 12 V); 80% of it is planned with, the rest left for feedback. The cruise speed is 80% of
    the fastest that leaves; the acceleration the least of what the voltage gives at cruise and what
    the current limit gives (the limit is each motor's, so the volts it allows are the limit times one
    motor's resistance however many share the load), less 20%. ``move`` (a
    typical move, in units) caps the cruise speed at what a triangle profile reaches over it."""
    kS, kV, kA, kG = model["kS"], model["kV"], model["kA"], abs(model.get("kG") or 0.0)
    v_ff = V_HEADROOM * volts
    v_top = max(0.0, (v_ff - kS - kG) / kV)
    cruise = 0.8 * v_top
    a_v = max(0.0, (v_ff - kS - kG - kV * cruise) / kA)
    why = [f"{V_HEADROOM:.0%} of {volts:.1f} V, the compensation voltage"]
    a_i = None
    if current_limit_a:
        ohms = STALL_OHMS.get(motor, 12 / 105)
        a_i = max(0.0, (current_limit_a * ohms - kS - kG) / kA)
        why.append(f"{current_limit_a:.0f} A limit")
    accel = 0.8 * min(a_v, a_i) if a_i is not None else 0.8 * a_v
    if move and accel > 0:
        tri = math.sqrt(abs(move) * accel)      # the peak speed a triangle profile reaches over the move
        if cruise > tri:
            cruise, _ = tri, why.append("capped by the move's length")
    return {"cruise": cruise, "accel": accel, "v_top": v_top, "why": "; ".join(why)}


# ---------------------------------------------------------------------------- prediction


def _profile(x0, x1, vmax, amax, dt):
    """A trapezoid move: [(position, speed, acceleration)] each ``dt``."""
    d, s = abs(x1 - x0), 1 if x1 >= x0 else -1
    if amax <= 0 or vmax <= 0:
        return [(x1, 0.0, 0.0)]
    ta = vmax / amax
    if amax * ta * ta > d:
        ta = math.sqrt(d / amax)
        vmax = amax * ta
    tc = (d - amax * ta * ta) / vmax if vmax else 0.0
    out, t, total = [], 0.0, 2 * ta + tc
    while t < total:
        if t < ta:
            p, v, a = 0.5 * amax * t * t, amax * t, amax
        elif t < ta + tc:
            p, v, a = 0.5 * amax * ta * ta + vmax * (t - ta), vmax, 0.0
        else:
            r = total - t
            p, v, a = d - 0.5 * amax * r * r, amax * r, -amax
        out.append((x0 + s * p, s * v, s * a))
        t += dt
    out.append((x1, 0.0, 0.0))
    return out


def predict(model, gains, kind, move, cruise, accel, volts=12.0, delay_s=0.0, hold_s=1.0, dt=SPARK_DT,
            angle_rad_per_unit=None, start=0.0, ff=("kS", "kV", "kA", "kG"), sp_period=None, step=False,
            current_limit_a=None, ohms=None):
    """The loop simulated: the model, a 1 ms controller seeing the mechanism ``delay_s`` late,
    output limited to ``volts``. Positional: a profiled move of ``move`` units then a hold; speed: a
    ramp to ``move`` units/s then a hold. ``gains``: Kp, Kd (positional) or Kp, Ki (speed), and the
    feedforward kS, kV, kA, kG in volts, of which only those in ``ff`` are applied (REV applies kV
    only where it has a target speed and kA only in MAXMotion; see MODE_FF for plain Position). ``sp_period``: how often the
    setpoint changes (a profile the roboRIO steps every 20 ms; None is every ``dt``). ``step``: a
    speed setpoint that jumps instead of ramping (match code sets a shooter's speed at once). A speed
    loop's integral counts only within ``gains["iZone"]`` of its setpoint, as REV's does.
    ``current_limit_a`` and ``ohms`` (one motor's winding, :data:`STALL_OHMS`): the SPARK's current
    limit caps the volts it can put on top of the motor's back-EMF (kV times the speed) at the limit
    times the resistance, so a hard push from rest is weaker than the battery alone allows (decision
    303). Returns
    overshoot (% of the move), error at the end (%), settling time (s, to 2% positional, 3% speed)
    and the peak volts."""
    kS, kV, kA, kG = model["kS"], model["kV"], model["kA"], model.get("kG") or 0.0
    positional = kind in ("ELEVATOR", "PIVOT")
    lag = max(0, int(round(delay_s / dt)))
    x, v = start, 0.0
    seen = [(x, v)] * (lag + 1)
    integ, peak_u = 0.0, 0.0
    if positional:
        ref = _profile(start, start + move, cruise, accel, dt)
    else:
        ramp = 1 if step else int(abs(move) / max(accel, 1e-9) / dt) + 1
        ref = [(0.0, move * min(1.0, k / ramp), (move / ramp / dt) if k < ramp else 0.0) for k in range(ramp + 1)]
    ref += [ref[-1][:1] + (ref[-1][1] if not positional else 0.0, 0.0)] * int(hold_s / dt)
    trace = []
    hold_every = max(1, int(round((sp_period or dt) / dt)))
    held = ref[0]
    for i, now in enumerate(ref):
        if i % hold_every == 0 or i >= len(ref) - int(hold_s / dt):
            held = now     # the setpoint as the SPARK has it: stepped when the roboRIO profiles it
        rp, rv, ra = held
        xs, vs = seen[0]
        grav = kG * math.cos((x - (model.get("offset_rad") or 0.0) / (angle_rad_per_unit or 1)) * (angle_rad_per_unit or 0)) \
            if kind == "PIVOT" and angle_rad_per_unit else (kG if kind == "ELEVATOR" else 0.0)
        ffv = (kS * (1 if rv > 0 else -1 if rv < 0 else 0) if "kS" in ff else 0.0) + (kV * rv if "kV" in ff else 0.0) \
            + (kA * ra if "kA" in ff else 0.0) + (grav if "kG" in ff else 0.0)
        if positional:
            u = ffv + gains.get("kP", 0) * (rp - xs) + gains.get("kD", 0) * (rv - vs)
        else:
            e = rv - vs
            izone = gains.get("iZone") or 0.0
            integ = 0.0 if izone and abs(e) > izone else integ + e * dt   # REV resets it outside its zone
            u = ffv + gains.get("kP", 0) * e + gains.get("kI", 0) * integ
        if current_limit_a and ohms:
            bemf, span = kV * v, current_limit_a * ohms
            u = max(bemf - span, min(bemf + span, u))
        u = max(-volts, min(volts, u))
        peak_u = max(peak_u, abs(u))
        fric = kS * (1 if v > 1e-9 else -1 if v < -1e-9 else 0)
        acc = (u - fric - kV * v - grav) / kA
        if abs(v) < 1e-9 and abs(u - grav) <= kS:
            acc = 0.0
        v += acc * dt
        x += v * dt
        seen = seen[1:] + [(x, v)]
        trace.append(x if positional else v)
    goal = (start + move) if positional else move
    step = abs(move) or 1.0
    arrive = len(ref) - int(hold_s / dt) - 1
    hold = trace[arrive:]
    tail = hold[-max(1, len(hold) // 4):]
    final = sum(tail) / len(tail)
    sign = 1 if move >= 0 else -1
    over = max(0.0, max((y - final) * sign for y in hold)) / step * 100
    err = (final - goal) / step * 100
    band = (0.02 if positional else 0.03) * step
    settle = next((j * dt for j in range(len(hold)) if all(abs(y - goal) <= band for y in hold[j:])), None)
    return {"overshoot_pct": over, "error_pct": err, "settle_s": settle, "peak_volts": peak_u}


# ---------------------------------------------------------------------------- the whole computation


POSITION_DELAY_S = 0.002   # a SPARK's onboard position loop: the encoder read and one loop, about 2 ms
SPEED_DELAY_MIN_S = 0.005  # no SPARK speed reading is quicker than this: a speed loop never assumes less


# The feedforward the tool sets, and predicts, in each closed-loop mode, and how often the setpoint
# moves: a profile on the roboRIO steps each 20 ms loop, MAXMotion position's every 10 ms (REV: "MAXMotion
# updates its motion profile every 10ms and the underlying PID controller every 1ms"). REV applies
# kS in plain Position too, with no target speed to point it: reportedly by the error's sign, which
# dithers near the target (CTRE warns the same of its UseClosedLoopSign). Best practice (WPILib,
# CTRE, REV's examples) signs kS by a profile's speed: MAXMotion, or a roboRIO profile's feedforward.
# So the tool sets the SPARK's kS to 0 in plain Position (decision 79; systems.MODE_ZERO).
MODE_FF = {"Position": ("kG",), "MAXMotionPosition": ("kS", "kV", "kA", "kG"),
           "Velocity": ("kS", "kV"), "MAXMotionVelocity": ("kS", "kV", "kA")}
# Position and Velocity: the roboRIO's 20 ms loop sends each setpoint (not a SPARK figure).
# MAXMotionVelocity: REV publishes no period for it (its docs, REVLib 2026.0.5's sources and the
# 25.0-26.1 firmware notes were read, 2026-10-30); assumed to step like MAXMotion position. The
# MAXMotionSetpointVelocity status signal (REVLib 2026.0.0), logged fast, would measure it.
MODE_SP_PERIOD = {"Position": 0.02, "Velocity": 0.02, "MAXMotionPosition": 0.01, "MAXMotionVelocity": 0.01}


IZONE_FRACTION = 0.1   # a speed loop's integral counts within this fraction of its speed
COUNT_KICK = 0.25      # kD held so one encoder count's change kicks the output at most this (duty, 3 V of 12)
STEP_OVERSHOOT = 15.0  # a speed loop softened until a jump to its speed overshoots no more than this, %


def compute(model, kind, volts, delay_s, move, current_limit_a=None, motor="NEO", motors=1, aggressiveness=1.0,
            angle_rad_per_unit=None, position_delay_s=POSITION_DELAY_S, control=None, period=SPARK_DT, use_kd=True,
            profile=None, kd_max=None, integral=True, pd=None):
    """Gains and limits for an identified mechanism, in its own units and volts: positional loops by
    LQR (the position error worth 7 V is 2% of the move, divided by ``aggressiveness``), speed loops
    by SIMC (tau_c = the delay, divided by ``aggressiveness``). ``aggressiveness`` is the one setting
    the check runs trim, within half and double.

    ``delay_s`` is the speed reading's measured delay: it is what a speed loop sees. A position loop
    on the SPARK reads its encoder every millisecond, so it sees only ``position_delay_s``; the
    speed filter's delay never reaches it (its D term uses the position's own differences).

    ``control`` is the SPARK mode the code runs it in ("Position", "MAXMotionPosition", "Velocity",
    ...): the prediction applies only that mode's feedforward and setpoint rate (None: all of it,
    every millisecond).

    ``period`` is how often the controller runs: a SPARK every millisecond, REVLib's simulated SPARK
    once a 20 ms robot loop (its loop then sees the mechanism a whole period late, and REV's per-step
    kD and kI scale with it, see :func:`spark_gains`). ``use_kd`` False leaves kD at zero (REVLib's
    simulated SPARK applies any kD far harder than a real one): kP alone, softened the same way.

    A speed loop gets an iZone (its integral counts within a tenth of its speed, so it can't wind up
    over a whole spin-up) and is softened until a jump straight to its speed, as match code sets a
    shooter's, overshoots no more than STEP_OVERSHOOT. ``integral`` False: a speed loop on kP alone
    (kI and its iZone 0; decision 302). Good feedforward leaves a speed loop little steady error to
    remove, and the integral is what winds up and overshoots, so a flywheel or roller tries P first.

    Every prediction honors the current limit (``current_limit_a``, one ``motor``'s resistance).

    ``profile`` ``{"cruise", "accel"}``: the speed and acceleration the check runs move at (the step
    test profiles on the roboRIO), so what is predicted is what is measured. MAXMotion follows the
    slower of that and its own.

    ``kd_max`` (volts per unit a second): the most kD may be. A SPARK's D term acts on the change of
    the error each millisecond, so each encoder count is a kick; a kD past this makes a 1 ms pulse
    of more than COUNT_KICK at every count, heard as a buzz. Held there, kP is softened to suit.

    ``pd`` ``{"kP", "kD"}`` (volts per unit, volts per unit a second; decision 412): a position loop's
    gains chosen another way (a wanted second-order answer) in place of the LQR's. kD is still held to
    ``kd_max`` and left out without ``use_kd``, and the prediction is the same simulation."""
    positional = kind in ("ELEVATOR", "PIVOT")
    mm = maxmotion(model, volts, current_limit_a, motor, motors, move if positional else None)
    gains = {"kS": model["kS"], "kV": model["kV"], "kA": model["kA"]}
    if kind == "ELEVATOR":
        gains["kG"] = model["kG"]
    elif kind == "PIVOT":
        gains["kCos"] = model["kG"]
    ff = MODE_FF.get(control, ("kS", "kV", "kA", "kG"))
    sp_period = MODE_SP_PERIOD.get(control)
    pdelay = max(position_delay_s, period)
    # The profile the prediction moves on: the check's own, or MAXMotion's (the slower, in MAXMotion).
    cruise, accel = mm["cruise"] or abs(move), mm["accel"] or abs(move)
    if profile and profile.get("cruise") and profile.get("accel"):
        mmode = (control or "").startswith("MAXMotion")
        cruise = min(cruise, profile["cruise"]) if mmode else profile["cruise"]
        accel = min(accel, profile["accel"]) if mmode else profile["accel"]
    softened = 1.0
    ohms = STALL_OHMS.get(motor, 12 / 105)
    lim = dict(current_limit_a=current_limit_a, ohms=ohms)
    if positional and pd:
        kd = max(0.0, float(pd.get("kD") or 0.0)) if use_kd else 0.0
        capped = kd_max is not None and kd > kd_max
        gains = dict(gains, kP=max(0.0, float(pd["kP"])), kD=min(kd, kd_max) if capped else kd, kI=0.0, kd_capped=capped)
    elif positional:
        # The LQR, then its own check: the model run with the delay and the controller's period. An
        # aggressive regulator compensated for a delay longer than its step can come out wrong (kP
        # below zero, ringing); softened a step at a time (the position error worth 7 V allowed half
        # again as large) until the check settles with little overshoot. On a real SPARK (1 ms, 2 ms
        # late) the first one always does.
        qp0 = max(1e-9, 0.02 * abs(move)) / aggressiveness
        qv = max(1e-9, 0.25 * (mm["cruise"] or 1.0))
        chosen = None
        kd_capped = False
        for n in range(14):
            scale = 1.5 ** n
            kp, kd = lqr_pd(model["kV"], model["kA"], qp0 * scale, qv * scale, r=7.0, dt=period,
                            delay_s=round(pdelay / period) * period)
            if not use_kd:
                kd = 0.0
            if kd_max is not None and kd > kd_max:
                kd = kd_max
                kd_capped = True
            if not (kp > 0 and kd >= 0):
                continue
            trial = dict(gains, kP=kp, kD=kd, kI=0.0)
            p = predict(model, trial, kind, move, cruise, accel, volts=volts,
                        delay_s=pdelay, dt=period, angle_rad_per_unit=angle_rad_per_unit, ff=ff, sp_period=sp_period,
                        **lim)
            chosen = (trial, scale)
            if p["settle_s"] is not None and p["overshoot_pct"] <= 5.0:
                break
        if chosen is None:
            kp, kd = lqr_pd(model["kV"], model["kA"], qp0 * 1.5 ** 13, qv * 1.5 ** 13, r=7.0, dt=period)
            kd = min(max(kd, 0.0), kd_max) if kd_max is not None else max(kd, 0.0)
            chosen = (dict(gains, kP=max(kp, 0.0), kD=kd, kI=0.0), 1.5 ** 13)
        gains, softened = chosen
        gains["kd_capped"] = kd_capped
    else:
        theta = max(delay_s or 0.0, SPEED_DELAY_MIN_S) + (period / 2 if period > SPARK_DT else 0.0)
        kp, ki = simc_pi(model["kV"], model["kA"], theta, tau_c=theta / aggressiveness)
        gains.update(kP=kp, kI=ki, kD=0.0, iZone=IZONE_FRACTION * abs(move))
        if not integral:
            gains.update(kI=0.0, iZone=0.0)
        sdelay = max(delay_s or 0.0, SPEED_DELAY_MIN_S)
        for n in range(10):
            jump = predict(model, gains, kind, move, cruise, accel, volts=volts, delay_s=sdelay, dt=period,
                           ff=ff, sp_period=sp_period, step=True, **lim)
            if jump["overshoot_pct"] <= STEP_OVERSHOOT:
                break
            gains.update(kP=gains["kP"] / 1.5, kI=gains["kI"] / 1.5)
            softened *= 1.5
    pred = predict(model, gains, kind, move, cruise, accel, volts=volts,
                   delay_s=pdelay if positional else max(delay_s or 0.0, SPEED_DELAY_MIN_S),
                   dt=period, angle_rad_per_unit=angle_rad_per_unit, ff=ff, sp_period=sp_period, **lim)
    return {"gains": gains, "maxmotion": mm, "predicted": pred, "aggressiveness": aggressiveness, "softened": softened,
            "integral": None if positional else bool(integral)}


def spark_gains(gains, mm, volts_comp, ratio_p=1.0, ratio_v=1.0, positional=True, period=SPARK_DT):
    """The gains in a SPARK's units, with voltage compensation at ``volts_comp``: kP, kI, kD in duty
    per its own position (or speed) unit, kD per unit change per millisecond and kI per unit
    accumulated each millisecond (REV's units); kS, kG, kCos in volts; kV, kA in volts per its speed
    unit. ``ratio_p`` / ``ratio_v``: the SPARK's position / speed units per the mechanism's (read
    from the identification run, so whatever conversion factors the code set are honored). MAXMotion's
    cruise and acceleration come back in the SPARK's speed units (and per second)."""
    rv = ratio_p if positional else ratio_v
    gains = {k: v for k, v in gains.items() if k != "kd_capped"}
    out = {"kP": gains["kP"] / (volts_comp * rv),
           "kI": gains.get("kI", 0.0) * period / (volts_comp * rv),
           "kD": gains.get("kD", 0.0) / (volts_comp * period * rv),
           "kS": gains["kS"], "kV": gains["kV"] / ratio_v, "kA": gains["kA"] / ratio_v}
    for k in ("kG", "kCos"):
        if k in gains:
            out[k] = gains[k]
    if "iZone" in gains:
        out["iZone"] = gains["iZone"] * rv   # in the loop's own units, as its error is
    if mm:
        out["mmCruise"] = mm["cruise"] * ratio_v
        out["mmAccel"] = mm["accel"] * ratio_v
    return out


def compensation_volts(loaded_min_volts):
    """The voltage to compensate to (decision 77): what the battery held at the hardest pull of the
    identification, less a margin, rounded down to a half volt; never above 12 or below 9."""
    if not loaded_min_volts or loaded_min_volts != loaded_min_volts:
        return 11.0
    return max(9.0, min(12.0, math.floor((loaded_min_volts - 0.3) * 2) / 2))
