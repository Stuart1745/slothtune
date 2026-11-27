"""159 audit: the skip link and a rail's "not needed" status shared the class name .skip, so every rail
step marked skip was drawn as a fixed 2 px box at the top left (Calibrate's rail went 1-5, 8) and took
invisible keyboard focus."""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(__file__), "..", "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class SkipLinkHasItsOwnClass(unittest.TestCase):
    def test_no_css_rule_styles_a_bare_skip_class(self):
        css = read("style.css")
        # A bare ".skip" selector (not .skip-link, not inside :is(...) for rail items) would hit the status.
        self.assertFalse(re.findall(r"(?m)^\s*\.skip(?![-\w])", css))
        self.assertIn(".skip-link:not(:focus) {", css)

    def test_the_link_uses_it_and_rails_still_mark_skip(self):
        self.assertIn('<a id="skip" class="skip-link" href="#main">', read("index.html"))
        self.assertIn(".rail-item:is(.later, .optional, .skip, .locked) .n", read("style.css"))


if __name__ == "__main__":
    unittest.main()
