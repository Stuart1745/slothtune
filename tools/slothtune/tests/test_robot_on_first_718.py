"""Decision 718: "The Driver Station shows no communications" starts with: is the robot on?

The walk asked about the laptop four times (the Driver Station's year, its team number, the network, the
address) before it looked at the robot. With the robot off, or its main breaker tripped, every one of those
fails, and each sends a student to change a laptop setting that was right. The first check now looks at the
robot: the power distribution hub's display and the radio's PWR light."""

import unittest
from pathlib import Path

from slothtune import diagnose as D

WEB = Path(__file__).resolve().parent.parent / "web"
ON = "Robot on, radio powered"


class First(unittest.TestCase):
    def setUp(self):
        self.checks = D.BY_ID["no_comms"]["checks"]
        self.on = self.checks[0]

    def test_the_robot_is_looked_at_before_the_laptop(self):
        self.assertEqual([c["short"] for c in self.checks][:5],
                         [ON, "Driver Station this season's", "Driver Station team number", "Laptop on the robot network",
                          "Laptop address right"])
        self.assertEqual(len(self.checks), 9)
        self.assertEqual((self.on["tier"], self.on["where"]), (1, D.DISABLED))

    def test_it_asks_for_two_lights_anyone_can_see(self):
        self.assertEqual(self.on["q"], "Is the robot on: the PDH's display lit and the radio's PWR light on?")
        self.assertIn("The main breaker's lever is pressed in", self.on["how"])

    def test_no_is_a_robot_that_is_off_or_a_radio_without_power(self):
        self.assertIn("the battery is unplugged, the 120 A main breaker is off or tripped, or a power lead is loose", self.on["if_no"])
        fix = self.on["fix"]
        self.assertTrue(fix.startswith("Plug the battery in and press the main breaker's lever in until it latches."))
        self.assertIn("If the PDH lights and the radio stays dark, turn the robot off, reseat the radio's power wires at both ends and turn it on again.", fix)
        self.assertIn("Give the radio a minute to start.", fix)

    def test_a_breaker_that_trips_again_is_not_pressed_in_again(self):
        self.assertTrue(self.on["fix"].endswith("If the breaker trips again, turn the robot off and look for a short before trying again."))
        self.assertNotIn("?", self.on["fix"])

    def test_a_person_answers_it_not_the_network_check(self):
        # A laptop that cannot reach the robot cannot tell a robot that is off from one it is not joined to.
        self.assertNotIn("auto", self.on)
        self.assertNotIn("action", self.on)
        ev = D.evaluate("no_comms", net={"checks": [{"id": "ds-version", "level": "ok", "title": "The Driver Station is this season's"}]})
        self.assertIsNone(ev["checks"][0].get("auto_answer"))

    def test_it_shows_the_power_picture_and_the_main_breaker(self):
        self.assertEqual(self.on["diagram"], D.SEE_POWER)
        self.assertEqual(self.on["figure"]["src"], "img/ts/main-breaker.svg")
        self.assertTrue((WEB / self.on["figure"]["src"]).is_file())

    def test_the_other_checks_are_as_they_were(self):
        self.assertEqual([c["short"] for c in self.checks][5:],
                         ["Radio PWR and SYS solid", "Radio set up, firmware current", "Robot answers at 10.TE.AM.2", "Firewall lets the DS in"])
        for c in self.checks[1:5]:
            self.assertEqual(c["where"], D.LAPTOP, c["short"])

    def test_the_problem_for_a_robot_that_enables_still_asks_about_power_too(self):
        self.assertIn("roboRIO and PDH powered", [c["short"] for c in D.BY_ID["nothing_moves"]["checks"]])


if __name__ == "__main__":
    unittest.main()
