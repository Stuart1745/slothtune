"""Decision 156 follow-ups found while merging the four slices."""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(__file__), "..", "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class NoInlineSpread(unittest.TestCase):
    def test_no_row_spreads_with_an_inline_style(self):
        # .row.spread replaced 28 of these; learn.js's two were left while another branch owned it.
        for name in sorted(os.listdir(WEB)):
            if name.endswith(".js"):
                with self.subTest(file=name):
                    self.assertFalse(re.findall(r'style="justify-content:\s*space-between"', read(name)))


class GoalsSaidOnce(unittest.TestCase):
    def test_the_next_step_card_does_not_repeat_a_summary_that_counts_goals(self):
        t = read("tune.js")
        self.assertIn('T.length && !/goals met/.test(rep.summary || "")', t)
        # Decision 261: the score explains itself (its card says how each goal earned its points).
        self.assertIn('`<p class="small"><span ${scoreAttr}>Score ${rep.score}</span>.</p>`', t)


class LastVerdictStepsAside(unittest.TestCase):
    def test_a_live_run_hides_the_previous_runs_next_step_and_advice(self):
        t = read("tune.js")
        self.assertIn("""<p id="live-side" class="small muted" hidden>This run's goals and advice appear here when it ends.</p>""", t)
        self.assertIn("if (on && sideWas === null) { sideWas = next.hidden; next.hidden = true; }", t)
        self.assertIn("else if (!on && sideWas !== null) { next.hidden = sideWas; sideWas = null; }", t)
        # The panes' own painter re-shows them on any change inside, so it is the one that hides them.
        self.assertIn("setHidden(box, liveOn || !ids.some(id => has[id]));", t)
        self.assertNotIn("box.hidden = liveOn", t)


if __name__ == "__main__":
    unittest.main()
