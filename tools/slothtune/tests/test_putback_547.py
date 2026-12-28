"""Decision 547: a kept copy of the robot's code goes back on the robot (putback.py), on a made-up roboRIO."""
import hashlib
import functools
import io
import json
import os
import re
import shlex
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

from slothtune import deploying, deploylook, putback as P, robotcode as RC
from slothtune.tests.test_robotcode_312 import Attr, FakeRobot, FakeSsh

HOME = "/home/lvuser"
JAR = HOME + "/Two words.jar"
SETTING = "/swerve/modules/pidfproperties.json"


@functools.lru_cache(None)      # a zip keeps the time it was made: two of the same made seconds apart differ
def program(text, rev="2026.0.1"):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("Main.class", text)
        z.writestr("backup/build.gradle", 'plugins {\n id "edu.wpi.first.GradleRIO" version "2026.2.1"\n}')
        z.writestr("backup/vendordeps/REVLib.json", json.dumps({"name": "REVLib", "version": rev}))
        z.writestr("backup/slothtune-source.json", json.dumps({"project": "Two words", "commit": "abc1234def", "branch": "main", "changed": 2}))
    return b.getvalue()


def files(jar, setting):
    return {HOME + "/robotCommand": f'java -jar "{JAR}"\n'.encode(), JAR: jar, HOME + "/deploy" + SETTING: setting}


class Rio(FakeRobot):
    """Enough of a roboRIO's shell for what putback runs: its files change as the real ones would."""

    def __init__(self, files, free_mb=500, fail=None):
        super().__init__(files)
        self.free, self.fail, self.cmds, self.running, self.mtime = free_mb * 1024, fail, [], True, 1700000000
        self.client = mock.Mock(open_sftp=lambda: self)

    def stat(self, p):
        a = Attr(p, len(self.files[p]))
        a.st_mtime = self.mtime
        return a

    def put(self, local, remote):
        with open(local, "rb") as fh:
            self.files[remote] = fh.read()

    def open(self, p, mode="r"):
        if mode == "r":
            return super().open(p, mode)
        robot = self

        class Out(io.BytesIO):
            def close(self):
                robot.files[p] = self.getvalue()
                super().close()
        return Out()

    def _under(self, p):
        return [f for f in self.files if f == p or f.startswith(p + "/")]

    def run(self, cmd, timeout=20.0):
        self.cmds.append(cmd)
        if self.fail and re.search(self.fail, cmd):
            return 1, "no"
        if cmd == P.CT.ROBORIO.stop:
            self.running = False
            return 1, ""      # nothing was running: no failure
        if cmd == P.CT.ROBORIO.start:
            self.running = True
            return 0, ""
        if cmd.startswith("df "):
            return 0, f"/dev/x 1000000 1 {self.free} 1% /home"
        if cmd.startswith("md5sum "):
            return 0, hashlib.md5(self.files[shlex.split(cmd)[1]]).hexdigest() + "  x"
        for part in re.split(r"&&|;", cmd):
            w = [x for x in shlex.split(part) if x not in ("then", "if", "fi", "{", "}")]
            if w[:1] == ["rm"]:
                for top in w[2:]:
                    for f in self._under(top):
                        del self.files[f]
            elif w[:1] == ["mv"]:
                a, b = w[-2:]
                for f in self._under(a):
                    self.files[b + f[len(a):]] = self.files.pop(f)
        return 0, ""


class PutBack(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="slothtune-547-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch("slothtune.paths.DATA", os.path.join(self.dir, "data"))
        p.start()
        self.addCleanup(p.stop)
        self.project = mock.Mock(path=os.path.join(self.dir, "Two words"))
        self.project.name = "Two words"
        self.clock = 1700000000
        self.old = self.copy_of(Rio(files(program("old"), b'{"kP": 1}')))
        self.robot = Rio(files(program("new"), b'{"kP": 2}'))
        self.robot.files[HOME + "/deploy/only new.json"] = b"{}"
        self.robot.mtime += 500

    def look(self, robot, **kw):
        self.clock += 60
        with mock.patch.object(deploylook.time, "strftime", return_value=f"20261228-{self.clock % 1000000:06d}"):
            return deploylook.look(self.project, 1745, lambda s: None, find=lambda t: "10.17.45.2",
                                   pull=lambda h, d: RC.pull(h, d, opener=lambda _h: (FakeSsh(), robot)), **kw)

    def copy_of(self, robot):
        return os.path.basename(self.look(robot)["kept"])

    def back(self, robot=None, kept_id=None, **kw):
        robot, job, ended = robot or self.robot, deploying.Job(), []
        put = lambda *a, **k: P.put(*a, opener=lambda h: robot, **k)  # noqa: E731
        self.assertTrue(job.back(self.project, 1745, kept_id or self.old, look=lambda p, t, s, spare=None: self.look(robot, spare=spare),
                                 put=put, done=lambda ok, v: ended.append(ok), **kw))
        job.thread.join(60)
        self.assertEqual(ended, [job.view()["state"] == "done"])
        return job.view()

    def test_the_old_program_and_settings_are_back_and_running(self):
        self.assertEqual([(k["id"], k["commit"], k["branch"], k["changed"]) for k in P.kept("Two words")], [(self.old, "abc1234", "main", 2)])
        v = self.back()
        self.assertEqual(v["state"], "done", v)
        self.assertEqual(self.robot.files, files(program("old"), b'{"kP": 1}'), "and nothing left over, nor the newer code's own file")
        self.assertTrue(self.robot.running)
        self.assertLess(self.robot.cmds.index(next(c for c in self.robot.cmds if c.startswith("md5sum"))), self.robot.cmds.index(P.CT.ROBORIO.stop),
                        "checked before the program is stopped")
        self.assertEqual(len(P.kept("Two words")), 2, "what it replaced is kept")

    def test_a_failure_before_the_swap_changes_nothing(self):
        for fail in ("^md5sum", "^mkdir", "^df"):
            was = dict(self.robot.files)
            self.robot.fail = fail
            v = self.back()
            self.assertEqual((v["state"], self.robot.files, self.robot.running), ("error", was, True), fail)
            self.assertIn("Nothing on the robot changed", v["text"])

    def test_a_failure_after_it_says_the_robot_may_have_no_code(self):
        self.robot.fail = "^mv "
        v = self.back()
        self.assertEqual((v["state"], v["why"]), ("error", "half"))
        self.assertNotIn("Nothing on the robot changed", v["text"])

    def test_other_libraries_are_refused(self):
        for jar, said in ((program("new", rev="2026.0.5"), "REVLib 2026.0.1 (the robot has 2026.0.5)"), (b"not a zip", "can't be told")):
            r = Rio(files(jar, b"{}"))
            r.mtime += 900
            v = self.back(r)
            self.assertEqual((v["why"], r.running, r.files[JAR]), ("unfit", True, jar), v)
            self.assertIn(said, v["text"])

    def test_a_full_robot(self):
        self.robot.free = 8 * 1024 + 1     # room for one program, not two
        self.assertEqual(self.back()["state"], "done")
        self.assertEqual(self.robot.files, files(program("old"), b'{"kP": 1}'))
        self.setUp()
        self.robot.free = 10
        v = self.back()
        self.assertIn("MB free", v["text"])
        self.assertTrue(self.robot.running)

    def test_enabled_meanwhile_or_the_same_code_or_gone(self):
        was = dict(self.robot.files)
        v = self.back(blocked=lambda: "The robot is teleop: disable it first.")
        self.assertEqual((v["text"], self.robot.files), ("The robot is teleop: disable it first. Nothing on the robot changed.", was))
        self.assertEqual(self.back(Rio(files(program("old"), b'{"kP": 1}')))["why"], "same")
        self.assertIn("isn't on this laptop", self.back(kept_id="../../secrets")["text"])

    def test_looking_again_keeps_no_second_copy_and_never_drops_the_one_wanted(self):
        self.assertEqual(self.copy_of(Rio(files(program("old"), b'{"kP": 1}'))), self.old)
        for i in range(6):
            r = Rio(files(program(f"v{i}"), b"{}"))
            r.mtime += 10 + i
            self.look(r, spare=os.path.join("x", self.old))
        self.assertIn(self.old, [k["id"] for k in P.kept("Two words")])
        self.assertEqual(len(P.kept("Two words")), deploylook.KEEP + 1)


if __name__ == "__main__":
    unittest.main()
