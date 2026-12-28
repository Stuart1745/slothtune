"""Decision 396: a tag hung in the wrong place shows in match after match."""
import os
import random
import re
import time
import unittest

from slothtune import fieldsurvey as FS, logsummary as L, plant, postmatch as PM, tagcheck as T

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune")


def match_log(moved=None, seed=0, share=0.8, noise=0.004):
    """A match's log rows: a random share of the pictures a robot driving all over the field would take."""
    rng, by = random.Random(seed), {}
    for s in plant.field_frames(moved=moved, noise_m=noise, seed=seed + 8):
        by.setdefault(s["t"], []).append(s)
    tags, cams = [], []
    for t in sorted(by):
        if rng.random() < share:
            tags.append((t, [v for s in by[t] for v in (float(s["tag"]), s["x"], s["y"], s["z"], s["qw"], s["qx"], s["qy"], s["qz"], s["ambiguity"], t)]))
            cams.append((t, [s["camera"] for s in by[t]]))
    return {T.TAGS: tags, T.CAMERAS: cams}


BAD = {5: (0.07, 0.0, 0.0, 0, 0, 0)}


class ReadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bad = [T.read(match_log(BAD, seed=i), 2026) for i in range(3)]
        cls.fair = [T.read(match_log(seed=10 + i), 2026) for i in range(3)]

    def test_a_fair_field_names_no_tag(self):
        self.assertTrue(all(r["tags"] for r in self.fair))
        self.assertEqual(T.across(self.fair)[0], [])

    def test_a_moved_tag_is_named_with_how_far_and_which_way(self):
        found, _ = T.across(self.bad)
        self.assertEqual([f["tag"] for f in found], [5])
        self.assertAlmostEqual(found[0]["far_in"], 2.8, delta=0.8)
        self.assertIn("toward red", found[0]["words"])

    def test_one_match_is_not_enough(self):
        found, notes = T.across([self.fair[0], self.fair[1], self.bad[0]])
        self.assertEqual(found, [])
        self.assertTrue(any("Tag 5 " in n and "not enough to say" in n for n in notes), notes)

    def test_knocked_during_the_event_shows_from_the_last_two(self):
        found, _ = T.across([*self.fair, *self.bad[:2]])
        self.assertEqual([f["tag"] for f in found], [5])
        self.assertEqual(found[0]["off"][-2:], [True, True])

    def test_a_tag_the_robots_own_layout_already_moved_is_not_named(self):
        found, notes = T.across(self.bad, {5: [7.0, 0.0, 0.0]})
        self.assertEqual(found, [])
        self.assertIn("already says so", notes[0])

    def test_offsets_of_a_surveyed_layout(self):
        tags = FS.official("welded", 2026)["tags"]
        r, t = tags[5]
        self.assertEqual(list(T.offsets({**tags, 5: (r, [t[0] + 0.07, t[1], t[2]])}, tags)), [5])

    def test_another_field_blames_no_tag(self):
        # Every other tag 5 in up and the rest 5 in down: nothing like the layout.
        wild = {i: (0, 0, 0.12 if i % 2 else -0.12, 0, 0, 0) for i in FS.official("welded", 2026)["tags"]}
        r = T.read(match_log(wild, seed=3), 2026)
        self.assertEqual(r["tags"], {})
        self.assertIn("no tag was judged", r["why"])

    def test_what_a_log_cannot_say(self):
        self.assertEqual(T.read({}), {"logged": False, "tags": {}, "why": ""})
        one = {T.TAGS: [(1.0, [7.0, 2, 0, 0, 1, 0, 0, 0, 0.1, 0.9])], T.CAMERAS: [(1.0, ["front"])]}
        self.assertIn("two tags in one picture", T.read(one, 2026)["why"])
        self.assertIn("no 2031 field layout", T.read(match_log(share=0.02), 2031)["why"])

    def test_the_same_picture_logged_twice_counts_once(self):
        row = [7.0, 2, 0, 0, 1, 0, 0, 0, 0.1, 0.9, 8.0, 2, 1, 0, 1, 0, 0, 0, 0.1, 0.9]
        self.assertEqual(len(T.sightings({T.TAGS: [(1.0, row), (1.2, row)], T.CAMERAS: [(1.0, ["a", "a"])]})), 2)
        # Two cameras with one tag each are not a pair.
        self.assertEqual(T.sightings({T.TAGS: [(1.0, row)], T.CAMERAS: [(1.0, ["a", "b"])]}), [])

    def test_a_long_match_stays_quick(self):
        s = match_log(BAD, seed=1, share=1.0)
        self.assertLessEqual(len({(x["camera"], x["t"]) for x in T.sightings(s)}), T.MAX_FRAMES)
        t = time.perf_counter()
        T.read(s, 2026)
        self.assertLess(time.perf_counter() - t, 20)


class ReportTest(unittest.TestCase):
    def test_it_is_an_issue_with_its_evidence(self):
        q = {"off": True, "cm": [7.0, 0.0, 0.0], "moved_cm": 7.0, "turned_deg": 0.4, "views": 31}
        reads = [{"label": f"Qual {i}", "name": f"q{i}.wpilog", "tags": {"tags": {"5": q}}} for i in (1, 2)]
        out, _ = PM.tag_issues(reads)
        x = out[0]
        self.assertEqual((x["key"], x["trend"], x["counts"]), ("tag:5", "every", [1, 1]))
        self.assertIn("2.8 in toward red", x["title"])
        self.assertEqual([e["match"] for e in x["evidence"]], ["Qual 2", "Qual 1"])
        self.assertTrue(x["causes"] and x["learn"])

    def test_the_log_check_says_when_the_tags_are_not_there(self):
        # One log alone can't judge a tag, so the single-log check never claims to have looked.
        self.assertNotIn("tag", L.looked({}))
        self.assertIn("tag", [k for k, _ in PM.CHECKED])


class RobotTest(unittest.TestCase):
    def test_the_robot_logs_what_this_reads(self):
        from slothtune import pathends          # decision 569 reads the third
        with open(os.path.join(LIB, "AkLogging.java"), encoding="utf-8") as fh:
            ak = fh.read()
        keys = re.findall(r'recordOutput\("(SlothTune/Vision/\w+)"', ak)
        self.assertEqual({"/RealOutputs/" + k for k in keys}, {T.TAGS, T.CAMERAS, pathends.CAMERA})
        with open(os.path.join(LIB, "SlothTune.java"), encoding="utf-8") as fh:
            st = fh.read()
        self.assertIn(f"flat, 10 * i, {T.WIDTH});", st)


if __name__ == "__main__":
    unittest.main()
