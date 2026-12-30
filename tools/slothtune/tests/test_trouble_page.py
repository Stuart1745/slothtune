"""Troubleshoot's page behavior (decision 117, from the UX review): back clears the open symptom so
Robot messages refreshes again, focus after an answer goes to the next question and not to its Yes,
"I fixed it, check again" asks the robot again, and Status lights keeps keyboard focus."""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class TroublePageTest(unittest.TestCase):
    def setUp(self):
        self.js = read("trouble.js")

    def test_back_clears_the_open_symptom(self):
        self.assertIn('$("#tr-back", root).onclick = () => { leaveCase(); current = null; cameFrom = null; cameBefore = []; paintList(); };', self.js)

    def test_focus_goes_to_the_question_not_its_yes(self):
        self.assertNotIn('$("[data-yes], [data-redo]", root)', self.js)
        self.assertIn('tabindex="-1"', self.js)
        self.assertIsNone(re.search(r'class="btn small primary" data-yes', self.js), "Yes and No weigh the same")

    def test_check_again_asks_the_robot_again(self):
        self.assertIn("didFix(+b.dataset.redo)", self.js)   # decision 712: the button waits while it checks
        self.assertIn("try { await redoFix(i); } finally {", self.js)   # decision 678: the network check first, when it found the cause
        self.assertIn("if (current && current.id === id) await recheck(i, true);", self.js)   # decision 687: stamped before it
        body = self.js[self.js.index("async function recheck"):]
        self.assertIn('action: "recheck", symptom: current.id', body[:400])   # decision 464: through the case, which keeps it

    def test_status_lights_keeps_focus(self):
        self.assertIn("if (now !== lightsNow) repaintKeepingFocus();", self.js)

    def test_a_held_key_answers_once(self):
        self.assertIn("if (e.repeat ||", self.js)

    def test_status_lights_and_back_keeps_the_answers(self):
        self.assertIn("lightsReturn = current && from === current.id ? { current, answers: answers.slice() } : null;", self.js)
        self.assertIn("answers = r.answers;", self.js)

    def test_a_late_list_never_paints_over_an_open_problem(self):
        self.assertIn("if (!current) paintList();", self.js)

    def test_a_server_error_says_so(self):
        self.assertIn("Couldn't open that problem.", self.js)
        self.assertIn("The network check didn't finish", self.js)

    def test_no_dead_sticky_rule(self):
        self.assertNotIn("position: sticky; top: calc(var(--top-h) + var(--bar-h) + var(--gap)); }", read("style.css"))


if __name__ == "__main__":
    unittest.main()
