"""Decision 590: what is inside each path and auto that the robot can't run, or runs as nobody drew it."""
import copy
import glob
import os
import shutil
import tempfile
import unittest

from slothtune import ppcheck, ppfiles, yagslcfg
from slothtune.robotrepo import PEASHOOTER_WITH_MECHANISMS, needs_robots


def point(x, y, first=False, last=False):
    return {"anchor": {"x": x, "y": y}, "prevControl": None if first else {"x": x - 0.3, "y": y},
            "nextControl": None if last else {"x": x + 0.3, "y": y}}


def a_path(x0=1.0, x1=4.0, turn=(0, 0), **over):
    c = {"maxVelocity": 3.0, "maxAcceleration": 3.0, "maxAngularVelocity": 540.0, "maxAngularAcceleration": 720.0, "nominalVoltage": 12.0,
         "unlimited": False}
    return {"waypoints": [point(x0, 2, first=True), point(x1, 2, last=True)], "rotationTargets": [], "constraintZones": [],
            "pointTowardsZones": [], "eventMarkers": [], "globalConstraints": c, "goalEndState": {"velocity": 0, "rotation": turn[1]},
            "idealStartingState": {"velocity": 0, "rotation": turn[0]}, "reversed": False, **over}


def follow(p):
    return {"type": "path", "data": {"pathName": p}}


def an_auto(*steps, kind="sequential"):
    return {"command": {"type": kind, "data": {"commands": list(steps)}}, "resetOdom": True}


class Paths(unittest.TestCase):
    def test_a_good_path_and_a_turn_in_place(self):
        self.assertEqual(ppfiles.path("a", a_path()), [])
        self.assertEqual(ppfiles.path("turn", a_path(1, 1, (0, 90))), [], "teams turn in place with a loop the handles draw")

    def test_each_missing_piece_stops_the_code(self):
        # Each of these threw as PathPlannerLib 2026.1.2 built it.
        whole = a_path()
        ways = [lambda d, k=k: d.pop(k) for k in ("waypoints", "globalConstraints", "goalEndState", "idealStartingState", "rotationTargets",
                                                  "constraintZones", "pointTowardsZones", "eventMarkers", "reversed")]
        ways += [lambda d, v=v: d["globalConstraints"].update(maxVelocity=v) for v in ("3", None)]
        ways += [lambda d: d["globalConstraints"].update(nominalVoltage=None), lambda d: d["waypoints"].pop(), lambda d: d["waypoints"].clear(),
                 lambda d: d["waypoints"][0].update(nextControl=None), lambda d: d["waypoints"][1].pop("anchor")]
        for i, change in enumerate(ways):
            d = copy.deepcopy(whole)
            change(d)
            got = ppfiles.path("a", d)
            self.assertEqual([(f["level"], "can't be used" in f["title"], "stops the robot code" in f["why"]) for f in got], [("error", True, True)], i)

    def test_a_limit_of_nothing_is_no_limit(self):
        for v in (0, -1.0):
            d = a_path()
            d["globalConstraints"]["maxVelocity"] = v
            got = ppfiles.path("a", d)
            self.assertEqual([(f["level"], f["kind"]) for f in got], [("error", "limits")])
            self.assertIn("as fast as it can", got[0]["why"])
        d["globalConstraints"]["unlimited"] = True
        self.assertEqual(ppfiles.path("a", d), [], "said on its own already")
        d = a_path(constraintZones=[{"name": "slow", "constraints": {"maxVelocity": 0}}])
        self.assertIn("zone 'slow'", ppfiles.path("a", d)[0]["title"])

    def test_off_the_field_and_no_length(self):
        self.assertIn("point 2 is off the field", ppfiles.path("a", a_path(1, 40))[0]["title"])
        d = a_path(1, 1)
        for p in d["waypoints"]:
            p.update({k: dict(p["anchor"]) for k in ("prevControl", "nextControl") if p[k]})
        self.assertIn("has no length", ppfiles.path("a", d)[0]["title"])


class Autos(unittest.TestCase):
    PATHS = {"a": a_path(1, 4), "b": a_path(4, 7), "far": a_path(4.5, 7), "turned": a_path(4, 7, (90, 0)), "broken": {}}

    def said(self, *steps, **k):
        return [(f["level"], f["title"]) for f in ppfiles.auto("one", an_auto(*steps, **k), self.PATHS)]

    def test_paths_that_join_and_ones_that_dont(self):
        self.assertEqual(self.said(follow("a"), {"type": "wait", "data": {"waitTime": 1}}, follow("b")), [])
        self.assertEqual(self.said(follow("a"), follow("broken")), [], "said about the path itself")
        self.assertEqual(self.said(follow("a"), follow("far")), [("warn", "Auto 'one': path 'far' starts 20 in from where 'a' ends")])
        self.assertEqual(self.said(follow("a"), follow("turned")), [("warn", "Auto 'one': path 'turned' starts 90 degrees from where 'a' ends")])

    def test_a_step_with_nothing_picked(self):
        self.assertEqual(self.said(follow(None)), [("error", "Auto 'one' has a path step with no path picked")])
        self.assertEqual(self.said({"type": "named", "data": {"name": None}}), [("warn", "Auto 'one' has a named command step with no command picked")])

    def test_two_paths_at_once(self):
        for kind in ("parallel", "race", "deadline"):
            self.assertEqual(self.said(follow("a"), an_auto(follow("b"))["command"], kind=kind),
                             [("error", "Auto 'one' drives two paths at once: 'a' and 'b'")])
        self.assertEqual(self.said(follow("a"), {"type": "named", "data": {"name": "Shoot"}}, kind="parallel"), [])

    def test_no_steps(self):
        for d in ({}, {"command": None}, {"command": {"type": "sequential"}}):
            self.assertIn("it has no steps", ppfiles.auto("one", d, {})[0]["title"])


@needs_robots
class WholeCheck(unittest.TestCase):
    def setUp(self):
        top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, top, True)
        self.dir = os.path.join(top, "robot")
        shutil.copytree(PEASHOOTER_WITH_MECHANISMS, self.dir, ignore=shutil.ignore_patterns("build", ".gradle", "bin"))
        self.pp = os.path.join(self.dir, "src", "main", "deploy", "pathplanner")

    def titles(self):
        return " | ".join(f["title"] + ": " + f["why"] for f in ppcheck.check(yagslcfg.Project(self.dir))["findings"])

    def test_every_file_every_way_is_said_and_nothing_raises(self):
        before = self.titles()
        self.assertNotIn("can't be", before)
        for f in sorted(glob.glob(os.path.join(self.pp, "*", "*.*"))):
            if not f.endswith((".path", ".auto")):
                continue
            with open(f, "rb") as fh:
                good = fh.read()
            for bad in (b"", good[:len(good) // 2], b"[]", b"{}"):
                with open(f, "wb") as fh:
                    fh.write(bad)
                self.assertRegex(self.titles(), f"'{os.path.splitext(os.path.basename(f))[0]}' can't be (read|used)")
            with open(f, "wb") as fh:
                fh.write(good)
        self.assertEqual(self.titles(), before)

    def test_damaged_settings_arent_called_missing(self):
        with open(os.path.join(self.pp, "settings.json"), "w") as fh:
            fh.write('{"robotMass": ')
        self.assertIn("PathPlanner's settings.json can't be read", self.titles())
        os.remove(os.path.join(self.pp, "settings.json"))
        self.assertIn("there is no settings.json", self.titles())


if __name__ == "__main__":
    unittest.main()
