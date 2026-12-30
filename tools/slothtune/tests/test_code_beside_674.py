"""Decisions 674 and 675: what shows beside the question.

674: thirteen checks show the lines of the robot's own code they ask about (decision 513). In the question
card those lines pushed the rest of the card out of sight on a laptop: ten of them scrolled inside it, by up to
256 px. The lines now take the picture's place beside the question, at the pane's width.

675: since the first page ("Is this what you see?") the first check of every problem opened with What we tried
beside it instead of its picture, because the first page counted as the first check's page."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import codelines, diagnose

WEB = Path(__file__).resolve().parent.parent / "web"


def node(js):
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class PageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        cls.css = (WEB / "style.css").read_text(encoding="utf-8")
        cls.tips = (WEB / "tips.js").read_text(encoding="utf-8")

    def _fn(self, name, until):
        return self.js[self.js.index(f"function {name}"):self.js.index(f"function {until}")]

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_which_checks_show_their_code_beside_the_question(self):
        rule = next(line for line in self.js.splitlines() if line.strip().startswith("const codeBeside = "))
        rows = {"rows": [{"file": "Drive.java", "line": 44, "code": "private boolean fieldR = true;"}]}
        checks = [{"code": rows}, {"code": rows, "figure": "x.svg"}, {"code": rows, "diagram": {"see": "can"}},
                  {"code": rows, "handtest": "steer"}, {"code": {"rows": [], "said": "This robot's code makes no SPARK MAX."}}, {}, None]
        got = node(rule + f"\nconsole.log(JSON.stringify({json.dumps(checks)}.map(codeBeside)));")
        self.assertEqual(got, [True, False, False, False, False, False, False])

    def test_the_card_says_where_the_lines_are(self):
        card = self._fn("nodeHtml", "nearHtml")
        self.assertIn("const code = codeBeside(k) ? `<p class=\"ts-code-at\">The lines it asks about are under <b>This robot's code</b>, "
                      "beside this question.</p>` : codeHtml(k);", card)
        self.assertIn("const look = `${howHtmlOf(k)}${code}${au.log ?", card)
        self.assertIn(".ts-code-at { margin: 0; font-size: 14px; }", self.css)

    def test_the_lines_take_the_pictures_place(self):
        paint = self.js[self.js.index("function paint()"):]
        self.assertIn("const codeAt = codeBeside(k) ? at : -1;", paint)
        self.assertIn(': codeAt >= 0 ? `<div class="ts-code-pane">${codeHtml(k)}</div>` : "";', paint)
        self.assertIn('codeAt >= 0 ? `<button ${sideOn("pic")} data-tip="trouble.side-code" data-quiet>This robot\'s code</button>`', paint)
        self.assertIn('"trouble.side-code": [', self.tips)

    def test_no_check_that_shows_code_has_a_picture_today(self):
        """So all of them show their lines beside the question. One that gains a picture keeps its lines in the
        card (the rule above), which is the reason to look at that page again, not a fault."""
        for sid, short in codelines.ASKS:
            k = next(c for c in diagnose.BY_ID[sid]["checks"] if c.get("short") == short)
            self.assertFalse(k.get("handtest") or k.get("figure") or k.get("diagram"), (sid, short))

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_the_first_check_opens_on_its_picture(self):
        paint = self.js[self.js.index("function paint()"):]
        chooses = paint[paint.index("    const key = `${c.id}:"):]
        chooses = chooses[:chooses.index('sideTab = sideKeep;') + len('sideTab = sideKeep;')]
        js = ('let sideFor = "", sideTab = "case", sideKeep = "case";\n'
              "function shown(c, at, seen, pic) {\n" + chooses + "\n  return sideTab;\n}\n"
              'const p = { id: "can_errors" }, out = [];\n'
              'out.push(shown(p, 0, false, ""));            // the first page: no picture\n'
              'out.push(shown(p, 0, true, "<picture>"));    // "Yes, that\'s it": check 1, which has one\n'
              'sideTab = "case";                            // the person picks What we tried\n'
              'out.push(shown(p, 0, true, "<picture>"));    // the same check painted again: their choice stays\n'
              'out.push(shown(p, 1, true, ""));             // the next check has none\n'
              'out.push(shown(p, 2, true, "<picture>"));    // the one after has\n'
              "console.log(JSON.stringify(out));")
        self.assertEqual(node(js), ["case", "pic", "case", "case", "pic"])
        self.assertIn('const key = `${c.id}:${seen ? at : "first page"}`;', paint)


if __name__ == "__main__":
    unittest.main()
