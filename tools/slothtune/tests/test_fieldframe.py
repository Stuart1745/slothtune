"""Which way a field file faces (decision 388): 2027 moved zero to the middle of the field and turned it."""
import json
import math
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from slothtune import fieldfloor, fieldframe as F, fieldsurvey as FS, server as S

HERE = Path(__file__).resolve().parents[1]


def old():
    with open(os.path.join(FS.FIELDS, "2026-rebuilt-welded.json"), encoding="utf-8") as fh:
        return json.load(fh)


def yaw(t):
    q = t["pose"]["rotation"]["quaternion"]
    return math.degrees(math.atan2(2 * (q["W"] * q["Z"] + q["X"] * q["Y"]), 1 - 2 * (q["Y"] ** 2 + q["Z"] ** 2)))


class Files(unittest.TestCase):
    def test_a_2027_file_is_turned_and_back(self):
        d = old()
        new = json.loads(F.write_layout(d, "2027"))
        self.assertEqual(F.of_layout(new), F.CENTER)
        self.assertEqual(new["season"], "2027")
        # WPILib's own 2027 copy of the 2026 welded field has tag 1 at x -3.60748.
        one = next(t for t in new["field-tags"] if t["ID"] == 1)
        self.assertAlmostEqual(one["pose"]["translation"]["x"], -3.60748, places=4)
        back = F.read_layout(new)
        self.assertEqual(back["field"], {k: d["field"][k] for k in ("length", "width")})
        for a, b in zip(d["tags"], back["tags"]):
            self.assertEqual(a["ID"], b["ID"])
            for k in "xyz":
                self.assertAlmostEqual(a["pose"]["translation"][k], b["pose"]["translation"][k], places=6)
            self.assertAlmostEqual(math.cos(math.radians(yaw(a) - yaw(b))), 1.0, places=9)

    def test_every_tag_faces_the_other_way_in_the_new_numbers(self):
        d = old()
        for a, b in zip(d["tags"], json.loads(F.write_layout(d, 2027))["field-tags"]):
            self.assertAlmostEqual(math.cos(math.radians(yaw(a) - yaw(b))), -1.0, places=9)

    def test_a_tilted_tag_keeps_its_tilt(self):
        t = {"ID": 9, "pose": {"translation": {"x": 1, "y": 2, "z": 3}, "rotation": {"quaternion": {"W": .9, "X": .1, "Y": .3, "Z": .2}}}}
        u = F._turn_tag(F._turn_tag(t, 16, 8), 16, 8)["pose"]["rotation"]["quaternion"]
        for k, v in t["pose"]["rotation"]["quaternion"].items():
            self.assertAlmostEqual(u[k], v, places=9)

    def test_center_numbers_in_an_old_file_are_refused(self):
        d = old()
        d["tags"][0]["pose"]["translation"]["x"] = -3.6
        got, why = FS.check_layout(json.dumps(d))
        self.assertIsNone(got)
        self.assertIn("2027 numbers", why)

    def test_check_layout_takes_2027s(self):
        got, why = FS.check_layout(F.write_layout(old(), 2027))
        self.assertIsNone(why)
        self.assertEqual(len(got["tags"]), len(old()["tags"]))
        self.assertGreaterEqual(min(t["pose"]["translation"]["x"] for t in got["tags"]), 0)

    def test_the_year_decides(self):
        self.assertEqual([F.of_year(y) for y in (None, "2026", "2027_alpha7", "2027_beta1", "2027")],
                         [F.CORNER, F.CORNER, F.CORNER, F.CENTER, F.CENTER])


class Poses(unittest.TestCase):
    FIELD = {"length": 16.0, "width": 8.0}

    def test_a_robot_by_the_blue_wall(self):
        self.assertEqual(F.turn_pose([7.0, 3.0, 180.0], self.FIELD), [1.0, 1.0, 0.0])
        self.assertEqual(F.turn_pose([1.0, 1.0, 0.0, 5], self.FIELD), [7.0, 3.0, 180.0, 5])

    def test_no_pose_stays_none(self):
        self.assertEqual(F.turn_pose([], self.FIELD), [])
        nan = [float("nan"), 0, 0]
        self.assertIs(F.turn_pose(nan, self.FIELD), nan)

    def test_only_a_2027_project_is_turned(self):
        p = SimpleNamespace(path="x", name="X")
        with mock.patch.object(S.wpiyear, "of_project", return_value="2026"):
            self.assertIsNone(S._pose_reader(p))
        with mock.patch.object(S.wpiyear, "of_project", return_value="2027"), \
                mock.patch.object(S, "_field_layout", return_value=FS.find("2026-rebuilt-welded")):
            got = S._pose_reader(p)([0.0, 0.0, 90.0])
            self.assertAlmostEqual(got[0], old()["field"]["length"] / 2)
            self.assertAlmostEqual(got[2], -90.0)
        with mock.patch.object(S.wpiyear, "of_project", return_value="2027"), \
                mock.patch.object(S, "_field_layout", return_value=None):
            self.assertEqual(S._pose_reader(p)([1.0, 1.0, 0.0]), [], "no field size: no place, never a wrong one")


class Saved(unittest.TestCase):
    def test_a_2027_robot_gets_a_2027_file_and_a_2026_one_an_old_file(self):
        p = SimpleNamespace(path="x", name="X")
        for year, text, frame in (("2027", json.dumps(old()), F.CENTER), ("2026", F.write_layout(old(), 2027), F.CORNER),
                                  ("2026", json.dumps(old()), F.CORNER)):
            with mock.patch.object(S.S, "project", p), mock.patch.object(S.wpiyear, "of_project", return_value=year), \
                    mock.patch.object(S, "_layout_path", return_value="nowhere.json"), mock.patch.object(S, "_read_or_empty", return_value=""):
                _, _, out = S._layout_change({"text": text})
            self.assertEqual(F.of_layout(json.loads(out)), frame)

    def test_a_carpet_correction_swaps_its_ways(self):
        self.assertEqual(sorted(fieldfloor.OTHER_WAY.items()),
                         sorted((v, k) for k, v in fieldfloor.OTHER_WAY.items()))

    def test_a_practice_file_says_its_frame(self):
        season = next(Path(FS.FIELDS).glob("*.practice.json"))
        d = json.loads(season.read_text(encoding="utf-8"))
        self.assertIs(F.read_practice(d), d)
        m = d["marks"][0]
        L, W = 16.0, 8.0
        c = dict(d, frame="center", field={"length": L, "width": W}, marks=[dict(m, x=L / 2 - m["x"], y=W / 2 - m["y"])], lines=[], elements=[])
        got = F.read_practice(c)["marks"][0]
        self.assertAlmostEqual(got["x"], m["x"])
        self.assertAlmostEqual(got["y"], m["y"])
        with self.assertRaises(ValueError):
            F.read_practice(dict(d, frame="center"))


class Pages(unittest.TestCase):
    def test_every_map_turns_a_2027_picture(self):
        for name, n in (("fieldmap.js", 2), ("live.js", 1)):
            src = (HERE / "web" / name).read_text(encoding="utf-8")
            self.assertEqual(src.count("href: pic.src"), n)
            self.assertEqual(src.count("pic.turned"), n, name)
        self.assertIn('pic.get("turned")', (HERE / "pfcam_api.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
