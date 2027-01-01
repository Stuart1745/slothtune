"""Decision 744: a fix that changes the robot's code or files says to deploy.

A change to the code, or to a file in the deploy folder, does nothing until the code is deployed: the robot keeps
running what it has. Thirty-seven fixes said so and thirty-three did not ("Flip invertedIMU in swervedrive.json.",
"Negate getLeftY() where it enters the drive command."). A student who made the change and pressed I did the fix
was asked to test a robot that had not changed. Every such fix now has the deploy as a step, or in the step that
makes the change. The rule holds for every fix from here on."""

import re
import unittest

from slothtune import diagnose as D

# A fix that names code, or a file the robot reads at startup.
EDITS = re.compile(r"[a-z][A-Za-z]+\(|in the code|in code|the code's|PathPlanner|\.json|JSON|module file|deadband|Debouncer|"
                   r"NamedCommands|the drive command|RobotContainer|Constants")
DEPLOY = re.compile(r"deploy", re.I)
# These name code or a file and change neither: a pointer to another problem, a firmware install, a cable to look at.
CHANGES_NOTHING = {("always_robot_centric", "Heading changes turned by hand"), ("drive_encoder", "SPARK firmware: the code's year"),
                   ("leds_dark", "Blinkin hears the PWM signal")}


def checks():
    return [(s["id"], c) for s in D.SYMPTOMS for c in s["checks"]]


def named(sid, short):
    return next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)


class Rule(unittest.TestCase):
    def test_a_fix_that_changes_code_or_a_file_says_deploy(self):
        bare = [(sid, c["short"]) for sid, c in checks()
                if EDITS.search(c["fix"]) and not DEPLOY.search(c["fix"]) and (sid, c["short"]) not in CHANGES_NOTHING]
        self.assertEqual(bare, [])

    def test_the_three_that_change_nothing_still_name_no_deploy(self):
        for sid, short in CHANGES_NOTHING:
            c = named(sid, short)
            self.assertRegex(c["fix"], EDITS, (sid, short))
            self.assertNotRegex(c["fix"], DEPLOY, (sid, short))

    def test_how_many_say_it(self):
        self.assertGreaterEqual(sum(1 for _sid, c in checks() if DEPLOY.search(c["fix"])), 70)

    def test_no_fix_grew_past_four_steps(self):
        self.assertLessEqual(max(len(D.sentences(c["fix"])) for _sid, c in checks()), 4)


class Samples(unittest.TestCase):
    def test_a_flip_is_deployed(self):
        for sid, short in (("robot_wrong_direction", "Heading goes up turned by hand"), ("wont_drive_straight", "Heading goes up turned by hand"),
                           ("gyro", "Heading goes up turned by hand")):
            self.assertEqual(named(sid, short)["fix"], "Flip invertedIMU in swervedrive.json (gyroInvert on 2027 code). Deploy the code.")
        self.assertTrue(named("pod_wrong_direction", "Angle counts up turned by hand")["fix"].endswith("give every module the same value. Deploy the code."))
        self.assertEqual(named("robot_wrong_direction", "Wheels count up rolled forward")["fix"],
                         "If another corner counts, see 'Drives sideways when pushed forward'. If a wheel counts down, flip "
                         "inverted.drive in its module file. Deploy the code.")

    def test_a_code_change_is_deployed(self):
        self.assertEqual(named("robot_wrong_direction", "Forward stick negated")["fix"],
                         "Negate getLeftY() where it enters the drive command. Deploy the code.")
        self.assertTrue(named("auto_skips_step", "The log shows the step running")["fix"].endswith("so it can't hang the auto. Deploy the code."))
        self.assertTrue(named("switch_wrong", "Reading holds steady")["fix"].startswith("Debounce it in the code: "))
        self.assertEqual(named("auto_inaccurate", "PathPlanner matches YAGSL")["fix"], "Fix the listed values in the PathPlanner app. Deploy the code.")

    def test_the_deploy_comes_before_the_test_that_needs_it(self):
        steps = D.sentences(named("robot_wrong_direction", "Stick left turns CCW")["fix"])
        self.assertEqual(steps[-2:], ["Deploy the code.", "Run the spin test to confirm."])
        steps = D.sentences(named("drives_sideways", "One module turned, one moves")["fix"])
        self.assertEqual(steps[1], "Deploy the code.")
        self.assertTrue(steps[2].startswith("Then capture the offsets again"), steps[2])
        steps = D.sentences(named("robot_wrong_direction", "Stick forward drives away")["fix"])
        self.assertEqual(steps[2], "Deploy the code.")

    def test_one_of_two_ways_deploys_only_the_code_way(self):
        self.assertEqual(named("creeps_when_idle", "Sticks read 0 let go")["fix"],
                         "Add a deadband of 0.08 to 0.1 on each axis in the code, or swap in a new controller. Deploy the code if you changed it.")
        self.assertIn("in the code (LimelightHelpers setLEDMode), or turn the pipeline's LEDs on",
                      named("leds_dark", "Limelight's LED mode is on")["fix"])


if __name__ == "__main__":
    unittest.main()
