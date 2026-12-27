"""Decision 270 (Stuart 12-07): a cable to one swerve module was cut, taking both its controllers (CAN 1
and 2) off the bus. Troubleshooting and the robot's errors say so as one finding about the module and
its cable, not one "check its own power" per controller."""

import unittest

from slothtune import diagnose, monitor, wiring as W

CHAIN = ["roboRIO", "frontright drive", "frontright steer", "frontleft drive", "frontleft steer",
         "backleft drive", "backleft steer", "PDH"]


def a_map(confirmed=True, chain=CHAIN):
    return {"buses": [{"name": "roboRIO CAN", "chain": list(chain), "orderConfirmed": confirmed,
                       "segmentLengthsM": {}}], "pdhPorts": {"frontright drive": 3, "frontright steer": 4}}


def rows(off=(), dropped=None, chain=CHAIN):
    dropped = dropped or {}
    return [{"name": n, "present": 0 if n in off else 1, "dropouts": dropped.get(n, 1 if n in off else 0),
             "resets": 0, "brownouts": 0} for n in chain[1:-1]]


CUT = ("frontright drive", "frontright steer")


class WiringRuleTest(unittest.TestCase):
    def find(self, m=None, **kw):
        return W.diagnose(m or a_map(), {"motors": rows(**kw)})

    def test_a_cut_cable_to_a_module_is_one_finding_about_the_module(self):
        F = self.find(off=CUT)
        self.assertEqual(len(F), 1, [f["title"] for f in F])
        f = F[0]
        self.assertEqual(f["level"], "error")
        self.assertEqual(f["title"], "The whole frontright module is off the CAN bus")
        self.assertIn("frontright drive and frontright steer went silent together", f["why"])
        self.assertIn("the wire bundle running to that corner", f["why"])
        self.assertIn("so it's the power wires or a plug", f["why"])
        self.assertEqual(f["where"]["devices"], list(CUT))
        self.assertEqual(f["where"]["module"], "frontright")
        self.assertEqual(f["where"]["pdh_ports"], [3, 4])
        self.assertIn("Follow the cable run to that module", f["fix"])

    def test_an_unconfirmed_chain_says_it_may_be_the_can_cable_at_the_end(self):
        f = self.find(a_map(confirmed=False), off=CUT)[0]
        self.assertIn("unless this module is last in the chain", f["why"])

    def test_a_module_at_the_end_of_the_chain_is_named_in_the_cable_finding(self):
        F = self.find(off=("backleft drive", "backleft steer"))
        self.assertEqual(len(F), 1, [f["title"] for f in F])
        self.assertEqual(F[0]["title"], "The whole backleft module is off the CAN bus, and it ends the chain")
        self.assertEqual(F[0]["where"]["segment"], ["frontleft steer", "backleft drive"])
        self.assertIn("the CAN cable between frontleft steer and backleft drive", F[0]["why"])

    def test_one_controller_of_a_module_is_still_its_own_power(self):
        F = self.find(off=("frontright drive",))
        self.assertEqual([f["title"] for f in F], ["frontright drive is off the CAN bus on its own"])

    def test_a_silent_neighbor_is_never_called_heard(self):
        # Two off side by side, from different modules: neither is "heard" by the other's finding.
        F = self.find(off=("frontright steer", "frontleft drive"))
        whys = " ".join(f["why"] for f in F)
        self.assertNotIn("(frontleft drive, ", whys)
        self.assertNotIn(", frontleft drive) are still heard", whys)
        self.assertNotIn("(frontright steer", whys)
        self.assertIn("Its neighbors (frontright drive) are still heard", whys)

    def test_a_module_that_dropped_out_together_and_came_back_is_one_warning(self):
        F = self.find(dropped={"frontright drive": 2, "frontright steer": 2})
        self.assertEqual([f["title"] for f in F], ["The whole frontright module has dropped off the CAN bus 2 times"])
        self.assertEqual(F[0]["level"], "warn")
        self.assertIn("Wiggle test", F[0]["fix"])

    def test_different_drop_counts_are_each_their_own(self):
        F = self.find(dropped={"frontright drive": 2, "frontright steer": 1})
        self.assertEqual(sorted(f["title"] for f in F), ["frontright drive has dropped off the CAN bus 2 times",
                                                         "frontright steer has dropped off the CAN bus once"])


class LiveCheckTest(unittest.TestCase):
    def setUp(self):
        self.t = 0.0
        self.mon = monitor.Monitor(clock=lambda: self.t)

    def feed(self, off=()):
        motors = [dict(r, flags="not heard on the CAN bus" if r["present"] == 0 else "") for r in rows(off=off)]
        self.t += 0.1
        return self.mon.update({"motors": motors})

    def test_a_cut_module_is_one_flag_not_two_failing_motors(self):
        flags = self.feed(off=CUT)
        self.assertEqual([(f["rule"], f["module"]) for f in flags], [("module_off_can", "frontright")])
        self.assertEqual(flags[0]["symptom"], "pod_not_moving")
        self.assertIn("Module frontright: every motor controller went off the CAN bus together", flags[0]["text"])
        self.assertIn("a cable to that module is cut", flags[0]["text"])

    def test_one_motor_off_is_still_a_failing_motor(self):
        flags = self.feed(off=("frontright drive",))
        self.assertEqual([(f["rule"], f["module"]) for f in flags], [("motor_failing", "frontright drive")])

    def test_the_flag_clears_once_the_module_is_back(self):
        self.feed(off=CUT)
        for _ in range(15):
            flags = self.feed()
        self.assertEqual(flags, [])

    def test_the_rule_is_the_laptops_own(self):
        self.assertIn("module_off_can", monitor.LAPTOP_ONLY)
        self.assertEqual(monitor.HOLD_S["module_off_can"], 0.0)


class TroubleshootTest(unittest.TestCase):
    def test_diagnostics_lead_with_the_modules_cable(self):
        mon = monitor.Monitor(clock=lambda: 1.0)
        flags = mon.update({"motors": [dict(r, flags="not heard on the CAN bus" if r["present"] == 0 else "")
                                       for r in rows(off=CUT)]})
        found = diagnose.sweep((), flags, None)
        top = found[0]
        self.assertEqual(top["state"], "bad")
        self.assertEqual(top["source"], "robot")
        self.assertIn("a cable to it is cut, crushed or unplugged", top["cause"])
        self.assertEqual(top["problems"][0]["id"], "pod_not_moving")
        self.assertEqual(top["problems"][0]["check"], 0)

    def test_the_question_comes_first_in_its_problem(self):
        q = diagnose.BY_ID["pod_not_moving"]["checks"][0]
        self.assertEqual(q["q"], "Are all of that module's motor controllers on the CAN bus?")
        self.assertEqual(q["auto"]["monitor"], ["module_off_can"])
        # Decision 476 added what the robot said in the Driver Station's last session; 477 the same from
        # the robot's last match log.
        # Decision 485: and REVLib saying a controller's own reports stopped coming.
        self.assertEqual(q["auto"].get("net"), ["dslog-spark-config", "dslog-can-gone", "dslog-spark-quiet",
                                                "robotlog-spark-config", "robotlog-can-gone", "robotlog-spark-quiet"])


class PracticeFaultTest(unittest.TestCase):
    def test_the_wiring_tab_can_show_it(self):
        from slothtune import server
        self.assertIn("module", server.DEMOS)
        snap = server._demo_snapshot(a_map(), "module")
        F = W.diagnose(a_map(), snap)
        self.assertEqual([f["title"] for f in F], ["The whole frontright module is off the CAN bus"])


if __name__ == "__main__":
    unittest.main()
