"""Decision 296 (Stuart 12-10: "for calibrate I would like to be able to get and save mechanism and other
model constants to the robot file the same way we do with the PID constants"): a mechanism's measured
model is saved to slothtune.json (systems.<name>.model) after a preview, the robot loads it at startup
and hands it to the code (TunableSystem.model), says so, and publishes what it loaded; Calibrate's Model
constants compares the files, the robot and the last measuring run, with the robot's own constants."""
import os
import re
import unittest
from unittest import mock

from slothtune import contract as C, link, server, setup as SP

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")
JAVA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "common", "slothtune", "java", "frc", "lib", "slothtune")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


class WhatTheRobotLoaded(unittest.TestCase):
    def test_the_topic_is_the_same_on_both_sides(self):
        self.assertEqual(C.SYSTEMS_MODEL, C.SYSTEMS + "Model")
        self.assertIn('SYSTEMS_MODEL = SYSTEMS + "Model"', read(JAVA, "SlothTuneTopics.java"))

    def test_its_text_is_read_back(self):
        self.assertEqual(link.parse_model("kS=0.12;kG=0.45|2026-12-10"),
                         {"values": {"kS": 0.12, "kG": 0.45}, "measured": "2026-12-10"})
        self.assertIsNone(link.parse_model(""))
        self.assertIsNone(link.parse_model(None), "robot code from before decision 296 says nothing")
        self.assertEqual(link.parse_model("kS=x;kV=2|")["values"], {"kV": 2.0})

    def test_the_robot_hands_it_to_the_code_and_says_so(self):
        ts, st = read(JAVA, "TunableSystem.java"), read(JAVA, "SlothTune.java")
        self.assertIn("public double model(String key, double fallback)", ts)
        self.assertIn("s.model = config.systemModels.getOrDefault(name, Map.of());", st)
        self.assertIn('" from slothtune.json"', st[st.index("s.model = config.systemModels"):])
        self.assertIn("model.set(md);", read(JAVA, "SystemBoard.java"))


class Project:
    name = "Robot"

    def __init__(self, tune):
        self.tune = tune
        self.data = {"slothtune.json": tune}

    def mass(self):
        return 50.0, "slothtune.json"

    def moi(self):
        return 6.0, "slothtune.json"

    def wheel_d_in(self):
        return 2.95


class Link:
    def __init__(self, systems):
        self._systems = systems

    def is_connected(self):
        return True

    def systems(self):
        return self._systems


class TheCalibratePanel(unittest.TestCase):
    def setUp(self):
        server._MEASURED.clear()

    def tearDown(self):
        server._MEASURED.clear()

    def models(self, tune, robot=None, tuner=None):
        with mock.patch.object(server.S, "project", Project(tune)), \
                mock.patch.object(server.S, "link", Link(robot) if robot is not None else None), \
                mock.patch.object(server.S, "sys_autotune", tuner):
            return server.api_models()

    def test_files_robot_and_last_measured_side_by_side(self):
        saved = {"kS": 0.1, "kG": 0.4, "measured": "2026-12-09"}
        tuner = mock.Mock(report={"model_save": {"kS": 0.12, "kG": 0.45}})
        tuner.name = "Arm"
        r = self.models({"systems": {"Arm": {"min": 0, "model": saved}, "Shooter": {"maxVelocity": 600}}},
                        robot=[{"name": "Arm", "kind": "PIVOT", "model": {"values": {"kS": 0.1, "kG": 0.4}, "measured": "2026-12-09"}},
                               {"name": "Intake", "kind": "ROLLER", "model": None}], tuner=tuner)
        self.assertTrue(r["ok"] and r["connected"])
        by = {s["name"]: s for s in r["systems"]}
        self.assertEqual(by["Arm"]["saved"], saved)
        self.assertEqual(by["Arm"]["robot"]["values"], {"kS": 0.1, "kG": 0.4})
        self.assertEqual(by["Arm"]["measured"], {"kS": 0.12, "kG": 0.45})
        self.assertTrue(by["Intake"]["registered"])
        self.assertEqual((by["Shooter"]["saved"], by["Shooter"]["robot"], by["Shooter"]["measured"]), (None, None, None),
                         "a mechanism set up in Systems is listed before it is measured, as the Calibrate job counts it")
        self.assertEqual([s["name"] for s in r["systems"]], ["Arm", "Intake", "Shooter"])
        self.assertEqual(r["robot"], {"mass_kg": 50.0, "mass_from": "slothtune.json", "moi": 6.0, "moi_from": "slothtune.json",
                                      "wheel_in": 2.95})

    def test_the_last_measurement_outlives_the_tuner(self):
        tuner = mock.Mock(report={"model_save": {"kS": 0.2}})
        tuner.name = "Arm"
        self.models({}, tuner=tuner)
        r = self.models({})
        self.assertEqual(r["systems"][0]["measured"], {"kS": 0.2})
        self.assertFalse(r["connected"])

    def test_it_is_a_calibrate_job_in_the_tuning_stage(self):
        self.assertEqual(SP.CALIBRATE_STAGE["model"], "tuning")
        robot = mock.Mock(data={"slothtune.json": {"systems": {"Arm": {"model": {"kS": 0.1}}, "Shooter": {}}}})
        job = next(j for j in SP.calibrate({"project": robot, "prog": {}, "runs": []})["jobs"] if j["id"] == "model")
        self.assertEqual(job["go"], {"tab": "calibrate", "panel": "cal-model"})
        self.assertIn("Saved for Arm", job["detail"])
        self.assertIn("Not measured yet: Shooter", job["detail"])

    def test_the_page_saves_it_like_gains(self):
        cal, sysjs = read(WEB, "calibrate.js"), read(WEB, "systems.js")
        self.assertIn('id="cal-model"', cal)
        self.assertIn("sys.filter(s => !empty(s)).map(one)", cal, "mechanisms with nothing anywhere share one line, not an empty table each")
        self.assertRegex(cal, r'App\.previewAndSave\(\{ kind: "edit", file: "slothtune\.json", path: \["systems", s\.name, "model"\]')
        self.assertRegex(sysjs, r'App\.previewAndSave\(\{ kind: "edit", file: "slothtune\.json", path: \["systems", r\.system, "model"\]')
        self.assertIn('"model_save")} if r else None', read(os.path.dirname(HERE), "autotune.py"))

    def test_the_report_saves_the_codes_units_and_never_the_simulators(self):
        src = read(os.path.dirname(HERE), "systems.py")
        self.assertIn("model_save=None if sim else save", src)
        self.assertTrue(re.search(r"save = \{k: round\(float\(v\), 6\) for k, v in \(dict\(shown,", src))


if __name__ == "__main__":
    unittest.main()
