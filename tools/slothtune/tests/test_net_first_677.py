"""Decision 677: the network check is offered before the checks it looks at are asked.

About sixty checks take their answer from the network check, which runs with no robot connected. Until it had
run, each of them said "Connect to the robot to check this automatically": to a person whose problem is that
the robot won't connect, and a third of them had no button for it. Now the problem's first page offers it in
one press, each such check says it has not run yet (with the button), and once it has run the page says what
came of it: an answer, or nothing to read, which is not the same as fine."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose as D

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


def by_short(ev):
    return {k["short"]: k for k in ev["checks"]}


class EvaluateTest(unittest.TestCase):
    def test_before_it_has_run_every_check_it_looks_at_says_so(self):
        asked = seen = 0
        for s in D.SYMPTOMS:
            for k in D.evaluate(s["id"])["checks"]:
                looks = bool((k.get("auto") or {}).get("net"))
                asked += looks
                seen += k.get("net") == "unrun"
                self.assertEqual(k.get("net"), "unrun" if looks else None, (s["id"], k.get("short")))
        self.assertEqual(asked, seen)
        self.assertGreaterEqual(asked, 50, "the network check answers a fifth of the catalog")

    def test_a_check_that_failed_to_run_has_not_run(self):
        ev = D.evaluate("no_comms", net={"error": "The check could not start."})
        # Decision 718: its first check is a look at the robot, which the network check has no word on.
        self.assertEqual([k.get("net") for k in ev["checks"]], [None] + ["unrun"] * 8)

    def test_after_it_ran_a_check_has_its_word_or_is_quiet(self):
        net = {"checks": [{"id": "ds-version", "level": "ok", "title": "The Driver Station is this season's"},
                          {"id": "ds-team", "level": "warn", "title": "The Driver Station's team number is 0"},
                          {"id": "robot-ping", "level": "fail", "title": "No answer from the robot"}]}
        got = by_short(D.evaluate("no_comms", net=net))
        year, team, ping = got["Driver Station this season's"], got["Driver Station team number"], got["Robot answers at 10.TE.AM.2"]
        self.assertEqual((year["net"], year.get("suggest"), year.get("suggest_by")), ("said", "yes", "net"))
        self.assertEqual((team["net"], team.get("suggest"), team.get("suggest_by")), ("said", "no", "net"))
        self.assertEqual((ping["net"], ping.get("auto_answer")), ("said", "no"))
        rest = [k for short, k in got.items() if k not in (year, team, ping) and (k.get("auto") or {}).get("net")]
        self.assertEqual(len(rest), 5)
        self.assertIsNone(got["Robot on, radio powered"].get("net"), "a look at the robot: the network check has no word on it")
        for k in rest:
            self.assertEqual(k["net"], "quiet", k["short"])
            self.assertFalse(k.get("auto_answer") or k.get("suggest"), "nothing to read is not the same as fine")

    def test_a_check_it_does_not_look_at_has_no_word_about_it(self):
        ev = D.evaluate("leds_dark", net={"checks": [{"id": "robot-ping", "level": "ok", "title": "The robot answers"}]})
        self.assertEqual({k.get("net") for k in ev["checks"]}, {None})

    def test_the_trimmed_note_keeps_its_facts(self):
        note = D.BY_ID["sim_ok_robot_wrong"]["note"]
        for fact in ("simulator never reads", "CAN ID", "inversion", "encoder offset", "gyro is mounted", "Only the real robot"):
            self.assertIn(fact, note)
        self.assertLessEqual(len(note), 150, "two lines on a laptop's first page, with the offer on it")


def node(script, arg="null"):
    out = subprocess.run(["node", "-e", script, arg], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


KNOWN = ("const esc = s => String(s), findingFixesHtml = () => '', WHO_SAYS = {}, answers = [];\nlet connected = false, current = null;\nconst App = { connected: () => connected };\n"
         + cut("  const agoShort = s =>", "  // Decision 394: what the test this check asks for said")
         + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([k, on]) => { connected = on; return knownHtml(k, 0); })));")
OFFER = ("function offer(c) {\n  const n = c.checks.length;\n"
         + cut('    const net = c.checks.filter(k => k.net === "unrun"', "    const tool = no + yes ?")
         + "  return first;\n}\n"
           "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(checks => offer({ checks }))));")
NET, BOTH = {"net": ["ds-version"]}, {"net": ["dslog-can-gone"], "monitor": ["can"]}


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PageTest(unittest.TestCase):
    def test_a_check_says_the_network_check_has_not_run(self):
        own, below, both, both_on, found = node(KNOWN, json.dumps([
            [{"net": "unrun", "auto": NET}, False],
            [{"net": "unrun", "auto": NET, "action": {"type": "netcheck"}}, False],
            [{"net": "unrun", "auto": BOTH}, False],
            [{"net": "unrun", "auto": BOTH}, True],
            [{"net": "unrun", "auto": NET, "auto_answer": "no", "evidence": ["The files say so"]}, False]]))
        self.assertIn("""<span class="ts-first">The network check has not run yet. <button class="btn small" data-act='{"type":"netcheck"}' """
                      """data-tip="net.check" data-quiet>Check the networks</button></span>""", own, "a check with no button for it gets one, in the line")
        self.assertIn("The network check has not run yet: press Check the networks.</span>", below)
        self.assertNotIn("<button", below, "its own button is under the question already")
        for html in (own, below, both, both_on):
            self.assertNotIn("Connect to the robot", html, "the network check needs no robot connected")
            self.assertIn('data-tip="trouble.net-first"', html)
            self.assertEqual(html.count("<span"), 1, "one line, as the hint it replaces was")
        # Decision 694: the box that said to connect first is gone (the Answer from row says it), so a check
        # the robot answers too is offered the network check with no robot, as any other.
        self.assertEqual(both, both_on)
        self.assertIn("The tool found: not fine.", found)
        self.assertNotIn("network check looks", found, "what was found comes first")

    def test_after_it_ran_a_quiet_check_says_so(self):
        quiet, quiet_on, both, both_on, said, robot = node(KNOWN, json.dumps([
            [{"net": "quiet", "auto": NET}, False], [{"net": "quiet", "auto": NET}, True],
            [{"net": "quiet", "auto": BOTH}, False], [{"net": "quiet", "auto": BOTH}, True],
            [{"net": "said", "auto": NET}, False], [{"auto": {"monitor": ["can"]}}, False]]))
        for html in (quiet, quiet_on):
            self.assertIn("The network check ran and had nothing to say on this one: answer it by looking.", html)
            self.assertNotIn("Connect to the robot", html)
        self.assertEqual(both, "", "the robot can still answer this one: the Answer from row says so (decision 694)")
        self.assertEqual(both_on, "")
        self.assertEqual(said, "", "its word shows as the check's evidence; and connecting would add nothing")
        self.assertEqual(robot, "", "a check only the robot answers: the Answer from row says so (decision 694)")

    def test_the_first_page_offers_it_once_and_then_says_what_came_of_it(self):
        u, q, s, plain = {"net": "unrun"}, {"net": "quiet"}, {"net": "said"}, {}
        some, every, found, ran, ran_all, silent, none = node(OFFER, json.dumps([
            [u, u, u, plain, plain], [u, u], [u, dict(u, auto_answer="no"), plain],
            [s, s, q, plain], [s, s], [q, q, plain], [plain, plain]]))
        self.assertIn("""<span class="ts-first"><button class="btn small" data-act='{"type":"netcheck"}' data-tip="net.check" data-quiet>Check the networks first</button> It checks 3 of them itself.</span>""", some)
        self.assertIn("It checks all 2 of them itself.", every)
        self.assertIn("It checks 1 of them itself.", found, "one the tool already found not fine is answered")
        self.assertEqual(ran, "<span>The network check ran: it has an answer for 2 of these.</span>")
        self.assertEqual(ran_all, "<span>The network check ran: it has an answer for all 2 of these.</span>")
        self.assertEqual(silent, "<span>The network check ran: nothing to say on these. Answer by looking.</span>")
        self.assertEqual(none, "")


class WiringTest(unittest.TestCase):
    def test_the_offer_is_in_what_comes_next(self):
        intro = cut("  function introHtml(c) {", "  // Decision 676: a case left open on an earlier day.")
        self.assertIn("the quickest and most likely first: ${esc(where)}.</span>${tool}${first}", intro)

    def test_its_line_is_no_taller_than_a_line_of_text(self):
        css = (WEB / "style.css").read_text(encoding="utf-8")
        self.assertIn(".ts-note .ts-first .btn { margin: -4px 4px -4px 0; }", css)

    def test_the_old_hint_no_longer_counts_the_network_check(self):
        known = cut("  function knownHtml(k, i) {", "  // Decision 394: what the test this check asks for said")
        self.assertNotIn("auto.monitor || auto.net || auto.live", known)
        # Decision 694: the hint itself is gone from the box: the Answer from row says it.
        self.assertNotIn("!App.connected()", known)

    def test_the_tips(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('  "trouble.net-first": ["', tips)
        self.assertIn('  "net.check": ["', tips)
        self.assertIn('data-tip="trouble.net-first"', JS)


if __name__ == "__main__":
    unittest.main()
