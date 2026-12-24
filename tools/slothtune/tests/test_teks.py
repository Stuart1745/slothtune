"""Stuart 12-24: "go through all the lessons and add citations for what TEKS standards is being introduced or
taught: Principles of Applied Engineering, Robotics 1, Robotics 2". web/teks.js holds the standards in TEA's
words and the map; every lesson says which it covers, or that it covers none."""
import re
import unittest

from slothtune import lessons_export, teks_doc

# Lessons that cover none of the three courses' expectations, on purpose.
NO_STANDARD = {"systemcore_team"}
# The appendix lists the standards; it doesn't teach any.
APPENDIX = {"P": "teks_principles", "R1": "teks_robotics1", "R2": "teks_robotics2", "": "teks_gaps"}


LINK = re.compile(r'data-learn="(\w+)">([^<]*)</span>')


class Teks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = lessons_export.load()
        cls.teks = cls.data["TEKS"]
        cls.book = lessons_export.build(cls.data)["lessons"]

    def test_every_lesson_is_mapped(self):
        self.assertEqual(set(self.teks["map"]), set(self.data["L"]) - set(APPENDIX.values()))
        self.assertEqual({k for k, (t, i) in self.teks["map"].items() if not (t or i)}, NO_STANDARD)

    def test_every_code_is_a_real_expectation_cited_once_a_lesson(self):
        for key, (taught, introduced) in self.teks["map"].items():
            codes = (taught + " " + introduced).split()
            self.assertEqual(len(codes), len(set(codes)), key)
            self.assertLessEqual(len(codes), 6, f"{key}: cite what it really covers")
            for c in codes:
                self.assertRegex(c, r"^(P|R1|R2)-\d+[A-Z]$", key)
                self.assertIn(c, self.teks["std"], key)

    def test_the_standards_are_whole(self):
        # How many expectations each course has, counted in TEA's August 2025 text.
        n = {c: sum(1 for k in self.teks["std"] if re.match(c + r"-\d+[A-Z]$", k)) for c in ("P", "R1", "R2")}
        self.assertEqual(n, {"P": 61, "R1": 53, "R2": 71})
        for k, words in self.teks["std"].items():
            self.assertNotRegex(words, r"Page \d|August 2025|  |;$|[<>&]", k)   # plain text: learn.js does not escape it
        self.assertEqual(self.teks["std"]["R1-6D"], "describe the operation of direct current (DC) motors, including control, speed, and torque")

    def test_each_lesson_shows_its_citations(self):
        for key, (taught, introduced) in self.teks["map"].items():
            tables = [t for t in self.book[key].get("tables", []) if t["caption"] == "Texas standards (TEKS)"]
            n = len((taught + " " + introduced).split())
            self.assertEqual(len(tables), 1 if n else 0, key)
            if n:
                self.assertEqual([r[0].split(":")[0] for r in tables[0]["rows"]], ["Taught"] * len(taught.split()) + ["Introduced"] * len(introduced.split()), key)
                self.assertTrue(any("tea.texas.gov" in x["url"] for x in self.book[key]["links"]), key)
        row = self.book["motor_curve"]["tables"][-1]["rows"][0]
        self.assertEqual(row[0], "Taught: Robotics I §127.395(d)(6)(D)")

    def test_the_report_is_up_to_date(self):
        with open(teks_doc.OUT, encoding="utf-8") as fh:
            self.assertEqual(fh.read().replace("\r\n", "\n"), teks_doc.text(self.data), "run: py -3.12 tools/slothtune lessons")

    def test_every_suggestion_would_add_something(self):
        cov = teks_doc.coverage(self.teks)
        for title, _, codes in teks_doc.suggestions(self.teks):
            for c in codes.split():
                self.assertIn(c, cov, title)
            self.assertTrue(any(not cov[c][0] for c in codes.split()), f"{title}: every expectation is taught already")

    def test_the_appendix_has_every_standard_of_each_class_and_its_lessons(self):
        cov = teks_doc.coverage(self.teks)
        titles = {k: v["title"] for k, v in self.book.items()}
        for c in ("P", "R1", "R2"):
            page = self.book[APPENDIX[c]]
            rows = [(r, m) for t in page["tables"] for r, m in zip(t["rows"], t["marks"], strict=True)]
            self.assertEqual([f"{c}-{r[0]}" for r, _ in rows], [k for k in cov if k.startswith(c + "-")])
            for r, mark in rows:
                code = f"{c}-{r[0]}"
                taught, introduced = cov[code]
                self.assertEqual(r[1], self.teks["std"][code])
                self.assertEqual(mark, "taught" if taught else "introduced" if introduced else "missing", code)
                self.assertIn({"taught": "Taught", "introduced": "Introduced only", "missing": "Missing"}[mark], r[2])
                self.assertEqual(sorted(LINK.findall(r[3])), sorted((k, titles[k]) for k in introduced), code)
                self.assertEqual(sorted(LINK.findall(r[4])), sorted((k, titles[k]) for k in taught), code)

    def test_the_appendix_lists_every_gap_once(self):
        cov, listed = teks_doc.coverage(self.teks), {"missing": [], "introduced": []}
        page = self.book["teks_gaps"]
        for t in page["tables"]:
            for r, mark in zip(t["rows"], t.get("marks", []), strict="marks" in t):
                name = t["caption"].split(":")[0]
                c = next(k for k, v in self.teks["courses"].items() if v["name"] == name)
                listed[mark].append(f"{c}-{r[0]}")
        self.assertEqual(listed["missing"], [k for k, (t, i) in cov.items() if not t and not i])
        self.assertEqual(listed["introduced"], [k for k, (t, i) in cov.items() if i and not t])

    def test_the_appendix_is_last_and_not_counted_as_reading(self):
        self.assertEqual(self.data["UNITS"][-1]["lessons"], ["teks_gaps", "teks_principles", "teks_robotics1", "teks_robotics2"])
        self.assertTrue(self.data["UNITS"][-1]["appendix"])


if __name__ == "__main__":
    unittest.main()
