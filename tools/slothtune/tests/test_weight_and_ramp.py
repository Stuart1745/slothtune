"""The robot's weight as inspection weighs it, plus bumpers and battery; the 0.25 s steering ramp our
robots run, the steadiest found so far but not a rule; 12.5 V as the battery's charge line."""

import json
import os
import shutil
import tempfile
import unittest

from slothtune import advisor, battery, diagnose, rehearse, revspecs, session as S, yagslcfg
from slothtune import units as U
from slothtune.robotrepo import ROBOTS, needs_robots

BLACK = os.path.join(ROBOTS, "Black team")


def project(tune):
    """A project with only a slothtune.json: enough for the mass."""
    p = yagslcfg.Project.__new__(yagslcfg.Project)
    p.data, p.pathplanner = {"slothtune.json": tune}, None
    return p


def kg(lb):
    return U.kg_from_lb(lb)


class WeightTest(unittest.TestCase):
    PARTS = {"robotInspectionMassKg": kg(112.0), "bumperMassKg": kg(16.0), "batteryMassKg": kg(13.0)}

    def test_the_parts_say_where_the_total_came_from(self):
        tune = dict(self.PARTS, robotMassKg=sum(self.PARTS.values()))
        p = project(tune)
        mass, src = p.mass()
        self.assertAlmostEqual(U.lb(mass), 141.0, places=6)
        self.assertIn("112.0 lb at inspection", src)
        self.assertIn("16.0 lb bumpers", src)
        self.assertIn("13.0 lb battery", src)
        self.assertEqual(set(p.mass_parts()), {"inspection_kg", "bumpers_kg", "battery_kg"})

    def test_a_total_that_no_longer_adds_up_is_just_the_total(self):
        p = project(dict(self.PARTS, robotMassKg=70.0))
        self.assertEqual(p.mass(), (70.0, "slothtune.json"))

    def test_a_total_alone_still_counts_and_nothing_is_split(self):
        p = project({"robotMassKg": 60.0})
        self.assertEqual(p.mass(), (60.0, "slothtune.json"))
        self.assertIsNone(p.mass_parts())

    def test_no_bumpers_is_a_weight_but_no_inspection_weight_is_not(self):
        self.assertIsNotNone(project(dict(self.PARTS, bumperMassKg=0)).mass_parts())
        self.assertIsNone(project(dict(self.PARTS, robotInspectionMassKg=0)).mass_parts())
        self.assertIsNone(project({k: v for k, v in self.PARTS.items() if k != "batteryMassKg"}).mass_parts())

    def test_unweighed_says_where_to_weigh_it(self):
        mass, src = project({}).mass()
        self.assertIn("assumed", src)
        self.assertIn("weight", src)


class WeightStepTest(unittest.TestCase):
    class Ctx:
        def __init__(self, tune):
            self.p = project(tune)

        def project_obj(self):
            return self.p

    def test_split_weight_passes(self):
        parts = WeightTest.PARTS
        r = S.c_weight(self.Ctx(dict(parts, robotMassKg=sum(parts.values()))))
        self.assertEqual(r["verdict"], "pass")
        self.assertIn("at inspection", r["summary"])

    def test_a_total_alone_asks_for_the_split(self):
        r = S.c_weight(self.Ctx({"robotMassKg": 60.0}))
        self.assertEqual(r["verdict"], "warn")
        # Decision 156: the place by its name, not its number.
        self.assertIn("Calibrate: Mass and moment of inertia", r["then"])

    def test_unweighed_warns(self):
        r = S.c_weight(self.Ctx({}))
        self.assertEqual(r["verdict"], "warn")
        self.assertIn("Not weighed", r["summary"])

    def test_the_step_comes_before_pathplanner(self):
        ids = [s.id for s in S.STEPS]
        self.assertEqual(ids.index("weight") + 1, ids.index("pathplanner"))


class BatteryLineTest(unittest.TestCase):
    def test_under_12_5_is_charge_it(self):
        self.assertEqual(battery.REST_LOW_V, 12.5)
        self.assertIn("charge it", battery.charge_words(12.45))
        self.assertIn("partly", battery.charge_words(12.55))


class SteerRampTest(unittest.TestCase):
    STEER = {"Steer/kP": 0.01, "Steer/kI": 0, "Steer/kD": 0.001, "Steer/IZone": 0}

    def test_the_tuner_never_changes_the_ramp_our_robots_run(self):
        h = rehearse.rehearse("steer", dict(self.STEER, **{"Steer/RampS": revspecs.STEER_RAMP_S}), surface="floor")
        self.assertTrue(all(e["gains"]["Steer/RampS"] == revspecs.STEER_RAMP_S for e in h))

    def test_slow_at_our_ramp_says_the_ramp_is_part_of_it_and_changes_nothing(self):
        g = dict(self.STEER, **{"Steer/RampS": revspecs.STEER_RAMP_S})
        rep = advisor.analyze(rehearse._steer_once(g, "floor"), gains=g)
        notes = [f for f in rep["findings"] if "steering ramp is part of this lag" in f["title"]]
        self.assertEqual(len(notes), 1, [f["title"] for f in rep["findings"]])
        self.assertEqual(notes[0]["level"], "info")
        self.assertFalse(notes[0].get("action"), "a person tries a lower ramp, not the tuner")
        self.assertIn("not a rule", notes[0]["why"])

    def test_more_ramp_than_ours_is_taken_back_to_it(self):
        g = dict(self.STEER, **{"Steer/RampS": 0.5})
        rep = advisor.analyze(rehearse._steer_once(g, "floor"), gains=g)
        nxt = rep["next"]
        self.assertIn("take it to 0.25", nxt["title"])
        self.assertEqual(nxt["action"]["values"], {"Steer/RampS": revspecs.STEER_RAMP_S})

    def test_troubleshoot_names_the_ramp_our_robots_run(self):
        qs = [c["q"] for c in diagnose.BY_ID["pod_oscillates"]["checks"]]
        self.assertTrue(any("0.25 s" in q for q in qs), qs)
        self.assertFalse(any("ramp rate 0?" in q for q in qs), qs)

    @needs_robots
    def test_the_config_check_flags_more_and_notes_less(self):
        tmp = tempfile.mkdtemp()
        try:
            dst = os.path.join(tmp, "Black team")
            shutil.copytree(os.path.join(BLACK, "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
            ids = {}
            for ramp in (0.5, revspecs.STEER_RAMP_S, 0.1):
                p = yagslcfg.Project(dst)
                p.apply(yagslcfg.edits_for_gains(p, {"Steer/RampS": ramp}))
                found = {f["id"]: f for f in yagslcfg.lint(yagslcfg.Project(dst))}
                ids[ramp] = found
            self.assertEqual(ids[0.5]["steer_ramp"]["level"], "warn")
            self.assertNotIn("steer_ramp", ids[revspecs.STEER_RAMP_S])
            self.assertNotIn("steer_ramp_low", ids[revspecs.STEER_RAMP_S])
            self.assertEqual(ids[0.1]["steer_ramp_low"]["level"], "info")
            self.assertEqual(json.loads(json.dumps(ids[0.1]["steer_ramp_low"]["fix"]))["value"], revspecs.STEER_RAMP_S)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
