"""Decision 676: a problem picked up on a later day says so, and asks before it carries on.

A case left open is carried on when its problem is opened again (decision 464): the answers come back and the
walk opens on the next check. It did that without a word, so a student could land on check 4 of 9 with three
checks skipped on answers somebody gave days before, on a robot that may have been rewired since. A case last
worked more than PICKUP_HOURS ago now opens on "Carry on where this was left?": carry on, or start over."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog as CL, diagnose, server

WEB = Path(__file__).resolve().parent.parent / "web"
SID = "wont_deploy"
SHORTS = [CL.short_of(k) for k in diagnose.BY_ID[SID]["checks"]]
DAY = 86400.0


class CaseFileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="st-676-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.path = os.path.join(self.dir, "data", "trouble_cases.jsonl")
        self.now = time.time()
        c, _ = CL.open_case("Robo", SID, "It won't deploy", path=self.path, now=self.now - 5 * DAY)
        self.cid = c["id"]

    def case(self):
        return CL.case(self.cid, self.path, self.now)

    def add(self, kind, ago, **fields):
        self.assertTrue(CL.add(self.cid, kind, self.path, self.now - ago, **fields))

    def test_last_worked_is_the_last_thing_a_person_did(self):
        self.assertIsNone(CL.last_worked(self.case()), "its opening line is nobody's work")
        self.assertIsNone(CL.last_worked(None))
        self.add("answer", 5 * DAY - 60, check=0, short=SHORTS[0], a="yes", by="you")
        self.add("answer", DAY, check=1, short=SHORTS[1], a="no", by="tool")
        self.add("answer", 3600, check=0, short=SHORTS[0], why="deploy")
        self.assertAlmostEqual(CL.last_worked(self.case()), self.now - 5 * DAY + 60, delta=1.0,
                               msg="what the tool found, and a deploy asking a check again, are not a person's work")
        self.add("note", 7200, text="swapped a cable")
        self.assertAlmostEqual(CL.last_worked(self.case()), self.now - 7200, delta=1.0)

    def test_starting_over_asks_every_check_again_and_keeps_the_record(self):
        self.add("answer", 5 * DAY - 60, check=0, short=SHORTS[0], a="yes", by="you")
        self.add("answer", 5 * DAY - 90, check=2, short=SHORTS[2], a="no", by="you")
        self.add("pickup", 60, how="carry", since=self.now - 5 * DAY + 60)
        self.assertEqual(sorted(self.case()["answers"]), [0, 2], "carried on: the answers stay")
        self.add("pickup", 30, how="start")
        c = self.case()
        self.assertEqual(c["answers"], {})
        self.assertEqual([e["kind"] for e in c["entries"]], ["open", "answer", "answer", "pickup", "pickup"], "what was answered stays on the record")
        self.assertIsNone(CL.summary(c)["cause"])
        self.assertAlmostEqual(CL.last_worked(c), self.now - 30, delta=1.0, msg="picking it up is work on it: it is not asked again")

    def test_the_wait_is_longer_than_a_meeting_and_shorter_than_a_night(self):
        self.assertIn("pickup", CL.KINDS)
        self.assertGreaterEqual(CL.PICKUP_HOURS, 4, "a case worked earlier in the same meeting just carries on")
        self.assertLessEqual(CL.PICKUP_HOURS, 12, "one from the meeting before always asks")
        self.assertLess(CL.PICKUP_HOURS * 3600.0, CL.RESUME_DAYS * DAY)


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="st-676-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        proj = mock.Mock()
        proj.name = "Robo"
        for p in (mock.patch.object(CL, "CASES", os.path.join(self.dir, "data", "trouble_cases.jsonl")),
                  mock.patch.object(server, "_keeps_cases", lambda: True), mock.patch.object(server.S, "project", proj),
                  mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "case", None),
                  mock.patch.object(server.S, "case_left", None), mock.patch.object(server.S, "case_since", None),
                  mock.patch.object(server.S, "flags", []), mock.patch.object(server, "api_diagnose", diagnose.evaluate),
                  mock.patch.dict(server._DEPLOY, {"job": None})):
            p.start()
            self.addCleanup(p.stop)
        self.now = time.time()

    def call(self, **body):
        return server.api_trouble_case(body)

    def left(self, ago, *yes):
        """A case opened and answered ``ago`` seconds back, then left open."""
        c, _ = CL.open_case("Robo", SID, "It won't deploy", now=self.now - ago - 60)
        for i in yes:
            self.assertTrue(CL.add(c["id"], "answer", None, self.now - ago, check=i, short=SHORTS[i], a="yes", by="you"))
        return c["id"]

    def test_a_case_from_days_ago_says_when_it_was_last_worked(self):
        self.left(5 * DAY, 0, 1)
        r = self.call(action="open", symptom=SID)
        self.assertTrue(r["resumed"])
        self.assertAlmostEqual(r["picked_up"]["t"], self.now - 5 * DAY, delta=1.0)
        self.assertEqual([x and x["a"] for x in r["restored"][:3]], ["yes", "yes", None], "the answers still come back: the page asks")
        self.assertNotIn("picked_up", self.call(action="recheck", symptom=SID), "only opening the problem asks")

    def test_one_worked_in_this_meeting_just_carries_on(self):
        self.left(3600, 0)
        r = self.call(action="open", symptom=SID)
        self.assertTrue(r["resumed"])
        self.assertNotIn("picked_up", r)

    def test_one_nobody_answered_has_nothing_to_carry_on(self):
        self.left(5 * DAY)
        r = self.call(action="open", symptom=SID)
        self.assertTrue(r["resumed"])
        self.assertNotIn("picked_up", r)
        self.assertNotIn("picked_up", self.call(action="open", symptom="can_errors"), "a new case")

    def test_carrying_on_is_written_down_and_not_asked_again(self):
        cid = self.left(5 * DAY, 0, 1)
        self.call(action="open", symptom=SID)
        r = self.call(action="pickup", how="carry")
        self.assertTrue(r["ok"])
        last = r["case"]["entries"][-1]
        self.assertEqual((last["kind"], last["how"]), ("pickup", "carry"))
        self.assertAlmostEqual(last["since"], self.now - 5 * DAY, delta=1.0)
        self.assertEqual(sorted(CL.case(cid)["answers"]), [0, 1])
        self.call(action="leave")
        r = self.call(action="open", symptom=SID)
        self.assertNotIn("picked_up", r)
        self.assertEqual([x and x["a"] for x in r["restored"][:2]], ["yes", "yes"])

    def test_starting_over_asks_every_check_again(self):
        cid = self.left(5 * DAY, 0, 1)
        self.call(action="open", symptom=SID)
        r = self.call(action="pickup", how="start")
        self.assertEqual((r["case"]["entries"][-1]["kind"], r["case"]["entries"][-1]["how"]), ("pickup", "start"))
        r = self.call(action="recheck", symptom=SID)
        self.assertEqual([x for x in r["restored"] if x], [])
        self.assertEqual(r["case"]["id"], cid, "the same case: its record keeps what was answered before")
        self.assertEqual(sum(1 for e in r["case"]["entries"] if e["kind"] == "answer" and e.get("a") == "yes"), 2)
        self.call(action="leave")
        self.assertNotIn("picked_up", self.call(action="open", symptom=SID))

    def test_anything_else_carries_on(self):
        self.left(5 * DAY, 0)
        self.call(action="open", symptom=SID)
        self.assertEqual(self.call(action="pickup", how="everything")["case"]["entries"][-1]["how"], "carry")


def node(script, arg=""):
    out = subprocess.run(["node", "-e", script, arg], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


JS = (WEB / "trouble.js").read_text(encoding="utf-8")


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


WALK = ("let again = -1, goneAsk = -1, fixedSet = new Set(), tries = {};\n" + cut("  function walkFromCase(c) {", "  // Decision 465: what the robot is doing")
        + "walkFromCase({ status: 'open', entries: JSON.parse(process.argv[1]) });\n"
          "console.log(JSON.stringify({ fixed: [...fixedSet], again, goneAsk, tries }));")
HELD = [{"kind": "answer", "check": 1, "a": "no"}, {"kind": "answer", "check": 1, "why": "fixed", "after": True}, {"kind": "answer", "check": 1, "a": "yes"}]
OPENS = ("let same, log, asked, was, again, fixedSet, r, overs, current, pickup, seen, back = false;\n"
         "function opened(s) {\n  ({ same, log, asked, was, again, fixedSet, r, overs, current } = s);\n"
         + cut("    const worked = was.some", "    paint();\n    focusNow();\n    if (asked.length)")
         + "  return { pickup, seen };\n}\n"
           "const base = { same: false, log: null, asked: [], was: [{ a: 'yes', by: 'you' }, null, null], again: -1, fixedSet: new Set(), r: { picked_up: { t: 99 } },\n"
           "  overs: new Set(), current: { checks: [{}, {}, {}] } };\n"
           "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(over => opened(Object.assign({}, base, over, over.fixed ? { fixedSet: new Set(over.fixed) } : {},\n"
           "  over.overs ? { overs: new Set(over.overs) } : {})))));")
CARD = ("const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');\nconst stamp = t => 'THEN';\nlet pickup, answers, restarting = false;\n"
        + cut("  const daysAgo = t =>", "  // The fix held on its check: now the robot itself.")
        + "const c = { checks: ['Plug <A>', 'B', 'C', 'D', 'E', 'F', 'G'].map(short => ({ short })) };\n"
          "// Noon, so many days back: never a minute either side of midnight, or of a clock change.\n"
          "const ago = n => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n); return d / 1000; };\n"
          "const out = {};\n"
          "pickup = { t: ago(5), mine: [0, 1, 2] }; answers = ['yes', 'no', 'yes', null, null, null, null]; out.mixed = pickupHtml(c);\n"
          "pickup = { t: ago(1), mine: [0, 1, 2, 3, 4, 5] }; answers = ['yes', 'yes', 'yes', 'yes', 'yes', 'yes', null]; out.many = pickupHtml(c);\n"
          "pickup = { t: Date.now() / 1000, mine: [] }; answers = [null, null, null, null, null, null, null]; out.fix = pickupHtml(c);\n"
          "console.log(JSON.stringify(out));")
ANSWERS = ("const sent = [], asks = []; let painted = 0, toasts = [];\n"
           "let pickup = { t: 1, mine: [0] }, seen = false, current = { id: 'p', checks: [{}, {}] }, caseNow = { id: 'c' }, overs = new Set([0]), answers = ['yes', null],\n"
           "  again = 1, logFirst = false;\n"
           "const caseSend = async body => { sent.push(body); }, paint = () => { painted++; }, focusNow = () => {}, resetWalk = () => { again = -1; };\n"
           "const REPLY = JSON.parse(process.argv[1]);\n"
           "const App = { api: async (url, body) => { asks.push(body); return REPLY.reply; }, toast: t => toasts.push(t) };\n"
           + cut("  function carryOn() {", "  // Decision 672: a deploy since then stopped at a step a person had called fine. The server asked")
           + "(async () => {\n  if (REPLY.how === 'carry') carryOn(); else await startOver();\n"
             "  console.log(JSON.stringify({ sent, asks, painted, toasts, pickup, seen, answers, overs: [...overs], again, checks: current.checks.length, caseNow }));\n})();")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PageTest(unittest.TestCase):
    def test_the_walk_starts_over_with_the_case(self):
        fixed = HELD + [{"kind": "note", "text": "held, but the problem stayed"}]
        self.assertEqual(node(WALK, json.dumps(fixed))["fixed"], [1])
        got = node(WALK, json.dumps(fixed + [{"kind": "answer", "check": 2, "a": "no"}, {"kind": "answer", "check": 2, "why": "fixed", "after": True},
                                             {"kind": "answer", "check": 2, "a": "no"}, {"kind": "pickup", "how": "start"}]))
        self.assertEqual(got, {"fixed": [], "again": -1, "goneAsk": -1, "tries": {}})

    def test_carrying_on_keeps_the_step_it_was_on(self):
        self.assertEqual(node(WALK, json.dumps(HELD))["goneAsk"], 1)
        self.assertEqual(node(WALK, json.dumps(HELD + [{"kind": "pickup", "how": "carry"}])),
                         {"fixed": [], "again": 1, "goneAsk": 1, "tries": {}}, "still: now try the robot, is the problem gone?")

    def test_when_the_page_asks(self):
        got = node(OPENS, json.dumps([
            {},                                                        # days old, with a person's answer
            {"r": {}},                                                 # worked in this meeting
            {"log": {"check": 1}},                                     # the match logs sent the person here
            {"asked": [0]},                                            # a failed deploy's walk
            {"same": True},                                            # opened again from inside it
            {"was": [None, None, None]},                               # nothing a person did: the first page
            {"was": [None, None, None], "again": 1},                   # a fix was being tested
            {"was": [None, None, None], "fixed": [0]},
            {"was": [{"a": "yes", "by": "you"}, {"a": "no", "by": "tool"}, {"a": "yes", "by": "you", "over": True}],
             "current": {"checks": [{"auto_answer": "yes"}, {"auto_answer": "no"}, {"auto_answer": "no"}]}, "overs": [2]},
        ]))
        self.assertEqual(got[0], {"pickup": {"t": 99, "mine": [0]}, "seen": False})
        for i in (1, 2, 3, 4):
            self.assertEqual(got[i], {"pickup": None, "seen": True}, i)
        self.assertEqual(got[5], {"pickup": None, "seen": False})
        self.assertEqual(got[6], {"pickup": {"t": 99, "mine": []}, "seen": False})
        self.assertEqual(got[7], {"pickup": {"t": 99, "mine": []}, "seen": False})
        self.assertEqual(got[8]["pickup"]["mine"], [2], "a check the tool answers today is today's, not from then; a person's call over it is")

    def test_the_page_says_when_and_what(self):
        got = node(CARD)
        mixed = got["mixed"]
        for text in ("Carry on where this was left?", "last worked on <b>THEN</b> (5 days ago) and left open", "\u2713 Fine: Plug &lt;A>; C.",
                     "\u2715 Not fine: B.", "start over: an old answer may no longer be true", 'data-carry data-tip="trouble.carry"',
                     'data-start-over data-tip="trouble.start-over"', "<kbd>Y</kbd>", "<kbd>N</kbd>", 'id="ts-q" tabindex="-1"'):
            self.assertIn(text, mixed)
        self.assertIn("(yesterday)", got["many"])
        self.assertIn("\u2713 Fine: Plug &lt;A>; B; C; D; and 2 more.", got["many"])
        self.assertNotIn("Not fine", got["many"])
        self.assertIn("(earlier today)", got["fix"])
        self.assertIn("A fix was being tested.", got["fix"])

    def test_carry_on_goes_to_the_check(self):
        got = node(ANSWERS, json.dumps({"how": "carry"}))
        self.assertEqual(got["sent"], [{"action": "pickup", "how": "carry"}])
        self.assertEqual((got["pickup"], got["seen"], got["answers"], got["overs"], got["again"], got["asks"]), (None, True, ["yes", None], [0], 1, []))
        self.assertEqual(got["painted"], 1)

    def test_start_over_asks_every_check_again_from_the_first_page(self):
        reply = {"ok": True, "ev": {"id": "p", "checks": [{}, {"auto_answer": "no"}, {}]}, "case": {"id": "c", "entries": [1]}, "restored": []}
        got = node(ANSWERS, json.dumps({"how": "start", "reply": reply}))
        self.assertEqual(got["sent"], [{"action": "pickup", "how": "start"}])
        self.assertEqual(got["asks"], [{"action": "recheck", "symptom": "p"}], "today's evidence, read again")
        self.assertEqual((got["pickup"], got["seen"], got["answers"], got["overs"], got["again"]), (None, False, [None, "no", None], [], -1))
        self.assertEqual((got["checks"], got["caseNow"], got["toasts"]), (3, {"id": "c", "entries": [1]}, []))

    def test_start_over_that_cannot_read_again_says_so_and_stays(self):
        got = node(ANSWERS, json.dumps({"how": "start", "reply": {"ok": False, "error": "No such problem."}}))
        self.assertEqual(got["toasts"], ["No such problem."])
        # Decision 720: drawn waiting at the press, and drawn again with its buttons live when it could not.
        self.assertEqual((got["seen"], got["answers"], got["painted"]), (False, ["yes", None], 2))
        self.assertIsNotNone(got["pickup"], "the question is still open")


class WiringTest(unittest.TestCase):
    def test_the_card_takes_the_first_pages_place(self):
        self.assertIn("${!seen ? (pickup ? pickupHtml(c) : introHtml(c)) : solved >= 0", JS)
        self.assertIn('$$("[data-carry]", root).forEach(b => b.onclick = () => carryOn());', JS)
        self.assertIn('$$("[data-start-over]", root).forEach(b => b.onclick = () => startOver());', JS)

    def test_y_and_n_answer_it(self):
        keys = cut("  // Y and N answer the question open now", "  // The robot beside a hand-test check")
        self.assertIn("[data-carry]", keys.split("\n")[4])
        self.assertIn("[data-start-over]", keys.split("\n")[5])

    def test_a_step_picked_by_hand_goes_straight_to_it(self):
        self.assertIn("if (pickup) { pickup = null; seen = true; }", cut("  function reopen(i) {", "    caseSend({ action: \"answer\", check: i, after: true });"))

    def test_the_record_says_which(self):
        line = cut('    else if (e.kind === "pickup") {', '    else if (e.kind === "answer" && e.a === "yes")')
        self.assertIn("Picked up again${since}: <b>started over</b>, every check asked again.", line)
        self.assertIn("Picked up again${since}: carried on with the answers from then.", line)
        self.assertIn("(last worked ${esc(stamp(e.since))})", line)

    def test_both_buttons_have_their_tip(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        for key in ("trouble.carry", "trouble.start-over"):
            self.assertIn(f'  "{key}": ["', tips)
            self.assertIn(f'data-tip="{key}"', JS)


if __name__ == "__main__":
    unittest.main()
