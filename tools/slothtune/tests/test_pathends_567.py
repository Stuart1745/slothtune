"""Decision 567: how far from its planned end each path finished, by the robot's own pose."""

import json
import math
import os
import shutil
import tempfile
import types
import unittest

from slothtune import activity as A, logsummary as L, pathends as E

FLIP = "AutoBuilder.configure(a, b, c, d, e, f, %s, this);"


class PathEnds(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        paths = os.path.join(self.dir, "src", "main", "deploy", "pathplanner", "paths")
        os.makedirs(paths)
        with open(os.path.join(paths, "one.path"), "w", encoding="utf-8") as fh:
            json.dump({"waypoints": [{"anchor": {"x": 1, "y": 1}}, {"anchor": {"x": 6, "y": 5}}],
                       "goalEndState": {"velocity": 0, "rotation": 90.0}}, fh)

    def project(self, flip="this::isRed", more=""):
        return types.SimpleNamespace(path=self.dir, java={"Drive.java": FLIP % flip + more})

    def got(self, pose, alliance="blue", note=None, name="Path one", raced=False, **project):
        got = {"alliance": alliance, "steps": [{"name": name, "pose": pose, "note": note, "raced": raced}]}
        return E.gaps(got, E.table(self.project(**project)))

    def test_near_and_off(self):
        near = self.got([6.05, 5.0, 91.0])
        self.assertEqual((near["steps"][0]["off_in"], near["steps"][0]["off_deg"], near["ends"]["far"]), (2.0, 1.0, 0))
        self.assertEqual(self.got([6.3, 5.0, 90.0])["ends"], {"paths": 1, "far": 1, "worst_in": 11.8})
        self.assertEqual(self.got([6.0, 5.0, -264.0])["ends"]["far"], 1, "6 degrees round the other way is still 6")

    def test_red_is_mirrored_the_way_the_code_does_it(self):
        turned = [E.FIELD_X - 6, E.FIELD_Y - 5, -90.0]
        self.assertEqual(self.got(turned, "red")["ends"]["worst_in"], 0.0)
        self.assertEqual(self.got([6, 5, 90], "red", flip="() -> false")["ends"]["worst_in"], 0.0)
        self.assertEqual(self.got([E.FIELD_X - 6, 5, 90], "red", more="FlippingUtil.symmetryType = FieldSymmetry.kMirrored;")
                         ["ends"]["worst_in"], 0.0)
        self.assertIsNone(self.got(turned, "red", more="FlippingUtil.fieldSizeX = 17.5;")["ends"], "another field: not guessed")

    def test_what_isnt_compared(self):
        for change in ({"note": "still running when auto ended"}, {"raced": True}, {"alliance": None}, {"name": "Path gone"},
                       {"name": "Shoot Hub"}):
            self.assertIsNone(self.got([0, 0, 0], **change)["ends"], change)
        self.assertIsNone(self.got(None)["ends"], "no pose in the log")

    def test_the_timeline_keeps_the_pose_each_path_ended_at(self):
        s = L.Series()
        s["/DriverStation/AllianceStation"] = [(0.0, 5)]
        s[A.ACTIVE] = [(5.0, ["W auto|Drive|seq", "W auto/Path one#1|Drive|path"]), (8.0, ["W auto|Drive|seq", "W auto/Wait#2||"]), (9.0, [])]
        s[L.POSE] = [(t / 10, {"translation": {"x": t / 10, "y": 5.0}, "rotation": {"value": math.pi / 2}}) for t in range(100)]
        act = A.read(s, {"phases": [(0.0, 5.0, "disabled"), (5.0, 20.0, "auto")], "duration_s": 20.0, "events": [], "faults": {}})
        got = E.gaps(A.auto_steps(act), E.table(self.project()))
        self.assertEqual(got["steps"][0]["pose"], [8.0, 5.0, 90.0])
        self.assertEqual((got["alliance"], got["ends"]["worst_in"]), ("blue", 78.7))


if __name__ == "__main__":
    unittest.main()
