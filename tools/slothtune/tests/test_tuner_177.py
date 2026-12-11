"""Decision 177: the tuner's should-fixes from the 12-02 review, built after the first live session."""
import types
import unittest
from unittest import mock

from slothtune import cli, link as L, yagslcfg


def args(**kw):
    base = dict(team=None, project=None, host=None, sim=False, connect_timeout=0.1, read_only=False)
    base.update(kw)
    return types.SimpleNamespace(**base)


class NoProjectNeverGuessesARobot(unittest.TestCase):
    """With no --project, the first robot found was tried silently: Peashooter (1745) and Black team
    (9990) are two teams, so a command meant for one reached the other."""

    def run_link(self, teams, **kw):
        projects = list(teams)
        out = cli.Out(True)
        with mock.patch.object(L, "ntcore", object()), \
                mock.patch.object(yagslcfg, "find_projects", return_value=projects), \
                mock.patch.object(L, "team_from_project", side_effect=lambda p: teams[p]), \
                mock.patch.object(L, "candidate_hosts", return_value=["10.0.0.2"]) as hosts, \
                mock.patch.object(L, "RobotLink") as link:
            link.return_value.wait_connected.return_value = False
            got = cli.open_link(args(**kw), out)
        return got, out.data, hosts

    def test_two_teams_is_a_question(self):
        got, data, hosts = self.run_link({"/r/Peashooter": 1745, "/r/Black team": 9990})
        self.assertIsNone(got)
        self.assertEqual(data.get("code"), "NO_PROJECT")
        self.assertIn("Black team (9990)", data["error"])
        self.assertIn("Peashooter (1745)", data["error"])
        hosts.assert_not_called()

    def test_one_team_is_its_address(self):
        _, data, hosts = self.run_link({"/r/A": 1745, "/r/B": 1745})
        # 12-10: the robot code's team among every team the robot could be (link.robot_teams).
        self.assertIn(1745, hosts.call_args.kwargs["team"])
        self.assertEqual(data.get("code"), "NOT_CONNECTED")

    def test_sim_or_host_needs_no_team(self):
        for kw in ({"sim": True}, {"host": "10.99.90.2"}):
            _, data, hosts = self.run_link({"/r/Peashooter": 1745, "/r/Black team": 9990}, **kw)
            self.assertEqual(data.get("code"), "NOT_CONNECTED", kw)
            self.assertIsNone(hosts.call_args.kwargs["team"], kw)


class SavesGoToTheRobotConnected(unittest.TestCase):
    """A save wrote the gains of the robot connected into whichever robot's files were picked."""

    def setUp(self):
        from slothtune import server
        self.server = server

    def save(self, robot_name, connected=True, fn="api_save_apply"):
        lk = mock.Mock()
        lk.is_connected.return_value = connected
        lk.robot_info.return_value = {"name": robot_name}
        proj = mock.Mock()
        proj.name = "Black team"
        proj.apply.return_value = "diff"
        proj.preview.return_value = {}
        with mock.patch.object(self.server.S, "project", proj), mock.patch.object(self.server.S, "link", lk), \
                mock.patch.object(self.server, "_edits_from", return_value={}):
            return getattr(self.server, fn)({}), proj

    def test_another_robots_code_refuses_both_steps(self):
        for fn in ("api_save_preview", "api_save_apply"):
            r, proj = self.save("Peashooter", fn=fn)
            self.assertEqual((r["ok"], r["code"]), (False, "WRONG_ROBOT"), fn)
            self.assertIn("runs Peashooter's code", r["error"])
            self.assertIn("files open are Black team's", r["error"])
            proj.apply.assert_not_called()

    def test_the_same_robot_or_none_saves(self):
        for name, connected in (("black team", True), ("Peashooter", False), ("", True)):
            r, proj = self.save(name, connected)
            self.assertTrue(r["ok"], (name, connected))
            proj.apply.assert_called_once()


class ALateAnswerIsNotANo(unittest.TestCase):
    """After 3 s with no ack the laptop said "refused", and a command that reached the robot late still
    started a test nobody was watching."""

    def link(self, topics):
        from slothtune import contract as C
        lk = object.__new__(L.RobotLink)
        lk._topics = topics
        lk.aborts = 0
        lk.get = lambda kind, key, default=None: lk._topics(key) if callable(lk._topics) else lk._topics.get(key, default)
        lk.abort = lambda: setattr(lk, "aborts", lk.aborts + 1)
        lk.start_heartbeat = lambda *a, **k: None
        lk.wait_heartbeat_established = lambda *a, **k: None
        lk.environment = lambda: {"active": "BLOCKS"}
        lk.robot_info = lambda: {"name": "Black team"}
        lk._send = lambda *a, **k: 42
        return lk, C

    def test_a_status_naming_the_command_is_a_yes(self):
        from slothtune import contract as C
        lk, _ = self.link({C.ACK_SEQ: 7, C.STATUS_SEQ: 42})
        self.assertEqual(lk._wait_ack(42, timeout=0.2), (True, ""))

    def test_no_answer_sends_abort(self):
        lk, C = self.link({C_ACK: 1 for C_ACK in ()})
        with mock.patch.object(L.time, "sleep"):
            t0 = [0.0]

            def clock():
                t0[0] += 0.5
                return t0[0]
            with mock.patch.object(L.time, "time", side_effect=clock):
                r = lk.run_test("steer_step")
        self.assertFalse(r.accepted)
        self.assertEqual(lk.aborts, 1)
        self.assertIn("ABORT sent, in case the command reaches it late", r.message)

    def test_a_late_answer_is_stopped_again(self):
        from slothtune import contract as C
        calls = {"n": 0}

        def topics(key):
            if key == C.ACK_SEQ:
                calls["n"] += 1
                return 42 if calls["n"] > 14 else 0   # past the 3 s wait, inside the 2 s grace
            return 0
        lk, _ = self.link(topics)
        t0 = [0.0]

        def clock():
            t0[0] += 0.25
            return t0[0]
        with mock.patch.object(L.time, "sleep"), mock.patch.object(L.time, "time", side_effect=clock):
            r = lk.run_test("steer_step")
        self.assertFalse(r.accepted)
        self.assertEqual(lk.aborts, 2, "once at the timeout, again when it showed up")
        self.assertIn("answered late", r.message)


class AGuiSaveKeepsACliSave(unittest.TestCase):
    """The app edits its copy of a file from when the project opened: a CLI save in between was
    written over by the next GUI save."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="st177-")
        self.p = object.__new__(yagslcfg.Project)
        self.p.swerve = self.tmp
        rel = "modules/pidfproperties.json"
        import os
        os.makedirs(os.path.join(self.tmp, "modules"))
        self.full = os.path.join(self.tmp, rel)
        text = '{\n  "drive": {"p": 0.1},\n  "angle": {"p": 0.01}\n}\n'
        with open(self.full, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.p.files = {rel: text}
        import json
        self.p.data = {rel: json.loads(text)}
        self.rel = rel

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_cli_change_survives(self):
        import json
        with open(self.full, "w", encoding="utf-8") as fh:   # the CLI saves drive p meanwhile
            fh.write('{\n  "drive": {"p": 0.2},\n  "angle": {"p": 0.01}\n}\n')
        self.p.apply([(self.rel, ["angle", "p"], 0.02)])     # then the GUI saves angle p
        with open(self.full, encoding="utf-8") as fh:
            now = json.load(fh)
        self.assertEqual((now["drive"]["p"], now["angle"]["p"]), (0.2, 0.02))

    def test_a_broken_file_refuses_the_save(self):
        with open(self.full, "w", encoding="utf-8") as fh:
            fh.write('{ "drive": ')
        with self.assertRaises(ValueError):
            self.p.preview([(self.rel, ["angle", "p"], 0.02)])
        with open(self.full, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), '{ "drive": ', "nothing written")


class OneRunAtATime(unittest.TestCase):
    """A second click on Run while the first counted down said "Cancelled before it started" (the first
    went on), and one just after the count could send a second test behind the first."""

    def test_a_double_click_is_the_same_run(self):
        import json
        import os
        import shutil
        import subprocess
        if shutil.which("node") is None:
            self.skipTest("Node isn't installed")
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
        src = open(os.path.join(web, "app.js"), encoding="utf-8").read()
        head = '  runTest(test, module = "ALL", args = {}, opts = {}) {'
        body = src[src.index(head) + len(head):]
        body = body[:body.index("\n  },")]
        probe = ("const calls = [];\n"
                 f"const o = {{ runTest(test, module = 'ALL', args = {{}}, opts = {{}}) {{{body}\n  }},\n"
                 "  _runTest(test) { calls.push(test); return new Promise(r => setTimeout(() => r('doc:' + test), 20)); } };\n"
                 "(async () => {\n"
                 "  const a = o.runTest('steer_step'), b = o.runTest('steer_step');\n"
                 "  let other = '';\n"
                 "  try { await o.runTest('drive_step'); } catch (e) { other = e.message; }\n"
                 "  const got = [await a, await b];\n"
                 "  const after = await o.runTest('drive_step');\n"
                 "  console.log(JSON.stringify({ same: a === b, got, other, after, calls }));\n"
                 "})();\n")
        out = json.loads(subprocess.run(["node", "-e", probe], capture_output=True, text=True, check=True).stdout)
        self.assertTrue(out["same"], "the second click gets the first click's run")
        self.assertEqual(out["got"], ["doc:steer_step", "doc:steer_step"])
        self.assertIn("Another test is starting or running", out["other"])
        self.assertEqual(out["after"], "doc:drive_step", "free again once it ends")
        self.assertEqual(out["calls"], ["steer_step", "drive_step"], "sent once each")


if __name__ == "__main__":
    unittest.main()
