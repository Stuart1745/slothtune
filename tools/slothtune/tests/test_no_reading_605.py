"""Decision 605: a check that read nothing says so. It isn't a pass, and no voltage isn't a flat battery."""
import json
import os
import shutil
import subprocess
import unittest
from unittest import mock

from slothtune import controllers, session as S, teamcode
from slothtune.tests.test_session import FakeCtx, FakeLink

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
NODE = shutil.which("node")


def page(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class Session(unittest.TestCase):
    def test_no_voltage_is_not_a_flat_battery(self):
        for v in (None, float("nan"), 0.0):
            r = S.c_battery(FakeCtx(link=FakeLink(live={"bus": v, "mode": "DISABLED"})))
            self.assertEqual(r["verdict"], "warn", v)
            self.assertIn("isn't sending", r["summary"])

    def test_the_link_step_survives_no_voltage(self):
        status = {"ok": True, "robot": {"name": "Black team", "address": "10.17.45.2", "startup_report": []},
                  "live": {"mode": "DISABLED", "bus": None}}
        self.assertIn("battery not read", S.c_link(FakeCtx({"status": status}))["summary"])

    def test_no_controllers_is_not_all_of_them(self):
        self.assertEqual(S.c_controllers(FakeCtx(link=FakeLink(motors=[])))["verdict"], "fail")

    def test_files_that_were_not_read_are_not_clean(self):
        self.assertEqual(S.c_config(FakeCtx({"lint": {"projects": {}}, "design": {}}))["verdict"], "error")
        self.assertEqual(S.c_pathplanner(FakeCtx({"ppcheck": {"pathplanner": {}}}))["verdict"], "error")
        self.assertEqual(S.c_versions(FakeCtx({"versions": {"checks": []}}))["verdict"], "warn")
        self.assertEqual(S.c_network(FakeCtx({"netcheck": {"checks": []}}))["verdict"], "warn")

    def test_offsets_need_an_encoder(self):
        ctx = FakeCtx({"offsets": {"ok": True, "offsets": {}}})
        with mock.patch.object(S, "_run", return_value={"outcome": "DONE", "run_file": "r.json"}), \
                mock.patch.object(FakeCtx, "countdown", lambda *a: None, create=True):
            self.assertEqual(S.c_offsets(ctx)["verdict"], "fail")


class Joystick(unittest.TestCase):
    def test_no_readings(self):
        for step in (controllers.triggers, controllers.buttons):
            self.assertIn("No joystick readings", step([])["findings"][0]["title"])

    def test_a_joystick_without_them(self):
        rows = [[t * 20, 0, 0, 0, 0] for t in range(50)]
        self.assertIn("reports no triggers", controllers.triggers(rows)["findings"][0]["title"])
        self.assertIn("reports no buttons", controllers.buttons(rows)["findings"][0]["title"])

    def test_a_gamepad_that_works_has_nothing_to_say(self):
        rows = [[t * 20, 0, 0, 0, 0] + [1.0 if (t // 10) % 2 else 0.0] * 17 for t in range(100)]
        self.assertEqual((controllers.triggers(rows)["findings"], controllers.buttons(rows)["findings"]), ([], []))


class Pages(unittest.TestCase):
    def test_compare_counts_what_both_have(self):
        one = {"swerve/a.json": json.dumps({"x": 1})}
        self.assertEqual(teamcode.compare(one, one)["both"], 1)
        self.assertEqual(teamcode.compare(one, {"swerve/b.json": "{}"})["both"], 0)
        self.assertEqual(teamcode.compare({"swerve/a.json": "{"}, one)["both"], 0)
        self.assertIn("x.both ?", page("utilities.js"))

    @unittest.skipUnless(NODE, "needs node")
    def test_the_top_bar_is_not_red_without_a_reading(self):
        app = page("app.js")
        chip = app[app.index("function busChip("):app.index("// ---", app.index("function busChip("))]
        js = ("const fmt = (v, d) => v == null ? '–' : v.toFixed(d);" + chip +
              "console.log(JSON.stringify([null, 0, 12.9, 12.1].map(bus => busChip({ mode: 'DISABLED', bus })[1])))")
        out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(json.loads(out.stdout), ["", "", "good", "bad"], out.stderr)

    def test_match_checks_wait_for_a_reading(self):
        m = page("match.js")
        self.assertIn("no voltage from the robot yet", m)
        self.assertIn("rows.some(m => m.stage)", m)


if __name__ == "__main__":
    unittest.main()
