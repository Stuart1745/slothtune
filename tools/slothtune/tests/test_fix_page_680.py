"""Decisions 680 and 681: the fix step says only what belongs on it, and a long code word in a fix wraps.

680: after a No, the fix step still showed the network check's warning with "Press No if you agree" under it,
where there is no No to press, and a second button for the network check right above "I did the fix", which
runs that same check (678). Now the fix step shows what was found and nothing about answering, and where
"I did the fix" runs the network check it is the only button for it.

681: one fix names a line of code with no space in it; its card grew wider than the column to hold it."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")
CSS = (WEB / "style.css").read_text(encoding="utf-8")


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


def node(script, arg="null"):
    out = subprocess.run(["node", "-e", script, arg], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


# knownHtml alone, with the answer given to check 0 set for each case.
KNOWN = ("const esc = s => String(s), findingFixesHtml = () => '', WHO_SAYS = {}, App = { connected: () => false };\nlet current = null, answers = [];\n"
         + cut("  const agoShort = s =>", "  // Decision 394: what the test this check asks for said")
         + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([k, a]) => { answers = [a]; return knownHtml(k, 0); })));")
NET = {"net": ["ds-version"]}
WARN = {"suggest": "no", "suggest_by": "net", "evidence": ["No adapter on the robot's network yet"], "net": "said", "auto": NET}


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PageTest(unittest.TestCase):
    def test_the_fix_step_does_not_ask_for_an_answer_already_given(self):
        asked, fixing, again = node(KNOWN, json.dumps([[WARN, None], [WARN, "no"], [WARN, "yes"]]))
        for html in (asked, again):
            self.assertIn("<span>Press No if you agree.</span>", html, "the question still says how to answer")
        self.assertNotIn("Press No", fixing)
        self.assertNotIn("if you agree", fixing)
        for html in (asked, fixing):
            self.assertIn("<b>The network check has a warning here:</b><span>No adapter on the robot's network yet</span>", html, "what was found stays")

    def test_the_fix_step_shows_only_what_was_found(self):
        # Decision 694: a check only the robot answers has no box of its own any more (the Answer from row says it).
        hints = [{"net": "unrun", "auto": NET}, {"net": "quiet", "auto": NET},
                 {"not_judged": "no swerve folder"}, {"suggest": "yes", "suggest_by": "net"}, {"suggest": "yes", "suggest_by": "files"}]
        asked = node(KNOWN, json.dumps([[k, None] for k in hints]))
        fixing = node(KNOWN, json.dumps([[k, "no"] for k in hints]))
        for k, html in zip(hints, asked):
            self.assertTrue(html, f"the question keeps its hint: {k}")
        self.assertEqual(fixing, [""] * len(hints), "no hint to connect, no offer of the network check, no 'looks fine'")

    def test_what_the_tool_found_shows_on_both(self):
        k = {"auto_answer": "no", "evidence": ["The files say so"]}
        for html in node(KNOWN, json.dumps([[k, None], [k, "no"]])):
            self.assertIn("<b>The tool found: not fine.</b><span>The files say so</span>", html)


class WiringTest(unittest.TestCase):
    def setUp(self):
        self.node = cut("  function nodeHtml(c, i) {", '<div class="ts-node-foot">')

    def test_one_button_for_the_network_check_on_the_fix_step(self):
        self.assertIn('const netAgain = k.net === "said";', self.node)
        self.assertIn('const goFix = netAgain && (k.action || {}).type === "netcheck" ? (lightsButton(k) || dep ? `<div class="row">${lightsButton(k)}${dep}</div>` : "")', self.node)
        self.assertIn(': dep ? row(dep) || `<div class="row">${dep}</div>` : go;', self.node)   # decision 756: Deploy joins the row
        self.assertIn("${flipsHtml(k, i)}${goFix}`", self.node, "the fix step")
        self.assertNotIn("${flipsHtml(k, i)}${go}`", self.node)
        self.assertIn('${fixing ? "" : `${look}${row(noRunHtml(k))}`}', self.node, "the question and the test again keep the check's own button")

    def test_i_did_the_fix_runs_it_exactly_where_the_button_is_dropped(self):
        self.assertIn('if (current.checks[i].net === "said") await netQuietly(true);', JS)   # decision 684: with no window
        self.assertIn('["I did the fix", netAgain ? "The network check runs again."', JS)   # decision 712: one name for it

    def test_the_fix_step_is_told_by_the_answer(self):
        known = cut("  function knownHtml(k, i) {", "  // Decision 394: what the test this check asks for said")
        self.assertIn('const fixing = answers[i] === "no";', known)
        self.assertIn('const retest = again === i, fixing = a === "no";', self.node, "the same rule the page itself uses")
        self.assertLess(known.index('if (k.suggest === "no")'), known.index('if (fixing) return "";'))
        self.assertLess(known.index('if (fixing) return "";'), known.index('if (k.suggest === "yes"'))


class LongWordTest(unittest.TestCase):
    def test_a_fix_wraps_a_word_longer_than_its_column(self):
        rule = re.search(r"^\.ts-fixit \{([^}]*)\}", CSS, re.M).group(1)
        self.assertIn("overflow-wrap: anywhere", rule)
        self.assertIn("min-width: 0", rule, "a grid would otherwise grow to its longest word")
        self.assertIn(".ts-fixit > * { min-width: 0; }", CSS)


if __name__ == "__main__":
    unittest.main()
