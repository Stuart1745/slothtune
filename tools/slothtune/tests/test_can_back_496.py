"""Decision 496: the motor check's "is back on the CAN bus" line: a blink, or gone for good.

The robot library's motor check says when a controller drops off the bus and, since it was written,
when it is heard again. Only the first line was read. So a session's finding could not tell a contact
that opens for half a second (a plug that isn't latched) from a plug that is out: two faults, found in
two ways.

Now each dropped controller carries how many of its drops came back and the longest it took, and the
finding says which it was. The time is from the "dropped" line to the "is back" line: the check calls a
controller gone after half a second of silence, so it was off the bus about that much longer.

In the one saved session with drops, five controllers were said to drop and none was said to be back in
the minute the session went on. The lines here are made up.
"""

import unittest

from slothtune import dslog as D, postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import GONE, found

BACK = "[motors] {n} is back on the CAN bus."
BLINK = ("a contact that opened for a moment and closed again. That is a plug that isn't latched, a wire broken inside "
         "its insulation or a crimp that has lost its grip, and it will do it again.")
NEVER = (" back: gone to the end. A contact that comes and goes would have come back, so look for a plug that is out "
         "or a wire broken through.")


def lines(*said):
    """``(seconds, name)`` for a drop, ``(seconds, name, True)`` for coming back."""
    return [(x[0], (BACK if len(x) > 2 else GONE).format(n=x[1])) for x in said]


def gone(*said):
    return D._told(lines(*said))["can_gone"]


def why(*said):
    return found(lines(*said))["dslog-can-gone"]["why"]


class Reads(unittest.TestCase):
    def test_back_half_a_second_later(self):
        self.assertEqual(gone((10.2, "Intake"), (10.8, "Intake", True)),
                         [{"name": "Intake", "times": 1, "at_s": 10, "backs": 1, "back_s": 0.6}])

    def test_with_no_such_line_it_reads_as_it_did(self):
        self.assertEqual(gone((10.2, "Intake")), [{"name": "Intake", "times": 1, "at_s": 10}])

    def test_each_drop_with_the_first_time_it_was_back_after_it(self):
        got = gone((10.0, "Intake"), (10.4, "Intake", True), (20.0, "Intake"), (21.5, "Intake", True),
                   (30.0, "Intake"), (30.2, "Intake", True))
        self.assertEqual(got, [{"name": "Intake", "times": 3, "at_s": 10, "backs": 3, "back_s": 1.5}])

    def test_back_and_then_gone_for_good(self):
        got = gone((10.0, "Intake"), (10.5, "Intake", True), (20.0, "Intake"))
        self.assertEqual(got, [{"name": "Intake", "times": 2, "at_s": 10, "backs": 1, "back_s": 0.5, "still": True}])

    def test_a_back_line_from_before_this_log_began(self):
        got = gone((5.0, "Intake", True), (10.0, "Intake"))
        self.assertEqual(got, [{"name": "Intake", "times": 1, "at_s": 10, "backs": 0, "still": True}])

    def test_said_to_drop_twice_before_it_was_back(self):
        got = gone((10.0, "Intake"), (12.0, "Intake"), (13.0, "Intake", True))
        self.assertEqual(got, [{"name": "Intake", "times": 2, "at_s": 10, "backs": 1, "back_s": 1.0}])

    def test_each_controller_by_its_own_lines(self):
        got = gone((10.0, "Intake"), (10.0, "arm"), (10.6, "arm", True))
        self.assertEqual(got, [{"name": "Intake", "times": 1, "at_s": 10},
                               {"name": "arm", "times": 1, "at_s": 10, "backs": 1, "back_s": 0.6}])

    def test_a_match_logs_console_keeps_it(self):
        told = D.told_from_console(lines((10.2, "Intake"), (10.8, "Intake", True)))
        self.assertEqual(told["can_gone"][0]["back_s"], 0.6)


class Says(unittest.TestCase):
    def test_a_blink(self):
        self.assertIn(f" It was back on the bus, 0.6 s later: {BLINK}", why((10.2, "Intake"), (10.8, "Intake", True)))

    def test_a_blink_again_and_again(self):
        said = why((10.0, "Intake"), (10.4, "Intake", True), (20.0, "Intake"), (21.5, "Intake", True))
        self.assertIn(f" Each time it was back on the bus, 1.5 s later at the longest: {BLINK}", said)

    def test_several_that_all_came_back(self):
        said = why((10.0, "Intake"), (10.0, "arm"), (10.6, "arm", True), (10.3, "Intake", True))
        self.assertIn(f" They were all back on the bus, 0.6 s later at the longest: {BLINK}", said)
        self.assertNotIn("never said", said)

    def test_gone_for_good(self):
        self.assertIn(" The motor check never said it was" + NEVER, why((10.2, "Intake")))
        self.assertNotIn("back on the bus,", why((10.2, "Intake")))
        self.assertIn(" The motor check never said any of them was" + NEVER, why((10.0, "Intake"), (10.0, "arm")))

    def test_one_came_back_and_one_did_not(self):
        said = why((10.0, "Intake"), (10.0, "arm"), (10.6, "arm", True))
        self.assertIn(f" arm was back on the bus, 0.6 s later: {BLINK} The motor check never said Intake was" + NEVER, said)

    def test_back_and_then_gone_for_good(self):
        said = why((10.0, "Intake"), (10.5, "Intake", True), (20.0, "Intake"))
        self.assertIn(" It came back 1 time, 0.5 s later at the longest, but the motor check never said it was back after "
                      "its last drop: gone to the end. A contact that opened and closed, and then stayed open: a plug "
                      "working its way out, or a wire breaking through.", said)
        self.assertNotIn(NEVER, said)

    def test_each_ones_own_line_says_it_too(self):
        parts = found(lines((10.0, "Intake"), (10.0, "arm"), (10.6, "arm", True), (20.0, "arm"), (21.5, "arm", True)))[
            "dslog-can-gone"]["parts"]
        self.assertEqual(parts, [
            {"sub": "Intake, arm", "count": 1,
             "text": "Sloth Tune's motor check on the robot: Intake dropped off the CAN bus 1 time."},
            {"sub": "Intake, arm", "count": 2, "value": 1.5,
             "text": "Sloth Tune's motor check on the robot: arm dropped off the CAN bus 2 times. Back 1.5 s later at the "
                     "longest."}])


class AfterTheMatch(unittest.TestCase):
    def row(self, *said):
        got = PM.ds_only(9990, 5, [(1000.0, session("a", told=D._told(lines(*said))))])
        return next(x for x in got["issues"] if x["kind"] == "dropout")

    def test_the_row_has_how_long(self):
        row = self.row((10.2, "Intake"), (10.8, "Intake", True))
        self.assertEqual(row["worst"], "longest 0.60 s")
        self.assertTrue(row["evidence"][0]["items"][0]["text"].endswith("1 time. Back 0.6 s later."))

    def test_gone_for_good_has_no_length(self):
        self.assertIsNone(self.row((10.2, "Intake"))["worst"])


if __name__ == "__main__":
    unittest.main()
