"""Decision 751: a fix that changes a swerve current limit says where the limit lives, and to deploy. Five
said to raise, lower or cap one and nothing more."""
import json
import re
import unittest
from pathlib import Path

from slothtune import diagnose as D

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CHANGES = re.compile(r"\b(?:lower|raise|cap) the (?:drive|steering) current limit", re.I)


def fix(sid, short):
    return next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)["fix"]


class Rule(unittest.TestCase):
    def test_a_fix_that_changes_one_names_the_file_and_deploys(self):
        seen = 0
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                if CHANGES.search(c["fix"]):
                    seen += 1
                    self.assertIn(D.LIMIT_AT, c["fix"], (s["id"], c["short"]))
                    self.assertRegex(c["fix"], r"[Dd]eploy", (s["id"], c["short"]))
        self.assertGreaterEqual(seen, 4)

    def test_the_file_holds_it_under_those_names(self):
        self.assertEqual(D.LIMIT_AT, "in physicalproperties.json (currentLimit, or statorCurrentLimit on 2027 code)")
        for robot, key in ((Path("robots") / "Peashooter", "currentLimit"), (Path("yagsl2027"), "statorCurrentLimit")):
            path = FIXTURES / robot / "src" / "main" / "deploy" / "swerve" / "modules" / "physicalproperties.json"
            got = json.loads(path.read_text(encoding="utf-8"))[key]
            self.assertIn("drive", got)
            self.assertIn("angle", got)


class Samples(unittest.TestCase):
    def test_the_steering_limit(self):
        self.assertEqual(D.sentences(fix("pod_slow", "Steering limit 15 A or more")),
                         ["Raise the steering current limit in physicalproperties.json (currentLimit, or statorCurrentLimit on "
                          "2027 code), up to the team's limit for the motor.", "Deploy the code."])

    def test_the_limit_under_traction_is_measured_not_guessed(self):
        # The Config tab's own line: "Don't change the limit from this estimate: the slip test measures it".
        self.assertEqual(D.sentences(fix("auto_inaccurate", "Current limit under traction")),
                         ["Run the slip test (the Guide's 'Find where the wheels slip') and use the limit it recommends.",
                          "Deploy the code."])

    def test_the_breaker_and_the_wall(self):
        self.assertEqual(D.sentences(fix("hit_wall", "Main breaker still on"))[-2:],
                         ["Lower the drive current limit in physicalproperties.json (currentLimit, or statorCurrentLimit on 2027 "
                          "code) to near the slip current.", "Deploy the code."])
        self.assertEqual(len(D.sentences(fix("hit_wall", "No brownout at the hit"))), 3)
        self.assertIn("the slip current the slip test measures. Deploy the code.", fix("hit_wall", "No brownout at the hit"))


if __name__ == "__main__":
    unittest.main()
