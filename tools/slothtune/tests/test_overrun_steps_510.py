"""Decision 510: the link check says which part of the robot's loop made it late, from the times WPILib
lists after each late loop. Decision 509: Peashooter doesn't print every tag it sees."""
import unittest

from slothtune import dslog as D
from slothtune.robotrepo import needs_robots
from slothtune.tests.test_our_robot_changes import java

LATE = "Warning at edu.wpi.first.wpilibj.IterativeRobotBase.printLoopOverrunMessage(IterativeRobotBase.java:436): Loop time of 0.02s overrun"


def parts(robot=0.034, smart=0.001, live=0.0, disabled=0.0):
    one = (f"\tdisabledPeriodic(): {disabled:.6f}s\n\tShuffleboard.update(): 0.000100s\n\tLiveWindow.updateValues(): {live:.6f}s\n"
           f"\trobotPeriodic(): {robot:.6f}s\n\tSmartDashboard.updateValues(): {smart:.6f}s\n")
    return one + one   # the Driver Station keeps it twice in one message


def late(n, **how):
    return [(10.0 * i + k, x) for i in range(n) for k, x in ((0.0, LATE), (0.1, parts(**how)))]


class Steps(unittest.TestCase):
    def test_the_part_that_was_slowest_most_often(self):
        st = D._overrun_steps(late(8) + late(2, robot=0.001, smart=0.03))
        self.assertEqual((st["lists"], st["step"], st["count"], st["ms"], st["sched"]), (10, "robotPeriodic()", 8, 34, 0))

    def test_too_few_or_no_one_part_names_nothing(self):
        self.assertIsNone(D._overrun_steps(late(4)))
        self.assertIsNone(D._overrun_steps([]))
        self.assertIsNone(D._overrun_steps([(1.0, None), (2.0, "Loop time of 0.02s overrun")] * 9))
        self.assertIsNone(D._overrun_steps(late(3) + late(3, robot=0, smart=0.03) + late(3, robot=0, smart=0, live=0.03)))

    def test_a_list_of_nothing_but_zeros_is_not_counted(self):
        none = [(t, x.replace("0.000100", "0.000000")) for t, x in late(9, robot=0, smart=0)]
        self.assertIsNone(D._overrun_steps(none))

    def test_the_robots_own_loop_and_a_quiet_scheduler(self):
        w = D.overrun_step_words(D._overrun_steps(late(8)))
        self.assertEqual(w, "WPILib timed the parts of 8 late loops: robotPeriodic() was the slowest in 8, 34 ms typically. The command "
                            "scheduler says so when the commands alone take over 20 ms, and it never did: so 14 ms or more of "
                            "it is what robotPeriodic() runs besides the commands (Sloth Tune's own library is there too). "
                            "Look there, then at the commands.")
        w = D.overrun_step_words(D._overrun_steps(late(8, robot=0.0195)))
        self.assertTrue(w.endswith("it never did. Look at the commands and at what else robotPeriodic() runs."), w)
        w = D.overrun_step_words(D._overrun_steps(late(8) + [(5.0, "\tVision.periodic(): 0.150000s\n\tbuttons.run(): 0.000100s\n")]))
        self.assertIn("and it did 1 time: so 14 ms or more", w)

    def test_a_scheduler_that_ran_long_is_named(self):
        w = D.overrun_step_words(D._overrun_steps(late(8) + [(10.0 * i, "\tVision.periodic(): 0.031000s\n\tbuttons.run(): 0.000100s\n")
                                                          for i in range(6)]))
        self.assertIn("The command scheduler ran long too, most often in Vision.periodic() (31 ms): look there first.", w)
        self.assertNotIn("besides", w)

    def test_the_other_parts_have_their_own_advice(self):
        for how, words in (({"robot": 0.001, "smart": 0.03}, "sending the dashboard its data"),
                           ({"robot": 0.001, "live": 0.03}, "LiveWindow.disableAllTelemetry()"),
                           ({"robot": 0.001, "disabled": 0.03}, "Look at what the robot code does in disabledPeriodic().")):
            self.assertIn(words, D.overrun_step_words(D._overrun_steps(late(6, **how))))
        self.assertEqual(D.overrun_step_words(None), "")


class TheFinding(unittest.TestCase):
    def why(self, steps):
        s = {"overruns": 40, "heard_s": 300.0, "overrun_steps": steps}
        return next(c["why"] for c in D.checks(dict(self.base(), **s)) if c["id"] == "dslog-overrun")

    def base(self):
        from slothtune.tests.test_ds_only_459 import session
        return session("a")

    def test_it_says_the_part_in_place_of_the_usual_list(self):
        self.assertIn("robotPeriodic() was the slowest in 8", self.why(D._overrun_steps(late(8))))
        self.assertNotIn("a print or log line every loop", self.why(D._overrun_steps(late(8))))
        self.assertIn("a print or log line every loop", self.why(None))


@needs_robots
class Peashooter(unittest.TestCase):
    def test_509_no_line_for_every_tag(self):
        for robot in ("Peashooter", "Black team"):
            self.assertNotIn("println(target.fiducialId)", java(robot, "Subsystems/Vision.java"))


if __name__ == "__main__":
    unittest.main()
