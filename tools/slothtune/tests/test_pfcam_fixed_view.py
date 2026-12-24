"""Stuart 12-19: "make sure we have lens correction for the ceiling camera". Measurements undistort
their points through the lens model; the Camera step can also SHOW the picture lens-corrected."""
import os
import unittest

try:
    import cv2  # noqa: F401
    import numpy as np
    HAVE_CV = True
except ImportError:  # pragma: no cover - the section says how to install it
    HAVE_CV = False

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def _bend(points):
    """How far the line's center strays from its best straight line, in pixels (each column's middle,
    so the line's own thickness doesn't count)."""
    cols = {}
    for x, y in np.asarray(points, dtype=np.float64):
        cols.setdefault(int(round(x)), []).append(y)
    pts = np.array([[x, np.mean(v)] for x, v in cols.items()], dtype=np.float64)
    c = pts - pts.mean(axis=0)
    _, _, vt = np.linalg.svd(c, full_matrices=False)
    normal = vt[1]
    return float(np.abs(c @ normal).max())


@unittest.skipUnless(HAVE_CV, "OpenCV isn't installed")
class FixedViewTest(unittest.TestCase):
    def test_a_straight_floor_line_comes_out_straight(self):
        from slothtune import pfcam_cv as V
        lens, pose = V.PRACTICE_FISHEYE, V.practice_pose()
        w, h = lens["size"] if "size" in lens else (1920, 1080)
        # A straight line along the floor, near the edge of the picture where the lens bends most.
        world = [[x, 0.6, 0.0] for x in np.linspace(1.0, 15.5, 200)]
        px = np.asarray(V.project(lens, pose, world), dtype=np.float64).reshape(-1, 2)
        inside = (px[:, 0] > 2) & (px[:, 0] < w - 3) & (px[:, 1] > 2) & (px[:, 1] < h - 3)
        px = px[inside]
        self.assertGreater(len(px), 20)
        self.assertGreater(_bend(px), 30.0, "the lens bends the line in the raw picture")
        img = np.zeros((h, w, 3), np.uint8)
        cv2.polylines(img, [np.round(px).astype(np.int32).reshape(-1, 1, 2)], False, (255, 255, 255), 9)
        fixed = V.undistort_image(img, lens)
        ys, xs = np.nonzero(fixed[:, :, 0] > 40)
        self.assertGreater(len(xs), 2000)
        self.assertLess(_bend(np.column_stack([xs, ys])), 8.0, "straight again once corrected (about 4.6 px)")

    def test_the_maps_are_made_once(self):
        from slothtune import pfcam_cv as V
        a = V.undistort_maps(V.PRACTICE_LENS, (640, 360))
        b = V.undistort_maps(V.PRACTICE_LENS, (640, 360))
        self.assertIs(a, b)


class PageTest(unittest.TestCase):
    def test_the_camera_step_offers_it_once_calibrated(self):
        with open(os.path.join(WEB, "pfcam.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('step === "camera" && fixed && st.profile.lens ? "fixed" : viewOf(step)', js)
        self.assertIn('id="pf-fixed"', js)
        with open(os.path.join(os.path.dirname(WEB), "pfcam_api.py"), encoding="utf-8") as fh:
            self.assertIn('if view == "fixed":', fh.read())


if __name__ == "__main__":
    unittest.main()
