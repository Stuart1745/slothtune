"""Decision 312: the robot's code pulled off the robot (its jar, deploy files and the source the jar
carries), compared with the robot projects on the laptop, and written out as a project."""

import io
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
import zipfile

from slothtune import robotcode as RC
from slothtune.robotrepo import ROBOTS


class Attr:
    def __init__(self, name, size=0, mtime=1765500000, folder=False):
        self.filename, self.st_size, self.st_mtime = name, size, mtime
        self.st_mode = stat.S_IFDIR if folder else stat.S_IFREG


class FakeRobot:
    """An SFTP session onto a made-up /home/lvuser: ``files`` {remote path: bytes}."""

    def __init__(self, files):
        self.files, self.closed = files, False

    def listdir_attr(self, d):
        d = d.rstrip("/")
        kids = {}
        for p, data in self.files.items():
            if p.startswith(d + "/"):
                rest = p[len(d) + 1:]
                head = rest.split("/")[0]
                kids[head] = Attr(head, len(data), folder="/" in rest)
        if not kids:
            raise IOError(d)
        return list(kids.values())

    def stat(self, p):
        return Attr(p, len(self.files[p]))

    def get(self, remote, local, callback=None):
        with open(local, "wb") as fh:
            fh.write(self.files[remote])
        if callback:
            callback(len(self.files[remote]), len(self.files[remote]))

    def open(self, p, mode="r"):
        if p not in self.files:
            raise IOError(p)
        return io.BytesIO(self.files[p])

    def close(self):
        self.closed = True


class FakeSsh:
    def close(self):
        pass


def jar(source=True, commit="abc1234"):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("frc/robot/Main.class", b"\xca\xfe")
        if source:
            z.writestr("backup/build.gradle", "plugins { id 'edu.wpi.first.GradleRIO' version '2026.2.1' }\n")
            z.writestr("backup/settings.gradle", "\n")
            z.writestr("backup/src/main/java/frc/robot/Robot.java", "class Robot {}\r\n")
            z.writestr("backup/src/main/deploy/swerve/swervedrive.json", "{}")
            z.writestr("backup/common/slothtune/java/Lib.java", "class Lib {}\n")
            z.writestr("backup/../escape.txt", "never written")
            z.writestr("backup/slothtune-source.json", json.dumps(
                {"project": "Testbot", "commit": commit, "branch": "next", "folder": "Testbot/", "changed": 0}))
    return b.getvalue()


def robot(source=True, commit="abc1234"):
    return FakeRobot({
        "/home/lvuser/robotCommand": b'/usr/local/frc/JRE/bin/java -XX:+UseG1GC -jar "/home/lvuser/Testbot.jar"\n',
        "/home/lvuser/Testbot.jar": jar(source, commit),
        "/home/lvuser/deploy/swerve/swervedrive.json": b"{}",
        "/home/lvuser/deploy/pathplanner/autos/Left.auto": b"{\"x\": 1}",
    })


class Pull(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dest = os.path.join(self.tmp, "last")

    def test_the_jar_named_by_robot_command_and_every_deploy_file_come(self):
        fake = robot()
        got = RC.pull("10.17.45.2", self.dest, opener=lambda h: (FakeSsh(), fake), now=1765500000)
        self.assertTrue(fake.closed)
        self.assertEqual(got["jar"], "/home/lvuser/Testbot.jar")
        self.assertEqual(got["deploy_files"], 2)
        self.assertEqual(got["name"], "Testbot")
        self.assertTrue(got["has_source"])
        self.assertEqual(got["source"]["info"]["commit"], "abc1234")
        self.assertTrue(os.path.isfile(os.path.join(self.dest, "deploy", "pathplanner", "autos", "Left.auto")))
        self.assertTrue(os.path.isfile(os.path.join(self.dest, "source", "src", "main", "java", "frc", "robot", "Robot.java")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "escape.txt")))
        self.assertFalse(os.path.exists(self.dest + ".part"))

    def test_a_jar_without_source_still_gives_its_deploy_files(self):
        got = RC.pull("h", self.dest, opener=lambda h: (FakeSsh(), robot(source=False)))
        self.assertFalse(got["has_source"])
        self.assertIsNone(got["source"])
        with self.assertRaises(ValueError):
            RC.make_project(got, self.tmp)

    def test_jar_name(self):
        self.assertEqual(RC.jar_name('java -jar "/home/lvuser/Peashooter.jar" x'), "/home/lvuser/Peashooter.jar")
        self.assertEqual(RC.jar_name('java -jar "/home/lvuser/Black team.jar" x'), "/home/lvuser/Black team.jar")
        self.assertEqual(RC.jar_name("java -jar /home/lvuser/Peashooter.jar x"), "/home/lvuser/Peashooter.jar")
        self.assertIsNone(RC.jar_name("nothing"))


def git(path, *args):
    subprocess.run(["git", "-C", path, *args], check=True, capture_output=True)


class Compare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def laptop(self, name, robot_java="class Robot {}\n"):
        p = os.path.join(self.tmp, name)
        os.makedirs(os.path.join(p, "src", "main", "java", "frc", "robot"))
        os.makedirs(os.path.join(p, "src", "main", "deploy", "swerve"))
        with open(os.path.join(p, "src", "main", "java", "frc", "robot", "Robot.java"), "w", newline="\n") as fh:
            fh.write(robot_java)
        with open(os.path.join(p, "src", "main", "deploy", "swerve", "swervedrive.json"), "w") as fh:
            fh.write("{}")
        with open(os.path.join(p, "build.gradle"), "w", newline="\n") as fh:
            fh.write("plugins { id 'edu.wpi.first.GradleRIO' version '2026.2.1' }\n")
        with open(os.path.join(p, "settings.gradle"), "w", newline="\n") as fh:
            fh.write("\n")
        return {"name": name, "path": p}

    def test_the_same_source_ranks_first_and_line_endings_dont_count(self):
        same, other = self.laptop("Same"), self.laptop("Other", "class Robot { int x; }\n")
        git(same["path"], "init", "-q")
        git(same["path"], "-c", "user.email=t", "-c", "user.name=t", "add", ".")
        git(same["path"], "-c", "user.email=t", "-c", "user.name=t", "commit", "-qm", "x")
        head = subprocess.run(["git", "-C", same["path"], "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        pulled = RC.pull("h", os.path.join(self.tmp, "last"), opener=lambda h: (FakeSsh(), robot(commit=head)))
        got = RC.compare(pulled, [other, same])
        self.assertEqual([g["name"] for g in got], ["Same", "Other"])
        self.assertTrue(got[0]["same_commit"])
        self.assertTrue(got[0]["exact"])
        self.assertIn("same commit", got[0]["verdict"].lower())
        self.assertFalse(got[1]["exact"])
        # The same commit with build.gradle changed and not committed is not what the robot runs.
        with open(os.path.join(same["path"], "build.gradle"), "a") as fh:
            fh.write("// changed\n")
        again = RC.compare(pulled, [same])[0]
        self.assertTrue(again["same_commit"])
        self.assertFalse(again["exact"])
        self.assertIn("1 file differs", again["verdict"])

    def test_a_project_written_out_has_the_library_beside_it(self):
        pulled = RC.pull("h", os.path.join(self.tmp, "last"), opener=lambda h: (FakeSsh(), robot()))
        wrapper = os.path.join(ROBOTS, "Peashooter")
        out = RC.make_project(pulled, os.path.join(self.tmp, "out"), wrapper_from=wrapper if os.path.isdir(wrapper) else None,
                              today="2026-12-12")
        self.assertTrue(out.endswith(os.path.join("Testbot from the robot 2026-12-12", "Testbot")))
        top = os.path.dirname(out)
        self.assertTrue(os.path.isfile(os.path.join(top, "common", "slothtune", "java", "Lib.java")))
        self.assertFalse(os.path.isdir(os.path.join(out, "common")))
        self.assertTrue(os.path.isfile(os.path.join(out, "src", "main", "deploy", "pathplanner", "autos", "Left.auto")))
        self.assertIn("abc1234", open(os.path.join(top, "FROM THE ROBOT.txt"), encoding="utf-8").read())
        again = RC.make_project(pulled, os.path.join(self.tmp, "out"), today="2026-12-12")
        self.assertIn("(2)", again)


if __name__ == "__main__":
    unittest.main()
