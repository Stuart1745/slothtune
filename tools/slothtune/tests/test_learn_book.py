"""Stuart 12-10: "a tab called learn that has all the tooltip lessons in a lesson/studyguide/text book
style format". The Learn tab reads every lesson as a book: chapters in teaching order, a page per
lesson with the lesson's own words and drawings, a chapter page, a study guide and a search."""
import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class TheTab(unittest.TestCase):
    def test_it_is_a_tab_with_its_own_button_in_the_header(self):
        html = read("index.html")
        self.assertIn('<section id="tab-learn" class="tab"', html)
        self.assertIn('<button id="learn-b" class="btn" data-tip="tab.learn">Learn</button>', html)
        self.assertLess(html.index('src="learn.js"'), html.index('src="book.js"'))
        self.assertIn('"Book"', read("loadcheck.js"))

    def test_the_pages_are_the_lessons_own_words(self):
        book, learn = read("book.js"), read("learn.js")
        self.assertIn("Learn.article(key)", book)
        self.assertIn("${article(key)}", learn)   # the drawer shows the same article
        self.assertRegex(learn, r"return \{ L, UNITS, LINK, open, article,")

    def test_it_has_a_cover_chapters_a_study_guide_and_a_search(self):
        book = read("book.js")
        for part in ("function cover()", "function chapter(u)", "function lesson(key)", "function guide()", 'id="bk-q"'):
            self.assertIn(part, book)

    def test_a_word_in_a_page_turns_to_its_page(self):
        self.assertIn('e.target.closest("#bk-page [data-learn]")', read("book.js"))

    def test_every_chapter_lesson_is_a_lesson(self):
        learn = read("learn.js")
        start = learn.index("const UNITS = [")
        units = learn[start:learn.index("];", start)]
        keys = [k for arr in re.findall(r"lessons: \[([^\]]*)\]", units) for k in re.findall(r'"([A-Za-z_0-9]+)"', arr)]
        defined = set(re.findall(r"^    ([A-Za-z_0-9]+): \{ title", learn, re.M))
        self.assertEqual(len(re.findall(r"\{ id: ", units)), 18)
        self.assertGreater(len(keys), 150)
        self.assertEqual([k for k in keys if k not in defined], [])

    def test_its_tips_exist(self):
        tips = read("tips.js")
        for key in re.findall(r'data-tip="(book\.[a-z]+|tab\.learn)"', read("book.js") + read("index.html")):
            self.assertIn(f'"{key}"', tips)


if __name__ == "__main__":
    unittest.main()
