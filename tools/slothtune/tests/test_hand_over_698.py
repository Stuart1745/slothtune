"""Decision 698: a problem opened from another problem's check leads back to that check.

Some checks hand over: "See 'Steering is slow to line up'", with a button that opens that problem. The
problem it opened knew nothing of where it came from: Back went to the list, and solving it ended on Start
here, with the first problem left on the check that had sent the person away. Now the record of the problem
being left says where the person went; the problem that opens says where it was opened from, over its checks;
and its first page (No), its solved page and its last page lead back to that check. Hand-overs chain (one
problem sends on to a second, which sends on to a third), so each one is remembered, and going back takes them
one at a time."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8").replace("\r\n", "\n")
OPEN = JS[JS.index("  async function openNow(id, log) {"):JS.index("  // ---------------------------------------------------------------- the case file (decision 464)")]
HAND = JS[JS.index("  async function handTo(id) {"):JS.index("  function act(a) {")]
ACT = JS[JS.index("  function act(a) {"):JS.index("  // Decision 697: a check's button opens another tab")]
INTRO = JS[JS.index("  function introHtml(c) {"):JS.index("  // Decision 676: a case left open on an earlier day")]
SOLVED = JS[JS.index("  function solvedHtml(c, i) {"):JS.index("  // Every check answered and none the cause")]
DONE = JS[JS.index("  function doneHtml(c) {"):JS.index("  function paint() {")]
PAINT = JS[JS.index("  function paint() {"):JS.index("  // A check's own drawing (decision 120).")]
CAME = JS[JS.index("  function cameTo(id, from, before, hand, back) {"):JS.index("  // Decision 698: a check that hands over to another problem.")]
RULE = ("    const back = backing;\n"
        "    ({ from: cameFrom, before: cameBefore } = cameTo(ev.id, cameFrom, cameBefore, handOver, back));\n")

# Each case: [came from, the ones before it, the hand-over just made, going back, the problem that opens].
RUN = (CAME + "const out = [];\n"
       "for (const [from, before, hand, back, id] of JSON.parse(process.argv[1])) out.push(cameTo(id, from, before, hand, back));\n"
       "console.log(JSON.stringify(out));")
A = {"id": "a", "title": "Problem A", "n": 3, "of": 7, "short": "The check"}
B = {"id": "b", "title": "Problem B", "n": 5, "of": 9, "short": "Its check"}
C = {"id": "c", "title": "Problem C", "n": 1, "of": 4, "short": "Another"}


class TheChecksThatHandOver(unittest.TestCase):
    def test_each_leads_to_another_problem_that_exists(self):
        n = 0
        for s in diagnose.BY_ID.values():
            for k in s["checks"]:
                a = k.get("action") or {}
                if a.get("type") == "troubleshoot":
                    n += 1
                    to = diagnose.MERGED.get(a["symptom"], a["symptom"])
                    self.assertIn(to, diagnose.BY_ID, (s["id"], k["q"]))
                    self.assertNotEqual(to, s["id"], (s["id"], k["q"]))
        self.assertGreaterEqual(n, 20)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class WhereItCameFrom(unittest.TestCase):
    def rule(self, cases):
        out = subprocess.run(["node", "-e", RUN, json.dumps(cases)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        if out.returncode:
            raise AssertionError(out.stderr)
        return json.loads(out.stdout)

    def test_the_problem_a_check_opens_knows_the_check(self):
        (got,) = self.rule([[None, [], A, False, "b"]])
        self.assertEqual(got, {"from": dict(A, to="b"), "before": []})

    def test_it_stays_while_that_problem_is_opened_again_from_inside_it(self):
        came = dict(A, to="b")
        (got,) = self.rule([[came, [], None, False, "b"]])
        self.assertEqual(got, {"from": came, "before": []})

    def test_another_problem_or_the_way_back_forgets_it(self):
        came = dict(A, to="b")
        other, back = self.rule([[came, [], None, False, "c"], [came, [], None, True, "a"]])
        self.assertEqual(other, {"from": None, "before": []})
        self.assertEqual(back, {"from": None, "before": []})

    def test_a_second_hand_over_keeps_the_first(self):
        ab, bc = dict(A, to="b"), dict(B, to="c")
        deeper, back = self.rule([[ab, [], B, False, "c"], [bc, [ab], None, True, "b"]])
        self.assertEqual(deeper, {"from": bc, "before": [ab]})
        self.assertEqual(back, {"from": ab, "before": []}, "back in the second problem, the way to the first is still there")

    def test_another_problem_forgets_all_of_them(self):
        ab, bc = dict(A, to="b"), dict(B, to="c")
        (got,) = self.rule([[bc, [ab], None, False, "d"]])
        self.assertEqual(got, {"from": None, "before": []})

    def test_sent_to_a_problem_already_left_is_a_way_back(self):
        ab, bc = dict(A, to="b"), dict(B, to="c")
        to_b, to_a = self.rule([[bc, [ab], C, False, "b"], [bc, [ab], C, False, "a"]])
        self.assertEqual(to_b, {"from": ab, "before": []}, "never a circle of problems that lead back to each other")
        self.assertEqual(to_a, {"from": None, "before": []})

    def test_a_check_that_leads_to_its_own_problem_is_no_hand_over(self):
        (got,) = self.rule([[None, [], A, False, "a"]])
        self.assertEqual(got, {"from": None, "before": []})


class TheHandOver(unittest.TestCase):
    def test_the_button_hands_over(self):
        self.assertIn('    } else if (a.type === "troubleshoot") {\n      handTo(a.symptom);\n', ACT)

    def test_the_record_of_the_problem_being_left_says_so_first(self):
        note, hand, opens = HAND.index('await caseSend({ action: "note", text: `Opened "${to ? to.title : id}" from "${k.short || k.q}".` });'), \
            HAND.index("handOver = { id: c.id, title: c.title, n: at + 1, of: c.checks.length, short: k.short || k.q };"), HAND.index("return open(id);")
        self.assertLess(note, hand)
        self.assertLess(hand, opens)

    def test_only_from_a_check_of_another_problem(self):
        self.assertIn("    if (k && c.id !== id) {\n", HAND)

    def test_the_open_that_follows_takes_it(self):
        self.assertIn(RULE + "    handOver = null;\n    backing = false;\n", OPEN)
        self.assertIn("      cameFrom = handOver = null;\n      cameBefore = [];\n      backing = false;\n", OPEN)


class TheButton(unittest.TestCase):
    def test_it_names_the_problem_it_opens(self):
        body = JS[JS.index("  function actionButton(a) {"):JS.index("  // A check whose drawing shows a status light")]
        self.assertIn('troubleshoot: "Open that problem"', body, "what it says when the problem is not in the list")
        self.assertIn('    const to = a.type === "troubleshoot" && symptoms.find(s => s.id === a.symptom);\n    if (to) label = `Open: ${to.title}`;\n', body)
        self.assertNotIn("Open that symptom", JS)
        self.assertNotIn("Open that symptom", (WEB / "blinks.js").read_text(encoding="utf-8"))

    def test_the_lesson_says_so(self):
        learn = (WEB / "learn.js").read_text(encoding="utf-8")
        self.assertIn("Some checks send you to another problem instead. Work through that one: it says which check sent you, and it leads back there when you are done.", learn)


class TheWayBack(unittest.TestCase):
    def test_going_back_opens_that_problem_on_its_check(self):
        self.assertIn("  function backToCheck() {\n    const f = cameFrom;\n    if (!f) return;\n    backing = true;\n    return open(f.id);\n  }\n", HAND)
        self.assertIn("    pickup = !same && !back && !log && !asked.length && worked && r.picked_up\n", OPEN)
        self.assertIn("    seen = !pickup && (same || back || !!log || worked || asked.length > 0);\n", OPEN)

    def test_over_the_checks_it_says_where_it_was_opened_from(self):
        self.assertIn('${cameFrom ? `<div class="ts-came"><span class="small muted">You came here from check ${cameFrom.n} of</span>\n'
                      '          <button class="linkbtn" data-back-to data-tip="trouble.back-to" data-quiet>${esc(cameFrom.title)}</button></div>` : ""}${railHtml(c, seen ? at : -1)}</nav>', PAINT)
        self.assertIn('    $$("[data-back-to]", root).forEach(b => b.onclick = backToCheck);\n', PAINT)

    def test_no_on_its_first_page_goes_back_not_to_the_list(self):
        self.assertIn('<span class="ts-a-d">${cameFrom ? "Back to where you came from." : "Back to the list."}</span>', INTRO)
        self.assertIn('    $$("[data-not-it]", root).forEach(b => b.onclick = () => cameFrom ? backToCheck() : $("#tr-back", root).click());\n', PAINT)

    def test_solved_leads_back_to_the_check(self):
        self.assertIn("${cameFrom ? `<div class=\"ts-note\"><span><b>You came here from:</b> ${esc(cameFrom.title)}, check ${cameFrom.n} (${esc(cameFrom.short)}). Go back and carry on from that check.</span></div>` : \"\"}</div>", SOLVED)
        self.assertIn('${cameFrom ? `<button class="btn primary" data-back-to data-tip="trouble.back-to" data-quiet>Back to that check</button>`\n'
                      '        : `<button class="btn primary" data-done data-tip="trouble.done" data-quiet>Done: back to Start here</button>`}', SOLVED)

    def test_the_last_page_s_second_step_is_the_way_back(self):
        self.assertIn('${cameFrom ? `<li>Go back to where you came from: <button class="linkbtn" data-back-to data-tip="trouble.back-to" data-quiet>${esc(cameFrom.title)}, check ${cameFrom.n}</button>. It has more to check.</li>`', DONE)
        self.assertIn(': `<li>Look again at what the robot does. It may be a different problem${near ? `.${near}` : ": Back to the list has them all."}</li>`}', DONE)

    def test_back_to_the_list_forgets_it(self):
        self.assertIn('    $("#tr-back", root).onclick = () => { leaveCase(); current = null; cameFrom = null; cameBefore = []; paintList(); };\n', PAINT)


class ItsLook(unittest.TestCase):
    def test_the_rule_and_a_finger_s_row(self):
        self.assertIn("\n.ts-came { display: grid; gap: 2px; margin: 0 0 10px; padding: 0 0 8px; border-bottom: 1px solid var(--rule); }", CSS)
        self.assertIn('\n:root[data-input="touch"] .ts-came .linkbtn { min-height: 44px; }', CSS)

    def test_its_tip(self):
        line = next(x for x in TIPS.split("\n") if x.startswith('  "trouble.back-to": ['))
        self.assertTrue(line.startswith('  "trouble.back-to": ["Goes back to the problem you came from, on the check that sent you here.", '), line)
        self.assertTrue(line.endswith('"troubleshoot_steps"],'), line)


if __name__ == "__main__":
    unittest.main()
