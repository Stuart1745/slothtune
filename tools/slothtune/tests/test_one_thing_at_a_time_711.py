"""Decision 711: every check asks one thing, and every fix is steps to do.

The walk shows a check as one question with Yes and No under it, and a fix as one numbered step for each
sentence. Five older checks asked two questions at once, so a Yes or a No answered neither cleanly; eight
fixes held a question of their own ("Still nothing? Swap the sensor."), which read as a step that asks
instead of a step to do. They are reworded, and the rule holds for every problem from here on."""

import re
import unittest

from slothtune import diagnose

CHECKS = [(s["id"], c) for s in diagnose.SYMPTOMS for c in s["checks"]]


def asked(q):
    """The question with its asides in brackets taken out: "(No sensor: yes.)" is an answer, not a question."""
    return re.sub(r"\([^)]*\)", "", q).rstrip()


class OneQuestion(unittest.TestCase):
    def test_every_check_asks_exactly_one_question(self):
        wrong = [(sid, c["short"]) for sid, c in CHECKS if asked(c["q"]).count("?") != 1 or not asked(c["q"]).endswith("?")]
        self.assertEqual(wrong, [])

    def test_the_five_that_asked_twice(self):
        by = {(sid, c["short"]): c for sid, c in CHECKS}
        self.assertEqual(by[("drives_sideways", "One wheel rolled, one moves")]["q"],
                         "Rolling one wheel at a time by hand, does only that corner's Speed move in the Live view?")
        self.assertEqual(by[("drives_sideways", "One module turned, one moves")]["q"],
                         "Turning one module at a time by hand, does only that corner's angle change?")
        self.assertEqual(by[("auto_inaccurate", "Paths mirrored for red only")]["q"],
                         "Does the code mirror its paths for red, and only for red?")
        self.assertEqual(by[("auto_inaccurate", "PathPlanner uses robot speeds")]["q"],
                         "Are the speeds PathPlanner reads and sends the robot's own?")
        self.assertTrue(by[("drive_encoder", "Sensor cable or dock seated")]["q"].startswith("Is the motor's sensor connection seated: "))

    def test_how_to_check_asks_no_question_of_its_own(self):
        # One how-to quotes the deploy error, which is itself a question.
        asks = [(sid, c["short"]) for sid, c in CHECKS if "?" in c["how"]]
        self.assertEqual(asks, [("wont_deploy", "Laptop reaches the robot")])
        how = [c["how"] for sid, c in CHECKS if (sid, c["short"]) == asks[0]][0]
        self.assertIn("The error says Are you connected to the robot, and is it on?", how)

    def test_what_the_first_question_said_is_kept_as_the_sign_to_look_for(self):
        by = {(sid, c["short"]): c for sid, c in CHECKS}
        # The sign follows what to do, since every how-to line begins with that (decision 723).
        self.assertTrue(by[("auto_inaccurate", "Paths mirrored for red only")]["how"]
                        .endswith(" The sign of it being wrong: right on blue, wrong on red."))
        self.assertTrue(by[("auto_inaccurate", "PathPlanner uses robot speeds")]["how"]
                        .endswith(" The sign of it being wrong: good while it faces forward, off once it turns."))


class StepsToDo(unittest.TestCase):
    def test_no_fix_asks_a_question(self):
        self.assertEqual([(sid, c["short"]) for sid, c in CHECKS if "?" in c["fix"]], [])

    def test_no_fix_is_more_than_four_steps(self):
        # The Fix page shows one numbered step for each sentence.
        long = [(sid, c["short"]) for sid, c in CHECKS if len(re.findall(r"[.!](?:\s|$)", c["fix"])) > 4]
        self.assertEqual(long, [])

    def test_a_step_that_depends_on_what_you_find_says_if(self):
        self.assertTrue(diagnose.SPARK_SETTINGS_FIX.startswith("If files changed since the last deploy, deploy them. If none did, "))
        self.assertIn("If the same SPARK shows again, check its CAN plugs", diagnose.SPARK_SETTINGS_FIX)
        by = {(sid, c["short"]): c["fix"] for sid, c in CHECKS}
        self.assertIn("If Communications is still red, that is its own problem: open it below.",
                      by[("wont_deploy", "Laptop reaches the robot")])
        self.assertIn("If it is still not listed, try another cable, then another controller.",
                      by[("button_wrong", "Laptop sees the controller")])
        self.assertIn("If it still reads nothing, swap the sensor.", by[("switch_wrong", "Reading changes by hand")])

    def test_every_check_has_all_its_parts(self):
        for sid, c in CHECKS:
            for part in ("q", "how", "if_no", "fix", "short"):
                self.assertTrue(str(c.get(part) or "").strip(), (sid, c.get("short"), part))


if __name__ == "__main__":
    unittest.main()
