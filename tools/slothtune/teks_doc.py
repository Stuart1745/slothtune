"""docs/TEKS.md: which Texas standards the lessons cover, and what is missing (Stuart 12-24).

Written from web/teks.js by `py -3.12 tools/slothtune lessons`; test_teks fails until it is. The suggestions
are the hand-written part: each names the expectations it would cover, and a suggestion whose expectations
are all taught already is a test failure, so this page can't keep asking for what exists."""
import os
import re

from . import lessons_export

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "TEKS.md")
NONE = "Not covered"

# (title, what it would hold, the expectations it would teach), most useful first.
CONTROLS = [
    ("Programming a robot (a new chapter, about 7 lessons)",
     "Variables and outputs; if, else and switch; loops, and why robot code must never wait in one; methods; comments; "
     "a flowchart and pseudocode before the code; a sensor decision in the 20 ms loop. In Java, from our own robots' code.",
     "R2-7A R2-7B R2-7C R2-7D R2-7E R2-7F R2-7G R2-7H R2-7I R2-7J"),
    ("Open loop and closed loop", "Inputs, process, outputs. A timed drive against a drive to an encoder distance, and what a push does to each.",
     "P-1B P-1C R2-5C"),
    ("Servo motors", "What makes a servo: a motor, a gearbox, an angle sensor and a loop. Pulse-width control, angle limits, torque; a hobby "
     "servo beside a NEO holding a position.", "R1-6E R2-6G"),
    ("Thresholds: turning a reading into a decision", "Working out the number from measured readings, noise included; two thresholds so it "
     "doesn't chatter; debounce.", "R2-6H R2-5D"),
    ("Degrees of freedom and joints", "Counting them for a drivebase, an elevator, an arm and a wrist; turning and sliding joints; what a design gains and pays for one more.",
     "R2-6B"),
    ("Linkages, grippers and end effectors", "Four-bar linkages, rack and pinion, gripper force through a linkage; rollers against claws.", "R1-7C R2-8C"),
    ("Sizing an arm: torque, gear ratio and payload", "From the piece's weight and the arm's length to the motor, the ratio, the time it takes and the current, with a safety margin.",
     "R1-7B"),
    ("Driving a distance with encoders", "Counts to inches to a stop at 10 ft: measure, compute, test, correct.", "R2-6J"),
    ("Planning a path", "Waypoints and geometry: a route around an obstacle, the turns and distances in it, and correcting it from the encoders, gyro and camera together.",
     "R2-6K"),
    ("Reading and drawing a wiring schematic", "The symbols, then our own robot's power and CAN schematic, read and redrawn.", "R1-8H R2-9H"),
    ("How the robot's systems work together", "Power, control, communication, sensing and mechanisms as one system, traced through picking up one piece.", "P-1D P-6A P-7A"),
]
CLASS = [
    ("The engineering design process", "Define, research, brainstorm, choose with a decision matrix, prototype, test, improve, on a real mechanism from one of our robots.",
     "P-1G P-5A P-5C P-5E P-6B P-8A P-8C P-10A P-10B P-10C P-10D P-10E P-10G R1-8A R1-8B R1-8C R1-8D R1-10A R2-9A R2-9B R2-9C R2-9D"),
    ("Shop safety", "Safety glasses and other PPE, OSHA, lockout before reaching in, battery acid and damaged batteries: what is hazardous and where it goes.",
     "P-3B P-3C P-3D P-3E R1-4B R1-4C R1-4D R1-4E R2-4B R2-4C R2-4D"),
    ("The engineering notebook", "What a page holds, why it is dated and never erased, and how it serves awards and patents.", "P-2B P-2E P-8D R1-8G R2-9G"),
    ("Measuring with calipers", "Reading a caliper and a micrometer, tolerance, and measuring the same part three times.", "P-3H R1-9B R2-10B"),
    ("Engineering materials", "Aluminum, polycarbonate, steel and 3D-printed plastics: strength, stiffness, weight, and how each is tested.", "P-5B"),
    ("Quality and Six Sigma", "Defects, variation, the DMAIC steps, using our own match logs as the data.", "R1-8E R1-8F R2-9E R2-9F"),
    ("Testing and predicting failure", "Test against the requirements, find the weakest part first, count the failures.", "P-10F P-10H R1-10D R2-11E"),
    ("Drawings and CAD", "Line types, views, dimensions and sections, then the same part in Onshape.", "P-9A P-9C P-9D P-9E P-9F P-9H P-2C"),
    ("Running a project and a team", "A build-season schedule: starting, planning, doing, checking and closing; the roles on a team; settling a disagreement.",
     "R1-3A R1-3B R1-2A R1-2B R2-3A R2-3B R2-2A P-8B"),
    ("Careers in robotics", "Technician, technologist and engineer; certifications, apprenticeships, degrees and ABET.", "P-1E P-6C P-7B R1-1A R1-1B R1-1C R1-1G R1-1H R1-1I"),
    ("Technology and people", "How engineering fields grew, what automation changes, what comes next, and engineering ethics.", "P-1A P-4A P-4B P-4C P-4D P-6D P-7C R1-1D"),
]


def coverage(teks):
    """code -> (taught lessons, introduced lessons), in lesson order."""
    out = {c: ([], []) for c in teks["std"] if re.search(r"[A-Z]$", c)}
    for key, levels in teks["map"].items():
        for i in (0, 1):
            for code in levels[i].split():
                out[code][i].append(key)
    return out


def cite(teks, code):
    c, n, part = re.match(r"(\w+)-(\d+)(\w)$", code).groups()
    return f"{teks['courses'][c]['name']} ({n})({part})"


def short(codes):
    """R1-6D R1-6E -> Robotics I 6D, 6E."""
    names, by = {"P": "Principles", "R1": "Robotics I", "R2": "Robotics II"}, {}
    for x in codes.split():
        c, n = x.split("-")
        by.setdefault(c, []).append(n)
    return "; ".join(f"{names[c]} {', '.join(v)}" for c, v in by.items())


def text(data=None):
    data = data or lessons_export.load()
    teks, title = data["TEKS"], {k: lessons_export._plain(v["title"]) for k, v in data["L"].items()}
    cov = coverage(teks)
    o = ["# Texas standards (TEKS) in the lessons", "",
         "Written by `py -3.12 tools/slothtune lessons` from `tools/slothtune/web/teks.js`. Change that, not this page.", "",
         "The standards are TEA's, word for word: 19 TAC Chapter 127, Subchapter I, "
         "[August 2025 update](https://tea.texas.gov/laws-and-rules/sboe-rules-tac/sboe-tac-currently-effect/ch127i.pdf). Each lesson shows its own as a table at its end.", "",
         "- **Taught**: a lesson explains the expectation, or a topic it names, with a worked example or a drawing.",
         "- **Introduced**: a lesson gives the background, or one part of it.",
         "- **Not covered**: no lesson does. Many of these are things a student does (a notebook, a drawing, a build), so the class has to do them; a lesson can only prepare for them.", "",
         "Reading a lesson doesn't meet an expectation that says demonstrate, implement or construct. The teacher decides that. "
         "Each course must also teach the employability skills in §127.15, which the lessons don't cover.", "",
         "| Course | Expectations | Taught | Introduced only | Not covered |", "|---|---|---|---|---|"]
    for c, course in teks["courses"].items():
        mine = [v for k, v in cov.items() if k.startswith(c + "-")]
        t, i = sum(1 for a, b in mine if a), sum(1 for a, b in mine if b and not a)
        o.append(f"| {course['name']} §{course['section']} | {len(mine)} | {t} | {i} | {len(mine) - t - i} |")
    for head, lead, items in (("Lessons to add: controls and robotics", "Most useful first.", CONTROLS),
                              ("Lessons to add: the rest of the courses", "Needed for the class, though not about controls.", CLASS)):
        o += ["", f"## {head}", "", lead, "", "| # | Lesson | What it would hold | Expectations |", "|---|---|---|---|"]
        o += [f"| {n} | {t} | {what} | {short(codes)} |" for n, (t, what, codes) in enumerate(items, 1)]
    for c, course in teks["courses"].items():
        o += ["", f"## {course['name']} (§{course['section']})"]
        for code, words in teks["std"].items():
            if not code.startswith(c + "-"):
                continue
            if code not in cov:
                o += ["", f"### ({code.split('-')[1]}) {words}", "", "| | Expectation | Status | Lessons |", "|---|---|---|---|"]
                continue
            t, i = cov[code]
            cell = "; ".join(x for x in (("Taught: " + ", ".join(title[k] for k in t)) if t else "", ("Introduced: " + ", ".join(title[k] for k in i)) if i else "") if x)
            o.append(f"| {code.split('-')[1]} | {words} | {'Taught' if t else 'Introduced' if i else NONE} | {cell} |")
    return "\n".join(o) + "\n"


def write(path=OUT, data=None):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text(data))
    return path
