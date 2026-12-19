"""Decision 352 (Stuart 12-19): will a camera cover our practice field from the ceiling?"""
import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class CoverageTest(unittest.TestCase):
    def run_js(self, body):
        js = ("global.window={}; global.document={addEventListener(){},querySelector(){return null}};"
              "global.localStorage={getItem(){return null},setItem(){}}; global.App={on(){},api(){}};"
              "global.$=()=>null; global.$$=()=>[]; global.esc=s=>String(s);"
              "const PF=eval(require('fs').readFileSync(process.argv[1],'utf8')+';PFCam');" + body)
        out = subprocess.run(["node", "-e", js, os.path.join(WEB, "pfcam.js")], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_a_lifecam_over_our_field(self):
        # Microsoft's 68.5 deg diagonal at 1280 x 720 is 61.4 x 36.9 deg; our field about 37 x 27 ft.
        r = self.run_js("console.log(JSON.stringify([12, 44].map(c => PF.coverage({fov: 68.5, kind: 'diag', w: 1280, h: 720,"
                        " ceil_ft: c, tag_ft: 2, field_l_ft: 37, field_w_ft: 27, tag_in: 8}))))")
        low, high = r
        self.assertAlmostEqual(low["hfov"], 61.4, places=1)
        self.assertAlmostEqual(low["vfov"], 36.9, places=1)
        self.assertFalse(low["covers"])
        self.assertAlmostEqual(low["needFt"], 42.4, places=1)       # 40.4 ft above 2 ft tags
        self.assertEqual(low["cams"], 20)                           # 11.9 x 6.7 ft each at 12 ft
        self.assertAlmostEqual(low["tagPxAtNeed"], 17.8, places=1)  # under the 20 px it needs
        self.assertTrue(high["covers"])

    def test_across_and_bad_input(self):
        r = self.run_js("console.log(JSON.stringify([PF.coverage({fov: 120, kind: 'horiz', w: 1920, h: 1080, ceil_ft: 20,"
                        " tag_ft: 2, field_l_ft: 37, field_w_ft: 27, tag_in: 8}), PF.coverage({fov: 90, kind: 'diag', w: 1280,"
                        " h: 720, ceil_ft: 2, tag_ft: 2, field_l_ft: 37, field_w_ft: 27, tag_in: 8})]))")
        wide, bad = r
        self.assertAlmostEqual(wide["hfov"], 120.0, places=6)
        self.assertTrue(wide["covers"])
        self.assertIsNone(bad, "the ceiling must be above the tags")


    def test_a_fisheye_sees_less_floor_than_a_standard_lens_of_the_same_angle(self):
        # 130 deg diagonal, 4:3: a fisheye spreads the angle itself, 104 x 78 deg; a standard lens 119.5 x 104.3.
        r = self.run_js("console.log(JSON.stringify(['fisheye', 'standard'].map(l => PF.coverage({fov: 130, kind: 'diag',"
                        " lens: l, w: 1600, h: 1200, ceil_ft: 12, tag_ft: 2, field_l_ft: 37, field_w_ft: 27, tag_in: 8}))))")
        fish, std = r
        self.assertAlmostEqual(fish["hfov"], 104.0, places=6)
        self.assertAlmostEqual(fish["vfov"], 78.0, places=6)
        self.assertAlmostEqual(fish["needFt"], 18.7, places=1)
        self.assertAlmostEqual(std["needFt"], 12.8, places=1)
        self.assertFalse(fish["covers"])
        # The far corner of a fisheye's picture has fewer pixels per inch than its middle.
        self.assertLess(fish["tagPx"], 0.6 * (1600 / 2) / (52 * 3.14159265 / 180) / (10 * 12) * 8)


if __name__ == "__main__":
    unittest.main()
