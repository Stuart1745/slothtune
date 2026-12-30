"""Decision 715: an answer goes into the record of the problem the page shows, never another's.

The tool keeps one open case. An answer, a note or "it's fixed" went into that case whichever problem the
page that sent it was showing. With the tool open in two windows, or a problem that opened late, that was
another problem's record. What a person did now names its problem, and the server refuses it for another
problem's case the way it does with no case open: the page opens its own again and sends it again."""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog as CL, diagnose, server

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")


class Case(unittest.TestCase):
    """The case endpoint against a made-up robot and a case file in a temp folder."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="record-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        proj = mock.Mock()
        proj.name = "Robo"
        ev = diagnose.evaluate("pod_slow")
        for p in (mock.patch.object(CL, "CASES", os.path.join(self.dir, "data", "cases.jsonl")),
                  mock.patch.object(server, "_keeps_cases", lambda: True), mock.patch.object(server.S, "project", proj),
                  mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "case", None),
                  mock.patch.object(server.S, "case_left", None), mock.patch.object(server.S, "flags", []),
                  mock.patch.object(server, "api_diagnose", lambda sid: dict(copy.deepcopy(ev), id=sid))):
            p.start()
            self.addCleanup(p.stop)

    def do(self, action, **body):
        return server.api_trouble_case(dict(body, action=action))

    def kinds(self, cid):
        return [e["kind"] for e in CL.case(cid)["entries"]]


class Refused(Case):
    def setUp(self):
        super().setUp()
        self.slow = self.do("open", symptom="pod_slow")["case"]["id"]
        self.shakes = self.do("open", symptom="pod_oscillates")["case"]["id"]   # the open case is now this one

    def test_an_answer_for_the_other_problem_is_refused(self):
        before = self.kinds(self.shakes)
        r = self.do("answer", check=1, a="no", symptom="pod_slow")
        self.assertEqual((r["ok"], r["code"]), (False, "NO_CASE"))
        self.assertEqual(self.kinds(self.shakes), before, "nothing landed in the open case")
        self.assertEqual(server.S.case["id"], self.shakes, "and it is still the open one")

    def test_so_are_a_note_a_pick_up_and_its_fixed(self):
        before = self.kinds(self.shakes)
        for action, more in (("note", {"text": "Swapped the cable."}), ("pickup", {"how": "start"}), ("close", {"result": "fixed"})):
            r = self.do(action, symptom="pod_slow", **more)
            self.assertEqual((r["ok"], r["code"]), (False, "NO_CASE"), action)
        self.assertEqual(self.kinds(self.shakes), before)
        self.assertEqual(CL.case(self.shakes)["status"], "open", "the other problem's case was not closed")

    def test_the_page_opens_its_own_again_and_the_answer_lands_there(self):
        # What the page does with NO_CASE: open its problem, send again.
        self.assertEqual(self.do("answer", check=1, a="no", symptom="pod_slow")["code"], "NO_CASE")
        again = self.do("open", symptom="pod_slow")
        self.assertEqual((again["case"]["id"], again["resumed"]), (self.slow, True), "the same case, not a new one")
        r = self.do("answer", check=1, a="no", symptom="pod_slow")
        self.assertTrue(r["ok"])
        last = CL.case(self.slow)["entries"][-1]
        self.assertEqual((last["kind"], last["check"], last["a"]), ("answer", 1, "no"))
        self.assertNotIn("answer", self.kinds(self.shakes))


class Taken(Case):
    def test_one_that_names_the_open_problem_is_taken(self):
        cid = self.do("open", symptom="pod_slow")["case"]["id"]
        self.assertTrue(self.do("answer", check=0, a="yes", symptom="pod_slow")["ok"])
        self.assertTrue(self.do("note", text="Checked the plug.", symptom="pod_slow")["ok"])
        self.assertEqual(self.kinds(cid)[-2:], ["answer", "note"])
        self.assertTrue(self.do("close", result="fixed", symptom="pod_slow")["ok"])
        self.assertEqual(CL.case(cid)["status"], "closed")

    def test_one_that_names_no_problem_goes_to_the_open_case_as_before(self):
        cid = self.do("open", symptom="pod_slow")["case"]["id"]
        self.assertTrue(self.do("answer", check=0, a="yes")["ok"])
        self.assertEqual(self.kinds(cid)[-1], "answer")

    def test_a_problem_known_by_an_older_name_is_the_same_problem(self):
        if not diagnose.MERGED:
            self.skipTest("no problem has been joined into another")
        old, now = next(iter(diagnose.MERGED.items()))
        cid = self.do("open", symptom=now)["case"]["id"]
        self.assertTrue(self.do("note", text="Still the same problem.", symptom=old)["ok"])
        self.assertEqual(self.kinds(cid)[-1], "note")

    def test_with_no_case_open_the_answer_says_so_either_way(self):
        for more in ({}, {"symptom": "pod_slow"}):
            r = self.do("answer", check=0, a="yes", **more)
            self.assertEqual((r["ok"], r["code"]), (False, "NO_CASE"))


# The page's caseSend against a server that holds another problem's case until this one is opened again.
SEND = ("const sent = [];\n"
        "let held = 'q', current = { id: 'p' }, caseNow = { status: 'open', id: 1 };\n"
        "const paintCase = () => sent.push('record drawn');\n"
        "const App = { api: async (path, b) => { sent.push(b.action + ' for ' + b.symptom);\n"
        "  if (b.action === 'open') { held = b.symptom; return { ok: true, case: { status: 'open', id: 2 } }; }\n"
        "  return held === b.symptom ? { ok: true, case: { status: 'open', id: 2, n: 1 } } : { ok: false, code: 'NO_CASE' }; } };\n"
        + JS[JS.index("  async function caseSend(body, quiet) {"):JS.index("  async function refreshCase() {")]
        + "const body = { action: 'answer', check: 1, a: 'no' };\n"
          "caseSend(body).then(r => console.log(JSON.stringify({ sent, ok: r.ok, mine: caseNow.n, body })));")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Page(unittest.TestCase):
    def test_what_is_sent_names_the_problem_on_the_page(self):
        out = subprocess.run(["node", "-e", SEND], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        r = json.loads(out.stdout)
        self.assertEqual(r["sent"], ["answer for p", "open for p", "answer for p", "record drawn"],
                         "refused for the other problem's case, opened again, sent again")
        self.assertEqual((r["ok"], r["mine"]), (True, 1))
        self.assertEqual(r["body"], {"action": "answer", "check": 1, "a": "no"}, "the caller's own object is left as it was")

    def test_every_answer_note_and_close_goes_through_it(self):
        # Outside caseSend the page posts to the case only to open, ask again, leave or reopen.
        direct = [m for m in JS.split('App.api("/api/trouble/case", ')[1:]]
        kinds = sorted({d.split("}")[0].split('action: "')[1].split('"')[0] for d in direct if d.startswith("{")})
        self.assertEqual(kinds, ["leave", "open", "recheck", "reopen"])


if __name__ == "__main__":
    unittest.main()
