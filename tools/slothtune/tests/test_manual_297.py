"""Decision 297 (Stuart 12-10: a user manual "in the same style we have for the odoo tools"): web/manual.html,
opened from the Help menu in a tab of its own. The house style is kept whole: every chapter says what
it's for and where, then How to, What you should see, a drawing of the screen with numbered parts and
each part explained, Good to know where it helps, and a Try it. The repo is public, so roles, never names."""
import os
import re
import unittest
from html.parser import HTMLParser

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class Sections(HTMLParser):
    """Each <section class="stop">'s text and the dots inside its drawing and its list of calls."""

    def __init__(self):
        super().__init__()
        self.stops, self.ids, self.hrefs, self.depth, self.cur = [], set(), [], 0, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and (a.get("href") or "").startswith("#"):
            self.hrefs.append(a["href"][1:])
        if tag == "section" and "stop" in (a.get("class") or "").split():
            self.cur = {"id": a.get("id"), "classes": [], "text": ""}
            self.stops.append(self.cur)
            self.depth = 0
        if self.cur is not None:
            if tag == "section":
                self.depth += 1
            self.cur["classes"].append((tag, a.get("class") or ""))

    def handle_endtag(self, tag):
        if self.cur is not None and tag == "section":
            self.depth -= 1
            if self.depth == 0:
                self.cur = None

    def handle_data(self, data):
        if self.cur is not None:
            self.cur["text"] += data


class TheManual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read("manual.html")
        cls.p = Sections()
        cls.p.feed(cls.html)

    def test_it_opens_from_the_help_menu(self):
        self.assertIn('<button id="manual" class="btn" data-tip="header.manual">User manual</button>', read("index.html"))
        self.assertIn('window.open("manual.html", "_blank", "noopener")', read("app.js"))
        self.assertIn('"header.manual":', read("tips.js"))

    def test_every_chapter_keeps_the_house_style(self):
        self.assertGreaterEqual(len(self.p.stops), 20)
        for n, s in enumerate(self.p.stops, 1):
            cls = " ".join(c for _, c in s["classes"])
            for part in ("stop-num", "purpose", "where", "howto", "see", "screen", "calls", "try"):
                self.assertIn(part, cls, f"chapter {n} ({s['id']}) has no {part}")
            nums = re.search(r'<span class="stop-num">(\d+)</span>', self.html[self.html.index(f'id="{s["id"]}"'):]).group(1)
            self.assertEqual(int(nums), n, "chapters are numbered in order")

    def test_every_numbered_dot_is_explained(self):
        for s in self.p.stops:
            start = self.html.index(f'id="{s["id"]}"')
            end = self.html.find('<section class="', start + 10)
            body = self.html[start:end if end > 0 else None]
            shot = body[body.index('class="screen"'):body.index('<ol class="calls">')]
            calls = body[body.index('<ol class="calls">'):]
            drawn = sorted(int(d) for d in re.findall(r'<i class="dot">(\d+)</i>', shot))
            told = sorted(int(d) for d in re.findall(r'<li><span class="dot">(\d+)</span>', calls))
            self.assertEqual(drawn, list(range(1, len(drawn) + 1)), f"{s['id']}: the drawing's dots run 1, 2, 3…")
            self.assertEqual(told, drawn, f"{s['id']}: each dot in the drawing is explained once")

    def test_every_link_inside_lands(self):
        missing = sorted(set(h for h in self.p.hrefs if h not in self.p.ids))
        self.assertEqual(missing, [])

    def test_the_chapters_that_move_the_robot_say_so(self):
        moves = {s["id"] for s in self.p.stops if "Moves the robot" in s["text"].split("\n")[0] + s["text"][:400]}
        for cid in ("safety", "design", "wiring", "calibrate", "tune", "systems", "testing", "field", "redo"):
            self.assertIn(cid, moves, f"{cid} has buttons that move the robot")

    def test_it_reads_offline_and_needs_no_token(self):
        self.assertNotRegex(self.html, r'<(script|link)[^>]+(src|href)="https?://', "nothing fetched from the internet")
        self.assertNotIn("<script", self.html)
        for img in re.findall(r'(?:src|srcset|href)="(img/[^"]+)"', self.html):
            self.assertTrue(os.path.isfile(os.path.join(WEB, img)), img)

    def test_light_and_dark(self):
        self.assertIn("@media (prefers-color-scheme: dark)", self.html)


if __name__ == "__main__":
    unittest.main()
