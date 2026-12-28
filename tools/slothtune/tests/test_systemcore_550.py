"""Decisions 550 and 551: the robot's code and logs come off a 2027 SystemCore, and a kept copy goes back on one
(robotcontroller.py). On a made-up SystemCore laid out as WPILib 2027's deploy lays it out: none has been tried."""
import functools
import io
import json
import os
import re
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

from paramiko.ssh_exception import AuthenticationException

from slothtune import deploying, deploylook, postmatch, putback as P, robotcode as RC, robotcontroller as CT, wpiyear
from slothtune.tests.test_putback_547 import Rio
from slothtune.tests.test_robotcode_312 import Attr, FakeRobot, FakeSsh

HOME = "/home/systemcore"
LIBS = HOME + "/wpilib/classpath"
JAR = LIBS + "/Two words.jar"
SETTING = "/swerve/modules/pidfproperties.json"
REV = LIBS + "/REVLib-java-2027.0.0-beta-2.jar"


def args(*jars):
    # WPILibJavaArtifact.generateArgFile, line for line.
    return "\n".join(["-XX:+UseZGC", "-Djava.library.path=" + HOME + "/wpilib/third-party/lib", '-cp "\\',
                      *[j + ":\\" for j in jars[:-1]], jars[-1] + '"', "frc.robot.Main", ""])


@functools.lru_cache(None)      # a zip keeps the time it was made: two of the same made seconds apart differ
def program(text):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("Main.class", text)
        z.writestr("backup/build.gradle", 'plugins {\n id "java"\n id "org.wpilib.GradleRIO" version "2027.1-1.0-beta"\n}')
        z.writestr("backup/vendordeps/REVLib.json", json.dumps({"name": "REVLib", "version": "2027.0.0-beta-2"}))
        z.writestr("backup/slothtune-source.json", json.dumps({"project": "Two words", "commit": "abc1234def"}))
    return b.getvalue()


def files(jar, setting, libs=(REV,)):
    return {HOME + "/robotCommand": b"/usr/bin/java @/home/systemcore/robotCommand.args\n",
            HOME + "/robotCommand.args": args(JAR, *libs).encode(), JAR: jar, **{x: b"library" for x in libs}, HOME + "/deploy" + SETTING: setting}


class Core(Rio):
    def run(self, cmd, timeout=20.0):
        if cmd in (CT.SYSTEMCORE.stop, CT.SYSTEMCORE.start):
            self.cmds.append(cmd)
            self.running = cmd == CT.SYSTEMCORE.start
            return 0, ""
        return super().run(cmd, timeout)


class PullAndBack(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="slothtune-550-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch("slothtune.paths.DATA", os.path.join(self.dir, "data"))
        p.start()
        self.addCleanup(p.stop)
        self.project = mock.Mock(path=os.path.join(self.dir, "Two words"), year="2027_beta1")
        self.project.name = "Two words"
        self.clock = 0

    def look(self, robot, c=CT.SYSTEMCORE, spare=None):
        self.clock += 60
        with mock.patch.object(deploylook.time, "strftime", return_value=f"20261228-{self.clock:06d}"), \
                mock.patch.object(CT, "connect", return_value=(FakeSsh(), robot, c)), mock.patch.object(CT, "find", return_value="10.17.45.2"):
            return deploylook.look(self.project, 1745, self.said.append if hasattr(self, "said") else lambda s: None, spare=spare)

    def back(self, robot, kept_id):
        job = deploying.Job()
        put = lambda *a, **k: P.put(*a, opener=lambda h: robot, **k)  # noqa: E731
        job.back(self.project, 1745, kept_id, look=lambda p, t, s, spare=None: self.look(robot, spare=spare), put=put)
        job.thread.join(60)
        return job.view()

    def test_the_program_is_the_jar_that_is_not_a_library(self):
        dest = os.path.join(self.dir, "last")
        robot = Core(files(program("new"), b'{"kP": 2}'))
        with mock.patch.object(CT, "connect", return_value=(FakeSsh(), robot, CT.SYSTEMCORE)):
            got = RC.pull("10.17.45.2", dest)
        self.assertEqual((got["jar"], got["controller"], got["name"], got["has_source"], got["deploy_files"]), (JAR, "SystemCore", "Two words", True, 1))
        self.assertEqual(P.libs(dest), {"WPILib": "2027.1-1.0-beta", "REVLib": "2027.0.0-beta-2"})
        self.assertEqual(CT.classpath(args(JAR, REV)), [JAR, REV])
        self.assertEqual(CT.own_jar(args(REV, JAR)), [JAR])
        self.assertEqual(CT.own_jar(None), [])

    def test_a_deploy_keeps_a_copy_and_the_copy_goes_back(self):
        old = Core(files(program("old"), b'{"kP": 1}'))
        v = self.look(old)
        self.assertEqual((v["why"], v["runs"]), ("differs" if v["rows"] else "same", "Two words"))
        robot = Core(files(program("new"), b'{"kP": 2}'))
        robot.mtime += 500
        got = self.back(robot, os.path.basename(v["kept"]))
        self.assertEqual(got["state"], "done", got)
        self.assertEqual(robot.files, files(program("old"), b'{"kP": 1}'))
        self.assertEqual([c for c in robot.cmds if "systemctl" in c], [CT.SYSTEMCORE.stop, CT.SYSTEMCORE.start])
        self.assertFalse([c for c in robot.cmds if "lvuser" in c or "natinst" in c], "nothing of a roboRIO's")

    def test_a_library_the_robot_no_longer_has(self):
        old = os.path.basename(self.look(Core(files(program("old"), b"{}", (REV, LIBS + "/extra-1.0.jar"))))["kept"])
        robot = Core(files(program("new"), b"{}"))
        robot.mtime += 500
        was = dict(robot.files)
        v = self.back(robot, old)
        self.assertIn("extra-1.0.jar", v["text"])
        self.assertIn("Nothing on the robot changed", v["text"])
        self.assertEqual((robot.files, robot.running), (was, True))

    def test_the_other_years_controller_is_said_and_never_mixed(self):
        self.said = []
        rio = FakeRobot({"/home/lvuser/robotCommand": b'java -jar "/home/lvuser/Two words.jar"', "/home/lvuser/Two words.jar": program("x"),
                         "/home/lvuser/deploy" + SETTING: b"{}"})
        self.assertEqual(self.look(rio, CT.ROBORIO)["why"], "unread")
        self.assertIn("it has a roboRIO, and this code is for a SystemCore", " ".join(self.said))
        a, b = os.path.join(self.dir, "a"), os.path.join(self.dir, "b")
        with mock.patch.object(CT, "connect", return_value=(FakeSsh(), rio, CT.ROBORIO)):
            RC.pull("h", a)
        with mock.patch.object(CT, "connect", return_value=(FakeSsh(), Core(files(program("x"), b"{}")), CT.SYSTEMCORE)):
            RC.pull("h", b)
        self.assertEqual(P.unfit(a, b), "That copy came off a roboRIO, and this robot has a SystemCore.")
        self.assertIsNone(P.unfit(b, b))
        os.remove(os.path.join(b, RC.ARGS))
        self.assertIn("no whole program", P.unfit(b, b))


class SignIn(unittest.TestCase):
    def ssh(self, takes):
        self.tried = []

        def make(host, timeout=0, user="admin", password=""):
            self.tried.append(user)
            if user != takes:
                raise AuthenticationException("no")
            return mock.Mock(client=mock.Mock(open_sftp=lambda: "sftp"))
        return make

    def test_the_one_it_takes_says_which_controller_it_is(self):
        with mock.patch.object(CT, "sign_in_word", return_value="x"):
            self.assertIs(CT.connect("h", CT.ROBORIO, self.ssh("systemcore"))[2], CT.SYSTEMCORE)
            self.assertEqual(self.tried, ["lvuser", "systemcore"])
            self.assertIs(CT.connect("h", CT.SYSTEMCORE, self.ssh("lvuser"))[2], CT.ROBORIO)
            with self.assertRaisesRegex(OSError, "took neither"):
                CT.connect("h", CT.ROBORIO, self.ssh("nobody"))
        with mock.patch.object(CT, "sign_in_word", return_value=None), self.assertRaisesRegex(OSError, "needs WPILib 2027 on this laptop"):
            CT.connect("h", CT.ROBORIO, self.ssh("systemcore"))

    def test_its_password_is_read_from_wpilibs_plugin_and_is_nowhere_in_ours(self):
        with tempfile.TemporaryDirectory() as d:
            at = os.path.join(d, "wpilib", "2027_beta1", "maven", "org", "wpilib", "GradleRIO", "2027.1")
            os.makedirs(at)
            with mock.patch.object(wpiyear, "install_dir", lambda y: os.path.join(d, "wpilib", str(y))):
                self.assertIsNone(CT.sign_in_word())
                with zipfile.ZipFile(os.path.join(at, "GradleRIO-2027.1-sources.jar"), "w") as z:
                    z.writestr("org/wpilib/gradlerio/deploy/systemcore/Systemcore.java", 'private String password = "made up";')
                self.assertEqual(CT.sign_in_word(), "made up")
        with open(CT.__file__, encoding="utf-8") as fh:
            self.assertIsNone(re.search(r"""password\s*=\s*["'][^"']""", fh.read()))

    def test_where_it_looks(self):
        up = lambda h, p, t: h in ("10.17.45.2", "172.26.0.1")  # noqa: E731
        with mock.patch("slothtune.link.own_addresses", return_value={"172.26.0.1"}):
            self.assertEqual(CT.find([1745], CT.SYSTEMCORE, probe=up), "10.17.45.2")
            self.assertIsNone(CT.find([], CT.SYSTEMCORE, probe=up), "Windows' own switch is no robot")
        with mock.patch("slothtune.link.own_addresses", return_value=set()):
            self.assertEqual(CT.find([], CT.ROBORIO, probe=up), "172.26.0.1", "a SystemCore on USB with 2026 code picked")
        self.assertIs(CT.of(mock.Mock(year="2027_beta1")), CT.SYSTEMCORE)
        self.assertIs(CT.of(mock.Mock(year="2026")), CT.ROBORIO)
        self.assertIs(CT.of(None), CT.ROBORIO)


class Logs(unittest.TestCase):
    def test_they_come_off_the_stick_and_its_own_storage(self):
        robot = FakeRobot({"/u/logs/FRC_1.wpilog": b"one", "/home/systemcore/logs/FRC_2.wpilog": b"two!"})
        robot.stat = lambda p: Attr(p, len(robot.files[p]))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(CT, "connect", return_value=(FakeSsh(), robot, CT.SYSTEMCORE)):
            r = postmatch.pull("10.17.45.2", d, c=CT.SYSTEMCORE)
            self.assertEqual(sorted(f["name"] for f in r["pulled"]), ["FRC_1.wpilog", "FRC_2.wpilog"])
            robot.files.clear()
            self.assertIn("/u/logs or /home/systemcore/logs", postmatch.pull("10.17.45.2", d)["message"])


if __name__ == "__main__":
    unittest.main()
