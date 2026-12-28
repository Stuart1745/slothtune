"""Decision 555: the settings each swerve SPARK says it has, against the robot's files (sparkset)."""
import copy
import os
import unittest

from slothtune import diagnose, server, sparkset, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

MODULES = ("frontleft", "frontright", "backleft", "backright")
STEER = {"idle": "coast", "inverted": "no", "stallA": 20.0, "secondaryA": 115.0, "rampS": 0.25, "openRampS": 0.25,
         "kP": 0.01, "kI": 5e-05, "kD": 0.06, "iZone": 3.0, "sensor": "PrimaryEncoder"}
DRIVE = {"idle": "brake", "inverted": "no", "stallA": 60.0, "rampS": 0.25, "kP": 0.1, "kI": 0.0, "kD": 0.0,
         "sensor": "PrimaryEncoder"}
WANT = {f"{m} {w}": {k: s.get(k, 0.0) for k in sparkset.FILE_KEYS} for m in MODULES for w, s in (("steer", STEER), ("drive", DRIVE))}


def robot():
    out = []
    for i, m in enumerate(MODULES):
        out.append({"name": f"{m} drive", "can_id": float(2 * i + 1), "settings": dict(DRIVE)})
        out.append({"name": f"{m} steer", "can_id": float(2 * i + 2), "settings": dict(STEER)})
    return out + [{"name": "Intake", "can_id": 20.0, "settings": dict(DRIVE, kP=9.0)}]


def named(motors, name):
    return next(m for m in motors if m["name"] == name)["settings"]


def compare(motors, want=WANT):
    r = sparkset.compare(MODULES, motors, want)
    return r, sparkset.lines(r)


class Compare(unittest.TestCase):
    def test_a_robot_with_its_files_settings_says_nothing(self):
        r, told = compare(robot())
        self.assertEqual((r["compared"], told), (8, []))
        # A SPARK keeps 32-bit numbers.
        m = robot()
        named(m, "backleft steer")["kP"] = 0.009999999776482582
        self.assertEqual(compare(m)[1], [])

    def test_a_spark_that_missed_its_settings_is_named(self):
        m = robot()
        s = named(m, "backleft steer")
        s.update(kP=0.0, kI=0.0, kD=0.0, stallA=80.0)
        del s["iZone"], s["rampS"]             # the library leaves out a zero
        _, told = compare(m)
        self.assertEqual(told, [("fail", "backleft steer (CAN ID 6) says it has P 0, I 0, D 0, I zone 0, current limit 80 A, "
                                         "ramp 0 s (the files say P 0.01, I 5e-05, D 0.06, I zone 3, current limit 20 A, ramp 0.25 s)")])

    def test_a_setting_the_files_dont_hold_is_compared_with_the_others(self):
        m = robot()
        named(m, "frontright drive").update(idle="coast", stallA=80.0)
        self.assertEqual(compare(m)[1], [("fail", "frontright drive (CAN ID 3) says it has current limit 80 A (the files say current "
                                                  "limit 60 A) and idle mode coast (the others have idle mode brake)")])
        m = robot()
        for n in ("frontright drive", "backleft drive"):
            named(m, n)["idle"] = "coast"
        self.assertEqual(compare(m)[1], [], "two and two: neither is the odd one")

    def test_a_direction_is_each_modules_own(self):
        want = copy.deepcopy(WANT)
        want["backright drive"]["inverted"] = "yes"
        m = robot()
        self.assertEqual(compare(m, want)[1], [("fail", "backright drive (CAN ID 7) says it has inverted no (the files say inverted yes)")])
        named(m, "backright drive")["inverted"] = "yes"
        self.assertEqual(compare(m, want)[1], [])

    def test_all_four_alike_is_other_files_not_a_missed_setting(self):
        m = robot()
        for n in MODULES:
            named(m, f"{n} steer")["kP"] = 0.02
        r, told = compare(m)
        self.assertEqual(r["odd"], [])
        self.assertEqual(told, [("warn", "All 4 steering SPARKs say they have P 0.02; the files here say P 0.01")])

    def test_what_sloth_tune_changed_live_is_not_a_missed_setting(self):
        m = robot()
        named(m, "backleft steer").update(kP=0.02, kD=0.1, live="kP,kD")
        self.assertEqual(compare(m)[1], [])

    def test_a_spark_that_said_nothing_is_not_judged(self):
        m = robot()
        next(x for x in m if x["name"] == "backleft steer")["settings"] = {}
        r, told = compare(m)
        self.assertEqual((r["compared"], told), (7, []))
        self.assertEqual(sparkset.compare(MODULES, [], WANT)["compared"], 0)

    def test_an_answer_that_never_came_is_not_a_setting(self):
        m = robot()                            # decision 556: what REVLib gives for a SPARK off the CAN bus
        s = named(m, "backleft steer")
        s.update(kP=0.0, kI=0.0, kD=0.0, stallA=0.0, idle="coast", inverted="no")
        del s["iZone"], s["rampS"]
        r, told = compare(m)
        self.assertEqual((r["compared"], told), (7, []))
        m = robot()                            # and for two reads that failed on one that is there
        s = named(m, "backleft steer")
        s.update(kD=0.0, unsure="kD,rampS")
        del s["rampS"]
        self.assertEqual(compare(m)[1], [])

    def test_with_no_files_to_compare_the_corners_are_compared(self):
        m = robot()
        self.assertEqual(compare(m, {})[1], [])
        named(m, "backleft steer")["kP"] = 0.0
        self.assertEqual(compare(m, {})[1], [("fail", "backleft steer (CAN ID 6) says it has P 0 (the others have P 0.01)")])


class Wanted(unittest.TestCase):
    @needs_robots
    def test_a_2026_robots_files(self):
        p = yagslcfg.Project(os.path.join(ROBOTS, "Black team"))
        w = sparkset.wanted(p)
        self.assertEqual(len(w), 8)
        name = p.module_names()[0]
        self.assertEqual(w[f"{name} steer"]["kP"], p.pidf["angle"]["p"])
        self.assertEqual(w[f"{name} drive"]["stallA"], p.phys["currentLimit"]["drive"])
        self.assertEqual({w[f"{n} drive"]["inverted"] for n in p.module_names()}, {"yes", "no"})
        # Its SPARKs with exactly those settings: nothing to say.
        motors = [{"name": n, "can_id": 1.0, "settings": dict(s, idle="brake", sensor="PrimaryEncoder")} for n, s in w.items()]
        self.assertEqual(sparkset.lines(sparkset.of_robot(p, motors)), [])

    def test_2027_files_are_in_other_units(self):
        p = yagslcfg.Project(os.path.join(os.path.dirname(__file__), "fixtures", "yagsl2027"))
        self.assertEqual(sparkset.wanted(p), {})
        self.assertIsNone(sparkset.of_robot(p, None))
        self.assertIsNone(sparkset.of_robot(None, robot()))


class Said(unittest.TestCase):
    FILES = {m: {"drive": 2 * i + 1, "angle": 2 * i + 2} for i, m in enumerate(MODULES)}

    def state(self, motors, want=WANT, settings=True):
        return diagnose.deployed_state(self.FILES, motors, sparkset.compare(MODULES, motors, want) if settings else None)

    def test_the_same_can_ids_are_not_the_same_files(self):
        d = self.state(robot(), settings=False)
        self.assertEqual((d["state"], d["chip"]), ("ok", "Checked: the robot runs these files' CAN IDs"))
        d = self.state(robot())
        self.assertEqual((d["state"], d["chip"]), ("ok", "Checked: the robot runs these files"))
        self.assertEqual(self.state(robot(), {})["chip"], "Checked: the robot runs these files' CAN IDs")

    def test_one_other_spark_is_found_and_four_are_a_maybe(self):
        m = robot()
        named(m, "backleft steer")["kP"] = 0.0
        d = self.state(m)
        self.assertEqual((d["state"], d["chip"]), ("bad", "Found: a SPARK has other settings"))
        self.assertIn("backleft steer (CAN ID 6) says it has P 0", d["found"][0])
        self.assertIn("restart the robot code", d["found"][-1])
        for n in MODULES:
            named(m, f"{n} steer")["kP"] = 0.02
        d = self.state(m)
        self.assertEqual((d["state"], d["chip"]), ("warn", "Maybe: the robot runs other files"))

    def test_other_can_ids_come_first(self):
        m = robot()
        m[0]["can_id"] = 30.0
        self.assertEqual(self.state(m)["chip"], "Found: the robot runs other CAN IDs")

    def test_it_answers_its_check_in_each_problem_it_can_cause(self):
        holders = [s["id"] for s in diagnose.SYMPTOMS for c in s["checks"] if c["short"] == diagnose.SPARK_SETTINGS]
        self.assertEqual(set(holders), {"pod_oscillates", "pod_slow", "robot_slow", "pod_not_moving", "sim_ok_robot_wrong"})
        self.assertEqual(len(holders), 5)
        for s in diagnose.SYMPTOMS:
            if s["id"] in holders:
                tiers = [c["tier"] for c in s["checks"]]
                self.assertEqual(tiers, sorted(tiers), s["id"])
        m = robot()

        def ask(sid="pod_slow"):
            live = diagnose.live_checks({"mode": "DISABLED"}, settings=sparkset.compare(MODULES, m, WANT))
            return next(c for c in diagnose.evaluate(sid, live=live)["checks"] if c["short"] == diagnose.SPARK_SETTINGS), live
        self.assertEqual(ask()[0]["suggest"], "yes")
        named(m, "backleft steer")["kP"] = 0.0
        c, live = ask()
        self.assertEqual(c["auto_answer"], "no")
        self.assertIn("backleft steer", c["evidence"][0])
        # Run diagnostics lists it once, with the problems it explains, as the robot's own word.
        rows = [g for g in diagnose.sweep(live=live) if any("backleft steer" in e for e in g["evidence"])]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["source"], rows[0]["state"], len(rows[0]["problems"])), ("robot", "bad", 5))
        for n in MODULES:
            named(m, f"{n} steer")["kP"] = 0.02
        self.assertEqual(ask()[0]["suggest"], "no")

    @needs_robots
    def test_another_robots_settings_are_not_compared(self):
        was = server.S.project
        try:
            server.S.project = p = yagslcfg.Project(os.path.join(ROBOTS, "Black team"))
            motors = [{"name": f"{n} {w}", "can_id": float((p.module(n)[part])["id"]), "settings": dict(STEER)}
                      for n in p.module_names() for part, w in (("drive", "drive"), ("angle", "steer"))]
            self.assertEqual(server._spark_settings(motors)["compared"], 8)
            motors[0]["can_id"] = 55.0
            self.assertIsNone(server._spark_settings(motors))
            self.assertIsNone(server._spark_settings(None))
            server.S.project = None
            self.assertIsNone(server._spark_settings(motors))
        finally:
            server.S.project = was
