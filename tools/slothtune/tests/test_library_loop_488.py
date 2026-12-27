"""Decision 488: Sloth Tune's robot library says what its own call costs, and the log reader reads it.

The library times its own call in every robot loop. When the last five seconds averaged over 10 ms, half
of the robot's 20 ms, it says so in the Driver Station's messages, at most once a minute.

The real sessions on this laptop: the loop overran 1 to 22 times a minute in every session where code
ran, 1,509 times in all. WPILib's own timing named ``robotPeriodic()`` in 99% of them and the command
scheduler in 4. The library said its own call averaged 10.0 to 12.1 ms a loop, 27 times in 8 sessions,
most in motor data, the motor guard and AdvantageKit. The reader never read that line: its overrun check
told the team to look in the robot code for a print, a file read or a motor set up while enabled.

In every one of those sessions the library also said 21 to 31 ms, once, in the first five seconds after
the code started: everything is read once then, with the robot disabled. That is a start, not what the
library costs a running robot, and saying it kept the next minute's report from being said. The library
no longer says it, and the reader leaves it out of what older libraries said.
"""

import os
import re
import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import found
from slothtune.tests.test_no_code_486 import log_of, summary

JAVA = os.path.join(os.path.dirname(D.__file__), "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune",
                    "SlothTune.java")
STARTING = "********** Robot program starting **********"
OVERRUN = "Loop time of 0.02s overrun"


def line(avg, *parts, over=10):
    """The library's line, as SlothTune.java's loopReport writes it."""
    return (f"[slothtune] Sloth Tune's loop: {avg:.1f} ms a loop on average (warns over {over:.0f}):"
            + "".join(f" {name} {ms:.1f};" for name, ms in parts))


RUNNING = line(10.6, ("motor data", 2.8), ("motor guard", 2.1), ("AdvantageKit", 1.6), ("live data", 1.5), ("tests", 1.0))
START = line(27.3, ("live data", 8.3), ("motor data", 8.1), ("motor guard", 5.0), ("AdvantageKit", 4.5), ("battery", 0.9))
ONE = {"times": 1, "ms": 10.6, "max_ms": 10.6, "over_ms": 10.0,
       "parts": [{"name": "motor data", "ms": 2.8}, {"name": "motor guard", "ms": 2.1}, {"name": "AdvantageKit", "ms": 1.6}]}


def said(events):
    return (D._told(events) or {}).get("library_loop")


class TheLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(JAVA, encoding="utf-8") as fh:
            cls.java = fh.read().replace("\r\n", "\n")

    def test_the_reader_reads_what_the_library_writes(self):
        head = re.search(r'"(\[slothtune\] Sloth Tune\'s loop:[^"]*)"', self.java).group(1)
        part = re.search(r'String\.format\(Locale\.ROOT, "( %s %\.1f;)"', self.java).group(1)
        names = re.findall(r'"([^"]+)"', self.java[self.java.index("LOOP_PARTS = {"):self.java.index("private static final double LOOP_WARN_MS")])
        self.assertGreater(len(names), 15)
        for i in range(0, len(names), 5):       # every part's name, five to a line as the library says them
            five = names[i:i + 5]
            written = head % (10.7, 10.0) + "".join(part % (n, 2.0 - 0.1 * k) for k, n in enumerate(five))
            got = said([(0.4, STARTING), (100.0, "Warning at frc.lib.slothtune.SlothTune.loopReport(SlothTune.java:1631): " + written)])
            self.assertEqual((got["ms"], got["over_ms"]), (10.7, 10.0), written)
            self.assertEqual([p["name"] for p in got["parts"]], five[:3], written)

    def test_its_limit_is_half_the_loop(self):
        self.assertIn("LOOP_WARN_MS = 10.0;", self.java)
        self.assertEqual(D.LOOP_MS, 20.0)

    def test_the_library_does_not_say_its_start(self):
        """The first window is the code starting: 21 to 31 ms in every real session, and it used up the minute."""
        body = self.java[self.java.index("private void loopReport(double now)"):self.java.index("/** Call every robot loop")]
        self.assertIn("if (loopStarted && avgMs > LOOP_WARN_MS && now - loopSaidS >= LOOP_SAY_EVERY_S) {", body)
        self.assertLess(body.index("DriverStation.reportWarning(sb.toString(), false);"), body.index("loopStarted = true;"))
        self.assertLess(body.index("loopStarted = true;"), body.index("java.util.Arrays.fill(loopNs, 0L);"))

    def test_its_numbers_have_a_dot_on_any_roborio(self):
        body = self.java[self.java.index("private void loopReport(double now)"):self.java.index("/** Call every robot loop")]
        self.assertEqual(body.count("String.format(Locale.ROOT,"), 2)
        self.assertNotIn("String.format(\n", body)


class Reads(unittest.TestCase):
    def test_what_it_said_while_the_robot_ran(self):
        self.assertEqual(said([(0.4, STARTING), (95.0, RUNNING)]), ONE)

    def test_what_it_said_as_the_code_started_is_left_out(self):
        self.assertIsNone(said([(0.4, STARTING), (17.0, START)]))
        self.assertIsNone(D._told([(0.4, STARTING), (17.0, START)]), "and nothing else was said")
        self.assertEqual(said([(0.4, STARTING), (17.0, START), (95.0, RUNNING)]), ONE)

    def test_just_past_the_start_counts(self):
        self.assertIsNone(said([(0.4, STARTING), (0.4 + D.LIBRARY_START_S - 0.1, RUNNING)]))
        self.assertEqual(said([(0.4, STARTING), (0.4 + D.LIBRARY_START_S, RUNNING)]), ONE)

    def test_a_program_that_starts_again_starts_the_wait_again(self):
        self.assertEqual(said([(0.4, STARTING), (95.0, RUNNING), (200.0, STARTING), (217.0, START)])["times"], 1)

    def test_a_log_with_no_start_line_counts_from_its_first_line(self):
        """A match log's console doesn't keep WPILib's start line."""
        self.assertIsNone(said([(3.0, "anything the code printed"), (20.0, START)]))
        self.assertEqual(said([(3.0, "anything the code printed"), (95.0, RUNNING)]), ONE)

    def test_the_driver_station_keeps_a_warning_twice(self):
        twice = [(0.4, STARTING), (95.0, "Warning at frc.lib.slothtune.SlothTune.loopReport(SlothTune.java:1631): " + RUNNING),
                 (95.0, RUNNING)]
        self.assertEqual(said(twice)["times"], 1)
        self.assertEqual(said(twice + [(155.0, RUNNING)])["times"], 2, "the same words a minute later are said again")

    def test_the_middle_and_the_worst_and_the_parts_over_every_report(self):
        got = said([(0.4, STARTING),
                    (95.0, line(10.2, ("motor data", 3.0), ("motor guard", 2.0), ("AdvantageKit", 1.9), ("live data", 1.5), ("gains", 0.4))),
                    (160.0, line(12.1, ("motor data", 3.6), ("tests", 3.0), ("motor guard", 2.4), ("AdvantageKit", 2.0), ("live data", 1.0))),
                    (230.0, line(10.6, ("motor data", 3.0), ("motor guard", 2.2), ("AdvantageKit", 1.8), ("live data", 1.5), ("gains", 0.4)))])
        self.assertEqual((got["times"], got["ms"], got["max_ms"]), (3, 10.6, 12.1))
        self.assertEqual(got["parts"], [{"name": "motor data", "ms": 3.2}, {"name": "motor guard", "ms": 2.2},
                                        {"name": "AdvantageKit", "ms": 1.9}])

    def test_a_part_named_once_counts_as_nothing_the_other_times(self):
        got = said([(0.4, STARTING),
                    (95.0, line(10.2, ("motor data", 3.0), ("motor guard", 2.0), ("tests", 6.0))),
                    (160.0, line(10.2, ("motor data", 3.0), ("motor guard", 2.0), ("gains", 0.4))),
                    (230.0, line(10.2, ("motor data", 3.0), ("motor guard", 2.0), ("gains", 0.4)))])
        self.assertEqual(got["parts"][0], {"name": "motor data", "ms": 3.0})
        self.assertIn({"name": "tests", "ms": 2.0}, got["parts"])

    def test_a_match_logs_console_keeps_it_too(self):
        self.assertIn("library_loop", D.CONSOLE_TOLD)
        self.assertEqual(D.told_from_console([(3.0, "anything"), (95.0, RUNNING)]), {"library_loop": ONE})


class Finding(unittest.TestCase):
    def test_it_is_a_warning_in_the_librarys_own_words(self):
        f = found([(0.4, STARTING), (95.0, RUNNING)])["dslog-library-loop"]
        self.assertEqual((f["kind"], f["level"]), ("library_loop", "warn"))
        self.assertEqual(f["title"], "Sloth Tune's own library took 10.6 ms of the robot's 20 ms loop")
        for words in ("In the last session, Sloth Tune's robot library said so itself, 1 time: its own call averaged "
                      "10.6 ms a loop over five seconds, most in motor data (2.8 ms), motor guard (2.1 ms) and "
                      "AdvantageKit (1.6 ms).", "over 10 ms, at most once a minute",
                      "this tool's time, not the robot code's", "ten times a second, not every loop",
                      "py -3.12 tools/slothtune robot deploy --project <robot>", "it is Sloth Tune's to fix"):
            self.assertIn(words, f["why"])
        self.assertEqual(f["parts"], [{"sub": None, "count": 1, "text": "Sloth Tune's library: " + D.library_loop_words(ONE)}])

    def test_the_worst_is_said_when_there_was_more_than_one(self):
        f = found([(0.4, STARTING), (95.0, RUNNING), (160.0, line(12.1, ("motor data", 3.6)))])["dslog-library-loop"]
        self.assertIn("said so itself, 2 times: its own call averaged 12.1 ms a loop over five seconds, most in", f["why"])
        three = found([(0.4, STARTING), (95.0, RUNNING), (160.0, line(12.1, ("motor data", 3.6))), (230.0, RUNNING)])["dslog-library-loop"]
        self.assertIn("averaged 10.6 ms a loop over five seconds (12.1 ms at worst)", three["why"])
        self.assertEqual(three["parts"][0]["count"], 3)

    def test_a_start_alone_is_no_finding(self):
        self.assertNotIn("dslog-library-loop", found([(0.4, STARTING), (17.0, START)]))


class LinkCheck(unittest.TestCase):
    def by(self, seconds, overruns, *more):
        events = [(0.4, STARTING)] + [(40.0 + i, OVERRUN) for i in range(overruns)] + list(more)
        return {c["id"]: c for c in D.checks(summary(log_of((seconds, "disabled", {})), events))}

    def test_overruns_are_so_many_a_minute(self):
        self.assertEqual(self.by(300, 3)["dslog-overrun"]["title"], "The robot code overran its 20 ms loop 3 times (0.6 a minute)")
        self.assertEqual(self.by(300, 110)["dslog-overrun"]["title"], "The robot code overran its 20 ms loop 110 times (22 a minute)")
        self.assertEqual(self.by(300, 1)["dslog-overrun"]["title"], "The robot code overran its 20 ms loop 1 time (0.2 a minute)")

    def test_a_short_session_or_a_rare_one_has_only_the_count(self):
        self.assertEqual(self.by(50, 3)["dslog-overrun"]["title"], "The robot code overran its 20 ms loop 3 times")
        self.assertEqual(self.by(1500, 1)["dslog-overrun"]["title"], "The robot code overran its 20 ms loop 1 time")
        self.assertEqual(self.by(300, 0)["dslog-overrun"]["title"], "The robot code kept its 20 ms loop")

    def test_the_overrun_check_says_whose_time_it_was(self):
        c = self.by(300, 20, (95.0, RUNNING))
        self.assertEqual(c["dslog-library-loop"]["level"], "warn")
        self.assertIn("Sloth Tune's own library said it took 10.6 ms of each loop in this session (its own line here): "
                      "start with that. What is left after it is the robot code's. Look for work that blocks the loop",
                      c["dslog-overrun"]["why"])

    def test_it_blames_nobody_else(self):
        c = self.by(300, 20)
        self.assertNotIn("dslog-library-loop", c)
        self.assertNotIn("Sloth Tune", c["dslog-overrun"]["why"])
        self.assertIn("catches up. Look for work that blocks the loop", c["dslog-overrun"]["why"])


class AfterTheMatch(unittest.TestCase):
    def got(self, *events):
        ds = [(1000.0 * (i + 1), session("abcdef"[i], told=D._told(e) if e else None)) for i, e in enumerate(events)]
        return PM.ds_only(9990, 5, list(reversed(ds)))

    def test_it_is_a_row_that_counts_what_the_library_said(self):
        both = [(0.4, STARTING), (95.0, RUNNING), (160.0, RUNNING)]
        row = {x["kind"]: x for x in self.got(both, both[:2], None)["issues"]}["library_loop"]
        self.assertEqual((row["title"], row["level"], row["counts"], row["symptom"]),
                         ("Sloth Tune's own library took over half of the robot's loop time", "warn", [2, 1, 0], "jerky"))
        self.assertEqual(row["evidence"][0]["items"][0]["text"], "Sloth Tune's library: " + D.library_loop_words(ONE))

    def test_a_start_alone_is_no_row_and_it_is_said_clean(self):
        got = self.got([(0.4, STARTING), (17.0, START)], None)
        self.assertNotIn("library_loop", {x["kind"] for x in got["issues"]})
        self.assertIn("Sloth Tune's own library taking over half of the robot's loop: it didn't say so in 2 sessions", got["clean"])

    def test_its_words_and_causes(self):
        cat = PM.CATALOG["library_loop"]
        self.assertEqual([c["likely"] for c in cat["causes"]], ["common", "less common", "rare"])
        self.assertIn("Deploy the robot with this version of Sloth Tune", cat["causes"][0]["fix"])
        self.assertIn("this tool's time, not the robot code's", cat["what"])
        self.assertIn(cat["symptom"], diagnose.BY_ID)

    def test_reads_kept_from_before_are_read_again(self):
        self.assertGreaterEqual(PM.READ_VERSION, 12)

    def test_the_robots_last_log_says_it_too(self):
        read = {"name": "m1.wpilog", "label": "Match 1", "duration_s": 150.0, "events": [],
                "told": D.told_from_console([(3.0, "anything"), (95.0, RUNNING)])}
        c = {x["id"]: x for x in PM.log_checks(read)}["robotlog-library-loop"]
        self.assertEqual((c["level"], c["title"]), ("warn", "Sloth Tune's own library took 10.6 ms of the robot's 20 ms loop"))


class Troubleshoot(unittest.TestCase):
    def test_it_answers_the_loop_check(self):
        f = found([(0.4, STARTING), (95.0, RUNNING)])["dslog-library-loop"]
        net = {"checks": [{"id": f["id"], "level": f["level"], "title": f["title"]}]}
        c = next(x for x in diagnose.evaluate("jerky", net=net)["checks"] if x["short"] == "No loop overruns")
        self.assertEqual((c.get("suggest"), c.get("suggest_by"), c["evidence"]),
                         ("no", "net", ["Sloth Tune's own library took 10.6 ms of the robot's 20 ms loop"]))

    def test_the_robots_last_log_answers_it_too(self):
        auto = diagnose._named("jerky", "No loop overruns")["auto"]["net"]
        self.assertIn("dslog-library-loop", auto)
        self.assertIn("robotlog-library-loop", auto)


if __name__ == "__main__":
    unittest.main()
