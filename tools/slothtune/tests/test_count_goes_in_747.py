"""Decision 747: a fix that counts gear teeth says where the count goes. "Count the pinion and spur teeth
and measure the wheel." stopped there, and named no file, so the rule that a fix which changes a file says
to deploy (decision 744) never saw it."""
import json
import unittest
from pathlib import Path

from slothtune import diagnose as D

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FILE = "physicalproperties.json"


def named(sid, short):
    return next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)


class Fix(unittest.TestCase):
    def test_the_counted_ratio_goes_into_the_file_and_is_deployed(self):
        steps = D.sentences(named("robot_slow", "kV matches the motor")["fix"])
        self.assertEqual(len(steps), 4)
        self.assertTrue(steps[0].startswith("Count the pinion and spur teeth (MAXSwerve base kit, 22T spur: "), steps[0])
        self.assertTrue(steps[0].endswith(" and measure the wheel's diameter with calipers."), steps[0])
        self.assertEqual(steps[1:], ["Put the ratio and the diameter, in inches, in physicalproperties.json.",
                                     "Deploy the code.", "Then run the Feedforward test on the floor again."])

    def test_the_straight_test_ends_with_the_file_too(self):
        steps = D.sentences(named("gear_ratio", "Straight test within 3%")["fix"])
        self.assertEqual(steps, ["Read the likely gearing the report names.",
                                 "Count a pinion before changing the wheel diameter.",
                                 "Put the real ratio in physicalproperties.json, or apply the measured wheel scale.",
                                 "Deploy the code."])

    def test_no_fix_counts_teeth_and_stops(self):
        seen = 0
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                if "Count" in c["fix"] and "pinion" in c["fix"]:
                    seen += 1
                    self.assertTrue(FILE in c["fix"] or "Fix the part" in c["fix"], (s["id"], c["short"]))
        self.assertGreaterEqual(seen, 4)


class Files(unittest.TestCase):
    """Both years' files keep the drive ratio and the wheel's diameter in the file the fix names."""

    def drive(self, robot, key):
        path = FIXTURES / robot / "src" / "main" / "deploy" / "swerve" / "modules" / FILE
        return json.loads(path.read_text(encoding="utf-8"))[key]["drive"]

    def test_this_years(self):
        d = self.drive(Path("robots") / "Peashooter", "conversionFactors")
        self.assertIn("gearRatio", d)
        self.assertIn("diameter", d)

    def test_next_years(self):
        d = self.drive("yagsl2027", "gearing")
        self.assertIn("gearRatio", d)
        self.assertIn("diameter", d)


if __name__ == "__main__":
    unittest.main()
