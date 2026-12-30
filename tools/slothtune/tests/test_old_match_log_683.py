"""Decision 683: the robot's last match log from an earlier day says what was wrong then, as the Driver
Station's last session does (decision 682).

The network check reads the newest match log pulled off the robot: did its radio go quiet, did the roboRIO
restart, what did the robot code print. That log can be weeks old too, and it failed and passed today's
checks all the same. Now one from more than 12 hours ago fails nothing and passes nothing: a failure then is
a warning with its age in the line, a pass then says nothing."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests import test_console_told_477 as told477
from slothtune.tests.test_old_session_682 import KNOWN, at

NOW = 1_800_000_000.0


class Told:
    """The read 477's test uses: a match log whose console named a controller off the CAN bus."""
    READ = told477.Troubleshoot.READ


HOUR, DAY = 3600.0, 86400.0
LOST = {"kind": "radio_lost", "value": 3.0, "t": 40.0, "when": "0:40", "text": "The radio stopped answering for 3 s."}
TAIL = "This is from the newest match log off this robot on this laptop, 22 days ago. It says what happened then: the robot may have been changed since."


def read(age_s, **more):
    return dict(Told.READ, mtime=NOW - age_s, **more)


def by(r, have=None):
    return {c["id"]: c for c in PM.log_checks(r, have, now=NOW)}


class Checks(unittest.TestCase):
    def test_a_log_from_today_is_read_as_before(self):
        self.assertEqual(PM.log_checks(read(HOUR), now=NOW), PM.log_checks(Told.READ))
        self.assertEqual(PM.log_checks(read(HOUR, events=[LOST]), now=NOW), PM.log_checks(dict(Told.READ, events=[LOST])))

    def test_a_log_a_person_picked_is_judged_as_it_is(self):
        self.assertEqual(PM.log_checks(read(22 * DAY)), PM.log_checks(Told.READ), "no time to judge it against: no age")

    def test_three_weeks_on_it_fails_nothing_and_passes_nothing(self):
        fresh, old = by(read(HOUR, events=[LOST])), by(read(22 * DAY, events=[LOST]))
        self.assertEqual(list(fresh), list(old), "the same checks, in the same order")
        self.assertEqual(fresh["robotlog-radio"]["level"], "fail")
        for i, c in old.items():
            self.assertEqual(c["title"], fresh[i]["title"] + " (22 days ago)")
            self.assertEqual((c["then"], c["old"]), (fresh[i]["level"], "22 days ago"))
            self.assertEqual(c["level"], {"fail": "warn", "ok": "info"}.get(fresh[i]["level"], fresh[i]["level"]), i)
            self.assertTrue(c["why"].startswith(fresh[i]["why"]) and c["why"].endswith(TAIL), c["why"][-200:])
        self.assertEqual(old["robotlog-radio"]["level"], "warn")
        self.assertFalse([c for c in old.values() if c["level"] in ("ok", "fail")])

    def test_what_was_fine_then_says_nothing_now(self):
        quiet = dict(Told.READ, told=None, events=[], radio_answered=True)
        fresh = {c["id"]: c["level"] for c in PM.log_checks(dict(quiet, mtime=NOW - HOUR), now=NOW)}
        old = {c["id"]: c["level"] for c in PM.log_checks(dict(quiet, mtime=NOW - 3 * DAY), now=NOW)}
        fine = [i for i, level in fresh.items() if level == "ok"]
        self.assertEqual(sorted(fine), ["robotlog-radio", "robotlog-restart"], fresh)
        self.assertEqual({old[i] for i in fine}, {"info"})

    def test_a_robot_whose_clock_was_never_set_has_no_age(self):
        """Its log is stamped 1970 or 2000: "20,000 days ago" would be a lie, so it is judged as before."""
        never_set = dict(Told.READ, mtime=1_000_000.0, events=[LOST])
        self.assertEqual(PM.log_checks(never_set, now=NOW), PM.log_checks(dict(Told.READ, events=[LOST])))
        self.assertEqual(PM.log_checks(dict(Told.READ, events=[LOST], mtime=None), now=NOW), PM.log_checks(dict(Told.READ, events=[LOST])))

    def test_the_network_check_gives_it_the_time(self):
        src = (Path(PM.__file__).parent / "server.py").read_text(encoding="utf-8")
        self.assertIn("now=time.time())      # decision 683", src)


class Troubleshoot(unittest.TestCase):
    SHORT = "Radio power, Ethernet tight"

    def check(self, checks):
        return next(x for x in diagnose.evaluate("comms_drops", net={"checks": checks})["checks"] if x["short"] == self.SHORT)

    def test_the_check_reads_the_match_log(self):
        self.assertIn("robotlog-radio", diagnose._named("comms_drops", self.SHORT)["auto"]["net"])

    def test_today_the_tool_finds_it_and_three_weeks_on_it_asks(self):
        fresh = self.check(PM.log_checks(read(HOUR, events=[LOST]), now=NOW))
        old = self.check(PM.log_checks(read(22 * DAY, events=[LOST]), now=NOW))
        self.assertEqual(fresh.get("auto_answer"), "no")
        self.assertNotIn("auto_answer", old)
        self.assertEqual((old.get("suggest"), old.get("suggest_by"), old.get("suggest_old")), ("no", "net", "22 days ago"))
        self.assertTrue(old["evidence"][0].endswith(" (22 days ago)"))

    def test_two_logs_of_different_ages_keep_their_own(self):
        """The Driver Station's session and the match log, both old, not the same day."""
        drops = [{"id": "dslog-drops", "level": "warn", "title": "The link to the robot dropped 2 times (longest 1 s)", "why": "", "group": D.GROUP}]
        ds = [D.earlier(c, "20 days ago") for c in drops]
        both = self.check(ds + PM.log_checks(read(22 * DAY, events=[LOST]), now=NOW))
        self.assertEqual((both.get("suggest"), both.get("suggest_old")), ("no", "on earlier days"))
        self.assertEqual(len(both["evidence"]), 2)
        today = self.check(drops + PM.log_checks(read(22 * DAY, events=[LOST]), now=NOW))
        self.assertNotIn("suggest_old", today, "one line of it is from today: the usual words")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Page(unittest.TestCase):
    def test_lines_of_different_ages_keep_theirs_under_one_heading(self):
        k = {"suggest": "no", "suggest_by": "net", "suggest_old": "on earlier days", "evidence": ["A (20 days ago)", "B (22 days ago)"]}
        out = subprocess.run(["node", "-e", KNOWN, json.dumps([[k, None]])], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ['<div class="ts-note warn" data-tip="trouble.found-then" data-quiet><b>On earlier days, the logs '
                                                  'showed this. Is it still so?</b><span>A (20 days ago); B (22 days ago)</span></div>'])

    def test_the_words_name_no_one_log(self):
        js = (Path(PM.__file__).parent / "web" / "trouble.js").read_text(encoding="utf-8")
        self.assertIn('}, the logs showed this${fixing ? ":" : ". Is it still so?"}</b>', js)
        self.assertIsNotNone(at)    # 682's fixtures are this test's too


if __name__ == "__main__":
    unittest.main()
