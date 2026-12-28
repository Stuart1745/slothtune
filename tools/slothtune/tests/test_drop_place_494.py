"""Decision 494: controllers that dropped together, placed along the CAN cable by the map's chain order.

After the match's "Where to look" for controllers that dropped off the bus named "the CAN plug between X
and the first that dropped", but it took the first by name, not the first along the cable. It said nothing
of controllers past that one which stayed on the bus, nor that the map's order had never been confirmed.
And a robot with only Driver Station sessions on this laptop got no map at all.

Now it reads the chain the way the Wiring tab does: a break in the cable silences everything past it and
nothing before it. Every controller from one point to the far end: the cable before the first of them.
One alone with others past it still heard: its own plugs, or its power. Others past the first that
stayed: either the map's order is wrong or it was not one break; and when the PDH went with them
(decision 493) it was one break, so it is the order that is wrong.

The one real case: five controllers and the PDH in one instant, on a robot with no saved map, so the
order is the default, by CAN ID. Four controllers that order puts among the five stayed on the bus. The
line now says the order can't be right, and which side of the break each device is on.
"""

import os
import unittest

from slothtune import dslog as D, postmatch as PM, wiring as W
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import GONE

HERE = os.path.dirname(os.path.abspath(__file__))
GUESS = " The map's chain order isn't confirmed, so this is a guess until the one-plug check (Wiring tab) proves it."
FOLLOW = ("verything that stayed is before the break and everything that left is past it, so follow the cable from the "
          "roboRIO to the first of the ones that dropped and look at the cable and plugs just before it")
WENT = {"at_s": 22.9, "length_s": 62.7, "to_end": True, "from_start": False, "amps": 80, "times": 1, "can_before": 52,
        "can_after": 25}


def themap(confirmed=True, **more):
    m = {"buses": [{"name": "rio", "chain": ["roboRIO", "A", "B", "C", "D", "E", "PDH"], "orderConfirmed": confirmed}],
         "pdhPorts": {"D": 4, "E": 5}}
    m.update(more)
    return m


def place(names, pdh=None, **how):
    got = W.dropped_together(themap(**how), names, pdh)
    return [(p["kind"], p["before"], p["first"], p["names"], p["stayed"], p["pdh"]) for p in got]


class Placed(unittest.TestCase):
    def test_every_controller_to_the_far_end_is_the_cable_before_the_first(self):
        self.assertEqual(place(["E", "D"]), [("run", "C", "D", ["D", "E"], [], False)])
        self.assertEqual(place(["B", "C", "D", "E", "A"]), [("run", "roboRIO", "A", ["A", "B", "C", "D", "E"], [], False)])

    def test_the_first_is_the_first_along_the_cable_not_by_name(self):
        m = {"buses": [{"name": "rio", "chain": ["roboRIO", "Shooter", "Intake", "Arm", "PDH"], "orderConfirmed": True}]}
        got = W.dropped_together(m, ["Arm", "Intake"])
        self.assertEqual((got[0]["first"], got[0]["before"], got[0]["kind"]), ("Intake", "Shooter", "run"))

    def test_the_last_controller_alone_is_the_cable_into_it(self):
        self.assertEqual(place(["E"]), [("run", "D", "E", ["E"], [], False)])

    def test_one_alone_with_others_past_it_still_heard(self):
        self.assertEqual(place(["B"]), [("one", "A", "B", ["B"], ["C", "D", "E"], False)])

    def test_others_past_the_first_that_stayed(self):
        self.assertEqual(place(["D", "B"]), [("mixed", "A", "B", ["B", "D"], ["C", "E"], False)])

    def test_with_the_pdh_gone_one_alone_was_a_break_too(self):
        self.assertEqual(place(["B"], pdh=True), [("mixed", "A", "B", ["B"], ["C", "D", "E"], True)])
        self.assertEqual(place(["D", "E"], pdh=True), [("run", "C", "D", ["D", "E"], [], True)])

    def test_only_a_controller_can_be_said_to_have_stayed(self):
        """The motor check reports controllers. An encoder or a gyro in the chain says nothing either way."""
        self.assertEqual(place(["B", "D"], canIds={1: "A", 2: "B", 4: "D"}), [("run", "A", "B", ["B", "D"], [], False)])
        self.assertEqual(place(["B", "D"], canIds={1: "A", 2: "B", 4: "D", 5: "E"}),
                         [("mixed", "A", "B", ["B", "D"], ["E"], False)])

    def test_each_bus_by_itself_and_the_pdh_only_on_its_own(self):
        m = {"buses": [{"name": "drive", "chain": ["roboRIO", "A", "B", "PDH"], "orderConfirmed": True},
                       {"name": "top", "chain": ["roboRIO", "C", "D"], "orderConfirmed": False}]}
        got = W.dropped_together(m, ["B", "D"], pdh=True)
        self.assertEqual([(p["bus"]["name"], p["kind"], p["first"], p["pdh"], p["confirmed"]) for p in got],
                         [("drive", "run", "B", True, True), ("top", "run", "D", False, False)])

    def test_nothing_to_place(self):
        self.assertEqual(place(["Nobody"]), [])
        self.assertEqual(W.dropped_together(None, ["A"]), [])
        self.assertEqual(W.dropped_together({}, ["A"], pdh=True), [])
        self.assertEqual(place([]), [])


class Words(unittest.TestCase):
    def look(self, names, pdh=None, **how):
        return [W.dropped_look(p) for p in W.dropped_together(themap(**how), names, pdh)]

    def test_a_run(self):
        self.assertEqual(self.look(["D", "E"]), [
            "The CAN cable between C and D, or the plugs at either end of it. D and E are every controller from there to "
            "the far end of the cable, and a break silences everything past it."])

    def test_a_run_with_the_pdh(self):
        self.assertEqual(self.look(["D", "E"], pdh=True), [
            "The CAN cable between C and D, or the plugs at either end of it. D and E are every controller from there to "
            "the far end of the cable, and a break silences everything past it. The PDH went off the bus with them, and "
            "it has power whenever the roboRIO does: so it is the cable, not their power."])

    def test_the_last_one_and_a_map_nobody_confirmed(self):
        self.assertEqual(self.look(["E"], confirmed=False), [
            "The CAN cable between D and E, or the plugs at either end of it: E is the last controller on the cable."
            + GUESS])

    def test_one_alone(self):
        self.assertEqual(self.look(["B"]), [
            "B's own CAN plugs, or its power. The map has C, D and E past it on the cable, still on the bus, so the cable "
            "through it is whole."])
        self.assertTrue(self.look(["B"], confirmed=False)[0].endswith("is whole." + GUESS))

    def test_others_stayed_and_the_map_is_confirmed(self):
        self.assertEqual(self.look(["B", "D"]), [
            "Not one break in the CAN cable: the map's confirmed chain order has C and E past B, still on the bus, and a "
            "break silences everything past it. Look at what else the ones that dropped share: their power, or the plugs "
            "at each of them."])

    def test_others_stayed_and_the_map_is_a_guess(self):
        self.assertEqual(self.look(["B", "D"], confirmed=False), [
            "The map has C and E past B on the CAN cable, still on the bus. A break silences everything past it, so "
            "either the map's chain order is wrong (it isn't confirmed) or these didn't drop for one reason. If it was "
            f"one break, e{FOLLOW}. If the order is right, look at what else they share: their power."])

    def test_others_stayed_but_the_pdh_went_so_the_order_is_wrong(self):
        start = ("The PDH went off the bus with them, and it has power whenever the roboRIO does: one break in the CAN "
                 "cable took them all. A break silences everything past it, but the map has C and E past B, still on the "
                 "bus. So the map's chain order ")
        self.assertEqual(self.look(["B", "D"], pdh=True, confirmed=False),
                         [start + f"(not confirmed) can't be right. E{FOLLOW}."])
        self.assertEqual(self.look(["B", "D"], pdh=True),
                         [start + f"can't be right, though it is marked confirmed. E{FOLLOW}."])

    def test_several_buses_name_theirs(self):
        m = {"buses": [{"name": "drive", "label": "Drive train", "chain": ["roboRIO", "A", "B", "PDH"], "orderConfirmed": True},
                       {"name": "top", "label": "Top", "chain": ["roboRIO", "C", "D"], "orderConfirmed": True}]}
        got = [W.dropped_look(p, many=True) for p in W.dropped_together(m, ["B", "D"])]
        self.assertTrue(got[0].startswith("The Drive train CAN cable between A and B"), got)
        self.assertTrue(got[1].startswith("The Top CAN cable between C and D"), got)


class TheOrderItNeeds(unittest.TestCase):
    """Decision 507: a drop that proves the map's order wrong gives the order it needs."""

    def test_one_break_with_others_past_it_that_stayed(self):
        for confirmed in (True, False):
            p = W.dropped_together(themap(confirmed=confirmed), ["B", "D"], True)[0]
            self.assertEqual(W.dropped_order(p), {"bus": "rio", "chain": ["roboRIO", "A", "C", "E", "B", "D", "PDH"], "unsure": []})

    def test_a_device_no_log_reports_is_named(self):
        m = themap(canIds={1: "A", 2: "B", 4: "D", 5: "E"})   # C is a gyro, not a controller
        self.assertEqual(W.dropped_order(W.dropped_together(m, ["B", "D"], True)[0])["unsure"], ["C"])

    def test_the_new_order_places_the_same_drop_at_one_cable(self):
        m = themap(confirmed=False)
        m["buses"][0]["chain"] = W.dropped_order(W.dropped_together(m, ["B", "D"], True)[0])["chain"]
        p = W.dropped_together(m, ["B", "D"], True)[0]
        self.assertEqual((p["kind"], p["before"], p["first"]), ("run", "E", "B"))
        self.assertIsNone(W.dropped_order(p))

    def test_nothing_to_fix_without_proof_of_one_break(self):
        for names, pdh in ((["B", "D"], None), (["B", "D"], False), (["D", "E"], True), (["B"], None)):
            for p in W.dropped_together(themap(), names, pdh):
                self.assertIsNone(W.dropped_order(p), (names, pdh))

    def test_only_a_drop_has_one(self):
        self.assertEqual(PM._order_fix("dropout", "D, B", themap(), True)["chain"][-3:], ["B", "D", "PDH"])
        for args in (("reboot", "D, B", themap(), True), ("dropout", None, themap(), True), ("dropout", "D, B", None, True),
                     ("dropout", "D, B", themap(), None)):
            self.assertIsNone(PM._order_fix(*args))


class WhereToLook(unittest.TestCase):
    def test_the_plug_named_is_before_the_first_along_the_cable(self):
        """It was the first by name: "E, D" named the plug between D and E, with the break really before D."""
        got = PM._where("dropout", "E, D", themap())
        self.assertTrue(got[0].startswith("The CAN cable between C and D, or the plugs at either end of it."), got)
        self.assertEqual(got[1:], ["E: its power wires to PDH port 5, at both ends.",
                                   "D: its power wires to PDH port 4, at both ends."])

    def test_with_the_pdh_gone_it_is_not_their_power(self):
        got = PM._where("dropout", "D, E", themap(), pdh=True)
        self.assertEqual(len(got), 1, "no power wires to check")
        self.assertIn("so it is the cable, not their power", got[0])

    def test_with_the_pdh_gone_and_no_map(self):
        line = ("The PDH went off the bus with them, and it has power whenever the roboRIO does: one break in the CAN "
                "cable, not their power. Everything that stayed on the bus is before the break and everything that left "
                "is past it.")
        self.assertEqual(PM._where("dropout", "D, E", None, pdh=True), [line])
        self.assertEqual(PM._where("dropout", "X, Y", themap(), pdh=True), [line], "none of them is in the map")

    def test_no_map_and_nothing_known_says_nothing(self):
        self.assertEqual(PM._where("dropout", "D, E", None), [])

    def test_the_other_kinds_are_as_they_were(self):
        self.assertEqual(PM._where("reboot", "D", themap()), ["D: its power wires to PDH port 4, at both ends."])
        self.assertEqual(PM._where("low_supply", "E", themap(), pdh=True), ["E: its power wires to PDH port 5, at both ends."])
        self.assertEqual(PM._where("guard", "D", themap()), [])
        self.assertEqual(PM._where("brownout", None, themap()), [])


class WentWithThePdh(unittest.TestCase):
    def told(self, *at):
        return D._told([(t, GONE.format(n=n)) for t, n in at])

    def test_the_ones_said_in_the_same_moment(self):
        s = {"pdh_gone": WENT, "told": self.told((23.8, "D"), (23.8, "E"), (50.0, "B"), (5.0, "A"))}
        self.assertEqual(D.pdh_with(s), ["D", "E"])

    def test_none_without_it_or_when_it_was_off_from_the_start(self):
        told = self.told((23.8, "D"))
        self.assertEqual(D.pdh_with({"told": told}), [])
        self.assertEqual(D.pdh_with({"pdh_gone": None, "told": told}), [])
        self.assertEqual(D.pdh_with({"pdh_gone": dict(WENT, at_s=0.0, from_start=True), "told": told}), [])
        self.assertEqual(D.pdh_with({"pdh_gone": WENT}), [])

    def test_a_drop_with_no_time_is_left_out(self):
        s = {"pdh_gone": WENT, "told": {"can_gone": [{"name": "D", "times": 1, "at_s": None}]}}
        self.assertEqual(D.pdh_with(s), [])


class AfterTheMatch(unittest.TestCase):
    def row(self, wiring_map=None, at=23.8, **more):
        told = D._told([(at, GONE.format(n="D")), (at, GONE.format(n="E"))])
        got = PM.ds_only(9990, 5, [(1000.0, session("a", told=told, **more))], wiring_map=wiring_map)
        return next(x for x in got["issues"] if x["kind"] == "dropout")

    def test_a_session_gets_the_map(self):
        row = self.row(themap())
        self.assertEqual(row["title"], "Off the CAN bus: D, E")
        self.assertTrue(row["where"][0].startswith("The CAN cable between C and D"), row["where"])
        self.assertEqual(len(row["where"]), 3, "and their power wires, as before")

    def test_and_says_when_the_pdh_went_with_them(self):
        row = self.row(themap(), pdh_gone=WENT)
        self.assertEqual(len(row["where"]), 1)
        self.assertTrue(row["where"][0].endswith("so it is the cable, not their power."), row["where"])

    def test_with_no_map_it_still_says_which_side_of_the_break(self):
        self.assertEqual(self.row()["where"], [])
        self.assertIn("Everything that stayed on the bus is before the break", self.row(pdh_gone=WENT)["where"][0])

    def test_a_drop_long_after_the_pdh_went_is_its_own_story(self):
        row = self.row(themap(), at=60.0, pdh_gone=WENT)
        self.assertEqual(len(row["where"]), 3)
        self.assertNotIn("PDH went off the bus", row["where"][0])

    def test_the_app_hands_a_session_the_map(self):
        with open(os.path.join(HERE, "..", "server.py"), encoding="utf-8") as fh:
            self.assertIn("PM.ds_only(team, n, wiring_map=_log_map())", fh.read())


if __name__ == "__main__":
    unittest.main()
