"""Decision 569: where a camera had the robot standing before auto, against where the auto starts."""

import json
import math
import os
import shutil
import tempfile
import types
import unittest

from slothtune import logsummary as L, pathends as E, postmatch as PM

FLIP = "AutoBuilder.configure(a, b, c, d, e, f, this::isRed, this);"
BEGINS = {"W auto": {"blue": (3.5, 4.0, 90.0), "red": (13.04, 4.07, 270.0), "saved": 1000.0}}


def pose(x, y, deg):
    return {"translation": {"x": x, "y": y}, "rotation": {"value": math.radians(deg)}}


def log(poses):
    s = L.Series()
    s[E.CAMERA] = poses
    return s


def steps(stood, alliance="blue"):
    return {"auto": "W auto", "alliance": alliance, "at": 10.0, "steps": [], "stood": stood}


class Stood(unittest.TestCase):
    def test_the_middle_of_what_the_camera_saw_just_before_auto(self):
        got = E.stood(log([(1.0, pose(9, 9, 0))] + [(6 + i / 2, pose(3.5 + 0.01 * (i % 3), 4.0, 179.5 + (i % 2))) for i in range(8)]
                          + [(10.4, pose(1, 1, 0))]), 10.0)
        self.assertAlmostEqual(got[0], 3.51, 2)
        self.assertLess(abs((got[2] - 180 + 180) % 360 - 180), 1.0, "either side of 180 is one heading")

    def test_too_few_or_still_being_moved(self):
        self.assertIsNone(E.stood(log([(9.0, pose(3, 4, 0)), (9.5, pose(3, 4, 0))]), 10.0))
        self.assertIsNone(E.stood(log([(6 + i / 2, pose(3 + i * 0.1, 4, 0)) for i in range(8)]), 10.0), "being carried")
        self.assertIsNone(E.stood(log([]), 10.0))


class SetDown(unittest.TestCase):
    def test_said_the_way_someone_placing_it_would(self):
        g = E.set_down(steps([3.4, 4.05, 87.0]), BEGINS)       # facing +y: its left is -x
        self.assertEqual((g["left_in"], g["ahead_in"], g["turned_deg"], g["far"]), (3.9, 2.0, -3.0, True))
        self.assertEqual(E.set_down_words(g), "4 in too far left and 2 in too far forward, turned 3 degrees right")
        self.assertEqual(E.set_down_words(E.set_down(steps([3.5, 4.0, 95.0]), BEGINS)), "turned 5 degrees left")
        self.assertFalse(E.set_down(steps([3.52, 4.02, 91.0]), BEGINS)["far"])

    def test_red_starts_on_its_own_side(self):
        self.assertEqual(E.set_down(steps([13.04, 4.07, -90.0], "red"), BEGINS)["off_in"], 0.0)

    def test_nothing_to_compare(self):
        for st, ran in ((None, None), (steps(None), None), (steps([3.5, 4, 90], None), None), (steps([3.5, 4, 90]), 999.0),
                        (dict(steps([3.5, 4, 90]), auto="gone"), None)):
            self.assertIsNone(E.set_down(st, BEGINS, ran))

    def test_after_the_match_has_a_row_for_it(self):
        ms = [{"name": f"q{i}.wpilog", "label": f"Qual {i}", "mtime": 2000.0 + i, "enabled_s": 150, "events": [], "info": {}, "looked": {},
               "steps": steps(p)} for i, p in enumerate(([3.5, 4.0, 90.0], None, [3.3, 4.0, 90.0]))]
        x = next(x for x in PM.issues(ms, None, {"autoStarts": BEGINS}) if x["kind"] == "set_down")
        self.assertEqual((x["counts"], x["worst"], x["check"]), ([0, 0, 1], "farthest 8 in", "Set down where the auto starts"))
        self.assertEqual(x["evidence"][0]["items"][0]["text"], "W auto on blue: it stood 8 in too far left, by the camera.")
        self.assertEqual([bool(m["looked"]["set_down"]) for m in ms], [False, True, False])


class Starts(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.base = os.path.join(self.dir, "src", "main", "deploy", "pathplanner")
        for d in ("autos", "paths"):
            os.makedirs(os.path.join(self.base, d))
        self.put("paths/one.path", {"waypoints": [{"anchor": {"x": 3.5, "y": 4.0}}, {"anchor": {"x": 6, "y": 5}}],
                                    "idealStartingState": {"velocity": 0, "rotation": 90.0}})

    def put(self, name, d):
        with open(os.path.join(self.base, name), "w", encoding="utf-8") as fh:
            json.dump(d, fh)

    def starts(self):
        return E.starts(types.SimpleNamespace(path=self.dir, java={"Drive.java": FLIP}))

    def test_the_first_path_however_deep(self):
        self.put("autos/W auto.auto", {"resetOdom": True, "command": {"type": "sequential", "data": {"commands": [
            {"type": "wait", "data": {"waitTime": 1}}, {"type": "parallel", "data": {"commands": [
                {"type": "named", "data": {"name": "Go"}}, {"type": "path", "data": {"pathName": "one"}}]}}]}}})
        got = self.starts()["W auto"]
        self.assertEqual(got["blue"], (3.5, 4.0, 90.0))
        self.assertEqual([round(v, 2) for v in got["red"]], [13.04, 4.07, 270.0])

    def test_an_auto_that_doesnt_reset_has_no_start_to_be_set_down_at(self):
        path = {"type": "path", "data": {"pathName": "one"}}
        self.put("autos/a.auto", {"resetOdom": False, "command": path})
        self.put("autos/b.auto", {"resetOdom": True, "command": {"type": "sequential", "data": {"commands": []}}})
        self.put("autos/c.auto", {"command": path})
        self.assertEqual(list(self.starts()), ["c"])


if __name__ == "__main__":
    unittest.main()
