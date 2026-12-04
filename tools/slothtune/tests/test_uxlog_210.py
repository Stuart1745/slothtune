"""Decision 210: the page's UX log - kept on this laptop, never typed text - and what uxreport makes of it."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from slothtune import server, uxreport

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class TheServerKeepsIt(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="uxlog-")
        self.p = mock.patch.object(server, "UXLOG", self.dir)
        self.p.start()
        # The suite runs with the log off (decision 211); these tests are about it on.
        self.env = mock.patch.dict(os.environ, {"SLOTHTUNE_UXLOG": "1"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_one_line_an_event_with_where_it_was(self):
        proj = mock.Mock()
        proj.name = "Black team"
        with mock.patch.object(server.S, "project", proj), mock.patch.object(server.S, "link", None):
            r = server.api_uxlog({"sid": "abc", "events": [{"e": "click", "what": "Run", "ms": 5, "n": 0}, "junk",
                                                          {"e": "start", "screen": "1920x1080", "project": "spoofed"}]})
        self.assertEqual(r, {"ok": True, "kept": 2})
        (f,) = os.listdir(self.dir)
        with open(os.path.join(self.dir, f), encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([x["e"] for x in rows], ["click", "start"])
        self.assertEqual({x["project"] for x in rows}, {"Black team"}, "the tool's own state, not the page's say-so")
        self.assertEqual(rows[0]["sid"], "abc")

    def test_a_full_day_stops_growing(self):
        with mock.patch.object(server, "UXLOG_DAY_CAP", 10), mock.patch.object(server.S, "project", None):
            server.api_uxlog({"events": [{"e": "a"}]})
            self.assertEqual(server.api_uxlog({"events": [{"e": "b"}]}), {"ok": True, "kept": 0, "full": True})

    def test_it_is_a_post_with_the_token_and_never_committed(self):
        self.assertIs(server.POST["/api/uxlog"], server.api_uxlog)
        with open(os.path.join(os.path.dirname(WEB), ".gitignore"), encoding="utf-8") as fh:
            self.assertIn("uxlog/", fh.read().split())


class ThePageNeverLogsTypedText(unittest.TestCase):
    def test_values_only_for_numbers_lists_and_boxes(self):
        js = read("uxlog.js")
        change = js[js.index('document.addEventListener("change"'):js.index("// Keys that do something")]
        self.assertIn('if (el.type === "number" || el.type === "range") d.value', change)
        self.assertNotIn("el.value)", change.replace("+el.value", ""), "no raw text value anywhere")
        self.assertIn('if (el.matches("input:not([type=checkbox], [type=radio]), textarea, select")) return;', js)
        keys = js[js.index("// Keys that do something"):js.index("// ----", js.index("// Keys that do something"))]
        self.assertNotIn("ev.key)", keys, "only named shortcut keys, never letters")

    def test_it_loads_after_app_and_can_be_turned_off(self):
        html = read("index.html")
        self.assertLess(html.index('src="app.js"'), html.index('src="uxlog.js"'))
        self.assertIn('id="uxlog-t"', html)
        self.assertIn('localStorage.getItem(KEY) !== "off"', read("uxlog.js"))
        self.assertIn('"header.uxlog"', read("tips.js"))

    def test_it_parses(self):
        if shutil.which("node") is None:
            self.skipTest("Node isn't installed")
        subprocess.run(["node", "--check", os.path.join(WEB, "uxlog.js")], check=True)


class TheReport(unittest.TestCase):
    EVENTS = [
        {"sid": "a", "n": 0, "ms": 0, "e": "start", "screen": "1920x1080", "window": "1903x870", "dpr": 1, "touch": False, "dark": False, "tab": "day"},
        {"sid": "a", "n": 1, "ms": 1000, "e": "screen", "from": "day", "to": "tune", "tab": "day"},
        {"sid": "a", "n": 2, "ms": 5000, "e": "click", "what": "Run again", "tab": "tune"},
        {"sid": "a", "n": 3, "ms": 5300, "e": "click", "what": "Run again", "tab": "tune"},
        {"sid": "a", "n": 4, "ms": 5500, "e": "rage-click", "what": "Run again", "tab": "tune"},
        {"sid": "a", "n": 5, "ms": 8000, "e": "screen", "from": "tune", "to": "live", "tab": "tune"},
        {"sid": "a", "n": 6, "ms": 12000, "e": "screen", "from": "live", "to": "tune", "tab": "live"},
        {"sid": "a", "n": 7, "ms": 13000, "e": "dead-click", "kind": "span", "what": "Limit 10 A", "tab": "tune"},
        {"sid": "a", "n": 8, "ms": 14000, "e": "api-refused", "path": "/api/save/apply", "code": "WRONG_ROBOT", "msg": "Not saved", "tab": "tune"},
        {"sid": "a", "n": 9, "ms": 15000, "e": "scroll", "el": "tune-col", "pct": 90, "tab": "tune"},
        {"sid": "a", "n": 10, "ms": 16000, "e": "space", "tab": "tune"},
    ]

    def test_what_it_finds(self):
        r = uxreport.report(self.EVENTS)
        self.assertEqual(r["screens"][0]["screen"], "1920x1080")
        self.assertEqual(r["back_and_forth"], [{"between": ["live", "tune"], "count": 1}])
        self.assertEqual(r["rage_clicks"][0]["what"], "tune: Run again")
        self.assertIn("Limit 10 A", r["dead_clicks"][0]["what"])
        self.assertIn("WRONG_ROBOT", r["api_refused"][0]["what"])
        self.assertEqual(r["scrolled_panels"][0]["deepest_pct"], 90)
        self.assertEqual(r["spaces_while_connected"], 1)
        self.assertGreater(r["minutes_per_tab"]["tune"], 0)
        t = uxreport.text(r)
        self.assertIn("Back and forth", t)
        self.assertIn("Space pressed while connected: 1", t)

    def test_it_reads_a_days_file(self):
        d = tempfile.mkdtemp(prefix="uxr-")
        try:
            with open(os.path.join(d, "2026-12-05.jsonl"), "w", encoding="utf-8") as fh:
                fh.write("\n".join(json.dumps(e) for e in self.EVENTS) + "\nnot json\n")
            self.assertEqual(len(uxreport.load(day="2026-12-05", folder=d)), len(self.EVENTS))
            self.assertEqual(uxreport.load(day="2026-12-06", folder=d), [])
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
