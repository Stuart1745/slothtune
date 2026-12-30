"""Decision 720: "No, start over" shows at once that it was pressed, and a second press does nothing.

Starting over writes it in the record and reads the robot and its files again. Until that came back the page
looked as if nothing had happened, and a second press wrote "started over" in the record twice. The same
pattern as "I did the fix": the button says what it is doing, both buttons wait, one press counts."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8")


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


def node(src, *args):
    out = subprocess.run(["node", "-e", src, *args], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


# The page around startOver: paint() notes whether the buttons were drawn waiting; the server answers when the
# test lets it, the way the test names.
PRESS = ("const did = [], how = process.argv[1], ends = [];\n"
         "let pickup = { t: 1, mine: [0] }, seen = false, current = { id: 'p', checks: [{}, {}] }, caseNow = { id: 'c' }, overs = new Set([0]),\n"
         "  answers = ['yes', null], again = 1, logFirst = false;\n"
         "const paint = () => did.push(!pickup ? 'paint: first page' : restarting ? 'paint: waiting' : 'paint: live');\n"
         "const focusNow = () => {}, resetWalk = () => { again = -1; };\n"
         "const caseSend = async body => { did.push('record: ' + body.how); if (how === 'left') current = null; };\n"
         "const App = { toast: t => did.push('toast: ' + t), api: (url, body) => new Promise(r => { did.push('asks: ' + body.action);\n"
         "  ends.push(() => r(how === 'down' ? null : { ok: true, ev: { id: 'p', checks: [{}, {}, {}] }, case: { id: 'c' } })); }) };\n"
         + cut("  let restarting = false;", "  // Decision 672: a deploy since then stopped at a step a person had called fine. The server asked")
         + "(async () => {\n"
           "  const a = startOver(); startOver(); startOver();\n"
           "  did.push('pressed three times');\n"
           "  await new Promise(r => setImmediate(r));\n"
           "  if (ends[0]) ends[0]();\n"
           "  await a;\n"
           "  did.push(restarting ? 'still waiting' : 'waits no more');\n"
           "  console.log(JSON.stringify({ did, pickup, seen, answers }));\n"
           "})();")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Press(unittest.TestCase):
    def test_the_buttons_wait_at_once_and_one_press_counts(self):
        r = node(PRESS, "answered")
        self.assertEqual(r["did"], ["paint: waiting", "record: start", "pressed three times", "asks: recheck", "paint: first page", "waits no more"])
        self.assertEqual((r["pickup"], r["seen"], r["answers"]), (None, False, [None, None, None]))

    def test_it_could_not_read_again_and_the_buttons_are_live(self):
        r = node(PRESS, "down")
        self.assertEqual(r["did"], ["paint: waiting", "record: start", "pressed three times", "asks: recheck", "toast: Couldn't start over.",
                                    "paint: live", "waits no more"])
        self.assertIsNotNone(r["pickup"], "the question is still open")

    def test_the_person_left_and_nothing_more_is_asked(self):
        r = node(PRESS, "left")
        self.assertEqual(r["did"], ["paint: waiting", "record: start", "pressed three times", "waits no more"])


class Look(unittest.TestCase):
    def test_the_button_says_what_it_is_doing(self):
        card = cut("  function pickupHtml(c) {", "  // The fix held on its check: now the robot itself.")
        self.assertIn('data-start-over data-tip="trouble.start-over" data-quiet${restarting ? \' disabled aria-busy="true"\' : ""}>', card)
        self.assertIn('<span class="ts-a-t">Starting over\\u2026</span><span class="ts-a-d">Reading the robot and its files again.</span>', card)
        self.assertIn('data-carry data-tip="trouble.carry" data-quiet${restarting ? " disabled" : ""}>', card)

    def test_a_waiting_button_keeps_its_full_ink(self):
        # The same rule as "I did the fix": what a waiting button says must stay easy to read.
        self.assertIn('.ts-answer > .btn[aria-busy="true"] { opacity: 1; cursor: progress; }', CSS)

    def test_a_key_press_goes_through_the_button(self):
        # Y and N press the buttons on the page, and a button that waits takes no press.
        self.assertIn('$$("[data-start-over]", root).forEach(b => b.onclick = () => startOver());', JS)
        self.assertIn("if (!current || restarting) return;", JS)


if __name__ == "__main__":
    unittest.main()
