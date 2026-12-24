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


def suggestions(teks, area=None):
    """(title, what it would hold, the expectations it would teach), most useful first."""
    return [(a["title"], a["what"], a["codes"]) for a in teks["add"] if area in (None, a["area"])]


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
         "[August 2025 update](https://tea.texas.gov/laws-and-rules/sboe-rules-tac/sboe-tac-currently-effect/ch127i.pdf). Each lesson shows its own as a table at its end, and the book's appendix shows this map with links.", "",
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
    for head, lead, items in (("Lessons to add: controls and robotics", "Most useful first.", suggestions(teks, "controls")),
                              ("Lessons to add: the rest of the courses", "Needed for the class, though not about controls.", suggestions(teks, "class"))):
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
