"""Decision 690: what the network check finds after a fix is said to be since the fix.

Decision 687 keeps a line from before a fix from counting against it. This is the other half: a line that was
not there before the fix, from a network check that ran after it, is new. The page went back to "The tool
found: not fine", the same words as the first time, and a person could not tell the old log from the robot
now. It says "Since the fix, the tool found: not fine"."""

import json
import shutil
import subprocess
import unittest

from slothtune import diagnose, dslog as D
from slothtune.tests.test_old_session_682 import KNOWN

RADIO = "Radio power, Ethernet tight"
ONE = "The link to the robot dropped 1 time (longest 0.2 s), 1 while enabled"
TWO = "The link to the robot dropped 2 times (longest 0.2 s), 2 while enabled"
LOST = "The radio stopped answering the roboRIO 1 time in the robot's last log"


def net(*lines):
    return {"checks": [dict({"group": D.GROUP, "why": "", "level": "fail"}, **x) for x in lines]}


def radio(said, before=None):
    ev = diagnose.evaluate("comms_drops", net=said, net_before=before)
    i = next(n for n, k in enumerate(ev["checks"]) if k["short"] == RADIO)
    return i, ev["checks"][i]


I, _ = radio(net())


class Evaluate(unittest.TestCase):
    def test_with_no_fix_on_the_record_it_is_only_found(self):
        _, k = radio(net({"id": "dslog-drops", "title": ONE}))
        self.assertEqual(k["auto_answer"], "no")
        self.assertNotIn("since_fix", k)

    def test_a_line_that_was_not_there_before_the_fix_is_new(self):
        _, k = radio(net({"id": "dslog-drops", "title": TWO}), {I: {"ids": [], "ran": True}})
        self.assertEqual((k["auto_answer"], k["evidence"], k["since_fix"]), ("no", [TWO], True))

    def test_a_network_check_from_before_the_fix_finds_nothing_new(self):
        _, k = radio(net({"id": "dslog-drops", "title": ONE}), {I: {"ids": ["dslog-drops"], "ran": False}})
        self.assertNotIn("auto_answer", k)
        self.assertNotIn("since_fix", k)

    def test_one_old_line_and_one_new_one(self):
        _, k = radio(net({"id": "dslog-drops", "title": ONE}, {"id": "robotlog-radio", "title": LOST, "group": "The robot's last match"}),
                     {I: {"ids": ["dslog-drops"], "ran": True}})
        self.assertEqual((k["evidence"], k["since_fix"]), ([LOST], True), "only the new one is shown")

    def test_another_checks_fix_says_nothing_here(self):
        _, k = radio(net({"id": "dslog-drops", "title": TWO}), {I - 1: {"ids": [], "ran": True}})
        self.assertNotIn("since_fix", k)

    def test_what_the_files_or_the_robot_show_is_not_called_new(self):
        """They are read as they are now: 'the tool still finds it' is said for those, after the check again."""
        ev = diagnose.evaluate("comms_drops", net=net(), net_before={n: {"ids": [], "ran": True} for n in range(9)},
                               live=[{"id": x, "level": "fail", "title": "bad"} for k in diagnose.BY_ID["comms_drops"]["checks"]
                                     for x in (k.get("auto") or {}).get("live", [])])
        self.assertFalse([k["short"] for k in ev["checks"] if k.get("since_fix")])


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Page(unittest.TestCase):
    def test_the_page_says_it_is_since_the_fix(self):
        k = {"auto_answer": "no", "evidence": [TWO], "net": "said"}
        out = subprocess.run(["node", "-e", KNOWN, json.dumps([[k, "no"], [dict(k, since_fix=True), "no"]])],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        first, again = json.loads(out.stdout)
        self.assertIn(f"<b>The tool found: not fine.</b><span>{TWO}</span>", first)
        self.assertIn(f"<b>Since the fix, the tool found: not fine.</b><span>{TWO}</span>", again)


if __name__ == "__main__":
    unittest.main()
