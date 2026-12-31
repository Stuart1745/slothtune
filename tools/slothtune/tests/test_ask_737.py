"""Decision 737: a question asks one thing; what counts as yes, and when the check does not apply, stand apart.

Some fifty questions packed three things into the page's heading: what is asked, after a colon what counts as
yes ("Is the robot on: the PDH's display lit and the radio's PWR light on?"), and at the end when the check
does not apply ("(One motor: yes.)"). The longest ran to 157 characters. The heading now holds only what is
asked; "Yes means" and the aside are printed under it, each on its own line. The words are the same words:
nothing is rewritten, so the record, the list and the Fix step still show the question whole."""

import re
import unittest
from pathlib import Path

from slothtune import diagnose as D

TOOL = Path(__file__).resolve().parents[1]
JS = (TOOL / "web" / "trouble.js").read_text(encoding="utf-8")
CHECKS = {c["q"]: c for s in D.SYMPTOMS for c in s["checks"]}
SPLIT = {q: c["ask"] for q, c in CHECKS.items() if c.get("ask")}
ASKS = re.compile(r"(?:is|are|does|do|can|has|have|did|will|was|were|should)\b", re.I)


class Split(unittest.TestCase):
    def test_the_three_parts(self):
        self.assertEqual(D.ask("Is the robot on: the PDH's display lit and the radio's PWR light on?"),
                         {"q": "Is the robot on?", "yes": "the PDH's display lit and the radio's PWR light on.", "aside": ""})
        self.assertEqual(D.ask("If two motors drive it, does one follow the other? (One motor: yes.)"),
                         {"q": "If two motors drive it, does one follow the other?", "yes": "", "aside": "One motor: answer Yes."})
        self.assertEqual(D.ask("Is its counterbalance whole: springs, gas springs or tubing attached and pulling as before? "
                               "(None fitted: yes.)"),
                         {"q": "Is its counterbalance whole?", "yes": "springs, gas springs or tubing attached and pulling as before.",
                          "aside": "None fitted: answer Yes."})
        # A condition before the question is part of what is asked.
        self.assertEqual(D.ask("Robot off, is every ferrule full: all strands inside the sleeve, crimped square?")["q"],
                         "Robot off, is every ferrule full?")

    def test_a_colon_after_a_condition_is_not_a_split(self):
        for q in ("Robot disabled: is the battery mounted low, near the middle of the frame, and strapped so it cannot slide or lift?",
                  "For a drive motor: does the Feedforward test measure the same kV as on the other modules and in its own earlier runs?",
                  "Robot disabled: pushed in by hand, is a game piece gripped the whole way, without falling out or needing a hard shove?",
                  "Is the drive kP gentle (under about 0.3) with kD at 0?",
                  "Have the wheel and offset checks passed ('A wheel points the wrong way', 'One wheel drives backwards')?"):
            self.assertIsNone(D.ask(q), q)
            self.assertIn(q, CHECKS)                     # they are real questions, still asked whole
            self.assertNotIn("ask", CHECKS[q])

    def test_every_check_carries_its_split_and_no_words_are_lost(self):
        self.assertGreaterEqual(len(SPLIT), 50)
        self.assertGreaterEqual(sum(1 for a in SPLIT.values() if a["yes"]), 35)
        self.assertGreaterEqual(sum(1 for a in SPLIT.values() if a["aside"]), 12)
        for q, a in SPLIT.items():
            self.assertEqual(a, D.ask(q))
            self.assertTrue(a["q"].endswith("?") and len(a["q"]) < len(q), q)
            self.assertTrue(a["yes"] or a["aside"], q)
            # Put back together it is the question as written.
            whole = a["q"]
            if a["yes"]:
                self.assertTrue(a["yes"].endswith(".") and not ASKS.match(a["yes"]), q)
                whole = f"{a['q'][:-1]}: {a['yes'][:-1]}?"
            if a["aside"]:
                self.assertTrue(a["aside"].endswith(": answer Yes."), q)
                whole += f" ({a['aside'][:-len(': answer Yes.')]}: yes.)"
            self.assertEqual(whole, q)
        for q, c in CHECKS.items():
            self.assertEqual(c.get("ask"), D.ask(q), q)

    def test_what_is_asked_is_short(self):
        asked = [(c.get("ask") or {}).get("q") or q for q, c in CHECKS.items()]
        self.assertLessEqual(max(map(len, asked)), 145)                 # it was 157
        self.assertLessEqual(sum(1 for q in asked if len(q) > 120), 9)  # it was 16
        # What is left with a colon in it is a condition and then its question.
        for q in asked:
            if ": " in q:
                self.assertTrue(ASKS.match(q.split(": ", 1)[1]) or not re.search(r"(?:^|, )" + ASKS.pattern, q.split(": ", 1)[0], re.I), q)


class Page(unittest.TestCase):
    def test_the_heading_asks_and_the_rest_is_under_it(self):
        node = JS[JS.index("  function nodeHtml(c, i) {"):JS.index("  // The problems in the same group as this one")]
        self.assertIn('`<h2 class="ts-q" id="ts-q" tabindex="-1">${esc(k.ask ? k.ask.q : k.q)}</h2>${askHtml(k)}`}', node)
        means = JS[JS.index("  const askHtml = k =>"):JS.index("  function nodeHtml(c, i) {")]
        self.assertIn('<p><b>Yes means:</b> ${esc(k.ask.yes)}</p>', means)
        self.assertIn('<p class="small muted">${esc(k.ask.aside)}</p>', means)
        self.assertIn('<div class="ts-means" id="ts-means">', means)

    def test_the_fix_step_and_the_record_keep_the_question_whole(self):
        node = JS[JS.index("  function nodeHtml(c, i) {"):JS.index("  // The problems in the same group as this one")]
        self.assertIn('<p class="small muted ts-asked">The check: ${esc(k.q)}</p>', node)
        self.assertEqual(JS.count("k.ask.q"), 1)

    def test_yes_and_no_are_described_by_both(self):
        node = JS[JS.index("  function nodeHtml(c, i) {"):JS.index("  // The problems in the same group as this one")]
        self.assertEqual(node.count('aria-describedby="ts-q${k.ask ? " ts-means" : ""}"'), 2)
        self.assertNotIn('aria-describedby="ts-q"', node)

    def test_its_style(self):
        css = (TOOL / "web" / "style.css").read_text(encoding="utf-8")
        self.assertIn(".ts-means { display: grid; gap: 2px; }", css)
        self.assertIn(".ts-means p { margin: 0; }", css)


if __name__ == "__main__":
    unittest.main()
