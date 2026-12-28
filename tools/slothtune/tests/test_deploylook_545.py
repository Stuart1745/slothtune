"""Decision 545: a deploy looks at what is on the robot first (deploylook.py)."""
import argparse
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from slothtune import cli, deploylook as D, robotcode as RC
from slothtune.tests.test_robotcode_312 import FakeRobot, FakeSsh, jar
from slothtune.tests.test_teamcode_542 import PIDF, write

FILE = "swerve/modules/pidfproperties.json"


class Look(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="slothtune-545-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch("slothtune.paths.DATA", os.path.join(self.dir, "data"))
        p.start()
        self.addCleanup(p.stop)
        self.project = mock.Mock(path=os.path.join(self.dir, "Two words"))
        self.project.name = "Two words"
        write(self.project.path, {FILE: PIDF})
        self.said = []

    def look(self, text=PIDF, name="Two words"):
        fake = FakeRobot({"/home/lvuser/robotCommand": f'java -jar "/home/lvuser/{name}.jar"\n'.encode(),
                          "/home/lvuser/A first one.jar": jar(False), f"/home/lvuser/{name}.jar": jar(False),
                          "/home/lvuser/deploy/" + FILE: text.encode()})
        return D.look(self.project, 1745, self.said.append, find=lambda teams: "10.17.45.2",
                      pull=lambda host, dest: RC.pull(host, dest, opener=lambda h: (FakeSsh(), fake)))

    def test_the_same_settings_go_on(self):
        v = self.look()
        self.assertEqual((v["go"], v["why"], v["runs"]), (True, "same", "Two words"))
        self.assertTrue(os.path.isfile(os.path.join(v["kept"], "deploy", *FILE.split("/"))))

    def test_settings_someone_else_put_there_stop_it(self):
        v = self.look(PIDF.replace("0.005,", "0.02,"))
        self.assertEqual((v["go"], v["why"]), (False, "differs"))
        said = D.words("Two words", v)
        self.assertIn("Steering kP: 0.02 on the robot, 0.005 here", said)
        self.assertIn("--replace", said)

    def test_what_sloth_tune_last_put_there_is_replaced_without_asking(self):
        D.deployed(self.project)
        write(self.project.path, {FILE: PIDF.replace("0.005,", "0.01,")})     # tuned here since
        self.assertEqual(self.look()["why"], "ours")
        self.assertFalse(self.look(PIDF.replace("0.005,", "0.02,"))["go"], "tuned on the robot since")

    def test_another_robots_code_stops_it(self):
        v = self.look(name="Other bot")
        self.assertEqual((v["go"], v["why"]), (False, "other"))
        self.assertIn("the robot runs Other bot, not Two words", D.words("Two words", v))

    def test_a_robot_it_cannot_read_never_stops_it(self):
        def none(host, dest):
            raise OSError("no such file")
        self.assertTrue(D.look(self.project, 1745, self.said.append, find=lambda t: "h", pull=none)["go"])
        self.assertTrue(D.look(self.project, 1745, self.said.append, find=lambda t: None)["go"])
        self.assertIn("wasn't looked at", self.said[-1])

    def test_only_the_newest_copies_are_kept(self):
        self.look()
        meta = D.paths.data("robotcode", "last", "pulled.json")
        with open(meta, encoding="utf-8") as fh:
            was = json.load(fh)
        for i in range(8):
            with open(meta, "w", encoding="utf-8") as fh:
                json.dump(dict(was, jar_mtime=1700000000 + i), fh)     # another program each time
            D.keep(D.paths.data("robotcode", "last"), "Two words", now=1700000000 + 60 * i)
        D.keep(D.paths.data("robotcode", "last"), "Other", now=1700000000)
        names = os.listdir(D.paths.data("robotcode", "kept"))
        self.assertEqual((sum(n.startswith("two-words-") for n in names), sum(n.startswith("other-") for n in names)), (D.KEEP, 1))

    def run_deploy(self, verdict, replace=False, code=0):
        args = argparse.Namespace(project="x", task="deploy", headless=False, offline=False, ds=False, json=False, replace=replace)
        out = mock.Mock()
        out.done.side_effect = lambda c=0: c
        out.fail.side_effect = lambda *a, **k: 2
        with mock.patch.object(cli, "resolve_project", return_value=self.project), mock.patch.object(cli, "builds_the_library", return_value=True), \
                mock.patch.object(cli, "clean_stale_classes", return_value=[]), mock.patch.object(cli, "robot_gradle", return_value=(["x"], ".", {})), \
                mock.patch.object(D, "look", return_value=verdict), mock.patch("subprocess.call", return_value=code) as ran:
            return cli.cmd_robot(args, out), ran.called

    def test_the_command_stops_unless_told_to_replace(self):
        stop = {"go": False, "why": "other", "rows": [], "runs": "Other", "kept": "k"}
        self.assertEqual(self.run_deploy(stop), (2, False))
        self.assertFalse(os.path.exists(D._record("Two words")))
        self.assertEqual(self.run_deploy(stop, replace=True), (0, True))
        self.assertTrue(os.path.exists(D._record("Two words")), "what it put there is known next time")

    def test_a_deploy_that_failed_is_not_remembered(self):
        self.assertTrue(self.run_deploy({"go": True, "why": "same", "rows": []}, code=1)[1])
        self.assertFalse(os.path.exists(D._record("Two words")))


if __name__ == "__main__":
    unittest.main()
