"""Multi-stage lifts (liftrig.py, decision 413): what each rigging makes the motor hold along the height,
and finding a continuous lift's handoffs in a measured map of holding volts."""

import json
import random
import unittest

from slothtune import liftrig as R

G = R.G
M_STAGE, M_CARRIAGE, LOAD = 3.0, 2.0, 1.5


def two_equal(rigging, **more):
    return R.Lift([{"name": "stage", "travel_m": 0.6, "mass_kg": M_STAGE},
                   {"name": "carriage", "travel_m": 0.6, "mass_kg": M_CARRIAGE}], rigging, load_kg=LOAD, **more)


THREE = [{"name": "outer", "travel_m": 0.5, "mass_kg": 4.0}, {"name": "inner", "travel_m": 0.35, "mass_kg": 2.5},
         {"name": "carriage", "travel_m": 0.6, "mass_kg": 1.8}]


def energy(lift, h):
    """Potential energy of the sections and the load at carriage height h, in joules."""
    return G * (sum(m * z for m, z in zip(lift.masses, lift.heights(h))) + lift.load_kg * h)


def slope(f, x, step=1e-6):
    return (f(x + step) - f(x - step)) / (2 * step)


def sweep(lift, n=291, sigma=0.02, volts_per_newton=0.012, seed=7):
    """A made-up slow sweep: the volts that hold the lift at each height, with noise."""
    rng = random.Random(seed)
    heights = [lift.total() * i / (n - 1) for i in range(n)]
    return [(h, volts_per_newton * lift.hold_force(h) + rng.gauss(0, sigma)) for h in heights]


def staircase(levels, cuts, n=240, sigma=0.02, seed=7, spacing=0.005):
    """n points of noisy volts at `levels`, changing at the point indexes in `cuts`."""
    rng = random.Random(seed)
    return [(i * spacing, levels[sum(i >= c for c in cuts)] + rng.gauss(0, sigma)) for i in range(n)]


def indexes(found, spacing=0.005):
    """Which point each found step sits just before."""
    return [round(s["at"] / spacing + 0.5) for s in found["steps"]]


class CascadeTest(unittest.TestCase):
    def test_two_equal_sections(self):
        lift = two_equal("cascade")
        self.assertAlmostEqual(lift.total(), 1.2)
        for h in (0.0, 0.3, 0.6, 1.0, 1.2):
            self.assertAlmostEqual(lift.hold_force(h), G * (M_STAGE / 2 + M_CARRIAGE + LOAD))
            self.assertAlmostEqual(lift.mass(h), M_STAGE / 4 + M_CARRIAGE + LOAD)
            stage, carriage = lift.heights(h)
            self.assertAlmostEqual(stage, h / 2)
            self.assertEqual(carriage, h)
        self.assertAlmostEqual(lift.rope_per_height(), 0.5)
        self.assertAlmostEqual(lift.rope_per_height(0.9), 0.5)
        self.assertEqual(lift.handoffs(), [])
        phase, = lift.phases()
        self.assertEqual((phase["from"], phase["moving"]), (0.0, ["stage", "carriage"]))
        self.assertAlmostEqual(phase["to"], 1.2)
        self.assertAlmostEqual(phase["hold_force_N"], lift.hold_force(0.5))
        self.assertAlmostEqual(phase["mass_kg"], lift.mass(0.5))

    def test_three_unequal_sections(self):
        lift = R.Lift(THREE, "cascade", load_kg=0.7)
        top = lift.heights(lift.total())
        for got, want in zip(top, (0.5, 0.85, 1.45)):
            self.assertAlmostEqual(got, want)
        self.assertAlmostEqual(lift.rope_per_height(), 0.5 / 1.45)
        for h in (0.1, 0.5, 0.9, 1.4):
            self.assertAlmostEqual(lift.hold_force(h), slope(lambda v: energy(lift, v), h), 6)
            # Each section has done the same fraction of its own travel.
            below = 0.0
            for section, z in zip(THREE, lift.heights(h)):
                self.assertAlmostEqual((z - below) / section["travel_m"], h / 1.45)
                below = z
        self.assertAlmostEqual(lift.mass(0.3), 4.0 * (0.5 / 1.45) ** 2 + 2.5 * (0.85 / 1.45) ** 2 + 1.8 + 0.7)

    def test_one_section_is_just_a_weight(self):
        for rigging in R.RIGGINGS:
            lift = R.Lift([{"name": "carriage", "travel_m": 0.8, "mass_kg": 5.0}], rigging, load_kg=1.0)
            self.assertAlmostEqual(lift.hold_force(0.4), 6.0 * G)
            self.assertAlmostEqual(lift.mass(0.4), 6.0)
            self.assertEqual(lift.rope_per_height(), 1.0)
            self.assertEqual(len(lift.phases()), 1)


class ContinuousTest(unittest.TestCase):
    def test_two_equal_sections_go_one_after_the_other(self):
        lift = two_equal("continuous")
        first, second = lift.phases()
        self.assertEqual((first["from"], first["to"], first["moving"]), (0.0, 0.6, ["carriage"]))
        self.assertEqual((second["from"], second["moving"]), (0.6, ["stage", "carriage"]))
        self.assertAlmostEqual(second["to"], 1.2)
        self.assertAlmostEqual(first["hold_force_N"], G * (M_CARRIAGE + LOAD))
        self.assertAlmostEqual(second["hold_force_N"], G * (M_STAGE + M_CARRIAGE + LOAD))
        self.assertAlmostEqual(first["mass_kg"], M_CARRIAGE + LOAD)
        self.assertAlmostEqual(second["mass_kg"], M_STAGE + M_CARRIAGE + LOAD)
        self.assertEqual(lift.handoffs(), [0.6])
        self.assertEqual(lift.rope_per_height(), 1.0)
        for h, want in ((0.0, (0.0, 0.0)), (0.3, (0.0, 0.3)), (0.6, (0.0, 0.6)), (0.9, (0.3, 0.9)), (1.2, (0.6, 1.2))):
            stage, carriage = lift.heights(h)
            self.assertAlmostEqual(stage, want[0])
            self.assertEqual(carriage, want[1])
        self.assertAlmostEqual(lift.hold_force(0.3), first["hold_force_N"])
        self.assertAlmostEqual(lift.mass(0.3), first["mass_kg"])
        self.assertAlmostEqual(lift.hold_force(0.9), second["hold_force_N"])
        self.assertAlmostEqual(lift.mass(0.9), second["mass_kg"])

    def test_at_a_handoff_it_is_the_phase_above(self):
        lift = two_equal("continuous")
        light, heavy = (p["hold_force_N"] for p in lift.phases())
        self.assertEqual(lift.hold_force(0.6 - 1e-9), light)
        self.assertEqual(lift.hold_force(0.6), heavy)
        self.assertEqual(lift.mass(0.6), M_STAGE + M_CARRIAGE + LOAD)
        self.assertEqual(lift.hold_force(lift.total()), heavy)        # the top belongs to the last phase
        # Off either end it is held to the travel.
        self.assertEqual(lift.hold_force(-0.5), light)
        self.assertEqual(lift.hold_force(9.0), heavy)
        self.assertEqual(lift.heights(-0.5), [0.0, 0.0])
        self.assertEqual(lift.heights(9.0), [0.6, 1.2])

    def test_a_custom_order(self):
        lift = two_equal("continuous", order=[0, 1])       # held back by a spring, the carriage goes last
        first, second = lift.phases()
        self.assertEqual(first["moving"], ["stage", "carriage"])
        self.assertEqual(second["moving"], ["carriage"])
        self.assertAlmostEqual(first["hold_force_N"], G * (M_STAGE + M_CARRIAGE + LOAD))
        self.assertAlmostEqual(second["hold_force_N"], G * (M_CARRIAGE + LOAD))
        for h, want in ((0.3, (0.3, 0.3)), (0.6, (0.6, 0.6)), (0.9, (0.6, 0.9))):
            stage, carriage = lift.heights(h)
            self.assertAlmostEqual(stage, want[0])
            self.assertEqual(carriage, want[1])

    def test_three_unequal_sections(self):
        lift = R.Lift(THREE, "continuous", load_kg=0.7)
        self.assertEqual(lift.order, [2, 1, 0])
        phases = lift.phases()
        self.assertEqual([p["moving"] for p in phases], [["carriage"], ["inner", "carriage"], ["outer", "inner", "carriage"]])
        for phase, (start, end) in zip(phases, ((0.0, 0.6), (0.6, 0.95), (0.95, 1.45))):
            self.assertAlmostEqual(phase["from"], start)
            self.assertAlmostEqual(phase["to"], end)
        for got, want in zip(lift.handoffs(), (0.6, 0.95)):
            self.assertAlmostEqual(got, want)
        for got, want in zip(lift.heights(lift.total()), (0.5, 0.85, 1.45)):
            self.assertAlmostEqual(got, want)
        for h, moving_kg in ((0.2, 1.8), (0.59, 1.8), (0.61, 4.3), (0.9, 4.3), (1.0, 8.3), (1.4, 8.3)):
            self.assertAlmostEqual(lift.hold_force(h), slope(lambda v: energy(lift, v), h), 6)
            self.assertAlmostEqual(lift.hold_force(h), G * (moving_kg + 0.7))
            self.assertAlmostEqual(lift.mass(h), moving_kg + 0.7)

    def test_three_sections_in_an_order_of_their_own(self):
        lift = R.Lift(THREE, "continuous", order=[1, 2, 0], load_kg=0.7)
        self.assertEqual([p["moving"] for p in lift.phases()],
                         [["inner", "carriage"], ["carriage"], ["outer", "inner", "carriage"]])
        for got, want in zip(lift.handoffs(), (0.35, 0.95)):
            self.assertAlmostEqual(got, want)
        for h in (0.1, 0.3, 0.5, 0.9, 1.0, 1.4):
            self.assertAlmostEqual(lift.hold_force(h), slope(lambda v: energy(lift, v), h), 6)
        for got, want in zip(lift.heights(0.5), (0.0, 0.35, 0.5)):
            self.assertAlmostEqual(got, want)
        for got, want in zip(lift.heights(lift.total()), (0.5, 0.85, 1.45)):
            self.assertAlmostEqual(got, want)

    def test_no_section_passes_its_travel_or_goes_back_down(self):
        for lift in (R.Lift(THREE, "cascade"), R.Lift(THREE, "continuous"), R.Lift(THREE, "continuous", order=[0, 2, 1])):
            last = [0.0, 0.0, 0.0]
            for i in range(146):
                h = 0.01 * i
                now = lift.heights(h)
                self.assertEqual(now[-1], min(h, lift.total()))
                below = 0.0
                for z, was, section in zip(now, last, THREE):
                    self.assertGreaterEqual(z, was - 1e-12)
                    self.assertLessEqual(z - below, section["travel_m"] + 1e-12)
                    self.assertGreaterEqual(z - below, -1e-12)
                    below = z
                last = now

    def test_the_carriage_s_height_is_h_exactly(self):
        # Adding these phases up gives 0.8599999999999999; the carriage is at h by definition.
        lift = R.Lift([{"name": name, "travel_m": travel, "mass_kg": 1.0}
                       for name, travel in (("outer", 0.651), ("inner", 0.629), ("carriage", 0.307))], "continuous")
        self.assertEqual(lift.heights(0.86)[-1], 0.86)
        # Likewise the top: these travels add up to 1.33 from the carriage down and a hair less from the bottom up.
        lift = R.Lift([{"name": name, "travel_m": travel, "mass_kg": 1.0}
                       for name, travel in (("outer", 0.58), ("inner", 0.6), ("carriage", 0.15))], "continuous")
        self.assertEqual(lift.phases()[-1]["to"], lift.total())
        self.assertEqual(lift.heights(lift.total())[-1], lift.total())
        self.assertAlmostEqual(lift.heights(lift.total())[0], 0.58)


class LiftInputTest(unittest.TestCase):
    def test_what_it_refuses(self):
        good = {"name": "carriage", "travel_m": 0.5, "mass_kg": 2.0}
        for stages, more in (([], {}), ([good], {"rigging": "pulley"}), ([{**good, "travel_m": 0.0}], {}),
                             ([good, {**good, "travel_m": -0.2}], {}), ([{**good, "mass_kg": -1.0}], {}),
                             ([good], {"load_kg": -1.0}), ([good, good], {"rigging": "continuous", "order": [0, 0]}),
                             ([good, good], {"rigging": "continuous", "order": [1]}),
                             ([good, good], {"rigging": "continuous", "order": [1, 2]})):
            with self.assertRaises(ValueError, msg=f"{stages} {more}"):
                R.Lift(stages, **more)

    def test_results_are_plain_data(self):
        lift = R.Lift(THREE, "continuous", load_kg=0.7)
        found = R.detect_steps(sweep(lift))
        json.dumps([lift.phases(), lift.heights(0.7), lift.handoffs(), found, R.match_phases(lift, found)])


class DetectStepsTest(unittest.TestCase):
    def test_two_steps_in_a_noisy_map(self):
        found = R.detect_steps(staircase((0.35, 0.62, 0.95), (80, 160)))
        self.assertEqual(len(found["steps"]), 2)
        self.assertEqual(len(found["levels"]), 3)
        for at, want in zip(indexes(found), (80, 160)):
            self.assertLessEqual(abs(at - want), 2)
        for level, want in zip(found["levels"], (0.35, 0.62, 0.95)):
            self.assertAlmostEqual(level["volts"], want, delta=0.01)
        first, second = found["steps"]
        self.assertEqual((first["from"], first["to"]), (found["levels"][0]["volts"], found["levels"][1]["volts"]))
        self.assertEqual((second["from"], second["to"]), (found["levels"][1]["volts"], found["levels"][2]["volts"]))
        # The levels cover the whole sweep and meet at the steps.
        self.assertEqual(found["levels"][0]["from"], 0.0)
        self.assertAlmostEqual(found["levels"][-1]["to"], 239 * 0.005)
        self.assertEqual(found["levels"][0]["to"], first["at"])
        self.assertEqual(found["levels"][1]["from"], first["at"])

    def test_it_holds_for_other_noise_too(self):
        for seed in range(40):
            found = R.detect_steps(staircase((0.35, 0.62, 0.95), (80, 160), seed=seed))
            self.assertEqual(indexes(found), [80, 160], f"seed {seed}")

    def test_a_flat_noisy_map_is_one_level(self):
        for seed in (7, 8, 9):
            found = R.detect_steps(staircase((0.5,), (), seed=seed))
            self.assertEqual(found["steps"], [])
            level, = found["levels"]
            self.assertAlmostEqual(level["volts"], 0.5, delta=0.01)
            self.assertEqual(level["from"], 0.0)

    def test_the_order_of_the_points_does_not_matter(self):
        points = staircase((0.35, 0.62, 0.95), (80, 160))
        shuffled = list(points)
        random.Random(7).shuffle(shuffled)
        self.assertEqual(R.detect_steps(shuffled), R.detect_steps(points))

    def test_steps_down_and_a_step_near_each_end(self):
        found = R.detect_steps(staircase((0.9, 0.5, 0.7, 0.3), (60, 120, 180)))
        self.assertEqual(indexes(found), [60, 120, 180])
        self.assertLess(found["steps"][0]["to"], found["steps"][0]["from"])
        found = R.detect_steps(staircase((0.9, 0.5, 0.9), (6, 233)))
        self.assertEqual(indexes(found), [6, 233])

    def test_a_few_wild_points_are_not_steps(self):
        points = staircase((0.35, 0.62, 0.95), (80, 160))
        for i, kick in ((20, 0.8), (79, -0.5), (130, 0.6), (131, -0.7), (200, 1.0)):
            points[i] = (points[i][0], points[i][1] + kick)
        self.assertEqual(indexes(R.detect_steps(points)), [80, 160])

    def test_a_run_shorter_than_min_run_is_not_reported(self):
        blip = staircase((0.5, 0.8, 0.5), (100, 103))
        self.assertEqual(R.detect_steps(blip)["steps"], [])
        self.assertEqual(indexes(R.detect_steps(blip, min_run=3)), [100, 103])
        bump = staircase((0.5, 0.8, 0.5), (100, 106))
        self.assertEqual(indexes(R.detect_steps(bump)), [100, 106])
        self.assertEqual(R.detect_steps(bump, min_run=8)["steps"], [])

    def test_a_slow_drift_is_not_a_step(self):
        rng = random.Random(7)
        ramp = [(i * 0.005, 0.4 + 0.3 * i / 240 + rng.gauss(0, 0.02)) for i in range(240)]
        self.assertEqual(R.detect_steps(ramp)["steps"], [])

    def test_min_step_sets_what_counts(self):
        points = staircase((0.50, 0.62), (120,))
        self.assertEqual(indexes(R.detect_steps(points)), [120])
        self.assertEqual(R.detect_steps(points, min_step=0.2)["steps"], [])
        # Without noise the floor is 0.05 V: a smaller step needs asking for.
        clean = [(i * 0.005, 0.50 if i < 50 else 0.53) for i in range(100)]
        self.assertEqual(R.detect_steps(clean)["steps"], [])
        self.assertEqual(indexes(R.detect_steps(clean, min_step=0.02)), [50])
        # A step under the noise can still be found by asking, from more points.
        small = staircase((0.50, 0.53), (500,), n=1000)
        self.assertEqual(R.detect_steps(small)["steps"], [])
        found = R.detect_steps(small, min_step=0.02)
        self.assertEqual(len(found["steps"]), 1)
        self.assertLessEqual(abs(indexes(found)[0] - 500), 15)

    def test_too_little_to_go_on(self):
        self.assertEqual(R.detect_steps([]), {"levels": [], "steps": []})
        self.assertEqual(R.detect_steps([(0.2, 0.4)]), {"levels": [{"from": 0.2, "to": 0.2, "volts": 0.4}], "steps": []})
        gaps = [(0.0, 0.4), (0.1, None), (0.2, float("nan")), (None, 0.4), (0.3, 0.6)]
        self.assertEqual(R.detect_steps(gaps), {"levels": [{"from": 0.0, "to": 0.3, "volts": 0.5}], "steps": []})


class MatchPhasesTest(unittest.TestCase):
    def test_a_sweep_of_the_lift_itself_matches(self):
        lift = R.Lift(THREE, "continuous", load_kg=0.7)
        found = R.detect_steps(sweep(lift))
        result = R.match_phases(lift, found)
        self.assertTrue(result["ok"])
        self.assertEqual(result["extra"], [])
        self.assertEqual(len(result["pairs"]), 2)
        for pair, want in zip(result["pairs"], (0.6, 0.95)):
            self.assertAlmostEqual(pair["predicted"], want)
            self.assertAlmostEqual(pair["found"], want, delta=0.01)
            self.assertAlmostEqual(pair["off_m"], pair["found"] - pair["predicted"])
        self.assertEqual(R.match_phases(lift, found["steps"]), result)       # the steps alone will do

    def test_a_missing_handoff_is_flagged(self):
        lift = R.Lift(THREE, "continuous", load_kg=0.7)
        # The outer section never left its stop: the sweep ends before the second handoff shows.
        short = [p for p in sweep(lift) if p[0] < 0.9]
        result = R.match_phases(lift, R.detect_steps(short))
        self.assertFalse(result["ok"])
        self.assertEqual(result["extra"], [])
        self.assertAlmostEqual(result["pairs"][0]["found"], 0.6, delta=0.01)
        self.assertEqual((result["pairs"][1]["found"], result["pairs"][1]["off_m"]), (None, None))
        self.assertAlmostEqual(result["pairs"][1]["predicted"], 0.95)

    def test_a_step_no_handoff_explains_is_extra(self):
        measured = R.detect_steps(sweep(two_equal("continuous")))
        self.assertEqual(len(measured["steps"]), 1)
        # Described as a cascade, which has no handoffs, but it steps like a continuous lift.
        result = R.match_phases(two_equal("cascade"), measured)
        self.assertEqual((result["pairs"], result["ok"]), ([], False))
        self.assertEqual(result["extra"], measured["steps"])
        flat = R.match_phases(two_equal("cascade"), R.detect_steps(sweep(two_equal("cascade"))))
        self.assertEqual(flat, {"pairs": [], "extra": [], "ok": True})

    def test_a_handoff_in_the_wrong_place_is_both_missing_and_extra(self):
        lift = two_equal("continuous")
        step = {"at": 0.66, "from": 0.4, "to": 0.8}
        result = R.match_phases(lift, [step])
        self.assertEqual(result, {"pairs": [{"predicted": 0.6, "found": None, "off_m": None}], "extra": [step], "ok": False})
        result = R.match_phases(lift, [step], tol_m=0.1)
        self.assertTrue(result["ok"])
        self.assertAlmostEqual(result["pairs"][0]["off_m"], 0.06)

    def test_each_step_is_used_once_by_the_nearest_handoff(self):
        lift = R.Lift([{"name": "a", "travel_m": 0.30, "mass_kg": 1.0}, {"name": "b", "travel_m": 0.04, "mass_kg": 1.0},
                       {"name": "c", "travel_m": 0.30, "mass_kg": 1.0}], "continuous")
        self.assertEqual([round(h, 9) for h in lift.handoffs()], [0.3, 0.34])
        result = R.match_phases(lift, [{"at": 0.325, "from": 0.2, "to": 0.5}])     # within reach of both
        self.assertEqual([p["found"] for p in result["pairs"]], [None, 0.325])
        self.assertFalse(result["ok"])
        self.assertEqual(result["extra"], [])


if __name__ == "__main__":
    unittest.main()
