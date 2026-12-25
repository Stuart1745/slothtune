"""Decisions 430, 431 and 434: the robot's own health, read on the laptop. The controllers that remember
a CAN fault are put in cable order (a run of them to the far end names one cable; anything else names
none), the PDH is the far end's witness, and the roboRIO's rail and link counts become things to look at.
Nothing here guesses a cause the robot didn't report."""

import unittest

from slothtune import contract as C, health as H, offfield as O, wiring as W

CHAIN = ["roboRIO", "FL drive", "FL steer", "FR drive", "FR steer", "Shooter", "PDH"]


def line(name, sticky_faults="", faults="", warnings="", sticky_warnings=""):
    return "|".join([name, faults, sticky_faults, warnings, sticky_warnings])


def told(*hit):
    """Every controller on the chain reports; the ones in ``hit`` remember a CAN fault."""
    return H.sticky([line(n, "can" if n in hit else "") for n in CHAIN[1:-1]])


def a_map(confirmed=True):
    return {"buses": [{"name": "roboRIO CAN", "chain": list(CHAIN), "orderConfirmed": confirmed}],
            "pdhPorts": {"FR drive": 3, "Shooter": 7}}


def motors(gone=()):
    return [{"name": n, "present": 0 if n in gone else 1, "dropouts": 0, "resets": 0, "brownouts": 0} for n in CHAIN[1:-1]]


def rio(**more):
    v = dict({"input_v": 12.4, "input_a": 1.0, "browned_out": 0.0, "comms_disables": 0.0, "cpu_c": 40.0,
              "v3_faults": 0.0, "v5_faults": 0.0, "v6_faults": 0.0}, **more)
    return H.rio([v.get(k, 0.0) for k in H.RIO_FIELDS])


def live(sticky=(), pdh=None, rio_=None):
    return {"t": 900.0, "motors": motors(), "can": [0.4, 0, 0, 0, 0, 0], "sticky": list(sticky),
            "health": {"rio": rio_, "pdh": pdh}}


def keys(items):
    return [x["key"] for x in items]


class WhatTheRobotPublishes(unittest.TestCase):
    def test_the_topics_are_the_ones_the_robot_library_writes(self):
        self.assertEqual(C.MOTORS_STICKY, "/SlothTune/Motors/Sticky")
        self.assertEqual((C.HEALTH_RIO, C.HEALTH_PDH), ("/SlothTune/Health/Rio", "/SlothTune/Health/Pdh"))

    def test_a_sticky_line_becomes_named_lists(self):
        got = H.sticky(["Shooter|can,sensor|can|stall|brownout,hasReset", "Intake||||", "|x|||"])
        self.assertEqual(got[0], {"name": "Shooter", "faults": ["can", "sensor"], "sticky_faults": ["can"],
                                  "warnings": ["stall"], "sticky_warnings": ["brownout", "hasReset"]})
        self.assertEqual(got[1]["sticky_faults"], [])
        self.assertEqual(len(got), 2, "a line with no name is not a motor")
        self.assertEqual(H.sticky(None), [])

    def test_the_roborio_numbers_are_named_and_absent_from_older_robot_code(self):
        self.assertIsNone(H.rio(None))
        self.assertIsNone(H.rio([12.0]))
        got = H.rio([12.3, 2.0, 0, 4, 51.0, 3.3, 0.1, 2, 1])
        self.assertEqual((got["comms_disables"], got["v3_faults"], got["cpu_c"]), (4, 2, 51.0))
        self.assertIsNone(got["v6_faults"], "a shorter array leaves the rest unknown, not zero")

    def test_the_pdh_lines_are_read_and_absent_without_a_pdh(self):
        self.assertIsNone(H.pdh([]))
        got = H.pdh(["faults|ch3", "sticky|ch3,canWarning,hasReset", "firmware|25.0.1", "heard|0.02"])
        self.assertEqual(got, {"faults": ["ch3"], "sticky": ["ch3", "canWarning", "hasReset"], "firmware": "25.0.1", "heard": 0.02})
        self.assertIsNone(H.pdh(["faults|", "sticky|"])["heard"], "unknown unless the robot's CAN listener is on")

    def test_a_tripped_port_names_what_it_feeds(self):
        self.assertEqual(H.pdh_words(["ch3", "ch9", "canBusOff"], {"FR drive": 3}),
                         ["port 3's breaker tripped (FR drive)", "port 9's breaker tripped",
                          "it saw so many CAN errors that it stopped talking (bus-off)"])


class WhichCable(unittest.TestCase):
    def test_a_run_to_the_far_end_names_the_cable_before_its_first(self):
        got = H.can_latched(told("FR drive", "FR steer", "Shooter"), [CHAIN])
        self.assertEqual(got, [{"bus": 0, "names": ["FR drive", "FR steer", "Shooter"], "told": 5,
                                "from": "FR drive", "before": "FL steer"}])

    def test_the_last_controller_alone_is_a_run_of_one(self):
        got = H.can_latched(told("Shooter"), [CHAIN])[0]
        self.assertEqual((got["from"], got["before"]), ("Shooter", "FR steer"))

    def test_a_gap_in_the_run_names_no_cable(self):
        got = H.can_latched(told("FL steer", "Shooter"), [CHAIN])[0]
        self.assertEqual((got["names"], got["from"], got["before"]), (["FL steer", "Shooter"], None, None))

    def test_every_controller_is_the_whole_bus_not_a_place_on_it(self):
        got = H.can_latched(told(*CHAIN[1:-1]), [CHAIN])[0]
        self.assertIsNone(got["from"])
        self.assertEqual(len(got["names"]), 5)

    def test_nothing_latched_is_nothing_said(self):
        self.assertEqual(H.can_latched(told(), [CHAIN]), [])
        self.assertEqual(H.can_latched([], [CHAIN]), [])

    def test_a_fault_that_is_not_can_does_not_count(self):
        self.assertEqual(H.can_latched(H.sticky([line("Shooter", "sensor,temperature")]), [CHAIN]), [])

    def test_a_controller_on_no_chain_is_listed_without_a_place(self):
        got = H.can_latched(told("Shooter") + H.sticky([line("Climber", "can")]), [CHAIN])
        self.assertEqual(got[-1], {"bus": None, "names": ["Climber"], "told": 1, "from": None, "before": None})

    def test_a_device_that_does_not_report_is_not_counted_as_clean(self):
        # FR steer isn't in the robot's list at all: the run from FR drive is still unbroken among those that report.
        rows = H.sticky([line(n, "can" if n in ("FR drive", "Shooter") else "") for n in CHAIN[1:-1] if n != "FR steer"])
        got = H.can_latched(rows, [CHAIN])[0]
        self.assertEqual((got["from"], got["before"], got["told"]), ("FR drive", "FL steer", 4))


class OffTheField(unittest.TestCase):
    def test_a_run_says_which_cable(self):
        got = O.own_health(live(told("FR drive", "FR steer", "Shooter")), [CHAIN])
        self.assertEqual(keys(got), ["canlatched:0"])
        x = got[0]
        self.assertEqual((x["level"], x["topic"]), ("warn", "can"))
        self.assertEqual(x["title"], "Every controller from FR drive on remembers a CAN fault")
        self.assertIn("between FL steer and FR drive", x["where"])
        self.assertIn("FR drive, FR steer, Shooter (3 of the 5 that report)", x["seen"][0])
        self.assertEqual(x["motors"], ["FR drive", "FR steer", "Shooter"])

    def test_scattered_controllers_are_not_given_a_cable(self):
        x = O.own_health(live(told("FL steer", "Shooter")), [CHAIN])[0]
        self.assertEqual(x["title"], "2 controllers remember a CAN fault")
        self.assertIn("no single cable explains them", x["where"])
        self.assertNotIn("between", x["where"])

    def test_one_in_the_middle_is_its_own_plugs(self):
        x = O.own_health(live(told("FL steer")), [CHAIN])[0]
        self.assertEqual((x["title"], x["where"]), ("FL steer remembers a CAN fault", "Its two CAN plugs, and the cable either side of it."))

    def test_without_a_wiring_map_they_are_listed_and_the_map_is_asked_for(self):
        x = O.own_health(live(told("FL steer", "Shooter")))[0]
        self.assertEqual(x["key"], "canlatched:None")
        self.assertIn("add them", x["where"])

    def test_the_pdh_now_and_remembered_are_told_apart(self):
        got = O.own_health(live(pdh=H.pdh(["faults|ch3", "sticky|ch3,ch7,canWarning,hasReset"])), [CHAIN], {"FR drive": 3, "Shooter": 7})
        self.assertEqual(keys(got), ["pdhnow", "pdhcan", "pdh"])
        now, can, kept = got
        self.assertEqual((now["level"], now["seen"]), ("bad", ["Port 3's breaker tripped (FR drive)."]))
        self.assertEqual(can["seen"], ["It saw errors on the CAN bus."])
        self.assertEqual((can["topic"], can["learn"]), ("can", ["can_termination"]))
        self.assertEqual(kept["seen"], ["Port 7's breaker tripped (Shooter)."],
                         "what it shows right now is not said twice, and a PDH that was switched on has always restarted")
        self.assertIn("clear the PDH's sticky faults", can["do"])

    def test_a_pdh_that_only_restarted_is_not_a_fault(self):
        # The library never clears the PDH's memory, so "it restarted" is there after every power-on.
        self.assertEqual(O.own_health(live(pdh=H.pdh(["faults|", "sticky|hasReset"]))), [])

    def test_a_clean_pdh_and_roborio_say_nothing(self):
        self.assertEqual(O.own_health(live(told(), H.pdh(["faults|", "sticky|", "firmware|25.0.1"]), rio())), [])
        self.assertEqual(O.own_health({}), [])
        self.assertEqual(O.own_health(None), [])

    def test_the_roborio_counts_its_lost_links_and_its_rails(self):
        got = O.own_health(live(rio_=rio(comms_disables=2.0, v5_faults=3.0)))
        self.assertEqual(keys(got), ["comms", "rail:v5"])
        self.assertEqual(got[0]["title"], "The roboRIO stopped hearing the Driver Station twice")
        self.assertEqual((got[0]["symptom"], got[0]["topic"]), ("comms_drops", "radio"))
        self.assertEqual(got[1]["title"], "The roboRIO's 5 V rail faulted 3 times")
        self.assertIn("encoder or sensor cable", got[1]["where"])

    def test_they_join_what_the_robot_counted(self):
        got = O.since_boot(live(told("Shooter"), rio_=rio(v3_faults=1.0)), chains=[CHAIN])
        self.assertEqual(keys(got), ["canlatched:0", "rail:v3"])

    def test_the_report_says_what_was_checked_and_clean(self):
        rep = O.report(live(told(), H.pdh(["faults|", "sticky|"]), rio()), connected=True, chains=[CHAIN])
        for words in ("No controller remembers a CAN fault", "The PDH remembers no fault", "The roboRIO's rails never faulted"):
            self.assertIn(words, rep["clean"])
        self.assertFalse(any("December 2026" in c for c in rep["cant"]))

    def test_older_robot_code_is_named_as_a_blind_spot_not_as_clean(self):
        old = {"t": 900.0, "motors": motors(), "can": [0.4, 0, 0, 0, 0, 0], "sticky": [], "health": {"rio": None, "pdh": None}}
        rep = O.report(old, connected=True, chains=[CHAIN])
        self.assertTrue(any("December 2026" in c for c in rep["cant"]))
        self.assertFalse(any("remembers" in c for c in rep["clean"]))


class TheWiringTab(unittest.TestCase):
    def find(self, snapshot, m=None):
        return W.diagnose(m or a_map(), dict({"motors": motors(), "can": [0.4, 0, 0, 0, 0, 0]}, **snapshot))

    def test_older_robot_code_adds_nothing(self):
        self.assertEqual(self.find({}), W.diagnose(a_map(), {"motors": motors(), "can": [0.4, 0, 0, 0, 0, 0]}))
        self.assertFalse([f for f in self.find({"sticky": told(), "health": {"pdh": H.pdh(["faults|", "sticky|"])}})
                          if "remember" in f["title"] or "PDH" in f["title"]])

    def test_a_run_marks_the_cable_on_a_confirmed_chain(self):
        f = [x for x in self.find({"sticky": told("FR steer", "Shooter")}) if "remembers a CAN fault" in x["title"]]
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["title"], "CAN: every controller from FR steer on remembers a CAN fault, so look between FR drive and FR steer")
        self.assertEqual(f[0]["where"], {"devices": ["FR steer", "Shooter"], "bus_name": "roboRIO CAN", "segment": ["FR drive", "FR steer"]})
        self.assertEqual(f[0]["level"], "warn")

    def test_an_unconfirmed_chain_is_a_guess_and_says_to_check_the_order(self):
        f = [x for x in self.find({"sticky": told("FR steer", "Shooter")}, a_map(False)) if "remembers a CAN fault" in x["title"]][0]
        self.assertNotIn("so look between", f["title"])
        self.assertTrue(f["where"]["guess"])
        self.assertIn("one-plug check", f["why"])

    def test_scattered_controllers_get_no_cable(self):
        f = [x for x in self.find({"sticky": told("FL drive", "Shooter")}) if "remember a CAN fault" in x["title"]][0]
        self.assertEqual(f["title"], "CAN: 2 controllers remember a CAN fault, not in one run")
        self.assertNotIn("segment", f["where"])

    def test_a_controller_that_is_silent_now_keeps_its_own_finding(self):
        snap = {"motors": motors(gone=("Shooter",)), "sticky": told("Shooter")}
        self.assertFalse([x for x in self.find(snap) if "remember" in x["title"]])

    def test_the_far_end_saw_errors(self):
        f = [x for x in self.find({"health": {"pdh": H.pdh(["faults|", "sticky|canBusOff,ch3"])}}) if x["title"].startswith("The PDH, at the far end")]
        self.assertEqual(len(f), 1)
        self.assertIn("stopped talking (bus-off)", f[0]["why"])
        self.assertNotIn("breaker", f[0]["why"], "a tripped breaker is power, not CAN")

    def heard(self, pdh_since=0.004, quiet=()):
        """The robot's CAN listener (decisions 428, 429): every controller and the PDH heard a moment ago."""
        from slothtune import canheard as CH

        ids = {i + 1: n for i, n in enumerate(CHAIN[1:-1])}
        pairs = [x for i in ids for x in (i, 0.004)] + [CH.PDH_KEY + 1, pdh_since]
        return CH.state(pairs, [x for i, n in ids.items() if n in quiet for x in (i, 2, 0.07)], ids)

    def test_a_quiet_pdh_is_the_last_stretch_of_cable(self):
        quiet = [x for x in self.find({"heard": self.heard(pdh_since=4.2)}) if "quiet on the CAN bus right now" in x["title"]]
        self.assertEqual((len(quiet), quiet[0]["level"]), (1, "error"))
        self.assertIn("PDH last heard 4.2 s ago", quiet[0]["why"])
        self.assertEqual(quiet[0]["where"]["segment"], ["Shooter", "PDH"])
        self.assertNotIn("look", quiet[0], "the Wiring tab draws the place; the words are for the off-the-field list")
        self.assertFalse([x for x in self.find({"heard": self.heard()}) if "quiet" in x["title"]])

    def test_a_moment_of_quiet_reaches_the_wiring_tab_and_the_off_the_field_list(self):
        st = self.heard(quiet=("FR steer", "Shooter"))
        f = [x for x in self.find({"heard": st}) if "went quiet for a moment" in x["title"]]
        self.assertEqual(len(f), 1)
        got = O.own_health(dict(live(), heard=st), [CHAIN], wmap=a_map())
        self.assertEqual(keys(got), ["heard:0"])
        self.assertEqual((got[0]["level"], got[0]["topic"]), ("warn", "can"))
        self.assertIn("FR steer 2 times (longest 70 ms)", got[0]["seen"][0])
        self.assertEqual(got[0]["motors"], ["FR steer", "Shooter"])

    def test_the_listener_being_off_is_a_blind_spot_and_being_on_and_quiet_is_clean(self):
        on = O.report(dict(live(told(), rio_=rio()), heard=self.heard()), connected=True, chains=[CHAIN], wmap=a_map())
        self.assertIn("No device went quiet on the CAN bus, even for a moment", on["clean"])
        off = O.report(live(told(), rio_=rio()), connected=True, chains=[CHAIN], wmap=a_map())
        self.assertTrue(any("CAN listener is off" in c for c in off["cant"]))
        self.assertFalse(any("went quiet" in c for c in off["clean"]))
        # The simulator has no devices, so the listener publishes nothing even when it is switched on.
        sim = O.report(dict(live(told(), rio_=rio()), simulated=True), connected=True, chains=[CHAIN], wmap=a_map())
        self.assertTrue(any("the simulator has no CAN bus" in c for c in sim["cant"]))
        self.assertFalse(any("CAN listener is off" in c for c in sim["cant"]))


class TheBitTablesAgree(unittest.TestCase):
    """The PDH's fault words are AdvantageKit's packing. The robot library names the bits (HealthLog.java)
    and the log reader has its own tables; one wrong place would call every power-on a hardware fault."""

    WORDS = {"brownout": "brownout", "canWarning": "CAN warning", "canBusOff": "CAN bus-off", "hasReset": "reset",
             "hardware": "hardware fault", "firmware": "firmware fault"}

    def table(self, name):
        import os
        import re

        path = os.path.join(os.path.dirname(C.__file__), "..", "..", "common", "slothtune", "java", "frc", "lib",
                            "slothtune", "HealthLog.java")
        with open(path, encoding="utf-8") as fh:
            java = fh.read()
        body = re.search(r"String\[\] %s = \{(.*?)\};" % name, java, re.S).group(1)
        return re.findall(r'"(\w+)"', body)

    def test_the_log_reader_and_the_robot_library_name_the_same_bits(self):
        from slothtune import logsummary as L

        now, sticky = self.table("PDH_NOW"), self.table("PDH_STICKY")
        self.assertEqual(now, ["brownout", "canWarning", "hardware"])
        self.assertEqual(sticky[:4], ["brownout", "canWarning", "canBusOff", "hasReset"], "AdvantageKit's order")
        self.assertEqual(L.PDH_FAULT_BITS, {24 + i: self.WORDS[n] for i, n in enumerate(now)})
        self.assertEqual(L.PDH_STICKY_BITS, {24 + i: self.WORDS[n] for i, n in enumerate(sticky)})

    def test_every_name_the_library_can_send_has_words(self):
        for name in self.table("PDH_NOW") + self.table("PDH_STICKY"):
            self.assertIn(name, H.PDH_WORDS)


if __name__ == "__main__":
    unittest.main()
