"""Decisions 271-276 (Stuart 12-08): CAN is one cable daisy-chained device to device, so a cut silences
every device past it. One finding names the cut on its own bus (271), says only what is certain while
the chain order is unconfirmed and offers the order a cut needs (272), reads each of a SystemCore's buses
on its own (274), calls devices that keep dropping with bus errors a nicked or half-cut wire (275), and
marks the place on the drawing (276, in wiring.js; these test what it draws from)."""

import math
import unittest

from slothtune import design as D, wiring as W

CHAIN = ["roboRIO", "A", "B", "C", "D", "E", "PDH"]


def a_map(confirmed=True, chain=CHAIN):
    return {"buses": [{"name": "rio", "chain": list(chain), "orderConfirmed": confirmed, "segmentLengthsM": {}}],
            "pdhPorts": {}}


def rows(off=(), drops=None, chain=CHAIN):
    drops = drops or {}
    return [{"name": n, "present": 0 if n in off else 1, "dropouts": drops.get(n, 1 if n in off else 0),
             "resets": 0, "brownouts": 0} for n in chain[1:-1]]


class CutNowTest(unittest.TestCase):
    def test_a_confirmed_chain_names_the_cable_before_the_silent_ones(self):
        F = W.diagnose(a_map(), {"motors": rows(off=("C", "D", "E"))})
        self.assertEqual([f["title"] for f in F], ["CAN cut between B and C: 3 devices past it are silent"])
        w = F[0]["where"]
        self.assertEqual((F[0]["level"], w["segment"], w["cut"], w.get("guess")), ("error", ["B", "C"], True, None))
        self.assertIn("C, D and E went silent together", F[0]["why"])

    def test_an_unconfirmed_chain_says_what_is_certain(self):
        F = W.diagnose(a_map(confirmed=False), {"motors": rows(off=("D", "E"))})
        self.assertEqual([f["title"] for f in F], ["CAN cut: 2 devices past it are silent"])
        self.assertIn("follow the cable from the roboRIO, and the cut is just before the first of them you reach",
                      F[0]["why"])
        self.assertIn("If the map's order is right, that's between C and D", F[0]["why"])
        self.assertTrue(F[0]["where"]["guess"], "drawn as the map's guess, not a fact")
        self.assertNotIn("reorder", F[0]["where"], "the map's order fits this cut")

    def test_a_cut_the_maps_order_cant_explain_offers_the_order_that_fits(self):
        F = W.diagnose(a_map(confirmed=False), {"motors": rows(off=("B", "D"))})
        self.assertEqual([f["title"] for f in F], ["CAN cut: 2 devices past it are silent"])
        f = F[0]
        self.assertIn("The map's order can't be right: it puts C (still heard) after B", f["why"])
        self.assertEqual(f["where"]["reorder"], {"bus": "rio", "chain": ["roboRIO", "A", "C", "E", "B", "D", "PDH"]})
        self.assertNotIn("segment", f["where"], "the map can't place it")
        self.assertIn("Fix the order from this", f["fix"])

    def test_a_confirmed_order_keeps_each_its_own_power(self):
        F = W.diagnose(a_map(), {"motors": rows(off=("B", "D"))})
        self.assertEqual(sorted(f["title"] for f in F), ["B is off the CAN bus on its own", "D is off the CAN bus on its own"])

    def test_silent_at_different_times_is_not_one_cut(self):
        F = W.diagnose(a_map(confirmed=False), {"motors": rows(off=("B", "D"), drops={"B": 1, "D": 2})})
        self.assertFalse(any("cut" in f["title"] for f in F), [f["title"] for f in F])

    def test_one_whole_module_is_still_decision_270(self):
        chain = ["roboRIO", "fr drive", "fr steer", "fl drive", "fl steer", "PDH"]
        F = W.diagnose(a_map(confirmed=False, chain=chain), {"motors": rows(off=("fr drive", "fr steer"), chain=chain)})
        self.assertEqual([f["title"] for f in F], ["The whole fr module is off the CAN bus"])


class NickedWireTest(unittest.TestCase):
    def test_dropping_together_with_bus_errors_is_a_nicked_wire(self):
        F = W.diagnose(a_map(), {"motors": rows(drops={"D": 3, "E": 3}), "can": [0.3, 0, 0, 0, 0, 46]})
        self.assertEqual([f["title"] for f in F],
                         ["Nicked or half-cut CAN wire between C and D: they dropped off together 3 times"])
        self.assertEqual(F[0]["level"], "warn")
        self.assertIn("errors in 46 robot loops", F[0]["why"])
        self.assertTrue(F[0]["where"]["cut"])

    def test_without_errors_it_comes_and_goes(self):
        F = W.diagnose(a_map(), {"motors": rows(drops={"D": 3, "E": 3}), "can": [0.3, 0, 0, 0, 0, 0]})
        self.assertEqual([f["title"] for f in F], ["CAN cable between C and D comes and goes: they dropped off together 3 times"])

    def test_unconfirmed_and_out_of_order_offers_the_order(self):
        F = W.diagnose(a_map(confirmed=False), {"motors": rows(drops={"B": 2, "D": 2}), "can": [0.3, 0, 0, 0, 0, 9]})
        self.assertEqual([f["title"] for f in F], ["Nicked or half-cut CAN wire before 2 devices: they dropped off together 2 times"])
        self.assertEqual(F[0]["where"]["reorder"]["chain"], ["roboRIO", "A", "C", "E", "B", "D", "PDH"])


SC = {"controller": "SystemCore", "pdhPorts": {}, "buses": [
    {"name": "drive", "label": "Drive train", "port": "S0", "orderConfirmed": True, "chain": ["roboRIO", "A", "B", "PDH"]},
    {"name": "intake", "label": "Intake", "port": "S2", "orderConfirmed": True, "chain": ["roboRIO", "C", "D", "E"]}]}


class SystemCoreBusesTest(unittest.TestCase):
    def test_each_bus_is_judged_on_its_own_counters_and_named(self):
        snap = {"motors": rows(off=("D", "E")), "can": [0.3, 0, 0, 7, 0, 5],
                "can_buses": {0: [0.3, 0, 0, 7, 0, 5], 2: [0.2, 0, 0, 0, 0, 0]}}
        F = W.diagnose(SC, snap)
        titles = [f["title"] for f in F]
        self.assertIn("Intake CAN cut between C and D: 2 devices past it are silent", titles)
        self.assertIn("Drive train CAN errors happening now (7 receive, 0 transmit)", titles)
        self.assertFalse(any(t.startswith("Intake CAN errors") for t in titles), "errors on one bus are not the other's")
        errs = next(f for f in F if "errors happening" in f["title"])
        self.assertEqual(errs["where"], {"bus": True, "bus_name": "drive"})

    def test_robot_code_reporting_one_bus_only_reports_the_first(self):
        F = W.diagnose(SC, {"motors": rows(), "can": [0.3, 2, 0, 0, 0]})
        self.assertEqual([f["title"] for f in F], ["The Drive train CAN bus shut itself down 2 times"])

    def test_ports_and_the_robots_numbers(self):
        self.assertEqual([W.bus_port(b, i) for i, b in enumerate(SC["buses"])], [0, 2])
        self.assertEqual(W.bus_port({}, 3), 3, "no port: its place in the map")
        self.assertEqual(W.bus_port({"port": 4}), 4)
        flat = [0, 0.3, 0, 0, 1, 0, 12, 2, math.nan, math.nan, math.nan, math.nan, math.nan, math.nan]
        self.assertEqual(W.can_buses(flat), {0: [0.3, 0, 0, 1, 0, 12]}, "a bus the robot can't read is left out")

    def test_the_map_takes_each_buss_port_from_the_design(self):
        m = {"buses": [{"name": "drive", "chain": ["roboRIO"]}, {"name": "intake", "chain": ["roboRIO"], "port": "S4"}]}
        W._from_design(m, {"controller": "systemcore", "canBuses": [{"name": "drive", "port": "S1"}, {"name": "intake", "port": "S2"}]})
        self.assertEqual((m["controller"], m["buses"][0]["port"], m["buses"][1]["port"]), ("SystemCore", "S1", "S4"))

    def test_the_design_check_wants_one_real_port_each(self):
        def check(*buses):
            return [f["title"] for f in D.check({"version": 1, "robot": "T", "controller": "systemcore",
                                                  "canBuses": list(buses), "motors": [], "sensors": []})]
        t = check({"name": "a", "color": "yellow", "port": "S0"}, {"name": "b", "color": "white", "port": "S0"},
                  {"name": "c", "color": "purple", "port": "S7"}, {"name": "d", "color": "lightblue"})
        self.assertIn("CAN buses a and b are both on port S0", t)
        self.assertIn("CAN bus c: port 'S7' is not a SystemCore CAN port", t)
        self.assertIn("CAN bus d: which SystemCore port?", t)


class PracticeTest(unittest.TestCase):
    def test_the_practice_faults_show_each(self):
        from slothtune import server
        m = a_map(confirmed=False)
        order = W.diagnose(m, server._demo_snapshot(m, "order"))
        self.assertTrue(any(f["where"].get("reorder") for f in order), [f["title"] for f in order])
        nick = W.diagnose(a_map(), server._demo_snapshot(a_map(), "nick"))
        self.assertTrue(any(f["title"].startswith("Nicked or half-cut CAN wire between") for f in nick),
                        [f["title"] for f in nick])
        tail = W.diagnose(a_map(), server._demo_snapshot(a_map(), "tail"))
        self.assertTrue(any(f["title"].startswith("CAN cut between") for f in tail), [f["title"] for f in tail])


if __name__ == "__main__":
    unittest.main()
