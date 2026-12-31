"""Decision 734: the network report opens at its top, with what to fix first.

"Check the networks" opens a window with every line the check read: two dozen, most of them fine. The focus
went to its Close button, at the far end, so the window opened scrolled to the last line (the internet, which
is optional) and the lines to fix were somewhere above. The window now opens at its top, says how many lines
there are to fix and to look at, shows those first with the part of the check each came from, and folds every
line it read under them. The walk's "See all it checked" opens that fold. The page's own function is run here
in node on made-up answers."""

import json
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "app.js").read_text(encoding="utf-8")
TROUBLE = (WEB / "trouble.js").read_text(encoding="utf-8")
# Decision 738: the window splits a long explanation with the walk's own splitter, so that runs here too.
SENTENCES = TROUBLE[TROUBLE.index("  function sentences(text) {"):TROUBLE.index("  // How to check: what to do first, on a line of its own")]

SCRIPT = ("let html = '';\n"
          "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');\n"
          "const App = { modal: h => { html = h; } };\n"
          "const Learn = { chips: () => '' };\n"
          "const Trouble = (() => {\n" + SENTENCES + "  return { sentences };\n})();\n"
          + APP[APP.index("function netWindow(r, all) {"):APP.index("App.checkNetworks = checkNetworks;")]
          + "const [reply, all] = JSON.parse(process.argv[1]);\nnetWindow(reply, all);\nconsole.log(html);")

LINES = [
    {"group": "Driver Station", "level": "ok", "title": "A fine line", "why": "why one"},
    {"group": "Driver Station", "level": "fail", "title": "A broken line", "why": "why two"},
    {"group": "Firewall", "level": "warn", "title": "A doubtful line", "why": "why three"},
    {"group": "Firewall", "level": "info", "title": "A line to know", "why": "why four"},
    {"group": "Internet (optional)", "level": "fail", "title": "A second broken line", "why": "why five"},
]
TITLES = [c["title"] for c in LINES]


def window(reply, everything=False):
    out = subprocess.run(["node", "-e", SCRIPT, json.dumps([reply, everything])], capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return out.stdout


class Window(unittest.TestCase):
    def test_what_to_fix_is_first_then_what_to_look_at_then_every_line(self):
        html = window({"ok": False, "checks": LINES})
        fold = html.index('<details class="nc-all">')
        self.assertLess(html.index("<h3>To fix</h3>"), html.index("<h3>To look at</h3>"))
        self.assertLess(html.index("<h3>To look at</h3>"), fold)
        top, rest = html[:fold], html[fold:]
        self.assertIn("<b>2 lines to fix</b>, then check again. 1 line to look at when there is time.", top)
        at = [top.index(t) for t in ("A broken line", "A second broken line", "A doubtful line")]
        self.assertEqual(at, sorted(at))
        self.assertNotIn("A fine line", top)
        self.assertNotIn("A line to know", top)
        # Each says which part of the check it came from; in the full list the headings say it.
        self.assertIn('<span class="small muted nc-where">Driver Station</span>', top)
        self.assertEqual(top.count("nc-where"), 3)
        self.assertNotIn("nc-where", rest)
        # Every line, in the order the check read them, under its part's heading.
        at = [rest.index(t) for t in TITLES]
        self.assertEqual(at, sorted(at))
        for name in ("Driver Station", "Firewall", "Internet (optional)"):
            self.assertIn(f"<h3>{name}</h3>", rest)
        self.assertIn("Everything it checked: 5 lines</summary>", rest)

    def test_it_opens_at_its_top(self):
        html = window({"ok": False, "checks": LINES})
        self.assertNotIn("autofocus", html)
        self.assertIn('<div class="row" data-nofocus><button class="btn" id="nc-again"', html)
        self.assertIn('    $("#modal .modal-box").scrollTop = 0;', APP[APP.index("function netWindow(r, all) {"):APP.index("App.checkNetworks = checkNetworks;")])
        # App.modal: with data-nofocus inside it, the dialog itself takes the focus.
        self.assertIn('if (first && !$("#modal-body [data-nofocus]")) first.focus();', APP)

    def test_the_walk_asks_for_every_line_and_gets_it_open(self):
        self.assertIn('<details class="nc-all" open>', window({"ok": False, "checks": LINES}, True))
        self.assertIn("App.netWindow = () => (netHeld ? netWindow(netHeld, true) : checkNetworks());", APP)
        self.assertIn("  netWindow(r);\n", APP[APP.index("async function checkNetworks(opts) {"):APP.index("function netWindow(r, all) {")])

    def test_nothing_wrong_says_so_and_shows_no_empty_heading(self):
        fine = [c for c in LINES if c["level"] in ("ok", "info")]
        html = window({"ok": True, "checks": fine})
        self.assertIn("<p><b>Nothing blocking.</b></p>", html)
        self.assertNotIn("<h3>To fix</h3>", html)
        self.assertNotIn("<h3>To look at</h3>", html)
        self.assertIn('<details class="nc-all">', html)
        html = window({"ok": True, "checks": fine + [LINES[2]]})
        self.assertIn("<p><b>Nothing blocking.</b> 1 line to look at when there is time.</p>", html)
        self.assertIn("<h3>To look at</h3>", html)

    def test_the_one_time_fix_sits_with_what_to_fix(self):
        html = window({"ok": False, "checks": LINES, "fix": "Set-Something 500"})
        self.assertLess(html.index("<h3>To fix</h3>"), html.index("One-time fix, as Administrator."))
        self.assertLess(html.index("One-time fix, as Administrator."), html.index('<details class="nc-all">'))

    def test_a_check_that_could_not_run_still_says_so(self):
        html = window({"error": "It could not run."})
        self.assertIn('<div class="callout warn">It could not run.</div>', html)
        self.assertNotIn("nc-all", html)
        self.assertNotIn('id="nc-save"', html)

    def test_its_styles_and_its_tip(self):
        css = (WEB / "style.css").read_text(encoding="utf-8")
        self.assertIn(".nc-all > summary { cursor: pointer; padding: 8px 0; font-weight: 600; }", css)
        self.assertIn(".nc-where { margin-left: auto; }", css)
        self.assertIn('"net.all": ["Every line the check read, in the order it read them', (WEB / "tips.js").read_text(encoding="utf-8"))
        self.assertIn('<summary data-tip="net.all">', APP)


if __name__ == "__main__":
    unittest.main()
