"""Second-order response (decision 412): read how a position loop answers a step, choose the answer
you want, and get the gains that give it.

A motor moving a mass under a position loop behaves like a weight on a spring with a damper, and two
numbers say how it answers a step. The natural frequency is how fast it is. The damping ratio is how
soon its swinging dies: under 1 it goes past the target and comes back, 1 is the fastest answer that
never goes past, over 1 it creeps in. Everything a person sees in a step (rise, overshoot, settling)
follows from those two, plus the dead time before anything moves.

Three things live here, all plain math with no robot attached:

* :func:`fit` reads a recorded step and names its natural frequency, damping ratio and dead time,
  with a score for how well that description fits. It works on any position step: a swerve pod's
  steering, an arm, a lift. :func:`fit_tracking` does the same for a move that followed a motion
  profile, where the target moves instead of jumping.
* :func:`pd_for` and :func:`wants` go the other way for a mechanism whose model is known
  (``volts = kV * speed + kA * acceleration``, the feedforward holding gravity and friction): from
  "settle in this long with at most this much overshoot" to kP and kD. :func:`pi_for` does the same
  for a speed loop.
* :func:`margins` and :func:`fastest` say how much dead time the loop can take, and the quickest
  well-damped answer a given dead time allows. Dead time, not gain, is what limits a real loop.

Units: the gains are in the model's units (volts per unit of error, volts per unit a second). Turning
them into a SPARK's own numbers is :func:`modeltune.spark_gains`'s job.
"""

import math

from .optimize import _nelder_mead

BAND = 0.02             # "settled" means within 2% of the move, the usual convention
ZETA_DEFAULT = 0.7      # a few percent of overshoot: close to the quickest settling
PHASE_MARGIN_DEG = 45.0  # under this a loop rings and small changes in the mechanism upset it
MIN_POINTS = 12
ZETA_RANGE = (0.03, 6.0)
WN_RANGE = (0.2, 600.0)  # rad/s


# ---------------------------------------------------------------------------- the shape of a step

def overshoot_of(zeta):
    """Percent a second-order answer goes past its target."""
    if zeta >= 1.0:
        return 0.0
    if zeta <= 0.0:
        return 100.0
    return 100.0 * math.exp(-math.pi * zeta / math.sqrt(1.0 - zeta * zeta))


def zeta_for_overshoot(pct):
    """The damping ratio that goes past by ``pct`` percent (0 or less: 1.0, no overshoot at all)."""
    if pct is None or pct <= 0.0:
        return 1.0
    ln = math.log(min(pct, 99.9) / 100.0)
    return -ln / math.sqrt(math.pi ** 2 + ln * ln)


def step(zeta, wn, t, delay=0.0):
    """Where a unit step has got to at time ``t``: 0 before the dead time, heading for 1."""
    t -= delay
    if t <= 0.0:
        return 0.0
    if abs(zeta - 1.0) < 1e-6:
        return 1.0 - math.exp(-wn * t) * (1.0 + wn * t)
    if zeta < 1.0:
        wd = wn * math.sqrt(1.0 - zeta * zeta)
        return 1.0 - math.exp(-zeta * wn * t) * (math.cos(wd * t) + zeta * wn / wd * math.sin(wd * t))
    root = math.sqrt(zeta * zeta - 1.0)
    slow, fast = wn * (zeta - root), wn * (zeta + root)   # its two decay rates
    return 1.0 - (fast * math.exp(-slow * t) - slow * math.exp(-fast * t)) / (fast - slow)


def curve(zeta, wn, delay=0.0, t_end=None, n=200):
    """``[(t, value)]`` of a unit step, for drawing over a recorded one."""
    t_end = t_end or delay + _horizon(zeta, wn)
    return [(t_end * i / (n - 1), step(zeta, wn, t_end * i / (n - 1), delay)) for i in range(n)]


def _horizon(zeta, wn):
    """Long enough for the answer to have settled: several of its slowest time constants."""
    slowest = zeta * wn if zeta < 1.0 else wn * (zeta - math.sqrt(max(0.0, zeta * zeta - 1.0)))
    return 10.0 / max(slowest, 1e-9)


def times(zeta, wn, band=BAND, delay=0.0, n=4000):
    """What a person reads off the step: ``rise_s`` (10% to 90%), ``peak_s``, ``settle_s`` (after
    which it stays within ``band``), ``overshoot_pct``. Times count from the step, dead time included."""
    t_end = _horizon(zeta, wn)
    t10 = t90 = peak_t = None
    peak, last_out = 0.0, 0.0
    for i in range(1, n + 1):
        t = t_end * i / n
        y = step(zeta, wn, t)
        if t10 is None and y >= 0.1:
            t10 = t
        if t90 is None and y >= 0.9:
            t90 = t
        if y > peak:
            peak, peak_t = y, t
        if abs(y - 1.0) > band:
            last_out = t
    return {"rise_s": (t90 - t10) if t10 is not None and t90 is not None else None,
            "peak_s": (peak_t + delay) if peak > 1.0 + 1e-9 else None,
            "settle_s": last_out + delay, "overshoot_pct": overshoot_of(zeta)}


def kind_of(zeta):
    """The word for a damping ratio."""
    return "underdamped" if zeta < 0.95 else "critically damped" if zeta <= 1.05 else "overdamped"


# ---------------------------------------------------------------------------- reading a recorded step

def _median(xs):
    s = sorted(xs)
    return s[len(s) // 2] if len(s) % 2 else 0.5 * (s[len(s) // 2 - 1] + s[len(s) // 2])


def fit(t, y, target, start=None, max_points=160):
    """One recorded step described as a second-order answer.

    ``t`` and ``y``: the samples from the moment the target jumped. ``target``: where it was sent.
    ``start``: where it was (default: the first sample). Returns None when there is too little to
    read (few samples, or it hardly moved); else ``wn`` (rad/s), ``hz``, ``zeta``, ``delay_s``,
    ``gain`` (the share of the move it ended on: 1.0 reaches the target), ``r2`` (1.0 is a perfect
    description), ``kind``, and what that answer's rise, settle and overshoot are."""
    pairs = [(a, b) for a, b in zip(t, y) if a is not None and b is not None
             and math.isfinite(a) and math.isfinite(b)]
    if len(pairs) < MIN_POINTS:
        return None
    y0 = pairs[0][1] if start is None else start
    span = target - y0
    if abs(span) < 1e-9:
        return None
    t0 = pairs[0][0]
    ts = [a - t0 for a, _ in pairs]
    us = [(b - y0) / span for _, b in pairs]
    tail = us[-max(3, len(us) * 15 // 100):]
    gain = _median(tail)
    if abs(gain) < 0.2:
        return None   # it never really went: nothing second-order to describe
    if len(ts) > max_points:   # evenly thinned: the fit needs the shape, not every sample
        keep = [round(i * (len(ts) - 1) / (max_points - 1)) for i in range(max_points)]
        ts, us = [ts[i] for i in keep], [us[i] for i in keep]
    t_end = ts[-1]
    if t_end <= 0:
        return None
    mean_u = sum(us) / len(us)
    sst = sum((u - mean_u) ** 2 for u in us) or 1e-12

    def sse(x):
        wn, zeta, delay = math.exp(x[0]), math.exp(x[1]), x[2]
        penalty = 0.0   # soft walls: the search may look past a bound but pays for it
        if not WN_RANGE[0] <= wn <= WN_RANGE[1]:
            penalty += 1e3 * (math.log(wn / min(max(wn, WN_RANGE[0]), WN_RANGE[1]))) ** 2
            wn = min(max(wn, WN_RANGE[0]), WN_RANGE[1])
        if not ZETA_RANGE[0] <= zeta <= ZETA_RANGE[1]:
            penalty += 1e3 * (math.log(zeta / min(max(zeta, ZETA_RANGE[0]), ZETA_RANGE[1]))) ** 2
            zeta = min(max(zeta, ZETA_RANGE[0]), ZETA_RANGE[1])
        if delay < 0 or delay > 0.5 * t_end:
            penalty += 1e3 * (min(delay, 0.0) ** 2 + max(0.0, delay - 0.5 * t_end) ** 2) / (t_end ** 2)
            delay = min(max(delay, 0.0), 0.5 * t_end)
        return sum((u - gain * step(zeta, wn, a, delay)) ** 2 for a, u in zip(ts, us)) + penalty * sst

    # Where to start looking: its dead time, then either its peak (it swung) or its half-way time.
    d0 = next((a for a, u in zip(ts, us) if u > 0.05 * gain), 0.0) if gain > 0 else 0.0
    d0 = min(d0, 0.4 * t_end)
    peak = max(us) / gain if gain > 0 else 1.0
    starts = []
    if peak > 1.03:
        z0 = zeta_for_overshoot(100.0 * (peak - 1.0))
        tp = ts[max(range(len(us)), key=lambda i: us[i])]
        w0 = math.pi / max(tp - d0, 1e-3) / math.sqrt(1.0 - z0 * z0)
        starts.append((w0, z0, d0))
    half = next((a for a, u in zip(ts, us) if u >= 0.5 * gain), 0.5 * t_end)
    w1 = 1.678 / max(half - d0, 1e-3)   # a critically damped answer is half-way at wn*t = 1.678
    starts += [(w1, 1.0, d0), (w1 * 1.6, 2.0, d0), (w1 * 0.8, 0.6, 0.5 * d0), (w1, 1.0, 0.0)]
    best = None
    for w0, z0, dd in starts:
        x, v = _nelder_mead(sse, [math.log(min(max(w0, WN_RANGE[0]), WN_RANGE[1])), math.log(z0), dd], 0.25, 220)
        if best is None or v < best[1]:
            best = (x, v)
    x, v = _nelder_mead(sse, best[0], 0.05, 160)   # one closer look around the winner
    if v > best[1]:
        x, v = best
    wn = min(max(math.exp(x[0]), WN_RANGE[0]), WN_RANGE[1])
    zeta = min(max(math.exp(x[1]), ZETA_RANGE[0]), ZETA_RANGE[1])
    delay = min(max(x[2], 0.0), 0.5 * t_end)
    shape = times(zeta, wn, delay=delay)
    return {"wn": wn, "hz": wn / (2.0 * math.pi), "zeta": zeta, "delay_s": delay, "gain": gain,
            "r2": 1.0 - v / sst, "kind": kind_of(zeta), "rise_s": shape["rise_s"],
            "settle_s": shape["settle_s"], "overshoot_pct": shape["overshoot_pct"]}


def _advance(wn, zeta, dt):
    """A second-order answer carried forward ``dt`` with its target held: the four numbers ``a`` with
    ``y, v -> u + a0 (y - u) + a1 v,  a2 (y - u) + a3 v``. Exact for any ``dt``, however stiff."""
    s = zeta * wn
    if abs(zeta - 1.0) < 1e-6:
        e = math.exp(-wn * dt)
        return e * (1.0 + wn * dt), e * dt, -e * wn * wn * dt, e * (1.0 - wn * dt)
    if zeta < 1.0:
        wd = wn * math.sqrt(1.0 - zeta * zeta)
        e, c, sn = math.exp(-s * dt), math.cos(wd * dt), math.sin(wd * dt)
        return e * (c + s / wd * sn), e * sn / wd, -e * wn * wn / wd * sn, e * (c - s / wd * sn)
    root = wn * math.sqrt(zeta * zeta - 1.0)
    p, q = -s + root, -s - root     # its two decay rates, the slow one first
    ep, eq = math.exp(p * dt), math.exp(q * dt)
    return (p * eq - q * ep) / (p - q), (ep - eq) / (p - q), p * q * (eq - ep) / (p - q), (p * ep - q * eq) / (p - q)


def follow(zeta, wn, t, sp, delay=0.0, start=None, gain=1.0, lead=0.0):
    """Where a second-order answer is at each time in ``t`` while its target moves as ``sp`` did (a
    motion profile): from rest at ``start`` (default the first target), following ``gain`` of the
    target's travel, ``delay`` late. ``t`` evenly spaced.

    ``lead`` (seconds) is ``kD / kP`` of a loop whose D term works on the error's rate, as a SPARK's
    does: the target's own speed then feeds forward through kD, so the loop answers a moving target
    that much sooner than its damping alone says (the same poles, with a zero). 0 is the plain answer."""
    n = len(t)
    if n == 0:
        return []
    dt = (t[-1] - t[0]) / (n - 1) if n > 1 else 0.0
    a0, a1, a2, a3 = _advance(wn, zeta, dt) if dt > 0 else (1.0, 0.0, 0.0, 1.0)
    y0 = sp[0] if start is None else start
    late = delay / dt if dt > 0 else 0.0
    y, v, out = y0, 0.0, [y0]
    for k in range(1, n):
        # The target over this step: what it was ``delay`` ago, at the step's middle.
        at = min(max(k - 0.5 - late, 0.0), n - 1.0)
        i = min(int(at), n - 2)
        u = y0 + gain * (sp[i] + (sp[i + 1] - sp[i]) * (at - i) - sp[0])
        y, v = u + a0 * (y - u) + a1 * v, a2 * (y - u) + a3 * v
        out.append(y + lead * v)
    return out


def fit_tracking(t, y, sp, max_points=240, lead=0.0):
    """A recorded move that followed a moving target (a motion profile), described as a second-order
    answer to that target. :func:`fit` reads a jump; this reads any move.

    ``t``, ``y``, ``sp``: the samples, the target moving and then holding. ``lead``: the loop's
    ``kD / kP`` in seconds when its D term works on the error's rate (see :func:`follow`). Returns None
    with too little to read; else what :func:`fit` returns, plus ``lag_s`` (how far behind the target
    it runs while the target moves steadily: ``2 * zeta / wn`` less the lead, plus the dead time) and
    ``zeta_known``: False when the move was too gentle to tell the damping from the speed (a slow
    profile never makes a loop swing, so only the lag is certain; a quicker move, or a jump, tells
    them apart)."""
    lead = max(0.0, float(lead or 0.0))
    rows = [(a, b, c) for a, b, c in zip(t, y, sp) if all(x is not None and math.isfinite(x) for x in (a, b, c))]
    if len(rows) < MIN_POINTS:
        return None
    t0, t1 = rows[0][0], rows[-1][0]
    travel = max(r[2] for r in rows) - min(r[2] for r in rows)
    if t1 <= t0 or travel < 1e-9:
        return None
    n = min(max_points, len(rows))
    dt = (t1 - t0) / (n - 1)

    def even(col):   # onto an even clock: the fit steps the answer forward a fixed time at a go
        out, k = [], 0
        for i in range(n):
            x = t0 + dt * i
            while k + 1 < len(rows) - 1 and rows[k + 1][0] <= x:
                k += 1
            (xa, va), (xb, vb) = (rows[k][0], rows[k][col]), (rows[k + 1][0], rows[k + 1][col])
            out.append(va if xb <= xa else va + (vb - va) * min(max((x - xa) / (xb - xa), 0.0), 1.0))
        return out
    ts, ys, us = [dt * i for i in range(n)], even(1), even(2)
    tail = max(3, n * 15 // 100)
    went = us[-1] - us[0]
    gain = (_median(ys[-tail:]) - ys[0]) / went if abs(went) > 0.2 * travel else 1.0
    if abs(gain) < 0.2:
        return None
    mean_y = sum(ys) / n
    sst = sum((b - mean_y) ** 2 for b in ys) or 1e-12
    t_end = ts[-1]

    def sse(x):
        wn, zeta, delay = math.exp(x[0]), math.exp(x[1]), x[2]
        penalty = 0.0
        if not WN_RANGE[0] <= wn <= WN_RANGE[1]:
            penalty += 1e3 * (math.log(wn / min(max(wn, WN_RANGE[0]), WN_RANGE[1]))) ** 2
            wn = min(max(wn, WN_RANGE[0]), WN_RANGE[1])
        if not ZETA_RANGE[0] <= zeta <= ZETA_RANGE[1]:
            penalty += 1e3 * (math.log(zeta / min(max(zeta, ZETA_RANGE[0]), ZETA_RANGE[1]))) ** 2
            zeta = min(max(zeta, ZETA_RANGE[0]), ZETA_RANGE[1])
        if delay < 0 or delay > 0.25 * t_end:
            penalty += 1e3 * (min(delay, 0.0) ** 2 + max(0.0, delay - 0.25 * t_end) ** 2) / (t_end ** 2)
            delay = min(max(delay, 0.0), 0.25 * t_end)
        got = follow(zeta, wn, ts, us, delay, ys[0], gain, lead)
        return sum((a - b) ** 2 for a, b in zip(got, ys)) + penalty * sst

    # Where to start looking: how far behind the target it ran while the target moved, which a
    # second-order answer makes 2 * zeta / wn, less the lead.
    moving = [i for i in range(1, n) if abs(us[i] - us[i - 1]) > 0.2 * travel / n]
    behind = [abs(us[i] - ys[i]) / (abs(us[i] - us[i - 1]) / dt) for i in moving]
    lag = min(max(_median(behind) if behind else dt, 0.25 * dt), 0.5 * t_end)
    best = None
    for z0, share in ((0.7, 1.0), (1.0, 1.0), (0.4, 1.0), (1.5, 1.0), (0.7, 0.5)):
        w0 = min(max(2.0 * z0 / (lag * share + lead), WN_RANGE[0]), WN_RANGE[1])
        x, v = _nelder_mead(sse, [math.log(w0), math.log(z0), lag * (1.0 - share)], 0.25, 160)
        if best is None or v < best[1]:
            best = (x, v)
    x, v = _nelder_mead(sse, best[0], 0.05, 120)
    if v > best[1]:
        x, v = best
    wn = min(max(math.exp(x[0]), WN_RANGE[0]), WN_RANGE[1])
    zeta = min(max(math.exp(x[1]), ZETA_RANGE[0]), ZETA_RANGE[1])
    delay = min(max(x[2], 0.0), 0.25 * t_end)
    # Was the damping really seen? The same lag with twice and with half the damping (and the speed
    # to match): a move that tells them apart fits clearly worse there.
    floor = max(v, 1e-4 * sst)
    other = min(sse([math.log(wn * k), math.log(min(max(zeta * k, ZETA_RANGE[0]), ZETA_RANGE[1])), delay]) for k in (2.0, 0.5))
    shape = times(zeta, wn, delay=delay)
    return {"wn": wn, "hz": wn / (2.0 * math.pi), "zeta": zeta, "delay_s": delay, "gain": gain,
            "r2": 1.0 - v / sst, "kind": kind_of(zeta), "rise_s": shape["rise_s"],
            "settle_s": shape["settle_s"], "overshoot_pct": shape["overshoot_pct"],
            "lag_s": 2.0 * zeta / wn - lead + delay, "lead_s": lead, "zeta_known": other > 1.5 * floor}


def typical(fits):
    """Several steps' fits as one: the median of each number, and how far apart they were."""
    fits = [f for f in fits if f]
    if not fits:
        return None
    out = {k: _median([f[k] for f in fits]) for k in ("wn", "hz", "zeta", "delay_s", "gain", "r2")}
    out["steps"] = len(fits)
    out["zeta_spread"] = max(f["zeta"] for f in fits) - min(f["zeta"] for f in fits)
    out["wn_spread"] = (max(f["wn"] for f in fits) - min(f["wn"] for f in fits)) / out["wn"] if out["wn"] else 0.0
    out["kind"] = kind_of(out["zeta"])
    out["overshoot_pct"] = overshoot_of(out["zeta"])
    if any("lag_s" in f for f in fits):
        out["lag_s"] = _median([f["lag_s"] for f in fits if "lag_s" in f])
        out["zeta_known"] = sum(1 for f in fits if f.get("zeta_known")) * 2 > len(fits)
    return out


# ---------------------------------------------------------------------------- from a wanted answer to gains

def response_of(kV, kA, kP, kD=0.0):
    """How a PD position loop answers on a mechanism that takes ``kV`` volts per unit a second and
    ``kA`` volts per unit a second squared: ``(wn, zeta)``. The motor's own back-EMF (kV) damps it
    just as kD does, which is why a well-geared mechanism can need no kD at all."""
    if kA <= 0 or kP <= 0:
        return None
    return math.sqrt(kP / kA), (kV + kD) / (2.0 * math.sqrt(kP * kA))


def pd_for(kV, kA, wn, zeta):
    """kP and kD that give a position loop this natural frequency and damping. When the motor's own
    damping is already more than asked, kD is 0 and ``zeta`` says what it will really be."""
    kP = kA * wn * wn
    kD = 2.0 * zeta * wn * kA - kV
    out = {"kP": kP, "kD": max(0.0, kD), "wn": wn, "zeta": zeta, "note": None}
    if kD < 0:
        out["zeta"] = kV / (2.0 * math.sqrt(kP * kA))
        out["note"] = ("The motor's own back-EMF already damps this more than asked: kD stays 0 and the damping "
                       f"ratio comes out {out['zeta']:.2f}. A faster answer (more kP) brings it down.")
    return out


def pi_for(kV, kA, wn, zeta):
    """kP and kI that give a SPEED loop this answer (its integral makes it second-order)."""
    kI = kA * wn * wn
    kP = 2.0 * zeta * wn * kA - kV
    out = {"kP": max(0.0, kP), "kI": kI, "wn": wn, "zeta": zeta, "note": None}
    if kP < 0:
        out["zeta"] = kV / (2.0 * math.sqrt(kI * kA))
        out["note"] = f"The motor's own damping is already more than asked: kP stays 0, damping ratio {out['zeta']:.2f}."
    return out


def wants(settle_s, overshoot_pct=None, band=BAND, delay=0.0):
    """The damping ratio and natural frequency that settle within ``settle_s`` of the step with at
    most ``overshoot_pct`` (None: the default damping). None when the dead time alone uses it up."""
    zeta = ZETA_DEFAULT if overshoot_pct is None else zeta_for_overshoot(overshoot_pct)
    left = settle_s - delay
    if left <= 0:
        return None
    unit = times(zeta, 1.0, band)["settle_s"]   # settling scales exactly with 1 / wn
    return {"zeta": zeta, "wn": unit / left}


# ---------------------------------------------------------------------------- how much dead time it can take

def _loop(kV, kA, kP, kD, delay, w):
    """The open loop at frequency ``w``: ``(size, phase in radians)``."""
    size = math.hypot(kP, kD * w) / (w * math.hypot(kV, kA * w))
    phase = math.atan2(kD * w, kP) - 0.5 * math.pi - math.atan2(kA * w, kV) - w * delay
    return size, phase


def margins(kV, kA, kP, kD=0.0, delay_s=0.0):
    """How close to ringing a PD position loop is with ``delay_s`` of dead time: ``crossover_hz``
    (how fast it corrects), ``phase_margin_deg`` (under 45 rings, under 0 is unstable) and
    ``delay_margin_s`` (how much MORE dead time it could take before going unstable)."""
    if kA <= 0 or kP <= 0:
        return None
    lo, hi = 1e-4, 1e5
    if _loop(kV, kA, kP, kD, 0.0, lo)[0] <= 1.0 or _loop(kV, kA, kP, kD, 0.0, hi)[0] >= 1.0:
        return None
    for _ in range(200):   # the size falls with frequency: bisect for where it crosses 1
        mid = math.sqrt(lo * hi)
        if _loop(kV, kA, kP, kD, 0.0, mid)[0] > 1.0:
            lo = mid
        else:
            hi = mid
    wc = math.sqrt(lo * hi)
    pm = math.pi + _loop(kV, kA, kP, kD, delay_s, wc)[1]
    return {"crossover_hz": wc / (2.0 * math.pi), "phase_margin_deg": math.degrees(pm),
            "delay_margin_s": pm / wc}


def fastest(kV, kA, delay_s, zeta=ZETA_DEFAULT, phase_margin_deg=PHASE_MARGIN_DEG, kd_max=None,
            wn_range=WN_RANGE):
    """The quickest answer at this damping that still keeps ``phase_margin_deg`` with ``delay_s`` of
    dead time (and kD within ``kd_max``, past which a SPARK's D term buzzes on every encoder count).
    Returns the gains, what limits them (``"dead time"``, ``"kD"`` or ``"nothing"``) and the answer's
    numbers. Dead time sets the ceiling: halve it and the loop can be about twice as fast."""
    def ok(wn):
        g = pd_for(kV, kA, wn, zeta)
        if kd_max is not None and g["kD"] > kd_max:
            return False, "kD"
        m = margins(kV, kA, g["kP"], g["kD"], delay_s)
        return (m is not None and m["phase_margin_deg"] >= phase_margin_deg), "dead time"

    lo, hi = wn_range
    limited = "nothing"
    if not ok(lo)[0]:
        return None
    good, why = ok(hi)
    if not good:
        limited = why
        for _ in range(60):
            mid = math.sqrt(lo * hi)
            good, why = ok(mid)
            if good:
                lo = mid
            else:
                hi, limited = mid, why
        wn = lo
    else:
        wn = hi
    g = pd_for(kV, kA, wn, zeta)
    m = margins(kV, kA, g["kP"], g["kD"], delay_s)
    shape = times(g["zeta"], wn, delay=delay_s)
    return {"kP": g["kP"], "kD": g["kD"], "wn": wn, "hz": wn / (2.0 * math.pi), "zeta": g["zeta"],
            "limited_by": limited, "phase_margin_deg": m["phase_margin_deg"] if m else None,
            "settle_s": shape["settle_s"], "rise_s": shape["rise_s"], "overshoot_pct": shape["overshoot_pct"],
            "note": g["note"]}


def plant_from(kP, kD, wn, zeta):
    """The other way round: a loop with these gains answered with this ``wn`` and ``zeta``, so the
    mechanism it drives takes ``(kV, kA)``. Two recorded steps at different gains that give the same
    pair are a mechanism the second-order picture describes well."""
    kA = kP / (wn * wn)
    return 2.0 * zeta * wn * kA - kD, kA


def compare(predicted, measured, zeta_tol=0.15, wn_tol=0.25):
    """What a measured answer says about the model that predicted it: a list of plain sentences
    (empty when they agree). ``predicted`` and ``measured``: dicts with ``wn`` and ``zeta``."""
    out = []
    if not predicted or not measured:
        return out
    if measured.get("r2") is not None and measured["r2"] < 0.9:
        out.append("The recorded step doesn't look like a simple second-order answer (fit "
                   f"{100 * measured['r2']:.0f}%): something else shapes it, such as slack in the gearing, "
                   "the output hitting a limit, or a ramp rate.")
        return out
    dz = measured["zeta"] - predicted["zeta"]
    if dz < -zeta_tol:
        out.append(f"It swings more than the model says (damping ratio {measured['zeta']:.2f}, the model "
                   f"{predicted['zeta']:.2f}): dead time or slack the model doesn't know about. More kD, or a "
                   "slower answer, steadies it.")
    elif dz > zeta_tol:
        out.append(f"It is more damped than the model says (damping ratio {measured['zeta']:.2f}, the model "
                   f"{predicted['zeta']:.2f}): more friction than the model has. There is room for less kD.")
    dw = measured["wn"] / predicted["wn"] - 1.0 if predicted.get("wn") else 0.0
    if dw < -wn_tol:
        out.append(f"It is {-100 * dw:.0f}% slower than the model says: more to move than the model has, or the "
                   "output is being held back (a ramp rate, a current limit).")
    elif dw > wn_tol:
        out.append(f"It is {100 * dw:.0f}% faster than the model says: less to move than the model has.")
    return out
