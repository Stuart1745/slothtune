"""Decision 717: the search knows "turn on", a tripped breaker, and that "showing" says nothing.

Forty phrases a student might type were tried against the search. Three kinds missed. "Robot won't turn on"
was read word by word and found the motor that won't turn. "Breaker tripped" found the limit switch. "Camera
not showing on dashboard" found the LEDs first, because their problem "shows" the wrong thing."""

import unittest

from slothtune import findproblem


def first(words):
    return (findproblem.find(words) or [None])[0]


class TurnOn(unittest.TestCase):
    def test_wont_turn_on_is_about_power_not_about_turning(self):
        for words in ("robot won't turn on", "wont power on", "robot won't boot up", "it doesn't start up", "robot turned on but no lights"):
            self.assertEqual(findproblem.find(words)[:2], ["no_comms", "nothing_moves"], words)

    def test_the_two_words_are_read_as_one(self):
        self.assertEqual(findproblem.terms("it won't turn on"), ["poweron"])
        self.assertEqual(findproblem.terms("Switched ON, powering up"), ["poweron"])

    def test_turning_is_still_turning(self):
        self.assertEqual(first("motor won't turn"), "motor_dead")
        self.assertEqual(findproblem.terms("turn one wheel"), ["turn", "one", "wheel"])
        self.assertEqual(findproblem.terms("wheel turns only one way")[:2], ["wheel", "turn"])

    def test_starting_on_a_side_is_not_starting_up(self):
        self.assertNotIn("poweron", findproblem.terms("the auto won't start on red"))
        self.assertEqual(first("the auto won't start on red"), "auto_inaccurate")
        self.assertNotIn("poweron", findproblem.terms("speed up"))

    def test_power_that_is_lost_is_still_the_brownout_problem(self):
        self.assertEqual(first("no power"), "cuts_out")
        self.assertEqual(first("powers up then dies"), "cuts_out")


class Breaker(unittest.TestCase):
    def test_a_tripped_breaker_is_power_not_a_limit_switch(self):
        for words in ("breaker tripped", "main breaker keeps tripping", "blew a fuse"):
            self.assertEqual(first(words), "cuts_out", words)

    def test_a_limit_switch_is_still_found(self):
        self.assertEqual(first("limit switch"), "switch_wrong")
        self.assertEqual(first("beam break stuck"), "switch_wrong")


class Showing(unittest.TestCase):
    def test_showing_says_nothing_about_which_problem(self):
        for word in ("show", "shows", "showing", "shown"):
            self.assertIn(word, findproblem.STOP, word)
        self.assertEqual(findproblem.terms("camera not showing on dashboard"), ["camera", "dashboard"])

    def test_a_camera_that_does_not_show_is_the_camera_problem(self):
        for words in ("camera not showing on dashboard", "dashboard not showing camera", "camera stream not shown"):
            self.assertEqual(first(words), "camera", words)

    def test_the_lights_are_still_found_by_their_own_words(self):
        self.assertEqual(first("the lights are off"), "leds_dark")
        self.assertEqual(first("led strip wrong color"), "leds_dark")


class Lists(unittest.TestCase):
    def test_the_word_lists_name_real_problems(self):
        from slothtune import diagnose
        for sid in findproblem.WORDS:
            self.assertIn(sid, diagnose.BY_ID)

    def test_a_phrase_is_a_pattern_and_the_word_it_becomes(self):
        for find, put in findproblem.PHRASES:
            self.assertTrue(hasattr(find, "sub"))
            # One word; decision 722: it may keep the words matched before it ("arm ... won't move").
            self.assertRegex(put, r"^(?:\\\d)*\s?[a-z]+$")
            self.assertTrue(any(put.split()[-1] in words.split() for words in findproblem.WORDS.values()), put)


if __name__ == "__main__":
    unittest.main()
