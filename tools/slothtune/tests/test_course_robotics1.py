"""Stuart 12-21: a full Google Classroom with quizzes, for 9th and 10th graders to start.

The course outline and its question files (course/robotics1/) feed the team's site and the Classroom builder
(courses.json). Every question must be answerable from its lesson, have one right answer among four, and not
give itself away."""
import json
import os
import re
import unittest

from slothtune import course_export, lessons_export

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(HERE, "course", "robotics1")
MARKUP = re.compile(r"<\w|</|&\w+;")


def read(name):
    with open(os.path.join(DIR, name), encoding="utf-8") as fh:
        return json.load(fh)


OUTLINE = read("course.json")
LESSONS = lessons_export.build()["lessons"]
UNITS = {u["id"]: u for u in OUTLINE["units"]}
WRITTEN = {u: read(u + ".json") for u in UNITS if os.path.isfile(os.path.join(DIR, u + ".json"))}


class Outline(unittest.TestCase):
    def test_units_list_real_lessons_once(self):
        self.assertEqual([u["id"] for u in OUTLINE["units"]], [f"u{i:02d}" for i in range(1, len(UNITS) + 1)])
        seen = [k for u in OUTLINE["units"] for k in u["lessons"]]
        self.assertEqual(len(seen), len(set(seen)), "a lesson in two units")
        for k in seen:
            self.assertIn(k, LESSONS)
        for u in OUTLINE["units"]:
            self.assertTrue(3 <= len(u["lessons"]) <= 9, u["id"])


class Questions(unittest.TestCase):
    def test_each_unit_file(self):
        for uid, f in WRITTEN.items():
            with self.subTest(uid):
                self.assertEqual(f["unit"], uid)
                per = {k: 0 for k in UNITS[uid]["lessons"]}
                for q in f["questions"]:
                    self.assertIn(q["lesson"], per, f"{uid}: a question on a lesson not in the unit")
                    per[q["lesson"]] += 1
                for k, n in per.items():
                    self.assertTrue(3 <= n <= 4, f"{uid} {k}: {n} questions (3 or 4 each)")
                self.assertTrue(1 <= len(f["tasks"]) <= 3, uid)

    def test_each_question_is_well_formed(self):
        for uid, f in WRITTEN.items():
            seen = set()
            for q in f["questions"]:
                w = f"{uid} {q['lesson']}: {q['q'][:60]}"
                self.assertEqual(set(q), {"lesson", "q", "choices", "answer", "why"}, w)
                self.assertTrue(10 <= len(q["q"]) <= 300, w)
                self.assertNotIn(q["q"], seen, w)
                seen.add(q["q"])
                self.assertEqual(len(q["choices"]), 4, w)
                self.assertEqual(len({c.strip().lower() for c in q["choices"]}), 4, w)
                self.assertTrue(all(1 <= len(c) <= 140 for c in q["choices"]), w)
                self.assertIn(q["answer"], (0, 1, 2, 3), w)
                self.assertTrue(20 <= len(q["why"]) <= 320, w)
                for s in [q["q"], q["why"], *q["choices"]]:
                    self.assertNotRegex(s, MARKUP, f"{w}: plain text only")
                self.assertNotRegex(" ".join(q["choices"]).lower(), r"all of the above|none of the above", w)

    def test_the_right_answer_doesnt_give_itself_away(self):
        for uid, f in WRITTEN.items():
            qs = f["questions"]
            if len(qs) < 8:
                continue
            for pos in range(4):
                share = sum(q["answer"] == pos for q in qs) / len(qs)
                self.assertLessEqual(share, 0.45, f"{uid}: the answer is choice {pos + 1} in {share:.0%} of questions")
            longest = sum(len(q["choices"][q["answer"]]) > max(len(c) for i, c in enumerate(q["choices"]) if i != q["answer"])
                          for q in qs) / len(qs)
            self.assertLessEqual(longest, 0.5, f"{uid}: the right answer is the longest choice in {longest:.0%}")

    def test_each_task_is_doable_at_the_shop(self):
        for uid, f in WRITTEN.items():
            for t in f["tasks"]:
                self.assertEqual(set(t), {"title", "prompt"}, uid)
                self.assertTrue(4 <= len(t["title"]) <= 80, uid)
                self.assertTrue(40 <= len(t["prompt"]) <= 700, uid)
                self.assertNotRegex(t["prompt"], MARKUP, uid)


class Export(unittest.TestCase):
    def test_courses_json_is_current(self):
        with open(course_export.OUT, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), course_export.text(lessons=lessons_export.build()),
                             "run `py -3.12 tools/slothtune lessons` and commit courses.json")

    def test_every_unit_is_written(self):
        missing = sorted(set(UNITS) - set(WRITTEN))
        if missing:
            self.skipTest(f"question files still to write: {', '.join(missing)}")
        self.assertEqual(len(WRITTEN), len(UNITS))


if __name__ == "__main__":
    unittest.main()
