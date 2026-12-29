"""Decision 255 (Stuart 12-05: "is there a better algorithm we can be using to get to a better tuning"):
model first, then Bayesian refinement on the robot.

Two parts, used by :class:`autotune.AutoTune` with ``method="smart"``:

1. **Model seed.** From a run the robot really made, each pod's physics (kS, kV, kA, its static
   friction, how late the recording sees it) is fitted with :mod:`predict`, and the gains are searched
   on that model (Nelder-Mead in log-gain space, about 40 simulated runs at ~35 ms each). The best is
   the first thing the robot tries: one real run instead of a dozen to get near.
2. **Bayesian refinement.** Every round's (gains, cost) goes into a small Gaussian process on the log of
   each searched gain, with a noise term (the same gains score 8-15 points apart run to run on Black
   team). Decision 392: that noise is measured, by running the starting gains again. The next gains are the ones with the best expected improvement, never more than x2 or x1/2
   from the best so far; the gains kept at the end are the best by the process's *mean* (its estimate
   with the noise averaged out), not the luckiest single run.

Pure Python: no numpy (Sloth Tune has no dependency on it). The process is at most a few dozen
points in 1-3 dimensions.
"""
from __future__ import annotations

import math
import random

from . import advisor
from . import predict

TRUST = 2.0          # each try at most x2 / x1/2 from the best so far (the tuner's own step limit)
SEED_EVALS = 40
CANDIDATES = 400
NOISE_GUESS = 0.15   # the noise as a share of the costs' spread, only while none has been measured


# ============================================================================ the model seed

def sim_doc(ctx_by_module, base, gains):
    """Decision 255: the base run replayed on each module's model with ``gains``, as a run document the
    advisor scores exactly as it scores a real one (current channels left out: the model has none)."""
    ch = dict(base.get("channels") or {})
    for m, ctx in ctx_by_module.items():
        vs = []
        y = predict.simulate(ctx["model"], ctx["t"], ctx["sp"], gains, ctx["vbus"], ctx["ff"], ctx["period"],
                             ctx["depth"], ctx["absolute"], ctx["delay"], comp_v=ctx["comp"], volts_out=vs)
        key = f"m{m}.steer" if ctx["loop"] == "steer" else f"m{m}.v"
        ch[key] = y
        ch[f"m{m}.volts"] = vs
        ch.pop(f"m{m}.amps", None)
        ch.pop(f"m{m}.motor", None)
    return dict(base, channels=ch, gains=dict(gains), report=None)


def advisor_cost(ctx_by_module, base, gains, **context_kw):
    rep = advisor.analyze(sim_doc(ctx_by_module, base, gains), gains, **context_kw)
    return rep.get("cost") if rep.get("cost") is not None else 50.0


def _model_cost(ctx, gains):
    """A smooth cost of simulated gains against the loop's goals (lower is better)."""
    y = predict.simulate(ctx["model"], ctx["t"], ctx["sp"], gains, ctx["vbus"], ctx["ff"], ctx["period"],
                         ctx["depth"], ctx["absolute"], ctx["delay"], comp_v=ctx["comp"])
    s = predict._summary(ctx["t"], ctx["sp"], y, ctx["loop"])
    if not s or s.get("rise_time") is None:
        return 50.0
    T = ctx["targets"]
    if ctx["loop"] == "steer":
        terms = [(s.get("rise_time") or 1.0) / T["large_rise_s"], (s.get("overshoot_pct") or 0.0) / T["overshoot_pct"],
                 (s.get("settling_time") or 1.0) / T["settle_s"], abs(s.get("steady_state_error") or 0.0) / T["small_sse_deg"]]
    else:
        scale = ctx["speed_scale"] or 1.0
        terms = [(s.get("overshoot_pct") or 0.0) / T["overshoot_pct"],
                 abs(s.get("steady_state_error") or 0.0) / (T["sse_frac"] * scale),
                 (s.get("settling_time") or 1.0) / 0.4]
    cost = sum(10.0 * max(0.0, x - 1.0) ** 2 + 0.1 * x for x in terms)
    if not s.get("settled", True):
        cost += 5.0
    return cost + 0.5 * (s.get("oscillations") or 0)


def context(result, gains_now, module=0, **kw):
    """The fitted model and everything a simulation of this run needs, or None (with why)."""
    ctx = predict.context(result, gains_now, module=module, **kw)
    if not ctx.get("ok"):
        return None, ctx.get("reason", "no model")
    ramp = gains_now.get("Steer/RampS", 0.0) if ctx["loop"] == "steer" else gains_now.get("Drive/RampS", 0.0)
    ctx["targets"] = advisor.steer_targets(ramp or 0.0) if ctx["loop"] == "steer" else advisor.DRIVE_TARGETS
    sizes = [abs(v) for v in ctx["sp"] if isinstance(v, (int, float)) and math.isfinite(v) and abs(v) > 1e-6]
    ctx["speed_scale"] = sum(sizes) / len(sizes) if sizes else 1.0
    return ctx, ""


def model_seed(ctxs, gains, keys, evals=SEED_EVALS, limit=4.0):
    """The gains (``keys`` only) that do best on the model(s), searched in log space within x``limit`` of
    ``gains``; with the model's predicted cost at the start and at the best. ``ctxs``: one context per
    module the gains apply to (all four for gains every pod shares)."""
    if not ctxs or not keys:
        return None
    x0 = [math.log(max(gains[k], 1e-12)) for k in keys]
    lo = [v - math.log(limit) for v in x0]
    hi = [v + math.log(limit) for v in x0]

    def f(x):
        x = [min(h, max(l, v)) for v, l, h in zip(x, lo, hi)]
        g = dict(gains, **{k: math.exp(v) for k, v in zip(keys, x)})
        return sum(_model_cost(c, g) for c in ctxs) / len(ctxs)

    start = f(x0)
    best_x, best_f = _nelder_mead(f, x0, step=math.log(1.6), evals=evals)
    best_x = [min(h, max(l, v)) for v, l, h in zip(best_x, lo, hi)]
    return {"gains": {k: math.exp(v) for k, v in zip(keys, best_x)}, "model_cost_start": start,
            "model_cost_best": best_f}


def _nelder_mead(f, x0, step, evals):
    n = len(x0)
    pts = [list(x0)] + [[x0[j] + (step if j == i else 0.0) for j in range(n)] for i in range(n)]
    vals = [f(p) for p in pts]
    used = n + 1
    while used < evals:
        order = sorted(range(n + 1), key=lambda i: vals[i])
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        c = [sum(p[j] for p in pts[:-1]) / n for j in range(n)]
        xr = [c[j] + (c[j] - pts[-1][j]) for j in range(n)]
        fr = f(xr)
        used += 1
        if fr < vals[0]:
            xe = [c[j] + 2 * (c[j] - pts[-1][j]) for j in range(n)]
            fe = f(xe)
            used += 1
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = [c[j] + 0.5 * (pts[-1][j] - c[j]) for j in range(n)]
            fc = f(xc)
            used += 1
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                for i in range(1, n + 1):
                    pts[i] = [pts[0][j] + 0.5 * (pts[i][j] - pts[0][j]) for j in range(n)]
                    vals[i] = f(pts[i])
                    used += 1
    i = min(range(n + 1), key=lambda i: vals[i])
    return pts[i], vals[i]


# ============================================================================ Bayesian refinement

def _chol(K):
    n = len(K)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = K[i][j] - sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                L[i][j] = math.sqrt(max(s, 1e-12))
            else:
                L[i][j] = s / L[j][j]
    return L


def _solve_l(L, b):
    y = []
    for i in range(len(b)):
        y.append((b[i] - sum(L[i][k] * y[k] for k in range(i))) / L[i][i])
    return y


def _solve_lt(L, y):
    n = len(y)
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - sum(L[k][i] * x[k] for k in range(i + 1, n))) / L[i][i]
    return x


# Decision 392 (Stuart 12-24): the noise is measured, not assumed. Student's t, one-sided 95%, by degrees
# of freedom: how many standard errors apart two averages must be before one is called better.
T95 = {1: 6.31, 2: 2.92, 3: 2.35, 4: 2.13, 5: 2.02, 6: 1.94, 7: 1.89, 8: 1.86, 9: 1.83, 10: 1.81}


def noise_of(history, within=()):
    """How far apart one round's cost lands from the next with nothing changed: ``(sd, dof)``, or None with
    fewer than two degrees of freedom. ``history``: [(gains, cost)], the rounds that ran the same gains being
    the measure; ``within``: [(variance of a round's average, dof)] from the runs inside each round. The
    larger of the two is used: runs a minute apart can agree better than rounds do."""
    groups = {}
    for g, c in history:
        if c is not None:
            groups.setdefault(tuple(sorted((k, float(f"{v:.9g}")) for k, v in g.items())), []).append(c)
    ss = dof = 0
    for cs in groups.values():
        m = sum(cs) / len(cs)
        ss += sum((c - m) ** 2 for c in cs)
        dof += len(cs) - 1
    found = [(math.sqrt(ss / dof), dof)] if dof >= 2 else []
    wdof = sum(d for _, d in within)
    if wdof >= 2:
        found.append((math.sqrt(sum(v * d for v, d in within) / wdof), wdof))
    return max(found) if found else None


def compare(new, old, noise):
    """``new`` runs' costs against ``old`` ones: ``(difference of the averages, the margin it must pass)``.
    Below ``-margin`` the new gains are better (lower cost); within it, nothing was shown either way."""
    a, b = sum(new) / len(new), sum(old) / len(old)
    sd, dof = noise
    margin = T95.get(int(dof), 1.72 if dof > 10 else 6.31) * sd * math.sqrt(1.0 / len(new) + 1.0 / len(old))
    return a - b, max(margin, 0.01 * abs(b))


class GP:
    """A Gaussian process on log-gains: an RBF kernel, a noise term, costs standardized. ``noise_sd``: the
    measured noise, in cost (decision 392): what is left of the costs' spread is what the gains explain."""

    def __init__(self, xs, ys, length=0.7, noise_frac=NOISE_GUESS, noise_sd=None):
        self.xs = [list(x) for x in xs]
        n = len(ys)
        self.mean = sum(ys) / n
        var = sum((y - self.mean) ** 2 for y in ys) / max(1, n - 1)
        self.sd = math.sqrt(var) if var > 1e-12 else 1.0
        self.zs = [(y - self.mean) / self.sd for y in ys]
        self.length = length
        self.signal = 1.0
        if noise_sd is not None:
            noise_frac = min(1.0, noise_sd / self.sd)
            self.signal = max(0.05, 1.0 - noise_frac ** 2)
        self.noise = max(noise_frac, 0.02) ** 2 * (1.0 if n > 1 else 0.0) + 1e-6
        K = [[self.k(a, b) + (self.noise if i == j else 0.0) for j, b in enumerate(self.xs)] for i, a in enumerate(self.xs)]
        self.L = _chol(K)
        self.alpha = _solve_lt(self.L, _solve_l(self.L, self.zs))

    def k(self, a, b):
        d2 = sum((u - v) ** 2 for u, v in zip(a, b))
        return self.signal * math.exp(-0.5 * d2 / self.length ** 2)

    def predict(self, x):
        ks = [self.k(x, a) for a in self.xs]
        mu = sum(k * a for k, a in zip(ks, self.alpha))
        v = _solve_l(self.L, ks)
        var = max(1e-12, self.signal - sum(t * t for t in v))
        return self.mean + self.sd * mu, self.sd * math.sqrt(var)


def _ei(mu, sd, best):
    """Expected improvement (lower cost is better)."""
    if sd <= 1e-12:
        return max(0.0, best - mu)
    z = (best - mu) / sd
    cdf = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    pdf = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    return (best - mu) * cdf + sd * pdf


def _log(g, keys, floors=None):
    """Decision 640: ``floors`` = {key: the value below which that gain does nothing}. A gain at 0 has no
    logarithm; at its floor it sits a step or two from the values worth trying."""
    return [math.log(max(g[k], (floors or {}).get(k, 1e-12))) for k in keys]


def _xs(history, keys, floors=None):
    return [_log(g, keys, floors) for g, _ in history]


def best_by_mean(history, keys, noise_sd=None, floors=None):
    """The tried gains with the lowest *estimated* cost (noise averaged out), or None."""
    pts = [(g, c) for g, c in history if c is not None]
    if not pts:
        return None
    if len(pts) < 3:
        return min(pts, key=lambda p: p[1])[0]
    gp = GP(_xs(pts, keys, floors), [c for _, c in pts], noise_sd=noise_sd)
    return min(pts, key=lambda p: gp.predict(_log(p[0], keys, floors))[0])[0]


def next_gains(history, keys, rng=None, trust=TRUST, candidates=CANDIDATES, noise_sd=None, floors=None):
    """The next gains to try (``keys`` only): the best expected improvement within x``trust`` of the best
    by mean. ``history``: [(gains, cost)], cost None for a round that doesn't count (clipped, mixed)."""
    rng = rng or random.Random(255)
    pts = [(g, c) for g, c in history if c is not None]
    if not pts:
        return None
    center = best_by_mean(pts, keys, noise_sd, floors)
    c0 = _log(center, keys, floors)
    if len(pts) < 2:
        # One point: step out along the first gain to give the process a slope.
        return {k: center[k] * (1.3 if i == 0 else 1.0) for i, k in enumerate(keys)}
    gp = GP(_xs(pts, keys, floors), [c for _, c in pts], noise_sd=noise_sd)
    best = min(gp.predict(x)[0] for x in _xs(pts, keys, floors))
    span = math.log(trust)
    tried = _xs(pts, keys, floors)
    best_x, best_v = None, -1.0
    for _ in range(candidates):
        x = [v + rng.uniform(-span, span) for v in c0]
        if any(sum((a - b) ** 2 for a, b in zip(x, t)) < 0.03 ** 2 for t in tried):
            continue
        mu, sd = gp.predict(x)
        v = _ei(mu, sd, best)
        if v > best_v:
            best_x, best_v = x, v
    if best_x is None:
        return None
    return {k: math.exp(v) for k, v in zip(keys, best_x)}


def clamp_step(new, last, trust=TRUST):
    """Each gain at most x``trust`` / x1/``trust`` from ``last`` (the safety rule every tuner keeps)."""
    out = {}
    for k, v in new.items():
        b = last.get(k)
        out[k] = v if not b or b <= 0 else min(b * trust, max(b / trust, v))
    return out
