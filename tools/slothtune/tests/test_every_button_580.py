"""Decision 580: every button on every page was pressed, with and without a robot, with whatever the page sent refused.
Two faults came of it; the page check (tools/dev/uicheck.py) now opens the pages inside a tab too."""

import os
import unittest

TOOLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read(*path):
    with open(os.path.join(TOOLS, *path), encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


class FoundByPressing(unittest.TestCase):
    def test_status_lights_fill_what_the_device_buttons_leave(self):
        self.assertIn('"history", "lights", "msgs"];', read("slothtune", "web", "trouble.js"))   # 736 added the messages
        css = read("slothtune", "web", "style.css")
        self.assertIn(".ts-home > .lights-view > .lights-box { flex: 1 1 auto; min-height: 0; }", css)
        self.assertNotIn(".lights-box { max-height", css, "a guess at the height above it is wrong once the buttons wrap")

    def test_a_refused_read_of_the_team_numbers_is_said_and_the_last_one_kept(self):
        js = read("slothtune", "web", "utilities.js")
        a = js.index('await App.api("/api/util/teams", { typed: typed(), radio_password')
        self.assertLess(js.index("if (!r || !r.table) { App.toast(", a), js.index("last = r;", a))

    def test_the_page_check_opens_the_pages_inside_a_tab_and_sends_nothing(self):
        check = read("dev", "uicheck.py")
        self.assertIn('ctx.route("**/api/**", refuse)', check)
        self.assertIn("inside(pg, tab, fails)", check)


if __name__ == "__main__":
    unittest.main()
