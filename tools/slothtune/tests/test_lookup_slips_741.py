"""Decision 741: the lookups read a slip of the fingers too.

Words about a status light, or about parts coming loose, are answered by a lookup before the problems
(decision 721). The lookups read the words as typed, so decision 740's mending did not reach them: "sprak
blinking red" offered no status-light lookup, "roboiro status light orange" offered it without its device,
and "screws came losoe" did not offer Build quality. Their own words (colors, blinks, devices, loose) were
not among the words a slip could be mended to either: "magneta" was read as magnets and "staus" as stays.

Now the lookups read the mended words, their words are as strong as a problem's own, and of two words as
strong the likelier slip wins: two letters swapped, then a letter dropped or added, then a letter changed."""

import unittest

from slothtune import findproblem as F
from slothtune import server


class Slip(unittest.TestCase):
    def test_the_kinds_of_slip_most_likely_first(self):
        self.assertEqual(F._slip("gryo", "gyro"), 3)            # two neighbors swapped
        self.assertEqual(F._slip("whel", "wheel"), 2)           # a letter dropped
        self.assertEqual(F._slip("wheeel", "wheel"), 2)         # a letter added
        self.assertEqual(F._slip("moter", "motor"), 1)          # a letter changed
        for a, b in (("motor", "motor"), ("meter", "motor"), ("abcd", "badc"), ("mtr", "motor")):
            self.assertEqual(F._slip(a, b), 0, (a, b))
        self.assertTrue(F._one_slip("moter", "motor"))
        self.assertFalse(F._one_slip("meter", "motor"))

    def test_of_two_words_as_strong_the_likelier_slip_wins(self):
        written = F._vocabulary()[0]
        self.assertEqual(written["status"], written["stays"])
        self.assertEqual((F._slip("staus", "status"), F._slip("staus", "stays")), (2, 1))
        self.assertEqual(F.mend("staus"), "status")
        self.assertEqual(F.mend("stauts"), "status")

    def test_the_stronger_word_still_wins_over_the_likelier_slip(self):
        written = F._vocabulary()[0]
        self.assertGreater(written["magenta"], written["magnets"])
        self.assertEqual(F.mend("magneta"), "magenta")
        self.assertEqual(F.mend("tured"), "turned")


class Vocabulary(unittest.TestCase):
    def test_the_lookups_own_words_are_as_strong_as_a_problems(self):
        written = F._vocabulary()[0]
        for word in ("magenta", "yellow", "solid", "blinking", "flashing", "status", "light", "roborio", "blinkin", "loose",
                     "unplugged", "underglow"):
            self.assertEqual(written.get(word), 7, word)

    def test_a_slip_in_one_of_them_is_read(self):
        for typed, meant in (("sprak", "spark"), ("roboiro", "roborio"), ("lihgt", "light"), ("flahsing", "flashing"),
                             ("yelow", "yellow"), ("soild", "solid"), ("losoe", "loose"), ("faling", "falling")):
            self.assertEqual(F.mend(typed), meant, typed)


class Lookups(unittest.TestCase):
    def test_a_status_light_typed_with_a_slip(self):
        for typed, device in (("sprak blinking red", "SPARK MAX"), ("spark blnking red", "SPARK MAX"),
                              ("roboiro status light orange", "roboRIO"), ("roborio staus light orange", "roboRIO"),
                              ("radio lihgt is blue", "VH-109 radio"), ("pdh light flahsing", "REV PDH"),
                              ("spark max led magneta", "SPARK MAX"), ("flex blinking yelow", "SPARK Flex"),
                              ("stauts light soild red", "")):
            self.assertEqual(F.lookups(typed), [{"view": "lights", "device": device}], typed)

    def test_parts_coming_loose_typed_with_a_slip(self):
        for typed in ("screws came losoe", "parts keep comign loose", "bolts keep faling off"):
            self.assertEqual(F.lookups(typed), [{"view": "quality"}], typed)

    def test_typed_right_they_are_what_they_were(self):
        self.assertEqual(F.lookups("spark blinking red"), [{"view": "lights", "device": "SPARK MAX"}])
        self.assertEqual(F.lookups("rsl"), [{"view": "lights", "device": "RSL"}])
        self.assertEqual(F.lookups("bolts fell off"), [{"view": "quality"}])
        self.assertEqual(F.lookups("underglow pattern is red"), [])        # the robot's own LED strips: a problem
        self.assertEqual(F.lookups("arm falls"), [])
        self.assertEqual(F.lookups("arm stays down"), [])

    def test_the_server_says_what_it_read_and_offers_the_lookup(self):
        r = server.api_symptoms_find({"q": "sprak blinking red"})
        self.assertEqual(r["views"], [{"view": "lights", "device": "SPARK MAX"}])
        self.assertEqual(r["read"], [["sprak", "spark"]])


if __name__ == "__main__":
    unittest.main()
