"""Decision 728: no line of a check hides a second sentence.

The page prints a check's how-to and its fix a sentence to a line, and splits where a full stop is followed by
a capital. Two how-tos had sentences that began with code, in lower case ("whileTrue(...) runs it only while
the button is held."), so the page printed them as one paragraph: the button problem's binding check was a
single line of 42 words under "How to check". Those sentences now begin with a word ("With whileTrue(...) it
runs only while the button is held."), and each prints on a line of its own."""

import re
import unittest

from slothtune import diagnose as D

# A full stop, then a word in lower case: a sentence the page cannot see. Code with its arguments left out
# ("until(...) with the sensor") and an abbreviation are not the end of a sentence.
HIDDEN = re.compile(r"[.!?][\"')]*\s+[a-z]")
NOT_AN_END = re.compile(r"\(\.\.\.\)|\b(e\.g|i\.e|vs)\.")


def lines():
    return [(s["id"], c["short"], key, line) for s in D.SYMPTOMS for c in s["checks"] for key in ("how", "fix")
            for line in D.sentences(c[key])]


class Lines(unittest.TestCase):
    def test_no_line_holds_a_sentence_that_begins_in_lower_case(self):
        bad = [(sid, short, key, line) for sid, short, key, line in lines() if HIDDEN.search(NOT_AN_END.sub("", line))]
        self.assertEqual(bad, [])

    def test_no_how_to_line_is_a_paragraph(self):
        for sid, short, key, line in lines():
            if key == "how":
                self.assertLessEqual(len(line), 200, (sid, short, line))
                self.assertLessEqual(len(line.split()), 40, (sid, short, line))


class Samples(unittest.TestCase):
    def how(self, sid, short):
        return D.sentences(next(c["how"] for c in D.BY_ID[sid]["checks"] if c["short"] == short))

    def test_each_kind_of_binding_is_a_line(self):
        self.assertEqual(self.how("button_wrong", "Button bound as you expect"),
                         ["Find the button's line in the code, most often in Robot or RobotContainer.",
                          "With controller.a().onTrue(...) a command starts once for each press.",
                          "With whileTrue(...) it runs only while the button is held.",
                          "With toggleOnTrue(...) it starts on one press and stops on the next."])

    def test_what_robot_centric_looks_like_is_its_own_line(self):
        got = self.how("always_robot_centric", "Drive command is field-relative")
        self.assertEqual(len(got), 2)
        self.assertEqual(got[1], "With false in drive(...), or speeds handed straight to drive(), it is robot-centric.")

    def test_neither_became_a_numbered_check(self):
        # One thing to do each: find the line, read the command. The rest says what the code means.
        for sid, short in (("button_wrong", "Button bound as you expect"), ("always_robot_centric", "Drive command is field-relative")):
            self.assertNotIn("how_do", next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short))


if __name__ == "__main__":
    unittest.main()
