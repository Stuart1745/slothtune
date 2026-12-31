"""Decision 735: a line the network report says to fix or to look at names the problems whose walk reads it.

The report showed such a line with a paragraph on what it means, and left a person to guess which problem to
open: the walk that asks its checks one at a time, and that already has the line as its evidence, was a list
away. The reply now carries, for each line that is not fine, the problems whose checks read it (the easiest
check first, three at most), and the window shows them as links under the line."""

import unittest
from pathlib import Path
from unittest import mock

from slothtune import diagnose as D
from test_net_report_734 import LINES, window

TOOL = Path(__file__).resolve().parents[1]
APP = (TOOL / "web" / "app.js").read_text(encoding="utf-8")
READ = sorted({n for s in D.SYMPTOMS for c in s["checks"] for n in (c.get("auto") or {}).get("net", ())})
TIER = lambda p: D.BY_ID[p["id"]]["checks"][p["check"]].get("tier", 1)  # noqa: E731


class Lookup(unittest.TestCase):
    def test_every_line_a_check_reads_names_its_problems_when_it_is_not_fine(self):
        self.assertGreater(len(READ), 40)
        for level in ("fail", "warn"):
            got = D.net_walks([{"id": i, "level": level} for i in READ])
            self.assertEqual(sorted(got), READ)
            for lid, ps in got.items():
                self.assertTrue(1 <= len(ps) <= D.NET_WALKS_MOST, lid)
                self.assertEqual(len({p["id"] for p in ps}), len(ps), lid)      # a problem is named once
                for p in ps:
                    c = D.BY_ID[p["id"]]["checks"][p["check"]]
                    self.assertEqual(p["title"], D.BY_ID[p["id"]]["title"])
                    self.assertIn(lid, c["auto"]["net"])
                    self.assertEqual(p["short"], c.get("short"))

    def test_a_fine_line_and_a_line_no_check_reads_name_none(self):
        self.assertEqual(D.net_walks([{"id": READ[0], "level": "ok"}, {"id": READ[0], "level": "info"},
                                      {"id": "no-check-reads-this", "level": "fail"}, {"level": "fail"}]), {})
        self.assertEqual(D.net_walks(None), {})

    def test_the_easiest_checks_come_first_and_a_problem_is_named_for_its_easiest(self):
        with mock.patch.object(D, "NET_WALKS_MOST", 99):
            got = D.net_walks([{"id": i, "level": "warn"} for i in READ])
        twice = 0
        for lid, ps in got.items():
            self.assertEqual([TIER(p) for p in ps], sorted(TIER(p) for p in ps), lid)
            for p in ps:
                reads = [c.get("tier", 1) for c in D.BY_ID[p["id"]]["checks"] if lid in (c.get("auto") or {}).get("net", ())]
                twice += len(reads) > 1
                self.assertEqual(TIER(p), min(reads), (lid, p["id"]))
        self.assertGreater(twice, 0)     # there are problems that read a line in two checks: the rule is used

    def test_a_line_about_one_kind_of_controller_names_that_kinds_checks(self):
        # Decision 619: a check about steering controllers does not read a line that names only an arm's.
        def named(devices):
            line = {"id": "dslog-rebooted", "level": "warn"}
            if devices:
                line["devices"] = devices
            with mock.patch.object(D, "NET_WALKS_MOST", 99):
                return {(p["id"], p["check"]) for p in D.net_walks([line])["dslog-rebooted"]}
        of = {}
        for s in D.SYMPTOMS:
            for i, c in enumerate(s["checks"]):
                a = c.get("auto") or {}
                if a.get("who") and "dslog-rebooted" in a.get("net", ()):
                    of.setdefault(a["who"], set()).add((s["id"], i))
        self.assertEqual(sorted(of), ["drive", "mechanism", "steer"])
        steer, arm = named(["front left steer"]), named(["the arm"])
        self.assertTrue(of["steer"] <= steer)
        self.assertFalse(of["steer"] & arm)
        self.assertTrue(of["mechanism"] <= arm)
        self.assertFalse(of["mechanism"] & steer)
        # A line that names no controller is read by all of them.
        self.assertTrue(of["steer"] | of["drive"] | of["mechanism"] <= named(None))


class Reply(unittest.TestCase):
    def test_the_network_check_sends_them_with_its_lines(self):
        src = (TOOL / "server.py").read_text(encoding="utf-8")
        body = src[src.index("def api_netcheck(body=None):"):src.index("def _version_checks():")]
        self.assertIn('            r["walks"] = diagnose.net_walks(r["checks"])\n', body)
        # After the match log's and the cameras' lines are in; before the reply is kept for the walk.
        self.assertLess(body.index("cams = netcheck.camera_checks("), body.index('r["walks"] = '))
        self.assertLess(body.index('r["walks"] = '), body.index("S.netcheck_last = r"))


class Window(unittest.TestCase):
    WALKS = {"broken": [{"id": "comms_drops", "title": "The link drops & comes back", "check": 3, "short": "x"},
                        {"id": "cuts_out", "title": "The robot cuts out", "check": 1, "short": "y"}],
             "fine": [{"id": "no_comms", "title": "Never shown", "check": 0, "short": "z"}]}

    def lines(self):
        ids = ["fine", "broken", "doubtful", "know", "second"]
        return [dict(c, id=i) for c, i in zip(LINES, ids)]

    def test_a_line_to_fix_links_to_its_problems(self):
        html = window({"ok": False, "checks": self.lines(), "walks": self.WALKS})
        fold = html.index('<details class="nc-all">')
        top, rest = html[:fold], html[fold:]
        link = ('<button class="linkbtn" data-net-walk="comms_drops" data-tip="net.walk" data-quiet>'
                "The link drops &amp; comes back</button>"
                '<button class="linkbtn" data-net-walk="cuts_out" data-tip="net.walk" data-quiet>The robot cuts out</button>')
        self.assertIn(f'<div class="small nc-walk"><span>Walk through it in Troubleshoot:</span>{link}</div>', top)
        # Under its own line: after that line's explanation, before the next line.
        self.assertLess(top.index("why two"), top.index("nc-walk"))
        self.assertLess(top.index("nc-walk"), top.index("A second broken line"))
        self.assertEqual(top.count("nc-walk"), 1)        # a line with no problem of its own says nothing
        # The folded list is every line as it was read: no links there, and none for a line that is fine.
        self.assertNotIn("nc-walk", rest)
        self.assertNotIn("Never shown", html)

    def test_a_reply_without_them_is_the_window_as_it_was(self):
        self.assertNotIn("nc-walk", window({"ok": False, "checks": self.lines()}))
        self.assertNotIn("nc-walk", window({"ok": False, "checks": LINES, "walks": self.WALKS}))   # lines with no id

    def test_pressing_one_closes_the_window_and_opens_the_problem(self):
        self.assertIn('    $$("[data-net-walk]", root).forEach(b => b.onclick = () => { App.closeModal(); '
                      "Trouble.open(b.dataset.netWalk); });\n", APP)

    def test_its_tip_and_its_size_by_finger(self):
        self.assertIn('"net.walk": ["Opens this problem in Troubleshoot, which asks one check at a time',
                      (TOOL / "web" / "tips.js").read_text(encoding="utf-8"))
        css = (TOOL / "web" / "style.css").read_text(encoding="utf-8")
        self.assertIn(':root[data-input="touch"] .nc-walk .linkbtn { min-height: 44px; }', css)
        # Whole links wrap: no separator is left alone at the start of a line.
        self.assertIn(".nc-walk { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 14px; }", css)


if __name__ == "__main__":
    unittest.main()
