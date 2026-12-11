"""Field calibration's Field map (Stuart 12-09): where to put the robot for each field job, and any
season's field loaded in one step ("easily load next year's field and AprilTag maps")."""
import base64
import json
import math
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import fieldplan as P, fieldsurvey as FS, server as S, stages

HERE = Path(__file__).resolve().parents[1]
JS = (HERE / "web" / "fieldmap.js").read_text(encoding="utf-8")
ROBOT = {"length": 0.889, "width": 0.889, "offset": [0, 0]}


def view(variant="welded"):
    with open(os.path.join(FS.FIELDS, f"2026-rebuilt-{variant}.json"), encoding="utf-8") as fh:
        return S.field_view(json.load(fh))


class Plan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = view()
        cls.p = P.plan(cls.v, ROBOT)

    def test_the_survey_route_covers_every_tag(self):
        covered = {i for s in self.p["look"] for i in s["group"]}
        self.assertEqual(covered, {t["id"] for t in self.v["tags"]})
        self.assertEqual([s["id"] for s in self.p["look"]], [str(i) for i in range(1, len(self.p["look"]) + 1)])

    def test_each_spot_is_on_the_field_and_sees_its_tags(self):
        half = math.hypot(ROBOT["length"] / 2, ROBOT["width"] / 2)
        tags = {t["id"]: t for t in self.v["tags"]}
        for s in self.p["look"]:
            self.assertTrue(half <= s["x"] <= self.v["length"] - half and half <= s["y"] <= self.v["width"] - half, s)
            for i in s["group"]:
                self.assertTrue(P._in_view(s["x"], s["y"], tags[i]), (s["id"], i))
                # Facing the tags: the group's middle is within 45 degrees of the arrow.
                a = math.degrees(math.atan2(tags[i]["y"] - s["y"], tags[i]["x"] - s["x"]))
                self.assertLess(abs((a - s["heading_deg"] + 180) % 360 - 180), 45, (s["id"], i))

    def test_the_route_does_each_half_in_turn(self):
        halves = [s["x"] > self.v["length"] / 2 for s in self.p["look"]]
        self.assertEqual(halves, sorted(halves), "the blue half, then the red: no walk back across")

    def test_sweeps_are_open_floor_apart_and_see_tags_all_round(self):
        self.assertEqual(len(self.p["sweeps"]), P.SWEEPS)
        for a in self.p["sweeps"]:
            self.assertGreaterEqual(len(a["sees"]), 4)
            for t in self.v["tags"]:
                self.assertGreaterEqual(math.hypot(a["x"] - t["x"], a["y"] - t["y"]), P.CLEAR_OF_TAGS_M)
            for b in self.p["sweeps"]:
                if a is not b:
                    self.assertGreaterEqual(math.hypot(a["x"] - b["x"], a["y"] - b["y"]), P.SWEEP_APART_M)

    def test_the_light_spot_sees_two_tags_six_to_thirteen_feet_away(self):
        s = next(s for s in self.p["look"] if s["id"] == self.p["light"])
        far = [t for t in self.v["tags"] if P._in_view(s["x"], s["y"], t) and math.hypot(s["x"] - t["x"], s["y"] - t["y"]) >= P.LIGHT_MIN_M]
        self.assertGreaterEqual(len(far), 2)

    def test_no_tags_no_spots(self):
        self.assertEqual(P.plan({"length": 16, "width": 8, "tags": []}), {"look": [], "light": None, "sweeps": [], "floor": None, "zone": None})


class Seasons(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.added = os.path.join(self.tmp, "added")
        self.pics = os.path.join(self.tmp, "pics")
        for p in (mock.patch.object(FS, "ADDED", self.added), mock.patch.object(S, "WEB_ADDED_PICS", self.pics)):
            p.start()
            self.addCleanup(p.stop)

    def test_2026_is_listed_welded_first(self):
        keys = [L["key"] for L in FS.layouts()]
        self.assertEqual(keys[:2], ["2026-rebuilt-welded", "2026-rebuilt-andymark"])
        self.assertEqual(FS.find()["key"], "2026-rebuilt-welded")
        self.assertEqual(FS.find(variant="andymark")["label"], "2026 Rebuilt (AndyMark)")

    def layout_text(self, length=17.0, width=8.2):
        d = json.loads(Path(FS.FIELDS, "2026-rebuilt-welded.json").read_text(encoding="utf-8"))
        d["field"] = {"length": length, "width": width}
        return json.dumps(d)

    def test_a_new_season_loads_and_becomes_the_newest(self):
        r = S.api_fieldimport({"layout_text": self.layout_text(), "file_name": "2027-newgame.json"})
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["key"], r["label"]), ("2027-newgame", "2027 Newgame"))
        self.assertEqual(FS.find()["key"], "2027-newgame", "the newest season is the default")
        self.assertEqual(FS.variants(2027), [""])
        lay = FS.official(key="2027-newgame")
        self.assertEqual((lay["year"], lay["field"]["length"]), (2027, 17.0))
        # 2026 is still there to pick, and the practice field stays 2026's.
        self.assertEqual(FS.official("welded", year=2026)["key"], "2026-rebuilt-welded")

    def test_a_file_not_named_like_wpilibs_asks_for_its_season(self):
        r = S.api_fieldimport({"layout_text": self.layout_text(), "file_name": "field.json"})
        self.assertFalse(r["ok"])
        self.assertIn("season", r["error"])
        r = S.api_fieldimport({"layout_text": self.layout_text(), "file_name": "field.json", "year": "2027", "game": "New Game!"})
        self.assertEqual(r["key"], "2027-new_game")

    def test_a_bad_layout_is_refused(self):
        for text, said in (("{", "JSON"), ('{"tags": []}', "AprilTag layout"),
                           (self.layout_text(length=170), "not an FRC field")):
            r = S.api_fieldimport({"layout_text": text, "file_name": "2027-x.json"})
            self.assertFalse(r["ok"])
            self.assertIn(said, r["error"])

    def png(self, w, h):
        return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + w.to_bytes(4, "big") + h.to_bytes(4, "big") + b"\x08\x06\x00\x00\x00"

    def test_a_picture_gets_its_scale_from_its_size(self):
        # PathPlanner's 2026 picture: 100 pixels a meter, half a meter of margin.
        k, m = S.picture_scale(1754, 907, 16.541, 8.069)
        self.assertAlmostEqual(k, 100, delta=0.05)
        self.assertAlmostEqual(m, 0.5, delta=0.005)
        self.assertIsNone(S.picture_scale(907, 1754, 16.541, 8.069), "turned on its side")
        self.assertIsNone(S.picture_scale(1000, 999, 16.541, 8.069), "another shape")
        w, h = int(100 * (17.0 + 1.0)), int(100 * (8.2 + 1.0))
        r = S.api_fieldimport({"layout_text": self.layout_text(), "file_name": "2027-newgame.json",
                               "picture_b64": base64.b64encode(self.png(w, h)).decode()})
        self.assertTrue(r["ok"], r)
        self.assertAlmostEqual(r["picture"]["ppm"], 100, delta=0.5)
        self.assertAlmostEqual(r["picture"]["margin"], 0.5, delta=0.02)
        self.assertTrue(os.path.exists(os.path.join(self.pics, "2027-newgame.png")))
        self.assertEqual(S.picture_for(FS.find("2027-newgame"))["src"], "img/fields/added/2027-newgame.png")
        bad = S.api_fieldimport({"layout_text": self.layout_text(), "file_name": "2027-newgame.json",
                                 "picture_b64": base64.b64encode(self.png(500, 500)).decode()})
        self.assertIn("not the shape", bad["error"])

    def test_the_shipped_picture_is_2026s(self):
        self.assertEqual(S.picture_for(FS.find("2026-rebuilt-andymark"))["src"], "img/fields/field26.png")

    def test_a_one_layout_season_is_surveyed_against_it(self):
        S.api_fieldimport({"layout_text": self.layout_text(), "file_name": "2027-newgame.json"})
        r = FS.survey([], key="2027-newgame")
        self.assertTrue(r["ok"])
        self.assertEqual(r["findings"][0]["title"], "No frame had two tags in it")


class Page(unittest.TestCase):
    def test_field_calibration_opens_on_the_map(self):
        self.assertEqual(stages.SHORT["field"], "Field calibration")
        self.assertEqual(stages.TOOLS["field"][0][:2], ("Field map", {"tab": "calibrate", "panel": "cal-fieldmap"}))

    def test_every_field_page_asks_for_the_picked_season(self):
        live = (HERE / "web" / "live.js").read_text(encoding="utf-8")
        cal = (HERE / "web" / "calibrate.js").read_text(encoding="utf-8")
        self.assertIn('App.api("/api/field" + FieldMap.query())', live)
        self.assertNotIn("field26.png", live, "the picture comes from the server, per season")
        self.assertEqual(cal.count("layout: FieldMap.key()"), 2)
        self.assertIn('App.api("/api/fieldplan" + query())', JS)

    def test_the_map_keeps_the_whole_width(self):
        cal = (HERE / "web" / "calibrate.js").read_text(encoding="utf-8")
        self.assertIn('id="cal-fieldmap" data-solo', cal)


if __name__ == "__main__":
    unittest.main()
