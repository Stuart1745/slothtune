"""Decision 548: gains the robot runs that no file has (unsaved.py), said before a restart loses them."""
import copy
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from slothtune import contract as C, runs, teamcode, unsaved as U, yagslcfg

LOADED = "Running the gains from the JSON files."
JAVA = os.path.join(runs.ROBOTS, "common", "slothtune", "java", "frc", "lib", "slothtune")


class Link:
    def __init__(self, gains, mech=None, boot=7):
        self.g, self.m, self.boot, self.status, self.sys = dict(gains), dict(mech or {}), boot, LOADED, ""

    def get(self, _kind, name, default=None):
        return {C.BOOT_ID: self.boot, C.GAINS_APPLY_STATUS: self.status, C.SYSTEMS_APPLY_STATUS: self.sys}.get(name, default)

    def gains(self):
        return dict(self.g)

    def systems(self):
        out = {}
        for k, v in self.m.items():
            n, _, g = k.rpartition("/")
            out.setdefault(n, {})[g] = {"value": v}
        return [{"name": n, "gains": g} for n, g in out.items()]

    def tune(self, **kw):
        self.g.update({k.replace("__", "/"): v for k, v in kw.items()})
        self.status = "Applied."


class Unsaved(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="slothtune-548-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        src = next(p for p in yagslcfg.find_projects(runs.ROBOTS) if os.path.basename(p) == "Peashooter")
        path = os.path.join(self.dir, "Peashooter")
        shutil.copytree(os.path.join(src, "src", "main", "deploy"), os.path.join(path, "src", "main", "deploy"))
        shutil.copy(os.path.join(src, "build.gradle"), path)
        self.p = yagslcfg.Project(path)
        pidf = self.p.data["modules/pidfproperties.json"]
        self.kp = pidf["angle"]["p"]
        self.link = Link({"Steer/kP": self.kp, "Drive/kP": 0.123, "Steer/kD": pidf["angle"]["d"], "EncoderSync/DeadbandDeg": 3.25},
                         {"Lift/kP": 0.1, "Lift/kV": 0.002})
        self.first = U.First()

    def seen(self):
        self.first.note(self.link, now=100.0)

    def what(self, **kw):
        r = U.unsaved(self.p, self.link, self.first, **kw)
        return [x["what"] for x in r["rows"]], r

    def test_nothing_applied_is_nothing_to_lose(self):
        self.assertEqual(self.what()[0], [], "though the drive kP isn't the file's: this robot's Java sets it")
        self.seen()
        self.assertEqual(self.what()[0], [])

    def test_only_what_was_changed_since_it_started(self):
        self.seen()
        self.link.tune(Steer__kP=self.kp * 2)
        names, r = self.what()
        self.assertEqual(names, ["Steering kP"])
        self.assertEqual((r["rows"][0]["robot"], r["rows"][0]["file"]), (self.kp * 2, self.kp))
        self.p.apply([(e["file"], tuple(e["path"]), e["value"]) for e in r["edits"]])
        self.assertEqual(self.what()[0], [], "saved")

    def test_a_value_put_back_is_not_a_change(self):
        self.seen()
        self.link.tune(Steer__kP=self.kp)
        self.assertEqual(self.what()[0], [])

    def test_connected_after_the_tuning_it_compares_with_the_files(self):
        self.link.tune(Steer__kP=self.kp * 2, Drive__VelPeriodMs=32.0, Pod__frontleft__Drive__kP=0.5)
        self.p.apply([("slothtune.json", ("driveVelocityFilter", "periodMs"), 0),        # 0: the controller's own
                      ("slothtune.json", ("podGains", "frontleft", "drive", "p"), 0.4)])
        self.seen()
        names, _r = self.what()
        self.assertIn("frontleft drive kP", names)
        self.assertNotIn("driveVelocityFilter/periodMs", names)
        self.assertIn("Steering kP", names)
        self.assertNotIn("encoderAutoSync deadbandDeg", " ".join(names), "a default no file sets")

    def test_a_file_newer_than_the_robot_is_not_the_robots_change(self):
        self.link.tune(Steer__kP=self.kp)                          # something was applied, and it runs the deployed value
        put = teamcode.texts(self.p.path)
        self.p.apply([("modules/pidfproperties.json", ("angle", "p"), self.kp * 3)])
        self.assertIn("Steering kP", self.what()[0])
        self.assertNotIn("Steering kP", self.what(last_put=put)[0])

    def test_a_restart_starts_over(self):
        self.seen()
        self.link.tune(Steer__kP=self.kp * 2)
        self.link.boot, self.link.status = 8, LOADED
        self.link.g["Steer/kP"] = self.kp
        self.first.note(self.link, now=200.0)
        self.assertEqual(self.what()[0], [])

    def test_values_that_arrive_late_are_the_first_ones_too_but_not_later_changes(self):
        steer = self.link.g.pop("Steer/kP")
        self.link.status = ""
        self.seen()
        self.link.g["Steer/kP"], self.link.status = steer, LOADED
        self.first.note(self.link, now=101.0)
        self.link.tune(Steer__kP=steer * 2, New__one=1.0)
        self.first.note(self.link, now=110.0)
        self.assertNotIn("New/one", self.first.swerve)
        self.assertEqual(self.what()[0], ["Steering kP"])

    def test_a_mechanisms_gain(self):
        self.seen()
        self.link.m["Lift/kP"], self.link.sys = 0.3, "Applied Lift/kP."
        names, r = self.what()
        self.assertEqual((names, r["edits"]), (["Lift kP"], [{"file": "slothtune.json", "path": ["systems", "Lift", "gains", "kP"], "value": 0.3}]))
        self.first = U.First()
        self.seen()
        self.assertEqual(self.what()[0], [], "tuned before Sloth Tune connected: no telling what the code gives it")

    def test_the_robots_words_are_these(self):
        for f, words in (("LiveGains.java", U.AS_LOADED), ("SystemBoard.java", U.AS_CODED[1:])):
            with open(os.path.join(JAVA, f), encoding="utf-8") as fh:
                src = fh.read()
            for w in words:
                self.assertIn(w, src)


if __name__ == "__main__":
    unittest.main()
