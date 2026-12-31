"""Decision 749: a step of a fix does one thing. The page numbers a fix's sentences, and a fix with one
sentence gets no numbers at all: "Give it time to boot; reseat that cable at both ends." read as one step
and was two, and "Seat the cable, check the port, and see that the adapter reports connected." was three."""
import re
import unittest

from slothtune import diagnose as D
from slothtune.tests.test_fix_steps_724 import DO


def led(part):
    """This part of a sentence starts with something to do."""
    w = part.split()
    return bool(w) and w[0].lower() in DO


def bare(sentence):
    """A sentence without what it says in brackets: a list of gear ratios there is no list of steps."""
    return re.sub(r"\([^()]*\)", "", sentence)


def fixes():
    return [(s["id"], c["short"], st) for s in D.SYMPTOMS for c in s["checks"] for st in D.sentences(c["fix"])]


def fix(sid, short):
    return D.sentences(next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)["fix"])


class OneThing(unittest.TestCase):
    def test_no_step_joins_two_things_to_do_with_a_semicolon(self):
        joined = [(sid, short) for sid, short, st in fixes()
                  if len(bare(st).split("; ")) > 1 and all(led(p) for p in bare(st).split("; "))]
        self.assertEqual(joined, [])

    def test_no_step_lists_three_things_to_do(self):
        listed = [(sid, short) for sid, short, st in fixes()
                  if sum(led(p) for p in re.split(r"[,;] (?:and |then )?| and then ", bare(st))) >= 3]
        self.assertEqual(listed, [])

    def test_still_four_steps_at_most(self):
        self.assertEqual(max(len(D.sentences(c["fix"])) for s in D.SYMPTOMS for c in s["checks"]), 4)


class Samples(unittest.TestCase):
    def test_two_things_are_two_steps(self):
        self.assertEqual(fix("no_comms", "Robot answers"),
                         ["Give it half a minute to boot.", "If it still doesn't answer, reseat that cable at both ends."])
        self.assertEqual(fix("robot_slow", "Same voltage to start, all four"), ["Spin it by hand against the others.", "Fix the drag."])
        self.assertEqual(fix("gyro", "Heading steady for a minute"), ["Power on with the robot still.", "Mount the gyro solidly."])
        self.assertEqual(fix("camera", "PhotonVision page opens"), ["Check its power and Ethernet.", "Give it the team's static address."])

    def test_three_things_are_three_steps(self):
        self.assertEqual(fix("leds_dark", "ConnectorX is connected"),
                         ["Seat the cable.", "Check the port the code connects on.", "See that the adapter (docs/LEDS.md) reports connected."])
        self.assertEqual(fix("camera", "Mounted solid, place measured"),
                         ["Fix the mount.", "Measure its position with the tool.", "Save it.", "Deploy the code."])
        self.assertEqual(fix("jerky", "Wheels turn freely by hand"),
                         ["Open that module and find what catches.", "Replace a damaged gear or bearing.",
                          "Tighten the pinion and the wheel's bolts.", "Clear the tread."])
        self.assertEqual(fix("auto_inaccurate", "It followed the path")[:3],
                         ["Measure the feedforward (the Feedforward test in Tune drive train).", "Start each auto on a fresh battery.",
                          "Lower the path's speed and acceleration limits in PathPlanner to what the robot can do."])

    def test_either_or_is_two_steps_that_start_with_if(self):
        self.assertEqual(fix("wheel_backwards", "Speed sign matches the command"),
                         ["On blocks, watch its tire (the check before this one).",
                          "If it rolls backward, flip inverted.drive in its module file.",
                          "If it rolls forward, capture its offset again.", "Deploy the code."])


class WhereItGoes(unittest.TestCase):
    """Four of them changed the code or a file and did not say so (decisions 744 and 747)."""

    def test_measured_locations_go_into_the_module_files(self):
        for sid, short in (("drives_sideways", "Locations in inches"), ("gyro", "Spin test agrees")):
            steps = fix(sid, short)
            self.assertEqual(steps[0], "Measure axle center to axle center, front to back and side to side.", (sid, short))
            self.assertTrue(any("in each module file's location, keeping its sign" in x for x in steps), (sid, short))
            self.assertEqual(steps[-1], "Deploy the code.", (sid, short))
        self.assertIn("Check the gyro type in swervedrive.json.", fix("gyro", "Spin test agrees"))

    def test_slower_status_frames_are_deployed(self):
        for sid in ("jerky", "can_errors"):
            self.assertEqual(fix(sid, "CAN bus under 70%"),
                             ["Slow the status frames the code never reads (REVLib's signals settings).",
                              "Deploy the code.", "Check for a bad CAN joint that makes devices resend."])


if __name__ == "__main__":
    unittest.main()
