"""Decision 154 follow-ups found while merging the four slices: the leftovers each slice saw outside its own."""

import inspect
import os
import re
import unittest

from slothtune import cli

WEB = os.path.join(os.path.dirname(__file__), "..", "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class NoInlineRowWrap(unittest.TestCase):
    def test_no_row_carries_flex_wrap_inline(self):
        # .row already wraps (style.css); the audit removed 47 copies, these were in files other slices owned.
        for name in sorted(os.listdir(WEB)):
            if name.endswith(".js"):
                with self.subTest(file=name):
                    self.assertFalse(re.findall(r'class="row[^"]*"[^>]*style="[^"]*flex-wrap:\s*wrap', read(name)))

    def test_the_override_seconds_box_uses_the_width_class(self):
        self.assertIn('<input class="in-5" id="ovr-secs"', read("motors.js"))


class GuideTipMatchesItsPlace(unittest.TestCase):
    def test_the_guide_tip_says_what_it_holds(self):
        # Decision 293: Day and the Guide are one page, the Guide: every step, and the next one.
        # Decision 438: the Guide opens from each stage's "Guide steps"; the bar's Checklist button is the
        # Pre-flight and Post-flight forms, so the old tab.guide tip is gone.
        tips = read("tips.js")
        tip = re.search(r'"stage\.steps": \[(.*?)\],', tips, re.S).group(1)
        self.assertNotIn("Start here", tip)
        self.assertNotIn("Day", tip)
        self.assertIn("every step of every stage", tip)
        self.assertNotIn('"tab.guide"', tips)
        forms = re.search(r'"tab\.match": \[(.*?)\],', tips, re.S).group(1)
        self.assertIn("Pre-flight", forms)
        self.assertIn("Post-flight", forms)


class CliInstallersSpeakPlainly(unittest.TestCase):
    def test_both_failures_go_through_plain_error(self):
        src = inspect.getsource(cli.cmd_installers)
        self.assertEqual(src.count("I.plain_error(e)"), 2)
        self.assertNotIn('out.fail(f"{e} ', src)


class NoDeadTipline(unittest.TestCase):
    def test_nothing_names_explains_old_per_control_line(self):
        for name in ("style.css", "howto.js", "tune.js", "learn.js"):
            with self.subTest(file=name):
                self.assertNotIn("tipline", read(name))


if __name__ == "__main__":
    unittest.main()
