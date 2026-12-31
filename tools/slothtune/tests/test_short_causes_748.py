"""Decision 748: a cause is said in short sentences. Thirteen causes ran one sentence past 30 words, most
with a colon or a semicolon where a full stop belonged. One ran on only because the page starts a sentence
at a capital, and its next sentence began with kP."""
import unittest

from slothtune import diagnose as D

MOST = 30


def words(sentence):
    return len(sentence.split())


def long_ones(field):
    return [(s["id"], c["short"], words(x)) for s in D.SYMPTOMS for c in s["checks"]
            for x in D.sentences(c[field]) if words(x) > MOST]


def cause(sid, n):
    return D.BY_ID[sid]["checks"][n - 1]["if_no"]


class Causes(unittest.TestCase):
    def test_no_sentence_of_a_cause_runs_past_thirty_words(self):
        self.assertEqual(long_ones("if_no"), [])

    def test_the_other_parts_get_no_longer(self):
        # Not shortened here: a question, five how-tos and nine fixes, most of them a list in brackets.
        self.assertLessEqual(len(long_ones("q")), 1)
        self.assertLessEqual(len(long_ones("how")), 5)
        self.assertLessEqual(len(long_ones("fix")), 9)

    def test_a_cause_starts_with_what_is_wrong_and_then_says_more(self):
        self.assertEqual(D.sentences(cause("mechanism_off", 3)),
                         ["The encoder's zero is wrong.", "The encoder was swapped, remounted or slipped on its shaft.",
                          "Or the zero was set only in REV Hardware Client, and the code resets the SPARK's settings as it starts."])
        self.assertEqual(D.sentences(cause("new_noise", 2))[0], "Something is in the way or worn.")
        self.assertEqual(D.sentences(cause("can_errors", 7))[0], "Something garbles the frames.")
        self.assertEqual(D.sentences(cause("no_robot_code", 1))[0],
                         "The code is on the roboRIO and running, but it hasn't finished starting.")

    def test_a_sentence_that_began_with_a_gain_no_longer_runs_into_the_one_before(self):
        self.assertEqual(D.sentences(cause("mechanism_shaky", 10)),
                         ["The SPARK's speed reading is an average, so it runs late.",
                          "The gain kP acts on that late reading: it keeps adding power after the speed has come back, and the speed surges."])

    def test_no_sentence_of_any_cause_starts_small(self):
        # The page's split wants a capital, a digit, a quote or a bracket after the full stop.
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                self.assertNotRegex(c["if_no"], r"[a-z0-9)]\. [a-z]", (s["id"], c["short"]))

    def test_no_fact_was_dropped(self):
        wall = cause("hit_wall", 8)
        self.assertIn("6.3 V on a roboRIO 1", wall)
        self.assertIn("6.75 V on a roboRIO 2", wall)
        self.assertIn("a SPARK MAX fresh from its box is ID 0", cause("can_errors", 3))
        ratio = cause("gear_ratio", 3)
        for x in ("3 x spur / pinion", "5.50", "5.08", "4.71", "4.50, 4.29, 4.00, 3.75 and 3.56", "21T, 20T and 19T"):
            self.assertIn(x, ratio)
        self.assertIn("12 V and at most 15 A (REV's PDH specs)", cause("leds_dark", 8))
        for x in ("the roboRIO's CAN terminal", "the radio's input", "the Canandgyro"):
            self.assertIn(x, cause("cuts_out", 7))


if __name__ == "__main__":
    unittest.main()
