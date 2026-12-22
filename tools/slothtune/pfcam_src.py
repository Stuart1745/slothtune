"""Decision 329: where the practice field camera's pictures come from.

* a USB camera (any UVC camera: no driver to install), by its number on this laptop;
* a file source: a folder of pictures or a video file, played round and round (a clip recorded before
  the camera was mounted, or stills of a real field);
* the Practice camera: synthetic frames from a known camera over the 2026 field (pfcam_cv), with a known
  answer, so every step can be tried, and checked, before a camera is bought.

One :class:`Grabber` holds the open source and keeps its newest frame. It runs only while the Practice
field camera section is open: the page says when it closes, and the grabber closes itself after a
while with nobody asking for frames. Nothing is recorded: frames live in memory only (recording is a
later part, R1-R4), except a calibration still a person captures, kept on this laptop (pfcam.folder).
"""

from __future__ import annotations

import os
import sys
import threading
import time

from . import pfcam

IDLE_S = 20.0           # nobody asked for a frame this long: close the camera
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp")
VIDEO_EXT = (".mp4", ".avi", ".mkv", ".mov", ".wmv")
# Video modes to try on a USB camera: OpenCV can't list a UVC camera's modes, so each is asked for and
# kept if the camera gives it back.
TRY_SIZES = ((640, 480), (800, 600), (1280, 720), (1280, 960), (1600, 1200), (1920, 1080), (2560, 1440), (3840, 2160))
TRY_FPS = (30, 60, 90, 120)
# The image controls (where a camera has them): name, OpenCV property, words.
CONTROLS = (("exposure", "CAP_PROP_EXPOSURE", "Exposure"), ("gain", "CAP_PROP_GAIN", "Gain"),
            ("brightness", "CAP_PROP_BRIGHTNESS", "Brightness"), ("wb", "CAP_PROP_WB_TEMPERATURE", "White balance (K)"),
            ("focus", "CAP_PROP_FOCUS", "Focus"))


def _cv():
    import cv2
    import numpy as np
    return cv2, np


def _backend(cv2):
    # DirectShow on Windows: it honors the mode and the manual controls asked for; MSMF often doesn't.
    return cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


def find_usb(limit=6):
    """The USB cameras that answer, by number: [{"index", "size"}]. Opening a camera takes a moment."""
    cv2, _ = _cv()
    out = []
    for i in range(limit):
        cap = cv2.VideoCapture(i, _backend(cv2))
        try:
            if cap.isOpened():
                ok, f = cap.read()
                if ok and f is not None:
                    out.append({"index": i, "size": [int(f.shape[1]), int(f.shape[0])]})
        finally:
            cap.release()
    return out


class UsbSource:
    kind = "usb"

    def __init__(self, index, mode=None, controls=None):
        cv2, _ = _cv()
        self.index = int(index)
        self.cap = cv2.VideoCapture(self.index, _backend(cv2))
        if not self.cap.isOpened():
            raise RuntimeError(f"USB camera {self.index} didn't open: is it plugged in, and not open in another program?")
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        if mode:
            self.set_mode(mode)
        if controls:
            self.set_controls(controls)

    def set_mode(self, mode):
        cv2, _ = _cv()
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(mode["width"]))
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(mode["height"]))
        if mode.get("fps"):
            self.cap.set(cv2.CAP_PROP_FPS, float(mode["fps"]))
        return self.mode()

    def mode(self):
        cv2, _ = _cv()
        return {"width": int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)), "height": int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                "fps": round(float(self.cap.get(cv2.CAP_PROP_FPS)), 1)}

    def modes(self):
        """The modes this camera gives back when asked: [{"width", "height", "fps": [..]}]."""
        cv2, _ = _cv()
        was = self.mode()
        out = []
        for w, h in TRY_SIZES:
            got = self.set_mode({"width": w, "height": h})
            if (got["width"], got["height"]) != (w, h) or any(m["width"] == w and m["height"] == h for m in out):
                continue
            rates = []
            for f in TRY_FPS:
                self.cap.set(cv2.CAP_PROP_FPS, f)
                r = round(float(self.cap.get(cv2.CAP_PROP_FPS)))
                if r and r not in rates and abs(r - f) <= 1:
                    rates.append(r)
            out.append({"width": w, "height": h, "fps": rates or [got["fps"]]})
        self.set_mode(was)
        return out

    def controls(self):
        """{name: value} for each control the camera has (a camera without one reads it back as -1 or
        refuses a change)."""
        cv2, _ = _cv()
        out = {}
        for name, prop, _ in CONTROLS:
            v = self.cap.get(getattr(cv2, prop))
            if v not in (-1, None):
                out[name] = float(v)
        auto = self.cap.get(cv2.CAP_PROP_AUTO_EXPOSURE)
        out["auto_exposure"] = float(auto)
        return out

    def set_controls(self, c):
        cv2, _ = _cv()
        if "exposure" in c:
            # manual exposure first, or the camera ignores the number (DirectShow: 0.25 is manual)
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
        if "wb" in c:
            self.cap.set(cv2.CAP_PROP_AUTO_WB, 0)
        if "focus" in c:
            self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
        for name, prop, _ in CONTROLS:
            if name in c and c[name] is not None:
                self.cap.set(getattr(cv2, prop), float(c[name]))
        return self.controls()

    def read(self):
        ok, f = self.cap.read()
        return f if ok else None

    def close(self):
        self.cap.release()


class FileSource:
    """A folder of pictures (each shown ``hold_s``) or a video file, round and round."""
    kind = "file"

    def __init__(self, path, hold_s=1.5):
        cv2, _ = _cv()
        self.path, self.hold_s = path, hold_s
        self.files, self.cap, self.i, self.t0, self.cache = [], None, 0, time.monotonic(), {}
        if os.path.isdir(path):
            self.files = sorted(os.path.join(path, n) for n in os.listdir(path) if n.lower().endswith(IMAGE_EXT))
            if not self.files:
                raise RuntimeError("That folder has no pictures in it (.png, .jpg or .bmp).")
        elif os.path.isfile(path) and path.lower().endswith(IMAGE_EXT):
            self.files = [path]
        elif os.path.isfile(path):
            self.cap = cv2.VideoCapture(path)
            if not self.cap.isOpened():
                raise RuntimeError("That file doesn't open as a video.")
        else:
            raise RuntimeError("No file or folder there.")

    def mode(self):
        f = self.read()
        return {"width": int(f.shape[1]), "height": int(f.shape[0]), "fps": 0} if f is not None else {}

    def read(self):
        cv2, _ = _cv()
        if self.cap is not None:
            ok, f = self.cap.read()
            if not ok:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, f = self.cap.read()
            return f if ok else None
        k = int((time.monotonic() - self.t0) / self.hold_s) % len(self.files)
        if k not in self.cache:
            if len(self.cache) > 8:
                self.cache.clear()
            self.cache[k] = cv2.imread(self.files[k], cv2.IMREAD_COLOR)
        return self.cache[k]

    def close(self):
        if self.cap is not None:
            self.cap.release()


# The Practice camera's scene: where each floor target and element marker sits, and how the elements
# are off, so a readout has a known answer (pfcam_api.PRACTICE_*).
class SynthSource:
    kind = "synthetic"

    def __init__(self, scene_fn):
        self.scene_fn = scene_fn       # (scene, controls) -> frame
        self.scene = "field"
        self.controls_ = {"exposure": 8.0, "gain": 0.0}
        self.board_k = 0
        self.cache = {}

    def advance(self):
        """The practice board moves to its next place (after each view is taken)."""
        self.board_k = (self.board_k + 1) % 16

    def mode(self):
        return {"width": 1920, "height": 1080, "fps": 30}

    def modes(self):
        return [{"width": 1920, "height": 1080, "fps": [30]}]

    def controls(self):
        return dict(self.controls_)

    def set_controls(self, c):
        for k in ("exposure", "gain"):
            if isinstance(c.get(k), (int, float)):
                self.controls_[k] = float(c[k])
        self.cache.clear()
        return self.controls()

    def read(self):
        cv2, np = _cv()
        frame_no = self.board_k if self.scene == "board" else 0
        key = (self.scene, frame_no)
        if key not in self.cache:
            if len(self.cache) > 20:
                self.cache.clear()
            g = self.scene_fn(self.scene, frame_no)
            # light: the picture's brightness follows exposure and gain; too dark, and noise wins
            k = min(2.0, self.controls_["exposure"] / 8.0 * (1 + self.controls_["gain"] / 50.0))
            img = np.clip(g.astype(np.float32) * k + np.random.default_rng(frame_no).normal(0, 1.5 + self.controls_["gain"] / 20, g.shape), 0, 255)
            self.cache[key] = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_GRAY2BGR)
        return self.cache[key]

    def close(self):
        pass


class Grabber:
    """The open source and its newest frame, read in the background while anyone is looking."""

    def __init__(self):
        self.lock = threading.Lock()
        self.src = None
        self.frame, self.n, self.t = None, 0, 0.0
        self.asked = 0.0
        self.thread = None
        self.error = ""
        self.desc = ""

    def open(self, src, desc=""):
        self.close()
        with self.lock:
            self.src, self.desc, self.error = src, desc, ""
            self.frame, self.n = None, 0
            self.asked = time.monotonic()
        self.thread = threading.Thread(target=self._run, args=(src,), daemon=True, name="pfcam-grab")
        self.thread.start()

    def _run(self, src):
        while True:
            with self.lock:
                if self.src is not src:
                    return
                idle = time.monotonic() - self.asked > IDLE_S
            if idle:
                self.close()
                return
            try:
                f = src.read()
            except Exception as e:  # noqa: BLE001 - a camera unplugged mid-read
                f, self.error = None, str(e)
            if f is None:
                time.sleep(0.05)
                continue
            with self.lock:
                if self.src is not src:
                    return
                self.frame, self.n, self.t = f, self.n + 1, time.monotonic()
            time.sleep(0.03 if src.kind == "usb" else 0.1)

    def touch(self):
        """Somebody is using the camera: the idle clock starts over."""
        with self.lock:
            self.asked = time.monotonic()

    def latest(self, wait_s=3.0, after=None):
        """The newest frame (newer than frame number ``after``), waiting for one up to ``wait_s``:
        (frame, number) or (None, 0)."""
        end = time.monotonic() + wait_s
        while True:
            with self.lock:
                self.asked = time.monotonic()
                f, n = self.frame, self.n
                src = self.src
            if src is None:
                return None, 0
            if f is not None and (after is None or n > after):
                return f, n
            if time.monotonic() > end:
                return f, n
            time.sleep(0.02)

    def frames(self, count=5, wait_s=6.0):
        """``count`` different frames, for averaging a still scene."""
        out, last = [], None
        end = time.monotonic() + wait_s
        while len(out) < count and time.monotonic() < end:
            f, n = self.latest(wait_s=1.0, after=last)
            if f is None:
                break
            if n != last:
                out.append(f)
                last = n
        return out

    def close(self):
        with self.lock:
            src, self.src, self.frame = self.src, None, None
        if src is not None:
            try:
                src.close()
            except Exception:  # noqa: BLE001
                pass

    def is_open(self):
        with self.lock:
            return self.src is not None


def stills_folder(profile_id):
    """Where the lens step's captured stills are kept: this laptop only (decision 329: never in git,
    never shared)."""
    return pfcam.folder("stills", str(profile_id))
