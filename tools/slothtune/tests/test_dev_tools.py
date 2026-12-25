"""The developer scripts in tools/dev (decision 169): the parts that decide something."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

DEV = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "dev")
sys.path.insert(0, DEV)

import api  # noqa: E402
import ci  # noqa: E402
import devlib  # noqa: E402
import edit  # noqa: E402
import gate  # noqa: E402
import status  # noqa: E402
import sync_team  # noqa: E402
import worktree  # noqa: E402


class DecisionNumbersTest(unittest.TestCase):
    def test_the_highest_named(self):
        self.assertEqual(devlib.highest_decision(["Decisions 170-172: parallel tests", "decision 165 fix"]), 172)
        self.assertEqual(devlib.highest_decision(["Decisions 156 and 158"]), 158)
        self.assertEqual(devlib.highest_decision(["Merge ux-touch into next (decision 168)"]), 168)
        self.assertEqual(devlib.highest_decision(["no numbers here", ""]), 0)


class GateTest(unittest.TestCase):
    def test_secrets_are_found_without_printing_them(self):
        token = "gh" + "p_" + "A1b2C3d4" * 4
        lines = [("a.py:3", f'T = "{token}"'), ("b.py:9", 'password = "' + "hunter2hunter2" + '"'),
                 ("c.pem:1", "-----BEGIN RSA " + "PRIVATE KEY-----")]
        found = gate.scan_secrets(lines)
        self.assertEqual([w for w, _ in found], ["a.py:3", "b.py:9", "c.pem:1"])
        self.assertNotIn(token, repr(found))

    def test_reading_a_secret_at_run_time_is_fine(self):
        lines = [("a.py:1", 'password = os.environ["ROBOT_PW"]'), ("b.md:2", 'api_key = "<your key here>"'),
                 ("c.py:3", 'token = "example-token-value"'), ("d.py:4", "tok = page_token(base)")]
        self.assertEqual(gate.scan_secrets(lines), [])

    def test_non_ascii_only_matters_inside_java_literals(self):
        src = ('/** health — a comment */\n'
               'String a = "ok";\n'
               'String b = "next · 3";\n'
               '// ° in a line comment\n'
               "char c = '°';\n"
               'String d = "escaped \\" quote — still inside";\n')
        self.assertEqual(gate.non_ascii_literal_lines(src), [3, 5, 6])

    def test_build_outputs(self):
        paths = ["tools/dev/__pycache__/gate.cpython-312.pyc", "Peashooter/build/libs/x.jar", "a/B.class",
                 "Black team/.gradle/8.11/x.lock", "tools/dev/gate.py", "docs/build-notes.md",
                 "Peashooter/src/main/java/frc/robot/Robot.java"]
        self.assertEqual(gate.build_outputs(paths), paths[:4])

    def test_conflict_markers(self):
        lines = [("x.java:1", "<<<<<<< ours"), ("x.java:2", "int a;"), ("x.java:5", ">>>>>>> team 651749e"),
                 ("README.md:3", "=======")]
        self.assertEqual(gate.conflict_markers(lines), ["x.java:1", "x.java:5"])


class CiTest(unittest.TestCase):
    def test_no_jobs_is_githubs_outage(self):
        lines, ok = ci.summarize({"jobs": [], "conclusion": "failure"})
        self.assertFalse(ok)
        self.assertIn("GitHub's own outage", lines[0][1])

    def test_one_line_per_job(self):
        view = {"jobs": [{"name": "Sloth Tune (Python)", "conclusion": "success"},
                         {"name": "Robot build (Peashooter)", "conclusion": "failure"}]}
        lines, ok = ci.summarize(view)
        self.assertFalse(ok)
        self.assertEqual([lv for lv, _ in lines], ["ok", "fail"])
        self.assertTrue(ci.summarize({"jobs": [{"name": "a", "conclusion": "success"}]})[1])

    def test_a_skipped_release_is_a_failure(self):
        sha = "86f05cf0"
        row = {"databaseId": 7, "headSha": sha, "event": "workflow_run", "status": "completed", "conclusion": "skipped"}
        level, text, finished = ci.release_line([row], sha)
        self.assertEqual((level, finished), ("fail", True))
        self.assertIn("CI on main did not pass", text)
        self.assertEqual(ci.release_line([dict(row, conclusion="success")], sha, "v1.70")[:2],
                         ("ok", "Release: published v1.70, run 7"))
        self.assertEqual(ci.release_line([dict(row, conclusion="failure")], sha)[0], "fail")

    def test_a_release_still_going_or_for_another_commit_is_not_finished(self):
        sha = "86f05cf0"
        going = {"databaseId": 8, "headSha": sha, "event": "workflow_run", "status": "in_progress", "conclusion": None}
        self.assertEqual(ci.release_line([going], sha), ("info", "Release: in_progress, run 8", False))
        other = dict(going, headSha="4d016c90", status="completed", conclusion="success")
        self.assertEqual(ci.release_line([other], sha), ("info", "Release: not started yet", False))
        by_hand = dict(going, event="workflow_dispatch", status="completed", conclusion="success")
        self.assertFalse(ci.release_line([by_hand], sha)[2], "a release started by hand is not this push's")
        self.assertEqual(ci.release_line([], sha)[2], False)

    def test_the_two_passes_run_side_by_side_with_room_to_spare(self):
        path = os.path.join(os.path.dirname(os.path.dirname(DEV)), ".github", "workflows", "ci.yml")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        job = text[text.index("\n  python:\n"):text.index("\n  robots:\n")]
        self.assertIn("matrix:", job)
        self.assertIn("if: ${{ matrix.robots }}", job)
        self.assertIn("if: ${{ !matrix.robots }}", job)
        self.assertIn("fail-fast: false", job, "one pass failing must not hide the other's result")
        self.assertGreaterEqual(int(job.split("timeout-minutes:")[1].split()[0]), 20)


class StatusTest(unittest.TestCase):
    def test_a_release_behind_main_is_named(self):
        self.assertEqual(status.behind_text("v1.70", "86f05cf00a9b", 0), ("ok", "Release v1.70 is main (86f05cf)"))
        level, text = status.behind_text("v1.69", "ea4e34a4d215", 3)
        self.assertEqual(level, "warn")
        self.assertIn("3 commits behind main", text)
        self.assertIn("ci.py --pushed", text)
        self.assertIn("1 commit behind", status.behind_text("v1.69", "ea4e34a4d215", 1)[1])
        self.assertEqual(status.behind_text("v1.69", "ea4e34a4d215", None)[0], "warn")


class EditTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="slothtune-edit-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.crlf = os.path.join(self.dir, "a.md")
        with open(self.crlf, "wb") as fh:
            fh.write(b"one\r\ntools\\robot_day.ps1\r\nthree\r\n")

    def test_crlf_is_kept_and_backslashes_survive(self):
        spec = [{"file": self.crlf, "old": "three\n", "new": "three\nfour \\r stays\n"}]
        path = os.path.join(self.dir, "spec.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(spec, fh)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(edit.main([path]), 0)
        with open(self.crlf, "rb") as fh:
            self.assertEqual(fh.read(), b"one\r\ntools\\robot_day.ps1\r\nthree\r\nfour \\r stays\r\n")

    def test_a_spec_that_half_matches_writes_nothing(self):
        other = os.path.join(self.dir, "b.txt")
        with open(other, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("alpha\n")
        spec = [{"file": other, "old": "alpha", "new": "beta"}, {"file": self.crlf, "old": "missing", "new": "x"}]
        with self.assertRaises(ValueError):
            edit.plan(spec)
        path = os.path.join(self.dir, "spec.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(spec, fh)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(edit.main([path]), 1)
        with open(other, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "alpha\n")

    def test_count_must_match(self):
        with self.assertRaises(ValueError):
            edit.plan([{"file": self.crlf, "old": "o", "new": "0"}])   # one, tools (2), robot (2)
        self.assertTrue(edit.plan([{"file": self.crlf, "old": "o", "new": "0", "count": 5}]))


class SyncTest(unittest.TestCase):
    def test_three_way_choices(self):
        b, o, t = b"base", b"ours", b"theirs"
        self.assertEqual(sync_team.decide(b, b, b), "same")
        self.assertEqual(sync_team.decide(b, t, t), "same")
        self.assertEqual(sync_team.decide(b, b, t), "theirs")
        self.assertEqual(sync_team.decide(b, o, b), "ours")
        self.assertEqual(sync_team.decide(b, o, t), "merge")
        self.assertEqual(sync_team.decide(None, None, t), "theirs", "the team added a file")
        self.assertEqual(sync_team.decide(b, b, None), "theirs", "the team deleted a file we never touched")
        self.assertEqual(sync_team.decide(b, o, None), "conflict", "the team deleted a file we changed")
        self.assertEqual(sync_team.decide(None, o, t), "conflict", "both added it, differently")

    def test_a_clean_merge_and_a_conflict(self):
        base = b"a\nb\nc\nd\ne\n"
        merged, rc = sync_team.merge3(b"A\nb\nc\nd\ne\n", base, b"a\nb\nc\nd\nE\n", ("o", "b", "t"))
        self.assertEqual((merged, rc), (b"A\nb\nc\nd\nE\n", 0))
        merged, rc = sync_team.merge3(b"X\nb\n", b"a\nb\n", b"Y\nb\n", ("ours", "base", "team"))
        self.assertGreater(rc, 0)
        self.assertIn(b"<<<<<<< ours", merged)

    def test_the_record_names_the_team_repo_relative(self):
        with open(os.path.join(DEV, "team_sync.json"), encoding="utf-8") as fh:
            cfg = json.load(fh)
        self.assertFalse(os.path.isabs(cfg["team_repo"]), "no one's home folder in the repo")
        self.assertEqual(len(cfg["base"]), 40)
        self.assertEqual(cfg["dirs"], ["Black team", "Peashooter"])


class WorktreeTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(os.path.basename(worktree.folder("dev")), "st-dev")
        self.assertEqual(os.path.basename(worktree.folder("st-dev")), "st-dev")

    def test_only_empty_folders_are_removed(self):
        d = tempfile.mkdtemp(prefix="slothtune-wt-")
        os.makedirs(os.path.join(d, "tools", "deep"))
        self.assertTrue(worktree.remove_empty(d))
        d = tempfile.mkdtemp(prefix="slothtune-wt-")
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "keep.txt"), "w") as fh:
            fh.write("x")
        self.assertFalse(worktree.remove_empty(d))
        self.assertTrue(os.path.exists(os.path.join(d, "keep.txt")))


class ApiTest(unittest.TestCase):
    def test_pick(self):
        state = {"test": {"state": "RUNNING", "steps": [{"n": 1}, {"n": 2}]}, "connected": True}
        self.assertEqual(api.pick(state, "test.state"), "RUNNING")
        self.assertEqual(api.pick(state, "test.steps.1.n"), 2)
        self.assertIsNone(api.pick(state, "nope.deeper"))

    def test_the_token_comes_from_the_page_and_only_goes_back_to_it(self):
        self.assertEqual(api.TOKEN.search('<meta name="slothtune-token" content="abc123">').group(1), "abc123")
        with open(api.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('base = f"http://127.0.0.1:{a.port}"', src)
        self.assertNotIn("print(token", src)


if __name__ == "__main__":
    unittest.main()
