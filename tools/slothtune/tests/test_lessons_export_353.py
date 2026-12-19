"""Decision 353 (Stuart 12-19): the lessons on the team's site, kept in sync with Sloth Tune.

lessons.json is learn.js's lessons as plain data. The site reads it from main, so it must never fall behind
learn.js, and it may hold only the few HTML tags the site knows how to show."""
import json
import os
import re
import unittest

from slothtune import lessons_export

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = re.compile(r"<(/?)(\w+)([^>]*)>")
# Every tag the site's reader allows, with the attributes each may carry.
ALLOWED = {"b": "", "i": "", "code": "", "sup": "", "sub": "",
           "span": r'( class="(term|mono)"( tabindex="0")?( data-learn="\w+")?)',
           "a": r'( href="https://[^"\s<>]+"( target="_blank")?( rel="noopener")?)'}


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


class Export(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fresh = lessons_export.build()
        with open(lessons_export.OUT, encoding="utf-8") as fh:
            cls.committed = fh.read()

    def test_the_committed_file_is_up_to_date(self):
        self.assertEqual(self.committed, lessons_export.text(self.fresh),
                         "a lesson changed: run `py -3.12 tools/slothtune lessons` and commit lessons.json")

    def test_every_chapter_lists_real_lessons_and_every_lesson_is_in_one(self):
        les, seen = self.fresh["lessons"], []
        self.assertGreater(len(les), 200)
        for ch in self.fresh["chapters"]:
            self.assertRegex(ch["id"], r"^[\w-]+$")
            for k in ch["lessons"]:
                self.assertIn(k, les)
                seen.append(k)
        self.assertEqual(sorted(seen), sorted(les), "each lesson in exactly one chapter")
        self.assertIn("camera_fov", les)

    def test_only_tags_the_site_shows(self):
        for key, les in self.fresh["lessons"].items():
            for s in strings(les):
                for m in TAG.finditer(s):
                    close, name, attrs = m.groups()
                    self.assertIn(name, ALLOWED, f"{key}: <{name}>")
                    if not close:
                        self.assertRegex(attrs, "^" + (ALLOWED[name] or "") + "$", f"{key}: {m.group(0)}")
                    if name == "span" and "data-learn" in attrs:
                        self.assertIn(re.search(r'data-learn="(\w+)"', attrs).group(1), self.fresh["lessons"], key)

    def test_every_figure_is_a_file_in_the_public_repo(self):
        for key, les in self.fresh["lessons"].items():
            for f in les.get("figures", []):
                self.assertRegex(f["src"], r"^img/[\w/-]+\.(svg|png)$", key)
                self.assertTrue(os.path.isfile(os.path.join(HERE, "web", f["src"])), f"{key}: {f['src']}")
                self.assertTrue(f["alt"] and f["caption"], key)

    def test_links_are_https_and_nothing_runs(self):
        for key, les in self.fresh["lessons"].items():
            for ln in les.get("links", []):
                self.assertTrue(ln["url"].startswith("https://"), key)
            for s in strings(les):
                self.assertNotRegex(s.lower(), r"<script|javascript:|on\w+=", key)

    def test_the_sites_own_rules(self):
        # The team's site (REQ-P3-63) drops a lesson that breaks these: keep them true here.
        for ch in self.fresh["chapters"]:
            self.assertNotRegex(ch["title"], r"[<&]", ch["id"])
        for key, les in self.fresh["lessons"].items():
            self.assertRegex(key, r"^[A-Za-z0-9_]{1,64}$")
            self.assertNotRegex(les["title"], r"[<&]", f"{key}: a title is plain text")
            for f in les.get("figures", []):
                self.assertRegex(f["src"], r"^img/[A-Za-z0-9_/-]+\.(svg|png)$", key)
                if "year" in f:
                    self.assertIsInstance(f["year"], int, key)
            for s in strings(les):
                for m in re.finditer(r"&([#A-Za-z0-9]+);", s):
                    self.assertIn(m.group(1), lessons_export.KEPT_ENTITIES, f"{key}: {m.group(0)} (write the character)")

    def test_it_is_plain_json(self):
        self.assertEqual(json.loads(self.committed)["format"], lessons_export.FORMAT)


if __name__ == "__main__":
    unittest.main()
