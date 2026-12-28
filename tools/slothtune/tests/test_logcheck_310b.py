"""Decision 310b: the match log checker in Troubleshoot too (Stuart 12-11: "a version of the match log
checker inside of the troubleshooting tab ... while we are troubleshooting things in the shop"). One
checker, logcheck.js, mounted in two places: Match checks' Post-flight and Troubleshoot's From the logs."""

import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class OneChecker(unittest.TestCase):
    def test_it_loads_before_both_places(self):
        scripts = re.findall(r'<script src="([^"]+)"', read("index.html"))
        self.assertLess(scripts.index("logcheck.js"), scripts.index("trouble.js"))
        self.assertLess(scripts.index("logcheck.js"), scripts.index("match.js"))
        self.assertEqual(scripts[-1], "installers.js")

    def test_match_checks_mounts_it_not_a_copy(self):
        m = read("match.js")
        self.assertIn("LogCheck.create(", m)
        self.assertIn('key: "pm", shop: false, closeLabel: "Back to the checklist"', m)
        for gone in ("function openIssue", "function paintReport", "function watchPull", "/api/postmatch"):
            self.assertNotIn(gone, m)

    def test_troubleshoot_has_from_the_logs(self):
        t = read("trouble.js")
        self.assertIn('"logs"', t.split("LIST_VIEWS = ")[1].split(";")[0])
        self.assertIn('${on("logs")} data-tip="trouble.logs">From the logs</button>', t)
        self.assertIn('key: "lc", shop: true, closeLabel: null, autoOpen: true', t)
        # Its problems open Troubleshoot's own step-by-step, in the same tab.
        self.assertIn("symptom: (id, log) => open(id, log)", t)

    def test_the_shop_asks_for_log_words(self):
        lc = read("logcheck.js")
        self.assertIn("new URLSearchParams({ source, n, noun })", lc)
        self.assertIn('const noun = o.shop ? "log" : "match"', lc)

    def test_the_log_folder_is_chosen_right_there(self):
        # Stuart 12-11: "when I open the log folder in the troubleshoot I dont see a way to open the folder".
        lc = read("logcheck.js")
        self.assertIn('App.pickFolder(logFolder(), "Find the robot\'s logs")', lc)
        self.assertIn('q(".lc-pick").hidden = source !== "folder"', lc)
        self.assertNotIn('App.show("runs")', lc)

    def test_one_automatic_pull_for_both(self):
        lc = read("logcheck.js")
        self.assertIn("let lastPull = 0;", lc.split("function create")[0])
        self.assertIn("Date.now() - lastPull < 120000", lc)
        self.assertIn('live.mode !== "DISABLED"', lc)


if __name__ == "__main__":
    unittest.main()
