"""Decision 497: controllers that didn't answer as the code set them up, with the PDH off the bus too.

In one saved session the robot code never finished starting, for 260 s, because four controllers didn't
answer as it set them up. The finding listed what that can be: no power, a loose CAN plug, an ID that
isn't the one the code names, a busy bus. In the same session the PDH's readings never changed (decision
493): the PDH was off the bus before the session began. The PDH has power whenever the roboRIO does, so
the bus itself is broken somewhere, and the likeliest place for those controllers is past the break with
the PDH. Both findings now say so, and to look for that break before the controllers' power or IDs.

Only when the PDH was already off as the session began: one that went off later may have gone after the
code had started.

The logs here are made up, record by record, in the real format.
"""

import unittest

from slothtune import dslog as D
from slothtune.tests.test_ds_told_476 import TIMED_OUT
from slothtune.tests.test_pdh_gone_493 import DRIVING, log_of, moving, recs

CONFIG = [(t, TIMED_OUT) for t in (5, 9, 13, 17, 21, 25)]
SAYS = (" The PDH was off the CAN bus {} too (its own line here), and it has power whenever the roboRIO does: there is a "
        "break in the CAN wiring, and these controllers are most likely past it with the PDH. Look for that break before "
        "their power or their IDs.")
ALL, BEGAN = SAYS.format("all through this session"), SAYS.format("as this session began")


def checks(log, events=()):
    return {c["id"]: c for c in D.checks(D.summary(log, list(events), "2026_12_07 17_30_56 Mon", tests=[]))}


class SetupBreak(unittest.TestCase):
    def test_the_code_never_started_and_the_pdh_was_off_all_along(self):
        c = checks(log_of(recs(60, DRIVING, mode=None)), CONFIG)
        self.assertEqual(c["dslog-pdh-gone"]["title"], "The PDH was off the CAN bus all session")
        for cid in ("dslog-spark-config", "dslog-no-code"):
            self.assertTrue(c[cid]["why"].endswith(ALL), (cid, c[cid]["why"]))

    def test_the_code_started_all_the_same(self):
        c = checks(log_of(recs(20, DRIVING, mode=None), recs(40, DRIVING, start=1000)), CONFIG)
        self.assertTrue(c["dslog-spark-config"]["why"].endswith(ALL))
        self.assertNotIn("dslog-no-code", c)

    def test_the_pdh_came_back_later(self):
        c = checks(log_of(recs(20, DRIVING), recs(40, moving, start=1000)), CONFIG)
        self.assertEqual(c["dslog-pdh-gone"]["title"], "The PDH was off the CAN bus as the session began")
        self.assertTrue(c["dslog-spark-config"]["why"].endswith(BEGAN))

    def test_a_pdh_on_the_bus_says_nothing(self):
        c = checks(log_of(recs(60, moving)), CONFIG)
        self.assertNotIn("The PDH was off the CAN bus", c["dslog-spark-config"]["why"])

    def test_a_pdh_that_went_off_later_says_nothing_of_the_start(self):
        c = checks(log_of(recs(10, moving), recs(50, DRIVING, start=500)), CONFIG)
        self.assertIn("dslog-pdh-gone", c)
        self.assertNotIn("The PDH was off the CAN bus", c["dslog-spark-config"]["why"])

    def test_code_that_never_started_for_another_reason(self):
        """No controller was said not to answer: the PDH being off is its own finding, not the reason."""
        c = checks(log_of(recs(60, DRIVING, mode=None)))
        self.assertIn("dslog-pdh-gone", c)
        self.assertNotIn("The PDH was off the CAN bus", c["dslog-no-code"]["why"])


if __name__ == "__main__":
    unittest.main()
