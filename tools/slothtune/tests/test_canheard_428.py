"""Decisions 428 and 429: the robot's CAN listener, read on the laptop. Devices that go quiet together
and are every device to the far end name the cable before the first; one alone names its own plugs;
anything else names no cable. A count that went up between two looks is a blink; a device seen for the
first time is not."""

import unittest

from slothtune import canheard as CH

CHAIN = ["roboRIO", "FL drive", "FL steer", "gyro", "FR drive", "FR steer", "Shooter", "PDH"]
IDS = {1: "FL drive", 2: "FL steer", 3: "FR drive", 4: "FR steer", 9: "Shooter"}
TOLD = set(IDS.values()) | {"PDH"}


def wmap(confirmed=True):
    return {"buses": [{"name": "roboRIO CAN", "chain": list(CHAIN), "orderConfirmed": confirmed}]}


def st(since=None, quiet=None, extra=()):
    """Every SPARK and the PDH heard a moment ago unless ``since`` ({name: seconds or None}) says
    otherwise; ``quiet``: {name: (spells, longest)}; ``extra``: CAN IDs the code doesn't have."""
    by = {v: k for k, v in IDS.items()}
    by["PDH"] = CH.PDH_KEY + 1
    heard, counts = [], []
    for name, dev in by.items():
        s = (since or {}).get(name, 0.004)
        heard += [dev, -1 if s is None else s]
        if name in (quiet or {}):
            counts += [dev, quiet[name][0], quiet[name][1]]
    for dev in extra:
        heard += [dev, 0.003]
    return CH.state(heard, counts, IDS)


class TheListIsRead(unittest.TestCase):
    def test_pairs_and_triples_become_one_row_a_device(self):
        got = CH.state([1, 0.004, 9, -1, 801, 0.25], [1, 3, 0.082], {"1": "FL drive", 9: "Shooter"})
        self.assertTrue(got["on"])
        self.assertEqual(got["devices"], [
            {"device": 1, "can_id": 1, "name": "FL drive", "pdh": False, "since": 0.004, "count": 3, "longest": 0.082},
            {"device": 9, "can_id": 9, "name": "Shooter", "pdh": False, "since": None, "count": 0, "longest": 0.0},
            {"device": 801, "can_id": 1, "name": "PDH", "pdh": True, "since": 0.25, "count": 0, "longest": 0.0}])

    def test_no_entries_is_the_listener_switched_off(self):
        self.assertEqual(CH.state([], [], IDS), {"on": False, "devices": []})
        self.assertEqual(CH.state(None), {"on": False, "devices": []})
        self.assertEqual(CH.findings(CH.state(None), wmap()), [])
        self.assertEqual(CH.findings(None, wmap()), [])

    def test_a_spark_the_code_does_not_have_has_no_name(self):
        self.assertIsNone(CH.state([14, 0.003], [], IDS)["devices"][0]["name"])


class WhereItPoints(unittest.TestCase):
    def test_a_run_to_the_far_end_is_the_cable_before_its_first(self):
        p = CH.place({"FR steer", "Shooter", "PDH"}, CHAIN, TOLD)
        self.assertEqual(p, {"kind": "run", "names": ["FR steer", "Shooter", "PDH"], "segment": ["FR drive", "FR steer"]})

    def test_the_cable_is_the_one_into_the_first_even_past_a_device_that_does_not_report(self):
        # The gyro sits between FL steer and FR drive and the listener doesn't hear it: the break is
        # on the gyro's far side as far as anything can tell.
        p = CH.place({"FR drive", "FR steer", "Shooter", "PDH"}, CHAIN, TOLD)
        self.assertEqual(p["segment"], ["gyro", "FR drive"])

    def test_the_pdh_alone_is_the_last_stretch(self):
        self.assertEqual(CH.place({"PDH"}, CHAIN, TOLD), {"kind": "run", "names": ["PDH"], "segment": ["Shooter", "PDH"]})

    def test_everything_at_once_is_the_first_cable(self):
        p = CH.place(TOLD, CHAIN, TOLD)
        self.assertEqual((p["kind"], p["segment"]), ("run", ["roboRIO", "FL drive"]))

    def test_one_in_the_middle_is_its_own_plugs(self):
        p = CH.place({"FL steer"}, CHAIN, TOLD)
        self.assertEqual((p["kind"], p["segment"]), ("one", None))
        self.assertEqual(CH.look(p), "FL steer's own two CAN plugs.")

    def test_a_run_of_controllers_needs_no_blink_from_the_pdh(self):
        # The PDH sends less often than a SPARK, so a short gap may not show on it.
        p = CH.place({"FR steer", "Shooter"}, CHAIN, TOLD)
        self.assertEqual((p["kind"], p["names"], p["segment"]), ("run", ["FR steer", "Shooter"], ["FR drive", "FR steer"]))

    def test_the_last_controller_alone_with_the_pdh_still_heard_is_its_own_plugs(self):
        self.assertEqual(CH.place({"Shooter"}, CHAIN, TOLD)["kind"], "one")
        no_pdh = TOLD - {"PDH"}
        self.assertEqual(CH.place({"Shooter"}, CHAIN, no_pdh)["segment"], ["FR steer", "Shooter"],
                         "with nothing heard past it, the cable into it is as likely")

    def test_the_pdh_and_one_in_the_middle_is_no_single_cable(self):
        self.assertEqual(CH.place({"FL steer", "PDH"}, CHAIN, TOLD)["kind"], "scattered")

    def test_a_gap_in_the_run_is_no_single_cable(self):
        p = CH.place({"FL steer", "Shooter"}, CHAIN, TOLD)
        self.assertEqual((p["kind"], p["segment"]), ("scattered", None))
        self.assertIn("No single cable", CH.look(p))

    def test_nothing_on_this_chain_is_nothing(self):
        self.assertIsNone(CH.place({"Climber"}, CHAIN, TOLD))
        self.assertIsNone(CH.place(set(), CHAIN, TOLD))

    def test_an_unconfirmed_chain_is_called_a_guess(self):
        p = CH.place({"Shooter", "PDH"}, CHAIN, TOLD)
        self.assertNotIn("guess", CH.look(p))
        self.assertIn("a guess until the chain order in the map is confirmed", CH.look(p, confirmed=False))


class TheWiringTab(unittest.TestCase):
    def test_a_quiet_robot_finds_nothing(self):
        self.assertEqual(CH.findings(st(), wmap()), [])

    def test_quiet_right_now_is_told_before_the_controller_is_called_gone(self):
        F = CH.findings(st(since={"Shooter": 0.22, "PDH": None}), wmap())
        self.assertEqual(len(F), 1)
        f = F[0]
        self.assertEqual(f["level"], "error")
        self.assertEqual(f["title"], "CAN: Shooter and PDH quiet on the CAN bus right now, so look between FR steer and Shooter")
        self.assertIn("Shooter last heard 220 ms ago; PDH never heard", f["why"])
        self.assertEqual(f["where"], {"devices": ["Shooter", "PDH"], "bus_name": "roboRIO CAN", "segment": ["FR steer", "Shooter"]})
        self.assertEqual(f["look"], "The CAN cable between FR steer and Shooter, or the plugs at either end of it.")

    def test_what_the_robot_already_calls_gone_is_not_said_twice(self):
        self.assertEqual(CH.findings(st(since={"Shooter": 3.0}), wmap(), silent=["Shooter"]), [])

    def test_a_frame_a_little_late_is_not_quiet(self):
        self.assertEqual(CH.findings(st(since={"Shooter": 0.09}), wmap()), [])

    def test_went_quiet_for_a_moment_names_the_cable_and_the_counts(self):
        F = CH.findings(st(quiet={"FR steer": (3, 0.082), "Shooter": (3, 0.082), "PDH": (2, 0.06)}), wmap())
        self.assertEqual(len(F), 1)
        f = F[0]
        self.assertEqual((f["level"], f["where"]["segment"]), ("warn", ["FR drive", "FR steer"]))
        self.assertIn("FR steer, Shooter and PDH went quiet for a moment, so look between FR drive and FR steer", f["title"])
        self.assertIn("FR steer 3 times (longest 82 ms)", f["why"])
        self.assertIn("every device from FR steer to the far end", f["why"])

    def test_an_unconfirmed_chain_marks_the_cable_as_a_guess(self):
        f = CH.findings(st(quiet={"Shooter": (1, 0.05), "PDH": (1, 0.05)}), wmap(confirmed=False))[0]
        self.assertNotIn("so look between", f["title"])
        self.assertTrue(f["where"]["guess"])
        self.assertIn("a guess until", f["look"])

    def test_scattered_blinks_get_no_cable(self):
        f = CH.findings(st(quiet={"FL drive": (1, 0.05), "Shooter": (2, 0.05)}), wmap())[0]
        self.assertNotIn("segment", f["where"])
        self.assertIn("No single cable", f["look"])

    def test_a_controller_the_code_does_not_have_is_named_by_its_id(self):
        F = CH.findings(st(extra=(14, 0)), wmap())
        self.assertEqual(len(F), 1)
        self.assertEqual(F[0]["title"], "A REV motor controller the code doesn't have is on the CAN bus: CAN ID 0 and 14")
        self.assertIn("a new one is ID 0", F[0]["why"])

    def test_a_device_off_the_map_is_listed_without_a_place(self):
        got = CH.state([1, 0.004, 22, 0.004], [22, 2, 0.07], {**IDS, 22: "Climber"})
        F = CH.findings(got, wmap())
        self.assertEqual((F[0]["title"], F[0]["where"]), ("Climber went quiet for a moment", {"devices": ["Climber"]}))


class TheWiggleTest(unittest.TestCase):
    def test_a_count_that_went_up_is_a_blink_with_its_cable(self):
        before = CH.counts(st())
        self.assertEqual(before["Shooter"], 0)
        got = CH.blinks(before, st(quiet={"Shooter": (1, 0.06), "PDH": (1, 0.04)}), wmap())
        self.assertEqual(len(got), 1)
        b = got[0]
        self.assertEqual((b["kind"], b["names"], b["segment"], b["longest"], b["guess"]),
                         ("run", ["Shooter", "PDH"], ["FR steer", "Shooter"], 0.06, False))
        self.assertEqual(b["text"], "Shooter and PDH went quiet for a moment. The CAN cable between FR steer and Shooter, "
                                    "or the plugs at either end of it.")

    def test_the_same_place_says_the_same_words_each_time(self):
        a = CH.blinks({"Shooter": 0, "PDH": 0}, st(quiet={"Shooter": (1, 0.06), "PDH": (1, 0.04)}), wmap())[0]["text"]
        b = CH.blinks({"Shooter": 1, "PDH": 1}, st(quiet={"Shooter": (2, 0.11), "PDH": (2, 0.09)}), wmap())[0]["text"]
        self.assertEqual(a, b)

    def test_only_what_rose_since_the_last_look_counts(self):
        seen = st(quiet={"FL steer": (4, 0.05), "Shooter": (1, 0.06)})
        got = CH.blinks({"FL steer": 4, "Shooter": 0}, seen, wmap())
        self.assertEqual([b["names"] for b in got], [["Shooter"]])
        self.assertEqual(CH.blinks(CH.counts(seen), seen, wmap()), [])

    def test_the_first_look_and_a_new_device_are_not_blinks(self):
        seen = st(quiet={"Shooter": (2, 0.06)})
        self.assertEqual(CH.blinks(None, seen, wmap()), [])
        self.assertEqual(CH.blinks({"FL drive": 0}, seen, wmap()), [])

    def test_the_listener_going_off_is_not_a_blink(self):
        self.assertEqual(CH.blinks({"Shooter": 0}, CH.state([]), wmap()), [])

    def test_an_unconfirmed_chain_is_marked(self):
        b = CH.blinks({"Shooter": 0, "PDH": 0}, st(quiet={"Shooter": (1, 0.06), "PDH": (1, 0.04)}), wmap(False))[0]
        self.assertTrue(b["guess"])
        self.assertIn("a guess until", b["text"])


if __name__ == "__main__":
    unittest.main()
