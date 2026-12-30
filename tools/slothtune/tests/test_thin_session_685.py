"""Decision 685: a session that could not have shown the fault does not pass the check.

Twelve seconds with the robot, never enabled, read as "No brownout" and "No dropped link", and the walk said
"The network check found this fine" on a check about the battery while driving. It matters most after a fix:
the robot is switched on again, the Driver Station starts a new log, and "I did the fix" read ten quiet
seconds as fine now. A battery sags when the motors pull on it; a loose connection drops now and then."""

import json
import shutil
import subprocess
import unittest

from slothtune import diagnose, dslog as D
from slothtune.tests.test_no_code_486 import log_of, rio, summary
from slothtune.tests.test_old_session_682 import KNOWN

NOW = 1_800_000_000.0
QUIET = log_of(*rio(2), (12, "disabled", {}))                           # just switched on
STILL = log_of(*rio(2), (300, "disabled", {}))                          # five minutes, never enabled
BRIEF = log_of(*rio(2), (60, "disabled", {}), (4, "teleop", {}))        # enabled for a moment
DRIVEN = log_of(*rio(2), (60, "disabled", {}), (12, "teleop", {}))      # driven
NEVER = "No brownout, but the robot was never enabled (lowest 12.5 V)"


def by(log, **more):
    return {c["id"]: c for c in D.checks(dict(summary(log), **more), now=NOW)}


class Checks(unittest.TestCase):
    def test_the_two_numbers(self):
        self.assertEqual((D.SHOWS_LOAD_S, D.SHOWS_LINK_S), (10.0, 60.0))

    def test_a_battery_nothing_pulled_on_is_not_cleared(self):
        for log, title in ((QUIET, NEVER), (STILL, NEVER), (BRIEF, "No brownout, but the robot was enabled for only 4 s (lowest 12.5 V)")):
            c = by(log)["dslog-brownout"]
            self.assertEqual((c["level"], c["title"], c.get("thin")), ("info", title, True))
            self.assertIn("Drive the robot, then check again.", c["why"])

    def test_a_driven_robot_that_held_is_cleared_as_before(self):
        c = by(DRIVEN)["dslog-brownout"]
        self.assertEqual((c["level"], c["title"]), ("ok", "No brownout (lowest 12.5 V)"))
        self.assertNotIn("thin", c)

    def test_a_brownout_is_a_brownout_however_short_the_session(self):
        s = dict(summary(QUIET), brownouts=1, min_volts=6.2)
        c = {x["id"]: x for x in D.checks(s)}["dslog-brownout"]
        self.assertEqual((c["level"], c["title"]), ("fail", "Browned out 1 time (lowest 6.2 V)"))

    def test_a_link_seen_for_seconds_is_not_cleared(self):
        c = by(QUIET)["dslog-drops"]
        self.assertEqual((c["level"], c.get("thin")), ("info", True))
        self.assertEqual(c["title"], "No dropped link in 12 s with the robot: too short to say it holds")
        self.assertIn("under 60 s clears nothing", c["why"])

    def test_a_link_that_held_a_minute_is_cleared_as_before(self):
        for log in (STILL, DRIVEN):
            c = by(log)["dslog-drops"]
            self.assertEqual((c["level"], c["title"]), ("ok", "No dropped link in the Driver Station's log"))
            self.assertNotIn("thin", c)

    def test_an_old_session_keeps_the_reason_with_its_age(self):
        c = by(QUIET, ended=NOW - 3 * 86400.0)["dslog-brownout"]
        self.assertEqual((c["level"], c["thin"], c["title"]), ("info", True, NEVER + " (3 days ago)"))


class Troubleshoot(unittest.TestCase):
    def battery(self, log):
        net = {"checks": D.checks(summary(log))}
        return next(x for x in diagnose.evaluate("comms_drops", net=net)["checks"] if x["short"] == "Battery holds under load")

    def test_ten_quiet_seconds_after_a_fix_are_not_fine_now(self):
        k = self.battery(QUIET)
        self.assertNotIn("suggest", k, "it was read as 'The network check found this fine'")
        self.assertEqual((k["net"], k["net_thin"]), ("quiet", [NEVER]))

    def test_driven_and_holding_is_still_a_suggestion_of_fine(self):
        k = self.battery(DRIVEN)
        self.assertEqual((k.get("suggest"), k.get("suggest_by"), k["net"]), ("yes", "net", "said"))
        self.assertNotIn("net_thin", k)

    def test_a_check_with_another_line_that_speaks_does_not_say_cant(self):
        thin = D.checks(summary(QUIET))
        radio = {"id": "robotlog-radio", "level": "ok", "title": "The radio answered the roboRIO all through the robot's last log", "group": "x", "why": ""}
        k = next(x for x in diagnose.evaluate("comms_drops", net={"checks": thin + [radio]})["checks"] if x["short"] == "Radio power, Ethernet tight")
        self.assertEqual((k.get("suggest"), k["net"]), ("yes", "said"))
        self.assertNotIn("net_thin", k)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Page(unittest.TestCase):
    def test_the_walk_says_why_it_cant_say(self):
        thin = {"net": "quiet", "net_thin": [NEVER], "auto": {"net": ["dslog-brownout"]}}
        plain = {"net": "quiet", "auto": {"net": ["dslog-brownout"]}}
        out = subprocess.run(["node", "-e", KNOWN, json.dumps([[thin, None], [plain, None], [thin, "no"]])], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        said, quiet, fixing = json.loads(out.stdout)
        self.assertEqual(said, f'<div class="ts-note" data-tip="trouble.net-thin" data-quiet><span><b>The network check can\'t say yet.</b> {NEVER}.</span></div>')
        self.assertIn("had nothing to say on this one", quiet)
        self.assertEqual(fixing, "", "the fix step shows only what was found")


if __name__ == "__main__":
    unittest.main()
