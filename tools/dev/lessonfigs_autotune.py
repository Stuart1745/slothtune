"""Lesson drawings for the auto-tune unit (decision 261). Same house style as the other lesson SVGs:
520 wide, white, Segoe UI, the base (un-animated) state is the whole picture, every animation plays
once (8-10 s) and holds still under prefers-reduced-motion.
Usage: py -3.12 tools/dev/lessonfigs_autotune.py tools/slothtune/web/img/lesson"""
import math
import os
import random
import sys

INK, INK2, MUTED, BLUE, GREEN, ORANGE, RED, AMBER, GRAY, LINE, PURPLE, PALE = (
    "#222222", "#444444", "#5c5c5c", "#446ce3", "#1a7f37", "#c2410c", "#c62828", "#b45309", "#b0b8c0",
    "#d6d6d6", "#7c3aed", "#f4f4f4")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Fig:
    def __init__(self, key, title, sub, h, desc, dur=9):
        self.key, self.title, self.sub, self.h, self.desc, self.dur = key, title, sub, h, desc, dur
        self.css, self.body, self.n = [], [], 0
        self.pre = key.split("_")[0][:2] + key.split("_")[-1][:1]

    def cls(self):
        self.n += 1
        return f"{self.pre}{self.n}"

    # The element is hidden until `a`% and shown after (a trail opacity `rest` after `b`% when given).
    def show(self, a, b=None, rest=None):
        c = self.cls()
        a2 = min(a + 1.5, 95)
        if b is None:
            kf = f"0%,{a}%{{opacity:0}}{a2}%,96%{{opacity:1}}99%,100%{{opacity:0}}"
        else:
            b2 = min(b + 1.5, 95.5)
            r = 0 if rest is None else rest
            kf = f"0%,{a}%{{opacity:0}}{a2}%,{b}%{{opacity:1}}{b2}%,96%{{opacity:{r}}}99%,100%{{opacity:0}}"
        self.css.append(f".{c}{{animation:{c} {self.dur}s linear 1}}\n@keyframes {c}{{{kf}}}")
        return c

    # A bar that grows from its bottom edge between a% and b%.
    def grow(self, a, b):
        c = self.cls()
        self.css.append(f".{c}{{transform-box:fill-box;transform-origin:50% 100%;animation:{c} {self.dur}s ease-out 1}}\n"
                        f"@keyframes {c}{{0%,{a}%{{transform:scaleY(0)}}{b}%,100%{{transform:scaleY(1)}}}}")
        return c

    # A clip rect that wipes in from the left between a% and b%.
    def wipe(self, a, b, w):
        c = self.cls()
        self.css.append(f".{c}{{animation:{c} {self.dur}s linear 1}}\n"
                        f"@keyframes {c}{{0%,{a}%{{transform:translateX(-{w}px)}}{b}%,100%{{transform:translateX(0px)}}}}")
        return c

    def add(self, s):
        self.body.append(s)

    def text(self, x, y, s, size=12, fill=INK, weight=None, anchor=None, cls=None, opacity=None, italic=False):
        a = f' font-weight="{weight}"' if weight else ""
        a += f' text-anchor="{anchor}"' if anchor else ""
        a += f' class="{cls}"' if cls else ""
        a += f' opacity="{opacity}"' if opacity is not None else ""
        a += ' font-style="italic"' if italic else ""
        self.add(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}"{a}>{esc(s)}</text>')

    def svg(self):
        k = self.key
        return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 {self.h}" width="520" height="{self.h}" '
                f'font-family="Segoe UI, Arial, sans-serif" role="img" aria-labelledby="{k}-title {k}-desc">\n'
                f'<rect width="100%" height="100%" fill="#ffffff"/>\n'
                f'<title id="{k}-title">{esc(self.title)}</title>\n<desc id="{k}-desc">{esc(self.desc)}</desc>\n'
                f'<style>\n' + "\n".join(self.css) + "\n@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }\n</style>\n"
                f'<text x="16" y="28" font-size="16" font-weight="700" fill="{INK}">{esc(self.title)}</text>\n'
                f'<text x="16" y="47" font-size="12" fill="{MUTED}">{esc(self.sub)}</text>\n'
                + "\n".join(self.body) + "\n</svg>\n")


def box(f, x, y, w, h, fill="#ffffff", stroke=LINE, rx=8, cls=None, sw=1.2, opacity=None):
    c = f' class="{cls}"' if cls else ""
    o = f' opacity="{opacity}"' if opacity is not None else ""
    f.add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{c}{o}/>')


def arrow(f, x1, y1, x2, y2, color=INK2, cls=None, sw=1.6, head=7):
    a = math.atan2(y2 - y1, x2 - x1)
    hx1, hy1 = x2 - head * math.cos(a - 0.45), y2 - head * math.sin(a - 0.45)
    hx2, hy2 = x2 - head * math.cos(a + 0.45), y2 - head * math.sin(a + 0.45)
    c = f' class="{cls}"' if cls else ""
    f.add(f'<g{c}><path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="{color}" stroke-width="{sw}" fill="none"/>'
          f'<path d="M{x2:.1f} {y2:.1f}L{hx1:.1f} {hy1:.1f}L{hx2:.1f} {hy2:.1f}Z" fill="{color}"/></g>')


def poly(pts):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)


# ---------------------------------------------------------------------------------------------- 1
def tune_score():
    f = Fig("tune_score", "The score: points for each goal",
            "Five goals share 100 points. A missed goal earns how close it came.", 360,
            "Animated, five columns fill one after another, one for each steering goal, each worth 20 points. "
            "Rise time 0.18 s against a goal of 0.20 s: met, 20 points. Overshoot 3% against 5%: met, 20. "
            "Settling time 0.45 s against 0.30 s: missed; it earns the goal divided by what was measured, "
            "0.30 / 0.45, two thirds, so 13 of its 20, in orange. Small-step error 0.4 deg against 0.5: met, 20. "
            "Jitter 0.10 deg against 0.15: met, 20. The total, 20 + 20 + 13 + 20 + 20 = 93, appears at the end, "
            "with the rule that a score of 100 needs every goal met; a run that misses one tops out at 99.")
    goals = [("rise time", "0.18 s", "0.20 s", 1.0), ("overshoot", "3%", "5%", 1.0), ("settling", "0.45 s", "0.30 s", 0.30 / 0.45),
             ("small error", "0.4°", "0.5°", 1.0), ("jitter", "0.10°", "0.15°", 1.0)]
    base, top = 244, 84
    full = base - top
    for i, (name, got, goal, cr) in enumerate(goals):
        x = 28 + i * 96
        w = 72
        a = 6 + i * 13
        box(f, x, top, w, full, fill=PALE, stroke=GRAY, rx=4)
        f.add(f'<path d="M{x} {top + full / 2:g}H{x + w}" stroke="{LINE}" stroke-dasharray="3 3"/>')
        h = full * cr
        col = GREEN if cr >= 1 else ORANGE
        g = f.grow(a, a + 8)
        f.add(f'<rect class="{g}" x="{x}" y="{base - h:.1f}" width="{w}" height="{h:.1f}" rx="4" fill="{col}" opacity="0.85"/>')
        pts = round(20 * cr)
        s = f.show(a + 7)
        f.text(x + w / 2, base - h + 22, f"{pts}" if cr >= 1 else f"{pts} of 20", 15 if cr >= 1 else 13, "#ffffff", 700, "middle", cls=s)
        f.text(x + w / 2, 262, name, 13, INK, 700, "middle")
        mark = "✓" if cr >= 1 else "✗"
        f.text(x + w / 2, 279, f"{got}, goal {goal}", 11, INK2, None, "middle")
        f.text(x + w / 2, 296, f"{mark} {'met' if cr >= 1 else 'missed'}", 12, GREEN if cr >= 1 else ORANGE, 700, "middle")
    s = f.show(40)
    sx = 28 + 2 * 96 + 36
    f.text(sx, 104, "goal ÷ measured", 10, ORANGE, 700, "middle", cls=s)
    f.text(sx, 118, "0.30 ÷ 0.45 = 2/3", 10, ORANGE, None, "middle", cls=s)
    f.text(16, 68, "Each goal’s column holds 20 points; it fills by how close the run came.", 11, MUTED)
    s = f.show(78)
    f.text(16, 324, "Score: 20 + 20 + 13 + 20 + 20 = 93", 15, INK, 700, cls=s)
    s = f.show(86)
    f.text(16, 345, "100 only when every goal is met: a run that misses one tops out at 99.", 12, MUTED, cls=s)
    return f


# ---------------------------------------------------------------------------------------------- 2
def score_noise():
    f = Fig("score_noise", "Same gains, different scores",
            "Run the very same gains six times and the score moves: battery, carpet, timing.", 330,
            "Animated, two number lines from 80 to 100. On the top one, labeled one run each, six orange dots land "
            "one at a time for six runs of the same gains: 86, 93, 89, 97, 84 and 91. A bracket marks them 13 points "
            "apart. On the lower one, labeled average of 3, two blue dots land: the first three runs average 89 and "
            "the last three 91, 2 points apart. The note: averaging narrows the spread, so the tuner judges the "
            "gains, not the luck of one run.")
    x0, x1 = 60, 470
    X = lambda s: x0 + (s - 80) / 20 * (x1 - x0)

    def axis(y, label):
        f.add(f'<path d="M{x0} {y}H{x1}" stroke="{INK2}" stroke-width="1.2"/>')
        for s in range(80, 101, 5):
            f.add(f'<path d="M{X(s):.1f} {y}v6" stroke="{INK2}"/>')
            f.text(X(s), y + 20, str(s), 11, MUTED, None, "middle")
        f.text(16, y - 34, label, 13, INK, 700)
    axis(130, "One run each")
    runs = [86, 93, 89, 97, 84, 91]
    for i, s in enumerate(runs):
        c = f.show(5 + i * 7)
        f.add(f'<g class="{c}"><circle cx="{X(s):.1f}" cy="118" r="7" fill="{ORANGE}"/>'
              f'<text x="{X(s):.1f}" y="100" font-size="11" fill="{INK2}" text-anchor="middle">{s}</text></g>')
    c = f.show(50)
    f.add(f'<g class="{c}"><path d="M{X(84):.1f} 152v8H{X(97):.1f}v-8" stroke="{ORANGE}" fill="none" stroke-width="1.4"/>'
          f'<text x="{(X(84) + X(97)) / 2:.1f}" y="174" font-size="12" font-weight="700" fill="{ORANGE}" text-anchor="middle">13 points apart</text></g>')
    axis(258, "Average of 3")
    for i, (s, lab) in enumerate([(89.3, "89"), (90.7, "91")]):
        c = f.show(60 + i * 8)
        f.add(f'<g class="{c}"><circle cx="{X(s):.1f}" cy="246" r="7" fill="{BLUE}"/>'
              f'<text x="{X(s):.1f}" y="228" font-size="11" fill="{INK2}" text-anchor="middle">{lab}</text></g>')
    c = f.show(76)
    f.add(f'<g class="{c}"><path d="M{X(89.3):.1f} 280v8H{X(90.7):.1f}v-8" stroke="{BLUE}" fill="none" stroke-width="1.4"/>'
          f'<text x="{X(92):.1f}" y="292" font-size="12" font-weight="700" fill="{BLUE}">2 points apart</text></g>')
    c = f.show(84)
    f.text(16, 318, "Averaging narrows the spread: the tuner judges the gains, not the luck of one run.", 12, MUTED, cls=c)
    return f


# ---------------------------------------------------------------------------------------------- 3
def auto_tune():
    f = Fig("auto_tune", "One round of the auto-tuner",
            "Set the gains, run, score, pick the next: round after round until every goal holds.", 380,
            "Animated, four boxes sit around a loop of arrows: 1, set the gains; 2, run the test; 3, score it; 4, pick "
            "the next gains. Each lights in turn, three times round, while the round number in the middle counts up. "
            "Then a green box off the score box lights: every goal met three rounds in a row, the pod is done. "
            "A note: each pod ends on its best gains, and Save writes them.", dur=10)
    cx, cy, r = 186, 214, 112
    f.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{LINE}" stroke-width="2"/>')
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        t = a + math.pi / 2
        arrow(f, x - 6 * math.cos(t), y - 6 * math.sin(t), x + 6 * math.cos(t), y + 6 * math.sin(t), GRAY, head=9, sw=2)
    spots = [("1  Set the gains", "live on the robot", cx, cy - r), ("2  Run the test", "every pod at once", cx + r, cy),
             ("3  Score it", "each goal's points", cx, cy + r), ("4  Pick the next", "advice or search", cx - r, cy)]
    W, H = 128, 46
    for i, (t1, t2, x, y) in enumerate(spots):
        box(f, x - W / 2, y - H / 2, W, H)
        for k in range(3):
            a = 4 + (k * 4 + i) * 6.2
            c = f.show(a, a + 5.5, 0)
            box(f, x - W / 2, y - H / 2, W, H, fill="#e8eefc", stroke=BLUE, cls=c, sw=2, opacity=0)
        f.text(x, y - 3, t1, 13, INK, 700, "middle")
        f.text(x, y + 13, t2, 11, MUTED, None, "middle")
    for k in range(3):
        a = 4 + k * 4 * 6.2
        c = f.show(a, a + 24.4, 0)
        f.text(cx, cy + 8, f"round {k + 1}", 22, BLUE, 700, "middle", cls=c, opacity=0)
    c = f.show(78)
    f.text(cx, cy + 6, "until done", 14, MUTED, 700, "middle", cls=c)
    # done
    c = f.show(80)
    f.add(f'<g class="{c}">')
    arrow(f, cx + 66, cy + r + 4, 352, cy + r + 4, GREEN, sw=2)
    box(f, 356, cy + r - 34, 152, 76, fill="#e9f5ec", stroke=GREEN, sw=2)
    f.text(432, cy + r - 12, "Done", 15, GREEN, 700, "middle")
    f.text(432, cy + r + 6, "every goal met,", 11, INK2, None, "middle")
    f.text(432, cy + r + 21, "3 rounds in a row", 11, INK2, None, "middle")
    f.add("</g>")
    f.text(330, 94, "A pod that's done stops changing;", 11, MUTED)
    f.text(330, 109, "the others carry on.", 11, MUTED)
    f.text(330, 134, "Every pod ends on its best gains:", 11, MUTED)
    f.text(330, 149, "Save writes them to its files.", 11, MUTED)
    return f


# ---------------------------------------------------------------------------------------------- 4
def explore_grid():
    f = Fig("explore_grid", "Explore first: nine tries in a grid",
            "kP and kD at half, the same and double: then the advice starts from the best.", 300,
            "Animated, a three by three grid: across, kP at half, the same and double; up, kD at half, the same and "
            "double. The middle square, the gains it started on, scores 82 first. Then the other eight fill in one at "
            "a time with their scores: 64, 90, 74, 79, 58, 71, 88 and 94. The best, 94, at double kP and double kD, is "
            "outlined in green, and an arrow says the advice goes on from here. A note: the nearest dip isn't always "
            "the deepest, so a coarse look first starts the fine steps in the right valley.")
    gx, gy, cw, ch = 96, 74, 92, 62
    kp = ["×½", "×1", "×2"]
    kd = ["×2", "×1", "×½"]
    S = {(0, 0): 71, (0, 1): 88, (0, 2): 94, (1, 0): 64, (1, 1): 82, (1, 2): 90, (2, 0): 58, (2, 1): 74, (2, 2): 79}
    order = [(1, 1), (1, 0), (1, 2), (2, 1), (2, 2), (2, 0), (0, 0), (0, 1), (0, 2)]
    for r in range(3):
        for c in range(3):
            x, y = gx + c * cw, gy + r * ch
            box(f, x, y, cw - 6, ch - 6, fill=PALE, stroke=LINE, rx=6)
    for i, (r, c) in enumerate(order):
        x, y = gx + c * cw, gy + r * ch
        s = S[(r, c)]
        t = (s - 55) / 40
        fill = f"rgba(26,127,55,{0.12 + 0.6 * t:.2f})"
        cl = f.show(5 + i * 7.5)
        f.add(f'<g class="{cl}"><rect x="{x}" y="{y}" width="{cw - 6}" height="{ch - 6}" rx="6" fill="{fill}" stroke="{LINE}"/>'
              f'<text x="{x + (cw - 6) / 2}" y="{y + 36}" font-size="20" font-weight="700" fill="{INK}" text-anchor="middle">{s}</text></g>')
    f.text(gx + cw + (cw - 6) / 2, gy + ch + 14, "start", 10, INK2, 700, "middle")
    for c in range(3):
        f.text(gx + c * cw + (cw - 6) / 2, gy + 3 * ch + 14, kp[c], 13, INK, 700, "middle")
    for r in range(3):
        f.text(gx - 12, gy + r * ch + 34, kd[r], 13, INK, 700, "end")
    f.text(gx + 1.5 * cw - 3, gy + 3 * ch + 32, "kP →", 12, MUTED, None, "middle")
    f.text(30, gy + 1.5 * ch, "kD ↑", 12, MUTED, None, "middle")
    cl = f.show(74)
    f.add(f'<g class="{cl}"><rect x="{gx + 2 * cw - 2}" y="{gy - 2}" width="{cw - 2}" height="{ch - 2}" rx="7" fill="none" stroke="{GREEN}" stroke-width="3"/></g>')
    cl = f.show(80)
    f.add(f'<g class="{cl}">')
    arrow(f, 400, 70, gx + 3 * cw, gy + 20, GREEN, sw=2)
    f.text(404, 66, "the best:", 12, GREEN, 700)
    f.text(404, 81, "the advice goes", 12, GREEN)
    f.text(404, 96, "on from here", 12, GREEN)
    f.add("</g>")
    f.text(392, 160, "Why look wide first?", 12, INK, 700)
    for i, line in enumerate(["The nearest dip isn't", "always the deepest.", "A coarse look first", "starts the fine steps", "in the right valley."]):
        f.text(392, 178 + i * 15, line, 11, MUTED)
    f.text(392, 268, "8 more rounds", 11, INK2, 700)
    f.text(392, 283, "(the advice method)", 11, MUTED)
    return f


# ---------------------------------------------------------------------------------------------- contours
def bowl(f, cx, cy, sx, sy, rot, levels, clip=None):
    f.add(f"<g{clip or ''}>")
    for i, lv in enumerate(levels):
        shade = 0.04 + 0.045 * (len(levels) - i)
        f.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{sx * lv:.1f}" ry="{sy * lv:.1f}" transform="rotate({rot} {cx} {cy})" '
              f'fill="rgba(68,108,227,{shade:.2f})" stroke="#9fb3ee" stroke-width="1"/>')
    f.add(f'<circle cx="{cx}" cy="{cy}" r="3" fill="{BLUE}"/></g>')


def cost_fn(cx, cy, sx, sy, rot):
    a = math.radians(rot)

    def fn(p):
        dx, dy = p[0] - cx, p[1] - cy
        u = (dx * math.cos(a) + dy * math.sin(a)) / sx
        v = (-dx * math.sin(a) + dy * math.cos(a)) / sy
        return u * u + v * v
    return fn


# ---------------------------------------------------------------------------------------------- 5
def advice_rules():
    f = Fig("advice_rules", "Advice: one rule at a time, then smaller steps",
            "It reads each run like a coach and changes one gain; when that stops helping, it searches.", 360,
            "Animated, a map of kP across and kD up, shaded darker toward the best gains, the lowest cost. A path starts "
            "at the lower left. Round 1 overshoots, so the rule more kD moves it up. Round 2 rises slowly, so more kP moves "
            "it right. Round 3 overshoots a little, so a little more kD. Then three rounds pass without a new best, and it "
            "searches: it tries each gain up and down around the best, shown as a plus of four tries, then a smaller plus, "
            "closing in on the bottom of the bowl. Each step changes one gain, never more than double or half.", dur=10)
    L, T, R, B = 30, 62, 330, 340
    f.add(f'<clipPath id="ar-clip"><rect x="{L}" y="{T}" width="{R - L}" height="{B - T}" rx="6"/></clipPath>')
    box(f, L, T, R - L, B - T, rx=6)
    cx, cy = 234, 172
    bowl(f, cx, cy, 62, 30, -20, [3.4, 2.6, 1.8, 1.1, 0.5], ' clip-path="url(#ar-clip)"')
    f.text(R - 6, B - 8, "kP →", 12, MUTED, None, "end")
    f.text(L + 8, T + 18, "kD ↑", 12, MUTED)
    pts = [(78, 296), (78, 226), (166, 226), (166, 186)]
    rules = [("Overshoots", "→ more kD"), ("Slow to rise", "→ more kP"), ("A little overshoot", "→ a little more kD")]
    f.add(f'<circle cx="{pts[0][0]}" cy="{pts[0][1]}" r="6" fill="{INK2}"/>')
    f.text(pts[0][0] + 10, pts[0][1] + 18, "start", 11, INK2, 700)
    for i in range(3):
        a = 6 + i * 13
        c = f.show(a)
        (x1, y1), (x2, y2) = pts[i], pts[i + 1]
        f.add(f'<g class="{c}">')
        arrow(f, x1, y1, x2 + (0 if x1 == x2 else -7), y2 + (7 if x1 == x2 else 0), ORANGE, sw=2.2)
        f.add(f'<circle cx="{x2}" cy="{y2}" r="5" fill="{ORANGE}"/></g>')
        f.text(350, 88 + i * 40, f"Round {i + 1}: {rules[i][0]}", 12, INK, 700, cls=c)
        f.text(350, 103 + i * 40, rules[i][1], 12, ORANGE, None, cls=c)
    c = f.show(46)
    f.text(350, 222, "3 rounds, no new best:", 12, INK, 700, cls=c)
    f.text(350, 237, "search around the best,", 12, PURPLE, cls=c)
    f.text(350, 252, "each gain up and down,", 12, PURPLE, cls=c)
    f.text(350, 267, "smaller each time", 12, PURPLE, cls=c)
    # plus searches
    best = pts[-1]
    for k, (d, cen) in enumerate([(44, best), (22, (best[0] + 44, best[1])), (11, (best[0] + 44 + 22, best[1] - 11))]):
        a = 52 + k * 12
        c = f.show(a)
        x, y = cen
        f.add(f'<g class="{c}">' + "".join(
            f'<path d="M{x} {y}L{x + dx} {y + dy}" stroke="{PURPLE}" stroke-width="1.4" stroke-dasharray="3 2"/>'
            f'<circle cx="{x + dx}" cy="{y + dy}" r="3.5" fill="#ffffff" stroke="{PURPLE}" stroke-width="1.6"/>'
            for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d))) + "</g>")
    c = f.show(88)
    f.add(f'<g class="{c}"><circle cx="{best[0] + 66}" cy="{best[1] - 11}" r="7" fill="none" stroke="{GREEN}" stroke-width="2.4"/></g>')
    f.text(350, 300, "One gain per step,", 11, MUTED)
    f.text(350, 315, "never past ×2 or ×½.", 11, MUTED)
    return f


# ---------------------------------------------------------------------------------------------- 6
def step_curve(x0, y0, w, h, tau, ov=0.0, delay=0.0, n=90):
    pts = []
    for i in range(n + 1):
        t = i / n
        tt = max(0.0, t - delay)
        if ov > 0:
            z = 0.45
            wn = 3.2 / tau
            wd = wn * math.sqrt(1 - z * z)
            y = 1 - math.exp(-z * wn * tt) * (math.cos(wd * tt) + z / math.sqrt(1 - z * z) * math.sin(wd * tt)) if tt > 0 else 0
        else:
            y = 1 - math.exp(-tt / tau) if tt > 0 else 0
        pts.append((x0 + t * w, y0 - y * h))
    return pts


def model_seed():
    f = Fig("model_seed", "Smart, step 1: a model of each pod",
            "Fit a model to the first run, try many gains on it in a second, start the robot near the best.", 370,
            "Animated, three panels. 1, the first run: an orange line shows how the pod really answered a step, then a "
            "dashed blue model line is fitted over it, almost on top, from its gain, its lag and its delay. 2, on the "
            "model: forty tries of different gains are drawn as thin gray lines in a moment, slow, ringing and in "
            "between, and the one the advisor scores best is drawn in green. 3, to the robot: the model's pick is sent, "
            "but never more than double or half of the gains it has now, and the real runs take over from there. "
            "A note: the model ranks gains much as the robot does, good enough to start near the best, not to finish.", dur=10)
    # panel 1
    box(f, 16, 62, 236, 200)
    f.text(28, 84, "1  The first run", 13, INK, 700)
    x0, y0, w, h = 30, 236, 208, 110
    f.add(f'<path d="M{x0} {y0 - h - 18}V{y0}H{x0 + w}" stroke="{INK2}" fill="none"/>')
    f.add(f'<path d="M{x0} {y0}H{x0 + 12}V{y0 - h}H{x0 + w}" stroke="{BLUE}" fill="none" stroke-dasharray="5 3" stroke-width="1.2" opacity="0.5"/>')
    real = step_curve(x0 + 12, y0, w - 12, h, 0.33, ov=1, delay=0.06)
    rnd = random.Random(7)
    real = [(x, y + rnd.uniform(-1.6, 1.6)) for x, y in real]
    c = f.wipe(4, 18, 220)
    f.add(f'<clipPath id="ms-c1"><rect class="{c}" x="{x0}" y="{y0 - h - 30}" width="{w + 4}" height="{h + 40}"/></clipPath>')
    f.add(f'<path d="{poly([(x0, y0), (x0 + 12, y0)] + real)}" stroke="{ORANGE}" stroke-width="2.4" fill="none" clip-path="url(#ms-c1)"/>')
    c = f.show(22)
    model = step_curve(x0 + 12, y0, w - 12, h, 0.33, ov=1, delay=0.06)
    f.add(f'<path class="{c}" d="{poly([(x0, y0), (x0 + 12, y0)] + model)}" stroke="{BLUE}" stroke-width="2" fill="none" stroke-dasharray="6 4"/>')
    f.text(28, 254, "measured", 11, ORANGE, 700)
    f.text(96, 254, "model: gain, lag, delay", 11, BLUE, 700, cls=c)
    # panel 2
    box(f, 268, 62, 236, 200)
    f.text(280, 84, "2  Forty tries on the model", 13, INK, 700)
    X0 = 282
    f.add(f'<path d="M{X0} {y0 - h - 18}V{y0}H{X0 + w}" stroke="{INK2}" fill="none"/>')
    rnd = random.Random(3)
    for i in range(9):
        tau = rnd.uniform(0.12, 0.7)
        ov = 1 if rnd.random() < 0.5 else 0
        c = f.show(30 + i * 3)
        pts = step_curve(X0 + 12, y0, w - 12, h, tau, ov=ov, delay=0.05)
        f.add(f'<path class="{c}" d="{poly([(X0, y0), (X0 + 12, y0)] + pts)}" stroke="{GRAY}" stroke-width="1.1" fill="none"/>')
    c = f.show(60)
    best = step_curve(X0 + 12, y0, w - 12, h, 0.2, ov=0, delay=0.05)
    f.add(f'<path class="{c}" d="{poly([(X0, y0), (X0 + 12, y0)] + best)}" stroke="{GREEN}" stroke-width="2.6" fill="none"/>')
    f.text(280, 254, "the advisor scores each; ", 11, MUTED)
    f.text(410, 254, "best in green", 11, GREEN, 700, cls=c)
    # panel 3
    c = f.show(68)
    f.add(f'<g class="{c}">')
    box(f, 16, 276, 488, 58, fill="#e9f5ec", stroke=GREEN)
    f.text(28, 298, "3  To the robot", 13, INK, 700)
    f.text(28, 318, "The model's pick is sent, never past ×2 or ×½ of now; real runs take over from there.", 12, INK2)
    f.add("</g>")
    f.text(16, 356, "The model ranks gains much as the robot does: good for a start near the best, not to finish.", 11, MUTED)
    return f


# ---------------------------------------------------------------------------------------------- 7
def nelder_mead():
    f = Fig("nelder_mead", "Nelder–Mead: the triangle that walks downhill",
            "Three tries make a triangle; its worst corner keeps flipping across the other two.", 360,
            "Animated, a map of kP across and kD up, shaded darker toward the lowest cost. A triangle of three tries "
            "starts at the upper left. Step by step its worst corner flips through the middle of the other two "
            "(reflect); when the new corner is better still it stretches further (expand); near the bottom, when "
            "flipping no longer helps, it pulls in (shrink). Each old triangle stays as a faint trail, and the last, "
            "small one sits on the bottom of the bowl. Only the costs are needed, no slopes: on the model forty tries "
            "take under a second, where on the robot each would be a round.", dur=10)
    L, T, R, B = 16, 62, 330, 346
    f.add(f'<clipPath id="nm-clip"><rect x="{L}" y="{T}" width="{R - L}" height="{B - T}" rx="6"/></clipPath>')
    box(f, L, T, R - L, B - T, rx=6)
    cx, cy = 222, 236
    bowl(f, cx, cy, 70, 38, 30, [4, 3, 2, 1.2, 0.6], ' clip-path="url(#nm-clip)"')
    fn = cost_fn(cx, cy, 70, 38, 30)
    f.text(R - 6, B - 8, "kP →", 12, MUTED, None, "end")
    f.text(L + 8, T + 18, "kD ↑", 12, MUTED)
    simplex = [(60.0, 96.0), (104.0, 92.0), (72.0, 130.0)]
    frames = [(list(simplex), "start")]
    for _ in range(9):
        s = sorted(simplex, key=fn)
        best, mid, worst = s
        c = ((best[0] + mid[0]) / 2, (best[1] + mid[1]) / 2)
        r = (2 * c[0] - worst[0], 2 * c[1] - worst[1])
        if fn(r) < fn(best):
            e = (3 * c[0] - 2 * worst[0], 3 * c[1] - 2 * worst[1])
            simplex, op = ([best, mid, e], "expand") if fn(e) < fn(r) else ([best, mid, r], "reflect")
        elif fn(r) < fn(mid):
            simplex, op = [best, mid, r], "reflect"
        else:
            k = ((c[0] + worst[0]) / 2, (c[1] + worst[1]) / 2)
            if fn(k) < fn(worst):
                simplex, op = [best, mid, k], "shrink"
            else:
                simplex, op = [best, ((best[0] + mid[0]) / 2, (best[1] + mid[1]) / 2), ((best[0] + worst[0]) / 2, (best[1] + worst[1]) / 2)], "shrink"
        frames.append((list(simplex), op))
    n = len(frames)
    col = {"start": INK2, "reflect": ORANGE, "expand": GREEN, "shrink": PURPLE}
    for i, (tri, op) in enumerate(frames):
        a = 4 + i * (80 / n)
        last = i == n - 1
        if last:
            c = f.show(a)
        else:
            c = f.show(a, a + 80 / n, 0.3)
        d = poly(tri) + "Z"
        trail = "" if last else ' opacity="0.3"'
        f.add(f'<g class="{c}" clip-path="url(#nm-clip)"{trail}><path d="{d}" fill="none" stroke="{col[op]}" stroke-width="{2.4 if last else 2}" stroke-linejoin="round"/>'
              + "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{col[op]}"/>' for x, y in tri) + "</g>")
    labels = [("reflect", "Reflect", "the worst corner flips", "across the other two"),
              ("expand", "Expand", "better still? go further", "the same way"),
              ("shrink", "Shrink", "worse? pull the triangle", "in toward the best")]
    for i, (op, t, a1, a2) in enumerate(labels):
        y = 90 + i * 58
        firsts = [j for j, (_, o) in enumerate(frames) if o == op]
        f.add(f'<rect x="346" y="{y - 14}" width="12" height="12" rx="2" fill="{col[op]}"/>')
        f.text(364, y - 3, t, 13, INK, 700)
        f.text(364, y + 13, a1, 11, MUTED)
        f.text(364, y + 27, a2, 11, MUTED)
    f.text(346, 270, "Only costs, no slopes.", 12, INK, 700)
    f.text(346, 287, "On the model: 40 tries", 11, MUTED)
    f.text(346, 302, "in under a second.", 11, MUTED)
    f.text(346, 319, "On the robot each try", 11, MUTED)
    f.text(346, 334, "would be a whole round.", 11, MUTED)
    return f


# ---------------------------------------------------------------------------------------------- 8
def gp(xs, ys, xq, ell=0.55, sf=1.0, sn=0.18):
    n = len(xs)
    k = lambda a, b: sf * sf * math.exp(-0.5 * ((a - b) / ell) ** 2)
    K = [[k(xs[i], xs[j]) + (sn * sn if i == j else 0) for j in range(n)] for i in range(n)]
    Lm = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = K[i][j] - sum(Lm[i][m] * Lm[j][m] for m in range(j))
            Lm[i][j] = math.sqrt(s) if i == j else s / Lm[j][j]

    def solve(b):
        y = [0.0] * n
        for i in range(n):
            y[i] = (b[i] - sum(Lm[i][m] * y[m] for m in range(i))) / Lm[i][i]
        x = [0.0] * n
        for i in reversed(range(n)):
            x[i] = (y[i] - sum(Lm[m][i] * x[m] for m in range(i + 1, n))) / Lm[i][i]
        return x
    mean = sum(ys) / n
    alpha = solve([y - mean for y in ys])
    out = []
    for q in xq:
        ks = [k(q, x) for x in xs]
        mu = mean + sum(a * b for a, b in zip(ks, alpha))
        v = solve(ks)
        var = max(1e-9, sf * sf - sum(a * b for a, b in zip(ks, v)))
        out.append((mu, math.sqrt(var)))
    return out


def ei(mu, sd, best):
    z = (best - mu) / sd
    pdf = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    cdf = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    return (best - mu) * cdf + sd * pdf


def bayes_search():
    f = Fig("bayes_search", "Smart, step 2: a search that learns from every round",
            "A best guess through every round so far, with a band for how unsure it is.", 380,
            "Animated, a graph of cost, lower is better, against kP from half to double. Orange dots are rounds the "
            "robot ran. A blue line is the best guess of the cost everywhere, drawn through them smoothly, not exactly, "
            "because single runs are noisy; a pale blue band around it is wide where nothing has been tried and narrow "
            "near the dots. Below, a purple curve is the expected improvement: high where the guess is low, or where the "
            "band is wide enough that something better might hide. Its peak picks the next round, a dashed line. The new "
            "dot lands there, the line and band redraw and the band narrows around it. The gains kept are the lowest "
            "point of the blue line, not the luckiest dot.", dur=10)
    x0, x1, yt, yb = 58, 500, 70, 250
    lo, hi = math.log(0.5), math.log(2.0)
    X = lambda u: x0 + (u - lo) / (hi - lo) * (x1 - x0)
    true = lambda u: 1.0 + 2.6 * (u - 0.18) ** 2
    cmin, cmax = 0.4, 3.4
    Y = lambda c: yb - (min(max(c, cmin), cmax) - cmin) / (cmax - cmin) * (yb - yt)
    f.add(f'<path d="M{x0} {yt - 6}V{yb}H{x1}" stroke="{INK2}" fill="none"/>')
    for lab, u in (("×½", lo), ("×1", 0.0), ("×2", hi)):
        f.add(f'<path d="M{X(u):.1f} {yb}v5" stroke="{INK2}"/>')
        f.text(X(u), yb + 18, lab, 11, MUTED, None, "middle")
    f.text((x0 + x1) / 2, yb + 34, "kP, from half to double the best so far", 11, MUTED, None, "middle")
    f.text(16, yt + 4, "cost", 11, MUTED)
    f.text(16, yt + 18, "lower", 10, MUTED)
    f.text(16, yt + 30, "is better", 10, MUTED)
    ey0, ey1 = 300, 340
    f.add(f'<path d="M{x0} {ey1}H{x1}" stroke="{LINE}"/>')
    f.text(16, ey0 + 4, "next?", 11, PURPLE, 700)
    noise = [0.25, -0.2, 0.2, -0.12, 0.1]
    tried = [-0.5, 0.0, 0.55]
    xq0 = [lo + (hi - lo) * i / 120 for i in range(121)]
    for _ in range(1):   # the next round lands where expected improvement peaked
        res0 = gp(tried, [true(u) + noise[i] for i, u in enumerate(tried)], xq0)
        b0 = min(m for m, _ in res0)
        e0 = [ei(m, sd, b0) for m, sd in res0]
        tried.append(xq0[e0.index(max(e0))])
    xq = [lo + (hi - lo) * i / 120 for i in range(121)]
    frames = [3, 4]
    spans = [(6, 52), (56, 100)]
    for fi, k in enumerate(frames):
        xs, ys = tried[:k], [true(u) + noise[i] for i, u in enumerate(tried[:k])]
        res = gp(xs, ys, xq)
        best = min(m for m, _ in res)
        top = [(X(u), Y(m + 1.6 * s)) for u, (m, s) in zip(xq, res)]
        bot = [(X(u), Y(m - 1.6 * s)) for u, (m, s) in zip(xq, res)]
        band = poly(top + bot[::-1]) + "Z"
        line = poly([(X(u), Y(m)) for u, (m, _) in zip(xq, res)])
        eis = [ei(m, s, best) for m, s in res]
        emax = max(eis) or 1
        ep = poly([(X(u), ey1 - e / emax * (ey1 - ey0)) for u, e in zip(xq, eis)])
        pk = xq[eis.index(max(eis))]
        a, b = spans[fi]
        last = fi == len(frames) - 1
        c = f.show(a) if last else f.show(a, b, 0)
        op = "" if last else ' opacity="0"'
        f.add(f'<g class="{c}"{op}><path d="{band}" fill="rgba(68,108,227,0.16)" stroke="none"/>'
              f'<path d="{line}" stroke="{BLUE}" stroke-width="2.2" fill="none"/>'
              f'<path d="{ep} L{x1} {ey1} L{x0} {ey1}Z" fill="rgba(124,58,237,0.15)" stroke="{PURPLE}" stroke-width="1.6"/>'
              + ("" if last else f'<path d="M{X(pk):.1f} {yt - 4}V{ey1}" stroke="{PURPLE}" stroke-width="1.4" stroke-dasharray="4 3"/>'
                 f'<text x="{X(pk) + (-5 if X(pk) > 430 else 5):.1f}" y="{yt + 6}" font-size="11" font-weight="700" fill="{PURPLE}" text-anchor="{"end" if X(pk) > 430 else "start"}">next round</text>')
              + "</g>")
        if last:
            mb = min(range(len(res)), key=lambda i: res[i][0])
            c2 = f.show(86)
            f.add(f'<g class="{c2}"><circle cx="{X(xq[mb]):.1f}" cy="{Y(res[mb][0]):.1f}" r="7" fill="none" stroke="{GREEN}" stroke-width="2.6"/>'
                  f'<text x="{X(xq[mb]):.1f}" y="{Y(res[mb][0]) + 26:.1f}" font-size="11" font-weight="700" fill="{GREEN}" text-anchor="middle">kept: lowest blue</text></g>')
    for i, u in enumerate(tried):
        a = 4 if i < 3 else spans[i - 2][0] - 1
        c = f.show(a)
        f.add(f'<circle class="{c}" cx="{X(u):.1f}" cy="{Y(true(u) + noise[i]):.1f}" r="5.5" fill="{ORANGE}" stroke="#ffffff" stroke-width="1.5"/>')
    f.add(f'<circle cx="24" cy="362" r="5" fill="{ORANGE}"/>')
    f.text(34, 366, "a round on the robot", 11, INK2)
    f.add(f'<path d="M160 362h18" stroke="{BLUE}" stroke-width="2.2"/><rect x="182" y="356" width="14" height="12" fill="rgba(68,108,227,0.16)"/>')
    f.text(200, 366, "best guess, and how unsure", 11, INK2)
    f.add(f'<rect x="368" y="356" width="14" height="12" fill="rgba(124,58,237,0.15)" stroke="{PURPLE}"/>')
    f.text(386, 366, "expected improvement", 11, INK2)
    return f


# ---------------------------------------------------------------------------------------------- 9
def tune_order():
    f = Fig("tune_order", "Tune everything: why this order",
            "Each stage stands on the one before, so a mistake early never spoils the rest.", 380,
            "Animated, six numbered boxes light in turn along two rows. On blocks, with the wheels free: 1, the "
            "configuration, because a wrong inversion or gear ratio spoils every test after it; 2, feedforward, which does "
            "most of the work of reaching a speed; 3, the drive PID, which fixes only what feedforward missed; 4, steering. "
            "Then a pause to put the robot on the floor. On the floor, with its weight on the wheels: 5, feedforward, drive "
            "and steering again, because weight changes grip and load; 6, spin, straight line and slip, which check the "
            "whole robot. Save writes every stage's best at the end.", dur=10)
    rows = [("On blocks: wheels free, nothing can drive away", 70,
             [("1", "Configuration", "a wrong inversion", "spoils every test"), ("2", "Feedforward", "does most of", "the work"),
              ("3", "Drive PID", "fixes what", "feedforward missed"), ("4", "Steering", "points each", "wheel")]),
            ("On the floor: the robot's weight on the wheels", 234,
             [("5", "FF, drive, steering", "weight changes", "grip and load"), ("6", "Spin, straight, slip", "check the", "whole robot")])]
    k = 0
    for title, y, items in rows:
        f.text(16, y, title, 13, INK, 700)
        for i, (n, t, a1, a2) in enumerate(items):
            x = 16 + i * 124
            w = 112 if len(items) == 4 else 236
            if len(items) == 2:
                x = 16 + i * 248
            box(f, x, y + 12, w, 96)
            a = 5 + k * 13
            c = f.show(a, a + 12, 0)
            box(f, x, y + 12, w, 96, fill="#e8eefc", stroke=BLUE, sw=2, cls=c, opacity=0)
            c2 = f.show(a + 6)
            f.add(f'<g class="{c2}"><circle cx="{x + w - 14}" cy="{y + 26}" r="8" fill="{GREEN}"/>'
                  f'<path d="M{x + w - 18} {y + 26}l3 3 5-6" stroke="#ffffff" stroke-width="2" fill="none"/></g>')
            f.add(f'<circle cx="{x + 18}" cy="{y + 32}" r="11" fill="{BLUE}"/>')
            f.text(x + 18, y + 36, n, 12, "#ffffff", 700, "middle")
            f.text(x + 10, y + 64, t, 13, INK, 700)
            f.text(x + 10, y + 82, a1, 11, MUTED)
            f.text(x + 10, y + 96, a2, 11, MUTED)
            if i < len(items) - 1:
                ax = x + w + 2
                arrow(f, ax, y + 60, ax + (10 if len(items) == 4 else 10), y + 60, GRAY, head=6)
            k += 1
    c = f.show(54)
    f.add(f'<g class="{c}"><rect x="16" y="188" width="488" height="22" rx="6" fill="#fff7e6" stroke="{AMBER}"/>'
          f'<text x="260" y="203" font-size="11" font-weight="700" fill="{AMBER}" text-anchor="middle">Pause: put the robot on the floor, then Continue</text></g>')
    c = f.show(86)
    f.text(16, 368, "Save writes every stage's best gains at the end.", 12, INK2, 700, cls=c)
    return f


def trace(x0, y0, w, sps, scale, tau, cap=None):
    """A setpoint staircase and a first-order response to it, as two point lists: ``sps`` the setpoints held
    for equal times, ``scale`` px per unit, ``cap`` the most the response can reach (flat out: the battery)."""
    seg = w / len(sps)
    sp, rs, y = [], [], 0.0
    for k, s in enumerate(sps):
        sp += [(x0 + k * seg, y0 - s * scale), (x0 + (k + 1) * seg, y0 - s * scale)]
        for i in range(25):
            want = s if cap is None else max(-cap, min(cap, s))
            y += (want - y) * (1 - math.exp(-(seg / 25) / tau))
            rs.append((x0 + k * seg + (i + 1) * seg / 25, y0 - y * scale))
    return sp, rs


def drive_levels():
    """Decision 266: gentle, normal and flat out, side by side, each with what it judges (decision 269)."""
    f = Fig("drive_levels", "Three driving levels: gentle, normal, flat out",
            "Every tuning check runs all three: gains good at one size can be wrong at another.", 444,
            "Animated, three columns appear in turn. Each shows a steering test (angle steps, dashed, with the wheel's "
            "angle following) and a drive speed test (speed steps, dashed, with the wheel's speed following), all on the "
            "same scales. Gentle: corrections of 2 to 5 degrees (drawn twenty times bigger to be seen) and speeds of 0.8 to "
            "1.6 ft/s; it judges the small-step error, jitter and overshoot past 1 degree, where friction and slack show. "
            "Normal: 10 to 90 degree steps and everyday speeds; it judges every goal. Flat out: 90 to 170 degree swings "
            "and the robot's top speed, 13.5 ft/s, which the wheel reaches only as far as the battery lets it; it judges "
            "rise and settling time (longer goals for the bigger swing), overshoot, and how much of the top speed every "
            "wheel reaches. A goal is met only when every level meets it.", dur=10)
    cols = [("Gentle", "small light changes", [2, 0, -2, 0, 5, 0, -5, 0], 20, [0.25, 0.5, 0, -0.25, -0.5, 0], None,
             ["small-step error", "jitter when settled", "overshoot past 1°"], GREEN, "±2-5° (×20)", "0.8-1.6 ft/s"),
            ("Normal", "everyday driving", [10, 0, -10, 0, 45, 0, -45, 0, 90, 0, -90, 0], 1, [0.5, 1.0, 0, -0.5, -1.0, 0], None,
             ["every goal"], BLUE, "10-90°", "1.6-3.3 ft/s"),
            ("Flat out", "full stick", [90, 0, -90, 0, 170, 0, -170, 0], 1, [4.1, 0, -4.1, 0], 3.8,
             ["rise and settle (longer goal)", "overshoot", "top speed reached ≥ 90%"], ORANGE, "90-170°", "13.5 ft/s")]
    for i, (name, sub, steer, zoom, drive, cap, judged, color, steer_lbl, drive_lbl) in enumerate(cols):
        x = 16 + i * 168
        a = 4 + i * 26
        c = f.show(a)
        g = [f'<g class="{c}">']
        f.add("".join(g))
        box(f, x, 62, 152, 356, fill="#ffffff", stroke=LINE)
        f.text(x + 10, 84, name, 14, color, 700)
        f.text(x + 10, 100, sub, 11, MUTED)
        # steering: +-180 deg in 44 px
        f.text(x + 10, 122, "Steering " + steer_lbl, 11, INK2, 700)
        f.add(f'<line x1="{x + 10}" y1="170" x2="{x + 142}" y2="170" stroke="{LINE}"/>')
        sp, rs = trace(x + 10, 170, 132, steer, 44 / 180 * zoom, 132 / len(steer) * 0.2)
        f.add(f'<path d="{poly(sp)}" stroke="{GRAY}" stroke-dasharray="4 3" fill="none" stroke-width="1.4"/>')
        f.add(f'<path d="{poly(rs)}" stroke="{color}" fill="none" stroke-width="2"/>')
        # drive speed: +-4.1 m/s in 44 px
        f.text(x + 10, 234, "Speed " + drive_lbl, 11, INK2, 700)
        f.add(f'<line x1="{x + 10}" y1="296" x2="{x + 142}" y2="296" stroke="{LINE}"/>')
        sp, rs = trace(x + 10, 296, 132, drive, 46 / 4.1, 132 / len(drive) * 0.2, cap)
        f.add(f'<path d="{poly(sp)}" stroke="{GRAY}" stroke-dasharray="4 3" fill="none" stroke-width="1.4"/>')
        f.add(f'<path d="{poly(rs)}" stroke="{color}" fill="none" stroke-width="2"/>')
        if cap:
            f.text(x + 104, 280, "the battery's limit", 10, MUTED, anchor="middle")
        f.add("</g>")
        c2 = f.show(a + 12)
        f.add(f'<g class="{c2}">')
        f.text(x + 10, 362, "Judges", 11, INK2, 700)
        for k, j in enumerate(judged):
            f.text(x + 10, 380 + k * 15, "• " + j, 11, INK)
        f.add("</g>")
    c = f.show(84)
    f.text(260, 436, "A goal counts as met only when every level meets it.", 12, INK2, 700, anchor="middle", cls=c)
    return f


def main(out):
    for fn in (tune_score, score_noise, auto_tune, explore_grid, advice_rules, model_seed, nelder_mead, bayes_search, tune_order,
               drive_levels):
        fig = fn()
        with open(os.path.join(out, fig.key + ".svg"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(fig.svg())
        print("wrote", fig.key)


if __name__ == "__main__":
    main(sys.argv[1])
