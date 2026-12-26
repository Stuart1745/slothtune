"""Decision 387 (Stuart 12-24): every tab opens with no robot connected (Field calibration never opens on the
battery question), and Field calibration's Practice field: the ceiling camera, the field elements and the
tape lines, with the camera or with a tape measure alone."""

import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from slothtune import camcal, fieldsurvey, newfield, paths, pfcam, pfcam_api, plant, postmatch, stages  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
IN = pfcam.IN
try:
    from slothtune import pfcam_cv as V
    NO_CV = V.missing()
except ImportError as e:  # pragma: no cover
    V, NO_CV = None, str(e)


def read(*p):
    return HERE.joinpath(*p).read_text(encoding="utf-8")


class StageBar(unittest.TestCase):
    def test_a_stage_never_opens_on_a_dialog(self):
        js = read("web", "app.js")
        self.assertIn("function opensDialog(b) { return !!(barGo(b) || {}).battery; }", js)
        press = js[js.index('$$(".tabs .stage-b").forEach(b => b.onclick'):]
        press = press[:press.index("});")]
        self.assertIn("tools.find(t => t.textContent === last && !opensDialog(t)) || tools.find(t => !opensDialog(t))", press)
        self.assertIn("stageTools(s).includes(b) && !opensDialog(b)", js)
        # the tool is remembered by name: an old remembered number (which could be Batteries) opens nothing
        self.assertNotRegex(press, r"tools\[i\]")

    def test_the_practice_field_is_a_tool_of_field_calibration(self):
        self.assertIn(("Practice field", {"tab": "calibrate", "panel": "cal-pfcam"}, "stage.cal-pfcam"), stages.TOOLS["field"])
        self.assertIn('"stage.cal-pfcam": [', read("web", "tips.js"))

    def test_the_battery_window_with_no_robot_doesnt_ask(self):
        js = read("web", "battery.js")
        self.assertIn('r.connected ? "Which battery is in?" : "The team\'s batteries"', js)


class Data(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pf387-")
        self._data = paths.DATA
        paths.DATA = self.tmp
        pfcam_api.STATE.update(views=[], floor=None, elements=None, lines=None, check=None, scene="field", lens_fit=None)

    def tearDown(self):
        pfcam_api.G.close()
        paths.DATA = self._data
        shutil.rmtree(self.tmp, ignore_errors=True)


class Lines(unittest.TestCase):
    def setUp(self):
        self.d = pfcam.season("2026-rebuilt")
        self.line = {n["id"]: n for n in self.d["lines"]}

    def test_the_2026_lines_are_the_manuals(self):
        self.assertEqual(pfcam.check_season(self.d), [])
        L = 16.541
        self.assertAlmostEqual(self.line["center-line"]["x0"], L / 2, places=3)
        for lid, wall in (("blue-start", 0.0), ("red-start", L)):
            n = self.line[lid]
            far = abs(n["x0"] - wall) + n["width"] / 2
            self.assertAlmostEqual(far / IN, 158.6, places=1)     # 5.3: the zone is 158.6 in deep and includes the line

    def test_a_season_file_with_a_bad_line_says_so(self):
        self.assertTrue(any("needs an id" in b for b in pfcam.check_season({"lines": [{"id": "a"}]})))
        self.assertTrue(any("shorter" in b for b in pfcam.check_season({"lines": [{"id": "a", "x0": 0, "y0": 0, "x1": 0, "y1": 0.1}]})))

    def test_which_way_to_move_each_end(self):
        n = self.line["center-line"]
        x = n["x0"]
        r = pfcam.line_check(n, [(x + 2 * IN, 0.0), (x, 8.069)], IN)
        self.assertFalse(r["ok"])
        self.assertEqual(r["words"], "Move the bottom guardrail end 2.0 in toward the blue wall. Leave the top guardrail end.")
        r = pfcam.line_check(n, [(x, 0.3), (x - 3 * IN, 7.769)], IN)
        self.assertIn("the top guardrail end", r["words"])
        self.assertIn("toward the red wall", r["words"])
        self.assertTrue(pfcam.line_check(n, [(x + 0.3 * IN, 0.3), (x, 7.7)], IN)["ok"])
        self.assertTrue(pfcam.line_check(n, [(x, 1.0)], IN)["one_place"])
        self.assertNotIn("words", pfcam.line_check(n, [], IN))
        bent = pfcam.line_check(n, [(x, 0.3), (x + 3 * IN, 4.0), (x, 7.7)], IN)
        self.assertFalse(bent["ok"])
        self.assertIn("isn't straight", bent["words"])
        # a line drawn the other way, and one along the field, read the same way round
        back = dict(n, y0=n["y1"], y1=n["y0"])
        self.assertAlmostEqual(pfcam.line_check(back, [(x + 2 * IN, 0.0), (x + 2 * IN, 8.0)], IN)["ends_m"][0], 2 * IN, places=6)
        along = {"id": "a", "name": "a", "x0": 1.0, "y0": 2.0, "x1": 5.0, "y1": 2.0}
        self.assertIn("toward the blue drivers' right", pfcam.line_check(along, [(1.0, 2.1), (5.0, 2.1)], IN)["words"])

    def test_a_sheet_beside_the_tape_gives_the_tape(self):
        n = self.line["center-line"]
        for yaw, half in ((90, 5.5), (-90, 5.5), (0, 8.5), (180, 8.5)):       # its long or its short edge on the tape
            for side in (-1, 1):
                x = n["x0"] + 1.5 * IN + side * (half + 1.0) * IN
                got = pfcam.on_line(n, (x, 3.0, yaw), (11.0, 17.0))
                self.assertAlmostEqual(got[0], n["x0"] + 1.5 * IN, places=6)
                self.assertAlmostEqual(got[1], 3.0, places=6)
        self.assertIsNone(pfcam.on_line(n, (n["x0"] - 1.0, 3.0, 0), (11.0, 17.0)))
        self.assertIsNone(pfcam.on_line(n, (n["x0"], 9.0, 0), (11.0, 17.0)))


class TapeMeasure(unittest.TestCase):
    def setUp(self):
        with open(Path(fieldsurvey.FIELDS) / "2026-rebuilt-welded.json", encoding="utf-8") as fh:
            self.layout = json.load(fh)
        self.tags = pfcam.tag_poses(self.layout)
        self.els = {e["id"]: e for e in pfcam.resolved(pfcam.season("2026-rebuilt"), self.layout)["elements"]}

    def measured(self, e, off):
        """What a tape measure reads to an element's tags when the element is ``off`` (x in, y in, deg)."""
        at = (e["official"][0] + off[0] * IN, e["official"][1] + off[1] * IN, e["official"][2] + off[2])
        back = pfcam.inverse(e["official"])
        return {i: pfcam.compose(at, pfcam.compose(back, self.tags[i][:2] + (0.0,)))[:2] for i in pfcam.tape_tags(e, self.tags)}

    def test_two_tags_apart_give_place_and_turn(self):
        e = self.els["blue-hub"]
        r = pfcam.tape_element(e, self.tags, self.measured(e, (-3.0, 1.0, -2.0)), IN, 1.0)
        self.assertAlmostEqual(r["dx_m"], 3 * IN, places=6)
        self.assertAlmostEqual(r["dyaw_deg"], 2.0, places=5)
        self.assertIn("toward the red wall", r["words"])
        self.assertLess(r["noise_deg"], 0.5)

    def test_tags_back_to_back_dont_claim_a_turn(self):
        e = self.els["blue-trench-bottom"]
        r = pfcam.tape_element(e, self.tags, self.measured(e, (0.0, 0.2, 0.0)), IN, 1.0)
        self.assertTrue(r["ok"] and r["turn_unknown"])
        self.assertIn("Its turn isn't measured", r["words"])
        self.assertNotIn("turned", r["words"])

    def test_a_misread_number_is_caught(self):
        e = self.els["blue-hub"]
        got = self.measured(e, (0, 0, 0))
        i = list(got)[1]
        got[i] = (got[i][0] + 10 * IN, got[i][1])
        r = pfcam.tape_element(e, self.tags, got, IN, 1.0)
        self.assertIn("measure both again", r["error"])
        self.assertNotIn("found", r)

    def test_the_diagonals_name_the_misplaced_mark(self):
        marks = [{"id": k, "x": x, "y": y} for k, x, y in (("a", 0, 0), ("b", 4, 0), ("c", 4, 3), ("d", 0, 3))]
        pairs = [("a", "c", 5.0), ("b", "d", 5.0), ("a", "b", 4.0)]
        r = pfcam.check_pairs(pairs, {"a|c": 5.2, "b|d": 5.0, "a|b": 4.1}, {k["id"]: k["id"].upper() for k in marks}, IN)
        self.assertTrue(r["words"].startswith("A looks misplaced"))
        self.assertTrue(pfcam.check_pairs(pairs, {"a|c": 5.0}, {}, IN)["ok"])
        self.assertEqual(pfcam.check_pairs(pairs, {}, {}, IN)["words"], "")
        self.assertEqual({p[:2] for p in pfcam.mark_pairs(marks)}, {("a", "c"), ("b", "d")})


class Server(Data):
    def test_a_tape_measure_needs_no_camera_and_no_opencv(self):
        A = pfcam_api
        self.assertFalse(A.api_tape({"kind": "elements", "got": {}})["ok"])       # the switch is off
        A.api_settings({"enabled": True})
        with mock.patch.object(A, "_missing", return_value="OpenCV isn't here"):
            s = A.api_state()
            self.assertEqual(s["missing"], "OpenCV isn't here")
            plan = s["model"]["tape"]
            hub = next(e for e in plan["elements"] if e["id"] == "blue-hub")
            self.assertEqual(len({t["rail"] for t in hub["tags"]}), 1)              # one guardrail per element
            got = {str(t["tag"]): {"wall": t["wall_m"] / IN - 2.0, "rail": str(t["rail_m"] / IN)} for t in hub["tags"]}
            r = A.api_tape({"kind": "elements", "got": got})
            row = next(x for x in r["elements"]["rows"] if x["id"] == "blue-hub")
            self.assertAlmostEqual(row["dx_m"] / IN, 2.0, places=3)
            line = next(n for n in plan["lines"] if n["id"] == "blue-start")
            self.assertAlmostEqual(line["edge_m"] / IN, 156.6, places=1)
            r = A.api_tape({"kind": "lines", "got": {"blue-start": {"bottom": line["edge_m"] / IN, "top": line["edge_m"] / IN + 3}}})
            self.assertIn("Move the top guardrail end", next(x for x in r["lines"]["rows"] if x["id"] == "blue-start")["words"])
            self.assertTrue(r["elements"]["rows"][0]["found"])                      # the first kind's numbers are kept
            with mock.patch.dict(A.HOOKS, project=lambda: object()):
                lay = A.api_layout({"source": "tape"})
            self.assertTrue(lay["ok"], lay.get("error"))
            self.assertIn("18", lay["moved"])
            self.assertEqual(A.setup()["elements_saved"]["source"], "tape")

    def test_red_measures_from_the_red_wall(self):
        A = pfcam_api
        A.api_settings({"enabled": True})
        A.api_field_pick({"alliance": "red"})
        plan = A.api_state()["model"]["tape"]
        self.assertEqual(plan["wall"], "red")
        n = next(x for x in plan["lines"] if x["id"] == "red-start")
        self.assertAlmostEqual(n["edge_m"] / IN, 156.6, places=1)
        r = A.api_tape({"kind": "lines", "got": {"red-start": {"bottom": 154.6, "top": 154.6}}})
        self.assertIn("toward the blue wall", next(x for x in r["lines"]["rows"] if x["id"] == "red-start")["words"])
        A.api_field_pick({"alliance": "blue"})
        self.assertEqual(A.api_state()["tape"]["typed"]["lines"], {})             # each half keeps its own numbers

    def test_nonsense_is_refused(self):
        A = pfcam_api
        A.api_settings({"enabled": True})
        for body in ({"kind": "x", "got": {}}, {"kind": "lines", "got": {"nope": {}}}, {"kind": "lines", "got": []},
                     {"kind": "lines", "got": {"center-line": {"bottom": "abc"}}}, {"kind": "lines", "got": {"center-line": {"bottom": 9999}}},
                     {"kind": "marks", "got": {"blue-1|center-top": float("nan")}}, None):
            self.assertFalse(A.api_tape(body)["ok"], body)

    @unittest.skipIf(NO_CV, f"OpenCV: {NO_CV}")
    def test_the_ceiling_camera_finds_the_crooked_line(self):
        A = pfcam_api
        A.api_settings({"enabled": True})
        self.assertFalse(A.api_lines({})["ok"])                                   # steps 1 to 3 first
        # the practice camera's own lens and place, saved as if steps 2 and 3 were done
        p = A.practice_profile()
        lens = dict(V.PRACTICE_LENS, rms_px=0.3, when=0, views=9)
        p["lenses"] = {A.size_key(p): lens}
        p["fields"] = {A.size_key(p): {"pose": V.practice_pose(), "mount": {}, "targets": [{"id": i} for i in A.PRACTICE_MARKS],
                                       "rms_m": 0.002, "accuracy": {"floor_m": 0.004, "yaw_deg": 0.7}, "when": 0, "n": 6}}
        A.save_profile(p)
        r = A.api_lines({})
        self.assertTrue(r["ok"], r.get("error"))
        rows = {x["id"]: x for x in r["rows"]}
        self.assertEqual(rows["center-line"]["targets"], [106, 107])              # not the ones that placed the camera
        want = 1.75 * (1 + 0.75 / (7.30 - 0.75))                                  # its real offset, carried to the guardrail
        self.assertAlmostEqual(rows["center-line"]["ends_m"][0] / IN, want, delta=0.35)
        self.assertAlmostEqual(rows["center-line"]["ends_m"][1] / IN, 0.0, delta=0.4)
        self.assertTrue(rows["blue-start"]["ok"])
        self.assertEqual(A.view_image("field", A._frame()[0], A.get_profile()).ndim, 3)
        page = A.print_floor("large", [106])
        self.assertIn("Floor target 106", page)


class Page(unittest.TestCase):
    JS = read("web", "pfcam.js")

    def test_it_is_never_hidden_and_starts_with_the_three_jobs(self):
        self.assertIn("root.hidden = !(st && st.ok !== false);", self.JS)
        self.assertIn('id="pf-on"', self.JS)
        for t in ("The ceiling camera", "The field elements", "The tape"):
            self.assertIn(f'["{t}", ', self.JS)
        self.assertIn('["start", "Start"]', self.JS)
        self.assertIn('["tape", "5 Tape lines"], ["save", "6 Save"]', self.JS)

    def test_every_tip_it_names_exists(self):
        tips = read("web", "tips.js")
        for k in set(re.findall(r'data-tip="(pf\.[a-z-]+)"', self.JS)) - {"pf.step-", "pf.ctl-", "pf.set-"}:
            self.assertIn(f'"{k}": [', tips, k)
        for s in re.findall(r'\["([a-z]+)", "[^"]+"\]', self.JS[self.JS.index("const STEPS"):self.JS.index("const VIEW")]):
            self.assertIn(f'"pf.step-{s}": [', tips, s)

    @unittest.skipUnless(shutil.which("node"), "node isn't installed")
    def test_lengths_as_people_type_them(self):
        js = self.JS
        body = js[js.index("  function eighths(m) {"):js.index("  const typed = v")]
        cases = ["158 3/8", "158.4", "13' 2 3/8\"", "13 ft 2 in", "13'", "3/8", "12-1/2", "", "abc", "1/0", "13\u2032 2\u2033", "-2"]
        code = (f"const IN=0.0254;{body}\nprocess.stdout.write(JSON.stringify([{json.dumps(cases)}.map(s=>{{const v=readInches(s);"
                "return typeof v==='number'&&!Number.isFinite(v)?'NaN':v}), [158.36,0.13,157.99,12].map(v=>eighths(v*IN))]))")
        out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
        self.assertEqual(out[0], [158.375, 158.4, 158.375, 158, 156, 0.375, 12.5, "", "NaN", "NaN", 158, -2])
        self.assertEqual(out[1], ["158 3/8", "1/8", "158", "12"])


class AuditFixes(unittest.TestCase):
    """Bugs the 12-24 review of the calibration and log tools found."""

    def test_a_right_mount_swept_at_two_spots_is_still_right(self):
        def spin(x, y):
            return [([x, y, 6.0 * i], [x, y, 6.0 * i]) for i in range(60)]
        both = spin(2.0, 2.0) + spin(4.0, 4.5)
        self.assertTrue(newfield.mount_check(both, spots=[60, 60])["ok"])
        swing = [(o, [v[0] + 0.05 * math.cos(math.radians(o[2])), v[1] + 0.05 * math.sin(math.radians(o[2])), v[2]]) for o, v in both]
        r = newfield.mount_check(swing, spots=[60, 60])
        self.assertFalse(r["ok"])
        self.assertAlmostEqual(r["spread_cm"], 5.0, places=1)
        self.assertIn('spots=[w["poses"] for w in NEWFIELD["sweeps"]]', read("server.py"))

    SPOTS = [{"side": "front", "distance_m": d, "lateral_m": s, "height_m": 0.6, "tag_id": 7} for d, s in ((2.0, 0.0), (1.5, 0.5), (2.6, -0.4))]
    MOUNT = (0.28, -0.12, 0.52, 0.0, -18.0, 8.0)

    def test_one_mistaped_camera_spot_is_left_out_by_name(self):
        spots = plant.camera_sightings(self.MOUNT, self.SPOTS)
        spots[1]["distance_m"] += 0.30
        r = camcal.solve("front", spots)
        self.assertTrue(any("Spot 2 is left out" in f["title"] for f in r["findings"]))
        self.assertAlmostEqual(r["result"]["x"], self.MOUNT[0], delta=0.012)
        self.assertIsNotNone(r["edit"])
        self.assertEqual(r["spread"]["spots"], 2)

    def test_spots_that_all_disagree_or_just_one_cant_be_saved(self):
        spots = plant.camera_sightings(self.MOUNT, self.SPOTS)
        spots[1]["distance_m"] += 0.30
        spots[2]["distance_m"] -= 0.25
        r = camcal.solve("front", spots)
        self.assertIsNone(r["edit"])
        self.assertTrue(any(f["level"] == "error" for f in r["findings"]))
        one = camcal.solve("front", plant.camera_sightings(self.MOUNT, self.SPOTS[:1]))
        self.assertIsNone(one["edit"])
        self.assertTrue(any("One more spot" in f["title"] for f in one["findings"]))

    def test_one_brownout_in_both_logs_counts_once(self):
        m = {"name": "m1", "label": "Q1", "events": [{"t": 9.0, "when": "0:09", "level": "error", "kind": "brownout", "text": "Brownout"}]}
        ds = {"name": "ds1", "brownouts": 1, "min_volts": 6.6, "drops": []}

        def count(match, session):
            got = [x for x in postmatch.issues([match], [session]) if x["kind"] == "brownout"]
            return sum(got[0]["counts"]) if got else 0
        self.assertEqual(count(m, ds), 1)
        self.assertEqual(count(m, dict(ds, brownouts=3)), 3)       # what the match log missed still counts
        self.assertEqual(count(dict(m, events=[]), ds), 1)

    def test_the_program_freezing_is_not_the_link_dropping(self):
        m = {"name": "m1", "label": "Q1", "events": []}
        ds = {"name": "ds1", "brownouts": 0, "drops": [],
              "stalls": [{"at_s": 31.0, "length_s": 0.08, "while_enabled": True},
                         {"at_s": 40.0, "length_s": 1.0, "while_enabled": False}]}
        got = {x["kind"]: x for x in postmatch.issues([m], [ds])}
        self.assertNotIn("ds_drop", got)
        self.assertEqual((got["ds_stall"]["title"], got["ds_stall"]["level"], sum(got["ds_stall"]["counts"])),
                         ("The robot program froze for a moment", "warn", 1), "disabled, it is not counted")
        self.assertIn("still heard the roboRIO", got["ds_stall"]["evidence"][0]["items"][0]["text"])
        self.assertNotIn("ds_stall", {x["kind"] for x in postmatch.issues([m], [dict(ds, stalls=[])])})
        # What the session says about them comes first, so it shows however many stalls follow.
        clues = {"rhythm": {"period_s": 7.7, "count": 55}, "traced": 50, "step": {"name": "robotPeriodic()", "ms": 70},
                 "scheduler": None}
        got = {x["kind"]: x for x in postmatch.issues([m], [dict(ds, stall_clues=clues)])}
        first = got["ds_stall"]["evidence"][0]["items"][0]["text"]
        self.assertIn("55 of them came 7.7 s apart", first)
        self.assertIn("robotPeriodic() took 70 ms typically", first)
        self.assertEqual(sum(got["ds_stall"]["counts"]), 1, "the clue is not one more stall")

    def test_a_full_roborio_and_no_match_log(self):
        m = {"name": "m1", "label": "Q1", "events": []}
        ds = {"name": "ds1", "brownouts": 0, "drops": [], "stalls": [],
              "rio": {"disk_mb": 8.0, "no_log_kept": True, "rev_internal": True, "rev_stopped": False}}
        got = {x["kind"]: x for x in postmatch.issues([m], [ds])}
        self.assertEqual((got["no_match_log"]["title"], got["no_match_log"]["level"]), ("The robot keeps no match log", "warn"))
        self.assertEqual(got["rio_storage"]["worst"], "lowest 8 MB free")
        self.assertIn("8 MB of storage free", got["rio_storage"]["evidence"][0]["items"][0]["text"])
        roomy = dict(ds, rio={"disk_mb": 300.0, "no_log_kept": False, "rev_internal": False, "rev_stopped": False})
        self.assertFalse({"no_match_log", "rio_storage"} & {x["kind"] for x in postmatch.issues([m], [roomy])})

    def test_a_2027_driver_station_log_is_matched_by_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, "a FIRST_DS.wpilog"), Path(tmp, "b FIRST_DS.wpilog")
            end = 1_800_000_000
            import os
            for p, t in ((a, end - 2000), (b, end + 30)):
                p.write_bytes(b"x")
                os.utime(p, (t, t))
            seen = []

            def summary(path):
                seen.append(os.path.basename(path))
                return {"name": os.path.basename(path), "heard_s": 100, "duration_s": 300}
            with mock.patch.object(postmatch.dslog, "first_ds_file_summary", summary):
                got = postmatch.ds_session_for({"mtime": end, "duration_s": 200}, [(str(a), None), (str(b), None)])
                self.assertEqual(got["name"], b.name)
                self.assertEqual(seen, [b.name])                    # one that ended before the match isn't even read
                self.assertIsNone(postmatch.ds_session_for({"mtime": end - 5000, "duration_s": 100}, [(str(b), None)]))


if __name__ == "__main__":
    unittest.main()
