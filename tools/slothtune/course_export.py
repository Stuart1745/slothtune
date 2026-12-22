"""Stuart 12-21: "lets make a full google classroom with quizes and questions etc. aim this at a freshman and
sophmore in highschool to start".

A course is an outline (course/<id>/course.json: units, each a list of lesson keys) plus one question file per
unit (course/<id>/uNN.json: multiple-choice questions on each lesson, and tasks to do at the shop). The lessons
stay in web/learn.js. This writes everything a course needs into courses.json, beside lessons.json, which the
team's site and the Classroom builder read from this public repo's main branch.

`py -3.12 tools/slothtune lessons` writes both files; test_course_robotics1 fails until they are current.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
COURSES = os.path.join(HERE, "course")
OUT = os.path.join(HERE, "courses.json")
FORMAT = 1
SITE = "https://team.rawrobotics.org/learn/"


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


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
                "questions": q.get("questions", []),
                "tasks": q.get("tasks", []),
            })
        out.append({"id": c["id"], "title": c["title"], "grades": c["grades"], "summary": c["summary"], "units": units})
    return {"format": FORMAT, "courses": out}


def text(doc=None, lessons=None):
    return json.dumps(doc or build(lessons), ensure_ascii=False, indent=1) + "\n"


def write(path=OUT, lessons=None):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text(lessons=lessons))
    return path
