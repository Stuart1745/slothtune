"""A new field, one button: the camera tuned to its lights, its tags swept, the camera mount checked.

At a new venue the lens is the same, but the light and the tags are not:

1. **Light** (:class:`Lighting`): the robot still, facing tags. The exposure comes from a motion
   blur budget: short enough that a fast turn smears a tag by only a few pixels, from the lens's
   own focal length (its calibration). Then it tries the gain from low to high, watching how often
   each frame sees the tags, keeps the lowest gain that sees them about as well as the best, and
   one step more for margin. PhotonVision's own advice: exposure as low as it can go, gain and
   brightness to make up the light. The settings it found stay on the camera; the old ones are
   kept, to put back.
2. **Tags** (:class:`Sweep`): the robot spins slowly in place, a full turn each way, while the field
   survey records every tag it sees. At two or three spots, the survey works out where the tags
   really hang (step 8 saves the layout).
3. **Mount** (:func:`mount_check`): spinning in place, the robot's center doesn't move, so the vision
   pose shouldn't either. A camera mount measured wrong swings the vision pose round in a circle
   as the robot turns, and its heading stays off by the same angle.
"""

from __future__ import annotations

import math
import threading
import time

from . import photon

GAINS = (0, 20, 40, 60, 80, 100)
BLUR_PX = 6.0          # how far a tag may smear in one exposure...
TURN_DPS = 360.0       # ...turning this fast
MOUNT_MIN_M = 0.01     # decision 395: a camera position less than 1 cm off is left alone...
MOUNT_MAX_M = 0.30     # ...and more than a foot off is a mistake to find, not a number to save
SWEEP = {"omega": 1.05, "duration_s": 6.0}   # rad/s for 6 s: a full turn each way, about 60 °/s


def exposure_us(fx, blur_px=BLUR_PX, turn_dps=TURN_DPS, lo=7.0, hi=80000.0):
    """The longest exposure (µs) that keeps a turn's smear within ``blur_px``: a point moves
    ``fx * omega`` pixels a second at the middle of the picture."""
    omega = math.radians(turn_dps)
    t = blur_px / (fx * omega) * 1e6
    return max(lo, min(hi, round(t)))


def choose_gain(trials, margin_step=1):
    """The lowest gain that sees the tags about as well as the best did (90% of its frames, and
    within half a tag a frame), then one step more. None when no gain saw them in half the frames."""
    best = max((t["seen"] for t in trials), default=0)
    if best < 0.5:
        return None
    best_tags = max(t["tags"] for t in trials if t["seen"] >= best - 1e-9)
    ok = [t for t in trials if t["seen"] >= 0.9 * best and t["tags"] >= best_tags - 0.5]
    if not ok:
        return None
    gains = [t["gain"] for t in trials]
    i = gains.index(min(t["gain"] for t in ok))
    return gains[min(len(gains) - 1, i + margin_step)]


class Lighting:
    """Tunes one camera's exposure and gain to the light it sees now. ``start`` runs it in a thread;
    ``state`` says what it's doing; ``restore`` puts the camera's old settings back."""

    def __init__(self, cam: photon.Photon, unique, fx, settle=0.6, hold=2.0, gains=GAINS):
        self.cam, self.unique, self.fx = cam, unique, fx
        self.settle, self.hold, self.gains = settle, hold, gains
        c = cam.camera(unique) or {}
        cur = c.get("currentPipelineSettings") or {}
        self.before = {k: cur[k] for k in ("cameraAutoExposure", "cameraExposureRaw", "cameraGain", "cameraBrightness") if k in cur}
        self.lo, self.hi = float(c.get("minExposureRaw") or 7), float(c.get("maxExposureRaw") or 80000)
        self.trials, self.result = [], None
        self.state, self.message = "ready", ""
        self._stop = False
        self.thread = None

    def start(self):
        self.state = "running"
        self.thread = threading.Thread(target=self._safe, name="slothtune-lighting", daemon=True)
        self.thread.start()

    def stop(self):
        self._stop = True

    def _safe(self):
        try:
            self.run()
        except Exception as e:  # noqa: BLE001 - the page must hear about it
            self.state, self.message = "stopped", f"Stopped on an error: {e}"

    def run(self):
        exp = exposure_us(self.fx, lo=self.lo, hi=self.hi)
        self.exposure = exp
        self.cam.change_settings(self.unique, {"cameraAutoExposure": False})
        self.cam.change_settings(self.unique, {"cameraExposureRaw": float(exp)})
        for g in self.gains:
            if self._stop:
                break
            self.message = f"Trying gain {g} (exposure {exp} µs): keep the robot still, facing the tags."
            self.cam.change_settings(self.unique, {"cameraGain": int(g)})
            time.sleep(self.settle)
            s = photon.frame_stats(self.cam.collect(self.unique, self.hold))
            self.trials.append(dict(s, gain=g))
        if self._stop:
            self.restore()
            self.state, self.message = "stopped", "Stopped: the camera is back on its old settings."
            return
        g = choose_gain(self.trials)
        if g is None:
            self.restore()
            self.state = "finished"
            self.result = None
            self.message = ("It didn't see tags in half the frames at any gain, so its old settings are back. Face the "
                            "robot toward two or more tags 7 to 13 ft away, with nothing in front of them, and try again.")
            return
        self.cam.change_settings(self.unique, {"cameraGain": int(g)})
        chosen = next(t for t in self.trials if t["gain"] == g)
        self.result = {"exposure_us": exp, "gain": g, "seen": chosen["seen"], "tags": chosen["tags"],
                       "ambiguity": chosen["ambiguity"]}
        self.state = "finished"
        self.message = (f"Set: exposure {exp} µs, gain {g}. It saw tags in {round(chosen['seen'] * 100)}% of frames, "
                        f"{chosen['tags']:.1f} a frame. These stay on the camera.")

    def restore(self):
        if self.before:
            if "cameraAutoExposure" in self.before:
                self.cam.change_settings(self.unique, {"cameraAutoExposure": bool(self.before["cameraAutoExposure"])})
            rest = {k: v for k, v in self.before.items() if k != "cameraAutoExposure"}
            if rest:
                self.cam.change_settings(self.unique, rest)

    def to_json(self):
        return {"state": self.state, "message": self.message, "trials": self.trials, "result": self.result,
                "before": self.before, "exposure_us": getattr(self, "exposure", None)}


def mount_check(samples, min_samples=20, spots=None):
    """From (odometry pose, vision pose) pairs taken while the robot spun in place: how far the
    vision pose wandered (cm, as the radius round its middle) and how far its heading sat from the
    gyro's (degrees). A mount measured right keeps both small. ``spots``: how many samples each sweep
    took, in order. The robot moves between sweeps, so each is measured round its own middle: one middle
    for two spots called a perfect mount feet off."""
    cuts, at = [], 0
    for n in spots or [len(samples)]:
        cuts.append(samples[at:at + n])
        at += n
    by_spot = [g for g in ([(v[0], v[1], o[2], v[2]) for o, v in c if len(o) >= 3 and len(v) >= 3] for c in cuts) if g]
    pts = [p for g in by_spot for p in g]
    if len(pts) < min_samples:
        return {"ok": None, "samples": len(pts),
                "why": "Too few vision poses while it spun: is the camera's mount in slothtune.json, and did it see tags?"}
    sq = 0.0
    for g in by_spot:
        cx, cy = sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)
        sq += sum((p[0] - cx) ** 2 + (p[1] - cy) ** 2 for p in g)
    r = math.sqrt(sq / len(pts))
    d = [((p[3] - p[2] + 180) % 360) - 180 for p in pts]
    head = sum(d) / len(d)
    spread_cm, head_deg = round(r * 100, 1), round(head, 1)
    ok = spread_cm <= 3.0 and abs(head_deg) <= 1.5
    why = ("The vision pose stayed put as the robot turned: the mount is right." if ok else
           f"As the robot turned, the vision pose wandered about {spread_cm / 2.54:.1f} in and its heading sat {head_deg}° off "
           "the gyro's: the camera's mount is off. Measure it again (Calibrate: Camera positions).")
    return {"ok": ok, "samples": len(pts), "spread_cm": spread_cm, "heading_offset_deg": head_deg, "why": why}


def _circle(group):
    """The least-squares fit of ``vision = middle + turned(offset)`` to one spot's poses, as complex numbers:
    the sums that make the offset, so several spots can share one."""
    z = [complex(p[0], p[1]) for p in group]
    u = [complex(math.cos(math.radians(p[3])), math.sin(math.radians(p[3]))) for p in group]
    zm, um = sum(z) / len(z), sum(u) / len(u)
    top = sum((a - um).conjugate() * (b - zm) for a, b in zip(u, z))
    return top, sum(abs(a - um) ** 2 for a in u), zm, um


def _offset(groups):
    sums = [_circle(g) for g in groups]
    below = sum(s[1] for s in sums)
    e = sum(s[0] for s in sums) / below if below > 1e-9 else 0j
    left = [abs(complex(p[0], p[1]) - (s[2] + e * (complex(math.cos(math.radians(p[3])), math.sin(math.radians(p[3]))) - s[3])))
            for g, s in zip(groups, sums) for p in g]
    return e, left, below / max(1, sum(len(g) for g in groups))


def mount_solve(samples, spots=None, cameras=None, used=None, min_samples=20):
    """Decision 395 (Stuart 12-24): where the camera really is, from the same spin :func:`mount_check` scores.

    Spinning in place, a camera position that is off by some amount puts every vision pose off by that same
    amount, turned with the robot: a circle. Its radius says how far off, and where on the circle the pose
    sits at each heading says which way. So the fit gives x and y, forward and left on the robot.

    What a spin can't give: the height, the tilt, and the camera's turn (yaw), which looks the same as a gyro
    that wasn't zeroed square to the field. Those stay as they are; a yaw 2 degrees off moves x and y by 3% of the
    camera's distance from the middle.

    ``cameras``: slothtune.json's mounts. The vision pose doesn't say which camera it came from, so only a
    robot with one camera is solved. ``used``: the mounts each sweep ran with; a saved change since then
    needs new sweeps. Returns ``{"ok", "why", ...}`` with ``x_m``/``y_m``, how far off and ``pm_m``, and the
    ``edit`` when it is more than the spin itself can be off by."""
    cameras = cameras or {}
    if len(cameras) != 1:
        return {"ok": None, "why": "" if not cameras else
                f"{len(cameras)} cameras: the vision pose doesn't say which one it came from, so the spin can't place them. "
                "Measure each one in Camera positions."}
    name, mount = next(iter(cameras.items()))
    if any(u is not None and u != cameras for u in used or []):
        return {"ok": None, "camera": name, "why": "The camera's position has changed since these sweeps. Redeploy, press "
                                                   "Start over and sweep again to check it."}
    cuts, at = [], 0
    for n in spots or [len(samples)]:
        cuts.append(samples[at:at + n])
        at += n
    groups = [g for g in ([(v[0], v[1], o[2], v[2]) for o, v in c if len(o) >= 3 and len(v) >= 3] for c in cuts) if len(g) >= 8]
    if sum(len(g) for g in groups) < min_samples:
        return {"ok": None, "camera": name, "why": ""}
    e, left, turned = _offset(groups)
    # A tag seen badly throws one pose far off: those past three times the usual miss are left out, once.
    usual = sorted(left)[len(left) // 2]
    it = iter(left)
    kept = [k for k in ([p for p in g if next(it) <= max(3 * usual, 0.02)] for g in groups) if len(k) >= 8]
    if kept:
        groups = kept
        e, left, turned = _offset(groups)
    if turned < 0.5:
        return {"ok": None, "camera": name, "why": "It saw tags over too little of the turn to place the camera: sweep where tags "
                                                   "are on more than one side."}
    # How far off this can be: each half of each spot on its own, against the whole.
    parts = [h for g in groups for h in (g[:len(g) // 2], g[len(g) // 2:]) if len(h) >= 8]
    own = [r[0] for r in (_offset([h]) for h in parts) if r[2] >= 0.5]
    pm = max((abs(v - e) for v in own), default=None)
    if pm is not None:
        # A robot that creeps as it spins fools both halves alike, but leaves a miss: at worst about half of it
        # ends up in the answer (a steady creep over two turns).
        pm = max(pm, 0.55 * math.sqrt(sum(v * v for v in left) / len(left)))
    x, y = float(mount.get("x") or 0.0) + e.real, float(mount.get("y") or 0.0) + e.imag
    out = {"camera": name, "x_m": round(x, 4), "y_m": round(y, 4), "dx_m": round(e.real, 4), "dy_m": round(e.imag, 4),
           "off_m": round(abs(e), 4), "pm_m": None if pm is None else round(pm, 4), "samples": sum(len(g) for g in groups)}
    way = " and ".join(w for w in (f"{abs(e.real) / 0.0254:.1f} in {'forward' if e.real > 0 else 'back'}" if abs(e.real) >= 0.00254 else "",
                                   f"{abs(e.imag) / 0.0254:.1f} in {'left' if e.imag > 0 else 'right'}" if abs(e.imag) >= 0.00254 else "") if w)
    if abs(e) > MOUNT_MAX_M:
        return dict(out, ok=False, why=f"The spin puts {name} {abs(e) / 0.0254:.0f} in from where slothtune.json says. That is a "
                                       "typing mistake or a robot that didn't turn in place: measure it in Camera positions.")
    if pm is None or len(own) < 2:
        return dict(out, ok=None, why=f"The spin says {name} sits {way or 'where slothtune.json says'}. Sweep once more to see how "
                                      "well sweeps agree before saving it.")
    if abs(e) <= max(MOUNT_MIN_M, pm):
        return dict(out, ok=True, why=f"The spin puts {name} within {max(abs(e), pm) / 0.0254:.1f} in of where slothtune.json says: "
                                      "nothing to change.")
    edit = ["slothtune.json", ["cameras", name], dict(mount, x=round(x, 4), y=round(y, 4))]
    return dict(out, ok=False, edit=edit, why=(
        f"The spin says {name} sits {way} of where slothtune.json says, give or take {pm / 0.0254:.1f} in: x {x / 0.0254:.1f} in, "
        f"y {y / 0.0254:.1f} in. Its height, tilt and turn stay as they are; a spin can't show them."))
