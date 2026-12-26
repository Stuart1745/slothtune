"""Decision 456: the page says whether the robot's code has loaded a saved table, not only that the file
has one. The robot publishes what each system loaded (TunableSystem.tablesLoaded), the laptop reads it
back (link.parse_tables) and compares it with the file (mechshape.robot_loaded), and the Shape report
carries the answer to the page. The robot reads the file once, when its code starts, so a table saved
since then is in the file and not yet on the robot: the sum in what it says tells the two apart."""
import copy
import os
import types
import unittest
from unittest import mock

from slothtune import contract as C, link, mechshape, server
from slothtune.tests.test_mechshape_409 import arm

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")
TOP = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
JAVA = os.path.join(TOP, "common", "slothtune", "java", "frc", "lib", "slothtune")
JAVA_TEST = os.path.join(TOP, "common", "slothtune", "test", "frc", "lib", "slothtune")

# The file SystemTablesTest.java loads, and what its robot says it loaded from it.
FILE = {
    "Arm": {"min": -10, "max": 100,
            "gravity": {"unit": "V", "from": 0, "to": 4, "volts": [0, 1, 4, 9, 16], "source": "shape"}},
    "Wrist": {"min": -20, "max": 60,
              "gravity": {"unit": "V", "from": 0, "to": 2, "with": "Lift", "with_from": 0, "with_to": 1,
                          "volts": [[0, 2, 4], [10, 12, 14]], "source": "measured"},
              "keepout": {"with": "Lift", "from": 0, "to": 2, "min": [0, 10, None], "max": [50, 40, None]}},
    "Elbow": {"keepout": {"with": "Arm", "from": 0, "to": 1, "min": [0, 30], "max": [20, 50]}},
    "Lift": {"min": 0, "max": 2},
}
SAID = {"Arm": "hold|shape|5||30.00", "Wrist": "hold|measured|3|Lift|42.00;limits|Lift|100.00",
        "Elbow": "limits|Arm|100.00", "Lift": ""}


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def states(entry, said):
    got = mechshape.robot_loaded(entry, link.parse_tables(said))
    return None if got is None else {k: v["state"] for k, v in got.items()}


class WhatTheRobotSays(unittest.TestCase):
    def test_the_topic_is_the_same_on_both_sides(self):
        self.assertEqual(C.SYSTEMS_TABLES, C.SYSTEMS + "Tables")
        self.assertIn('SYSTEMS_TABLES = SYSTEMS + "Tables"', read(JAVA, "SlothTuneTopics.java"))
        self.assertIn("tables.set(loaded)", read(JAVA, "SystemBoard.java"))

    def test_the_robots_own_test_says_these_strings(self):
        java = read(JAVA_TEST, "SystemTablesTest.java")
        for said in SAID.values():
            if said:
                self.assertIn(f'"{said}"', java)

    def test_its_text_is_read_back(self):
        self.assertEqual(link.parse_tables(SAID["Wrist"]),
                         {"hold": {"source": "measured", "points": 3, "with": "Lift", "sum": 42.0},
                          "limits": {"with": "Lift", "sum": 100.0}})
        self.assertEqual(link.parse_tables(SAID["Arm"]),
                         {"hold": {"source": "shape", "points": 5, "with": "", "sum": 30.0}})
        self.assertEqual(link.parse_tables(""), {}, "it loaded none")
        self.assertIsNone(link.parse_tables(None), "robot code from before decision 456 says nothing")
        self.assertEqual(link.parse_tables("hold|shape|x|"), {"hold": {"source": "shape", "points": None, "with": "", "sum": None}})


class AgainstTheFile(unittest.TestCase):
    def test_what_it_loaded_is_what_is_saved(self):
        self.assertEqual(states(FILE["Arm"], SAID["Arm"]), {"hold": "loaded"})
        self.assertEqual(states(FILE["Wrist"], SAID["Wrist"]), {"hold": "loaded", "limits": "loaded"})
        self.assertEqual(states(FILE["Elbow"], SAID["Elbow"]), {"limits": "loaded"})
        self.assertEqual(states(FILE["Lift"], SAID["Lift"]), {}, "none saved and none loaded: nothing to say")
        self.assertEqual(mechshape.robot_loaded(FILE["Arm"], link.parse_tables(SAID["Arm"]))["hold"]["points"], 5)

    def test_a_table_saved_since_its_code_started_is_not_the_one_it_has(self):
        newer = copy.deepcopy(FILE["Wrist"])
        newer["gravity"]["volts"][1][2] = 14.5                     # a newer measurement of the same size
        self.assertEqual(states(newer, SAID["Wrist"]), {"hold": "old", "limits": "loaded"})
        newer["keepout"]["max"][0] = 45
        self.assertEqual(states(newer, SAID["Wrist"]), {"hold": "old", "limits": "old"})
        measured = copy.deepcopy(FILE["Arm"])
        measured["gravity"]["source"] = "measured"                 # the same numbers, now measured
        self.assertEqual(states(measured, SAID["Arm"]), {"hold": "old"})
        longer = copy.deepcopy(FILE["Arm"])
        longer["gravity"]["volts"] = [0, 1, 4, 9, 16, 0]           # the same sum, another size
        self.assertEqual(states(longer, SAID["Arm"]), {"hold": "old"})

    def test_rounding_in_what_it_says_is_not_a_difference(self):
        close = copy.deepcopy(FILE["Arm"])
        close["gravity"]["volts"] = [0, 1.0012, 4.0011, 9.0013, 16.0012]   # 30.0048: the robot says 30.00
        self.assertEqual(states(close, SAID["Arm"]), {"hold": "loaded"})

    def test_saved_and_not_loaded_and_loaded_and_no_longer_saved(self):
        self.assertEqual(states(FILE["Wrist"], ""), {"hold": "none", "limits": "none"})
        self.assertEqual(states(FILE["Lift"], SAID["Wrist"]), {"hold": "gone", "limits": "gone"})
        self.assertEqual(states(None, SAID["Arm"]), {"hold": "gone"})

    def test_a_robot_that_does_not_say_is_not_a_robot_without_one(self):
        self.assertIsNone(states(FILE["Arm"], None))


class OnThePage(unittest.TestCase):
    def shape(self, said):
        entry = arm(units="rad", min=-1.0, max=1.4)
        entry["gravity"] = {"unit": "V", "from": -1.0, "to": 1.4, "volts": [0.5, 0.75], "source": "measured"}
        project = types.SimpleNamespace(name="Peashooter", data={"slothtune.json": {"systems": {"Arm": entry}}})
        live = {} if said is False else {"Arm": {"name": "Arm", "kind": "PIVOT", "units": "rad",
                                                 "tables": link.parse_tables(said)}}
        with mock.patch.object(server.S, "project", project), mock.patch.object(server.S, "link", None), \
                mock.patch.object(server, "_cad_registered", return_value=live):
            out = server.api_systems_shape({"name": "Arm", "kind": "PIVOT", "units": "rad"})
        self.assertTrue(out["ok"], out)
        return out["robot_tables"]

    def test_the_shape_report_says_what_the_robot_has(self):
        self.assertEqual(self.shape("hold|measured|2||1.25"), {"Arm": {"hold": {"state": "loaded", "points": 2}}})
        self.assertEqual(self.shape("hold|measured|2||1.10")["Arm"]["hold"]["state"], "old")
        self.assertEqual(self.shape("")["Arm"]["hold"]["state"], "none")

    def test_it_says_nothing_without_a_robot_or_from_an_older_library(self):
        self.assertEqual(self.shape(False), {}, "not connected")
        self.assertEqual(self.shape(None), {}, "robot code from before decision 456")

    def test_the_page_has_a_line_for_each_state(self):
        js = read(WEB, "shape.js")
        for state in ("loaded", "old", "none"):
            self.assertIn(f't.state === "{state}"', js)
        self.assertIn('loadedWords(rep, rep.name, "hold")', js)
        self.assertIn('"limits")', js)
        self.assertIn("deploy the robot code", js)


if __name__ == "__main__":
    unittest.main()
