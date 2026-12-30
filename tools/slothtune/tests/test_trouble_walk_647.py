"""Decisions 647 to 652: Troubleshoot walks a person one step at a time. Start here asks what the robot is
doing wrong and then which problem is closest; a problem opens on "Is this what you see?"; each check goes
Test, Fix, Test again, Problem gone?; a problem ends as fixed; "I can't tell" puts a check off; and what the walk in progress found isn't
read back to the person as "this problem before"."""
import copy
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog as CL
from slothtune import diagnose, flaglog as FL, server

WEB = Path(__file__).resolve().parents[1] / "web"
DAY = 86400.0
T0 = time.mktime(time.strptime("20261201-120000", "%Y%m%d-%H%M%S"))


def split_all(texts):
    """The page's own sentence splitter, run on each text."""
    js = (WEB / "trouble.js").read_text(encoding="utf-8")
    fn = js[js.index("  function sentences(text) {"):js.index("  // How to check: what to do first")]
    body = "const T = JSON.parse(require('fs').readFileSync(0, 'utf8')); console.log(JSON.stringify(T.map(sentences)));"
    out = subprocess.run(["node", "-e", fn + body], input=json.dumps(texts), capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class Sentences(unittest.TestCase):
    def test_no_word_of_any_check_is_lost_and_each_line_starts_a_sentence(self):
        texts = [c[key] for s in diagnose.SYMPTOMS for c in s["checks"] for key in ("how", "fix")]
        for text, parts in zip(texts, split_all(texts)):
            self.assertEqual(" ".join(parts), " ".join(text.split()), text)
            for p in parts:
                self.assertTrue(p[0].isupper() or p[0].isdigit() or p[0] in "'\"(", (text, p))

    def test_a_number_a_file_name_and_an_abbreviation_end_nothing(self):
        got = split_all(["Set the ramp to 0.25 s. Then save swervedrive.json and deploy.",
                         "Use a small step, e.g. 0.1 V. Then run it.",
                         "Tighten it (see the drawing.) Then test.",
                         "One step only"])
        self.assertEqual(got[0], ["Set the ramp to 0.25 s.", "Then save swervedrive.json and deploy."])
        self.assertEqual(got[1], ["Use a small step, e.g. 0.1 V.", "Then run it."])
        self.assertEqual(got[2], ["Tighten it (see the drawing.)", "Then test."])
        self.assertEqual(got[3], ["One step only"])

    def test_a_question_stays_with_its_answer(self):
        self.assertEqual(split_all(["Files changed? Deploy them. Then test again."])[0],
                         ["Files changed? Deploy them.", "Then test again."])


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")
        cls.tips = (WEB / "tips.js").read_text(encoding="utf-8")

    def _fn(self, name, until):
        return self.js[self.js.index(f"function {name}"):self.js.index(f"function {until}")]

    # ---- 651: Start here's two questions
    def test_start_here_asks_two_questions_and_keeps_the_whole_page_a_press_away(self):
        # Decision 705: the first question's line and its nine choices are made just above pickHtml, where
        # the typed words' answers are made too.
        pick = self._fn("findNote", "entryHtml")
        for words in ("Question 1 of 2", "What is the robot doing wrong?", "Question 2 of 2",
                      "Which of these is closest to what you see?", 'data-pick="${esc(x.key)}"', 'data-board="1"'):
            self.assertIn(words, pick)
        # Every problem of the group, each with what it looks like: none cut off.
        self.assertIn("${g.symptoms.map(id =>", pick)
        self.assertIn("sym(id).looks_like", pick)
        self.assertNotIn("slice(", pick)
        self.assertIn("${boardFirst ? boardHtml() : pickHtml()}", self.js)
        self.assertIn('localStorage.setItem("slothtune.trouble.board"', self.js)
        self.assertIn('data-board="0"', self._fn("boardHtml", "helpHtml"))

    def test_the_two_questions_reach_every_problem(self):
        ids = [i for _k, _label, _looks, group in diagnose.ENTRY for i in group]
        self.assertEqual(sorted(ids), sorted(s["id"] for s in diagnose.SYMPTOMS))
        for s in diagnose.SYMPTOMS:
            self.assertTrue(s["looks_like"].strip(), s["id"])
        for _k, label, looks, _group in diagnose.ENTRY:
            self.assertTrue(label and looks)

    def test_a_solved_problem_goes_back_to_the_first_question(self):
        self.assertIn('$$("[data-done]", root).forEach(b => b.onclick = () => { pickGroup = null; $("#tr-back", root).click(); });', self.js)

    def test_back_from_a_problem_lands_on_its_group(self):
        self.assertIn("pickGroup = (entry.find(b => b.symptoms.includes(id)) || {}).key || null;", self.js)
        self.assertIn('if (homeView === "symptoms") { causeStates = null; pickGroup = null; }', self.js)

    # ---- 647: is this what you see?
    def test_a_problem_opens_on_what_it_looks_like(self):
        intro = self._fn("introHtml", "goneHtml")
        for words in ("Is this what you see?", "What comes next", "data-start", "data-not-it", "Close to it",
                      "The tool has already answered"):
            self.assertIn(words, intro)
        self.assertIn("!seen ? (pickup ? pickupHtml(c) : introHtml(c))", self.js)
        # Skipped when the logs sent the person here, or the case already holds their answers.
        self.assertIn('const worked = was.some(x => x && x.by === "you") || again >= 0 || fixedSet.size > 0;', self.js)
        self.assertIn("seen = !pickup && (same || back || !!log || worked || asked.length > 0);", self.js)

    def test_the_last_page_offers_the_problems_close_to_this_one(self):
        # Decision 657: every check fine and the problem still there is often the wrong problem picked.
        done = self._fn("doneHtml", "paint()")
        self.assertIn('const near = nearHtml(c, "Close to this one:");', done)
        self.assertIn('It may be a different problem${near ? `.${near}` : ": Back to the list has them all."}', done)
        self.assertIn('${nearHtml(c, "Not quite it? Close to it:")}', self._fn("introHtml", "goneHtml"))
        near = self._fn("nearHtml", "introHtml")
        self.assertIn('data-open="${esc(s.id)}" data-tip="trouble.near"', near)
        self.assertIn('$$(".ts-near [data-open]", root).forEach(b => b.onclick = () => open(b.dataset.open));', self.js)

    def test_the_last_page_fits_a_laptop(self):
        # Decision 660: walked with every check fixed on the way, the last page scrolled inside its card for
        # 35 of the 38 problems at 1536x740 once it listed the problems close to this one (9 before): ten fixes
        # a line each, then the steps, then the list. The fixes are named while they are few and counted
        # after that (the steps on the left mark each); the close problems sit under the step that sends the
        # student to them; and what still runs on says "More below", as every other page of the walk does.
        done = self._fn("doneHtml", "paint()")
        self.assertIn('fixed.length > 3', done)
        self.assertIn('<b>${fixed.length} fixes on the way, and the problem still happens.</b>', done)   # one line: decision 691
        self.assertIn('esc(fixed.map(k => k.short || k.q).join("; "))', done)
        self.assertLess(done.index("It may be a different problem"), done.index("Record a capture while it happens"))
        self.assertEqual(done.count("nearHtml("), 1)   # under its step, not again after the list
        self.assertIn('<div class="ts-node-foot"><div class="ts-more" aria-hidden="true">More below</div>', done)
        small = self.css[self.css.index("@media (max-height: 820px)"):]
        small = small[:small.index("@media (max-width: 1100px)")]
        for rule in (".ts-fixit { font-size: 15px; }", ".ts-do { gap: 3px; }", ".ts-near { gap: 4px 18px; }"):
            self.assertIn(rule, small)

    def test_the_first_page_fits_a_laptop(self):
        # Decision 656: walking all 38 problems at 1536x740, 15 first pages scrolled inside their card.
        # The problems close to this one come right under what it looks like, in a row that wraps (since
        # decision 696 their lead is the first thing in that row), and "What comes next" keeps one
        # sentence about the checks, not two.
        intro = self._fn("introHtml", "goneHtml")
        self.assertLess(intro.index("Close to it"), intro.index("What comes next"))
        self.assertIn("ts-near", self._fn("nearHtml", "introHtml"))
        self.assertIn("tip[0]", intro)
        self.assertNotIn("tip[1]", intro)
        self.assertIn(".ts-near { display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px 18px; }", self.css)
        small = self.css[self.css.index("@media (max-height: 820px)"):]
        small = small[:small.index("@media (max-width: 1100px)")]
        for rule in (".ts-node, .ts-node-body { gap: 6px; }", ".ts-q { font-size: 18px; }", ".ts-answer > .btn { min-height: 52px; }"):
            self.assertIn(rule, small)

    # ---- 648: test, fix, test again
    def test_each_check_is_walked_in_four_steps(self):
        self.assertIn('const WALK = [["test", "Test"], ["fix", "Fix"], ["again", "Test again"], ["gone", "Problem gone?"]];', self.js)
        node = self._fn("nodeHtml", "introHtml")
        self.assertIn('walkHtml(fixing ? "fix" : retest ? "again" : "test")', node)
        for words in ("How to fix it", "<b>Cause:</b>", "I did the fix", "It wasn't this", "What did you find?",
                      "Something changed, so test it again.", "Tested again, and it is still not fine."):
            self.assertIn(words, node)
        self.assertLess(node.index("${look}${row(noRunHtml(k))}"), node.index('data-yes="${i}"'), "how to check comes before the answers")
        self.assertIn('<ol class="ts-do">', self.js)

    def test_the_fix_step_shows_what_was_found_not_what_could_be_checked(self):
        node = self._fn("nodeHtml", "introHtml")
        self.assertIn('const told = k.auto_answer === "no" || k.suggest === "no" || !!k.from_log;', node)
        self.assertIn('${fixing && !told ? "" : evidenceHtml(k, i)}', node)

    def test_a_cause_the_tool_found_is_checked_again_by_the_tool(self):
        node = self._fn("nodeHtml", "introHtml")
        self.assertIn('const found = k.auto_answer === "no";', node)
        # "It wasn't this" would only land on the same finding again: the other choice is the person's call.
        self.assertIn('${found ? `<button class="btn" data-over="${i}" data-tip="trouble.over" data-quiet${busy ? " disabled" : ""}>', node)   # 712: it waits too
        for words in ("The tool checks it again.", "Checked again, and the tool still finds it.",
                      "the tool found this one, so it comes first"):
            self.assertIn(words, node)

    def test_a_fix_is_tested_again_before_the_robot_is_tried(self):
        self.assertIn('    again = i;\n    goneAsk = answers[i] === "yes" ? i : -1;', self.js.replace("\r\n", "\n"))
        ans = self.js[self.js.index("  function answer(i, v, over) {"):self.js.index("  function gone(yes) {")]
        self.assertIn("goneAsk = i", ans)
        self.assertIn("tries[i]", ans)

    # ---- 649: a problem ends
    def test_a_problem_is_closed_as_fixed_only_when_it_is_gone(self):
        gone = self.js[self.js.index("  function gone(yes) {"):self.js.index("  async function cameBack() {")]
        self.assertIn('outcome: "fixed"', gone)
        self.assertIn('action: "close", result: "fixed"', gone)
        self.assertIn("fixedSet.add(i)", gone)
        for words in ("Now try the robot. Is the problem gone?", 'data-gone="yes"', 'data-gone="no"', "Solved.",
                      "What was wrong:", "What fixed it:", "data-came-back", "Every usual cause checked out."):
            self.assertIn(words, self.js)

    def test_the_rail_says_where_the_walk_is(self):
        rail = self._fn("railHtml", "stepsHtml")
        self.assertIn('i === solved ? "fine" : i === at ? "now"', rail)
        for word in ('"try the robot"', '"test again"', '"fixed it"', '"put off"', '"couldn\'t tell"'):
            self.assertIn(word, rail)

    # ---- 650: can't tell
    def test_a_check_nobody_can_answer_is_put_off_not_guessed(self):
        node = self._fn("nodeHtml", "introHtml")
        self.assertIn('data-skip="${i}"', node)
        self.assertIn("I can't tell: come back to it", node)
        self.assertIn("I still can't tell", node)
        self.assertIn('retest || skips[i] === 2 ? ""', node, "no third time, and not while a fix is being tested")

    def test_new_controls_have_their_hover_text_and_touch_size(self):
        for k in ("trouble.walk", "trouble.retest", "trouble.unno", "trouble.skip", "trouble.start", "trouble.not-it",
                  "trouble.near", "trouble.gone-yes", "trouble.gone-no", "trouble.came-back", "trouble.looks",
                  "trouble.pick", "trouble.pick-back", "trouble.board", "trouble.questions", "trouble.done"):
            self.assertIn(f'"{k}": [', self.tips)
            self.assertIn(f'data-tip="{k}"', self.js)
        self.assertRegex(self.css, r"\.ts-answer > \.btn \{[^}]*min-height: 56px")
        self.assertRegex(self.css, r"\.ts-pick-card \{[^}]*min-height: 56px")


class Outcome(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="st-walk-")
        self.out = os.path.join(self.dir, "outcomes.jsonl")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_what_ended_it_is_said_the_next_time(self):
        FL.add_outcome("Robo", "motor_dead", "cause", check=2, title="Is its plug seated?", path=self.out, now=T0)
        self.assertTrue(FL.add_outcome("Robo", "motor_dead", "fixed", check=2, title="Is its plug seated?",
                                       path=self.out, now=T0 + 600))
        text = FL.outcomes_for("Robo", "motor_dead", path=self.out, now=T0 + DAY, today="20261202")["text"]
        self.assertIn('It found: "Is its plug seated?".', text)
        self.assertIn('What ended it on 12-01: the fix for "Is its plug seated?".', text)

    def test_a_fix_alone_is_not_read_as_every_check_passing(self):
        FL.add_outcome("Robo", "motor_dead", "fixed", check=1, title="Is it free of faults?", path=self.out, now=T0)
        text = FL.outcomes_for("Robo", "motor_dead", path=self.out, now=T0 + DAY, today="20261202")["text"]
        self.assertNotIn("Every check passed", text)
        self.assertIn("What ended it on", text)

    # ---- 652: the walk in progress isn't history
    def test_only_what_was_kept_before_the_case_opened_counts(self):
        FL.add_outcome("Robo", "motor_dead", "cause", check=0, title="An older walk?", path=self.out, now=T0)
        FL.add_outcome("Robo", "motor_dead", "cause", check=2, title="This walk?", path=self.out, now=T0 + DAY)
        b = FL.outcomes_for("Robo", "motor_dead", path=self.out, now=T0 + DAY + 60, today="20261202", before=T0 + DAY - 30)
        self.assertEqual(b["times"], 1)
        self.assertIn("An older walk?", b["text"])
        self.assertNotIn("This walk?", b["text"])
        self.assertIsNone(FL.outcomes_for("Robo", "motor_dead", path=self.out, now=T0 + DAY + 60, before=T0 - 5))

    def test_today_reads_as_today(self):
        FL.add_outcome("Robo", "motor_dead", "fixed", check=1, title="Is it free of faults?", path=self.out, now=T0)
        text = FL.outcomes_for("Robo", "motor_dead", path=self.out, now=T0 + 60, today="20261201")["text"]
        self.assertTrue(text.startswith("Walked through earlier today."), text)
        self.assertIn("What ended it today: the fix for", text)
        self.assertNotIn("on today", text)

    def test_the_server_bounds_it_by_the_open_case(self):
        sid = "motor_dead"
        cases = os.path.join(self.dir, "data", "trouble_cases.jsonl")
        proj = mock.Mock()
        proj.name = "Robo"
        ev = diagnose.evaluate(sid)
        real = FL.outcomes_for
        asked = []

        def here(robot, symptom, **k):
            asked.append(k.get("before"))
            return real(robot, symptom, path=self.out, **k)
        ev["before"] = {"text": "unbounded"}
        for p in (mock.patch.object(CL, "CASES", cases), mock.patch.object(server, "_keeps_cases", lambda: True),
                  mock.patch.object(server.S, "project", proj), mock.patch.object(server.S, "link", None),
                  mock.patch.object(server.S, "case", None), mock.patch.object(server.S, "case_left", None),
                  mock.patch.object(server.S, "case_since", None), mock.patch.object(server.S, "flags", []),
                  mock.patch.object(server, "api_diagnose", lambda s: copy.deepcopy(ev)),
                  mock.patch.object(FL, "outcomes_for", side_effect=here)):
            p.start()
            self.addCleanup(p.stop)
        FL.add_outcome("Robo", sid, "cause", check=0, title="An older walk?", path=self.out, now=time.time() - 3600)
        r = server.api_trouble_case({"action": "open", "symptom": sid})
        opened = r["case"]["opened"]
        self.assertEqual(server.S.case_since, (sid, opened))
        self.assertIn("An older walk?", r["ev"]["before"]["text"])
        # This walk finds a cause: asked again, the line still says only what came before the case.
        FL.add_outcome("Robo", sid, "cause", check=2, title="This walk?", path=self.out, now=time.time() + 1)
        r = server.api_trouble_case({"action": "recheck", "symptom": sid})
        self.assertNotIn("This walk?", r["ev"]["before"]["text"])
        self.assertEqual(asked, [opened, opened])
        # Closed as fixed and asked again from the same page: still bounded. Left: forgotten.
        server.api_trouble_case({"action": "close", "result": "fixed"})
        r = server.api_trouble_case({"action": "recheck", "symptom": sid})
        self.assertIsNone(r["case"])
        self.assertNotIn("This walk?", r["ev"]["before"]["text"])
        server.api_trouble_case({"action": "leave"})
        self.assertIsNone(server.S.case_since)


if __name__ == "__main__":
    unittest.main()
