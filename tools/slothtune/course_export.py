"""Stuart 12-21: "lets make a full google classroom with quizes and questions etc. aim this at a freshman and
sophmore in highschool to start".

A course is an outline (course/<id>/course.json: units, each a list of lesson keys) plus one question file per
unit (course/<id>/uNN.json: multiple-choice questions on each lesson, and tasks to do at the shop). The lessons
stay in web/learn.js. This writes everything a course needs into courses.json, beside lessons.json, which the
team's site and the Classroom builder read from this public repo's main branch.

A unit's questions become quizzes of at most 20 (decision 384), split between lessons, never inside one. The
same questions are the "Check yourself" at the end of each lesson (decision 386): in Sloth Tune from web/quiz.js,
on the team's site from lessons.json.

`py -3.12 tools/slothtune lessons` writes both files; test_course_robotics1 fails until they are current.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
COURSES = os.path.join(HERE, "course")
OUT = os.path.join(HERE, "courses.json")
QUIZ_JS = os.path.join(HERE, "web", "quiz.js")
FORMAT = 2           # 2: "quizzes" in place of "questions"
MOST = 20            # questions in one quiz
SITE = "https://team.rawrobotics.org/learn/"


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def questions():
    """lesson key -> [{q, choices, answer, why}], from every course's question files."""
    out = {}
    for cid in sorted(os.listdir(COURSES)):
        for name in sorted(os.listdir(os.path.join(COURSES, cid))):
            if name.endswith(".json") and name != "course.json":
                for q in _read(os.path.join(COURSES, cid, name)).get("questions", []):
                    out.setdefault(q["lesson"], []).append({k: q[k] for k in ("q", "choices", "answer", "why")})
    return out


def quizzes(title, lessons, qs):
    """The unit's questions as quizzes of at most MOST, cut between two lessons, as even as they can be."""
    per = [[q for q in qs if q["lesson"] == k] for k in lessons]

    def cut(size):
        parts = [[]]
        for p in per:
            if parts[-1] and len(parts[-1]) + len(p) > size:
                parts.append([])
            parts[-1] += p
        return parts

    if not qs:
        return []
    parts = min(map(cut, range(max(map(len, per)), MOST + 1)), key=len)     # the first with the fewest: the most even
    return [{"title": title + (f", part {i} of {len(parts)}" if len(parts) > 1 else ""), "questions": p}
            for i, p in enumerate(parts, 1)]


def build(lessons=None):
    """lessons: lessons_export.build()'s dict (for titles); read from lessons.json when not given."""
    if lessons is None:
        lessons = _read(os.path.join(HERE, "lessons.json"))
    out = []
    for cid in sorted(os.listdir(COURSES)):
        outline = os.path.join(COURSES, cid, "course.json")
        if not os.path.isfile(outline):
            continue
        c = _read(outline)
        units = []
        for u in c["units"]:
            qpath = os.path.join(COURSES, cid, u["id"] + ".json")
            q = _read(qpath) if os.path.isfile(qpath) else {"questions": [], "tasks": []}
            units.append({
                "id": u["id"], "title": u["title"], "summary": u["summary"],
                "lessons": [{"key": k, "title": lessons["lessons"][k]["title"], "url": SITE + k} for k in u["lessons"]],
                "quizzes": quizzes(u["title"], u["lessons"], q.get("questions", [])),
                "tasks": q.get("tasks", []),
            })
        out.append({"id": c["id"], "title": c["title"], "grades": c["grades"], "summary": c["summary"], "units": units})
    return {"format": FORMAT, "courses": out}


def text(doc=None, lessons=None):
    return json.dumps(doc or build(lessons), ensure_ascii=False, indent=1) + "\n"


def quiz_js():
    rows = ",\n".join(f"  {k}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(questions().items()))
    return ('/* Each lesson\'s "Check yourself" questions. Written by `py -3.12 tools/slothtune lessons` from\n'
            f"   course/<course>/uNN.json: change those, not this. */\nconst QUIZ = {{\n{rows}\n}};\n")


def write(path=OUT, lessons=None):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text(lessons=lessons))
    with open(QUIZ_JS, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(quiz_js())
    return path
