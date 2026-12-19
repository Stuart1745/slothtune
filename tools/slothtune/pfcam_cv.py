"""Decision 329, the pictures: the practice field camera's lens, where it hangs over the field, the floor
targets and element markers it sees, and synthetic frames with a known answer.

OpenCV (``cv2``, with its AprilTag 36h11 and ChArUco detectors) and numpy are imported only when this is
used, so the rest of Sloth Tune starts without them (``missing()`` says how to install them).

Conventions: a camera's ``lens`` is ``{"model": "pinhole" | "fisheye", "K": 3x3, "D": [...], "size": [w, h]}``
(pinhole: OpenCV's k1 k2 p1 p2 k3; fisheye: the equidistant model's k1-k4). A camera ``pose`` is
``{"rvec", "tvec"}``: field to camera, as OpenCV's solvePnP gives it. Field frame as WPILib's (x from
the blue wall, y left, z up), meters.
"""

from __future__ import annotations

import math

from . import pfcam

INSTALL = "py -3.12 -m pip install -r tools/requirements.txt"


def missing():
    """None when OpenCV and numpy load; else what to tell a person (and how to install them)."""
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
    except ImportError as e:
        return (f"The practice field camera needs OpenCV ({e.name or 'cv2'} isn't installed). From the repository "
                f"folder, run:  {INSTALL}  then restart Sloth Tune.")
    if not hasattr(__import__("cv2"), "aruco"):
        return "This OpenCV has no AprilTag detector (cv2.aruco): install opencv-python 4.8 or newer.  " + INSTALL
    return None


def _cv():
    import cv2
    import numpy as np
    return cv2, np


# ---------------------------------------------------------------------------- the lens model

def K_of(lens):
    _, np = _cv()
    return np.array(lens["K"], dtype=np.float64).reshape(3, 3)


def D_of(lens):
    _, np = _cv()
    return np.array(lens["D"], dtype=np.float64).reshape(-1, 1)


# Stuart 12-19 ("lens correction for the ceiling camera"): the picture with the lens's bend taken out.
# Every measurement already undistorts its points (undistort_points); this is for people to look at.
_FIX_MAPS = {}


def undistort_maps(lens, size, keep=0.0):
    """Maps that take the lens's bend out of a ``size`` (w, h) picture, kept for reuse. ``keep`` 0 (the
    default) crops to the part that fills the frame. Keeping more is no use to look at: on a fisheye the
    whole picture shrinks to the middle, and an ordinary lens's model folds back on itself past its
    edges (a straight test line went 140-230 px crooked at keep 0.5-1, 4 px at 0)."""
    cv2, np = _cv()
    w, h = int(size[0]), int(size[1])
    key = (lens["model"], tuple(map(float, np.ravel(lens["K"]))), tuple(map(float, np.ravel(lens["D"]))), w, h, keep)
    got = _FIX_MAPS.get(key)
    if got is not None:
        return got
    K, D = K_of(lens), D_of(lens)
    lw, lh = (lens.get("size") or [w, h])
    if (lw, lh) != (w, h):      # calibrated at another size: scale the focal lengths and center to this one
        K = K.copy()
        K[0, :] *= w / float(lw)
        K[1, :] *= h / float(lh)
    if lens["model"] == "fisheye":
        newK = cv2.fisheye.estimateNewCameraMatrixForUndistortRectify(K, D, (w, h), np.eye(3), balance=keep)
        maps = cv2.fisheye.initUndistortRectifyMap(K, D, np.eye(3), newK, (w, h), cv2.CV_16SC2)
    else:
        newK, _ = cv2.getOptimalNewCameraMatrix(K, D, (w, h), keep, (w, h))
        maps = cv2.initUndistortRectifyMap(K, D, None, newK, (w, h), cv2.CV_16SC2)
    if len(_FIX_MAPS) > 8:
        _FIX_MAPS.clear()
    _FIX_MAPS[key] = maps
    return maps


def undistort_image(img, lens, keep=0.0):
    """The picture with the lens's bend taken out (see :func:`undistort_maps`)."""
    cv2, _ = _cv()
    h, w = img.shape[:2]
    m1, m2 = undistort_maps(lens, (w, h), keep)
    return cv2.remap(img, m1, m2, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)


def _crit(cv2, n=100):
    return (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, n, 1e-12)


def normalized(lens, px):
    """Pixels (N, 2) to normalized image coordinates (x/z, y/z), the lens's distortion taken out."""
    cv2, np = _cv()
    p = np.asarray(px, dtype=np.float64).reshape(-1, 1, 2)
    if not len(p):
        return np.zeros((0, 2))
    K, D = K_of(lens), D_of(lens)
    if lens["model"] == "fisheye":
        try:
            out = cv2.fisheye.undistortPoints(p, K, D, criteria=_crit(cv2))
        except TypeError:
            out = cv2.fisheye.undistortPoints(p, K, D)
    elif hasattr(cv2, "undistortPointsIter"):
        out = cv2.undistortPointsIter(p, K, D, None, None, _crit(cv2))
    else:
        out = cv2.undistortPoints(p, K, D, criteria=_crit(cv2))
    return out.reshape(-1, 2)


def project(lens, pose, pts):
    """Field points (N, 3) to pixels (N, 2) through a camera at ``pose``."""
    cv2, np = _cv()
    P = np.asarray(pts, dtype=np.float64).reshape(-1, 1, 3)
    rv, tv = (np.asarray(pose[k], dtype=np.float64).reshape(3, 1) for k in ("rvec", "tvec"))
    if lens["model"] == "fisheye":
        out, _ = cv2.fisheye.projectPoints(P, rv, tv, K_of(lens), D_of(lens))
    else:
        out, _ = cv2.projectPoints(P, rv, tv, K_of(lens), D_of(lens))
    return out.reshape(-1, 2)


def rot(pose):
    cv2, np = _cv()
    R, _ = cv2.Rodrigues(np.asarray(pose["rvec"], dtype=np.float64).reshape(3, 1))
    return R, np.asarray(pose["tvec"], dtype=np.float64).reshape(3)


def camera_center(pose):
    R, t = rot(pose)
    return -R.T @ t


def to_plane(lens, pose, px, z=0.0):
    """Pixels (N, 2) to where their rays meet the horizontal plane at height ``z``: field (x, y)."""
    _, np = _cv()
    n = normalized(lens, px)
    R, t = rot(pose)
    C = -R.T @ t
    d = (R.T @ np.column_stack([n, np.ones(len(n))]).T).T
    s = (z - C[2]) / d[:, 2]
    return C[:2] + d[:, :2] * s[:, None]


def mount(pose):
    """Where the camera hangs: its height, how far it tilts from straight down, and the floor point
    straight below it (meters, degrees)."""
    _, np = _cv()
    R, t = rot(pose)
    C = -R.T @ t
    axis = R.T @ np.array([0.0, 0.0, 1.0])
    tilt = math.degrees(math.acos(max(-1.0, min(1.0, -axis[2]))))
    return {"height_m": float(C[2]), "tilt_deg": tilt, "x": float(C[0]), "y": float(C[1])}


def m_per_px(lens, pose, xy, z=0.0):
    """How much floor one pixel covers at field point ``xy`` (the coarser way): meters."""
    _, np = _cv()
    e = 0.01
    p = project(lens, pose, [[xy[0], xy[1], z], [xy[0] + e, xy[1], z], [xy[0], xy[1] + e, z]])
    a, b = np.linalg.norm(p[1] - p[0]), np.linalg.norm(p[2] - p[0])
    return e / max(1e-9, min(a, b))


# ---------------------------------------------------------------------------- tags

def dictionary():
    cv2, _ = _cv()
    return cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)


DETECT_DEFAULT = {"decimate": 1, "blur": 0.0, "min_px": 16, "mask": True, "mask_margin_m": 0.9}
DETECT_BOUNDS = {"decimate": (1, 4), "blur": (0.0, 3.0), "min_px": (8, 80), "mask_margin_m": (0.0, 3.0)}


def detect_settings(d):
    out = dict(DETECT_DEFAULT)
    for k, v in (d or {}).items():
        if k == "mask":
            out[k] = bool(v)
        elif k in DETECT_BOUNDS and isinstance(v, (int, float)) and not isinstance(v, bool):
            lo, hi = DETECT_BOUNDS[k]
            out[k] = type(DETECT_DEFAULT[k])(min(hi, max(lo, v)))
    return out


def gray(img):
    cv2, _ = _cv()
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def detect_tags(img, settings=None, ids=None, mask=None):
    """Every AprilTag 36h11 in a picture: [{"id", "corners" (4, 2) pixels, "side_px"}]. ``settings``:
    decimate (look at a picture this many times smaller, for speed; the corners are refined on the
    whole one), blur (a Gaussian blur's sigma, px, against noise), min_px (smaller tags aren't
    trusted). ``ids``: keep only these. ``mask``: a polygon (pixels) outside which nothing counts."""
    cv2, np = _cv()
    s = detect_settings(settings)
    g = gray(img)
    work = g
    if s["blur"] > 0:
        work = cv2.GaussianBlur(work, (0, 0), s["blur"])
    dec = int(s["decimate"])
    small = cv2.resize(work, (work.shape[1] // dec, work.shape[0] // dec), interpolation=cv2.INTER_AREA) if dec > 1 else work
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_NONE
    p.minMarkerPerimeterRate = max(0.005, 0.8 * 4 * s["min_px"] / dec / max(small.shape))
    corners, got, _ = cv2.aruco.ArucoDetector(dictionary(), p).detectMarkers(small)
    out = []
    if got is None:
        return out
    poly = None if mask is None else np.asarray(mask, dtype=np.float32).reshape(-1, 1, 2)
    for c, i in zip(corners, got.reshape(-1)):
        i = int(i)
        if ids is not None and i not in ids:
            continue
        c = c.reshape(4, 2).astype(np.float32) * dec
        side = float(np.mean([np.linalg.norm(c[k] - c[(k + 1) % 4]) for k in range(4)]))
        if side < s["min_px"]:
            continue
        win = max(2, min(8, int(side / 10)))
        c = cv2.cornerSubPix(g, c.reshape(-1, 1, 2), (win, win), (-1, -1), _crit(cv2, 40)).reshape(4, 2)
        if poly is not None and cv2.pointPolygonTest(poly, (float(c[:, 0].mean()), float(c[:, 1].mean())), False) < 0:
            continue
        out.append({"id": i, "corners": c.astype(float), "side_px": side})
    return out


def _diag_center(q):
    """Where a square's diagonals cross, from its four corners (N=4, 2): its center, exactly, in any
    straight-line picture of it."""
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = q
    d = (x1 - x3) * (y2 - y4) - (y1 - y3) * (x2 - x4)
    if abs(d) < 1e-12:
        return (sum(p[0] for p in q) / 4, sum(p[1] for p in q) / 4)
    a, b = x1 * y3 - y1 * x3, x2 * y4 - y2 * x4
    return ((a * (x2 - x4) - (x1 - x3) * b) / d, (a * (y2 - y4) - (y1 - y3) * b) / d)


def tag_center_norm(lens, corners):
    """A tag's center in normalized (distortion-free) coordinates: where its diagonals cross."""
    n = normalized(lens, corners)
    return _diag_center([tuple(p) for p in n])


def average_tags(frames_tags, lens=None):
    """Several frames' detections of a still scene, averaged per tag: steadier corners, and how many
    frames saw each one."""
    _, np = _cv()
    acc = {}
    for tags in frames_tags:
        for t in tags:
            acc.setdefault(t["id"], []).append(t["corners"])
    out = []
    for i, cs in sorted(acc.items()):
        c = np.mean(np.stack(cs), axis=0)
        out.append({"id": i, "corners": c, "frames": len(cs),
                    "side_px": float(np.mean([np.linalg.norm(c[k] - c[(k + 1) % 4]) for k in range(4)]))})
    return out


def tag_on_plane(lens, pose, corners, z=0.0):
    """A flat tag's pose on a horizontal plane from its corners: (x, y, yaw deg), yaw the way its top
    edge faces (a printed sheet's "up", where its words are)."""
    _, np = _cv()
    c = to_plane(lens, pose, corners, z)
    x, y = c.mean(axis=0)
    up = (c[0] + c[1]) / 2 - (c[3] + c[2]) / 2
    return (float(x), float(y), math.degrees(math.atan2(up[1], up[0])))


# ---------------------------------------------------------------------------- C1: the lens

def board(kind="letter", ruler_mm=pfcam.RULER_MM):
    """The ChArUco board of a printed size, as printed: a printer that scaled it (the 100 mm ruler
    measured ``ruler_mm``) scales every square the same."""
    cv2, np = _cv()
    b = pfcam.BOARDS[kind]
    k = (ruler_mm or pfcam.RULER_MM) / pfcam.RULER_MM
    cols, rows = b["squares"]
    n = (cols * rows) // 2
    return cv2.aruco.CharucoBoard((cols, rows), b["square_mm"] * k / 1000.0, b["marker_mm"] * k / 1000.0, dictionary(),
                                  np.arange(pfcam.BOARD_FIRST_ID, pfcam.BOARD_FIRST_ID + n))


def detect_board(img, brd):
    """The board's inner corners in a picture: (corners (N, 2), ids (N,)), or None when too few show."""
    cv2, np = _cv()
    cd = cv2.aruco.CharucoDetector(brd)
    cc, ci, _, _ = cd.detectBoard(gray(img))
    if ci is None or len(ci) < 6:
        return None
    return cc.reshape(-1, 2).astype(float), ci.reshape(-1).astype(int)


def view_points(brd, corners, ids):
    """(object points (N, 3), image points (N, 2)) for one view of the board."""
    _, np = _cv()
    obj = brd.getChessboardCorners()[np.asarray(ids, dtype=int)]
    return np.asarray(obj, dtype=np.float64), np.asarray(corners, dtype=np.float64)


AREAS = [["top left", "top", "top right"], ["left", "middle", "right"], ["bottom left", "bottom", "bottom right"]]
CELL_CORNERS = 15       # corners a ninth of the picture needs, over every view, to count as covered
MIN_VIEWS = 10
MIN_TILTED = 4
TILT = 0.12             # a view whose far edge is this much shorter than its near one is tilted


def tilt_of(brd, corners, ids):
    """How tilted the board is in a view: how unequal its opposite edges look (0 square-on)."""
    cv2, np = _cv()
    obj, img = view_points(brd, corners, ids)
    if len(obj) < 4:
        return 0.0
    H, _ = cv2.findHomography(obj[:, :2], img, 0)
    if H is None:
        return 0.0
    w, h = brd.getChessboardSize()
    s = brd.getSquareLength()
    q = cv2.perspectiveTransform(np.array([[[0, 0], [w * s, 0], [w * s, h * s], [0, h * s]]], dtype=np.float64), H)[0]
    e = [np.linalg.norm(q[(k + 1) % 4] - q[k]) for k in range(4)]
    return float(max(abs(1 - e[0] / e[2]), abs(1 - e[1] / e[3])))


def coverage(views, size):
    """How well the views cover the picture: corners in each ninth, tilted views, and where to hold the
    board next, in words. ``views``: [{"corners", "ids", "tilt"}]."""
    w, h = size
    cells = [[0] * 3 for _ in range(3)]
    for v in views:
        for x, y in v["corners"]:
            cells[min(2, max(0, int(3 * y / h)))][min(2, max(0, int(3 * x / w)))] += 1
    tilted = sum(1 for v in views if v.get("tilt", 0) >= TILT)
    empty = [(cells[r][c], r, c) for r in range(3) for c in range(3) if cells[r][c] < CELL_CORNERS]
    # corners of the picture first: the lens bends most there, and they are the easiest to miss
    empty.sort(key=lambda e: (e[0], 0 if (e[1] != 1 and e[2] != 1) else 1))
    if empty:
        _, r, c = empty[0]
        nxt = f"Hold it next in the {AREAS[r][c]} of the picture, flat to the camera."
    elif tilted < MIN_TILTED:
        nxt = ("Now tilt it: about 30 degrees, one edge further from the camera than the other. "
               f"{MIN_TILTED - tilted} more tilted view{'s' if MIN_TILTED - tilted > 1 else ''}, in different parts of the picture.")
    elif len(views) < MIN_VIEWS:
        nxt = f"{MIN_VIEWS - len(views)} more view{'s' if MIN_VIEWS - len(views) > 1 else ''}, anywhere, nearer and further."
    else:
        nxt = "Enough views: press Fit."
    return {"cells": cells, "tilted": tilted, "views": len(views), "next": nxt,
            "done": not empty and tilted >= MIN_TILTED and len(views) >= MIN_VIEWS}


def _errors(lens, objs, imgs, rvecs, tvecs):
    _, np = _cv()
    out = []
    for o, i, r, t in zip(objs, imgs, rvecs, tvecs):
        p = project(lens, {"rvec": np.asarray(r).reshape(3), "tvec": np.asarray(t).reshape(3)}, o)
        out.append(float(np.sqrt(np.mean(np.sum((p - i) ** 2, axis=1)))))
    return out


def _rms(per_view, objs):
    n = sum(len(o) for o in objs)
    return math.sqrt(sum(e * e * len(o) for e, o in zip(per_view, objs)) / max(1, n))


def fit_lens(brd, views, size):
    """Fits both lens models to the views and recommends the one with the smaller error.
    {"pinhole": lens or None, "fisheye": lens or None, "pick", "why_not": [...] (when the pick is over
    pfcam.LENS_GOOD_PX), "worst": [(view index, px)]}. Each lens has rms_px and per_view px."""
    cv2, np = _cv()
    objs, imgs = [], []
    for v in views:
        o, i = view_points(brd, v["corners"], v["ids"])
        objs.append(o.astype(np.float32))
        imgs.append(i.astype(np.float32))
    out = {"pinhole": None, "fisheye": None, "errors": {}}
    w, h = size
    try:
        _, K, D, rv, tv = cv2.calibrateCamera(objs, imgs, (w, h), None, None, criteria=_crit(cv2, 200))
        lens = {"model": "pinhole", "K": K.tolist(), "D": D.reshape(-1).tolist(), "size": [w, h]}
        pv = _errors(lens, objs, imgs, rv, tv)
        out["pinhole"] = dict(lens, rms_px=_rms(pv, objs), per_view=pv)
    except cv2.error as e:
        out["errors"]["pinhole"] = str(e).strip().splitlines()[-1][:200]
    try:
        fo = [o.reshape(-1, 1, 3).astype(np.float64) for o in objs]
        fi = [i.reshape(-1, 1, 2).astype(np.float64) for i in imgs]
        K0 = np.array([[w / 2.0, 0, w / 2.0], [0, w / 2.0, h / 2.0], [0, 0, 1]])
        if out["pinhole"]:
            K0 = np.array(out["pinhole"]["K"])
        flags = cv2.fisheye.CALIB_RECOMPUTE_EXTRINSIC | cv2.fisheye.CALIB_FIX_SKEW | cv2.fisheye.CALIB_USE_INTRINSIC_GUESS
        _, K, D, rv, tv = cv2.fisheye.calibrate(fo, fi, (w, h), K0, np.zeros((4, 1)), flags=flags, criteria=_crit(cv2, 200))
        lens = {"model": "fisheye", "K": K.tolist(), "D": D.reshape(-1).tolist(), "size": [w, h]}
        pv = _errors(lens, objs, imgs, rv, tv)
        out["fisheye"] = dict(lens, rms_px=_rms(pv, objs), per_view=pv)
    except cv2.error as e:
        out["errors"]["fisheye"] = str(e).strip().splitlines()[-1][:200]
    fits = [m for m in ("pinhole", "fisheye") if out[m]]
    if not fits:
        out["pick"] = None
        out["why_not"] = ["Neither lens model could be fitted to these views: take more views, the whole board sharp in each."]
        return out
    pick = min(fits, key=lambda m: out[m]["rms_px"])
    out["pick"] = pick
    best = out[pick]
    pv = best["per_view"]
    med = sorted(pv)[len(pv) // 2]
    out["worst"] = sorted(((i, e) for i, e in enumerate(pv) if e > max(2 * med, pfcam.LENS_GOOD_PX)), key=lambda x: -x[1])[:3]
    why = []
    if best["rms_px"] >= pfcam.LENS_GOOD_PX:
        cov = coverage(views, size)
        if out["worst"]:
            why.append("Some views disagree with the rest (" + ", ".join(f"view {i + 1}: {e:.2f} px" for i, e in out["worst"])
                       + "): the board moved or was blurred while it was taken. Remove them and fit again.")
        if not cov["done"]:
            why.append("The views don't cover the picture yet: " + cov["next"])
        if not why:
            why.append("Every view is about as far off: the board isn't flat (tape it to something stiff), or the camera's "
                       "focus or exposure changed while taking them (set both to manual).")
    out["why_not"] = why
    return out


# ---------------------------------------------------------------------------- C2: over the field

def solve_floor(lens, seen):
    """Where the camera hangs over the field, from floor targets on known marks. ``seen``: [{"id",
    "corners", "mark": {"id", "x", "y", "name"}}] (four or more). Returns {"pose", "mount", "targets":
    [{"id", "mark", "off_m", "loo_m"}], "rms_m"} or {"error"}. Each target's off_m is how far the fitted
    camera puts it from its mark; loo_m (five or more targets) is the same with that target left out
    of the fit, which a moved or misplaced target can't hide from."""
    cv2, np = _cv()
    if len(seen) < 4:
        return {"error": f"{len(seen)} floor target{'s' if len(seen) != 1 else ''} on a mark: four or more are needed, five or six is better."}
    obj = np.array([[s["mark"]["x"], s["mark"]["y"], 0.0] for s in seen])
    nrm = np.array([tag_center_norm(lens, s["corners"]) for s in seen])
    if len({(round(o[0], 2), round(o[1], 2)) for o in obj}) < len(obj):
        return {"error": "Two targets are on the same mark: each target goes on its own mark."}

    def fit(idx, init=None):
        o, n = obj[idx], nrm[idx]
        if init is not None:
            # left-one-out: start from the whole fit (four points alone can flip to the mirror answer)
            rv, tv = (np.array(init[k], dtype=np.float64).reshape(3, 1) for k in ("rvec", "tvec"))
        else:
            try:
                ok, rv, tv = cv2.solvePnP(o, n, np.eye(3), None, flags=cv2.SOLVEPNP_IPPE)
            except cv2.error:
                ok = False
            if not ok:
                ok, rv, tv = cv2.solvePnP(o, n, np.eye(3), None, flags=cv2.SOLVEPNP_ITERATIVE)
            if not ok:
                return None
        rv, tv = cv2.solvePnPRefineLM(o, n, np.eye(3), None, rv, tv, _crit(cv2, 100))
        return {"rvec": rv.reshape(3).tolist(), "tvec": tv.reshape(3).tolist()}

    def floor_xy(pose, n):
        R, t = rot(pose)
        C = -R.T @ t
        d = R.T @ np.array([n[0], n[1], 1.0])
        s = -C[2] / d[2]
        return C[:2] + d[:2] * s

    pose = fit(list(range(len(seen))))
    if pose is None or camera_center(pose)[2] <= 0:
        return {"error": "The targets don't fit one camera: check each one is on the mark picked for it."}
    rows = []
    for k, s in enumerate(seen):
        xy = floor_xy(pose, nrm[k])
        off = float(np.hypot(*(xy - obj[k, :2])))
        loo = None
        if len(seen) >= 5:
            p2 = fit([j for j in range(len(seen)) if j != k], pose)
            if p2 is not None:
                loo = float(np.hypot(*(floor_xy(p2, nrm[k]) - obj[k, :2])))
        rows.append({"id": s["id"], "mark": s["mark"]["id"], "name": s["mark"].get("name", ""), "off_m": off, "loo_m": loo,
                     "px": [float(v) for v in _diag_center([tuple(p) for p in s["corners"]])]})
    rms = math.sqrt(sum(r["off_m"] ** 2 for r in rows) / len(rows))
    return {"pose": pose, "mount": mount(pose), "targets": rows, "rms_m": rms, "n": len(rows)}


def floor_accuracy(lens, pose, area, rms_m=None):
    """The camera's measured accuracy on the floor (3a): the lens's own error turned into floor distance
    at the worst corner of the practice area, or the floor fit's own leftover, whichever is larger;
    and what that means for an element marker's angle. ``area``: (x0, x1, y0, y1)."""
    worst = 0.0
    x0, x1, y0, y1 = area
    for xy in ((x0, y0), (x0, y1), (x1, y0), (x1, y1), ((x0 + x1) / 2, (y0 + y1) / 2)):
        try:
            worst = max(worst, m_per_px(lens, pose, xy))
        except Exception:  # noqa: BLE001 - a corner behind the camera: skip it
            continue
    lens_m = (lens.get("rms_px") or 0.0) * worst
    floor_m = max(lens_m, rms_m or 0.0)
    # one large marker's own angle, read where the camera sees best (its middle): what an element's turn
    # can be checked to (two markers on one element do better)
    mid = (lens.get("rms_px") or 0.0) * m_per_px(lens, pose, ((x0 + x1) / 2, (y0 + y1) / 2))
    yaw = math.degrees(max(mid, rms_m or 0.0) / (pfcam.MARKER_TAG_IN * pfcam.IN))
    return {"floor_m": floor_m, "yaw_deg": yaw, "lens_m": lens_m, "fit_m": rms_m, "m_per_px": worst}


# ---------------------------------------------------------------------------- C3: the session check

def session_check(lens, pose, saved, now_tags, moved_m, target_m):
    """Did the camera move since it was calibrated? ``saved``: the floor targets as C2 saw them ([{"id",
    "px"}]); ``now_tags``: what the camera sees now. Compares where each target lands on the floor
    then and now: all shifted alike is the camera; one alone is that target."""
    _, np = _cv()
    now = {t["id"]: _diag_center([tuple(p) for p in t["corners"]]) for t in now_tags}
    rows = []
    for s in saved:
        if s["id"] not in now:
            continue
        a = to_plane(lens, pose, [s["px"]])[0]
        b = to_plane(lens, pose, [now[s["id"]]])[0]
        rows.append({"id": s["id"], "mark": s.get("mark"), "shift_m": float(np.hypot(*(b - a))),
                     "shift_px": float(np.hypot(now[s["id"]][0] - s["px"][0], now[s["id"]][1] - s["px"][1]))})
    if len(rows) < 3:
        return {"ok": False, "verdict": "unseen", "rows": rows,
                "words": f"Only {len(rows)} of the {len(saved)} floor targets are in view: put at least three back on their marks."}
    shifts = sorted(r["shift_m"] for r in rows)
    med = shifts[len(shifts) // 2]
    lone = [r for r in rows if r["shift_m"] > target_m and r["shift_m"] > 3 * max(med, 1e-4)]
    if med > moved_m:
        return {"ok": False, "verdict": "moved", "rows": rows, "median_m": med,
                "words": f"The camera moved: the floor looks shifted by about {med / pfcam.IN:.1f} in. Calibrate step 3 again before trusting any measurement."}
    if lone:
        return {"ok": False, "verdict": "target", "rows": rows, "median_m": med,
                "words": "The camera is where it was, but " + ", ".join(f"target {r['id']} moved {r['shift_m'] / pfcam.IN:.1f} in" for r in lone)
                         + ": put it back on its mark."}
    return {"ok": True, "verdict": "steady", "rows": rows, "median_m": med,
            "words": f"The camera hasn't moved: {len(rows)} targets within {max(shifts) / pfcam.IN:.2f} in of where they were."}


# ---------------------------------------------------------------------------- A2: elements

def measure_elements(lens, pose, tags, elements, tol_m, tol_deg, noise_px=None, tag_m=None):
    """Each element whose marker sheets the camera sees: where it is, and the readout to put it where
    the official field has it. ``elements`` as pfcam.resolved gives them. With the lens's own error
    (``noise_px``) each row also says how well the camera can read it there: ``noise_m``, and
    ``noise_deg`` (one marker: from its own size, ``tag_m``; two or more: from how far apart they are)."""
    heights = {mk["id"]: float(mk.get("z", 0.0)) for e in elements for mk in e["markers"]}
    seen = {}
    for t in tags:
        if t["id"] in heights:
            seen[t["id"]] = tag_on_plane(lens, pose, t["corners"], heights[t["id"]])
    out = []
    for e in elements:
        found = pfcam.element_found(e, seen)
        row = {"id": e["id"], "name": e["name"], "alliance": e.get("alliance"), "official": e["official"],
               "markers": [mk["id"] for mk in e["markers"]], "seen": [mk["id"] for mk in e["markers"] if mk["id"] in seen]}
        if found is not None:
            row["found"] = found
            row.update(pfcam.readout(e["official"], found, tol_m, tol_deg))
            if noise_px:
                sig = noise_px * m_per_px(lens, pose, found[:2])
                locs = [pfcam.marker_local(mk, e.get("size", "large")) for mk in e["markers"] if mk["id"] in seen]
                span = max((math.hypot(a[0] - b[0], a[1] - b[1]) for a in locs for b in locs), default=0.0)
                row["noise_m"] = sig
                row["noise_deg"] = math.degrees(math.sqrt(2) * sig / span if span > 0.2 else sig / (tag_m or pfcam.MARKER_TAG_IN * pfcam.IN))
                if row["noise_deg"] > tol_deg / 2:
                    row["words"] = row["words"][:-1] + f" (this camera reads its turn to about {row['noise_deg']:.1f}°)."
        out.append(row)
    return out, seen


# ---------------------------------------------------------------------------- printed pictures

def tag_image(tag_id, px_per_cell=40):
    """One AprilTag 36h11, black square only (8 cells across), as a gray picture."""
    cv2, _ = _cv()
    return cv2.aruco.generateImageMarker(dictionary(), int(tag_id), 8 * px_per_cell, borderBits=1)


def board_image(kind, px_per_mm=8):
    cv2, _ = _cv()
    b = pfcam.BOARDS[kind]
    cols, rows = b["squares"]
    sq = int(round(b["square_mm"] * px_per_mm))
    return board(kind).generateImage((cols * sq, rows * sq), marginSize=0, borderBits=1)


def png(img):
    cv2, _ = _cv()
    ok, buf = cv2.imencode(".png", img)
    return buf.tobytes()


def jpeg(img, quality=80):
    cv2, _ = _cv()
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes()


# ---------------------------------------------------------------------------- synthetic frames
# Pictures with a known answer: what the tests (and the Practice camera) see. A plane with a picture on
# it is drawn through a camera by following each pixel's ray back to the plane.

_RAYS = {}


def _rays(lens, size, ss, step=4):
    """Every pixel's ray direction (normalized x/z, y/z) at ``ss`` samples a pixel, cached. The lens is
    undone exactly on a grid every ``step`` pixels and the smooth field between is interpolated (a
    thousandth of a pixel), 16 times fewer points to undistort."""
    cv2, np = _cv()
    key = (repr(lens["K"]), repr(lens["D"]), lens["model"], tuple(size), ss)
    if key not in _RAYS:
        w, h = size
        gx = np.arange(-step, w + 2 * step, step, dtype=np.float64)
        gy = np.arange(-step, h + 2 * step, step, dtype=np.float64)
        uu, vv = np.meshgrid(gx, gy)
        n = normalized(lens, np.column_stack([uu.ravel(), vv.ravel()])).reshape(len(gy), len(gx), 2)
        # where each output sample sits on that grid
        u = ((np.arange(w * ss) + 0.5) / ss - 0.5 - gx[0]) / step
        v = ((np.arange(h * ss) + 0.5) / ss - 0.5 - gy[0]) / step
        mu, mv = np.meshgrid(u.astype(np.float32), v.astype(np.float32))
        out = np.dstack([cv2.remap(n[..., k].astype(np.float32), mu, mv, cv2.INTER_CUBIC) for k in range(2)])
        if len(_RAYS) > 4:
            _RAYS.clear()
        _RAYS[key] = out.astype(np.float64)
    return _RAYS[key]


def _window(lens, pose, O, a, b, iw, ih, size, ss):
    """The rows and columns (at ``ss`` samples a pixel) a layer can cover: the box round its corners in
    the picture, or the whole picture when a corner is behind the camera or far outside it (a lens's
    distortion folds such points back in). None when it is plainly out of view."""
    _, np = _cv()
    w, h = size
    full = (0, h * ss, 0, w * ss)
    corners = [O + a * c + b * r for c, r in ((-0.5, -0.5), (iw, -0.5), (iw, ih), (-0.5, ih))]
    if iw * ih <= 16:          # a backdrop (two by two pixels standing for a big plane): everywhere
        return full
    R, t = rot(pose)
    if any((R @ c + t)[2] <= 0.05 for c in corners):
        return full
    try:
        px = project(lens, pose, corners)
    except Exception:  # noqa: BLE001
        return full
    if not np.all(np.isfinite(px)) or np.any(np.abs(px[:, 0] - w / 2) > w) or np.any(np.abs(px[:, 1] - h / 2) > h):
        return full
    x0, y0 = px.min(axis=0)
    x1, y1 = px.max(axis=0)
    if x1 < -4 or y1 < -4 or x0 > w + 4 or y0 > h + 4:
        return None
    m = 6
    return (max(0, int((y0 - m) * ss)), min(h * ss, int((y1 + m) * ss) + 1),
            max(0, int((x0 - m) * ss)), min(w * ss, int((x1 + m) * ss) + 1))


def render(lens, pose, layers, size=None, ss=2, background=96, noise=0.0, seed=1):
    """A camera's picture of flat ``layers``: each {"origin" (3,), "col" (3,), "row" (3,) (world meters
    per texture pixel along its columns and rows), "image" (gray)}. Nearer layers cover further ones."""
    cv2, np = _cv()
    size = size or lens["size"]
    n = _rays(lens, size, ss)
    R, t = rot(pose)
    C = -R.T @ t
    d = n[..., 0:1] * R.T[:, 0] + n[..., 1:2] * R.T[:, 1] + R.T[:, 2]
    H, W = n.shape[:2]
    out = np.full((H, W), float(background), dtype=np.float32)
    zbuf = np.full((H, W), np.inf)
    for L in layers:
        O, a, b = (np.asarray(L[k], dtype=np.float64) for k in ("origin", "col", "row"))
        img = L["image"]
        ih, iw = img.shape[:2]
        win = _window(lens, pose, O, a, b, iw, ih, size, ss)
        if win is None:
            continue
        r0, r1, c0, c1 = win
        dd = d[r0:r1, c0:c1]
        nrm = np.cross(a, b)
        den = dd @ nrm
        with np.errstate(divide="ignore", invalid="ignore"):
            s = ((O - C) @ nrm) / den
        P = C + dd * s[..., None] - O
        # texture coordinates: solve P = col * a + row * b in the plane
        G = np.array([[a @ a, a @ b], [a @ b, b @ b]])
        Gi = np.linalg.inv(G)
        pa, pb = P @ a, P @ b
        col = Gi[0, 0] * pa + Gi[0, 1] * pb
        row = Gi[1, 0] * pa + Gi[1, 1] * pb
        zb = zbuf[r0:r1, c0:c1]
        ok = (s > 0) & (col >= -0.5) & (col <= iw - 0.5) & (row >= -0.5) & (row <= ih - 0.5) & (s < zb)
        samp = cv2.remap(img.astype(np.float32), col.astype(np.float32), row.astype(np.float32), cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_REPLICATE)
        o = out[r0:r1, c0:c1]
        o[ok] = samp[ok]
        zb[ok] = s[ok]
    if ss > 1:
        out = cv2.resize(out, tuple(size), interpolation=cv2.INTER_AREA)
    if noise > 0:
        out = out + np.random.default_rng(seed).normal(0, noise, out.shape)
    return np.clip(out, 0, 255).astype(np.uint8)


def look_at(eye, target, up=(1.0, 0.0, 0.0)):
    """A camera pose (field to camera) at ``eye`` looking at ``target``; the picture's top toward ``up``."""
    cv2, np = _cv()
    eye, target, up = (np.asarray(v, dtype=np.float64) for v in (eye, target, up))
    z = target - eye
    z /= np.linalg.norm(z)
    x = np.cross(z, up)          # picture's right
    if np.linalg.norm(x) < 1e-9:
        x = np.cross(z, [0.0, 1.0, 0.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)           # picture's down
    R = np.vstack([x, y, z])
    rv, _ = cv2.Rodrigues(R)
    return {"rvec": rv.reshape(3).tolist(), "tvec": (-R @ eye).tolist()}


def sheet_layer(img, x, y, yaw_deg, m_per_px, z=0.0, center=None):
    """A printed sheet lying flat: its picture's top toward ``yaw_deg``, the picture point ``center``
    (default its middle) at field (x, y)."""
    _, np = _cv()
    h, w = img.shape[:2]
    cx, cy = center if center is not None else ((w - 1) / 2, (h - 1) / 2)
    t = math.radians(yaw_deg)
    up = np.array([math.cos(t), math.sin(t), 0.0])
    right = np.array([math.sin(t), -math.cos(t), 0.0])
    col, row = right * m_per_px, -up * m_per_px
    origin = np.array([x, y, z]) - col * cx - row * cy
    return {"origin": origin, "col": col, "row": row, "image": img}


def floor_sheet(tag_id, tag_m, px_per_cell=12):
    """A floor target or marker sheet's picture: the tag with a white margin of two cells round it."""
    _, np = _cv()
    t = tag_image(tag_id, px_per_cell)
    pad = 2 * px_per_cell
    img = np.full((t.shape[0] + 2 * pad, t.shape[1] + 2 * pad), 245, dtype=np.uint8)
    img[pad:pad + t.shape[0], pad:pad + t.shape[1]] = np.where(t > 128, 245, 20)
    return img, tag_m / (8 * px_per_cell)


def floor_scene(lens, pose, sheets, size=None, ss=2, carpet=70, noise=0.0, extra=()):
    """The floor from the camera: carpet, and each sheet ``(tag_id, tag_m, x, y, yaw_deg)``."""
    layers = list(extra)
    for tag_id, tag_m, x, y, yaw in sheets:
        img, mpp = floor_sheet(tag_id, tag_m)
        layers.append(sheet_layer(img, x, y, yaw, mpp, z=0.0005))
    _, np = _cv()
    layers.append({"origin": np.array([-50.0, -50.0, 0.0]), "col": np.array([100.0, 0, 0]), "row": np.array([0, 100.0, 0]),
                   "image": np.full((2, 2), carpet, dtype=np.uint8)})
    return render(lens, pose, layers, size, ss, noise=noise)


def board_scene(lens, brd_kind, board_pose, size=None, ss=2, noise=0.0, ruler_mm=pfcam.RULER_MM):
    """The ChArUco board held in front of a camera. ``board_pose``: board to camera (rvec, tvec); the
    board's own frame is OpenCV's (x along its top edge, y down it, from its top-left corner)."""
    cv2, np = _cv()
    img = board_image(brd_kind, px_per_mm=6)
    b = pfcam.BOARDS[brd_kind]
    k = (ruler_mm or pfcam.RULER_MM) / pfcam.RULER_MM
    mpp = b["square_mm"] * k / 1000.0 / round(b["square_mm"] * 6)
    R, _ = cv2.Rodrigues(np.asarray(board_pose["rvec"], dtype=np.float64).reshape(3, 1))
    t = np.asarray(board_pose["tvec"], dtype=np.float64).reshape(3)
    margin = 20
    big = np.full((img.shape[0] + 2 * margin, img.shape[1] + 2 * margin), 255, dtype=np.uint8)
    big[margin:-margin, margin:-margin] = img
    # in the camera's own frame (pose = identity): origin and axes of the board
    origin = t + R @ np.array([-margin * mpp, -margin * mpp, 0.0])
    layer = {"origin": origin, "col": R[:, 0] * mpp, "row": R[:, 1] * mpp, "image": big}
    return render(lens, {"rvec": [0, 0, 0], "tvec": [0, 0, 0]}, [layer], size, ss, background=60, noise=noise)


def board_poses(lens, kind, n=16, seed=3):
    """Board poses that cover a picture: each ninth, flat and tilted, near and far."""
    cv2, np = _cv()
    rng = np.random.default_rng(seed)
    b = pfcam.BOARDS[kind]
    bw, bh = b["squares"][0] * b["square_mm"] / 1000, b["squares"][1] * b["square_mm"] / 1000
    w, h = lens["size"]
    fx = lens["K"][0][0]
    out = []
    spots = [(c, r) for r in (0.2, 0.5, 0.8) for c in (0.2, 0.5, 0.8)]
    for i in range(n):
        c, r = spots[i % 9]
        tilted = i >= 9 or i % 3 == 0
        # far enough that the board fills about a third of the picture's width
        dist = fx * bw / (w * (0.30 + 0.08 * rng.random()))
        ray = normalized(lens, [[c * w, r * h]])[0]
        center = np.array([ray[0], ray[1], 1.0]) * dist
        ax, ay = (rng.uniform(-35, 35), rng.uniform(-35, 35)) if tilted else (rng.uniform(-6, 6), rng.uniform(-6, 6))
        R = cv2.Rodrigues(np.array([math.radians(ax), math.radians(ay), math.radians(rng.uniform(-20, 20))]))[0]
        tvec = center - R @ np.array([bw / 2, bh / 2, 0.0])
        out.append({"rvec": cv2.Rodrigues(R)[0].reshape(3).tolist(), "tvec": tvec.tolist()})
    return out


# A ceiling camera the tests and the Practice camera use: 1080p, a wide lens with strong barrel
# distortion, 20 ft up over the middle of a half field plus 10 ft, tilted a little.
PRACTICE_LENS = {"model": "pinhole", "K": [[780.0, 0, 962.3], [0, 781.5, 538.1], [0, 0, 1]],
                 "D": [-0.28, 0.09, 0.0004, -0.0002, -0.012], "size": [1920, 1080]}
PRACTICE_FISHEYE = {"model": "fisheye", "K": [[560.0, 0, 958.0], [0, 560.0, 541.0], [0, 0, 1]],
                    "D": [0.03, -0.01, 0.002, -0.0005], "size": [1920, 1080]}
PRACTICE_EYE = (5.70, 4.00, 6.10)
PRACTICE_AT = (5.58, 4.06, 0.0)
PRACTICE_AREA = (0.0, 11.32, 0.0, 8.069)     # the blue wall to 10 ft past the center line, the field's width


def practice_pose():
    return look_at(PRACTICE_EYE, PRACTICE_AT, up=(0.03, 1.0, 0.0))


def mask_polygon(lens, pose, area, margin_m=0.0, steps=12):
    """The practice area's outline in the picture (pixels), for the mask: nothing outside it counts."""
    x0, x1, y0, y1 = area
    x0, x1, y0, y1 = x0 - margin_m, x1 + margin_m, y0 - margin_m, y1 + margin_m
    pts = []
    for (ax, ay), (bx, by) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        for k in range(steps):
            f = k / steps
            pts.append([ax + (bx - ax) * f, ay + (by - ay) * f, 0.0])
    px = project(lens, pose, pts)
    w, h = lens["size"]
    return [[float(min(max(p[0], -w), 2 * w)), float(min(max(p[1], -h), 2 * h))] for p in px]
