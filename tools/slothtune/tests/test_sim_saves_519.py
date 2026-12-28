"""Decision 519: what the simulator or the practice pod worked out never reaches the robot's files, or the
robot, without a person being told; wheel offsets from there never do."""
import argparse
import contextlib
import io
import os
import re
import unittest
from unittest import mock

from slothtune import cli, server

WEB = os.path.join(os.path.dirname(server.__file__), "web")


def link(env):
    lk = mock.Mock()
    lk.is_connected.return_value = env is not None
    lk.environment.return_value = {"active": env}
    lk.robot_info.return_value = {"name": "Examples"}
    lk.gains.return_value = {"Steer/kP": 0.02}
    return lk


def project():
    p = mock.Mock()
    p.name = "Examples"
    p.apply.return_value = "diff"
    p.preview.return_value = {}
    return p


class PageSaves(unittest.TestCase):
    def save(self, body, env, run=None):
        p = project()
        with mock.patch.object(server.S, "project", p), mock.patch.object(server.S, "link", link(env)), \
                mock.patch.object(server, "_edits_from", return_value=[]), mock.patch.object(server, "_case_before", return_value=[]), \
                mock.patch.object(server.runs, "load", return_value=run or {}):
            return server.api_save_preview(dict(body)), server.api_save_apply(dict(body)), p

    def test_gains_from_the_simulator_are_written_only_when_told_so(self):
        seen, done, p = self.save({"kind": "gains"}, "SIM")
        self.assertTrue(seen["ok"])
        self.assertIn("set in the simulator", seen["warn"])
        self.assertEqual((done["ok"], done["code"]), (False, "SIM_RUN"))
        p.apply.assert_not_called()
        _, done, p = self.save({"kind": "gains", "from_sim": True}, "SIM")
        self.assertTrue(done["ok"])
        p.apply.assert_called_once()

    def test_the_robots_gains_save_as_before(self):
        for env in ("BLOCKS", "FIELD", "UNSET", None):
            seen, done, _ = self.save({"kind": "gains"}, env)
            self.assertNotIn("warn", seen)
            self.assertTrue(done["ok"], env)

    def test_a_change_from_a_simulator_run_says_so_even_with_no_robot(self):
        seen, done, _ = self.save({"kind": "edit", "run": "x.json"}, None, {"env": "SIM"})
        self.assertIn("comes from a simulator run", seen["warn"])
        self.assertFalse(done["ok"])
        seen, done, _ = self.save({"kind": "edit", "run": "x.json"}, "BLOCKS", {"env": "BLOCKS"})
        self.assertNotIn("warn", seen)
        self.assertTrue(done["ok"])

    def test_offsets_from_the_simulator_or_the_practice_pod_are_refused(self):
        for run, said in (({"env": "SIM"}, "the simulator's"), ({"env": "BLOCKS", "practice": True}, "the practice pod's")):
            for r in self.save({"kind": "offsets", "file": "x.json", "from_sim": True}, "BLOCKS", run)[:2]:
                self.assertEqual((r["ok"], r["code"]), (False, "SIM_RUN"))
                self.assertIn(said, r["error"])
        self.assertTrue(self.save({"kind": "offsets", "file": "x.json"}, "BLOCKS", {"env": "BLOCKS"})[1]["ok"])

    def test_the_page_shows_the_warning_and_answers_it(self):
        with open(os.path.join(WEB, "app.js"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("p.warn ? { ...body, from_sim: true } : body", src)
        self.assertIn("Write them anyway", src)
        for name, start in (("tune.js", r"async function doAction\(a, why\) \{.*?applyEdits"),
                            ("systems.js", r"rep\.actions\[\+b.*?/api/systems/gains")):
            with open(os.path.join(WEB, name), encoding="utf-8") as fh:
                self.assertIn("App.simOntoRobot(", re.search(start, fh.read(), re.S).group(0), name)


class CommandLine(unittest.TestCase):
    def test_a_simulator_run_goes_only_onto_the_simulator(self):
        doc = {"_file": "x.json", "env": "SIM", "robot": {"name": "Examples"}, "saved": "20990101-000000"}
        with mock.patch.object(cli.runs, "load", return_value=doc):
            self.assertEqual(cli._from_run_problem("x", {"name": "Examples"}, True)[0], "SIM_RUN")
            self.assertIsNone(cli._from_run_problem("x", {"name": "Examples"}, True, sim=True))

    def saved(self, env, **kw):
        p, out = project(), cli.Out(True)
        p.preview.return_value = {"f.json": ("a\n", "b\n")}
        args = argparse.Namespace(**{"keys": None, "yes": True, "from_sim": False, "project": None, **kw})
        with mock.patch.object(cli, "open_link", return_value=link(env)), mock.patch.object(cli, "project_for_robot", return_value=p), \
                mock.patch.object(cli.yagslcfg, "edits_for_gains", return_value=[]), contextlib.redirect_stdout(io.StringIO()):
            cli.cmd_save(args, out)
        return p.apply.called

    def test_save_gains(self):
        self.assertTrue(self.saved("BLOCKS"))
        self.assertFalse(self.saved("SIM"))
        self.assertTrue(self.saved("SIM", from_sim=True))


if __name__ == "__main__":
    unittest.main()
