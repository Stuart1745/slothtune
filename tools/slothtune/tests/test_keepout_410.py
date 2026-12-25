"""Decision 410: keep-out zones for an arm - what is clear, the limits that follow, and routes (keepout.py)."""

import json
import math
import random
import unittest

from slothtune import keepout as K

FLOOR = {"name": "floor", "kind": "box", "x": (None, None), "z": (None, 0.0)}
SQUARE = {"name": "square", "kind": "box", "x": (0.0, 1.0), "z": (0.0, 1.0)}
# A "U": a 3 x 2 block with a notch 1 wide and 1 deep cut down into the middle of its top.
NOTCH = [(0, 0), (3, 0), (3, 2), (2, 2), (2, 1), (1, 1), (1, 2), (0, 2)]


def part(a, b, r=0.0, name="arm"):
    return {"name": name, "a": a, "b": b, "r": r}


def one_link(length, height, r=0.02):
    """An arm of one link from a shoulder at (0, height); q[0] is its angle up from straight ahead."""
    return lambda q: [part((0.0, height), (length * math.cos(q[0]), height + length * math.sin(q[0])), r)]


def two_link(l1, l2, height, r=0.02):
    """A shoulder at (0, height) and an elbow; q[1] is the elbow's bend from straight."""
    def body(q):
        ex, ez = l1 * math.cos(q[0]), height + l1 * math.sin(q[0])
        tip = (ex + l2 * math.cos(q[0] + q[1]), ez + l2 * math.sin(q[0] + q[1]))
        return [part((0.0, height), (ex, ez), r, "upper"), part((ex, ez), tip, r, "fore")]
    return body


def picture(rows, zones=("wall",)):
    """A hand-made map from a drawing: '.' clear, '#' inside zone 0, 'x' cannot be there.

    q1 runs across and q2 runs up (the last text row is q2 = 0), and each reading is its own cell number.
    """
    n1, n2 = len(rows[0]), len(rows)
    mark = {".": -1, "#": 0, "x": -2}
    block = [[mark[rows[n2 - 1 - j][i]] for j in range(n2)] for i in range(n1)]
    return {"q1": [float(i) for i in range(n1)], "q2": [float(j) for j in range(n2)],
            "ok": [[s == -1 for s in col] for col in block], "block": block, "zones": list(zones)}


ELL = picture(["..####",
               "..####",
               "..####",
               "......",
               "......",
               "......"])

BAYS = picture(["..#..#.",
                "..#..#.",
                "..##.#.",
                "..##.#.",
                "...#.#.",
                "..##.#.",
                ".....#."])


def rooms(door=True):
    """Two rooms 21 x 15 with a wall at q1 = 10 and a door through it at q2 = 10 to 12."""
    rows = []
    for j in range(14, -1, -1):
        rows.append("".join("#" if i == 10 and not (door and 10 <= j <= 12) else "." for i in range(21)))
    return picture(rows)


class DistanceTest(unittest.TestCase):
    def test_a_part_above_touching_and_through_the_floor(self):
        self.assertAlmostEqual(K.distance(part((0, 0.30), (0.4, 0.10), 0.02), FLOOR), 0.08)
        self.assertAlmostEqual(K.distance(part((0, 0.30), (0.4, 0.02), 0.02), FLOOR), 0.0)
        self.assertAlmostEqual(K.distance(part((0, 0.30), (0.4, -0.10), 0.02), FLOOR), -0.12)

    def test_a_rectangle_from_outside(self):
        self.assertAlmostEqual(K.distance(part((2, 0.5), (3, 2)), SQUARE), 1.0, msg="straight out from a side")
        self.assertAlmostEqual(K.distance(part((1.3, 1.4), (2, 3)), SQUARE), 0.5, msg="an end to the corner")
        self.assertAlmostEqual(K.distance(part((2, 1), (1, 2)), SQUARE), math.sqrt(0.5),
                               msg="the middle of the part is what is nearest the corner")
        self.assertAlmostEqual(K.distance(part((2, 1), (1, 2), 0.1), SQUARE), math.sqrt(0.5) - 0.1)
        self.assertAlmostEqual(K.distance(part((-1, 1), (2, 1)), SQUARE), 0.0, msg="lying along the top edge")

    def test_a_rectangle_crossed_and_from_inside(self):
        # The line x + z = 1.8 cuts the top right corner; its deepest point (0.9, 0.9) is 0.1 from two sides.
        self.assertAlmostEqual(K.distance(part((0.4, 1.4), (1.4, 0.4)), SQUARE), -0.1)
        self.assertAlmostEqual(K.distance(part((0.2, 0.5), (0.4, 0.5)), SQUARE), -0.4)
        self.assertAlmostEqual(K.distance(part((0.2, 0.5), (0.8, 0.5)), SQUARE), -0.5)
        self.assertAlmostEqual(K.distance(part((0.2, 0.5), (0.4, 0.5), 0.05), SQUARE), -0.45)
        self.assertAlmostEqual(K.distance(part((0.5, 0.5), (0.5, 0.5)), SQUARE), -0.5, msg="a part that is a point")

    def test_no_limit_one_way(self):
        past = {"name": "reach", "kind": "box", "x": (0.6, None)}
        self.assertAlmostEqual(K.distance(part((0.1, 5), (0.5, -3)), past), 0.1)
        self.assertAlmostEqual(K.distance(part((0.1, 5), (0.9, -3)), past), -0.3)
        behind = {"name": "back", "kind": "box", "x": (None, -0.6), "z": (None, None)}
        self.assertAlmostEqual(K.distance(part((-0.2, 0), (-0.5, 1)), behind), 0.1)
        corner = {"name": "corner", "kind": "box", "x": (1.0, None), "z": (1.0, None)}
        self.assertAlmostEqual(K.distance(part((0, 0), (0.5, 0.5)), corner), math.sqrt(0.5))
        self.assertAlmostEqual(K.distance(part((2, 0), (3, 0.5)), corner), 0.5)
        self.assertAlmostEqual(K.distance(part((2, 2), (3, 3)), corner), -2.0)

    def test_a_margin_is_kept_all_round(self):
        self.assertAlmostEqual(K.distance(part((0, 0.30), (0.4, 0.10), 0.02), dict(FLOOR, margin=0.05)), 0.03)
        self.assertAlmostEqual(K.distance(part((1.3, 1.4), (2, 3)), dict(SQUARE, margin=0.1)), 0.4)
        poly = {"name": "u", "kind": "poly", "points": NOTCH, "margin": 0.2}
        self.assertAlmostEqual(K.distance(part((1.5, 1.6), (1.5, 1.9)), poly), 0.3)

    def test_a_polygon_with_a_notch(self):
        for points in (NOTCH, NOTCH[::-1]):              # either way round
            poly = {"name": "u", "kind": "poly", "points": points}
            self.assertAlmostEqual(K.distance(part((1.5, 1.5), (1.5, 1.9)), poly), 0.5, msg="in the notch")
            self.assertAlmostEqual(K.distance(part((1.5, 1.2), (1.5, 1.9), 0.05), poly), 0.15)
            self.assertAlmostEqual(K.distance(part((1.5, 3.0), (1.5, 2.5)), poly), math.hypot(0.5, 0.5),
                                   msg="above the notch: the two inner corners")
            self.assertAlmostEqual(K.distance(part((4, 1), (5, 3)), poly), 1.0)
            self.assertAlmostEqual(K.distance(part((0.5, 0.5), (0.5, 1.5)), poly), -0.5, msg="inside one prong")
            self.assertAlmostEqual(K.distance(part((0.5, 1.5), (2.5, 1.5)), poly), -0.5, msg="prong to prong")
            self.assertAlmostEqual(K.distance(part((-1, 1.5), (4, 1.5)), poly), -0.5,
                                   msg="both ends outside, through both prongs")
            # Both ends and the middle are outside; it only clips the corner of a prong at (1, 2).
            self.assertAlmostEqual(K.distance(part((0.5, 2.3), (1.7, 1.4)), poly), -0.0375)
            self.assertAlmostEqual(K.distance(part((0.9, 2.5), (1.1, 1.9)), poly), 0.04 / math.hypot(0.2, 0.6),
                                   msg="passes that corner on the notch's side, without touching")
            self.assertLessEqual(K.distance(part((1.5, 1.0), (1.5, 1.5)), poly), 0.0, "an end on an edge")

    def test_a_box_is_exact_for_any_part(self):
        # Against walking each part in small steps: the answer is never above a sampled one, and never
        # further below it than a step can hide.
        rng = random.Random(410)
        def point_sd(p, xr, zr):
            qx = max([v for v in (None if xr[0] is None else xr[0] - p[0], None if xr[1] is None else p[0] - xr[1])
                      if v is not None], default=-math.inf)
            qz = max([v for v in (None if zr[0] is None else zr[0] - p[1], None if zr[1] is None else p[1] - zr[1])
                      if v is not None], default=-math.inf)
            return math.hypot(max(qx, 0.0), max(qz, 0.0)) + min(max(qx, qz), 0.0)
        for _ in range(150):
            xr = [rng.uniform(-1, 0), rng.uniform(0.2, 1)]
            zr = [rng.uniform(-1, 0), rng.uniform(0.2, 1)]
            for pair in (xr, zr):
                if rng.random() < 0.3:
                    pair[rng.randrange(2)] = None
            a = (rng.uniform(-2, 2), rng.uniform(-2, 2))
            b = (rng.uniform(-2, 2), rng.uniform(-2, 2))
            got = K.distance(part(a, b), {"name": "b", "kind": "box", "x": xr, "z": zr})
            walked = min(point_sd((a[0] + (b[0] - a[0]) * k / 300, a[1] + (b[1] - a[1]) * k / 300), xr, zr)
                         for k in range(301))
            self.assertLessEqual(got, walked + 1e-12)
            self.assertLess(walked - got, math.dist(a, b) / 300 + 1e-12)

    def test_a_rectangle_drawn_as_a_polygon_agrees_when_clear(self):
        rng = random.Random(41)
        poly = {"name": "p", "kind": "poly", "points": [(0, 0), (1, 0), (1, 1), (0, 1)]}
        for _ in range(200):
            p = part((rng.uniform(-2, 3), rng.uniform(-2, 3)), (rng.uniform(-2, 3), rng.uniform(-2, 3)), 0.03)
            box, pol = K.distance(p, SQUARE), K.distance(p, poly)
            if box > 0:
                self.assertAlmostEqual(pol, box)
            else:
                self.assertLessEqual(pol, 0.0)
                self.assertGreaterEqual(pol, box - 1e-9, "the polygon's depth may read shallow, never deep")


class NormalizeZoneTest(unittest.TestCase):
    def test_defaults_are_filled_in_and_the_original_is_left_alone(self):
        raw = {"name": "tower", "kind": "box", "x": [0.1, 0.2], "color": "red"}
        z = K.normalize_zone(raw)
        self.assertEqual((z["x"], z["z"], z["margin"], z["parts"], z["except"], z["color"]),
                         ((0.1, 0.2), (None, None), 0.0, None, [], "red"))
        self.assertEqual(raw, {"name": "tower", "kind": "box", "x": [0.1, 0.2], "color": "red"})
        self.assertEqual(K.normalize_zone(z), z, "a checked zone can be checked again")
        self.assertEqual(K.normalize_zone(dict(raw, parts="fore"))["parts"], ["fore"], "one name is a list of one")
        closed = K.normalize_zone({"name": "t", "kind": "poly", "points": [(0, 0), (1, 0), (0, 1), (0, 0)]})
        self.assertEqual(closed["points"], [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)])
        self.assertEqual(K.normalize_zone({"kind": "box", "z": (None, 0)})["name"], "zone")
        self.assertEqual(K.normalize_zone(dict(raw, margin=None, parts=None))["margin"], 0.0)

    def test_a_bad_zone_says_what_to_fix(self):
        bad = [("a list", ["box"]),
               ("no kind", {"name": "a"}),
               ("a kind it does not know", {"name": "a", "kind": "circle"}),
               ("no limits at all", {"name": "a", "kind": "box"}),
               ("low and high swapped", {"name": "a", "kind": "box", "x": (1.0, 0.0)}),
               ("three numbers", {"name": "a", "kind": "box", "x": (0, 1, 2)}),
               ("one number where a pair goes", {"name": "a", "kind": "box", "x": 0, "z": (None, 0)}),
               ("text for a number", {"name": "a", "kind": "box", "x": ("0", 1)}),
               ("not a number", {"name": "a", "kind": "box", "x": (0, float("nan"))}),
               ("two corners", {"name": "a", "kind": "poly", "points": [(0, 0), (1, 1)]}),
               ("no corners", {"name": "a", "kind": "poly"}),
               ("a corner with one number", {"name": "a", "kind": "poly", "points": [(0, 0), (1,), (1, 1)]}),
               ("corners in a line", {"name": "a", "kind": "poly", "points": [(0, 0), (1, 1), (2, 2)]}),
               ("a margin below zero", {"name": "a", "kind": "box", "z": (None, 0), "margin": -0.1}),
               ("a margin in words", {"name": "a", "kind": "box", "z": (None, 0), "margin": "wide"}),
               ("a margin left blank", {"name": "a", "kind": "box", "z": (None, 0), "margin": ""}),
               ("part names that are not text", {"name": "a", "kind": "box", "z": (None, 0), "parts": [1]}),
               ("a name that is not text", {"name": 7, "kind": "box", "z": (None, 0)})]
        for why, zone in bad:
            with self.subTest(why):
                with self.assertRaises(ValueError) as e:
                    K.normalize_zone(zone)
                self.assertGreater(len(str(e.exception)), 25, "a whole sentence, not a code")
        with self.assertRaises(ValueError) as e:
            K.normalize_zone({"name": "tower", "kind": "box", "x": (1.0, 0.0)})
        self.assertIn('"tower"', str(e.exception))
        self.assertIn("smaller number first", str(e.exception))
        with self.assertRaises(ValueError):
            K.hits([part((0, 1), (1, 1))], [{"name": "a", "kind": "ring"}])


class StandardZonesTest(unittest.TestCase):
    def test_the_values(self):
        zones = {z["name"]: z for z in K.standard_zones(0.35, 0.40, 0.25, reach_front=0.30, reach_back=0.20,
                                                         height=1.2, bumper=0.08)}
        self.assertEqual(list(zones), ["floor", "frame", "reach front", "reach back", "height"])
        self.assertEqual((zones["floor"]["x"], zones["floor"]["z"]), ((None, None), (None, 0.0)))
        self.assertAlmostEqual(zones["frame"]["x"][0], -0.48)       # the bumper widens the frame...
        self.assertAlmostEqual(zones["frame"]["x"][1], 0.43)
        self.assertEqual(zones["frame"]["z"], (0.0, 0.25))
        self.assertAlmostEqual(zones["reach front"]["x"][0], 0.65)   # ...and reach is from the frame itself
        self.assertIsNone(zones["reach front"]["x"][1])
        self.assertAlmostEqual(zones["reach back"]["x"][1], -0.60)
        self.assertIsNone(zones["reach back"]["x"][0])
        self.assertEqual(zones["height"]["z"], (1.2, None))
        for z in zones.values():
            self.assertEqual(z["kind"], "box")
            K.normalize_zone(z)

    def test_only_what_is_asked_for(self):
        self.assertEqual([z["name"] for z in K.standard_zones(0.3, 0.3, 0.2)], ["floor", "frame"])
        self.assertEqual([z["name"] for z in K.standard_zones(0.3, 0.3, 0.2, height=1.0, floor=False)],
                         ["frame", "height"])
        with self.assertRaises(ValueError):
            K.standard_zones(0.3, 0.3, -0.2)

    def test_they_act_as_named(self):
        zones = K.standard_zones(0.3, 0.3, 0.2, reach_front=0.3, reach_back=0.3, height=1.0, bumper=0.1)
        def blocked(a, b):
            return [h["zone"] for h in K.hits([part(a, b, 0.01)], zones)]
        self.assertEqual(blocked((0.5, 0.5), (0.55, 0.9)), [])
        self.assertEqual(blocked((0.5, 0.5), (0.5, -0.1)), ["floor"])
        self.assertEqual(blocked((0.5, 0.5), (0.38, 0.1)), ["frame"], "over the bumper")
        self.assertEqual(blocked((0.5, 0.5), (0.61, 0.5)), ["reach front"])
        self.assertEqual(blocked((-0.5, 0.5), (-0.61, 0.5)), ["reach back"])
        self.assertEqual(blocked((0.5, 0.5), (0.5, 1.05)), ["height"])


class HitsTest(unittest.TestCase):
    def test_worst_first_and_clearance_agrees(self):
        zones = [FLOOR, {"name": "reach", "kind": "box", "x": (0.6, None)}]
        parts = [part((0, 0.3), (0.65, -0.2), 0.02)]
        found = K.hits(parts, zones)
        self.assertEqual([h["zone"] for h in found], ["floor", "reach"])
        self.assertAlmostEqual(found[0]["depth"], 0.22)
        self.assertAlmostEqual(found[1]["depth"], 0.07)
        self.assertEqual(found[0]["part"], "arm")
        c = K.clearance(parts, zones)
        self.assertEqual((c["zone"], c["part"]), ("floor", "arm"))
        self.assertAlmostEqual(c["m"], -0.22)
        json.dumps(found)

    def test_clear(self):
        parts = [part((0, 0.3), (0.4, 0.5), 0.02)]
        self.assertEqual(K.hits(parts, [FLOOR, SQUARE | {"x": (2.0, 3.0)}]), [])
        c = K.clearance(parts, [FLOOR, SQUARE | {"x": (2.0, 3.0)}])
        self.assertAlmostEqual(c["m"], 0.28)
        self.assertEqual(c["zone"], "floor")
        self.assertEqual(K.clearance(parts, []), {"m": math.inf, "zone": None, "part": None})
        self.assertEqual(K.clearance(parts, [dict(FLOOR, parts=["claw"])])["m"], math.inf)

    def test_a_pose_that_cannot_be(self):
        self.assertEqual(K.hits(None, [FLOOR])[0]["zone"], "unreachable")
        self.assertEqual(K.clearance(None, [FLOOR])["zone"], "unreachable")
        self.assertLess(K.clearance(None, [FLOOR])["m"], 0)

    def test_except_lets_the_first_link_start_inside_the_frame(self):
        frame = {"name": "frame", "kind": "box", "x": (-0.4, 0.4), "z": (0.0, 0.25)}
        body = two_link(0.5, 0.5, 0.2)                    # the shoulder is inside the frame
        up = body((math.radians(80), math.radians(-30)))
        folded = body((math.radians(80), math.radians(-170)))
        self.assertEqual({h["part"] for h in K.hits(up, [frame])}, {"upper"})
        allowed = dict(frame, **{"except": ["upper"]})
        self.assertEqual(K.hits(up, [allowed]), [])
        self.assertEqual([h["part"] for h in K.hits(folded, [allowed])], ["fore"], "the second link is still stopped")
        self.assertEqual(K.clearance(folded, [allowed])["part"], "fore")

    def test_parts_limits_a_zone_to_those_parts(self):
        body = two_link(0.5, 0.4, 0.2)
        low = body((math.radians(-10), math.radians(-60)))           # both links end up under z = 0.15
        shelf = {"name": "shelf", "kind": "box", "z": (None, 0.15)}
        self.assertEqual({h["part"] for h in K.hits(low, [shelf])}, {"upper", "fore"})
        self.assertEqual({h["part"] for h in K.hits(low, [dict(shelf, parts=["fore"])])}, {"fore"})
        self.assertEqual(K.hits(low, [dict(shelf, parts=["fore"], **{"except": ["fore"]})]), [])


class AllowedOneJointTest(unittest.TestCase):
    L, H, R = 0.5, 0.3, 0.02
    ZONES = [FLOOR, {"name": "height", "kind": "box", "z": (0.7, None)}]

    def test_the_ends_match_the_angles_worked_out_by_hand(self):
        got = K.allowed_1d(one_link(self.L, self.H, self.R), -math.pi / 2, math.pi / 2, self.ZONES)
        self.assertEqual(got["n"], 721)
        self.assertEqual(len(got["intervals"]), 1)
        span = got["intervals"][0]
        low = math.asin((self.R - self.H) / self.L)              # the tip's underside reaches z = 0
        high = math.asin((0.7 - self.R - self.H) / self.L)       # its top side reaches z = 0.7
        self.assertAlmostEqual(span["from"], low, delta=1e-3)
        self.assertAlmostEqual(span["to"], high, delta=1e-3)
        self.assertGreaterEqual(span["from"], low, "reported from the clear side")
        self.assertLessEqual(span["to"], high)
        self.assertEqual((span["low_block"], span["high_block"]), ("floor", "height"))
        json.dumps(got)

    def test_an_end_of_the_travel_is_not_a_block(self):
        got = K.allowed_1d(one_link(self.L, self.H, self.R), -0.3, 0.5, self.ZONES, n=101)
        self.assertEqual(got["intervals"], [{"from": -0.3, "to": 0.5, "low_block": None, "high_block": None}])

    def test_two_stretches_all_the_way_round(self):
        # All the way round, the arm is clear to the front and again to the back: the floor is below and
        # the height limit above both times.
        got = K.allowed_1d(one_link(self.L, self.H, self.R), -math.pi / 2, 1.5 * math.pi, self.ZONES, n=361)
        low = math.asin((self.R - self.H) / self.L)
        high = math.asin((0.7 - self.R - self.H) / self.L)
        front, back = got["intervals"]
        self.assertAlmostEqual(front["from"], low, delta=1e-3)
        self.assertAlmostEqual(front["to"], high, delta=1e-3)
        self.assertAlmostEqual(back["from"], math.pi - high, delta=1e-3)
        self.assertAlmostEqual(back["to"], math.pi - low, delta=1e-3)
        self.assertEqual((back["low_block"], back["high_block"]), ("height", "floor"))

    def test_a_pose_the_mechanism_cannot_take_is_unreachable(self):
        arm = one_link(self.L, self.H, self.R)
        got = K.allowed_1d(lambda q: None if q[0] > 0.5 else arm(q), -0.3, 1.0, self.ZONES, n=101)
        self.assertEqual(len(got["intervals"]), 1)
        self.assertAlmostEqual(got["intervals"][0]["to"], 0.5, delta=1e-3)
        self.assertEqual(got["intervals"][0]["high_block"], "unreachable")
        self.assertEqual(K.allowed_1d(lambda q: None, 0.0, 1.0, self.ZONES, n=11)["intervals"], [])

    def test_a_bad_range_is_refused(self):
        with self.assertRaises(ValueError):
            K.allowed_1d(one_link(0.5, 0.3), 1.0, 1.0, self.ZONES)
        with self.assertRaises(ValueError):
            K.allowed_1d(one_link(0.5, 0.3), 0.0, 1.0, self.ZONES, n=1)


class AllowedMapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The same to the front as to the back: mirroring the arm is q1 -> pi - q1 and q2 -> -q2.
        cls.body = staticmethod(two_link(0.4, 0.3, 0.5))
        cls.zones = K.standard_zones(0.25, 0.25, 0.2, reach_front=0.3, reach_back=0.3, height=1.0)
        cls.amap = K.allowed_map(cls.body, (0.0, math.pi), (-2.5, 2.5), cls.zones, n1=41, n2=31)

    def test_shapes(self):
        m = self.amap
        self.assertEqual((len(m["q1"]), len(m["q2"])), (41, 31))
        self.assertEqual((m["q1"][0], m["q1"][-1], m["q2"][0], m["q2"][-1]), (0.0, math.pi, -2.5, 2.5))
        self.assertAlmostEqual(m["q1"][1] - m["q1"][0], math.pi / 40)
        self.assertAlmostEqual(m["q2"][15], 0.0)
        for grid in (m["ok"], m["block"]):
            self.assertEqual((len(grid), {len(col) for col in grid}), (41, {31}))
        self.assertEqual(m["zones"], ["floor", "frame", "reach front", "reach back", "height"])
        json.dumps(m)

    def test_the_same_front_and_back(self):
        ok = self.amap["ok"]
        self.assertTrue(any(any(col) for col in ok) and not all(all(col) for col in ok))
        for i in range(41):
            for j in range(31):
                self.assertEqual(ok[i][j], ok[40 - i][30 - j], (i, j))

    def test_every_cell_agrees_with_the_exact_check_and_names_its_zone(self):
        m = self.amap
        for i, q1 in enumerate(m["q1"]):
            for j, q2 in enumerate(m["q2"]):
                c = K.clearance(self.body((q1, q2)), self.zones)
                self.assertEqual(m["ok"][i][j], c["m"] > 0, (q1, q2))
                self.assertEqual(m["block"][i][j], -1 if c["m"] > 0 else m["zones"].index(c["zone"]), (q1, q2))
        named = {name: m["block"][i][j] for name, (i, j) in
                 {"reach front": (0, 15), "height": (20, 15), "reach back": (40, 15)}.items()}
        self.assertEqual(named, {"reach front": 2, "height": 4, "reach back": 3})   # straight out, up, back

    def test_a_low_shoulder_meets_every_zone(self):
        body = two_link(0.4, 0.35, 0.25)
        m = K.allowed_map(body, (-1.0, math.pi + 1.0), (-2.8, 2.8), self.zones, n1=25, n2=25)
        for i, q1 in enumerate(m["q1"]):
            for j, q2 in enumerate(m["q2"]):
                c = K.clearance(body((q1, q2)), self.zones)
                self.assertEqual(m["block"][i][j], -1 if c["m"] > 0 else m["zones"].index(c["zone"]), (q1, q2))
        self.assertEqual({k for col in m["block"] for k in col}, {-1, 0, 1, 2, 3, 4})

    def test_unreachable_poses_are_minus_two(self):
        m = K.allowed_map(lambda q: None if q[0] + q[1] > 1.0 else self.body(q), (0.0, 1.0), (0.0, 1.0), [FLOOR],
                          n1=5, n2=5)
        self.assertEqual(m["block"][4][4], -2)
        self.assertFalse(m["ok"][4][4])
        self.assertEqual(m["block"][0][0], -1)

    def test_an_arm_on_an_elevator_gets_limits_that_follow_the_height(self):
        length, r = 0.5, 0.02
        def body(q):                                        # q = (carriage height, arm angle)
            return [part((0.2, q[0]), (0.2 + length * math.cos(q[1]), q[0] + length * math.sin(q[1])), r)]
        m = K.allowed_map(body, (0.1, 1.0), (-math.pi / 2, math.pi / 2), [FLOOR], n1=19, n2=181)
        limits = K.limits_by_other(m, (0.8, 0.0))
        self.assertEqual(len(limits), 19)
        step = math.pi / 180
        for at in limits:                                   # the lowest clear angle is the first look above
            want = math.asin((r - at["q1"]) / length) if at["q1"] - length < r else -math.pi / 2
            self.assertLessEqual(want, at["lo"] + 1e-9)    # where the tip's underside meets the floor
            self.assertLess(at["lo"] - want, step + 1e-9, at)
            self.assertAlmostEqual(at["hi"], math.pi / 2)
        json.dumps(limits)
        box = K.safe_box(m, (0.8, 0.0))
        for q1 in box["q1"]:
            for q2 in box["q2"]:
                self.assertGreater(K.clearance(body((q1, q2)), [FLOOR])["m"], 0)
        self.assertGreater(box["cells"], 0.4 * 19 * 181)


class SafeBoxTest(unittest.TestCase):
    def test_the_largest_rectangle_around_home(self):
        self.assertEqual(K.safe_box(ELL, (4, 1)), {"q1": (0.0, 5.0), "q2": (0.0, 2.0), "cells": 18})
        self.assertEqual(K.safe_box(ELL, (1, 1)), {"q1": (0.0, 5.0), "q2": (0.0, 2.0), "cells": 18},
                         "home in both arms of the L: the larger one")
        self.assertEqual(K.safe_box(ELL, (0, 4)), {"q1": (0.0, 1.0), "q2": (0.0, 5.0), "cells": 12},
                         "home only in the upright arm")
        self.assertEqual(K.safe_box(ELL, (0.4, 4.3)), K.safe_box(ELL, (0, 4)), "the nearest cell")

    def test_none_when_home_is_blocked(self):
        self.assertIsNone(K.safe_box(ELL, (4, 4)))
        self.assertIsNone(K.safe_box(BAYS, (5, 3)))

    def test_every_cell_of_it_is_clear_and_none_larger_exists(self):
        rng = random.Random(7)
        for _ in range(40):
            n1, n2 = rng.randrange(3, 9), rng.randrange(3, 9)
            m = picture(["".join("#" if rng.random() < 0.25 else "." for _ in range(n1)) for _ in range(n2)])
            home = (rng.randrange(n1), rng.randrange(n2))
            best = 0                                        # every rectangle there is, the slow way
            for a in range(home[0] + 1):
                for b in range(home[0], n1):
                    for c in range(home[1] + 1):
                        for d in range(home[1], n2):
                            if all(m["ok"][i][j] for i in range(a, b + 1) for j in range(c, d + 1)):
                                best = max(best, (b - a + 1) * (d - c + 1))
            box = K.safe_box(m, home)
            if not m["ok"][home[0]][home[1]]:
                self.assertIsNone(box)
                continue
            self.assertEqual(box["cells"], best)
            (a, b), (c, d) = box["q1"], box["q2"]
            self.assertEqual((b - a + 1) * (d - c + 1), best)
            self.assertTrue(a <= home[0] <= b and c <= home[1] <= d)
            self.assertTrue(all(m["ok"][i][j] for i in range(int(a), int(b) + 1) for j in range(int(c), int(d) + 1)))


class LimitsByOtherTest(unittest.TestCase):
    def test_each_column_of_the_l(self):
        self.assertEqual(K.limits_by_other(ELL, (4, 1)),
                         [{"q1": 0.0, "lo": 0.0, "hi": 5.0}, {"q1": 1.0, "lo": 0.0, "hi": 5.0}]
                         + [{"q1": float(i), "lo": 0.0, "hi": 2.0} for i in range(2, 6)])
        self.assertEqual(K.limits_by_other(ELL, (4, 4)), [], "home is blocked")

    def test_columns_outside_the_region_are_left_out(self):
        limits = K.limits_by_other(BAYS, (0, 2))
        self.assertEqual([at["q1"] for at in limits], [0.0, 1.0, 2.0, 3.0, 4.0],
                         "q1 = 5 is the wall, and q1 = 6 is clear but cannot be reached from home")
        self.assertEqual(limits[0], {"q1": 0.0, "lo": 0.0, "hi": 6.0})
        self.assertEqual(limits[4], {"q1": 4.0, "lo": 0.0, "hi": 6.0})

    def test_a_column_with_two_stretches_gives_the_one_with_homes_q2(self):
        at = lambda home, q1: {r["q1"]: (r["lo"], r["hi"]) for r in K.limits_by_other(BAYS, home)}[q1]
        self.assertEqual(at((0, 2), 2.0), (2.0, 2.0))
        self.assertEqual(at((0, 0), 2.0), (0.0, 0.0))
        self.assertEqual(at((0, 6), 3.0), (5.0, 6.0))
        self.assertEqual(at((0, 2), 3.0), (0.0, 0.0), "home's q2 is in neither: the nearer one")
        self.assertEqual(at((0, 6), 2.0), (2.0, 2.0))


class PathCheckTest(unittest.TestCase):
    def test_a_wall_between_two_rooms_blocks_the_straight_move(self):
        got = K.path_check(rooms(), (2.0, 3.0), (18.0, 3.0))
        self.assertFalse(got["ok"])
        self.assertEqual(got["zone"], "wall")
        self.assertEqual(got["at"][1], 3.0)
        self.assertTrue(9.5 <= got["at"][0] < 9.6, got["at"])     # the wall's cell starts half a cell before 10
        self.assertAlmostEqual(got["fraction"], (9.5 - 2.0) / 16.0, delta=0.006)
        back = K.path_check(rooms(), (18.0, 3.0), (2.0, 3.0))
        self.assertTrue(10.4 < back["at"][0] <= 10.5, back["at"])

    def test_a_clear_move(self):
        clear = {"ok": True, "at": None, "zone": None, "fraction": None}
        self.assertEqual(K.path_check(rooms(), (2.0, 3.0), (9.0, 14.0)), clear)
        self.assertEqual(K.path_check(rooms(), (2.0, 11.0), (18.0, 11.0)), clear, "through the door")
        self.assertEqual(K.path_check(rooms(), (2.0, 3.0), (2.0, 3.0)), clear, "no move at all")

    def test_what_blocks_it_is_named(self):
        m = picture(["...x...",
                     "...#..."], zones=("tower",))
        self.assertEqual(K.path_check(m, (0, 0), (6, 0))["zone"], "tower")
        self.assertEqual(K.path_check(m, (0, 1), (6, 1))["zone"], "unreachable")
        off = K.path_check(m, (5, 1), (9, 1))
        self.assertEqual((off["ok"], off["zone"]), (False, "unreachable"), "past the end of the map")
        self.assertTrue(6.5 <= off["at"][0] < 6.6)

    def test_a_thin_wall_is_not_stepped_over_on_a_fine_map(self):
        rows = ["".join("#" if i == 301 else "." for i in range(601))] * 3   # 50 steps of 12 cells would miss it
        self.assertFalse(K.path_check(picture(rows), (0.0, 1.0), (600.0, 1.0), steps=50)["ok"])


class RouteTest(unittest.TestCase):
    def legs_pass(self, m, way):
        for a, b in zip(way, way[1:]):
            self.assertTrue(K.path_check(m, a, b)["ok"], (a, b))

    def through_the_middle(self, way, low=8.5):
        """No leg comes beside the wall: from q1 = low to 11.5 it is in the door's middle row."""
        for a, b in zip(way, way[1:]):
            for k in range(201):
                p = (a[0] + (b[0] - a[0]) * k / 200, a[1] + (b[1] - a[1]) * k / 200)
                if low <= p[0] <= 11.5:
                    self.assertTrue(10.5 <= p[1] <= 11.5, (p, way))

    def test_through_the_door(self):
        m, qa, qb = rooms(), (2.0, 3.0), (18.0, 3.0)
        for keep in (1, 2):
            way = K.route(m, qa, qb, keep=keep)
            self.assertEqual((way[0], way[-1]), (qa, qb))
            self.legs_pass(m, way)
            self.assertEqual(len(way), 4, way)              # to the door's line, through it, and on
            self.through_the_middle(way)                    # the only row of the door a cell from both sides
            json.dumps(way)
        self.assertEqual(K.route(m, qa, qb), K.route(m, qa, qb, keep=1))

    def test_with_nothing_kept_it_may_cut_the_doors_corner(self):
        m = rooms()
        way = K.route(m, (2.0, 3.0), (18.0, 3.0), keep=0)
        self.legs_pass(m, way)
        self.assertEqual(len(way), 3, way)
        self.assertEqual(way[1][0], 10.0)

    def test_a_straight_move_stays_one_leg(self):
        self.assertEqual(K.route(rooms(), (2.0, 3.0), (8.0, 13.0)), [(2.0, 3.0), (8.0, 13.0)])
        self.assertEqual(K.route(rooms(), (2.2, 3.1), (2.3, 2.9)), [(2.2, 3.1), (2.3, 2.9)], "inside one cell")
        self.assertEqual(K.route(rooms(), [2.0, 3.0], [8.0, 13.0], keep=0), [(2.0, 3.0), (8.0, 13.0)])

    def test_none_when_sealed_or_an_end_is_not_clear(self):
        self.assertIsNone(K.route(rooms(door=False), (2.0, 3.0), (18.0, 3.0)))
        self.assertIsNone(K.route(rooms(), (10.0, 3.0), (18.0, 3.0)), "starts in the wall")
        self.assertIsNone(K.route(rooms(), (2.0, 3.0), (10.0, 3.0)))
        self.assertIsNone(K.route(rooms(), (2.0, 3.0), (30.0, 3.0)), "ends off the map")

    def test_a_gap_one_cell_wide_is_still_used(self):
        # Nothing in the gap is a cell away from the wall, so keeping one cell clear would leave no
        # route at all: the gap is taken anyway.
        rows = ["".join("#" if i == 10 and j != 11 else "." for i in range(21)) for j in range(14, -1, -1)]
        m = picture(rows)
        way = K.route(m, (2.0, 3.0), (18.0, 3.0))
        self.assertIsNotNone(way)
        self.legs_pass(m, way)
        self.assertLessEqual(len(way), 4, way)

    def test_an_end_beside_a_zone_does_not_lose_the_margin_elsewhere(self):
        # The start is right beside the wall. The route still goes through the door's middle row.
        m = rooms()
        way = K.route(m, (9.0, 3.0), (18.0, 3.0))
        self.legs_pass(m, way)
        self.assertLessEqual(len(way), 5, way)
        self.through_the_middle(way, low=9.5)
        self.assertLess(way[1][0], 8.5, "the first leg moves away from the wall")

    def test_diagonal_corners_are_not_squeezed_through(self):
        m = picture(["..#",
                     ".#.",
                     "#.."])
        self.assertIsNone(K.route(m, (0, 2), (2, 0), keep=0))

    def test_any_map_a_route_exists_exactly_when_the_ends_are_joined(self):
        rng = random.Random(410)
        found = 0
        for _ in range(40):
            n1, n2 = rng.randrange(4, 18), rng.randrange(4, 18)
            m = picture(["".join("#" if rng.random() < 0.3 else "." for _ in range(n1)) for _ in range(n2)])
            ok = m["ok"]
            a, b = (rng.randrange(n1), rng.randrange(n2)), (rng.randrange(n1), rng.randrange(n2))
            seen, todo = set(), [a] if ok[a[0]][a[1]] else []
            while todo:                                     # every cell a step at a time can reach from a
                c = todo.pop()
                if c not in seen:
                    seen.add(c)
                    todo += [(i, j) for i in (c[0] - 1, c[0], c[0] + 1) for j in (c[1] - 1, c[1], c[1] + 1)
                             if 0 <= i < n1 and 0 <= j < n2 and ok[i][j] and ok[c[0]][j] and ok[i][c[1]]]
            for keep in (0, 1, 2):
                way = K.route(m, a, b, keep=keep)
                self.assertEqual(way is not None, b in seen, (m["ok"], a, b, keep))
                if way:
                    found += 1
                    self.assertEqual((way[0], way[-1]), (a, b))
                    self.legs_pass(m, way)
        self.assertGreater(found, 30)

    def test_a_real_arm_gets_from_the_front_to_the_back(self):
        body = two_link(0.4, 0.3, 0.5)
        zones = K.standard_zones(0.25, 0.25, 0.2, reach_front=0.3, reach_back=0.3, height=1.1)
        m = json.loads(json.dumps(K.allowed_map(body, (0.0, math.pi), (-2.5, 2.5), zones, n1=41, n2=41)))
        qa, qb = (0.3, -2.0), (math.pi - 0.3, 2.0)           # folded low at the front, and at the back
        self.assertEqual(K.path_check(m, qa, qb)["zone"], "reach front", "straight across unfolds the arm too far out")
        way = K.route(m, qa, qb)
        self.assertEqual((way[0], way[-1]), (qa, qb))
        self.legs_pass(m, way)
        self.assertLessEqual(len(way), 6, way)
        for q in way:
            self.assertGreater(K.clearance(body(q), zones)["m"], 0)


class DescribeTest(unittest.TestCase):
    def test_shares_add_up(self):
        d = K.describe(BAYS, (0, 2))
        self.assertAlmostEqual(d["clear_share"], 33 / 49)
        self.assertAlmostEqual(d["reachable_share"], 26 / 49, msg="the far bay's 7 cells are clear but cut off")
        self.assertEqual(list(d["blocked_by"]), ["wall"])
        self.assertAlmostEqual(d["clear_share"] + sum(d["blocked_by"].values()), 1.0)
        self.assertEqual(K.describe(BAYS, (5, 3))["reachable_share"], 0.0, "home in the wall")

    def test_each_zone_and_unreachable_get_their_share(self):
        m = picture(["..x.",
                     ".#x."], zones=("tower", "roof"))
        d = K.describe(m, (0, 0))
        self.assertEqual(d["blocked_by"], {"tower": 1 / 8, "roof": 0.0, "unreachable": 2 / 8})
        self.assertEqual((d["clear_share"], d["reachable_share"]), (5 / 8, 3 / 8))
        json.dumps(d)

    def test_a_real_map(self):
        zones = K.standard_zones(0.25, 0.25, 0.2, reach_front=0.3, reach_back=0.3, height=1.0)
        m = K.allowed_map(two_link(0.4, 0.3, 0.5), (0.0, math.pi), (-2.5, 2.5), zones, n1=31, n2=31)
        d = K.describe(m, (math.pi / 2, 2.0))
        self.assertAlmostEqual(d["clear_share"] + sum(d["blocked_by"].values()), 1.0)
        self.assertTrue(0 < d["reachable_share"] <= d["clear_share"] < 1)
        self.assertEqual(set(d["blocked_by"]), set(m["zones"]))


if __name__ == "__main__":
    unittest.main()
