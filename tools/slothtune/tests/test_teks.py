"""Stuart 12-24: "go through all the lessons and add citations for what TEKS standards is being introduced or
taught: Principles of Applied Engineering, Robotics 1, Robotics 2". web/teks.js holds the standards in TEA's
words and the map; every lesson says which it covers, or that it covers none."""
import re
import unittest

from slothtune import lessons_export, teks_doc

# Lessons that cover none of the three courses' expectations, on purpose.
NO_STANDARD = {"systemcore_team"}


class Teks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = lessons_export.load()
        cls.teks = cls.data["TEKS"]
        cls.book = lessons_export.build(cls.data)["lessons"]

    def test_every_lesson_is_mapped(self):
        self.assertEqual(set(self.teks["map"]), set(self.data["L"]))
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
        for title, _, codes in teks_doc.CONTROLS + teks_doc.CLASS:
            for c in codes.split():
                self.assertIn(c, cov, title)
            self.assertTrue(any(not cov[c][0] for c in codes.split()), f"{title}: every expectation is taught already")


if __name__ == "__main__":
    unittest.main()
