"""The drive team's Elastic layout points at the topics the robot really publishes."""

import json
import os
import re
import unittest

from slothtune import contract as C, elastic
from slothtune.robotrepo import needs_robots

HERE = os.path.dirname(os.path.abspath(__file__))
JAVA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "common", "slothtune", "java",
                    "frc", "lib", "slothtune")


class ElasticLayoutTest(unittest.TestCase):
    def test_the_committed_file_is_what_the_generator_makes(self):
        with open(elastic.LAYOUT_FILE, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), elastic.text(), "run: py -3.12 -c \"from slothtune import elastic; elastic.write()\"")

    def test_widgets_read_the_robots_topics(self):
        ws = elastic.layout()["tabs"][0]["grid_layout"]["containers"]
        by_type = {w["type"]: w for w in ws}
        self.assertEqual(by_type["ComboBox Chooser"]["properties"]["topic"] + "/selected", C.BATTERY_SELECTED)
        self.assertEqual(by_type["Text Display"]["properties"]["topic"], C.BATTERY_CHECK)
        with open(os.path.join(JAVA, "DashboardAlerts.java"), encoding="utf-8") as fh:
            src = fh.read()
        group = re.search(r'GROUP\s*=\s*"([^"]+)"', src).group(1)
        self.assertEqual(by_type["Alerts"]["properties"]["topic"], "/SmartDashboard/" + group)

    def test_no_bare_numbers_for_the_drive_team(self):
        # A verdict in words beats a voltage to interpret, and NaN at boot reads as broken.
        topics = {w["properties"]["topic"] for w in elastic.layout()["tabs"][0]["grid_layout"]["containers"]}
        self.assertNotIn(C.BATTERY_REST_VOLTS, topics)
        self.assertNotIn(C.LIVE_BUS_VOLTS, topics)

    def test_the_battery_check_line_fits_its_widget(self):
        # Elastic's Text Display is one line that clips. The longest line the robot can send is
        # BatteryPicker.CHECK_MAX_CHARS (its JUnit test holds every worst case to it; decision 340 made
        # it 112: "NOT FRESH: not fully charged" and "swap for 2025-10"); 7 px a character is above the
        # 6.7 measured in its 16 px font.
        with open(os.path.join(JAVA, "BatteryPicker.java"), encoding="utf-8") as fh:
            most = int(re.search(r"CHECK_MAX_CHARS\s*=\s*(\d+);", fh.read()).group(1))
        w = next(w for w in elastic.layout()["tabs"][0]["grid_layout"]["containers"] if w["type"] == "Text Display")
        inner = w["width"] - 10 - 15  # Elastic's card margin and padding
        self.assertGreaterEqual(inner, most * 7, "CHARGE IT before a match was cut off at 384 px")
        self.assertLessEqual(w["x"] + w["width"], 1280, "on a Driver Station laptop's screen")

    @needs_robots
    def test_332_each_robot_serves_the_same_layout(self):
        # Elastic's Download From Robot lists the .json files in the deploy folder's root.
        for robot in elastic.ROBOTS_SERVING:
            with open(elastic.robot_copy(robot), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), elastic.text(), f"{robot}: run elastic.write()")

    def test_332_the_library_serves_the_deploy_folder_on_elastics_port(self):
        with open(os.path.join(JAVA, "SlothTune.java"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn(f"LAYOUT_PORT = {elastic.PORT};", src)
        self.assertIn("serve(LAYOUT_PORT, Filesystem.getDeployDirectory().getPath())", src)
        install = src[src.index("public static SlothTune install("):]
        self.assertIn("serveDeployFolder();", install[:install.index("return tune;")])

    def test_333_pop_ups_go_where_elastic_listens(self):
        with open(os.path.join(JAVA, "ElasticNotifier.java"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('TOPIC = "/Elastic/RobotNotifications";', src)
        self.assertIn("WARNINGS_POP_UP = false;", src)
        self.assertIn("REPEAT_S = 30.0;", src)

    def test_widgets_fit_the_grid(self):
        d = elastic.layout()
        for w in d["tabs"][0]["grid_layout"]["containers"]:
            for k in ("x", "y", "width", "height"):
                self.assertEqual(w[k] % d["grid_size"], 0, (w["title"], k))
        json.dumps(d)


if __name__ == "__main__":
    unittest.main()
