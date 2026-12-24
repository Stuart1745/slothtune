"""Lesson drawings for the class standards the book was missing: shop, design, project, careers, and five on
controls (Stuart 12-24, decision 397). Every number is worked out in ``numbers()``, which the test of the
lessons' words reads too. The drawings play once and hold the finished picture.
Usage: py -3.12 tools/dev/lessonfigs_class.py tools/slothtune/web/img"""
import math
import os
import sys
from statistics import NormalDist

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lessonfigs_phases import INK, LINE, MUTED  # noqa: E402
from lessonfigs_physics import BLUE, GREEN, IN, LBF, ORANGE, PALE, RED, STEEL, Once, c  # noqa: E402

# The decision matrix: criterion, weight, then a score of 1 to 5 for each idea.
IDEAS = ("Roller", "Scoop", "Claw")
MATRIX = (("Fast to pick up", 5, (5, 3, 2)), ("Keeps working", 4, (4, 2, 3)), ("Light", 2, (3, 5, 4)), ("Easy to build", 3, (3, 5, 4)))
TRIES, NEED, ROUNDS = 20, 19, (14, 17, 20)
# FMEA: failure, severity, how often, how hard to notice
RISKS = (("A wire pulls out of the SPARK", 9, 3, 6), ("The roller shaft bends", 7, 4, 3), ("Grit in a bearing", 4, 5, 4), ("The chain jumps off", 8, 2, 5))
CAUSES = (("loose wire", 9), ("chain", 5), ("code", 3), ("jam", 2), ("other", 1))
# Tasks: name, days, the tasks it waits for
TASKS = (("Design", 5, ()), ("Order parts", 7, ("Design",)), ("Cut parts", 3, ("Design",)), ("Code (simulator)", 8, ("Design",)),
         ("Assemble", 4, ("Order parts", "Cut parts")), ("Wire", 3, ("Assemble",)), ("Test", 5, ("Wire", "Code (simulator)")))
# Material: density lb/in^3, yield (PLA: breaking) psi, modulus psi. Aluminum 6061-T6; polycarbonate TUFFAK GP; 1018 cold drawn; printed PLA, Jabil PLA3100
MATS = (("Aluminum 6061-T6", 0.098, 40000, 10.0e6), ("Steel 1018", 0.284, 53700, 29.7e6), ("Polycarbonate", 0.0434, 9000, 0.34e6), ("Printed PLA", 0.0448, 6800, 0.47e6))
RATIOS = (20, 60, 180)
WAY = ((2, 2), (4, 7), (12, 7), (14, 2))
SEEN = (11.6, 6.7)
YEARS = ((1852, "Civil engineers"), (1880, "Mechanical engineers"), (1884, "Electrical engineers"), (1908, "Chemical engineers"))


def schedule():
    start, end = {}, {}
    for name, days, after in TASKS:
        start[name] = max([end[a] for a in after], default=0)
        end[name] = start[name] + days
    late = {}
    for name, days, _ in reversed(TASKS):
        late[name] = min([late[t] - d for t, d, a in TASKS if name in a], default=max(end.values()))
    return start, end, {k: late[k] - end[k] for k in end}


def numbers():
    n = {}
    n["totals"] = [sum(w * s[i] for _, w, s in MATRIX) for i in range(3)]
    swap = {"Fast to pick up": 3, "Easy to build": 5}
    n["swapped"] = [sum(swap.get(k, w) * s[i] for k, w, s in MATRIX) for i in range(3)]
    n["most"] = 5 * sum(w for _, w, _ in MATRIX)
    n["pct"] = [100 * r / TRIES for r in ROUNDS]
    n["rule3"] = 100 * 3 / TRIES
    n["rpn"] = [s * o * d for _, s, o, d in RISKS]
    n["rpn_fixed"] = 9 * 1 * 6
    n["ten99"], n["ten999"] = 100 * 0.99 ** 10, 100 * 0.999 ** 10
    n["event99"], n["event999"] = 100 * 0.99 ** 120, 100 * 0.999 ** 120
    # Six Sigma: 8 bad crimps in 400
    n["dpmo"] = 8 / 400 * 1e6
    n["sigma"] = NormalDist().inv_cdf(1 - 8 / 400) + 1.5
    n["six"] = (1 - NormalDist().cdf(4.5)) * 1e6
    n["lost"] = sum(k for _, k in CAUSES)
    n["top2"] = 100 * (CAUSES[0][1] + CAUSES[1][1]) / n["lost"]
    start, end, slack = schedule()
    n["days"], n["slack_cut"], n["slack_code"] = max(end.values()), slack["Cut parts"], slack["Code (simulator)"]
    # calipers
    n["cal"], n["mic"] = 1.1 + 0.024, 0.4 + 0.075 + 0.012
    n["three"] = (1.124, 1.126, 1.125)
    n["mean"], n["spread"] = sum(n["three"]) / 3, max(n["three"]) - min(n["three"])
    # a 6 x 12 x 1/4 in plate
    n["plate"] = [6 * 12 * 0.25 * d for _, d, _, _ in MATS]
    n["stiff"] = [e / MATS[2][3] for *_, e in MATS]
    n["steel_e"], n["steel_d"] = MATS[1][3] / MATS[0][3], MATS[1][1] / MATS[0][1]
    # the arm: 6 lb at 12 in and a 4 lb piece at 26 in, a NEO V1.1 (2.6 N m at 105 A, 5676 rpm), 80% of the push gets through
    n["arm"] = 6 * 12 + 4 * 26
    n["kt"] = 2.6 / 105 / (LBF * IN)                       # in lb per amp
    n["neo40"] = 40 * n["kt"]
    for r in RATIOS:
        n[f"push{r}"] = n["neo40"] * r * 0.8
        n[f"hold{r}"] = n["arm"] / (r * 0.8 * n["kt"])
        n[f"deg{r}"] = 5676 / r * 6                        # degrees a second with no load
    n["arm_at_motor"] = n["arm"] / (60 * 0.8)
    n["margin"] = n["push60"] / n["arm"]
    n["payload"] = (n["push60"] / 2 - 72) / 26
    # driving 10 ft on a 3 in diameter wheel, 4.71 to 1
    n["around"] = math.pi * 3
    n["per_turn"] = n["around"] / 4.71
    n["turns"] = 120 / n["per_turn"]
    n["counts"] = n["turns"] * 42
    n["worn_in"] = 120 * 2.9 / 3
    n["brake_ft"] = 5 ** 2 / (2 * 10)
    n["drive_s"] = 10 / 5 + 5 / 10
    # the path
    n["leg"] = [math.dist(a, b) for a, b in zip(WAY, WAY[1:])]
    n["route"], n["straight"] = sum(n["leg"]), math.dist(WAY[0], WAY[-1])
    n["head"] = [math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) for a, b in zip(WAY, WAY[1:])]
    n["off"] = math.dist(SEEN, WAY[2])
    n["re_head"] = math.degrees(math.atan2(WAY[3][1] - SEEN[1], WAY[3][0] - SEEN[0]))
    n["re_leg"] = math.dist(SEEN, WAY[3])
    (ax, ay), (bx, by) = SEEN, WAY[3]                      # how close the new leg passes to the wall's corner, (10, 5)
    n["corner"] = abs((bx - ax) * (5 - ay) - (by - ay) * (10 - ax)) / n["re_leg"]
    n["half_diag"] = math.hypot(16, 16) / 12               # a robot 32 in square, bumpers on
    n["stock23"] = 4.664 / 1.09
    return n


N = numbers()


class Cls(Once):
    def __init__(self, name, title, sub, h, desc, dur=7):
        super().__init__(name, title, sub, h, desc, dur)
        self.path, self.key = f"class/{name}.svg", "cl-" + name

    def box(self, x, y, w, s, col=INK, fill=PALE, h=32, size=13, bold=False):
        self.rect(x, y, w, h, fill, col, 2, 5)
        lines = s.split("|")
        for i, t in enumerate(lines):
            self.text(x + w / 2, y + h / 2 + 5 + (i - (len(lines) - 1) / 2) * 16, t, size, anchor="middle", bold=bold)

    def show(self, name, at):
        self.group(self.fade(name, at))

    def lines(self, x, y, rows, size=13, step=20, fill=INK):
        for i, s in enumerate(rows):
            self.text(x, y + step * i, s, size, fill)

    def ball(self, x, y, r):
        self.circle(x, y, r, "#fff59d", INK, 1.8)


# ------------------------------------------------------------------------- design

def design_process():
    f = Cls("design-process", "The design process is a loop", "Each step, for a new intake that picks up balls.", 400,
            "Eight steps. Define, research, brainstorm and choose run left to right; prototype, test, improve and finish run below them. An arrow goes from improve back to brainstorm: "
            "most ideas go around more than once.", 8)
    steps = (("1 Define", "What must it do?", "19 of 20 balls"), ("2 Research", "What has worked", "before?"), ("3 Brainstorm", "Many ideas,", "no judging yet"), ("4 Choose", "Score them on", "what matters"),
             ("5 Prototype", "Plywood and a", "spare motor"), ("6 Test", "20 tries: count", "the misses"), ("7 Improve", "Change one thing,", "test again"), ("8 Finish", "Build it, write it", "up, share it"))
    for i, (name, a, b) in enumerate(steps):
        x, y = 14 + 126 * (i % 4), 66 if i < 4 else 226
        col = BLUE if i < 4 else GREEN
        f.show(f"s{i}", 0.4 + 0.7 * i)
        f.rect(x, y, 112, 84, "#e3f2fd" if i < 4 else "#e8f5e9", col, 2, 6)
        f.text(x + 56, y + 24, name, 14, col, True, "middle")
        f.text(x + 56, y + 48, a, 12, anchor="middle")
        f.text(x + 56, y + 66, b, 12, anchor="middle")
        f.end()
        if i % 4 < 3:
            f.arrow(x + 112, y + 42, x + 126, y + 42, INK, 2)
    f.path_([(448, 150), (448, 188), (70, 188)], INK, 2)
    f.arrow(70, 188, 70, 224, INK, 2)
    f.group(f.fade("back", 6))
    f.path_([(322, 310), (322, 336), (508, 336)], ORANGE, 2.5)
    f.path_([(508, 336), (508, 58), (322, 58)], ORANGE, 2.5)
    f.arrow(322, 56, 322, 66, ORANGE, 2)
    f.text(16, 340, "Not good enough? Around again.", 14, ORANGE, True)
    f.end()
    f.text(16, 366, "Failing a test early costs an afternoon. Failing at a match costs the match.", 12, MUTED)
    f.text(16, 386, "Everything goes in the engineering notebook, the ideas you drop too.", 12, MUTED)
    return f


def design_requirements():
    f = Cls("design-requirements", "Limits and goals, with numbers", "Drawn to scale: what the 2026 rules leave for an intake.", 430,
            "A robot from the side, to scale: a frame 27 inches long under a 30 inch height limit. An intake reaches 11 inches past the frame; the limit is 12 inches. A ball 5.9 inches across is on the floor. "
            "Below, three constraints and three goals.")
    s, floor, x0 = 6.6, 292, 250
    f.line(16, floor, 504, floor, INK, 2)
    f.rect(x0, floor - 8 * s, 27 * s, 5 * s, STEEL, INK, 2, 3)
    f.text(x0 + 13.5 * s, floor - 4.6 * s, "frame: 27 in", 13, bold=True, anchor="middle")
    for d in (4, 23):
        f.circle(x0 + d * s, floor - 1.5 * s, 1.5 * s, "#37474f", INK)
    f.line(x0 - 12 * s, floor - 30 * s, x0 + 27 * s, floor - 30 * s, RED, 2, 'stroke-dasharray="7 5"')
    f.text(x0 + 27 * s, floor - 30 * s + 18, "height limit: 30.0 in (R107)", 13, RED, True, "end")
    f.line(x0 - 12 * s, floor - 30 * s, x0 - 12 * s, floor, RED, 2, 'stroke-dasharray="7 5"')
    f.text(x0 - 12 * s - 6, floor - 22 * s, "reach limit:", 13, RED, True, "end")
    f.text(x0 - 12 * s - 6, floor - 22 * s + 18, "12 in (R105)", 13, RED, True, "end")
    f.group(f.anim("arm", f"transform-origin: {x0 + 6}px {floor - 7 * s:g}px;", [(0.8 + 1.4 * i / 10, f"transform: rotate({80 * (1 - i / 10):.1f}deg);") for i in range(11)]))
    f.line(x0 + 6, floor - 7 * s, x0 - 9 * s, floor - 6.4 * s, ORANGE, 7, 'stroke-linecap="round"')
    f.circle(x0 - 9 * s, floor - 6.4 * s, 2 * s, ORANGE, INK, 2)
    f.end()
    f.ball(x0 - 13.6 * s, floor - 2.95 * s, 2.95 * s)
    f.text(x0 - 17.2 * s, floor - 14, "ball: 5.9 in", 13, anchor="end")
    f.show("dim", 2.6)
    y = floor - 13 * s
    f.line(x0 - 11 * s, y - 6, x0 - 11 * s, floor - 6.4 * s, INK, 1)
    f.line(x0, y - 6, x0, floor - 8 * s, INK, 1)
    f.arrow(x0 - 30, y, x0 - 11 * s, y, INK, 1.4)
    f.arrow(x0 - 30, y, x0, y, INK, 1.4)
    f.text(x0 + 6, y + 4, "reaches 11 in: 1 in to spare", 13, bold=True)
    f.end()
    f.text(16, 322, "Constraints: it must", 14, RED, True)
    f.lines(16, 344, ("reach 12 in or less past the frame", "keep the robot 30.0 in tall or less", "weigh 10 lb or less (our own budget)"))
    f.text(270, 322, "Goals: it should", 14, GREEN, True)
    f.lines(270, 344, ("pick up 19 balls of 20", "take one in under 1 second", "come off with 4 bolts, in 5 minutes"))
    f.text(16, 416, "Every line can be checked with a ruler, a scale or a watch.", 12, MUTED)
    return f


def design_choose():
    f = Cls("design-choose", "A decision matrix", f"Weight × score, added up. The most possible is {N['most']}.", 420,
            f"A table: four criteria with weights 5, 4, 2 and 3, and scores from 1 to 5 for a roller, a scoop and a claw. Totals {N['totals'][0]}, {N['totals'][1]} and {N['totals'][2]}. "
            f"Below: with the weights of speed and easy to build swapped, {N['swapped'][0]}, {N['swapped'][1]} and {N['swapped'][2]}: roller and scoop tie.", 8)
    xs = (290, 375, 460)
    f.text(16, 78, "What matters", 13, MUTED)
    f.text(212, 78, "Weight", 13, MUTED, anchor="middle")
    for x, name, col in zip(xs, IDEAS, (GREEN, BLUE, ORANGE)):
        f.text(x, 78, name, 14, col, True, "middle")
    for i, (name, w, sc) in enumerate(MATRIX):
        y = 90 + 38 * i
        f.rect(12, y, 496, 34, PALE if i % 2 == 0 else "#ffffff")
        f.text(20, y + 22, name, 13)
        f.text(212, y + 22, str(w), 14, bold=True, anchor="middle")
        f.show(f"r{i}", 0.6 + 0.8 * i)
        for x, v in zip(xs, sc):
            f.text(x, y + 22, f"{w} × {v} = {w * v}", 13, anchor="middle")
        f.end()
    f.line(12, 248, 508, 248, INK, 1.5)
    f.show("tot", 4)
    f.text(20, 272, "Total", 14, bold=True)
    for x, v, col in zip(xs, N["totals"], (GREEN, BLUE, ORANGE)):
        f.text(x, 273, str(v), 18, col, True, "middle")
    f.end()
    f.line(16, 292, 504, 292, LINE)
    f.text(16, 314, "Is it a safe choice? Swap two weights and look again.", 14, bold=True)
    f.text(16, 334, "Speed 3 instead of 5, easy to build 5 instead of 3:", 13)
    for i, (name, v, col) in enumerate(zip(IDEAS, N["swapped"], (GREEN, BLUE, ORANGE))):
        y = 344 + 20 * i
        f.text(76, y + 13, name, 13, col, True, "end")
        f.rect(84, y, 5 * v, 16, col, extra=f'class="{f.grow(f"b{i}", 84, y, "X", 5.2, 6)}"')
        f.text(92 + 5 * v, y + 13, str(v), 13, bold=True, cls=f.fade(f"v{i}", 6))
    f.lines(382, 366, ("A tie: the choice", "depends on speed."), 13, 18, RED)
    return f


def design_prototype():
    f = Cls("design-prototype", "Count the misses, change one thing", f"The goal, set before the first test: {NEED} of {TRIES}.", 392,
            f"Three rounds of {TRIES} tries. Round 1: {ROUNDS[0]} picked up. Round 2, roller 1/2 inch lower: {ROUNDS[1]}. Round 3, softer wheels: {ROUNDS[2]}. A dashed line marks the goal, {NEED}.", 8)
    x0, step = 24, 23.6
    for k, (got, what) in enumerate(zip(ROUNDS, ("Round 1: plywood and a spare motor", "Round 2: roller 1/2 in lower", "Round 3: softer wheels, same height"))):
        y = 78 + 88 * k
        ok = got >= NEED
        f.text(16, y, what, 14, bold=True)
        f.show(f"n{k}", 2.6 + 2.2 * k)
        f.text(504, y, f"{got} of {TRIES} = {c(N['pct'][k])}%" + (": meets the goal" if ok else ""), 14, GREEN if ok else RED, True, "end")
        f.end()
        for i in range(TRIES):
            hit = i < got
            cx = x0 + step * i + 8
            cls = f.fade(f"d{k}-{i}", 0.4 + 2.2 * k + 0.1 * i)
            f.group(cls)
            f.circle(cx, y + 28, 9, "#fff59d" if hit else "#ffffff", INK if hit else RED, 1.8)
            if not hit:
                f.line(cx - 5, y + 23, cx + 5, y + 33, RED, 2)
                f.line(cx - 5, y + 33, cx + 5, y + 23, RED, 2)
            f.end()
        gx = x0 + step * (NEED - 1) + 8 + step / 2
        f.line(gx, y + 12, gx, y + 46, GREEN, 2, 'stroke-dasharray="4 3"')
        f.text(gx + 4, y + 60, "goal", 12, GREEN, anchor="end")
    f.line(16, 330, 504, 330, LINE)
    f.text(16, 352, "Two changes at once, and you won't know which one worked.", 13, bold=True)
    f.text(16, 374, f"20 of 20 is not \"never fails\": the true miss rate could still be up to about {c(N['rule3'])}%.", 12, MUTED)
    return f


def design_failure():
    f = Cls("design-failure", "Which failure to fix first", "Severity × how often × how hard to notice, each from 1 to 10.", 400,
            "Bars of the risk number for four failures: " + ", ".join(f"{r[0].lower()} {v}" for r, v in zip(RISKS, N["rpn"]))
            + f". Tying the wire down takes the first from {N['rpn'][0]} to {N['rpn_fixed']}. Below, parts in a chain: ten parts that each work 99% of the time give {c(N['ten99'], 1)}%.", 7)
    s = 2.3
    for i, ((name, a, b, d), v) in enumerate(sorted(zip(RISKS, N["rpn"]), key=lambda t: -t[1])):
        y = 66 + 46 * i
        f.text(16, y + 12, name, 13, bold=True)
        f.text(504, y + 12, f"{a} × {b} × {d}", 13, MUTED, anchor="end")
        f.rect(16, y + 18, s * v, 18, RED if i == 0 else STEEL, extra=f'class="{f.grow(f"b{i}", 16, y, "X", 0.4 + 0.4 * i, 1 + 0.4 * i)}"')
        f.text(24 + s * v, y + 32, str(v), 14, bold=True)
    f.show("fix", 3.4)
    f.rect(16, 84, s * N["rpn_fixed"], 18, GREEN)
    f.text(22, 98, f"tied down: {N['rpn_fixed']}", 13, "#ffffff", True)
    f.end()
    f.line(16, 262, 504, 262, LINE)
    f.text(16, 284, "Ten parts in a row, each 99% sure to last a match", 14, bold=True)
    for i in range(10):
        f.box(16 + 40 * i, 296, 32, "99", STEEL, PALE, 28, 12)
        if i:
            f.line(8 + 40 * i, 310, 16 + 40 * i, 310, INK, 2)
    f.show("tot", 5)
    f.text(424, 316, f"= {c(N['ten99'], 1)}%", 17, RED, True)
    f.end()
    f.text(16, 348, f"All ten last one match {c(N['ten99'], 1)}% of the time, and 12 matches in a row only {c(N['event99'])}%.", 13)
    f.text(16, 370, f"Make each part 99.9% sure and 12 matches becomes {c(N['event999'])}%.", 13)
    f.text(16, 390, "Example numbers. The point is how fast small risks add up.", 12, MUTED)
    return f


def eng_notebook():
    f = Cls("eng-notebook", "One page, done right", "Seven things a stranger needs to trust it.", 440,
            "A notebook page: number and title at the top, a dated entry in ink, a labeled sketch, a test table, one mistake crossed out with a single line and initials, the empty space at the bottom struck through, "
            "and signatures of the author and a witness.", 8)
    f.rect(16, 62, 320, 356, "#fffdf5", INK, 2, 4)
    f.line(48, 62, 48, 418, "#ef9a9a", 1.5)
    f.text(58, 84, "Intake prototype, round 2", 14, bold=True)
    f.text(326, 84, "p. 31", 13, bold=True, anchor="end")
    f.text(58, 104, "Tue, week 2, 4:10 to 6:00 PM", 13)
    f.text(58, 128, "Goal: 19 of 20 balls. Change: roller lower.", 12)
    f.line(66, 196, 200, 196, INK, 2)
    f.circle(110, 160, 14, "#ffffff", ORANGE, 3)
    f.ball(154, 178, 18)
    f.line(96, 160, 72, 160, INK, 1)
    f.line(76, 160, 76, 196, INK, 1.2)
    f.text(58, 214, "roller 4.0 in up, ball 5.9 in", 12)
    for i, (a, b) in enumerate((("tries", "20"), ("in", "17"), ("jams", "3"))):
        f.rect(216, 144 + 22 * i, 60, 22, "none", INK, 1)
        f.rect(276, 144 + 22 * i, 44, 22, "none", INK, 1)
        f.text(222, 160 + 22 * i, a, 12)
        f.text(298, 160 + 22 * i, b, 12, anchor="middle")
    f.text(58, 242, "Compression 1.4 in", 13)
    f.line(56, 238, 176, 238, RED, 2)
    f.text(184, 242, "1.9 in  (initials)", 13)
    f.text(58, 266, "Why 3 jams: the ball stopped at the plate.", 12)
    f.text(58, 286, "Next: softer wheels, same height.", 12)
    f.line(58, 300, 326, 352, INK, 1.5)
    f.text(58, 378, "Author: ____________  date", 12)
    f.text(58, 402, "Read by: ___________  date", 12)
    notes = ((78, "1", "number and title", 336), (102, "2", "date and time", 336), (128, "3", "goal and change", 336), (176, "4", "sketch, sizes, data", 336),
             (242, "5", "one line, never erased", 336), (326, "6", "empty space struck", 336), (390, "7", "signed and dated", 336))
    for i, (y, k, t, x) in enumerate(notes):
        f.show(f"k{i}", 0.5 + 0.8 * i)
        f.circle(356, y - 4, 10, BLUE)
        f.text(356, y + 1, k, 13, "#ffffff", True, "middle")
        f.text(374, y + 1, t, 13)
        f.end()
    f.text(16, 434, "Bound pages, ink, no gaps: nobody can say a page was added later.", 12, MUTED)
    return f


def drawing_views():
    f = Cls("drawing-views", "One block, three views", "Third-angle: each view sits on the side you look from.", 470,
            "A bearing block 3 inches wide, 2 high and 1 deep. The top view is above the front view and the right side view is to its right. The front view shows the 1.125 inch bearing hole and the .75 inch hole through; "
            "the top and side show them as dashed hidden lines with center lines. Section A-A cuts through the middle: solid metal is hatched. Dimensions are in inches.", 6)
    s = 50
    fx, fy = 62, 200                      # front view, top left; 3 wide, 2 high
    tx, ty = fx, 78                       # top view; 1 deep
    rx, ry = 270, fy                      # right side view
    sx, sy = 420, fy                      # section
    cx, cy = fx + 1.5 * s, fy + 1 * s
    R, r = 1.125 / 2 * s, 0.75 / 2 * s
    dash = 'stroke-dasharray="7 4"'
    cen = 'stroke-dasharray="16 4 4 4"'
    f.rect(fx, fy, 3 * s, 2 * s, "#f5f7f8", INK, 2.5)
    f.circle(cx, cy, R, "#ffffff", INK, 2.5)
    f.circle(cx, cy, r, "#ffffff", INK, 2.5)
    f.line(cx - 40, cy, cx + 40, cy, BLUE, 1.2, cen)
    f.line(cx, cy - 40, cx, cy + 40, BLUE, 1.2, cen)
    f.text(fx, fy - 8, "front", 13, bold=True)
    f.rect(tx, ty, 3 * s, 1 * s, "#f5f7f8", INK, 2.5)          # front face is the lower edge
    f.text(tx, ty - 8, "top", 13, bold=True)
    for q, a, b in ((R, 0.5, 1), (r, 0, 0.5)):
        for sg in (-1, 1):
            f.line(cx + sg * q, ty + a * s, cx + sg * q, ty + b * s, INK, 1.6, dash)
    f.line(cx - R, ty + 0.5 * s, cx + R, ty + 0.5 * s, INK, 1.6, dash)
    f.line(cx, ty - 8, cx, ty + s + 8, BLUE, 1.2, cen)
    f.rect(rx, ry, 1 * s, 2 * s, "#f5f7f8", INK, 2.5)          # front face is the left edge
    f.text(rx, ry - 8, "right side", 13, bold=True)
    for q, a, b in ((R, 0, 0.5), (r, 0.5, 1)):
        for sg in (-1, 1):
            f.line(rx + a * s, cy + sg * q, rx + b * s, cy + sg * q, INK, 1.6, dash)
    f.line(rx + 0.5 * s, cy - R, rx + 0.5 * s, cy + R, INK, 1.6, dash)
    f.line(rx - 8, cy, rx + s + 8, cy, BLUE, 1.2, cen)
    # section A-A, seen from the right, front face on the left
    f.show("sec", 3)
    f.text(sx - 8, sy - 8, "section A-A", 13, bold=True)
    for y0, y1, sg in ((sy, cy - R, -1), (cy + R, sy + 2 * s, 1)):
        ya, yb = (sy, cy - r) if sg < 0 else (cy + r, sy + 2 * s)
        pts = [(sx, y0), (sx + 0.5 * s, y0), (sx + 0.5 * s, ya), (sx + s, ya), (sx + s, yb), (sx + 0.5 * s, yb), (sx + 0.5 * s, y1), (sx, y1)]
        f.add(f'<clipPath id="cv{sg + 1}"><path d="M' + "L".join(f"{x:g} {y:g}" for x, y in pts) + 'Z"/></clipPath>')
        f.add(f'<g clip-path="url(#cv{sg + 1})">')
        for k in range(-2, 24):
            f.line(sx - 60 + 8 * k, sy + 2 * s, sx - 60 + 8 * k + 2 * s, sy, MUTED, 1)
        f.end()
    f.rect(sx, sy, s, 2 * s, "none", INK, 2.5)
    for sg in (-1, 1):
        f.line(sx, cy + sg * R, sx + 0.5 * s, cy + sg * R, INK, 2.5)
        f.line(sx + 0.5 * s, cy + sg * r, sx + s, cy + sg * r, INK, 2.5)
    f.line(sx + 0.5 * s, cy - R, sx + 0.5 * s, cy + R, INK, 2.5)
    f.line(sx - 8, cy, sx + s + 8, cy, BLUE, 1.2, cen)
    f.end()
    # cutting plane, dimensions
    f.line(cx, fy - 22, cx, fy - 2, RED, 2.5)
    f.line(cx, fy + 2 * s + 2, cx, fy + 2 * s + 18, RED, 2.5)
    f.text(cx + 6, fy - 12, "A", 13, RED, True)
    f.text(cx + 6, fy + 2 * s + 16, "A", 13, RED, True)
    y = fy + 2 * s + 30
    for x in (fx, fx + 3 * s):
        f.line(x, fy + 2 * s + 4, x, y + 6, MUTED, 1)
    f.arrow(cx - 20, y, fx, y, MUTED, 1.2)
    f.arrow(cx + 20, y, fx + 3 * s, y, MUTED, 1.2)
    f.text(cx, y + 5, "3.00", 13, anchor="middle")
    for yy in (fy, fy + 2 * s):
        f.line(fx - 28, yy, fx - 4, yy, MUTED, 1)
    f.arrow(fx - 22, cy - 12, fx - 22, fy, MUTED, 1.2)
    f.arrow(fx - 22, cy + 12, fx - 22, fy + 2 * s, MUTED, 1.2)
    f.text(fx - 22, cy + 5, "2.00", 13, anchor="middle")
    f.line(cx + R * 0.7, cy - R * 0.7, 240, 158, MUTED, 1.2)
    f.text(244, 154, "Ø1.125, .50 deep; Ø.75 through", 13)
    f.text(sx + s / 2, sy + 2 * s + 22, "1.00", 13, anchor="middle")
    f.line(16, 356, 504, 356, LINE)
    f.text(16, 376, "The lines are a code", 14, bold=True)
    for i, (extra, col, w, t) in enumerate((("", INK, 2.5, "visible edge: thick"), (dash, INK, 1.6, "hidden edge: dashes"), (cen, BLUE, 1.2, "center: long, short, long"),
                                            ("", MUTED, 1.0, "dimension: thin"), ("", RED, 2.5, "cutting plane: where it's cut"))):
        x, y = 16 + 250 * (i % 2), 398 + 22 * (i // 2)
        f.line(x, y - 4, x + 48, y - 4, col, w, extra)
        f.text(x + 58, y, t, 13)
    f.text(266, 442, "hatching: solid metal, sliced", 13)
    f.text(16, 462, "Colors are only to tell the lines apart here. Real drawings are black.", 12, MUTED)
    return f


def drawing_cad():
    f = Cls("drawing-cad", "Sketch, part, drawing", "The same bearing block in Onshape.", 330,
            "Three stages. A blue sketch that can still move turns black when its sizes are set: 3.00 by 2.00 with a hole 1.125 across. The sketch is pulled out 1 inch into a solid block. The drawing is made from the part.", 7)
    f.text(16, 78, "1 Sketch", 14, bold=True)
    f.text(190, 78, "2 Extrude 1.00 in", 14, bold=True)
    f.text(366, 78, "3 Drawing", 14, bold=True)
    x, y, w, h = 28, 110, 114, 76
    for name, col in (("blue", BLUE), ("black", INK)):
        cls = f.anim(name, "opacity: 1;" if name == "black" else "opacity: 0;", [(1.8, "opacity: 0;" if name == "black" else "opacity: 1;"), (2.2, "opacity: 1;" if name == "black" else "opacity: 0;")])
        f.group(cls)
        f.rect(x, y, w, h, "none", col, 2.5)
        f.circle(x + w / 2, y + h / 2, 1.125 / 2 * 38, "none", col, 2.5)
        f.end()
    f.show("dims", 1.4)
    f.text(x + w / 2, y + h + 18, "3.00", 13, anchor="middle")
    f.text(x + w + 4, y + h / 2 + 4, "2.00", 13)
    f.text(x + w / 2, y + h / 2 + 5, "Ø1.125", 12, anchor="middle")
    f.end()
    f.arrow(156, 200, 184, 200, MUTED, 2)
    # an isometric-looking block: depth up and to the right
    f.show("solid", 3)
    x, d = 194, 24
    f.add(f'<path d="M{x} {y}l{d} {-d}h{w}v{h}l{-d} {d}h{-w}Z" fill="{STEEL}" stroke="{INK}" stroke-width="2"/>')
    f.rect(x, y, w, h, "#cfd8dc", INK, 2)
    f.line(x + w, y, x + w + d, y - d, INK, 2)
    f.circle(x + w / 2, y + h / 2, 1.125 / 2 * 38, "#90a4ae", INK, 2)
    f.circle(x + w / 2, y + h / 2, 0.75 / 2 * 38, "#ffffff", INK, 2)
    f.end()
    f.arrow(338, 200, 362, 200, MUTED, 2)
    f.show("sheet", 4.4)
    f.rect(370, 92, 134, 110, "#ffffff", INK, 2)
    f.rect(382, 134, 48, 32, "none", INK, 1.6)
    f.circle(406, 150, 9, "none", INK, 1.6)
    f.rect(382, 108, 48, 16, "none", INK, 1.6)
    f.rect(442, 134, 16, 32, "none", INK, 1.6)
    f.rect(430, 178, 74, 24, PALE, INK, 1.4)
    f.text(467, 194, "title block", 12, anchor="middle")
    f.end()
    f.line(16, 232, 504, 232, LINE)
    f.lines(16, 254, ("Blue lines can still move. Give every line a size or a rule until they all turn black.",
                      "Change 3.00 to 3.25 in the sketch, and the part and the drawing both follow."), 12)
    f.text(16, 306, "Units, material, tolerance, name, date and version go in the title block.", 12, MUTED)
    return f


def quality():
    f = Cls("quality", "Fix the tall bars first", f"Example: why {N['lost']} matches went wrong.", 410,
            "DMAIC in five boxes: define, measure, analyze, improve, control. Below, a Pareto chart of causes: " + ", ".join(f"{a} {b}" for a, b in CAUSES)
            + f". A line adds them up: the first two make {c(N['top2'])} percent.", 7)
    for i, (a, b) in enumerate((("Define", "the problem"), ("Measure", "how often"), ("Analyze", "why"), ("Improve", "fix the cause"), ("Control", "keep it fixed"))):
        x = 14 + 100 * i
        f.show(f"d{i}", 0.3 + 0.5 * i)
        f.rect(x, 62, 92, 48, "#e3f2fd", BLUE, 2, 5)
        f.text(x + 46, 82, a, 14, BLUE, True, "middle")
        f.text(x + 46, 101, b, 12, anchor="middle")
        f.end()
    x0, base, s = 60, 344, 9.6
    f.line(x0, base, 470, base, INK, 1.6)
    for v in (0, 5, 10, 15, 20):
        f.line(x0 - 5, base - s * v, x0, base - s * v, INK, 1.2)
        f.text(x0 - 9, base - s * v + 4, str(v), 12, MUTED, anchor="end")
        f.text(476, base - s * v + 4, f"{5 * v}%", 12, ORANGE)
    f.line(x0, base, x0, base - 192, INK, 1.2)
    f.text(16, 140, "matches", 12, MUTED)
    run, pts = 0, []
    for i, (name, k) in enumerate(CAUSES):
        x = x0 + 14 + 80 * i
        f.rect(x, base - s * k, 56, s * k, RED if i < 2 else STEEL, INK, 1.2, extra=f'class="{f.grow(f"b{i}", x, base, "Y", 2.8 + 0.3 * i, 3.4 + 0.3 * i)}"')
        f.text(x + 28, base + 17, name, 13, anchor="middle")
        f.text(x + 28, base - s * k + 17 if k > 2 else base - s * k - 5, str(k), 13, "#ffffff" if i < 2 else INK, True, "middle")
        run += k
        pts.append((x + 28, base - s * run))
    f.show("cum", 5)
    f.path_(pts, ORANGE, 2.5)
    for p in pts:
        f.circle(*p, 4, ORANGE)
    f.text(pts[1][0] + 10, pts[1][1] + 18, f"two causes: {c(N['top2'])}%", 13, ORANGE, True)
    f.end()
    f.text(16, 384, f"Bad crimps, 8 of 400: {c(N['dpmo'])} defects in a million. Six Sigma's target is 3.4.", 13, bold=True)
    f.text(16, 402, "Example numbers.", 12, MUTED)
    return f


def project_plan():
    start, end, slack = schedule()
    f = Cls("project-plan", "The longest chain sets the date", f"A Gantt chart: each bar is a task, in working days. Ready on day {N['days']}.", 400,
            f"A Gantt chart of seven tasks. The red chain, design, order parts, assemble, wire and test, takes {N['days']} days and has no slack. Cutting parts has {N['slack_cut']} days of slack and code has {N['slack_code']}.", 8)
    x0, s = 140, 14.6
    top = 84
    for d in range(0, 25, 4):
        f.line(x0 + s * d, top - 8, x0 + s * d, top + 7 * 32, LINE, 1)
        f.text(x0 + s * d, top - 12, "day 0" if d == 0 else str(d), 12, MUTED, anchor="middle")
    for i, (name, days, after) in enumerate(TASKS):
        y = top + 32 * i
        crit = slack[name] == 0
        f.text(x0 - 8, y + 16, name, 13, bold=crit, anchor="end")
        if slack[name]:
            f.rect(x0 + s * end[name], y + 4, s * slack[name], 16, "none", MUTED, 1.2, 2, 'stroke-dasharray="4 3"')
        f.rect(x0 + s * start[name], y, s * days, 24, RED if crit else BLUE, INK, 1.2, 3, f'class="{f.grow(f"b{i}", x0 + s * start[name], y, "X", 0.4 + start[name] / 5, 0.4 + end[name] / 5)}"')
        f.text(x0 + s * (start[name] + days / 2), y + 17, str(days), 13, "#ffffff", True, "middle")
    f.text(x0 + s * 8.4, top + 2 * 32 + 16, f"slack {N['slack_cut']}", 12, MUTED)
    f.text(x0 + s * 13.5, top + 3 * 32 + 16, f"slack {N['slack_code']}", 12, MUTED)
    f.show("sum", 5.6)
    f.text(16, 336, f"Red, the critical path: 5 + 7 + 4 + 3 + 5 = {N['days']} days", 14, RED, True)
    f.text(16, 358, "One day late on a red task makes the whole robot one day late.", 13)
    f.text(16, 378, "To finish sooner, shorten a red one: order the parts from stock, not custom.", 13)
    f.end()
    return f


def team_work():
    f = Cls("team-work", "From an argument to a test", "Two people want different things. Ask why, then measure.", 380,
            "Two boxes: one wants chain because it can't slip, the other wants belt because it is light and quiet. Their reasons become a shared list: no slip at 40 amps, light, quick to replace. A bench test decides, "
            "and the notebook records it.", 7)
    f.box(16, 66, 226, "\"Use chain!\"", BLUE, "#e3f2fd", 36, 15, True)
    f.box(278, 66, 226, "\"Use a belt!\"", ORANGE, "#fff3e0", 36, 15, True)
    f.text(129, 124, "Why? It can't slip.", 13, BLUE, anchor="middle")
    f.text(391, 124, "Why? It's light and needs no oil.", 13, ORANGE, anchor="middle")
    f.show("a", 1)
    f.arrow(129, 132, 200, 160, INK, 2)
    f.arrow(391, 132, 320, 160, INK, 2)
    f.box(90, 162, 340, "What we both need: no slip at 40 A,|light, quick to replace", GREEN, "#e8f5e9", 48)
    f.end()
    f.show("b", 2.6)
    f.arrow(260, 210, 260, 230, INK, 2)
    f.box(90, 232, 340, "Test both on the bench this afternoon", INK, PALE, 34)
    f.end()
    f.show("c", 4.2)
    f.arrow(260, 266, 260, 286, INK, 2)
    f.box(90, 288, 340, "The lead decides from the numbers. Notebook.", INK, PALE, 34)
    f.end()
    f.text(16, 350, "People argue over answers. They usually agree on what the answer must do.", 13, bold=True)
    f.text(16, 370, "After the decision, everyone builds the one that was picked.", 12, MUTED)
    return f


def robot_systems():
    f = Cls("robot-systems", "One ball, five systems", "What happens when the driver pulls the intake trigger.", 440,
            "The trigger's signal goes from the gamepad to the laptop, by radio to the roboRIO, and over CAN to the SPARK MAX with ID 9. The battery's power goes through the main breaker and the PDH to the same SPARK. "
            "The motor turns the roller and the ball comes in. The motor's current goes back over CAN to the code.", 9)
    row1 = ((16, 100, "gamepad"), (146, 100, "laptop"), (276, 100, "radio"), (406, 98, "roboRIO"))
    f.text(16, 74, "Control and communication", 13, BLUE, True)
    for i, (x, w, t) in enumerate(row1):
        f.box(x, 82, w, t, BLUE, "#e3f2fd", 36)
        if i:
            f.arrow(x - 30, 100, x - 2, 100, BLUE, 2.5)
    f.text(16, 172, "Power", 13, RED, True)
    for i, (x, w, t) in enumerate(((16, 100, "battery"), (146, 100, "120 A breaker"), (276, 100, "PDH, 40 A"))):
        f.box(x, 180, w, t, RED, "#ffebee", 36)
        if i:
            f.arrow(x - 30, 198, x - 2, 198, RED, 2.5)
    f.box(406, 180, 98, "SPARK MAX|CAN ID 9", INK, PALE, 44)
    f.arrow(376, 198, 404, 198, RED, 2.5)
    f.arrow(440, 118, 440, 178, BLUE, 2.5)
    f.text(432, 146, "CAN: 80%", 12, BLUE, True, "end")
    f.arrow(478, 178, 478, 120, GREEN, 2.5)
    f.text(484, 162, "amps", 12, GREEN, True)
    f.text(16, 274, "Mechanism", 13, ORANGE, True)
    f.box(406, 284, 98, "NEO motor", ORANGE, "#fff3e0", 36)
    f.arrow(455, 224, 455, 282, RED, 2.5)
    f.arrow(404, 302, 364, 302, ORANGE, 2.5)
    f.text(384, 292, "gears", 12, anchor="middle")
    floor = 356
    f.line(16, floor, 380, floor, INK, 2)
    f.group(f.anim("roll", "transform-origin: 326px 302px;", [(4.5, "transform: rotate(0deg);"), (8, "transform: rotate(-720deg);")]))
    f.circle(326, 302, 24, ORANGE, INK, 2)
    f.line(326, 280, 326, 324, INK, 2)
    f.end()
    f.group(f.anim("ball", "", [(4.8, "transform: translate(-180px, 0px);"), (7, "transform: translate(0px, 0px);")]))
    f.ball(276, floor - 22, 22)
    f.end()
    f.text(16, 338, "the ball", 13)
    # the signal's path, a dot
    P = [(66, 100), (196, 100), (326, 100), (455, 100), (440, 118), (440, 180)]
    f.circle(440, 180, 7, BLUE, "#ffffff", 2)
    f.body[-1] = f.body[-1].replace("<circle", f'<circle class="{f.anim("sig", "opacity: 0;", [(0.5 + 0.7 * i, f"opacity: 1; transform: translate({x - 440}px, {y - 180}px);") for i, (x, y) in enumerate(P)] + [(4.6, "opacity: 0;")])}"')
    f.lines(16, 386, ("Control decides, communication carries, power pushes, the mechanism moves,",
                      "and sensing reports back. Break any one, and the ball stays on the floor."), 13)
    f.text(16, 430, "So when it does stay there, check them one at a time.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- the shop

def shop_safety():
    f = Cls("shop-safety", "Lockout, on a robot", "Six steps, in OSHA's order, before hands go in.", 420,
            "Six steps. Prepare: know what can move. Shut down: disable in the Driver Station. Isolate: open the main breaker and unplug the battery. Lock: keep the plug and put a tag on it. "
            "Release: lower the elevator, let springs go, wait for wheels to stop. Verify: the lights are off and enabling does nothing.", 8)
    steps = (("1 Prepare", "Know what can move,", "and what is lifted or sprung"), ("2 Shut down", "Disable it in the", "Driver Station"), ("3 Isolate", "Open the main breaker,", "unplug the battery"),
             ("4 Lock and tag", "Keep the battery plug", "with you; hang a tag"), ("5 Release", "Lower the elevator, let", "springs and wheels stop"), ("6 Verify", "Every light is off; try", "to enable: nothing moves"))
    for i, (a, b, d) in enumerate(steps):
        x, y = 16 + 166 * (i % 3), 64 + 124 * (i // 3)
        f.show(f"s{i}", 0.4 + 1.0 * i)
        f.rect(x, y, 156, 108, "#fff8e1" if i < 5 else "#e8f5e9", ORANGE if i < 5 else GREEN, 2, 6)
        f.text(x + 10, y + 26, a, 15, ORANGE if i < 5 else GREEN, True)
        f.text(x + 10, y + 56, b, 12)
        f.text(x + 10, y + 74, d if len(d) < 24 else d[:d.rfind(" ", 0, 24)], 12)
        if len(d) >= 24:
            f.text(x + 10, y + 92, d[d.rfind(" ", 0, 24) + 1:], 12)
        f.end()
    f.line(16, 320, 504, 320, LINE)
    f.text(16, 342, "Energy that stays after the battery is unplugged", 14, bold=True)
    f.lines(16, 364, ("A raised elevator or arm (gravity). A stretched spring or surgical tubing.", "A spinning flywheel. Compressed air, if you have it."), 13)
    f.text(16, 408, "Skip step 5 and an unplugged robot can still break a finger.", 12, RED, True)
    return f


def diamond(f, cx, cy, r, sym):
    f.add(f'<path d="M{cx} {cy - r}L{cx + r} {cy}L{cx} {cy + r}L{cx - r} {cy}Z" fill="#ffffff" stroke="{RED}" stroke-width="4"/>')
    if sym == "!":
        f.add(f'<path d="M{cx - 5} {cy - 22}h10l-3 26h-4Z" fill="{INK}"/>')
        f.circle(cx, cy + 13, 5, INK)
    elif sym == "flame":
        f.add(f'<path d="M{cx} {cy - 24}C{cx + 4} {cy - 12} {cx + 16} {cy - 6} {cx + 13} {cy + 6}C{cx + 11} {cy + 13} {cx + 5} {cy + 15} {cx} {cy + 15}C{cx - 8} {cy + 15} {cx - 14} {cy + 8} {cx - 12} {cy}'
              f'C{cx - 11} {cy - 5} {cx - 7} {cy - 7} {cx - 6} {cy - 12}C{cx - 3} {cy - 9} {cx - 2} {cy - 7} {cx - 2} {cy - 4}C{cx + 2} {cy - 9} {cx + 2} {cy - 16} {cx} {cy - 24}Z" fill="{INK}"/>')
        f.line(cx - 15, cy + 19, cx + 15, cy + 19, INK, 3)
    else:                                     # corrosion: liquid falling on a surface and on a hand
        for sx in (-14, 12):
            f.add(f'<path d="M{cx + sx - 9} {cy - 14}l16 -6l2 5l-16 6Z" fill="{INK}"/>')
            for d in (0, 6):
                f.circle(cx + sx - 5, cy - 4 + d, 1.8, INK)
        f.add(f'<path d="M{cx - 28} {cy + 6}h6q3 6 7 0h7v6h-20Z" fill="{INK}"/>')
        f.add(f'<path d="M{cx + 1} {cy + 7}h5q3 5 6 0h14q3 3 -1 5h-9l-3 3h-12Z" fill="{INK}"/>')


def shop_hazmat():
    f = Cls("shop-hazmat", "Read the label first", "The six parts of a chemical's label, on battery acid.", 440,
            "A chemical label with its six parts numbered: product name, signal word Danger, a red diamond with the corrosion symbol, the hazard statement, what to do, and who made it. Right: three pictograms, corrosion, flame and exclamation mark. "
            "Below: where a dead battery, a damaged lithium battery, an oily rag and an empty can go.", 7)
    f.rect(16, 64, 270, 206, "#ffffff", INK, 2, 4)
    f.text(28, 88, "Battery acid", 15, bold=True)
    f.text(28, 104, "(sulfuric acid in water)", 12)
    f.text(28, 134, "DANGER", 20, RED, True)
    diamond(f, 226, 118, 38, "corrosion")
    f.text(28, 168, "Causes severe skin burns and", 13)
    f.text(28, 185, "eye damage.", 13)
    f.text(28, 208, "Wear gloves and eye protection.", 12)
    f.text(28, 224, "On skin or in eyes: rinse with water.", 12)
    f.text(28, 254, "Maker's name, address, phone", 12)
    for i, (x, y) in enumerate(((126, 84), (124, 128), (272, 90), (108, 181), (250, 224), (210, 250))):
        f.show(f"n{i}", 0.5 + 0.6 * i)
        f.circle(x + (6 if i in (0, 1, 3) else 0), y, 9, BLUE)
        f.text(x + (6 if i in (0, 1, 3) else 0), y + 4.5, str(i + 1), 12, "#ffffff", True, "middle")
        f.end()
    f.lines(302, 82, ("1 what it is", "2 signal word: Danger", "   is worse than Warning", "3 pictogram", "4 what it can do", "5 what you must do", "6 who made it"), 13, 19)
    for x, sym, t in ((328, "flame", "catches fire"), (440, "!", "irritates")):
        diamond(f, x, 238, 30, sym)
        for i, word in enumerate(t.split()):
            f.text(x + 34, 236 + 15 * i, word, 12)
    f.line(16, 288, 504, 288, LINE)
    f.text(16, 310, "Where it goes", 14, bold=True)
    rows = (("Dead robot battery (lead, acid)", "a store that sells car batteries, or a recycler"), ("Swollen or damaged lithium pack", "outside, away from anything that burns; recycler"),
            ("Oily or solvent rag", "a metal can with a lid, emptied often"), ("Glue, paint, solvent left over", "the district's hazardous waste pickup"))
    for i, (a, b) in enumerate(rows):
        y = 332 + 22 * i
        f.text(16, y, a, 12, bold=True)
        f.text(222, y, b, 12)
    f.text(16, 428, "Never the trash or the sink. The safety data sheet, section 13, covers disposal.", 12, RED, True)
    return f


def measure_calipers():
    f = Cls("measure-calipers", f"Reading a caliper: {c(N['cal'], 3)} in", "The bar gives tenths. The dial gives thousandths.", 400,
            "A dial caliper closed on a bearing 1.124 inches across. The slide's edge has passed 1.1 on the bar, and the dial's needle points to 24 of 100 thousandths: 1.100 + .024 = 1.124 inches. "
            f"Below, the bearing measured in three directions: 1.124, 1.126 and 1.125, average {c(N['mean'], 3)}, spread {c(N['spread'], 3)}.", 7)
    s, x0, y0 = 150, 60, 108
    edge = x0 + s * N["cal"]
    f.rect(x0 - 24, y0, 460, 30, "#cfd8dc", INK, 2)
    f.add(f'<path d="M{x0 - 24} {y0 + 30}h24v94l-10 0l-14 -40Z" fill="#b0bec5" stroke="{INK}" stroke-width="2"/>')
    for i in range(0, 27):
        x = x0 + s * i / 10
        if x > x0 + 434:
            break
        f.line(x, y0 + 30 - (14 if i % 10 == 0 else 8), x, y0 + 30, INK, 1.4)
        if i % 10 == 0:
            f.text(x, y0 + 14, str(i // 10), 13, bold=True, anchor="middle")
        elif i == 5:
            f.text(x, y0 + 18, ".5", 12, anchor="middle")
    f.group(f.anim("slide", "", [(0.6 + 2 * i / 10, f"transform: translate({s * 0.9 * (1 - i / 10):.1f}px, 0px);") for i in range(11)]))
    f.add(f'<path d="M{edge:g} {y0 - 8}h120v46h-84l-10 46l-16 40l-10 0Z" fill="#90a4ae" stroke="{INK}" stroke-width="2"/>')
    dx, dy, r = edge + 74, y0 + 16, 34
    f.circle(dx, dy, r, "#ffffff", INK, 2)
    for k in range(0, 100, 10):
        a = math.radians(3.6 * k - 90)
        f.line(dx + (r - 6) * math.cos(a), dy + (r - 6) * math.sin(a), dx + r * math.cos(a), dy + r * math.sin(a), INK, 1.3)
    f.text(dx, dy - r + 17, "0", 12, anchor="middle")
    f.text(dx - r + 9, dy + 4, "75", 12)
    f.text(dx, dy + r - 9, "50", 12, anchor="middle")
    f.group(f.anim("needle", f"transform-origin: {dx:g}px {dy:g}px;", [(0.6 + 2 * i / 10, f"transform: rotate({360 * 9 * (1 - i / 10):.0f}deg);") for i in range(11)]))
    a = math.radians(3.6 * 24 - 90)
    f.line(dx, dy, dx + (r - 5) * math.cos(a), dy + (r - 5) * math.sin(a), RED, 2.5)
    f.end()
    f.circle(dx, dy, 3, INK)
    f.end()
    m = (x0 + edge) / 2
    f.circle(m, y0 + 30 + 84, s * N["cal"] / 2, "#fff8e1", ORANGE, 3)
    f.circle(m, y0 + 30 + 84, 0.25 * s, "#ffffff", ORANGE, 2)
    f.text(m, y0 + 118, "bearing", 12, anchor="middle")
    f.show("read", 3)
    f.lines(334, 190, ("bar: past 1.1", "dial: 24 → .024"), 14, 22)
    f.text(334, 242, f"{c(N['cal'], 3)} in", 20, RED, True)
    f.end()
    f.line(16, 320, 504, 320, LINE)
    f.text(16, 342, "Turn the bearing and measure again:  1.124   1.126   1.125", 14, bold=True)
    f.text(16, 364, f"Average {c(N['mean'], 3)} in. Largest - smallest = {c(N['spread'], 3)} in: that is how sure you are.", 13)
    f.text(16, 386, "First close the jaws: it must read 0. If not, zero it.", 12, MUTED)
    return f


def materials():
    f = Cls("materials", "Strong, stiff or light?", "The same plate, 6 × 12 × 1/4 in, in four materials.", 428,
            "Bars for aluminum, steel, polycarbonate and printed PLA. Weight of the plate: " + ", ".join(f"{m[0]} {c(w, 2)} pounds" for m, w in zip(MATS, N["plate"]))
            + ". Strength before it stays bent, and stiffness, as in the lesson's table.", 6)
    cols = (BLUE, INK, GREEN, ORANGE)
    parts = (("Weight, lb", N["plate"], 2, 0.0), ("Strength, thousand psi", [m[2] / 1000 for m in MATS], 1, 1.2), ("Stiffness (modulus), million psi", [m[3] / 1e6 for m in MATS], 2, 2.4))
    for k, (name, vals, d, t) in enumerate(parts):
        y0 = 76 + 106 * k
        f.text(16, y0, name, 14, bold=True)
        big = max(vals)
        for i, (m, v, col) in enumerate(zip(MATS, vals, cols)):
            y = y0 + 8 + 20 * i
            f.text(150, y + 13, m[0], 13, anchor="end")
            w = max(2, 280 * v / big)
            f.rect(158, y, w, 16, col, extra=f'class="{f.grow(f"b{k}{i}", 158, y, "X", 0.4 + t, 1.2 + t)}"')
            f.text(166 + w, y + 13, c(v, d if v < 10 else 1), 13, bold=True)
    f.text(16, 398, f"Steel is {c(N['steel_e'], 1)} times as stiff as aluminum, and {c(N['steel_d'], 1)} times as heavy.", 13, bold=True)
    f.text(16, 416, "Typical values from data sheets. PLA: it breaks instead of bending.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- controls

def arm_sizing():
    f = Cls("arm-sizing", "Can this motor hold this arm?", "6 lb of arm and a 4 lb piece, straight out: the hardest place.", 440,
            f"An arm straight out from its pivot: 6 pounds at 12 inches and a 4 pound piece at 26 inches, {c(N['arm'])} inch-pounds. Below, for gear ratios 20, 60 and 180 to 1: the push a NEO gives at 40 amps, "
            f"{c(N['push20'])}, {c(N['push60'])} and {c(N['push180'])} inch-pounds, beside a line at {c(N['arm'])}, and the arm's speed.", 7)
    px, py, s = 60, 132, 14
    f.rect(px - 16, py, 32, 66, STEEL, INK, 2)
    f.line(px, py, px + 26 * s, py, BLUE, 10, 'stroke-linecap="round"')
    f.circle(px, py, 11, "#ffffff", INK, 3)
    f.com(px + 12 * s, py)
    f.rect(px + 26 * s - 14, py - 14, 28, 28, "#fff59d", INK, 2, 3)
    f.show("w", 0.6)
    f.arrow(px + 12 * s, py + 12, px + 12 * s, py + 52, RED, 4)
    f.text(px + 12 * s + 10, py + 44, "6 lb", 14, RED, True)
    f.arrow(px + 26 * s, py + 16, px + 26 * s, py + 52, RED, 3)
    f.text(px + 26 * s + 10, py + 44, "4 lb", 14, RED, True)
    f.end()
    for y, d in ((92, 12), (72, 26)):
        f.arrow(px + 40, y, px, y, MUTED, 1.3)
        f.arrow(px + 40, y, px + d * s, y, MUTED, 1.3)
        f.rect(px + d * s / 2 - 22, y - 9, 44, 18, "#ffffff")
        f.text(px + d * s / 2, y + 4, f"{d} in", 13, anchor="middle")
    f.show("sum", 1.6)
    f.text(16, 222, f"6 × 12 + 4 × 26 = 72 + 104 = {c(N['arm'])} in·lb of twist at the pivot", 14, bold=True)
    f.end()
    f.line(16, 236, 504, 236, LINE)
    f.text(16, 256, "NEO V1.1 at 40 A, 80% getting through", 13, bold=True)
    f.text(504, 256, "fastest, no load", 13, MUTED, anchor="end")
    x0, k = 78, 300 / N["push180"]
    for i, r in enumerate(RATIOS):
        y = 268 + 36 * i
        v = N[f"push{r}"]
        ok = v >= 2 * N["arm"]
        f.text(x0 - 8, y + 18, f"{r}:1", 14, bold=True, anchor="end")
        f.rect(x0, y, k * v, 26, GREEN if ok else RED, extra=f'class="{f.grow(f"b{i}", x0, y, "X", 2.6 + 0.8 * i, 3.4 + 0.8 * i)}"')
        f.text(x0 + k * v + (24 if v < N["arm"] else 8), y + 18, f"{c(v)} in·lb", 13, bold=True)
        f.text(504, y + 18, f"{c(N[f'deg{r}'])}°/s", 13, anchor="end")
    f.line(x0 + k * N["arm"], 262, x0 + k * N["arm"], 378, INK, 2, 'stroke-dasharray="5 4"')
    f.text(x0 + k * N["arm"] + 4, 392, f"needed just to hold: {c(N['arm'])}", 13, bold=True)
    f.text(16, 414, f"20:1 can't lift it. 60:1 has {c(N['margin'], 1)} times what it needs. 180:1 is strong but slow.", 13)
    f.text(16, 432, "More ratio: more push, less speed, in the same proportion.", 12, MUTED)
    return f


def drive_distance():
    f = Cls("drive-distance", "10 feet, counted in motor turns", f"{c(N['turns'], 1)} turns of the motor, slowing down in time to stop.", 420,
            f"A robot drives 10 feet in {c(N['drive_s'], 1)} seconds. Below, its speed: up to 5 feet a second in half a second, steady, then down from {c(10 - N['brake_ft'], 2)} feet to a stop at 10. "
            f"A 3 inch wheel goes {c(N['around'], 2)} inches a turn; with 4.71 to 1 gearing, {c(N['per_turn'], 2)} inches for each motor turn.", 6)
    x0, s, y = 60, 42, 122
    f.line(20, y, 504, y, INK, 2)
    for d in range(0, 11, 2):
        f.line(x0 + s * d, y, x0 + s * d, y + 6, INK, 1.5)
        f.text(x0 + s * d, y + 20, f"{d}" + (" ft" if d == 10 else ""), 12, MUTED, anchor="middle")

    def at(t):
        return 5 * t * t if t < 0.5 else 1.25 + 5 * (t - 0.5) if t < 2 else 10 - 5 * (2.5 - t) ** 2
    fr = [(0.6 + 2 * i / 10, f"transform: translate({s * (at(i / 10) - 10):.1f}px, 0px);") for i in range(26)]
    f.group(f.anim("car", "", fr))
    f.rect(x0 + s * 10 - 40, y - 26, 40, 15, BLUE, INK, rx=3)
    for d in (-31, -9):
        f.circle(x0 + s * 10 + d, y - 6, 6, "#37474f", INK)
    f.end()
    f.text(16, 78, "encoder:", 13)
    f.show("en", 5)
    f.text(74, 78, f"{c(N['turns'], 1)} turns = 120 in", 14, GREEN, True)
    f.end()
    gx, gy, w, h = 60, 290, 420, 110
    f.text(16, 168, "speed, ft/s", 12, MUTED)
    f.line(gx, gy, gx + w, gy, INK, 1.5)
    f.line(gx, gy, gx, gy - h, INK, 1.5)
    for v in (0, 5):
        f.text(gx - 8, gy - 18 * v + 4, str(v), 12, MUTED, anchor="end")
    pts = []
    for i in range(0, 201):
        d = i / 20
        v = min(5, math.sqrt(2 * 10 * d), math.sqrt(2 * 10 * (10 - d)))
        pts.append((gx + s * d, gy - 18 * v))
    f.path_(pts, BLUE, 3)
    xb = gx + s * (10 - N["brake_ft"])
    f.line(xb, gy - 104, xb, gy, ORANGE, 2, 'stroke-dasharray="5 4"')
    f.text(xb - 6, gy - 96, f"start slowing at {c(10 - N['brake_ft'], 2)} ft", 13, ORANGE, True, "end")
    f.text(gx + w / 2, gy + 20, "distance so far, ft (same scale as above)", 12, MUTED, anchor="middle")
    f.line(16, 324, 504, 324, LINE)
    f.text(16, 346, f"One wheel turn: π × 3 in = {c(N['around'], 2)} in", 13)
    f.text(16, 366, f"One motor turn: {c(N['around'], 2)} ÷ 4.71 = {c(N['per_turn'], 2)} in", 13)
    f.text(16, 386, f"10 ft: 120 ÷ {c(N['per_turn'], 2)} = {c(N['turns'], 1)} motor turns", 13, bold=True)
    f.text(16, 410, "Black team's drive ratio, 4.71, and MAXSwerve's 3 in wheel, measured by its diameter.", 12, MUTED)
    return f


def path_planning():
    f = Cls("path-planning", "Around the wall, then corrected", "Feet, from the corner of the field. The gray box is a wall.", 440,
            f"A map in feet. A wall from 6 to 10 feet and up to 5 feet; a dashed keep-out line 2 feet around it. The route goes from (2, 2) to (4, 7), (12, 7) and (14, 2), {c(N['route'], 1)} feet. At the third point the camera says the robot is at "
            f"(11.6, 6.7), {c(N['off'], 1)} feet off, and the last leg is planned again from there.", 9)
    s, x0, y0 = 30, 36, 316
    X = lambda p: (x0 + s * p[0], y0 - s * p[1])  # noqa: E731
    f.rect(x0, y0 - 8 * s, 15.4 * s, 8 * s, "#fafafa", INK, 1.5)
    for i in range(0, 16):
        f.line(x0 + s * i, y0 - 8 * s, x0 + s * i, y0, "#eceff1", 1)
        if i % 2 == 0:
            f.text(x0 + s * i, y0 + 16, str(i), 12, MUTED, anchor="middle")
    for i in range(0, 9):
        f.line(x0, y0 - s * i, x0 + 15.4 * s, y0 - s * i, "#eceff1", 1)
        if i % 2 == 0 and i:
            f.text(x0 - 8, y0 - s * i + 4, str(i), 12, MUTED, anchor="end")
    f.rect(x0 + 6 * s, y0 - 5 * s, 4 * s, 5 * s, "#b0bec5", INK, 2)
    f.text(x0 + 8 * s, y0 - 2.4 * s, "wall", 14, bold=True, anchor="middle")
    f.path_([(x0 + 4 * s, y0), (x0 + 4 * s, y0 - 7 * s), (x0 + 12 * s, y0 - 7 * s), (x0 + 12 * s, y0)], RED, 1.6)
    f.body[-1] = f.body[-1].replace("<path", '<path stroke-dasharray="6 5"')
    f.text(x0 + 4 * s + 4, y0 - 10, "keep out", 12, RED)
    pts = [X(p) for p in WAY]
    f.path_(pts, BLUE, 3)
    f.show("fix", 6)
    q = X(SEEN)
    f.line(*q, *pts[3], GREEN, 3, 'stroke-dasharray="9 5"')
    f.circle(*q, 7, GREEN, "#ffffff", 2)
    f.text(q[0] - 12, q[1] + 20, "camera: (11.6, 6.7)", 13, GREEN, True, "end")
    f.end()
    for p, (dx, dy, anchor) in zip(WAY, ((0, 24, "middle"), (-4, -12, "end"), (6, -10, "start"), (0, 32, "middle"))):
        x, y = X(p)
        f.circle(x, y, 6, BLUE, "#ffffff", 2)
        f.text(x + dx, y + dy, f"({p[0]}, {p[1]})", 13, BLUE, True, anchor)
    # the robot follows the first two legs, then the corrected one
    way = [WAY[0], WAY[1], WAY[2], WAY[2], WAY[3]]
    end = X(WAY[3])
    times = (0.8, 2.6, 5.2, 6.4, 8.4)
    f.group(f.anim("bot", "", [(t, f"transform: translate({X(p)[0] - end[0]:.1f}px, {X(p)[1] - end[1]:.1f}px);") for t, p in zip(times, way)]))
    f.rect(end[0] - 14, end[1] - 14, 28, 28, "none", ORANGE, 3, 4)
    f.end()
    f.line(16, 344, 504, 344, LINE)
    f.text(16, 366, f"Route: {c(N['leg'][0], 1)} + {c(N['leg'][1], 1)} + {c(N['leg'][2], 1)} = {c(N['route'], 1)} ft. Straight through the wall: {c(N['straight'])} ft.", 13, bold=True)
    f.text(16, 388, f"Directions: {c(N['head'][0])}°, {c(N['head'][1])}°, {c(N['head'][2])}°, from atan2(rise, run).", 13)
    f.text(16, 410, f"The camera says {c(N['off'], 1)} ft off. New last leg: {c(N['re_leg'], 1)} ft at {c(N['re_head'])}°.", 13, GREEN, True)
    f.text(16, 430, "The robot's square is drawn small; the keep-out line leaves room for its corners.", 12, MUTED)
    return f


def sym_battery(f, x, y):
    for i, (h, w) in enumerate(((14, 2), (7, 4), (14, 2), (7, 4))):
        f.line(x - h, y + 6 * i, x + h, y + 6 * i, INK, w)


def sym_ground(f, x, y):
    for i, h in enumerate((12, 8, 4)):
        f.line(x - h, y + 5 * i, x + h, y + 5 * i, INK, 2)


def sym_breaker(f, x, y, col=INK):
    """Across: 30 wide, centered on (x, y)."""
    f.circle(x - 15, y, 3, "#ffffff", col, 2)
    f.circle(x + 15, y, 3, "#ffffff", col, 2)
    f.add(f'<path d="M{x - 14} {y - 5}Q{x} {y - 19} {x + 14} {y - 5}" fill="none" stroke="{col}" stroke-width="2"/>')


def sym_resistor(f, x, y):
    f.path_([(x - 20, y), (x - 15, y - 7), (x - 9, y + 7), (x - 3, y - 7), (x + 3, y + 7), (x + 9, y - 7), (x + 15, y + 7), (x + 20, y)], INK, 2)


def wiring_schematic():
    f = Cls("wiring-schematic", "Our intake, as a schematic", "Trace it: battery, main breaker, PDH breaker, SPARK MAX, motor.", 470,
            "Top: seven symbols: battery, breaker, ground, resistor, motor, wires joined by a dot, wires crossing with no dot. Below: a schematic. BT1, 12 volts, through CB1, 120 amps, to the PDH; through a 40 amp breaker to the SPARK MAX, "
            "CAN ID 9, and three wires to the motor, M1. The black wire returns to the battery. A CAN pair, yellow and green, has a 120 ohm resistor at each end.", 8)
    f.text(16, 72, "The symbols", 14, bold=True)
    xs = (40, 110, 180, 250, 320, 396, 470)
    y = 102
    f.line(40, y - 18, 40, y - 9, INK, 2)
    sym_battery(f, 40, y - 9)
    f.line(40, y + 9, 40, y + 18, INK, 2)
    f.line(84, y, 92, y, INK, 2)
    f.line(128, y, 136, y, INK, 2)
    sym_breaker(f, 110, y)
    f.line(180, y - 16, 180, y - 4, INK, 2)
    sym_ground(f, 180, y - 4)
    sym_resistor(f, 250, y)
    f.circle(320, y, 15, "#ffffff", INK, 2)
    f.text(320, y + 5, "M", 14, bold=True, anchor="middle")
    for x in (396, 470):
        f.line(x - 20, y, x + 20, y, INK, 2)
        f.line(x, y - 16, x, y + 16, INK, 2)
    f.circle(396, y, 5, INK)
    for x, t in zip(xs, ("battery", "breaker", "ground", "resistor", "motor", "joined", "not joined")):
        f.text(x, 138, t, 12, anchor="middle")
    f.line(16, 150, 504, 150, LINE)
    # the schematic
    red, blk = RED, INK
    top, bot = 200, 330
    f.line(50, top, 85, top, red, 3)
    f.line(50, top, 50, 254, red, 3)
    sym_battery(f, 50, 254)
    f.line(50, 272, 50, bot, blk, 3)
    f.text(72, 262, "BT1", 13, bold=True)
    f.text(72, 278, "12 V", 13)
    sym_breaker(f, 103, top, red)
    f.text(103, 176, "CB1 120 A", 13, bold=True, anchor="middle")
    f.line(121, top, 172, top, red, 3)
    f.rect(164, 164, 130, 184, "none", MUTED, 1.6, 4, 'stroke-dasharray="6 4"')
    f.text(229, 180, "PDH", 13, bold=True, anchor="middle")
    f.line(172, top, 206, top, red, 3)
    f.circle(186, top, 5, red)
    f.line(186, top, 186, 236, red, 3)
    f.text(180, 256, "other", 12, MUTED)
    f.text(180, 270, "ports", 12, MUTED)
    sym_breaker(f, 224, top, red)
    f.text(228, 224, "CB2 40 A", 13, bold=True, anchor="middle")
    f.line(242, top, 330, top, red, 3)
    f.line(50, bot, 330, bot, blk, 3)
    f.circle(186, bot, 5, blk)
    f.line(186, bot, 186, 290, blk, 3)
    f.rect(330, 184, 90, 162, PALE, INK, 2, 4)
    f.text(375, 236, "SPARK", 13, bold=True, anchor="middle")
    f.text(375, 253, "MAX", 13, bold=True, anchor="middle")
    f.text(375, 274, "CAN ID 9", 12, anchor="middle")
    f.text(336, top + 5, "+", 15, RED, True)
    f.text(336, bot + 4, "−", 15, bold=True)
    for i, yy in enumerate((230, 248, 266)):
        f.line(420, yy, 456, yy, INK, 2.5)
    f.circle(472, 248, 24, "#ffffff", INK, 2.5)
    f.text(472, 246, "M1", 14, bold=True, anchor="middle")
    f.text(472, 261, "3 ~", 12, anchor="middle")
    f.text(438, 222, "A B C", 12, anchor="middle")
    # power's way, a dot that goes around
    P = [(50, 254), (50, top), (103, top), (224, top), (330, top)]
    f.circle(330, top, 7, "#fdd835", INK, 1.5)
    f.body[-1] = f.body[-1].replace("<circle", f'<circle class="{f.anim("pw", "opacity: 0;", [(0.6 + 1.1 * i, f"opacity: 1; transform: translate({x - 330}px, {y1 - top}px);") for i, (x, y1) in enumerate(P)] + [(6, "opacity: 0;")])}"')
    # CAN
    for yy, col in ((384, "#f9a825"), (404, GREEN)):
        f.line(90, yy, 470, yy, col, 3)
    for x in (90, 470):
        f.add(f'<g transform="translate({x} 394) rotate(90) scale(0.5)">')
        sym_resistor(f, 0, 0)
        f.end()
        f.text(x + (-10 if x < 200 else 10), 399, "120 Ω", 12, anchor="end" if x < 200 else "start")
    for x, yy, col in ((360, 384, "#f9a825"), (390, 404, GREEN)):
        f.line(x, 346, x, yy, col, 3)
        f.circle(x, yy, 5, col)
    f.text(110, 376, "CAN: yellow is high, green is low", 13, bold=True)
    f.text(16, 436, "The green tap crosses the yellow line with no dot: they don't touch.", 13)
    f.text(16, 458, "A schematic shows what connects to what, not where the parts sit.", 12, MUTED)
    return f


# ------------------------------------------------------------------------- careers and technology

def careers_roles():
    f = Cls("careers-roles", "One robot cell, three jobs", "From the idea to the machine that runs every day.", 380,
            "Three columns for a factory robot that loads parts. The engineer works out the design and answers for its safety, usually with a bachelor's degree. The technologist turns the design into a working line, usually with a bachelor's in engineering technology. "
            "The technician builds, wires, tests and repairs it, usually with a two-year degree or training. An arrow below goes from more theory to more hands-on.", 6)
    rows = (("Engineer", BLUE, "#e3f2fd", ("Works out the forces,", "the speeds and the", "safety; signs off", "on the design"), "bachelor's degree,", "math and theory"),
            ("Technologist", GREEN, "#e8f5e9", ("Turns the design into", "a working line: picks", "parts, plans tests,", "improves it"), "bachelor's in", "eng. technology"),
            ("Technician", ORANGE, "#fff3e0", ("Builds, wires, sets", "up, measures and", "repairs it, and finds", "why it stopped"), "two-year degree", "or training on the job"))
    for i, (name, col, fill, what, a, b) in enumerate(rows):
        x = 14 + 166 * i
        f.show(f"c{i}", 0.4 + 1.3 * i)
        f.rect(x, 66, 158, 210, fill, col, 2, 6)
        f.text(x + 79, 92, name, 16, col, True, "middle")
        f.lines(x + 10, 120, what, 13, 19)
        f.line(x + 10, 208, x + 148, 208, col, 1)
        f.text(x + 10, 230, "Usual start:", 12, MUTED)
        f.text(x + 10, 248, a, 12, bold=True)
        f.text(x + 10, 264, b, 12, bold=True)
        f.end()
    f.arrow(260, 306, 24, 306, MUTED, 2.5)
    f.arrow(260, 306, 496, 306, MUTED, 2.5)
    f.text(24, 330, "more theory and design", 13)
    f.text(496, 330, "more hands-on with the machine", 13, anchor="end")
    f.text(16, 362, "They overlap, and none works without the others. A robotics team has all three.", 12, MUTED)
    return f


def careers_paths():
    f = Cls("careers-paths", "Five ways in", "Years after high school. Typical lengths: they vary.", 390,
            "Bars in years after high school. Entry-level work starts at once. A registered apprenticeship is at least 2,000 hours, about one year, and many take several, paid throughout. Community or technical college: about 2 years. "
            "University: about 4 years. Military: training and a service contract, often about 4 years, paid.", 6)
    x0, s, top = 176, 62, 86
    for y in range(0, 6):
        f.line(x0 + s * y, top - 8, x0 + s * y, top + 5 * 44, LINE, 1)
        f.text(x0 + s * y, top - 14, "now" if y == 0 else f"{y} yr", 12, MUTED, anchor="middle")
    rows = (("Entry-level job", "learn at work", ((0, 5, GREEN),)), ("Apprenticeship", "paid job and classes", ((0, 4, "#66bb6a"), (4, 5, GREEN))), ("Community college", "associate or certificate", ((0, 2, BLUE), (2, 5, GREEN))),
            ("University", "bachelor's degree", ((0, 4, BLUE), (4, 5, GREEN))), ("Military service", "trained in a specialty", ((0, 4, "#66bb6a"), (4, 5, GREEN))))
    for i, (a, b, bars) in enumerate(rows):
        y = top + 44 * i
        f.text(x0 - 10, y + 13, a, 13, bold=True, anchor="end")
        f.text(x0 - 10, y + 29, b, 12, MUTED, anchor="end")
        for k, (p, q, col) in enumerate(bars):
            f.rect(x0 + s * p, y + 2, s * (q - p), 28, col, "#ffffff", 1.5, 3, f'class="{f.grow(f"b{i}{k}", x0 + s * p, y, "X", 0.4 + p * 0.8, 0.4 + q * 0.8)}"')
    for x, col, t in ((176, BLUE, "in school"), (286, "#66bb6a", "paid while training"), (440, GREEN, "working")):
        f.rect(x - 20, 316, 14, 14, col)
        f.text(x, 328, t, 13)
    f.text(16, 354, "A registered apprenticeship is at least 2,000 hours at work: 40 hours × 50 weeks.", 13, bold=True)
    f.text(16, 376, "They join up: many employers help pay for a degree, and two-year credits can transfer.", 12, MUTED)
    return f


def tech_people():
    f = Cls("tech-people", "New machines, new kinds of engineer", "When each field was big enough to start its own society in the United States.", 380,
            "A timeline from 1840 to 2030. Civil engineers 1852, mechanical 1880, electrical 1884, chemical 1908; the first factory robot 1961; 542,000 factory robots installed in 2024.", 7)
    x0, s, y = 30, 2.45, 200
    X = lambda yr: x0 + s * (yr - 1840)  # noqa: E731
    f.line(x0, y, X(2030), y, INK, 3)
    for yr in range(1850, 2031, 25):
        f.line(X(yr), y - 5, X(yr), y + 5, INK, 1.5)
        f.text(X(yr), y + 20, str(yr), 12, MUTED, anchor="middle")
    ev = ((1852, "Civil, 1852", "canals, bridges, railroads", BLUE, 78, "start", -20), (1880, "Mechanical, 1880", "steam engines, mills", GREEN, 122, "start", 6), (1884, "Electrical, 1884", "telegraph, light, power", ORANGE, 262, "end", 16),
          (1908, "Chemical, 1908", "oil, fertilizer, plastics", "#6a1b9a", 304, "start", -4), (1961, "First factory robot, 1961", "unloads hot metal parts", RED, 262, "start", -16), (2024, "542,000 robots", "put to work in 2024", RED, 122, "end", 24))
    for i, (yr, a, b, col, ty, anchor, dx) in enumerate(ev):
        f.show(f"e{i}", 0.4 + 0.9 * i)
        up = ty < y
        f.line(X(yr), y, X(yr), ty + 24 if up else ty - 14, col, 2)
        f.circle(X(yr), y, 6, col, "#ffffff", 2)
        f.text(X(yr) + dx, ty, a, 14, col, True, anchor)
        f.text(X(yr) + dx, ty + 16, b, 12, anchor=anchor)
        f.end()
    f.text(16, 352, "Each field grew when a new machine made problems nobody had solved yet.", 13, bold=True)
    f.text(16, 372, "Society dates: ASCE, ASME, AIEE (now IEEE), AIChE. Robot counts: IFR.", 12, MUTED)
    return f


def tech_next():
    f = Cls("tech-next", "Robots at work, worldwide", "Factory robots in use, and where the new ones of 2024 went.", 350,
            f"In use: about {c(N['stock23'], 1)} million in 2023 and 4.66 million in 2024, up 9 percent. New in 2024, 542,000: Asia 74 percent, Europe 16, the Americas 9.", 5)
    f.text(16, 78, "In use, millions", 14, bold=True)
    for i, (yr, v, col) in enumerate(((2023, N["stock23"], STEEL), (2024, 4.664, BLUE))):
        y = 90 + 38 * i
        f.text(56, y + 20, str(yr), 14, bold=True, anchor="end")
        f.rect(64, y, 78 * v, 28, col, extra=f'class="{f.grow(f"b{i}", 64, y, "X", 0.4 + i, 1.2 + i)}"')
        f.text(72, y + 20, c(v, 2), 14, "#ffffff" if i else INK, True)
    f.text(504, 184, "up 9% in one year", 13, BLUE, True, "end")
    f.line(16, 200, 504, 200, LINE)
    f.text(16, 224, "New in 2024: 542,000", 14, bold=True)
    x = 16
    for i, (name, p, col) in enumerate((("Asia 74%", 74, RED), ("Europe 16%", 16, GREEN), ("Americas 9%", 9, ORANGE))):
        w = 488 * p / 99
        f.rect(x, 236, w, 34, col, "#ffffff", 1.5, extra=f'class="{f.grow(f"p{i}", x, 236, "X", 2.4 + 0.6 * i, 3 + 0.6 * i)}"')
        if p > 20:
            f.text(x + 10, 258, name, 14, "#ffffff", True)
        else:
            f.text(x + w - 2 if p == 9 else x, 224 if p == 9 else 288, name, 13, col, True, "end" if p == 9 else "start")
        x += w
    f.text(16, 318, "A trend is a count over time, from someone who counts. \"Everyone says\" is not.", 13, bold=True)
    f.text(16, 338, "International Federation of Robotics, World Robotics 2025. 2023 is worked back from the 9%.", 12, MUTED)
    return f


def figures():
    return [design_process(), design_requirements(), design_choose(), design_prototype(), design_failure(), eng_notebook(), drawing_views(), drawing_cad(), quality(), project_plan(),
            team_work(), robot_systems(), shop_safety(), shop_hazmat(), measure_calipers(), materials(), arm_sizing(), drive_distance(), path_planning(), wiring_schematic(),
            careers_roles(), careers_paths(), tech_people(), tech_next()]


def main(root):
    os.makedirs(os.path.join(root, "class"), exist_ok=True)
    for f in figures():
        f.write(root)
        print("wrote", f.path)


if __name__ == "__main__":
    main(sys.argv[1])
