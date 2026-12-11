"""Stuart 12-10: "auto detect the ipaddress of the robot using the team number", "type in a team number at
the top to select more than just the pea shooter and black team robots", and "auto discover robot code
and names local to the computer so it gives you the option of connecting to robots the laptop its on
knows about or can see"."""

import json
import os
import tempfile
import time
import unittest
from unittest import mock

from slothtune import robotfind as R

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.abspath(os.path.join(HERE, "..", "web"))


def project(root, rel, team, yagsl=True):
    d = os.path.join(root, rel)
    os.makedirs(os.path.join(d, ".wpilib"))
    with open(os.path.join(d, ".wpilib", "wpilib_preferences.json"), "w", encoding="utf-8") as fh:
        json.dump({"teamNumber": team, "projectYear": "2026"}, fh)
    if yagsl:
        os.makedirs(os.path.join(d, "src", "main", "deploy", "swerve"))
    return d


class RobotCodeOnTheLaptop(unittest.TestCase):
    def test_finds_projects_with_their_team_and_kind(self):
        with tempfile.TemporaryDirectory() as root:
            project(root, os.path.join("FRC", "Swervy"), 254)
            project(root, os.path.join("git", "team", "Kitbot"), 1745, yagsl=False)
            os.makedirs(os.path.join(root, "FRC", "notes"))
            found = R.find_code([root])
            self.assertEqual([(f["name"], f["team"], f["yagsl"]) for f in found],
                             [("Kitbot", 1745, False), ("Swervy", 254, True)])

    def test_not_inside_a_project_or_a_build_folder_or_too_deep(self):
        with tempfile.TemporaryDirectory() as root:
            outer = project(root, "Robot", 1745)
            project(outer, os.path.join("sub", "Inner"), 1)         # a project's own folders aren't searched
            project(root, os.path.join("node_modules", "X"), 2)
            project(root, os.path.join("a", "b", "c", "d", "e", "Deep"), 3)
            self.assertEqual([f["name"] for f in R.find_code([root])], ["Robot"])

    def test_a_bad_team_number_is_none(self):
        with tempfile.TemporaryDirectory() as root:
            d = project(root, "Odd", 0)
            self.assertIsNone(R.team_of_project(d))

    def test_kept_a_minute(self):
        with tempfile.TemporaryDirectory() as root:
            project(root, "One", 1745)
            R._cache.update(at=0.0, key=None, found=[])
            first = R.code_on_laptop(search=[root], now=100.0)
            project(root, "Two", 254)
            self.assertEqual(len(R.code_on_laptop(search=[root], now=130.0)), len(first))
            self.assertEqual(len(R.code_on_laptop(search=[root], now=200.0)), 2)


class RobotsOnTheNetwork(unittest.TestCase):
    def test_each_teams_address_usb_and_systemcore(self):
        tried = []

        def probe(host, timeout):
            tried.append(host)
            return host in ("10.17.45.2", "172.22.11.2")

        seen = R.seen_robots([1745, 254, 1745, None], probe=probe)
        self.assertEqual(sorted(tried), ["10.17.45.2", "10.2.54.2", "172.22.11.2", "robot.local"])
        self.assertEqual(seen, [{"host": "10.17.45.2", "team": 1745}, {"host": "172.22.11.2", "team": None}])

    def test_a_slow_lookup_doesnt_hold_it_up(self):
        def probe(host, timeout):
            if host == "robot.local":
                time.sleep(3)
            return True

        t = time.monotonic()
        seen = R.seen_robots([1745], probe=probe, timeout=0.2)
        self.assertLess(time.monotonic() - t, 1.5)
        self.assertNotIn("robot.local", [s["host"] for s in seen])

    def test_never_this_laptops_own_address(self):
        seen = R.seen_robots([], own={"172.22.11.2"}, probe=lambda h, t: True)
        self.assertNotIn("172.22.11.2", [s["host"] for s in seen])


class TheServer(unittest.TestCase):
    def setUp(self):
        from slothtune import server
        self.server = server

    def test_only_found_yagsl_code_can_be_picked_by_folder(self):
        with tempfile.TemporaryDirectory() as root:
            d = project(root, "Other", 1745, yagsl=False)
            with mock.patch.object(R, "code_on_laptop", return_value=[{"name": "Other", "path": d, "team": 1745, "yagsl": False}]):
                r = self.server.api_set_project({"path": d})
            self.assertFalse(r["ok"])
            with mock.patch.object(R, "code_on_laptop", return_value=[]):
                self.assertFalse(self.server.api_set_project({"path": os.path.join(root, "anything")})["ok"])

    def test_a_typed_team_goes_first(self):
        S = self.server.S
        with mock.patch.object(S, "project", None), mock.patch("slothtune.link.ntcore", object()), \
                mock.patch("slothtune.link.robot_teams", return_value=[9990]), \
                mock.patch("slothtune.link.candidate_hosts", return_value=["10.2.54.2"]) as hosts, \
                mock.patch("slothtune.link.RobotLink") as link:
            link.return_value.wait_connected.return_value = False
            r = self.server.api_connect({"target": "robot", "team": "254"})
        self.assertFalse(r["ok"])
        self.assertEqual(hosts.call_args.kwargs["team"], [254, 9990])

    def test_a_team_is_digits(self):
        self.assertIn("digits", self.server.api_connect({"target": "robot", "team": "17a5"})["error"])
        self.assertIn("1 to 99999", self.server.api_connect({"target": "robot", "team": "123456"})["error"])


class ThePage(unittest.TestCase):
    def test_the_team_box_and_its_list(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn('id="team"', html)
        self.assertIn('list="team-list"', html)
        with open(os.path.join(WEB, "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('team: $("#target").value === "robot" ? $("#team").value.trim() : ""', js)
        self.assertIn('App.api("/api/robots"', js)
        self.assertIn("Other robot code on this laptop", js)


if __name__ == "__main__":
    unittest.main()
