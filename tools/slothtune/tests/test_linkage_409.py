"""Arm geometry, gravity load and inertia (linkage.py, decision 409): chains of joints and four-bars,
checked against the textbook closed forms and against the slope of potential energy."""

import json
import math
import unittest

from slothtune import linkage as L

G = L.G


def energy(mech, q):
    """Potential energy of everything the mechanism carries at q, in joules."""
    return G * sum(kg * z for _, z, kg in mech.mass_points(q))


def slope(f, x, step=1e-6):
    return (f(x + step) - f(x - step)) / (2 * step)


def nudged(q, i, value):
    return [value if k == i else v for k, v in enumerate(q)]


def two_link(m1=2.0, lc1=0.3, l1=0.6, m2=1.2, lc2=0.25, l2=0.45, i1=0.0, i2=0.0):
    return L.Chain(joints=[{"name": "shoulder", "kind": "rotary", "length": l1},
                           {"name": "elbow", "kind": "rotary", "length": l2}],
                   masses=[{"joint": 0, "kg": m1, "along": lc1, "moi": i1}, {"joint": 1, "kg": m2, "along": lc2, "moi": i2}])


POSES = [(0.0, 0.0), (0.4, -0.9), (-1.1, 2.0), (math.pi / 2, 0.3), (2.5, -2.8), (-0.7, math.pi)]

# A shoulder that reads backwards, a slide set at a small angle to it, and a wrist: every kind of term at once.
MIXED = L.Chain(base=(0.1, 0.25),
                joints=[{"name": "shoulder", "kind": "rotary", "length": 0.5, "zero": 0.2, "sign": -1},
                        {"name": "slide", "kind": "linear", "angle": 0.1, "length": 0.3},
                        {"name": "wrist", "kind": "rotary", "length": 0.2, "zero": -0.4}],
                masses=[{"joint": 0, "kg": 2.0, "along": 0.25, "off": 0.03, "moi": 0.05},
                        {"joint": 1, "kg": 1.5, "along": 0.2},
                        {"joint": 1, "kg": 1.0, "along": 0.25, "off": -0.02, "rides": True, "moi": 0.01},
                        {"joint": 2, "kg": 0.8, "along": 0.15, "off": 0.04, "moi": 0.004}])
MIXED_POSES = [(0.0, 0.0, 0.0), (0.6, 0.2, -0.8), (-1.3, 0.45, 1.9), (2.2, 0.05, 0.4)]


class TwoLinkTest(unittest.TestCase):
    def test_the_drawing_follows_the_readings(self):
        arm = two_link()
        p = arm.pose((math.pi / 2, -math.pi / 2))
        self.assertEqual(len(p["points"]), 3)
        for got, want in zip(p["points"], [(0.0, 0.0), (0.0, 0.6), (0.45, 0.6)]):
            self.assertAlmostEqual(got[0], want[0])
            self.assertAlmostEqual(got[1], want[1])
        self.assertAlmostEqual(p["angles"][0], math.pi / 2)
        self.assertAlmostEqual(p["angles"][1], 0.0)
        x, z, angle = arm.tip((math.pi / 2, -math.pi / 2))
        self.assertAlmostEqual(x, 0.45)
        self.assertAlmostEqual(z, 0.6)
        self.assertAlmostEqual(angle, 0.0)
        seg = arm.segments((0.0, 0.0))
        self.assertEqual([s["name"] for s in seg], ["shoulder", "elbow"])
        self.assertEqual(seg[0]["b"], seg[1]["a"])
        self.assertAlmostEqual(seg[1]["b"][0], 1.05)

    def test_holding_torque_is_the_textbook_one(self):
        m1, lc1, l1, m2, lc2 = 2.0, 0.3, 0.6, 1.2, 0.25
        arm = two_link()
        for q1, q2 in POSES:
            shoulder, elbow = arm.hold((q1, q2))
            self.assertAlmostEqual(elbow, m2 * lc2 * G * math.cos(q1 + q2), 9)
            self.assertAlmostEqual(shoulder, (m1 * lc1 + m2 * l1) * G * math.cos(q1) + m2 * lc2 * G * math.cos(q1 + q2), 9)

    def test_inertia_is_the_textbook_one(self):
        m1, lc1, l1, m2, lc2 = 2.0, 0.3, 0.6, 1.2, 0.25
        for i1, i2 in ((0.0, 0.0), (0.07, 0.02)):
            arm = two_link(i1=i1, i2=i2)
            for q1, q2 in POSES:
                m = arm.inertia((q1, q2))
                self.assertAlmostEqual(m[0][0], m1 * lc1 ** 2 + m2 * (l1 ** 2 + lc2 ** 2 + 2 * l1 * lc2 * math.cos(q2)) + i1 + i2, 9)
                self.assertAlmostEqual(m[0][1], m2 * (lc2 ** 2 + l1 * lc2 * math.cos(q2)) + i2, 9)
                self.assertAlmostEqual(m[1][0], m[0][1], 12)
                self.assertAlmostEqual(m[1][1], m2 * lc2 ** 2 + i2, 9)

    def test_center_of_mass(self):
        x, z, kg = two_link().center_of_mass((0.0, math.pi / 2))
        self.assertAlmostEqual(kg, 3.2)
        self.assertAlmostEqual(x, (2.0 * 0.3 + 1.2 * 0.6) / 3.2)
        self.assertAlmostEqual(z, 1.2 * 0.25 / 3.2)
        bare = L.Chain(base=(0.2, 0.3), joints=[{"kind": "rotary", "length": 0.5}])
        self.assertEqual(bare.center_of_mass(0.4), (0.2, 0.3, 0.0))
        self.assertEqual(bare.hold(0.4), [0.0])


class MixedChainTest(unittest.TestCase):
    def test_hold_is_the_slope_of_potential_energy(self):
        for q in MIXED_POSES:
            hold = MIXED.hold(q)
            self.assertEqual(len(hold), 3)
            for i in range(3):
                want = slope(lambda v: energy(MIXED, nudged(q, i, v)), q[i])
                self.assertAlmostEqual(hold[i], want, 6, f"joint {i} at {q}")

    def test_inertia_is_symmetric_positive_and_matches_the_motion(self):
        step = 1e-6
        for q in MIXED_POSES:
            m = MIXED.inertia(q)
            moved = []      # for each joint: how every mass and its link's direction change per unit of it
            for i in range(3):
                up, down = nudged(q, i, q[i] + step), nudged(q, i, q[i] - step)
                a, b = MIXED.mass_points(up), MIXED.mass_points(down)
                turn_a, turn_b = MIXED.pose(up)["angles"], MIXED.pose(down)["angles"]
                moved.append([((pa[0] - pb[0]) / (2 * step), (pa[1] - pb[1]) / (2 * step),
                               (turn_a[mass["joint"]] - turn_b[mass["joint"]]) / (2 * step))
                              for pa, pb, mass in zip(a, b, MIXED.masses)])
            for i in range(3):
                for j in range(3):
                    want = sum(mass["kg"] * (ri[0] * rj[0] + ri[1] * rj[1]) + mass["moi"] * ri[2] * rj[2]
                               for ri, rj, mass in zip(moved[i], moved[j], MIXED.masses))
                    self.assertAlmostEqual(m[i][j], want, 6)
                    self.assertAlmostEqual(m[i][j], m[j][i], 12)
            # Positive definite: every leading corner of the matrix has a positive determinant.
            det2 = m[0][0] * m[1][1] - m[0][1] * m[1][0]
            det3 = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                    + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
            self.assertGreater(m[0][0], 0)
            self.assertGreater(det2, 0)
            self.assertGreater(det3, 0)

    def test_a_backwards_joint_reads_backwards(self):
        # sign -1 with zero 0.2: a reading of 0.5 points the first link at 0.2 - 0.5.
        p = MIXED.pose((0.5, 0.0, 0.0))
        self.assertAlmostEqual(p["angles"][0], -0.3)
        self.assertAlmostEqual(p["angles"][1], -0.2)
        self.assertAlmostEqual(p["angles"][2], -0.6)
        self.assertEqual(p["points"][0], (0.1, 0.25))

    def test_results_are_plain_data(self):
        q = MIXED_POSES[1]
        for value in (MIXED.pose(q), MIXED.segments(q), MIXED.tip(q), MIXED.mass_points(q), MIXED.center_of_mass(q),
                      MIXED.hold(q), MIXED.inertia(q), L.gravity_table(MIXED, -1, 1, 5, joint=0, others=q)):
            json.dumps(value)


class ElevatorTest(unittest.TestCase):
    def test_an_elevator_holds_the_weight_that_rides_on_it(self):
        lift = L.Chain(joints=[{"name": "elevator", "kind": "linear", "angle": math.pi / 2}],
                       masses=[{"joint": 0, "kg": 6.0, "along": 0.1, "rides": True},
                               {"joint": 0, "kg": 40.0, "along": 0.5}])       # the frame: it stays put
        for h in (0.0, 0.4, 1.1):
            self.assertAlmostEqual(lift.hold(h)[0], 6.0 * G)
            self.assertAlmostEqual(lift.inertia([h])[0][0], 6.0)
            self.assertAlmostEqual(lift.tip(h)[1], h)
            self.assertAlmostEqual(lift.mass_points(h)[0][1], 0.1 + h)
            self.assertAlmostEqual(lift.mass_points(h)[1][1], 0.5)

    def test_an_arm_on_an_elevator(self):
        rig = L.Chain(joints=[{"name": "elevator", "kind": "linear", "angle": math.pi / 2, "length": 0.2},
                              {"name": "arm", "kind": "rotary", "length": 0.5, "zero": -math.pi / 2}],
                      masses=[{"joint": 0, "kg": 4.0, "along": 0.1, "rides": True}, {"joint": 1, "kg": 2.0, "along": 0.3}])
        for h, q in ((0.0, 0.0), (0.5, 0.8), (0.9, -1.2)):
            force, torque = rig.hold((h, q))
            self.assertAlmostEqual(force, 6.0 * G)                      # the carriage and the arm on it
            self.assertAlmostEqual(torque, 2.0 * G * 0.3 * math.cos(q))
            x, z, angle = rig.tip((h, q))
            self.assertAlmostEqual(x, 0.5 * math.cos(q))
            self.assertAlmostEqual(z, 0.2 + h + 0.5 * math.sin(q))
            self.assertAlmostEqual(angle, q)

    def test_a_telescoping_arm_gets_heavier_to_hold_as_it_extends(self):
        arm = L.Chain(joints=[{"name": "pivot", "kind": "rotary", "length": 0.0},
                              {"name": "extension", "kind": "linear", "length": 0.4}],
                      masses=[{"joint": 1, "kg": 3.0, "along": 0.2},                     # the outer tube
                              {"joint": 1, "kg": 2.0, "along": 0.35, "rides": True}])      # the inner one
        for q, x in ((0.3, 0.0), (0.3, 0.5), (1.2, 0.25)):
            torque, force = arm.hold((q, x))
            self.assertAlmostEqual(torque, G * math.cos(q) * (3.0 * 0.2 + 2.0 * (0.35 + x)))
            self.assertAlmostEqual(force, 2.0 * G * math.sin(q))
            self.assertAlmostEqual(math.hypot(*arm.tip((q, x))[:2]), 0.4 + x)


class InverseTest(unittest.TestCase):
    ARM = L.Chain(base=(0.1, 0.2), joints=[{"name": "shoulder", "kind": "rotary", "length": 0.5, "zero": 0.3, "sign": -1},
                                           {"name": "elbow", "kind": "rotary", "length": 0.35, "zero": -0.2, "sign": -1}])

    def test_both_elbows_reach_the_point_asked_for(self):
        for x, z in ((0.6, 0.5), (-0.3, 0.6), (0.2, -0.4), (0.1, 1.0), (0.3, 0.25)):
            found = []
            for elbow in (1, -1):
                q = self.ARM.inverse(x, z, elbow)
                self.assertIsNotNone(q, f"({x}, {z}) elbow {elbow}")
                tx, tz, _ = self.ARM.tip(q)
                self.assertAlmostEqual(tx, x, 9)
                self.assertAlmostEqual(tz, z, 9)
                for reading in q:
                    self.assertTrue(-math.pi < reading <= math.pi)
                found.append(q)
            self.assertNotAlmostEqual(found[0][1], found[1][1], 3)

    def test_the_elbow_picks_which_way_the_second_link_bends(self):
        for elbow in (1, -1):
            q = self.ARM.inverse(0.6, 0.5, elbow)
            first, second = self.ARM.pose(q)["angles"]
            self.assertGreater(elbow * math.sin(second - first), 0)

    def test_it_gives_back_the_readings_a_pose_came_from(self):
        for q in ((0.4, 1.0), (-2.0, -1.5), (2.9, 2.6)):
            x, z, _ = self.ARM.tip(q)
            bend = -0.2 - q[1]          # the elbow's zero and backwards sign
            back = self.ARM.inverse(x, z, 1 if math.sin(bend) > 0 else -1)
            self.assertAlmostEqual(back[0], q[0], 9)
            self.assertAlmostEqual(back[1], q[1], 9)

    def test_out_of_reach_is_none(self):
        shortest, longest = self.ARM.reach()
        self.assertAlmostEqual(shortest, 0.15)
        self.assertAlmostEqual(longest, 0.85)
        self.assertIsNone(self.ARM.inverse(0.1 + 0.9, 0.2))            # past full stretch
        self.assertIsNone(self.ARM.inverse(0.1 + 0.05, 0.2 + 0.05))    # inside the folded arm
        self.assertIsNotNone(self.ARM.inverse(0.1 + 0.85, 0.2))        # exactly at full stretch
        self.assertIsNotNone(self.ARM.inverse(0.1, 0.2 - 0.15))        # exactly folded

    def test_only_for_two_turning_joints(self):
        for chain in (L.Chain(joints=[{"kind": "rotary", "length": 0.5}]),
                      L.Chain(joints=[{"kind": "linear", "angle": math.pi / 2}, {"kind": "rotary", "length": 0.5}]),
                      MIXED):
            with self.assertRaises(ValueError):
                chain.inverse(0.2, 0.2)
            with self.assertRaises(ValueError):
                chain.reach()


class ChainInputTest(unittest.TestCase):
    def test_what_it_refuses(self):
        turning = {"kind": "rotary", "length": 0.3}
        for joints in ([], [turning] * 4, [{"kind": "hinge", "length": 0.3}], [{"kind": "rotary", "length": 0.3, "sign": 2}]):
            with self.assertRaises(ValueError):
                L.Chain(joints=joints)
        with self.assertRaises(ValueError):
            L.Chain(joints=[turning], masses=[{"joint": 1, "kg": 1.0, "along": 0.1}])
        with self.assertRaises(ValueError):
            L.Chain(joints=[turning, turning]).pose([0.1])
        with self.assertRaises(ValueError):
            L.Chain(joints=[turning, turning]).hold(0.1)


def parallelogram(masses=()):
    # Two equal arms on pivots one above the other, pointing forward: the coupler stays upright.
    return L.FourBar(0.3, 0.2, 0.3, (0.0, 0.2), branch=-1, masses=masses)


CRANK_ROCKER = dict(crank=0.1, coupler=0.35, rocker=0.3, ground=(0.4, 0.0))       # the crank is the shortest link
LIMITED = dict(crank=0.3, coupler=0.2, rocker=0.25, ground=(0.5, 0.0))            # too short to go all the way round
LOADS = [{"link": "crank", "kg": 0.5, "along": 0.06, "off": 0.01, "moi": 0.001},
         {"link": "coupler", "kg": 1.5, "along": 0.25, "off": 0.08, "moi": 0.02},
         {"link": "rocker", "kg": 2.0, "along": 0.2, "off": -0.03, "moi": 0.03}]


def loaded(branch=1):
    return L.FourBar(0.12, 0.4, 0.3, (0.35, 0.1), base=(0.1, 0.2), zero=0.3, sign=-1, branch=branch, masses=LOADS)


class ParallelogramTest(unittest.TestCase):
    def test_the_rocker_follows_the_crank_and_the_coupler_never_tilts(self):
        bar = parallelogram()
        self.assertTrue(bar.is_parallelogram())
        self.assertFalse(L.FourBar(**CRANK_ROCKER).is_parallelogram())
        for q in (-1.4, -0.8, -0.2, 0.0, 0.5, 1.1, 1.5):
            self.assertAlmostEqual(bar.output(q), q, 9)
            self.assertAlmostEqual(bar.output(q, "crank"), q, 12)
            self.assertAlmostEqual(bar.ratio(q), 1.0, 9)
            self.assertAlmostEqual(bar.output(q, "coupler"), math.pi / 2, 9)
            self.assertAlmostEqual(bar.ratio(q, "coupler"), 0.0, 9)
            self.assertAlmostEqual(bar.ratio(q, "crank"), 1.0, 12)

    def test_a_mass_on_the_coupler_is_held_like_one_on_the_end_of_the_crank(self):
        bar = parallelogram([{"link": "coupler", "kg": 3.0, "along": 0.1, "off": 0.05, "moi": 0.2}])
        for q in (-1.2, -0.5, 0.0, 0.7, 1.3):
            self.assertAlmostEqual(bar.hold(q), 3.0 * G * 0.3 * math.cos(q), 9)
            # It moves on a circle of the crank's length without turning, so its own inertia adds nothing.
            self.assertAlmostEqual(bar.inertia(q), 3.0 * 0.3 ** 2, 9)

    def test_it_assembles_everywhere_but_crosses_over_where_the_crank_lines_up_with_the_ground(self):
        bar = parallelogram()
        self.assertEqual(bar.travel(), [(-math.pi, math.pi)])
        self.assertAlmostEqual(bar.transmission(math.pi / 2), 0.0, 3)
        self.assertIsNone(bar.ratio(math.pi / 2))
        self.assertIsNone(bar.hold(math.pi / 2))
        self.assertNotAlmostEqual(bar.ratio(2.0), 1.0, 2)      # past the toggle this branch is the crossed form


class CrankRockerTest(unittest.TestCase):
    def test_a_shortest_crank_turns_all_the_way_round(self):
        bar = L.FourBar(**CRANK_ROCKER)
        self.assertEqual(bar.travel(), [(-math.pi, math.pi)])
        self.assertEqual(bar.travel(0.0, 1.0, 11), [(0.0, 1.0)])
        for i in range(-12, 13):
            t = bar.transmission(i * math.pi / 12)
            self.assertTrue(20 < t < 160, t)

    def test_the_rocker_swings_without_jumps_and_comes_back(self):
        bar = L.FourBar(**CRANK_ROCKER)
        qs = [-math.pi + i * math.pi / 60 for i in range(121)]
        out = [bar.output(q) for q in qs]
        self.assertLess(max(abs(b - a) for a, b in zip(out, out[1:])), 0.05)
        self.assertAlmostEqual(out[0], out[-1], 9)
        self.assertLess(max(out) - min(out), math.pi)
        # A reading a whole turn on is the same pose.
        self.assertAlmostEqual(bar.output(0.7 + 2 * math.pi), bar.output(0.7), 9)

    def test_ratio_is_the_slope_of_output(self):
        bar = L.FourBar(**CRANK_ROCKER, zero=0.4, sign=-1, branch=-1)
        for q in (-2.5, -1.0, 0.2, 1.4, 2.9):
            for link in ("rocker", "coupler", "crank"):
                self.assertAlmostEqual(bar.ratio(q, link), slope(lambda v: bar.output(v, link), q), 6, f"{link} at {q}")

    def test_the_two_branches_mirror_about_the_line_from_b_to_d(self):
        for q in (-2.0, -0.4, 0.9, 2.6):
            up, down = L.FourBar(**CRANK_ROCKER, branch=1).solve(q), L.FourBar(**CRANK_ROCKER, branch=-1).solve(q)
            self.assertEqual(up["B"], down["B"])
            self.assertEqual(up["D"], down["D"])
            bx, bz = up["B"]
            ex, ez = up["D"][0] - bx, up["D"][1] - bz
            left = ex * (up["C"][1] - bz) - ez * (up["C"][0] - bx)
            self.assertGreater(left, 0)                                                         # +1 is left of B to D
            self.assertAlmostEqual(left, -(ex * (down["C"][1] - bz) - ez * (down["C"][0] - bx)), 12)
            self.assertAlmostEqual(ex * (up["C"][0] - down["C"][0]) + ez * (up["C"][1] - down["C"][1]), 0.0, 12)

    def test_the_links_keep_their_lengths(self):
        bar = loaded()
        for q in (-3.0, -1.2, 0.0, 0.8, 2.2):
            s = bar.solve(q)
            self.assertEqual(s["A"], (0.1, 0.2))
            self.assertAlmostEqual(math.dist(s["A"], s["B"]), 0.12, 12)
            self.assertAlmostEqual(math.dist(s["B"], s["C"]), 0.4, 12)
            self.assertAlmostEqual(math.dist(s["D"], s["C"]), 0.3, 12)
            self.assertAlmostEqual(s["crank"], 0.3 - q, 12)
            seg = bar.segments(q)
            self.assertEqual([x["name"] for x in seg], ["crank", "coupler", "rocker", "ground"])
            self.assertEqual((seg[0]["b"], seg[1]["b"], seg[3]["b"]), (s["B"], s["C"], s["D"]))
            json.dumps([s, seg, bar.mass_points(q), bar.travel()])


class LimitedTravelTest(unittest.TestCase):
    def test_the_travel_ends_at_a_toggle(self):
        bar = L.FourBar(**LIMITED)
        travel = bar.travel()
        self.assertEqual(len(travel), 1)
        # Fully stretched, the coupler and the rocker reach from B to D in one line.
        end = math.acos((0.3 ** 2 + 0.5 ** 2 - (0.2 + 0.25) ** 2) / (2 * 0.3 * 0.5))
        self.assertAlmostEqual(travel[0][0], -end, 6)
        self.assertAlmostEqual(travel[0][1], end, 6)
        for q in travel[0]:
            self.assertIsNotNone(bar.solve(q))
            self.assertGreater(bar.transmission(q), 179.9)
        self.assertLess(bar.transmission(0.0), 60)

    def test_outside_the_travel_there_is_no_answer(self):
        bar = L.FourBar(**LIMITED, masses=[{"link": "rocker", "kg": 1.0, "along": 0.2}])
        for q in (1.2, -1.2, 3.0):
            self.assertIsNone(bar.solve(q))
            for answer in (bar.output(q), bar.ratio(q), bar.transmission(q), bar.segments(q), bar.mass_points(q),
                           bar.hold(q), bar.inertia(q)):
                self.assertIsNone(answer)
        self.assertIsNotNone(bar.hold(1.0))

    def test_a_folded_end_and_a_stretched_end(self):
        # The rocker is the shortest link here: the crank only rocks, between a fold and a stretch, either side.
        bar = L.FourBar(0.3, 0.25, 0.15, (0.3, 0.0))
        travel = bar.travel()
        self.assertEqual(len(travel), 2)
        fold, stretch = math.acos((0.18 - 0.1 ** 2) / 0.18), math.acos((0.18 - 0.4 ** 2) / 0.18)
        for (lo, hi), (want_lo, want_hi) in zip(travel, ((-stretch, -fold), (fold, stretch))):
            self.assertAlmostEqual(lo, want_lo, 6)
            self.assertAlmostEqual(hi, want_hi, 6)
        self.assertLess(bar.transmission(travel[1][0]), 0.1)
        self.assertGreater(bar.transmission(travel[1][1]), 179.9)
        self.assertIsNone(bar.solve(0.0))
        # Each stretch is followed from its own middle.
        mid = 0.5 * (travel[1][0] + travel[1][1])
        self.assertAlmostEqual(bar.output(mid), bar.solve(mid)["rocker"], 12)

    def test_a_travel_that_straddles_half_a_turn_is_followed_across_it(self):
        # Turned so that the rocker points near -x (+-pi) in the middle of the travel, and zeroed so that
        # the middle of the travel reads +-pi: both the reading and the direction wrap there.
        ground = (0.5 * math.cos(0.9), 0.5 * math.sin(0.9))
        bar = L.FourBar(0.3, 0.2, 0.25, ground, zero=math.pi + 0.9)
        pieces = bar.travel()
        self.assertEqual(len(pieces), 2)
        self.assertEqual((pieces[0][0], pieces[1][1]), (-math.pi, math.pi))
        middles = [bar.solve(0.5 * (lo + hi))["rocker"] for lo, hi in pieces]
        self.assertGreater(abs(middles[1] - middles[0]), 5)        # the bare directions are a turn apart
        qs = [math.pi - 1.0 + i * 0.05 for i in range(41)]
        out = [bar.output(q) for q in qs]
        self.assertNotIn(None, out)
        self.assertLess(max(abs(b - a) for a, b in zip(out, out[1:])), 0.2)
        self.assertAlmostEqual(bar.output(-math.pi + 0.5), bar.output(math.pi + 0.5), 9)
        # The same linkage without the half turn, at the same poses.
        plain = L.FourBar(0.3, 0.2, 0.25, ground, zero=0.9)
        self.assertEqual(len(plain.travel()), 1)
        self.assertAlmostEqual(bar.output(math.pi + 0.5) - bar.output(math.pi - 0.5), plain.output(0.5) - plain.output(-0.5), 9)


class DoubleCrankTest(unittest.TestCase):
    def test_a_rocker_that_goes_all_the_way_round_gains_a_turn_per_turn(self):
        bar = L.FourBar(0.3, 0.25, 0.3, (0.1, 0.0))        # the ground is the shortest link
        self.assertEqual(bar.travel(), [(-math.pi, math.pi)])
        qs = [-math.pi + i * math.pi / 90 for i in range(361)]      # two turns of the crank
        out = [bar.output(q) for q in qs]
        self.assertLess(max(abs(b - a) for a, b in zip(out, out[1:])), 0.2)
        self.assertAlmostEqual(out[180] - out[0], 2 * math.pi, 9)
        self.assertAlmostEqual(out[360] - out[180], 2 * math.pi, 9)


class FourBarLoadTest(unittest.TestCase):
    def test_hold_is_the_slope_of_potential_energy(self):
        for branch in (1, -1):
            bar = loaded(branch)
            for q in (-2.8, -1.5, -0.3, 0.6, 1.7, 3.0):
                self.assertAlmostEqual(bar.hold(q), slope(lambda v: energy(bar, v), q), 6, f"branch {branch} at {q}")
        bar = L.FourBar(**LIMITED, masses=LOADS)
        for q in (-1.0, -0.4, 0.3, 0.9):
            self.assertAlmostEqual(bar.hold(q), slope(lambda v: energy(bar, v), q), 6)

    def test_inertia_matches_the_motion(self):
        step = 1e-6
        for branch in (1, -1):
            bar = loaded(branch)
            for q in (-2.8, -1.5, -0.3, 0.6, 1.7, 3.0):
                a, b = bar.mass_points(q + step), bar.mass_points(q - step)
                sa, sb = bar.solve(q + step), bar.solve(q - step)
                want = 0.0
                for pa, pb, mass in zip(a, b, LOADS):
                    dx, dz = (pa[0] - pb[0]) / (2 * step), (pa[1] - pb[1]) / (2 * step)
                    turn = math.remainder(sa[mass["link"]] - sb[mass["link"]], 2 * math.pi) / (2 * step)
                    want += mass["kg"] * (dx * dx + dz * dz) + mass["moi"] * turn * turn
                self.assertAlmostEqual(bar.inertia(q), want, 6)
                self.assertGreater(bar.inertia(q), 0)

    def test_masses_sit_in_their_own_link_s_frame(self):
        bar = L.FourBar(**CRANK_ROCKER, masses=[{"link": "crank", "kg": 1.0, "along": 0.05, "off": 0.02},
                                               {"link": "coupler", "kg": 2.0, "along": 0.35},
                                               {"link": "rocker", "kg": 3.0, "along": 0.3}])
        q = math.pi / 2
        s, points = bar.solve(q), bar.mass_points(q)
        self.assertAlmostEqual(points[0][0], -0.02)        # crank straight up: its left is toward -x
        self.assertAlmostEqual(points[0][1], 0.05)
        for point, kg in zip(points[1:], (2.0, 3.0)):       # the far end of the coupler and of the rocker is C
            self.assertAlmostEqual(point[0], s["C"][0])
            self.assertAlmostEqual(point[1], s["C"][1])
            self.assertEqual(point[2], kg)

    def test_what_it_refuses(self):
        for bad in (dict(crank=0.0), dict(ground=(0.0, 0.0)), dict(sign=0), dict(branch=2),
                    dict(masses=[{"link": "ground", "kg": 1.0}])):
            with self.assertRaises(ValueError):
                L.FourBar(**{**CRANK_ROCKER, **bad})
        with self.assertRaises(ValueError):
            L.FourBar(**CRANK_ROCKER).output(0.0, "ground")
        with self.assertRaises(ValueError):
            L.FourBar(**CRANK_ROCKER).ratio(0.0, "ground")


class GravityTableTest(unittest.TestCase):
    def test_a_simple_arm(self):
        arm = L.Chain(joints=[{"name": "arm", "kind": "rotary", "length": 0.6}], masses=[{"joint": 0, "kg": 4.0, "along": 0.4}])
        table = L.gravity_table(arm, -math.pi / 2, math.pi / 2)
        self.assertEqual(len(table), 33)
        self.assertEqual((table[0][0], table[-1][0]), (-math.pi / 2, math.pi / 2))
        for q, hold in table:
            self.assertAlmostEqual(hold, 4.0 * G * 0.4 * math.cos(q), 9)
        self.assertEqual(L.gravity_table(arm, 0.3, 0.9, n=1), [(0.3, arm.hold(0.3)[0])])

    def test_one_joint_of_a_chain_with_the_others_held(self):
        arm = two_link()
        by_others = L.gravity_table(arm, -1.0, 1.0, n=9, joint=0, others=[0.7])
        by_all = L.gravity_table(arm, -1.0, 1.0, n=9, joint=0, others=[99.0, 0.7])
        self.assertEqual(by_others, by_all)
        self.assertEqual(len(by_others), 9)
        for q, hold in by_others:
            self.assertAlmostEqual(hold, arm.hold((q, 0.7))[0], 12)
        elbow = L.gravity_table(arm, -1.0, 1.0, n=5, joint=1, others=[0.2])
        self.assertAlmostEqual(elbow[2][1], arm.hold((0.2, 0.0))[1], 12)
        for kwargs in (dict(), dict(others=[0.1, 0.2, 0.3]), dict(joint=2, others=[0.1])):
            with self.assertRaises(ValueError):
                L.gravity_table(arm, -1.0, 1.0, **kwargs)

    def test_a_four_bar_skips_what_it_cannot_reach(self):
        bar = L.FourBar(**LIMITED, masses=LOADS)
        table = L.gravity_table(bar, -math.pi, math.pi, n=73)
        (lo, hi), = bar.travel()
        self.assertEqual(len(table), sum(1 for i in range(73) if lo <= -math.pi + i * math.pi / 36 <= hi))
        self.assertTrue(0 < len(table) < 73)
        for q, hold in table:
            self.assertTrue(lo <= q <= hi)
            self.assertEqual(hold, bar.hold(q))
        self.assertEqual(len(L.gravity_table(L.FourBar(**CRANK_ROCKER, masses=LOADS), -math.pi, math.pi)), 33)


if __name__ == "__main__":
    unittest.main()
