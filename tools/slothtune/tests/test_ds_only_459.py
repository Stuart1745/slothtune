"""Decision 459: After the match for a robot with no match logs on this laptop, from the Driver Station's
own sessions. A roboRIO 1 with no USB stick keeps no match log at all, and the Driver Station's sessions
were the only record of it freezing and filling its storage."""

import os
import unittest

from slothtune import dslog as D, postmatch as PM

HERE = os.path.dirname(os.path.abspath(__file__))


def session(name, team=9990, **more):
    d = {"name": name, "team": team, "heard_s": 300.0, "duration_s": 320.0, "enabled_s": 150.0, "min_volts": 11.4,
         "brownouts": 0, "drops": [], "stalls": [], "stall_clues": None, "rio": None, "trip_ms": {}, "loss_pct": {}}
    d.update(more)
    return d


FROZE = [{"at_s": 31.0, "length_s": 0.08, "while_enabled": True}]
FULL = {"disk_mb": 7.0, "no_log_kept": True, "rev_internal": True, "rev_stopped": True}


class DsOnlyTest(unittest.TestCase):
    def test_this_robots_sessions_stand_in_for_its_matches(self):
        got = PM.ds_only(9990, 5, [(3000.0, session("c", stalls=FROZE, rio=FULL)), (2000.0, session("b", 1745)),
                                   (1000.0, session("a", stalls=FROZE))])
        self.assertTrue(got["ok"] and got["ds_only"])
        self.assertEqual([m["name"] for m in got["matches"]], ["a", "c"], "oldest first, and only this robot's")
        kinds = {x["kind"]: x for x in got["issues"]}
        self.assertEqual(kinds["ds_stall"]["counts"], [1, 1])
        self.assertIn("session", kinds["ds_stall"]["trend_text"])
        self.assertEqual(kinds["rio_storage"]["worst"], "lowest 7 MB free")
        self.assertIn("no_match_log", kinds)
        self.assertEqual(got["enabled_s"], 300.0)
        self.assertEqual((got["trends"], got["acute"], got["faults"]), ([], [], []))

    def test_the_newest_few_only(self):
        rows = [(1000.0 * i, session(f"s{i}")) for i in range(9, 0, -1)]
        self.assertEqual([m["name"] for m in PM.ds_only(9990, 3, rows)["matches"]], ["s7", "s8", "s9"])

    def test_another_robots_sessions_are_no_report(self):
        self.assertIsNone(PM.ds_only(1745, 5, [(1000.0, session("a", 9990))]))
        self.assertIsNone(PM.ds_only(9990, 5, []))
        self.assertIsNone(PM.ds_only(9990, 5, [(1000.0, session("a", heard_s=0.0))]), "no robot was heard")

    def test_a_session_that_names_no_robot_is_counted_but_not_used(self):
        got = PM.ds_only(9990, 5, [(2000.0, session("usb", None)), (1000.0, session("a"))])
        self.assertEqual([m["name"] for m in got["matches"]], ["a"])
        self.assertTrue(any("1 Driver Station session doesn't say which robot" in c for c in got["cant_see"]))
        # A project with no team number takes every session that heard a robot.
        self.assertEqual(len(PM.ds_only(None, 5, [(2000.0, session("usb", None)), (1000.0, session("a"))])["matches"]), 2)

    def test_it_says_what_was_clean_and_what_it_cannot_see(self):
        got = PM.ds_only(9990, 5, [(1000.0, session("a"))])
        self.assertEqual(got["issues"], [])
        self.assertIn("The Driver Station's link: no drops in 1 session", got["clean"])
        self.assertIn("The robot program freezing while enabled: none in 1 session", got["clean"])
        self.assertIn("press Pull now", got["cant_see"][0])
        full = PM.ds_only(9990, 5, [(1000.0, session("a", rio=FULL))])
        self.assertIn("FAT32 USB stick", full["cant_see"][0])
        self.assertFalse(any("storage" in c for c in full["clean"]))

    def test_only_the_robots_own_logs_fall_back_and_the_page_says_so(self):
        with open(os.path.join(HERE, "..", "server.py"), encoding="utf-8") as fh:
            server = fh.read()
        self.assertIn('PM.ds_only(team, n, wiring_map=_log_map()) if source == "robot" and noun == "match"', server)
        with open(os.path.join(HERE, "..", "web", "logcheck.js"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("so this is what the Driver Station recorded", page)
        self.assertIn("!rep.ds_only ? (rep.matches || []).length : 0", page, "its sessions are not the robot's logs read")
        self.assertIn('rep.ds_only && view !== "fix"', page)


class TeamTest(unittest.TestCase):
    """Which robot a session was: the addresses on a robot's own network are 10.TE.AM.x."""

    def test_the_messages_name_the_robots_network(self):
        said = [(1, "NT: Got a NT4 connection from 10.99.90.5 port 5810"), (2, "client 'Dashboard@1' (from 10.99.90.5:51000)"),
                (3, "Warning at frc.robot.Robot: loop 2026.10.17.45 overrun")]
        self.assertEqual(D._team(said), 9990)
        self.assertEqual(D._team([(1, "NT: Got a NT4 connection from 10.17.45.201 port 5810")]), 1745)
        self.assertEqual(D._team([(1, "NT: Got a NT4 connection from 10.2.54.7 port 5810")]), 254)

    def test_a_usb_cable_names_none(self):
        self.assertIsNone(D._team([(1, "NT: Got a NT4 connection from 172.22.11.1 port 5810"), (2, None), (3, "")]))
        self.assertIsNone(D._team([]))


if __name__ == "__main__":
    unittest.main()
