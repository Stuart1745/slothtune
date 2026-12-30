"""Decision 688: the network check's note is off the answer buttons.

Since decision 684 the walk says "Checked the networks" in a note at the bottom of the screen for 9 s. At
1536x740 that is where Yes and No are: the two buttons a person presses next lay under it. In the walk the
note now sits under the header and says only that the check ran; what it found is on the page."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
APP = (WEB / "app.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
HTML = (WEB / "index.html").read_text(encoding="utf-8")

# app.js's toast, with a page of one element.
TOAST = ("const did = [], t = { hidden: true, textContent: '', classList: { toggle: (c, on) => did.push([c, on]) }, append: () => {} };\n"
         "const $ = () => t, document = { createElement: () => ({ dataset: {} }) };\nconst setTimeout = () => 0, clearTimeout = () => {};\n"
         "const A = {\n" + APP[APP.index("  toast(msg, ms = 3200, act) {"):APP.index("  toast(msg, ms = 3200, act) {") + APP[APP.index("  toast(msg, ms = 3200, act) {"):].index("\n  },\n") + 5]
         + "};\nfor (const act of JSON.parse(process.argv[1])) A.toast('x', 100, act || undefined);\nconsole.log(JSON.stringify(did));")
# trouble.js's netQuietly.
QUIET = ("const said = [];\nconst App = { checkNetworks: async () => ({ ok: true }), toast: (msg, ms, act) => said.push([msg, ms, act.label, act.top]) };\n"
         + JS[JS.index("  async function netQuietly(again) {"):JS.index('  // "I fixed it, check again": ask the robot and the files again')]
         + "netQuietly(false).then(() => netQuietly(true)).then(() => console.log(JSON.stringify(said)));")


def node(script, *args):
    out = subprocess.run(["node", "-e", script, *args], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class NoteTest(unittest.TestCase):
    def test_a_note_goes_to_the_top_only_when_asked(self):
        got = node(TOAST, json.dumps([None, {"label": "Deploy", "tip": "x"}, {"label": "See", "tip": "x", "top": True}, None]))
        self.assertEqual(got, [["top", False], ["top", False], ["top", True], ["top", False]], "and the next one is back at the bottom")

    def test_the_walks_network_check_asks_for_the_top_and_says_only_that_it_ran(self):
        self.assertEqual(node(QUIET), [["Checked the networks.", 9000, "See all it checked", True],
                                       ["Checked the networks again.", 9000, "See all it checked", True]])

    def test_no_other_note_moves(self):
        self.assertEqual(JS.count("top: true"), 1)
        self.assertEqual(APP.count("top: true"), 0)


class PlaceTest(unittest.TestCase):
    def test_under_the_header_and_under_the_e_stop_note_when_that_shows(self):
        self.assertIn(".toast.top { bottom: auto; top: calc(var(--top-h) + var(--bar-h) + 8px); }\n", CSS)
        self.assertIn(".estop-note:not([hidden]) ~ .toast.top { top: calc(var(--top-h) + var(--bar-h) + 76px); }\n", CSS)
        self.assertLess(CSS.index("\n.toast {"), CSS.index("\n.toast.top {"), "after the rule it changes")

    def test_the_e_stop_note_comes_before_the_note_in_the_page(self):
        """The rule above reaches the note from the e-stop note: both under the body, in that order."""
        a, b = HTML.index('<div id="estop-note"'), HTML.index('<div id="toast"')
        self.assertLess(a, b)
        self.assertEqual(HTML[:a].count("<div") - HTML[:a].count("</div>"), HTML[:b].count("<div") - HTML[:b].count("</div>"), "the same parent")


if __name__ == "__main__":
    unittest.main()
