"""Decision 426: the one-plug check. Every alert that names a CAN cable trusts the map's chain order.
With one plug pulled, everything past it goes silent and everything before it is still heard, so the
robot itself can say whether the map is right about that plug, and what is wrong when it isn't."""

import os
import unittest
from unittest import mock

from slothtune import server, setup, wiring as W

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAIN = ["roboRIO", "FL drive", "FL steer", "FR drive", "FR steer", "Shooter", "PDH"]


def bus(chain=CHAIN, confirmed=False, name="roboRIO CAN"):
    return {"name": name, "chain": list(chain), "orderConfirmed": confirmed}


def rows(silent=(), missing=()):
    """The robot's rows with ``silent`` not answering; ``missing`` are devices it doesn't report at all."""
    return {n: {"name": n, "present": 0 if n in silent else 1} for n in CHAIN[1:-1] if n not in missing}


class WhichPlugs(unittest.TestCase):
    def test_every_reported_device_is_a_plug_in_cable_order(self):
        spots = W.plug_spots(bus(), rows())
        self.assertEqual([s["first"] for s in spots], CHAIN[1:-1])
        self.assertEqual([s["before"] for s in spots], CHAIN[0:-2])
        self.assertEqual([s["past"] for s in spots], [5, 4, 3, 2, 1])

    def test_a_device_the_robot_does_not_report_is_not_a_plug_to_pull(self):
        spots = W.plug_spots(bus(), rows(missing=["FR drive"]))
        self.assertNotIn("FR drive", [s["first"] for s in spots])
        self.assertEqual(next(s for s in spots if s["first"] == "FL steer")["past"], 3)
        self.assertEqual(W.plug_spots(bus(), {}), [])


class WhatOnePlugProves(unittest.TestCase):
    def test_the_devices_past_the_plug_silent_and_only_they_agrees(self):
        r = W.plug_check(bus(), "FR drive", rows(silent=["FR drive", "FR steer", "Shooter"]))
        self.assertEqual((r["verdict"], r["before"]), ("agrees", "FL steer"))
        self.assertIn("3 past it went silent, 2 before it are still heard", r["title"])
        self.assertIn("not the order within a side", r["text"])
        self.assertNotIn("reorder", r)

    def test_nothing_silent_says_the_plug_is_still_in(self):
        r = W.plug_check(bus(), "FR drive", rows())
        self.assertEqual(r["verdict"], "none")
        self.assertIn("the cable coming from FL steer", r["text"])

    def test_a_device_still_heard_that_the_map_puts_past_the_plug_is_named(self):
        r = W.plug_check(bus(), "FR drive", rows(silent=["FR drive", "Shooter"]))
        self.assertEqual((r["verdict"], r["wrong_heard"], r["wrong_silent"]), ("differs", ["FR steer"], []))
        self.assertIn("FR steer is still heard, but the map puts it past it", r["text"])
        # The order the cut needs: the silent ones after everything still heard, the PDH still last.
        self.assertEqual(r["reorder"], {"bus": "roboRIO CAN",
                                        "chain": ["roboRIO", "FL drive", "FL steer", "FR steer", "FR drive", "Shooter", "PDH"]})

    def test_a_device_silent_that_the_map_puts_before_the_plug_is_named(self):
        r = W.plug_check(bus(), "FR drive", rows(silent=["FL drive", "FR drive", "FR steer", "Shooter"]))
        self.assertEqual((r["verdict"], r["wrong_silent"], r["wrong_heard"]), ("differs", ["FL drive"], []))
        self.assertIn("FL drive went silent, but the map puts it before this plug", r["text"])
        self.assertEqual(r["reorder"]["chain"], ["roboRIO", "FL steer", "FL drive", "FR drive", "FR steer", "Shooter", "PDH"])

    def test_what_the_robot_does_not_report_is_said_and_not_judged(self):
        r = W.plug_check(bus(), "FR steer", rows(silent=["FR steer", "Shooter"], missing=["FR drive"]))
        self.assertEqual(r["verdict"], "agrees")
        self.assertIn("FR drive", r["untold"])
        self.assertEqual(r["untold"], ["FR drive"])         # the PDH is the far end: not a device to place
        self.assertIn("The robot doesn't report FR drive, so", r["text"])

    def test_no_rows_and_a_device_not_on_the_bus_cannot_be_judged(self):
        self.assertEqual(W.plug_check(bus(), "FR drive", {})["verdict"], "cant")
        self.assertEqual(W.plug_check(bus(), "Climber", rows())["verdict"], "cant")
        self.assertEqual(W.plug_check(bus(), "roboRIO", rows())["verdict"], "cant")

    def test_with_two_buses_the_words_name_the_bus(self):
        r = W.plug_check(bus(name="Drive train CAN bus"), "FR drive", rows(), many=True)
        self.assertIn("Drive train CAN", r["text"])


class Practice(unittest.TestCase):
    def test_a_made_up_robot_agrees_with_its_own_map(self):
        r = W.plug_check(bus(), "FR drive", W.plug_practice(bus(), "FR drive"))
        self.assertEqual(r["verdict"], "agrees")

    def test_a_hidden_mistake_shows_as_a_device_still_heard(self):
        r = W.plug_check(bus(), "FR drive", W.plug_practice(bus(), "FR drive", wrong=True))
        self.assertEqual((r["verdict"], r["wrong_heard"]), ("differs", ["FR steer"]))


class ThroughTheServer(unittest.TestCase):
    def ask(self, query, live=None, buses=None):
        m = {"buses": buses or [bus()], "pdhPorts": {}}
        snap = {"motors": list((live or {}).values())}
        kinds = {"Gyro": {"kind": "gyro"}}
        with mock.patch.object(server.S, "project", mock.Mock(), create=True), \
                mock.patch.object(server.wiring, "devices_by_name", lambda project, m: kinds), \
                mock.patch.object(server.S, "wiring_map", lambda: m, create=True), \
                mock.patch.object(server, "_wiring_snapshot", lambda: snap):
            return server.api_wiring_plug(query)

    def test_the_plugs_come_from_what_the_robot_reports(self):
        r = self.ask({}, live=rows())
        self.assertTrue(r["ok"])
        self.assertEqual([s["first"] for s in r["spots"]], CHAIN[1:-1])
        self.assertNotIn("check", r)

    def test_a_check_reads_the_robot_as_it_is_now(self):
        r = self.ask({"first": "FR drive"}, live=rows(silent=["FR drive", "FR steer", "Shooter"]))
        self.assertEqual(r["check"]["verdict"], "agrees")

    def test_practice_needs_no_robot_and_can_hide_a_mistake(self):
        self.assertEqual(len(self.ask({"practice": "1"})["spots"]), 5)
        self.assertEqual(self.ask({"practice": "1", "first": "FR drive"})["check"]["verdict"], "agrees")
        self.assertEqual(self.ask({"practice": "wrong", "first": "FR drive"})["check"]["verdict"], "differs")

    def test_practice_has_only_what_a_robot_reports(self):
        chain = ["roboRIO", "FL drive", "Gyro", "FL steer", "PDH"]
        r = self.ask({"practice": "1", "first": "FL steer"}, buses=[bus(chain)])
        self.assertEqual([s["first"] for s in r["spots"]], ["FL drive", "FL steer"])
        self.assertEqual((r["check"]["verdict"], r["check"]["untold"]), ("agrees", ["Gyro"]))

    def test_the_second_bus_is_checked_by_its_name(self):
        two = [bus(), bus(["roboRIO", "Arm", "Wrist"], name="CAN 2")]
        r = self.ask({"bus": "CAN 2", "first": "Wrist"},
                     live={"Arm": {"name": "Arm", "present": 1}, "Wrist": {"name": "Wrist", "present": 0}}, buses=two)
        self.assertEqual((r["bus"], r["check"]["verdict"]), ("CAN 2", "agrees"))

    def test_it_is_served(self):
        self.assertIs(server.GET["/api/wiring/plug"], server.api_wiring_plug)


class OnThePlanAndThePage(unittest.TestCase):
    def job(self, prog):
        plan = setup.wiring({"prog": prog, "wiring_map": {"buses": [bus()], "pdhPorts": {}}})
        return next(j for j in plan["jobs"] if j["id"] == "plug")

    def test_the_wiring_plan_has_the_check_as_optional_until_done(self):
        j = self.job({})
        self.assertEqual((j["status"], j.get("optional"), j["go"]), ("optional", True, {"tab": "wiring", "panel": "w-plug"}))

    def test_the_page_has_its_section_and_asks_the_server(self):
        with open(os.path.join(HERE, "web", "wiring.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('id="w-plug"', js)
        self.assertIn('App.api("/api/wiring/plug?"', js)
        self.assertIn('HowTo.mark("wiring", "wire_plug"', js)
        self.assertIn('HowTo.nextLine("plug")', js)


if __name__ == "__main__":
    unittest.main()
