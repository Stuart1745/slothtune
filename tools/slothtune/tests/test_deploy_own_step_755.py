"""Decision 755: the deploy is a step of its own.

A fix that changes the code or a file says to deploy (decision 744), but nineteen said it at the end of
another step: "Fix that, and deploy", "Save it, and deploy the code". A student who does the first half and
presses "I did the fix" tests the old code, and is told the fix did not work. The deploy is its own numbered
step in each. Three fixes are a list of branches, each holding its whole remedy; they are named here."""

import re
import unittest

from slothtune import diagnose as D

# A list of branches ("If it counts down, ...", "Robot Code green and ...:"): the deploy stays in its branch.
BRANCHES = {("pod_wrong_direction", "Steering test moves that module"), ("drive_encoder", "Each wheel counts up, alone"),
            ("wont_deploy", "New code is what runs")}
ONLY_A_DEPLOY = re.compile(r"^If [^,]*, (?:re)?deploy\b", re.I)       # "If files changed since the last deploy, deploy them."
TUCKED = re.compile(r"(?:\band|,|\bthen)\s+(?:re)?deploy\b", re.I)


def tucked(step):
    """Whether a step does something and then deploys, behind "and", a comma or "then"."""
    bare = re.sub(r"\([^()]*\)", "", step)
    return bool(TUCKED.search(bare)) and not ONLY_A_DEPLOY.match(bare)


def fix(sid, short):
    return D.sentences(D._named(sid, short)["fix"])


class TheDeployIsAStep(unittest.TestCase):
    def test_the_rule_reads_a_step_the_way_a_person_would(self):
        self.assertTrue(tucked("Fix that, and deploy."))
        self.assertTrue(tucked("Read the exception in the RioLog, fix that line, deploy."))
        self.assertFalse(tucked("Redeploy, then repeat the hand check."), "the deploy leads that one: the next test holds it")
        self.assertTrue(tucked("Slow the status frames the code never reads (REVLib's signals settings) and deploy."))
        self.assertFalse(tucked("Deploy the code."))
        self.assertFalse(tucked("If files changed since the last deploy, deploy them."))
        self.assertFalse(tucked("Then restart the robot code from the Driver Station, not by deploying again: the code is already there."))

    def test_no_step_does_something_and_then_deploys(self):
        found = {(s["id"], c["short"]) for s in D.SYMPTOMS for c in s["checks"]
                 if any(tucked(x) for x in D.sentences(c["fix"]))}
        self.assertEqual(found, BRANCHES)

    def test_a_deploy_never_shares_its_step_with_what_comes_after(self):
        # "Redeploy, then repeat the hand check" was two things too.
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                for x in D.sentences(c["fix"]):
                    if re.match(r"(?:then )?(?:re)?deploy\b", x, re.I):
                        self.assertIsNone(re.search(r",\s*(?:then\s+)?\w|\band\b", x.split(":")[0]), (s["id"], c["short"], x))

    def test_the_branches_named_are_branches(self):
        for sid, short in BRANCHES:
            steps = fix(sid, short)
            self.assertTrue(all(re.match(r"(If|Robot Code) ", x) for x in steps), (sid, short, steps))

    def test_no_fix_grew_past_four_steps(self):
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                self.assertLessEqual(len(D.sentences(c["fix"])), 4, (s["id"], c["short"]))


class WhatChanged(unittest.TestCase):
    def test_the_deploy_follows_the_change(self):
        self.assertEqual(fix("cuts_out", "Robot code kept running")[1:], ["Fix that.", "Deploy the code."])
        self.assertEqual(fix("wont_enable", "Code survives Enable"),
                         ["Read the exception in the RioLog.", "Fix that line.", "Deploy the code."])
        self.assertEqual(fix("camera", "Mounted solid, place measured")[-2:], ["Save it.", "Deploy the code."])
        self.assertEqual(fix("pod_wrong_direction", "Steering motor turns x1.00")[-2:], ["Redeploy.", "Then repeat the hand check."])
        self.assertEqual(fix("drives_sideways", "One wheel rolled, one moves")[-2:], ["Redeploy.", "Then roll the wheels again."])
        self.assertEqual(fix("switch_wrong", "Reading holds steady")[1], "Deploy the code.")

    def test_one_of_two_ways_keeps_both_in_a_step_and_then_deploys_if_the_code_changed(self):
        for sid, short, two in (("pod_oscillates", "Setpoints still, sticks centered", "Raise the deadband (0.08-0.1) in the code, or replace the joystick."),
                                ("wont_drive_straight", "Turning stick reads 0", None), ("creeps_when_idle", "Sticks read 0 let go", None),
                                ("leds_dark", "Limelight's LED mode is on", None)):
            steps = fix(sid, short)
            self.assertEqual(len(steps), 2, (sid, short))
            self.assertIn(", or ", steps[0], (sid, short))
            self.assertEqual(steps[1], "Deploy the code if you changed it.", (sid, short))
            if two:
                self.assertEqual(steps[0], two)

    def test_both_ways_of_the_straight_test_change_a_file(self):
        self.assertEqual(fix("gear_ratio", "Straight test within 3%")[-2:],
                         ["Put the real ratio in physicalproperties.json, or apply the measured wheel scale.", "Deploy the code."])

    def test_the_walk_asks_for_the_test_again_so_the_intake_fix_does_not(self):
        self.assertEqual(fix("intake_jams", "Every roller pulls inward")[-1], "Deploy the code.")


if __name__ == "__main__":
    unittest.main()
