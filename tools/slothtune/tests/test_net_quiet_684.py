"""Decision 684: in the walk, the network check answers on the page.

Pressed from a problem's walk, the network check opened its window: thirty lines on versions, the VPN and
the internet under "Fix each one marked FAIL, then check again". A second guide in the middle of the first.
Now, from the walk, the window closes when the check is done and the answer shows on the checks it looks
at; a short message and the check's line in What we tried hold the window one press away. Everywhere else
the window opens as before, and a check that could not run still says so in it."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")
APP = (WEB / "app.js").read_text(encoding="utf-8")


def node(script, *args):
    out = subprocess.run(["node", "-e", script, *args], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


# app.js's checkNetworks with the window, the server and the modal stood in for.
CHECK = ("const did = [];\nconst reply = JSON.parse(process.argv[1]);\n"
         "const App = { modal: () => did.push('busy'), closeModal: () => did.push('closed'), api: async () => { did.push('asked'); return reply; } };\n"
         + APP[APP.index("let netHeld = null;"):APP.index("function netWindow(r) {")]
         + "function netWindow(r) { did.push(r === reply ? 'window' : 'another window'); }\n"
         + APP[APP.index("App.checkNetworks = checkNetworks;"):APP.index("App.netHeld = () => !!netHeld;")]
         + "App.netHeld = () => !!netHeld;\n"
         "const steps = JSON.parse(process.argv[2]);\n"
         "(async () => { const out = []; for (const s of steps) { did.length = 0;\n"
         "  const r = s === 'window' ? App.netWindow() : await checkNetworks(s);\n"
         "  if (r && r.then) await r;\n"
         "  out.push([did.slice(), App.netHeld()]); }\n"
         "  console.log(JSON.stringify(out)); })();")
# trouble.js's netQuietly.
QUIET = ("const said = [];\nconst reply = JSON.parse(process.argv[1]);\n"
         "const App = { checkNetworks: async o => { said.push(o); return reply; }, toast: (msg, ms, act) => said.push([msg, ms, act.label, act.tip, typeof act.go]) };\n"
         + JS[JS.index("  async function netQuietly(again) {"):JS.index('  // "I fixed it, check again": ask the robot and the files again')]
         + "netQuietly(process.argv[2] === 'again').then(r => console.log(JSON.stringify([said, r === reply])));")
GOOD = json.dumps({"ok": True, "checks": []})


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class WindowTest(unittest.TestCase):
    def test_asked_as_always_it_opens_its_window(self):
        for opts in (None, {}, {"quiet": False}, {"isTrusted": True}):
            self.assertEqual(node(CHECK, GOOD, json.dumps([opts])), [[["busy", "asked", "window"], True]], opts)

    def test_asked_by_the_walk_it_closes_when_done(self):
        self.assertEqual(node(CHECK, GOOD, json.dumps([{"quiet": True}])), [[["busy", "asked", "closed"], True]])

    def test_a_check_that_could_not_run_says_so_in_the_window(self):
        bad = json.dumps({"error": "PowerShell would not start."})
        self.assertEqual(node(CHECK, bad, json.dumps([{"quiet": True}])), [[["busy", "asked", "window"], False]])

    def test_the_window_is_one_press_away_and_does_not_check_again(self):
        got = node(CHECK, GOOD, json.dumps([{"quiet": True}, "window", "window"]))
        self.assertEqual(got[1:], [[["window"], True], [["window"], True]], "the same result, no 15 seconds more")

    def test_with_nothing_held_that_press_runs_the_check(self):
        """The page was loaded again since: there is no result to show, so it makes one."""
        self.assertEqual(node(CHECK, GOOD, json.dumps(["window"])), [[["busy", "asked", "window"], True]])


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class WalkTest(unittest.TestCase):
    def test_the_walk_asks_quietly_and_says_it_ran(self):
        said, same = node(QUIET, GOOD, "")
        self.assertTrue(same, "what it found goes back to the caller")
        self.assertEqual(said, [{"quiet": True}, ["Checked the networks. What it found is on each check it looks at.", 9000,
                                                 "See all it checked", "net.window", "function"]])

    def test_after_a_fix_it_says_again(self):
        said, _ = node(QUIET, GOOD, "again")
        self.assertEqual(said[1][0], "Checked the networks again. What it found is on each check it looks at.")

    def test_a_check_that_could_not_run_gets_no_such_message(self):
        said, _ = node(QUIET, json.dumps({"error": "PowerShell would not start."}), "")
        self.assertEqual(said, [{"quiet": True}], "its window is open with the reason")


class WiringTest(unittest.TestCase):
    def test_the_three_presses_in_the_walk_are_quiet(self):
        self.assertIn("      netQuietly().then(() => { if (id) open(id); });", JS, "the first page's offer and a check's own button")
        self.assertIn('    if (current.checks[i].net === "said") await netQuietly(true);', JS, "I did the fix")
        self.assertEqual(JS.count("App.checkNetworks("), 2, "netQuietly itself, and the list's button")

    def test_the_list_and_get_connected_open_the_window_as_before(self):
        self.assertIn('$("#tr-net", root).onclick = () => App.checkNetworks();', JS)
        self.assertIn('$("#cc-net", root).onclick = () => { App.closeModal(); checkNetworks(); };', APP)
        self.assertIn('$("#nc-again", root).onclick = checkNetworks;', APP, "a click hands it an event, which is not { quiet: true }")
        self.assertIn("if (opts && opts.quiet === true && netHeld) { App.closeModal(); return r; }", APP)

    def test_its_line_in_what_we_tried_holds_the_window(self):
        line = JS[JS.index('    } else if (e.kind === "netcheck") {'):JS.index('    } else if (e.kind === "faults")')]
        self.assertIn('btn = live && App.netHeld() && caseNow && i === caseNow.entries.map(x => x.kind).lastIndexOf("netcheck")', line)
        self.assertIn('<button class="btn small" data-net-all data-tip="net.window" data-quiet>See all it checked</button>', line)
        self.assertIn('$$("[data-net-all]", el).forEach(b => b.onclick = () => App.netWindow());', JS)

    def test_the_button_has_its_tip(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('"net.window": [', tips)


if __name__ == "__main__":
    unittest.main()
