"""Decision 475: a one-pod run is its pod's, whichever way the pod was named. The page asks the robot
for "FL" and the robot's files name the pod "frontleft"; the run history compared the two as written,
so a pod's own one-pod runs (23 real ones on one robot) were left out of its history, and a run that
named its own pod in a problem lost its history to an error nobody saw."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import advisor, progress, runs, runtrend as RT

PODS = ["frontleft", "frontright", "backleft", "backright"]
JAVA = Path(__file__).resolve().parents[3] / "common" / "slothtune" / "java" / "frc" / "lib" / "slothtune"
TODAY = "20261220"


def row(day, i=0, module="ALL", found=(), **more):
    """A run summary as the index keeps it. ``found``: (code, part) of its problems."""
    r = {"file": f"{day}-{i}.json", "saved": f"{day}-10{i:02d}00", "module": module,
         "codes": [[c, p, "warn", f"{c} title"] for c, p in found]}
    if module != "ALL":
        r["pods"] = list(PODS)
    r.update(more)
    return r


class Names(unittest.TestCase):
    def test_a_pods_short_name_is_the_robots(self):
        for name, code in (("frontleft", "fl"), ("FrontRight", "fr"), ("back_left", "bl"), ("rearRight", "br"),
                           ("module0", ""), ("left", "l")):
            self.assertEqual(runs.pod_code(name), code, name)
        java = (JAVA / "SlothTune.java").read_text(encoding="utf-8")
        self.assertIn('String fb = n.contains("front") ? "f" : n.contains("back") || n.contains("rear") ? "b" : "";', java)
        self.assertIn('String lr = n.contains("left") ? "l" : n.contains("right") ? "r" : "";', java)
        self.assertIn("if (name.equals(k) || abbreviation(name).equals(k)) {", java, "by its name or its short name")

    def test_the_whole_robot_is_all_in_any_case_or_nothing(self):
        for module in (None, "", "ALL", "all", " All "):
            self.assertTrue(runs.whole(module), repr(module))
            self.assertEqual(runs.tested_pods(module, PODS), PODS)
        self.assertFalse(runs.whole("FL"))

    def test_a_pod_is_found_by_its_name_or_its_short_name(self):
        self.assertEqual(runs.tested_pods("FL", PODS), ["frontleft"])
        self.assertEqual(runs.tested_pods("fl", PODS), ["frontleft"])
        self.assertEqual(runs.tested_pods("frontleft", PODS), ["frontleft"])
        self.assertEqual(runs.tested_pods("FrontLeft", PODS), ["frontleft"])
        self.assertEqual(runs.tested_pods("BR, fl", PODS), ["frontleft", "backright"])
        self.assertEqual(runs.tested_pods("XX", PODS), [], "a name no pod has is no pod")
        self.assertEqual(runs.tested_pods("FL", ["module0", "module1"]), [], "pods with no front or back in the name")
        self.assertEqual(runs.tested_pods("module1", ["module0", "module1"]), ["module1"])
        self.assertEqual(runs.tested_pods("FL", None), [])


class Tested(unittest.TestCase):
    def test_a_run_asked_for_as_fl_tested_frontleft(self):
        r = row("20261205", module="FL")
        self.assertTrue(RT.tested(r, "frontleft"))
        self.assertFalse(RT.tested(r, "frontright"))
        self.assertTrue(RT.tested(r, None))
        self.assertTrue(RT.tested(r, "gyro"), "a part that is not a pod is tested by every run")
        self.assertTrue(RT.tested(row("20261205", module="frontleft"), "frontleft"))
        self.assertTrue(RT.tested(dict(r, tested=["frontleft"]), "frontleft"), "as the summary says it")
        self.assertFalse(RT.tested(dict(r, tested=["frontleft"]), "backleft"))

    def test_the_whole_robot_tested_every_pod(self):
        for module in ("ALL", "all", None):
            self.assertTrue(RT.tested({"module": module}, "frontleft"), repr(module))
            self.assertTrue(RT.tested({"module": module, "pods": list(PODS)}, "frontleft"), repr(module))

    def test_an_older_summary_without_its_pods_still_knows_its_own(self):
        self.assertTrue(RT.tested({"module": "FL"}, "frontleft"))
        self.assertTrue(RT.tested({"module": "frontleft"}, "frontleft"))
        self.assertFalse(RT.tested({"module": "FR"}, "frontleft"))


class History(unittest.TestCase):
    def test_a_one_pod_run_that_names_its_pod_has_a_history(self):
        """The real case: module FL, a problem about frontleft. It raised IndexError, which was swallowed."""
        rows = [row("20261203", found=[("steer.hunts", "frontleft")]), row("20261205", module="FL", found=[("steer.hunts", "frontleft")])]
        it = RT.history(rows, today=TODAY)["items"]["steer.hunts|frontleft"]
        self.assertEqual((it["word"], it["days"], it["counts"]), ("every", ["20261203", "20261205"], [1, 1]))

    def test_a_pods_own_runs_count_in_its_history(self):
        rows = [row("20261203", found=[("steer.rings", "frontleft")])]
        later = [(day, i) for day in ("20261205", "20261210") for i in range(3)]
        rows += [row(day, i, module="FL") for day, i in later]             # two sessions of that pod alone, all clean
        h = RT.history(rows, today=TODAY)
        self.assertEqual([g["code"] for g in h["gone"]], ["steer.rings"], "its own clean runs say it has gone")
        rows = [row("20261203", found=[("steer.rings", "frontleft")])]
        rows += [row(day, i, module="FR") for day, i in later]             # another pod's runs say nothing of it
        self.assertEqual(RT.history(rows, today=TODAY)["gone"], [])

    def test_the_run_before_it_went_wrong_can_be_a_one_pod_run(self):
        rows = [row("20261203", module="FL"), row("20261205", module="FL", found=[("steer.rings", "frontleft")])]
        clean, bad = RT.clean_then_bad(rows, "steer.rings", "frontleft")
        self.assertEqual((clean["file"], bad["file"]), ("20261203-0.json", "20261205-0.json"))

    def test_a_problem_only_in_runs_that_did_not_test_its_part_never_stops_the_rest(self):
        rows = [row("20261203", found=[("steer.hunts", None)]),
                row("20261205", module="FR", found=[("steer.rings", "frontleft"), ("steer.hunts", None)])]
        h = RT.history(rows, today=TODAY)
        self.assertNotIn("steer.rings|frontleft", h["items"])
        self.assertEqual(h["items"]["steer.hunts"]["word"], "every")


class Codes(unittest.TestCase):
    def test_what_a_one_pod_run_found_is_that_pods(self):
        rep = {"findings": [advisor.finding("warn", "Rings", "w", code="steer.rings")]}
        for module in ("FL", "fl", "frontleft"):
            doc = {"test": "steer_step", "module": module, "robot": {"modules": PODS}, "channels": {"t": [0, 1]}}
            self.assertEqual([c[:2] for c in advisor.run_codes(doc, {}, rep)], [["steer.rings", None], ["steer.rings", "frontleft"]], module)

    def test_all_in_small_letters_is_read_pod_by_pod(self):
        doc = {"test": "steer_step", "module": "all", "robot": {"modules": PODS[:2]},
               "channels": {"t": [0, 1], "m0.sp": [0, 1], "m1.sp": [0, 1]}}

        def judge(d, g=None, **k):
            pods = {c[1] for c in d["channels"] if c.startswith("m")}
            return {"findings": [advisor.finding("warn", "Rings", "w", code="steer.rings")] if "1" in pods else []}
        with mock.patch.object(advisor, "analyze", side_effect=judge):
            codes = advisor.run_codes(doc, {})
        self.assertEqual([c[:2] for c in codes], [["steer.rings", None], ["steer.rings", "frontright"]])

    def test_a_one_module_run_does_not_count_for_the_guide_and_all_does(self):
        base = {"outcome": "DONE", "env": "BLOCKS", "test": "steer_step"}
        self.assertIsNone(progress.counts(dict(base, module="FL")))
        self.assertEqual(progress.counts(dict(base, module="all")), progress.counts(dict(base, module="ALL")))
        self.assertIsNotNone(progress.counts(dict(base, module="all")))


class Summary(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="runs475-")
        self.p = mock.patch.object(runs, "RUNS", self.dir)
        self.p.start()
        self.fresh()

    def tearDown(self):
        self.p.stop()
        self.fresh()
        shutil.rmtree(self.dir, ignore_errors=True)

    def fresh(self):
        runs._SUMMARIES.clear()
        runs._OLD_CODES.clear()
        runs._INDEX.update(loaded_for=None, dirty=False)

    def save(self, name, module, findings=None, **more):
        doc = {"test": "steer_step", "saved": name[:15], "env": "BLOCKS", "outcome": "DONE", "module": module,
               "robot": {"name": "A robot", "modules": PODS}, "channels": {"t": [0, 1]},
               "report": {"summary": "s", "findings": findings if findings is not None else
                          [{"level": "warn", "title": "Rings", "why": "w", "code": "steer.rings"}]}}
        doc.update(more)
        with open(os.path.join(self.dir, name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(doc, fh)

    def test_a_one_pod_runs_summary_says_which_pod_and_files_its_problems_under_it(self):
        self.save("20261205-100000_a-robot_steer_step_fl", "FL")
        (s,) = runs.list_runs(None)
        self.assertEqual((s["module"], s["pods"], s["tested"]), ("FL", PODS, ["frontleft"]))
        self.assertEqual([c[:2] for c in s["codes"]], [["steer.rings", None], ["steer.rings", "frontleft"]])

    def test_a_whole_robot_runs_summary_says_all(self):
        self.save("20261205-100000_a-robot_steer_step_all", "all")
        self.save("20261205-100100_a-robot_steer_step_all", "ALL")
        for s in runs.list_runs(None):
            self.assertEqual(s["module"], "ALL")
            self.assertNotIn("pods", s)
            self.assertNotIn("tested", s)
            self.assertEqual([c[:2] for c in s["codes"]], [["steer.rings", None]])

    def test_codes_found_by_judging_again_are_filed_under_the_pod_too(self):
        self.save("20261205-100000_a-robot_steer_step_fl", "FL", findings=[{"level": "warn", "title": "An old report", "why": "w"}])
        (s,) = runs.list_runs(None)
        self.assertNotIn("codes", s, "a report from before findings had codes")
        self.assertTrue(runs.set_codes(s["file"], [["steer.hunts", None, "warn", "Hunts"]]))
        (s,) = runs.list_runs(None)
        self.assertEqual([c[:2] for c in s["codes"]], [["steer.hunts", None], ["steer.hunts", "frontleft"]])

    def test_a_new_version_of_the_summaries_keeps_what_judging_again_found(self):
        old = [{"level": "warn", "title": "An old report", "why": "w"}]
        self.save("20261205-100000_a-robot_steer_step_fl", "FL", findings=old)
        self.save("20261205-100100_a-robot_steer_step_all", "ALL", findings=old)
        self.save("20261205-100200_a-robot_steer_step_all", "ALL", findings=old)
        rows = runs.list_runs(None)
        for s in rows[1:]:                                  # the two older ones were judged again
            runs.set_codes(s["file"], [["steer.hunts", None, "warn", "Hunts"]])
        runs.flush()
        path = os.path.join(self.dir, ".summaries.json")
        with open(path, encoding="utf-8") as fh:
            index = json.load(fh)
        index["v"] = runs.SUMMARY_V - 1                     # as an earlier version of the tool left it
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(index, fh)
        os.utime(os.path.join(self.dir, "20261205-100100_a-robot_steer_step_all.json"), (1, 1))   # and one run changed since
        self.fresh()
        by = {s["file"][:15]: s for s in runs.list_runs(None)}
        self.assertEqual([c[:2] for c in by["20261205-100000"]["codes"]], [["steer.hunts", None], ["steer.hunts", "frontleft"]],
                         "carried over, and filed under its pod")
        self.assertNotIn("codes", by["20261205-100100"], "a run that changed is judged again")
        self.assertNotIn("codes", by["20261205-100200"], "one that was never judged still waits")
        self.assertEqual(by["20261205-100000"]["tested"], ["frontleft"], "and the summary itself is the new shape")
        runs.flush()
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["v"], runs.SUMMARY_V)


if __name__ == "__main__":
    unittest.main()
