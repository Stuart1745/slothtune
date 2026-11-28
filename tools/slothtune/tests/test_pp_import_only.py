"""11-28: Black team's code from the team's Daily imports PathPlanner (AutoBuilder, RobotConfig) and never
calls it. That is no robot using PathPlanner: no error for a missing settings.json (it failed the
session's config step) and no first-auto findings (warmup, built late)."""

import tempfile
import unittest

from slothtune import ppcheck, yagslcfg

IMPORTS = ("package frc.robot;\nimport com.pathplanner.lib.auto.AutoBuilder;\n"
           "import com.pathplanner.lib.config.RobotConfig;\n")


class Fake:
    def __init__(self, path, java):
        self.path, self.java, self.pathplanner = path, java, None


class ImportedOnly(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def project(self, body):
        return Fake(self.tmp.name, {"src/main/java/frc/robot/Drive.java": IMPORTS + body})

    def test_an_import_is_info_not_an_error(self):
        r = ppcheck.check(self.project("public class Drive {}\n"))
        self.assertFalse(r["used"])
        self.assertEqual([(f["level"], f["title"]) for f in r["findings"]],
                         [("info", "PathPlanner is imported but never set up")])
        self.assertEqual(yagslcfg.first_auto_findings(self.project("public class Drive {}\n")), [])

    def test_setting_it_up_without_settings_is_still_an_error(self):
        body = "public class Drive { void a() { RobotConfig c = RobotConfig.fromGUISettings(); } }\n"
        r = ppcheck.check(self.project(body))
        self.assertTrue(r["used"])
        self.assertEqual(r["findings"][0]["level"], "error")
        body = "public class Drive { void a() { AutoBuilder.configure(null, null, null, null, null, null, null, this); } }\n"
        self.assertEqual(ppcheck.check(self.project(body))["findings"][0]["level"], "error")

    def test_a_used_autobuilder_still_gets_the_first_auto_checks(self):
        body = "public class Drive { void a() { AutoBuilder.configure(null, null, null, null, null, null, null, this); } }\n"
        ids = [f["id"] for f in yagslcfg.first_auto_findings(self.project(body))]
        self.assertIn("pathplanner_no_warmup", ids)


if __name__ == "__main__":
    unittest.main()
