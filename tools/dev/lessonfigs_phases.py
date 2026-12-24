"""Lesson drawings for DC and AC power, three-phase power and brushless commutation (Stuart 12-24).
Every wave is worked out here, not sketched. House style: 520 wide, white, Segoe UI, text 12 px or
more; the base (un-animated) state is a whole picture, held under prefers-reduced-motion.
Usage: py -3.12 tools/dev/lessonfigs_phases.py tools/slothtune/web/img"""
import math
import os
import sys

INK, MUTED, LINE, GRAY = "#222222", "#5c5c5c", "#d6d6d6", "#b0b8c0"
VOLT, AMP_IN, AMP_OUT, FIELD, GREEN = "#1565c0", "#e65100", "#00796b", "#6a1b9a", "#2e7d32"
PHASE = {"A": "#b3261e", "B": "#1565c0", "C": "#2e7d32"}
sin = lambda d: math.sin(math.radians(d))  # noqa: E731
cos = lambda d: math.cos(math.radians(d))  # noqa: E731


class Fig:
    def __init__(self, path, key, title, sub, h, desc):
        self.path, self.key, self.title, self.sub, self.h, self.desc = path, key, title, sub, h, desc
        self.css, self.body = [], []

    def add(self, s):
        self.body.append(s)

    def text(self, x, y, s, size=12, fill=INK, bold=False, anchor="start", cls=""):
        self.add(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}"' + (' font-weight="700"' if bold else "")
                 + (f' text-anchor="{anchor}"' if anchor != "start" else "") + (f' class="{cls}"' if cls else "") + f">{s}</text>")

    def line(self, x1, y1, x2, y2, stroke=INK, w=1.0, extra=""):
        self.add(f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{stroke}" stroke-width="{w:g}" {extra}/>')

    def path_(self, pts, stroke, w=2.0, fill="none", extra=""):
        d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        self.add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w:g}" stroke-linejoin="round" {extra}/>')

    def anim(self, name, base, frames, dur, step=False):
        """A looping class: ``base`` is its CSS with no animation, ``frames`` [(percent, css)]."""
        n = self.key + "-" + name
        kf = " ".join(f"{p:.3f}% {{ {c} }}" for p, c in frames)
        self.css.append(f".{n} {{ {base} animation: {n} {dur:g}s {'step-end' if step else 'linear'} infinite; }}\n@keyframes {n} {{ {kf} }}")
        return n

    def during(self, name, k, n, dur, on=1, off=0):
        """Shown in the k-th of n equal parts of the loop; the base state shows the first."""
        f = [(0, off if k else on)] + ([(100 * k / n, on)] if k else []) + ([(100 * (k + 1) / n, off)] if k + 1 < n else [])
        return self.anim(name, f"opacity: {on if k == 0 else off};", [(p, f"opacity: {o};") for p, o in f], dur, step=True)

    def write(self, root):
        k = self.key
        s = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 {self.h}" width="520" height="{self.h}" '
             f'font-family="Segoe UI, Arial, sans-serif" role="img" aria-labelledby="{k}-title {k}-desc">',
             '<rect width="100%" height="100%" fill="#ffffff"/>', f'<title id="{k}-title">{self.title}</title>',
             f'<desc id="{k}-desc">{self.desc}</desc>', "<style>", *self.css,
             "@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }", "</style>",
             f'<text x="16" y="26" font-size="16" font-weight="700" fill="{INK}">{self.title}</text>',
             f'<text x="16" y="45" font-size="12" fill="{MUTED}">{self.sub}</text>', *self.body, "</svg>", ""]
        with open(os.path.join(root, *self.path.split("/")), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(s))


# ---------------------------------------------------------------------------- DC and AC

def dc_ac():
    f = Fig("power/dc-ac.svg", "dcac", "DC and AC: one way, or back and forth",
            "The dots are the charge moving in the wire, slowed down enormously.", 548,
            "Animated, two columns. Left, DC: a 12 volt battery pushes the dots around a loop through a lamp, always the "
            "same way; its graph of volts against time is a flat line at 12 volts. Right, AC: a wall outlet pushes the dots "
            "forward, then back; its graph is a sine wave between plus 170 and minus 170 volts, 60 cycles a second, one every "
            "16.7 thousandths of a second. A dashed line marks 120 volts RMS, the steady voltage that would heat the lamp "
            "just as much.")
    dur = 8.0
    for x0, name in ((16, "DC: the robot's battery"), (276, "AC: a wall outlet")):
        f.text(x0, 76, name, 14, bold=True)
    for i, x0 in enumerate((40, 300)):
        x1, y0, y1 = x0 + 170, 100, 200
        f.path_([(x0, 132), (x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, 168)], INK, 2)
        loop = f"M{x0} {y1}V{y0}H{x1}V{y1}H{x0}Z"
        if i == 0:
            c = f.anim("dc", "stroke-dashoffset: 0;", [(0, "stroke-dashoffset: 0;"), (100, "stroke-dashoffset: -216;")], dur)
        else:       # charge moved = the integral of a sine current: 1 - cos
            c = f.anim("ac", "stroke-dashoffset: 0;", [(p, f"stroke-dashoffset: {-9 * (1 - cos(720 * p / 100)):.2f};") for p in range(0, 101, 4)], dur)
        f.add(f'<path class="{c}" d="{loop}" fill="none" stroke="{GREEN}" stroke-width="7" stroke-linecap="round" stroke-dasharray="0.01 17.99"/>')
        f.add(f'<circle cx="{x1}" cy="150" r="17" fill="#fff3c4" stroke="{INK}" stroke-width="2"/>')
        f.path_([(x1 - 12, 138), (x1 + 12, 162)], INK, 1.5)
        f.path_([(x1 - 12, 162), (x1 + 12, 138)], INK, 1.5)
        f.text(x1 - 24, 154, "lamp", 12, MUTED, anchor="end")
        f.add(f'<rect x="{x0 - 18}" y="131" width="36" height="38" fill="#ffffff"/>')
        if i == 0:
            f.line(x0 - 14, 143, x0 + 14, 143, INK, 2.5)
            f.line(x0 - 7, 157, x0 + 7, 157, INK, 6)
            f.line(x0, 131, x0, 143, INK, 2)
            f.line(x0, 157, x0, 169, INK, 2)
            f.text(x0 + 20, 146, "+", 13, bold=True)
            f.text(x0 + 20, 164, "−", 13, bold=True)
        else:
            f.add(f'<circle cx="{x0}" cy="150" r="18" fill="#ffffff" stroke="{INK}" stroke-width="2"/>')
            f.path_([(x0 - 11 + t, 150 - 7 * sin(t / 22 * 360)) for t in range(0, 23)], VOLT, 2)
        f.text((x0 + x1) / 2, 222, ("always the same way around" if i == 0 else "forward, back, forward, back…"), 12, MUTED, anchor="middle")
    # Graphs: two cycles of 60 Hz, 33.3 ms, across 180 px; the DC one on its own scale.
    f.text(16, 258, "Volts against time", 14, bold=True)
    for i, x0 in enumerate((60, 316)):
        w, mid = 180, 350
        scale = 70 / 15 if i == 0 else 70 / 170
        f.line(x0, 270, x0, 432, INK, 1)
        f.line(x0, mid, x0 + w, mid, INK, 1)
        for v in ((12, 0) if i == 0 else (170, 0, -170)):
            y = mid - v * scale
            f.line(x0 - 4, y, x0, y)
            f.text(x0 - 7, y + 4, (f"{v} V" if v >= 0 else f"−{-v} V"), 12, MUTED, anchor="end")
        if i == 0:
            f.path_([(x0, mid - 12 * scale), (x0 + w, mid - 12 * scale)], VOLT, 3)
            f.text(x0 + w / 2, mid - 12 * scale - 9, "steady 12 V", 12, VOLT, True, "middle")
            dot = [(0, f"transform: translate({x0}px, {mid - 12 * scale:.1f}px);"), (100, f"transform: translate({x0 + w}px, {mid - 12 * scale:.1f}px);")]
        else:
            y = mid - 120 * scale
            f.line(x0, y, x0 + w, y, AMP_IN, 1.5, 'stroke-dasharray="5 4"')
            f.path_([(x0 + w * a / 720, mid - 170 * scale * sin(a)) for a in range(0, 721, 6)], VOLT, 3)
            f.text(x0 - 7, y + 4, "120 V", 12, AMP_IN, True, "end")
            f.text(x0 + 67.5, y - 6, "RMS", 12, AMP_IN, True, "middle")
            dot = [(p, f"transform: translate({x0 + w * p / 100:.1f}px, {mid - 170 * scale * sin(7.2 * p):.1f}px);") for p in range(0, 101, 2)]
            for k in (1, 2):
                f.line(x0 + 90 * k, mid - 3, x0 + 90 * k, mid + 3)
            f.path_([(x0, mid + 76), (x0, mid + 80), (x0 + 90, mid + 80), (x0 + 90, mid + 76)], MUTED, 1)
            f.text(x0, mid + 95, "one cycle = 16.7 ms", 12, MUTED)
        c = f.anim(f"dot{i}", dot[0][1], dot, dur)
        f.add(f'<circle class="{c}" r="5.5" fill="{VOLT}" stroke="#ffffff" stroke-width="1.5"/>')
        f.text(x0 + w, mid + (18 if i == 0 else 100), "time →", 12, MUTED, anchor="end")
    f.line(16, 466, 504, 466, LINE, 1)
    f.text(16, 487, "RMS is the steady voltage that heats a lamp just as much:", 13)
    f.text(16, 505, "170 V peak ÷ √2 = 120 V.", 13, bold=True)
    f.text(16, 530, "US outlets: 60 cycles a second (60 Hz), so the push changes direction 120 times a second.", 12, MUTED)
    return f


# ---------------------------------------------------------------------------- three phases

def three_phase():
    f = Fig("power/three-phase.svg", "tph", "Three-phase power: three waves, a third of a turn apart",
            "The arrows are three coils' voltages, 120° apart. Each arrow's height draws its wave.", 640,
            "Animated. Left, three arrows A, B and C, 120 degrees apart, turn together; each arrow's height is its voltage. "
            "Right, the three sine waves they trace, each a third of a cycle behind the one before; a cursor sweeps along. At every "
            "instant the three add to zero: when A is at its peak, B and C are each at minus half. Below, power into lamps: "
            "one phase pulses between zero and 200 watts, 100 on average, twice each cycle; three phases together are a flat 300 "
            "watts. Last, where each kind is found: robot battery 12 volt DC; wall outlet 120 volt single phase; dryer 240 volt "
            "split-phase; shop machine 208 volt three-phase; brushless motor wires, three phases made by the SPARK.")
    dur, cx, cy, r = 10.0, 88, 152, 62
    gx, gw = 190, 300
    f.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{LINE}" stroke-width="1.5"/>')
    f.line(cx - r - 6, cy, gx + gw, cy, GRAY, 1)
    spin = f.anim("spin", "transform-box: view-box; transform-origin: 0 0; transform: rotate(-90deg);",
                  [(0, "transform: rotate(0deg);"), (100, "transform: rotate(-360deg);")], dur)
    f.add(f'<g transform="translate({cx} {cy})"><g class="{spin}">')
    for n, (k, col) in enumerate(PHASE.items()):
        f.add(f'<g transform="rotate({120 * n})"><path d="M0 -1.5L{r - 11} -1.5L{r - 11} -6L{r} 0L{r - 11} 6L{r - 11} 1.5L0 1.5Z" fill="{col}"/></g>')
    f.add("</g></g>")
    # The letters ride at the arrow tips and stay upright.
    for n, (k, col) in enumerate(PHASE.items()):
        pos = lambda p: (cx + (r + 12) * cos(3.6 * p - 120 * n), cy - (r + 12) * sin(3.6 * p - 120 * n) + 5)  # noqa: E731,B023
        c = f.anim(f"l{k}", "transform: translate({:.1f}px, {:.1f}px);".format(*pos(25)),
                   [(p, "transform: translate({:.1f}px, {:.1f}px);".format(*pos(p))) for p in range(0, 101, 4)], dur)
        f.add(f'<text class="{c}" font-size="14" font-weight="700" fill="{col}" text-anchor="middle">{k}</text>')
        f.path_([(gx + gw * a / 360, cy - r * sin(a - 120 * n)) for a in range(0, 361, 5)], col, 2.5)
        px = gx + gw * (90 + 120 * n) / 360
        if n < 2:
            f.text(px, cy - r - 6, k, 13, col, True, "middle")
        else:
            f.text(gx + gw * 330 / 360, cy - r - 6, k, 13, col, True, "middle")
        d = f.anim(f"d{k}", f"transform: translate({gx + gw / 4:.1f}px, {cy - r * sin(90 - 120 * n):.1f}px);",
                   [(p, f"transform: translate({gx + gw * p / 100:.1f}px, {cy - r * sin(3.6 * p - 120 * n):.1f}px);") for p in range(0, 101, 2)], dur)
        f.add(f'<circle class="{d}" r="5" fill="{col}" stroke="#ffffff" stroke-width="1.5"/>')
    cur = f.anim("cur", f"transform: translateX({gw / 4:g}px);", [(0, "transform: translateX(0px);"), (100, f"transform: translateX({gw}px);")], dur)
    f.add(f'<line class="{cur}" x1="{gx}" y1="{cy - r}" x2="{gx}" y2="{cy + r}" stroke="{INK}" stroke-width="1" stroke-dasharray="3 3"/>')
    f.add(f'<line class="{cur}" x1="{gx}" y1="284" x2="{gx}" y2="356" stroke="{INK}" stroke-width="1" stroke-dasharray="3 3"/>')
    f.line(gx, cy - r, gx, cy + r, INK)
    f.text(16, 249, "At every instant A + B + C = 0.", 13, bold=True)
    f.text(216, 249, "At A's peak: 170 V − 85 V − 85 V = 0.", 13, MUTED)
    # Power: one phase into a 100 W (average) lamp, and three of them.
    f.text(16, 275, "Power into the lamps", 14, bold=True)
    base, sc = 356, 62 / 300
    f.line(gx, 284, gx, base, INK)
    f.line(gx, base, gx + gw, base, INK)
    for v in (0, 100, 300):
        f.text(gx - 7, base - v * sc + 4, f"{v} W", 12, MUTED, anchor="end")
        f.line(gx - 4, base - v * sc, gx, base - v * sc)
    pts = [(gx + gw * a / 360, base - 200 * sin(a) ** 2 * sc) for a in range(0, 361, 5)]
    f.path_(pts + [(gx + gw, base)], "none", 0, PHASE["A"], 'fill-opacity="0.13"')
    f.path_(pts, PHASE["A"], 2)
    total = [(gx + gw * a / 360, base - sum(200 * sin(a - 120 * n) ** 2 for n in range(3)) * sc) for a in range(0, 361, 5)]
    f.path_(total, INK, 3)
    f.text(gx + gw, base - 300 * sc - 7, "three phases together: a steady 300 W", 12, INK, True, "end")
    f.text(16, 306, "One phase alone drops", 12, PHASE["A"])
    f.text(16, 322, "to zero twice a cycle.", 12, PHASE["A"])
    f.text(gx + gw, 374, "one cycle, 16.7 ms at 60 Hz", 12, MUTED, anchor="end")
    f.line(16, 392, 504, 392, LINE)
    f.text(16, 414, "Where you meet each kind", 14, bold=True)
    rows = [("Robot battery", "DC", "12 V", "steady, one way"),
            ("Wall outlet", "single-phase AC", "120 V", "one wave"),
            ("Dryer, big charger", "split-phase AC", "240 V", "two 120 V waves, opposites"),
            ("Shop machine", "three-phase AC", "208 V", "three waves, wire to wire"),
            ("Brushless motor wires", "three-phase, variable", "0 to 12 V", "made by the SPARK from DC")]
    for i, (a, b, c, d) in enumerate(rows):
        y = 438 + 32 * i
        if i % 2 == 0:
            f.add(f'<rect x="12" y="{y - 16}" width="496" height="32" fill="#f4f6f8"/>')
        f.text(18, y + 4, a, 12, bold=True)
        f.text(156, y + 4, b, 12)
        f.text(278, y + 4, c, 12, VOLT, True)
        f.text(504, y + 4, d, 12, MUTED, anchor="end")
    f.text(16, 612, "Wire to wire on a three-phase supply is √3 × one phase: 1.732 × 120 V = 208 V.", 12)
    f.text(16, 629, "(Voltages are RMS. Some shops have 480 V instead.)", 12, MUTED)
    return f


# ---------------------------------------------------------------------------- the SPARK's six switches

STEPS = [("A", "B"), ("A", "C"), ("B", "C"), ("B", "A"), ("C", "A"), ("C", "B")]


def inverter():
    f = Fig("motor/motor-inverter.svg", "inv", "Inside the controller: six switches",
            "Each motor wire joins to battery + (top switch), battery − (bottom switch), or neither.", 604,
            "Animated. A 12 volt battery feeds two rails. Between them stand three pairs of electronic switches, one pair for each "
            "motor wire, A, B and C, and the wires go to three coils joined at one point inside the motor. One top switch and "
            "one bottom switch of different pairs close at a time: current runs from battery plus through the top switch into "
            "one coil, through the joint, back out of another coil and the bottom switch to battery minus. The six pairings follow "
            "one another: A to B, A to C, B to C, B to A, C to A, C to B. Below, PWM: a switch turns on and off 20,000 times a "
            "second, once every 50 microseconds. On a quarter of the time the wire averages 3 volts, half 6 volts, three quarters 9 volts.")
    dur, top, bot = 12.0, 84, 296
    legs, nodes = {"A": 130, "B": 200, "C": 270}, {"A": 160, "B": 190, "C": 220}
    bx = 44
    f.line(bx, top, legs["C"], top, INK, 2)
    f.line(bx, bot, legs["C"], bot, INK, 2)
    f.line(bx, top, bx, 182, INK, 2)
    f.line(bx, 198, bx, bot, INK, 2)
    f.line(bx - 15, 183, bx + 15, 183, INK, 2.5)
    f.line(bx - 8, 197, bx + 8, 197, INK, 6)
    f.text(bx + 20, 187, "+", 13, bold=True)
    f.text(bx + 20, 203, "−", 13, bold=True)
    f.text(bx + 8, 222, "12 V DC", 12, VOLT, True)
    neutral = 456
    f.add('<rect x="340" y="104" width="150" height="166" rx="14" fill="#f4f6f8" stroke="#b0b8c0" stroke-width="1.5"/>')
    f.text(415, 124, "the motor's coils", 12, MUTED, anchor="middle")
    f.text(415, 250, "joined inside", 12, MUTED, anchor="middle")
    f.text(415, 264, "the motor", 12, MUTED, anchor="middle")
    f.text(200, 74, "the SPARK's six switches", 12, MUTED, anchor="middle")
    coil = lambda y: (f"M340 {y}H372" + "a7 7 0 0 1 14 0" * 4 + f"H{neutral}")  # noqa: E731
    ts, bs = (100, 128), (252, 280)          # each switch's contacts
    # The path the current takes, step by step, under everything else.
    for k, (p, q) in enumerate(STEPS):
        c = f.during(f"p{k}", k, 6, dur)
        px, py, qx, qy = legs[p], nodes[p], legs[q], nodes[q]
        go = f"M{bx} 182V{top}H{px}V{py}H{neutral}V190"
        back = f"M{neutral} 190V{qy}H{qx}V{bot}H{bx}V198"
        f.add(f'<g class="{c}"><path d="{go}" fill="none" stroke="{AMP_IN}" stroke-width="8" stroke-opacity="0.45" stroke-linejoin="round"/>'
              f'<path d="{back}" fill="none" stroke="{AMP_OUT}" stroke-width="8" stroke-opacity="0.45" stroke-linejoin="round"/></g>')
    for k, x in legs.items():
        y = nodes[k]
        f.path_([(x, top), (x, ts[0])], INK, 2)
        f.path_([(x, ts[1]), (x, bs[0])], INK, 2)
        f.path_([(x, bs[1]), (x, bot)], INK, 2)
    for k, x in legs.items():
        y = nodes[k]
        for other, ox in legs.items():       # a gap where it passes over a later pair
            if ox > x:
                f.line(ox - 6, y, ox + 6, y, "#ffffff", 7)
        f.path_([(x, y), (340, y)], INK, 2)
        f.add(f'<circle cx="{x}" cy="{y}" r="3.5" fill="{INK}"/>')
        f.add(f'<path d="{coil(y)}" fill="none" stroke="{INK}" stroke-width="2"/>')
        f.add(f'<rect x="306" y="{y - 9}" width="18" height="18" rx="4" fill="#ffffff" stroke="{GRAY}"/>')
        f.text(315, y + 4.5, k, 13, INK, True, "middle")
    f.line(neutral, nodes["A"], neutral, nodes["C"], INK, 2)
    f.add(f'<circle cx="{neutral}" cy="190" r="4" fill="{INK}"/>')
    for k, x in legs.items():
        for side, (y0, y1), idx in (("t", ts, 0), ("b", bs, 1)):
            on = [i for i, s in enumerate(STEPS) if s[idx] == k]
            fr = [(100 * i / 6, 1 if i in on else 0) for i in range(6)]
            for state, val in (("on", 1), ("off", 0)):
                c = f.anim(f"{side}{k.lower()}-{state}", f"opacity: {int(fr[0][1] == val)};", [(p, f"opacity: {int(v == val)};") for p, v in fr], dur, step=True)
                x2, col, w = (x, GREEN, 4) if val else (x + 12, MUTED, 2)
                f.add(f'<line class="{c}" x1="{x}" y1="{y1}" x2="{x2}" y2="{y0 + (0 if val else 3)}" stroke="{col}" stroke-width="{w}" stroke-linecap="round"/>')
            for y in (y0, y1):
                f.add(f'<circle cx="{x}" cy="{y}" r="3" fill="#ffffff" stroke="{INK}" stroke-width="1.5"/>')
    for k, (p, q) in enumerate(STEPS):
        f.text(16, 326, f'Step {k + 1} of 6: <tspan fill="{AMP_IN}">in through {p}</tspan>, <tspan fill="{AMP_OUT}">back out through {q}</tspan>.'
               f' {({"A", "B", "C"} - {p, q}).pop()} is joined to neither.', 13, INK, True, cls=f.during(f"s{k}", k, 6, dur))
    f.line(16, 342, 504, 342, LINE)
    f.text(16, 364, "PWM: how switches that are only on or off make any voltage", 14, bold=True)
    f.text(16, 382, "A SPARK MAX switches 20,000 times a second: one on-and-off every 50 µs.", 12, MUTED)
    x0, per, lo, hi = 56, 48, 492, 408
    f.line(x0, hi - 8, x0, lo, INK)
    f.line(x0, lo, x0 + 9 * per, lo, INK)
    for v in (0, 12):
        y = lo - (lo - hi) * v / 12
        f.text(x0 - 7, y + 4, f"{v} V", 12, MUTED, anchor="end")
        f.line(x0 - 4, y, x0, y)
    pts = [(x0, lo)]
    for n in range(9):
        duty, a = (0.25, 0.5, 0.75)[n // 3], x0 + n * per
        pts += [(a, hi), (a + duty * per, hi), (a + duty * per, lo), (a + per, lo)]
    f.path_(pts, VOLT, 2, "none")
    for g, duty in enumerate((0.25, 0.5, 0.75)):
        a, y = x0 + 3 * g * per, lo - (lo - hi) * duty
        f.line(a, y, a + 3 * per, y, AMP_IN, 3, 'stroke-dasharray="7 4"')
        f.text(a + 1.5 * per, lo + 18, f"on {duty * 100:.0f}% of the time", 12, anchor="middle")
        f.text(a + 1.5 * per, lo + 34, f"averages {12 * duty:.0f} V", 12, AMP_IN, True, "middle")
    f.line(16, 540, 504, 540, LINE)
    f.text(16, 561, "Volts go down, so amps go up: power in = power out (less a little heat).", 13)
    f.text(16, 579, "At 50%: 30 A from the battery × 12 V = 360 W = 60 A in the motor × 6 V.", 13, bold=True)
    f.text(16, 596, "The coils smooth the chopping: their current barely ripples.", 12, MUTED)
    return f


def dq(wave, x):
    """The three currents seen from the magnet at electrical angle ``x``: (d, along it; q, across it), in amps."""
    magnet = x - 60 - 90                 # from A's axis: a quarter turn behind the smooth field, which is on A at 60°
    turns = {"A": 0, "B": 120, "C": 240}
    return (2 / 3 * sum(wave(p, x)[1] * cos(magnet - a) for p, a in turns.items()),
            -2 / 3 * sum(wave(p, x)[1] * sin(magnet - a) for p, a in turns.items()))


DUTY_SWING = 40.0        # percent either side of 50


def duty(phase, x):
    """How much of the time each wire's top switch is on under FOC, percent."""
    return 50 + DUTY_SWING * smooth(phase, x)[1] / AMPS


def foc_loop():
    f = Fig("motor/motor-foc-loop.svg", "flp", "How FOC works: three waves become two steady numbers",
            "The controller goes round this loop thousands of times a second.", 720,
            "Animated. Four boxes in a loop: measure the three currents and the magnet's angle; turn them into the magnet's view, "
            "d along the magnet and q across it; correct, pushing q to the 40 amps wanted and d to zero; turn back into three "
            "duty cycles for the switches. Below, four graphs through one electrical cycle with a cursor. One: the winding "
            "currents A, B and C, sine waves of 40 amps a third of a cycle apart. Two: the same currents seen from the magnet, "
            "q flat at 40 amps and d flat at zero. Three: how much of the time each wire's top switch is on, three waves "
            "between 10 and 90 percent. Four, for comparison, six-step in the magnet's view: q ripples between 40 and 46 amps and d swings "
            "between plus and minus 23 amps, six times a cycle.")
    dur, gx, gw = 12.0, 74, 426
    boxes = (("1. Measure", "currents A, B, C", "magnet's angle"), ("2. Turn to d, q", "as seen from", "the magnet"),
             ("3. Correct", "q to 40 A wanted", "d to 0"), ("4. Turn back", "a duty cycle for", "each wire"))
    for i, (a, b, c) in enumerate(boxes):
        x = 16 + 124 * i
        f.add(f'<rect x="{x}" y="60" width="112" height="62" rx="8" fill="#f4f6f8" stroke="{GRAY}" stroke-width="1.5"/>')
        on = f.anim(f"b{i}", f"opacity: {int(i == 0)};", [(p, f"opacity: {int(int(p / 6.25) % 4 == i)};") for p in [6.25 * k for k in range(16)]], dur, step=True)
        f.add(f'<rect class="{on}" x="{x}" y="60" width="112" height="62" rx="8" fill="#fff3c4" stroke="{INK}" stroke-width="2"/>')
        f.text(x + 56, 79, a, 13, INK, True, "middle")
        f.text(x + 56, 97, b, 12, MUTED, anchor="middle")
        f.text(x + 56, 113, c, 12, MUTED, anchor="middle")
        if i < 3:
            f.add(f'<path d="M{x + 113} 91h5v-4l6 4l-6 4v-4z" fill="{INK}" stroke="{INK}"/>')
    f.path_([(444, 122), (444, 136), (72, 136), (72, 126)], INK, 1.5)
    f.add(f'<path d="M68 128L72 122L76 128Z" fill="{INK}"/>')
    f.text(258, 151, "the motor answers, and the controller measures again", 12, MUTED, anchor="middle")
    xs = range(0, 361, 2)
    px = lambda x: gx + gw * x / 360  # noqa: E731
    cur = f.anim("cur", f"transform: translateX({gw / 12:.1f}px);", [(0, "transform: translateX(0px);"), (100, f"transform: translateX({gw}px);")], dur)

    def panel(top, h, title, lo, hi, ticks, unit):
        y = lambda v: top + 22 + (h - 22) * (hi - v) / (hi - lo)  # noqa: E731
        f.text(16, top + 10, title, 13, INK, True)
        f.line(gx, y(hi), gx, y(lo), INK)
        for v in ticks:
            f.line(gx, y(v), gx + gw, y(v), "#444444" if v == 0 else LINE, 1)
            f.text(gx - 6, y(v) + 4, (f"+{v}" if v > 0 and unit == " A" else f"−{-v}" if v < 0 else f"{v}") + unit, 12, MUTED, anchor="end")
        f.add(f'<line class="{cur}" x1="{gx}" y1="{y(hi):.1f}" x2="{gx}" y2="{y(lo):.1f}" stroke="{INK}" stroke-width="1.5"/>')
        return y

    y = panel(172, 116, "The three winding currents: always changing", -44, 44, (40, 0, -40), " A")
    for p, col in PHASE.items():
        f.path_([(px(x), y(smooth(p, x)[1])) for x in xs], col, 2.5)
        f.text(px({"A": 60, "B": 180, "C": 300}[p]), y(40) + 16, p, 13, col, True, "middle")
    y = panel(304, 92, "The same currents seen from the magnet: steady", -26, 50, (40, 0), " A")
    f.path_([(px(x), y(dq(smooth, x)[1])) for x in xs], GREEN, 3)
    f.path_([(px(x), y(dq(smooth, x)[0])) for x in xs], AMP_IN, 3)
    f.text(gx + gw - 4, y(40) + 16, "q, across the magnet: all of it makes torque", 12, GREEN, True, "end")
    f.text(gx + gw - 4, y(0) + 16, "d, along the magnet: none, so nothing wasted", 12, AMP_IN, True, "end")
    y = panel(412, 116, "What the switches do: each wire's time on battery +", 5, 95, (90, 50, 10), "%")
    for p, col in PHASE.items():
        f.path_([(px(x), y(duty(p, x))) for x in xs], col, 2.5)
        f.text(px({"A": 60, "B": 180, "C": 300}[p]), y(90) + 16, p, 13, col, True, "middle")
    f.line(16, 542, 504, 542, LINE)
    y = panel(552, 108, "For comparison, six-step seen from the magnet", -26, 50, (40, 0, -23), " A")
    six_x = [k * 60 + d for k in range(6) for d in (0, 10, 20, 30, 40, 50, 59.99)]
    f.path_([(px(x), y(dq(six, x)[1])) for x in six_x], GREEN, 2.5)
    f.path_([(px(x), y(dq(six, x)[0])) for x in six_x], AMP_IN, 2.5)
    f.text(gx + gw - 4, y(40) + 15, "q ripples: 40 to 46 A", 12, GREEN, True, "end")
    f.text(16, 685, "Six-step's d swings 23 A either way: it makes heat and no torque.", 13, AMP_IN, True)
    f.text(16, 706, "For the same average torque it heats the windings about 10% more. Drawn with ideal waves.", 12, MUTED)
    return f


# ---------------------------------------------------------------------------- commutation

AXIS = {"A": 90, "B": 210, "C": 330}          # each coil's axis, counterclockwise from the right
V_ON, EMF, AMPS = 6.0, 5.0, 40.0


def six(phase, x):
    """(volts across the winding, amps in it) at electrical angle ``x``, six-step, near full speed."""
    k = int(x // 60) % 6
    p, q = STEPS[k]
    if phase == p:
        return V_ON, AMPS
    if phase == q:
        return -V_ON, -AMPS
    u, rising = (x % 60) / 60, STEPS[(k + 1) % 6][0] == phase     # off: only the magnet's own voltage
    return (EMF * (2 * u - 1) if rising else EMF * (1 - 2 * u)), 0.0


def smooth(phase, x):
    """The same with sine waves, lined up so each wave's middle is the middle of its six-step block."""
    s = sin(x + 30 - {"A": 0, "B": 120, "C": 240}[phase])
    return V_ON * s, AMPS * s


def commutation(sine):
    wave = smooth if sine else six
    key = "csi" if sine else "csx"
    f = Fig("motor/motor-commutation-" + ("sine" if sine else "six") + ".svg", key,
            "Smooth commutation: the current turns with the magnet" if sine else "Six-step commutation: moving the current around",
            "End view of one magnet pair, and each winding's volts and amps through one electrical cycle.", 636,
            ("Animated. The coils A, B and C around the stator brighten and fade in turn, orange with current coming in and teal with it "
             "going back out, so a purple arrow, the coils' combined magnetic field, turns smoothly, always a quarter turn ahead of the "
             "magnet it pulls round. Below, a graph for each winding: volts from +6 to −6 and amps from +40 to −40 are sine waves in "
             "step with each other, and the B and C waves come a third and two thirds of a cycle after A's. The three currents always add to zero."
             if sine else
             "Animated. In each of six steps two of the three windings, A, B and C, carry current: orange coming in, teal going back out, "
             "and the third is off. The purple arrow, the coils' combined magnetic field, jumps 60 degrees each step, staying 60 to 120 "
             "degrees ahead of the magnet it pulls round. Below, a graph for each winding: the current is a block of +40 amps for two "
             "steps, off for one, −40 amps for two, off for one; the voltage is +6, then slides down through zero while the winding "
             "is off, then −6, then slides back up. B does the same a third of a cycle after A, and C a third after B."))
    dur, cx, cy = 12.0, 112, 168
    vec = lambda x: math.degrees(math.atan2(sum(wave(p, x)[1] * sin(a) for p, a in AXIS.items()),  # noqa: E731
                                            sum(wave(p, x)[1] * cos(a) for p, a in AXIS.items())))
    # The magnet's north, 90° behind the smooth field, turning counterclockwise.
    north = lambda x: vec0 + x - 90  # noqa: E731
    vec0 = math.degrees(math.atan2(sum(smooth(p, 0)[1] * sin(a) for p, a in AXIS.items()),
                                   sum(smooth(p, 0)[1] * cos(a) for p, a in AXIS.items())))
    start = 30.0                                                # the still picture: the middle of step 1
    f.add(f'<g transform="translate({cx} {cy})">')
    f.add(f'<circle r="88" fill="none" stroke="{GRAY}" stroke-width="14"/><circle r="95" fill="none" stroke="#444444"/><circle r="81" fill="none" stroke="#444444"/>')
    for p, a in AXIS.items():
        cols = []
        for sign, col, nm in ((1, AMP_IN, "i"), (-1, AMP_OUT, "o")):
            lvl = lambda x: max(0.0, sign * wave(p, x)[1] / AMPS)  # noqa: E731,B023
            fr = [(100 * x / 360, f"opacity: {lvl(x % 360 if x < 360 else 359.99 if not sine else 360):.3f};") for x in range(0, 361, 10 if sine else 60)]
            cols.append((f.anim(nm + p, f"opacity: {lvl(start):.3f};", fr, dur, step=not sine), col))
        for turn in (0, 180):
            f.add(f'<g transform="rotate({-(a + turn)})"><rect x="55" y="-15" width="26" height="30" rx="4" fill="#eef1f4" stroke="#444444"/>'
                  + "".join(f'<rect class="{c}" x="55" y="-15" width="26" height="30" rx="4" fill="{col}"/>' for c, col in cols) + "</g>")
    turn = lambda x: f"transform: rotate({-north(x):.2f}deg);"  # noqa: E731
    box = "transform-box: view-box; transform-origin: 0 0; "
    rot = f.anim("rot", box + turn(start), [(0, turn(0)), (100, turn(360))], dur)
    f.add(f'<g class="{rot}"><path d="M0 -47A47 47 0 0 1 0 47Z" fill="#f4c7c3" stroke="#444444"/><path d="M0 47A47 47 0 0 1 0 -47Z" fill="#c5d7f2" stroke="#444444"/>'
          '<path d="M-30 -1.5L30 -1.5L30 -6L40 0L30 6L30 1.5L-30 1.5Z" fill="#222222"/></g>')
    for nm, off, col in (("N", 0, "#c62828"), ("S", 180, "#1f5fbf")):
        at = lambda x: f"transform: translate({26 * cos(north(x) + off + 28):.1f}px, {-26 * sin(north(x) + off + 28) + 5:.1f}px);"  # noqa: E731,B023
        c = f.anim("t" + nm, at(start), [(100 * x / 360, at(x)) for x in range(0, 361, 15)], dur)
        f.add(f'<text class="{c}" font-size="14" font-weight="700" fill="{col}" text-anchor="middle">{nm}</text>')
    if sine:
        fr = [(0, f"transform: rotate({-vec0:.2f}deg);"), (100, f"transform: rotate({-vec0 - 360:.2f}deg);")]
        fld = f.anim("fld", box + f"transform: rotate({-vec0 - start:.2f}deg);", fr, dur)
    else:
        v1 = vec(30)
        fld = f.anim("fld", box + f"transform: rotate({-v1:.2f}deg);", [(100 * k / 6, f"transform: rotate({-v1 - 60 * k:.2f}deg);") for k in range(6)], dur, step=True)
    f.add(f'<g class="{fld}"><path d="M0 -4L40 -4L40 -11L54 0L40 11L40 4L0 4Z" fill="{FIELD}" fill-opacity="0.75"/></g><circle r="4" fill="#444444"/>')
    for p, a in AXIS.items():
        for turn_ in (0, 180):
            x, y = 68 * cos(a + turn_), -68 * sin(a + turn_) + 5
            f.add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="14" font-weight="700" fill="{INK}" stroke="#ffffff" stroke-width="3" paint-order="stroke" text-anchor="middle">{p}</text>')
    f.add("</g>")
    kx = 232
    f.text(kx, 78, "Coils (still). Opposite coils are the same winding.", 12, MUTED)
    for i, (col, s) in enumerate(((AMP_IN, "current in from the " + ("controller" if sine else "SPARK")), (AMP_OUT, "current going back out"), ("#eef1f4", "off"))):
        f.add(f'<rect x="{kx}" y="{90 + 20 * i}" width="14" height="14" rx="3" fill="{col}" stroke="#444444"/>')
        f.text(kx + 21, 102 + 20 * i, s, 12)
    f.add(f'<path d="M{kx} 156h10v-4l8 7l-8 7v-4h-10z" fill="{FIELD}" fill-opacity="0.75"/>')
    f.text(kx + 24, 163, "the coils' magnetic field, added up", 12)
    f.add(f'<path d="M{kx} 178h10v-3l8 4.500l-8 4.500v-3h-10z" fill="{INK}"/>')
    f.text(kx + 24, 183, "the magnet (rotor), pulled round after it", 12)
    if sine:
        f.text(kx, 215, "The field stays 90° ahead of the magnet:", 13, bold=True)
        f.text(kx, 233, "all pull, no wasted current, no ripple.", 13)
        f.text(kx, 251, "This is what FOC does.", 13)
    else:
        for k, (p, q) in enumerate(STEPS):
            c = f.during(f"n{k}", k, 6, dur)
            f.text(kx, 215, f'Step {k + 1}: <tspan fill="{AMP_IN}">in {p}</tspan>, <tspan fill="{AMP_OUT}">out {q}</tspan>, {({"A", "B", "C"} - {p, q}).pop()} off', 15, INK, True, cls=c)
        f.text(kx, 235, "The Hall sensors tell the SPARK when the", 12)
        f.text(kx, 251, "magnet has turned enough for the next step.", 12)
    # One graph a winding: amps as filled blocks, volts as a line.
    gx, gw, rh = 62, 438, 88
    top = 306
    f.line(16, 268, 504, 268, LINE)
    f.line(gx, 287, gx + 22, 287, VOLT, 3)
    f.text(gx + 28, 291, "volts across the winding", 12, VOLT, True)
    f.add(f'<rect x="{gx + 196}" y="280" width="11" height="13" fill="{AMP_IN}" fill-opacity="0.45"/><rect x="{gx + 207}" y="280" width="11" height="13" fill="{AMP_OUT}" fill-opacity="0.45"/>')
    f.text(gx + 224, 291, "amps in it, in (+) or back out (−)", 12, INK, True)
    end = top + 3 * rh
    for k in range(7):
        f.line(gx + gw * k / 6, top, gx + gw * k / 6, end, LINE if 0 < k < 6 else INK, 1, 'stroke-dasharray="3 3"' if 0 < k < 6 else "")
        f.text(gx + gw * k / 6, end + 15, f"{60 * k}°", 12, MUTED, anchor="middle")
    vs, as_ = 33 / 6, 26 / 40
    xs = [x / 2 for x in range(0, 721)]
    for n, p in enumerate("ABC"):
        mid = top + rh * n + rh / 2
        if n:
            f.line(gx, top + rh * n, gx + gw, top + rh * n, LINE)
        f.text(24, mid + 6, p, 18, INK, True, "middle")
        f.text(gx - 5, mid - 33 + 5, "+6 V", 12, VOLT, anchor="end")
        f.text(gx - 5, mid + 33 + 3, "−6 V", 12, VOLT, anchor="end")
        px = lambda x: gx + gw * x / 360  # noqa: E731
        at_ = lambda x: wave(p, min(x, 359.999) if not sine else x)  # noqa: E731,B023
        for sign, col in ((1, AMP_IN), (-1, AMP_OUT)):
            pts = [(px(x), mid - max(0.0, sign * at_(x)[1]) * sign * as_) for x in xs]
            f.path_([(gx, mid)] + pts + [(gx + gw, mid)], "none", 0, col, 'fill-opacity="0.45"')
        lab = {"A": 60, "B": 180, "C": 300}[p]            # the middle of its current
        f.text(px(lab), mid - 8, "+40 A", 12, INK, True, "middle")
        lab2 = (lab + 180) % 360
        f.text(px(lab2) if lab2 else px(18), mid + 17, "−40 A", 12, INK, True, "middle")
        f.line(gx, mid, gx + gw, mid, "#444444", 1)
        f.path_([(px(x), mid - at_(x)[0] * vs) for x in xs], VOLT, 2.5)
    cur = f.anim("cur", f"transform: translateX({gw * start / 360:.1f}px);", [(0, "transform: translateX(0px);"), (100, f"transform: translateX({gw}px);")], dur)
    f.add(f'<line class="{cur}" x1="{gx}" y1="{top}" x2="{gx}" y2="{end}" stroke="{INK}" stroke-width="2"/>')
    if sine:
        f.text(16, end + 40, "Add the three currents at any instant: always 0. What goes in must come back out.", 12)
    else:
        f.text(16, end + 40, "While a winding is off, the magnet sweeping past still makes a voltage in it: the back-EMF.", 12)
    f.text(16, end + 58, "A 7-pole-pair motor goes through this 7 times a turn: 350 times a second at 3,000 rpm.", 12, MUTED)
    return f


def figures():
    return dc_ac(), three_phase(), inverter(), commutation(False), commutation(True), foc_loop()


def main(root):
    for f in figures():
        f.write(root)
        print("wrote", f.path)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tools/slothtune/web/img")
