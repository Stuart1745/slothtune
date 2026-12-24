"""Lesson drawings for the programming chapter (Stuart 12-24, decision 385 A): variables, flowcharts, decisions,
loops, methods, comments and a sensor decision. The code shown is our robots' own, or shortened from it; the
numbers are worked out in ``numbers()``. They play once and hold the finished picture, like the physics ones.
Usage: py -3.12 tools/dev/lessonfigs_code.py tools/slothtune/web/img"""
import html
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lessonfigs_phases import INK, LINE, MUTED  # noqa: E402
from lessonfigs_physics import BLUE, GREEN, ORANGE, PALE, RED, STEEL, Once, c  # noqa: E402

LOOP_S = 0.02
TAGS_FT = (4, 6, 8)
EMPTY_A, PIECE_A = 14, 26           # the most the empty motor draws, the least it draws with a piece in
IGNORE_S, HOLD_S = 0.25, 0.06       # CurrentSensor.java's own starting values
BUMP = (0.70, 0.73)                 # a short bump, in seconds after the motor starts
PIECE_S = 1.2


def numbers():
    n = {"volts": 0.8 * 12, "loops_s": 1 / LOOP_S, "missed": 2 / LOOP_S}
    n["avg_ft"] = sum(TAGS_FT) / len(TAGS_FT)
    n["threshold"] = (EMPTY_A + PIECE_A) / 2
    n["margin"] = n["threshold"] - EMPTY_A
    n["hold_loops"], n["ignore_loops"] = HOLD_S / LOOP_S, IGNORE_S / LOOP_S
    n["seen_s"] = PIECE_S + HOLD_S
    n["bump_ms"] = (BUMP[1] - BUMP[0]) * 1000
    return n


N = numbers()


class Code(Once):
    def __init__(self, name, *a):
        super().__init__("code_" + name, *a)
        self.path, self.key = f"code/{name}.svg", "c-" + name

    def mono(self, x, y, s, size=13, fill=INK, bold=False, cls=""):
        """A line of code: its spaces kept, its signs escaped."""
        s = html.escape(s, quote=False).replace(" ", "\u00a0")
        self.add(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}" font-family="Consolas, Menlo, monospace"'
                 + (' font-weight="700"' if bold else "") + (f' class="{cls}"' if cls else "") + f">{s}</text>")

    def panel(self, x, y, w, lines, size=13, step=19, marks=()):
        """A block of code. ``marks``: (line, seconds it lights up); the last one stays lit."""
        self.rect(x, y, w, step * len(lines) + 12, "#f7f9fa", LINE, 1.2, 4)
        if marks:
            f = []
            for i, (ln, t) in enumerate(marks):
                css = f"transform: translate(0px, {step * (ln - marks[-1][0])}px); opacity: 1;"
                f += [(t, css)] + ([(marks[i + 1][1] - 0.12, css)] if i + 1 < len(marks) else [])
            if marks[0][1] > 0.1:
                f.insert(0, (marks[0][1] - 0.1, f[0][1].replace("opacity: 1", "opacity: 0")))
            k = self.anim("hl", "", f)
            self.rect(x + 3, y + 5 + step * marks[-1][0], w - 6, step, "#ffe0b2", extra=f'class="{k}"')
        for i, s in enumerate(lines):
            self.mono(x + 9, y + 19 + step * i, s, size)

    def note(self, x, y, s, at, fill=INK, bold=False, size=12, anchor="start", name=None):
        self.text(x, y, s, size, fill, bold, anchor, self.fade(name or f"n{len(self.css)}", at))


# ------------------------------------------------------------------------- variables and outputs

def variables():
    f = Code("variables", "A variable is a named box", "The numbers of Black team's intake, from Intake.java.", 440,
             "Code makes three named boxes: CAN_ID holds the whole number 9, IN_SPEED holds 0.8 and OUT_SPEED holds -0.6. The output "
             f"line motor.set(IN_SPEED) looks in the box, finds 0.8, and the motor gets 0.8 of the battery's 12 volts, {c(N['volts'], 1)} volts. "
             "Below, a box that changes: hasPiece starts false and becomes true.", 9)
    f.panel(16, 60, 488, ["private static final int    CAN_ID    = 9;", "private static final double IN_SPEED  = 0.8;", "private static final double OUT_SPEED = -0.6;",
                          "", "motor.set(IN_SPEED);"], marks=((0, 0.6), (1, 1.8), (2, 3.0), (4, 4.6)))
    for i, (typ, name, val, col, at) in enumerate((("int", "CAN_ID", "9", BLUE, 0.8), ("double", "IN_SPEED", "0.8", ORANGE, 2.0), ("double", "OUT_SPEED", "-0.6", GREEN, 3.2))):
        x = 16 + 122 * i
        f.rect(x, 206, 108, 50, "#ffffff", col, 2.5, 4)
        f.mono(x, 198, name, 13, col, True)
        f.text(x, 273, typ, 12, MUTED)
        f.text(x + 54, 238, val, 18, bold=True, anchor="middle", cls=f.fade(f"v{i}", at))
    f.group(f.fade("out", 5))
    f.path_([(192, 256), (192, 296), (300, 296)], ORANGE, 2.5)
    f.arrow(300, 296, 344, 296, ORANGE, 2.5)
    f.rect(350, 276, 154, 40, "#eceff1", INK, rx=6)
    f.text(427, 294, "the motor gets", 12, anchor="middle")
    f.text(427, 310, f"0.8 × 12 V = {c(N['volts'], 1)} V", 12, bold=True, anchor="middle")
    f.end()
    f.text(200, 290, "output", 12, ORANGE, True, cls=f.fade("outw", 5))
    f.line(16, 336, 504, 336, LINE)
    f.text(16, 360, "Those three never change (final). This one does:", 13, bold=True)
    f.mono(16, 396, "boolean hasPiece", 13, BLUE, True)
    f.rect(150, 376, 92, 32, "#ffffff", BLUE, 2.5, 4)
    f.text(196, 397, "false", 15, bold=True, anchor="middle", cls=f.anim("ff", "opacity: 0;", [(6.6, "opacity: 1;"), (6.8, "opacity: 0;")]))
    f.text(196, 397, "true", 15, GREEN, True, "middle", f.fade("tt", 6.8))
    f.text(258, 392, "The code puts a new value in the box when", 12, MUTED)
    f.text(258, 408, "a piece arrives. The old value is gone.", 12, MUTED)
    f.text(16, 430, "int: whole numbers. double: decimals. boolean: true or false.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- flowcharts

def flowchart():
    f = Code("flowchart", "Draw it, then write it in plain words", "Run the intake while the driver holds the trigger, until it has a piece.", 484,
             "A flowchart: Start of a loop; the question Trigger held? leads No to Motor off and Yes to the question Has a piece?, which leads "
             "Yes to Motor off and No to Motor in at 80%. Both end at Done, back in 20 milliseconds. A dot follows the path trigger held, no piece, "
             "motor in. Beside it, the same plan as pseudocode, in five plain lines.", 8)
    cx, off = 104, 268
    f.rect(cx - 66, 64, 132, 30, "#e3f2fd", BLUE, 2, 15)
    f.text(cx, 84, "Start of a loop", 13, anchor="middle")

    def diamond(y, s):
        f.add(f'<path d="M{cx} {y - 38}L{cx + 82} {y}L{cx} {y + 38}L{cx - 82} {y}Z" fill="#fff3e0" stroke="{ORANGE}" stroke-width="2"/>')
        f.text(cx, y + 4, s, 13, anchor="middle")

    f.arrow(cx, 94, cx, 116, INK, 1.8)
    diamond(156, "Trigger held?")
    f.arrow(cx, 194, cx, 222, INK, 1.8)
    diamond(262, "Has a piece?")
    f.arrow(cx, 300, cx, 330, INK, 1.8)
    f.text(cx + 8, 212, "Yes", 12, GREEN, True)
    f.text(cx + 8, 318, "No", 12, RED, True)
    f.rect(cx - 66, 332, 132, 34, PALE, INK, 2)
    f.text(cx, 354, "Motor in at 80%", 13, anchor="middle")
    f.line(cx + 82, 156, off, 156, INK, 1.8)
    f.arrow(off, 156, off, 246, INK, 1.8)
    f.arrow(cx + 82, 262, off - 38, 262, INK, 1.8)
    f.text(cx + 88, 150, "No", 12, RED, True)
    f.text(cx + 88, 256, "Yes", 12, GREEN, True)
    f.rect(off - 36, 248, 78, 30, PALE, INK, 2)
    f.text(off + 3, 268, "Motor off", 13, anchor="middle")
    f.arrow(cx, 366, cx, 392, INK, 1.8)
    f.path_([(off, 278), (off, 409), (cx + 76, 409)], INK, 1.8)
    f.arrow(cx + 100, 409, cx + 74, 409, INK, 1.8)
    f.rect(cx - 70, 394, 140, 30, "#e3f2fd", BLUE, 2, 15)
    f.text(cx, 414, "Done: again in 20 ms", 12, anchor="middle")
    stops = [(0.6, 79), (1.4, 116), (2.6, 116), (3.4, 224), (4.6, 224), (5.4, 334), (6.4, 334), (7.2, 409)]
    f.group(f.anim("dot", "", [(t, f"transform: translate(0px, {y - 409}px);") for t, y in stops]))
    f.circle(cx - 76, 409, 7, RED, INK)
    f.end()
    x = 330
    f.text(x, 82, "Pseudocode", 14, bold=True)
    for i, s in enumerate(("every loop:", "  if trigger is held", "  and no piece:", "    motor in at 80%", "  otherwise:", "    motor off")):
        f.mono(x, 106 + 20 * i, s, 13)
    f.line(x, 226, 504, 226, LINE)
    f.rect(x, 306, 40, 18, "#e3f2fd", BLUE, 2, 9)
    f.text(x + 50, 320, "start or end", 12)
    f.add(f'<path d="M{x + 20} 336L{x + 40} 348L{x + 20} 360L{x} 348Z" fill="#fff3e0" stroke="{ORANGE}" stroke-width="2"/>')
    f.text(x + 50, 352, "a yes-or-no question", 12)
    f.rect(x, 372, 40, 18, PALE, INK, 2)
    f.text(x + 50, 386, "something to do", 12)
    f.text(16, 452, "Test it with your finger: follow every arrow once. Can it get stuck?", 13, bold=True)
    f.text(16, 472, "Every question needs two ways out, and every path must reach the end.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- decisions

def decisions():
    f = Code("decisions", "Decisions: the first true test wins", "Is this battery fresh enough for a match? Shortened from BatteryPicker.java.", 470,
             "Code tests a battery in order: used since it was charged, then below 12.5 volts, then below 12.8 volts, else FRESH. Battery A, unused at "
             "12.9 volts, fails all three tests and is FRESH. Battery B, unused at 12.6, stops at the third: not fully charged. Battery C, used, at 12.9, stops "
             "at the first: NOT FRESH. Below, a switch picks one of three texts by the battery's grade.", 10)
    f.panel(16, 60, 268, ["if (used) {", '  return "used since charged";', "} else if (volts < 12.5) {", '  return "CHARGE IT";', "} else if (volts < 12.8) {",
                          '  return "not fully charged";', "} else {", '  return "FRESH";', "}"], 13)
    rows = (("A", "unused, 12.9 V", 3, "FRESH", GREEN), ("B", "unused, 12.6 V", 2, "not fully charged", ORANGE), ("C", "used, 12.9 V", 0, "used since charged", RED))
    xs = (318, 382, 446)
    for i, (name, state, stop, said, col) in enumerate(rows):
        x, t0 = xs[i], 0.8 + 2.4 * i
        ys = [74, 112, 150, 188]
        f.line(x, 60, x, 236, LINE, 1.2)
        for j in range(3):
            if j < stop:
                f.note(x + 14, ys[j] + 5, "no", t0 + 0.45 * (j + 1), MUTED, name=f"q{i}{j}")
        if stop < 3:
            f.note(x + 14, ys[stop] + 5, "yes", t0 + 0.45 * (stop + 1), col, True, name=f"y{i}")
        path = [(t0, ys[0] - ys[stop])] + [(t0 + 0.45 * (j + 1), ys[j] - ys[stop]) for j in range(1, stop + 1)]
        f.group(f.anim(f"b{i}", "", [(max(0.0, t0 - 0.05), f"transform: translate(0px, {path[0][1]}px);")] + [(t, f"transform: translate(0px, {y}px);") for t, y in path]))
        f.circle(x, ys[stop], 11, col, INK)
        f.text(x, ys[stop] + 4, name, 12, "#ffffff", True, "middle")
        f.end()
        f.circle(27, 268 + 22 * i, 9, col)
        f.text(27, 272 + 22 * i, name, 12, "#ffffff", True, "middle")
        f.text(44, 272 + 22 * i, state, 13)
        f.note(170, 272 + 22 * i, "→ " + said, t0 + 0.45 * (stop + 1) + 0.2, col, True, 13, name=f"s{i}")
    f.line(16, 330, 504, 330, LINE)
    f.text(16, 354, "switch: one value, several named cases", 14, bold=True)
    f.panel(16, 366, 330, ["return switch (grade) {", '  case "practice" -> "practice only";', '  case "retire"   -> "RETIRE it";', '  default         -> "";  };'], 13)
    f.text(360, 392, "Tests one thing", 12, MUTED)
    f.text(360, 408, "against a list.", 12, MUTED)
    f.text(360, 432, "default: none", 12, MUTED)
    f.text(360, 448, "of them matched.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- loops

def loops():
    f = Code("loops", "Loops: once for each, and once every 20 ms", "Top: the average distance to the AprilTags in one picture, shortened from Vision.java.", 500,
             "Top: a for loop runs three times, for tags 4, 6 and 8 feet away. The count goes 1, 2, 3 and the total 4, 10, 18; after the loop, 18 divided by 3 is "
             "6 feet. Bottom: two timelines of two seconds. In the first, the robot code runs every 20 milliseconds. In the second, a while loop waits for a piece "
             f"and nothing else runs, so it never ends: {c(N['missed'])} loops missed every 2 seconds.", 10)
    marks, t = [], 0.6
    for _ in TAGS_FT:
        marks += [(0, t), (1, t + 0.5), (2, t + 1.0)]
        t += 1.5
    marks.append((4, t))
    f.panel(16, 60, 268, ["for (var tag : tagsSeen) {", "  count = count + 1;", "  total = total + tag.distance;", "}", "average = total / count;"], marks=marks)
    f.text(306, 74, "pass", 12, MUTED)
    f.text(362, 74, "tag", 12, MUTED)
    f.text(424, 74, "count", 12, MUTED)
    f.text(504, 74, "total", 12, MUTED, anchor="end")
    total = 0
    for i, d in enumerate(TAGS_FT):
        total += d
        f.group(f.fade(f"p{i}", 1.6 + 1.5 * i))
        y = 96 + 21 * i
        f.text(306, y, str(i + 1), 13)
        f.text(362, y, f"{d} ft", 13)
        f.text(424, y, str(i + 1), 13, BLUE, True)
        f.text(504, y, f"{total} ft", 13, ORANGE, True, "end")
        f.end()
    f.note(306, 162, f"average = {total} ÷ {len(TAGS_FT)} = {c(N['avg_ft'])} ft", t + 0.2, INK, True, 14, name="avg")
    f.line(16, 188, 504, 188, LINE)
    f.text(16, 212, "The whole robot program is a loop too: 50 times a second", 14, bold=True)
    x0, w = 16, 488
    for y, bad in ((262, False), (366, True)):
        f.text(x0, y - 22, "One quick check each time: everything keeps running" if not bad else "while (!hasPiece) { }   nothing else runs, and it never ends", 13, RED if bad else GREEN, True)
        f.rect(x0, y - 12, w, 26, "#ffebee" if bad else "#e8f5e9", LINE)
        g = f.grow("bad" if bad else "good", x0, y, "X", 5.6, 9.2)
        f.group(g)
        if bad:
            f.rect(x0, y - 12, w, 26, "#ef9a9a")
        else:
            for i in range(100):
                f.rect(x0 + w * i / 100, y - 12, 2.2, 26, GREEN)
        f.end()
        for s in (0, 1, 2):
            f.text(x0 + w * s / 2, y + 30, f"{s} s", 12, MUTED, anchor=("start", "middle", "end")[s])
    f.note(x0 + w / 2, 371, f"sticks, drive and safety checks: {c(N['missed'])} loops missed so far", 9.2, INK, True, 13, "middle", "miss")
    f.text(16, 430, "So robot code asks, it doesn't wait:", 13, bold=True)
    f.mono(16, 454, "if (hasPiece) { motor.stopMotor(); }", 13)
    f.text(300, 454, "and asks again 20 ms later", 12, MUTED)
    f.text(16, 484, "Loops over a list are fine: they end by themselves, in far less than 20 ms.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- methods

def methods():
    f = Code("methods", "A method: name a job once, use it anywhere", "Black team's intake and its buttons, from Intake.java and Robot.java.", 470,
             "Three buttons on the left: left trigger and D-pad left both call intakeIn, D-pad down calls intakeOut. Each method runs the same motor, in at 0.8 "
             "or out at -0.6. Below, a method that gives an answer back: toFeet takes 24 inches in and returns 2 feet.", 8)
    btn = (("Left trigger", 86, 0), ("D-pad left", 142, 0), ("D-pad down", 214, 1))
    meth = ((114, "intakeIn()", "0.8", ORANGE), (214, "intakeOut()", "-0.6", GREEN))
    for i, (s, y, m) in enumerate(btn):
        f.rect(16, y - 17, 104, 34, "#e3f2fd", BLUE, 2, 17)
        f.text(68, y + 5, s, 13, anchor="middle")
        f.group(f.fade(f"a{i}", 0.6 + 0.9 * i))
        f.arrow(122, y, 184, meth[m][0] + (0 if m else (-8 if i == 0 else 8)), meth[m][3], 2.2)
        f.end()
    for i, (y, s, v, col) in enumerate(meth):
        f.rect(188, y - 28, 164, 56, "#ffffff", col, 2.5, 6)
        f.mono(200, y - 6, s, 14, col, True)
        f.mono(200, y + 15, f"motor.set({v})", 13)
        f.group(f.fade(f"m{i}", 3.4 + 0.5 * i))
        f.arrow(354, y, 412, 164 + (-10 if i == 0 else 10), col, 2.2)
        f.end()
    f.rect(414, 140, 90, 48, PALE, INK, rx=8)
    f.text(459, 160, "intake", 13, anchor="middle")
    f.text(459, 177, "motor, ID 9", 12, MUTED, anchor="middle")
    f.text(16, 268, "Written once. Change 0.8 in one place and both buttons change.", 12, MUTED)
    f.line(16, 284, 504, 284, LINE)
    f.text(16, 308, "Some methods give an answer back", 14, bold=True)
    f.panel(16, 320, 330, ["double toFeet(double inches) {", "  return inches / 12;", "}"], marks=((0, 5.0), (1, 6.0)))
    f.text(16, 414, "double: the kind of answer.   (double inches): what it needs.", 12, MUTED)
    f.group(f.fade("in", 5.0))
    f.mono(364, 340, "toFeet(24)", 14, BLUE, True)
    f.end()
    f.group(f.fade("back", 6.4))
    f.text(364, 366, "24 ÷ 12", 13)
    f.text(364, 390, "gives back 2", 14, GREEN, True)
    f.end()
    f.text(16, 448, "Name it for what it does, like shootHub or zeroGyro.", 13, bold=True)
    return f


# ------------------------------------------------------------------------- comments

def comments():
    f = Code("comments", "Say why, not what", "The code already says what it does. A comment says what the code can't.", 452,
             "Three pairs. A name with no unit, a = 90, becomes armAngleDegrees = 90. A comment that repeats the code, set speed to 0.8, becomes one that gives "
             "the reason: above 0.8 the piece bounces back out. A method with nothing becomes one with a javadoc line, Intake in while held, which the editor shows "
             "when you point at the name.", 7)
    pairs = (("Put the unit in the name", ["double a = 90;"], ["double armAngleDegrees = 90;"], "Now nobody has to guess the unit."),
             ("Give the reason", ["// set speed to 0.8", "motor.set(0.8);"], ["// above 0.8 the piece bounces out", "motor.set(IN_SPEED);"],
              "The next person won't turn it up and find out again."),
             ("Describe each method", ["public Command intakeIn()"], ["/** Intake in while held. */", "public Command intakeIn()"],
              "Point at intakeIn anywhere in VS Code and it shows that line."))
    y = 66
    for i, (head, a, b, why) in enumerate(pairs):
        f.text(16, y + 6, f"{i + 1}. {head}", 14, bold=True)
        f.panel(16, y + 16, 206, a, 12, 18)
        f.group(f.fade(f"b{i}", 0.8 + 1.8 * i))
        f.arrow(228, y + 16 + 6 + 9 * len(a), 248, y + 16 + 6 + 9 * len(a), GREEN, 2.5)
        f.panel(254, y + 16, 250, b, 12, 18)
        f.text(254, y + 16 + 18 * len(b) + 30, why, 12, GREEN) if len(why) < 48 else f.text(504, y + 16 + 18 * len(b) + 30, why, 12, GREEN, anchor="end")
        f.end()
        y += 112 if i else 98
    f.line(16, 398, 504, 398, LINE)
    f.text(16, 420, "A comment that is wrong is worse than none.", 13, bold=True)
    f.text(16, 440, "When you change the code, change the comment above it in the same minute.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- a sensor decision

def sensor():
    f = Code("sensor", "One decision, 50 times a second", "Does the intake have a piece? The motor's own current says.", 536,
             f"A graph of the intake motor's amps over two seconds. A starting spike to 45 amps falls inside a gray band, the first 0.25 seconds, which is ignored. Then the empty motor draws about "
             f"12 amps. A 0.03 second bump to 25 amps crosses the {c(N['threshold'])} amp threshold but is too short. At 1.2 seconds a piece goes in, the current rises to 30 amps and stays; 0.06 seconds later, at "
             f"{c(N['seen_s'], 2)} seconds, hasPiece turns true. Below, the three tests as code.", 9)
    x0, w, y0, h = 52, 440, 300, 216
    X = lambda t: x0 + w * t / 2  # noqa: E731
    Y = lambda a: y0 - h * a / 50  # noqa: E731
    f.rect(X(0), Y(50), X(IGNORE_S) - X(0), h, "#e0e0e0")
    f.text(X(0) + 60, 100, "starting: ignored", 12, MUTED)
    for a in (0, 10, 20, 30, 40, 50):
        f.line(x0, Y(a), x0 + w, Y(a), LINE)
        f.text(x0 - 7, Y(a) + 4, str(a), 12, MUTED, anchor="end")
    f.text(16, 74, "amps", 12, MUTED)
    for t in (0, 0.5, 1, 1.5, 2):
        f.text(X(t), y0 + 17, f"{t:g}" + (" s" if t == 2 else ""), 12, MUTED, anchor="middle")
    f.line(x0, Y(N["threshold"]), x0 + w, Y(N["threshold"]), RED, 2, 'stroke-dasharray="6 4"')
    f.text(X(2), Y(N["threshold"]) + 16, f"threshold {c(N['threshold'])} A", 12, RED, True, "end")
    pts = []
    for i in range(401):
        t = i / 200
        a = 45 * (t / 0.03) if t < 0.03 else 12 + 33 * 2.718281828 ** (-(t - 0.03) / 0.06)
        if BUMP[0] <= t <= BUMP[1]:
            a = 25
        if t >= PIECE_S:
            a = 30 + (-1.5 if i % 4 < 2 else 1.5) * 0.6
        elif t > 0.35 and not BUMP[0] <= t <= BUMP[1]:
            a = 12 + (0.5 if i % 4 < 2 else -0.5)
        pts.append((X(t), Y(a)))
    play = lambda t: 0.6 + 3 * t  # noqa: E731
    clip = f.anim("clip", "", [(play(0), f"transform: translate(-{w}px, 0px);"), (play(2), "transform: translate(0px, 0px);")])
    f.add(f'<clipPath id="{f.key}-cut"><rect class="{clip}" x="{x0}" y="60" width="{w}" height="{y0 - 56}"/></clipPath><g clip-path="url(#{f.key}-cut)">')
    f.path_(pts, BLUE, 2.2)
    f.end()
    f.note(X(0.715), Y(25) - 9, "too short", play(0.8), INK, True, 12, "middle", "short")
    f.note(X(PIECE_S) - 6, Y(30) - 4, "a piece", play(1.25), INK, True, 12, "end", "pc")
    f.mono(16, 344, "hasPiece", 13, INK, True)
    f.rect(X(0) + 40, 330, w - 40, 20, PALE, LINE)
    f.text(X(0) + 50, 345, "false", 13, MUTED)
    f.group(f.anim("yes", "opacity: 1;", [(play(N["seen_s"]) - 0.02, "opacity: 0;"), (play(N["seen_s"]), "opacity: 1;")]))
    f.rect(X(N["seen_s"]), 330, X(2) - X(N["seen_s"]), 20, GREEN)
    f.text(X(N["seen_s"]) + 8, 345, f"true, at {c(N['seen_s'], 2)} s", 13, "#ffffff", True)
    f.end()
    f.panel(16, 366, 488, ["if (secondsRunning < 0.25) return;          // the starting spike", "if (amps > 20) secondsOver = secondsOver + 0.02;",
                           "else           secondsOver = 0;             // start over", "if (secondsOver >= 0.06) hasPiece = true;"], 13)
    f.text(16, 480, f"Threshold = ({EMPTY_A} + {PIECE_A}) ÷ 2 = {c(N['threshold'])} A", 14, bold=True)
    f.text(16, 500, f"{EMPTY_A} A is the most the empty motor drew, {PIECE_A} A the least it drew with a piece in it.", 12, MUTED)
    f.text(16, 522, f"Halfway leaves {c(N['margin'])} A to spare on each side.", 12, MUTED)
    return f


def figures():
    return [variables(), flowchart(), decisions(), loops(), methods(), comments(), sensor()]


def main(root):
    os.makedirs(os.path.join(root, "code"), exist_ok=True)
    for f in figures():
        f.write(root)
        print("wrote", f.path)


if __name__ == "__main__":
    main(sys.argv[1])
