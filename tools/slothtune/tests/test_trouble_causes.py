"""Troubleshoot's Which cause? view (diagnose.CAUSES, TRIAGE, ORDER), adapted for YAGSL on REV
hardware: every row points at a real cause, problem and session step, it stays REV (no CTRE parts),
and the module-location units lint catches meters typed where YAGSL wants inches."""

import json
import os
import re
import shutil
import tempfile
import unittest

from slothtune import diagnose as D, server, session, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

CTRE = re.compile(r"\b(Kraken|Talon|TalonFX|CANcoder|CANCoder|Pigeon|Tuner X|Phoenix)\b")


class CausesTest(unittest.TestCase):
    def test_every_row_points_at_something_real(self):
        causes = {c[0] for c in D.CAUSES}
        self.assertEqual(causes, {"ids", "location", "inversion", "calibration"})
        for looks, cs, sid in D.TRIAGE:
            self.assertTrue(cs and set(cs) <= causes, looks)
            self.assertIn(sid, D.BY_ID, looks)
        for step, passes, sid in D.ORDER:
            self.assertIn(step, session.BY_ID, step)
            self.assertIn(sid, D.BY_ID, step)

    def test_hand_test_checks(self):
        found = {(s["id"], c["handtest"]) for s in D.SYMPTOMS for c in s["checks"] if c.get("handtest")}
        for _, kind in found:
            self.assertIn(kind, D.HANDTESTS)
        self.assertIn(("drives_sideways", "wheel"), found)
        self.assertIn(("drives_sideways", "steer"), found)
        self.assertIn(("pod_wrong_direction", "straight"), found)

    def test_the_order_is_the_sessions_own_order(self):
        steps = [s.id for s in session.STEPS]
        idx = [steps.index(st) for st, _, _ in D.ORDER]
        self.assertEqual(idx, sorted(idx), "Which cause? must ask in the order the session does")

    def test_rev_hardware_only(self):
        # Sloth Tune's robots are SPARKs and REV encoders: nothing here sends anyone to CTRE parts.
        new = [s for s in D.SYMPTOMS if s["id"] in ("drives_sideways", "sim_ok_robot_wrong", "wrong_after_restart")]
        text = json.dumps([D.CAUSES, D.TRIAGE, D.ORDER, new])
        self.assertIsNone(CTRE.search(text), CTRE.search(text) and CTRE.search(text).group(0))
        self.assertIn("SPARK", text)

    def test_the_page_gets_them(self):
        r = server.api_symptoms(None)
        self.assertEqual(len(r["causes"]), 4)
        self.assertEqual(len(r["triage"]), len(D.TRIAGE))
        first = r["order"][0]
        self.assertEqual((first["step"], first["title"]), ("controllers", session.BY_ID["controllers"].title))


class WhatTheFilesShowTest(unittest.TestCase):
    """Which cause?'s strip (decision 115): each cause from the lint, and the robot's CAN IDs."""

    def test_every_cause_has_its_checks_and_they_exist(self):
        self.assertEqual(set(D.CAUSE_LINT), {c[0] for c in D.CAUSES})
        with open(os.path.join(os.path.dirname(yagslcfg.__file__), "yagslcfg.py"), encoding="utf-8") as fh:
            src = fh.read()
        for ids in D.CAUSE_LINT.values():
            for i in ids:
                self.assertIn(f'"{i}"', src, i)

    def test_an_error_is_bad_a_warning_warns_none_is_ok(self):
        lint = [{"id": "location_units", "level": "error", "title": "Module locations look like meters"},
                {"id": "drive_inversion_mixed", "level": "warn", "title": "Drive inversion differs on frontright"}]
        st = {c["id"]: c for c in D.cause_states(lint)}
        self.assertEqual((st["location"]["state"], st["inversion"]["state"], st["ids"]["state"]), ("bad", "warn", "ok"))
        self.assertEqual(st["location"]["found"], ["Module locations look like meters"])

    @needs_robots
    def test_black_team_shows_its_inversion_and_offsets(self):
        st = {c["id"]: c["state"] for c in D.cause_states(yagslcfg.lint(yagslcfg.Project(os.path.join(ROBOTS, "Black team"))))}
        self.assertEqual(st["inversion"], "warn", "frontright's drive is inverted")
        self.assertEqual(st["calibration"], "warn", "frontright and backleft share an offset")

    def test_the_robot_runs_these_files(self):
        files = {"frontleft": {"drive": 7, "angle": 8}, "frontright": {"drive": 9, "angle": 10}}
        same = [{"name": "frontleft drive", "can_id": 7}, {"name": "frontleft steer", "can_id": 8},
                {"name": "frontright drive", "can_id": 9}, {"name": "frontright steer", "can_id": 10}]
        self.assertEqual(D.deployed_state(files, same)["state"], "ok")
        swapped = [dict(m) for m in same]
        swapped[0]["can_id"], swapped[2]["can_id"] = 9, 7
        d = D.deployed_state(files, swapped)
        self.assertEqual(d["state"], "bad")
        self.assertIn("frontleft drive: the robot runs CAN ID 9, the file says 7", d["found"])
        self.assertEqual(D.deployed_state(files, None)["state"], "idle")
        self.assertEqual(D.deployed_state(files, [{"name": "Intake", "can_id": 20}])["state"], "idle")

    def test_the_page_gets_them(self):
        r = server.api_causes(None)
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["causes"]), 4)
        self.assertIn(r["deployed"]["state"], ("idle", "ok", "bad"))


class LocationUnitsTest(unittest.TestCase):
    def ids(self, p):
        return {f["id"] for f in yagslcfg.lint(p)}

    @needs_robots
    def test_meters_typed_where_yagsl_wants_inches(self):
        # Peashooter's own files, with each location typed in meters (12 in -> 0.3048).
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        deploy = os.path.join(tmp, "src", "main", "deploy")
        shutil.copytree(os.path.join(ROBOTS, "Peashooter", "src", "main", "deploy"), deploy)
        mods = os.path.join(deploy, "swerve", "modules")
        for f in os.listdir(mods):
            with open(os.path.join(mods, f), encoding="utf-8") as fh:
                m = json.load(fh)
            if "location" not in m:
                continue  # physicalproperties.json and pidfproperties.json sit beside the modules
            m["location"] = {k: round(v * 0.0254, 4) for k, v in m["location"].items()}
            with open(os.path.join(mods, f), "w", encoding="utf-8") as fh:
                json.dump(m, fh)
        self.assertIn("location_units", self.ids(yagslcfg.Project(tmp)))

    @needs_robots
    def test_the_robots_are_in_inches(self):
        for name in ("Black team", "Peashooter"):
            self.assertNotIn("location_units", self.ids(yagslcfg.Project(os.path.join(ROBOTS, name))), name)


if __name__ == "__main__":
    unittest.main()
