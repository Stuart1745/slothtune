"""Decision 704: by finger, the problems close to this one are one button that opens them as cards.

A problem's first page and its last list the problems close to it. By finger each link is a 44 px row: three
to seven of them pushed the first page out of its card on a 1536x740 laptop for 17 problems that had been
walked before. On a touch screen two or more are one button; it opens the same problems as cards, each with
what it looks like, and a card opens that problem. With a mouse the links show, as before."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose

WEB = Path(__file__).resolve().parent.parent / "web"
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
NEAR = JS[JS.index("  function nearHtml(c, lead) {"):JS.index("  // Decision 647: a problem opens on what it looks like")]


def close_to(sid):
    """The ids the page lists for a problem: its own list, or else the rest of its branch."""
    s = diagnose.BY_ID[sid]
    if isinstance(s.get("near"), list):
        return s["near"]
    return [x for e in diagnose.ENTRY if sid in e[3] for x in e[3] if x != sid]


class ByFinger(unittest.TestCase):
    def test_a_touch_screen_shows_one_button_for_two_or_more(self):
        self.assertIn("\n.ts-near-all { display: none; }\n", CSS)
        self.assertIn('\n:root[data-input="touch"] .ts-near:has(.linkbtn ~ .linkbtn) .linkbtn { display: none; }\n', CSS)
        self.assertIn('\n:root[data-input="touch"] .ts-near:has(.linkbtn ~ .linkbtn) .ts-near-all { display: inline-block; }\n', CSS)

    def test_a_mouse_shows_the_links_and_no_button(self):
        for line in CSS.split("\n"):
            if ".ts-near" in line and ".linkbtn" in line and "display: none" in line:
                self.assertIn('[data-input="touch"]', line)
            if ".ts-near-all" in line and "display: inline-block" in line:
                self.assertIn('[data-input="touch"]', line)

    def test_one_close_problem_stays_a_link(self):
        # A button that opens one card is a press for nothing: the page makes none, and the styles hide no lone link.
        self.assertIn('near.length > 1 ? `<button class="btn ts-near-all" data-near-all data-tip="trouble.near-all" data-quiet>'
                      'See the ${near.length} closest problems</button>` : ""', NEAR)

    def test_the_button_opens_them_as_cards_with_what_each_looks_like(self):
        show = NEAR[NEAR.index("  function showNear() {"):]
        self.assertIn("nearOf(current).map(s => `<button class=\"ts-pick-card\" data-open=\"${esc(s.id)}\"", show)
        self.assertIn('<span class="ts-pick-t">${esc(s.title)}</span><span class="ts-pick-s">${esc(s.looks_like)}</span>', show)
        self.assertIn('$$("[data-open]", box).forEach(b => b.onclick = () => { App.closeModal(); open(b.dataset.open); });', show)
        self.assertIn('$("#ts-near-close", box).onclick = () => App.closeModal();', show)
        self.assertIn('    $$("[data-near-all]", root).forEach(b => b.onclick = showNear);\n', JS)

    def test_the_list_keeps_the_order_it_is_given(self):
        # Closest first is the order of a problem's own list, or of its branch: the page must not sort it.
        self.assertNotIn(".sort(", NEAR)
        self.assertNotIn(".reverse(", NEAR)

    def test_every_problem_has_something_close_to_it(self):
        for s in diagnose.SYMPTOMS:
            self.assertGreaterEqual(len(close_to(s["id"])), 1, s["id"])

    def test_its_hover_text(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('"trouble.near-all": ["Shows the problems closest to this one, each with what it looks like.", ', tips)
        self.assertIn('"trouble.near": ["Opens this problem instead: it is close to this one, so it can look alike.", ', tips)

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_the_page_makes_the_button_only_for_two_or_more(self):
        run = ("const esc = s => String(s);\n"
               "const symptoms = [{ id: 'a', title: 'A' }, { id: 'b', title: 'B' }, { id: 'c', title: 'C' }];\n"
               "const entry = [{ key: 'x', symptoms: ['a', 'b', 'c'] }];\n" + NEAR
               + "const see = h => [(h.match(/data-open=/g) || []).length, (h.match(/See the (\\d+) closest problems/) || [])[1] || null];\n"
                 "console.log(JSON.stringify([nearHtml({ id: 'a' }, 'L'), nearHtml({ id: 'a', near: ['c'] }, 'L'),\n"
                 "  nearHtml({ id: 'a', near: [] }, 'L')].map(see)));")
        out = subprocess.run(["node", "-e", run], capture_output=True, text=True, encoding="utf-8", timeout=30)
        if out.returncode:
            raise AssertionError(out.stderr)
        self.assertEqual(json.loads(out.stdout), [[2, "2"], [1, None], [0, None]])


class TheLineOfWhatItWasBefore(unittest.TestCase):
    """Under the title, what earlier walks of this problem found. At its longest wording it ran to three
    rows on a 1536x740 window, and the first page's card scrolled inside: by finger and with a mouse."""

    SHORT = CSS[CSS.index("@media (max-height: 820px) {"):]

    def test_a_short_window_keeps_it_to_one_row(self):
        self.assertIn("  .ts-before:not(.open) { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; "
                      "cursor: pointer; }\n", self.SHORT)

    def test_the_row_cannot_push_the_page_sideways(self):
        # A row that does not wrap is as wide as its words unless the columns that hold it may shrink.
        self.assertIn("  .ts-head-body, .ts-head-notes { grid-template-columns: minmax(0, 1fr); }\n", self.SHORT)

    def test_a_tap_a_click_or_enter_opens_it_and_closes_it(self):
        self.assertIn('      p.onclick = () => p.classList.toggle("open");\n', JS)
        self.assertIn('      p.onkeydown = e => { if (e.key === "Enter") p.classList.toggle("open"); };\n', JS)
        self.assertIn('<p class="small ts-before" data-tip="trouble.before" tabindex="0">', JS)

    def test_its_hover_text_says_how_to_read_all_of_it(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn("On a short window it is cut to one row: click or tap it to read it all.", tips)

    def test_a_tall_window_shows_all_of_it(self):
        self.assertNotIn("nowrap", CSS[CSS.index(".ts-before { margin: 6px 0 0; }"):][:60])


class TheLastPage(unittest.TestCase):
    def test_its_links_sit_closer_on_a_short_window(self):
        # Six links in four rows inside a numbered step put the last step 3 px out of the card.
        short = CSS[CSS.index("@media (max-height: 820px) {"):]
        self.assertIn("  .ts-do .ts-near { gap: 0 18px; }\n", short)


if __name__ == "__main__":
    unittest.main()
