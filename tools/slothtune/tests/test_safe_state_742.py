"""Decision 742: a fix names the safe state before a wrench or a plug.

A read of six problems by someone who had not written them found three things wrong at the battery check: it sent
a student to grip "each lug at the main breaker and the PDH", and the PDH has no lugs (it clamps bare wire under a
lever); its fix put a wrench on the lugs with only the main breaker off, which leaves the battery's lead live up to
the breaker; and two other fixes said to "tighten" a PDH port. The wire check asked for "at least the gauge", and
gauge numbers run backwards. Twenty more fixes pulled or pushed a plug, or put hands into a mechanism the check
had just run, without saying the robot goes off first.

The rule from here on: a fix that reseats, crimps, cuts or swaps something wired says the robot is off (or the
battery unplugged), in the fix or in the check it follows."""

import re
import unittest

from slothtune import diagnose as D

POWER = re.compile(r"robot off|unplug the battery|turn the robot off|robot disabled", re.I)
# Hands on something wired.
WIRED = re.compile(r"\b(reseat|recrimp|re-crimp|crimp|strain-relieve|seat or replace|swap in a cable|swap the sensor|"
                   r"cut out|rewire|strip to length|replace the (?:motor|fuse|cable|wire|plug|controller)|"
                   r"replace it with the gauge|tighten the (?:loose )?nut)", re.I)
# A network cable between the roboRIO and the radio carries no power worth the name; "Don't rewire" touches nothing.
NOT_POWER = {("no_comms", "Robot answers at 10.TE.AM.2"), ("switch_wrong", "Reads the right way round")}


def checks():
    return [(s["id"], c) for s in D.SYMPTOMS for c in s["checks"]]


def named(sid, short):
    return next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)


class Lugs(unittest.TestCase):
    def test_the_lugs_are_where_a_robot_has_them(self):
        for sid in ("cuts_out", "hit_wall"):
            how = named(sid, "SB50 latched, lugs tight")["how"]
            self.assertIn("on the battery's two terminals and on the main breaker's two studs", how, sid)
            self.assertNotIn("PDH", how, "the PDH clamps bare wire under a lever: it has no lugs")
            self.assertEqual(how, D.LUGS_HOW)

    def test_the_battery_is_unplugged_before_a_wrench(self):
        for sid in ("cuts_out", "hit_wall"):
            steps = D.sentences(named(sid, "SB50 latched, lugs tight")["fix"])
            self.assertTrue(steps[0].startswith("Unplug the battery at the SB50 first: "), steps[0])
            self.assertIn("leaves the battery's lead live", steps[0])
            self.assertIn("one terminal at a time", steps[2])
            self.assertIn("a wrench across both is a dead short", steps[2])
            self.assertTrue(steps[-1].startswith("Push the SB50 together"), steps[-1])

    def test_nothing_on_the_pdh_is_tightened(self):
        for sid, c in checks():
            for field in ("q", "how", "if_no", "fix"):
                self.assertNotRegex(c[field], r"tighten its PDH port|lug at the main breaker and the PDH", (sid, c["short"]))
        for sid, short in (("pod_wrong_direction", "Controller kept its power"), ("auto_inaccurate", "Controller kept its power"),
                           ("mechanism_off", "Controller kept its power")):
            self.assertIn(D.PDH_SEAT, named(sid, short)["fix"], sid)
        self.assertEqual(D.PDH_SEAT, "Seat a loose one again at the PDH: lever up, wire in fully, lever down.")


class Gauge(unittest.TestCase):
    def test_thick_is_said_in_words(self):
        c = named("cuts_out", "Wire gauge fits each breaker")
        self.assertEqual(c["q"], "Is every wire at least as thick as its breaker needs?")
        self.assertTrue(c["how"].endswith("A smaller AWG number is a thicker wire."), c["how"])
        self.assertTrue(c["fix"].startswith("Robot off: replace it with the gauge"), c["fix"])
        self.assertTrue(c["fix"].endswith("or a thicker one."), c["fix"])
        self.assertNotIn("how_do", c, "one thing to do, and a fact after it")


class Wired(unittest.TestCase):
    def test_a_fix_on_something_wired_says_the_robot_is_off(self):
        bare = [(sid, c["short"]) for sid, c in checks()
                if WIRED.search(c["fix"]) and (sid, c["short"]) not in NOT_POWER
                and not (POWER.search(c["fix"]) or POWER.search(c["how"]) or c.get("off"))]
        self.assertEqual(bare, [])
        self.assertGreaterEqual(sum(1 for _sid, c in checks() if WIRED.search(c["fix"])), 30)

    def test_the_ones_it_was_added_to(self):
        for sid, short, begins in (
                ("pod_oscillates", "Absolute encoder quiet", "Robot off: reseat the encoder cable"),
                ("pod_not_moving", "Module's controllers on the bus", "Robot off: follow the cable run to that module"),
                ("pod_not_moving", "Angle changes turned by hand", "Robot off: reseat the encoder cable at the SPARK's data port."),
                ("motor_dead", "Controller on the CAN bus", "Robot off before you touch a plug."),
                ("motor_dead", "Controller free of faults", "Robot off: reseat the encoder cable and check the power leads."),
                ("mechanism_shaky", "Encoder tight on its shaft", "Robot off: tighten or replace the encoder's mount"),
                ("cuts_out", "CAN plugs latched", "Robot off: push each plug until its clip or latch catches"),
                ("can_errors", "CAN plugs latched", "Robot off: push each plug until its clip or latch catches"),
                ("cuts_out", "Radio power, Ethernet tight", "Robot off: reseat and strain-relieve both cables."),
                ("leds_dark", "Strip at its own voltage", "Robot off: feed it the voltage on its label")):
            self.assertTrue(named(sid, short)["fix"].startswith(begins), (sid, short, named(sid, short)["fix"][:60]))

    def test_power_comes_back_before_the_look_that_needs_it(self):
        self.assertIn("Power up and look at both controllers' LEDs", named("pod_not_moving", "Module's controllers on the bus")["fix"])
        self.assertTrue(named("motor_dead", "Controller on the CAN bus")["fix"].endswith("Power up and look again."))
        self.assertIn("Then power up and run the wiggle test there.", named("can_errors", "No drops in the match log")["fix"])
        swap = D.sentences(named("switch_wrong", "Reading changes by hand")["fix"])
        self.assertEqual(swap[0], "Robot off for each swap.")
        self.assertTrue(swap[-1].startswith("Power up and work it by hand after each swap"), swap[-1])
        self.assertIn("turn the robot off, reseat the radio's power wires at both ends and turn it on again",
                      named("no_comms", "Robot on, radio powered")["fix"])

    def test_a_motor_is_unplugged_with_the_robot_off(self):
        c = named("motor_dead", "Motor smooth by hand, unplugged")
        self.assertTrue(c["q"].startswith("Robot off, its leads unplugged: does the motor turn smoothly by hand"), c["q"])
        self.assertTrue(c.get("off"), "the page's chip says Robot off")
        self.assertIsNone(D.ask(c["q"]), "a condition before the colon is no split")


class Ran(unittest.TestCase):
    """A check that ran the robot, on blocks or on the floor: its fix says the robot's state before hands go in."""

    def test_hands_go_in_with_the_robot_off(self):
        for sid, short, begins in (
                ("motor_dead", "Feedforward kV matches", "Robot off: replace the motor, or clean and re-shim the module"),
                ("new_noise", "Sounds like its twins", "Robot off: go through this problem's hand checks again"),
                ("new_noise", "Quiet when it pushes hard", "Robot off: tension the chain or belt again."),
                ("intake_jams", "Sensor sees the piece", "Robot disabled: aim or move the sensor")):
            c = named(sid, short)
            self.assertIn(c["where"], (D.BLOCKS, D.FIELD), (sid, short))
            self.assertTrue(c["fix"].startswith(begins), (sid, short, c["fix"][:70]))

    def test_no_fix_after_a_run_puts_hands_in_unsaid(self):
        hands = re.compile(r"\b(tighten|tension|shim|reseat|loosen|recrimp)\b", re.I)
        bare = [(sid, c["short"]) for sid, c in checks()
                if c["where"] in (D.BLOCKS, D.FIELD) and hands.search(c["fix"]) and not POWER.search(c["fix"])]
        self.assertEqual(bare, [])


if __name__ == "__main__":
    unittest.main()
