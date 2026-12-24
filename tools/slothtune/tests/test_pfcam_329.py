"""Decision 329, part 1: the practice field's overhead camera, set up with no robot connected.

Built and tested before any camera is mounted (draft 3, Q28): the calibration and the floor math run on
synthetic frames (ChArUco boards and AprilTags drawn through known camera models), and must give the
known camera back to tight tolerances. Then the season's data, the words a student reads, the settings'
bounds, the robot tag registry, the printable sheets, privacy, and the page."""
import base64
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import fieldsurvey, paths, pfcam, pfcam_api, pfcam_src

HERE = Path(__file__).resolve().parents[1]
WEB = HERE / "web"
IN = pfcam.IN

try:
    from slothtune import pfcam_cv as V
    NO_CV = V.missing()
except ImportError as e:  # pragma: no cover
    V, NO_CV = None, str(e)


def read(*p):
    return (HERE.joinpath(*p)).read_text(encoding="utf-8")


def layout(variant="welded"):
    with open(os.path.join(fieldsurvey.FIELDS, f"2026-rebuilt-{variant}.json"), encoding="utf-8") as fh:
        return json.load(fh)


class DataFolder(unittest.TestCase):
    """Every test writes to a scratch data folder, never this laptop's."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pfcam-test-")
        self._data = paths.DATA
        paths.DATA = self.tmp
        pfcam_api.STATE.update(views=[], floor=None, elements=None, check=None, scene="field", lens_fit=None)

    def tearDown(self):
        pfcam_api.G.close()
        paths.DATA = self._data
        shutil.rmtree(self.tmp, ignore_errors=True)


# ---------------------------------------------------------------------------- no OpenCV needed

class Settings(DataFolder):
    def test_off_by_default_and_off_shows_only_the_switch(self):
        self.assertFalse(pfcam.load_settings()["enabled"])
        s = pfcam_api.api_state()
        self.assertEqual(set(s), {"ok", "enabled", "settings", "tolerances"})
        self.assertFalse(pfcam_api.api_source({}).get("ok", True))
        self.assertIn("Help > Settings", pfcam_api.api_lens_fit({})["error"])

    def test_defaults_are_the_docs(self):
        s = pfcam.default_settings()
        self.assertAlmostEqual(s["field_m"], 1 * IN)
        self.assertEqual(s["field_deg"], 1.0)
        self.assertAlmostEqual(s["target_m"], 1 * IN)
        self.assertAlmostEqual(s["moved_m"], 1 * IN)

    def test_bounds_and_a_setting_tighter_than_the_camera_is_refused(self):
        s, err = pfcam.save_settings({"enabled": True, "field_m": 0.5 * IN})
        self.assertEqual(err, [])
        self.assertTrue(pfcam.load_settings()["enabled"])
        self.assertAlmostEqual(pfcam.load_settings()["field_m"], 0.5 * IN)
        _, err = pfcam.save_settings({"field_m": 10 * IN})
        self.assertIn("between", err[0])
        _, err = pfcam.save_settings({"field_deg": "x"})
        self.assertIn("a number", err[0])
        _, err = pfcam.save_settings({"target_m": 0.3 * IN}, {"floor_m": 0.5 * IN, "yaw_deg": 0.8})
        self.assertIn("tighter than this camera can measure", err[0])
        _, err = pfcam.save_settings({"field_deg": 0.5}, {"floor_m": 0.5 * IN, "yaw_deg": 0.8})
        self.assertIn("0.80°", err[0])
        _, err = pfcam.save_settings({"moved_m": 0.6 * IN}, {"floor_m": 0.5 * IN})
        self.assertEqual(err, [])

    def test_a_broken_file_is_the_defaults(self):
        os.makedirs(pfcam.folder(), exist_ok=True)
        with open(pfcam.folder("settings.json"), "w") as fh:
            fh.write("{nope")
        self.assertEqual(pfcam.load_settings(), pfcam.default_settings())


class Geometry(unittest.TestCase):
    def test_compose_inverse_and_rigid_fit(self):
        a = (1.0, 2.0, 30.0)
        b = (0.5, -0.2, 45.0)
        ab = pfcam.compose(a, b)
        back = pfcam.compose(ab, pfcam.inverse(b))
        for x, y in zip(back, a):
            self.assertAlmostEqual(x, y)
        local = [(0, 0), (1, 0), (0, 2), (1.5, 1)]
        T = (3.0, -1.0, 37.0)
        seen = [pfcam.compose(T, (x, y, 0))[:2] for x, y in local]
        fit = pfcam.fit_rigid(local, seen)
        for x, y in zip(fit, T):
            self.assertAlmostEqual(x, y, places=9)

    def test_readout_words(self):
        r = pfcam.readout((5.0, 4.0, 0.0), (5.0 - 3 * IN, 4.0, -2.0), IN, 1.0)
        self.assertFalse(r["ok"])
        self.assertEqual(r["words"], "Move it 3.0 in toward the red wall; turn it 2.0° counterclockwise (seen from above).")
        r = pfcam.readout((5.0, 4.0, 0.0), (5.0, 4.0 + 2 * IN, 0.5), IN, 1.0)
        self.assertEqual(r["words"], "Move it 2.0 in toward the blue drivers' right.")
        r = pfcam.readout((5.0, 4.0, 10.0), (5.0, 4.0, 13.0), IN, 1.0)
        self.assertEqual(r["words"], "Turn it 3.0° clockwise (seen from above).")
        r = pfcam.readout((5.0, 4.0, 0.0), (5.0 + 0.4 * IN, 4.0, 0.3), IN, 1.0)
        self.assertTrue(r["ok"])
        self.assertTrue(r["words"].startswith("In place: 0.4 in off"))
        # across the 180 degree seam, the short way round
        r = pfcam.readout((0, 0, 179.0), (0, 0, -179.0), IN, 1.0)
        self.assertAlmostEqual(r["dyaw_deg"], -2.0)


class Season2026(unittest.TestCase):
    """Floor marks and elements are data (fields/<season>.practice.json), filled for 2026 from the repo's
    own layout, easy to fill for 2027."""

    @classmethod
    def setUpClass(cls):
        cls.d = pfcam.season("2026-rebuilt")

    def test_it_is_found_and_reads_clean(self):
        self.assertEqual([s["key"] for s in pfcam.seasons()][:1], ["2026-rebuilt"])
        self.assertEqual(pfcam.check_season(self.d), [])
        self.assertFalse(self.d["checked"], "the 2026 file says it isn't checked against the manual yet")
        # not a layout: the field survey's own list is unchanged
        self.assertNotIn("2026-rebuilt.practice", [L["key"] for L in fieldsurvey.layouts()])

    def test_both_alliances_and_ids_clear_of_the_game(self):
        game = {t["ID"] for t in layout()["tags"]}
        self.assertLess(max(game), pfcam.ROBOT_IDS.start)
        self.assertLessEqual(max(game), pfcam.GAME_MAX_ID)
        als = {e["alliance"] for e in self.d["elements"]}
        self.assertEqual(als, {"blue", "red"})
        ranges = [pfcam.ROBOT_IDS, pfcam.FLOOR_IDS, pfcam.ELEMENT_IDS]
        for a in ranges:
            for b in ranges:
                if a is not b:
                    self.assertFalse(set(a) & set(b))
        self.assertGreater(pfcam.BOARD_FIRST_ID, pfcam.ELEMENT_IDS.stop - 1)
        for e in self.d["elements"]:
            self.assertTrue(set(e["tags"]) <= game, e["id"])

    def test_the_blue_hub_is_where_its_tags_say(self):
        r = pfcam.resolved(self.d, layout(), "blue")
        hub = next(e for e in r["elements"] if e["id"] == "blue-hub")
        x, y, yaw = hub["official"]
        self.assertAlmostEqual(x / IN, 182.105, places=2)
        self.assertAlmostEqual(y / IN, 158.845, places=2)
        self.assertAlmostEqual(abs(yaw), 180.0)
        m = hub["markers"][0]
        # its large sheet's tag center: the face toward the blue wall (158.34 in) less the 5 in edge
        self.assertAlmostEqual(m["field"][0] / IN, 158.34 - 5.0, places=1)
        small = pfcam.resolved(self.d, layout(), "blue", "small")
        sm = next(e for e in small["elements"] if e["id"] == "blue-hub")["markers"][0]
        self.assertAlmostEqual(sm["field"][0] / IN, 158.34 - 4.0, places=1)
        self.assertNotIn("red-hub", [e["id"] for e in r["elements"]])
        self.assertIn("center-middle", [m["id"] for m in r["marks"]])

    def test_a_broken_season_says_what_to_fix(self):
        bad = {"marks": [{"id": "a", "x": 1, "y": 1}, {"id": "a", "x": 2, "y": 2}],
               "elements": [{"id": "e", "tags": [1], "front_tag": 2, "markers": [{"id": 30}, {"id": 141}]},
                            {"id": "f", "pose": {"x": 1, "y": 1}, "markers": [{"id": 141}]}]}
        msgs = " ".join(pfcam.check_season(bad))
        for want in ("listed twice", "front_tag", "outside 140-199", "on both"):
            self.assertIn(want, msgs)

    def test_the_readme_says_how_to_fill_next_season(self):
        text = read("fields", "README.md")
        self.assertIn(".practice.json", text)
        self.assertIn("2027", text)

    def test_the_layout_moves_each_measured_elements_tags_with_it(self):
        r = pfcam.resolved(self.d, layout(), "blue")
        hub = next(e for e in r["elements"] if e["id"] == "blue-hub")
        x, y, yaw = hub["official"]
        found = (x + 3 * IN, y - 1 * IN, yaw + 2.0)
        new, moved = pfcam.layout_with_elements(layout(), r["elements"], {"blue-hub": found})
        self.assertEqual(set(moved), set(hub["tags"]))
        old_t, new_t = pfcam.tag_poses(layout()), pfcam.tag_poses(new)
        for i in hub["tags"]:
            # each tag keeps its place on the hub: in the hub's frame it is where it was
            a = pfcam.compose(pfcam.inverse(hub["official"]), old_t[i][:2] + (old_t[i][3],))
            b = pfcam.compose(pfcam.inverse(found), new_t[i][:2] + (new_t[i][3],))
            for u, v in zip(a, b):
                self.assertAlmostEqual(u, v, places=5)
            self.assertAlmostEqual(old_t[i][2], new_t[i][2])
        self.assertEqual(old_t[1], new_t[1])     # a red tag, unmeasured, is untouched


class Robots(DataFolder):
    def test_defaults_and_rules(self):
        r = pfcam.load_robots()
        self.assertEqual([x["tag_id"] for x in r], [50, 51])
        self.assertAlmostEqual(r[0]["size_m"], 8 * IN)
        bad = [dict(r[0]), dict(r[0], name="Other")]
        _, err = pfcam.check_robots(bad)
        self.assertIn("already another robot's", " ".join(err))
        _, err = pfcam.check_robots([dict(r[0], tag_id=7)])
        self.assertIn("below 50 is the game's", " ".join(err))
        _, err = pfcam.check_robots([dict(r[0], size_m=20 * IN)])
        self.assertIn("2 to 12 in", " ".join(err))
        guest = dict(r[0], name="Guest 8099", tag_id=60, kind="guest")
        clean, err = pfcam.save_robots(r + [guest])
        self.assertEqual(err, [])
        self.assertEqual(pfcam.load_robots()[-1]["kind"], "guest")


class Privacy(DataFolder):
    def test_nothing_of_it_is_in_git_or_shared(self):
        self.assertIn("/pfcam/", read(".gitignore"))
        from slothtune import telemetry
        os.makedirs(pfcam_src.stills_folder("x"), exist_ok=True)
        still = os.path.join(pfcam_src.stills_folder("x"), "view-01.jpg")
        Path(still).write_bytes(b"\xff\xd8")
        sent = [s[3] for s in telemetry.sources(None, uxlog=os.path.join(self.tmp, "uxlog"), runs=os.path.join(self.tmp, "runs"), ds_dirs=[])]
        self.assertFalse([p for p in sent if "pfcam" in p])
        self.assertTrue(pfcam.folder().startswith(self.tmp))


class Dependency(unittest.TestCase):
    def test_sloth_tune_starts_without_opencv_and_says_how_to_install_it(self):
        code = ("import sys, os, tempfile; sys.modules['cv2'] = None\n"
                "os.environ['SLOTHTUNE_DATA'] = tempfile.mkdtemp()\n"
                "from slothtune import server, pfcam, pfcam_api, pfcam_cv\n"
                "pfcam.save_settings({'enabled': True})\n"
                "s = pfcam_api.api_state()\n"
                "print(repr(s['missing']))\n"
                "print('/api/pfcam' in server.GET, '/api/pfcam/stream' in server.RAW_GET)\n")
        out = subprocess.run([sys.executable, "-c", code], cwd=str(HERE.parent), capture_output=True, text=True, timeout=120,
                             env=dict(os.environ, PYTHONPATH=str(HERE.parent), SLOTHTUNE_UXLOG="0"))
        self.assertEqual(out.returncode, 0, out.stderr[-800:])
        self.assertIn("pip install -r tools/requirements.txt", out.stdout)
        self.assertIn("True True", out.stdout)


# ---------------------------------------------------------------------------- the pictures

@unittest.skipIf(NO_CV, f"OpenCV: {NO_CV}")
class Lens(unittest.TestCase):
    """C1: boards drawn through a known lens; the fit must give that lens back."""

    def calibrate(self, lens, n=12):
        brd = V.board("letter")
        views = []
        for p in V.board_poses(lens, "letter", n):
            img = V.board_scene(lens, "letter", p, ss=2, noise=1.0)
            got = V.detect_board(img, brd)
            if got:
                views.append({"corners": got[0], "ids": got[1], "tilt": V.tilt_of(brd, *got)})
        return views, V.fit_lens(brd, views, lens["size"])

    def small(self, lens):
        k = 0.5
        K = [[lens["K"][0][0] * k, 0, lens["K"][0][2] * k], [0, lens["K"][1][1] * k, lens["K"][1][2] * k], [0, 0, 1]]
        return dict(lens, K=K, size=[lens["size"][0] // 2, lens["size"][1] // 2])

    def test_a_standard_lens_comes_back(self):
        lens = self.small(V.PRACTICE_LENS)
        views, fit = self.calibrate(lens)
        self.assertGreaterEqual(len(views), 10)
        self.assertEqual(fit["pick"], "pinhole")
        got = fit["pinhole"]
        self.assertLess(got["rms_px"], pfcam.LENS_GOOD_PX)
        self.assertAlmostEqual(got["K"][0][0] / lens["K"][0][0], 1.0, delta=0.01)
        self.assertAlmostEqual(got["K"][0][2], lens["K"][0][2], delta=3.0)
        self.assertAlmostEqual(got["D"][0], lens["D"][0], delta=0.02)
        self.assertEqual(fit["why_not"], [])

    def test_a_fisheye_lens_is_recommended_as_one(self):
        lens = self.small(V.PRACTICE_FISHEYE)
        _, fit = self.calibrate(lens)
        self.assertEqual(fit["pick"], "fisheye")
        self.assertLess(fit["fisheye"]["rms_px"], fit["pinhole"]["rms_px"])
        self.assertAlmostEqual(fit["fisheye"]["K"][0][0] / lens["K"][0][0], 1.0, delta=0.01)

    def test_coverage_says_where_next_and_a_bad_view_is_named(self):
        cov = V.coverage([], (1920, 1080))
        self.assertIn("top left", cov["next"])
        self.assertFalse(cov["done"])
        lens = self.small(V.PRACTICE_LENS)
        views, _ = self.calibrate(lens, 10)
        # one view's corners knocked 3 px: the board moved while it was taken
        views[4] = dict(views[4], corners=views[4]["corners"] + 3.0 * (views[4]["corners"] > 0) * ((views[4]["ids"] % 2)[:, None] * 2 - 1))
        fit = V.fit_lens(V.board("letter"), views, lens["size"])
        self.assertIn(4, [i for i, _ in fit["worst"]])
        self.assertTrue(any("Remove them" in w for w in fit["why_not"]))

    def test_the_ruler_scales_the_board(self):
        a, b = V.board("letter"), V.board("letter", 97.0)
        self.assertAlmostEqual(b.getSquareLength() / a.getSquareLength(), 0.97)


@unittest.skipIf(NO_CV, f"OpenCV: {NO_CV}")
class Floor(unittest.TestCase):
    """C2, C3 and A2 on the Practice camera's scene: a 1080p wide lens, 20 ft up."""

    @classmethod
    def setUpClass(cls):
        cls.lens = dict(V.PRACTICE_LENS, rms_px=0.3)
        cls.pose = V.practice_pose()
        d = pfcam.season("2026-rebuilt")
        cls.model = pfcam.resolved(d, layout(), "blue")
        cls.marks = [m for m in cls.model["marks"] if m["x"] < 11.3]
        cls.sheets = [(100 + k, 8 * IN, m["x"], m["y"], 25.0 * k) for k, m in enumerate(cls.marks)]
        cls.img = V.floor_scene(cls.lens, cls.pose, cls.sheets, ss=1, noise=1.0)

    def seen(self, img, moved=None):
        tags = V.detect_tags(img, ids=set(pfcam.FLOOR_IDS))
        return [{"id": t["id"], "corners": t["corners"], "mark": self.marks[t["id"] - 100]} for t in tags]

    def test_the_camera_comes_back_from_the_floor(self):
        seen = self.seen(self.img)
        self.assertEqual(len(seen), len(self.marks))
        sol = V.solve_floor(self.lens, seen)
        C, C0 = V.camera_center(sol["pose"]), V.camera_center(self.pose)
        self.assertLess(math.dist(C, C0), 0.01)               # within 1 cm
        self.assertAlmostEqual(sol["mount"]["tilt_deg"], V.mount(self.pose)["tilt_deg"], delta=0.2)
        self.assertLess(sol["rms_m"], 0.25 * IN)
        self.assertTrue(all(r["loo_m"] is not None and r["loo_m"] < 0.5 * IN for r in sol["targets"]))
        acc = V.floor_accuracy(self.lens, sol["pose"], V.PRACTICE_AREA, sol["rms_m"])
        self.assertGreater(acc["floor_m"], acc["fit_m"] - 1e-12)
        self.assertLess(acc["floor_m"], 0.5 * IN)

    def test_a_target_on_the_wrong_spot_is_flagged(self):
        sheets = list(self.sheets)
        i, x, y, yaw = sheets[2][0], sheets[2][2], sheets[2][3], sheets[2][4]
        sheets[2] = (i, 8 * IN, x + 3 * IN, y, yaw)          # 3 in off its mark
        sol = V.solve_floor(self.lens, self.seen(V.floor_scene(self.lens, self.pose, sheets, ss=1)))
        worst = max(sol["targets"], key=lambda r: r["loo_m"])
        self.assertEqual(worst["id"], i)
        self.assertGreater(worst["loo_m"], 1.5 * IN)
        self.assertEqual(V.solve_floor(self.lens, self.seen(self.img)[:3])["error"][:1], "3")

    def test_the_session_check(self):
        seen = self.seen(self.img)
        sol = V.solve_floor(self.lens, seen)
        saved = [{"id": r["id"], "px": r["px"], "mark": r["mark"]} for r in sol["targets"]]
        now = V.detect_tags(self.img, ids=set(pfcam.FLOOR_IDS))
        r = V.session_check(self.lens, sol["pose"], saved, now, IN, IN)
        self.assertEqual(r["verdict"], "steady", r["words"])
        bumped = V.look_at((V.PRACTICE_EYE[0] + 0.05, V.PRACTICE_EYE[1], V.PRACTICE_EYE[2]), (V.PRACTICE_AT[0] + 0.12, V.PRACTICE_AT[1], 0), up=(0.03, 1, 0))
        r = V.session_check(self.lens, sol["pose"], saved, V.detect_tags(V.floor_scene(self.lens, bumped, self.sheets, ss=1), ids=set(pfcam.FLOOR_IDS)), IN, IN)
        self.assertEqual(r["verdict"], "moved", r["words"])
        self.assertIn("Calibrate step 3 again", r["words"])
        sheets = list(self.sheets)
        sheets[1] = (sheets[1][0], 8 * IN, sheets[1][2], sheets[1][3] + 4 * IN, sheets[1][4])
        r = V.session_check(self.lens, sol["pose"], saved, V.detect_tags(V.floor_scene(self.lens, self.pose, sheets, ss=1), ids=set(pfcam.FLOOR_IDS)), IN, IN)
        self.assertEqual(r["verdict"], "target", r["words"])
        self.assertIn(f"target {sheets[1][0]} moved", r["words"])

    def test_an_element_readout_has_the_known_answer(self):
        hub = next(e for e in self.model["elements"] if e["id"] == "blue-hub")
        trench = next(e for e in self.model["elements"] if e["id"] == "blue-trench-top")
        off = {"blue-hub": (2.0, -1.5, 3.0), "blue-trench-top": (0.0, 0.0, 0.0)}
        sheets = list(self.sheets)
        for e in (hub, trench):
            dx, dy, dt = off[e["id"]]
            pose = (e["official"][0] - dx * IN, e["official"][1] - dy * IN, e["official"][2] - dt)
            for mk in e["markers"]:
                x, y, yaw = pfcam.compose(pose, pfcam.marker_local(mk))
                sheets.append((mk["id"], 8 * IN, x, y, yaw))
        img = V.floor_scene(self.lens, self.pose, sheets, ss=1, noise=1.0)
        tags = V.detect_tags(img, ids=set(pfcam.ELEMENT_IDS))
        rows, _ = V.measure_elements(self.lens, self.pose, tags, [hub, trench], IN, 1.0, noise_px=0.3, tag_m=8 * IN)
        h = next(r for r in rows if r["id"] == "blue-hub")
        self.assertAlmostEqual(h["dx_m"] / IN, 2.0, delta=0.3)
        self.assertAlmostEqual(h["dy_m"] / IN, -1.5, delta=0.3)
        self.assertAlmostEqual(h["dyaw_deg"], 3.0, delta=0.3)
        self.assertFalse(h["ok"])
        self.assertIn("toward the red wall", h["words"])
        t = next(r for r in rows if r["id"] == "blue-trench-top")
        self.assertTrue(t["ok"], t["words"])
        self.assertEqual(t["seen"], [143])

    def test_detection_settings(self):
        full = {t["id"]: t["corners"] for t in V.detect_tags(self.img)}
        half = V.detect_tags(self.img, {"decimate": 2, "min_px": 8})
        self.assertTrue(half)       # small tags may be missed at half size, but what is found...
        for t in half:              # ...has its corners refined on the whole picture
            self.assertLess(float(abs(t["corners"] - full[t["id"]]).max()), 0.5)
        self.assertEqual(V.detect_tags(self.img, {"min_px": 60}), [])
        self.assertEqual(V.detect_settings({"decimate": 9, "blur": -1})["decimate"], 4)
        far = V.mask_polygon(self.lens, self.pose, (0, 1, 0, 1))
        self.assertEqual(V.detect_tags(self.img, mask=far), [])


@unittest.skipIf(NO_CV, f"OpenCV: {NO_CV}")
class Sheets(DataFolder):
    """Printables at true size, each with a 100 mm ruler, and their tags read back as the right IDs."""

    def decode(self, page):
        import cv2
        import numpy as np
        out = []
        for b64 in re.findall(r'src="data:image/png;base64,([^"]+)"', page):
            img = cv2.imdecode(np.frombuffer(base64.b64decode(b64), np.uint8), cv2.IMREAD_GRAYSCALE)
            out.append(cv2.copyMakeBorder(img, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255))
        return out

    def test_floor_targets(self):
        page = pfcam_api.print_floor("large", [100, 101])
        self.assertIn("100 mm", page)
        self.assertIn("width:8.0in;height:8.0in", page)
        self.assertIn("size: 11.0in 17.0in", page)
        ids = [t["id"] for img in self.decode(page) for t in V.detect_tags(img)]
        self.assertEqual(ids, [100, 101])

    def test_element_markers_and_robot_tags(self):
        pfcam.save_settings({"enabled": True})
        fm = pfcam_api.field_model()
        page = pfcam_api.print_elements(fm, "small")
        self.assertIn("Cut along the dashed line", page)
        self.assertIn("Blue hub", page)
        ids = sorted(t["id"] for img in self.decode(page) for t in V.detect_tags(img))
        self.assertEqual(ids, sorted(mk["id"] for e in fm["elements"] for mk in e["markers"]))
        page = pfcam_api.print_robots(pfcam.load_robots())
        self.assertIn("Peashooter: tag 50", page)
        self.assertIn("tabloid", page)

    def test_boards(self):
        for kind in pfcam.BOARDS:
            page = pfcam_api.print_board(kind)
            self.assertIn("100 mm", page)
        self.assertEqual(pfcam_api.print_board("poster").count('class="page"'), 9)
        img = self.decode(pfcam_api.print_board("letter"))[0]
        self.assertIsNotNone(V.detect_board(img, V.board("letter")))


class FakeHandler:
    def __init__(self):
        self.sent = None

    def _send(self, code, body, ctype="application/json", *a):
        self.sent = (code, body, ctype)


@unittest.skipIf(NO_CV, f"OpenCV: {NO_CV}")
class Flow(DataFolder):
    """The whole of part 1 through the server's own functions, on the Practice camera, no robot."""

    def test_camera_lens_floor_check_elements_layout(self):
        A = pfcam_api
        self.assertTrue(A.api_settings({"enabled": True})["ok"])
        s = A.api_state()
        self.assertIsNone(s["missing"])
        self.assertEqual(s["profile"]["id"], A.PRACTICE_ID)
        self.assertIn("floor_limit", s)
        self.assertFalse(A.api_floor_detect({})["ok"])            # the lens comes first
        for _ in range(7):
            self.assertTrue(A.api_lens_capture({})["ok"])
        fit = A.api_lens_fit({})
        self.assertTrue(fit["ok"], fit.get("error"))
        self.assertEqual(fit["fit"]["pick"], "pinhole")
        self.assertTrue(A.api_lens_save({})["ok"])
        self.assertTrue(os.listdir(pfcam_src.stills_folder(A.PRACTICE_ID)))
        det = A.api_floor_detect({})
        # the floor marks' targets, and the tape lines' own (decision 387), which are on no mark
        self.assertEqual({x["id"] for x in det["seen"] if x["mark"]}, set(A.PRACTICE_MARKS))
        assign = {str(x["id"]): x["mark"] for x in det["seen"] if x["mark"]}
        sol = A.api_floor_solve({"assign": assign})
        self.assertTrue(sol["ok"], sol.get("error"))
        self.assertTrue(sol["solved_ok"])
        # seven views fix the focal length to about 1%, and the height with it (the floor itself is tighter)
        self.assertAlmostEqual(sol["mount"]["height_m"], sol["truth"]["mount"]["height_m"], delta=0.15)
        self.assertTrue(A.api_floor_save({})["ok"])
        chk = A.api_check({})
        self.assertTrue(chk["passed"], chk["words"])
        el = A.api_elements({})
        hub = next(r for r in el["rows"] if r["id"] == "blue-hub")
        self.assertIn("toward the red wall", hub["words"])
        self.assertFalse(A.api_layout({})["ok"])                  # no robot project picked
        with mock.patch.dict(A.HOOKS, project=lambda: object()):
            lay = A.api_layout({})
        self.assertTrue(lay["ok"])
        self.assertIn("18", lay["moved"])
        self.assertTrue(json.loads(lay["text"])["tags"])
        self.assertTrue(A.setup()["elements_saved"]["found"]["blue-hub"])
        # the live view and a still: only with this run's token
        A.HOOKS["token"] = "tok"
        h = FakeHandler()
        A.raw_still(h, {"view": "field"})
        self.assertEqual(h.sent[0], 403)
        A.raw_still(h, {"view": "field", "t": "tok"})
        self.assertEqual((h.sent[0], h.sent[2]), (200, "image/jpeg"))
        for view in ("raw", "lens", "floor", "field"):
            self.assertEqual(A.view_image(view, A._frame()[0], A.get_profile()).ndim, 3)

    def test_the_practice_board_carries_on_after_the_camera_closed_itself(self):
        # It reopened with the board at its first place: every capture then said "the same view as before".
        A = pfcam_api
        A.api_settings({"enabled": True})
        for _ in range(2):
            got = A.api_lens_capture({})
            self.assertTrue(got["ok"], got.get("error"))
            A.G.close()                       # what the idle clock does
        got = A.api_lens_capture({})
        self.assertTrue(got["ok"], got.get("error"))
        self.assertEqual(len(A.STATE["views"]), 3)

    def test_taking_a_practice_picture_counts_as_using_the_camera(self):
        A = pfcam_api
        A.api_settings({"enabled": True})
        A._frame()
        A.G.asked -= pfcam_src.IDLE_S - 5     # nearly idle
        before = A.G.asked
        A._frame()
        self.assertGreater(A.G.asked, before)

    def test_changing_the_resolution_says_the_lens_must_be_done_again(self):
        A = pfcam_api
        A.api_settings({"enabled": True})
        p = A.get_profile()
        p["lenses"] = {"1920x1080": dict(V.PRACTICE_LENS, rms_px=0.3)}
        A.save_profile(p)
        r = A.api_source({"mode": {"width": 1280, "height": 720, "fps": 30}})
        self.assertIn("calibrated again", r["message"])
        self.assertIsNone(A.lens_of(A.get_profile()))
        A.api_source({"mode": {"width": 1920, "height": 1080, "fps": 30}})
        self.assertIsNotNone(A.lens_of(A.get_profile()))

    def test_a_file_source(self):
        import cv2
        A = pfcam_api
        A.api_settings({"enabled": True})
        folder = os.path.join(self.tmp, "clip")
        os.makedirs(folder)
        cv2.imwrite(os.path.join(folder, "a.png"), V.tag_image(100, 10))
        r = A.api_source({"new": {"kind": "file", "path": folder}})
        self.assertTrue(r["ok"], r.get("error"))
        self.assertEqual(r["profile"]["source"]["kind"], "file")
        f, why = A._frame()
        self.assertIsNone(why)
        self.assertEqual(f.shape[:2], (80, 80))
        self.assertFalse(A.api_source({"new": {"kind": "file", "path": os.path.join(self.tmp, "none")}})["ok"])


class Page(unittest.TestCase):
    """The section is the Calibrate tab's, hidden until the switch is on; Help > Settings has the switch."""

    def test_it_is_wired_into_the_page(self):
        html = read("web", "index.html")
        self.assertRegex(html, r'<script src="calibrate.js" defer></script>\s*<script src="pfcam.js" defer></script>')
        self.assertRegex(html, r'id="share-t"[^>]*>[^<]*</button>\s*<!--[^>]*-->\s*<button id="settings" class="btn" data-tip="header.settings">Settings…</button>')
        self.assertIn('<div class="panel" id="cal-pfcam" data-solo hidden></div>', read("web", "calibrate.js"))

    def test_the_live_view_runs_only_while_the_section_is_open(self):
        js = read("web", "pfcam.js")
        self.assertIn('img.src = `/api/pfcam/stream?view=${want}&t=${encodeURIComponent(App.token)}', js)
        self.assertIn('api("/api/pfcam/close", {})', js)
        self.assertIn('!root.classList.contains("job-off") && !document.hidden', js)
        self.assertNotIn("title=", js)

    def test_the_rail_job_is_always_there_and_optional_until_set_up(self):   # decision 387, was: only with the switch on
        from slothtune import setup
        with mock.patch.object(pfcam, "enabled", return_value=False):
            j = setup._pfcam_job()
            self.assertEqual((j["status"], j["optional"], j["go"]["panel"]), ("optional", True, "cal-pfcam"))
        with mock.patch.object(pfcam, "enabled", return_value=True), \
                mock.patch.object(pfcam_api, "get_profile", return_value=pfcam_api.practice_profile()), \
                mock.patch.object(pfcam_api, "setup", return_value={}):
            j = setup._pfcam_job()
        self.assertEqual((j["id"], j["status"], j["go"]["panel"]), ("pfcam", "todo", "cal-pfcam"))
        self.assertEqual(setup.CALIBRATE_STAGE["pfcam"], "field")

    def test_the_lesson(self):
        learn = read("web", "learn.js")
        self.assertIn('"field_survey", "camera_fov", "overhead_camera"]', learn)
        self.assertIn('src: "img/lesson/overhead_camera.svg"', learn)


if __name__ == "__main__":
    unittest.main()
