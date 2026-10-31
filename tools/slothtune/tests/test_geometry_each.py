"""Each module's position from a tape, for a frame that isn't even (R23): no robot needed."""

import unittest

from slothtune import geometry as G

NAMES = ["frontleft", "frontright", "backleft", "backright"]


class FakeProject:
    """Four modules with their configured locations, inches."""

    def __init__(self, half_l=12.0, half_w=12.0):
        self.locs = {"frontleft": (half_l, half_w), "frontright": (half_l, -half_w),
                     "backleft": (-half_l, half_w), "backright": (-half_l, -half_w)}

    def module_names(self):
        return list(self.locs)

    def module(self, n):
        f, l = self.locs[n]
        return {"location": {"front": f, "left": l}}


def even(fb=1.75, lr=1.75):
    return {n: {"fb": fb, "lr": lr} for n in NAMES}


class EachModuleTest(unittest.TestCase):
    def test_an_even_maxswerve_frame_matches(self):
        # A 27.5 in square frame, MAXSwerve in each corner: wheels 1.75 in in from both edges, 12 in from center.
        r = G.tape_each_module(FakeProject(), 27.5, 27.5, even(), maxswerve=True)
        self.assertEqual(r["edits"], [])
        self.assertEqual([f["level"] for f in r["findings"]], ["ok"])

    def test_a_module_mounted_shifted_is_placed_and_named(self):
        e = even()
        e["backleft"] = {"fb": 3.75, "lr": 1.75}   # two inches further in from the back edge
        r = G.tape_each_module(FakeProject(), 27.5, 27.5, e, maxswerve=True)
        rows = {x["name"]: x for x in r["rows"]}
        self.assertEqual((rows["backleft"]["new_front"], rows["backleft"]["new_left"]), (-10.0, 12.0))
        self.assertIn(("modules/backleft.json", ("location", "front"), -10.0), r["edits"])
        titles = " | ".join(f["title"] for f in r["findings"])
        self.assertIn("left wheels are 2.00 in closer together than the right", titles)
        self.assertIn("wheels' middle is 0.50 in toward the front", titles)
        self.assertIn("backleft: not 1.75 in from the frame's edges", titles)

    def test_a_missing_or_impossible_reading_is_refused(self):
        e = even()
        e["frontright"] = {"fb": "", "lr": 1.75}
        r = G.tape_each_module(FakeProject(), 27.5, 27.5, e)
        self.assertEqual(r["edits"], [])
        self.assertIn("frontright", r["findings"][0]["title"])
        self.assertIn("don't look like a robot", G.tape_each_module(FakeProject(), 70, 70, even())["findings"][0]["title"])


if __name__ == "__main__":
    unittest.main()
