"""Decision 495: controllers that dropped while the PDH stayed on the bus.

Decision 493 reads the PDH going off the bus with the controllers: one break in the cable, and not their
power. This is the other half. The Driver Station logs the PDH's channel currents every 20 ms, and with
current flowing no row repeats for long (0.24 s at most in 48 saved sessions). A controller is called
gone after half a second of silence, so a cable open long enough to drop one leaves the PDH's row
standing still at least that long, if the PDH is past the break. Rows that kept changing all through
the seconds around a drop say the roboRIO never stopped hearing the PDH: the cable from the roboRIO to
the PDH was whole. Controllers on that cable did not drop because of it. Their power, then; or they hang
off a branch of their own.

It says nothing when it can't tell: no current flowing, the link down, the PDH gone too, or the drop
too near either end of the log.

Only one saved session has a controller said to drop, and there the PDH went with them. Nothing real
shows this half yet: the logs here are made up, record by record, in the real format.
"""

import unittest

from slothtune import dslog as D, postmatch as PM, wiring as W
from slothtune.tests.test_drop_place_494 import WENT, themap
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import GONE
from slothtune.tests.test_dslog import dslog_bytes, record
from slothtune.tests.test_pdh_gone_493 import DRIVING, log_of, moving, recs

POWER = ("The PDH stayed on the bus while they were gone (its readings kept changing), so the CAN cable from the roboRIO "
         "to the PDH was whole all through it. If these controllers sit on that cable before the PDH, as the map has "
         "them{}, it was not the cable: look at their power, the wires and PDH ports that feed them and anything they "
         "share. If they hang off a branch of their own, look at where the branch joins.")
NO_MAP = ("The PDH stayed on the bus while they were gone (its readings kept changing), so the CAN cable from the roboRIO "
          "to the PDH was whole all through it. If these controllers sit on that cable before the PDH, it was not the "
          "cable: look at their power. If they hang off a branch of their own, look at where the branch joins.")


def said(*at):
    return [(t, GONE.format(n=n)) for t, n in at]


class Reads(unittest.TestCase):
    def test_rows_that_kept_changing_all_through_a_drop(self):
        self.assertEqual(D.pdh_stayed(log_of(recs(30, moving)), said((12.3, "D"), (12.3, "E"))), ["D", "E"])

    def test_in_the_order_they_were_said_and_by_the_first_time(self):
        events = said((12.4, "E"), (12.5, "D"), (20.0, "E"))
        self.assertEqual(D.pdh_stayed(log_of(recs(30, moving)), events), ["E", "D"])

    def test_not_when_the_pdh_went_too(self):
        log = log_of(recs(10, moving), recs(20, DRIVING, start=500))
        self.assertEqual(D.pdh_stayed(log, said((10.9, "D"))), [])

    def test_not_when_its_rows_stood_still_for_half_a_second_near_it(self):
        """A cable that opened for half a second and closed again: the PDH missed it too."""
        log = log_of(recs(10, moving), recs(0.5, DRIVING, start=500), recs(20, moving, start=525))
        self.assertEqual(D.pdh_stayed(log, said((10.6, "D"))), [])

    def test_a_row_that_repeats_for_a_fifth_of_a_second_is_ordinary(self):
        self.assertEqual(D.PDH_STAYED_RUN, 0.4)
        log = log_of(recs(10, moving), recs(0.2, DRIVING, start=500), recs(20, moving, start=510))
        self.assertEqual(D.pdh_stayed(log, said((10.6, "D"))), ["D"])

    def test_nothing_flowing_says_nothing(self):
        log = log_of(recs(30, [0.0] * 24, mode="disabled"))
        self.assertEqual(D.pdh_stayed(log, said((12.3, "D"))), [])

    def test_too_near_either_end_of_the_log(self):
        log = log_of(recs(30, moving))
        self.assertEqual(D.pdh_stayed(log, said((3.0, "D"))), [])
        self.assertEqual(D.pdh_stayed(log, said((27.0, "D"))), [])
        self.assertEqual(D.pdh_stayed(log, said((5.0, "D"), (25.0, "E"))), ["D", "E"])

    def test_a_log_with_no_pdh_rows_or_no_drop(self):
        other = D.read_dslog(dslog_bytes([record("teleop", pd=25) for _ in range(1500)]))
        self.assertEqual(D.pdh_stayed(other, said((12.3, "D"))), [])
        self.assertEqual(D.pdh_stayed(log_of(recs(30, moving)), [(12.3, "Something else"), (13.0, None)]), [])
        self.assertEqual(D.pdh_stayed({}, said((12.3, "D"))), [])


class Checks(unittest.TestCase):
    def gone(self, log, events):
        s = D.summary(log, list(events), "2026_12_07 17_28_25 Mon", tests=[])
        return s, {c["id"]: c for c in D.checks(s)}["dslog-can-gone"]["why"]

    def test_the_summary_has_them_and_the_drop_says_so(self):
        s, why = self.gone(log_of(recs(30, moving)), said((12.3, "D"), (12.3, "E")))
        self.assertEqual(s["pdh_stayed"], ["D", "E"])
        self.assertTrue(why.endswith(
            " The PDH stayed on the bus while D and E were gone: its readings kept changing all through it. So the CAN "
            "cable from the roboRIO to the PDH was whole. If they sit on that cable before the PDH, this was not the "
            "cable: look at their power first. If they hang off a branch, look at where the branch joins."), why)

    def test_one_alone(self):
        _, why = self.gone(log_of(recs(30, moving)), said((12.3, "D")))
        self.assertTrue(why.endswith(
            " The PDH stayed on the bus while D was gone: its readings kept changing all through it. So the CAN cable "
            "from the roboRIO to the PDH was whole. If it sits on that cable before the PDH, this was not the cable: "
            "look at its power first. If it hangs off a branch, look at where the branch joins."), why)

    def test_with_the_pdh_gone_it_is_the_other_sentence(self):
        s, why = self.gone(log_of(recs(10, moving), recs(20, DRIVING, start=500)), said((10.9, "D")))
        self.assertEqual(s["pdh_stayed"], [])
        self.assertNotIn("The PDH stayed on the bus", why)
        self.assertIn("The PDH went off the bus with them", why)

    def test_a_session_that_can_not_tell_says_neither(self):
        _, why = self.gone(log_of(recs(30, [0.0] * 24, mode="disabled")), said((12.3, "D")))
        self.assertNotIn("PDH", why.split("Check its CAN plugs and the cable before it.")[1])


class Placed(unittest.TestCase):
    def place(self, names, **how):
        got = W.dropped_together(themap(**how), names, False)
        return [(p["kind"], p["first"], p["stayed"], p["pdh"], p["pdh_stayed"]) for p in got]

    def test_several_with_the_pdh_past_them_still_heard(self):
        self.assertEqual(self.place(["D", "E"]), [("power", "D", [], False, True)])
        self.assertEqual(self.place(["B", "D"]), [("power", "B", ["C", "E"], False, True)])

    def test_one_alone_is_its_own_plugs_or_power(self):
        self.assertEqual(self.place(["E"]), [("one", "E", [], False, True)])
        self.assertEqual(self.place(["B"]), [("one", "B", ["C", "D", "E"], False, True)])

    def test_only_a_pdh_at_the_far_end_says_it(self):
        m = {"buses": [{"name": "rio", "chain": ["roboRIO", "PDH", "A", "B"], "orderConfirmed": True},
                       {"name": "top", "chain": ["roboRIO", "C", "D"], "orderConfirmed": True}]}
        got = W.dropped_together(m, ["A", "B", "C", "D"], False)
        self.assertEqual([(p["kind"], p["pdh_stayed"]) for p in got], [("run", False), ("run", False)])

    def test_when_nothing_says_it_is_as_before(self):
        got = W.dropped_together(themap(), ["D", "E"])
        self.assertEqual((got[0]["kind"], got[0]["pdh_stayed"]), ("run", False))
        went = W.dropped_together(themap(), ["D", "E"], True)
        self.assertEqual((went[0]["kind"], went[0]["pdh"], went[0]["pdh_stayed"]), ("run", True, False))


class Words(unittest.TestCase):
    def look(self, names, **how):
        return [W.dropped_look(p) for p in W.dropped_together(themap(**how), names, False)]

    def test_several(self):
        self.assertEqual(self.look(["D", "E"]), [POWER.format("")])
        self.assertEqual(self.look(["B", "D"], confirmed=False), [POWER.format(" (not confirmed)")])

    def test_the_last_one_alone(self):
        self.assertEqual(self.look(["E"]), [
            "E's own CAN plugs, or its power. The PDH, past it at the far end of the cable, stayed on the bus, so the "
            "cable through it is whole."])

    def test_one_with_others_past_it_reads_as_before(self):
        self.assertEqual(self.look(["B"]), [
            "B's own CAN plugs, or its power. The map has C, D and E past it on the cable, still on the bus, so the cable "
            "through it is whole."])


class WhereToLook(unittest.TestCase):
    def test_their_power_and_the_ports_to_check(self):
        self.assertEqual(PM._where("dropout", "D, E", themap(), pdh=False), [
            POWER.format(""), "D: its power wires to PDH port 4, at both ends.",
            "E: its power wires to PDH port 5, at both ends."])

    def test_with_no_map(self):
        self.assertEqual(PM._where("dropout", "D, E", None, pdh=False), [NO_MAP])
        self.assertEqual(PM._where("dropout", "X, Y", themap(), pdh=False), [NO_MAP], "none of them is in the map")

    def test_the_other_kinds_are_as_they_were(self):
        self.assertEqual(PM._where("reboot", "D", themap(), pdh=False), ["D: its power wires to PDH port 4, at both ends."])


class AfterTheMatch(unittest.TestCase):
    def told(self, at=23.8):
        return D._told(said((at, "D"), (at, "E")))

    def row(self, *sessions, wiring_map=None):
        rows = [(1000.0 * (len(sessions) - k), s) for k, s in enumerate(sessions)]
        got = PM.ds_only(9990, 5, rows, wiring_map=wiring_map)
        return next(x for x in got["issues"] if x["kind"] == "dropout")

    def test_the_row_says_where(self):
        row = self.row(session("a", told=self.told(), pdh_stayed=["D", "E"]), wiring_map=themap())
        self.assertEqual(row["where"][0], POWER.format(""))
        self.assertEqual(len(row["where"]), 3, "with their power wires")
        self.assertEqual(self.row(session("a", told=self.told(), pdh_stayed=["D", "E"]))["where"], [NO_MAP])

    def test_only_when_it_is_known_of_every_one_of_them(self):
        row = self.row(session("a", told=self.told(), pdh_stayed=["D"]), wiring_map=themap())
        self.assertTrue(row["where"][0].startswith("The CAN cable between C and D"), row["where"])

    def test_a_session_where_the_pdh_went_with_them_outweighs_it(self):
        went = session("b", told=self.told(), pdh_gone=WENT)
        kept = session("a", told=self.told(), pdh_stayed=["D", "E"])
        for order in ((went, kept), (kept, went)):
            row = self.row(*order, wiring_map=themap())
            self.assertEqual(row["counts"], [2, 2])
            self.assertTrue(row["where"][0].endswith("so it is the cable, not their power."), row["where"])


if __name__ == "__main__":
    unittest.main()
