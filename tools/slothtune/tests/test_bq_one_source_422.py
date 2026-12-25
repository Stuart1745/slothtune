"""Decision 422: one build-quality source. Troubleshoot's Build quality used to read each match log
its own way (without REV's or the Driver Station's log beside it), and After the match read the same
file another way, so one match could say two things. Now a log is read once (postmatch.read_match,
kept) and both screens judge that read."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import buildquality as BQ, postmatch as PM, server
from slothtune.tests import test_framegaps_427 as T

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class OneRead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        T.ThroughTheReaders.setUpClass()          # a match log with REV's log beside it, in a folder
        cls.folder, cls.path = T.ThroughTheReaders.tmp, T.ThroughTheReaders.path
        cls.cache = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.cache, ignore_errors=True)
        shutil.rmtree(cls.folder, ignore_errors=True)

    def ask(self, query):
        real = PM.read_match
        self.read_paths = []

        def read(path, wiring_map=None, cache=None, ds_files=None):
            self.read_paths.append(path)
            return real(path, wiring_map, self.cache, [])

        with mock.patch.object(server, "_log_map", T.wmap), mock.patch.object(server, "_battery_entries", lambda: []), \
                mock.patch.object(server.runs, "list_runs", lambda *a, **k: []), mock.patch.object(PM, "read_match", read), \
                mock.patch.object(BQ, "read_folder", side_effect=AssertionError("the app reads through After the match")):
            return server.api_buildquality(query)

    def test_a_folders_logs_are_read_through_after_the_matchs_reader(self):
        rep = self.ask({"folder": self.folder})
        self.assertTrue(rep["ok"])
        self.assertEqual(self.read_paths, [self.path])
        self.assertEqual((rep["read"]["logs"], rep["read"]["source"], len(rep["read"]["labels"])), (1, "folder", 1))
        self.assertEqual(rep["unreadable"], [])

    def test_both_screens_say_the_same_about_the_same_log(self):
        rep = self.ask({"folder": self.folder})
        mine = {f["id"]: f for f in rep["findings"]}
        theirs = PM.report([self.path], T.wmap(), ds_sessions=[], cache=self.cache)
        from_bq = {x["kind"][3:]: x for x in theirs["issues"] if x["kind"].startswith("bq:")}
        self.assertIn("frame_link", from_bq)
        for fid, issue in from_bq.items():
            self.assertIn(fid, mine)
            self.assertEqual(issue["where"], [mine[fid]["where"]] if mine[fid].get("where") else [])
        # And the finding is judged from the kept read itself.
        kept = PM.read_match(self.path, T.wmap(), self.cache, [])["bq"]
        self.assertEqual([f["id"] for f in BQ.judge_logs([kept], T.wmap())],
                         [f["id"] for f in rep["findings"] if f["id"] in {g["id"] for g in BQ.judge_logs([kept], T.wmap())}])

    def test_without_a_folder_it_reads_the_logs_pulled_off_this_robot(self):
        with mock.patch.object(PM, "cache_dir", lambda robot: self.folder), \
                mock.patch.object(server.S, "project", mock.Mock(data={}), create=True):
            server.S.project.name = "A robot"
            rep = self.ask({})
        self.assertEqual(self.read_paths, [self.path])
        self.assertEqual(rep["read"]["source"], "robot")

    def test_no_project_and_no_folder_reads_no_logs_and_says_so(self):
        with mock.patch.object(server.S, "project", None, create=True):
            rep = self.ask({})
        self.assertEqual((self.read_paths, rep["read"]["logs"], rep["read"]["source"]), ([], 0, "robot"))

    def test_a_folder_that_is_not_one_is_said(self):
        rep = self.ask({"folder": os.path.join(self.folder, "nope")})
        self.assertFalse(rep["ok"])
        self.assertIn("Not a folder", rep["error"])


class OnThePage(unittest.TestCase):
    def test_the_view_says_where_its_logs_came_from(self):
        with open(os.path.join(HERE, "web", "trouble.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("The same reads as After the match", js)
        self.assertIn("No match logs pulled off this robot yet", js)

    def test_the_server_no_longer_reads_a_folder_its_own_way(self):
        with open(os.path.join(HERE, "server.py"), encoding="utf-8") as fh:
            self.assertNotIn("BQ.read_folder(", fh.read())


if __name__ == "__main__":
    unittest.main()
