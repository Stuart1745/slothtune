"""Decision 695: the Fix step fits a laptop's window too.

After decision 694 the only pages of the walk that scrolled inside their card at 1536x740 were eight Fix
steps: a table of settings to flip, or a long list of steps, under a cause and a fix that each took a line
for their lead. The cause and a one-sentence fix run on from their leads, and on a short window the table's
rows, the card's parts and the problem's title bar sit a little closer."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
NODE = JS[JS.index("  function nodeHtml(c, i) {"):JS.index("  // The problems in the same group as this one")]
SHORT = CSS[CSS.index("@media (max-height: 820px) {\n  .ts-board.ts-pick"):]
SHORT = SHORT[:SHORT.index("\n}\n")]

FIX = ("const esc = s => String(s);\n"
       + JS[JS.index("  function sentences(text) {"):JS.index("  function nodeHtml(c, i) {")]
       + "const fixit = k => `" + NODE[NODE.index('<div class="ts-fixit">'):NODE.index("</div>\n", NODE.index('<div class="ts-fixit">')) + 6] + "`;\n"
       + "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(fix => fixit({ fix }))));")


class TheWords(unittest.TestCase):
    def test_the_cause_runs_on_from_its_lead(self):
        self.assertIn('<div class="ts-note${found ? "" : " bad"}"><span><b>Cause:</b> ${esc(k.if_no)}</span></div>', NODE)
        self.assertNotIn("<b>Cause:</b><span>", NODE)

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_a_fix_of_one_sentence_runs_on_and_a_longer_one_is_a_list(self):
        out = subprocess.run(["node", "-e", FIX, json.dumps(["Tighten the plug.", "Unplug it. Look at the pins. Plug it back in."])],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        if out.returncode:
            raise AssertionError(out.stderr)
        one, many = json.loads(out.stdout)
        self.assertEqual(one, '<div class="ts-fixit"><span><b>How to fix it:</b> Tighten the plug.</span></div>')
        self.assertTrue(many.startswith('<div class="ts-fixit"><b class="ts-fixhead">How to fix it, one step at a time:</b><ol class="ts-do"><li>Unplug it.</li>'), many)
        self.assertEqual(many.count("<li>"), 3)


class TheShortWindow(unittest.TestCase):
    def test_the_rules_are_in_the_short_window_block(self):
        for rule in ("  table.t.ts-flips th, table.t.ts-flips td { padding: 1px 8px; }", "  .ts-head { padding-top: 6px; padding-bottom: 6px; }",
                     "  .ts-node, .ts-node-body { gap: 6px; }"):
            self.assertIn(rule, SHORT)

    def test_a_tall_window_keeps_its_room(self):
        self.assertIn("\ntable.t.ts-flips th, table.t.ts-flips td { padding: 3px 8px; vertical-align: middle; }", CSS)
        self.assertIn("\n.ts-node, .ts-node-body { display: grid; gap: 12px; align-content: start; }", CSS)


if __name__ == "__main__":
    unittest.main()
