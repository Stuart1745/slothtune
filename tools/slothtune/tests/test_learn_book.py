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
    def test_it_is_a_tab_after_troubleshoot_with_no_number(self):
        from slothtune import stages
        html, bar = read("index.html"), stages.nav_html()
        self.assertIn('<section id="tab-learn" class="tab"', html)
        self.assertNotIn('id="learn-b"', html, "one Learn button: the bar's, not the header's")
        learn = '<button data-tab="learn" class="guide-b learn-b" data-tip="tab.learn">Learn</button>'
        self.assertIn(learn, bar)
        last = bar.rindex('class="stage-b"')
        self.assertIn('data-stage-btn="trouble"', bar[last:bar.index(learn)], "right after the last stage, Troubleshoot")
        self.assertNotIn('class="sn"', bar[bar.index(learn) - 20:bar.index(learn) + len(learn)], "no number")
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
        self.assertEqual(len(re.findall(r"\{ id: ", units)), 37)   # 12-14: the math in six chapters; 12-19: physics in two; 12-24: shop, design, careers
        self.assertGreater(len(keys), 150)
        self.assertEqual([k for k in keys if k not in defined], [])

    def test_its_tips_exist(self):
        tips = read("tips.js")
        for key in re.findall(r'data-tip="(book\.[a-z]+|tab\.learn)"', read("book.js") + read("index.html")):
            self.assertIn(f'"{key}"', tips)


if __name__ == "__main__":
    unittest.main()
