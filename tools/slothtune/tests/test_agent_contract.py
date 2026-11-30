"""The agent's loop does what its brief says (review item M19), and the app is fenced in (M20)."""

import glob
import http.client
import io
import json
import os
import re
import threading
import unittest
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer

from slothtune import advisor, cli, contract as C, server, yagslcfg as Y
from slothtune.robotrepo import ROBOTS, needs_robots

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
JAVA = os.path.join(REPO, "common", "slothtune", "java", "frc", "lib", "slothtune")


def robot_messages():
    """Every refusal and abort sentence the robot code can send, from its source."""
    out = []
    for path in glob.glob(os.path.join(JAVA, "*.java")):
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        for m in re.finditer(r'(?:Verdict\.abort|finish\(State\.ABORTED,)\s*\(?\s*(?:String\.format\()?\s*"([^"]+)"', src):
            out.append(m.group(1))
        if path.endswith(("SafetySupervisor.java", "Procedure.java")) or "Procedure" in path:
            for m in re.finditer(r'return\s+"([A-Z][^"]{12,})"', src):
                if not m.group(1).startswith("Pressed now"):
                    out.append(m.group(1))
    return out


class StopCodeTest(unittest.TestCase):
    def test_every_robot_sentence_has_a_code(self):
        msgs = robot_messages()
        self.assertGreater(len(msgs), 25)
        unknown = [m for m in msgs if C.stop_code(m) == "OTHER"]
        self.assertEqual(unknown, [], "add a STOP_CODES entry for these")

    def test_the_specific_code_wins(self):
        self.assertEqual(C.stop_code("Impact: 14.2 m/s^2. Check the robot and what it hit."), "IMPACT")
        self.assertEqual(C.stop_code("Gave up after a minute waiting: Deadman released."), "DEADMAN")
        self.assertEqual(C.stop_code("Battery sagged to 6.9 V. Brownout risk."), "BATTERY")
        self.assertEqual(C.stop_code(""), "OTHER")


class BriefTest(unittest.TestCase):
    with open(os.path.join(REPO, "docs", "AGENT_TUNING.md"), encoding="utf-8") as fh:
        BRIEF = fh.read()

    def test_the_brief_explains_every_code(self):
        for _, code in C.STOP_CODES:
            self.assertIn(f"`{code}`", self.BRIEF, code)
        self.assertIn("`OTHER`", self.BRIEF)

    def test_the_brief_lists_every_test(self):
        tests = self.BRIEF.split("Tests for `run`:")[1].split("\n\n")[0]
        for t in C.TESTS:
            self.assertIn(f"`{t}`", tests, t)

    def test_the_brief_names_every_action(self):
        for t in ("gains", "run", "config", "save", "troubleshoot", "stop"):
            self.assertIn(f'{{"type": "{t}"', self.BRIEF, t)


class BriefPartsTest(unittest.TestCase):
    """Decision 172: `brief` prints the rules every time and the two reference parts on request."""

    def brief(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["brief", "--json", *args])
        return rc, json.loads(buf.getvalue())

    def test_every_part_but_the_reference_ones_prints_by_default(self):
        _, d = self.brief()
        for head in d["sections"]:
            if head in cli.BRIEF_ON_DEMAND:
                self.assertNotIn("## " + head, d["brief"], head)
                self.assertIn("brief --section " + head.split()[-1].lower(), d["brief"], "says how to get it")
            else:
                self.assertIn("## " + head, d["brief"], head)
        self.assertLess(len(d["brief"]), len(BriefTest.BRIEF) / 2, "the default read is the short one")

    def test_the_reference_parts_are_real_headings(self):
        _, d = self.brief()
        for head in cli.BRIEF_ON_DEMAND:
            self.assertIn(head, d["sections"], "a renamed heading would quietly fall back into the default read")

    def test_a_section_by_its_word(self):
        _, d = self.brief("--section", "commands")
        self.assertTrue(d["brief"].startswith("## The commands"))
        self.assertIn("Tests for `run`:", d["brief"])
        self.assertNotIn("## The hard rules", d["brief"])
        _, d = self.brief("--section", "stopped")
        self.assertTrue(d["brief"].startswith("## Why a test was refused or stopped"))

    def test_all_is_every_word_of_the_brief(self):
        _, d = self.brief("--all")
        squash = lambda s: re.sub(r"\s+", " ", s).strip()
        self.assertEqual(squash(d["brief"]), squash(BriefTest.BRIEF))

    def test_an_unknown_section_names_the_parts(self):
        rc, d = self.brief("--section", "nonsense")
        self.assertEqual(rc, 1)
        self.assertEqual(d["brief"], "")
        self.assertIn("The hard rules", d["sections"])


class ActionsTest(unittest.TestCase):
    def rep(self, action):
        return {"findings": [{"level": "warn", "title": "t", "why": "w.", "action": action}], "next": None}

    def test_a_gain_step_is_never_more_than_double(self):
        r = advisor._concrete(self.rep({"type": "gains", "values": {"Steer/kD": 0.36}}), {"Steer/kD": 0.001}, {})
        a = r["findings"][0]["action"]
        self.assertEqual(a["values"]["Steer/kD"], 0.002)
        self.assertTrue(a["clamped"])
        self.assertIn("held to 2×", r["findings"][0]["why"])

    def test_a_gain_at_zero_takes_its_first_value(self):
        r = advisor._concrete(self.rep({"type": "gains", "values": {"Steer/kD": 0.2}}), {"Steer/kD": 0.0}, {})
        self.assertEqual(r["findings"][0]["action"]["values"]["Steer/kD"], 0.2)

    def test_a_file_change_carries_the_real_value(self):
        r = advisor._concrete(self.rep({"type": "config", "file": "swervedrive.json", "path": ["invertedIMU"], "value": "toggle"}),
                              {}, {"inverted_imu": False})
        self.assertIs(r["findings"][0]["action"]["value"], True)
        r = advisor._concrete(self.rep({"type": "config", "file": "modules/physicalproperties.json",
                                        "path": ["conversionFactors", "drive", "diameter"], "value": "x0.9800"}),
                              {}, {"wheel_d_in": 3.0})
        self.assertEqual(r["findings"][0]["action"]["value"], 2.94)

    def test_a_save_names_what_save_gains_takes(self):
        r = advisor._concrete(self.rep({"type": "save", "what": "steer_pid"}), {}, {})
        self.assertEqual(r["findings"][0]["action"]["keys"], ["Steer"])

    def test_rehearse_output_says_it_is_the_practice_pod(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["rehearse", "steer", "--rounds", "1", "--json"])
        doc = json.loads(buf.getvalue())
        self.assertIs(doc["practice"], True)
        self.assertIn("not your robot", doc["note"])

    def test_runs_lists_robot_runs_and_scores_only_finished_ones(self):
        import tempfile
        from unittest import mock
        from slothtune import runs
        with tempfile.TemporaryDirectory() as d:
            docs = {
                "20261013-010000_peashooter_steer_step_all.json":
                    {"test": "steer_step", "env": "BLOCKS", "outcome": "DONE", "robot": {"name": "Peashooter"},
                     "report": {"score": 80, "cost": 1.5}},
                "20261013-010100_peashooter_drive_step_all.json":
                    {"test": "drive_step", "env": "FIELD", "outcome": "ABORTED", "robot": {"name": "Peashooter"},
                     "report": {"score": 60, "cost": 2.0}},
                "20261013-010200_practice-pod_steer_step_all.json":
                    {"test": "steer_step", "env": "FIELD", "outcome": "DONE", "practice": True,
                     "report": {"score": 100, "cost": 0.1}},
                "20261013-010300_sim_steer_step_all.json":
                    {"test": "steer_step", "env": "SIM", "outcome": "DONE", "report": {"score": 100}},
            }
            for name, doc in docs.items():
                with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                    json.dump(doc, fh)
            with mock.patch.object(runs, "RUNS", d):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    cli.main(["runs", "--json"])
                rows = json.loads(buf.getvalue())["runs"]
                self.assertEqual([r["test"] for r in rows], ["drive_step", "steer_step"], "robot runs, newest first")
                self.assertIsNone(rows[0]["score"], "a stopped run has no score")
                self.assertEqual(rows[1]["score"], 80)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    cli.main(["runs", "--show", "all", "--test", "steer_step", "--json"])
                kinds = [r["kind"] for r in json.loads(buf.getvalue())["runs"]]
                self.assertEqual(kinds, ["sim", "practice", "robot"])

    def test_a_gain_change_carries_its_reason(self):
        from unittest import mock

        class FakeLink:
            def __init__(self):
                self.calls = []

            def gains(self):
                return {"Steer/kP": 0.01}

            def set_gains(self, values, timeout=3.0, reason=""):
                self.calls.append((values, reason))
                return "Applied Steer/kP.", {"Steer/kP": values["Steer/kP"]}

            def close(self):
                pass

        lk = FakeLink()
        with mock.patch.object(cli, "open_link", return_value=lk), redirect_stdout(io.StringIO()):
            cli.main(["gains", "set", "Steer/kP=0.015", "--why", "Steering overshoots 18%", "--json"])
            cli.main(["gains", "set", "Steer/kP=0.012", "--json"])
        self.assertEqual(lk.calls[0], ({"Steer/kP": 0.015}, "Steering overshoots 18%"))
        self.assertEqual(lk.calls[1][1], "from the command line, no reason given")
        with mock.patch.object(server.S, "link", lk):
            server.api_gains({"values": {"Steer/kP": 0.011}, "reason": "Tune tab, advice: overshoot"})
        self.assertEqual(lk.calls[2][1], "Tune tab, advice: overshoot")

    def test_json_output_is_strict(self):
        out = cli.Out(True)
        out.put(x=float("nan"), y=[float("inf")])
        buf = io.StringIO()
        with redirect_stdout(buf):
            out.done()
        self.assertEqual(json.loads(buf.getvalue()), {"ok": True, "x": None, "y": [None]})


class SavesTest(unittest.TestCase):
    @needs_robots
    def test_a_save_only_writes_the_robots_config_files(self):
        p = Y.Project(os.path.join(ROBOTS, "Peashooter"))
        for ok in ("swervedrive.json", "modules/frontleft.json", "modules/physicalproperties.json", "slothtune.json"):
            self.assertTrue(p.writable(ok), ok)
        for bad in ("../src/main/java/frc/robot/Robot.java", "../../build.gradle.json", "/etc/x.json",
                    "C:/Windows/x.json", "modules/../../x.json", "Robot.java", "new.json"):
            self.assertFalse(p.writable(bad), bad)
        with self.assertRaises(ValueError):
            p.preview([("../src/main/java/frc/robot/Robot.java", ("x",), 1)])


class ServerFenceTest(unittest.TestCase):
    def setUp(self):
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def req(self, method, path, headers=None, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json"}
        h.update(headers or {})
        c.request(method, path, body=json.dumps(body or {}) if method == "POST" else None, headers=h)
        r = c.getresponse()
        return r.status, r.read()

    def test_the_page_carries_the_token(self):
        status, page = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(f'name="slothtune-token" content="{server.TOKEN}"'.encode(), page)

    def test_a_change_without_the_token_is_refused(self):
        status, _ = self.req("POST", "/api/deadman", body={"held": True})
        self.assertEqual(status, 403)
        status, _ = self.req("POST", "/api/deadman", {"X-SlothTune-Token": "guess"}, {"held": True})
        self.assertEqual(status, 403)

    def test_another_host_name_is_refused(self):
        status, _ = self.req("GET", "/api/state", {"Host": f"evil.example:{self.port}"})
        self.assertEqual(status, 403)
        status, _ = self.req("POST", "/api/abort", {"Host": f"evil.example:{self.port}", "X-SlothTune-Token": server.TOKEN})
        self.assertEqual(status, 403)

    def test_the_tools_own_page_gets_through(self):
        status, body = self.req("POST", "/api/abort", {"X-SlothTune-Token": server.TOKEN})
        self.assertEqual(status, 200, body)


if __name__ == "__main__":
    unittest.main()
