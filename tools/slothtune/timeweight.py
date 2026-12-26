"""Decision 447: statistics weighted by time, not by how many samples there are.

AdvantageKit writes a value to the log only when it changes. A battery that sits at 12.4 V for ten
seconds and then moves about for one has one sample for the ten seconds and fifty for the one, so
counting samples says it spent the match moving about. Here each sample is held until the next one
(that is what the robot believed in between) and counts for as long as it was held. On a signal logged
every loop the answers are the same as before."""


def held(samples, spans=None, end=None):
    """``[(value, seconds)]``: each sample of ``[(t, value)]`` with how long it was held, the time
    outside ``spans`` (``[(start, end)]``, e.g. the enabled periods) left out. The value going into a
    span is the one before it. The last sample is held until ``end``, or until the last span ends; with
    neither it has no length and counts for nothing. Samples that aren't numbers are skipped."""
    pts = sorted(((t, v) for t, v in samples if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v),
                 key=lambda p: p[0])
    if not pts:
        return []
    stop = pts[-1][0]
    if end is not None:
        stop = max(stop, end)
    elif spans:
        stop = max(stop, max(b for _, b in spans))
    spans = [(pts[0][0], stop)] if spans is None else spans
    out = []
    for i, (t, v) in enumerate(pts):
        until = pts[i + 1][0] if i + 1 < len(pts) else stop
        w = sum(max(0.0, min(until, b) - max(t, a)) for a, b in spans)
        if w > 0:
            out.append((v, w))
    return out


def percentile(pairs, q):
    """The value the signal was at or under for ``q`` of the time (0.5: its typical value). None from nothing."""
    pairs = sorted(pairs)
    total = sum(w for _, w in pairs)
    if not pairs or total <= 0:
        return None
    acc = 0.0
    for v, w in pairs:
        acc += w
        if acc >= q * total - 1e-12:
            return v
    return pairs[-1][0]


def mean(pairs):
    """The average over time. None from nothing."""
    total = sum(w for _, w in pairs)
    return sum(v * w for v, w in pairs) / total if total > 0 else None
