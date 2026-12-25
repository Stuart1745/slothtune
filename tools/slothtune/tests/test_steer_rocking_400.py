"""Decision 400: Black team's 12-05 steering runs scored the same gains 0%, 12% and 18% overshoot on
small steps, seconds apart. Every pod rocked 1 to 3.5 degrees once settled, and a swing that happened to
follow a 10 degree step read as overshoot. The rocking is measured and graded for what it is, a small
step's overshoot counts by how far it goes past it, and a loop on the motor's encoder is told when it
hunts. Each run here is made up step by step, so what it should say is known."""

import math
import unittest

from slothtune import advisor

HZ = 200.0
PATTERN = [10, 0, -10, 0, 45, 0, -45, 0, 90, 0, -90, 0]
PODS = ["frontleft", "frontright", "backleft", "backright"]
G = {"Steer/kP": 0.0067, "Steer/kI": 0.0001, "Steer/kD": 0.078, "Steer/IZone": 3.0, "Steer/RampS": 0.0}


def doc(rocks=(0.0,), os_small=0.0, env="BLOCKS", feedback="motor", hold=0.6):
    """A steer_step run, one pod per entry of ``rocks``: each steps through PATTERN and, once it has
    arrived, rocks that many degrees from top to bottom, a swing every 60 ms. ``os_small`` is a real
    overshoot (a fraction of the step) on the 10 degree steps."""
    t, sp = [], []
    for k, target in enumerate([0] + PATTERN):
        for _ in range(int((0.5 if k == 0 else hold) * HZ)):
            t.append(len(t) / HZ)
            sp.append(270.0 + target)
    ch = {"t": t}
    for m, rock in enumerate(rocks):
        motor, wheel, y, r0, start, prev = [], [], sp[0], sp[0], 0, sp[0]
        for i in range(len(t)):
            if sp[i] != prev:
                start, r0, prev = i, y, sp[i]
            dt, d = (i - start) / HZ, sp[i] - r0
            bump = (dt / 0.12) * math.exp(1 - dt / 0.12) if dt > 0 else 0.0
            y = r0 + d * (1 - math.exp(-dt / 0.03)) + (d * os_small * bump if abs(d) <= 20 else 0.0) if d else sp[i]
            motor.append(y)
            swing = (rock / 2) * (1 if ((i - start) // 12) % 2 else -1) if start and dt > 0.12 else 0.0
            wheel.append(y + swing)
        ch[f"m{m}.sp"], ch[f"m{m}.motor"], ch[f"m{m}.steer"] = list(sp), motor, wheel
    meta = {"steer_feedback_absolute": 1.0 if feedback == "absolute" else 0.0}
    return {"test": "steer_step", "env": env, "channels": ch, "robot": {"modules": PODS[:len(rocks)]}, "meta": meta}


def report(d, gains=G, slack=0.5):
    return advisor.steer_report(d, gains, known_slack={p: slack for p in PODS} if slack else None)


def goal(rep, starts):
    return next((x for x in rep["targets"] if x["name"].startswith(starts)), None)


class RestTest(unittest.TestCase):
    def test_it_reads_how_far_a_settled_wheel_rocks(self):
        d = doc((2.0,))["channels"]
        self.assertAlmostEqual(advisor.steer_rest(d["t"], d["m0.sp"], d["m0.steer"]), 2.0, delta=0.3)
        still = doc((0.0,))["channels"]
        self.assertLess(advisor.steer_rest(still["t"], still["m0.sp"], still["m0.steer"]), 0.05)

    def test_too_few_steps_say_nothing(self):
        d = doc((2.0,))["channels"]
        n = int(0.5 * HZ) + 2 * int(0.6 * HZ)
        self.assertIsNone(advisor.steer_rest(d["t"][:n], d["m0.sp"][:n], d["m0.steer"][:n]))


class GoalTest(unittest.TestCase):
    def test_a_real_robot_with_a_known_slack_is_graded_on_it(self):
        rep = report(doc((2.0,)))
        g = goal(rep, "rocking when settled")
        self.assertAlmostEqual(g["value"], 2.0, delta=0.3)
        self.assertEqual(g["target"], 1.0, "the slack plus the encoder's step, never under 1 degree")
        self.assertFalse(g["met"])
        self.assertAlmostEqual(rep["rocking"]["pods"]["frontleft"], 2.0, delta=0.3)
        self.assertTrue(goal(report(doc((0.4,))), "rocking when settled")["met"])
        self.assertEqual(goal(report(doc((2.0,)), slack=1.2), "rocking when settled")["target"], 1.55)

    def test_rocking_costs_at_least_what_it_is_over_its_goal(self):
        a, b = report(doc((0.4,))), report(doc((2.0,)))
        self.assertGreater(b["cost"] - a["cost"], 1.5, "2.0 against 0.4, on a goal of 1 degree")

    def test_not_in_the_simulator_in_practice_or_without_a_slack(self):
        self.assertIsNone(goal(report(doc((2.0,), env="SIM")), "rocking when settled"))
        self.assertIsNone(goal(report(dict(doc((2.0,)), practice=True)), "rocking when settled"))
        no_slack = report(doc((0.0,)), slack=None)
        self.assertIsNone(goal(no_slack, "rocking when settled"))
        self.assertIsNone(no_slack["rocking"])

    def test_the_typical_pod_is_graded_so_one_bad_moment_does_not_swing_the_score(self):
        rep = report(doc((0.5, 0.6, 0.7, 3.0)))
        self.assertAlmostEqual(rep["worst"]["rock"], 0.65, delta=0.2)
        self.assertTrue(goal(rep, "rocking when settled")["met"])


class OvershootTest(unittest.TestCase):
    def test_a_rocking_wheel_is_not_overshooting(self):
        rep = report(doc((2.4,)))
        seen = rep["modules"]["frontleft"]["summary"]["small"]["overshoot_abs"]
        self.assertGreater(seen, advisor.SMALL_OS_DEG, "a swing does carry it past the target")
        self.assertEqual(rep["worst"]["os_small"], 0.0)

    def test_going_well_past_the_rocking_still_counts(self):
        rep = report(doc((2.4,), os_small=0.6))
        self.assertGreater(rep["worst"]["os_small"], 20.0)

    def test_a_small_steps_overshoot_counts_by_how_far_past_the_line_it_goes(self):
        """A yes or no at the line scored the same gains 0% and 26%."""
        under, just, well = (report(doc((0.0,), os_small=x))["worst"]["os_small"] for x in (0.09, 0.12, 0.30))
        self.assertEqual(under, 0.0)
        self.assertTrue(0.0 < just < 2.0, just)
        self.assertTrue(15.0 < well < 30.0, well)

    def test_with_only_small_steps_all_of_it_counts(self):
        d = doc((0.0,), os_small=0.12)
        n = int(0.5 * HZ) + 4 * int(0.6 * HZ)
        d["channels"] = {k: v[:n] for k, v in d["channels"].items()}
        rep = report(d)
        self.assertGreater(rep["worst"]["os_small"], 10.0)
        self.assertEqual(rep["worst"]["os_small"], rep["modules"]["frontleft"]["summary"]["small"]["overshoot_pct"])


class HuntingTest(unittest.TestCase):
    def test_a_loop_on_the_motor_encoder_that_rocks_past_the_goal_is_told_so(self):
        rep = report(doc((2.0,)))
        self.assertIn("frontleft", rep["hunting"])
        self.assertTrue(rep["next"]["title"].startswith("Hunts across the gear slack"), rep["next"]["title"])
        self.assertIn("motor's encoder", rep["next"]["why"])
        self.assertEqual(rep["next"]["action"]["values"], {"Steer/kI": 0.00005})

    def test_with_no_integral_term_it_is_kp(self):
        rep = report(doc((2.0,)), gains=dict(G, **{"Steer/kI": 0.0}))
        self.assertAlmostEqual(rep["next"]["action"]["values"]["Steer/kP"], 0.0067 * 0.8)

    def test_rocking_inside_the_goal_is_left_alone(self):
        self.assertNotIn("hunting", report(doc((0.7,))))

    def test_a_loop_on_the_absolute_encoder_is_told_as_before(self):
        rep = report(doc((0.7,), feedback="absolute"))
        self.assertIn("frontleft", rep["hunting"])
        self.assertIn("inside the loop", rep["next"]["why"])


if __name__ == "__main__":
    unittest.main()
