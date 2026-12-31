"""Decision 723: every "How to check" starts with what to do.

Under each question the page prints "How to check:", its first sentence on a line of its own. In two checks
of three that line named a place ("Config tab."), a thing ("The Driver Station's voltage, robot disabled.")
or a fact ("The roboRIO takes about 30 seconds to boot."), and the student had to work out what to do with
it. Each how-to now begins with the thing to do: open, run, read, look, turn. What it tells you comes after.
A few begin with where the robot must be ("Robot off:", "On the floor,") and say what to do next."""

import re
import unittest

from slothtune import diagnose as D

# What a how-to may begin with: something to do...
DO = set("Ask Bind Build Check Clear Compare Connect Disable Disconnect Drive Enable Feel Find Follow Grab Hold Keep Lift Load Look Mark "
         "Open Plug Pull Push Read Recall Roll Run Search Set Show Sort Start Try Tug Turn Unplug Wait Walk Watch Wiggle Work "
         "Zero".split())
# ...or where the robot must be, with the thing to do after it.
WHERE = set("Robot On In After".split())


def checks():
    return [(s["id"], c) for s in D.SYMPTOMS for c in s["checks"]]


def first(text):
    return text.split()[0].strip(":,.")


class Starts(unittest.TestCase):
    def test_every_how_to_begins_with_something_to_do_or_where_the_robot_must_be(self):
        bad = [(sid, c["short"], first(c["how"])) for sid, c in checks() if first(c["how"]) not in DO | WHERE]
        self.assertEqual(bad, [])

    def test_one_that_begins_with_where_says_what_to_do_next(self):
        do = {w.lower() for w in DO} | {"put"}
        for sid, c in checks():
            if first(c["how"]) in WHERE:
                words = set(re.findall(r"[a-z]+", c["how"].lower()))
                self.assertTrue(words & do, (sid, c["short"], c["how"]))

    def test_check_the_networks_is_never_the_one_doing_it(self):
        # "Check the networks reads the log" names a button as if it were a person. "Run the network check. It reads..."
        for sid, c in checks():
            self.assertNotRegex(c["how"], r"^(Network check:|Check the networks reads|The network check )", (sid, c["short"]))

    def test_none_is_only_a_place(self):
        for sid, c in checks():
            self.assertGreaterEqual(len(c["how"].split()), 5, (sid, c["short"], c["how"]))
            self.assertNotRegex(c["how"], r"^(Config tab|Live view|Live tab|Systems tab|Motors tab|Wiring tab|Tune drive train)\b", (sid, c["short"]))

    def test_a_how_to_still_fits_its_page(self):
        for sid, c in checks():
            self.assertLessEqual(len(c["how"]), 410, (sid, c["short"]))


class Samples(unittest.TestCase):
    def how(self, sid, short):
        return next(c["how"] for c in D.BY_ID[sid]["checks"] if c["short"] == short)

    def test_a_place_became_a_step(self):
        self.assertEqual(self.how("pod_slow", "Steering ramp at most 0.25 s"), "Open the Config tab and read the steering ramp rate.")
        self.assertEqual(self.how("nothing_moves", "Battery 12.5 V at rest"), "Read the Driver Station's voltage with the robot disabled.")

    def test_a_fact_comes_after_what_to_do(self):
        self.assertEqual(self.how("no_comms", "Robot answers"),
                         "Run the network check, once the robot has been on for half a minute. The roboRIO takes about 30 seconds to boot.")

    def test_the_shared_checks_say_it_too(self):
        self.assertEqual(self.how("gyro", "Gyro kept its power"),
                         "Run the network check. It reads the last log for a gyro that restarted. "
                         "The From the logs view, on Troubleshoot's first page, lists it too.")
        self.assertEqual(self.how("pod_drifts", "Controller kept its power"),
                         "Run the network check. It reads the last log for a controller that rebooted. "
                         "The From the logs view, on Troubleshoot's first page, lists them too.")
        self.assertTrue(self.how("pod_slow", "Every SPARK took its settings").startswith("Connect to the robot: the tool compares "))

    def test_robot_off_is_still_said_where_it_was(self):
        # Decision 719 marks a check by these words: the rewrite kept them.
        self.assertEqual(sum(1 for _sid, c in checks() if c.get("off")), 23)     # decision 742: a motor's leads unplugged


if __name__ == "__main__":
    unittest.main()
