"""Decision 759: the status lights name this robot's access point.

The radio's two SYS rows ended "At home that is the access point radio (10.TE.AM.4)": the one address in a
walk that decision 746 left as a pattern. With the team known the row says the address, by the checks' rule."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from slothtune import diagnose as D
from slothtune import server

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "blinks.js").read_text(encoding="utf-8").replace("\r\n", "\n")
FN = JS[JS.index("  const teamNet = () => {"):JS.index("  const atHome = ")] + JS[JS.index("  const atHome = "):].split("\n", 1)[0]


def said(state):
    code = ("const App = " + json.dumps(state) + ";\n" if state is not None else "") + FN + "\nconsole.log(atHome());"
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-400:]
    return out.stdout.strip()


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ThePage(unittest.TestCase):
    def test_it_is_this_robots_address(self):
        self.assertEqual(said({"state": {"robot_team": 1745}}), "At home that is the access point radio (10.17.45.4).")
        self.assertEqual(said({"state": {"robot_team": 254}}), "At home that is the access point radio (10.2.54.4).")
        self.assertEqual(said({"state": {"robot_team": 17451}}), "At home that is the access point radio (10.174.51.4).")

    def test_it_splits_the_number_as_the_checks_do(self):
        for team in (1, 99, 100, 254, 1745, 9990, 17451, 25599):
            self.assertEqual(said({"state": {"robot_team": team}}),
                             f"At home that is the access point radio ({D.team_net(team)}.4).", team)

    def test_no_team_known_leaves_the_pattern(self):
        for state in (None, {}, {"state": None}, {"state": {}}, {"state": {"robot_team": None}}, {"state": {"robot_team": 0}},
                      {"state": {"robot_team": 30000}}, {"state": {"robot_team": "x"}}):
            self.assertEqual(said(state), "At home that is the access point radio (10.TE.AM.4).", state)


class Wiring(unittest.TestCase):
    def test_both_rows_say_it_when_they_are_drawn(self):
        self.assertIn('row(L("green"), () => "Reaches the field. " + atHome()),', JS)
        self.assertIn('row(L("green", "blink"), () => "Can\'t reach the field (blinking once a second). " + atHome(),', JS)
        self.assertIn('const say = v => typeof v === "function" ? v() : v;', JS)       # a row's words, said when it is drawn
        self.assertIn("esc(say(compact ? r.s || r.m : r.m))", JS)
        self.assertNotIn("AT_HOME", JS)
        self.assertEqual(JS.count("10.TE.AM"), 1)                                       # the pattern, for when no team is known

    def test_the_state_carries_the_team_the_checks_use(self):
        src = Path(server.__file__).read_text(encoding="utf-8")
        self.assertIn('"robot_team": _robot_team(),', src)
        with mock.patch.object(server.S, "wanted", {"team": 9990}):
            self.assertEqual(server._robot_team(), 9990)


if __name__ == "__main__":
    unittest.main()
