"""Decision 679: a network check from an hour ago does not answer for the robot now.

What the network check found was kept until the app closed and answered checks all day: a check made while
the robot still answered called "the robot answers" fine an hour and a half later, on the very problem "The
Driver Station shows no communications". It answers only when it ran no more than NET_FRESH_S before the walk
was opened, or during the walk; an older one counts as not run, and the page says how old it is."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog as CL, diagnose as D, server, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")
SID = "no_comms"
PING = "Robot answers at 10.TE.AM.2"
NET = {"checks": [{"id": "robot-ping", "level": "ok", "title": "The robot answers"}]}
MIN = 60.0


class FreshTest(unittest.TestCase):
    def setUp(self):
        self.now = time.time()
        for name, value in (("netcheck_last", NET), ("netcheck_at", None), ("case", None)):
            p = mock.patch.object(server.S, name, value)
            p.start()
            self.addCleanup(p.stop)

    def ran(self, ago, walk=None, symptom=SID):
        server.S.netcheck_at = self.now - ago
        server.S.case = {"id": "c", "symptom": symptom, "since": self.now - walk} if walk is not None else None
        net, old = server._net_evidence(SID)
        return net is NET, old

    def test_the_wait_is_minutes_not_hours(self):
        self.assertGreaterEqual(D.NET_FRESH_S, 5 * MIN, "long enough to run it on Get connected and walk over")
        self.assertLessEqual(D.NET_FRESH_S, 30 * MIN, "a check from earlier in the meeting is about another moment")

    def test_none_run_and_one_with_no_time(self):
        with mock.patch.object(server.S, "netcheck_last", None):
            self.assertEqual(server._net_evidence(SID), (None, None))
        self.assertEqual(server._net_evidence(SID), (NET, None), "a result with no time on it is taken as it was before")

    def test_a_recent_one_answers_and_an_old_one_says_how_old(self):
        self.assertEqual(self.ran(5 * MIN), (True, None))
        fresh, old = self.ran(D.NET_FRESH_S + 5 * MIN)
        self.assertFalse(fresh)
        self.assertAlmostEqual(old, D.NET_FRESH_S + 5 * MIN, delta=5.0)

    def test_one_made_shortly_before_the_walk_holds_for_the_whole_walk(self):
        self.assertEqual(self.ran(D.NET_FRESH_S + 5 * MIN, walk=10 * MIN), (True, None), "it was 10 minutes old when the walk opened")
        self.assertEqual(self.ran(240 * MIN, walk=235 * MIN), (True, None), "however long the walk takes")

    def test_one_made_during_the_walk_holds(self):
        self.assertEqual(self.ran(50 * MIN, walk=60 * MIN), (True, None))

    def test_one_from_long_before_the_walk_does_not(self):
        fresh, old = self.ran(10 * MIN + D.NET_FRESH_S + 5 * MIN, walk=10 * MIN)
        self.assertFalse(fresh)
        self.assertGreater(old, D.NET_FRESH_S)

    def test_another_problems_walk_is_not_this_ones(self):
        self.assertFalse(self.ran(D.NET_FRESH_S + 5 * MIN, walk=10 * MIN, symptom="camera")[0])

    def test_the_check_says_when_it_ran_and_the_walk_when_it_opened(self):
        src = (Path(server.__file__)).read_text(encoding="utf-8")
        self.assertIn("    S.netcheck_last = r\n    S.netcheck_at = time.time()\n", src.replace("\r\n", "\n"))
        self.assertIn('"since": mine.get("since") or time.time()}', src)


class WiredTest(unittest.TestCase):
    @needs_robots
    def test_through_the_real_problem_page(self):
        tmp = tempfile.mkdtemp(prefix="st-679-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        dst = os.path.join(tmp, "Robo")
        shutil.copytree(os.path.join(ROBOTS, "Peashooter", "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
        bad = {"checks": [{"id": "robot-ping", "level": "fail", "title": "No answer from the robot"}]}
        for p in (mock.patch.object(CL, "CASES", os.path.join(tmp, "data", "trouble_cases.jsonl")),
                  mock.patch.object(server, "_keeps_cases", lambda: True), mock.patch.object(server.S, "project", yagslcfg.Project(dst)),
                  mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "case", None),
                  mock.patch.object(server.S, "case_left", None), mock.patch.object(server.S, "case_since", None),
                  mock.patch.object(server.S, "flags", []), mock.patch.object(server.S, "netcheck_last", bad),
                  mock.patch.object(server.S, "netcheck_at", time.time() - 90 * MIN),
                  mock.patch.object(server.runs, "list_runs", lambda *a, **k: []), mock.patch.dict(server._DEPLOY, {"job": None})):
            p.start()
            self.addCleanup(p.stop)
        ping = lambda r: {k["short"]: k for k in r["ev"]["checks"]}[PING]   # noqa: E731
        r = server.api_trouble_case({"action": "open", "symptom": SID})
        self.assertEqual((ping(r).get("auto_answer"), ping(r)["net"]), (None, "unrun"), "an hour and a half old: it is not an answer")
        self.assertAlmostEqual(r["ev"]["net_ago"], 90 * MIN, delta=10)
        self.assertEqual([e for e in r["case"]["entries"] if e["kind"] == "answer"], [], "and nothing goes on the record as found")
        self.assertGreater(server.S.case["since"], time.time() - 5)
        # Run now, as "Check the networks first" does: it answers, and keeps answering for this walk.
        server.S.netcheck_at = time.time()
        r = server.api_trouble_case({"action": "recheck", "symptom": SID})
        self.assertEqual((ping(r)["auto_answer"], ping(r)["net"]), ("no", "said"))
        self.assertNotIn("net_ago", r["ev"])
        server.S.case["since"] -= 120 * MIN
        server.S.netcheck_at -= 110 * MIN
        r = server.api_trouble_case({"action": "recheck", "symptom": SID})
        self.assertEqual(ping(r)["auto_answer"], "no", "made during the walk: two hours on it is still this walk's evidence")


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


def node(script, arg="null"):
    out = subprocess.run(["node", "-e", script, arg], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


AGO = cut("  const agoShort = s =>", "  function knownHtml(k, i) {")
KNOWN = ("const esc = s => String(s), findingFixesHtml = () => '', WHO_SAYS = {}, answers = [], App = { connected: () => false };\nlet current = null;\n"
         + cut("  const agoShort = s =>", "  // Decision 394: what the test this check asks for said")
         + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([k, ev]) => { current = ev; return knownHtml(k, 0); })));")
OFFER = (AGO + "function offer(c) {\n  const n = c.checks.length;\n"
         + cut('    const net = c.checks.filter(k => k.net === "unrun"', "    const tool = no + yes ?")
         + "  return first;\n}\n"
           "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(offer)));")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PageTest(unittest.TestCase):
    def test_how_old_in_few_words(self):
        got = node(AGO + "console.log(JSON.stringify([20, 960, 2400, 5399, 5400, 7200, 12600].map(agoShort)));")
        self.assertEqual(got, ["1 min", "16 min", "40 min", "90 min", "2 h", "2 h", "4 h"])

    def test_a_check_says_how_old_the_last_run_is(self):
        k = {"net": "unrun", "auto": {"net": ["robot-ping"]}}
        old, own, never = node(KNOWN, json.dumps([[dict(k, action={"type": "netcheck"}), {"net_ago": 2400}], [k, {"net_ago": 7200}], [k, {}]]))
        self.assertIn('<span class="ts-first">The network check last ran 40 min ago: press Check the networks.</span>', old)
        self.assertIn('<span class="ts-first">The network check last ran 2 h ago. <button', own)
        self.assertIn(">Check the networks</button></span>", own)
        self.assertIn('<span class="ts-first">The network check has not run yet. <button', never)

    def test_the_first_page_offers_it_again_and_says_how_old(self):
        u = {"net": "unrun"}
        old, never = node(OFFER, json.dumps([{"checks": [u, u, {}], "net_ago": 2400}, {"checks": [u, u, {}]}]))
        self.assertIn(">Check the networks first</button> It checks 2 of them (last ran 40 min ago).</span>", old)
        self.assertIn(">Check the networks first</button> It checks 2 of them itself.</span>", never)


if __name__ == "__main__":
    unittest.main()
