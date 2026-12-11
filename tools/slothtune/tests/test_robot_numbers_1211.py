"""Decision 308: the robot's physical numbers shared by every laptop through a file on the robot."""

import json
import os
import shutil
import tempfile
import unittest

from slothtune import robotnumbers as RN
from slothtune import yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

PEA = os.path.join(ROBOTS, "Peashooter")
WHERE = "/home/lvuser/slothtune-robot-numbers.json"


class FakeLink:
    """The robot's side of the numbers: what it keeps, and each file it was sent."""
    readonly = False

    def __init__(self, where=WHERE, text=""):
        self.where, self.text, self.sent = where, text, []

    def robot_numbers(self):
        return self.where, self.text

    def save_robot_numbers(self, text):
        self.text = text
        self.sent.append(text)
        return True, "Saved on the robot."


def n(value, source, at):
    return {"value": value, "source": source, "at": at}


class Rules(unittest.TestCase):
    def test_the_better_source_wins_even_when_older(self):
        mine = {"systems/Arm/physics": n({"calculator": "the robot code"}, "code", "2026-12-11T05:00:00Z")}
        robot = {"systems/Arm/physics": n({"load_kg": 3.1}, "cad", "2026-12-01T00:00:00Z")}
        merged, take, give = RN.merge(mine, robot)
        self.assertEqual(take, ["systems/Arm/physics"])
        self.assertEqual(give, [])
        self.assertEqual(merged["systems/Arm/physics"]["value"], {"load_kg": 3.1})

    def test_between_equal_sources_the_newer_wins(self):
        mine = {"robotMassKg": n(55.0, "measured", "2026-12-10T00:00:00Z")}
        robot = {"robotMassKg": n(58.2, "measured", "2026-12-11T00:00:00Z")}
        self.assertEqual(RN.merge(mine, robot)[1], ["robotMassKg"])
        self.assertEqual(RN.merge(robot, mine)[2], ["robotMassKg"], "this laptop's newer weight goes to the robot")

    def test_a_tie_keeps_this_laptops(self):
        a = {"robotMassKg": n(55.0, "measured", "2026-12-10T00:00:00Z")}
        b = {"robotMassKg": n(56.0, "measured", "2026-12-10T00:00:00Z")}
        merged, take, give = RN.merge(a, b)
        self.assertEqual((take, give), ([], ["robotMassKg"]))
        self.assertEqual(merged["robotMassKg"]["value"], 55.0)

    def test_each_side_gets_what_it_lacks(self):
        merged, take, give = RN.merge({"robotMassKg": n(55.0, "measured", "x")},
                                      {"robotMoiKgM2": n(6.1, "measured", "y")})
        self.assertEqual((take, give), (["robotMoiKgM2"], ["robotMassKg"]))
        self.assertEqual(set(merged), {"robotMassKg", "robotMoiKgM2"})

    def test_sources_by_what_the_number_is(self):
        self.assertEqual(RN.source_of("robotMassKg", 55), "measured")
        self.assertEqual(RN.source_of("systems/Arm/min", -0.2), "measured")
        self.assertEqual(RN.source_of("systems/Arm/model", {}), "measured")
        self.assertEqual(RN.source_of("systems/Arm/link", "https://reca.lc/arm"), "calculator")
        self.assertEqual(RN.source_of("systems/Arm/cad", {}), "cad")
        self.assertEqual(RN.source_of("systems/Arm/physics", {"calculator": "the robot code"}), "code")
        self.assertEqual(RN.source_of("systems/Arm/physics", {"calculator": "AMB spreadsheet"}), "calculator")
        self.assertEqual(RN.source_of("systems/Arm/maxVelocity", 2.0), "setting")
        self.assertEqual(RN.source_of("designs/Shooter", {"url": "x"}), "calculator")

    def test_a_mechanism_name_may_hold_a_slash(self):
        self.assertEqual(RN.path_of("systems/Arm/Wrist/max"), ("systems", "Arm/Wrist", "max"))
        self.assertEqual(RN.label("systems/Shooter/maxVelocity"), "Shooter's speed cap")
        self.assertEqual(RN.label("robotMassKg"), "the robot's weight")

    def test_stamps(self):
        tune = {"robotMassKg": 55.0, "systems": {"Arm": {"min": -0.2, "gains": {"kP": 3}}},
                "numbersMeta": {"systems/Arm/min": {"source": "measured", "at": "2026-12-01T00:00:00Z",
                                                    "fp": RN.fingerprint(-0.3)},
                                "designs/Shooter": {"source": "calculator", "at": "2026-12-01T00:00:00Z",
                                                    "fp": RN.fingerprint({"url": "x"})}}}
        out, fresh = RN.stamped(tune, "2026-11-01T00:00:00Z", "2026-12-11T00:00:00Z")
        self.assertEqual(out["robotMassKg"]["at"], "2026-11-01T00:00:00Z", "never stamped: the file's time")
        self.assertEqual(out["systems/Arm/min"]["at"], "2026-12-11T00:00:00Z", "changed since its stamp: now")
        self.assertNotIn("systems/Arm/gains", out, "gains are code, not robot numbers")
        self.assertIsNone(out["designs/Shooter"]["value"], "a design forgotten here stays forgotten")
        self.assertEqual(set(fresh), {"robotMassKg", "systems/Arm/min", "designs/Shooter"})
        tune["numbersMeta"].update(fresh)
        out2, fresh2 = RN.stamped(tune, "2026-11-01T00:00:00Z", "2026-12-12T00:00:00Z")
        self.assertEqual(fresh2, {}, "stamped once, a number keeps its stamp")
        self.assertEqual(out2["designs/Shooter"]["at"], "2026-12-11T00:00:00Z")

    def test_the_robots_file_reads_safely(self):
        self.assertEqual(RN.parse(""), {})
        self.assertEqual(RN.parse("{not json"), {})
        self.assertEqual(RN.parse(json.dumps({"format": 99, "numbers": {}})), {}, "a newer format is left alone")
        good = json.dumps(RN.document({"robotMassKg": n(55.0, "measured", "t")}, "Peashooter", "t"))
        self.assertEqual(RN.parse(good)["robotMassKg"]["value"], 55.0)


@needs_robots
class Sync(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        dst = os.path.join(self.tmp, "Peashooter")
        shutil.copytree(os.path.join(PEA, "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
        self.dst = dst
        self.p = yagslcfg.Project(dst)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_laptops_weight_goes_to_the_robot_and_a_second_laptop_takes_it(self):
        self.p.apply([("slothtune.json", ("robotMassKg",), 58.2)])
        robot = FakeLink()
        r = RN.sync(self.p, robot, now="2026-12-11T04:00:00Z")
        self.assertTrue(r["ok"])
        self.assertIn("the robot's weight", r["sent"])
        kept = RN.parse(robot.text)
        self.assertEqual(kept["robotMassKg"]["value"], 58.2)
        self.assertEqual(kept["robotMassKg"]["source"], "measured")
        # A second laptop with its own copy of the code, never weighed.
        other = os.path.join(self.tmp, "laptop2")
        shutil.copytree(os.path.join(PEA, "src", "main", "deploy"), os.path.join(other, "src", "main", "deploy"))
        p2 = yagslcfg.Project(other)
        r2 = RN.sync(p2, robot, now="2026-12-11T05:00:00Z")
        self.assertIn("the robot's weight", r2["took"])
        self.assertEqual(yagslcfg.Project(other).tune["robotMassKg"], 58.2, "written into its slothtune.json")
        meta = yagslcfg.Project(other).tune["numbersMeta"]["robotMassKg"]
        self.assertEqual(meta["at"], kept["robotMassKg"]["at"], "with the first laptop's stamp")

    def test_a_second_sync_changes_nothing(self):
        self.p.apply([("slothtune.json", ("robotMassKg",), 58.2)])
        robot = FakeLink()
        RN.sync(self.p, robot, now="2026-12-11T04:00:00Z")
        before = len(robot.sent)
        r = RN.sync(self.p, robot, now="2026-12-11T04:05:00Z")
        self.assertEqual((r["took"], r["sent"]), ([], []))
        self.assertEqual(len(robot.sent), before, "nothing new sent")
        self.assertEqual(r["message"], "This laptop and the robot have the same robot numbers.")

    def test_robot_code_without_the_library_keeps_none(self):
        r = RN.sync(self.p, FakeLink(where=""))
        self.assertFalse(r["keeps"])
        self.assertIn("deploy", r["message"])

    def test_a_read_only_link_keeps_none(self):
        link = FakeLink()
        link.readonly = True
        self.assertFalse(RN.sync(self.p, link)["keeps"])

    def test_a_refused_save_is_said(self):
        self.p.apply([("slothtune.json", ("robotMassKg",), 58.2)])
        link = FakeLink()
        link.save_robot_numbers = lambda text: (False, "Not saved on the robot: disk full")
        r = RN.sync(self.p, link)
        self.assertFalse(r["ok"])
        self.assertIn("disk full", r["message"])
        self.assertEqual(r["sent"], [])


class Contract(unittest.TestCase):
    def test_the_robot_keeps_its_file_outside_the_deploy_folder(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        java = os.path.join(here, "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune", "SlothTune.java")
        with open(java, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("new RobotNumbers(", src)
        self.assertIn("numbers.poll();", src)
        line = src[src.index("numbers = new RobotNumbers("):][:400]
        self.assertNotIn("deploy", line.split(";")[0], "a code deploy must never overwrite the robot's numbers")


if __name__ == "__main__":
    unittest.main()
