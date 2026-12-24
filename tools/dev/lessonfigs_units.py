"""Lesson drawings for the units chapter (Stuart 12-24: "a section on units, unit conversions, unit systems,
also that degrees and radians are just different units for measuring the same thing. compare to miles and km").
Every number is worked out in ``numbers()``. They play once and hold the finished picture, like the physics ones.
Usage: py -3.12 tools/dev/lessonfigs_units.py tools/slothtune/web/img"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lessonfigs_phases import INK, LINE, MUTED  # noqa: E402
from lessonfigs_physics import BLUE, FT, GREEN, IN, LB, LBF, ORANGE, PALE, RED, STEEL, Once, c  # noqa: E402

KM = 1.609344           # in a mile, exactly


def numbers():
    n = {"road_km": 5 * KM, "robot_mm": 28 * 25.4, "robot_ft": 28 / 12, "robot_m": 28 * IN}
    n["deg_per_rad"] = 180 / math.pi
    n["right_rad"] = math.pi / 2
    n["roll_1rad"], n["roll_turn"] = 1.5 * 1, 1.5 * 2 * math.pi         # a 3 in diameter wheel
    n["sin90rad"] = math.sin(90)
    n["rads_60rpm"] = 2 * math.pi
    n["si_n"] = 125 * LB * 3                                             # F = m a, 125 lb at 3 m/s^2
    n["a_ft"] = 3 / FT
    n["us_wrong"] = 125 * n["a_ft"]
    n["us_lb"] = n["us_wrong"] / (9.80665 / FT)
    n["mph"], n["ms"] = 15 * 3600 / 5280, 15 * FT
    n["in2_cm2"] = 2.54 ** 2
    n["lbin2"] = LB * IN * IN
    n["c150"] = (150 - 32) * 5 / 9
    n["kp_rad"] = 0.01 * n["deg_per_rad"]
    n["lbf"], n["ftlb"], n["inlb"], n["hp"] = LBF, LBF * FT, LBF * IN, 550 * LBF * FT
    return n


N = numbers()


class Sheet(Once):
    def __init__(self, name, key, *a):
        super().__init__(key, *a)
        self.path = f"math/{name}.svg"

    def ruler(self, x, y, w, top, bottom, up, down, cols):
        """One line with two scales. ``top``/``bottom`` are (value at the right end, [(tick value, label)])."""
        self.line(x, y, x + w, y, INK, 2.5)
        for (end, ticks), side, col in ((top, -1, cols[0]), (bottom, 1, cols[1])):
            for v, lab in ticks:
                xx = x + w * v / end
                self.line(xx, y, xx, y + 9 * side, col, 2)
                self.text(xx, y - 14 if side < 0 else y + 23, lab, 12, col, anchor="middle")
        self.text(x, y - 32, up, 13, cols[0], True)
        self.text(x, y + 42, down, 13, cols[1], True)


def what():
    f = Sheet("units-what", "u-what", "Same thing, different numbers", "The unit changes the number. It never changes the thing.", 430,
              "Top: a car drives one road; a ruler above it counts 5 miles, a ruler below it counts 8.05 kilometers. The road is the same "
              "road. Bottom: one robot 28 inches wide, written four ways: 711 millimeters, 28 inches, 2.33 feet and 0.711 meters. The bigger the "
              "unit, the smaller the number.", 7)
    x, y, w = 40, 176, 430
    car = f.anim("car", "", [(0.6, f"transform: translate({-w}px, 0px);"), (3.6, "transform: translate(0px, 0px);")])
    f.group(car)
    f.rect(x + w - 26, y - 88, 52, 16, RED, INK, rx=4)
    f.rect(x + w - 14, y - 100, 30, 14, "#ffcdd2", INK, rx=4)
    for d in (-14, 14):
        f.circle(x + w + d, y - 71, 6, "#37474f", INK)
    f.end()
    f.line(x - 24, y - 64, 504, y - 64, "#546e7a", 3)
    f.ruler(x, y, w, (5, [(v, str(v)) for v in range(6)]), (N["road_km"], [(v, str(v)) for v in range(9)]), "miles", "kilometers", (BLUE, ORANGE))
    f.text(504, y - 32, "5 miles", 14, BLUE, True, "end", cls=f.fade("mi", 3.6))
    f.text(504, y + 42, f"{c(N['road_km'], 2)} km", 14, ORANGE, True, "end", cls=f.fade("km", 3.6))
    f.line(16, 244, 504, 244, LINE)
    f.text(16, 268, "One robot, 28 in wide, written four ways", 14, bold=True)
    f.rect(16, 304, 92, 22, RED, rx=4)
    f.rect(26, 284, 72, 22, PALE, INK)
    f.line(16, 344, 108, 344, INK, 1.5)
    f.line(16, 338, 16, 350, INK, 1.5)
    f.line(108, 338, 108, 350, INK, 1.5)
    f.text(62, 366, "one width", 12, MUTED, anchor="middle")
    for i, (num, unit, size) in enumerate(((c(N["robot_mm"]), "millimeters", 1), ("28", "inches", 25.4), (c(N["robot_ft"], 2), "feet", 304.8), (c(N["robot_m"], 3), "meters", 1000))):
        yy = 298 + 27 * i
        f.group(f.fade(f"r{i}", 4 + 0.5 * i))
        f.text(210, yy, num, 15, bold=True, anchor="end")
        f.text(220, yy, unit, 14)
        f.rect(320, yy - 9, max(1.5, 184 * size / 1000), 8, STEEL)
        f.end()
    f.text(320, 280, "how big one unit is", 12, MUTED)
    f.text(16, 416, "Bigger unit, smaller number. Smaller unit, bigger number.", 13, bold=True)
    return f


def angles():
    f = Sheet("units-angles", "u-ang", "Degrees and radians: the same angle", "Two units for how far something turned, like miles and kilometers for how far it went.", 560,
              "Top left: an arm swings a quarter turn; the same angle reads 90 degrees, 1.571 radians or 0.25 turns. Top right: one radian is the "
              "angle where the piece of the rim is as long as the radius, 57.3 degrees. Bottom: two double rulers, one with miles above and "
              "kilometers below, one with degrees above and radians below. Both are one length or one angle with two sets of numbers.", 7)
    cx, cy, r = 116, 186, 84
    f.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{STEEL}" stroke-width="2"/>')
    f.line(cx, cy, cx + r, cy, MUTED, 1.5)
    f.add(f'<path class="{f.fade("wedge", 3)}" d="M{cx} {cy}H{cx + 34}A34 34 0 0 0 {cx} {cy - 34}Z" fill="#bbdefb"/>')
    f.group(f.anim("arm", f"transform-origin: {cx}px {cy}px;", [(0.6, "transform: rotate(90deg);"), (3, "transform: rotate(0deg);")]))
    f.line(cx, cy, cx, cy - r, INK, 7)
    f.circle(cx, cy - r, 9, ORANGE, INK)
    f.end()
    f.circle(cx, cy, 6, "#ffffff", INK, 2)
    f.text(16, 78, "One quarter turn", 14, bold=True)
    for i, (num, unit, col) in enumerate((("90", "degrees", BLUE), (c(N["right_rad"], 3), "radians", ORANGE), ("0.25", "turns", GREEN))):
        f.group(f.fade(f"n{i}", 3 + 0.5 * i))
        f.text(258, 162 + 26 * i, num, 16, col, True, "end")
        f.text(266, 162 + 26 * i, unit, 13)
        f.end()
    # one radian: the arc as long as the radius
    ox, oy, q = 372, 206, 104
    ax, ay = ox + q * math.cos(1), oy - q * math.sin(1)
    f.text(346, 78, "One radian", 14, bold=True)
    f.add(f'<path d="M{ox + q} {oy}A{q} {q} 0 0 0 {ox:g} {oy - q}" fill="none" stroke="{STEEL}" stroke-width="2" stroke-dasharray="4 4"/>')
    f.line(ox, oy, ax, ay, MUTED, 1.5)
    f.line(ox, oy, ox + q, oy, RED, 5)
    L = q
    arc = f.anim("arc", "stroke-dashoffset: 0;", [(4.4, f"stroke-dashoffset: {L};"), (5.4, "stroke-dashoffset: 0;")])
    f.add(f'<path class="{arc}" d="M{ox + q} {oy}A{q} {q} 0 0 0 {ax:.2f} {ay:.2f}" fill="none" stroke="{RED}" stroke-width="5" stroke-dasharray="{L} {L}"/>')
    f.text(ox + q / 2, oy + 18, "radius", 12, RED, True, "middle")
    f.text(504, 104, "same length", 12, RED, True, "end", cls=f.fade("same", 5.4))
    f.text(ox + 34, oy - 12, f"{c(N['deg_per_rad'], 1)}°", 13, bold=True)
    f.text(346, 252, "1 radian: the rim piece is", 12, MUTED)
    f.text(346, 268, "as long as the radius.", 12, MUTED)
    f.line(16, 296, 504, 296, LINE)
    f.text(16, 320, "How far it went", 14, bold=True)
    f.ruler(40, 370, 440, (5, [(v, str(v)) for v in range(6)]), (5 * KM, [(v, str(v)) for v in range(9)]), "miles", "kilometers", (BLUE, ORANGE))
    f.text(16, 444, "How far it turned", 14, bold=True)
    f.ruler(40, 494, 440, (180, [(v, f"{v}°") for v in range(0, 181, 45)]), (math.pi, [(v / 2, c(v / 2, 1)) for v in range(7)]), "degrees", "radians", (BLUE, ORANGE))
    f.text(480, 410, "× 1.609", 13, bold=True, anchor="end")
    f.text(480, 536, "× π ÷ 180 = × 0.01745", 13, bold=True, anchor="end")
    return f


def systems():
    f = Sheet("units-systems", "u-sys", "Two unit systems", "Each is a matching set. Pick one set, and stay in it until the end.", 470,
              "A table of the two unit systems. SI: meter, kilogram, newton, joule, watt. US customary: foot or inch, pound of mass, pound of force, "
              "foot-pound, horsepower. Both use the second. Below, force = mass times acceleration for a 125 pound robot at 3 meters per second squared: "
              f"in SI, 56.7 times 3 = {c(N['si_n'])} newtons; with pounds and feet, 125 times 9.84 = {c(N['us_wrong'])}, which is not pounds until it is divided "
              f"by 32.2: {c(N['us_lb'], 1)} pounds, the same force.", 6)
    f.rect(140, 62, 178, 28, "#e3f2fd")
    f.rect(326, 62, 178, 28, "#fff3e0")
    f.text(229, 81, "SI: the robot's code", 13, BLUE, True, "middle")
    f.text(415, 81, "US: people here", 13, ORANGE, True, "middle")
    rows = (("Length", "meter (m)", "foot, inch (ft, in)"), ("Time", "second (s)", "second (s)"), ("Mass", "kilogram (kg)", "pound of mass (lbm)"),
            ("Force", "newton (N)", "pound of force (lbf)"), ("Energy", "joule (J)", "foot-pound (ft·lb)"), ("Power", "watt (W)", "horsepower (hp)"))
    for i, (what_, si, us) in enumerate(rows):
        y = 112 + 27 * i
        f.group(f.fade(f"r{i}", 0.4 + 0.3 * i))
        f.text(16, y, what_, 13, bold=True)
        f.text(229, y, si, 13, anchor="middle")
        f.text(415, y, us, 13, anchor="middle")
        f.line(16, y + 9, 504, y + 9, LINE)
        f.end()
    f.text(16, 300, "F = m × a, a 125 lb robot speeding up at 3 m/s²", 14, bold=True)
    f.group(f.fade("si", 2.6))
    f.text(16, 328, "SI", 13, BLUE, True)
    f.text(56, 328, f"56.7 kg × 3 m/s² = {c(N['si_n'])} N", 13)
    f.text(504, 328, "right", 13, GREEN, True, "end")
    f.end()
    f.group(f.fade("us", 3.4))
    f.text(16, 356, "US", 13, ORANGE, True)
    f.text(56, 356, f"125 lb × {c(N['a_ft'], 2)} ft/s² = {c(N['us_wrong'])} … not pounds!", 13)
    f.text(504, 356, "wrong", 13, RED, True, "end")
    f.end()
    f.group(f.fade("us2", 4.2))
    f.text(56, 384, f"{c(N['us_wrong'])} ÷ 32.2 = {c(N['us_lb'], 1)} lb", 13)
    f.text(504, 384, f"right: {c(N['us_lb'], 1)} lb = {c(N['si_n'])} N", 13, GREEN, True, "end")
    f.end()
    f.line(16, 402, 504, 402, LINE)
    f.text(16, 426, "SI is built so F = m × a needs no extra number. In the US, \"pound\" is both a", 12, MUTED)
    f.text(16, 443, "mass and the force that holds it up, so with feet you must divide by 32.2.", 12, MUTED)
    return f


def convert():
    f = Sheet("units-convert", "u-conv", "Converting: multiply by 1", "3,600 s and 1 h are the same time, so 3,600 s / 1 h is worth exactly 1.", 480,
              f"Top: 15 feet per second times 3,600 seconds per hour times 1 mile per 5,280 feet; feet cancel feet, seconds cancel seconds, leaving {c(N['mph'], 1)} "
              "miles per hour. Bottom left: one square foot holds 12 by 12 = 144 square inches, not 12. Bottom right: degrees Fahrenheit and "
              "Celsius start from different zeros, so subtract 32 first.", 6)
    xs = (66, 206, 352)
    for x, top, bot in zip(xs, ("15 ft", "3,600 s", "1 mile"), ("1 s", "1 h", "5,280 ft")):
        f.text(x, 96, top, 17, bold=True, anchor="middle")
        f.line(x - 46, 106, x + 46, 106, INK, 2)
        f.text(x, 128, bot, 17, bold=True, anchor="middle")
    for x in (136, 279):
        f.text(x, 112, "×", 18, anchor="middle")
    f.group(f.fade("ft", 0.8))
    f.line(74, 97, 98, 83, RED, 2.5)
    f.line(372, 129, 396, 115, RED, 2.5)
    f.end()
    f.group(f.fade("sec", 1.8))
    f.line(62, 129, 82, 115, BLUE, 2.5)
    f.line(222, 97, 242, 83, BLUE, 2.5)
    f.end()
    f.group(f.fade("ans", 2.8))
    f.text(414, 112, "=", 18, anchor="middle")
    f.text(466, 105, c(N["mph"], 1), 18, GREEN, True, "middle")
    f.text(466, 125, "miles / h", 13, GREEN, True, "middle")
    f.end()
    f.text(16, 162, "feet cancel feet", 13, RED, True, cls=f.fade("t1", 0.8))
    f.text(140, 162, "seconds cancel seconds", 13, BLUE, True, cls=f.fade("t2", 1.8))
    f.text(316, 162, "miles and hours are left", 13, GREEN, True, cls=f.fade("t3", 2.8))
    f.line(16, 184, 504, 184, LINE)
    f.text(16, 210, "Squared units convert twice", 14, bold=True)
    s, gx, gy = 14, 30, 226
    f.rect(gx, gy, 12 * s, 12 * s, "#e3f2fd", INK, 2)
    for i in range(1, 12):
        f.line(gx + i * s, gy, gx + i * s, gy + 12 * s, STEEL, 1)
        f.line(gx, gy + i * s, gx + 12 * s, gy + i * s, STEEL, 1)
    f.rect(gx, gy + 11 * s, s, s, ORANGE)
    f.text(gx + 6 * s, gy + 12 * s + 18, "1 ft = 12 in each way", 12, MUTED, anchor="middle")
    f.text(16, 440, "1 ft² = 12 × 12 = 144 in²", 14, bold=True, cls=f.fade("sq", 3.6))
    f.text(16, 460, "not 12", 12, MUTED, cls=f.fade("sq2", 3.6))
    f.line(262, 200, 262, 464, LINE)
    f.text(280, 210, "Temperature: a different zero", 14, bold=True)
    top, bot = 240, 400                      # 0 to 100 C against 32 to 212 F
    Y = lambda cel: bot - (bot - top) * cel / 100  # noqa: E731
    f.rect(382, top - 8, 14, bot - top + 16, PALE, INK, rx=7)
    g = f.grow("merc", 389, bot + 4, "Y", 3.8, 5)
    f.rect(385, Y(N["c150"]), 8, bot + 4 - Y(N["c150"]), RED, extra=f'class="{g}"')
    for cel, fah in ((0, 32), (100, 212)):
        f.line(370, Y(cel), 408, Y(cel), INK, 1.5)
        f.text(364, Y(cel) + 4, f"{fah} °F", 13, ORANGE, True, "end")
        f.text(414, Y(cel) + 4, f"{cel} °C", 13, BLUE, True)
    f.group(f.fade("temp", 5))
    f.line(370, Y(N["c150"]), 408, Y(N["c150"]), RED, 2)
    f.text(364, Y(N["c150"]) + 4, "150 °F", 13, ORANGE, True, "end")
    f.text(414, Y(N["c150"]) + 4, f"{c(N['c150'], 1)} °C", 13, BLUE, True)
    f.end()
    f.text(280, 440, "°C = (°F - 32) × 5 ÷ 9", 14, bold=True)
    f.text(280, 460, "Water freezes at 0 °C, but at 32 °F.", 12, MUTED)
    return f


def figures():
    return [what(), angles(), systems(), convert()]


def main(root):
    for f in figures():
        f.write(root)
        print("wrote", f.path)


if __name__ == "__main__":
    main(sys.argv[1])
