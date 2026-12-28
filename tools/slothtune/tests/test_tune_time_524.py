"""Decision 524: the auto-tune's start window says about how long the tune takes, as its choices are made.

The sums run under Node, taken from the page's own source; the counts are held to the tuner's.
"""

import json
import os
import re
import subprocess
import unittest

from slothtune import autotune

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def page():
    with open(os.path.join(WEB, "autotune.js"), encoding="utf-8") as fh:
        return fh.read()


def said(cases):
    t = page()
    code = t[t.index("  const RUN_S = {"):t.index("  const podName") if t.index("  const podName") > t.index("  const RUN_S = {")
             else t.index("  // What a round does on the robot")]
    body = f"{code}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(c => [tuneSeconds(c), timeSaid(c)])));"
    out = subprocess.run(["node", "-"], input=body, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class HowLong(unittest.TestCase):
    def test_one_loop_says_a_round_and_the_first_question(self):
        (one, a), (nine, b), (ff, c), (until, d) = said([
            {"loop": "steer", "levels": 1, "repeats": 1}, {"loop": "steer", "levels": 3, "repeats": 3},
            {"loop": "drive", "levels": 1, "repeats": 1, "ff": True, "floor": True},
            {"loop": "steer", "levels": 1, "repeats": 1, "until": True}])
        self.assertEqual((one["round"], one["ask"]), (9, 45))
        self.assertEqual(nine["round"], 81)
        self.assertIn("(9 runs)", b)
        self.assertEqual(ff["ask"], ff["ff"] + 40)
        self.assertIn("feedforward first", c)
        self.assertIn("first question", a)
        self.assertNotIn("question", d)

    def test_everything_adds_its_stages_and_offers_the_shorter_way(self):
        (one, a), (avg, b), (floor, _), (_, d) = said([
            {"full": True, "levels": 1, "repeats": 1}, {"full": True, "levels": 3, "repeats": 3},
            {"full": True, "levels": 1, "repeats": 1, "floor": True}, {"full": True, "levels": 1, "repeats": 1, "until": True}])
        # The simulator's whole tune: 879 s, its heading done in one round of the twelve allowed for.
        self.assertGreater(one["most"], 879)
        self.assertLess(one["most"], 879 * 1.5)
        self.assertLess(floor["most"], one["most"])
        self.assertGreater(avg["most"], 4 * one["most"])
        self.assertNotIn("one run a round", a)
        self.assertIn("With one run a round", b)
        self.assertRegex(b, r"\d h")
        self.assertIn("No set time", d)

    def test_the_counts_are_the_tuners(self):
        n = {k: int(v) for k, v in re.findall(r"(STAGE_ROUNDS|FF_RUNS|ASK_EVERY) = (\d+)", page())}
        self.assertEqual(n["FF_RUNS"], autotune.FF_RUNS)
        self.assertEqual(n["ASK_EVERY"], autotune.CHECK_EVERY)
        import inspect
        self.assertEqual(n["STAGE_ROUNDS"], inspect.signature(autotune.FullTune.__init__).parameters["stage_rounds"].default)

    def test_the_window_shows_it(self):
        t = page()
        self.assertIn('id="at-time" role="status" data-tip="autotune.time"', t)
        self.assertIn('root.addEventListener("change", sayTime);', t)


if __name__ == "__main__":
    unittest.main()
