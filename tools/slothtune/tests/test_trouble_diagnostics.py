"""Run diagnostics (decision 123): every problem at once from the robot's files, its live checks and
the network check, as one finding per piece of evidence, with the problems it shows up in, the
easiest check's fix, easiest first; evidence no check asks about still counts."""

import os
import unittest
from unittest import mock

from slothtune import diagnose as D, server, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

INV = {"id": "drive_inversion_mixed", "level": "warn", "title": "Drive inversion differs on frontright", "why": "w"}


class SweepTest(unittest.TestCase):
    def test_one_piece_of_evidence_is_one_finding(self):
        found = D.sweep([INV])
        inv = [f for f in found if f["evidence"] == ["Drive inversion differs on frontright"]]
        self.assertEqual(len(inv), 1)
        ids = [p["id"] for p in inv[0]["problems"]]
        self.assertIn("wheel_backwards", ids)
        self.assertIn("goes_backwards", ids)
        self.assertEqual(len(ids), len(set(ids)))
        for p in inv[0]["problems"]:
            c = D.BY_ID[p["id"]]["checks"][p["check"]]
            self.assertIn("drive_inversion_mixed", (c.get("auto") or {}).get("lint", []))
        self.assertEqual((inv[0]["source"], inv[0]["state"]), ("files", "warn"))
        self.assertEqual(inv[0]["tier"], min(D.BY_ID[p["id"]]["checks"][p["check"]]["tier"] for p in inv[0]["problems"]))

    def test_nothing_found_is_empty(self):
        self.assertEqual(D.sweep([], [], None), [])

    def test_evidence_no_check_asks_about_still_counts(self):
        stray = {"id": "something_new", "level": "error", "title": "A new kind of mistake", "why": "because"}
        net = {"checks": [{"id": "x-new", "level": "fail", "title": "A network fault no check names", "why": "w"}]}
        flag = {"rule": "hot", "module": "frontleft", "text": "motor is over 70 °C", "symptom": "brownout", "detail": "74 °C"}
        found = {tuple(f["evidence"]): f for f in D.sweep([stray], [flag], net)}
        self.assertEqual(found[("A new kind of mistake",)]["state"], "bad")
        self.assertEqual(found[("A network fault no check names",)]["source"], "network")
        hot = next(f for k, f in found.items() if "over 70" in k[0])
        self.assertEqual(hot["source"], "robot")

    def test_easiest_first_then_wrong_before_check_it(self):
        found = D.sweep([INV, {"id": "location_units", "level": "error", "title": "Module locations look like meters", "why": "w"}])
        keys = [(f["tier"], f["state"] != "bad") for f in found]
        self.assertEqual(keys, sorted(keys))

    @needs_robots
    def test_black_team_from_its_files(self):
        found = D.sweep(yagslcfg.lint(yagslcfg.Project(os.path.join(ROBOTS, "Black team"))))
        said = [e for f in found for e in f["evidence"]]
        self.assertIn("Drive inversion differs on frontright", said)
        self.assertTrue(any("identical offset" in e for e in said))


class ApiTest(unittest.TestCase):
    def test_the_page_gets_findings(self):
        with mock.patch.object(server, "api_netcheck", return_value={"checks": []}) as net:
            r = server.api_diagnostics({})
        net.assert_called_once()
        self.assertTrue(r["ok"])
        self.assertIsInstance(r["findings"], list)
        self.assertIn("/api/diagnostics", server.POST)

    def test_the_page_has_the_button(self):
        with open(os.path.join(os.path.dirname(D.__file__), "web", "trouble.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('id="ts-diag-run"', js)
        self.assertIn('App.api("/api/diagnostics", {})', js)


if __name__ == "__main__":
    unittest.main()
