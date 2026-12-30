"""Decision 724: every numbered step of a fix is something to do.

The Fix page prints a fix of more than one sentence as a numbered list, "How to fix it, one step at a time". In 58
fixes one of those steps was a fact ("It never drives the robot."), a label ("LED off: its power plug, then its port
on the PDH.") or a bare part ("12 AWG on a 40 A breaker."). A fact now rides on the step it explains, and a label is
an "If ..." with the thing to do after it. The rule holds for every fix from here on."""

import re
import unittest

from slothtune import diagnose as D

# What a step may begin with: a thing to do...
DO = set("add aim allow apply ask auto-tune build calibrate call capture carry change charge check clean clear come "
         "configure connect count cut debounce deploy drag ease end enter face feed find fit fix flip follow free gear get give "
         "go grease halve have hold home image inspect install join keep label leave let line look loosen lower make mark match "
         "measure mount move negate open pass plug power press push put raise read reboot recapture recrimp redeploy register "
         "replace reseat reset restart run save scale seat see send set shade shoot slow space spin square start stop stow "
         "straighten strap swap take tell tension test tie tighten trust try tune turn untick update use watch wiggle wipe "
         "walk work zero".split())
# ...or when it applies, with the thing to do after it.
LEAD = set("if then for on in after to until when or robot don't nothing".split())


def steps(text):
    """The page's own split (sentences in trouble.js): a full stop, then a space and a capital, a digit, a quote or a bracket."""
    out, start = [], 0
    for m in re.finditer(r"[.!?][\"')]*(?=\s+[A-Z0-9'\"(])", text):
        if re.search(r"\b(e\.g|i\.e|vs)\.$", text[start:m.end()]):
            continue
        out.append(text[start:m.end()].strip())
        start = m.end()
    if text[start:].strip():
        out.append(text[start:].strip())
    return out


def first(step):
    return step.split()[0].strip(":,.;").lower()


def fixes():
    return [(s["id"], c["short"], c["fix"]) for s in D.SYMPTOMS for c in s["checks"]]


class Steps(unittest.TestCase):
    def test_every_step_begins_with_something_to_do_or_when_to_do_it(self):
        bad = [(sid, short, step) for sid, short, fix in fixes() for step in steps(fix) if first(step) not in DO | LEAD]
        self.assertEqual(bad, [])

    def test_no_step_is_a_fact_about_a_part(self):
        for sid, short, fix in fixes():
            for step in steps(fix):
                self.assertNotRegex(step, r"^(The|A|An|It|One|Both|All|Not|No)\b", (sid, short))
                self.assertNotRegex(step, r"^\d", (sid, short))

    def test_a_step_that_begins_with_if_says_what_to_do_then(self):
        for sid, short, fix in fixes():
            for step in steps(fix):
                if first(step) == "if":
                    words = set(re.findall(r"[a-z'-]+", step.lower()))
                    self.assertTrue(words & DO, (sid, short, step))

    def test_the_split_is_the_pages(self):
        self.assertEqual(steps("Add x.y(z); to the file (and w() too): it never runs. Redeploy."),
                         ["Add x.y(z); to the file (and w() too): it never runs.", "Redeploy."])
        self.assertEqual(steps("Open http://radio.local/ (or 192.168.69.1 at 192.168.69.2). Set the mode."),
                         ["Open http://radio.local/ (or 192.168.69.1 at 192.168.69.2).", "Set the mode."])
        self.assertEqual(steps("Add a deadband of 0.08 to 0.1 on that axis, or swap in a new controller."),
                         ["Add a deadband of 0.08 to 0.1 on that axis, or swap in a new controller."])


class Samples(unittest.TestCase):
    def fix(self, sid, short):
        return next(c["fix"] for c in D.BY_ID[sid]["checks"] if c["short"] == short)

    def test_a_label_became_an_if(self):
        self.assertEqual(steps(self.fix("motor_dead", "Controller on the CAN bus")),
                         ["If its LED is off, check its power plug, then its port on the PDH.",
                          "If its LED is lit, reseat its two CAN plugs, then the plugs of the controller before it in the chain."])
        self.assertEqual([first(s) for s in steps(self.fix("drive_encoder", "Each wheel counts up, alone"))], ["if", "if", "if"])

    def test_a_fact_rides_on_the_step_it_explains(self):
        self.assertTrue(steps(self.fix("auto_first_run", "PathPlanner warmup at startup"))[-2].endswith("): it never drives the robot."))
        self.assertEqual(steps(self.fix("motor_hot", "Turns freely by hand")),
                         ["Find and free the binding: a swerve motor much hotter than its three siblings is the giveaway."])

    def test_a_bare_part_became_a_step(self):
        self.assertEqual(steps(self.fix("cuts_out", "Powerpoles clicked and flush"))[-1], "Use 12 AWG wire on a 40 A breaker.")
        self.assertEqual(steps(self.fix("cuts_out", "PDH terminals clamped"))[-1], "Put one wire in each terminal (R618).")
        self.assertEqual(steps(self.fix("gyro", "Canandgyro wires held"))[-1], "Power it with 4.3 to 16 V.")

    def test_the_same_fix_in_two_problems_reads_the_same(self):
        self.assertEqual(self.fix("wont_deploy", "roboRIO image this season's"), self.fix("no_robot_code", "roboRIO image this season's"))
        self.assertEqual(self.fix("nothing_moves", "CAN reads 60 ohms, robot off"), self.fix("can_errors", "CAN reads 60 ohms, robot off"))
        self.assertTrue(self.fix("no_comms", "Firewall lets the DS in").startswith(self.fix("no_robot_code", "Firewall lets the DS in")))

    def test_no_fix_grew_past_four_steps(self):
        self.assertLessEqual(max(len(steps(fix)) for _sid, _short, fix in fixes()), 4)


if __name__ == "__main__":
    unittest.main()
