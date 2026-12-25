"""Multi-stage lifts and how their rigging shares the load (decision 413).

A lift made of several sliding sections is rigged one of two ways, and the two need different
feedforward:

* cascade: every section rises at once, each by its share of the travel. The motor lifts the same
  mix of sections all the way up, so one gravity voltage holds it at every height.
* continuous: one rope runs through every section, so the stack that is lightest to lift goes first
  and each section runs to its stop before the next starts: the sections rise one after another.
  The load on the motor steps at every handoff, so the gravity voltage is a staircase over height,
  and a single number is wrong everywhere but on one tread.

This module gives each rigging's holding force and effective mass along the carriage's height, finds
the steps in a measured map of holding volts against height, and checks them against the handoffs the
description predicts. A step that is missing or in the wrong place means the lift is not rigged, or
not moving, the way its description says.

SI units. The coordinate everywhere is ``h``: the carriage's height above its lowest position, from
0 to the sum of the sections' travels. Standard library only; plain lists and dicts in and out.
"""

from __future__ import annotations

import math

G = 9.80665
RIGGINGS = ("cascade", "continuous")
# A window's jump this fraction of the step asked for is worth a closer look (see detect_steps).
PROPOSE = 0.6


class Lift:
    """Sliding sections from the lowest one up to the carriage, and the rigging that moves them.

    At exactly a handoff height the phase above it is used (the one about to start), so a force read
    there is the one needed to keep going up; at the very top it is the last phase. Heights outside
    0 to `total()` are held to that range.
    """

    def __init__(self, stages, rigging="cascade", order=None, load_kg=0.0):
        stages = list(stages)
        if not stages:
            raise ValueError("a lift needs at least one stage")
        if rigging not in RIGGINGS:
            raise ValueError(f"rigging is one of {', '.join(RIGGINGS)}, not {rigging!r}")
        self.names = [str(s.get("name", f"stage{i + 1}")) for i, s in enumerate(stages)]
        self.travels = [float(s["travel_m"]) for s in stages]
        self.masses = [float(s.get("mass_kg", 0.0)) for s in stages]
        if min(self.travels) <= 0:
            raise ValueError("every stage needs a travel above zero")
        if min(self.masses) < 0 or load_kg < 0:
            raise ValueError("a mass cannot be below zero")
        n = len(stages)
        # The rope lifts whatever is lightest first: the carriage alone, then it and the section under it.
        order = list(range(n - 1, -1, -1)) if order is None else list(order)
        if sorted(order) != list(range(n)):
            raise ValueError("order lists every stage's index once")
        self.rigging, self.order, self.load_kg = rigging, order, float(load_kg)
        # Each phase: (from, to, d(height)/dh of every section). A section is carried up by every one
        # under it, so it rises whenever it or any section below it is extending.
        total, self._phases = sum(self.travels), []
        if rigging == "cascade":
            below = 0.0
            rates = []
            for travel in self.travels:
                below += travel
                rates.append(below / total)
            rates[-1] = 1.0     # the carriage's height is h itself, with no rounding
            self._phases.append((0.0, total, rates))
        else:
            start = 0.0
            for s in order:
                self._phases.append((start, start + self.travels[s], [1.0 if i >= s else 0.0 for i in range(n)]))
                start += self.travels[s]
            # Added up in rigging order the last end can land a rounding away from total(): pin it.
            self._phases[-1] = (self._phases[-1][0], total, self._phases[-1][2])

    def total(self):
        """The carriage's whole travel: the sections' travels added up."""
        return sum(self.travels)

    def _phase(self, h):
        for phase in self._phases:
            if h < phase[1]:
                return phase
        return self._phases[-1]

    def heights(self, h):
        """Each section's height above its own lowest position, in the order given; the last is h."""
        h = max(0.0, min(self.total(), float(h)))
        out = [0.0] * len(self.travels)
        for start, end, rates in self._phases:
            done = max(0.0, min(end, h) - start)
            out = [z + rate * done for z, rate in zip(out, rates)]
        out[-1] = h     # the carriage's height is h by definition; adding the phases up can be a rounding off
        return out

    def _force(self, rates):
        return G * (sum(m * r for m, r in zip(self.masses, rates)) + self.load_kg * rates[-1])

    def _mass(self, rates):
        return sum(m * r * r for m, r in zip(self.masses, rates)) + self.load_kg * rates[-1] ** 2

    def hold_force(self, h):
        """The force along h (N) that holds the lift still at that height; the load counts with the carriage."""
        return self._force(self._phase(h)[2])

    def mass(self, h):
        """The mass the drive feels along h (kg): a section that rises half as fast counts a quarter."""
        return self._mass(self._phase(h)[2])

    def phases(self):
        """The stretches of height over which the same sections move: one for a cascade, one per section otherwise."""
        return [{"from": start, "to": end, "moving": [name for name, r in zip(self.names, rates) if r > 0],
                 "hold_force_N": self._force(rates), "mass_kg": self._mass(rates)}
                for start, end, rates in self._phases]

    def handoffs(self):
        """The heights where one section stops and the next starts: none for a cascade."""
        return [end for _, end, _ in self._phases[:-1]]

    def rope_per_height(self, h=0.0):
        """Meters of rope or belt the drum takes in per meter the carriage rises.

        A cascade's drum pulls only the lowest section, so it is that section's share of the travel
        (1/2 for two equal sections); a continuous rope is taken in one for one.
        """
        return self.travels[0] / self.total() if self.rigging == "cascade" else 1.0


def _number(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def _median(values):
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else 0.5 * (ordered[mid - 1] + ordered[mid])


def _jumps(volts, width, threshold):
    """Indexes where the median of the next `width` points sits `threshold` away from that of the last `width`.

    Looking only this far either side keeps a slow drift (a spring's rate, a rope's weight) from
    reading as a step, and a median keeps a few wild points from doing so.
    """
    windows = [_median(volts[i:i + width]) for i in range(len(volts) - width + 1)]
    cuts, run, last = [], [], 0
    for k in range(width, len(volts) - width + 1):
        jump = windows[k] - windows[k - width]
        sign = (jump >= threshold) - (jump <= -threshold)
        if run and sign != last:
            cuts.append(run[len(run) // 2])
            run = []
        if sign:
            run.append(k)
        last = sign
    if run:
        cuts.append(run[len(run) // 2])
    return cuts


def _levels(volts, cuts):
    edges = [0] + list(cuts) + [len(volts)]
    return [_median(volts[a:b]) for a, b in zip(edges, edges[1:])]


def _sides(volts, cuts, i, reach):
    """The level just below cut i and just above it: up to `reach` points each way, never past the next cut."""
    lo = max(cuts[i - 1] if i else 0, cuts[i] - reach)
    hi = min(cuts[i + 1] if i + 1 < len(cuts) else len(volts), cuts[i] + reach)
    return _median(volts[lo:cuts[i]]), _median(volts[cuts[i]:hi])


def _prune(volts, cuts, min_step, min_run, reach):
    """Drop cuts until every stretch is at least `min_run` points and every step at least `min_step`."""
    cuts = list(cuts)
    while cuts:
        edges = [0] + cuts + [len(volts)]
        size = [abs(above - below) for below, above in (_sides(volts, cuts, i, reach) for i in range(len(cuts)))]
        bad = [i for i in range(len(cuts)) if min(edges[i + 1] - edges[i], edges[i + 2] - edges[i + 1]) < min_run]
        bad = bad or [i for i in range(len(cuts)) if size[i] < min_step]
        if not bad:
            break
        # One at a time, smallest first: taking a cut out changes the levels its neighbors are judged by.
        del cuts[min(bad, key=lambda i: size[i])]
    return cuts


def _settle(volts, cuts, reach):
    """Move each cut to where the points around it best split between the level below and the level above."""
    cuts = list(cuts)
    for i in range(len(cuts)):
        below, above = _sides(volts, cuts, i, reach)
        lo = max((cuts[i - 1] if i else 0) + 1, cuts[i] - reach)
        hi = min((cuts[i + 1] if i + 1 < len(cuts) else len(volts)) - 1, cuts[i] + reach)
        best, cost, at = 0.0, 0.0, lo
        for k in range(lo, hi):
            # Moving the cut past point k hands it to the lower stretch: better when it sits nearer that level.
            cost += abs(volts[k] - below) - abs(volts[k] - above)
            if cost < best:
                best, at = cost, k + 1
        cuts[i] = at
    return cuts


def detect_steps(points, min_step=None, min_run=5):
    """The flat levels and the steps between them in a map of holding volts against height.

    `points` is [(h, volts)] from a slow sweep, in any order. A step is reported where the volts
    change by at least `min_step` (by default 4 times the noise, taken as the median absolute
    deviation of the point-to-point changes, and never under 0.05 V) and stay changed for at least
    `min_run` points. Returns {"levels": [{"from", "to", "volts"}], "steps": [{"at", "from", "to"}]}:
    a flat map is one level and no steps. A drift of less than `min_step` over four times `min_run`
    points is not a step; a ramp steeper than that reads as a staircase.
    """
    pts = sorted((float(h), float(v)) for h, v in points if _number(h) and _number(v))
    if not pts:
        return {"levels": [], "steps": []}
    hs, volts = [p[0] for p in pts], [p[1] for p in pts]
    min_run = max(1, int(min_run))
    changes = [b - a for a, b in zip(volts, volts[1:])] or [0.0]
    middle = _median(changes)
    noise = _median([abs(c - middle) for c in changes])
    min_step = max(0.05, 4.0 * noise) if min_step is None else max(1e-9, float(min_step))
    # The window's median must be steady enough to tell a step of this size from noise: the default
    # step needs only `min_run` points a side, a smaller one asked for by hand needs more.
    width = max(min_run, min(len(volts) // 4, math.ceil((8.4 * noise / min_step) ** 2)))
    reach = 4 * width
    # A short window is a noisy judge, so it only proposes (at a lower bar, to miss nothing); the
    # steadier levels over `reach` points either side decide, after each cut has moved to its best place.
    cuts = _prune(volts, _jumps(volts, width, PROPOSE * min_step), min_step, min_run, reach)
    cuts = _prune(volts, _settle(volts, cuts, reach), min_step, min_run, reach)
    levels = _levels(volts, cuts)
    at = [0.5 * (hs[c - 1] + hs[c]) for c in cuts]
    edges = [hs[0]] + at + [hs[-1]]
    return {"levels": [{"from": edges[i], "to": edges[i + 1], "volts": v} for i, v in enumerate(levels)],
            "steps": [{"at": h, "from": levels[i], "to": levels[i + 1]} for i, h in enumerate(at)]}


def match_phases(lift, found, tol_m=0.03):
    """Whether the steps found in a measured map sit where the lift's description puts its handoffs.

    `found` is what :func:`detect_steps` returned (or just its steps). Each predicted handoff pairs
    with the nearest found step within `tol_m`, each step used once. Returns {"pairs": [{"predicted",
    "found", "off_m"}], "extra": [steps no handoff explains], "ok": every handoff found and nothing extra}.
    """
    steps = list(found["steps"] if isinstance(found, dict) else found)
    predicted = lift.handoffs()
    near = sorted((abs(s["at"] - p), i, j) for i, p in enumerate(predicted) for j, s in enumerate(steps)
                  if abs(s["at"] - p) <= tol_m)
    paired, used = {}, set()
    for _, i, j in near:
        if i not in paired and j not in used:
            paired[i] = j
            used.add(j)
    pairs = []
    for i, p in enumerate(predicted):
        at = steps[paired[i]]["at"] if i in paired else None
        pairs.append({"predicted": p, "found": at, "off_m": None if at is None else at - p})
    extra = [s for j, s in enumerate(steps) if j not in used]
    return {"pairs": pairs, "extra": extra, "ok": len(paired) == len(predicted) and not extra}
