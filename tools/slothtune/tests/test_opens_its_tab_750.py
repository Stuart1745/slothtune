"""Decision 750: a how-to that says to open one of this tool's tabs has a button that opens it. Twenty-eight
said "Open the Config tab" (or Live, Motors, Systems, the Checklist) and left the student to find it."""
import re
import unittest
from pathlib import Path

from slothtune import diagnose as D

WEB = Path(__file__).resolve().parents[1] / "web"
# The names the how-tos use for this tool's own tabs and views.
OURS = re.compile(r"\bOpen (?:the )?(Live|Config|Motors|Systems|Wiring|Joysticks|Calibrate|Design check|Runs|Checklist|"
                  r"Tune drive train)\b")
NOT_OURS = ("Driver Station", "Device Manager", "PathPlanner", "PhotonVision", "a browser")


def checks():
    return [(s["id"], c) for s in D.SYMPTOMS for c in s["checks"]]


def named(sid, short):
    return next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)


class Rule(unittest.TestCase):
    def test_a_how_to_that_opens_one_of_our_tabs_has_a_button(self):
        bare = [(sid, c["short"]) for sid, c in checks() if OURS.search(c["how"]) and not c.get("action")]
        self.assertEqual(bare, [])

    def test_another_programs_window_gets_no_button_of_ours(self):
        for sid, c in checks():
            if c["how"].startswith("Open ") and not OURS.search(c["how"]) and any(x in c["how"][:60] for x in NOT_OURS):
                self.assertNotIn((sid, c["short"]), D.OPENS)

    def test_twenty_eight_were_added_and_none_took_a_buttons_place(self):
        self.assertEqual(len(D.OPENS), 28)
        for (sid, short), a in D.OPENS.items():
            self.assertEqual(named(sid, short)["action"], a, (sid, short))
            self.assertTrue(named(sid, short)["how"].startswith("Open "), (sid, short))


class Buttons(unittest.TestCase):
    def setUp(self):
        self.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.page = (WEB / "index.html").read_text(encoding="utf-8")

    def test_each_opens_the_tab_its_how_to_names(self):
        names = dict(re.findall(r'(\w+): "([^"]+)"', re.search(r"const TAB_NAME = \{([^}]*)\}", self.js).group(1)))
        for (sid, short), a in D.OPENS.items():
            how = named(sid, short)["how"]
            if a["type"] == "config":
                self.assertRegex(how, r"^Open the Config tab", (sid, short))
                self.assertNotIn("path", a, "no value to change: the button opens the tab")
            else:
                self.assertEqual(a["type"], "tab")
                self.assertIn(f'id="tab-{a["tab"]}"', self.page)
                self.assertRegex(how, rf"^Open the {names[a['tab']]}\b", (sid, short))

    def test_the_page_names_the_checklist(self):
        self.assertIn('match: "Checklist"', self.js)
        self.assertIn('if (a.type === "config" && !a.path) label = "Open the Config tab";', self.js)

    def test_what_the_page_says_as_the_tab_opens_reads_as_a_sentence(self):
        # The page says "Live: <why>."
        for (sid, short), a in D.OPENS.items():
            if a["type"] != "tab":
                continue
            self.assertTrue(a["why"].strip(), (sid, short))
            self.assertFalse(a["why"].endswith("."), (sid, short))
            self.assertLessEqual(len(a["why"]), 80, (sid, short))


if __name__ == "__main__":
    unittest.main()
