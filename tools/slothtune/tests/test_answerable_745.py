"""Decision 745: a check can be answered as it is asked.

Nine checks could not be, or led to the wrong answer when done as written:

- The radio check wanted SYS solid. On a cable into the radio with no access point near, SYS blinks, and that is
  no fault: a tethered team answered No and was sent to set the radio up again.
- "Did the robot think it ended each path where it should?" said what to answer when every path is near only in
  the cause, which shows after a No.
- "Is every silent controller powered?" came before the check that finds which ones are silent.
- "Pushed down by hand, does it stay put?" A disabled mechanism gives when leaned on: what matters is the marks.
- "Does the pose x go UP?" is right on Blue only: on Red, away from the driver is x going down.
- "Is the drive feedforward measured?" said to run the test, which is the fix, not how to tell.
- "Move the RIGHT module" read as the right-hand side.
- The 60-ohm check named no meter setting and no wire.
- The log checks read the newest log without asking for a drive that would put the fault in it."""

import unittest

from slothtune import diagnose as D


def named(sid, short):
    return next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)


class Radio(unittest.TestCase):
    def test_on_a_cable_a_blinking_sys_is_a_yes(self):
        c = named("no_comms", "Radio PWR and SYS solid")
        self.assertEqual(c["ask"], {"q": "Is the robot radio on and linked?", "yes": "PWR solid, SYS solid.",
                                    "aside": "Laptop on a cable into the radio, PWR solid: answer Yes."})
        self.assertIn("which only matters over Wi-Fi", c["how"])


class PathEnds(unittest.TestCase):
    def test_what_to_answer_is_with_the_question(self):
        c = named("auto_inaccurate", "It followed the path")
        self.assertEqual(c["ask"]["q"], "In the newest log, did the robot think it ended each path near its end?")
        self.assertEqual(c["ask"]["yes"], "none marked off its end.")
        self.assertEqual(c["ask"]["aside"], "All near, yet it stood in the wrong place: answer Yes.")
        self.assertNotIn("Answer yes", c["if_no"])
        self.assertTrue(c["if_no"].endswith("wherever the robot is."), c["if_no"])

    def test_near_has_its_numbers_and_the_fix_points_somewhere(self):
        from slothtune import pathends
        c = named("auto_inaccurate", "It followed the path")
        self.assertEqual((pathends.FAR_IN, pathends.FAR_DEG), (6, 5.0))
        self.assertTrue(c["how"].endswith("within 6 in and 5° is near."), c["how"])
        self.assertNotIn("(below)", c["fix"])
        self.assertIn("(the Feedforward test in Tune drive train)", c["fix"])
        self.assertTrue(c["fix"].endswith("Deploy the code."))


class Order(unittest.TestCase):
    def test_power_is_asked_of_every_controller_before_which_are_silent(self):
        checks = D.BY_ID["can_errors"]["checks"]
        self.assertEqual(checks[0]["short"], "Every controller has power")
        self.assertEqual(checks[0]["ask"]["q"], "Is every motor controller powered?")
        self.assertNotIn("silent controller", checks[0]["q"] + checks[0]["how"].split(".")[0])
        self.assertTrue(checks[0]["how"].startswith("Look at every controller's status light."))
        self.assertTrue(checks[1]["q"].startswith("Robot on and disabled: does the robot hear every controller"))


class Asked(unittest.TestCase):
    def test_a_hub_is_what_slips(self):
        c = named("mechanism_sags", "Nothing slips under its weight")
        self.assertEqual(c["q"], "Robot disabled: when you lean on it, does every hub stay lined up with its shaft?")
        self.assertNotIn("stay put", c["q"])
        self.assertTrue(c["how"].endswith("The marks still line up."))

    def test_x_goes_up_on_blue(self):
        c = named("robot_wrong_direction", "Stick forward drives away")
        self.assertTrue(c["how"].startswith("Set the Driver Station to a Blue station (Team Station): on Red, away from you is x going down."))
        self.assertEqual(c["how_do"], [True, True, True])
        c = named("auto_inaccurate", "Odometry runs the right way")
        self.assertEqual(c["ask"], {"q": "On Blue, does odometry go the right way?", "yes": "forward is pose x going up.", "aside": ""})
        self.assertTrue(c["how"].startswith("Set the Driver Station to a Blue station (Team Station)."))

    def test_measured_is_asked_as_something_a_person_knows(self):
        c = named("auto_inaccurate", "Feedforward measured")
        self.assertEqual(c["q"], "Has the Feedforward test been run on the floor, and its result saved?")
        self.assertTrue(c["how"].startswith("Recall the last Feedforward test"), c["how"])
        self.assertEqual(c["fix"], "Run the Feedforward test on the floor and save what it finds.")
        self.assertNotEqual(c["how"], "Run the Feedforward test on the floor.")

    def test_the_module_you_picked(self):
        c = named("pod_wrong_direction", "Steering test moves that module")
        self.assertIn("move the module you picked", c["q"])
        for s in D.SYMPTOMS:
            for k in s["checks"]:
                self.assertNotIn("RIGHT", k["q"] + k["how"] + k["fix"], (s["id"], k["short"]))
        self.assertIn("If it ran away, go back to this problem's two hand checks: its motor and encoder disagree.", c["fix"])
        self.assertNotIn("above", c["fix"])

    def test_straight_reads_zero_within_a_degree(self):
        self.assertIn("read 0° within a degree", named("pod_wrong_direction", "Wheels straight read 0°")["q"])
        self.assertNotIn("close to 0°", named("pod_wrong_direction", "Wheels straight read 0°")["q"])


class Meter(unittest.TestCase):
    def test_the_meter_has_a_setting_and_the_wires_a_color(self):
        for sid in ("can_errors", "nothing_moves"):
            c = named(sid, "CAN reads 60 ohms, robot off")
            steps = D.sentences(c["how"])
            self.assertEqual(steps[0], "Unplug the battery.")
            self.assertTrue(steps[1].startswith("Set the meter to ohms and put one probe on CAN High (yellow), the other on CAN Low (green)"), steps[1])
            self.assertEqual(c["how_do"][:2], [True, True])


class Logs(unittest.TestCase):
    def test_a_log_check_asks_for_the_drive_that_fills_the_log(self):
        hows = [c["how"] for s in D.SYMPTOMS for c in s["checks"] if c["where"] == D.FIELD and "newest Driver Station log" in c["how"]]
        self.assertGreaterEqual(len(hows), 4)
        for how in hows:
            self.assertIn("after a hard drive or a match", how)
        self.assertIn("right after a hard drive", named("cuts_out", "Motors cool, no stalls")["how"])


if __name__ == "__main__":
    unittest.main()
