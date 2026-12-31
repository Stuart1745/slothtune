"""Decisions 757 and 758: a fix that changes the code in other words says to deploy too.

Decision 744 looked for fixes that write a value. Fourteen changed code or a module's file in other words
("guard that code", a limiter rate lowered a step at a time, a command that never ends, an offset captured
again), so they never said to deploy. Each has the deploy as a step now, and with it the Deploy button (756).
758: the last check of the wall problem says where the drive current limit lives, as 751 did for the rest."""

import re
import unittest
from pathlib import Path

from slothtune import diagnose as D

# The page's rule for a step that is the deploy (trouble.js DEPLOY_STEP, pinned in test_deploy_button_756).
STEP = re.compile(r"^(?:then )?(?:re)?deploy\b|^if [^,]*, (?:.*\band )?(?:re)?deploy\b", re.I)
# Words that mean the fix changes the robot's code or one of its files.
CODE = re.compile(r"in the (?:robot )?code\b|the code allows|inverted\.(?:drive|angle)|SlewRateLimiter|withTimeout|isFinished|"
                  r"(?:Capture|Recapture) (?:that module's|its) offset|that line\b|\.json\b", re.I)
# It names a file only to say what another problem looks at.
POINTS_ON = {("always_robot_centric", "Heading changes turned by hand")}

ADDED = [("wheel_backwards", "Same drive inversion, all four"), ("robot_wrong_direction", "Same drive inversion, all four"),
         ("drive_encoder", "Same drive inversion, all four"), ("sim_ok_robot_wrong", "Hand checks count right"),
         ("wont_drive_straight", "Wheels straight read 0\u00b0"), ("wrong_after_restart", "Offsets still match modules"),
         ("robot_tips", "Stops flat when stowed"), ("robot_tips", "Stays flat changing direction"),
         ("robot_tips", "Stops flat when raised"), ("motor_hot", "No jams, stall time 0"),
         ("mechanism_off", "Absolute encoder's zero is right"), ("mechanism_off", "Clear of the keep-out zones"),
         ("creeps_when_idle", "Every wheel stops let go"), ("hit_wall", "Code keeps running after a hit")]


def fix(sid, short):
    return D._named(sid, short)["fix"]


def deploys(text):
    return any(STEP.search(x) for x in D.sentences(text))


class Rule(unittest.TestCase):
    def test_a_fix_that_changes_the_code_says_to_deploy(self):
        seen = 0
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                if CODE.search(c["fix"]) and (s["id"], c["short"]) not in POINTS_ON and (c.get("action") or {}).get("type") != "deploy":
                    seen += 1
                    self.assertRegex(c["fix"], r"(?i)\b(?:re)?deploy\b", (s["id"], c["short"]))
        self.assertGreaterEqual(seen, 40)

    def test_the_fourteen_have_the_deploy_as_a_step(self):
        self.assertEqual(len(set(ADDED)), 14)
        for sid, short in ADDED:
            self.assertTrue(deploys(fix(sid, short)), (sid, short))
            self.assertLessEqual(len(D.sentences(fix(sid, short))), 4, (sid, short))


class Words(unittest.TestCase):
    def test_a_rate_lowered_a_step_at_a_time_deploys_after_each_step(self):
        for short in ("Stops flat when stowed", "Stays flat changing direction"):
            f = fix("robot_tips", short)
            self.assertIn("a step at a time until the wheels stay down", f)
            self.assertIn("Deploy the code after each step.", f)

    def test_a_mixed_drive_inversion_names_the_value_first(self):
        for sid in ("wheel_backwards", "robot_wrong_direction", "drive_encoder"):
            steps = D.sentences(fix(sid, "Same drive inversion, all four"))
            self.assertEqual(steps[0], "Set inverted.drive in that module's file to match the rest.", sid)
            self.assertRegex(steps[1], r"^(?:Capture|Recapture) its offset", sid)
            self.assertEqual(steps[2], "Deploy the code.", sid)

    def test_a_crash_after_a_hit_is_fixed_in_plain_words(self):
        self.assertEqual(D.sentences(fix("hit_wall", "Code keeps running after a hit")),
                         ["Read the exception's first lines for the file and line.",
                          "Fix that line so the code handles the value the hit gave it.", "Deploy the code."])
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                self.assertNotRegex(c["fix"], r"(?i)\bguard that\b", (s["id"], c["short"]))

    def test_a_command_that_never_ends_is_one_thing_a_step(self):
        steps = D.sentences(fix("creeps_when_idle", "Every wheel stops let go"))
        self.assertEqual(len(steps), 4)
        self.assertEqual(steps[1:3], ["Fix the one that is wrong.", "Deploy the code."])
        self.assertTrue(steps[3].startswith("If no command is still running, see "))
        self.assertNotIn(";", fix("creeps_when_idle", "Every wheel stops let go"))


class StillFits(unittest.TestCase):
    """The full walk by finger found the one page the second step made too tall: the Fix page that also holds
    the tool's finding and its table of settings to flip. Such a card folds one level more (test_fold_729)."""

    def test_the_line_over_the_steps_can_fold_and_the_steps_cannot(self):
        web = Path(__file__).resolve().parents[1] / "web"
        js = (web / "trouble.js").read_text(encoding="utf-8")
        css = (web / "style.css").read_text(encoding="utf-8")
        self.assertIn('`<b class="ts-fixhead">How to fix it, one step at a time:</b>${fixHtmlOf(k)}`', js)
        self.assertIn(".ts-node.ts-fold-4 .ts-fixhead { display: none; }", css)
        self.assertNotRegex(css, r"ts-fold-\d [^{]*\.ts-do\b")

    def test_that_page_is_the_hand_checks_fix(self):
        c = D._named("sim_ok_robot_wrong", "Hand checks count right")
        self.assertEqual(D.sentences(c["fix"]), ["Flip the setting the hand check names, for that module only.", "Deploy the code."])


class Decision758(unittest.TestCase):
    def test_the_wall_problems_last_check_says_where_the_limit_lives(self):
        f = fix("hit_wall", "Motors cool against a wall")
        self.assertIn("Check the drive current limit " + D.LIMIT_AT + ": it belongs near the slip current the slip test measures.", f)
        self.assertIn("Lower it if it is higher.", f)
        self.assertTrue(f.endswith("Deploy the code if you changed it."))
        self.assertNotIn("Keep the drive current limit", f)


if __name__ == "__main__":
    unittest.main()
