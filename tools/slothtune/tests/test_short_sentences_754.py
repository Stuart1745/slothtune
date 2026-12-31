"""Decision 754: no sentence of a check runs past 30 words.

Decision 748 shortened the causes. One question, five how-tos and eight fixes still had a sentence of 31 to
46 words: a student reading one at the robot has lost its start by its end. Thirteen are split or trimmed,
with every fact kept. One stays long and is named here: the fix that counts gear teeth carries a table of
eight MAXSwerve ratios in brackets, which is looked up, not read through; outside the brackets that step is
13 words."""

import re
import unittest

from slothtune import diagnose as D
from slothtune.tests.test_fix_steps_724 import DO, LEAD, first

MOST = 30
TABLE = ("robot_slow", "kV matches the motor")


def words(sentence):
    return len(sentence.split())


def long_ones(field):
    return [(s["id"], c["short"]) for s in D.SYMPTOMS for c in s["checks"]
            for x in D.sentences(c[field]) if words(x) > MOST]


def part(sid, short, field):
    return D.sentences(D._named(sid, short)[field])


class NoLongSentence(unittest.TestCase):
    def test_no_question_or_how_to_has_one(self):
        self.assertEqual(long_ones("q"), [])
        self.assertEqual(long_ones("how"), [])

    def test_no_cause_has_one_still(self):
        self.assertEqual(long_ones("if_no"), [])

    def test_the_only_fix_with_one_is_the_table_of_ratios(self):
        self.assertEqual(long_ones("fix"), [TABLE])

    def test_and_outside_its_brackets_that_step_is_short(self):
        step = part(*TABLE, "fix")[0]
        table = re.search(r"\(([^()]*)\)", step).group(1)
        self.assertEqual(table.count(" = "), 8, "eight ratios, each a pinion and what it gives")
        self.assertLessEqual(words(re.sub(r"\s*\([^()]*\)", "", step)), 13)


class WhatChanged(unittest.TestCase):
    def test_a_thing_to_do_that_sat_inside_a_sentence_is_a_step(self):
        self.assertEqual(part("auto_skips_step", "The log shows the step running", "fix")[1],
                         "Add a withTimeout(...) so it can't hang the auto.")
        self.assertEqual(part("hit_wall", "Frame isolated, over 120 ohms", "fix")[1],
                         "Put insulation between it and the frame: the Game Manual requires the isolation "
                         "(R611 in 2026: more than 120 ohms).")
        self.assertEqual(part("camera", "P2 powered as Luma allows", "fix")[:2],
                         ["Robot off: wire it as Luma says.",
                          "Use PoE from a LumaSwitch 2 port with the module fitted, or the Weidmuller connector "
                          "from a PDH port with a 5 or 10 A fuse."])
        self.assertEqual(part("leds_dark", "PDH switch: 12 V strip, fuse", "fix"),
                         ["Robot off: put a 12 V strip on it and replace the fuse.",
                          "Give a 5 V addressable strip a Blinkin or a 5 V supply instead.",
                          "Keep the strip's draw under 15 A."])

    def test_a_fix_that_moves_work_out_of_the_loop_ends_with_the_deploy(self):
        fix = part("jerky", "No loop overruns", "fix")
        self.assertEqual(fix[0], "Find the slow work: the message's list says which part took the time.")
        self.assertEqual(fix[-1], "Deploy the code.")

    def test_every_step_of_the_fixes_touched_begins_with_what_to_do(self):
        for sid, short in (("auto_skips_step", "The log shows the step running"), ("auto_first_run", "Code ready before Practice"),
                           ("jerky", "No loop overruns"), ("hit_wall", "Frame isolated, over 120 ohms"),
                           ("switch_wrong", "Code acts on the sensor"), ("camera", "P2 powered as Luma allows"),
                           ("leds_dark", "PDH switch: 12 V strip, fuse")):
            steps = part(sid, short, "fix")
            self.assertLessEqual(len(steps), 4, (sid, short))
            for step in steps:
                self.assertIn(first(step), DO | LEAD, (sid, short, step))

    def test_a_how_to_split_in_two_is_not_numbered_as_two_things_to_do(self):
        for sid, short in (("auto_first_run", "Still while the gyro calibrates"), ("motor_hot", "Cool through a hard match"),
                           ("intake_jams", "Nothing wound on the rollers"), ("hit_wall", "roboRIO, radio power held"),
                           ("camera", "P2 powered as Luma allows")):
            k = D._named(sid, short)
            self.assertNotIn("how_do", k, (sid, short))
            self.assertEqual(sum(D.how_do(k["how"])), 1, (sid, short))

    def test_no_fact_was_dropped(self):
        kept = (("auto_skips_step", "The log shows the step running", "fix", ("until(...)", "withTimeout(...)", "Deploy the code.")),
                ("auto_first_run", "Code ready before Practice", "fix", ("green Robot Code light", "about 10 s more", "minutes on the field")),
                ("auto_first_run", "Still while the gyro calibrates", "how", ("about 15 s", "navX-MXP", "about 1 s", "navX2", "about 7 s")),
                ("jerky", "No loop overruns", "fix", ("a print or a log line every loop", "a camera or file read", "set up while enabled")),
                ("motor_hot", "Cool through a hard match", "how", ("very little metal", "heat in seconds", "lags by tens of seconds")),
                ("intake_jams", "Nothing wound on the rollers", "how", ("string", "tape", "zip-tie tail", "carpet fuzz", "hair", "game piece")),
                ("hit_wall", "roboRIO, radio power held", "how", ("quiet for a minute", "stops while enabled is the roboRIO")),
                ("hit_wall", "Frame isolated, over 120 ohms", "fix", ("nicked wire", "grounded case", "R611", "120 ohms", "isolated inside")),
                ("switch_wrong", "Code acts on the sensor", "fix", (".until(...)", "which is safer", "limit input", "Test slowly.")),
                ("camera", "P2 powered as Luma allows", "q", ("PoE module fitted", "5 or 10 A fuse", "never from a VRM")),
                ("camera", "P2 powered as Luma allows", "how", ("(1 to 4)", "red PoE light", "Wago", "15 to 20 A fuse")),
                ("camera", "P2 powered as Luma allows", "fix", ("LumaSwitch 2", "module fitted", "store-bought cable")),
                ("leds_dark", "PDH switch: 12 V strip, fuse", "fix", ("12 V strip", "Blinkin", "5 V supply", "under 15 A")))
        for sid, short, field, facts in kept:
            text = D._named(sid, short)[field]
            for fact in facts:
                self.assertIn(fact, text, (sid, short, field))


if __name__ == "__main__":
    unittest.main()
