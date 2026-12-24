"""Lesson drawings for work and power, momentum, springs, curves, center of mass, moment of inertia and
tipping (Stuart 12-24). Every number is worked out in ``numbers()``; the drawings and the test of the
lessons' text both read it. House style: 520 wide, white, Segoe UI, text 12 px or more. These play once
and hold the finished picture, which is also what prefers-reduced-motion shows.
Usage: py -3.12 tools/dev/lessonfigs_physics.py tools/slothtune/web/img"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lessonfigs_phases import INK, LINE, MUTED, Fig  # noqa: E402

BLUE, ORANGE, GREEN, RED = "#1565c0", "#e65100", "#2e7d32", "#c62828"
STEEL, PALE = "#90a4ae", "#eceff1"
LB, IN, G = 0.45359237, 0.0254, 9.80665      # kg, m, m/s^2
LBF, FT = LB * G, 12 * IN                    # N, m
G_FT = 32.2                                  # ft/s^2, as the lessons say it


def numbers():
    """Every number the seven lessons and their drawings use, from their round starting values."""
    n = {}
    m = 125 * LB
    # work and power: a 125 lb robot climbs 2 ft
    n["climb_j"] = 125 * LBF * 2 * FT
    n["climb_w1"], n["climb_w5"] = n["climb_j"] / 1, n["climb_j"] / 5
    n["climb_elec"] = n["climb_w1"] / 0.7
    n["climb_amps"] = n["climb_elec"] / 12
    n["spool_nm"] = 125 * LBF * 0.5 * IN             # a 1 in diameter spool: half of it is the lever arm
    n["spool_rads"] = 2 * FT / (0.5 * IN)
    n["cart_ftlb"] = 20 * 10 * math.cos(math.radians(60))
    # momentum: the same robot at 10 ft/s
    v = 10 * FT
    n["p"], n["ke"] = m * v, 0.5 * m * v * v
    for k, d in (("bumper", 2 * IN), ("bare", 0.25 * IN), ("brake", 2.5 * FT)):
        n[k + "_s"] = 2 * d / v                      # a steady force stops it in twice distance / speed
        n[k + "_n"] = n["p"] / n[k + "_s"]
        n[k + "_lb"] = n[k + "_n"] / LBF
    n["ke_after"] = 0.5 * 2 * m * (v / 2) ** 2
    n["ball_p"] = 0.27 * 30 * FT
    n["recoil_ft"] = n["ball_p"] / m / FT
    # springs
    n["spring_lb"], n["spring_inlb"] = 10 * 4, 0.5 * 10 * 4 ** 2
    n["spring_j"] = n["spring_inlb"] * LBF * IN
    n["bounce_hz"] = math.sqrt(10 * LBF / IN / (10 * LB)) / (2 * math.pi)
    # around a curve: 10 ft/s on a circle 8 ft in diameter, grip 1.1
    n["curve_a"] = 10 ** 2 / 4
    n["curve_n"] = m * n["curve_a"] * FT
    n["curve_lb"] = n["curve_n"] / LBF
    n["grip_a"] = 1.1 * G_FT
    n["curve_vmax"] = math.sqrt(n["grip_a"] * 4)
    n["curve_left"] = math.sqrt(n["grip_a"] ** 2 - n["curve_a"] ** 2)
    n["lap_s"] = math.pi * 8 / 10
    # center of mass: base 75 lb at 4 in, upper frame 35 lb at 18 in, carriage 15 lb at 15 or 40 in
    n["com_low"] = (75 * 4 + 35 * 18 + 15 * 15) / 125
    n["com_high"] = (75 * 4 + 35 * 18 + 15 * 40) / 125
    n["arm_com"] = (6 * 12 + 4 * 26) / 10
    n["arm_inlb"] = 10 * n["arm_com"]
    n["scale_in"] = 24 * 75 / 125
    # moment of inertia: two 5 lb weights, 3, 6 or 12 in from the axle, twisted with 1 N*m
    si = LB * IN * IN
    for r in (3, 6, 12):
        n[f"i{r}"] = 2 * 5 * r * r
        n[f"i{r}_si"] = n[f"i{r}"] * si
        n[f"alpha{r}"] = 1 / n[f"i{r}_si"]
    n["turn_s"] = math.sqrt(2 * 2 * math.pi / n["alpha6"])           # the far pair's first whole turn
    n["near_turns"] = 0.5 * n["alpha3"] * n["turn_s"] ** 2 / (2 * math.pi)
    n["block"] = 125 * (28 ** 2 + 28 ** 2) / 12
    n["block_si"] = n["block"] * si
    n["battery"] = 13 * 12 ** 2
    # tipping: 24 in between the wheels, center of mass in the middle
    for k in ("low", "high"):
        n["tip_g_" + k] = 12 / n["com_" + k]
        n["tip_" + k] = n["tip_g_" + k] * G_FT
        n["ramp_" + k] = math.degrees(math.atan(12 / n["com_" + k]))
    n["arm_shift"] = 10 * 24 / 125
    n["shift_lb"] = 125 * 20 / G_FT * n["com_high"] / 24
    return n


N = numbers()


def c(x, d=0):
    return f"{x:,.{d}f}"


class Once(Fig):
    """A drawing that plays once and holds: the base state is the finished picture."""

    def __init__(self, key, title, sub, h, desc, dur):
        super().__init__(f"physics/{key}.svg", key.replace("phys_", "p-").replace("_", "-"), title, sub, h,
                         "Animated, plays once and holds. " + desc)
        self.dur = dur

    def anim(self, name, base, frames, dur=None, step=False):
        n = f"{self.key}-{name}"
        frames = [(100 * t / self.dur, s) for t, s in frames]
        if frames[0][0] > 0:
            frames.insert(0, (0, frames[0][1]))
        if frames[-1][0] < 100:
            frames.append((100, frames[-1][1]))
        kf = " ".join(f"{p:.3f}% {{ {s} }}" for p, s in frames)
        self.css.append(f".{n} {{ {base} animation: {n} {self.dur:g}s linear 1 both; }}\n@keyframes {n} {{ {kf} }}")
        return n

    def fade(self, name, at):
        return self.anim(name, "opacity: 1;", [(at, "opacity: 0;"), (at + 0.5, "opacity: 1;")])

    def grow(self, name, x, y, axis, t0, t1, start=0.0, curve=lambda u: u):
        """Scaled from ``start`` to full size about (x, y)."""
        s = [(t0 + (t1 - t0) * i / 10, f"transform: scale{axis}({start + (1 - start) * curve(i / 10):.4f});") for i in range(11)]
        return self.anim(name, f"transform-origin: {x:g}px {y:g}px;", s)

    def group(self, cls):
        self.add(f'<g class="{cls}">')

    def end(self):
        self.add("</g>")

    def rect(self, x, y, w, h, fill, stroke="none", sw=1.5, rx=0, extra=""):
        self.add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx:g}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:g}" {extra}/>')

    def circle(self, x, y, r, fill, stroke="none", sw=1.5):
        self.add(f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:g}"/>')

    def arrow(self, x1, y1, x2, y2, color, w=3):
        a = math.atan2(y2 - y1, x2 - x1)
        s = 4 + 2 * w
        bx, by = x2 - s * math.cos(a), y2 - s * math.sin(a)
        self.line(x1, y1, bx, by, color, w)
        px, py = -math.sin(a) * s * 0.5, math.cos(a) * s * 0.5
        self.add(f'<path d="M{x2:.1f} {y2:.1f}L{bx + px:.1f} {by + py:.1f}L{bx - px:.1f} {by - py:.1f}Z" fill="{color}"/>')

    def com(self, x, y, r=9):
        """The center-of-mass mark: a circle in four quarters, two of them black."""
        self.circle(x, y, r, "#ffffff", INK, 1.8)
        self.add(f'<path d="M{x:g} {y:g}V{y - r:g}A{r} {r} 0 0 1 {x + r:g} {y:g}ZM{x:g} {y:g}V{y + r:g}A{r} {r} 0 0 1 {x - r:g} {y:g}Z" fill="{INK}"/>')

    def base(self, x, y, w=120, bumper=RED):
        """A drivebase from the side: ``x`` is the middle, ``y`` the floor."""
        self.rect(x - w / 2 - 14, y - 32, w + 28, 20, bumper, rx=4)
        for s in (-1, 1):
            self.circle(x + s * w / 2, y - 9, 9, "#37474f", INK)


# ------------------------------------------------------------------------- force, work and power

def work_power():
    f = Once("phys_work", "The same work, fast or slow", "Two 125 lb robots each climb 2 ft, one in 1 second and one in 5.", 432,
             f"Left: two robots climb 2 feet from a bar, one in 1 second, the other in 5. Right: each did the same work, 250 "
             f"foot-pounds or {c(N['climb_j'])} joules, but the fast one needed {c(N['climb_w1'])} watts and the slow one {c(N['climb_w5'])}. "
             "Bottom: work = force times distance; power = work divided by time.", 8)
    floor, up = 330, 100
    f.line(16, floor, 252, floor, INK, 2)
    f.line(24, 96, 244, 96, INK, 5)
    for i, (x, sec, col) in enumerate(((78, 1, ORANGE), (190, 5, BLUE))):
        g = f.anim(f"r{i}", "", [(1, f"transform: translate(0px, {up}px);"), (1 + sec, "transform: translate(0px, 0px);")])
        h = f.grow(f"rope{i}", x, 96, "Y", 1, 1 + sec, (floor - 50 - 96) / (floor - 50 - up - 96))
        f.group(h)
        f.line(x, 96, x, floor - 50 - up, "#546e7a", 2.5)
        f.end()
        f.group(g)
        f.rect(x - 36, floor - 50 - up, 72, 50, col, rx=5)
        f.text(x, floor - 20 - up, "125 lb", 13, "#ffffff", True, "middle")
        f.end()
        f.text(x, floor + 20, f"in {sec} second" + ("s" if sec > 1 else ""), 13, col, True, "middle")
    f.line(134, floor, 134, floor - up, MUTED, 1.2)
    for y in (floor, floor - up):
        f.line(129, y, 139, y, MUTED, 1.2)
    f.add(f'<rect x="120" y="{floor - 62}" width="28" height="18" fill="#ffffff"/>')
    f.text(134, floor - 48, "2 ft", 12, MUTED, anchor="middle")
    x0, wide = 284, 210
    for y, name, rows in ((86, "Work done", ((ORANGE, N["climb_j"], "J", 1), (BLUE, N["climb_j"], "J", 5))),
                          (224, "Power needed", ((ORANGE, N["climb_w1"], "W", 0), (BLUE, N["climb_w5"], "W", 0)))):
        f.text(x0, y, name, 14, bold=True)
        for i, (col, val, unit, sec) in enumerate(rows):
            w = wide * val / N["climb_j"]
            by = y + 12 + 38 * i
            f.rect(x0, by, wide, 28, PALE)
            cls = f.grow(f"w{i}", x0, by, "X", 1, 1 + sec) if sec else f.grow(f"p{i}", x0, by, "X", 6.2, 6.8)
            f.rect(x0, by, w, 28, col, extra=f'class="{cls}"')
            lab = f.fade(f"{'w' if sec else 'q'}l{i}", 1 + sec if sec else 6.8)
            inside = w > 80
            f.text(x0 + 10 if inside else x0 + w + 8, by + 19, f"{c(val)} {unit}", 13, "#ffffff" if inside else INK, True, cls=lab)
    f.text(x0, 190, "The same: the height is the same.", 12, MUTED)
    f.text(x0, 330, "Five times faster, five times the power.", 12, MUTED)
    f.line(16, 366, 504, 366, LINE)
    f.text(16, 390, f"Work = force × distance = 125 lb × 2 ft = 250 ft·lb ({c(N['climb_j'])} J)", 13, bold=True)
    f.text(16, 414, f"Power = work ÷ time = {c(N['climb_j'])} J ÷ 1 s = {c(N['climb_w1'])} W, or ÷ 5 s = {c(N['climb_w5'])} W", 13, bold=True)
    return f


# ------------------------------------------------------------------------- momentum and impulse

def momentum():
    f = Once("phys_momentum", "Momentum and impulse", "Mass × velocity. A crash shares it out; stopping it takes force × time.", 508,
             "Top: a 125 lb robot at 10 feet per second hits a standing 125 lb robot; they move on together at 5 feet per second, the "
             "same total momentum. Bottom, to scale: stopping that robot against a wall. With bumpers that squash 2 inches it takes "
             f"{c(N['bumper_s'] * 1000)} thousandths of a second and {c(N['bumper_lb'])} pounds; a bare frame that gives a quarter inch takes "
             f"{c(N['bare_s'] * 1000)} thousandths and {c(N['bare_lb'])} pounds. The two rectangles have the same area, the impulse.", 9)
    y = 150
    f.text(16, 72, "A crash: the total stays the same", 14, bold=True)
    f.line(16, y, 504, y, INK, 2)
    # 1.2 s at full speed, then together at half speed; 100 px a second at first
    a = f.anim("a", "", [(0.6, "transform: translate(-190px, 0px);"), (1.8, "transform: translate(-70px, 0px);"), (3.2, "transform: translate(0px, 0px);")])
    b = f.anim("b", "", [(1.8, "transform: translate(-70px, 0px);"), (3.2, "transform: translate(0px, 0px);")])
    for cls, x, col in ((a, 266, RED), (b, 358, BLUE)):
        f.group(cls)
        f.rect(x - 28, y - 58, 56, 30, PALE, INK)
        f.text(x, y - 38, "125 lb", 12, anchor="middle")
        f.base(x, y, 54, col)
        f.end()
    f.text(16, y + 22, "Before: 125 lb × 10 ft/s, and 125 lb standing still", 12)
    f.text(504, y + 22, "After: 250 lb × 5 ft/s", 12, bold=True, anchor="end", cls=f.fade("after", 3.2))
    f.text(16, y + 40, f"Momentum {c(N['p'])} kg·m/s before and after. Kinetic energy {c(N['ke'])} J before, {c(N['ke_after'])} J after: half went", 12, MUTED)
    f.text(16, y + 56, "into squashing bumpers, sound and heat.", 12, MUTED)
    f.line(16, 222, 504, 222, LINE)
    f.text(16, 246, "A stop: force × time = the momentum taken out", 14, bold=True)
    x0, y0 = 64, 470
    sx, sy = 270 / N["bumper_s"], 180 / N["bare_lb"]
    f.line(x0, y0, 470, y0, INK, 1.5)
    f.line(x0, y0, x0, 276, INK, 1.5)
    f.text(16, 270, "Force", 12, MUTED)
    f.text(470, y0 + 20, "time", 12, MUTED, anchor="end")
    for i, (k, col) in enumerate((("bare", RED), ("bumper", GREEN))):
        w, h = N[k + "_s"] * sx, N[k + "_lb"] * sy
        t0 = 4 + 2.2 * i
        x = x0 + 14 + 70 * i
        f.rect(x, y0 - h, w, h, col, extra=f'class="{f.grow(k, x, y0, "X", t0, t0 + (0.3 if i == 0 else 1.6))}"')
    f.group(f.fade("bl", 4.4))
    f.text(x0 + 60, 300, "Bare frame, gives 1/4 in", 13, RED, True)
    f.text(x0 + 60, 318, f"{c(N['bare_lb'])} lb for {c(N['bare_s'] * 1000)} ms", 13)
    f.end()
    f.group(f.fade("gl", 7.8))
    f.text(x0 + 150, 398, "Bumpers, squash 2 in", 13, GREEN, True)
    f.text(x0 + 150, 416, f"{c(N['bumper_lb'])} lb for {c(N['bumper_s'] * 1000)} ms", 13)
    f.text(x0 + 60, 350, "Same area, the same impulse:", 12, MUTED)
    f.text(x0 + 60, 366, "8 times longer, an eighth of the force.", 12, MUTED)
    f.end()
    f.text(x0 + 14, y0 + 20, "drawn to scale", 12, MUTED)
    return f


# ------------------------------------------------------------------------- springs

def springs():
    f = Once("phys_springs", "Springs: push grows with stretch", "This spring's k is 10 lb per inch: each inch takes 10 lb more.", 496,
             "Left: a spring with k = 10 pounds per inch is stretched 4 inches and pulls 40 pounds. Right: its force rises in a straight "
             f"line with stretch; the triangle under it is the stored energy, 80 inch-pounds or {c(N['spring_j'], 1)} joules. Bottom: a 15 lb elevator "
             "carriage held up by the motor alone takes 15 pounds; with constant-force springs pulling up 12 pounds the motor holds 3.", 8)
    top, rest, per = 84, 90, 26            # px: hook, relaxed length, one inch of stretch
    x, full = 90, 4 * per
    f.rect(40, top - 10, 100, 10, STEEL, INK)
    n, ln = 9, rest + full
    pts = [(x, top), (x, top + 0.06 * ln)] + [(x + (16 if i % 2 else -16), top + ln * (0.06 + 0.88 * (i + 0.5) / n)) for i in range(n)] + [(x, top + 0.94 * ln), (x, top + ln)]
    lin = [(1, 0.0), (4, 1.0)]
    g = f.anim("coil", f"transform-origin: {x}px {top}px;", [(t, f"transform: scaleY({(rest + full * u) / ln:.4f});") for t, u in lin])
    f.path_(pts, BLUE, 3, extra=f'class="{g}" vector-effect="non-scaling-stroke"')
    g = f.anim("hand", "", [(t, f"transform: translate(0px, {-full * (1 - u):g}px);") for t, u in lin])
    f.group(g)
    f.circle(x, top + ln + 5, 5, "#ffffff", INK, 2)
    f.arrow(x, top + ln + 10, x, top + ln + 46, ORANGE, 4)
    f.end()
    for i in range(5):
        yy = top + rest + per * i
        f.line(134, yy, 144, yy, MUTED, 1.2)
        f.text(150, yy + 4, f"{i} in" if i else "0, relaxed", 12, MUTED)
    f.text(x + 14, top + ln + 42, "40 lb", 13, ORANGE, True, cls=f.fade("f40", 4))
    x0, y0, w, h = 290, 284, 190, 170
    f.line(x0, y0, x0 + w + 14, y0, INK, 1.5)
    f.line(x0, y0, x0, y0 - h - 14, INK, 1.5)
    f.text(x0 - 30, 84, "Force, lb", 12, MUTED)
    f.text(x0 + w + 14, y0 + 34, "stretch, in", 12, MUTED, anchor="end")
    for i in range(1, 5):
        f.text(x0 + w * i / 4, y0 + 17, str(i), 12, MUTED, anchor="middle")
        f.text(x0 - 7, y0 - h * i / 4 + 4, str(10 * i), 12, MUTED, anchor="end")
        f.line(x0, y0 - h * i / 4, x0 + w, y0 - h * i / 4, LINE)
    clip = f.grow("area", x0, y0, "", 1, 4)
    f.add(f'<path class="{clip}" d="M{x0} {y0}L{x0 + w} {y0 - h}V{y0}Z" fill="#bbdefb"/>')
    f.path_([(x0, y0), (x0 + w, y0 - h)], BLUE, 3, extra=f'class="{f.grow("ln", x0, y0, "", 1, 4)}" vector-effect="non-scaling-stroke"')
    f.group(f.fade("en", 4.2))
    f.text(x0 + w - 8, y0 - 40, "½ × 10 × 4² = 80 in·lb", 12, bold=True, anchor="end")
    f.text(x0 + w - 8, y0 - 22, f"stored ({c(N['spring_j'], 1)} J)", 12, anchor="end")
    f.end()
    f.line(16, 344, 504, 344, LINE)
    f.text(16, 368, "Springs that carry the load: holding up a 15 lb carriage", 14, bold=True)
    s = 340 / 15
    for i, (name, parts) in enumerate((("Motor alone", ((15, ORANGE, "motor 15 lb"),)),
                                       ("With springs", ((12, BLUE, "constant-force springs 12 lb"), (3, ORANGE, "motor 3 lb"))))):
        by, xx = 382 + 44 * i, 116
        f.text(16, by + 20, name, 13)
        for j, (v, col, lab) in enumerate(parts):
            f.rect(xx, by, v * s, 30, col, extra=f'class="{f.grow(f"b{i}{j}", xx, by, "X", 5 + i + 0.6 * j, 5.5 + i + 0.6 * j)}"')
            small = v * s < 90
            f.text(xx + v * s / 2, by + (48 if small else 20), lab, 13 if not small else 12, INK if small else "#ffffff", True, "middle", cls=f.fade(f"l{i}{j}", 5.5 + i + 0.6 * j))
            xx += v * s
    return f


# ------------------------------------------------------------------------- around a curve

def curve():
    f = Once("phys_circular", "Going around a curve", "Turning is accelerating: the carpet must push toward the middle.", 440,
             f"Left, from above: a 125 lb robot goes once around a circle 8 feet in diameter at 10 feet per second, in {c(N['lap_s'], 1)} seconds. Its "
             f"velocity points along the circle; the carpet's push, {c(N['curve_lb'])} pounds, always points at the center. If the grip lets go it slides off "
             f"straight ahead. Right: the pull needed grows with speed squared and meets the grip limit, {c(N['grip_a'], 1)} feet per second squared, at "
             f"{c(N['curve_vmax'], 1)} feet per second.", 6)
    cx, cy, r = 134, 216, 84
    f.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{STEEL}" stroke-width="2" stroke-dasharray="5 5"/>')
    f.circle(cx, cy, 3.5, INK)
    f.line(cx, cy, cx - r * 0.707, cy + r * 0.707, MUTED, 1.2)
    f.text(cx - 26, cy + 14, "4 ft", 12, MUTED, anchor="end")
    f.line(cx + r, cy - 78, cx + r, 76, RED, 2, 'stroke-dasharray="6 5"')
    f.text(cx + r - 8, 82, "grip gone:", 12, RED, anchor="end")
    f.text(cx + r - 8, 97, "straight on", 12, RED, anchor="end")
    # the lap at the true speed: ends where it began, at the right of the circle
    lap = f.anim("lap", f"transform-origin: {cx}px {cy}px;", [(0.8, "transform: rotate(360deg);"), (0.8 + N["lap_s"], "transform: rotate(0deg);")])
    f.group(lap)
    f.rect(cx + r - 17, cy - 17, 34, 34, "#ffcdd2", RED, 3, rx=4)
    f.arrow(cx + r, cy - 17, cx + r, cy - 74, BLUE, 4)
    f.arrow(cx + r - 17, cy, cx + r - 62, cy, ORANGE, 4)
    f.end()
    f.text(16, 334, "Velocity: 10 ft/s, along the circle", 13, BLUE, True)
    f.text(16, 354, f"Push: {c(N['curve_lb'])} lb, toward the center", 13, ORANGE, True)
    x0, y0, w, h = 316, 316, 172, 210
    X, Y = lambda v: x0 + w * v / 14, lambda a: y0 - h * a / 50
    f.text(x0 - 34, 84, "Pull needed, ft/s²", 12, MUTED)
    f.line(x0, y0, x0 + w + 8, y0, INK, 1.5)
    f.line(x0, y0, x0, y0 - h - 8, INK, 1.5)
    for a in (10, 20, 30, 40, 50):
        f.text(x0 - 7, Y(a) + 4, str(a), 12, MUTED, anchor="end")
        f.line(x0, Y(a), x0 + w, Y(a), LINE)
    for v in (0, 5, 10):
        f.text(X(v), y0 + 17, str(v), 12, MUTED, anchor="middle")
    f.text(x0 + w + 8, y0 + 17, "ft/s", 12, MUTED, anchor="end")
    f.line(x0, Y(N["grip_a"]), x0 + w, Y(N["grip_a"]), RED, 2, 'stroke-dasharray="6 4"')
    f.text(x0 + 6, Y(N["grip_a"]) - 7, f"grip limit {c(N['grip_a'], 1)}", 12, RED, True)
    f.path_([(X(v / 4), Y((v / 4) ** 2 / 4)) for v in range(0, 57)], ORANGE, 3)
    f.group(f.fade("dot", 0.8 + N["lap_s"]))
    f.circle(X(10), Y(25), 6, "#ffffff", ORANGE, 3)
    f.text(X(10) - 10, Y(25) + 2, "10 ft/s: 25", 12, anchor="end")
    f.end()
    f.group(f.fade("max", 1.6 + N["lap_s"]))
    f.circle(X(N["curve_vmax"]), Y(N["grip_a"]), 6, RED, INK)
    f.end()
    f.text(x0 - 34, 354, f"Fastest: {c(N['curve_vmax'], 1)} ft/s on this circle", 13, RED, True, cls=f.fade("ml", 1.6 + N["lap_s"]))
    f.line(16, 376, 504, 376, LINE)
    f.text(16, 400, "Pull toward the center = speed² ÷ radius = 10² ÷ 4 = 25 ft/s²", 13, bold=True)
    f.text(16, 422, "The radius is half the diameter: 8 ft ÷ 2 = 4 ft. Twice the speed needs four times the pull.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- center of mass

def center_of_mass():
    f = Once("phys_com", "Center of mass: the balance point", "Raise a 15 lb carriage and the whole 125 lb robot's balance point rises.", 536,
             f"Top: a robot's side view with 75 lb of base at 4 inches, 35 lb of upper frame at 18 inches and a 15 lb carriage. As the carriage rises "
             f"from 15 to 40 inches, the center of mass rises from {c(N['com_low'], 2)} to {c(N['com_high'], 2)} inches. A table adds weight times height, 1,530, and "
             f"divides by 125 pounds. Bottom: an arm, a 6 lb tube centered at 12 inches with a 4 lb intake at 26 inches, balances on a point {c(N['arm_com'], 1)} inches "
             "from its pivot.", 7)
    x, fl, s = 92, 336, 5.6
    H = lambda h: fl - h * s  # noqa: E731
    f.line(16, fl, 250, fl, INK, 2)
    for dx in (-34, 34):
        f.line(x + dx, fl - 32, x + dx, H(46), "#78909c", 6)
    f.line(x - 37, H(46), x + 37, H(46), "#78909c", 6)
    f.base(x, fl, 24 * s * 0.8, BLUE)
    f.text(x, fl - 17, "75 lb", 12, "#ffffff", True, "middle")
    f.rect(x - 34, H(18) - 9, 68, 18, "#cfd8dc", INK)
    f.text(x, H(18) + 4, "35 lb", 12, bold=True, anchor="middle")
    move = lambda px, a, b: [(1, f"transform: translate(0px, {px:.1f}px);"), (4, "transform: translate(0px, 0px);")]  # noqa: E731
    f.group(f.anim("car", "", move(25 * s, 0, 0)))
    f.rect(x - 30, H(40) - 11, 60, 22, ORANGE, INK)
    f.text(x, H(40) + 4, "15 lb", 12, "#ffffff", True, "middle")
    f.end()
    f.line(x + 78, H(N["com_low"]), 212, H(N["com_low"]), MUTED, 1.2, 'stroke-dasharray="4 3"')
    f.group(f.anim("mark", "", move((N["com_high"] - N["com_low"]) * s, 0, 0)))
    f.line(x + 78, H(N["com_high"]), 200, H(N["com_high"]), INK, 1.2)
    f.com(212, H(N["com_high"]))
    f.end()
    f.text(228, H(N["com_high"]) - 1, f"{c(N['com_high'], 1)} in up", 12, bold=True, cls=f.fade("hi", 4))
    f.text(228, H(N["com_low"]) + 12, f"was {c(N['com_low'], 1)} in", 12, MUTED, cls=f.fade("lo", 4))
    tx = 318
    f.text(tx, 78, "Weight × height, carriage up", 13, bold=True)
    rows = (("Base", 75, 4), ("Upper frame", 35, 18), ("Carriage", 15, 40))
    for i, (name, w, h) in enumerate(rows):
        f.group(f.fade(f"t{i}", 4.2 + 0.4 * i))
        f.text(tx, 102 + 22 * i, name, 12)
        f.text(504, 102 + 22 * i, f"{w} × {h} = {w * h}", 12, anchor="end")
        f.end()
    f.line(tx, 156, 504, 156, INK, 1.2)
    f.group(f.fade("sum", 5.6))
    f.text(tx, 174, "Total, 125 lb", 12)
    f.text(504, 174, "1,530", 12, bold=True, anchor="end")
    f.text(tx, 200, f"1,530 ÷ 125 = {c(N['com_high'], 2)} in", 14, bold=True)
    f.end()
    f.line(16, 362, 504, 362, LINE)
    f.text(16, 386, "An arm balances at its center of mass", 14, bold=True)
    ax, ay, s = 60, 440, 12
    f.rect(ax, ay - 8, 24 * s, 12, "#cfd8dc", INK)
    f.rect(ax + 24 * s, ay - 19, 4 * s, 34, ORANGE, INK, rx=3)
    f.text(ax + 26 * s, ay + 2, "4 lb", 12, "#ffffff", True, "middle")
    f.circle(ax, ay - 2, 6, "#ffffff", INK, 2)
    f.text(ax, ay - 16, "pivot", 12, MUTED, anchor="middle")
    f.text(ax + 9 * s, ay - 16, "6 lb tube, middle at 12 in", 12, anchor="middle")
    bx = ax + N["arm_com"] * s
    f.com(bx, ay - 2, 8)
    f.add(f'<path d="M{bx:.1f} {ay + 7}L{bx - 13:.1f} {ay + 32}H{bx + 13:.1f}Z" fill="{GREEN}"/>')
    f.line(ax, ay + 18, bx - 16, ay + 18, MUTED, 1.2)
    f.line(ax, ay + 12, ax, ay + 24, MUTED, 1.2)
    f.add(f'<rect x="{ax + 70}" y="{ay + 9}" width="52" height="18" fill="#ffffff"/>')
    f.text(ax + 96, ay + 23, f"{c(N['arm_com'], 1)} in", 13, bold=True, anchor="middle")
    f.text(16, 498, f"(6 × 12 + 4 × 26) ÷ 10 = {c(N['arm_com'], 1)} in", 13, bold=True)
    f.text(16, 520, f"Held level, gravity twists it as if all 10 lb hung there: 10 × {c(N['arm_com'], 1)} = {c(N['arm_inlb'])} in·lb.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- moment of inertia

def inertia():
    f = Once("phys_inertia", "Moment of inertia: how hard to spin", "The same two 5 lb weights and the same twist, 1 N·m on each axle.", 510,
             "Top: two bars seen from above, each with two 5 lb weights. With the weights 3 inches from the axle the moment of inertia is 90 "
             "pound-inches squared; at 6 inches, 360. The same twist for the same time turns the first 4 whole turns and the second 1. Bottom: "
             "bars comparing the moment of inertia of four shapes of the same mass: a ring m R squared, a disk one half m R squared, a rod about "
             "its end one third m L squared, a rod about its middle one twelfth m L squared.", 8)
    t0, t1 = 1.0, 7.0
    for i, (x, r, turns, col) in enumerate(((136, 3, 4, BLUE), (384, 6, 1, ORANGE))):
        cy, s = 172, 13
        f.add(f'<circle cx="{x}" cy="{cy}" r="{r * s}" fill="none" stroke="{LINE}" stroke-width="1.5" stroke-dasharray="4 4"/>')
        fr = [(t0 + (t1 - t0) * k / 24, f"transform: rotate({360 * turns * (k / 24) ** 2:.1f}deg);") for k in range(25)]
        f.group(f.anim(f"s{i}", f"transform-origin: {x}px {cy}px;", fr))
        f.rect(x - 7 * s, cy - 3, 14 * s, 6, "#b0bec5", INK, 1)
        for sg in (-1, 1):
            f.circle(x + sg * r * s, cy, 14, col, INK)
            f.text(x + sg * r * s, cy + 4, "5", 12, "#ffffff", True, "middle")
        f.end()
        f.circle(x, cy, 5, "#ffffff", INK, 2)
        f.text(x, 74, f"{r} in from the axle", 13, bold=True, anchor="middle")
        f.text(x, 284, f"I = 2 × 5 × {r}² = {N[f'i{r}']} lb·in²", 13, col, True, "middle")
        f.text(x, 304, f"{turns} turn" + ("s" if turns > 1 else ""), 14, bold=True, anchor="middle", cls=f.fade(f"n{i}", t1))
    f.text(260, 326, f"Both after {c(N['turn_s'], 2)} s of the same twist, shown about 5 times slower.", 12, MUTED, anchor="middle")
    f.line(16, 342, 504, 342, LINE)
    f.text(16, 366, "The same mass in other shapes", 14, bold=True)
    f.text(504, 366, "R = half the diameter, L = length", 12, MUTED, anchor="end")
    for i, (name, form, v) in enumerate((("Ring, all at the rim", "m R²", 1), ("Solid disk", "½ m R²", 1 / 2),
                                        ("Rod, turning on its end", "⅓ m L²", 1 / 3), ("Rod, about its middle", "1/12 m L²", 1 / 12))):
        y = 380 + 31 * i
        f.text(16, y + 16, name, 13)
        f.rect(178, y, 240 * v, 22, [ORANGE, ORANGE, BLUE, BLUE][i], extra=f'class="{f.grow(f"b{i}", 178, y, "X", 1 + 0.3 * i, 1.6 + 0.3 * i)}"')
        f.text(178 + 240 * v + 8, y + 16, form, 13, bold=True)
    return f


# ------------------------------------------------------------------------- tipping

def tipping():
    f = Once("phys_tipping", "Will it tip or will it slide?", "The same robot speeding up to the right, its elevator down, then up.", 500,
             f"Left: with the elevator down the center of mass is {c(N['com_low'], 1)} inches up, and it would take {c(N['tip_g_low'], 2)} g to tip; the wheels slide "
             f"first, at 1.1 g. Right: with the elevator up the center of mass is {c(N['com_high'], 1)} inches up and it tips at {c(N['tip_g_high'], 2)} g, before the "
             "wheels slide, so the front wheels lift. Bottom: bars of the two tipping points against the grip limit of 1.1 g.", 6)
    fl, s = 300, 4.2
    for i, (x, k, top, col) in enumerate(((128, "low", 15, GREEN), (384, "high", 40, RED))):
        H = lambda h: fl - h * s  # noqa: E731
        hw, h = 12 * s, N["com_" + k]
        f.line(x - 112, fl, x + 112, fl, INK, 2)
        if i:       # tips back about the back wheel's contact
            g = f.anim("tip", f"transform: rotate(-14deg); transform-origin: {x - hw:g}px {fl}px;",
                       [(1.5, "transform: rotate(0deg);")] + [(1.5 + 0.25 * j, f"transform: rotate({-14 * (j / 6) ** 2:.2f}deg);") for j in range(1, 7)])
        else:
            g = f.anim("slide", "", [(1.5, "transform: translate(-16px, 0px);"), (3.5, "transform: translate(0px, 0px);")])
        f.group(g)
        for dx in (-16, 16):
            f.line(x + dx, fl - 30, x + dx, H(44), "#78909c", 5)
        f.line(x - 18, H(44), x + 18, H(44), "#78909c", 5)
        f.rect(x - 24, H(top) - 9, 48, 18, ORANGE, INK)
        f.base(x, fl, 2 * hw, BLUE)
        f.path_([(x - hw, fl), (x, H(h)), (x, fl)], INK, 1.5, extra='stroke-dasharray="4 3"')
        f.com(x, H(h), 8)
        f.end()
        if not i:
            f.group(f.fade("skid", 2))
            for d in (0, 10, 20):
                f.line(x - hw - 24 - d, fl - 6 - d / 4, x - hw - 15 - d, fl - 6 - d / 4, MUTED, 2)
            f.end()
        f.text(x, 76, ("Elevator down" if i == 0 else "Elevator up") + f": {c(h, 1)} in up", 13, bold=True, anchor="middle")
        f.text(x, fl + 22, "wheels slide first" if i == 0 else "tips first", 14, col, True, "middle", cls=f.fade(f"v{i}", 3))
    f.line(16, 340, 504, 340, LINE)
    f.text(16, 364, "Tipping point = g × half the wheelbase ÷ height of the center of mass", 13, bold=True)
    x0, s = 150, 230
    for i, (k, col) in enumerate((("low", GREEN), ("high", RED))):
        y, v = 390 + 34 * i, N["tip_g_" + k]
        f.text(16, y + 16, f"12 ÷ {c(N['com_' + k], 2)}", 13)
        f.rect(x0, y, v * s, 22, col, extra=f'class="{f.grow("b" + k, x0, y, "X", 3.4 + 0.5 * i, 3.9 + 0.5 * i)}"')
        f.text(x0 + 10, y + 16, f"{c(v, 2)} g = {c(N['tip_' + k], 1)} ft/s²", 13, "#ffffff", True, cls=f.fade("t" + k, 3.9 + 0.5 * i))
    gx = x0 + 1.1 * s
    f.line(gx, 382, gx, 456, INK, 2, 'stroke-dasharray="5 4"')
    f.text(gx, 472, f"grip limit 1.1 g = {c(N['grip_a'], 1)} ft/s²", 12, bold=True, anchor="middle")
    f.text(16, 490, "Past the dashed line, the wheels slide before it tips.", 12, MUTED)
    return f


def figures():
    return [work_power(), momentum(), springs(), curve(), center_of_mass(), inertia(), tipping()]


def main(root):
    for f in figures():
        f.write(root)
        print("wrote", f.path)


if __name__ == "__main__":
    main(sys.argv[1])
