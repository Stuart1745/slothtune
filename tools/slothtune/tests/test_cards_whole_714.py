"""Decision 714: by finger, All problems shows every card whole, and its group switch is not cut.

By finger every button has a floor of 44 px. In the pane that scrolls, each row of cards took that floor as
its whole height: all 47 cards were cut to 44 px (70 px on the big screen), their words running on under the
card below. The switch over the groups was squeezed to 30 px by the list under it, its names cut. Found by
measuring every button on Troubleshoot's first page; by mouse nothing was cut."""

import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "web" / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")


def rule(selector):
    """The declarations of the one rule that starts a line with ``selector {``."""
    found = re.findall(r"^" + re.escape(selector) + r" \{([^}]*)\}", CSS, re.M)
    assert len(found) == 1, (selector, len(found))
    return found[0]


class Cards(unittest.TestCase):
    def test_a_row_is_as_tall_as_its_tallest_card(self):
        cards = rule(".sym-pane .symptoms")
        self.assertIn("grid-auto-rows: max-content;", cards)
        self.assertIn("overflow-y: auto;", cards, "the cards scroll inside their pane, never the page")

    def test_the_floor_by_finger_is_still_there(self):
        # The floor is right for a button; it is the row that must not take it as its height.
        self.assertIn(':root[data-input="touch"]', CSS)
        self.assertRegex(CSS, r"min-height: 44px")

    def test_a_card_cuts_nothing_off(self):
        self.assertNotIn("overflow", rule(".symptom"), "a card that hid its overflow would cut its own words")


class Switch(unittest.TestCase):
    def test_the_switch_keeps_its_height_in_the_column(self):
        self.assertEqual(rule(".sym-cats .seg").strip(), "align-self: flex-start; flex: none;")
        self.assertIn("flex-direction: column;", rule(".sym-cats"))

    def test_its_three_names_fit_one_line(self):
        self.assertEqual(rule(".sym-cats .seg button").strip(), "padding-inline: 8px;")


if __name__ == "__main__":
    unittest.main()
