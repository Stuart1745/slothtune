"""Decision 746: a check that names an address names this robot's own, and the list the logs make is named
where it is. "Does the robot (10.TE.AM.2) answer?" left a student to work the numbers out of the team
number, and "After the match lists them too" named a view that is on another tab."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import diagnose as D
from slothtune import server

WEB = Path(__file__).resolve().parents[1] / "web"
READ = ("q", "how", "if_no", "fix")


def walk(sid, team):
    return D.own_address(D.evaluate(sid), team)


def named(ev, short):
    return next(c for c in ev["checks"] if c["short"] == short)


class Net(unittest.TestCase):
    def test_a_team_number_splits_into_its_address(self):
        self.assertEqual(D.team_net(1745), "10.17.45")
        self.assertEqual(D.team_net(9990), "10.99.90")
        self.assertEqual(D.team_net(254), "10.2.54")
        self.assertEqual(D.team_net(17451), "10.174.51")
        self.assertEqual(D.team_net("1745"), "10.17.45")

    def test_no_team_is_no_address(self):
        for t in (None, "", 0, -3, "abc", 25600):
            self.assertIsNone(D.team_net(t), t)


class Checks(unittest.TestCase):
    def test_no_check_is_left_with_the_placeholder(self):
        for s in D.SYMPTOMS:
            for c in walk(s["id"], 1745)["checks"]:
                for f in READ:
                    self.assertNotIn("TE.AM", c[f], (s["id"], c["short"], f))
                for v in (c.get("ask") or {}).values():
                    self.assertNotIn("TE.AM", v, (s["id"], c["short"]))

    def test_the_robot_is_at_dot_two_of_its_own_team(self):
        self.assertEqual(named(walk("no_comms", 1745), "Robot answers")["q"], "Does the robot (10.17.45.2) answer?")
        self.assertEqual(named(walk("no_comms", 9990), "Robot answers")["q"], "Does the robot (10.99.90.2) answer?")
        self.assertIn("or 10.174.51.5 with mask 255.0.0.0.", named(walk("no_comms", 17451), "Laptop address right")["how"])
        self.assertIn("10.17.45.11:5800", walk("camera", 1745)["checks"][0]["how"])

    def test_another_teams_address_is_not_called_this_robots(self):
        said = named(walk("no_comms", 1745), "Driver Station team number")["if_no"]
        self.assertEqual(said, "It looks for the robot at another team's address: this robot's is 10.17.45.2.")

    def test_the_question_as_the_page_splits_it_matches(self):
        for s in D.SYMPTOMS:
            for c in walk(s["id"], 1745)["checks"]:
                self.assertEqual(c.get("ask"), D.ask(c["q"]), (s["id"], c["short"]))

    def test_the_sentences_stay_as_many(self):
        for team in (254, 1745, 17451):
            for s in D.SYMPTOMS:
                was = D.evaluate(s["id"])["checks"]
                for a, b in zip(was, walk(s["id"], team)["checks"]):
                    for f in READ:
                        self.assertEqual(len(D.sentences(a[f])), len(D.sentences(b[f])), (team, s["id"], a["short"], f))
                    self.assertEqual(D.how_do(a["how"]), D.how_do(b["how"]), (team, s["id"], a["short"]))

    def test_without_a_team_nothing_changes(self):
        for t in (None, 0, "x"):
            self.assertEqual(walk("no_comms", t), D.evaluate("no_comms"))

    def test_the_name_an_answer_is_filed_under_holds_no_address(self):
        for s in D.SYMPTOMS:
            shorts = [c["short"] for c in D.evaluate(s["id"])["checks"]]
            self.assertEqual([c["short"] for c in walk(s["id"], 1745)["checks"]], shorts)
            for name in shorts:
                self.assertNotIn("TE.AM", name or "", s["id"])

    def test_the_checks_as_written_are_not_touched(self):
        before = copy.deepcopy(D.SYMPTOMS)
        for s in D.SYMPTOMS:
            walk(s["id"], 1745)
        self.assertEqual(D.SYMPTOMS, before)
        self.assertEqual(named(D.BY_ID["no_comms"], "Robot answers")["q"], "Does the robot (10.TE.AM.2) answer?")


class Found(unittest.TestCase):
    ROW = {"cause": "It can't reach the access point (10.TE.AM.4).", "fix": "Set 10.TE.AM.5.", "evidence": ["10.TE.AM.x"]}

    def test_a_sweeps_cause_and_fix_name_it_too(self):
        got = D.own_findings([dict(self.ROW), {"evidence": []}], 1745)
        self.assertEqual(got[0]["cause"], "It can't reach the access point (10.17.45.4).")
        self.assertEqual(got[0]["fix"], "Set 10.17.45.5.")
        self.assertEqual(got[0]["evidence"], ["10.TE.AM.x"], "what was seen is not rewritten")
        self.assertEqual(got[1], {"evidence": []})

    def test_no_team_leaves_it(self):
        self.assertEqual(D.own_findings([dict(self.ROW)], None), [self.ROW])


class Server(unittest.TestCase):
    def project(self, tmp, team):
        os.makedirs(os.path.join(tmp, ".wpilib"))
        with open(os.path.join(tmp, ".wpilib", "wpilib_preferences.json"), "w", encoding="utf-8") as fh:
            json.dump({"teamNumber": team}, fh)
        return mock.Mock(path=tmp)

    def test_the_number_typed_at_the_top_comes_before_the_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.project(tmp, 9990)
            for wanted, team in (({"team": 1745}, 1745), ({"team": "1745"}, 1745), ({"team": None}, 9990),
                                 ({"team": "abc"}, 9990), (None, 9990)):
                with mock.patch.object(server.S, "project", p), mock.patch.object(server.S, "wanted", wanted):
                    self.assertEqual(server._robot_team(), team, wanted)
        with mock.patch.object(server.S, "project", None), mock.patch.object(server.S, "wanted", None):
            self.assertIsNone(server._robot_team())

    def test_a_problem_is_sent_with_the_teams_address(self):
        with mock.patch.object(server.S, "project", None), mock.patch.object(server.S, "link", None), \
                mock.patch.object(server.S, "flags", []), mock.patch.object(server.S, "netcheck_last", None), \
                mock.patch.object(server.S, "wanted", {"team": 1745}), \
                mock.patch.object(server.runs, "list_runs", lambda *a, **k: []):
            ev = server.api_diagnose("no_comms")
        self.assertEqual(named(ev, "Robot answers")["q"], "Does the robot (10.17.45.2) answer?")
        with mock.patch.object(server.S, "project", None), mock.patch.object(server.S, "link", None), \
                mock.patch.object(server.S, "flags", []), mock.patch.object(server.S, "netcheck_last", None), \
                mock.patch.object(server.S, "wanted", None), \
                mock.patch.object(server.runs, "list_runs", lambda *a, **k: []):
            ev = server.api_diagnose("no_comms")
        self.assertEqual(named(ev, "Robot answers")["q"], "Does the robot (10.TE.AM.2) answer?", "no team known: as written")


class Logs(unittest.TestCase):
    def test_the_list_the_logs_make_is_named_where_it_is(self):
        n = 0
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                for f in READ:
                    self.assertNotIn("After the match", c[f], (s["id"], c["short"]))
                if "From the logs view" in c["how"]:
                    n += 1
                    self.assertIn("The From the logs view, on Troubleshoot's first page, lists ", c["how"])
        self.assertGreaterEqual(n, 3)

    def test_troubleshoots_first_page_has_that_view(self):
        js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.assertIn(">From the logs</button>", js)


if __name__ == "__main__":
    unittest.main()
