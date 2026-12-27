"""Decision 489: the robot library counts the loops that ran late, under whose time they were.

The real sessions have 1,509 loop overruns, 1 to 22 a minute wherever code ran. WPILib's own timing names
``robotPeriodic()`` in 99% of them and nothing inside it. The library's own call was over half the loop
in some sessions (decision 488), and sessions from before it could say so overran as often. So the logs
cannot say whose time a late loop was: Java's garbage collector, Sloth Tune's call, or the robot's code.

The library already measures all three for every loop, and only spoke for a loop of 60 ms or more
(LoopFreeze). LateLoops counts every loop of 30 ms or more while enabled, each under whatever took half or
more of its extra time, and says the counts for each enabled minute with three or more. This reads it.
"""

import os
import re
import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import found
from slothtune.tests.test_no_code_486 import log_of, summary

HERE = os.path.join(os.path.dirname(D.__file__), "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune")
STARTING = "********** Robot program starting **********"
OVERRUN = "Loop time of 0.02s overrun"


def line(late, gc, own, other, s=60, worst=41, over=30):
    """The library's line, as LateLoops.java writes it."""
    return (f"[slothtune] {late} robot loops ran late in {s} s enabled (over {over} ms, the longest {worst} ms): "
            f"{gc} with garbage collection, {own} in Sloth Tune's own call, {other} in the robot's other code.")


MOSTLY_GC = line(14, 9, 1, 4)
GC = {"times": 1, "late": 14, "s": 60, "over_ms": 30, "worst_ms": 41, "gc": 9, "own": 1, "other": 4}


def said(events):
    return (D._told(events) or {}).get("late_loops")


class TheLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, "LateLoops.java"), encoding="utf-8") as fh:
            cls.java = fh.read().replace("\r\n", "\n")
        with open(os.path.join(HERE, "SlothTune.java"), encoding="utf-8") as fh:
            cls.main = fh.read().replace("\r\n", "\n")

    def test_the_reader_reads_what_the_library_writes(self):
        fmt = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', self.java[self.java.index("String FORMAT ="):self.java.index("private int gc")]))
        written = fmt % (14, 60, 30, 41, 9, 1, 4)
        self.assertEqual(written, MOSTLY_GC)
        self.assertEqual(said([(100.0, "Warning at frc.lib.slothtune.SlothTune.noteLoop(SlothTune.java:1590): " + written)]), GC)

    def test_late_is_half_a_loop_over_and_three_in_a_minute_are_said(self):
        for words in ("LOOP_MS = 20.0;", "LATE_MS = 30.0;", "SAY_EVERY_S = 60.0;", "SAY_FROM = 3;"):
            self.assertIn(words, self.java)

    def test_it_counts_only_a_real_robot_while_enabled(self):
        body = self.main[self.main.index("private void noteLoop(double now)"):self.main.index("/** What this call took")]
        inside = body[body.index("if (loopStartNs != 0 && !simulation && signals.enabled()) {"):]
        self.assertIn("String late = lateLoops.loop(loopMs, ownMs, gc - loopGcMs);", inside)
        self.assertLess(inside.index("lateLoops.loop("), inside.index("loopStartNs = loopMark;"))

    def test_its_own_usual_time_is_not_blamed(self):
        self.assertIn("double ownExtra = Double.isNaN(usualOwnMs) ? 0.0 : ownMs - usualOwnMs;", self.java)
        self.assertIn("} else if (ownExtra >= extra / 2) {", self.java)


class Reads(unittest.TestCase):
    def test_one_line(self):
        self.assertEqual(said([(0.4, STARTING), (95.0, MOSTLY_GC)]), GC)

    def test_every_minutes_line_is_added_up(self):
        got = said([(0.4, STARTING), (95.0, MOSTLY_GC), (160.0, line(6, 0, 0, 6, worst=52)), (290.0, line(3, 1, 2, 0, s=61, worst=33))])
        self.assertEqual(got, {"times": 3, "late": 23, "s": 181, "over_ms": 30, "worst_ms": 52, "gc": 10, "own": 3, "other": 10})

    def test_the_driver_station_keeps_a_warning_twice(self):
        twice = [(95.0, "Warning at frc.lib.slothtune.SlothTune.noteLoop(SlothTune.java:1590): " + MOSTLY_GC), (95.0, MOSTLY_GC)]
        self.assertEqual(said(twice)["late"], 14)
        self.assertEqual(said(twice + [(160.0, MOSTLY_GC)])["late"], 28, "the same counts a minute later are another minute")

    def test_a_match_logs_console_keeps_it_too(self):
        self.assertIn("late_loops", D.CONSOLE_TOLD)
        self.assertEqual(D.told_from_console([(95.0, MOSTLY_GC)]), {"late_loops": GC})

    def test_nothing_said_is_nothing(self):
        self.assertIsNone(said([(0.4, STARTING), (40.0, OVERRUN)]))


class Blame(unittest.TestCase):
    def blame(self, gc, own, other):
        return D.late_loops_blame({"late": gc + own + other, "gc": gc, "own": own, "other": other})

    def test_half_or_more_names_it(self):
        self.assertEqual(self.blame(9, 1, 4), "gc")
        self.assertEqual(self.blame(1, 7, 6), "own")
        self.assertEqual(self.blame(2, 0, 10), "other")
        self.assertEqual(self.blame(5, 0, 5), "gc", "half is enough")

    def test_no_majority_names_nothing(self):
        self.assertIsNone(self.blame(4, 3, 3))
        self.assertIsNone(self.blame(0, 0, 0))


class Finding(unittest.TestCase):
    def one(self, *args, **more):
        return found([(0.4, STARTING), (95.0, line(*args, **more))])["dslog-late-loops"]

    def test_mostly_garbage_collection(self):
        f = self.one(14, 9, 1, 4)
        self.assertEqual((f["kind"], f["level"]), ("late_loops", "warn"))
        self.assertEqual(f["title"], "9 of 14 late robot loops came with Java's garbage collection")
        for words in ("In the last session, Sloth Tune's robot library counted them: 14 robot loops ran late in 60 s "
                      "enabled (over 30 ms from one of its calls to the next, the longest 41 ms): 9 with garbage "
                      "collection, 1 in Sloth Tune's own call, 4 in the robot's other code.",
                      "Each is counted under whatever took half or more of its extra time.",
                      "Make them once and use them again", "this does not say whose they were"):
            self.assertIn(words, f["why"])
        self.assertEqual(f["parts"], [{"sub": "garbage collection", "count": 14, "text": "Sloth Tune's library: " + D.late_loops_words(GC)}])

    def test_mostly_its_own_call_is_this_tools_to_fix(self):
        f = self.one(14, 1, 9, 4)
        self.assertEqual(f["title"], "9 of 14 late robot loops were Sloth Tune's own call")
        self.assertIn("this tool's time, not the robot code's", f["why"])
        self.assertIn("it is Sloth Tune's to fix", f["why"])
        self.assertEqual(f["parts"][0]["sub"], "Sloth Tune's own call")

    def test_mostly_the_robots_own_code(self):
        f = self.one(14, 1, 3, 10)
        self.assertEqual(f["title"], "10 of 14 late robot loops were the robot's own code")
        self.assertIn("Not garbage collection and not Sloth Tune's call", f["why"])
        self.assertIn("'Loop time of 0.02s overrun'", f["why"])
        self.assertEqual(f["parts"][0]["sub"], "the robot's own code")

    def test_no_one_cause(self):
        f = self.one(10, 4, 3, 3)
        self.assertEqual(f["title"], "10 late robot loops: 4 with garbage collection, 3 in Sloth Tune's own call, 3 in the "
                                     "robot's own code")
        self.assertIn("No one cause took half of them", f["why"])
        self.assertIsNone(f["parts"][0]["sub"])

    def test_every_blame_has_its_advice(self):
        self.assertEqual(set(D.LATE_ADVICE), set(D.LATE_BLAME) | {None})


class LinkCheck(unittest.TestCase):
    def by(self, *more):
        events = [(0.4, STARTING)] + [(40.0 + i, OVERRUN) for i in range(20)] + list(more)
        return {c["id"]: c for c in D.checks(summary(log_of((300, "disabled", {})), events))}

    def test_the_overrun_line_points_at_the_count(self):
        c = self.by((95.0, MOSTLY_GC))
        self.assertEqual(c["dslog-late-loops"]["level"], "warn")
        self.assertIn("Sloth Tune's library counted the late loops under whose time they were (its own line here): that "
                      "says where to look. Look for work that blocks the loop", c["dslog-overrun"]["why"])

    def test_without_the_count_it_does_not(self):
        c = self.by()
        self.assertNotIn("dslog-late-loops", c)
        self.assertNotIn("counted the late loops", c["dslog-overrun"]["why"])


class AfterTheMatch(unittest.TestCase):
    def rows(self, *events):
        ds = [(1000.0 * (i + 1), session("abcdef"[i], told=D._told(e) if e else None)) for i, e in enumerate(events)]
        return PM.ds_only(9990, 5, list(reversed(ds)))

    def test_a_row_for_each_cause_counted_in_late_loops(self):
        got = self.rows([(95.0, MOSTLY_GC), (160.0, MOSTLY_GC)], [(95.0, line(6, 5, 0, 1))], None)
        row = {x["key"]: x for x in got["issues"]}["late_loops:garbage collection"]
        self.assertEqual((row["title"], row["level"], row["counts"], row["symptom"]),
                         ("The robot's loop ran late, mostly garbage collection", "warn", [28, 6, 0], "jerky"))

    def test_no_one_cause_is_its_own_row(self):
        got = self.rows([(95.0, line(10, 4, 3, 3))])
        row = next(x for x in got["issues"] if x["kind"] == "late_loops")
        self.assertEqual(row["title"], "The robot's loop ran late, from more than one cause")

    def test_no_line_is_not_called_clean(self):
        """Every library before this one says nothing, and so does a session with under a minute enabled."""
        self.assertFalse([c for c in self.rows(None)["clean"] if "late" in c])

    def test_its_words_and_causes(self):
        cat = PM.CATALOG["late_loops"]
        self.assertEqual([c["likely"] for c in cat["causes"]], ["common", "common", "less common"])
        self.assertIn("30 ms or more", cat["what"])
        self.assertIn(cat["symptom"], diagnose.BY_ID)
        self.assertGreaterEqual(PM.READ_VERSION, 13)

    def test_the_robots_last_log_says_it_too(self):
        read = {"name": "m1.wpilog", "label": "Match 1", "duration_s": 150.0, "events": [],
                "told": D.told_from_console([(95.0, MOSTLY_GC)])}
        c = {x["id"]: x for x in PM.log_checks(read)}["robotlog-late-loops"]
        self.assertEqual((c["level"], c["title"]), ("warn", "9 of 14 late robot loops came with Java's garbage collection"))


class Troubleshoot(unittest.TestCase):
    def test_it_answers_the_loop_check(self):
        f = found([(95.0, MOSTLY_GC)])["dslog-late-loops"]
        net = {"checks": [{"id": f["id"], "level": f["level"], "title": f["title"]}]}
        c = next(x for x in diagnose.evaluate("jerky", net=net)["checks"] if x["short"] == "No loop overruns")
        self.assertEqual((c.get("suggest"), c.get("suggest_by"), c["evidence"]),
                         ("no", "net", ["9 of 14 late robot loops came with Java's garbage collection"]))

    def test_the_robots_last_log_answers_it_too(self):
        auto = diagnose._named("jerky", "No loop overruns")["auto"]["net"]
        self.assertIn("dslog-late-loops", auto)
        self.assertIn("robotlog-late-loops", auto)


if __name__ == "__main__":
    unittest.main()
