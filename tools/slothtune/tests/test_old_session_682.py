"""Decision 682: a Driver Station session from an earlier day says what was wrong then, not what is wrong now.

The network check reads the newest Driver Station session on the laptop that reached a robot, however old.
With the robot away for three weeks, today's check failed two checks from a session 22 days old, and the
walk opened with "The tool found: not fine" for a robot nobody had seen since. It is worst when the robot
won't connect: today's session never reached it, so the check falls back to the last one that did. Now a
session that ended more than 12 hours ago fails nothing and passes nothing: a failure then is a warning with
its age in the line, and a pass then says nothing."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from slothtune import diagnose, dslog as D
from slothtune.tests.test_dslog import dslog_bytes
from slothtune.tests.test_no_code_486 import log_of, never, recs, rio, summary

NOW = 1_800_000_000.0
HOUR, DAY = 3600.0, 86400.0
NEVER_STARTED = "The robot code never finished starting: 260 s of No Robot Code in the Driver Station's log"


def at(age_s, log=None):
    """A session's summary that ended ``age_s`` ago: one where the code never started, unless a log is given."""
    return dict(summary(log or never(260)), ended=NOW - age_s)


def by(s):
    return {c["id"]: c for c in D.checks(s, now=NOW)}


class Words(unittest.TestCase):
    def test_hours_for_two_days_then_days(self):
        self.assertEqual([D.ago_words(x) for x in (13 * HOUR, 47 * HOUR, 49 * HOUR, 22 * DAY)],
                         ["13 hours ago", "47 hours ago", "2 days ago", "22 days ago"])

    def test_only_a_session_from_an_earlier_day_has_an_age(self):
        self.assertEqual(D.OLD_SESSION_S, 12 * HOUR)
        for age in (0, HOUR, 11.9 * HOUR, -5 * HOUR):
            self.assertEqual(D.aged({"ended": NOW - age}, NOW), "", age)
        self.assertEqual(D.aged({"ended": NOW - 12.4 * HOUR}, NOW), "12 hours ago")
        self.assertEqual(D.aged({"ended": NOW - 22 * DAY}, NOW), "22 days ago")

    def test_a_session_with_no_time_is_judged_as_it_is(self):
        """A log a person names on the command line: they asked what that one says."""
        self.assertEqual(D.aged(summary(never(260)), NOW), "")
        self.assertEqual(D.aged(None, NOW), "")
        self.assertEqual(D.checks(summary(never(260)), now=NOW), D.checks(summary(never(260))))


class Checks(unittest.TestCase):
    def test_a_failure_from_today_still_fails(self):
        c = by(at(2 * HOUR))["dslog-no-code"]
        self.assertEqual((c["level"], c["title"]), ("fail", NEVER_STARTED))
        self.assertNotIn("then", c)

    def test_a_failure_from_an_earlier_day_is_a_warning_with_its_age(self):
        c = by(at(22 * DAY))["dslog-no-code"]
        self.assertEqual((c["level"], c["then"], c["old"]), ("warn", "fail", "22 days ago"))
        self.assertEqual(c["title"], NEVER_STARTED + " (22 days ago)")
        self.assertTrue(c["why"].endswith("This is from the newest Driver Station session on this laptop that reached a robot, "
                                          "22 days ago. It says what happened then: the robot may have been changed since."))
        self.assertTrue(c["why"].startswith("In the session 2026_12_07 17_30_56 Mon, "), "what it found is still said in full")

    def test_what_was_fine_then_says_nothing_now(self):
        good = log_of(*rio(15), (60, "disabled", {}), (12, "teleop", {}))      # driven: 685
        fresh, old = by(at(HOUR, good)), by(at(3 * DAY, good))
        fine = [i for i, c in fresh.items() if c["level"] == "ok"]
        self.assertIn("dslog-drops", fine)
        self.assertIn("dslog-brownout", fine)
        for i in fine:
            self.assertEqual((old[i]["level"], old[i]["then"]), ("info", "ok"), i)
            self.assertTrue(old[i]["title"].endswith(" (3 days ago)"), old[i]["title"])
        self.assertFalse([c for c in old.values() if c["level"] in ("ok", "fail")], "an earlier day passes nothing and fails nothing")

    def test_every_check_of_an_old_session_carries_its_age(self):
        fresh, old = by(at(HOUR)), by(at(22 * DAY))
        self.assertEqual(list(fresh), list(old), "the same checks, in the same order")
        for i, c in old.items():
            self.assertEqual(c["title"], fresh[i]["title"] + " (22 days ago)")
            self.assertEqual(c["level"], {"fail": "warn", "ok": "info"}.get(fresh[i]["level"], fresh[i]["level"]), i)


class TheNewestSession(unittest.TestCase):
    NAME = "2026_10_17 10_05_33 Sat"

    def latest(self, age_s):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, self.NAME + ".dslog")
            with open(path, "wb") as fh:
                fh.write(dslog_bytes(recs(*rio(260))))
            if age_s:
                os.utime(path, (time.time() - age_s,) * 2)
            return D.latest_summary([d])

    def test_it_carries_when_it_was_last_written(self):
        s = self.latest(0)
        self.assertAlmostEqual(s["ended"], time.time(), delta=120)
        self.assertEqual(D.aged(s), "")
        self.assertEqual({c["id"]: c["level"] for c in D.checks(s)}["dslog-no-code"], "fail")

    def test_one_from_three_weeks_ago_fails_nothing(self):
        s = self.latest(22 * DAY)
        self.assertAlmostEqual(s["ended"], time.time() - 22 * DAY, delta=120)
        got = {c["id"]: c for c in D.checks(s)}
        self.assertEqual(got["dslog-no-code"]["level"], "warn")
        self.assertTrue(got["dslog-no-code"]["title"].endswith(" (22 days ago)"))


class Troubleshoot(unittest.TestCase):
    def check(self, s, symptom="no_robot_code", short="Robot code running"):
        net = {"checks": D.checks(s, now=NOW)}
        return next(x for x in diagnose.evaluate(symptom, net=net)["checks"] if x["short"] == short)

    def test_today_the_tool_finds_it(self):
        c = self.check(at(HOUR))
        self.assertEqual((c.get("auto_answer"), c["evidence"]), ("no", [NEVER_STARTED]))

    def test_three_weeks_on_the_person_answers_with_the_age_in_front_of_them(self):
        c = self.check(at(22 * DAY))
        self.assertNotIn("auto_answer", c, "the tool does not name a cause from a robot nobody has seen in three weeks")
        self.assertEqual((c.get("suggest"), c.get("suggest_by"), c["net"]), ("no", "net", "said"))
        self.assertEqual(c["evidence"], [NEVER_STARTED + " (22 days ago)"])
        self.assertEqual(c["suggest_old"], "22 days ago", "the page asks whether it is still so")

    def test_a_warning_from_today_is_not_marked_old(self):
        slow = log_of(*rio(45), (20, "disabled", {}))
        fresh, old = self.check(at(HOUR, slow)), self.check(at(22 * DAY, slow))
        self.assertEqual((fresh.get("suggest"), fresh.get("suggest_old")), ("no", None))
        self.assertEqual((old.get("suggest"), old.get("suggest_old")), ("no", "22 days ago"))

    def test_a_line_from_today_beside_an_old_one_keeps_the_usual_words(self):
        old = D.checks(at(22 * DAY), now=NOW)
        mixed = {"checks": old + [{"id": "robot-code", "level": "warn", "title": "The robot code is not answering"}]}
        asks = diagnose._named("no_robot_code", "Robot code running")["auto"]["net"]
        other = next(x for x in asks if x != "dslog-no-code")
        mixed["checks"][-1]["id"] = other
        c = next(x for x in diagnose.evaluate("no_robot_code", net=mixed)["checks"] if x["short"] == "Robot code running")
        self.assertEqual(c.get("suggest"), "no")
        self.assertNotIn("suggest_old", c)
        self.assertEqual(len(c["evidence"]), 2)

    def test_no_brownout_three_days_ago_does_not_pass_the_battery_now(self):
        good = log_of(*rio(15), (60, "disabled", {}), (12, "teleop", {}))      # driven: 685
        self.assertIn("dslog-brownout", diagnose._named("comms_drops", "Battery holds under load")["auto"]["net"])
        fresh = self.check(at(HOUR, good), "comms_drops", "Battery holds under load")
        old = self.check(at(3 * DAY, good), "comms_drops", "Battery holds under load")
        self.assertEqual((fresh.get("suggest"), fresh["net"]), ("yes", "said"))
        self.assertNotIn("suggest", old)
        self.assertEqual(old["net"], "quiet", "answer it by looking")

    def test_the_board_of_what_is_wrong_now_leaves_it_out(self):
        def titles(s):
            return [e for g in diagnose.sweep(net={"checks": D.checks(s, now=NOW)}) for e in g["evidence"]]
        self.assertIn(NEVER_STARTED, titles(at(HOUR)))
        self.assertFalse([t for t in titles(at(22 * DAY)) if t.startswith(NEVER_STARTED)])


WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")
KNOWN = ("const esc = s => String(s), findingFixesHtml = () => '', WHO_SAYS = {}, App = { connected: () => false };\nlet current = null, answers = [];\n"
         + JS[JS.index("  const agoShort = s =>"):JS.index("  // Decision 394: what the test this check asks for said")]
         + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([k, a]) => { answers = [a]; return knownHtml(k, 0); })));")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Page(unittest.TestCase):
    def known(self, *cases):
        out = subprocess.run(["node", "-e", KNOWN, json.dumps(list(cases))], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_walk_asks_whether_it_is_still_so(self):
        k = {"suggest": "no", "suggest_by": "net", "suggest_old": "22 days ago", "net": "said", "auto": {"net": ["dslog-no-code"]},
             "evidence": [NEVER_STARTED + " (22 days ago)"]}
        asked, fixing = self.known([k, None], [k, "no"])
        self.assertEqual(asked, '<div class="ts-note warn" data-tip="trouble.found-then" data-quiet><b>22 days ago, the logs '
                                f'showed this. Is it still so?</b><span>{NEVER_STARTED}</span></div>')
        self.assertNotIn("if you agree", asked, "nobody can agree with a robot of three weeks ago")
        self.assertIn("<b>22 days ago, the logs showed this:</b>", fixing)
        self.assertNotIn("Is it still so", fixing, "on the fix step the answer is given")

    def test_hours_start_with_a_capital_and_today_keeps_its_words(self):
        old = {"suggest": "no", "suggest_by": "net", "suggest_old": "13 hours ago", "evidence": ["A (13 hours ago)", "B"]}
        today = {"suggest": "no", "suggest_by": "net", "evidence": ["A"]}
        then, now = self.known([old, None], [today, None])
        self.assertIn("<b>13 hours ago, the logs showed this. Is it still so?</b><span>A; B</span>", then)
        self.assertIn("<b>The network check has a warning here:</b><span>A</span><span>Press No if you agree.</span>", now)


if __name__ == "__main__":
    unittest.main()
