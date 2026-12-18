"""Decision 341: the brownout guard's laptop side: its defaults match the robot library's, its setting as
the robot reads it, what the robot says on NetworkTables, and its trims in After the match."""

import os
import re
import types
import unittest

from slothtune import contract as C, link, logsummary as L, server

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
JAVA = os.path.join(REPO, "common", "slothtune", "java", "frc", "lib", "slothtune", "BrownoutGuard.java")


class DefaultsTest(unittest.TestCase):
    def test_the_laptop_knows_the_robot_libraries_defaults(self):
        with open(JAVA, encoding="utf-8") as fh:
            src = fh.read()
        settings = src[src.index("class Settings"):src.index("public String describe()")]
        found = dict(re.findall(r"public (?:boolean|double|int) (\w+) = ([\w.]+);", settings))
        for key in ("enabled", "floorV", "startV", "hysteresisV", "restoreS", "driveMinA", "mechanismMinA"):
            java = found[key]
            want = C.BROWNOUT_DEFAULTS[key]
            self.assertEqual(want, {"true": True, "false": False}.get(java, None) if java in ("true", "false")
                             else float(java), key)
        self.assertIn("List.of(Role.MECHANISM, Role.DRIVE)", settings)
        self.assertEqual(C.BROWNOUT_DEFAULTS["order"], ["mechanisms", "drive"])

    def test_the_state_array_has_the_robots_nine_numbers(self):
        with open(JAVA, encoding="utf-8") as fh:
            src = fh.read()
        body = src[src.index("public double[] state()"):]
        body = body[body.index("{"):body.index("};")]
        self.assertEqual(body.count(",") + 1, len(C.BROWNOUT_STATE_KEYS))


class SettingTest(unittest.TestCase):
    def project(self, tune):
        return types.SimpleNamespace(data={"slothtune.json": tune})

    def test_defaults_when_the_file_says_nothing(self):
        self.assertEqual(server.brownout_setting(None), C.BROWNOUT_DEFAULTS)
        self.assertEqual(server.brownout_setting(self.project({})), C.BROWNOUT_DEFAULTS)

    def test_saved_values_over_the_defaults_and_wrong_types_ignored(self):
        s = server.brownout_setting(self.project({"brownoutGuard": {"enabled": True, "floorV": 7.8, "startV": 9,
                                                                    "driveMinA": "lots", "never": ["Climber"]}}))
        self.assertTrue(s["enabled"])
        self.assertEqual((s["floorV"], s["startV"], s["driveMinA"]), (7.8, 9, 20))
        self.assertEqual(s["never"], ["Climber"])
        self.assertFalse(C.BROWNOUT_DEFAULTS["never"], "the defaults are never changed in place")


class FakeNt:
    def __init__(self, values):
        self.values = values

    def get(self, kind, name, default=None):
        return self.values.get(name, default if default is not None else {"str": "", "double[]": []}[kind])


class LinkTest(unittest.TestCase):
    def test_what_the_robot_says(self):
        nt = FakeNt({C.BROWNOUT_MODE: "shadow", C.BROWNOUT_STATE: [7.9, 7.7, 12.4, 0.021, 1, 45, 10, 0.6, 2],
                     C.BROWNOUT_NOW: "would trim the drive to 45 A: battery 7.9 V", C.BROWNOUT_SETTINGS: "floor 7.50 V"})
        b = link.RobotLink.brownout(nt)
        self.assertEqual(b["mode"], "shadow")
        self.assertEqual((b["drive_cap_a"], b["mechanism_cap_a"], b["episodes"]), (45, 10, 2))
        self.assertEqual(b["ohms"], 0.021)
        self.assertEqual(b["last"], "")

    def test_robot_code_without_it(self):
        self.assertIsNone(link.RobotLink.brownout(FakeNt({})))


class AfterTheMatchTest(unittest.TestCase):
    def test_each_trim_is_an_event_with_its_lowest_caps(self):
        b = L.BROWNOUT
        series = {b + "Mode": [(0.5, "on")],
                  b + "DriveCapA": [(1.0, 0.0), (72.0, 60.0), (72.1, 45.0), (72.3, 0.0), (90.0, 55.0), (90.5, 0.0)],
                  b + "MechanismCapA": [(1.0, 0.0), (71.9, 10.0), (72.4, 0.0)],
                  "/SystemStats/BatteryVoltage": [(71.0, 11.0), (72.05, 7.6), (73.0, 10.9), (90.2, 7.9)]}
        trims = L.brownout_trims(series)
        self.assertEqual(len(trims), 2, trims)
        first = trims[0]
        self.assertEqual((first["drive_a"], first["mechanism_a"], first["mode"]), (45.0, 10.0, "on"))
        self.assertAlmostEqual(first["s"], 0.5, places=6)
        self.assertEqual(first["volts"], 7.6)
        rep = L.summarize(series)
        texts = [e["text"] for e in rep["events"] if e.get("kind") == "brownout_trim"]
        self.assertEqual(len(texts), 2, rep["events"])
        self.assertIn("trimmed the mechanisms to 10 A and the drive to 45 A for 0.5 s (battery down to 7.6 V)", texts[0])

    def test_off_it_says_what_it_would_have_done(self):
        b = L.BROWNOUT
        series = {b + "Mode": [(0.5, "shadow")], b + "DriveCapA": [(1.0, 0.0), (5.0, 20.0), (5.3, 0.0)],
                  b + "MechanismCapA": [(1.0, 0.0)]}
        e = next(e for e in L.summarize(series)["events"] if e.get("kind") == "brownout_shadow")
        self.assertEqual(e["level"], "info")
        self.assertIn("would have trimmed the drive to 20 A for 0.3 s: it is off, so nothing changed", e["text"])

    def test_nothing_logged_nothing_said(self):
        self.assertEqual(L.brownout_trims({}), [])


if __name__ == "__main__":
    unittest.main()
