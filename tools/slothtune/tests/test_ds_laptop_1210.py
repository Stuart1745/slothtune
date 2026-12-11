"""Stuart 12-10, testing on a Driver Station laptop on Peashooter: "it coulnt connect because it kept
looking for the wrong address of the roborio", "we need slothtune to be able to work only connected to
the robot and not the internet", "it shoulnt give errors about not being able to find claude or
claude.ai", "browse for the logs on the computer", and "the slothtune installer to put an icon on the
desktop to launch"."""

import os
import tempfile
import unittest

from slothtune import link as L, logbrowse as B, station as ST

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
WEB = os.path.join(ROOT, "tools", "slothtune", "web")


class WhichRobot(unittest.TestCase):
    def test_the_robot_network_the_laptop_is_on_comes_first(self):
        # Black team picked (9990), the Driver Station set to 9990, the laptop on Peashooter's radio.
        teams = L.robot_teams(9990, ds=9990, own={"10.17.45.5", "192.168.1.20"})
        self.assertEqual(teams, [1745, 9990])
        hosts = L.candidate_hosts(teams, own=set())
        self.assertEqual(hosts[:2], ["10.17.45.2", "10.99.90.2"])
        self.assertLess(hosts.index("10.99.90.2"), hosts.index("roborio-1745-frc.local"),
                        "every team's literal address before any mDNS name")

    def test_the_driver_stations_team_beats_the_robot_codes(self):
        self.assertEqual(L.robot_teams(9990, ds=1745, own=set()), [1745, 9990])

    def test_only_the_robot_code_when_nothing_else_says(self):
        self.assertEqual(L.robot_teams(1745, ds=False, own={"192.168.1.20"}), [1745])

    def test_a_radio_on_its_factory_setting_or_a_router_address_is_not_a_team(self):
        self.assertEqual(L.network_teams({"10.0.1.201", "10.17.45.1", "10.17.45.2", "10.20.300.5"}), [])
        self.assertEqual(L.network_teams({"10.17.45.5", "10.174.51.201", "10.17.45.20"}), [1745, 17451])

    def test_the_driver_stations_ini(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(L.ds_team(d))
            os.makedirs(os.path.join(d, "Documents", "FRC"))
            with open(os.path.join(d, "Documents", "FRC", "FRC DS Data Storage.ini"), "w", encoding="utf-8") as fh:
                fh.write('[Setup]\nTeamNumber = "1745"\n')
            self.assertEqual(L.ds_team(d), 1745)

    def test_the_first_driver_stations_settings(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "Documents", "FIRSTDriverStation"))
            with open(os.path.join(d, "Documents", "FIRSTDriverStation", "DriverStationSettings.json"), "w", encoding="utf-8") as fh:
                fh.write('{"TeamNumber": "1745"}')
            self.assertEqual(L.ds_team(d), 1745)

    def test_one_team_still_works(self):
        self.assertEqual(L.candidate_hosts(1745)[:2], ["10.17.45.2", "roborio-1745-frc.local"])


class NoInternetNeeded(unittest.TestCase):
    def offline(self):
        out = {"checks": [
            {"id": "internet", "level": "fail", "title": "No internet connection besides the robot's", "why": "x"},
            {"id": "claude", "level": "fail", "title": "Can't look up api.anthropic.com", "why": "y"},
            {"id": "claude-route", "level": "fail", "title": "Claude's traffic is going to the robot's radio", "why": "z"},
            {"id": "robot-adapter", "level": "ok", "title": "Robot network", "why": ""}]}
        return ST.checks(out, 1745)

    def test_internet_and_claude_are_never_a_failure_or_a_warning(self):
        for c in self.offline():
            if c["group"] == ST.INTERNET:
                self.assertEqual(c["level"], "info", c["title"])
                self.assertIn("work without the internet", c["why"])

    def test_the_group_says_optional(self):
        self.assertIn("optional", ST.INTERNET)

    def test_a_robot_only_laptop_is_not_told_to_pin_its_metric(self):
        with open(os.path.join(ROOT, "tools", "robot_preflight.ps1"), encoding="utf-8-sig") as fh:
            src = fh.read()
        self.assertIn('"robot-metric" "ok" "Only the robot\'s network is connected"', src)

    def test_the_update_check_offline_is_calm(self):
        with open(os.path.join(WEB, "app.js"), encoding="utf-8") as fh:
            self.assertIn("Sloth Tune works without it.", fh.read())


class BrowseForLogs(unittest.TestCase):
    def test_a_folder_lists_its_folders_and_logs_only(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "logs"))
            os.makedirs(os.path.join(d, ".hidden"))
            for name in ("akit_25-03-01.wpilog", "REV_20260301_120000.revlog", "notes.txt"):
                with open(os.path.join(d, name), "wb") as fh:
                    fh.write(b"x")
            r = B.listing(d)
            self.assertTrue(r["ok"])
            self.assertEqual(r["dirs"], ["logs"])
            self.assertEqual(sorted(f["name"] for f in r["logs"]), ["REV_20260301_120000.revlog", "akit_25-03-01.wpilog"])
            self.assertEqual(os.path.normcase(r["parent"]), os.path.normcase(os.path.dirname(d)))

    def test_not_a_folder(self):
        self.assertFalse(B.listing(os.path.join(tempfile.gettempdir(), "no-such-folder-1210"))["ok"])

    def test_a_drive_top_has_no_parent(self):
        if os.name == "nt":
            self.assertIsNone(B.listing("C:\\")["parent"])

    def test_the_places_exist(self):
        for p in B.places():
            self.assertTrue(os.path.isdir(p["path"]), p)

    def test_runs_and_wiring_have_a_browse_button(self):
        for f, ident in (("runs.js", "lg-browse"), ("wiring.js", "wf-browse")):
            with open(os.path.join(WEB, f), encoding="utf-8") as fh:
                src = fh.read()
            self.assertIn(f'id="{ident}"', src, f)
            self.assertIn("App.pickFolder(", src, f)


class DesktopIcon(unittest.TestCase):
    def test_the_installer_always_puts_one_on_the_desktop(self):
        with open(os.path.join(ROOT, "installer", "slothtune.iss"), encoding="utf-8") as fh:
            src = fh.read()
        line = next(x for x in src.splitlines() if x.startswith('Name: "{autodesktop}'))
        self.assertNotIn("Tasks:", line, "not a tick box: an update keeps an earlier unticked choice")
        self.assertIn('Filename: "{app}\\Sloth Tune.exe"', line)


if __name__ == "__main__":
    unittest.main()
