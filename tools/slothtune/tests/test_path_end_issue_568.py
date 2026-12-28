"""Decision 568: After the match follows, match to match, an auto path that ended with the robot somewhere else."""

import copy
import unittest

from slothtune import activity as A, logsummary as L, pathends as E, postmatch as PM, season as SE

ENDS = {"one": {"blue": (6.0, 5.0, 90.0), "red": (10.54, 3.07, 270.0), "saved": 1000.0}}


def match(i, pose, alliance="blue", **more):
    steps = {"auto": "W auto", "alliance": alliance, "s": 5.0, "more": 0,
             "steps": [{"name": "Path one", "level": 0, "t": 0, "s": 5, "note": None, "pose": pose, "raced": False}]}
    return dict({"name": f"q{i}.wpilog", "label": f"Qual {i}", "mtime": 2000.0 + i, "enabled_s": 150, "events": [], "info": {},
                 "looked": {}, "steps": steps}, **more)


def found(ms, ends=ENDS):
    return next((x for x in PM.issues(ms, None, {"pathEnds": ends}) if x["kind"] == "path_end"), None)


class PathEndIssue(unittest.TestCase):
    def test_each_match_it_happened_in_with_how_far(self):
        x = found([match(1, [6.0, 5.0, 90.0]), match(2, [6.5, 5.0, 90.0]), match(3, [10.54, 4.07, 270.0], "red")])
        self.assertEqual((x["counts"], x["worst"], x["level"]), ([0, 1, 1], "farthest 39 in", "warn"))
        self.assertEqual(x["evidence"][0]["items"][0]["text"], "Path one, in W auto on red: stopped 39 in and 0 degrees from its end.")
        self.assertEqual((x["symptom"], x["check"]), ("auto_inaccurate", "It followed the path"))

    def test_a_path_saved_after_the_match_is_not_the_one_it_drove(self):
        ms = [match(1, [9.0, 5.0, 90.0])]
        self.assertIsNone(found(ms, {"one": dict(ENDS["one"], saved=5000.0)}))
        self.assertTrue(ms[0]["looked"]["path_end"])
        got = E.gaps(ms[0]["steps"], {"one": dict(ENDS["one"], saved=5000.0)}, 2001.0)
        self.assertEqual((got["edited"], got["ends"]), (1, None))

    def test_what_couldnt_be_compared_isnt_called_clean(self):
        near, none, old = match(1, [6.0, 5.0, 90.0]), match(2, None), match(3, None)
        del old["steps"]
        self.assertIsNone(found([near, none, old]))
        self.assertEqual([bool(m["looked"]["path_end"]) for m in (near, none, old)], [False, True, True])

    def test_asking_twice_changes_nothing_kept(self):
        m = match(1, [6.5, 5.0, 90.0])
        steps = copy.deepcopy(m["steps"])
        self.assertEqual(found([m]), found([m]))
        self.assertEqual(m["steps"], steps)

    def test_the_season_follows_it_too(self):
        self.assertIn("steps", SE.KEEP)
        rep = SE.build([match(i, [6.5 if i > 2 else 6.0, 5.0, 90.0]) for i in range(1, 7)], {"pathEnds": ENDS})
        x = next(x for x in rep["issues"] if x["kind"] == "path_end")
        self.assertEqual((x["seen"], x["of"]), (4, 6))

    def test_the_short_read_is_the_timelines(self):
        s = L.Series()
        s["/DriverStation/AllianceStation"] = [(0.0, 1)]
        s[A.ACTIVE] = [(5.0, ["W auto|Drive|seq", "W auto/Path one#1|Drive|path"]), (8.0, ["W auto|Drive|seq", "W auto/Wait#2||"]), (9.0, [])]
        s[L.POSE] = [(t / 10, {"translation": {"x": t / 10, "y": 5.0}, "rotation": {"value": 0.0}}) for t in range(100)]
        ph = [(0.0, 5.0, "disabled"), (5.0, 20.0, "auto")]
        whole = A.auto_steps(A.read(s, {"phases": ph, "duration_s": 20.0, "events": [], "faults": {}}))
        self.assertEqual(A.last_auto(s, ph, 20.0), whole)
        self.assertEqual(whole["alliance"], "red")


if __name__ == "__main__":
    unittest.main()
