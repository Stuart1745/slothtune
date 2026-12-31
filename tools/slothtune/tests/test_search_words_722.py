"""Decision 722: five more things a student types find their problem first.

Forty more phrases were tried against Start here's box. "Arm stuck" found the intake that jams, "the arm
doesn't move" found the arm that shakes, "robot keeps restarting" found the problem for after a restart,
"robot too fast" found the robot that tips, "arm fell" found it too, and "loose wire" found the robot that
drives sideways."""

import unittest

from slothtune import findproblem as F


class Words(unittest.TestCase):
    def first(self, q, want, also=()):
        got = F.find(q)
        self.assertTrue(got, q)
        self.assertEqual(got[0], want, (q, got))
        for sid in also:
            self.assertIn(sid, got, (q, got))

    def test_a_mechanism_that_is_stuck_or_will_not_move(self):
        for q in ("arm stuck", "elevator stuck", "arm doesn't move", "elevator won't move", "the climber is not moving", "wrist won't go"):
            self.first(q, "mechanism_off", also=("motor_dead",))

    def test_the_whole_robot_not_moving_is_still_its_own_problem(self):
        for q in ("robot won't move", "robot not moving", "nothing moves"):
            self.first(q, "nothing_moves")
        self.first("intake stuck", "intake_jams")
        self.first("motor won't move", "motor_dead")

    def test_a_robot_that_keeps_restarting_is_its_power(self):
        for q in ("robot keeps restarting", "roborio keeps rebooting", "it reboots when we drive"):
            self.first(q, "cuts_out")
        self.first("wrong after a restart", "wrong_after_restart")

    def test_code_that_keeps_restarting_is_a_crash(self):
        for q in ("code keeps restarting", "code keeps crashing", "the program crashed", "code crashes"):
            self.first(q, "no_robot_code")

    def test_too_fast_is_hard_to_control(self):
        for q in ("robot too fast", "too sensitive", "the sticks are touchy"):
            self.first(q, "twitchy")
        self.first("robot is slow", "robot_slow")

    def test_fell_is_an_arm_that_sags_and_fell_over_is_the_robot(self):
        self.first("arm fell", "mechanism_sags")
        self.first("arm falls down", "mechanism_sags")
        self.first("robot fell over", "robot_tips")
        for q in ("chain fell off", "wheel fell off", "bumper came off"):
            self.assertNotIn("robot_tips", F.find(q)[:3], q)
            self.assertNotIn("mechanism_sags", F.find(q)[:3], q)

    def test_loose_is_power_can_or_a_noise(self):
        for q in ("loose wire", "wire came loose"):
            self.assertEqual(F.find(q)[:2], ["cuts_out", "can_errors"], q)
        self.first("bolts keep coming loose", "new_noise")
        self.first("chain came off", "new_noise")

    def test_the_phrases_do_not_reach_past_their_words(self):
        self.assertEqual(F.terms("the arm won't move"), ["arm", "mechstuck"])
        self.assertEqual(F.terms("robot won't move"), ["mov"])
        self.assertEqual(F.terms("code keeps restarting"), ["codecrash"])
        self.assertEqual(F.terms("robot keeps restarting"), ["restart"])
        self.assertEqual(F.terms("chain fell off"), ["chain", "cameloos"])
        self.assertEqual(F.terms("robot fell over"), ["tip"])   # decision 739: fell over is tipping, not a part that fell off
        self.assertNotIn("mechstuck", F.terms("arm moves but the elevator is slow"))

    def test_what_was_found_before_is_still_found(self):
        for q, want in (("chain skipping", "new_noise"), ("gearbox grinding", "new_noise"), ("robot wont turn on", "no_comms"), ("breaker tripped", "cuts_out"),
                        ("camera not showing on dashboard", "camera"), ("arm falls", "mechanism_sags"), ("wheel backwards", "wheel_backwards"),
                        ("keeps disconnecting", "comms_drops"), ("battery dies fast", "cuts_out"), ("motor smoking", "motor_hot")):
            self.first(q, want)


if __name__ == "__main__":
    unittest.main()
