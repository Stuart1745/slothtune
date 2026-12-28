"""Decision 570: the team's own checks, run on every match log."""

import os
import tempfile
import unittest
from unittest import mock

from slothtune import logsummary as L, offfield, ownchecks as O, postmatch as PM, season as SE

KEY = "/RealOutputs/Arm/Current"
RAW = {"name": "Arm belt slipping", "key": KEY, "op": "over", "value": "40", "for_s": 1, "when": "enabled", "level": "bad", "do": "Tighten the belt."}
PHASES = {"/DriverStation/Enabled": [(0.0, False), (10.0, True), (25.0, False), (28.0, True), (100.0, False)],
          "/DriverStation/Autonomous": [(0.0, False), (10.0, True), (25.0, False)]}


def check(**more):
    c, errors = O.clean(dict(RAW, **more))
    assert not errors, errors
    return c


def series(points, key=KEY):
    s = L.Series(PHASES)
    s["/RealOutputs/Other"] = [(0.0, 0.0), (110.0, 0.0)]
    s[key] = points
    return s


def count(points, **more):
    c = check(**more)
    return O.judge(series(points), [c])[c["id"]]


class Clean(unittest.TestCase):
    def test_kept_as_numbers_and_words(self):
        c = check()
        self.assertEqual((c["id"], c["value"], c["for_s"]), ("arm-belt-slipping", 40.0, 1.0))
        self.assertEqual(O.words(c), "Arm/Current over 40 for 1 s or more, while enabled")
        self.assertEqual(O.words(check(op="on", for_s=0, when="any")), "Arm/Current on, at any time")

    def test_what_is_wrong_is_said(self):
        for change in ({"name": " "}, {"key": ""}, {"op": "near"}, {"value": "lots"}, {"value": "nan"}, {"for_s": "-1"}, {"when": "noon"}, {"level": "x"}):
            self.assertEqual(len(O.clean(dict(RAW, **change))[1]), 1, change)
        self.assertTrue(O.clean(None)[1])

    def test_a_bad_one_in_the_file_is_left_out(self):
        self.assertEqual([c["id"] for c in O.of({"logChecks": [RAW, dict(RAW), {"name": "half"}, 7]})], ["arm-belt-slipping"])
        for tune in (None, {}, {"logChecks": "x"}):
            self.assertEqual(O.of(tune), [])


class Judge(unittest.TestCase):
    def test_long_enough_and_while_enabled(self):
        got = count([(0.0, 90.0), (5.0, 1.0), (12.0, 45.0), (12.5, 1.0), (30.0, 50.0), (31.0, 60.0), (32.0, 5.0)])
        self.assertEqual(got["count"], 1, "disabled, then half a second, then two seconds")
        self.assertEqual(got["events"][0], {"text": "teleop +2.0 s: 60 at most, for 2.0 s", "value": 60.0})

    def test_a_value_held_from_before_counts_from_when_the_robot_was_enabled(self):
        got = count([(0.0, 99.0), (3.0, 41.0), (13.0, 2.0)])
        self.assertEqual(got["events"][0]["text"], "auto +0.0 s: 41 at most, for 3.0 s", "99 was over before it was enabled")

    def test_one_stretch_across_a_disable_is_two(self):
        self.assertEqual(count([(0.0, 50.0)])["count"], 2)
        self.assertEqual(count([(0.0, 50.0)], when="auto")["count"], 1)
        self.assertEqual(count([(0.0, 50.0)], when="any")["count"], 1)

    def test_under_on_and_off(self):
        self.assertEqual(count([(0.0, 60.0), (40.0, 20.0), (41.0, 10.0), (42.0, 60.0)], op="under")["events"][0]["text"], "teleop +12.0 s: 10 at least, for 2.0 s")
        self.assertEqual(count([(0.0, False), (40.0, True), (42.0, False)], op="on")["events"], [{"text": "teleop +12.0 s: on for 2.0 s", "value": None}])
        self.assertEqual(count([(0.0, True), (40.0, False), (42.0, True)], op="off")["count"], 1)

    def test_not_a_number_is_never_past_a_limit(self):
        self.assertEqual(count([(0.0, float("nan")), (40.0, float("inf"))])["count"], 0)

    def test_a_log_without_it_says_so(self):
        self.assertEqual(count([])["has"], False)


class Report(unittest.TestCase):
    def report(self, logs, checks):
        with tempfile.TemporaryDirectory() as d:
            by = {}
            for i, s in enumerate(logs):
                p = os.path.join(d, f"m{i}.wpilog")
                open(p, "wb").close()
                os.utime(p, (1e9 + i, 1e9 + i))
                by[p] = s
            with mock.patch.object(L, "read", side_effect=lambda p, *a: by[p]), \
                    mock.patch.object(O, "_scan", side_effect=lambda p, keep: (by[p], {})) as scan:
                rep = PM.report(list(by), {"ownChecks": checks}, [], os.path.join(d, "kept"))
                again = PM.report(list(by), {"ownChecks": checks}, [], os.path.join(d, "kept"))
                self.assertEqual(scan.call_count, len(logs) if checks else 0, "each log is read once for a check")
        self.assertEqual(rep["issues"], again["issues"])
        return rep

    def test_a_row_with_its_trend_and_the_teams_words(self):
        rep = self.report([series([(0.0, 1.0)]), series([(0.0, 1.0), (30.0, 50.0), (33.0, 1.0)])], [check()])
        x = next(x for x in rep["issues"] if x["kind"] == "own")
        self.assertEqual((x["title"], x["level"], x["counts"], x["causes"]), ("Arm belt slipping", "bad", [0, 1], []))
        self.assertIn("Arm/Current over 40 for 1 s or more, while enabled. What to do: Tighten the belt.", x["what"])

    def test_just_off_the_field_says_what_the_team_wrote(self):
        rep = self.report([series([(0.0, 1.0), (30.0, 50.0), (33.0, 1.0)])], [check()])
        got, _ = offfield.from_log(rep["issues"], None)
        self.assertEqual([x["do"] for x in got if x["title"].startswith("Arm belt")], ["Tighten the belt."])

    def test_clean_and_cant_see(self):
        rep = self.report([series([(0.0, 1.0)])], [check(), check(name="Lift", key="/RealOutputs/Lift/Current")])
        self.assertIn('Your check "Arm belt slipping": none in 1 match', rep["clean"])
        self.assertTrue(any(x.startswith('Your check "Lift"') and "Lift/Current" in x for x in rep["cant_see"]))

    def test_without_any_nothing_changes(self):
        self.assertFalse([x for x in self.report([series([(0.0, 50.0)])], [])["issues"] if x["kind"] == "own"])


class Season(unittest.TestCase):
    """Decision 571."""

    def test_a_new_check_is_run_on_every_match_a_few_at_a_time(self):
        with tempfile.TemporaryDirectory() as d:
            by, reads = {}, {}
            for i in range(6):
                p = os.path.join(d, f"m{i}.wpilog")
                open(p, "wb").close()
                os.utime(p, (1e9 + i, 1e9 + i))
                by[p] = series([(0.0, 1.0), (30.0, 50.0), (33.0, 1.0)] if i > 2 else [(0.0, 1.0)] if i else [], KEY)
                reads[p] = {"name": f"m{i}", "label": f"Qual {i}", "mtime": 1e9 + i, "enabled_s": 87, "events": [], "info": {}, "looked": {}}
            clock = mock.Mock(side_effect=range(0, 10000, 5))
            with mock.patch.object(PM, "read_match", side_effect=lambda p, *a: reads[p]), \
                    mock.patch.object(O, "_scan", side_effect=lambda p, keep: (by[p], {})) as scan:
                ask = lambda: SE.report(list(by), {"ownChecks": [check()]}, os.path.join(d, "kept"), [], 12, clock=clock)  # noqa: E731
                rep, asked = ask(), 1
                self.assertGreater(rep["pending"], 0, "not all in one go")
                while rep["pending"] and asked < 20:
                    rep, asked = ask(), asked + 1
                self.assertEqual((rep["pending"], scan.call_count), (0, 6), "each log once")
            x = next(x for x in rep["issues"] if x["kind"] == "own")
            self.assertEqual((x["title"], x["seen"], x["of"]), ("Arm belt slipping", 3, 5), "one match never had it to see")


if __name__ == "__main__":
    unittest.main()
