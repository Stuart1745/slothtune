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
        self.assertIn("robot_wrong_direction", ids)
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
        # A flag naming a problem merged in decision 299 opens the one that took it in.
        # (A hot motor is also a check under 'Dies or stops after hitting a wall'.)
        self.assertIn("cuts_out", [p["id"] for p in hot["problems"]])
        self.assertNotIn("brownout", [p["id"] for p in hot["problems"]])

    def test_easiest_first_then_wrong_before_check_it(self):
        found = D.sweep([INV, {"id": "location_units", "level": "error", "title": "Module locations look like meters", "why": "w"}])
        keys = [(f["tier"], f["state"] != "bad") for f in found]
        self.assertEqual(keys, sorted(keys))

    def test_one_flag_on_two_modules_is_one_finding(self):
        # The review: the second module's flag came back as a finding of its own, with no fix, first.
        flags = [{"rule": "motor_vs_absolute", "module": m, "text": "steering motor encoder disagrees with the absolute encoder",
                  "symptom": "pod_drifts", "detail": "4.0°"} for m in ("frontleft", "frontright")]
        found = D.sweep([], flags)
        self.assertEqual(len(found), 1, found)
        self.assertEqual(len(found[0]["evidence"]), 2)
        self.assertTrue(found[0]["fix"])

    def test_every_modules_lint_finding_reaches_its_check(self):
        lint = [{"id": "location_sign", "level": "error", "title": f"{m}: location does not match its name", "why": "w"}
                for m in ("frontleft", "frontright")]
        ev = D.evaluate("drives_sideways", lint)
        c = next(c for c in ev["checks"] if c.get("auto_answer") == "no")
        self.assertEqual(len(c["evidence"]), 2)
        found = D.sweep(lint)
        self.assertEqual(len(found), 1, "both modules, one finding")

    def test_every_tab_action_names_a_tab(self):
        with open(os.path.join(os.path.dirname(D.__file__), "web", "index.html"), encoding="utf-8") as fh:
            page = fh.read()
        tabs = [c["action"]["tab"] for s in D.SYMPTOMS for c in s["checks"] if (c.get("action") or {}).get("type") == "tab"]
        self.assertGreaterEqual(len(tabs), 6)
        for t in tabs:
            self.assertIn(f'id="tab-{t}"', page, t)

    @needs_robots
    def test_black_team_from_its_files(self):
        found = D.sweep(yagslcfg.lint(yagslcfg.Project(os.path.join(ROBOTS, "Black team"))))
        said = [e for f in found for e in f["evidence"]]
        # The team's Daily 651749e: backright's drive is the inverted one and the offsets are all
        # different; its NEO 2.0 drives (decision 164) allow the 80 A limit.
        self.assertIn("Drive inversion differs on backright", said)
        self.assertFalse(any("identical offset" in e for e in said))
        self.assertFalse(any("over the 60 A policy" in e for e in said))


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

    def test_skip_net_and_a_failed_network_check(self):
        with mock.patch.object(server, "api_netcheck") as net:
            r = server.api_diagnostics({"skip_net": True})
        net.assert_not_called()
        self.assertTrue(r["ok"])
        with mock.patch.object(server, "api_netcheck", return_value={"error": "PowerShell didn't answer"}):
            r = server.api_diagnostics({})
        self.assertEqual(r["net_error"], "PowerShell didn't answer")


class CliTest(unittest.TestCase):
    def run_cli(self, *argv):
        import contextlib
        import io
        import json
        from slothtune import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["--json", "diagnose", "--all", *argv])
        return code, json.loads(out.getvalue())

    def test_all_needs_a_robot(self):
        code, d = self.run_cli()
        self.assertNotEqual(code, 0)
        self.assertIn("Which robot?", d["error"])

    @needs_robots
    def test_all_on_black_team(self):
        code, d = self.run_cli("--project", "Black team")
        said = [e for f in d["findings"] for e in f["evidence"]]
        self.assertIn("Drive inversion differs on backright", said, "the team's Daily 651749e")
        self.assertEqual(code, 1 if any(f["state"] == "bad" for f in d["findings"]) else 0)


class SessionStepTest(unittest.TestCase):
    def test_the_troubleshooter_step_uses_the_sweep(self):
        import contextlib
        from slothtune import session

        class Link:
            def robot_info(self):
                return {"modules": ["frontleft", "frontright", "backleft", "backright"]}

            def live(self):
                return {}

            def environment(self):
                return {"active": "DISABLED"}

        class Ctx:
            def project_obj(self):
                return None

            @contextlib.contextmanager
            def link(self):
                yield Link()

        flag = {"rule": "motor_vs_absolute", "module": "frontleft", "symptom": "pod_drifts",
                "text": "steering motor encoder disagrees with the absolute encoder", "detail": "4.0°"}
        with mock.patch("slothtune.yagslcfg.lint", return_value=[INV]),                 mock.patch("slothtune.monitor.Monitor") as M, mock.patch("time.sleep"):
            M.return_value.update.return_value = [flag]
            r = session.c_diagnose(Ctx())
        self.assertEqual(r["verdict"], "warn")
        self.assertIn("2 findings", r["summary"])
        self.assertTrue(any("Drive inversion differs on frontright" in d for d in r["details"]))



if __name__ == "__main__":
    unittest.main()
