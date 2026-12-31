"""Decision 753: the fix whose third step pushed its page past the card says its first step in one line.

"Deploy the code" as a third step (decision 744) made the Fix page of "A module shakes, buzzes or twitches",
check 5, 11 px taller than its card on a touch screen at 1536x740: the button that opens the Guide's hand
check sat half under the edge. Its first step took two lines to name two settings that the second step and
the table under it name as well. The by-finger walk is what measures the page; this holds the words."""

import unittest

from slothtune import diagnose

K = diagnose._named("pod_oscillates", "Encoder and motor agree")
STEPS = diagnose.sentences(K["fix"])
LINE = 62     # what fits one line of the card at 1536x740, with room to spare


class TheFixFitsItsCard(unittest.TestCase):
    def test_it_is_still_three_steps_and_ends_with_the_deploy(self):
        self.assertEqual(len(STEPS), 3)
        self.assertEqual(STEPS[-1], "Deploy the code.")

    def test_the_first_step_is_one_line(self):
        self.assertLessEqual(len(STEPS[0]), LINE, STEPS[0])
        self.assertIn("the hand check names", STEPS[0], "which of the two is still the hand check's to say")

    def test_both_settings_are_still_named(self):
        for name in ("inverted.angle", "absoluteEncoderInverted"):
            self.assertIn(name, STEPS[1], name)

    def test_the_hand_check_is_still_a_button_away(self):
        self.assertEqual(K.get("action"), {"type": "guide", "step": "hand"})


if __name__ == "__main__":
    unittest.main()
