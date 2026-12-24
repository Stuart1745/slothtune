"""Stuart 12-24, decision 397: the lessons the Texas standards said were missing: the design process, shop
safety, the notebook, five on controls, then materials, measuring, drawings, quality, projects, teams and careers.

Every number is worked out in tools/dev/lessonfigs_class.py, which draws the figures; the words must agree.
Their questions are in course/more, a folder with no course.json: they show on the lesson and make no course."""
import json
import os
import re
import sys
import tempfile
import unittest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(PKG))
DEV = os.path.join(REPO, "tools", "dev")
WEB = os.path.join(PKG, "web")
if DEV not in sys.path:
    sys.path.insert(0, DEV)
import lessonfigs_class as K  # noqa: E402

from slothtune import course_export, lessons_export  # noqa: E402

SHOP = ["shop_safety", "shop_hazmat", "measure_calipers", "materials"]
DESIGN = ["design_process", "design_requirements", "design_choose", "design_prototype", "design_failure", "eng_notebook", "drawing_views", "drawing_cad",
          "quality_sixsigma", "project_plan", "team_work", "robot_systems"]
CAREERS = ["careers_roles", "careers_paths", "tech_people", "tech_next"]
PLACED = {"arm_sizing": "mechs", "drive_distance": "swervedrive", "path_planning": "swervedrive", "wiring_schematic": "wiring"}
NEW = SHOP + DESIGN + CAREERS + list(PLACED)


class ClassLessons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        book = lessons_export.build()
        cls.chapters, cls.lessons = {c["id"]: c["lessons"] for c in book["chapters"]}, book["lessons"]
        with open(os.path.join(PKG, "course", "more", "class.json"), encoding="utf-8") as fh:
            cls.questions = json.load(fh)["questions"]

    def words(self, key):
        les = self.lessons[key]
        cells = [x for t in les.get("tables", []) for r in t["rows"] for x in r]
        text = re.sub(r"<[^>]+>", "", " ".join([les["short"], *les["body"], *cells]))
        return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")

    def test_the_chapters(self):
        self.assertEqual((self.chapters["shop"], self.chapters["design"], self.chapters["careers"]), (SHOP, DESIGN, CAREERS))
        for key, ch in PLACED.items():
            self.assertIn(key, self.chapters[ch])
        ids = list(self.chapters)
        self.assertEqual(ids[:3], ["safety", "shop", "design"])
        self.assertEqual(ids[-2:], ["careers", "teks"])

    def test_the_words_say_the_worked_out_numbers(self):
        n, c = K.N, K.c
        want = {
            "design_choose": [f"= {n['totals'][0]}.", f"scoop gets {n['totals'][1]}, the claw {n['totals'][2]}", f"tie at {n['swapped'][0]}"],
            "design_prototype": [f"{r} of {K.TRIES}, {c(p)}%" for r, p in zip(K.ROUNDS[:2], n["pct"])] + [f"= {c(n['rule3'])}%"],
            "design_failure": [f"9 × 3 × 6 = {n['rpn'][0]}", f"7 × 4 × 3 = {n['rpn'][1]}", f"= {n['rpn_fixed']}", c(n["ten99"], 1) + "%", f"falls to {c(n['event99'])}%", f"it's {c(n['event999'])}%"],
            "quality_sixsigma": [c(n["dpmo"]) + " in a million", c(n["sigma"], 1) + " sigma", c(n["six"], 1) + " of every million", f"14 of {n['lost']}, {c(n['top2'])}%"],
            "project_plan": [f"= {n['days']} days", f"cutting can slip {n['slack_cut']} days, the code {n['slack_code']}"],
            "measure_calipers": [f"= {c(n['cal'], 3)} in", f"= {c(n['mic'], 3)} in", f"average is {c(n['mean'], 3)} in", c(n["spread"], 3)],
            "materials": [c(n["plate"][0], 2) + " lb or " + c(n["plate"][1], 2) + " lb", c(n["steel_e"], 1) + " times as stiff and " + c(n["steel_d"], 1) + " times as heavy", "1/" + c(n["stiff"][0]) + " of aluminum"],
            "arm_sizing": [f"= {c(n['arm'])} in·lb", c(n["kt"], 2) + " in·lb for each amp", c(n["neo40"], 1) + " in·lb", f"= {c(n['push60'])} in·lb", c(n["margin"], 1) + " times", f"it's {c(n['push20'])}",
                           c(n["deg60"]) + "° a second", c(n["deg180"]) + "° a second", c(n["arm_at_motor"], 1) + " in·lb", f"about {c(n['hold60'])} A", f"take {c(n['hold20'])} A", c(n["payload"], 1) + " lb"],
            "drive_distance": [c(n["around"], 2) + " in", "= " + c(n["per_turn"], 2) + " in", c(n["turns"], 1) + " motor turns", "about " + c(n["counts"]) + " counts", c(n["brake_ft"], 2) + " ft", c(n["worn_in"]) + " in"],
            "path_planning": [c(n["leg"][0], 1) + " ft", c(n["head"][0]) + "°", c(n["route"], 1) + " ft", c(n["half_diag"], 1) + " ft", "= " + c(n["off"], 1) + " ft off", c(n["re_leg"], 1) + " ft at " + c(n["re_head"]) + "°",
                              c(n["corner"], 1) + " ft to spare"],
        }
        for key, parts in want.items():
            for part in parts:
                self.assertIn(part, self.words(key), key)

    def test_the_plan_and_the_tables_are_the_drawings_data(self):
        start, end, slack = K.schedule()
        rows = self.lessons["project_plan"]["tables"][0]["rows"]
        self.assertEqual([(r[0], r[1], *r[3:]) for r in rows], [(t, str(d), str(start[t]), str(end[t]), str(slack[t])) for t, d, _ in K.TASKS])
        rows = self.lessons["design_failure"]["tables"][0]["rows"]
        self.assertEqual([tuple(r[:5]) for r in rows], [(name, str(a), str(b), str(d), str(v)) for (name, a, b, d), v in zip(K.RISKS, K.N["rpn"])])
        rows = self.lessons["materials"]["tables"][0]["rows"]
        for r, (name, d, s, e) in zip(rows, K.MATS):
            self.assertTrue(r[0].startswith(name), r[0])
            self.assertEqual((r[1], r[2].split(" ")[0], r[3]), (K.c(d, 3), K.c(s), K.c(e)))

    def test_what_they_say_of_our_robot_is_so(self):
        base = os.path.join(REPO, "Black team", "src", "main")
        with open(os.path.join(base, "deploy", "swerve", "modules", "physicalproperties.json"), encoding="utf-8") as fh:
            drive = json.load(fh)["conversionFactors"]["drive"]
        self.assertEqual((drive["gearRatio"], drive["diameter"]), (4.71, 3), "drive_distance works with these: change the lesson too")
        with open(os.path.join(base, "java", "frc", "robot", "Subsystems", "Intake.java"), encoding="utf-8") as fh:
            intake = fh.read()
        for part in ("CAN_ID = 9", "IN_SPEED = 0.8"):
            self.assertIn(part, intake, "robot_systems and wiring_schematic quote this")

    def test_the_drawings_in_the_repo_are_the_scripts(self):
        used = {f["src"] for k in NEW for f in self.lessons[k]["figures"]}
        self.assertEqual(used, {"img/" + f.path for f in K.figures()})
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "class"))
            for fig in K.figures():
                fig.write(d)
                with open(os.path.join(d, fig.path), encoding="utf-8") as new, open(os.path.join(WEB, "img", fig.path), encoding="utf-8") as old:
                    svg = new.read()
                    self.assertEqual(svg, old.read(), f"{fig.path}: run its script in tools/dev")
                self.assertNotIn("infinite", svg, "plays once and holds")
                self.assertGreaterEqual(min(float(x) for x in re.findall(r'font-size="([\d.]+)"', svg)), 12)

    def test_the_questions(self):
        per, seen = {}, set()
        for q in self.questions:
            w = q["q"]
            self.assertEqual(set(q), {"lesson", "q", "choices", "answer", "why"}, w)
            per[q["lesson"]] = per.get(q["lesson"], 0) + 1
            self.assertNotIn(w, seen)
            seen.add(w)
            self.assertTrue(10 <= len(w) <= 300 and 20 <= len(q["why"]) <= 320, w)
            self.assertEqual(len({x.strip().lower() for x in q["choices"]}), 4, w)
            self.assertTrue(all(1 <= len(x) <= 140 for x in q["choices"]), w)
            self.assertIn(q["answer"], (0, 1, 2, 3), w)
            self.assertNotRegex(" ".join([w, q["why"], *q["choices"]]), r"[<>]|&\w+;|\*\*|all of the above|none of the above", w)
        self.assertEqual(set(per), set(NEW))
        self.assertTrue(all(3 <= x <= 4 for x in per.values()), per)
        total = len(self.questions)
        for i in range(4):
            self.assertLessEqual(sum(q["answer"] == i for q in self.questions) / total, 0.45)
        self.assertLessEqual(sum(len(q["choices"][q["answer"]]) == max(map(len, q["choices"])) for q in self.questions) / total, 0.5)

    def test_the_questions_show_on_the_lesson_and_make_no_course(self):
        for k in NEW:
            self.assertEqual([q["q"] for q in self.lessons[k]["quiz"]], [q["q"] for q in self.questions if q["lesson"] == k])
        self.assertFalse(os.path.exists(os.path.join(PKG, "course", "more", "course.json")))
        with open(os.path.join(PKG, "courses.json"), encoding="utf-8") as fh:
            self.assertNotIn(self.questions[0]["q"], fh.read())
        self.assertIn("design_process", course_export.questions())


if __name__ == "__main__":
    unittest.main()
