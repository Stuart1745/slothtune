"""Stuart 12-10 ("there is a restart to update button but it doesnt do anything"): the header's orange
version chip restarts Sloth Tune on the newer files, and gets GitHub's main first when it is ahead (a
fast-forward of main only, never anyone's work)."""
import os
import socket
import unittest
from unittest import mock

from slothtune import buildinfo, server

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class TheChip(unittest.TestCase):
    def test_the_chip_is_a_button_that_opens_the_restart(self):
        self.assertIn('<button type="button" id="build"', read("index.html"))
        app = read("app.js")
        self.assertIn("el.onclick = act ? () => openRestart(b) : null;", app)
        self.assertIn('App.api("/api/restart", { pull })', app)

    def test_it_never_uses_disabled_which_would_hide_its_tip(self):
        self.assertNotIn("el.disabled = !act", read("app.js"))
        self.assertIn('"header.restart"', read("tips.js"))


class TheServer(unittest.TestCase):
    def test_it_restarts_with_the_same_arguments_and_no_second_tab(self):
        cmd = server.restart_command(["tools/slothtune", "gui", "--port", "1745"], "py.exe")
        self.assertEqual(cmd, ["py.exe", "tools/slothtune", "gui", "--port", "1745", "--no-browser"])
        cmd = server.restart_command(["tools/slothtune", "gui", "--no-browser"], "py.exe")
        self.assertEqual(cmd.count("--no-browser"), 1)

    def test_never_during_a_test(self):
        with mock.patch.object(server, "_test_under_way", return_value=True), \
                mock.patch.object(server.threading, "Timer") as timer:
            r = server.api_restart({})
        self.assertFalse(r["ok"])
        self.assertIn("test is running", r["error"])
        timer.assert_not_called()

    def test_a_pull_that_cannot_happen_does_not_restart(self):
        with mock.patch.object(server, "_test_under_way", return_value=False), \
                mock.patch.object(buildinfo, "pull_main", return_value="This checkout is on next, not main"), \
                mock.patch.object(server.threading, "Timer") as timer:
            r = server.api_restart({"pull": True})
        self.assertFalse(r["ok"])
        self.assertIn("not main", r["error"])
        timer.assert_not_called()

    def test_a_restart_is_scheduled_after_the_answer(self):
        with mock.patch.object(server, "_test_under_way", return_value=False), \
                mock.patch.object(server.threading, "Timer") as timer:
            r = server.api_restart({})
        self.assertTrue(r["ok"])
        timer.assert_called_once()
        self.assertIs(timer.call_args[0][1], server._restart)

    def test_the_new_one_waits_for_the_port(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        try:
            with mock.patch.object(server, "Server", side_effect=[OSError("busy"), OSError("busy"), "srv"]), \
                    mock.patch.object(server.time, "sleep"):
                self.assertEqual(server.bind(port, wait_s=5.0), "srv")
            with mock.patch.object(server, "Server", side_effect=OSError("busy")):
                with self.assertRaises(OSError):
                    server.bind(port, wait_s=0.0)
        finally:
            s.close()


class ThePull(unittest.TestCase):
    """Only main, only with no changed files, only a fast-forward."""

    def git(self, answers):
        def fake(*args, **_kw):
            return answers.get(args[0], "")
        return mock.patch.object(buildinfo, "_git", side_effect=fake)

    def test_another_branch_is_left_alone(self):
        with self.git({"rev-parse": "next"}):
            self.assertIn("on next, not main", buildinfo.pull_main())

    def test_changed_files_are_left_alone(self):
        with self.git({"rev-parse": "main", "status": " M tools/x.py"}):
            self.assertIn("changed files", buildinfo.pull_main())

    def test_offline_says_so(self):
        with self.git({"rev-parse": "main", "status": "", "fetch": None}):
            self.assertIn("Couldn't reach GitHub", buildinfo.pull_main())

    def test_a_checkout_ahead_of_main_is_not_merged(self):
        with self.git({"rev-parse": "main", "status": "", "fetch": "", "merge": None}):
            self.assertIn("can't simply move ahead", buildinfo.pull_main())

    def test_a_fast_forward_works(self):
        with self.git({"rev-parse": "main", "status": "", "fetch": "", "merge": ""}) as g:
            self.assertIsNone(buildinfo.pull_main())
        merge = [c for c in g.call_args_list if c[0][0] == "merge"][0]
        self.assertIn("--ff-only", merge[0])


if __name__ == "__main__":
    unittest.main()
