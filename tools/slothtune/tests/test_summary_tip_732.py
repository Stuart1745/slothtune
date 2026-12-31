"""Decision 732: pressing a link that unfolds a section no longer opens its tip card over what unfolded.

A control with a job keeps its tip for a hover, a press and hold, or Explain: a tap never both presses it
and opens its card. The links that unfold a section (a summary) were not counted as controls, so pressing
"How to think it through, step by step" on Troubleshoot's first page opened the pop-up and put the link's own
card over its first steps. The page's rule for what counts as a control is run here on a small tree."""

import json
import re
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"

# A tree small enough to read: each node is [tag, has a tip?, parent's index or None].
TREE = [
    ["section", False, None],     # 0
    ["details", False, 0],        # 1
    ["summary", True, 1],         # 2  a link that unfolds, with a tip
    ["span", False, 2],           # 3  its words
    ["span", True, 2],            # 4  a term with a card of its own, inside the link
    ["div", True, 1],             # 5  what unfolds, with a tip
    ["span", False, 5],           # 6  its words
    ["details", True, 0],         # 7  a section whose tip is on the whole fold
    ["summary", False, 7],        # 8  its link, no tip of its own
    ["button", True, 0],          # 9
    ["p", False, 0],              # 10
    ["span", True, 10],           # 11 a term in a line of text
]
# What is pressed -> does the press keep to the control's job (no card)?
PRESSES = {2: True, 3: True, 4: True, 8: True, 9: True, 6: False, 11: False}

FAKE = r"""
const TREE = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const nodes = TREE.map(([tag, tip, up]) => ({ tag, tip, up }));
nodes.forEach(n => {
  n.parent = n.up === null ? null : nodes[n.up];
  n.is = sel => sel.split(',').map(s => s.trim()).some(s => s === '[tip]' ? n.tip : s.replace('[href]', '') === n.tag);
  n.matches = n.is;
  n.closest = sel => { for (let x = n; x; x = x.parent) if (x.is(sel)) return x; return null; };
  n.contains = o => { for (let x = o; x; x = x.parent) if (x === n) return true; return false; };
});
const out = {};
for (const i of Object.keys(nodes)) {
  const e = { target: nodes[i] }, el = e.target.closest('[tip]');
  if (!el) continue;
  CTL
  out[i] = !!(COND);
}
console.log(JSON.stringify(out));
"""


class Tap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "learn.js").read_text(encoding="utf-8")
        at = cls.js.index("    const ctl = e.target.closest(")
        cls.ctl, cls.test = cls.js[at:].split("\n")[:2]

    def test_a_summary_is_on_both_lists(self):
        self.assertEqual(self.ctl.strip(), 'const ctl = e.target.closest("input, select, button, textarea, a[href], label, summary");')
        self.assertEqual(self.test.strip(), 'if (el.matches("input, select, button, textarea, summary") || el.closest("button, summary") || (ctl && el.contains(ctl))) {')

    def test_what_a_press_does_on_a_small_tree(self):
        cond = re.fullmatch(r"\s*if \((.*)\) \{", self.test).group(1)
        script = FAKE.replace("CTL", self.ctl.strip()).replace("COND", cond)
        out = subprocess.run(["node", "-e", script], input=json.dumps(TREE), capture_output=True, text=True,
                             encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = {int(k): v for k, v in json.loads(out.stdout).items()}
        for i, keeps_its_job in PRESSES.items():
            self.assertEqual(got[i], keeps_its_job, TREE[i])

    def test_the_card_still_comes_from_a_press_and_hold(self):
        press = self.js[self.js.index('document.addEventListener("slothtune:press", e => {'):]
        press = press[:press.index("  });")]
        self.assertIn("showFor(el)", press)
        self.assertNotIn("summary", press)

    def test_links_that_unfold_do_carry_tips(self):
        n = sum(len(re.findall(r"<summary[^>]*\bdata-tip=", p.read_text(encoding="utf-8"))) for p in WEB.glob("*.js"))
        n += len(re.findall(r"<summary[^>]*\bdata-tip=", (WEB / "index.html").read_text(encoding="utf-8")))
        self.assertGreaterEqual(n, 12)


if __name__ == "__main__":
    unittest.main()
