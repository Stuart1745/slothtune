"""The troubleshooting flow chart's content (decision 118): every check has a tier and a short name,
each problem climbs from the easiest tier to the hardest, nothing asks the robot to move before the
motionless checks are done, and "What is the robot doing?" reaches every problem."""

import re
import unittest

from slothtune import diagnose as D

MOVING = (D.BLOCKS, D.FIELD)
CTRE = re.compile(r"\b(Kraken|Talon|TalonFX|CANcoder|CANCoder|Pigeon|Tuner X|Phoenix)\b")


class TiersTest(unittest.TestCase):
    def test_three_tiers(self):
        self.assertEqual([t for t, _ in D.TIERS], [1, 2, 3])

    def test_every_check_has_a_tier_and_a_short_name(self):
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                self.assertIn(c["tier"], (1, 2, 3), (s["id"], c["q"]))
                self.assertTrue(c["short"], (s["id"], c["q"]))
                self.assertLessEqual(len(c["short"]), 32, (s["id"], c["short"]))

    def test_tiers_never_go_back_down(self):
        for s in D.SYMPTOMS:
            tiers = [c["tier"] for c in s["checks"]]
            self.assertEqual(tiers, sorted(tiers), s["id"])

    def test_nothing_moves_before_the_still_checks(self):
        for s in D.SYMPTOMS:
            moved = False
            for c in s["checks"]:
                if c["where"] in MOVING:
                    moved = True
                else:
                    self.assertFalse(moved and c["where"] in (D.DISABLED, D.LAPTOP),
                                     f"{s['id']}: '{c['short']}' is still, after a check that moves the robot")

    def test_a_figure_names_its_file_and_says_what_it_shows(self):
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                f = c.get("figure")
                if f:
                    self.assertTrue(f["src"].startswith("img/ts/") and f["src"].endswith(".svg"), f)
                    self.assertTrue(f.get("alt"), f)


class EntryTest(unittest.TestCase):
    def test_every_branch_opens_real_problems(self):
        keys = [k for k, *_ in D.ENTRY]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(7 <= len(D.ENTRY) <= 9, len(D.ENTRY))
        for key, label, looks, ids in D.ENTRY:
            self.assertTrue(label and looks and ids, key)
            for sid in ids:
                self.assertIn(sid, D.BY_ID, key)

    def test_every_problem_is_reachable_from_the_first_question(self):
        reached = {sid for *_, ids in D.ENTRY for sid in ids}
        self.assertEqual(set(D.BY_ID) - reached, set())

    def test_driving_and_sensor_problems_stuart_asked_for(self):
        branch = {k: ids for k, _, _, ids in D.ENTRY}
        # Decision 299 merged "Rotates when it shouldn't" into "Turns or curves when it shouldn't", and
        # "Goes backwards" and "Left and right are flipped" into "Goes the wrong way for the stick".
        self.assertIn("wont_drive_straight", branch["drift"])
        self.assertIn("robot_wrong_direction", branch["wrong"])
        self.assertIn("nothing_moves", branch["connect"])     # decision 710 merged "start" into it
        # Decision 667 added the switches and beams on a mechanism after the three asked for.
        self.assertEqual(branch["sensors"], ["drive_encoder", "gyro", "camera", "switch_wrong"])

    def test_the_new_problems_are_rev_only(self):
        new = ("wont_enable", "nothing_moves", "wont_drive_straight", "robot_wrong_direction",
               "cuts_out", "drive_encoder", "gyro", "camera")
        for sid in new:
            text = repr(D.BY_ID[sid])
            self.assertIsNone(CTRE.search(text), sid)


if __name__ == "__main__":
    unittest.main()
