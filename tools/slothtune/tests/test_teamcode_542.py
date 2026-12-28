"""Decision 542: this copy's settings against the team's own code (teamcode.py)."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from slothtune import server, teamcode as T

PIDF = '{\n  "drive": {\n    "p": 1,\n    "i": 0\n  },\n  "angle": {\n    "p": 0.005,\n    "d": 0.0005\n  }\n}'
POD = '{\n  "drive": { "type": "sparkmax_neo", "id": 5 },\n  "absoluteEncoderOffset": 7.3\n}\n'


def write(top, files):
    for rel, text in files.items():
        p = os.path.join(top, *T.DEPLOY.split("/"), *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)


class TheRows(unittest.TestCase):
    def rows(self, mine, theirs):
        return {r["what"]: r for r in T.compare(mine, theirs)["rows"]}

    def test_only_what_differs_in_a_persons_words(self):
        mine = {"swerve/modules/pidfproperties.json": PIDF.replace("0.005,", "0.01,"),
                "swerve/modules/backleft.json": POD.replace("sparkmax_neo", "sparkflex_vortex")}
        theirs = {"swerve/modules/pidfproperties.json": PIDF, "swerve/modules/backleft.json": POD}
        r = self.rows(mine, theirs)
        self.assertEqual(set(r), {"Steering kP", "Back left: drive motor"})
        self.assertEqual((r["Steering kP"]["mine"], r["Steering kP"]["theirs"], r["Steering kP"]["group"]), (0.01, 0.005, "Gains"))

    def test_one_loops_gains_go_together(self):
        mine = {"swerve/modules/pidfproperties.json": PIDF.replace("0.005,", "0.01,").replace("0.0005", "0.0001").replace('"p": 1,', '"p": 2,')}
        r = self.rows(mine, {"swerve/modules/pidfproperties.json": PIDF})
        self.assertEqual(r["Steering kP"]["set"], r["Steering kD"]["set"])
        self.assertNotEqual(r["Steering kP"]["set"], r["Drive kP"]["set"])

    def test_the_same_number_written_two_ways_is_the_same(self):
        self.assertEqual(self.rows({"swerve/swervedrive.json": '{"a": 1.0, "b": 0.10}'}, {"swerve/swervedrive.json": '{"a": 1, "b": 0.1}'}), {})
        self.assertEqual(len(self.rows({"swerve/swervedrive.json": '{"a": true}'}, {"swerve/swervedrive.json": '{"a": 1}'})), 1)

    def test_a_setting_only_they_have_is_shown_and_never_removed(self):
        r = self.rows({"swerve/swervedrive.json": "{}"}, {"swerve/swervedrive.json": '{"gyroInvert": false}'})["gyroInvert"]
        self.assertEqual((r["mine_set"], r["theirs_set"], r["pick"]), (False, True, False))

    def test_whole_files_only_one_side_has(self):
        c = T.compare({"swerve/slothtune.json": "{}"}, {"swerve/other.json": "{}"})
        self.assertEqual((c["only_mine"], c["only_theirs"], c["rows"]), (["swerve/slothtune.json"], ["swerve/other.json"], []))

    def test_a_file_that_is_not_json_is_said_not_guessed(self):
        self.assertEqual(T.compare({"swerve/a.json": "{"}, {"swerve/a.json": "{}"})["bad"], ["swerve/a.json"])


@unittest.skipUnless(shutil.which("git"), "git not installed")
class WithGit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="slothtune-teamcode-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.repo, self.mine = os.path.join(self.dir, "team"), os.path.join(self.dir, "mine", "Robot A")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.theirs = os.path.join(self.repo, "Robot A")
        write(self.theirs, {"swerve/modules/pidfproperties.json": PIDF, "swerve/modules/backleft.json": POD})
        self.commit("first", "2026-11-01T12:00:00Z")
        self.git("checkout", "-q", "-b", "daily")
        write(self.theirs, {"swerve/modules/backleft.json": POD.replace("7.3", "9.9")})
        self.commit("newer", "2026-12-01T12:00:00Z")
        self.git("checkout", "-q", "main")
        write(self.mine, {"swerve/modules/pidfproperties.json": PIDF.replace("0.0005", "0.0001").replace('"p": 1,', '"p": 0.05,').replace("\n", "\r\n"),
                          "swerve/modules/backleft.json": POD, "swerve/slothtune.json": "{}"})

    def git(self, *a, **env):
        return subprocess.run(["git", "-C", self.repo, *a], check=True, capture_output=True, env=dict(os.environ, **env)).stdout.decode()

    def commit(self, words, when):
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "-m", words, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when)

    def found(self):
        return [{"name": "Robot A", "path": p, "yagsl": True} for p in (self.mine, self.theirs)]

    def test_its_branches_newest_first_and_not_this_copy(self):
        got = T.copies("Robot A", self.mine, self.found())
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0]["git"])
        self.assertEqual([b["name"] for b in got[0]["branches"]], ["daily", "main"])

    def test_worktrees_of_one_repository_are_one_copy(self):
        wt = os.path.join(self.dir, "wt")
        self.git("worktree", "add", "-q", "--detach", wt)
        extra = {"name": "Robot A", "path": os.path.join(wt, "Robot A"), "yagsl": True}
        got = T.copies("Robot A", self.mine, [extra] + self.found())
        self.assertEqual([os.path.normcase(os.path.realpath(c["path"])) for c in got], [os.path.normcase(os.path.realpath(self.theirs))])
        self.assertEqual(T.copies("Robot A", self.theirs, [extra] + self.found()[1:]), [], "another worktree of the copy that is open")

    def test_the_patch_applies_and_changes_only_what_was_picked(self):
        mine, theirs = T.texts(self.mine), T.texts(self.theirs, "refs/heads/daily")
        rows = {r["what"]: r for r in T.compare(mine, theirs)["rows"]}
        self.assertEqual(set(rows), {"Drive kP", "Steering kD", "Back left: encoder zero (deg)"})
        text = T.patch(mine, theirs, [rows["Drive kP"]["id"], rows["Steering kD"]["id"]], "Robot A")
        self.assertIn("No newline at end of file", text)
        path = T.save(text, "Robot A", os.path.join(self.dir, "reports"))
        before = self.git("status", "--porcelain") + self.git("rev-parse", "HEAD")
        self.assertEqual(before.strip(), self.git("rev-parse", "HEAD").strip(), "reading it changed nothing there")
        self.git("checkout", "-q", "daily")
        self.git("apply", "--check", path)
        self.git("apply", path)
        after = T.texts(self.theirs)
        pid = json.loads(after["swerve/modules/pidfproperties.json"])
        self.assertEqual((pid["drive"]["p"], pid["angle"]["d"], pid["angle"]["p"]), (0.05, 0.0001, 0.005))
        self.assertEqual(json.loads(after["swerve/modules/backleft.json"])["absoluteEncoderOffset"], 9.9, "theirs, not picked")

    def test_gains_the_java_sets_are_said(self):
        java = os.path.join(self.theirs, "src", "main", "java", "frc", "robot")
        os.makedirs(java)
        with open(os.path.join(java, "Drive.java"), "w", encoding="utf-8") as fh:
            fh.write("void set(PIDFConfig drive) {}\n// new PIDFConfig(1, 0, 0)\nset(new PIDFConfig(0.05, 0, 0, 0, 0));\n")
        self.commit("java", "2026-12-02T12:00:00Z")
        self.assertEqual(T.gains_in_java(self.theirs), ["Drive.java:3"])
        self.assertEqual(T.gains_in_java(self.theirs, "refs/heads/main"), ["Drive.java:3"])
        self.assertEqual(T.gains_in_java(self.theirs, "refs/heads/daily"), [])

    def test_taking_values_writes_only_those_here(self):
        """Decision 544."""
        mine, theirs = T.texts(self.mine), T.texts(self.theirs, "refs/heads/daily")
        rows = {r["what"]: r for r in T.compare(mine, theirs)["rows"]}
        new, text = T.take(mine, theirs, [rows["Drive kP"]["id"]])
        self.assertEqual(list(new), ["swerve/modules/pidfproperties.json"])
        self.assertEqual(new["swerve/modules/pidfproperties.json"], mine["swerve/modules/pidfproperties.json"].replace("0.05,", "1,"))
        self.assertIn('+    "p": 1,', text)

    def test_two_yagsl_years_are_shown_and_never_mixed(self):
        old, new = '{"currentLimit": {"drive": 40}, "a": 1}', '{"statorCurrentLimit": {"drive": 40}, "a": 2}'
        c = T.compare({"swerve/modules/physicalproperties.json": old}, {"swerve/modules/physicalproperties.json": new})
        self.assertEqual(c["years"], [2026, 2027])
        self.assertTrue(c["rows"] and not any(r["pick"] or r["take"] for r in c["rows"]))

    def test_what_was_pulled_off_the_robot(self):
        pulled, S = os.path.join(self.dir, "last"), mock.Mock(project=mock.Mock(path=self.mine))
        S.project.name = "Robot A"
        for rel, text in {"swerve/modules/pidfproperties.json": PIDF, "swerve/modules/backleft.json": POD}.items():
            p = os.path.join(pulled, "deploy", *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text)
        meta = {"jar": "/home/lvuser/Robot A.jar", "pulled": 1700000000, "source": None}
        with mock.patch.object(server, "S", S), mock.patch.object(server, "_laptop_projects", self.found), mock.patch.object(server, "_TEAMCODE", {}), \
                mock.patch.object(server, "_code_dir", lambda: pulled), mock.patch.object(server, "_other_robot", lambda: None), \
                mock.patch.object(server, "_case_add", lambda *a, **k: False):
            with open(os.path.join(pulled, "pulled.json"), "w", encoding="utf-8") as fh:
                json.dump(meta, fh)
            c = server.api_teamcode()["copies"][0]
            ask = {"path": c["path"], "ref": c["branches"][0]["ref"]}
            self.assertEqual((c["pulled"], ask["ref"]), (1700000000, T.PULLED))
            rows = {r["what"]: r for r in server.api_teamcode_compare(ask)["rows"]}
            self.assertEqual(set(rows), {"Drive kP", "Steering kD"})
            ask["ids"] = [rows["Drive kP"]["id"]]
            self.assertFalse(server.api_teamcode_patch(ask)["ok"], "a patch is for the team's code")
            before = T.texts(self.mine)
            shown = server.api_teamcode_take(ask)
            self.assertTrue(shown["ok"])
            self.assertEqual(T.texts(self.mine), before, "shown, not written")
            self.assertFalse(server.api_teamcode_take(dict(ask, write=True, diff="other"))["ok"])
            self.assertTrue(server.api_teamcode_take(dict(ask, write=True, diff=shown["diff"]))["ok"])
            S.reload_project.assert_called_once()
            pid = json.loads(T.texts(self.mine)["swerve/modules/pidfproperties.json"])
            self.assertEqual((pid["drive"]["p"], pid["angle"]["d"]), (1, 0.0001))
            with open(os.path.join(pulled, "pulled.json"), "w", encoding="utf-8") as fh:
                json.dump(dict(meta, jar="/home/lvuser/Robot B.jar"), fh)
            r = server.api_teamcode()
            self.assertEqual(r["pulled_other"], "Robot B")
            self.assertFalse(any(x.get("pulled") for x in r["copies"]), "another robot's code is never compared")

    def test_files_changed_since_are_refused(self):
        mine, theirs = T.texts(self.mine), T.texts(self.theirs, "refs/heads/daily")
        with self.assertRaises(ValueError):
            T.patch(mine, theirs, ["swerve/swervedrive.json#[\"x\"]"])

    def test_a_ref_that_is_an_option_is_never_run(self):
        for ref in ("--output=x", "HEAD", "daily"):
            with self.assertRaises(ValueError):
                T.texts(self.theirs, ref)

    def test_the_server_reads_only_the_copies_it_listed(self):
        S = mock.Mock(project=mock.Mock(path=self.mine))
        S.project.name = "Robot A"
        with mock.patch.object(server, "S", S), mock.patch.object(server, "_laptop_projects", self.found), \
                mock.patch.object(server, "_TEAMCODE", {}), mock.patch("slothtune.netcheck.REPORTS", os.path.join(self.dir, "out")):
            self.assertFalse(server.api_teamcode_compare({"path": self.theirs, "ref": "refs/heads/daily"})["ok"], "not listed yet")
            c = server.api_teamcode()["copies"][0]
            ask = {"path": c["path"], "ref": c["branches"][0]["ref"]}
            got = server.api_teamcode_compare(ask)
            self.assertEqual((got["ok"], len(got["rows"]), got["only_mine"]), (True, 3, ["swerve/slothtune.json"]))
            self.assertFalse(server.api_teamcode_compare(dict(ask, ref="refs/heads/nope"))["ok"])
            self.assertFalse(server.api_teamcode_patch(dict(ask, ids=[]))["ok"])
            r = server.api_teamcode_patch(dict(ask, ids=[got["rows"][0]["id"]]))
            self.assertTrue(r["ok"] and os.path.isfile(r["path"]))


if __name__ == "__main__":
    unittest.main()
