"""Decision 299 (Stuart 12-10: "some of those topics look to belong to other groups or some groups need to
be combined and it looks like we have some issues listed multiple times with a very similar but different
name"): problems that were one thing under two titles are merged, each problem sits under exactly one
branch of Start here, and an old link to a merged problem still opens the one that took it in."""
import unittest

from slothtune import diagnose as D


class Regroup299Test(unittest.TestCase):
    def test_each_problem_is_under_exactly_one_branch(self):
        seen = [sid for *_, ids in D.ENTRY for sid in ids]
        self.assertEqual(sorted(seen), sorted(D.BY_ID), "every problem once, none twice")

    def test_no_branch_shares_a_problem_title(self):
        labels = {label for _, label, _, _ in D.ENTRY}
        self.assertEqual(labels & {s["title"] for s in D.SYMPTOMS}, set())

    def test_the_merged_problems_are_gone_and_their_links_land(self):
        for old, new in D.MERGED.items():
            self.assertNotIn(old, D.BY_ID)
            self.assertNotIn(old, D.GROUPS)
            self.assertEqual(D.evaluate(old)["id"], new)
            for s in D.SYMPTOMS:
                for c in s["checks"]:
                    self.assertNotEqual((c.get("action") or {}).get("symptom"), old, (s["id"], c["short"]))

    def test_a_merged_problem_keeps_both_sides_checks(self):
        shorts = lambda sid: [c["short"] for c in D.BY_ID[sid]["checks"]]
        self.assertIn("Forward stick negated", shorts("robot_wrong_direction"))
        self.assertIn("Side and turn sticks negated", shorts("robot_wrong_direction"))
        self.assertIn("Red alliance forward is away", shorts("field_relative_wrong"))
        self.assertIn("Drive limits fit 120 A breaker", shorts("cuts_out"))
        self.assertIn("Turning stick has a deadband", shorts("wont_drive_straight"))
        self.assertIn("Spins only under heading control", shorts("wont_drive_straight"))
        self.assertTrue(any("kD" in (c["q"]) for c in D.BY_ID["pod_oscillates"]["checks"]))

    def test_no_check_is_asked_twice_in_one_problem(self):
        for s in D.SYMPTOMS:
            qs = [c["short"] for c in s["checks"]]
            self.assertEqual(len(qs), len(set(qs)), s["id"])

    def test_the_leds_are_not_a_connection_or_power_cut(self):
        kinds, _ = D.GROUPS["leds_dark"]
        self.assertNotIn("connect", kinds)
        self.assertNotIn("power", kinds)

    def test_a_hot_motor_opens_the_hot_motor_problem(self):
        from slothtune import monitor
        self.assertEqual(monitor.RULES["hot"][0], "motor_hot")
        self.assertEqual(monitor.RULES["low_battery"][0], "cuts_out")


if __name__ == "__main__":
    unittest.main()
