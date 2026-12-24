"""Lesson drawings for open and closed loops, servo motors, degrees of freedom, and linkages and grippers
(Stuart 12-24, decision 385 B). Numbers are worked out in ``numbers()``. They play once and hold.
Usage: py -3.12 tools/dev/lessonfigs_controls.py tools/slothtune/web/img"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lessonfigs_phases import INK, LINE, MUTED  # noqa: E402
from lessonfigs_physics import BLUE, GREEN, IN, LBF, ORANGE, PALE, RED, STEEL, Once, c  # noqa: E402

# REV Smart Robot Servo, docs.revrobotics.com: 187.8 oz-in stall and 0.13 s/60 deg at 6 V, 500 to 2500 us for 270 deg, 2.0 A stall
SRS_OZIN, SRS_S60, SRS_US, SRS_DEG = 187.8, 0.13, (500, 2500), 270


def numbers():
    n = {}
    # drive 10 ft: 5 ft/s for 2 s; a push holds the robot still for half a second
    n["time_s"], n["lost_ft"] = 10 / 5, 5 * 0.5
    n["open_ft"], n["closed_s"] = 10 - n["lost_ft"], 10 / 5 + 0.5
    n["weak_ft"] = 5 * 0.9 * 2
    # the servo
    n["srs_inlb"] = SRS_OZIN / 16
    n["srs_nm"] = n["srs_inlb"] * LBF * IN
    n["srs_lb3"] = n["srs_inlb"] / 3                         # at the end of a 3 in arm
    n["us_deg"] = (SRS_US[1] - SRS_US[0]) / SRS_DEG
    n["us90"] = SRS_US[0] + 90 * n["us_deg"]
    n["srs_270s"] = SRS_DEG / 60 * SRS_S60
    n["wpi_per_deg"] = (2400 - 600) / 180 / n["us_deg"]      # WPILib's setAngle: 0 to 180 is 0.6 to 2.4 ms
    # a four-bar with 20 in arms swings from 30 deg below level to 45 above
    n["bar_up"] = 20 * (math.sin(math.radians(45)) + math.sin(math.radians(30)))
    n["bar_in"] = 20 * (math.cos(math.radians(30)) - math.cos(math.radians(45)))
    # a gripper: 4 in-lb on a pinion 1 in in diameter with a rack on each side
    n["jaw_lb"] = 4 / 0.5 / 2
    n["hold_lb"] = 2 * 0.8 * n["jaw_lb"]
    n["jaw_in"] = math.pi * 1 / 2
    n["jaw3_lb"] = 3 * n["jaw_lb"]
    return n


N = numbers()


class Ctl(Once):
    def __init__(self, key, path, *a):
        super().__init__(key, *a)
        self.path, self.key = path, "k-" + key.split("_")[-1]

    def box(self, x, y, w, s, col=INK, fill=PALE, h=32):
        self.rect(x, y, w, h, fill, col, 2, 5)
        self.text(x + w / 2, y + h / 2 + 5, s, 13, anchor="middle")

    def turn(self, name, x, y, frames):
        """A group that turns about (x, y): frames [(seconds, degrees)], the last one 0 (as drawn)."""
        return self.anim(name, f"transform-origin: {x:g}px {y:g}px;", [(t, f"transform: rotate({d:.2f}deg);") for t, d in frames])


def ease(t0, t1, a, b, k=12):
    return [(t0 + (t1 - t0) * i / k, a + (b - a) * (1 - math.cos(math.pi * i / k)) / 2) for i in range(k + 1)]


# ------------------------------------------------------------------------- open and closed loop

def open_closed():
    f = Ctl("ctl_open_closed", "control/open-closed.svg", "Open loop guesses. Closed loop checks.", "Both robots try to drive 10 ft. Something holds each one still for half a second.", 470,
            f"Two robots drive along a 10 foot line at 5 feet a second. Something holds both still for half a second. The open loop one drives for 2 seconds by the clock and "
            f"stops at {c(N['open_ft'], 1)} feet. The closed loop one watches its encoder and keeps going until it reads 10 feet, at {c(N['closed_s'], 1)} seconds. Below each, its "
            "block diagram: input, process, output; the closed one has a sensor feeding the output back to the input.", 8)
    x0, s = 40, 40
    play = lambda t: 1 + 2 * t  # noqa: E731
    for k, (top, name, end, col) in enumerate(((62, "Open loop: drive for 2 seconds", N["open_ft"], ORANGE), (262, "Closed loop: drive until the encoder says 10 ft", 10, GREEN))):
        f.text(16, top + 8, name, 14, col, True)
        y = top + 68
        f.line(x0 - 24, y, 504, y, INK, 2)
        for d in range(0, 11, 2):
            f.line(x0 + s * d, y, x0 + s * d, y + 6, INK, 1.5)
            f.text(x0 + s * d, y + 20, f"{d}" + (" ft" if d == 10 else ""), 12, MUTED, anchor="middle")
        f.line(x0 + 400, y - 46, x0 + 400, y, INK, 2)
        f.add(f'<path d="M{x0 + 400} {y - 46}h22l-6 7l6 7h-22Z" fill="{GREEN}"/>')
        stop = 2.0 if k == 0 else N["closed_s"]
        f.group(f.anim(f"r{k}", "", [(play(t), f"transform: translate({s * (d - end):.1f}px, 0px);") for t, d in ((0, 0), (1, 5), (1.5, 5), (stop, end))]))
        f.rect(x0 + s * end - 40, y - 24, 40, 14, col, INK, rx=3)
        for d in (-31, -9):
            f.circle(x0 + s * end + d, y - 6, 6, "#37474f", INK)
        f.end()
        f.text(x0 + s * 5 - 20, y - 32, "held 0.5 s", 12, RED, True, "middle", f.anim(f"h{k}", "opacity: 0;", [(play(1) - 0.02, "opacity: 0;"), (play(1), "opacity: 1;"), (play(1.5) + 0.6, "opacity: 1;"), (play(1.5) + 0.7, "opacity: 0;")]))
        f.text(504, top + 8, "stops at 7.5 ft" if k == 0 else f"stops at 10 ft, after {c(N['closed_s'], 1)} s", 14, col, True, "end", f.fade(f"e{k}", play(stop) + 0.1))
        by = top + 104
        for i, (bx, w, t) in enumerate(((16, 128, "input: 2 s" if k == 0 else "input: 10 ft"), (190, 140, "process: motors"), (376, 128, "output: distance"))):
            f.box(bx, by, w, t)
            if i:
                f.arrow(bx - 44, by + 16, bx - 2, by + 16, INK, 2)
        if k:
            f.path_([(440, by + 32), (440, by + 58), (322, by + 58)], GREEN, 2.5)
            f.rect(198, by + 44, 124, 28, "#e8f5e9", GREEN, 2, 5)
            f.text(260, by + 63, "sensor: encoder", 13, anchor="middle")
            f.line(198, by + 58, 80, by + 58, GREEN, 2.5)
            f.arrow(80, by + 58, 80, by + 34, GREEN, 2.5)
    f.text(16, 240, "Nothing tells it that it fell short.", 12, MUTED)
    f.text(16, 460, "The output comes back and is compared with the input: the loop is closed.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- servo motors

def servo():
    f = Ctl("ctl_servo", "motor/servo.svg", "A servo: a whole position loop in one box", "REV's Smart Robot Servo: the length of a pulse says which angle to hold.", 480,
            f"Left: inside a servo, a small motor turns gears, the gears turn the output, an angle sensor on the output reports to a circuit that compares it with the angle asked for "
            f"and drives the motor. Right: the output arm goes to 0, 135 and 270 degrees as the pulse is 500, 1500 and 2500 microseconds. Bottom: stall torque "
            f"{c(N['srs_inlb'], 1)} inch-pounds is {c(N['srs_lb3'], 1)} pounds at the end of a 3 inch arm.", 9)
    f.rect(16, 62, 252, 206, "#fafafa", INK, 2.5, 8)
    f.text(28, 82, "inside the servo", 12, MUTED)
    f.box(28, 96, 100, "compare")
    f.box(28, 166, 100, "motor", BLUE, "#e3f2fd")
    f.box(156, 166, 100, "gears", STEEL)
    f.box(156, 96, 100, "angle sensor", GREEN, "#e8f5e9")
    f.arrow(78, 128, 78, 164, INK, 2)
    f.arrow(128, 182, 154, 182, INK, 2)
    f.arrow(206, 166, 206, 130, GREEN, 2.2)
    f.arrow(156, 112, 130, 112, GREEN, 2.2)
    f.text(28, 226, "Off target? The motor runs.", 12)
    f.text(28, 244, "Pushed away? It pushes back.", 12)
    cx, cy, r = 396, 172, 62
    # 0 deg drawn at the lower left, turning clockwise through the top to 270 at the lower right
    P = lambda a, q: (cx + q * math.cos(math.radians(135 + a)), cy + q * math.sin(math.radians(135 + a)))  # noqa: E731
    f.path_([P(a, r) for a in range(0, 271, 6)], STEEL, 3)
    for a, anchor, dx, dy in ((0, "end", -6, 14), (135, "middle", 0, -8), (270, "start", 6, 14)):
        x, y = P(a, r)
        f.circle(x, y, 4, INK)
        f.text(x + dx, y + dy, f"{a}°", 13, bold=True, anchor=anchor)
    f.circle(cx, cy, 20, PALE, INK, 2)
    f.group(f.turn("horn", cx, cy, [(0.8, -270)] + ease(2.4, 2.4 + N["srs_270s"] / 2 * 2, -270, -135) + ease(5.2, 5.2 + N["srs_270s"] / 2 * 2, -135, 0)))
    x, y = P(270, r - 8)
    f.line(cx, cy, x, y, ORANGE, 9, 'stroke-linecap="round"')
    f.end()
    f.circle(cx, cy, 5, INK)
    f.text(cx, 262, "90° more = 667 µs more", 12, MUTED, anchor="middle")
    f.line(16, 286, 504, 286, LINE)
    f.text(16, 308, "The signal: a pulse about 50 times a second. Its length is the angle.", 13, bold=True)
    for i, (us, a, t0) in enumerate(((500, 0, 0.6), (1500, 135, 2.2), (2500, 270, 5.0))):
        x, y = 16 + 168 * i, 356
        w = 44 * us / 1000
        f.group(f.fade(f"p{i}", t0))
        f.path_([(x, y), (x + 14, y), (x + 14, y - 30), (x + 14 + w, y - 30), (x + 14 + w, y), (x + 146, y)], ORANGE, 2.5)
        f.text(x + 14, y + 18, f"{us:,} µs → {a}°", 13, bold=True)
        f.end()
    f.line(16, 390, 504, 390, LINE)
    f.text(16, 414, f"Torque at 6 V: {c(N['srs_inlb'], 1)} in·lb, the most it can push, not moving", 13, bold=True)
    f.text(16, 436, f"At the end of a 3 in arm: {c(N['srs_inlb'], 1)} ÷ 3 = {c(N['srs_lb3'], 1)} lb. Plan to use much less than that:", 12)
    f.text(16, 454, "held near its limit, a servo gets hot and can fail, like any stalled motor.", 12)
    f.text(16, 472, "Speed: 60° in 0.13 s with nothing to push.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- degrees of freedom

def dof():
    f = Ctl("ctl_dof", "mech/degrees-of-freedom.svg", "Degrees of freedom: count the separate moves", "One for each way it can move that doesn't force another.", 470,
            "Top: a drivebase seen from above moves three ways: forward and back, side to side, and turning; three degrees of freedom. A sliding joint and a turning joint have one each. "
            "Bottom: an elevator has 1, an elevator with a wrist 2, and an arm with shoulder, elbow and wrist 3. Each joint moves in turn.", 9)
    f.text(16, 72, "A robot on the floor: 3", 14, bold=True)
    f.group(f.anim("x", "", [(0.6, "transform: translate(0px,0px);"), (1.0, "transform: translate(0px,-14px);"), (1.4, "transform: translate(0px,0px);")]))
    f.group(f.anim("y", "", [(1.6, "transform: translate(0px,0px);"), (2.0, "transform: translate(14px,0px);"), (2.4, "transform: translate(0px,0px);")]))
    f.group(f.turn("z", 100, 148, [(2.6, 0), (3.0, 20), (3.4, 0)]))
    f.rect(74, 122, 52, 52, "#eceff1", RED, 5, 4)
    f.add(f'<path d="M100 130l8 12h-16Z" fill="{INK}"/>')
    f.end(); f.end(); f.end()
    f.arrow(48, 148, 48, 112, BLUE, 2.5)
    f.arrow(48, 148, 48, 188, BLUE, 2.5)
    f.text(16, 100, "1. forward, back", 12, BLUE, True)
    f.arrow(100, 194, 140, 194, ORANGE, 2.5)
    f.arrow(100, 194, 68, 194, ORANGE, 2.5)
    f.text(100, 212, "2. side to side", 12, ORANGE, True, "middle")
    f.path_([(100 + 50 * math.cos(math.radians(a)), 148 + 50 * math.sin(math.radians(a))) for a in range(-70, -5, 5)], GREEN, 2.5)
    f.arrow(149, 142, 150, 150, GREEN, 2.2)
    f.text(156, 126, "3. turn", 12, GREEN, True)
    f.line(238, 62, 238, 216, LINE)
    f.text(254, 72, "Joints that move one way: 1 each", 14, bold=True)
    f.rect(270, 164, 90, 14, STEEL, INK)
    f.group(f.anim("sl", "", [(t, f"transform: translate({d:.1f}px, 0px);") for t, d in ease(3.6, 4.2, 0, -34) + ease(4.3, 4.9, -34, 0)]))
    f.rect(318, 146, 34, 18, ORANGE, INK, rx=2)
    f.end()
    f.arrow(320, 128, 354, 128, ORANGE, 2.2)
    f.arrow(320, 128, 286, 128, ORANGE, 2.2)
    f.text(315, 200, "sliding", 13, anchor="middle")
    f.rect(420, 164, 50, 14, STEEL, INK)
    f.group(f.turn("tj", 445, 160, ease(3.6, 4.2, 0, -50) + ease(4.3, 4.9, -50, 0)))
    f.line(445, 160, 482, 116, BLUE, 9, 'stroke-linecap="round"')
    f.end()
    f.circle(445, 160, 7, "#ffffff", INK, 2)
    f.text(445, 200, "turning", 13, anchor="middle")
    f.line(16, 226, 504, 226, LINE)
    base = 420
    for x, w, name, n in ((16, 120, "elevator", 1), (170, 140, "elevator + wrist", 2), (344, 160, "shoulder, elbow, wrist", 3)):
        f.text(x + w / 2, 250, name, 13, bold=True, anchor="middle")
        f.rect(x + 14, base, w - 28, 12, RED, rx=3)
        f.text(x + w / 2, 456, f"{n} degree" + ("s" if n > 1 else "") + " of freedom", 13, bold=True, anchor="middle")
    lift = [(t, f"transform: translate(0px, {d:.1f}px);") for t, d in ease(5.2, 6.4, 70, 0)]
    for i, x in enumerate((76, 226)):
        f.line(x - 16, base, x - 16, 280, STEEL, 5)
        f.line(x + 16, base, x + 16, 280, STEEL, 5)
        f.group(f.anim(f"l{i}", "", lift))
        f.rect(x - 22, 300, 44, 20, ORANGE, INK, rx=2)
        if i:
            f.group(f.turn("w1", x + 22, 310, ease(6.6, 7.4, 60, 0)))
            f.line(x + 22, 310, x + 60, 300, BLUE, 8, 'stroke-linecap="round"')
            f.end()
            f.circle(x + 22, 310, 6, "#ffffff", INK, 2)
        f.end()
    sx, sy = 396, 408
    ex, ey, wx, wy = 412, 338, 468, 300
    f.group(f.turn("s", sx, sy, ease(5.2, 6.0, -28, 0)))
    f.line(sx, sy, ex, ey, STEEL, 9, 'stroke-linecap="round"')
    f.group(f.turn("e", ex, ey, ease(6.0, 6.8, 40, 0)))
    f.line(ex, ey, wx, wy, ORANGE, 8, 'stroke-linecap="round"')
    f.group(f.turn("w", wx, wy, ease(6.8, 7.6, 50, 0)))
    f.line(wx, wy, 496, 304, BLUE, 7, 'stroke-linecap="round"')
    f.end()
    f.circle(wx, wy, 5, "#ffffff", INK, 2)
    f.end()
    f.circle(ex, ey, 6, "#ffffff", INK, 2)
    f.end()
    f.circle(sx, sy, 7, "#ffffff", INK, 2)
    return f


# ------------------------------------------------------------------------- linkages and grippers

def linkage():
    f = Ctl("ctl_linkage", "mech/linkage-gripper.svg", "Linkages and grippers", "Bars and gears between the motor and the piece change the motion and the force.", 500,
            f"Top: a four-bar linkage with two equal 20 inch arms swings from 30 degrees below level to 45 above. The intake on its end rises {c(N['bar_up'], 1)} inches and stays level. "
            f"Bottom: a gear 1 inch in diameter between two racks closes two jaws together. A 4 inch-pound twist gives each jaw {c(N['jaw_lb'])} pounds of squeeze; with friction 0.8 the two jaws can hold "
            f"up {c(N['hold_lb'], 1)} pounds.", 9)
    f.text(16, 72, "Four-bar: the end stays level", 14, bold=True)
    s = 5.8                                             # px per inch
    px, gap, L = 96, 7 * s, 20 * s
    py = 214                                            # the lower pivot
    up = math.radians(45)
    f.rect(px - 16, py - gap - 14, 32, 268 - (py - gap - 14), "#cfd8dc", INK, rx=3)
    f.text(px - 24, 262, "robot", 12, MUTED, anchor="end")
    ex, dy = L * math.cos(up), L * math.sin(up)
    fr = ease(0.8, 3.6, 75, 0, 20)                      # turned back 75 degrees (screen clockwise) from the end position
    tip = []
    for t, d in fr:
        a = up - math.radians(d)
        tip.append((t, f"transform: translate({L * math.cos(a) - ex:.2f}px, {-(L * math.sin(a) - dy):.2f}px);"))
    f.path_([(px + L * math.cos(math.radians(a)), py - gap - L * math.sin(math.radians(a))) for a in range(-30, 46, 3)], MUTED, 1.2, extra='stroke-dasharray="4 3"')
    for i, y in enumerate((py - gap, py)):
        f.group(f.turn(f"bar{i}", px, y, fr))
        f.line(px, y, px + ex, y - dy, (BLUE, ORANGE)[i], 7, 'stroke-linecap="round"')
        f.end()
        f.circle(px, y, 5, "#ffffff", INK, 2)
    f.group(f.anim("tip", "", tip))
    f.line(px + ex, py - gap - dy, px + ex, py - dy, INK, 6)
    f.rect(px + ex, py - dy - 14, 66, 12, GREEN, INK, rx=2)
    for y in (py - gap - dy, py - dy):
        f.circle(px + ex, y, 5, "#ffffff", INK, 2)
    f.end()
    f.group(f.fade("fb", 3.8))
    f.text(300, 108, "Two arms, both 20 in long", 13)
    f.text(300, 130, "from 30° down to 45° up", 13)
    f.text(300, 160, f"rises {c(N['bar_up'], 1)} in", 14, GREEN, True)
    f.text(300, 182, "and never tips", 14, GREEN, True)
    f.end()
    f.text(300, 214, "Four bars: the robot, two arms,", 12, MUTED)
    f.text(300, 230, "and the piece that joins their ends.", 12, MUTED)
    f.text(300, 252, "One motor moves all of it.", 12, MUTED)
    f.line(16, 284, 504, 284, LINE)
    f.text(16, 308, "Gripper: one gear, two racks, two jaws", 14, bold=True)
    gx, gy, q = 138, 372, 26                            # the pinion, q px in radius (half an inch)
    move = q * math.pi * 0.42
    for i, (sgn, y, col) in enumerate(((1, gy - q - 9, BLUE), (-1, gy + q, ORANGE))):
        f.group(f.anim(f"rk{i}", "", [(t, f"transform: translate({d:.1f}px, 0px);") for t, d in ease(4.6, 6.2, -sgn * move, 0)]))
        # each rack ends in a jaw; the jaws meet the piece from both sides
        jx = gx - sgn * 34
        f.rect(min(jx, gx + sgn * 62), y, 96, 9, col, INK, 1.2)
        f.rect(jx - 5, y if i else y, 10, (460 - y), col, INK, 1.2)
        f.end()
    f.group(f.turn("gear", gx, gy, ease(4.6, 6.2, -76, 0)))
    f.circle(gx, gy, q - 1, PALE, INK, 2)
    for a in range(0, 360, 45):
        f.line(gx, gy, gx + (q - 4) * math.cos(math.radians(a)), gy + (q - 4) * math.sin(math.radians(a)), STEEL, 1.5)
    f.end()
    f.circle(gx, gy, 4, INK)
    f.rect(gx - 28, 422, 56, 36, "#fff59d", INK, rx=3)
    f.text(gx, 445, "piece", 12, anchor="middle")
    f.group(f.fade("gr", 6.4))
    f.text(270, 334, "Gear 1 in in diameter: half is 0.5 in", 13)
    f.text(270, 356, "4 in·lb ÷ 0.5 in = 8 lb, for two racks", 13)
    f.text(270, 382, f"{c(N['jaw_lb'])} lb of squeeze on each side", 14, INK, True)
    f.text(270, 412, f"Friction 0.8: 2 × 0.8 × {c(N['jaw_lb'])} = {c(N['hold_lb'], 1)} lb", 13)
    f.text(270, 434, "is the heaviest piece it can hold up", 13)
    f.end()
    f.text(16, 488, "Gear it down 3 to 1: the jaws squeeze 3 times as hard and close 3 times as slowly.", 12, MUTED)
    return f


def figures():
    return [open_closed(), servo(), dof(), linkage()]


def main(root):
    os.makedirs(os.path.join(root, "control"), exist_ok=True)
    for f in figures():
        f.write(root)
        print("wrote", f.path)


if __name__ == "__main__":
    main(sys.argv[1])
